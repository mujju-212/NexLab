"""
Platform Rating Engine (Track 2)
Computes competitive difficulty-weighted rating, anti-farming single-solve credit,
recency decay, and global platform rank/percentiles.
"""
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy import func, desc
from app.extensions import db
from app.models.practice import Problem, PracticeSubmission, StudentXP, PlatformRating, PlatformRatingPeriod
from app.models.user import User

DIFFICULTY_BASE = {
    'Easy': 10.0,
    'Medium': 30.0,
    'Hard': 70.0,
}


def compute_student_platform_rating(student_id: str, commit: bool = True) -> Dict[str, Any]:
    """
    Computes difficulty-weighted rating for a student across all distinct solved practice problems:
    Formula: RATING = Σ_over_first_accepted( base[diff] × quality × recency )
    Guarantees anti-farming: multiple accepted runs on the same problem only count once.
    """
    now = datetime.utcnow()
    ninety_days_ago = now - timedelta(days=90)

    # 1. Fetch all accepted submissions for this student, ordered by submitted_at ASC
    accepted_subs = (
        PracticeSubmission.query
        .filter(
            PracticeSubmission.student_id == student_id,
            func.lower(PracticeSubmission.status) == 'accepted',
            PracticeSubmission.is_run == False,
        )
        .order_by(PracticeSubmission.submitted_at.asc())
        .all()
    )

    # 2. De-duplicate by problem_id: only take the FIRST accepted solve per problem
    first_solves: Dict[str, PracticeSubmission] = {}
    for sub in accepted_subs:
        if sub.problem_id not in first_solves:
            first_solves[sub.problem_id] = sub

    # 3. Fetch all solved published course exercises from PlatformProgress (Track 2 unified)
    from app.models.platform_content import PlatformProgress, PlatformExercise, PlatformCourse
    course_solves = (
        db.session.query(PlatformProgress, PlatformExercise)
        .join(PlatformExercise, PlatformProgress.exercise_id == PlatformExercise.id)
        .join(PlatformCourse, PlatformProgress.course_id == PlatformCourse.id)
        .filter(
            PlatformProgress.user_id == student_id,
            PlatformProgress.status == 'solved',
            PlatformExercise.is_published.is_(True),
            PlatformCourse.is_published.is_(True),
        )
        .all()
    )

    if not first_solves and not course_solves:
        # No solve means no rating observation; clear stale baseline values but
        # do not create a synthetic rating row for a new student.
        rating_rec = PlatformRating.query.get(student_id)
        if rating_rec:
            rating_rec.rating = 0.0
            rating_rec.problems_solved = 0
            rating_rec.easy_solved = 0
            rating_rec.medium_solved = 0
            rating_rec.hard_solved = 0
            rating_rec.global_rank = None
            rating_rec.global_percentile = 0.0
            if commit:
                db.session.commit()
        return {
            'student_id': student_id, 'rating': None, 'problems_solved': 0,
            'easy_solved': 0, 'medium_solved': 0, 'hard_solved': 0,
            'global_rank': None, 'global_percentile': None,
        }

    # 4. Load library problems in bulk
    problem_ids = list(first_solves.keys())
    problems = {p.id: p for p in Problem.query.filter(Problem.id.in_(problem_ids)).all()} if problem_ids else {}

    total_xp_earned = 0.0
    easy_count = 0
    medium_count = 0
    hard_count = 0

    # 4a. Score practice problem first-solves
    for pid, sub in first_solves.items():
        problem = problems.get(pid)
        if not problem:
            continue

        diff = (problem.difficulty or 'Easy').capitalize()
        if diff == 'Easy':
            easy_count += 1
        elif diff == 'Medium':
            medium_count += 1
        elif diff == 'Hard':
            hard_count += 1

        base = DIFFICULTY_BASE.get(diff, 10.0)

        # Quality factor: test cases passed ratio + acceptance difficulty scaling
        if sub.passed is not None and sub.total:
            passed_ratio = float(sub.passed) / max(1.0, float(sub.total))
        else:
            passed_ratio = 1.0
        # Harder problem (lower acceptance) gives slight bonus up to +20%; normalize 0..100 vs 0..1
        acceptance = float(problem.acceptance) if problem.acceptance is not None and problem.acceptance > 0 else None
        if acceptance is not None and acceptance > 1.0:
            acceptance = acceptance / 100.0
        acceptance_bonus = max(0.0, min(0.2, (0.7 - acceptance) * 0.4)) if acceptance is not None else 0.0
        quality = max(0.5, min(1.2, passed_ratio + acceptance_bonus))

        # Recency factor: 1.0 for last 90 days, decays smoothly to 0.7 for older solves
        sub_time = sub.submitted_at or now
        days_old = max(0, (now - sub_time).days)
        if days_old <= 90:
            recency = 1.0
        else:
            # decays from 1.0 down to 0.7 over 1 year
            recency = max(0.7, 1.0 - ((days_old - 90) / 275.0) * 0.3)

        problem_rating = base * quality * recency
        total_xp_earned += problem_rating

    # 4b. Score course exercise solves (anti-farming: each exercise unique per user)
    for prog, ex in course_solves:
        diff = (ex.difficulty or 'Easy').capitalize()
        if diff == 'Easy':
            easy_count += 1
        elif diff == 'Medium':
            medium_count += 1
        elif diff == 'Hard':
            hard_count += 1

        base = DIFFICULTY_BASE.get(diff, 10.0)

        # Quality factor: best score + first-try bonus (treat None as 100, preserve explicit 0)
        score = float(prog.best_score) if prog.best_score is not None else 100.0
        score_ratio = (score / 100.0) if score > 1.0 else max(0.5, score)
        first_try_bonus = 1.1 if (prog.attempts or 1) == 1 else 1.0
        quality = max(0.5, min(1.2, score_ratio * first_try_bonus))

        # Recency factor
        solved_time = prog.solved_at or prog.created_at or now
        days_old = max(0, (now - solved_time).days)
        if days_old <= 90:
            recency = 1.0
        else:
            recency = max(0.7, 1.0 - ((days_old - 90) / 275.0) * 0.3)

        exercise_rating = base * quality * recency
        total_xp_earned += exercise_rating

    # 4c. Anti-farming protection: single-solve credit de-duplicates by problem_id so repeat solves earn 0 XP
    anti_farming_penalty = 0.0

    total_solved = len(first_solves) + len(course_solves)
    if total_solved == 0:
        total_rating = 0.0
    else:
        # Rating is the measured earned score; no baseline is granted before a solve.
        total_rating = round(max(0.0, total_xp_earned - anti_farming_penalty), 1)

    # 5. Save/update PlatformRating
    rating_rec = PlatformRating.query.get(student_id)
    if not rating_rec:
        rating_rec = PlatformRating(student_id=student_id)
        db.session.add(rating_rec)

    rating_rec.rating = total_rating
    rating_rec.problems_solved = total_solved
    rating_rec.easy_solved = easy_count
    rating_rec.medium_solved = medium_count
    rating_rec.hard_solved = hard_count
    rating_rec.updated_at = now

    # Also keep StudentXP counters in sync if present
    xp = StudentXP.query.filter_by(student_id=student_id).first()
    if xp:
        xp.problems_solved = total_solved
        xp.easy_solved = easy_count
        xp.medium_solved = medium_count
        xp.hard_solved = hard_count
        rating_rec.streak_days = xp.streak_days or 0

    # Fast O(1) indexed rank calculation for this user without scanning all rows in Python
    if total_solved > 0 and total_rating > 0:
        db.session.flush()
        higher_cnt = PlatformRating.query.filter(
            PlatformRating.problems_solved > 0,
            PlatformRating.rating > total_rating,
        ).count()
        total_ranked = max(1, PlatformRating.query.filter(PlatformRating.problems_solved > 0, PlatformRating.rating > 0).count())
        rating_rec.global_rank = higher_cnt + 1
        rating_rec.global_percentile = round(100.0 * (1.0 - (float(higher_cnt) / float(total_ranked))), 1)
    else:
        rating_rec.global_rank = None
        rating_rec.global_percentile = 0.0

    if commit:
        db.session.commit()

    return {
        'student_id': student_id,
        'rating': total_rating,
        'problems_solved': total_solved,
        'easy_solved': easy_count,
        'medium_solved': medium_count,
        'hard_solved': hard_count,
        'global_rank': rating_rec.global_rank,
        'global_percentile': rating_rec.global_percentile,
    }


def update_all_platform_ranks(commit: bool = True) -> int:
    """
    Ranks all platform users by rating DESC (with deterministic tie-breakers
    problems_solved DESC, student_id ASC) and updates global_rank and
    global_percentile using competition ranking (tied ratings share the same rank).
    Users with 0 solves or 0 rating remain unranked (global_rank=None, percentile=0.0).
    """
    ratings = (
        PlatformRating.query
        .order_by(
            PlatformRating.rating.desc(),
            PlatformRating.problems_solved.desc(),
            PlatformRating.student_id.asc(),
        )
        .all()
    )
    if not ratings:
        return 0

    ranked_users = [r for r in ratings if (r.problems_solved or 0) > 0 and (r.rating or 0.0) > 0]
    unranked_users = [r for r in ratings if (r.problems_solved or 0) == 0 or (r.rating or 0.0) <= 0]
    n = len(ranked_users)

    current_rank = 1
    prev_rating = None
    for i, rec in enumerate(ranked_users):
        cur_rating = float(rec.rating or 0.0)
        if prev_rating is not None and cur_rating < prev_rating:
            current_rank = i + 1
        prev_rating = cur_rating
        percentile = round(100.0 * (1.0 - (float(current_rank - 1) / max(1, n))), 1)
        rec.global_rank = current_rank
        rec.global_percentile = percentile

    for rec in unranked_users:
        rec.global_rank = None
        rec.global_percentile = 0.0

    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return len(ratings)


def get_student_platform_standing(student_id: str, commit: bool = True) -> Dict[str, Any]:
    """
    Retrieves complete Track-2 platform standing for a student including:
      - Current rating, level, level_name, next_level_xp
      - Global rank position and global percentile
      - Solved count breakdown by difficulty
      - Streak, badges list
      - Rank movement delta from previous period
    """
    rating_rec = PlatformRating.query.get(student_id)
    if commit:
        # Always ensure rating is up-to-date so hero standing matches leaderboard table
        compute_student_platform_rating(student_id, commit=True)
        rating_rec = PlatformRating.query.get(student_id)
    elif rating_rec is None:
        # Read-only path: compute in-memory without modifying the DB
        computed = compute_student_platform_rating(student_id, commit=False)
        rating_rec = None
        fallback_rating = computed.get('rating')
        fallback_solved = int(computed.get('problems_solved') or 0)
        fallback_easy = int(computed.get('easy_solved') or 0)
        fallback_med = int(computed.get('medium_solved') or 0)
        fallback_hard = int(computed.get('hard_solved') or 0)
        fallback_rank = computed.get('global_rank')
        fallback_pct = computed.get('global_percentile')
    else:
        fallback_rating = None

    # Fallback rank calculation if uncomputed
    if rating_rec and ((rating_rec.problems_solved or 0) == 0 or (rating_rec.rating or 0.0) <= 0):
        if commit:
            rating_rec.global_rank = None
            rating_rec.global_percentile = 0.0
    elif rating_rec and (rating_rec.global_rank is None or rating_rec.global_rank == 0):
        higher = PlatformRating.query.filter(
            PlatformRating.problems_solved > 0,
            PlatformRating.rating > rating_rec.rating
        ).count()
        total = max(1, PlatformRating.query.filter(
            PlatformRating.problems_solved > 0,
            PlatformRating.rating > 0,
        ).count())
        if commit:
            rating_rec.global_rank = higher + 1
            rating_rec.global_percentile = round(100.0 * (1.0 - (float(higher) / float(total))), 1)
        else:
            fallback_rank = higher + 1
            fallback_pct = round(100.0 * (1.0 - (float(higher) / float(total))), 1)

    xp = StudentXP.query.filter_by(student_id=student_id).first()
    from app.models.practice import xp_to_level, LEVELS, StudentBadge
    total_xp = int(xp.total_xp or 0) if xp else None
    if xp is not None:
        level, level_name = xp_to_level(total_xp)
        current_level_xp = next((req for lv, _, req in LEVELS if lv == level), 0)
        next_xp = next((req for _, _, req in LEVELS if req > total_xp), None)
    else:
        # No XP record is an unavailable level/streak observation, not a new
        # student with a fabricated level-1 baseline.
        level = level_name = next_xp = None
        current_level_xp = None

    # Badges earned
    badges = [b.to_dict() for b in StudentBadge.query.filter_by(student_id=student_id).all()]

    # Rank movement from last weekly period
    last_period = (
        PlatformRatingPeriod.query
        .filter_by(student_id=student_id, period_type='weekly')
        .order_by(desc(PlatformRatingPeriod.created_at))
        .first()
    )
    if rating_rec is not None:
        r_val = float(rating_rec.rating or 0.0)
        r_solved = int(rating_rec.problems_solved or 0)
        r_easy = int(rating_rec.easy_solved or 0)
        r_med = int(rating_rec.medium_solved or 0)
        r_hard = int(rating_rec.hard_solved or 0)
        r_rank = rating_rec.global_rank if (rating_rec.global_rank and rating_rec.global_rank > 0) else locals().get('fallback_rank')
        r_pct = float(rating_rec.global_percentile) if (rating_rec.global_rank and rating_rec.global_rank > 0 and rating_rec.global_percentile is not None) else locals().get('fallback_pct', 0.0)
    else:
        r_val = float(locals().get('fallback_rating') or 0.0)
        r_solved = int(locals().get('fallback_solved') or 0)
        r_easy = int(locals().get('fallback_easy') or 0)
        r_med = int(locals().get('fallback_med') or 0)
        r_hard = int(locals().get('fallback_hard') or 0)
        r_rank = locals().get('fallback_rank')
        r_pct = float(locals().get('fallback_pct') or 0.0)

    xp_solved = int(getattr(xp, 'problems_solved', 0) or 0) if xp is not None else 0
    effective_solved = max(r_solved, xp_solved)
    is_unranked = r_solved == 0 or r_val <= 0
    cohort_size = PlatformRating.query.filter(PlatformRating.problems_solved > 0, PlatformRating.rating > 0).count()

    rank_movement = 0
    if last_period and last_period.rank_pos and r_rank:
        rank_movement = last_period.rank_pos - r_rank

    return {
        'student_id': student_id,
        'rating': None if is_unranked else round(r_val, 1),
        'level': level,
        'level_name': level_name,
        'total_xp': total_xp,
        'current_level_xp': current_level_xp,
        'next_level_xp': next_xp,
        'global_rank': None if is_unranked else r_rank,
        'cohort_size': cohort_size,
        'global_percentile': None if (is_unranked or cohort_size < 5) else round(float(r_pct or 0.0), 1),
        'rank_movement': None if (is_unranked or not last_period or not last_period.rank_pos) else rank_movement,
        'problems_solved': effective_solved,
        'easy_solved': r_easy,
        'medium_solved': r_med,
        'hard_solved': r_hard,
        'streak_days': xp.streak_days if xp else None,
        'badges': badges,
    }
