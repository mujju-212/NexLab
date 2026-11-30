"""
Platform Super Admin — extended features blueprint
Features: Billing, Global Audit Log, Onboarding, Global Analytics, Platform Config
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_role, require_auth
from app.extensions import db
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AuditLog
from app.models.session import LabSession
from app.models.ai_usage import AIUsageLog
from app.institution.quota import student_quota, PLAN_CATALOG_DEFAULTS, get_plan_spec, get_plans_catalog, to_minor_units
from app.models.billing import Invoice, PlanChangeRequest, WebhookEvent
from app.models.feedback import Notification
import hashlib
import hmac
import json as _json
import math
import os
import time
from datetime import datetime, timedelta
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
import re

platform_bp = Blueprint('platform', __name__)


def _lock_for_update(query):
    """Apply SELECT ... FOR UPDATE on dialects that support it (skip on SQLite)."""
    try:
        if db.engine.dialect.name != 'sqlite':
            return query.with_for_update()
    except Exception:
        pass
    return query

def _safe_int(raw, default: int, lo: int, hi: int) -> int:
    try:
        val = int(raw) if raw is not None and str(raw).strip() != '' else default
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, val))


def _parse_finite_float(raw, lo: float = 0.0, hi: float = None):
    """Parse a finite float within [lo, hi], rejecting bool, NaN, Inf, and non-numeric values.
    Returns (value, ok)."""
    if isinstance(raw, bool) or raw is None:
        return None, False
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None, False
    if not math.isfinite(val) or val < lo:
        return None, False
    if hi is not None and val > hi:
        return None, False
    return val, True


def _parse_nonneg_int(raw, hi: int = None):
    """Parse a non-negative integer (rejecting bool, NaN, Inf, fractional floats, negative values).
    Returns (value, ok)."""
    if isinstance(raw, bool) or raw is None:
        return None, False
    try:
        fval = float(raw)
    except (TypeError, ValueError):
        return None, False
    if not math.isfinite(fval) or fval < 0 or not fval.is_integer():
        return None, False
    val = int(fval)
    if hi is not None and val > hi:
        return None, False
    return val, True


_CURRENCY_SYMBOL_MAP = {
    '₹': 'INR',
    'INR': 'INR',
    '$': 'USD',
    'USD': 'USD',
    '€': 'EUR',
    'EUR': 'EUR',
    '£': 'GBP',
    'GBP': 'GBP',
    '¥': 'JPY',
    'JPY': 'JPY',
    'AED': 'AED',
    'S$': 'SGD',
    'SGD': 'SGD',
    'A$': 'AUD',
    'AUD': 'AUD',
    'C$': 'CAD',
    'CAD': 'CAD',
    'KRW': 'KRW',
}
_ZERO_DECIMAL_CURRENCIES = frozenset({
    'BIF', 'CLP', 'DJF', 'GNF', 'JPY', 'KMF', 'KRW',
    'MGA', 'PYG', 'RWF', 'UGX', 'VND', 'VUV', 'XAF', 'XOF', 'XPF',
})


def _normalize_currency(cur) -> str:
    raw = str(cur or 'INR').strip()
    return _CURRENCY_SYMBOL_MAP.get(raw.upper(), _CURRENCY_SYMBOL_MAP.get(raw, raw.upper()[:10] or 'INR'))


def _gateway_has_secret_configured(provider: str) -> bool:
    """Derive whether a payment gateway secret is configured server-side from environment variables."""
    if provider == 'stripe':
        return bool(
            (os.environ.get('STRIPE_SECRET_KEY') or '').strip()
            or (os.environ.get('STRIPE_API_KEY') or '').strip()
            or (os.environ.get('STRIPE_WEBHOOK_SECRET') or '').strip()
        )
    if provider == 'razorpay':
        return bool(
            (os.environ.get('RAZORPAY_KEY_SECRET') or '').strip()
            or (os.environ.get('RAZORPAY_WEBHOOK_SECRET') or '').strip()
        )
    return False


_COMPUTE_FLOAT_FIELDS = ('cpu_limit_per_run', 'storage_gb_limit')
_COMPUTE_INT_FIELDS = (
    'memory_mb_per_run', 'disk_mb_per_run', 'run_timeout_sec',
    'compile_timeout_sec', 'max_concurrent_runs', 'daily_exec_runs_limit',
    'pids_limit',
)
_COMPUTE_BOOL_FIELDS = ('allow_custom_envs',)
_ALL_COMPUTE_FIELDS = _COMPUTE_FLOAT_FIELDS + _COMPUTE_INT_FIELDS + _COMPUTE_BOOL_FIELDS


def _parse_compute_fields(data):
    """Validate optional PlanTier compute fields. Returns (parsed_dict, error_msg)."""
    parsed = {}
    for field in _COMPUTE_FLOAT_FIELDS:
        if field not in data:
            continue
        raw = data[field]
        if raw is None:
            parsed[field] = None
            continue
        if isinstance(raw, bool):
            return None, f'{field} must be a non-negative finite number or null.'
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return None, f'{field} must be a non-negative finite number or null.'
        if not math.isfinite(val) or val < 0:
            return None, f'{field} must be a non-negative finite number or null.'
        parsed[field] = val

    for field in _COMPUTE_INT_FIELDS:
        if field not in data:
            continue
        raw = data[field]
        if raw is None:
            parsed[field] = None
            continue
        if isinstance(raw, bool):
            return None, f'{field} must be a non-negative integer or null.'
        try:
            fval = float(raw)
            if not math.isfinite(fval) or fval < 0 or not fval.is_integer():
                return None, f'{field} must be a non-negative integer or null.'
            val = int(fval)
        except (TypeError, ValueError):
            return None, f'{field} must be a non-negative integer or null.'
        parsed[field] = val

    for field in _COMPUTE_BOOL_FIELDS:
        if field not in data:
            continue
        raw = data[field]
        if not isinstance(raw, bool):
            return None, f'{field} must be a boolean.'
        parsed[field] = raw

    return parsed, None

_NUMERIC_CONFIG_LIMITS = {
    'groq_daily_limit': 1_000_000,
    'platform_user_daily_ai_calls': 1_000_000,
    'platform_user_daily_tokens': 10_000_000,
    'max_students_free': 10_000_000,
    'max_students_starter': 10_000_000,
    'max_students_pro': 10_000_000,
    'max_students_enterprise': 10_000_000,
}


def _audit_platform(action, target_type, target_id, detail, severity='medium'):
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


PLAN_LIMITS = {
    k: {'groq': v['groq_daily_default'], 'students': v['students_default']}
    for k, v in PLAN_CATALOG_DEFAULTS.items()
}


def _generate_invoice_number():
    prefix = f"INV-{datetime.utcnow().strftime('%Y%m')}-"
    count = Invoice.query.filter(Invoice.invoice_number.like(f"{prefix}%")).count()
    for offset in range(1, 50):
        cand = f"{prefix}{count + offset:04d}"
        if not Invoice.query.filter_by(invoice_number=cand).first():
            return cand
    import uuid
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


def _notify_institution_admins(institution_id, title, message, notif_type='billing', commit=False):
    from app.notifications import notify_institution_admins
    return notify_institution_admins(
        institution_id=institution_id,
        notif_type=notif_type,
        title=title,
        message=message,
        commit=commit,
    )


# ══════════════════════════════════════════════════════════════════════════════
# 1. BILLING & PLAN MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/institutions/<iid>/billing', methods=['GET'])
@require_role('platform_admin')
def get_billing(iid):
    inst = Institution.query.get_or_404(iid)
    quota = student_quota(iid)
    spec = get_plan_spec(inst.plan)
    invoices_count = Invoice.query.filter_by(institution_id=iid).count()
    pending_reqs = PlanChangeRequest.query.filter_by(institution_id=iid, status='pending').count()
    return jsonify({
        'institution_id':              iid,
        'name':                        inst.name,
        'plan':                        inst.plan,
        'plan_name':                   spec['name'],
        'plan_updated_at':             inst.plan_updated_at.isoformat() if inst.plan_updated_at else None,
        'billing_email':               inst.billing_email,
        'billing_notes':               inst.billing_notes,
        'billing_cycle':               getattr(inst, 'billing_cycle', None) or 'monthly',
        'auto_renewal':                False if (inst.plan or 'free') == 'free' else bool(getattr(inst, 'auto_renewal', True)),
        'next_billing_date':           getattr(inst, 'next_billing_date', None),
        'groq_limit':                  inst.groq_limit_override if inst.groq_limit_override is not None else spec['groq_daily_default'],
        'groq_limit_override':         inst.groq_limit_override,
        'groq_limit_source':           'override' if inst.groq_limit_override is not None else 'plan_default',
        'student_limit':               quota['limit'],
        'student_count':               quota['used'],
        'student_headroom':            quota['remaining'],
        'invoices_count':              invoices_count,
        'pending_plan_requests_count': pending_reqs,
    }), 200


@platform_bp.route('/institutions/<iid>/billing/plan', methods=['PATCH'])
@require_role('platform_admin')
def update_plan(iid):
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    new_plan = data.get('plan')
    valid_plans = set(PLAN_LIMITS.keys())
    try:
        from app.models.plan_catalog import PlanTier
        active_tier_keys = {
            r[0] for r in db.session.query(PlanTier.key).filter_by(scope='institution', is_active=True).all()
        }
        valid_plans |= active_tier_keys
    except Exception:
        pass
    if not isinstance(new_plan, str) or new_plan not in valid_plans:
        return jsonify({'error': f'Invalid plan. Choose from: {sorted(valid_plans)}'}), 400
    if 'billing_email' in data:
        email = data['billing_email']
        if email is not None and (not isinstance(email, str) or len(email) > 320):
            return jsonify({'error': 'billing_email must be text up to 320 characters.'}), 400
        email = (email or '').strip()
        if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return jsonify({'error': 'billing_email must be a valid email address or blank.'}), 400
        data['billing_email'] = email
    if 'billing_notes' in data and data['billing_notes'] is not None and (not isinstance(data['billing_notes'], str) or len(data['billing_notes']) > 4000):
        return jsonify({'error': 'billing_notes must be text up to 4000 characters.'}), 400
    if 'billing_cycle' in data and data['billing_cycle'] not in ('monthly', 'yearly'):
        return jsonify({'error': 'billing_cycle must be monthly or yearly.'}), 400
    if 'next_billing_date' in data and data['next_billing_date'] is not None:
        if not isinstance(data['next_billing_date'], str) or len(data['next_billing_date']) > 50:
            return jsonify({'error': 'next_billing_date must be text up to 50 characters.'}), 400

    old_plan = inst.plan
    inst.plan = new_plan
    inst.plan_updated_at = datetime.utcnow()
    if 'billing_notes' in data:
        inst.billing_notes = data['billing_notes'] or ''
    if 'billing_email' in data:
        inst.billing_email = data['billing_email'] or None
    if 'billing_cycle' in data:
        inst.billing_cycle = data['billing_cycle']
    if 'auto_renewal' in data:
        inst.auto_renewal = bool(data['auto_renewal'])
    if 'next_billing_date' in data:
        inst.next_billing_date = data['next_billing_date'].strip() or None
    elif new_plan != 'free' and not getattr(inst, 'next_billing_date', None):
        days_ahead = 365 if (getattr(inst, 'billing_cycle', 'monthly') == 'yearly') else 30
        inst.next_billing_date = (datetime.utcnow() + timedelta(days=days_ahead)).strftime('%d %b %Y')

    detail_msg = f'Plan changed {old_plan} -> {new_plan} ({getattr(inst, "billing_cycle", "monthly")}); billing fields updated.'
    _audit_platform('admin.billing.plan_update', 'institution', inst.id, detail_msg, severity='high')
    db.session.add(AuditLog(
        institution_id=inst.id,
        actor_id=g.user_id,
        action='admin.billing.plan_update',
        target_type='plan',
        target_id=inst.id,
        detail=detail_msg,
        module='Billing & Plan',
        severity='high',
        ip_address=request.remote_addr or None,
    ))
    if old_plan != new_plan:
        spec = get_plan_spec(new_plan)
        _notify_institution_admins(
            inst.id,
            f'Subscription plan updated to {spec["name"]}',
            f'Platform Admin updated {inst.name} from {old_plan} to {spec["name"]} ({getattr(inst, "billing_cycle", "monthly")}).',
        )
    db.session.commit()
    quota = student_quota(iid)
    spec = get_plan_spec(new_plan)
    return jsonify({
        'message':       f'{inst.name} plan changed {old_plan} -> {new_plan}',
        'new_plan':      new_plan,
        'billing_cycle': getattr(inst, 'billing_cycle', 'monthly'),
        'auto_renewal':  bool(getattr(inst, 'auto_renewal', True)),
        'limits':        {'groq': spec['groq_daily_default'], 'students': quota['limit']},
    }), 200


# ── Plan Change Requests (Platform Admin Queue) ────────────────────────────────

@platform_bp.route('/billing/requests', methods=['GET'])
@require_role('platform_admin')
def list_plan_change_requests():
    status_filter = (request.args.get('status') or 'pending').strip().lower()
    institution_id = (request.args.get('institution_id') or '').strip()

    q = PlanChangeRequest.query
    if status_filter and status_filter != 'all':
        q = q.filter_by(status=status_filter)
    if institution_id:
        q = q.filter_by(institution_id=institution_id)

    rows = q.order_by(PlanChangeRequest.created_at.desc()).limit(100).all()
    inst_ids = {r.institution_id for r in rows}
    user_ids = {r.requested_by for r in rows if r.requested_by} | {r.reviewed_by for r in rows if r.reviewed_by}
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    user_map = {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    counts = {
        'pending':  PlanChangeRequest.query.filter_by(status='pending').count(),
        'approved': PlanChangeRequest.query.filter_by(status='approved').count(),
        'rejected': PlanChangeRequest.query.filter_by(status='rejected').count(),
    }
    return jsonify({
        'requests': [
            r.to_dict(
                institution_name=inst_map.get(r.institution_id, 'Institution'),
                requester_name=user_map.get(r.requested_by, 'Institution Admin'),
                reviewer_name=user_map.get(r.reviewed_by) if r.reviewed_by else None,
            )
            for r in rows
        ],
        'counts': counts,
    }), 200


@platform_bp.route('/billing/requests/<req_id>/approve', methods=['POST'])
@require_role('platform_admin')
def approve_plan_change_request(req_id):
    req_row = _lock_for_update(PlanChangeRequest.query.filter_by(id=req_id)).first()
    if not req_row:
        return jsonify({'error': 'Plan change request not found.'}), 404
    if req_row.status != 'pending':
        return jsonify({'error': f'Only pending requests can be approved (current status: {req_row.status}).'}), 409

    inst = Institution.query.get_or_404(req_row.institution_id)
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    review_note = str(data.get('review_note') or '').strip()[:1000]
    create_invoice = bool(data.get('create_invoice', False))
    spec = get_plan_spec(req_row.requested_plan)

    old_plan = inst.plan
    inst.plan = req_row.requested_plan
    override_cycle = str(data.get('billing_cycle') or '').strip().lower()
    if override_cycle in ('monthly', 'yearly', 'custom'):
        inst.billing_cycle = override_cycle
    else:
        inst.billing_cycle = req_row.billing_cycle or 'monthly'
    inst.plan_updated_at = datetime.utcnow()
    if inst.plan != 'free':
        days_ahead = 365 if inst.billing_cycle == 'yearly' else 30
        inst.next_billing_date = (datetime.utcnow() + timedelta(days=days_ahead)).strftime('%d %b %Y')
        inst.auto_renewal = True

    req_row.status = 'approved'
    req_row.reviewed_by = g.user_id
    req_row.review_note = review_note or None
    req_row.decided_at = datetime.utcnow()

    created_inv = None
    if create_invoice:
        default_price = spec['price_yearly'] if (inst.billing_cycle == 'yearly' and spec.get('price_yearly') is not None) else (spec.get('price_monthly') or 0)
        raw_amt = data.get('invoice_amount') if data.get('invoice_amount') is not None else data.get('amount')
        amt, ok = _parse_finite_float(raw_amt if raw_amt is not None else default_price, lo=0.0, hi=100_000_000.0)
        if not ok:
            return jsonify({'error': 'invoice_amount must be a finite non-negative number up to 100,000,000.'}), 400
        inv_status = str(data.get('invoice_status') or 'pending').strip().lower()
        if inv_status not in ('paid', 'pending', 'failed', 'void'):
            inv_status = 'pending'
        if data.get('due_date'):
            try:
                due_date = datetime.strptime(str(data['due_date'])[:10], '%Y-%m-%d')
            except ValueError:
                return jsonify({'error': 'due_date must be YYYY-MM-DD.'}), 400
        else:
            due_date = datetime.utcnow() + timedelta(days=14)
        inv_num = _generate_invoice_number()
        created_inv = Invoice(
            institution_id=inst.id,
            invoice_number=inv_num,
            amount=amt,
            currency='₹',
            plan=spec['name'],
            billing_cycle=inst.billing_cycle,
            billing_date=datetime.utcnow(),
            due_date=due_date,
            status=inv_status,
            payment_method=str(data.get('payment_method') or 'Bank Transfer').strip()[:50],
            items_json=_json.dumps([{
                'description': f"{spec['name']} Subscription ({inst.billing_cycle})",
                'amount': amt,
            }]),
            notes=review_note or f'Issued upon approval of upgrade to {spec["name"]}',
            issued_by_user_id=g.user_id,
        )
        db.session.add(created_inv)
        db.session.flush()

    detail_msg = f'Approved plan upgrade {old_plan} -> {inst.plan} ({inst.billing_cycle})' + (f'. Note: {review_note}' if review_note else '')
    _audit_platform('admin.billing.request_approve', 'plan_request', req_row.id, detail_msg, severity='high')
    db.session.add(AuditLog(
        institution_id=inst.id,
        actor_id=g.user_id,
        action='plan_change_approved',
        target_type='plan',
        target_id=inst.id,
        detail=detail_msg,
        module='Billing & Plan',
        severity='high',
        ip_address=request.remote_addr or None,
    ))
    _notify_institution_admins(
        inst.id,
        f'Plan upgrade approved: {spec["name"]}',
        review_note or f'Your request to switch {inst.name} to {spec["name"]} ({inst.billing_cycle}) has been approved.',
    )
    db.session.commit()

    return jsonify({
        'message': f'{inst.name} upgraded to {spec["name"]}.',
        'request': req_row.to_dict(institution_name=inst.name),
        'invoice': created_inv.to_dict() if created_inv else None,
    }), 200


@platform_bp.route('/billing/requests/<req_id>/reject', methods=['POST'])
@require_role('platform_admin')
def reject_plan_change_request(req_id):
    req_row = _lock_for_update(PlanChangeRequest.query.filter_by(id=req_id)).first()
    if not req_row:
        return jsonify({'error': 'Plan change request not found.'}), 404
    if req_row.status != 'pending':
        return jsonify({'error': f'Only pending requests can be rejected (current status: {req_row.status}).'}), 409

    inst = Institution.query.get_or_404(req_row.institution_id)
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    review_note = str(data.get('review_note') or '').strip()[:1000]

    req_row.status = 'rejected'
    req_row.reviewed_by = g.user_id
    req_row.review_note = review_note or None
    req_row.decided_at = datetime.utcnow()

    detail_msg = f'Rejected plan upgrade request ({req_row.current_plan} -> {req_row.requested_plan})' + (f'. Note: {review_note}' if review_note else '')
    _audit_platform('admin.billing.request_reject', 'plan_request', req_row.id, detail_msg, severity='medium')
    db.session.add(AuditLog(
        institution_id=inst.id,
        actor_id=g.user_id,
        action='plan_change_rejected',
        target_type='plan',
        target_id=inst.id,
        detail=detail_msg,
        module='Billing & Plan',
        severity='medium',
        ip_address=request.remote_addr or None,
    ))
    _notify_institution_admins(
        inst.id,
        f'Plan upgrade request declined',
        review_note or f'Your request to switch {inst.name} to {req_row.requested_plan} was declined by Platform Admin.',
    )
    db.session.commit()
    return jsonify({
        'message': 'Plan change request rejected.',
        'request': req_row.to_dict(institution_name=inst.name),
    }), 200


# ── Platform Admin Invoice Management ─────────────────────────────────────────

@platform_bp.route('/institutions/<iid>/invoices', methods=['GET'])
@require_role('platform_admin')
def list_institution_invoices(iid):
    Institution.query.get_or_404(iid)
    rows = Invoice.query.filter_by(institution_id=iid).order_by(Invoice.billing_date.desc()).all()
    by_currency = {}
    for i in rows:
        cc = _normalize_currency(i.currency)
        b = by_currency.setdefault(cc, {'paid_total': 0.0, 'pending_total': 0.0})
        if i.status == 'paid':
            b['paid_total'] = round(b['paid_total'] + float(i.amount or 0), 2)
        elif i.status == 'pending':
            b['pending_total'] = round(b['pending_total'] + float(i.amount or 0), 2)
    paid_total = by_currency.get('INR', {}).get('paid_total', 0.0) if len(by_currency) > 1 else sum(b['paid_total'] for b in by_currency.values())
    pending_total = by_currency.get('INR', {}).get('pending_total', 0.0) if len(by_currency) > 1 else sum(b['pending_total'] for b in by_currency.values())
    return jsonify({
        'invoices': [i.to_dict() for i in rows],
        'summary': {
            'total_count': len(rows),
            'paid_total': round(paid_total, 2),
            'pending_total': round(pending_total, 2),
            'by_currency': by_currency,
        },
    }), 200


@platform_bp.route('/institutions/<iid>/invoices', methods=['POST'])
@require_role('platform_admin')
def create_institution_invoice(iid):
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    spec = get_plan_spec(inst.plan)
    amount, ok = _parse_finite_float(data.get('amount'), lo=0.0, hi=100_000_000.0)
    if not ok:
        return jsonify({'error': 'amount is required and must be a finite number between 0 and 100,000,000.'}), 400

    status = str(data.get('status') or 'pending').strip().lower()
    if status not in ('paid', 'pending', 'failed', 'void'):
        return jsonify({'error': 'status must be paid, pending, failed, or void.'}), 400

    billing_cycle = str(data.get('billing_cycle') or getattr(inst, 'billing_cycle', 'monthly') or 'monthly').strip().lower()
    if billing_cycle not in ('monthly', 'yearly', 'custom'):
        billing_cycle = 'monthly'

    plan_label = str(data.get('plan') or spec['name']).strip()[:50]
    payment_method = str(data.get('payment_method') or 'Bank Transfer').strip()[:50]
    notes = str(data.get('notes') or '').strip()[:1000]
    import re as _re_inv
    raw_inv_num = str(data.get('invoice_number') or '').strip()[:50]
    if raw_inv_num and not _re_inv.match(r'^[A-Za-z0-9._-]+$', raw_inv_num):
        return jsonify({'error': 'invoice_number may only contain letters, numbers, hyphens, underscores, and dots.'}), 400
    inv_num = raw_inv_num or _generate_invoice_number()

    if Invoice.query.filter_by(invoice_number=inv_num).first():
        return jsonify({'error': f'Invoice number {inv_num} already exists.'}), 409

    due_date = None
    if data.get('due_date'):
        try:
            due_date = datetime.strptime(str(data['due_date'])[:10], '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'due_date must be YYYY-MM-DD.'}), 400
    else:
        due_date = datetime.utcnow() + timedelta(days=14)

    items = data.get('items')
    if not isinstance(items, list) or not items:
        items = [{'description': f'{plan_label} Subscription ({billing_cycle})', 'amount': amount}]

    inv = Invoice(
        institution_id=inst.id,
        invoice_number=inv_num,
        amount=amount,
        currency=str(data.get('currency') or '₹')[:10],
        plan=plan_label,
        billing_cycle=billing_cycle,
        billing_date=datetime.utcnow(),
        due_date=due_date,
        status=status,
        payment_method=payment_method,
        items_json=_json.dumps(items),
        notes=notes or None,
        issued_by_user_id=g.user_id,
    )
    db.session.add(inv)
    db.session.flush()
    _audit_platform(
        'admin.billing.invoice_create', 'invoice', inv.id,
        f'Issued invoice {inv_num} ({inv.currency}{amount:,.0f}, {status}) for {inst.name}.',
        severity='medium',
    )
    _notify_institution_admins(
        inst.id,
        f'New invoice issued: {inv_num}',
        f'Invoice {inv_num} for {inv.currency}{int(amount):,} ({plan_label}, status: {status}) is now available in Billing & Plan.',
    )
    db.session.commit()
    return jsonify({'message': f'Invoice {inv_num} created.', 'invoice': inv.to_dict()}), 201


@platform_bp.route('/invoices/<invoice_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_platform_invoice(invoice_id):
    inv = _lock_for_update(Invoice.query.filter_by(id=invoice_id)).first()
    if not inv:
        return jsonify({'error': 'Invoice not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    original_status = inv.status
    changes = []
    if 'status' in data:
        new_status = str(data['status'] or '').strip().lower()
        if new_status not in ('paid', 'pending', 'overdue', 'failed', 'void', 'refunded'):
            return jsonify({'error': 'status must be paid, pending, overdue, failed, void, or refunded.'}), 400
        if inv.status == 'void' and new_status != 'void':
            return jsonify({'error': 'A voided invoice cannot be reverted to another status.'}), 409
        if original_status == 'paid' and new_status not in ('paid', 'refunded'):
            return jsonify({'error': 'A paid invoice cannot be reverted to pending, overdue, failed, or void; only refunded is allowed.'}), 400
        if inv.status != new_status:
            changes.append(f'status {inv.status} -> {new_status}')
            inv.status = new_status
            if new_status == 'paid' and not inv.paid_at:
                inv.paid_at = datetime.utcnow()
    if 'payment_method' in data and isinstance(data['payment_method'], str):
        inv.payment_method = data['payment_method'].strip()[:50]
        changes.append('payment_method')
    if 'notes' in data and isinstance(data['notes'], str):
        inv.notes = data['notes'].strip()[:1000]
        changes.append('notes')
    if 'amount' in data:
        if original_status in ('paid', 'void'):
            return jsonify({'error': f'Cannot modify amount on a {original_status} invoice.'}), 409
        if isinstance(data['amount'], bool):
            return jsonify({'error': 'amount must be a number.'}), 400
        try:
            amt = float(data['amount'])
        except (TypeError, ValueError):
            return jsonify({'error': 'amount must be a number.'}), 400
        if not math.isfinite(amt) or amt < 0 or amt > 100_000_000:
            return jsonify({'error': 'amount must be a finite number between 0 and 100,000,000.'}), 400
        inv.amount = amt
        changes.append(f'amount={amt}')

    _audit_platform(
        'admin.billing.invoice_update', 'invoice', inv.id,
        f'Updated invoice {inv.invoice_number}: {", ".join(changes) or "no changes"}.',
        severity='medium',
    )
    db.session.commit()
    return jsonify({'message': f'Invoice {inv.invoice_number} updated.', 'invoice': inv.to_dict()}), 200


@platform_bp.route('/institutions/<iid>/billing/groq-limit', methods=['PATCH'])
@require_role('platform_admin')
def set_groq_limit(iid):
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or 'limit' not in data:
        return jsonify({'error': 'Request body must include limit (a non-negative integer or null).'}), 400
    limit = data['limit']
    if limit is not None and (type(limit) is not int or not 0 <= limit <= 1_000_000):
        return jsonify({'error': 'limit must be a non-negative integer up to 1000000, or null to reset.'}), 400
    inst.groq_limit_override = limit   # None resets to platform default
    _audit_platform('admin.billing.groq_limit', 'institution', inst.id,
                    f'Groq request limit override set to {limit!r}.', severity='medium')
    db.session.commit()
    return jsonify({
        'institution_id': iid,
        'groq_limit':     limit,
        'message':        'Reset to plan default' if limit is None else f'Override set to {limit}',
    }), 200


@platform_bp.route('/institutions/<iid>/billing/notes', methods=['PATCH'])
@require_role('platform_admin')
def update_billing_notes(iid):
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('notes'), str) or len(data['notes']) > 4000:
        return jsonify({'error': 'notes must be text up to 4000 characters.'}), 400
    inst.billing_notes = data['notes']
    _audit_platform('admin.billing.notes', 'institution', inst.id,
                    'Updated institution billing notes.', severity='low')
    db.session.commit()
    return jsonify({'message': 'Billing notes updated'}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 2. GLOBAL AUDIT LOG
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/audit-logs', methods=['GET'])
@require_role('platform_admin')
def global_audit_logs():
    """
    Cross-institution audit log viewer.
    Filters: ?institution_id=...&action=...&actor_id=...&days=7&page=1&per_page=50
    """
    institution_id = request.args.get('institution_id')
    action         = request.args.get('action')
    actor_id       = request.args.get('actor_id')
    severity       = (request.args.get('severity') or '').strip().lower()
    days           = _safe_int(request.args.get('days'), 7, 1, 365)
    page           = _safe_int(request.args.get('page'), 1, 1, 100000)
    per_page       = _safe_int(request.args.get('per_page'), 50, 1, 200)

    since = datetime.utcnow() - timedelta(days=days)
    q = AuditLog.query.filter(AuditLog.created_at >= since)

    if institution_id:
        q = q.filter_by(institution_id=institution_id)
    if action:
        q = q.filter_by(action=action)
    if actor_id:
        q = q.filter_by(actor_id=actor_id)
    if severity in ('low', 'medium', 'high', 'critical'):
        q = q.filter_by(severity=severity)

    total  = q.count()
    logs   = q.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)

    # Enrich with actor name
    actor_ids = {l.actor_id for l in logs.items}
    actors    = {u.id: u.full_name for u in User.query.filter(User.id.in_(actor_ids)).all()}

    return jsonify({
        'total':   total,
        'page':    page,
        'pages':   logs.pages,
        'logs': [{
            **l.to_dict(),
            'actor_name': actors.get(l.actor_id, 'Unknown'),
        } for l in logs.items],
    }), 200


@platform_bp.route('/audit-logs/summary', methods=['GET'])
@require_role('platform_admin')
def audit_log_summary():
    """Action frequency breakdown for the requested lookback window (default 30 days)."""
    days = _safe_int(request.args.get('days'), 30, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.session.query(
        AuditLog.action,
        func.count(AuditLog.id).label('count')
    ).filter(AuditLog.created_at >= since).group_by(AuditLog.action).all()
    return jsonify({'days': days, 'summary': {r[0]: r[1] for r in rows}}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 3. INSTITUTION ONBOARDING WORKFLOW
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/institutions/pending', methods=['GET'])
@require_role('platform_admin')
def pending_institutions():
    """Institutions with onboarding_status='pending'."""
    pending = Institution.query.filter_by(onboarding_status='pending').all()
    return jsonify({'pending': [i.to_dict() for i in pending], 'count': len(pending)}), 200


def _onboarding_checklist(iid):
    user_count = User.query.filter_by(institution_id=iid).filter(
        User.role.in_(['student', 'instructor'])
    ).count()
    exp_count = db.session.execute(
        text("SELECT COUNT(*) FROM experiments WHERE institution_id=:iid"), {'iid': iid}
    ).scalar()
    env_count = db.session.execute(
        text("SELECT COUNT(*) FROM environment_profiles WHERE institution_id=:iid AND build_status IN ('active', 'approved')"), {'iid': iid}
    ).scalar()
    return {
        'institution_created': True,
        'admin_account_exists': User.query.filter_by(institution_id=iid, role='institution_admin').count() > 0,
        'has_users': user_count > 0,
        'has_experiments': bool(exp_count),
        'has_environment': bool(env_count),
    }


@platform_bp.route('/institutions/<iid>/onboarding', methods=['GET'])
@require_role('platform_admin')
def onboarding_checklist(iid):
    """Live checklist — auto-checks DB for each criterion."""
    inst = Institution.query.get_or_404(iid)
    checklist = _onboarding_checklist(iid)
    complete = all(checklist.values())

    # Sync model flags from the same checklist returned to the caller.
    inst.has_users = checklist['has_users']
    inst.has_experiments = checklist['has_experiments']
    inst.has_environment = checklist['has_environment']
    db.session.commit()

    return jsonify({
        'institution_id': iid,
        'name':           inst.name,
        'status':         inst.onboarding_status,
        'checklist':      checklist,
        'complete':       complete,
        'completed_at':   inst.onboarding_completed_at.isoformat() if inst.onboarding_completed_at else None,
    }), 200


@platform_bp.route('/institutions/<iid>/onboarding/complete', methods=['POST'])
@require_role('platform_admin')
def mark_onboarding_complete(iid):
    inst = Institution.query.get_or_404(iid)
    checklist = _onboarding_checklist(iid)
    incomplete = [key for key, done in checklist.items() if not done]
    if incomplete:
        return jsonify({
            'error': 'Onboarding cannot be completed until every checklist item is satisfied.',
            'checklist': checklist,
            'incomplete': incomplete,
        }), 409
    inst.onboarding_status = 'active'
    inst.onboarding_completed_at = datetime.utcnow()
    inst.onboarded_at = inst.onboarding_completed_at
    _audit_platform('admin.institution.onboarding_complete', 'institution', inst.id,
                    'Marked institution onboarding complete.', severity='medium')
    db.session.commit()
    return jsonify({'message': f'{inst.name} marked as fully onboarded', 'checklist': checklist}), 200


@platform_bp.route('/institutions/<iid>/onboarding/reset', methods=['POST'])
@require_role('platform_admin')
def reset_onboarding(iid):
    inst = Institution.query.get_or_404(iid)
    inst.onboarding_status = 'pending'
    inst.onboarding_completed_at = None
    inst.onboarded_at = None
    _audit_platform('admin.institution.onboarding_reset', 'institution', inst.id,
                    'Reset institution onboarding to pending.', severity='medium')
    db.session.commit()
    return jsonify({'message': f'{inst.name} onboarding reset to pending'}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 4. GLOBAL ANALYTICS
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/analytics/overview', methods=['GET'])
@require_role('platform_admin')
def analytics_overview():
    """Platform-wide KPIs — users, sessions, active institutions."""
    days = _safe_int(request.args.get('days'), 30, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)

    # A session's activity timestamp is when it started, or — for sessions that
    # were scheduled but never launched — when it was meant to run. Filtering on
    # started_at alone reported 0 activity on a platform with real scheduled labs.
    activity_ts = func.coalesce(LabSession.started_at, LabSession.scheduled_at)

    total_users        = User.query.count()
    new_users          = User.query.filter(User.created_at >= since).count()
    total_sessions     = LabSession.query.count()
    sessions_in_period = LabSession.query.filter(activity_ts >= since).count()
    active_insts       = Institution.query.filter_by(is_active=True).count()

    return jsonify({
        'period_days':        days,
        'total_users':        total_users,
        'new_users':          new_users,
        'total_sessions':     total_sessions,
        'sessions_in_period': sessions_in_period,
        'active_institutions': active_insts,
    }), 200


@platform_bp.route('/analytics/groq-trend', methods=['GET'])
@require_role('platform_admin')
def groq_trend():
    """AI/Groq usage per day — last N days, all institutions combined (from AIUsageLog)."""
    from app.models.ai_usage import AIUsageLog
    days = _safe_int(request.args.get('days'), 7, 1, 90)
    cutoff = datetime.utcnow() - timedelta(days=days)
    day_col = func.date(AIUsageLog.created_at)
    rows = (
        db.session.query(day_col, func.count(AIUsageLog.id))
        .filter(AIUsageLog.created_at >= cutoff)
        .group_by(day_col)
        .order_by(day_col.asc())
        .all()
    )
    trend = [{'date': str(r[0]), 'total': int(r[1])} for r in rows]
    return jsonify({'days': days, 'trend': trend}), 200




@platform_bp.route('/analytics/sessions-trend', methods=['GET'])
@require_role('platform_admin')
def sessions_trend():
    """Daily session count — last N days."""
    days = _safe_int(request.args.get('days'), 14, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)
    activity_ts = func.coalesce(LabSession.started_at, LabSession.scheduled_at)
    rows = db.session.query(
        func.date(activity_ts).label('day'),
        func.count(LabSession.id).label('count')
    ).filter(activity_ts >= since).group_by(
        func.date(activity_ts)
    ).order_by('day').all()
    return jsonify({'trend': [{'date': str(r[0]), 'sessions': r[1]} for r in rows]}), 200


@platform_bp.route('/analytics/peak-usage', methods=['GET'])
@require_role('platform_admin')
def peak_usage():
    """Hour-of-day distribution of sessions — for infra capacity planning."""
    # Peak demand: the hour a session actually ran, or the hour it was scheduled
    # for when it never launched. coalesce also removes the NULL bucket that
    # used to make int(None) 500 the endpoint.
    _hour = func.extract('hour', func.coalesce(LabSession.started_at, LabSession.scheduled_at))
    rows = db.session.query(
        _hour.label('hour'),
        func.count(LabSession.id).label('count')
    ).filter(_hour.isnot(None)).group_by('hour').order_by('hour').all()
    return jsonify({
        'peak_by_hour': [{'hour': int(r[0]), 'sessions': r[1]} for r in rows],
    }), 200


@platform_bp.route('/analytics/cross-institution', methods=['GET'])
@require_role('platform_admin')
def cross_institution_analytics():
    """Compare institutions by session count, user count, avg sessions per student."""
    rows = db.session.query(
        Institution.id,
        Institution.name,
        Institution.plan,
        func.count(func.distinct(User.id)).label('users'),
        func.count(func.distinct(LabSession.id)).label('sessions'),
    ).outerjoin(User, User.institution_id == Institution.id
    ).outerjoin(LabSession, LabSession.institution_id == Institution.id
    ).group_by(Institution.id).all()

    results = []
    for r in rows:
        sessions_per_user = round(r[4] / r[3], 2) if r[3] > 0 else 0
        results.append({
            'id':                r[0],
            'name':              r[1],
            'plan':              r[2],
            'users':             r[3],
            'sessions':          r[4],
            'sessions_per_user': sessions_per_user,
        })
    results.sort(key=lambda x: x['sessions'], reverse=True)
    return jsonify({'institutions': results}), 200


@platform_bp.route('/analytics/ai-usage/cross-institution', methods=['GET'])
@require_role('platform_admin')
def cross_institution_ai_usage():
    """
    Platform roll-up of AI consumption per institution + platform-level unscoped calls.
    Includes calls, tokens, estimated spend, failure rate, avg latency, plan quota & utilization.
    """
    from sqlalchemy import case
    from app.institution.quota import get_plan_spec

    days = _safe_int(request.args.get('days'), 30, 1, 365)
    since = datetime.utcnow() - timedelta(days=days)

    rows = db.session.query(
        AIUsageLog.institution_id,
        func.count(AIUsageLog.id).label('calls'),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0).label('tokens'),
        func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0).label('cost'),
        func.coalesce(func.sum(case((AIUsageLog.success == False, 1), else_=0)), 0).label('failed_calls'),
        func.coalesce(func.avg(AIUsageLog.latency_ms), 0).label('avg_latency_ms'),
    ).filter(
        AIUsageLog.created_at >= since,
    ).group_by(AIUsageLog.institution_id).all()

    feature_rows = db.session.query(
        AIUsageLog.institution_id,
        AIUsageLog.feature,
        func.count(AIUsageLog.id).label('calls'),
    ).filter(
        AIUsageLog.created_at >= since,
    ).group_by(AIUsageLog.institution_id, AIUsageLog.feature).all()

    by_inst_feature = {}
    for iid, feature, calls in feature_rows:
        by_inst_feature.setdefault(iid, {})[feature] = int(calls or 0)

    inst = {i.id: i for i in Institution.query.all()}
    results = []
    platform_unscoped = {
        'calls': 0, 'tokens': 0, 'cost_usd': 0.0,
        'failed_calls': 0, 'failure_rate_pct': 0.0, 'avg_latency_ms': 0, 'by_feature': {},
    }

    for iid, calls, tokens, cost, failed_calls, avg_lat in rows:
        calls_i = int(calls or 0)
        tokens_i = int(tokens or 0)
        failed_i = int(failed_calls or 0)
        fail_rate = round((failed_i / calls_i) * 100, 1) if calls_i > 0 else 0.0
        avg_lat_i = int(round(float(avg_lat or 0)))

        if iid is None:
            platform_unscoped = {
                'calls': calls_i,
                'tokens': tokens_i,
                'cost_usd': round(float(cost or 0), 4),
                'failed_calls': failed_i,
                'failure_rate_pct': fail_rate,
                'avg_latency_ms': avg_lat_i,
                'by_feature': by_inst_feature.get(None, {}),
            }
            continue

        inst_obj = inst.get(iid)
        plan_key = inst_obj.plan if inst_obj else 'free'
        spec = get_plan_spec(plan_key)
        monthly_quota = int(spec.get('ai_tokens_monthly') or 0)
        daily_limit = int(
            (inst_obj.groq_limit_override if inst_obj and inst_obj.groq_limit_override else None)
            or spec.get('groq_daily_default') or 0
        )
        util_pct = round((tokens_i / monthly_quota) * 100, 1) if monthly_quota > 0 else 0.0

        results.append({
            'institution_id':      iid,
            'name':                inst_obj.name if inst_obj else 'Deleted institution',
            'plan':                inst_obj.plan if inst_obj else '—',
            'calls':               calls_i,
            'tokens':              tokens_i,
            'cost_usd':            round(float(cost or 0), 4),
            'failed_calls':        failed_i,
            'failure_rate_pct':    fail_rate,
            'avg_latency_ms':      avg_lat_i,
            'monthly_token_quota': monthly_quota,
            'groq_daily_limit':    daily_limit,
            'utilization_pct':     util_pct,
            'by_feature':          by_inst_feature.get(iid, {}),
        })

    seen_ids = {r['institution_id'] for r in results}
    for iid, i in inst.items():
        if iid not in seen_ids:
            spec = get_plan_spec(i.plan)
            monthly_quota = int(spec.get('ai_tokens_monthly') or 0)
            daily_limit = int(i.groq_limit_override or spec.get('groq_daily_default') or 0)
            results.append({
                'institution_id':      iid,
                'name':                i.name,
                'plan':                i.plan,
                'calls':               0,
                'tokens':              0,
                'cost_usd':            0.0,
                'failed_calls':        0,
                'failure_rate_pct':    0.0,
                'avg_latency_ms':      0,
                'monthly_token_quota': monthly_quota,
                'groq_daily_limit':    daily_limit,
                'utilization_pct':     0.0,
                'by_feature':          {},
            })

    results.sort(key=lambda x: x['tokens'], reverse=True)
    return jsonify({
        'days': days,
        'institutions': results,
        'platform_unscoped': platform_unscoped,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 5. PLATFORM CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/config', methods=['GET'])
@require_role('platform_admin')
def get_config():
    """Get all platform config keys."""
    rows = PlatformConfig.query.order_by(PlatformConfig.key).all()
    # Merge with defaults for keys not yet in DB
    config = dict(PlatformConfig.DEFAULTS)
    config.update({r.key: r.value for r in rows})
    return jsonify({'config': config}), 200


@platform_bp.route('/config', methods=['PATCH'])
@require_role('platform_admin')
def update_config():
    """Update only the documented numeric quota keys; reject partial bad writes."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({'error': 'Request body must be a non-empty object.'}), 400
    unknown = sorted(set(data) - set(_NUMERIC_CONFIG_LIMITS))
    if unknown:
        return jsonify({'error': f'Unsupported configuration keys: {", ".join(unknown)}'}), 400

    normalized = {}
    for key, value in data.items():
        if isinstance(value, bool):
            return jsonify({'error': f'{key} must be a non-negative integer.'}), 400
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return jsonify({'error': f'{key} must be a non-negative integer.'}), 400
        if str(value).strip() != str(parsed) or not 0 <= parsed <= _NUMERIC_CONFIG_LIMITS[key]:
            return jsonify({'error': f'{key} must be between 0 and {_NUMERIC_CONFIG_LIMITS[key]}.'}), 400
        normalized[key] = str(parsed)

    for key, value in normalized.items():
        PlatformConfig.set(key, value, updated_by=g.user_id)
    _audit_platform('admin.platform.quotas_update', 'platform_config', None,
                    f'Updated platform quota keys: {", ".join(sorted(normalized))}.', severity='high')
    db.session.commit()
    return jsonify({'updated': sorted(normalized)}), 200


@platform_bp.route('/config/maintenance/status', methods=['GET'])
def maintenance_status():
    """Public, read-only state used to display maintenance notices before login."""
    return jsonify({
        'enabled': str(PlatformConfig.get('maintenance_mode', 'false')).lower() == 'true',
        'message': PlatformConfig.get('maintenance_message', ''),
    }), 200


@platform_bp.route('/config/maintenance', methods=['POST'])
@require_role('platform_admin')
def set_maintenance():
    """Enable or disable maintenance notices for connected users."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('enabled'), bool):
        return jsonify({'error': 'enabled must be a boolean.'}), 400
    if 'message' in data and (not isinstance(data['message'], str) or len(data['message']) > 500):
        return jsonify({'error': 'message must be text up to 500 characters.'}), 400
    enabled = data['enabled']
    message = data.get('message', PlatformConfig.get('maintenance_message', ''))

    PlatformConfig.set('maintenance_mode', 'true' if enabled else 'false', g.user_id)
    PlatformConfig.set('maintenance_message', message, g.user_id)
    _audit_platform('admin.platform.maintenance', 'platform_config', 'maintenance_mode',
                    f'Maintenance notice {"enabled" if enabled else "disabled"}.', severity='high')
    db.session.commit()

    from app.extensions import socketio
    socketio.emit('maintenance_mode', {'enabled': enabled, 'message': message})
    return jsonify({'maintenance_mode': enabled, 'message': message}), 200


@platform_bp.route('/config/features', methods=['GET'])
@require_role('platform_admin')
def feature_flags():
    """Get all boolean feature flags."""
    flag_keys = ['ai_hints_enabled', 'code_execution_enabled', 'allow_self_registration']
    flags = {k: PlatformConfig.get(k, 'true') == 'true' for k in flag_keys}
    return jsonify({'features': flags}), 200


@platform_bp.route('/config/features/<flag>', methods=['PATCH'])
@require_role('platform_admin')
def toggle_feature(flag):
    """Toggle a feature flag on/off. Body: { "enabled": true }"""
    allowed = {'ai_hints_enabled', 'code_execution_enabled', 'allow_self_registration'}
    if flag not in allowed:
        return jsonify({'error': f'Unknown flag. Allowed: {list(allowed)}'}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('enabled'), bool):
        return jsonify({'error': 'enabled must be a boolean.'}), 400
    enabled = data['enabled']
    PlatformConfig.set(flag, 'true' if enabled else 'false', g.user_id)
    _audit_platform('admin.platform.feature_toggle', 'platform_config', flag,
                    f'{flag} set to {enabled}.', severity='high')
    db.session.commit()
    return jsonify({'flag': flag, 'enabled': enabled}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 6. GLOBAL BILLING, PLAN CATALOG & PAYMENT GATEWAYS
# ══════════════════════════════════════════════════════════════════════════════

def _ensure_plan_catalog_seeded():
    from sqlalchemy.exc import IntegrityError
    from app.models.plan_catalog import PlanTier, seed_default_plan_tiers
    if PlanTier.query.count() == 0:
        try:
            seed_default_plan_tiers()
        except IntegrityError:
            db.session.rollback()


def _ensure_gateways_seeded():
    from sqlalchemy.exc import IntegrityError
    from app.models.plan_catalog import PaymentGatewayConfig, seed_default_gateways
    if PaymentGatewayConfig.query.count() == 0:
        try:
            seed_default_gateways()
        except IntegrityError:
            db.session.rollback()


@platform_bp.route('/billing/plans', methods=['GET'])
@require_role('platform_admin')
def list_billing_plans():
    """List all PlanTier entries (auto-seeds defaults if empty). Supports ?scope=institution|individual."""
    from app.models.plan_catalog import PlanTier
    _ensure_plan_catalog_seeded()
    scope = (request.args.get('scope') or '').strip().lower()
    q = PlanTier.query
    if scope in ('institution', 'individual'):
        q = q.filter_by(scope=scope)
    rows = q.order_by(PlanTier.scope.asc(), PlanTier.sort_order.asc(), PlanTier.created_at.asc()).all()
    return jsonify({'plans': [r.to_dict() for r in rows]}), 200


@platform_bp.route('/billing/plans', methods=['POST'])
@require_role('platform_admin')
def create_billing_plan():
    """Create a new PlanTier (institution or individual)."""
    from app.models.plan_catalog import PlanTier
    _ensure_plan_catalog_seeded()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    scope = str(data.get('scope') or 'institution').strip().lower()
    if scope not in ('institution', 'individual'):
        return jsonify({'error': 'scope must be institution or individual.'}), 400

    key = str(data.get('key') or '').strip().lower()
    if not key or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{1,48}', key):
        return jsonify({'error': 'key must be 2-49 lowercase alphanumeric, underscore, or hyphen characters.'}), 400
    if PlanTier.query.filter_by(scope=scope, key=key).first():
        return jsonify({'error': f'Plan with key "{key}" already exists in scope "{scope}".'}), 409

    name = str(data.get('name') or '').strip()[:100]
    if not name:
        return jsonify({'error': 'name is required.'}), 400

    price_monthly = data.get('price_monthly')
    if price_monthly is not None:
        price_monthly, ok = _parse_finite_float(price_monthly, lo=0.0, hi=100_000_000.0)
        if not ok:
            return jsonify({'error': 'price_monthly must be a finite non-negative number or null.'}), 400

    price_yearly = data.get('price_yearly')
    if price_yearly is not None:
        price_yearly, ok = _parse_finite_float(price_yearly, lo=0.0, hi=100_000_000.0)
        if not ok:
            return jsonify({'error': 'price_yearly must be a finite non-negative number or null.'}), 400

    parsed_limits = {}
    for int_field in ('students_limit', 'instructors_limit', 'subjects_limit'):
        raw_lim = data.get(int_field)
        if raw_lim is None:
            parsed_limits[int_field] = None
        else:
            iv, ok = _parse_nonneg_int(raw_lim, hi=10_000_000)
            if not ok:
                return jsonify({'error': f'{int_field} must be a non-negative integer or null.'}), 400
            parsed_limits[int_field] = iv

    compute_fields, compute_err = _parse_compute_fields(data)
    if compute_err:
        return jsonify({'error': compute_err}), 400

    features = data.get('features') if isinstance(data.get('features'), list) else []
    tier = PlanTier(
        key=key,
        scope=scope,
        name=name,
        description=str(data.get('description') or '').strip(),
        price_monthly=price_monthly,
        price_yearly=price_yearly,
        currency=str(data.get('currency') or 'INR').strip().upper()[:10],
        price_label=(str(data.get('price_label')).strip()[:50] if data.get('price_label') else None),
        students_limit=parsed_limits['students_limit'],
        instructors_limit=parsed_limits['instructors_limit'],
        subjects_limit=parsed_limits['subjects_limit'],
        ai_daily_calls=_safe_int(data.get('ai_daily_calls'), 50, 0, 1_000_000),
        ai_tokens_monthly=_safe_int(data.get('ai_tokens_monthly'), 500_000, 0, 1_000_000_000),
        features_json=_json.dumps([str(f) for f in features]),
        is_public=bool(data.get('is_public', True)),
        is_active=bool(data.get('is_active', True)),
        sort_order=_safe_int(data.get('sort_order'), 0, 0, 10_000),
    )
    for k, v in compute_fields.items():
        if hasattr(tier, k):
            setattr(tier, k, v)
    db.session.add(tier)
    db.session.flush()
    _audit_platform('admin.billing.plan_tier_create', 'plan_tier', tier.id,
                    f'Created plan tier {tier.key} ({tier.scope}).', severity='medium')
    db.session.commit()
    return jsonify({'message': f'Plan tier "{tier.key}" created.', 'plan': tier.to_dict()}), 201


@platform_bp.route('/billing/plans/<plan_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_billing_plan(plan_id):
    """Update a PlanTier by id (or key)."""
    from app.models.plan_catalog import PlanTier
    tier = PlanTier.query.get(plan_id) or PlanTier.query.filter_by(scope='institution', key=plan_id).first()
    if not tier:
        return jsonify({'error': 'Plan tier not found.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    if 'scope' in data:
        scope = str(data['scope'] or '').strip().lower()
        if scope not in ('institution', 'individual'):
            return jsonify({'error': 'scope must be institution or individual.'}), 400
        tier.scope = scope
    if 'name' in data and isinstance(data['name'], str) and data['name'].strip():
        tier.name = data['name'].strip()[:100]
    if 'description' in data and data['description'] is not None:
        tier.description = str(data['description']).strip()
    if 'price_monthly' in data:
        pm = data['price_monthly']
        if pm is None:
            tier.price_monthly = None
        else:
            val, ok = _parse_finite_float(pm, lo=0.0, hi=100_000_000.0)
            if not ok:
                return jsonify({'error': 'price_monthly must be a finite non-negative number or null.'}), 400
            tier.price_monthly = val
    if 'price_yearly' in data:
        py = data['price_yearly']
        if py is None:
            tier.price_yearly = None
        else:
            val, ok = _parse_finite_float(py, lo=0.0, hi=100_000_000.0)
            if not ok:
                return jsonify({'error': 'price_yearly must be a finite non-negative number or null.'}), 400
            tier.price_yearly = val
    if 'currency' in data and isinstance(data['currency'], str) and data['currency'].strip():
        tier.currency = data['currency'].strip().upper()[:10]
    if 'price_label' in data:
        tier.price_label = str(data['price_label']).strip()[:50] if data['price_label'] else None
    for int_field in ('students_limit', 'instructors_limit', 'subjects_limit'):
        if int_field in data:
            val = data[int_field]
            if val is None:
                setattr(tier, int_field, None)
            else:
                iv, ok = _parse_nonneg_int(val, hi=10_000_000)
                if not ok:
                    return jsonify({'error': f'{int_field} must be a non-negative integer or null.'}), 400
                setattr(tier, int_field, iv)
    if 'ai_daily_calls' in data:
        tier.ai_daily_calls = _safe_int(data['ai_daily_calls'], tier.ai_daily_calls, 0, 1_000_000)
    if 'ai_tokens_monthly' in data:
        tier.ai_tokens_monthly = _safe_int(data['ai_tokens_monthly'], tier.ai_tokens_monthly, 0, 1_000_000_000)
    if 'features' in data and isinstance(data['features'], list):
        tier.features_json = _json.dumps([str(f) for f in data['features']])
    if 'is_public' in data:
        tier.is_public = bool(data['is_public'])
    if 'is_active' in data:
        tier.is_active = bool(data['is_active'])
    if 'sort_order' in data:
        tier.sort_order = _safe_int(data['sort_order'], tier.sort_order, 0, 10_000)

    compute_fields, compute_err = _parse_compute_fields(data)
    if compute_err:
        return jsonify({'error': compute_err}), 400
    for k, v in compute_fields.items():
        if hasattr(tier, k):
            setattr(tier, k, v)

    _audit_platform('admin.billing.plan_tier_update', 'plan_tier', tier.id,
                    f'Updated plan tier {tier.key}.', severity='medium')
    db.session.commit()
    return jsonify({'message': f'Plan tier "{tier.key}" updated.', 'plan': tier.to_dict()}), 200


@platform_bp.route('/billing/plans/<plan_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_billing_plan(plan_id):
    """Delete (or deactivate) a PlanTier if no active institution is assigned to it."""
    from app.models.plan_catalog import PlanTier
    tier = PlanTier.query.get(plan_id) or PlanTier.query.filter_by(scope='institution', key=plan_id).first()
    if not tier:
        return jsonify({'error': 'Plan tier not found.'}), 404

    from app.models.certificates import UserSubscription
    in_use = Institution.query.filter_by(plan=tier.key).count() if tier.scope == 'institution' else UserSubscription.query.filter_by(plan_key=tier.key).count()
    if in_use > 0:
        return jsonify({
            'error': f'Cannot delete plan "{tier.key}" while {in_use} institution(s) are on it. Reassign or deactivate instead.'
        }), 409

    key = tier.key
    tid = tier.id
    db.session.delete(tier)
    _audit_platform('admin.billing.plan_tier_delete', 'plan_tier', tid,
                    f'Deleted plan tier {key}.', severity='high')
    db.session.commit()
    return jsonify({'message': f'Plan tier "{key}" deleted.'}), 200


@platform_bp.route('/billing/summary', methods=['GET'])
@require_role('platform_admin')
def billing_summary():
    """Global SaaS revenue & billing KPI summary: MRR, ARR, invoices, plan mix, expiring trials."""
    _ensure_plan_catalog_seeded()
    from app.models.plan_catalog import PlanTier
    now = datetime.utcnow()
    soon = now + timedelta(days=14)

    tiers = {t.key: t for t in PlanTier.query.filter_by(scope='institution').all()}

    plan_key_expr = func.lower(func.coalesce(Institution.plan, 'free'))
    plan_dist_rows = db.session.query(
        plan_key_expr, func.count(Institution.id)
    ).group_by(plan_key_expr).all()
    plan_distribution = {str(k): int(v or 0) for k, v in plan_dist_rows}
    total_institutions = sum(plan_distribution.values())

    expiring_trials = int(
        db.session.query(func.count(Institution.id)).filter(
            Institution.subscription_status == 'trialing',
            Institution.trial_ends_at.isnot(None),
            Institution.trial_ends_at >= now,
            Institution.trial_ends_at <= soon,
        ).scalar() or 0
    )

    cycle_expr = func.lower(func.coalesce(Institution.billing_cycle, 'monthly'))
    mrr_rows = db.session.query(
        plan_key_expr, cycle_expr, func.count(Institution.id)
    ).filter(
        Institution.is_active.is_(True),
        func.coalesce(Institution.subscription_status, 'active') == 'active',
    ).group_by(plan_key_expr, cycle_expr).all()

    mrr_by_currency = {}
    billed_institutions = 0
    for pkey, cycle, cnt in mrr_rows:
        tier = tiers.get(str(pkey))
        if tier and tier.price_monthly is not None:
            unit_mrr = (float(tier.price_yearly) / 12.0) if (cycle == 'yearly' and tier.price_yearly is not None) else float(tier.price_monthly)
            cur_code = _normalize_currency(getattr(tier, 'currency', None) or 'INR')
            mrr_by_currency[cur_code] = round(mrr_by_currency.get(cur_code, 0.0) + unit_mrr * int(cnt or 0), 2)
            if unit_mrr > 0:
                billed_institutions += int(cnt or 0)
    mrr = mrr_by_currency.get('INR', 0.0)

    is_overdue_expr = db.and_(
        Invoice.status == 'pending',
        Invoice.due_date.isnot(None),
        Invoice.due_date < now,
    )
    inv_rows = db.session.query(
        Invoice.currency,
        func.coalesce(func.sum(db.case((Invoice.status == 'paid', Invoice.amount), else_=0.0)), 0.0),
        func.coalesce(func.sum(db.case((Invoice.status == 'pending', Invoice.amount), else_=0.0)), 0.0),
        func.coalesce(func.sum(db.case((is_overdue_expr, Invoice.amount), else_=0.0)), 0.0),
        func.coalesce(func.sum(db.case((is_overdue_expr, 1), else_=0)), 0),
    ).group_by(Invoice.currency).all()

    by_currency = {}
    collected_total = 0.0
    pending_total = 0.0
    overdue_total = 0.0
    overdue_count = 0
    for cur_raw, c_paid, c_pend, c_over, c_over_cnt in inv_rows:
        cur_code = _normalize_currency(cur_raw)
        bucket = by_currency.setdefault(cur_code, {
            'collected_total': 0.0,
            'pending_total': 0.0,
            'overdue_total': 0.0,
            'overdue_count': 0,
        })
        bucket['collected_total'] = round(bucket['collected_total'] + float(c_paid or 0.0), 2)
        bucket['pending_total'] = round(bucket['pending_total'] + float(c_pend or 0.0), 2)
        bucket['overdue_total'] = round(bucket['overdue_total'] + float(c_over or 0.0), 2)
        bucket['overdue_count'] += int(c_over_cnt or 0)
        if cur_code == 'INR':
            collected_total += float(c_paid or 0.0)
            pending_total += float(c_pend or 0.0)
            overdue_total += float(c_over or 0.0)
        overdue_count += int(c_over_cnt or 0)

    from app.models.certificates import UserSubscription
    ind_tiers = {t.key: t for t in PlanTier.query.filter_by(scope='individual', is_active=True).all()}
    ind_subs = UserSubscription.query.filter(
        UserSubscription.status == 'active',
        db.or_(UserSubscription.current_period_end.is_(None), UserSubscription.current_period_end > now),
    ).all()
    ind_mrr_by_currency = {}
    ind_dist = {}
    for usub in ind_subs:
        pk = {'individual_free': 'basic', 'free': 'basic', 'individual_pro': 'pro', 'individual_ultra': 'ultimate'}.get((usub.plan_key or 'basic').lower(), (usub.plan_key or 'basic').lower())
        ind_dist[pk] = ind_dist.get(pk, 0) + 1
        t = ind_tiers.get((usub.plan_key or '').lower()) or ind_tiers.get(pk)
        if t:
            cur_code = _normalize_currency(getattr(t, 'currency', None) or 'INR')
            if usub.billing_cycle == 'yearly' and t.price_yearly is not None:
                unit_mrr = float(t.price_yearly) / 12.0
            else:
                unit_mrr = float(t.price_monthly or 0.0)
            ind_mrr_by_currency[cur_code] = round(ind_mrr_by_currency.get(cur_code, 0.0) + unit_mrr, 2)
    ind_mrr = ind_mrr_by_currency.get('INR', 0.0)

    total_mrr_by_currency = {}
    for cur_code in set(mrr_by_currency.keys()) | set(ind_mrr_by_currency.keys()):
        total_mrr_by_currency[cur_code] = round(
            mrr_by_currency.get(cur_code, 0.0) + ind_mrr_by_currency.get(cur_code, 0.0), 2
        )
    arr_by_currency = {cur: round(val * 12, 2) for cur, val in total_mrr_by_currency.items()}
    total_mrr_inr = total_mrr_by_currency.get('INR', 0.0)
    return jsonify({
        'individual_mrr': round(ind_mrr, 2),
        'individual_mrr_by_currency': ind_mrr_by_currency,
        'individual_active_count': len(ind_subs),
        'individual_plan_distribution': ind_dist,
        'mrr': round(mrr, 2),
        'mrr_by_currency': total_mrr_by_currency,
        'institution_mrr_by_currency': mrr_by_currency,
        'arr_by_currency': arr_by_currency,
        'billed_institutions': billed_institutions,
        'arr': round(total_mrr_inr * 12, 2),
        'collected_total': round(collected_total, 2),
        'pending_total': round(pending_total, 2),
        'overdue_total': round(overdue_total, 2),
        'overdue_count': overdue_count,
        'by_currency': by_currency,
        'plan_distribution': plan_distribution,
        'expiring_trials_count': expiring_trials,
        'total_institutions': total_institutions,
        'currency': 'INR',
    }), 200


@platform_bp.route('/billing/invoices', methods=['GET'])
@require_role('platform_admin')
def global_billing_invoices():
    """Paginated global cross-tenant invoice ledger with status, institution, search, and overdue filters."""
    status_filter = (request.args.get('status') or '').strip().lower()
    scope_filter = (request.args.get('scope') or 'all').strip().lower()
    institution_id = (request.args.get('institution_id') or '').strip()
    search = (request.args.get('search') or '').strip()
    overdue_only = str(request.args.get('overdue_only') or '').strip().lower() in ('true', '1', 'yes')
    page = _safe_int(request.args.get('page'), 1, 1, 100000)
    per_page = _safe_int(request.args.get('per_page'), 25, 1, 100)

    q = Invoice.query
    if scope_filter == 'institution':
        q = q.filter(db.or_(Invoice.billing_scope == 'institution', db.and_(Invoice.billing_scope.is_(None), Invoice.institution_id.isnot(None))))
    elif scope_filter == 'individual':
        q = q.filter(db.or_(Invoice.billing_scope == 'individual', Invoice.user_id.isnot(None)))
    if status_filter and status_filter != 'all':
        q = q.filter(Invoice.status == status_filter)
    if institution_id:
        q = q.filter(Invoice.institution_id == institution_id)
    if overdue_only:
        q = q.filter(Invoice.status == 'pending', Invoice.due_date.isnot(None), Invoice.due_date < datetime.utcnow())
    if search:
        like = f'%{search}%'
        matching_inst_ids = [
            row.id for row in Institution.query.with_entities(Institution.id).filter(
                db.or_(Institution.name.ilike(like), Institution.code.ilike(like))
            ).all()
        ]
        matching_user_ids = [
            row.id for row in User.query.with_entities(User.id).filter(
                db.or_(User.full_name.ilike(like), User.email.ilike(like))
            ).all()
        ]
        conds = [
            Invoice.invoice_number.ilike(like),
            Invoice.plan.ilike(like),
        ]
        if matching_inst_ids:
            conds.append(Invoice.institution_id.in_(matching_inst_ids))
        if matching_user_ids:
            conds.append(Invoice.user_id.in_(matching_user_ids))
        q = q.filter(db.or_(*conds))

    total = q.count()
    paginated = q.order_by(Invoice.billing_date.desc(), Invoice.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    inst_ids = {inv.institution_id for inv in paginated.items if inv.institution_id}
    inst_map = {
        i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()
    } if inst_ids else {}

    now = datetime.utcnow()
    items = []
    for inv in paginated.items:
        d = inv.to_dict()
        if inv.institution_id:
            d['institution_name'] = inst_map.get(inv.institution_id, 'Unknown')
        else:
            d['institution_name'] = None
        d['is_overdue'] = bool(inv.status == 'pending' and inv.due_date and inv.due_date < now)
        items.append(d)

    return jsonify({
        'invoices': items,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, paginated.pages),
        'scope': scope_filter,
    }), 200


@platform_bp.route('/billing/trials/<iid>/extend', methods=['POST'])
@require_role('platform_admin')
def extend_institution_trial(iid):
    """Extend an institution's trial_ends_at and set subscription_status='trialing'."""
    inst = Institution.query.get_or_404(iid)
    if not inst.is_active or (getattr(inst, 'subscription_status', None) or '').lower() == 'suspended':
        return jsonify({'error': 'Cannot extend trial for an inactive or suspended institution.'}), 409
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    days = _safe_int(data.get('days'), 14, 1, 365)
    now = datetime.utcnow()
    base = inst.trial_ends_at if (inst.trial_ends_at and inst.trial_ends_at > now) else now
    inst.trial_ends_at = base + timedelta(days=days)
    inst.subscription_status = 'trialing'

    reason = str(data.get('reason') or '').strip()[:500]
    detail = f'Extended trial for {inst.name} by {days} day(s) to {inst.trial_ends_at.strftime("%Y-%m-%d")}.'
    if reason:
        detail += f' Reason: {reason}'
    _audit_platform('admin.billing.trial_extend', 'institution', inst.id, detail, severity='medium')
    db.session.commit()
    return jsonify({
        'message': f'Trial extended by {days} days.',
        'institution_id': inst.id,
        'subscription_status': inst.subscription_status,
        'trial_ends_at': inst.trial_ends_at.isoformat(),
    }), 200


@platform_bp.route('/billing/gateways', methods=['GET'])
@require_role('platform_admin')
def list_payment_gateways():
    """List configured payment gateway metadata (masked hints only, no live SDK calls)."""
    from app.models.plan_catalog import PaymentGatewayConfig
    _ensure_gateways_seeded()
    rows = PaymentGatewayConfig.query.order_by(PaymentGatewayConfig.provider.asc()).all()
    gateways = []
    for r in rows:
        d = r.to_dict()
        if r.provider == 'manual':
            instr = None
            if hasattr(r, 'config_json') and r.config_json:
                try:
                    cfg = _json.loads(r.config_json)
                    if isinstance(cfg, dict) and cfg.get('manual_instructions') is not None:
                        instr = cfg.get('manual_instructions')
                except (ValueError, TypeError):
                    instr = None
            if instr is None:
                instr = d.get('manual_instructions') or PlatformConfig.get('payment_manual_instructions', '') or ''
            d['manual_instructions'] = instr
            d['payment_instructions'] = instr
        gateways.append(d)
    return jsonify({'gateways': gateways}), 200


@platform_bp.route('/billing/gateways', methods=['PATCH'])
@require_role('platform_admin')
def update_payment_gateway():
    """Update a payment gateway configuration (Stripe / Razorpay / Manual). Never returns raw secrets."""
    from app.models.plan_catalog import PaymentGatewayConfig
    _ensure_gateways_seeded()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    provider = str(data.get('provider') or '').strip().lower()
    if provider not in ('stripe', 'razorpay', 'manual'):
        return jsonify({'error': 'provider must be stripe, razorpay, or manual.'}), 400

    gw = PaymentGatewayConfig.query.filter_by(provider=provider).first()
    if not gw:
        return jsonify({'error': f'Gateway "{provider}" not found.'}), 404

    if 'display_name' in data and isinstance(data['display_name'], str) and data['display_name'].strip():
        gw.display_name = data['display_name'].strip()[:80]

    new_enabled = bool(data['is_enabled']) if 'is_enabled' in data else bool(gw.is_enabled)
    new_mode = gw.mode
    if 'mode' in data:
        mode = str(data['mode'] or '').strip().lower()
        if mode not in ('test', 'live'):
            return jsonify({'error': 'mode must be test or live.'}), 400
        new_mode = mode
    # Always derive has_secret_configured server-side; never trust client payload.
    new_has_secret = _gateway_has_secret_configured(provider)

    if provider in ('stripe', 'razorpay') and new_enabled and new_mode == 'live' and not new_has_secret:
        return jsonify({
            'error': f'Cannot enable {provider} in live mode without a configured secret key.'
        }), 400

    gw.is_enabled = new_enabled
    gw.mode = new_mode
    gw.has_secret_configured = new_has_secret

    if 'public_key_hint' in data:
        raw_hint = data['public_key_hint']
        if raw_hint is None or str(raw_hint).strip() == '':
            gw.public_key_hint = None
        else:
            s = str(raw_hint).strip()
            # Always mask if caller passes an unmasked long key
            gw.public_key_hint = (f'{s[:6]}...{s[-4:]}' if len(s) > 16 and '...' not in s and '•' not in s else s[:120])
    if 'webhook_url' in data:
        raw_wh = data['webhook_url']
        wh = str(raw_wh).strip()[:300] if raw_wh else ''
        if wh and not (
            wh.startswith('https://')
            or wh.startswith('http://localhost:')
            or wh.startswith('http://localhost/')
            or wh == 'http://localhost'
        ):
            return jsonify({'error': 'webhook_url must be empty, start with https://, or target http://localhost.'}), 400
        gw.webhook_url = wh or None
    if 'supported_currencies' in data and isinstance(data['supported_currencies'], list):
        gw.supported_currencies = _json.dumps([str(c).strip().upper()[:10] for c in data['supported_currencies'] if c])

    manual_instructions_out = None
    if provider == 'manual' and ('manual_instructions' in data or 'payment_instructions' in data):
        raw_instr = data['manual_instructions'] if 'manual_instructions' in data else data['payment_instructions']
        if raw_instr is not None and not isinstance(raw_instr, str):
            return jsonify({'error': 'manual_instructions must be text or null.'}), 400
        instr = raw_instr.strip()[:4000] if isinstance(raw_instr, str) else ''
        if hasattr(gw, 'config_json'):
            try:
                cfg = _json.loads(gw.config_json) if gw.config_json else {}
                if not isinstance(cfg, dict):
                    cfg = {}
            except (ValueError, TypeError):
                cfg = {}
            cfg['manual_instructions'] = instr
            gw.config_json = _json.dumps(cfg)
        else:
            PlatformConfig.set('payment_manual_instructions', instr, updated_by=g.user_id)
        manual_instructions_out = instr

    gw.updated_by = g.user_id

    _audit_platform('admin.billing.gateway_update', 'payment_gateway', gw.id,
                    f'Updated payment gateway {provider} (enabled={gw.is_enabled}, mode={gw.mode}).', severity='high')
    db.session.commit()
    gw_dict = gw.to_dict()
    if provider == 'manual':
        if manual_instructions_out is not None:
            instr_val = manual_instructions_out
        else:
            instr_val = None
            if hasattr(gw, 'config_json') and gw.config_json:
                try:
                    cfg = _json.loads(gw.config_json)
                    if isinstance(cfg, dict) and cfg.get('manual_instructions') is not None:
                        instr_val = cfg.get('manual_instructions')
                except (ValueError, TypeError):
                    instr_val = None
            if instr_val is None:
                instr_val = gw_dict.get('manual_instructions') or PlatformConfig.get('payment_manual_instructions', '') or ''
        gw_dict['manual_instructions'] = instr_val
        gw_dict['payment_instructions'] = instr_val
    return jsonify({'message': f'Gateway "{provider}" updated.', 'gateway': gw_dict}), 200


# ══════════════════════════════════════════════════════════════════════════════
# 7. MULTI-INSTITUTION HIERARCHY, CUSTOM LIMITS & AI POLICY OVERRIDES
# ══════════════════════════════════════════════════════════════════════════════

@platform_bp.route('/institutions/<iid>/ai-policy', methods=['GET'])
@require_role('platform_admin')
def get_institution_ai_policy(iid):
    """View an institution's AIPolicy (auto-creates default row if absent)."""
    from app.models.ai_usage import AIPolicy
    Institution.query.get_or_404(iid)
    policy = AIPolicy.get_or_create(iid, updated_by=g.user_id)
    db.session.commit()
    return jsonify({'ai_policy': policy.to_dict()}), 200


@platform_bp.route('/institutions/<iid>/ai-policy', methods=['PATCH'])
@require_role('platform_admin')
def update_institution_ai_policy(iid):
    """Override an institution's AIPolicy quotas and toggles."""
    from app.models.ai_usage import AIPolicy
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    policy = AIPolicy.get_or_create(iid, updated_by=g.user_id)

    for qfield in ('monthly_token_quota', 'daily_token_quota', 'per_student_daily_quota'):
        if qfield in data:
            val = data[qfield]
            if val is None:
                setattr(policy, qfield, None)
            else:
                try:
                    iv = int(val)
                    if iv < 0 or iv > 10_000_000_000:
                        raise ValueError
                    setattr(policy, qfield, iv)
                except (TypeError, ValueError):
                    return jsonify({'error': f'{qfield} must be a non-negative integer or null.'}), 400

    if 'hard_stop' in data:
        policy.hard_stop = bool(data['hard_stop'])
    if 'ai_enabled_global' in data:
        policy.ai_enabled_global = bool(data['ai_enabled_global'])
    if 'ai_enabled_students' in data:
        policy.ai_enabled_students = bool(data['ai_enabled_students'])
    if 'ai_enabled_instructors' in data:
        policy.ai_enabled_instructors = bool(data['ai_enabled_instructors'])
    if 'features_enabled' in data:
        fe = data['features_enabled']
        if isinstance(fe, dict):
            merged = policy.feature_flags()
            for k in AIPolicy.FEATURE_DEFAULTS:
                if k in fe:
                    merged[k] = bool(fe[k])
            policy.features_enabled = _json.dumps(merged)
        elif fe is None:
            policy.features_enabled = None
        else:
            return jsonify({'error': 'features_enabled must be an object or null.'}), 400

    policy.updated_by = g.user_id
    _audit_platform('admin.institution.ai_policy_update', 'ai_policy', inst.id,
                    f'Updated AI policy overrides for {inst.name}.', severity='high')
    db.session.commit()
    return jsonify({'message': f'AI policy updated for {inst.name}.', 'ai_policy': policy.to_dict()}), 200


@platform_bp.route('/institutions/<iid>/custom-limits', methods=['PATCH'])
@require_role('platform_admin')
def update_institution_custom_limits(iid):
    """Set enterprise custom limit overrides and optional parent_institution_id."""
    inst = Institution.query.get_or_404(iid)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    current_limits = inst.get_custom_limits()
    allowed_keys = ('students_limit', 'instructors_limit', 'subjects_limit', 'ai_daily_calls', 'ai_tokens_monthly', 'storage_gb')
    source_limits = data.get('custom_limits') if isinstance(data.get('custom_limits'), dict) else data
    updated_limits = dict(current_limits)
    for k in allowed_keys:
        if k in source_limits:
            val = source_limits[k]
            if val is None:
                updated_limits.pop(k, None)
            else:
                if isinstance(val, bool):
                    return jsonify({'error': f'{k} must be a non-negative number or null.'}), 400
                try:
                    num = float(val) if k == 'storage_gb' else int(val)
                    if not math.isfinite(float(num)) or num < 0:
                        raise ValueError
                    updated_limits[k] = num
                except (TypeError, ValueError):
                    return jsonify({'error': f'{k} must be a non-negative number or null.'}), 400

    compute_fields, compute_err = _parse_compute_fields(source_limits)
    if compute_err:
        return jsonify({'error': compute_err}), 400
    for k, v in compute_fields.items():
        if v is None:
            updated_limits.pop(k, None)
        else:
            updated_limits[k] = v

    inst.custom_limits_json = _json.dumps(updated_limits) if updated_limits else None

    if 'parent_institution_id' in data:
        pid = data['parent_institution_id']
        if pid is None or str(pid).strip() == '':
            inst.parent_institution_id = None
        else:
            pid = str(pid).strip()
            if pid == inst.id:
                return jsonify({'error': 'An institution cannot be its own parent.'}), 400
            parent = Institution.query.get(pid)
            if not parent:
                return jsonify({'error': 'parent_institution_id not found.'}), 404
            # Cycle detection: walk ancestor chain from proposed parent
            seen = {inst.id}
            cursor = parent
            while cursor is not None:
                if cursor.id in seen:
                    return jsonify({'error': 'Setting this parent_institution_id would create a cycle in the institution hierarchy.'}), 400
                seen.add(cursor.id)
                cursor = Institution.query.get(cursor.parent_institution_id) if cursor.parent_institution_id else None
            inst.parent_institution_id = pid

    _audit_platform('admin.institution.custom_limits_update', 'institution', inst.id,
                    f'Updated custom limits / hierarchy for {inst.name}.', severity='medium')
    db.session.commit()
    return jsonify({
        'message': f'Custom limits updated for {inst.name}.',
        'institution_id': inst.id,
        'parent_institution_id': inst.parent_institution_id,
        'custom_limits': inst.get_custom_limits(),
    }), 200


@platform_bp.route('/institutions/<iid>/campuses', methods=['GET'])
@require_role('platform_admin')
def list_institution_campuses(iid):
    """List child campus institutions belonging to a parent institution."""
    inst = Institution.query.get_or_404(iid)
    children = Institution.query.filter_by(parent_institution_id=iid).order_by(Institution.name.asc()).all()
    child_ids = [c.id for c in children]
    user_counts = {}
    if child_ids:
        user_counts = dict(
            db.session.query(User.institution_id, func.count(User.id))
            .filter(User.institution_id.in_(child_ids))
            .group_by(User.institution_id)
            .all()
        )
    campuses = []
    for c in children:
        d = c.to_dict()
        d['user_count'] = int(user_counts.get(c.id, 0))
        campuses.append(d)
    return jsonify({
        'parent_institution_id': inst.id,
        'parent_name': inst.name,
        'campuses': campuses,
        'count': len(campuses),
    }), 200


@platform_bp.route('/institutions/bulk-status', methods=['POST'])
@require_role('platform_admin')
def bulk_institution_status():
    """Bulk suspend or activate institutions. Requires a non-empty `reason` when suspending."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400

    inst_ids = data.get('institution_ids')
    if not isinstance(inst_ids, list) or not inst_ids:
        return jsonify({'error': 'institution_ids must be a non-empty array.'}), 400
    inst_ids = [str(i).strip() for i in inst_ids if str(i).strip()]
    if not inst_ids or len(inst_ids) > 200:
        return jsonify({'error': 'Provide between 1 and 200 institution_ids.'}), 400

    action = str(data.get('action') or '').strip().lower()
    if action not in ('suspend', 'activate'):
        return jsonify({'error': 'action must be suspend or activate.'}), 400

    reason = str(data.get('reason') or '').strip()[:500]
    if action == 'suspend' and not reason:
        return jsonify({'error': 'reason is required when suspending institutions.'}), 400

    rows = Institution.query.filter(Institution.id.in_(inst_ids)).all()
    if not rows:
        return jsonify({'error': 'No matching institutions found.'}), 404

    updated_ids = []
    for inst in rows:
        if action == 'suspend':
            inst.is_active = False
            inst.subscription_status = 'suspended'
        else:
            inst.is_active = True
            if inst.subscription_status == 'suspended':
                inst.subscription_status = 'active'
        updated_ids.append(inst.id)

    detail = f'Bulk {action} applied to {len(updated_ids)} institution(s).'
    if reason:
        detail += f' Reason: {reason}'
    _audit_platform(f'admin.institution.bulk_{action}', 'institution', None, detail, severity='high')
    db.session.commit()
    if action == 'suspend':
        try:
            from app.notifications import emit_session_revoked
            for iid in updated_ids:
                try:
                    emit_session_revoked(institution_id=iid)
                except Exception:
                    pass
        except ImportError:
            pass
    return jsonify({
        'message': detail,
        'action': action,
        'updated_count': len(updated_ids),
        'updated_ids': updated_ids,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# 7. PUBLIC PAYMENT WEBHOOKS (HMAC-verified, JWT-exempt)
# ══════════════════════════════════════════════════════════════════════════════

def _activate_plan_for_invoice(inv: Invoice, now: datetime):
    """Activate the institution or individual user subscription linked to a paid invoice."""
    cycle = (inv.billing_cycle or 'monthly').lower()
    period_days = 365 if cycle == 'yearly' else 30

    if inv.institution_id:
        inst = Institution.query.get(inv.institution_id)
        if inst:
            inst.subscription_status = 'active'
            inst.current_period_start = now
            inst.current_period_end = now + timedelta(days=period_days)
            inst.next_billing_date = inst.current_period_end.strftime('%d %b %Y')
            inst.plan_updated_at = now
            # Resolve plan key if invoice stores a plan name/key
            if inv.plan:
                try:
                    from app.models.plan_catalog import PlanTier
                    p_low = inv.plan.strip().lower()
                    tier = (
                        PlanTier.query.filter_by(scope='institution', key=p_low).first()
                        or PlanTier.query.filter(
                            PlanTier.scope == 'institution',
                            func.lower(PlanTier.name) == p_low,
                        ).first()
                    )
                    if tier:
                        inst.plan = tier.key
                except Exception:
                    pass

    if inv.user_id:
        from app.models.certificates import UserSubscription
        sub = UserSubscription.query.filter_by(user_id=inv.user_id).first()
        if not sub:
            sub = UserSubscription(user_id=inv.user_id)
            db.session.add(sub)
        if inv.plan:
            p_low = inv.plan.strip().lower()
            try:
                from app.models.plan_catalog import PlanTier
                tier = (
                    PlanTier.query.filter_by(scope='individual', key=p_low, is_active=True).first()
                    or PlanTier.query.filter(
                        PlanTier.scope == 'individual',
                        PlanTier.is_active.is_(True),
                        func.lower(PlanTier.name) == p_low,
                    ).first()
                )
                if tier:
                    sub.plan_key = tier.key
            except Exception:
                pass
        sub.status = 'active'
        sub.billing_cycle = cycle if cycle in ('monthly', 'yearly') else 'monthly'
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=period_days)
        sub.updated_at = now


def _find_invoice_for_webhook(invoice_number=None, reference_id=None, external_payment_id=None):
    """Idempotently locate an Invoice by invoice_number, reference_id, or provider_reference with row lock."""
    candidates = []
    if invoice_number:
        candidates.append(('invoice_number', str(invoice_number).strip()))
    if reference_id:
        candidates.append(('provider_reference', str(reference_id).strip()))
        candidates.append(('invoice_number', str(reference_id).strip()))
    if external_payment_id:
        candidates.append(('provider_reference', str(external_payment_id).strip()))

    for field, val in candidates:
        if not val:
            continue
        q = Invoice.query.filter(getattr(Invoice, field) == val)
        inv = _lock_for_update(q).first()
        if inv:
            return inv
    return None


def _verify_webhook_amount_and_currency(inv, paid_minor, paid_currency):
    """Verify webhook minor-unit amount and currency match invoice within 1 minor unit tolerance.
    Returns (ok, error_message)."""
    if paid_minor is None or isinstance(paid_minor, bool):
        return False, 'Missing or invalid paid amount in webhook payload.'
    try:
        paid_minor_val = int(round(float(paid_minor)))
    except (TypeError, ValueError):
        return False, 'Invalid paid amount in webhook payload.'
    if not math.isfinite(float(paid_minor)):
        return False, 'Non-finite paid amount in webhook payload.'
    expected_amt = float(inv.amount or 0.0)
    if not math.isfinite(expected_amt) or expected_amt < 0:
        return False, 'Invoice amount is invalid.'
    inv_cur = _normalize_currency(inv.currency)
    expected_minor = to_minor_units(expected_amt, inv_cur)
    if abs(paid_minor_val - expected_minor) > 1:
        return False, f'Paid amount mismatch (expected {expected_minor} minor units, got {paid_minor_val}).'
    wh_cur = _normalize_currency(paid_currency) if paid_currency else ''
    if not wh_cur or wh_cur != inv_cur:
        return False, f'Currency mismatch (expected {inv_cur}, got {wh_cur or "missing"}).'
    return True, None


def _record_webhook_event(provider: str, event_id: str, event_type: str | None) -> bool:
    """Atomically insert a WebhookEvent row inside the current transaction.

    Returns True if newly recorded, False if already processed (IntegrityError).
    """
    ev = WebhookEvent(
        provider=str(provider)[:32],
        event_id=str(event_id)[:128],
        event_type=str(event_type)[:64] if event_type else None,
        processed_at=datetime.utcnow(),
    )
    try:
        with db.session.begin_nested():
            db.session.add(ev)
            db.session.flush()
        return True
    except IntegrityError:
        return False


def _fallback_event_id(provider: str, event_type: str, *parts) -> str:
    """Deterministic SHA-256 fallback event ID when a webhook payload omits an explicit ID."""
    raw = '|'.join([str(provider), str(event_type)] + [str(p or '') for p in parts])
    return 'sha256:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()


@platform_bp.route('/webhooks/razorpay', methods=['POST'])
def razorpay_webhook():
    """Public Razorpay webhook receiver verified via X-Razorpay-Signature (HMAC-SHA256)."""
    secret = os.environ.get('RAZORPAY_WEBHOOK_SECRET') or ''
    if not secret:
        return jsonify({'error': 'Razorpay webhook secret is not configured.'}), 503

    raw_body = request.get_data(cache=True)
    sig = (request.headers.get('X-Razorpay-Signature') or '').strip()
    expected = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()
    if not sig or not hmac.compare_digest(expected, sig):
        return jsonify({'error': 'Invalid webhook signature.'}), 401

    try:
        payload = _json.loads(raw_body.decode('utf-8')) if raw_body else {}
    except (ValueError, UnicodeDecodeError):
        return jsonify({'error': 'Invalid JSON payload.'}), 400
    if not isinstance(payload, dict):
        return jsonify({'error': 'Webhook payload must be a JSON object.'}), 400

    event = str(payload.get('event') or '').strip().lower()
    if event not in ('payment.captured', 'invoice.paid'):
        return jsonify({'status': 'ignored', 'event': event}), 200

    ent = (payload.get('payload') or {}).get('payment', {}).get('entity') or {}
    inv_ent = (payload.get('payload') or {}).get('invoice', {}).get('entity') or {}
    notes = ent.get('notes') if isinstance(ent.get('notes'), dict) else (
        inv_ent.get('notes') if isinstance(inv_ent.get('notes'), dict) else {}
    )
    invoice_number = notes.get('invoice_number') or inv_ent.get('receipt')
    reference_id = ent.get('reference_id') or inv_ent.get('id') or ent.get('order_id')
    external_payment_id = ent.get('id')

    event_id = (
        (request.headers.get('X-Razorpay-Event-Id') or '').strip()
        or str(payload.get('event_id') or payload.get('id') or '').strip()
        or _fallback_event_id('razorpay', event, external_payment_id, reference_id, invoice_number)
    )

    inv = _find_invoice_for_webhook(
        invoice_number=invoice_number,
        reference_id=reference_id,
        external_payment_id=external_payment_id,
    )
    if not inv:
        return jsonify({'status': 'unmatched', 'event': event}), 200
    if inv.status == 'void':
        return jsonify({'error': 'Cannot mark a voided invoice as paid.', 'invoice_number': inv.invoice_number}), 409
    if inv.status == 'paid':
        return jsonify({'status': 'already_paid', 'invoice_number': inv.invoice_number}), 200

    paid_minor = ent.get('amount') if ent.get('amount') is not None else inv_ent.get('amount_paid')
    paid_currency = ent.get('currency') or inv_ent.get('currency')
    amt_ok, amt_err = _verify_webhook_amount_and_currency(inv, paid_minor, paid_currency)
    if not amt_ok:
        return jsonify({'error': amt_err, 'invoice_number': inv.invoice_number}), 400

    if not _record_webhook_event('razorpay', event_id, event):
        db.session.rollback()
        return jsonify({'status': 'already_processed', 'invoice_number': inv.invoice_number}), 200

    now = datetime.utcnow()
    inv.status = 'paid'
    inv.paid_at = now
    inv.payment_provider = 'razorpay'
    if external_payment_id:
        inv.provider_reference = str(external_payment_id)[:128]
    inv.payment_method = inv.payment_method or 'Razorpay'
    _activate_plan_for_invoice(inv, now)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'status': 'already_processed', 'invoice_number': inv.invoice_number}), 200
    return jsonify({'status': 'processed', 'invoice_number': inv.invoice_number}), 200


@platform_bp.route('/webhooks/stripe', methods=['POST'])
def stripe_webhook():
    """Public Stripe webhook receiver verified via Stripe-Signature (HMAC-SHA256, 5-min tolerance)."""
    secret = os.environ.get('STRIPE_WEBHOOK_SECRET') or ''
    if not secret:
        return jsonify({'error': 'Stripe webhook secret is not configured.'}), 503

    sig_header = (request.headers.get('Stripe-Signature') or '').strip()
    if not sig_header:
        return jsonify({'error': 'Missing Stripe-Signature header.'}), 401

    ts_str = None
    v1_sigs = []
    for part in sig_header.split(','):
        if '=' not in part:
            continue
        k, v = part.split('=', 1)
        k = k.strip()
        v = v.strip()
        if k == 't':
            ts_str = v
        elif k == 'v1':
            v1_sigs.append(v)

    if not ts_str or not v1_sigs:
        return jsonify({'error': 'Malformed Stripe-Signature header.'}), 401
    try:
        ts_val = int(ts_str)
    except ValueError:
        return jsonify({'error': 'Invalid Stripe-Signature timestamp.'}), 401
    if abs(time.time() - ts_val) > 300:
        return jsonify({'error': 'Stripe webhook timestamp outside 5-minute tolerance.'}), 401

    raw_body = request.get_data(cache=True)
    signed_payload = f'{ts_str}.'.encode('utf-8') + raw_body
    expected = hmac.new(secret.encode('utf-8'), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, cand) for cand in v1_sigs):
        return jsonify({'error': 'Invalid webhook signature.'}), 401

    try:
        payload = _json.loads(raw_body.decode('utf-8')) if raw_body else {}
    except (ValueError, UnicodeDecodeError):
        return jsonify({'error': 'Invalid JSON payload.'}), 400
    if not isinstance(payload, dict):
        return jsonify({'error': 'Webhook payload must be a JSON object.'}), 400

    event = str(payload.get('type') or '').strip().lower()
    if event not in ('invoice.paid', 'checkout.session.completed'):
        return jsonify({'status': 'ignored', 'event': event}), 200

    obj = (payload.get('data') or {}).get('object') or {}
    if event == 'checkout.session.completed' and str(obj.get('payment_status') or '').strip().lower() != 'paid':
        return jsonify({'status': 'ignored', 'event': event, 'reason': 'payment_not_paid'}), 200

    meta = obj.get('metadata') if isinstance(obj.get('metadata'), dict) else {}
    invoice_number = meta.get('invoice_number') or obj.get('number')
    reference_id = obj.get('client_reference_id') or meta.get('reference_id')
    external_payment_id = obj.get('payment_intent') or obj.get('id')

    event_id = (
        str(payload.get('id') or '').strip()
        or _fallback_event_id('stripe', event, external_payment_id, reference_id, invoice_number)
    )

    inv = _find_invoice_for_webhook(
        invoice_number=invoice_number,
        reference_id=reference_id,
        external_payment_id=external_payment_id,
    )
    if not inv:
        return jsonify({'status': 'unmatched', 'event': event}), 200
    if inv.status == 'void':
        return jsonify({'error': 'Cannot mark a voided invoice as paid.', 'invoice_number': inv.invoice_number}), 409
    if inv.status == 'paid':
        return jsonify({'status': 'already_paid', 'invoice_number': inv.invoice_number}), 200

    paid_minor = obj.get('amount_paid') if event == 'invoice.paid' else obj.get('amount_total')
    paid_currency = obj.get('currency')
    amt_ok, amt_err = _verify_webhook_amount_and_currency(inv, paid_minor, paid_currency)
    if not amt_ok:
        return jsonify({'error': amt_err, 'invoice_number': inv.invoice_number}), 400

    if not _record_webhook_event('stripe', event_id, event):
        db.session.rollback()
        return jsonify({'status': 'already_processed', 'invoice_number': inv.invoice_number}), 200

    now = datetime.utcnow()
    inv.status = 'paid'
    inv.paid_at = now
    inv.payment_provider = 'stripe'
    if external_payment_id:
        inv.provider_reference = str(external_payment_id)[:128]
    inv.payment_method = inv.payment_method or 'Stripe'
    _activate_plan_for_invoice(inv, now)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'status': 'already_processed', 'invoice_number': inv.invoice_number}), 200
    return jsonify({'status': 'processed', 'invoice_number': inv.invoice_number}), 200


