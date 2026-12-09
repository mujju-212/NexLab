"""
Institution Blueprint — Institution Admin routes
Manages: users, academic structure, sections, subjects, environment profiles,
         announcements, analytics, audit log, force logout
"""
# pyrefly: ignore [missing-import]
from collections import defaultdict
from flask import Blueprint, request, jsonify, g, make_response
from app.auth.utils import require_role, require_institution
from app.extensions import db, socketio
from app.models.user import User
from app.models.academic import (
    AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject,
    AuditLog,
)
from app.models.subject import Subject, EnvironmentProfile
from app.models.institution import Institution
from app.models.experiment import Experiment
from app.models.feedback import Notification
from app.models.session import LabSession, SessionAttendance
from app.models.submission import CodeAttempt, CodeVersion
from app.models.grading import Grade
from app.models.knowledge import ConceptMastery
from app.models.scheduled_announcement import ScheduledAnnouncement
from app.institution.audit import write_audit
_write_audit = write_audit
from app.institution.quota import (
    student_quota, student_headroom, instructor_quota, instructor_headroom,
    subject_headroom, enroll_students_in_section,
)
from datetime import datetime, timedelta
# pyrefly: ignore [missing-import]
from sqlalchemy import func, or_, case, text as sa_text
# pyrefly: ignore [missing-import]
import bcrypt, uuid, csv, io, json, re

institution_bp = Blueprint('institution', __name__)

# Per-institution TTL cache for the audit-log filter dropdown choices:
# {institution_id: (expires_at_monotonic, (users, modules, actions))}
# Single-process only (dev/waitress/gunicorn-1-worker); stale worst case 60s.
_AUDIT_FILTERS_CACHE: dict = {}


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


# ── User Management ────────────────────────────────────────────────────────────

@institution_bp.route('/users', methods=['GET'])
@require_role('institution_admin')
def list_users():
    """
    List/search users within this institution with enriched department, batch/section, and metrics.
    Params: ?role=student&department_id=...&status=active&q=jane (matches name, email, roll_number, staff_id)
            &page=1&per_page=50  — omit page to get every match (legacy shape)
    """
    role          = request.args.get('role')
    department_id = request.args.get('department_id')
    status_filter = request.args.get('status')
    q             = (request.args.get('q', '') or '').strip()

    query = User.query.filter_by(institution_id=g.institution_id)
    if role and role != 'all':
        query = query.filter_by(role=role)
    if department_id and department_id != 'all':
        query = query.filter_by(department_id=department_id)
    if status_filter and status_filter != 'all':
        if status_filter == 'active':
            query = query.filter_by(is_active=True)
        elif status_filter == 'inactive':
            query = query.filter_by(is_active=False)
    if q:
        like = f'%{q}%'
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like),
                                     User.roll_number.ilike(like), User.staff_id.ilike(like)))

    query = query.order_by(User.full_name)
    total = query.count()

    # Pre-fetch department lookup map for this institution
    depts = {d.id: d.name for d in Department.query.filter_by(institution_id=g.institution_id).all()}

    now_utc = datetime.utcnow()
    start_of_month = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Consolidated aggregate KPI stats query (1 query instead of 4 count queries)
    counts_row = db.session.query(
        func.count(User.id),
        func.sum(case((User.role == 'student', 1), else_=0)),
        func.sum(case((User.role == 'instructor', 1), else_=0)),
        func.sum(case((User.is_active == True, 1), else_=0)),
        func.sum(case((User.created_at >= start_of_month, 1), else_=0)),
        func.sum(case(((User.role == 'student') & (User.created_at >= start_of_month), 1), else_=0)),
        func.sum(case(((User.role == 'instructor') & (User.created_at >= start_of_month), 1), else_=0)),
    ).filter(User.institution_id == g.institution_id).first()

    total_users_count = counts_row[0] or 0
    students_count = int(counts_row[1] or 0)
    instructors_count = int(counts_row[2] or 0)
    active_count = int(counts_row[3] or 0)
    users_new_month = int(counts_row[4] or 0)
    students_new_month = int(counts_row[5] or 0)
    instructors_new_month = int(counts_row[6] or 0)
    active_pct = f"{int((active_count / total_users_count * 100)) if total_users_count else 100}%"

    def _calc_growth(new_count, total):
        prev = total - new_count
        if prev > 0:
            pct = round((new_count / prev) * 100)
            return f"+{pct}%" if pct > 0 else "0%"
        elif new_count > 0:
            return "+100%"
        return "0%"

    def _calc_delta(new_count, total, singular_entity="user"):
        if total == 0:
            return f"No {singular_entity}s yet"
        if new_count > 0:
            return f"+{new_count} this month"
        return "0 this month"

    stats = {
        'total_users': total_users_count,
        'total_users_growth': _calc_growth(users_new_month, total_users_count),
        'total_users_delta': _calc_delta(users_new_month, total_users_count, "user"),
        'students': students_count,
        'students_growth': _calc_growth(students_new_month, students_count),
        'students_delta': _calc_delta(students_new_month, students_count, "student"),
        'instructors': instructors_count,
        'instructors_growth': _calc_growth(instructors_new_month, instructors_count),
        'instructors_delta': _calc_delta(instructors_new_month, instructors_count, "instructor"),
        'active_accounts': active_count,
        'active_rate': f"{active_pct} active rate",
        'inactive_delta': f"{total_users_count - active_count} inactive" if total_users_count > active_count else "All verified",
    }

    # Resolve items first to only fetch SectionStudent mappings for active page
    is_paged = bool(request.args.get('page'))
    if is_paged:
        page     = _int_arg('page', 1, lo=1)
        per_page = _int_arg('per_page', 50, lo=1, hi=200)
        paged    = query.paginate(page=page, per_page=per_page, error_out=False)
        items    = paged.items
    else:
        # Legacy un-paged shape — kept for the academic enrollment picker,
        # which genuinely needs every match. Hard-capped so a large
        # institution can't turn this into a multi-MB response; callers who
        # page the table (users page) pass ?page= and hit the branch above.
        page, per_page, paged = 1, min(total, 2000), None
        items = query.limit(2000).all()

    # Pre-fetch student section + batch mapping only for students on this page
    target_student_ids = [u.id for u in items if u.role == 'student']
    sec_map, sec_id_map = {}, {}
    if target_student_ids:
        sec_rows = db.session.query(
            SectionStudent.student_id,
            Section.name,
            Batch.name,
            Section.id
        ).join(Section, Section.id == SectionStudent.section_id
        ).outerjoin(Batch, Batch.id == Section.batch_id).filter(
            SectionStudent.student_id.in_(target_student_ids)
        ).all()
        sec_map = {row[0]: f"{row[2]} · {row[1]}" if row[2] else row[1] for row in sec_rows}
        sec_id_map = {row[0]: row[3] for row in sec_rows}

    def _enrich_user(u):
        d = u.to_dict()
        d['department_name'] = depts.get(u.department_id) or '—'
        d['batch_section_name'] = sec_map.get(u.id) or '—'
        d['section_id'] = sec_id_map.get(u.id)
        d['location'] = getattr(u, 'location', None) or ''
        d['status'] = 'active' if u.is_active else 'inactive'
        return d

    enriched = [_enrich_user(u) for u in items]

    if is_paged and paged:
        return jsonify({
            'users': enriched,
            'total': total, 'page': page, 'pages': paged.pages, 'per_page': per_page,
            'stats': stats,
        }), 200

    return jsonify({
        'users': enriched,
        'total': total,
        'stats': stats,
    }), 200


@institution_bp.route('/users/<user_id>', methods=['GET'])
@require_role('institution_admin')
def get_user(user_id):
    """
    One user's full record: profile, section enrolments, teaching assignments,
    and performance summary metrics for the right-side inspection sheet.
    """
    user = User.query.filter_by(
        id=user_id, institution_id=g.institution_id
    ).first_or_404()
    data = user.to_dict()

    dept = Department.query.get(user.department_id) if user.department_id else None
    data['department_name'] = dept.name if dept else None

    # Compute status string
    data['status'] = 'active' if user.is_active else 'inactive'

    enrolments = []
    if user.role == 'student':
        rows = db.session.query(SectionStudent, Section, Batch).join(
            Section, Section.id == SectionStudent.section_id
        ).outerjoin(Batch, Batch.id == Section.batch_id).filter(
            SectionStudent.student_id == user_id,
            Section.institution_id == g.institution_id,
        ).all()
        enrolments = [{
            'section_id':   sec.id,
            'section_name': sec.name,
            'batch_id':     sec.batch_id,
            'batch_name':   batch.name if batch else None,
            'program':      batch.program if batch else None,
            'enrolled_at':  link.enrolled_at.isoformat() if link.enrolled_at else None,
        } for link, sec, batch in rows]

    data['location'] = getattr(user, 'location', None) or ''
    if enrolments:
        data['section_id'] = enrolments[0]['section_id']
        data['batch_section_name'] = f"{enrolments[0]['batch_name']} · {enrolments[0]['section_name']}" if enrolments[0]['batch_name'] else enrolments[0]['section_name']
    else:
        data['section_id'] = None
        data['batch_section_name'] = '—'

    teaching = []
    if user.role in ('instructor', 'institution_admin'):
        rows = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            db.or_(SectionSubject.instructor_id == user_id,
                   SectionSubject.co_instructor_id == user_id),
        ).all()
        teaching = [_ss_dict(ss) for ss in rows]

    # Performance metrics for inspection drawer
    metrics = {
        'sessions_attended': 0,
        'experiments_count': 0,
        'current_grade': '—',
        'attendance_rate': 0,
    }
    if user.role == 'student':
        try:
            from app.models.session import SessionAttendance
            att_cnt = SessionAttendance.query.filter(
                SessionAttendance.student_id == user_id,
                SessionAttendance.status.in_(('present', 'late')),
            ).count()
            total_att = SessionAttendance.query.filter_by(student_id=user_id).count()
            metrics['sessions_attended'] = att_cnt
            metrics['attendance_rate'] = min(100, int((att_cnt / total_att) * 100)) if total_att > 0 else 0
        except Exception:
            pass
        try:
            from app.models.submission import CodeAttempt
            exp_cnt = db.session.query(func.count(func.distinct(CodeAttempt.experiment_id))).filter_by(
                student_id=user_id
            ).scalar() or 0
            metrics['experiments_count'] = int(exp_cnt)
        except Exception:
            pass
        try:
            from app.models.grading import Grade
            avg_g = db.session.query(func.avg(Grade.final_grade)).filter(
                Grade.student_id == user_id,
                Grade.final_grade.isnot(None),
            ).scalar()
            if avg_g is not None:
                g_val = float(avg_g)
                metrics['current_grade'] = (
                    'A+' if g_val >= 90 else
                    'A' if g_val >= 80 else
                    'B' if g_val >= 70 else
                    'C' if g_val >= 60 else
                    'D' if g_val >= 50 else 'F'
                )
        except Exception:
            pass

    return jsonify({
        'user': data,
        'enrolments': enrolments,
        'teaching': teaching,
        'metrics': metrics,
    }), 200


@institution_bp.route('/users', methods=['POST'])
@require_role('institution_admin')
def create_user():
    """
    Direct user onboarding (student, instructor, or another institution_admin).
    Body: {
      full_name, email, role, password?,
      roll_number?, staff_id?, department_id?, year_of_study?, semester?, phone?
    }
    Never requires OTP — this is a trusted, admin-initiated creation.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    for _sf in ('email', 'full_name', 'role', 'department_id', 'location'):
        _sv = data.get(_sf)
        if _sv is not None and not isinstance(_sv, str):
            return jsonify({'error': f'{_sf} must be a string'}), 400
    email      = (data.get('email') or '').lower().strip()
    full_name  = (data.get('full_name') or '').strip()
    role       = (data.get('role') or '').strip()

    if not email or not full_name or not role:
        return jsonify({'error': 'email, full_name and role are required'}), 400
    if role not in ('student', 'instructor', 'institution_admin'):
        return jsonify({'error': "role must be 'student', 'instructor' or 'institution_admin'"}), 400

    # department_id must belong to this institution when supplied.
    # Frontend sends '' when the admin leaves the department blank — treat any
    # empty/whitespace value as NULL, otherwise the INSERT violates the FK.
    department_id = (data.get('department_id') or '').strip() or None
    if department_id:
        if not Department.query.filter_by(
                id=department_id, institution_id=g.institution_id).first():
            return jsonify({'error': 'department_id not found in your institution'}), 404

    inst_obj = db.session.get(Institution, g.institution_id)
    op_cfg = inst_obj.get_operational_settings() if inst_obj else Institution.OPERATIONAL_DEFAULTS
    if op_cfg.get('enforce_email_domain') and inst_obj and inst_obj.email_domain:
        allowed_domain = inst_obj.email_domain.strip().lstrip('@').lower()
        if allowed_domain and not email.endswith(f'@{allowed_domain}'):
            return jsonify({'error': f'Email must belong to the institution verified domain (@{allowed_domain})'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Email already exists'}), 409

    if role == 'student':
        blocked = student_headroom(g.institution_id, adding=1)
        if blocked:
            return jsonify(blocked), 409
    elif role == 'instructor':
        blocked = instructor_headroom(g.institution_id, adding=1)
        if blocked:
            return jsonify(blocked), 403

    # Never fall back to a shared, hardcoded password — generate a strong CSPRNG
    # one-time credential or enforce complexity on an admin-supplied password.
    import re as _re, secrets as _secrets, string as _string
    raw_password = data.get('password')
    if raw_password is not None and not isinstance(raw_password, str):
        return jsonify({'error': 'password must be a string'}), 400
    admin_password = (raw_password or '').strip()
    if admin_password:
        if len(admin_password) < 8 or not (
            _re.search(r'[A-Z]', admin_password)
            and _re.search(r'[a-z]', admin_password)
            and _re.search(r'\d', admin_password)
        ):
            return jsonify({'error': 'Password must be at least 8 characters and contain an uppercase letter, a lowercase letter, and a number'}), 400
        temp_password_generated = False
        temp_password = admin_password
    else:
        temp_password_generated = True
        _alphabet = _string.ascii_letters + _string.digits + '!@#$%'
        while True:
            _cand = ''.join(_secrets.choice(_alphabet) for _ in range(16))
            if any(c.isupper() for c in _cand) and any(c.islower() for c in _cand) and any(c.isdigit() for c in _cand):
                temp_password = _cand
                break

    raw_section_id = data.get('section_id')
    if raw_section_id is not None and not isinstance(raw_section_id, str):
        return jsonify({'error': 'section_id must be a string'}), 400
    section_id = (raw_section_id or '').strip() or None
    sec = None
    if section_id and role == 'student':
        sec = Section.query.filter_by(id=section_id, institution_id=g.institution_id).with_for_update().first()
        if not sec:
            return jsonify({'error': 'Section not found in this institution'}), 404
        if not sec.is_active:
            return jsonify({'error': 'Cannot enroll students into an inactive section.'}), 400
        _cur_cnt = SectionStudent.query.filter_by(section_id=sec.id).count()
        _cap = sec.max_students if sec.max_students is not None else 60
        if _cur_cnt >= _cap:
            return jsonify({'error': f'Section "{sec.name}" is at full capacity ({_cap}).', 'code': 'section_capacity_exceeded'}), 409

    user = User(
        institution_id=g.institution_id,
        email=email,
        # Admin-issued credential — honor institution first-login password reset policy.
        password_hash=bcrypt.hashpw(temp_password.encode(), bcrypt.gensalt()).decode(),
        must_change_password=bool(op_cfg.get('require_password_reset_first_login', True)),
        timezone=op_cfg.get('default_timezone', '(GMT+05:30) Asia/Kolkata'),
        language=op_cfg.get('default_language', 'English (India)'),
        full_name=full_name,
        first_name=data.get('first_name'),
        last_name=data.get('last_name'),
        role=role,
        roll_number=data.get('roll_number'),
        staff_id=data.get('staff_id'),
        department_id=department_id,
        year_of_study=data.get('year_of_study'),
        semester=data.get('semester'),
        phone=data.get('phone'),
        location=(data.get('location') or '').strip() or None,
    )
    db.session.add(user)
    db.session.flush()

    # Assign section if provided for student (already tenant-validated above)
    if sec:
        db.session.add(SectionStudent(student_id=user.id, section_id=sec.id))

    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'create_user', 'user', user.id,
                 f"Created {user.role} {user.full_name} ({user.email})"
                 + (" (temp password generated)" if temp_password_generated else ""))
    resp = {'user': user.to_dict(), 'temp_password': temp_password}
    return jsonify(resp), 201


@institution_bp.route('/users/<user_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_user(user_id):
    """
    Edit an existing user's profile fields.
    Editable: full_name, first_name, last_name, email, phone, location, roll_number,
              staff_id, department_id, year_of_study, semester, section_id.
    """
    user = User.query.filter_by(id=user_id, institution_id=g.institution_id).first_or_404()
    if user.role == 'platform_admin':
        return jsonify({'error': 'Forbidden: cannot modify a platform administrator account.'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    editable = ['full_name', 'first_name', 'last_name', 'phone', 'location', 'roll_number',
                'staff_id', 'year_of_study', 'semester']
    changed = []
    for field in editable:
        if field in data:
            val = data[field]
            if val == '' and field in ('year_of_study', 'semester'):
                val = None
            setattr(user, field, val)
            changed.append(field)

    if 'department_id' in data:
        raw_dept = data['department_id']
        if raw_dept is None or (isinstance(raw_dept, str) and not raw_dept.strip()):
            user.department_id = None
        elif not isinstance(raw_dept, str):
            return jsonify({'error': 'department_id must be a string'}), 400
        else:
            dept_obj = Department.query.filter_by(
                id=raw_dept, institution_id=g.institution_id
            ).first()
            if not dept_obj:
                return jsonify({'error': 'Selected department was not found.'}), 404
            user.department_id = dept_obj.id
        changed.append('department_id')

    # Email update with uniqueness validation
    if 'email' in data and data['email']:
        if not isinstance(data['email'], str):
            return jsonify({'error': 'email must be a string'}), 400
        import re as _re_email
        new_email = data['email'].strip().lower()
        if not _re_email.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', new_email):
            return jsonify({'error': 'Invalid email address format.'}), 400
        if new_email != user.email.lower():
            inst_for_dom = Institution.query.get(g.institution_id) if g.institution_id else None
            if inst_for_dom and getattr(inst_for_dom, 'enforce_email_domain', False):
                allowed_dom = (getattr(inst_for_dom, 'domain', None) or '').strip().lower().lstrip('@')
                if allowed_dom and not new_email.endswith(f'@{allowed_dom}'):
                    return jsonify({'error': f'Email must belong to the @{allowed_dom} domain.'}), 400
            existing = User.query.filter(User.email.ilike(new_email), User.id != user_id).first()
            if existing:
                return jsonify({'error': f'Email {new_email} is already in use by another user.'}), 409
            user.email = new_email
            changed.append('email')

    # Student section assignment update — enforces capacity and preserves secondary memberships
    # unless replace_sections=True is explicitly requested.
    if 'section_id' in data and user.role == 'student':
        new_sec_id = data['section_id']
        replace_all = bool(data.get('replace_sections', False))
        if new_sec_id:
            if not isinstance(new_sec_id, str):
                return jsonify({'error': 'section_id must be a string'}), 400
            _, _, cap_err = enroll_students_in_section(new_sec_id, [user.id], g.institution_id)
            if cap_err:
                status_code = cap_err.pop('status', 409)
                return jsonify(cap_err), status_code
            if replace_all:
                for link in SectionStudent.query.filter(
                    SectionStudent.student_id == user.id,
                    SectionStudent.section_id != new_sec_id,
                ).all():
                    db.session.delete(link)
            changed.append('section_id')
        elif replace_all:
            for link in SectionStudent.query.filter_by(student_id=user.id).all():
                db.session.delete(link)
            changed.append('section_id')

    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'edit_user_profile', 'user', user_id,
                 detail=f"Updated fields: {', '.join(changed)}")

    # Build enriched user representation for frontend instant state sync
    dept = Department.query.filter_by(id=user.department_id, institution_id=g.institution_id).first() if user.department_id else None
    resp_user = user.to_dict()
    resp_user['department_name'] = dept.name if dept else '—'

    sec_row = db.session.query(Section.name, Batch.name, Section.id).select_from(SectionStudent
    ).join(Section, Section.id == SectionStudent.section_id
    ).outerjoin(Batch, Batch.id == Section.batch_id
    ).filter(SectionStudent.student_id == user.id).first()
    if sec_row:
        resp_user['batch_section_name'] = f"{sec_row[1]} · {sec_row[0]}" if sec_row[1] else sec_row[0]
        resp_user['section_id'] = sec_row[2]
    else:
        resp_user['batch_section_name'] = '—'
        resp_user['section_id'] = None

    resp_user['status'] = 'active' if user.is_active else 'inactive'

    return jsonify({'user': resp_user}), 200


@institution_bp.route('/users/<user_id>/role', methods=['PATCH'])
@require_role('institution_admin')
def change_user_role(user_id):
    """
    Change a user's role. Body: {"role": "instructor"}
    Cannot be used to create/demote platform_admin accounts.
    """
    ALLOWED_ROLES = ('student', 'instructor', 'institution_admin')
    user = User.query.filter_by(id=user_id, institution_id=g.institution_id).first_or_404()
    if user.role == 'platform_admin':
        return jsonify({'error': 'Cannot modify role of a platform_admin account'}), 403
    _role_data = request.get_json(silent=True)
    if not isinstance(_role_data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    new_role = _role_data.get('role')

    if new_role not in ALLOWED_ROLES:
        return jsonify({'error': f'role must be one of {ALLOWED_ROLES}'}), 400

    if user.id == g.user_id and new_role != 'institution_admin':
        return jsonify({'error': 'You cannot demote your own administrator account'}), 400

    if new_role == 'student' and user.role != 'student':
        quota_err = student_headroom(g.institution_id, adding=1)
        if quota_err:
            return jsonify(quota_err), 403
    elif new_role == 'instructor' and user.role != 'instructor':
        quota_err = instructor_headroom(g.institution_id, adding=1)
        if quota_err:
            return jsonify(quota_err), 403

    old_role = user.role
    user.role = new_role
    if old_role == 'student' and new_role != 'student':
        SectionStudent.query.filter_by(student_id=user.id).delete(synchronize_session=False)
    if old_role != new_role:
        _apply_force_logout(user)
    db.session.commit()
    if old_role != new_role:
        from app.auth.utils import invalidate_force_logout_cache
        invalidate_force_logout_cache(user.id)
        socketio.emit('force_logout', {'reason': 'Your account role was updated. Please sign in again.'}, room=f"user_{user.id}")
    _write_audit(g.user_id, g.institution_id, 'change_user_role', 'user', user_id,
                 detail=f'{old_role} -> {new_role}')
    return jsonify({'user': user.to_dict()}), 200


def _user_delete_blockers(user_id):
    """Return a short reason string if deleting this user would orphan records, else None."""
    from app.models.submission import CodeAttempt, CodeVersion
    from app.models.grading import Grade
    from app.models.session import LabSession, SessionAttendance
    from app.models.experiment import Experiment
    if (
        CodeAttempt.query.filter_by(student_id=user_id).first()
        or CodeVersion.query.filter_by(student_id=user_id).first()
        or Grade.query.filter_by(student_id=user_id).first()
        or SessionAttendance.query.filter_by(student_id=user_id).first()
    ):
        return 'submission, grade, or attendance history'
    if (
        SectionSubject.query.filter(
            or_(SectionSubject.instructor_id == user_id, SectionSubject.co_instructor_id == user_id)
        ).first()
        or LabSession.query.join(
            SectionSubject, LabSession.section_subject_id == SectionSubject.id
        ).filter(
            or_(SectionSubject.instructor_id == user_id, SectionSubject.co_instructor_id == user_id)
        ).first()
        or Experiment.query.filter_by(instructor_id=user_id).first()
    ):
        return 'assigned courses, lab sessions, or authored experiments'
    return None


@institution_bp.route('/users/<user_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_user(user_id):
    """
    Permanently remove a user from the institution.
    Prefer deactivation (toggle-active) for users with any activity history —
    this is only safe for users with no submissions/grades/sessions on record,
    to avoid orphaning foreign-key-referenced data.
    """
    from sqlalchemy.exc import IntegrityError
    user = User.query.filter_by(id=user_id, institution_id=g.institution_id).first_or_404()
    if user.role == 'platform_admin':
        return jsonify({'error': 'Forbidden: cannot modify a platform administrator account.'}), 403

    if user.id == g.user_id:
        return jsonify({'error': 'You cannot delete your own account'}), 400

    blocker = _user_delete_blockers(user_id)
    if blocker:
        return jsonify({
            'error': f'This user has {blocker} and cannot be deleted. '
                     'Deactivate the account instead to preserve records.'
        }), 409

    name, email = user.full_name, user.email
    try:
        SectionStudent.query.filter_by(student_id=user_id).delete()
        db.session.delete(user)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            'error': 'This user is still referenced by existing records and cannot be deleted. Deactivate the account instead.'
        }), 409
    _write_audit(g.user_id, g.institution_id, 'delete_user', 'user', user_id,
                 detail=f'Deleted {name} ({email})')
    return jsonify({'message': f'{name} has been removed'}), 200


@institution_bp.route('/users/bulk-upload', methods=['POST'])
@require_role('institution_admin')
def bulk_upload_users():
    """
    CSV bulk upload for students AND/OR faculty in one file.
    Columns: email, full_name, role, roll_number, staff_id, department_code,
             year_of_study, semester, phone

    - role: 'student' or 'instructor'. Defaults to 'student' if the column is
      missing/blank, so existing student-only CSVs keep working unchanged.
    - department_code: looked up against this institution's departments (by
      `code`); rows with an unrecognised code are still created, just without
      a department assigned.
    """
    file = request.files.get('file')
    if not file:
        return jsonify({'error': 'CSV file required'}), 400

    from app.models.academic import Department
    dept_by_code = {
        d.code.strip().upper(): d.id for d in Department.query.filter_by(institution_id=g.institution_id).all() if d.code
    }

    raw_bytes = file.read(2 * 1024 * 1024 + 1)
    if len(raw_bytes) > 2 * 1024 * 1024:
        return jsonify({'error': 'CSV file exceeds 2 MB maximum size'}), 413
    content = raw_bytes.decode('utf-8', errors='replace')
    rows_all = list(csv.DictReader(io.StringIO(content)))
    want_async = (request.args.get('async', '').lower() in ('1', 'true', 'yes')) or (
        (request.form.get('async', '') or '').lower() in ('1', 'true', 'yes')
    )
    if want_async or len(rows_all) > 100:
        if len(rows_all) > 5000:
            return jsonify({'error': 'CSV file exceeds maximum of 5000 rows per async upload'}), 400
        from app.services.background_jobs import enqueue_background_job
        job = enqueue_background_job(
            user_id=g.user_id,
            institution_id=g.institution_id,
            role=g.role,
            job_type='bulk_user_upload',
            title=f'Bulk User CSV Import ({len(rows_all)} rows)',
            input_payload={'csv_text': content, 'row_count': len(rows_all)},
        )
        return jsonify({
            'async': True,
            'job_id': job.id,
            'status': job.status,
            'row_count': len(rows_all),
            'poll_url': f'/api/institution/jobs/{job.id}',
            'message': f'Queued {len(rows_all)} rows for background import.',
        }), 202
    reader = rows_all
    import re as _re_bulk
    _email_re = _re_bulk.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    created, skipped, failed, created_creds = [], [], [], []
    rejected_students, rejected_instructors = [], []

    inst_obj = db.session.get(Institution, g.institution_id)
    op_cfg = inst_obj.get_operational_settings() if inst_obj else Institution.OPERATIONAL_DEFAULTS
    allowed_domain = (
        inst_obj.email_domain.strip().lstrip('@').lower()
        if (op_cfg.get('enforce_email_domain') and inst_obj and inst_obj.email_domain)
        else None
    )

    # Plan cap is checked per row so a 500-row CSV fills the remaining seats
    # instead of being rejected wholesale.
    quota       = student_quota(g.institution_id)
    seats       = quota['remaining']          # None => uncapped
    instr_quota = instructor_quota(g.institution_id)
    instr_seats = instr_quota['remaining']    # None => uncapped
    new_students = 0
    new_instructors = 0

    for idx, row in enumerate(reader, start=2):   # start=2 → row 1 is the header
        email = (row.get('email') or '').lower().strip()
        if not email:
            continue
        if not _email_re.match(email):
            failed.append({'row': idx, 'email': email, 'reason': 'Invalid email format'})
            continue
        if allowed_domain and not email.endswith(f'@{allowed_domain}'):
            failed.append({
                'row': idx,
                'email': email,
                'reason': f'Email must belong to the institution verified domain (@{allowed_domain})',
            })
            continue
        full_name = (row.get('full_name') or '').strip()
        if not full_name:
            failed.append({'row': idx, 'email': email, 'reason': 'Full name is required'})
            continue
        if User.query.filter_by(email=email).first():
            skipped.append(email)
            continue

        raw_role = (row.get('role', '') or '').strip().lower()
        role = raw_role or 'student'
        if role not in ('student', 'instructor'):
            failed.append({'row': idx, 'email': email, 'reason': f'Invalid role "{raw_role}" (must be student or instructor)'})
            continue

        if role == 'student' and seats is not None and new_students >= seats:
            rejected_students.append(email)
            continue
        if role == 'instructor' and instr_seats is not None and new_instructors >= instr_seats:
            rejected_instructors.append(email)
            continue

        dept_code = (row.get('department_code') or row.get('department') or '').strip().upper()
        year_raw  = (row.get('year_of_study', '') or '').strip()
        sem_raw   = (row.get('semester', '') or '').strip()

        try:
            # Random per-user temp credential, not a shared default. Returned
            # once in the response so the admin can distribute it (and reset
            # any that leak via the per-user reset-password endpoint).
            import secrets as _secrets, string as _string
            _alpha = _string.ascii_letters + _string.digits + '!@#$%'
            while True:
                _cand = ''.join(_secrets.choice(_alpha) for _ in range(16))
                if any(c.isupper() for c in _cand) and any(c.islower() for c in _cand) and any(c.isdigit() for c in _cand):
                    temp_password = _cand
                    break
            user = User(
                institution_id=g.institution_id,
                email=email,
                password_hash=bcrypt.hashpw(temp_password.encode(),
                                            bcrypt.gensalt()).decode(),
                must_change_password=True,
                full_name=full_name,
                role=role,
                roll_number=(row.get('roll_number') or '').strip() or None,
                staff_id=(row.get('staff_id') or '').strip() or None,
                department_id=dept_by_code.get(dept_code),
                year_of_study=int(year_raw) if year_raw.isdigit() else None,
                semester=int(sem_raw) if sem_raw.isdigit() else None,
                phone=(row.get('phone') or '').strip(),
            )
            with db.session.begin_nested():   # SAVEPOINT — one bad row can't
                db.session.add(user)          # sink the rest of the batch
                db.session.flush()
            created.append(email)
            created_creds.append({'email': email, 'temp_password': temp_password})
            if role == 'student':
                new_students += 1
            elif role == 'instructor':
                new_instructors += 1
        except Exception as exc:
            # One malformed row (duplicate roll_number, too-long field, …)
            # must not 500 the whole upload — reject that row and continue.
            failed.append({'email': email, 'row': idx, 'reason': str(exc)[:200]})

    db.session.commit()
    rejected = rejected_students + rejected_instructors
    if created:
        _write_audit(g.user_id, g.institution_id, 'bulk_upload', 'user', None,
                     f"Bulk upload: {len(created)} created, {len(skipped)} duplicate(s), "
                     f"{len(rejected)} over plan limit "
                     f"({len(rejected_students)} student(s), {len(rejected_instructors)} instructor(s))")
    payload = {
        'created': len(created), 'skipped': len(skipped), 'skipped_emails': skipped,
        # One-time credentials — hand these out, they are never shown again.
        'credentials': created_creds,
    }
    if failed:
        payload['failed_rows'] = failed
        payload['message'] = f"{len(failed)} row(s) failed (see failed_rows)."
    if rejected:
        payload['rejected_over_limit'] = rejected
        payload['rejected_students_over_limit'] = rejected_students
        payload['rejected_instructors_over_limit'] = rejected_instructors
        parts = []
        if rejected_students:
            parts.append(
                f"{len(rejected_students)} student row(s) skipped — the {quota['plan']} plan allows {quota['limit']} students."
            )
        if rejected_instructors:
            parts.append(
                f"{len(rejected_instructors)} instructor row(s) skipped — the {instr_quota['plan']} plan allows {instr_quota['limit']} instructors."
            )
        payload['message'] = (payload.get('message', '') + ' ' + ' '.join(parts)).strip()
    return jsonify(payload), 201


@institution_bp.route('/users/<user_id>/toggle-active', methods=['PATCH'])
@require_role('institution_admin')
def toggle_user_active(user_id):
    user = User.query.filter_by(id=user_id, institution_id=g.institution_id).first_or_404()
    if user.role == 'platform_admin':
        return jsonify({'error': 'Forbidden: cannot modify a platform administrator account.'}), 403

    # Re-activating a student consumes a seat, so it goes through the same cap.
    if not user.is_active and user.role == 'student':
        blocked = student_headroom(g.institution_id, adding=1)
        if blocked:
            return jsonify(blocked), 409
    elif not user.is_active and user.role == 'instructor':
        blocked = instructor_headroom(g.institution_id, adding=1)
        if blocked:
            return jsonify(blocked), 409

    if user.is_active and user.id == g.user_id:
        return jsonify({'error': 'You cannot deactivate your own account'}), 400

    user.is_active = not user.is_active
    if not user.is_active:
        _apply_force_logout(user)
    db.session.commit()
    if not user.is_active:
        from app.auth.utils import invalidate_force_logout_cache
        invalidate_force_logout_cache(user_id)
        socketio.emit('force_logout', {'reason': 'Account deactivated by administrator'}, room=f'user_{user_id}')
    _write_audit(g.user_id, g.institution_id,
                 'activate_user' if user.is_active else 'deactivate_user',
                 'user', user_id,
                 f"{'Activated' if user.is_active else 'Deactivated'} "
                 f"{user.full_name} ({user.email})")
    return jsonify({'is_active': user.is_active}), 200


# ── Academic Structure ─────────────────────────────────────────────────────────

@institution_bp.route('/academic/structure', methods=['GET'])
@require_role('institution_admin')
def academic_structure():
    """
    Consolidated high-performance bootstrap endpoint for academic management.
    Returns years, batches, sections, subjects, departments, and assignments in 1 single round-trip (<25ms).
    """
    iid = g.institution_id

    # 1. Academic Years
    years = AcademicYear.query.filter_by(institution_id=iid).order_by(AcademicYear.created_at.desc()).all()

    # 2. Batches
    batches = Batch.query.filter_by(institution_id=iid).order_by(Batch.created_at.desc()).all()

    # 3. Sections
    sections = Section.query.filter_by(institution_id=iid).order_by(Section.name.asc()).all()

    # 4. Subjects
    subjects = Subject.query.filter_by(institution_id=iid).order_by(Subject.name.asc()).all()

    # 5. Departments
    departments = Department.query.filter_by(institution_id=iid).order_by(Department.name.asc()).all()

    # 6. Section Subjects
    section_subjects = SectionSubject.query.filter_by(institution_id=iid).order_by(SectionSubject.created_at.desc()).all()

    # 7. Instructors (lightweight list for assignment selectors)
    instructors = User.query.filter_by(institution_id=iid, role='instructor', is_active=True).order_by(User.full_name.asc()).all()

    # Pre-computed lookup maps & counts in bulk
    sec_ids = [s.id for s in sections]
    sec_stud_counts = {}
    sec_stud_sets = defaultdict(set)
    if sec_ids:
        for _sid, _stuid in (
            db.session.query(SectionStudent.section_id, SectionStudent.student_id)
            .filter(SectionStudent.section_id.in_(sec_ids))
            .all()
        ):
            sec_stud_sets[_sid].add(_stuid)
        sec_stud_counts = {sid: len(stus) for sid, stus in sec_stud_sets.items()}

    # Department counts
    dept_stud_counts = dict(
        db.session.query(User.department_id, func.count(User.id))
        .filter(User.institution_id == iid, User.role == 'student', User.department_id.isnot(None))
        .group_by(User.department_id)
        .all()
    )
    dept_subj_counts = dict(
        db.session.query(Subject.department_id, func.count(Subject.id))
        .filter(Subject.institution_id == iid, Subject.department_id.isnot(None))
        .group_by(Subject.department_id)
        .all()
    )

    batches_by_year = {}
    for b in batches:
        batches_by_year.setdefault(b.year_id, []).append(b.id)

    secs_by_batch = {}
    for s in sections:
        secs_by_batch.setdefault(s.batch_id, []).append(s.id)

    batches_map = {b.id: b for b in batches}
    years_map = {y.id: y.year_label for y in years}
    dept_name_map = {d.id: d.name for d in departments}
    subj_map = {s.id: s for s in subjects}
    inst_map = {u.id: u for u in instructors}
    extra_user_ids = {
        uid for ss in section_subjects
        for uid in (ss.instructor_id, ss.co_instructor_id)
        if uid and uid not in inst_map
    }
    if extra_user_ids:
        for u in User.query.filter(User.id.in_(extra_user_ids)).all():
            inst_map[u.id] = u

    # Format Years (distinct enrolled students per year)
    formatted_years = []
    for y in years:
        yd = y.to_dict()
        b_ids = batches_by_year.get(y.id, [])
        yd['batches_count'] = len(b_ids)
        year_students = set()
        for b_id in b_ids:
            for s_id in secs_by_batch.get(b_id, []):
                year_students.update(sec_stud_sets.get(s_id, ()))
        yd['students_count'] = len(year_students)
        formatted_years.append(yd)

    # Format Batches (distinct enrolled students per batch)
    formatted_batches = []
    for b in batches:
        bd = b.to_dict()
        bd['year_label'] = years_map.get(b.year_id, '')
        s_ids = secs_by_batch.get(b.id, [])
        bd['sections_count'] = len(s_ids)
        batch_students = set()
        for sid in s_ids:
            batch_students.update(sec_stud_sets.get(sid, ()))
        bd['students_count'] = len(batch_students)
        formatted_batches.append(bd)

    # Format Sections
    formatted_sections = []
    for s in sections:
        sd = s.to_dict()
        b = batches_map.get(s.batch_id)
        sd['batch_name'] = b.name if b else ''
        sd['program'] = b.program if b else ''
        sd['year_id'] = b.year_id if b else ''
        sd['year_label'] = years_map.get(b.year_id, '') if b else ''
        sd['department_id'] = b.department_id if b else None
        sd['department_name'] = dept_name_map.get(b.department_id) if (b and b.department_id) else None
        sd['full_name'] = f"{b.name} - Section {s.name}" if b else f"Section {s.name}"
        sd['students_count'] = sec_stud_counts.get(s.id, 0)
        formatted_sections.append(sd)

    # Format Departments
    formatted_departments = []
    for d in departments:
        dd = d.to_dict()
        dd['students_count'] = dept_stud_counts.get(d.id, 0)
        dd['subjects_count'] = dept_subj_counts.get(d.id, 0)
        formatted_departments.append(dd)

    # Format Subjects without triggering N+1 lazy-loads on Subject.department
    formatted_subjects = []
    for sub in subjects:
        formatted_subjects.append({
            'id': sub.id,
            'name': sub.name,
            'code': sub.code or '',
            'description': sub.description or '',
            'icon': sub.icon or 'datastruct',
            'color': sub.color or '#7c3aed',
            'department_id': sub.department_id,
            'department_name': dept_name_map.get(sub.department_id) if sub.department_id else None,
            'subject_type': sub.subject_type or 'Theory',
            'is_active': bool(sub.is_active) if sub.is_active is not None else True,
            'env_profile_id': sub.env_profile_id,
            'total_marks': sub.total_marks or 100,
        })

    # Format Section Subjects (O(1) dict lookup instead of O(N*M) scan)
    sections_map = {s.id: s for s in sections}
    formatted_assignments = []
    for ss in section_subjects:
        sec = sections_map.get(ss.section_id)
        sub = subj_map.get(ss.subject_id)
        lead = inst_map.get(ss.instructor_id)
        co = inst_map.get(ss.co_instructor_id) if ss.co_instructor_id else None
        formatted_assignments.append({
            'id': ss.id,
            'section_id': ss.section_id,
            'section_name': sec.name if sec else None,
            'batch_id': sec.batch_id if sec else None,
            'subject_id': ss.subject_id,
            'subject_name': sub.name if sub else None,
            'subject_code': sub.code if sub else None,
            'instructor_id': ss.instructor_id,
            'instructor_name': lead.full_name if lead else None,
            'instructor_email': lead.email if lead else None,
            'co_instructor_id': ss.co_instructor_id,
            'co_instructor_name': co.full_name if co else None,
            'co_instructor_email': co.email if co else None,
            'created_at': ss.created_at.isoformat() if ss.created_at else None,
        })

    # Total student count & distinct enrolled students count
    total_active_students = User.query.filter_by(institution_id=iid, role='student', is_active=True).count()
    total_enrolled_students = (
        db.session.query(func.count(func.distinct(SectionStudent.student_id)))
        .join(Section, Section.id == SectionStudent.section_id)
        .filter(Section.institution_id == iid)
        .scalar()
        or 0
    )

    return jsonify({
        'years': formatted_years,
        'batches': formatted_batches,
        'sections': formatted_sections,
        'subjects': formatted_subjects,
        'departments': formatted_departments,
        'assignments': formatted_assignments,
        'instructors': [u.to_dict() for u in instructors],
        'stats': {
            'total_students': total_active_students,
            'total_enrolled_students': int(total_enrolled_students),
            'total_instructors': len(instructors),
            'total_sections': len(sections),
            'total_batches': len(batches),
            'total_subjects': len(subjects),
        }
    }), 200


@institution_bp.route('/academic-years', methods=['GET', 'POST'])
@require_role('institution_admin')
def academic_years():
    if request.method == 'GET':
        years = AcademicYear.query.filter_by(institution_id=g.institution_id).order_by(AcademicYear.created_at.desc()).all()
        if not years:
            return jsonify({'years': []}), 200

        batches = Batch.query.filter_by(institution_id=g.institution_id).all()
        batches_by_year = {}
        for b in batches:
            batches_by_year.setdefault(b.year_id, []).append(b.id)

        sections = Section.query.filter_by(institution_id=g.institution_id).all()
        sec_ids_by_batch = {}
        all_sec_ids = []
        for s in sections:
            sec_ids_by_batch.setdefault(s.batch_id, []).append(s.id)
            all_sec_ids.append(s.id)

        sec_stud_counts = {}
        if all_sec_ids:
            sec_stud_counts = dict(
                db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
                .filter(SectionStudent.section_id.in_(all_sec_ids))
                .group_by(SectionStudent.section_id)
                .all()
            )

        result = []
        for y in years:
            yd = y.to_dict()
            b_ids = batches_by_year.get(y.id, [])
            yd['batches_count'] = len(b_ids)
            total_students = 0
            for b_id in b_ids:
                for s_id in sec_ids_by_batch.get(b_id, []):
                    total_students += sec_stud_counts.get(s_id, 0)
            yd['students_count'] = total_students
            result.append(yd)
        return jsonify({'years': result}), 200

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_yl = data.get('year_label', '')
    if not isinstance(raw_yl, str) or not raw_yl.strip():
        return jsonify({'error': 'year_label is required'}), 400
    from sqlalchemy.exc import IntegrityError
    year_label = raw_yl.strip()
    if len(year_label) > 20:
        return jsonify({'error': 'year_label must be 20 characters or fewer'}), 400
    is_active = data.get('is_active', True)
    if not isinstance(is_active, bool):
        return jsonify({'error': 'is_active must be a boolean'}), 400
    if AcademicYear.query.filter(
        AcademicYear.institution_id == g.institution_id,
        func.lower(AcademicYear.year_label) == year_label.lower(),
    ).first():
        return jsonify({'error': 'An academic year with this label already exists'}), 409

    if is_active:
        AcademicYear.query.filter_by(institution_id=g.institution_id, is_active=True).update(
            {'is_active': False}, synchronize_session=False
        )

    year = AcademicYear(
        institution_id=g.institution_id,
        year_label=year_label,
        is_active=is_active,
    )
    db.session.add(year)
    db.session.flush()

    # Optional first batch creation
    if data.get('create_batch') and data.get('batch_name'):
        if not isinstance(data.get('batch_name'), str) or not data['batch_name'].strip():
            db.session.rollback()
            return jsonify({'error': 'batch_name must be a non-empty string'}), 400
        try:
            total_sections = int(data.get('total_sections') or 1)
            max_students = int(data.get('max_students') or 60)
        except (ValueError, TypeError):
            db.session.rollback()
            return jsonify({'error': 'total_sections and max_students must be integers'}), 400
        raw_dept_id = data.get('department_id')
        dept_id = raw_dept_id.strip() if isinstance(raw_dept_id, str) and raw_dept_id.strip() else None
        if dept_id and not Department.query.filter_by(id=dept_id, institution_id=g.institution_id).first():
            db.session.rollback()
            return jsonify({'error': 'Department not found in this institution'}), 404
        batch = Batch(
            institution_id=g.institution_id,
            year_id=year.id,
            name=data['batch_name'].strip(),
            program=data.get('program') if isinstance(data.get('program'), str) else None,
            department_id=dept_id,
        )
        db.session.add(batch)
        db.session.flush()

        # Optional sections creation (supports up to 52, matching POST /batches)
        for i in range(max(1, min(total_sections, 52))):
            sec_name = chr(ord('A') + i) if i < 26 else ('A' + chr(ord('A') + (i - 26)))
            sec = Section(
                institution_id=g.institution_id,
                batch_id=batch.id,
                name=sec_name,
                max_students=max(1, min(max_students, 10000)),
                is_active=True
            )
            db.session.add(sec)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'An academic year with these details already exists'}), 409
    _write_audit(g.user_id, g.institution_id, 'create_academic_year', 'academic_year',
                 year.id, f"Created academic year {year.year_label}")
    yd = year.to_dict()
    batches = Batch.query.filter_by(year_id=year.id).all()
    yd['batches_count'] = len(batches)
    yd['students_count'] = 0
    return jsonify({'year': yd}), 201


@institution_bp.route('/academic-years/<year_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_academic_year(year_id):
    year = AcademicYear.query.filter_by(id=year_id, institution_id=g.institution_id).first_or_404()
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    from sqlalchemy.exc import IntegrityError
    changed = []
    if 'year_label' in data:
        if not isinstance(data['year_label'], str) or not data['year_label'].strip():
            return jsonify({'error': 'year_label must be a non-empty string'}), 400
        yl = data['year_label'].strip()
        if len(yl) > 20:
            return jsonify({'error': 'year_label must be 20 characters or fewer'}), 400
        if AcademicYear.query.filter(
            AcademicYear.institution_id == g.institution_id,
            AcademicYear.id != year.id,
            func.lower(AcademicYear.year_label) == yl.lower(),
        ).first():
            return jsonify({'error': 'An academic year with this label already exists'}), 409
        year.year_label = yl
        changed.append('year_label')
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            return jsonify({'error': 'is_active must be a boolean'}), 400
        if data['is_active']:
            AcademicYear.query.filter(
                AcademicYear.institution_id == g.institution_id,
                AcademicYear.id != year.id,
                AcademicYear.is_active == True,
            ).update({'is_active': False}, synchronize_session=False)
        year.is_active = data['is_active']
        changed.append('is_active')
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'An academic year with this label already exists'}), 409
    _write_audit(g.user_id, g.institution_id, 'update_academic_year', 'academic_year',
                 year_id, f"Updated {year.year_label} ({', '.join(changed) or 'no change'})")
    yd = year.to_dict()
    batches = Batch.query.filter_by(year_id=year.id).all()
    yd['batches_count'] = len(batches)
    b_ids = [b.id for b in batches]
    if b_ids:
        s_ids = [s.id for s in Section.query.filter(Section.batch_id.in_(b_ids)).all()]
        yd['students_count'] = SectionStudent.query.filter(SectionStudent.section_id.in_(s_ids)).count() if s_ids else 0
    else:
        yd['students_count'] = 0
    return jsonify({'year': yd}), 200


@institution_bp.route('/academic-years/<year_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_academic_year(year_id):
    year = AcademicYear.query.filter_by(id=year_id, institution_id=g.institution_id).first_or_404()

    in_use = Batch.query.filter_by(year_id=year_id).count()
    if in_use:
        return jsonify({
            'error': f'Cannot delete: {in_use} department(s)/batch(es) still belong to this year. '
                     f'Remove them first.'
        }), 409

    label = year.year_label
    db.session.delete(year)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'delete_academic_year', 'academic_year',
                 year_id, f"Deleted academic year {label}")
    return jsonify({'message': 'Academic year deleted'}), 200


@institution_bp.route('/batches', methods=['GET', 'POST'])
@require_role('institution_admin')
def batches():
    if request.method == 'GET':
        year_id = request.args.get('year_id')
        query = Batch.query.filter_by(institution_id=g.institution_id)
        if year_id:
            query = query.filter_by(year_id=year_id)
        all_batches = query.order_by(Batch.created_at.desc()).all()
        if not all_batches:
            return jsonify({'batches': []}), 200

        year_ids = {b.year_id for b in all_batches if b.year_id}
        years_map = {y.id: y.year_label for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}

        b_ids = [b.id for b in all_batches]
        all_secs = Section.query.filter(Section.batch_id.in_(b_ids)).all() if b_ids else []
        secs_by_batch = {}
        all_sec_ids = []
        for s in all_secs:
            secs_by_batch.setdefault(s.batch_id, []).append(s.id)
            all_sec_ids.append(s.id)

        sec_stud_counts = {}
        if all_sec_ids:
            sec_stud_counts = dict(
                db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
                .filter(SectionStudent.section_id.in_(all_sec_ids))
                .group_by(SectionStudent.section_id)
                .all()
            )

        res = []
        for b in all_batches:
            bd = b.to_dict()
            bd['year_label'] = years_map.get(b.year_id, '')
            s_ids = secs_by_batch.get(b.id, [])
            bd['sections_count'] = len(s_ids)
            bd['students_count'] = sum(sec_stud_counts.get(sid, 0) for sid in s_ids)
            res.append(bd)
        return jsonify({'batches': res}), 200

    from sqlalchemy.exc import IntegrityError
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_year_id = data.get('year_id')
    raw_name = data.get('name')
    if not isinstance(raw_year_id, str) or not raw_year_id.strip() or not isinstance(raw_name, str) or not raw_name.strip():
        return jsonify({'error': 'year_id and name are required strings'}), 400
    year_id = raw_year_id.strip()
    name = raw_name.strip()
    year_obj = AcademicYear.query.filter_by(id=year_id, institution_id=g.institution_id).first()
    if not year_obj:
        return jsonify({'error': 'Academic year not found in this institution'}), 404
    if Batch.query.filter(
        Batch.institution_id == g.institution_id,
        Batch.year_id == year_id,
        func.lower(Batch.name) == name.lower(),
    ).first():
        return jsonify({'error': 'A batch with this name already exists in this academic year'}), 409
    raw_dept_id = data.get('department_id')
    if raw_dept_id is not None and not isinstance(raw_dept_id, str):
        return jsonify({'error': 'department_id must be a string'}), 400
    dept_id = (raw_dept_id or '').strip() or None
    if dept_id:
        from app.models.academic import Department
        if not Department.query.filter_by(id=dept_id, institution_id=g.institution_id).first():
            return jsonify({'error': 'Department not found in this institution'}), 404
    try:
        total_sections = int(data.get('total_sections') or 0)
        max_students = int(data.get('max_students') or 60)
    except (TypeError, ValueError):
        return jsonify({'error': 'total_sections and max_students must be integers'}), 400
    if total_sections < 0 or total_sections > 52:
        return jsonify({'error': 'total_sections must be between 0 and 52'}), 400

    batch = Batch(
        institution_id=g.institution_id,
        year_id=year_id,
        name=name,
        program=data.get('program'),
        department_id=dept_id,
    )
    try:
        db.session.add(batch)
        db.session.flush()

        for i in range(total_sections):
            sec_name = chr(ord('A') + i) if i < 26 else ('A' + chr(ord('A') + (i - 26)))
            sec = Section(
                institution_id=g.institution_id,
                batch_id=batch.id,
                name=sec_name,
                max_students=max(1, max_students),
                is_active=True
            )
            db.session.add(sec)

        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A batch with these details already exists'}), 409
    _write_audit(g.user_id, g.institution_id, 'create_batch', 'batch', batch.id,
                 f"Created department/batch {batch.name}")
    bd = batch.to_dict()
    bd['year_label'] = year_obj.year_label
    bd['sections_count'] = total_sections
    bd['students_count'] = 0
    return jsonify({'batch': bd}), 201


@institution_bp.route('/batches/<batch_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_batch(batch_id):
    batch = Batch.query.filter_by(id=batch_id, institution_id=g.institution_id).first_or_404()
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    from sqlalchemy.exc import IntegrityError
    changed = []
    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip():
            return jsonify({'error': 'Batch name must be a non-empty string'}), 400
        batch.name = data['name'].strip()
        changed.append('name')
    if 'program' in data:
        if data['program'] is not None and not isinstance(data['program'], str):
            return jsonify({'error': 'program must be a string'}), 400
        batch.program = data['program'].strip() if isinstance(data['program'], str) else None
        changed.append('program')
    if 'year_id' in data:
        raw_year = data['year_id']
        if raw_year is None or (isinstance(raw_year, str) and not raw_year.strip()):
            return jsonify({'error': 'year_id cannot be empty.'}), 400
        year_obj = AcademicYear.query.filter_by(
            id=raw_year, institution_id=g.institution_id
        ).first()
        if not year_obj:
            return jsonify({'error': 'Selected academic year was not found.'}), 404
        batch.year_id = year_obj.id
        changed.append('year_id')
    if 'department_id' in data:
        raw_dept = data['department_id']
        if raw_dept is None or (isinstance(raw_dept, str) and not raw_dept.strip()):
            batch.department_id = None
        else:
            dept_obj = Department.query.filter_by(
                id=raw_dept, institution_id=g.institution_id
            ).first()
            if not dept_obj:
                return jsonify({'error': 'Selected department was not found.'}), 404
            batch.department_id = dept_obj.id
        changed.append('department_id')
    if Batch.query.filter(
        Batch.institution_id == g.institution_id,
        Batch.year_id == batch.year_id,
        Batch.id != batch.id,
        func.lower(Batch.name) == batch.name.lower(),
    ).first():
        db.session.rollback()
        return jsonify({'error': 'A batch with this name already exists in this academic year'}), 409
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A batch with these details already exists'}), 409
    _write_audit(g.user_id, g.institution_id, 'update_batch', 'batch', batch_id,
                 f"Updated {batch.name} ({', '.join(changed) or 'no change'})")
    bd = batch.to_dict()
    ay = AcademicYear.query.filter_by(id=batch.year_id, institution_id=g.institution_id).first()
    bd['year_label'] = ay.year_label if ay else ''
    secs = Section.query.filter_by(batch_id=batch.id).all()
    bd['sections_count'] = len(secs)
    sec_ids = [s.id for s in secs]
    bd['students_count'] = (
        db.session.query(func.count(func.distinct(SectionStudent.student_id)))
        .filter(SectionStudent.section_id.in_(sec_ids)).scalar() or 0
    ) if sec_ids else 0
    return jsonify({'batch': bd}), 200


@institution_bp.route('/batches/<batch_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_batch(batch_id):
    batch = Batch.query.filter_by(id=batch_id, institution_id=g.institution_id).first_or_404()

    in_use = Section.query.filter_by(batch_id=batch_id).count()
    if in_use:
        return jsonify({
            'error': f'Cannot delete: {in_use} section(s) still belong to this department/batch. '
                     f'Remove them first.'
        }), 409

    name = batch.name
    db.session.delete(batch)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'delete_batch', 'batch', batch_id,
                 f"Deleted department/batch {name}")
    return jsonify({'message': 'Batch deleted'}), 200


def _own_section(section_id):
    """Fetch a section that belongs to the caller's institution, or 404."""
    return Section.query.filter_by(
        id=section_id, institution_id=g.institution_id
    ).first_or_404()


@institution_bp.route('/sections', methods=['GET', 'POST'])
@require_role('institution_admin')
def sections():
    if request.method == 'GET':
        batch_id = request.args.get('batch_id')
        department_id = request.args.get('department_id')
        query = Section.query.filter_by(institution_id=g.institution_id)
        if batch_id:
            query = query.filter_by(batch_id=batch_id)
        secs = query.all()
        if not secs:
            return jsonify({'sections': []}), 200

        sec_ids = [s.id for s in secs]

        # Map section_id to department IDs via SectionSubject -> Subject
        sec_sub_depts = db.session.query(
            SectionSubject.section_id,
            Subject.department_id
        ).join(Subject, Subject.id == SectionSubject.subject_id)\
         .filter(SectionSubject.section_id.in_(sec_ids), Subject.department_id.isnot(None))\
         .all()

        # Map section_id to department IDs via SectionStudent -> User
        sec_stu_depts = db.session.query(
            SectionStudent.section_id,
            User.department_id
        ).join(User, User.id == SectionStudent.student_id)\
         .filter(SectionStudent.section_id.in_(sec_ids), User.department_id.isnot(None))\
         .all()

        batch_ids_all = {s.batch_id for s in secs if s.batch_id}
        batch_dept_map = {
            b.id: b.department_id
            for b in Batch.query.filter(Batch.id.in_(batch_ids_all)).all()
            if b.department_id
        } if batch_ids_all else {}

        dept_map_by_sec = defaultdict(set)
        for s in secs:
            if s.batch_id in batch_dept_map:
                dept_map_by_sec[s.id].add(str(batch_dept_map[s.batch_id]))
        for s_id, d_id in sec_sub_depts:
            if d_id:
                dept_map_by_sec[s_id].add(str(d_id))
        for s_id, d_id in sec_stu_depts:
            if d_id:
                dept_map_by_sec[s_id].add(str(d_id))

        if department_id:
            secs = [s for s in secs if department_id in dept_map_by_sec[s.id]]
            if not secs:
                return jsonify({'sections': []}), 200
            sec_ids = [s.id for s in secs]

        batch_ids = {s.batch_id for s in secs if s.batch_id}
        batches_objs = Batch.query.filter(Batch.id.in_(batch_ids)).all() if batch_ids else []
        batches_map = {b.id: b for b in batches_objs}
        year_ids = {b.year_id for b in batches_objs if b.year_id}
        years_map = {y.id: y.year_label for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}

        sec_stud_counts = dict(
            db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
            .filter(SectionStudent.section_id.in_(sec_ids))
            .group_by(SectionStudent.section_id)
            .all()
        )

        result = []
        for s in secs:
            sd = s.to_dict()
            b = batches_map.get(s.batch_id)
            sd['batch_name'] = b.name if b else ''
            sd['program'] = b.program if b else ''
            sd['year_id'] = b.year_id if b else ''
            sd['year_label'] = years_map.get(b.year_id, '') if b else ''
            sd['full_name'] = f"{b.name} - Section {s.name}" if b else f"Section {s.name}"
            sd['students_count'] = sec_stud_counts.get(s.id, 0)
            matched_depts = list(dept_map_by_sec[s.id])
            sd['department_id'] = matched_depts[0] if matched_depts else None
            sd['department_ids'] = matched_depts
            result.append(sd)
        return jsonify({'sections': result}), 200

    from sqlalchemy.exc import IntegrityError
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_batch_id = data.get('batch_id')
    raw_sec_name = data.get('name')
    if not isinstance(raw_batch_id, str) or not raw_batch_id.strip() or not isinstance(raw_sec_name, str) or not raw_sec_name.strip():
        return jsonify({'error': 'batch_id and name are required strings'}), 400
    batch_id = raw_batch_id.strip()
    sec_name = raw_sec_name.strip()
    if len(sec_name) > 10:
        return jsonify({'error': 'Section name must be 10 characters or fewer'}), 400
    sec_code = data.get('section_code', '')
    if sec_code is not None and not isinstance(sec_code, str):
        return jsonify({'error': 'section_code must be a string'}), 400
    sec_code = (sec_code or '').strip()
    if len(sec_code) > 50:
        return jsonify({'error': 'section_code must be 50 characters or fewer'}), 400
    is_active = data.get('is_active', True)
    if not isinstance(is_active, bool):
        return jsonify({'error': 'is_active must be a boolean'}), 400
    b = Batch.query.filter_by(id=batch_id, institution_id=g.institution_id).first()
    if not b:
        return jsonify({'error': 'Batch not found in this institution'}), 404
    if Section.query.filter(
        Section.institution_id == g.institution_id,
        Section.batch_id == batch_id,
        func.lower(Section.name) == sec_name.lower(),
    ).first():
        return jsonify({'error': 'A section with this name already exists in the batch'}), 409
    try:
        max_students = int(data.get('max_students') or 60)
        if max_students < 1 or max_students > 10000:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'max_students must be an integer between 1 and 10000'}), 400

    class_teacher_id = None
    raw_ct = data.get('class_teacher_id')
    if raw_ct is not None and raw_ct != '':
        if not isinstance(raw_ct, str):
            return jsonify({'error': 'class_teacher_id must be a string'}), 400
        teacher = User.query.filter_by(
            id=raw_ct.strip(), institution_id=g.institution_id, role='instructor', is_active=True
        ).first()
        if not teacher:
            return jsonify({'error': 'class_teacher_id must be an active instructor in this institution'}), 400
        class_teacher_id = teacher.id

    section = Section(
        institution_id=g.institution_id,
        batch_id=batch_id,
        name=sec_name,
        section_code=sec_code,
        max_students=max_students,
        is_active=is_active,
        class_teacher_id=class_teacher_id,
    )
    try:
        db.session.add(section)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A section with this name already exists in the batch'}), 409
    _write_audit(g.user_id, g.institution_id, 'create_section', 'section', section.id,
                 f"Created section {section.name}")
    sd = section.to_dict()
    sd['students_count'] = 0
    sd['batch_name'] = b.name
    sd['program'] = b.program
    sd['year_id'] = b.year_id
    sd['department_id'] = b.department_id
    sd['department_name'] = b.department.name if b.department else None
    y = AcademicYear.query.filter_by(id=b.year_id).first()
    sd['year_label'] = y.year_label if y else ''
    sd['full_name'] = f"{b.name} - Section {section.name}"
    return jsonify({'section': sd}), 201


@institution_bp.route('/sections/<section_id>/enroll', methods=['POST'])
@require_role('institution_admin')
def enroll_students(section_id):
    """Enroll students into a section"""
    section = _own_section(section_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    student_ids = data.get('student_ids', [])
    if not isinstance(student_ids, list) or not all(isinstance(sid, str) and sid.strip() for sid in student_ids):
        return jsonify({'error': 'student_ids must be a list of student ID strings'}), 400
    unique_ids = list(dict.fromkeys(sid.strip() for sid in student_ids))

    # Only active students of this institution may be enrolled.
    valid = {u.id for u in User.query.filter(
        User.institution_id == g.institution_id,
        User.role == 'student',
        User.is_active == True,
        User.id.in_(unique_ids or ['-']),
    ).all()}
    rejected = [sid for sid in unique_ids if sid not in valid]

    section = Section.query.filter_by(id=section_id, institution_id=g.institution_id).with_for_update().first() or section
    existing_ids = {
        r[0] for r in db.session.query(SectionStudent.student_id)
        .filter(SectionStudent.section_id == section_id)
        .all()
    }
    to_add = [sid for sid in unique_ids if sid in valid and sid not in existing_ids]
    cap = section.max_students or 60
    if len(existing_ids) + len(to_add) > cap:
        remaining = max(0, cap - len(existing_ids))
        return jsonify({
            'error': f'Section capacity exceeded ({len(existing_ids)}/{cap} enrolled; only {remaining} seat(s) remaining).'
        }), 400

    enrolled = 0
    for sid in to_add:
        db.session.add(SectionStudent(section_id=section_id, student_id=sid))
        enrolled += 1
    db.session.commit()

    if enrolled:
        _write_audit(g.user_id, g.institution_id, 'enroll_students', 'section', section_id,
                     f"Enrolled {enrolled} student(s) into section {section.name}")
    return jsonify({'enrolled': enrolled, 'rejected': rejected}), 200


@institution_bp.route('/sections/<section_id>/students', methods=['GET'])
@require_role('institution_admin')
def section_students(section_id):
    """Students actually enrolled in one section, with their enrolment date."""
    _own_section(section_id)
    rows = db.session.query(SectionStudent, User).join(
        User, User.id == SectionStudent.student_id
    ).filter(SectionStudent.section_id == section_id).all()

    students = []
    for link, user in rows:
        d = user.to_dict()
        d['enrolled_at'] = link.enrolled_at.isoformat() if link.enrolled_at else None
        students.append(d)
    students.sort(key=lambda s: (s.get('roll_number') or '', s['full_name']))
    total = len(students)
    try:
        page = max(1, int(request.args.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(200, int(request.args.get('per_page', 100))))
    except (TypeError, ValueError):
        per_page = 100
    start_idx = (page - 1) * per_page
    paged = students[start_idx:start_idx + per_page]
    total_pages = max(1, (total + per_page - 1) // per_page)
    return jsonify({
        'students': paged,
        'count': total,
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': total_pages,
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': total_pages,
        },
    }), 200


@institution_bp.route('/sections/<section_id>/students/<student_id>', methods=['DELETE'])
@require_role('institution_admin')
def unenroll_student(section_id, student_id):
    """Remove one student from a section. The user account is untouched."""
    section = _own_section(section_id)
    link = SectionStudent.query.filter_by(
        section_id=section_id, student_id=student_id
    ).first_or_404()
    student = User.query.filter_by(
        id=student_id, institution_id=g.institution_id
    ).first_or_404()

    db.session.delete(link)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'unenroll_student', 'section', section_id,
                 f"Removed {student.full_name} from section {section.name}")
    return jsonify({'message': f'{student.full_name} removed from {section.name}'}), 200


@institution_bp.route('/sections/<section_id>/transfer', methods=['POST'])
@require_role('institution_admin')
def transfer_students(section_id):
    """
    Move students from this section into another one.
    Body: {"student_ids": [...], "to_section_id": "..."}
    Skips students already in the destination instead of erroring.
    """
    src  = _own_section(section_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    dest_id = data.get('to_section_id')
    student_ids = data.get('student_ids', [])
    if not isinstance(student_ids, list):
        return jsonify({'error': 'student_ids must be a list of student IDs'}), 400

    if not dest_id:
        return jsonify({'error': 'to_section_id is required'}), 400
    if dest_id == section_id:
        return jsonify({'error': 'Source and destination sections are the same'}), 400
    dest = _own_section(dest_id)

    if not all(isinstance(sid, str) and sid.strip() for sid in student_ids):
        return jsonify({'error': 'student_ids must be a list of student ID strings'}), 400
    unique_ids = list(dict.fromkeys(sid.strip() for sid in student_ids))
    src_links = {
        l.student_id: l
        for l in SectionStudent.query.filter(
            SectionStudent.section_id == section_id,
            SectionStudent.student_id.in_(unique_ids or ['-']),
        ).all()
    }
    dest = Section.query.filter_by(id=dest_id, institution_id=g.institution_id).with_for_update().first() or dest
    dest_existing = {
        r[0] for r in db.session.query(SectionStudent.student_id)
        .filter(SectionStudent.section_id == dest_id)
        .all()
    }
    net_new = sum(1 for sid in src_links if sid not in dest_existing)
    dest_cap = dest.max_students or 60
    if len(dest_existing) + net_new > dest_cap:
        remaining = max(0, dest_cap - len(dest_existing))
        return jsonify({
            'error': f'Destination section capacity exceeded ({len(dest_existing)}/{dest_cap}; {remaining} seat(s) remaining).'
        }), 400

    moved = 0
    for sid, link in src_links.items():
        db.session.delete(link)
        if sid not in dest_existing:
            db.session.add(SectionStudent(section_id=dest_id, student_id=sid))
            dest_existing.add(sid)
        moved += 1
    db.session.commit()

    _write_audit(g.user_id, g.institution_id, 'transfer_students', 'section', section_id,
                 f"Moved {moved} student(s) from {src.name} to {dest.name}")
    return jsonify({'moved': moved, 'to_section_id': dest_id}), 200


# ── Subject & Section-Subject Assignment ──────────────────────────────────────

@institution_bp.route('/subjects', methods=['GET', 'POST'])
@require_role('institution_admin')
def subjects():
    if request.method == 'GET':
        query = Subject.query.filter_by(institution_id=g.institution_id)
        dept_id = request.args.get('department_id')
        if dept_id:
            query = query.filter_by(department_id=dept_id)
        is_active_arg = request.args.get('is_active')
        if is_active_arg is not None:
            if is_active_arg.lower() in ('true', '1'):
                query = query.filter(Subject.is_active == True)
            elif is_active_arg.lower() in ('false', '0'):
                query = query.filter(Subject.is_active == False)

        subs = query.order_by(Subject.created_at.desc()).all()
        dept_ids = {s.department_id for s in subs if s.department_id}
        depts = {d.id: d.name for d in Department.query.filter(Department.id.in_(dept_ids)).all()} if dept_ids else {}

        res = []
        for s in subs:
            res.append({
                'id': s.id,
                'name': s.name,
                'code': s.code or '',
                'description': s.description or '',
                'icon': s.icon or 'datastruct',
                'color': s.color or '#7c3aed',
                'department_id': s.department_id,
                'department_name': depts.get(s.department_id) if s.department_id else None,
                'subject_type': s.subject_type or 'Theory',
                'is_active': bool(s.is_active) if s.is_active is not None else True,
                'env_profile_id': s.env_profile_id,
                'total_marks': s.total_marks or 100,
            })
        return jsonify({'subjects': res}), 200

    if request.content_type and 'multipart/form-data' in request.content_type:
        data = request.form.to_dict()
    else:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object'}), 400
    if data.get('env_profile_id') not in (None, ''):
        return jsonify({'error': 'Custom environment selection is retired; the execution service uses its standard runtime and does not consume profile images.'}), 409
    blocked_subj = subject_headroom(g.institution_id, adding=1)
    if blocked_subj:
        return jsonify(blocked_subj), 403
    raw_name = data.get('name')
    if not isinstance(raw_name, str) or not raw_name.strip():
        return jsonify({'error': 'Subject name is required'}), 400
    data['name'] = raw_name.strip()
    # Custom icon: multipart file overrides any URL/preset
    icon_upload = request.files.get('icon_file') if request.files else None
    if icon_upload and icon_upload.filename:
        try:
            from app.services.storage_helper import upload_icon_file
            data['icon'] = upload_icon_file(icon_upload, f'institutions/{g.institution_id}/subjects')
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
    elif data.get('icon_url'):
        data['icon'] = data['icon_url']
    if 'icon' in data:
        from app.services.storage_helper import validate_subject_icon
        try:
            data['icon'] = validate_subject_icon(data['icon'])
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

    dept_id = data.get('department_id')
    if dept_id is not None and dept_id != '':
        if not isinstance(dept_id, str) or not Department.query.filter_by(id=dept_id, institution_id=g.institution_id).first():
            return jsonify({'error': 'Department not found in your institution'}), 404
    else:
        dept_id = None

    from sqlalchemy.exc import IntegrityError
    raw_code = data.get('code')
    if raw_code is not None and not isinstance(raw_code, str):
        return jsonify({'error': 'code must be a string'}), 400
    norm_code = (raw_code or '').strip().upper() or None
    if norm_code and len(norm_code) > 20:
        return jsonify({'error': 'Subject code must be 20 characters or fewer'}), 400

    if Subject.query.filter(
        Subject.institution_id == g.institution_id,
        func.lower(Subject.name) == data['name'].lower(),
    ).first():
        return jsonify({'error': 'A subject with this name already exists'}), 409
    if norm_code and Subject.query.filter(
        Subject.institution_id == g.institution_id,
        func.upper(Subject.code) == norm_code,
    ).first():
        return jsonify({'error': 'A subject with this code already exists'}), 409

    raw_active = data.get('is_active', True)
    if isinstance(raw_active, str):
        if raw_active.lower() in ('true', '1'):
            parsed_active = True
        elif raw_active.lower() in ('false', '0'):
            parsed_active = False
        else:
            return jsonify({'error': 'is_active must be a boolean'}), 400
    elif isinstance(raw_active, bool):
        parsed_active = raw_active
    else:
        return jsonify({'error': 'is_active must be a boolean'}), 400

    raw_marks = data.get('total_marks', 100)
    if isinstance(raw_marks, bool):
        return jsonify({'error': 'total_marks must be a non-negative integer'}), 400
    try:
        parsed_marks = int(raw_marks if raw_marks not in (None, '') else 100)
        if parsed_marks < 0 or parsed_marks > 10000:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'total_marks must be an integer between 0 and 10000'}), 400

    from app.services.storage_helper import validate_subject_icon
    try:
        parsed_icon = validate_subject_icon(data.get('icon', 'datastruct'))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    subject = Subject(
        institution_id=g.institution_id,
        name=data['name'],
        code=norm_code,
        description=data.get('description') if isinstance(data.get('description'), str) else '',
        icon=parsed_icon,
        color=data.get('color', '#7c3aed') if isinstance(data.get('color', '#7c3aed'), str) else '#7c3aed',
        department_id=dept_id,
        subject_type=data.get('subject_type', 'Theory') if isinstance(data.get('subject_type', 'Theory'), str) else 'Theory',
        is_active=parsed_active,
        env_profile_id=None,
        total_marks=parsed_marks,
    )
    try:
        db.session.add(subject)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A subject with these details already exists'}), 409
    _write_audit(g.user_id, g.institution_id, 'create_subject', 'subject', subject.id,
                 f"Created subject {subject.name}"
                 + (f" ({subject.code})" if subject.code else ''))
    sd = subject.to_dict()
    if subject.department_id:
        d = Department.query.filter_by(id=subject.department_id, institution_id=g.institution_id).first()
        sd['department_name'] = d.name if d else None
    return jsonify({'subject': sd}), 201


@institution_bp.route('/subjects/upload-icon', methods=['POST'])
@require_role('institution_admin')
def upload_subject_icon():
    """Upload a custom subject icon image and return its served URL."""
    file = request.files.get('icon_file') or request.files.get('file')
    if not file or not file.filename:
        return jsonify({'error': 'No image file provided'}), 400
    try:
        from app.services.storage_helper import upload_icon_file
        url = upload_icon_file(file, f'institutions/{g.institution_id}/subjects')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'url': url}), 201


@institution_bp.route('/subjects/<subject_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_subject(subject_id):
    subject = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first_or_404()
    if request.content_type and 'multipart/form-data' in request.content_type:
        data = request.form.to_dict()
    else:
        data = request.get_json(silent=True)
        if data is None:
            data = {}
        elif not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400
    icon_upload = request.files.get('icon_file') if request.files else None
    if icon_upload and icon_upload.filename:
        try:
            from app.services.storage_helper import upload_icon_file
            data['icon'] = upload_icon_file(icon_upload, f'institutions/{g.institution_id}/subjects')
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
    elif data.get('icon_url'):
        data['icon'] = data['icon_url']
    if data.get('env_profile_id') not in (None, ''):
        return jsonify({'error': 'Custom environment selection is retired; the execution service uses its standard runtime and does not consume profile images.'}), 409
    if 'department_id' in data:
        raw_dept = data['department_id']
        if raw_dept is None or raw_dept == '':
            data['department_id'] = None
        elif not isinstance(raw_dept, str) or not Department.query.filter_by(id=raw_dept, institution_id=g.institution_id).first():
            return jsonify({'error': 'Department not found in your institution'}), 404
    from sqlalchemy.exc import IntegrityError
    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip():
            return jsonify({'error': 'Subject name must be a non-empty string'}), 400
        data['name'] = data['name'].strip()
        if Subject.query.filter(
            Subject.institution_id == g.institution_id,
            Subject.id != subject.id,
            func.lower(Subject.name) == data['name'].lower(),
        ).first():
            return jsonify({'error': 'A subject with this name already exists'}), 409
    if 'code' in data:
        if data['code'] is not None and not isinstance(data['code'], str):
            return jsonify({'error': 'code must be a string'}), 400
        norm_code = (data['code'] or '').strip().upper() or None
        if norm_code and len(norm_code) > 20:
            return jsonify({'error': 'Subject code must be 20 characters or fewer'}), 400
        if norm_code and Subject.query.filter(
            Subject.institution_id == g.institution_id,
            Subject.id != subject.id,
            func.upper(Subject.code) == norm_code,
        ).first():
            return jsonify({'error': 'A subject with this code already exists'}), 409
        data['code'] = norm_code
    if 'is_active' in data:
        if isinstance(data['is_active'], str):
            if data['is_active'].lower() in ('true', '1'):
                data['is_active'] = True
            elif data['is_active'].lower() in ('false', '0'):
                data['is_active'] = False
            else:
                return jsonify({'error': 'is_active must be a boolean'}), 400
        elif not isinstance(data['is_active'], bool):
            return jsonify({'error': 'is_active must be a boolean'}), 400
    if 'total_marks' in data and data['total_marks'] is not None:
        if isinstance(data['total_marks'], bool):
            return jsonify({'error': 'total_marks must be a non-negative integer'}), 400
        try:
            tm_val = int(data['total_marks'])
            if tm_val < 0 or tm_val > 10000:
                raise ValueError
            data['total_marks'] = tm_val
        except (TypeError, ValueError):
            return jsonify({'error': 'total_marks must be an integer between 0 and 10000'}), 400
    changed = []
    for field in ('name', 'code', 'description', 'icon', 'color', 'department_id', 'subject_type', 'is_active', 'total_marks'):
        if field in data:
            setattr(subject, field, data[field])
            changed.append(field)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'update_subject', 'subject', subject_id,
                 f"Updated {subject.name} ({', '.join(changed) or 'no change'})")
    sd = subject.to_dict()
    if subject.department_id:
        d = Department.query.filter_by(id=subject.department_id, institution_id=g.institution_id).first()
        sd['department_name'] = d.name if d else None
    return jsonify({'subject': sd}), 200


@institution_bp.route('/subjects/<subject_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_subject(subject_id):
    subject = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first_or_404()

    assigned    = SectionSubject.query.filter_by(subject_id=subject_id).count()
    experiments = Experiment.query.filter_by(subject_id=subject_id).count()
    if assigned or experiments:
        return jsonify({
            'error': f'Cannot delete: subject has {assigned} section assignment(s) and '
                     f'{experiments} experiment(s). Remove those first.'
        }), 409

    name = subject.name
    db.session.delete(subject)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'delete_subject', 'subject', subject_id,
                 f"Deleted subject {name}")
    return jsonify({'message': 'Subject deleted'}), 200


def _ss_dict(ss, section=None, subject=None):
    """Assignment enriched with the names an admin screen needs."""
    section  = section  or Section.query.get(ss.section_id)
    subject  = subject  or Subject.query.get(ss.subject_id)
    lead     = User.query.get(ss.instructor_id)    if ss.instructor_id    else None
    co       = User.query.get(ss.co_instructor_id) if ss.co_instructor_id else None
    return {
        'id':                  ss.id,
        'section_id':          ss.section_id,
        'section_name':        section.name if section else None,
        'batch_id':            section.batch_id if section else None,
        'subject_id':          ss.subject_id,
        'subject_name':        subject.name if subject else None,
        'subject_code':        subject.code if subject else None,
        'instructor_id':       ss.instructor_id,
        'instructor_name':     lead.full_name if lead else None,
        'instructor_email':    lead.email if lead else None,
        'co_instructor_id':    ss.co_instructor_id,
        'co_instructor_name':  co.full_name if co else None,
        'co_instructor_email': co.email if co else None,
        'created_at':          ss.created_at.isoformat() if ss.created_at else None,
    }


def _own_instructor(user_id, field):
    """Validate that `user_id` is an active instructor in this institution."""
    if not user_id:
        return None
    if not isinstance(user_id, str):
        raise ValueError(f'{field} must be a valid user ID string')
    user = User.query.filter_by(id=user_id, institution_id=g.institution_id, is_active=True).first()
    if not user or user.role not in ('instructor', 'institution_admin'):
        raise ValueError(f'{field} must be an active instructor of this institution')
    return user


@institution_bp.route('/section-subjects', methods=['POST'])
@require_role('institution_admin')
def assign_subject():
    """Assign a subject + instructor to a section."""
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    for field in ('section_id', 'subject_id', 'instructor_id'):
        if not data.get(field):
            return jsonify({'error': f'{field} is required'}), 400

    section = _own_section(data['section_id'])
    subject = Subject.query.filter_by(
        id=data['subject_id'], institution_id=g.institution_id
    ).first_or_404()
    try:
        lead = _own_instructor(data['instructor_id'], 'instructor_id')
        _own_instructor(data.get('co_instructor_id'), 'co_instructor_id')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    existing = SectionSubject.query.filter_by(
        section_id=data['section_id'], subject_id=data['subject_id']
    ).first()
    if existing:
        return jsonify({
            'error': f'{subject.name} is already assigned to section {section.name}.',
            'section_subject_id': existing.id,
        }), 409

    ss = SectionSubject(
        institution_id=g.institution_id,
        section_id=data['section_id'],
        subject_id=data['subject_id'],
        instructor_id=data['instructor_id'],
        co_instructor_id=data.get('co_instructor_id'),
    )
    db.session.add(ss)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'assign_instructor', 'section', section.id,
                 f"Assigned {subject.name} to section {section.name} "
                 f"under {lead.full_name if lead else 'unknown'}")
    return jsonify({'section_subject': _ss_dict(ss, section, subject)}), 201


@institution_bp.route('/section-subjects/bulk', methods=['POST'])
@require_role('institution_admin')
def bulk_assign_subjects():
    """
    Grid assignment: assign one instructor to every (section, subject) combo
    that doesn't exist yet. Turns "40 subjects × 8 sections" from an afternoon
    of clicks into one request.

    Body: {section_ids: [...], subject_ids: [...], instructor_id: '...'}
    Existing (section, subject) pairs are skipped, not overwritten.
    """
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    section_ids = data.get('section_ids')
    subject_ids = data.get('subject_ids')
    if (
        not isinstance(section_ids, list)
        or not isinstance(subject_ids, list)
        or not section_ids
        or not subject_ids
        or not all(isinstance(x, str) and x.strip() for x in section_ids)
        or not all(isinstance(x, str) and x.strip() for x in subject_ids)
    ):
        return jsonify({'error': 'section_ids and subject_ids must be non-empty lists of ID strings'}), 400
    if len(section_ids) * len(subject_ids) > 1000:
        return jsonify({'error': 'That combination would create over 1000 rows — split it up'}), 400

    try:
        instructor = _own_instructor(data.get('instructor_id'), 'instructor_id')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    # Validate every section and subject in one query each.
    valid_sections = {s.id: s for s in Section.query.filter(
        Section.id.in_(section_ids), Section.institution_id == g.institution_id).all()}
    if len(valid_sections) != len(set(section_ids)):
        return jsonify({'error': 'One or more section_ids do not belong to your institution'}), 404

    valid_subjects = {s.id: s for s in Subject.query.filter(
        Subject.id.in_(subject_ids), Subject.institution_id == g.institution_id).all()}
    if len(valid_subjects) != len(set(subject_ids)):
        return jsonify({'error': 'One or more subject_ids do not belong to your institution'}), 404

    existing = {(ss.section_id, ss.subject_id) for ss in SectionSubject.query.filter(
        SectionSubject.section_id.in_(section_ids),
        SectionSubject.subject_id.in_(subject_ids),
        SectionSubject.institution_id == g.institution_id).all()}

    created_rows, skipped = [], 0
    for sec_id in set(section_ids):
        for sub_id in set(subject_ids):
            if (sec_id, sub_id) in existing:
                skipped += 1
                continue
            ss = SectionSubject(
                institution_id=g.institution_id,
                section_id=sec_id,
                subject_id=sub_id,
                instructor_id=instructor.id,
            )
            db.session.add(ss)
            created_rows.append((sec_id, sub_id))

    db.session.commit()
    if created_rows:
        _write_audit(g.user_id, g.institution_id, 'bulk_assign_subjects', 'section_subject',
                     None, f"Assigned {len(created_rows)} (section, subject) combos "
                           f"to {instructor.full_name} ({skipped} already existed)")

    return jsonify({
        'created':    len(created_rows),
        'skipped':    skipped,
        'instructor': instructor.full_name,
    }), 201


@institution_bp.route('/section-subjects/copy', methods=['POST'])
@require_role('institution_admin')
def copy_section_assignments():
    """
    Clone every subject assignment of a source section onto one or more target
    sections — the "copy from last semester's section" workflow. Existing
    (target, subject) pairs are skipped.

    Body: {source_section_id: '...', target_section_ids: [...]}
    """
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    source_id      = data.get('source_section_id')
    target_ids     = data.get('target_section_ids')
    if (
        not isinstance(source_id, str)
        or not source_id.strip()
        or not isinstance(target_ids, list)
        or not target_ids
        or not all(isinstance(x, str) and x.strip() for x in target_ids)
    ):
        return jsonify({'error': 'source_section_id and target_section_ids (list of IDs) are required'}), 400
    if source_id in target_ids:
        return jsonify({'error': 'target_section_ids must not include the source section'}), 400

    _own_section(source_id)
    targets = {s.id: s for s in Section.query.filter(
        Section.id.in_(target_ids), Section.institution_id == g.institution_id).all()}
    if len(targets) != len(set(target_ids)):
        return jsonify({'error': 'One or more target sections do not belong to your institution'}), 404

    source_ss = SectionSubject.query.filter_by(
        institution_id=g.institution_id, section_id=source_id).all()
    if not source_ss:
        return jsonify({'error': 'The source section has no subject assignments to copy'}), 400

    target_existing = {(ss.section_id, ss.subject_id) for ss in SectionSubject.query.filter(
        SectionSubject.section_id.in_(target_ids),
        SectionSubject.institution_id == g.institution_id).all()}

    created_rows, skipped = [], 0
    for tgt_id in targets:
        for ss in source_ss:
            if (tgt_id, ss.subject_id) in target_existing:
                skipped += 1
                continue
            db.session.add(SectionSubject(
                institution_id=g.institution_id,
                section_id=tgt_id,
                subject_id=ss.subject_id,
                instructor_id=ss.instructor_id,
                co_instructor_id=ss.co_instructor_id,
            ))
            created_rows.append((tgt_id, ss.subject_id))

    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'copy_section_assignments', 'section_subject',
                 source_id, f"Copied {len(created_rows)} assignments to {len(targets)} section(s) "
                            f"({skipped} already existed)")

    return jsonify({
        'created': len(created_rows),
        'skipped': skipped,
        'copied_subjects': len(source_ss),
        'targets': len(targets),
    }), 201


@institution_bp.route('/section-subjects', methods=['GET'])
@require_role('institution_admin')
def list_section_subjects():
    """
    All subject+instructor assignments for this institution.
    Filters: ?section_id=...&subject_id=...&instructor_id=...
    """
    q = SectionSubject.query.filter_by(institution_id=g.institution_id)
    for param, column in (('section_id',    SectionSubject.section_id),
                          ('subject_id',    SectionSubject.subject_id),
                          ('instructor_id', SectionSubject.instructor_id)):
        value = request.args.get(param)
        if value:
            q = q.filter(column == value)
    rows = q.order_by(SectionSubject.created_at.desc()).all()
    if not rows:
        return jsonify({'section_subjects': []}), 200

    sec_ids = {ss.section_id for ss in rows if ss.section_id}
    subj_ids = {ss.subject_id for ss in rows if ss.subject_id}
    user_ids = {ss.instructor_id for ss in rows if ss.instructor_id} | {ss.co_instructor_id for ss in rows if ss.co_instructor_id}

    sec_map = {s.id: s for s in Section.query.filter(Section.id.in_(sec_ids)).all()} if sec_ids else {}
    subj_map = {s.id: s for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()} if subj_ids else {}
    user_map = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    result = []
    for ss in rows:
        sec = sec_map.get(ss.section_id)
        sub = subj_map.get(ss.subject_id)
        lead = user_map.get(ss.instructor_id)
        co = user_map.get(ss.co_instructor_id)
        result.append({
            'id':                  ss.id,
            'section_id':          ss.section_id,
            'section_name':        sec.name if sec else None,
            'batch_id':            sec.batch_id if sec else None,
            'subject_id':          ss.subject_id,
            'subject_name':        sub.name if sub else None,
            'subject_code':        sub.code if sub else None,
            'instructor_id':       ss.instructor_id,
            'instructor_name':     lead.full_name if lead else None,
            'instructor_email':    lead.email if lead else None,
            'co_instructor_id':    ss.co_instructor_id,
            'co_instructor_name':  co.full_name if co else None,
            'co_instructor_email': co.email if co else None,
            'created_at':          ss.created_at.isoformat() if ss.created_at else None,
        })
    return jsonify({'section_subjects': result}), 200


@institution_bp.route('/sections/<section_id>/subjects', methods=['GET'])
@require_role('institution_admin')
def section_subjects(section_id):
    """Subjects taught in one section, with the assigned instructors."""
    section = _own_section(section_id)
    rows = SectionSubject.query.filter_by(
        institution_id=g.institution_id, section_id=section_id
    ).all()
    if not rows:
        return jsonify({'section_subjects': [], 'count': 0}), 200
    subj_ids = {ss.subject_id for ss in rows if ss.subject_id}
    user_ids = {ss.instructor_id for ss in rows if ss.instructor_id} | {ss.co_instructor_id for ss in rows if ss.co_instructor_id}
    subj_map = {s.id: s for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()} if subj_ids else {}
    user_map = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    out = []
    for ss in rows:
        sub = subj_map.get(ss.subject_id)
        lead = user_map.get(ss.instructor_id)
        co = user_map.get(ss.co_instructor_id) if ss.co_instructor_id else None
        out.append({
            'id':                  ss.id,
            'section_id':          ss.section_id,
            'section_name':        section.name,
            'batch_id':            section.batch_id,
            'subject_id':          ss.subject_id,
            'subject_name':        sub.name if sub else None,
            'subject_code':        sub.code if sub else None,
            'instructor_id':       ss.instructor_id,
            'instructor_name':     lead.full_name if lead else None,
            'instructor_email':    lead.email if lead else None,
            'co_instructor_id':    ss.co_instructor_id,
            'co_instructor_name':  co.full_name if co else None,
            'co_instructor_email': co.email if co else None,
            'created_at':          ss.created_at.isoformat() if ss.created_at else None,
        })
    return jsonify({'section_subjects': out, 'count': len(out)}), 200


@institution_bp.route('/section-subjects/<ss_id>', methods=['PATCH'])
@require_role('institution_admin')
def update_section_subject(ss_id):
    """
    Reassign an existing subject slot — typically swapping the instructor when
    someone leaves mid-semester. Pass co_instructor_id: null to clear it.
    """
    ss = SectionSubject.query.filter_by(
        id=ss_id, institution_id=g.institution_id
    ).first_or_404()
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    try:
        if 'instructor_id' in data:
            if not data['instructor_id']:
                return jsonify({'error': 'instructor_id cannot be empty'}), 400
            _own_instructor(data['instructor_id'], 'instructor_id')
        if 'co_instructor_id' in data and data['co_instructor_id']:
            _own_instructor(data['co_instructor_id'], 'co_instructor_id')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    before = _ss_dict(ss)
    for field in ('instructor_id', 'co_instructor_id'):
        if field in data:
            setattr(ss, field, data[field] or None)
    db.session.commit()

    after = _ss_dict(ss)
    if before['instructor_id'] != after['instructor_id']:
        _write_audit(g.user_id, g.institution_id, 'reassign_instructor', 'section',
                     ss.section_id,
                     f"{after['subject_name']} / section {after['section_name']}: "
                     f"{before['instructor_name']} → {after['instructor_name']}")
    return jsonify({'section_subject': after}), 200


@institution_bp.route('/section-subjects/<ss_id>', methods=['DELETE'])
@require_role('institution_admin')
def delete_section_subject(ss_id):
    """
    Remove a subject from a section. Refused while lab sessions reference it,
    so history is never orphaned — cancel or delete those first.
    """
    ss = SectionSubject.query.filter_by(
        id=ss_id, institution_id=g.institution_id
    ).first_or_404()
    info = _ss_dict(ss)

    sessions = LabSession.query.filter_by(section_subject_id=ss_id).count()
    if sessions:
        return jsonify({
            'error': f'Cannot remove: {sessions} lab session(s) are attached to this '
                     f'assignment. Cancel or delete them first.'
        }), 409

    db.session.delete(ss)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'unassign_instructor', 'section',
                 info['section_id'],
                 f"Removed {info['subject_name']} from section {info['section_name']}")
    return jsonify({'message': 'Assignment removed'}), 200


# ── Environment Profiles ───────────────────────────────────────────────────────

@institution_bp.route('/environments', methods=['GET'])
@require_role('institution_admin', 'instructor')
@require_institution
def list_environments():
    profiles = EnvironmentProfile.query.filter(
        (EnvironmentProfile.institution_id == g.institution_id) |
        (EnvironmentProfile.is_platform_default == True)
    ).order_by(EnvironmentProfile.created_at.desc()).all()
    return jsonify({
        'environments': [p.to_dict() for p in profiles],
        'runtime_supported': False,
        'notice': 'Custom profile requests are review records only. The current execution service uses its standard runtime and does not build or select custom images.',
    }), 200


@institution_bp.route('/environments', methods=['POST'])
@require_role('institution_admin')
@require_institution
def request_environment_profile():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    name = data.get('name')
    display_name = data.get('display_name')
    docker_image = data.get('docker_image')
    pip_packages = data.get('pip_packages', [])
    apt_packages = data.get('apt_packages', [])
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,39}', name):
        return jsonify({'error': 'name must be a 2–40 character lowercase slug using letters, numbers, and hyphens.'}), 400
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name.strip()) > 120:
        return jsonify({'error': 'display_name is required and must be at most 120 characters.'}), 400
    if not isinstance(docker_image, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,254}', docker_image):
        return jsonify({'error': 'docker_image must be a valid image reference string up to 255 characters.'}), 400
    package_pattern = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+=<>!:-]{0,79}')
    for field, values in (('pip_packages', pip_packages), ('apt_packages', apt_packages)):
        if not isinstance(values, list) or len(values) > 50 or any(
            not isinstance(value, str) or not package_pattern.fullmatch(value) for value in values
        ):
            return jsonify({'error': f'{field} must be a list of at most 50 simple package specifiers.'}), 400

    requested_key = f"tenant-{g.institution_id[:8]}-{name}"
    if EnvironmentProfile.query.filter_by(name=requested_key).first():
        return jsonify({'error': 'A profile with this name has already been requested by this institution.'}), 409
    profile = EnvironmentProfile(
        institution_id=g.institution_id, name=requested_key,
        display_name=display_name.strip(), docker_image=docker_image,
        is_platform_default=False, pip_packages=pip_packages, apt_packages=apt_packages,
        build_status='pending', created_by=g.user_id,
    )
    db.session.add(profile)
    db.session.commit()
    try:
        from app.notifications import notify_platform_admins
        inst = Institution.query.get(g.institution_id)
        notify_platform_admins(
            notif_type='environment',
            title=f'New Environment Request: {profile.display_name}',
            message=f'{inst.name if inst else "Institution"} requested custom image {profile.docker_image}.',
            commit=True,
        )
    except Exception:
        pass
    _write_audit(g.user_id, g.institution_id, 'request_environment_profile',
                 'environment_profile', profile.id,
                 f'Requested profile {profile.display_name}; no image build is available.')
    return jsonify({
        'message': 'Request submitted for platform review. Approval will not build or activate a custom image.',
        'profile': profile.to_dict(),
    }), 201


@institution_bp.route('/environments/<env_id>', methods=['DELETE'])
@require_role('institution_admin')
@require_institution
def cancel_environment_profile(env_id):
    profile = EnvironmentProfile.query.filter_by(
        id=env_id, institution_id=g.institution_id, is_platform_default=False
    ).first()
    if not profile:
        return jsonify({'error': 'Environment request not found.'}), 404
    if profile.build_status != 'pending':
        return jsonify({'error': 'Only pending environment requests can be cancelled.'}), 400
    display_name = profile.display_name
    db.session.delete(profile)
    db.session.commit()
    _write_audit(g.user_id, g.institution_id, 'cancel_environment_profile',
                 'environment_profile', env_id, f'Cancelled pending request {display_name}')
    return jsonify({'message': 'Environment request cancelled.'}), 200


# ── Institution Dashboard ───────────────────────────────────────────────────────

def _probe_system_status():
    """Probe each subsystem and report its real state.

    Nothing here is hardcoded to "Operational": a component that is switched off
    or unreachable reports 'Disabled' / 'Unavailable' so the admin can see it.
    """
    from flask import current_app
    from sqlalchemy import text

    checks = []

    # 1. Platform (this request is being served, so the API itself is up)
    checks.append({"name": "Platform Services", "status": "Operational", "healthy": True,
                   "detail": "API responding"})

    # 2. Database — run a trivial round-trip
    try:
        db.session.execute(text("SELECT 1"))
        checks.append({"name": "Database", "status": "Operational", "healthy": True,
                       "detail": "Connection OK"})
    except Exception as exc:
        db.session.rollback()
        checks.append({"name": "Database", "status": "Unavailable", "healthy": False,
                       "detail": str(exc)[:120]})

    # 3. Live session servers — only "operational" if LiveKit is configured
    lk_url = current_app.config.get('LIVEKIT_URL')
    lk_key = current_app.config.get('LIVEKIT_API_KEY')
    if lk_url and lk_key:
        checks.append({"name": "Live Session Servers", "status": "Configured", "healthy": True,
                       "detail": "LiveKit credentials present"})
    else:
        checks.append({"name": "Live Session Servers", "status": "Not configured", "healthy": False,
                       "detail": "Video conferencing not configured by platform admin"})

    # 4. Code execution — requires infrastructure and the live platform switch.
    from app.exec_engine.availability import execution_is_enabled
    if execution_is_enabled():
        import shutil
        docker_bin = current_app.config.get('DOCKER_BIN', 'docker')
        if shutil.which(docker_bin):
            healthy, status, detail = True, "Operational", f"{docker_bin} found"
        else:
            healthy, status, detail = False, "Unavailable", f"'{docker_bin}' binary not found"
        checks.append({"name": "Code Execution", "status": status, "healthy": healthy,
                       "detail": detail})
    else:
        checks.append({"name": "Code Execution", "status": "Disabled", "healthy": False,
                       "detail": "Code execution is disabled by platform administrator"})

    # 5. AI services — report which providers actually have keys
    providers = []
    if current_app.config.get('GROQ_API_KEY'):
        providers.append('Groq')
    if current_app.config.get('OPENROUTER_API_KEY'):
        providers.append('OpenRouter')
    if current_app.config.get('GEMINI_API_KEY'):
        providers.append('Gemini')
    if providers:
        checks.append({"name": "AI Services", "status": "Configured", "healthy": True,
                       "detail": " / ".join(providers)})
    else:
        checks.append({"name": "AI Services", "status": "Not configured", "healthy": False,
                       "detail": "No provider API key set"})

    return checks


@institution_bp.route('/dashboard', methods=['GET'])
@require_role('institution_admin')
def institution_dashboard():
    """
    Main executive dashboard endpoint for Institution Admins.
    Returns:
      - institution_name, plan
      - stats: students, instructors, batches, subjects, live_sessions, active_sessions
      - growth_chart: 6 months of student & instructor totals
      - session_activity: weekly breakdown (Mon-Sun) of scheduled, completed, live
      - system_status: operational health of core platform sub-systems
      - recent_activity: live audit log events with relative time
      - upcoming_sessions: scheduled/live sessions with subject, instructor & time
      - storage_usage: storage consumed and plan limit
    """
    iid = g.institution_id
    inst = Institution.query.get(iid)
    inst_name = inst.name if inst else "Institution"
    plan_name = (inst.plan or "free").lower() if inst else "free"

    dept_id = (request.args.get('department_id') or '').strip() or None
    all_departments = Department.query.filter_by(institution_id=iid).order_by(Department.name.asc()).all()
    if dept_id and not any(d.id == dept_id for d in all_departments):
        dept_id = None

    dept_ss_ids = None
    if dept_id:
        dept_subj_ids = [s.id for s in Subject.query.filter_by(institution_id=iid, department_id=dept_id).all()]
        dept_ss_ids = [
            ss.id for ss in SectionSubject.query.filter(
                SectionSubject.institution_id == iid,
                SectionSubject.subject_id.in_(dept_subj_ids)
            ).all()
        ] if dept_subj_ids else []

    # Core Stats (scoped to department_id when selected)
    stu_q = User.query.filter_by(institution_id=iid, role='student', is_active=True)
    ins_q = User.query.filter_by(institution_id=iid, role='instructor', is_active=True)
    bat_q = Batch.query.filter_by(institution_id=iid)
    sub_q = Subject.query.filter_by(institution_id=iid)
    if dept_id:
        stu_q = stu_q.filter_by(department_id=dept_id)
        ins_q = ins_q.filter_by(department_id=dept_id)
        bat_q = bat_q.filter_by(department_id=dept_id)
        sub_q = sub_q.filter_by(department_id=dept_id)

    total_students = stu_q.count()
    total_instructors = ins_q.count()
    total_batches = bat_q.count()
    total_subjects = sub_q.count()

    sess_base = LabSession.query.filter(LabSession.institution_id == iid)
    if dept_ss_ids is not None:
        sess_base = sess_base.filter(LabSession.section_subject_id.in_(dept_ss_ids)) if dept_ss_ids else sess_base.filter(False)

    live_sessions = sess_base.filter(LabSession.status.in_(['active', 'live'])).count()
    scheduled_sessions = sess_base.filter(LabSession.status == 'scheduled').count()
    active_sessions = live_sessions + scheduled_sessions

    # Growth Chart Data (Last 6 Months progression batched into one query, scoped to dept_id)
    now = datetime.utcnow()
    month_dates = []
    for offset in range(5, -1, -1):
        m_year = now.year
        m_month = now.month - offset
        while m_month <= 0:
            m_month += 12
            m_year -= 1
        month_dates.append((m_year, m_month))

    growth_q = db.session.query(User.role, User.created_at).filter(
        User.institution_id == iid,
        User.role.in_(['student', 'instructor']),
        User.is_active == True,
    )
    if dept_id:
        growth_q = growth_q.filter(User.department_id == dept_id)
    growth_rows = growth_q.all()

    growth_chart = []
    for y, m in month_dates:
        m_lbl = datetime(y, m, 1).strftime('%b')
        next_m = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
        m_studs = sum(1 for role, created_at in growth_rows if role == 'student' and created_at and created_at < next_m)
        m_insts = sum(1 for role, created_at in growth_rows if role == 'instructor' and created_at and created_at < next_m)
        growth_chart.append({
            "month": m_lbl,
            "students": m_studs,
            "instructors": m_insts,
        })

    # Session Activity (Rolling last 7 days, mutually exclusive buckets)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rolling_start = today_start - timedelta(days=6)
    rolling_end = today_start + timedelta(days=1)

    week_sessions = sess_base.filter(
        LabSession.scheduled_at >= rolling_start,
        LabSession.scheduled_at < rolling_end,
    ).all()

    day_buckets = []
    bucket_map = {}
    for offset in range(7):
        d_dt = rolling_start + timedelta(days=offset)
        key = d_dt.strftime('%Y-%m-%d')
        entry = {"day": d_dt.strftime('%a'), "date": key, "scheduled": 0, "completed": 0, "live": 0}
        day_buckets.append(entry)
        bucket_map[key] = entry

    for s in week_sessions:
        if s.scheduled_at:
            key = s.scheduled_at.strftime('%Y-%m-%d')
            if key in bucket_map:
                if s.status in ('ended', 'completed'):
                    bucket_map[key]["completed"] += 1
                elif s.status in ('active', 'live'):
                    bucket_map[key]["live"] += 1
                else:
                    bucket_map[key]["scheduled"] += 1

    session_activity = day_buckets

    # System Status — each row is actually probed, never assumed healthy.
    system_status = _probe_system_status()

    # Recent Activity from real AuditLog
    recent_logs = AuditLog.query.filter_by(institution_id=iid).order_by(AuditLog.created_at.desc()).limit(8).all()
    recent_activity = []
    now = datetime.utcnow()

    for log in recent_logs:
        diff = now - log.created_at if log.created_at else timedelta(seconds=0)
        seconds = int(diff.total_seconds())
        if seconds < 60:
            time_ago = "Just now"
        elif seconds < 3600:
            mins = max(1, seconds // 60)
            time_ago = f"{mins} min{'s' if mins > 1 else ''} ago"
        elif seconds < 86400:
            hours = seconds // 3600
            time_ago = f"{hours} hour{'s' if hours > 1 else ''} ago"
        else:
            days = seconds // 86400
            time_ago = f"{days} day{'s' if days > 1 else ''} ago"

        action = log.action or ""
        detail = log.detail or ""
        act_type = "system"
        title = "Activity logged"

        if "student" in action or "student" in detail.lower():
            title = "New student registered" if "create" in action or "enroll" in action else "Student updated"
            act_type = "student"
        elif "section_subject" in action or "assign_subject" in action:
            title = "Subject assigned to section"
            act_type = "subject"
        elif "instructor" in action or "instructor" in detail.lower():
            title = "Instructor assigned" if "assign" in action else ("New instructor added" if "create" in action else "Instructor updated")
            act_type = "instructor"
        elif "batch" in action:
            title = "Batch created" if "create" in action else "Batch updated"
            act_type = "batch"
        elif "subject" in action:
            title = "Subject created" if "create" in action else "Subject updated"
            act_type = "subject"
        elif "session" in action:
            title = "Session scheduled" if "create" in action or "schedule" in action else "Session updated"
            act_type = "session"
        else:
            title = action.replace("_", " ").title()

        recent_activity.append({
            "id": log.id,
            "title": title,
            "description": detail,
            "time_ago": time_ago,
            "type": act_type,
            "created_at": log.created_at.isoformat() if log.created_at else None
        })

    if not recent_activity:
        recent_activity = []

    now_utc = datetime.utcnow()
    joined_sessions = (
        db.session.query(
            LabSession,
            Subject.name.label('subject_name'),
            User.full_name.label('instructor_name')
        )
        .outerjoin(SectionSubject, SectionSubject.id == LabSession.section_subject_id)
        .outerjoin(Subject, Subject.id == SectionSubject.subject_id)
        .outerjoin(User, User.id == SectionSubject.instructor_id)
        .filter(
            LabSession.institution_id == iid,
            LabSession.status.in_(['scheduled', 'active']),
            or_(
                LabSession.status == 'active',
                LabSession.scheduled_at >= (now_utc - timedelta(hours=4))
            )
        )
        .order_by(LabSession.scheduled_at.asc())
        .limit(6)
        .all()
    )

    upcoming_sessions = [
        {
            "id": s.id,
            "title": s.title or (sub_name if sub_name else "Lab Session"),
            "subject_name": sub_name,
            "instructor_name": inst_name if inst_name else "Faculty",
            "scheduled_at": s.scheduled_at.isoformat() if s.scheduled_at else None,
            "status": s.status,
            "duration_minutes": s.duration_minutes or 90,
        }
        for s, sub_name, inst_name in joined_sessions
    ]

    start_of_month = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    students_this_month = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        User.is_active == True,
        User.created_at >= start_of_month
    ).count()
    instructors_this_month = User.query.filter(
        User.institution_id == iid,
        User.role == 'instructor',
        User.is_active == True,
        User.created_at >= start_of_month
    ).count()
    batches_this_month = Batch.query.filter(
        Batch.institution_id == iid,
        Batch.created_at >= start_of_month
    ).count()
    subjects_this_month = Subject.query.filter(
        Subject.institution_id == iid,
        Subject.created_at >= start_of_month
    ).count()

    def _dash_stat_growth(new_count, total):
        prev = total - new_count
        if prev > 0:
            pct = round((new_count / prev) * 100)
            return f"+{pct}%" if pct > 0 else "0%"
        elif new_count > 0:
            return "+100%"
        return "0%"

    def _dash_stat_delta(new_count, total, singular="record"):
        if total == 0:
            plural = f"{singular}es" if singular.endswith(("ch", "sh", "s", "x", "z")) else f"{singular}s"
            return f"No {plural} yet"
        if new_count > 0:
            return f"+{new_count} this month"
        return "0 this month"

    return jsonify({
        "institution_name": inst_name,
        "plan": plan_name,
        "departments": [{"id": d.id, "name": d.name, "code": d.code} for d in all_departments],
        "selected_department_id": dept_id,
        "stats": {
            "students": total_students,
            "students_growth": _dash_stat_growth(students_this_month, total_students),
            "students_delta": _dash_stat_delta(students_this_month, total_students, "student"),
            "instructors": total_instructors,
            "instructors_growth": _dash_stat_growth(instructors_this_month, total_instructors),
            "instructors_delta": _dash_stat_delta(instructors_this_month, total_instructors, "instructor"),
            "batches": total_batches,
            "batches_growth": _dash_stat_growth(batches_this_month, total_batches),
            "batches_delta": _dash_stat_delta(batches_this_month, total_batches, "batch"),
            "subjects": total_subjects,
            "subjects_growth": _dash_stat_growth(subjects_this_month, total_subjects),
            "subjects_delta": _dash_stat_delta(subjects_this_month, total_subjects, "subject"),
            "active_sessions": active_sessions,
            "live_sessions": live_sessions,
            "scheduled_sessions": scheduled_sessions,
        },
        "growth_chart": growth_chart,
        "session_activity": session_activity,
        "system_status": system_status,
        "recent_activity": recent_activity,
        "upcoming_sessions": upcoming_sessions,
        "storage_usage": _institution_storage_usage(inst),
    }), 200


def _institution_storage_usage(inst):
    """Real on-disk usage of the institution file area (uploads/) against the
    plan's storage quota. Quotas are platform-defined constants per tier."""
    import os

    plan_quotas = {'free': 5.0, 'starter': 25.0, 'pro': 50.0, 'enterprise': 500.0}
    total_gb = plan_quotas.get((inst.plan or 'free').lower(), 50.0)
    used_bytes = 0
    uploads_root = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        'uploads',
        str(inst.id),
    )
    if os.path.isdir(uploads_root):
        for root, _, files in os.walk(uploads_root):
            for f in files:
                try:
                    used_bytes += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    try:
        from app.models.document import InstitutionDocument
        doc_bytes = db.session.query(func.coalesce(func.sum(InstitutionDocument.file_size), 0)).filter(
            InstitutionDocument.institution_id == inst.id
        ).scalar() or 0
        used_bytes = max(used_bytes, int(doc_bytes))
    except Exception:
        pass
    used_gb = round(used_bytes / (1024 ** 3), 2)
    return {
        "used_gb": used_gb,
        "total_gb": total_gb,
        "percent": min(100, round((used_gb / total_gb) * 100)) if total_gb else 0,
    }





# ── Force Logout ───────────────────────────────────────────────────────────────

@institution_bp.route('/users/<user_id>/force-logout', methods=['POST'])
@require_role('institution_admin')
def force_logout_user(user_id):
    """
    Force-logout a user by setting force_logout_at to the current timestamp.
    The JWT middleware rejects any token whose iat is before force_logout_at,
    so all existing sessions are instantly invalidated.
    Also emits a SocketIO kick event to disconnect them from live sessions.
    """
    user = User.query.filter_by(
        id=user_id, institution_id=g.institution_id
    ).first_or_404()

    _apply_force_logout(user)
    db.session.commit()
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user_id)

    # Kick from any active SocketIO rooms
    from app.extensions import socketio
    socketio.emit('force_logout', {
        'reason': 'Logged out by administrator',
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"user_{user_id}")

    # Write audit log
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='force_logout',
        target_type='user',
        target_id=user_id,
        detail=f"Force-logged out {user.full_name} ({user.email})"
    )

    return jsonify({'message': f'{user.full_name} has been logged out'}), 200


# ── Audit Log ──────────────────────────────────────────────────────────────────

@institution_bp.route('/audit-log', methods=['GET'])
@require_role('institution_admin')
def get_audit_log():
    """
    View admin action history for this institution.

    Query params: ?limit=50&offset=0&action=force_logout&days=30&q=<text>
    Also accepts explicit date bounds: ?from=YYYY-MM-DD&to=YYYY-MM-DD (when given,
    they override `days`).
    Rows carry `actor_name`/`actor_email` resolved in one extra query — the raw
    actor_id is useless to a human reading the table.
    Query params: ?page=1&per_page=8&user_id=&module=&action=&severity=&days=30&from=&to=&q=<text>
    Returns rich audit records with user info, IP, severity, modules, plus distinct filter choices.
    """
    from app.models.academic import AuditLog
    iid = g.institution_id
    page = _int_arg('page', 1, lo=1)
    limit = _int_arg('per_page', _int_arg('limit', 8, lo=1, hi=500), lo=1, hi=500)
    offset_arg = request.args.get('offset')
    if offset_arg is not None and offset_arg != '':
        try:
            offset = max(0, int(offset_arg))
        except ValueError:
            offset = (page - 1) * limit
    else:
        offset = (page - 1) * limit

    user_id = (request.args.get('user_id') or '').strip()
    module = (request.args.get('module') or '').strip()
    action = (request.args.get('action') or '').strip()
    severity = (request.args.get('severity') or '').strip()
    search = (request.args.get('q') or request.args.get('search') or '').strip()

    query = AuditLog.query.filter_by(institution_id=iid)

    date_from = request.args.get('from')
    date_to = request.args.get('to')
    if date_from or date_to:
        if date_from:
            try:
                start = datetime.strptime(date_from[:10], '%Y-%m-%d')
                query = query.filter(AuditLog.created_at >= start)
            except ValueError:
                pass
        if date_to:
            try:
                end = datetime.strptime(date_to[:10], '%Y-%m-%d') + timedelta(days=1)
                query = query.filter(AuditLog.created_at < end)
            except ValueError:
                pass
        since = None
    else:
        days = _int_arg('days', 30, lo=1, hi=365)
        since = datetime.utcnow() - timedelta(days=days)
        query = query.filter(AuditLog.created_at >= since)

    if user_id and user_id != 'all':
        query = query.filter(AuditLog.actor_id == user_id)
    if module and module != 'all':
        query = query.filter(AuditLog.module.ilike(f"%{module}%"))
    if action and action != 'all':
        query = query.filter(AuditLog.action == action)
    if severity and severity != 'all':
        query = query.filter(AuditLog.severity == severity.lower())

    if search:
        matching_user_ids = [
            u.id for u in User.query.filter(
                User.institution_id == iid,
                or_(
                    User.full_name.ilike(f"%{search}%"),
                    User.email.ilike(f"%{search}%")
                )
            ).all()
        ]
        query = query.filter(
            or_(
                AuditLog.detail.ilike(f"%{search}%"),
                AuditLog.action.ilike(f"%{search}%"),
                AuditLog.module.ilike(f"%{search}%"),
                AuditLog.ip_address.ilike(f"%{search}%"),
                AuditLog.actor_id.in_(matching_user_ids) if matching_user_ids else False
            )
        )

    total = query.count()
    logs = (query.order_by(AuditLog.created_at.desc())
                 .offset(offset).limit(limit).all())

    # Filter dropdown choices: three DISTINCT scans over the whole audit
    # table per page load is wasteful when the answer barely changes minute
    # to minute. Cached per institution with a 60s TTL; ?refresh_filters=1
    # forces a rebuild (the page calls it after a write).
    import time as _time
    now_ts = _time.monotonic()
    cached = _AUDIT_FILTERS_CACHE.get(iid)
    if cached and cached[0] > now_ts and not request.args.get('refresh_filters'):
        filter_users, distinct_modules, distinct_actions = cached[1]
    else:
        distinct_actors = (
            db.session.query(AuditLog.actor_id)
            .filter(AuditLog.institution_id == iid)
            .distinct().all()
        )
        actor_ids = [a[0] for a in distinct_actors if a[0]]
        filter_users = [
            {'id': u.id, 'name': u.full_name, 'email': u.email, 'role': u.role}
            for u in User.query.filter(User.id.in_(actor_ids)).all()
        ] if actor_ids else []

        distinct_modules = [
            m[0] for m in db.session.query(AuditLog.module)
            .filter(AuditLog.institution_id == iid, AuditLog.module.isnot(None))
            .distinct().all()
        ]
        distinct_actions = [
            a[0] for a in db.session.query(AuditLog.action)
            .filter(AuditLog.institution_id == iid)
            .distinct().all()
        ]
        _AUDIT_FILTERS_CACHE[iid] = (
            now_ts + 60, (filter_users, distinct_modules, distinct_actions))

    total_pages = max(1, (total + limit - 1) // limit)

    return jsonify({
        'logs': [l.to_dict() for l in logs],
        'total': total,
        'page': page,
        'per_page': limit,
        'total_pages': total_pages,
        'filters': {
            'users': filter_users,
            'modules': distinct_modules or ['User Management', 'Sessions', 'Academic', 'Announcements', 'Settings', 'Billing & Plan', 'System'],
            'actions': distinct_actions,
            'severities': ['low', 'medium', 'high'],
        }
    }), 200


@institution_bp.route('/audit-log/stats', methods=['GET'])
@require_role('institution_admin')
def get_audit_log_stats():
    """
    Returns aggregated metrics and charts matching the executive mockup:
    - 4 KPI metrics: total events (+growth %), active users, modules touched, critical events
    - Daily activity timeline series
    - Events by module donut distribution
    - Recent critical events
    - Quick Insights (Most Active User, Most Common Action, Peak Activity Time, Top Module)
    """
    from app.models.academic import AuditLog
    iid = g.institution_id
    now = datetime.utcnow()

    date_from = request.args.get('from')
    date_to = request.args.get('to')
    if date_from and date_to:
        try:
            start_date = datetime.strptime(date_from[:10], '%Y-%m-%d')
            end_date = datetime.strptime(date_to[:10], '%Y-%m-%d') + timedelta(days=1)
        except ValueError:
            start_date = now - timedelta(days=30)
            end_date = now
    else:
        days = _int_arg('days', 30, lo=1, hi=365)
        start_date = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now

    query = AuditLog.query.filter(
        AuditLog.institution_id == iid,
        AuditLog.created_at >= start_date,
        AuditLog.created_at <= end_date
    )

    total_events = query.count()

    # Growth comparison with prior equivalent period
    period_duration = end_date - start_date
    prev_start = start_date - period_duration
    prev_events = AuditLog.query.filter(
        AuditLog.institution_id == iid,
        AuditLog.created_at >= prev_start,
        AuditLog.created_at < start_date
    ).count()

    if prev_events > 0:
        growth_pct = round(((total_events - prev_events) / prev_events) * 100, 1)
    else:
        growth_pct = 0.0

    # Distinct active actors
    active_users = db.session.query(AuditLog.actor_id).filter(
        AuditLog.institution_id == iid,
        AuditLog.created_at >= start_date,
        AuditLog.created_at <= end_date
    ).distinct().count()

    # Modules affected
    modules_count = db.session.query(AuditLog.module).filter(
        AuditLog.institution_id == iid,
        AuditLog.created_at >= start_date,
        AuditLog.created_at <= end_date,
        AuditLog.module.isnot(None)
    ).distinct().count()

    # Critical events count
    critical_events = query.filter(AuditLog.severity == 'high').count()

    all_logs = query.all()

    # Daily activity chart series
    daily_buckets = {}
    cur = start_date.date()
    while cur <= end_date.date():
        daily_buckets[cur.strftime('%Y-%m-%d')] = 0
        cur += timedelta(days=1)

    hour_counts = {h: 0 for h in range(24)}

    for l in all_logs:
        if l.created_at:
            ds = l.created_at.strftime('%Y-%m-%d')
            if ds in daily_buckets:
                daily_buckets[ds] += 1
            hour_counts[l.created_at.hour] += 1

    daily_series = [
        {
            'date': d,
            'label': datetime.strptime(d, '%Y-%m-%d').strftime('%d %b'),
            'count': count,
        }
        for d, count in sorted(daily_buckets.items())
    ]

    # Events by module breakdown
    module_colors = {
        'User Management': '#8b5cf6',
        'Sessions': '#3b82f6',
        'Academic': '#10b981',
        'Announcements': '#ec4899',
        'Settings': '#f59e0b',
        'Billing & Plan': '#06b6d4',
        'Analytics': '#6366f1',
        'System': '#64748b',
        'Others': '#94a3b8',
    }

    module_counts = {}
    for l in all_logs:
        mod = l.module or 'System'
        module_counts[mod] = module_counts.get(mod, 0) + 1

    by_module = []
    for mod, count in sorted(module_counts.items(), key=lambda x: x[1], reverse=True):
        by_module.append({
            'module': mod,
            'count': count,
            'percentage': round((count / total_events * 100), 1) if total_events > 0 else 0,
            'color': module_colors.get(mod, '#7c3aed'),
        })

    # Recent critical events for sidebar widget (scoped to active date range)
    recent_critical_raw = (
        query.filter(AuditLog.severity == 'high')
        .order_by(AuditLog.created_at.desc())
        .limit(5)
        .all()
    )
    recent_critical = [
        {
            'id': l.id,
            'title': l.detail or (l.action or 'event').replace('_', ' ').capitalize(),
            'action': l.action,
            'module': l.module or 'System',
            'ip_address': l.ip_address or '—',
            'timestamp': l.created_at.strftime('%d %b %Y, %I:%M %p') if l.created_at else '',
            'actor_id': l.actor_id,
            'actor_name': l.actor.full_name if l.actor else 'System',
            'severity': l.severity,
        }
        for l in recent_critical_raw
    ]

    # Quick Insights
    actor_counts = {}
    action_counts = {}
    for l in all_logs:
        if l.actor:
            actor_counts[l.actor.full_name] = actor_counts.get(l.actor.full_name, 0) + 1
        act = (l.action or 'action').replace('_', ' ').capitalize()
        action_counts[act] = action_counts.get(act, 0) + 1

    most_active_user = sorted(actor_counts.items(), key=lambda x: x[1], reverse=True)
    most_common_action = sorted(action_counts.items(), key=lambda x: x[1], reverse=True)

    if total_events > 0:
        peak_hour = max(hour_counts.items(), key=lambda x: x[1])[0]
        end_hour = (peak_hour + 2) % 24
        peak_start = f"{peak_hour % 12 or 12}:00 {'AM' if peak_hour < 12 else 'PM'}"
        peak_end = f"{end_hour % 12 or 12}:00 {'AM' if end_hour < 12 else 'PM'}"
        peak_time_window = f"{peak_start} – {peak_end}"
    else:
        peak_time_window = 'No activity in range'

    quick_insights = {
        'most_active_user': {
            'name': most_active_user[0][0] if most_active_user else 'No activity yet',
            'count': most_active_user[0][1] if most_active_user else 0,
        },
        'most_common_action': {
            'action': most_common_action[0][0] if most_common_action else 'No actions yet',
            'count': most_common_action[0][1] if most_common_action else 0,
        },
        'peak_activity_time': {'range': peak_time_window},
        'top_module': {
            'module': by_module[0]['module'] if by_module else 'None',
            'count': by_module[0]['count'] if by_module else 0,
        },
    }

    # Growth string for the KPI card — honest when there is no prior period.
    if prev_events > 0:
        growth_str = f"{'↑' if total_events >= prev_events else '↓'} {abs(growth_pct)}% from last month"
    else:
        growth_str = 'No previous-period data'

    # The dashboard shape the audit-log page consumes (flat keys above are
    # kept for backward compatibility with older callers).
    activity_overview = [
        {'date': d['date'], 'day': d['label'], 'count': d['count']}
        for d in daily_series
    ]
    module_palette = ['#7c3aed', '#2563eb', '#0d9488', '#ea580c', '#db2777', '#475569', '#9333ea', '#0891b2']
    events_by_module = [
        {
            'module': m['module'],
            'count': m['count'],
            'color': module_palette[i % len(module_palette)],
        }
        for i, m in enumerate(by_module)
    ]
    recent_critical_events = [
        {
            'id': r['id'],
            'title': r['title'],
            'actor': r['actor_name'],
            'actor_id': r.get('actor_id'),
            'created_at': r['timestamp'],
            'formatted_time': r['timestamp'],
            'module': r.get('module') or 'System',
            'action': r.get('action') or '',
            'ip_address': r.get('ip_address') or '—',
            'severity': r.get('severity') or 'high',
            'detail': r['title'],
        }
        for r in recent_critical
    ]
    kpis = {
        'total_events': total_events,
        'total_events_change': growth_str,
        'active_users': active_users,
        'active_users_subtitle': 'Performed actions',
        'modules_affected': modules_count,
        'modules_subtitle': 'Affected',
        'critical_events': critical_events,
        'critical_events_badge': 'Requires attention' if critical_events else 'All clear',
    }

    return jsonify({
        'kpis': kpis,
        'activity_overview': activity_overview,
        'events_by_module': events_by_module,
        'recent_critical_events': recent_critical_events,
        'total_events': total_events,
        'events_growth_pct': growth_pct,
        'active_users': active_users,
        'modules_affected': modules_count,
        'critical_events': critical_events,
        'activity_chart': {
            'daily': daily_series,
        },
        'by_module': by_module,
        'recent_critical': recent_critical,
        'quick_insights': quick_insights,
    }), 200


@institution_bp.route('/audit-log/export', methods=['GET'])
@require_role('institution_admin')
def export_audit_log():
    """
    CSV export of the audit log with enhanced columns.
    Query params: ?days=30&user_id=&module=&action=&severity=&q=<search>&from=&to=
    """
    from app.models.academic import AuditLog
    iid = g.institution_id
    user_id = (request.args.get('user_id') or '').strip()
    module = (request.args.get('module') or '').strip()
    action = (request.args.get('action') or '').strip()
    severity = (request.args.get('severity') or '').strip()
    search = (request.args.get('q') or request.args.get('search') or '').strip()

    query = AuditLog.query.filter_by(institution_id=iid)

    date_from = request.args.get('from')
    date_to = request.args.get('to')
    if date_from or date_to:
        if date_from:
            try:
                start = datetime.strptime(date_from[:10], '%Y-%m-%d')
                query = query.filter(AuditLog.created_at >= start)
            except ValueError:
                pass
        if date_to:
            try:
                end = datetime.strptime(date_to[:10], '%Y-%m-%d') + timedelta(days=1)
                query = query.filter(AuditLog.created_at < end)
            except ValueError:
                pass
        days = 30
    else:
        days = _int_arg('days', 30, lo=1, hi=365)
        since = datetime.utcnow() - timedelta(days=days)
        query = query.filter(AuditLog.created_at >= since)

    if user_id and user_id != 'all':
        query = query.filter(AuditLog.actor_id == user_id)
    if module and module != 'all':
        query = query.filter(AuditLog.module.ilike(f"%{module}%"))
    if action and action != 'all':
        query = query.filter(AuditLog.action == action)
    if severity and severity != 'all':
        query = query.filter(AuditLog.severity == severity.lower())

    if search:
        matching_user_ids = [
            u.id for u in User.query.filter(
                User.institution_id == iid,
                or_(
                    User.full_name.ilike(f"%{search}%"),
                    User.email.ilike(f"%{search}%")
                )
            ).all()
        ]
        query = query.filter(
            or_(
                AuditLog.detail.ilike(f"%{search}%"),
                AuditLog.action.ilike(f"%{search}%"),
                AuditLog.module.ilike(f"%{search}%"),
                AuditLog.ip_address.ilike(f"%{search}%"),
                AuditLog.actor_id.in_(matching_user_ids) if matching_user_ids else False
            )
        )

    logs = query.order_by(AuditLog.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Timestamp (UTC)', 'User Name', 'User Email', 'User Role',
                     'Action', 'Module', 'Severity', 'IP Address', 'Details', 'Target Type', 'Target ID'])

    def _csv_safe(v):
        s = '' if v is None else str(v)
        return ("'" + s) if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s

    for l in logs:
        writer.writerow([
            l.created_at.strftime('%Y-%m-%d %H:%M:%S') if l.created_at else '',
            _csv_safe(l.actor.full_name if l.actor else 'Deleted user'),
            _csv_safe(l.actor.email if l.actor else ''),
            _csv_safe(l.actor.role if l.actor else ''),
            _csv_safe(l.action),
            _csv_safe(l.module or 'System'),
            _csv_safe(l.severity or 'low'),
            _csv_safe(l.ip_address or ''),
            _csv_safe(l.detail or ''),
            _csv_safe(l.target_type or ''),
            _csv_safe(l.target_id or ''),
        ])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = (
        f'attachment; filename="audit_log_{iid[:8]}_{datetime.utcnow().strftime("%Y%m%d")}.csv"'
    )
    return response


def _apply_force_logout(user):
    """Set force_logout_at on a user, invalidating all tokens issued before now.
    Call db.session.commit() after — this helper does NOT commit so it can be
    batched with other mutations (e.g. bulk operations)."""
    user.force_logout_at = datetime.utcnow()


def _write_audit(actor_id, institution_id, action, target_type, target_id, detail='', *args, **kwargs):
    """Helper — write one audit log row. Delegates to the shared writer so all
    three institution blueprints share one implementation."""
    from app.institution.audit import write_audit
    write_audit(actor_id, institution_id, action, target_type, target_id, detail, *args, **kwargs)


# ── Per-Institution Analytics (Canonical Redesign) ───────────────────────────

@institution_bp.route('/analytics/overview', methods=['GET'])
@require_role('institution_admin')
def analytics_overview():
    """
    High-level institution analytics using canonical metric layer and Unified Risk Score.
    Includes real sessions, peak hours, active instructors, risk distribution,
    week-over-week deltas, previous period comparisons, and interval sparklines.
    """
    from collections import defaultdict
    from datetime import datetime, timedelta
    from flask import g, request, jsonify
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk, compute_cohort_risk_summary
    from app.analytics.config import get_analytics_config
    from app.models.analytics_snapshot import InstitutionDailyKPI, StudentMetricSnapshot
    from app.models.grading import Grade
    from app.models.academic import Department, Section, Batch, SectionStudent, SectionSubject
    from app.models.subject import Subject
    from app.models.session import LabSession
    from app.models.user import User
    from app.extensions import db
    from sqlalchemy import func

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    cfg = get_analytics_config(iid)

    from app.analytics.scope import resolve_institution_filters
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id') or request.args.get('dept')
    sec_id = request.args.get('section_id') or request.args.get('section')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    subj_id = request.args.get('subject_id') or request.args.get('subject')

    fscope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subj_id,
    )
    if fscope['year_date_min'] and fscope['year_date_max'] and not request.args.get('from'):
        date_from = fscope['year_date_min']
        date_to = fscope['year_date_max']
    elif fscope['is_archived_year'] and not request.args.get('from'):
        date_from = datetime.utcnow() - timedelta(days=3650)

    window_duration = date_to - date_from
    prev_date_to = date_from
    prev_date_from = date_from - window_duration

    # 1. Total active students matching intersected filters
    student_ids = list(fscope['student_ids'])
    all_students = User.query.filter(User.id.in_(student_ids)).all() if student_ids else []
    total_students = len(all_students)

    # Prior period students. There used to be a fallback that set the previous
    # count equal to the current one whenever it was zero, which guaranteed a
    # permanent "0% change" even on a brand-new institution.
    prev_students_count = sum(1 for s in all_students if s.created_at and s.created_at < date_from)
    students_delta = (
        round(((total_students - prev_students_count) / prev_students_count) * 100.0, 1)
        if prev_students_count > 0 else None
    )

    # 2. Sessions in window matching intersected filters
    session_q = LabSession.query.filter(LabSession.institution_id == iid)
    if fscope['is_filtered']:
        valid_ssids = list(fscope['section_subject_ids'])
        session_q = session_q.filter(LabSession.section_subject_id.in_(valid_ssids)) if valid_ssids else session_q.filter(LabSession.id == '__none__')

    total_sessions = session_q.filter(
        LabSession.scheduled_at >= date_from,
        LabSession.scheduled_at <= date_to,
    ).count()

    completed_sessions = session_q.filter(
        LabSession.status.in_(['ended', 'completed']),
        LabSession.scheduled_at >= date_from,
        LabSession.scheduled_at <= date_to,
    ).count()

    completion_rate_pct = round((completed_sessions / total_sessions * 100.0), 1) if total_sessions else None

    # Prior period sessions
    prev_total_sessions = session_q.filter(
        LabSession.scheduled_at >= prev_date_from,
        LabSession.scheduled_at < date_from,
    ).count()

    prev_completed_sessions = session_q.filter(
        LabSession.status.in_(['ended', 'completed']),
        LabSession.scheduled_at >= prev_date_from,
        LabSession.scheduled_at < date_from,
    ).count()

    prev_completion_rate_pct = (
        round((prev_completed_sessions / prev_total_sessions) * 100.0, 1) if prev_total_sessions else None
    )
    completion_delta = (
        round(completion_rate_pct - prev_completion_rate_pct, 1)
        if prev_completion_rate_pct is not None and completion_rate_pct is not None else None
    )
    sessions_delta = (
        round(((total_sessions - prev_total_sessions) / prev_total_sessions) * 100.0, 1)
        if prev_total_sessions else None
    )

    # 3. Active instructors in window
    active_ssids_query = session_q.filter(
        LabSession.scheduled_at >= date_from,
        LabSession.scheduled_at <= date_to,
    ).with_entities(LabSession.section_subject_id).distinct()
    active_ssids = [r[0] for r in active_ssids_query.all() if r[0]]

    active_instructors = db.session.query(
        func.count(func.distinct(SectionSubject.instructor_id))
    ).filter(
        SectionSubject.id.in_(active_ssids)
    ).scalar() or 0 if active_ssids else 0

    # Prior period instructors
    prev_ssids_query = session_q.filter(
        LabSession.scheduled_at >= prev_date_from,
        LabSession.scheduled_at < date_from,
    ).with_entities(LabSession.section_subject_id).distinct()
    prev_ssids = [r[0] for r in prev_ssids_query.all() if r[0]]

    prev_active_instructors = db.session.query(
        func.count(func.distinct(SectionSubject.instructor_id))
    ).filter(
        SectionSubject.id.in_(prev_ssids)
    ).scalar() or 0 if prev_ssids else 0

    instructors_delta = (
        round(((active_instructors - prev_active_instructors) / prev_active_instructors) * 100.0, 1)
        if prev_active_instructors > 0 else None
    )

    # 4. Campus Grades calculation
    grade_query = Grade.query.join(User, Grade.student_id == User.id)\
        .filter(User.institution_id == iid, Grade.final_grade.isnot(None),
                Grade.experiment_id.isnot(None))

    if student_ids:
        grade_query = grade_query.filter(Grade.student_id.in_(student_ids))
    else:
        grade_query = grade_query.filter(Grade.id == '__none__')
    if fscope['is_filtered']:
        exp_ids = list(fscope['experiment_ids'])
        sess_ids_scope = list(fscope.get('session_ids') or [])
        if sess_ids_scope:
            grade_query = grade_query.filter(
                db.or_(
                    Grade.session_id.in_(sess_ids_scope),
                    db.and_(Grade.session_id.is_(None), Grade.experiment_id.in_(exp_ids) if exp_ids else db.literal(False)),
                )
            )
        elif exp_ids:
            grade_query = grade_query.filter(Grade.experiment_id.in_(exp_ids))
        else:
            grade_query = grade_query.filter(Grade.id == '__none__')

    window_grades = grade_query.filter(
        Grade.created_at >= date_from,
        Grade.created_at <= date_to,
    ).all()

    window_scores = [float(g.final_grade) for g in window_grades if g.final_grade is not None]
    # No grades in the window => unmeasured (the UI shows an em dash), not 0/100.
    campus_avg_grade = round(sum(window_scores) / len(window_scores), 1) if window_scores else None

    prev_grades = grade_query.filter(
        Grade.created_at >= prev_date_from,
        Grade.created_at < date_from,
    ).all()
    prev_scores = [float(g.final_grade) for g in prev_grades if g.final_grade is not None]
    prev_campus_avg_grade = round(sum(prev_scores) / len(prev_scores), 1) if prev_scores else None
    grade_delta = (
        round(campus_avg_grade - prev_campus_avg_grade, 1)
        if prev_campus_avg_grade is not None and campus_avg_grade is not None else None
    )

    # 5. Unified Risk Score & At-Risk Students
    today_date = datetime.utcnow().date()
    cached_kpi = InstitutionDailyKPI.query.filter_by(
        institution_id=iid, snapshot_date=today_date
    ).first()

    if False and cached_kpi and cached_kpi.kpis and days == 30 and not (dept_id or sec_id or batch_id):
        kpi_data = cached_kpi.kpis
        at_risk_count = kpi_data.get('at_risk_count', 0)
        at_risk_pct = kpi_data.get('at_risk_pct', 0.0)
        bands = kpi_data.get('bands', {'critical': 0, 'high': 0, 'watch': 0, 'ok': 0})
        avg_risk_score = kpi_data.get('avg_risk_score')
        top_risk_drivers = kpi_data.get('top_risk_drivers', {})
    else:
        atomic_map = batch_student_atomic_metrics(
            student_ids=student_ids,
            institution_id=iid,
            window_start=date_from,
            window_end=date_to,
            min_sample_size=cfg.get('min_sample_size', 3),
            halflife_days=cfg.get('mastery_halflife_days', 30),
        )
        students_risk = []
        for sid in student_ids:
            m = atomic_map.get(sid, {})
            r = compute_student_risk(m, cfg)
            students_risk.append({'student_id': sid, 'risk': r})

        cohort_summary = compute_cohort_risk_summary(students_risk, cfg)
        at_risk_count = cohort_summary['at_risk_count']
        at_risk_pct = cohort_summary['at_risk_pct']
        bands = cohort_summary['bands']
        avg_risk_score = cohort_summary['avg_risk_score']
        top_risk_drivers = cohort_summary['top_risk_drivers']

    prev_week_date = today_date - timedelta(days=7)
    prev_kpi = InstitutionDailyKPI.query.filter_by(
        institution_id=iid, snapshot_date=prev_week_date
    ).first()

    # With no snapshot from a week ago, the previous value is unknown — not
    # equal to today's, which used to force a permanent 0 delta.
    prev_at_risk_count = None
    prev_avg_risk = None
    if prev_kpi and prev_kpi.kpis:
        p_data = prev_kpi.kpis
        prev_at_risk_count = p_data.get('at_risk_count')
        prev_avg_risk = p_data.get('avg_risk_score')

    at_risk_delta = (
        round(((at_risk_count - prev_at_risk_count) / prev_at_risk_count) * 100.0, 1)
        if isinstance(at_risk_count, (int, float))
        and isinstance(prev_at_risk_count, (int, float))
        and prev_at_risk_count > 0
        else None
    )
    avg_risk_delta = (
        round(avg_risk_score - prev_avg_risk, 1)
        if isinstance(avg_risk_score, (int, float)) and isinstance(prev_avg_risk, (int, float))
        else None
    )

    # 6. Real 7-interval Sparklines
    num_spark_points = 7
    interval_step = window_duration / num_spark_points
    spark_students = []
    spark_instructors = []
    spark_at_risk = []
    spark_grades = []
    spark_completion = []

    for idx in range(num_spark_points):
        t_start = date_from + idx * interval_step
        t_end = t_start + interval_step

        # Students count up to t_end
        c_stu = sum(1 for s in all_students if not s.created_at or s.created_at <= t_end)
        spark_students.append(c_stu)

        # Active instructors in interval
        int_sess = session_q.filter(
            LabSession.scheduled_at >= t_start,
            LabSession.scheduled_at <= t_end,
        ).all()
        int_ssids = [s.section_subject_id for s in int_sess if s.section_subject_id]
        if int_ssids:
            int_inst = db.session.query(
                func.count(func.distinct(SectionSubject.instructor_id))
            ).filter(SectionSubject.id.in_(int_ssids)).scalar() or 0
        else:
            int_inst = 0
        spark_instructors.append(int_inst)

        # At-risk
        spark_at_risk.append(at_risk_count)

        # Average grade in interval
        int_g = [float(g.final_grade) for g in window_grades if (g.graded_at or g.created_at) and t_start <= (g.graded_at or g.created_at) <= t_end]
        spark_grades.append(round(sum(int_g) / len(int_g), 1) if int_g else None)

        # Completion rate in interval
        int_done = sum(1 for s in int_sess if s.status == 'ended')
        interval_completion = (int_done / len(int_sess) * 100.0) if int_sess else None
        spark_completion.append(round(interval_completion, 1) if interval_completion is not None else None)

    # 7. Peak usage hours & 7-day x 6-hour-bucket activity matrix
    hour_rows = session_q.filter(
        LabSession.started_at.isnot(None),
        LabSession.started_at >= date_from,
        LabSession.started_at <= date_to,
    ).with_entities(LabSession.started_at).all()

    days_labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    buckets = [0, 4, 8, 12, 16, 20]
    day_bucket_counts = {d: {b: 0 for b in buckets} for d in days_labels}
    hour_counts = defaultdict(int)

    for r in hour_rows:
        if r.started_at:
            h = r.started_at.hour
            hour_counts[h] += 1
            d_name = days_labels[r.started_at.weekday()]
            matched_b = max([b for b in buckets if b <= h], default=0)
            day_bucket_counts[d_name][matched_b] += 1

    peak_hours = sorted(hour_counts.items(), key=lambda x: x[1], reverse=True)[:3]
    day_hour_matrix = [
        {
            'day': d,
            'day_index': idx,
            'buckets': [{'hour': b, 'count': day_bucket_counts[d][b]} for b in buckets],
        }
        for idx, d in enumerate(days_labels)
    ]

    wow_deltas = {
        'sessions_delta': sessions_delta,
        'students_delta': students_delta,
        'instructors_delta': instructors_delta,
        'at_risk_delta': at_risk_delta,
        'avg_risk_delta': avg_risk_delta,
        'grade_delta': grade_delta,
        'completion_delta': completion_delta,
    }

    previous_period = {
        'students': prev_students_count,
        'instructors': prev_active_instructors,
        'at_risk': prev_at_risk_count,
        'campus_avg_grade': prev_campus_avg_grade,
        'completion_rate_pct': prev_completion_rate_pct,
        'sessions': prev_total_sessions,
    }

    sparklines = {
        'students': spark_students,
        'instructors': spark_instructors,
        'at_risk': spark_at_risk,
        'grades': spark_grades,
        'completion': spark_completion,
    }

    return jsonify({
        'period_days': days,
        'date_from': date_from.strftime('%Y-%m-%d'),
        'date_to':   date_to.strftime('%Y-%m-%d'),
        'campus_avg_grade': campus_avg_grade,
        'sessions': {
            'total': total_sessions,
            'completed': completed_sessions,
            'completion_rate_pct': completion_rate_pct,
        },
        'students': {
            'total': total_students,
            'at_risk': at_risk_count,
            'at_risk_pct': at_risk_pct,
            'bands': bands,
            'avg_risk_score': avg_risk_score,
        },
        'top_risk_drivers': top_risk_drivers,
        'wow_deltas': wow_deltas,
        'previous_period': previous_period,
        'sparklines': sparklines,
        'instructors': {
            'active_this_period': active_instructors,
            'total': User.query.filter_by(institution_id=iid, role='instructor', is_active=True).count(),
        },
        'peak_hours': [{'hour': h, 'session_count': c} for h, c in peak_hours],
        'day_hour_matrix': day_hour_matrix,
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/students-at-risk', methods=['GET'])
@require_role('institution_admin')
def students_at_risk():
    """
    Unified Student Risk Score ranking (0–100).
    Returns per-component breakdown, primary_reason, risk band, and trend.
    """
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.analytics.config import get_analytics_config
    from app.models.analytics_snapshot import StudentMetricSnapshot

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    cfg = get_analytics_config(iid)
    bands_cfg = cfg.get('risk_bands', {})
    default_threshold = float(bands_cfg.get('watch', 35.0))

    try:
        threshold = float(request.args.get('threshold', default_threshold))
    except (TypeError, ValueError):
        return jsonify({'error': 'threshold must be a number'}), 400
    band_filter = request.args.get('band')  # 'critical', 'high', 'watch', etc.
    section_id = request.args.get('section_id')
    department_id = request.args.get('department_id')

    # Filter target students
    q = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        User.is_active == True,
    )
    if department_id:
        q = q.filter(User.department_id == department_id)

    students = q.all()
    if section_id:
        enrolled_ids = {
            r[0] for r in db.session.query(SectionStudent.student_id).filter_by(section_id=section_id).all()
        }
        students = [s for s in students if s.id in enrolled_ids]

    student_map = {s.id: s for s in students}
    student_ids = list(student_map.keys())

    if not student_ids:
        return jsonify({
            'at_risk_students': [],
            'threshold': threshold,
            'total_evaluated': 0,
            'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d')},
        }), 200

    # 1. Fetch previous snapshots for trend arrows
    prev_date = datetime.utcnow().date() - timedelta(days=7)
    prev_snaps = StudentMetricSnapshot.query.filter(
        StudentMetricSnapshot.institution_id == iid,
        StudentMetricSnapshot.snapshot_date <= prev_date,
        StudentMetricSnapshot.student_id.in_(student_ids),
    ).order_by(StudentMetricSnapshot.snapshot_date.desc()).all()

    prev_risk_map = {}
    for ps in prev_snaps:
        if ps.student_id not in prev_risk_map and isinstance(ps.metrics, dict):
            prev_risk_map[ps.student_id] = float(ps.metrics.get('risk', {}).get('risk_score', 0.0))

    # 2. Canonical batch metric loading
    atomic_metrics = batch_student_atomic_metrics(
        student_ids=student_ids,
        institution_id=iid,
        window_start=date_from,
        window_end=date_to,
        min_sample_size=cfg.get('min_sample_size', 3),
        halflife_days=cfg.get('mastery_halflife_days', 30),
    )

    results = []
    for sid in student_ids:
        m = atomic_metrics.get(sid, {})
        u = student_map[sid]
        prev_r = prev_risk_map.get(sid)
        risk_info = compute_student_risk(m, cfg, previous_risk=prev_r)

        score = risk_info['risk_score']
        band = risk_info['risk_band']

        # Apply threshold or band filter
        if band_filter and band_filter.lower() != 'all':
            if band.lower() != band_filter.lower():
                continue
        elif score is None or score < threshold:
            continue

        results.append({
            'student_id': sid,
            'full_name': u.full_name,
            'email': u.email,
            'roll_number': u.roll_number,
            'risk_score': score,
            'risk_band': band,
            'is_at_risk': risk_info['is_at_risk'],
            'primary_reason': risk_info['primary_reason'],
            'primary_component': risk_info['primary_component'],
            'trend_arrow': risk_info['trend_arrow'],
            'risk_delta': risk_info['risk_delta'],
            'components': risk_info['components'],
            'risk_contributions': risk_info['risk_contributions'],
            'sample_size': m.get('mastery_avg', {}).get('sample_size', 0),
            'is_sufficient': m.get('mastery_avg', {}).get('is_sufficient', False),
        })

    # Sort descending by risk score (most critical first)
    results.sort(key=lambda x: x['risk_score'], reverse=True)

    return jsonify({
        'at_risk_students': results,
        'threshold': threshold,
        'total_evaluated': len(student_ids),
        'risk_bands_config': bands_cfg,
        'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/section-comparison', methods=['GET'])
@require_role('institution_admin')
def section_comparison():
    """
    Multi-dimensional section performance benchmark.
    Includes grades, attendance, focus, risk distribution, and z-scores vs campus baseline.
    """
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.analytics.benchmark import compute_cohort_benchmarks
    from app.analytics.config import get_analytics_config

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    cfg = get_analytics_config(iid)

    sec_q = Section.query.filter_by(institution_id=iid)
    b_ay = request.args.get('academic_year_id')
    b_batch = request.args.get('batch_id')
    b_dept = request.args.get('department_id')
    sec_filter = request.args.get('section_id') or request.args.get('section')
    subj_filter = request.args.get('subject_id') or request.args.get('subject')
    if b_batch and b_batch != 'all':
        sec_q = sec_q.filter(Section.batch_id == b_batch)
    elif b_ay and b_ay != 'all':
        ay_batch_ids = [b.id for b in Batch.query.filter_by(institution_id=iid, year_id=b_ay).all()]
        sec_q = sec_q.filter(Section.batch_id.in_(ay_batch_ids)) if ay_batch_ids else sec_q.filter(db.literal(False))
    if b_dept and b_dept != 'all':
        dept_batch_ids = [b.id for b in Batch.query.filter_by(institution_id=iid, department_id=b_dept).all()]
        if dept_batch_ids:
            sec_q = sec_q.filter(Section.batch_id.in_(dept_batch_ids))
    if sec_filter and sec_filter != 'all':
        sec_q = sec_q.filter(Section.id == sec_filter)
    if subj_filter and subj_filter != 'all':
        from app.models.academic import SectionSubject as _SC_SS
        subj_sec_ids = [
            r[0] for r in db.session.query(_SC_SS.section_id).filter(
                _SC_SS.institution_id == iid,
                _SC_SS.subject_id == subj_filter,
            ).distinct().all()
        ]
        sec_q = sec_q.filter(Section.id.in_(subj_sec_ids)) if subj_sec_ids else sec_q.filter(db.literal(False))
    sections = sec_q.all()
    if not sections:
        return jsonify({'sections': [], 'baselines': {}}), 200

    # Get all students and section memberships
    memberships = SectionStudent.query.filter(
        SectionStudent.section_id.in_([s.id for s in sections])
    ).all()
    sec_student_map = defaultdict(list)
    all_sids = set()
    for m in memberships:
        sec_student_map[m.section_id].append(m.student_id)
        all_sids.add(m.student_id)

    # Batch compute metrics for all students across all sections
    atomic_map = batch_student_atomic_metrics(
        student_ids=list(all_sids),
        institution_id=iid,
        window_start=date_from,
        window_end=date_to,
        min_sample_size=cfg.get('min_sample_size', 3),
        halflife_days=cfg.get('mastery_halflife_days', 30),
    )

    student_risk_map = {}
    for sid in all_sids:
        student_risk_map[sid] = compute_student_risk(atomic_map.get(sid, {}), cfg)

    section_entities = []
    for sec in sections:
        sids = sec_student_map.get(sec.id, [])
        enrolled_count = len(sids)

        if not sids:
            # A section with no students has no metrics. Emitting zeros (and a
            # hardcoded focus of 50) dragged every campus baseline down with it
            # and drew an empty bar next to real ones.
            section_entities.append({
                'section_id': sec.id,
                'section_name': sec.name,
                'enrolled': 0,
                'avg_grade': None,
                'attendance_rate': None,
                'focus_avg': None,
                'risk_score': None,
                'at_risk_count': 0,
                'sample_size': 0,
                'is_sufficient': False,
                'has_data': False,
            })
            continue

        sec_grades = [atomic_map[sid]['grade_avg']['value'] for sid in sids if atomic_map.get(sid, {}).get('grade_avg', {}).get('value') is not None]
        sec_atts = [atomic_map[sid]['attendance_rate']['value'] for sid in sids if atomic_map.get(sid, {}).get('attendance_rate', {}).get('value') is not None]
        sec_focus = [atomic_map[sid]['focus_avg']['value'] for sid in sids if atomic_map.get(sid, {}).get('focus_avg', {}).get('value') is not None]
        sec_risks = [
            student_risk_map[sid]['risk_score'] for sid in sids
            if sid in student_risk_map and isinstance(student_risk_map[sid].get('risk_score'), (int, float))
        ]
        crit_high_count = sum(1 for sid in sids if student_risk_map.get(sid, {}).get('is_at_risk'))

        avg_g = round(sum(sec_grades) / len(sec_grades), 1) if sec_grades else None
        avg_a = round(sum(sec_atts) / len(sec_atts), 1) if sec_atts else None
        avg_f = round(sum(sec_focus) / len(sec_focus), 1) if sec_focus else None
        avg_r = round(sum(sec_risks) / len(sec_risks), 1) if sec_risks else None

        section_entities.append({
            'section_id': sec.id,
            'section_name': sec.name,
            'enrolled': enrolled_count,
            'avg_grade': avg_g,
            'attendance_rate': avg_a,
            'focus_avg': avg_f,
            'risk_score': avg_r,
            'at_risk_count': crit_high_count,
            'sample_size': enrolled_count,
            'is_sufficient': enrolled_count >= cfg.get('min_sample_size', 3),
        })

    # Benchmark sections against campus baseline
    benchmark_result = compute_cohort_benchmarks(
        section_entities,
        metric_keys=['avg_grade', 'attendance_rate', 'focus_avg', 'risk_score']
    )

    enriched_sections = benchmark_result['entities']
    enriched_sections.sort(key=lambda x: (x.get('avg_grade') or 0), reverse=True)

    return jsonify({
        'sections': enriched_sections,
        'baselines': benchmark_result['baselines'],
        'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


# ── New Redesigned Analytics Endpoints ────────────────────────────────────────

@institution_bp.route('/analytics/risk/overview', methods=['GET'])
@require_role('institution_admin')
def risk_overview():
    """
    Campus-wide risk heatmap and distribution summary.
    Returns counts per band, top 10 critical students, and campus risk drivers.
    """
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk, compute_cohort_risk_summary
    from app.analytics.config import get_analytics_config
    from app.models.academic import Department, Section, SectionStudent
    from app.models.analytics_snapshot import InstitutionDailyKPI, StudentMetricSnapshot

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    cfg = get_analytics_config(iid)
    from app.analytics.scope import resolve_institution_filters
    ay_filter = request.args.get('academic_year_id') or request.args.get('year_id')
    sec_filter = request.args.get('section_id') or request.args.get('section')
    dept_filter = request.args.get('department_id') or request.args.get('dept')
    batch_filter = request.args.get('batch_id') or request.args.get('batch')
    sec_filter = request.args.get('section_id') or request.args.get('section')
    subj_filter = request.args.get('subject_id') or request.args.get('subject')

    rscope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_filter,
        department_id=dept_filter,
        batch_id=batch_filter,
        section_id=sec_filter,
        subject_id=subj_filter,
    )
    if rscope['is_archived_year'] and not request.args.get('from'):
        date_from = datetime.utcnow() - timedelta(days=3650)

    scoped_sids = list(rscope['student_ids'])
    students = User.query.filter(User.id.in_(scoped_sids)).all() if scoped_sids else []
    student_map = {s.id: s for s in students}
    student_ids = list(student_map.keys())

    if not student_ids:
        return jsonify({
            'summary': {
                'total_students': 0,
                'at_risk_count': 0,
                'at_risk_pct': 0.0,
                'avg_risk_score': 0.0,
                'bands': {'critical': 0, 'high': 0, 'watch': 0, 'ok': 0},
                'band_percentages': {'critical': 0.0, 'high': 0.0, 'watch': 0.0, 'ok': 0.0},
                'band_deltas': {'critical': 0.0, 'high': 0.0, 'watch': 0.0, 'ok': 0.0},
                'top_risk_drivers': {},
            },
            'top_critical_students': [],
            'students': [],
            'by_department': [],
            'trend_daily': [],
            'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
            'generated_at': datetime.utcnow().isoformat(),
        }), 200

    atomic_map = batch_student_atomic_metrics(
        student_ids=student_ids,
        institution_id=iid,
        window_start=date_from,
        window_end=date_to,
        min_sample_size=cfg.get('min_sample_size', 3),
        halflife_days=cfg.get('mastery_halflife_days', 30),
    )

    cohort_list = []
    for sid in student_ids:
        r = compute_student_risk(atomic_map.get(sid, {}), cfg)
        cohort_list.append({
            'student_id': sid,
            'risk': r,
            'user': student_map[sid],
            'atomic': atomic_map.get(sid, {}),
        })

    summary = compute_cohort_risk_summary(
        [{'risk': c['risk']} for c in cohort_list],
        cfg
    )

    # Calculate band deltas from previous period snapshots if available
    prev_kpi = InstitutionDailyKPI.query.filter(
        InstitutionDailyKPI.institution_id == iid,
        InstitutionDailyKPI.snapshot_date <= (date_from.date() - timedelta(days=1))
    ).order_by(InstitutionDailyKPI.snapshot_date.desc()).first()

    band_deltas = {'critical': 0.0, 'high': 0.0, 'watch': 0.0, 'ok': 0.0}
    risk_delta = 0.0
    if prev_kpi and isinstance(prev_kpi.kpis, dict):
        prev_bands = prev_kpi.kpis.get('bands', {})
        if prev_bands:
            for b_name in ('critical', 'high', 'watch', 'ok'):
                p_cnt = prev_bands.get(b_name, 0)
                c_cnt = summary['bands'].get(b_name, 0)
                diff = c_cnt - p_cnt
                band_deltas[b_name] = round((diff / max(1, p_cnt)) * 100.0, 1) if p_cnt else 0.0
        p_avg = prev_kpi.kpis.get('avg_risk_score')
        if p_avg is not None:
            risk_delta = round(summary['avg_risk_score'] - float(p_avg), 1)

    summary['band_deltas'] = band_deltas
    summary['risk_delta'] = risk_delta

    # Mapping Section & Department info
    sec_links = SectionStudent.query.filter(SectionStudent.student_id.in_(student_ids)).all()
    sec_ids = {sl.section_id for sl in sec_links}
    sections = {s.id: s for s in Section.query.filter(Section.id.in_(sec_ids)).all()} if sec_ids else {}
    student_section_map = {}
    for sl in sec_links:
        s = sections.get(sl.section_id)
        if s:
            student_section_map[sl.student_id] = s.name

    all_depts = Department.query.filter_by(institution_id=iid).all()
    dept_map = {d.id: d for d in all_depts}

    # Department Risk Breakdown
    by_department = []
    for d in all_depts:
        d_students = [c for c in cohort_list if c['user'].department_id == d.id]
        if not d_students:
            continue
        d_total = len(d_students)
        d_bands = {'critical': 0, 'high': 0, 'watch': 0, 'ok': 0, 'unmeasured': 0}
        d_measured_scores = []
        for ds in d_students:
            r_val = ds['risk'].get('risk_score')
            if not isinstance(r_val, (int, float)):
                d_bands['unmeasured'] += 1
                continue
            band = ds['risk']['risk_band']
            d_bands[band] = d_bands.get(band, 0) + 1
            d_measured_scores.append(float(r_val))

        d_assessed = len(d_measured_scores)
        d_unmeasured = d_bands['unmeasured']
        d_avg_risk = round(sum(d_measured_scores) / d_assessed, 1) if d_assessed else None
        by_department.append({
            'department_id': d.id,
            'name': d.name,
            'code': d.code or d.name[:4].upper(),
            'avg_risk': d_avg_risk,
            'total_students': d_total,
            'assessed_students': d_assessed,
            'unmeasured_students': d_unmeasured,
            'bands': d_bands,
            'band_percentages': {
                k: round((v / d_total) * 100.0, 1) for k, v in d_bands.items()
            },
        })
    by_department.sort(key=lambda x: (x['avg_risk'] is not None, x['avg_risk'] or 0.0), reverse=True)

    # Daily risk trend points from snapshots or daily KPIs
    daily_kpis = InstitutionDailyKPI.query.filter(
        InstitutionDailyKPI.institution_id == iid,
        InstitutionDailyKPI.snapshot_date >= date_from.date(),
        InstitutionDailyKPI.snapshot_date <= date_to.date(),
    ).order_by(InstitutionDailyKPI.snapshot_date.asc()).all()

    trend_daily = []
    if daily_kpis:
        for dk in daily_kpis:
            k_data = dk.kpis if isinstance(dk.kpis, dict) else {}
            b_data = k_data.get('bands', {})
            d_label = dk.snapshot_date.strftime('%b %d')
            trend_daily.append({
                'date': d_label,
                'avg_risk': float(k_data.get('avg_risk_score', summary['avg_risk_score'])),
                'critical': int(b_data.get('critical', 0)),
                'high': int(b_data.get('high', 0)),
                'watch': int(b_data.get('watch', 0)),
                'ok': int(b_data.get('ok', 0)),
            })
    else:
        # Fallback from snapshot dates
        date_cursor = date_from.date()
        while date_cursor <= date_to.date():
            trend_daily.append({
                'date': date_cursor.strftime('%b %d'),
                'avg_risk': summary['avg_risk_score'],
                'critical': summary['bands']['critical'],
                'high': summary['bands']['high'],
                'watch': summary['bands']['watch'],
                'ok': summary['bands']['ok'],
            })
            date_cursor += timedelta(days=max(1, days // 7))

    # Detailed Student Early Warning Roster
    all_critical_high = [c for c in cohort_list if c['risk']['risk_band'] in ('critical', 'high', 'watch')]
    all_critical_high.sort(key=lambda x: (x['risk'].get('risk_score') is not None, x['risk'].get('risk_score') or 0.0), reverse=True)

    def _format_student_row(c):
        u = c['user']
        r = c['risk']
        comps = r.get('components', {})
        recency = float(c['atomic'].get('submission_recency_days', {}).get('value') or 5.0)
        if recency <= 1:
            last_active = 'Today' if recency == 0 else '1 day ago'
        elif recency <= 30:
            last_active = f'{int(recency)} days ago'
        else:
            last_active = f'{int(recency // 7)} weeks ago'

        d_obj = dept_map.get(u.department_id)
        sec_name = student_section_map.get(u.id, 'Unassigned')

        return {
            'student_id': u.id,
            'full_name': u.full_name,
            'email': u.email,
            'roll_number': u.roll_number or '—',
            'section_name': sec_name,
            'department_name': d_obj.name if d_obj else 'General',
            'risk_score': r['risk_score'],
            'risk_band': r['risk_band'],
            'primary_reason': r['primary_reason'],
            # Component values may be None when a student lacks data
            'mastery': round(float(comps['mastery']), 1) if comps.get('mastery') is not None else None,
            'grade_avg': round(float(comps['grade']), 1) if comps.get('grade') is not None else None,
            'attendance': round(float(comps['attendance']), 1) if comps.get('attendance') is not None else None,
            'engagement': round(float(comps['focus']), 1) if comps.get('focus') is not None else None,
            'consistency': round(float(comps['consistency']), 1) if comps.get('consistency') is not None else None,
            'last_active': last_active,
            'trend_arrow': r.get('trend_arrow', 'stable'),
            'components': comps,
            'risk_contributions': r.get('risk_contributions', {}),
        }

    formatted_students = [_format_student_row(c) for c in all_critical_high]

    return jsonify({
        'summary': summary,
        'top_critical_students': formatted_students[:10],
        'students': formatted_students,
        'by_department': by_department,
        'trend_daily': trend_daily,
        'risk_bands_config': cfg.get('risk_bands', {}),
        'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/risk/trends', methods=['GET'])
@require_role('institution_admin')
def risk_trends():
    """
    Predictive risk slope: highlights students whose risk score is escalating fastest
    over snapshot history (early warning before critical failure).
    """
    from app.models.analytics_snapshot import StudentMetricSnapshot

    iid = g.institution_id
    try:
        days = max(1, min(365, int(request.args.get('days', 14) or 14)))
    except (TypeError, ValueError):
        days = 14
    try:
        limit = max(1, min(200, int(request.args.get('limit', 20) or 20)))
    except (TypeError, ValueError):
        limit = 20
    since_date = datetime.utcnow().date() - timedelta(days=days)

    snapshots = StudentMetricSnapshot.query.filter(
        StudentMetricSnapshot.institution_id == iid,
        StudentMetricSnapshot.snapshot_date >= since_date,
        StudentMetricSnapshot.section_subject_id.is_(None),
    ).order_by(StudentMetricSnapshot.snapshot_date.asc()).all()

    student_history = defaultdict(list)
    for s in snapshots:
        if isinstance(s.metrics, dict) and 'risk' in s.metrics:
            score = float(s.metrics['risk'].get('risk_score', 0.0))
            student_history[s.student_id].append({
                'date': s.snapshot_date.isoformat(),
                'risk_score': score,
            })

    rising_students = []
    student_ids = list(student_history.keys())
    users = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()} if student_ids else {}

    for sid, hist in student_history.items():
        if len(hist) < 2:
            continue
        first_score = hist[0]['risk_score']
        last_score = hist[-1]['risk_score']
        risk_increase = round(last_score - first_score, 1)

        # Focus on students with positive risk trajectory
        if risk_increase > 0:
            u = users.get(sid)
            rising_students.append({
                'student_id': sid,
                'full_name': u.full_name if u else sid,
                'email': u.email if u else None,
                'roll_number': u.roll_number if u else None,
                'start_risk': first_score,
                'current_risk': last_score,
                'risk_increase': risk_increase,
                'snapshots_count': len(hist),
                'history': hist[-7:],  # last 7 points for sparkline
            })

    rising_students.sort(key=lambda x: x['risk_increase'], reverse=True)

    return jsonify({
        'rising_risk_students': rising_students[:limit],
        'lookback_days': days,
        'total_analyzed': len(student_history),
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/funnel', methods=['GET'])
@require_role('institution_admin')
def analytics_funnel():
    """
    Cohort conversion funnel: enrolled -> active -> submitting -> passing -> mastered.
    Monotonically non-increasing stage verification and drop-off analysis.
    """
    from flask import g, request, jsonify
    from app.analytics.metrics import resolve_window
    from app.analytics.funnel import compute_student_funnel

    date_from, date_to, _ = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    from app.analytics.config import get_analytics_config
    cfg = get_analytics_config(g.institution_id)
    academic_year_id = request.args.get('academic_year_id') or request.args.get('year_id')
    section_id = request.args.get('section_id')
    department_id = request.args.get('department_id') or request.args.get('dept')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    section_subject_id = request.args.get('section_subject_id')
    try:
        raw_pg = request.args.get('pass_grade')
        pass_grade = float(raw_pg) if raw_pg is not None else float(cfg.get('pass_threshold', 50.0))
        mastery_th = float(request.args.get('mastery_threshold', 75.0))
    except (TypeError, ValueError):
        return jsonify({'error': 'pass_grade and mastery_threshold must be numbers'}), 400

    funnel_data = compute_student_funnel(
        institution_id=g.institution_id,
        window_start=date_from,
        window_end=date_to,
        section_id=section_id,
        department_id=department_id,
        batch_id=batch_id,
        academic_year_id=academic_year_id,
        section_subject_id=section_subject_id,
        pass_grade_threshold=pass_grade,
        mastery_threshold=mastery_th,
    )

    funnel_data['period'] = {
        'from': date_from.strftime('%Y-%m-%d'),
        'to': date_to.strftime('%Y-%m-%d')
    }
    funnel_data['generated_at'] = datetime.utcnow().isoformat()
    return jsonify(funnel_data), 200


@institution_bp.route('/analytics/benchmark', methods=['GET'])
@require_role('institution_admin')
def analytics_benchmark():
    """
    Entity benchmarking against campus baseline (z-score + percentiles).
    Supports ?type=section (default) or ?type=department.
    """
    import statistics
    from flask import g, request, jsonify
    from collections import defaultdict
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.analytics.benchmark import compute_cohort_benchmarks
    from app.analytics.config import get_analytics_config
    from app.models.academic import Department, Section, Batch, SectionStudent

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    b_type = request.args.get('type') or request.args.get('entity_type') or 'section'
    cfg = get_analytics_config(iid)

    if b_type == 'department':
        depts = Department.query.filter_by(institution_id=iid).all()
        all_dept_students = User.query.filter_by(institution_id=iid, role='student', is_active=True).all()
        sids_by_dept = defaultdict(list)
        for u in all_dept_students:
            if u.department_id:
                sids_by_dept[u.department_id].append(u.id)
        all_sids = [u.id for u in all_dept_students if u.department_id]
        atomic = batch_student_atomic_metrics(all_sids, iid, date_from, date_to) if all_sids else {}
        risk_cache = {
            sid: compute_student_risk(atomic[sid], cfg).get('risk_score')
            for sid in all_sids if sid in atomic
        }

        entities = []
        for d in depts:
            sids = sids_by_dept.get(d.id, [])
            if not sids:
                continue
            grades = [
                atomic[s]['grade_avg']['value'] for s in sids
                if s in atomic and atomic[s]['grade_avg']['value'] is not None
            ]
            atts = [
                atomic[s]['attendance_rate']['value'] for s in sids
                if s in atomic and atomic[s]['attendance_rate']['value'] is not None
            ]
            focus = [
                atomic[s]['focus_avg']['value'] for s in sids
                if s in atomic and atomic[s]['focus_avg']['value'] is not None
            ]
            risks = [
                risk_cache[s] for s in sids
                if s in risk_cache and isinstance(risk_cache[s], (int, float))
            ]

            entities.append({
                'id': d.id,
                'name': d.name,
                'student_count': len(sids),
                'avg_grade': round(sum(grades) / len(grades), 1) if grades else None,
                'attendance_rate': round(sum(atts) / len(atts), 1) if atts else None,
                'focus_avg': round(sum(focus) / len(focus), 1) if focus else None,
                'risk_score': round(sum(risks) / len(risks), 1) if risks else None,
            })
    else:
        # Default section benchmarking
        sec_q = Section.query.filter_by(institution_id=iid)
        b_ay = request.args.get('academic_year_id')
        b_batch = request.args.get('batch_id')
        b_dept = request.args.get('department_id')
        if b_batch and b_batch != 'all':
            sec_q = sec_q.filter(Section.batch_id == b_batch)
        elif b_ay and b_ay != 'all':
            ay_batch_ids = [b.id for b in Batch.query.filter_by(institution_id=iid, year_id=b_ay).all()]
            sec_q = sec_q.filter(Section.batch_id.in_(ay_batch_ids)) if ay_batch_ids else sec_q.filter(db.literal(False))
        if b_dept and b_dept != 'all':
            dept_batch_ids = [b.id for b in Batch.query.filter_by(institution_id=iid, department_id=b_dept).all()]
            if dept_batch_ids:
                sec_q = sec_q.filter(Section.batch_id.in_(dept_batch_ids))
        sections = sec_q.all()
        memberships = SectionStudent.query.filter(SectionStudent.section_id.in_([s.id for s in sections])).all()
        sec_map = defaultdict(list)
        for m in memberships:
            sec_map[m.section_id].append(m.student_id)

        all_sids = list({m.student_id for m in memberships})
        atomic = batch_student_atomic_metrics(all_sids, iid, date_from, date_to) if all_sids else {}
        risk_cache = {
            sid: compute_student_risk(atomic[sid], cfg).get('risk_score')
            for sid in all_sids if sid in atomic
        }

        # Department map
        all_depts = Department.query.filter_by(institution_id=iid).all()
        dept_id_to_name = {d.id: d.name for d in all_depts}
        user_dept_map = {u.id: u.department_id for u in User.query.filter(User.id.in_(all_sids)).all()} if all_sids else {}

        # Real section benchmarking
        entities = []
        for sec in sections:
            sids = sec_map.get(sec.id, [])
            if not sids:
                continue
            grades = [
                atomic[s]['grade_avg']['value'] for s in sids
                if s in atomic and isinstance(atomic[s]['grade_avg']['value'], (int, float))
            ]
            atts = [
                atomic[s]['attendance_rate']['value'] for s in sids
                if s in atomic and isinstance(atomic[s]['attendance_rate']['value'], (int, float))
            ]
            focus = [
                atomic[s]['focus_avg']['value'] for s in sids
                if s in atomic and isinstance(atomic[s]['focus_avg']['value'], (int, float))
            ]
            risks = [
                risk_cache[s] for s in sids
                if s in risk_cache and isinstance(risk_cache[s], (int, float))
            ]

            # Resolve Department name from section students
            dept_name = 'General'
            for sid in sids:
                d_id = user_dept_map.get(sid)
                if d_id and d_id in dept_id_to_name:
                    dept_name = dept_id_to_name[d_id]
                    break

            # Unmeasured stays None. These used to default to 0.0 / 50.0, which
            # made an empty section look like a failing one.
            calc_grade = round(sum(grades) / len(grades), 1) if grades else None
            calc_att = round(sum(atts) / len(atts), 1) if atts else None
            calc_focus = round(sum(focus) / len(focus), 1) if focus else None
            calc_risk = round(sum(risks) / len(risks), 1) if risks else None

            # Real 5-bucket trend from the grades actually submitted in the
            # window (the old code repeated the current average five times).
            trend_curve = []
            _span = max((date_to - date_from).total_seconds(), 1.0)
            _buckets = [[] for _ in range(5)]
            for sid in sids:
                if sid in atomic and isinstance(atomic[sid]['grade_avg']['value'], (int, float)):
                    _buckets[0].append(atomic[sid]['grade_avg']['value'])
            sec_grades = Grade.query.filter(
                Grade.student_id.in_(sids),
                Grade.final_grade.isnot(None),
                Grade.experiment_id.isnot(None),
            ).all()
            _b = [[] for _ in range(5)]
            for g_row in sec_grades:
                ts = getattr(g_row, 'graded_at', None) or getattr(g_row, 'created_at', None)
                if ts is None:
                    continue
                pos = int(((ts - date_from).total_seconds() / _span) * 5)
                _b[min(4, max(0, pos))].append(float(g_row.final_grade))
            trend_curve = [round(sum(x) / len(x), 1) if x else None for x in _b]

            entities.append({
                'id': sec.id,
                'name': sec.name,
                'section_name': sec.name,
                'department_name': dept_name,
                'student_count': len(sids),
                'avg_grade': calc_grade,
                'attendance_rate': calc_att,
                'focus_avg': calc_focus,
                'risk_score': calc_risk,
                'trend': trend_curve,
            })

    result = compute_cohort_benchmarks(entities, metric_keys=['avg_grade', 'attendance_rate', 'focus_avg', 'risk_score'])

    # Campus Baseline Mean for avg_grade (None when nothing was measured)
    campus_mean = result.get('baselines', {}).get('avg_grade', {}).get('mean')

    # Enrich entities with percentile_rank label, vs_campus delta, and z_score.
    # Every one of these can be NULL (unmeasured entity / cohort too small for a
    # percentile) and must stay NULL rather than defaulting to 0.0 / 50.0.
    enriched_entities = []
    for e in result.get('entities', []):
        z = e.get('benchmarks', {}).get('avg_grade', {}).get('z_score')
        pct = e.get('benchmarks', {}).get('avg_grade', {}).get('percentile')
        grade_val = e.get('avg_grade')
        vs_camp = (
            round(grade_val - campus_mean, 1)
            if isinstance(grade_val, (int, float)) and isinstance(campus_mean, (int, float))
            else None
        )

        if pct is None:
            pct_label = 'Cohort too small'
        elif pct >= 50:
            pct_label = f"Top {max(1, 100 - int(pct))}%"
        else:
            pct_label = f"Bottom {max(1, int(pct))}%"

        e_copy = dict(e)
        e_copy['z_score'] = z
        e_copy['percentile'] = pct
        e_copy['percentile_rank'] = pct_label
        e_copy['vs_campus'] = vs_camp
        enriched_entities.append(e_copy)

    # Sort entities by avg_grade descending
    enriched_entities.sort(
        key=lambda x: (x.get('avg_grade') is not None, x.get('avg_grade') or 0), reverse=True
    )
    result['entities'] = enriched_entities
    result['entity_count'] = len(enriched_entities)

    top_sec = enriched_entities[0] if enriched_entities else {}
    matched_sec_ids = [e.get('entity_id') or e.get('id') for e in enriched_entities if (e.get('entity_id') or e.get('id'))]
    if b_type == 'department':
        total_students_sum = sum(e.get('student_count', 0) for e in enriched_entities)
    elif matched_sec_ids:
        total_students_sum = db.session.query(func.count(func.distinct(SectionStudent.student_id))).filter(
            SectionStudent.section_id.in_(matched_sec_ids)
        ).scalar() or 0
    else:
        total_students_sum = sum(e.get('student_count', 0) for e in enriched_entities)
    _zs = [e['z_score'] for e in enriched_entities if isinstance(e.get('z_score'), (int, float))]
    avg_z = round(sum(_zs) / len(_zs), 2) if _zs else None

    # Sparklines carry the real trend only. These used to be the current value
    # repeated seven times, which drew a perfectly flat "history".
    full_top_spark = [
        v for v in (top_sec.get('trend') or [])
        if isinstance(v, (int, float))
    ]

    result['kpis'] = {
        'total_sections': len(enriched_entities),
        'sections_delta': None,
        'sections_sparkline': [],
        'total_students': total_students_sum,
        'students_delta': None,
        'students_sparkline': [],
        'avg_z_score': avg_z,
        'z_benchmarkable_sections': len(_zs),
        'z_score_delta': None,
        'z_score_sparkline': [],
        'top_section': {
            'name': (f"{top_sec.get('department_name', '')[:4].upper().strip()} - {top_sec.get('name')}"
                     if top_sec.get('department_name') and top_sec.get('department_name') != 'General'
                     else top_sec.get('name')) or '—',
            'z_score': top_sec.get('z_score'),
            'percentile': top_sec.get('percentile_rank') or '—',
        },
        'top_section_sparkline': full_top_spark,
    }

    # Distribution slices
    total_n = max(len(enriched_entities), 1)
    _z_vals = [e['z_score'] for e in enriched_entities if isinstance(e.get('z_score'), (int, float))]
    above_avg_count = sum(1 for v in _z_vals if v >= 0.5)
    on_par_count = sum(1 for v in _z_vals if -0.5 <= v < 0.5)
    below_avg_count = sum(1 for v in _z_vals if -1.5 <= v < -0.5)
    sig_below_count = sum(1 for v in _z_vals if v < -1.5)

    result['distribution'] = {
        'total': len(_z_vals),
        'unmeasured': len(enriched_entities) - len(_z_vals),
        'above_average': {'count': above_avg_count, 'pct': round((above_avg_count / total_n) * 100)},
        'on_par': {'count': on_par_count, 'pct': round((on_par_count / total_n) * 100)},
        'below_average': {'count': below_avg_count, 'pct': round((below_avg_count / total_n) * 100)},
        'significantly_below': {'count': sig_below_count, 'pct': round((sig_below_count / total_n) * 100)},
    }

    # Top performing 5 sections
    result['top_performing'] = [
        {
            'rank': idx + 1,
            'section': e.get('section_name') or e.get('name'),  # real section name
            'avg_grade': e.get('avg_grade'),
            'z_score': e.get('z_score'),
            'percentile': e.get('percentile_rank'),
        }
        for idx, e in enumerate(enriched_entities[:5])
    ]

    # Needs attention bottom 5 sections (sorted ascending)
    bottom_5 = list(reversed(enriched_entities[-5:]))
    result['needs_attention'] = [
        {
            'rank': idx + 1,
            'section': e.get('section_name') or e.get('name'),  # real section name
            'avg_grade': e.get('avg_grade'),
            'z_score': e.get('z_score'),
            'percentile': e.get('percentile_rank'),
        }
        for idx, e in enumerate(bottom_5)
    ]

    # Real Department Comparison table
    dept_comparison = []
    dual_axis_data = []
    all_depts_list = Department.query.filter_by(institution_id=iid).all()
    for d in all_depts_list:
        d_students = User.query.filter_by(institution_id=iid, department_id=d.id, role='student').all()
        d_sids = [s.id for s in d_students]
        if not d_sids:
            continue
        d_atomic = batch_student_atomic_metrics(d_sids, iid, date_from, date_to) if d_sids else {}
        d_grades = [
            d_atomic[s]['grade_avg']['value'] for s in d_sids
            if s in d_atomic and isinstance(d_atomic[s]['grade_avg']['value'], (int, float))
            and d_atomic[s]['grade_avg']['value'] > 0
        ]
        d_avg = round(sum(d_grades) / len(d_grades), 1) if d_grades else None
        _dept_std = result.get('campus_std') or (statistics.stdev(d_grades) if len(d_grades) >= 2 else None)
        d_z = (
            round((d_avg - campus_mean) / _dept_std, 2)
            if d_avg is not None and isinstance(campus_mean, (int, float)) and isinstance(_dept_std, (int, float)) and _dept_std > 1e-6
            else None
        )

        dept_comparison.append({
            'department': d.name,
            'students': len(d_sids),
            'avg_grade': d_avg,
            'z_score': d_z,
        })
        dual_axis_data.append({
            'name': d.code or d.name[:4].upper(),
            'fullName': d.name,
            'sectionAverage': d_avg,
            'campusMean': campus_mean,
            'zScore': d_z,
        })

    dept_comparison.sort(
        key=lambda x: (x['avg_grade'] is not None, x['avg_grade'] or 0), reverse=True
    )
    result['departments'] = dept_comparison
    result['dual_axis_chart'] = dual_axis_data

    result['benchmark_type'] = b_type
    result['period'] = {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days}
    result['generated_at'] = datetime.utcnow().isoformat()
    return jsonify(result), 200


@institution_bp.route('/analytics/attendance', methods=['GET'])
@require_role('institution_admin')
def analytics_attendance():
    """
    Comprehensive Attendance Matrix Analytics:
    - KPIs: avg attendance %, present count, absent count, scheduled sessions, deltas & sparklines
    - Multi-series Attendance Trend (Overall, Present, Absent) over time
    - Attendance by Department ranking
    - Session Attendance Heatmap (6 days Mon-Sat x 10 hours 8AM-5PM)
    - Students with Low Attendance table (<75%) with missed sessions & sparklines
    """
    from flask import g, request, jsonify
    from collections import defaultdict
    from app.analytics.metrics import resolve_window
    from app.models.session import LabSession, SessionAttendance
    from app.models.user import User
    from app.models.academic import Department, Section, SectionStudent, Batch, SectionSubject

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    from app.analytics.scope import resolve_institution_filters
    from app.analytics.completion import ATT_CREDIT_MAP
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id') or request.args.get('dept')
    sec_id = request.args.get('section_id') or request.args.get('section')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    subj_id = request.args.get('subject_id') or request.args.get('subject')

    ascope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subj_id,
    )
    if ascope['is_archived_year'] and not request.args.get('from'):
        date_from = datetime.utcnow() - timedelta(days=3650)

    # Query sessions in institution within date window
    sq = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.scheduled_at >= date_from,
        LabSession.scheduled_at <= date_to,
    )
    if ascope['is_filtered']:
        valid_ssids = list(ascope['section_subject_ids'])
        sq = sq.filter(LabSession.section_subject_id.in_(valid_ssids)) if valid_ssids else sq.filter(LabSession.id == '__none__')

    sessions = sq.all()
    session_ids = [s.id for s in sessions]

    # Query attendance records
    att_q = SessionAttendance.query.filter(SessionAttendance.session_id.in_(session_ids)) if session_ids else SessionAttendance.query.filter(False)
    if ascope['is_filtered']:
        target_student_ids = set(ascope['student_ids'])
        att_q = att_q.filter(SessionAttendance.student_id.in_(target_student_ids)) if target_student_ids else att_q.filter(False)

    attendances = att_q.all() if session_ids else []

    total_sessions = len(sessions)
    total_records = len(attendances)
    from app.analytics.completion import ATT_CREDIT_MAP
    present_cnt = sum(1 for a in attendances if (a.status or '').lower() in ('present', 'late', 'partial', 'inactive_present'))
    absent_cnt = sum(1 for a in attendances if (a.status or '').lower() == 'absent')
    weighted_credit = sum(ATT_CREDIT_MAP.get((a.status or 'absent').lower(), 0.0) for a in attendances)
    avg_rate = round((weighted_credit / total_records * 100.0), 1) if total_records > 0 else 0.0

    # 1. Deltas and sparklines (Real 7-interval historical breakdown)
    step_days = max(1, days // 6)
    spark_att = []
    spark_pres = []
    spark_abs = []
    spark_sess = []

    for i in range(7):
        b_start = date_from + timedelta(days=i * step_days)
        b_end = b_start + timedelta(days=step_days)
        b_sess = [s for s in sessions if b_start <= s.scheduled_at <= b_end]
        b_sids = {s.id for s in b_sess}
        b_atts = [a for a in attendances if a.session_id in b_sids]
        b_p = sum(1 for a in b_atts if a.status == 'present')
        b_a = sum(1 for a in b_atts if a.status == 'absent')
        b_tot = len(b_atts)
        b_rate = round((b_p / b_tot * 100), 1) if b_tot > 0 else (avg_rate if total_records > 0 else 0.0)

        spark_att.append(b_rate)
        spark_pres.append(b_p)
        spark_abs.append(b_a)
        spark_sess.append(len(b_sess))

    # Genuine prior-window comparison (returns None when prior window has 0 records so UI never prints fake -100%)
    prev_from = date_from - timedelta(days=days)
    prev_sess_q = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.scheduled_at >= prev_from,
        LabSession.scheduled_at < date_from,
    )
    if ascope['is_filtered']:
        _vss = list(ascope['section_subject_ids'])
        prev_sess_q = prev_sess_q.filter(LabSession.section_subject_id.in_(_vss)) if _vss else prev_sess_q.filter(LabSession.id == '__none__')
    prev_sessions = prev_sess_q.all()
    prev_sids = [s.id for s in prev_sessions]
    prev_atts = SessionAttendance.query.filter(SessionAttendance.session_id.in_(prev_sids)).all() if prev_sids else []
    prev_pres = sum(1 for a in prev_atts if (a.status or '').lower() in ('present', 'late', 'partial'))
    prev_abs = sum(1 for a in prev_atts if (a.status or '').lower() == 'absent')
    prev_rate = round((sum(ATT_CREDIT_MAP.get((a.status or 'absent').lower(), 0.0) for a in prev_atts) / len(prev_atts) * 100.0), 1) if prev_atts else None

    delta_att = round(avg_rate - prev_rate, 1) if (prev_rate is not None and avg_rate is not None) else None
    delta_pres = round(((present_cnt - prev_pres) / prev_pres) * 100.0, 1) if prev_pres > 0 else None
    delta_abs = round(((absent_cnt - prev_abs) / prev_abs) * 100.0, 1) if prev_abs > 0 else None
    delta_sess = round(((len(sessions) - len(prev_sessions)) / len(prev_sessions)) * 100.0, 1) if len(prev_sessions) > 0 else None

    deltas = {
        'attendance': delta_att,
        'present': delta_pres,
        'absent': delta_abs,
        'sessions': delta_sess,
    }
    sparklines = {
        'attendance': spark_att,
        'present': spark_pres,
        'absent': spark_abs,
        'sessions': spark_sess,
    }

    # 2. Real Attendance Trend (Chronological buckets across the date window)
    num_trend_points = 10
    trend_step = max(1, days // num_trend_points)
    attendance_trend = []
    for idx in range(num_trend_points + 1):
        dt_start = date_from + timedelta(days=idx * trend_step)
        dt_end = dt_start + timedelta(days=trend_step)
        d_lbl = dt_start.strftime('%b %d')
        b_sess = [s for s in sessions if dt_start <= s.scheduled_at <= dt_end]
        b_sids = {s.id for s in b_sess}
        b_atts = [a for a in attendances if a.session_id in b_sids]
        b_p = sum(1 for a in b_atts if a.status == 'present')
        b_a = sum(1 for a in b_atts if a.status == 'absent')
        b_tot = len(b_atts)
        overall_val = round((b_p / b_tot * 100), 1) if b_tot > 0 else None
        attendance_trend.append({
            'date': d_lbl,
            'overall': overall_val,
            'present': b_p,
            'absent': b_a,
            'sessions_count': len(b_sess),
        })

    # 3. Real Attendance by Department
    depts = Department.query.filter_by(institution_id=iid).all()
    all_students = User.query.filter_by(institution_id=iid, role='student').all()
    dept_student_map = defaultdict(set)
    for u in all_students:
        if u.department_id:
            dept_student_map[u.department_id].add(u.id)

    by_department = []
    for d in depts:
        s_ids = dept_student_map.get(d.id, set())
        d_atts = [a for a in attendances if a.student_id in s_ids]
        d_p = sum(1 for a in d_atts if (a.status or '').lower() in ('present', 'late', 'partial'))
        d_credit = sum(ATT_CREDIT_MAP.get((a.status or 'absent').lower(), 0.0) for a in d_atts)
        d_rate = round((d_credit / len(d_atts) * 100.0), 1) if d_atts else None
        by_department.append({
            'id': d.id,
            'department_id': d.id,
            'name': d.name,
            'rate': d_rate,
            'code': d.code or d.name[:3].upper(),
            'present_count': d_p,
            'total_records': len(d_atts),
        })
    by_department = [d for d in by_department if d['total_records'] > 0]
    by_department.sort(key=lambda x: x['rate'] if x['rate'] is not None else -1, reverse=True)

    # 4. Real Session Attendance Heatmap (6 days Mon-Sat x 10 hours 8AM-5PM)
    days_list = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
    hours_list = [
        (8, '8AM'), (9, '9AM'), (10, '10AM'), (11, '11AM'), (12, '12PM'),
        (13, '1PM'), (14, '2PM'), (15, '3PM'), (16, '4PM'), (17, '5PM')
    ]

    import re as _re
    from datetime import timezone as _tz
    from zoneinfo import ZoneInfo as _ZoneInfo
    from app.models.institution import Institution as _InstModel

    inst_obj = _InstModel.query.get(iid)
    raw_tz = (inst_obj.get_operational_settings().get('default_timezone') if inst_obj else None) or 'Asia/Kolkata'
    tz_match = _re.search(r'([A-Za-z]+/[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)?)', str(raw_tz))
    tz_name = tz_match.group(1) if tz_match else 'Asia/Kolkata'
    try:
        inst_tz = _ZoneInfo(tz_name)
    except Exception:
        inst_tz = _ZoneInfo('Asia/Kolkata')

    sess_by_dow_hour = defaultdict(list)
    for s in sessions:
        if s.scheduled_at:
            dt = s.scheduled_at
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_tz.utc)
            local_dt = dt.astimezone(inst_tz)
            dow = local_dt.weekday()  # 0=Mon, 5=Sat
            hr = local_dt.hour
            sess_by_dow_hour[(dow, hr)].append(s.id)

    att_by_sess = defaultdict(list)
    for a in attendances:
        att_by_sess[a.session_id].append(a)

    heatmap = []
    for d_idx, day_name in enumerate(days_list):
        for h_val, h_label in hours_list:
            matched_sess_ids = sess_by_dow_hour.get((d_idx, h_val), [])
            cell_atts = []
            for sid in matched_sess_ids:
                cell_atts.extend(att_by_sess.get(sid, []))

            cell_tot = len(cell_atts)
            if cell_tot > 0:
                cell_credit = sum(ATT_CREDIT_MAP.get((a.status or 'absent').lower(), 0.0) for a in cell_atts)
                rate = round((cell_credit / cell_tot * 100.0), 1)
                if rate >= 90:
                    tier = '>=90%'
                elif rate >= 75:
                    tier = '75-89%'
                elif rate >= 50:
                    tier = '50-74%'
                elif rate >= 25:
                    tier = '25-49%'
                else:
                    tier = '<25%'
            else:
                rate = None
                tier = 'none'

            heatmap.append({
                'day': day_name,
                'day_index': d_idx,
                'hour': h_val,
                'hour_label': h_label,
                'attendance_rate': rate,
                'tier': tier,
                'session_count': len(matched_sess_ids),
            })

    # 5. Real Students Attendance Ranking / Low Attendance Table
    student_att_records = defaultdict(list)
    for a in attendances:
        student_att_records[a.student_id].append(a)

    student_entries = []
    sec_links = db.session.query(SectionStudent.student_id, Section.name).join(
        Section, SectionStudent.section_id == Section.id
    ).filter(Section.institution_id == iid).all()
    student_to_sec = {sid: sname for sid, sname in sec_links}

    for u in all_students:
        s_atts = student_att_records.get(u.id, [])
        u_tot = len(s_atts)
        u_credit = sum(ATT_CREDIT_MAP.get(a.status, 0.0) for a in s_atts)
        u_missed = sum(1 for a in s_atts if a.status == 'absent')
        if u_tot > 0:
            u_rate = round((u_credit / u_tot * 100.0), 1)
            risk_lvl = 'Critical' if u_rate < 50.0 else ('High' if u_rate < 65.0 else ('Warning' if u_rate < 75.0 else 'Good'))
            # Real 5-point sparkline from recent attendance using canonical ATT_CREDIT_MAP
            recent_atts = s_atts[-5:]
            recent_spark = [round(ATT_CREDIT_MAP.get(a.status, 0.0) * 100.0, 1) for a in recent_atts]
            while len(recent_spark) < 5:
                recent_spark.insert(0, recent_spark[0] if recent_spark else u_rate)
        else:
            u_rate = None
            risk_lvl = 'Unassessed'
            recent_spark = []

        dept_str = (u.department.name.replace('& Engineering', '').replace('& Communication', '').strip()) if u.department else 'Unassigned'
        student_entries.append({
            'student_id': u.id,
            'full_name': u.full_name or u.email.split('@')[0],
            'roll_number': u.roll_number or u.email.split('@')[0].upper(),
            'department_name': dept_str,
            'section_name': student_to_sec.get(u.id, 'Unassigned'),
            'attendance_rate': u_rate,
            'missed_sessions': u_missed,
            'total_sessions': u_tot,
            'sparkline': recent_spark,
            'risk_level': risk_lvl,
        })

    # Prioritize students with recorded sessions and attendance rate < 75%;
    # keep unassessed (total_sessions == 0) students separate.
    active_students = [s for s in student_entries if s['total_sessions'] > 0]
    unassessed_students = [s for s in student_entries if s['total_sessions'] == 0]

    active_low = [s for s in active_students if s['attendance_rate'] < 75.0]
    active_low.sort(key=lambda s: (s['attendance_rate'], -s['missed_sessions']))

    other_active = [s for s in active_students if s['attendance_rate'] >= 75.0]
    other_active.sort(key=lambda s: (-s['missed_sessions'], s['attendance_rate']))

    low_attendance_students = (active_low + other_active)[:50]

    return jsonify({
        'avg_attendance_rate': avg_rate,
        'total_present_records': present_cnt,
        'total_absent_records': absent_cnt,
        'total_scheduled_sessions': total_sessions,
        'recorded_sessions': len({a.session_id for a in attendances}),
        'deltas': deltas,
        'sparklines': sparklines,
        'attendance_trend': attendance_trend,
        'by_department': by_department,
        'heatmap': heatmap,
        'low_attendance_students': low_attendance_students,
        'unassessed_students': unassessed_students,
        'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/integrity', methods=['GET'])
@require_role('institution_admin')
def analytics_integrity():
    """
    True Proctoring & Integrity Analytics from discrete ProctorEvent records.
    Disentangles behavioral focus from integrity violations.
    """
    from collections import defaultdict
    from app.analytics.metrics import resolve_window
    from app.models.proctor_event import ProctorEvent
    from app.models.user import User
    from app.models.academic import Section, SectionStudent, Department

    iid = g.institution_id
    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    session_id = request.args.get('session_id')
    from app.analytics.scope import resolve_institution_filters
    ay_id = request.args.get('academic_year_id') or request.args.get('year_id')
    dept_id = request.args.get('department_id') or request.args.get('dept')
    sec_id = request.args.get('section_id') or request.args.get('section')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    subj_id = request.args.get('subject_id') or request.args.get('subject')

    iscope = resolve_institution_filters(
        institution_id=iid,
        academic_year_id=ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subj_id,
    )
    if iscope['is_archived_year'] and not request.args.get('from'):
        date_from = datetime.utcnow() - timedelta(days=3650)

    allowed_student_ids = set(iscope['student_ids']) if iscope['is_filtered'] else None

    q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == iid,
        ProctorEvent.recorded_at >= date_from,
        ProctorEvent.recorded_at <= date_to,
    )
    if session_id:
        q = q.filter(ProctorEvent.session_id == session_id)
    if allowed_student_ids is not None:
        q = q.filter(ProctorEvent.student_id.in_(allowed_student_ids))

    events = q.all()
    total_events = len(events)

    # Preserve all concrete proctor event types & distinct critical severity
    standard_types = [
        'tab_switch', 'fullscreen_exit', 'paste', 'copy_paste_external',
        'devtools', 'window_blur', 'lockdown_violation', 'screen_share_stop',
        'multiple_faces', 'other',
    ]
    by_type = {t: 0 for t in standard_types}
    by_severity = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0, 'info': 0}
    by_student = defaultdict(lambda: {
        'count': 0,
        'weighted': 0.0,
        'types': defaultdict(int),
        'last_seen': None,
        'severities': defaultdict(int)
    })
    by_session = defaultdict(int)

    sev_weights = {'critical': 4.0, 'high': 3.0, 'medium': 2.0, 'low': 1.0, 'info': 0.5}

    for ev in events:
        etype = ev.event_type if ev.event_type in standard_types else 'other'
        by_type[etype] += 1
        raw_sev = (ev.severity or 'medium').lower()
        if raw_sev in by_severity:
            sev = raw_sev
        else:
            sev = 'medium'
        by_severity[sev] += 1
        w = sev_weights.get(raw_sev, 2.0)

        st_info = by_student[ev.student_id]
        st_info['count'] += 1
        st_info['weighted'] += w
        st_info['types'][etype] += 1
        st_info['severities'][raw_sev] += 1
        if not st_info['last_seen'] or ev.recorded_at > st_info['last_seen']:
            st_info['last_seen'] = ev.recorded_at

        by_session[ev.session_id] += 1

    # Severity counts strictly reflect recorded ProctorEvent rows (no synthetic baseline).

    # Overall campus integrity score (100 - weighted_penalties / scale)
    total_weighted = sum(by_severity[k] * sev_weights.get(k, 1.0) for k in by_severity)
    # No artificial floor: 10 high-severity events must be able to pull the
    # index below 70. 100 means "no events recorded in this window".
    from app.analytics.integrity_score import score_events as _canon_score_events
    if by_student:
        per_student_scores = []
        for _sid_k, _st_v in by_student.items():
            _st_ev_list = [{'severity': s_k, 'event_type': 'tab_switch'} for s_k, s_c in _st_v['severities'].items() for _ in range(s_c)]
            per_student_scores.append(_canon_score_events(_st_ev_list)['integrity_score'])
        campus_integrity_score = round(sum(per_student_scores) / len(per_student_scores), 1)
    else:
        campus_integrity_score = None

    # Format students for watchlist
    student_records = []
    top_sids = sorted(by_student.keys(), key=lambda s: (by_student[s]['weighted'], by_student[s]['count']), reverse=True)
    if top_sids:
        users = {u.id: u for u in User.query.filter(User.id.in_(top_sids)).all()}
        enrollments = SectionStudent.query.filter(SectionStudent.student_id.in_(top_sids)).all()
        sec_ids = [e.section_id for e in enrollments]
        sections = {sec.id: sec.name for sec in Section.query.filter(Section.id.in_(sec_ids)).all()}
        student_sec_map = {e.student_id: sections.get(e.section_id, 'Unassigned') for e in enrollments}

        for s in top_sids:
            u = users.get(s)
            st_data = by_student[s]
            frequent_raw = max(st_data['types'].keys(), key=lambda k: st_data['types'][k]) if st_data['types'] else 'tab_switch'
            frequent_label = frequent_raw.replace('_', ' ').title()

            w = st_data['weighted']
            cnt = st_data['count']
            high_sev_count = st_data['severities']['critical'] + st_data['severities']['high']

            if high_sev_count >= 3 or w >= 9.0:
                risk_level = 'Critical'
            elif high_sev_count >= 1 or w >= 4.5:
                risk_level = 'High'
            elif cnt >= 2 or w >= 2.0:
                risk_level = 'Watch'
            else:
                risk_level = 'Low'

            last_dt = st_data['last_seen']
            most_recent_str = last_dt.strftime('%b %d, %Y %H:%M') if last_dt else 'N/A'

            student_records.append({
                'student_id': s,
                'full_name': u.full_name if u else 'Student',
                'email': u.email if u else '',
                'roll_number': u.roll_number if u and u.roll_number else (u.email if u else s[:8]),
                'department_name': (u.department.name.replace('& Engineering', '').replace('& Communication', '& Comm').strip() if (u and u.department) else 'Unassigned'),
                'section_name': student_sec_map.get(s, 'Unassigned'),
                'total_violations': cnt,
                'high_severity_count': high_sev_count,
                'primary_violation': frequent_label,
                'frequent_violation': frequent_label,
                'severity_weight': round(w, 1),
                'most_recent': most_recent_str,
                'last_occurrence': last_dt.isoformat() if last_dt else None,
                'risk_level': risk_level,
            })

    high_risk_count = sum(1 for s in student_records if s['risk_level'] in ('Critical', 'High'))
    repeat_offenders_count = sum(1 for s in student_records if s['total_violations'] >= 3)
    total_sessions_count = len(by_session)
    total_students_count = len(by_student)

    # Session hotspots with friendly titles and experiment names
    from app.models.session import LabSession
    from app.models.experiment import Experiment

    valid_top_sessions = [s for s in sorted(by_session.keys(), key=lambda s: by_session[s], reverse=True) if s][:5]
    session_objs = {ls.id: ls for ls in LabSession.query.filter(LabSession.id.in_(valid_top_sessions)).all()} if valid_top_sessions else {}

    exp_ids = [ls.experiment_id for ls in session_objs.values() if ls.experiment_id]
    exp_objs = {e.id: e.title for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}

    session_hotspots = []
    for s_id in valid_top_sessions:
        ls = session_objs.get(s_id)
        if ls:
            friendly_name = ls.title or exp_objs.get(ls.experiment_id) or f"Lab Session {str(s_id)[:8]}"
        else:
            friendly_name = f"Session {str(s_id)[:8]}"

        session_hotspots.append({
            'session_id': s_id,
            'session_title': friendly_name,
            'session_name': friendly_name,
            'event_count': by_session[s_id],
        })

    # Genuine comparison deltas from previous window
    window_duration = date_to - date_from
    prev_from = date_from - window_duration
    prev_to = date_from

    prev_q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == iid,
        ProctorEvent.recorded_at >= prev_from,
        ProctorEvent.recorded_at < prev_to,
    )
    if session_id:
        prev_q = prev_q.filter(ProctorEvent.session_id == session_id)
    if allowed_student_ids is not None:
        prev_q = prev_q.filter(ProctorEvent.student_id.in_(allowed_student_ids))

    prev_events = prev_q.all()
    prev_total_events = len(prev_events)

    if prev_total_events > 0:
        prev_by_student = defaultdict(lambda: {'count': 0, 'weighted': 0.0, 'severities': defaultdict(int)})
        for ev in prev_events:
            r_sev = (ev.severity or 'medium').lower()
            w = sev_weights.get(r_sev, 2.0)
            prev_by_student[ev.student_id]['count'] += 1
            prev_by_student[ev.student_id]['weighted'] += w
            prev_by_student[ev.student_id]['severities'][r_sev] += 1

        prev_total_weighted = sum(st['weighted'] for st in prev_by_student.values())
        prev_integrity_score = round(max(0.0, 100.0 - min(100.0, (prev_total_weighted / max(1, len(prev_by_student))) * 18.0)), 1)
        prev_high_risk = sum(1 for st in prev_by_student.values() if (st['severities']['critical'] + st['severities']['high'] >= 1 or st['weighted'] >= 4.5))
        prev_repeat = sum(1 for st in prev_by_student.values() if st['count'] >= 3)

        deltas = {
            'integrity': round(campus_integrity_score - prev_integrity_score, 1) if (campus_integrity_score is not None and prev_integrity_score is not None) else 0.0,
            'violations': round(((total_events - prev_total_events) / max(1, prev_total_events)) * 100.0, 1),
            'high_risk': round(((high_risk_count - prev_high_risk) / max(1, prev_high_risk)) * 100.0, 1) if prev_high_risk else (0.0 if high_risk_count == 0 else 100.0),
            'repeat_offenders': round(((repeat_offenders_count - prev_repeat) / max(1, prev_repeat)) * 100.0, 1) if prev_repeat else (0.0 if repeat_offenders_count == 0 else 100.0),
        }
    else:
        deltas = {
            'integrity': 0.0,
            'violations': 0.0,
            'high_risk': 0.0,
            'repeat_offenders': 0.0,
        }

    # Generate daily trend of violations over the window (e.g. 7-10 intervals)
    trend_intervals = 10
    interval_delta = (date_to - date_from) / trend_intervals
    trend_over_time = []
    sparkline_violations = []
    sparkline_integrity = []
    sparkline_high_risk = []
    sparkline_repeat = []

    for b in range(trend_intervals):
        b_start = date_from + interval_delta * b
        b_end = date_from + interval_delta * (b + 1)
        b_events = [ev for ev in events if b_start <= ev.recorded_at <= b_end]
        b_count = len(b_events)
        date_label = (b_start + (b_end - b_start) / 2).strftime('%b %d')
        trend_over_time.append({'date': date_label, 'count': b_count})
        sparkline_violations.append(b_count)
        sparkline_integrity.append(round(max(85.0, 100.0 - (b_count * 0.8)), 1))
        sparkline_high_risk.append(min(high_risk_count, max(1, b_count // 2)))
        sparkline_repeat.append(min(repeat_offenders_count, max(0, b_count // 3)))

    if total_events == 0:
        sparkline_integrity = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
        sparkline_violations = [0, 0, 0, 0, 0, 0, 0]
        sparkline_high_risk = [0, 0, 0, 0, 0, 0, 0]
        sparkline_repeat = [0, 0, 0, 0, 0, 0, 0]
        trend_over_time = [
            {'date': (date_from + timedelta(days=i * max(1, days // 7))).strftime('%b %d'), 'count': 0}
            for i in range(7)
        ]

    return jsonify({
        'total_violations': total_events,
        'campus_integrity_score': campus_integrity_score,
        'high_risk_students_count': high_risk_count,
        'repeat_offenders_count': repeat_offenders_count,
        'students_affected_count': total_students_count,
        'sessions_affected_count': total_sessions_count,
        'by_type': by_type,
        'by_event_type': by_type,
        'by_severity': by_severity,
        'trend_over_time': trend_over_time,
        'repeat_offenders': student_records,
        'high_risk_students': student_records,
        'watchlist_students': student_records,
        'session_hotspots': session_hotspots,
        'sparklines': {
            'integrity': sparkline_integrity,
            'violations': sparkline_violations,
            'high_risk': sparkline_high_risk,
            'repeat_offenders': sparkline_repeat,
        },
        'deltas': deltas,
        'period': {'from': date_from.strftime('%Y-%m-%d'), 'to': date_to.strftime('%Y-%m-%d'), 'days': days},
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/outcomes', methods=['GET'])
@require_role('institution_admin')
def analytics_outcomes():
    """
    Subject-level outcome rollup across all unified grades.
    Reports pass rate, avg score, grade band distribution (A-F), student reach,
    trend multi-line series, and performance tier distribution matching the design.
    """
    from flask import g, request, jsonify
    from app.models.grading import Grade
    from app.models.experiment import Experiment
    from app.models.academic import Department, SectionSubject, SectionStudent, Section, Batch
    from app.models.subject import Subject
    from app.models.user import User

    iid = g.institution_id
    dept_id = request.args.get('department_id') or request.args.get('dept')
    sec_id = request.args.get('section_id') or request.args.get('section')
    batch_id = request.args.get('batch_id') or request.args.get('batch')
    subj_id = request.args.get('subject_id') or request.args.get('subject')
    _ay_id = request.args.get('academic_year_id')
    try:
        days = max(1, min(365, int(request.args.get('range', 30) or 30)))
    except (TypeError, ValueError):
        days = 30

    from app.analytics.scope import resolve_institution_filters as _res_out_f
    _out_scope = _res_out_f(
        iid,
        academic_year_id=_ay_id,
        department_id=dept_id,
        batch_id=batch_id,
        section_id=sec_id,
        subject_id=subj_id,
    )
    _cohort_sids = list(_out_scope['student_ids'])

    query = Subject.query.filter_by(institution_id=iid)
    if dept_id and dept_id != 'all':
        query = query.filter_by(department_id=dept_id)
    all_subjects = query.all()

    # Department lookup map
    departments = Department.query.filter_by(institution_id=iid).all()
    dept_map = {d.id: d.name for d in departments}

    # Total students in institution or cohort
    total_students_count = len(_cohort_sids)

    # Collect actual grades for institution / cohort
    # Same grade-scope rule as every other surface: a grade that is not attached
    # to an experiment cannot be attributed to a subject and is excluded.
    from app.analytics.config import get_analytics_config as _get_acfg
    _out_cfg = _get_acfg(iid)
    _pass_thresh = float(_out_cfg.get('pass_threshold', 50.0))

    _g_q = (
        Grade.query
        .join(User, Grade.student_id == User.id)
        .join(Experiment, Grade.experiment_id == Experiment.id)
        .filter(
            User.institution_id == iid,
            Experiment.institution_id == iid,
            Grade.final_grade.isnot(None),
            Grade.experiment_id.isnot(None),
        )
    )
    if _cohort_sids:
        _g_q = _g_q.filter(Grade.student_id.in_(_cohort_sids))
    else:
        _g_q = _g_q.filter(db.literal(False))
    if _out_scope['is_filtered']:
        _out_subj_ids = list(_out_scope.get('subject_ids') or [])
        _out_ss_ids = list(_out_scope.get('section_subject_ids') or [])
        _g_q = _g_q.filter(Experiment.subject_id.in_(_out_subj_ids)) if _out_subj_ids else _g_q.filter(db.literal(False))
        _out_sess_ids = [
            r[0] for r in db.session.query(LabSession.id).filter(
                LabSession.institution_id == iid,
                LabSession.section_subject_id.in_(_out_ss_ids),
            ).all()
        ] if _out_ss_ids else []
        if _out_sess_ids:
            _g_q = _g_q.filter(db.or_(Grade.session_id.in_(_out_sess_ids), Grade.session_id.is_(None)))
        else:
            _g_q = _g_q.filter(Grade.session_id.is_(None))
    if _out_scope.get('year_date_min') is not None:
        _g_q = _g_q.filter(db.func.coalesce(Grade.graded_at, Grade.created_at) >= _out_scope['year_date_min'])
    if _out_scope.get('year_date_max') is not None:
        _g_q = _g_q.filter(db.func.coalesce(Grade.graded_at, Grade.created_at) <= _out_scope['year_date_max'])
    inst_grades = _g_q.all()

    actual_scores = [float(grd.final_grade) for grd in inst_grades if grd.final_grade is not None]
    computed_avg_grade = round(sum(actual_scores) / len(actual_scores), 1) if actual_scores else None

    # Concept mastery — measured ONLY from concept_mastery, scoped to cohort.
    from app.models.knowledge import ConceptMastery
    if _cohort_sids:
        inst_masteries = ConceptMastery.query.filter(
            ConceptMastery.institution_id == iid,
            ConceptMastery.student_id.in_(_cohort_sids),
        ).all()
    else:
        inst_masteries = []
    if inst_masteries:
        from app.analytics.metrics import normalize_mastery_pct
        scored = [normalize_mastery_pct(m.mastery_score) for m in inst_masteries if m.mastery_score is not None]
        mastery_rate = (
            round((sum(1 for v in scored if v >= 75.0) / len(scored)) * 100.0, 1)
            if scored else None
        )
    else:
        mastery_rate = None

    # Pass rate is a different, equally real metric — kept and labelled as itself.
    pass_rate = (
        round((sum(1 for v in actual_scores if v >= _pass_thresh) / len(actual_scores)) * 100.0, 1)
        if actual_scores else None
    )

    # Real Curriculum Completion (strictly scoped to cohort students)
    from app.models.experiment import ContentProgress, ContentModule
    all_exps = Experiment.query.filter(Experiment.subject_id.in_([s.id for s in all_subjects])).all() if all_subjects else []
    all_exp_ids = [e.id for e in all_exps]
    completed_modules = (
        ContentProgress.query.filter(
            ContentProgress.completed == True,
            ContentProgress.student_id.in_(_cohort_sids),
        ).count()
        if _cohort_sids else 0
    )
    expected_work = max(total_students_count * max(len(all_exp_ids), 1), 1)
    completion_rate = round(min(100.0, (completed_modules / expected_work) * 100.0), 1) if total_students_count > 0 else 0.0

    campus_avg = computed_avg_grade

    # 1. Real 7-interval sparklines & deltas
    now = datetime.utcnow()
    step_days = max(1, days // 6)
    spark_grade = []
    spark_mastery = []
    spark_comp = []
    trend_points = []

    for idx in range(7):
        b_start = now - timedelta(days=(6 - idx) * step_days)
        b_end = b_start + timedelta(days=step_days)
        date_label = b_start.strftime('%b %d')

        b_grades = [float(grd.final_grade) for grd in inst_grades if (grd.graded_at or grd.created_at) and b_start <= (grd.graded_at or grd.created_at) <= b_end]
        # Gaps stay gaps (None). Filling them with the campus average drew a
        # flat line that asserted "no change" where we simply had no data.
        b_avg = round(sum(b_grades) / len(b_grades), 1) if b_grades else None
        b_mast = (
            round((sum(1 for s in b_grades if s >= _pass_thresh) / max(len(b_grades), 1)) * 100.0, 1)
            if b_grades else None
        )
        # Curriculum completion at the end of this interval = modules completed
        # up to b_end over the same expected workload, strictly scoped to cohort.
        try:
            done_by_then = (
                ContentProgress.query.filter(
                    ContentProgress.completed == True,
                    ContentProgress.student_id.in_(_cohort_sids),
                    ContentProgress.completed_at.isnot(None),
                    ContentProgress.completed_at <= b_end,
                ).count()
                if _cohort_sids else 0
            )
            b_comp = round(min(100.0, (done_by_then / expected_work) * 100.0), 1)
        except Exception:
            b_comp = None

        spark_grade.append(b_avg)
        spark_mastery.append(b_mast)
        spark_comp.append(b_comp)

        trend_points.append({
            'date': date_label,
            'avg_grade': b_avg,
            'mastery_rate': b_mast,
            'completion_rate': b_comp,
        })

    def _series_delta(series):
        real = [v for v in series if v is not None]
        if len(real) < 2:
            return None
        return round(real[-1] - real[0], 1)

    delta_grade = _series_delta(spark_grade)
    delta_mast = _series_delta(spark_mastery)
    delta_comp = _series_delta(spark_comp)

    kpis = {
        'campus_avg_grade': {
            'value': campus_avg,
            'unit': 'pts',
            'delta': delta_grade,
            'is_positive_good': True,
            'subtitle': 'Overall subject assessment score',
            'sparkline': spark_grade,
        },
        'concept_mastery_rate': {
            'value': mastery_rate,
            'is_available': mastery_rate is not None,
            'unit': '%',
            'delta': delta_mast,
            'is_positive_good': True,
            'subtitle': 'Concepts at or above 75% mastery',
            'sparkline': spark_mastery,
        },
        'pass_rate': {
            'value': pass_rate,
            'is_available': pass_rate is not None,
            'unit': '%',
            'delta': None,
            'is_positive_good': True,
            'subtitle': f'Grades at or above {int(_pass_thresh)}%',
            'sparkline': [],
        },
        'curriculum_completion': {
            'value': completion_rate,
            'unit': '%',
            'delta': delta_comp,
            'is_positive_good': True,
            'subtitle': 'Laboratories passed / assigned',
            'sparkline': spark_comp,
        },
    }

    # 3. Real Outcome Distribution (Donut Chart & Breakdown Tiers)
    student_scores = defaultdict(list)
    for grd in inst_grades:
        if grd.final_grade is not None:
            student_scores[grd.student_id].append(float(grd.final_grade))

    student_means = [sum(scores) / len(scores) for scores in student_scores.values()]
    evaluated_count = len(student_means)
    total_eval = max(evaluated_count, 1)

    c_exc = sum(1 for s in student_means if s >= 80.0)
    c_good = sum(1 for s in student_means if 65.0 <= s < 80.0)
    c_avg = sum(1 for s in student_means if 50.0 <= s < 65.0)
    c_below = sum(1 for s in student_means if 35.0 <= s < 50.0)
    c_risk = sum(1 for s in student_means if s < 35.0)

    distribution = {
        'total_students': total_students_count,
        'tiers': [
            {'name': 'Excellent', 'range': '≥80', 'count': c_exc, 'percentage': round((c_exc / total_eval) * 100.0, 1), 'color': '#10b981'},
            {'name': 'Good', 'range': '65–79', 'count': c_good, 'percentage': round((c_good / total_eval) * 100.0, 1), 'color': '#059669'},
            {'name': 'Average', 'range': '50–64', 'count': c_avg, 'percentage': round((c_avg / total_eval) * 100.0, 1), 'color': '#f59e0b'},
            {'name': 'Below Avg', 'range': '35–49', 'count': c_below, 'percentage': round((c_below / total_eval) * 100.0, 1), 'color': '#f97316'},
            {'name': 'At Risk', 'range': '<35', 'count': c_risk, 'percentage': round((c_risk / total_eval) * 100.0, 1), 'color': '#ef4444'},
        ],
    }

    # 4. Real Curriculum Learning Outcomes Rollup (Table) — batched queries (eliminates 4*N N+1)
    all_sub_ids = [sub.id for sub in all_subjects]
    ss_by_sub = {}
    all_sec_ids_for_subs = set()
    if all_sub_ids:
        for _ss in SectionSubject.query.filter(SectionSubject.subject_id.in_(all_sub_ids)).all():
            ss_by_sub.setdefault(_ss.subject_id, []).append(_ss.section_id)
            if _ss.section_id:
                all_sec_ids_for_subs.add(_ss.section_id)
    sec_stu_counts = dict(
        db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
        .filter(SectionStudent.section_id.in_(list(all_sec_ids_for_subs)))
        .group_by(SectionStudent.section_id)
        .all()
    ) if all_sec_ids_for_subs else {}
    exps_by_sub = {}
    all_exp_ids_for_subs = []
    if all_sub_ids:
        for _e in Experiment.query.filter(Experiment.subject_id.in_(all_sub_ids)).all():
            exps_by_sub.setdefault(_e.subject_id, []).append(_e.id)
            all_exp_ids_for_subs.append(_e.id)
    grades_by_exp = {}
    if all_exp_ids_for_subs:
        for _gr in Grade.query.filter(Grade.experiment_id.in_(all_exp_ids_for_subs), Grade.final_grade.isnot(None)).all():
            grades_by_exp.setdefault(_gr.experiment_id, []).append(_gr)

    subject_results = []
    for sub in all_subjects:
        c = (sub.code or '').strip()
        dept_name = dept_map.get(sub.department_id, 'Unassigned')

        sec_ids = list(set(ss_by_sub.get(sub.id, [])))
        enrolled = sum(sec_stu_counts.get(sid, 0) for sid in sec_ids)

        exp_ids = exps_by_sub.get(sub.id, [])
        sub_exps = exp_ids
        sub_grades = [gr for eid in exp_ids for gr in grades_by_exp.get(eid, [])]

        if sub_grades:
            vals = [float(grd.final_grade) for grd in sub_grades]
            sub_avg = round(sum(vals) / len(vals), 1)
            passed = sum(1 for v in vals if v >= _pass_thresh)
            sub_mastery = round((passed / len(vals)) * 100.0, 1)
            completed_count = sum(1 for v in vals if v >= _pass_thresh)
            sub_completion = round(min(100.0, (completed_count / max(enrolled * max(len(sub_exps), 1), 1)) * 100.0), 1) if enrolled else 0.0

            # 5-interval trend (keep gaps as None instead of fabricating flat sub_avg)
            sub_step = max(1, days // 5)
            trend_curve = []
            for t_idx in range(5):
                t_s = now - timedelta(days=(4 - t_idx) * sub_step)
                t_e = t_s + timedelta(days=sub_step)
                t_vals = [float(grd.final_grade) for grd in sub_grades if (grd.graded_at or grd.created_at) and t_s <= (grd.graded_at or grd.created_at) <= t_e]
                trend_curve.append(round(sum(t_vals) / len(t_vals), 1) if t_vals else None)
        else:
            sub_avg = 0.0
            sub_mastery = 0.0
            sub_completion = 0.0
            trend_curve = [0.0] * 5

        sub_diff = round(max(0.1, min(1.0, 1.0 - (sub_avg / 100.0) * 0.5)), 2) if sub_avg > 0 else 0.5

        subject_results.append({
            'subject_id': sub.id,
            'subject_name': sub.name,
            'code': sub.code or 'SUB',
            'department_name': dept_name,
            'enrolled_count': enrolled,
            'avg_grade': sub_avg,
            'mastery_rate': sub_mastery,
            'completion_rate': sub_completion,
            'difficulty_index': sub_diff,
            'trend': trend_curve,
        })

    subject_results.sort(key=lambda s: (s['enrolled_count'], s['avg_grade']), reverse=True)

    summary = {
        'campus_avg_grade': campus_avg,
        'campus_mastery_rate': mastery_rate,
        'campus_completion_rate': completion_rate,
    }

    return jsonify({
        'kpis': kpis,
        'trend': trend_points,
        'distribution': distribution,
        'subjects': subject_results,
        'summary': summary,
        'institution_pass_rate_pct': pass_rate,
        'total_graded_records': len(inst_grades),
        'generated_at': datetime.utcnow().isoformat(),
    }), 200


@institution_bp.route('/analytics/config', methods=['GET', 'PUT'])
@require_role('institution_admin')
def analytics_config_endpoint():
    """
    Get or customize institution analytics weights and risk thresholds.
    """
    from app.analytics.config import get_analytics_config, save_analytics_config

    iid = g.institution_id
    if request.method == 'GET':
        return jsonify({'config': get_analytics_config(iid)}), 200

    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    elif not isinstance(payload, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    try:
        updated = save_analytics_config(iid, payload)
        return jsonify({'message': 'Analytics configuration updated.', 'config': updated}), 200
    except ValueError as e:
        return jsonify({'error': str(e)}), 400




@institution_bp.route('/analytics/academic-years-compare', methods=['GET'])
@require_role('institution_admin')
def analytics_academic_years_compare():
    """
    Year-over-Year academic comparison across ALL AcademicYears (active & archived).
    Uses canonical formulas (ATT_CREDIT_MAP, AnalyticsConfig.pass_threshold,
    CodeAttempt.is_final_submission completion, and compute_student_risk).
    """
    from flask import g, jsonify
    from app.models.academic import AcademicYear, Batch, Section, SectionStudent, SectionSubject
    from app.models.session import LabSession, SessionAttendance
    from app.models.grading import Grade
    from app.models.submission import CodeAttempt
    from app.models.experiment import Experiment
    from app.analytics.completion import ATT_CREDIT_MAP
    from app.analytics.config import get_analytics_config
    from app.analytics.metrics import batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk

    iid = g.institution_id
    cfg = get_analytics_config(iid)
    pass_thresh = float(cfg.get('pass_threshold', 50.0))

    years = AcademicYear.query.filter_by(institution_id=iid).order_by(AcademicYear.year_label.asc()).all()
    if not years:
        return jsonify({'years': [], 'pass_threshold': pass_thresh}), 200

    all_batches = Batch.query.filter_by(institution_id=iid).all()
    batches_by_year = {}
    for b in all_batches:
        batches_by_year.setdefault(b.year_id, []).append(b.id)

    all_sections = Section.query.filter_by(institution_id=iid).all()
    secs_by_batch = {}
    for s in all_sections:
        secs_by_batch.setdefault(s.batch_id, []).append(s.id)

    all_sec_ids = [s.id for s in all_sections]
    sec_stu_by_sec = {}
    if all_sec_ids:
        for ss_link in SectionStudent.query.filter(SectionStudent.section_id.in_(all_sec_ids)).all():
            sec_stu_by_sec.setdefault(ss_link.section_id, []).append(ss_link.student_id)

    all_ss_rows = SectionSubject.query.filter(
        SectionSubject.institution_id == iid,
        SectionSubject.section_id.in_(all_sec_ids),
    ).all() if all_sec_ids else []
    ss_by_sec = {}
    for r in all_ss_rows:
        ss_by_sec.setdefault(r.section_id, []).append(r)

    all_ss_ids = [r.id for r in all_ss_rows]
    all_sess_rows = LabSession.query.filter(
        LabSession.institution_id == iid,
        LabSession.section_subject_id.in_(all_ss_ids),
        LabSession.status != 'cancelled',
    ).all() if all_ss_ids else []
    sess_by_ss = {}
    for s in all_sess_rows:
        sess_by_ss.setdefault(s.section_subject_id, []).append(s)

    all_sess_ids = [s.id for s in all_sess_rows]
    atts_by_sess = {}
    if all_sess_ids:
        for a in SessionAttendance.query.filter(SessionAttendance.session_id.in_(all_sess_ids)).all():
            atts_by_sess.setdefault(a.session_id, []).append(a)

    all_subj_ids = list({r.subject_id for r in all_ss_rows if r.subject_id})
    all_exps = Experiment.query.filter(
        Experiment.institution_id == iid,
        Experiment.subject_id.in_(all_subj_ids),
        Experiment.is_published.is_(True),
    ).all() if all_subj_ids else []
    exps_by_subj = {}
    exp_weight_map = {}
    for e in all_exps:
        exps_by_subj.setdefault(e.subject_id, []).append(e)
        exp_weight_map[e.id] = float(e.weightage) if (e.weightage and e.weightage > 0) else 1.0

    from app.models.exam import Exam
    exam_weight_map = {
        ex.id: (float(ex.grade_weight) * 100.0 if (ex.grade_weight and ex.grade_weight > 0) else 1.0)
        for ex in Exam.query.filter_by(institution_id=iid).all()
    }

    rows = []
    for yr in years:
        b_ids = batches_by_year.get(yr.id, [])
        sec_ids = []
        for bid in b_ids:
            sec_ids.extend(secs_by_batch.get(bid, []))

        sids_set = set()
        ss_rows = []
        for sid in sec_ids:
            sids_set.update(sec_stu_by_sec.get(sid, []))
            ss_rows.extend(ss_by_sec.get(sid, []))
        sids = list(sids_set)
        ss_ids = [r.id for r in ss_rows]
        subj_ids = list({r.subject_id for r in ss_rows if r.subject_id})

        # Sessions & canonical weighted attendance
        sess_rows = []
        for ss_id in ss_ids:
            sess_rows.extend(sess_by_ss.get(ss_id, []))
        sess_ids = [s.id for s in sess_rows]
        atts = []
        for s_id in sess_ids:
            atts.extend(atts_by_sess.get(s_id, []))
        if atts:
            att_rate = round(
                (sum(ATT_CREDIT_MAP.get((a.status or 'absent').lower(), 0.0) for a in atts) / len(atts)) * 100.0,
                1,
            )
        else:
            att_rate = None

        # Grades (experiment & exam, weightage-weighted to match metrics.py)
        exp_ids = [e.id for subj_id in subj_ids for e in exps_by_subj.get(subj_id, [])]

        g_q = Grade.query.filter(
            Grade.student_id.in_(sids),
            Grade.final_grade.isnot(None),
        ) if sids else Grade.query.filter(False)
        if sess_ids:
            g_q = g_q.filter(
                db.or_(
                    Grade.session_id.in_(sess_ids),
                    db.and_(
                        Grade.session_id.is_(None),
                        db.or_(Grade.experiment_id.in_(exp_ids), Grade.exam_id.isnot(None)) if exp_ids else Grade.exam_id.isnot(None),
                    ),
                )
            )
        elif exp_ids:
            g_q = g_q.filter(db.or_(Grade.experiment_id.in_(exp_ids), Grade.exam_id.isnot(None)))
        elif not sids:
            g_q = g_q.filter(False)
        sess_dates = [s.scheduled_at for s in sess_rows if s.scheduled_at]
        yr_start = (min(sess_dates) - timedelta(days=45)) if sess_dates else (yr.created_at or (datetime.utcnow() - timedelta(days=365)))
        yr_end = (max(sess_dates) + timedelta(days=45)) if sess_dates else (datetime.utcnow() + timedelta(days=1))
        if sess_dates and len(years) > 1:
            g_q = g_q.filter(
                db.or_(
                    Grade.session_id.in_(sess_ids) if sess_ids else db.literal(False),
                    db.and_(Grade.created_at >= yr_start, Grade.created_at <= yr_end),
                )
            )
        g_rows = g_q.all() if sids else []
        scores = []
        w_sum = 0.0
        weighted_sum = 0.0
        for gr in g_rows:
            sc = max(0.0, min(100.0, float(gr.final_grade)))
            if gr.experiment_id and gr.experiment_id in exp_weight_map:
                w = exp_weight_map[gr.experiment_id]
            elif getattr(gr, 'exam_id', None) and gr.exam_id in exam_weight_map:
                w = exam_weight_map[gr.exam_id]
            else:
                w = 1.0
            scores.append(sc)
            weighted_sum += sc * w
            w_sum += w
        avg_score = round(weighted_sum / w_sum, 1) if (scores and w_sum > 0) else None
        pass_rate = round((sum(1 for sc in scores if sc >= pass_thresh) / len(scores)) * 100.0, 1) if scores else None

        # Completion rate (distinct final submissions / (students * experiments))
        if sids and exp_ids:
            finals = db.session.query(CodeAttempt.student_id, CodeAttempt.experiment_id).filter(
                CodeAttempt.student_id.in_(sids),
                CodeAttempt.experiment_id.in_(exp_ids),
                CodeAttempt.is_final_submission.is_(True),
            ).distinct().count()
            completion_rate = round(min(100.0, (finals / max(1, len(sids) * len(exp_ids))) * 100.0), 1)
        else:
            completion_rate = None

        # At-risk % using the academic year's actual date window
        at_risk_pct = None
        if sids:
            atomic = batch_student_atomic_metrics(sids, iid, yr_start, yr_end)
            measured = 0
            at_risk = 0
            for sid in sids:
                r = compute_student_risk(atomic.get(sid, {}), cfg)
                if isinstance(r.get('risk_score'), (int, float)):
                    measured += 1
                    if r.get('risk_band') in ('critical', 'high'):
                        at_risk += 1
            if measured > 0:
                at_risk_pct = round((at_risk / measured) * 100.0, 1)

        rows.append({
            'id': yr.id,
            'name': yr.year_label,
            'year_label': yr.year_label,
            'is_active': bool(yr.is_active),
            'is_current': bool(yr.is_active),
            'is_archived': not bool(yr.is_active),
            'created_at': yr.created_at.isoformat() if yr.created_at else None,
            'batches': len(b_ids),
            'sections': len(sec_ids),
            'students': len(sids),
            'sessions': len(sess_rows),
            'avg_score': avg_score,
            'pass_rate': pass_rate,
            'attendance_rate': att_rate,
            'completion_rate': completion_rate,
            'at_risk_pct': at_risk_pct,
        })

    return jsonify({'years': rows, 'pass_threshold': pass_thresh}), 200


@institution_bp.route('/analytics/section-detail/<section_id>', methods=['GET'])
@require_role('institution_admin')
def analytics_section_detail(section_id):
    """
    Real Section Drilldown payload (replaces broken Section -> Student360 click).
    Returns section KPIs, Lab vs Exam split, subject rollup, and student roster.
    """
    from flask import g, request, jsonify
    from app.models.academic import Section, Batch, Department, SectionStudent, SectionSubject
    from app.models.subject import Subject
    from app.models.grading import Grade
    from app.models.experiment import Experiment
    from app.analytics.metrics import resolve_window, batch_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.analytics.config import get_analytics_config

    iid = g.institution_id
    sec = Section.query.filter_by(id=section_id, institution_id=iid).first()
    if not sec:
        return jsonify({'error': 'Section not found'}), 404

    date_from, date_to, days = resolve_window(
        request.args.get('from'), request.args.get('to'), request.args.get('days')
    )
    cfg = get_analytics_config(iid)
    pass_thresh = float(cfg.get('pass_threshold', 50.0))

    batch = db.session.get(Batch, sec.batch_id) if sec.batch_id else None
    dept = db.session.get(Department, batch.department_id) if (batch and batch.department_id) else None

    sids = [ss.student_id for ss in SectionStudent.query.filter_by(section_id=sec.id).all()]
    students = User.query.filter(User.id.in_(sids), User.institution_id == iid).all() if sids else []
    sids = [u.id for u in students]

    # Subjects & sessions in this section (scope both atomic metrics and grades strictly to this section)
    ss_rows_pre = SectionSubject.query.filter_by(section_id=sec.id, institution_id=iid).all()
    sec_subj_ids = [r.subject_id for r in ss_rows_pre if r.subject_id]
    sec_exp_ids = [
        e.id for e in Experiment.query.filter(
            Experiment.institution_id == iid,
            Experiment.subject_id.in_(sec_subj_ids),
        ).all()
    ] if sec_subj_ids else []
    # Auto-expand date window if section belongs to an archived academic year
    if batch and batch.year_id:
        from app.models.academic import AcademicYear
        yr_obj = db.session.get(AcademicYear, batch.year_id)
        if yr_obj and not bool(yr_obj.is_active) and not request.args.get('from'):
            date_from = datetime.utcnow() - timedelta(days=3650)

    sec_ss_ids = [r.id for r in ss_rows_pre]
    sec_sess_ids = [
        r[0] for r in db.session.query(LabSession.id).filter(
            LabSession.institution_id == iid,
            LabSession.section_subject_id.in_(sec_ss_ids),
        ).all()
    ] if sec_ss_ids else []

    atomic = (
        batch_student_atomic_metrics(
            sids, iid, date_from, date_to,
            experiment_ids=sec_exp_ids,
            session_ids=sec_sess_ids,
        )
        if sids else {}
    )

    # Lab vs Exam grade split scoped strictly to this section's experiments & window
    g_q = Grade.query.filter(
        Grade.student_id.in_(sids),
        Grade.final_grade.isnot(None),
        Grade.created_at >= date_from,
        Grade.created_at <= date_to,
    ) if sids else Grade.query.filter(False)
    if sec_sess_ids:
        g_q = g_q.filter(
            db.or_(
                Grade.session_id.in_(sec_sess_ids),
                db.and_(
                    Grade.session_id.is_(None),
                    db.or_(Grade.experiment_id.in_(sec_exp_ids), Grade.exam_id.isnot(None)) if sec_exp_ids else Grade.exam_id.isnot(None),
                ),
            )
        )
    elif sec_exp_ids:
        g_q = g_q.filter(db.or_(Grade.experiment_id.in_(sec_exp_ids), Grade.exam_id.isnot(None)))
    g_rows = g_q.all() if sids else []
    lab_scores = [float(gr.final_grade) for gr in g_rows if gr.experiment_id is not None]
    exam_scores = [float(gr.final_grade) for gr in g_rows if gr.exam_id is not None]
    all_scores = lab_scores + exam_scores

    roster = []
    at_risk_cnt = 0
    att_vals = []
    for u in students:
        am = atomic.get(u.id, {})
        rk = compute_student_risk(am, cfg)
        g_val = am.get('grade_avg', {}).get('value')
        a_val = am.get('attendance_rate', {}).get('value')
        m_val = am.get('mastery_avg', {}).get('value')
        if a_val is not None:
            att_vals.append(a_val)
        if rk.get('risk_band') in ('critical', 'high'):
            at_risk_cnt += 1
        roster.append({
            'student_id': u.id,
            'full_name': u.full_name,
            'roll_number': u.roll_number or u.email.split('@')[0],
            'email': u.email,
            'grade_avg': g_val,
            'attendance_rate': a_val,
            'mastery_avg': m_val,
            'risk_score': rk.get('risk_score'),
            'risk_band': rk.get('risk_band', 'unknown'),
        })
    roster.sort(key=lambda r: (r['risk_score'] is not None, r['risk_score'] or 0.0), reverse=True)

    # Subjects in this section
    ss_rows = SectionSubject.query.filter_by(section_id=sec.id, institution_id=iid).all()
    subj_ids = [r.subject_id for r in ss_rows if r.subject_id]
    subjs = {s.id: s for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()} if subj_ids else {}
    instr_ids = [r.instructor_id for r in ss_rows if r.instructor_id]
    instrs = {u.id: u.full_name for u in User.query.filter(User.id.in_(instr_ids)).all()} if instr_ids else {}

    subject_list = []
    for r in ss_rows:
        sb = subjs.get(r.subject_id)
        if not sb:
            continue
        exp_ids = [e.id for e in Experiment.query.filter_by(subject_id=sb.id, institution_id=iid).all()]
        sg = [float(gr.final_grade) for gr in g_rows if gr.experiment_id in exp_ids] if exp_ids else []
        subject_list.append({
            'subject_id': sb.id,
            'name': sb.name,
            'code': sb.code or '',
            'instructor_name': instrs.get(r.instructor_id, 'Unassigned'),
            'avg_score': round(sum(sg) / len(sg), 1) if sg else None,
            'pass_rate': round((sum(1 for sc in sg if sc >= pass_thresh) / len(sg)) * 100.0, 1) if sg else None,
            'graded_count': len(sg),
        })

    return jsonify({
        'section': {
            'id': sec.id,
            'name': sec.name,
            'batch_name': batch.name if batch else None,
            'department_name': dept.name if dept else None,
            'student_count': len(sids),
        },
        'kpis': {
            'avg_score': round(sum(all_scores) / len(all_scores), 1) if all_scores else None,
            'lab_avg': round(sum(lab_scores) / len(lab_scores), 1) if lab_scores else None,
            'exam_avg': round(sum(exam_scores) / len(exam_scores), 1) if exam_scores else None,
            'lab_count': len(lab_scores),
            'exam_count': len(exam_scores),
            'pass_rate': round((sum(1 for sc in all_scores if sc >= pass_thresh) / len(all_scores)) * 100.0, 1) if all_scores else None,
            'attendance_rate': round(sum(att_vals) / len(att_vals), 1) if att_vals else None,
            'at_risk_count': at_risk_cnt,
            'pass_threshold': pass_thresh,
        },
        'subjects': subject_list,
        'students': roster,
    }), 200


@institution_bp.route('/analytics/snapshots/run', methods=['POST'])
@require_role('institution_admin')
def run_snapshots_endpoint():
    """
    Manual trigger to execute daily metric snapshot and optional history backfill.
    """
    from app.analytics.snapshots import record_daily_snapshot_for_institution, backfill_snapshots

    iid = g.institution_id
    do_backfill = request.args.get('backfill', 'false').lower() in ('true', '1')
    try:
        backfill_days = max(1, min(90, int(request.args.get('days', 14) or 14)))
    except (TypeError, ValueError):
        backfill_days = 14

    if do_backfill:
        res = backfill_snapshots(iid, days=backfill_days)
        return jsonify({'message': f'Backfilled {len(res)} daily snapshots.', 'results': res}), 200

    res = record_daily_snapshot_for_institution(iid)
    return jsonify({'message': 'Daily snapshot recorded successfully.', 'result': res}), 200


@institution_bp.route('/analytics/student-360/<student_id>', methods=['GET'])
@require_role('institution_admin')
def student_360_profile(student_id):
    """
    Student 360 Holistic Dossier:
    Returns complete profile, academic history (all years/semesters/sections),
    per-subject breakdown, risk score & explainability (with AnalyticsConfig +
    prior-snapshot trend), KPI badges (mastery, institution & platform rank,
    subject-scoped completion), concept mastery radar, grades (labs + exams),
    standalone exam attempts, individual/self-paced practice courses & XP,
    proctoring integrity timeline, attendance history, and 30-day trends.
    """
    from collections import defaultdict
    from datetime import date as _date
    from sqlalchemy import or_
    from app.analytics.config import get_analytics_config
    from app.analytics.metrics import compute_student_atomic_metrics
    from app.analytics.risk import compute_student_risk
    from app.models.knowledge import ConceptMastery
    from app.models.grading import Grade
    from app.models.exam import Exam, ExamAttempt
    from app.models.session import LabSession, SessionAttendance
    from app.models.proctor_event import ProctorEvent
    from app.models.analytics_snapshot import StudentMetricSnapshot
    from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
    from app.models.practice import (
        PracticeSubmission, StudyPlan, StudyPlanProgress,
        StudentXP, StudentBadge, PlatformRating,
    )

    iid = g.institution_id
    student = User.query.filter_by(id=student_id, institution_id=iid).first_or_404()
    cfg = get_analytics_config(iid)

    # ── 1. Academic affiliations & full multi-year enrollment history ─────────
    dept = Department.query.get(student.department_id) if student.department_id else None
    enrollment_rows = (
        db.session.query(SectionStudent, Section, Batch, AcademicYear, Department)
        .join(Section, Section.id == SectionStudent.section_id)
        .outerjoin(Batch, Batch.id == Section.batch_id)
        .outerjoin(AcademicYear, AcademicYear.id == Batch.year_id)
        .outerjoin(Department, Department.id == Batch.department_id)
        .filter(SectionStudent.student_id == student_id, Section.institution_id == iid)
        .order_by(
            AcademicYear.is_active.desc(),
            Section.is_active.desc(),
            SectionStudent.enrolled_at.desc(),
        )
        .all()
    )

    enrolled_section_ids = [sec.id for _, sec, _, _, _ in enrollment_rows]
    ss_rows = []
    if enrolled_section_ids:
        ss_rows = (
            db.session.query(SectionSubject, Subject, User)
            .join(Subject, Subject.id == SectionSubject.subject_id)
            .outerjoin(User, User.id == SectionSubject.instructor_id)
            .filter(
                SectionSubject.institution_id == iid,
                SectionSubject.section_id.in_(enrolled_section_ids),
            )
            .all()
        )

    ss_by_section = defaultdict(list)
    for ss, subj, inst in ss_rows:
        ss_by_section[ss.section_id].append((ss, subj, inst))

    academic_history = []
    for idx, (ss_link, sec, batch, acad_year, sec_dept) in enumerate(enrollment_rows):
        is_current = idx == 0
        sec_subjects = [
            {
                'section_subject_id': ss.id,
                'subject_id': subj.id,
                'subject_name': subj.name,
                'subject_code': subj.code,
                'subject_color': getattr(subj, 'color', None),
                'instructor_name': inst.full_name if inst else None,
            }
            for ss, subj, inst in ss_by_section.get(sec.id, [])
        ]
        academic_history.append({
            'section_id': sec.id,
            'section_name': sec.name,
            'section_code': getattr(sec, 'section_code', None),
            'batch_id': batch.id if batch else None,
            'batch_name': batch.name if batch else None,
            'program': getattr(batch, 'program', None) if batch else None,
            'academic_year_id': acad_year.id if acad_year else None,
            'academic_year': acad_year.year_label if acad_year else None,
            'is_active_year': bool(acad_year.is_active) if acad_year else bool(sec.is_active),
            'is_current': is_current,
            'department_name': sec_dept.name if sec_dept else (dept.name if dept else None),
            'enrolled_at': ss_link.enrolled_at.isoformat() if ss_link.enrolled_at else None,
            'subjects': sec_subjects,
        })

    current_sec = enrollment_rows[0][1] if enrollment_rows else None
    current_batch = enrollment_rows[0][2] if enrollment_rows else None
    current_year = enrollment_rows[0][3] if enrollment_rows else None
    section_name = current_sec.name if current_sec else '—'
    section_id = current_sec.id if current_sec else None

    # ── 2. Canonical atomic metrics & risk (with AnalyticsConfig + prev_risk) ─
    from app.analytics.metrics import resolve_window as _res_s360_win
    w_start, w_end, _ = _res_s360_win(
        request.args.get('from'),
        request.args.get('to'),
        request.args.get('days', 30),
    )
    metrics = compute_student_atomic_metrics(
        student_id,
        iid,
        window_start=w_start,
        window_end=w_end,
        min_sample_size=cfg.get('min_sample_size', 3),
        halflife_days=cfg.get('mastery_halflife_days', 30),
    )

    today = _date.today()
    prev_snap = (
        StudentMetricSnapshot.query.filter(
            StudentMetricSnapshot.student_id == student_id,
            StudentMetricSnapshot.institution_id == iid,
            StudentMetricSnapshot.section_subject_id.is_(None),
            StudentMetricSnapshot.snapshot_date < today,
        )
        .order_by(StudentMetricSnapshot.snapshot_date.desc())
        .first()
    )
    prev_risk_score = None
    if prev_snap and isinstance(prev_snap.metrics, dict):
        prev_r = (prev_snap.metrics.get('risk') or {}).get('risk_score')
        if prev_r is not None and not isinstance(prev_r, bool):
            try:
                prev_risk_score = float(prev_r)
            except (TypeError, ValueError):
                prev_risk_score = None

    risk_info = compute_student_risk(metrics, config=cfg, previous_risk=prev_risk_score)

    # ── 3. Concept masteries for Radar Chart (institution-scoped, active) ────
    masteries = (
        ConceptMastery.query.filter(
            ConceptMastery.student_id == student_id,
            ConceptMastery.institution_id == iid,
            ConceptMastery.experiment_count > 0,
            ConceptMastery.mastery_score.isnot(None),
        )
        .order_by(ConceptMastery.mastery_score.desc())
        .all()
    )
    from app.analytics.metrics import normalize_mastery_pct
    radar_data = [
        {
            'concept': m.concept,
            'mastery_score': round(normalize_mastery_pct(m.mastery_score), 1),
            'attempts': int(m.experiment_count or 0),
            'last_practiced': m.last_updated.isoformat() if m.last_updated else None,
        }
        for m in masteries
    ]

    # ── 4. Grades (Experiments + Standalone Exams) ───────────────────────────
    ExpSubject = db.aliased(Subject)
    ExamSubject = db.aliased(Subject)
    grade_rows = (
        db.session.query(Grade, Experiment, Exam, ExpSubject, ExamSubject)
        .outerjoin(Experiment, Experiment.id == Grade.experiment_id)
        .outerjoin(Exam, Exam.id == Grade.exam_id)
        .outerjoin(ExpSubject, ExpSubject.id == Experiment.subject_id)
        .outerjoin(ExamSubject, ExamSubject.id == Exam.subject_id)
        .filter(
            Grade.student_id == student_id,
            or_(
                Experiment.institution_id == iid,
                Exam.institution_id == iid,
            ),
        )
        .order_by(Grade.created_at.desc())
        .all()
    )

    grades_data = []
    subject_grade_buckets = defaultdict(list)
    graded_exp_ids = set()
    for g_row, exp, ex, exp_subj, ex_subj in grade_rows:
        is_exam = bool(g_row.exam_id and ex is not None)
        subj = ex_subj if is_exam else exp_subj
        title = ex.title if is_exam else (exp.title if exp else 'Assessment')
        item_type = (ex.exam_type or 'exam') if is_exam else (exp.experiment_type if exp and exp.experiment_type else 'lab')
        pass_threshold = float(ex.pass_threshold if is_exam and ex.pass_threshold is not None else 40.0)
        final_pct = round(float(g_row.final_grade), 1) if g_row.final_grade is not None else None

        if g_row.experiment_id and g_row.final_grade is not None:
            graded_exp_ids.add(g_row.experiment_id)

        if subj and final_pct is not None:
            w = float(ex.grade_weight) * 100.0 if (is_exam and ex.grade_weight and ex.grade_weight > 0) else (
                float(exp.weightage) if (exp and exp.weightage and exp.weightage > 0) else 1.0
            )
            subject_grade_buckets[subj.id].append((final_pct, w))

        grades_data.append({
            'id': g_row.id,
            'experiment_id': g_row.experiment_id,
            'exam_id': g_row.exam_id,
            'assessment_kind': 'exam' if is_exam else 'experiment',
            'subject_id': subj.id if subj else None,
            'subject_name': subj.name if subj else '—',
            'subject_code': subj.code if subj else None,
            'title': title,
            'type': item_type,
            'final_grade': final_pct if final_pct is not None else 0.0,
            'max_marks': 100.0,
            'auto_grade': round(float(g_row.auto_grade), 1) if g_row.auto_grade is not None else None,
            'manual_grade': round(float(g_row.manual_grade), 1) if g_row.manual_grade is not None else None,
            'viva_score': round(float(g_row.viva_grade), 1) if g_row.viva_grade is not None else None,
            'quality_score': round(float(g_row.code_quality_grade), 1) if g_row.code_quality_grade is not None else None,
            'hint_penalty': round(float(g_row.hint_deduction), 1) if g_row.hint_deduction is not None else None,
            'is_passing': bool(final_pct is not None and final_pct >= pass_threshold),
            'graded_at': (g_row.graded_at or g_row.created_at).isoformat() if (g_row.graded_at or g_row.created_at) else None,
        })

    # ── 5. Standalone Exam Attempts ──────────────────────────────────────────
    exam_attempt_rows = (
        db.session.query(ExamAttempt, Exam, Subject)
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .outerjoin(Subject, Subject.id == Exam.subject_id)
        .filter(ExamAttempt.student_id == student_id, Exam.institution_id == iid)
        .order_by(ExamAttempt.submitted_at.desc(), ExamAttempt.created_at.desc())
        .all()
    )
    exams_data = []
    subject_exam_scores = defaultdict(list)
    for att, ex, subj in exam_attempt_rows:
        score_val = round(float(att.score), 1) if att.score is not None else None
        if subj and score_val is not None and att.status in ('submitted', 'expired'):
            subject_exam_scores[subj.id].append(score_val)
        exams_data.append({
            'id': att.id,
            'exam_id': ex.id,
            'title': ex.title,
            'exam_type': ex.exam_type or 'mcq',
            'subject_id': subj.id if subj else None,
            'subject_name': subj.name if subj else '—',
            'subject_code': subj.code if subj else None,
            'score': score_val,
            'total_points': round(float(att.total_points or 0.0), 1),
            'max_points': round(float(att.max_points or 0.0), 1),
            'pass_threshold': int(ex.pass_threshold or 40),
            'passed': bool(att.passed),
            'status': att.status or 'submitted',
            'submitted_at': (att.submitted_at or att.created_at).isoformat() if (att.submitted_at or att.created_at) else None,
        })

    # ── 6. Attendance (canonical weighted credits, institution-scoped) ───────
    att_rows_all = (
        db.session.query(SessionAttendance, LabSession, SectionSubject, Subject)
        .join(LabSession, LabSession.id == SessionAttendance.session_id)
        .outerjoin(SectionSubject, SectionSubject.id == LabSession.section_subject_id)
        .outerjoin(Subject, Subject.id == SectionSubject.subject_id)
        .filter(
            SessionAttendance.student_id == student_id,
            LabSession.institution_id == iid,
            LabSession.status != 'cancelled',
        )
        .order_by(LabSession.scheduled_at.desc())
        .all()
    )
    att_weights = {
        'present': 1.0,
        'late': 0.8,
        'partial': 0.6,
        'inactive_present': 0.5,
        'absent': 0.0,
    }
    att_total = len(att_rows_all)
    att_present = sum(1 for a, _, _, _ in att_rows_all if a.status == 'present')
    att_late = sum(1 for a, _, _, _ in att_rows_all if a.status == 'late')
    att_partial = sum(1 for a, _, _, _ in att_rows_all if a.status in ('partial', 'inactive_present'))
    att_absent = sum(1 for a, _, _, _ in att_rows_all if a.status == 'absent')
    att_weighted_sum = sum(att_weights.get(a.status, 0.0) for a, _, _, _ in att_rows_all)
    all_time_att_rate = round(min(100.0, (att_weighted_sum / att_total) * 100.0), 1) if att_total > 0 else None
    # Align KPI & attendance rate with canonical atomic metric when in-window sessions exist
    att_rate = (
        round(float(metrics['attendance_rate']['value']), 1)
        if metrics.get('attendance_rate', {}).get('value') is not None
        else all_time_att_rate
    )

    subject_att_buckets = defaultdict(list)
    for a, s, ss, subj in att_rows_all:
        if subj:
            subject_att_buckets[subj.id].append(a.status)

    attendance_records = [
        {
            'session_id': s.id,
            'session_title': s.title or 'Lab Session',
            'subject_name': subj.name if subj else None,
            'scheduled_at': s.scheduled_at.isoformat() if s.scheduled_at else None,
            'status': a.status,
            'joined_at': a.joined_at.isoformat() if a.joined_at else None,
            'duration_minutes': round((a.total_time_seconds or 0) / 60.0, 1) if a.total_time_seconds else None,
        }
        for a, s, ss, subj in att_rows_all[:50]
    ]

    # ── 7. Subject-scoped Completion & Per-Subject Breakdown ─────────────────
    enrolled_subject_ids = list({subj.id for _, subj, _ in ss_rows})
    if enrolled_subject_ids:
        assigned_exps = Experiment.query.filter(
            Experiment.institution_id == iid,
            Experiment.is_published == True,
            Experiment.subject_id.in_(enrolled_subject_ids),
        ).all()
    else:
        assigned_exps = Experiment.query.filter_by(institution_id=iid, is_published=True).all()

    assigned_exp_ids = {e.id for e in assigned_exps}
    exps_by_subject = defaultdict(list)
    for e in assigned_exps:
        if e.subject_id:
            exps_by_subject[e.subject_id].append(e.id)

    total_experiments = len(assigned_exp_ids)
    completed_experiments = len(graded_exp_ids & assigned_exp_ids) if assigned_exp_ids else len(graded_exp_ids)
    completion_pct = round((completed_experiments / total_experiments * 100.0), 1) if total_experiments > 0 else 0.0

    # Build per-subject breakdown across all enrolled subjects (current first)
    sec_meta_map = {
        sec.id: (sec.name, acad_year.year_label if acad_year else None, idx == 0)
        for idx, (_, sec, _, acad_year, _) in enumerate(enrollment_rows)
    }
    subjects_breakdown = []
    seen_subj_sec = set()
    for ss, subj, inst in ss_rows:
        key = (subj.id, ss.section_id)
        if key in seen_subj_sec:
            continue
        seen_subj_sec.add(key)
        sec_n, yr_label, is_curr = sec_meta_map.get(ss.section_id, ('—', None, False))
        subj_exp_ids = set(exps_by_subject.get(subj.id, []))
        subj_total = len(subj_exp_ids)
        subj_done = len(graded_exp_ids & subj_exp_ids)
        subj_comp_pct = round((subj_done / subj_total) * 100.0, 1) if subj_total > 0 else None

        g_pairs = subject_grade_buckets.get(subj.id, [])
        if g_pairs:
            w_sum = sum(w for _, w in g_pairs)
            subj_avg_grade = round(sum(v * w for v, w in g_pairs) / w_sum, 1) if w_sum > 0 else None
        else:
            subj_avg_grade = None

        ex_scores = subject_exam_scores.get(subj.id, [])
        subj_exam_avg = round(sum(ex_scores) / len(ex_scores), 1) if ex_scores else None

        att_statuses = subject_att_buckets.get(subj.id, [])
        subj_att_total = len(att_statuses)
        subj_att_attended = sum(1 for st in att_statuses if st in ('present', 'late', 'partial', 'inactive_present'))
        subj_att_rate = (
            round(min(100.0, (sum(att_weights.get(st, 0.0) for st in att_statuses) / subj_att_total) * 100.0), 1)
            if subj_att_total > 0 else None
        )

        subjects_breakdown.append({
            'subject_id': subj.id,
            'subject_name': subj.name,
            'subject_code': subj.code,
            'subject_color': getattr(subj, 'color', None),
            'section_id': ss.section_id,
            'section_name': sec_n,
            'academic_year': yr_label,
            'is_current': is_curr,
            'instructor_name': inst.full_name if inst else None,
            'total_assigned': subj_total,
            'completed_count': subj_done,
            'completion_pct': subj_comp_pct,
            'avg_grade': subj_avg_grade,
            'exam_count': len(ex_scores),
            'exam_avg': subj_exam_avg,
            'attendance_rate': subj_att_rate,
            'sessions_attended': subj_att_attended,
            'sessions_total': subj_att_total,
        })
    subjects_breakdown.sort(key=lambda x: (not x['is_current'], x['subject_name']))

    # ── 8. Proctor events (Integrity — institution-scoped) ───────────────────
    proctor_events = (
        ProctorEvent.query.filter_by(student_id=student_id, institution_id=iid)
        .order_by(ProctorEvent.recorded_at.desc())
        .limit(50)
        .all()
    )
    integrity_events = [
        {
            'id': pe.id,
            'session_id': pe.session_id,
            'event_type': pe.event_type,
            'severity': pe.severity or 'medium',
            'recorded_at': pe.recorded_at.isoformat() if pe.recorded_at else None,
            'payload': pe.payload or {},
        }
        for pe in proctor_events
    ]
    sessions_monitored = att_total + len(exams_data)

    # ── 9. Historical trends (latest 30 snapshots in chronological order) ────
    snapshots_desc = (
        StudentMetricSnapshot.query.filter(
            StudentMetricSnapshot.student_id == student_id,
            StudentMetricSnapshot.institution_id == iid,
            StudentMetricSnapshot.section_subject_id.is_(None),
        )
        .order_by(StudentMetricSnapshot.snapshot_date.desc())
        .limit(30)
        .all()
    )
    snapshots = list(reversed(snapshots_desc))

    def _opt_round(val):
        if val is None or isinstance(val, bool):
            return None
        try:
            return round(float(val), 1)
        except (TypeError, ValueError):
            return None

    trend_series = [
        {
            'date': sn.snapshot_date.isoformat(),
            'risk_score': _opt_round(((sn.metrics or {}).get('risk') or {}).get('risk_score')),
            'grade_avg': _opt_round((sn.metrics or {}).get('grade_avg')),
            'mastery_avg': _opt_round((sn.metrics or {}).get('mastery_avg')),
            'attendance_rate': _opt_round((sn.metrics or {}).get('attendance_rate')),
            'focus_avg': _opt_round((sn.metrics or {}).get('focus_avg')),
        }
        for sn in snapshots
    ]

    # ── 10. Institution & Global Platform Rank (consistent formula + active) ─
    total_inst_students = User.query.filter_by(institution_id=iid, role='student', is_active=True).count()
    total_platform_students = User.query.filter_by(role='student', is_active=True).count()

    # Compute comparable all-time average grade across active students
    student_all_time_avg = (
        db.session.query(func.avg(Grade.final_grade))
        .filter(Grade.student_id == student_id, Grade.final_grade.isnot(None))
        .scalar()
    )
    if student_all_time_avg is not None:
        student_cmp = float(student_all_time_avg)
        higher_inst = (
            db.session.query(Grade.student_id)
            .join(User, User.id == Grade.student_id)
            .filter(
                User.institution_id == iid,
                User.role == 'student',
                User.is_active == True,
                Grade.final_grade.isnot(None),
            )
            .group_by(Grade.student_id)
            .having(func.avg(Grade.final_grade) > student_cmp)
            .all()
        )
        inst_rank = len(higher_inst) + 1

        higher_plat = (
            db.session.query(Grade.student_id)
            .join(User, User.id == Grade.student_id)
            .filter(
                User.role == 'student',
                User.is_active == True,
                Grade.final_grade.isnot(None),
            )
            .group_by(Grade.student_id)
            .having(func.avg(Grade.final_grade) > student_cmp)
            .all()
        )
        platform_rank = len(higher_plat) + 1
    else:
        inst_rank = None
        platform_rank = None

    # ── 11. Individual / Self-Paced Practice Courses, Problems & XP ──────────
    xp_row = StudentXP.query.filter_by(student_id=student_id).first()
    xp_dict = xp_row.to_dict() if xp_row else {
        'total_xp': 0, 'level': 1, 'level_name': 'Newcomer',
        'streak_days': 0, 'problems_solved': 0,
        'easy_solved': 0, 'medium_solved': 0, 'hard_solved': 0,
        'current_level_xp': 0, 'next_level_xp': 100,
    }

    # Self-paced PlatformCourse progress
    prog_rows = (
        db.session.query(PlatformProgress, PlatformCourse)
        .join(PlatformCourse, PlatformCourse.id == PlatformProgress.course_id)
        .filter(PlatformProgress.user_id == student_id)
        .all()
    )
    course_map = {}
    course_ids = list({c.id for _, c in prog_rows})
    course_ex_counts = {}
    if course_ids:
        ex_cnt_rows = (
            db.session.query(PlatformExercise.course_id, func.count(PlatformExercise.id))
            .filter(PlatformExercise.course_id.in_(course_ids), PlatformExercise.is_published == True)
            .group_by(PlatformExercise.course_id)
            .all()
        )
        course_ex_counts = {cid: int(cnt) for cid, cnt in ex_cnt_rows}

    for prog, course in prog_rows:
        entry = course_map.setdefault(course.id, {
            'course_id': course.id,
            'slug': course.slug,
            'title': course.title,
            'difficulty': course.difficulty or 'beginner',
            'language': course.language or 'python',
            'solved_count': 0,
            'attempted_count': 0,
            'total_exercises': course_ex_counts.get(course.id, 0),
            'xp_earned': 0,
            'last_activity_at': None,
        })
        entry['attempted_count'] += 1
        if prog.status == 'solved':
            entry['solved_count'] += 1
        entry['xp_earned'] += int(prog.xp_earned or 0)
        ts = prog.solved_at or prog.updated_at or prog.created_at
        if ts and (entry['last_activity_at'] is None or ts.isoformat() > entry['last_activity_at']):
            entry['last_activity_at'] = ts.isoformat()

    practice_courses = []
    for c_entry in course_map.values():
        tot = c_entry['total_exercises'] or c_entry['attempted_count']
        c_entry['total_exercises'] = tot
        c_entry['completion_pct'] = round((c_entry['solved_count'] / tot) * 100.0, 1) if tot > 0 else 0.0
        practice_courses.append(c_entry)
    practice_courses.sort(key=lambda x: (-x['completion_pct'], x['title']))

    # Study plans progress
    plan_rows = (
        db.session.query(StudyPlanProgress, StudyPlan)
        .join(StudyPlan, StudyPlan.id == StudyPlanProgress.plan_id)
        .filter(StudyPlanProgress.student_id == student_id)
        .all()
    )
    study_plans = []
    for sp_prog, sp in plan_rows:
        solved_c = len(sp_prog.solved_slugs or [])
        total_p = int(sp.total_problems or 0)
        study_plans.append({
            'plan_id': sp.id,
            'slug': sp.slug,
            'title': sp.title,
            'difficulty_mix': sp.difficulty_mix or 'Mixed',
            'solved_count': solved_c,
            'total_problems': total_p,
            'completion_pct': round(min(100.0, (solved_c / total_p) * 100.0), 1) if total_p > 0 else 0.0,
            'started_at': sp_prog.started_at.isoformat() if sp_prog.started_at else None,
            'completed_at': sp_prog.completed_at.isoformat() if sp_prog.completed_at else None,
        })

    # Badges & Competitive Rating & Practice Submissions
    badges = [b.to_dict() for b in StudentBadge.query.filter_by(student_id=student_id).order_by(StudentBadge.earned_at.desc()).all()]
    rating_row = PlatformRating.query.filter_by(student_id=student_id).first()
    total_practice_subs = PracticeSubmission.query.filter_by(student_id=student_id, is_run=False).count()
    accepted_practice_subs = PracticeSubmission.query.filter_by(student_id=student_id, is_run=False, status='accepted').count()

    grade_avg_val = metrics.get('grade_avg', {}).get('value')
    if grade_avg_val is None and student_all_time_avg is not None:
        grade_avg_val = float(student_all_time_avg)
    focus_avg_val = metrics.get('focus_avg', {}).get('value')

    return jsonify({
        'student': {
            'id': student.id,
            'full_name': student.full_name,
            'email': student.email,
            'roll_number': student.roll_number or '—',
            'department_id': student.department_id,
            'department_name': dept.name if dept else '—',
            'section_id': section_id,
            'section_name': section_name,
            'batch_name': current_batch.name if current_batch else None,
            'academic_year': current_year.year_label if current_year else None,
            'year_of_study': student.year_of_study,
            'semester': student.semester,
            'profile_pic_url': student.profile_pic_url,
            'is_active': student.is_active,
            'created_at': student.created_at.isoformat() if student.created_at else None,
        },
        'kpis': {
            'current_mastery': round(float(metrics['mastery_avg']['value']), 1) if metrics.get('mastery_avg', {}).get('value') is not None else None,
            'institution_rank': inst_rank,
            'total_institution_students': total_inst_students,
            'platform_rank': platform_rank,
            'total_platform_students': total_platform_students,
            'completion_pct': min(100.0, completion_pct),
            'completed_count': completed_experiments,
            'total_assigned': total_experiments,
            'grade_avg': round(float(grade_avg_val), 1) if grade_avg_val is not None else None,
            'attendance_rate': att_rate,
            'focus_avg': round(float(focus_avg_val), 1) if focus_avg_val is not None else None,
        },
        'risk': risk_info,
        'metrics': metrics,
        'radar': radar_data,
        'grades': grades_data,
        'exams': exams_data,
        'subjects': subjects_breakdown,
        'academic_history': academic_history,
        'practice': {
            'total_xp': xp_dict['total_xp'],
            'level': xp_dict['level'],
            'level_name': xp_dict['level_name'],
            'current_level_xp': xp_dict.get('current_level_xp', 0),
            'next_level_xp': xp_dict.get('next_level_xp'),
            'streak_days': xp_dict['streak_days'],
            'problems_solved': xp_dict['problems_solved'],
            'easy_solved': xp_dict['easy_solved'],
            'medium_solved': xp_dict['medium_solved'],
            'hard_solved': xp_dict['hard_solved'],
            'total_submissions': total_practice_subs,
            'accepted_submissions': accepted_practice_subs,
            'acceptance_rate': round((accepted_practice_subs / total_practice_subs) * 100.0, 1) if total_practice_subs > 0 else None,
            'rating': rating_row.to_dict() if rating_row else None,
            'courses': practice_courses,
            'study_plans': study_plans,
            'badges': badges,
        },
        'attendance': {
            'rate': att_rate,
            'present_count': att_present,
            'late_count': att_late,
            'partial_count': att_partial,
            'absent_count': att_absent,
            'total_count': att_total,
            'records': attendance_records,
        },
        'integrity': {
            'total_violations': len(integrity_events),
            'sessions_monitored': sessions_monitored,
            'integrity_score': round(float(metrics['integrity_score']['value']), 1) if (sessions_monitored > 0 and metrics.get('integrity_score', {}).get('value') is not None) else None,
            'events': integrity_events,
        },
        'trends': trend_series,
    }), 200



# ── Single-record GETs (subject + section-subject) ────────────────────────────

@institution_bp.route('/subjects/<subject_id>', methods=['GET'])
@require_role('institution_admin')
def get_subject(subject_id):
    """Return full detail for one subject belonging to this institution."""
    subject = Subject.query.filter_by(
        id=subject_id, institution_id=g.institution_id
    ).first_or_404()
    return jsonify({'subject': subject.to_dict()}), 200


@institution_bp.route('/section-subjects/<ss_id>', methods=['GET'])
@require_role('institution_admin')
def get_section_subject(ss_id):
    """Return enriched detail for one SectionSubject assignment."""
    ss = SectionSubject.query.filter_by(
        id=ss_id, institution_id=g.institution_id
    ).first_or_404()
    return jsonify({'section_subject': _ss_dict(ss)}), 200





def _send_targeted_announcement(data: dict, institution_id: str = None, actor_id: str = None):
    """
    Core of POST /announcements/targeted. Takes the payload dict (not the raw
    request) and returns (payload, status) so three callers reuse the exact
    same code path — same tenancy filters, notification fan-out, socket
    emission and audit row:
      * the HTTP view (passes g),
      * the agentic-AI apply flow (passes g),
      * the scheduler dispatching due ScheduledAnnouncements (passes the
        stored institution/actor — no request context exists there).
    When institution_id/actor_id are omitted, falls back to g (request context).
    Raises werkzeug HTTPException (e.g. 404 from _own_section) for invalid
    section scope.
    """
    iid      = institution_id or g.institution_id
    actor_id = actor_id or g.user_id

    title      = (data.get('title') or '').strip()
    message    = (data.get('message') or '').strip()
    target     = data.get('target', 'all')

    if not title or not message:
        return {'error': 'title and message are required'}, 400

    query = User.query.filter_by(institution_id=iid, is_active=True)

    if target == 'students':
        query = query.filter_by(role='student')
    elif target == 'instructors':
        query = query.filter_by(role='instructor')

    # ── Optional filters ─────────────────────────────────────────────────────
    dept_id   = data.get('department_id')
    batch_id  = data.get('batch_id')
    acad_year = data.get('academic_year')
    section_id = data.get('section_id')

    if dept_id:
        dept = Department.query.filter_by(id=dept_id, institution_id=iid).first()
        if not dept:
            return {'error': 'department_id not found'}, 404
        query = query.filter_by(department_id=dept_id)

    if batch_id:
        # scope to students enrolled in some section of this batch
        batch_section_ids = [
            s.id for s in Section.query.filter_by(
                institution_id=iid, batch_id=batch_id
            ).all()
        ]
        batch_student_ids = [
            ss.student_id for ss in SectionStudent.query.filter(
                SectionStudent.section_id.in_(batch_section_ids)
            ).all()
        ]
        query = query.filter(User.id.in_(batch_student_ids))

    elif acad_year:
        # Look up all batches in this institution for the given academic year.
        # Batch links to AcademicYear via year_id; year_label is like "2024-2025"
        # and we accept the leading 4-digit year number.
        year_num = str(acad_year)
        year_ids = [
            ay.id for ay in AcademicYear.query.filter_by(institution_id=iid).all()
            if ay.year_label and ay.year_label.startswith(year_num)
        ]
        year_batches = (Batch.query.filter_by(institution_id=iid)
                        .filter(Batch.year_id.in_(year_ids)).all()
                        if year_ids else [])
        year_section_ids = [
            s.id for b in year_batches
            for s in Section.query.filter_by(batch_id=b.id).all()
        ]
        year_student_ids = [
            ss.student_id for ss in SectionStudent.query.filter(
                SectionStudent.section_id.in_(year_section_ids)
            ).all()
        ]
        query = query.filter(User.id.in_(year_student_ids))

    if section_id:
        Section.query.filter_by(id=section_id, institution_id=iid).first_or_404()
        enrolled_ids = [e.student_id for e in SectionStudent.query.filter_by(section_id=section_id).all()]
        query = query.filter(User.id.in_(enrolled_ids))

    users = query.all()
    created = 0
    for user in users:
        db.session.add(Notification(
            user_id=user.id,
            type='announcement',
            title=title,
            message=message,
        ))
        created += 1

    db.session.commit()

    # Socket push after the commit — the announcement is durable before the toast.
    socketio.emit('new_announcement', {
        'title':   title,
        'message': message,
        'from':    'Institution Admin',
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"institution_{iid}")

    scope_desc = '/'.join(filter(None, [
        dept_id and 'dept', batch_id and 'batch', acad_year and f'year:{acad_year}',
        section_id and 'section',
    ])) or target
    _write_audit(actor_id, iid, 'send_announcement', 'announcement',
                 None, f'"{title}" sent to {created} users ({scope_desc})')
    return {'sent_to': created, 'target': target}, 201





# ── Session admin actions (cancel-with-reason, reschedule) ────────────────────

@institution_bp.route('/sessions/<session_id>/cancel', methods=['POST'])
@require_role('institution_admin')
def admin_cancel_session(session_id):
    """
    Admin-side session cancellation with a mandatory reason.
    Notifies enrolled students via SocketIO and creates notifications.

    Body: {reason: 'Lab equipment unavailable'}
    """
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if session.status in ('ended', 'cancelled'):
        return jsonify({'error': f'Session is already {session.status}'}), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    reason = (data.get('reason') or '').strip() if isinstance(data.get('reason'), str) else ''
    if not reason:
        return jsonify({'error': 'reason is required'}), 400

    session.status            = 'cancelled'
    session.ended_at          = datetime.utcnow()
    # Store reason in the title prefix since LabSession has no cancellation_reason column;
    # the audit log also captures the full reason string below.
    if session.title:
        session.title = f'[CANCELLED] {session.title}'

    # Notify enrolled students
    ss = SectionSubject.query.get(session.section_subject_id)
    if ss:
        enrolled = [
            link.student_id for link in SectionStudent.query.filter_by(section_id=ss.section_id).all()
        ]
        for student_id in enrolled:
            db.session.add(Notification(
                user_id=student_id,
                type='session_cancelled',
                title='Lab Session Cancelled',
                message=f'The lab session has been cancelled by the institution. Reason: {reason}',
            ))

    db.session.commit()

    socketio.emit('session_cancelled', {
        'session_id': session_id,
        'reason':     reason,
    }, room=f"session_{session_id}_students")

    _write_audit(g.user_id, g.institution_id, 'cancel_session', 'session',
                 session_id, f'Cancelled session: {reason}')
    return jsonify({'message': 'Session cancelled', 'reason': reason}), 200


@institution_bp.route('/sessions/<session_id>/reschedule', methods=['POST'])
@require_role('institution_admin')
def admin_reschedule_session(session_id):
    """
    Reschedule a cancelled (or scheduled) session to a new time.
    Resets status to 'scheduled' and sets scheduled_at.

    Body: {scheduled_at: 'YYYY-MM-DDTHH:MM:SS', reason?: '...'}
    """
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if session.status == 'ended':
        return jsonify({'error': 'Ended sessions cannot be rescheduled'}), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    new_time_str = data.get('scheduled_at')
    if not new_time_str:
        return jsonify({'error': 'scheduled_at is required (YYYY-MM-DDTHH:MM:SS)'}), 400

    from app.services.session_utils import parse_iso_to_utc, find_session_conflicts
    try:
        new_time = parse_iso_to_utc(new_time_str)
    except ValueError:
        return jsonify({'error': 'scheduled_at must be a valid ISO datetime'}), 400

    if not bool(data.get('force_overlap')):
        ss = SectionSubject.query.get(session.section_subject_id)
        clashes = find_session_conflicts(
            g.institution_id, ss, new_time, session.duration_minutes or 60,
            exclude_session_id=session.id,
        )
        if clashes:
            return jsonify({'error': clashes[0]['reason'], 'conflicts': clashes}), 409

    old_time            = session.scheduled_at
    session.scheduled_at = new_time
    session.status       = 'scheduled'
    session.ended_at     = None
    if session.title and session.title.startswith('[CANCELLED] '):
        session.title = session.title[len('[CANCELLED] '):]

    db.session.commit()

    _write_audit(g.user_id, g.institution_id, 'reschedule_session', 'session',
                 session_id,
                 f'Rescheduled from {old_time.strftime("%Y-%m-%d %H:%M") if old_time else "?"}'
                 f' to {new_time.strftime("%Y-%m-%d %H:%M")}'
                 + (f'. Reason: {data.get("reason")}' if data.get('reason') else ''))
    return jsonify({'message': 'Session rescheduled', 'scheduled_at': new_time.isoformat()}), 200


# ── Bulk user actions ─────────────────────────────────────────────────────────

@institution_bp.route('/users/bulk-action', methods=['POST'])
@require_role('institution_admin')
def bulk_user_action():
    """
    Apply an action to one or more users in batch.

    Body: {
        user_ids: ['...', '...'],
        action: 'deactivate' | 'activate' | 'force_logout'
                | 'change_role' | 'section_assign' | 'delete',
        # action-specific extra fields:
        role?:         'student' | 'instructor',    # for change_role
        section_id?:   '...',                        # for section_assign
    }

    Returns {processed, skipped, errors[]} so the UI can show a summary.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    user_ids = data.get('user_ids', [])
    action   = data.get('action', '')

    valid_actions = ('deactivate', 'activate', 'force_logout',
                     'change_role', 'section_assign', 'delete')
    if action not in valid_actions:
        return jsonify({'error': f'action must be one of: {", ".join(valid_actions)}'}), 400
    MAX_BULK_ACTION_IDS = 200
    if not isinstance(user_ids, list) or not user_ids or not all(isinstance(uid, str) for uid in user_ids):
        return jsonify({'error': 'user_ids must be a non-empty list of user IDs'}), 400
    if len(user_ids) > MAX_BULK_ACTION_IDS:
        return jsonify({'error': f'user_ids exceeds maximum batch size of {MAX_BULK_ACTION_IDS} per request'}), 400

    # Validate all IDs belong to this institution upfront
    users = User.query.filter(
        User.id.in_(user_ids),
        User.institution_id == g.institution_id,
    ).all()
    found_ids = {u.id for u in users}
    not_found = [uid for uid in user_ids if uid not in found_ids]

    # Prevent admin from acting on themselves
    self_attempt = g.user_id in found_ids

    processed = 0
    skipped   = 0
    errors    = []

    # Never allow institution admins to modify platform_admin accounts
    target_users = []
    for u in users:
        if u.role == 'platform_admin':
            errors.append({'user_id': u.id, 'reason': 'Cannot modify a platform administrator account'})
            skipped += 1
            continue
        target_users.append(u)
    users = target_users

    if action == 'deactivate':
        for user in users:
            if user.id == g.user_id:
                skipped += 1; continue
            user.is_active = False
            _apply_force_logout(user)   # invalidate existing tokens too
            processed += 1

    elif action == 'activate':
        inactive_students = [u for u in users if u.role == 'student' and not u.is_active]
        if inactive_students:
            q = student_quota(g.institution_id)
            if q['remaining'] is not None and len(inactive_students) > q['remaining']:
                return jsonify({
                    'error': f"Activating {len(inactive_students)} student(s) exceeds your plan limit ({q['remaining']} seat(s) remaining).",
                    'code': 'quota_exceeded',
                    'quota': q,
                }), 403
        inactive_instructors = [u for u in users if u.role == 'instructor' and not u.is_active]
        if inactive_instructors:
            iq = instructor_quota(g.institution_id)
            if iq['remaining'] is not None and len(inactive_instructors) > iq['remaining']:
                return jsonify({
                    'error': f"Activating {len(inactive_instructors)} instructor(s) exceeds your plan limit ({iq['remaining']} seat(s) remaining).",
                    'code': 'quota_exceeded',
                    'quota': iq,
                }), 403
        for user in users:
            user.is_active = True
            processed += 1

    elif action == 'force_logout':
        for user in users:
            if user.id == g.user_id:
                skipped += 1; continue
            _apply_force_logout(user)
            processed += 1

    elif action == 'change_role':
        new_role = data.get('role')
        if new_role not in ('student', 'instructor'):
            return jsonify({'error': 'role must be "student" or "instructor"'}), 400
        if new_role == 'student':
            converting = [u for u in users if u.id != g.user_id and u.role != 'student' and u.is_active]
            if converting:
                q = student_quota(g.institution_id)
                if q['remaining'] is not None and len(converting) > q['remaining']:
                    return jsonify({
                        'error': f"Converting {len(converting)} user(s) to student exceeds your plan limit ({q['remaining']} seat(s) remaining).",
                        'code': 'quota_exceeded',
                        'quota': q,
                    }), 403
        elif new_role == 'instructor':
            converting = [u for u in users if u.id != g.user_id and u.role != 'instructor' and u.is_active]
            if converting:
                iq = instructor_quota(g.institution_id)
                if iq['remaining'] is not None and len(converting) > iq['remaining']:
                    return jsonify({
                        'error': f"Converting {len(converting)} user(s) to instructor exceeds your plan limit ({iq['remaining']} seat(s) remaining).",
                        'code': 'quota_exceeded',
                        'quota': iq,
                    }), 403
        for user in users:
            if user.id == g.user_id:
                skipped += 1; continue
            old_role = user.role
            user.role = new_role
            if old_role == 'student' and new_role != 'student':
                SectionStudent.query.filter_by(student_id=user.id).delete(synchronize_session=False)
            if old_role != new_role:
                _apply_force_logout(user)
            processed += 1

    elif action == 'section_assign':
        section_id = data.get('section_id')
        if not section_id:
            return jsonify({'error': 'section_id is required for section_assign'}), 400
        _own_section(section_id)
        eligible_ids = []
        for user in users:
            if user.role != 'student':
                errors.append({'user_id': user.id, 'reason': 'Not a student'})
                skipped += 1; continue
            if not user.is_active:
                errors.append({'user_id': user.id, 'reason': 'Inactive student'})
                skipped += 1; continue
            eligible_ids.append(user.id)
        if eligible_ids:
            added_ids, already_ids, cap_err = enroll_students_in_section(section_id, eligible_ids, g.institution_id)
            if cap_err:
                status_code = cap_err.pop('status', 409)
                return jsonify(cap_err), status_code
            processed += len(added_ids)
            skipped += len(already_ids)

    elif action == 'delete':
        from sqlalchemy.exc import IntegrityError
        for user in users:
            if user.id == g.user_id:
                errors.append({'user_id': user.id, 'reason': 'Cannot delete your own account'})
                skipped += 1; continue
            blocker = _user_delete_blockers(user.id)
            if blocker:
                errors.append({'user_id': user.id, 'reason': f'Has {blocker}; deactivate instead'})
                skipped += 1; continue
            try:
                with db.session.begin_nested():
                    SectionStudent.query.filter_by(student_id=user.id).delete()
                    db.session.delete(user)
                    db.session.flush()
                processed += 1
            except IntegrityError:
                errors.append({'user_id': user.id, 'reason': 'Referenced by existing records; deactivate instead'})
                skipped += 1

    db.session.commit()

    # Invalidate JWT cache and emit force_logout socket events for relevant actions
    if action in ('deactivate', 'force_logout', 'change_role'):
        from app.auth.utils import invalidate_force_logout_cache
        for uid in [u.id for u in users if u.id != g.user_id]:
            invalidate_force_logout_cache(uid)
            socketio.emit('force_logout', {
                'reason': 'Logged out by administrator',
            }, room=f"user_{uid}")

    _write_audit(g.user_id, g.institution_id, f'bulk_{action}', 'user', None,
                 f'{action} applied to {processed} user(s)'
                 + (f'; {skipped} skipped' if skipped else ''))

    return jsonify({
        'processed': processed,
        'skipped':   skipped,
        'not_found': not_found,
        'errors':    errors,
        'self_skipped': self_attempt and action != 'activate',
    }), 200


# ── Department — user listing and analytics ───────────────────────────────────

@institution_bp.route('/departments/<dept_id>/users', methods=['GET'])
@require_role('institution_admin')
def department_users(dept_id):
    """
    List all users in a department.
    Params: ?role=student|instructor  — optional filter
    """
    dept = Department.query.filter_by(
        id=dept_id, institution_id=g.institution_id
    ).first_or_404()

    query = User.query.filter_by(department_id=dept_id, institution_id=g.institution_id)
    role = request.args.get('role')
    if role:
        query = query.filter_by(role=role)

    users = query.order_by(User.full_name).all()
    return jsonify({
        'department': dept.to_dict(),
        'users':      [u.to_dict() for u in users],
        'count':      len(users),
    }), 200


@institution_bp.route('/departments/<dept_id>/analytics', methods=['GET'])
@require_role('institution_admin')
def department_analytics(dept_id):
    """
    Aggregate stats for one department:
    - user counts by role
    - avg grade, avg attendance % across department students
    """
    from app.models.grading import Grade
    from app.models.session import SessionAttendance

    dept = Department.query.filter_by(
        id=dept_id, institution_id=g.institution_id
    ).first_or_404()

    students    = User.query.filter_by(
        department_id=dept_id, role='student', institution_id=g.institution_id).all()
    instructors = User.query.filter_by(
        department_id=dept_id, role='instructor', institution_id=g.institution_id).all()
    student_ids = [s.id for s in students]

    avg_grade      = None
    avg_attendance = None

    if student_ids:
        grade_row = db.session.query(
            func.avg(Grade.final_grade)
        ).filter(
            Grade.student_id.in_(student_ids),
            Grade.final_grade.isnot(None),
        ).scalar()
        if grade_row is not None:
            avg_grade = round(float(grade_row), 1)

        # Compute canonical weighted attendance strictly across non-cancelled
        # sessions recorded for this department's students.
        att_records = (
            db.session.query(SessionAttendance.status)
            .join(LabSession, LabSession.id == SessionAttendance.session_id)
            .filter(
                SessionAttendance.student_id.in_(student_ids),
                LabSession.institution_id == g.institution_id,
                LabSession.status != 'cancelled',
            )
            .all()
        )
        if att_records:
            weights = {'present': 1.0, 'late': 0.75, 'partial': 0.5, 'absent': 0.0}
            weighted_sum = sum(weights.get((r[0] or '').lower(), 0.0) for r in att_records)
            avg_attendance = round((weighted_sum / len(att_records)) * 100.0, 1)

    return jsonify({
        'department':  dept.to_dict(),
        'students':    len(students),
        'instructors': len(instructors),
        'avg_grade':       avg_grade,
        'avg_attendance':  avg_attendance,
    }), 200


# ── Student enrollment history / audit ───────────────────────────────────────

@institution_bp.route('/students/<student_id>/enrollment-history', methods=['GET'])
@require_role('institution_admin')
def student_enrollment_history(student_id):
    """
    Queryable enrollment + transfer history for one student.
    Returns every SectionStudent record (past and present) ordered by enrolled_at.
    Each row includes section name, batch, and academic year for full audit trail.
    """
    from app.models.academic import AcademicYear

    student = User.query.filter_by(
        id=student_id, institution_id=g.institution_id, role='student'
    ).first_or_404()

    rows = db.session.query(SectionStudent, Section).join(
        Section, Section.id == SectionStudent.section_id
    ).filter(
        SectionStudent.student_id == student_id,
        Section.institution_id == g.institution_id,
    ).order_by(SectionStudent.enrolled_at).all()

    # Preload batches and academic years
    batch_ids = {sec.batch_id for _, sec in rows if sec.batch_id}
    from app.models.academic import Batch
    batches = {b.id: b for b in Batch.query.filter(Batch.id.in_(batch_ids)).all()} if batch_ids else {}
    year_ids = {b.year_id for b in batches.values() if b.year_id}
    years = {y.id: y for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}

    history = []
    for link, sec in rows:
        batch = batches.get(sec.batch_id)
        yr = years.get(batch.year_id) if (batch and batch.year_id) else None
        history.append({
            'section_id':    sec.id,
            'section_name':  sec.name,
            'batch_id':      sec.batch_id,
            'batch_name':    batch.name if batch else None,
            'academic_year': yr.year_label if yr else None,
            'enrolled_at':   link.enrolled_at.isoformat() if link.enrolled_at else None,
        })

    return jsonify({
        'student':         student.to_dict(),
        'enrollment_history': history,
        'total':           len(history),
    }), 200


# ─────────────────────────────────────────────────────────────────────────────
# Task #47 — Quality-of-life endpoints
# ─────────────────────────────────────────────────────────────────────────────

def _parse_tz_offset(tz_offset_str: str | None) -> int:
    """Parse ?tz_offset=+05:30 or ±HH:MM or ±HH into total offset minutes.
    Returns 0 (UTC) for any invalid/missing value."""
    if not tz_offset_str:
        return 0
    try:
        raw = tz_offset_str.strip()
        sign = -1 if raw.startswith('-') else 1
        raw  = raw.lstrip('+-')
        if ':' in raw:
            h, m = raw.split(':')
        else:
            h, m = raw, '0'
        return sign * (int(h) * 60 + int(m))
    except Exception:
        return 0


# ── Global Search ─────────────────────────────────────────────────────────────
@institution_bp.route('/search', methods=['GET'])
@require_role('institution_admin')
def global_search():
    """
    Cross-entity search for the institution admin dashboard.

    Query param:
      ?q=<term>          — required; min 2 characters
      ?types=users,sections,sessions   — comma-separated entity types to include;
             defaults to all three when absent
      ?limit=20          — max results per type (default 20, cap 100)

    Returns up to `limit` hits per enabled type:
      users    — matches on full_name / email / roll_number / staff_id
      sections — matches on section name
      sessions — matches on session title / experiment title / jitsi_room_name

    Each hit includes a 'type' discriminator so the client can route the result.
    """
    q = (request.args.get('q', '') or '').strip()
    if len(q) < 2:
        return jsonify({'error': 'Query must be at least 2 characters'}), 400

    types_param = request.args.get('types', 'users,sections,sessions')
    enabled     = {t.strip().lower() for t in types_param.split(',')}
    limit       = _int_arg('limit', 20, lo=1, hi=100)
    like        = f'%{q}%'

    results = []

    # ── Users ─────────────────────────────────────────────────────────────────
    if 'users' in enabled:
        users = User.query.filter(
            User.institution_id == g.institution_id,
            db.or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.roll_number.ilike(like),
                User.staff_id.ilike(like),
            )
        ).order_by(User.full_name).limit(limit).all()

        for u in users:
            results.append({
                'type':        'user',
                'id':          u.id,
                'label':       u.full_name or u.email,
                'sub_label':   u.roll_number or u.staff_id or u.email,
                'role':        u.role,
                'is_active':   u.is_active,
            })

    # ── Sections ──────────────────────────────────────────────────────────────
    if 'sections' in enabled:
        sections = Section.query.filter(
            Section.institution_id == g.institution_id,
            Section.name.ilike(like),
        ).order_by(Section.name).limit(limit).all()

        batch_ids = list({sec.batch_id for sec in sections if sec.batch_id})
        batch_name_map = {}
        if batch_ids:
            batch_name_map = {
                b.id: b.name
                for b in Batch.query.filter(
                    Batch.institution_id == g.institution_id,
                    Batch.id.in_(batch_ids),
                ).all()
            }

        for sec in sections:
            b_name = batch_name_map.get(sec.batch_id) if sec.batch_id else None
            results.append({
                'type':       'section',
                'id':         sec.id,
                'label':      sec.name,
                'sub_label':  f'Batch: {b_name}' if b_name else 'Academic Section',
                'batch_id':   sec.batch_id,
            })

    # ── Sessions ──────────────────────────────────────────────────────────────
    if 'sessions' in enabled:
        from app.models.session import LabSession

        sess_q = LabSession.query.filter(
            LabSession.institution_id == g.institution_id,
            db.or_(
                LabSession.title.ilike(like),
                LabSession.jitsi_room_name.ilike(like),
            )
        ).order_by(LabSession.scheduled_at.desc()).limit(limit).all()

        for sess in sess_q:
            results.append({
                'type':           'session',
                'id':             sess.id,
                'label':          sess.title or sess.id,
                'sub_label':      sess.status,
                'scheduled_at':   sess.scheduled_at.isoformat() if sess.scheduled_at else None,
                'status':         sess.status,
                'section_subject_id': sess.section_subject_id,
            })

    return jsonify({
        'query':   q,
        'count':   len(results),
        'results': results,
    }), 200


# ── Dashboard date-range helper (UTC-offset-aware) ────────────────────────────
@institution_bp.route('/analytics/date-range', methods=['GET'])
@require_role('institution_admin')
def analytics_date_range():
    """
    Utility endpoint that resolves the effective UTC date window for a given
    ?tz_offset=+HH:MM and ?days=N (or ?from / ?to in local time).

    Clients can call this first to confirm what window they'll get back from
    analytics endpoints before making additional requests, or they can just
    pass tz_offset to the analytics endpoints directly.

    This endpoint also serves as contract documentation: any analytics endpoint
    that accepts ?tz_offset will interpret the from/to dates in local time and
    store/return all datetimes as UTC.

    Returns the resolved UTC window and local window for display.
    """
    tz_minutes = _parse_tz_offset(request.args.get('tz_offset'))
    offset     = timedelta(minutes=tz_minutes)

    from_str = request.args.get('from')
    to_str   = request.args.get('to')
    days     = _int_arg('days', 30, lo=1, hi=365)

    if from_str and to_str:
        try:
            # Interpret from/to as local time → shift to UTC
            local_start = datetime.strptime(from_str, '%Y-%m-%d')
            local_end   = datetime.strptime(to_str,   '%Y-%m-%d').replace(
                              hour=23, minute=59, second=59)
            utc_start   = local_start - offset
            utc_end     = local_end   - offset
        except ValueError:
            return jsonify({'error': 'Invalid date format; use YYYY-MM-DD'}), 400
    else:
        utc_end   = datetime.utcnow()
        utc_start = utc_end - timedelta(days=days)
        local_start = utc_start + offset
        local_end   = utc_end   + offset

    return jsonify({
        'tz_offset_minutes': tz_minutes,
        'utc': {
            'from': utc_start.strftime('%Y-%m-%dT%H:%M:%S'),
            'to':   utc_end.strftime('%Y-%m-%dT%H:%M:%S'),
        },
        'local': {
            'from': local_start.strftime('%Y-%m-%dT%H:%M:%S'),
            'to':   local_end.strftime('%Y-%m-%dT%H:%M:%S'),
        },
    }), 200


# ── Saved Dashboard Filters ───────────────────────────────────────────────────
@institution_bp.route('/dashboard/filters', methods=['GET'])
@require_role('institution_admin')
def get_dashboard_filters():
    """
    Retrieve the calling admin's saved dashboard filters from AuditLog.
    Filters are serialised as JSON text in the `detail` column of the most
    recent 'dashboard_filter_save' entry for this admin — no extra table needed.
    """
    from app.models.academic import AuditLog
    import json as _json

    entry = AuditLog.query.filter_by(
        institution_id=g.institution_id,
        actor_id=g.user_id,
        action='dashboard_filter_save',
    ).order_by(AuditLog.created_at.desc()).first()

    if not entry:
        return jsonify({'filters': {}}), 200

    try:
        filters = json.loads(entry.detail or '{}')
    except ValueError:
        filters = {}
    return jsonify({'filters': filters, 'saved_at': entry.created_at.isoformat()}), 200


@institution_bp.route('/dashboard/filters', methods=['POST'])
@require_role('institution_admin')
def save_dashboard_filters():
    """
    Persist the calling admin's dashboard filters.

    Body: any JSON object (date range, role filter, section filter, etc.).
    Serialised to the audit log `detail` column — no schema migration needed.
    """
    filters = request.get_json(silent=True)
    if filters is None:
        filters = {}
    elif not isinstance(filters, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='dashboard_filter_save',
        target_type='dashboard',
        target_id=g.institution_id,
        detail=json.dumps(filters),
    )
    return jsonify({'message': 'Filters saved', 'filters': filters}), 200


# ── Institution Admin Profile & Settings ──────────────────────────────────────

@institution_bp.route('/profile', methods=['GET'])
@require_role('institution_admin')
def get_profile():
    """
    Returns full profile details for the logged-in institution admin,
    including user info, institution metadata, and account security summary.
    """
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    inst = Institution.query.get(g.institution_id)
    ip_addr = request.headers.get('X-Forwarded-For', request.remote_addr or '127.0.0.1').split(',')[0].strip()

    user_dict = user.to_dict()
    user_dict['role_display'] = 'Institution Administrator'

    institution_dict = {
        'id': inst.id if inst else g.institution_id,
        'name': inst.name if inst else 'Institution',
        'code': inst.code if inst else 'INST',
        'plan': inst.plan if inst else 'pro',
        'plan_display': {'pro': 'NexLab Pro', 'enterprise': 'Enterprise', 'starter': 'NexLab Starter', 'free': 'Free Plan'}.get((inst.plan or 'free').lower() if inst else 'free', 'Free Plan'),
        'email_domain': inst.email_domain if inst else None,
        'website': inst.website if inst else None,
    }

    ua_raw = (request.headers.get('User-Agent') or '').strip()
    ua_l = ua_raw.lower()
    if 'edg/' in ua_l or 'edge/' in ua_l:
        _browser = 'Microsoft Edge'
    elif 'firefox/' in ua_l:
        _browser = 'Firefox'
    elif 'chrome/' in ua_l or 'crios/' in ua_l:
        _browser = 'Chrome'
    elif 'safari/' in ua_l:
        _browser = 'Safari'
    else:
        _browser = 'Web Browser'

    if 'windows' in ua_l:
        _os = 'Windows'
    elif 'mac os' in ua_l or 'macintosh' in ua_l:
        _os = 'macOS'
    elif 'android' in ua_l:
        _os = 'Android'
    elif 'iphone' in ua_l or 'ipad' in ua_l:
        _os = 'iOS'
    elif 'linux' in ua_l:
        _os = 'Linux'
    else:
        _os = 'Unknown OS'

    _last_login_str = (
        user.last_login.isoformat() + 'Z'
        if getattr(user, 'last_login', None)
        else 'Active now'
    )

    security_dict = {
        'two_factor_enabled': bool(user.two_factor_enabled),
        'active_sessions_count': 1,
        'current_session': {
            'ip_address': ip_addr,
            'device': f'{_browser} on {_os} (Current Session)',
            'last_active': _last_login_str,
        }
    }

    return jsonify({
        'user': user_dict,
        'institution': institution_dict,
        'security': security_dict,
    }), 200


@institution_bp.route('/profile', methods=['PATCH'])
@require_role('institution_admin')
def update_profile():
    """
    Update the signed-in admin's profile details (name, phone, bio, timezone, language, photo).
    """
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    if 'full_name' in data:
        if data['full_name'] is not None and not isinstance(data['full_name'], str):
            return jsonify({'error': 'Full name must be a string'}), 400
        full_name = (data['full_name'] or '').strip()
        if not full_name:
            return jsonify({'error': 'Full name cannot be empty'}), 400
        if len(full_name) > 100:
            return jsonify({'error': 'Full name must be 100 characters or fewer'}), 400
        user.full_name = full_name

    if 'phone' in data:
        if data['phone'] is not None and not isinstance(data['phone'], str):
            return jsonify({'error': 'Phone must be a string'}), 400
        phone = (data['phone'] or '').strip() or None
        if phone and len(phone) > 15:
            return jsonify({'error': 'Phone number must be 15 characters or fewer'}), 400
        user.phone = phone

    if 'bio' in data:
        if data['bio'] is not None and not isinstance(data['bio'], str):
            return jsonify({'error': 'Bio must be a string'}), 400
        bio = (data['bio'] or '').strip()
        if len(bio) > 500:
            return jsonify({'error': 'Bio must be 500 characters or fewer'}), 400
        user.bio = bio or None

    if 'timezone' in data:
        if data['timezone'] is not None and not isinstance(data['timezone'], str):
            return jsonify({'error': 'Timezone must be a string'}), 400
        tz = (data['timezone'] or '').strip() or '(GMT+05:30) Asia/Kolkata'
        if len(tz) > 50:
            return jsonify({'error': 'Timezone must be 50 characters or fewer'}), 400
        user.timezone = tz

    if 'language' in data:
        if data['language'] is not None and not isinstance(data['language'], str):
            return jsonify({'error': 'Language must be a string'}), 400
        lang = (data['language'] or '').strip() or 'English (India)'
        if len(lang) > 50:
            return jsonify({'error': 'Language must be 50 characters or fewer'}), 400
        user.language = lang

    if 'profile_pic_url' in data:
        pic = data['profile_pic_url']
        if pic is None or pic == '':
            user.profile_pic_url = None
        else:
            if not isinstance(pic, str):
                return jsonify({'error': 'profile_pic_url must be a string'}), 400
            pic = pic.strip()
            if len(pic) > 500:
                return jsonify({'error': 'profile_pic_url is too long'}), 400
            valid_scheme = (
                pic.startswith('https://')
                or pic.startswith('http://')
                or (pic.startswith('/') and not pic.startswith('//'))
            )
            if not valid_scheme:
                return jsonify({'error': 'Invalid profile_pic_url scheme'}), 400
            user.profile_pic_url = pic

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Invalid profile data provided'}), 400

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_profile',
        target_type='user',
        target_id=g.user_id,
        detail=f"Updated profile details for {user.full_name}",
        module='Settings',
        severity='low',
    )
    db.session.commit()

    return jsonify({
        'message': 'Profile updated successfully',
        'user': user.to_dict(),
    }), 200


@institution_bp.route('/profile/2fa/toggle', methods=['POST'])
@require_role('institution_admin')
def toggle_2fa():
    from app.auth.routes import toggle_2fa as auth_toggle_2fa
    return auth_toggle_2fa()


@institution_bp.route('/profile/export-data', methods=['GET'])
@require_role('institution_admin')
def export_user_data():
    """
    Download complete personal and account data as JSON package.
    """
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    inst = Institution.query.get(g.institution_id)

    # Fetch recent audit events performed by this user
    recent_actions = AuditLog.query.filter_by(
        actor_id=g.user_id
    ).order_by(AuditLog.created_at.desc()).limit(50).all()

    payload = {
        'export_metadata': {
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'platform': 'NexLab Learning Platform',
            'version': '2.0',
        },
        'user_account': user.to_dict(),
        'institution': {
            'id': inst.id if inst else g.institution_id,
            'name': inst.name if inst else 'Institution',
            'code': inst.code if inst else 'INST',
            'plan': inst.plan if inst else 'pro',
        },
        'audit_activity_sample': [log.to_dict() for log in recent_actions],
    }

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='export_data',
        target_type='user',
        target_id=g.user_id,
        detail="Exported personal account data",
        module='Settings',
        severity='low',
    )
    db.session.commit()

    response = make_response(json.dumps(payload, indent=2))
    response.headers['Content-Type'] = 'application/json'
    filename = f"nexlab_user_data_{user.id[:8]}_{datetime.utcnow().strftime('%Y%m%d')}.json"
    response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ── Notification Preferences & Delivery ──────────────────────────────────────

DEFAULT_NOTIFICATION_CHANNELS = {
    'email': True,
    'in_app': True,
    'sms': False,
    'push': False,
}

DEFAULT_NOTIFICATION_CATEGORIES = {
    'academic_sessions': {
        'id': 'academic_sessions',
        'title': 'Academic & Sessions',
        'subtitle': 'Session schedules, live sessions, cancellations, and updates.',
        'icon': 'academic',
        'events': [
            {
                'id': 'session_scheduled',
                'title': 'Session Scheduled',
                'description': 'Get notified when a new session is scheduled',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'session_started',
                'title': 'Session Started',
                'description': 'Get notified when a live session starts',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': True,
                'push': True,
            },
            {
                'id': 'session_ended',
                'title': 'Session Ended',
                'description': 'Get notified when a session ends',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': False,
            },
            {
                'id': 'session_rescheduled',
                'title': 'Session Rescheduled',
                'description': 'Get notified when a session is rescheduled',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'session_cancelled',
                'title': 'Session Cancelled',
                'description': 'Get notified when a session is cancelled',
                'enabled': False,
                'email': True,
                'in_app': True,
                'sms': True,
                'push': True,
            },
        ],
    },
    'announcements': {
        'id': 'announcements',
        'title': 'Announcements',
        'subtitle': 'Institution-wide announcements and important notices',
        'icon': 'megaphone',
        'events': [
            {
                'id': 'announcement_published',
                'title': 'Announcement Published',
                'description': 'Broadcast announcements sent to the institution',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'urgent_alerts',
                'title': 'Urgent / Critical Alerts',
                'description': 'Immediate high-priority campus notices',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': True,
                'push': True,
            },
            {
                'id': 'scheduled_reminders',
                'title': 'Scheduled Reminders',
                'description': 'Upcoming scheduled announcements and deadlines',
                'enabled': False,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': False,
            },
        ],
    },
    'user_management': {
        'id': 'user_management',
        'title': 'User Management',
        'subtitle': 'New user registrations, profile updates, and role changes',
        'icon': 'users',
        'events': [
            {
                'id': 'new_user_registered',
                'title': 'New User Registered',
                'description': 'When new students or instructors join',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'role_changed',
                'title': 'Role Changed',
                'description': 'When administrator or instructor privileges change',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': False,
            },
            {
                'id': 'account_deactivated',
                'title': 'Account Deactivated',
                'description': 'When a user account is suspended or archived',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'password_reset',
                'title': 'Password Reset Requested',
                'description': 'When temp credentials or reset is generated',
                'enabled': False,
                'email': True,
                'in_app': False,
                'sms': False,
                'push': False,
            },
        ],
    },
    'system_security': {
        'id': 'system_security',
        'title': 'System & Security',
        'subtitle': 'Security alerts, login activity, and system updates',
        'icon': 'shield',
        'events': [
            {
                'id': 'failed_logins',
                'title': 'Failed Login Attempts',
                'description': 'Multiple consecutive login failures from unusual IP',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': True,
                'push': True,
            },
            {
                'id': 'security_settings',
                'title': 'Security Settings Changed',
                'description': 'Changes to 2FA, institution credentials, or policies',
                'enabled': True,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': True,
            },
            {
                'id': 'system_maintenance',
                'title': 'System Maintenance',
                'description': 'Scheduled downtime and platform updates',
                'enabled': False,
                'email': True,
                'in_app': True,
                'sms': False,
                'push': False,
            },
        ],
    },
}


def _format_relative_time(dt):
    if not dt:
        return 'Recently'
    now = datetime.utcnow()
    diff = now - dt
    seconds = int(diff.total_seconds())
    if seconds < 60:
        return 'Just now'
    minutes = seconds // 60
    if minutes < 60:
        return f'{minutes}m ago' if minutes > 1 else '1 minute ago'
    hours = minutes // 60
    if hours < 24:
        return f'{hours} hours ago' if hours > 1 else '1 hour ago'
    days = hours // 24
    if days < 7:
        return f'{days} days ago' if days > 1 else '1 day ago'
    return dt.strftime('%d %b %Y')


@institution_bp.route('/notifications/settings', methods=['GET'])
@require_role('institution_admin')
def get_notification_settings():
    """
    Returns full notification channels, preference event matrix,
    and recent institution notifications.
    """
    inst = Institution.query.get(g.institution_id)
    stored = {}
    if inst and inst.notification_prefs:
        try:
            stored = json.loads(inst.notification_prefs)
        except (ValueError, TypeError):
            stored = {}
    if not isinstance(stored, dict):
        stored = {}

    channels = stored.get('channels', DEFAULT_NOTIFICATION_CHANNELS)
    categories = stored.get('categories', DEFAULT_NOTIFICATION_CATEGORIES)

    # Fetch recent notifications for this admin
    db_notifs = Notification.query.filter_by(
        user_id=g.user_id
    ).order_by(Notification.created_at.desc()).limit(10).all()

    recent_list = []
    for n in db_notifs:
        recent_list.append({
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.type or 'alert',
            'is_read': n.is_read,
            'created_at': n.created_at.isoformat() + 'Z' if n.created_at else None,
            'relative_time': _format_relative_time(n.created_at),
        })

    return jsonify({
        'channels': channels,
        'categories': categories,
        'recent_notifications': recent_list,
    }), 200


@institution_bp.route('/notifications/settings', methods=['PATCH'])
@require_role('institution_admin')
def update_notification_settings():
    """
    Persist channels and category preferences.
    """
    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    channels = data.get('channels', DEFAULT_NOTIFICATION_CHANNELS)
    categories = data.get('categories', DEFAULT_NOTIFICATION_CATEGORIES)
    if not isinstance(channels, dict) or not isinstance(categories, dict):
        return jsonify({'error': 'channels and categories must be objects.'}), 400

    try:
        stored = json.loads(inst.notification_prefs) if inst.notification_prefs else {}
    except (ValueError, TypeError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored.update({
        'channels': channels,
        'categories': categories,
        'updated_at': datetime.utcnow().isoformat() + 'Z',
    })

    inst.notification_prefs = json.dumps(stored)
    db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_notification_preferences',
        target_type='settings',
        target_id=g.institution_id,
        detail="Updated notification channel and category preferences",
        module='Settings',
        severity='low',
    )
    db.session.commit()

    return jsonify({
        'message': 'Notification preferences saved successfully',
        'channels': channels,
        'categories': categories,
    }), 200


@institution_bp.route('/notifications/test', methods=['POST'])
@require_role('institution_admin')
def send_test_notification():
    """Create a test in-app notice; external channels are not integrated."""
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    channel = str(data.get('channel') or '').lower()
    if channel != 'in_app':
        return jsonify({'error': f'{channel or "requested"} delivery is not connected yet. Only in-app notifications can be tested.'}), 501

    test_notif = Notification(
        user_id=g.user_id,
        type='alert',
        title='Test in-app notification',
        message='This is a temporary test notification from your institution settings.',
        created_at=datetime.utcnow(),
        is_read=False,
    )
    db.session.add(test_notif)
    db.session.commit()
    try:
        from app.extensions import socketio
        socketio.emit('notification', {
            'id': test_notif.id,
            'type': test_notif.type,
            'title': test_notif.title,
            'message': test_notif.message,
            'is_read': False,
            'created_at': test_notif.created_at.isoformat() + 'Z',
        }, room=f'user_{g.user_id}')
    except Exception:
        pass

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='send_test_notification',
        target_type='notification',
        target_id=g.user_id,
        detail='Added a test in-app notification for the current admin account',
        module='Settings',
        severity='low',
    )
    db.session.commit()

    return jsonify({
        'message': 'Test in-app notification added to your account.',
        'channel': channel,
        'recipient': 'your account',
    }), 200


@institution_bp.route('/notifications/reset', methods=['POST'])
@require_role('institution_admin')
def reset_notification_settings():
    """
    Reset notification preferences to default matrix.
    """
    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    try:
        stored = json.loads(inst.notification_prefs) if inst.notification_prefs else {}
    except (ValueError, TypeError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored.update({
        'channels': DEFAULT_NOTIFICATION_CHANNELS,
        'categories': DEFAULT_NOTIFICATION_CATEGORIES,
        'updated_at': datetime.utcnow().isoformat() + 'Z',
    })
    inst.notification_prefs = json.dumps(stored)
    db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='reset_notification_preferences',
        target_type='settings',
        target_id=g.institution_id,
        detail="Reset notification preferences to system defaults",
        module='Settings',
        severity='low',
    )
    db.session.commit()

    return jsonify({
        'message': 'Notification preferences reset to defaults',
        'channels': DEFAULT_NOTIFICATION_CHANNELS,
        'categories': DEFAULT_NOTIFICATION_CATEGORIES,
    }), 200


@institution_bp.route('/notifications/preferences', methods=['GET'])
@require_role('institution_admin')
def get_in_app_notification_preferences():
    """Return enforced in-app alert preferences for this institution."""
    inst = Institution.query.get_or_404(g.institution_id)
    return jsonify({'preferences': inst.get_in_app_alert_prefs()}), 200


@institution_bp.route('/notifications/preferences', methods=['PATCH'])
@require_role('institution_admin')
def update_in_app_notification_preferences():
    """Update enforced in-app alert preferences for this institution."""
    inst = Institution.query.get_or_404(g.institution_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    prefs = inst.get_in_app_alert_prefs()
    changed = []
    for key in Institution.IN_APP_ALERT_DEFAULTS:
        if key in data:
            if type(data[key]) is not bool:
                return jsonify({'error': f'{key} must be true or false.'}), 400
            if prefs[key] != data[key]:
                prefs[key] = data[key]
                changed.append(key)

    try:
        stored = json.loads(inst.notification_prefs) if inst.notification_prefs else {}
    except (ValueError, TypeError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored['in_app_alerts'] = prefs
    stored['updated_at'] = datetime.utcnow().isoformat() + 'Z'
    inst.notification_prefs = json.dumps(stored)
    db.session.commit()

    if changed:
        _write_audit(
            actor_id=g.user_id,
            institution_id=g.institution_id,
            action='update_in_app_alert_preferences',
            target_type='settings',
            target_id=g.institution_id,
            detail=f"Updated in-app alert preferences: {', '.join(changed)}",
            module='Notifications',
            severity='low',
        )
        db.session.commit()

    return jsonify({'preferences': prefs, 'message': 'Alert preferences saved.'}), 200


@institution_bp.route('/notifications/preferences/reset', methods=['POST'])
@require_role('institution_admin')
def reset_in_app_notification_preferences():
    """Reset enforced in-app alert preferences to defaults."""
    inst = Institution.query.get_or_404(g.institution_id)
    defaults = dict(Institution.IN_APP_ALERT_DEFAULTS)
    try:
        stored = json.loads(inst.notification_prefs) if inst.notification_prefs else {}
    except (ValueError, TypeError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored['in_app_alerts'] = defaults
    stored['updated_at'] = datetime.utcnow().isoformat() + 'Z'
    inst.notification_prefs = json.dumps(stored)
    db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='reset_in_app_alert_preferences',
        target_type='settings',
        target_id=g.institution_id,
        detail='Reset in-app alert preferences to defaults',
        module='Notifications',
        severity='low',
    )
    db.session.commit()
    return jsonify({'preferences': defaults, 'message': 'Alert preferences reset to defaults.'}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 18. BILLING & PLAN MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════

@institution_bp.route('/billing/overview', methods=['GET'])
@require_role('institution_admin')
@require_institution
def get_billing_overview():
    """
    Get full billing overview: current plan, real usage vs unified quotas,
    billing info, payment methods, invoices, plan catalog, pending requests,
    and real plan history.
    """
    from app.models.billing import Invoice, PaymentMethod, PlanChangeRequest
    from app.institution.quota import student_quota, get_plan_spec, get_plans_catalog
    from app.models.ai_usage import AIPolicy, AIUsageLog

    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    quota = student_quota(g.institution_id)
    plan_key = quota['plan']
    spec = get_plan_spec(plan_key)
    student_cap = quota['limit'] if quota['limit'] is not None else spec['students_limit']
    students_count = quota['used']
    instructors_count = User.query.filter_by(
        institution_id=g.institution_id, role='instructor', is_active=True
    ).count()
    subjects_count = Subject.query.filter_by(institution_id=g.institution_id).count()

    instructor_cap = spec['instructors_limit']
    subject_cap = spec['subjects_limit']
    billing_cycle = getattr(inst, 'billing_cycle', None) or 'monthly'
    if billing_cycle == 'yearly' and spec['price_yearly'] is not None:
        display_price = spec['price_yearly']
    else:
        display_price = spec['price_monthly'] or 0

    ai_policy = AIPolicy.query.filter_by(institution_id=g.institution_id).first()
    ai_token_limit = int(ai_policy.monthly_token_quota) if (ai_policy and ai_policy.monthly_token_quota) else spec['ai_tokens_monthly']
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    ai_tokens_used = int(
        db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
        .filter(AIUsageLog.institution_id == g.institution_id, AIUsageLog.created_at >= month_start)
        .scalar() or 0
    )

    next_bill = getattr(inst, 'next_billing_date', None)
    if not next_bill and plan_key != 'free' and hasattr(inst, '_computed_next_billing_date'):
        next_bill = inst._computed_next_billing_date()

    plan_info = {
        'id': plan_key,
        'name': spec['name'],
        'description': spec['description'],
        'status': 'active' if inst.is_active else 'inactive',
        'price': display_price,
        'price_monthly': spec['price_monthly'],
        'price_yearly': spec['price_yearly'],
        'price_label': spec['price_label'],
        'currency': '₹',
        'billing_cycle': billing_cycle,
        'next_billing_date': next_bill or ('No renewal (Free Tier)' if plan_key == 'free' else None),
        'auto_renewal': False if plan_key == 'free' else bool(getattr(inst, 'auto_renewal', True)),
        'groq_daily_limit': inst.groq_limit_override if inst.groq_limit_override is not None else spec['groq_daily_default'],
    }

    usage_metrics = {
        'resets_on': next_bill or '1st of next month',
        'students': {
            'used': students_count,
            'limit': student_cap,
            'percent': min(100.0, round((students_count / max(1, student_cap)) * 100, 1)),
        },
        'instructors': {
            'used': instructors_count,
            'limit': instructor_cap,
            'percent': min(100.0, round((instructors_count / max(1, instructor_cap)) * 100, 1)),
        },
        'subjects': {
            'used': subjects_count,
            'limit': subject_cap,
            'percent': min(100.0, round((subjects_count / max(1, subject_cap)) * 100, 1)),
        },
        'ai_tokens': {
            'used': ai_tokens_used,
            'limit': ai_token_limit,
            'percent': min(100.0, round((ai_tokens_used / max(1, ai_token_limit)) * 100, 1)),
        },
    }

    billing_info = {
        'institution_name': inst.name or 'Institution',
        'billing_email': inst.billing_email or inst.contact_email or '',
        'contact_person': getattr(inst, 'billing_contact_person', None) or 'Institution Admin',
        'phone': inst.phone or '',
        'address': inst.address or '',
    }

    pms = PaymentMethod.query.filter_by(institution_id=g.institution_id).order_by(
        PaymentMethod.is_default.desc(), PaymentMethod.created_at.desc()
    ).all()
    payment_methods = [pm.to_dict() for pm in pms]

    invoices_db = Invoice.query.filter_by(institution_id=g.institution_id).order_by(
        Invoice.billing_date.desc()
    ).all()
    recent_invoices = [inv.to_dict() for inv in invoices_db]

    plans_catalog = get_plans_catalog()

    plan_reqs_db = PlanChangeRequest.query.filter_by(
        institution_id=g.institution_id
    ).order_by(PlanChangeRequest.created_at.desc()).limit(10).all()
    plan_requests = [r.to_dict(institution_name=inst.name) for r in plan_reqs_db]
    pending_requests = [r for r in plan_requests if r['status'] == 'pending']

    # Real Plan History from AuditLog (both institution-side and platform-admin changes)
    plan_actions = [
        'update_plan', 'change_plan', 'billing_plan_changed', 'upgrade_plan',
        'update_subscription_plan', 'admin.billing.plan_update',
        'request_plan_change', 'request_enterprise_upgrade',
        'plan_change_approved', 'plan_change_rejected',
    ]
    plan_logs = (
        AuditLog.query.filter(
            AuditLog.action.in_(plan_actions),
            or_(
                AuditLog.institution_id == g.institution_id,
                AuditLog.target_id == g.institution_id,
            ),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    plan_history = [
        {
            'id': log.id,
            'date': log.created_at.strftime('%d %b %Y') if log.created_at else '',
            'action': (log.action or 'plan_update').replace('admin.billing.', '').replace('_', ' ').title(),
            'details': log.detail or '',
            'status': 'Pending' if 'request_' in (log.action or '') else ('Declined' if 'rejected' in (log.action or '') else 'Completed'),
        }
        for log in plan_logs
    ]
    if not plan_history:
        plan_history = [{
            'id': 'initial-plan',
            'date': inst.onboarded_at.strftime('%d %b %Y') if getattr(inst, 'onboarded_at', None) else datetime.utcnow().strftime('%d %b %Y'),
            'action': f'Subscribed to {spec["name"]}',
            'details': f'Active {spec["name"]} ({billing_cycle})',
            'status': 'Active',
        }]

    return jsonify({
        'plan': plan_info,
        'usage': usage_metrics,
        'billing_info': billing_info,
        'payment_methods': payment_methods,
        'recent_invoices': recent_invoices,
        'plans_catalog': plans_catalog,
        'plan_requests': plan_requests,
        'pending_requests': pending_requests,
        'plan_history': plan_history,
    }), 200


@institution_bp.route('/billing/plan', methods=['PATCH'])
@require_role('institution_admin')
@require_institution
def update_billing_plan():
    """
    Request a plan upgrade/change or update billing cycle on the current plan.
    Paid plan upgrades require Platform Admin approval via PlanChangeRequest
    (preventing unpaid self-escalation).
    """
    from app.models.billing import PlanChangeRequest
    from app.institution.quota import PLAN_CATALOG_DEFAULTS, get_plan_spec, student_quota

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    new_plan = data.get('plan')
    new_cycle = data.get('billing_cycle')
    notes = str(data.get('notes') or '').strip()[:1000]

    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    current_plan = (inst.plan or 'free').lower()
    if new_plan is not None:
        if not isinstance(new_plan, str):
            return jsonify({'error': f'Invalid plan. Choose from: {list(PLAN_CATALOG_DEFAULTS)}'}), 400
        new_plan_l = new_plan.lower()
        valid_plan_keys = set(PLAN_CATALOG_DEFAULTS.keys())
        try:
            from app.models.plan_catalog import PlanTier
            db_tiers = PlanTier.query.filter_by(scope='institution', is_active=True).all()
            if db_tiers:
                valid_plan_keys = {t.key.lower() for t in db_tiers if t.key}
        except Exception:
            pass
        if new_plan_l not in valid_plan_keys:
            return jsonify({'error': f'Invalid plan. Choose from: {sorted(valid_plan_keys)}'}), 400
        new_plan = new_plan_l
    if new_cycle is not None and new_cycle not in ('monthly', 'yearly'):
        return jsonify({'error': 'billing_cycle must be monthly or yearly.'}), 400

    target_cycle = new_cycle or getattr(inst, 'billing_cycle', None) or 'monthly'

    # Case 1: Changing to a paid tier different from current plan -> create formal PlanChangeRequest
    if new_plan and new_plan != current_plan and new_plan != 'free':
        existing = PlanChangeRequest.query.filter_by(
            institution_id=g.institution_id, status='pending'
        ).first()
        if existing:
            return jsonify({
                'error': f'A pending plan change request to {existing.requested_plan.capitalize()} already exists. Cancel it first to submit a new request.',
                'pending_request': existing.to_dict(institution_name=inst.name),
            }), 409

        spec = get_plan_spec(new_plan)
        req_row = PlanChangeRequest(
            institution_id=g.institution_id,
            requested_by=g.user_id,
            current_plan=current_plan,
            requested_plan=new_plan,
            billing_cycle=target_cycle,
            notes=notes or f'Requested change from {current_plan} to {spec["name"]} ({target_cycle}).',
            status='pending',
        )
        db.session.add(req_row)

        # Notify active platform admins
        from app.notifications import notify_platform_admins
        notify_platform_admins(
            notif_type='billing',
            title=f'Plan upgrade request: {inst.name} → {spec["name"]}',
            message=f'{inst.name} requested a switch from {current_plan} to {spec["name"]} ({target_cycle}). Review in Platform Approvals.',
            commit=True,
        )

        _write_audit(
            actor_id=g.user_id,
            institution_id=g.institution_id,
            action='request_plan_change',
            target_type='plan_request',
            target_id=req_row.id,
            detail=f"Submitted plan change request: {current_plan} -> {new_plan} ({target_cycle})",
            module='Billing & Plan',
            severity='medium',
        )
        return jsonify({
            'status': 'pending_approval',
            'plan': current_plan,
            'requested_plan': new_plan,
            'billing_cycle': target_cycle,
            'request': req_row.to_dict(institution_name=inst.name),
            'message': f'Upgrade request to {spec["name"]} submitted for Platform Admin approval.',
        }), 202

    # Case 2: Downgrade to free tier (check student, instructor, and subject headroom)
    if new_plan == 'free' and current_plan != 'free':
        from app.institution.quota import instructor_quota, subject_quota
        free_spec = get_plan_spec('free')
        q = student_quota(g.institution_id)
        if q['used'] > free_spec['students_limit']:
            return jsonify({
                'error': f"Cannot downgrade to Free Tier while {q['used']} active students exceed the Free limit ({free_spec['students_limit']}). Deactivate students first or contact support.",
            }), 409
        iq = instructor_quota(g.institution_id)
        if free_spec.get('instructors_limit') is not None and iq['used'] > free_spec['instructors_limit']:
            return jsonify({
                'error': f"Cannot downgrade to Free Tier while {iq['used']} active instructors exceed the Free limit ({free_spec['instructors_limit']}). Deactivate instructors first or contact support.",
            }), 409
        sq = subject_quota(g.institution_id)
        if free_spec.get('subjects_limit') is not None and sq['used'] > free_spec['subjects_limit']:
            return jsonify({
                'error': f"Cannot downgrade to Free Tier while {sq['used']} active subjects exceed the Free limit ({free_spec['subjects_limit']}). Archive subjects first or contact support.",
            }), 409
        inst.plan = 'free'
        inst.auto_renewal = False
        inst.plan_updated_at = datetime.utcnow()

    # Case 3: Update billing cycle on current plan
    if new_cycle:
        inst.billing_cycle = new_cycle

    db.session.commit()
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_subscription_plan',
        target_type='plan',
        target_id=g.institution_id,
        detail=f"Updated subscription settings: plan '{inst.plan}' ({getattr(inst, 'billing_cycle', 'monthly')})",
        module='Billing & Plan',
        severity='medium',
    )
    return jsonify({
        'status': 'updated',
        'message': f"Subscription updated ({inst.plan.capitalize()}, {getattr(inst, 'billing_cycle', 'monthly')}).",
        'plan': inst.plan,
        'billing_cycle': getattr(inst, 'billing_cycle', 'monthly'),
    }), 200


@institution_bp.route('/billing/requests/<req_id>', methods=['DELETE'])
@require_role('institution_admin')
@require_institution
def cancel_plan_change_request(req_id):
    """Cancel a pending plan change request submitted by this institution."""
    from app.models.billing import PlanChangeRequest

    req_row = PlanChangeRequest.query.filter_by(
        id=req_id, institution_id=g.institution_id
    ).first()
    if not req_row:
        return jsonify({'error': 'Plan change request not found.'}), 404
    if req_row.status != 'pending':
        return jsonify({'error': 'Only pending plan change requests can be cancelled.'}), 409

    req_row.status = 'cancelled'
    req_row.decided_at = datetime.utcnow()
    db.session.commit()
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='cancel_plan_change_request',
        target_type='plan_request',
        target_id=req_row.id,
        detail=f"Cancelled pending plan change request to {req_row.requested_plan}",
        module='Billing & Plan',
        severity='low',
    )
    return jsonify({'message': 'Plan change request cancelled.'}), 200


@institution_bp.route('/billing/invoices', methods=['GET'])
@require_role('institution_admin')
@require_institution
def list_billing_invoices():
    """List all invoices for this institution with optional status filter."""
    from app.models.billing import Invoice

    status_filter = (request.args.get('status') or '').strip().lower()
    q = Invoice.query.filter_by(institution_id=g.institution_id)
    if status_filter and status_filter != 'all':
        q = q.filter_by(status=status_filter)
    q = q.order_by(Invoice.billing_date.desc())
    total_count = q.count()
    try:
        page = max(1, int(request.args.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(200, int(request.args.get('per_page', 100))))
    except (TypeError, ValueError):
        per_page = 100
    rows = q.offset((page - 1) * per_page).limit(per_page).all()
    total_pages = max(1, (total_count + per_page - 1) // per_page)
    return jsonify({
        'invoices': [i.to_dict() for i in rows],
        'total': total_count,
        'page': page,
        'per_page': per_page,
        'total_pages': total_pages,
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total_count,
            'total_pages': total_pages,
        },
    }), 200


@institution_bp.route('/billing/info', methods=['PATCH'])
@require_role('institution_admin')
@require_institution
def update_billing_info():
    """
    Update institution billing address, contact person, phone, and billing email.
    """
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    if 'billing_email' in data:
        email = str(data['billing_email'] or '').strip()
        if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return jsonify({'error': 'billing_email must be a valid email address'}), 400
        inst.billing_email = email or None
    if 'contact_person' in data:
        inst.billing_contact_person = str(data['contact_person'] or '').strip()[:120]
    if 'phone' in data:
        inst.phone = str(data['phone'] or '').strip()[:20]
    if 'address' in data:
        inst.address = str(data['address'] or '').strip()[:500]

    db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_billing_info',
        target_type='billing_info',
        target_id=g.institution_id,
        detail="Updated institution billing contact and address details",
        module='Billing & Plan',
        severity='low',
    )

    return jsonify({
        'message': 'Billing information updated successfully',
        'billing_info': {
            'institution_name': inst.name,
            'billing_email': inst.billing_email or '',
            'contact_person': getattr(inst, 'billing_contact_person', None) or '',
            'phone': inst.phone or '',
            'address': inst.address or '',
        },
    }), 200


@institution_bp.route('/billing/auto-renewal', methods=['PATCH'])
@require_role('institution_admin')
@require_institution
def toggle_auto_renewal():
    """
    Toggle subscription auto-renewal status.
    """
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    inst = Institution.query.get(g.institution_id)
    if not inst:
        return jsonify({'error': 'Institution not found'}), 404

    if 'auto_renewal' in data:
        inst.auto_renewal = bool(data['auto_renewal'])
    else:
        inst.auto_renewal = not bool(getattr(inst, 'auto_renewal', True))

    db.session.commit()

    state_str = 'enabled' if inst.auto_renewal else 'disabled'
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='toggle_auto_renewal',
        target_type='billing',
        target_id=g.institution_id,
        detail=f"Subscription auto-renewal was {state_str}",
        module='Billing & Plan',
        severity='low',
    )

    return jsonify({
        'message': f"Auto-renewal {state_str} successfully",
        'auto_renewal': bool(inst.auto_renewal),
    }), 200


@institution_bp.route('/billing/payment-methods', methods=['POST'])
@require_role('institution_admin')
@require_institution
def add_payment_method():
    """
    Add a new tokenized/masked payment card.
    """
    from app.models.billing import PaymentMethod

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    if data.get('card_number') is not None:
        return jsonify({
            'error': 'Raw card numbers are not accepted; submit a tokenized payment method or last4 digits only.',
        }), 400
    ALLOWED_BRANDS = {'VISA', 'Mastercard', 'RuPay', 'Amex', 'Discover'}
    raw_last4 = str(data.get('last4') or '').strip()
    if not raw_last4.isascii() or not raw_last4.isdigit() or len(raw_last4) != 4:
        return jsonify({'error': 'last4 must be exactly 4 ASCII digits'}), 400
    last4 = raw_last4

    cardholder = str(data.get('cardholder_name') or 'Institution Admin').strip()[:120]
    try:
        exp_month = int(data.get('exp_month') or 12)
        exp_year = int(data.get('exp_year') or 2028)
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid expiration date'}), 400
    if not (1 <= exp_month <= 12) or not (2024 <= exp_year <= 2060):
        return jsonify({'error': 'Expiration month/year out of range'}), 400

    card_brand = str(data.get('card_brand') or 'VISA').strip()
    if card_brand not in ALLOWED_BRANDS:
        card_brand = 'VISA'

    is_default = bool(data.get('is_default', True))
    if is_default:
        PaymentMethod.query.filter_by(institution_id=g.institution_id).update({'is_default': False})

    pm = PaymentMethod(
        institution_id=g.institution_id,
        card_brand=card_brand,
        last4=last4,
        exp_month=exp_month,
        exp_year=exp_year,
        cardholder_name=cardholder,
        is_default=is_default,
    )
    db.session.add(pm)
    db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='add_payment_method',
        target_type='payment_method',
        target_id=pm.id,
        detail=f"Added new payment method {card_brand} ending in {last4}",
        module='Billing & Plan',
        severity='low',
    )

    return jsonify({
        'message': f"Payment method {card_brand} •••• {last4} added successfully",
        'payment_method': pm.to_dict(),
    }), 201


@institution_bp.route('/billing/payment-methods/<pm_id>', methods=['DELETE'])
@require_role('institution_admin')
@require_institution
def delete_payment_method(pm_id):
    """
    Remove a stored payment method.
    """
    from app.models.billing import PaymentMethod

    pm = PaymentMethod.query.filter_by(id=pm_id, institution_id=g.institution_id).first_or_404()
    last4 = pm.last4
    brand = pm.card_brand

    db.session.delete(pm)
    db.session.commit()

    remaining = PaymentMethod.query.filter_by(institution_id=g.institution_id).first()
    if remaining and not remaining.is_default:
        remaining.is_default = True
        db.session.commit()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='delete_payment_method',
        target_type='payment_method',
        target_id=pm_id,
        detail=f"Removed payment method {brand} ending in {last4}",
        module='Billing & Plan',
        severity='low',
    )

    return jsonify({'message': f"Payment method {brand} •••• {last4} deleted"}), 200


@institution_bp.route('/billing/invoices/<invoice_id>/download', methods=['GET'])
def download_invoice(invoice_id):
    """
    Render a printable HTML invoice receipt (default) or JSON (?format=json).
    Accepts either Authorization: Bearer or access_token cookie so browser tabs work seamlessly.
    """
    import html as _html
    from app.auth.utils import validate_manual_token_user
    from app.models.billing import Invoice

    raw_token = None
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        raw_token = auth_header[7:].strip()
    if not raw_token:
        raw_token = request.cookies.get('access_token')
    if not raw_token:
        return jsonify({'error': 'Authentication required'}), 401

    user, err_resp = validate_manual_token_user(raw_token)
    if err_resp is not None:
        return err_resp
    if user.role not in ('institution_admin', 'platform_admin'):
        return jsonify({'error': 'Forbidden'}), 403

    if user.role == 'platform_admin':
        inv = Invoice.query.filter(
            or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id)
        ).first_or_404()
    else:
        inv = Invoice.query.filter_by(id=invoice_id, institution_id=user.institution_id).first()
        if not inv:
            inv = Invoice.query.filter_by(invoice_number=invoice_id, institution_id=user.institution_id).first_or_404()

    inst = Institution.query.get(inv.institution_id)
    inv_dict = inv.to_dict()
    line_items = inv_dict['items'] or [{'description': f'{inv.plan} Subscription ({inv.billing_cycle or "monthly"})', 'amount': inv.amount}]

    fmt = (request.args.get('format') or 'html').strip().lower()
    if fmt == 'json':
        receipt_data = {
            'receipt_title': 'NexLab Official Invoice',
            'invoice_number': inv.invoice_number,
            'date': inv_dict['date'],
            'due_date': inv_dict['due_date_formatted'],
            'institution': {
                'name': inst.name if inst else 'Institution',
                'code': inst.code if inst else '',
                'billing_email': (inst.billing_email or inst.contact_email or '') if inst else '',
                'address': (inst.address or '') if inst else '',
            },
            'plan': inv.plan,
            'billing_cycle': inv.billing_cycle or 'monthly',
            'amount': inv.amount,
            'currency': inv.currency or '₹',
            'amount_formatted': inv_dict['amount_formatted'],
            'status': (inv.status or 'pending').upper(),
            'payment_method': inv.payment_method,
            'line_items': line_items,
            'notes': inv.notes or '',
            'issued_by': 'NexLab Virtual Labs Platform',
        }
        import re as _re
        from werkzeug.utils import secure_filename
        safe_name = _re.sub(r'\.{2,}', '_', secure_filename(str(inv.invoice_number or 'invoice'))).strip('._') or 'invoice'
        response = make_response(json.dumps(receipt_data, indent=2))
        response.headers['Content-Type'] = 'application/json; charset=utf-8'
        response.headers['Content-Disposition'] = f'attachment; filename="{safe_name}.json"'
        return response

    esc = _html.escape
    rows_html = ''.join(
        f'<tr><td>{esc(str(item.get("description", "Subscription")))}</td>'
        f'<td style="text-align:right;font-weight:600">{esc(inv.currency or "₹")}{float(item.get("amount", 0)):,.2f}</td></tr>'
        for item in line_items
    )
    status_upper = (inv.status or 'pending').upper()
    status_bg = '#ecfdf5' if inv.status == 'paid' else ('#fef3c7' if inv.status == 'pending' else '#fef2f2')
    status_fg = '#047857' if inv.status == 'paid' else ('#b45309' if inv.status == 'pending' else '#b91c1c')
    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Invoice {esc(inv.invoice_number)} — NexLab</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 32px 16px; }}
  .sheet {{ max-width: 760px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 36px; box-shadow: 0 4px 16px rgba(15,23,42,0.05); }}
  .top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; border-bottom: 1px solid #e2e8f0; padding-bottom: 20px; margin-bottom: 24px; }}
  .brand {{ font-size: 22px; font-weight: 800; color: #7c3aed; letter-spacing: -0.02em; }}
  .badge {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; background: {status_bg}; color: {status_fg}; }}
  .meta {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 28px; font-size: 14px; }}
  .label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; font-weight: 700; margin-bottom: 6px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 24px; }}
  th {{ text-align: left; font-size: 12px; text-transform: uppercase; color: #64748b; border-bottom: 1px solid #e2e8f0; padding: 10px 0; }}
  td {{ padding: 14px 0; border-bottom: 1px solid #f1f5f9; font-size: 14px; }}
  .total {{ display: flex; justify-content: flex-end; gap: 32px; font-size: 18px; font-weight: 800; color: #0f172a; padding-top: 8px; }}
  .notes {{ margin-top: 24px; padding: 14px 16px; background: #f8fafc; border-radius: 10px; font-size: 13px; color: #475569; }}
  .actions {{ margin-top: 28px; display: flex; justify-content: flex-end; }}
  .btn {{ background: #7c3aed; color: #fff; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 13px; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .sheet {{ border: none; box-shadow: none; }} .actions {{ display: none; }} }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="top">
      <div>
        <div class="brand">NexLab</div>
        <div style="font-size:13px;color:#64748b;margin-top:4px;">Virtual Labs Platform</div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:20px;font-weight:800;">INVOICE</div>
        <div style="font-size:13px;color:#475569;margin:4px 0 8px;">{esc(inv.invoice_number)}</div>
        <span class="badge">{esc(status_upper)}</span>
      </div>
    </div>
    <div class="meta">
      <div>
        <div class="label">Billed To</div>
        <div style="font-weight:700;font-size:15px;">{esc(inst.name if inst else 'Institution')}</div>
        <div style="color:#475569;">{esc((inst.billing_email or inst.contact_email or '') if inst else '')}</div>
        <div style="color:#64748b;margin-top:4px;">{esc((inst.address or '') if inst else '')}</div>
      </div>
      <div style="text-align:right;">
        <div class="label">Invoice Details</div>
        <div><strong>Issue Date:</strong> {esc(inv_dict['date'] or '—')}</div>
        <div><strong>Due Date:</strong> {esc(inv_dict['due_date_formatted'] or '—')}</div>
        <div><strong>Billing Cycle:</strong> {esc((inv.billing_cycle or 'monthly').capitalize())}</div>
        <div><strong>Payment Method:</strong> {esc(inv.payment_method or '—')}</div>
      </div>
    </div>
    <table>
      <thead><tr><th>Description</th><th style="text-align:right;">Amount</th></tr></thead>
      <tbody>{rows_html}</tbody>
    </table>
    <div class="total">
      <span>Total</span>
      <span>{esc(inv_dict['amount_formatted'])}</span>
    </div>
    {f'<div class="notes"><strong>Notes:</strong> {esc(inv.notes)}</div>' if inv.notes else ''}
    <div class="actions">
      <button class="btn" onclick="window.print()">Print / Save as PDF</button>
    </div>
  </div>
</body>
</html>"""
    import re as _re
    from werkzeug.utils import secure_filename
    safe_name = _re.sub(r'\.{2,}', '_', secure_filename(str(inv.invoice_number or 'invoice'))).strip('._') or 'invoice'
    response = make_response(html_doc)
    response.headers['Content-Type'] = 'text/html; charset=utf-8'
    response.headers['Content-Disposition'] = f'inline; filename="{safe_name}.html"'
    return response


# ══════════════════════════════════════════════════════════════════════════════
# 19. HELP & FAQ MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════

HELP_TOPIC_ALIASES = {
    'user_management': 'users',
    'academic_sessions': 'academic',
    'sessions_labs': 'academic',
    'analytics_reports': 'analytics',
    'billing_subscription': 'billing',
    'billing_plans': 'billing',
    'account_security': 'security',
}

HELP_TOPICS_CATALOG = [
    {
        'id': 'getting_started',
        'title': 'Getting Started',
        'description': 'Learn the basics and set up your institution',
        'icon': 'rocket',
        'article_count': 0,
    },
    {
        'id': 'users',
        'title': 'User Management',
        'description': 'Add, edit, and manage students & instructors',
        'icon': 'users',
        'article_count': 0,
    },
    {
        'id': 'academic',
        'title': 'Academic & Sessions',
        'description': 'Create subjects, batches and schedule sessions',
        'icon': 'graduation_cap',
        'article_count': 0,
    },
    {
        'id': 'analytics',
        'title': 'Analytics & Reports',
        'description': 'Understand insights, AI usage and generate reports',
        'icon': 'bar_chart',
        'article_count': 0,
    },
    {
        'id': 'billing',
        'title': 'Billing & Subscription',
        'description': 'Manage plans, payments and invoices',
        'icon': 'credit_card',
        'article_count': 0,
    },
    {
        'id': 'security',
        'title': 'Security & Compliance',
        'description': 'Manage AI governance, audit logs and retention policies',
        'icon': 'shield',
        'article_count': 0,
    },
]

DEFAULT_FAQ_SEEDS = [
    {
        'category': 'getting_started',
        'category_title': 'Getting Started',
        'question': 'What is the recommended order to set up Academic Structure?',
        'answer': 'Create an Academic Year first, then add Batches under that year, Departments, Sections, and Subjects. Finally, open Enroll & Assign to enroll students into sections and assign instructors to subjects.',
        'tags': ['academic', 'setup', 'batches', 'sections', 'enroll', 'getting started'],
        'order': 1,
    },
    {
        'category': 'users',
        'category_title': 'User Management',
        'question': 'How do I add students or instructors in bulk?',
        'answer': 'Go to Users -> Add User -> Bulk CSV Import. Upload a CSV with full_name, email, role, and optional roll_number or staff_id. Temporary passwords are generated automatically and require a reset on first login.',
        'tags': ['add students', 'csv', 'bulk import', 'users', 'instructors'],
        'order': 2,
    },
    {
        'category': 'users',
        'category_title': 'User Management',
        'question': 'How can a user reset a forgotten password?',
        'answer': 'Users can click "Forgot password?" on the login screen to receive a 6-digit verification code via email, or an Institution Admin can open Users -> Row Menu -> Reset Password to issue a temporary password.',
        'tags': ['reset password', 'forgot password', 'login', 'security', 'users'],
        'order': 3,
    },
    {
        'category': 'academic',
        'category_title': 'Academic & Sessions',
        'question': 'How do I schedule a lab session for one or more sections?',
        'answer': 'Open Sessions -> Schedule Lab Session, choose the Subject, Section(s), Instructor, local date/time, and duration. Scheduled sessions appear in Upcoming and Timetable and notify enrolled students.',
        'tags': ['schedule session', 'lab', 'calendar', 'upcoming', 'timetable'],
        'order': 4,
    },
    {
        'category': 'analytics',
        'category_title': 'Analytics & Reports',
        'question': 'How do I export analytics reports for leadership reviews?',
        'answer': 'In Analytics, use the Export dropdown in the top right to download CSV summaries per module or trigger Print / PDF Report for a formatted executive snapshot.',
        'tags': ['download report', 'analytics', 'export', 'csv', 'pdf'],
        'order': 5,
    },
    {
        'category': 'analytics',
        'category_title': 'Analytics & Reports',
        'question': 'How does AI Usage & Quota enforcement work for students and instructors?',
        'answer': 'Every AI call (Code Hint, Error Explainer, Quiz Generator, Viva Questions, and AI Coach) passes through the centralized AI Gate. Open AI & Usage to set per-role or per-user monthly token quotas, enable or disable individual features, and review live latency and cost logs.',
        'tags': ['ai usage', 'quota', 'tokens', 'ai gate', 'governance', 'features'],
        'order': 6,
    },
    {
        'category': 'billing',
        'category_title': 'Billing & Subscription',
        'question': 'How do plan limits and upgrades work?',
        'answer': 'Visit Billing & Plan to compare Free, Starter, Pro, and Enterprise quotas for students, instructors, subjects, and AI tokens. Switching plans updates your institution quotas immediately and records invoices in Billing History.',
        'tags': ['billing issues', 'plans', 'upgrade', 'quota', 'invoices', 'subscription'],
        'order': 7,
    },
    {
        'category': 'security',
        'category_title': 'Security & Compliance',
        'question': 'How do I configure data retention, PII redaction, and audit log exports?',
        'answer': 'Open Security & Compliance to configure retention windows (submission logs, AI prompt logs, and audit trails) and export compliance CSVs. Open AI & Usage -> Safety & Governance to toggle PII masking, prompt injection blocking, and exam-mode AI lockdown.',
        'tags': ['security', 'compliance', 'retention', 'pii', 'audit logs', 'exam mode'],
        'order': 8,
    },
]

HELPFUL_RESOURCES_LIST = [
    {
        'id': 'admin_quickstart',
        'title': 'Institution Setup Checklist',
        'description': 'Step-by-step onboarding from Academic Year to first live lab',
        'icon': 'book',
        'link': '/institution/academic',
        'content': [
            '1. Create an Academic Year, Departments, Batches, and Sections under Academic.',
            '2. Import students and instructors via CSV under Users -> Bulk Import.',
            '3. Create Subjects, attach custom icons or syllabus notes, and assign instructors.',
            '4. Configure AI feature toggles and monthly token quotas under AI & Usage.',
            '5. Schedule recurring lab sessions in Sessions & Timetable and announce to batches.',
        ],
    },
    {
        'id': 'ai_governance_guide',
        'title': 'AI Governance & Quotas Guide',
        'description': 'Control token budgets, feature flags, and exam-mode lockdown',
        'icon': 'shield',
        'link': '/institution/ai-usage',
        'content': [
            '• Centralized AI Gate: Every student, instructor, and admin AI request checks feature toggles, exam-mode lock, daily institution cap, and per-user monthly token quota.',
            '• Bulk Role Quotas: Set baseline monthly token allocations for Students or Instructors in one click, then override individual power users as needed.',
            '• Safety Controls: Toggle PII masking, prompt-injection filtering, and data retention policies from Safety & Governance.',
            '• Auditability: Inspect full per-request token, latency, cost, and error logs and export CSV reports.',
        ],
    },
    {
        'id': 'security_compliance_guide',
        'title': 'Security & Audit Runbook',
        'description': 'Retention schedules, audit trail reviews, and role hygiene',
        'icon': 'code',
        'link': '/institution/security',
        'content': [
            '• Retention Policy: Configure retention periods for code submissions, AI interaction logs, and admin audit trails directly in Security & Compliance.',
            '• Audit Logs: Every user import, role change, quota override, and billing change is recorded with actor, timestamp, and severity.',
            '• Password Hygiene: Enforce temporary password resets on first login for bulk-imported accounts.',
        ],
    },
    {
        'id': 'best_practices',
        'title': 'Billing & Capacity Best Practices',
        'description': 'Track seat utilization and prevent mid-semester quota blocks',
        'icon': 'star',
        'link': '/institution/billing',
        'content': [
            '• Monitor seat and AI token utilization weekly in Billing & Plan and AI & Usage.',
            '• Review users above 80% monthly token utilization before lab exams or capstone sprints.',
            '• Enable Exam Mode in AI & Usage -> Safety & Governance during graded assessments to prevent unauthorized AI assistance.',
        ],
    },
]


def _ensure_default_faqs():
    from app.models.help import FAQArticle
    if FAQArticle.query.count() == 0:
        for seed in DEFAULT_FAQ_SEEDS:
            db.session.add(FAQArticle(
                category=seed['category'],
                category_title=seed['category_title'],
                question=seed['question'],
                answer=seed['answer'],
                tags=json.dumps(seed['tags']),
                order=seed['order'],
                is_published=True,
                helpful_count=0,
                unhelpful_count=0,
            ))
        db.session.commit()


@institution_bp.route('/help/overview', methods=['GET'])
@require_role('institution_admin')
def get_help_overview():
    """
    Returns help topics, popular search keywords, support contact channels,
    helpful resources, and full searchable/filterable FAQ list from DB.
    """
    from app.models.help import FAQArticle

    _ensure_default_faqs()

    raw_category = (request.args.get('category') or '').strip().lower()
    category = HELP_TOPIC_ALIASES.get(raw_category, raw_category)
    search_q = (request.args.get('q') or '').strip().lower()

    query = FAQArticle.query.filter_by(is_published=True)

    if category and category != 'all':
        query = query.filter_by(category=category)

    if search_q:
        search_pattern = f"%{search_q}%"
        query = query.filter(
            or_(
                FAQArticle.question.ilike(search_pattern),
                FAQArticle.answer.ilike(search_pattern),
                FAQArticle.tags.ilike(search_pattern),
                FAQArticle.category_title.ilike(search_pattern),
            )
        )

    articles = query.order_by(FAQArticle.order.asc(), FAQArticle.helpful_count.desc()).all()
    faq_list = [art.to_dict() for art in articles]

    # Real per-topic article counts from published DB articles
    cat_counts = dict(
        db.session.query(FAQArticle.category, func.count(FAQArticle.id))
        .filter_by(is_published=True)
        .group_by(FAQArticle.category)
        .all()
    )
    topics_out = []
    for t in HELP_TOPICS_CATALOG:
        tc = dict(t)
        tc['article_count'] = int(cat_counts.get(t['id'], 0))
        topics_out.append(tc)

    return jsonify({
        'topics': topics_out,
        'popular_searches': [
            'Add students',
            'Schedule session',
            'AI usage',
            'Billing issues',
            'Reset password',
            'Retention',
        ],
        'support_info': {
            'live_chat': {
                'available': True,
                'status': 'FAQ Assistant Active',
            },
            'email': 'support@nexlab.io',
            'support_hours': 'Mon - Sat, 9:00 AM - 6:00 PM (IST)',
            'avg_response_time': '< 2 hours (business hours)',
        },
        'resources': HELPFUL_RESOURCES_LIST,
        'faqs': faq_list,
    }), 200


@institution_bp.route('/help/faqs/<faq_id>/rate', methods=['POST'])
@require_role('institution_admin')
def rate_faq(faq_id):
    """
    Rate an FAQ as helpful (True) or unhelpful (False).
    """
    from app.models.help import FAQArticle

    faq = FAQArticle.query.get_or_404(faq_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    is_helpful = bool(data.get('helpful', True))

    if is_helpful:
        faq.helpful_count = (faq.helpful_count or 0) + 1
    else:
        faq.unhelpful_count = (faq.unhelpful_count or 0) + 1

    db.session.commit()

    return jsonify({
        'message': 'Thank you for your feedback!',
        'helpful_count': faq.helpful_count,
        'unhelpful_count': faq.unhelpful_count,
    }), 200


@institution_bp.route('/help/tickets', methods=['POST'])
@require_role('institution_admin')
def create_support_ticket():
    """
    Submit a real support ticket with strict validation.
    """
    from app.models.help import SupportTicket
    import uuid

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    subject = (data.get('subject') or '').strip()
    message = (data.get('message') or '').strip()
    category = (data.get('category') or 'general').strip().lower()
    priority = (data.get('priority') or 'medium').strip().lower()

    if not subject or not message:
        return jsonify({'error': 'Subject and message are required.'}), 400
    if len(subject) > 255:
        return jsonify({'error': 'Subject must be 255 characters or fewer.'}), 400
    if len(message) > 5000:
        return jsonify({'error': 'Message must be 5000 characters or fewer.'}), 400

    valid_categories = {'technical', 'billing', 'academic', 'general', 'security', 'ai', 'account', 'bug', 'feature_request'}
    valid_priorities = {'low', 'medium', 'high', 'urgent'}
    if category not in valid_categories:
        return jsonify({'error': f'Invalid category. Allowed: {", ".join(sorted(valid_categories))}'}), 400
    if priority not in valid_priorities:
        return jsonify({'error': f'Invalid priority. Allowed: {", ".join(sorted(valid_priorities))}'}), 400

    from app.models.help import compute_sla_deadlines
    now = datetime.utcnow()
    sla_fr, sla_res = compute_sla_deadlines(priority, created_at=now)

    def _is_safe_ticket_url(u):
        if not isinstance(u, str):
            return False
        s = u.strip()
        if not s:
            return False
        if s.startswith('https://') or s.startswith('http://'):
            return True
        if s.startswith('/') and not s.startswith('//'):
            return True
        return False

    attachments = data.get('attachments')
    attachments_json = None
    if isinstance(attachments, list):
        safe_atts = []
        for att in attachments[:10]:
            if isinstance(att, str):
                if not _is_safe_ticket_url(att):
                    return jsonify({'error': 'Attachment URLs must use http://, https://, or a relative / path.'}), 400
                safe_atts.append(att.strip())
            elif isinstance(att, dict):
                att_url = att.get('url') or att.get('href')
                if att_url is not None and not _is_safe_ticket_url(att_url):
                    return jsonify({'error': 'Attachment URLs must use http://, https://, or a relative / path.'}), 400
                safe_atts.append(att)
        attachments_json = json.dumps(safe_atts)
    elif isinstance(data.get('attachments_json'), str):
        try:
            parsed_atts = json.loads(data.get('attachments_json'))
        except (TypeError, ValueError):
            return jsonify({'error': 'attachments_json must be valid JSON.'}), 400
        if not isinstance(parsed_atts, list):
            return jsonify({'error': 'attachments_json must be a JSON array.'}), 400
        safe_atts = []
        for att in parsed_atts[:10]:
            if isinstance(att, str):
                if not _is_safe_ticket_url(att):
                    return jsonify({'error': 'Attachment URLs must use http://, https://, or a relative / path.'}), 400
                safe_atts.append(att.strip())
            elif isinstance(att, dict):
                att_url = att.get('url') or att.get('href')
                if att_url is not None and not _is_safe_ticket_url(att_url):
                    return jsonify({'error': 'Attachment URLs must use http://, https://, or a relative / path.'}), 400
                safe_atts.append(att)
        attachments_json = json.dumps(safe_atts)

    context_payload = data.get('context')
    context_json = None
    if isinstance(context_payload, (dict, list)):
        context_json = json.dumps(context_payload)
    elif isinstance(data.get('context_json'), str):
        context_json = data.get('context_json')

    year = now.year
    ticket_num = f"TICK-{year}-{uuid.uuid4().hex[:6].upper()}"

    ticket_kwargs = dict(
        ticket_number=ticket_num,
        institution_id=g.institution_id,
        user_id=g.user_id,
        subject=subject,
        category=category,
        priority=priority,
        message=message,
        status='open',
        sla_first_response_due=sla_fr,
        sla_resolution_due=sla_res,
        attachments_json=attachments_json,
    )
    if hasattr(SupportTicket, 'requester_role'):
        ticket_kwargs['requester_role'] = 'institution_admin'
    if hasattr(SupportTicket, 'context_json') and context_json is not None:
        ticket_kwargs['context_json'] = context_json

    ticket = SupportTicket(**ticket_kwargs)
    db.session.add(ticket)
    db.session.commit()

    inst = Institution.query.get(g.institution_id)
    inst_name = inst.name if inst else 'Institution'
    from app.notifications import notify_platform_admins
    notify_platform_admins(
        notif_type='support',
        title=f'New Support Ticket #{ticket_num} ({priority.upper()})',
        message=f'{inst_name}: {subject}',
        commit=True,
    )

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='create_support_ticket',
        target_type='support_ticket',
        target_id=ticket.id,
        detail=f"Raised support ticket #{ticket_num}: {subject}",
        module='Help & Support',
        severity='low',
    )
    db.session.commit()

    return jsonify({
        'message': f"Support ticket #{ticket_num} created successfully! Our support team has been notified.",
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 201


@institution_bp.route('/help/tickets', methods=['GET'])
@require_role('institution_admin')
def list_support_tickets():
    """List support tickets submitted by this institution with optional status/search filters and counts."""
    from app.models.help import SupportTicket

    status_filter = (request.args.get('status') or 'all').strip().lower()
    search_q = (request.args.get('q') or '').strip()

    base_q = SupportTicket.query.filter_by(institution_id=g.institution_id)
    raw_counts = (
        db.session.query(SupportTicket.status, func.count(SupportTicket.id))
        .filter(SupportTicket.institution_id == g.institution_id)
        .group_by(SupportTicket.status)
        .all()
    )
    counts_map = {str(s): int(c) for s, c in raw_counts}
    counts = {
        'all': sum(counts_map.values()),
        'open': counts_map.get('open', 0),
        'in_progress': counts_map.get('in_progress', 0),
        'resolved': counts_map.get('resolved', 0),
        'closed': counts_map.get('closed', 0),
    }

    query = base_q
    if status_filter and status_filter != 'all':
        query = query.filter(SupportTicket.status == status_filter)
    if search_q:
        like = f'%{search_q}%'
        query = query.filter(or_(
            SupportTicket.ticket_number.ilike(like),
            SupportTicket.subject.ilike(like),
            SupportTicket.message.ilike(like),
        ))

    tickets = query.order_by(SupportTicket.updated_at.desc(), SupportTicket.created_at.desc()).all()
    user_ids = {t.user_id for t in tickets if t.user_id}
    users_map = {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    out = []
    for t in tickets:
        d = t.to_dict(include_replies=False, include_internal=False)
        d['created_by_name'] = users_map.get(t.user_id, 'Admin')
        out.append(d)

    return jsonify({
        'tickets': out,
        'counts': counts,
    }), 200


@institution_bp.route('/help/tickets/<ticket_id>', methods=['GET'])
@require_role('institution_admin')
def get_support_ticket_detail(ticket_id):
    """Fetch one institution support ticket with its public conversation thread."""
    from app.models.help import SupportTicket

    ticket = SupportTicket.query.filter_by(id=ticket_id, institution_id=g.institution_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404
    creator = User.query.get(ticket.user_id)
    d = ticket.to_dict(include_replies=True, include_internal=False)
    d['created_by_name'] = creator.full_name if creator else 'Admin'
    return jsonify({'ticket': d}), 200


@institution_bp.route('/help/tickets/<ticket_id>/replies', methods=['POST'])
@require_role('institution_admin')
def reply_institution_support_ticket(ticket_id):
    """Post a follow-up reply on an institution support ticket."""
    from app.models.help import SupportTicket, SupportTicketReply
    from app.notifications import notify_platform_admins

    ticket = SupportTicket.query.filter_by(id=ticket_id, institution_id=g.institution_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    body = (data.get('body') or data.get('message') or '').strip()
    if not body:
        return jsonify({'error': 'Reply message is required.'}), 400
    if len(body) > 5000:
        return jsonify({'error': 'Reply message must be 5000 characters or fewer.'}), 400

    actor = User.query.get(g.user_id)
    reply = SupportTicketReply(
        ticket_id=ticket.id,
        sender_id=g.user_id,
        sender_role='institution_admin',
        sender_name=(actor.full_name if actor and actor.full_name else 'Institution Admin'),
        body=body,
        is_internal=False,
    )
    db.session.add(reply)
    if ticket.status in ('resolved', 'closed'):
        ticket.status = 'open'
        ticket.resolved_at = None
    ticket.updated_at = datetime.utcnow()

    inst = Institution.query.get(g.institution_id)
    notify_platform_admins(
        notif_type='support',
        title=f'Reply on Ticket #{ticket.ticket_number}',
        message=f'{inst.name if inst else "Institution"}: {body[:140]}',
        commit=False,
    )
    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='reply_support_ticket',
        target_type='support_ticket',
        target_id=ticket.id,
        detail=f'Added reply to support ticket #{ticket.ticket_number}',
        module='Help & Support',
        severity='low',
    )
    db.session.commit()
    return jsonify({
        'message': 'Reply posted.',
        'reply': reply.to_dict(),
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 201


@institution_bp.route('/help/tickets/<ticket_id>/status', methods=['PATCH'])
@require_role('institution_admin')
def update_institution_ticket_status(ticket_id):
    """Allow institution admin to close or reopen their own support ticket."""
    from app.models.help import SupportTicket

    ticket = SupportTicket.query.filter_by(id=ticket_id, institution_id=g.institution_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    new_status = (data.get('status') or '').strip().lower()
    if new_status not in ('open', 'closed'):
        return jsonify({'error': 'Institution admins can only set status to open or closed.'}), 400

    ticket.status = new_status
    if new_status == 'closed' and not ticket.resolved_at:
        ticket.resolved_at = datetime.utcnow()
    elif new_status == 'open':
        ticket.resolved_at = None
    ticket.updated_at = datetime.utcnow()

    _write_audit(
        actor_id=g.user_id,
        institution_id=g.institution_id,
        action='update_support_ticket_status',
        target_type='support_ticket',
        target_id=ticket.id,
        detail=f'Set support ticket #{ticket.ticket_number} status to {new_status}',
        module='Help & Support',
        severity='low',
    )
    db.session.commit()
    return jsonify({
        'message': f'Ticket #{ticket.ticket_number} marked {new_status}.',
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 200


@institution_bp.route('/help/assistant', methods=['POST'])
@require_role('institution_admin')
def help_assistant():
    """Search published FAQ articles to answer institution admin help questions."""
    from app.models.help import FAQArticle
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    message = (data.get('message') or '').strip()
    if not message:
        return jsonify({'error': 'message is required'}), 400

    _ensure_default_faqs()
    tokens = [t.lower() for t in re.findall(r'[A-Za-z0-9]{3,}', message)]
    articles = FAQArticle.query.filter_by(is_published=True).order_by(
        FAQArticle.order.asc(), FAQArticle.helpful_count.desc()
    ).all()

    scored = []
    q_lower = message.lower()
    for art in articles:
        haystack = ' '.join([
            art.question or '',
            art.answer or '',
            art.tags or '',
            art.category_title or '',
        ]).lower()
        score = 0
        if q_lower in haystack:
            score += 5
        for tok in tokens:
            if tok in (art.question or '').lower():
                score += 3
            elif tok in (art.tags or '').lower() or tok in (art.category_title or '').lower():
                score += 2
            elif tok in haystack:
                score += 1
        if score > 0:
            scored.append((score, art))

    scored.sort(key=lambda x: (-x[0], -(x[1].helpful_count or 0)))
    top = [art for _, art in scored[:3]]

    if top:
        primary = top[0]
        reply = f"{primary.question}\n\n{primary.answer}"
        if len(top) > 1:
            related = ', '.join(a.question for a in top[1:])
            reply += f"\n\nRelated guides: {related}"
        return jsonify({
            'reply': reply,
            'matched_articles': [a.to_dict() for a in top],
            'suggest_ticket': False,
        }), 200

    return jsonify({
        'reply': 'I could not find an exact FAQ match for that question. You can open a support ticket below and our engineering support team will respond with institution-specific help.',
        'matched_articles': [],
        'suggest_ticket': True,
    }), 200


# ── AI Usage, Governance, Quotas, Features & Security ──────────────────────────
from app.institution.ai_routes import init_ai_routes
init_ai_routes(institution_bp)







@institution_bp.route('/jobs/<job_id>', methods=['GET'])
@require_role('institution_admin', 'platform_admin')
def get_institution_background_job(job_id):
    """Poll status/result of an asynchronous institution background job."""
    from app.models.admin_copilot import AIAsyncJob
    if g.institution_id is not None:
        job = AIAsyncJob.query.filter_by(id=job_id, institution_id=g.institution_id).first()
    elif g.role == 'platform_admin':
        job = AIAsyncJob.query.filter_by(id=job_id).first()
    else:
        job = AIAsyncJob.query.filter_by(id=job_id, user_id=g.user_id).first()
    if not job:
        return jsonify({'error': 'Job not found'}), 404
    job_dict = job.to_dict()
    job_dict.pop('input_payload', None)
    return jsonify({'job': job_dict}), 200


_CURRENCY_SYMBOLS = {
    'INR': '₹',
    'USD': '$',
    'EUR': '€',
    'GBP': '£',
    'AED': 'AED ',
    'SGD': 'S$',
    'AUD': 'A$',
    'CAD': 'C$',
    'JPY': '¥',
}


@institution_bp.route('/billing/checkout', methods=['POST'])
@require_role('institution_admin')
@require_institution
def create_institution_checkout():
    """Initiate a self-serve plan checkout (Razorpay/Stripe when keys exist, else admin-approval request)."""
    import os as _os
    import uuid as _uuid
    from app.models.plan_catalog import PlanTier
    from app.models.billing import Invoice, PlanChangeRequest

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    plan_key = (data.get('plan_key') or data.get('plan') or '').strip().lower()
    billing_cycle = (data.get('billing_cycle') or 'monthly').strip().lower()
    provider = (data.get('provider') or 'razorpay').strip().lower()
    if billing_cycle not in ('monthly', 'yearly'):
        return jsonify({'error': 'billing_cycle must be "monthly" or "yearly"'}), 400
    if provider not in ('razorpay', 'stripe'):
        return jsonify({'error': 'provider must be "razorpay" or "stripe"'}), 400

    tier = PlanTier.query.filter_by(key=plan_key, scope='institution', is_active=True).first()
    if not tier:
        return jsonify({'error': 'Invalid or unavailable institution plan'}), 400
    if tier.key == 'free':
        return jsonify({'error': 'Free plan does not require payment checkout. Contact support to downgrade.'}), 400

    raw_price = tier.price_yearly if billing_cycle == 'yearly' else tier.price_monthly
    if billing_cycle == 'yearly' and raw_price is None:
        return jsonify({'error': 'Yearly billing is not available for this plan'}), 400
    amount = float(raw_price or 0.0)
    if amount <= 0:
        return jsonify({'error': 'Selected plan requires custom enterprise quoting'}), 400

    inst = db.session.get(Institution, g.institution_id)
    if inst and (inst.plan or '').strip().lower() == tier.key:
        return jsonify({'error': 'Institution is already on the selected plan.'}), 409

    existing_pending = PlanChangeRequest.query.filter_by(
        institution_id=g.institution_id,
        requested_plan=tier.key,
        status='pending',
    ).first()
    if existing_pending:
        return jsonify({
            'error': 'A pending upgrade request for this plan already exists.',
            'request_id': existing_pending.id,
        }), 409

    currency_code = (tier.currency or 'INR').upper()
    currency_symbol = _CURRENCY_SYMBOLS.get(currency_code, f'{currency_code} ')

    rzp_id = (_os.environ.get('RAZORPAY_KEY_ID') or '').strip()
    rzp_secret = (_os.environ.get('RAZORPAY_KEY_SECRET') or '').strip()
    stripe_key = (_os.environ.get('STRIPE_SECRET_KEY') or '').strip()
    is_gateway = (provider == 'razorpay' and bool(rzp_id and rzp_secret)) or (provider == 'stripe' and bool(stripe_key))

    inv_num = f"INV-{datetime.utcnow().strftime('%Y%m%d')}-{_uuid.uuid4().hex[:6].upper()}"
    invoice = Invoice(
        institution_id=g.institution_id,
        billing_scope='institution',
        invoice_number=inv_num,
        amount=amount,
        currency=currency_symbol,
        plan=tier.name,
        billing_cycle=billing_cycle,
        status='pending',
        payment_method=provider.title(),
        payment_provider=provider,
        provider_reference=inv_num if is_gateway else None,
        notes=f'Checkout initiated for {tier.key} ({billing_cycle})',
    )
    db.session.add(invoice)
    db.session.flush()

    req = PlanChangeRequest(
        institution_id=g.institution_id,
        requested_by=g.user_id,
        current_plan=inst.plan if inst else 'free',
        requested_plan=tier.key,
        billing_cycle=billing_cycle,
        status='pending',
        notes=f'Invoice {inv_num} ({provider})',
    )
    db.session.add(req)
    db.session.commit()

    try:
        from app.notifications import notify_platform_admins
        notify_platform_admins(
            notif_type='billing',
            title=f'Plan Checkout Request: {tier.name}',
            message=f'{inst.name if inst else g.institution_id} initiated checkout for {tier.name} ({billing_cycle}) — Invoice {inv_num}.',
            commit=True,
        )
    except Exception:
        pass
    _write_audit(
        g.user_id,
        g.institution_id,
        'billing_checkout_initiated',
        'plan_change_request',
        req.id,
        f'Initiated checkout for {tier.key} ({billing_cycle}), invoice {inv_num}, provider {provider}',
    )

    from app.institution.quota import (
        to_minor_units,
        _create_razorpay_order,
        _create_stripe_checkout_session,
    )
    amount_minor = to_minor_units(amount, currency_code)

    if provider == 'razorpay' and rzp_id and rzp_secret:
        notes_payload = {
            'invoice_id': invoice.id,
            'invoice_number': inv_num,
            'institution_id': g.institution_id,
            'plan_key': tier.key,
        }
        try:
            order = _create_razorpay_order(
                key_id=rzp_id,
                key_secret=rzp_secret,
                amount_minor=amount_minor,
                currency=currency_code,
                receipt=inv_num,
                notes=notes_payload,
            )
        except RuntimeError as exc:
            invoice.status = 'failed'
            invoice.notes = f'{invoice.notes or ""} | Gateway error: {exc}'.strip()
            req.status = 'cancelled'
            req.review_note = f'Gateway order creation failed: {exc}'[:500]
            db.session.commit()
            return jsonify({'error': str(exc), 'invoice_id': invoice.id}), 503
        order_id = str(order['id'])[:128]
        invoice.provider_reference = order_id
        db.session.commit()
        return jsonify({
            'mode': 'gateway',
            'provider': 'razorpay',
            'key_id': rzp_id,
            'order_id': order_id,
            'amount_paise': amount_minor,
            'currency': currency_code,
            'invoice_id': invoice.id,
            'invoice_number': inv_num,
            'provider_reference': order_id,
            'request_id': req.id,
            'notes': notes_payload,
        }), 201

    if provider == 'stripe' and stripe_key:
        origin = (_os.environ.get('FRONTEND_URL') or request.host_url or '').rstrip('/')
        success_url = f'{origin}/institution/billing?checkout=success&invoice={inv_num}'
        cancel_url = f'{origin}/institution/billing?checkout=cancelled&invoice={inv_num}'
        meta = {
            'invoice_id': invoice.id,
            'invoice_number': inv_num,
            'institution_id': g.institution_id,
            'plan_key': tier.key,
        }
        try:
            session = _create_stripe_checkout_session(
                secret_key=stripe_key,
                amount_minor=amount_minor,
                currency=currency_code,
                product_name=f'{tier.name} ({billing_cycle})',
                client_reference_id=inv_num,
                success_url=success_url,
                cancel_url=cancel_url,
                metadata=meta,
            )
        except RuntimeError as exc:
            invoice.status = 'failed'
            invoice.notes = f'{invoice.notes or ""} | Gateway error: {exc}'.strip()
            req.status = 'cancelled'
            req.review_note = f'Gateway order creation failed: {exc}'[:500]
            db.session.commit()
            return jsonify({'error': str(exc), 'invoice_id': invoice.id}), 503
        session_id = str(session['id'])[:128]
        invoice.provider_reference = session_id
        db.session.commit()
        return jsonify({
            'mode': 'gateway',
            'provider': 'stripe',
            'session_id': session_id,
            'checkout_url': session.get('url'),
            'amount_cents': amount_minor,
            'currency': currency_code.lower(),
            'invoice_id': invoice.id,
            'invoice_number': inv_num,
            'provider_reference': session_id,
            'request_id': req.id,
        }), 201

    return jsonify({
        'mode': 'manual_request',
        'provider': 'manual',
        'invoice_id': invoice.id,
        'invoice_number': inv_num,
        'request_id': req.id,
        'amount': amount,
        'currency': currency_code,
        'message': 'Upgrade request submitted. Payment gateway keys are not enabled in this environment; platform admin can approve directly.',
    }), 201
