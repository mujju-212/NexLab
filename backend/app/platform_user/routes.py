"""
Free Platform Routes — public course catalog + practice execution
Accessible by: platform_user, student, instructor, platform_admin (all authenticated roles)
Course listing is fully PUBLIC (no auth required).
"""
import os
from sqlalchemy import func
from flask import Blueprint, request, jsonify, g, send_file
from app.extensions import db
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.user import User
from app.auth.utils import require_auth, require_role
from app.execution.languages import resolve as resolve_language
from app.exec_engine.availability import execution_is_enabled
from datetime import datetime

platform_user_bp = Blueprint('platform_user', __name__)


# ── Public: Course Catalog ────────────────────────────────────────────────────

@platform_user_bp.route('/courses', methods=['GET'])
def list_courses():
    """Public — list all published platform courses."""
    difficulty = request.args.get('difficulty')
    language   = request.args.get('language')
    tag        = request.args.get('tag')

    q = PlatformCourse.query.filter_by(is_published=True)
    if difficulty:
        q = q.filter_by(difficulty=difficulty)
    if language:
        q = q.filter_by(language=language)

    courses = q.order_by(PlatformCourse.order_index).all()

    if tag:
        courses = [c for c in courses if tag in (c.tags or [])]

    return jsonify({'courses': [c.to_dict() for c in courses]}), 200


@platform_user_bp.route('/courses/<course_id>', methods=['GET'])
def get_course(course_id):
    """Public — course detail with enriched real exercise list and user progress."""
    # Accept slug or UUID
    course = PlatformCourse.query.filter(
        (PlatformCourse.id == course_id) | (PlatformCourse.slug == course_id)
    ).filter_by(is_published=True).first_or_404()

    exercises = course.exercises.filter_by(is_published=True).all()

    # Identify user if authenticated
    user_id = None
    try:
        from flask_jwt_extended import verify_jwt_in_request, get_jwt
        from app.auth.utils import _is_force_logged_out
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
        if claims and claims.get('sub') and not _is_force_logged_out(claims):
            user_id = claims.get('sub')
    except Exception:
        pass

    # Topic summaries are derived only from tags actually attached to exercises.
    topic_counts = {}
    for exercise in exercises:
        for topic in exercise.tags or []:
            name = str(topic).strip()
            if not name:
                continue
            topic_counts.setdefault(name, {'total': 0, 'solved': 0})
            topic_counts[name]['total'] += 1

    solved_ids = set()
    attempted_ids = set()
    if user_id:
        progs = (
            PlatformProgress.query.join(
                PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id
            )
            .filter(
                PlatformProgress.user_id == user_id,
                PlatformProgress.course_id == course.id,
                PlatformExercise.is_published.is_(True),
            )
            .all()
        )
        for p in progs:
            if p.status == 'solved':
                solved_ids.add(p.exercise_id)
            elif p.status == 'attempted':
                attempted_ids.add(p.exercise_id)

    # Compute topic progress from the same exercise tags used to build the catalog.
    for exercise in exercises:
        if exercise.id in solved_ids:
            for topic in exercise.tags or []:
                name = str(topic).strip()
                if name in topic_counts:
                    topic_counts[name]['solved'] += 1
    topics_summary = [
        {
            'name': name,
            'solved': counts['solved'],
            'total': counts['total'],
            'pct': round(counts['solved'] / counts['total'] * 100) if counts['total'] else 0,
        }
        for name, counts in topic_counts.items()
    ]

    total_exercises = len(exercises)
    total_xp = sum(e.xp_reward or 0 for e in exercises)
    solved_count = len(solved_ids)
    attempted_count = len(attempted_ids)
    unsolved_count = max(0, total_exercises - solved_count - attempted_count)
    earned_xp = sum(e.xp_reward or 0 for e in exercises if e.id in solved_ids)
    pct_solved = round((solved_count / total_exercises) * 100) if total_exercises else 0
    pct_xp = round((earned_xp / total_xp) * 100) if total_xp else 0

    rank_in_course = None
    global_rank = None
    top_percentile = None
    try:
        from app.models.practice import StudentXP
        from sqlalchemy import func
        if user_id and solved_count > 0:
            per_user_xp = db.session.query(
                PlatformProgress.user_id.label('user_id'),
                func.sum(PlatformProgress.xp_earned).label('course_xp'),
            ).join(
                PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id
            ).filter(
                PlatformProgress.course_id == course.id,
                PlatformProgress.status == 'solved',
                PlatformExercise.is_published.is_(True),
            ).group_by(PlatformProgress.user_id).subquery()
            better_count = db.session.query(func.count()).select_from(per_user_xp).filter(
                per_user_xp.c.course_xp > earned_xp
            ).scalar() or 0
            rank_in_course = better_count + 1

        my_xp_row = (
            db.session.query(StudentXP.total_xp, StudentXP.problems_solved)
            .filter_by(student_id=user_id)
            .first()
            if user_id else None
        )
        my_xp = (my_xp_row[0] or 0) if my_xp_row else 0
        my_solved = (my_xp_row[1] or 0) if my_xp_row else 0
        has_global_activity = bool(my_xp > 0 and my_solved > 0)
        if user_id and has_global_activity:
            higher_xp_count = db.session.query(func.count(StudentXP.student_id)).filter(
                StudentXP.total_xp > my_xp,
                StudentXP.problems_solved > 0,
            ).scalar() or 0
            global_rank = higher_xp_count + 1
            total_students = db.session.query(func.count(StudentXP.student_id)).filter(
                StudentXP.total_xp > 0,
                StudentXP.problems_solved > 0,
            ).scalar() or 0
            if total_students >= 5:
                top_percentile = max(1, min(100, round((global_rank / total_students) * 100)))
    except Exception:
        pass

    user_progress = {
        "user_id": user_id,
        "solved_count": solved_count,
        "attempted_count": attempted_count,
        "unsolved_count": unsolved_count,
        "earned_xp": earned_xp,
        "total_xp": total_xp,
        "pct_solved": pct_solved,
        "pct_xp": pct_xp,
        "solved_ids": list(solved_ids),
        "attempted_ids": list(attempted_ids),
        "rank_in_course": rank_in_course,
        "global_rank": global_rank,
        "top_percentile": top_percentile,
    }

    exercise_ids = [e.id for e in exercises]
    solved_counts = dict(db.session.query(
        PlatformProgress.exercise_id, func.count(PlatformProgress.id)
    ).filter(
        PlatformProgress.exercise_id.in_(exercise_ids),
        PlatformProgress.status == 'solved',
    ).group_by(PlatformProgress.exercise_id).all()) if exercise_ids else {}

    has_pro = _user_has_pro_access(user_id)
    _fpc = getattr(course, 'free_preview_count', None)
    preview_limit = _fpc if _fpc is not None else 3

    formatted_exercises = []
    for e in exercises:
        # Course outlines need only list metadata; lesson blocks may include large HTML.
        d = e.to_dict(actual_solves=solved_counts.get(e.id, 0), include_content=False)
        is_solved = e.id in solved_ids
        is_attempted = e.id in attempted_ids
        is_locked = (not has_pro and e.order_index > preview_limit and not is_solved)
        d['is_solved'] = is_solved
        d['is_attempted'] = is_attempted
        d['is_locked'] = is_locked
        d['action_label'] = 'Solve Again' if is_solved else ('Unlock' if is_locked else 'Solve')
        solves_count = d.get('solves_count', 0)
        d['solves_display'] = f"{solves_count / 1000:.1f}k solves" if solves_count >= 1000 else f"{solves_count} solves"
        formatted_exercises.append(d)

    course_dict = course.to_dict()
    course_dict['topic_count'] = len(topics_summary)

    return jsonify({
        'course': course_dict,
        'exercises': formatted_exercises,
        'user_progress': user_progress,
        'topics_summary': topics_summary,
    }), 200


def resolve_user_ai_limit_info(user_id):
    """Return (daily_limit, plan_key) for user_id checking custom override -> PlanTier -> PlatformConfig."""
    from app.models.institution import PlatformConfig
    default_limit = int(PlatformConfig.get('platform_user_daily_ai_calls', 10))
    plan_key = 'individual_free'
    if not user_id:
        return default_limit, plan_key
    try:
        from app.models.certificates import UserSubscription
        sub = UserSubscription.query.filter_by(user_id=user_id).first()
        if sub:
            plan_key = sub.plan_key or 'individual_free'
            is_active = (sub.status or '').lower() in ('active', 'trialing')
            not_expired = (sub.current_period_end is None or sub.current_period_end > datetime.utcnow())
            if is_active and not_expired:
                if sub.custom_ai_daily_calls is not None and int(sub.custom_ai_daily_calls) >= 0:
                    return int(sub.custom_ai_daily_calls), plan_key
                try:
                    from app.models.plan_catalog import PlanTier
                    pk_low = plan_key.lower()
                    lookup_keys = [plan_key]
                    if pk_low == 'pro':
                        lookup_keys.append('individual_pro')
                    elif pk_low == 'individual_pro':
                        lookup_keys.append('pro')
                    elif pk_low in ('free', 'basic'):
                        lookup_keys.extend(['individual_free', 'basic', 'free'])
                    elif pk_low == 'individual_free':
                        lookup_keys.extend(['basic', 'free'])
                    elif pk_low in ('individual_ultra', 'ultimate'):
                        lookup_keys.extend(['ultimate', 'individual_ultra'])
                    tier = None
                    if hasattr(PlanTier, 'key'):
                        q = PlanTier.query.filter(PlanTier.key.in_(lookup_keys))
                        if hasattr(PlanTier, 'scope'):
                            q = q.filter(PlanTier.scope == 'individual')
                        tier = q.first()
                    elif hasattr(PlanTier, 'plan_key'):
                        q = PlanTier.query.filter(PlanTier.plan_key.in_(lookup_keys))
                        if hasattr(PlanTier, 'scope'):
                            q = q.filter(PlanTier.scope == 'individual')
                        tier = q.first()
                    if tier and getattr(tier, 'ai_daily_calls', None) is not None and int(tier.ai_daily_calls) >= 0:
                        return int(tier.ai_daily_calls), plan_key
                except Exception:
                    pass
                if plan_key.lower() in ('ultimate', 'individual_ultra'):
                    return 300, plan_key
                if plan_key.lower() in ('pro', 'individual_pro'):
                    return 100, plan_key
    except Exception:
        pass
    return default_limit, plan_key


def resolve_user_ai_daily_limit(user_id) -> int:
    """Return the resolved daily AI call limit for user_id."""
    limit, _ = resolve_user_ai_limit_info(user_id)
    return limit


def _user_has_pro_access(user_id):
    """Return True if user_id has an active/trialing non-free UserSubscription that is not expired."""
    if not user_id:
        return False
    from app.models.certificates import UserSubscription
    sub = UserSubscription.query.filter_by(user_id=user_id).first()
    if not sub:
        return False
    if (sub.status or '').lower() not in ('active', 'trialing'):
        return False
    if (sub.plan_key or 'individual_free').lower() in ('free', 'basic', 'individual_free', ''):
        return False
    if sub.current_period_end is not None and sub.current_period_end <= datetime.utcnow():
        return False
    return True


def _optional_jwt_user_id():
    try:
        from flask_jwt_extended import verify_jwt_in_request, get_jwt
        from app.auth.utils import _is_force_logged_out
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
        if claims and claims.get('sub') and not _is_force_logged_out(claims):
            return claims.get('sub')
    except Exception:
        pass
    return None


def _pro_lock_response(exercise, user_id):
    """Return a 403 JSON response if exercise is locked for user_id, else None."""
    _fpc = getattr(exercise.course, 'free_preview_count', None)
    preview_limit = _fpc if _fpc is not None else 3
    if (exercise.order_index or 0) <= preview_limit:
        return None
    if _user_has_pro_access(user_id):
        return None
    if user_id:
        solved = PlatformProgress.query.filter_by(
            user_id=user_id, exercise_id=exercise.id, status='solved'
        ).first()
        if solved:
            return None
    return jsonify({
        'error': 'This lesson requires a NexLab Pro subscription.',
        'upgrade_required': True,
    }), 403


def _ensure_learner_exercise(exercise):
    """A published exercise is available only while its containing course is live."""
    if not exercise.is_published or not exercise.course or not exercise.course.is_published:
        from flask import abort
        abort(404)
    return exercise


def _get_or_create_progress(user_id, exercise_id, course_id):
    """Fetch and row-lock PlatformProgress, handling concurrent first-time inserts via savepoint."""
    from sqlalchemy.exc import IntegrityError
    _prog_q = PlatformProgress.query.filter_by(user_id=user_id, exercise_id=exercise_id)
    try:
        prog = _prog_q.with_for_update().first()
    except Exception:
        prog = _prog_q.first()
    if prog:
        return prog
    try:
        with db.session.begin_nested():
            prog = PlatformProgress(
                user_id=user_id,
                exercise_id=exercise_id,
                course_id=course_id,
            )
            db.session.add(prog)
            db.session.flush()
        return prog
    except IntegrityError:
        try:
            prog = _prog_q.with_for_update().first()
        except Exception:
            prog = _prog_q.first()
        if prog:
            return prog
        raise


@platform_user_bp.route('/exercises/<exercise_id>', methods=['GET'])
def get_exercise(exercise_id):
    """Public — single exercise detail (hidden test cases excluded)."""
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    user_id = _optional_jwt_user_id()
    lock_resp = _pro_lock_response(ex, user_id)
    if lock_resp:
        return lock_resp
    payload = ex.to_dict()
    if user_id:
        prog = PlatformProgress.query.filter_by(user_id=user_id, exercise_id=ex.id).first()
        if prog:
            payload['last_code'] = prog.last_code
            payload['language_used'] = prog.language_used
            payload['status'] = prog.status
    return jsonify({'exercise': payload}), 200


# ── Authenticated: Run Code ───────────────────────────────────────────────────

def _run_case(lang_id, code, stdin):
    """
    Execute one test case in the Docker sandbox under admission control.

    Returns (result, error): exactly one is non-None. `result` is the
    runner.run() dict; `error` is a ready (response, status) tuple —
    429 + Retry-After when the queue / per-user cap is hit, 503 when the engine
    itself failed (status_id 13). A compile or runtime error in the student's
    own code is a normal `result` (not an error), so the batch keeps going.
    """
    from app.exec_engine import runner as _runner
    from app.exec_engine import admission as _adm
    try:
        with _adm.get().acquire(g.user_id):
            result = _runner.run(code=code, language=lang_id, stdin=stdin or '')
    except _adm.AdmissionError as exc:
        resp = jsonify({'error': str(exc)})
        resp.headers['Retry-After'] = str(exc.retry_after)
        return None, (resp, 429)
    if result.get('status_id') == 13:
        return None, (jsonify({'error': result.get('note') or 'Execution engine error.'}), 503)
    return result, None


@platform_user_bp.route('/exercises/<exercise_id>/run', methods=['POST'])
@require_auth
def run_exercise(exercise_id):
    """
    Run code against public test cases only (no hidden cases exposed).
    Each case executes in the Docker sandbox (fixed 5 s / 256 MB caps).
    """
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    lock_resp = _pro_lock_response(ex, g.user_id)
    if lock_resp:
        return lock_resp
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    raw_code = data.get('code', '')
    raw_lang = data.get('language', 'python')
    code     = raw_code if isinstance(raw_code, str) else ''
    language = raw_lang if isinstance(raw_lang, str) else 'python'

    if not code.strip():
        return jsonify({'error': 'No code provided'}), 400

    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec['engine'] == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400

    visible_cases = [tc for tc in (ex.test_cases or []) if not tc.get('hidden', False)]

    if not execution_is_enabled():
        return jsonify({
            'error': 'Code execution is currently disabled by the platform or unavailable on this server.'
        }), 503

    results = []

    for tc in visible_cases:
        result, err = _run_case(spec['id'], code, tc.get('input', ''))
        if err:
            return err   # infra failure (429/503) — abort the whole batch
        stdout   = (result.get('stdout') or '').strip()
        expected = (tc.get('expected', '') or '').strip()
        passed   = stdout == expected and result.get('status_id') == 3
        results.append({
            'input':          tc.get('input', ''),
            'expected':       expected,
            'output':         stdout,
            'passed':         passed,
            'time_ms':        result.get('time_ms'),
            'memory_kb':      result.get('memory_kb'),
            'status':         result.get('status', 'Unknown'),
            'stderr':         result.get('stderr'),
            'compile_output': result.get('compile_output'),
        })

    passed_count = sum(1 for r in results if r.get('passed'))
    score = round(passed_count / len(results) * 100, 1) if results else 0

    return jsonify({
        'results':      results,
        'passed':       passed_count,
        'total':        len(results),
        'score':        score,
        'all_passed':   bool(results) and passed_count == len(results),
    }), 200


# ── Authenticated: Submit (save progress) ────────────────────────────────────

def _sync_platform_solve_rewards(user_id, exercise):
    """Award XP, streak, milestone badges, and sync Track-2 global rating/rank on course completion."""
    from app.models.practice import StudentXP, StudentBadge, BADGE_CATALOG
    from app.platform_rank.rating import compute_student_platform_rating, update_all_platform_ranks
    from app.db_rls import rls_bypass_context

    def _award_badge(badge_id):
        if badge_id not in BADGE_CATALOG:
            return
        if not StudentBadge.query.filter_by(student_id=user_id, badge_id=badge_id).first():
            db.session.add(StudentBadge(student_id=user_id, badge_id=badge_id))

    xp = StudentXP.query.filter_by(student_id=user_id).first()
    if not xp:
        xp = StudentXP(student_id=user_id)
        db.session.add(xp)
    xp.add_xp(exercise.xp_reward or 0)
    xp.update_streak()

    # Award first_solve ONLY on actual exercise solve (not plain reading)
    if (exercise.exercise_type or '').lower() != 'reading':
        _award_badge('first_solve')

    # Milestone badges matching practice/routes.py
    if (xp.problems_solved or 0) >= 100:
        _award_badge('centurion')
    if (xp.streak_days or 0) >= 7:
        _award_badge('streak_7')
    if (xp.streak_days or 0) >= 30:
        _award_badge('streak_30')
    if (xp.easy_solved or 0) >= 10:
        _award_badge('easy_10')
    if (xp.medium_solved or 0) >= 10:
        _award_badge('medium_10')
    if (xp.hard_solved or 0) >= 5:
        _award_badge('hard_5')

    db.session.flush()

    me = User.query.get(user_id)
    if me:
        if me.institution_id:
            higher = (
                db.session.query(func.count(StudentXP.id))
                .join(User, User.id == StudentXP.student_id)
                .filter(User.institution_id == me.institution_id, StudentXP.total_xp > (xp.total_xp or 0))
                .scalar()
                or 0
            )
        else:
            with rls_bypass_context():
                higher = (
                    db.session.query(func.count(StudentXP.id))
                    .join(User, User.id == StudentXP.student_id)
                    .filter(StudentXP.total_xp > (xp.total_xp or 0))
                    .scalar()
                    or 0
                )
        if higher < 10:
            _award_badge('top_10')

    compute_student_platform_rating(user_id, commit=False)
    update_all_platform_ranks(commit=False)


@platform_user_bp.route('/exercises/<exercise_id>/submit', methods=['POST'])
@require_auth
def submit_exercise(exercise_id):
    """
    Run code against ALL test cases (including hidden), store progress.
    Returns per-test-case results with hidden test cases masked.
    """
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    lock_resp = _pro_lock_response(ex, g.user_id)
    if lock_resp:
        return lock_resp
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    raw_code = data.get('code', '')
    raw_lang = data.get('language', 'python')
    code     = raw_code if isinstance(raw_code, str) else ''
    language = raw_lang if isinstance(raw_lang, str) else 'python'

    if not code.strip():
        return jsonify({'error': 'No code provided'}), 400

    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec['engine'] == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400

    all_cases = ex.test_cases or []
    if not all_cases:
        return jsonify({'error': 'No test cases configured for this exercise'}), 400

    results = []
    passed_count = 0

    if not execution_is_enabled():
        return jsonify({
            'error': 'Code execution is currently disabled by the platform or unavailable on this server.'
        }), 503
    else:
        for tc in all_cases:
            result, err = _run_case(spec['id'], code, tc.get('input', ''))
            if err:
                return err   # infra failure (429/503) — abort before scoring
            stdout   = (result.get('stdout') or '').strip()
            expected = (tc.get('expected', '') or '').strip()
            passed   = (stdout == expected and result.get('status_id') == 3)
            if passed:
                passed_count += 1
            is_hidden = bool(tc.get('hidden', False))
            results.append({
                'input':          '<hidden>' if is_hidden else tc.get('input', ''),
                'expected':       '<hidden>' if is_hidden else expected,
                'output':         '<hidden>' if is_hidden else stdout,
                'passed':         passed,
                'hidden':         is_hidden,
                'time_ms':        result.get('time_ms'),
                'memory_kb':      result.get('memory_kb'),
                'status':         result.get('status', 'Passed' if passed else 'Failed'),
                'stderr':         None if is_hidden else result.get('stderr'),
                'compile_output': None if is_hidden else result.get('compile_output'),
            })

    score = round(passed_count / len(all_cases) * 100, 1)
    solved = passed_count == len(all_cases)

    # Upsert progress (savepoint + row lock to handle concurrent first-time inserts and prevent double-XP)
    prog = _get_or_create_progress(g.user_id, exercise_id, ex.course_id)

    prog.attempts     = (prog.attempts or 0) + 1
    prog.last_code     = code
    prog.language_used = language
    prog.best_score    = prog.best_score or 0.0
    prog.xp_earned     = prog.xp_earned or 0
    was_already_solved = (prog.status == 'solved')
    if score > prog.best_score:
        prog.best_score = score
    if solved:
        if not was_already_solved:
            prog.status    = 'solved'
            prog.solved_at = datetime.utcnow()
            prog.xp_earned = ex.xp_reward
            ex.solves_count = (ex.solves_count or 0) + 1
            _sync_platform_solve_rewards(g.user_id, ex)
    else:
        if not was_already_solved:
            prog.status = 'attempted'

    db.session.commit()

    return jsonify({
        'results':    results,
        'passed':     passed_count,
        'total':      len(all_cases),
        'score':      score,
        'solved':     solved,
        'xp_earned':  prog.xp_earned,
        'status':     prog.status,
    }), 200


# ── Authenticated: MCQ Submit ─────────────────────────────────────────────────

@platform_user_bp.route('/exercises/<exercise_id>/answer', methods=['POST'])
@require_auth
def submit_mcq(exercise_id):
    """Submit MCQ answer — reveals correct answer + explanation once solved."""
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    lock_resp = _pro_lock_response(ex, g.user_id)
    if lock_resp:
        return lock_resp
    if ex.exercise_type != 'mcq':
        return jsonify({'error': 'Not an MCQ exercise'}), 400

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'JSON object body required'}), 400
    raw_answer = payload.get('answer')
    if not isinstance(raw_answer, str) or not raw_answer.strip():
        return jsonify({'error': 'answer must be a non-empty string'}), 400
    answer = raw_answer.strip().upper()
    correct = answer == (ex.mcq_answer or '').upper()

    # Save progress (savepoint + row lock to handle concurrent first-time inserts)
    prog = _get_or_create_progress(g.user_id, exercise_id, ex.course_id)

    prog.attempts    = (prog.attempts or 0) + 1
    prog.xp_earned   = prog.xp_earned or 0
    if correct and prog.status != 'solved':
        prog.status  = 'solved'
        prog.best_score = 100.0
        prog.solved_at  = datetime.utcnow()
        prog.xp_earned  = ex.xp_reward
        ex.solves_count = (ex.solves_count or 0) + 1
        _sync_platform_solve_rewards(g.user_id, ex)

    db.session.commit()

    reveal = bool(correct or prog.status == 'solved')
    resp = {
        'correct':     correct,
        'your_answer': answer,
        'xp_earned':   prog.xp_earned if correct else 0,
    }
    if reveal:
        resp['correct_answer'] = ex.mcq_answer
        resp['explanation'] = ex.mcq_explanation
    return jsonify(resp), 200


# ── Authenticated: My Progress ────────────────────────────────────────────────

@platform_user_bp.route('/exercises/<exercise_id>/complete', methods=['POST'])
@require_auth
def complete_simulation(exercise_id):
    """Mark a simulation experiment or reading module as completed — awards XP once."""
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    lock_resp = _pro_lock_response(ex, g.user_id)
    if lock_resp:
        return lock_resp
    if ex.exercise_type not in ('simulation', 'reading'):
        return jsonify({'error': 'Not a simulation or reading exercise'}), 400

    # Save progress (savepoint + row lock to handle concurrent first-time inserts)
    prog = _get_or_create_progress(g.user_id, exercise_id, ex.course_id)

    already_solved = prog.status == 'solved'
    prog.attempts    = (prog.attempts or 0) + 1
    prog.xp_earned   = prog.xp_earned or 0
    if not already_solved:
        prog.status     = 'solved'
        prog.best_score = 100.0
        prog.solved_at  = datetime.utcnow()
        prog.xp_earned  = ex.xp_reward
        ex.solves_count = (ex.solves_count or 0) + 1
        _sync_platform_solve_rewards(g.user_id, ex)

    db.session.commit()

    return jsonify({
        'solved':     True,
        'xp_earned':  0 if already_solved else ex.xp_reward,
        'status':     prog.status,
    }), 200


@platform_user_bp.route('/progress', methods=['GET'])
@require_auth
def my_progress():
    """Get current user's progress across all platform courses, incorporating StudentXP and Practice solves."""
    from app.models.practice import StudentXP, PracticeSubmission
    records = (
        PlatformProgress.query
        .join(PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id)
        .join(PlatformCourse, PlatformCourse.id == PlatformExercise.course_id)
        .filter(
            PlatformProgress.user_id == g.user_id,
            PlatformExercise.is_published.is_(True),
            PlatformCourse.is_published.is_(True),
        )
        .order_by(
            PlatformProgress.solved_at.desc().nullslast(),
            PlatformProgress.id.desc(),
        )
        .all()
    )

    # Group by course
    by_course = {}
    for r in records:
        cid = r.course_id
        if cid not in by_course:
            by_course[cid] = {'solved': 0, 'attempted': 0, 'xp': 0}
        by_course[cid]['xp'] += (r.xp_earned or 0)
        if r.status == 'solved':
            by_course[cid]['solved'] += 1
        else:
            by_course[cid]['attempted'] += 1

    xp = StudentXP.query.filter_by(student_id=g.user_id).first()
    ex_map = {e.id: e.title for e in PlatformExercise.query.filter(
        PlatformExercise.id.in_([r.exercise_id for r in records])
    ).all()} if records else {}
    course_slug_map = {c.id: c.slug for c in PlatformCourse.query.filter(
        PlatformCourse.id.in_(list(by_course.keys()))
    ).all()} if by_course else {}

    practice_solved = db.session.query(PracticeSubmission.problem_id).filter_by(
        student_id=g.user_id, status='Accepted', is_run=False
    ).distinct().count()

    course_xp = sum(r.xp_earned or 0 for r in records)
    course_solved = sum(1 for r in records if r.status == 'solved')

    return jsonify({
        'total_xp':     max(course_xp, xp.total_xp if xp else 0),
        'total_solved': course_solved + practice_solved,
        'by_course':    by_course,
        'records':      [{**r.to_dict(), 'exercise_title': ex_map.get(r.exercise_id, 'Exercise'), 'course_slug': course_slug_map.get(r.course_id)} for r in records],
    }), 200


@platform_user_bp.route('/courses/<course_id>/certificate', methods=['GET'])
@require_auth
def course_certificate(course_id):
    """Download verified certificate for a completed platform course or study plan."""
    import pathlib
    from flask import current_app
    from app.models.user import User as _User

    course = PlatformCourse.query.filter(
        (PlatformCourse.id == course_id) | (PlatformCourse.slug == course_id),
        PlatformCourse.is_published.is_(True),
    ).first()
    if not course:
        # Check if it's a study plan
        from app.models.practice import StudyPlan, StudyPlanProgress
        plan = StudyPlan.query.filter((StudyPlan.id == course_id) | (StudyPlan.slug == course_id)).first()
        if plan:
            prog = StudyPlanProgress.query.filter_by(student_id=g.user_id, plan_id=plan.id).first()
            if not prog or not prog.completed_at:
                return jsonify({'error': 'Complete the plan first to earn your certificate.'}), 400
            path = prog.certificate_path
            resp_path = os.path.realpath(path) if path else None
            cert_dir = os.path.realpath(os.path.join(current_app.root_path, '..', 'certificates'))
            if (
                not resp_path
                or os.path.commonpath([resp_path, cert_dir]) != cert_dir
                or not os.path.exists(resp_path)
            ):
                try:
                    from app.practice.routes import _generate_plan_certificate
                    prog.certificate_path = _generate_plan_certificate(g.user_id, plan)
                    db.session.commit()
                    path = prog.certificate_path
                    resp_path = os.path.realpath(path) if path else None
                except Exception as exc:
                    current_app.logger.warning('[platform_user] certificate regeneration failed: %s', exc)
                    return jsonify({'error': 'Certificate unavailable.'}), 404
            if (
                not resp_path
                or os.path.commonpath([resp_path, cert_dir]) != cert_dir
                or not os.path.exists(resp_path)
            ):
                return jsonify({'error': 'Certificate unavailable.'}), 404
            cert_row = None
            try:
                from app.models.certificates import IssuedCertificate
                cert_row = IssuedCertificate.query.filter_by(
                    user_id=g.user_id, course_slug=plan.slug, track_type='study_plan'
                ).first()
                if cert_row and (cert_row.status or '').lower() == 'revoked':
                    return jsonify({'error': 'This certificate has been revoked and cannot be downloaded.'}), 403
            except Exception as exc:
                current_app.logger.warning('[platform_user] certificate verify header lookup failed: %s', exc)
            resp = send_file(resp_path, as_attachment=True, download_name=f'nexlab_certificate_{plan.slug}.pdf')
            if cert_row:
                resp.headers['X-Certificate-Code'] = cert_row.certificate_code
                resp.headers['X-Verify-URL'] = f'/verify/{cert_row.certificate_code}'
            return resp
        return jsonify({'error': 'Course not found.'}), 404

    # Check that user solved all published exercises in this course
    total_exercises = PlatformExercise.query.filter_by(course_id=course.id, is_published=True).count()
    if total_exercises == 0:
        return jsonify({'error': 'Course has no exercises.'}), 400

    solved_count = PlatformProgress.query.join(
        PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id
    ).filter(
        PlatformProgress.user_id == g.user_id,
        PlatformProgress.course_id == course.id,
        PlatformProgress.status == 'solved',
        PlatformExercise.is_published.is_(True),
    ).count()

    if solved_count < total_exercises:
        return jsonify({'error': f'Complete all exercises ({solved_count}/{total_exercises} solved) to earn your certificate.'}), 400

    from werkzeug.utils import secure_filename
    from app.services.certificate_renderer import (
        ensure_issued_certificate,
        render_certificate_html,
        write_certificate_pdf_or_html,
    )
    user = _User.query.get(g.user_id)
    raw_name = user.full_name if user and user.full_name else 'Learner'
    issued_dt = datetime.utcnow()

    cert_row, tpl = ensure_issued_certificate(
        user_id=g.user_id,
        recipient_name=raw_name,
        course_slug=course.slug,
        course_title=course.title or 'Course',
        track_type='course',
        institution_id=user.institution_id if user else None,
        issued_at=issued_dt,
        commit=True,
    )
    if (getattr(cert_row, 'status', None) or '').lower() == 'revoked':
        return jsonify({'error': 'This certificate has been revoked and cannot be downloaded.'}), 403
    cert_code = cert_row.certificate_code
    issued = (cert_row.issued_at or issued_dt).strftime('%d %B %Y')
    verify_url = f'/verify/{cert_code}'

    html = render_certificate_html(
        recipient_name=raw_name,
        course_title=course.title or 'Course',
        cert_code=cert_code,
        issued_date_str=issued,
        subtitle_line='has successfully completed all required modules and assessments in the interactive curriculum',
        scope_meta=f'{total_exercises} verified exercises · {(course.difficulty or "Comprehensive").capitalize()} track',
        track_label='COURSE CURRICULUM',
        template=tpl,
    )

    out_dir = pathlib.Path(__file__).parent.parent.parent / 'certificates'
    safe_slug = secure_filename(course.slug or 'course') or 'course'
    safe_code = secure_filename(cert_code) or 'cert'
    stem = f'course_{safe_slug}_{safe_code}'
    pdf_path = out_dir / f'{stem}.pdf'

    if pdf_path.exists():
        resp = send_file(pdf_path, as_attachment=True, download_name=f'nexlab_certificate_{safe_slug}.pdf')
        resp.headers['X-Certificate-Code'] = cert_code
        resp.headers['X-Verify-URL'] = verify_url
        return resp

    out_path, is_pdf = write_certificate_pdf_or_html(html, out_dir, stem)
    if is_pdf:
        try:
            from app.services.storage import store_file
            store_file(str(out_path), f'certificates/{out_path.name}')
        except Exception:
            pass
    ext = 'pdf' if is_pdf else 'html'
    resp = send_file(out_path, as_attachment=True, download_name=f'nexlab_certificate_{safe_slug}.{ext}')
    resp.headers['X-Certificate-Code'] = cert_code
    resp.headers['X-Verify-URL'] = verify_url
    return resp


@platform_user_bp.route('/progress/<course_id>', methods=['GET'])
@require_auth
def course_progress(course_id):
    """Progress for a specific course — which exercises solved/attempted."""
    course = PlatformCourse.query.filter(
        (PlatformCourse.id == course_id) | (PlatformCourse.slug == course_id)
    ).filter_by(is_published=True).first()
    if not course:
        return jsonify({'error': 'Course not found'}), 404
    records = (
        PlatformProgress.query.join(
            PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id
        )
        .filter(
            PlatformProgress.user_id == g.user_id,
            PlatformProgress.course_id == course.id,
            PlatformExercise.is_published.is_(True),
        )
        .all()
    )
    solved_ids = {r.exercise_id for r in records if r.status == 'solved'}
    return jsonify({
        'solved_ids': list(solved_ids),
        'records':    [r.to_dict() for r in records],
    }), 200


# ── Public: Leaderboard ───────────────────────────────────────────────────────

@platform_user_bp.route('/leaderboard/<course_id>', methods=['GET'])
def leaderboard(course_id):
    """Top users by XP earned in a course."""
    from sqlalchemy import func
    from app.models.practice import StudentXP
    course = PlatformCourse.query.filter(
        (PlatformCourse.id == course_id) | (PlatformCourse.slug == course_id)
    ).filter_by(is_published=True).first()
    if not course:
        return jsonify({'error': 'Course not found'}), 404
    rows = db.session.query(
        PlatformProgress.user_id,
        func.sum(PlatformProgress.xp_earned).label('total_xp'),
        func.count(PlatformProgress.id).label('solved'),
    ).join(
        PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id
    ).filter(
        PlatformProgress.course_id == course.id,
        PlatformProgress.status == 'solved',
        PlatformExercise.is_published.is_(True),
    ).group_by(
        PlatformProgress.user_id
    ).order_by(db.text('total_xp DESC')).limit(20).all()

    from app.db_rls import rls_bypass_context

    user_ids = [r[0] for r in rows]
    with rls_bypass_context():
        users = (
            {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()}
            if user_ids else {}
        )
        public_ids = (
            {
                x.student_id
                for x in StudentXP.query.filter(
                    StudentXP.student_id.in_(user_ids),
                    StudentXP.profile_public.is_(True),
                ).all()
            }
            if user_ids else set()
        )
    viewer_id = getattr(g, 'user_id', None)

    return jsonify({'leaderboard': [
        {
            'rank': i + 1,
            'user_id': r[0] if (r[0] in public_ids or (viewer_id and r[0] == viewer_id)) else f'anon-{i + 1}',
            'name': users.get(r[0], 'Anonymous') if (r[0] in public_ids or (viewer_id and r[0] == viewer_id)) else 'Anonymous',
            'xp': int(r[1]),
            'solved': int(r[2]),
        }
        for i, r in enumerate(rows)
    ]}), 200


# ── Platform Admin: Manage Platform Courses ──────────────────────────────────────

@platform_user_bp.route('/admin/courses', methods=['POST'])
@require_role('platform_admin')
def create_course():
    """Legacy compatibility endpoint; creates courses as drafts."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('title'), str) or not isinstance(data.get('slug'), str) or not data['title'].strip() or not data['slug'].strip():
        return jsonify({'error': 'title and slug are required.'}), 400
    if data.get('is_published', False) is not False:
        return jsonify({'error': 'Create the course as a draft, add a complete exercise, then publish it.'}), 400
    slug = data['slug'].strip()
    title = data['title'].strip()
    if len(slug) > 80 or not slug.replace('-', '').replace('_', '').isalnum() or any(ch.isspace() for ch in slug):
        return jsonify({'error': 'slug must be at most 80 characters and contain only letters, numbers, hyphens, and underscores.'}), 400
    if any(data.get(field) is not None and not isinstance(data.get(field), str) for field in ('description', 'difficulty', 'language')):
        return jsonify({'error': 'description, difficulty, and language must be text.'}), 400
    if data.get('difficulty', 'beginner') not in {'beginner', 'intermediate', 'advanced'}:
        return jsonify({'error': 'difficulty must be beginner, intermediate, or advanced.'}), 400
    tags = data.get('tags', [])
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        return jsonify({'error': 'tags must be an array of text values.'}), 400
    order_index = data.get('order_index', 0)
    if isinstance(order_index, bool) or not str(order_index).isdigit():
        return jsonify({'error': 'order_index must be a non-negative integer.'}), 400

    if PlatformCourse.query.filter_by(slug=slug).first():
        return jsonify({'error': 'Slug already exists'}), 409

    course = PlatformCourse(
        slug=slug,
        title=title,
        description=data.get('description'),
        difficulty=data.get('difficulty', 'beginner'),
        tags=data.get('tags', []),
        language=data.get('language', 'python'),
        order_index=int(order_index),
        is_published=False,
    )
    db.session.add(course)
    db.session.flush()
    from app.admin.content import _audit
    _audit('admin.content.course_create', f'Created platform course {title!r} ({slug}) via legacy endpoint', 'course', course.id)
    db.session.commit()
    return jsonify({'course': course.to_dict()}), 201


@platform_user_bp.route('/admin/courses/<course_id>/exercises', methods=['POST'])
@require_role('platform_admin')
def create_exercise(course_id):
    """Add an exercise to a platform course."""
    course = PlatformCourse.query.get_or_404(course_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    title = data.get('title')
    if not isinstance(title, str) or not title.strip():
        return jsonify({'error': 'title is required.'}), 400
    title = title.strip()
    published = data.get('is_published', False)
    if not isinstance(published, bool):
        return jsonify({'error': 'is_published must be a boolean.'}), 400
    exercise_type = data.get('exercise_type', 'coding')
    difficulty = data.get('difficulty', 'easy')
    if not isinstance(exercise_type, str) or exercise_type not in {'coding', 'mcq', 'reading', 'simulation'}:
        return jsonify({'error': 'exercise_type must be coding, mcq, reading, or simulation.'}), 400
    if not isinstance(difficulty, str) or difficulty not in {'easy', 'medium', 'hard'}:
        return jsonify({'error': 'difficulty must be easy, medium, or hard.'}), 400
    for field in ('description', 'hint_text', 'mcq_answer', 'mcq_explanation', 'simulation_path'):
        if data.get(field) is not None and not isinstance(data.get(field), str):
            return jsonify({'error': f'{field} must be text.'}), 400
    test_cases = data.get('test_cases', [])
    allowed_languages = data.get('allowed_languages', ['python'])
    mcq_options = data.get('mcq_options')
    tags = data.get('tags', [])
    if not isinstance(test_cases, list) or not all(
        isinstance(tc, dict) and isinstance(tc.get('input'), str) and isinstance(tc.get('expected'), str)
        and ('hidden' not in tc or isinstance(tc['hidden'], bool)) for tc in test_cases
    ):
        return jsonify({'error': 'test_cases must contain objects with text input and expected values.'}), 400
    if not isinstance(allowed_languages, list) or not all(isinstance(lang, str) for lang in allowed_languages):
        return jsonify({'error': 'allowed_languages must be an array of text values.'}), 400
    if mcq_options is not None and (not isinstance(mcq_options, list) or not all(isinstance(option, str) for option in mcq_options)):
        return jsonify({'error': 'mcq_options must be an array of text values.'}), 400
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        return jsonify({'error': 'tags must be an array of text values.'}), 400
    content_blocks = data.get('content_blocks', [])
    from app.admin.content import _validate_content_blocks
    block_error = _validate_content_blocks(content_blocks)
    if block_error:
        return jsonify({'error': block_error}), 400
    starter_code = data.get('starter_code', {})
    if not isinstance(starter_code, dict) or not all(isinstance(key, str) and isinstance(value, str) for key, value in starter_code.items()):
        return jsonify({'error': 'starter_code must be an object of language-to-code text values.'}), 400
    numeric_values = {}
    for field, default in (('xp_reward', 10), ('order_index', None), ('time_limit_sec', 5), ('memory_limit_kb', 131072)):
        value = data.get(field, default)
        if field == 'order_index' and value is None:
            last_order = db.session.query(db.func.max(PlatformExercise.order_index)).filter_by(course_id=course.id).scalar()
            value = (last_order if last_order is not None else -1) + 1
        if isinstance(value, bool) or isinstance(value, float):
            return jsonify({'error': f'{field} must be an integer.'}), 400
        try:
            numeric_values[field] = int(value)
        except (TypeError, ValueError):
            return jsonify({'error': f'{field} must be an integer.'}), 400
    if not 0 <= numeric_values['xp_reward'] <= 10000 or numeric_values['order_index'] < 0:
        return jsonify({'error': 'xp_reward must be 0–10000 and order_index must be non-negative.'}), 400
    if not 1 <= numeric_values['time_limit_sec'] <= 300 or not 16384 <= numeric_values['memory_limit_kb'] <= 1048576:
        return jsonify({'error': 'time_limit_sec must be 1–300 and memory_limit_kb 16384–1048576.'}), 400

    ex = PlatformExercise(
        course_id=course.id,
        title=title,
        description=data.get('description'),
        hint_text=data.get('hint_text'),
        difficulty=difficulty,
        exercise_type=exercise_type,
        starter_code=starter_code,
        allowed_languages=allowed_languages,
        test_cases=test_cases,
        content_blocks=content_blocks,
        mcq_options=mcq_options,
        mcq_answer=(data.get('mcq_answer') or '').upper() or None,
        mcq_explanation=data.get('mcq_explanation'),
        tags=tags,
        xp_reward=numeric_values['xp_reward'],
        order_index=numeric_values['order_index'],
        time_limit_sec=numeric_values['time_limit_sec'],
        memory_limit_kb=numeric_values['memory_limit_kb'],
        simulation_path=data.get('simulation_path'),
        is_published=published,
    )
    if published:
        from app.admin.content import _validate_exercise
        invalid = _validate_exercise(ex)
        if invalid:
            return jsonify({'error': invalid}), 400
    db.session.add(ex)
    db.session.flush()
    from app.admin.content import _audit
    _audit('admin.content.exercise_create', f'Added exercise {title!r} via legacy endpoint to course {course.slug!r}', 'exercise', ex.id)
    db.session.commit()
    exercise_data = ex.to_dict(include_answer=True)
    exercise_data['is_published'] = bool(ex.is_published)
    return jsonify({'exercise': exercise_data}), 201


@platform_user_bp.route('/admin/courses/<course_id>/publish', methods=['POST'])
@require_role('platform_admin')
def publish_course(course_id):
    """Legacy compatibility endpoint with the same publish checks as admin UI."""
    course = PlatformCourse.query.get_or_404(course_id)
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return jsonify({'error': 'A JSON object is required.'}), 400
    published = data.get('published', True)
    if not isinstance(published, bool):
        return jsonify({'error': 'published must be a boolean.'}), 400
    if published:
        exercises = PlatformExercise.query.filter_by(course_id=course.id, is_published=True).all()
        if not exercises:
            return jsonify({'error': 'Publish at least one complete exercise before publishing the course.'}), 400
        from app.admin.content import _validate_exercise
        for exercise in exercises:
            invalid = _validate_exercise(exercise)
            if invalid:
                return jsonify({'error': f'Exercise “{exercise.title}” is incomplete: {invalid}'}), 400
    if course.is_published != published:
        course.is_published = published
        from app.admin.content import _audit
        _audit('admin.content.course_publish' if published else 'admin.content.course_unpublish',
               f'{"Published" if published else "Unpublished"} platform course {course.slug!r} via legacy endpoint',
               'course', course.id)
        db.session.commit()
    return jsonify({'course': course.to_dict()}), 200

# ── Platform User Billing & Pro Upgrade Requests (P2-S12) ─────────────────────

def _get_individual_plans():
    """Fetch individual-scope PlanTier rows if available, otherwise safe defaults."""
    try:
        from app.models.plan_catalog import PlanTier
        rows = PlanTier.query.filter_by(scope='individual').all()
        if rows:
            plans = []
            for r in rows:
                d = r.to_dict()
                monthly = d.get('price_monthly')
                yearly_total = d.get('price_yearly')
                d.setdefault('plan_key', d.get('key'))
                if monthly is not None:
                    d.setdefault('price_monthly_inr', int(round(monthly)))
                if yearly_total is not None:
                    d.setdefault('price_yearly_total_inr', int(round(yearly_total)))
                    d.setdefault('price_yearly_inr', int(round(yearly_total / 12)) if yearly_total > 0 else 0)
                plans.append(d)
            return plans
    except Exception:
        pass
    return [
        {
            'plan_key': 'individual_free',
            'name': 'Free',
            'price_monthly_inr': 0,
            'price_yearly_inr': 0,
            'price_yearly_total_inr': 0,
            'ai_daily_calls': 10,
        },
        {
            'plan_key': 'individual_pro',
            'name': 'NexLab Pro',
            'price_monthly_inr': 499,
            'price_yearly_inr': 417,
            'price_yearly_total_inr': 4999,
            'ai_daily_calls': 100,
        },
    ]


@platform_user_bp.route('/billing/invoices', methods=['GET'])
@require_auth
def list_platform_user_invoices():
    """Return live subscription, individual plan catalog, real Invoice rows, and plan upgrade requests for the signed-in learner."""
    from app.models.certificates import UserSubscription, UserPlanRequest
    from app.models.billing import Invoice

    sub = UserSubscription.query.filter_by(user_id=g.user_id).first()
    plan_key = sub.plan_key if sub else 'individual_free'
    subscription = sub.to_dict() if sub else {
        'user_id': g.user_id,
        'plan_key': 'individual_free',
        'status': 'active',
        'billing_cycle': 'monthly',
        'current_period_start': None,
        'current_period_end': None,
        'auto_renew': False,
        'custom_ai_daily_calls': None,
    }

    req_rows = UserPlanRequest.query.filter_by(user_id=g.user_id) \
        .order_by(UserPlanRequest.created_at.desc()).limit(20).all()

    real_invoices = Invoice.query.filter_by(user_id=g.user_id) \
        .order_by(Invoice.billing_date.desc(), Invoice.created_at.desc()).limit(50).all()
    covered_refs = {inv.provider_reference for inv in real_invoices if inv.provider_reference}

    invoices = [inv.to_dict() for inv in real_invoices]
    for r in req_rows:
        ref = f'REQ-{r.id[:8].upper()}'
        if ref in covered_refs:
            continue
        if r.status == 'approved' or not real_invoices:
            invoices.append({
                'id': r.id,
                'invoice_number': f'PRO-{r.id[:8].upper()}',
                'description': f'Plan change: {r.current_plan} → {r.requested_plan} ({r.billing_cycle})',
                'amount': r.amount_inr,
                'amount_formatted': f'₹{int(r.amount_inr):,}' if r.amount_inr is not None else ('₹4,999/yr' if r.billing_cycle == 'yearly' else '₹499/mo'),
                'amount_inr': r.amount_inr,
                'billing_scope': 'individual',
                'status': r.status,
                'admin_note': r.admin_note,
                'date': r.created_at.isoformat() + 'Z' if r.created_at else None,
                'is_legacy_request': True,
            })

    has_pending = any(r.status == 'pending' for r in req_rows)
    return jsonify({
        'plan': plan_key,
        'subscription': subscription,
        'available_plans': _get_individual_plans(),
        'has_pending_upgrade': has_pending,
        'requests': [r.to_dict() for r in req_rows],
        'invoices': invoices,
    }), 200


@platform_user_bp.route('/billing/invoices/<invoice_id>/download', methods=['GET'])
def download_platform_user_invoice(invoice_id):
    """Render a printable HTML invoice receipt (default) or JSON (?format=json) for an individual user invoice."""
    import html as _html
    import json as _json
    from flask import make_response
    from sqlalchemy import or_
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

    user, auth_err = validate_manual_token_user(raw_token)
    if auth_err:
        return auth_err

    if user.role == 'platform_admin':
        inv = Invoice.query.filter(or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id)).first_or_404()
    else:
        inv = Invoice.query.filter(
            Invoice.user_id == user.id,
            or_(Invoice.id == invoice_id, Invoice.invoice_number == invoice_id),
        ).first_or_404()

    inv_dict = inv.to_dict()
    line_items = inv_dict['items'] or [{'description': f'{inv.plan} Subscription ({inv.billing_cycle or "monthly"})', 'amount': inv.amount}]

    fmt = (request.args.get('format') or 'html').strip().lower()
    if fmt == 'json':
        receipt_data = {
            'receipt_title': 'NexLab Official Invoice',
            'invoice_number': inv.invoice_number,
            'billing_scope': 'individual',
            'date': inv_dict['date'],
            'due_date': inv_dict['due_date_formatted'],
            'customer': {
                'name': user.full_name or inv_dict.get('user_name') or 'Learner',
                'email': user.email or inv_dict.get('user_email') or '',
            },
            'plan': inv.plan,
            'billing_cycle': inv.billing_cycle or 'monthly',
            'amount': inv.amount,
            'currency': inv.currency or '₹',
            'amount_formatted': inv_dict['amount_formatted'],
            'status': (inv.status or 'pending').upper(),
            'payment_method': inv.payment_method,
            'payment_provider': inv.payment_provider,
            'provider_reference': inv.provider_reference,
            'line_items': line_items,
            'notes': inv.notes or '',
            'issued_by': 'NexLab Virtual Labs Platform',
        }
        response = make_response(_json.dumps(receipt_data, indent=2))
        response.headers['Content-Type'] = 'application/json; charset=utf-8'
        from werkzeug.utils import secure_filename as _sf
        safe_inv_num = _sf(str(inv.invoice_number or 'invoice')) or 'invoice'
        response.headers['Content-Disposition'] = f'attachment; filename="{safe_inv_num}.json"'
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
        <div style="font-weight:600;">{esc(user.full_name or 'Learner')}</div>
        <div style="color:#475569;">{esc(user.email or '')}</div>
      </div>
      <div style="text-align:right;">
        <div class="label">Invoice Date</div>
        <div>{esc(inv_dict['date'] or '')}</div>
        <div class="label" style="margin-top:10px;">Payment Method</div>
        <div>{esc(inv.payment_method or 'Manual')}</div>
      </div>
    </div>
    <table>
      <thead><tr><th>Description</th><th style="text-align:right;">Amount</th></tr></thead>
      <tbody>{rows_html}</tbody>
    </table>
    <div class="total"><span>Total</span><span>{esc(inv_dict['amount_formatted'])}</span></div>
    {f'<div class="notes">{esc(inv.notes)}</div>' if inv.notes else ''}
    <div class="actions"><button class="btn" onclick="window.print()">Print / Save PDF</button></div>
  </div>
</body>
</html>"""
    response = make_response(html_doc)
    response.headers['Content-Type'] = 'text/html; charset=utf-8'
    return response


@platform_user_bp.route('/billing/upgrade-request', methods=['POST'])
@require_auth
def request_pro_upgrade():
    """Record a persisted UserPlanRequest for the signed-in learner."""
    from app.models.academic import AuditLog
    from app.models.certificates import UserSubscription, UserPlanRequest

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400

    billing_cycle = str(data.get('billing_cycle') or 'monthly').strip().lower()
    if billing_cycle not in ('monthly', 'yearly'):
        return jsonify({'error': "billing_cycle must be 'monthly' or 'yearly'."}), 400

    raw_requested = data.get('requested_plan') or data.get('plan') or 'individual_pro'
    requested_plan = str(raw_requested).strip()
    valid_plans = {
        p.get('key') or p.get('plan_key')
        for p in _get_individual_plans()
        if (p.get('key') or p.get('plan_key'))
    }
    valid_plans.update({'individual_pro', 'individual_ultra', 'pro', 'ultimate'})
    if requested_plan not in valid_plans:
        return jsonify({'error': f'Invalid plan: {requested_plan}'}), 400

    raw_notes = data.get('notes')
    if raw_notes is not None and not isinstance(raw_notes, str):
        return jsonify({'error': 'notes must be a string.'}), 400
    notes_str = (raw_notes or '').strip()
    if len(notes_str) > 1000:
        return jsonify({'error': 'notes must be at most 1000 characters.'}), 400
    notes = notes_str or None

    _IND_PLAN_CANONICAL = {
        'free': 'basic',
        'individual_free': 'basic',
        'basic': 'basic',
        'pro': 'pro',
        'individual_pro': 'pro',
        'ultimate': 'ultimate',
        'individual_ultra': 'ultimate',
        'ultra': 'ultimate',
    }
    canon_requested = _IND_PLAN_CANONICAL.get(requested_plan.lower(), requested_plan.lower())
    sub = UserSubscription.query.filter_by(user_id=g.user_id).first()
    current_plan = sub.plan_key if sub else 'individual_free'
    canon_current = _IND_PLAN_CANONICAL.get((current_plan or '').lower(), (current_plan or '').lower())
    if sub:
        is_active = (sub.status or '').lower() in ('active', 'trialing')
        not_expired = (sub.current_period_end is None or sub.current_period_end > datetime.utcnow())
        if is_active and not_expired and canon_current == canon_requested:
            return jsonify({'error': f'You already have an active {requested_plan} subscription.'}), 409

    pending_rows = UserPlanRequest.query.filter_by(
        user_id=g.user_id,
        status='pending',
    ).order_by(UserPlanRequest.created_at.desc()).all()
    existing = next(
        (
            r for r in pending_rows
            if _IND_PLAN_CANONICAL.get((r.requested_plan or '').lower(), (r.requested_plan or '').lower()) == canon_requested
        ),
        None,
    )
    if existing:
        return jsonify({
            'status': 'already_requested',
            'request_id': existing.id,
            'request': existing.to_dict(),
            'message': 'Your NexLab Pro upgrade request is already queued. We will notify you by email once checkout activates.',
        }), 200

    plan_req = UserPlanRequest(
        user_id=g.user_id,
        current_plan=current_plan,
        requested_plan=requested_plan,
        billing_cycle=billing_cycle,
        status='pending',
        notes=notes,
    )
    db.session.add(plan_req)
    db.session.flush()

    db.session.add(AuditLog(
        institution_id=g.institution_id,
        actor_id=g.user_id,
        action='pro_upgrade_request',
        module='Billing',
        target_type='user_plan_request',
        target_id=plan_req.id,
        detail=f'NexLab plan upgrade request: {current_plan} -> {requested_plan} ({billing_cycle})',
        ip_address=request.remote_addr,
        severity='low',
    ))
    db.session.commit()
    return jsonify({
        'status': 'requested',
        'request_id': plan_req.id,
        'request': plan_req.to_dict(),
        'message': 'Upgrade request recorded! Our team will activate your NexLab Pro access and send your invoice by email.',
    }), 201


# ── Direct Individual User Announcements ─────────────────────────────────────

@platform_user_bp.route('/announcements', methods=['GET'])
@require_auth
def list_platform_user_announcements():
    """Return recent sent PlatformAnnouncement rows targeting all users or platform_users."""
    from app.models.platform_ops import PlatformAnnouncement
    rows = (
        PlatformAnnouncement.query
        .filter(
            PlatformAnnouncement.status == 'sent',
            PlatformAnnouncement.audience_type.in_(['all', 'platform_users']),
        )
        .order_by(PlatformAnnouncement.sent_at.desc(), PlatformAnnouncement.created_at.desc())
        .limit(10)
        .all()
    )
    return jsonify({'announcements': [r.to_dict() for r in rows]}), 200


# ── Direct Individual User Support Tickets ───────────────────────────────────

@platform_user_bp.route('/support/tickets', methods=['GET'])
@require_auth
def list_direct_user_tickets():
    """List support tickets opened by the signed-in direct individual user."""
    from app.models.help import SupportTicket
    tickets = SupportTicket.query.filter_by(user_id=g.user_id) \
        .order_by(SupportTicket.created_at.desc()).limit(50).all()
    return jsonify({'tickets': [t.to_dict(include_replies=False) for t in tickets]}), 200


@platform_user_bp.route('/support/tickets', methods=['POST'])
@require_auth
def create_direct_user_ticket():
    """Create a support ticket as a direct individual user (institution_id=None)."""
    import json as _json
    import secrets
    from app.models.help import SupportTicket, compute_sla_deadlines
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    subject = (data.get('subject') or '').strip()
    message = (data.get('message') or '').strip()
    category = (data.get('category') or 'general').strip().lower()
    priority = (data.get('priority') or 'medium').strip().lower()
    if not subject or not message:
        return jsonify({'error': 'subject and message are required.'}), 400
    if len(message) > 5000:
        return jsonify({'error': 'message must be at most 5000 characters.'}), 400
    if category not in ('technical', 'billing', 'academic', 'general', 'security', 'ai', 'account', 'bug', 'feature_request'):
        category = 'general'
    if priority not in ('low', 'medium', 'high', 'urgent'):
        priority = 'medium'

    now = datetime.utcnow()
    sla_fr, sla_res = compute_sla_deadlines(priority, created_at=now)
    def _is_safe_attachment_url(raw_url):
        if not isinstance(raw_url, str):
            return False
        s = raw_url.strip()
        if not s or s.startswith('//'):
            return False
        from urllib.parse import urlparse as _urlparse
        p = _urlparse(s)
        return p.scheme.lower() in ('http', 'https') and bool(p.netloc)

    def _validate_attachments(items):
        if not isinstance(items, list):
            return 'attachments must be a list.'
        for item in items[:10]:
            if isinstance(item, str):
                if not _is_safe_attachment_url(item):
                    return 'Attachment URLs must use http:// or https://.'
            elif isinstance(item, dict):
                for key in ('url', 'href', 'src'):
                    if key in item and item[key] is not None and not _is_safe_attachment_url(item[key]):
                        return 'Attachment URLs must use http:// or https://.'
            else:
                return 'Each attachment must be a URL string or object.'
        return None

    attachments = data.get('attachments')
    attachments_json = None
    if isinstance(attachments, list):
        att_err = _validate_attachments(attachments)
        if att_err:
            return jsonify({'error': att_err}), 400
        attachments_json = _json.dumps(attachments[:10])
    elif attachments is not None:
        return jsonify({'error': 'attachments must be a list.'}), 400
    elif isinstance(data.get('attachments_json'), str):
        try:
            parsed_att = _json.loads(data.get('attachments_json'))
        except (ValueError, TypeError):
            return jsonify({'error': 'attachments_json must be valid JSON.'}), 400
        att_err = _validate_attachments(parsed_att)
        if att_err:
            return jsonify({'error': att_err}), 400
        attachments_json = _json.dumps(parsed_att[:10])

    context_payload = data.get('context')
    context_json = None
    if isinstance(context_payload, (dict, list)):
        context_json = _json.dumps(context_payload)
    elif isinstance(data.get('context_json'), str):
        context_json = data.get('context_json')

    ticket_num = f'SUP-{secrets.token_hex(4).upper()}'
    ticket_kwargs = {
        'ticket_number': ticket_num,
        'institution_id': None,
        'user_id': g.user_id,
        'subject': subject[:255],
        'category': category,
        'priority': priority,
        'message': message,
        'status': 'open',
        'sla_first_response_due': sla_fr,
        'sla_resolution_due': sla_res,
        'attachments_json': attachments_json,
    }
    if hasattr(SupportTicket, 'requester_role'):
        ticket_kwargs['requester_role'] = getattr(g, 'role', None) or 'platform_user'
    if hasattr(SupportTicket, 'context_json') and context_json is not None:
        ticket_kwargs['context_json'] = context_json

    ticket = SupportTicket(**ticket_kwargs)
    db.session.add(ticket)
    db.session.commit()
    try:
        from app.notifications import notify_platform_admins
        user = User.query.get(g.user_id)
        notify_platform_admins(
            notif_type='support',
            title=f'New Learner Ticket #{ticket_num} ({priority.upper()})',
            message=f'{user.full_name if user else "Learner"}: {subject}',
            commit=True,
        )
    except Exception:
        pass
    return jsonify({'ticket': ticket.to_dict(include_replies=True)}), 201


@platform_user_bp.route('/support/tickets/<tid>', methods=['GET'])
@require_auth
def get_direct_user_ticket(tid):
    """Get a single support ticket belonging to the signed-in user."""
    from app.models.help import SupportTicket
    ticket = SupportTicket.query.filter_by(id=tid, user_id=g.user_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404
    return jsonify({'ticket': ticket.to_dict(include_replies=True, include_internal=False)}), 200


@platform_user_bp.route('/support/tickets/<tid>/replies', methods=['POST'])
@require_auth
def reply_direct_user_ticket(tid):
    """Append a reply to a support ticket owned by the signed-in user."""
    from app.models.help import SupportTicket, SupportTicketReply
    ticket = SupportTicket.query.filter_by(id=tid, user_id=g.user_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    body = (data.get('body') or data.get('message') or '').strip()
    if not body:
        return jsonify({'error': 'body is required.'}), 400
    if len(body) > 5000:
        return jsonify({'error': 'Reply message must be at most 5000 characters.'}), 400

    user = User.query.get(g.user_id)
    reply = SupportTicketReply(
        ticket_id=ticket.id,
        sender_id=g.user_id,
        sender_role=getattr(g, 'role', None) or 'platform_user',
        sender_name=(user.full_name if user and user.full_name else 'Learner'),
        body=body,
        is_internal=False,
    )
    if ticket.status in ('resolved', 'closed'):
        ticket.status = 'open'
        ticket.resolved_at = None
    ticket.updated_at = datetime.utcnow()
    db.session.add(reply)
    db.session.commit()
    try:
        from app.notifications import notify_platform_admins
        notify_platform_admins(
            notif_type='support',
            title=f'Reply on Ticket #{ticket.ticket_number}',
            message=f'{user.full_name if user else "Learner"}: {body[:140]}',
            commit=True,
        )
    except Exception:
        pass
    return jsonify({
        'reply': reply.to_dict(),
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 201


@platform_user_bp.route('/support/tickets/<tid>/status', methods=['PATCH'])
@require_auth
def update_direct_user_ticket_status(tid):
    """Allow a direct individual user to close or reopen their own support ticket."""
    from app.models.help import SupportTicket
    ticket = SupportTicket.query.filter_by(id=tid, user_id=g.user_id).first()
    if not ticket:
        return jsonify({'error': 'Support ticket not found.'}), 404
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    new_status = (data.get('status') or '').strip().lower()
    if new_status not in ('open', 'closed'):
        return jsonify({'error': 'status must be open or closed.'}), 400
    ticket.status = new_status
    if new_status == 'open':
        ticket.resolved_at = None
    ticket.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({
        'message': f'Ticket marked as {new_status}.',
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# COURSE NOTES, EDITORIALS & DISCUSSIONS
# ══════════════════════════════════════════════════════════════════════════════

def _resolve_course_by_id_or_slug(course_id: str):
    return PlatformCourse.query.filter(
        (PlatformCourse.id == course_id) | (PlatformCourse.slug == course_id)
    ).filter_by(is_published=True).first()


@platform_user_bp.route('/courses/<course_id>/notes', methods=['GET'])
@require_auth
def list_course_notes(course_id):
    """List the current user's personal revision notes for a course."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    from app.models.practice_extras import CourseNote
    notes = (
        CourseNote.query
        .filter_by(user_id=g.user_id, course_id=course.id)
        .order_by(CourseNote.updated_at.desc())
        .all()
    )
    return jsonify({'notes': [n.to_dict() for n in notes]}), 200


@platform_user_bp.route('/courses/<course_id>/notes', methods=['POST'])
@require_auth
def create_course_note(course_id):
    """Create or update a personal revision note for a course."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_title = data.get('title')
    raw_content = data.get('content')
    if not isinstance(raw_title, str) or not isinstance(raw_content, str):
        return jsonify({'error': 'title and content must be strings.'}), 400
    title = raw_title.strip()
    content = raw_content.strip()
    if not title or not content:
        return jsonify({'error': 'Both title and content are required.'}), 400
    if len(title) > 200 or len(content) > 8000:
        return jsonify({'error': 'Note exceeds maximum allowed length.'}), 400
    note_id = data.get('id')
    exercise_id = data.get('exercise_id')
    if note_id is not None and not isinstance(note_id, str):
        return jsonify({'error': 'id must be a string.'}), 400
    if exercise_id is not None and not isinstance(exercise_id, str):
        return jsonify({'error': 'exercise_id must be a string.'}), 400
    from app.models.practice_extras import CourseNote
    if note_id:
        note = CourseNote.query.filter_by(id=note_id, user_id=g.user_id, course_id=course.id).first()
        if not note:
            return jsonify({'error': 'Note not found.'}), 404
        note.title = title
        note.content = content
        note.exercise_id = exercise_id or note.exercise_id
        db.session.commit()
        return jsonify({'note': note.to_dict()}), 200
    note = CourseNote(
        user_id=g.user_id,
        course_id=course.id,
        exercise_id=exercise_id,
        title=title,
        content=content,
    )
    db.session.add(note)
    db.session.commit()
    return jsonify({'note': note.to_dict()}), 201


@platform_user_bp.route('/courses/<course_id>/notes/<note_id>', methods=['DELETE'])
@require_auth
def delete_course_note(course_id, note_id):
    """Delete a user's personal revision note."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    from app.models.practice_extras import CourseNote
    note = CourseNote.query.filter_by(id=note_id, user_id=g.user_id, course_id=course.id).first()
    if not note:
        return jsonify({'error': 'Note not found.'}), 404
    db.session.delete(note)
    db.session.commit()
    return jsonify({'deleted': True, 'id': note_id}), 200


@platform_user_bp.route('/courses/<course_id>/editorials', methods=['GET'])
def list_course_editorials(course_id):
    """Return structured official editorials and solution approaches for published course exercises."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    exercises = (
        PlatformExercise.query
        .filter_by(course_id=course.id, is_published=True)
        .order_by(PlatformExercise.order_index.asc())
        .all()
    )
    caller_id = _optional_jwt_user_id()
    editorials = []
    for idx, ex in enumerate(exercises):
        hint = (getattr(ex, 'hint_text', None) or '').strip()
        solution = (getattr(ex, 'solution_code', None) or '').strip()
        desc = (getattr(ex, 'description', None) or '').strip()
        if not (hint or solution or desc):
            continue
        is_pro_only = bool(getattr(ex, 'is_pro_only', False))
        pro_lock = _pro_lock_response(ex, caller_id)
        has_pro = _user_has_pro_access(caller_id) if caller_id else False
        ex_locked = (is_pro_only and not has_pro) or (pro_lock is not None)
        editorials.append({
            'id': ex.id,
            'order_index': idx + 1,
            'exercise_id': ex.id,
            'title': ex.title,
            'difficulty': (ex.difficulty or 'easy').capitalize(),
            'exercise_type': getattr(ex, 'exercise_type', 'code') or 'code',
            'summary': desc[:360] + ('...' if len(desc) > 360 else ''),
            'approach': None if ex_locked else (hint or 'Break the problem into input parsing, core logic, and edge-case validation before optimizing.'),
            'solution_code': None if ex_locked else (solution if solution else None),
            'locked': ex_locked,
            'upgrade_required': ex_locked,
            'language': getattr(ex, 'language', None) or course.language or 'python',
        })
    return jsonify({'course_id': course.id, 'course_title': course.title, 'editorials': editorials}), 200


@platform_user_bp.route('/courses/<course_id>/discussions', methods=['GET'])
def list_course_discussions(course_id):
    """List community discussion threads and replies for a course."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    from app.models.practice_extras import CourseDiscussion
    all_posts = (
        CourseDiscussion.query
        .filter_by(course_id=course.id)
        .order_by(CourseDiscussion.created_at.desc())
        .all()
    )
    replies_by_parent = {}
    roots = []
    for post in all_posts:
        if post.parent_id:
            replies_by_parent.setdefault(post.parent_id, []).append(post.to_dict())
        else:
            roots.append(post)
    threads = [
        r.to_dict(replies=list(reversed(replies_by_parent.get(r.id, []))))
        for r in roots
    ]
    return jsonify({'threads': threads}), 200


@platform_user_bp.route('/courses/<course_id>/discussions', methods=['POST'])
@require_auth
def create_course_discussion(course_id):
    """Create a new discussion thread or reply under a course."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_body = data.get('body')
    raw_title = data.get('title')
    raw_tag = data.get('tag')
    parent_id = data.get('parent_id')
    if not isinstance(raw_body, str):
        return jsonify({'error': 'body must be a string.'}), 400
    if raw_title is not None and not isinstance(raw_title, str):
        return jsonify({'error': 'title must be a string.'}), 400
    if raw_tag is not None and not isinstance(raw_tag, str):
        return jsonify({'error': 'tag must be a string.'}), 400
    if parent_id is not None and not isinstance(parent_id, str):
        return jsonify({'error': 'parent_id must be a string.'}), 400
    body = raw_body.strip()
    title = (raw_title or '').strip()
    tag = (raw_tag or 'Question').strip()[:40]
    if not body:
        return jsonify({'error': 'Message body is required.'}), 400
    if not parent_id and not title:
        return jsonify({'error': 'Thread title is required.'}), 400
    if len(body) > 4000 or len(title) > 220:
        return jsonify({'error': 'Post exceeds maximum allowed length.'}), 400
    from app.models.practice_extras import CourseDiscussion
    if parent_id:
        parent = CourseDiscussion.query.filter_by(id=parent_id, course_id=course.id).first()
        if not parent:
            return jsonify({'error': 'Parent thread not found.'}), 404
    post = CourseDiscussion(
        course_id=course.id,
        user_id=g.user_id,
        parent_id=parent_id,
        title=title if not parent_id else None,
        body=body,
        tag=tag or 'Question',
    )
    db.session.add(post)
    db.session.commit()
    return jsonify({'post': post.to_dict(replies=[] if not parent_id else None)}), 201


@platform_user_bp.route('/courses/<course_id>/discussions/<disc_id>/upvote', methods=['POST'])
@require_auth
def upvote_course_discussion(course_id, disc_id):
    """Upvote a discussion thread or reply (persisted per-user dedup across workers/restarts)."""
    course = _resolve_course_by_id_or_slug(course_id)
    if not course:
        return jsonify({'error': 'Course not found.'}), 404
    from sqlalchemy.exc import IntegrityError
    from app.models.practice_extras import CourseDiscussion, CourseDiscussionUpvote
    post = CourseDiscussion.query.filter_by(id=disc_id, course_id=course.id).first()
    if not post:
        return jsonify({'error': 'Discussion post not found.'}), 404

    existing = CourseDiscussionUpvote.query.filter_by(
        discussion_id=post.id, user_id=g.user_id
    ).first()
    if existing:
        return jsonify({
            'id': post.id,
            'upvotes': post.upvotes or 0,
            'already_upvoted': True,
        }), 409

    try:
        db.session.add(CourseDiscussionUpvote(discussion_id=post.id, user_id=g.user_id))
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        post = CourseDiscussion.query.filter_by(id=disc_id, course_id=course.id).first()
        return jsonify({
            'id': post.id if post else disc_id,
            'upvotes': (post.upvotes or 0) if post else 0,
            'already_upvoted': True,
        }), 409

    CourseDiscussion.query.filter_by(id=post.id).update(
        {CourseDiscussion.upvotes: db.func.coalesce(CourseDiscussion.upvotes, 0) + 1},
        synchronize_session=False,
    )
    db.session.commit()
    db.session.refresh(post)
    return jsonify({'id': post.id, 'upvotes': post.upvotes, 'already_upvoted': False}), 200


@platform_user_bp.route('/billing/checkout', methods=['POST'])
@require_role('platform_user')
def create_platform_user_checkout():
    """Initiate a self-serve individual Pro checkout (Razorpay/Stripe when keys exist, else upgrade request)."""
    import os as _os
    import uuid as _uuid
    from app.models.plan_catalog import PlanTier, seed_default_plan_tiers
    from app.models.billing import Invoice
    from app.models.certificates import UserPlanRequest

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_plan_key = data.get('plan_key') if data.get('plan_key') is not None else data.get('requested_plan')
    if raw_plan_key is None:
        plan_key = 'individual_pro'
    elif not isinstance(raw_plan_key, str):
        return jsonify({'error': 'plan_key must be a string.'}), 400
    else:
        plan_key = raw_plan_key.strip().lower()
    raw_cycle = data.get('billing_cycle')
    billing_cycle = (raw_cycle.strip().lower() if isinstance(raw_cycle, str) else 'monthly')
    raw_provider = data.get('provider')
    provider = (raw_provider.strip().lower() if isinstance(raw_provider, str) else 'razorpay')
    if billing_cycle not in ('monthly', 'yearly'):
        billing_cycle = 'monthly'
    if provider not in ('razorpay', 'stripe'):
        provider = 'razorpay'

    if PlanTier.query.filter_by(scope='individual').count() == 0:
        seed_default_plan_tiers()
    lookup_keys = [plan_key]
    if plan_key.startswith('individual_'):
        lookup_keys.append(plan_key[len('individual_'):])
    else:
        lookup_keys.append(f'individual_{plan_key}')
    tier = PlanTier.query.filter(
        PlanTier.scope == 'individual',
        PlanTier.is_active.is_(True),
        PlanTier.key.in_(lookup_keys),
    ).first()
    if not tier:
        return jsonify({'error': f'Unknown or inactive individual plan: {plan_key}'}), 400
    if billing_cycle == 'yearly':
        raw_price = tier.price_yearly if tier.price_yearly is not None else (
            float(tier.price_monthly) * 10.0 if tier.price_monthly is not None else 0.0
        )
    else:
        raw_price = tier.price_monthly if tier.price_monthly is not None else 0.0
    amount = float(raw_price or 0.0)
    if amount <= 0:
        return jsonify({'error': 'Selected plan is not a paid plan.'}), 400
    plan_name = tier.name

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
    currency_code = (getattr(tier, 'currency', None) or 'INR').upper()
    currency_symbol = _CURRENCY_SYMBOLS.get(currency_code, f'{currency_code} ')

    rzp_id = (_os.environ.get('RAZORPAY_KEY_ID') or '').strip()
    rzp_secret = (_os.environ.get('RAZORPAY_KEY_SECRET') or '').strip()
    stripe_key = (_os.environ.get('STRIPE_SECRET_KEY') or '').strip()

    inv_num = f"INV-U-{datetime.utcnow().strftime('%Y%m%d')}-{_uuid.uuid4().hex[:6].upper()}"
    is_gateway = (provider == 'razorpay' and rzp_id and rzp_secret) or (provider == 'stripe' and stripe_key)
    invoice = Invoice(
        institution_id=None,
        user_id=g.user_id,
        billing_scope='individual',
        invoice_number=inv_num,
        amount=amount,
        currency=currency_symbol,
        plan=plan_name,
        billing_cycle=billing_cycle,
        status='pending',
        payment_method=provider.title(),
        payment_provider=provider,
        provider_reference=inv_num if is_gateway else None,
        notes=f'Individual checkout for {plan_key} ({billing_cycle})',
    )
    db.session.add(invoice)
    db.session.flush()

    req = (
        UserPlanRequest.query
        .filter_by(user_id=g.user_id, requested_plan=plan_key, billing_cycle=billing_cycle, status='pending')
        .order_by(UserPlanRequest.created_at.desc())
        .first()
    )
    if req:
        req.amount_inr = amount
        req.notes = f'Checkout invoice {inv_num}'
    else:
        req = UserPlanRequest(
            user_id=g.user_id,
            requested_plan=plan_key,
            billing_cycle=billing_cycle,
            status='pending',
            amount_inr=amount,
            notes=f'Checkout invoice {inv_num}',
        )
        db.session.add(req)
    db.session.commit()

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
            'user_id': g.user_id,
            'plan_key': plan_key,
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
        success_url = f'{origin}/billing?checkout=success&invoice={inv_num}'
        cancel_url = f'{origin}/billing?checkout=cancelled&invoice={inv_num}'
        meta = {
            'invoice_id': invoice.id,
            'invoice_number': inv_num,
            'user_id': g.user_id,
            'plan_key': plan_key,
        }
        try:
            session = _create_stripe_checkout_session(
                secret_key=stripe_key,
                amount_minor=amount_minor,
                currency=currency_code,
                product_name=f'{plan_name} ({billing_cycle})',
                client_reference_id=inv_num,
                success_url=success_url,
                cancel_url=cancel_url,
                metadata=meta,
            )
        except RuntimeError as exc:
            invoice.status = 'failed'
            invoice.notes = f'{invoice.notes or ""} | Gateway error: {exc}'.strip()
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
        'message': 'Pro upgrade request submitted. Payment gateway keys are not enabled in this environment; platform admin can approve directly.',
    }), 201
