"""
Platform User Analytics Routes & Platform Track Surface
Prefix: /api/platform-user/analytics
Accessible by platform users (and all platform participants).

Endpoints:
  GET   /overview           -> The One Profile Call (Standing + Difficulty Mix + Topics + Unlocks + Heatmap + Courses + Highlights)
  GET   /standing           -> Competitive Platform Standing (Rating, Level, Rank, Percentile, Streak, Badges)
  GET   /activity           -> 365-day Activity Heatmap + Solve/XP Trends
  GET   /accuracy           -> Accuracy Breakdown, First-Try Rate, and Personal Bests
  GET   /courses            -> Course Progress Rollups, Exercise Solves, and Certificate Eligibility
  GET   /topic-strength     -> Topic Mastery Strength Matrix (0-100)
  GET   /unlocks            -> Tiered Content Progression (Easy, Medium, Hard, Contests)
  GET   /leaderboard        -> Platform Leaderboards (Global, Topic, Period)
  GET   /recommendations    -> Targeted Problem Recommendations
  GET   /showcase/<slug>    -> Public Platform-Safe Achievement Showcase (No Auth Required)
  GET   /showcase/me        -> User's Showcase Settings & Public URL
  PATCH /showcase           -> Toggle Showcase Public Visibility & Generate Slug
"""
import re
from datetime import datetime, timezone


def _to_utc_iso(dt):
    if not dt:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None).isoformat() + 'Z'
    return dt.isoformat() + 'Z'
from flask import Blueprint, request, jsonify, g

from app.auth.utils import require_auth
from app.extensions import db
from app.models.user import User
from app.models.practice import StudentXP, StudentBadge, BADGE_CATALOG, Problem, PracticeSubmission
from app.platform_rank.rating import (
    compute_student_platform_rating,
    get_student_platform_standing,
)
from app.platform_rank.leaderboard import get_platform_leaderboard
from app.platform_rank.practice_mastery import get_practice_topic_mastery
from app.platform_rank.unlock import check_content_unlocks
from app.platform_user_analytics.course_stats import get_user_course_analytics
from app.platform_user_analytics.activity import (
    get_platform_user_activity,
    get_platform_user_accuracy_and_bests,
    get_platform_user_recommendations,
)

platform_user_analytics_bp = Blueprint('platform_user_analytics', __name__)


def _ensure_user_xp(user_id: str) -> StudentXP:
    """Ensures a StudentXP record exists for tracking platform level and showcase slug."""
    xp = StudentXP.query.filter_by(student_id=user_id).first()
    if not xp:
        xp = StudentXP(student_id=user_id)
        db.session.add(xp)
        db.session.commit()
    return xp


def _slugify_name(name: str, fallback: str) -> str:
    """Creates a URL-safe unique showcase slug."""
    base = re.sub(r'[^a-z0-9]+', '-', (name or fallback).lower()).strip('-')[:24]
    if not base:
        base = 'coder'
    slug = base
    attempt = 0
    while StudentXP.query.filter(StudentXP.profile_slug == slug, StudentXP.student_id != g.user_id).first():
        attempt += 1
        slug = f"{base}-{attempt}"
    return slug


# ══════════════════════════════════════════════════════════════════════════════
# 1. THE ONE PROFILE CALL (Overview)
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/overview', methods=['GET'])
@require_auth
def free_analytics_overview():
    """
    Unified Profile payload for the Platform User Analytics Hub:
    Standing + Difficulty Mix + Topic Strength + Unlocks + Heatmap + Courses + Highlights.
    """
    user_id = g.user_id

    # 1. Platform Standing
    standing = get_student_platform_standing(user_id)

    # 2. Activity Heatmap & Trends (last 365 days) — computed once and shared
    activity = get_platform_user_activity(user_id, days=365)

    # 3. Accuracy & Difficulty Mix
    accuracy_data = get_platform_user_accuracy_and_bests(user_id, precomputed_activity=activity)
    difficulty_mix = accuracy_data['difficulty_mix']

    # 4. Topic Strength
    topic_strength = get_practice_topic_mastery(user_id)

    # 5. Content Unlocks
    unlocks = check_content_unlocks(user_id)

    # 6. Course Progress Rollups
    course_analytics = get_user_course_analytics(user_id)

    # 7. Curated Motivational Highlights
    highlights: list[str] = []
    if standing.get('global_percentile') and standing['global_percentile'] >= 80:
        top_pct = max(1, 100 - int(standing['global_percentile']))
        highlights.append(f"Top {top_pct}% Platform Rank Worldwide")
    streak_days = standing.get('streak_days') or 0
    if streak_days >= 3:
        highlights.append(f"🔥 Active {streak_days}-Day Practice Streak")
    if unlocks.get('hard_unlocked'):
        highlights.append("Unlocked Hard-tier algorithmic challenges")
    elif unlocks.get('medium_unlocked'):
        highlights.append("Unlocked Medium-tier challenges")
    if course_analytics.get('completed_courses', 0) > 0:
        highlights.append(f"Graduated from {course_analytics['completed_courses']} complete course(s)")
    if accuracy_data['personal_bests'].get('fastest_solve_ms'):
        highlights.append(f"Fastest solve recorded in {accuracy_data['personal_bests']['fastest_solve_ms']}ms")
    if not highlights:
        highlights.append("Welcome! Solve practice problems and complete courses to build your score.")

    return jsonify({
        'standing': standing,
        'difficulty_mix': difficulty_mix,
        'topic_strength': topic_strength,
        'unlocks': unlocks,
        'activity': {
            'heatmap': activity['heatmap'],
            'summary': activity['summary'],
            'xp_trend': activity['xp_trend'],
            'solve_trend': activity['solve_trend'],
        },
        'courses': course_analytics['courses'],
        'course_summary': {
            'enrolled_courses': course_analytics['enrolled_courses'],
            'completed_courses': course_analytics['completed_courses'],
            'total_exercises_solved': course_analytics['total_exercises_solved'],
            'certificates': course_analytics['certificates'],
        },
        'highlights': highlights,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 2. STANDING & RATING
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/standing', methods=['GET'])
@require_auth
def get_standing():
    """
    Returns complete difficulty-weighted platform standing:
    Rating, Level, Global Rank, Global Percentile, Solves by Difficulty, Streak, Badges.
    """
    standing = get_student_platform_standing(g.user_id)
    return jsonify(standing), 200


# ══════════════════════════════════════════════════════════════════════════════
# 3. ACTIVITY HEATMAP & TRENDS
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/activity', methods=['GET'])
@require_auth
def get_activity():
    """
    GitHub-style 365-day calendar activity heatmap with solve & XP trends.
    Query param: days (default 365).
    """
    days = request.args.get('days', 365)
    try:
        days = int(days)
    except (ValueError, TypeError):
        days = 365
    year_raw = request.args.get('year')
    try:
        year = int(year_raw) if year_raw else None
    except (ValueError, TypeError):
        year = None

    data = get_platform_user_activity(g.user_id, days=days, year=year)
    return jsonify(data), 200


# ══════════════════════════════════════════════════════════════════════════════
# 4. ACCURACY & PERSONAL BESTS
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/accuracy', methods=['GET'])
@require_auth
def get_accuracy():
    """
    Comprehensive accuracy stats:
    Acceptance rate, first-attempt solve rate, average attempts to solve, and personal records.
    """
    data = get_platform_user_accuracy_and_bests(g.user_id)
    return jsonify(data), 200


# ══════════════════════════════════════════════════════════════════════════════
# 5. COURSE ROLLUPS & CERTIFICATES
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/courses', methods=['GET'])
@require_auth
def get_courses():
    """
    Detailed course catalog completion rollups and certificate eligibility.
    """
    data = get_user_course_analytics(g.user_id)
    return jsonify(data), 200


# ══════════════════════════════════════════════════════════════════════════════
# 6. TOPIC MASTERY STRENGTH
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/topic-strength', methods=['GET'])
@require_auth
def get_topic_strength():
    """
    Algorithmic topic proficiency score (0-100) across all practice topics
    fusing library problems and course exercises.
    """
    topics = get_practice_topic_mastery(g.user_id)
    return jsonify({'topic_strength': topics}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 7. CONTENT UNLOCKS & PROGRESSION
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/unlocks', methods=['GET'])
@require_auth
def get_unlocks():
    """
    Progression gates for Medium, Hard, and Contests tiers.
    """
    data = check_content_unlocks(g.user_id)
    return jsonify(data), 200


# ══════════════════════════════════════════════════════════════════════════════
# 8. PLATFORM LEADERBOARDS
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/leaderboard', methods=['GET'])
@require_auth
def get_leaderboard():
    """
    Platform competitive leaderboards:
    Scopes: global | topic
    Periods: all_time | monthly | weekly
    """
    scope = request.args.get('scope', 'global')
    scope_id = request.args.get('scope_id')
    period = request.args.get('period', 'all_time')
    limit = request.args.get('limit', 50)
    try:
        limit = int(limit)
    except (ValueError, TypeError):
        limit = 50
    limit = max(1, min(limit, 100))

    if scope == 'institution':
        inst_id = getattr(g, 'institution_id', None)
        is_platform_admin = (getattr(g, 'role', None) == 'platform_admin')
        if not is_platform_admin:
            if not inst_id:
                return jsonify({'error': 'Institution scope requires an authorized institution account.'}), 403
            scope_id = inst_id
        else:
            scope_id = scope_id or inst_id
            if not scope_id:
                return jsonify({'error': 'scope_id is required for institution leaderboard.'}), 400

    # Ensure current user has an up-to-date rating computed
    compute_student_platform_rating(g.user_id, commit=True)

    board = get_platform_leaderboard(
        scope=scope,
        scope_id=scope_id,
        period=period,
        current_student_id=g.user_id,
        limit=limit,
    )
    return jsonify(board), 200


# ══════════════════════════════════════════════════════════════════════════════
# 9. TARGETED RECOMMENDATIONS
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/recommendations', methods=['GET'])
@require_auth
def get_recommendations():
    """
    Targeted next-problem recommendations focused on weakest topic areas
    and tailored to the user's current difficulty capabilities.
    """
    limit = request.args.get('limit', 5)
    try:
        limit = int(limit)
    except (ValueError, TypeError):
        limit = 5

    picks = get_platform_user_recommendations(g.user_id, limit=limit)
    return jsonify({'recommendations': picks}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 10. PUBLIC SHOWCASE PROFILE (Fixed & Upgraded)
# ══════════════════════════════════════════════════════════════════════════════

@platform_user_analytics_bp.route('/showcase/<slug>', methods=['GET'])
def get_public_showcase(slug):
    """
    Public achievement showcase portfolio — NO AUTH REQUIRED.
    Security & Privacy Rules:
      - Validates profile_public == True
      - NEVER returns user email, institution, or private database IDs
      - Exposes safe display name (e.g. 'Alex K.'), rating, level, badges, top topics, and recent solves
    """
    xp = StudentXP.query.filter_by(profile_slug=slug).first()
    if not xp or not xp.profile_public:
        return jsonify({'error': 'Profile not found or is set to private.'}), 404

    user = User.query.get(xp.student_id)
    if not user:
        return jsonify({'error': 'Profile owner not found.'}), 404

    # Safe display name: First name + alphabetic surname initial (skip trailing numeric suffixes)
    names = (user.full_name or 'Coder').split()
    display_name = names[0]
    alpha_tail = next((n for n in reversed(names[1:]) if n and n[0].isalpha()), None)
    if alpha_tail:
        display_name += f" {alpha_tail[0]}."

    # Standing
    standing = get_student_platform_standing(xp.student_id)

    # Badges
    badges = StudentBadge.query.filter_by(student_id=xp.student_id).all()
    badge_details = [
        {'badge_id': b.badge_id, **(BADGE_CATALOG.get(b.badge_id.replace('-', '_'), {}))}
        for b in badges
    ]

    # Active / valid / issued certificates
    from app.models.certificates import IssuedCertificate
    certs = IssuedCertificate.query.filter(
        IssuedCertificate.user_id == xp.student_id,
        IssuedCertificate.status.in_(('active', 'valid', 'issued')),
    ).order_by(IssuedCertificate.issued_at.desc()).all()
    cert_details = [
        {
            'certificate_code': c.certificate_code,
            'course_title': c.course_title,
            'issued_at': _to_utc_iso(c.issued_at),
            'verify_url': f'/verify/{c.certificate_code}',
        }
        for c in certs
    ]

    # Topic Strengths (top 5)
    topics = get_practice_topic_mastery(xp.student_id)
    top_topics = sorted(topics, key=lambda t: t['strength'], reverse=True)[:5]

    # Recent solves (safe public fields: title, difficulty, date)
    recent_subs = (
        PracticeSubmission.query
        .filter(
            PracticeSubmission.student_id == xp.student_id,
            PracticeSubmission.status == 'Accepted',
            PracticeSubmission.is_run == False,
        )
        .order_by(PracticeSubmission.submitted_at.desc())
        .limit(6)
        .all()
    )
    problems = {p.id: p for p in Problem.query.filter(Problem.id.in_([s.problem_id for s in recent_subs])).all()} if recent_subs else {}

    # Activity heatmap (last 112 days / 16 weeks) + course summary for recruiter portfolio
    from app.models.practice import LEVELS as _LEVELS
    cur_lvl_xp = 0
    next_lvl_xp = 100
    for idx_l, (lnum, _lname, lreq) in enumerate(_LEVELS):
        if lnum == standing['level']:
            cur_lvl_xp = lreq
            next_lvl_xp = _LEVELS[idx_l + 1][2] if idx_l + 1 < len(_LEVELS) else lreq + 5000
            break

    activity_112 = get_platform_user_activity(xp.student_id, days=112)
    course_summary = get_user_course_analytics(xp.student_id, read_only=True)
    recent_solves_rich = [
        {
            'title': problems[s.problem_id].title if s.problem_id in problems else 'Problem',
            'slug': problems[s.problem_id].slug if s.problem_id in problems else None,
            'difficulty': problems[s.problem_id].difficulty if s.problem_id in problems else 'Easy',
            'topic': problems[s.problem_id].nexlab_topic if s.problem_id in problems else None,
            'time_ms': s.time_ms,
            'language': s.language,
            'solved_at': _to_utc_iso(s.submitted_at),
        }
        for s in recent_subs
    ]

    return jsonify({
        'slug': slug,
        'display_name': display_name,
        'avatar_url': getattr(user, 'avatar_url', None) or getattr(user, 'profile_pic_url', None),
        'bio': getattr(user, 'bio', None),
        'location': getattr(user, 'location', None),
        'website': getattr(user, 'website', None),
        'standing': {
            'rating': standing['rating'],
            'level': standing['level'],
            'level_name': standing['level_name'],
            'total_xp': standing['total_xp'],
            'current_level_xp': cur_lvl_xp,
            'next_level_xp': next_lvl_xp,
            'global_rank': standing.get('global_rank'),
            'cohort_size': standing.get('cohort_size'),
            'global_percentile': standing['global_percentile'],
            'streak_days': standing['streak_days'],
            'longest_streak': activity_112['summary'].get('longest_streak', standing['streak_days']),
            'problems_solved': standing['problems_solved'],
            'easy_solved': standing['easy_solved'],
            'medium_solved': standing['medium_solved'],
            'hard_solved': standing['hard_solved'],
            'courses_completed': course_summary.get('completed_courses', 0),
        },
        'activity_heatmap': activity_112['heatmap'],
        'activity_summary': activity_112['summary'],
        'badges': badge_details,
        'certificates': cert_details,
        'top_topics': top_topics,
        'recent_solves': recent_solves_rich,
        'share_url': f"/u/{slug}",
    }), 200


@platform_user_analytics_bp.route('/showcase/me', methods=['GET'])
@require_auth
def get_my_showcase():
    """Returns current user's showcase configuration and public URL."""
    xp = _ensure_user_xp(g.user_id)
    return jsonify({
        'profile_public': bool(xp.profile_public),
        'profile_slug': xp.profile_slug,
        'share_url': f"/u/{xp.profile_slug}" if (xp.profile_public and xp.profile_slug) else None,
    }), 200


@platform_user_analytics_bp.route('/showcase', methods=['PATCH'])
@require_auth
def toggle_showcase():
    """
    Opt in or out of public profile showcase.
    Body: {"profile_public": bool}
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    make_public = bool(data.get('profile_public', False))

    xp = _ensure_user_xp(g.user_id)
    if 'profile_public' in data:
        xp.profile_public = make_public
    raw_slug = data.get('profile_slug')
    if isinstance(raw_slug, str) and raw_slug.strip():
        clean_slug = re.sub(r'[^a-z0-9-]+', '-', raw_slug.strip().lower()).strip('-')[:36]
        if clean_slug:
            conflict = StudentXP.query.filter(
                StudentXP.profile_slug == clean_slug,
                StudentXP.student_id != g.user_id,
            ).first()
            if conflict:
                return jsonify({'error': 'This profile URL is already taken. Choose another.'}), 409
            xp.profile_slug = clean_slug

    if make_public and not xp.profile_slug:
        user = User.query.get(g.user_id)
        name = user.full_name if user else ''
        xp.profile_slug = _slugify_name(name, g.user_id[:8])

    db.session.commit()

    return jsonify({
        'profile_public': xp.profile_public,
        'profile_slug': xp.profile_slug if xp.profile_public else None,
        'share_url': f"/u/{xp.profile_slug}" if (xp.profile_public and xp.profile_slug) else None,
    }), 200


@platform_user_analytics_bp.route('/submissions', methods=['GET'])
@require_auth
def get_user_submissions():
    """
    Returns recent practice library submissions and course exercise progress
    for the logged-in user, merged in reverse chronological order.
    """
    from app.models.platform_content import PlatformProgress, PlatformExercise, PlatformCourse

    limit = min(int(request.args.get('limit', 20)), 100)
    subs = (
        PracticeSubmission.query
        .filter_by(student_id=g.user_id, is_run=False)
        .order_by(PracticeSubmission.submitted_at.desc())
        .limit(limit)
        .all()
    )

    problem_ids = list({s.problem_id for s in subs})
    problems = {p.id: p for p in Problem.query.filter(Problem.id.in_(problem_ids)).all()} if problem_ids else {}

    result = []
    for s in subs:
        p = problems.get(s.problem_id)
        slug = p.slug if p else ''
        result.append({
            'id': s.id,
            'problem_id': s.problem_id,
            'title': p.title if p else 'Problem',
            'slug': slug,
            'href': f"/practice/library/{slug}" if slug else '/practice/library',
            'source': 'practice',
            'difficulty': p.difficulty if p else 'Easy',
            'nexlab_topic': p.nexlab_topic if p else 'Algorithms',
            'status': s.status,
            'is_solved': s.status == 'Accepted',
            'language': s.language,
            'passed': s.passed,
            'total': s.total,
            'time_ms': s.time_ms,
            'memory_kb': s.memory_kb,
            'xp_earned': s.xp_earned,
            'submitted_at': _to_utc_iso(s.submitted_at),
            '_sort_ts': s.submitted_at or datetime.min,
        })

    # Include course exercise submissions so overview stats & history stay consistent
    course_progs = (
        PlatformProgress.query
        .filter_by(user_id=g.user_id)
        .order_by(db.func.coalesce(PlatformProgress.solved_at, PlatformProgress.updated_at, PlatformProgress.created_at).desc())
        .limit(limit)
        .all()
    )
    if course_progs:
        ex_ids = list({cp.exercise_id for cp in course_progs})
        c_ids = list({cp.course_id for cp in course_progs})
        ex_map = {e.id: e for e in PlatformExercise.query.filter(PlatformExercise.id.in_(ex_ids)).all()} if ex_ids else {}
        c_map = {c.id: c for c in PlatformCourse.query.filter(PlatformCourse.id.in_(c_ids)).all()} if c_ids else {}
        for cp in course_progs:
            ex = ex_map.get(cp.exercise_id)
            course = c_map.get(cp.course_id)
            ts = cp.solved_at or cp.updated_at or cp.created_at
            is_solved = cp.status == 'solved'
            course_slug = course.slug if course else ''
            href = f"/practice/{course_slug}?exercise={cp.exercise_id}" if course_slug else '/practice'
            diff_raw = (ex.difficulty if ex and ex.difficulty else 'easy').capitalize()
            tags = ex.tags if ex and isinstance(ex.tags, list) else []
            result.append({
                'id': f"course-{cp.id}",
                'problem_id': cp.exercise_id,
                'title': ex.title if ex else 'Course Exercise',
                'slug': course_slug,
                'href': href,
                'source': 'course',
                'difficulty': diff_raw,
                'nexlab_topic': tags[0] if tags else (course.title if course else 'Course'),
                'status': 'Accepted' if is_solved else 'Attempted',
                'is_solved': is_solved,
                'language': cp.language_used or 'python',
                'passed': 1 if is_solved else 0,
                'total': 1,
                'time_ms': 0,
                'memory_kb': 0,
                'xp_earned': cp.xp_earned or 0,
                'submitted_at': _to_utc_iso(ts),
                '_sort_ts': ts or datetime.min,
            })

    result.sort(key=lambda item: item['_sort_ts'], reverse=True)
    result = result[:limit]
    for item in result:
        item.pop('_sort_ts', None)

    return jsonify({'submissions': result, 'total': len(result)}), 200

