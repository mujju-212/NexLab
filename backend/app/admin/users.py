"""
app/admin/users.py — Platform Admin: User Management + User-360 (Phase 1).

The authoritative cross-tenant console surface for PEOPLE on the platform:
every role, every institution, plus the direct (platform) users. All routes
require platform_admin; every mutation writes an AuditLog row with a
before/after detail. Read endpoints are never audited (noise).

Suspension & revocation semantics:
  suspend      -> status='suspended' + force_logout_at=now  (live JWTs die on
                  the next request via the auth guard; login returns 403)
  force-logout -> force_logout_at=now only
  reset-password -> temp password + must_change_password + force_logout_at
"""
import secrets
import string
from datetime import datetime
import re

from flask import Blueprint, jsonify, request, g
from sqlalchemy.exc import IntegrityError

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.user import User
from app.models.institution import Institution

admin_users_bp = Blueprint('admin_users', __name__)

_ROLES = ('platform_admin', 'institution_admin', 'instructor', 'student', 'platform_user')


# ── helpers ────────────────────────────────────────────────────────────────

def _audit(action, target_user, detail, severity='medium', module='Platform Users'):
    """Write one platform-scope audit row. institution_id is the TARGET's
    tenant (NULL for direct users) — tenant-scoped viewers never see NULL
    rows, the platform audit viewer sees everything."""
    db.session.add(AuditLog(
        institution_id=target_user.institution_id,   # NULLable since P1
        actor_id=g.user_id,
        action=action,
        target_type='user',
        target_id=target_user.id,
        detail=detail,
        module=module,
        severity=severity,
        # Do not trust arbitrary X-Forwarded-For unless a trusted proxy layer is configured.
        ip_address=request.remote_addr or '',
    ))


def _user_or_404(user_id):
    user = User.query.get(user_id)
    if not user:
        return None, (jsonify({'error': 'User not found.'}), 404)
    return user, None


def _inst_name(institution_id):
    if not institution_id:
        return None
    inst = Institution.query.get(institution_id)
    return inst.name if inst else None


def _dir_row(u, inst_map=None, sub_map=None):
    inst_name = inst_map.get(u.institution_id) if inst_map is not None else _inst_name(u.institution_id)
    is_direct_learner = (not u.institution_id) and u.role == 'platform_user'
    plan_key = None
    plan_label = None
    if is_direct_learner:
        plan_key = (sub_map.get(u.id) if sub_map is not None else None) or 'individual_free'
        plan_label = 'Pro' if 'pro' in plan_key.lower() else ('Free' if 'free' in plan_key.lower() else plan_key)
    return {
        'id': u.id,
        'full_name': u.full_name,
        'email': u.email,
        'role': u.role,
        'institution_id': u.institution_id,
        'institution_name': inst_name,
        'account_type': 'institution' if u.institution_id else 'direct',
        'plan_key': plan_key,
        'plan': plan_label,
        'status': ('inactive' if (u.status or 'active') == 'active' and not u.is_active else (u.status or 'active')),
        'is_active': bool(u.is_active),
        'must_change_password': bool(u.must_change_password),
        'created_at': u.created_at.isoformat() + 'Z' if u.created_at else None,
        'last_login': u.last_login.isoformat() + 'Z' if u.last_login else None,
    }


def _bounded_int(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return min(max(parsed, minimum), maximum)


def _filter_status(query, status):
    """Filter the effective lifecycle state exposed by _dir_row."""
    if status == 'active':
        return query.filter(User.is_active.is_(True), User.status == 'active')
    if status == 'inactive':
        return query.filter(User.is_active.is_(False), User.status == 'active')
    if status in ('suspended', 'pending_deletion'):
        return query.filter_by(status=status)
    return query


# ── directory ──────────────────────────────────────────────────────────────

@admin_users_bp.route('/users', methods=['POST'])
@require_role('platform_admin')
def create_user():
    """Create a non-platform-admin account with a one-time password."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    for _sf in ('email', 'full_name', 'role', 'institution_id', 'password'):
        _sv = data.get(_sf)
        if _sv is not None and not isinstance(_sv, str):
            return jsonify({'error': f'{_sf} must be a string.'}), 400
    email = (data.get('email') or '').strip().lower()
    full_name = (data.get('full_name') or '').strip()
    role = (data.get('role') or '').strip()
    institution_id = (data.get('institution_id') or '').strip() or None

    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        return jsonify({'error': 'A valid email is required.'}), 400
    if not full_name:
        return jsonify({'error': 'full_name is required.'}), 400
    if role not in ('institution_admin', 'instructor', 'student', 'platform_user'):
        return jsonify({'error': 'Choose institution_admin, instructor, student, or platform_user.'}), 400
    if role == 'platform_user' and institution_id:
        return jsonify({'error': 'Platform users must not be assigned to an institution.'}), 400
    if role != 'platform_user' and not institution_id:
        return jsonify({'error': 'Select an institution for institution accounts.'}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'A user with this email already exists.'}), 409

    institution = None
    if institution_id:
        institution = Institution.query.get(institution_id)
        if not institution:
            return jsonify({'error': 'Institution not found.'}), 404
        if not institution.is_active:
            return jsonify({'error': 'Cannot add an account to a suspended institution.'}), 409

    import bcrypt
    temp_password = secrets.token_urlsafe(24)
    user = User(
        institution_id=institution_id,
        email=email,
        password_hash=bcrypt.hashpw(temp_password.encode(), bcrypt.gensalt()).decode(),
        full_name=full_name,
        role=role,
        must_change_password=True,
        is_active=True,
        status='active',
    )
    try:
        db.session.add(user)
        db.session.flush()
        _audit('admin.user.create', user,
               f'Created {role} account {email}; temporary password issued.', severity='high')
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A user with this email already exists.'}), 409

    return jsonify({
        'user': _dir_row(user),
        'temp_password': temp_password,
        'must_change_password': True,
    }), 201


@admin_users_bp.route('/users', methods=['GET'])
@require_role('platform_admin')
def list_users():
    """Paginated global user directory.
    ?q=&role=&institution_id=<id|direct>&status=&sort=-last_login&page=&per_page="""
    q_txt = (request.args.get('q') or '').strip()
    role = request.args.get('role') or None
    inst = (request.args.get('institution_id') or '').strip()
    status = (request.args.get('status') or '').strip() or None
    page = _bounded_int(request.args.get('page'), 1, 1, 1_000_000)
    per_page = _bounded_int(request.args.get('per_page'), 25, 1, 100)
    sort = (request.args.get('sort') or '-last_login').strip()

    query = User.query
    if q_txt:
        like = f'%{q_txt}%'
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like)))
    if role in _ROLES:
        query = query.filter_by(role=role)
    if inst == 'direct':
        query = query.filter(User.institution_id.is_(None))
    elif inst:
        query = query.filter_by(institution_id=inst)
    if status:
        query = _filter_status(query, status)

    sort_map = {
        'last_login': User.last_login.asc().nullsfirst(),
        '-last_login': User.last_login.desc().nullslast(),
        'created_at': User.created_at.asc(),
        '-created_at': User.created_at.desc(),
        'full_name': User.full_name.asc(),
        '-full_name': User.full_name.desc(),
    }
    query = query.order_by(sort_map.get(sort, sort_map['-last_login']))

    total = query.count()
    rows = query.paginate(page=page, per_page=per_page, error_out=False).items
    inst_ids = {u.institution_id for u in rows if u.institution_id}
    inst_map = (
        {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()}
        if inst_ids else {}
    )
    direct_ids = {u.id for u in rows if (not u.institution_id) and u.role == 'platform_user'}
    sub_map = {}
    if direct_ids:
        from app.models.certificates import UserSubscription
        subs = UserSubscription.query.filter(UserSubscription.user_id.in_(direct_ids)).all()
        for s in subs:
            if (s.status or 'active') in ('active', 'trialing'):
                sub_map[s.user_id] = s.plan_key
    return jsonify({
        'total': total,
        'page': page,
        'pages': max(1, -(-total // per_page)),
        'users': [_dir_row(u, inst_map=inst_map, sub_map=sub_map) for u in rows],
    }), 200


# ── User-360 ───────────────────────────────────────────────────────────────

@admin_users_bp.route('/users/<user_id>', methods=['GET'])
@require_role('platform_admin')
def user_360(user_id):
    """Identity header + quick activity counters + enriched learner/billing/AI summary for the 360 view."""
    user, err = _user_or_404(user_id)
    if err:
        return err

    from datetime import timedelta
    from app.models.platform_content import PlatformProgress, PlatformCourse, PlatformExercise
    from app.models.practice import PracticeSubmission, StudentXP, StudentBadge, StudyPlanProgress
    from app.models.practice_extras import PlaygroundSession
    from app.models.grading import Grade
    from app.models.exam import ExamAttempt
    from app.models.ai_usage import AIUsageLog
    from app.models.certificates import IssuedCertificate, UserSubscription

    solves = PlatformProgress.query.filter_by(user_id=user.id, status='solved').count()
    p_subs = PracticeSubmission.query.filter_by(student_id=user.id, is_run=False).count()
    p_accepted = PracticeSubmission.query.filter_by(
        student_id=user.id, is_run=False, status='Accepted').count()
    xp = StudentXP.query.filter_by(student_id=user.id).first()
    grades_n = Grade.query.filter_by(student_id=user.id).count()
    exams_n = ExamAttempt.query.filter_by(student_id=user.id).count()

    # Subscription
    sub = UserSubscription.query.filter_by(user_id=user.id).first()
    subscription_data = sub.to_dict() if sub else {
        'user_id': user.id,
        'plan_key': 'individual_free' if not user.institution_id else 'institution_managed',
        'status': 'active',
        'billing_cycle': 'monthly',
        'current_period_start': None,
        'current_period_end': None,
        'auto_renew': False,
        'custom_ai_daily_calls': None,
    }

    # Courses completed (batch queries — zero N+1)
    course_totals = dict(db.session.query(
        PlatformExercise.course_id, db.func.count(PlatformExercise.id)
    ).filter(PlatformExercise.is_published.is_(True))
     .group_by(PlatformExercise.course_id).all())
    user_course_solves = dict(db.session.query(
        PlatformProgress.course_id, db.func.count(db.func.distinct(PlatformProgress.exercise_id))
    ).join(PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id)
     .filter(
         PlatformProgress.user_id == user.id,
         PlatformProgress.status == 'solved',
         PlatformExercise.is_published.is_(True),
     ).group_by(PlatformProgress.course_id).all())
    courses_completed = sum(
        1 for cid, solved_n in user_course_solves.items()
        if course_totals.get(cid, 0) > 0 and solved_n >= course_totals[cid]
    )

    study_plans_enrolled = StudyPlanProgress.query.filter_by(student_id=user.id).count()
    study_plans_completed = StudyPlanProgress.query.filter(
        StudyPlanProgress.student_id == user.id,
        StudyPlanProgress.completed_at.isnot(None),
    ).count()
    badges = [b.to_dict() for b in StudentBadge.query.filter_by(student_id=user.id)
              .order_by(StudentBadge.earned_at.desc()).all()]
    shared_playgrounds = PlaygroundSession.query.filter_by(user_id=user.id, is_shared=True).count()
    certs_count = IssuedCertificate.query.filter_by(user_id=user.id, status='active').count()

    # AI usage summary (last 30 days)
    since_30d = datetime.utcnow() - timedelta(days=30)
    ai_row = db.session.query(
        db.func.count(AIUsageLog.id),
        db.func.coalesce(db.func.sum(AIUsageLog.total_tokens), 0),
        db.func.coalesce(db.func.sum(AIUsageLog.estimated_cost_usd), 0),
    ).filter(
        AIUsageLog.user_id == user.id,
        AIUsageLog.created_at >= since_30d,
    ).first()
    ai_usage_summary = {
        'window_days': 30,
        'calls': int(ai_row[0] or 0) if ai_row else 0,
        'tokens': int(ai_row[1] or 0) if ai_row else 0,
        'estimated_cost_usd': round(float(ai_row[2] or 0), 6) if ai_row else 0.0,
    }

    learner_progress = {
        'courses_completed': courses_completed,
        'study_plans_enrolled': study_plans_enrolled,
        'study_plans_completed': study_plans_completed,
        'total_xp': (xp.total_xp or 0) if xp else 0,
        'level': (xp.level or 1) if xp else 1,
        'level_name': xp.level_name if xp else 'Newcomer',
        'streak_days': (xp.streak_days or 0) if xp else 0,
        'problems_solved': (xp.problems_solved or 0) if xp else 0,
        'badges': badges,
        'profile_public': bool(xp.profile_public) if xp else False,
        'shared_playgrounds_count': shared_playgrounds,
    }

    return jsonify({
        'user': {
            **user.to_dict(),
            'institution_name': _inst_name(user.institution_id),
            'account_type': 'institution' if user.institution_id else 'direct',
            'suspension_reason': user.suspension_reason,
            'suspended_until': user.suspended_until.isoformat() + 'Z' if user.suspended_until else None,
        },
        'stats': {
            'course_solves': solves,
            'practice_submissions': p_subs,
            'practice_accepted': p_accepted,
            'total_xp': (xp.total_xp or 0) if xp else 0,
            'level': (xp.level or 1) if xp else None,
            'level_name': xp.level_name if xp else None,
            'grades': grades_n,
            'exam_attempts': exams_n,
        },
        'subscription': subscription_data,
        'learner_progress': learner_progress,
        'ai_usage_summary': ai_usage_summary,
        'certificates_count': certs_count,
    }), 200


@admin_users_bp.route('/users/<user_id>/progress', methods=['GET'])
@require_role('platform_admin')
def user_progress(user_id):
    """Learning progress: platform courses, practice mastery, activity."""
    user, err = _user_or_404(user_id)
    if err:
        return err

    from app.platform_user_analytics.course_stats import get_user_course_analytics
    from app.platform_user_analytics.activity import (
        get_platform_user_activity, get_practice_topic_mastery,
    )
    from app.models.practice import StudentXP, PlatformRating

    xp = StudentXP.query.filter_by(student_id=user.id).first()
    rating = PlatformRating.query.get(user.id)

    activity = get_platform_user_activity(user.id, days=90)
    return jsonify({
        'xp': xp.to_dict() if xp else None,
        'rating': {
            'rating': rating.rating, 'global_rank': rating.global_rank,
            'easy_solved': rating.easy_solved, 'medium_solved': rating.medium_solved,
            'hard_solved': rating.hard_solved,
        } if rating else None,
        'topic_strength': get_practice_topic_mastery(user.id),
        'courses': get_user_course_analytics(user.id),
        'activity_summary': activity.get('summary'),
        'heatmap': activity.get('heatmap'),
    }), 200


@admin_users_bp.route('/users/<user_id>/grades', methods=['GET'])
@require_role('platform_admin')
def user_grades(user_id):
    """Grades, exam attempts and earned certificates."""
    user, err = _user_or_404(user_id)
    if err:
        return err

    from app.models.grading import Grade
    from app.models.exam import ExamAttempt, Exam
    from app.models.experiment import Experiment
    from app.platform_user_analytics.course_stats import get_user_course_analytics

    grade_rows = (Grade.query.filter_by(student_id=user.id)
                  .order_by(Grade.graded_at.desc().nullslast()).limit(100).all())
    exp_ids = {gr.experiment_id for gr in grade_rows if gr.experiment_id}
    exam_ids = {gr.exam_id for gr in grade_rows if gr.exam_id}
    exp_map = {e.id: e.title for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()} if exp_ids else {}
    exam_map = {e.id: e.title for e in Exam.query.filter(Exam.id.in_(exam_ids)).all()} if exam_ids else {}

    grades = []
    for gr in grade_rows:
        item = gr.to_dict() if hasattr(gr, 'to_dict') else {}
        if gr.experiment_id:
            item['source_title'] = exp_map.get(gr.experiment_id)
            item['source_kind'] = 'experiment'
        elif gr.exam_id:
            item['source_title'] = exam_map.get(gr.exam_id)
            item['source_kind'] = 'exam'
        grades.append(item)

    attempts = [a.to_dict() for a in
                ExamAttempt.query.filter_by(student_id=user.id)
                .order_by(ExamAttempt.started_at.desc()).limit(50).all()]

    certs = get_user_course_analytics(user.id).get('certificates', [])
    return jsonify({'grades': grades, 'exam_attempts': attempts, 'certificates': certs}), 200


@admin_users_bp.route('/users/<user_id>/attempts', methods=['GET'])
@require_role('platform_admin')
def user_attempts(user_id):
    """Recent code attempts (labs) and practice submissions."""
    user, err = _user_or_404(user_id)
    if err:
        return err

    from app.models.submission import CodeAttempt
    from app.models.experiment import Experiment
    from app.models.practice import PracticeSubmission, Problem

    page = _bounded_int(request.args.get('page'), 1, 1, 1_000_000)
    per_page = _bounded_int(request.args.get('per_page'), 25, 1, 100)

    lab_q = CodeAttempt.query.filter_by(student_id=user.id) \
        .order_by(CodeAttempt.submitted_at.desc().nullslast())
    lab_total = lab_q.count()
    lab_rows = lab_q.paginate(page=page, per_page=per_page, error_out=False).items
    exp_map = {e.id: e.title for e in Experiment.query.filter(
        Experiment.id.in_([a.experiment_id for a in lab_rows if a.experiment_id])).all()} \
        if lab_rows else {}

    prac_q = PracticeSubmission.query.filter_by(student_id=user.id, is_run=False) \
        .order_by(PracticeSubmission.submitted_at.desc())
    prac_total = prac_q.count()
    prac_rows = prac_q.paginate(page=page, per_page=per_page, error_out=False).items
    prob_map = {p.id: p.title for p in Problem.query.filter(
        Problem.id.in_([s.problem_id for s in prac_rows])).all()} if prac_rows else {}

    def _iso(dt):
        return dt.isoformat() + 'Z' if dt else None

    return jsonify({
        'page': page, 'per_page': per_page,
        'lab_attempts': {
            'total': lab_total,
            'items': [{
                'id': a.id,
                'experiment_id': a.experiment_id,
                'experiment_title': exp_map.get(a.experiment_id),
                'compile_status': getattr(a, 'compile_status', None),
                'execution_time_ms': getattr(a, 'execution_time_ms', None),
                'attempt_number': getattr(a, 'attempt_number', None),
                'submitted_at': _iso(getattr(a, 'submitted_at', None)),
                'created_at': _iso(getattr(a, 'submitted_at', None)),
            } for a in lab_rows],
        },
        'practice_submissions': {
            'total': prac_total,
            'items': [{
                'id': s.id,
                'problem_id': s.problem_id,
                'problem_title': prob_map.get(s.problem_id),
                'language': s.language,
                'status': s.status,
                'passed': s.passed, 'total_cases': s.total,
                'xp_earned': s.xp_earned,
                'submitted_at': _iso(s.submitted_at),
            } for s in prac_rows],
        },
    }), 200


@admin_users_bp.route('/users/<user_id>/activity', methods=['GET'])
@require_role('platform_admin')
def user_activity(user_id):
    """Audit events BY this user and administrative events ABOUT this user."""
    user, err = _user_or_404(user_id)
    if err:
        return err

    by_user = AuditLog.query.filter_by(actor_id=user.id) \
        .order_by(AuditLog.created_at.desc()).limit(50).all()
    about_user = AuditLog.query.filter(
        AuditLog.target_id == user.id, AuditLog.target_type == 'user') \
        .order_by(AuditLog.created_at.desc()).limit(50).all()
    return jsonify({
        'by_user': [l.to_dict() for l in by_user],
        'about_user': [l.to_dict() for l in about_user],
    }), 200


# ── actions ────────────────────────────────────────────────────────────────

@admin_users_bp.route('/users/<user_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_user(user_id):
    """Editable in P1: full_name only (role/institution moves need the
    two-admin rule and arrive with governance hardening)."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_name = data.get('full_name')
    if raw_name is not None and not isinstance(raw_name, str):
        return jsonify({'error': 'full_name must be a string.'}), 400
    new_name = (raw_name or '').strip()
    if not new_name:
        return jsonify({'error': 'full_name is required.'}), 400
    old = user.full_name
    user.full_name = new_name
    _audit('admin.user.update', user,
           f'Platform admin updated name: {old!r} -> {new_name!r}', severity='low')
    db.session.commit()
    return jsonify({'user': _dir_row(user)}), 200


@admin_users_bp.route('/users/<user_id>/suspend', methods=['POST'])
@require_role('platform_admin')
def suspend_user(user_id):
    """Suspend a user: blocks login and kills live tokens immediately.
    A reason is mandatory; an optional `until` timestamp makes it a temp ban.
    Self-suspension and suspending other platform admins are rejected."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    if user.id == g.user_id:
        return jsonify({'error': 'You cannot suspend your own account.'}), 400
    if user.role == 'platform_admin':
        return jsonify({'error': 'Platform admin accounts cannot be suspended '
                                 'from this endpoint (two-admin rule).'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_reason = data.get('reason')
    if not isinstance(raw_reason, str) or not raw_reason.strip():
        return jsonify({'error': 'A suspension reason is required.'}), 400
    reason = raw_reason.strip()
    raw_until = data.get('until')
    if raw_until is not None and not isinstance(raw_until, str):
        return jsonify({'error': 'Invalid `until` (ISO-8601 string expected).'}), 400
    until_raw = (raw_until or '').strip() or None
    until = None
    if until_raw:
        try:
            from datetime import timezone as _tz
            _parsed_until = datetime.fromisoformat(until_raw.replace('Z', '+00:00'))
            until = _parsed_until.astimezone(_tz.utc).replace(tzinfo=None) if _parsed_until.tzinfo else _parsed_until
        except ValueError:
            return jsonify({'error': 'Invalid `until` (ISO-8601 expected).'}), 400

    user.status = 'suspended'
    user.suspension_reason = reason
    user.suspended_until = until
    user.force_logout_at = datetime.utcnow()      # revoke live JWTs now

    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)

    _audit('admin.user.suspend', user,
           f'Suspended {user.email}: {reason}'
           + (f' (until {until.isoformat()}Z)' if until else ''),
           severity='high')
    db.session.commit()
    from app.notifications import emit_session_revoked
    emit_session_revoked(user_id=user.id, reason=reason)
    return jsonify({'user': _dir_row(user), 'suspended': True}), 200


@admin_users_bp.route('/users/<user_id>/activate', methods=['POST'])
@require_role('platform_admin')
def activate_user(user_id):
    """Lift a suspension."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    if user.role == 'platform_admin':
        return jsonify({'error': 'Platform admin accounts cannot be reactivated '
                                 'from this endpoint (two-admin rule).'}), 403
    if (user.status or '') == 'pending_deletion' or (
        isinstance(user.email, str) and user.email.endswith('@anonymized.nexlab.local')
    ):
        return jsonify({'error': 'GDPR-erased accounts cannot be reactivated.'}), 409
    if (user.status or 'active') == 'active' and user.is_active:
        return jsonify({'user': _dir_row(user), 'activated': False}), 200

    user.status = 'active'
    user.is_active = True
    user.suspension_reason = None
    user.suspended_until = None
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)
    _audit('admin.user.activate', user, f'Reactivated {user.email}', severity='medium')
    db.session.commit()
    return jsonify({'user': _dir_row(user), 'activated': True}), 200


@admin_users_bp.route('/users/<user_id>/reset-password', methods=['POST'])
@require_role('platform_admin')
def reset_user_password(user_id):
    """Issue a temp password: old credentials + tokens are revoked, the user
    must change the password at next login. The temp password is shown ONCE."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    if user.role == 'platform_admin':
        return jsonify({'error': 'Platform admin passwords cannot be reset '
                                 'from this endpoint (two-admin rule).'}), 403

    alphabet = string.ascii_letters + string.digits
    temp = ''.join(secrets.choice(alphabet) for _ in range(12)) + '!9'
    import bcrypt
    user.password_hash = bcrypt.hashpw(temp.encode(), bcrypt.gensalt()).decode()
    user.must_change_password = True
    user.force_logout_at = datetime.utcnow()

    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)

    _audit('admin.user.reset_password', user,
           f'Password reset issued for {user.email} (temp credentials delivered '
           'by the admin; forced change on next login)', severity='high')
    db.session.commit()
    return jsonify({'temp_password': temp, 'must_change_password': True}), 200


@admin_users_bp.route('/users/<user_id>/force-logout', methods=['POST'])
@require_role('platform_admin')
def force_logout_user(user_id):
    """Invalidate every live session for this user right now."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    if user.id == g.user_id:
        return jsonify({'error': 'Use Sign Out to end your own session.'}), 400
    if user.role == 'platform_admin':
        return jsonify({'error': 'Platform admin accounts cannot be force-logged-out '
                                 'from this endpoint (two-admin rule).'}), 403

    user.force_logout_at = datetime.utcnow()
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)

    _audit('admin.user.force_logout', user,
           f'Force-logged-out all sessions for {user.email}', severity='medium')
    db.session.commit()
    from app.notifications import emit_session_revoked
    emit_session_revoked(user_id=user.id, reason='Force logged out by platform administrator')
    return jsonify({'forced': True}), 200


# ── learner controls ───────────────────────────────────────────────────────

@admin_users_bp.route('/users/<user_id>/adjust-xp', methods=['POST'])
@require_role('platform_admin')
def adjust_user_xp(user_id):
    """Adjust a learner's XP by delta (positive or negative) with a mandatory reason."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    delta = data.get('delta')
    reason = data.get('reason')
    if not isinstance(reason, str) or not reason.strip():
        return jsonify({'error': 'A reason is required for XP adjustments.'}), 400
    reason = reason.strip()
    if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
        return jsonify({'error': 'delta must be a non-zero integer.'}), 400
    if delta < -100_000 or delta > 100_000:
        return jsonify({'error': 'delta must be between -100000 and 100000.'}), 400

    from app.models.practice import StudentXP, xp_to_level
    xp = StudentXP.query.filter_by(student_id=user.id).first()
    if not xp:
        xp = StudentXP(student_id=user.id, total_xp=0)
        db.session.add(xp)
        db.session.flush()

    old_xp = xp.total_xp or 0
    new_xp = max(0, old_xp + delta)
    xp.total_xp = new_xp
    xp.level, xp.level_name = xp_to_level(new_xp)

    _audit(
        'admin.user.adjust_xp',
        user,
        f'Adjusted XP for {user.email}: {old_xp} -> {new_xp} (delta={delta:+d}): {reason}',
        severity='medium',
    )
    db.session.commit()
    return jsonify({
        'user_id': user.id,
        'old_xp': old_xp,
        'new_xp': new_xp,
        'delta': delta,
        'xp': xp.to_dict(),
    }), 200


@admin_users_bp.route('/users/<user_id>/badges', methods=['POST'])
@require_role('platform_admin')
def manage_user_badges(user_id):
    """Grant or revoke a badge on StudentBadge for a user."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    badge_id = (data.get('badge_id') or data.get('slug') or '').strip()
    action = (data.get('action') or 'grant').strip().lower()
    reason = (data.get('reason') or '').strip() or 'admin action'
    if not badge_id:
        return jsonify({'error': 'badge_id is required.'}), 400
    if action not in ('grant', 'revoke'):
        return jsonify({'error': 'action must be grant or revoke.'}), 400

    from app.models.practice import StudentBadge
    existing = StudentBadge.query.filter_by(student_id=user.id, badge_id=badge_id).first()
    if action == 'grant':
        if not existing:
            existing = StudentBadge(student_id=user.id, badge_id=badge_id)
            db.session.add(existing)
            db.session.flush()
            _audit('admin.user.badge_grant', user, f'Granted badge {badge_id!r} to {user.email}: {reason}', severity='low')
            db.session.commit()
        return jsonify({'badge': existing.to_dict(), 'action': 'granted'}), 200
    else:
        if existing:
            db.session.delete(existing)
            _audit('admin.user.badge_revoke', user, f'Revoked badge {badge_id!r} from {user.email}: {reason}', severity='medium')
            db.session.commit()
            return jsonify({'badge_id': badge_id, 'action': 'revoked'}), 200
        return jsonify({'badge_id': badge_id, 'action': 'not_found'}), 200


@admin_users_bp.route('/users/<user_id>/moderation', methods=['PATCH'])
@require_role('platform_admin')
def moderate_user(user_id):
    """Toggle profile_public on StudentXP or unshare playgrounds on PlaygroundSession."""
    user, err = _user_or_404(user_id)
    if err:
        return err
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    from app.models.practice import StudentXP
    from app.models.practice_extras import PlaygroundSession

    changed = []
    unshared_count = 0
    profile_public = None

    if 'profile_public' in data:
        if not isinstance(data['profile_public'], bool):
            return jsonify({'error': 'profile_public must be a boolean.'}), 400
        xp = StudentXP.query.filter_by(student_id=user.id).first()
        if not xp:
            xp = StudentXP(student_id=user.id)
            db.session.add(xp)
        xp.profile_public = data['profile_public']
        profile_public = bool(xp.profile_public)
        changed.append(f'profile_public={profile_public}')

    if data.get('unshare_playgrounds') is True:
        unshared_count = PlaygroundSession.query.filter_by(
            user_id=user.id, is_shared=True
        ).update({PlaygroundSession.is_shared: False, PlaygroundSession.share_slug: None})
        changed.append(f'unshared_playgrounds={unshared_count}')
    elif data.get('playground_id'):
        pg = PlaygroundSession.query.filter_by(id=str(data['playground_id']), user_id=user.id).first()
        if not pg:
            return jsonify({'error': 'Playground session not found.'}), 404
        pg.is_shared = False
        pg.share_slug = None
        unshared_count = 1
        changed.append(f'unshared_playground={pg.id}')

    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400

    _audit('admin.user.moderation', user, f'Moderation update for {user.email}: {", ".join(changed)}', severity='medium')
    db.session.commit()
    return jsonify({
        'user_id': user.id,
        'profile_public': profile_public,
        'unshared_playgrounds': unshared_count,
    }), 200
