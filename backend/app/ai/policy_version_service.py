"""
AI Policy Versioning & Rollback Service.

Provides structured diffing, immutable version snapshots in ``AIPolicyVersion``,
history listing, and safe rollback of ``AIPolicy`` settings with
``SecurityEvent`` audit logging.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import func

log = logging.getLogger(__name__)

_RESTORABLE_POLICY_FIELDS: tuple[str, ...] = (
    'monthly_budget_usd',
    'auto_downgrade_at_pct',
    'disabled_tools_json',
    'ai_enabled_global',
    'ai_enabled_students',
    'ai_enabled_instructors',
    'daily_token_quota',
    'monthly_token_quota',
    'hard_stop',
)


def compute_policy_diff(old_snapshot: dict, new_snapshot: dict) -> dict:
    """Return ``{field: {'before': old_v, 'after': new_v}}`` for all changed keys."""
    old_d = old_snapshot if isinstance(old_snapshot, dict) else {}
    new_d = new_snapshot if isinstance(new_snapshot, dict) else {}
    diff: dict[str, dict[str, Any]] = {}
    all_keys = sorted(set(old_d.keys()) | set(new_d.keys()))
    for key in all_keys:
        old_val = old_d.get(key)
        new_val = new_d.get(key)
        if old_val != new_val:
            diff[key] = {'before': old_val, 'after': new_val}
    return diff


def _parse_json_dict(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except (ValueError, TypeError):
            pass
    return {}


def snapshot_policy_version(
    institution_id: str | None,
    author_user_id: str | None,
    policy_snapshot: dict,
    prompt_overrides: dict | None = None,
    change_summary: str = '',
    rolled_back_from_version: int | None = None,
):
    """
    Create and persist a new ``AIPolicyVersion`` with an auto-incremented
    ``version_number`` per ``institution_id`` and computed ``diff_json``.
    """
    from app.extensions import db
    from app.models.ai_worldclass import AIPolicyVersion

    latest = (
        AIPolicyVersion.query
        .filter_by(institution_id=institution_id)
        .order_by(AIPolicyVersion.version_number.desc())
        .first()
    )
    if latest is not None:
        next_version = int(latest.version_number or 0) + 1
        old_snap = _parse_json_dict(getattr(latest, 'policy_snapshot', None) or getattr(latest, 'policy_snapshot_json', None))
    else:
        max_ver = (
            db.session.query(func.max(AIPolicyVersion.version_number))
            .filter(AIPolicyVersion.institution_id == institution_id)
            .scalar()
        )
        next_version = int(max_ver or 0) + 1
        old_snap = {}

    new_snap = policy_snapshot if isinstance(policy_snapshot, dict) else {}
    diff = compute_policy_diff(old_snap, new_snap)

    version_row = AIPolicyVersion(
        institution_id=institution_id,
        version_number=next_version,
        author_user_id=author_user_id,
        policy_snapshot=new_snap,
        prompt_overrides=prompt_overrides or {},
        diff_json=diff,
        change_summary=(change_summary or '')[:300],
        rolled_back_from_version=rolled_back_from_version,
    )
    db.session.add(version_row)
    db.session.commit()
    return version_row


def list_policy_versions(
    institution_id: str | None = None,
    limit: int = 30,
) -> list[dict]:
    """List ``AIPolicyVersion`` records ordered newest-first."""
    from app.models.ai_worldclass import AIPolicyVersion

    safe_limit = max(1, min(int(limit or 30), 200))
    query = AIPolicyVersion.query
    if institution_id is not None:
        query = query.filter_by(institution_id=institution_id)
    rows = query.order_by(
        AIPolicyVersion.version_number.desc(),
        AIPolicyVersion.created_at.desc(),
    ).limit(safe_limit).all()
    return [row.to_dict() for row in rows]


def rollback_policy_version(version_id: str, actor_user_id: str) -> tuple[dict, int]:
    """
    Restore ``AIPolicy`` fields from the target ``AIPolicyVersion``, persist a
    new snapshot with ``rolled_back_from_version=target.version_number``, and
    write a ``SecurityEvent`` audit log.
    """
    from app.extensions import db
    from app.models.ai_governance import SecurityEvent
    from app.models.ai_usage import AIPolicy
    from app.models.ai_worldclass import AIPolicyVersion

    target = AIPolicyVersion.query.get(version_id)
    if target is None:
        return {'error': 'Policy version not found.'}, 404

    institution_id = target.institution_id
    if not institution_id:
        return {'error': 'Cannot rollback policy version without an institution_id.'}, 400

    snapshot = _parse_json_dict(getattr(target, 'policy_snapshot', None) or getattr(target, 'policy_snapshot_json', None))
    prompt_overrides = _parse_json_dict(getattr(target, 'prompt_overrides', None) or getattr(target, 'prompt_overrides_json', None))

    policy = AIPolicy.get_or_create(institution_id, updated_by=actor_user_id)
    for field in _RESTORABLE_POLICY_FIELDS:
        if field in snapshot:
            setattr(policy, field, snapshot[field])
        elif field == 'disabled_tools_json' and 'disabled_tools' in snapshot:
            dt = snapshot['disabled_tools']
            policy.disabled_tools_json = json.dumps(dt) if isinstance(dt, dict) else dt
    policy.updated_by = actor_user_id
    db.session.commit()

    restored_snapshot = {
        field: getattr(policy, field) for field in _RESTORABLE_POLICY_FIELDS
    }
    new_version = snapshot_policy_version(
        institution_id=institution_id,
        author_user_id=actor_user_id,
        policy_snapshot=restored_snapshot,
        prompt_overrides=prompt_overrides,
        change_summary=f'Rolled back to version {target.version_number}',
        rolled_back_from_version=target.version_number,
    )

    try:
        ev = SecurityEvent(
            institution_id=institution_id,
            user_id=actor_user_id,
            user_name=str(actor_user_id or 'Unknown'),
            event_type='ai_policy_rollback',
            title=f'AI Policy Rolled Back to v{target.version_number}'[:150],
            severity='medium',
            details=json.dumps({
                'target_version_id': target.id,
                'target_version_number': target.version_number,
                'new_version_id': new_version.id,
                'new_version_number': new_version.version_number,
            }),
        )
        db.session.add(ev)
        db.session.commit()
    except Exception as exc:
        log.warning('[ai.policy_version] SecurityEvent write failed (non-fatal): %s', exc)
        try:
            db.session.rollback()
        except Exception:
            pass

    return {
        'version': new_version.to_dict(),
        'rolled_back_from_version': target.version_number,
        'policy': policy.to_dict(),
    }, 200
