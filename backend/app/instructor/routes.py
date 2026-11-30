"""
Instructor Blueprint
Handles: experiments, sessions, live monitoring, grading, viva, analytics
"""
from flask import Blueprint, request, jsonify, g, current_app
from app.auth.utils import require_role
from app.extensions import db, socketio
from app.exec_engine.availability import execution_is_enabled
from app.models.experiment import Experiment, TestCase, ContentModule, QuizQuestion, ContentProgress
from app.models.session import LabSession, SessionAttendance
from app.models.submission import CodeAttempt, CodeVersion
from app.models.grading import Grade, InlineComment, VivaSession
from app.models.knowledge import StudentRanking, ConceptMastery, FocusScore
from app.models.feedback import PlagiarismFlag, SessionFeedback, Notification
from app.models.academic import SectionSubject, Section, SectionStudent, Batch
from app.models.subject import Subject
from app.models.user import User
from app.models.conductor import Checkpoint, CheckpointProgress, LivePageState, InstructorSettings
from app.models.proctor_event import ProctorEvent
from app.ai.groq_client import groq_single
from app.institution.audit import write_audit
from app.services.content_publish import publish_experiment_content
from sqlalchemy import func, or_, and_, case
from datetime import datetime, timedelta, timezone
import uuid
import re
import json
import statistics
import subprocess

instructor_bp = Blueprint('instructor', __name__)


def _parse_iso(raw):
    """Parse an ISO-8601 timestamp string into a naive UTC datetime."""
    if not raw:
        return None
    try:
        s = str(raw).strip()
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None



def _instructor_ss_query():
    """Query SectionSubjects for current instructor or co-instructor (or all for institution_admin)."""
    q = SectionSubject.query.filter_by(institution_id=g.institution_id)
    if g.role != 'institution_admin':
        q = q.filter(or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        ))
    return q


def _require_instructor_experiment(exp_id: str):
    """Return Experiment scoped to tenant and instructor/co-instructor assignment, or None."""
    exp = Experiment.query.filter_by(id=exp_id, institution_id=g.institution_id).first()
    if not exp:
        return None
    if g.role == 'instructor':
        if exp.instructor_id == g.user_id:
            return exp
        if exp.subject_id:
            assigned = _instructor_ss_query().filter(SectionSubject.subject_id == exp.subject_id).first()
            if assigned:
                return exp
        return None
    return exp


def _require_instructor_session(session_id: str):
    """Return LabSession scoped to tenant and instructor/co-instructor assignment, or None."""
    sess = LabSession.query.filter_by(id=session_id, institution_id=g.institution_id).first()
    if not sess:
        return None
    if g.role == 'instructor':
        if not sess.section_subject_id:
            return None
        assigned = _instructor_ss_query().filter(SectionSubject.id == sess.section_subject_id).first()
        if not assigned:
            return None
    return sess


def _instructor_assigned_student_ids(subject_id=None):
    """Return set of student_ids enrolled in the instructor's assigned sections (optionally
    filtered to subject_id), or None for institution_admin."""
    if g.role == 'institution_admin':
        return None
    ss_q = _instructor_ss_query()
    if subject_id:
        ss_q = ss_q.filter(SectionSubject.subject_id == subject_id)
    sec_ids = [s.section_id for s in ss_q.all() if s.section_id]
    if not sec_ids:
        return set()
    return {
        r[0] for r in db.session.query(SectionStudent.student_id)
        .filter(SectionStudent.section_id.in_(sec_ids)).all()
    }


# ── Instructor Dashboard + Teaching Assignments ────────────────────────────────

@instructor_bp.route('/section-subjects', methods=['GET'])
@require_role('instructor', 'institution_admin')
def my_section_subjects():
    """All section-subjects assigned to this instructor (with names + headcount)."""
    assignments = _instructor_ss_query().all()

    if not assignments:
        return jsonify({'section_subjects': []}), 200

    subject_ids = {ss.subject_id for ss in assignments if ss.subject_id}
    section_ids = {ss.section_id for ss in assignments if ss.section_id}

    subjects = {s.id: s for s in Subject.query.filter(Subject.id.in_(subject_ids)).all()} if subject_ids else {}
    sections = {s.id: s for s in Section.query.filter(Section.id.in_(section_ids)).all()} if section_ids else {}

    batch_ids = {s.batch_id for s in sections.values() if s.batch_id}
    from app.models.academic import Batch, AcademicYear, Department
    batches = {b.id: b for b in Batch.query.filter(Batch.id.in_(batch_ids)).all()} if batch_ids else {}
    year_ids = {b.year_id for b in batches.values() if b.year_id}
    years = {y.id: y for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}
    dept_ids = ({b.department_id for b in batches.values() if getattr(b, "department_id", None)} |
                {s.department_id for s in subjects.values() if getattr(s, "department_id", None)})
    departments = {d.id: d for d in Department.query.filter(Department.id.in_(dept_ids)).all()} if dept_ids else {}

    student_counts = {}
    if section_ids:
        counts = db.session.query(
            SectionStudent.section_id, func.count(SectionStudent.student_id)
        ).filter(SectionStudent.section_id.in_(section_ids)).group_by(SectionStudent.section_id).all()
        student_counts = {sec_id: c for sec_id, c in counts}

    exp_counts = {}
    if subject_ids:
        counts = db.session.query(
            Experiment.subject_id, func.count(Experiment.id)
        ).filter(
            Experiment.institution_id == g.institution_id,
            Experiment.subject_id.in_(subject_ids)
        ).group_by(Experiment.subject_id).all()
        exp_counts = {subj_id: c for subj_id, c in counts}

    result = []
    for ss in assignments:
        subject = subjects.get(ss.subject_id)
        section = sections.get(ss.section_id)
        batch = batches.get(section.batch_id) if section else None
        year = years.get(batch.year_id) if batch else None
        dept_id = (getattr(subject, "department_id", None) if subject else None) or (getattr(batch, "department_id", None) if batch else None)
        dept = departments.get(dept_id) if dept_id else None
        subj_active = bool(getattr(subject, 'is_active', True)) if subject else True
        sec_active = bool(getattr(section, 'is_active', True)) if section else True
        year_active = bool(getattr(year, 'is_active', True)) if year else True
        is_archived = not (subj_active and sec_active and year_active)
        if request.args.get('include_archived', 'true').lower() == 'false' and is_archived:
            continue
        result.append({
            'section_subject_id': ss.id,
            'subject_id': ss.subject_id,
            'subject_name': subject.name if subject else '',
            'subject_code': subject.code if subject else '',
            'total_marks': getattr(subject, 'total_marks', 100) if subject else 100,
            'icon': (getattr(subject, 'icon', None) or 'datastruct') if subject else 'datastruct',
            'subject_icon': (getattr(subject, 'icon', None) or 'datastruct') if subject else 'datastruct',
            'description': subject.description if subject else '',
            'department_id': dept.id if dept else None,
            'department_name': dept.name if dept else 'General Department',
            'department_code': dept.code if dept else 'GEN',
            'year_id': year.id if year else None,
            'academic_year': year.year_label if year else 'Current Year',
            'batch_id': batch.id if batch else None,
            'batch_name': batch.name if batch else 'General Batch',
            'section_id': ss.section_id,
            'section_name': section.name if section else '',
            'student_count': student_counts.get(ss.section_id, 0),
            'experiment_count': exp_counts.get(ss.subject_id, 0),
            'is_active': subj_active,
            'subject_is_active': subj_active,
            'section_is_active': sec_active,
            'academic_year_is_active': year_active,
            'is_archived': is_archived,
        })
    return jsonify({'section_subjects': result}), 200


@instructor_bp.route('/subjects/upload-icon', methods=['POST'])
@require_role('instructor', 'institution_admin')
def upload_instructor_subject_icon():
    """Upload a custom subject icon image for an instructor or admin."""
    file = request.files.get('icon_file') or request.files.get('file')
    if not file or not file.filename:
        return jsonify({'error': 'No image file provided'}), 400
    try:
        from app.services.storage_helper import upload_icon_file
        url = upload_icon_file(file, f'institutions/{g.institution_id}/subjects')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify({'url': url}), 201


@instructor_bp.route('/subjects/<subject_id>', methods=['PATCH'])
@require_role('instructor', 'institution_admin')
def update_instructor_subject(subject_id):
    """Allows an assigned instructor (or co-instructor) / institution admin to update subject details & icon."""
    if g.role == 'instructor':
        assignment = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == subject_id,
            db.or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).first()
        if not assignment:
            return jsonify({'error': 'Access denied: you are not assigned to this subject'}), 403
        subject = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first_or_404()
    else:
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

    if 'name' in data:
        if not isinstance(data['name'], str) or not data['name'].strip():
            return jsonify({'error': 'Subject name must be a non-empty string'}), 400
        norm_name = data['name'].strip()
        if Subject.query.filter(
            Subject.institution_id == g.institution_id,
            Subject.id != subject.id,
            func.lower(Subject.name) == norm_name.lower(),
        ).first():
            return jsonify({'error': 'A subject with this name already exists'}), 409
        data['name'] = norm_name

    if 'code' in data:
        if data['code'] is not None and not isinstance(data['code'], str):
            return jsonify({'error': 'Subject code must be a string'}), 400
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

    if 'description' in data and data['description'] is not None and not isinstance(data['description'], str):
        return jsonify({'error': 'Description must be a string'}), 400

    if 'icon' in data:
        from app.services.storage_helper import validate_subject_icon
        try:
            data['icon'] = validate_subject_icon(data['icon'])
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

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

    if 'is_active' in data and data['is_active'] is not None:
        if isinstance(data['is_active'], str):
            data['is_active'] = data['is_active'].lower() in ('true', '1', 'yes')
        else:
            data['is_active'] = bool(data['is_active'])

    changed = []
    for field in ('name', 'code', 'description', 'icon', 'total_marks', 'is_active'):
        if field in data:
            setattr(subject, field, data[field])
            changed.append(field)
    db.session.commit()
    return jsonify({'subject': subject.to_dict(), 'message': 'Subject updated successfully'}), 200




@instructor_bp.route('/dashboard', methods=['GET'])
@require_role('instructor', 'institution_admin')
def instructor_dashboard():
    """Aggregate stats for the instructor dashboard.

    Perf & security pass (2026-12-23):
    - Single union enrichment for active, upcoming, and calendar sessions.
    - Strictly scoped submissions (no cross-instructor `or_` leak).
    - Exact SQL anti-join for pending_grading_count & 24h delta (no 200 cap).
    - Column-only CodeAttempt projection (no code/stdout blob reads) shared
      across pending, recent_submissions, and recent_activity.
    - Single batched User/Experiment/TestCase lookup (zero N+1).
    - Subject-accurate StudentPerformance & ConceptMastery (zero institution leak).
    - PostgreSQL DISTINCT ON for latest FocusScore per student in _session_health.
    """
    now = datetime.utcnow()
    yesterday = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    all_my_ss_rows = _instructor_ss_query().all()

    all_subject_ids = list({ss.subject_id for ss in all_my_ss_rows if ss.subject_id})
    available_subjects = db.session.query(
        Subject.id, Subject.name, Subject.code
    ).filter(
        Subject.id.in_(all_subject_ids)
    ).order_by(Subject.name.asc()).all() if all_subject_ids else []

    filter_subject_id = (request.args.get('subject_id') or '').strip() or None
    if filter_subject_id and filter_subject_id not in all_subject_ids:
        filter_subject_id = None

    my_ss_rows = [
        ss for ss in all_my_ss_rows
        if (not filter_subject_id or ss.subject_id == filter_subject_id)
    ]
    my_ss_ids = [ss.id for ss in my_ss_rows]
    my_section_ids = list({ss.section_id for ss in my_ss_rows if ss.section_id})
    my_subject_ids = list({ss.subject_id for ss in my_ss_rows if ss.subject_id})

    # Single query for active + upcoming + 7-day calendar window sessions
    window_sessions = LabSession.query.filter(
        LabSession.section_subject_id.in_(my_ss_ids),
        or_(
            LabSession.status == 'active',
            and_(
                LabSession.scheduled_at >= week_ago,
                LabSession.scheduled_at <= now + timedelta(days=30),
            ),
        ),
    ).order_by(LabSession.scheduled_at.asc()).limit(60).all() if my_ss_ids else []

    active_sessions = [s for s in window_sessions if s.status == 'active']
    upcoming_raw = [
        s for s in window_sessions
        if s.status == 'active' or (s.status == 'scheduled' and s.scheduled_at and s.scheduled_at >= now - timedelta(hours=4))
    ][:15]

    # Enrich the unique union ONCE instead of twice
    unique_sessions_map = {}
    for s in active_sessions + upcoming_raw + window_sessions:
        unique_sessions_map[s.id] = s
    enriched_map = {
        item['id']: item for item in _enriched_sessions(list(unique_sessions_map.values()))
    }
    enriched_active = [enriched_map[s.id] for s in active_sessions if s.id in enriched_map]
    enriched_upcoming = [enriched_map[s.id] for s in upcoming_raw if s.id in enriched_map]
    enriched_calendar = [enriched_map[s.id] for s in window_sessions if s.id in enriched_map]

    # Experiments scoped to this instructor (and selected subject if filtered)
    if filter_subject_id:
        exp_filter = [Experiment.subject_id == filter_subject_id]
    else:
        exp_filter = [Experiment.instructor_id == g.user_id]
        if my_subject_ids:
            exp_filter.append(Experiment.subject_id.in_(my_subject_ids))
        if g.role == 'institution_admin' and not my_subject_ids:
            exp_filter = [Experiment.institution_id == g.institution_id]

    my_exp_rows = db.session.query(Experiment.id, Experiment.title, Experiment.created_at).filter(
        Experiment.institution_id == g.institution_id,
        or_(*exp_filter)
    ).all()
    my_exp_ids = [r.id for r in my_exp_rows]
    exp_title_map = {r.id: r.title for r in my_exp_rows}
    new_experiments_this_month = sum(
        1 for r in my_exp_rows if r.created_at and r.created_at >= month_start
    )

    # Students across the instructor's assigned sections
    enrolled_sids = [
        r[0] for r in db.session.query(SectionStudent.student_id).filter(
            SectionStudent.section_id.in_(my_section_ids)).distinct().all()
    ] if my_section_ids else []

    # Graded (student, experiment) pairs — column-only, loaded ONCE
    graded_pairs = set()
    grades_map = {}
    if my_exp_ids:
        gr_q = db.session.query(
            Grade.student_id, Grade.experiment_id, Grade.final_grade
        ).filter(Grade.experiment_id.in_(my_exp_ids))
        if enrolled_sids and g.role != 'institution_admin':
            gr_q = gr_q.filter(Grade.student_id.in_(enrolled_sids))
        for gr in gr_q.all():
            graded_pairs.add((gr.student_id, gr.experiment_id))
            grades_map[(gr.student_id, gr.experiment_id)] = gr.final_grade

    # Strictly scoped submission filters (never `or_` across unrelated instructors' experiments)
    attempt_scope = []
    if my_exp_ids:
        attempt_scope.append(CodeAttempt.experiment_id.in_(my_exp_ids))
        if enrolled_sids and g.role != 'institution_admin':
            attempt_scope.append(CodeAttempt.student_id.in_(enrolled_sids))

    # Exact pending grading count + 24h delta via SQL anti-join (no 200-row cap)
    pending_grading_count = 0
    new_pending_since_yesterday = 0
    recent_final_rows = []
    if attempt_scope:
        ungraded_q = db.session.query(
            CodeAttempt.student_id,
            CodeAttempt.experiment_id,
            func.max(CodeAttempt.submitted_at).label('last_sub'),
        ).outerjoin(
            Grade,
            and_(
                Grade.student_id == CodeAttempt.student_id,
                Grade.experiment_id == CodeAttempt.experiment_id,
            ),
        ).filter(
            *attempt_scope,
            CodeAttempt.is_final_submission == True,  # noqa: E712
            Grade.id.is_(None),
        ).group_by(CodeAttempt.student_id, CodeAttempt.experiment_id).all()

        pending_grading_count = len(ungraded_q)
        new_pending_since_yesterday = sum(
            1 for r in ungraded_q if r.last_sub and r.last_sub >= yesterday
        )

        # Single column-only query feeding pending[:10], recent_submissions[:6], and activity
        recent_final_rows = db.session.query(
            CodeAttempt.id,
            CodeAttempt.student_id,
            CodeAttempt.experiment_id,
            CodeAttempt.session_id,
            CodeAttempt.submitted_at,
            CodeAttempt.test_cases_passed,
            CodeAttempt.test_cases_total,
        ).filter(
            *attempt_scope,
            CodeAttempt.is_final_submission == True,  # noqa: E712
        ).order_by(CodeAttempt.submitted_at.desc()).limit(60).all()

    # Batch User + TestCase count lookups ONCE
    needed_student_ids = {r.student_id for r in recent_final_rows if r.student_id}
    needed_exp_ids = {r.experiment_id for r in recent_final_rows if r.experiment_id}
    tc_count_map = dict(
        db.session.query(TestCase.experiment_id, func.count(TestCase.id))
        .filter(TestCase.experiment_id.in_(needed_exp_ids))
        .group_by(TestCase.experiment_id).all()
    ) if needed_exp_ids else {}

    user_info_map = {
        u.id: (u.full_name, u.roll_number)
        for u in db.session.query(User.id, User.full_name, User.roll_number)
        .filter(User.id.in_(needed_student_ids)).all()
    } if needed_student_ids else {}

    pending = []
    seen_pending = set()
    for att in recent_final_rows:
        pair = (att.student_id, att.experiment_id)
        if pair in graded_pairs or pair in seen_pending:
            continue
        seen_pending.add(pair)
        u_name, u_roll = user_info_map.get(att.student_id, ('Unknown', ''))
        pending.append({
            'student_id': att.student_id,
            'experiment_id': att.experiment_id,
            'session_id': att.session_id,
            'student_name': u_name or 'Unknown',
            'roll_number': u_roll or '',
            'experiment_title': exp_title_map.get(att.experiment_id, 'Unknown'),
            'submitted_at': att.submitted_at.isoformat() if att.submitted_at else None,
            'test_cases_passed': att.test_cases_passed,
            'test_cases_total': att.test_cases_total,
        })
        if len(pending) >= 10:
            break

    recent_submissions = []
    for att in recent_final_rows[:6]:
        u_name, _ = user_info_map.get(att.student_id, ('Student', ''))
        final_grade = grades_map.get((att.student_id, att.experiment_id))
        is_graded = (att.student_id, att.experiment_id) in graded_pairs
        total_tc = att.test_cases_total if att.test_cases_total is not None else tc_count_map.get(att.experiment_id, 0)
        passed_tc = att.test_cases_passed if att.test_cases_passed is not None else 0
        recent_submissions.append({
            'id': att.id,
            'student_id': att.student_id,
            'student_name': u_name or 'Student',
            'experiment_id': att.experiment_id,
            'experiment_title': exp_title_map.get(att.experiment_id, 'Lab Assignment'),
            'test_cases_passed': passed_tc,
            'test_cases_total': total_tc,
            'submitted_at': att.submitted_at.isoformat() if att.submitted_at else None,
            'is_graded': is_graded,
            'grade': round(final_grade, 1) if final_grade is not None else None,
        })

    # Concept Mastery Snapshot — strictly scoped to enrolled students (never institution-wide leak)
    concept_mastery = []
    if enrolled_sids:
        cm_q = db.session.query(
            ConceptMastery.concept,
            func.avg(ConceptMastery.mastery_score).label('avg_score'),
            func.count(ConceptMastery.student_id).label('student_count')
        ).filter(ConceptMastery.student_id.in_(enrolled_sids))

        if filter_subject_id and my_exp_ids:
            from app.models.knowledge import ExperimentConcept
            subj_concepts = [
                r[0] for r in db.session.query(ExperimentConcept.concept)
                .filter(ExperimentConcept.experiment_id.in_(my_exp_ids)).distinct().all()
            ]
            if subj_concepts:
                cm_q = cm_q.filter(ConceptMastery.concept.in_(subj_concepts))

        top_cm_rows = cm_q.group_by(ConceptMastery.concept).order_by(
            func.count(ConceptMastery.student_id).desc(),
            func.avg(ConceptMastery.mastery_score).desc()
        ).limit(5).all()

        color_gradients = [
            'linear-gradient(90deg, #8b5cf6, #7c3aed)',
            'linear-gradient(90deg, #3b82f6, #06b6d4)',
            'linear-gradient(90deg, #10b981, #059669)',
            'linear-gradient(90deg, #ec4899, #f43f5e)',
            'linear-gradient(90deg, #f59e0b, #d97706)',
        ]
        for idx, row in enumerate(top_cm_rows):
            concept_mastery.append({
                'concept': row[0].strip(),
                'score': round(float(row[1] or 0), 1),
                'student_count': int(row[2] or 0),
                'color': color_gradients[idx % len(color_gradients)],
            })

    # Student Performance Distribution — subject-accurate from Grade averages first
    exc = good = needs = risk = 0
    if enrolled_sids and my_exp_ids:
        student_grades = db.session.query(
            Grade.student_id,
            func.avg(Grade.final_grade).label('avg_grade')
        ).filter(
            Grade.student_id.in_(enrolled_sids),
            Grade.experiment_id.in_(my_exp_ids),
            Grade.final_grade.isnot(None),
        ).group_by(Grade.student_id).all()
        for sg in student_grades:
            avg_val = float(sg[1] or 0)
            if avg_val >= 75:
                exc += 1
            elif avg_val >= 60:
                good += 1
            elif avg_val >= 40:
                needs += 1
            else:
                risk += 1

    total_ranks = exc + good + needs + risk
    # Only fall back to institution-level StudentRanking when no subject filter is active
    if total_ranks == 0 and enrolled_sids and not filter_subject_id:
        # Deduplicate strictly to 1 canonical institution-level row per student with a real score > 0
        subq = db.session.query(
            StudentRanking.student_id,
            func.max(StudentRanking.rank_score).label('score'),
        ).filter(
            StudentRanking.institution_id == g.institution_id,
            StudentRanking.student_id.in_(enrolled_sids),
            StudentRanking.rank_score.isnot(None),
            StudentRanking.rank_score > 0,
        ).group_by(StudentRanking.student_id).all()
        for _, sc in subq:
            val = float(sc or 0)
            if val >= 75:
                exc += 1
            elif val >= 60:
                good += 1
            elif val >= 40:
                needs += 1
            else:
                risk += 1
        total_ranks = exc + good + needs + risk

    well_pct = round(((exc + good) / max(total_ranks, 1)) * 100) if total_ranks > 0 else 0
    student_performance = {
        'total': total_ranks,
        'graded_count': total_ranks,
        'enrolled_count': len(enrolled_sids),
        'excellent': exc,
        'good': good,
        'needs_support': needs,
        'at_risk': risk,
        'performing_well_pct': well_pct,
    }

    active_running = None
    active_session_id = None
    for s in active_sessions:
        active_session_id = s.id
        if s.started_at:
            active_running = max(0, int((now - s.started_at).total_seconds() / 60))
        break

    stats = {
        'experiment_count': len(my_exp_ids),
        'student_count': len(enrolled_sids),
        'active_session_count': len(active_sessions),
        'active_session_id': active_session_id,
        'pending_grading_count': pending_grading_count,
        'new_experiments_this_month': new_experiments_this_month,
        'new_pending_since_yesterday': new_pending_since_yesterday,
        'active_session_started_min_ago': active_running,
        'sections_taught': len(my_section_ids),
    }

    return jsonify({
        'subjects': [{'id': s.id, 'name': s.name, 'code': s.code} for s in available_subjects],
        'selected_subject_id': filter_subject_id,
        'active_sessions': enriched_active,
        'upcoming_sessions': enriched_upcoming,
        'calendar_sessions': enriched_calendar,
        'pending_submissions': pending,
        'recent_submissions': recent_submissions,
        'concept_mastery': concept_mastery,
        'student_performance': student_performance,
        'stats': stats,
        'recent_activity': _dashboard_activity(
            my_ss_ids, my_exp_ids,
            enrolled_sids=enrolled_sids,
            recent_final_rows=recent_final_rows,
            user_info_map=user_info_map,
            exp_title_map=exp_title_map,
        ),
        'session_health': _session_health(active_sessions, my_ss_rows),
    }), 200


def _dashboard_activity(my_ss_ids, my_exp_ids, enrolled_sids=None,
                        recent_final_rows=None, user_info_map=None, exp_title_map=None):
    """Recent activity feed (DB3): last 7 days, 20 rows, newest first, deep-linked."""
    week_ago = datetime.utcnow() - timedelta(days=7)
    events = []
    u_map = dict(user_info_map or {})
    e_map = dict(exp_title_map or {})

    # 1. Final submissions — reuse pre-fetched column-only rows when available
    if my_exp_ids:
        if recent_final_rows is not None:
            subs = [r for r in recent_final_rows if r.submitted_at and r.submitted_at >= week_ago][:20]
        else:
            attempt_filter = [
                CodeAttempt.experiment_id.in_(my_exp_ids),
                CodeAttempt.is_final_submission == True,  # noqa: E712
                CodeAttempt.submitted_at >= week_ago,
            ]
            if enrolled_sids:
                attempt_filter.append(CodeAttempt.student_id.in_(enrolled_sids))
            subs = db.session.query(
                CodeAttempt.student_id, CodeAttempt.experiment_id,
                CodeAttempt.test_cases_passed, CodeAttempt.test_cases_total,
                CodeAttempt.submitted_at
            ).filter(*attempt_filter).order_by(CodeAttempt.submitted_at.desc()).limit(20).all()

        # 2. Plagiarism raised (column-only, scoped to enrolled_sids when present)
        pf_q = db.session.query(
            PlagiarismFlag.experiment_id, PlagiarismFlag.similarity_pct, PlagiarismFlag.detected_at
        ).filter(
            PlagiarismFlag.experiment_id.in_(my_exp_ids),
            PlagiarismFlag.detected_at >= week_ago,
        )
        if enrolled_sids:
            pf_q = pf_q.filter(or_(
                PlagiarismFlag.student_a_id.in_(enrolled_sids),
                PlagiarismFlag.student_b_id.in_(enrolled_sids),
            ))
        pf_rows = pf_q.order_by(PlagiarismFlag.detected_at.desc()).limit(10).all()

        # 3. Grades saved (column-only, scoped to enrolled_sids when present)
        gr_q = db.session.query(
            Grade.student_id, Grade.experiment_id, Grade.final_grade, Grade.graded_at
        ).filter(
            Grade.experiment_id.in_(my_exp_ids),
            Grade.graded_at >= week_ago,
        )
        if enrolled_sids:
            gr_q = gr_q.filter(Grade.student_id.in_(enrolled_sids))
        grs = gr_q.order_by(Grade.graded_at.desc()).limit(10).all()

        # Fill any missing user/exp titles in 1 batch
        missing_uids = ({a.student_id for a in subs} | {g_r.student_id for g_r in grs}) - set(u_map.keys())
        if missing_uids:
            for u in db.session.query(User.id, User.full_name, User.roll_number).filter(User.id.in_(missing_uids)).all():
                u_map[u.id] = (u.full_name, u.roll_number)
        missing_eids = ({a.experiment_id for a in subs} | {g_r.experiment_id for g_r in grs}) - set(e_map.keys())
        if missing_eids:
            for e in db.session.query(Experiment.id, Experiment.title).filter(Experiment.id.in_(missing_eids)).all():
                e_map[e.id] = e.title

        for a in subs:
            u_name = u_map.get(a.student_id, ('Student', ''))[0] or 'Student'
            e_title = e_map.get(a.experiment_id, 'an experiment')
            events.append({
                'type': 'final_submission',
                'title': f'{u_name} submitted {e_title}',
                'detail': f'{a.test_cases_passed or 0}/{a.test_cases_total or 0} test cases passed',
                'link': f'/instructor/grading?experiment={a.experiment_id}&student={a.student_id}',
                'at': a.submitted_at.isoformat() if a.submitted_at else None,
            })

        for pf in pf_rows:
            events.append({
                'type': 'plagiarism',
                'title': f'Plagiarism flagged — {pf.similarity_pct or 0:.0f}% similarity',
                'detail': 'Review the pairwise match in grading.',
                'link': f'/instructor/grading?experiment={pf.experiment_id}&tab=integrity',
                'at': pf.detected_at.isoformat() if pf.detected_at else None,
            })

        for gr in grs:
            u_name = u_map.get(gr.student_id, ('Student', ''))[0] or 'Student'
            e_title = e_map.get(gr.experiment_id, '')
            events.append({
                'type': 'graded',
                'title': f'Grade saved for {u_name} — {e_title}',
                'detail': f'Final: {gr.final_grade if gr.final_grade is not None else "—"}',
                'link': f'/instructor/grading?experiment={gr.experiment_id}&student={gr.student_id}',
                'at': gr.graded_at.isoformat() if gr.graded_at else None,
            })

    # 4. Sessions ended + All-checkpoints-passed
    if my_ss_ids:
        ended_rows = db.session.query(
            LabSession.id, LabSession.title, LabSession.ended_at
        ).filter(
            LabSession.section_subject_id.in_(my_ss_ids),
            LabSession.status == 'ended',
            LabSession.ended_at >= week_ago,
        ).order_by(LabSession.ended_at.desc()).limit(10).all()
        for s in ended_rows:
            events.append({
                'type': 'session_ended',
                'title': f'Session ended — {s.title or "Lab"}',
                'detail': 'Reports and grades are ready.',
                'link': '/instructor/sessions',
                'at': s.ended_at.isoformat() if s.ended_at else None,
            })

        from app.models.conductor import Checkpoint, CheckpointProgress
        week_sessions = (
            db.session.query(LabSession.id, LabSession.experiment_id, LabSession.started_at, LabSession.status)
            .filter(
                LabSession.section_subject_id.in_(my_ss_ids),
                LabSession.started_at >= week_ago,
            )
            .order_by(LabSession.started_at.desc())
            .limit(30).all()
        )
        sess_exp_ids = {ws.experiment_id for ws in week_sessions if ws.experiment_id}
        cp_total_map = dict(
            db.session.query(Checkpoint.experiment_id, func.count(Checkpoint.id))
            .filter(Checkpoint.experiment_id.in_(sess_exp_ids))
            .group_by(Checkpoint.experiment_id).all()
        ) if sess_exp_ids else {}

        sess_ids = [ws.id for ws in week_sessions if cp_total_map.get(ws.experiment_id)]
        if sess_ids:
            progress_rows = db.session.query(
                CheckpointProgress.session_id, CheckpointProgress.student_id,
                CheckpointProgress.checkpoint_id, CheckpointProgress.last_signal_at
            ).filter(
                CheckpointProgress.session_id.in_(sess_ids),
                CheckpointProgress.status.in_(('verified', 'manual_pass')),
            ).all()
            by_session = {}
            for p in progress_rows:
                by_session.setdefault(p.session_id, []).append(p)

            comp_pairs = []
            for ws in week_sessions:
                total_cp = cp_total_map.get(ws.experiment_id, 0)
                if not total_cp:
                    continue
                verified_by = {}
                latest_signal = {}
                for p in by_session.get(ws.id, []):
                    verified_by.setdefault(p.student_id, set()).add(p.checkpoint_id)
                    prev = latest_signal.get(p.student_id)
                    if p.last_signal_at and (prev is None or p.last_signal_at > prev):
                        latest_signal[p.student_id] = p.last_signal_at
                for sid, cps in verified_by.items():
                    if len(cps) >= total_cp:
                        comp_pairs.append((ws, sid, latest_signal.get(sid) or ws.started_at))

            if comp_pairs:
                miss_u = {sid for _, sid, _ in comp_pairs} - set(u_map.keys())
                if miss_u:
                    for u in db.session.query(User.id, User.full_name, User.roll_number).filter(User.id.in_(miss_u)).all():
                        u_map[u.id] = (u.full_name, u.roll_number)
                miss_e = {ws.experiment_id for ws, _, _ in comp_pairs if ws.experiment_id} - set(e_map.keys())
                if miss_e:
                    for e in db.session.query(Experiment.id, Experiment.title).filter(Experiment.id.in_(miss_e)).all():
                        e_map[e.id] = e.title
                for ws, sid, when in comp_pairs:
                    u_name = u_map.get(sid, ('A student', ''))[0] or 'A student'
                    e_title = e_map.get(ws.experiment_id, 'lab')
                    events.append({
                        'type': 'all_checkpoints_passed',
                        'title': f'{u_name} completed all checkpoints — {e_title}',
                        'detail': 'All milestones verified.',
                        'link': f'/instructor/sessions/{ws.id}/live' if ws.status == 'active' else '/instructor/management',
                        'at': when.isoformat() if when else None,
                    })

    events.sort(key=lambda ev: ev['at'] or '', reverse=True)
    return events[:20]


def _session_health(active_sessions, my_ss_rows):
    """Live health peek for each active session (DB7) using PostgreSQL DISTINCT ON."""
    from app.models.conductor import Checkpoint, CheckpointProgress
    out = []
    if not active_sessions:
        return out

    session_ids = [s.id for s in active_sessions]
    ss_map = {ss.id: ss for ss in my_ss_rows}
    sec_ids = {
        ss.section_id for ss in my_ss_rows
        if ss.id in {s.section_subject_id for s in active_sessions} and ss.section_id
    }

    enrolled_by_section = {}
    if sec_ids:
        for sec_id, sid in db.session.query(
                SectionStudent.section_id, SectionStudent.student_id
        ).filter(SectionStudent.section_id.in_(sec_ids)).all():
            enrolled_by_section.setdefault(sec_id, set()).add(sid)

    # Latest FocusScore per (session_id, student_id) — PostgreSQL DISTINCT ON
    latest_focus = {}
    dialect = db.engine.dialect.name if db.engine is not None else ''
    if dialect == 'postgresql':
        focus_rows = db.session.query(
            FocusScore.session_id, FocusScore.student_id, FocusScore.focus_score
        ).filter(
            FocusScore.session_id.in_(session_ids),
            FocusScore.focus_score.isnot(None),
        ).distinct(
            FocusScore.session_id, FocusScore.student_id
        ).order_by(
            FocusScore.session_id, FocusScore.student_id, FocusScore.recorded_at.desc()
        ).all()
        for fr in focus_rows:
            latest_focus.setdefault(fr.session_id, []).append(fr.focus_score)
    else:
        focus_rows = db.session.query(
            FocusScore.session_id, FocusScore.student_id, FocusScore.focus_score
        ).filter(
            FocusScore.session_id.in_(session_ids),
            FocusScore.focus_score.isnot(None),
        ).order_by(FocusScore.recorded_at.desc()).all()
        seen_pairs = set()
        for fr in focus_rows:
            key = (fr.session_id, fr.student_id)
            if key not in seen_pairs:
                seen_pairs.add(key)
                latest_focus.setdefault(fr.session_id, []).append(fr.focus_score)

    exp_ids = {s.experiment_id for s in active_sessions if s.experiment_id}
    cp_total_map = dict(
        db.session.query(Checkpoint.experiment_id, func.count(Checkpoint.id))
        .filter(Checkpoint.experiment_id.in_(exp_ids))
        .group_by(Checkpoint.experiment_id).all()
    ) if exp_ids else {}

    verified_map = {}
    verified_rows = db.session.query(
        CheckpointProgress.session_id, CheckpointProgress.student_id,
        func.count(CheckpointProgress.id)
    ).filter(
        CheckpointProgress.session_id.in_(session_ids),
        CheckpointProgress.status.in_(('verified', 'manual_pass')),
    ).group_by(CheckpointProgress.session_id, CheckpointProgress.student_id).all()
    for v_sid, v_stud, v_count in verified_rows:
        verified_map.setdefault(v_sid, {})[v_stud] = v_count

    proctor_map = dict(
        db.session.query(ProctorEvent.session_id, func.count(ProctorEvent.id))
        .filter(ProctorEvent.session_id.in_(session_ids))
        .group_by(ProctorEvent.session_id).all()
    )

    joined_by_session = {}
    for a_sid, a_stud in db.session.query(
            SessionAttendance.session_id, SessionAttendance.student_id
    ).filter(SessionAttendance.session_id.in_(session_ids)).all():
        joined_by_session.setdefault(a_sid, set()).add(a_stud)

    for s in active_sessions:
        ss = ss_map.get(s.section_subject_id)
        enrolled_ids = enrolled_by_section.get(ss.section_id, set()) if ss else set()
        scores = latest_focus.get(s.id, [])
        avg_focus = round(sum(scores) / len(scores), 1) if scores else None
        total_cp = cp_total_map.get(s.experiment_id, 0) if s.experiment_id else 0
        verified = 0
        if total_cp and enrolled_ids:
            s_verified = verified_map.get(s.id, {})
            verified = sum(c for stud, c in s_verified.items() if stud in enrolled_ids)
        cp_pass_pct = round(verified / (total_cp * len(enrolled_ids)) * 100, 1)             if total_cp and enrolled_ids else None
        proctor_count = proctor_map.get(s.id, 0)
        joined_ids = joined_by_session.get(s.id, set())
        not_joined = sum(1 for sid in enrolled_ids if sid not in joined_ids)
        out.append({
            'session_id': s.id,
            'title': s.title,
            'avg_focus': avg_focus,
            'checkpoint_pass_pct': cp_pass_pct,
            'proctor_alerts': proctor_count,
            'not_joined_count': not_joined,
            'enrolled_count': len(enrolled_ids),
            'joined_count': len(joined_ids & enrolled_ids) if enrolled_ids else len(joined_ids),
        })
    return out


def _enriched_sessions(sessions):
    """Batch version of _enriched_session — the whole page's worth of sessions
    enriched with ~5 queries total instead of 5 per row.

    (The old per-row helper ran Experiment/SectionSubject/Section/Subject
    .query.get() + a SectionStudent count() for EVERY session, so
    GET /instructor/sessions (limit 50) issued ~250 queries per request —
    measured 163 statements / 473ms against live Postgres. This collects the
    id sets and resolves them with IN() + one GROUP BY count.)
    """
    if not sessions:
        return []

    exp_ids   = {s.experiment_id for s in sessions if s.experiment_id}
    ss_ids    = {s.section_subject_id for s in sessions if s.section_subject_id}

    exp_map = (
        {e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()}
        if exp_ids else {}
    )
    ss_map = (
        {ss.id: ss for ss in SectionSubject.query.filter(
            SectionSubject.id.in_(ss_ids)).all()}
        if ss_ids else {}
    )

    sec_ids   = {ss.section_id for ss in ss_map.values() if ss.section_id}
    subj_ids  = {ss.subject_id for ss in ss_map.values() if ss.subject_id}
    sec_map = (
        {sec.id: sec for sec in Section.query.filter(Section.id.in_(sec_ids)).all()}
        if sec_ids else {}
    )
    subj_map = (
        {sub.id: sub for sub in Subject.query.filter(Subject.id.in_(subj_ids)).all()}
        if subj_ids else {}
    )

    # Enrolled student count per section — one GROUP BY over the joined set,
    # replacing one COUNT query per session row.
    student_count_map = {}
    if sec_ids:
        student_count_map = dict(
            db.session.query(SectionStudent.section_id,
                             func.count(SectionStudent.student_id))
            .filter(SectionStudent.section_id.in_(sec_ids))
            .group_by(SectionStudent.section_id)
            .all()
        )

    # Batch attendance & submission summaries so Instructor cards render real metrics (zero hardcoded stats)
    sess_ids = [s.id for s in sessions]
    attended_map = {}
    online_map = {}
    submissions_map = {}
    avg_score_map = {}
    proctor_map = {}
    attention_map = {}
    if sess_ids:
        attended_map = dict(
            db.session.query(SessionAttendance.session_id, func.count(SessionAttendance.student_id))
            .filter(
                SessionAttendance.session_id.in_(sess_ids),
                SessionAttendance.joined_at.isnot(None),
            )
            .group_by(SessionAttendance.session_id)
            .all()
        )
        online_map = dict(
            db.session.query(SessionAttendance.session_id, func.count(SessionAttendance.student_id))
            .filter(
                SessionAttendance.session_id.in_(sess_ids),
                SessionAttendance.joined_at.isnot(None),
                SessionAttendance.left_at.is_(None),
            )
            .group_by(SessionAttendance.session_id)
            .all()
        )
        submissions_map = dict(
            db.session.query(CodeAttempt.session_id, func.count(func.distinct(CodeAttempt.student_id)))
            .filter(
                CodeAttempt.session_id.in_(sess_ids),
                CodeAttempt.is_final_submission.is_(True),
            )
            .group_by(CodeAttempt.session_id)
            .all()
        )
        avg_rows = []
        if exp_ids and sec_ids:
            enrolled_sids_subq = db.session.query(SectionStudent.student_id).filter(
                SectionStudent.section_id.in_(sec_ids)
            )
            avg_rows = (
                db.session.query(Grade.experiment_id, func.avg(Grade.final_grade))
                .filter(
                    Grade.experiment_id.in_(exp_ids),
                    Grade.student_id.in_(enrolled_sids_subq),
                    Grade.final_grade.isnot(None),
                )
                .group_by(Grade.experiment_id)
                .all()
            )
        avg_score_map = {eid: round(float(avg), 1) for eid, avg in avg_rows if avg is not None}
        from app.models.conductor import ProctorPolicy
        from app.models.proctor_event import ProctorEvent
        for pp in ProctorPolicy.query.filter(
            ProctorPolicy.session_id.in_(sess_ids), ProctorPolicy.page_id.is_(None)
        ).all():
            proctor_map[pp.session_id] = pp
        attention_map = dict(
            db.session.query(ProctorEvent.session_id, func.count(ProctorEvent.id))
            .filter(
                ProctorEvent.session_id.in_(sess_ids),
                ProctorEvent.severity.in_(('medium', 'high', 'critical', 'warning')),
            )
            .group_by(ProctorEvent.session_id)
            .all()
        )

    out = []
    for s in sessions:
        d = s.to_dict()
        d['section_subject_id'] = s.section_subject_id
        d['late_join_window_min'] = s.late_join_window_min
        d['room'] = s.jitsi_room_name or 'Virtual Lab'

        exp = exp_map.get(s.experiment_id)
        d['experiment_title'] = exp.title if exp else (s.title or 'Scheduled lab session')

        ss = ss_map.get(s.section_subject_id)
        section_name = subject_name = subject_code = None
        student_count = 0
        if ss:
            sec = sec_map.get(ss.section_id)
            subj = subj_map.get(ss.subject_id)
            section_name = sec.name if sec else None
            subject_name = subj.name if subj else None
            subject_code = subj.code if subj else None
            student_count = student_count_map.get(ss.section_id, 0)
        d['section_name'] = section_name
        d['subject_name'] = subject_name
        d['subject_code'] = subject_code
        d['student_count'] = student_count
        d['attended_count'] = attended_map.get(s.id, 0)
        d['students_online_count'] = online_map.get(s.id, 0)
        d['submissions_count'] = submissions_map.get(s.id, 0)
        d['avg_score'] = avg_score_map.get(s.experiment_id) if s.experiment_id else None
        pp = proctor_map.get(s.id)
        d['proctor_policy'] = {
            'lockdown_fullscreen': bool(pp.lockdown_fullscreen) if pp else bool(s.lockdown_enabled),
            'block_copy_paste': bool(pp.block_copy_paste) if pp else bool(s.lockdown_enabled),
            'block_tab_switch': bool(pp.block_tab_switch) if pp else bool(s.lockdown_enabled),
            'plagiarism_scan': bool(pp.plagiarism_scan) if pp else True,
            'focus_ml': bool(pp.focus_ml) if pp else bool(s.focus_ml_enabled),
            'webcam_required': bool(pp.webcam_required) if pp else False,
        }
        d['attention_flags_count'] = attention_map.get(s.id, 0)
        out.append(d)
    return out


def _enriched_session(s):
    """Single-session convenience wrapper — kept for patch_session and any
    caller that genuinely has one row."""
    return _enriched_sessions([s])[0]


# ── Experiment Management ──────────────────────────────────────────────────────

@instructor_bp.route('/experiments', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_experiments():
    """Experiments for this instructor, paged: ?page=1&per_page=50 (cap 200).

    The old fallback was `if query.count() == 0: query = Experiment.query` —
    a full-table COUNT on every request AND a cross-institution data leak
    (an instructor owning zero experiments saw EVERY institution's). Now the
    fallback is always institution-scoped: own experiments, then any in
    subjects the instructor teaches, then the whole institution (preserves
    the demo-seeding behavior where content is owned by another account).
    """
    subject_id = request.args.get('subject_id')

    if g.role == 'institution_admin':
        base = Experiment.query.filter_by(institution_id=g.institution_id)
    else:
        my_ss_subject_ids = [
            row[0] for row in db.session.query(SectionSubject.subject_id).filter(
                SectionSubject.institution_id == g.institution_id,
                or_(
                    SectionSubject.instructor_id == g.user_id,
                    SectionSubject.co_instructor_id == g.user_id,
                ),
            ).distinct().all() if row[0]
        ]
        base = Experiment.query.filter_by(institution_id=g.institution_id)
        if my_ss_subject_ids:
            base = base.filter(or_(
                Experiment.instructor_id == g.user_id,
                Experiment.subject_id.in_(my_ss_subject_ids)))
        else:
            base = base.filter(Experiment.instructor_id == g.user_id)

    if subject_id:
        base = base.filter_by(subject_id=subject_id)
    base = base.order_by(Experiment.exp_number)

    def _enrich_exp_list(items):
        if not items:
            return []
        exp_ids = [e.id for e in items]
        subj_ids = {e.subject_id for e in items if e.subject_id}
        sess_counts = dict(
            db.session.query(LabSession.experiment_id, func.count(LabSession.id))
            .filter(LabSession.experiment_id.in_(exp_ids))
            .group_by(LabSession.experiment_id).all()
        )
        tc_counts = dict(
            db.session.query(TestCase.experiment_id, func.count(TestCase.id))
            .filter(TestCase.experiment_id.in_(exp_ids))
            .group_by(TestCase.experiment_id).all()
        )
        subj_map = {
            s.id: s for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()
        } if subj_ids else {}
        out = []
        for e in items:
            d = e.to_dict()
            d['used_in_sessions'] = sess_counts.get(e.id, 0)
            d['test_case_count'] = tc_counts.get(e.id, 0)
            s = subj_map.get(e.subject_id)
            if s:
                d['subject_name'] = s.name
                d['subject_code'] = s.code
                d['subject_is_active'] = bool(getattr(s, 'is_active', True))
            out.append(d)
        return out

    if request.args.get('page'):
        try:
            page = max(1, int(request.args.get('page', '1') or 1))
        except (TypeError, ValueError):
            page = 1
        try:
            per_page = min(200, max(1, int(request.args.get('per_page', '50') or 50)))
        except (TypeError, ValueError):
            per_page = 50
        paged = base.paginate(page=page, per_page=per_page, error_out=False)
        return jsonify({
            'experiments': _enrich_exp_list(paged.items),
            'total': paged.total, 'page': page,
            'pages': paged.pages, 'per_page': per_page,
        }), 200

    # Legacy flat shape, hard-capped (was unbounded .all())
    return jsonify({
        'experiments': _enrich_exp_list(base.limit(500).all()),
    }), 200


@instructor_bp.route('/experiments', methods=['POST'])
@require_role('instructor', 'institution_admin')
def create_experiment():
    data = request.get_json() or {}

    # ── Validation 1: concept_tags required and non-empty ─────────────────────
    concept_tags = data.get('concept_tags', [])
    if not isinstance(concept_tags, list) or len(concept_tags) == 0:
        return jsonify({
            'error': 'concept_tags is required and must be a non-empty list.',
            'example': '["arrays", "sorting", "recursion"]'
        }), 400

    # ── Validation 2: difficulty_level must be 1–4 ───────────────────────────
    difficulty_level = data.get('difficulty_level', 1)
    if difficulty_level not in (1, 2, 3, 4):
        return jsonify({
            'error': 'difficulty_level must be 1, 2, 3, or 4.',
            'received': difficulty_level
        }), 400

    # Instructor defaults are a real template for newly-created experiments;
    # explicit fields in the request still take precedence.
    instructor_settings = InstructorSettings.query.get(g.user_id) if g.role == 'instructor' else None
    saved_rubric = (instructor_settings.default_rubric or {}) if instructor_settings else {}
    rubric_keys = ('test_cases', 'lab_report', 'code_quality', 'viva', 'quiz')
    saved_values = [saved_rubric.get(key, 0) for key in rubric_keys]
    if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100 for value in saved_values) or sum(saved_values) != 100:
        saved_rubric = {'test_cases': 60, 'lab_report': 20, 'code_quality': 10, 'viva': 10, 'quiz': 0}
    r_tc   = data.get('rubric_test_cases', saved_rubric.get('test_cases', 60))
    r_lr   = data.get('rubric_lab_report', saved_rubric.get('lab_report', 20))
    r_cq   = data.get('rubric_code_quality', saved_rubric.get('code_quality', 10))
    r_viva = data.get('rubric_viva', saved_rubric.get('viva', 10))
    r_quiz = data.get('rubric_quiz', saved_rubric.get('quiz', 0))
    # ── Validation 3: rubric weights (5-field, incl. quiz) must sum to 100 ────
    rubric_values = (r_tc, r_lr, r_cq, r_viva, r_quiz)
    if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100 for value in rubric_values):
        return jsonify({'error': 'Rubric weights must be whole numbers from 0 to 100.'}), 400
    if sum(rubric_values) != 100:
        return jsonify({
            'error': 'Rubric weights must sum to exactly 100.',
            'received_sum': sum(rubric_values),
            'breakdown': {
                'rubric_test_cases':   r_tc,
                'rubric_lab_report':   r_lr,
                'rubric_code_quality': r_cq,
                'rubric_viva':         r_viva,
                'rubric_quiz':         r_quiz,
            }
        }), 400

    # Required references with clean 400s (was KeyError → 500)
    for req in ('subject_id', 'exp_number', 'title'):
        if not data.get(req):
            return jsonify({'error': f'{req} is required.'}), 400
    if not Subject.query.filter_by(id=data['subject_id'], institution_id=g.institution_id).first():
        return jsonify({'error': 'subject_id not found in your institution'}), 404

    if g.role != 'institution_admin':
        is_assigned = _instructor_ss_query().filter_by(subject_id=data['subject_id']).first()
        if not is_assigned:
            return jsonify({'error': 'You are not assigned to teach this subject.'}), 403

    experiment_type = data.get('experiment_type', 'coding')
    if experiment_type not in ('coding', 'quiz_only', 'mixed', 'reading'):
        return jsonify({'error': 'experiment_type must be coding, quiz_only, mixed or reading'}), 400

    # Experiment numbers identify a lab within a subject — duplicates make the
    # student grade sheet ambiguous.
    dupe = Experiment.query.filter_by(
        subject_id=data['subject_id'], institution_id=g.institution_id,
        exp_number=data['exp_number'],
    ).first()
    if dupe:
        return jsonify({
            'error': f"Experiment {data['exp_number']} already exists in this subject.",
            'existing': {'id': dupe.id, 'title': dupe.title},
        }), 409

    exp = Experiment(
        institution_id=g.institution_id,
        subject_id=data['subject_id'],
        instructor_id=g.user_id,
        exp_number=data['exp_number'],
        title=data['title'],
        aim=data.get('aim'),
        theory=data.get('theory'),
        problem_statement=data.get('problem_statement'),
        input_format=data.get('input_format'),
        output_format=data.get('output_format'),
        prerequisites=data.get('prerequisites'),
        learning_outcomes=data.get('learning_outcomes'),
        difficulty_level=difficulty_level,
        concept_tags=concept_tags,
        allowed_languages=data.get('allowed_languages', ['python', 'cpp', 'c', 'java']),
        is_multi_file=data.get('is_multi_file', False),
        file_structure=data.get('file_structure'),
        experiment_type=experiment_type,
        rubric_test_cases=r_tc,
        rubric_lab_report=r_lr,
        rubric_code_quality=r_cq,
        rubric_viva=r_viva,
        rubric_quiz=r_quiz,
        proctor_defaults=data.get('proctor_defaults') or (instructor_settings.default_proctor_policy if instructor_settings else {}) or {},
        enable_viva=data.get('enable_viva', False),
        enable_lockdown=data.get('enable_lockdown', bool((instructor_settings.default_proctor_policy or {}).get('lockdown_fullscreen', False)) if instructor_settings else False),
        allow_ai_hints=data.get('allow_ai_hints', instructor_settings.allow_ai_hints if instructor_settings else True),
        time_limit_sec=data.get('time_limit_sec', 10),
        weightage=data.get('weightage', 1),
        grade_scale=data.get('grade_scale', 100),
        delivery_mode=data.get('delivery_mode', 'lab') if data.get('delivery_mode') in ('lab', 'exam', 'practice') else 'lab',
        available_from=_parse_iso(data.get('available_from')),
        due_at=_parse_iso(data.get('due_at')),
        max_attempts=data.get('max_attempts'),
        pass_threshold=data.get('pass_threshold'),
        shuffle_questions=bool(data.get('shuffle_questions', False)),
    )
    db.session.add(exp)
    db.session.commit()
    return jsonify({'experiment': exp.to_dict()}), 201


@instructor_bp.route('/experiments/<exp_id>', methods=['GET', 'PATCH', 'PUT', 'DELETE'])
@require_role('instructor', 'institution_admin')
def manage_experiment_by_id(exp_id):
    if request.method == 'GET':
        exp = _require_instructor_experiment(exp_id)
        if not exp:
            return jsonify({'error': 'Experiment not found'}), 404
        return jsonify({'experiment': exp.to_dict()}), 200

    if request.method in ('PATCH', 'PUT'):
        exp = _require_instructor_experiment(exp_id)
        if not exp:
            return jsonify({'error': 'Experiment not found'}), 404

        data = request.get_json() or {}

        # ── Validation 1: concept_tags if provided must be non-empty list ─────────
        if 'concept_tags' in data:
            if not isinstance(data['concept_tags'], list) or len(data['concept_tags']) == 0:
                return jsonify({
                    'error': 'concept_tags must be a non-empty list.',
                    'example': '["arrays", "sorting"]'
                }), 400

        # ── Validation 2: difficulty_level if provided must be 1–4 ───────────────
        if 'difficulty_level' in data:
            if data['difficulty_level'] not in (1, 2, 3, 4):
                return jsonify({
                    'error': 'difficulty_level must be 1, 2, 3, or 4.',
                    'received': data['difficulty_level']
                }), 400

        # ── Validation 3: if any rubric field sent, validate the full 5-field sum ──
        rubric_fields = ['rubric_test_cases', 'rubric_lab_report', 'rubric_code_quality',
                         'rubric_viva', 'rubric_quiz']
        if any(f in data for f in rubric_fields):
            r_vals = [
                data.get('rubric_test_cases',   exp.rubric_test_cases),
                data.get('rubric_lab_report',   exp.rubric_lab_report),
                data.get('rubric_code_quality', exp.rubric_code_quality),
                data.get('rubric_viva',         exp.rubric_viva),
                data.get('rubric_quiz',         exp.rubric_quiz or 0),
            ]
            parsed_r = []
            for rv in r_vals:
                if isinstance(rv, bool) or not isinstance(rv, (int, float)):
                    return jsonify({'error': 'Rubric weights must be integers between 0 and 100.'}), 400
                iv = int(rv)
                if iv != rv or iv < 0 or iv > 100:
                    return jsonify({'error': 'Rubric weights must be integers between 0 and 100.'}), 400
                parsed_r.append(iv)
            r_tc, r_lr, r_cq, r_viva, r_quiz = parsed_r
            if (r_tc + r_lr + r_cq + r_viva + r_quiz) != 100:
                return jsonify({
                    'error': 'Rubric weights must sum to exactly 100.',
                    'received_sum': r_tc + r_lr + r_cq + r_viva + r_quiz,
                    'breakdown': {
                        'rubric_test_cases':   r_tc,
                        'rubric_lab_report':   r_lr,
                        'rubric_code_quality': r_cq,
                        'rubric_viva':         r_viva,
                        'rubric_quiz':         r_quiz,
                    }
                }), 400

        if 'experiment_type' in data:
            if data['experiment_type'] not in ('coding', 'quiz_only', 'mixed', 'reading'):
                return jsonify({'error': 'experiment_type must be coding, quiz_only, mixed or reading'}), 400

        if 'subject_id' in data and data['subject_id'] and data['subject_id'] != exp.subject_id:
            target_subj = Subject.query.filter_by(id=data['subject_id'], institution_id=g.institution_id).first()
            if not target_subj:
                return jsonify({'error': 'Target subject not found in your institution.'}), 404
            if g.role != 'institution_admin':
                if not _instructor_ss_query().filter_by(subject_id=data['subject_id']).first():
                    return jsonify({'error': 'You are not assigned to teach the target subject.'}), 403
            check_num = data.get('exp_number', exp.exp_number)
            dupe = Experiment.query.filter(
                Experiment.subject_id == data['subject_id'],
                Experiment.institution_id == g.institution_id,
                Experiment.exp_number == check_num,
                Experiment.id != exp.id,
            ).first()
            if dupe:
                return jsonify({
                    'error': f'Experiment #{check_num} already exists in the target subject. Change experiment number first.'
                }), 409
            exp.subject_id = data['subject_id']

        if 'exp_number' in data and data['exp_number'] is not None:
            try:
                new_num = int(data['exp_number'])
                if new_num < 1:
                    raise ValueError
            except (TypeError, ValueError):
                return jsonify({'error': 'exp_number must be a positive integer.'}), 400
            if new_num != exp.exp_number:
                dupe = Experiment.query.filter(
                    Experiment.subject_id == exp.subject_id,
                    Experiment.institution_id == g.institution_id,
                    Experiment.exp_number == new_num,
                    Experiment.id != exp.id,
                ).first()
                if dupe:
                    return jsonify({'error': f'Experiment #{new_num} already exists in this subject.'}), 409
                exp.exp_number = new_num

        allowed_fields = ['title', 'aim', 'theory', 'problem_statement', 'input_format',
                          'output_format', 'prerequisites', 'learning_outcomes', 'difficulty_level', 'concept_tags', 'allowed_languages',
                          'is_multi_file', 'file_structure', 'rubric_test_cases', 'rubric_lab_report',
                          'rubric_code_quality', 'rubric_viva', 'rubric_quiz', 'experiment_type',
                          'enable_viva', 'enable_lockdown',
                          'allow_ai_hints', 'time_limit_sec', 'is_published',
                          'weightage', 'grade_scale', 'proctor_defaults', 'ranking_visible',
                          'delivery_mode', 'max_attempts', 'pass_threshold', 'shuffle_questions']
        was_published = bool(exp.is_published)
        for field in allowed_fields:
            if field in data:
                setattr(exp, field, data[field])

        if 'available_from' in data:
            exp.available_from = _parse_iso(data['available_from'])
        if 'due_at' in data:
            exp.due_at = _parse_iso(data['due_at'])

        # ── Staged publishing ──────────────────────────────────────────────
        # First Publish (is_published false→true) freezes a content snapshot that
        # students read. Later edits stay a draft until the instructor Republishes
        # (POST /experiments/<id>/republish). Unpublish just flips the flag.
        if not was_published and exp.is_published:
            from app.services.content_publish import validate_experiment_publishable
            pub_err = validate_experiment_publishable(exp)
            if pub_err:
                db.session.rollback()
                return jsonify({'error': pub_err}), 400
            publish_experiment_content(exp, commit=False)

        db.session.commit()
        return jsonify({'experiment': exp.to_dict()}), 200

    if request.method == 'DELETE':
        exp = _require_instructor_experiment(exp_id)
        if not exp:
            return jsonify({'error': 'Experiment not found'}), 404
        if g.role != 'institution_admin' and exp.instructor_id != g.user_id:
            return jsonify({'error': 'Only the experiment owner or an admin can delete this experiment.'}), 403

        has_sessions = LabSession.query.filter_by(experiment_id=exp_id).first() is not None
        has_grades = Grade.query.filter_by(experiment_id=exp_id).first() is not None
        if has_sessions or has_grades:
            return jsonify({
                'error': 'Cannot delete an experiment that has scheduled sessions or student grades. Unpublish it instead to preserve records.',
                'code': 'experiment_in_use',
            }), 409

        from app.models.experiment import ContentPage, ContentProgress
        from app.models.conductor import Checkpoint, CheckpointProgress
        mod_ids = [m.id for m in ContentModule.query.filter_by(experiment_id=exp_id).all()]
        if mod_ids:
            ContentProgress.query.filter(ContentProgress.module_id.in_(mod_ids)).delete(synchronize_session=False)
            QuizQuestion.query.filter(QuizQuestion.module_id.in_(mod_ids)).delete(synchronize_session=False)
            ContentModule.query.filter(ContentModule.id.in_(mod_ids)).delete(synchronize_session=False)
        ContentPage.query.filter_by(experiment_id=exp_id).delete(synchronize_session=False)
        cp_ids = [c.id for c in Checkpoint.query.filter_by(experiment_id=exp_id).all()]
        if cp_ids:
            CheckpointProgress.query.filter(CheckpointProgress.checkpoint_id.in_(cp_ids)).delete(synchronize_session=False)
            Checkpoint.query.filter(Checkpoint.id.in_(cp_ids)).delete(synchronize_session=False)
        CodeAttempt.query.filter_by(experiment_id=exp_id).delete(synchronize_session=False)
        TestCase.query.filter_by(experiment_id=exp_id).delete(synchronize_session=False)

        db.session.delete(exp)
        db.session.commit()
        return jsonify({'message': 'Experiment deleted'}), 200


# ── Test Cases ─────────────────────────────────────────────────────────────────

@instructor_bp.route('/experiments/<exp_id>/test-cases', methods=['GET'])
@require_role('instructor', 'institution_admin')
def get_test_cases(exp_id):
    from app.instructor.content import _require_experiment_access
    _, err = _require_experiment_access(exp_id)
    if err:
        return err
    cases = TestCase.query.filter_by(experiment_id=exp_id).all()
    return jsonify({'test_cases': [c.to_dict(include_hidden=True) for c in cases]}), 200


@instructor_bp.route('/experiments/<exp_id>/test-cases', methods=['POST'])
@require_role('instructor', 'institution_admin')
def add_test_case(exp_id):
    from app.instructor.content import _require_experiment_access
    _, err = _require_experiment_access(exp_id)
    if err:
        return err
    data = request.get_json(silent=True)
    if data is None or (not isinstance(data, (dict, list))):
        return jsonify({'error': 'JSON object or list of test cases is required.'}), 400
    cases_data = data if isinstance(data, list) else [data]
    if not cases_data or not all(isinstance(c, dict) for c in cases_data):
        return jsonify({'error': 'Each test case must be a JSON object.'}), 400
    created = []
    for case_data in cases_data:
        try:
            weight = float(case_data.get('points_weight', 1.0))
        except (TypeError, ValueError):
            return jsonify({'error': 'points_weight must be a number.'}), 400
        tc = TestCase(
            experiment_id=exp_id,
            input_data=case_data.get('input_data', ''),
            expected_output=case_data.get('expected_output', ''),
            is_hidden=bool(case_data.get('is_hidden', False)),
            points_weight=weight,
            description=case_data.get('description'),
        )
        db.session.add(tc)
        created.append(tc)
    db.session.commit()
    return jsonify({'created': len(created)}), 201


# ── AI Test Case Generator ─────────────────────────────────────────────────────

@instructor_bp.route('/experiments/<exp_id>/generate-test-cases', methods=['POST'])
@require_role('instructor', 'institution_admin')
def generate_test_cases(exp_id):
    """Use Groq to auto-generate test cases from problem statement"""
    from app.instructor.content import _require_experiment_access
    exp, err = _require_experiment_access(exp_id)
    if err:
        return err
    from app.ai.gate import guarded_ai_call, AIDisabled, AIQuotaExceeded
    import json, re

    req_data = request.get_json(silent=True) or {}
    try:
        count = max(1, min(20, int(req_data.get('count', 6))))
    except (TypeError, ValueError):
        return jsonify({'error': 'count must be an integer between 1 and 20.'}), 400

    prompt = f"""Generate {count} test cases for this programming problem.
Return ONLY a JSON array (no explanation):
[{{"input": "...", "expected_output": "...", "description": "...", "is_hidden": false}}]
Make 2/3 visible and 1/3 hidden. Cover edge cases.

Problem: {exp.problem_statement}
Input format: {exp.input_format}
Output format: {exp.output_format}"""

    try:
        content, model_used, is_fallback, _usage = guarded_ai_call(
            feature='code_assist',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=[{'role': 'user', 'content': prompt}],
            pool='quality',
            max_tokens=800,
            temperature=0.3,
        )
    except AIDisabled as exc:
        return jsonify({'error': str(exc)}), 403
    except AIQuotaExceeded as exc:
        return jsonify({'error': str(exc)}), 429
    if is_fallback or content is None:
        return jsonify({'error': 'AI generator temporarily unavailable (all Groq models rate-limited). Try again in a minute.'}), 503

    try:
        json_match = re.search(r'\[.*\]', content, re.DOTALL)
        test_cases = json.loads(json_match.group()) if json_match else []
    except Exception:
        return jsonify({'error': 'Could not parse generated test cases'}), 500

    # Save them
    saved = []
    for tc_data in test_cases:
        tc = TestCase(
            experiment_id=exp_id,
            input_data=tc_data.get('input', ''),
            expected_output=tc_data.get('expected_output', ''),
            is_hidden=tc_data.get('is_hidden', False),
            description=tc_data.get('description'),
        )
        db.session.add(tc)
        saved.append(tc_data)
    db.session.commit()

    return jsonify({'generated': len(saved), 'test_cases': saved}), 201


@instructor_bp.route('/experiments/generate-test-cases-preview', methods=['POST'])
@require_role('instructor', 'institution_admin')
def generate_test_cases_preview():
    """Generate test cases from a problem statement WITHOUT persisting.

    Used by the create-experiment page, where no experiment id exists yet.
    The instructor stages the returned cases client-side and they are saved
    (via the normal batch add-test-cases route) once the experiment is created.
    """
    from app.ai.gate import guarded_ai_call, AIDisabled, AIQuotaExceeded
    import json, re

    data = request.get_json() or {}
    problem = (data.get('problem_statement') or '').strip()
    if not problem:
        return jsonify({'error': 'A problem statement is required to generate test cases.'}), 400
    count = data.get('count', 6)

    prompt = f"""Generate {count} test cases for this programming problem.
Return ONLY a JSON array (no explanation):
[{{"input": "...", "expected_output": "...", "description": "...", "is_hidden": false}}]
Make 2/3 visible and 1/3 hidden. Cover edge cases.

Problem: {problem}
Input format: {data.get('input_format') or ''}
Output format: {data.get('output_format') or ''}"""

    try:
        content, model_used, is_fallback, _usage = guarded_ai_call(
            feature='code_assist',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=[{'role': 'user', 'content': prompt}],
            pool='quality',
            max_tokens=800,
            temperature=0.3,
        )
    except AIDisabled as exc:
        return jsonify({'error': str(exc)}), 403
    except AIQuotaExceeded as exc:
        return jsonify({'error': str(exc)}), 429
    if is_fallback or content is None:
        return jsonify({'error': 'AI generator temporarily unavailable (all Groq models rate-limited). Try again in a minute.'}), 503

    try:
        json_match = re.search(r'\[.*\]', content, re.DOTALL)
        test_cases = json.loads(json_match.group()) if json_match else []
    except Exception:
        return jsonify({'error': 'Could not parse generated test cases'}), 500

    return jsonify({'test_cases': test_cases, 'count': len(test_cases)}), 200


# ── Session Management ─────────────────────────────────────────────────────────

@instructor_bp.route('/sessions', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_sessions():
    """List this instructor's sessions, paged: ?page=1&per_page=25 (cap 50).

    Legacy shape kept for callers that don't pass `page`: flat 50-row window,
    no total/pages fields — but rows are now batch-enriched (~7 queries for
    the whole page instead of 5 per row).
    """
    # institution_admin sees all; instructor sees only their own section-subjects
    if g.role == 'institution_admin':
        query = LabSession.query.filter_by(institution_id=g.institution_id)
    else:
        my_ss_ids = [ss.id for ss in _instructor_ss_query().all()]
        if not my_ss_ids:
            return jsonify({'sessions': [], 'total': 0, 'page': 1,
                            'pages': 1, 'per_page': 25}), 200
        query = LabSession.query.filter(
            LabSession.section_subject_id.in_(my_ss_ids))

    status_f = (request.args.get('status') or '').strip().lower()
    if status_f and status_f != 'all':
        query = query.filter(LabSession.status == status_f)

    subject_id_f = request.args.get('subject_id')
    section_id_f = request.args.get('section_id')
    if subject_id_f or section_id_f:
        ss_sub = SectionSubject.query.filter_by(institution_id=g.institution_id)
        if subject_id_f:
            ss_sub = ss_sub.filter_by(subject_id=subject_id_f)
        if section_id_f:
            ss_sub = ss_sub.filter_by(section_id=section_id_f)
        filtered_ss_ids = [r.id for r in ss_sub.all()]
        if not filtered_ss_ids:
            return jsonify({'sessions': [], 'total': 0, 'page': 1, 'pages': 1, 'per_page': 25}), 200
        query = query.filter(LabSession.section_subject_id.in_(filtered_ss_ids))

    from app.services.session_utils import parse_iso_to_utc
    from_str = request.args.get('from')
    to_str = request.args.get('to')
    if from_str:
        try:
            query = query.filter(LabSession.scheduled_at >= parse_iso_to_utc(from_str))
        except ValueError:
            return jsonify({'error': 'Invalid `from` datetime'}), 400
    if to_str:
        try:
            query = query.filter(LabSession.scheduled_at <= parse_iso_to_utc(to_str))
        except ValueError:
            return jsonify({'error': 'Invalid `to` datetime'}), 400

    search_f = (request.args.get('search') or '').strip()
    if search_f:
        query = query.filter(LabSession.title.ilike(f'%{search_f}%'))

    query = query.order_by(LabSession.scheduled_at.desc())

    if request.args.get('page'):
        try:
            page = max(1, int(request.args.get('page', '1') or 1))
        except (TypeError, ValueError):
            page = 1
        try:
            per_page = min(50, max(1, int(request.args.get('per_page', '25') or 25)))
        except (TypeError, ValueError):
            per_page = 25
        paged = query.paginate(page=page, per_page=per_page, error_out=False)
        return jsonify({
            'sessions': _enriched_sessions(paged.items),
            'total': paged.total, 'page': page,
            'pages': paged.pages, 'per_page': per_page,
        }), 200

    return jsonify({'sessions': _enriched_sessions(query.limit(50).all())}), 200


@instructor_bp.route('/sessions', methods=['POST'])
@require_role('instructor', 'institution_admin')
def schedule_session():
    data = request.get_json() or {}
    section_subject_id = data.get('section_subject_id')
    experiment_id = data.get('experiment_id')

    if not section_subject_id:
        return jsonify({'error': 'section_subject_id is required (which class this session is for).'}), 400

    # ── Ownership: an instructor can only schedule their OWN section-subjects,
    # and can only attach experiments they authored. institution_admin may
    # schedule for any section-subject in the institution. (Previously this
    # accepted any ids — an instructor could book another instructor's class.)
    ss = SectionSubject.query.filter_by(
        id=section_subject_id, institution_id=g.institution_id).first()
    if not ss:
        return jsonify({'error': 'section_subject_id not found in your institution'}), 404
    if g.role != 'institution_admin' and g.user_id not in (ss.instructor_id, ss.co_instructor_id):
        return jsonify({'error': 'That section-subject is not assigned to you.'}), 403

    if experiment_id:
        exp = Experiment.query.filter_by(
            id=experiment_id, institution_id=g.institution_id).first()
        if not exp:
            return jsonify({'error': 'experiment_id not found'}), 404
        if g.role != 'institution_admin' and exp.instructor_id != g.user_id:
            return jsonify({'error': 'That experiment is not yours.'}), 403

    if not data.get('scheduled_at'):
        return jsonify({'error': 'scheduled_at is required (ISO datetime)'}), 400
    from app.services.session_utils import parse_iso_to_utc, find_session_conflicts
    try:
        scheduled_at = parse_iso_to_utc(data['scheduled_at'])
    except ValueError:
        return jsonify({'error': 'Invalid scheduled_at; use an ISO datetime'}), 400

    instructor_settings = InstructorSettings.query.get(g.user_id) if g.role == 'instructor' else None
    policy = (instructor_settings.default_proctor_policy or {}) if instructor_settings else {}
    def _session_int(name, fallback, minimum, maximum):
        raw = data.get(name, fallback)
        if isinstance(raw, bool) or not isinstance(raw, int) or not minimum <= raw <= maximum:
            raise ValueError(name)
        return raw
    try:
        duration = _session_int('duration_minutes', (instructor_settings.default_session_duration_min if instructor_settings and instructor_settings.default_session_duration_min is not None else 90), 5, 480)
        gate_threshold = _session_int('gate_score_threshold', (instructor_settings.default_gate_threshold if instructor_settings and instructor_settings.default_gate_threshold is not None else 70), 0, 100)
        late_join = _session_int('late_join_window_min', (instructor_settings.default_late_join_window_min if instructor_settings and instructor_settings.default_late_join_window_min is not None else 10), 0, 120)
    except ValueError as exc:
        return jsonify({'error': f'{exc.args[0]} is outside the allowed range.'}), 400

    catchup_deadline = None
    if data.get('catchup_deadline'):
        try:
            catchup_deadline = datetime.fromisoformat(str(data['catchup_deadline']).replace('Z', ''))
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid catchup_deadline; use an ISO datetime'}), 400

    if not bool(data.get('force_overlap')):
        clashes = find_session_conflicts(g.institution_id, ss, scheduled_at, duration)
        if clashes:
            return jsonify({'error': clashes[0]['reason'], 'conflicts': clashes}), 409

    room_raw = (data.get('room') or '').strip()
    room_name = room_raw[:100] if room_raw else f"vlab-{g.institution_id[:8]}-{uuid.uuid4().hex[:8]}"
    session = LabSession(
        institution_id=g.institution_id,
        section_subject_id=section_subject_id,
        experiment_id=experiment_id,
        title=data.get('title'),
        scheduled_at=scheduled_at,
        duration_minutes=duration,
        gate_score_threshold=gate_threshold,
        late_join_window_min=late_join,
        catchup_enabled=data.get('catchup_enabled', False),
        catchup_deadline=catchup_deadline,
        focus_ml_enabled=data.get('focus_ml_enabled', bool(policy.get('focus_ml', True))),
        lockdown_enabled=data.get('lockdown_enabled', bool(policy.get('lockdown_fullscreen', False))),
        jitsi_room_name=room_name,
    )
    db.session.add(session)
    db.session.flush()
    _upsert_session_proctor_policy(session, data, fallback_policy=policy)
    db.session.commit()

    write_audit(g.user_id, g.institution_id, 'instructor_schedule_session', 'session',
                session.id,
                f'Instructor scheduled "{data.get("title") or "lab"}" — '
                f'{datetime.fromisoformat(str(data["scheduled_at"]).replace("Z", "")).isoformat()}')
    return jsonify({'session': _enriched_session(session)}), 201



_PROCTOR_TOGGLE_KEYS = (
    'lockdown_fullscreen',
    'block_copy_paste',
    'block_tab_switch',
    'plagiarism_scan',
    'focus_ml',
    'webcam_required',
)


def _upsert_session_proctor_policy(session, data, fallback_policy=None):
    """Persist session-level 6-toggle ProctorPolicy and sync LabSession booleans."""
    from app.models.conductor import ProctorPolicy
    raw_pp = data.get('proctor_policy') if isinstance(data.get('proctor_policy'), dict) else {}
    merged = {}
    for k in _PROCTOR_TOGGLE_KEYS:
        if k in raw_pp:
            merged[k] = bool(raw_pp[k])
        elif k in data:
            merged[k] = bool(data[k])
    if not merged and not fallback_policy:
        return None
    pp = ProctorPolicy.query.filter_by(session_id=session.id, page_id=None).first()
    if not pp:
        base = fallback_policy if isinstance(fallback_policy, dict) else {}
        pp = ProctorPolicy(
            session_id=session.id,
            page_id=None,
            lockdown_fullscreen=bool(base.get('lockdown_fullscreen', session.lockdown_enabled)),
            block_copy_paste=bool(base.get('block_copy_paste', session.lockdown_enabled)),
            block_tab_switch=bool(base.get('block_tab_switch', session.lockdown_enabled)),
            plagiarism_scan=bool(base.get('plagiarism_scan', True)),
            focus_ml=bool(base.get('focus_ml', session.focus_ml_enabled)),
            webcam_required=bool(base.get('webcam_required', False)),
        )
        db.session.add(pp)
    for k, v in merged.items():
        setattr(pp, k, v)
    if 'focus_ml' in merged:
        session.focus_ml_enabled = merged['focus_ml']
    elif 'focus_ml_enabled' in data:
        pp.focus_ml = bool(data['focus_ml_enabled'])
    if any(k in merged for k in ('lockdown_fullscreen', 'block_copy_paste', 'block_tab_switch')):
        session.lockdown_enabled = bool(pp.lockdown_fullscreen or pp.block_copy_paste or pp.block_tab_switch)
    elif 'lockdown_enabled' in data:
        pp.lockdown_fullscreen = bool(data['lockdown_enabled'])
    return pp


@instructor_bp.route('/sessions/<session_id>', methods=['PATCH', 'PUT'])
@require_role('instructor', 'institution_admin')
def patch_session(session_id):
    """Update lab session configuration (title, experiment, schedule, duration, gate threshold, proctor toggles, catchup)."""
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if g.role != 'institution_admin':
        ss = SectionSubject.query.filter(
            SectionSubject.id == session.section_subject_id,
            SectionSubject.institution_id == g.institution_id,
            or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).first()
        if not ss:
            return jsonify({'error': 'That session is not assigned to you.'}), 403

    if session.status == 'active':
        return jsonify({'error': 'Cannot modify a live session.'}), 400

    data = request.get_json() or {}

    if 'title' in data and data['title']:
        session.title = data['title']
    if 'experiment_id' in data:
        if data['experiment_id']:
            exp = Experiment.query.filter_by(id=data['experiment_id'], institution_id=g.institution_id).first()
            if not exp:
                return jsonify({'error': 'Experiment not found.'}), 404
            if g.role == 'instructor' and exp.instructor_id != g.user_id:
                return jsonify({'error': 'That experiment is not yours.'}), 403
            session.experiment_id = exp.id
        else:
            session.experiment_id = None
    from app.services.session_utils import parse_iso_to_utc, find_session_conflicts
    if 'scheduled_at' in data and data['scheduled_at']:
        try:
            session.scheduled_at = parse_iso_to_utc(data['scheduled_at'])
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid scheduled_at; use an ISO datetime'}), 400
    for field_name, lo, hi in (
        ('duration_minutes', 5, 480),
        ('gate_score_threshold', 0, 100),
        ('late_join_window_min', 0, 120),
    ):
        if field_name in data and data[field_name] is not None:
            try:
                val = int(data[field_name])
            except (TypeError, ValueError):
                return jsonify({'error': f'{field_name} must be an integer.'}), 400
            if not (lo <= val <= hi):
                return jsonify({'error': f'{field_name} must be between {lo} and {hi}.'}), 400
            setattr(session, field_name, val)
    if 'catchup_enabled' in data:
        session.catchup_enabled = bool(data['catchup_enabled'])
    if 'catchup_deadline' in data:
        try:
            session.catchup_deadline = (
                datetime.fromisoformat(str(data['catchup_deadline']).replace('Z', ''))
                if data['catchup_deadline'] else None
            )
        except (TypeError, ValueError):
            return jsonify({'error': 'Invalid catchup_deadline; use an ISO datetime'}), 400
    if 'focus_ml_enabled' in data:
        session.focus_ml_enabled = bool(data['focus_ml_enabled'])
    if 'lockdown_enabled' in data:
        session.lockdown_enabled = bool(data['lockdown_enabled'])
    _upsert_session_proctor_policy(session, data)
    if 'room' in data and isinstance(data['room'], str) and data['room'].strip():
        session.jitsi_room_name = data['room'].strip()[:100]

    if ('scheduled_at' in data or 'duration_minutes' in data) and not bool(data.get('force_overlap')):
        _ss = SectionSubject.query.get(session.section_subject_id)
        clashes = find_session_conflicts(
            g.institution_id, _ss, session.scheduled_at, session.duration_minutes or 60,
            exclude_session_id=session.id,
        )
        if clashes:
            db.session.rollback()
            return jsonify({'error': clashes[0]['reason'], 'conflicts': clashes}), 409

    db.session.commit()
    return jsonify({'session': _enriched_session(session)}), 200


@instructor_bp.route('/sessions/<session_id>/cancel', methods=['POST'])
@require_role('instructor', 'institution_admin')
def cancel_instructor_session(session_id):
    """Cancel a scheduled session owned by this instructor (or co-instructor) and notify students."""
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if g.role != 'institution_admin':
        ss_check = SectionSubject.query.filter(
            SectionSubject.id == session.section_subject_id,
            SectionSubject.institution_id == g.institution_id,
            or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).first()
        if not ss_check:
            return jsonify({'error': 'That session is not assigned to you.'}), 403

    if session.status in ('ended', 'cancelled'):
        return jsonify({'error': f'Session is already {session.status}.'}), 409
    if session.status == 'active':
        return jsonify({'error': 'Cannot cancel a live session. End the session instead.'}), 409

    data = request.get_json(silent=True) or {}
    reason = (data.get('reason') or 'Cancelled by instructor').strip() if isinstance(data.get('reason'), str) else 'Cancelled by instructor'
    if not reason:
        reason = 'Cancelled by instructor'

    session.status = 'cancelled'
    session.ended_at = datetime.utcnow()
    if session.title and not session.title.startswith('[CANCELLED] '):
        session.title = f'[CANCELLED] {session.title}'

    ss = SectionSubject.query.get(session.section_subject_id)
    if ss:
        enrolled = [link.student_id for link in SectionStudent.query.filter_by(section_id=ss.section_id).all()]
        for student_id in enrolled:
            db.session.add(Notification(
                user_id=student_id,
                type='session_cancelled',
                title='Lab Session Cancelled',
                message=f'"{session.title or "Lab Session"}" was cancelled. Reason: {reason}',
            ))

    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'instructor_cancel_session', 'session',
                session_id, f'Instructor cancelled session: {reason}')
    return jsonify({'message': 'Session cancelled', 'session': _enriched_session(session)}), 200


@instructor_bp.route('/sessions/<session_id>', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def delete_instructor_session(session_id):
    """Delete a scheduled/cancelled session owned by this instructor if it has no student activity."""
    from app.models.conductor import LivePageState
    session = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()

    if g.role != 'institution_admin':
        ss_check = SectionSubject.query.filter(
            SectionSubject.id == session.section_subject_id,
            SectionSubject.institution_id == g.institution_id,
            or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).first()
        if not ss_check:
            return jsonify({'error': 'That session is not assigned to you.'}), 403

    if session.status == 'active':
        return jsonify({'error': 'Cannot delete an active live session. End it first.'}), 409

    has_activity = bool(
        CodeAttempt.query.filter_by(session_id=session.id).first()
        or SessionAttendance.query.filter(
            SessionAttendance.session_id == session.id,
            SessionAttendance.joined_at.isnot(None),
        ).first()
    )
    if has_activity:
        return jsonify({'error': 'This session has recorded student attendance or submissions and cannot be deleted.'}), 409

    LivePageState.query.filter_by(session_id=session.id).delete()
    SessionAttendance.query.filter_by(session_id=session.id).delete()
    db.session.delete(session)
    db.session.commit()
    write_audit(g.user_id, g.institution_id, 'instructor_delete_session', 'session',
                session_id, f'Instructor deleted session "{session.title or "Lab Session"}"')
    return jsonify({'message': 'Session deleted', 'id': session_id}), 200


@instructor_bp.route('/sessions/<session_id>/video-token', methods=['GET'])
@require_role('instructor', 'institution_admin')
def video_token(session_id):
    """
    Mint a LiveKit instructor token on demand — used when opening the video
    room for an ALREADY-ACTIVE session (page refresh, re-entry, or a session
    that went live before this browser loaded). Tenancy-checked.
    """
    from app.livekit_helper import make_token

    session = _require_instructor_session(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404
    if session.status != 'active':
        return jsonify({'error': 'Session is not live.'}), 409

    from app.services.session_utils import livekit_room_id
    room_id = livekit_room_id(session)
    token = make_token(
        room_name=room_id,
        identity=f"instructor-{g.user_id[:8]}",
        name=getattr(g, 'full_name', None) or 'Instructor',
        can_publish=True,
        can_subscribe=True,
    )
    if not token:
        return jsonify({'error': 'Video server misconfigured: LiveKit token could not be minted (check LIVEKIT_API_KEY / LIVEKIT_API_SECRET and the livekit-api package).'}), 503
    return jsonify({
        'livekit_token': token,
        'jitsi_room':    room_id,
        'livekit_url':   current_app.config.get('LIVEKIT_URL', ''),
    }), 200


@instructor_bp.route('/sessions/<session_id>/video-control', methods=['POST'])
@require_role('instructor', 'institution_admin')
def video_control(session_id):
    """
    Server-side LiveKit participant control for the conductor's Student
    Controls panel: mute a student's mic, disable their camera, or remove
    them from the video room. Body: {action, student_id, value?}.
    """
    from app.livekit_helper import control_participant

    data = request.get_json(silent=True) or {}
    action = data.get('action')
    student_id = data.get('student_id')
    value = bool(data.get('value', True))
    if action not in ('mute', 'camera', 'remove') or not student_id:
        return jsonify({'error': 'Invalid action or missing student_id.'}), 400

    session = _require_instructor_session(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404
    if session.status != 'active':
        return jsonify({'error': 'Session is not live.'}), 409
    _ss_vc = SectionSubject.query.get(session.section_subject_id) if session.section_subject_id else None
    if not _ss_vc or not SectionStudent.query.filter_by(section_id=_ss_vc.section_id, student_id=student_id).first():
        return jsonify({'error': 'Student is not enrolled in this session.'}), 404

    if action == 'remove':
        att = SessionAttendance.query.filter_by(session_id=session_id, student_id=student_id).first()
        if not att:
            att = SessionAttendance(session_id=session_id, student_id=student_id, status='removed')
            db.session.add(att)
        att.status = 'removed'
        att.left_at = datetime.utcnow()
        db.session.commit()

    # Emit media_control event over Socket.IO to student's private room so client immediately syncs
    socket_ok = False
    try:
        from app.sockets.events import socketio
        socketio.emit('media_control', {
            'action': action,
            'value': value,
            'student_id': student_id,
        }, room=f"student_{student_id}")
        socket_ok = True
    except Exception as err:
        current_app.logger.warning(f"Socket emit media_control failed: {err}")

    # If LiveKit room is provisioned, also update the LiveKit track
    result = None
    from app.services.session_utils import livekit_room_id
    _lk_room = livekit_room_id(session)
    if _lk_room:
        result = control_participant(
            _lk_room, f"student-{student_id[:8]}", action, value)
        if result and result.get('ok'):
            return jsonify({**result, 'socket_dispatched': socket_ok, 'livekit_ok': True}), 200
        if isinstance(result, dict) and result.get('ok') is False:
            return jsonify({
                'ok': False,
                'socket_dispatched': socket_ok,
                'livekit_ok': False,
                'error': result.get('error', 'LiveKit participant control failed.'),
            }), 502

    return jsonify({
        'ok': True,
        'socket_dispatched': socket_ok,
        'livekit_ok': False,
        'detail': f'{action} signal dispatched via socket (LiveKit unavailable)',
    }), 200


@instructor_bp.route('/sessions/<session_id>/start', methods=['POST'])
@require_role('instructor', 'institution_admin')
def start_session(session_id):
    """Start session with environment health check"""
    from flask import current_app
    import subprocess

    session = _require_instructor_session(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    session = LabSession.query.filter_by(id=session_id).with_for_update().first()
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    if session.status != 'scheduled':
        return jsonify({'error': f'Session is already {session.status}'}), 400

    # Proctored sessions (focus ML or lockdown) require a LiveKit room token so
    # the compulsory student screen-share gate is enforced. Non-proctored sessions
    # degrade gracefully when LiveKit is unconfigured.
    from app.livekit_helper import make_token
    from app.services.session_utils import livekit_room_id
    lk_room_id = livekit_room_id(session)
    proctoring_required = bool(session.focus_ml_enabled or session.lockdown_enabled)
    livekit_token = make_token(
        room_name=lk_room_id,
        identity=f"instructor-{g.user_id[:8]}",
        name=getattr(g, 'full_name', None) or 'Instructor',
        can_publish=True,
        can_subscribe=True,
    )
    if proctoring_required and not livekit_token:
        return jsonify({'error': 'LiveKit is unavailable; the session cannot start without the required proctoring connection.'}), 503
    if not livekit_token:
        current_app.logger.warning('LiveKit unconfigured — starting non-proctored session %s without video room', session.id)

    # Gate on the code execution engine — warn if Docker is disabled, but don't
    # block session start. Code submission will degrade gracefully if Docker is
    # down; refusing to start the session entirely is too aggressive for dev.
    if execution_is_enabled():
        try:
            probe = subprocess.run(
                [current_app.config.get('DOCKER_BIN', 'docker'),
                 'version', '--format', '{{.Server.Version}}'],
                capture_output=True, timeout=5,
            )
            if probe.returncode != 0:
                current_app.logger.warning('Docker probe failed — code execution will be unavailable this session')
        except Exception:
            current_app.logger.warning('Docker not reachable — code execution will be unavailable this session')

    # Initialize attendance records and dispatch notifications for all enrolled students
    ss = SectionSubject.query.get(session.section_subject_id)
    students = []
    exp_title = session.title or "Lab Session"
    if ss:
        from app.models.experiment import Experiment
        from app.models.subject import Subject
        from app.models.feedback import Notification

        exp = db.session.get(Experiment, session.experiment_id) if session.experiment_id else None
        if exp and exp.title:
            exp_title = exp.title
        subj = db.session.get(Subject, ss.subject_id) if ss.subject_id else None
        subj_name = subj.name if subj else "your class"

        students = SectionStudent.query.filter_by(section_id=ss.section_id).all()
        for enrollment in students:
            if not SessionAttendance.query.filter_by(
                session_id=session_id, student_id=enrollment.student_id
            ).first():
                db.session.add(SessionAttendance(
                    session_id=session_id,
                    student_id=enrollment.student_id,
                    status='absent'
                ))
            # Persist notification in database for student
            db.session.add(Notification(
                user_id=enrollment.student_id,
                type='session_started',
                title=f"Live Lab Started: {exp_title}",
                message=f"Your instructor started the live session for {subj_name}. Join now to participate!",
                is_read=False,
                created_at=datetime.utcnow()
            ))

    session.status     = 'active'
    session.started_at = datetime.utcnow()
    # Session mode machine (D1) — starts in briefing
    session.current_mode = session.current_mode or 'briefing'
    # Ensure LivePageState exists for pacing
    from app.models.conductor import LivePageState
    if not LivePageState.query.filter_by(session_id=session_id).first():
        lps = LivePageState(session_id=session_id, updated_by=g.user_id)
        db.session.add(lps)
        db.session.flush()
        session.live_page_state_id = lps.id
    db.session.commit()

    # Create the room after the state transition; the token was preflighted above.
    from app.livekit_helper import create_room
    create_room(lk_room_id)

    # Broadcast via Socket.io:
    # 1. Direct to enrolled students' personal user rooms
    # 2. Section room
    # 3. Session room
    from app.extensions import socketio
    for enrollment in students:
        socketio.emit('new_notification', {
            'type': 'session_started',
            'title': f"Live Lab Started: {exp_title}",
            'message': f"Your instructor started the live session. Join now to participate!",
            'session_id': session_id,
            'created_at': datetime.utcnow().isoformat() + 'Z',
        }, room=f"user_{enrollment.student_id}")
        socketio.emit('session_started', {
            'session_id': session_id,
            'experiment_id': session.experiment_id,
            'title': exp_title,
            'jitsi_room': lk_room_id,
        }, room=f"user_{enrollment.student_id}")

    if ss:
        socketio.emit('session_started', {
            'session_id': session_id,
            'experiment_id': session.experiment_id,
            'title': exp_title,
            'jitsi_room': lk_room_id,
        }, room=f"section_{ss.section_id}")

    socketio.emit('session_started', {
        'session_id':    session_id,
        'experiment_id': session.experiment_id,
        'title':         exp_title,
        'jitsi_room':    lk_room_id,
    }, room=f"session_{session_id}_students")

    return jsonify({'session': session.to_dict(), 'livekit_token': livekit_token}), 200


@instructor_bp.route('/sessions/<session_id>/end', methods=['POST'])
@require_role('instructor', 'institution_admin')
def end_session(session_id):
    session = _require_instructor_session(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404
    from app.services.session_closure import finalize_session_close
    outcome = finalize_session_close(
        session,
        reason='manual_end',
        actor_id=g.user_id,
        emit_sockets=True,
    )
    return jsonify(outcome), 200


def _finalize_session_grades(session_id, experiment_id, commit: bool = True):
    """Recompute grades for all students in a session (D3). Reuses the
    conductor finalize logic without requiring a route request context."""
    if not experiment_id:
        return
    from app.models.grading import Grade
    from app.models.experiment import ContentModule, ContentProgress
    from app.models.conductor import LivePageState

    exp = Experiment.query.get(experiment_id)
    if not exp:
        return

    rubric = {
        'test_cases':   exp.rubric_test_cases or 0,
        'lab_report':   exp.rubric_lab_report or 0,
        'code_quality': exp.rubric_code_quality or 0,
        'viva':         exp.rubric_viva or 0,
        'quiz':         exp.rubric_quiz or 0,
    }

    attempts = CodeAttempt.query.filter(
        CodeAttempt.session_id == session_id,
        CodeAttempt.experiment_id == experiment_id,
    ).all()
    student_ids = {a.student_id for a in attempts}
    att_rows = SessionAttendance.query.filter_by(session_id=session_id).all()
    student_ids |= {a.student_id for a in att_rows if a.status != 'absent'}

    from app.services.grading_service import sync_student_experiment_grade
    for sid in student_ids:
        sync_student_experiment_grade(sid, experiment_id, session_id=session_id, commit=commit)


def _finalize_attendance(session_id):
    """Apply attendance rules after session ends and record absent rows for no-shows."""
    from datetime import timedelta
    attendances = SessionAttendance.query.filter_by(session_id=session_id).all()
    session = LabSession.query.get(session_id)
    existing_sids = {att.student_id for att in attendances}

    # Create explicit absent records for enrolled students who never joined
    if session and session.section_subject_id:
        ss = SectionSubject.query.get(session.section_subject_id)
        if ss:
            for enr in SectionStudent.query.filter_by(section_id=ss.section_id).all():
                if enr.student_id not in existing_sids:
                    db.session.add(SessionAttendance(
                        session_id=session_id,
                        student_id=enr.student_id,
                        status='absent',
                        total_time_seconds=0,
                    ))

    late_window = (
        session.late_join_window_min
        if (session and session.late_join_window_min is not None)
        else 15
    )
    started_at = session.started_at if session else None
    closed_at = (session.ended_at if (session and session.ended_at) else datetime.utcnow())

    duration_min = (
        session.duration_minutes
        if (session and session.duration_minutes and session.duration_minutes > 0)
        else 60
    )
    # Duration-aware threshold: 50% of scheduled duration, capped at 30 min (1800s), floor 60s
    present_threshold_sec = min(1800, max(60, int(duration_min * 60 * 0.5)))

    for att in attendances:
        if att.override_reason or att.status == 'removed':  # manually overridden or removed — don't overwrite
            continue
        if att.joined_at and att.left_at is None:
            open_sec = max(0, int((closed_at - att.joined_at).total_seconds()))
            att.total_time_seconds = max(att.total_time_seconds or 0, open_sec)
            att.left_at = closed_at
        total_sec = att.total_time_seconds or 0
        if not att.joined_at:
            att.status = 'absent'
        elif total_sec >= present_threshold_sec:
            att.status = 'present'
            if started_at and att.joined_at > started_at:
                late_threshold = started_at + timedelta(minutes=late_window)
                if att.joined_at > late_threshold:
                    att.status = 'late'
            if att.status == 'present' and not att.is_active_participant:
                att.status = 'inactive_present'
        else:
            att.status = 'partial'


# ── Live Session Dashboard ─────────────────────────────────────────────────────

@instructor_bp.route('/sessions/<session_id>/dashboard', methods=['GET'])
@require_role('instructor', 'institution_admin')
def live_dashboard(session_id):
    """Current state of all students in session.

    Batched (perf pass): the old code ran 3 queries PER attendance row
    (latest focus, attempt count, User.get) — 60 students = 180+ statements.
    Now ~5 queries total, and the session lookup is institution-scoped
    (previously a guessed session id from another tenant would have returned
    its roster).
    """
    session = LabSession.query.get(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404
    if session.institution_id != g.institution_id:
        return jsonify({'error': 'Forbidden'}), 403
    if g.role == 'instructor':
        my_ss = {ss.id for ss in _instructor_ss_query().all()}
        if session.section_subject_id not in my_ss:
            return jsonify({'error': 'Forbidden'}), 403
    attendances = SessionAttendance.query.filter_by(
        session_id=session_id).all()
    student_ids = {a.student_id for a in attendances}
    if not student_ids:
        return jsonify({
            'session_id': session_id,
            'session_status': session.status,
            'students': [],
        }), 200

    users = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()}

    # Scoped attempt count per student for this session/experiment — one GROUP BY
    attempt_filters = [CodeAttempt.student_id.in_(student_ids), CodeAttempt.session_id == session_id]
    if session.experiment_id:
        attempt_filters.append(CodeAttempt.experiment_id == session.experiment_id)
    attempt_map = dict(
        db.session.query(CodeAttempt.student_id, func.count(CodeAttempt.id))
        .filter(*attempt_filters)
        .group_by(CodeAttempt.student_id).all()
    )

    # latest focus score per student for this session — one ordered load,
    # newest-first dedupe in Python (rows bounded by one session's students)
    latest_focus = {}
    for fr in db.session.query(
            FocusScore.student_id, FocusScore.focus_score
    ).filter(FocusScore.session_id == session_id,
             FocusScore.student_id.in_(student_ids)
    ).order_by(FocusScore.recorded_at.desc()).all():
        if fr.student_id not in latest_focus:
            latest_focus[fr.student_id] = fr.focus_score

    students_status = []
    for att in attendances:
        student_user = users.get(att.student_id)
        students_status.append({
            'student_id': att.student_id,
            'full_name': student_user.full_name if student_user else 'Unknown',
            'roll_number': student_user.roll_number if student_user else '',
            'status': att.status,
            'joined_at': att.joined_at.isoformat() if att.joined_at else None,
            'total_time_sec': att.total_time_seconds,
            'focus_score': latest_focus.get(att.student_id),
            'attempt_count': attempt_map.get(att.student_id, 0),
            'is_active': att.is_active_participant,
        })

    return jsonify({
        'session_id': session_id,
        'session_status': session.status if session else None,
        'students': students_status,
    }), 200


# ── Phase-2: Subject grade-summary rollup ─────────────────────────────────────

@instructor_bp.route('/subjects/<subject_id>/grade-summary', methods=['GET'])
@require_role('instructor', 'institution_admin')
def subject_grade_summary(subject_id):
    """Return per-experiment weightage/scale and per-student rollup scores.

    Formula:  subject_score = Σ (experiment_score / grade_scale) × weightage
    experiment_score = the student's best final-submission score for any graded
    task in that experiment (from Grade.final_grade when present, else 0).

    Response:
      {
        "subject": {id, name, code, total_marks},
        "experiments": [{id, title, weightage, grade_scale, exp_number}, ...],
        "students": [
          {
            "student_id": ..., "full_name": ..., "roll_number": ...,
            "experiment_scores": {exp_id: score},   // raw score on that experiment
            "subject_score": float                   // rollup (may exceed total_marks for bonus)
          },
          ...
        ]
      }
    """
    from app.models.grading import Grade
    from app.models.academic import SectionSubject, SectionStudent

    subject = Subject.query.filter_by(
        id=subject_id, institution_id=g.institution_id).first_or_404()
    if g.role == 'instructor':
        if not _instructor_ss_query().filter(SectionSubject.subject_id == subject_id).first():
            return jsonify({'error': 'Forbidden'}), 403

    exps = Experiment.query.filter_by(
        subject_id=subject_id, institution_id=g.institution_id
    ).order_by(Experiment.exp_number).all()

    exp_ids = [e.id for e in exps]

    # Find students enrolled in sections of this subject (scoped to instructor's assigned sections)
    section_id_param = request.args.get('section_id')
    if section_id_param == 'all':
        section_id_param = None
    year_id_param = request.args.get('year_id') or request.args.get('academic_year_id')
    batch_id_param = request.args.get('batch_id')
    if g.role == 'instructor':
        allowed_sec_ids = {
            ss.section_id for ss in _instructor_ss_query().filter(
                SectionSubject.subject_id == subject_id
            ).all()
        }
    else:
        allowed_sec_ids = {
            ss.section_id for ss in SectionSubject.query.filter_by(
                subject_id=subject_id, institution_id=g.institution_id
            ).all()
        }
    if allowed_sec_ids and ((year_id_param and year_id_param != 'all') or (batch_id_param and batch_id_param != 'all')):
        sec_q = Section.query.filter(
            Section.id.in_(allowed_sec_ids),
            Section.institution_id == g.institution_id,
        )
        if batch_id_param and batch_id_param != 'all':
            sec_q = sec_q.filter(Section.batch_id == batch_id_param)
        if year_id_param and year_id_param != 'all':
            sec_q = sec_q.join(Batch, Batch.id == Section.batch_id).filter(Batch.year_id == year_id_param)
        allowed_sec_ids = {s.id for s in sec_q.all()}
    if section_id_param:
        if section_id_param not in allowed_sec_ids:
            return jsonify({'error': 'Forbidden' if g.role == 'instructor' else 'Section not found for this subject'}), 403 if g.role == 'instructor' else 404
        sec_ids = [section_id_param]
    else:
        sec_ids = list(allowed_sec_ids)
    enrolled_student_ids = {
        r[0] for r in db.session.query(SectionStudent.student_id).filter(
            SectionStudent.section_id.in_(sec_ids)
        ).all()
    } if sec_ids else set()

    all_grade_objs = (
        Grade.query.filter(
            Grade.experiment_id.in_(exp_ids),
            Grade.student_id.in_(enrolled_student_ids),
        ).all()
        if (exp_ids and enrolled_student_ids) else []
    )
    latest_attempts = (
        CodeAttempt.query.filter(
            CodeAttempt.experiment_id.in_(exp_ids),
            CodeAttempt.is_final_submission == True,
            CodeAttempt.student_id.in_(enrolled_student_ids),
        ).order_by(CodeAttempt.submitted_at.desc()).all()
        if (exp_ids and enrolled_student_ids) else []
    )

    attempt_by_stu_exp = {}
    for att in latest_attempts:
        key = (att.student_id, att.experiment_id)
        if key not in attempt_by_stu_exp:
            attempt_by_stu_exp[key] = att

    # student_id → {exp_id: best_grade} and detailed breakdown
    grade_map: dict = {}
    detail_map: dict = {}
    student_ids: set = set(enrolled_student_ids)
    for g_obj in all_grade_objs:
        sid = g_obj.student_id
        eid = g_obj.experiment_id
        if sid not in enrolled_student_ids:
            continue
        student_ids.add(sid)
        if g_obj.final_grade is None:
            continue
        val = max(0.0, min(100.0, float(g_obj.final_grade)))
        if val >= grade_map.get(sid, {}).get(eid, -1.0):
            grade_map.setdefault(sid, {})[eid] = val
            att = attempt_by_stu_exp.get((sid, eid))
            detail_map.setdefault(sid, {})[eid] = {
                "final_grade": g_obj.final_grade,
                "auto_grade": g_obj.auto_grade,
                "manual_grade": g_obj.manual_grade,
                "viva_grade": g_obj.viva_grade,
                "quiz_grade": g_obj.quiz_grade,
                "code_quality_grade": g_obj.code_quality_grade,
                "manual_feedback": g_obj.manual_feedback,
                # Keep student submission time separate from instructor grading time.
                # A grade timestamp is not evidence that the student submitted code.
                "submitted_at": att.submitted_at.isoformat() if att and att.submitted_at else None,
                "graded_at": g_obj.graded_at.isoformat() if g_obj.graded_at else None,
                "language": att.language if att else None,
                "test_cases_passed": att.test_cases_passed if att else None,
                "test_cases_total": att.test_cases_total if att else None,
                "compile_status": att.compile_status if att else "graded",
            }
    for (sid, eid), att in attempt_by_stu_exp.items():
        if (section_id_param or g.role == 'instructor') and sid not in enrolled_student_ids:
            continue
        student_ids.add(sid)
        if eid not in detail_map.get(sid, {}):
            detail_map.setdefault(sid, {})[eid] = {
                "final_grade": None,
                "auto_grade": round((att.test_cases_passed / att.test_cases_total) * 100, 1) if att.test_cases_total else None,
                "manual_grade": None,
                "viva_grade": None,
                "quiz_grade": None,
                "code_quality_grade": None,
                "manual_feedback": None,
                "graded_at": None,
                "submitted_at": att.submitted_at.isoformat() if att.submitted_at else None,
                "language": att.language,
                "test_cases_passed": att.test_cases_passed,
                "test_cases_total": att.test_cases_total,
                "compile_status": att.compile_status,
            }

    # Also query standalone published Exams for this subject
    from app.models.exam import Exam, ExamAttempt
    exams = Exam.query.filter_by(subject_id=subject_id, institution_id=g.institution_id, is_published=True).all()
    standalone_exams = [x for x in exams if x.id not in exp_ids]
    exam_grade_map = {}
    exam_submitted_counts = {}
    if standalone_exams:
        exam_ids = [x.id for x in standalone_exams]
        exam_submitted_students = {}
        exam_atts = ExamAttempt.query.filter(
            ExamAttempt.exam_id.in_(exam_ids),
            ExamAttempt.status.in_(['submitted', 'expired'])
        ).all()
        for ea in exam_atts:
            if ea.student_id not in enrolled_student_ids:
                continue
            exam_submitted_students.setdefault(ea.exam_id, set()).add(ea.student_id)
            if ea.score is not None:
                prev_score = exam_grade_map.get(ea.student_id, {}).get(ea.exam_id)
                cur_score = float(ea.score)
                exam_grade_map.setdefault(ea.student_id, {})[ea.exam_id] = (
                    max(prev_score, cur_score) if prev_score is not None else cur_score
                )
            student_ids.add(ea.student_id)
        for eid, sset in exam_submitted_students.items():
            exam_submitted_counts[eid] = len(sset)
        exam_grade_rows = Grade.query.filter(Grade.exam_id.in_(exam_ids)).all()
        for eg in exam_grade_rows:
            if eg.student_id not in enrolled_student_ids:
                continue
            if eg.final_grade is not None:
                exam_grade_map.setdefault(eg.student_id, {})[eg.exam_id] = float(eg.final_grade)
                student_ids.add(eg.student_id)

    users = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()} if student_ids else {}

    total_marks = subject.total_marks or 100
    exam_weightage_sum = sum((x.grade_weight or 0.0) * total_marks for x in standalone_exams)

    # The denominator students are graded against counts only what they can
    # actually earn — published items. Unpublished drafts are shown to the
    # instructor for planning under planned_total_weightage, but including them
    # here made the instructor's "out of" disagree with the student's.
    graded_exps = [e for e in exps if getattr(e, 'is_published', False)]
    published_weightage = sum(e.weightage or 0 for e in graded_exps)
    draft_weightage = sum(e.weightage or 0 for e in exps if not getattr(e, 'is_published', False))
    total_weightage = published_weightage + exam_weightage_sum
    planned_total_weightage = sum(e.weightage or 0 for e in exps) + exam_weightage_sum

    # Real attendance ratio from SessionAttendance for this subject's sections
    att_by_student: dict = {}
    if sec_ids and student_ids:
        from app.models.session import LabSession, SessionAttendance
        ss_ids_for_att = [
            r[0] for r in db.session.query(SectionSubject.id).filter(
                SectionSubject.subject_id == subject_id,
                SectionSubject.section_id.in_(sec_ids),
                SectionSubject.institution_id == g.institution_id,
            ).all()
        ]
        if ss_ids_for_att:
            sess_ids_for_att = [
                r[0] for r in db.session.query(LabSession.id).filter(
                    LabSession.section_subject_id.in_(ss_ids_for_att),
                    LabSession.institution_id == g.institution_id,
                ).all()
            ]
            if sess_ids_for_att:
                att_rows = SessionAttendance.query.filter(
                    SessionAttendance.session_id.in_(sess_ids_for_att),
                    SessionAttendance.student_id.in_(student_ids),
                ).all()
                for ar in att_rows:
                    bucket = att_by_student.setdefault(ar.student_id, {'present': 0, 'total': 0})
                    bucket['total'] += 1
                    if (ar.status or '').lower() in ('present', 'late', 'partial'):
                        bucket['present'] += 1

    students_out = []
    for sid in student_ids:
        exp_scores = dict(grade_map.get(sid, {}))
        for x in standalone_exams:
            exp_scores[x.id] = exam_grade_map.get(sid, {}).get(x.id, None)

        rollup = sum(
            (exp_scores.get(e.id, 0) / 100.0) * (e.weightage or 0)
            for e in graded_exps
            if exp_scores.get(e.id) is not None
        )
        assessed_weightage = sum(
            (e.weightage or 0)
            for e in graded_exps
            if exp_scores.get(e.id) is not None
        )
        # Add contribution from standalone exams
        for x in standalone_exams:
            exam_val = exp_scores.get(x.id)
            if exam_val is not None:
                exam_weight = (x.grade_weight or 0.0) * total_marks
                rollup += (exam_val / 100.0) * exam_weight
                assessed_weightage += exam_weight

        # Points vs percentage. `subject_score` keeps its historical meaning —
        # weighted points earned out of `total_weightage`. A subject that has
        # allocated 3 of its 100 marks therefore yields at most "3.0", which
        # reads as a failure in a "…/100" column. `subject_percent` normalises
        # against the marks actually allocated so the hub can show an honest
        # pro-rated mark, and `points_*` lets the UI print both without guessing.
        lab_graded = grade_map.get(sid, {})
        assessed_count = sum(1 for e in graded_exps if e.id in lab_graded)
        assessed_count += sum(1 for x in standalone_exams if x.id in exam_grade_map.get(sid, {}))
        assessed_total = len(graded_exps) + len(standalone_exams)
        subject_percent = round((rollup / total_weightage) * 100, 1) if (total_weightage > 0 and assessed_count > 0) else None
        assessed_percent = round((rollup / assessed_weightage) * 100, 1) if assessed_weightage > 0 else None

        u = users.get(sid)
        student_details = detail_map.get(sid, {})
        pending_count = sum(1 for e in graded_exps if student_details.get(e.id, {}).get('submitted_at') and e.id not in lab_graded)

        last_active = None
        for det in student_details.values():
            sub_at = det.get('submitted_at')
            if sub_at and (last_active is None or sub_at > last_active):
                last_active = sub_at

        if subject_percent is None:
            risk_level = 'unassessed' if assessed_count == 0 else 'watch'
        elif subject_percent < 45:
            risk_level = 'critical'
        elif subject_percent < 60:
            risk_level = 'high'
        elif subject_percent < 75:
            risk_level = 'watch'
        else:
            risk_level = 'ok'

        att_bucket = att_by_student.get(sid)
        attendance_pct = (
            round((att_bucket['present'] / att_bucket['total']) * 100.0, 1)
            if att_bucket and att_bucket['total'] > 0
            else None
        )

        students_out.append({
            'student_id': sid,
            'full_name': u.full_name if u else sid,
            'email': getattr(u, 'email', None) if u else None,
            'roll_number': getattr(u, 'roll_number', None) if u else None,
            'experiment_scores': exp_scores,
            'experiment_details': student_details,
            'subject_score': round(rollup, 2),
            'points_earned': round(rollup, 2),
            'points_allocated': round(total_weightage, 2),
            'assessed_weightage': round(assessed_weightage, 2),
            'assessed_percent': assessed_percent,
            'subject_percent': subject_percent,
            'assessed_count': assessed_count,
            'assessment_count': assessed_total,
            'pending_count': pending_count,
            'risk_level': risk_level,
            'attendance_pct': attendance_pct,
            'last_active': last_active,
        })

    students_out.sort(key=lambda x: (x['full_name'] or '').lower())

    # Per-assessment class statistics — computed here so every column header can
    # show a real class average / graded count instead of a placeholder.
    def _pct(value, scale):
        return (value / (scale or 100)) * 100.0

    lab_stats = {}
    for e in exps:
        vals = [
            _pct(float(s['experiment_scores'][e.id]), 100.0)
            for s in students_out
            if s['experiment_scores'].get(e.id) is not None
        ]
        lab_stats[e.id] = {
            'graded_count': len(vals),
            'class_average_percent': round(sum(vals) / len(vals), 1) if vals else None,
            'submitted_count': sum(
                1 for s in students_out if s['experiment_details'].get(e.id, {}).get('submitted_at')
            ),
        }

    exam_stats = {}
    for x in standalone_exams:
        vals = [
            _pct(float(s['experiment_scores'][x.id]), 100)
            for s in students_out
            if s['experiment_scores'].get(x.id) is not None
        ]
        exam_stats[x.id] = {
            'graded_count': len(vals),
            'submitted_count': exam_submitted_counts.get(x.id, 0),
            'class_average_percent': round(sum(vals) / len(vals), 1) if vals else None,
        }

    out_items = [
        {
            'id': e.id,
            'exp_number': e.exp_number,
            'title': e.title,
            'delivery_mode': getattr(e, 'delivery_mode', 'lab') or 'lab',
            'weightage': e.weightage,
            'grade_scale': e.grade_scale,
            'is_published': bool(getattr(e, 'is_published', False)),
            'graded_count': lab_stats[e.id]['graded_count'],
            'submitted_count': lab_stats[e.id]['submitted_count'],
            'class_average_percent': lab_stats[e.id]['class_average_percent'],
            'rubric': {
                'test_cases': e.rubric_test_cases or 0,
                'lab_report': e.rubric_lab_report or 0,
                'code_quality': e.rubric_code_quality or 0,
                'viva': e.rubric_viva or 0,
                'quiz': e.rubric_quiz or 0,
            },
        }
        for e in exps
    ]
    for idx, x in enumerate(standalone_exams, 1):
        out_items.append({
            'id': x.id,
            'exp_number': len(exps) + idx,
            'title': x.title,
            'delivery_mode': 'exam',
            'weightage': round((x.grade_weight or 0.0) * total_marks, 2),
            'grade_scale': 100,
            'is_published': True,
            'graded_count': exam_stats[x.id]['graded_count'],
            'submitted_count': exam_stats[x.id]['submitted_count'],
            'class_average_percent': exam_stats[x.id]['class_average_percent'],
        })

    # Global aggregate stats — None (not a fake number) when nothing is graded yet
    valid_scores = [s['subject_percent'] for s in students_out if s['subject_percent'] is not None]
    class_average = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else None
    median_score = round(statistics.median(valid_scores), 1) if valid_scores else None
    pass_rate = round((sum(1 for sc in valid_scores if sc >= 50) / len(valid_scores)) * 100, 1) if valid_scores else None
    top_performers = sum(1 for sc in valid_scores if sc >= 90)
    at_risk = sum(1 for s in students_out if s.get('risk_level') in ('critical', 'high'))

    dist = {
        '0-40': sum(1 for sc in valid_scores if sc < 40),
        '40-60': sum(1 for sc in valid_scores if 40 <= sc < 60),
        '60-75': sum(1 for sc in valid_scores if 60 <= sc < 75),
        '75-90': sum(1 for sc in valid_scores if 75 <= sc < 90),
        '90-100': sum(1 for sc in valid_scores if sc >= 90),
    }

    total_submissions = sum(max(e['submitted_count'], e['graded_count']) for e in out_items)
    graded_submissions = sum(e['graded_count'] for e in out_items)
    pending_submissions = max(0, total_submissions - graded_submissions)
    total_enrolled = len(students_out)
    total_expected = total_enrolled * (len(graded_exps) + len(standalone_exams))
    not_submitted = max(0, total_expected - total_submissions)

    # Recent activities
    exp_by_id = {e.id: e for e in exps}
    recent_events = []
    for att in latest_attempts[:10]:
        u = users.get(att.student_id)
        exp = exp_by_id.get(att.experiment_id)
        recent_events.append({
            'id': str(att.id),
            'type': 'submission',
            'student_name': u.full_name if u else 'Student',
            'action': f'submitted Lab {exp.exp_number} - {exp.title}' if exp else 'submitted experiment',
            'timestamp': att.submitted_at.isoformat() if att.submitted_at else None,
        })
    recent_grades = sorted(
        all_grade_objs,
        key=lambda g_obj: g_obj.graded_at or g_obj.created_at or datetime.min,
        reverse=True,
    )[:10]
    for g_obj in recent_grades:
        u = users.get(g_obj.student_id)
        exp = exp_by_id.get(g_obj.experiment_id)
        ts = g_obj.graded_at or g_obj.created_at
        recent_events.append({
            'id': str(g_obj.id),
            'type': 'graded',
            'student_name': u.full_name if u else 'Instructor',
            'action': f'graded Lab {exp.exp_number} - {exp.title}' if exp else 'graded experiment',
            'timestamp': ts.isoformat() if ts else None,
        })
    recent_events.sort(key=lambda x: x['timestamp'] or '', reverse=True)

    flag_count = (
        PlagiarismFlag.query.filter(
            PlagiarismFlag.experiment_id.in_(exp_ids),
            or_(
                PlagiarismFlag.student_a_id.in_(enrolled_student_ids),
                PlagiarismFlag.student_b_id.in_(enrolled_student_ids),
            ),
        ).count()
        if (exp_ids and enrolled_student_ids)
        else 0
    )

    return jsonify({
        'subject': {
            'id': subject.id,
            'name': subject.name,
            'code': subject.code,
            'total_marks': total_marks,
            'total_weightage': round(total_weightage, 2),
            'published_weightage': round(published_weightage + exam_weightage_sum, 2),
            'draft_weightage': round(draft_weightage, 2),
            'planned_total_weightage': round(planned_total_weightage, 2),
            'published_count': len(graded_exps) + len(standalone_exams),
            'draft_count': len(exps) - len(graded_exps),
            'total_assessments': len(exps) + len(standalone_exams),
            'unallocated_marks': round(max(0.0, total_marks - total_weightage), 2),
            'over_allocation': total_weightage > total_marks,
        },
        'stats': {
            'class_average': class_average,
            'median_score': median_score,
            'pass_rate': pass_rate,
            'top_performers_count': top_performers,
            'at_risk_count': at_risk,
            'distribution': dist,
            'total_submissions': total_submissions,
            'graded_submissions': graded_submissions,
            'pending_submissions': pending_submissions,
            'not_submitted_count': not_submitted,
            'total_enrolled': total_enrolled,
            'assessed_student_count': len(valid_scores),
            'flag_count': flag_count,
        },
        'recent_activity': recent_events[:8],
        'experiments': out_items,
        'students': students_out,
    }), 200


# ── Grading ────────────────────────────────────────────────────────────────────

@instructor_bp.route('/submissions/<experiment_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_submissions(experiment_id):
    """Rich final submissions + rubric + grade breakdown for one experiment."""
    exp = _require_instructor_experiment(experiment_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404
    section_id_filter = request.args.get('section_id')
    year_id_filter = request.args.get('year_id') or request.args.get('academic_year_id')
    batch_id_filter = request.args.get('batch_id')
    include_unsubmitted = request.args.get('include_unsubmitted', 'true').lower() != 'false'

    enrolled_filter_ids = None
    if section_id_filter and section_id_filter != 'all':
        from app.models.academic import Section as _SecCheck
        sec_ok = _SecCheck.query.filter_by(id=section_id_filter, institution_id=g.institution_id).first()
        if not sec_ok:
            return jsonify({'error': 'Section not found'}), 404
        if exp and exp.subject_id:
            ss_q = _instructor_ss_query() if g.role == 'instructor' else SectionSubject.query.filter_by(institution_id=g.institution_id)
            if not ss_q.filter(
                SectionSubject.section_id == section_id_filter,
                SectionSubject.subject_id == exp.subject_id,
            ).first():
                return jsonify({'error': 'Section not assigned to you for this subject'}), 403
        enrolled_filter_ids = {
            r[0] for r in db.session.query(SectionStudent.student_id)
            .filter(SectionStudent.section_id == section_id_filter).all()
        }
    elif exp and exp.subject_id:
        ss_q = _instructor_ss_query() if g.role == 'instructor' else SectionSubject.query.filter_by(institution_id=g.institution_id)
        sec_ids = [ss.section_id for ss in ss_q.filter(SectionSubject.subject_id == exp.subject_id).all()]
        if sec_ids and ((year_id_filter and year_id_filter != 'all') or (batch_id_filter and batch_id_filter != 'all')):
            sec_q = Section.query.filter(
                Section.id.in_(sec_ids),
                Section.institution_id == g.institution_id,
            )
            if batch_id_filter and batch_id_filter != 'all':
                sec_q = sec_q.filter(Section.batch_id == batch_id_filter)
            if year_id_filter and year_id_filter != 'all':
                sec_q = sec_q.join(Batch, Batch.id == Section.batch_id).filter(Batch.year_id == year_id_filter)
            sec_ids = [s.id for s in sec_q.all()]
        enrolled_filter_ids = {
            r[0] for r in db.session.query(SectionStudent.student_id)
            .filter(SectionStudent.section_id.in_(sec_ids)).all()
        } if sec_ids else set()

    restrict_to_enrolled = enrolled_filter_ids is not None and (
        (section_id_filter and section_id_filter != 'all')
        or (year_id_filter and year_id_filter != 'all')
        or (batch_id_filter and batch_id_filter != 'all')
        or g.role == 'instructor'
    )

    if restrict_to_enrolled and not enrolled_filter_ids:
        submissions = []
    else:
        base = CodeAttempt.query.filter_by(
            experiment_id=experiment_id, is_final_submission=True
        )
        if restrict_to_enrolled:
            base = base.filter(CodeAttempt.student_id.in_(enrolled_filter_ids))
        submissions = base.order_by(CodeAttempt.submitted_at.desc()).all()

    # Keep latest final submission per student
    latest_by_student = {}
    for s in submissions:
        if restrict_to_enrolled and s.student_id not in enrolled_filter_ids:
            continue
        if s.student_id not in latest_by_student:
            latest_by_student[s.student_id] = s

    # Load all Grade rows for this experiment
    if restrict_to_enrolled and not enrolled_filter_ids:
        all_grades = []
    else:
        grades_q = Grade.query.filter_by(experiment_id=experiment_id)
        if restrict_to_enrolled:
            grades_q = grades_q.filter(Grade.student_id.in_(enrolled_filter_ids))
        all_grades = grades_q.all()
    grade_by_student = {}
    for g_row in all_grades:
        if restrict_to_enrolled and g_row.student_id not in enrolled_filter_ids:
            continue
        grade_by_student[g_row.student_id] = g_row

    # Load all ContentModule + ContentProgress rows for this experiment
    exp_modules = {m.id: m for m in ContentModule.query.filter_by(experiment_id=experiment_id).all()}
    if exp_modules and not (restrict_to_enrolled and not enrolled_filter_ids):
        cp_q = ContentProgress.query.filter(
            ContentProgress.module_id.in_(list(exp_modules.keys()))
        )
        if restrict_to_enrolled:
            cp_q = cp_q.filter(ContentProgress.student_id.in_(enrolled_filter_ids))
        cp_rows = cp_q.all()
    else:
        cp_rows = []
    cp_by_student = {}
    for cp in cp_rows:
        if restrict_to_enrolled and cp.student_id not in enrolled_filter_ids:
            continue
        mod = exp_modules.get(cp.module_id)
        cp_by_student.setdefault(cp.student_id, []).append({
            'module_id': cp.module_id,
            'module_type': mod.module_type if mod else 'module',
            'module_title': (mod.content_data or {}).get('title') or (mod.module_type.upper() if mod else 'Module'),
            'completed': cp.completed,
            'score': cp.score,
            'completed_at': cp.completed_at.isoformat() if cp.completed_at else None,
        })

    all_sids = set(latest_by_student.keys()) | set(grade_by_student.keys()) | set(cp_by_student.keys())
    if include_unsubmitted and enrolled_filter_ids:
        all_sids |= set(enrolled_filter_ids)

    users = {u.id: u for u in User.query.filter(User.id.in_(list(all_sids))).all()} if all_sids else {}

    # Query all attempts and hints for timeline statistics
    from app.models.grading import HintLog
    if restrict_to_enrolled and not enrolled_filter_ids:
        all_student_attempts = []
    else:
        att_stats_q = CodeAttempt.query.filter_by(experiment_id=experiment_id)
        if restrict_to_enrolled:
            att_stats_q = att_stats_q.filter(CodeAttempt.student_id.in_(enrolled_filter_ids))
        all_student_attempts = att_stats_q.order_by(CodeAttempt.submitted_at.asc()).all()
    attempts_stats = {}
    for a in all_student_attempts:
        stats = attempts_stats.setdefault(a.student_id, {'total_runs': 0, 'first_run_at': None, 'last_run_at': None})
        stats['total_runs'] += 1
        if a.submitted_at:
            iso = a.submitted_at.isoformat()
            if stats['first_run_at'] is None:
                stats['first_run_at'] = iso
            stats['last_run_at'] = iso

    if restrict_to_enrolled and not enrolled_filter_ids:
        hint_counts = {}
    else:
        hint_q = db.session.query(
            HintLog.student_id, func.count(HintLog.id)
        ).filter(HintLog.experiment_id == experiment_id)
        if restrict_to_enrolled:
            hint_q = hint_q.filter(HintLog.student_id.in_(enrolled_filter_ids))
        hint_counts = {sid: cnt for sid, cnt in hint_q.group_by(HintLog.student_id).all()}

    # Batch-query plagiarism flags for this experiment
    plag_flags = PlagiarismFlag.query.filter_by(
        experiment_id=experiment_id, institution_id=g.institution_id
    ).all()
    plag_flag_counts = {}
    for pf in plag_flags:
        if pf.student_a_id:
            plag_flag_counts[pf.student_a_id] = plag_flag_counts.get(pf.student_a_id, 0) + 1
        if pf.student_b_id:
            plag_flag_counts[pf.student_b_id] = plag_flag_counts.get(pf.student_b_id, 0) + 1

    result = []
    for sid in all_sids:
        u = users.get(sid)
        att = latest_by_student.get(sid)
        g_row = grade_by_student.get(sid)
        mods = cp_by_student.get(sid, [])
        stu_stats = attempts_stats.get(sid, {'total_runs': 0, 'first_run_at': None, 'last_run_at': None})

        if att:
            d = att.to_dict()
            files_dict = att.files if isinstance(att.files, dict) else {}
            code_text = "\n\n".join(
                f"// ── {fname} ──\n{fbody}" for fname, fbody in files_dict.items()
            ) if files_dict else ""
            sub_status = 'graded' if (g_row and g_row.final_grade is not None) else 'submitted'
        elif g_row or mods:
            d = {
                'id': f"grade-{g_row.id}" if g_row else f"cp-{sid}",
                'attempt_number': 1,
                'language': 'quiz/module',
                'files': {},
                'compile_status': 'graded' if g_row else 'completed',
                'stdout': None,
                'stderr': None,
                'compile_output': None,
                'test_cases_passed': None,
                'test_cases_total': None,
                'execution_time_ms': None,
                'loc': None,
                'cyclomatic_complexity': None,
                'quality_grade': None,
                'is_final_submission': True,
                'submitted_at': (
                    g_row.graded_at.isoformat() if (g_row and g_row.graded_at)
                    else (mods[0]['completed_at'] if mods else None)
                ),
            }
            code_text = ""
            sub_status = 'graded' if (g_row and g_row.final_grade is not None) else 'submitted'
        else:
            d = {
                'id': f"pending-{sid}",
                'attempt_number': 0,
                'language': '—',
                'files': {},
                'compile_status': 'not_submitted',
                'stdout': None,
                'stderr': None,
                'compile_output': None,
                'test_cases_passed': None,
                'test_cases_total': None,
                'execution_time_ms': None,
                'loc': None,
                'cyclomatic_complexity': None,
                'quality_grade': None,
                'is_final_submission': False,
                'submitted_at': None,
            }
            code_text = ""
            sub_status = 'not_submitted'

        d['student_id'] = sid
        d['session_id'] = (att.session_id if att else (g_row.session_id if g_row else None))
        d['full_name'] = u.full_name if u else 'Unknown'
        d['email'] = getattr(u, 'email', None) if u else None
        d['roll_number'] = u.roll_number if u else ''
        d['submission_status'] = sub_status
        d['code_text'] = code_text
        d['grade_id'] = g_row.id if g_row else None
        d['auto_grade'] = g_row.auto_grade if g_row else (
            round((att.test_cases_passed / att.test_cases_total) * 100, 1)
            if (att and att.test_cases_total) else None
        )
        d['manual_grade'] = g_row.manual_grade if g_row else None
        d['manual_feedback'] = g_row.manual_feedback if g_row else None
        d['viva_grade'] = g_row.viva_grade if g_row else None
        d['quiz_grade'] = g_row.quiz_grade if g_row else None
        d['code_quality_grade'] = g_row.code_quality_grade if g_row else None
        d['hint_deduction'] = g_row.hint_deduction if g_row else 0.0
        d['final_grade'] = g_row.final_grade if g_row else None
        d['graded_at'] = g_row.graded_at.isoformat() if (g_row and g_row.graded_at) else None
        d['is_locked'] = bool(g_row.is_locked) if g_row else False
        d['module_submissions'] = mods
        # Timeline metrics
        d['first_run_at'] = stu_stats['first_run_at']
        d['last_run_at'] = stu_stats['last_run_at'] or (att.submitted_at.isoformat() if att and att.submitted_at else None)
        d['total_runs'] = stu_stats['total_runs']
        d['total_hints'] = hint_counts.get(sid, 0)
        d['plagiarism_flag_count'] = plag_flag_counts.get(sid, 0)
        d['plagiarism_flagged'] = d['plagiarism_flag_count'] > 0
        d['opened_at'] = (
            att.submitted_at.isoformat() if att and att.submitted_at
            else (g_row.graded_at.isoformat() if g_row and g_row.graded_at else None)
        )
        result.append(d)

    # Sort: submitted/graded first by name, then not_submitted
    result.sort(key=lambda r: (1 if r.get('submission_status') == 'not_submitted' else 0, (r.get('full_name') or '').lower()))

    exp_meta = None
    if exp:
        tcs = TestCase.query.filter_by(experiment_id=exp.id).all()
        # Preserve intentional 0% rubric components; only use defaults when entire rubric is unset
        raw_sum = sum(int(v or 0) for v in (
            exp.rubric_test_cases, exp.rubric_lab_report,
            exp.rubric_code_quality, exp.rubric_viva, exp.rubric_quiz
        ))
        if raw_sum == 0:
            r_tc, r_lr, r_cq, r_vi, r_qz = 60, 20, 10, 10, 0
        else:
            r_tc = int(exp.rubric_test_cases or 0)
            r_lr = int(exp.rubric_lab_report or 0)
            r_cq = int(exp.rubric_code_quality or 0)
            r_vi = int(exp.rubric_viva or 0)
            r_qz = int(exp.rubric_quiz or 0)

        exp_meta = {
            'id': exp.id,
            'title': exp.title,
            'exp_number': exp.exp_number,
            'aim': exp.aim,
            'weightage': exp.weightage or 100,
            'grade_scale': exp.grade_scale or 100,
            'rubric': {
                'test_cases': r_tc,
                'lab_report': r_lr,
                'code_quality': r_cq,
                'viva': r_vi,
                'quiz': r_qz,
            },
            'test_cases': [{
                'id': tc.id,
                'input_data': tc.input_data,
                'expected_output': tc.expected_output,
                'is_hidden': tc.is_hidden,
                'points': tc.points_weight,
            } for tc in tcs],
        }

    return jsonify({'submissions': result, 'experiment': exp_meta}), 200


@instructor_bp.route('/grades', methods=['POST'])
@require_role('instructor', 'institution_admin')
def save_grade():
    data = request.get_json() or {}
    student_id    = data.get('student_id')
    experiment_id = data.get('experiment_id')
    if not student_id or not experiment_id:
        return jsonify({'error': 'student_id and experiment_id are required.'}), 400

    _exp_check = _require_instructor_experiment(experiment_id)
    if not _exp_check:
        return jsonify({'error': 'Experiment not found.'}), 404
    _stu_check = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not _stu_check:
        return jsonify({'error': 'Student not found in your institution.'}), 404
    if g.role == 'instructor' and _exp_check.subject_id:
        from app.models.academic import SectionStudent as _SaveGradeSS
        _assigned_sec_ids = [
            ss.section_id for ss in _instructor_ss_query().filter(
                SectionSubject.subject_id == _exp_check.subject_id
            ).all()
        ]
        if not _assigned_sec_ids or not _SaveGradeSS.query.filter(
            _SaveGradeSS.student_id == student_id,
            _SaveGradeSS.section_id.in_(_assigned_sec_ids),
        ).first():
            return jsonify({'error': 'Student is not enrolled in any of your assigned sections for this subject.'}), 403
    _sess_id_check = data.get('session_id')
    if _sess_id_check:
        if not isinstance(_sess_id_check, str):
            return jsonify({'error': 'session_id must be a string.'}), 400
        _sess_obj = _require_instructor_session(_sess_id_check)
        if not _sess_obj or _sess_obj.experiment_id != experiment_id:
            return jsonify({'error': 'Session not found for this experiment.'}), 404

    # Per-component rubric entry: {test_cases|lab_report|code_quality|viva|quiz: 0-100}
    component_scores = data.get('components')
    if component_scores is not None and not isinstance(component_scores, dict):
        return jsonify({'error': 'components must be an object of {component: score}.'}), 400

    # Explicit "graded" ticks: {component: true/false}. An unticked component is
    # excluded from the mark instead of counting as zero.
    assessed = data.get('assessed')
    if assessed is not None and not isinstance(assessed, dict):
        return jsonify({'error': 'assessed must be an object of {component: true/false}.'}), 400

    manual_grade = data.get('manual_grade')
    if manual_grade is not None:
        import math as _math
        if isinstance(manual_grade, (dict, list)) or isinstance(manual_grade, bool):
            return jsonify({'error': 'manual_grade must be a single number between 0 and 100.'}), 400
        try:
            _mg_f = float(manual_grade)
        except (TypeError, ValueError):
            return jsonify({'error': 'manual_grade must be a single number between 0 and 100.'}), 400
        if not _math.isfinite(_mg_f) or _mg_f < 0 or _mg_f > 100:
            return jsonify({'error': 'manual_grade must be a single number between 0 and 100.'}), 400

    grade = Grade.query.filter_by(
        student_id=student_id, experiment_id=experiment_id
    ).first()

    # A viewed grade is locked against silent drift, but an instructor must be
    # able to correct a mark (the lock previously made any typo permanent).
    # Corrections require an explicit force flag and are recorded.
    if grade and grade.is_locked:
        if not data.get('force'):
            return jsonify({
                'error': 'Grade is locked because the student has already viewed it.',
                'hint': "Re-send with force=true to override; the student will see the corrected mark.",
                'is_locked': True,
            }), 409

    from app.services.grading_service import sync_student_experiment_grade
    prev_final = grade.final_grade if grade else None
    was_locked = bool(grade and grade.is_locked)
    try:
        grade = sync_student_experiment_grade(
            student_id=student_id,
            experiment_id=experiment_id,
            session_id=data.get('session_id'),
            manual_grade=manual_grade,
            manual_feedback=data.get('manual_feedback'),
            graded_by=g.user_id,
            component_scores=component_scores,
            assessed=assessed,
            force=bool(data.get('force')),
            commit=False,
        )
        if not grade:
            db.session.rollback()
            return jsonify({'error': 'No grade components or evidence provided.'}), 400
        write_audit(
            actor_id=g.user_id,
            institution_id=g.institution_id,
            action='grade.manual_override' if (was_locked and data.get('force')) else 'grade.manual_update',
            target_type='grade',
            target_id=grade.id,
            detail={
                'student_id': student_id,
                'experiment_id': experiment_id,
                'previous_final_grade': prev_final,
                'new_final_grade': grade.final_grade,
                'manual_grade': manual_grade,
                'force': bool(data.get('force')),
                'was_locked': was_locked,
            },
            commit=False,
            raise_on_error=True,
        )
        db.session.commit()
    except TypeError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception('Manual grade update failed atomically: %s', exc)
        return jsonify({'error': 'Failed to persist grade and audit record.'}), 500

    out = grade.to_dict()
    out['was_overridden'] = bool(data.get('force'))

    # Send the breakdown back so the screen can show "what made this mark".
    exp = Experiment.query.get(experiment_id)
    if exp:
        rubric = {
            'test_cases':   exp.rubric_test_cases if exp.rubric_test_cases is not None else 60,
            'lab_report':   exp.rubric_lab_report if exp.rubric_lab_report is not None else 20,
            'code_quality': exp.rubric_code_quality if exp.rubric_code_quality is not None else 10,
            'viva':         exp.rubric_viva if exp.rubric_viva is not None else 10,
            'quiz':         exp.rubric_quiz if exp.rubric_quiz is not None else 0,
        }
        scores = {
            'test_cases':   out.get('auto_grade'),
            'lab_report':   out.get('manual_grade'),
            'code_quality': out.get('code_quality_grade'),
            'viva':         out.get('viva_grade'),
            'quiz':         out.get('quiz_grade'),
        }
        out['rubric'] = rubric
        assessed_map = grade.assessed_map(rubric)
        weight_used = grade.assessed_weight(rubric)
        # Contributions are shown as "marks of the experiment's 100", computed on
        # the weight that was actually assessed. contribution_pct is the share of
        # the final mark so the instructor can see what moved it.
        # The final mark is renormalised over the graded weight, so each
        # component's contribution is "marks it adds to the stored final".
        graded_weighted = {}
        for key in rubric:
            if rubric[key] and assessed_map.get(key) and scores.get(key) is not None:
                graded_weighted[key] = scores[key] * rubric[key]
        total_weighted = sum(graded_weighted.values())

        out['breakdown'] = {}
        for key in rubric:
            weight = rubric[key]
            score = scores.get(key)
            graded = bool(weight) and bool(assessed_map.get(key)) and score is not None
            out['breakdown'][key] = {
                'weight': weight,
                'score': score,
                'assessed': bool(weight) and bool(assessed_map.get(key)),
                # marks this component adds to the stored final mark
                'contribution': (round(graded_weighted[key] / weight_used, 2)
                                 if graded and weight_used else 0.0),
                # % of the final mark this component is responsible for
                'contribution_pct': (round(100.0 * graded_weighted[key] / total_weighted, 1)
                                     if graded and total_weighted else 0.0),
                'used': graded,
            }
        out['assessed_weight'] = weight_used
        out['provisional'] = weight_used < 100

    return jsonify({'grade': out}), 200


@instructor_bp.route('/grades/<grade_id>/inline-comment', methods=['POST'])
@require_role('instructor', 'institution_admin')
def add_inline_comment(grade_id):
    grade = Grade.query.get_or_404(grade_id)
    exp_check = Experiment.query.filter_by(id=grade.experiment_id, institution_id=g.institution_id).first()
    if not exp_check:
        return jsonify({'error': 'Access denied'}), 403
    if g.role != 'institution_admin':
        if exp_check.instructor_id != g.user_id:
            assigned = SectionSubject.query.filter(
                SectionSubject.institution_id == g.institution_id,
                SectionSubject.subject_id == exp_check.subject_id,
                or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
            ).first() if exp_check.subject_id else None
            if not assigned:
                return jsonify({'error': 'Access denied: not assigned to this experiment.'}), 403
        allowed_sids = _instructor_assigned_student_ids(exp_check.subject_id)
        if grade.student_id not in allowed_sids:
            return jsonify({'error': 'Access denied: student not in your assigned sections.'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_line = data.get('line_number')
    raw_comment = data.get('comment')
    if raw_line is None or isinstance(raw_line, bool) or not isinstance(raw_comment, str) or not raw_comment.strip():
        return jsonify({'error': 'line_number and comment are required'}), 400
    try:
        line_num = int(raw_line)
    except (TypeError, ValueError):
        return jsonify({'error': 'line_number must be an integer'}), 400
    raw_fn = data.get('file_name', 'main')
    file_name = raw_fn.strip() if isinstance(raw_fn, str) and raw_fn.strip() else 'main'
    comment = InlineComment(
        grade_id=grade_id,
        file_name=file_name,
        line_number=line_num,
        comment=raw_comment.strip(),
    )
    db.session.add(comment)
    db.session.commit()
    return jsonify({'id': comment.id}), 201


# ── Code Replay ────────────────────────────────────────────────────────────────

@instructor_bp.route('/replay/<student_id>/<experiment_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def code_replay(student_id, experiment_id):
    """Get all code versions for replay"""
    exp = _require_instructor_experiment(experiment_id)
    if not exp:
        return jsonify({'error': 'Access denied: experiment not found or not assigned to you.'}), 403
    User.query.filter_by(id=student_id, institution_id=g.institution_id).first_or_404()
    if g.role != 'institution_admin':
        allowed_sids = _instructor_assigned_student_ids(exp.subject_id)
        if student_id not in allowed_sids:
            return jsonify({'error': 'Access denied: student not in your assigned sections.'}), 403
    versions = CodeVersion.query.filter_by(
        student_id=student_id, experiment_id=experiment_id
    ).order_by(CodeVersion.version_number).all()

    return jsonify({'versions': [{
        'version_number': v.version_number,
        'files': v.files,
        'save_type': v.save_type,
        'saved_at': v.saved_at.isoformat() if v.saved_at else None,
    } for v in versions]}), 200


# ── Plagiarism Flags ───────────────────────────────────────────────────────────

def _instructor_plagiarism_scope():
    my_ss_ids = [s.id for s in _instructor_ss_query().all()]
    my_sess_ids = (
        [s.id for s in LabSession.query.filter(
            LabSession.institution_id == g.institution_id,
            LabSession.section_subject_id.in_(my_ss_ids),
        ).all()]
        if my_ss_ids else []
    )
    my_exp_ids = [
        e.id for e in Experiment.query.filter_by(
            institution_id=g.institution_id, instructor_id=g.user_id
        ).all()
    ]
    return set(my_ss_ids), set(my_sess_ids), set(my_exp_ids)


@instructor_bp.route('/plagiarism-flags', methods=['GET'])
@require_role('instructor', 'institution_admin')
def plagiarism_flags():
    exp_id = request.args.get('experiment_id')
    query = PlagiarismFlag.query.filter_by(institution_id=g.institution_id)
    if g.role != 'institution_admin':
        _, my_sess_ids, my_exp_ids = _instructor_plagiarism_scope()
        allowed_sids = _instructor_assigned_student_ids()
        if not my_sess_ids and not (my_exp_ids and allowed_sids):
            return jsonify({'flags': []}), 200
        conds = []
        if my_sess_ids:
            conds.append(PlagiarismFlag.session_id.in_(my_sess_ids))
        if my_exp_ids and allowed_sids:
            conds.append(
                db.and_(
                    PlagiarismFlag.experiment_id.in_(my_exp_ids),
                    or_(
                        PlagiarismFlag.student_a_id.in_(list(allowed_sids)),
                        PlagiarismFlag.student_b_id.in_(list(allowed_sids)),
                    ),
                )
            )
        query = query.filter(or_(*conds))
    if exp_id:
        query = query.filter_by(experiment_id=exp_id)
    status_param = (request.args.get('status') or '').strip().lower()
    if status_param == 'all':
        flags = query.all()
    elif status_param in ('pending', 'cleared', 'actioned'):
        flags = query.filter_by(status=status_param).all()
    elif status_param == 'under_review':
        flags = query.filter_by(status='pending').all()
    elif status_param == 'reviewed':
        flags = query.filter(PlagiarismFlag.status.in_(['cleared', 'actioned'])).all()
    else:
        flags = query.all()

    # Enrich with names + experiment title so the Integrity view can render
    # real rows instead of placeholders.
    user_ids, exp_ids = set(), set()
    for f in flags:
        user_ids.update((f.student_a_id, f.student_b_id))
        if f.experiment_id:
            exp_ids.add(f.experiment_id)
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    exps  = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}

    out = []
    for f in flags:
        d = f.to_dict()
        ua, ub = users.get(f.student_a_id), users.get(f.student_b_id)
        exp = exps.get(f.experiment_id)
        d['student_a_name'] = ua.full_name if ua else 'Unknown'
        d['student_a_roll'] = ua.roll_number if ua else ''
        d['student_b_name'] = ub.full_name if ub else 'Unknown'
        d['experiment_title'] = exp.title if exp else 'Unknown'
        out.append(d)
    return jsonify({'flags': out}), 200


@instructor_bp.route('/plagiarism-flags/<flag_id>', methods=['PATCH'])
@require_role('instructor', 'institution_admin')
def review_flag(flag_id):
    flag = PlagiarismFlag.query.filter_by(
        id=flag_id, institution_id=g.institution_id
    ).first_or_404()
    if g.role != 'institution_admin':
        _, my_sess_ids, my_exp_ids = _instructor_plagiarism_scope()
        allowed_sids = _instructor_assigned_student_ids()
        in_session = flag.session_id in my_sess_ids
        in_exp_section = (
            flag.experiment_id in my_exp_ids
            and (flag.student_a_id in allowed_sids or flag.student_b_id in allowed_sids)
        )
        if not in_session and not in_exp_section:
            return jsonify({'error': 'You are not assigned to this plagiarism flag.'}), 403
    data = request.get_json(silent=True) or {}
    status = data.get('status')
    if status not in ('cleared', 'actioned'):
        return jsonify({'error': "status must be 'cleared' or 'actioned'."}), 400
    flag.status       = status
    flag.review_notes = data.get('review_notes')
    flag.reviewed_by  = g.user_id
    flag.reviewed_at  = datetime.utcnow()
    db.session.commit()
    return jsonify({'flag': flag.to_dict()}), 200


@instructor_bp.route('/sessions/<session_id>/plagiarism', methods=['GET'])
@require_role('instructor', 'institution_admin')
def session_plagiarism(session_id):
    """
    View plagiarism flags for a specific session.
    Returns all flags (pending, cleared, actioned) with student names + similarity %.
    """
    sess = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first_or_404()
    if g.role != 'institution_admin':
        my_ss_ids, _, _ = _instructor_plagiarism_scope()
        if sess.section_subject_id not in my_ss_ids:
            return jsonify({'error': 'That session is not assigned to you.'}), 403
    flags = PlagiarismFlag.query.filter_by(
        session_id=session_id, institution_id=g.institution_id
    ).order_by(PlagiarismFlag.similarity_pct.desc()).limit(200).all()

    # Batch user + experiment lookups (perf pass: was 3 queries per flag)
    user_ids = set()
    exp_ids = set()
    for f in flags:
        user_ids.add(f.student_a_id)
        user_ids.add(f.student_b_id)
        if f.experiment_id:
            exp_ids.add(f.experiment_id)
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    exps  = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}

    result = []
    for f in flags:
        student_a = users.get(f.student_a_id)
        student_b = users.get(f.student_b_id)
        exp       = exps.get(f.experiment_id)
        result.append({
            'id':             f.id,
            'student_a':      {'id': f.student_a_id, 'name': student_a.full_name if student_a else 'Unknown'},
            'student_b':      {'id': f.student_b_id, 'name': student_b.full_name if student_b else 'Unknown'},
            'experiment':     {'id': f.experiment_id, 'title': exp.title if exp else 'Unknown'},
            'similarity_pct': f.similarity_pct,
            'status':         f.status,
            'detected_at':    f.detected_at.isoformat() if f.detected_at else None,
            'reviewed_by':    f.reviewed_by,
            'reviewed_at':    f.reviewed_at.isoformat() if f.reviewed_at else None,
            'review_notes':   f.review_notes,
        })

    return jsonify({
        'session_id': session_id,
        'total_flags': len(result),
        'pending': sum(1 for r in result if r['status'] == 'pending'),
        'flags': result,
    }), 200


# ── Analytics ─────────────────────────────────────────────────────────────────

@instructor_bp.route('/analytics/section/<section_subject_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def section_analytics(section_subject_id):
    """Holistic ranking for all students in a section-subject"""
    ss = SectionSubject.query.filter_by(
        id=section_subject_id, institution_id=g.institution_id
    ).first()
    if not ss:
        return jsonify({'error': 'Section subject not found.'}), 404
    if g.role != 'institution_admin' and ss.instructor_id != g.user_id and ss.co_instructor_id != g.user_id:
        return jsonify({'error': 'Access denied: not assigned to this section.'}), 403
    rankings = StudentRanking.query.filter_by(
        section_subject_id=section_subject_id
    ).order_by(StudentRanking.rank_position).all()

    # One batch user lookup — the old loop ran User.query.get() per ranking row.
    users = {
        u.id: u for u in User.query.filter(
            User.id.in_({r.student_id for r in rankings})).all()
    } if rankings else {}

    result = []
    for r in rankings:
        d = r.to_dict()
        d['student_id'] = r.student_id
        u = users.get(r.student_id)
        d['full_name'] = u.full_name if u else 'Unknown'
        d['roll_number'] = u.roll_number if u else ''
        result.append(d)
    return jsonify({'rankings': result}), 200


@instructor_bp.route('/analytics/student/<student_id>/mastery', methods=['GET'])
@require_role('instructor', 'institution_admin')
def student_mastery(student_id):
    student = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not student:
        return jsonify({'error': 'Student not found.'}), 404
    if g.role != 'institution_admin':
        my_sec_ids = [s.section_id for s in _instructor_ss_query().all() if s.section_id]
        enrolled = (
            SectionStudent.query.filter(
                SectionStudent.student_id == student_id,
                SectionStudent.section_id.in_(my_sec_ids),
            ).first()
            if my_sec_ids else None
        )
        if not enrolled:
            my_exp_ids = [
                e.id for e in Experiment.query.filter_by(
                    institution_id=g.institution_id, instructor_id=g.user_id
                ).all()
            ]
            has_grade = (
                Grade.query.filter(
                    Grade.student_id == student_id,
                    Grade.experiment_id.in_(my_exp_ids),
                ).first()
                if my_exp_ids else None
            )
            if not has_grade:
                return jsonify({'error': 'Access denied: student is not in your assigned sections.'}), 403
    masteries = ConceptMastery.query.filter_by(student_id=student_id).all()
    return jsonify({'mastery': [m.to_dict() for m in masteries]}), 200


# ── Session Feedback (anonymous) ────────────────────────────────────────────────

# ── Session Feedback (anonymous & detailed drill-down) ──────────────────────────

def _format_time_ago(dt):
    if not dt:
        return 'recently'
    diff = datetime.utcnow() - dt
    secs = max(0, int(diff.total_seconds()))
    if secs < 60:
        return 'just now'
    mins = secs // 60
    if mins < 60:
        return f'{mins}m ago' if mins > 1 else '1m ago'
    hours = mins // 60
    if hours < 24:
        return f'{hours} hours ago' if hours > 1 else '1 hour ago'
    days = hours // 24
    if days < 7:
        return f'{days} days ago' if days > 1 else '1 day ago'
    weeks = days // 7
    if weeks < 5:
        return f'{weeks} weeks ago' if weeks > 1 else '1 week ago'
    months = days // 30
    return f'{months} months ago' if months > 1 else '1 month ago'


@instructor_bp.route('/sessions/<session_id>/feedback', methods=['GET'])
@require_role('instructor', 'institution_admin')
def session_feedback(session_id):
    """Anonymous student feedback for a session + aggregate averages."""
    if not _require_instructor_session(session_id):
        return jsonify({'error': 'Session not found'}), 404

    rows = SessionFeedback.query.filter_by(
        session_id=session_id
    ).order_by(SessionFeedback.submitted_at.desc()).all()

    def avg(field):
        vals = [getattr(f, field) for f in rows if getattr(f, field) is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    return jsonify({
        'session_id': session_id,
        'total': len(rows),
        'averages': {
            'experiment_clarity':  avg('experiment_clarity'),
            'session_pacing':      avg('session_pacing'),
            'ai_hint_helpfulness': avg('ai_hint_helpfulness'),
            'overall_rating':      avg('overall_rating'),
        },
        'feedback': [{
            'id':                  f.id,
            'experiment_clarity':  f.experiment_clarity,
            'session_pacing':      f.session_pacing,
            'ai_hint_helpfulness': f.ai_hint_helpfulness,
            'overall_rating':      f.overall_rating,
            'comment':             f.comment,
            'helpful_count':       getattr(f, 'helpful_count', 0) or 0,
            'submitted_at':        f.submitted_at.isoformat() if f.submitted_at else None,
            'time_ago':            _format_time_ago(f.submitted_at),
        } for f in rows],
    }), 200


@instructor_bp.route('/sessions/<session_id>/feedback-details', methods=['GET'])
@require_role('instructor', 'institution_admin')
def session_feedback_details(session_id):
    """Comprehensive feedback analysis for a specific lab session with comparative metrics."""
    from app.models.academic import Batch, AcademicYear, Department
    session = _require_instructor_session(session_id)
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    exp = Experiment.query.get(session.experiment_id) if session.experiment_id else None
    ss = SectionSubject.query.get(session.section_subject_id) if session.section_subject_id else None
    subj = Subject.query.get(ss.subject_id) if (ss and ss.subject_id) else None
    sec = Section.query.get(ss.section_id) if (ss and ss.section_id) else None
    batch = Batch.query.get(sec.batch_id) if (sec and sec.batch_id) else None
    year = AcademicYear.query.get(batch.year_id) if (batch and batch.year_id) else None
    dept_id = (getattr(subj, 'department_id', None) if subj else None) or (getattr(batch, 'department_id', None) if batch else None)
    dept = Department.query.get(dept_id) if dept_id else None

    # Enrolled students count in this section (real count; no fake default)
    enrolled_count = SectionStudent.query.filter_by(section_id=sec.id).count() if sec else 0

    # Feedbacks for this session
    rows = SessionFeedback.query.filter_by(
        session_id=session_id
    ).order_by(SessionFeedback.submitted_at.desc()).all()

    total_resp = len(rows)
    def _avg(items, field):
        vals = [getattr(f, field) for f in items if getattr(f, field) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    # No feedback yet → None (the UI renders an em dash), never a fake score
    session_overall = _avg(rows, 'overall_rating')
    session_clarity = _avg(rows, 'experiment_clarity')
    session_pacing  = _avg(rows, 'session_pacing')
    session_ai      = _avg(rows, 'ai_hint_helpfulness')

    # Rating distribution 1 to 5
    dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for r in rows:
        ov = r.overall_rating
        if ov in dist:
            dist[ov] += 1
    dist_formatted = {}
    for star in range(1, 6):
        c = dist.get(star, 0)
        p = round((c / total_resp * 100)) if total_resp > 0 else 0
        dist_formatted[str(star)] = {'count': c, 'pct': p}

    # Comparative subject averages (scoped to instructor's assigned sections when role is instructor)
    all_subj_sessions = []
    if subj:
        _ss_q = SectionSubject.query.filter_by(institution_id=g.institution_id, subject_id=subj.id)
        if g.role == 'instructor':
            _ss_q = _ss_q.filter(or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ))
        all_subj_ss_ids = [s.id for s in _ss_q.all()]
        if all_subj_ss_ids:
            all_subj_sessions = LabSession.query.filter(
                LabSession.institution_id == g.institution_id,
                LabSession.section_subject_id.in_(all_subj_ss_ids)
            ).all()

    all_subj_sess_ids = [s.id for s in all_subj_sessions]
    if all_subj_sess_ids:
        subj_fb_rows = SessionFeedback.query.filter(
            SessionFeedback.institution_id == g.institution_id,
            SessionFeedback.session_id.in_(all_subj_sess_ids)
        ).all()
    else:
        subj_fb_rows = []

    subj_overall = _avg(subj_fb_rows, 'overall_rating')
    subj_clarity = _avg(subj_fb_rows, 'experiment_clarity')
    subj_pacing  = _avg(subj_fb_rows, 'session_pacing')
    subj_ai      = _avg(subj_fb_rows, 'ai_hint_helpfulness')

    rating_comparison = [
        {'metric': 'Overall', 'session': session_overall, 'subject_avg': subj_overall},
        {'metric': 'Clarity', 'session': session_clarity, 'subject_avg': subj_clarity},
        {'metric': 'Pacing',  'session': session_pacing,  'subject_avg': subj_pacing},
        {'metric': 'AI Help', 'session': session_ai,      'subject_avg': subj_ai},
    ]

    # Recent 5 sessions trend for this subject / section
    trend_sessions = []
    if ss:
        trend_sessions = LabSession.query.filter_by(
            institution_id=g.institution_id,
            section_subject_id=ss.id
        ).order_by(LabSession.scheduled_at.asc()).all()

    if len(trend_sessions) < 2 and all_subj_sessions:
        trend_sessions = sorted(all_subj_sessions, key=lambda x: x.scheduled_at or datetime.min)

    recent_5 = trend_sessions[-5:] if len(trend_sessions) >= 5 else trend_sessions
    recent_ids = [s_item.id for s_item in recent_5]
    recent_exp_ids = list({s_item.experiment_id for s_item in recent_5 if s_item.experiment_id})
    recent_fbs_by_session = {}
    if recent_ids:
        for _fb in SessionFeedback.query.filter(SessionFeedback.session_id.in_(recent_ids)).all():
            recent_fbs_by_session.setdefault(_fb.session_id, []).append(_fb)
    recent_exps_map = {
        _e.id: _e for _e in Experiment.query.filter(Experiment.id.in_(recent_exp_ids)).all()
    } if recent_exp_ids else {}
    recent_trend = []
    for s_item in recent_5:
        s_item_fbs = recent_fbs_by_session.get(s_item.id, [])
        s_exp = recent_exps_map.get(s_item.experiment_id) if s_item.experiment_id else None
        lbl = f"Lab {s_exp.exp_number}" if (s_exp and s_exp.exp_number) else (s_item.title[:12] if s_item.title else 'Session')
        recent_trend.append({
            'session_id': s_item.id,
            'label': lbl,
            'title': s_exp.title if s_exp else s_item.title,
            'overall': _avg(s_item_fbs, 'overall_rating'),
            'clarity': _avg(s_item_fbs, 'experiment_clarity'),
            'pacing': _avg(s_item_fbs, 'session_pacing'),
            'ai_help': _avg(s_item_fbs, 'ai_hint_helpfulness'),
            'is_current': s_item.id == session_id,
        })

    # Key insights calculation
    insights = []
    if session_overall is not None and subj_overall is not None:
        ov_diff = round(session_overall - subj_overall, 1)
        insights.append({
            'id': 'overall_vs_avg',
            'type': 'positive' if ov_diff >= 0 else 'warning',
            'title': 'Higher than subject average' if ov_diff >= 0 else 'Below subject average',
            'description': f'Overall rating is {abs(ov_diff):.1f} {"above" if ov_diff >= 0 else "below"} the subject average.',
            'icon': 'trending-up' if ov_diff >= 0 else 'trending-down',
        })
    if session_pacing is not None and subj_pacing is not None:
        pacing_diff = round(session_pacing - subj_pacing, 1)
        insights.append({
            'id': 'pacing_insight',
            'type': 'warning' if pacing_diff < 0 else 'positive',
            'title': 'Pacing needs attention' if pacing_diff < 0 else 'Pacing well balanced',
            'description': f'Session pacing is {abs(pacing_diff):.1f} {"below" if pacing_diff < 0 else "above"} the subject average.',
            'icon': 'clock',
        })
    if session_clarity is not None:
        insights.append({
            'id': 'clarity_insight',
            'type': 'info',
            'title': 'Good clarity' if session_clarity >= 4.0 else 'Clarity needs refinement',
            'description': f'Experiment clarity is {"strong" if session_clarity >= 4.0 else "moderate"} with {session_clarity:.1f}/5.',
            'icon': 'book-open',
        })
    if session_ai is not None:
        insights.append({
            'id': 'ai_insight',
            'type': 'purple',
            'title': 'Positive AI feedback' if session_ai >= 4.0 else 'AI assistance feedback',
            'description': f'AI hint helpfulness is well rated at {session_ai:.1f}/5.',
            'icon': 'bot',
        })

    # Feedback comments list & sentiment breakdown
    pos_count = sum(1 for r in rows if (r.overall_rating or 0) >= 4.5)
    neu_count = sum(1 for r in rows if 3.0 <= (r.overall_rating or 0) < 4.5)
    att_count = sum(1 for r in rows if (r.overall_rating or 0) < 3.0)

    feedback_items = [{
        'id': f.id,
        'comment': f.comment,
        'overall_rating': f.overall_rating,
        'experiment_clarity': f.experiment_clarity,
        'session_pacing': f.session_pacing,
        'ai_hint_helpfulness': f.ai_hint_helpfulness,
        'helpful_count': getattr(f, 'helpful_count', 0) or 0,
        'submitted_at': f.submitted_at.isoformat() if f.submitted_at else None,
        'time_ago': _format_time_ago(f.submitted_at),
    } for f in rows]

    # Attendance & test cases context — honest zeros, no fake defaults
    test_cases_count = TestCase.query.filter_by(experiment_id=exp.id).count() if exp else 0
    attendance_count = SessionAttendance.query.filter_by(session_id=session_id).count()
    turnout_pct = round((attendance_count / enrolled_count * 100)) if enrolled_count > 0 else 0

    sub_pct = round((total_resp / enrolled_count * 100)) if enrolled_count > 0 else 0

    # Formatted schedule
    sched_dt = session.scheduled_at or datetime.utcnow()
    formatted_date = sched_dt.strftime('%b %d, %Y')
    formatted_time = f"{sched_dt.strftime('%I:%M %p')} - {(sched_dt + timedelta(minutes=session.duration_minutes or 120)).strftime('%I:%M %p')}"

    def _calc_dist(field):
        d = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for r in rows:
            val = getattr(r, field)
            if val in d:
                d[val] += 1
        return {str(s): {'count': d[s], 'pct': round(d[s] / total_resp * 100) if total_resp > 0 else 0} for s in range(1, 6)}

    detailed_breakdowns = {
        'overall': _calc_dist('overall_rating'),
        'clarity': _calc_dist('experiment_clarity'),
        'pacing': _calc_dist('session_pacing'),
        'ai_helpfulness': _calc_dist('ai_hint_helpfulness'),
    }

    instructor_user = User.query.get(ss.instructor_id) if (ss and ss.instructor_id) else None
    instructor_name = instructor_user.full_name if instructor_user else session.title or 'Instructor'

    learning_objectives = []
    resources = []

    exp_desc = (
        (exp.aim + ' ' + (exp.theory or ''))
        if (exp and exp.aim and len(exp.aim) > 30)
        else ((exp.aim or '') if exp else (session.title or ''))
    )

    return jsonify({
        'session': {
            'id': session.id,
            'title': session.title or (f"Lab {exp.exp_number} — {exp.title}" if (exp and exp.exp_number and exp.title) else (exp.title if exp else 'Lab Session')),
            'experiment_id': exp.id if exp else None,
            'experiment_title': exp.title if exp else (session.title or ''),
            'topic': exp.title if exp else '',
            'exp_number': exp.exp_number if exp else None,
            'status': session.status or 'completed',
            'subject_name': subj.name if subj else '',
            'subject_code': subj.code if subj else '',
            'section_name': f"Section {sec.name}" if sec else '',
            'batch_name': batch.name if batch else '',
            'academic_year': year.year_label if year else '',
            'department_name': dept.name if dept else '',
            'scheduled_at': session.scheduled_at.isoformat() if session.scheduled_at else None,
            'formatted_date': formatted_date,
            'formatted_time': formatted_time,
            'duration_hours': f"{round((session.duration_minutes or 120) / 60)} hours",
            'duration_minutes': session.duration_minutes or 120,
            'students_enrolled': enrolled_count,
            'feedback_submitted': total_resp,
            'feedback_pct': sub_pct,
        },
        'kpis': {
            'overall_rating': session_overall,
            'experiment_clarity': session_clarity,
            'session_pacing': session_pacing,
            'ai_hint_helpfulness': session_ai,
            'total_responses': total_resp,
        },
        'rating_distribution': dist_formatted,
        'detailed_breakdowns': detailed_breakdowns,
        'rating_comparison': rating_comparison,
        'recent_sessions_trend': recent_trend,
        'key_insights': insights,
        'sentiment_breakdown': {
            'all': total_resp,
            'positive': pos_count,
            'neutral': neu_count,
            'needs_attention': att_count,
        },
        'feedback': feedback_items,
        'context': {
            'aim': exp.aim if exp else (session.title or ''),
            'theory': exp.theory if exp else '',
            'problem_statement': exp.problem_statement if exp else '',
            'difficulty_level': getattr(exp, 'difficulty_level', 2) or 2,
            'test_cases_count': test_cases_count,
            'attendance_turnout_pct': turnout_pct,
            'students_present': attendance_count,
            'instructor_name': instructor_name,
            'live_conductor_status': 'Available',
            'description': exp_desc,
            'learning_objectives': learning_objectives,
            'resources': resources,
        }
    }), 200


@instructor_bp.route('/feedback-overview', methods=['GET'])
@require_role('instructor', 'institution_admin')
def feedback_overview():
    """Hierarchical student feedback aggregation across Department, Academic Year, Batch, Section, Subject, and Session."""
    from app.models.academic import Batch, AcademicYear, Department

    assignments = _instructor_ss_query().all()

    if not assignments:
        return jsonify({
            'total': 0,
            'kpis': {'overall_rating': 0, 'experiment_clarity': 0, 'session_pacing': 0, 'ai_hint_helpfulness': 0, 'total_ratings': 0},
            'averages': {'overall_rating': None, 'experiment_clarity': None, 'session_pacing': None, 'ai_hint_helpfulness': None},
            'trends': [],
            'rating_distribution': {str(i): {'count': 0, 'pct': 0} for i in range(1, 6)},
            'coverage': {'completed_count': 0, 'completed_pct': 0, 'not_submitted_count': 0, 'not_submitted_pct': 0, 'total_enrolled': 0},
            'sessions_summary': [],
            'sentiment_breakdown': {'all': 0, 'positive': 0, 'neutral': 0, 'needs_attention': 0},
            'feedback': [],
        }), 200

    subject_ids = {ss.subject_id for ss in assignments if ss.subject_id}
    section_ids = {ss.section_id for ss in assignments if ss.section_id}
    subjects = {s.id: s for s in Subject.query.filter(Subject.id.in_(subject_ids)).all()} if subject_ids else {}
    sections = {s.id: s for s in Section.query.filter(Section.id.in_(section_ids)).all()} if section_ids else {}
    batch_ids = {s.batch_id for s in sections.values() if s.batch_id}
    batches = {b.id: b for b in Batch.query.filter(Batch.id.in_(batch_ids)).all()} if batch_ids else {}
    year_ids = {b.year_id for b in batches.values() if b.year_id}
    years = {y.id: y for y in AcademicYear.query.filter(AcademicYear.id.in_(year_ids)).all()} if year_ids else {}
    dept_ids = ({b.department_id for b in batches.values() if getattr(b, 'department_id', None)} |
                {s.department_id for s in subjects.values() if getattr(s, 'department_id', None)})
    departments = {d.id: d for d in Department.query.filter(Department.id.in_(dept_ids)).all()} if dept_ids else {}

    f_dept = request.args.get('department_id')
    f_year = request.args.get('academic_year')
    f_batch = request.args.get('batch_id')
    f_section = request.args.get('section_id')
    f_subject = request.args.get('subject_id')
    f_session = request.args.get('session_id')
    f_exp = request.args.get('experiment_id')
    f_date_range = request.args.get('date_range')

    matching_ss_ids = set()
    ss_meta = {}
    for ss in assignments:
        subj = subjects.get(ss.subject_id)
        sec = sections.get(ss.section_id)
        batch = batches.get(sec.batch_id) if sec else None
        year = years.get(batch.year_id) if batch else None
        dept_id = (getattr(subj, 'department_id', None) if subj else None) or (getattr(batch, 'department_id', None) if batch else None)
        dept = departments.get(dept_id) if dept_id else None
        year_label = year.year_label if year else 'Current Year'

        if f_dept and f_dept != 'all' and dept_id != f_dept and (dept.code if dept else '') != f_dept:
            continue
        if f_year and f_year != 'all' and year_label != f_year:
            continue
        if f_batch and f_batch != 'all' and (batch.id if batch else '') != f_batch:
            continue
        if f_section and f_section != 'all' and ss.section_id != f_section:
            continue
        if f_subject and f_subject != 'all' and ss.subject_id != f_subject:
            continue

        matching_ss_ids.add(ss.id)
        ss_meta[ss.id] = {
            'subject_id': ss.subject_id,
            'subject_name': subj.name if subj else 'Subject',
            'subject_code': subj.code if subj else '',
            'section_id': ss.section_id,
            'section_name': sec.name if sec else 'Section',
            'batch_id': batch.id if batch else None,
            'batch_name': batch.name if batch else 'General Batch',
            'academic_year': year_label,
            'department_id': dept_id,
            'department_name': dept.name if dept else 'General Department',
            'department_code': dept.code if dept else 'GEN',
        }

    if not matching_ss_ids:
        return jsonify({
            'total': 0,
            'kpis': {
                'overall_rating': None, 'overall_delta': None,
                'experiment_clarity': None, 'clarity_delta': None,
                'session_pacing': None, 'pacing_delta': None,
                'ai_hint_helpfulness': None, 'ai_delta': None,
                'total_ratings': 0,
            },
            'averages': {
                'overall_rating': None, 'experiment_clarity': None,
                'session_pacing': None, 'ai_hint_helpfulness': None,
            },
            'trends': [],
            'rating_distribution': {str(s): {'count': 0, 'pct': 0} for s in range(1, 6)},
            'coverage': {
                'completed_count': 0, 'completed_pct': 0,
                'not_submitted_count': 0, 'not_submitted_pct': 0,
                'total_enrolled': 0,
            },
            'sessions_summary': [],
            'sentiment_breakdown': {'all': 0, 'positive': 0, 'neutral': 0, 'needs_attention': 0},
            'feedback': [],
        }), 200

    sess_q = LabSession.query.filter(
        LabSession.institution_id == g.institution_id,
        LabSession.section_subject_id.in_(list(matching_ss_ids))
    )
    if f_session and f_session != 'all':
        sess_q = sess_q.filter(LabSession.id == f_session)
    if f_exp and f_exp != 'all':
        sess_q = sess_q.filter(LabSession.experiment_id == f_exp)
    f_session_type = (request.args.get('session_type') or '').strip().lower()
    if f_session_type and f_session_type != 'all' and hasattr(LabSession, 'session_type'):
        sess_q = sess_q.filter(func.lower(LabSession.session_type) == f_session_type)

    now = datetime.utcnow()
    if f_date_range == '30d':
        sess_q = sess_q.filter(LabSession.scheduled_at >= now - timedelta(days=30))
    elif f_date_range == '90d' or f_date_range == '3m':
        sess_q = sess_q.filter(LabSession.scheduled_at >= now - timedelta(days=90))
    elif f_date_range == '180d' or f_date_range == '6m':
        sess_q = sess_q.filter(LabSession.scheduled_at >= now - timedelta(days=180))

    sessions = sess_q.order_by(LabSession.scheduled_at.desc()).all()
    sess_by_id = {s.id: s for s in sessions}
    exp_ids = {s.experiment_id for s in sessions if s.experiment_id}
    exps = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(list(exp_ids))).all()} if exp_ids else {}

    fb_rows = []
    if sess_by_id:
        fb_rows = SessionFeedback.query.filter(
            SessionFeedback.institution_id == g.institution_id,
            SessionFeedback.session_id.in_(list(sess_by_id.keys()))
        ).order_by(SessionFeedback.submitted_at.desc()).all()

    def _avg(items, field):
        vals = [getattr(x, field) for x in items if getattr(x, field) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    fb_by_session = {}
    for fb in fb_rows:
        fb_by_session.setdefault(fb.session_id, []).append(fb)

    # Count enrolled students across matching sections (honest 0 when empty)
    matching_section_ids = {ss_meta[ssid]['section_id'] for ssid in matching_ss_ids if ssid in ss_meta and ss_meta[ssid]['section_id']}
    total_enrolled = SectionStudent.query.filter(SectionStudent.section_id.in_(list(matching_section_ids))).count() if matching_section_ids else 0

    # Pre-fetch section enrollment counts in one grouped query (eliminates N+1)
    sec_ids_for_summary = list({
        ss_meta.get(s.section_subject_id, {}).get('section_id')
        for s in sessions
        if ss_meta.get(s.section_subject_id, {}).get('section_id')
    })
    enrolled_by_sec = dict(
        db.session.query(SectionStudent.section_id, func.count(SectionStudent.student_id))
        .filter(SectionStudent.section_id.in_(sec_ids_for_summary))
        .group_by(SectionStudent.section_id)
        .all()
    ) if sec_ids_for_summary else {}

    # Session summaries
    sessions_summary = []
    for s in sessions:
        s_fbs = fb_by_session.get(s.id, [])
        exp = exps.get(s.experiment_id)
        meta = ss_meta.get(s.section_subject_id, {})
        sec_id = meta.get('section_id')
        enrolled_in_sec = enrolled_by_sec.get(sec_id, 0) if sec_id else 0

        fb_cnt = len(s_fbs)
        fb_pct = round((fb_cnt / enrolled_in_sec * 100)) if enrolled_in_sec > 0 else 0
        sched_dt = s.scheduled_at or datetime.utcnow()

        sessions_summary.append({
            'session_id': s.id,
            'session_date': sched_dt.strftime('%b %d, %Y'),
            'scheduled_at': s.scheduled_at.isoformat() if s.scheduled_at else None,
            'experiment_id': s.experiment_id,
            'experiment_title': f"Lab {exp.exp_number}" if (exp and exp.exp_number) else (exp.title if exp else (s.title or 'Lab Session')),
            'exp_number': exp.exp_number if exp else 1,
            'topic': exp.title.replace(f"Lab {exp.exp_number} - ", "") if (exp and exp.title) else (s.title or 'Topic'),
            'students_enrolled': enrolled_in_sec,
            'feedbacks_count': fb_cnt,
            'feedbacks_pct': fb_pct,
            'overall_rating': _avg(s_fbs, 'overall_rating'),
            'experiment_clarity': _avg(s_fbs, 'experiment_clarity'),
            'session_pacing': _avg(s_fbs, 'session_pacing'),
            'ai_hint_helpfulness': _avg(s_fbs, 'ai_hint_helpfulness'),
            'status': s.status or 'completed',
            **meta,
        })

    # Sort summary: default latest date
    sessions_summary = sorted(sessions_summary, key=lambda x: x['scheduled_at'] or '', reverse=True)

    # Rating distribution overall
    dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for f in fb_rows:
        ov = f.overall_rating
        if ov in dist:
            dist[ov] += 1
    total_fbs = len(fb_rows)
    dist_formatted = {}
    for star in range(1, 6):
        c = dist.get(star, 0)
        p = round((c / total_fbs * 100)) if total_fbs > 0 else 0
        dist_formatted[str(star)] = {'count': c, 'pct': p}

    # Coverage metrics — 0 (not a fake percentage) when nobody is enrolled
    comp_pct = round((total_fbs / total_enrolled * 100)) if total_enrolled > 0 else 0
    not_sub = max(0, total_enrolled - total_fbs)
    not_sub_pct = max(0, 100 - comp_pct)

    # Monthly trends (Feedback Trends line chart) — only months that actually
    # have feedback. Fabricating baseline points (or worse, random jitter) for
    # empty months presented invented ratings as real student sentiment.
    month_groups = {}
    for f in fb_rows:
        dt = f.submitted_at or datetime.utcnow()
        m_key = dt.strftime('%b')
        month_groups.setdefault(m_key, []).append(f)

    trends = []
    for m, items in month_groups.items():
        trends.append({
            'period': m,
            'overall': _avg(items, 'overall_rating'),
            'clarity': _avg(items, 'experiment_clarity'),
            'pacing': _avg(items, 'session_pacing'),
            'ai_help': _avg(items, 'ai_hint_helpfulness'),
        })
    # Chronological order, most recent last
    trends.sort(key=lambda t: datetime.strptime(t['period'], '%b'))

    # Sentiment breakdown
    pos_count = sum(1 for r in fb_rows if (r.overall_rating or 0) >= 4.5)
    neu_count = sum(1 for r in fb_rows if 3.0 <= (r.overall_rating or 0) < 4.5)
    att_count = sum(1 for r in fb_rows if (r.overall_rating or 0) < 3.0)

    # Feedback comments list
    feedback_list = []
    for f in fb_rows:
        s = sess_by_id.get(f.session_id)
        exp = exps.get(s.experiment_id) if s else None
        meta = ss_meta.get(s.section_subject_id, {}) if s else {}
        exp_title = f"Lab {exp.exp_number}" if (exp and exp.exp_number) else (exp.title if exp else 'Lab')
        topic = exp.title.replace(f"Lab {exp.exp_number} - ", "") if (exp and exp.title) else (s.title if s else 'General')
        feedback_list.append({
            'id': f.id,
            'session_id': f.session_id,
            'experiment_title': exp_title,
            'topic': topic,
            'experiment_clarity': f.experiment_clarity,
            'session_pacing': f.session_pacing,
            'ai_hint_helpfulness': f.ai_hint_helpfulness,
            'overall_rating': f.overall_rating,
            'comment': f.comment,
            'helpful_count': getattr(f, 'helpful_count', 0) or 0,
            'submitted_at': f.submitted_at.isoformat() if f.submitted_at else None,
            'time_ago': _format_time_ago(f.submitted_at),
            **meta,
        })

    # Honest KPIs — None and no fabricated deltas when no feedback exists yet
    kpis = {
        'overall_rating': _avg(fb_rows, 'overall_rating'),
        'overall_delta': None,
        'experiment_clarity': _avg(fb_rows, 'experiment_clarity'),
        'clarity_delta': None,
        'session_pacing': _avg(fb_rows, 'session_pacing'),
        'pacing_delta': None,
        'ai_hint_helpfulness': _avg(fb_rows, 'ai_hint_helpfulness'),
        'ai_delta': None,
        'total_ratings': total_fbs,
    }

    return jsonify({
        'total': total_fbs,
        'kpis': kpis,
        'averages': {
            'overall_rating': kpis['overall_rating'],
            'experiment_clarity': kpis['experiment_clarity'],
            'session_pacing': kpis['session_pacing'],
            'ai_hint_helpfulness': kpis['ai_hint_helpfulness'],
        },
        'trends': trends,
        'rating_distribution': dist_formatted,
        'coverage': {
            'completed_count': total_fbs,
            'completed_pct': comp_pct,
            'not_submitted_count': not_sub,
            'not_submitted_pct': not_sub_pct,
            'total_enrolled': total_enrolled,
        },
        'sessions_summary': sessions_summary,
        'sentiment_breakdown': {
            'all': total_fbs,
            'positive': pos_count,
            'neutral': neu_count,
            'needs_attention': att_count,
        },
        'feedback': feedback_list,
    }), 200


@instructor_bp.route('/feedback/<feedback_id>/upvote', methods=['POST'])
@require_role('instructor', 'institution_admin')
def upvote_feedback(feedback_id):
    """Toggle helpful upvote count for student feedback (persisted per-user dedup, scoped to assigned classes)."""
    from sqlalchemy.exc import IntegrityError
    from app.models.feedback import SessionFeedbackUpvote
    fb = SessionFeedback.query.join(
        LabSession, LabSession.id == SessionFeedback.session_id
    ).filter(
        SessionFeedback.id == feedback_id,
        LabSession.institution_id == g.institution_id,
    ).first()
    if not fb:
        return jsonify({'error': 'Feedback not found'}), 404

    if not _require_instructor_session(fb.session_id):
        return jsonify({'error': 'Forbidden'}), 403

    existing = SessionFeedbackUpvote.query.filter_by(
        feedback_id=fb.id, user_id=g.user_id
    ).first()
    if existing:
        db.session.delete(existing)
        SessionFeedback.query.filter_by(id=fb.id).update(
            {
                SessionFeedback.helpful_count: db.case(
                    (func.coalesce(SessionFeedback.helpful_count, 0) > 0, func.coalesce(SessionFeedback.helpful_count, 0) - 1),
                    else_=0,
                )
            },
            synchronize_session=False,
        )
        upvoted = False
    else:
        try:
            db.session.add(SessionFeedbackUpvote(feedback_id=fb.id, user_id=g.user_id))
            db.session.flush()
            SessionFeedback.query.filter_by(id=fb.id).update(
                {SessionFeedback.helpful_count: func.coalesce(SessionFeedback.helpful_count, 0) + 1},
                synchronize_session=False,
            )
            upvoted = True
        except IntegrityError:
            db.session.rollback()
            fb = SessionFeedback.query.get(feedback_id)
            if not fb:
                return jsonify({'error': 'Feedback not found'}), 404
            upvoted = True
    db.session.commit()
    db.session.refresh(fb)

    return jsonify({
        'id': fb.id,
        'helpful_count': fb.helpful_count,
        'upvoted': upvoted,
        'success': True
    }), 200




# ── Viva Review ────────────────────────────────────────────────────────────────

@instructor_bp.route('/vivas', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_vivas():
    """All viva sessions for this instructor's experiments, with student names."""
    status = request.args.get('status')
    exp_id = request.args.get('experiment_id')

    if g.role == 'institution_admin':
        my_exp_ids = [e.id for e in Experiment.query.filter_by(institution_id=g.institution_id).all()]
    else:
        assigned_subj_ids = {ss.subject_id for ss in _instructor_ss_query().all() if ss.subject_id}
        q_exp = Experiment.query.filter_by(institution_id=g.institution_id)
        if assigned_subj_ids:
            q_exp = q_exp.filter(or_(Experiment.instructor_id == g.user_id, Experiment.subject_id.in_(assigned_subj_ids)))
        else:
            q_exp = q_exp.filter(Experiment.instructor_id == g.user_id)
        my_exp_ids = [e.id for e in q_exp.all()]
    if not my_exp_ids:
        return jsonify({'vivas': []}), 200

    query = VivaSession.query.filter(VivaSession.experiment_id.in_(my_exp_ids))
    if g.role != 'institution_admin':
        allowed_sids = _instructor_assigned_student_ids()
        if not allowed_sids:
            return jsonify({'vivas': []}), 200
        query = query.filter(VivaSession.student_id.in_(list(allowed_sids)))
    if exp_id and exp_id in my_exp_ids:
        query = query.filter_by(experiment_id=exp_id)
    if status:
        query = query.filter_by(status=status)
    vivas = query.order_by(VivaSession.created_at.desc()).limit(200).all()

    student_ids = {v.student_id for v in vivas}
    students = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()} if student_ids else {}
    exps = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(my_exp_ids)).all()}

    result = []
    for v in vivas:
        u = students.get(v.student_id)
        exp = exps.get(v.experiment_id)
        result.append({
            'id':            v.id,
            'student_id':    v.student_id,
            'full_name':     u.full_name if u else 'Unknown',
            'roll_number':   u.roll_number if u else '',
            'experiment_id': v.experiment_id,
            'experiment':    exp.title if exp else 'Unknown',
            'total_score':   v.total_score,
            'status':        v.status,
            'question_count': len(v.questions) if v.questions else 0,
            'started_at':    v.started_at.isoformat() if v.started_at else None,
            'completed_at':  v.completed_at.isoformat() if v.completed_at else None,
        })
    return jsonify({'vivas': result}), 200


@instructor_bp.route('/vivas/<viva_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def viva_detail(viva_id):
    """Viva session with questions + each student answer and AI feedback."""
    viva = VivaSession.query.get_or_404(viva_id)
    exp = _require_instructor_experiment(viva.experiment_id)
    if not exp:
        return jsonify({'error': 'Not your experiment'}), 403
    if g.role != 'institution_admin':
        allowed_sids = _instructor_assigned_student_ids(exp.subject_id)
        if viva.student_id not in allowed_sids:
            return jsonify({'error': 'Access denied: student not in your assigned sections.'}), 403

    student = User.query.get(viva.student_id)
    answers = sorted(viva.answers.all(), key=lambda a: a.question_index)

    return jsonify({
        'viva': {
            'id':           viva.id,
            'student_id':   viva.student_id,
            'full_name':    student.full_name if student else 'Unknown',
            'experiment':   exp.title,
            'questions':    viva.questions,
            'total_score':  viva.total_score,
            'status':       viva.status,
            'completed_at': viva.completed_at.isoformat() if viva.completed_at else None,
        },
        'answers': [{
            'question_index': a.question_index,
            'question_text':  a.question_text,
            'answer_text':    a.answer_text,
            'score':          a.score,
            'ai_feedback':    a.ai_feedback,
            'submitted_at':   a.submitted_at.isoformat() if a.submitted_at else None,
        } for a in answers],
    }), 200


# ── Catch-Up Overview ──────────────────────────────────────────────────────────

@instructor_bp.route('/catchups', methods=['GET'])
@require_role('instructor', 'institution_admin')
def catchup_overview():
    """Catch-up attempts + catch-up-enabled sessions for this instructor."""
    # Sessions taught by this instructor (or all institution sessions for institution_admin)
    ss_ids = [ss.id for ss in SectionSubject.query.filter(
        SectionSubject.institution_id == g.institution_id,
        db.or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        ),
    ).all()]
    if not ss_ids and g.role == 'institution_admin':
        ss_ids = [ss.id for ss in SectionSubject.query.filter_by(
            institution_id=g.institution_id
        ).all()]
    if not ss_ids:
        return jsonify({'enabled_sessions': [], 'attempts': []}), 200

    sessions = LabSession.query.filter(
        LabSession.section_subject_id.in_(ss_ids)
    ).all()

    exp_ids = {s.experiment_id for s in sessions}
    exps = {e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}

    # Catch-up attempt counts per session — one GROUP BY (perf pass: the old
    # loop ran a COUNT per catch-up-enabled session).
    catchup_counts = {}
    if sessions:
        catchup_counts = dict(
            db.session.query(SessionAttendance.session_id,
                             func.count(SessionAttendance.student_id))
            .filter(
                SessionAttendance.session_id.in_([s.id for s in sessions]),
                SessionAttendance.is_catchup == True,  # noqa: E712
            )
            .group_by(SessionAttendance.session_id).all()
        )

    enabled_sessions = []
    for s in sessions:
        if not s.catchup_enabled:
            continue
        exp = exps.get(s.experiment_id)
        attempts = catchup_counts.get(s.id, 0)
        expired = bool(s.catchup_deadline and datetime.utcnow() > s.catchup_deadline)
        enabled_sessions.append({
            'session_id':       s.id,
            'experiment':       exp.title if exp else 'Unknown',
            'scheduled_at':     s.scheduled_at.isoformat() if s.scheduled_at else None,
            'catchup_deadline': s.catchup_deadline.isoformat() if s.catchup_deadline else None,
            'expired':          expired,
            'attempts':         attempts,
        })

    # Individual attempts
    session_ids = [s.id for s in sessions]
    attempts_q = SessionAttendance.query.filter(
        SessionAttendance.session_id.in_(session_ids),
        SessionAttendance.is_catchup == True  # noqa: E712
    ).all()
    student_ids = {a.student_id for a in attempts_q}
    students = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()} if student_ids else {}
    sess_by_id = {s.id: s for s in sessions}

    attempts = []
    for a in attempts_q:
        u = students.get(a.student_id)
        sess = sess_by_id.get(a.session_id)
        exp = exps.get(sess.experiment_id) if sess else None
        attempts.append({
            'student_id':    a.student_id,
            'full_name':     u.full_name if u else 'Unknown',
            'roll_number':   u.roll_number if u else '',
            'session_id':    a.session_id,
            'experiment':    exp.title if exp else 'Unknown',
            'status':        a.status,
            'started_at':    a.joined_at.isoformat() if a.joined_at else None,
        })

    return jsonify({'enabled_sessions': enabled_sessions, 'attempts': attempts}), 200


# ── Session creation conflict check (mirrors bulk-schedule rules) ────────────

@instructor_bp.route('/sessions/check-conflict', methods=['POST'])
@require_role('instructor', 'institution_admin')
def check_session_conflict():
    """
    Pre-flight clash check for the session-creation wizard (Step 4).
    Body: {section_subject_id, scheduled_at, duration_minutes, exclude_session_id?}

    Mirrors the bulk-schedule rules exactly:
      * section conflict    — another live session for the same section
                              overlaps the proposed slot
      * instructor conflict — another session taught by this section-subject's
                              instructor overlaps the proposed slot
    Overlap: existing.start < proposed.end AND existing.end > proposed.start
    """
    data = request.get_json() or {}
    ss_id = data.get('section_subject_id')
    try:
        start = datetime.fromisoformat(str(data.get('scheduled_at', '')).replace('Z', ''))
    except ValueError:
        return jsonify({'error': 'scheduled_at is required (ISO datetime)'}), 400
    try:
        duration = max(5, min(480, int(data.get('duration_minutes') or 60)))
    except (TypeError, ValueError):
        return jsonify({'error': 'duration_minutes must be an integer.'}), 400
    end = start + timedelta(minutes=duration)
    exclude = data.get('exclude_session_id')

    ss = SectionSubject.query.filter_by(
        id=ss_id, institution_id=g.institution_id).first()
    if not ss:
        return jsonify({'error': 'section_subject_id not found in your institution'}), 404
    if g.role != 'institution_admin' and g.user_id not in (ss.instructor_id, ss.co_instructor_id):
        return jsonify({'error': 'Forbidden: not assigned to this section subject'}), 403

    # Candidate sessions: same section OR same instructor/co-instructor, not the excluded one
    section_ss_ids = [s.id for s in SectionSubject.query.filter_by(
        institution_id=g.institution_id, section_id=ss.section_id).all()]
    instructor_ss_ids = []
    instr_ids = [uid for uid in (ss.instructor_id, ss.co_instructor_id) if uid]
    if instr_ids:
        instructor_ss_ids = [s.id for s in SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            or_(
                SectionSubject.instructor_id.in_(instr_ids),
                SectionSubject.co_instructor_id.in_(instr_ids),
            ),
        ).all()]

    cand_ids = set(section_ss_ids) | set(instructor_ss_ids) | {ss.id}
    q = LabSession.query.filter(
        LabSession.section_subject_id.in_(cand_ids),
        LabSession.status.in_(('scheduled', 'active')),
        LabSession.scheduled_at < end,
    )
    if exclude:
        q = q.filter(LabSession.id != exclude)
    candidates = q.limit(100).all()

    # Batch the per-conflict SectionSubject/Subject lookups (perf pass: the old
    # loop ran SectionSubject.query.get + a lazy subject join per candidate).
    other_ss_ids = {s.section_subject_id for s in candidates
                    if s.section_subject_id != ss.id}
    other_ss_subject = {}
    if other_ss_ids:
        for ss_id_, subj_name in db.session.query(
                SectionSubject.id, Subject.name
        ).outerjoin(Subject, Subject.id == SectionSubject.subject_id
        ).filter(SectionSubject.id.in_(other_ss_ids)).all():
            other_ss_subject[ss_id_] = subj_name

    conflicts = []
    for s in candidates:
        s_end = s.scheduled_at + timedelta(minutes=s.duration_minutes or 0)
        if s.scheduled_at >= end or s_end <= start:
            continue   # no overlap
        if s.section_subject_id == ss.id:
            reason = 'Section clash'
        else:
            subj_name = other_ss_subject.get(s.section_subject_id) or 'another'
            reason = f'Instructor clash — {subj_name} lab at the same time'
        conflicts.append({
            'session_id':    s.id,
            'reason':        reason,
            'title':         s.title or 'Lab session',
            'scheduled_at':  s.scheduled_at.isoformat() + 'Z' if s.scheduled_at else None,
            'duration':      s.duration_minutes,
        })

    return jsonify({'conflicts': conflicts, 'clear': len(conflicts) == 0}), 200


# ── Instructor Announcements & Engagement ───────────────────────────────────

def _instructor_can_access_announcement(ann, user):
    """Check whether an instructor can view/interact with an announcement."""
    if ann.author_id == user.id:
        return True
    if ann.status != 'sent':
        return False
    if ann.target in ('all', 'instructors', 'everyone'):
        if ann.department_id and ann.department_id != user.department_id:
            return False
        return True
    if ann.target == 'custom':
        # Department-level custom notices without student-only academic filters reach dept instructors
        if ann.department_id and ann.department_id == user.department_id and not any((
            ann.section_id, ann.section_subject_id, ann.batch_id, ann.academic_year
        )):
            return True
    return False


@instructor_bp.route('/announcements', methods=['GET'])
@require_role('instructor', 'institution_admin')
def instructor_announcements():
    """
    List announcements for this instructor:
    1. Institutional announcements sent to 'all', 'instructors', or this instructor's department
    2. All announcements authored by this instructor (sent, scheduled, and drafts)
    """
    from app.models.announcement import Announcement, AnnouncementInteraction
    from app.models.academic import Department, Section
    iid = g.institution_id
    user = User.query.get(g.user_id)

    dept_filter = (
        and_(
            Announcement.status == 'sent',
            Announcement.target == 'custom',
            Announcement.department_id == user.department_id,
            Announcement.section_id.is_(None),
            Announcement.section_subject_id.is_(None),
            Announcement.batch_id.is_(None),
            Announcement.academic_year.is_(None),
        )
        if user and user.department_id
        else False
    )

    announcements = (
        Announcement.query.filter_by(institution_id=iid)
        .filter(
            or_(
                Announcement.author_id == g.user_id,
                and_(
                    Announcement.status == 'sent',
                    Announcement.target.in_(('all', 'instructors', 'everyone')),
                    or_(
                        Announcement.department_id.is_(None),
                        Announcement.department_id == (user.department_id if user else None),
                    ),
                ),
                dept_filter,
            )
        )
        .order_by(Announcement.is_pinned.desc(), Announcement.sent_at.desc(), Announcement.created_at.desc())
        .limit(100)
        .all()
    )

    my_interactions = {}
    if announcements:
        for it in AnnouncementInteraction.query.filter(
            AnnouncementInteraction.announcement_id.in_([a.id for a in announcements]),
            AnnouncementInteraction.user_id == g.user_id,
        ).all():
            my_interactions[it.announcement_id] = it

    depts = {d.id: d.name for d in Department.query.filter_by(institution_id=iid).all()}
    sections = {s.id: s.name for s in Section.query.filter_by(institution_id=iid).all()}
    ss_ids = [a.section_subject_id for a in announcements if a.section_subject_id]
    ss_map = {}
    if ss_ids:
        ss_rows = SectionSubject.query.filter(SectionSubject.id.in_(ss_ids)).all()
        subj_ids = list({ss.subject_id for ss in ss_rows if ss.subject_id})
        subjs = {s.id: s.name for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()} if subj_ids else {}
        for ss in ss_rows:
            sec_name = sections.get(ss.section_id, '')
            subj_name = subjs.get(ss.subject_id, '')
            ss_map[ss.id] = f"{subj_name} ({sec_name})" if subj_name and sec_name else (subj_name or sec_name)

    results = []
    unread_count = 0
    for a in announcements:
        item = a.to_dict(current_user_id=g.user_id, interaction=my_interactions.get(a.id))
        if a.section_subject_id and a.section_subject_id in ss_map:
            item['audience_label'] = ss_map[a.section_subject_id]
        elif a.department_id and a.department_id in depts:
            item['audience_label'] = depts[a.department_id]
        elif a.section_id and a.section_id in sections:
            item['audience_label'] = f"Section {sections[a.section_id]}"
        else:
            item['audience_label'] = 'Everyone' if a.target in ('all', 'everyone') else (a.target or 'all').capitalize()

        item['source'] = 'institution' if a.author_role == 'institution_admin' else 'class'
        item['scope'] = 'institution' if a.author_role == 'institution_admin' else 'class'
        item['is_mine'] = (a.author_id == g.user_id)
        if a.status == 'sent' and not item['is_read'] and a.author_id != g.user_id:
            unread_count += 1
        results.append(item)

    # Include active PlatformAnnouncement rows targeting instructors / all / this institution
    try:
        from app.models.platform_ops import PlatformAnnouncement
        from app.models.feedback import Notification
        from app.models.institution import Institution
        inst = Institution.query.get(iid) if iid else None
        inst_plan = (getattr(inst, 'plan', None) or '').lower() if inst else ''
        plat_rows = (
            PlatformAnnouncement.query
            .filter(
                PlatformAnnouncement.status == 'sent',
                PlatformAnnouncement.audience_type.in_(('all', 'instructors', 'institution', 'plan')),
            )
            .order_by(PlatformAnnouncement.sent_at.desc(), PlatformAnnouncement.created_at.desc())
            .limit(50)
            .all()
        )
        read_plat_titles = {
            n.title for n in Notification.query.filter_by(
                user_id=g.user_id, type='announcement', is_read=True
            ).all()
        } if plat_rows else set()
        for pa in plat_rows:
            tf = pa.get_target_filter()
            if pa.audience_type == 'institution':
                target_inst_ids = tf.get('institution_ids') or ([tf.get('institution_id')] if tf.get('institution_id') else [])
                if iid not in target_inst_ids:
                    continue
            elif pa.audience_type == 'plan':
                target_plans = [str(p).lower() for p in (tf.get('plans') or ([tf.get('plan')] if tf.get('plan') else []))]
                if target_plans and inst_plan not in target_plans:
                    continue
            p_raw = (pa.priority or 'info').lower()
            norm_priority = 'urgent' if p_raw == 'critical' else ('important' if p_raw == 'warning' else 'normal')
            is_read = pa.title in read_plat_titles
            if not is_read:
                unread_count += 1
            results.append({
                'id': pa.id,
                'institution_id': iid,
                'author_id': pa.created_by,
                'author_name': 'NexLab Platform',
                'author_role': 'platform_admin',
                'title': pa.title,
                'message': pa.body,
                'priority': norm_priority,
                'category': 'platform',
                'source': 'platform',
                'scope': 'platform',
                'target': pa.audience_type,
                'audience_label': 'All Institutions' if pa.audience_type == 'all' else pa.audience_type.replace('_', ' ').title(),
                'status': 'sent',
                'is_pinned': False,
                'is_mine': False,
                'sent_at': pa.sent_at.isoformat() + 'Z' if pa.sent_at else None,
                'created_at': pa.created_at.isoformat() + 'Z' if pa.created_at else None,
                'is_read': is_read,
                'is_liked': False,
                'likes_count': 0,
                'views_count': int(pa.read_count or 0),
                'reach_count': int(pa.recipient_count or 0),
            })
    except Exception:
        pass

    results.sort(
        key=lambda x: (1 if x.get('is_pinned') else 0, x.get('sent_at') or x.get('created_at') or ''),
        reverse=True,
    )

    return jsonify({
        'announcements': results,
        'unread_count': unread_count,
        'total': len(results),
    }), 200


@instructor_bp.route('/announcements/<announcement_id>/read', methods=['POST'])
@require_role('instructor', 'institution_admin')
def mark_instructor_announcement_read(announcement_id):
    """
    Mark a visible sent announcement as read by the instructor.
    """
    from app.models.announcement import Announcement, AnnouncementInteraction
    from app.models.feedback import Notification

    ann = Announcement.query.filter_by(id=announcement_id, institution_id=g.institution_id, status='sent').first()
    if not ann:
        from app.models.platform_ops import PlatformAnnouncement
        pa = PlatformAnnouncement.query.filter_by(id=announcement_id, status='sent').first()
        if not pa:
            return jsonify({'error': 'Announcement not found.'}), 404
        nq = Notification.query.filter_by(user_id=g.user_id, type='announcement', is_read=False)
        if hasattr(Notification, 'reference_id'):
            nq = nq.filter_by(reference_id=str(pa.id))
        else:
            nq = nq.filter_by(title=pa.title)
        nq.update({'is_read': True}, synchronize_session=False)
        db.session.commit()
        return jsonify({'message': 'Marked read', 'is_read': True, 'views_count': int(pa.read_count or 0)}), 200

    user = User.query.get(g.user_id)
    if not user or not _instructor_can_access_announcement(ann, user):
        return jsonify({'error': 'Announcement not found.'}), 404

    interaction = AnnouncementInteraction.query.filter_by(
        announcement_id=ann.id, user_id=g.user_id
    ).first()

    first_time = False
    if not interaction:
        interaction = AnnouncementInteraction(
            announcement_id=ann.id,
            user_id=g.user_id,
            read_at=datetime.utcnow(),
            liked=False,
        )
        db.session.add(interaction)
        first_time = True
    elif not interaction.read_at:
        interaction.read_at = datetime.utcnow()
        first_time = True

    if first_time:
        ann.views_count = (ann.views_count or 0) + 1

    nq = Notification.query.filter_by(user_id=g.user_id, type='announcement', is_read=False)
    if hasattr(Notification, 'reference_id'):
        nq = nq.filter_by(reference_id=str(ann.id))
    else:
        nq = nq.filter_by(title=ann.title)
    nq.update({'is_read': True}, synchronize_session=False)
    db.session.commit()

    return jsonify({
        'message': 'Marked read',
        'is_read': True,
        'views_count': ann.views_count,
        'read_at': interaction.read_at.isoformat() + 'Z',
    }), 200


@instructor_bp.route('/announcements/<announcement_id>/like', methods=['POST'])
@require_role('instructor', 'institution_admin')
def toggle_instructor_announcement_like(announcement_id):
    """
    Toggle like for a visible sent announcement.
    """
    from app.models.announcement import Announcement, AnnouncementInteraction

    ann = Announcement.query.filter_by(id=announcement_id, institution_id=g.institution_id, status='sent').first_or_404()
    user = User.query.get(g.user_id)
    if not user or not _instructor_can_access_announcement(ann, user):
        return jsonify({'error': 'Announcement not found.'}), 404

    interaction = AnnouncementInteraction.query.filter_by(
        announcement_id=ann.id, user_id=g.user_id
    ).first()

    if not interaction:
        interaction = AnnouncementInteraction(
            announcement_id=ann.id,
            user_id=g.user_id,
            read_at=datetime.utcnow(),
            liked=True,
        )
        db.session.add(interaction)
        ann.views_count = (ann.views_count or 0) + 1
        ann.likes_count = (ann.likes_count or 0) + 1
    else:
        interaction.liked = not interaction.liked
        if interaction.liked:
            ann.likes_count = (ann.likes_count or 0) + 1
        else:
            ann.likes_count = max(0, (ann.likes_count or 1) - 1)

    db.session.commit()

    return jsonify({
        'liked': interaction.liked,
        'likes_count': ann.likes_count,
    }), 200



# ── Instructor Subject Workspace Actions (Duplicate & Delete) ──────────────────

@instructor_bp.route('/subjects/<subject_id>/duplicate', methods=['POST'])
@require_role('instructor', 'institution_admin')
def duplicate_instructor_subject(subject_id):
    """Clone a subject (metadata + instructor's experiments + test cases) into the institution."""
    orig = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first_or_404()
    if g.role == 'instructor':
        assigned = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == orig.id,
            or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
        ).first()
        if not assigned:
            return jsonify({'error': 'You are not assigned to this subject.'}), 403

    base_code = (orig.code or 'SUBJ')[:14]
    copy_code = f"{base_code}-CP{uuid.uuid4().hex[:3].upper()}"
    cloned = Subject(
        institution_id=g.institution_id,
        department_id=orig.department_id,
        name=f"{orig.name} (Copy)",
        code=copy_code,
        description=orig.description,
        env_profile_id=orig.env_profile_id,
        icon=getattr(orig, 'icon', None),
        color=getattr(orig, 'color', None),
        total_marks=getattr(orig, 'total_marks', 100),
        is_active=True,
    )
    db.session.add(cloned)
    db.session.flush()

    src_ss_q = SectionSubject.query.filter_by(
        institution_id=g.institution_id,
        subject_id=orig.id,
    )
    if g.role == 'instructor':
        src_ss_q = src_ss_q.filter(
            or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id)
        )
    src_ss = src_ss_q.first()
    if src_ss:
        db.session.add(SectionSubject(
            institution_id=g.institution_id,
            section_id=src_ss.section_id,
            subject_id=cloned.id,
            instructor_id=g.user_id,
        ))

    exps_q = Experiment.query.filter_by(institution_id=g.institution_id, subject_id=orig.id)
    if g.role == 'instructor':
        exps_q = exps_q.filter_by(instructor_id=g.user_id)
    src_exps = exps_q.order_by(Experiment.exp_number.asc()).all()
    src_exp_ids = [e.id for e in src_exps]
    tc_by_exp = {}
    if src_exp_ids:
        for tc in TestCase.query.filter(TestCase.experiment_id.in_(src_exp_ids)).all():
            tc_by_exp.setdefault(tc.experiment_id, []).append(tc)

    cloned_exp_count = 0
    for exp in src_exps:
        new_exp = Experiment(
            institution_id=g.institution_id,
            subject_id=cloned.id,
            instructor_id=g.user_id,
            exp_number=exp.exp_number,
            title=exp.title,
            aim=exp.aim,
            theory=exp.theory,
            problem_statement=exp.problem_statement,
            input_format=exp.input_format,
            output_format=exp.output_format,
            is_multi_file=exp.is_multi_file,
            file_structure=exp.file_structure,
            experiment_type=exp.experiment_type,
            delivery_mode=exp.delivery_mode,
            weightage=exp.weightage,
            grade_scale=exp.grade_scale,
            proctor_defaults=exp.proctor_defaults,
            ranking_visible=exp.ranking_visible,
            enable_viva=exp.enable_viva,
            enable_lockdown=exp.enable_lockdown,
            allow_ai_hints=exp.allow_ai_hints,
            time_limit_sec=exp.time_limit_sec,
            memory_limit_kb=exp.memory_limit_kb,
            allowed_languages=exp.allowed_languages,
            concept_tags=exp.concept_tags,
            difficulty_level=exp.difficulty_level,
            rubric_test_cases=exp.rubric_test_cases,
            rubric_lab_report=exp.rubric_lab_report,
            rubric_code_quality=exp.rubric_code_quality,
            rubric_viva=exp.rubric_viva,
            rubric_quiz=exp.rubric_quiz,
            is_published=False,
        )
        db.session.add(new_exp)
        db.session.flush()
        for tc in tc_by_exp.get(exp.id, []):
            db.session.add(TestCase(
                experiment_id=new_exp.id,
                input_data=tc.input_data,
                expected_output=tc.expected_output,
                is_hidden=tc.is_hidden,
                points_weight=tc.points_weight,
                description=tc.description,
            ))
        cloned_exp_count += 1

    db.session.commit()
    return jsonify({
        'subject': cloned.to_dict(),
        'experiments_cloned': cloned_exp_count,
    }), 201


@instructor_bp.route('/subjects/<subject_id>', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def delete_instructor_subject(subject_id):
    """Remove an instructor's subject assignment (or delete the subject if unused and unreferenced)."""
    from app.models.exam import Exam
    subj = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first_or_404()
    if g.role == 'instructor':
        my_links = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == subj.id,
            or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
        ).all()
        if not my_links:
            return jsonify({'error': 'You are not assigned to this subject.'}), 403
        owned_links = [ss for ss in my_links if ss.instructor_id == g.user_id]
        co_links = [ss for ss in my_links if ss.instructor_id != g.user_id and ss.co_instructor_id == g.user_id]
        owned_ss_ids = [ss.id for ss in owned_links]
        if owned_ss_ids and LabSession.query.filter(LabSession.section_subject_id.in_(owned_ss_ids)).first():
            return jsonify({'error': 'Cannot delete a subject that already has scheduled or completed lab sessions.'}), 409
        for ss in co_links:
            ss.co_instructor_id = None
        for ss in owned_links:
            db.session.delete(ss)
        remaining_q = SectionSubject.query.filter(SectionSubject.subject_id == subj.id)
        if owned_ss_ids:
            remaining_q = remaining_q.filter(~SectionSubject.id.in_(owned_ss_ids))
        remaining_ss = remaining_q.first()
        remaining_exp = Experiment.query.filter_by(subject_id=subj.id).first()
        remaining_exam = Exam.query.filter_by(subject_id=subj.id).first()
        if not remaining_ss and not remaining_exp and not remaining_exam:
            db.session.delete(subj)
        db.session.commit()
        return jsonify({'message': 'Subject removed from your workspace.'}), 200

    ss_ids = [ss.id for ss in SectionSubject.query.filter_by(institution_id=g.institution_id, subject_id=subj.id).all()]
    if ss_ids and LabSession.query.filter(LabSession.section_subject_id.in_(ss_ids)).first():
        return jsonify({'error': 'Cannot delete a subject that has existing lab sessions.'}), 409
    if Experiment.query.filter_by(institution_id=g.institution_id, subject_id=subj.id).first():
        return jsonify({'error': 'Delete or reassign experiments under this subject before deleting it.'}), 409
    if Exam.query.filter_by(institution_id=g.institution_id, subject_id=subj.id).first():
        return jsonify({'error': 'Cannot delete a subject that has existing exams.'}), 409
    for ss in SectionSubject.query.filter_by(institution_id=g.institution_id, subject_id=subj.id).all():
        db.session.delete(ss)
    db.session.delete(subj)
    db.session.commit()
    return jsonify({'message': 'Subject deleted.'}), 200


# ── Per-Component Student Responses for an Experiment ─────────────────────────

@instructor_bp.route('/experiments/<exp_id>/component-responses', methods=['GET'])
@require_role('instructor', 'institution_admin')
def experiment_component_responses(exp_id):
    """Aggregated + per-student responses for every component (modules, checkpoints, code/rubric) of an experiment."""
    exp = _require_instructor_experiment(exp_id)
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404

    from app.models.experiment import ContentProgress
    from app.models.conductor import Checkpoint, CheckpointProgress

    # Enrolled students in sections teaching this experiment's subject
    ss_q = SectionSubject.query.filter_by(institution_id=g.institution_id, subject_id=exp.subject_id)
    if g.role == 'instructor':
        ss_q = ss_q.filter(or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id))
    section_ids = [s.section_id for s in ss_q.all() if s.section_id]
    enrolled_sids = list({
        r[0] for r in db.session.query(SectionStudent.student_id)
        .filter(SectionStudent.section_id.in_(section_ids)).all()
    }) if section_ids else []

    if g.role == 'instructor' and not enrolled_sids:
        return jsonify({
            'experiment_id': exp.id,
            'title': exp.title,
            'enrolled_count': 0,
            'modules': [],
            'checkpoints': [],
            'submissions': [],
        }), 200

    # 1. Content modules + ContentProgress
    modules = ContentModule.query.filter_by(experiment_id=exp.id).order_by(ContentModule.display_order).all()
    mod_ids = [m.id for m in modules]
    prog_q = ContentProgress.query.filter(ContentProgress.module_id.in_(mod_ids)) if mod_ids else None
    if prog_q is not None and enrolled_sids:
        prog_q = prog_q.filter(ContentProgress.student_id.in_(enrolled_sids))
    prog_rows = prog_q.all() if prog_q is not None else []

    # 2. Checkpoints + CheckpointProgress
    checkpoints = Checkpoint.query.filter_by(experiment_id=exp.id).order_by(Checkpoint.order).all()
    cp_ids = [c.id for c in checkpoints]
    cp_q = CheckpointProgress.query.filter(CheckpointProgress.checkpoint_id.in_(cp_ids)) if cp_ids else None
    if cp_q is not None and enrolled_sids:
        cp_q = cp_q.filter(CheckpointProgress.student_id.in_(enrolled_sids))
    cp_prog_rows = cp_q.all() if cp_q is not None else []

    # 3. CodeAttempts (latest per student) + Grades
    att_q = db.session.query(
        CodeAttempt.id, CodeAttempt.student_id, CodeAttempt.language,
        CodeAttempt.test_cases_passed, CodeAttempt.test_cases_total,
        CodeAttempt.is_final_submission, CodeAttempt.submitted_at
    ).filter(CodeAttempt.experiment_id == exp.id)
    if enrolled_sids:
        att_q = att_q.filter(CodeAttempt.student_id.in_(enrolled_sids))
    att_rows = att_q.order_by(CodeAttempt.submitted_at.desc()).all()

    grade_q = Grade.query.filter_by(experiment_id=exp.id)
    if enrolled_sids:
        grade_q = grade_q.filter(Grade.student_id.in_(enrolled_sids))
    grade_rows = grade_q.all()

    candidate_sids = set(enrolled_sids)
    if not enrolled_sids:
        for r in prog_rows:
            candidate_sids.add(r.student_id)
        for r in cp_prog_rows:
            candidate_sids.add(r.student_id)
        for r in att_rows:
            candidate_sids.add(r.student_id)
        for gr in grade_rows:
            candidate_sids.add(gr.student_id)

    # Enforce institution isolation on returned students
    users_map = {
        u.id: u for u in User.query.filter(
            User.id.in_(candidate_sids),
            User.institution_id == g.institution_id,
        ).all()
    } if candidate_sids else {}
    all_sids = set(users_map.keys())
    prog_rows = [r for r in prog_rows if r.student_id in all_sids]
    cp_prog_rows = [r for r in cp_prog_rows if r.student_id in all_sids]
    att_rows = [r for r in att_rows if r.student_id in all_sids]
    grade_rows = [gr for gr in grade_rows if gr.student_id in all_sids]
    grade_by_student = {gr.student_id: gr for gr in grade_rows}

    prog_by_mod = {}
    for p in prog_rows:
        prog_by_mod.setdefault(p.module_id, []).append(p)

    modules_out = []
    for m in modules:
        m_progs = prog_by_mod.get(m.id, [])
        completed_cnt = sum(1 for p in m_progs if p.completed)
        scores = [float(p.score) for p in m_progs if p.score is not None]
        modules_out.append({
            'id': m.id,
            'title': m.title,
            'module_type': m.module_type,
            'display_order': m.display_order,
            'completed_count': completed_cnt,
            'total_enrolled': len(enrolled_sids) or len(all_sids),
            'avg_score': round(sum(scores) / len(scores), 1) if scores else None,
            'responses': [{
                'student_id': p.student_id,
                'student_name': users_map[p.student_id].full_name if p.student_id in users_map else 'Student',
                'student_email': users_map[p.student_id].email if p.student_id in users_map else '',
                'completed': bool(p.completed),
                'score': p.score,
                'attempts': getattr(p, 'attempts', None),
                'watch_pct': getattr(p, 'watch_pct', None),
                'answers': getattr(p, 'answers', None),
                'updated_at': p.completed_at.isoformat() if getattr(p, 'completed_at', None) else None,
            } for p in m_progs],
        })

    cp_prog_by_cp = {}
    for cp_p in cp_prog_rows:
        cp_prog_by_cp.setdefault(cp_p.checkpoint_id, []).append(cp_p)

    checkpoints_out = []
    for c in checkpoints:
        c_progs = cp_prog_by_cp.get(c.id, [])
        passed_statuses = {'verified', 'manual_pass', 'passed'}
        passed_cnt = sum(1 for p in c_progs if getattr(p, 'status', '') in passed_statuses)
        checkpoints_out.append({
            'id': c.id,
            'title': c.title,
            'display_order': c.order,
            'is_required': bool(c.is_gated),
            'passed_count': passed_cnt,
            'total_enrolled': len(enrolled_sids) or len(all_sids),
            'responses': [{
                'student_id': p.student_id,
                'student_name': users_map[p.student_id].full_name if p.student_id in users_map else 'Student',
                'status': p.status,
                'passed': getattr(p, 'status', '') in passed_statuses,
                'passed_at': p.passed_at.isoformat() if getattr(p, 'passed_at', None) else None,
            } for p in c_progs],
        })

    latest_att_by_student = {}
    for a in att_rows:
        if a.student_id not in latest_att_by_student or a.is_final_submission:
            if a.student_id not in latest_att_by_student or not latest_att_by_student[a.student_id].is_final_submission:
                latest_att_by_student[a.student_id] = a

    submissions_out = []
    for sid in sorted(all_sids, key=lambda s: (users_map[s].full_name.lower() if s in users_map else '')):
        u = users_map.get(sid)
        att = latest_att_by_student.get(sid)
        gr = grade_by_student.get(sid)
        submissions_out.append({
            'student_id': sid,
            'student_name': u.full_name if u else 'Student',
            'student_email': u.email if u else '',
            'has_submission': att is not None,
            'is_final': bool(att.is_final_submission) if att else False,
            'language': att.language if att else None,
            'test_cases_passed': att.test_cases_passed if att else 0,
            'test_cases_total': att.test_cases_total if att else 0,
            'submitted_at': att.submitted_at.isoformat() if att and att.submitted_at else None,
            'auto_grade': gr.auto_grade if gr else None,
            'manual_grade': gr.manual_grade if gr else None,
            'code_quality_grade': gr.code_quality_grade if gr else None,
            'viva_grade': gr.viva_grade if gr else None,
            'quiz_grade': gr.quiz_grade if gr else None,
            'final_grade': gr.final_grade if gr else None,
        })

    return jsonify({
        'experiment_id': exp.id,
        'title': exp.title,
        'enrolled_count': len(enrolled_sids) or len(all_sids),
        'modules': modules_out,
        'checkpoints': checkpoints_out,
        'submissions': submissions_out,
    }), 200
