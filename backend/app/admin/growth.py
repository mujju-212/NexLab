"""
app/admin/growth.py — Platform Admin: growth analytics + exports (Phase 3).

  Funnel      signup → activated (ran code within 7d) → first solve (14d)
              → retained (still active days 7–30 after signup)
  Cohorts     weekly signup cohorts × week-N activity matrix (8 weeks)
  Direct users  the platform-user cohort: growth, DAU, XP distribution, tops
  Exports     CSV streams (users, activity) — audited
"""
import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta

from flask import Blueprint, Response, jsonify, request, g
from sqlalchemy import func

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.user import User
from app.models.practice import PracticeSubmission, StudentXP
from app.models.platform_content import PlatformProgress

admin_growth_bp = Blueprint('admin_growth', __name__)


def _bounded_int(raw, default: int, lo: int, hi: int) -> int:
    try:
        val = int(raw) if raw is not None and str(raw).strip() != '' else default
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, val))


def _bulk_activity_dates(user_ids, since=None):
    """Map user_id -> set of distinct activity dates in 2 bulk SQL queries."""
    activity_by_user = defaultdict(set)
    if not user_ids:
        return activity_by_user

    q1 = (
        db.session.query(
            PracticeSubmission.student_id,
            func.date(PracticeSubmission.submitted_at),
        )
        .filter(
            PracticeSubmission.student_id.in_(user_ids),
            PracticeSubmission.is_run == False,  # noqa: E712
            PracticeSubmission.submitted_at.isnot(None),
        )
    )
    q2 = (
        db.session.query(
            PlatformProgress.user_id,
            func.date(PlatformProgress.created_at),
        )
        .filter(
            PlatformProgress.user_id.in_(user_ids),
            PlatformProgress.created_at.isnot(None),
        )
    )
    if since:
        q1 = q1.filter(PracticeSubmission.submitted_at >= since)
        q2 = q2.filter(PlatformProgress.created_at >= since)

    for uid, d in q1.distinct().all():
        if d:
            activity_by_user[uid].add(d)
    for uid, d in q2.distinct().all():
        if d:
            activity_by_user[uid].add(d)
    return activity_by_user


def _bulk_solved_user_ids(user_ids):
    """Return set of user_ids with at least one solved practice or course item (2 queries)."""
    if not user_ids:
        return set()
    solved = {
        r[0]
        for r in db.session.query(PracticeSubmission.student_id)
        .filter(
            PracticeSubmission.student_id.in_(user_ids),
            PracticeSubmission.status == 'Accepted',
            PracticeSubmission.is_run == False,  # noqa: E712
        )
        .distinct()
        .all()
    }
    solved |= {
        r[0]
        for r in db.session.query(PlatformProgress.user_id)
        .filter(
            PlatformProgress.user_id.in_(user_ids),
            PlatformProgress.status == 'solved',
        )
        .distinct()
        .all()
    }
    return solved


# ── funnel ─────────────────────────────────────────────────────────────────

@admin_growth_bp.route('/analytics/funnel', methods=['GET'])
@require_role('platform_admin')
def funnel():
    """?days=30 — users who SIGNED UP in the window, tracked through the
    activation funnel. Stage definitions:
      activated : first code submission within 7 days of signup
      first_solve: first Accepted solve within 14 days of signup
      retained  : any activity between day 7 and day 30 after signup
    """
    days = _bounded_int(request.args.get('days'), 30, 7, 180)
    since = datetime.utcnow() - timedelta(days=days)
    users = db.session.query(User.id, User.created_at).filter(User.created_at >= since).all()
    n = len(users)
    user_ids = [u[0] for u in users]

    activity_by_user = _bulk_activity_dates(user_ids)
    solved_ids = _bulk_solved_user_ids(user_ids)

    activated = first_solve = retained = 0
    for uid, created_at in users:
        created = created_at or since
        acts = activity_by_user.get(uid)
        if not acts:
            continue
        first = min(acts)
        delta_first = (first - created.date()).days
        if delta_first <= 7:
            activated += 1
        if delta_first <= 14 and uid in solved_ids:
            first_solve += 1
        if any(7 <= (d - created.date()).days <= 30 for d in acts):
            retained += 1

    def pct(x):
        return round(x * 100 / n, 1) if n else 0.0

    return jsonify({
        'window_days': days,
        'stages': [
            {'key': 'signup',      'label': 'Signed up',        'count': n,           'pct': 100.0},
            {'key': 'activated',   'label': 'Ran code (≤7d)',   'count': activated,   'pct': pct(activated)},
            {'key': 'first_solve', 'label': 'Solved (≤14d)',    'count': first_solve, 'pct': pct(first_solve)},
            {'key': 'retained',    'label': 'Active days 7–30', 'count': retained,    'pct': pct(retained)},
        ],
    }), 200


# ── cohorts ────────────────────────────────────────────────────────────────

@admin_growth_bp.route('/analytics/cohorts', methods=['GET'])
@require_role('platform_admin')
def cohorts():
    """Weekly signup cohorts for the last N weeks; cell = % of the cohort
    active in week W after signup (week 0 = signup week)."""
    weeks = _bounded_int(request.args.get('weeks'), 8, 4, 16)
    today = datetime.utcnow().date()
    monday0 = today - timedelta(days=today.weekday())
    earliest_monday = monday0 - timedelta(weeks=weeks - 1)
    latest_end = monday0 + timedelta(days=7)

    # 1 query for all users in the cohort window + 2 bulk queries for all their activity dates
    all_cohort_users = (
        db.session.query(User.id, User.created_at)
        .filter(
            User.created_at >= datetime.combine(earliest_monday, datetime.min.time()),
            User.created_at < datetime.combine(latest_end, datetime.min.time()),
        )
        .all()
    )
    user_ids = [u[0] for u in all_cohort_users]
    activity_by_user = _bulk_activity_dates(
        user_ids, since=datetime.combine(earliest_monday, datetime.min.time())
    )

    users_by_week = defaultdict(list)
    for uid, created_at in all_cohort_users:
        if not created_at:
            continue
        c_date = created_at.date()
        wk_idx = (c_date - earliest_monday).days // 7
        if 0 <= wk_idx < weeks:
            users_by_week[wk_idx].append(uid)

    out = []
    for w in range(weeks):
        wk_start = earliest_monday + timedelta(weeks=w)
        cohort_ids = users_by_week.get(w, [])
        size = len(cohort_ids)
        row = {'cohort': wk_start.isoformat(), 'size': size, 'cells': []}
        for wk_after in range(weeks - w):
            target_start = wk_start + timedelta(weeks=wk_after)
            target_end = target_start + timedelta(days=7)
            active = sum(
                1 for uid in cohort_ids
                if any(target_start <= d < target_end for d in activity_by_user.get(uid, ()))
            )
            row['cells'].append({
                'week': wk_after,
                'count': active,
                'pct': round(active * 100 / size, 1) if size else None,
            })
        out.append(row)
    return jsonify({'weeks': weeks, 'cohorts': out}), 200


# ── direct (platform) users cohort ─────────────────────────────────────────

@admin_growth_bp.route('/analytics/platform-users', methods=['GET'])
@require_role('platform_admin')
def platform_users_cohort():
    """The direct-user cohort: totals, growth, DAU trend, XP distribution."""
    days = _bounded_int(request.args.get('days'), 30, 7, 90)
    since = datetime.utcnow() - timedelta(days=days)
    since_start = datetime.combine(since.date(), datetime.min.time())

    total = User.query.filter_by(role='platform_user').count()
    active_total = User.query.filter_by(role='platform_user', is_active=True).count()
    signups = User.query.filter(
        User.role == 'platform_user', User.created_at >= since).count()

    # 1 baseline count + 1 grouped daily signup query (replaces N daily COUNTs)
    baseline = User.query.filter(
        User.role == 'platform_user',
        User.created_at < since_start,
    ).count()
    daily_signups = dict(
        db.session.query(func.date(User.created_at), func.count(User.id))
        .filter(User.role == 'platform_user', User.created_at >= since_start)
        .group_by(func.date(User.created_at))
        .all()
    )
    growth = []
    running = baseline
    for i in range(days):
        d = since.date() + timedelta(days=i)
        running += int(daily_signups.get(d, 0))
        growth.append({'date': d.isoformat(), 'count': running})

    # 1 grouped DAU join query (replaces N daily IN(...) queries)
    daily_dau = dict(
        db.session.query(
            func.date(PracticeSubmission.submitted_at),
            func.count(func.distinct(PracticeSubmission.student_id)),
        )
        .join(User, User.id == PracticeSubmission.student_id)
        .filter(
            User.role == 'platform_user',
            PracticeSubmission.submitted_at >= since_start,
        )
        .group_by(func.date(PracticeSubmission.submitted_at))
        .all()
    )
    dau = [
        {'date': (since.date() + timedelta(days=i)).isoformat(),
         'count': int(daily_dau.get(since.date() + timedelta(days=i), 0))}
        for i in range(days)
    ]

    # XP distribution buckets via join (avoids huge IN clause)
    xp_rows = [
        r[0] or 0
        for r in db.session.query(StudentXP.total_xp)
        .join(User, User.id == StudentXP.student_id)
        .filter(User.role == 'platform_user')
        .all()
    ]
    buckets = {'0': 0, '1-99': 0, '100-299': 0, '300-699': 0, '700+': 0}
    for x in xp_rows:
        if x <= 0:
            buckets['0'] += 1
        elif x < 100:
            buckets['1-99'] += 1
        elif x < 300:
            buckets['100-299'] += 1
        elif x < 700:
            buckets['300-699'] += 1
        else:
            buckets['700+'] += 1

    top = [{'id': r[0], 'name': r[1], 'xp': r[2] or 0} for r in
           (db.session.query(User.id, User.full_name, StudentXP.total_xp)
            .join(StudentXP, StudentXP.student_id == User.id)
            .filter(User.role == 'platform_user')
            .order_by(StudentXP.total_xp.desc()).limit(10).all())]

    return jsonify({
        'total': total, 'active': active_total,
        'signups_in_window': signups,
        'growth': growth, 'dau': dau,
        'xp_distribution': buckets,
        'top_learners': top,
    }), 200


# ── CSV exports ────────────────────────────────────────────────────────────

@admin_growth_bp.route('/analytics/export', methods=['GET'])
@require_role('platform_admin')
def export_csv():
    """?report=users|activity — audited CSV stream."""
    report = request.args.get('report', 'users')

    def _csv_safe(v):
        if isinstance(v, str) and v and v[0] in ('=', '+', '-', '@', '\t', '\r'):
            return "'" + v
        return v

    def _csv(headers, rows):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([_csv_safe(c) for c in headers])
        for row in rows:
            w.writerow([_csv_safe(c) for c in row])
        db.session.add(AuditLog(
            institution_id=None, actor_id=g.user_id,
            action='admin.analytics.export', target_type='system', target_id=report,
            detail=f'CSV export: {report} ({len(rows)} rows)',
            module='Platform Analytics', severity='medium'))
        db.session.commit()
        return Response(
            buf.getvalue(), mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename="nexlab_{report}_{datetime.utcnow().strftime("%Y%m%d")}.csv"'})

    if report == 'users':
        rows = [[u.id, u.full_name, u.email, u.role,
                 u.institution_id or 'direct', (u.status or 'active'),
                 u.created_at.isoformat() if u.created_at else '',
                 u.last_login.isoformat() if u.last_login else '']
                for u in User.query.order_by(User.created_at.desc()).limit(50000).all()]
        return _csv(['id', 'full_name', 'email', 'role', 'institution',
                     'status', 'created_at', 'last_login'], rows)

    if report == 'activity':
        rows = [[s.id, s.student_id, s.problem_id, s.language, s.status,
                 s.passed, s.total, s.xp_earned or 0,
                 s.submitted_at.isoformat() if s.submitted_at else '']
                for s in PracticeSubmission.query.filter_by(is_run=False)
                .order_by(PracticeSubmission.submitted_at.desc()).limit(5000).all()]
        return _csv(['id', 'student_id', 'problem_id', 'language', 'status',
                     'passed', 'total_cases', 'xp_earned', 'submitted_at'], rows)

    return jsonify({'error': 'Unknown report. Use users or activity.'}), 400
