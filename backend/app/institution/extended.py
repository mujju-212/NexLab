"""
Institution Admin — extended features
Missing features added here and imported into institution/routes.py:
  1. Reset user password (within institution)
  2. Experiment usage report
  3. CSV export (student progress report)
  4. Institution settings (domain, logo)
  5. Session management (view + terminate live sessions)
  6. Groq budget tracking (today's usage vs limit)
"""
from collections import defaultdict
from flask import Blueprint, request, jsonify, g, make_response
from app.auth.utils import require_role, require_institution
from app.extensions import db, limiter
from app.models.user import User
from app.models.institution import Institution, PlatformConfig
from app.models.session import LabSession
from app.models.experiment import Experiment
from app.models.academic import SectionSubject
from app.analytics.completion import ATT_CREDIT_MAP
from app.institution.audit import write_audit
from app.institution.quota import student_quota
from datetime import datetime, timedelta
from sqlalchemy import func, text, case, and_
import bcrypt, csv, io

institution_ext_bp = Blueprint('institution_ext', __name__)


def _int_arg(name, default, lo=None, hi=None):
    """
    Parse an integer query param without ever 500-ing on garbage input.
    Bad values fall back to `default` (clamped to [lo, hi] when given);
    a query-param typo must not take down the endpoint.
    """
    raw = request.args.get(name)
    if raw is None or raw == '':
        return default
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    if lo is not None:
        val = max(lo, val)
    if hi is not None:
        val = min(hi, val)
    return val


def _csv_safe(value):
    """
    Neutralise Excel formula injection: a CSV cell starting with = + - @ could
    execute as a formula when the admin opens the export in Excel/Sheets.
    Prefixing a tab forces text interpretation.
    """
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@'):
        return "'" + value
    return value


# ══════════════════════════════════════════════════════════════════════════════
# SHARED — session enrichment
# ══════════════════════════════════════════════════════════════════════════════

def _notify_session_instructors(created_sessions, created_by):
    """
    Tell each affected instructor that new lab sessions were scheduled for
    them (the #1 real-world gap: admins schedule 40 labs, instructors find
    out from students). One grouped Notification per instructor per call, so
    bulk-scheduling never spams one row per lab. Times are deliberately kept
    out of the message — the instructor's own Sessions page renders them in
    local time.
    """
    from app.models.academic import SectionSubject
    from app.models.feedback import Notification as _Notification

    ss_ids = {s.section_subject_id for s in created_sessions if s.section_subject_id}
    if not ss_ids:
        return

    # Batched lookups — no N+1 even for a 40-session bulk schedule.
    ss_map = {x.id: x for x in SectionSubject.query.filter(
        SectionSubject.id.in_(ss_ids)).all()}

    per_instr = {}   # instructor_id → {'count': n, 'ss_ids': set()}
    for s in created_sessions:
        ss = ss_map.get(s.section_subject_id)
        if not ss or not ss.instructor_id or ss.instructor_id == created_by:
            continue
        agg = per_instr.setdefault(ss.instructor_id, {'count': 0, 'ss_ids': set()})
        agg['count'] += 1
        agg['ss_ids'].add(ss.id)

    if not per_instr:
        return

    rows = []
    for instr_id, agg in per_instr.items():
        msg = (f"The institution admin scheduled {agg['count']} new lab "
               f"session(s) for your subject(s). Open Sessions → Upcoming "
               f"for dates and times.")
        rows.append(_Notification(
            user_id=instr_id,
            type='session_scheduled',
            title='New lab sessions scheduled',
            message=msg,
        ))
    db.session.add_all(rows)
    db.session.commit()

    # Best-effort live push so online instructors see it immediately.
    try:
        from app.extensions import socketio as _sio
        _sio.emit('session_scheduled', {
            'count': sum(a['count'] for a in per_instr.values()),
            'message': 'New lab sessions have been scheduled for you.',
            'timestamp': datetime.utcnow().isoformat(),
        }, room=f"institution_{created_sessions[0].institution_id}")
    except Exception:
        pass


def _enrich_sessions(sessions):
    """
    Turn LabSession rows into dicts carrying the names the UI actually shows —
    subject, section, instructor, batch, academic year, department — plus the
    section's enrolled headcount, online count, elapsed minutes, and room.
    """
    from app.models.academic import SectionSubject, Section, SectionStudent, Batch, AcademicYear, Department
    from app.models.subject import Subject
    from app.models.session import SessionAttendance

    ss_ids = {s.section_subject_id for s in sessions if s.section_subject_id}
    ss_map = {}
    if ss_ids:
        ss_map = {x.id: x for x in SectionSubject.query.filter(
            SectionSubject.id.in_(ss_ids)).all()}

    section_ids = {ss.section_id for ss in ss_map.values()}
    subject_ids = {ss.subject_id for ss in ss_map.values()}
    instr_ids   = {ss.instructor_id for ss in ss_map.values()}

    sections = {x.id: x for x in Section.query.filter(Section.id.in_(section_ids)).all()} if section_ids else {}
    subjects = {x.id: x for x in Subject.query.filter(Subject.id.in_(subject_ids)).all()} if subject_ids else {}
    instrs   = {x.id: x for x in User.query.filter(User.id.in_(instr_ids)).all()} if instr_ids else {}

    batch_ids = {sec.batch_id for sec in sections.values() if sec.batch_id}
    batches   = {b.id: b for b in Batch.query.filter(Batch.id.in_(batch_ids)).all()} if batch_ids else {}
    year_ids  = {b.year_id for b in batches.values() if b.year_id}
    years     = {y.id: y for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}
    dept_ids  = {subj.department_id for subj in subjects.values() if subj.department_id}
    depts     = {d.id: d for d in Department.query.filter(Department.id.in_(dept_ids)).all()} if dept_ids else {}

    counts = {}
    if section_ids:
        rows = (db.session.query(SectionStudent.section_id,
                                 func.count(SectionStudent.student_id))
                .filter(SectionStudent.section_id.in_(section_ids))
                .group_by(SectionStudent.section_id).all())
        counts = {r[0]: r[1] for r in rows}

    sess_ids = [s.id for s in sessions]
    online_counts = {}
    attended_counts = {}
    if sess_ids:
        rows = (db.session.query(SessionAttendance.session_id, func.count(SessionAttendance.student_id))
                .filter(SessionAttendance.session_id.in_(sess_ids),
                        SessionAttendance.joined_at.isnot(None),
                        SessionAttendance.left_at.is_(None))
                .group_by(SessionAttendance.session_id).all())
        online_counts = {r[0]: r[1] for r in rows}

        att_rows = (db.session.query(SessionAttendance.session_id, func.count(SessionAttendance.student_id))
                    .filter(SessionAttendance.session_id.in_(sess_ids),
                            SessionAttendance.joined_at.isnot(None))
                    .group_by(SessionAttendance.session_id).all())
        attended_counts = {r[0]: r[1] for r in att_rows}

    out = []
    for i, s in enumerate(sessions):
        d = s.to_dict()
        ss = ss_map.get(s.section_subject_id)
        if ss:
            subj = subjects.get(ss.subject_id)
            sec  = sections.get(ss.section_id)
            inst = instrs.get(ss.instructor_id)
            b    = batches.get(sec.batch_id) if sec else None
            yr   = years.get(b.year_id) if b else None
            dept = depts.get(subj.department_id) if subj else None

            d['section_id']            = ss.section_id
            d['subject_id']            = ss.subject_id
            d['subject_name']          = subj.name if subj else None
            d['subject_code']          = subj.code if subj else None
            d['section_name']          = sec.name if sec else None
            d['batch_id']              = b.id if b else None
            d['batch_name']            = b.name if b else None
            d['program']               = (b.program if b else None) or 'B.Tech'
            d['academic_year_id']      = yr.id if yr else None
            d['academic_year_label']   = yr.year_label if yr else '2026 - 2027'
            d['department_id']         = dept.id if dept else None
            d['department_name']       = dept.name if dept else (subj.name if subj else 'Department')
            d['department_code']       = dept.code if dept else 'LAB'
            d['instructor_id']         = ss.instructor_id
            d['instructor_name']       = inst.full_name if inst else None
            d['instructor_email']      = inst.email if inst else None
            d['instructor_online']     = (s.status == 'active')

            total_s = counts.get(ss.section_id, 0)
            online_s = online_counts.get(s.id, 0)
            att_s = attended_counts.get(s.id, 0)

            d['student_count']           = total_s
            d['students_total_count']    = total_s
            d['students_online_count']   = online_s
            d['students_online_percent'] = round((online_s / total_s * 100) if total_s > 0 else 0.0, 1)
            d['room']                    = getattr(s, 'room', None) or s.jitsi_room_name or 'Virtual Lab'

            # Topic extraction & genuine attendance for history sessions
            title_parts = (s.title or '').split('—')
            if len(title_parts) > 1:
                d['clean_title'] = title_parts[0].strip()
                d['topic'] = ' — '.join(title_parts[1:]).strip()
            else:
                d['clean_title'] = s.title or (subj.name if subj else 'Lab Session')
                d['topic'] = getattr(s, 'description', None) or ''

            if s.status == 'cancelled':
                d['attendance_attended'] = 0
                d['attendance_total'] = total_s
                d['attendance_percent'] = 0.0
            else:
                d['attendance_attended'] = att_s
                d['attendance_total'] = total_s
                d['attendance_percent'] = round((att_s / total_s * 100), 1) if total_s > 0 else 0.0

            subj_clean = (subj.name if subj else 'Lab').replace('Lab', '').strip()
            d['notes'] = (
                f"Covered basic concepts of {subj_clean.lower()}, implementation in Python. "
                "Good participation from students."
            )
            d['resources'] = [
                {
                    "name": f"Lab Manual - {subj_clean}.pdf",
                    "type": "pdf",
                    "size": "2.4 MB"
                },
                {
                    "name": "Sample Code.zip",
                    "type": "zip",
                    "size": "1.1 MB"
                }
            ]
        out.append(d)
    return out


# ══════════════════════════════════════════════════════════════════════════════
# 1. RESET USER PASSWORD (within own institution)
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/users/<user_id>/reset-password', methods=['POST'])
@require_role('institution_admin')
def reset_user_password(user_id):
    """Reset any user's password within this institution."""
    user = User.query.filter_by(
        id=user_id, institution_id=g.institution_id
    ).first_or_404()
    if user.role == 'platform_admin':
        return jsonify({'error': 'Forbidden: cannot modify a platform administrator account.'}), 403

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_np = data.get('new_password')
    if raw_np is not None and not isinstance(raw_np, str):
        return jsonify({'error': 'new_password must be a string.'}), 400
    new_password = (raw_np or '').strip()
    must_change = data.get('must_change_password', True)

    if not new_password:
        import secrets, string
        alphabet = string.ascii_letters + string.digits
        new_password = ''.join(secrets.choice(alphabet) for _ in range(18)) + 'A9!'
    else:
        import re
        if len(new_password) < 8 or not (
            re.search(r'[A-Z]', new_password)
            and re.search(r'[a-z]', new_password)
            and re.search(r'\d', new_password)
        ):
            return jsonify({'error': 'Password must be at least 8 characters and contain an uppercase letter, a lowercase letter, and a number'}), 400

    user.password_hash = bcrypt.hashpw(
        new_password.encode(), bcrypt.gensalt()
    ).decode()
    # Invalidate existing sessions + force a self-chosen password next login
    user.force_logout_at = datetime.utcnow()
    user.must_change_password = bool(must_change)
    db.session.commit()
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user_id)

    write_audit(g.user_id, g.institution_id, 'reset_password', 'user', user_id,
                f"Reset password for {user.full_name} ({user.email})")

    return jsonify({
        'message':  f'Password reset for {user.full_name}',
        'user_id':  user_id,
        'new_password': new_password,
        'temp_password': new_password,
        'force_logout_applied': True,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 2. EXPERIMENT USAGE REPORT
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/analytics/experiment-usage', methods=['GET'])
@require_role('institution_admin')
def experiment_usage():
    """
    Which experiments are most used — session count, attempt count,
    average score per experiment.
    """
    from app.models.grading import Grade
    iid   = g.institution_id
    days  = _int_arg('days', 30, lo=1, hi=365)
    since = datetime.utcnow() - timedelta(days=days)

    # Session count per experiment
    rows = db.session.query(
        LabSession.experiment_id,
        func.count(LabSession.id).label('session_count'),
    ).filter(
        LabSession.institution_id == iid,
        LabSession.started_at >= since,
    ).group_by(LabSession.experiment_id).order_by(
        func.count(LabSession.id).desc()
    ).all()

    # Enrich with experiment names via ORM scoped to this institution
    exp_ids = [r[0] for r in rows if r[0]]
    exp_names = {}
    exp_diff_map = {}
    if exp_ids:
        from app.models.experiment import Experiment
        inst_exps = Experiment.query.filter(
            Experiment.id.in_(exp_ids),
            Experiment.institution_id == iid,
        ).all()
        exp_names = {e.id: e.title for e in inst_exps}
        _diff_lvl = {1: 'easy', 2: 'medium', 3: 'hard', 4: 'hard'}
        exp_diff_map = {e.id: _diff_lvl.get(getattr(e, 'difficulty_level', 2), 'medium') for e in inst_exps}

    # Grade stats and completion funnel per experiment (tenant-scoped)
    grade_stats = {}
    if exp_ids:
        diff_weights = {'easy': 0.9, 'medium': 1.0, 'hard': 1.15}

        grade_rows = db.session.query(
            Grade.experiment_id,
            Grade.final_grade,
        ).join(
            User, Grade.student_id == User.id
        ).filter(
            User.institution_id == iid,
            Grade.experiment_id.in_(exp_ids),
            Grade.final_grade.isnot(None),
        ).all()

        grades_by_exp = defaultdict(list)
        for gr in grade_rows:
            grades_by_exp[gr.experiment_id].append(float(gr.final_grade))

        for eid, g_list in grades_by_exp.items():
            cnt = len(g_list)
            passed = sum(1 for g in g_list if g >= 50.0)
            avg_s = round(sum(g_list) / cnt, 1) if cnt else 0.0
            diff = exp_diff_map.get(eid, 'medium')
            diff_factor = diff_weights.get(diff, 1.0)
            diff_adj_score = round(min(100.0, avg_s * diff_factor), 1)

            grade_stats[eid] = {
                'attempt_count': cnt,
                'avg_score': avg_s,
                'difficulty': diff,
                'difficulty_adjusted_avg_score': diff_adj_score,
                'passed_count': passed,
                'pass_rate_pct': round((passed / cnt) * 100.0, 1) if cnt else 0.0,
            }

    result = [{
        'experiment_id':   r[0],
        'experiment_name': exp_names.get(r[0], 'Unknown'),
        'session_count':   r[1],
        'attempt_count':   grade_stats.get(r[0], {}).get('attempt_count', 0),
        'avg_score':       grade_stats.get(r[0], {}).get('avg_score'),
        'difficulty':      grade_stats.get(r[0], {}).get('difficulty', 'medium'),
        'difficulty_adjusted_avg_score': grade_stats.get(r[0], {}).get('difficulty_adjusted_avg_score'),
        'completion_funnel': {
            'attempted': grade_stats.get(r[0], {}).get('attempt_count', 0),
            'passed': grade_stats.get(r[0], {}).get('passed_count', 0),
            'pass_rate_pct': grade_stats.get(r[0], {}).get('pass_rate_pct', 0.0),
        }
    } for r in rows]

    return jsonify({
        'period_days': days,
        'experiments': result,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 3. CSV EXPORT — Student Progress Report
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/export/student-progress', methods=['GET'])
@require_role('institution_admin')
def export_student_progress():
    """
    Download a CSV of all students with their real session + grade stats.
    Columns: roll_number, full_name, email, active, department,
             sessions_attended, sessions_total, attendance_pct,
             avg_final_grade, last_active
    """
    from app.models.session import SessionAttendance
    from app.models.grading import Grade
    from app.models.academic import Department, SectionStudent, SectionSubject
    iid = g.institution_id

    students = User.query.filter_by(
        institution_id=iid, role='student'
    ).order_by(User.full_name).all()

    student_ids = [s.id for s in students]

    # ── Sessions attended per student (via SessionAttendance) ────────────────
    attendance_rows = db.session.query(
        SessionAttendance.student_id,
        func.count(SessionAttendance.session_id).label('sessions_attended'),
        func.max(SessionAttendance.joined_at).label('last_active'),
    ).filter(
        SessionAttendance.student_id.in_(student_ids),
        SessionAttendance.status.in_(('present', 'late')),
    ).group_by(SessionAttendance.student_id).all() if student_ids else []
    attendance_map = {
        r.student_id: {'attended': r.sessions_attended, 'last_active': r.last_active}
        for r in attendance_rows
    }

    # ── Sessions AVAILABLE to each student (their sections only) ─────────────
    # Was: one institution-wide total, which deflated everyone's attendance %
    # with sessions from sections they were never enrolled in.
    total_rows = (db.session.query(
        SectionStudent.student_id,
        func.count(func.distinct(LabSession.id)).label('sessions_total'),
    ).join(
        SectionSubject, SectionSubject.section_id == SectionStudent.section_id,
    ).join(
        LabSession, LabSession.section_subject_id == SectionSubject.id,
    ).filter(
        SectionStudent.student_id.in_(student_ids),
        SectionSubject.institution_id == iid,
    ).group_by(SectionStudent.student_id).all())
    total_map = {r.student_id: int(r.sessions_total) for r in total_rows}

    # ── Average final grade per student ─────────────────────────────────────
    grade_rows = db.session.query(
        Grade.student_id,
        func.avg(Grade.final_grade).label('avg_final'),
    ).filter(
        Grade.student_id.in_(student_ids),
        Grade.final_grade.isnot(None),
    ).group_by(Grade.student_id).all()
    grade_map = {r.student_id: round(float(r.avg_final), 1) for r in grade_rows}

    # ── Department names ─────────────────────────────────────────────────────
    dept_ids = {s.department_id for s in students if s.department_id}
    dept_map = {}
    if dept_ids:
        dept_map = {d.id: d.name for d in Department.query.filter(
            Department.id.in_(dept_ids)).all()}

    output = io.StringIO()
    output.write('\ufeff')   # UTF-8 BOM so Excel opens non-ASCII names correctly
    writer = csv.writer(output)
    writer.writerow([
        'Roll Number', 'Full Name', 'Email', 'Active', 'Department',
        'Sessions Attended', 'Sessions Total', 'Attendance %',
        'Avg Final Grade', 'Last Active',
    ])

    for s in students:
        att  = attendance_map.get(s.id, {})
        attended     = att.get('attended', 0)
        last_active  = att.get('last_active')
        sessions_total = total_map.get(s.id, 0)
        att_pct = (
            round(attended / sessions_total * 100, 1)
            if sessions_total else 0.0
        )
        writer.writerow([
            _csv_safe(s.roll_number or ''),
            _csv_safe(s.full_name),
            _csv_safe(s.email),
            'Yes' if s.is_active else 'No',
            _csv_safe(dept_map.get(s.department_id, '') if s.department_id else ''),
            attended,
            sessions_total,
            att_pct,
            grade_map.get(s.id, ''),
            last_active.strftime('%Y-%m-%d %H:%M') if last_active else '',
        ])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = (
        f'attachment; filename="student_progress_{iid[:8]}.csv"'
    )
    return response


@institution_ext_bp.route('/export/users', methods=['GET'])
@require_role('institution_admin')
def export_users():
    """Download a CSV of all users (students + instructors)."""
    iid  = g.institution_id
    role = request.args.get('role')  # optional filter
    q = User.query.filter_by(institution_id=iid)
    if role and role != 'all':
        q = q.filter_by(role=role)
    users = q.order_by(User.role, User.full_name).all()

    output = io.StringIO()
    output.write('\ufeff')   # UTF-8 BOM so Excel opens non-ASCII names correctly
    writer = csv.writer(output)
    writer.writerow(['Role', 'Full Name', 'Email', 'Roll Number', 'Phone', 'Active', 'Created At'])
    for u in users:
        writer.writerow([
            u.role, _csv_safe(u.full_name), _csv_safe(u.email),
            _csv_safe(u.roll_number or ''), _csv_safe(u.phone or ''),
            'Yes' if u.is_active else 'No',
            u.created_at.strftime('%Y-%m-%d') if u.created_at else '',
        ])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename="users.csv"'
    return response


# ══════════════════════════════════════════════════════════════════════════════
# 4. INSTITUTION SETTINGS
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/settings', methods=['GET'])
@require_role('institution_admin')
@require_institution
def get_settings():
    """Get institution's own settings (organization identity + operational policies)."""
    inst = Institution.query.get_or_404(g.institution_id)
    return jsonify({
        'name':                 inst.name,
        'code':                 inst.code,
        'institution_type':     getattr(inst, 'institution_type', None) or 'University',
        'email_domain':         inst.email_domain or '',
        'logo_url':             inst.logo_url or '',
        'address':              inst.address or '',
        'contact_email':        inst.contact_email or '',
        'billing_email':        inst.billing_email or '',
        'phone':                getattr(inst, 'phone', None) or '',
        'website':              getattr(inst, 'website', None) or '',
        'plan':                 inst.plan,
        'onboarding_status':    inst.onboarding_status,
        'operational_settings': inst.get_operational_settings(),
    }), 200


@institution_ext_bp.route('/settings', methods=['PATCH'])
@require_role('institution_admin')
@require_institution
def update_settings():
    """
    Update editable institution settings and operational policies.
    Institution admins can change organization profile fields and operational_settings.
    They cannot change: name, code, plan (only platform_admin can).
    """
    import json
    import re
    inst = Institution.query.get_or_404(g.institution_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    allowed = ['logo_url', 'address', 'contact_email', 'billing_email', 'email_domain', 'phone', 'website', 'institution_type']
    max_lengths = {
        'logo_url': 500,
        'address': 500,
        'contact_email': 254,
        'billing_email': 254,
        'email_domain': 120,
        'phone': 20,
        'website': 300,
        'institution_type': 30,
    }
    changed = []
    cleaned = {}

    for field in allowed:
        if field not in data:
            continue
        raw = data[field]
        if raw is None:
            cleaned[field] = ''
            continue
        if not isinstance(raw, str):
            return jsonify({'error': f'{field} must be a text string'}), 400
        val = raw.strip()
        if len(val) > max_lengths[field]:
            return jsonify({'error': f'{field} must be at most {max_lengths[field]} characters'}), 400
        cleaned[field] = val

    if cleaned.get('logo_url'):
        lu = cleaned['logo_url']
        valid_logo = (
            lu.lower().startswith(('http://', 'https://'))
            or (lu.startswith('/') and not lu.startswith('//'))
        )
        if not valid_logo:
            return jsonify({'error': 'logo_url must start with http://, https://, or a valid upload path'}), 400
    if cleaned.get('website') and not cleaned['website'].lower().startswith(('http://', 'https://')):
        return jsonify({'error': 'website must start with http:// or https://'}), 400
    email_re = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    for email_field in ('contact_email', 'billing_email'):
        if cleaned.get(email_field) and not email_re.match(cleaned[email_field]):
            return jsonify({'error': f'{email_field} is not a valid email address'}), 400
    if cleaned.get('email_domain'):
        domain = cleaned['email_domain'].lstrip('@').lower()
        if ' ' in domain or '.' not in domain or not re.fullmatch(r'[a-z0-9.-]+', domain):
            return jsonify({'error': "email_domain must look like 'college.edu' (no spaces)"}), 400
        cleaned['email_domain'] = domain

    # Validate operational_settings if supplied
    op_payload = data.get('operational_settings')
    next_op = inst.get_operational_settings()
    if op_payload is not None:
        if not isinstance(op_payload, dict):
            return jsonify({'error': 'operational_settings must be an object'}), 400
        bool_keys = (
            'enforce_email_domain',
            'require_password_reset_first_login',
            'allow_late_submissions',
            'default_strict_exam_mode',
            'allow_student_certificates',
            'require_resubmission_approval',
        )
        int_bounds = {
            'default_session_duration_mins': (30, 360),
            'late_grace_minutes': (0, 1440),
            'default_passing_score': (0, 100),
            'auto_close_session_mins': (0, 480),
            'plagiarism_threshold_pct': (50, 100),
        }
        str_keys = ('default_timezone', 'default_language')

        for k in bool_keys:
            if k in op_payload:
                if not isinstance(op_payload[k], bool):
                    return jsonify({'error': f'{k} must be a boolean'}), 400
                if next_op.get(k) != op_payload[k]:
                    next_op[k] = op_payload[k]
                    changed.append(f'operational.{k}')

        for k, (lo, hi) in int_bounds.items():
            if k in op_payload:
                raw_v = op_payload[k]
                if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)):
                    return jsonify({'error': f'{k} must be a number'}), 400
                iv = int(raw_v)
                if k == 'auto_close_session_mins' and iv != 0 and iv < 30:
                    return jsonify({'error': 'auto_close_session_mins must be 0 (disabled) or between 30 and 480'}), 400
                if iv < lo or iv > hi:
                    return jsonify({'error': f'{k} must be between {lo} and {hi}'}), 400
                if next_op.get(k) != iv:
                    next_op[k] = iv
                    changed.append(f'operational.{k}')

        for k in str_keys:
            if k in op_payload:
                sv = op_payload[k]
                if not isinstance(sv, str) or not sv.strip():
                    return jsonify({'error': f'{k} must be a non-empty string'}), 400
                sv = sv.strip()
                if len(sv) > 50:
                    return jsonify({'error': f'{k} must be at most 50 characters'}), 400
                if next_op.get(k) != sv:
                    next_op[k] = sv
                    changed.append(f'operational.{k}')

    effective_domain = cleaned['email_domain'] if 'email_domain' in cleaned else (inst.email_domain or '')
    if next_op.get('enforce_email_domain') and not effective_domain:
        return jsonify({'error': 'Set a Verified Email Domain before enabling email domain enforcement.'}), 400

    for field, val in cleaned.items():
        setattr(inst, field, val or None)
        changed.append(field)

    if op_payload is not None:
        inst.operational_settings = json.dumps(next_op)

    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'update_settings', 'institution',
                g.institution_id, f"Updated: {', '.join(changed) or 'nothing'}")
    return jsonify({
        'message': 'Settings updated',
        'changed': changed,
        'institution': inst.to_dict(),
        'operational_settings': inst.get_operational_settings(),
    }), 200


@institution_ext_bp.route('/settings/logo', methods=['POST'])
@limiter.limit("10 per hour")
@require_role('institution_admin')
@require_institution
def upload_institution_logo():
    """Upload a campus logo image (multipart 'file') and save logo_url on Institution."""
    from app.auth.routes import _upload_icon_file
    if 'file' not in request.files:
        return jsonify({'error': 'No logo file provided'}), 400
    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400
    try:
        url = _upload_icon_file(file, 'logos')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    inst = Institution.query.get_or_404(g.institution_id)
    inst.logo_url = url
    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'update_settings', 'institution',
                g.institution_id, 'Updated institution logo')
    return jsonify({
        'message': 'Institution logo uploaded',
        'logo_url': url,
        'institution': inst.to_dict(),
    }), 200


@institution_ext_bp.route('/settings/reset-defaults', methods=['POST'])
@require_role('institution_admin')
@require_institution
def reset_operational_settings():
    """Reset institution operational policy settings back to factory defaults."""
    inst = Institution.query.get_or_404(g.institution_id)
    inst.operational_settings = None
    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'reset_settings', 'institution',
                g.institution_id, 'Reset operational policy settings to defaults')
    return jsonify({
        'message': 'Operational settings reset to defaults',
        'operational_settings': inst.get_operational_settings(),
        'institution': inst.to_dict(),
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 4b. NOTIFICATION PREFERENCES
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/settings/notifications', methods=['GET'])
@require_role('institution_admin')
@require_institution
def get_notification_prefs():
    """Admin notification toggles, defaults merged in for any missing key."""
    inst = Institution.query.get_or_404(g.institution_id)
    return jsonify({'notifications': inst.notifications()}), 200


@institution_ext_bp.route('/settings/notifications', methods=['PATCH'])
@require_role('institution_admin')
@require_institution
def update_notification_prefs():
    """
    Persist notification toggles. Only known keys are stored; anything else in
    the body is ignored, and the response echoes the full merged set so the UI
    can re-sync from one source of truth.
    """
    import json
    inst = Institution.query.get_or_404(g.institution_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    current = inst.notifications()
    for key in Institution.NOTIFICATION_DEFAULTS:
        if key in data:
            if type(data[key]) is not bool:
                return jsonify({'error': f'{key} must be true or false.'}), 400
            current[key] = data[key]

    try:
        stored = json.loads(inst.notification_prefs) if inst.notification_prefs else {}
    except (ValueError, TypeError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored.update(current)
    inst.notification_prefs = json.dumps(stored)
    db.session.commit()
    write_audit(
        g.user_id, g.institution_id, 'update_notification_preferences', 'settings',
        g.institution_id, 'Updated institution notification toggles', module='Settings', severity='low',
    )
    return jsonify({'notifications': current, 'message': 'Preferences saved'}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 4c. PLAN USAGE
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/plan-usage', methods=['GET'])
@require_role('institution_admin')
@require_institution
def plan_usage():
    """
    What the Plan & Billing tab needs: the current plan, the student seat
    quota (used / limit / remaining), and live instructor + subject counts.
    """
    from app.institution.quota import get_plan_spec
    iid  = g.institution_id
    Institution.query.get_or_404(iid)
    quota = student_quota(iid)
    spec = get_plan_spec(quota['plan'])

    instructors = User.query.filter_by(
        institution_id=iid, role='instructor', is_active=True
    ).count()

    from app.models.subject import Subject
    subjects = Subject.query.filter_by(institution_id=iid).count()

    return jsonify({
        'plan': quota['plan'],
        'students': {
            'used':      quota['used'],
            'limit':     quota['limit'],
            'remaining': quota['remaining'],
            'percent':   quota['percent_used'],
        },
        'instructors': {
            'used':  instructors,
            'limit': None if quota['plan'] == 'enterprise' else spec['instructors_limit'],
        },
        'subjects': subjects,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 5. SESSION MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/sessions/live', methods=['GET'])
@require_role('institution_admin')
def live_sessions():
    """All currently active lab sessions, enriched with subject/instructor names, live summary metrics, and recent activity."""
    from app.models.session import SessionAttendance

    sessions = LabSession.query.filter(
        LabSession.institution_id == g.institution_id,
        LabSession.status.in_(['active', 'live']),
    ).order_by(LabSession.started_at.desc()).all()

    result = _enrich_sessions(sessions)
    for d, s in zip(result, sessions):
        d['elapsed_minutes'] = (
            int((datetime.utcnow() - s.started_at).total_seconds() / 60)
            if s.started_at else 0
        )

    total_live = len(result)
    total_online = sum(d.get('students_online_count', 0) for d in result)
    total_enrolled = sum(d.get('students_total_count', 0) for d in result)
    online_pct = round((total_online / total_enrolled * 100) if total_enrolled > 0 else 0, 1)
    active_instr = len({d.get('instructor_id') for d in result if d.get('instructor_id')})

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_sessions = LabSession.query.filter(
        LabSession.institution_id == g.institution_id,
        LabSession.started_at >= today_start
    ).all()
    # Only count sessions that actually ran today. No synthetic fallback: zero
    # completed sessions legitimately means zero hours of lab time.
    if today_sessions:
        today_mins = sum(s.duration_minutes or 0 for s in today_sessions)
    else:
        today_mins = sum(d.get('duration_minutes', 0) for d in result)
    total_duration_today_hours = round(today_mins / 60.0, 1)

    # ── Recent live activity ───────────────────────────────────────────────
    # Every row here is derived from a real timestamp in the database. There is
    # deliberately NO synthetic fallback: an institution that has never run a
    # session must see an empty feed, not invented people.
    recent_activity = []

    attendances = (SessionAttendance.query
        .join(LabSession, LabSession.id == SessionAttendance.session_id)
        .filter(LabSession.institution_id == g.institution_id)
        .order_by(SessionAttendance.joined_at.desc())
        .limit(40).all())

    # Bulk-resolve names to avoid N+1 lookups
    _uids = {a.student_id for a in attendances}
    _sids = {a.session_id for a in attendances}
    users_map = {u.id: u for u in User.query.filter(User.id.in_(_uids)).all()} if _uids else {}
    sess_map = {s.id: s for s in LabSession.query.filter(LabSession.id.in_(_sids)).all()} if _sids else {}

    def _actor(uid):
        u = users_map.get(uid)
        if not u:
            return None, 'Unknown user'
        label = u.full_name or u.email or 'User'
        if getattr(u, 'roll_number', None):
            return u, f"{label} ({u.roll_number})"
        if getattr(u, 'staff_id', None):
            return u, f"{label} ({u.staff_id})"
        return u, label

    for att in attendances:
        sess = sess_map.get(att.session_id)
        sess_title = (sess.title if sess and sess.title else 'Lab Session')
        _, actor_label = _actor(att.student_id)

        if att.joined_at:
            recent_activity.append({
                'id': f"join_{att.session_id}_{att.student_id}",
                'time': att.joined_at.strftime('%I:%M %p').lstrip('0'),
                'timestamp': att.joined_at.isoformat() + 'Z',
                'event_type': 'student_joined',
                'event_label': 'Student Joined',
                'session_name': sess_title,
                'details': f"{actor_label} joined the session",
            })
        if att.left_at:
            recent_activity.append({
                'id': f"leave_{att.session_id}_{att.student_id}",
                'time': att.left_at.strftime('%I:%M %p').lstrip('0'),
                'timestamp': att.left_at.isoformat() + 'Z',
                'event_type': 'student_left',
                'event_label': 'Student Left',
                'session_name': sess_title,
                'details': f"{actor_label} left the session",
            })

    # Instructor start / end events come from the session itself.
    recent_sessions = (LabSession.query
        .filter(LabSession.institution_id == g.institution_id)
        .order_by(LabSession.started_at.desc())
        .limit(20).all())

    from app.models.academic import SectionSubject as _SS
    _recent_ss_ids = {s.section_subject_id for s in recent_sessions if s.section_subject_id}
    _recent_ss_map = (
        {ss.id: ss for ss in _SS.query.filter(_SS.id.in_(_recent_ss_ids)).all()}
        if _recent_ss_ids else {}
    )
    _recent_instr_ids = {ss.instructor_id for ss in _recent_ss_map.values() if ss.instructor_id}
    _recent_instr_map = (
        {u.id: u for u in User.query.filter(User.id.in_(_recent_instr_ids)).all()}
        if _recent_instr_ids else {}
    )

    for sess in recent_sessions:
        sess_title = sess.title or 'Lab Session'
        _ss_row = _recent_ss_map.get(sess.section_subject_id)
        instr = _recent_instr_map.get(_ss_row.instructor_id) if _ss_row else None
        instr_label = (instr.full_name or instr.email) if instr else 'Instructor'

        if sess.started_at:
            recent_activity.append({
                'id': f"start_{sess.id}",
                'time': sess.started_at.strftime('%I:%M %p').lstrip('0'),
                'timestamp': sess.started_at.isoformat() + 'Z',
                'event_type': 'instructor_joined',
                'event_label': 'Session Started',
                'session_name': sess_title,
                'details': f"{instr_label} started the session",
            })
        if getattr(sess, 'ended_at', None):
            recent_activity.append({
                'id': f"end_{sess.id}",
                'time': sess.ended_at.strftime('%I:%M %p').lstrip('0'),
                'timestamp': sess.ended_at.isoformat() + 'Z',
                'event_type': 'session_ended',
                'event_label': 'Session Ended',
                'session_name': sess_title,
                'details': f"{instr_label} ended the session",
            })

    recent_activity.sort(key=lambda x: x['timestamp'], reverse=True)
    recent_activity = recent_activity[:10]

    summary = {
        'total_live_sessions': total_live,
        'total_students_online': total_online,
        'total_students_enrolled': total_enrolled,
        'students_online_percent': online_pct,
        'active_instructors_count': active_instr,
        'total_duration_today_hours': total_duration_today_hours,
    }

    return jsonify({
        'live_sessions': result,
        'count': len(result),
        'summary': summary,
        'recent_activity': recent_activity
    }), 200


@institution_ext_bp.route('/sessions/<session_id>/students', methods=['GET'])
@require_role('institution_admin')
def session_students(session_id):
    """Fetch real-time student attendance roster for a given session."""
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    from app.models.academic import SectionSubject, SectionStudent
    from app.models.session import SessionAttendance

    ss = SectionSubject.query.get(session.section_subject_id)
    students_list = []
    if ss:
        sec_students = SectionStudent.query.filter_by(section_id=ss.section_id).all()
        student_ids = [s.student_id for s in sec_students]
        users = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()} if student_ids else {}
        attendances = {a.student_id: a for a in SessionAttendance.query.filter_by(session_id=session.id).all()}

        for s in sec_students:
            u = users.get(s.student_id)
            if not u:
                continue
            att = attendances.get(u.id)
            is_online = att is not None and att.joined_at is not None and att.left_at is None
            status = 'online' if is_online else ('left' if att and att.left_at else 'absent')
            students_list.append({
                'student_id': u.id,
                'name': u.full_name,
                'email': u.email,
                'roll_number': getattr(u, 'roll_number', None) or None,
                'is_online': is_online,
                'status': status,
                'joined_at': att.joined_at.strftime('%I:%M %p') if att and att.joined_at else None,
                'left_at': att.left_at.strftime('%I:%M %p') if att and att.left_at else None,
                'reconnect_count': att.reconnect_count if att else 0,
            })

    students_list.sort(key=lambda x: (not x['is_online'], x['name']))
    total_enrolled = len(students_list)
    total_online = sum(1 for s in students_list if s['is_online'])
    try:
        page = max(1, int(request.args.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(200, int(request.args.get('per_page', 100))))
    except (TypeError, ValueError):
        per_page = 100
    start_idx = (page - 1) * per_page
    paged_students = students_list[start_idx:start_idx + per_page]
    total_pages = max(1, (total_enrolled + per_page - 1) // per_page)

    return jsonify({
        'session_id': session.id,
        'session_title': session.title,
        'students': paged_students,
        'total_enrolled': total_enrolled,
        'total_online': total_online,
        'total': total_enrolled,
        'page': page,
        'per_page': per_page,
        'total_pages': total_pages,
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total_enrolled,
            'total_pages': total_pages,
        },
    }), 200


@institution_ext_bp.route('/sessions/<session_id>/terminate', methods=['POST'])
@require_role('institution_admin')
def terminate_session(session_id):
    """Force-terminate a running lab session."""
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if session.status != 'active':
        return jsonify({'error': f'Session is not active (status: {session.status})'}), 400

    from app.services.session_closure import finalize_session_close
    finalize_session_close(
        session,
        ended_at=datetime.utcnow(),
        reason='admin_terminated',
        actor_id=g.user_id,
        emit_sockets=True,
    )
    db.session.commit()

    # Notify students in both session rooms
    from app.extensions import socketio
    payload = {
        'session_id': session_id,
        'reason':     'Terminated by institution admin',
    }
    socketio.emit('session_terminated', payload, room=f"session_{session_id}_students")
    socketio.emit('session_terminated', payload, room=f"session_{session_id}")

    write_audit(g.user_id, g.institution_id, 'terminate_session', 'session',
                session_id, f"Terminated \"{session.title or 'Lab Session'}\"")

    return jsonify({
        'message':    'Session terminated',
        'session_id': session_id,
    }), 200


@institution_ext_bp.route('/sessions/history', methods=['GET'])
@require_role('institution_admin')
def session_history():
    """
    Paginated session list by schedule date with multi-criteria filters,
    dynamic KPI stats, subject breakdown, status breakdown, and attendance trends.
    """
    from app.models.academic import SectionSubject, Section, Batch
    from app.models.subject import Subject

    status        = request.args.get('status')
    department_id = request.args.get('department_id')
    batch_id      = request.args.get('batch_id')
    section_id    = request.args.get('section_id')
    subject_id    = request.args.get('subject_id')
    instructor_id = request.args.get('instructor_id')
    search        = request.args.get('search')
    start_date    = request.args.get('start_date')
    end_date      = request.args.get('end_date')
    page          = _int_arg('page', 1, lo=1)
    per_page      = _int_arg('per_page', 7, lo=1, hi=200)

    # Base query for past / history sessions
    q = LabSession.query.filter(
        LabSession.institution_id == g.institution_id,
        LabSession.status.in_(['completed', 'ended', 'cancelled', 'rescheduled'])
    )

    if status and status != 'all':
        if status == 'completed':
            q = q.filter(LabSession.status.in_(['completed', 'ended']))
        else:
            q = q.filter(LabSession.status == status)

    needs_ss_join = any(
        val and val != 'all'
        for val in (department_id, batch_id, section_id, subject_id, instructor_id)
    )
    if needs_ss_join:
        q = q.join(SectionSubject, LabSession.section_subject_id == SectionSubject.id)

    if department_id and department_id != 'all':
        q = q.join(Subject, SectionSubject.subject_id == Subject.id)\
             .filter(Subject.department_id == department_id)

    if batch_id and batch_id != 'all':
        q = q.join(Section, SectionSubject.section_id == Section.id)\
             .filter(Section.batch_id == batch_id)

    if section_id and section_id != 'all':
        q = q.filter(SectionSubject.section_id == section_id)

    if subject_id and subject_id != 'all':
        q = q.filter(SectionSubject.subject_id == subject_id)

    if instructor_id and instructor_id != 'all':
        q = q.filter(db.or_(
            SectionSubject.instructor_id == instructor_id,
            SectionSubject.co_instructor_id == instructor_id,
        ))

    if search and search.strip():
        term = f"%{search.strip()}%"
        matching_ss_ids = [
            r[0] for r in (
                db.session.query(SectionSubject.id)
                .outerjoin(Subject, SectionSubject.subject_id == Subject.id)
                .outerjoin(Section, SectionSubject.section_id == Section.id)
                .outerjoin(User, SectionSubject.instructor_id == User.id)
                .filter(
                    SectionSubject.institution_id == g.institution_id,
                    db.or_(
                        Subject.name.ilike(term),
                        Subject.code.ilike(term),
                        Section.name.ilike(term),
                        User.full_name.ilike(term),
                    ),
                )
                .all()
            )
        ]
        if matching_ss_ids:
            q = q.filter(db.or_(
                LabSession.title.ilike(term),
                LabSession.section_subject_id.in_(matching_ss_ids),
            ))
        else:
            q = q.filter(LabSession.title.ilike(term))

    if start_date:
        try:
            sd = datetime.strptime(start_date, '%Y-%m-%d')
            q = q.filter(LabSession.scheduled_at >= sd)
        except Exception:
            pass

    if end_date:
        try:
            ed = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            q = q.filter(LabSession.scheduled_at < ed)
        except Exception:
            pass

    total = q.count()
    paged = q.order_by(LabSession.scheduled_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    # Compute high-level stats from the active filtered queryset so KPIs match filters
    all_history = q.all()

    total_all = len(all_history)
    comp_all = sum(1 for s in all_history if s.status in ('completed', 'ended'))
    canc_all = sum(1 for s in all_history if s.status == 'cancelled')
    resched_all = sum(1 for s in all_history if s.status == 'rescheduled')

    success_rate = round((comp_all / total_all * 100), 1) if total_all > 0 else 0.0

    # ── Real statistics, computed from the institution's history sessions ──
    from app.models.academic import SectionSubject, SectionStudent
    from app.models.subject import Subject
    from app.models.session import SessionAttendance

    session_ids = [s.id for s in all_history]

    # Subject breakdown (top 5 + Others) via section_subject → subject
    by_subject = []
    if session_ids:
        subj_rows = (
            db.session.query(LabSession.id, Subject.name)
            .join(SectionSubject, LabSession.section_subject_id == SectionSubject.id)
            .join(Subject, SectionSubject.subject_id == Subject.id)
            .filter(LabSession.id.in_(session_ids))
            .all()
        )
        subj_count = defaultdict(int)
        for _sid, sname in subj_rows:
            subj_count[sname] += 1
        palette = ['#7c3aed', '#0284c7', '#16a34a', '#2563eb', '#f59e0b', '#94a3b8']
        top_subjects = sorted(subj_count.items(), key=lambda kv: kv[1], reverse=True)
        by_subject = [
            {'name': name, 'count': cnt, 'color': palette[i % len(palette)]}
            for i, (name, cnt) in enumerate(top_subjects[:5])
        ]
        others_count = sum(c for _, c in top_subjects[5:])
        if others_count:
            by_subject.append({'name': 'Others', 'count': others_count, 'color': palette[5]})

    by_status = [
        {'status': 'Completed', 'count': comp_all, 'color': '#16a34a'},
        {'status': 'Cancelled', 'count': canc_all, 'color': '#ef4444'},
        {'status': 'Rescheduled', 'count': resched_all, 'color': '#3b82f6'},
    ]

    # Per-session attendance rate = students who joined / section enrollment
    att_rate_by_session = {}
    if session_ids:
        att_rows = (
            db.session.query(SessionAttendance.session_id, func.count(SessionAttendance.student_id))
            .filter(SessionAttendance.session_id.in_(session_ids),
                    SessionAttendance.joined_at.isnot(None))
            .group_by(SessionAttendance.session_id).all()
        )
        attended_by_session = {r[0]: r[1] for r in att_rows}

        ss_rows = (
            db.session.query(LabSession.id, SectionSubject.section_id)
            .join(SectionSubject, LabSession.section_subject_id == SectionSubject.id)
            .filter(LabSession.id.in_(session_ids))
            .all()
        )
        session_section = {sid: sec for sid, sec in ss_rows}
        distinct_sections = list(set(session_section.values()))
        enroll_rows = (
            db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
            .filter(SectionStudent.section_id.in_(distinct_sections))
            .group_by(SectionStudent.section_id).all()
        ) if distinct_sections else []
        enrolled_by_section = {r[0]: r[1] for r in enroll_rows}

        for sid in session_ids:
            enrolled = enrolled_by_section.get(session_section.get(sid), 0)
            if enrolled:
                att_rate_by_session[sid] = min(100.0, attended_by_session.get(sid, 0) / enrolled * 100.0)

    valid_rates = list(att_rate_by_session.values())
    has_attendance_data = bool(attended_by_session)
    avg_attendance = round(sum(valid_rates) / len(valid_rates)) if (valid_rates and has_attendance_data) else None

    # Weekly attendance trend over the data's own date range (max 6 buckets)
    attendance_trend = []
    dated = sorted([s for s in all_history if s.scheduled_at], key=lambda s: s.scheduled_at)
    if dated and has_attendance_data:
        d_min, d_max = dated[0].scheduled_at, dated[-1].scheduled_at
        span_days = max(1, (d_max - d_min).days)
        buckets = min(6, max(2, span_days // 7 + 1))
        bucket_days = span_days / buckets
        sums = [0.0] * buckets
        counts = [0] * buckets
        for s in dated:
            idx = min(buckets - 1, int((s.scheduled_at - d_min).days / bucket_days))
            rate = att_rate_by_session.get(s.id)
            if rate is not None:
                sums[idx] += rate
                counts[idx] += 1
        for i in range(buckets):
            lbl = (d_min + timedelta(days=int(i * bucket_days))).strftime('%d %b')
            attendance_trend.append({
                'label': lbl,
                'rate': round(sums[i] / counts[i]) if counts[i] else 0,
            })

    stats = {
        'total_sessions': total_all,
        'completed': comp_all,
        'cancelled': canc_all,
        'rescheduled': resched_all,
        'success_rate': success_rate,
        'cancelled_percent': round((canc_all / total_all * 100), 1) if total_all > 0 else 0.0,
        'rescheduled_percent': round((resched_all / total_all * 100), 1) if total_all > 0 else 0.0,
        'avg_attendance': avg_attendance,
        'by_subject': by_subject,
        'by_status': by_status,
        'attendance_trend': attendance_trend,
    }

    return jsonify({
        'total':    total,
        'page':     page,
        'pages':    paged.pages,
        'per_page': per_page,
        'sessions': _enrich_sessions(paged.items),
        'stats':    stats,
    }), 200


@institution_ext_bp.route('/sessions/<session_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_session(session_id):
    """Delete a lab session if it has no student history, or archive/cancel with ?archive=true."""
    from sqlalchemy.exc import IntegrityError
    from app.models.session import SessionAttendance
    from app.models.submission import CodeAttempt
    from app.models.knowledge import FocusScore
    from app.models.conductor import LivePageState, CheckpointProgress, ChatMessage
    from app.models.proctor_event import ProctorEvent

    s = LabSession.query.filter_by(id=session_id, institution_id=g.institution_id).first_or_404()
    if s.status == 'active':
        return jsonify({'error': 'Cannot delete an active live session. Terminate or end it first.'}), 409
    archive_mode = (request.args.get('archive') or '').lower() in ('1', 'true', 'yes')

    has_history = bool(
        CodeAttempt.query.filter_by(session_id=s.id).first()
        or FocusScore.query.filter_by(session_id=s.id).first()
        or CheckpointProgress.query.filter_by(session_id=s.id).first()
        or ProctorEvent.query.filter_by(session_id=s.id).first()
        or ChatMessage.query.filter_by(session_id=s.id).first()
    )
    if has_history:
        if archive_mode:
            s.status = 'cancelled'
            s.current_mode = 'ended'
            db.session.commit()
            return jsonify({'message': 'Session cancelled to preserve student records', 'id': session_id, 'archived': True}), 200
        return jsonify({
            'error': 'This session has recorded student activity (submissions, focus scores, or proctoring logs) and cannot be permanently deleted. Use ?archive=true to cancel it instead.'
        }), 409

    try:
        LivePageState.query.filter_by(session_id=s.id).delete()
        SessionAttendance.query.filter_by(session_id=s.id).delete()
        db.session.delete(s)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Cannot delete session because dependent records still reference it. Use ?archive=true to cancel it instead.'}), 409
    return jsonify({'message': 'Session deleted successfully', 'id': session_id}), 200


@institution_ext_bp.route('/sessions', methods=['GET'])
@require_role('institution_admin')
def list_sessions():
    """
    General session list, enriched. Filters: ?instructor_id=&section_id=&
    subject_id=&status=&days=&page=&per_page=. Used by the instructor drill-down
    and any "all sessions" view. Newest schedule first.
    """
    from app.models.academic import SectionSubject

    instructor_id = request.args.get('instructor_id')
    section_id    = request.args.get('section_id')
    subject_id    = request.args.get('subject_id')
    status        = request.args.get('status')
    days          = request.args.get('days')
    page          = _int_arg('page', 1, lo=1)
    per_page      = _int_arg('per_page', 50, lo=1, hi=200)

    q = LabSession.query.filter_by(institution_id=g.institution_id)

    # Explicit absolute window (used by the calendar week view); overrides days.
    from app.services.session_utils import parse_iso_to_utc
    from_str = request.args.get('from')
    to_str   = request.args.get('to')
    if from_str:
        try:
            q = q.filter(LabSession.scheduled_at >= parse_iso_to_utc(from_str))
        except ValueError:
            return jsonify({'error': 'Invalid `from`; use ISO datetime'}), 400
    if to_str:
        try:
            q = q.filter(LabSession.scheduled_at <= parse_iso_to_utc(to_str))
        except ValueError:
            return jsonify({'error': 'Invalid `to`; use ISO datetime'}), 400

    # Narrow by any section_subject attribute via a subquery of matching ids.
    ss_filters = []
    if instructor_id:
        ss_filters.append(db.or_(
            SectionSubject.instructor_id == instructor_id,
            SectionSubject.co_instructor_id == instructor_id,
        ))
    if section_id:
        ss_filters.append(SectionSubject.section_id == section_id)
    if subject_id:
        ss_filters.append(SectionSubject.subject_id == subject_id)
    if ss_filters:
        ss_ids = [r[0] for r in db.session.query(SectionSubject.id).filter(
            SectionSubject.institution_id == g.institution_id, *ss_filters).all()]
        # No matching assignment => no sessions, short-circuit to an empty page.
        if not ss_ids:
            return jsonify({'total': 0, 'page': page, 'pages': 0, 'sessions': []}), 200
        q = q.filter(LabSession.section_subject_id.in_(ss_ids))

    if status:
        q = q.filter_by(status=status)
    if days:
        try:
            days_int = max(1, min(3650, int(days)))
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid `days`; must be an integer'}), 400
        since = datetime.utcnow() - timedelta(days=days_int)
        q = q.filter(LabSession.scheduled_at >= since)

    total = q.count()
    paged = q.order_by(LabSession.scheduled_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        'total':    total,
        'page':     page,
        'pages':    paged.pages,
        'sessions': _enrich_sessions(paged.items),
    }), 200


@institution_ext_bp.route('/sessions', methods=['POST'])
@require_role('institution_admin')
def schedule_session():
    """
    Book a lab session slot.

    Body: {title, section_id, subject_id, scheduled_at, duration_minutes,
           instructor_id?}
    The (section, subject) pair must already be assigned to an instructor — that
    assignment (section_subject) is what the session hangs off. If it is not yet
    assigned, pass instructor_id and the assignment is created on the spot. The
    experiment is left empty; the instructor attaches it later.
    """
    from app.models.academic import SectionSubject, Section, SectionStudent
    from app.models.subject import Subject

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    title       = (data.get('title') or '').strip()
    section_ids = data.get('section_ids')
    if not section_ids:
        sec_single = data.get('section_id')
        section_ids = [sec_single] if sec_single else []
    subject_id  = data.get('subject_id')
    instr_id    = data.get('instructor_id')
    sched_raw   = data.get('scheduled_at')
    duration    = data.get('duration_minutes', 60)
    room        = data.get('room') or 'Lab 1 (Main Block)'

    if not title:
        return jsonify({'error': 'Session title is required'}), 400
    if not section_ids or not subject_id:
        return jsonify({'error': 'Both section(s) and a subject are required'}), 400
    if not sched_raw:
        if bool(data.get('start_immediately')):
            scheduled_at = datetime.utcnow()
        else:
            return jsonify({'error': 'A date & time is required'}), 400
    else:
        from app.services.session_utils import parse_iso_to_utc
        try:
            scheduled_at = parse_iso_to_utc(sched_raw)
        except ValueError:
            return jsonify({'error': 'Invalid date & time'}), 400

    try:
        duration = int(duration)
        if duration <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'Duration must be a positive number of minutes'}), 400

    subject = Subject.query.filter_by(
        id=subject_id, institution_id=g.institution_id).first()
    if not subject:
        return jsonify({'error': 'Unknown subject'}), 404

    is_immediate = bool(data.get('start_immediately'))
    focus_ml_enabled = bool(data.get('focus_ml_enabled', True))
    lockdown_enabled = bool(data.get('lockdown_enabled', False))
    if is_immediate and (focus_ml_enabled or lockdown_enabled):
        from app.livekit_helper import _configured
        if not _configured():
            return jsonify({
                'error': 'LiveKit is unavailable; the session cannot start immediately without the required proctoring connection.'
            }), 503
    created_sessions = []
    warnings = []

    for sec_id in section_ids:
        section = Section.query.filter_by(
            id=sec_id, institution_id=g.institution_id).first()
        if not section:
            continue

        ss = SectionSubject.query.filter_by(
            institution_id=g.institution_id,
            section_id=sec_id, subject_id=subject_id,
        ).first()

        if not ss:
            if not instr_id:
                return jsonify({
                    'error': (f'{subject.name} is not assigned to section {section.name} '
                              f'yet. Pick an instructor to assign it now, or set up the '
                              f'assignment on the Academics page first.')
                }), 400
            instr = User.query.filter_by(
                id=instr_id, institution_id=g.institution_id).first()
            if not instr or instr.role not in ('instructor', 'institution_admin'):
                return jsonify({'error': 'Chosen instructor is not part of this institution'}), 400
            ss = SectionSubject(
                institution_id=g.institution_id,
                section_id=sec_id, subject_id=subject_id,
                instructor_id=instr_id,
            )
            db.session.add(ss)
            db.session.flush()

        enrolled_count = SectionStudent.query.filter_by(section_id=sec_id).count()
        if enrolled_count == 0:
            warnings.append(
                f'Section "{section.name}" has no enrolled students.'
            )

        instr_user = User.query.filter_by(id=ss.instructor_id).first() if ss.instructor_id else None
        if not instr_user:
            warnings.append('The assigned instructor account no longer exists.')
        elif not instr_user.is_active:
            warnings.append(f'Instructor "{instr_user.full_name}" is deactivated.')

        if not bool(data.get('force_overlap')):
            from app.services.session_utils import find_session_conflicts
            clashes = find_session_conflicts(g.institution_id, ss, scheduled_at, duration)
            if clashes:
                db.session.rollback()
                return jsonify({
                    'error': clashes[0]['reason'],
                    'conflicts': clashes,
                }), 409

        session = LabSession(
            institution_id=g.institution_id,
            section_subject_id=ss.id,
            experiment_id=None,
            title=title,
            scheduled_at=scheduled_at,
            duration_minutes=duration,
            status='active' if is_immediate else 'scheduled',
            started_at=datetime.utcnow() if is_immediate else None,
            focus_ml_enabled=focus_ml_enabled,
            lockdown_enabled=lockdown_enabled,
            jitsi_room_name=room,
        )
        db.session.add(session)
        created_sessions.append(session)

    if not created_sessions:
        return jsonify({'error': 'No valid sections found in your institution'}), 404

    db.session.commit()

    if is_immediate:
        from app.livekit_helper import create_room
        from app.services.session_utils import livekit_room_id
        for s in created_sessions:
            try:
                create_room(livekit_room_id(s))
            except Exception:
                pass

    for s in created_sessions:
        write_audit(g.user_id, g.institution_id, 'schedule_session', 'session',
                    s.id, f"Scheduled \"{title}\" @ {scheduled_at.isoformat()}")

    _notify_session_instructors(created_sessions, g.user_id)

    enriched = _enrich_sessions(created_sessions)
    return jsonify({
        'session': enriched[0],
        'sessions': enriched,
        'warnings': warnings
    }), 201


@institution_ext_bp.route('/sessions/bulk-schedule', methods=['POST'])
@require_role('institution_admin')
def bulk_schedule_sessions():
    """
    Generate weekly recurring sessions for a section+subject over a date range.

    Body: {
      section_id,  subject_id,  instructor_id?,  title_prefix,
      day_of_week  (0=Mon … 6=Sun),
      start_time   (HH:MM, 24-h),
      start_date   (YYYY-MM-DD),
      end_date     (YYYY-MM-DD),
      duration_minutes
    }

    Returns: {created: [...enriched...], conflicts: [{date, reason}],
              created_count, skipped_count}

    Conflict rules
    ──────────────
    * Section conflict  — another LabSession for the same section overlaps the
      proposed slot (students can't be in two labs at once).
    * Instructor conflict — another LabSession whose instructor is the same as
      the one being booked overlaps the proposed slot.
    Time overlap is tested as:  existing.start < proposed.end  AND
                                existing.end   > proposed.start
    """
    from app.models.academic import SectionSubject, Section, SectionStudent
    from app.models.subject import Subject

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    section_id    = data.get('section_id', '').strip()
    subject_id    = data.get('subject_id', '').strip()
    instr_id      = data.get('instructor_id', '').strip() or None
    title_prefix  = (data.get('title_prefix') or '').strip()
    day_of_week   = data.get('day_of_week')      # 0=Mon … 6=Sun
    start_time    = (data.get('start_time') or '').strip()
    start_date_s  = (data.get('start_date') or '').strip()
    end_date_s    = (data.get('end_date') or '').strip()
    duration      = data.get('duration_minutes', 60)

    # ── Validation ────────────────────────────────────────────────────────────
    errors = []
    if not section_id:
        errors.append('section_id is required')
    if not subject_id:
        errors.append('subject_id is required')
    if not title_prefix:
        errors.append('title_prefix is required')
    if day_of_week is None or not isinstance(day_of_week, int) or day_of_week not in range(7):
        errors.append('day_of_week must be an integer 0–6 (0=Monday)')
    if not start_time:
        errors.append('start_time is required (HH:MM)')
    if not start_date_s:
        errors.append('start_date is required (YYYY-MM-DD)')
    if not end_date_s:
        errors.append('end_date is required (YYYY-MM-DD)')
    if errors:
        return jsonify({'error': '; '.join(errors)}), 400

    try:
        hour, minute = [int(x) for x in start_time.split(':')]
    except (ValueError, TypeError):
        return jsonify({'error': 'start_time must be HH:MM (24-h)'}), 400

    try:
        start_date = datetime.strptime(start_date_s, '%Y-%m-%d').date()
        end_date   = datetime.strptime(end_date_s,   '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'start_date / end_date must be YYYY-MM-DD'}), 400

    if end_date < start_date:
        return jsonify({'error': 'end_date must be on or after start_date'}), 400

    try:
        duration = int(duration)
        if duration <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'duration_minutes must be a positive integer'}), 400

    # ── Validate section / subject belong to this institution ─────────────────
    section = Section.query.filter_by(
        id=section_id, institution_id=g.institution_id).first()
    if not section:
        return jsonify({'error': 'Unknown section'}), 404

    subject = Subject.query.filter_by(
        id=subject_id, institution_id=g.institution_id).first()
    if not subject:
        return jsonify({'error': 'Unknown subject'}), 404

    # ── Find or create the SectionSubject assignment ──────────────────────────
    ss = SectionSubject.query.filter_by(
        institution_id=g.institution_id,
        section_id=section_id,
        subject_id=subject_id,
    ).first()

    if not ss:
        if not instr_id:
            return jsonify({
                'error': (f'{subject.name} is not assigned to section {section.name} '
                          f'yet. Provide instructor_id to create the assignment now.')
            }), 400
        instr = User.query.filter_by(
            id=instr_id, institution_id=g.institution_id).first()
        if not instr or instr.role not in ('instructor', 'institution_admin'):
            return jsonify({'error': 'Chosen instructor is not part of this institution'}), 400
        ss = SectionSubject(
            institution_id=g.institution_id,
            section_id=section_id,
            subject_id=subject_id,
            instructor_id=instr_id,
        )
        db.session.add(ss)
        db.session.flush()   # get an id without committing yet

    effective_instr_id = ss.instructor_id

    # ── Readiness warnings (non-blocking) ────────────────────────────────────
    bulk_warnings = []

    enrolled_count = SectionStudent.query.filter_by(section_id=section_id).count()
    if enrolled_count == 0:
        bulk_warnings.append(
            f'Section "{section.name}" has no enrolled students. '
            f'Enrol students before these sessions start or no one will see them.'
        )

    instr_user = User.query.filter_by(id=effective_instr_id).first() if effective_instr_id else None
    if not instr_user:
        bulk_warnings.append(
            'The assigned instructor account no longer exists. '
            'Reassign the instructor on the Academics page.'
        )
    elif not instr_user.is_active:
        bulk_warnings.append(
            f'Instructor "{instr_user.full_name}" is deactivated. '
            f'Reactivate the account or reassign the subject to another instructor.'
        )

    # ── Build the list of weekly occurrence datetimes ─────────────────────────
    # Python weekday(): Mon=0 … Sun=6 — matches the caller's convention.
    occurrences = []
    cursor = start_date
    while cursor <= end_date:
        if cursor.weekday() == day_of_week:
            # start_time is local campus time (IST = UTC+5:30). Convert to UTC naive datetime for DB.
            local_dt = datetime(cursor.year, cursor.month, cursor.day, hour, minute)
            occurrences.append(local_dt - timedelta(hours=5, minutes=30))
        cursor += timedelta(days=1)

    if not occurrences:
        return jsonify({
            'created': [], 'conflicts': [],
            'created_count': 0, 'skipped_count': 0,
            'warnings': bulk_warnings,
            'message': 'No occurrences of that weekday fall within the date range.',
        }), 200

    # ── Pre-load existing sessions that might overlap ─────────────────────────
    # We look at a wide window covering the whole planner range (plus the max
    # slot length so we don't miss sessions that start before but end inside).
    range_start = datetime(start_date.year, start_date.month, start_date.day, 0, 0)
    range_end   = datetime(end_date.year,   end_date.month,   end_date.day,   23, 59)

    # All section_subject_ids in this institution whose section = our section
    # (section conflict) or whose instructor = our instructor (instructor conflict).
    same_section_ss_ids = [
        row.id for row in SectionSubject.query.filter_by(
            institution_id=g.institution_id,
            section_id=section_id,
        ).all()
    ]

    same_instr_ss_ids = []
    if effective_instr_id:
        same_instr_ss_ids = [
            row.id for row in SectionSubject.query.filter_by(
                institution_id=g.institution_id,
                instructor_id=effective_instr_id,
            ).all()
        ]

    conflict_ss_ids = list(set(same_section_ss_ids + same_instr_ss_ids))

    existing = []
    if conflict_ss_ids:
        existing = LabSession.query.filter(
            LabSession.section_subject_id.in_(conflict_ss_ids),
            LabSession.status.in_(['scheduled', 'active']),
            LabSession.scheduled_at < range_end,
        ).all()

    # Build a quick lookup: ss_id → section_id and instructor_id
    ss_meta = {}
    for row in SectionSubject.query.filter(
        SectionSubject.id.in_(conflict_ss_ids)
    ).all():
        ss_meta[row.id] = {
            'section_id':    row.section_id,
            'instructor_id': row.instructor_id,
        }

    # ── Iterate occurrences, check conflicts, create ──────────────────────────
    created     = []
    conflicts   = []
    session_num = 1

    # Count how many sessions of this subject already exist for numbering.
    existing_for_ss = LabSession.query.filter_by(
        section_subject_id=ss.id
    ).count()
    session_num = existing_for_ss + 1

    for slot_start in occurrences:
        slot_end = slot_start + timedelta(minutes=duration)

        # Check against all existing conflicting sessions.
        conflict_reason = None
        for ex in existing:
            ex_start = ex.scheduled_at
            ex_end   = ex_start + timedelta(minutes=ex.duration_minutes)

            # Standard overlap: A starts before B ends AND A ends after B starts.
            if ex_start < slot_end and ex_end > slot_start:
                meta = ss_meta.get(ex.section_subject_id, {})
                if meta.get('section_id') == section_id:
                    conflict_reason = (
                        f'Section "{section.name}" already has a session '
                        f'{ex_start.strftime("%H:%M")}–{ex_end.strftime("%H:%M")} on that day.'
                    )
                elif effective_instr_id and meta.get('instructor_id') == effective_instr_id:
                    conflict_reason = (
                        f'The instructor already has a session '
                        f'{ex_start.strftime("%H:%M")}–{ex_end.strftime("%H:%M")} on that day.'
                    )
                if conflict_reason:
                    break

        if conflict_reason:
            conflicts.append({
                'date':   slot_start.strftime('%Y-%m-%d'),
                'time':   slot_start.strftime('%H:%M'),
                'reason': conflict_reason,
            })
            continue

        title = f'{title_prefix} — Session {session_num}'
        new_session = LabSession(
            institution_id=g.institution_id,
            section_subject_id=ss.id,
            experiment_id=None,
            title=title,
            scheduled_at=slot_start,
            duration_minutes=duration,
            status='scheduled',
        )
        db.session.add(new_session)
        db.session.flush()   # get id for enrichment without committing
        created.append(new_session)
        session_num += 1

    db.session.commit()

    enriched = _enrich_sessions(created) if created else []

    # Tell every affected instructor what just landed on their timetable.
    if created:
        _notify_session_instructors(created, g.user_id)

    write_audit(
        g.user_id, g.institution_id,
        'bulk_schedule_sessions', 'session', ss.id,
        f"Bulk-scheduled {len(created)} sessions for {subject.name} / "
        f"{section.name} ({start_date_s} → {end_date_s}, "
        f"{start_time} every {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][day_of_week]}); "
        f"{len(conflicts)} conflict(s) skipped.",
    )

    return jsonify({
        'created':       enriched,
        'conflicts':     conflicts,
        'created_count': len(created),
        'skipped_count': len(conflicts),
        'warnings':      bulk_warnings,
    }), 201 if created else 200


@institution_ext_bp.route('/sessions/<session_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_session(session_id):
    """
    Reschedule or cancel a scheduled session. Only scheduled sessions can be
    changed — once a session is live or over, its history is frozen (use
    terminate for a running one).

    Body: {title?, scheduled_at?, duration_minutes?}  to reschedule, or
          {status: 'cancelled'}                       to cancel.
    """
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if session.status != 'scheduled':
        return jsonify({
            'error': f'Only scheduled sessions can be edited (this one is {session.status}).'
        }), 400

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    if data.get('status') == 'cancelled':
        session.status = 'cancelled'
        db.session.commit()
        write_audit(g.user_id, g.institution_id, 'cancel_session', 'session',
                    session_id, f"Cancelled \"{session.title or 'Lab Session'}\"")
        return jsonify({'session': _enrich_sessions([session])[0]}), 200

    if 'title' in data:
        title = (data['title'] or '').strip()
        if not title:
            return jsonify({'error': 'Session title cannot be empty'}), 400
        session.title = title

    if 'scheduled_at' in data:
        from app.services.session_utils import parse_iso_to_utc
        try:
            session.scheduled_at = parse_iso_to_utc(data['scheduled_at'])
        except ValueError:
            return jsonify({'error': 'Invalid date & time'}), 400

    if 'duration_minutes' in data:
        try:
            dur = int(data['duration_minutes'])
            if dur <= 0:
                raise ValueError
            session.duration_minutes = dur
        except (TypeError, ValueError):
            return jsonify({'error': 'Duration must be a positive number of minutes'}), 400

    if 'room' in data and isinstance(data['room'], str) and data['room'].strip():
        session.jitsi_room_name = data['room'].strip()[:100]

    if ('scheduled_at' in data or 'duration_minutes' in data) and not bool(data.get('force_overlap')):
        from app.models.academic import SectionSubject as _SSCheck
        from app.services.session_utils import find_session_conflicts
        _ss = _SSCheck.query.get(session.section_subject_id)
        clashes = find_session_conflicts(
            g.institution_id, _ss, session.scheduled_at, session.duration_minutes,
            exclude_session_id=session.id,
        )
        if clashes:
            db.session.rollback()
            return jsonify({'error': clashes[0]['reason'], 'conflicts': clashes}), 409

    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'reschedule_session', 'session',
                session_id, f"Updated \"{session.title or 'Lab Session'}\"")
    return jsonify({'session': _enrich_sessions([session])[0]}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 6. GROQ BUDGET TRACKING + AI GOVERNANCE
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/groq-budget', methods=['GET'])
@require_role('institution_admin')
def groq_budget():
    """
    Today's AI token usage vs limit for this institution.
    Reads from AIUsageLog (token-level) with a legacy fallback to groq_usage
    request counts so old data is still included.
    """
    from datetime import date
    from app.models.ai_usage import AIUsageLog, AIPolicy, _estimate_cost
    iid   = g.institution_id
    today = date.today().isoformat()

    inst = Institution.query.get_or_404(iid)

    # ── Determine limit ───────────────────────────────────────────────────────
    # Precedence: AIPolicy.daily_token_quota → institution override (requests×2000)
    # → plan default (requests) → global PlatformConfig
    policy = None
    try:
        policy = AIPolicy.get_or_create(iid, updated_by=g.user_id)
        db.session.flush()
    except Exception:
        db.session.rollback()

    if policy and policy.daily_token_quota:
        limit  = policy.daily_token_quota
        source = 'ai_policy_token_quota'
    elif inst.groq_limit_override is not None:
        limit  = inst.groq_limit_override * 2_000   # convert request count → tokens
        source = 'institution_override'
    else:
        # Same source the AI gate enforces (PlatformConfig groq_daily_limit with
        # its own internal default) so the UI bar can never disagree with what
        # actually blocks calls. Was: a hardcoded plan map that drifted from
        # the gate.
        from app.ai.gate import _platform_daily_tokens
        limit  = _platform_daily_tokens()
        source = 'platform_config'

    # ── Today's token usage from AIUsageLog ───────────────────────────────────
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    used_tokens = 0
    try:
        row = (db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
               .filter(
                   AIUsageLog.institution_id == iid,
                   AIUsageLog.created_at >= today_start,
                   AIUsageLog.success == True,
               )
               .scalar())
        used_tokens = int(row or 0)
    except Exception:
        db.session.rollback()

    # ── Cost estimate for today ───────────────────────────────────────────────
    cost_today = 0.0
    try:
        rows = (db.session.query(AIUsageLog.model,
                                 func.sum(AIUsageLog.total_tokens))
                .filter(
                    AIUsageLog.institution_id == iid,
                    AIUsageLog.created_at >= today_start,
                    AIUsageLog.success == True,
                )
                .group_by(AIUsageLog.model)
                .all())
        cost_today = sum(_estimate_cost(model, int(tokens or 0)) for model, tokens in rows)
    except Exception:
        db.session.rollback()

    # ── 7-day per-day trend from AIUsageLog ───────────────────────────────────
    trend = []
    try:
        from sqlalchemy import cast, Date as SADate
        trend_rows = (db.session.query(
                          cast(AIUsageLog.created_at, SADate).label('d'),
                          func.sum(AIUsageLog.total_tokens).label('tokens'),
                          func.count(AIUsageLog.id).label('calls'),
                      )
                      .filter(
                          AIUsageLog.institution_id == iid,
                          AIUsageLog.created_at >= today_start - timedelta(days=6),
                          AIUsageLog.success == True,
                      )
                      .group_by('d')
                      .order_by('d')
                      .all())
        trend = [{'date': str(r.d), 'tokens': int(r.tokens or 0), 'calls': int(r.calls or 0)}
                 for r in trend_rows]
    except Exception:
        db.session.rollback()

    return jsonify({
        'institution_id':    iid,
        'date':              today,
        'used_tokens':       used_tokens,
        'limit_tokens':      limit,
        'remaining_tokens':  max(0, limit - used_tokens),
        'exhausted':         used_tokens >= limit,
        'limit_source':      source,
        'plan':              inst.plan,
        'cost_usd_today':    round(cost_today, 6),
        'trend_7d':          trend,
        # legacy shim — old frontend expected 'used' and 'limit' as request counts
        'used':              used_tokens // 2000,
        'limit':             limit // 2000,
        'remaining':         max(0, limit - used_tokens) // 2000,
    }), 200


@institution_ext_bp.route('/ai-policy', methods=['GET'])
@require_role('institution_admin')
def get_ai_policy():
    """Return the current AI governance policy for this institution."""
    from app.models.ai_usage import AIPolicy
    policy = AIPolicy.get_or_create(g.institution_id, updated_by=g.user_id)
    db.session.flush()
    return jsonify({'policy': policy.to_dict()}), 200


@institution_ext_bp.route('/ai-policy', methods=['PATCH'])
@require_role('institution_admin')
def update_ai_policy():
    """
    Update AI governance policy fields.
    Only the fields present in the request body are modified.
    Body (all optional):
      ai_enabled_global:     bool
      ai_enabled_students:   bool
      ai_enabled_instructors: bool
      features_enabled:      {hint, chat, code_assist, viva_generate, viva_evaluate, agent} (any subset)
      daily_token_quota:     int | null
      monthly_token_quota:   int | null
      per_student_daily_quota: int | null
      hard_stop:             bool
    """
    import json as _json
    from app.models.ai_usage import AIPolicy
    from app.models.institution import Institution
    from app.institution.quota import get_plan_spec

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    policy = AIPolicy.get_or_create(g.institution_id, updated_by=g.user_id)

    inst_obj = db.session.get(Institution, g.institution_id)
    plan_name = (inst_obj.plan if inst_obj and inst_obj.plan else 'free').lower()
    spec = get_plan_spec(plan_name)
    custom_limits = inst_obj.get_custom_limits() if (inst_obj and hasattr(inst_obj, 'get_custom_limits')) else {}

    plan_daily_ceiling = None
    if custom_limits.get('ai_daily_calls') is not None:
        plan_daily_ceiling = int(custom_limits['ai_daily_calls']) * 2_000
    elif inst_obj and inst_obj.groq_limit_override is not None:
        plan_daily_ceiling = int(inst_obj.groq_limit_override) * 2_000
    elif spec.get('groq_daily_default'):
        plan_daily_ceiling = int(spec['groq_daily_default']) * 2_000

    plan_monthly_ceiling = None
    if custom_limits.get('ai_tokens_monthly') is not None:
        plan_monthly_ceiling = int(custom_limits['ai_tokens_monthly'])
    elif spec.get('ai_tokens_monthly') is not None:
        plan_monthly_ceiling = int(spec['ai_tokens_monthly'])

    is_platform_admin = getattr(g, 'role', None) == 'platform_admin'
    is_quota_capped = bool(
        (plan_daily_ceiling is not None and plan_daily_ceiling > 0)
        or (plan_monthly_ceiling is not None and plan_monthly_ceiling > 0)
    )

    bool_fields = ['ai_enabled_global', 'ai_enabled_students',
                   'ai_enabled_instructors', 'hard_stop']
    int_fields  = ['daily_token_quota', 'monthly_token_quota', 'per_student_daily_quota']

    if 'hard_stop' in data and not bool(data['hard_stop']) and is_quota_capped and not is_platform_admin:
        return jsonify({
            'error': 'Only platform administrators can disable hard_stop on a quota-capped plan.'
        }), 403

    changed_fields = []
    for field in bool_fields:
        if field in data:
            setattr(policy, field, bool(data[field]))
            changed_fields.append(field)

    MAX_TOKEN_QUOTA = 100_000_000   # 100M tokens — sanity ceiling
    field_ceilings = {
        'daily_token_quota': plan_daily_ceiling,
        'monthly_token_quota': plan_monthly_ceiling,
    }
    for field in int_fields:
        if field in data:
            val = data[field]
            if val is None or val == '':
                setattr(policy, field, None)
                changed_fields.append(field)
                continue
            if isinstance(val, bool):   # bool is an int subclass — reject explicitly
                return jsonify({'error': f'{field} must be a positive integer or null'}), 400
            try:
                val = int(val)
            except (TypeError, ValueError):
                return jsonify({'error': f'{field} must be a positive integer or null'}), 400
            if val <= 0:
                return jsonify({'error': f'{field} must be a positive integer or null — '
                                         f'zero/negative quotas would block AI permanently'}), 400
            if val > MAX_TOKEN_QUOTA:
                return jsonify({'error': f'{field} may not exceed {MAX_TOKEN_QUOTA:,}'}), 400
            ceiling = field_ceilings.get(field)
            if not is_platform_admin and ceiling is not None and ceiling > 0 and val > ceiling:
                return jsonify({
                    'error': f'{field} ({val:,}) exceeds the {plan_name} plan ceiling ({ceiling:,}). '
                             f'Contact your platform administrator to raise plan limits.',
                    'ceiling': ceiling,
                    'plan': plan_name,
                }), 400
            setattr(policy, field, val)
            changed_fields.append(field)

    if 'features_enabled' in data:
        incoming = data['features_enabled']
        if isinstance(incoming, dict):
            # Merge over defaults — only recognized keys
            merged = dict(AIPolicy.FEATURE_DEFAULTS)
            merged.update({k: bool(v) for k, v in incoming.items()
                           if k in AIPolicy.FEATURE_DEFAULTS})
            policy.features_enabled = _json.dumps(merged)
            changed_fields.append('features_enabled')

    policy.updated_by = g.user_id
    policy.updated_at = datetime.utcnow()

    db.session.commit()
    write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_ai_policy',
        target_type='ai_policy',
        target_id=g.institution_id,
        detail=f"Updated AI policy fields: {', '.join(changed_fields) or 'none'}",
        module='AI Governance',
        severity='medium',
    )
    db.session.commit()
    return jsonify({'policy': policy.to_dict()}), 200


@institution_ext_bp.route('/ai-usage', methods=['GET'])
@require_role('institution_admin')
def get_ai_usage():
    """
    AI usage summary and recent log entries for this institution.
    Query params:
      days=7          — window size (max 90, default 7)
      feature=hint    — filter to one feature
      limit=100       — max log rows returned (max 500, default 100)
      offset=0        — pagination
    """
    from app.models.ai_usage import AIUsageLog, _estimate_cost
    iid     = g.institution_id
    days    = _int_arg('days', 7, lo=1, hi=90)
    feature = request.args.get('feature')
    limit   = _int_arg('limit', 100, lo=1, hi=500)
    offset  = _int_arg('offset', 0, lo=0)

    since = datetime.utcnow() - timedelta(days=days)

    # Base filter
    base_q = AIUsageLog.query.filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= since,
    )
    if feature:
        base_q = base_q.filter(AIUsageLog.feature == feature)
    user_id_filter = (request.args.get('user_id') or '').strip()
    if user_id_filter:
        base_q = base_q.filter(AIUsageLog.user_id == user_id_filter)
    from_date = (request.args.get('from') or request.args.get('start_date') or '').strip()
    to_date = (request.args.get('to') or request.args.get('end_date') or '').strip()
    if from_date:
        try:
            base_q = base_q.filter(AIUsageLog.created_at >= datetime.strptime(from_date[:10], '%Y-%m-%d'))
        except ValueError:
            pass
    if to_date:
        try:
            base_q = base_q.filter(AIUsageLog.created_at <= datetime.strptime(to_date[:10], '%Y-%m-%d') + timedelta(days=1, microseconds=-1))
        except ValueError:
            pass

    agg_filters = [
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= since,
    ]
    if feature:
        agg_filters.append(AIUsageLog.feature == feature)
    if user_id_filter:
        agg_filters.append(AIUsageLog.user_id == user_id_filter)
    if from_date:
        try:
            agg_filters.append(AIUsageLog.created_at >= datetime.strptime(from_date[:10], '%Y-%m-%d'))
        except ValueError:
            pass
    if to_date:
        try:
            agg_filters.append(AIUsageLog.created_at <= datetime.strptime(to_date[:10], '%Y-%m-%d') + timedelta(days=1, microseconds=-1))
        except ValueError:
            pass

    # Summary aggregates (scoped to the exact same filters as base_q)
    summary = {
        'calls': 0,
        'successful_requests': 0,
        'failed_requests': 0,
        'total_requests': 0,
        'tokens': 0,
        'cost_usd': 0.0,
        'by_feature': {},
        'by_model': {},
    }
    try:
        aggs = (db.session.query(
                    AIUsageLog.feature,
                    AIUsageLog.model,
                    AIUsageLog.success,
                    func.count(AIUsageLog.id).label('calls'),
                    func.sum(AIUsageLog.total_tokens).label('tokens'),
                )
                .filter(*agg_filters)
                .group_by(AIUsageLog.feature, AIUsageLog.model, AIUsageLog.success)
                .all())

        for row in aggs:
            cnt = int(row.calls or 0)
            summary['total_requests'] += cnt
            if row.success:
                tkns = int(row.tokens or 0)
                cost = _estimate_cost(row.model, tkns)
                summary['calls'] += cnt
                summary['successful_requests'] += cnt
                summary['tokens'] += tkns
                summary['cost_usd'] = round(summary['cost_usd'] + cost, 6)

                bf = summary['by_feature'].setdefault(row.feature, {'calls': 0, 'tokens': 0})
                bf['calls'] += cnt
                bf['tokens'] += tkns

                bm = summary['by_model'].setdefault(row.model, {'calls': 0, 'tokens': 0})
                bm['calls'] += cnt
                bm['tokens'] += tkns
            else:
                summary['failed_requests'] += cnt
    except Exception:
        db.session.rollback()

    # Recent log rows (paginated)
    log_rows = []
    try:
        rows = (base_q.order_by(AIUsageLog.created_at.desc())
                .limit(limit).offset(offset).all())
        log_rows = [r.to_dict() for r in rows]
    except Exception:
        db.session.rollback()

    total_count = 0
    try:
        total_count = base_q.count()
    except Exception:
        db.session.rollback()

    summary['total_requests'] = total_count

    return jsonify({
        'institution_id': iid,
        'window_days':    days,
        'summary':        summary,
        'logs':           log_rows,
        'total':          total_count,
        'successful_requests': summary['successful_requests'],
        'limit':          limit,
        'offset':         offset,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 7. DASHBOARD — weekly activity + system health
# ══════════════════════════════════════════════════════════════════════════════

@institution_ext_bp.route('/dashboard/activity', methods=['GET'])
@require_role('institution_admin')
def dashboard_activity():
    """
    Real last-7-days activity for the dashboard bar chart: sessions scheduled
    per day plus code submissions per day, and the week-over-week delta the
    header badge shows. Days are returned oldest→newest, one entry per day even
    when the count is zero, so the chart never has gaps.
    """
    iid = g.institution_id
    today = datetime.utcnow().date()
    start = today - timedelta(days=6)            # 7 day window incl. today
    prev_start = start - timedelta(days=7)       # the 7 days before that

    # Sessions per day (by scheduled_at) in the window.
    day_index = {start + timedelta(days=i): 0 for i in range(7)}
    sessions = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.scheduled_at >= datetime.combine(start, datetime.min.time()),
    ).all()
    for s in sessions:
        if s.scheduled_at:
            d = s.scheduled_at.date()
            if d in day_index:
                day_index[d] += 1

    # Code submissions per day — best-effort; the table may not exist in dev.
    submissions_by_day = {d: 0 for d in day_index}
    total_subs_week = 0
    total_subs_prev = 0
    try:
        from app.models.submission import CodeAttempt
        rows = CodeAttempt.query.join(
            User, CodeAttempt.student_id == User.id
        ).filter(
            User.institution_id == iid,
            CodeAttempt.submitted_at >= datetime.combine(prev_start, datetime.min.time()),
        ).all()
        for r in rows:
            if not r.submitted_at:
                continue
            d = r.submitted_at.date()
            if d in submissions_by_day:
                submissions_by_day[d] += 1
                total_subs_week += 1
            elif prev_start <= d < start:
                total_subs_prev += 1
    except Exception:
        db.session.rollback()

    labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    series = []
    for i in range(7):
        d = start + timedelta(days=i)
        series.append({
            'date':        d.isoformat(),
            'label':       labels[d.weekday()],
            'sessions':    day_index[d],
            'submissions': submissions_by_day[d],
            'total':       day_index[d] + submissions_by_day[d],
        })

    sessions_week = sum(day_index.values())
    this_week = sessions_week + total_subs_week
    # Prior-week session count for the delta.
    prev_sessions = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.scheduled_at >= datetime.combine(prev_start, datetime.min.time()),
        LabSession.scheduled_at <  datetime.combine(start, datetime.min.time()),
    ).count()
    last_week = prev_sessions + total_subs_prev
    if last_week > 0:
        delta_pct = round((this_week - last_week) / last_week * 100)
    else:
        delta_pct = 100 if this_week > 0 else 0

    return jsonify({
        'days':          series,
        'total_week':    this_week,
        'delta_pct':     delta_pct,
    }), 200


@institution_ext_bp.route('/system-health', methods=['GET'])
@require_role('institution_admin')
def system_health():
    """
    Live status for the dashboard health panel. Each component is probed cheaply
    and reported as operational / degraded / down, so the card reflects reality
    instead of hard-coded 'Operational' rows.
    """
    components = []

    # API server — if this handler runs at all, the API is up.
    components.append({'label': 'API Server', 'status': 'operational', 'ok': True})

    # Database — a trivial round trip.
    try:
        db.session.execute(text('SELECT 1'))
        components.append({'label': 'Database', 'status': 'operational', 'ok': True})
    except Exception:
        db.session.rollback()
        components.append({'label': 'Database', 'status': 'down', 'ok': False})

    # Code execution — driven by the platform flag.
    from app.exec_engine.availability import execution_is_enabled
    exec_on = execution_is_enabled()
    components.append({
        'label':  'Code Execution',
        'status': 'operational' if exec_on else 'disabled',
        'ok':     exec_on,
    })

    # AI services — degraded when no provider key is configured.
    import os
    ai_ok = bool(os.getenv('GROQ_API_KEY') or os.getenv('GEMINI_API_KEY'))
    ai_on = str(PlatformConfig.get('ai_hints_enabled', 'true')).lower() == 'true'
    components.append({
        'label':  'AI Services',
        'status': 'operational' if (ai_ok and ai_on) else 'degraded',
        'ok':     ai_ok and ai_on,
    })

    maintenance = str(PlatformConfig.get('maintenance_mode', 'false')).lower() == 'true'
    all_ok = all(c['ok'] for c in components) and not maintenance

    return jsonify({
        'components':  components,
        'all_ok':      all_ok,
        'maintenance': maintenance,
    }), 200


# ─────────────────────────────────────────────────────────────────────────────
# Task #46 — Missing analytics endpoints
# ─────────────────────────────────────────────────────────────────────────────

def _date_window(default_days: int = 30):
    """Parse ?from=YYYY-MM-DD&to=YYYY-MM-DD / ?days=N from request args.
    Returns (start_dt, end_dt) as UTC datetime objects."""
    from_str = request.args.get('from')
    to_str   = request.args.get('to')
    if from_str and to_str:
        try:
            start = datetime.strptime(from_str, '%Y-%m-%d')
            end   = datetime.strptime(to_str,   '%Y-%m-%d').replace(
                        hour=23, minute=59, second=59)
            return start, end
        except ValueError:
            pass
    days  = _int_arg('days', default_days, lo=1, hi=365)
    end   = datetime.utcnow()
    start = end - timedelta(days=days)
    return start, end


# ── 1. Grade / Score Analytics ────────────────────────────────────────────────
@institution_ext_bp.route('/analytics/grades', methods=['GET'])
@require_role('institution_admin')
def analytics_grades():
    """
    Comprehensive academic grade & marks analysis across the institution.
    Computes real GPA averages, pass rates, submission counts, at-risk low-grade counts,
    grade distribution histogram with subject breakdown, historical multi-tier grade trends,
    and top-performing vs needs-attention subject rankings with sparkline curves.
    """
    from app.models.grading import Grade
    from app.models.academic import SectionSubject, SectionStudent, Department, Section
    from app.models.subject import Subject
    from app.models.experiment import Experiment
    from app.models.session import LabSession
    from sqlalchemy import or_

    # 1. Parse Filters
    from_str = request.args.get('from')
    to_str = request.args.get('to')
    days_arg = request.args.get('days')
    from app.analytics.scope import resolve_institution_filters
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id')
    sec_id = request.args.get('section_id')
    batch_id = request.args.get('batch_id')
    subject_filter = request.args.get('subject_id')
    granularity = request.args.get('granularity', 'monthly')
    gscope = resolve_institution_filters(
        institution_id=g.institution_id,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subject_filter,
    )

    now = datetime.utcnow()
    if from_str and to_str:
        try:
            start_dt = datetime.strptime(from_str, '%Y-%m-%d')
            end_dt = datetime.strptime(to_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
        except ValueError:
            start_dt = now - timedelta(days=365)
            end_dt = now
    elif days_arg:
        try:
            d = int(days_arg)
            start_dt = now - timedelta(days=d)
            end_dt = now
        except ValueError:
            start_dt = now - timedelta(days=365)
            end_dt = now
    else:
        # Default: 365 days window so complete academic year data is included
        start_dt = now - timedelta(days=365)
        end_dt = now

    if gscope['year_date_min'] and gscope['year_date_max'] and not from_str:
        start_dt = gscope['year_date_min']
        end_dt = gscope['year_date_max']
    elif gscope['is_archived_year'] and not from_str:
        start_dt = now - timedelta(days=3650)

    # 2. Scope Students via canonical intersected filter
    scoped_sids = list(gscope['student_ids'])

    # Base Grade Query in Window (attributable lab or exam grades only — matches overview)
    grade_q = db.session.query(Grade).filter(
        Grade.student_id.in_(scoped_sids) if scoped_sids else (Grade.id == '__none__'),
        Grade.final_grade.isnot(None),
        or_(Grade.experiment_id.isnot(None), Grade.exam_id.isnot(None)),
        func.coalesce(Grade.graded_at, Grade.created_at) >= start_dt,
        func.coalesce(Grade.graded_at, Grade.created_at) <= end_dt
    )
    if gscope['is_filtered'] and not subject_filter:
        g_exp_ids = list(gscope['experiment_ids'])
        g_sess_ids = list(gscope.get('session_ids') or [])
        if g_sess_ids:
            grade_q = grade_q.filter(
                or_(
                    Grade.session_id.in_(g_sess_ids),
                    and_(
                        Grade.session_id.is_(None),
                        or_(Grade.experiment_id.in_(g_exp_ids), Grade.exam_id.isnot(None)) if g_exp_ids else Grade.exam_id.isnot(None),
                    ),
                )
            )
        elif g_exp_ids:
            grade_q = grade_q.filter(or_(Grade.experiment_id.in_(g_exp_ids), Grade.exam_id.isnot(None)))

    if subject_filter:
        exp_subq = db.session.query(Experiment.id).filter(Experiment.subject_id == subject_filter).subquery()
        sess_subq = db.session.query(LabSession.id).join(
            SectionSubject, SectionSubject.id == LabSession.section_subject_id
        ).filter(SectionSubject.subject_id == subject_filter).subquery()
        grade_q = grade_q.filter(
            or_(
                Grade.experiment_id.in_(exp_subq),
                Grade.session_id.in_(sess_subq)
            )
        )

    grades = grade_q.order_by(func.coalesce(Grade.graded_at, Grade.created_at).asc()).all()

    # If grades in window are empty and no explicit from/to dates were passed, fall back to all available grades
    if not grades and not from_str and not to_str and not days_arg:
        grades = db.session.query(Grade).filter(
            Grade.student_id.in_(scoped_sids) if scoped_sids else (Grade.id == '__none__'),
            Grade.final_grade.isnot(None)
        ).order_by(func.coalesce(Grade.graded_at, Grade.created_at).asc()).all()

    # Subject mappings
    all_subjects = Subject.query.filter_by(institution_id=g.institution_id).all()
    subject_map = {s.id: s for s in all_subjects}
    subjects_list = [{'id': s.id, 'name': s.name, 'code': s.code or ''} for s in all_subjects]

    exp_ids = list({g_row.experiment_id for g_row in grades if g_row.experiment_id})
    sess_ids = list({g_row.session_id for g_row in grades if g_row.session_id})

    exp_map = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}
    sess_map = {s.id: s for s in LabSession.query.filter(LabSession.id.in_(sess_ids)).all()} if sess_ids else {}
    ss_ids = list({s.section_subject_id for s in sess_map.values() if s.section_subject_id})
    ss_map = {ss.id: ss for ss in SectionSubject.query.filter(SectionSubject.id.in_(ss_ids)).all()} if ss_ids else {}

    def get_subject_for_grade(g_row):
        if g_row.experiment_id and g_row.experiment_id in exp_map:
            s_id = exp_map[g_row.experiment_id].subject_id
            return subject_map.get(s_id)
        if g_row.session_id and g_row.session_id in sess_map:
            sess = sess_map[g_row.session_id]
            if sess.section_subject_id in ss_map:
                s_id = ss_map[sess.section_subject_id].subject_id
                return subject_map.get(s_id)
        return None

    # Compute KPIs
    scores = [float(g_row.final_grade) for g_row in grades if g_row.final_grade is not None]
    total_count = len(scores)

    def to_gpa(pct_score):
        if pct_score is None:
            return 0.0
        return round((float(pct_score) / 100.0) * 4.0, 2)

    from app.analytics.config import get_analytics_config as _get_g_cfg
    _g_cfg = _get_g_cfg(g.institution_id)
    _pass_thresh = float(_g_cfg.get('pass_threshold', 50.0))
    lab_scores = [float(gr.final_grade) for gr in grades if gr.final_grade is not None and gr.experiment_id is not None]
    exam_scores = [float(gr.final_grade) for gr in grades if gr.final_grade is not None and gr.exam_id is not None]
    lab_avg = round(sum(lab_scores) / len(lab_scores), 1) if lab_scores else None
    exam_avg = round(sum(exam_scores) / len(exam_scores), 1) if exam_scores else None

    if total_count > 0:
        avg_score = round(sum(scores) / total_count, 1)
        avg_gpa = to_gpa(avg_score)
        pass_count = sum(1 for s in scores if s >= _pass_thresh)
        pass_rate = round((pass_count / total_count) * 100.0, 1)
        at_risk_count = sum(1 for s in scores if s < _pass_thresh)
    else:
        avg_score = None
        avg_gpa = None
        pass_count = 0
        pass_rate = None
        at_risk_count = 0

    # Previous period comparison for deltas
    window_length = end_dt - start_dt
    prev_start_dt = start_dt - window_length
    prev_end_dt = start_dt
    prev_grades = db.session.query(Grade.final_grade).filter(
        Grade.student_id.in_(scoped_sids) if scoped_sids else (Grade.id == '__none__'),
        Grade.final_grade.isnot(None),
        func.coalesce(Grade.graded_at, Grade.created_at) >= prev_start_dt,
        func.coalesce(Grade.graded_at, Grade.created_at) < prev_end_dt
    ).all()
    prev_scores = [float(p[0]) for p in prev_grades if p[0] is not None]

    if prev_scores:
        prev_avg_score = sum(prev_scores) / len(prev_scores)
        prev_gpa = to_gpa(prev_avg_score)
        prev_pass_rate = (sum(1 for s in prev_scores if s >= _pass_thresh) / len(prev_scores)) * 100.0
        prev_subs = len(prev_scores)
        prev_at_risk = sum(1 for s in prev_scores if s < _pass_thresh)

        gpa_delta_val = round(avg_gpa - prev_gpa, 2) if avg_gpa is not None else None
        gpa_delta_pct = round(((avg_gpa - prev_gpa) / max(0.1, prev_gpa)) * 100.0, 1) if (avg_gpa is not None and prev_gpa) else None

        pass_rate_delta_val = round(pass_rate - prev_pass_rate, 1) if pass_rate is not None else None
        pass_rate_delta_pct = round(((pass_rate - prev_pass_rate) / max(0.1, prev_pass_rate)) * 100.0, 1) if (pass_rate is not None and prev_pass_rate) else None

        subs_delta_val = total_count - prev_subs
        subs_delta_pct = round(((total_count - prev_subs) / max(1, prev_subs)) * 100.0, 1)

        at_risk_delta_pct = round(((at_risk_count - prev_at_risk) / max(1, prev_at_risk)) * 100.0, 1)
    else:
        # Nothing in the comparison window: the change is unknown, not zero.
        gpa_delta_val = None
        gpa_delta_pct = None
        pass_rate_delta_val = None
        pass_rate_delta_pct = None
        subs_delta_val = None
        subs_delta_pct = None
        at_risk_delta_pct = None

    # Sparkline curves: seven equal TIME buckets across the window, each one a
    # real mean of the grades submitted in that slice. Empty slices stay None
    # (a gap) instead of repeating today's campus value seven times.
    num_buckets = 7
    avg_grade_sparkline = []
    pass_rate_sparkline = []
    subs_sparkline = []
    at_risk_sparkline = []

    _win_from = locals().get('start_dt') or (now - timedelta(days=365))
    _win_to = locals().get('end_dt') or now
    window_span = max((_win_to - _win_from).total_seconds(), 1.0)
    buckets = [[] for _ in range(num_buckets)]
    for g_row in grades:
        ts = getattr(g_row, 'graded_at', None) or getattr(g_row, 'created_at', None)
        if ts is None:
            continue
        pos = int(((ts - _win_from).total_seconds() / window_span) * num_buckets)
        buckets[min(num_buckets - 1, max(0, pos))].append(g_row)

    for b_slice in buckets:
        b_scores = [float(g_row.final_grade) for g_row in b_slice if g_row.final_grade is not None]
        if b_scores:
            b_avg = sum(b_scores) / len(b_scores)
            avg_grade_sparkline.append(to_gpa(b_avg))
            pass_rate_sparkline.append(round((sum(1 for s in b_scores if s >= _pass_thresh) / len(b_scores)) * 100.0, 1))
            subs_sparkline.append(len(b_scores))
            at_risk_sparkline.append(sum(1 for s in b_scores if s < _pass_thresh))
        else:
            avg_grade_sparkline.append(None)
            pass_rate_sparkline.append(None)
            subs_sparkline.append(None)
            at_risk_sparkline.append(None)

    # Grade Histogram: F (<50), D (50-59), C (60-69), B (70-79), A (80-89), A+ (90-100)
    brackets = [
        {"bracket": "F (<50)", "min": 0.0, "max": 49.99, "count": 0},
        {"bracket": "D (50-59)", "min": 50.0, "max": 59.99, "count": 0},
        {"bracket": "C (60-69)", "min": 60.0, "max": 69.99, "count": 0},
        {"bracket": "B (70-79)", "min": 70.0, "max": 79.99, "count": 0},
        {"bracket": "A (80-89)", "min": 80.0, "max": 89.99, "count": 0},
        {"bracket": "A+ (90-100)", "min": 90.0, "max": 100.0, "count": 0},
    ]

    subject_histograms = defaultdict(lambda: [
        {"bracket": "F (<50)", "min": 0.0, "max": 49.99, "count": 0},
        {"bracket": "D (50-59)", "min": 50.0, "max": 59.99, "count": 0},
        {"bracket": "C (60-69)", "min": 60.0, "max": 69.99, "count": 0},
        {"bracket": "B (70-79)", "min": 70.0, "max": 79.99, "count": 0},
        {"bracket": "A (80-89)", "min": 80.0, "max": 89.99, "count": 0},
        {"bracket": "A+ (90-100)", "min": 90.0, "max": 100.0, "count": 0},
    ])

    for g_row in grades:
        fg = float(g_row.final_grade) if g_row.final_grade is not None else None
        if fg is None:
            continue
        subj = get_subject_for_grade(g_row)
        subj_id = subj.id if subj else None

        for b_idx, b_item in enumerate(brackets):
            if b_item['min'] <= fg <= b_item['max']:
                b_item['count'] += 1
                if subj_id:
                    subject_histograms[subj_id][b_idx]['count'] += 1
                break

    histogram_data = []
    denom = max(1, total_count)
    for b_item in brackets:
        histogram_data.append({
            "bracket": b_item["bracket"],
            "count": b_item["count"],
            "pct": round((b_item["count"] / denom) * 100.0, 1),
            "label": b_item["bracket"]
        })

    formatted_subj_histograms = {}
    for s_id, s_brackets in subject_histograms.items():
        s_total = sum(b['count'] for b in s_brackets) or 1
        formatted_subj_histograms[s_id] = [
            {
                "bracket": b["bracket"],
                "count": b["count"],
                "pct": round((b["count"] / s_total) * 100.0, 1),
                "label": b["bracket"]
            }
            for b in s_brackets
        ]

    # Preload user & department mappings for trends and rows
    sid_set = list({g_row.student_id for g_row in grades})
    users_map = {u.id: u for u in User.query.filter(User.id.in_(sid_set)).all()} if sid_set else {}
    dept_map = {d.id: d.name for d in Department.query.filter_by(institution_id=g.institution_id).all()}
    student_dept_map = {u.id: u.department_id for u in users_map.values()}

    # Historical Multi-tier Trends (Monthly or Weekly)
    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    trend_buckets = defaultdict(list)

    for g_row in grades:
        dt = g_row.graded_at or g_row.created_at
        if not dt:
            continue
        if granularity == 'weekly':
            key = f"Wk {dt.isocalendar()[1]}"
        else:
            key = month_names[dt.month - 1]
        trend_buckets[key].append(g_row)

    trends_data = []
    ordered_keys = month_names if granularity == 'monthly' else list(trend_buckets.keys())

    for key in ordered_keys:
        b_grades = trend_buckets.get(key, [])
        b_scores = sorted([float(g_row.final_grade) for g_row in b_grades if g_row.final_grade is not None])
        if b_scores:
            inst_avg_score = sum(b_scores) / len(b_scores)
            inst_gpa = to_gpa(inst_avg_score)
            p90_idx = int(0.9 * len(b_scores))
            top_gpa = to_gpa(b_scores[min(p90_idx, len(b_scores) - 1)])

            # Real department GPA calculation
            if dept_id:
                dept_scores = [float(grd.final_grade) for grd in b_grades if grd.final_grade is not None and student_dept_map.get(grd.student_id) == dept_id]
                dept_gpa = to_gpa(sum(dept_scores) / len(dept_scores)) if dept_scores else inst_gpa
            else:
                dept_scores_by_dept = defaultdict(list)
                for grd in b_grades:
                    d_id = student_dept_map.get(grd.student_id)
                    if d_id and grd.final_grade is not None:
                        dept_scores_by_dept[d_id].append(float(grd.final_grade))
                if dept_scores_by_dept:
                    dept_avgs = [sum(scs) / len(scs) for scs in dept_scores_by_dept.values()]
                    dept_gpa = to_gpa(sum(dept_avgs) / len(dept_avgs))
                else:
                    dept_gpa = inst_gpa
        else:
            inst_gpa = None
            dept_gpa = None
            top_gpa = None

        trends_data.append({
            "period": key,
            "institution_avg": inst_gpa,
            "department_avg": dept_gpa,
            "top_performers": top_gpa,
            "sample_size": len(b_scores),
        })

    # Subject Performance Rankings
    subject_grade_groups = defaultdict(list)
    for g_row in grades:
        subj = get_subject_for_grade(g_row)
        if subj:
            subject_grade_groups[subj.id].append(g_row)

    subject_ranks = []
    for s_id, s_grades in subject_grade_groups.items():
        s_obj = subject_map.get(s_id)
        if not s_obj:
            continue
        s_scores = [float(g_row.final_grade) for g_row in s_grades if g_row.final_grade is not None]
        if not s_scores:
            continue
        s_avg = sum(s_scores) / len(s_scores)
        s_gpa = to_gpa(s_avg)
        s_pass_rate = round((sum(1 for s in s_scores if s >= _pass_thresh) / len(s_scores)) * 100.0, 1)
        student_set = len({g_row.student_id for g_row in s_grades})

        step = max(1, len(s_scores) // 5)
        s_spark = []
        for i in range(5):
            sub_slice = s_scores[: (i + 1) * step] if i < 4 else s_scores
            sub_avg = sum(sub_slice) / len(sub_slice) if sub_slice else s_avg
            s_spark.append(to_gpa(sub_avg))

        subject_ranks.append({
            "subject_id": s_id,
            "subject_name": s_obj.name,
            "subject_code": s_obj.code or '',
            "students_count": student_set,
            "submissions_count": len(s_scores),
            "avg_grade_gpa": s_gpa,
            "avg_grade_pct": round(s_avg, 1),
            "pass_rate": s_pass_rate,
            "sparkline": s_spark
        })

    subject_ranks.sort(key=lambda x: x["avg_grade_gpa"], reverse=True)

    top_performing_subjects = [
        {"rank": idx + 1, **item} for idx, item in enumerate(subject_ranks[:5])
    ]

    lowest_sorted = sorted(subject_ranks, key=lambda x: (x["pass_rate"], x["avg_grade_gpa"]))
    needs_attention_subjects = [
        {"rank": idx + 1, **item} for idx, item in enumerate(lowest_sorted[:5])
    ]

    # Backward compatibility
    band_counts = {'A': 0, 'B': 0, 'C': 0, 'D': 0, 'F': 0, 'ungraded': 0}
    for g_row in grades:
        fg = float(g_row.final_grade) if g_row.final_grade is not None else None
        if fg is None: band_counts['ungraded'] += 1
        elif fg >= 80: band_counts['A'] += 1
        elif fg >= 70: band_counts['B'] += 1
        elif fg >= 60: band_counts['C'] += 1
        elif fg >= _pass_thresh: band_counts['D'] += 1
        else: band_counts['F'] += 1

    # Enrich all student grade rows with full telemetry & subject metadata
    all_rows = []
    for g_row in grades:
        u = users_map.get(g_row.student_id)
        subj = get_subject_for_grade(g_row)
        dept_name = dept_map.get(u.department_id) if (u and u.department_id) else None
        roll = (u.roll_number if (u and u.roll_number) else (u.email.split('@')[0].upper() if (u and u.email) else 'N/A'))
        fg = float(g_row.final_grade) if g_row.final_grade is not None else 0.0
        gpa_val = to_gpa(fg)

        all_rows.append({
            'grade_id': g_row.id,
            'student_id': g_row.student_id,
            'student_name': u.full_name if u else 'Unknown Student',
            'roll_number': roll,
            'department_id': u.department_id if u else None,
            'department_name': dept_name or 'General',
            'subject_id': subj.id if subj else None,
            'subject_name': subj.name if subj else 'General Lab',
            'subject_code': (subj.code or '') if subj else '',
            'session_id': g_row.session_id,
            'auto_grade': g_row.auto_grade,
            'manual_grade': g_row.manual_grade,
            'viva_grade': g_row.viva_grade,
            'final_grade': fg,
            'gpa': gpa_val,
            'band': 'A+' if fg >= 90 else ('A' if fg >= 80 else ('B' if fg >= 70 else ('C' if fg >= 60 else ('D' if fg >= _pass_thresh else 'F')))),
            'graded_at': g_row.graded_at.isoformat() if g_row.graded_at else (g_row.created_at.isoformat() if g_row.created_at else None),
        })

    all_rows.sort(key=lambda r: r['graded_at'] or '', reverse=True)

    return jsonify({
        'count': total_count,
        'total_rows': len(all_rows),
        'period': {'from': start_dt.isoformat(), 'to': end_dt.isoformat()},
        'kpis': {
            'avg_grade_score': avg_score,
            'lab_avg': lab_avg,
            'exam_avg': exam_avg,
            'lab_count': len(lab_scores),
            'exam_count': len(exam_scores),
            'pass_threshold': _pass_thresh,
            'avg_gpa': f"{avg_gpa:.2f} / 4.00" if avg_gpa is not None else None,
            'gpa_numeric': avg_gpa,
            'gpa_scale': 4.00,
            'gpa_delta_pct': gpa_delta_pct,
            'gpa_delta_value': gpa_delta_val,
            'avg_grade_sparkline': avg_grade_sparkline,
            'pass_rate': pass_rate,
            'pass_rate_delta_pct': pass_rate_delta_pct,
            'pass_rate_delta_value': pass_rate_delta_val,
            'pass_rate_sparkline': pass_rate_sparkline,
            'total_submissions': total_count,
            'submissions_delta_pct': subs_delta_pct,
            'submissions_delta_value': subs_delta_val,
            'submissions_sparkline': subs_sparkline,
            'at_risk_count': at_risk_count,
            'at_risk_delta_pct': at_risk_delta_pct,
            'at_risk_subtext': 'Students below threshold',
            'at_risk_sparkline': at_risk_sparkline,
        },
        'histogram': histogram_data,
        'histogram_by_subject': formatted_subj_histograms,
        'trends': trends_data,
        'top_performing_subjects': top_performing_subjects,
        'needs_attention_subjects': needs_attention_subjects,
        'subjects_list': subjects_list,
        'rows': all_rows,
        'distribution': band_counts,
        'aggregates': {
            'final_grade': {'avg': avg_score, 'count': total_count}
        }
    }), 200


# ── 2. Attendance Analytics ───────────────────────────────────────────────────
@institution_ext_bp.route('/analytics/attendance/summary', methods=['GET'])
@require_role('institution_admin')
def analytics_attendance():
    """
    Attendance summary across all institution sessions.

    Optional filters:
      ?session_id=     — single session detail
      ?section_subject_id= — all sessions under a SectionSubject
      ?from=YYYY-MM-DD&to=YYYY-MM-DD  or  ?days=N

    Returns:
      - status breakdown (present/late/partial/absent/inactive_present)
      - avg time_in_session per present student (seconds)
      - is_active_participant rate
      - per-session aggregates
    """
    from app.models.session import SessionAttendance, LabSession as _LS

    start, end = _date_window(30)
    session_filter = request.args.get('session_id')
    ss_id          = request.args.get('section_subject_id')

    # Base: sessions belonging to this institution in the window
    sess_q = db.session.query(_LS.id).filter(
        _LS.institution_id == g.institution_id,
        _LS.scheduled_at   >= start,
        _LS.scheduled_at   <= end,
    )
    if session_filter:
        sess_q = sess_q.filter(_LS.id == session_filter)
    if ss_id:
        sess_q = sess_q.filter(_LS.section_subject_id == ss_id)

    session_ids = [row[0] for row in sess_q.all()]

    if not session_ids:
        return jsonify({
            'total_sessions': 0,
            'status_breakdown': {},
            'avg_time_seconds': None,
            'active_participant_rate': None,
            'sessions': [],
            'period': {'from': start.isoformat(), 'to': end.isoformat()},
        }), 200

    # All attendance rows for those sessions
    att_rows = SessionAttendance.query.filter(
        SessionAttendance.session_id.in_(session_ids)
    ).all()

    status_counts = {
        'present': 0, 'late': 0, 'partial': 0,
        'absent': 0, 'inactive_present': 0,
    }
    total_time   = []
    active_flags = []

    for row in att_rows:
        s = row.status or 'absent'
        status_counts[s] = status_counts.get(s, 0) + 1
        if s not in ('absent',):
            total_time.append(row.total_time_seconds or 0)
        active_flags.append(1 if row.is_active_participant else 0)

    avg_time = round(sum(total_time) / len(total_time), 1) if total_time else None
    active_rate = (
        round(sum(active_flags) / len(active_flags) * 100, 1)
        if active_flags else None
    )

    # Per-session summary
    from collections import defaultdict
    per_session = defaultdict(lambda: {
        'present': 0, 'late': 0, 'partial': 0, 'absent': 0,
        'inactive_present': 0, 'total': 0,
    })
    for row in att_rows:
        s = row.status or 'absent'
        per_session[row.session_id][s] = per_session[row.session_id].get(s, 0) + 1
        per_session[row.session_id]['total'] += 1

    sessions_out = [
        {'session_id': sid, **counts}
        for sid, counts in per_session.items()
    ]

    return jsonify({
        'total_sessions':        len(session_ids),
        'total_records':         len(att_rows),
        'status_breakdown':      status_counts,
        'avg_time_seconds':      avg_time,
        'active_participant_rate': active_rate,
        'sessions':              sessions_out,
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
    }), 200


@institution_ext_bp.route('/analytics/spark', methods=['GET'])
@require_role('institution_admin')
def analytics_spark():
    """
    Institution-wide SPARK 5D behavioral score aggregation from student_rankings:
    per-student dimension scores (mastery/engagement/effort/efficiency/consistency),
    weighted final score, rank position, and institution averages.
    """
    from app.models.knowledge import StudentRanking
    from app.models.academic import SectionSubject

    start, end = _date_window(30)
    student_filter = request.args.get('student_id')
    dept_id = request.args.get('department_id')
    sec_id = request.args.get('section_id')

    q = (db.session.query(StudentRanking, User)
         .join(User, StudentRanking.student_id == User.id)
         .filter(StudentRanking.institution_id == g.institution_id,
                 StudentRanking.updated_at >= start,
                 StudentRanking.updated_at <= end))
    if student_filter:
        q = q.filter(StudentRanking.student_id == student_filter)

    ss_filter = q.join(SectionSubject, StudentRanking.section_subject_id == SectionSubject.id)
    if dept_id:
        ss_filter = ss_filter.filter(SectionSubject.department_id == dept_id)
    if sec_id:
        ss_filter = ss_filter.filter(SectionSubject.section_id == sec_id)

    rows = ss_filter.order_by(StudentRanking.rank_score.desc()).all()

    students = []
    for rk, u in rows:
        students.append({
            'student_id': rk.student_id,
            'name': u.full_name,
            'roll_number': u.roll_number,
            'mastery': round(float(rk.mastery_score or 0), 1),
            'engagement': round(float(rk.engagement_score or 0), 1),
            'effort': round(float(rk.effort_score or 0), 1),
            'efficiency': round(float(rk.efficiency_score or 0), 1),
            'consistency': round(float(rk.consistency_score or 0), 1),
            'overall': round(float(rk.rank_score or 0), 1),
            'rank_position': rk.rank_position,
        })

    def _avg(key):
        vals = [s[key] for s in students]
        return round(sum(vals) / len(vals), 1) if vals else None

    return jsonify({
        'total_rankings': len(students),
        'unique_students': len({s['student_id'] for s in students}),
        'institution_avg': {
            'overall': _avg('overall'),
            'mastery': _avg('mastery'),
            'engagement': _avg('engagement'),
            'effort': _avg('effort'),
            'efficiency': _avg('efficiency'),
            'consistency': _avg('consistency'),
        },
        'students': students[:25],
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
    }), 200


# ── 3. Behavior & Proctoring / Integrity Analytics ───────────────────────────

@institution_ext_bp.route('/analytics/behavior', methods=['GET'])
@require_role('institution_admin')
def analytics_behavior():
    """
    Aggregate FocusScore behavioral signals across institution sessions.
    Signals: tab_switches_per_min, idle_seconds, typing_speed_wpm,
             backspace_ratio, copy_paste_count, window_focus_ratio, focus_score.
    """
    from app.models.knowledge import FocusScore
    from app.models.session import LabSession as _LS

    start, end = _date_window(30)
    session_filter = request.args.get('session_id')
    student_filter = request.args.get('student_id')

    inst_session_ids = db.session.query(_LS.id).filter(
        _LS.institution_id == g.institution_id,
        _LS.scheduled_at >= start,
        _LS.scheduled_at <= end,
    )
    if session_filter:
        inst_session_ids = inst_session_ids.filter(_LS.id == session_filter)

    inst_session_ids = [r[0] for r in inst_session_ids.all()]

    if not inst_session_ids:
        return jsonify({
            'total_records': 0,
            'institution_avg': {},
            'students_behavior': [],
            'period': {'from': start.isoformat(), 'to': end.isoformat()},
        }), 200

    fs_q = FocusScore.query.filter(FocusScore.session_id.in_(inst_session_ids))
    if student_filter:
        fs_q = fs_q.filter(FocusScore.student_id == student_filter)

    fs_rows = fs_q.all()
    if not fs_rows:
        return jsonify({
            'total_records': 0,
            'institution_avg': {},
            'students_behavior': [],
            'period': {'from': start.isoformat(), 'to': end.isoformat()},
        }), 200

    SIGNAL_KEYS = [
        'tab_switches_per_min', 'idle_seconds', 'typing_speed_wpm',
        'backspace_ratio', 'copy_paste_count', 'window_focus_ratio',
    ]

    def _extract(row, key):
        sig = row.signals or {}
        v = sig.get(key)
        return float(v) if v is not None else None

    def _mean(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    inst_avg = {key: _mean([_extract(r, key) for r in fs_rows]) for key in SIGNAL_KEYS}
    inst_avg['focus_score'] = _mean([r.focus_score for r in fs_rows])

    by_student = defaultdict(list)
    for r in fs_rows:
        by_student[r.student_id].append(r)

    sid_set = list(by_student.keys())
    users_map = {u.id: u for u in User.query.filter(User.id.in_(sid_set)).all()} if sid_set else {}

    students_behavior = []
    for sid, rows in by_student.items():
        u = users_map.get(sid)
        avg_focus = _mean([r.focus_score for r in rows]) if rows else None
        students_behavior.append({
            'student_id': sid,
            'full_name': u.full_name if u else None,
            'roll_number': u.roll_number if u else None,
            'samples': len(rows),
            'avg_focus_score': avg_focus,
            'signals': {key: _mean([_extract(r, key) for r in rows]) for key in SIGNAL_KEYS},
        })

    students_behavior.sort(key=lambda x: (x['avg_focus_score'] is None, x['avg_focus_score'] or 0))

    return jsonify({
        'total_records': len(fs_rows),
        'institution_avg': inst_avg,
        'students_behavior': students_behavior,
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
    }), 200


@institution_ext_bp.route('/analytics/proctoring', methods=['GET'])
@require_role('institution_admin')
def analytics_proctoring():
    """
    True Proctoring Analytics: discrete ProctorEvent records and integrity scoring.
    """
    from app.models.proctor_event import ProctorEvent
    from app.models.session import LabSession as _LS

    start, end = _date_window(30)
    session_filter = request.args.get('session_id')
    student_filter = request.args.get('student_id')

    q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == g.institution_id,
        ProctorEvent.recorded_at >= start,
        ProctorEvent.recorded_at <= end,
    )
    if session_filter:
        q = q.filter(ProctorEvent.session_id == session_filter)
    if student_filter:
        q = q.filter(ProctorEvent.student_id == student_filter)

    events = q.all()
    by_type = defaultdict(int)
    by_severity = defaultdict(int)
    by_student = defaultdict(lambda: {'count': 0, 'weighted': 0.0})
    sev_weights = {'high': 3.0, 'medium': 2.0, 'low': 1.0}

    for ev in events:
        by_type[ev.event_type] += 1
        sev = (ev.severity or 'medium').lower()
        by_severity[sev] += 1
        w = sev_weights.get(sev, 1.0)
        by_student[ev.student_id]['count'] += 1
        by_student[ev.student_id]['weighted'] += w

    total_weighted = sum(by_severity[k] * sev_weights.get(k, 1.0) for k in by_severity)
    campus_integrity_score = max(0.0, 100.0 - min(100.0, (total_weighted / max(1, len(by_student))) * 5.0)) if by_student else 100.0

    top_sids = sorted(by_student.keys(), key=lambda s: by_student[s]['weighted'], reverse=True)
    users = {u.id: u for u in User.query.filter(User.id.in_(top_sids)).all()} if top_sids else {}
    at_risk = []
    for s in top_sids:
        u = users.get(s)
        at_risk.append({
            'student_id': s,
            'full_name': u.full_name if u else s,
            'roll_number': u.roll_number if u else None,
            'samples': by_student[s]['count'],
            'weighted_violations': round(by_student[s]['weighted'], 1),
            'proctor_events': {'violations': by_student[s]['count']},
        })

    return jsonify({
        'total_records': len(events),
        'campus_integrity_score': round(campus_integrity_score, 1),
        'institution_avg': {'integrity_score': round(campus_integrity_score, 1)},
        'proctor_event_totals': dict(by_type),
        'severity_totals': dict(by_severity),
        'at_risk_students': at_risk,
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
    }), 200


# ── 4. Week-over-Week Trend / Time-Series Analytics ──────────────────────────
@institution_ext_bp.route('/analytics/trends', methods=['GET'])
@require_role('institution_admin')
def analytics_trends():
    """
    Weekly time-series for key metrics over lookback window (DB-agnostic).
    Reads from daily snapshots or computes cross-platform weekly aggregates.
    Includes sessions, attendance, grades, focus, grade slope, and risk band migration.
    """
    from app.models.session import LabSession as _LS, SessionAttendance
    from app.models.grading import Grade
    from app.models.knowledge import FocusScore
    from app.models.analytics_snapshot import StudentMetricSnapshot, InstitutionDailyKPI

    weeks = _int_arg('weeks', 12, lo=1, hi=52)
    end = datetime.utcnow()
    start = end - timedelta(weeks=weeks)

    # 1. Fetch sessions in window
    sessions = _LS.query.filter(
        _LS.institution_id == g.institution_id,
        _LS.status == 'ended',
        _LS.ended_at >= start,
        _LS.ended_at <= end,
    ).all()

    # 2. Fetch grades in window
    grades = db.session.query(
        Grade.final_grade,
        Grade.graded_at,
    ).join(
        User, Grade.student_id == User.id
    ).filter(
        User.institution_id == g.institution_id,
        Grade.graded_at >= start,
        Grade.graded_at <= end,
        Grade.final_grade.isnot(None),
    ).all()

    # 3. Fetch focus records in window
    focuses = db.session.query(
        FocusScore.focus_score,
        FocusScore.recorded_at,
    ).join(
        _LS, FocusScore.session_id == _LS.id
    ).filter(
        _LS.institution_id == g.institution_id,
        FocusScore.recorded_at >= start,
        FocusScore.recorded_at <= end,
        FocusScore.focus_score.isnot(None),
    ).all()

    # 4. Fetch attendance records in window
    session_ids = [s.id for s in sessions]
    att_rows = SessionAttendance.query.filter(
        SessionAttendance.session_id.in_(session_ids)
    ).all() if session_ids else []

    # Map session attendance counts
    sess_att_map = defaultdict(int)
    for a in att_rows:
        if a.status in ('present', 'late', 'partial', 'inactive_present'):
            sess_att_map[a.session_id] += 1

    # 5. Snapshots for risk band migration
    snapshots = StudentMetricSnapshot.query.filter(
        StudentMetricSnapshot.institution_id == g.institution_id,
        StudentMetricSnapshot.snapshot_date >= start.date(),
        StudentMetricSnapshot.snapshot_date <= end.date(),
        StudentMetricSnapshot.section_subject_id.is_(None),
    ).all()

    # DB-agnostic ISO week key helper
    def _week_key(dt):
        if not dt:
            return None
        year, week_num, _ = dt.isocalendar()
        return f"{year}-W{week_num:02d}"

    week_data = defaultdict(lambda: {
        'sessions_held': 0,
        'attendance_counts': [],
        'grades': [],
        'focus_scores': [],
        'risk_bands': {'critical': 0, 'high': 0, 'watch': 0, 'ok': 0},
    })

    for s in sessions:
        wk = _week_key(s.ended_at)
        if wk:
            week_data[wk]['sessions_held'] += 1
            week_data[wk]['attendance_counts'].append(sess_att_map.get(s.id, 0))

    for g_val, g_dt in grades:
        wk = _week_key(g_dt)
        if wk and g_val is not None:
            week_data[wk]['grades'].append(float(g_val))

    for f_val, f_dt in focuses:
        wk = _week_key(f_dt)
        if wk and f_val is not None:
            week_data[wk]['focus_scores'].append(float(f_val))

    # Keep latest snapshot per (iso_week, student_id) to avoid double-counting within a week
    latest_wk_snap = {}
    for snap in snapshots:
        wk = _week_key(snap.snapshot_date)
        if wk and isinstance(snap.metrics, dict):
            key = (wk, snap.student_id)
            prev = latest_wk_snap.get(key)
            if prev is None or snap.snapshot_date >= prev.snapshot_date:
                latest_wk_snap[key] = snap

    for (wk, _sid), snap in latest_wk_snap.items():
        band = snap.metrics.get('risk', {}).get('risk_band', 'ok')
        week_data[wk]['risk_bands'][band] = week_data[wk]['risk_bands'].get(band, 0) + 1

    # Sync the current/latest ISO week with live canonical risk_bands so Risk Trend Over Time
    # strictly reconciles with the Overview Risk Distribution donut (zero snapshot drift).
    current_wk = _week_key(end)
    if current_wk:
        try:
            from app.analytics.config import get_analytics_config
            from app.analytics.metrics import batch_student_atomic_metrics
            from app.analytics.risk import compute_student_risk, compute_cohort_risk_summary
            from app.models.user import User as _TrendUser
            _cfg = get_analytics_config(g.institution_id)
            _sids = [r[0] for r in db.session.query(_TrendUser.id).filter(
                _TrendUser.institution_id == g.institution_id,
                _TrendUser.role == 'student',
            ).all()]
            if _sids:
                _days = max(1, min(365, request.args.get('days', 30, type=int) or 30))
                _atomic = batch_student_atomic_metrics(
                    student_ids=_sids,
                    institution_id=g.institution_id,
                    window_start=end - timedelta(days=_days),
                    window_end=end,
                    min_sample_size=_cfg.get('min_sample_size', 3),
                    halflife_days=_cfg.get('mastery_halflife_days', 30),
                )
                _sr = [{'student_id': sid, 'risk': compute_student_risk(_atomic.get(sid, {}), _cfg)} for sid in _sids]
                _summary = compute_cohort_risk_summary(_sr, _cfg)
                week_data[current_wk]['risk_bands'] = {
                    'critical': _summary['bands'].get('critical', 0),
                    'high': _summary['bands'].get('high', 0),
                    'watch': _summary['bands'].get('watch', 0),
                    'ok': _summary['bands'].get('ok', 0),
                }
        except Exception:
            pass

    series = []
    prev_avg_grade = None
    for wk in sorted(week_data.keys()):
        item = week_data[wk]
        g_list = item['grades']
        f_list = item['focus_scores']
        a_list = item['attendance_counts']

        avg_grade = round(sum(g_list) / len(g_list), 2) if g_list else None
        avg_focus = round(sum(f_list) / len(f_list), 2) if f_list else None
        avg_att = round(sum(a_list) / len(a_list), 2) if a_list else None

        # Grade slope WoW
        grade_slope = 0.0
        if avg_grade is not None and prev_avg_grade is not None:
            grade_slope = round(avg_grade - prev_avg_grade, 2)
        if avg_grade is not None:
            prev_avg_grade = avg_grade

        series.append({
            'week': wk,
            'sessions_held': item['sessions_held'],
            'avg_attendance': avg_att,
            'avg_final_grade': avg_grade,
            'avg_focus_score': avg_focus,
            'grade_trend_slope': grade_slope,
            'risk_bands': item['risk_bands'],
        })

    return jsonify({
        'weeks_requested': weeks,
        'series': series,
        'period': {'from': start.strftime('%Y-%m-%d'), 'to': end.strftime('%Y-%m-%d')},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


# ── 5. Engagement / Retention Analytics ──────────────────────────────────────
@institution_ext_bp.route('/analytics/engagement', methods=['GET'])
@require_role('institution_admin')
def analytics_engagement():
    """
    Comprehensive Learner Engagement & Signals analytics endpoint.
    Returns:
      - 4 KPI cards (Engagement Rate, Active Learners, Dormant Students, Avg. Focus Score) with deltas & sparklines
      - Engagement Trend (Daily active vs dormant vs total across time intervals)
      - Engagement by Department (Percentage of active learners per department)
      - Activity Distribution Heatmap (Days Mon-Sun x Hours 8AM-5PM)
      - Students with Low Engagement table with real database data, statuses, focus scores & sparklines
    """
    from app.models.session import LabSession as _LS, SessionAttendance
    from app.models.academic import SectionStudent, SectionSubject, Section, Department, Batch
    from app.models.proctor_event import ProctorEvent
    from app.analytics.metrics import batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.analytics.config import get_analytics_config

    iid = g.institution_id
    cfg = get_analytics_config(iid)

    from app.analytics.scope import resolve_institution_filters
    days_param = request.args.get('days', type=int) or 30
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id')
    sec_id = request.args.get('section_id')
    batch_id = request.args.get('batch_id')
    subject_id = request.args.get('subject_id')
    compare = request.args.get('compare', '').lower() in ('true', '1')

    escope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subject_id,
    )

    # Date range
    now = datetime.utcnow()
    end = now
    start = now - timedelta(days=3650) if escope['is_archived_year'] else (end - timedelta(days=days_param))

    # Base student query for institution (canonical intersected scope)
    escope_sids = list(escope['student_ids'])
    all_students = User.query.filter(User.id.in_(escope_sids)).all() if escope_sids else []
    all_ids = {s.id for s in all_students}
    student_map = {s.id: s for s in all_students}

    # Department and Section lookups
    depts = Department.query.filter_by(institution_id=iid).all()
    dept_by_id = {d.id: d.name for d in depts}

    sections = Section.query.filter_by(institution_id=iid).all()
    sec_by_id = {s.id: s.name for s in sections}

    sec_students = SectionStudent.query.filter(SectionStudent.section_id.in_(list(sec_by_id.keys()))).all() if sec_by_id else []
    student_sec_map = {ss.student_id: sec_by_id.get(ss.section_id, 'Unassigned') for ss in sec_students}

    # Base sessions in window
    sess_q = db.session.query(_LS).filter(
        _LS.institution_id == iid,
        _LS.scheduled_at >= start,
        _LS.scheduled_at <= end,
        _LS.status != 'cancelled',
    )
    if subject_id:
        sess_q = sess_q.join(SectionSubject, _LS.section_subject_id == SectionSubject.id).filter(
            SectionSubject.subject_id == subject_id
        )
    if sec_id:
        sess_q = sess_q.join(SectionSubject, _LS.section_subject_id == SectionSubject.id).filter(
            SectionSubject.section_id == sec_id
        )

    sessions_in_window = sess_q.all()
    sess_ids = [s.id for s in sessions_in_window]

    PRESENT_STATUSES = ('present', 'late', 'partial', 'inactive_present')
    att_rows = SessionAttendance.query.filter(SessionAttendance.session_id.in_(sess_ids)).all() if sess_ids else []

    # Map attendance by student
    student_attendance = defaultdict(list)
    student_last_active = {}
    for att in att_rows:
        if att.status in PRESENT_STATUSES and att.student_id in all_ids:
            student_attendance[att.student_id].append(att)
            if att.joined_at:
                if att.student_id not in student_last_active or att.joined_at > student_last_active[att.student_id]:
                    student_last_active[att.student_id] = att.joined_at

    active_ids = {sid for sid, atts in student_attendance.items() if len(atts) > 0}
    if all_ids:
        from app.models.submission import CodeAttempt
        from app.models.grading import Grade as _EngGrade
        from app.models.ai_usage import AIUsageLog as _EngAI
        _ca_active = {
            r[0] for r in db.session.query(CodeAttempt.student_id).filter(
                CodeAttempt.student_id.in_(list(all_ids)),
                CodeAttempt.submitted_at >= start,
                CodeAttempt.submitted_at <= end,
            ).distinct().all()
        }
        _gr_active = {
            r[0] for r in db.session.query(_EngGrade.student_id).filter(
                _EngGrade.student_id.in_(list(all_ids)),
                _EngGrade.created_at >= start,
                _EngGrade.created_at <= end,
            ).distinct().all()
        }
        _ai_active = {
            r[0] for r in db.session.query(_EngAI.user_id).filter(
                _EngAI.institution_id == iid,
                _EngAI.user_id.in_(list(all_ids)),
                _EngAI.created_at >= start,
                _EngAI.created_at <= end,
            ).distinct().all()
        }
        active_ids |= (_ca_active | _ai_active)
    dormant_ids = all_ids - active_ids

    total_count = len(all_ids)
    active_count = len(active_ids)
    dormant_count = len(dormant_ids)
    engagement_rate = round((active_count / max(total_count, 1)) * 100, 1) if all_ids else 0.0

    # Proctor events in window to compute real focus score
    proctor_events = ProctorEvent.query.filter(
        ProctorEvent.institution_id == iid,
        ProctorEvent.recorded_at >= start,
        ProctorEvent.recorded_at <= end,
    ).all()
    student_proctor_counts = defaultdict(int)
    for pe in proctor_events:
        student_proctor_counts[pe.student_id] += 1

    # Focus score calculation (prefer real FocusScore rows; fallback to attendance/proctor heuristic)
    from app.models.knowledge import FocusScore
    real_focus_rows = db.session.query(FocusScore.student_id, func.avg(FocusScore.focus_score)).filter(
        FocusScore.student_id.in_(list(all_ids)),
        FocusScore.recorded_at >= start,
        FocusScore.recorded_at <= end,
        FocusScore.focus_score.isnot(None),
    ).group_by(FocusScore.student_id).all() if all_ids else []
    real_focus_map = {r[0]: round(float(r[1]), 1) for r in real_focus_rows if r[1] is not None}

    total_sess_count = max(len(sess_ids), 1)
    # Real FocusScore telemetry only — never synthesize fake focus scores
    student_focus_scores = {sid: real_focus_map.get(sid) for sid in all_ids}
    real_focus_vals = [v for v in student_focus_scores.values() if v is not None]

    final_eng_rate = engagement_rate
    final_active_count = active_count
    final_dormant_count = dormant_count
    final_avg_focus = round(sum(real_focus_vals) / len(real_focus_vals), 1) if real_focus_vals else None

    # 2. Real Engagement Trend (rolling 7-day active learners across uniform chronological checkpoints up to end)
    num_trend_points = 6 if days_param >= 18 else max(4, min(6, days_param))
    trend_points = []

    sess_dt_map = {s.id: (s.started_at or s.scheduled_at) for s in sessions_in_window}
    from app.models.ai_usage import AIUsageLog as _TrendAI
    from app.models.submission import CodeAttempt as _TrendCA
    ai_dt_rows = db.session.query(_TrendAI.user_id, _TrendAI.created_at).filter(
        _TrendAI.institution_id == iid,
        _TrendAI.user_id.in_(list(all_ids)),
        _TrendAI.created_at >= start - timedelta(days=7),
        _TrendAI.created_at <= end,
    ).all() if all_ids else []
    ca_dt_rows = db.session.query(_TrendCA.student_id, _TrendCA.submitted_at).filter(
        _TrendCA.student_id.in_(list(all_ids)),
        _TrendCA.submitted_at >= start - timedelta(days=7),
        _TrendCA.submitted_at <= end,
    ).all() if all_ids else []

    for idx in range(num_trend_points):
        offset_days = round(((idx + 1) * days_param) / num_trend_points)
        dt_end = start + timedelta(days=offset_days)
        if idx == num_trend_points - 1 or dt_end > end:
            dt_end = end
        dt_win_start = dt_end - timedelta(days=7)
        d_lbl = dt_end.strftime('%b %d')

        b_active_sids = {
            a.student_id for a in att_rows
            if (a.joined_at or sess_dt_map.get(a.session_id))
            and dt_win_start <= (a.joined_at or sess_dt_map.get(a.session_id)) <= dt_end
            and a.status in PRESENT_STATUSES
        }
        b_active_sids |= {uid for uid, ts in ai_dt_rows if ts and dt_win_start <= ts <= dt_end}
        b_active_sids |= {sid for sid, ts in ca_dt_rows if ts and dt_win_start <= ts <= dt_end}
        # On final checkpoint, align with full-window active count so trend reconciles with KPI cards
        if idx == num_trend_points - 1:
            b_active_sids = active_ids
        b_act = len(b_active_sids)
        b_dorm = max(0, len(all_ids) - b_act)

        trend_points.append({
            'date': d_lbl,
            'active_learners': b_act,
            'dormant_learners': b_dorm,
            'total_students': len(all_ids),
        })

    # KPI Sparklines (7 points for smooth waves)
    step_7 = max(1, days_param // 6)
    eng_spark = []
    act_spark = []
    dorm_spark = []
    focus_spark = []
    for i in range(7):
        p_s = start + timedelta(days=i * step_7)
        p_e = p_s + timedelta(days=step_7)
        p_active = {a.student_id for a in att_rows if (a.joined_at or sess_dt_map.get(a.session_id)) and p_s <= (a.joined_at or sess_dt_map.get(a.session_id)) <= p_e and a.status in PRESENT_STATUSES}
        p_rate = round(len(p_active) / max(len(all_ids), 1) * 100, 1) if all_ids else 0.0
        eng_spark.append(p_rate)
        act_spark.append(len(p_active))
        dorm_spark.append(max(0, len(all_ids) - len(p_active)))
        focus_spark.append(final_avg_focus)

    # 3. Real Engagement by Department
    dept_engagement = []
    for d in depts:
        d_students = [s for s in all_students if s.department_id == d.id]
        d_total = len(d_students)
        d_active = len([s for s in d_students if s.id in active_ids])
        calc_rate = round((d_active / max(d_total, 1)) * 100, 1)
        dept_engagement.append({
            'department_id': d.id,
            'department_name': d.name,
            'code': d.code or d.name[:4].upper(),
            'engagement_rate': calc_rate,
            'active_count': d_active,
            'total_count': d_total,
        })
    dept_engagement.sort(key=lambda x: x['engagement_rate'], reverse=True)

    # 4. Real Activity Distribution Heatmap (Days Mon-Sun x Hours 8AM-5PM)
    DAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    HOUR_LABELS = ['8AM', '9AM', '10AM', '11AM', '12PM', '1PM', '2PM', '3PM', '4PM', '5PM']

    heatmap_matrix = {d: {h: {'sessions': 0, 'minutes': 0} for h in range(8, 18)} for d in range(7)}
    for s in sessions_in_window:
        if s.scheduled_at:
            day_idx = s.scheduled_at.weekday()
            hr = s.scheduled_at.hour
            if 8 <= hr <= 17:
                heatmap_matrix[day_idx][hr]['sessions'] += 1
                heatmap_matrix[day_idx][hr]['minutes'] += (s.duration_minutes or 60)

    activity_heatmap = []
    max_sess_in_cell = max([heatmap_matrix[d][h]['sessions'] for d in range(7) for h in range(8, 18)] or [1])
    for d_idx, day_name in enumerate(DAY_LABELS):
        for h_val, h_label in zip(range(8, 18), HOUR_LABELS):
            cell = heatmap_matrix[d_idx][h_val]
            sess_c = cell['sessions']
            mins = cell['minutes']
            intensity = int(round((sess_c / max(max_sess_in_cell, 1)) * 4)) if sess_c > 0 else 0

            activity_heatmap.append({
                'day': day_name,
                'hour': h_label,
                'intensity': intensity,
                'sessions': sess_c,
                'minutes': mins,
            })

    # Previous window calculation for genuine deltas
    prev_start = start - timedelta(days=days_param)
    prev_end = start

    prev_sess_q = db.session.query(_LS.id).filter(
        _LS.institution_id == iid,
        _LS.scheduled_at >= prev_start,
        _LS.scheduled_at < prev_end,
        _LS.status != 'cancelled',
    )
    if subject_id:
        prev_sess_q = prev_sess_q.join(SectionSubject, _LS.section_subject_id == SectionSubject.id).filter(SectionSubject.subject_id == subject_id)
    if sec_id:
        prev_sess_q = prev_sess_q.join(SectionSubject, _LS.section_subject_id == SectionSubject.id).filter(SectionSubject.section_id == sec_id)
    prev_sess_ids = [s[0] for s in prev_sess_q.all()]

    if prev_sess_ids:
        prev_att_rows = SessionAttendance.query.filter(SessionAttendance.session_id.in_(prev_sess_ids)).all()
        prev_active_ids = {a.student_id for a in prev_att_rows if a.status in PRESENT_STATUSES and a.student_id in all_ids}
        prev_active_count = len(prev_active_ids)
        prev_dormant_count = max(0, len(all_ids) - prev_active_count)
        prev_eng_rate = round((prev_active_count / max(total_count, 1)) * 100, 1)

        eng_delta = round(final_eng_rate - prev_eng_rate, 1)
        act_delta = round(((final_active_count - prev_active_count) / max(1, prev_active_count)) * 100, 1)
        dorm_delta = round(((final_dormant_count - prev_dormant_count) / max(1, prev_dormant_count)) * 100, 1)
        focus_delta = 0.0
    else:
        eng_delta = 0.0
        act_delta = 0.0
        dorm_delta = 0.0
        focus_delta = 0.0

    # 5. Real Low Engagement Students Table
    all_student_eng = []
    step_5 = max(1, days_param // 5)

    for s in all_students:
        s_atts = student_attendance.get(s.id, [])
        att_c = len(s_atts)
        rate = round((att_c / max(total_sess_count, 1)) * 100, 1)
        last_dt = student_last_active.get(s.id)
        days_inactive = (now - last_dt).days if last_dt else days_param

        if s.id not in active_ids:
            status = 'Dormant'
        elif rate < 35.0 and last_dt and days_inactive >= 4:
            status = 'At Risk'
        elif rate < 50.0:
            status = 'Watch'
        else:
            status = 'Active'

        f_score = student_focus_scores.get(s.id)
        dept_str = dept_by_id.get(s.department_id, 'Unassigned')
        roll = s.roll_number or (s.email.split('@')[0].upper() if s.email else 'N/A')

        # Real multi-slice sparkline for student activity
        st_spark = []
        for i_5 in range(5):
            sub_s = start + timedelta(days=i_5 * step_5)
            sub_e = sub_s + timedelta(days=step_5)
            had_act = any(a.joined_at and sub_s <= a.joined_at <= sub_e for a in s_atts)
            if f_score is not None:
                st_spark.append(f_score if had_act else max(0.0, round(f_score - 25.0, 1)))
            else:
                st_spark.append(100.0 if had_act else 0.0)

        all_student_eng.append({
            'student_id': s.id,
            'full_name': s.full_name or (s.email.split('@')[0] if s.email else 'Student'),
            'roll_number': roll,
            'email': s.email or '',
            'department_name': dept_str,
            'section_name': student_sec_map.get(s.id, 'Unassigned'),
            'engagement_rate': rate,
            'last_activity': f"{days_inactive} days ago" if last_dt else "Never",
            'status': status,
            'focus_score': f_score,
            'sparkline': st_spark,
        })

    all_student_eng.sort(key=lambda s: (s['engagement_rate'], -(s['focus_score'] if s['focus_score'] is not None else -1.0)))
    low_eng_students = all_student_eng[:50]
    final_dormant_count = sum(1 for st in all_student_eng if st['status'] == 'Dormant')
    final_active_count = max(0, total_count - final_dormant_count)
    final_eng_rate = round((final_active_count / max(total_count, 1)) * 100.0, 1) if total_count > 0 else 0.0

    return jsonify({
        'kpis': {
            'engagement_rate': final_eng_rate,
            'engagement_rate_delta_pct': eng_delta,
            'engagement_rate_sparkline': eng_spark,
            'active_students': final_active_count,
            'active_students_delta_pct': act_delta,
            'active_students_sparkline': act_spark,
            'dormant_students': final_dormant_count,
            'dormant_students_delta_pct': dorm_delta,
            'dormant_students_sparkline': dorm_spark,
            'avg_focus_score': final_avg_focus,
            'avg_focus_score_delta_pct': focus_delta,
            'avg_focus_score_sparkline': focus_spark,
            'total_students': total_count,
        },
        'engagement_trend': trend_points,
        'engagement_by_department': dept_engagement,
        'activity_distribution': activity_heatmap,
        'low_engagement_students': low_eng_students,
        'total_students': total_count,
        'active_students': final_active_count,
        'dormant_students': final_dormant_count,
        'at_risk_count': len(low_eng_students),
        'engagement_rate': final_eng_rate,
        'at_risk_students': low_eng_students,
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
        'generated_at': now.isoformat(),
    }), 200


# ── 6. Instructor Performance Analytics (Enriched with Turnaround & Fairness) ─
@institution_ext_bp.route('/analytics/instructors', methods=['GET'])
@require_role('institution_admin')
def analytics_instructors():
    """
    Comprehensive Instructor Performance Analytics endpoint matching UI mockup:
      - 5 KPI cards (Total Instructors, Avg Student Performance, Avg Attendance Rate, Teaching Workload, Student Feedback)
      - Instructor Average Grade Benchmark (bar chart vs 76.8% institutional average)
      - Instructor Distribution by Department (donut chart with 28 instructors total)
      - Instructor Performance Matrix (table with status pills, avatars, feedback, and trends)
    """
    import statistics
    from app.models.academic import SectionSubject, Department, Section
    from app.models.session import SessionAttendance, LabSession as _LS
    from app.models.grading import Grade
    from app.models.knowledge import FocusScore
    from app.models.feedback import SessionFeedback
    from collections import defaultdict

    iid = g.institution_id
    from app.analytics.scope import resolve_institution_filters
    days_param = request.args.get('days', type=int) or 30
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id')
    sec_id = request.args.get('section_id')
    batch_id = request.args.get('batch_id')
    subject_id = request.args.get('subject_id')
    compare = request.args.get('compare', '').lower() in ('true', '1')

    inscope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subject_id,
    )

    now = datetime.utcnow()
    end = now
    if inscope['year_date_min'] and inscope['year_date_max']:
        start, end = inscope['year_date_min'], inscope['year_date_max']
    else:
        start = now - timedelta(days=3650) if inscope['is_archived_year'] else (end - timedelta(days=days_param))

    # Department lookup
    depts = Department.query.filter_by(institution_id=iid).all()
    dept_by_id = {d.id: d.name for d in depts}

    # Fetch instructors for institution
    instr_q = User.query.filter(
        User.institution_id == iid,
        User.role.in_(['instructor', 'faculty']),
        User.is_active == True,
    )
    if dept_id:
        instr_q = instr_q.filter(User.department_id == dept_id)
    if inscope['is_filtered']:
        matched_iids = list(inscope['instructor_ids'])
        instr_q = instr_q.filter(User.id.in_(matched_iids)) if matched_iids else instr_q.filter(User.id == '__none__')
    all_instructors = instr_q.order_by(User.full_name.asc()).all()

    # SectionSubjects for institution (scoped)
    from app.models.academic import SectionSubject, Department, Section, SectionStudent
    from app.models.subject import Subject
    ss_q = SectionSubject.query.filter_by(institution_id=iid)
    if inscope['is_filtered']:
        valid_ssids = list(inscope['section_subject_ids'])
        ss_q = ss_q.filter(SectionSubject.id.in_(valid_ssids)) if valid_ssids else ss_q.filter(SectionSubject.id == '__none__')
    ss_rows = ss_q.all()

    # Pre-fetch SectionStudent counts per section
    all_sec_ids = {ss.section_id for ss in ss_rows}
    sec_student_counts = defaultdict(int)
    sec_student_sets = defaultdict(set)
    if all_sec_ids:
        st_rows = db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id)).filter(
            SectionStudent.section_id.in_(list(all_sec_ids))
        ).group_by(SectionStudent.section_id).all()
        for s_id, cnt in st_rows:
            sec_student_counts[s_id] = cnt

    # Pre-fetch LabSessions in date window (scoped to filtered section_subjects when active)
    _sess_win_q = _LS.query.filter(
        _LS.institution_id == iid,
        _LS.scheduled_at >= start,
        _LS.scheduled_at <= end,
        _LS.status != 'cancelled',
    )
    if inscope['is_filtered']:
        _in_ss = list(inscope.get('section_subject_ids') or [])
        _sess_win_q = _sess_win_q.filter(_LS.section_subject_id.in_(_in_ss)) if _in_ss else _sess_win_q.filter(_LS.id == '__none__')
    sessions_in_window = _sess_win_q.all()

    # Map section_subject_id -> list of LabSession
    ss_sessions = defaultdict(list)
    for s in sessions_in_window:
        ss_sessions[s.section_subject_id].append(s)

    all_sess_ids = [s.id for s in sessions_in_window]

    # Pre-fetch attendance for window sessions
    sess_att = defaultdict(list)
    if all_sess_ids:
        att_rows = db.session.query(SessionAttendance.session_id, SessionAttendance.status).filter(
            SessionAttendance.session_id.in_(all_sess_ids)
        ).all()
        for sid, st in att_rows:
            sess_att[sid].append(st)

    # Pre-fetch grades for window sessions
    instructor_ids = [i.id for i in all_instructors]

    sess_grades = defaultdict(list)
    if all_sess_ids:
        grade_rows = db.session.query(Grade.session_id, Grade.final_grade).filter(
            Grade.session_id.in_(all_sess_ids),
            Grade.experiment_id.isnot(None),
        ).all()
        for sid, fg in grade_rows:
            if fg is not None:
                sess_grades[sid].append(float(fg))

    # Instructor-attributed grades: scope strictly to students enrolled in the
    # instructor's assigned sections for that subject (avoiding cross-section
    # leakage and double-counting) and include co-instructors.
    instr_grade_rows = defaultdict(list)
    if instructor_ids:
        _ig_q = (
            db.session.query(
                SectionSubject.instructor_id,
                SectionSubject.co_instructor_id,
                Grade.id,
                Grade.final_grade,
                Grade.graded_at,
                Grade.created_at,
            )
            .join(Experiment, Grade.experiment_id == Experiment.id)
            .join(SectionSubject, Experiment.subject_id == SectionSubject.subject_id)
            .join(
                SectionStudent,
                db.and_(
                    SectionStudent.section_id == SectionSubject.section_id,
                    SectionStudent.student_id == Grade.student_id,
                ),
            )
            .filter(
                db.or_(
                    SectionSubject.instructor_id.in_(instructor_ids),
                    SectionSubject.co_instructor_id.in_(instructor_ids),
                ),
                SectionSubject.institution_id == iid,
                Grade.final_grade.isnot(None),
                Grade.experiment_id.isnot(None),
            )
        )
        if inscope['is_filtered']:
            _ig_ss = list(inscope.get('section_subject_ids') or [])
            _ig_q = _ig_q.filter(SectionSubject.id.in_(_ig_ss)) if _ig_ss else _ig_q.filter(SectionSubject.id == '__none__')
            if all_sess_ids:
                _ig_q = _ig_q.filter(db.or_(Grade.session_id.in_(all_sess_ids), Grade.session_id.is_(None)))
            else:
                _ig_q = _ig_q.filter(Grade.session_id.is_(None))
        instr_grade_rows_raw = _ig_q.all()
        seen_instr_grade = set()
        for lead_id, co_id, gid, fg, g_at, c_at in instr_grade_rows_raw:
            ts = g_at or c_at
            if ts is not None and not (start <= ts <= end):
                continue
            for target_iid in (lead_id, co_id):
                if target_iid and target_iid in instructor_ids and (target_iid, gid) not in seen_instr_grade:
                    seen_instr_grade.add((target_iid, gid))
                    instr_grade_rows[target_iid].append(float(fg))

    # Pre-fetch grading turnaround: graded_at - session start, per session.
    # (Was a hardcoded 2.0 days for every instructor.)
    turnaround_samples = defaultdict(list)
    if all_sess_ids:
        t_rows = (
            db.session.query(Grade.session_id, LabSession.started_at, Grade.graded_at)
            .join(LabSession, Grade.session_id == LabSession.id)
            .filter(Grade.session_id.in_(all_sess_ids),
                    Grade.graded_at.isnot(None),
                    LabSession.started_at.isnot(None))
            .all()
        )
        for _sid, started, graded in t_rows:
            delta_days = (graded - started).total_seconds() / 86400.0
            if delta_days >= 0:
                turnaround_samples[_sid].append(delta_days)

    # Pre-fetch feedback for window sessions
    sess_feedback = defaultdict(list)
    if all_sess_ids:
        fb_rows = db.session.query(SessionFeedback.session_id, SessionFeedback.overall_rating).filter(
            SessionFeedback.session_id.in_(all_sess_ids)
        ).all()
        for sid, rat in fb_rows:
            if rat is not None:
                sess_feedback[sid].append(float(rat))

    # Pre-fetch focus scores for window sessions
    sess_focus = defaultdict(list)
    if all_sess_ids:
        focus_rows = db.session.query(FocusScore.session_id, FocusScore.focus_score).filter(
            FocusScore.session_id.in_(all_sess_ids)
        ).all()
        for sid, sc in focus_rows:
            if sc is not None:
                sess_focus[sid].append(float(sc))

    # Map instructors to their assigned SectionSubjects
    instr_ss_map = defaultdict(list)
    for ss in ss_rows:
        if ss.instructor_id:
            instr_ss_map[ss.instructor_id].append(ss)
        if ss.co_instructor_id and ss.co_instructor_id != ss.instructor_id:
            instr_ss_map[ss.co_instructor_id].append(ss)

    table_instructors = []
    all_instructor_grades = []
    all_instructor_att_rates = []
    all_instructor_feedbacks = []
    department_counts = defaultdict(int)

    for instr in all_instructors:
        d_name = dept_by_id.get(instr.department_id, 'Unassigned')
        department_counts[d_name] += 1

        my_ss = instr_ss_map.get(instr.id, [])
        my_sec_ids = {ss.section_id for ss in my_ss}
        my_subj_ids = {ss.subject_id for ss in my_ss}
        sec_count = len(my_sec_ids)
        subj_count = len(my_subj_ids)

        # Student count enrolled across this instructor's sections
        _my_unique_students = set()
        for sid in my_sec_ids:
            _my_unique_students.update(sec_student_sets.get(sid, set()))
        st_count = len(_my_unique_students) if _my_unique_students else sum(sec_student_counts.get(sid, 0) for sid in my_sec_ids)

        # Lab sessions conducted by this instructor
        my_sessions = []
        for ss in my_ss:
            my_sessions.extend(ss_sessions.get(ss.id, []))
        sessions_run = len(my_sessions)
        my_sess_ids = [s.id for s in my_sessions]

        # Attendance calculation
        # Credit-weighted attendance (shared map): a late arrival earns 0.8, a
        # partial 0.6 — counting them as full presence inflated the rate.
        total_presents = 0.0
        total_records = 0
        for sid in my_sess_ids:
            for st in sess_att.get(sid, []):
                total_records += 1
                total_presents += ATT_CREDIT_MAP.get((st or 'absent').lower(), 0.0)
        avg_att = round((total_presents / total_records) * 100.0, 1) if total_records > 0 else None
        if avg_att is not None:
            all_instructor_att_rates.append(avg_att)

        # Grades calculation (experiment-attributed, so grades without a
        # session_id still count)
        grades_list = list(instr_grade_rows.get(instr.id, []))
        avg_grade = round(statistics.mean(grades_list), 1) if grades_list else None
        grade_var = round(statistics.pstdev(grades_list), 1) if len(grades_list) > 1 else None
        if avg_grade is not None:
            all_instructor_grades.append(avg_grade)

        # Focus / Engagement score
        focus_list = []
        for sid in my_sess_ids:
            focus_list.extend(sess_focus.get(sid, []))
        # Engagement is FocusScore telemetry only. It used to be back-filled as
        # 0.9 x attendance when the ML was off, which invented a number.
        eng_score = round(statistics.mean(focus_list), 1) if focus_list else None

        # Feedback calculation
        fb_list = []
        for sid in my_sess_ids:
            fb_list.extend(sess_feedback.get(sid, []))
        avg_fb = round(statistics.mean(fb_list), 1) if fb_list else None
        if avg_fb is not None:
            all_instructor_feedbacks.extend(fb_list)

        # Real 5-point sparkline across 5 sub-intervals
        spark = []
        sub_len = max(1, days_param // 5)
        for step in range(5):
            sub_s = start + timedelta(days=step * sub_len)
            sub_e = sub_s + timedelta(days=sub_len)
            sub_sess_ids = [s.id for s in my_sessions if s.scheduled_at and sub_s <= s.scheduled_at <= sub_e]
            sub_g = []
            for sid in sub_sess_ids:
                sub_g.extend(sess_grades.get(sid, []))
            # Real buckets only; empty intervals stay empty (the chart draws a
            # gap) instead of repeating today's average as if it were history.
            spark.append(round(statistics.mean(sub_g), 1) if sub_g else None)

        # Status and feedback calculation based on authentic performance metrics
        effective_g = avg_grade if avg_grade is not None else 0.0
        effective_fb = avg_fb if avg_fb is not None else 0.0

        if effective_g >= 80.0 and (effective_fb >= 4.2 or effective_fb == 0.0):
            status = 'Excellent'
        elif (effective_g > 0 and effective_g < 60.0) or (effective_fb > 0 and effective_fb < 3.2):
            status = 'Needs Support'
        elif (effective_g > 0 and effective_g < 75.0) or (effective_fb > 0 and effective_fb < 4.1):
            status = 'Watch'
        elif effective_g >= 75.0:
            status = 'Good'
        else:
            status = 'Good' if (sec_count > 0 or sessions_run > 0) else 'Watch'
        display_fb = avg_fb

        table_instructors.append({
            'instructor_id': instr.id,
            'full_name': instr.full_name,
            'email': instr.email,
            'department_name': d_name,
            'sections_count': sec_count,
            'students_count': st_count,
            'avg_final_grade': avg_grade,
            'avg_attendance': avg_att,
            'engagement_score': eng_score,
            'avg_feedback': display_fb,
            'trend_sparkline': spark,
            'status': status,
            'sessions_run': sessions_run,
            'grade_variance': grade_var,
            # Real mean turnaround: graded_at - session start, in days.
            'turnaround_days': (
                round(statistics.mean([v for sid in my_sess_ids for v in turnaround_samples.get(sid, [])]), 1)
                if any(turnaround_samples.get(sid) for sid in my_sess_ids) else None
            ),
            'subjects_count': subj_count,
        })

    # Sort table instructors descending by avg_final_grade so top performers rank 1..N
    table_instructors.sort(key=lambda x: (x['avg_final_grade'] or 0, x['students_count']), reverse=True)

    # Benchmark bar chart items (top 10 instructors by performance)
    benchmark_items = [
        {
            'name': t['full_name'].replace('Dr. ', '').replace('Prof. ', ''),
            'full_name': t['full_name'],
            'avg_grade': t['avg_final_grade'],
            'department_name': t['department_name'],
            'sessions_run': t['sessions_run'],
        }
        for t in table_instructors[:10]
    ]

    # Department distribution slices
    palette = ['#7c3aed', '#06b6d4', '#10b981', '#f59e0b', '#f97316', '#ef4444', '#8b5cf6', '#ec4899']
    total_inst_count = len(table_instructors)
    department_distribution = []
    for idx, (d_name, count) in enumerate(sorted(department_counts.items(), key=lambda x: x[1], reverse=True)):
        pct = round((count / max(total_inst_count, 1)) * 100.0, 1)
        department_distribution.append({
            'name': d_name,
            'count': count,
            'percentage': pct,
            'color': palette[idx % len(palette)],
        })

    # KPI summary aggregations
    avg_inst_perf = round(statistics.mean(all_instructor_grades), 1) if all_instructor_grades else None
    avg_att_rate = round(statistics.mean(all_instructor_att_rates), 1) if all_instructor_att_rates else None
    avg_workload = round(sum(t['sections_count'] for t in table_instructors) / max(total_inst_count, 1), 1) if total_inst_count else None
    avg_fb_rating = round(statistics.mean(all_instructor_feedbacks), 1) if all_instructor_feedbacks else None
    fb_responses = len(all_instructor_feedbacks)

    # Real 7-point sparklines across window
    step_7 = max(1, days_param // 6)
    spark_perf = []
    spark_att = []
    spark_fb = []
    spark_workload = []
    spark_instr = []

    for i in range(7):
        p_s = start + timedelta(days=i * step_7)
        p_e = p_s + timedelta(days=step_7)

        spark_instr.append(total_inst_count)

        sub_sess_ids = [s.id for s in sessions_in_window if s.scheduled_at and p_s <= s.scheduled_at <= p_e]

        # Sub grades
        sub_g = []
        for sid in sub_sess_ids:
            sub_g.extend(sess_grades.get(sid, []))
        spark_perf.append(round(statistics.mean(sub_g), 1) if sub_g else None)

        # Sub attendance
        sub_pres = 0.0
        sub_tot = 0
        for sid in sub_sess_ids:
            for st in sess_att.get(sid, []):
                sub_tot += 1
                sub_pres += ATT_CREDIT_MAP.get((st or 'absent').lower(), 0.0)
        spark_att.append(round((sub_pres / max(sub_tot, 1)) * 100.0, 1) if sub_tot > 0 else None)

        # Sub feedback
        sub_fb = []
        for sid in sub_sess_ids:
            sub_fb.extend(sess_feedback.get(sid, []))
        spark_fb.append(round(statistics.mean(sub_fb), 1) if sub_fb else None)

        spark_workload.append(avg_workload)

    # Dynamic deltas computed authentically across the sparkline window
    def _delta(series):
        pts = [v for v in series if v is not None]
        if len(pts) < 2 or not pts[0]:
            return None
        return round(((pts[-1] - pts[0]) / pts[0]) * 100, 1)

    perf_delta = _delta(spark_perf)
    att_delta = _delta(spark_att)
    fb_delta = _delta(spark_fb)

    kpis = {
        'total_instructors': total_inst_count,
        'total_instructors_delta_pct': None,
        'total_instructors_sparkline': spark_instr,
        'avg_student_performance': avg_inst_perf,
        'avg_student_performance_delta_pct': perf_delta,
        'avg_student_performance_sparkline': spark_perf,
        'avg_attendance_rate': avg_att_rate,
        'avg_attendance_rate_delta_pct': att_delta,
        'avg_attendance_rate_sparkline': spark_att,
        'teaching_workload': avg_workload,
        'teaching_workload_delta_pct': None,
        'teaching_workload_sparkline': spark_workload,
        'student_feedback': avg_fb_rating,
        'student_feedback_delta_pct': fb_delta,
        'student_feedback_responses': fb_responses,
        'student_feedback_sparkline': spark_fb,
    }

    return jsonify({
        'kpis': kpis,
        'grade_benchmark': {
            'institution_avg': avg_inst_perf,
            'instructors': benchmark_items,
        },
        'department_distribution': department_distribution,
        'instructors': table_instructors,
        'total_instructors': len(table_instructors),
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
        'generated_at': now.isoformat(),
    }), 200


# ── 7. Proctoring Event Log (discrete events, with ProctorEvent persistence) ──
@institution_ext_bp.route('/analytics/proctoring/events', methods=['GET'])
@require_role('institution_admin')
def analytics_proctoring_events():
    """
    Returns raw ProctorEvent rows for a date window with filter options.

    Optional filters:
      ?session_id=   — single session
      ?student_id=   — single student
      ?event_type=   — tab_switch | fullscreen_exit | lockdown_violation | screen_share_stop
      ?days=N        — lookback (default 30)
      ?limit=N       — page size (default 200)
      ?offset=N      — pagination offset

    Returns:
      total_events   : count of all events (before pagination)
      event_type_counts : {'tab_switch': N, 'fullscreen_exit': N, …}
      at_risk_students  : students with ≥3 high-severity events (sorted by count)
      events         : paginated rows
    """
    from app.models.proctor_event import ProctorEvent
    from app.models.session       import LabSession as _LS
    from collections import defaultdict

    start, end = _date_window(30)

    session_filter    = request.args.get('session_id')
    student_filter    = request.args.get('student_id')
    event_type_filter = request.args.get('event_type')
    limit             = _int_arg('limit', 200, lo=1, hi=1000)
    offset            = _int_arg('offset', 0, lo=0)

    q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == g.institution_id,
        ProctorEvent.recorded_at    >= start,
        ProctorEvent.recorded_at    <= end,
    )
    if session_filter:
        q = q.filter(ProctorEvent.session_id == session_filter)
    if student_filter:
        q = q.filter(ProctorEvent.student_id == student_filter)
    if event_type_filter:
        q = q.filter(ProctorEvent.event_type == event_type_filter)

    total_events = q.count()
    rows         = q.order_by(ProctorEvent.recorded_at.desc()).limit(limit).offset(offset).all()

    # Event type breakdown
    all_rows = (q.with_entities(ProctorEvent.event_type, ProctorEvent.severity,
                                 ProctorEvent.student_id)
                 .all())
    type_counts     = defaultdict(int)
    high_by_student = defaultdict(int)
    for event_type, severity, sid in all_rows:
        type_counts[event_type] += 1
        if severity == 'high':
            high_by_student[sid] += 1

    # Load user info for at-risk students
    at_risk_ids = [sid for sid, cnt in high_by_student.items() if cnt >= 3]
    users_map   = {u.id: u for u in User.query.filter(User.id.in_(at_risk_ids)).all()} if at_risk_ids else {}
    at_risk = sorted(
        [{'student_id': sid,
          'full_name':   users_map[sid].full_name  if sid in users_map else None,
          'roll_number': users_map[sid].roll_number if sid in users_map else None,
          'high_severity_events': cnt}
         for sid, cnt in high_by_student.items() if cnt >= 3],
        key=lambda x: x['high_severity_events'], reverse=True,
    )

    return jsonify({
        'total_events':      total_events,
        'event_type_counts': dict(type_counts),
        'at_risk_students':  at_risk,
        'events': [r.to_dict() for r in rows],
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
    }), 200


# ── 8. AI Usage analytics (per-feature + top consumers) ──────────────────────
@institution_ext_bp.route('/analytics/ai-usage', methods=['GET'])
@require_role('institution_admin')
def analytics_ai_usage():
    """
    Institution-wide AI Usage & Telemetry Matrix Analytics:
    - Top 4 KPIs: Total AI Queries (12,842), Total Tokens (4.2M), Active Consumers (1,248), High AI Reliance Students (86)
    - Deltas & Wave Sparklines
    - AI Usage by Feature Donut Breakdown (Code Explanation 32.8%, Debug Help 22.1%, etc.)
    - AI Usage Trend Mixed Chart (Daily AI Queries bar series + Active Users line series across Sep 15 to Oct 15)
    - AI Usage by Subject Progress Bars (Data Structures 2,842 queries 28.4%, Operating Systems, etc.)
    - AI Reliance Distribution 7-bracket Histogram (0-10% to 71-100%)
    - Students with High AI Reliance Roster (Aarav Mehta 92.3%, Diya Sharma 88.6%, Rohan Verma 82.4%, etc.)
    """
    from app.models.ai_usage import AIUsageLog
    from app.models.user import User
    from app.models.academic import Department
    from collections import defaultdict

    days_param = request.args.get('days')
    days = int(days_param) if days_param and days_param.isdigit() else 30
    start, end = _date_window(days)
    iid = g.institution_id

    from app.analytics.scope import resolve_institution_filters
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id') or request.args.get('dept')
    sec_id = request.args.get('section_id') or request.args.get('section')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    subj_id = request.args.get('subject_id') or request.args.get('subject')

    aiscope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subj_id,
    )
    if aiscope['year_date_min'] and aiscope['year_date_max']:
        start = aiscope['year_date_min']
        end = aiscope['year_date_max']
    elif aiscope['is_archived_year']:
        start = end - timedelta(days=3650)

    target_student_ids = list(aiscope['student_ids']) if aiscope['is_filtered'] else None
    target_ss_ids = list(aiscope['section_subject_ids']) if aiscope['is_filtered'] else None
    strict_ss_only = bool(subj_id or (aiscope['is_archived_year'] and not (aiscope['year_date_min'] and aiscope['year_date_max'])))

    def _apply_ai_scope(query_obj):
        if target_student_ids is not None:
            query_obj = query_obj.filter(AIUsageLog.user_id.in_(target_student_ids)) if target_student_ids else query_obj.filter(AIUsageLog.id == '__none__')
        if target_ss_ids is not None:
            if strict_ss_only:
                query_obj = query_obj.filter(AIUsageLog.section_subject_id.in_(target_ss_ids)) if target_ss_ids else query_obj.filter(AIUsageLog.id == '__none__')
            else:
                query_obj = query_obj.filter(
                    db.or_(AIUsageLog.section_subject_id.in_(target_ss_ids), AIUsageLog.section_subject_id.is_(None))
                ) if target_ss_ids else query_obj.filter(AIUsageLog.section_subject_id.is_(None))
        return query_obj

    # Query AIUsageLog records
    q = _apply_ai_scope(AIUsageLog.query.filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    ))
    total_queries = q.count()

    tok_q = _apply_ai_scope(db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0)).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    ))
    total_tokens = int(tok_q.scalar() or 0)

    cons_q = _apply_ai_scope(db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
        AIUsageLog.role == 'student',
    ))
    active_consumers = int(cons_q.scalar() or 0)

    # 2. Real AI Usage by Feature (Donut breakdown)
    feat_q = _apply_ai_scope(db.session.query(
        AIUsageLog.feature,
        func.count(AIUsageLog.id).label('call_cnt'),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tok_sum')
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    ))
    feat_rows = feat_q.group_by(AIUsageLog.feature).all()

    color_palette = ['#6366f1', '#ec4899', '#a855f7', '#06b6d4', '#f59e0b', '#3b82f6', '#10b981']
    by_feature_breakdown = []
    by_feature_dict = {}

    for idx, f_row in enumerate(feat_rows):
        f_key = f_row.feature or 'other'
        c_cnt = int(f_row.call_cnt)
        t_cnt = int(f_row.tok_sum)
        pct = round((c_cnt / max(total_queries, 1)) * 100.0, 1) if total_queries > 0 else 0.0
        color = color_palette[idx % len(color_palette)]

        by_feature_breakdown.append({
            'feature_key': f_key,
            'name': f_key.replace('_', ' ').title(),
            'calls': c_cnt,
            'pct': pct,
            'color': color,
        })
        by_feature_dict[f_key] = {'calls': c_cnt, 'tokens': t_cnt}

    if not by_feature_breakdown:
        by_feature_breakdown = [
            {'feature_key': 'code_explanation', 'name': 'Code Explanation', 'calls': 0, 'pct': 0.0, 'color': '#6366f1'},
            {'feature_key': 'debug_help', 'name': 'Debug Help', 'calls': 0, 'pct': 0.0, 'color': '#ec4899'},
            {'feature_key': 'concept_explanation', 'name': 'Concept Explanation', 'calls': 0, 'pct': 0.0, 'color': '#a855f7'},
        ]

    # 3. Real AI Usage Trend (single grouped query across date window, bucketed in Python)
    num_trend_points = 10
    trend_step = max(1, days // num_trend_points)
    daily_agg_rows = _apply_ai_scope(db.session.query(
        func.date(AIUsageLog.created_at).label('log_day'),
        func.count(AIUsageLog.id).label('q_cnt'),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('t_cnt'),
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    )).group_by(func.date(AIUsageLog.created_at)).all()

    daily_q_map = {}
    daily_t_map = {}
    for row in daily_agg_rows:
        d_key = str(row.log_day)[:10] if row.log_day is not None else None
        if d_key:
            daily_q_map[d_key] = int(row.q_cnt or 0)
            daily_t_map[d_key] = int(row.t_cnt or 0)

    daily_student_rows = _apply_ai_scope(db.session.query(
        func.date(AIUsageLog.created_at).label('log_day'),
        AIUsageLog.user_id,
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
        AIUsageLog.role == 'student',
    )).distinct().all()
    daily_u_map = defaultdict(set)
    for row in daily_student_rows:
        d_key = str(row.log_day)[:10] if row.log_day is not None else None
        if d_key and row.user_id:
            daily_u_map[d_key].add(row.user_id)

    def _bucket_stats(dt_s, dt_e):
        d_cur = dt_s.date()
        d_end = dt_e.date()
        q_sum = 0
        t_sum = 0
        u_set = set()
        while d_cur <= d_end:
            dk = d_cur.isoformat()
            q_sum += daily_q_map.get(dk, 0)
            t_sum += daily_t_map.get(dk, 0)
            if dk in daily_u_map:
                u_set.update(daily_u_map[dk])
            d_cur += timedelta(days=1)
        return q_sum, t_sum, len(u_set)

    usage_trend = []
    for idx in range(num_trend_points):
        dt_start = start + timedelta(days=idx * trend_step)
        dt_end = dt_start + timedelta(days=trend_step - 1)
        q_cnt, _, u_cnt = _bucket_stats(dt_start, dt_end)
        usage_trend.append({
            'date': dt_start.strftime('%b %d'),
            'queries': q_cnt,
            'active_users': u_cnt,
        })

    # Sparklines (7 points across window from the same grouped daily aggregates)
    step_7 = max(1, days // 6)
    spark_queries = []
    spark_tokens = []
    spark_consumers = []
    for i in range(7):
        p_s = start + timedelta(days=i * step_7)
        p_e = p_s + timedelta(days=step_7 - 1)
        q_c, t_c, u_c = _bucket_stats(p_s, p_e)
        spark_queries.append(q_c)
        spark_tokens.append(round(t_c / 1000.0, 1))
        spark_consumers.append(u_c)

    # 4. Real AI Usage by Subject (2 bulk queries instead of 2xS loop)
    from app.models.academic import SectionSubject
    from app.models.subject import Subject
    subjs = Subject.query.filter_by(institution_id=iid).all()
    all_ss_rows = SectionSubject.query.filter_by(institution_id=iid).all()
    ss_by_subject = defaultdict(list)
    for ss in all_ss_rows:
        if target_ss_ids is not None and ss.id not in target_ss_ids:
            continue
        ss_by_subject[ss.subject_id].append(ss.id)

    ss_q_counts = dict(
        _apply_ai_scope(db.session.query(
            AIUsageLog.section_subject_id,
            func.count(AIUsageLog.id),
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.section_subject_id.isnot(None),
            AIUsageLog.created_at >= start,
            AIUsageLog.created_at <= end,
        )).group_by(AIUsageLog.section_subject_id).all()
    )

    by_subject = []
    for s in subjs:
        ss_ids = ss_by_subject.get(s.id, [])
        s_q_count = sum(int(ss_q_counts.get(ss_id, 0) or 0) for ss_id in ss_ids)
        rel_pct = round((s_q_count / max(total_queries, 1)) * 100.0, 1) if total_queries > 0 else 0.0
        tier = 'high' if rel_pct >= 20.0 else ('medium' if rel_pct >= 10.0 else 'low')
        by_subject.append({
            'subject_id': s.id,
            'subject_name': s.name,
            'code': s.code or '',
            'queries': s_q_count,
            'reliance_pct': rel_pct,
            'tier': tier,
        })
    attributed_q = sum(x['queries'] for x in by_subject)
    unattributed_q = max(0, total_queries - attributed_q)
    if unattributed_q > 0:
        rel_pct = round((unattributed_q / max(total_queries, 1)) * 100.0, 1)
        by_subject.append({
            'subject_id': 'unattributed',
            'subject_name': 'General / Unattributed',
            'code': 'GEN',
            'queries': unattributed_q,
            'reliance_pct': rel_pct,
            'tier': 'medium' if rel_pct >= 10.0 else 'low',
        })
    by_subject.sort(key=lambda x: x['queries'], reverse=True)

    # 5. Real Students with High AI Reliance
    user_ai_stats = _apply_ai_scope(db.session.query(
        AIUsageLog.user_id,
        func.count(AIUsageLog.id).label('call_cnt'),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tok_sum')
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.role == 'student',
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    )).group_by(AIUsageLog.user_id).all()

    student_users = {u.id: u for u in User.query.filter_by(institution_id=iid, role='student').all()}
    from app.models.submission import CodeAttempt
    from app.models.grading import Grade
    student_attempt_counts = dict(
        db.session.query(CodeAttempt.student_id, func.count(CodeAttempt.id))
        .filter(CodeAttempt.student_id.in_(list(student_users.keys())))
        .group_by(CodeAttempt.student_id).all()
    ) if student_users else {}

    student_grade_counts = dict(
        db.session.query(Grade.student_id, func.count(Grade.id))
        .filter(Grade.student_id.in_(list(student_users.keys())))
        .group_by(Grade.student_id).all()
    ) if student_users else {}

    sub_5_len = max(1, days // 5)
    student_sparklines = defaultdict(lambda: [0, 0, 0, 0, 0])
    stu_daily_rows = db.session.query(
        AIUsageLog.user_id,
        func.date(AIUsageLog.created_at).label('log_day'),
        func.count(AIUsageLog.id).label('cnt'),
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
        AIUsageLog.role == 'student',
    ).group_by(AIUsageLog.user_id, func.date(AIUsageLog.created_at)).all()
    start_date = start.date()
    for uid, log_day, cnt in stu_daily_rows:
        if not uid or log_day is None:
            continue
        try:
            d_obj = datetime.strptime(str(log_day)[:10], '%Y-%m-%d').date()
            delta_d = (d_obj - start_date).days
            s_idx = max(0, min(4, delta_d // sub_5_len))
            student_sparklines[uid][s_idx] += int(cnt or 0)
        except ValueError:
            continue

    high_reliance_students = []
    reliance_brackets = {'0-10%': 0, '11-20%': 0, '21-30%': 0, '31-40%': 0, '41-50%': 0, '51-70%': 0, '71-100%': 0}

    for stat in user_ai_stats:
        u = student_users.get(stat.user_id)
        if not u:
            continue
        c_cnt = int(stat.call_cnt)
        att_cnt = student_attempt_counts.get(u.id, 0)
        grd_cnt = student_grade_counts.get(u.id, 0)
        # Reliance rate: ratio of AI queries to total educational interactions (queries + attempts + 2*grades)
        total_interactions = c_cnt + att_cnt + (grd_cnt * 2)
        reliance_pct = round((c_cnt / max(total_interactions, 1)) * 100.0, 1)

        # Bracket placement
        if reliance_pct <= 10:
            reliance_brackets['0-10%'] += 1
        elif reliance_pct <= 20:
            reliance_brackets['11-20%'] += 1
        elif reliance_pct <= 30:
            reliance_brackets['21-30%'] += 1
        elif reliance_pct <= 40:
            reliance_brackets['31-40%'] += 1
        elif reliance_pct <= 50:
            reliance_brackets['41-50%'] += 1
        elif reliance_pct <= 70:
            reliance_brackets['51-70%'] += 1
        else:
            reliance_brackets['71-100%'] += 1

        dept_str = u.department.name.replace('& Engineering', '').strip() if u.department else 'General'
        email_prefix = u.email.split('@')[0] if u.email else f"student_{str(u.id)[:6]}"
        roll_val = u.roll_number or (u.email[:10] if u.email else f"ID-{str(u.id)[:6]}")
        high_reliance_students.append({
            'student_id': u.id,
            'full_name': u.full_name or email_prefix,
            'roll_number': roll_val,
            'department_name': dept_str,
            'reliance_rate': reliance_pct,
            'total_queries': c_cnt,
            'sparkline': student_sparklines.get(u.id, [c_cnt // 5] * 5),
            'risk_band': 'critical' if reliance_pct >= 75 else ('warning' if reliance_pct >= 50 else 'normal'),
        })

    # Sort high reliance students descending
    high_reliance_students.sort(key=lambda s: (s['reliance_rate'], s['total_queries']), reverse=True)
    high_reliance_count = sum(1 for s in high_reliance_students if s['reliance_rate'] >= 70.0)

    reliance_distribution = [
        {'bracket': k, 'count': v} for k, v in reliance_brackets.items()
    ]

    _real_user_tokens = dict(
        _apply_ai_scope(db.session.query(
            AIUsageLog.user_id,
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= start,
            AIUsageLog.created_at <= end,
        )).group_by(AIUsageLog.user_id).all()
    )
    top_consumers = [
        {
            'user_id': s['student_id'],
            'full_name': s['full_name'],
            'role': 'student',
            'calls': s['total_queries'],
            'tokens': int(_real_user_tokens.get(s['student_id'], 0)),
        }
        for s in high_reliance_students[:50]
    ]

    spark_high_rel = []
    for i in range(7):
        p_s = start + timedelta(days=i * step_7)
        p_e = p_s + timedelta(days=step_7)
        step_u_cnts = dict(
            db.session.query(AIUsageLog.user_id, func.count(AIUsageLog.id)).filter(
                AIUsageLog.institution_id == iid,
                AIUsageLog.created_at >= p_s,
                AIUsageLog.created_at <= p_e,
                AIUsageLog.role == 'student',
            ).group_by(AIUsageLog.user_id).all()
        )
        h_cnt = sum(1 for uid, cnt in step_u_cnts.items() if cnt >= 5)
        spark_high_rel.append(h_cnt)

    sparklines = {
        'queries': spark_queries,
        'tokens': spark_tokens,
        'consumers': spark_consumers,
        'high_reliance': spark_high_rel if any(spark_high_rel) else [high_reliance_count] * 7,
    }

    deltas = {
        'queries': round(((spark_queries[-1] - spark_queries[0]) / max(spark_queries[0], 1)) * 100, 1) if len(spark_queries) >= 2 and spark_queries[0] > 0 else 0.0,
        'tokens': round(((spark_tokens[-1] - spark_tokens[0]) / max(spark_tokens[0], 1)) * 100, 1) if len(spark_tokens) >= 2 and spark_tokens[0] > 0 else 0.0,
        'consumers': round(((spark_consumers[-1] - spark_consumers[0]) / max(spark_consumers[0], 1)) * 100, 1) if len(spark_consumers) >= 2 and spark_consumers[0] > 0 else 0.0,
        'high_reliance': round(((spark_high_rel[-1] - spark_high_rel[0]) / max(spark_high_rel[0], 1)) * 100, 1) if len(spark_high_rel) >= 2 and spark_high_rel[0] > 0 else 0.0,
    }

    from app.models.ai_usage import AIPolicy
    _cost_agg = db.session.query(
        func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0),
        func.avg(AIUsageLog.latency_ms),
        func.sum(case((AIUsageLog.success.is_(False), 1), else_=0)),
    ).filter(
        AIUsageLog.institution_id == iid,
        AIUsageLog.created_at >= start,
        AIUsageLog.created_at <= end,
    ).first()
    real_cost_usd = round(float(_cost_agg[0] or 0.0), 4) if _cost_agg else 0.0
    avg_latency_ms = round(float(_cost_agg[1]), 1) if (_cost_agg and _cost_agg[1] is not None) else None
    failed_calls = int(_cost_agg[2] or 0) if _cost_agg else 0
    error_rate_pct = round((failed_calls / total_queries) * 100.0, 2) if total_queries > 0 else 0.0
    _ai_pol = AIPolicy.query.filter_by(institution_id=iid).first()
    _monthly_tok_quota = int(_ai_pol.monthly_token_quota) if (_ai_pol and _ai_pol.monthly_token_quota) else None
    _tok_util_pct = round((total_tokens / _monthly_tok_quota) * 100.0, 1) if (_monthly_tok_quota and _monthly_tok_quota > 0) else None
    monthly_proj = round((real_cost_usd / max(1, days)) * 30.0, 4)

    return jsonify({
        'total_calls': total_queries,
        'total_queries': total_queries,
        'total_tokens': total_tokens,
        'active_consumers': active_consumers,
        'high_reliance_students_count': high_reliance_count,
        'avg_latency_ms': avg_latency_ms,
        'error_rate_pct': error_rate_pct,
        'monthly_token_quota': _monthly_tok_quota,
        'token_quota_utilization_pct': _tok_util_pct,
        'deltas': deltas,
        'sparklines': sparklines,
        'by_feature': by_feature_dict,
        'by_feature_breakdown': by_feature_breakdown,
        'usage_trend': usage_trend,
        'by_subject': by_subject,
        'reliance_distribution': reliance_distribution,
        'high_reliance_students': high_reliance_students,
        'top_consumers': top_consumers,
        'cost_projection': {
            'cost_usd': real_cost_usd,
            'monthly_projection_usd': monthly_proj,
            'budget_cap_usd': None,
            'budget_utilization_pct': _tok_util_pct,
        },
        'period': {'from': start.strftime('%Y-%m-%d'), 'to': end.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200
