"""
Practice Library API Routes
GET  /api/practice/problems                    - list + filter
GET  /api/practice/problems/<slug>             - detail
GET  /api/practice/problems/<slug>/submissions - this student's submission history
POST /api/practice/problems/<slug>/run         - run vs sample cases
POST /api/practice/problems/<slug>/submit      - judge vs all cases, award XP/badges
GET  /api/practice/topics                      - all topics + counts
GET  /api/practice/daily                       - today's daily challenge
GET  /api/practice/quest/stats                 - XP, level, streak, badges, rank
GET  /api/practice/quest/leaderboard           - top students (institution / global)
POST /api/practice/quest/daily-checkin         - advance streak once per day
GET  /api/practice/plans                       - study plans list
GET  /api/practice/plans/<plan_id>             - plan detail with sections
POST /api/practice/plans/<id>/enroll           - enroll in plan
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_role
from app.extensions import db, limiter
from app.exec_engine.availability import execution_is_enabled
from app.models.practice import (
    Problem, PracticeTestCase, PracticeSubmission,
    StudyPlan, StudyPlanSection, StudyPlanProgress,
    StudentXP, StudentBadge, BADGE_CATALOG, XP_TABLE
)
from datetime import date, datetime, timedelta, time
import hashlib
import calendar
import re
import logging
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

practice_bp = Blueprint('practice', __name__)


def _get_or_create_xp(student_id, lock=False):
    q = StudentXP.query.filter_by(student_id=student_id)
    if lock:
        try:
            xp = q.with_for_update().first()
        except Exception:
            db.session.rollback()
            xp = q.first()
    else:
        xp = q.first()
    if not xp:
        try:
            with db.session.begin_nested():
                xp = StudentXP(student_id=student_id)
                db.session.add(xp)
                db.session.flush()
        except IntegrityError:
            xp = q.with_for_update().first() if lock else q.first()
            if not xp:
                xp = q.first()
    return xp


def _award_badge(student_id, badge_id):
    """Insert a badge if the student doesn't already have it (idempotent)."""
    if badge_id not in BADGE_CATALOG:
        return
    exists = StudentBadge.query.filter_by(student_id=student_id, badge_id=badge_id).first()
    if not exists:
        db.session.add(StudentBadge(student_id=student_id, badge_id=badge_id))


def _resolve_plan_ref_map(refs):
    """Map declared problem_ids (either Problem.slug OR Problem.id UUID) to active Problem.slug."""
    clean = [str(r) for r in (refs or []) if r]
    if not clean:
        return {}
    ref_set = set(clean)
    rows = db.session.query(Problem.id, Problem.slug).filter(
        Problem.is_active.is_(True),
        db.or_(Problem.slug.in_(ref_set), Problem.id.in_(ref_set)),
    ).all()
    mapping = {}
    for pid, pslug in rows:
        mapping[str(pslug)] = pslug
        mapping[str(pid)] = pslug
    return mapping


def _available_plan_slugs(plan):
    """Return only plan slugs that resolve to a real active problem record (accepts slugs or UUIDs)."""
    declared = []
    for section in plan.sections:  # relationship is lazy/dynamic
        declared.extend(section.problem_ids or [])
    if not declared:
        return []
    ref_map = _resolve_plan_ref_map(declared)
    available = []
    seen = set()
    for ref in declared:
        resolved = ref_map.get(str(ref))
        if resolved and resolved not in seen:
            available.append(resolved)
            seen.add(resolved)
    return available


def _plan_display_title(plan, available_count):
    """Clarify numbered roadmap names when fewer problems are currently linked."""
    match = re.search(r'(?<!\d)(\d+)(?!\d)', plan.title or '')
    if match and int(match.group(1)) != available_count:
        return f'{plan.title} ({available_count} available)'
    return plan.title


def _update_plan_progress(student_id, problem_slug):
    """Update enrolled plans using only problems currently available to solve."""
    progs = StudyPlanProgress.query.filter_by(student_id=student_id).all()
    for prog in progs:
        plan = StudyPlan.query.get(prog.plan_id)
        if not plan:
            continue
        all_slugs = _available_plan_slugs(plan)
        if problem_slug not in all_slugs:
            continue
        solved = set(prog.solved_slugs or []) & set(all_slugs)
        solved.add(problem_slug)
        prog.solved_slugs = sorted(solved)  # reassign so JSON change is tracked
        if all_slugs and solved.issuperset(all_slugs) and not prog.completed_at:
            prog.completed_at = datetime.utcnow()
            if plan.badge_id and not prog.badge_awarded:
                _award_badge(student_id, plan.badge_id)
                prog.badge_awarded = True
            # F7 — plan-completion certificate (PDF, idempotent)
            if not prog.certificate_path:
                try:
                    prog.certificate_path = _generate_plan_certificate(student_id, plan)
                except Exception as exc:
                    from flask import current_app as _app
                    _app.logger.warning('[practice] certificate generation failed: %s', exc)


def _generate_plan_certificate(student_id, plan) -> str:
    """Render a completion certificate PDF via pdfkit (same infra as lab records)."""
    import pathlib
    from werkzeug.utils import secure_filename
    from flask import current_app as _app
    from app.models.user import User as _User
    from app.services.certificate_renderer import (
        ensure_issued_certificate,
        render_certificate_html,
        write_certificate_pdf_or_html,
    )

    user = _User.query.get(student_id)
    raw_name = user.full_name if user and user.full_name else 'Student'
    issued_dt = datetime.utcnow()

    cert_row, tpl = ensure_issued_certificate(
        user_id=student_id,
        recipient_name=raw_name,
        course_slug=plan.slug,
        course_title=plan.title or 'Practice Plan',
        track_type='study_plan',
        institution_id=user.institution_id if user else None,
        issued_at=issued_dt,
        commit=False,
    )
    cert_code = cert_row.certificate_code
    issued = (cert_row.issued_at or issued_dt).strftime('%d %B %Y')
    avail_count = len(_available_plan_slugs(plan))
    diff_label = str(plan.difficulty_mix or 'Mixed difficulty')

    html = render_certificate_html(
        recipient_name=raw_name,
        course_title=plan.title or 'Practice Plan',
        cert_code=cert_code,
        issued_date_str=issued,
        subtitle_line='has successfully solved all required algorithmic challenges in the structured study plan',
        scope_meta=f'{avail_count} solved problems · {diff_label}',
        track_label='STUDY PLAN TRACK',
        template=tpl,
    )

    out_dir = pathlib.Path(__file__).parent.parent.parent / 'certificates'
    safe_slug = secure_filename(plan.slug or 'plan') or 'plan'
    safe_code = secure_filename(cert_code) or 'cert'
    out_path, is_pdf = write_certificate_pdf_or_html(html, out_dir, f'plan_{safe_slug}_{safe_code}')
    if is_pdf:
        try:
            from app.services.storage import store_file
            store_file(str(out_path), f'certificates/{out_path.name}')
        except Exception as exc:
            _app.logger.warning('[practice] certificate storage upload failed for %s: %s', out_path.name, exc)
    return str(out_path)


def _reward_solve(student_id, problem, xp_earned, elapsed_sec=None):
    """First-time accepted solve: add XP, bump difficulty counters, streak, badges,
    study-plan progress, and the leaderboard (top_10) / speed_demon badges."""
    from sqlalchemy import func
    from app.models.user import User

    xp = _get_or_create_xp(student_id)
    xp.add_xp(xp_earned)
    xp.update_streak()
    # None-safe counters: the row may have been created this request.
    xp.problems_solved = (xp.problems_solved or 0) + 1
    if problem.difficulty == 'Easy':
        xp.easy_solved = (xp.easy_solved or 0) + 1
    elif problem.difficulty == 'Medium':
        xp.medium_solved = (xp.medium_solved or 0) + 1
    elif problem.difficulty == 'Hard':
        xp.hard_solved = (xp.hard_solved or 0) + 1

    # Milestone badges
    if xp.problems_solved == 1:
        _award_badge(student_id, 'first_solve')
    if xp.problems_solved >= 100:
        _award_badge(student_id, 'centurion')
    if xp.streak_days >= 7:
        _award_badge(student_id, 'streak_7')
    if xp.streak_days >= 30:
        _award_badge(student_id, 'streak_30')
    if xp.easy_solved >= 10:
        _award_badge(student_id, 'easy_10')
    if xp.medium_solved >= 10:
        _award_badge(student_id, 'medium_10')
    if xp.hard_solved >= 5:
        _award_badge(student_id, 'hard_5')

    # Speed demon — accepted within 5 minutes of opening (server-verified elapsed_sec)
    if isinstance(elapsed_sec, (int, float)) and not isinstance(elapsed_sec, bool) and 10 <= elapsed_sec <= 300:
        _award_badge(student_id, 'speed_demon')

    # Top 10 of the learner's leaderboard (institution board for students, global board for direct users)
    me = User.query.get(student_id)
    if me:
        if me.institution_id:
            higher = (
                db.session.query(func.count(StudentXP.id))
                .join(User, User.id == StudentXP.student_id)
                .filter(User.institution_id == me.institution_id, StudentXP.total_xp > xp.total_xp)
                .scalar()
                or 0
            )
        else:
            from app.db_rls import rls_bypass_context
            with rls_bypass_context():
                higher = (
                    db.session.query(func.count(StudentXP.id))
                    .join(User, User.id == StudentXP.student_id)
                    .filter(StudentXP.total_xp > xp.total_xp)
                    .scalar()
                    or 0
                )
        if higher < 10:
            _award_badge(student_id, 'top_10')

    # Study-plan progress + plan-completion badges
    _update_plan_progress(student_id, problem.slug)

    # Precompute and update Track-2 PlatformRating in DB for fast O(1) reads
    try:
        from app.platform_rank.rating import compute_student_platform_rating, update_all_platform_ranks
        compute_student_platform_rating(student_id, commit=False)
        update_all_platform_ranks(commit=False)
    except Exception:
        logger.exception("Failed to update platform rating for student_id=%s", student_id)

    return xp


# ── Problem List ──────────────────────────────────────────────────────────────

@practice_bp.route('/problems', methods=['GET'])
@require_role('student', 'platform_user')
def list_problems():
    """List problems with optional filters: topic, difficulty, status, search"""
    q = Problem.query.filter_by(is_active=True)

    topic = request.args.get('topic')
    difficulty = request.args.get('difficulty')
    search = request.args.get('search', '').strip()

    if topic:
        from app.platform_rank.blended import expand_topic_aliases
        aliases = expand_topic_aliases(topic)
        q = q.filter(Problem.nexlab_topic.in_(aliases))
    if difficulty:
        q = q.filter_by(difficulty=difficulty)
    if search:
        q = q.filter(Problem.title.ilike(f'%{search}%'))

    total = q.count()
    from sqlalchemy.orm import defer
    safe_lc_int = db.cast(
        db.case((Problem.lc_id.op('~')('^[0-9]+$'), Problem.lc_id), else_=None),
        db.Integer,
    )
    ordered_q = q.options(
        defer(Problem.description),
        defer(Problem.examples),
        defer(Problem.constraints),
        defer(Problem.hints),
        defer(Problem.starter_code),
    ).order_by(safe_lc_int.asc().nullslast(), Problem.title.asc())

    raw_page = request.args.get('page')
    raw_per_page = request.args.get('per_page')
    fetch_all = request.args.get('all', '').strip() == '1'

    if raw_page is not None or raw_per_page is not None:
        try:
            page = max(1, int(raw_page or 1))
            per_page = max(1, min(int(raw_per_page or 100), 100))
        except (ValueError, TypeError):
            return jsonify({'error': 'page and per_page must be integers'}), 400
        problems = ordered_q.offset((page - 1) * per_page).limit(per_page).all()
    elif fetch_all:
        page = 1
        per_page = total
        problems = ordered_q.all()
    else:
        page = 1
        per_page = 100
        problems = ordered_q.limit(per_page).all()

    # Fetch this student's solved/attempted statuses scoped to the returned page
    solved = set()
    attempted = set()
    problem_ids = [p.id for p in problems]
    if problem_ids:
        subs = PracticeSubmission.query.filter(
            PracticeSubmission.student_id == g.user_id,
            PracticeSubmission.is_run.is_(False),
            PracticeSubmission.problem_id.in_(problem_ids),
        ).with_entities(
            PracticeSubmission.problem_id, PracticeSubmission.status
        ).distinct().all()
        for sub in subs:
            if sub.status == 'Accepted':
                solved.add(sub.problem_id)
            else:
                attempted.add(sub.problem_id)

    result = []
    for p in problems:
        d = p.to_list_dict()
        if p.id in solved:
            d['status'] = 'solved'
        elif p.id in attempted:
            d['status'] = 'attempted'
        else:
            d['status'] = 'todo'
        result.append(d)

    return jsonify({
        'problems': result,
        'total': total,
        'page': page,
        'per_page': per_page,
    }), 200


# ── Problem Detail ────────────────────────────────────────────────────────────

@practice_bp.route('/problems/<slug>', methods=['GET'])
@require_role('student', 'platform_user')
def get_problem(slug):
    problem = Problem.query.filter_by(slug=slug, is_active=True).first_or_404()

    # Sample test cases (visible)
    samples = PracticeTestCase.query.filter_by(
        problem_id=problem.id, is_sample=True
    ).order_by(PracticeTestCase.order_index).all()

    # Student's submissions for this problem
    my_subs = PracticeSubmission.query.filter_by(
        student_id=g.user_id, problem_id=problem.id, is_run=False
    ).order_by(PracticeSubmission.submitted_at.desc()).limit(10).all()

    # Navigation: prev and next problems
    prev_prob = None
    next_prob = None
    try:
        curr_lc = int(problem.lc_id) if problem.lc_id and str(problem.lc_id).isdigit() else None
        if curr_lc is not None:
            prev_prob = Problem.query.filter(
                Problem.is_active == True,
                db.cast(Problem.lc_id, db.Integer) < curr_lc
            ).order_by(db.cast(Problem.lc_id, db.Integer).desc()).first()
            next_prob = Problem.query.filter(
                Problem.is_active == True,
                db.cast(Problem.lc_id, db.Integer) > curr_lc
            ).order_by(db.cast(Problem.lc_id, db.Integer).asc()).first()
    except Exception:
        pass

    if not prev_prob:
        prev_prob = Problem.query.filter(
            Problem.is_active == True,
            Problem.id < problem.id
        ).order_by(Problem.id.desc()).first()
    if not next_prob:
        next_prob = Problem.query.filter(
            Problem.is_active == True,
            Problem.id > problem.id
        ).order_by(Problem.id.asc()).first()

    return jsonify({
        'problem': problem.to_dict(include_description=True),
        'sample_cases': [tc.to_dict() for tc in samples],
        'my_submissions': [s.to_dict(include_code=True) for s in my_subs],
        'prev_slug': prev_prob.slug if prev_prob else None,
        'next_slug': next_prob.slug if next_prob else None,
    }), 200


@practice_bp.route('/problems/<slug>/submissions', methods=['GET'])
@require_role('student', 'platform_user')
def problem_submissions(slug):
    """Full submission history for the current student on this problem (newest first).
    Includes code (owner-scoped) so the UI can diff consecutive attempts."""
    problem = Problem.query.filter_by(slug=slug, is_active=True).first_or_404()
    subs = PracticeSubmission.query.filter_by(
        student_id=g.user_id, problem_id=problem.id, is_run=False
    ).order_by(PracticeSubmission.submitted_at.desc()).all()
    return jsonify({
        'problem_slug': slug,
        'submissions': [s.to_dict(include_code=True) for s in subs],
        'total': len(subs),
    }), 200


@practice_bp.route('/submissions/recent', methods=['GET'])
@require_role('student', 'platform_user')
def recent_submissions():
    """Recent submissions across all practice problems for the current student/platform_user."""
    try:
        limit = max(1, min(int(request.args.get('limit', 15)), 100))
    except (ValueError, TypeError):
        return jsonify({'error': 'limit must be an integer'}), 400
    subs = PracticeSubmission.query.filter_by(
        student_id=g.user_id, is_run=False
    ).order_by(PracticeSubmission.submitted_at.desc()).limit(limit).all()

    problem_ids = list({s.problem_id for s in subs if s.problem_id})
    problems_by_id = {
        p.id: p for p in Problem.query.filter(Problem.id.in_(problem_ids)).all()
    } if problem_ids else {}

    result = []
    for s in subs:
        prob = problems_by_id.get(s.problem_id)
        result.append({
            'id': s.id,
            'problem_id': s.problem_id,
            'title': prob.title if prob else 'Algorithm Problem',
            'slug': prob.slug if prob else '',
            'difficulty': prob.difficulty if prob else 'Easy',
            'status': s.status,
            'is_solved': s.status == 'Accepted',
            'language': s.language,
            'passed': s.passed,
            'total': s.total,
            'time_ms': s.time_ms,
            'memory_kb': s.memory_kb,
            'xp_earned': s.xp_earned,
            'submitted_at': s.submitted_at.isoformat() + 'Z' if s.submitted_at else None,
        })
    return jsonify({
        'submissions': result,
        'total': len(result)
    }), 200


@practice_bp.route('/profile-overview', methods=['GET'])
@require_role('student', 'platform_user')
def profile_overview():
    """Consolidated profile stats with problem library totals, solve counts, and difficulty breakdown."""
    xp = _get_or_create_xp(g.user_id)

    total_easy = Problem.query.filter_by(difficulty='Easy', is_active=True).count()
    total_medium = Problem.query.filter_by(difficulty='Medium', is_active=True).count()
    total_hard = Problem.query.filter_by(difficulty='Hard', is_active=True).count()

    all_subs = PracticeSubmission.query.filter_by(student_id=g.user_id, is_run=False).all()
    accepted_subs = [s for s in all_subs if s.status == 'Accepted']
    solved_problem_ids = set([s.problem_id for s in accepted_subs])
    attempted_problem_ids = set([s.problem_id for s in all_subs if s.problem_id not in solved_problem_ids])

    # Difficulties of solved problems
    solved_probs = Problem.query.filter(Problem.id.in_(list(solved_problem_ids))).all() if solved_problem_ids else []
    easy_solved = sum(1 for p in solved_probs if p.difficulty == 'Easy')
    medium_solved = sum(1 for p in solved_probs if p.difficulty == 'Medium')
    hard_solved = sum(1 for p in solved_probs if p.difficulty == 'Hard')

    total_submissions = len(all_subs)
    acceptance_rate = round((len(accepted_subs) / max(1, total_submissions)) * 100, 1) if total_submissions > 0 else 0

    return jsonify({
        'total_xp': xp.total_xp,
        'streak_days': xp.streak_days or 0,
        'longest_streak': getattr(xp, 'longest_streak', None) or xp.streak_days or 0,
        'problems_solved': xp.problems_solved or len(solved_problem_ids),
        'total_solved': max(len(solved_problem_ids), xp.problems_solved or 0),
        'total_attempted': len(attempted_problem_ids),
        'total_submissions': total_submissions,
        'acceptance_rate': acceptance_rate,
        'easy': {
            'solved': easy_solved,
            'total': total_easy,
            'percentage': round((easy_solved / total_easy) * 100, 1) if total_easy else None,
        },
        'medium': {
            'solved': medium_solved,
            'total': total_medium,
            'percentage': round((medium_solved / total_medium) * 100, 1) if total_medium else None,
        },
        'hard': {
            'solved': hard_solved,
            'total': total_hard,
            'percentage': round((hard_solved / total_hard) * 100, 1) if total_hard else None,
        },
    }), 200


# ── Topics ────────────────────────────────────────────────────────────────────

@practice_bp.route('/topics', methods=['GET'])
@require_role('student', 'platform_user')
def list_topics():
    """All topic groups with problem counts, difficulty breakdown, and student's solved count."""
    from sqlalchemy import func

    # Total per topic
    topic_counts = db.session.query(
        Problem.nexlab_topic,
        func.count(Problem.id).label('total')
    ).filter_by(is_active=True).group_by(Problem.nexlab_topic).all()

    # Breakdown by difficulty
    diff_counts = db.session.query(
        Problem.nexlab_topic,
        Problem.difficulty,
        func.count(Problem.id).label('cnt')
    ).filter_by(is_active=True).group_by(Problem.nexlab_topic, Problem.difficulty).all()

    diff_map = {}
    for t, d, cnt in diff_counts:
        diff_map.setdefault(t, {})[d] = cnt

    # Student's solved per topic
    solved_ids = db.session.query(PracticeSubmission.problem_id).filter_by(
        student_id=g.user_id, status='Accepted', is_run=False
    ).distinct().subquery()

    solved_by_topic = db.session.query(
        Problem.nexlab_topic,
        func.count(Problem.id).label('solved')
    ).join(solved_ids, Problem.id == solved_ids.c.problem_id
    ).group_by(Problem.nexlab_topic).all()

    solved_map = {row.nexlab_topic: row.solved for row in solved_by_topic}

    solved_diff = db.session.query(
        Problem.nexlab_topic,
        Problem.difficulty,
        func.count(Problem.id).label('cnt')
    ).join(solved_ids, Problem.id == solved_ids.c.problem_id
    ).group_by(Problem.nexlab_topic, Problem.difficulty).all()

    solved_diff_map = {}
    for t, d, cnt in solved_diff:
        solved_diff_map.setdefault(t, {})[d] = cnt

    TOPIC_DESCRIPTIONS = {
        'Array': 'Fundamental array problems and techniques.',
        'String': 'String manipulation and pattern matching.',
        'Hash Table': 'Hashing, maps, and frequency counting.',
        'Stack': 'Stack data structure and applications.',
        'Queue': 'Queue and deque based problems.',
        'Linked List': 'Singly, doubly and circular linked lists.',
        'Tree': 'Binary trees, BST, and tree traversals.',
        'Graph': 'Graph algorithms and network problems.',
        'Dynamic Programming': 'DP from basics to advanced.',
        'Greedy': 'Greedy algorithms and optimization.',
        'Backtracking': 'Recursive exploration and state space search.',
        'Binary Search': 'Binary search and search space problems.',
        'Bit Manipulation': 'Bitwise operations and low-level tricks.',
        'Math': 'Number theory and mathematical problems.',
        'Two Pointers': 'Two pointer and sliding window techniques.',
        'Sliding Window': 'Fixed and dynamic sliding window patterns.',
        'Heap': 'Priority queues, heaps and top-K elements.',
        'Trie': 'Prefix trees for efficient string retrieval.',
        'Matrix': '2D grids, matrix operations and traversals.',
        'Recursion': 'Divide-and-conquer and recursive definitions.',
        'Sorting': 'Sorting algorithms and comparator patterns.',
        'SQL': 'Relational queries, joins, groupings and aggregates.',
    }

    # Section grouping (matches plan)
    SECTION_MAP = {
        'Foundations':      ['Array', 'Matrix', 'String', 'Math', 'Number Theory', 'Sorting', 'Recursion'],
        'Data Structures':  ['Hash Table', 'Linked List', 'Stack', 'Monotonic Stack', 'Queue',
                             'Heap', 'Tree', 'Trie', 'Binary Search Tree', 'Segment Tree', 'Design'],
        'Algorithms':       ['Binary Search', 'Two Pointers', 'Sliding Window', 'Prefix Sum',
                             'Greedy', 'Backtracking', 'Dynamic Programming', 'Bit Manipulation'],
        'Graphs':           ['Graph', 'Union Find'],
        'SQL & Shell':      ['SQL', 'Shell'],
    }
    section_of = {}
    for sec, topics in SECTION_MAP.items():
        for t in topics:
            section_of[t] = sec

    result = []
    for row in topic_counts:
        t = row.nexlab_topic
        dm = diff_map.get(t, {})
        sdm = solved_diff_map.get(t, {})
        result.append({
            'topic':        t,
            'section':      section_of.get(t, 'Other'),
            'description':  TOPIC_DESCRIPTIONS.get(t, f'Core problems and algorithms for {t}.'),
            'total':        row.total,
            'solved':       solved_map.get(t, 0),
            'easy_total':   dm.get('Easy', 0),
            'medium_total': dm.get('Medium', 0),
            'hard_total':   dm.get('Hard', 0),
            'easy_solved':   sdm.get('Easy', 0),
            'medium_solved': sdm.get('Medium', 0),
            'hard_solved':   sdm.get('Hard', 0),
        })

    result.sort(key=lambda x: (x['section'], -x['total'], x['topic']))
    return jsonify({'topics': result}), 200


# ── Daily Challenge ───────────────────────────────────────────────────────────

def _get_daily_index_cached():
    """Cached lightweight index of active problem IDs and explicit daily dates (avoids hydrating huge Text/JSON columns)."""
    from app.analytics.freshness import cached
    def _load():
        rows = db.session.query(Problem.id, Problem.is_daily, Problem.daily_date).filter(
            Problem.is_active.is_(True)
        ).order_by(Problem.id).all()
        active_ids = [r[0] for r in rows]
        daily_id_map = {r[2]: r[0] for r in rows if r[1] and r[2] is not None}
        return active_ids, daily_id_map
    return cached('practice:daily_index:v1', _load, ttl=300)


def _get_daily_problem_id_for_date(target_date: date, active_ids=None, daily_id_map=None):
    if active_ids is None or daily_id_map is None:
        active_ids, daily_id_map = _get_daily_index_cached()
    pid = daily_id_map.get(target_date)
    if pid:
        return pid
    if not active_ids:
        return None
    day_hash = int(hashlib.md5(f"nexlab-daily-{target_date.isoformat()}".encode()).hexdigest(), 16)
    return active_ids[day_hash % len(active_ids)]


def _get_daily_problem_for_date(target_date: date, active_problems=None, daily_problem_map=None):
    """Retrieve the daily challenge problem for a date, using a stable fallback."""
    if daily_problem_map is not None:
        p = daily_problem_map.get(target_date)
        if p is not None:
            return db.session.get(Problem, p) if isinstance(p, str) else p
    if active_problems is not None and active_problems and isinstance(active_problems[0], str):
        pid = _get_daily_problem_id_for_date(target_date, active_problems, daily_problem_map or {})
        return db.session.get(Problem, pid) if pid else None
    if active_problems is None and daily_problem_map is None:
        pid = _get_daily_problem_id_for_date(target_date)
        return db.session.get(Problem, pid) if pid else None
    if not active_problems:
        return None
    day_hash = int(hashlib.md5(f"nexlab-daily-{target_date.isoformat()}".encode()).hexdigest(), 16)
    return active_problems[day_hash % len(active_problems)]


def _daily_completion_history(student_id: str):
    """Return dates on which this student solved that date's assigned challenge (lightweight column projection)."""
    active_ids, daily_id_map = _get_daily_index_cached()
    rows = db.session.query(
        PracticeSubmission.problem_id, PracticeSubmission.submitted_at
    ).filter(
        PracticeSubmission.student_id == student_id,
        PracticeSubmission.status == 'Accepted',
        PracticeSubmission.is_run.is_(False),
        PracticeSubmission.submitted_at.isnot(None),
    ).all()
    submitted_by_date = {}
    for problem_id, submitted_at in rows:
        submitted_by_date.setdefault(submitted_at.date(), set()).add(problem_id)

    solved_dates = set()
    for submitted_date, problem_ids in submitted_by_date.items():
        challenge_id = _get_daily_problem_id_for_date(submitted_date, active_ids, daily_id_map)
        if challenge_id and challenge_id in problem_ids:
            solved_dates.add(submitted_date)
    return solved_dates, active_ids, daily_id_map


def _streak_from_dates(solved_dates: set, today: date):
    """Compute challenge-only current and best streaks from recorded solves."""
    ordered = sorted(solved_dates)
    best = current = 0
    previous = None
    for day in ordered:
        current = current + 1 if previous and day == previous + timedelta(days=1) else 1
        best = max(best, current)
        previous = day

    streak_end = today if today in solved_dates else today - timedelta(days=1)
    active = streak_end in solved_dates
    current_streak = 0
    while active and streak_end in solved_dates:
        current_streak += 1
        streak_end -= timedelta(days=1)
    return current_streak, best


def _build_calendar_days(target_year: int, target_month: int, today: date, solved_dates: set, joined_date: date = None):
    """Build a calendar from actual challenge completions, with neutral days prior to joining."""
    cal = calendar.Calendar(firstweekday=calendar.SUNDAY)
    weeks = cal.monthdatescalendar(target_year, target_month)
    flat_days = []
    cutoff = joined_date or (min(solved_dates) if solved_dates else today)

    for week in weeks:
        for d in week:
            is_current_month = (d.month == target_month and d.year == target_year)
            is_today = (d == today)
            is_future = (d > today)
            if is_today:
                status = 'today_solved' if d in solved_dates else 'today'
            elif is_future:
                status = 'upcoming'
            elif d in solved_dates:
                status = 'solved'
            elif d < cutoff:
                status = 'upcoming'
            else:
                status = 'missed'

            flat_days.append({
                'day': d.day,
                'date': d.isoformat(),
                'is_current_month': is_current_month,
                'status': status,
            })

    return flat_days


@practice_bp.route('/daily', methods=['GET'])
@require_role('student', 'platform_user')
def daily_challenge():
    today = datetime.utcnow().date()
    # Challenge progress is tied to this date's assigned problem, not any accepted solve.
    solved_dates, active_problems, daily_problem_map = _daily_completion_history(g.user_id)
    explicitly_assigned = daily_problem_map.get(today)
    if isinstance(explicitly_assigned, str):
        explicitly_assigned = db.session.get(Problem, explicitly_assigned)
    problem = explicitly_assigned or _get_daily_problem_for_date(
        today, active_problems, daily_problem_map
    )
    if not problem:
        return jsonify({'daily': None}), 200
    solved_today = today in solved_dates

    # Solvers Today uses accepted, non-run submissions in today's date window only.
    day_start = datetime.combine(today, time.min)
    day_end = day_start + timedelta(days=1)
    solvers_count = db.session.query(func.count(func.distinct(PracticeSubmission.student_id))).filter(
        PracticeSubmission.problem_id == problem.id,
        PracticeSubmission.status == 'Accepted',
        PracticeSubmission.is_run.is_(False),
        PracticeSubmission.submitted_at >= day_start,
        PracticeSubmission.submitted_at < day_end,
    ).scalar() or 0

    # Prefer the source problem's published acceptance rate; otherwise use only observed submissions.
    success_rate = None
    if problem.acceptance is not None and float(problem.acceptance) > 0:
        val = float(problem.acceptance)
        success_rate = min(100, max(0, int(round(val if val > 1 else val * 100))))
    else:
        total_attempts = PracticeSubmission.query.filter_by(
            problem_id=problem.id, is_run=False
        ).count()
        accepted_attempts = PracticeSubmission.query.filter_by(
            problem_id=problem.id, status='Accepted', is_run=False
        ).count()
        if total_attempts:
            success_rate = int(round(accepted_attempts / total_attempts * 100))

    # Time remaining until midnight UTC
    now_utc = datetime.utcnow()
    midnight_utc = datetime.combine(today + timedelta(days=1), time(0, 0))
    ends_in_seconds = max(0, int((midnight_utc - now_utc).total_seconds()))
    hours = ends_in_seconds // 3600
    minutes = (ends_in_seconds % 3600) // 60
    ends_in_str = f"Ends in {hours}h {minutes}m"

    # Build topic tags
    tags = []
    if problem.difficulty:
        tags.append(problem.difficulty)
    if problem.topics and isinstance(problem.topics, list):
        for t in problem.topics:
            if t not in tags and len(tags) < 4:
                tags.append(t)
    if len(tags) < 3 and problem.nexlab_topic and problem.nexlab_topic not in tags:
        tags.append(problem.nexlab_topic)

    problem_dict = problem.to_dict(include_description=False)
    problem_dict['tags'] = tags
    # The deterministic fallback is the effective daily assignment for this date.
    # Expose that truth without persisting a synthetic row in the baseline database.
    problem_dict['is_daily'] = True
    problem_dict['daily_date'] = today.isoformat()
    problem_dict['assignment_source'] = (
        'explicit' if explicitly_assigned else 'deterministic_fallback'
    )
    problem_dict['xp_reward'] = 15
    problem_dict['reward_xp'] = 15
    problem_dict['prize_xp'] = 15
    problem_dict['solvers_today'] = f"{solvers_count / 1000:.1f}K" if solvers_count >= 1000 else str(solvers_count)
    problem_dict['solvers_raw'] = solvers_count
    problem_dict['success_rate'] = f"{success_rate}%" if success_rate is not None else None
    problem_dict['success_rate_raw'] = success_rate
    problem_dict['ends_in_seconds'] = ends_in_seconds
    problem_dict['ends_in'] = ends_in_str
    problem_dict['description_hook'] = "You have 24 hours to solve today's challenge. Compete with other learners and keep your streak alive!"

    # Daily-challenge streak (separate from platform check-in streak).
    current_streak, best_streak = _streak_from_dates(solved_dates, today)

    # Current Week: Monday to Sunday
    monday = today - timedelta(days=today.weekday())
    day_labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    week_history = []
    for i in range(7):
        d = monday + timedelta(days=i)
        is_today = (d == today)
        is_future = (d > today)
        is_solved = d in solved_dates
        week_history.append({
            'day': day_labels[i],
            'date': d.isoformat(),
            'day_number': d.day,
            'solved': is_solved,
            'is_today': is_today,
            'is_future': is_future,
        })

    # Calendar Month Grid
    try:
        target_year = int(request.args.get('year', today.year))
        target_month = int(request.args.get('month', today.month))
        if not (1970 <= target_year <= 2100) or not (1 <= target_month <= 12):
            raise ValueError('out of range')
    except (ValueError, TypeError):
        target_year, target_month = today.year, today.month

    calendar_days = _build_calendar_days(target_year, target_month, today, solved_dates)

    # Recent 4 daily challenges
    recent_challenges = []
    for i in range(1, 5):
        past_date = today - timedelta(days=i)
        past_p = _get_daily_problem_for_date(past_date, active_problems, daily_problem_map)
        if past_p:
            was_solved = past_date in solved_dates
            recent_challenges.append({
                'date': past_date.isoformat(),
                'date_formatted': past_date.strftime('%b %d, %Y'),
                'id': past_p.id,
                'title': past_p.title,
                'slug': past_p.slug,
                'difficulty': past_p.difficulty,
                'solved': was_solved,
            })

    # Milestone stepper rewards
    milestones = [
        {'day': 1, 'label': 'Day 1', 'xp': 10, 'status': 'completed' if current_streak >= 1 else 'locked'},
        {'day': 2, 'label': 'Day 2', 'xp': 15, 'status': 'completed' if current_streak >= 2 else 'locked'},
        {'day': 3, 'label': 'Day 3', 'xp': 25, 'status': 'completed' if current_streak >= 3 else ('active' if current_streak == 2 else 'locked'), 'is_gift': True},
        {'day': 4, 'label': 'Day 4', 'xp': 35, 'status': 'completed' if current_streak >= 4 else 'locked'},
        {'day': 5, 'label': 'Day 5', 'xp': 50, 'status': 'completed' if current_streak >= 5 else 'locked'},
        {'day': 6, 'label': 'Day 6', 'xp': 75, 'status': 'completed' if current_streak >= 6 else 'locked'},
        {'day': 7, 'label': 'Day 7', 'xp': 100, 'status': 'completed' if current_streak >= 7 else 'locked'},
    ]

    weekly_rewards = [
        {'streak': 3, 'title': '3-day streak', 'xp': 25, 'unlocked': current_streak >= 3, 'icon': 'flame'},
        {'streak': 5, 'title': '5-day streak', 'xp': 50, 'unlocked': current_streak >= 5, 'icon': 'flame'},
        {'streak': 7, 'title': '7-day streak', 'xp': 100, 'unlocked': current_streak >= 7, 'icon': 'crown'},
    ]

    return jsonify({
        'daily': problem_dict,
        'date': str(today),
        'solved_today': solved_today,
        'streak_stats': {
            'current_streak': current_streak,
            'best_streak': best_streak,
            'week_history': week_history,
        },
        'calendar': {
            'year': target_year,
            'month': target_month,
            'days': calendar_days,
        },
        'recent_challenges': recent_challenges,
        'milestones': milestones,
        'weekly_rewards': weekly_rewards,
    }), 200


@practice_bp.route('/daily/calendar', methods=['GET'])
@require_role('student', 'platform_user')
def daily_calendar():
    today = datetime.utcnow().date()
    try:
        target_year = int(request.args.get('year', today.year))
        target_month = int(request.args.get('month', today.month))
        if not (1970 <= target_year <= 2100) or not (1 <= target_month <= 12):
            raise ValueError('out of range')
    except (ValueError, TypeError):
        target_year, target_month = today.year, today.month

    solved_dates, _, _ = _daily_completion_history(g.user_id)
    days = _build_calendar_days(target_year, target_month, today, solved_dates)
    return jsonify({
        'year': target_year,
        'month': target_month,
        'days': days,
    }), 200


# ── Quest / XP ────────────────────────────────────────────────────────────────

@practice_bp.route('/quest/stats', methods=['GET'])
@require_role('student', 'platform_user')
def quest_stats():
    from app.practice.quest_service import get_quest_dashboard_data
    data = get_quest_dashboard_data(g.user_id, g.role, g.institution_id)
    return jsonify(data), 200


@practice_bp.route('/quest/dashboard', methods=['GET'])
@require_role('student', 'platform_user')
def quest_dashboard():
    from app.practice.quest_service import get_quest_dashboard_data
    data = get_quest_dashboard_data(g.user_id, g.role, g.institution_id)
    return jsonify(data), 200


@practice_bp.route('/quest/claim', methods=['POST'])
@require_role('student', 'platform_user')
def quest_claim():
    from app.practice.quest_service import claim_quest_reward
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    quest_key = data.get('quest_key')
    if not isinstance(quest_key, str) or not quest_key.strip():
        return jsonify({'error': 'quest_key is required'}), 400
    res = claim_quest_reward(g.user_id, quest_key, role=g.role, institution_id=g.institution_id)
    if 'error' in res:
        return jsonify(res), 400
    return jsonify(res), 200



@practice_bp.route('/quest/leaderboard', methods=['GET'])
@require_role('student', 'platform_user')
def quest_leaderboard():
    """XP leaderboard. Two independent boards:
       - scope=institution : only students of the caller's institution (institution board)
       - scope=global      : everyone on the platform — free/individual users AND all
                             institution students together (platform board)
    Institution students default to their institution board and may request global.
    Free/individual users only have the global board."""
    from app.models.user import User

    try:
        limit = max(1, min(int(request.args.get('limit', 50) or 50), 100))
    except (ValueError, TypeError):
        return jsonify({'error': 'limit must be an integer'}), 400
    can_scope_institution = (g.role == 'student' and bool(g.institution_id))
    requested = (request.args.get('scope') or '').lower()
    if requested not in ('institution', 'global'):
        requested = 'institution' if can_scope_institution else 'global'
    if requested == 'institution' and not can_scope_institution:
        requested = 'global'   # free users can't have an institution board

    from app.db_rls import rls_bypass_context

    def _run_leaderboard_query():
        q = db.session.query(StudentXP, User).join(User, User.id == StudentXP.student_id).filter(
            StudentXP.problems_solved > 0
        )
        if requested == 'institution':
            q = q.filter(User.institution_id == g.institution_id)
        # Stable tie-breaks keep positions deterministic across requests. Rank is
        # computed over the full cohort even when the visible list is limited.
        return q.order_by(
            StudentXP.total_xp.desc(), StudentXP.problems_solved.desc(),
            User.full_name.asc(), User.id.asc(),
        ).all()

    if requested == 'global':
        with rls_bypass_context():
            rows = _run_leaderboard_query()
    else:
        rows = _run_leaderboard_query()

    entries = []
    my_rank = None
    for i, (xp, user) in enumerate(rows, start=1):
        is_me = user.id == g.user_id
        if is_me:
            my_rank = i
        if i > limit:
            continue
        show_identity = is_me or requested == 'institution' or bool(getattr(xp, 'profile_public', False))
        entries.append({
            'rank':            i,
            'student_id':      user.id if show_identity else f'anon-{i}',
            'name':            user.full_name if show_identity else 'Anonymous Learner',
            'account_type':    ('institution' if user.institution_id else 'individual') if show_identity else None,
            'total_xp':        xp.total_xp,
            'level':           xp.level,
            'level_name':      xp.level_name,
            'problems_solved': xp.problems_solved,
            'streak_days':     xp.streak_days,
            'is_me':           is_me,
        })

    return jsonify({
        'scope':               requested,
        'can_view_institution': can_scope_institution,
        'leaderboard':         entries,
        'my_rank':             my_rank,
    }), 200


@practice_bp.route('/quest/daily-checkin', methods=['POST'])
@require_role('student', 'platform_user')
def daily_checkin():
    """Log a daily visit — advances the streak at most once per day, small XP on first check-in."""
    xp = _get_or_create_xp(g.user_id, lock=True)
    already = xp.streak_last_date == datetime.utcnow().date()
    xp.update_streak()

    bonus = 0
    if not already:
        bonus = 5
        xp.add_xp(bonus)
        if xp.streak_days >= 7:
            _award_badge(g.user_id, 'streak_7')
        if xp.streak_days >= 30:
            _award_badge(g.user_id, 'streak_30')

    db.session.commit()
    return jsonify({
        'checked_in':    True,
        'already_today': already,
        'streak_days':   xp.streak_days,
        'xp_bonus':      bonus,
        'xp':            xp.to_dict(),
    }), 200


# ── Study Plans ───────────────────────────────────────────────────────────────

def _user_has_pro(user_id):
    """Return True if user_id has an active/trialing non-free, non-expired UserSubscription."""
    if not user_id:
        return False
    from app.models.certificates import UserSubscription
    sub = UserSubscription.query.filter_by(user_id=user_id).first()
    if not sub:
        return False
    if (sub.status or '').lower() not in ('active', 'trialing'):
        return False
    if (sub.plan_key or '').strip().lower() in ('free', 'basic', 'individual_free', '', None):
        return False
    if sub.current_period_end is not None and sub.current_period_end <= datetime.utcnow():
        return False
    return True


@practice_bp.route('/plans', methods=['GET'])
@require_role('student', 'platform_user')
def list_plans():
    plans = StudyPlan.query.order_by(StudyPlan.order_index).all()
    has_pro = _user_has_pro(g.user_id)
    plan_ids = [p.id for p in plans]
    prog_map = {
        pr.plan_id: pr for pr in StudyPlanProgress.query.filter(
            StudyPlanProgress.student_id == g.user_id,
            StudyPlanProgress.plan_id.in_(plan_ids),
        ).all()
    } if plan_ids else {}

    accepted_problem_ids = {
        row[0] for row in db.session.query(PracticeSubmission.problem_id)
        .filter_by(student_id=g.user_id, status='Accepted', is_run=False)
        .distinct()
        .all()
    }
    accepted_slugs = {
        row[0] for row in db.session.query(Problem.slug)
        .filter(Problem.id.in_(accepted_problem_ids))
        .all()
    } if accepted_problem_ids else set()

    result = []
    for plan in plans:
        prog = prog_map.get(plan.id)
        d = plan.to_dict()
        available_slugs = set(_available_plan_slugs(plan))
        d['total_problems'] = len(available_slugs)
        d['title'] = _plan_display_title(plan, len(available_slugs))
        d['is_premium'] = bool(plan.is_premium)
        d['locked'] = bool(plan.is_premium and not has_pro)
        d['enrolled'] = prog is not None
        if d['locked']:
            d['solved_count'] = 0
        else:
            merged_solved = (set(prog.solved_slugs or []) if prog else set()) | accepted_slugs
            d['solved_count'] = len(merged_solved & available_slugs)
        d['completed'] = (not d['locked']) and (prog.completed_at is not None if prog else False)
        result.append(d)

    return jsonify({'plans': result}), 200


def _resolve_plan(plan_id):
    """Study-plan URLs are slug-based (like problems); accept slug or raw id."""
    plan = StudyPlan.query.filter_by(slug=plan_id).first()
    if plan is None:
        plan = StudyPlan.query.get_or_404(plan_id)
    return plan


@practice_bp.route('/plans/<plan_id>', methods=['GET'])
@require_role('student', 'platform_user')
def get_plan(plan_id):
    plan = _resolve_plan(plan_id)
    has_pro = _user_has_pro(g.user_id)
    sections = StudyPlanSection.query.filter_by(
        plan_id=plan.id
    ).order_by(StudyPlanSection.order_index).all()

    prog = StudyPlanProgress.query.filter_by(
        student_id=g.user_id, plan_id=plan.id
    ).first()
    available_slugs = set(_available_plan_slugs(plan))
    solved_set = (set(prog.solved_slugs or []) & available_slugs) if prog else set()

    # Load all active problems for this plan once, and sync solved/attempted from canonical submissions
    plan_problems = Problem.query.filter(
        Problem.slug.in_(available_slugs), Problem.is_active.is_(True)
    ).all() if available_slugs else []
    prob_map = {p.slug: p for p in plan_problems}
    prob_id_to_slug = {p.id: p.slug for p in plan_problems}
    attempted_slugs = set()
    if prob_id_to_slug:
        sub_rows = db.session.query(
            PracticeSubmission.problem_id, PracticeSubmission.status
        ).filter(
            PracticeSubmission.student_id == g.user_id,
            PracticeSubmission.problem_id.in_(list(prob_id_to_slug.keys())),
            PracticeSubmission.is_run.is_(False),
        ).all()
        for pid, st in sub_rows:
            sl = prob_id_to_slug.get(pid)
            if not sl:
                continue
            attempted_slugs.add(sl)
            if st == 'Accepted':
                solved_set.add(sl)

    sections_data = []
    included_slugs = set()
    for sec in sections:
        slugs = []
        for ref in (sec.problem_ids or []):
            resolved = prob_id_to_slug.get(ref, ref)
            if resolved in available_slugs and resolved not in included_slugs:
                slugs.append(resolved)
                included_slugs.add(resolved)
        if not slugs:
            continue
        probs = []
        for slug in slugs:
            p = prob_map.get(slug)
            if p:
                d = p.to_list_dict()
                if slug in solved_set:
                    d['status'] = 'solved'
                elif slug in attempted_slugs:
                    d['status'] = 'attempted'
                else:
                    d['status'] = 'todo'
                probs.append(d)
        is_plan_locked = bool(plan.is_premium and not has_pro)
        sd = sec.to_dict()
        sd['problem_ids'] = [] if is_plan_locked else slugs
        sd['count'] = len(probs)
        sd['problems'] = [] if is_plan_locked else probs
        sd['locked'] = is_plan_locked
        sd['solved_count'] = 0 if is_plan_locked else sum(1 for slug in slugs if slug in solved_set)
        sections_data.append(sd)

    plan_data = plan.to_dict()
    plan_data['total_problems'] = len(available_slugs)
    plan_data['title'] = _plan_display_title(plan, len(available_slugs))
    plan_data['is_premium'] = bool(plan.is_premium)
    plan_data['locked'] = bool(plan.is_premium and not has_pro)
    progress_data = prog.to_dict() if prog else None
    if progress_data is not None:
        if plan_data['locked']:
            progress_data['solved_slugs'] = []
            progress_data['solved_count'] = 0
        else:
            progress_data['solved_slugs'] = sorted(solved_set)
            progress_data['solved_count'] = len(solved_set)

    return jsonify({
        'plan': plan_data,
        'sections': sections_data,
        'progress': progress_data,
        'certificate_ready': bool(prog and prog.completed_at),
    }), 200


@practice_bp.route('/plans/<plan_id>/certificate', methods=['GET'])
@require_role('student', 'platform_user')
def download_plan_certificate(plan_id):
    """Download the plan-completion certificate PDF (generated at completion)."""
    import os
    from flask import send_file, current_app
    plan = _resolve_plan(plan_id)
    prog = StudyPlanProgress.query.filter_by(
        student_id=g.user_id, plan_id=plan.id).first()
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
        # regenerate once if the file was cleaned up or invalid
        try:
            prog.certificate_path = _generate_plan_certificate(g.user_id, plan)
            db.session.commit()
            path = prog.certificate_path
            resp_path = os.path.realpath(path) if path else None
        except Exception as exc:
            current_app.logger.warning('[practice] certificate regeneration failed: %s', exc)
            return jsonify({'error': 'Certificate unavailable.'}), 404
    if (
        not resp_path
        or os.path.commonpath([resp_path, cert_dir]) != cert_dir
        or not os.path.exists(resp_path)
    ):
        return jsonify({'error': 'Certificate unavailable.'}), 404
    resp = send_file(resp_path, as_attachment=True,
                     download_name=f'nexlab_certificate_{plan.slug}.pdf')
    try:
        from app.models.certificates import IssuedCertificate
        cert_row = IssuedCertificate.query.filter_by(
            user_id=g.user_id, course_slug=plan.slug, track_type='study_plan'
        ).first()
        if cert_row:
            resp.headers['X-Certificate-Code'] = cert_row.certificate_code
            resp.headers['X-Verify-URL'] = f'/verify/{cert_row.certificate_code}'
    except Exception as exc:
        current_app.logger.warning('[practice] certificate verify header lookup failed: %s', exc)
    return resp


@practice_bp.route('/plans/<plan_id>/enroll', methods=['POST'])
@require_role('student', 'platform_user')
def enroll_plan(plan_id):
    plan = _resolve_plan(plan_id)
    if plan.is_premium and not _user_has_pro(g.user_id):
        return jsonify({
            'error': 'Pro subscription required to enroll in this study plan',
            'upgrade_required': True,
        }), 403
    existing = StudyPlanProgress.query.filter_by(
        student_id=g.user_id, plan_id=plan.id
    ).first()
    if existing:
        return jsonify({'message': 'Already enrolled', 'progress': existing.to_dict()}), 200

    prog = StudyPlanProgress(student_id=g.user_id, plan_id=plan.id)
    db.session.add(prog)
    db.session.commit()
    return jsonify({'message': 'Enrolled!', 'progress': prog.to_dict()}), 201


# ── Run / Submit ──────────────────────────────────────────────────────────────

def _sanitize_stderr(raw):
    return re.sub(r'/tmp/nexlab_local_[^/\s"\']+/', '', (raw or '').strip())


def _norm_stdout(raw):
    if raw is None:
        return ''
    text = str(raw).replace('\r\n', '\n').replace('\r', '\n')
    lines = [ln.rstrip() for ln in text.split('\n')]
    return '\n'.join(lines).strip()


def _exec_case(lang_id, code, stdin):
    """Run one test case via the Docker runner. Returns (result, err_response)."""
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


@practice_bp.route('/problems/<slug>/run', methods=['POST'])
@require_role('student', 'platform_user')
@limiter.limit("30 per minute")
def run_problem(slug):
    """Run code against visible sample test cases only."""
    from flask import current_app
    from app.execution.languages import resolve as resolve_language

    problem = Problem.query.filter_by(slug=slug, is_active=True).first_or_404()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    code = data.get('code', '')
    language = data.get('language', 'python')
    raw_elapsed = data.get('elapsed_sec')   # optional: seconds since problem opened (for speed_demon)
    elapsed_sec = raw_elapsed if (isinstance(raw_elapsed, (int, float)) and not isinstance(raw_elapsed, bool)) else None

    if not isinstance(code, str) or not code.strip():
        return jsonify({'error': 'No code provided'}), 400
    if not isinstance(language, str):
        return jsonify({'error': 'Invalid language'}), 400
    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec.get('engine') == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400

    if not execution_is_enabled():
        return jsonify({
            'error': 'Code execution is currently disabled by the platform or unavailable on this server.'
        }), 503

    custom_input = data.get('custom_input')
    if isinstance(custom_input, str) and custom_input.strip():
        res, err = _exec_case(spec['id'], code, custom_input)
        if err:
            return err
        stdout = (res.get('stdout') or '').strip()
        stderr = _sanitize_stderr(res.get('stderr'))
        output = stdout if not stderr else f"{stdout}\n[stderr]: {stderr}".strip()
        status_id = res.get('status_id')
        status = res.get('status', 'Unknown')
        has_err = bool(stderr) or (status_id not in (3, None))
        return jsonify({'results': [{
            'input': custom_input,
            'expected': None,
            'output': output or '(no output)',
            'passed': None,
            'time_ms': res.get('time_ms'),
            'status': 'Runtime Error (Custom Input)' if has_err else 'Executed (Custom Input)',
            'is_custom': True,
        }]}), 200

    samples = PracticeTestCase.query.filter_by(
        problem_id=problem.id, is_sample=True
    ).order_by(PracticeTestCase.order_index).all()

    # No sample test cases seeded yet — run code, show raw output, no pass/fail judgment
    if not samples:
        res, err = _exec_case(spec['id'], code, '')
        if err:
            return err
        stdout = (res.get('stdout') or '').strip()
        stderr = _sanitize_stderr(res.get('stderr'))
        output = stdout if not stderr else f"{stdout}\n[stderr]: {stderr}".strip()
        status_id = res.get('status_id')
        status = res.get('status', 'Unknown')
        return jsonify({'results': [{
            'input': None,
            'expected': None,
            'output': output or '(no output)',
            'passed': None,          # no judgment — nothing to compare against
            'time_ms': res.get('time_ms'),
            'status': status if status_id != 3 else 'Executed',   # don't say Accepted
        }]}), 200

    results = []
    for tc in samples:
        res, err = _exec_case(spec['id'], code, tc.input_data)
        if err:
            return err
        stdout = (res.get('stdout') or '').strip()
        expected = (tc.expected or '').strip()
        passed = _norm_stdout(stdout) == _norm_stdout(expected) and res.get('status_id') == 3
        results.append({
            'input':    tc.input_data,
            'expected': expected,
            'output':   stdout,
            'passed':   passed,
            'time_ms':  res.get('time_ms'),
            'status':   res.get('status', 'Unknown'),
        })

    return jsonify({'results': results}), 200


@practice_bp.route('/problems/<slug>/submit', methods=['POST'])
@require_role('student', 'platform_user')
@limiter.limit("20 per minute")
def submit_problem(slug):
    """Submit code — run all hidden cases, store submission, award XP + badges."""
    from flask import current_app
    from app.execution.languages import resolve as resolve_language

    problem = Problem.query.filter_by(slug=slug, is_active=True).first_or_404()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    code = data.get('code', '')
    language = data.get('language', 'python')
    raw_elapsed = data.get('elapsed_sec')   # optional: seconds since problem opened (for speed_demon)
    if raw_elapsed is None:
        elapsed_sec = None
    else:
        import math
        if (
            isinstance(raw_elapsed, bool)
            or not isinstance(raw_elapsed, (int, float))
            or not math.isfinite(raw_elapsed)
            or raw_elapsed < 0
        ):
            return jsonify({'error': 'elapsed_sec must be a finite non-negative number'}), 400
        elapsed_sec = raw_elapsed

    if not isinstance(code, str) or not code.strip():
        return jsonify({'error': 'No code provided'}), 400
    if not isinstance(language, str):
        return jsonify({'error': 'Invalid language'}), 400
    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec.get('engine') == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400

    xp_reward = XP_TABLE.get(problem.difficulty, 10)

    # Derive elapsed time server-side from earliest run/attempt on this problem
    # rather than trusting client-supplied elapsed_sec for the speed_demon badge.
    server_elapsed_sec = None
    _earliest_sub = (
        PracticeSubmission.query
        .filter_by(student_id=g.user_id, problem_id=problem.id)
        .order_by(PracticeSubmission.submitted_at.asc())
        .first()
    )
    if _earliest_sub is not None and _earliest_sub.submitted_at is not None:
        server_elapsed_sec = max(0.0, (datetime.utcnow() - _earliest_sub.submitted_at).total_seconds())
    # Ignore unverified client elapsed_sec when no server-side start record exists.
    elapsed_sec = server_elapsed_sec

    # XP is awarded only on the FIRST accepted solve of this problem
    already_solved = PracticeSubmission.query.filter_by(
        student_id=g.user_id, problem_id=problem.id,
        status='Accepted', is_run=False
    ).first() is not None

    all_cases = PracticeTestCase.query.filter_by(problem_id=problem.id).all()
    if not all_cases:
        return jsonify({
            'error': 'No test cases configured for this problem yet. Please try another problem.'
        }), 400

    if not execution_is_enabled():
        return jsonify({
            'error': 'Code execution is currently disabled by the platform or unavailable on this server.'
        }), 503

    passed_count = 0
    total_ms = 0
    total_kb = 0
    fail_input = None
    fail_expected = None
    fail_output = None
    first_bad_status = None

    for tc in all_cases:
        res, err = _exec_case(spec['id'], code, tc.input_data)
        if err:
            return err
        stdout   = (res.get('stdout') or '').strip()
        expected = (tc.expected or '').strip()
        sid      = res.get('status_id')
        total_ms += res.get('time_ms', 0) or 0
        total_kb += res.get('memory_kb', 0) or 0
        if _norm_stdout(stdout) == _norm_stdout(expected) and sid == 3:
            passed_count += 1
        elif fail_input is None:
            # capture first failing case for feedback — mask hidden judge cases
            if tc.is_sample:
                fail_input    = tc.input_data
                fail_expected = expected
                fail_output   = stdout
            else:
                fail_input    = '[Hidden test case]'
                fail_expected = '[Hidden]'
                fail_output   = '[Hidden]'
            first_bad_status = res.get('status', 'Wrong Answer')

    n = len(all_cases)
    score    = round(passed_count / n * 100, 1)
    accepted = passed_count == n
    avg_ms   = round(total_ms / n) if n else None
    avg_kb   = round(total_kb / n) if n else None

    # The runner's 'status' describes EXECUTION (Accepted = clean exit), not
    # grading. A failed case only inherits it when the run itself failed
    # (Runtime Error / TLE / Compile Error); a clean run with wrong output is
    # a Wrong Answer — recording it as 'Accepted' would block first-solve XP
    # and pollute solve-based analytics. Runner verdicts are also longer than
    # the 20-char column ('Runtime Error (exit 1)'), so canonicalize.
    def _canon(raw):
        # Only reached when grading FAILED, so a clean-execution 'Accepted'
        # from the runner means the output was wrong: Wrong Answer.
        if not raw:
            return 'Wrong Answer'
        for prefix, canon in (
            ('Time Limit', 'Time Limit Exceeded'),
            ('Compilation Error', 'Compilation Error'),
            ('Runtime Error', 'Runtime Error'),
            ('Internal Error', 'Internal Error'),
        ):
            if raw.startswith(prefix):
                return canon
        return 'Wrong Answer'

    if accepted:
        verdict = 'Accepted'
    else:
        verdict = _canon(first_bad_status)

    sub = PracticeSubmission(
        student_id=g.user_id, problem_id=problem.id,
        language=language, code=code,
        status=verdict,
        passed=passed_count, total=n,
        time_ms=avg_ms, memory_kb=avg_kb, is_run=False,
    )

    # Lock the user's StudentXP row before re-checking already_solved and awarding XP
    # to prevent concurrent accepted submissions from double-awarding XP.
    _get_or_create_xp(g.user_id, lock=True)
    already_solved = PracticeSubmission.query.filter_by(
        student_id=g.user_id, problem_id=problem.id,
        status='Accepted', is_run=False
    ).first() is not None

    xp_earned = 0
    if accepted and not already_solved:
        xp_earned = xp_reward
        sub.xp_earned = xp_earned

    db.session.add(sub)
    db.session.flush()
    if accepted and not already_solved:
        _reward_solve(g.user_id, problem, xp_earned, elapsed_sec)
    db.session.commit()

    resp = {
        'status':     sub.status,
        'passed':     passed_count,
        'total':      n,
        'score':      score,
        'xp_earned':  xp_earned,
        'runtime_ms': avg_ms,
        'memory_kb':  avg_kb,
    }
    # surface first failing case so UI can show it
    if not accepted and fail_input is not None:
        resp['fail_case'] = {
            'input':    fail_input,
            'expected': fail_expected,
            'output':   fail_output,
        }
    return jsonify(resp), 200
