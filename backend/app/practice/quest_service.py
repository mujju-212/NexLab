"""
Quest & XP Service
Computes real quest progress, streak milestones, weekly calendar activity,
and handles quest reward claims. Zero mock data.
"""
from datetime import datetime, date, timedelta, time
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from app.extensions import db
from app.models.user import User
from app.models.practice import (
    Problem,
    PracticeSubmission,
    StudentXP,
    StudentBadge,
    StudentQuestClaim,
    BADGE_CATALOG,
    XP_TABLE,
)
from app.db_rls import rls_bypass_context
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress


def _get_or_create_xp(student_id):
    q = StudentXP.query.filter_by(student_id=student_id)
    try:
        xp = q.with_for_update().first()
    except Exception:
        db.session.rollback()
        xp = q.first()
    if not xp:
        try:
            with db.session.begin_nested():
                xp = StudentXP(student_id=student_id)
                db.session.add(xp)
                db.session.flush()
        except IntegrityError:
            xp = q.with_for_update().first() or q.first()
    return xp


def get_quest_dashboard_data(user_id: str, role: str = 'student', institution_id: str = None) -> dict:
    xp = StudentXP.query.filter_by(student_id=user_id).first()
    if xp is None:
        # Read-only dashboard access must not create a persistent zero-activity
        # record; only an explicit check-in or solved submission writes XP state.
        xp = StudentXP(
            student_id=user_id, total_xp=0, level=1, level_name='Newcomer',
            streak_days=0, problems_solved=0, easy_solved=0,
            medium_solved=0, hard_solved=0,
        )

    badges = StudentBadge.query.filter_by(student_id=user_id).all()
    badge_ids = set([b.badge_id for b in badges])

    # 1. True Global Rank (under RLS bypass) & separate Institution Rank
    has_rank_activity = (xp.total_xp or 0) > 0 or (xp.problems_solved or 0) > 0
    global_rank = None
    institution_rank = None
    if has_rank_activity:
        with rls_bypass_context():
            global_rank_q = db.session.query(func.count(StudentXP.id)).join(
                User, User.id == StudentXP.student_id
            ).filter(
                or_(StudentXP.total_xp > 0, StudentXP.problems_solved > 0),
                StudentXP.total_xp > (xp.total_xp or 0),
            )
            global_rank = (global_rank_q.scalar() or 0) + 1
        if role == 'student' and institution_id:
            inst_rank_q = db.session.query(func.count(StudentXP.id)).join(
                User, User.id == StudentXP.student_id
            ).filter(
                User.institution_id == institution_id,
                or_(StudentXP.total_xp > 0, StudentXP.problems_solved > 0),
                StudentXP.total_xp > (xp.total_xp or 0),
            )
            institution_rank = (inst_rank_q.scalar() or 0) + 1

    # 2. Timing & Reset calculations
    action_base = '/student/practice' if role == 'student' else '/practice'
    now = datetime.utcnow()
    today = now.date()
    start_of_today = datetime.combine(today, time.min)
    end_of_today = datetime.combine(today + timedelta(days=1), time.min)
    seconds_left_today = max(0, int((end_of_today - now).total_seconds()))
    hours_left_today = seconds_left_today // 3600
    mins_left_today = (seconds_left_today % 3600) // 60
    daily_resets_in = f"{hours_left_today}h {mins_left_today}m"

    # Current week Monday to Sunday
    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)
    days_left_week = max(0, (end_of_week - today).days)
    weekly_resets_in = f"{days_left_week} days" if days_left_week > 1 else ("1 day" if days_left_week == 1 else "Ends today")

    range_label = f"{start_of_week.strftime('%b %d')} – {end_of_week.strftime('%b %d, %Y')}"

    # 3. Submissions & published course exercises analysis for this user
    all_subs = PracticeSubmission.query.filter_by(student_id=user_id, is_run=False).all()
    accepted_subs = [s for s in all_subs if (s.status or '').lower() == 'accepted']

    course_solved_rows = (
        db.session.query(PlatformProgress, PlatformExercise)
        .join(PlatformExercise, PlatformExercise.id == PlatformProgress.exercise_id)
        .join(PlatformCourse, PlatformCourse.id == PlatformExercise.course_id)
        .filter(
            PlatformProgress.user_id == user_id,
            PlatformProgress.status == 'solved',
            PlatformExercise.is_published.is_(True),
            PlatformCourse.is_published.is_(True),
        )
        .all()
    )

    # Active dates set (dates with accepted solves, solved course exercises, or explicit streak date)
    active_dates = set([s.submitted_at.date() for s in accepted_subs if s.submitted_at])
    for prog_row, _ex_row in course_solved_rows:
        if prog_row.solved_at:
            active_dates.add(prog_row.solved_at.date())
    if xp.streak_last_date:
        active_dates.add(xp.streak_last_date)

    # Today accepted (practice + published course exercises)
    today_accepted = [s for s in accepted_subs if s.submitted_at and s.submitted_at.date() == today]
    today_solved_problem_ids = list(set([s.problem_id for s in today_accepted]))
    today_probs = Problem.query.filter(Problem.id.in_(today_solved_problem_ids)).all() if today_solved_problem_ids else []
    today_course_solved = [
        ex_row for prog_row, ex_row in course_solved_rows
        if prog_row.solved_at and prog_row.solved_at.date() == today
    ]

    # Array problems solved today
    array_solved_today = sum(
        1 for p in today_probs
        if 'array' in (p.nexlab_topic or '').lower()
        or any('array' in str(t).lower() for t in (p.topics or []))
        or 'array' in p.title.lower()
    ) + sum(
        1 for ex_row in today_course_solved
        if any('array' in str(t).lower() for t in (ex_row.tags or []))
        or 'array' in (ex_row.title or '').lower()
    )
    medium_solved_today = (
        sum(1 for p in today_probs if p.difficulty == 'Medium')
        + sum(1 for ex_row in today_course_solved if (ex_row.difficulty or '').lower() == 'medium')
    )
    total_solved_today = len(today_solved_problem_ids) + len(today_course_solved)

    # First attempt correct today — O(N) pre-indexed earliest failure per problem
    earliest_fail_by_prob = {}
    for x in all_subs:
        if (x.status or '').lower() != 'accepted' and x.submitted_at is not None:
            cur = earliest_fail_by_prob.get(x.problem_id)
            if cur is None or x.submitted_at < cur:
                earliest_fail_by_prob[x.problem_id] = x.submitted_at
    first_attempt_today = any(
        (s.problem_id not in earliest_fail_by_prob) or (s.submitted_at is not None and earliest_fail_by_prob[s.problem_id] >= s.submitted_at)
        for s in today_accepted
    )

    streak_active_today = (xp.streak_last_date == today) or (total_solved_today > 0)

    # Week accepted (practice + published course exercises)
    week_accepted = [s for s in accepted_subs if s.submitted_at and s.submitted_at.date() >= start_of_week]
    week_solved_problem_ids = list(set([s.problem_id for s in week_accepted]))
    week_probs = Problem.query.filter(Problem.id.in_(week_solved_problem_ids)).all() if week_solved_problem_ids else []
    week_course_solved = [
        ex_row for prog_row, ex_row in course_solved_rows
        if prog_row.solved_at and prog_row.solved_at.date() >= start_of_week
    ]

    medium_solved_week = (
        sum(1 for p in week_probs if p.difficulty == 'Medium')
        + sum(1 for ex_row in week_course_solved if (ex_row.difficulty or '').lower() == 'medium')
    )
    week_topic_set = set([p.nexlab_topic for p in week_probs if p.nexlab_topic])
    for ex_row in week_course_solved:
        for t in (ex_row.tags or []):
            t_str = str(t).strip()
            if t_str:
                week_topic_set.add(t_str)
    topics_solved_week = len(week_topic_set)
    problems_solved_week = len(week_solved_problem_ids) + len(week_course_solved)

    # 4. Check user claimed quests
    claims = StudentQuestClaim.query.filter_by(student_id=user_id).all()
    claimed_keys = set([c.quest_key for c in claims])

    today_str = today.isoformat()
    week_str = start_of_week.isoformat()

    # 5. Weekly calendar columns (Mon - Sun)
    calendar_days = []
    active_days_in_week = 0
    for i in range(7):
        d = start_of_week + timedelta(days=i)
        is_act = (d in active_dates)
        if is_act:
            active_days_in_week += 1
        calendar_days.append({
            'name': d.strftime('%a'),
            'date': d.day,
            'iso_date': d.isoformat(),
            'is_active': is_act,
            'is_today': (d == today),
            'is_future': (d > today),
        })

    # 6. Hero Banner Today's Quest
    hero_progress = min(3, array_solved_today)
    hero_is_completed = hero_progress >= 3
    hero_key = f"daily_array_3_{today_str}"
    hero_is_claimed = hero_key in claimed_keys
    hero_xp = 30
    hero_quest = {
        'id': hero_key,
        'title': "Solve 3 Array Problems",
        'description': "Build your problem-solving habit and earn bonus XP!",
        'xp_reward': hero_xp,
        'difficulty': "Easy – Medium",
        'topic': "Arrays",
        'ends_in': daily_resets_in,
        'progress': hero_progress,
        'total': 3,
        'is_completed': hero_is_completed,
        'is_claimed': hero_is_claimed,
        'action_label': (
            "Completed" if (hero_is_completed and hero_is_claimed)
            else (f"Claim +{hero_xp} XP" if hero_is_completed
                  else ("Continue Quest" if hero_progress > 0 else "Start Quest"))
        ),
        'action_url': f"{action_base}/library?topic=Array",
    }

    # 7. Daily Quests (5 items)
    q1_prog = min(1, total_solved_today)
    q2_prog = min(3, array_solved_today)
    q3_prog = 1 if streak_active_today else 0
    q4_prog = 1 if first_attempt_today else 0
    q5_prog = min(1, medium_solved_today)

    def _daily_label(done, claimed, xp_reward, fallback):
        if done and claimed:
            return "Completed"
        if done:
            return f"Claim +{xp_reward} XP"
        return fallback

    q1_key, q1_done = f"daily_solve_1_{today_str}", q1_prog >= 1
    q2_key, q2_done = f"daily_array_3_{today_str}", q2_prog >= 3
    q3_key, q3_done = f"daily_streak_1_{today_str}", q3_prog >= 1
    q4_key, q4_done = f"daily_first_attempt_{today_str}", q4_prog >= 1
    q5_key, q5_done = f"daily_medium_1_{today_str}", q5_prog >= 1

    daily_items = [
        {
            'id': q1_key,
            'title': "Solve 1 Problem",
            'subtitle': "Any difficulty level",
            'icon': "check",
            'xp_reward': 10,
            'progress': q1_prog,
            'total': 1,
            'is_completed': q1_done,
            'is_claimed': q1_key in claimed_keys,
            'action_label': _daily_label(q1_done, q1_key in claimed_keys, 10, "Solve Now"),
            'action_url': f"{action_base}/library",
        },
        {
            'id': q2_key,
            'title': "Solve 3 Array Problems",
            'subtitle': "Easy – Medium",
            'icon': "target",
            'xp_reward': 30,
            'progress': q2_prog,
            'total': 3,
            'is_completed': q2_done,
            'is_claimed': q2_key in claimed_keys,
            'action_label': _daily_label(q2_done, q2_key in claimed_keys, 30, "Continue" if q2_prog > 0 else "Solve Now"),
            'action_url': f"{action_base}/library?topic=Array",
        },
        {
            'id': q3_key,
            'title': "Maintain 1 Day Streak",
            'subtitle': "Check in or solve at least one problem today",
            'icon': "flame",
            'xp_reward': 20,
            'progress': q3_prog,
            'total': 1,
            'is_completed': q3_done,
            'is_claimed': q3_key in claimed_keys,
            'action_label': _daily_label(q3_done, q3_key in claimed_keys, 20, "Solve Now"),
            'action_url': f"{action_base}/library",
        },
        {
            'id': q4_key,
            'title': "Get 100% on a Problem",
            'subtitle': "First attempt correct",
            'icon': "zap",
            'xp_reward': 25,
            'progress': q4_prog,
            'total': 1,
            'is_completed': q4_done,
            'is_claimed': q4_key in claimed_keys,
            'action_label': _daily_label(q4_done, q4_key in claimed_keys, 25, "Try a Problem"),
            'action_url': f"{action_base}/daily",
        },
        {
            'id': q5_key,
            'title': "Solve a Medium Problem",
            'subtitle': "Any topic",
            'icon': "target",
            'xp_reward': 30,
            'progress': q5_prog,
            'total': 1,
            'is_completed': q5_done,
            'is_claimed': q5_key in claimed_keys,
            'action_label': _daily_label(q5_done, q5_key in claimed_keys, 30, "Explore Problems"),
            'action_url': f"{action_base}/library?difficulty=Medium",
        },
    ]
    daily_completed_count = sum(1 for item in daily_items if item['is_completed'])

    # 8. Weekly Quests (5 items)
    w1_prog = min(20, problems_solved_week)
    w2_prog = min(10, medium_solved_week)
    w3_prog = min(5, topics_solved_week)
    w4_prog = min(3, xp.streak_days)
    try:
        from app.models.practice_extras import ContestParticipant
        week_start_dt = datetime.combine(start_of_week, datetime.min.time())
        weekly_contests = ContestParticipant.query.filter(
            ContestParticipant.user_id == user_id,
            ContestParticipant.joined_at >= week_start_dt,
        ).count()
    except Exception:
        weekly_contests = 0
    w5_prog = min(1, weekly_contests)

    weekly_items = [
        {
            'id': f"weekly_solve_20_{week_str}",
            'title': "Solve 20 Problems",
            'icon': "code",
            'xp_reward': 200,
            'progress': w1_prog,
            'total': 20,
            'is_completed': w1_prog >= 20,
            'is_claimed': f"weekly_solve_20_{week_str}" in claimed_keys,
            'action_url': f"{action_base}/library",
        },
        {
            'id': f"weekly_medium_10_{week_str}",
            'title': "Solve 10 Medium Problems",
            'icon': "chart",
            'xp_reward': 250,
            'progress': w2_prog,
            'total': 10,
            'is_completed': w2_prog >= 10,
            'is_claimed': f"weekly_medium_10_{week_str}" in claimed_keys,
            'action_url': f"{action_base}/library?difficulty=Medium",
        },
        {
            'id': f"weekly_topics_5_{week_str}",
            'title': "Solve in 5 Different Topics",
            'icon': "layers",
            'xp_reward': 200,
            'progress': w3_prog,
            'total': 5,
            'is_completed': w3_prog >= 5,
            'is_claimed': f"weekly_topics_5_{week_str}" in claimed_keys,
            'action_url': f"{action_base}/library",
        },
        {
            'id': f"weekly_streak_3_{week_str}",
            'title': "Achieve 3-Day Streak",
            'icon': "flame",
            'xp_reward': 300,
            'progress': w4_prog,
            'total': 3,
            'is_completed': w4_prog >= 3,
            'is_claimed': f"weekly_streak_3_{week_str}" in claimed_keys,
            'action_url': f"{action_base}/library",
        },
        {
            'id': f"weekly_contest_1_{week_str}",
            'title': "Participate in 1 Contest",
            'icon': "trophy",
            'xp_reward': 400,
            'progress': w5_prog,
            'total': 1,
            'is_completed': w5_prog >= 1,
            'is_claimed': f"weekly_contest_1_{week_str}" in claimed_keys,
            'action_url': f"{action_base}/library",
        },
    ]
    weekly_completed_count = sum(1 for item in weekly_items if item['is_completed'])

    # 9. Skill & Achievement Quests
    achievement_items = [
        {
            'id': "first_solve",
            'title': "First Solve",
            'subtitle': "Solve your first problem",
            'icon': "target",
            'xp_reward': 50,
            'progress': min(1, xp.problems_solved),
            'total': 1,
            'is_earned': (xp.problems_solved >= 1) or ('first_solve' in badge_ids),
        },
        {
            'id': "streak_7",
            'title': "7-Day Streak",
            'subtitle': "Maintain a 7-day streak",
            'icon': "flame",
            'xp_reward': 100,
            'progress': min(7, xp.streak_days or 0),
            'total': 7,
            'is_earned': ((xp.streak_days or 0) >= 7),
        },
        {
            'id': "streak_30",
            'title': "30-Day Streak",
            'subtitle': "Maintain a 30-day streak",
            'icon': "sparkles",
            'xp_reward': 500,
            'progress': min(30, xp.streak_days or 0),
            'total': 30,
            'is_earned': ((xp.streak_days or 0) >= 30) or ('streak_30' in badge_ids),
        },
        {
            'id': "easy_10",
            'title': "Easy Mode",
            'subtitle': "Solve 10 Easy problems",
            'icon': "check",
            'xp_reward': 100,
            'progress': min(10, xp.easy_solved or 0),
            'total': 10,
            'is_earned': ((xp.easy_solved or 0) >= 10) or ('easy_10' in badge_ids),
        },
        {
            'id': "medium_10",
            'title': "Rising Star",
            'subtitle': "Solve 10 Medium problems",
            'icon': "zap",
            'xp_reward': 150,
            'progress': min(10, xp.medium_solved or 0),
            'total': 10,
            'is_earned': ((xp.medium_solved or 0) >= 10) or ('medium_10' in badge_ids),
        },
        {
            'id': "hard_5",
            'title': "Diamond Coder",
            'subtitle': "Solve 5 Hard problems",
            'icon': "diamond",
            'xp_reward': 300,
            'progress': min(5, xp.hard_solved or 0),
            'total': 5,
            'is_earned': ((xp.hard_solved or 0) >= 5) or ('hard_5' in badge_ids),
        },
        {
            'id': "centurion",
            'title': "Centurion",
            'subtitle': "Solve 100 problems",
            'icon': "award",
            'xp_reward': 500,
            'progress': min(100, xp.problems_solved or 0),
            'total': 100,
            'is_earned': ((xp.problems_solved or 0) >= 100) or ('centurion' in badge_ids),
        },
    ]
    for item in achievement_items:
        item_claimed = item['id'] in claimed_keys
        item['is_claimed'] = item_claimed
        if item['is_earned'] and not item_claimed:
            item['action_label'] = f"Claim +{item['xp_reward']} XP"
        elif item_claimed:
            item['action_label'] = "Claimed"
        else:
            item['action_label'] = "In Progress"

    return {
        'stats': {
            'streak_days': xp.streak_days or 0,
            'total_xp': xp.total_xp or 0,
            'problems_solved': xp.problems_solved or 0,
            'easy_solved': xp.easy_solved or 0,
            'medium_solved': xp.medium_solved or 0,
            'hard_solved': xp.hard_solved or 0,
            'level': xp.level,
            'level_name': xp.level_name,
            'global_rank': global_rank,
            'institution_rank': institution_rank,
        },
        'today_quest': hero_quest,
        'weekly_progress': {
            'range_label': range_label,
            'active_days_count': active_days_in_week,
            'total_days': 7,
            'reward_xp': 100,
            'days': calendar_days,
        },
        'daily_quests': {
            'completed_count': daily_completed_count,
            'total_count': len(daily_items),
            'resets_in': daily_resets_in,
            'items': daily_items,
        },
        'weekly_quests': {
            'completed_count': weekly_completed_count,
            'total_count': len(weekly_items),
            'resets_in': weekly_resets_in,
            'items': weekly_items,
        },
        'achievement_quests': {
            'items': achievement_items,
        },
        # Backwards compatible fields
        'xp': xp.to_dict(),
        'badges': [b.to_dict() for b in badges],
        'rank': institution_rank if (role == 'student' and institution_id) else global_rank,
        'scope': 'institution' if (role == 'student' and institution_id) else 'global',
    }


def claim_quest_reward(user_id: str, quest_key: str, role: str = 'student', institution_id: str = None) -> dict:
    if not quest_key or not isinstance(quest_key, str):
        return {'error': 'Invalid quest_key'}

    existing = StudentQuestClaim.query.filter_by(student_id=user_id, quest_key=quest_key).first()
    if existing:
        return {'error': 'Quest reward already claimed', 'claimed': True}

    # Verify quest_key against the user's actual completed, unclaimed quests
    dashboard = get_quest_dashboard_data(user_id, role=role, institution_id=institution_id)
    eligible = {}
    for item in (dashboard.get('daily_quests') or {}).get('items', []):
        if item.get('is_completed') and not item.get('is_claimed'):
            eligible[item['id']] = ('daily', int(item.get('xp_reward') or 0))
    for item in (dashboard.get('weekly_quests') or {}).get('items', []):
        if item.get('is_completed') and not item.get('is_claimed'):
            eligible[item['id']] = ('weekly', int(item.get('xp_reward') or 0))
    for item in (dashboard.get('achievement_quests') or {}).get('items', []):
        if item.get('is_earned'):
            eligible[item['id']] = ('achievement', int(item.get('xp_reward') or 0))

    if quest_key not in eligible:
        return {'error': 'Quest is not completed or not eligible for claiming'}

    q_type, reward = eligible[quest_key]

    from sqlalchemy.exc import IntegrityError
    claim = StudentQuestClaim(
        student_id=user_id,
        quest_key=quest_key,
        quest_type=q_type,
        xp_awarded=reward,
    )
    db.session.add(claim)

    xp = _get_or_create_xp(user_id)
    xp.add_xp(reward)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Quest reward already claimed', 'already_claimed': True}

    return {
        'success': True,
        'xp_awarded': reward,
        'total_xp': xp.total_xp or 0,
        'level': xp.level,
        'level_name': xp.level_name,
    }
