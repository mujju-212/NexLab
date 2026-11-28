"""
Plan quota helpers and unified plan catalog for NexLab institutions.

Per-plan student caps live in PlatformConfig (max_students_free / _starter / _pro /
_enterprise) so a platform admin can change them without a deploy. Everything
that displays or enforces plan limits reads from this single module so platform
admin and institution admin stay 100% consistent.
"""
from app.models.user import User
from app.models.institution import Institution, PlatformConfig

# Single source of truth for plan specifications & defaults
PLAN_CATALOG_DEFAULTS = {
    'free': {
        'key': 'free',
        'name': 'Free Tier',
        'subtitle': 'For evaluation and small classroom pilot labs.',
        'description': 'Free tier for testing and small classroom evaluation.',
        'price_monthly': 0,
        'price_yearly': 0,
        'price_label': '₹0',
        'popular': False,
        'config_key': 'max_students_free',
        'students_default': 100,
        'instructors_limit': 10,
        'subjects_limit': 15,
        'groq_daily_default': 50,
        'ai_tokens_monthly': 500_000,
        'features': [
            'Up to {students} students',
            'Up to 10 instructors',
            'Core lab execution & assignments',
            'Standard community support',
        ],
    },
    'starter': {
        'key': 'starter',
        'name': 'Starter',
        'subtitle': 'For growing departments with expanded seats and AI quotas.',
        'description': 'For growing departments with expanded seats and AI quotas.',
        'price_monthly': 1999,
        'price_yearly': 1599,
        'price_label': None,
        'popular': False,
        'config_key': 'max_students_starter',
        'students_default': 250,
        'instructors_limit': 25,
        'subjects_limit': 40,
        'groq_daily_default': 100,
        'ai_tokens_monthly': 2_000_000,
        'features': [
            'Up to {students} students',
            'Up to 25 instructors',
            'Department analytics & reports',
            'Email support',
        ],
    },
    'pro': {
        'key': 'pro',
        'name': 'NexLab Pro',
        'subtitle': 'For growing institutions that need more capacity and priority support.',
        'description': 'For growing institutions that need more capacity and priority support.',
        'price_monthly': 4999,
        'price_yearly': 3999,
        'price_label': None,
        'popular': True,
        'config_key': 'max_students_pro',
        'students_default': 500,
        'instructors_limit': 50,
        'subjects_limit': 100,
        'groq_daily_default': 200,
        'ai_tokens_monthly': 5_000_000,
        'features': [
            'Up to {students} students',
            'Up to 50 instructors',
            'Advanced analytics & viva reports',
            'Priority support',
            'Custom branding',
            'API access',
        ],
    },
    'enterprise': {
        'key': 'enterprise',
        'name': 'Enterprise',
        'subtitle': 'For large institutions with custom capacity, SSO, and dedicated support.',
        'description': 'For large institutions with custom requirements.',
        'price_monthly': None,
        'price_yearly': None,
        'price_label': 'Custom',
        'popular': False,
        'config_key': 'max_students_enterprise',
        'students_default': 99999,
        'instructors_limit': 9999,
        'subjects_limit': 9999,
        'groq_daily_default': 500,
        'ai_tokens_monthly': 25_000_000,
        'features': [
            'Unlimited students (custom SLA)',
            'Unlimited instructors',
            'Dedicated account support',
            'SSO / SAML integration',
            'Custom environment profiles',
            'Custom integrations',
        ],
    },
}

PLAN_ORDER = ['free', 'starter', 'pro', 'enterprise']

# plan -> PlatformConfig key holding its student cap
_PLAN_LIMIT_KEYS = {k: v['config_key'] for k, v in PLAN_CATALOG_DEFAULTS.items()}


def _load_db_plan_tier(plan_key: str):
    """Best-effort DB lookup of PlanTier; returns None if table missing or uninitialized."""
    try:
        from app.models.plan_catalog import PlanTier
        from app.extensions import db
        row = PlanTier.query.filter_by(scope='institution', key=plan_key, is_active=True).first()
        return row
    except Exception:
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass
        return None


def _get_custom_limit(inst, field_name: str):
    """Read an integer override from Institution.custom_limits_json if present."""
    if not inst:
        return None
    try:
        overrides = inst.get_custom_limits() if hasattr(inst, 'get_custom_limits') else {}
        if field_name in overrides and overrides[field_name] is not None:
            val = int(overrides[field_name])
            return val if val >= 0 else None
    except (TypeError, ValueError):
        return None
    return None


def get_plan_student_limit(plan_key: str):
    """Resolve the live student cap for a plan (PlanTier DB > PlatformConfig > defaults)."""
    key = (plan_key or 'free').lower()
    tier = _load_db_plan_tier(key)
    if tier is not None and tier.students_limit is not None:
        return int(tier.students_limit)
    spec = PLAN_CATALOG_DEFAULTS.get(key)
    if not spec:
        return None
    raw = PlatformConfig.get(spec['config_key'])
    try:
        return int(raw) if raw is not None else spec['students_default']
    except (TypeError, ValueError):
        return spec['students_default']


def get_plan_spec(plan_key: str) -> dict:
    """Return resolved plan specification including live PlanTier DB / PlatformConfig limits."""
    key = (plan_key or 'free').lower()
    base = PLAN_CATALOG_DEFAULTS.get(key, PLAN_CATALOG_DEFAULTS['free'])
    tier = _load_db_plan_tier(key)
    if tier is not None:
        student_cap = tier.students_limit if tier.students_limit is not None else base['students_default']
        inst_cap = tier.instructors_limit if tier.instructors_limit is not None else base.get('instructors_limit')
        subj_cap = tier.subjects_limit if tier.subjects_limit is not None else base.get('subjects_limit')
        features = tier.get_features() or [f.format(students=student_cap) for f in base['features']]
        return {
            **base,
            'key': tier.key,
            'scope': tier.scope,
            'name': tier.name,
            'description': tier.description or base.get('description', ''),
            'price_monthly': tier.price_monthly,
            'price_yearly': tier.price_yearly,
            'currency': tier.currency or 'INR',
            'price_label': tier.price_label,
            'students_limit': student_cap,
            'students_default': student_cap,
            'instructors_limit': inst_cap,
            'subjects_limit': subj_cap,
            'groq_daily_default': tier.ai_daily_calls if tier.ai_daily_calls is not None else base['groq_daily_default'],
            'ai_tokens_monthly': tier.ai_tokens_monthly if tier.ai_tokens_monthly is not None else base['ai_tokens_monthly'],
            'features': features,
        }
    student_cap = get_plan_student_limit(base['key']) or base['students_default']
    features = [f.format(students=student_cap) for f in base['features']]
    return {
        **base,
        'students_limit': student_cap,
        'features': features,
    }


def get_plans_catalog(scope: str = 'institution') -> list:
    """Return ordered list of all plans (PlanTier DB if seeded, else PLAN_CATALOG_DEFAULTS)."""
    try:
        from app.models.plan_catalog import PlanTier
        rows = (
            PlanTier.query.filter_by(scope=scope, is_active=True)
            .order_by(PlanTier.sort_order.asc(), PlanTier.created_at.asc())
            .all()
        )
        if rows:
            out = []
            for r in rows:
                base = PLAN_CATALOG_DEFAULTS.get(r.key, {})
                out.append({
                    **base,
                    **r.to_dict(),
                    'students_default': r.students_limit if r.students_limit is not None else base.get('students_default'),
                    'groq_daily_default': r.ai_daily_calls if r.ai_daily_calls is not None else base.get('groq_daily_default', 50),
                })
            return out
    except Exception:
        try:
            from app.extensions import db
            db.session.rollback()
        except Exception:
            pass
    if scope != 'institution':
        return []
    return [get_plan_spec(k) for k in PLAN_ORDER]


def student_quota(institution_id: str) -> dict:
    """
    Current active student headcount against the institution's plan cap.

    Respects `Institution.custom_limits_json['students_limit']` override.
    Returns {plan, used, limit, remaining, percent_used, is_full}.
    """
    inst = Institution.query.get(institution_id)
    plan = (inst.plan if inst and inst.plan else 'free').lower()

    used = User.query.filter_by(
        institution_id=institution_id, role='student', is_active=True
    ).count()

    override = _get_custom_limit(inst, 'students_limit')
    limit = override if override is not None else get_plan_student_limit(plan)
    remaining = max(limit - used, 0) if limit is not None else None
    return {
        'plan':         plan,
        'used':         used,
        'limit':        limit,
        'remaining':    remaining,
        'percent_used': round(used / limit * 100, 1) if limit else None,
        'is_full':      limit is not None and used >= limit,
    }


def student_headroom(institution_id: str, adding: int = 1):
    """Return None when `adding` more students fits the plan, else an error dict."""
    q = student_quota(institution_id)
    if q['limit'] is None or q['used'] + adding <= q['limit']:
        return None
    return {
        'error': (f"Student limit reached for the {q['plan']} plan "
                  f"({q['used']}/{q['limit']}). Upgrade the plan or deactivate "
                  f"existing students to add more."),
        'quota': q,
    }


def instructor_quota(institution_id: str) -> dict:
    """Current active instructor headcount against plan / custom_limits cap."""
    inst = Institution.query.get(institution_id)
    plan = (inst.plan if inst and inst.plan else 'free').lower()
    spec = get_plan_spec(plan)
    used = User.query.filter_by(
        institution_id=institution_id, role='instructor', is_active=True
    ).count()
    override = _get_custom_limit(inst, 'instructors_limit')
    limit = override if override is not None else spec.get('instructors_limit')
    remaining = max(limit - used, 0) if limit is not None else None
    return {
        'plan':         plan,
        'used':         used,
        'limit':        limit,
        'remaining':    remaining,
        'percent_used': round(used / limit * 100, 1) if limit else None,
        'is_full':      limit is not None and used >= limit,
    }


def instructor_headroom(institution_id: str, adding: int = 1):
    """Return None when `adding` more instructors fits the plan, else an error dict."""
    q = instructor_quota(institution_id)
    if q['limit'] is None or q['used'] + adding <= q['limit']:
        return None
    return {
        'error': (f"Instructor limit reached for the {q['plan']} plan "
                  f"({q['used']}/{q['limit']}). Upgrade the plan or deactivate "
                  f"existing instructors to add more."),
        'quota': q,
    }


def subject_quota(institution_id: str) -> dict:
    """Current active subject count against plan / custom_limits cap."""
    from app.models.subject import Subject
    inst = Institution.query.get(institution_id)
    plan = (inst.plan if inst and inst.plan else 'free').lower()
    spec = get_plan_spec(plan)
    used = Subject.query.filter_by(
        institution_id=institution_id, is_active=True
    ).count()
    override = _get_custom_limit(inst, 'subjects_limit')
    limit = override if override is not None else spec.get('subjects_limit')
    remaining = max(limit - used, 0) if limit is not None else None
    return {
        'plan':         plan,
        'used':         used,
        'limit':        limit,
        'remaining':    remaining,
        'percent_used': round(used / limit * 100, 1) if limit else None,
        'is_full':      limit is not None and used >= limit,
    }


def subject_headroom(institution_id: str, adding: int = 1):
    """Return None when `adding` more subjects fits the plan, else an error dict."""
    q = subject_quota(institution_id)
    if q['limit'] is None or q['used'] + adding <= q['limit']:
        return None
    return {
        'error': (f"Subject limit reached for the {q['plan']} plan "
                  f"({q['used']}/{q['limit']}). Upgrade the plan or archive "
                  f"existing subjects to add more."),
        'quota': q,
    }


def _get_custom_float(inst, field_name: str):
    if not inst:
        return None
    try:
        overrides = inst.get_custom_limits() if hasattr(inst, 'get_custom_limits') else {}
        if field_name in overrides and overrides[field_name] is not None:
            val = float(overrides[field_name])
            return val if val >= 0 else None
    except (TypeError, ValueError):
        return None
    return None


def _get_custom_bool(inst, field_name: str):
    if not inst:
        return None
    try:
        overrides = inst.get_custom_limits() if hasattr(inst, 'get_custom_limits') else {}
        if field_name in overrides and overrides[field_name] is not None:
            return bool(overrides[field_name])
    except Exception:
        return None
    return None


_COMPUTE_DEFAULTS = {
    'free': {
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
    },
    'starter': {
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
    },
    'pro': {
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
    },
    'enterprise': {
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
    },
}


def compute_quota(institution_id: str) -> dict:
    """
    Resolve effective compute & storage limits for an institution from its
    active PlanTier row (falling back to _COMPUTE_DEFAULTS) merged with any
    `Institution.custom_limits_json` overrides.
    """
    inst = Institution.query.get(institution_id) if institution_id else None
    plan = (inst.plan if inst and inst.plan else 'free').lower()
    base = dict(_COMPUTE_DEFAULTS.get(plan, _COMPUTE_DEFAULTS['free']))
    tier = _load_db_plan_tier(plan)

    def _pick_float(key: str) -> float:
        ov = _get_custom_float(inst, key)
        if ov is not None:
            return ov
        if tier is not None and getattr(tier, key, None) is not None:
            return float(getattr(tier, key))
        return float(base[key])

    def _pick_int(key: str) -> int:
        ov = _get_custom_limit(inst, key)
        if ov is not None:
            return ov
        if tier is not None and getattr(tier, key, None) is not None:
            return int(getattr(tier, key))
        return int(base[key])

    def _pick_bool(key: str) -> bool:
        ov = _get_custom_bool(inst, key)
        if ov is not None:
            return ov
        if tier is not None and getattr(tier, key, None) is not None:
            return bool(getattr(tier, key))
        return bool(base[key])

    return {
        'plan':                  plan,
        'cpu_limit_per_run':     _pick_float('cpu_limit_per_run'),
        'memory_mb_per_run':     _pick_int('memory_mb_per_run'),
        'disk_mb_per_run':       _pick_int('disk_mb_per_run'),
        'storage_gb_limit':      _pick_float('storage_gb_limit'),
        'run_timeout_sec':       _pick_int('run_timeout_sec'),
        'compile_timeout_sec':   _pick_int('compile_timeout_sec'),
        'max_concurrent_runs':   _pick_int('max_concurrent_runs'),
        'daily_exec_runs_limit': _pick_int('daily_exec_runs_limit'),
        'pids_limit':            _pick_int('pids_limit'),
        'allow_custom_envs':     _pick_bool('allow_custom_envs'),
    }


def enroll_students_in_section(section_id: str, student_ids: list[str], institution_id: str):
    """Transactionally enroll one or more students in a section, enforcing max_students capacity.

    Locks the Section row (FOR UPDATE on Postgres), skips already-enrolled students,
    and returns (added_ids, already_enrolled_ids, error_dict_or_None).
    """
    from app.extensions import db
    from app.models.academic import Section, SectionStudent

    sec = Section.query.filter_by(
        id=section_id, institution_id=institution_id
    ).with_for_update().first()
    if not sec:
        return [], [], {'error': 'Section not found in this institution', 'status': 404}
    if not sec.is_active:
        return [], [], {'error': 'Cannot enroll students into an inactive section.', 'status': 400}

    unique_ids = list(dict.fromkeys(student_ids))
    existing_rows = SectionStudent.query.filter_by(section_id=sec.id).all()
    existing_ids = {r.student_id for r in existing_rows}

    already = [sid for sid in unique_ids if sid in existing_ids]
    to_add = [sid for sid in unique_ids if sid not in existing_ids]

    cap = sec.max_students if sec.max_students is not None else 60
    if len(existing_ids) + len(to_add) > cap:
        remaining = max(0, cap - len(existing_ids))
        return [], already, {
            'error': (
                f'Section "{sec.name}" capacity ({cap}) would be exceeded '
                f'({len(existing_ids)} enrolled, {remaining} slot(s) remaining).'
            ),
            'code': 'section_capacity_exceeded',
            'capacity': cap,
            'enrolled': len(existing_ids),
            'remaining': remaining,
            'status': 409,
        }

    for sid in to_add:
        db.session.add(SectionStudent(section_id=sec.id, student_id=sid))
    return to_add, already, None
