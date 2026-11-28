"""Instructor-grade Guided Mentor tools for Individual (platform_user) & Student AI Harness.

Every tool strictly scopes all queries to the authenticated `user_id` (zero cross-user IDOR)
and reuses canonical NexLab domain services (`StudentXP`, `quest_service`, `platform_rank`,
`PlatformCourse`, `StudyPlan`, `IssuedCertificate`, `UserSubscription`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from app.extensions import db


def _user_ai_calls_today(user_id: str) -> int:
    from app.models.ai_usage import AIUsageLog
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.session.query(db.func.count(AIUsageLog.id))
        .filter(AIUsageLog.user_id == user_id, AIUsageLog.created_at >= today_start)
        .scalar()
        or 0
    )


def _user_ai_tokens_today(user_id: str) -> int:
    from app.models.ai_usage import AIUsageLog
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.session.query(db.func.coalesce(db.func.sum(AIUsageLog.total_tokens), 0))
        .filter(AIUsageLog.user_id == user_id, AIUsageLog.created_at >= today_start)
        .scalar()
        or 0
    )


def platform_get_my_submission_history(
    user_id: str,
    institution_id: str | None = None,
    *,
    limit: int = 12,
    status: str | None = None,
    topic: str | None = None,
) -> dict[str, Any]:
    """Return the learner's recent practice submissions with problem metadata and error patterns."""
    from app.models.practice import PracticeSubmission, Problem

    safe_limit = max(1, min(int(limit or 12), 30))
    q = (
        db.session.query(PracticeSubmission, Problem)
        .join(Problem, Problem.id == PracticeSubmission.problem_id)
        .filter(PracticeSubmission.student_id == user_id, PracticeSubmission.is_run.is_(False))
        .order_by(PracticeSubmission.submitted_at.desc())
    )
    if status:
        q = q.filter(db.func.lower(PracticeSubmission.status) == status.strip().lower())
    rows = q.limit(safe_limit * 2 if topic else safe_limit).all()

    items = []
    topic_l = (topic or '').strip().lower()
    for sub, prob in rows:
        tags = list(prob.topics or []) or ([prob.nexlab_topic] if getattr(prob, 'nexlab_topic', None) else [])
        if topic_l and not any(topic_l in str(t).lower() for t in tags):
            continue
        items.append({
            'problem_slug': prob.slug,
            'problem_title': prob.title,
            'difficulty': prob.difficulty,
            'topics': tags[:4],
            'language': sub.language,
            'status': sub.status,
            'passed_cases': sub.passed or 0,
            'total_cases': sub.total or 0,
            'runtime_ms': sub.time_ms,
            'xp_earned': sub.xp_earned or 0,
            'submitted_at': sub.submitted_at.isoformat() if sub.submitted_at else None,
        })
        if len(items) >= safe_limit:
            break

    accepted = sum(1 for x in items if (x['status'] or '').lower() == 'accepted')
    return {
        'count': len(items),
        'accepted_in_window': accepted,
        'accuracy_pct': round((accepted / len(items)) * 100, 1) if items else 0.0,
        'submissions': items,
    }


def platform_get_my_course_progress(
    user_id: str,
    institution_id: str | None = None,
    *,
    course_slug: str | None = None,
) -> dict[str, Any]:
    """Return per-course completion progress, unsolved exercises, and next recommended exercise."""
    from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress

    q = PlatformCourse.query.filter_by(is_published=True).order_by(PlatformCourse.order_index.asc())
    if course_slug:
        slug_clean = course_slug.strip().lower()
        q = q.filter(
            db.or_(
                db.func.lower(PlatformCourse.slug) == slug_clean,
                db.func.lower(PlatformCourse.title).contains(slug_clean),
            )
        )
    courses = q.limit(15).all()

    prog_rows = PlatformProgress.query.filter_by(user_id=user_id, status='solved').all()
    completed_ex_ids = {p.exercise_id for p in prog_rows}

    course_ids = [c.id for c in courses]
    ex_by_course: dict[str, list] = {cid: [] for cid in course_ids}
    if course_ids:
        all_exs = (
            PlatformExercise.query
            .filter(PlatformExercise.course_id.in_(course_ids), PlatformExercise.is_published.is_(True))
            .order_by(PlatformExercise.course_id.asc(), PlatformExercise.order_index.asc())
            .all()
        )
        for ex in all_exs:
            ex_by_course.setdefault(ex.course_id, []).append(ex)

    result_courses = []
    for c in courses:
        exs = ex_by_course.get(c.id, [])
        total = len(exs)
        solved = sum(1 for e in exs if e.id in completed_ex_ids)
        next_ex = next((e for e in exs if e.id not in completed_ex_ids), None)
        result_courses.append({
            'slug': c.slug,
            'title': c.title,
            'language': c.language,
            'difficulty': c.difficulty,
            'solved_exercises': solved,
            'total_exercises': total,
            'completion_pct': round((solved / total) * 100, 1) if total else 0.0,
            'next_exercise': (
                {
                    'id': next_ex.id,
                    'title': next_ex.title,
                    'difficulty': next_ex.difficulty,
                    'url': f'/practice/{c.slug}/{next_ex.id}',
                }
                if next_ex else None
            ),
            'url': f'/practice/{c.slug}',
        })

    return {
        'total_courses': len(result_courses),
        'completed_courses': sum(1 for c in result_courses if c['total_exercises'] > 0 and c['solved_exercises'] >= c['total_exercises']),
        'courses': result_courses,
    }


def platform_get_my_learning_trends(
    user_id: str,
    institution_id: str | None = None,
    *,
    days: int = 30,
) -> dict[str, Any]:
    """Analyze the learner's activity, streak, accuracy trend, and topic patterns over the last N days."""
    from app.models.practice import PracticeSubmission, Problem, StudentXP

    safe_days = max(7, min(int(days or 30), 90))
    cutoff = datetime.utcnow() - timedelta(days=safe_days)
    xp = StudentXP.query.filter_by(student_id=user_id).first()

    rows = (
        db.session.query(PracticeSubmission, Problem)
        .join(Problem, Problem.id == PracticeSubmission.problem_id)
        .filter(
            PracticeSubmission.student_id == user_id,
            PracticeSubmission.is_run.is_(False),
            PracticeSubmission.submitted_at >= cutoff,
        )
        .order_by(PracticeSubmission.submitted_at.asc())
        .limit(300)
        .all()
    )

    active_dates = set()
    by_diff = {'Easy': 0, 'Medium': 0, 'Hard': 0}
    topic_attempts: dict[str, list[int]] = {}
    accepted_total = 0
    for sub, prob in rows:
        if sub.submitted_at:
            active_dates.add(sub.submitted_at.date().isoformat())
        is_acc = (sub.status or '').lower() == 'accepted'
        if is_acc:
            accepted_total += 1
            diff = (prob.difficulty or 'Easy').capitalize()
            if diff in by_diff:
                by_diff[diff] += 1
        for t in (list(prob.topics or []) or ([prob.nexlab_topic] if getattr(prob, 'nexlab_topic', None) else [])):
            rec = topic_attempts.setdefault(str(t), [0, 0])
            rec[0] += 1
            if is_acc:
                rec[1] += 1

    topic_breakdown = [
        {
            'topic': t,
            'attempts': vals[0],
            'accepted': vals[1],
            'accuracy_pct': round((vals[1] / vals[0]) * 100, 1) if vals[0] else 0.0,
        }
        for t, vals in sorted(topic_attempts.items(), key=lambda kv: (-kv[1][0], kv[0]))[:8]
    ]
    weak_topics = [t['topic'] for t in topic_breakdown if t['accuracy_pct'] < 65.0][:4]
    strong_topics = [t['topic'] for t in topic_breakdown if t['accuracy_pct'] >= 75.0][:4]

    return {
        'window_days': safe_days,
        'active_days': len(active_dates),
        'total_submissions': len(rows),
        'accepted_submissions': accepted_total,
        'accuracy_pct': round((accepted_total / len(rows)) * 100, 1) if rows else 0.0,
        'accepted_by_difficulty': by_diff,
        'current_streak_days': xp.streak_days if xp else 0,
        'total_xp': xp.total_xp if xp else 0,
        'level': xp.level if xp else 1,
        'level_name': xp.level_name if xp else 'Novice',
        'weak_topics': weak_topics,
        'strong_topics': strong_topics,
        'topic_breakdown': topic_breakdown,
    }


def platform_get_my_skill_ladder_readiness(
    user_id: str,
    institution_id: str | None = None,
) -> dict[str, Any]:
    """Return canonical XP, Level, Rating, and Skill Ladder gate readiness (Medium/Hard/Contests)."""
    from app.models.practice import PracticeSubmission, Problem, StudentXP

    xp = StudentXP.query.filter_by(student_id=user_id).first()
    total_xp = xp.total_xp if xp else 0
    level = xp.level if xp else 1
    level_name = xp.level_name if xp else 'Novice'

    solved_rows = (
        db.session.query(Problem.difficulty, db.func.count(db.distinct(PracticeSubmission.problem_id)))
        .join(Problem, Problem.id == PracticeSubmission.problem_id)
        .filter(
            PracticeSubmission.student_id == user_id,
            PracticeSubmission.is_run.is_(False),
            db.func.lower(PracticeSubmission.status) == 'accepted',
        )
        .group_by(Problem.difficulty)
        .all()
    )
    counts = {'Easy': 0, 'Medium': 0, 'Hard': 0}
    for diff, cnt in solved_rows:
        k = (diff or 'Easy').capitalize()
        if k in counts:
            counts[k] = int(cnt or 0)

    rating = 0
    try:
        from app.platform_rank.rating import compute_student_platform_rating
        standing = compute_student_platform_rating(user_id, commit=False)
        rating = int(standing.get('rating') or 0)
    except Exception:
        pass

    return {
        'level': level,
        'level_name': level_name,
        'total_xp': total_xp,
        'streak_days': xp.streak_days if xp else 0,
        'rating': rating,
        'solved_by_difficulty': counts,
        'gates': {
            'easy': {'unlocked': True, 'requirement': 'Always unlocked'},
            'medium': {
                'unlocked': counts['Easy'] >= 15 or rating >= 300,
                'easy_solves': f"{counts['Easy']}/15",
                'rating': f"{rating}/300",
                'remaining_easy_to_unlock': max(0, 15 - counts['Easy']),
            },
            'hard': {
                'unlocked': counts['Medium'] >= 20 or rating >= 1500,
                'medium_solves': f"{counts['Medium']}/20",
                'rating': f"{rating}/1500",
                'remaining_medium_to_unlock': max(0, 20 - counts['Medium']),
            },
            'contests': {
                'unlocked': level >= 3 or rating >= 500,
                'requirement': 'Level 3 OR Rating >= 500',
            },
        },
        'progress_url': '/practice/progress',
    }


def platform_get_my_quests_and_daily_challenge(
    user_id: str,
    institution_id: str | None = None,
) -> dict[str, Any]:
    """Return active Daily/Weekly quests, claimable rewards, and today's Daily Challenge."""
    from app.practice.quest_service import get_quest_dashboard_data

    dash = get_quest_dashboard_data(user_id)
    daily_items = [
        {
            'id': q.get('id'),
            'title': q.get('title'),
            'progress': q.get('progress'),
            'target': q.get('target'),
            'xp_reward': q.get('xp_reward'),
            'is_completed': q.get('is_completed'),
            'is_claimed': q.get('is_claimed'),
            'claimable': bool(q.get('is_completed') and not q.get('is_claimed')),
        }
        for q in (dash.get('daily_quests') or {}).get('items', [])
    ]
    weekly_items = [
        {
            'id': q.get('id'),
            'title': q.get('title'),
            'progress': q.get('progress'),
            'target': q.get('target'),
            'xp_reward': q.get('xp_reward'),
            'is_completed': q.get('is_completed'),
            'is_claimed': q.get('is_claimed'),
            'claimable': bool(q.get('is_completed') and not q.get('is_claimed')),
        }
        for q in (dash.get('weekly_quests') or {}).get('items', [])
    ]
    return {
        'daily_quests': daily_items,
        'weekly_quests': weekly_items,
        'claimable_count': sum(1 for q in (daily_items + weekly_items) if q['claimable']),
        'quests_url': '/practice/library/quest',
        'daily_challenge_url': '/practice/library/daily',
    }


def platform_claim_quest_reward(
    user_id: str,
    institution_id: str | None = None,
    *,
    quest_key: str,
) -> dict[str, Any]:
    """Claim XP for a completed daily, weekly, or achievement quest."""
    from app.practice.quest_service import claim_quest_reward

    if not quest_key or not str(quest_key).strip():
        return {'error': 'Please provide a quest_key to claim.'}
    return claim_quest_reward(user_id, str(quest_key).strip())


def platform_list_my_study_plans(
    user_id: str,
    institution_id: str | None = None,
) -> dict[str, Any]:
    """List all Study Plans with the learner's enrollment, real solved progress, and Pro lock status."""
    from app.models.practice import PracticeSubmission, Problem, StudyPlan, StudyPlanProgress
    from app.platform_user.routes import _user_has_pro_access

    has_pro = _user_has_pro_access(user_id)
    plans = StudyPlan.query.order_by(StudyPlan.order_index.asc()).all()
    progs = {p.plan_id: p for p in StudyPlanProgress.query.filter_by(student_id=user_id).all()}

    solved_slugs = {
        slug for (slug,) in (
            db.session.query(Problem.slug)
            .join(PracticeSubmission, PracticeSubmission.problem_id == Problem.id)
            .filter(
                PracticeSubmission.student_id == user_id,
                PracticeSubmission.is_run.is_(False),
                db.func.lower(PracticeSubmission.status) == 'accepted',
            )
            .distinct()
            .all()
        )
    }

    items = []
    for pl in plans:
        sec_slugs = []
        for sec in pl.sections:
            sec_slugs.extend(sec.problem_ids or [])
        unique_slugs = list(dict.fromkeys(sec_slugs))
        solved_cnt = sum(1 for s in unique_slugs if s in solved_slugs)
        prog = progs.get(pl.id)
        items.append({
            'slug': pl.slug,
            'title': pl.title,
            'difficulty': getattr(pl, 'difficulty_mix', 'Mixed'),
            'is_premium': bool(pl.is_premium),
            'locked': bool(pl.is_premium and not has_pro),
            'enrolled': prog is not None,
            'solved_count': 0 if (pl.is_premium and not has_pro) else solved_cnt,
            'total_problems': len(unique_slugs),
            'url': f'/practice/library/study-plans/{pl.slug}',
        })

    return {
        'has_pro': has_pro,
        'plans': items,
        'study_plans_url': '/practice/library/study-plans',
    }


def platform_get_my_certificates(
    user_id: str,
    institution_id: str | None = None,
) -> dict[str, Any]:
    """List the learner's issued NexLab certificates with verification codes and URLs."""
    from app.models.certificates import IssuedCertificate

    certs = (
        IssuedCertificate.query
        .filter_by(user_id=user_id)
        .order_by(IssuedCertificate.issued_at.desc())
        .limit(20)
        .all()
    )
    items = [
        {
            'certificate_code': c.certificate_code,
            'course_title': c.course_title,
            'status': c.status,
            'layout_style': getattr(c, 'layout_style', 'executive_parchment'),
            'issued_at': c.issued_at.isoformat() if c.issued_at else None,
            'verify_url': f'/verify/{c.certificate_code}',
        }
        for c in certs
    ]
    return {
        'total_certificates': len(items),
        'certificates': items,
        'progress_certs_url': '/practice/progress?tab=courses',
    }


def platform_get_my_ai_quota_and_plan(
    user_id: str,
    institution_id: str | None = None,
) -> dict[str, Any]:
    """Return the learner's current subscription tier, daily AI call usage, limit, and remaining quota."""
    from app.models.certificates import UserSubscription
    from app.platform_user.routes import _user_has_pro_access, resolve_user_ai_daily_limit

    sub = UserSubscription.query.filter_by(user_id=user_id).first()
    has_pro = _user_has_pro_access(user_id)
    plan_key = (sub.plan_key if sub and sub.plan_key else 'individual_free')
    daily_limit = int(resolve_user_ai_daily_limit(user_id) or (100 if has_pro else 15))
    calls_used = _user_ai_calls_today(user_id)
    tokens_used = _user_ai_tokens_today(user_id)

    return {
        'plan_key': plan_key,
        'tier_label': 'Pro Plan' if has_pro else 'Free Plan',
        'has_pro': has_pro,
        'ai_calls_used_today': calls_used,
        'ai_calls_daily_limit': daily_limit,
        'ai_calls_remaining_today': max(0, daily_limit - calls_used),
        'ai_tokens_used_today': tokens_used,
        'upgrade_url': '/practice/profile',
    }
