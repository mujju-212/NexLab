import uuid
from datetime import datetime
from app.extensions import db
from app.models.academic import AuditLog  # noqa: F401 re-export for backward compat


class Institution(db.Model):
    __tablename__ = 'institutions'

    id              = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name            = db.Column(db.Text, nullable=False)
    code            = db.Column(db.String(20), unique=True, nullable=False)  # e.g. "KCT"
    institution_type = db.Column(db.String(30))         # University | College | School | Coaching
    email_domain    = db.Column(db.Text)                # e.g. "kct.ac.in"
    logo_url        = db.Column(db.Text)
    address         = db.Column(db.Text)
    contact_email   = db.Column(db.Text)
    phone           = db.Column(db.String(20))          # includes country code, e.g. "+91XXXXXXXXXX"
    website         = db.Column(db.Text)                # must start with http:// or https://
    plan            = db.Column(db.String(20), default='free', index=True)   # free | pro | enterprise
    is_active       = db.Column(db.Boolean, default=True, index=True)
    # Timestamp is stamped when onboarding COMPLETES, not at creation —
    # a fresh tenant has no users/experiments yet and must show as pending.
    onboarded_at    = db.Column(db.DateTime)

    # ── Billing ──────────────────────────────────────────────────────────
    plan_updated_at        = db.Column(db.DateTime)
    groq_limit_override    = db.Column(db.Integer)         # NULL -> use global default
    billing_notes          = db.Column(db.Text)            # free-form admin notes
    billing_email          = db.Column(db.Text)            # separate billing contact
    billing_cycle          = db.Column(db.String(20), default='monthly') # monthly | yearly
    auto_renewal           = db.Column(db.Boolean, default=True)
    next_billing_date      = db.Column(db.String(30), nullable=True)
    billing_contact_person = db.Column(db.String(100), default='Institution Admin')
    subscription_status    = db.Column(db.String(30), default='active', index=True)  # active | trialing | past_due | suspended | cancelled
    trial_ends_at          = db.Column(db.DateTime, nullable=True, index=True)
    current_period_start   = db.Column(db.DateTime, nullable=True)
    current_period_end     = db.Column(db.DateTime, nullable=True)
    scheduled_plan         = db.Column(db.String(30), nullable=True)
    parent_institution_id  = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=True, index=True)
    custom_limits_json     = db.Column(db.Text, nullable=True)
    created_at             = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    # ── Onboarding workflow ───────────────────────────────────────────────
    # status: pending | active | suspended — new tenants start 'pending'
    onboarding_status       = db.Column(db.String(20), default='pending', index=True)
    onboarding_completed_at = db.Column(db.DateTime)
    # checklist flags (set true as each step is done)
    has_users               = db.Column(db.Boolean, default=False)
    has_experiments         = db.Column(db.Boolean, default=False)
    has_environment         = db.Column(db.Boolean, default=False)

    # ── Operational & academic policy settings ───────────────────────────
    # JSON blob; see OPERATIONAL_DEFAULTS for accepted keys.
    operational_settings    = db.Column(db.Text)

    OPERATIONAL_DEFAULTS = {
        'enforce_email_domain': False,
        'require_password_reset_first_login': True,
        'default_timezone': '(GMT+05:30) Asia/Kolkata',
        'default_language': 'English (India)',
        'default_session_duration_mins': 90,
        'allow_late_submissions': True,
        'late_grace_minutes': 30,
        'default_passing_score': 40,
        'auto_close_session_mins': 180,
        'default_strict_exam_mode': True,
        'plagiarism_threshold_pct': 80,
        'allow_student_certificates': True,
        'require_resubmission_approval': False,
    }

    def get_operational_settings(self) -> dict:
        """Stored operational settings merged over defaults."""
        import json
        merged = dict(self.OPERATIONAL_DEFAULTS)
        if self.operational_settings:
            try:
                stored = json.loads(self.operational_settings)
                if isinstance(stored, dict):
                    for k, default_val in self.OPERATIONAL_DEFAULTS.items():
                        if k not in stored:
                            continue
                        val = stored[k]
                        if isinstance(default_val, bool):
                            merged[k] = bool(val)
                        elif isinstance(default_val, int):
                            try:
                                merged[k] = int(val)
                            except (ValueError, TypeError):
                                pass
                        elif isinstance(default_val, str) and isinstance(val, str) and val.strip():
                            merged[k] = val.strip()[:50]
            except (ValueError, TypeError):
                pass
        return merged

    # ── Admin notification preferences ────────────────────────────────────
    # JSON blob; see NOTIFICATION_DEFAULTS for the accepted keys.
    notification_prefs      = db.Column(db.Text)

    NOTIFICATION_DEFAULTS = {
        'email_sessions':       True,   # session scheduled / started / ended
        'email_announcements':  True,   # copy announcements to the admin inbox
        'email_user_activity':  False,  # users created / deactivated / modified
        'email_weekly_digest':  True,   # Monday summary of institution activity
        'push_sessions':        True,   # real-time alert when a session goes live
        'push_announcements':   False,  # push when an announcement is sent
    }

    def notifications(self) -> dict:
        """Stored preferences merged over the defaults (defaults win on gaps)."""
        import json
        prefs = dict(self.NOTIFICATION_DEFAULTS)
        if self.notification_prefs:
            try:
                stored = json.loads(self.notification_prefs)
                if isinstance(stored, dict):
                    prefs.update({k: bool(v) for k, v in stored.items()
                                  if k in self.NOTIFICATION_DEFAULTS})
            except (ValueError, TypeError):
                pass
        return prefs

    IN_APP_ALERT_DEFAULTS = {
        'support_updates':     True,   # Platform support replies & ticket status updates
        'billing_alerts':      True,   # Invoices issued, plan upgrades, quota warnings
        'environment_updates': True,   # Custom Docker environment approvals/rejections
        'session_alerts':      True,   # Lab session schedule, start, and completion notices
        'announcements':       True,   # Platform & campus announcements
        'security_alerts':     True,   # Security events & user onboarding alerts
    }

    def get_in_app_alert_prefs(self) -> dict:
        """Stored in-app alert preferences merged over defaults."""
        import json
        merged = dict(self.IN_APP_ALERT_DEFAULTS)
        if self.notification_prefs:
            try:
                stored = json.loads(self.notification_prefs)
                if isinstance(stored, dict):
                    in_app = stored.get('in_app_alerts')
                    if isinstance(in_app, dict):
                        for k in self.IN_APP_ALERT_DEFAULTS:
                            if k in in_app:
                                merged[k] = bool(in_app[k])
            except (ValueError, TypeError):
                pass
        return merged

    # Relationships
    users           = db.relationship('User', backref='institution', lazy='dynamic')
    subjects        = db.relationship('Subject', backref='institution', lazy='dynamic')

    def get_custom_limits(self) -> dict:
        """Parsed enterprise custom limit overrides dict."""
        import json
        if not self.custom_limits_json:
            return {}
        try:
            parsed = json.loads(self.custom_limits_json)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    def _computed_next_billing_date(self) -> str:
        if self.next_billing_date and self.next_billing_date != '10 Oct 2026':
            return self.next_billing_date
        from datetime import timedelta
        anchor = self.plan_updated_at or self.onboarded_at or datetime.utcnow()
        delta = timedelta(days=365 if (self.billing_cycle or 'monthly') == 'yearly' else 30)
        return (anchor + delta).strftime('%d %b %Y')

    def to_dict(self):
        return {
            'id':                       self.id,
            'name':                     self.name,
            'code':                     self.code,
            'institution_type':         self.institution_type,
            'email_domain':             self.email_domain,
            'logo_url':                 self.logo_url,
            'address':                  self.address,
            'contact_email':            self.contact_email,
            'phone':                    self.phone,
            'website':                  self.website,
            'plan':                     self.plan,
            'is_active':                self.is_active,
            'onboarded_at':             self.onboarded_at.isoformat() if self.onboarded_at else None,
            'plan_updated_at':          self.plan_updated_at.isoformat() if self.plan_updated_at else None,
            'groq_limit_override':      self.groq_limit_override,
            'billing_notes':            self.billing_notes,
            'billing_email':            self.billing_email,
            'billing_cycle':            self.billing_cycle or 'monthly',
            'auto_renewal':             bool(self.auto_renewal) if self.auto_renewal is not None else True,
            'next_billing_date':        self._computed_next_billing_date(),
            'billing_contact_person':   self.billing_contact_person or 'Institution Admin',
            'subscription_status':      self.subscription_status or 'active',
            'trial_ends_at':            self.trial_ends_at.isoformat() if self.trial_ends_at else None,
            'current_period_start':     self.current_period_start.isoformat() if self.current_period_start else None,
            'current_period_end':       self.current_period_end.isoformat() if self.current_period_end else None,
            'scheduled_plan':           self.scheduled_plan,
            'parent_institution_id':    self.parent_institution_id,
            'custom_limits':            self.get_custom_limits(),
            'created_at':               self.created_at.isoformat() if self.created_at else None,
            'onboarding_status':        self.onboarding_status,
            'onboarding_completed_at':  self.onboarding_completed_at.isoformat() if self.onboarding_completed_at else None,
            'operational_settings':     self.get_operational_settings(),
            'checklist': {
                'has_users':        self.has_users,
                'has_experiments':  self.has_experiments,
                'has_environment':  self.has_environment,
            },
        }


class PlatformConfig(db.Model):
    """Key-value store for platform-wide configuration and feature flags."""
    __tablename__ = 'platform_config'

    key         = db.Column(db.String(100), primary_key=True)
    value       = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by  = db.Column(db.String(36), db.ForeignKey('users.id'))

    # Defaults seeded on first run
    DEFAULTS = {
        'groq_daily_limit':         '200',
        'maintenance_mode':         'false',
        'maintenance_message':      'NexLab is under scheduled maintenance. Back soon.',
        'ai_hints_enabled':         'true',
        'code_execution_enabled':   'true',
        'max_students_free':        '100',
        'max_students_starter':     '250',
        'max_students_pro':         '500',
        'max_students_enterprise':  '99999',
        'allow_self_registration':  'true',
        # Free-tier AI meter (platform-direct users, no institution):
        # daily AI calls per user, enforced by _check_quota in ai/routes.py.
        'platform_user_daily_ai_calls': '10',
        'platform_user_daily_tokens':   '50000',
    }

    def to_dict(self):
        return {
            'key':         self.key,
            'value':       self.value,
            'description': self.description,
            'updated_at':  self.updated_at.isoformat() if self.updated_at else None,
        }

    _CACHE = {}
    _CACHE_TTL_SEC = 30.0

    @classmethod
    def _cache_key(cls, key):
        try:
            from flask import current_app, has_app_context
            if has_app_context():
                return (id(current_app._get_current_object()), key)
        except Exception:
            pass
        return (None, key)

    @classmethod
    def invalidate_cache(cls, key=None):
        if key is None:
            cls._CACHE.clear()
        else:
            cls._CACHE.pop(cls._cache_key(key), None)

    @classmethod
    def get(cls, key, default=None):
        import time
        ck = cls._cache_key(key)
        now = time.monotonic()
        cached = cls._CACHE.get(ck)
        if cached is not None and cached[1] > now:
            val = cached[0]
            return val if val is not None else cls.DEFAULTS.get(key, default)
        row = cls.query.get(key)
        val = row.value if row else None
        cls._CACHE[ck] = (val, now + cls._CACHE_TTL_SEC)
        return val if val is not None else cls.DEFAULTS.get(key, default)

    @classmethod
    def set(cls, key, value, updated_by=None):
        row = cls.query.get(key)
        if row:
            row.value = str(value)
            row.updated_at = datetime.utcnow()
            row.updated_by = updated_by
        else:
            row = cls(key=key, value=str(value), updated_by=updated_by)
            db.session.add(row)
        cls.invalidate_cache(key)
        return row

    @classmethod
    def seed_defaults(cls):
        """Call once on app startup to ensure all defaults exist."""
        for k, v in cls.DEFAULTS.items():
            if not cls.query.get(k):
                db.session.add(cls(key=k, value=v))

        # Explicit operator settings must survive restarts. Defaults are inserted
        # only when a key is absent; never overwrite a deliberately stored false.
        db.session.commit()
