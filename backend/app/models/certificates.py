"""
Certificates, Direct Individual Subscriptions, Quests & Badges Models.
- CertificateTemplate : customizable branding/signatory templates for issued certificates
- IssuedCertificate   : verifiable certificate records (course, study_plan, contest, manual)
- UserSubscription    : per-user direct individual subscription state
- UserPlanRequest     : upgrade / plan change request queue for direct individual users
- QuestDefinition     : admin-managed daily/weekly/milestone quest catalog
- BadgeDefinition     : admin-managed badge catalog (supplements static BADGE_CATALOG)
"""
import json
import secrets
import uuid
from datetime import datetime

from app.extensions import db


def _iso(dt):
    return dt.isoformat() + 'Z' if dt else None


def _parse_json_field(val):
    if val is None:
        return None
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return json.loads(val)
        except (ValueError, TypeError):
            return None
    return None


def generate_certificate_code(prefix='NEX'):
    """Generate a unique, human-readable verification code (e.g. NEX-A1B2-C3D4-E5F6)."""
    token = secrets.token_hex(6).upper()
    return f'{prefix}-{token[:4]}-{token[4:8]}-{token[8:12]}'


class CertificateTemplate(db.Model):
    __tablename__ = 'certificate_templates'

    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name            = db.Column(db.String(120), nullable=False)
    slug            = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description     = db.Column(db.Text, nullable=True)
    accent_color    = db.Column(db.String(20), nullable=False, default='#4f46e5')
    layout_style    = db.Column(db.String(40), nullable=False, default='executive_parchment')
    signatory_name  = db.Column(db.String(120), nullable=True)
    signatory_title = db.Column(db.String(120), nullable=True)
    issuer_name     = db.Column(db.String(120), nullable=False, default='NexLab')
    logo_url        = db.Column(db.String(500), nullable=True)
    is_default      = db.Column(db.Boolean, nullable=False, default=False)
    is_active       = db.Column(db.Boolean, nullable=False, default=True)
    created_at      = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at      = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id':              self.id,
            'name':            self.name,
            'slug':            self.slug,
            'description':     self.description,
            'accent_color':    self.accent_color or '#4f46e5',
            'layout_style':    self.layout_style or 'executive_parchment',
            'signatory_name':  self.signatory_name,
            'signatory_title': self.signatory_title,
            'issuer_name':     self.issuer_name or 'NexLab',
            'logo_url':        self.logo_url,
            'is_default':      bool(self.is_default),
            'is_active':       bool(self.is_active),
            'created_at':      _iso(self.created_at),
            'updated_at':      _iso(self.updated_at),
        }


class IssuedCertificate(db.Model):
    __tablename__ = 'issued_certificates'

    id                = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    certificate_code  = db.Column(db.String(64), unique=True, nullable=False, index=True,
                                  default=generate_certificate_code)
    user_id           = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    institution_id    = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    course_slug       = db.Column(db.String(120), nullable=True)
    course_title      = db.Column(db.String(255), nullable=False)
    track_type        = db.Column(db.String(30), nullable=False, default='course', index=True)  # course | study_plan | contest | manual
    template_id       = db.Column(db.String(36), db.ForeignKey('certificate_templates.id'), nullable=True, index=True)
    status            = db.Column(db.String(20), nullable=False, default='active', index=True)  # active | revoked
    issued_at         = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    revoked_at        = db.Column(db.DateTime, nullable=True)
    revocation_reason = db.Column(db.Text, nullable=True)
    issued_by_user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    recipient_name    = db.Column(db.String(200), nullable=False)
    metadata_json     = db.Column(db.Text, nullable=True)

    template = db.relationship('CertificateTemplate', foreign_keys=[template_id])

    def to_dict(self, include_template=False):
        data = {
            'id':                self.id,
            'certificate_code':  self.certificate_code,
            'verify_url':        f'/api/certificates/verify/{self.certificate_code}',
            'user_id':           self.user_id,
            'institution_id':    self.institution_id,
            'course_slug':       self.course_slug,
            'course_title':      self.course_title,
            'track_type':        self.track_type,
            'template_id':       self.template_id,
            'status':            self.status,
            'issued_at':         _iso(self.issued_at),
            'revoked_at':        _iso(self.revoked_at),
            'revocation_reason': self.revocation_reason,
            'issued_by_user_id': self.issued_by_user_id,
            'recipient_name':    self.recipient_name,
            'metadata':          _parse_json_field(self.metadata_json),
        }
        if include_template and self.template:
            data['template'] = self.template.to_dict()
        return data


class UserSubscription(db.Model):
    __tablename__ = 'user_subscriptions'

    id                    = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id               = db.Column(db.String(36), db.ForeignKey('users.id'), unique=True, nullable=False, index=True)
    plan_key              = db.Column(db.String(50), nullable=False, default='basic', index=True)
    status                = db.Column(db.String(20), nullable=False, default='active', index=True)  # active | trialing | past_due | cancelled
    billing_cycle         = db.Column(db.String(20), nullable=False, default='monthly')  # monthly | yearly
    current_period_start  = db.Column(db.DateTime, nullable=True, default=datetime.utcnow)
    current_period_end    = db.Column(db.DateTime, nullable=True)
    auto_renew            = db.Column(db.Boolean, nullable=False, default=False)
    custom_ai_daily_calls = db.Column(db.Integer, nullable=True)
    trial_ends_at         = db.Column(db.DateTime, nullable=True)
    scheduled_plan        = db.Column(db.String(50), nullable=True)
    billing_notes         = db.Column(db.Text, nullable=True)
    custom_limits_json    = db.Column(db.Text, nullable=True)
    updated_at            = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id':                    self.id,
            'user_id':               self.user_id,
            'plan_key':              self.plan_key,
            'status':                self.status,
            'billing_cycle':         self.billing_cycle,
            'current_period_start':  _iso(self.current_period_start),
            'current_period_end':    _iso(self.current_period_end),
            'auto_renew':            bool(self.auto_renew),
            'custom_ai_daily_calls': self.custom_ai_daily_calls,
            'trial_ends_at':         _iso(self.trial_ends_at),
            'scheduled_plan':        self.scheduled_plan,
            'billing_notes':         self.billing_notes,
            'custom_limits':         json.loads(self.custom_limits_json) if self.custom_limits_json else None,
            'updated_at':            _iso(self.updated_at),
        }


class UserPlanRequest(db.Model):
    __tablename__ = 'user_plan_requests'

    id             = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id        = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False, index=True)
    current_plan   = db.Column(db.String(50), nullable=False, default='individual_free')
    requested_plan = db.Column(db.String(50), nullable=False)
    billing_cycle  = db.Column(db.String(20), nullable=False, default='monthly')  # monthly | yearly
    status         = db.Column(db.String(20), nullable=False, default='pending', index=True)  # pending | approved | rejected
    notes          = db.Column(db.Text, nullable=True)
    admin_note     = db.Column(db.Text, nullable=True)
    amount_inr     = db.Column(db.Numeric(12, 2, asdecimal=False), nullable=True)
    reviewed_by    = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)
    reviewed_at    = db.Column(db.DateTime, nullable=True)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    def to_dict(self, user_name=None, user_email=None, reviewer_name=None):
        return {
            'id':             self.id,
            'user_id':        self.user_id,
            'user_name':      user_name,
            'user_email':     user_email,
            'current_plan':   self.current_plan,
            'requested_plan': self.requested_plan,
            'billing_cycle':  self.billing_cycle,
            'status':         self.status,
            'notes':          self.notes,
            'admin_note':     self.admin_note,
            'amount_inr':     float(self.amount_inr) if self.amount_inr is not None else None,
            'reviewed_by':    self.reviewed_by,
            'reviewer_name':  reviewer_name,
            'reviewed_at':    _iso(self.reviewed_at),
            'created_at':     _iso(self.created_at),
        }


class QuestDefinition(db.Model):
    __tablename__ = 'quest_definitions'

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    slug         = db.Column(db.String(80), unique=True, nullable=False, index=True)
    title        = db.Column(db.String(160), nullable=False)
    description  = db.Column(db.Text, nullable=True)
    quest_type   = db.Column(db.String(20), nullable=False, default='daily')  # daily | weekly | milestone
    target_count = db.Column(db.Integer, nullable=False, default=1)
    xp_reward    = db.Column(db.Integer, nullable=False, default=25)
    is_active    = db.Column(db.Boolean, nullable=False, default=True)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id':           self.id,
            'slug':         self.slug,
            'title':        self.title,
            'description':  self.description,
            'quest_type':   self.quest_type,
            'target_count': self.target_count,
            'xp_reward':    self.xp_reward,
            'is_active':    bool(self.is_active),
            'created_at':   _iso(self.created_at),
        }


class BadgeDefinition(db.Model):
    __tablename__ = 'badge_definitions'

    id            = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    slug          = db.Column(db.String(80), unique=True, nullable=False, index=True)
    name          = db.Column(db.String(120), nullable=False)
    description   = db.Column(db.Text, nullable=True)
    icon          = db.Column(db.String(32), nullable=True, default='🏅')
    category      = db.Column(db.String(50), nullable=True, default='general')
    criteria_json = db.Column(db.Text, nullable=True)
    is_active     = db.Column(db.Boolean, nullable=False, default=True)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id':          self.id,
            'slug':        self.slug,
            'name':        self.name,
            'description': self.description,
            'icon':        self.icon or '🏅',
            'category':    self.category or 'general',
            'criteria':    _parse_json_field(self.criteria_json),
            'is_active':   bool(self.is_active),
            'created_at':  _iso(self.created_at),
        }


# ── Idempotent Seed Helpers ──────────────────────────────────────────────────

def seed_default_certificate_template():
    """Ensure a default NexLab certificate template exists."""
    tpl = CertificateTemplate.query.filter_by(slug='nexlab-default').first()
    if tpl:
        return tpl
    tpl = CertificateTemplate(
        name='NexLab Standard Certificate',
        slug='nexlab-default',
        description='Default certificate template issued for completed courses and study plans.',
        accent_color='#4f46e5',
        signatory_name='NexLab Academic Team',
        signatory_title='Director of Curriculum',
        issuer_name='NexLab',
        logo_url=None,
        is_default=True,
        is_active=True,
    )
    db.session.add(tpl)
    db.session.commit()
    return tpl


def seed_default_quests_and_badges():
    """Idempotently seed starter quest and badge definitions."""
    default_quests = [
        {
            'slug': 'daily-solve-1',
            'title': 'Solve 1 Problem Today',
            'description': 'Complete at least one accepted coding problem submission today.',
            'quest_type': 'daily',
            'target_count': 1,
            'xp_reward': 20,
        },
        {
            'slug': 'weekly-solve-5',
            'title': 'Weekly Sprint: 5 Problems',
            'description': 'Solve 5 problems within the current week.',
            'quest_type': 'weekly',
            'target_count': 5,
            'xp_reward': 100,
        },
        {
            'slug': 'milestone-streak-7',
            'title': '7-Day Consistency Streak',
            'description': 'Maintain an active coding streak for 7 consecutive days.',
            'quest_type': 'milestone',
            'target_count': 7,
            'xp_reward': 150,
        },
    ]
    for item in default_quests:
        if not QuestDefinition.query.filter_by(slug=item['slug']).first():
            db.session.add(QuestDefinition(**item, is_active=True))

    default_badges = [
        {'slug': 'first_solve',   'name': 'First Steps',     'description': 'Solve your first problem',           'icon': '🌱', 'category': 'milestone'},
        {'slug': 'streak_7',      'name': 'Week Warrior',    'description': '7-day streak',                       'icon': '🔥', 'category': 'streak'},
        {'slug': 'streak_30',     'name': 'Month Master',    'description': '30-day streak',                      'icon': '🔥', 'category': 'streak'},
        {'slug': 'easy_10',       'name': 'Easy Mode',       'description': 'Solve 10 Easy problems',             'icon': '✅', 'category': 'practice'},
        {'slug': 'medium_10',     'name': 'Rising Star',     'description': 'Solve 10 Medium problems',           'icon': '⚡', 'category': 'practice'},
        {'slug': 'hard_5',        'name': 'Diamond Coder',   'description': 'Solve 5 Hard problems',              'icon': '💎', 'category': 'practice'},
        {'slug': 'centurion',     'name': 'Centurion',       'description': 'Solve 100 problems',                 'icon': '💯', 'category': 'milestone'},
        {'slug': 'speed_demon',   'name': 'Speed Demon',     'description': 'Submit & accepted under 5 min',      'icon': '⚡', 'category': 'special'},
        {'slug': 'top_10',        'name': 'Top 10',          'description': 'Top 10 in institution leaderboard',  'icon': '🏆', 'category': 'ranking'},
    ]
    for item in default_badges:
        if not BadgeDefinition.query.filter_by(slug=item['slug']).first():
            db.session.add(BadgeDefinition(**item, is_active=True))

    db.session.commit()
