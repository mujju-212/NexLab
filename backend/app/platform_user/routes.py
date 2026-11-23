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
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
        if claims and claims.get('sub'):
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

        my_xp = db.session.query(StudentXP.total_xp).filter_by(student_id=user_id).scalar() if user_id else None
        has_global_activity = bool(my_xp and my_xp > 0)
        if user_id and has_global_activity:
            higher_xp_count = db.session.query(func.count(StudentXP.student_id)).filter(
                StudentXP.total_xp > my_xp
            ).scalar() or 0
            global_rank = higher_xp_count + 1
            total_students = db.session.query(func.count(StudentXP.student_id)).filter(
                StudentXP.total_xp > 0
            ).scalar() or 0
            if total_students:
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
    preview_limit = getattr(course, 'free_preview_count', 6)
    if preview_limit is None:
        preview_limit = 6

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
    if (sub.plan_key or 'individual_free').lower() == 'individual_free':
        return False
    if sub.current_period_end is not None and sub.current_period_end <= datetime.utcnow():
        return False
    return True


def _optional_jwt_user_id():
    try:
        from flask_jwt_extended import verify_jwt_in_request, get_jwt
        verify_jwt_in_request(optional=True)
        claims = get_jwt()
        if claims and claims.get('sub'):
            return claims.get('sub')
    except Exception:
        pass
    return None


def _pro_lock_response(exercise, user_id):
    """Return a 403 JSON response if exercise is locked for user_id, else None."""
    preview_limit = getattr(exercise.course, 'free_preview_count', 6)
    if preview_limit is None:
        preview_limit = 6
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


@platform_user_bp.route('/exercises/<exercise_id>', methods=['GET'])
def get_exercise(exercise_id):
    """Public — single exercise detail (hidden test cases excluded)."""
    ex = _ensure_learner_exercise(PlatformExercise.query.get_or_404(exercise_id))
    lock_resp = _pro_lock_response(ex, _optional_jwt_user_id())
    if lock_resp:
        return lock_resp
    return jsonify({'exercise': ex.to_dict()}), 200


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
        'all_passed':   passed_count == len(results),
    }), 200


# ── Authenticated: Submit (save progress) ────────────────────────────────────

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

    # Upsert progress
    prog = PlatformProgress.query.filter_by(
        user_id=g.user_id, exercise_id=exercise_id
    ).first()

    if not prog:
        prog = PlatformProgress(
            user_id=g.user_id,
            exercise_id=exercise_id,
            course_id=ex.course_id,
        )
        db.session.add(prog)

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

            # Real-time Track-2 platform sync
            from app.models.practice import StudentXP, StudentBadge
            from app.platform_rank.rating import compute_student_platform_rating, update_all_platform_ranks
            xp = StudentXP.query.filter_by(student_id=g.user_id).first()
            if not xp:
                xp = StudentXP(student_id=g.user_id)
                db.session.add(xp)
            xp.add_xp(ex.xp_reward)
            xp.update_streak()
            if not StudentBadge.query.filter_by(student_id=g.user_id, badge_id='first_solve').first():
                db.session.add(StudentBadge(student_id=g.user_id, badge_id='first_solve'))
            db.session.flush()
            compute_student_platform_rating(g.user_id, commit=False)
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
    """Submit MCQ answer — reveals correct answer + explanation."""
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

    # Save progress
    prog = PlatformProgress.query.filter_by(
        user_id=g.user_id, exercise_id=exercise_id
    ).first()
    if not prog:
        prog = PlatformProgress(user_id=g.user_id, exercise_id=exercise_id, course_id=ex.course_id)
        db.session.add(prog)

    prog.attempts    = (prog.attempts or 0) + 1
    prog.xp_earned   = prog.xp_earned or 0
    if correct and prog.status != 'solved':
        prog.status  = 'solved'
        prog.best_score = 100.0
        prog.solved_at  = datetime.utcnow()
        prog.xp_earned  = ex.xp_reward
        ex.solves_count = (ex.solves_count or 0) + 1

        from app.models.practice import StudentXP, StudentBadge
        from app.platform_rank.rating import compute_student_platform_rating
        xp = StudentXP.query.filter_by(student_id=g.user_id).first()
        if not xp:
            xp = StudentXP(student_id=g.user_id)
            db.session.add(xp)
        xp.add_xp(ex.xp_reward)
        xp.update_streak()
        if not StudentBadge.query.filter_by(student_id=g.user_id, badge_id='first_solve').first():
            db.session.add(StudentBadge(student_id=g.user_id, badge_id='first_solve'))
        db.session.flush()
        compute_student_platform_rating(g.user_id, commit=False)

    db.session.commit()

    return jsonify({
        'correct':     correct,
        'your_answer': answer,
        'correct_answer': ex.mcq_answer,
        'explanation': ex.mcq_explanation,
        'xp_earned':   prog.xp_earned if correct else 0,
    }), 200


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

    prog = PlatformProgress.query.filter_by(
        user_id=g.user_id, exercise_id=exercise_id
    ).first()
    if not prog:
        prog = PlatformProgress(user_id=g.user_id, exercise_id=exercise_id,
                            course_id=ex.course_id)
        db.session.add(prog)

    already_solved = prog.status == 'solved'
    prog.attempts    = (prog.attempts or 0) + 1
    prog.xp_earned   = prog.xp_earned or 0
    if not already_solved:
        prog.status     = 'solved'
        prog.best_score = 100.0
        prog.solved_at  = datetime.utcnow()
        prog.xp_earned  = ex.xp_reward
        ex.solves_count = (ex.solves_count or 0) + 1

        from app.models.practice import StudentXP, StudentBadge
        from app.platform_rank.rating import compute_student_platform_rating
        xp = StudentXP.query.filter_by(student_id=g.user_id).first()
        if not xp:
            xp = StudentXP(student_id=g.user_id)
            db.session.add(xp)
        xp.add_xp(ex.xp_reward)
        xp.update_streak()
        if not StudentBadge.query.filter_by(student_id=g.user_id, badge_id='first_solve').first():
            db.session.add(StudentBadge(student_id=g.user_id, badge_id='first_solve'))
        db.session.flush()
        compute_student_platform_rating(g.user_id, commit=False)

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
    records = PlatformProgress.query.filter_by(user_id=g.user_id).order_by(
        PlatformProgress.solved_at.desc().nullslast(),
        PlatformProgress.id.desc(),
    ).all()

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
            if not path or not os.path.exists(path):
                from app.practice.routes import _generate_plan_certificate
                prog.certificate_path = _generate_plan_certificate(g.user_id, plan)
                db.session.commit()
                path = prog.certificate_path
            return send_file(path, as_attachment=True, download_name=f'nexlab_certificate_{plan.slug}.pdf')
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

    import html as _html
    from werkzeug.utils import secure_filename
    user = _User.query.get(g.user_id)
    raw_name = user.full_name if user and user.full_name else 'Learner'
    student_name = _html.escape(raw_name)
    course_title = _html.escape(course.title or 'Course')
    course_diff = _html.escape(str(course.difficulty or ''))
    issued_dt = datetime.utcnow()
    issued = issued_dt.strftime('%d %B %Y')
    from app.models.certificates import generate_certificate_code
    cert_code = generate_certificate_code()

    try:
        from app.models.certificates import IssuedCertificate, CertificateTemplate
        existing_cert = IssuedCertificate.query.filter_by(
            user_id=g.user_id,
            course_slug=course.slug,
            track_type='course',
        ).first()
        if existing_cert:
            cert_code = existing_cert.certificate_code
            if existing_cert.issued_at:
                issued = existing_cert.issued_at.strftime('%d %B %Y')
        else:
            for _ in range(10):
                if not IssuedCertificate.query.filter_by(certificate_code=cert_code).first():
                    break
                cert_code = generate_certificate_code()
            default_tpl = CertificateTemplate.query.filter_by(is_default=True, is_active=True).first()
            cert_row = IssuedCertificate(
                certificate_code=cert_code,
                user_id=g.user_id,
                institution_id=user.institution_id if user else None,
                course_slug=course.slug,
                course_title=course.title or 'Course',
                track_type='course',
                template_id=default_tpl.id if default_tpl else None,
                status='active',
                issued_at=issued_dt,
                recipient_name=raw_name,
            )
            db.session.add(cert_row)
            db.session.commit()
    except Exception:
        db.session.rollback()

    cert_id = _html.escape(cert_code)
    verify_url = f'/api/certificates/verify/{cert_code}'

    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  body {{ font-family: Georgia, serif; text-align: center; padding: 60px 40px; color: #2d2438; }}
  .frame {{ border: 6px double #7c3aed; border-radius: 16px; padding: 46px 30px; }}
  .brand {{ letter-spacing: 6px; font-size: 13px; color: #7c3aed; font-weight: bold; }}
  h1 {{ font-size: 34px; margin: 18px 0 4px; letter-spacing: 2px; }}
  .sub {{ font-size: 14px; color: #6b6480; margin-bottom: 26px; }}
  .name {{ font-size: 30px; font-style: italic; margin: 16px 0; border-bottom: 2px solid #c4b5fd; display: inline-block; padding: 0 34px 8px; }}
  .body {{ font-size: 15px; line-height: 1.7; margin: 14px 0 24px; }}
  .meta {{ font-size: 11.5px; color: #9891a6; margin-top: 30px; }}
</style></head><body>
  <div class="frame">
    <div class="brand">NEXLAB ACADEMY</div>
    <h1>Certificate of Completion</h1>
    <p class="sub">This certifies that</p>
    <div class="name">{student_name}</div>
    <p class="body">has successfully completed the interactive curriculum<br/>
       <strong>{course_title}</strong><br/>
       ({total_exercises} exercises &middot; {course_diff})</p>
    <div class="meta">
      Certificate ID: {cert_id} &middot; Issued {issued}<br/>
      Verify at {_html.escape(verify_url)}
    </div>
  </div>
</body></html>"""

    out_dir = pathlib.Path(__file__).parent.parent.parent / 'certificates'
    out_dir.mkdir(exist_ok=True)
    safe_slug = secure_filename(course.slug or 'course') or 'course'
    safe_uid = secure_filename(g.user_id[:8]) or 'user'
    path = out_dir / f'course_{safe_slug}_{safe_uid}.pdf'

    try:
        import pdfkit
        pdf_bytes = pdfkit.from_string(html, False, options={
            'page-size': 'A4', 'orientation': 'Landscape',
            'margin-top': '10mm', 'margin-bottom': '10mm',
        })
        path.write_bytes(pdf_bytes)
        try:
            from app.services.storage import store_file
            store_file(str(path), f'certificates/{path.name}')
        except Exception:
            pass
    except Exception:
        try:
            from app.services.pdf_service import _render_pdf
            pdf_bytes = _render_pdf(html)
            path.write_bytes(pdf_bytes)
            try:
                from app.services.storage import store_file
                store_file(str(path), f'certificates/{path.name}')
            except Exception:
                pass
        except Exception:
            html_path = out_dir / f'course_{safe_slug}_{safe_uid}.html'
            html_path.write_text(html, encoding='utf-8')
            resp = send_file(html_path, as_attachment=True, download_name=f'nexlab_certificate_{safe_slug}.html')
            resp.headers['X-Certificate-Code'] = cert_code
            resp.headers['X-Verify-URL'] = verify_url
            return resp

    resp = send_file(path, as_attachment=True, download_name=f'nexlab_certificate_{safe_slug}.pdf')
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

    user_ids = [r[0] for r in rows]
    users = (
        {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()}
        if user_ids else {}
    )

    return jsonify({'leaderboard': [
        {'rank': i+1, 'user_id': r[0], 'name': users.get(r[0], 'Anonymous'),
         'xp': int(r[1]), 'solved': int(r[2])}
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
            return [r.to_dict() for r in rows]
    except Exception:
        pass
    return [
        {
            'plan_key': 'individual_free',
            'name': 'Free',
            'price_monthly_inr': 0,
            'price_yearly_inr': 0,
            'ai_daily_calls': 10,
        },
        {
            'plan_key': 'individual_pro',
            'name': 'NexLab Pro',
            'price_monthly_inr': 499,
            'price_yearly_inr': 4999,
            'ai_daily_calls': 100,
        },
    ]


@platform_user_bp.route('/billing/invoices', methods=['GET'])
@require_auth
def list_platform_user_invoices():
    """Return live subscription, individual plan catalog, and plan upgrade requests for the signed-in learner."""
    from app.models.certificates import UserSubscription, UserPlanRequest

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

    invoices = [{
        'id': r.id,
        'invoice_number': f'PRO-{r.id[:8].upper()}',
        'description': f'Plan change: {r.current_plan} → {r.requested_plan} ({r.billing_cycle})',
        'amount': f'₹{int(r.amount_inr)}' if r.amount_inr is not None else ('₹4999/yr' if r.billing_cycle == 'yearly' else '₹499/mo'),
        'amount_inr': r.amount_inr,
        'status': r.status,
        'admin_note': r.admin_note,
        'date': r.created_at.isoformat() + 'Z' if r.created_at else None,
    } for r in req_rows]

    has_pending = any(r.status == 'pending' for r in req_rows)
    return jsonify({
        'plan': plan_key,
        'subscription': subscription,
        'available_plans': _get_individual_plans(),
        'has_pending_upgrade': has_pending,
        'requests': [r.to_dict() for r in req_rows],
        'invoices': invoices,
    }), 200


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
        billing_cycle = 'monthly'
    requested_plan = str(data.get('requested_plan') or 'individual_pro').strip()
    notes = str(data.get('notes') or '').strip() or None

    sub = UserSubscription.query.filter_by(user_id=g.user_id).first()
    current_plan = sub.plan_key if sub else 'individual_free'

    existing = UserPlanRequest.query.filter_by(
        user_id=g.user_id,
        status='pending',
    ).order_by(UserPlanRequest.created_at.desc()).first()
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
    import secrets
    from app.models.help import SupportTicket
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    subject = (data.get('subject') or '').strip()
    message = (data.get('message') or '').strip()
    category = (data.get('category') or 'general').strip().lower()
    priority = (data.get('priority') or 'medium').strip().lower()
    if not subject or not message:
        return jsonify({'error': 'subject and message are required.'}), 400
    if category not in ('technical', 'billing', 'academic', 'general', 'security', 'ai', 'account'):
        category = 'general'
    if priority not in ('low', 'medium', 'high', 'urgent'):
        priority = 'medium'

    ticket_kwargs = {
        'ticket_number': f'SUP-{secrets.token_hex(4).upper()}',
        'institution_id': None,
        'user_id': g.user_id,
        'subject': subject[:255],
        'category': category,
        'priority': priority,
        'message': message,
        'status': 'open',
    }
    if hasattr(SupportTicket, 'requester_role'):
        ticket_kwargs['requester_role'] = 'platform_user'

    ticket = SupportTicket(**ticket_kwargs)
    db.session.add(ticket)
    db.session.commit()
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

    user = User.query.get(g.user_id)
    reply = SupportTicketReply(
        ticket_id=ticket.id,
        sender_id=g.user_id,
        sender_role='platform_user',
        sender_name=(user.full_name if user and user.full_name else 'Learner'),
        body=body,
        is_internal=False,
    )
    ticket.updated_at = datetime.utcnow()
    db.session.add(reply)
    db.session.commit()
    return jsonify({'reply': reply.to_dict()}), 201
