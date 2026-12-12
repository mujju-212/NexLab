"""
AI Usage, Governance, Quotas, Features, and Security & Compliance Routes.
Dedicated endpoints for the Institution Admin Portal.
"""
import json
import csv
import io
import random
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, g, make_response
from sqlalchemy import func, or_, desc, cast, case, Date as SADate
from app.auth.utils import require_role
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import Department
from app.models.ai_usage import AIUsageLog, AIPolicy, _estimate_cost
from app.models.ai_governance import AIUserQuota, AIFeatureConfig, SecurityEvent, ComplianceSetting
from app.institution.audit import write_audit


def _int_arg(name, default, lo=None, hi=None):
    raw = request.args.get(name)
    if raw is None or raw == '':
        return default
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    if lo is not None:
        val = max(lo, val)
    if hi is not None:
        val = min(hi, val)
    return val


def init_ai_routes(bp: Blueprint):
    """Register all AI and Governance endpoints on the institution blueprint."""

    # ── 1. AI Overview ──────────────────────────────────────────────────────────
    @bp.route('/ai/overview', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_overview():
        """
        Complete metrics, trends, feature breakdowns, governance flags,
        top users, department distribution, and recent activity feed.
        """
        iid = g.institution_id
        days = _int_arg('days', 30, lo=1, hi=90)
        since = datetime.utcnow() - timedelta(days=days)
        prev_since = since - timedelta(days=days)

        # ── KPI 1: Calls, Tokens, Cost, Blocked
        total_calls = AIUsageLog.query.filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).count()

        prev_calls = AIUsageLog.query.filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= prev_since,
            AIUsageLog.created_at < since
        ).count()

        active_users_count = db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).scalar() or 0

        prev_active_users = db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= prev_since,
            AIUsageLog.created_at < since
        ).scalar() or 0

        tokens_sum = db.session.query(func.sum(AIUsageLog.total_tokens)).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).scalar() or 0

        cost_sum = db.session.query(func.sum(AIUsageLog.estimated_cost_usd)).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).scalar() or 0.0

        blocked_count = AIUsageLog.query.filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since,
            AIUsageLog.success == False
        ).count()

        display_calls = total_calls
        display_tokens = int(tokens_sum)
        display_cost = float(cost_sum)
        display_active = active_users_count
        display_blocked = blocked_count

        # ── Usage Trend (Last 30 days)
        log_date = func.date(AIUsageLog.created_at).label('log_date')
        trend_rows = db.session.query(
            log_date,
            func.count(AIUsageLog.id).label('calls'),
            func.count(func.distinct(AIUsageLog.user_id)).label('unique_users'),
            func.sum(AIUsageLog.total_tokens).label('tokens')
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).group_by(log_date).order_by(log_date).all()

        trend_map = {str(r.log_date): {'calls': int(r.calls), 'unique_users': int(r.unique_users), 'tokens': int(r.tokens or 0)} for r in trend_rows}

        trend_data = []
        cur = since
        end = datetime.utcnow()
        while cur <= end:
            d_str = cur.strftime('%Y-%m-%d')
            lbl = cur.strftime('%b %d')
            entry = trend_map.get(d_str, None)
            calls_v = entry['calls'] if entry else 0
            users_v = entry['unique_users'] if entry else 0
            trend_data.append({
                'date': d_str,
                'label': lbl,
                'calls': calls_v,
                'unique_users': users_v,
            })
            cur += timedelta(days=1)

        # ── Usage by Feature Donut (Genuine Database Counts)
        feature_rows = db.session.query(
            AIUsageLog.feature,
            func.count(AIUsageLog.id).label('calls')
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= since
        ).group_by(AIUsageLog.feature).all()

        palette = ['#7c3aed', '#3b82f6', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6', '#06b6d4', '#64748b']
        feature_breakdown = []
        f_total = sum(int(r.calls) for r in feature_rows) or 1
        for idx, r in enumerate(feature_rows):
            feat_name = (r.feature or 'general').replace('_', ' ').title()
            pct = round((int(r.calls) / f_total) * 100, 1)
            feature_breakdown.append({
                'feature': feat_name,
                'percent': pct,
                'calls': int(r.calls),
                'color': palette[idx % len(palette)]
            })


        # ── AI Governance Settings
        policy = AIPolicy.get_or_create(iid)
        comp_row = ComplianceSetting.query.filter_by(institution_id=iid).first()
        ret_rules = comp_row.get_retention() if comp_row else {}
        data_ret_enabled = bool(ret_rules.get('enabled', False)) if isinstance(ret_rules, dict) else False
        content_safety_enabled = bool(ret_rules.get('content_safety_filter', True)) if isinstance(ret_rules, dict) else True
        governance = {
            'ai_master_switch': policy.ai_enabled_global,
            'allow_students': policy.ai_enabled_students,
            'allow_instructors': policy.ai_enabled_instructors,
            'content_safety_filter': content_safety_enabled,
            'data_retention': data_ret_enabled,
        }

        # ── Top Users by AI Usage (Genuine Database Records Only)
        top_user_rows = (
            db.session.query(
                User.id,
                User.full_name,
                User.email,
                User.role,
                Department.name.label('department_name'),
                func.count(AIUsageLog.id).label('call_count'),
                func.sum(AIUsageLog.total_tokens).label('token_count'),
                func.sum(AIUsageLog.estimated_cost_usd).label('cost_count'),
                func.max(AIUsageLog.created_at).label('last_call')
            )
            .join(AIUsageLog, AIUsageLog.user_id == User.id)
            .outerjoin(Department, Department.id == User.department_id)
            .filter(AIUsageLog.institution_id == iid)
            .group_by(User.id, Department.name)
            .order_by(desc('call_count'))
            .limit(20)
            .all()
        )

        top_users = []
        for idx, u in enumerate(top_user_rows, 1):
            tkns = int(u.token_count or 0)
            t_str = f"{tkns // 1000}K" if tkns >= 1000 else str(tkns)
            last_dt = u.last_call or datetime.utcnow()
            diff_mins = int((datetime.utcnow() - last_dt).total_seconds() // 60)
            rel_time = f"{diff_mins} mins ago" if diff_mins < 60 else (f"{diff_mins // 60} hours ago" if diff_mins < 1440 else f"{diff_mins // 1440} days ago")

            top_users.append({
                'rank': idx,
                'id': u.id,
                'name': u.full_name,
                'email': u.email,
                'role': u.role.replace('_', ' ').capitalize() if u.role else 'Student',
                'department': u.department_name or 'General',
                'calls': int(u.call_count),
                'tokens': t_str,
                'tokens_raw': tkns,
                'est_cost': f"${float(u.cost_count or 0.0):.2f}",
                'last_used': rel_time,
            })

        # ── Quota Usage (synced with plan catalog + real per-user quotas)
        from app.models.institution import Institution
        from app.institution.quota import get_plan_spec
        inst_obj = Institution.query.get(iid)
        plan_spec = get_plan_spec(inst_obj.plan if inst_obj else 'free')
        inst_quota_total = policy.monthly_token_quota or int(plan_spec.get('ai_tokens_monthly') or 500000)
        quota_pct = min(100, round((display_tokens / max(inst_quota_total, 1)) * 100, 1))

        stud_stats = db.session.query(
            func.avg(AIUserQuota.current_month_tokens),
            func.avg(AIUserQuota.monthly_token_quota),
        ).join(User, User.id == AIUserQuota.user_id).filter(
            AIUserQuota.institution_id == iid, User.role == 'student'
        ).first()
        inst_stats = db.session.query(
            func.avg(AIUserQuota.current_month_tokens),
            func.avg(AIUserQuota.monthly_token_quota),
        ).join(User, User.id == AIUserQuota.user_id).filter(
            AIUserQuota.institution_id == iid, User.role == 'instructor'
        ).first()
        stud_avg_tokens = float(stud_stats[0] or 0) if stud_stats else 0.0
        stud_avg_limit = int(stud_stats[1] or (policy.per_student_daily_quota * 30 if policy.per_student_daily_quota else 50000)) if stud_stats else 50000
        inst_avg_tokens = float(inst_stats[0] or 0) if inst_stats else 0.0
        inst_avg_limit = int(inst_stats[1] or 200000) if inst_stats else 200000

        def _fmt_tok(n: int) -> str:
            if n >= 1_000_000:
                return f"{n / 1_000_000:.1f}M"
            if n >= 1_000:
                return f"{n // 1_000}K"
            return str(n)

        quota_usage = {
            'institution': {
                'used_formatted': _fmt_tok(int(display_tokens)),
                'limit_formatted': f"{_fmt_tok(int(inst_quota_total))} tokens",
                'percent': quota_pct,
            },
            'student_avg': {
                'used_formatted': f"Avg. {_fmt_tok(int(stud_avg_tokens))}",
                'limit_formatted': _fmt_tok(stud_avg_limit),
                'percent': min(100, round((stud_avg_tokens / max(stud_avg_limit, 1)) * 100, 1)),
            },
            'instructor_avg': {
                'used_formatted': f"Avg. {_fmt_tok(int(inst_avg_tokens))}",
                'limit_formatted': _fmt_tok(inst_avg_limit),
                'percent': min(100, round((inst_avg_tokens / max(inst_avg_limit, 1)) * 100, 1)),
            },
        }

        # ── Department Usage (Genuine DB Aggregation)
        dept_rows = db.session.query(
            Department.name,
            func.count(AIUsageLog.id).label('calls')
        ).join(User, User.department_id == Department.id)\
         .join(AIUsageLog, AIUsageLog.user_id == User.id)\
         .filter(AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since)\
         .group_by(Department.name)\
         .order_by(desc('calls'))\
         .all()

        dept_palette = ['#7c3aed', '#38bdf8', '#34d399', '#fbbf24', '#f472b6', '#cbd5e1']
        d_total = sum(int(r.calls) for r in dept_rows) or 1
        department_usage = []
        for idx, r in enumerate(dept_rows):
            pct = round((int(r.calls) / d_total) * 100, 1)
            department_usage.append({
                'name': r.name,
                'percent': pct,
                'color': dept_palette[idx % len(dept_palette)]
            })
        # Keep department_usage genuinely empty when there are zero AI calls

        # ── Recent Activity (Genuine AI Usage Logs)
        recent_logs = (
            db.session.query(AIUsageLog, User)
            .outerjoin(User, User.id == AIUsageLog.user_id)
            .filter(AIUsageLog.institution_id == iid)
            .order_by(AIUsageLog.created_at.desc())
            .limit(6)
            .all()
        )
        recent_activity = []
        for l, u in recent_logs:
            u_name = u.full_name if u else 'System User'
            diff_mins = int((datetime.utcnow() - l.created_at).total_seconds() // 60) if l.created_at else 0
            rel_time = f"{diff_mins} mins ago" if diff_mins < 60 else (f"{diff_mins // 60} hours ago" if diff_mins < 1440 else f"{diff_mins // 1440} days ago")
            act_type = 'flagged' if not l.success else ('code' if 'code' in (l.feature or '') else 'answer')
            color = '#ef4444' if not l.success else ('#3b82f6' if act_type == 'code' else '#10b981')
            feat_disp = (l.feature or 'interaction').replace('_', ' ').title()
            title = f"Content blocked ({feat_disp})" if not l.success else f"{feat_disp} executed"
            recent_activity.append({
                'id': str(l.id),
                'type': act_type,
                'title': title,
                'user': u_name,
                'time': rel_time,
                'color': color,
            })

        calls_delta = f"{round(((total_calls - prev_calls) / max(prev_calls, 1)) * 100, 1):+}% vs. last {days} days" if prev_calls else "Baseline period"
        token_str = f"{display_tokens // 1000}K" if display_tokens < 1000000 else f"{display_tokens / 1000000:.1f}M"

        return jsonify({
            'kpis': {
                'total_calls': {'value': f"{display_calls:,}", 'raw': display_calls, 'change': calls_delta},
                'active_users': {'value': str(display_active), 'raw': display_active, 'change': f"{display_active} active users"},
                'total_tokens': {'value': token_str, 'raw': display_tokens, 'change': 'Live telemetry'},
                'estimated_cost': {'value': f"₹{display_cost * 83.0:,.2f}", 'raw': round(display_cost * 83.0, 2), 'raw_usd': display_cost, 'change': 'Usage calculated'},
                'blocked_requests': {'value': str(display_blocked), 'raw': display_blocked, 'change': 'Safety enforced'},
            },
            'trend': trend_data,
            'feature_breakdown': feature_breakdown,
            'governance': governance,
            'top_users': top_users,
            'quota_usage': quota_usage,
            'department_usage': department_usage,
            'recent_activity': recent_activity,
        }), 200

    # ── 2. Governance Toggles ───────────────────────────────────────────────────
    @bp.route('/ai/governance', methods=['PATCH'])
    @require_role('institution_admin')
    def update_ai_governance():
        iid = g.institution_id
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'JSON object body required.'}), 400
        for _bk in ('ai_master_switch', 'allow_students', 'allow_instructors', 'content_safety_filter', 'data_retention'):
            if _bk in data and not isinstance(data[_bk], bool):
                return jsonify({'error': f'{_bk} must be a boolean.'}), 400
        policy = AIPolicy.get_or_create(iid, updated_by=g.user_id)

        if 'ai_master_switch' in data:
            policy.ai_enabled_global = data['ai_master_switch']
        if 'allow_students' in data:
            policy.ai_enabled_students = data['allow_students']
        if 'allow_instructors' in data:
            policy.ai_enabled_instructors = data['allow_instructors']

        comp_row = ComplianceSetting.query.filter_by(institution_id=iid).first()
        if 'data_retention' in data or 'content_safety_filter' in data:
            if not comp_row:
                comp_row = ComplianceSetting(institution_id=iid)
                db.session.add(comp_row)
            ret_rules = comp_row.get_retention() if comp_row else {}
            if not isinstance(ret_rules, dict):
                ret_rules = {}
            if 'data_retention' in data:
                ret_rules['enabled'] = bool(data['data_retention'])
            if 'content_safety_filter' in data:
                ret_rules['content_safety_filter'] = bool(data['content_safety_filter'])
            comp_row.retention_json = json.dumps(ret_rules)

        policy.updated_by = g.user_id
        policy.updated_at = datetime.utcnow()
        db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='update_ai_governance',
            target_type='ai_policy',
            target_id=iid,
            detail=f"Updated AI Governance policy flags: {data}",
            module='AI Governance',
            severity='medium',
        )
        db.session.commit()

        final_ret = (comp_row.get_retention() or {}) if comp_row else {}
        if not isinstance(final_ret, dict):
            final_ret = {}
        return jsonify({
            'message': 'AI Governance settings updated successfully.',
            'governance': {
                'ai_master_switch': policy.ai_enabled_global,
                'allow_students': policy.ai_enabled_students,
                'allow_instructors': policy.ai_enabled_instructors,
                'content_safety_filter': bool(final_ret.get('content_safety_filter', True)),
                'data_retention': bool(final_ret.get('enabled', False)),
            }
        }), 200

    # ── 3. User Usage List (Paginated & Filterable) ──────────────────────────────
    @bp.route('/ai/users', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_users():
        iid = g.institution_id
        role_filter = (request.args.get('role') or 'all').lower()
        q = (request.args.get('q') or '').strip().lower()
        page = _int_arg('page', 1, lo=1)
        per_page = _int_arg('per_page', 8, lo=1, hi=100)

        # Query all users with quotas and department info
        user_query = User.query.filter_by(institution_id=iid)
        if role_filter != 'all':
            if role_filter in ('students', 'student'):
                user_query = user_query.filter(User.role == 'student')
            elif role_filter in ('instructors', 'instructor'):
                user_query = user_query.filter(User.role == 'instructor')
            elif role_filter in ('tas', 'ta'):
                user_query = user_query.filter(User.role.in_(['instructor', 'ta']))
            elif role_filter in ('admins', 'admin', 'institution_admin'):
                user_query = user_query.filter(User.role == 'institution_admin')

        if q:
            user_query = user_query.filter(
                or_(
                    func.lower(User.full_name).contains(q),
                    func.lower(User.email).contains(q)
                )
            )

        total_users = user_query.count()
        users = user_query.offset((page - 1) * per_page).limit(per_page).all()

        # Batch-load quotas, departments, and per-user log stats (eliminates 4x N+1 queries)
        page_uids = [u.id for u in users]
        quotas_map = {
            q.user_id: q
            for q in (AIUserQuota.query.filter(AIUserQuota.institution_id == iid, AIUserQuota.user_id.in_(page_uids)).all() if page_uids else [])
        }
        dept_ids = list({u.department_id for u in users if u.department_id})
        depts_map = {
            d.id: d.name
            for d in (Department.query.filter(Department.id.in_(dept_ids)).all() if dept_ids else [])
        }
        log_stats_rows = (
            db.session.query(
                AIUsageLog.user_id,
                func.count(AIUsageLog.id).label('call_count'),
                func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('token_sum'),
                func.max(AIUsageLog.created_at).label('last_at'),
                func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0).label('cost_usd'),
            )
            .filter(AIUsageLog.institution_id == iid, AIUsageLog.user_id.in_(page_uids))
            .group_by(AIUsageLog.user_id)
            .all()
            if page_uids else []
        )
        log_stats_map = {
            r.user_id: (int(r.call_count or 0), int(r.token_sum or 0), r.last_at, float(r.cost_usd or 0.0))
            for r in log_stats_rows
        }

        now_utc = datetime.utcnow()
        user_items = []
        for idx, u in enumerate(users, start=(page - 1) * per_page + 1):
            quota = quotas_map.get(u.id)
            call_count, log_tokens, last_at, cost_val = log_stats_map.get(u.id, (0, 0, None, 0.0))
            used_tokens = max(int(quota.current_month_tokens or 0) if quota else 0, log_tokens)
            limit_tokens = quota.monthly_token_quota if quota else 50000
            pct = min(100, round((used_tokens / max(limit_tokens, 1)) * 100))
            dept_name = depts_map.get(u.department_id, 'General') if u.department_id else 'General'
            status = 'Blocked' if pct >= 100 else ('Warning' if pct >= 90 else 'Active')

            if last_at:
                diff_m = int((now_utc - last_at).total_seconds() // 60)
                rel_time = f"{diff_m} mins ago" if diff_m < 60 else (f"{diff_m // 60} hours ago" if diff_m < 1440 else f"{diff_m // 1440} days ago")
            else:
                rel_time = "Never"

            user_items.append({
                'index': idx,
                'id': u.id,
                'name': u.full_name,
                'email': u.email,
                'role': u.role.replace('_', ' ').title() if u.role else 'Student',
                'department': dept_name,
                'total_calls': call_count,
                'tokens_used': f"{used_tokens // 1000}K" if used_tokens >= 1000 else str(used_tokens),
                'tokens_used_raw': used_tokens,
                'est_cost': f"${cost_val:.2f}",
                'last_active': rel_time,
                'quota_percent': pct,
                'status': status,
            })

        tot_inst_users = User.query.filter_by(institution_id=iid).count()
        agg_all = db.session.query(
            func.count(func.distinct(AIUsageLog.user_id)).label('active_users'),
            func.count(AIUsageLog.id).label('total_calls'),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens_all'),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0).label('cost_all'),
        ).filter(AIUsageLog.institution_id == iid).first()

        active_inst_users = int(agg_all.active_users or 0) if agg_all else 0
        total_calls_all = int(agg_all.total_calls or 0) if agg_all else 0
        tokens_all = int(agg_all.tokens_all or 0) if agg_all else 0
        cost_all = float(agg_all.cost_all or 0.0) if agg_all else 0.0

        # Real Usage by Role breakdown (empty when 0 calls — never fabricated)
        role_rows = (
            db.session.query(User.role, func.count(AIUsageLog.id).label('calls'))
            .join(AIUsageLog, AIUsageLog.user_id == User.id)
            .filter(AIUsageLog.institution_id == iid)
            .group_by(User.role)
            .all()
        )
        role_colors = {'student': '#7c3aed', 'instructor': '#2563eb', 'ta': '#10b981', 'institution_admin': '#f59e0b'}
        role_labels = {'student': 'Students', 'instructor': 'Instructors', 'ta': 'TAs', 'institution_admin': 'Admins'}
        role_total_calls = sum(int(r.calls or 0) for r in role_rows)
        role_breakdown = [
            {
                'role': role_labels.get(r.role, (r.role or 'User').replace('_', ' ').title()),
                'calls': int(r.calls or 0),
                'percent': round((int(r.calls or 0) / role_total_calls) * 100, 1) if role_total_calls > 0 else 0,
                'color': role_colors.get(r.role, '#94a3b8'),
            }
            for r in role_rows
            if int(r.calls or 0) > 0
        ]

        total_pages = max(1, (total_users + per_page - 1) // per_page)
        return jsonify({
            'kpis': {
                'total_users': tot_inst_users,
                'active_users': active_inst_users,
                'total_api_calls': f"{total_calls_all:,}",
                'total_calls_raw': total_calls_all,
                'total_tokens_used': f"{tokens_all // 1000}K" if tokens_all < 1000000 else f"{tokens_all / 1000000:.1f}M",
                'estimated_cost': f"₹{cost_all * 83.0:,.2f}",
            },
            'role_breakdown': role_breakdown,
            'users': user_items,
            'total': total_users,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total_users,
                'total_pages': total_pages,
            },
        }), 200

    # ── 4. Quotas Management ────────────────────────────────────────────────────
    @bp.route('/ai/quotas', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_quotas():
        iid = g.institution_id
        policy = AIPolicy.get_or_create(iid)

        from app.models.institution import Institution
        from app.institution.quota import get_plan_spec
        _inst = Institution.query.get(iid)
        inst_quota = policy.monthly_token_quota or int(get_plan_spec(_inst.plan if _inst else 'free').get('ai_tokens_monthly') or 500000)
        total_allocated = db.session.query(func.sum(AIUserQuota.monthly_token_quota)).filter_by(institution_id=iid).scalar() or 0
        remaining_quota = max(0, inst_quota - total_allocated)
        alloc_pct = min(100, round((total_allocated / max(inst_quota, 1)) * 100, 1))
        remain_pct = max(0, round(100 - alloc_pct, 1))

        # Genuine quota distribution by role
        role_quotas = db.session.query(
            User.role,
            func.sum(AIUserQuota.current_month_tokens).label('tokens')
        ).join(AIUserQuota, AIUserQuota.user_id == User.id)\
         .filter(AIUserQuota.institution_id == iid)\
         .group_by(User.role)\
         .all()
        role_total = sum(int(r.tokens or 0) for r in role_quotas) or 1
        role_colors = {'student': '#7c3aed', 'instructor': '#38bdf8', 'ta': '#10b981', 'institution_admin': '#f59e0b'}
        distribution = []
        for r in role_quotas:
            r_name = (r.role or 'student').replace('_', ' ').title()
            tkns = int(r.tokens or 0)
            if tkns <= 0:
                continue
            pct = round((tkns / role_total) * 100, 1)
            amt_str = f"{tkns // 1000}K" if tkns < 1000000 else f"{tkns / 1000000:.2f}M"
            distribution.append({
                'role': r_name,
                'percent': pct,
                'amount': amt_str,
                'tokens': tkns,
                'color': role_colors.get(r.role, '#94a3b8')
            })

        # Quota usage timeline from genuine log token counts (single grouped query, exact 30-day window)
        now = datetime.utcnow()
        month_start = now - timedelta(days=30)
        quota_daily_rows = db.session.query(
            func.date(AIUsageLog.created_at).label('log_day'),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens'),
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= month_start,
            AIUsageLog.created_at <= now,
        ).group_by(func.date(AIUsageLog.created_at)).all()
        quota_daily_map = {str(r.log_day)[:10]: int(r.tokens or 0) for r in quota_daily_rows if r.log_day is not None}

        bucket_offsets = list(range(30, -1, -5))
        bucket_count = max(1, len(bucket_offsets))
        trend = []
        for i in bucket_offsets:
            d = now - timedelta(days=i)
            d_start = d - timedelta(days=5)
            used_in_window = 0
            cur_d = d_start.date()
            end_d = d.date()
            while cur_d <= end_d:
                used_in_window += quota_daily_map.get(cur_d.isoformat(), 0)
                cur_d += timedelta(days=1)
            trend.append({
                'label': d.strftime('%b %d'),
                'used_tokens': int(used_in_window),
                'allocated_tokens': inst_quota // bucket_count,
            })

        # User quota items (paginated, batch-loaded departments)
        try:
            page = max(1, int(request.args.get('page', 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            per_page = max(1, min(200, int(request.args.get('per_page', 100))))
        except (TypeError, ValueError):
            per_page = 100

        base_quotas_q = (
            db.session.query(AIUserQuota, User)
            .join(User, User.id == AIUserQuota.user_id)
            .filter(AIUserQuota.institution_id == iid)
            .order_by(desc(AIUserQuota.current_month_tokens))
        )
        total_quotas = base_quotas_q.count()
        quotas_query = base_quotas_q.offset((page - 1) * per_page).limit(per_page).all()

        dept_ids = list({u.department_id for _, u in quotas_query if u.department_id})
        dept_map = {
            d.id: d.name for d in Department.query.filter(Department.id.in_(dept_ids)).all()
        } if dept_ids else {}

        user_quotas = []
        for idx, (q, u) in enumerate(quotas_query, start=(page - 1) * per_page + 1):
            pct = q.to_dict()['usage_percent']
            dept = dept_map.get(u.department_id, 'General') if u.department_id else 'General'

            user_quotas.append({
                'index': idx,
                'id': q.id,
                'user_id': u.id,
                'name': u.full_name,
                'email': u.email,
                'role': u.role.replace('_', ' ').capitalize() if u.role else 'Student',
                'department': dept,
                'current_usage': f"{q.current_month_tokens // 1000}K" if q.current_month_tokens >= 1000 else str(q.current_month_tokens),
                'current_usage_raw': q.current_month_tokens,
                'allocated_quota': f"{q.monthly_token_quota // 1000}K" if q.monthly_token_quota >= 1000 else str(q.monthly_token_quota),
                'allocated_quota_raw': q.monthly_token_quota,
                'remaining': f"{max(0, q.monthly_token_quota - q.current_month_tokens) // 1000}K",
                'usage_percent': pct,
                'reset_date': q.reset_date or datetime.utcnow().strftime('01 %b %Y'),
                'status': 'Blocked' if pct >= 100 else ('Warning' if pct >= 90 else 'Active'),
            })

        allocated_users_cnt = AIUserQuota.query.filter_by(institution_id=iid).count()
        total_active_users = db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= month_start,
        ).scalar() or 0
        total_pages = max(1, (total_quotas + per_page - 1) // per_page)

        return jsonify({
            'kpis': {
                'institution_quota': {'value': f"{inst_quota:,}", 'raw': inst_quota, 'sub': 'Total monthly token quota'},
                'total_allocated': {'value': f"{total_allocated:,}", 'raw': total_allocated, 'sub': f"{alloc_pct}% of total quota", 'percent': alloc_pct},
                'remaining_quota': {'value': f"{remaining_quota:,}", 'raw': remaining_quota, 'sub': f"{remain_pct}% unallocated", 'percent': remain_pct},
                'active_users': {'value': str(total_active_users), 'sub': f"{allocated_users_cnt} with quota allocated"},
            },
            'distribution': distribution,
            'trend': trend,
            'user_quotas': user_quotas,
            'total': total_quotas,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total_quotas,
                'total_pages': total_pages,
            },
        }), 200

    @bp.route('/ai/users/<user_id>/quota', methods=['PATCH'])
    @require_role('institution_admin')
    def update_user_quota(user_id):
        iid = g.institution_id
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400
        quota_val = data.get('monthly_token_quota')

        if quota_val is None:
            return jsonify({'error': 'monthly_token_quota is required.'}), 400

        if isinstance(quota_val, bool):
            return jsonify({'error': 'monthly_token_quota must be an integer.'}), 400
        try:
            quota_val = int(quota_val)
        except (ValueError, TypeError):
            return jsonify({'error': 'monthly_token_quota must be an integer.'}), 400
        if quota_val < 0 or quota_val > 100_000_000:
            return jsonify({'error': 'monthly_token_quota must be between 0 and 100000000.'}), 400

        target_user = User.query.filter_by(id=user_id, institution_id=iid).first()
        if not target_user:
            return jsonify({'error': 'User not found in this institution.'}), 404

        uq = AIUserQuota.query.filter_by(institution_id=iid, user_id=user_id).first()
        if not uq:
            uq = AIUserQuota(
                institution_id=iid,
                user_id=user_id,
                monthly_token_quota=quota_val,
                current_month_tokens=0,
                status='blocked' if quota_val == 0 else 'active',
            )
            db.session.add(uq)
        else:
            uq.monthly_token_quota = quota_val
            used = uq.current_month_tokens or 0
            pct = (used / quota_val * 100.0) if (quota_val is not None and quota_val > 0) else 100.0
            uq.status = 'blocked' if pct >= 100 else ('warning' if pct >= 90 else 'active')

        db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='update_user_quota',
            target_type='ai_user_quota',
            target_id=user_id,
            detail=f"Updated token quota to {quota_val:,} for user {user_id}",
            module='Quota Management',
            severity='low',
        )
        db.session.commit()

        q_dict = uq.to_dict()
        if uq.monthly_token_quota is not None and uq.monthly_token_quota == 0:
            q_dict['remaining_tokens'] = 0
            q_dict['usage_percent'] = 100
            q_dict['status'] = 'blocked'
        return jsonify({'message': f'Quota updated to {quota_val:,} tokens successfully.', 'quota': q_dict}), 200

    @bp.route('/ai/users/<user_id>/reset-quota', methods=['POST'])
    @require_role('institution_admin')
    def reset_user_quota(user_id):
        iid = g.institution_id
        target_user = User.query.filter_by(id=user_id, institution_id=iid).first()
        if not target_user:
            return jsonify({'error': 'User not found in this institution.'}), 404
        uq = AIUserQuota.query.filter_by(institution_id=iid, user_id=user_id).first()
        if uq:
            uq.current_month_tokens = 0
            uq.status = 'blocked' if (uq.monthly_token_quota is not None and uq.monthly_token_quota == 0) else 'active'
            db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='reset_user_quota',
            target_type='ai_user_quota',
            target_id=user_id,
            detail=f"Reset token consumption for user {user_id}",
            module='Quota Management',
            severity='medium',
        )
        db.session.commit()

        return jsonify({'message': 'User quota usage successfully reset to 0.'}), 200

    @bp.route('/ai/users/bulk-quota', methods=['POST'])
    @require_role('institution_admin')
    def bulk_update_quotas():
        iid = g.institution_id
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400
        role = data.get('role')
        _raw_qv = data.get('monthly_token_quota', 100000)
        if isinstance(_raw_qv, bool):
            return jsonify({'error': 'monthly_token_quota must be an integer.'}), 400
        try:
            quota_val = int(_raw_qv)
        except (ValueError, TypeError):
            return jsonify({'error': 'monthly_token_quota must be an integer.'}), 400
        if quota_val < 0 or quota_val > 100_000_000:
            return jsonify({'error': 'monthly_token_quota must be between 0 and 100000000.'}), 400
        if role is not None and role not in ('all', 'student', 'instructor', 'institution_admin'):
            return jsonify({'error': 'Invalid role filter.'}), 400

        users_q = User.query.filter_by(institution_id=iid)
        if role and role != 'all':
            users_q = users_q.filter_by(role=role)
        users = users_q.with_entities(User.id).all()
        user_ids = [u.id for u in users]

        existing_map = {
            row.user_id: row
            for row in AIUserQuota.query.filter(
                AIUserQuota.institution_id == iid,
                AIUserQuota.user_id.in_(user_ids),
            ).all()
        } if user_ids else {}

        count = 0
        for uid in user_ids:
            uq = existing_map.get(uid)
            if not uq:
                uq = AIUserQuota(
                    institution_id=iid,
                    user_id=uid,
                    monthly_token_quota=quota_val,
                    current_month_tokens=0,
                    status='blocked' if quota_val == 0 else 'active',
                )
                db.session.add(uq)
            else:
                uq.monthly_token_quota = quota_val
                used = uq.current_month_tokens or 0
                pct = (used / quota_val * 100.0) if (quota_val is not None and quota_val > 0) else 100.0
                uq.status = 'blocked' if pct >= 100 else ('warning' if pct >= 90 else 'active')
            count += 1

        db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='bulk_update_quota',
            target_type='ai_user_quota',
            target_id=iid,
            detail=f"Bulk updated quota to {quota_val:,} tokens for {count} users (role: {role})",
            module='Quota Management',
            severity='medium',
        )
        db.session.commit()

        return jsonify({'message': f'Updated quotas for {count} users successfully.'}), 200

    # ── 5. Feature Controls ─────────────────────────────────────────────────────
    # Default AI feature catalog seeded on first load so the Features tab shows
    # the platform's real capabilities instead of an empty state. Models are the
    # production Groq pool entries (see ai_usage.PRICE_MAP).
    DEFAULT_AI_FEATURES = [
        {'feature_id': 'hint',           'name': 'AI Hints',           'category': 'Learning Support',  'description': 'Multi-level hints inside live labs.',                'default_model': 'llama-3.1-8b-instant',     'rate_limit_per_hour': 120, 'available_roles': '["Student"]'},
        {'feature_id': 'chat',           'name': 'AI Chat Assistant',  'category': 'Learning Support',  'description': 'General lab Q&A assistant for students.',            'default_model': 'llama-3.3-70b-versatile',  'rate_limit_per_hour': 60,  'available_roles': '["Student", "Instructor"]'},
        {'feature_id': 'code_assist',    'name': 'Code Assist',        'category': 'Learning Support',  'description': 'Code explanation and error help.',                   'default_model': 'llama-3.3-70b-versatile',  'rate_limit_per_hour': 80,  'available_roles': '["Student"]'},
        {'feature_id': 'viva_generate',  'name': 'Viva Generation',    'category': 'Assessment',        'description': 'Auto-generate viva question sets per experiment.',   'default_model': 'llama-3.3-70b-versatile',  'rate_limit_per_hour': 40,  'available_roles': '["Instructor"]'},
        {'feature_id': 'viva_evaluate',  'name': 'Viva Evaluation',    'category': 'Assessment',        'description': 'AI scoring of student viva answers.',                'default_model': 'openai/gpt-oss-120b',      'rate_limit_per_hour': 60,  'available_roles': '["Instructor"]'},
        {'feature_id': 'agent',          'name': 'Agent Mode',         'category': 'Productivity',      'description': 'Agentic multi-tool harness for admins/instructors.', 'default_model': 'openai/gpt-oss-120b',      'rate_limit_per_hour': 30,  'available_roles': '["Instructor", "TA", "Institution Admin"]'},
    ]

    @bp.route('/ai/features', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_features():
        iid = g.institution_id
        features = AIFeatureConfig.query.filter_by(institution_id=iid).order_by(AIFeatureConfig.created_at).all()

        if not features:
            for spec in DEFAULT_AI_FEATURES:
                db.session.add(AIFeatureConfig(institution_id=iid, **spec))
            db.session.commit()
            features = AIFeatureConfig.query.filter_by(institution_id=iid).order_by(AIFeatureConfig.created_at).all()

        total = len(features)
        enabled_count = sum(1 for f in features if f.enabled)
        disabled_count = total - enabled_count
        distinct_roles = set()
        for f in features:
            for r in (f.get_roles() or []):
                distinct_roles.add(str(r).strip())

        since_30 = datetime.utcnow() - timedelta(days=30)
        feat_stats_rows = (
            db.session.query(
                func.lower(AIUsageLog.feature).label('feat'),
                func.count(AIUsageLog.id).label('calls'),
                func.avg(AIUsageLog.latency_ms).label('avg_latency'),
                func.sum(case((AIUsageLog.success == False, 1), else_=0)).label('errors'),  # noqa: E712
            )
            .filter(AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since_30)
            .group_by(func.lower(AIUsageLog.feature))
            .all()
        )
        feat_stats_map = {
            r.feat: {
                'calls_30d': int(r.calls or 0),
                'avg_latency_ms': int(round(float(r.avg_latency or 0))) if r.avg_latency is not None else 0,
                'error_rate_pct': round((int(r.errors or 0) / max(int(r.calls or 0), 1)) * 100, 1),
            }
            for r in feat_stats_rows
        }
        enriched_features = []
        for f in features:
            fd = f.to_dict()
            st = feat_stats_map.get((f.feature_id or '').lower(), {'calls_30d': 0, 'avg_latency_ms': 0, 'error_rate_pct': 0.0})
            fd['usage_stats'] = st
            enriched_features.append(fd)

        return jsonify({
            'kpis': {
                'total_features': total,
                'enabled_features': enabled_count,
                'disabled_features': disabled_count,
                'role_configurations': len(distinct_roles) or 3,
            },
            'features': enriched_features,
        }), 200

    @bp.route('/ai/features/<feature_id>', methods=['PATCH'])
    @require_role('institution_admin')
    def update_ai_feature(feature_id):
        iid = g.institution_id
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400
        feat = AIFeatureConfig.query.filter_by(institution_id=iid, feature_id=feature_id).first()

        if not feat:
            return jsonify({'error': f'Feature {feature_id} not found.'}), 404

        if 'enabled' in data:
            if not isinstance(data['enabled'], bool):
                return jsonify({'error': 'enabled must be a boolean.'}), 400
            feat.enabled = data['enabled']
        if 'available_roles' in data:
            if not isinstance(data['available_roles'], list) or not all(isinstance(r, str) for r in data['available_roles']):
                return jsonify({'error': 'available_roles must be a list of strings.'}), 400
            feat.available_roles = json.dumps(data['available_roles'])
        if 'default_model' in data:
            if not isinstance(data['default_model'], str) or not data['default_model'].strip():
                return jsonify({'error': 'default_model must be a non-empty string.'}), 400
            model_val = data['default_model'].strip()
            from app.models.ai_usage import PRICE_MAP
            if model_val not in PRICE_MAP:
                return jsonify({'error': f'Unsupported model: {model_val}. Allowed models: {", ".join(sorted(PRICE_MAP.keys()))}'}), 400
            feat.default_model = model_val
        if 'rate_limit_per_hour' in data:
            raw_rl = data['rate_limit_per_hour']
            if isinstance(raw_rl, bool):
                return jsonify({'error': 'rate_limit_per_hour must be a non-negative integer.'}), 400
            try:
                rl_val = int(raw_rl)
            except (TypeError, ValueError):
                return jsonify({'error': 'rate_limit_per_hour must be a non-negative integer.'}), 400
            if rl_val < 0 or rl_val > 100000:
                return jsonify({'error': 'rate_limit_per_hour must be between 0 and 100000.'}), 400
            feat.rate_limit_per_hour = rl_val

        feat.updated_at = datetime.utcnow()
        # Keep AIPolicy.features_enabled in sync with granular AIFeatureConfig
        policy = AIPolicy.get_or_create(iid, updated_by=g.user_id)
        if policy:
            flags = dict(policy.feature_flags())
            flags[feature_id] = bool(feat.enabled)
            policy.features_enabled = json.dumps(flags)
        db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='update_ai_feature',
            target_type='ai_feature_config',
            target_id=feature_id,
            detail=f"Updated AI feature {feat.name}: enabled={feat.enabled}, model={feat.default_model}",
            module='Feature Controls',
            severity='low',
        )
        db.session.commit()

        return jsonify({'message': f'Feature {feat.name} configuration updated.', 'feature': feat.to_dict()}), 200

    # ── 6. Security & Compliance ────────────────────────────────────────────────
    @bp.route('/ai/security', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_security():
        iid = g.institution_id
        comp = ComplianceSetting.query.filter_by(institution_id=iid).first()
        if not comp:
            comp = ComplianceSetting(institution_id=iid)
            db.session.add(comp)
            db.session.commit()

        # Security events list
        events = SecurityEvent.query.filter_by(institution_id=iid).order_by(SecurityEvent.created_at.desc()).limit(20).all()

        # Security events 30-day timeline (single query instead of 21 sequential COUNTs)
        now = datetime.utcnow()
        window_start = now - timedelta(days=35)
        sec_rows = (
            db.session.query(SecurityEvent.event_type, SecurityEvent.created_at)
            .filter(SecurityEvent.institution_id == iid, SecurityEvent.created_at >= window_start)
            .all()
        )
        trend = []
        for i in range(30, -1, -5):
            d = now - timedelta(days=i)
            d_start = d - timedelta(days=5)
            succ_c = sum(1 for r in sec_rows if r.created_at and d_start <= r.created_at <= d and r.event_type in ('login_success', 'auth_success'))
            fail_c = sum(1 for r in sec_rows if r.created_at and d_start <= r.created_at <= d and r.event_type in ('login_failure', 'auth_failure'))
            viol_c = sum(1 for r in sec_rows if r.created_at and d_start <= r.created_at <= d and r.event_type in ('policy_violation', 'blocked_prompt'))
            trend.append({
                'label': d.strftime('%b %d'),
                'successful_logins': succ_c,
                'failed_logins': fail_c,
                'policy_violations': viol_c,
            })

        active_users_cnt = User.query.filter_by(institution_id=iid, is_active=True).count()
        alerts_cnt = SecurityEvent.query.filter(
            SecurityEvent.institution_id == iid,
            SecurityEvent.severity.in_(['high', 'critical']),
            SecurityEvent.created_at >= (datetime.utcnow() - timedelta(days=30)),
        ).count()
        elevated_cnt = User.query.filter(User.institution_id == iid, User.role.in_(['instructor', 'institution_admin'])).count()
        admin_mfa_enabled = User.query.filter(
            User.institution_id == iid,
            User.role == 'institution_admin',
            User.is_active == True,  # noqa: E712
            User.two_factor_enabled == True,  # noqa: E712
        ).count() > 0

        # Login locations — real aggregation from user profiles (no fabrication;
        # empty when no user has a location set).
        from collections import Counter

        from sqlalchemy import func as sa_func

        loc_rows = db.session.query(User.location, sa_func.count(User.id)).filter(
            User.institution_id == iid, User.is_active == True,  # noqa: E712
            User.location.isnot(None), User.location != '',
        ).group_by(User.location).all()
        loc_counter = Counter({str(loc).strip(): cnt for loc, cnt in loc_rows})
        total_loc = sum(loc_counter.values()) or 1
        palette = ['#7c3aed', '#8b5cf6', '#a78bfa', '#c4b5fd']
        locations = [
            {'country': loc, 'percent': round(cnt * 100.0 / total_loc), 'users': cnt,
             'color': palette[i % len(palette)]}
            for i, (loc, cnt) in enumerate(loc_counter.most_common(4))
        ]

        # Honest security score factoring in real admin MFA adoption & high/critical alerts
        base_score = 100 - (0 if admin_mfa_enabled else 25) - (alerts_cnt * 5)
        score_val = max(40, min(100, base_score))
        score_note = 'MFA enabled' if admin_mfa_enabled else 'Enable admin 2FA to raise score'
        has_assessment = bool(comp.last_assessed and str(comp.last_assessed).strip() and str(comp.last_assessed).strip() != '01 Oct 2026')
        compliance_raw = (comp.compliance_status or 'unassessed').replace('_', ' ').title() if has_assessment else 'Unassessed'
        last_assessed = comp.last_assessed if has_assessment else 'Not yet assessed'

        return jsonify({
            'kpis': {
                'security_score': {'value': f"{score_val}/100", 'change': score_note},
                'active_users': {'value': str(active_users_cnt), 'sub': f"{elevated_cnt} with elevated access"},
                'security_alerts': {'value': str(alerts_cnt), 'sub': 'Security incidents recorded'},
                'compliance_status': {'value': compliance_raw, 'sub': f"Last assessed: {last_assessed}" if has_assessment else 'Not yet assessed'},
            },
            'trend': trend,
            'locations': locations,
            'recent_events': [e.to_dict() for e in events],
            'compliance_frameworks': comp.get_frameworks(),
            'data_retention': comp.get_retention(),
        }), 200

    @bp.route('/ai/security/retention', methods=['PATCH'])
    @require_role('institution_admin')
    def update_security_retention():
        iid = g.institution_id
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or len(data) > 50:
            return jsonify({'error': 'Retention policy must be a JSON object.'}), 400
        if len(json.dumps(data)) > 16384:
            return jsonify({'error': 'Retention policy payload too large.'}), 400
        comp = ComplianceSetting.query.filter_by(institution_id=iid).first()
        if not comp:
            comp = ComplianceSetting(institution_id=iid)
            db.session.add(comp)

        comp.retention_json = json.dumps(data)
        db.session.commit()

        write_audit(
            actor_id=g.user_id,
            institution_id=iid,
            action='update_retention_policy',
            target_type='compliance_setting',
            target_id=iid,
            detail="Updated data retention thresholds.",
            module='Security & Compliance',
            severity='medium',
        )
        db.session.commit()

        return jsonify({'message': 'Retention policies updated successfully.', 'retention_rules': comp.get_retention()}), 200

    # ── 7. Detailed Logs ────────────────────────────────────────────────────────
    @bp.route('/ai/logs', methods=['GET'])
    @require_role('institution_admin')
    def get_ai_logs():
        iid = g.institution_id
        feature = request.args.get('feature')
        status_filter = request.args.get('status')
        event_type_filter = request.args.get('event_type')
        user_filter = request.args.get('user_id')
        q = (request.args.get('q') or '').strip().lower()
        page = _int_arg('page', 1, lo=1)
        per_page = _int_arg('per_page', 10, lo=1, hi=100)

        query = AIUsageLog.query.filter_by(institution_id=iid)
        if feature and feature != 'all':
            feat_alias = {
                'chat assistant': 'chat',
                'ai chat assistant': 'chat',
                'code help': 'code_assist',
                'code assist': 'code_assist',
                'ai hints': 'hint',
                'hints': 'hint',
                'viva question': 'viva_generate',
                'viva generation': 'viva_generate',
                'viva evaluation': 'viva_evaluate',
                'agent mode': 'agent',
            }
            norm_feat = feat_alias.get(feature.strip().lower(), feature.strip().lower())
            query = query.filter(func.lower(AIUsageLog.feature) == norm_feat)
        if status_filter and status_filter != 'all':
            if status_filter.lower() == 'success':
                query = query.filter_by(success=True)
            elif status_filter.lower() in ['blocked', 'failed']:
                query = query.filter_by(success=False)
        if user_filter and user_filter != 'all':
            uf_low = user_filter.strip().lower()
            role_map = {'students': 'student', 'student': 'student', 'instructors': 'instructor', 'instructor': 'instructor', 'admins': 'institution_admin', 'admin': 'institution_admin'}
            if uf_low in role_map:
                target_role = role_map[uf_low]
                role_uids_subq = db.session.query(User.id).filter_by(institution_id=iid, role=target_role)
                query = query.filter(or_(func.lower(AIUsageLog.role) == target_role, AIUsageLog.user_id.in_(role_uids_subq)))
            else:
                query = query.filter_by(user_id=user_filter)
        if event_type_filter and event_type_filter != 'all':
            et_low = event_type_filter.lower()
            if et_low in ('ai request', 'request', 'success'):
                query = query.filter_by(success=True)
            elif et_low in ('error', 'blocked', 'failed'):
                query = query.filter_by(success=False)
        if q:
            pat = f'%{q}%'
            matched_uids_subq = db.session.query(User.id).filter(
                User.institution_id == iid,
                or_(User.full_name.ilike(pat), User.email.ilike(pat))
            )
            search_conds = [
                AIUsageLog.feature.ilike(pat),
                AIUsageLog.model.ilike(pat),
                AIUsageLog.role.ilike(pat),
                AIUsageLog.user_id.in_(matched_uids_subq),
            ]
            query = query.filter(or_(*search_conds))

        total_db_logs = query.count()
        logs_db = query.order_by(AIUsageLog.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()

        log_uids = list({l.user_id for l in logs_db if l.user_id})
        users_map = {u.id: u for u in User.query.filter(User.id.in_(log_uids)).all()} if log_uids else {}

        # Genuine database logs only (no mock prompt/response or hardcoded IP/location)
        combined_logs = []
        for l in logs_db:
            u = users_map.get(l.user_id)
            u_name = u.full_name if u else 'System User'
            u_email = u.email if u else '-'
            feat_name = (l.feature or 'general').replace('_', ' ').title()
            err_msg = getattr(l, 'error_message', None)

            combined_logs.append({
                'id': l.id,
                'request_id': f"req_{l.id.replace('-', '')[:16]}",
                'timestamp': l.created_at.strftime('%d %b %Y, %H:%M:%S') if l.created_at else '',
                'user_name': u_name,
                'user_email': u_email,
                'role': (l.role or 'student').replace('_', ' ').capitalize(),
                'event_type': 'AI Request' if l.success else 'Error',
                'feature': feat_name,
                'model': l.model or 'Unknown',
                'tokens': l.total_tokens or 0,
                'input_tokens': l.prompt_tokens or 0,
                'output_tokens': l.completion_tokens or 0,
                'status': 'Success' if l.success else 'Blocked',
                'response_time': f"{(l.latency_ms or 0) / 1000:.2f}s" if l.latency_ms is not None else '—',
                'ip_address': None,
                'location': None,
                'prompt': None,
                'response': err_msg if (not l.success and err_msg) else None,
            })

        # ── 30-Day Activity Trend (Genuine DB Group By)
        log_day = func.date(AIUsageLog.created_at).label('log_day')
        trend_stats = db.session.query(
            log_day,
            func.count(AIUsageLog.id).label('tot'),
            func.sum(case((AIUsageLog.success == True, 1), else_=0)).label('succ'),
            func.avg(AIUsageLog.latency_ms).label('avg_lat')
        ).filter(
            AIUsageLog.institution_id == iid,
            AIUsageLog.created_at >= datetime.utcnow() - timedelta(days=30)
        ).group_by(log_day).all()
        stat_map = {str(r.log_day): r for r in trend_stats}

        trend_days = []
        now = datetime.utcnow()
        for i in range(29, -1, -1):
            day_dt = now - timedelta(days=i)
            d_str = day_dt.strftime('%Y-%m-%d')
            lbl = day_dt.strftime('%b %d')
            r = stat_map.get(d_str)
            tot = int(r.tot) if r else 0
            succ = int(r.succ or 0) if r else 0
            fail = tot - succ
            avg_rt = round((float(r.avg_lat) / 1000), 1) if (r and r.avg_lat is not None) else None
            trend_days.append({
                'date': d_str,
                'label': lbl,
                'total_requests': tot,
                'successful': succ,
                'failed': fail,
                'avg_response_time': avg_rt,
            })

        # Event type distribution from actual logs
        total_inst_logs = AIUsageLog.query.filter_by(institution_id=iid).count()
        succ_logs = AIUsageLog.query.filter_by(institution_id=iid, success=True).count()
        fail_logs = total_inst_logs - succ_logs
        event_types = [
            {'name': 'AI Request', 'percent': round((succ_logs / max(total_inst_logs, 1)) * 100, 1), 'color': '#7c3aed'},
            {'name': 'Blocked/Error', 'percent': round((fail_logs / max(total_inst_logs, 1)) * 100, 1), 'color': '#ef4444'},
        ]

        unique_users_all = db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(AIUsageLog.institution_id == iid).scalar() or 0
        tokens_sum_all = db.session.query(func.sum(AIUsageLog.total_tokens)).filter(AIUsageLog.institution_id == iid).scalar() or 0
        token_disp = f"{tokens_sum_all // 1000}K" if tokens_sum_all < 1000000 else f"{tokens_sum_all / 1000000:.1f}M"
        total_pages = max(1, (total_db_logs + per_page - 1) // per_page)

        return jsonify({
            'kpis': {
                'total_logs': {'value': f"{total_db_logs:,}", 'raw': total_db_logs, 'change': f"{total_db_logs} logged records"},
                'unique_users': {'value': str(unique_users_all), 'raw': unique_users_all, 'change': 'Campus users'},
                'total_tokens': {'value': token_disp, 'raw': tokens_sum_all, 'change': 'Tokens utilized'},
                'failed_requests': {'value': str(fail_logs), 'raw': fail_logs, 'change': 'Safety enforced'},
            },
            'activity_trend': trend_days,
            'event_type_breakdown': event_types,
            'logs': combined_logs,
            'total': total_db_logs,
            'page': page,
            'per_page': per_page,
            'total_pages': total_pages,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total_db_logs,
                'total_pages': total_pages,
            },
        }), 200

    # ── 8. Export Usage Report (Scoped by export_type & active filters) ─────────
    @bp.route('/ai/export', methods=['GET'])
    @require_role('institution_admin')
    def export_ai_report():
        iid = g.institution_id
        export_type = (request.args.get('export_type') or 'all').strip().lower()
        if export_type not in ('all', 'summary', 'usage_logs', 'policies', 'audit_logs'):
            export_type = 'all'
        days = _int_arg('days', 30, lo=1, hi=365)
        since = datetime.utcnow() - timedelta(days=days)
        feature = (request.args.get('feature') or '').strip()
        status_filter = (request.args.get('status') or '').strip().lower()
        event_type_filter = (request.args.get('event_type') or '').strip().lower()
        user_filter = (request.args.get('user_id') or '').strip()
        role_filter = (request.args.get('role') or '').strip().lower()
        q = (request.args.get('q') or '').strip().lower()

        output = io.StringIO()
        writer = csv.writer(output)

        def _csv_safe(v):
            s = '' if v is None else str(v)
            return ("'" + s) if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s

        if export_type == 'summary':
            writer.writerow(['Date', 'Total Calls', 'Successful', 'Blocked', 'Unique Users', 'Total Tokens', 'Estimated Cost USD'])
            log_day = func.date(AIUsageLog.created_at).label('log_day')
            rows = (
                db.session.query(
                    log_day,
                    func.count(AIUsageLog.id).label('calls'),
                    func.sum(case((AIUsageLog.success == True, 1), else_=0)).label('succ'),
                    func.count(func.distinct(AIUsageLog.user_id)).label('users'),
                    func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens'),
                    func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0).label('cost'),
                )
                .filter(AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since)
                .group_by(log_day)
                .order_by(log_day.desc())
                .all()
            )
            for r in rows:
                calls = int(r.calls or 0)
                succ = int(r.succ or 0)
                writer.writerow([
                    _csv_safe(str(r.log_day)),
                    calls,
                    succ,
                    calls - succ,
                    int(r.users or 0),
                    int(r.tokens or 0),
                    round(float(r.cost or 0.0), 4),
                ])

        elif export_type == 'policies':
            writer.writerow(['User ID', 'Full Name', 'Email', 'Role', 'Monthly Token Quota', 'Current Month Tokens', 'Status'])
            uq = User.query.filter_by(institution_id=iid)
            if role_filter and role_filter != 'all':
                role_map = {'students': 'student', 'student': 'student', 'instructors': 'instructor', 'instructor': 'instructor', 'admins': 'institution_admin', 'admin': 'institution_admin'}
                mapped = role_map.get(role_filter, role_filter)
                uq = uq.filter(User.role == mapped)
            users = uq.limit(1000).all()
            uids = [u.id for u in users]
            qmap = {
                qr.user_id: qr
                for qr in (AIUserQuota.query.filter(AIUserQuota.institution_id == iid, AIUserQuota.user_id.in_(uids)).all() if uids else [])
            }
            policy = AIPolicy.get_or_create(iid)
            default_lim = policy.per_student_daily_quota * 30 if policy.per_student_daily_quota else 50000
            for u in users:
                qr = qmap.get(u.id)
                limit_val = int(qr.monthly_token_quota) if qr and qr.monthly_token_quota is not None else default_lim
                used_val = int(qr.current_month_tokens or 0) if qr else 0
                writer.writerow([
                    _csv_safe(u.id),
                    _csv_safe(u.full_name),
                    _csv_safe(u.email),
                    _csv_safe(u.role),
                    limit_val,
                    used_val,
                    'Over Quota' if used_val >= max(limit_val, 1) else 'Within Quota',
                ])

        elif export_type == 'audit_logs':
            writer.writerow(['Event ID', 'Timestamp', 'Event Type', 'Severity', 'Status', 'User ID', 'Details'])
            sq = SecurityEvent.query.filter(SecurityEvent.institution_id == iid, SecurityEvent.created_at >= since)
            events = sq.order_by(SecurityEvent.created_at.desc()).limit(1000).all()
            for ev in events:
                writer.writerow([
                    _csv_safe(ev.id),
                    ev.created_at.isoformat() if ev.created_at else '',
                    _csv_safe(getattr(ev, 'event_type', '')),
                    _csv_safe(getattr(ev, 'severity', '')),
                    _csv_safe(getattr(ev, 'status', '')),
                    _csv_safe(getattr(ev, 'user_id', '')),
                    _csv_safe(getattr(ev, 'details', '') or getattr(ev, 'description', '') or getattr(ev, 'detail', '')),
                ])

        else:
            # usage_logs or all
            query = AIUsageLog.query.filter(AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since)
            if feature and feature.lower() != 'all':
                query = query.filter(func.lower(AIUsageLog.feature) == feature.lower())
            if status_filter and status_filter != 'all':
                if status_filter == 'success':
                    query = query.filter_by(success=True)
                elif status_filter in ('blocked', 'failed'):
                    query = query.filter_by(success=False)
            if event_type_filter and event_type_filter != 'all':
                if event_type_filter in ('ai request', 'request', 'success'):
                    query = query.filter_by(success=True)
                elif event_type_filter in ('error', 'blocked', 'failed'):
                    query = query.filter_by(success=False)
            if role_filter and role_filter != 'all':
                role_map = {'students': 'student', 'student': 'student', 'instructors': 'instructor', 'instructor': 'instructor', 'admins': 'institution_admin', 'admin': 'institution_admin'}
                query = query.filter(func.lower(AIUsageLog.role) == role_map.get(role_filter, role_filter))
            if user_filter and user_filter.lower() != 'all':
                query = query.filter_by(user_id=user_filter)
            if q:
                pat = f'%{q}%'
                query = query.filter(or_(AIUsageLog.feature.ilike(pat), AIUsageLog.model.ilike(pat), AIUsageLog.role.ilike(pat)))
            logs = query.order_by(AIUsageLog.created_at.desc()).limit(1000).all()
            writer.writerow(['ID', 'Timestamp', 'User ID', 'Role', 'Feature', 'Model', 'Total Tokens', 'Cost USD', 'Status'])
            for l in logs:
                writer.writerow([
                    _csv_safe(l.id),
                    l.created_at.isoformat() if l.created_at else '',
                    _csv_safe(l.user_id),
                    _csv_safe(l.role),
                    _csv_safe(l.feature),
                    _csv_safe(l.model),
                    l.total_tokens,
                    float(l.estimated_cost_usd or 0),
                    'Success' if l.success else 'Blocked'
                ])

        response = make_response(output.getvalue())
        response.headers['Content-Disposition'] = f"attachment; filename=nexlab_ai_{export_type}_{datetime.utcnow().strftime('%Y%m%d')}.csv"
        response.headers['Content-Type'] = 'text/csv'
        return response
