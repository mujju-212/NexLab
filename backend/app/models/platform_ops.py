"""
app/models/platform_ops.py — Platform Announcements & DB-backed AI Model Pricing.
"""
import json
import uuid
from datetime import datetime
from app.extensions import db


class PlatformAnnouncement(db.Model):
    __tablename__ = 'platform_announcements'

    id                 = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title              = db.Column(db.String(160), nullable=False)
    body               = db.Column(db.Text, nullable=False)
    priority           = db.Column(db.String(20), default='info', nullable=False)          # info | warning | critical
    audience_type      = db.Column(db.String(40), default='institution_admins', nullable=False, index=True)
    # all | institution_admins | instructors | students | platform_users | plan | institution
    target_filter_json = db.Column(db.Text, nullable=True)
    status             = db.Column(db.String(20), default='sent', nullable=False, index=True)  # draft | scheduled | sent | failed
    scheduled_for      = db.Column(db.DateTime, nullable=True, index=True)
    sent_at            = db.Column(db.DateTime, nullable=True)
    recipient_count    = db.Column(db.Integer, default=0, nullable=False)
    read_count         = db.Column(db.Integer, default=0, nullable=False)
    retry_count        = db.Column(db.Integer, default=0, nullable=False)
    last_error         = db.Column(db.Text, nullable=True)
    created_by         = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    created_at         = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def get_target_filter(self) -> dict:
        if not self.target_filter_json:
            return {}
        try:
            parsed = json.loads(self.target_filter_json)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    def to_dict(self):
        return {
            'id':                 self.id,
            'title':              self.title,
            'body':               self.body,
            'message':            self.body,  # backward-compat alias
            'priority':           self.priority or 'info',
            'audience_type':      self.audience_type or 'institution_admins',
            'target_filter':      self.get_target_filter(),
            'target_filter_json': self.target_filter_json,
            'status':             self.status or 'sent',
            'scheduled_for':      self.scheduled_for.isoformat() + 'Z' if self.scheduled_for else None,
            'sent_at':            self.sent_at.isoformat() + 'Z' if self.sent_at else None,
            'recipient_count':    int(self.recipient_count or 0),
            'sent_to':            int(self.recipient_count or 0),  # backward-compat alias
            'read_count':         int(self.read_count or 0),
            'retry_count':        int(self.retry_count or 0),
            'last_error':         self.last_error,
            'created_by':         self.created_by,
            'actor_id':           self.created_by,  # backward-compat alias
            'created_at':         self.created_at.isoformat() + 'Z' if self.created_at else None,
        }


class AIModelPricing(db.Model):
    __tablename__ = 'ai_model_pricing'

    id                     = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider               = db.Column(db.String(40), nullable=False, index=True)
    model                  = db.Column(db.String(120), nullable=False, unique=True, index=True)
    prompt_cost_per_1m     = db.Column(db.Float, nullable=False, default=0.0)
    completion_cost_per_1m = db.Column(db.Float, nullable=False, default=0.0)
    is_active              = db.Column(db.Boolean, default=True, nullable=False, index=True)
    effective_from         = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at             = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id':                     self.id,
            'provider':               self.provider,
            'model':                  self.model,
            'prompt_cost_per_1m':     float(self.prompt_cost_per_1m or 0.0),
            'completion_cost_per_1m': float(self.completion_cost_per_1m or 0.0),
            'is_active':              bool(self.is_active),
            'effective_from':         self.effective_from.isoformat() + 'Z' if self.effective_from else None,
            'updated_at':             self.updated_at.isoformat() + 'Z' if self.updated_at else None,
        }


DEFAULT_AI_PRICING = (
    ('deepseek',   'deepseek-v4',               0.14, 0.28),
    ('groq',       'llama-3.3-70b-versatile',   0.59, 0.79),
    ('groq',       'llama-3.1-8b-instant',      0.05, 0.08),
    ('openrouter', 'openrouter/auto',           0.50, 1.50),
    ('gemini',     'gemini-flash-latest',       0.075, 0.30),
    ('gemini',     'gemini-3-flash-preview',    0.10, 0.40),
)


def seed_default_ai_pricing(commit: bool = True) -> int:
    """Idempotently seed default AI model pricing rows."""
    inserted = 0
    for provider, model, prompt_cost, completion_cost in DEFAULT_AI_PRICING:
        existing = AIModelPricing.query.filter_by(model=model).first()
        if not existing:
            db.session.add(AIModelPricing(
                provider=provider,
                model=model,
                prompt_cost_per_1m=prompt_cost,
                completion_cost_per_1m=completion_cost,
                is_active=True,
                effective_from=datetime.utcnow(),
            ))
            inserted += 1
    if inserted and commit:
        db.session.commit()
    return inserted
