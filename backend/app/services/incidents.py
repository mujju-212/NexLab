"""
app/services/incidents.py — Fail-safe, deduplicated Live Platform Incident engine.
"""
import hashlib
import json
import logging
from datetime import datetime, timedelta

log = logging.getLogger(__name__)

_SEVERITY_RANK = {
    'low': 1,
    'medium': 2,
    'high': 3,
    'critical': 4,
}


def _compute_fingerprint(
    source: str,
    title: str,
    fingerprint: str | None = None,
    institution_id: str | None = None,
) -> str:
    tenant_scope = str(institution_id).strip() if institution_id else '_platform'
    if fingerprint:
        base = str(fingerprint).strip()[:128]
        raw = f'{tenant_scope}:{base}'.encode('utf-8', errors='replace')
        return hashlib.sha256(raw).hexdigest()[:32]
    raw = f'{tenant_scope}:{source}:{title}'.encode('utf-8', errors='replace')
    return hashlib.sha256(raw).hexdigest()[:32]


def _emit_incident_socket(incident_dict: dict) -> None:
    try:
        from app.extensions import socketio
        from app.models.user import User

        admins = User.query.filter_by(role='platform_admin', is_active=True).all()
        for admin in admins:
            socketio.emit('platform_incident', incident_dict, room=f'user_{admin.id}')
    except Exception:
        pass


def report_incident(
    source: str,
    title: str,
    detail: str = '',
    severity: str = 'high',
    fingerprint: str | None = None,
    metadata: dict | None = None,
    institution_id: str | None = None,
    user_id: str | None = None,
):
    """
    Record or deduplicate a platform incident.

    Strictly fail-safe & non-blocking: never raises to callers, gracefully handles
    missing tables during early boot/migrations, and never causes recursive 500s.
    """
    try:
        from app.extensions import db
        from app.models.platform_ops import PlatformIncident
        from app.notifications import notify_platform_admins

        src = (str(source or 'http_500').strip().lower())[:40]
        ttl = (str(title or 'Unnamed incident').strip())[:255]
        sev = str(severity or 'high').strip().lower()
        if sev not in _SEVERITY_RANK:
            sev = 'high'
        fp = _compute_fingerprint(src, ttl, fingerprint, institution_id=institution_id)
        now = datetime.utcnow()
        cutoff = now - timedelta(hours=24)

        meta_obj = metadata if isinstance(metadata, dict) else {}
        meta_json = json.dumps(meta_obj, default=str)[:8000] if meta_obj else None

        inst_filter = (
            PlatformIncident.institution_id.is_(None)
            if institution_id is None
            else PlatformIncident.institution_id == institution_id
        )
        existing = (
            PlatformIncident.query.filter(
                PlatformIncident.fingerprint == fp,
                inst_filter,
                PlatformIncident.status.in_(('open', 'acknowledged')),
                PlatformIncident.last_seen_at >= cutoff,
            )
            .order_by(PlatformIncident.last_seen_at.desc())
            .first()
        )

        is_new = False
        escalated_to_critical = False

        if existing:
            prev_sev = (existing.severity or 'high').lower()
            existing.occurrence_count = int(existing.occurrence_count or 1) + 1
            existing.last_seen_at = now
            if _SEVERITY_RANK.get(sev, 3) > _SEVERITY_RANK.get(prev_sev, 3):
                existing.severity = sev
                if sev == 'critical' and prev_sev != 'critical':
                    escalated_to_critical = True
            if meta_json:
                existing.metadata_json = meta_json
            if detail and not existing.detail:
                existing.detail = str(detail)[:4000]
            incident = existing
        else:
            is_new = True
            incident = PlatformIncident(
                fingerprint=fp,
                source=src,
                severity=sev,
                title=ttl,
                detail=str(detail or '')[:4000] or None,
                metadata_json=meta_json,
                institution_id=institution_id,
                user_id=user_id,
                occurrence_count=1,
                first_seen_at=now,
                last_seen_at=now,
                status='open',
            )
            db.session.add(incident)

        db.session.commit()
        incident_dict = incident.to_dict()

        if is_new or escalated_to_critical:
            _emit_incident_socket(incident_dict)
            try:
                notify_platform_admins(
                    notif_type='incident',
                    title=f'[{sev.upper()}] {ttl}'[:200],
                    message=(str(detail or f'Source: {src}')[:480]),
                    commit=True,
                )
            except Exception:
                try:
                    db.session.rollback()
                except Exception:
                    pass

        return incident_dict
    except Exception as exc:
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass
        log.debug('[incidents] report_incident skipped safely: %s', exc)
        return None
