"""
app/admin/incidents.py — Platform Admin Live Incident Engine API.

All routes require platform_admin role and record AuditLog entries on mutations.
"""
import json
import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request, g
from sqlalchemy import func, or_

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.help import SupportTicket, compute_sla_deadlines
from app.models.platform_ops import PlatformIncident, INCIDENT_SOURCES, INCIDENT_SEVERITIES, INCIDENT_STATUSES

admin_incidents_bp = Blueprint('admin_incidents', __name__, url_prefix='/api/admin/incidents')

_SEVERITY_TO_PRIORITY = {
    'critical': 'urgent',
    'high': 'high',
    'medium': 'medium',
    'low': 'low',
}


def _audit(action: str, incident: PlatformIncident, detail: str, severity: str = 'medium'):
    db.session.add(AuditLog(
        institution_id=incident.institution_id,
        actor_id=g.user_id,
        action=action,
        target_type='platform_incident',
        target_id=incident.id,
        detail=detail,
        module='Platform Incidents',
        severity=severity,
        ip_address=request.remote_addr or '',
    ))


def _generate_ticket_number() -> str:
    prefix = f"TKT-{datetime.utcnow().strftime('%Y%m%d')}-"
    count = SupportTicket.query.filter(SupportTicket.ticket_number.like(f"{prefix}%")).count()
    for offset in range(1, 50):
        cand = f"{prefix}{count + offset:04d}"
        if not SupportTicket.query.filter_by(ticket_number=cand).first():
            return cand
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


@admin_incidents_bp.route('', methods=['GET'])
@require_role('platform_admin')
def list_incidents():
    """List platform incidents with filtering, pagination, and status/severity counts."""
    status_filter = (request.args.get('status') or '').strip().lower()
    severity_filter = (request.args.get('severity') or '').strip().lower()
    source_filter = (request.args.get('source') or '').strip().lower()
    search_q = (request.args.get('q') or '').strip()

    try:
        page = max(1, int(request.args.get('page', 1) or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(200, int(request.args.get('per_page', 50) or 50)))
    except (TypeError, ValueError):
        per_page = 50

    raw_counts = (
        db.session.query(PlatformIncident.status, func.count(PlatformIncident.id))
        .group_by(PlatformIncident.status)
        .all()
    )
    cmap = {str(s): int(c) for s, c in raw_counts}
    critical_open = PlatformIncident.query.filter(
        PlatformIncident.severity == 'critical',
        PlatformIncident.status.in_(('open', 'acknowledged')),
    ).count()
    counts = {
        'open': cmap.get('open', 0),
        'acknowledged': cmap.get('acknowledged', 0),
        'resolved': cmap.get('resolved', 0),
        'critical_open': critical_open,
    }

    query = PlatformIncident.query
    if status_filter and status_filter != 'all' and status_filter in INCIDENT_STATUSES:
        query = query.filter(PlatformIncident.status == status_filter)
    if severity_filter and severity_filter != 'all' and severity_filter in INCIDENT_SEVERITIES:
        query = query.filter(PlatformIncident.severity == severity_filter)
    if source_filter and source_filter != 'all' and source_filter in INCIDENT_SOURCES:
        query = query.filter(PlatformIncident.source == source_filter)
    if search_q:
        like = f'%{search_q}%'
        query = query.filter(or_(
            PlatformIncident.title.ilike(like),
            PlatformIncident.detail.ilike(like),
            PlatformIncident.source.ilike(like),
            PlatformIncident.fingerprint.ilike(like),
        ))

    total = query.count()
    rows = (
        query.order_by(PlatformIncident.last_seen_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return jsonify({
        'incidents': [r.to_dict() for r in rows],
        'total': total,
        'page': page,
        'per_page': per_page,
        'counts': counts,
    }), 200


@admin_incidents_bp.route('/<incident_id>/acknowledge', methods=['POST'])
@require_role('platform_admin')
def acknowledge_incident(incident_id):
    incident = PlatformIncident.query.get_or_404(incident_id)
    now = datetime.utcnow()
    incident.status = 'acknowledged'
    incident.acknowledged_by = g.user_id
    incident.acknowledged_at = now
    _audit(
        'admin.incident.acknowledge',
        incident,
        f'Acknowledged incident "{incident.title}" (source={incident.source})',
        severity='medium',
    )
    db.session.commit()
    return jsonify({'incident': incident.to_dict()}), 200


@admin_incidents_bp.route('/<incident_id>/resolve', methods=['POST'])
@require_role('platform_admin')
def resolve_incident(incident_id):
    incident = PlatformIncident.query.get_or_404(incident_id)
    data = request.get_json(silent=True) or {}
    note = ''
    if isinstance(data, dict):
        note = str(data.get('resolution_note') or data.get('note') or '').strip()[:2000]
    now = datetime.utcnow()
    incident.status = 'resolved'
    incident.resolved_by = g.user_id
    incident.resolved_at = now
    incident.resolution_note = note or None
    _audit(
        'admin.incident.resolve',
        incident,
        f'Resolved incident "{incident.title}"' + (f': {note[:200]}' if note else ''),
        severity='low',
    )
    db.session.commit()
    return jsonify({'incident': incident.to_dict()}), 200


@admin_incidents_bp.route('/<incident_id>/reopen', methods=['POST'])
@require_role('platform_admin')
def reopen_incident(incident_id):
    incident = PlatformIncident.query.get_or_404(incident_id)
    incident.status = 'open'
    incident.resolved_at = None
    incident.resolved_by = None
    incident.resolution_note = None
    _audit(
        'admin.incident.reopen',
        incident,
        f'Reopened incident "{incident.title}"',
        severity='medium',
    )
    db.session.commit()
    return jsonify({'incident': incident.to_dict()}), 200


@admin_incidents_bp.route('/<incident_id>/create-ticket', methods=['POST'])
@require_role('platform_admin')
def create_ticket_from_incident(incident_id):
    incident = PlatformIncident.query.get_or_404(incident_id)
    if incident.linked_ticket_id:
        existing = SupportTicket.query.get(incident.linked_ticket_id)
        if existing:
            if existing.institution_id != incident.institution_id:
                return jsonify({'error': 'Linked ticket institution mismatch'}), 409
            return jsonify({
                'incident': incident.to_dict(),
                'ticket': existing.to_dict(include_replies=False, include_internal=True),
                'already_linked': True,
            }), 200

    now = datetime.utcnow()
    priority = _SEVERITY_TO_PRIORITY.get((incident.severity or 'high').lower(), 'high')
    fr_due, res_due = compute_sla_deadlines(priority, now)

    raw_meta = incident.get_metadata() or {}
    if isinstance(raw_meta, dict) and 'institution_id' in raw_meta:
        meta_inst = raw_meta.get('institution_id')
        if meta_inst != incident.institution_id:
            raw_meta = {k: v for k, v in raw_meta.items() if k != 'institution_id'}

    ctx = {
        'incident_id': incident.id,
        'institution_id': incident.institution_id,
        'fingerprint': incident.fingerprint,
        'source': incident.source,
        'severity': incident.severity,
        'occurrence_count': int(incident.occurrence_count or 1),
        'first_seen_at': incident.first_seen_at.isoformat() + 'Z' if incident.first_seen_at else None,
        'last_seen_at': incident.last_seen_at.isoformat() + 'Z' if incident.last_seen_at else None,
        'metadata': raw_meta,
    }
    ticket = SupportTicket(
        ticket_number=_generate_ticket_number(),
        institution_id=incident.institution_id,
        user_id=g.user_id,
        requester_role='platform_admin',
        subject=f'[Incident] {incident.title}'[:255],
        category='bug',
        priority=priority,
        message=incident.detail or f'Auto-escalated from incident {incident.id} (source: {incident.source}).',
        status='open',
        sla_first_response_due=fr_due,
        sla_resolution_due=res_due,
        sla_breached=False,
        context_json=json.dumps(ctx, default=str),
        created_at=now,
        updated_at=now,
    )
    db.session.add(ticket)
    db.session.flush()

    incident.linked_ticket_id = ticket.id
    _audit(
        'admin.incident.create_ticket',
        incident,
        f'Created support ticket #{ticket.ticket_number} from incident "{incident.title}"',
        severity='medium',
    )
    db.session.commit()
    return jsonify({
        'incident': incident.to_dict(),
        'ticket': ticket.to_dict(include_replies=False, include_internal=True),
    }), 201
