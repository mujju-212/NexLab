"""
Admin Blueprint — Platform Super Admin routes
Manages institutions, system health, cross-institution visibility
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_auth, require_role
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.session import LabSession
from datetime import datetime
import bcrypt
import uuid
import secrets
import string
import re
from sqlalchemy.exc import IntegrityError
from app.models.academic import AuditLog

admin_bp = Blueprint('admin', __name__)


def _audit_platform(action, target_type, target_id, detail, severity='medium'):
    """Record a platform-scope administrative action (no tenant id)."""
    db.session.add(AuditLog(
        institution_id=None,
        actor_id=g.user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        module='Platform Administration',
        severity=severity,
        ip_address=request.remote_addr or '',
    ))


def _new_temp_password():
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(20)) + '!9'


# ── Institution Management ────────────────────────────────────────────────────

@admin_bp.route('/institutions', methods=['GET'])
@require_role('platform_admin')
def list_institutions():
    try:
        limit = min(max(int(request.args.get('limit', 200) or 200), 1), 500)
    except (TypeError, ValueError):
        limit = 200
    try:
        page = max(int(request.args.get('page', 1) or 1), 1)
    except (TypeError, ValueError):
        page = 1
    q = Institution.query
    order_col = getattr(Institution, 'created_at', None) or getattr(Institution, 'onboarded_at', None)
    if order_col is not None:
        q = q.order_by(order_col.desc(), Institution.id.desc())
    else:
        q = q.order_by(Institution.id.desc())
    paged = q.paginate(page=page, per_page=limit, error_out=False)
    return jsonify({
        'institutions': [i.to_dict() for i in paged.items],
        'total': paged.total,
        'page': page,
        'per_page': limit,
    }), 200


@admin_bp.route('/institutions', methods=['POST'])
@require_role('platform_admin')
def create_institution():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    for _field in ('name', 'code', 'contact_email', 'email_domain', 'address', 'admin_name'):
        if _field in data and data[_field] is not None and not isinstance(data[_field], str):
            return jsonify({'error': f'{_field} must be text.'}), 400
    name = (data.get('name') or '').strip()
    code = (data.get('code') or '').strip().upper()
    email = (data.get('contact_email') or '').strip().lower()
    plan = data.get('plan', 'free')

    if not name or not code or not email:
        return jsonify({'error': 'name, code, and contact_email are required'}), 400
    if len(code) > 20 or not re.fullmatch(r'[A-Z0-9_-]+', code):
        return jsonify({'error': 'Institution code must contain only letters, numbers, _ or - (max 20).'}), 400
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        return jsonify({'error': 'A valid contact_email is required.'}), 400
    from app.admin.platform import PLAN_LIMITS
    if not isinstance(plan, str) or plan not in PLAN_LIMITS:
        return jsonify({'error': f"plan must be one of: {', '.join(PLAN_LIMITS)}."}), 400
    if Institution.query.filter_by(code=code).first():
        return jsonify({'error': 'Institution code already exists'}), 409
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'A user with this contact email already exists.'}), 409

    # Never accept or reuse a caller-supplied/shared bootstrap password.
    temp_password = _new_temp_password()
    admin_full_name = (data.get('admin_name') or '').strip() or 'Institution Admin'
    institution = Institution(
        name=name,
        code=code,
        email_domain=(data.get('email_domain') or '').strip() or None,
        address=(data.get('address') or '').strip() or None,
        contact_email=email,
        billing_contact_person=admin_full_name,
        plan=plan,
    )
    try:
        db.session.add(institution)
        db.session.flush()
        admin_user = User(
            institution_id=institution.id,
            email=email,
            password_hash=bcrypt.hashpw(temp_password.encode(), bcrypt.gensalt()).decode(),
            full_name=admin_full_name,
            role='institution_admin',
            must_change_password=True,
        )
        db.session.add(admin_user)
        db.session.flush()
        _audit_platform(
            'admin.institution.create', 'institution', institution.id,
            f'Created institution {institution.name!r} ({institution.code})', 'high')
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Institution code or admin email is already in use.'}), 409

    return jsonify({
        'institution': institution.to_dict(),
        'admin_user': admin_user.to_dict(),
        'temp_password': temp_password,
    }), 201


@admin_bp.route('/institutions/<institution_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_institution(institution_id):
    institution = Institution.query.get_or_404(institution_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({'error': 'Request body must be a non-empty object.'}), 400
    allowed = {'name', 'contact_email', 'email_domain', 'address', 'phone', 'website'}
    unknown = sorted(set(data) - allowed)
    if unknown:
        return jsonify({'error': f'Unsupported fields: {", ".join(unknown)}'}), 400

    updates = {}
    for field, value in data.items():
        if field in ('name', 'contact_email', 'email_domain', 'address', 'phone', 'website'):
            if not isinstance(value, str):
                return jsonify({'error': f'{field} must be text.'}), 400
            value = value.strip()
        if field == 'name':
            if not value or len(value) > 200:
                return jsonify({'error': 'name is required and must be at most 200 characters.'}), 400
        elif field == 'contact_email':
            if value and (len(value) > 320 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', value)):
                return jsonify({'error': 'contact_email must be a valid email address or blank.'}), 400
            value = value or None
        elif field == 'email_domain':
            if value and (len(value) > 253 or not re.fullmatch(r'(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}', value)):
                return jsonify({'error': 'email_domain must be a valid domain name or blank.'}), 400
            value = value.lower() or None
        elif field == 'address':
            if len(value) > 1000:
                return jsonify({'error': 'address must be at most 1000 characters.'}), 400
            value = value or None
        elif field == 'phone':
            if len(value) > 50:
                return jsonify({'error': 'phone must be at most 50 characters.'}), 400
            value = value or None
        elif field == 'website':
            if value and (len(value) > 500 or not re.fullmatch(r'https?://[^\s]+', value, flags=re.IGNORECASE)):
                return jsonify({'error': 'website must be an http or https URL, or blank.'}), 400
            value = value or None
        updates[field] = value

    changed = [field for field, value in updates.items() if getattr(institution, field) != value]
    for field in changed:
        setattr(institution, field, updates[field])
    if not changed:
        return jsonify({'institution': institution.to_dict(), 'updated': False}), 200
    _audit_platform('admin.institution.profile_update', 'institution', institution.id,
                    f'Updated institution profile fields: {", ".join(changed)}', 'medium')
    db.session.commit()
    return jsonify({'institution': institution.to_dict(), 'updated': True}), 200


# ── Platform Health Dashboard ─────────────────────────────────────────────────

@admin_bp.route('/dashboard', methods=['GET'])
@require_role('platform_admin')
def platform_dashboard():
    """Platform-wide real-time stats, role breakdown, pending queues & 7-day trend."""
    from datetime import datetime, timedelta
    from sqlalchemy import func
    from app.models.session import LabSession

    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow_start = today_start + timedelta(days=1)

    total_institutions = Institution.query.count()
    active_institutions = Institution.query.filter_by(is_active=True).count()
    inactive_institutions = max(0, total_institutions - active_institutions)
    total_users = User.query.count()
    active_sessions = LabSession.query.filter(LabSession.status.in_(['active', 'live'])).count()
    scheduled_today = LabSession.query.filter(
        LabSession.scheduled_at >= today_start,
        LabSession.scheduled_at < tomorrow_start,
    ).count()

    role_rows = db.session.query(User.role, func.count(User.id)).group_by(User.role).all()
    by_role = {str(r or 'unknown'): int(c or 0) for r, c in role_rows}

    pending_envs = 0
    try:
        from app.models.subject import EnvironmentProfile
        pending_envs = EnvironmentProfile.query.filter_by(
            is_platform_default=False, build_status='pending'
        ).count()
    except Exception:
        pass

    pending_plan_reqs = 0
    try:
        from app.models.billing import PlanChangeRequest
        pending_plan_reqs = PlanChangeRequest.query.filter_by(status='pending').count()
    except Exception:
        pass

    pending_user_reqs = 0
    try:
        from app.models.platform_admin import PlatformUserChangeRequest
        pending_user_reqs = PlatformUserChangeRequest.query.filter_by(status='pending').count()
    except Exception:
        pass

    rolling_start = today_start - timedelta(days=6)
    recent_sessions = (
        db.session.query(LabSession.scheduled_at)
        .filter(
            LabSession.scheduled_at >= rolling_start,
            LabSession.scheduled_at < tomorrow_start,
        )
        .limit(5000)
        .all()
    )
    trend_map = {}
    sessions_trend = []
    for offset in range(7):
        d_dt = rolling_start + timedelta(days=offset)
        key = d_dt.strftime('%Y-%m-%d')
        row = {'date': key, 'day': d_dt.strftime('%a'), 'count': 0}
        sessions_trend.append(row)
        trend_map[key] = row
    for (sched_at,) in recent_sessions:
        if sched_at:
            key = sched_at.strftime('%Y-%m-%d')
            if key in trend_map:
                trend_map[key]['count'] += 1

    inst_order = getattr(Institution, 'created_at', None)
    if inst_order is not None:
        recent_insts = Institution.query.order_by(inst_order.desc(), Institution.id.desc()).limit(5).all()
    else:
        recent_insts = Institution.query.order_by(Institution.id.desc()).limit(5).all()

    return jsonify({
        'institutions': {
            'total': total_institutions,
            'active': active_institutions,
            'inactive': inactive_institutions,
        },
        'users': {
            'total': total_users,
            'by_role': by_role,
        },
        'live_sessions': {
            'active': active_sessions,
            'scheduled_today': scheduled_today,
        },
        'pending_approvals': {
            'environments': pending_envs,
            'user_change_requests': pending_user_reqs,
            'plan_requests': pending_plan_reqs,
            'total': pending_envs + pending_user_reqs + pending_plan_reqs,
        },
        'sessions_trend': sessions_trend,
        'recent_institutions': [
            {
                'id': i.id,
                'name': i.name,
                'code': i.code,
                'plan': i.plan or 'free',
                'is_active': bool(i.is_active),
                'created_at': i.created_at.isoformat() if getattr(i, 'created_at', None) else None,
            }
            for i in recent_insts
        ],
    }), 200


_HEALTH_CACHE = {'ts': 0.0, 'payload': None}
_HEALTH_CACHE_TTL_SEC = 15.0
_CPU_PREV = {'idle': None, 'total': None}


@admin_bp.route('/health', methods=['GET'])
@require_role('platform_admin')
def system_health():
    """Check health of external services without leaking any secret values (15s TTL cache)."""
    import os
    import time
    import subprocess
    from flask import current_app

    from app.exec_engine.availability import execution_is_enabled

    now_mono = time.monotonic()
    if (
        _HEALTH_CACHE['payload'] is not None
        and (now_mono - _HEALTH_CACHE['ts']) < _HEALTH_CACHE_TTL_SEC
    ):
        return jsonify({'health': _HEALTH_CACHE['payload'], 'cached': True}), 200

    health = {
        'execution': 'unknown',
        'database': 'unknown',
        'redis': 'not_configured',
        'groq': 'unknown',
        'livekit': {'configured': False, 'healthy': False},
        'ai_providers': {},
    }

    # Check both the infrastructure switch and the live platform kill switch.
    if not execution_is_enabled():
        health['execution'] = 'disabled'
    else:
        try:
            r = subprocess.run(
                [current_app.config.get('DOCKER_BIN', 'docker'),
                 'version', '--format', '{{.Server.Version}}'],
                capture_output=True, timeout=1,
            )
            health['execution'] = 'online' if r.returncode == 0 else 'degraded'
        except Exception:
            health['execution'] = 'offline'

    # Check DB
    try:
        db.session.execute(db.text('SELECT 1'))
        health['database'] = 'online'
    except Exception:
        health['database'] = 'offline'

    # Check Redis (if configured)
    redis_url = current_app.config.get('REDIS_URL') or os.environ.get('REDIS_URL')
    if redis_url:
        try:
            import redis as _redis_mod
            client = _redis_mod.from_url(redis_url, socket_connect_timeout=0.35, socket_timeout=0.35)
            client.ping()
            health['redis'] = 'online'
        except Exception:
            health['redis'] = 'offline'
    else:
        health['redis'] = 'not_configured'

    # Check LiveKit config presence (booleans only — never leak keys/secrets/URLs)
    lk_url = bool(current_app.config.get('LIVEKIT_URL') or os.environ.get('LIVEKIT_URL'))
    lk_key = bool(current_app.config.get('LIVEKIT_API_KEY') or os.environ.get('LIVEKIT_API_KEY'))
    lk_secret = bool(current_app.config.get('LIVEKIT_API_SECRET') or os.environ.get('LIVEKIT_API_SECRET'))
    lk_configured = lk_url and lk_key and lk_secret
    health['livekit'] = {
        'configured': lk_configured,
        'healthy': lk_configured,
        'status': 'configured' if lk_configured else 'not_configured',
    }

    # Check all 4 AI providers + rotation cooldown snapshot
    cooldowns = {}
    try:
        from app.ai.groq_client import rotation_status
        cooldowns = rotation_status() or {}
    except Exception:
        cooldowns = {}

    def _has_key(*names):
        return any(bool(current_app.config.get(n) or os.environ.get(n)) for n in names)

    provider_checks = {
        'groq':       _has_key('GROQ_API_KEY', 'GROQ_API_KEYS'),
        'deepseek':   _has_key('DEEPSEEK_API_KEY'),
        'openrouter': _has_key('OPENROUTER_API_KEY'),
        'gemini':     _has_key('GEMINI_API_KEY', 'GOOGLE_API_KEY'),
    }
    health['groq'] = 'configured' if provider_checks['groq'] else 'not_configured'
    health['ai_providers'] = {
        name: {
            'configured': is_cfg,
            'healthy': is_cfg,
            'status': 'configured' if is_cfg else 'not_configured',
            'cooldowns': {
                m: secs for m, secs in cooldowns.items()
                if (name == 'groq' and ('llama' in m.lower() or 'gpt-oss' in m.lower() or 'qwen' in m.lower()))
                or name in m.lower()
            },
        }
        for name, is_cfg in provider_checks.items()
    }
    health['ai_cooldowns'] = cooldowns

    _HEALTH_CACHE['ts'] = now_mono
    _HEALTH_CACHE['payload'] = health
    return jsonify({'health': health, 'cached': False}), 200


@admin_bp.route('/telemetry/host', methods=['GET'])
@require_role('platform_admin')
def host_telemetry():
    """Return real host telemetry (CPU, load, RAM, disk, uptime, DB pool, exec admission)."""
    import os
    import shutil

    # Load averages
    load_1m = load_5m = load_15m = None
    try:
        l1, l5, l15 = os.getloadavg()
        load_1m, load_5m, load_15m = round(l1, 2), round(l5, 2), round(l15, 2)
    except Exception:
        pass

    # CPU % via /proc/stat delta (with safe fallback)
    cpu_percent = None
    try:
        with open('/proc/stat', 'r', encoding='utf-8') as f:
            parts = f.readline().split()[1:]
        nums = [int(x) for x in parts]
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
        total = sum(nums)
        prev_idle, prev_total = _CPU_PREV['idle'], _CPU_PREV['total']
        _CPU_PREV['idle'], _CPU_PREV['total'] = idle, total
        if prev_total is not None and total > prev_total:
            delta_total = total - prev_total
            delta_idle = idle - prev_idle
            cpu_percent = round(max(0.0, min(100.0, (1.0 - delta_idle / delta_total) * 100.0)), 1)
        else:
            cpu_percent = round(max(0.0, min(100.0, (1.0 - idle / total) * 100.0)), 1) if total > 0 else 0.0
    except Exception:
        cpu_percent = None

    # Memory via /proc/meminfo
    memory_used_mb = memory_total_mb = memory_percent = None
    try:
        meminfo = {}
        with open('/proc/meminfo', 'r', encoding='utf-8') as f:
            for line in f:
                if ':' in line:
                    k, v = line.split(':', 1)
                    val_kb = v.strip().split()[0]
                    meminfo[k.strip()] = int(val_kb)
        total_kb = meminfo.get('MemTotal', 0)
        avail_kb = meminfo.get('MemAvailable', meminfo.get('MemFree', 0))
        used_kb = max(0, total_kb - avail_kb)
        if total_kb > 0:
            memory_total_mb = round(total_kb / 1024.0, 1)
            memory_used_mb = round(used_kb / 1024.0, 1)
            memory_percent = round((used_kb / total_kb) * 100.0, 1)
    except Exception:
        pass

    # Disk via shutil.disk_usage
    disk_used_gb = disk_total_gb = disk_percent = None
    try:
        du = shutil.disk_usage('/')
        gb = float(1024 ** 3)
        disk_total_gb = round(du.total / gb, 2)
        disk_used_gb = round(du.used / gb, 2)
        disk_percent = round((du.used / du.total) * 100.0, 1) if du.total > 0 else 0.0
    except Exception:
        pass

    # Uptime via /proc/uptime
    uptime_sec = None
    try:
        with open('/proc/uptime', 'r', encoding='utf-8') as f:
            uptime_sec = int(float(f.read().split()[0]))
    except Exception:
        pass

    # DB pool stats
    db_pool = {}
    try:
        pool = db.engine.pool
        db_pool = {
            'status': pool.status() if hasattr(pool, 'status') else 'unknown',
            'size': pool.size() if hasattr(pool, 'size') else None,
            'checked_in': pool.checkedin() if hasattr(pool, 'checkedin') else None,
            'checked_out': pool.checkedout() if hasattr(pool, 'checkedout') else None,
            'overflow': pool.overflow() if hasattr(pool, 'overflow') else None,
        }
    except Exception:
        db_pool = {'status': 'unavailable'}

    # Exec engine admission stats
    exec_admission = {
        'active_runs': 0,
        'queued_runs': 0,
        'max_concurrent': 0,
        'per_institution_active': {},
        'initialized': False,
    }
    try:
        from app.exec_engine import admission as _adm
        s = _adm.get().stats()
        exec_admission = {**s, 'initialized': True}
    except Exception:
        pass

    return jsonify({
        'cpu_percent': cpu_percent,
        'cpu_count': os.cpu_count() or 1,
        'load_avg': [v for v in (load_1m, load_5m, load_15m) if v is not None],
        'load_avg_1m': load_1m,
        'load_avg_5m': load_5m,
        'load_avg_15m': load_15m,
        'memory_used_mb': memory_used_mb,
        'memory_total_mb': memory_total_mb,
        'memory_percent': memory_percent,
        'disk_used_gb': disk_used_gb,
        'disk_total_gb': disk_total_gb,
        'disk_percent': disk_percent,
        'uptime_sec': uptime_sec,
        'db_pool': db_pool,
        'exec_admission': exec_admission,
    }), 200


# ── Groq Usage Across Institutions ────────────────────────────────────────────

@admin_bp.route('/groq-usage', methods=['GET'])
@require_role('platform_admin')
def groq_usage():
    from datetime import date, datetime
    from sqlalchemy import func
    from app.models.ai_usage import AIUsageLog
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    rows = (
        db.session.query(
            AIUsageLog.institution_id,
            func.count(AIUsageLog.id).label('cnt'),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens'),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0).label('cost_usd'),
        )
        .filter(AIUsageLog.created_at >= today_start, AIUsageLog.success == True)
        .group_by(AIUsageLog.institution_id)
        .order_by(func.count(AIUsageLog.id).desc())
        .all()
    )
    inst_ids = [r[0] for r in rows if r[0]]
    inst_map = {
        i.id: i for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()
    } if inst_ids else {}
    return jsonify({
        'date': date.today().isoformat(),
        'usage': [
            {
                'institution_id': r[0],
                'institution_name': inst_map[r[0]].name if r[0] in inst_map else ('Platform / Unscoped' if r[0] is None else 'Deleted institution'),
                'plan': inst_map[r[0]].plan if r[0] in inst_map else 'platform',
                'count': int(r[1] or 0),
                'tokens': int(r[2] or 0),
                'cost_usd': round(float(r[3] or 0.0), 4),
            }
            for r in rows
        ],
    }), 200


# ── Institution Detail & Suspension ───────────────────────────────────────────

@admin_bp.route('/institutions/<institution_id>', methods=['GET'])
@require_role('platform_admin')
def get_institution(institution_id):
    """Full institution detail — user counts, session counts, Groq usage"""
    from datetime import date
    inst = Institution.query.get_or_404(institution_id)

    total_students    = User.query.filter_by(institution_id=institution_id, role='student').count()
    total_instructors = User.query.filter_by(institution_id=institution_id, role='instructor').count()
    total_sessions    = LabSession.query.filter_by(institution_id=institution_id).count()
    live_sessions     = LabSession.query.filter_by(institution_id=institution_id, status='active').count()

    from datetime import datetime
    from app.models.ai_usage import AIUsageLog
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    groq_today_count = (
        AIUsageLog.query.filter(
            AIUsageLog.institution_id == institution_id,
            AIUsageLog.created_at >= today_start,
            AIUsageLog.success == True,
        ).count()
    )

    return jsonify({
        'institution': inst.to_dict(),
        'stats': {
            'students':    total_students,
            'instructors': total_instructors,
            'sessions':    total_sessions,
            'live':        live_sessions,
            'groq_today':  groq_today_count,
        }
    }), 200


@admin_bp.route('/institutions/<institution_id>/suspend', methods=['POST'])
@require_role('platform_admin')
def suspend_institution(institution_id):
    """Suspend a tenant; the auth guard enforces this for new and live sessions."""
    inst = Institution.query.get_or_404(institution_id)
    data = request.get_json(silent=True)
    if data is not None and not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    data = data or {}
    raw_reason = data.get('reason')
    if raw_reason is not None and not isinstance(raw_reason, str):
        return jsonify({'error': 'reason must be a string.'}), 400
    reason = (raw_reason or '').strip()
    if not reason:
        return jsonify({'error': 'A suspension reason is required.'}), 400
    if inst.is_active:
        inst.is_active = False
        inst.subscription_status = 'suspended'
        _audit_platform('admin.institution.suspend', 'institution', inst.id,
                        f'Suspended {inst.name!r}: {reason}', 'high')
        db.session.commit()
        from app.notifications import emit_session_revoked
        emit_session_revoked(institution_id=inst.id, reason=reason)
    return jsonify({'message': f'{inst.name} suspended', 'reason': reason, 'is_active': False}), 200


@admin_bp.route('/institutions/<institution_id>/activate', methods=['POST'])
@require_role('platform_admin')
def activate_institution(institution_id):
    """Reactivate a tenant and record the administrative transition."""
    inst = Institution.query.get_or_404(institution_id)
    if not inst.is_active:
        inst.is_active = True
        if getattr(inst, 'subscription_status', None) == 'suspended':
            inst.subscription_status = 'active'
        _audit_platform('admin.institution.activate', 'institution', inst.id,
                        f'Reactivated {inst.name!r}', 'medium')
        db.session.commit()
    return jsonify({'message': f'{inst.name} activated', 'is_active': True}), 200


@admin_bp.route('/institutions/<institution_id>/reset-admin-password', methods=['POST'])
@require_role('platform_admin')
def reset_admin_password(institution_id):
    """Issue a unique one-time password and revoke every old admin session."""
    admin = User.query.filter_by(
        institution_id=institution_id,
        role='institution_admin'
    ).first_or_404()

    temp_password = _new_temp_password()
    admin.password_hash = bcrypt.hashpw(temp_password.encode(), bcrypt.gensalt()).decode()
    admin.must_change_password = True
    admin.force_logout_at = datetime.utcnow()
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(admin.id)
    _audit_platform('admin.institution_admin.reset_password', 'user', admin.id,
                    f'Issued temporary password for institution admin {admin.email}; all sessions revoked.', 'high')
    db.session.commit()
    return jsonify({
        'message': f'Temporary password issued for {admin.email}',
        'email': admin.email,
        'temp_password': temp_password,
        'must_change_password': True,
    }), 200


# ── Platform-Wide User Search ──────────────────────────────────────────────────

@admin_bp.route('/users/search', methods=['GET'])
@require_role('platform_admin')
def search_users():
    """
    Find any user across all institutions.
    Params: ?q=email_or_name&role=student&institution_id=...
    """
    q               = request.args.get('q', '')
    role            = request.args.get('role')
    institution_id  = request.args.get('institution_id')

    query = User.query
    if q:
        query = query.filter(
            db.or_(
                User.email.ilike(f'%{q}%'),
                User.full_name.ilike(f'%{q}%'),
                User.roll_number.ilike(f'%{q}%'),
            )
        )
    if role:
        query = query.filter_by(role=role)
    if institution_id:
        query = query.filter_by(institution_id=institution_id)

    users = query.limit(50).all()
    return jsonify({'users': [u.to_dict() for u in users], 'count': len(users)}), 200


# ── Docker Environment Profile Approval ───────────────────────────────────────

def _enrich_env_profiles(profiles):
    inst_ids = {e.institution_id for e in profiles if e.institution_id}
    user_ids = {e.created_by for e in profiles if e.created_by} | {e.approved_by for e in profiles if e.approved_by}
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    user_map = {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    out = []
    for e in profiles:
        d = e.to_dict()
        d['institution_name'] = inst_map.get(e.institution_id, 'Platform')
        d['requester_name'] = user_map.get(e.created_by, 'Institution Admin')
        d['reviewer_name'] = user_map.get(e.approved_by) if e.approved_by else None
        out.append(d)
    return out


@admin_bp.route('/environments', methods=['GET'])
@require_role('platform_admin')
def list_environments():
    """Return platform default runtimes from specs.SPECS plus all DB EnvironmentProfile rows."""
    from app.models.subject import EnvironmentProfile
    from app.exec_engine import specs as _specs

    default_runtimes = [
        {
            'id': s.get('id'),
            'display_name': f"{(s.get('engine') or s.get('id') or '').upper()} — {s.get('version_label') or 'Default'}",
            'engine': s.get('engine'),
            'image': s.get('image'),
            'docker_image': s.get('image'),
            'version_label': s.get('version_label'),
            'filename': s.get('filename'),
            'compile_timeout': s.get('compile_timeout'),
            'timeout_sec': s.get('compile_timeout') or 15,
            'memory_mb': s.get('memory_mb', 256),
            'disk_mb': s.get('disk_mb', 512),
            'cpu_limit': s.get('cpu_limit', 1.0),
            'pids_limit': s.get('pids_limit', 64),
            'build_status': 'active',
            'is_platform_default': True,
        }
        for s in _specs.SPECS
    ]
    rows = EnvironmentProfile.query.order_by(
        EnvironmentProfile.is_platform_default.desc(),
        EnvironmentProfile.created_at.desc(),
    ).all()
    return jsonify({
        'default_runtimes': default_runtimes,
        'environments': _enrich_env_profiles(rows),
    }), 200


@admin_bp.route('/environments/<env_id>/resources', methods=['PATCH'])
@require_role('platform_admin')
def update_environment_resources(env_id):
    """Update hardware/runtime resource specs for an EnvironmentProfile."""
    from app.models.subject import EnvironmentProfile
    from app.exec_engine import specs as _specs
    profile = EnvironmentProfile.query.get(env_id)
    if not profile:
        spec = next((s for s in _specs.SPECS if s.get('id') == env_id), None)
        if not spec:
            return jsonify({'error': 'Environment profile not found.'}), 404
        profile = EnvironmentProfile(
            id=env_id,
            name=env_id,
            display_name=f"{(spec.get('engine') or env_id).upper()} — {spec.get('version_label') or 'Default'}",
            docker_image=spec.get('image') or env_id,
            is_platform_default=True,
            build_status='active',
            cpu_limit=float(spec.get('cpu_limit', 1.0)),
            memory_mb=int(spec.get('memory_mb', 256)),
            disk_mb=int(spec.get('disk_mb', 512)),
            timeout_sec=int(spec.get('compile_timeout') or 15),
            pids_limit=int(spec.get('pids_limit', 64)),
        )
        db.session.add(profile)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({'error': 'Request body must be a non-empty JSON object.'}), 400

    import math as _math

    def _parse_int_limit(raw, lo, hi, label):
        if isinstance(raw, bool):
            return None, f'{label} must be an integer between {lo} and {hi}.'
        try:
            fv = float(raw)
        except (TypeError, ValueError):
            return None, f'{label} must be an integer between {lo} and {hi}.'
        if not _math.isfinite(fv) or not fv.is_integer():
            return None, f'{label} must be an integer between {lo} and {hi}.'
        iv = int(fv)
        if iv < lo or iv > hi:
            return None, f'{label} must be between {lo} and {hi}.'
        return iv, None

    changes = []
    if 'cpu_limit' in data:
        raw_cpu = data['cpu_limit']
        if isinstance(raw_cpu, bool):
            return jsonify({'error': 'cpu_limit must be a number between 0.25 and 4.0.'}), 400
        try:
            v = float(raw_cpu)
        except (TypeError, ValueError):
            return jsonify({'error': 'cpu_limit must be a number between 0.25 and 4.0.'}), 400
        if not _math.isfinite(v) or v < 0.25 or v > 4.0:
            return jsonify({'error': 'cpu_limit must be between 0.25 and 4.0.'}), 400
        profile.cpu_limit = round(v, 2)
        changes.append(f'cpu_limit={profile.cpu_limit}')

    if 'memory_mb' in data:
        v, err = _parse_int_limit(data['memory_mb'], 64, 2048, 'memory_mb')
        if err:
            return jsonify({'error': err}), 400
        profile.memory_mb = v
        changes.append(f'memory_mb={v}')

    if 'disk_mb' in data:
        v, err = _parse_int_limit(data['disk_mb'], 16, 2048, 'disk_mb')
        if err:
            return jsonify({'error': err}), 400
        profile.disk_mb = v
        changes.append(f'disk_mb={v}')

    if 'timeout_sec' in data:
        v, err = _parse_int_limit(data['timeout_sec'], 1, 60, 'timeout_sec')
        if err:
            return jsonify({'error': err}), 400
        profile.timeout_sec = v
        changes.append(f'timeout_sec={v}')

    if 'compile_timeout_sec' in data:
        raw_ct = data['compile_timeout_sec']
        if raw_ct is None or (isinstance(raw_ct, str) and raw_ct.strip() == ''):
            pass  # leave unchanged when omitted or empty
        else:
            v, err = _parse_int_limit(raw_ct, 1, 120, 'compile_timeout_sec')
            if err:
                return jsonify({'error': err}), 400
            profile.compile_timeout_sec = v
            changes.append(f'compile_timeout_sec={v}')

    if 'pids_limit' in data:
        v, err = _parse_int_limit(data['pids_limit'], 32, 256, 'pids_limit')
        if err:
            return jsonify({'error': err}), 400
        profile.pids_limit = v
        changes.append(f'pids_limit={v}')

    if 'min_plan_key' in data:
        raw_pk = data['min_plan_key']
        if raw_pk is None or str(raw_pk).strip() == '':
            profile.min_plan_key = None
            changes.append('min_plan_key=None')
        else:
            profile.min_plan_key = str(raw_pk).strip()[:50]
            changes.append(f'min_plan_key={profile.min_plan_key}')

    if not changes:
        return jsonify({'error': 'No supported resource fields provided.'}), 400

    _audit_platform(
        'admin.environment.update_resources', 'environment_profile', profile.id,
        f'Updated resources for {profile.display_name}: {", ".join(changes)}',
    )
    db.session.commit()
    try:
        from app.exec_engine.runner import invalidate_env_limit_cache
        invalidate_env_limit_cache(profile.id)
        if profile.name and profile.name != profile.id:
            invalidate_env_limit_cache(profile.name)
    except Exception:
        pass
    return jsonify({'environment': profile.to_dict(), 'updated': changes}), 200


@admin_bp.route('/environments/pending', methods=['GET'])
@require_role('platform_admin')
def pending_environments():
    """List custom Docker environment requests (defaults to pending; supports ?status=pending|approved|rejected|all)."""
    from app.models.subject import EnvironmentProfile
    status_filter = (request.args.get('status') or 'pending').strip().lower()
    q = EnvironmentProfile.query.filter_by(is_platform_default=False)
    if status_filter and status_filter != 'all':
        q = q.filter(EnvironmentProfile.build_status == status_filter)
    rows = q.order_by(EnvironmentProfile.created_at.desc()).all()
    enriched = _enrich_env_profiles(rows)
    counts = {
        'pending': EnvironmentProfile.query.filter_by(is_platform_default=False, build_status='pending').count(),
        'approved': EnvironmentProfile.query.filter_by(is_platform_default=False, build_status='approved').count(),
        'rejected': EnvironmentProfile.query.filter_by(is_platform_default=False, build_status='rejected').count(),
    }
    return jsonify({'pending': enriched, 'environments': enriched, 'counts': counts}), 200


@admin_bp.route('/environments/<env_id>/approve', methods=['POST'])
@require_role('platform_admin')
def approve_environment(env_id):
    """Approve a custom environment request without claiming an image was built."""
    from app.models.subject import EnvironmentProfile
    from app.models.feedback import Notification
    profile = EnvironmentProfile.query.get_or_404(env_id)
    if profile.is_platform_default:
        return jsonify({'error': 'Platform defaults do not use the request approval workflow.'}), 409
    if profile.build_status != 'pending':
        return jsonify({'error': f'Only pending requests can be approved (current state: {profile.build_status}).'}), 409
    data = request.get_json(silent=True) or {}
    note = str(data.get('review_note') or '').strip()[:1000] if isinstance(data, dict) else ''
    profile.build_status = 'approved'
    profile.approved_by = g.user_id
    profile.review_note = note or None
    profile.decided_at = datetime.utcnow()
    if profile.institution_id:
        from app.notifications import notify_institution_admins
        notify_institution_admins(
            profile.institution_id,
            'environment',
            f'Environment request approved: {profile.display_name}',
            note or f'Your custom environment request "{profile.display_name}" was approved by Platform Admin.',
            pref_key='environment_updates',
            commit=False,
        )
    elif profile.created_by:
        db.session.add(Notification(
            user_id=profile.created_by,
            type='environment',
            title=f'Environment request approved: {profile.display_name}',
            message=note or f'Your custom environment request "{profile.display_name}" was approved by Platform Admin.',
        ))
    _audit_platform(
        'approve_environment_profile', 'environment_profile', profile.id,
        f"Approved environment profile request {profile.display_name}; no image build was initiated." + (f" Note: {note}" if note else ""),
    )
    db.session.commit()
    return jsonify({'message': f'{profile.display_name} approved; no image build was initiated.', 'profile': profile.to_dict()}), 200


@admin_bp.route('/environments/<env_id>/reject', methods=['POST'])
@require_role('platform_admin')
def reject_environment(env_id):
    """Reject a pending custom environment request."""
    from app.models.subject import EnvironmentProfile
    from app.models.feedback import Notification
    profile = EnvironmentProfile.query.get_or_404(env_id)
    if profile.is_platform_default:
        return jsonify({'error': 'Platform defaults cannot be rejected through the request workflow.'}), 409
    if profile.build_status != 'pending':
        return jsonify({'error': f'Only pending requests can be rejected (current state: {profile.build_status}).'}), 409
    data = request.get_json(silent=True) or {}
    note = str(data.get('review_note') or '').strip()[:1000] if isinstance(data, dict) else ''
    profile.build_status = 'rejected'
    profile.approved_by = g.user_id
    profile.review_note = note or None
    profile.decided_at = datetime.utcnow()
    if profile.institution_id:
        from app.notifications import notify_institution_admins
        notify_institution_admins(
            profile.institution_id,
            'environment',
            f'Environment request rejected: {profile.display_name}',
            note or f'Your custom environment request "{profile.display_name}" was rejected by Platform Admin.',
            pref_key='environment_updates',
            commit=False,
        )
    elif profile.created_by:
        db.session.add(Notification(
            user_id=profile.created_by,
            type='environment',
            title=f'Environment request rejected: {profile.display_name}',
            message=note or f'Your custom environment request "{profile.display_name}" was rejected by Platform Admin.',
        ))
    _audit_platform(
        'reject_environment_profile', 'environment_profile', profile.id,
        f"Rejected environment profile request {profile.display_name}." + (f" Note: {note}" if note else ""), severity='high',
    )
    db.session.commit()
    return jsonify({'message': f'{profile.display_name} rejected.', 'profile': profile.to_dict()}), 200


# ── Platform-Wide Announcements ────────────────────────────────────────────────

_VALID_AUDIENCES = {
    'all', 'institution_admins', 'instructors', 'students',
    'platform_users', 'plan', 'institution',
}
_VALID_PRIORITIES = {'info', 'warning', 'critical'}


def _resolve_announcement_recipients(audience_type: str, target_filter: dict):
    """Return active, non-suspended User query matching the requested audience & filter."""
    from sqlalchemy import func
    q = User.query.filter(
        User.is_active.is_(True),
        func.coalesce(User.status, 'active') == 'active',
    )
    if audience_type == 'all':
        return q
    if audience_type == 'institution_admins':
        return q.filter_by(role='institution_admin')
    if audience_type == 'instructors':
        return q.filter_by(role='instructor')
    if audience_type == 'students':
        return q.filter_by(role='student')
    if audience_type == 'platform_users':
        return q.filter_by(role='platform_user')
    if audience_type == 'plan':
        plan = (target_filter or {}).get('plan')
        if not plan:
            return q.filter(db.text('1=0'))
        inst_ids = [
            r[0] for r in db.session.query(Institution.id).filter_by(plan=str(plan)).all()
        ]
        if not inst_ids:
            return q.filter(db.text('1=0'))
        return q.filter(User.institution_id.in_(inst_ids))
    if audience_type == 'institution':
        iid = (target_filter or {}).get('institution_id')
        inst_ids = (target_filter or {}).get('institution_ids')
        roles = (target_filter or {}).get('roles')
        if iid:
            q = q.filter(User.institution_id == str(iid))
        elif isinstance(inst_ids, list) and inst_ids:
            q = q.filter(User.institution_id.in_([str(x) for x in inst_ids]))
        else:
            return q.filter(db.text('1=0'))
        if isinstance(roles, list) and roles:
            q = q.filter(User.role.in_([str(r) for r in roles]))
        return q
    return q.filter(db.text('1=0'))


@admin_bp.route('/announcements/preview', methods=['GET'])
@require_role('platform_admin')
def platform_announcement_preview():
    audience_type = (request.args.get('audience_type') or 'institution_admins').strip().lower()
    if audience_type not in _VALID_AUDIENCES:
        return jsonify({'error': f'Invalid audience_type. Allowed: {sorted(_VALID_AUDIENCES)}'}), 400
    target_filter = {}
    if request.args.get('plan'):
        target_filter['plan'] = request.args['plan'].strip().lower()
    if request.args.get('institution_id'):
        target_filter['institution_id'] = request.args['institution_id'].strip()
    count = _resolve_announcement_recipients(audience_type, target_filter).count()
    return jsonify({
        'audience_type': audience_type,
        'target_filter': target_filter,
        'recipient_count': count,
    }), 200


@admin_bp.route('/announcements', methods=['GET'])
@require_role('platform_admin')
def platform_announcement_history():
    from app.models.platform_ops import PlatformAnnouncement
    status_filter = (request.args.get('status') or '').strip().lower()
    audience_filter = (request.args.get('audience_type') or '').strip().lower()
    q = PlatformAnnouncement.query
    if status_filter and status_filter != 'all':
        q = q.filter_by(status=status_filter)
    if audience_filter and audience_filter != 'all':
        q = q.filter_by(audience_type=audience_filter)
    rows = q.order_by(PlatformAnnouncement.created_at.desc()).limit(100).all()
    return jsonify({'announcements': [r.to_dict() for r in rows]}), 200


@admin_bp.route('/announcements', methods=['POST'])
@require_role('platform_admin')
def platform_announcement():
    """Create, schedule, or immediately send a targeted platform announcement."""
    import json
    from app.models.platform_ops import PlatformAnnouncement
    from app.models.feedback import Notification

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    title = data.get('title')
    body = data.get('body') if data.get('body') is not None else data.get('message')
    priority = str(data.get('priority') or 'info').strip().lower()
    audience_type = str(data.get('audience_type') or 'institution_admins').strip().lower()
    target_filter = data.get('target_filter') if isinstance(data.get('target_filter'), dict) else {}
    req_status = str(data.get('status') or '').strip().lower()
    scheduled_raw = data.get('scheduled_for')
    expected = data.get('expected_recipients')

    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        return jsonify({'error': 'title is required and must be at most 160 characters.'}), 400
    if not isinstance(body, str) or not body.strip() or len(body.strip()) > 5000:
        return jsonify({'error': 'body/message is required and must be at most 5000 characters.'}), 400
    if priority not in _VALID_PRIORITIES:
        return jsonify({'error': f'priority must be one of {sorted(_VALID_PRIORITIES)}.'}), 400
    if audience_type not in _VALID_AUDIENCES:
        return jsonify({'error': f'audience_type must be one of {sorted(_VALID_AUDIENCES)}.'}), 400

    scheduled_for = None
    if scheduled_raw:
        try:
            from datetime import timezone as _tz
            parsed_dt = datetime.fromisoformat(str(scheduled_raw).replace('Z', '+00:00'))
            if parsed_dt.tzinfo is not None:
                parsed_dt = parsed_dt.astimezone(_tz.utc).replace(tzinfo=None)
            scheduled_for = parsed_dt
        except ValueError:
            return jsonify({'error': 'scheduled_for must be a valid ISO-8601 datetime.'}), 400

    clean_title = title.strip()
    clean_body = body.strip()
    recipients_q = _resolve_announcement_recipients(audience_type, target_filter)

    # Draft or scheduled mode (no immediate fan-out)
    if req_status == 'draft' or (scheduled_for and scheduled_for > datetime.utcnow() and req_status != 'sent'):
        ann_status = 'draft' if req_status == 'draft' else 'scheduled'
        ann = PlatformAnnouncement(
            title=clean_title,
            body=clean_body,
            priority=priority,
            audience_type=audience_type,
            target_filter_json=json.dumps(target_filter) if target_filter else None,
            status=ann_status,
            scheduled_for=scheduled_for,
            recipient_count=recipients_q.count(),
            created_by=g.user_id,
        )
        db.session.add(ann)
        db.session.flush()
        _audit_platform(
            'admin.platform.announcement', 'platform_announcement', ann.id,
            json.dumps({'title': clean_title, 'audience_type': audience_type, 'status': ann_status}),
        )
        db.session.commit()
        return jsonify({'announcement': ann.to_dict(), 'status': ann_status}), 201

    recipients = recipients_q.all()
    if expected is not None:
        if type(expected) is not int or expected < 0:
            return jsonify({'error': 'expected_recipients must be a non-negative integer from the preview.'}), 400
        if len(recipients) != expected:
            return jsonify({
                'error': 'The recipient count changed since preview. Refresh and confirm the current recipient count.',
                'recipient_count': len(recipients),
            }), 409

    now = datetime.utcnow()
    inst_pref_cache = {}
    created_notifs = []
    final_recipients = []
    for usr in recipients:
        if usr.role == 'institution_admin' and usr.institution_id:
            if usr.institution_id not in inst_pref_cache:
                inst = Institution.query.get(usr.institution_id)
                inst_pref_cache[usr.institution_id] = (
                    inst.get_in_app_alert_prefs().get('announcements', True)
                    if inst else True
                )
            if not inst_pref_cache[usr.institution_id]:
                continue
        final_recipients.append(usr)

    ann = PlatformAnnouncement(
        title=clean_title,
        body=clean_body,
        priority=priority,
        audience_type=audience_type,
        target_filter_json=json.dumps(target_filter) if target_filter else None,
        status='sent',
        scheduled_for=scheduled_for,
        sent_at=now,
        recipient_count=len(final_recipients),
        created_by=g.user_id,
    )
    db.session.add(ann)
    db.session.flush()
    for usr in final_recipients:
        n = Notification(
            user_id=usr.id, type='announcement', title=clean_title, message=clean_body,
        )
        db.session.add(n)
        created_notifs.append((usr.id, n))
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id, action='admin.platform.announcement',
        target_type='platform_announcement', target_id=ann.id,
        detail=json.dumps({
            'title': clean_title,
            'message': clean_body,
            'audience_type': audience_type,
            'priority': priority,
            'sent_to': len(final_recipients),
        }),
        module='Platform Administration', severity='medium', ip_address=request.remote_addr or '',
    ))
    db.session.commit()
    from app.notifications import emit_notifications
    emit_notifications(created_notifs)
    try:
        from app.extensions import socketio
        ann_payload = {
            'id': ann.id,
            'title': clean_title,
            'message': clean_body,
            'body': clean_body,
            'priority': priority,
            'category': 'platform',
            'source': 'platform',
            'scope': 'platform',
            'is_pinned': False,
            'author': 'NexLab Platform',
            'author_role': 'platform_admin',
            'target': audience_type,
            'timestamp': now.isoformat() + 'Z',
        }
        for usr in final_recipients:
            try:
                socketio.emit('new_announcement', ann_payload, room=f"user_{usr.id}")
            except Exception:
                pass
    except Exception:
        pass
    return jsonify({
        'announcement': ann.to_dict(),
        'sent_to': len(final_recipients),
        'title': clean_title,
        'message': 'Platform announcement sent.',
    }), 201


@admin_bp.route('/announcements/<announcement_id>/retry', methods=['POST'])
@require_role('platform_admin')
def retry_platform_announcement(announcement_id):
    """Retry dispatching a failed or scheduled platform announcement."""
    from app.models.platform_ops import PlatformAnnouncement
    from app.models.feedback import Notification

    q_ann = PlatformAnnouncement.query.filter_by(id=announcement_id)
    try:
        if db.engine.dialect.name != 'sqlite':
            q_ann = q_ann.with_for_update()
    except Exception:
        pass
    ann = q_ann.first()
    if not ann:
        return jsonify({'error': 'Announcement not found.'}), 404
    if ann.status not in ('failed', 'scheduled', 'draft'):
        return jsonify({'error': f'Cannot retry announcement with status {ann.status!r}.'}), 409

    ann.retry_count = int(ann.retry_count or 0) + 1
    try:
        recipients = _resolve_announcement_recipients(ann.audience_type, ann.get_target_filter()).all()
        inst_pref_cache = {}
        created_notifs = []
        for usr in recipients:
            if usr.role == 'institution_admin' and usr.institution_id:
                if usr.institution_id not in inst_pref_cache:
                    inst = Institution.query.get(usr.institution_id)
                    inst_pref_cache[usr.institution_id] = (
                        inst.get_in_app_alert_prefs().get('announcements', True)
                        if inst else True
                    )
                if not inst_pref_cache[usr.institution_id]:
                    continue
            n = Notification(
                user_id=usr.id, type='announcement', title=ann.title, message=ann.body,
            )
            db.session.add(n)
            created_notifs.append((usr.id, n))
        ann.status = 'sent'
        ann.sent_at = datetime.utcnow()
        ann.recipient_count = len(created_notifs)
        ann.last_error = None
        _audit_platform(
            'admin.platform.announcement_retry', 'platform_announcement', ann.id,
            f'Retried announcement "{ann.title}" -> sent to {len(created_notifs)} recipients.',
        )
        db.session.commit()
        from app.notifications import emit_notifications
        emit_notifications(created_notifs)
        return jsonify({'announcement': ann.to_dict(), 'sent_to': len(created_notifs)}), 200
    except Exception as exc:
        db.session.rollback()
        ann = PlatformAnnouncement.query.get(announcement_id)
        if ann:
            ann.status = 'failed'
            ann.retry_count = int(ann.retry_count or 0) + 1
            ann.last_error = str(exc)[:500]
            db.session.commit()
        return jsonify({'error': f'Retry failed: {exc}'}), 500


# ── Platform Stats Snapshot ────────────────────────────────────────────────────

@admin_bp.route('/stats/snapshot', methods=['GET'])
@require_role('platform_admin')
def stats_snapshot():
    """
    Full platform snapshot — institutions breakdown, plan distribution,
    total sessions today, peak activity.
    """
    from datetime import date
    from sqlalchemy import func

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    sessions_today = LabSession.query.filter(
        LabSession.started_at >= today_start
    ).count()

    plan_dist = db.session.query(
        Institution.plan, func.count(Institution.id)
    ).group_by(Institution.plan).all()

    institutions_by_size = db.session.query(
        Institution.id,
        Institution.name,
        Institution.plan,
        func.count(User.id).label('user_count')
    ).join(User, User.institution_id == Institution.id
    ).group_by(Institution.id).order_by(
        db.text('user_count DESC')
    ).limit(10).all()

    return jsonify({
        'sessions_today': sessions_today,
        'plan_distribution': {plan: count for plan, count in plan_dist},
        'top_institutions': [
            {'id': r[0], 'name': r[1], 'plan': r[2], 'users': r[3]}
            for r in institutions_by_size
        ],
    }), 200



# ── Unified Support Desk (All Roles: Admins, Instructors, Students, Direct Users) ──

def _ticket_dict_with_reply_count(ticket, reply_count: int, include_internal=True):
    import json
    date_str = ticket.created_at.strftime('%d %b %Y, %I:%M %p') if ticket.created_at else ''
    attachments = []
    if ticket.attachments_json:
        try:
            parsed = json.loads(ticket.attachments_json)
            if isinstance(parsed, list):
                attachments = parsed
        except Exception:
            attachments = []
    context = {}
    if getattr(ticket, 'context_json', None):
        try:
            parsed_ctx = json.loads(ticket.context_json)
            if isinstance(parsed_ctx, dict):
                context = parsed_ctx
        except Exception:
            context = {}
    return {
        'id':                     ticket.id,
        'ticket_number':          ticket.ticket_number,
        'institution_id':         ticket.institution_id,
        'user_id':                ticket.user_id,
        'requester_role':         ticket.requester_role or 'institution_admin',
        'assigned_to_user_id':    ticket.assigned_to_user_id,
        'subject':                ticket.subject,
        'category':               ticket.category,
        'priority':               ticket.priority,
        'message':                ticket.message,
        'status':                 ticket.status,
        'resolution_note':        ticket.resolution_note,
        'resolved_at':            ticket.resolved_at.isoformat() + 'Z' if ticket.resolved_at else None,
        'first_responded_at':     ticket.first_responded_at.isoformat() + 'Z' if ticket.first_responded_at else None,
        'sla_first_response_due': ticket.sla_first_response_due.isoformat() + 'Z' if ticket.sla_first_response_due else None,
        'sla_resolution_due':     ticket.sla_resolution_due.isoformat() + 'Z' if ticket.sla_resolution_due else None,
        'sla_breached':           bool(ticket.sla_breached),
        'sla_status':             ticket.compute_sla_status(),
        'attachments':            attachments,
        'attachments_json':       ticket.attachments_json,
        'context':                context,
        'context_json':           getattr(ticket, 'context_json', None),
        'created_at':             ticket.created_at.isoformat() + 'Z' if ticket.created_at else None,
        'updated_at':             ticket.updated_at.isoformat() + 'Z' if ticket.updated_at else None,
        'formatted_date':         date_str,
        'reply_count':            int(reply_count),
    }


def _enrich_support_ticket(ticket, include_replies=False, include_internal=True,
                           inst_map=None, user_map=None, reply_count=None):
    if reply_count is not None and not include_replies:
        d = _ticket_dict_with_reply_count(ticket, reply_count, include_internal=include_internal)
    else:
        d = ticket.to_dict(include_replies=include_replies, include_internal=include_internal)
    inst = inst_map.get(ticket.institution_id) if (inst_map is not None and ticket.institution_id) else (
        Institution.query.get(ticket.institution_id) if ticket.institution_id else None
    )
    usr = user_map.get(ticket.user_id) if (user_map is not None and ticket.user_id) else (
        User.query.get(ticket.user_id) if ticket.user_id else None
    )
    assignee = None
    if ticket.assigned_to_user_id:
        assignee = user_map.get(ticket.assigned_to_user_id) if user_map is not None else User.query.get(ticket.assigned_to_user_id)
    d['institution_name'] = inst.name if inst else ('Direct Platform User' if ticket.institution_id is None else 'Unknown Institution')
    d['institution_code'] = inst.code if inst else ''
    d['requester_name'] = usr.full_name if usr else 'User'
    d['requester_email'] = usr.email if usr else ''
    d['requester_role'] = ticket.requester_role or (usr.role if usr else 'institution_admin')
    d['assigned_to_name'] = assignee.full_name if assignee else None
    return d


def _notify_ticket_requester(ticket, title, message):
    """Notify the ticket requester directly, falling back to institution admins if tenant-scoped.
    Returns a list of (user_id, Notification) tuples so callers can emit Socket.IO events after commit."""
    from app.models.feedback import Notification
    created = []
    if ticket.user_id and (ticket.requester_role in ('platform_user', 'instructor', 'student') or not ticket.institution_id):
        n = Notification(
            user_id=ticket.user_id,
            type='support',
            title=title,
            message=message,
        )
        db.session.add(n)
        created.append((ticket.user_id, n))
    elif ticket.institution_id:
        inst = Institution.query.get(ticket.institution_id)
        if inst and inst.get_in_app_alert_prefs().get('support_updates', True):
            admins = User.query.filter_by(
                institution_id=ticket.institution_id,
                role='institution_admin',
                is_active=True,
            ).all()
            now = datetime.utcnow()
            for admin in admins:
                n = Notification(
                    user_id=admin.id,
                    type='support',
                    title=title[:200],
                    message=(message or '')[:500],
                    is_read=False,
                    created_at=now,
                )
                db.session.add(n)
                created.append((admin.id, n))
    return created


def _generate_ticket_number():
    from app.models.help import SupportTicket
    prefix = f"TKT-{datetime.utcnow().strftime('%Y%m%d')}-"
    count = SupportTicket.query.filter(SupportTicket.ticket_number.like(f"{prefix}%")).count()
    for offset in range(1, 50):
        cand = f"{prefix}{count + offset:04d}"
        if not SupportTicket.query.filter_by(ticket_number=cand).first():
            return cand
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


@admin_bp.route('/support/tickets', methods=['GET'])
@require_role('platform_admin')
def admin_list_support_tickets():
    """List all support tickets across all roles & institutions with filters and pagination."""
    from sqlalchemy import func, or_, and_
    from app.models.help import SupportTicket, SupportTicketReply

    status_filter = (request.args.get('status') or 'all').strip().lower()
    priority_filter = (request.args.get('priority') or 'all').strip().lower()
    if priority_filter == 'normal':
        priority_filter = 'medium'
    category_filter = (request.args.get('category') or 'all').strip().lower()
    requester_role = (request.args.get('requester_role') or 'all').strip().lower()
    assigned_to = (request.args.get('assigned_to') or '').strip()
    sla_breached_raw = (request.args.get('sla_breached') or '').strip().lower()
    institution_id = (request.args.get('institution_id') or '').strip()
    search_q = (request.args.get('search') or request.args.get('q') or '').strip()
    try:
        page = max(int(request.args.get('page', 1) or 1), 1)
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(max(int(request.args.get('per_page', 50) or 50), 1), 200)
    except (TypeError, ValueError):
        per_page = 50

    now = datetime.utcnow()
    raw_counts = (
        db.session.query(SupportTicket.status, func.count(SupportTicket.id))
        .group_by(SupportTicket.status)
        .all()
    )
    cmap = {str(s): int(c) for s, c in raw_counts}
    urgent_open = SupportTicket.query.filter(
        SupportTicket.priority == 'urgent',
        SupportTicket.status.in_(['open', 'in_progress']),
    ).count()
    breached_count = SupportTicket.query.filter(
        SupportTicket.status.in_(['open', 'in_progress']),
        or_(
            SupportTicket.sla_breached == True,  # noqa: E712
            and_(
                SupportTicket.first_responded_at.is_(None),
                SupportTicket.sla_first_response_due.isnot(None),
                SupportTicket.sla_first_response_due < now,
            ),
            and_(
                SupportTicket.sla_resolution_due.isnot(None),
                SupportTicket.sla_resolution_due < now,
            ),
        ),
    ).count()
    counts = {
        'total': sum(cmap.values()),
        'open': cmap.get('open', 0),
        'in_progress': cmap.get('in_progress', 0),
        'resolved': cmap.get('resolved', 0),
        'closed': cmap.get('closed', 0),
        'urgent_open': urgent_open,
        'sla_breached': breached_count,
    }

    query = SupportTicket.query
    if status_filter and status_filter != 'all':
        query = query.filter(SupportTicket.status == status_filter)
    if priority_filter and priority_filter != 'all':
        query = query.filter(SupportTicket.priority == priority_filter)
    if category_filter and category_filter != 'all':
        query = query.filter(SupportTicket.category == category_filter)
    if requester_role and requester_role != 'all':
        query = query.filter(SupportTicket.requester_role == requester_role)
    if assigned_to:
        if assigned_to == 'unassigned':
            query = query.filter(SupportTicket.assigned_to_user_id.is_(None))
        else:
            query = query.filter(SupportTicket.assigned_to_user_id == assigned_to)
    _overdue_cond = or_(
        SupportTicket.sla_breached == True,  # noqa: E712
        and_(
            SupportTicket.first_responded_at.is_(None),
            SupportTicket.sla_first_response_due.isnot(None),
            SupportTicket.sla_first_response_due < now,
        ),
        and_(
            SupportTicket.sla_resolution_due.isnot(None),
            SupportTicket.sla_resolution_due < now,
        ),
    )
    if sla_breached_raw in ('true', '1', 'yes'):
        query = query.filter(
            SupportTicket.status.in_(['open', 'in_progress']),
            _overdue_cond,
        )
    elif sla_breached_raw in ('false', '0', 'no'):
        query = query.filter(~_overdue_cond)
    if institution_id:
        query = query.filter(SupportTicket.institution_id == institution_id)
    if search_q:
        like = f'%{search_q}%'
        query = query.filter(or_(
            SupportTicket.ticket_number.ilike(like),
            SupportTicket.subject.ilike(like),
            SupportTicket.message.ilike(like),
        ))

    paged = query.order_by(
        SupportTicket.updated_at.desc(), SupportTicket.created_at.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    tickets = paged.items

    ticket_ids = [t.id for t in tickets]
    reply_count_map = {}
    if ticket_ids:
        rc_rows = (
            db.session.query(SupportTicketReply.ticket_id, func.count(SupportTicketReply.id))
            .filter(SupportTicketReply.ticket_id.in_(ticket_ids))
            .group_by(SupportTicketReply.ticket_id)
            .all()
        )
        reply_count_map = {tid: int(cnt) for tid, cnt in rc_rows}

    inst_ids = {t.institution_id for t in tickets if t.institution_id}
    user_ids = (
        {t.user_id for t in tickets if t.user_id}
        | {t.assigned_to_user_id for t in tickets if t.assigned_to_user_id}
    )
    inst_map = {i.id: i for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    user_map = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    out = [
        _enrich_support_ticket(
            t, include_replies=False, include_internal=True,
            inst_map=inst_map, user_map=user_map,
            reply_count=reply_count_map.get(t.id, 0),
        )
        for t in tickets
    ]

    return jsonify({
        'tickets': out,
        'counts': counts,
        'total': paged.total,
        'page': page,
        'per_page': per_page,
        'pages': paged.pages,
    }), 200


@admin_bp.route('/support/tickets/<ticket_id>', methods=['GET'])
@require_role('platform_admin')
def admin_get_support_ticket(ticket_id):
    """Fetch a single support ticket with full reply thread including internal notes."""
    from app.models.help import SupportTicket

    ticket = SupportTicket.query.get_or_404(ticket_id)
    d = _enrich_support_ticket(ticket, include_replies=True, include_internal=True)
    return jsonify({'ticket': d}), 200


@admin_bp.route('/support/tickets/<ticket_id>/replies', methods=['POST'])
@require_role('platform_admin')
def admin_reply_support_ticket(ticket_id):
    """Platform admin posts a public reply or internal note on a support ticket."""
    from app.models.help import SupportTicket, SupportTicketReply

    ticket = SupportTicket.query.get_or_404(ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    body = (data.get('body') or data.get('message') or '').strip()
    is_internal = bool(data.get('is_internal', False))
    if not body:
        return jsonify({'error': 'Reply body is required.'}), 400
    if len(body) > 5000:
        return jsonify({'error': 'Reply body must be 5000 characters or fewer.'}), 400

    now = datetime.utcnow()
    actor = User.query.get(g.user_id)
    reply = SupportTicketReply(
        ticket_id=ticket.id,
        sender_id=g.user_id,
        sender_role='platform_admin',
        sender_name=(actor.full_name if actor and actor.full_name else 'NexLab Support'),
        body=body,
        is_internal=is_internal,
    )
    db.session.add(reply)

    pending_notifs = []
    if not is_internal:
        if not ticket.first_responded_at:
            ticket.first_responded_at = now
            if ticket.sla_first_response_due and now > ticket.sla_first_response_due:
                ticket.sla_breached = True
        if ticket.status == 'open':
            ticket.status = 'in_progress'
        if not ticket.assigned_to_user_id:
            ticket.assigned_to_user_id = g.user_id
        pending_notifs = _notify_ticket_requester(
            ticket,
            f'Support Reply on #{ticket.ticket_number}',
            f'{ticket.subject}: {body[:140]}',
        )

    ticket.updated_at = now
    _audit_platform(
        'reply_support_ticket', 'support_ticket', ticket.id,
        f'Posted {"internal note" if is_internal else "public reply"} on ticket #{ticket.ticket_number}',
    )
    db.session.commit()
    if pending_notifs:
        from app.notifications import emit_notifications
        emit_notifications(pending_notifs)

    d = _enrich_support_ticket(ticket, include_replies=True, include_internal=True)
    return jsonify({'message': 'Reply saved.', 'reply': reply.to_dict(), 'ticket': d}), 201


@admin_bp.route('/support/tickets/<ticket_id>', methods=['PATCH'])
@require_role('platform_admin')
def admin_update_support_ticket(ticket_id):
    """Platform admin updates ticket status, priority, assignee, or resolution note."""
    from app.models.help import SupportTicket, compute_sla_deadlines

    ticket = SupportTicket.query.get_or_404(ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    valid_statuses = {'open', 'in_progress', 'resolved', 'closed'}
    valid_priorities = {'low', 'medium', 'high', 'urgent'}
    prev_status = ticket.status
    now = datetime.utcnow()
    changes = []

    if 'assigned_to_user_id' in data:
        new_assignee = data['assigned_to_user_id']
        if new_assignee is None or str(new_assignee).strip() == '':
            ticket.assigned_to_user_id = None
            changes.append('assigned_to=unassigned')
        else:
            agent = User.query.get(str(new_assignee).strip())
            if not agent:
                return jsonify({'error': 'Assignee user not found.'}), 404
            if agent.role != 'platform_admin' or not agent.is_active:
                return jsonify({'error': 'Assignee must be an active platform_admin.'}), 400
            ticket.assigned_to_user_id = agent.id
            changes.append(f'assigned_to={agent.email}')

    if 'status' in data:
        st = str(data['status'] or '').strip().lower()
        if st not in valid_statuses:
            return jsonify({'error': f'Invalid status. Allowed: {", ".join(sorted(valid_statuses))}'}), 400
        if st != ticket.status:
            ticket.status = st
            changes.append(f'status={st}')
            if st in ('resolved', 'closed'):
                ticket.resolved_at = now
                if ticket.sla_resolution_due and now > ticket.sla_resolution_due:
                    ticket.sla_breached = True
            elif st in ('open', 'in_progress'):
                ticket.resolved_at = None

    if 'priority' in data:
        pr = str(data['priority'] or '').strip().lower()
        if pr == 'normal':
            pr = 'medium'
        if pr not in valid_priorities:
            return jsonify({'error': f'Invalid priority. Allowed: {", ".join(sorted(valid_priorities))}'}), 400
        if pr != ticket.priority:
            ticket.priority = pr
            fr_due, res_due = compute_sla_deadlines(pr, ticket.created_at or now)
            ticket.sla_first_response_due = fr_due
            ticket.sla_resolution_due = res_due
            changes.append(f'priority={pr}')

    if 'resolution_note' in data:
        note = str(data['resolution_note'] or '').strip()[:2000]
        ticket.resolution_note = note or None
        changes.append('resolution_note')

    # Recompute SLA breach flag if open and past due
    if ticket.status in ('open', 'in_progress'):
        if (not ticket.first_responded_at and ticket.sla_first_response_due and now > ticket.sla_first_response_due):
            ticket.sla_breached = True
        elif ticket.sla_resolution_due and now > ticket.sla_resolution_due:
            ticket.sla_breached = True

    ticket.updated_at = now

    pending_notifs = []
    if ticket.status != prev_status:
        status_label = ticket.status.replace('_', ' ').title()
        msg = f'Your ticket "{ticket.subject}" is now {status_label}.'
        if ticket.resolution_note and ticket.status in ('resolved', 'closed'):
            msg += f' Note: {ticket.resolution_note[:160]}'
        pending_notifs = _notify_ticket_requester(
            ticket,
            f'Ticket #{ticket.ticket_number} {status_label}',
            msg,
        )

    _audit_platform(
        'update_support_ticket', 'support_ticket', ticket.id,
        f'Updated ticket #{ticket.ticket_number}: {", ".join(changes) if changes else "reviewed"}',
    )
    db.session.commit()
    if pending_notifs:
        from app.notifications import emit_notifications
        emit_notifications(pending_notifs)

    d = _enrich_support_ticket(ticket, include_replies=True, include_internal=True)
    return jsonify({'message': 'Ticket updated.', 'ticket': d}), 200


@admin_bp.route('/support/agents', methods=['GET'])
@require_role('platform_admin')
def admin_list_support_agents():
    """List active platform_admin users eligible as support ticket assignees."""
    admins = (
        User.query.filter_by(role='platform_admin', is_active=True)
        .order_by(User.full_name.asc())
        .all()
    )
    return jsonify({
        'agents': [
            {
                'id': u.id,
                'full_name': u.full_name,
                'email': u.email,
                'role': u.role,
            }
            for u in admins
        ]
    }), 200


@admin_bp.route('/support/canned-replies', methods=['GET'])
@require_role('platform_admin')
def admin_list_canned_replies():
    from app.models.help import SupportCannedReply
    category = (request.args.get('category') or '').strip().lower()
    include_inactive = (request.args.get('include_inactive') or '').strip().lower() in ('true', '1')
    q = SupportCannedReply.query
    if not include_inactive:
        q = q.filter_by(is_active=True)
    if category and category != 'all':
        q = q.filter_by(category=category)
    rows = q.order_by(SupportCannedReply.category.asc(), SupportCannedReply.title.asc()).all()
    return jsonify({'canned_replies': [r.to_dict() for r in rows]}), 200


@admin_bp.route('/support/canned-replies', methods=['POST'])
@require_role('platform_admin')
def admin_create_canned_reply():
    from app.models.help import SupportCannedReply
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    title = (data.get('title') or '').strip()
    body = (data.get('body') or '').strip()
    category = (data.get('category') or 'general').strip().lower() or 'general'
    shortcut = (data.get('shortcut') or '').strip() or None
    if not title or not body:
        return jsonify({'error': 'title and body are required.'}), 400
    if len(title) > 160:
        return jsonify({'error': 'title must be at most 160 characters.'}), 400
    item = SupportCannedReply(
        title=title,
        category=category[:50],
        body=body,
        shortcut=shortcut[:40] if shortcut else None,
        created_by=g.user_id,
        is_active=bool(data.get('is_active', True)),
    )
    db.session.add(item)
    db.session.flush()
    _audit_platform('admin.support.canned_reply_create', 'support_canned_reply', item.id,
                    f'Created canned reply {item.title!r}', severity='low')
    db.session.commit()
    return jsonify({'canned_reply': item.to_dict()}), 201


@admin_bp.route('/support/canned-replies/<reply_id>', methods=['PATCH'])
@require_role('platform_admin')
def admin_update_canned_reply(reply_id):
    from app.models.help import SupportCannedReply
    item = SupportCannedReply.query.get_or_404(reply_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    if 'title' in data:
        t = str(data['title'] or '').strip()
        if not t or len(t) > 160:
            return jsonify({'error': 'title is required and must be at most 160 characters.'}), 400
        item.title = t
    if 'body' in data:
        b = str(data['body'] or '').strip()
        if not b:
            return jsonify({'error': 'body cannot be empty.'}), 400
        item.body = b
    if 'category' in data:
        item.category = (str(data['category'] or 'general').strip().lower() or 'general')[:50]
    if 'shortcut' in data:
        sc = str(data['shortcut'] or '').strip()
        item.shortcut = sc[:40] if sc else None
    if 'is_active' in data:
        item.is_active = bool(data['is_active'])
    item.updated_at = datetime.utcnow()
    _audit_platform(
        'admin.support.canned_reply_update', 'support_canned_reply', item.id,
        f'Updated canned reply {item.title!r}', severity='low',
    )
    db.session.commit()
    return jsonify({'canned_reply': item.to_dict()}), 200


@admin_bp.route('/support/canned-replies/<reply_id>', methods=['DELETE'])
@require_role('platform_admin')
def admin_delete_canned_reply(reply_id):
    from app.models.help import SupportCannedReply
    item = SupportCannedReply.query.get_or_404(reply_id)
    db.session.delete(item)
    _audit_platform('admin.support.canned_reply_delete', 'support_canned_reply', reply_id,
                    f'Deleted canned reply {item.title!r}', severity='low')
    db.session.commit()
    return jsonify({'deleted': True, 'id': reply_id}), 200


# ── Self-Service Support Portal (Instructors, Students, Direct Platform Users) ──

support_portal_bp = Blueprint('support_portal', __name__, url_prefix='/api/support')


@support_portal_bp.route('/tickets', methods=['GET'])
@require_role('platform_user', 'student', 'instructor', 'institution_admin', 'platform_admin')
def portal_list_my_tickets():
    """List support tickets owned by the currently authenticated user."""
    from app.models.help import SupportTicket
    tickets = (
        SupportTicket.query.filter_by(user_id=g.user_id)
        .order_by(SupportTicket.updated_at.desc(), SupportTicket.created_at.desc())
        .limit(100)
        .all()
    )
    return jsonify({
        'tickets': [t.to_dict(include_replies=False, include_internal=False) for t in tickets]
    }), 200


@support_portal_bp.route('/tickets', methods=['POST'])
@require_role('platform_user', 'student', 'instructor', 'institution_admin', 'platform_admin')
def portal_create_ticket():
    """Submit a new support ticket with SLA due timestamps auto-populated by priority."""
    import json
    from app.models.help import SupportTicket, ALLOWED_SUPPORT_CATEGORIES, compute_sla_deadlines

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    subject = (data.get('subject') or '').strip()
    message = (data.get('message') or data.get('body') or '').strip()
    category = (data.get('category') or 'general').strip().lower()[:50]
    if category not in ALLOWED_SUPPORT_CATEGORIES:
        category = 'general'
    priority = (data.get('priority') or 'medium').strip().lower()
    if priority == 'normal':
        priority = 'medium'
    if priority not in ('low', 'medium', 'high', 'urgent'):
        priority = 'medium'
    if not subject or len(subject) > 255:
        return jsonify({'error': 'subject is required and must be at most 255 characters.'}), 400
    if not message:
        return jsonify({'error': 'message is required.'}), 400

    attachments = data.get('attachments')
    attachments_json = json.dumps(attachments) if isinstance(attachments, list) else None
    context = data.get('context')
    context_json = json.dumps(context, default=str)[:8000] if isinstance(context, dict) else None

    usr = User.query.get(g.user_id)
    now = datetime.utcnow()
    fr_due, res_due = compute_sla_deadlines(priority, now)
    ticket = SupportTicket(
        ticket_number=_generate_ticket_number(),
        institution_id=usr.institution_id if usr else None,
        user_id=g.user_id,
        requester_role=usr.role if usr else 'platform_user',
        subject=subject,
        category=category,
        priority=priority,
        message=message,
        status='open',
        sla_first_response_due=fr_due,
        sla_resolution_due=res_due,
        sla_breached=False,
        attachments_json=attachments_json,
        context_json=context_json,
        created_at=now,
        updated_at=now,
    )
    db.session.add(ticket)
    db.session.commit()
    try:
        from app.notifications import notify_platform_admins
        notify_platform_admins(
            notif_type='support',
            title=f'New Ticket #{ticket.ticket_number} ({category})',
            message=f'{subject}: {message[:160]}',
            exclude_user_id=g.user_id,
            commit=True,
        )
    except Exception:
        pass
    return jsonify({'ticket': ticket.to_dict(include_replies=False, include_internal=False)}), 201


@support_portal_bp.route('/tickets/<ticket_id>', methods=['GET'])
@require_role('platform_user', 'student', 'instructor', 'institution_admin', 'platform_admin')
def portal_get_ticket(ticket_id):
    from app.models.help import SupportTicket
    ticket = SupportTicket.query.get_or_404(ticket_id)
    if ticket.user_id != g.user_id and getattr(g, 'role', None) != 'platform_admin':
        return jsonify({'error': 'Access denied.'}), 403
    return jsonify({
        'ticket': ticket.to_dict(include_replies=True, include_internal=False)
    }), 200


@support_portal_bp.route('/tickets/<ticket_id>/replies', methods=['POST'])
@require_role('platform_user', 'student', 'instructor', 'institution_admin', 'platform_admin')
def portal_reply_ticket(ticket_id):
    from app.models.help import SupportTicket, SupportTicketReply
    ticket = SupportTicket.query.get_or_404(ticket_id)
    if ticket.user_id != g.user_id and getattr(g, 'role', None) != 'platform_admin':
        return jsonify({'error': 'Access denied.'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    body = (data.get('body') or data.get('message') or '').strip()
    if not body:
        return jsonify({'error': 'Reply body is required.'}), 400
    if len(body) > 5000:
        return jsonify({'error': 'Reply body must be 5000 characters or fewer.'}), 400

    actor = User.query.get(g.user_id)
    reply = SupportTicketReply(
        ticket_id=ticket.id,
        sender_id=g.user_id,
        sender_role=actor.role if actor else 'platform_user',
        sender_name=actor.full_name if actor and actor.full_name else 'User',
        body=body,
        is_internal=False,
    )
    db.session.add(reply)
    ticket.updated_at = datetime.utcnow()
    if ticket.status == 'resolved':
        ticket.status = 'open'
    db.session.commit()
    try:
        from app.notifications import notify_platform_admins
        notify_platform_admins(
            notif_type='support',
            title=f'Requester Reply on #{ticket.ticket_number}',
            message=f'{ticket.subject}: {body[:160]}',
            exclude_user_id=g.user_id,
            commit=True,
        )
    except Exception:
        pass
    return jsonify({
        'reply': reply.to_dict(),
        'ticket': ticket.to_dict(include_replies=True, include_internal=False),
    }), 201


@support_portal_bp.route('/tickets/<ticket_id>/status', methods=['PATCH'])
@require_role('platform_user', 'student', 'instructor', 'institution_admin', 'platform_admin')
def portal_update_ticket_status(ticket_id):
    """Allow ticket requester (or platform_admin) to close or reopen their ticket."""
    from app.models.help import SupportTicket
    ticket = SupportTicket.query.get_or_404(ticket_id)
    if ticket.user_id != g.user_id and getattr(g, 'role', None) != 'platform_admin':
        return jsonify({'error': 'Access denied.'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    st = str(data.get('status') or '').strip().lower()
    if st not in ('open', 'closed'):
        return jsonify({'error': 'status must be "open" or "closed".'}), 400
    now = datetime.utcnow()
    ticket.status = st
    ticket.resolved_at = now if st == 'closed' else None
    ticket.updated_at = now
    db.session.commit()
    return jsonify({
        'ticket': ticket.to_dict(include_replies=False, include_internal=False),
    }), 200


# ── Universal Help Center FAQs (all authenticated roles) ──────────────────────

help_bp = Blueprint('help_portal', __name__, url_prefix='/api/help')

PLATFORM_USER_FAQS = [
    {
        'id': 'learner-faq-1',
        'category': 'execution',
        'category_title': 'Code Execution',
        'question': 'Why did my code submission time out or fail to compile?',
        'answer': (
            'Submissions run in an isolated Docker sandbox with strict CPU, memory, and timeout limits. '
            'Check for infinite loops, excessive recursion, or mismatched language selection, and make sure '
            'your printed output matches the expected format exactly.'
        ),
        'tags': ['timeout', 'sandbox', 'compile', 'run', 'execution'],
        'order': 1,
        'is_published': True,
    },
    {
        'id': 'learner-faq-2',
        'category': 'courses',
        'category_title': 'Courses & Practice',
        'question': 'What is the difference between Courses and the Practice Library?',
        'answer': (
            'Courses offer structured, step-by-step lessons and interactive virtual lab simulations with completion '
            'certificates. The Practice Library contains coding problems organized by topic, difficulty, and curated '
            'study plans so you can build interview and problem-solving fluency.'
        ),
        'tags': ['courses', 'practice', 'library', 'simulations', 'study plans'],
        'order': 2,
        'is_published': True,
    },
    {
        'id': 'learner-faq-3',
        'category': 'progress',
        'category_title': 'XP, Streaks & Ranks',
        'question': 'How do XP, daily streaks, badges, and global rankings work?',
        'answer': (
            'You earn XP the first time you solve a unique problem, complete a course exercise, or claim a daily check-in. '
            'Solving at least one item per day extends your streak. Badges unlock automatically as you hit milestones, '
            'and your rating updates your position on the Platform Ladder.'
        ),
        'tags': ['xp', 'streak', 'badges', 'rank', 'leaderboard', 'progress'],
        'order': 3,
        'is_published': True,
    },
    {
        'id': 'learner-faq-4',
        'category': 'ai',
        'category_title': 'AI Coding Coach',
        'question': 'How many AI Coach calls do I get each day?',
        'answer': (
            'Your daily AI Coach allowance depends on your current plan (Free, Pro, or Ultimate) and resets every day. '
            'You can monitor remaining calls from the dashboard header pill or upgrade your plan under Profile -> Billing.'
        ),
        'tags': ['ai', 'coach', 'quota', 'hints', 'limit'],
        'order': 4,
        'is_published': True,
    },
    {
        'id': 'learner-faq-5',
        'category': 'billing',
        'category_title': 'Billing & Certificates',
        'question': 'Where can I download my subscription invoice or course certificates?',
        'answer': (
            'Open Profile -> Billing to view plan status, switch between Monthly and Yearly billing, and download printable '
            'invoices. Verified course certificates appear under Progress -> Courses & Certs and Profile once you finish a course.'
        ),
        'tags': ['billing', 'invoice', 'receipt', 'certificate', 'pro', 'upgrade'],
        'order': 5,
        'is_published': True,
    },
    {
        'id': 'learner-faq-6',
        'category': 'account',
        'category_title': 'Account & Support',
        'question': 'How do I report a bug or update my learning preferences?',
        'answer': (
            'To adjust your default language, editor theme, AI coaching style, or notifications, open Profile -> Preferences. '
            'To report an issue, submit a ticket on this page with the Bug Report category and keep diagnostic context attached.'
        ),
        'tags': ['bug', 'ticket', 'settings', 'preferences', 'account', '2fa'],
        'order': 6,
        'is_published': True,
    },
]


@help_bp.route('/faqs', methods=['GET'])
@require_auth
def list_help_faqs():
    """Return published Help FAQs scoped to the requester's audience/role."""
    audience = (request.args.get('audience') or '').strip().lower()
    user_role = getattr(g, 'user_role', None) or getattr(g, 'role', None)
    if not user_role:
        from app.models.user import User
        u = db.session.get(User, g.user_id)
        user_role = u.role if u else None

    if audience in ('platform_user', 'individual', 'learner') or (
        not audience and user_role == 'platform_user'
    ):
        return jsonify({'faqs': PLATFORM_USER_FAQS}), 200

    from app.models.help import FAQArticle
    from app.institution.routes import _ensure_default_faqs

    _ensure_default_faqs()
    articles = (
        FAQArticle.query.filter_by(is_published=True)
        .order_by(FAQArticle.order.asc(), FAQArticle.helpful_count.desc())
        .all()
    )
    return jsonify({'faqs': [a.to_dict() for a in articles]}), 200

