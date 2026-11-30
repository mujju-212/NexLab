"""
AI Budget & Burn-Rate Alert Service.

Evaluates calendar-month USD spend thresholds (50%, 80%, 100%), 3x 24-hour
burn-rate spikes against the 7-day rolling baseline (days -8 to -1), and
automatic model-downgrade events.

Alerts are persisted to ``AIBudgetAlert``, audited in ``SecurityEvent``, and
dispatched to active ``institution_admin`` users via in-app ``Notification``
(always fail-safe so alerting never breaks AI calls).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func

log = logging.getLogger(__name__)

_THRESHOLDS: tuple[tuple[int, str, str], ...] = (
    (50, 'threshold_50', 'warning'),
    (80, 'threshold_80', 'high'),
    (100, 'threshold_100', 'critical'),
)
_MIN_BURN_SPIKE_USD = 0.05
_BURN_SPIKE_MULTIPLIER = 3.0


def _current_billing_period(now: datetime) -> str:
    return now.strftime('%Y-%m')


def _current_day_period(now: datetime) -> str:
    return now.strftime('%Y-%m-%d')


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _sum_spend(institution_id: str, start_dt: datetime, end_dt: datetime | None = None) -> float:
    from app.extensions import db
    from app.models.ai_usage import AIUsageLog

    query = (
        db.session.query(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0))
        .filter(
            AIUsageLog.institution_id == institution_id,
            AIUsageLog.created_at >= start_dt,
            AIUsageLog.success.is_(True),
        )
    )
    if end_dt is not None:
        query = query.filter(AIUsageLog.created_at < end_dt)
    val = query.scalar()
    return round(float(val or 0.0), 6)


def _alert_exists(institution_id: str, alert_type: str, billing_period: str) -> bool:
    from app.models.ai_worldclass import AIBudgetAlert

    return (
        AIBudgetAlert.query.filter_by(
            institution_id=institution_id,
            alert_type=alert_type,
            billing_period=billing_period,
        ).first()
        is not None
    )


def _build_alert_message(
    alert_type: str,
    spend_usd: float,
    budget_usd: float | None,
    utilization_pct: float,
    current_24h: float,
    baseline_daily: float,
) -> tuple[str, str]:
    if alert_type == 'threshold_50':
        return (
            'AI Budget 50% Reached',
            f'Monthly AI spend has reached ${spend_usd:.4f} of ${budget_usd:.2f} ({utilization_pct:.1f}%).',
        )
    if alert_type == 'threshold_80':
        return (
            'AI Budget 80% Reached',
            f'Monthly AI spend has reached ${spend_usd:.4f} of ${budget_usd:.2f} ({utilization_pct:.1f}%). '
            'Model auto-downgrade may activate soon.',
        )
    if alert_type == 'threshold_100':
        return (
            'AI Budget 100% Exceeded',
            f'Monthly AI spend has reached ${spend_usd:.4f} of ${budget_usd:.2f} ({utilization_pct:.1f}%).',
        )
    if alert_type == 'burn_spike_3x':
        return (
            'AI Spend Burn-Rate Spike (3x)',
            f'Last 24h AI spend (${current_24h:.4f}) is >= 3x the 7-day daily average (${baseline_daily:.4f}).',
        )
    if alert_type == 'auto_downgrade':
        budget_str = f'${budget_usd:.2f}' if budget_usd else 'configured budget'
        return (
            'AI Model Auto-Downgrade Activated',
            f'Requests were automatically downgraded to the fast pool at ${spend_usd:.4f} / {budget_str} '
            f'({utilization_pct:.1f}%).',
        )
    return (
        f'AI Budget Alert ({alert_type})',
        f'AI spend alert triggered at ${spend_usd:.4f}.',
    )


def _record_security_event(
    institution_id: str,
    trigger_user_id: str | None,
    alert_type: str,
    severity: str,
    title: str,
    details: dict[str, Any],
) -> None:
    try:
        from app.extensions import db
        from app.models.ai_governance import SecurityEvent

        ev = SecurityEvent(
            institution_id=institution_id,
            user_id=trigger_user_id,
            user_name='System' if not trigger_user_id else str(trigger_user_id),
            event_type=f'ai_budget_{alert_type}'[:50],
            title=title[:150],
            severity=severity if severity in ('low', 'medium', 'high', 'critical') else 'medium',
            details=json.dumps(details),
        )
        db.session.add(ev)
        db.session.commit()
    except Exception as exc:
        log.warning('[ai.budget_alerts] SecurityEvent write failed (non-fatal): %s', exc)
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass


def _notify_admins(institution_id: str, title: str, message: str) -> None:
    try:
        from app.notifications import notify_institution_admins

        notify_institution_admins(
            institution_id=institution_id,
            notif_type='billing',
            title=title,
            message=message,
            commit=True,
        )
    except Exception as exc:
        log.warning('[ai.budget_alerts] admin notification failed (non-fatal): %s', exc)
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass


def evaluate_budget_and_burn_rate(
    institution_id: str | None,
    trigger_user_id: str | None = None,
    auto_downgraded: bool = False,
) -> list[dict]:
    """
    Evaluate calendar-month USD spend, 24h burn-rate spike, and auto-downgrade
    state for ``institution_id``. Creates deduplicated ``AIBudgetAlert`` rows,
    audits via ``SecurityEvent``, and notifies active ``institution_admin`` users.

    Returns a list of serialized dicts for newly created alerts.
    """
    if not institution_id:
        return []

    created_alerts: list[dict] = []
    try:
        from app.extensions import db
        from app.models.ai_usage import AIPolicy
        from app.models.ai_worldclass import AIBudgetAlert

        now = datetime.utcnow()
        month_period = _current_billing_period(now)
        day_period = _current_day_period(now)
        month_start = _month_start(now)

        policy = AIPolicy.query.get(institution_id)
        budget_usd = (
            float(policy.monthly_budget_usd)
            if (policy is not None and policy.monthly_budget_usd is not None)
            else None
        )
        auto_downgrade_pct = (
            int(policy.auto_downgrade_at_pct)
            if (policy is not None and policy.auto_downgrade_at_pct is not None)
            else 80
        )

        month_spend = _sum_spend(institution_id, month_start)
        utilization_pct = (
            round((month_spend / budget_usd) * 100.0, 2)
            if (budget_usd is not None and budget_usd > 0)
            else 0.0
        )

        # 24h spend vs 7-day rolling daily average (days -8 to -1)
        current_24h = _sum_spend(institution_id, now - timedelta(hours=24), now)
        baseline_7d = _sum_spend(institution_id, now - timedelta(days=8), now - timedelta(days=1))
        baseline_daily = round(baseline_7d / 7.0, 6)

        pending: list[tuple[str, str, str, float, dict[str, Any]]] = []

        # Monthly budget thresholds: 50%, 80%, 100%
        if budget_usd is not None and budget_usd > 0:
            for pct_limit, alert_type, severity in _THRESHOLDS:
                if utilization_pct >= pct_limit:
                    pending.append((
                        alert_type,
                        month_period,
                        severity,
                        month_spend,
                        {
                            'billing_period': month_period,
                            'threshold_pct': pct_limit,
                            'spend_usd': month_spend,
                            'monthly_budget_usd': budget_usd,
                            'utilization_pct': utilization_pct,
                        },
                    ))

        # 24h burn-rate spike >= 3x baseline and >= $0.05
        if current_24h >= _MIN_BURN_SPIKE_USD and current_24h >= (_BURN_SPIKE_MULTIPLIER * baseline_daily):
            pending.append((
                'burn_spike_3x',
                day_period,
                'high',
                current_24h,
                {
                    'billing_period': day_period,
                    'current_24h_usd': current_24h,
                    'baseline_daily_usd': baseline_daily,
                    'baseline_7d_total_usd': baseline_7d,
                    'multiplier': (
                        round(current_24h / baseline_daily, 2) if baseline_daily > 0 else None
                    ),
                },
            ))

        # Auto-downgrade event
        if auto_downgraded:
            pending.append((
                'auto_downgrade',
                month_period,
                'high',
                month_spend,
                {
                    'billing_period': month_period,
                    'spend_usd': month_spend,
                    'monthly_budget_usd': budget_usd,
                    'auto_downgrade_at_pct': auto_downgrade_pct,
                    'utilization_pct': utilization_pct,
                },
            ))

        for alert_type, period_key, severity, amount_usd, details in pending:
            if _alert_exists(institution_id, alert_type, period_key):
                continue

            title, message = _build_alert_message(
                alert_type=alert_type,
                spend_usd=month_spend,
                budget_usd=budget_usd,
                utilization_pct=utilization_pct,
                current_24h=current_24h,
                baseline_daily=baseline_daily,
            )

            alert = AIBudgetAlert(
                institution_id=institution_id,
                alert_type=alert_type,
                severity=severity,
                billing_period=period_key,
                current_spend_usd=amount_usd,
                budget_usd=budget_usd,
                pct_used=utilization_pct,
                baseline_daily_usd=baseline_daily,
                current_daily_usd=current_24h,
                message=message,
            )
            db.session.add(alert)
            db.session.commit()

            alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else {
                'id': getattr(alert, 'id', None),
                'institution_id': institution_id,
                'alert_type': alert_type,
                'severity': severity,
                'billing_period': period_key,
                'spend_usd': amount_usd,
                'budget_usd': budget_usd,
                'utilization_pct': utilization_pct,
                'message': message,
            }
            created_alerts.append(alert_dict)

            _record_security_event(
                institution_id=institution_id,
                trigger_user_id=trigger_user_id,
                alert_type=alert_type,
                severity=severity,
                title=title,
                details=details,
            )
            _notify_admins(institution_id, title, message)
    except Exception as exc:
        log.warning('[ai.budget_alerts] evaluate_budget_and_burn_rate failed (non-fatal): %s', exc)
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass

    return created_alerts


def list_budget_alerts(
    institution_id: str | None = None,
    unacknowledged_only: bool = False,
    limit: int = 50,
) -> list[dict]:
    """List persisted ``AIBudgetAlert`` rows, newest first."""
    from app.models.ai_worldclass import AIBudgetAlert

    safe_limit = max(1, min(int(limit or 50), 200))
    query = AIBudgetAlert.query
    if institution_id:
        query = query.filter_by(institution_id=institution_id)
    if unacknowledged_only:
        if hasattr(AIBudgetAlert, 'acknowledged_at'):
            query = query.filter(AIBudgetAlert.acknowledged_at.is_(None))
        elif hasattr(AIBudgetAlert, 'acknowledged'):
            query = query.filter(AIBudgetAlert.acknowledged.is_(False))
    rows = query.order_by(AIBudgetAlert.created_at.desc()).limit(safe_limit).all()
    return [row.to_dict() for row in rows]


def acknowledge_budget_alert(
    alert_id: str,
    actor_user_id: str,
    actor_role: str,
    actor_institution_id: str | None,
) -> tuple[dict, int]:
    """Acknowledge a budget alert with role and tenant-isolation checks."""
    from app.extensions import db
    from app.models.ai_worldclass import AIBudgetAlert

    alert = AIBudgetAlert.query.get(alert_id)
    if alert is None:
        return {'error': 'Budget alert not found.'}, 404

    if actor_role not in ('platform_admin', 'admin'):
        if actor_role != 'institution_admin' or not actor_institution_id or alert.institution_id != actor_institution_id:
            return {'error': 'Forbidden: cannot acknowledge alerts for another institution.'}, 403

    if hasattr(alert, 'acknowledged'):
        alert.acknowledged = True
    if hasattr(alert, 'acknowledged_by'):
        alert.acknowledged_by = actor_user_id
    if hasattr(alert, 'acknowledged_at'):
        alert.acknowledged_at = datetime.utcnow()

    db.session.commit()
    return alert.to_dict(), 200
