"""
HITL (Human-in-the-Loop) approval queue service for high-risk AI actions.

Enforces:
  - Canonical SHA-256 preview_digest verification
  - Strict tenant & RBAC scoping
  - Atomic compare-and-swap (CAS) status transitions to prevent double-execution
  - SecurityEvent audit trail + in-app Notification delivery
"""
import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta

from app.extensions import db
from app.models.ai_governance import SecurityEvent
from app.models.ai_worldclass import AIApprovalRequest
from app.models.feedback import Notification
from app.notifications import (
    _emit_notification,
    notify_institution_admins,
    notify_platform_admins,
)

log = logging.getLogger(__name__)

_PROTECTED_ACTION_KEYS = frozenset({
    'action', 'run_id', 'requires_confirmation', 'preview_digest',
    'institution_id', 'user_id', 'actor_id', 'actor_user_id',
    'role', 'tenant_id', 'organization_id', 'is_admin', 'bypass_approval',
})

_NON_APPROVER_ROLES = frozenset({'student', 'platform_user', 'instructor'})


def _clean_payload_for_digest(action_payload: dict | None) -> dict:
    if not isinstance(action_payload, dict):
        return {}
    cleaned = {}
    for k, v in action_payload.items():
        if k in _PROTECTED_ACTION_KEYS:
            continue
        if k == 'args' and isinstance(v, dict):
            cleaned['args'] = {
                ak: av for ak, av in v.items()
                if ak not in _PROTECTED_ACTION_KEYS
            }
        else:
            cleaned[k] = v
    return cleaned


def compute_approval_digest(action_name: str, action_payload: dict) -> str:
    """Compute canonical SHA-256 digest over (action_name, cleaned action_payload)."""
    canonical = json.dumps(
        {
            'action': str(action_name or ''),
            'payload': _clean_payload_for_digest(action_payload),
        },
        sort_keys=True,
        separators=(',', ':'),
        default=str,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _log_security_event(
    institution_id: str | None,
    user_id: str | None,
    event_type: str,
    title: str,
    severity: str = 'medium',
    details: str = '',
    user_name: str = 'AI Governance',
) -> None:
    """Best-effort SecurityEvent writer (skips cleanly if institution_id is absent)."""
    if not institution_id:
        return
    try:
        ev = SecurityEvent(
            institution_id=institution_id,
            user_id=user_id,
            user_name=(user_name or 'AI Governance')[:120],
            event_type=(event_type or 'ai_approval')[:50],
            title=(title or 'AI Approval Event')[:150],
            severity=(severity or 'medium')[:20],
            details=details or '',
        )
        db.session.add(ev)
    except Exception as exc:
        log.warning('[ai.approval] Failed to write SecurityEvent: %s', exc)


def _notify_user(user_id: str | None, notif_type: str, title: str, message: str) -> None:
    """Create and best-effort emit an in-app Notification for a specific user."""
    if not user_id:
        return
    try:
        notif = Notification(
            user_id=user_id,
            type=(notif_type or 'security')[:40],
            title=(title or '')[:200],
            message=(message or '')[:500],
            is_read=False,
            created_at=datetime.utcnow(),
        )
        db.session.add(notif)
        db.session.flush()
        _emit_notification(user_id, notif)
    except Exception as exc:
        log.warning('[ai.approval] Failed to notify user %s: %s', user_id, exc)


def _can_review(
    req: AIApprovalRequest,
    reviewer_role: str,
    reviewer_institution_id: str | None,
    reviewer_user_id: str | None = None,
) -> tuple[bool, str]:
    role = (reviewer_role or '').strip().lower()
    if role in _NON_APPROVER_ROLES:
        return False, 'Your role is not authorized to review AI approval requests.'
    if reviewer_user_id and req.requester_user_id and str(req.requester_user_id) == str(reviewer_user_id):
        return False, 'Requesters cannot review or approve their own AI approval requests.'
    if role == 'platform_admin':
        return True, ''
    if role == 'institution_admin':
        if req.status == 'escalated' or req.escalated_to_role == 'platform_admin':
            return False, 'Escalated requests can only be reviewed by a platform admin.'
        if not reviewer_institution_id or req.institution_id != reviewer_institution_id:
            return False, 'Approval request not found in your institution.'
        return True, ''
    return False, 'Unauthorized reviewer role.'


def create_approval_request(
    requester_user_id: str,
    requester_role: str,
    institution_id: str | None,
    action_name: str,
    action_title: str,
    action_payload: dict,
    action_summary: str = '',
    risk_level: str = 'high',
    session_id: str | None = None,
    run_id: str | None = None,
    expires_in_hours: int = 24,
) -> AIApprovalRequest:
    """
    Create a pending HITL approval request, compute its canonical preview_digest,
    log a SecurityEvent, and notify institution or platform admins.
    """
    safe_payload = _clean_payload_for_digest(action_payload)
    digest = compute_approval_digest(action_name, safe_payload)
    now = datetime.utcnow()
    ttl_hours = max(1, min(168, int(expires_in_hours or 24)))

    req = AIApprovalRequest(
        institution_id=institution_id,
        requester_user_id=requester_user_id,
        requester_role=requester_role,
        session_id=session_id,
        run_id=run_id,
        action_name=str(action_name or '').strip()[:100],
        action_title=str(action_title or action_name or 'AI Action').strip()[:200],
        action_summary=str(action_summary or '').strip() or None,
        action_payload=safe_payload,
        preview_digest=digest,
        risk_level=str(risk_level or 'high').strip().lower()[:20],
        status='pending',
        expires_at=now + timedelta(hours=ttl_hours),
        created_at=now,
    )
    db.session.add(req)
    db.session.flush()

    _log_security_event(
        institution_id=institution_id,
        user_id=requester_user_id,
        event_type='ai_approval_requested',
        title=f'AI approval requested: {req.action_title}',
        severity='high' if req.risk_level in ('high', 'critical') else 'medium',
        details=f'request_id={req.id} action={req.action_name} digest={digest[:12]}',
        user_name=f'{requester_role}:{requester_user_id[:8]}',
    )

    notif_title = f'Approval Needed: {req.action_title}'
    notif_msg = (
        f'{requester_role} requested approval for AI action "{req.action_name}" '
        f'(risk: {req.risk_level}).'
    )
    try:
        if institution_id:
            notify_institution_admins(
                institution_id=institution_id,
                notif_type='security',
                title=notif_title,
                message=notif_msg,
                exclude_user_id=requester_user_id,
                commit=False,
            )
        else:
            notify_platform_admins(
                notif_type='security',
                title=notif_title,
                message=notif_msg,
                exclude_user_id=requester_user_id,
                commit=False,
            )
    except Exception as exc:
        log.warning('[ai.approval] Admin notification failed for request %s: %s', req.id, exc)

    db.session.commit()
    return req


def expire_stale_approvals() -> int:
    """Mark pending or escalated requests past expires_at as expired."""
    now = datetime.utcnow()
    count = (
        AIApprovalRequest.query.filter(
            AIApprovalRequest.status.in_(('pending', 'escalated')),
            AIApprovalRequest.expires_at.isnot(None),
            AIApprovalRequest.expires_at < now,
        ).update({'status': 'expired'}, synchronize_session=False)
    )
    if count:
        db.session.commit()
    return int(count or 0)


def list_approval_requests(
    actor_role: str,
    actor_user_id: str,
    institution_id: str | None,
    status: str | None = None,
    page: int = 1,
    per_page: int = 25,
) -> dict:
    """Expire stale approvals and return tenant- & role-scoped paginated requests."""
    expire_stale_approvals()

    page = max(1, int(page or 1))
    per_page = max(1, min(100, int(per_page or 25)))
    role = (actor_role or '').strip().lower()

    query = AIApprovalRequest.query
    if role == 'platform_admin':
        pass
    elif role == 'institution_admin':
        if not institution_id:
            query = query.filter(AIApprovalRequest.requester_user_id == actor_user_id)
        else:
            query = query.filter(AIApprovalRequest.institution_id == institution_id)
    else:
        query = query.filter(AIApprovalRequest.requester_user_id == actor_user_id)

    if status and status != 'all':
        query = query.filter(AIApprovalRequest.status == status.strip().lower())

    total = query.count()
    pages = max(1, (total + per_page - 1) // per_page)
    rows = (
        query.order_by(AIApprovalRequest.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    user_ids = {
        uid for r in rows for uid in (r.requester_user_id, r.reviewer_user_id) if uid
    }
    user_map = {}
    if user_ids:
        from app.models.user import User
        for u in User.query.filter(User.id.in_(list(user_ids))).all():
            user_map[u.id] = u

    enriched = []
    for r in rows:
        item = r.to_dict()
        req_u = user_map.get(r.requester_user_id)
        if req_u:
            item['requester_name'] = req_u.full_name or req_u.email
            item['requester_email'] = req_u.email
        rev_u = user_map.get(r.reviewer_user_id)
        if rev_u:
            rev_display = rev_u.full_name or rev_u.email
            item['reviewer_name'] = rev_display
            item['reviewer_email'] = rev_u.email
            item['approver_name'] = rev_display
            item['approver_email'] = rev_u.email
        enriched.append(item)

    return {
        'approvals': enriched,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages,
    }


def _execute_approved_action(req: AIApprovalRequest) -> dict:
    """Execute an approved AI action using the requester's tenant/user/role context."""
    payload = dict(req.action_payload) if isinstance(req.action_payload, dict) else {}
    payload['action'] = req.action_name
    role_key = 'admin' if req.requester_role == 'platform_admin' else req.requester_role

    try:
        from app.ai import role_tools as _rt

        if hasattr(_rt, 'execute_role_tool'):
            return _rt.execute_role_tool(
                req.action_name,
                payload.get('args') if isinstance(payload.get('args'), dict) else payload,
                institution_id=req.institution_id,
                user_id=req.requester_user_id,
                role=role_key,
            )
        return _rt.execute_role_action(
            action_payload=payload,
            institution_id=req.institution_id,
            user_id=req.requester_user_id,
            role=role_key,
        )
    except Exception:
        raise


def _validate_requester_permissions(req: AIApprovalRequest) -> tuple[bool, str | None]:
    """Re-fetch the requester User and verify active status, tenant, role, and action authorization."""
    from app.models.user import User
    user = User.query.filter_by(id=req.requester_user_id).first()
    if not user:
        return False, 'Requester account no longer exists.'
    if not bool(getattr(user, 'is_active', False)):
        return False, 'Requester account is inactive.'
    if bool(getattr(user, 'is_suspended', False)):
        return False, 'Requester account is suspended.'
    if req.institution_id is not None and getattr(user, 'institution_id', None) != req.institution_id:
        return False, 'Requester no longer belongs to the request institution.'

    def _norm_role(r: str | None) -> str:
        val = (r or '').strip().lower()
        return 'admin' if val == 'platform_admin' else val

    req_role = _norm_role(req.requester_role)
    cur_role = _norm_role(getattr(user, 'role', None))
    if not cur_role or cur_role != req_role:
        return False, f'Requester role changed from "{req.requester_role}" to "{getattr(user, "role", None)}".'

    return True, None


def approve_and_execute_request(
    req_id: str,
    reviewer_user_id: str,
    reviewer_role: str,
    reviewer_institution_id: str | None,
    decision_note: str = '',
    expected_digest: str | None = None,
) -> tuple[dict, int]:
    """
    Approve and atomically execute a pending or escalated HITL request.
    Uses CAS update on status so concurrent double-approvals return 409.
    """
    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    if not req:
        return {'error': 'Approval request not found.'}, 404

    allowed, err_msg = _can_review(req, reviewer_role, reviewer_institution_id, reviewer_user_id=reviewer_user_id)
    if not allowed:
        return {'error': err_msg}, 403

    cur_status = req.status
    if cur_status not in ('pending', 'escalated'):
        return {
            'error': f'Approval request cannot be approved from status "{cur_status}".',
            'status': cur_status,
        }, 409

    now = datetime.utcnow()
    if req.expires_at and req.expires_at < now:
        AIApprovalRequest.query.filter_by(id=req.id, status=cur_status).update(
            {'status': 'expired'}, synchronize_session=False
        )
        db.session.commit()
        return {'error': 'Approval request has expired.', 'code': 'APPROVAL_EXPIRED'}, 410

    computed_digest = compute_approval_digest(req.action_name, req.action_payload or {})
    if not hmac.compare_digest(computed_digest, str(req.preview_digest or '')):
        return {
            'error': 'Stored approval payload digest mismatch — possible tampering detected.',
            'code': 'PREVIEW_DIGEST_MISMATCH',
        }, 409
    if not isinstance(expected_digest, str) or not expected_digest.strip() or not hmac.compare_digest(
        expected_digest.strip(), str(req.preview_digest or '')
    ):
        return {
            'error': 'preview_digest is required and must match this approval request.',
            'code': 'PREVIEW_DIGEST_MISMATCH',
        }, 409

    # Atomic compare-and-swap to prevent concurrent double execution
    cas_rows = AIApprovalRequest.query.filter_by(id=req.id, status=cur_status).update(
        {
            'status': 'executing',
            'reviewer_user_id': reviewer_user_id,
            'decision_note': (decision_note or '').strip() or None,
            'decided_at': now,
        },
        synchronize_session=False,
    )
    if cas_rows != 1:
        db.session.rollback()
        return {
            'error': 'Approval request is already being processed or has changed state.',
            'code': 'APPROVAL_CONFLICT',
        }, 409
    db.session.commit()

    # Re-fetch fresh instance for execution and finalization
    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    perm_ok, perm_err = _validate_requester_permissions(req)
    if not perm_ok:
        req.status = 'rejected'
        req.execution_result = {'error': perm_err, 'code': 'REQUESTER_PERMISSION_STALE'}
        req.decision_note = (f'{req.decision_note} | ' if req.decision_note else '') + perm_err
        req.executed_at = datetime.utcnow()
        _log_security_event(
            institution_id=req.institution_id,
            user_id=reviewer_user_id,
            event_type='ai_approval_stale_requester',
            title=f'AI approval aborted (stale permissions): {req.action_title}',
            severity='high',
            details=f'request_id={req.id} action={req.action_name} reason={perm_err}',
            user_name=f'{reviewer_role}:{reviewer_user_id[:8]}',
        )
        db.session.commit()
        return {
            'error': perm_err,
            'code': 'REQUESTER_PERMISSION_STALE',
            'approval': req.to_dict(),
        }, 403

    try:
        result = _execute_approved_action(req)
        if not isinstance(result, dict):
            result = {'result': result}
        req.execution_result = result
        req.status = 'failed' if result.get('error') and not result.get('success', False) else 'executed'
        req.executed_at = datetime.utcnow()
        http_status = 200 if req.status == 'executed' else 500
    except Exception as exc:
        log.exception('[ai.approval] Execution failed for request %s', req_id)
        db.session.rollback()
        req = AIApprovalRequest.query.filter_by(id=req_id).first()
        if not req:
            return {'error': 'Approval execution failed and record could not be reloaded.'}, 500
        req.execution_result = {'error': str(exc)}
        req.status = 'failed'
        req.executed_at = datetime.utcnow()
        http_status = 500

    _log_security_event(
        institution_id=req.institution_id,
        user_id=reviewer_user_id,
        event_type=f'ai_approval_{req.status}',
        title=f'AI approval {req.status}: {req.action_title}',
        severity='medium' if req.status == 'executed' else 'high',
        details=f'request_id={req.id} action={req.action_name} note={decision_note or ""}',
        user_name=f'{reviewer_role}:{reviewer_user_id[:8]}',
    )
    _notify_user(
        user_id=req.requester_user_id,
        notif_type='security',
        title=f'AI Request {req.status.title()}: {req.action_title}',
        message=decision_note or f'Your request for "{req.action_name}" is now {req.status}.',
    )
    db.session.commit()

    return {'approval': req.to_dict(), 'execution_result': req.execution_result}, http_status


def reject_approval_request(
    req_id: str,
    reviewer_user_id: str,
    reviewer_role: str,
    reviewer_institution_id: str | None,
    decision_note: str,
) -> tuple[dict, int]:
    """Reject a pending or escalated approval request (requires non-empty decision_note)."""
    note = (decision_note or '').strip()
    if not note:
        return {'error': 'A non-empty decision_note is required when rejecting a request.'}, 400

    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    if not req:
        return {'error': 'Approval request not found.'}, 404

    allowed, err_msg = _can_review(req, reviewer_role, reviewer_institution_id, reviewer_user_id=reviewer_user_id)
    if not allowed:
        return {'error': err_msg}, 403

    cur_status = req.status
    if cur_status not in ('pending', 'escalated'):
        return {
            'error': f'Approval request cannot be rejected from status "{cur_status}".',
            'status': cur_status,
        }, 409

    now = datetime.utcnow()
    cas_rows = AIApprovalRequest.query.filter_by(id=req.id, status=cur_status).update(
        {
            'status': 'rejected',
            'reviewer_user_id': reviewer_user_id,
            'decision_note': note,
            'decided_at': now,
        },
        synchronize_session=False,
    )
    if cas_rows != 1:
        db.session.rollback()
        return {'error': 'Approval request state changed concurrently.'}, 409

    _log_security_event(
        institution_id=req.institution_id,
        user_id=reviewer_user_id,
        event_type='ai_approval_rejected',
        title=f'AI approval rejected: {req.action_title}',
        severity='medium',
        details=f'request_id={req.id} action={req.action_name} note={note}',
        user_name=f'{reviewer_role}:{reviewer_user_id[:8]}',
    )
    _notify_user(
        user_id=req.requester_user_id,
        notif_type='security',
        title=f'AI Request Rejected: {req.action_title}',
        message=f'Reason: {note}',
    )
    db.session.commit()

    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    return {'approval': req.to_dict()}, 200


def escalate_approval_request(
    req_id: str,
    actor_user_id: str,
    actor_role: str,
    actor_institution_id: str | None,
    reason: str = '',
) -> tuple[dict, int]:
    """Escalate a pending approval request to platform_admin review."""
    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    if not req:
        return {'error': 'Approval request not found.'}, 404

    role = (actor_role or '').strip().lower()
    if role == 'platform_admin':
        pass
    elif role == 'institution_admin':
        if not actor_institution_id or req.institution_id != actor_institution_id:
            return {'error': 'Approval request not found in your institution.'}, 403
    elif req.requester_user_id != actor_user_id:
        return {'error': 'Not authorized to escalate this approval request.'}, 403

    if req.status != 'pending':
        return {
            'error': f'Only pending requests can be escalated (current status: "{req.status}").',
            'status': req.status,
        }, 409

    note = (reason or '').strip()
    cas_rows = AIApprovalRequest.query.filter_by(id=req.id, status='pending').update(
        {
            'status': 'escalated',
            'escalated_to_role': 'platform_admin',
            'decision_note': note or req.decision_note,
        },
        synchronize_session=False,
    )
    if cas_rows != 1:
        db.session.rollback()
        return {'error': 'Approval request state changed concurrently.'}, 409

    _log_security_event(
        institution_id=req.institution_id,
        user_id=actor_user_id,
        event_type='ai_approval_escalated',
        title=f'AI approval escalated: {req.action_title}',
        severity='high',
        details=f'request_id={req.id} action={req.action_name} reason={note}',
        user_name=f'{actor_role}:{actor_user_id[:8]}',
    )
    try:
        notify_platform_admins(
            notif_type='security',
            title=f'Escalated AI Approval: {req.action_title}',
            message=note or f'Escalated by {actor_role} for action "{req.action_name}".',
            exclude_user_id=actor_user_id,
            commit=False,
        )
    except Exception as exc:
        log.warning('[ai.approval] Platform admin escalation notify failed: %s', exc)
    db.session.commit()

    req = AIApprovalRequest.query.filter_by(id=req_id).first()
    return {'approval': req.to_dict()}, 200
