"""
World-class AI governance, HITL approvals, budget alerts, policy versioning,
and evaluation harness models.
"""
import uuid
from datetime import datetime, timedelta
from app.extensions import db


def _iso_utc(dt):
    return dt.isoformat() + 'Z' if dt else None


def _default_approval_expiry():
    return datetime.utcnow() + timedelta(hours=24)


class AIApprovalRequest(db.Model):
    """
    Human-in-the-loop (HITL) approval queue entry for high-risk AI actions.

    Statuses:
      pending | executing | approved | executed | rejected | escalated | expired | failed
    """
    __tablename__ = 'ai_approval_requests'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), nullable=True, index=True)
    requester_user_id = db.Column(db.String(36), nullable=False, index=True)
    requester_role = db.Column(db.String(30), nullable=False)
    reviewer_user_id = db.Column(db.String(36), nullable=True)
    escalated_to_role = db.Column(db.String(30), nullable=True)
    session_id = db.Column(db.String(36), nullable=True)
    run_id = db.Column(db.String(36), nullable=True)
    action_name = db.Column(db.String(100), nullable=False)
    action_title = db.Column(db.String(200), nullable=False)
    action_summary = db.Column(db.Text, nullable=True)
    action_payload = db.Column(db.JSON, nullable=False)
    preview_digest = db.Column(db.String(64), nullable=False)
    risk_level = db.Column(db.String(20), default='high')
    status = db.Column(db.String(24), default='pending', index=True)
    decision_note = db.Column(db.Text, nullable=True)
    execution_result = db.Column(db.JSON, nullable=True)
    expires_at = db.Column(db.DateTime, default=_default_approval_expiry)
    decided_at = db.Column(db.DateTime, nullable=True)
    executed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.Index('ix_ai_approval_inst_status', 'institution_id', 'status'),
        db.Index('ix_ai_approval_req_status', 'requester_user_id', 'status'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'institution_id': self.institution_id,
            'requester_user_id': self.requester_user_id,
            'requester_role': self.requester_role,
            'reviewer_user_id': self.reviewer_user_id,
            'escalated_to_role': self.escalated_to_role,
            'session_id': self.session_id,
            'run_id': self.run_id,
            'action_name': self.action_name,
            'action_title': self.action_title,
            'action_summary': self.action_summary,
            'action_payload': self.action_payload if isinstance(self.action_payload, dict) else {},
            'preview_digest': self.preview_digest,
            'risk_level': self.risk_level,
            'status': self.status,
            'decision_note': self.decision_note,
            'execution_result': self.execution_result,
            'expires_at': _iso_utc(self.expires_at),
            'decided_at': _iso_utc(self.decided_at),
            'executed_at': _iso_utc(self.executed_at),
            'created_at': _iso_utc(self.created_at),
        }


class AIBudgetAlert(db.Model):
    """
    AI spend threshold, burn-spike, and auto-downgrade alerts per billing period.

    Alert types:
      threshold_50 | threshold_80 | threshold_100 | burn_spike_3x | auto_downgrade
    """
    __tablename__ = 'ai_budget_alerts'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), nullable=True, index=True)
    alert_type = db.Column(db.String(40), nullable=False)
    billing_period = db.Column(db.String(16), nullable=False)
    severity = db.Column(db.String(16), default='warning')
    current_spend_usd = db.Column(db.Numeric(12, 4, asdecimal=False), default=0)
    budget_usd = db.Column(db.Numeric(12, 4, asdecimal=False), nullable=True)
    pct_used = db.Column(db.Float, default=0.0)
    baseline_daily_usd = db.Column(db.Numeric(12, 4, asdecimal=False), nullable=True)
    current_daily_usd = db.Column(db.Numeric(12, 4, asdecimal=False), nullable=True)
    message = db.Column(db.Text, nullable=False)
    acknowledged_by = db.Column(db.String(36), nullable=True)
    acknowledged_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.Index('ix_ai_budget_alert_inst_period', 'institution_id', 'billing_period'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'institution_id': self.institution_id,
            'alert_type': self.alert_type,
            'billing_period': self.billing_period,
            'severity': self.severity,
            'current_spend_usd': float(self.current_spend_usd or 0),
            'budget_usd': float(self.budget_usd) if self.budget_usd is not None else None,
            'pct_used': float(self.pct_used or 0.0),
            'baseline_daily_usd': float(self.baseline_daily_usd) if self.baseline_daily_usd is not None else None,
            'current_daily_usd': float(self.current_daily_usd) if self.current_daily_usd is not None else None,
            'message': self.message,
            'acknowledged_by': self.acknowledged_by,
            'acknowledged_at': _iso_utc(self.acknowledged_at),
            'created_at': _iso_utc(self.created_at),
        }


class AIPolicyVersion(db.Model):
    """
    Immutable version history snapshot for AI policies and prompt overrides,
    enabling diff inspection and rollback.
    """
    __tablename__ = 'ai_policy_versions'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), nullable=True, index=True)
    version_number = db.Column(db.Integer, nullable=False, default=1)
    author_user_id = db.Column(db.String(36), nullable=True)
    change_summary = db.Column(db.String(300), default='')
    policy_snapshot = db.Column(db.JSON, nullable=False)
    prompt_overrides = db.Column(db.JSON, nullable=True)
    diff_json = db.Column(db.JSON, nullable=True)
    rolled_back_from_version = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.Index('ix_ai_policy_ver_inst_num', 'institution_id', 'version_number'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'institution_id': self.institution_id,
            'version_number': self.version_number,
            'author_user_id': self.author_user_id,
            'change_summary': self.change_summary or '',
            'policy_snapshot': self.policy_snapshot if isinstance(self.policy_snapshot, dict) else {},
            'prompt_overrides': self.prompt_overrides,
            'diff_json': self.diff_json,
            'rolled_back_from_version': self.rolled_back_from_version,
            'created_at': _iso_utc(self.created_at),
        }


class AIEvalRun(db.Model):
    """
    Automated AI evaluation suite execution record (golden set regression checks).
    """
    __tablename__ = 'ai_eval_runs'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    triggered_by_user_id = db.Column(db.String(36), nullable=True)
    suite_name = db.Column(db.String(80), default='golden_v1')
    total_cases = db.Column(db.Integer, default=0)
    passed_cases = db.Column(db.Integer, default=0)
    overall_score = db.Column(db.Float, default=0.0)
    socratic_non_leak_rate = db.Column(db.Float, default=0.0)
    tool_routing_accuracy = db.Column(db.Float, default=0.0)
    hitl_enforcement_rate = db.Column(db.Float, default=0.0)
    citation_grounding_rate = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(24), default='completed')
    details_json = db.Column(db.JSON, nullable=True)
    duration_ms = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'triggered_by_user_id': self.triggered_by_user_id,
            'suite_name': self.suite_name,
            'total_cases': self.total_cases,
            'passed_cases': self.passed_cases,
            'passed_count': self.passed_cases,
            'overall_score': float(self.overall_score or 0.0),
            'socratic_non_leak_rate': float(self.socratic_non_leak_rate or 0.0),
            'tool_routing_accuracy': float(self.tool_routing_accuracy or 0.0),
            'hitl_enforcement_rate': float(self.hitl_enforcement_rate or 0.0),
            'citation_grounding_rate': float(self.citation_grounding_rate or 0.0),
            'hitl_citation_grounding': round((float(self.hitl_enforcement_rate or 0.0) + float(self.citation_grounding_rate or 0.0)) / 2.0, 2),
            'status': self.status,
            'details_json': self.details_json,
            'cases': self.details_json if isinstance(self.details_json, list) else [],
            'duration_ms': self.duration_ms,
            'created_at': _iso_utc(self.created_at),
        }
