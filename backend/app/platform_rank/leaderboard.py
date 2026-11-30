"""
Platform Leaderboard Engine (Track 2)
Provides Global, Topic-specific, and Institution-scoped practice leaderboards
with period filtering (all-time, monthly, weekly) and tenant isolation.
"""
from contextlib import nullcontext
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy import func
from app.db_rls import rls_bypass_context
from app.extensions import db
from app.models.user import User
from app.models.practice import Problem, PracticeSubmission, StudentXP, PlatformRating, xp_to_level
from app.platform_rank.blended import expand_topic_aliases

DIFF_WEIGHTS = {'Easy': 10.0, 'Medium': 30.0, 'Hard': 70.0}


def _display_name(u: Optional[User], fallback: str = 'Anonymous Coder') -> str:
    if not u:
        return fallback
    return getattr(u, 'full_name', None) or getattr(u, 'name', None) or fallback


def _visible_identity(
    u: Optional[User],
    xp_rec: Optional[StudentXP],
    rank_pos: int,
    is_current_user: bool,
    same_institution: bool = False,
) -> Dict[str, Any]:
    """Mask cross-tenant PII unless the user explicitly opted into profile_public,
    is viewing their own row, or is on an institution-scoped board."""
    is_public = bool(xp_rec and getattr(xp_rec, 'profile_public', False))
    can_show = is_current_user or is_public or same_institution
    if can_show:
        name = _display_name(u)
        avatar = (
            getattr(u, 'profile_pic_url', None) or getattr(u, 'avatar_url', None)
            if u else None
        )
        sid = u.id if u else f'anon-{rank_pos}'
    else:
        name = 'Anonymous Coder'
        avatar = None
        sid = f'anon-{rank_pos}'
    return {
        'student_id': sid,
        'name': name,
        'avatar_url': avatar,
        'profile_slug': xp_rec.profile_slug if (xp_rec and is_public) else None,
    }


def _period_cutoff(now: datetime, period: str) -> Optional[datetime]:
    if period == 'weekly':
        return now - timedelta(days=7)
    if period == 'monthly':
        return now - timedelta(days=30)
    if period == '90d':
        return now - timedelta(days=90)
    return None


def get_platform_leaderboard(
    scope: str = 'global',
    scope_id: Optional[str] = None,
    period: str = 'all_time',
    current_student_id: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Builds the competitive Track-2 platform leaderboard.
    Scopes:
      - 'global': all platform participants
      - 'topic': participants ranked by solves in a specific nexlab_topic
      - 'institution': students belonging to institution_id (using platform rating only!)
    Periods:
      - 'all_time', 'monthly', 'weekly', '90d'
    """
    if scope == 'institution' and not scope_id:
        return {
            'scope': scope,
            'period': period,
            'cohort_size': 0,
            'leaderboard': [],
            'my_standing': None,
        }

    same_institution = False
    if scope == 'institution' and scope_id:
        if not current_student_id:
            return {
                'scope': scope,
                'period': period,
                'cohort_size': 0,
                'leaderboard': [],
                'my_standing': None,
            }
        caller = User.query.get(current_student_id)
        caller_role = getattr(caller, 'role', None) if caller else None
        if caller and caller.institution_id == scope_id:
            same_institution = True
        elif caller_role != 'platform_admin':
            return {
                'scope': scope,
                'period': period,
                'cohort_size': 0,
                'leaderboard': [],
                'my_standing': None,
            }
    now = datetime.utcnow()
    cutoff = _period_cutoff(now, period)

    rls_ctx = rls_bypass_context() if scope in ('global', 'topic') else nullcontext()
    with rls_ctx:
        # 1. Topic-scoped Leaderboard (respects period & deduplicates per problem)
        if scope == 'topic' and scope_id:
            aliases = expand_topic_aliases(scope_id)
            alias_lower = {a.strip().lower() for a in aliases}

            sub_q = (
                db.session.query(
                    PracticeSubmission.student_id,
                    Problem.id.label('problem_id'),
                    Problem.difficulty,
                    func.min(PracticeSubmission.submitted_at).label('first_solved'),
                )
                .join(Problem, PracticeSubmission.problem_id == Problem.id)
                .filter(
                    Problem.nexlab_topic.in_(aliases),
                    func.lower(PracticeSubmission.status) == 'accepted',
                    PracticeSubmission.is_run == False,
                )
            )
            if cutoff is not None:
                sub_q = sub_q.filter(PracticeSubmission.submitted_at >= cutoff)
            topic_subs = sub_q.group_by(PracticeSubmission.student_id, Problem.id, Problem.difficulty).all()

            student_topic_ratings: Dict[str, float] = {}
            student_solved_counts: Dict[str, int] = {}
            student_diff_counts: Dict[str, Dict[str, int]] = {}

            for row in topic_subs:
                sid = row.student_id
                diff = (row.difficulty or 'Easy').capitalize()
                score = DIFF_WEIGHTS.get(diff, 10.0)
                student_topic_ratings[sid] = student_topic_ratings.get(sid, 0.0) + score
                student_solved_counts[sid] = student_solved_counts.get(sid, 0) + 1
                dc = student_diff_counts.setdefault(sid, {'Easy': 0, 'Medium': 0, 'Hard': 0})
                if diff in dc:
                    dc[diff] += 1

            from app.models.platform_content import PlatformProgress, PlatformExercise, PlatformCourse
            course_q = (
                db.session.query(
                    PlatformProgress.user_id,
                    PlatformExercise.id,
                    PlatformExercise.difficulty,
                    PlatformCourse.tags,
                    PlatformCourse.title,
                )
                .join(PlatformExercise, PlatformProgress.exercise_id == PlatformExercise.id)
                .join(PlatformCourse, PlatformProgress.course_id == PlatformCourse.id)
                .filter(
                    PlatformProgress.status == 'solved',
                    PlatformExercise.is_published.is_(True),
                    PlatformCourse.is_published.is_(True),
                )
            )
            if cutoff is not None:
                course_q = course_q.filter(PlatformProgress.solved_at >= cutoff)
            free_course_solves = course_q.all()

            seen_course_solves = set()
            for uid, ex_id, ex_diff, tags, ctitle in free_course_solves:
                if (uid, ex_id) in seen_course_solves:
                    continue
                tags_list = {str(t).strip().lower() for t in (tags or []) if t}
                if ctitle:
                    tags_list.add(str(ctitle).strip().lower())
                if tags_list & alias_lower:
                    seen_course_solves.add((uid, ex_id))
                    diff = (ex_diff or 'Easy').capitalize()
                    score = DIFF_WEIGHTS.get(diff, 10.0)
                    student_topic_ratings[uid] = student_topic_ratings.get(uid, 0.0) + score
                    student_solved_counts[uid] = student_solved_counts.get(uid, 0) + 1
                    dc = student_diff_counts.setdefault(uid, {'Easy': 0, 'Medium': 0, 'Hard': 0})
                    if diff in dc:
                        dc[diff] += 1

            sorted_students = sorted(
                student_topic_ratings.items(),
                key=lambda x: (-x[1], -student_solved_counts.get(x[0], 0), str(x[0])),
            )
            cohort_size = len(sorted_students)

            user_ids = [s[0] for s in sorted_students[:limit]]
            if current_student_id and current_student_id not in user_ids:
                user_ids.append(current_student_id)

            users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
            xps = {x.student_id: x for x in StudentXP.query.filter(StudentXP.student_id.in_(user_ids)).all()} if user_ids else {}

            leaderboard_items = []
            my_standing = None
            current_pos = 1
            prev_score = None

            for idx, (sid, score) in enumerate(sorted_students):
                if prev_score is not None and score < prev_score:
                    current_pos = idx + 1
                prev_score = score
                pos = current_pos
                percentile = (
                    round(100.0 * (1.0 - (float(pos - 1) / max(1, cohort_size))), 1)
                    if cohort_size >= 5 else None
                )
                u = users.get(sid)
                xp_rec = xps.get(sid)
                lvl, lvl_name = xp_to_level(xp_rec.total_xp if xp_rec else 0)
                is_me = (sid == current_student_id)
                ident = _visible_identity(u, xp_rec, pos, is_me, same_institution=False)
                name = ident['name']
                dc = student_diff_counts.get(sid, {})

                item = {
                    'position': pos,
                    'student_id': ident['student_id'],
                    'student_name': name,
                    'full_name': name,
                    'name': name,
                    'avatar_url': ident['avatar_url'],
                    'profile_slug': ident['profile_slug'],
                    'rating': round(score, 1),
                    'level': lvl,
                    'level_name': lvl_name,
                    'problems_solved': student_solved_counts.get(sid, 0),
                    'easy_solved': int(dc.get('Easy', 0)),
                    'medium_solved': int(dc.get('Medium', 0)),
                    'hard_solved': int(dc.get('Hard', 0)),
                    'percentile': percentile,
                    'is_current_user': is_me,
                }
                if sid == current_student_id:
                    my_standing = item
                if idx < limit:
                    leaderboard_items.append(item)

            return {
                'scope': 'topic',
                'topic': scope_id,
                'period': period,
                'cohort_size': cohort_size,
                'leaderboard': leaderboard_items,
                'my_standing': my_standing,
            }

        # 2. Period-windowed Global or Institution Leaderboard (weekly / monthly / 90d)
        if cutoff is not None:
            sub_q = (
                db.session.query(
                    PracticeSubmission.student_id,
                    Problem.id.label('problem_id'),
                    Problem.difficulty,
                )
                .join(Problem, PracticeSubmission.problem_id == Problem.id)
                .join(User, PracticeSubmission.student_id == User.id)
                .filter(
                    func.lower(PracticeSubmission.status) == 'accepted',
                    PracticeSubmission.is_run == False,
                    PracticeSubmission.submitted_at >= cutoff,
                )
            )
            if scope == 'institution' and scope_id:
                sub_q = sub_q.filter(User.institution_id == scope_id)
            period_subs = sub_q.group_by(PracticeSubmission.student_id, Problem.id, Problem.difficulty).all()

            scores: Dict[str, float] = {}
            solves: Dict[str, int] = {}
            diff_counts: Dict[str, Dict[str, int]] = {}
            for row in period_subs:
                sid = row.student_id
                diff = (row.difficulty or 'Easy').capitalize()
                scores[sid] = scores.get(sid, 0.0) + DIFF_WEIGHTS.get(diff, 10.0)
                solves[sid] = solves.get(sid, 0) + 1
                dc = diff_counts.setdefault(sid, {'Easy': 0, 'Medium': 0, 'Hard': 0})
                if diff in dc:
                    dc[diff] += 1

            from app.models.platform_content import PlatformProgress, PlatformExercise, PlatformCourse
            cq = (
                db.session.query(PlatformProgress.user_id, PlatformExercise.id, PlatformExercise.difficulty)
                .join(PlatformExercise, PlatformProgress.exercise_id == PlatformExercise.id)
                .join(PlatformCourse, PlatformProgress.course_id == PlatformCourse.id)
                .join(User, PlatformProgress.user_id == User.id)
                .filter(
                    PlatformProgress.status == 'solved',
                    PlatformProgress.solved_at >= cutoff,
                    PlatformExercise.is_published.is_(True),
                    PlatformCourse.is_published.is_(True),
                )
            )
            if scope == 'institution' and scope_id:
                cq = cq.filter(User.institution_id == scope_id)
            for uid, ex_id, ex_diff in cq.all():
                diff = (ex_diff or 'Easy').capitalize()
                scores[uid] = scores.get(uid, 0.0) + DIFF_WEIGHTS.get(diff, 10.0)
                solves[uid] = solves.get(uid, 0) + 1
                dc = diff_counts.setdefault(uid, {'Easy': 0, 'Medium': 0, 'Hard': 0})
                if diff in dc:
                    dc[diff] += 1

            sorted_students = sorted(
                scores.items(),
                key=lambda x: (-x[1], -solves.get(x[0], 0), str(x[0])),
            )
            cohort_size = len(sorted_students)
            user_ids = [s[0] for s in sorted_students[:limit]]
            if current_student_id and current_student_id not in user_ids:
                user_ids.append(current_student_id)
            users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
            xps = {x.student_id: x for x in StudentXP.query.filter(StudentXP.student_id.in_(user_ids)).all()} if user_ids else {}

            leaderboard_items = []
            my_standing = None
            current_pos = 1
            prev_score = None
            for idx, (sid, sc) in enumerate(sorted_students):
                if prev_score is not None and sc < prev_score:
                    current_pos = idx + 1
                prev_score = sc
                pos = current_pos
                percentile = (
                    round(100.0 * (1.0 - (float(pos - 1) / max(1, cohort_size))), 1)
                    if cohort_size >= 5 else None
                )
                u = users.get(sid)
                xp_rec = xps.get(sid)
                lvl, lvl_name = xp_to_level(xp_rec.total_xp if xp_rec else 0)
                is_me = (sid == current_student_id)
                ident = _visible_identity(u, xp_rec, pos, is_me, same_institution=same_institution)
                name = ident['name']
                dc = diff_counts.get(sid, {})
                item = {
                    'position': pos,
                    'student_id': ident['student_id'],
                    'student_name': name,
                    'full_name': name,
                    'name': name,
                    'avatar_url': ident['avatar_url'],
                    'profile_slug': ident['profile_slug'],
                    'rating': round(sc, 1),
                    'level': lvl,
                    'level_name': lvl_name,
                    'problems_solved': solves.get(sid, 0),
                    'easy_solved': int(dc.get('Easy', 0)),
                    'medium_solved': int(dc.get('Medium', 0)),
                    'hard_solved': int(dc.get('Hard', 0)),
                    'streak_days': xp_rec.streak_days if xp_rec else 0,
                    'percentile': percentile,
                    'is_current_user': is_me,
                }
                if sid == current_student_id:
                    my_standing = item
                if idx < limit:
                    leaderboard_items.append(item)

            return {
                'scope': scope,
                'period': period,
                'cohort_size': cohort_size,
                'leaderboard': leaderboard_items,
                'my_standing': my_standing,
            }

        # 3. All-time Global or Institution-scoped Leaderboard
        base_q = db.session.query(PlatformRating, User, StudentXP).join(User, PlatformRating.student_id == User.id)
        base_q = base_q.outerjoin(StudentXP, PlatformRating.student_id == StudentXP.student_id)
        base_q = base_q.filter(PlatformRating.problems_solved > 0, PlatformRating.rating > 0)

        if scope == 'institution' and scope_id:
            base_q = base_q.filter(User.institution_id == scope_id)

        cohort_size = base_q.count()
        page_rows = (
            base_q.order_by(
                PlatformRating.rating.desc(),
                PlatformRating.problems_solved.desc(),
                PlatformRating.student_id.asc(),
            )
            .offset(0)
            .limit(limit)
            .all()
        )

        leaderboard_items = []
        my_standing = None
        current_pos = 1
        prev_rating = None

        for idx, (rating_rec, u, xp_rec) in enumerate(page_rows):
            raw_rating = float(rating_rec.rating or 0.0)
            if prev_rating is not None and raw_rating < prev_rating:
                current_pos = idx + 1
            prev_rating = raw_rating
            pos = current_pos
            percentile = (
                round(100.0 * (1.0 - (float(pos - 1) / max(1, cohort_size))), 1)
                if cohort_size >= 5 else None
            )
            lvl, lvl_name = xp_to_level(xp_rec.total_xp if xp_rec else 0)
            is_me = (u.id == current_student_id)
            ident = _visible_identity(u, xp_rec, pos, is_me, same_institution=same_institution)
            name = ident['name']

            item = {
                'position': pos,
                'student_id': ident['student_id'],
                'student_name': name,
                'full_name': name,
                'name': name,
                'avatar_url': ident['avatar_url'],
                'profile_slug': ident['profile_slug'],
                'rating': round(raw_rating, 1),
                'level': lvl,
                'level_name': lvl_name,
                'problems_solved': rating_rec.problems_solved,
                'easy_solved': int(rating_rec.easy_solved or 0),
                'medium_solved': int(rating_rec.medium_solved or 0),
                'hard_solved': int(rating_rec.hard_solved or 0),
                'streak_days': rating_rec.streak_days,
                'percentile': percentile,
                'is_current_user': is_me,
            }

            if is_me:
                my_standing = item
            leaderboard_items.append(item)

        if my_standing is None and current_student_id:
            my_row = base_q.filter(User.id == current_student_id).first()
            if my_row:
                rating_rec, u, xp_rec = my_row
                higher_q = db.session.query(func.count(PlatformRating.student_id)).join(
                    User, PlatformRating.student_id == User.id
                ).filter(
                    PlatformRating.problems_solved > 0,
                    PlatformRating.rating > rating_rec.rating,
                )
                if scope == 'institution' and scope_id:
                    higher_q = higher_q.filter(User.institution_id == scope_id)
                pos = int(higher_q.scalar() or 0) + 1
                percentile = (
                    round(100.0 * (1.0 - (float(pos - 1) / max(1, cohort_size))), 1)
                    if cohort_size >= 5 else None
                )
                lvl, lvl_name = xp_to_level(xp_rec.total_xp if xp_rec else 0)
                ident = _visible_identity(u, xp_rec, pos, True, same_institution=same_institution)
                my_standing = {
                    'position': pos,
                    'student_id': ident['student_id'],
                    'student_name': ident['name'],
                    'full_name': ident['name'],
                    'name': ident['name'],
                    'avatar_url': ident['avatar_url'],
                    'profile_slug': ident['profile_slug'],
                    'rating': round(float(rating_rec.rating or 0.0), 1),
                    'level': lvl,
                    'level_name': lvl_name,
                    'problems_solved': rating_rec.problems_solved,
                    'easy_solved': int(rating_rec.easy_solved or 0),
                    'medium_solved': int(rating_rec.medium_solved or 0),
                    'hard_solved': int(rating_rec.hard_solved or 0),
                    'streak_days': rating_rec.streak_days,
                    'percentile': percentile,
                    'is_current_user': True,
                }

        return {
            'scope': scope,
            'period': period,
            'cohort_size': cohort_size,
            'leaderboard': leaderboard_items,
            'my_standing': my_standing,
        }
