"""
Plan catalog & payment gateway configuration models for Platform Super Admin.

Supports both Institution plans (`scope='institution'`) and Individual learner
plans (`scope='individual'`). Also tracks masked payment gateway metadata
(Stripe, Razorpay, Manual) without storing raw API secrets in code responses.
"""
import json
import uuid
from datetime import datetime
from app.extensions import db


class PlanTier(db.Model):
    __tablename__ = 'plan_tiers'
    __table_args__ = (
        db.UniqueConstraint('scope', 'key', name='uq_plan_tier_scope_key'),
    )

    id                = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    key               = db.Column(db.String(50), nullable=False, index=True)
    scope             = db.Column(db.String(20), nullable=False, default='institution', index=True)  # institution | individual
    name              = db.Column(db.String(100), nullable=False)
    description       = db.Column(db.Text, nullable=True)
    price_monthly     = db.Column(db.Numeric(12, 2, asdecimal=False), nullable=True)   # None = custom pricing
    price_yearly      = db.Column(db.Numeric(12, 2, asdecimal=False), nullable=True)   # Annual total (e.g. 10x monthly for 2 months free)
    currency          = db.Column(db.String(10), nullable=False, default='INR')
    price_label       = db.Column(db.String(50), nullable=True)  # e.g. '₹499/mo', 'Custom'
    students_limit    = db.Column(db.Integer, nullable=True)
    instructors_limit = db.Column(db.Integer, nullable=True)
    subjects_limit    = db.Column(db.Integer, nullable=True)
    ai_daily_calls        = db.Column(db.Integer, nullable=False, default=50)
    ai_tokens_monthly     = db.Column(db.Integer, nullable=False, default=500_000)
    cpu_limit_per_run     = db.Column(db.Float, nullable=False, default=1.0)
    memory_mb_per_run     = db.Column(db.Integer, nullable=False, default=256)
    disk_mb_per_run       = db.Column(db.Integer, nullable=False, default=64)
    storage_gb_limit      = db.Column(db.Float, nullable=False, default=5.0)
    run_timeout_sec       = db.Column(db.Integer, nullable=False, default=5)
    compile_timeout_sec   = db.Column(db.Integer, nullable=False, default=10)
    max_concurrent_runs   = db.Column(db.Integer, nullable=False, default=4)
    daily_exec_runs_limit = db.Column(db.Integer, nullable=False, default=500)
    pids_limit            = db.Column(db.Integer, nullable=False, default=64)
    allow_custom_envs     = db.Column(db.Boolean, nullable=False, default=False)
    features_json         = db.Column(db.Text, nullable=True)    # JSON array of strings
    is_public             = db.Column(db.Boolean, nullable=False, default=True)
    is_active             = db.Column(db.Boolean, nullable=False, default=True)
    sort_order            = db.Column(db.Integer, nullable=False, default=0)
    created_at            = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at            = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def get_features(self) -> list:
        if not self.features_json:
            return []
        try:
            parsed = json.loads(self.features_json)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self) -> dict:
        return {
            'id':                    self.id,
            'key':                   self.key,
            'scope':                 self.scope,
            'name':                  self.name,
            'description':           self.description or '',
            'price_monthly':         self.price_monthly,
            'price_yearly':          self.price_yearly,
            'currency':              self.currency or 'INR',
            'price_label':           self.price_label,
            'students_limit':        self.students_limit,
            'instructors_limit':     self.instructors_limit,
            'subjects_limit':        self.subjects_limit,
            'ai_daily_calls':        self.ai_daily_calls,
            'ai_tokens_monthly':     self.ai_tokens_monthly,
            'cpu_limit_per_run':     float(self.cpu_limit_per_run) if self.cpu_limit_per_run is not None else 1.0,
            'memory_mb_per_run':     int(self.memory_mb_per_run) if self.memory_mb_per_run is not None else 256,
            'disk_mb_per_run':       int(self.disk_mb_per_run) if self.disk_mb_per_run is not None else 64,
            'storage_gb_limit':      float(self.storage_gb_limit) if self.storage_gb_limit is not None else 5.0,
            'run_timeout_sec':       int(self.run_timeout_sec) if self.run_timeout_sec is not None else 5,
            'compile_timeout_sec':   int(self.compile_timeout_sec) if self.compile_timeout_sec is not None else 10,
            'max_concurrent_runs':   int(self.max_concurrent_runs) if self.max_concurrent_runs is not None else 4,
            'daily_exec_runs_limit': int(self.daily_exec_runs_limit) if self.daily_exec_runs_limit is not None else 500,
            'pids_limit':            int(self.pids_limit) if self.pids_limit is not None else 64,
            'allow_custom_envs':     bool(self.allow_custom_envs),
            'features':              self.get_features(),
            'is_public':             bool(self.is_public),
            'is_active':             bool(self.is_active),
            'sort_order':            int(self.sort_order or 0),
            'created_at':            self.created_at.isoformat() if self.created_at else None,
            'updated_at':            self.updated_at.isoformat() if self.updated_at else None,
        }


DEFAULT_PLAN_TIERS = [
    # ── Institution tiers ────────────────────────────────────────────────────
    {
        'key': 'free',
        'scope': 'institution',
        'name': 'Free Tier',
        'description': 'Free tier for testing and small classroom evaluation.',
        'price_monthly': 0.0,
        'price_yearly': 0.0,
        'currency': 'INR',
        'price_label': '₹0',
        'students_limit': 100,
        'instructors_limit': 10,
        'subjects_limit': 15,
        'ai_daily_calls': 50,
        'ai_tokens_monthly': 500_000,
        'cpu_limit_per_run': 0.5,
        'memory_mb_per_run': 128,
        'disk_mb_per_run': 64,
        'storage_gb_limit': 2.0,
        'run_timeout_sec': 5,
        'compile_timeout_sec': 10,
        'max_concurrent_runs': 2,
        'daily_exec_runs_limit': 200,
        'pids_limit': 64,
        'allow_custom_envs': False,
        'features': [
            'Up to 100 students',
            'Up to 10 instructors',
            'Core lab execution & assignments',
            'Standard community support',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 10,
    },
    {
        'key': 'starter',
        'scope': 'institution',
        'name': 'Starter',
        'description': 'For growing departments with expanded seats and AI quotas.',
        'price_monthly': 1999.0,
        'price_yearly': 19990.0,
        'currency': 'INR',
        'price_label': '₹1,999/mo',
        'students_limit': 250,
        'instructors_limit': 25,
        'subjects_limit': 40,
        'ai_daily_calls': 100,
        'ai_tokens_monthly': 2_000_000,
        'cpu_limit_per_run': 1.0,
        'memory_mb_per_run': 256,
        'disk_mb_per_run': 128,
        'storage_gb_limit': 10.0,
        'run_timeout_sec': 5,
        'compile_timeout_sec': 15,
        'max_concurrent_runs': 6,
        'daily_exec_runs_limit': 1000,
        'pids_limit': 64,
        'allow_custom_envs': False,
        'features': [
            'Up to 250 students',
            'Up to 25 instructors',
            'Department analytics & reports',
            'Email support',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 20,
    },
    {
        'key': 'pro',
        'scope': 'institution',
        'name': 'NexLab Pro',
        'description': 'For growing institutions that need more capacity and priority support.',
        'price_monthly': 4999.0,
        'price_yearly': 49990.0,
        'currency': 'INR',
        'price_label': '₹4,999/mo',
        'students_limit': 500,
        'instructors_limit': 50,
        'subjects_limit': 100,
        'ai_daily_calls': 200,
        'ai_tokens_monthly': 5_000_000,
        'cpu_limit_per_run': 2.0,
        'memory_mb_per_run': 512,
        'disk_mb_per_run': 256,
        'storage_gb_limit': 50.0,
        'run_timeout_sec': 10,
        'compile_timeout_sec': 30,
        'max_concurrent_runs': 15,
        'daily_exec_runs_limit': 5000,
        'pids_limit': 128,
        'allow_custom_envs': True,
        'features': [
            'Up to 500 students',
            'Up to 50 instructors',
            'Advanced analytics & viva reports',
            'Priority support',
            'Custom branding',
            'API access',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 30,
    },
    {
        'key': 'enterprise',
        'scope': 'institution',
        'name': 'Enterprise',
        'description': 'For large institutions with custom capacity, SSO, and dedicated support.',
        'price_monthly': None,
        'price_yearly': None,
        'currency': 'INR',
        'price_label': 'Custom',
        'students_limit': 99999,
        'instructors_limit': 9999,
        'subjects_limit': 9999,
        'ai_daily_calls': 500,
        'ai_tokens_monthly': 25_000_000,
        'cpu_limit_per_run': 4.0,
        'memory_mb_per_run': 1024,
        'disk_mb_per_run': 512,
        'storage_gb_limit': 250.0,
        'run_timeout_sec': 15,
        'compile_timeout_sec': 60,
        'max_concurrent_runs': 40,
        'daily_exec_runs_limit': 25000,
        'pids_limit': 256,
        'allow_custom_envs': True,
        'features': [
            'Unlimited students (custom SLA)',
            'Unlimited instructors',
            'Dedicated account support',
            'SSO / SAML integration',
            'Custom environment profiles',
            'Custom integrations',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 40,
    },
    # ── Individual learner tiers ─────────────────────────────────────────────
    {
        'key': 'basic',
        'scope': 'individual',
        'name': 'Basic',
        'description': 'Default free tier for individual learners and institutional students on the direct practice platform.',
        'price_monthly': 0.0,
        'price_yearly': 0.0,
        'currency': 'INR',
        'price_label': '₹0 / Free',
        'students_limit': None,
        'instructors_limit': None,
        'subjects_limit': None,
        'ai_daily_calls': 15,
        'ai_tokens_monthly': 200_000,
        'cpu_limit_per_run': 1.0,
        'memory_mb_per_run': 256,
        'disk_mb_per_run': 64,
        'storage_gb_limit': 1.0,
        'run_timeout_sec': 5,
        'compile_timeout_sec': 10,
        'max_concurrent_runs': 2,
        'daily_exec_runs_limit': 75,
        'pids_limit': 64,
        'allow_custom_envs': False,
        'features': [
            'All core practice problems & daily challenges',
            'Interactive multi-language Playground IDE',
            '15 AI Coding Coach calls per day',
            'Public developer profile & Executive Parchment certificates',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 10,
    },
    {
        'key': 'pro',
        'scope': 'individual',
        'name': 'Pro',
        'description': 'Expanded AI Coding Coach quota, full guided study plans, and all 4 executive certificate variants.',
        'price_monthly': 499.0,
        'price_yearly': 4990.0,
        'currency': 'INR',
        'price_label': '₹499/mo',
        'students_limit': None,
        'instructors_limit': None,
        'subjects_limit': None,
        'ai_daily_calls': 100,
        'ai_tokens_monthly': 2_000_000,
        'cpu_limit_per_run': 2.0,
        'memory_mb_per_run': 512,
        'disk_mb_per_run': 256,
        'storage_gb_limit': 10.0,
        'run_timeout_sec': 10,
        'compile_timeout_sec': 30,
        'max_concurrent_runs': 4,
        'daily_exec_runs_limit': 500,
        'pids_limit': 128,
        'allow_custom_envs': False,
        'features': [
            'Everything in Basic',
            '100 AI Coding Coach calls per day',
            'Full access to all guided courses & study plans',
            'Priority execution queue & 512 MB sandbox RAM',
            'All 4 executive verified certificate variants',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 20,
    },
    {
        'key': 'ultimate',
        'scope': 'individual',
        'name': 'Ultimate',
        'description': 'Maximum AI mentorship capacity, high-compute sandboxes, and priority interview preparation.',
        'price_monthly': 999.0,
        'price_yearly': 9990.0,
        'currency': 'INR',
        'price_label': '₹999/mo',
        'students_limit': None,
        'instructors_limit': None,
        'subjects_limit': None,
        'ai_daily_calls': 300,
        'ai_tokens_monthly': 10_000_000,
        'cpu_limit_per_run': 4.0,
        'memory_mb_per_run': 1024,
        'disk_mb_per_run': 512,
        'storage_gb_limit': 25.0,
        'run_timeout_sec': 15,
        'compile_timeout_sec': 45,
        'max_concurrent_runs': 6,
        'daily_exec_runs_limit': 2000,
        'pids_limit': 256,
        'allow_custom_envs': True,
        'features': [
            'Everything in Pro',
            '300 AI Coding Coach calls per day (10M tokens/mo)',
            'High-compute 4-vCPU / 1 GB RAM code sandboxes',
            'Custom runtime environments & priority support',
        ],
        'is_public': True,
        'is_active': True,
        'sort_order': 30,
    },
]


def seed_default_plan_tiers() -> int:
    """Idempotently seed default institution & individual PlanTier rows. Returns count inserted."""
    from sqlalchemy.exc import IntegrityError
    inserted = 0
    for spec in DEFAULT_PLAN_TIERS:
        if not PlanTier.query.filter_by(scope=spec['scope'], key=spec['key']).first():
            row = PlanTier(
                key=spec['key'],
                scope=spec['scope'],
                name=spec['name'],
                description=spec['description'],
                price_monthly=spec['price_monthly'],
                price_yearly=spec['price_yearly'],
                currency=spec['currency'],
                price_label=spec['price_label'],
                students_limit=spec['students_limit'],
                instructors_limit=spec['instructors_limit'],
                subjects_limit=spec['subjects_limit'],
                ai_daily_calls=spec['ai_daily_calls'],
                ai_tokens_monthly=spec['ai_tokens_monthly'],
                cpu_limit_per_run=spec.get('cpu_limit_per_run', 1.0),
                memory_mb_per_run=spec.get('memory_mb_per_run', 256),
                disk_mb_per_run=spec.get('disk_mb_per_run', 64),
                storage_gb_limit=spec.get('storage_gb_limit', 5.0),
                run_timeout_sec=spec.get('run_timeout_sec', 5),
                compile_timeout_sec=spec.get('compile_timeout_sec', 10),
                max_concurrent_runs=spec.get('max_concurrent_runs', 4),
                daily_exec_runs_limit=spec.get('daily_exec_runs_limit', 500),
                pids_limit=spec.get('pids_limit', 64),
                allow_custom_envs=spec.get('allow_custom_envs', False),
                features_json=json.dumps(spec['features']),
                is_public=spec['is_public'],
                is_active=spec['is_active'],
                sort_order=spec['sort_order'],
            )
            try:
                db.session.add(row)
                db.session.commit()
                inserted += 1
            except IntegrityError:
                db.session.rollback()
    return inserted


class PaymentGatewayConfig(db.Model):
    __tablename__ = 'payment_gateway_configs'

    id                    = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider              = db.Column(db.String(30), unique=True, nullable=False, index=True)  # stripe | razorpay | manual
    display_name          = db.Column(db.String(80), nullable=False)
    is_enabled            = db.Column(db.Boolean, nullable=False, default=False)
    mode                  = db.Column(db.String(10), nullable=False, default='test')  # test | live
    public_key_hint       = db.Column(db.String(120), nullable=True)  # masked hint only, never raw secret
    has_secret_configured = db.Column(db.Boolean, nullable=False, default=False)
    webhook_url           = db.Column(db.String(300), nullable=True)
    supported_currencies  = db.Column(db.Text, nullable=True)  # JSON array of ISO currency codes
    updated_at            = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by            = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=True)

    def get_supported_currencies(self) -> list:
        if not self.supported_currencies:
            return []
        try:
            parsed = json.loads(self.supported_currencies)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self) -> dict:
        return {
            'id':                    self.id,
            'provider':              self.provider,
            'display_name':          self.display_name,
            'is_enabled':            bool(self.is_enabled),
            'mode':                  self.mode,
            'public_key_hint':       self.public_key_hint,
            'has_secret_configured': bool(self.has_secret_configured),
            'webhook_url':           self.webhook_url,
            'supported_currencies':  self.get_supported_currencies(),
            'updated_at':            self.updated_at.isoformat() if self.updated_at else None,
            'updated_by':            self.updated_by,
        }


DEFAULT_PAYMENT_GATEWAYS = [
    {
        'provider': 'manual',
        'display_name': 'Manual / Bank Transfer',
        'is_enabled': True,
        'mode': 'live',
        'public_key_hint': None,
        'has_secret_configured': False,
        'webhook_url': None,
        'supported_currencies': ['INR', 'USD'],
    },
    {
        'provider': 'stripe',
        'display_name': 'Stripe',
        'is_enabled': False,
        'mode': 'test',
        'public_key_hint': None,
        'has_secret_configured': False,
        'webhook_url': None,
        'supported_currencies': ['USD', 'EUR', 'INR'],
    },
    {
        'provider': 'razorpay',
        'display_name': 'Razorpay',
        'is_enabled': False,
        'mode': 'test',
        'public_key_hint': None,
        'has_secret_configured': False,
        'webhook_url': None,
        'supported_currencies': ['INR'],
    },
]


def seed_default_gateways() -> int:
    """Idempotently seed default payment gateway configs. Returns count inserted."""
    from sqlalchemy.exc import IntegrityError
    inserted = 0
    for gw in DEFAULT_PAYMENT_GATEWAYS:
        if not PaymentGatewayConfig.query.filter_by(provider=gw['provider']).first():
            try:
                db.session.add(PaymentGatewayConfig(
                    provider=gw['provider'],
                    display_name=gw['display_name'],
                    is_enabled=gw['is_enabled'],
                    mode=gw['mode'],
                    public_key_hint=gw['public_key_hint'],
                    has_secret_configured=gw['has_secret_configured'],
                    webhook_url=gw['webhook_url'],
                    supported_currencies=json.dumps(gw['supported_currencies']),
                ))
                db.session.commit()
                inserted += 1
            except IntegrityError:
                db.session.rollback()
    return inserted
