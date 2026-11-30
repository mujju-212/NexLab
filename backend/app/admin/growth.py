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

from flask import Blueprint, Response, jsonify, request, g, stream_with_context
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

    def _stream_csv(headers, query, row_fn):
        def generate():
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow([_csv_safe(c) for c in headers])
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
            count = 0
            for item in query.yield_per(500):
                w.writerow([_csv_safe(c) for c in row_fn(item)])
                count += 1
                if count % 500 == 0:
                    yield buf.getvalue()
                    buf.seek(0)
                    buf.truncate(0)
            remaining = buf.getvalue()
            if remaining:
                yield remaining
            db.session.add(AuditLog(
                institution_id=None, actor_id=g.user_id,
                action='admin.analytics.export', target_type='system', target_id=report,
                detail=f'CSV export: {report} ({count} rows)',
                module='Platform Analytics', severity='medium'))
            db.session.commit()

        return Response(
            stream_with_context(generate()),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename="nexlab_{report}_{datetime.utcnow().strftime("%Y%m%d")}.csv"'},
        )

    if report == 'users':
        q = User.query.order_by(User.created_at.desc()).limit(50000)
        return _stream_csv(
            ['id', 'full_name', 'email', 'role', 'institution', 'status', 'created_at', 'last_login'],
            q,
            lambda u: [
                u.id, u.full_name, u.email, u.role,
                u.institution_id or 'direct', (u.status or 'active'),
                u.created_at.isoformat() if u.created_at else '',
                u.last_login.isoformat() if u.last_login else '',
            ],
        )

    if report == 'activity':
        q = PracticeSubmission.query.filter_by(is_run=False) \
            .order_by(PracticeSubmission.submitted_at.desc()).limit(5000)
        return _stream_csv(
            ['id', 'student_id', 'problem_id', 'language', 'status', 'passed', 'total_cases', 'xp_earned', 'submitted_at'],
            q,
            lambda s: [
                s.id, s.student_id, s.problem_id, s.language, s.status,
                s.passed, s.total, s.xp_earned or 0,
                s.submitted_at.isoformat() if s.submitted_at else '',
            ],
        )

    return jsonify({'error': 'Unknown report. Use users or activity.'}), 400


# ── AI Model Pricing (DB-backed, auto-seeded) ──────────────────────────────

@admin_growth_bp.route('/ai/pricing', methods=['GET'])
@require_role('platform_admin')
def list_ai_pricing():
    from app.models.platform_ops import AIModelPricing, seed_default_ai_pricing
    if AIModelPricing.query.count() == 0:
        seed_default_ai_pricing(commit=True)
    provider = (request.args.get('provider') or '').strip().lower()
    q = AIModelPricing.query
    if provider and provider != 'all':
        q = q.filter_by(provider=provider)
    rows = q.order_by(AIModelPricing.provider.asc(), AIModelPricing.model.asc()).all()
    return jsonify({'pricing': [r.to_dict() for r in rows]}), 200


@admin_growth_bp.route('/ai/pricing', methods=['POST'])
@require_role('platform_admin')
def create_ai_pricing():
    from app.models.platform_ops import AIModelPricing
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    provider = (data.get('provider') or '').strip().lower()
    model = (data.get('model') or '').strip()
    if not provider or not model:
        return jsonify({'error': 'provider and model are required.'}), 400
    if AIModelPricing.query.filter_by(model=model).first():
        return jsonify({'error': f'Pricing for model {model!r} already exists.'}), 409
    try:
        prompt_cost = float(data.get('prompt_cost_per_1m', 0.0))
        completion_cost = float(data.get('completion_cost_per_1m', 0.0))
    except (TypeError, ValueError):
        return jsonify({'error': 'Costs must be numeric.'}), 400
    if prompt_cost < 0 or completion_cost < 0:
        return jsonify({'error': 'Costs must be non-negative.'}), 400
    row = AIModelPricing(
        provider=provider[:40],
        model=model[:120],
        prompt_cost_per_1m=prompt_cost,
        completion_cost_per_1m=completion_cost,
        is_active=bool(data.get('is_active', True)),
        effective_from=datetime.utcnow(),
    )
    db.session.add(row)
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id,
        action='admin.ai.pricing_create', target_type='ai_model_pricing', target_id=row.model,
        detail=f'Created pricing for {provider}/{model}: prompt=${prompt_cost}/1M, completion=${completion_cost}/1M',
        module='AI Ops', severity='medium',
    ))
    db.session.commit()
    return jsonify({'pricing': row.to_dict()}), 201


@admin_growth_bp.route('/ai/pricing/<pricing_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_ai_pricing(pricing_id):
    from app.models.platform_ops import AIModelPricing
    row = AIModelPricing.query.get_or_404(pricing_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    if 'provider' in data and str(data['provider']).strip():
        row.provider = str(data['provider']).strip().lower()[:40]
    if 'prompt_cost_per_1m' in data:
        try:
            v = float(data['prompt_cost_per_1m'])
        except (TypeError, ValueError):
            return jsonify({'error': 'prompt_cost_per_1m must be numeric.'}), 400
        if v < 0:
            return jsonify({'error': 'prompt_cost_per_1m must be non-negative.'}), 400
        row.prompt_cost_per_1m = v
    if 'completion_cost_per_1m' in data:
        try:
            v = float(data['completion_cost_per_1m'])
        except (TypeError, ValueError):
            return jsonify({'error': 'completion_cost_per_1m must be numeric.'}), 400
        if v < 0:
            return jsonify({'error': 'completion_cost_per_1m must be non-negative.'}), 400
        row.completion_cost_per_1m = v
    if 'is_active' in data:
        row.is_active = bool(data['is_active'])
    row.updated_at = datetime.utcnow()
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id,
        action='admin.ai.pricing_update', target_type='ai_model_pricing', target_id=row.id,
        detail=f'Updated pricing for {row.provider}/{row.model}',
        module='AI Ops', severity='medium',
    ))
    db.session.commit()
    return jsonify({'pricing': row.to_dict()}), 200


# ── AI Agent Runs Inspector ────────────────────────────────────────────────

@admin_growth_bp.route('/ai/agent-runs', methods=['GET'])
@require_role('platform_admin')
def list_ai_agent_runs():
    from app.models.ai_usage import AIAgentRun
    from app.models.institution import Institution

    status_filter = (request.args.get('status') or '').strip().lower()
    institution_id = (request.args.get('institution_id') or '').strip()
    user_id = (request.args.get('user_id') or '').strip()
    page = _bounded_int(request.args.get('page'), 1, 1, 10000)
    per_page = _bounded_int(request.args.get('per_page'), 30, 1, 100)

    q = AIAgentRun.query
    if status_filter and status_filter != 'all':
        q = q.filter_by(status=status_filter)
    if institution_id:
        q = q.filter_by(institution_id=institution_id)
    if user_id:
        q = q.filter_by(user_id=user_id)

    paged = q.order_by(AIAgentRun.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    items = paged.items
    inst_ids = {r.institution_id for r in items if r.institution_id}
    user_ids = {r.user_id for r in items if r.user_id}
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    user_map = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    out = []
    for r in items:
        d = r.to_dict()
        usr = user_map.get(r.user_id)
        d['institution_name'] = inst_map.get(r.institution_id, 'Unknown')
        d['user_name'] = usr.full_name if usr else 'User'
        d['user_email'] = usr.email if usr else ''
        out.append(d)

    return jsonify({
        'runs': out,
        'total': paged.total,
        'page': page,
        'per_page': per_page,
        'pages': paged.pages,
    }), 200


# ── Top AI Consumers (Institutions + Direct platform_user Learners) ────────

@admin_growth_bp.route('/analytics/ai-usage/users', methods=['GET'])
@require_role('platform_admin')
def top_ai_users():
    from sqlalchemy import case
    from app.models.ai_usage import AIUsageLog
    from app.models.institution import Institution

    days = _bounded_int(request.args.get('days'), 30, 1, 365)
    limit = _bounded_int(request.args.get('limit'), 25, 1, 100)
    role_filter = (request.args.get('role') or '').strip().lower()
    since = datetime.utcnow() - timedelta(days=days)

    q = (
        db.session.query(
            AIUsageLog.user_id,
            func.count(AIUsageLog.id).label('calls'),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens'),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0).label('cost_usd'),
            func.coalesce(func.sum(case((AIUsageLog.success == False, 1), else_=0)), 0).label('failed_calls'),  # noqa: E712
        )
        .filter(AIUsageLog.created_at >= since, AIUsageLog.user_id.isnot(None))
    )
    if role_filter and role_filter != 'all':
        q = q.join(User, User.id == AIUsageLog.user_id).filter(User.role == role_filter)

    rows = (
        q.group_by(AIUsageLog.user_id)
        .order_by(func.coalesce(func.sum(AIUsageLog.total_tokens), 0).desc())
        .limit(limit)
        .all()
    )
    user_ids = [r[0] for r in rows if r[0]]
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    inst_ids = {u.institution_id for u in users.values() if u.institution_id}
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}

    out = []
    for uid, calls, tokens, cost_usd, failed in rows:
        u = users.get(uid)
        out.append({
            'user_id': uid,
            'full_name': u.full_name if u else 'Deleted User',
            'email': u.email if u else '',
            'role': u.role if u else 'unknown',
            'institution_id': u.institution_id if u else None,
            'institution_name': inst_map.get(u.institution_id, 'Direct Platform User') if u else 'Unknown',
            'calls': int(calls or 0),
            'tokens': int(tokens or 0),
            'cost_usd': round(float(cost_usd or 0.0), 4),
            'failed_calls': int(failed or 0),
        })

    return jsonify({'days': days, 'users': out}), 200


# ── Cross-Institution Benchmarking & Health Score ──────────────────────────

@admin_growth_bp.route('/analytics/institutions/benchmark', methods=['GET'])
@require_role('platform_admin')
def institutions_benchmark():
    from app.models.institution import Institution
    from app.models.session import LabSession
    from app.models.ai_usage import AIUsageLog
    from app.models.help import SupportTicket
    from app.institution.quota import get_plan_spec

    days = _bounded_int(request.args.get('days'), 30, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)

    institutions = Institution.query.order_by(Institution.name.asc()).limit(500).all()
    if not institutions:
        return jsonify({'days': days, 'institutions': []}), 200

    # Bulk aggregates (avoid N+1)
    student_counts = dict(
        db.session.query(User.institution_id, func.count(User.id))
        .filter(User.institution_id.isnot(None), User.role == 'student', User.is_active == True)  # noqa: E712
        .group_by(User.institution_id)
        .all()
    )
    active_sessions_map = dict(
        db.session.query(LabSession.institution_id, func.count(LabSession.id))
        .filter(LabSession.status.in_(['active', 'live']))
        .group_by(LabSession.institution_id)
        .all()
    )
    recent_sessions_map = dict(
        db.session.query(LabSession.institution_id, func.count(LabSession.id))
        .filter(func.coalesce(LabSession.started_at, LabSession.scheduled_at) >= since)
        .group_by(LabSession.institution_id)
        .all()
    )
    ai_tokens_map = dict(
        db.session.query(AIUsageLog.institution_id, func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
        .filter(AIUsageLog.institution_id.isnot(None), AIUsageLog.created_at >= since)
        .group_by(AIUsageLog.institution_id)
        .all()
    )
    open_tickets_map = dict(
        db.session.query(SupportTicket.institution_id, func.count(SupportTicket.id))
        .filter(SupportTicket.institution_id.isnot(None), SupportTicket.status.in_(['open', 'in_progress']))
        .group_by(SupportTicket.institution_id)
        .all()
    )

    results = []
    for inst in institutions:
        spec = get_plan_spec(inst.plan)
        seat_limit = int(spec.get('students_default') or 100)
        students = int(student_counts.get(inst.id, 0) or 0)
        seats_pct = round(min(100.0, (students / seat_limit) * 100.0), 1) if seat_limit > 0 else 0.0

        monthly_ai_quota = int(spec.get('ai_tokens_monthly') or 500_000)
        ai_tokens = int(ai_tokens_map.get(inst.id, 0) or 0)
        ai_quota_pct = round(min(100.0, (ai_tokens / monthly_ai_quota) * 100.0), 1) if monthly_ai_quota > 0 else 0.0

        active_sess = int(active_sessions_map.get(inst.id, 0) or 0)
        recent_sess = int(recent_sessions_map.get(inst.id, 0) or 0)
        open_tickets = int(open_tickets_map.get(inst.id, 0) or 0)

        # Deterministic health score 0..100
        score = 50
        if not inst.is_active:
            score = 10
        else:
            if students > 0:
                score += 15
            if seats_pct >= 20:
                score += 5
            if recent_sess > 0:
                score += min(20, recent_sess * 4)
            if ai_tokens > 0:
                score += 10
            if open_tickets > 0:
                score -= min(25, open_tickets * 5)
        score = max(0, min(100, int(score)))

        if score >= 70:
            churn_risk = 'low'
        elif score >= 45:
            churn_risk = 'medium'
        else:
            churn_risk = 'high'

        results.append({
            'institution_id': inst.id,
            'name': inst.name,
            'code': inst.code,
            'plan': inst.plan or 'free',
            'is_active': bool(inst.is_active),
            'students': students,
            'seat_limit': seat_limit,
            'seats_pct': seats_pct,
            'ai_tokens': ai_tokens,
            'ai_quota_monthly': monthly_ai_quota,
            'ai_quota_pct': ai_quota_pct,
            'active_sessions': active_sess,
            'sessions_in_window': recent_sess,
            'open_tickets': open_tickets,
            'health_score': score,
            'churn_risk': churn_risk,
        })

    results.sort(key=lambda x: (x['health_score'], x['sessions_in_window']), reverse=True)
    return jsonify({'days': days, 'institutions': results}), 200


# ── Unit Economics (MRR, ARR, AI Cost vs Estimated Revenue Margin) ─────────

@admin_growth_bp.route('/analytics/unit-economics', methods=['GET'])
@require_role('platform_admin')
def unit_economics():
    from app.models.institution import Institution
    from app.models.ai_usage import AIUsageLog
    from app.institution.quota import get_plan_spec

    days = _bounded_int(request.args.get('days'), 30, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)
    # Approximate INR -> USD for margin display (transparent constant)
    inr_per_usd = 83.0

    from app.models.billing import Invoice
    from app.models.certificates import UserSubscription
    from app.models.plan_catalog import PlanTier

    _CUR_MAP = {
        '₹': 'INR', 'INR': 'INR', '$': 'USD', 'USD': 'USD',
        '€': 'EUR', 'EUR': 'EUR', '£': 'GBP', 'GBP': 'GBP',
        '¥': 'JPY', 'JPY': 'JPY', 'AED': 'AED', 'S$': 'SGD',
        'SGD': 'SGD', 'A$': 'AUD', 'AUD': 'AUD', 'C$': 'CAD', 'CAD': 'CAD',
    }
    def _norm_cur(raw):
        s = str(raw or 'INR').strip()
        return _CUR_MAP.get(s.upper(), _CUR_MAP.get(s, s.upper()[:10] or 'INR'))

    insts = Institution.query.filter_by(is_active=True).all()
    plan_mix = defaultdict(int)
    inst_mrr_by_currency = defaultdict(float)
    billed_institutions = 0
    past_due_institutions = 0
    for inst in insts:
        plan_key = (inst.plan or 'free').lower()
        plan_mix[plan_key] += 1
        sub_st = (getattr(inst, 'subscription_status', None) or 'active').lower()
        if sub_st == 'past_due':
            past_due_institutions += 1
            continue
        if sub_st != 'active':
            continue
        spec = get_plan_spec(plan_key)
        cycle = (getattr(inst, 'billing_cycle', None) or 'monthly').lower()
        monthly_price = 0.0
        if cycle == 'yearly' and spec.get('price_yearly') is not None:
            monthly_price = round(float(spec['price_yearly']) / 12.0, 2)
        elif spec.get('price_monthly') is not None:
            monthly_price = float(spec['price_monthly'])
        if monthly_price > 0:
            cur_code = _norm_cur(spec.get('currency') or 'INR')
            inst_mrr_by_currency[cur_code] += monthly_price
            billed_institutions += 1
    assigned_plan_mrr_inr = round(inst_mrr_by_currency.get('INR', 0.0), 2)

    # Individual learner MRR (from active non-expired UserSubscription rows)
    ind_plan_tiers = {}
    try:
        for t in PlanTier.query.filter_by(scope='individual', is_active=True).all():
            ind_plan_tiers[t.key.lower()] = t
    except Exception:
        pass
    _ind_alias = {'individual_free': 'basic', 'free': 'basic', 'individual_pro': 'pro', 'individual_ultra': 'ultimate'}
    _ind_default_prices = {'pro': (499.0, 4990.0), 'ultimate': (999.0, 9990.0)}
    now_dt = datetime.utcnow()
    ind_mrr_by_currency = defaultdict(float)
    billed_individual_users = 0
    for sub in UserSubscription.query.filter(UserSubscription.status == 'active').all():
        if sub.current_period_end and sub.current_period_end <= now_dt:
            continue
        raw_key = (sub.plan_key or 'basic').lower()
        norm_key = _ind_alias.get(raw_key, raw_key)
        cycle = (sub.billing_cycle or 'monthly').lower()
        monthly_price = 0.0
        cur_code = 'INR'
        tier = ind_plan_tiers.get(raw_key) or ind_plan_tiers.get(norm_key)
        if tier:
            cur_code = _norm_cur(getattr(tier, 'currency', None) or 'INR')
            if cycle == 'yearly' and tier.price_yearly is not None:
                monthly_price = round(float(tier.price_yearly) / 12.0, 2)
            elif tier.price_monthly is not None:
                monthly_price = float(tier.price_monthly)
        elif norm_key in _ind_default_prices:
            pm, py = _ind_default_prices[norm_key]
            monthly_price = round(py / 12.0, 2) if cycle == 'yearly' else pm
        if monthly_price > 0:
            ind_mrr_by_currency[cur_code] += monthly_price
            billed_individual_users += 1
    individual_mrr_inr = round(ind_mrr_by_currency.get('INR', 0.0), 2)
    mrr_by_currency = {
        cur: round(inst_mrr_by_currency.get(cur, 0.0) + ind_mrr_by_currency.get(cur, 0.0), 2)
        for cur in set(inst_mrr_by_currency.keys()) | set(ind_mrr_by_currency.keys())
    }
    arr_by_currency = {cur: round(val * 12.0, 2) for cur, val in mrr_by_currency.items()}

    _inr_filter = db.or_(Invoice.currency.is_(None), Invoice.currency.in_(['₹', 'INR', 'inr']))
    invoiced_paid_inr_window = float(
        db.session.query(func.coalesce(func.sum(Invoice.amount), 0.0))
        .filter(Invoice.status == 'paid', Invoice.billing_date >= since, _inr_filter)
        .scalar() or 0.0
    )
    individual_paid_inr_window = float(
        db.session.query(func.coalesce(func.sum(Invoice.amount), 0.0))
        .filter(
            Invoice.status == 'paid',
            Invoice.billing_date >= since,
            _inr_filter,
            db.or_(Invoice.billing_scope == 'individual', Invoice.user_id.isnot(None)),
        )
        .scalar() or 0.0
    )
    invoiced_institutions = int(
        db.session.query(func.count(func.distinct(Invoice.institution_id)))
        .filter(Invoice.status == 'paid', Invoice.billing_date >= since, Invoice.institution_id.isnot(None))
        .scalar() or 0
    )
    invoiced_pending_inr_window = float(
        db.session.query(func.coalesce(func.sum(Invoice.amount), 0.0))
        .filter(Invoice.status == 'pending', Invoice.billing_date >= since, _inr_filter)
        .scalar() or 0.0
    )
    collected_mrr_inr = round(invoiced_paid_inr_window * (30.0 / max(days, 1)), 2)

    mrr_inr = assigned_plan_mrr_inr + individual_mrr_inr
    arr_inr = mrr_inr * 12.0
    mrr_usd = round(mrr_inr / inr_per_usd, 2)
    arr_usd = round(arr_inr / inr_per_usd, 2)

    ai_cost_usd = float(
        db.session.query(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0))
        .filter(AIUsageLog.created_at >= since)
        .scalar() or 0.0
    )
    # Scale AI cost to monthly equivalent
    monthly_ai_cost_usd = round(ai_cost_usd * (30.0 / max(days, 1)), 4)
    gross_margin_usd = round(mrr_usd - monthly_ai_cost_usd, 2)
    gross_margin_pct = round((gross_margin_usd / mrr_usd) * 100.0, 2) if mrr_usd > 0 else 0.0

    return jsonify({
        'window_days': days,
        'currency_note': (
            f'Assigned-plan run rate combines active paid institution and individual learner plans (INR, converted at {inr_per_usd} INR/USD); '
            'collected revenue reflects paid invoices in the selected window.'
        ),
        'active_institutions': len(insts),
        'billed_institutions': billed_institutions,
        'billed_individual_users': billed_individual_users,
        'invoiced_institutions': invoiced_institutions,
        'past_due_institutions': past_due_institutions,
        'plan_mix': dict(plan_mix),
        'assigned_plan_mrr_inr': round(assigned_plan_mrr_inr, 2),
        'assigned_plan_arr_inr': round(assigned_plan_mrr_inr * 12.0, 2),
        'individual_mrr_inr': round(individual_mrr_inr, 2),
        'individual_paid_inr_window': round(individual_paid_inr_window, 2),
        'invoiced_paid_inr_window': round(invoiced_paid_inr_window, 2),
        'invoiced_pending_inr_window': round(invoiced_pending_inr_window, 2),
        'collected_mrr_inr': collected_mrr_inr,
        'mrr_inr': round(mrr_inr, 2),
        'arr_inr': round(arr_inr, 2),
        'mrr_by_currency': mrr_by_currency,
        'arr_by_currency': arr_by_currency,
        'institution_mrr_by_currency': {k: round(v, 2) for k, v in inst_mrr_by_currency.items()},
        'individual_mrr_by_currency': {k: round(v, 2) for k, v in ind_mrr_by_currency.items()},
        'mrr_usd': mrr_usd,
        'arr_usd': arr_usd,
        'ai_cost_usd_window': round(ai_cost_usd, 4),
        'ai_cost_usd_monthly_run_rate': monthly_ai_cost_usd,
        'estimated_gross_margin_usd': gross_margin_usd,
        'estimated_gross_margin_pct': gross_margin_pct,
    }), 200


# ── Cross-Tenant Live Sessions Ops Monitor & Emergency Stop ────────────────

@admin_growth_bp.route('/ops/live-sessions', methods=['GET'])
@require_role('platform_admin')
def ops_live_sessions():
    from app.models.session import LabSession
    from app.models.institution import Institution

    institution_id = (request.args.get('institution_id') or '').strip()
    q = LabSession.query.filter(LabSession.status.in_(['active', 'live']))
    if institution_id:
        q = q.filter(LabSession.institution_id == institution_id)
    sessions = q.order_by(LabSession.started_at.desc(), LabSession.scheduled_at.desc()).limit(200).all()

    inst_ids = {s.institution_id for s in sessions if s.institution_id}
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}

    out = []
    for s in sessions:
        d = s.to_dict() if hasattr(s, 'to_dict') else {'id': s.id, 'status': s.status}
        d['institution_id'] = s.institution_id
        d['institution_name'] = inst_map.get(s.institution_id, 'Unknown')
        out.append(d)

    return jsonify({'sessions': out, 'count': len(out)}), 200


@admin_growth_bp.route('/ops/live-sessions/<session_id>/force-end', methods=['POST'])
@require_role('platform_admin')
def ops_force_end_live_session(session_id):
    from app.models.session import LabSession
    session = LabSession.query.get_or_404(session_id)
    data = request.get_json(silent=True) or {}
    reason = str((data if isinstance(data, dict) else {}).get('reason') or 'Emergency stop by Platform Admin').strip()[:500]
    prev_status = session.status
    session.status = 'ended'
    if hasattr(session, 'ended_at') and not session.ended_at:
        session.ended_at = datetime.utcnow()
    db.session.add(AuditLog(
        institution_id=session.institution_id,
        actor_id=g.user_id,
        action='admin.ops.force_end_session',
        target_type='lab_session',
        target_id=session.id,
        detail=f'Force-ended session {session.id} (was {prev_status!r}). Reason: {reason}',
        module='Platform Ops', severity='critical',
        ip_address=request.remote_addr or '',
    ))
    db.session.commit()
    return jsonify({
        'ended': True,
        'session_id': session.id,
        'previous_status': prev_status,
        'status': 'ended',
        'reason': reason,
    }), 200
