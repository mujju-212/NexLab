"""
app/admin/certificates.py — Platform Admin: Certificates, Templates,
Public Verification & Direct Individual User Subscriptions/Upgrade Queue.
"""
import json
from datetime import datetime, timedelta

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.certificates import (
    CertificateTemplate,
    IssuedCertificate,
    UserPlanRequest,
    UserSubscription,
    generate_certificate_code,
    seed_default_certificate_template,
)
from app.models.user import User

admin_certs_bp = Blueprint('admin_certs', __name__, url_prefix='/api/admin')
public_certs_bp = Blueprint('public_certs', __name__, url_prefix='/api/certificates')

_TRACK_TYPES = {'course', 'study_plan', 'contest', 'manual'}
_SUB_STATUSES = {'active', 'trialing', 'past_due', 'cancelled'}
_BILLING_CYCLES = {'monthly', 'yearly'}
_REQ_STATUSES = {'pending', 'approved', 'rejected'}


def _bounded_int(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return min(max(parsed, minimum), maximum)


def _audit(action, detail, target_type, target_id, institution_id=None, severity='medium', module='Certificates'):
    db.session.add(AuditLog(
        institution_id=institution_id,
        actor_id=g.user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        module=module,
        severity=severity,
        ip_address=request.remote_addr or '',
    ))


def _unique_code():
    for _ in range(10):
        code = generate_certificate_code()
        if not IssuedCertificate.query.filter_by(certificate_code=code).first():
            return code
    return generate_certificate_code() + '-' + datetime.utcnow().strftime('%H%M%S')


# ── Certificates CRUD ────────────────────────────────────────────────────────

@admin_certs_bp.route('/certificates', methods=['GET'])
@require_role('platform_admin')
def list_certificates():
    """Paginated list of issued certificates with filters."""
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 25, 1, 100)
    status = (request.args.get('status') or '').strip().lower()
    track_type = (request.args.get('track_type') or '').strip().lower()
    search = (request.args.get('search') or '').strip()
    user_id = (request.args.get('user_id') or '').strip()
    institution_id = (request.args.get('institution_id') or '').strip()
    direct_only = (request.args.get('direct_only') or '').strip().lower() in ('true', '1', 'yes')

    q = IssuedCertificate.query
    if status == 'active':
        q = q.filter(IssuedCertificate.status.in_(('active', 'valid')))
    elif status == 'revoked':
        q = q.filter(IssuedCertificate.status == 'revoked')
    if track_type in _TRACK_TYPES:
        q = q.filter(IssuedCertificate.track_type == track_type)
    if user_id:
        q = q.filter(IssuedCertificate.user_id == user_id)
    if direct_only:
        q = q.filter(IssuedCertificate.institution_id.is_(None))
    elif institution_id:
        q = q.filter(IssuedCertificate.institution_id == institution_id)
    if search:
        like = f'%{search}%'
        q = q.filter(db.or_(
            IssuedCertificate.certificate_code.ilike(like),
            IssuedCertificate.recipient_name.ilike(like),
            IssuedCertificate.course_title.ilike(like),
            IssuedCertificate.course_slug.ilike(like),
        ))

    from sqlalchemy.orm import joinedload

    total = q.count()
    rows = q.options(joinedload(IssuedCertificate.template)) \
            .order_by(IssuedCertificate.issued_at.desc()) \
            .paginate(page=page, per_page=per_page, error_out=False).items

    summary_rows = db.session.query(
        IssuedCertificate.status, db.func.count(IssuedCertificate.id)
    ).group_by(IssuedCertificate.status).all()
    summary_map = {st: int(cnt or 0) for st, cnt in summary_rows}
    active_count = summary_map.get('active', 0) + summary_map.get('valid', 0)
    revoked_count = summary_map.get('revoked', 0)
    summary = {
        'active': active_count,
        'revoked': revoked_count,
        'total': sum(summary_map.values()),
    }

    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'summary': summary,
        'certificates': [c.to_dict(include_template=True) for c in rows],
    }), 200


@admin_certs_bp.route('/certificates', methods=['POST'])
@require_role('platform_admin')
def issue_certificate():
    """Manually issue a certificate to any user."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    user_id = (data.get('user_id') or '').strip()
    course_title = (data.get('course_title') or '').strip()
    track_type = (data.get('track_type') or 'manual').strip().lower()
    course_slug = (data.get('course_slug') or '').strip() or None
    template_id = (data.get('template_id') or '').strip() or None
    recipient_name = (data.get('recipient_name') or '').strip()
    metadata = data.get('metadata')

    if not user_id:
        return jsonify({'error': 'user_id is required.'}), 400
    if not course_title:
        return jsonify({'error': 'course_title is required.'}), 400
    if track_type not in _TRACK_TYPES:
        return jsonify({'error': f'track_type must be one of {sorted(_TRACK_TYPES)}.'}), 400

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found.'}), 404

    if template_id:
        tpl = CertificateTemplate.query.get(template_id)
        if not tpl:
            return jsonify({'error': 'Certificate template not found.'}), 404
    else:
        tpl = CertificateTemplate.query.filter_by(is_default=True, is_active=True).first()
        if not tpl:
            tpl = seed_default_certificate_template()
        template_id = tpl.id if tpl else None

    if not recipient_name:
        recipient_name = user.full_name or user.email or 'Learner'

    meta_str = None
    if metadata is not None:
        if not isinstance(metadata, dict):
            return jsonify({'error': 'metadata must be a JSON object.'}), 400
        meta_str = json.dumps(metadata)

    cert = IssuedCertificate(
        certificate_code=_unique_code(),
        user_id=user.id,
        institution_id=user.institution_id,
        course_slug=course_slug,
        course_title=course_title,
        track_type=track_type,
        template_id=template_id,
        status='active',
        issued_at=datetime.utcnow(),
        issued_by_user_id=g.user_id,
        recipient_name=recipient_name,
        metadata_json=meta_str,
    )
    db.session.add(cert)
    db.session.flush()
    _audit(
        'admin.certificate.issue',
        f'Issued certificate {cert.certificate_code} ({track_type}: {course_title}) to {user.email}',
        'certificate',
        cert.id,
        institution_id=user.institution_id,
        severity='medium',
    )
    db.session.commit()
    return jsonify({'certificate': cert.to_dict(include_template=True)}), 201


@admin_certs_bp.route('/certificates/<cert_id>/reissue', methods=['POST'])
@require_role('platform_admin')
def reissue_certificate(cert_id):
    """Regenerate verification code & timestamp and reactivate a certificate."""
    cert = IssuedCertificate.query.get(cert_id)
    if not cert:
        return jsonify({'error': 'Certificate not found.'}), 404

    old_code = cert.certificate_code
    cert.certificate_code = _unique_code()
    cert.issued_at = datetime.utcnow()
    cert.status = 'active'
    cert.revoked_at = None
    cert.revocation_reason = None
    cert.issued_by_user_id = g.user_id

    _audit(
        'admin.certificate.reissue',
        f'Reissued certificate {old_code} -> {cert.certificate_code} for {cert.recipient_name}',
        'certificate',
        cert.id,
        institution_id=cert.institution_id,
        severity='medium',
    )
    db.session.commit()
    return jsonify({'certificate': cert.to_dict(include_template=True)}), 200


@admin_certs_bp.route('/certificates/<cert_id>/revoke', methods=['POST'])
@require_role('platform_admin')
def revoke_certificate(cert_id):
    """Revoke an issued certificate with a mandatory reason."""
    cert = IssuedCertificate.query.get(cert_id)
    if not cert:
        return jsonify({'error': 'Certificate not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    reason = (data.get('reason') or '').strip()
    if not reason:
        return jsonify({'error': 'A revocation reason is required.'}), 400

    cert.status = 'revoked'
    cert.revoked_at = datetime.utcnow()
    cert.revocation_reason = reason

    _audit(
        'admin.certificate.revoke',
        f'Revoked certificate {cert.certificate_code}: {reason}',
        'certificate',
        cert.id,
        institution_id=cert.institution_id,
        severity='high',
    )
    db.session.commit()
    return jsonify({'certificate': cert.to_dict(include_template=True)}), 200


# ── Certificate Templates CRUD ───────────────────────────────────────────────

@admin_certs_bp.route('/certificate-templates', methods=['GET'])
@require_role('platform_admin')
def list_certificate_templates():
    templates = CertificateTemplate.query.order_by(
        CertificateTemplate.is_default.desc(),
        CertificateTemplate.created_at.desc(),
    ).all()
    return jsonify({'templates': [t.to_dict() for t in templates]}), 200


@admin_certs_bp.route('/certificate-templates', methods=['POST'])
@require_role('platform_admin')
def create_certificate_template():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    name = (data.get('name') or '').strip()
    slug = (data.get('slug') or '').strip().lower()
    if not name or not slug:
        return jsonify({'error': 'name and slug are required.'}), 400
    if CertificateTemplate.query.filter_by(slug=slug).first():
        return jsonify({'error': 'A template with this slug already exists.'}), 409

    is_default = bool(data.get('is_default', False))
    if is_default:
        CertificateTemplate.query.update({CertificateTemplate.is_default: False})

    tpl = CertificateTemplate(
        name=name,
        slug=slug,
        description=(data.get('description') or '').strip() or None,
        accent_color=(data.get('accent_color') or '#4f46e5').strip(),
        signatory_name=(data.get('signatory_name') or '').strip() or None,
        signatory_title=(data.get('signatory_title') or '').strip() or None,
        issuer_name=(data.get('issuer_name') or 'NexLab').strip(),
        logo_url=(data.get('logo_url') or '').strip() or None,
        is_default=is_default,
        is_active=bool(data.get('is_active', True)),
    )
    try:
        db.session.add(tpl)
        db.session.flush()
        _audit('admin.certificate_template.create', f'Created certificate template {slug!r}', 'certificate_template', tpl.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'A template with this slug already exists.'}), 409
    return jsonify({'template': tpl.to_dict()}), 201


@admin_certs_bp.route('/certificate-templates/<tpl_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_certificate_template(tpl_id):
    tpl = CertificateTemplate.query.get(tpl_id)
    if not tpl:
        return jsonify({'error': 'Certificate template not found.'}), 404
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    changed = []
    for field in ('name', 'description', 'accent_color', 'layout_style', 'signatory_name', 'signatory_title', 'issuer_name', 'logo_url'):
        if field in data:
            val = data[field]
            if val is not None and not isinstance(val, str):
                return jsonify({'error': f'{field} must be text or null.'}), 400
            setattr(tpl, field, val.strip() if isinstance(val, str) else None)
            changed.append(field)
    if 'is_active' in data:
        if not isinstance(data['is_active'], bool):
            return jsonify({'error': 'is_active must be a boolean.'}), 400
        tpl.is_active = data['is_active']
        changed.append('is_active')
    if 'is_default' in data:
        if not isinstance(data['is_default'], bool):
            return jsonify({'error': 'is_default must be a boolean.'}), 400
        if data['is_default']:
            CertificateTemplate.query.filter(CertificateTemplate.id != tpl.id).update({CertificateTemplate.is_default: False})
        tpl.is_default = data['is_default']
        changed.append('is_default')
    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400

    _audit('admin.certificate_template.update', f'Updated template {tpl.slug!r}: {", ".join(changed)}', 'certificate_template', tpl.id)
    db.session.commit()
    return jsonify({'template': tpl.to_dict()}), 200


@admin_certs_bp.route('/certificate-templates/<tpl_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_certificate_template(tpl_id):
    tpl = CertificateTemplate.query.get(tpl_id)
    if not tpl:
        return jsonify({'error': 'Certificate template not found.'}), 404
    in_use = IssuedCertificate.query.filter_by(template_id=tpl.id).count()
    if in_use > 0:
        return jsonify({'error': f'Cannot delete: {in_use} issued certificate(s) reference this template. Deactivate it instead.'}), 409
    slug = tpl.slug
    db.session.delete(tpl)
    _audit('admin.certificate_template.delete', f'Deleted certificate template {slug!r}', 'certificate_template', tpl_id, severity='high')
    db.session.commit()
    return jsonify({'deleted': True}), 200


# ── Public Certificate Verification ──────────────────────────────────────────

@public_certs_bp.route('/verify/<code>', methods=['GET'])
def verify_certificate(code):
    """Public unauthenticated verification endpoint."""
    norm = (code or '').strip()
    if not norm:
        return jsonify({'valid': False, 'error': 'Certificate code is required.'}), 400

    cert = IssuedCertificate.query.filter_by(certificate_code=norm).first()
    if not cert:
        return jsonify({'valid': False, 'status': 'not_found', 'error': 'Certificate not found.'}), 404

    tpl = cert.template
    is_valid = cert.status in ('active', 'valid')
    return jsonify({
        'valid':             is_valid,
        'status':            cert.status,
        'certificate_code':  cert.certificate_code,
        'recipient_name':    cert.recipient_name,
        'course_title':      cert.course_title,
        'course_slug':       cert.course_slug,
        'track_type':        cert.track_type,
        'issued_at':         cert.issued_at.isoformat() + 'Z' if cert.issued_at else None,
        'revoked_at':        cert.revoked_at.isoformat() + 'Z' if cert.revoked_at else None,
        'revocation_reason': cert.revocation_reason if not is_valid else None,
        'issuer_name':       tpl.issuer_name if tpl else 'NexLab',
        'signatory_name':    tpl.signatory_name if tpl else 'NexLab Academic Team',
        'signatory_title':   tpl.signatory_title if tpl else 'Director of Curriculum',
        'accent_color':      tpl.accent_color if tpl else '#4f46e5',
    }), 200


# ── Direct Individual User Subscriptions & Upgrade Queue ─────────────────────

@admin_certs_bp.route('/billing/individual-requests', methods=['GET'])
@require_role('platform_admin')
def list_individual_plan_requests():
    """Paginated upgrade request queue for direct individual users."""
    page = _bounded_int(request.args.get('page'), 1, 1, 100_000)
    per_page = _bounded_int(request.args.get('per_page'), 25, 1, 100)
    status = (request.args.get('status') or '').strip().lower()

    q = UserPlanRequest.query
    if status in _REQ_STATUSES:
        q = q.filter(UserPlanRequest.status == status)

    total = q.count()
    rows = q.order_by(UserPlanRequest.created_at.desc()) \
            .paginate(page=page, per_page=per_page, error_out=False).items

    user_ids = set()
    for r in rows:
        user_ids.add(r.user_id)
        if r.reviewed_by:
            user_ids.add(r.reviewed_by)
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    items = []
    for r in rows:
        u = users.get(r.user_id)
        rev = users.get(r.reviewed_by) if r.reviewed_by else None
        items.append(r.to_dict(
            user_name=u.full_name if u else None,
            user_email=u.email if u else None,
            reviewer_name=rev.full_name if rev else None,
        ))

    return jsonify({
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': max(1, -(-total // per_page)),
        'requests': items,
    }), 200


@admin_certs_bp.route('/billing/individual-requests/<req_id>/approve', methods=['POST'])
@require_role('platform_admin')
def approve_individual_plan_request(req_id):
    """Approve an individual user's plan upgrade and activate UserSubscription."""
    plan_req = UserPlanRequest.query.get(req_id)
    if not plan_req:
        return jsonify({'error': 'Plan request not found.'}), 404
    if plan_req.status != 'pending':
        return jsonify({'error': f'Request is already {plan_req.status}.'}), 409

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    admin_note = (data.get('admin_note') or data.get('review_note') or '').strip() or None
    amount_inr = data.get('amount_inr')
    if amount_inr is not None:
        try:
            amount_inr = float(amount_inr)
        except (TypeError, ValueError):
            return jsonify({'error': 'amount_inr must be a number.'}), 400

    now = datetime.utcnow()
    cycle = plan_req.billing_cycle if plan_req.billing_cycle in _BILLING_CYCLES else 'monthly'
    period_end = now + timedelta(days=365 if cycle == 'yearly' else 30)

    sub = UserSubscription.query.filter_by(user_id=plan_req.user_id).first()
    if not sub:
        sub = UserSubscription(user_id=plan_req.user_id)
        db.session.add(sub)
    sub.plan_key = plan_req.requested_plan
    sub.status = 'active'
    sub.billing_cycle = cycle
    sub.current_period_start = now
    sub.current_period_end = period_end
    sub.updated_at = now

    # Determine effective amount for invoice creation
    effective_amount = amount_inr if amount_inr is not None else plan_req.amount_inr
    if effective_amount is None:
        try:
            from app.models.plan_catalog import PlanTier
            pk_norm = (plan_req.requested_plan or '').lower()
            pk_map = {'individual_pro': 'pro', 'individual_ultra': 'ultimate', 'individual_free': 'basic'}
            lookup_key = pk_map.get(pk_norm, pk_norm)
            tier = PlanTier.query.filter_by(scope='individual', key=lookup_key).first()
            if tier:
                if cycle == 'yearly' and tier.price_yearly is not None:
                    effective_amount = float(tier.price_yearly) * 12.0 if tier.price_yearly < 2000 else float(tier.price_yearly)
                elif tier.price_monthly is not None:
                    effective_amount = float(tier.price_monthly)
        except Exception:
            effective_amount = None
    if effective_amount is None:
        pk_l = (plan_req.requested_plan or '').lower()
        if pk_l in ('ultimate', 'individual_ultra'):
            effective_amount = 999.0 if cycle == 'monthly' else 9588.0
        elif pk_l in ('pro', 'individual_pro'):
            effective_amount = 499.0 if cycle == 'monthly' else 4788.0
        else:
            effective_amount = 0.0

    created_invoice = None
    if effective_amount and effective_amount > 0:
        from app.models.billing import Invoice
        import json as _json
        import uuid as _uuid
        inv_prefix = f"IND-{now.strftime('%Y%m')}-"
        inv_num = f"{inv_prefix}{_uuid.uuid4().hex[:6].upper()}"
        created_invoice = Invoice(
            institution_id=None,
            user_id=plan_req.user_id,
            billing_scope='individual',
            invoice_number=inv_num,
            amount=effective_amount,
            currency='₹',
            plan=plan_req.requested_plan,
            billing_cycle=cycle,
            billing_date=now,
            status='paid',
            payment_method='Manual / Admin Approved',
            payment_provider='manual',
            provider_reference=f'REQ-{plan_req.id[:8].upper()}',
            items_json=_json.dumps([{
                'description': f'Individual {plan_req.requested_plan} Subscription ({cycle})',
                'amount': effective_amount,
            }]),
            notes=admin_note or f'Approved individual plan upgrade request {plan_req.id}.',
            issued_by_user_id=g.user_id,
        )
        db.session.add(created_invoice)
        plan_req.amount_inr = effective_amount

    plan_req.status = 'approved'
    plan_req.admin_note = admin_note
    if amount_inr is not None:
        plan_req.amount_inr = amount_inr
    plan_req.reviewed_by = g.user_id
    plan_req.reviewed_at = now

    from app.models.feedback import Notification
    notif = Notification(
        user_id=plan_req.user_id,
        type='billing',
        title=f'Plan upgrade approved: {plan_req.requested_plan}',
        message=admin_note or f'Your upgrade request to {plan_req.requested_plan} ({cycle}) has been approved.',
        is_read=False,
        created_at=now,
    )
    db.session.add(notif)

    _audit(
        'admin.individual_billing.approve',
        f'Approved plan request {plan_req.id}: {plan_req.current_plan} -> {plan_req.requested_plan} ({cycle})',
        'user_plan_request',
        plan_req.id,
        severity='medium',
        module='Billing',
    )
    db.session.commit()
    try:
        from app.notifications import _emit_notification
        _emit_notification(plan_req.user_id, notif)
    except Exception:
        pass
    return jsonify({
        'request': plan_req.to_dict(),
        'subscription': sub.to_dict(),
        'invoice': created_invoice.to_dict() if created_invoice else None,
    }), 200


@admin_certs_bp.route('/billing/individual-requests/<req_id>/reject', methods=['POST'])
@require_role('platform_admin')
def reject_individual_plan_request(req_id):
    """Reject an individual user's plan upgrade request with a mandatory admin_note."""
    plan_req = UserPlanRequest.query.get(req_id)
    if not plan_req:
        return jsonify({'error': 'Plan request not found.'}), 404
    if plan_req.status != 'pending':
        return jsonify({'error': f'Request is already {plan_req.status}.'}), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    admin_note = (data.get('admin_note') or data.get('review_note') or '').strip()
    if not admin_note:
        return jsonify({'error': 'admin_note is required when rejecting a request.'}), 400

    now = datetime.utcnow()
    plan_req.status = 'rejected'
    plan_req.admin_note = admin_note
    plan_req.reviewed_by = g.user_id
    plan_req.reviewed_at = now

    from app.models.feedback import Notification
    notif = Notification(
        user_id=plan_req.user_id,
        type='billing',
        title='Plan upgrade request declined',
        message=admin_note,
        is_read=False,
        created_at=now,
    )
    db.session.add(notif)

    _audit(
        'admin.individual_billing.reject',
        f'Rejected plan request {plan_req.id}: {admin_note}',
        'user_plan_request',
        plan_req.id,
        severity='medium',
        module='Billing',
    )
    db.session.commit()
    try:
        from app.notifications import _emit_notification
        _emit_notification(plan_req.user_id, notif)
    except Exception:
        pass
    return jsonify({'request': plan_req.to_dict()}), 200


@admin_certs_bp.route('/users/<user_id>/subscription', methods=['PATCH'])
@require_role('platform_admin')
def override_user_subscription(user_id):
    """Direct admin override of a user's UserSubscription."""
    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    sub = UserSubscription.query.filter_by(user_id=user.id).first()
    if not sub:
        sub = UserSubscription(user_id=user.id, plan_key='individual_free', status='active', billing_cycle='monthly')
        db.session.add(sub)

    changed = []
    if 'plan_key' in data:
        pk = (data.get('plan_key') or '').strip()
        if not pk:
            return jsonify({'error': 'plan_key cannot be empty.'}), 400
        sub.plan_key = pk
        changed.append(f'plan_key={pk}')
    if 'status' in data:
        st = (data.get('status') or '').strip().lower()
        if st not in _SUB_STATUSES:
            return jsonify({'error': f'status must be one of {sorted(_SUB_STATUSES)}.'}), 400
        sub.status = st
        changed.append(f'status={st}')
    if 'billing_cycle' in data:
        bc = (data.get('billing_cycle') or '').strip().lower()
        if bc not in _BILLING_CYCLES:
            return jsonify({'error': f'billing_cycle must be one of {sorted(_BILLING_CYCLES)}.'}), 400
        sub.billing_cycle = bc
        changed.append(f'billing_cycle={bc}')
    if 'custom_ai_daily_calls' in data:
        val = data['custom_ai_daily_calls']
        if val is not None:
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                return jsonify({'error': 'custom_ai_daily_calls must be a non-negative integer or null.'}), 400
        sub.custom_ai_daily_calls = val
        changed.append(f'custom_ai_daily_calls={val}')
    if 'auto_renew' in data:
        if not isinstance(data['auto_renew'], bool):
            return jsonify({'error': 'auto_renew must be a boolean.'}), 400
        sub.auto_renew = data['auto_renew']
        changed.append(f'auto_renew={data["auto_renew"]}')
    if 'expires_at' in data or 'current_period_end' in data:
        raw_exp = data['expires_at'] if 'expires_at' in data else data['current_period_end']
        if raw_exp is None or str(raw_exp).strip() == '':
            sub.current_period_end = None
            changed.append('expires_at=None')
        else:
            exp_str = str(raw_exp).strip()
            try:
                if exp_str.endswith('Z'):
                    exp_str = exp_str[:-1] + '+00:00'
                parsed_dt = datetime.fromisoformat(exp_str)
                if parsed_dt.tzinfo is not None:
                    parsed_dt = parsed_dt.replace(tzinfo=None)
                sub.current_period_end = parsed_dt
                changed.append(f'expires_at={parsed_dt.isoformat()}')
            except ValueError:
                return jsonify({'error': 'expires_at must be a valid ISO date/datetime string or null.'}), 400
    if 'billing_notes' in data or 'notes' in data:
        raw_notes = data['billing_notes'] if 'billing_notes' in data else data['notes']
        if raw_notes is not None and not isinstance(raw_notes, str):
            return jsonify({'error': 'billing_notes must be a string or null.'}), 400
        notes_val = (raw_notes or '').strip()[:2000] or None
        sub.billing_notes = notes_val
        changed.append('billing_notes=updated')

    if not changed:
        return jsonify({'error': 'Nothing to update.'}), 400

    sub.updated_at = datetime.utcnow()
    _audit(
        'admin.user.subscription_override',
        f'Updated subscription for {user.email}: {", ".join(changed)}',
        'user',
        user.id,
        institution_id=user.institution_id,
        severity='high',
        module='Billing',
    )
    db.session.commit()
    sub_dict = sub.to_dict()
    sub_dict['expires_at'] = sub_dict.get('current_period_end')
    return jsonify({
        'subscription': sub_dict,
        'expires_at': sub_dict.get('current_period_end'),
        'billing_notes': sub_dict.get('billing_notes'),
    }), 200


@admin_certs_bp.route('/billing/user-subscriptions', methods=['GET'])
@require_role('platform_admin')
def list_user_subscriptions():
    """Paginated list of all individual & institutional student direct-platform subscriptions."""
    from app.models.institution import Institution
    q = (request.args.get('q') or request.args.get('search') or '').strip().lower()
    plan_filter = (request.args.get('plan_key') or request.args.get('plan') or '').strip().lower()
    status_filter = (request.args.get('status') or '').strip().lower()
    account_type = (request.args.get('account_type') or '').strip().lower()  # direct | institutional
    page = max(1, request.args.get('page', 1, type=int))
    per_page = min(100, max(5, request.args.get('per_page', 25, type=int)))

    query = User.query.filter(User.role.in_(['platform_user', 'student']))
    if account_type == 'direct':
        query = query.filter(User.role == 'platform_user', User.institution_id.is_(None))
    elif account_type == 'institutional':
        query = query.filter(User.role == 'student', User.institution_id.isnot(None))
    if q:
        like = f'%{q}%'
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like)))

    users = query.order_by(User.created_at.desc()).all()
    user_ids = [u.id for u in users]
    subs = {s.user_id: s for s in UserSubscription.query.filter(UserSubscription.user_id.in_(user_ids)).all()} if user_ids else {}
    inst_ids = {u.institution_id for u in users if u.institution_id}
    insts = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}

    alias = {'individual_free': 'basic', 'free': 'basic', 'individual_pro': 'pro', 'individual_ultra': 'ultimate'}
    items = []
    for u in users:
        sub = subs.get(u.id)
        raw_pk = (sub.plan_key if sub else 'basic') or 'basic'
        norm_pk = alias.get(raw_pk.lower(), raw_pk.lower())
        st = (sub.status if sub else 'active') or 'active'
        if plan_filter and norm_pk != alias.get(plan_filter, plan_filter):
            continue
        if status_filter and st.lower() != status_filter:
            continue
        items.append({
            'user_id': u.id,
            'full_name': u.full_name,
            'email': u.email,
            'role': u.role,
            'account_type': 'institutional' if u.institution_id else 'direct',
            'institution_name': insts.get(u.institution_id) if u.institution_id else None,
            'plan_key': norm_pk,
            'status': st,
            'billing_cycle': sub.billing_cycle if sub else 'monthly',
            'custom_ai_daily_calls': sub.custom_ai_daily_calls if sub else None,
            'auto_renew': bool(sub.auto_renew) if sub else False,
            'current_period_end': sub.current_period_end.isoformat() + 'Z' if (sub and sub.current_period_end) else None,
            'expires_at': sub.current_period_end.isoformat() + 'Z' if (sub and sub.current_period_end) else None,
            'billing_notes': sub.billing_notes if sub else None,
        })

    total = len(items)
    start = (page - 1) * per_page
    paged = items[start:start + per_page]
    return jsonify({
        'subscriptions': paged,
        'total': total,
        'page': page,
        'per_page': per_page,
    }), 200
