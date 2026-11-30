"""
Platform Admin / Super-Admin Autonomous AI Tool Suite for NexLab.

Provides DB-grounded, audited operational tools covering:
  - Incidents & escalation (`PlatformIncident` -> `SupportTicket`)
  - Support desk & SLA breaches (`SupportTicket`, `SupportTicketReply`)
  - Billing, MRR/ARR, invoices & upgrade approvals (`Invoice`, `PlanChangeRequest`, `UserPlanRequest`, `PlanTier`, `PaymentGatewayConfig`)
  - Custom Docker environment approvals (`EnvironmentProfile`)
  - Platform courses & practice problems (`PlatformCourse`, `PlatformProgress`, `Problem`)
  - Targeted platform announcements (`PlatformAnnouncement`)
  - Safe tenant lifecycle (`Institution`, `emit_session_revoked`)
  - Deep cross-platform growth & AI spend analytics (`AIUsageLog`, `PracticeSubmission`, etc.)

Exported registry `EXTRA_PLATFORM_ADMIN_TOOLS` matches `role_tools.py`'s exact
3-tuple format: `tool_name -> (callable, description, 'both')`.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta

from flask import g
from sqlalchemy import func, or_, desc

from app.extensions import db
from app.institution.audit import write_audit
from app.models.user import User
from app.models.institution import Institution
from app.models.platform_ops import PlatformIncident, PlatformAnnouncement
from app.models.help import SupportTicket, SupportTicketReply, compute_sla_deadlines
from app.models.billing import Invoice, PlanChangeRequest
from app.models.plan_catalog import PlanTier, PaymentGatewayConfig
from app.models.certificates import UserSubscription, UserPlanRequest
from app.models.subject import EnvironmentProfile
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import Problem, PracticeSubmission
from app.models.ai_usage import AIUsageLog

log = logging.getLogger(__name__)


def _actor_id(user_id=None) -> str | None:
    return user_id or getattr(g, 'user_id', None)


def _actor_name(actor_id: str | None) -> str:
    if not actor_id:
        return 'Platform Admin'
    u = db.session.get(User, actor_id)
    return (u.full_name if u and u.full_name else None) or 'Platform Admin'


def _gen_ticket_number() -> str:
    return f"TKT-{datetime.utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _to_int(value, default: int | None = None) -> int | None:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in ('true', '1', 'yes', 'y'):
        return True
    if s in ('false', '0', 'no', 'n'):
        return False
    return None


def _coerce_str(value, default: str = '') -> str:
    if value is None or isinstance(value, bool):
        return default
    return str(value).strip() or default


def _safe_emit_session_revoked(institution_id: str | None = None, user_id: str | None = None, reason: str = ''):
    try:
        from app.notifications import emit_session_revoked
        emit_session_revoked(
            user_id=user_id,
            institution_id=institution_id,
            reason=reason or 'Account access revoked by platform administrator',
        )
    except Exception as exc:
        log.warning('[platform_admin_tools] emit_session_revoked skipped: %s', exc)


def _db_safe(fn):
    """Ensure any unhandled DB/SQLAlchemy exception cleanly rolls back db.session."""
    from functools import wraps

    @wraps(fn)
    def _wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            try:
                db.session.rollback()
            except Exception:
                pass
            log.warning('[platform_admin_tools] %s failed and rolled back: %s', fn.__name__, exc)
            return {'success': False, 'error': f'{fn.__name__} failed: {exc}'}

    return _wrapper


# ──────────────────────────────────────────────────────────────────────────────
# 1. Incidents Management
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_manage_incidents(
    action: str = 'list',
    incident_id: str = None,
    status: str = None,
    severity: str = None,
    resolution_note: str = '',
    **kw,
) -> dict:
    """List, triage, resolve, or escalate PlatformIncident records."""
    act = _coerce_str(action, 'list').lower()
    actor = _actor_id(kw.get('user_id'))

    if act == 'list':
        q = PlatformIncident.query
        if status and status.lower() != 'all':
            st = status.lower().strip()
            if st == 'active':
                q = q.filter(PlatformIncident.status.in_(['open', 'acknowledged']))
            else:
                q = q.filter(PlatformIncident.status == st)
        if severity and severity.lower() != 'all':
            q = q.filter(PlatformIncident.severity == severity.lower().strip())

        incidents = q.order_by(desc(PlatformIncident.last_seen_at)).limit(25).all()

        # Severity & status KPI counts across all incidents
        sev_rows = db.session.query(
            PlatformIncident.severity, func.count(PlatformIncident.id)
        ).filter(PlatformIncident.status != 'resolved').group_by(PlatformIncident.severity).all()
        status_rows = db.session.query(
            PlatformIncident.status, func.count(PlatformIncident.id)
        ).group_by(PlatformIncident.status).all()

        sev_counts = {s: int(c) for s, c in sev_rows}
        status_counts = {s: int(c) for s, c in status_rows}

        return {
            'success': True,
            'action': 'list',
            'kpi': {
                'open': status_counts.get('open', 0),
                'acknowledged': status_counts.get('acknowledged', 0),
                'resolved': status_counts.get('resolved', 0),
                'active_total': status_counts.get('open', 0) + status_counts.get('acknowledged', 0),
                'active_by_severity': sev_counts,
            },
            'count': len(incidents),
            'incidents': [inc.to_dict() for inc in incidents],
        }

    if not incident_id:
        return {'success': False, 'error': 'incident_id is required for this action.'}

    inc = db.session.get(PlatformIncident, str(incident_id).strip())
    if not inc:
        return {'success': False, 'error': f"Incident '{incident_id}' not found."}

    now = datetime.utcnow()

    if act == 'triage':
        target_status = _coerce_str(status, 'acknowledged').lower()
        if target_status == 'investigating':
            target_status = 'acknowledged'
        if target_status not in ('open', 'acknowledged', 'resolved'):
            target_status = 'acknowledged'
        inc.status = target_status
        inc.acknowledged_by = actor
        inc.acknowledged_at = now
        if resolution_note:
            inc.resolution_note = _coerce_str(resolution_note)
        db.session.commit()
        write_audit(
            actor, inc.institution_id, 'incident_triage', 'platform_incident', inc.id,
            {'status': inc.status, 'severity': inc.severity, 'note': resolution_note},
            module='platform_ops', severity='medium',
        )
        return {
            'success': True,
            'action': 'triage',
            'incident': inc.to_dict(),
            'message': f"Incident '{inc.title}' marked as '{inc.status}'.",
        }

    if act == 'resolve':
        inc.status = 'resolved'
        inc.resolved_by = actor
        inc.resolved_at = now
        if not inc.acknowledged_at:
            inc.acknowledged_by = actor
            inc.acknowledged_at = now
        if resolution_note:
            inc.resolution_note = _coerce_str(resolution_note)
        db.session.commit()
        write_audit(
            actor, inc.institution_id, 'incident_resolve', 'platform_incident', inc.id,
            {'resolution_note': inc.resolution_note or ''},
            module='platform_ops', severity='low',
        )
        return {
            'success': True,
            'action': 'resolve',
            'incident': inc.to_dict(),
            'message': f"Incident '{inc.title}' resolved.",
        }

    if act == 'create_ticket':
        if inc.linked_ticket_id:
            existing = db.session.get(SupportTicket, inc.linked_ticket_id)
            if existing:
                return {
                    'success': True,
                    'action': 'create_ticket',
                    'already_linked': True,
                    'ticket': existing.to_dict(),
                    'message': f"Incident already escalated to ticket {existing.ticket_number}.",
                }
        priority_map = {'critical': 'urgent', 'high': 'high', 'medium': 'medium', 'low': 'low'}
        t_priority = priority_map.get((severity or inc.severity or 'high').lower(), 'high')
        fr_due, res_due = compute_sla_deadlines(t_priority, now)
        ticket = SupportTicket(
            ticket_number=_gen_ticket_number(),
            institution_id=inc.institution_id,
            user_id=actor or inc.user_id or _find_fallback_admin_id(),
            requester_role='platform_admin',
            subject=f"[Incident Escalation] {inc.title}"[:250],
            category='technical',
            priority=t_priority,
            message=(
                f"Escalated from PlatformIncident {inc.id} (source: {inc.source}, "
                f"severity: {inc.severity}, occurrences: {inc.occurrence_count}).\n\n"
                f"{inc.detail or ''}\n\nNote: {resolution_note or 'Escalated via AI Console.'}"
            ).strip(),
            status='open',
            sla_first_response_due=fr_due,
            sla_resolution_due=res_due,
            context_json=json.dumps({'incident_id': inc.id, 'source': inc.source}),
        )
        db.session.add(ticket)
        db.session.flush()
        inc.linked_ticket_id = ticket.id
        if inc.status == 'open':
            inc.status = 'acknowledged'
            inc.acknowledged_by = actor
            inc.acknowledged_at = now
        db.session.commit()
        write_audit(
            actor, inc.institution_id, 'incident_escalate_ticket', 'platform_incident', inc.id,
            {'ticket_id': ticket.id, 'ticket_number': ticket.ticket_number},
            module='platform_ops', severity='high',
        )
        return {
            'success': True,
            'action': 'create_ticket',
            'ticket': ticket.to_dict(),
            'incident': inc.to_dict(),
            'message': f"Escalated incident '{inc.title}' to support ticket {ticket.ticket_number}.",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list, triage, resolve, or create_ticket."}


def _find_fallback_admin_id() -> str | None:
    u = User.query.filter(User.role.in_(['platform_admin', 'admin'])).first()
    return u.id if u else None


# ──────────────────────────────────────────────────────────────────────────────
# 2. Support Desk & SLA Breaches
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_manage_support_desk(
    action: str = 'list',
    ticket_id: str = None,
    status: str = None,
    priority: str = None,
    reply_message: str = '',
    **kw,
) -> dict:
    """Manage support tickets, inspect SLA breaches, reply, resolve, or escalate."""
    act = _coerce_str(action, 'list').lower()
    actor = _actor_id(kw.get('user_id'))
    now = datetime.utcnow()

    if act in ('list', 'sla_breaches'):
        all_open = SupportTicket.query.filter(SupportTicket.status.in_(['open', 'in_progress'])).all()
        breached_ids = []
        urgent_count = 0
        for t in all_open:
            if (t.priority or '').lower() == 'urgent':
                urgent_count += 1
            if t.compute_sla_status(now) == 'breached':
                breached_ids.append(t.id)

        q = SupportTicket.query
        if act == 'sla_breaches':
            q = q.filter(
                or_(
                    SupportTicket.id.in_(breached_ids) if breached_ids else False,
                    SupportTicket.sla_breached.is_(True),
                )
            )
        else:
            if status and status.lower() != 'all':
                q = q.filter(SupportTicket.status == status.lower().strip())
            if priority and priority.lower() != 'all':
                q = q.filter(SupportTicket.priority == priority.lower().strip())

        tickets = q.order_by(desc(SupportTicket.updated_at)).limit(25).all()
        return {
            'success': True,
            'action': act,
            'kpi': {
                'open_total': len(all_open),
                'urgent_open': urgent_count,
                'sla_breached_active': len(breached_ids),
            },
            'count': len(tickets),
            'tickets': [t.to_dict(include_replies=False) for t in tickets],
        }

    if not ticket_id:
        return {'success': False, 'error': 'ticket_id (or ticket_number) is required.'}

    tid = str(ticket_id).strip()
    ticket = db.session.get(SupportTicket, tid) or SupportTicket.query.filter_by(ticket_number=tid).first()
    if not ticket:
        return {'success': False, 'error': f"Support ticket '{tid}' not found."}

    if act == 'reply':
        body = _coerce_str(reply_message)
        if not body:
            return {'success': False, 'error': 'reply_message is required to post a reply.'}
        if not actor:
            return {'success': False, 'error': 'Authenticated actor required to reply.'}
        reply = SupportTicketReply(
            ticket_id=ticket.id,
            sender_id=actor,
            sender_role='platform_admin',
            sender_name=_actor_name(actor),
            body=body,
            is_internal=bool(kw.get('is_internal', False)),
        )
        db.session.add(reply)
        if not ticket.first_responded_at and not reply.is_internal:
            ticket.first_responded_at = now
        if status and status.lower() in ('open', 'in_progress', 'resolved', 'closed'):
            ticket.status = status.lower()
            if ticket.status in ('resolved', 'closed') and not ticket.resolved_at:
                ticket.resolved_at = now
        elif ticket.status == 'open':
            ticket.status = 'in_progress'
        ticket.updated_at = now
        db.session.commit()
        write_audit(
            actor, ticket.institution_id, 'support_ticket_reply', 'support_ticket', ticket.id,
            {'ticket_number': ticket.ticket_number, 'status': ticket.status, 'internal': reply.is_internal},
            module='support', severity='low',
        )
        return {
            'success': True,
            'action': 'reply',
            'ticket': ticket.to_dict(include_replies=False),
            'reply': reply.to_dict(),
            'message': f"Reply posted to {ticket.ticket_number} (status: {ticket.status}).",
        }

    if act == 'resolve':
        ticket.status = 'resolved'
        ticket.resolved_at = now
        ticket.updated_at = now
        if reply_message:
            ticket.resolution_note = _coerce_str(reply_message)
        if ticket.sla_resolution_due and now > ticket.sla_resolution_due:
            ticket.sla_breached = True
        db.session.commit()
        write_audit(
            actor, ticket.institution_id, 'support_ticket_resolve', 'support_ticket', ticket.id,
            {'ticket_number': ticket.ticket_number, 'resolution_note': ticket.resolution_note or ''},
            module='support', severity='low',
        )
        return {
            'success': True,
            'action': 'resolve',
            'ticket': ticket.to_dict(),
            'message': f"Ticket {ticket.ticket_number} marked as resolved.",
        }

    if act == 'escalate':
        new_priority = _coerce_str(priority, 'urgent').lower()
        if new_priority not in ('low', 'medium', 'high', 'urgent'):
            new_priority = 'urgent'
        old_priority = ticket.priority
        ticket.priority = new_priority
        if status and status.lower() in ('open', 'in_progress', 'resolved', 'closed'):
            ticket.status = status.lower()
        elif ticket.status == 'open':
            ticket.status = 'in_progress'
        ticket.updated_at = now
        db.session.commit()
        write_audit(
            actor, ticket.institution_id, 'support_ticket_escalate', 'support_ticket', ticket.id,
            {'ticket_number': ticket.ticket_number, 'from': old_priority, 'to': new_priority, 'note': reply_message},
            module='support', severity='high',
        )
        return {
            'success': True,
            'action': 'escalate',
            'ticket': ticket.to_dict(),
            'message': f"Escalated ticket {ticket.ticket_number} from '{old_priority}' to '{new_priority}'.",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list, sla_breaches, reply, resolve, or escalate."}


# ──────────────────────────────────────────────────────────────────────────────
# 3. Billing, Subscriptions, Invoices & Upgrade Approvals
# ──────────────────────────────────────────────────────────────────────────────

def _tier_monthly_price(scope: str, key: str, tier_map: dict) -> float:
    tier = tier_map.get((scope, (key or '').lower().strip()))
    if tier and tier.price_monthly is not None:
        return float(tier.price_monthly)
    return 0.0


@_db_safe
def platform_admin_billing_and_subscriptions(
    action: str = 'overview',
    request_id: str = None,
    target_institution_id: str = None,
    decision_note: str = '',
    **kw,
) -> dict:
    """Revenue overview, pending plan upgrade requests, approve/reject, and recent invoices."""
    institution_id = target_institution_id or kw.get('target_institution_id')
    act = _coerce_str(action, 'overview').lower()
    actor = _actor_id(kw.get('user_id'))
    now = datetime.utcnow()

    tiers = PlanTier.query.filter_by(is_active=True).all()
    tier_map = {(t.scope, t.key.lower()): t for t in tiers}

    if act == 'overview':
        insts = Institution.query.filter_by(is_active=True).all()
        paid_insts = []
        trialing_insts = []
        inst_mrr = 0.0
        plan_breakdown = {}
        for i in insts:
            pk = (i.plan or 'free').lower()
            sub_status = (getattr(i, 'subscription_status', None) or 'active').lower().strip()
            plan_breakdown[pk] = plan_breakdown.get(pk, 0) + 1
            if pk not in ('free', ''):
                if sub_status == 'active':
                    paid_insts.append(i)
                    inst_mrr += _tier_monthly_price('institution', pk, tier_map)
                elif sub_status == 'trialing':
                    trialing_insts.append(i)

        active_subs = UserSubscription.query.filter(
            UserSubscription.status.in_(['active', 'trialing']),
            UserSubscription.plan_key.in_(['pro', 'ultimate']),
        ).all()
        ind_mrr = 0.0
        ind_breakdown = {}
        for sub in active_subs:
            pk = (sub.plan_key or '').lower()
            ind_breakdown[pk] = ind_breakdown.get(pk, 0) + 1
            if sub.status == 'active':
                ind_mrr += _tier_monthly_price('individual', pk, tier_map)

        pending_inst_reqs = PlanChangeRequest.query.filter_by(status='pending').count()
        pending_user_reqs = UserPlanRequest.query.filter_by(status='pending').count()
        recent_invoices = Invoice.query.order_by(desc(Invoice.created_at)).limit(10).all()
        gateways = PaymentGatewayConfig.query.order_by(PaymentGatewayConfig.provider.asc()).all()

        total_mrr = round(inst_mrr + ind_mrr, 2)
        return {
            'success': True,
            'action': 'overview',
            'currency': 'INR',
            'mrr': total_mrr,
            'arr': round(total_mrr * 12, 2),
            'institution_mrr': round(inst_mrr, 2),
            'individual_mrr': round(ind_mrr, 2),
            'active_institutions': len(insts),
            'active_paid_institutions': len(paid_insts),
            'trialing_institutions': len(trialing_insts),
            'institution_plan_breakdown': plan_breakdown,
            'individual_paid_subscribers': len(active_subs),
            'individual_plan_breakdown': ind_breakdown,
            'pending_upgrade_requests': {
                'institution': pending_inst_reqs,
                'individual': pending_user_reqs,
                'total': pending_inst_reqs + pending_user_reqs,
            },
            'recent_invoices': [inv.to_dict() for inv in recent_invoices],
            'gateways': [gw.to_dict() for gw in gateways],
        }

    if act == 'list_upgrade_requests':
        inst_q = PlanChangeRequest.query.filter_by(status='pending')
        if institution_id:
            inst_q = inst_q.filter_by(institution_id=institution_id)
        inst_reqs = inst_q.order_by(desc(PlanChangeRequest.created_at)).limit(25).all()
        user_reqs = UserPlanRequest.query.filter_by(status='pending').order_by(desc(UserPlanRequest.created_at)).limit(25).all()

        inst_out = []
        for r in inst_reqs:
            inst = db.session.get(Institution, r.institution_id)
            req_user = db.session.get(User, r.requested_by) if r.requested_by else None
            inst_out.append(r.to_dict(
                institution_name=inst.name if inst else None,
                requester_name=req_user.full_name if req_user else None,
            ))

        user_out = []
        for r in user_reqs:
            u = db.session.get(User, r.user_id)
            user_out.append(r.to_dict(
                user_name=u.full_name if u else None,
                user_email=u.email if u else None,
            ))

        return {
            'success': True,
            'action': 'list_upgrade_requests',
            'institution_requests': inst_out,
            'individual_requests': user_out,
            'total_pending': len(inst_out) + len(user_out),
        }

    if act in ('approve_upgrade', 'reject_upgrade'):
        if not request_id:
            return {'success': False, 'error': 'request_id is required.'}
        rid = str(request_id).strip()
        approve = (act == 'approve_upgrade')

        _use_lock = False
        try:
            _use_lock = db.engine.dialect.name != 'sqlite'
        except Exception:
            _use_lock = False

        _pcr_q = PlanChangeRequest.query.filter_by(id=rid)
        if _use_lock:
            _pcr_q = _pcr_q.with_for_update()
        pcr = _pcr_q.first()
        if pcr:
            if pcr.status != 'pending':
                return {'success': False, 'error': f"Request '{rid}' is already '{pcr.status}'."}
            inst = db.session.get(Institution, pcr.institution_id)
            pcr.status = 'approved' if approve else 'rejected'
            pcr.reviewed_by = actor
            pcr.review_note = _coerce_str(decision_note)
            pcr.decided_at = now

            if approve and inst:
                inst.plan = pcr.requested_plan.lower().strip()
                inst.billing_cycle = pcr.billing_cycle or inst.billing_cycle or 'monthly'
                inst.plan_updated_at = now
                inst.subscription_status = 'active'
                inst.current_period_start = now
                delta_days = 365 if inst.billing_cycle == 'yearly' else 30
                inst.current_period_end = now + timedelta(days=delta_days)
                inst.next_billing_date = inst.current_period_end.strftime('%d %b %Y')
                # Apply PlanTier quota hints into custom_limits_json if present
                tier = tier_map.get(('institution', inst.plan))
                if tier:
                    limits = inst.get_custom_limits()
                    limits.update({
                        'students_limit': tier.students_limit,
                        'instructors_limit': tier.instructors_limit,
                        'subjects_limit': tier.subjects_limit,
                        'ai_daily_calls': tier.ai_daily_calls,
                        'ai_tokens_monthly': tier.ai_tokens_monthly,
                    })
                    inst.custom_limits_json = json.dumps(limits)
                    inst.groq_limit_override = tier.ai_daily_calls

            db.session.commit()
            write_audit(
                actor, pcr.institution_id,
                'plan_upgrade_approved' if approve else 'plan_upgrade_rejected',
                'plan_change_request', pcr.id,
                {'requested_plan': pcr.requested_plan, 'note': pcr.review_note},
                module='billing', severity='high' if approve else 'medium',
            )
            return {
                'success': True,
                'action': act,
                'request': pcr.to_dict(institution_name=inst.name if inst else None),
                'message': (
                    f"{'Approved' if approve else 'Rejected'} upgrade request for "
                    f"'{inst.name if inst else pcr.institution_id}' to '{pcr.requested_plan}'."
                ),
            }

        # Fallback: check individual UserPlanRequest
        _upr_q = UserPlanRequest.query.filter_by(id=rid)
        if _use_lock:
            _upr_q = _upr_q.with_for_update()
        upr = _upr_q.first()
        if upr:
            if upr.status != 'pending':
                return {'success': False, 'error': f"Request '{rid}' is already '{upr.status}'."}
            upr.status = 'approved' if approve else 'rejected'
            upr.reviewed_by = actor
            upr.admin_note = _coerce_str(decision_note)
            upr.reviewed_at = now
            if approve:
                sub = UserSubscription.query.filter_by(user_id=upr.user_id).first()
                if not sub:
                    sub = UserSubscription(user_id=upr.user_id)
                    db.session.add(sub)
                sub.plan_key = upr.requested_plan.lower().strip()
                sub.status = 'active'
                sub.billing_cycle = upr.billing_cycle or 'monthly'
                sub.current_period_start = now
                sub.current_period_end = now + timedelta(days=365 if sub.billing_cycle == 'yearly' else 30)
            db.session.commit()
            write_audit(
                actor, None,
                'user_plan_upgrade_approved' if approve else 'user_plan_upgrade_rejected',
                'user_plan_request', upr.id,
                {'user_id': upr.user_id, 'requested_plan': upr.requested_plan, 'note': upr.admin_note},
                module='billing', severity='medium',
            )
            return {
                'success': True,
                'action': act,
                'request': upr.to_dict(),
                'message': f"{'Approved' if approve else 'Rejected'} individual plan request to '{upr.requested_plan}'.",
            }

        return {'success': False, 'error': f"Plan upgrade request '{rid}' not found."}

    if act == 'invoices':
        q = Invoice.query
        if institution_id:
            q = q.filter_by(institution_id=institution_id)
        invs = q.order_by(desc(Invoice.created_at)).limit(25).all()
        paid_total = sum(float(i.amount or 0.0) for i in invs if i.status == 'paid')
        pending_total = sum(float(i.amount or 0.0) for i in invs if i.status == 'pending')
        return {
            'success': True,
            'action': 'invoices',
            'count': len(invs),
            'paid_total_shown': round(paid_total, 2),
            'pending_total_shown': round(pending_total, 2),
            'invoices': [i.to_dict() for i in invs],
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use overview, list_upgrade_requests, approve_upgrade, reject_upgrade, or invoices."}


# ──────────────────────────────────────────────────────────────────────────────
# 4. Custom Docker Environments Approval
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_manage_docker_envs(
    action: str = 'list_pending',
    env_id: str = None,
    note: str = '',
    **kw,
) -> dict:
    """List pending/all custom Docker EnvironmentProfile requests and approve/reject them."""
    act = _coerce_str(action, 'list_pending').lower()
    actor = _actor_id(kw.get('user_id'))
    now = datetime.utcnow()

    if act in ('list_pending', 'list', 'list_all'):
        q = EnvironmentProfile.query
        if act == 'list_pending':
            q = q.filter(EnvironmentProfile.build_status == 'pending')
        envs = q.order_by(desc(EnvironmentProfile.created_at)).limit(30).all()
        items = []
        for e in envs:
            d = e.to_dict()
            if e.institution_id:
                inst = db.session.get(Institution, e.institution_id)
                d['institution_name'] = inst.name if inst else None
            items.append(d)
        return {
            'success': True,
            'action': act,
            'count': len(items),
            'environments': items,
        }

    if act in ('approve', 'reject'):
        if not env_id:
            return {'success': False, 'error': 'env_id is required to approve or reject.'}
        env = db.session.get(EnvironmentProfile, str(env_id).strip())
        if not env:
            return {'success': False, 'error': f"EnvironmentProfile '{env_id}' not found."}
        env.build_status = 'active' if act == 'approve' else 'failed'
        env.approved_by = actor
        env.decided_at = now
        if note:
            env.review_note = _coerce_str(note)
        db.session.commit()
        write_audit(
            actor, env.institution_id,
            'docker_env_approved' if act == 'approve' else 'docker_env_rejected',
            'environment_profile', env.id,
            {'name': env.name, 'build_status': env.build_status, 'note': note},
            module='environments', severity='medium',
        )
        return {
            'success': True,
            'action': act,
            'environment': env.to_dict(),
            'message': f"Environment '{env.display_name}' ({env.name}) marked as '{env.build_status}'.",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list_pending, list_all, approve, or reject."}


# ──────────────────────────────────────────────────────────────────────────────
# 5. Platform Courses & Practice Problems
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_manage_courses_and_problems(
    action: str = 'list_courses',
    course_id: str = None,
    free_preview_count: int = None,
    is_published: bool = None,
    title: str = '',
    difficulty: str = None,
    **kw,
) -> dict:
    """List/update PlatformCourse rows (free_preview_count, is_published) or list practice Problems."""
    act = _coerce_str(action, 'list_courses').lower()
    actor = _actor_id(kw.get('user_id'))

    if act == 'list_courses':
        q = PlatformCourse.query
        if title:
            q = q.filter(PlatformCourse.title.ilike(f"%{title.strip()}%"))
        courses = q.order_by(PlatformCourse.order_index.asc(), desc(PlatformCourse.created_at)).limit(30).all()

        # Enrollment counts (distinct users with progress) per course
        enroll_rows = db.session.query(
            PlatformProgress.course_id,
            func.count(func.distinct(PlatformProgress.user_id)),
        ).group_by(PlatformProgress.course_id).all()
        enroll_map = {cid: int(cnt) for cid, cnt in enroll_rows}

        out = []
        for c in courses:
            d = c.to_dict(published_only=False)
            d['enrollment_count'] = enroll_map.get(c.id, 0)
            out.append(d)
        return {
            'success': True,
            'action': 'list_courses',
            'count': len(out),
            'courses': out,
        }

    if act == 'update_course':
        if not course_id:
            return {'success': False, 'error': 'course_id is required for update_course.'}
        course = db.session.get(PlatformCourse, str(course_id).strip())
        if not course:
            course = PlatformCourse.query.filter_by(slug=str(course_id).strip()).first()
        if not course:
            return {'success': False, 'error': f"Course '{course_id}' not found."}

        changes = {}
        fpc = _to_int(free_preview_count, None)
        if fpc is not None:
            course.free_preview_count = max(0, fpc)
            changes['free_preview_count'] = course.free_preview_count
        pub = _to_bool(is_published)
        if pub is not None:
            course.is_published = pub
            changes['is_published'] = course.is_published
        if not changes:
            return {'success': False, 'error': 'Provide free_preview_count and/or is_published to update.'}

        db.session.commit()
        write_audit(
            actor, None, 'platform_course_updated', 'platform_course', course.id,
            {'slug': course.slug, 'changes': changes},
            module='content', severity='low',
        )
        return {
            'success': True,
            'action': 'update_course',
            'course': course.to_dict(published_only=False),
            'changes': changes,
            'message': f"Updated course '{course.title}': {changes}.",
        }

    if act == 'list_problems':
        q = Problem.query.filter_by(is_active=True)
        diff = _coerce_str(difficulty, '').lower()
        if diff and diff != 'all':
            q = q.filter(func.lower(Problem.difficulty) == diff)
        topic = _coerce_str(kw.get('topic'), '')
        if topic:
            q = q.filter(Problem.nexlab_topic.ilike(f"%{topic}%"))
        if title:
            q = q.filter(Problem.title.ilike(f"%{title.strip()}%"))
        problems = q.order_by(desc(Problem.created_at)).limit(30).all()

        # Breakdown by difficulty
        diff_rows = db.session.query(
            Problem.difficulty, func.count(Problem.id)
        ).filter_by(is_active=True).group_by(Problem.difficulty).all()
        return {
            'success': True,
            'action': 'list_problems',
            'total_by_difficulty': {str(k): int(v) for k, v in diff_rows},
            'count': len(problems),
            'problems': [p.to_list_dict() for p in problems],
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list_courses, update_course, or list_problems."}


# ──────────────────────────────────────────────────────────────────────────────
# 6. Targeted Platform Announcements
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_targeted_announcement(
    title: str = '',
    body: str = '',
    target_audience: str = 'all',
    priority: str = 'normal',
    **kw,
) -> dict:
    """Create a targeted PlatformAnnouncement for platform_users, institution_admins, or all."""
    t = _coerce_str(title)
    b = _coerce_str(body)
    if not t or not b:
        return {'success': False, 'error': 'Both title and body are required.'}

    actor = _actor_id(kw.get('user_id'))
    audience = _coerce_str(target_audience, 'all').lower()
    valid_audiences = ('all', 'institution_admins', 'instructors', 'students', 'platform_users')
    if audience not in valid_audiences:
        audience = 'all'

    prio_raw = _coerce_str(priority, 'info').lower()
    prio_map = {'normal': 'info', 'info': 'info', 'low': 'info', 'warning': 'warning', 'important': 'warning', 'critical': 'critical', 'urgent': 'critical'}
    prio = prio_map.get(prio_raw, 'info')

    # Estimate audience recipient count
    uq = User.query.filter_by(is_active=True)
    if audience == 'institution_admins':
        uq = uq.filter(User.role == 'institution_admin')
    elif audience == 'instructors':
        uq = uq.filter(User.role == 'instructor')
    elif audience == 'students':
        uq = uq.filter(User.role == 'student')
    elif audience == 'platform_users':
        uq = uq.filter(User.institution_id.is_(None), User.role.notin_(['platform_admin', 'admin']))
    recipient_count = uq.count()

    now = datetime.utcnow()
    ann = PlatformAnnouncement(
        title=t[:160],
        body=b,
        priority=prio,
        audience_type=audience,
        status='sent',
        sent_at=now,
        recipient_count=recipient_count,
        created_by=actor,
    )
    db.session.add(ann)
    db.session.commit()

    write_audit(
        actor, None, 'platform_announcement_sent', 'platform_announcement', ann.id,
        {'title': ann.title, 'audience': audience, 'priority': prio, 'recipient_count': recipient_count},
        module='announcements', severity='medium' if prio == 'critical' else 'low',
    )
    return {
        'success': True,
        'announcement': ann.to_dict(),
        'message': f"Published targeted announcement '{ann.title}' to '{audience}' ({recipient_count} recipients).",
    }


# ──────────────────────────────────────────────────────────────────────────────
# 7. Safe Tenant Lifecycle (Status / Suspend / Activate)
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_safe_tenant_lifecycle(
    target_institution_id: str = None,
    institution_name: str = '',
    action: str = 'status',
    reason: str = '',
    **kw,
) -> dict:
    """Inspect tenant health or safely suspend/activate an institution with session revocation and audit."""
    institution_id = target_institution_id or kw.get('target_institution_id')
    act = _coerce_str(action, 'status').lower()
    actor = _actor_id(kw.get('user_id'))

    inst = None
    if institution_id:
        inst = db.session.get(Institution, str(institution_id).strip())
    if not inst and institution_name:
        name_q = _coerce_str(institution_name)
        inst = Institution.query.filter(
            or_(
                Institution.name.ilike(f"%{name_q}%"),
                Institution.code.ilike(name_q),
            )
        ).first()
    if not inst:
        return {'success': False, 'error': 'Institution not found. Provide valid institution_id or institution_name.'}

    active_users = User.query.filter_by(institution_id=inst.id, is_active=True).count()
    total_users = User.query.filter_by(institution_id=inst.id).count()
    role_rows = db.session.query(
        User.role, func.count(User.id)
    ).filter_by(institution_id=inst.id, is_active=True).group_by(User.role).all()
    role_counts = {r: int(c) for r, c in role_rows}

    if act == 'status':
        return {
            'success': True,
            'action': 'status',
            'institution': {
                'id': inst.id,
                'name': inst.name,
                'code': inst.code,
                'plan': inst.plan,
                'is_active': bool(inst.is_active),
                'subscription_status': inst.subscription_status,
                'onboarding_status': inst.onboarding_status,
                'custom_limits': inst.get_custom_limits(),
                'active_users': active_users,
                'total_users': total_users,
                'active_users_by_role': role_counts,
            },
        }

    now = datetime.utcnow()
    if act == 'suspend':
        inst.is_active = False
        if hasattr(inst, 'subscription_status'):
            inst.subscription_status = 'suspended'
        inst.onboarding_status = 'suspended'
        # Stamp force_logout_at on active users of the institution
        affected_users = User.query.filter_by(institution_id=inst.id, is_active=True).all()
        for u in affected_users:
            u.force_logout_at = now
        db.session.commit()

        _safe_emit_session_revoked(
            institution_id=inst.id,
            reason=reason or f"Institution '{inst.name}' suspended by platform administrator.",
        )
        write_audit(
            actor, inst.id, 'tenant_suspended', 'institution', inst.id,
            {'name': inst.name, 'reason': reason, 'affected_users': len(affected_users)},
            module='tenants', severity='critical',
        )
        return {
            'success': True,
            'action': 'suspend',
            'institution_id': inst.id,
            'institution_name': inst.name,
            'affected_users_revoked': len(affected_users),
            'is_active': False,
            'subscription_status': getattr(inst, 'subscription_status', None),
            'message': f"Suspended '{inst.name}', revoked sessions for {len(affected_users)} active users, and logged audit.",
        }

    if act == 'activate':
        inst.is_active = True
        if hasattr(inst, 'subscription_status'):
            inst.subscription_status = 'active'
        inst.onboarding_status = 'active'
        db.session.commit()
        write_audit(
            actor, inst.id, 'tenant_activated', 'institution', inst.id,
            {'name': inst.name, 'reason': reason},
            module='tenants', severity='high',
        )
        return {
            'success': True,
            'action': 'activate',
            'institution_id': inst.id,
            'institution_name': inst.name,
            'is_active': True,
            'subscription_status': getattr(inst, 'subscription_status', None),
            'message': f"Activated institution '{inst.name}' and logged audit.",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use status, suspend, or activate."}


# ──────────────────────────────────────────────────────────────────────────────
# 8. Deep Cross-Platform Growth & AI Spend Analytics
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def platform_admin_deep_growth_analytics(days: int = 30, **kw) -> dict:
    """Deep cross-platform KPIs: institutions, learners, DAU/MAU proxy, AI spend, enrollments, submissions, SLA."""
    window = max(1, min(_to_int(days, 30) or 30, 365))
    now = datetime.utcnow()
    since = now - timedelta(days=window)
    day_ago = now - timedelta(days=1)

    total_insts = Institution.query.count()
    active_insts = Institution.query.filter_by(is_active=True).count()
    new_insts = Institution.query.filter(Institution.created_at >= since).count()

    learner_roles = ['student', 'platform_user']
    total_learners = User.query.filter(User.role.in_(learner_roles)).count()
    new_learners = User.query.filter(User.role.in_(learner_roles), User.created_at >= since).count()

    # DAU / MAU proxy via last_login + AI usage + practice submissions
    dau_login = User.query.filter(User.last_login >= day_ago).count()
    mau_login = User.query.filter(User.last_login >= since).count()
    active_ai_users = db.session.query(func.count(func.distinct(AIUsageLog.user_id))).filter(
        AIUsageLog.created_at >= since, AIUsageLog.user_id.isnot(None)
    ).scalar() or 0

    ai_agg = db.session.query(
        func.count(AIUsageLog.id),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
        func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0),
    ).filter(AIUsageLog.created_at >= since).first()
    ai_calls = int(ai_agg[0] or 0) if ai_agg else 0
    ai_tokens = int(ai_agg[1] or 0) if ai_agg else 0
    ai_cost_usd = round(float(ai_agg[2] or 0.0), 4) if ai_agg else 0.0

    # Course enrollments & practice submissions in window
    course_enrollments = db.session.query(
        func.count(func.distinct(func.concat(PlatformProgress.user_id, ':', PlatformProgress.course_id)))
    ).filter(PlatformProgress.created_at >= since).scalar() or 0
    practice_subs = PracticeSubmission.query.filter(
        PracticeSubmission.submitted_at >= since, PracticeSubmission.is_run.is_(False)
    ).count()
    practice_accepted = PracticeSubmission.query.filter(
        PracticeSubmission.submitted_at >= since,
        PracticeSubmission.is_run.is_(False),
        PracticeSubmission.status == 'Accepted',
    ).count()

    # Ticket SLA health
    tickets_window = SupportTicket.query.filter(SupportTicket.created_at >= since).all()
    sla_met = sum(1 for t in tickets_window if t.compute_sla_status(now) in ('met', 'on_track'))
    sla_breached = sum(1 for t in tickets_window if t.compute_sla_status(now) == 'breached')
    sla_compliance_pct = round((sla_met / len(tickets_window)) * 100.0, 1) if tickets_window else 100.0

    # Top growing institutions by new users in window
    top_rows = db.session.query(
        Institution.id,
        Institution.name,
        Institution.plan,
        func.count(User.id).label('new_users'),
    ).join(User, User.institution_id == Institution.id).filter(
        User.created_at >= since
    ).group_by(Institution.id, Institution.name, Institution.plan).order_by(
        desc('new_users')
    ).limit(5).all()

    top_growing = [
        {'institution_id': iid, 'name': name, 'plan': plan, 'new_users': int(nu)}
        for iid, name, plan, nu in top_rows
    ]

    return {
        'success': True,
        'window_days': window,
        'institutions': {
            'total': total_insts,
            'active': active_insts,
            'new_in_window': new_insts,
        },
        'learners': {
            'total': total_learners,
            'new_in_window': new_learners,
            'dau_proxy_last_24h': dau_login,
            'mau_proxy_window': mau_login,
            'active_ai_users_window': int(active_ai_users),
        },
        'ai_usage': {
            'calls': ai_calls,
            'total_tokens': ai_tokens,
            'estimated_cost_usd': ai_cost_usd,
        },
        'engagement': {
            'course_enrollments': int(course_enrollments),
            'practice_submissions': practice_subs,
            'practice_accepted': practice_accepted,
            'acceptance_rate_pct': round((practice_accepted / practice_subs) * 100.0, 1) if practice_subs else 0.0,
        },
        'support_sla': {
            'tickets_in_window': len(tickets_window),
            'sla_met_or_on_track': sla_met,
            'sla_breached': sla_breached,
            'compliance_pct': sla_compliance_pct,
        },
        'top_growing_institutions': top_growing,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 9. Next-Level Tool: Global Audit Log Investigation
# ──────────────────────────────────────────────────────────────────────────────

@_db_safe
def audit_log_investigation(
    query: str = None,
    action_type: str = None,
    days: int = 7,
    limit: int = 25,
    target_institution_id: str = None,
    **kw,
) -> dict:
    """Global security & activity investigation across AuditLog (optionally scoped to one institution)."""
    from app.models.academic import AuditLog
    institution_id = target_institution_id or kw.get('target_institution_id')

    window = max(1, min(_to_int(days, 7) or 7, 365))
    cap = max(1, min(_to_int(limit, 25) or 25, 100))
    since = datetime.utcnow() - timedelta(days=window)

    q = AuditLog.query.filter(AuditLog.created_at >= since)
    if institution_id:
        q = q.filter(AuditLog.institution_id == str(institution_id).strip())
    if action_type:
        at = _coerce_str(action_type).lower()
        q = q.filter(AuditLog.action.ilike(f"%{at}%"))
    if query:
        kw_q = f"%{_coerce_str(query)}%"
        q = q.filter(or_(
            AuditLog.action.ilike(kw_q),
            AuditLog.detail.ilike(kw_q),
            AuditLog.target_type.ilike(kw_q),
            AuditLog.target_id.ilike(kw_q),
            AuditLog.module.ilike(kw_q),
        ))

    logs = q.order_by(desc(AuditLog.created_at)).limit(cap).all()

    sev_counts: dict[str, int] = {}
    action_counts: dict[str, int] = {}
    for row in logs:
        sev = str(row.severity or 'low')
        sev_counts[sev] = sev_counts.get(sev, 0) + 1
        act = str(row.action or 'unknown')
        action_counts[act] = action_counts.get(act, 0) + 1

    return {
        'success': True,
        'scope': 'institution' if institution_id else 'global',
        'institution_id': str(institution_id).strip() if institution_id else None,
        'window_days': window,
        'count': len(logs),
        'summary': {
            'by_severity': sev_counts,
            'top_actions': dict(sorted(action_counts.items(), key=lambda x: -x[1])[:10]),
        },
        'entries': [l.to_dict() for l in logs],
    }


# ──────────────────────────────────────────────────────────────────────────────
# Exported registry (3-tuple matching role_tools.py)
# ──────────────────────────────────────────────────────────────────────────────

EXTRA_PLATFORM_ADMIN_TOOLS = {
    'platform_admin_manage_incidents': (
        platform_admin_manage_incidents,
        "platform_admin_manage_incidents(action='list'|'triage'|'resolve'|'create_ticket', incident_id?, status?, severity?, resolution_note?) — List active/all platform incidents with severity KPIs, triage/acknowledge, resolve with note, or escalate into a SupportTicket.",
        'both',
    ),
    'platform_admin_manage_support_desk': (
        platform_admin_manage_support_desk,
        "platform_admin_manage_support_desk(action='list'|'sla_breaches'|'reply'|'resolve'|'escalate', ticket_id?, status?, priority?, reply_message?) — Inspect support tickets and SLA breaches, post replies, resolve tickets, or escalate priority.",
        'both',
    ),
    'platform_admin_billing_and_subscriptions': (
        platform_admin_billing_and_subscriptions,
        "platform_admin_billing_and_subscriptions(action='overview'|'list_upgrade_requests'|'approve_upgrade'|'reject_upgrade'|'invoices', request_id?, institution_id?, decision_note?) — View MRR/ARR, paid institutions, individual Pro/Ultimate subscribers, gateway status, invoices, and approve/reject pending plan upgrade requests.",
        'both',
    ),
    'platform_admin_manage_docker_envs': (
        platform_admin_manage_docker_envs,
        "platform_admin_manage_docker_envs(action='list_pending'|'list_all'|'approve'|'reject', env_id?, note?) — List custom Docker EnvironmentProfile requests and approve or reject them with audit logging.",
        'both',
    ),
    'platform_admin_manage_courses_and_problems': (
        platform_admin_manage_courses_and_problems,
        "platform_admin_manage_courses_and_problems(action='list_courses'|'update_course'|'list_problems', course_id?, free_preview_count?, is_published?, title?, difficulty?) — Manage platform courses (enrollments, free_preview_count, publish status) and browse practice problems across all difficulties by default.",
        'both',
    ),
    'platform_admin_targeted_announcement': (
        platform_admin_targeted_announcement,
        "platform_admin_targeted_announcement(title, body, target_audience='all'|'institution_admins'|'instructors'|'students'|'platform_users', priority='normal'|'warning'|'critical') — Publish a targeted platform-wide announcement with audience count and audit log.",
        'both',
    ),
    'platform_admin_safe_tenant_lifecycle': (
        platform_admin_safe_tenant_lifecycle,
        "platform_admin_safe_tenant_lifecycle(institution_id?, institution_name?, action='status'|'suspend'|'activate', reason?) — Inspect tenant health/quotas or safely suspend/activate an institution (updates is_active, subscription_status, revokes sessions on suspend, writes audit).",
        'both',
    ),
    'platform_admin_deep_growth_analytics': (
        platform_admin_deep_growth_analytics,
        "platform_admin_deep_growth_analytics(days=30) — Cross-platform growth metrics: institutions, learners, DAU/MAU proxy, AI usage & spend, course enrollments, practice submissions, ticket SLA health, and top growing institutions.",
        'both',
    ),
    'audit_log_investigation': (
        audit_log_investigation,
        "audit_log_investigation(query?, action_type?, days=7, limit=25) — Global security and operational audit log investigation with severity and action summaries.",
        'both',
    ),
}
