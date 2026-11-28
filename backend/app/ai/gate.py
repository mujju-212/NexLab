"""
AI governance gate — the single choke-point for every AI call.

Enforces:
  1. Platform-level global switches (`PlatformConfig.ai_enabled`, `ai_hints_enabled`)
  2. Institution-level and per-role AI policy (`AIPolicy` + `AIFeatureConfig`)
  3. Daily & monthly token quotas (with Redis counter caching to avoid 20+ SUM queries/turn)
  4. Per-student daily token cap & `AIUserQuota` monthly cap
  5. Usage logging to `AIUsageLog` (fail-open — logging failure never blocks the response)

Exports:
  - `guarded_ai_call(...)`      — backward-compatible 4-tuple `(text, model, is_fallback, usage_dict)`
  - `guarded_ai_complete(...)`  — structured `LLMResponse | None` with native `tools` / `tool_choice`
  - `guarded_ai_stream(...)`    — streaming `(spec, model, chunk_iterator)` with policy/quota enforcement
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import Any, Iterator

from sqlalchemy import func

from app.ai.providers.base import LLMResponse, LLMStreamChunk, LLMUsage, ProviderConfigSpec
from app.ai.providers.circuit_breaker import (
    bump_cached_token_count,
    get_cached_token_count,
    set_cached_token_count,
    token_scope_keys,
)
from app.ai.providers.registry import complete_with_failover, stream_with_failover

log = logging.getLogger(__name__)


class AIDisabled(Exception):
    """Policy check failed: AI is disabled for this institution / role / feature."""
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class AIQuotaExceeded(Exception):
    """Quota check failed: institution or student has hit their daily/monthly token limit."""
    def __init__(self, reason: str, quota: int, used: int):
        super().__init__(reason)
        self.reason = reason
        self.quota = quota
        self.used = used


_DEFAULT_PLATFORM_DAILY_TOKENS = 2_000_000
_DEFAULT_PLATFORM_USER_DAILY_TOKENS = 50_000


def _platform_daily_tokens() -> int:
    try:
        from app.models.institution import PlatformConfig
        raw = PlatformConfig.get('groq_daily_limit')
        if raw:
            return int(raw) * 2_000
    except Exception as exc:
        from app.extensions import db
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] platform daily limit read failed: %s', exc)
    return _DEFAULT_PLATFORM_DAILY_TOKENS


def _platform_user_daily_tokens() -> int:
    try:
        from app.models.institution import PlatformConfig
        raw = PlatformConfig.get('platform_user_daily_tokens')
        if raw is not None and str(raw).strip() != '':
            val = int(raw)
            if val > 0:
                return val
    except Exception as exc:
        from app.extensions import db
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] platform_user_daily_tokens read failed: %s', exc)
    return _DEFAULT_PLATFORM_USER_DAILY_TOKENS


def _user_tokens_today(user_id: str) -> int:
    scope_key = token_scope_keys(user_id=user_id).get('user_day')
    if scope_key:
        cached = get_cached_token_count(scope_key)
        if cached is not None:
            return cached

    from app.models.ai_usage import AIUsageLog
    from app.extensions import db
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        row = (db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
               .filter(
                   AIUsageLog.institution_id.is_(None),
                   AIUsageLog.user_id == user_id,
                   AIUsageLog.created_at >= today_start,
                   AIUsageLog.success == True,
               )
               .scalar())
        val = int(row or 0)
        if scope_key:
            set_cached_token_count(scope_key, val, ttl_seconds=90)
        return val
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] _user_tokens_today failed: %s', exc)
        return 0


def _tokens_used_today(institution_id: str) -> int:
    scope_key = token_scope_keys(institution_id=institution_id).get('inst_day')
    if scope_key:
        cached = get_cached_token_count(scope_key)
        if cached is not None:
            return cached

    from app.models.ai_usage import AIUsageLog
    from app.extensions import db
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        row = (db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
               .filter(
                   AIUsageLog.institution_id == institution_id,
                   AIUsageLog.created_at >= today_start,
                   AIUsageLog.success == True,
               )
               .scalar())
        val = int(row or 0)
        if scope_key:
            set_cached_token_count(scope_key, val, ttl_seconds=90)
        return val
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] _tokens_used_today failed: %s', exc)
        return 0


def _tokens_used_this_month(institution_id: str) -> int:
    scope_key = token_scope_keys(institution_id=institution_id).get('inst_month')
    if scope_key:
        cached = get_cached_token_count(scope_key)
        if cached is not None:
            return cached

    from app.models.ai_usage import AIUsageLog
    from app.extensions import db
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    try:
        row = (db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
               .filter(
                   AIUsageLog.institution_id == institution_id,
                   AIUsageLog.created_at >= month_start,
                   AIUsageLog.success == True,
               )
               .scalar())
        val = int(row or 0)
        if scope_key:
            set_cached_token_count(scope_key, val, ttl_seconds=120)
        return val
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] _tokens_used_this_month failed: %s', exc)
        return 0


def _student_tokens_today(institution_id: str, user_id: str) -> int:
    scope_key = token_scope_keys(institution_id=institution_id, user_id=user_id).get('student_day')
    if scope_key:
        cached = get_cached_token_count(scope_key)
        if cached is not None:
            return cached

    from app.models.ai_usage import AIUsageLog
    from app.extensions import db
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        row = (db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0))
               .filter(
                   AIUsageLog.institution_id == institution_id,
                   AIUsageLog.user_id == user_id,
                   AIUsageLog.created_at >= today_start,
                   AIUsageLog.success == True,
               )
               .scalar())
        val = int(row or 0)
        if scope_key:
            set_cached_token_count(scope_key, val, ttl_seconds=90)
        return val
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        log.warning('[ai.gate] _student_tokens_today failed: %s', exc)
        return 0


def _log_usage(institution_id, user_id, role, feature, model, provider,
               usage_dict, cost, latency_ms, success, section_subject_id):
    """Write one AIUsageLog row and bump Redis token counters. Never raises."""
    try:
        from app.models.ai_usage import AIUsageLog, _estimate_cost
        from app.extensions import db

        prompt_tokens     = (usage_dict or {}).get('prompt_tokens', 0)
        completion_tokens = (usage_dict or {}).get('completion_tokens', 0)
        total_tokens      = (usage_dict or {}).get('total_tokens', 0)

        if success and total_tokens > 0:
            for k in token_scope_keys(institution_id=institution_id, user_id=user_id).values():
                bump_cached_token_count(k, total_tokens)

        log_row = AIUsageLog(
            institution_id     = institution_id,
            user_id            = user_id,
            role               = role,
            feature            = feature,
            model              = model or 'unknown',
            provider           = provider or 'unknown',
            prompt_tokens      = prompt_tokens,
            completion_tokens  = completion_tokens,
            total_tokens       = total_tokens,
            estimated_cost_usd = cost or _estimate_cost(model or '', total_tokens),
            latency_ms         = latency_ms,
            success            = success,
            section_subject_id = section_subject_id,
        )
        from sqlalchemy.orm import Session
        with Session(db.engine) as log_session:
            log_session.add(log_row)
            if institution_id and user_id and total_tokens > 0:
                from app.models.ai_governance import AIUserQuota
                updated_rows = (
                    log_session.query(AIUserQuota)
                    .filter_by(institution_id=institution_id, user_id=user_id)
                    .update({
                        AIUserQuota.current_month_tokens: (
                            db.func.coalesce(AIUserQuota.current_month_tokens, 0) + total_tokens
                        )
                    }, synchronize_session=False)
                )
                if updated_rows:
                    log_session.flush()
                    uq = (
                        log_session.query(AIUserQuota)
                        .filter_by(institution_id=institution_id, user_id=user_id)
                        .first()
                    )
                    if uq is not None and uq.monthly_token_quota and uq.monthly_token_quota > 0:
                        pct = ((uq.current_month_tokens or 0) / uq.monthly_token_quota) * 100.0
                        if pct >= 100:
                            uq.status = 'blocked'
                        elif pct >= 90:
                            uq.status = 'warning'
                        else:
                            uq.status = 'active'
            log_session.commit()
    except Exception as exc:
        log.warning('[ai.gate] usage log write failed (non-fatal): %s', exc)


def enforce_ai_policy_and_quota(
    feature: str,
    *,
    institution_id: str | None = None,
    user_id: str | None = None,
    role: str = 'student',
) -> None:
    """Run all platform, institution, feature, and quota checks. Raises AIDisabled or AIQuotaExceeded."""
    user_role = role

    # 1. Platform global switch
    try:
        from app.models.institution import PlatformConfig
        if PlatformConfig.get('ai_enabled', 'true').lower() == 'false':
            raise AIDisabled('AI features are disabled platform-wide by the administrator.')
        if feature == 'hint' and PlatformConfig.get('ai_hints_enabled', 'true').lower() == 'false':
            raise AIDisabled('AI hints are disabled platform-wide by the administrator.')
    except AIDisabled:
        raise
    except Exception as exc:
        from app.extensions import db
        try:
            db.session.rollback()
        except Exception:
            pass
        log.error('[ai.gate] PlatformConfig check failed (fail-closed): %s', exc)
        raise AIDisabled('AI platform policy verification failed; blocking call safely.')

    # 2. Institution policy switch
    policy = None
    if institution_id:
        try:
            from app.models.ai_usage import AIPolicy
            policy = AIPolicy.get_or_create(institution_id, updated_by=user_id)
        except Exception as exc:
            log.error('[ai.gate] policy fetch failed (fail-closed): %s', exc)
            try:
                from app.extensions import db
                db.session.rollback()
            except Exception:
                pass
            raise AIDisabled('Institution AI policy verification failed; blocking call safely.')

    if policy:
        if not policy.ai_enabled_global:
            raise AIDisabled('AI features are disabled for your institution.')
        if user_role == 'student' and not policy.ai_enabled_students:
            raise AIDisabled('AI features are currently disabled for students at your institution.')
        if user_role == 'instructor' and not policy.ai_enabled_instructors:
            raise AIDisabled('AI features are currently disabled for instructors at your institution.')
        flags = policy.feature_flags()
        if not flags.get(feature, True):
            raise AIDisabled(f'The {feature} AI feature is currently turned off for your institution.')

    # Granular per-feature governance (AIFeatureConfig)
    if institution_id:
        try:
            from app.models.ai_governance import AIFeatureConfig
            feat_cfg = AIFeatureConfig.query.filter_by(
                institution_id=institution_id, feature_id=feature
            ).first()
            if feat_cfg is not None:
                if not feat_cfg.enabled:
                    raise AIDisabled(f'The {feat_cfg.name or feature} AI feature is currently disabled for your institution.')
                allowed_roles = [r.strip().lower() for r in (feat_cfg.get_roles() or [])]
                if allowed_roles:
                    role_aliases = {
                        'student': {'student'},
                        'instructor': {'instructor', 'ta'},
                        'institution_admin': {'institution admin', 'institution_admin', 'admin'},
                        'platform_admin': {'platform_admin', 'admin', 'institution admin'},
                    }
                    caller_aliases = role_aliases.get(user_role, {user_role})
                    if user_role not in ('platform_admin', 'admin') and not (caller_aliases & set(allowed_roles)):
                        raise AIDisabled(f'The {feat_cfg.name or feature} AI feature is not enabled for your role.')
                if feat_cfg.rate_limit_per_hour is not None and feat_cfg.rate_limit_per_hour > 0:
                    from app.models.ai_usage import AIUsageLog
                    one_hour_ago = datetime.utcnow() - timedelta(hours=1)
                    recent_calls = AIUsageLog.query.filter(
                        AIUsageLog.institution_id == institution_id,
                        AIUsageLog.feature == feature,
                        AIUsageLog.created_at >= one_hour_ago,
                    ).count()
                    if recent_calls >= feat_cfg.rate_limit_per_hour:
                        raise AIQuotaExceeded(
                            reason=f'Hourly rate limit ({feat_cfg.rate_limit_per_hour}/hr) reached for {feat_cfg.name or feature}.',
                            quota=feat_cfg.rate_limit_per_hour,
                            used=recent_calls,
                        )
        except (AIDisabled, AIQuotaExceeded):
            raise
        except Exception as exc:
            log.error('[ai.gate] AIFeatureConfig check failed (fail-closed): %s', exc)
            raise AIDisabled('AI feature policy verification failed; blocking call safely.')

    # 3. Quota check
    if institution_id:
        used_today = _tokens_used_today(institution_id)
        inst_quota = None
        inst_plan_monthly = None
        if policy and policy.daily_token_quota:
            inst_quota = policy.daily_token_quota
        else:
            try:
                from app.models.institution import Institution
                from app.institution.quota import get_plan_spec
                inst_obj = Institution.query.get(institution_id)
                if inst_obj:
                    spec = get_plan_spec(inst_obj.plan)
                    inst_plan_monthly = spec.get('ai_tokens_monthly')
                    if inst_obj.groq_limit_override is not None:
                        inst_quota = int(inst_obj.groq_limit_override) * 2_000
                    elif spec.get('groq_daily_default'):
                        inst_quota = int(spec['groq_daily_default']) * 2_000
            except Exception:
                pass
            if inst_quota is None:
                inst_quota = _platform_daily_tokens()

        hard_stop = policy.hard_stop if policy else True

        if inst_quota and used_today >= inst_quota:
            if hard_stop:
                raise AIQuotaExceeded(
                    reason=f'Daily AI token quota ({inst_quota:,}) reached for this institution.',
                    quota=inst_quota,
                    used=used_today,
                )
            log.warning('[ai.gate] institution %s over daily quota (%d/%d) — warn-only',
                        institution_id, used_today, inst_quota)

        eff_monthly = (policy.monthly_token_quota if (policy and policy.monthly_token_quota) else inst_plan_monthly)
        if eff_monthly:
            used_month = _tokens_used_this_month(institution_id)
            if used_month >= eff_monthly:
                if hard_stop:
                    raise AIQuotaExceeded(
                        reason=f'Monthly AI token quota ({eff_monthly:,}) reached for this institution.',
                        quota=eff_monthly,
                        used=used_month,
                    )
                log.warning('[ai.gate] institution %s over monthly quota (%d/%d) — warn-only',
                            institution_id, used_month, eff_monthly)

        if user_role == 'student' and policy and policy.per_student_daily_quota:
            student_used = _student_tokens_today(institution_id, user_id)
            if student_used >= policy.per_student_daily_quota:
                if hard_stop:
                    raise AIQuotaExceeded(
                        reason=f'Daily AI token limit ({policy.per_student_daily_quota:,}) reached for your account.',
                        quota=policy.per_student_daily_quota,
                        used=student_used,
                    )
                log.warning('[ai.gate] student %s over per-student quota (%d/%d) — warn-only',
                            user_id, student_used, policy.per_student_daily_quota)

        if user_id:
            try:
                from app.models.ai_governance import AIUserQuota
                uq = AIUserQuota.query.filter_by(
                    institution_id=institution_id, user_id=user_id
                ).first()
                if uq is not None:
                    uq_used = uq.current_month_tokens or 0
                    uq_limit = uq.monthly_token_quota
                    if uq.status == 'blocked' or (uq_limit is not None and uq_used >= uq_limit):
                        if hard_stop:
                            raise AIQuotaExceeded(
                                reason=f'Monthly AI token quota ({uq_limit:,}) reached for your account.',
                                quota=uq_limit,
                                used=uq_used,
                            )
                        log.warning('[ai.gate] user %s over monthly AIUserQuota (%d/%d) — warn-only',
                                    user_id, uq_used, uq_limit or 0)
            except AIQuotaExceeded:
                raise
            except Exception as exc:
                log.error('[ai.gate] AIUserQuota check failed (fail-closed): %s', exc)
                raise AIDisabled(reason='Unable to verify AI quota policy.')
    elif user_id and user_role not in ('platform_admin', 'admin'):
        from app.extensions import db
        from app.platform_user.routes import _user_has_pro_access, resolve_user_ai_daily_limit
        from app.models.ai_usage import AIUsageLog
        has_pro = _user_has_pro_access(user_id)
        daily_call_limit = int(resolve_user_ai_daily_limit(user_id) or (100 if has_pro else 15))
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        calls_today = int(
            db.session.query(db.func.count(AIUsageLog.id))
            .filter(AIUsageLog.user_id == user_id, AIUsageLog.created_at >= today_start)
            .scalar()
            or 0
        )
        if daily_call_limit > 0 and calls_today >= daily_call_limit:
            tier_name = 'Pro Plan' if has_pro else 'Free Plan'
            raise AIQuotaExceeded(
                reason=f'Daily AI Coach limit ({daily_call_limit} calls/day on {tier_name}) reached. Resets at midnight UTC.',
                quota=daily_call_limit,
                used=calls_today,
            )
        base_token_quota = _platform_user_daily_tokens()
        individual_quota = (base_token_quota * 4) if has_pro else base_token_quota
        user_used = _user_tokens_today(user_id)
        if individual_quota and user_used >= individual_quota:
            raise AIQuotaExceeded(
                reason=f'Daily AI token limit ({individual_quota:,}) reached for your account.',
                quota=individual_quota,
                used=user_used,
            )


def guarded_ai_complete(
    feature: str,
    *,
    institution_id: str | None = None,
    user_id: str | None = None,
    role: str = 'student',
    messages: list[dict[str, Any]],
    pool: str = 'fast',
    max_tokens: int = 1024,
    temperature: float = 0.3,
    section_subject_id: str | None = None,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict | None = None,
    skip_policy_check: bool = False,
) -> LLMResponse | None:
    """
    Policy check -> quota check -> ProviderRegistry completion -> usage log.
    Returns structured LLMResponse (including native `tool_calls`) or None.
    """
    if not skip_policy_check:
        enforce_ai_policy_and_quota(feature, institution_id=institution_id, user_id=user_id, role=role)

    from app.models.ai_usage import _estimate_cost

    t0 = time.time()
    try:
        res = complete_with_failover(
            messages,
            pool=pool,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
            tool_choice=tool_choice,
            json_mode=json_mode,
            reasoning_effort=reasoning_effort,
        )
    except Exception as exc:
        latency_ms = int((time.time() - t0) * 1000)
        log.error('[ai.gate] provider completion raised unexpectedly: %s', exc)
        _log_usage(
            institution_id, user_id, role, feature,
            model='unknown', provider='unknown',
            usage_dict=None, cost=0, latency_ms=latency_ms,
            success=False, section_subject_id=section_subject_id,
        )
        raise

    latency_ms = int((time.time() - t0) * 1000)
    if res is None:
        _log_usage(
            institution_id, user_id, role, feature,
            model='unavailable', provider='none',
            usage_dict=None, cost=0, latency_ms=latency_ms,
            success=False, section_subject_id=section_subject_id,
        )
        return None

    usage_dict = res.usage.to_dict()
    cost = _estimate_cost(res.model, usage_dict.get('total_tokens', 0))
    _log_usage(
        institution_id, user_id, role, feature,
        model=res.model, provider=res.provider,
        usage_dict=usage_dict, cost=cost,
        latency_ms=latency_ms,
        success=True,
        section_subject_id=section_subject_id,
    )
    return res


def guarded_ai_stream(
    feature: str,
    *,
    institution_id: str | None = None,
    user_id: str | None = None,
    role: str = 'student',
    messages: list[dict[str, Any]],
    pool: str = 'fast',
    max_tokens: int = 1024,
    temperature: float = 0.3,
    section_subject_id: str | None = None,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict | None = None,
    skip_policy_check: bool = False,
) -> tuple[ProviderConfigSpec | None, str | None, Iterator[LLMStreamChunk] | None]:
    """Policy-checked streaming completion with automatic usage logging on stream completion."""
    if not skip_policy_check:
        enforce_ai_policy_and_quota(feature, institution_id=institution_id, user_id=user_id, role=role)

    t0 = time.time()
    spec, model, raw_iter = stream_with_failover(
        messages,
        pool=pool,
        max_tokens=max_tokens,
        temperature=temperature,
        tools=tools,
        tool_choice=tool_choice,
        json_mode=json_mode,
        reasoning_effort=reasoning_effort,
    )
    if raw_iter is None or spec is None or model is None:
        return None, None, None

    def _logged_stream():
        final_usage: LLMUsage | None = None
        success = False
        try:
            for chunk in raw_iter:
                if chunk.type == 'done':
                    final_usage = chunk.usage
                    success = True
                yield chunk
        finally:
            latency_ms = int((time.time() - t0) * 1000)
            from app.models.ai_usage import _estimate_cost
            u_dict = final_usage.to_dict() if final_usage else None
            cost = _estimate_cost(model, (u_dict or {}).get('total_tokens', 0))
            _log_usage(
                institution_id, user_id, role, feature,
                model=model, provider=spec.provider_type,
                usage_dict=u_dict, cost=cost,
                latency_ms=latency_ms,
                success=success,
                section_subject_id=section_subject_id,
            )

    return spec, model, _logged_stream()


def guarded_ai_call(
    feature: str,
    *,
    institution_id: str | None = None,
    user_id: str | None = None,
    role: str = 'student',
    messages: list[dict[str, Any]],
    pool: str = 'fast',
    max_tokens: int = 200,
    temperature: float = 0.3,
    section_subject_id: str | None = None,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
):
    """
    Backward-compatible 4-tuple wrapper:
      (text, model_tag, is_fallback, usage_dict)
    """
    res = guarded_ai_complete(
        feature,
        institution_id=institution_id,
        user_id=user_id,
        role=role,
        messages=messages,
        pool=pool,
        max_tokens=max_tokens,
        temperature=temperature,
        section_subject_id=section_subject_id,
        json_mode=json_mode,
        reasoning_effort=reasoning_effort,
    )
    if res is None:
        return None, None, True, None
    return res.content, res.raw_model_tag or res.model, False, res.usage.to_dict()
