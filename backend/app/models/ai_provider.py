"""
AI Provider Configuration (Platform-Admin-managed encrypted keys) and
HarnessRun (persisted multi-step plan & pause/resume execution state).
"""
import uuid
from datetime import datetime
from app.extensions import db


SUPPORTED_PROVIDER_TYPES = (
    'openai',
    'anthropic',
    'gemini',
    'groq',
    'openrouter',
    'deepseek',
    'openai_compatible',
)


class AIProviderConfig(db.Model):
    """
    Platform-level (and future institution-level) LLM provider configuration.
    API keys are stored Fernet-encrypted in `api_key_encrypted` and are NEVER
    serialized back to API responses in plaintext.
    """
    __tablename__ = 'ai_provider_configs'

    id                    = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name                  = db.Column(db.String(120), nullable=False)
    provider_type         = db.Column(db.String(40), nullable=False, index=True)
    scope                 = db.Column(db.String(20), nullable=False, default='platform', index=True)
    institution_id        = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    base_url              = db.Column(db.String(512), nullable=True)
    api_key_encrypted     = db.Column(db.Text, nullable=True)
    api_key_hint          = db.Column(db.String(32), nullable=True)  # e.g. "sk-...a9f2"
    fast_model            = db.Column(db.String(160), nullable=False)
    quality_model         = db.Column(db.String(160), nullable=False)
    code_model            = db.Column(db.String(160), nullable=True)
    extra_headers         = db.Column(db.JSON, default=dict)
    priority              = db.Column(db.Integer, default=100, nullable=False, index=True)
    timeout_seconds       = db.Column(db.Integer, default=45, nullable=False)
    supports_tools        = db.Column(db.Boolean, default=True, nullable=False)
    supports_streaming    = db.Column(db.Boolean, default=True, nullable=False)
    supports_json_mode    = db.Column(db.Boolean, default=True, nullable=False)
    is_active             = db.Column(db.Boolean, default=True, nullable=False, index=True)
    last_tested_at        = db.Column(db.DateTime, nullable=True)
    last_test_status      = db.Column(db.String(20), default='untested')  # untested | ok | error
    last_test_error       = db.Column(db.Text, nullable=True)
    last_test_latency_ms  = db.Column(db.Integer, nullable=True)
    created_by            = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    created_at            = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at            = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    _REDACTED_HEADER_NAMES = frozenset({
        'authorization',
        'x-api-key',
        'api-key',
        'proxy-authorization',
        'x-goog-api-key',
        'cookie',
    })

    def to_dict(self, circuit_state: dict = None):
        raw_headers = self.extra_headers if isinstance(self.extra_headers, dict) else {}
        safe_headers = {
            k: ('[REDACTED]' if str(k).strip().lower() in self._REDACTED_HEADER_NAMES else v)
            for k, v in raw_headers.items()
        }
        return {
            'id': self.id,
            'name': self.name,
            'provider_type': self.provider_type,
            'scope': self.scope,
            'institution_id': self.institution_id,
            'base_url': self.base_url or '',
            'has_api_key': bool(self.api_key_encrypted),
            'api_key_masked': self.api_key_hint or ('Configured' if self.api_key_encrypted else ''),
            'fast_model': self.fast_model,
            'quality_model': self.quality_model,
            'code_model': self.code_model or self.quality_model,
            'extra_headers': safe_headers,
            'priority': self.priority,
            'timeout_seconds': self.timeout_seconds,
            'supports_tools': bool(self.supports_tools),
            'supports_streaming': bool(self.supports_streaming),
            'supports_json_mode': bool(self.supports_json_mode),
            'is_active': bool(self.is_active),
            'last_tested_at': self.last_tested_at.isoformat() if self.last_tested_at else None,
            'last_test_status': self.last_test_status or 'untested',
            'last_test_error': self.last_test_error,
            'last_test_latency_ms': self.last_test_latency_ms,
            'circuit_state': circuit_state or {'state': 'closed', 'cooldown_remaining_s': 0},
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class HarnessRun(db.Model):
    """
    Persisted state machine for a single NexLab AI Harness execution.
    Tracks multi-step plan todos, tool call observations, and pause/resume
    state when a high-impact tool awaits user confirmation.
    """
    __tablename__ = 'ai_harness_runs'

    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id      = db.Column(db.String(36), db.ForeignKey('admin_chat_sessions.id', ondelete='SET NULL'), nullable=True, index=True)
    institution_id  = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    user_id         = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    role            = db.Column(db.String(30), nullable=False, default='student')
    mode            = db.Column(db.String(20), nullable=False, default='chat')
    status          = db.Column(db.String(30), nullable=False, default='running', index=True)
    # running | awaiting_confirmation | completed | failed | cancelled
    prompt          = db.Column(db.Text, nullable=False)
    plan_steps      = db.Column(db.JSON, default=list)
    tool_calls      = db.Column(db.JSON, default=list)
    pending_action  = db.Column(db.JSON, nullable=True)
    resume_state    = db.Column(db.JSON, nullable=True)
    provider_used   = db.Column(db.String(40), nullable=True)
    model_used      = db.Column(db.String(160), nullable=True)
    total_tokens    = db.Column(db.Integer, default=0)
    latency_ms      = db.Column(db.Integer, default=0)
    error_message   = db.Column(db.Text, nullable=True)
    created_at      = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at      = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at    = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'session_id': self.session_id,
            'institution_id': self.institution_id,
            'user_id': self.user_id,
            'role': self.role,
            'mode': self.mode,
            'status': self.status,
            'prompt': self.prompt,
            'plan_steps': self.plan_steps or [],
            'tool_calls': self.tool_calls or [],
            'pending_action': self.pending_action,
            'provider_used': self.provider_used,
            'model_used': self.model_used,
            'total_tokens': self.total_tokens or 0,
            'latency_ms': self.latency_ms or 0,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }
