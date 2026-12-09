"""
Provider-Agnostic LLM Registry & Failover Router.

Resolution order (Platform-Admin-managed):
  1. Active `platform`-scoped `AIProviderConfig` rows ordered by `priority ASC`
     (cached in memory for 15s and invalidated immediately on Platform Admin edits).
  2. Dynamic environment-variable fallback chain (read at runtime, never frozen
     at import time): OpenAI -> Anthropic -> DeepSeek -> Groq -> OpenRouter -> Gemini.

Every provider/model leg is protected by the Redis-backed circuit breaker so
unhealthy endpoints fail over in <5ms across all workers.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Iterator

from app.ai.providers.anthropic_adapter import AnthropicProvider
from app.ai.providers.base import (
    BaseLLMProvider,
    LLMResponse,
    LLMStreamChunk,
    ProviderConfigSpec,
    ProviderError,
)
from app.ai.providers.circuit_breaker import (
    COOLDOWN_BAD_MODEL,
    COOLDOWN_RATE_LIMIT,
    COOLDOWN_SERVER_ERR,
    get_circuit_status,
    is_circuit_open,
    record_failure,
    record_success,
)
from app.ai.providers.crypto import decrypt_api_key
from app.ai.providers.gemini_adapter import GeminiProvider
from app.ai.providers.openai_compat import OpenAICompatibleProvider

log = logging.getLogger(__name__)

_cache_lock = threading.Lock()
_db_specs_cache: tuple[float, list[ProviderConfigSpec]] | None = None
_DB_CACHE_TTL_S = 15.0

DEFAULT_GROQ_POOL_FAST = ['qwen/qwen3.8-27b', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b']
DEFAULT_GROQ_POOL_QUALITY = ['qwen/qwen3.8-27b', 'openai/gpt-oss-120b', 'openai/gpt-oss-20b']
DEFAULT_OPENROUTER_MODELS = [
    'nvidia/nemotron-3.5-super-vl:free',
    'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free',
    'recursive/flint-v1.1:free',
    'liquid/lfm-3-1.7b:free',
    'openrouter/free',
    'nvidia/nemotron-3.5-lightning:free',
]
DEFAULT_GEMINI_MODELS = ['gemini-flash-latest', 'gemini-3-flash-preview']


def invalidate_provider_cache() -> None:
    global _db_specs_cache
    with _cache_lock:
        _db_specs_cache = None


def build_adapter(spec: ProviderConfigSpec) -> BaseLLMProvider:
    ptype = (spec.provider_type or '').lower()
    if ptype == 'anthropic':
        return AnthropicProvider(spec)
    if ptype == 'gemini':
        return GeminiProvider(spec)
    return OpenAICompatibleProvider(spec)


def _approved_env_providers(allowed_providers=None) -> set[str]:
    if allowed_providers is not None:
        return {str(p).strip().lower() for p in allowed_providers if str(p).strip()}
    raw = os.environ.get(
        'AI_APPROVED_PROVIDERS',
        'openai,anthropic,deepseek,groq,openrouter,gemini,openai_compatible',
    )
    return {p.strip().lower() for p in raw.split(',') if p.strip()}


def _load_db_platform_specs() -> list[ProviderConfigSpec]:
    global _db_specs_cache
    now = time.time()
    with _cache_lock:
        if _db_specs_cache is not None and (now - _db_specs_cache[0]) < _DB_CACHE_TTL_S:
            return list(_db_specs_cache[1])

    specs: list[ProviderConfigSpec] = []
    try:
        from app.models.ai_provider import AIProviderConfig
        rows = (
            AIProviderConfig.query
            .filter_by(scope='platform', is_active=True)
            .order_by(AIProviderConfig.priority.asc(), AIProviderConfig.created_at.asc())
            .all()
        )
        for row in rows:
            api_key = decrypt_api_key(row.api_key_encrypted or '')
            # Allow keyless local endpoints (e.g. Ollama) for openai_compatible
            if not api_key and row.provider_type != 'openai_compatible':
                continue
            specs.append(ProviderConfigSpec(
                id=row.id,
                name=row.name,
                provider_type=row.provider_type,
                api_key=api_key,
                base_url=row.base_url or '',
                fast_model=row.fast_model,
                quality_model=row.quality_model,
                code_model=row.code_model or row.quality_model,
                extra_headers=row.extra_headers or {},
                priority=row.priority,
                timeout_seconds=row.timeout_seconds or 45,
                supports_tools=bool(row.supports_tools),
                supports_streaming=bool(row.supports_streaming),
                supports_json_mode=bool(row.supports_json_mode),
                source='db',
            ))
    except Exception as exc:
        # Table may not exist yet during early bootstrap or isolated unit tests
        log.debug('[ai.registry] DB provider lookup skipped: %s', exc)
        return []

    with _cache_lock:
        _db_specs_cache = (now, specs)
    return list(specs)


def _cfg_or_env(key: str, default: str = '') -> str:
    try:
        from flask import current_app
        val = current_app.config.get(key)
        if val:
            return str(val).strip()
    except Exception:
        pass
    return (os.environ.get(key) or default).strip()


def _load_env_fallback_specs(allowed_providers=None) -> list[ProviderConfigSpec]:
    """Dynamically construct fallback specs from runtime config/env vars."""
    allowed = _approved_env_providers(allowed_providers)
    specs: list[ProviderConfigSpec] = []

    openai_key = _cfg_or_env('OPENAI_API_KEY')
    if openai_key and 'openai' in allowed:
        specs.append(ProviderConfigSpec(
            id='env:openai',
            name='OpenAI (env)',
            provider_type='openai',
            api_key=openai_key,
            base_url=_cfg_or_env('OPENAI_BASE_URL', 'https://api.openai.com/v1'),
            fast_model=_cfg_or_env('OPENAI_MODEL_FAST', 'gpt-4o-mini'),
            quality_model=_cfg_or_env('OPENAI_MODEL_QUALITY', 'gpt-4o'),
            code_model=_cfg_or_env('OPENAI_MODEL_CODE', 'gpt-4o'),
            priority=900,
            timeout_seconds=45,
            source='env',
        ))

    anth_key = _cfg_or_env('ANTHROPIC_API_KEY')
    if anth_key and 'anthropic' in allowed:
        specs.append(ProviderConfigSpec(
            id='env:anthropic',
            name='Anthropic (env)',
            provider_type='anthropic',
            api_key=anth_key,
            base_url=_cfg_or_env('ANTHROPIC_BASE_URL', 'https://api.anthropic.com/v1'),
            fast_model=_cfg_or_env('ANTHROPIC_MODEL_FAST', 'claude-3-5-haiku-latest'),
            quality_model=_cfg_or_env('ANTHROPIC_MODEL_QUALITY', 'claude-3-5-sonnet-latest'),
            code_model=_cfg_or_env('ANTHROPIC_MODEL_CODE', 'claude-3-5-sonnet-latest'),
            priority=910,
            timeout_seconds=45,
            source='env',
        ))

    ds_key = _cfg_or_env('DEEPSEEK_API_KEY')
    if ds_key and 'deepseek' in allowed:
        ds_timeout = max(5, int(_cfg_or_env('DEEPSEEK_TIMEOUT_SECONDS', '15') or '15'))
        specs.append(ProviderConfigSpec(
            id='env:deepseek',
            name='DeepSeek (env)',
            provider_type='deepseek',
            api_key=ds_key,
            base_url=_cfg_or_env('DEEPSEEK_BASE_URL', 'https://api.deepseek.com/v1'),
            fast_model=_cfg_or_env('DEEPSEEK_MODEL_FAST', 'DeepSeek-V4-Flash'),
            quality_model=_cfg_or_env('DEEPSEEK_MODEL_QUALITY', 'DeepSeek-V4-Pro'),
            priority=920,
            timeout_seconds=ds_timeout,
            source='env',
        ))

    groq_key = _cfg_or_env('GROQ_API_KEY')
    if groq_key and 'groq' in allowed:
        fast_env = _cfg_or_env('GROQ_POOL_FAST')
        qual_env = _cfg_or_env('GROQ_POOL_QUALITY')
        fast_models = [m.strip() for m in fast_env.split(',') if m.strip()] if fast_env else DEFAULT_GROQ_POOL_FAST
        qual_models = [m.strip() for m in qual_env.split(',') if m.strip()] if qual_env else DEFAULT_GROQ_POOL_QUALITY
        for idx, (fm, qm) in enumerate(zip(fast_models, qual_models)):
            specs.append(ProviderConfigSpec(
                id=f'env:groq:{idx}',
                name=f'Groq Pool #{idx + 1} (env)',
                provider_type='groq',
                api_key=groq_key,
                base_url='https://api.groq.com/openai/v1',
                fast_model=fm,
                quality_model=qm,
                priority=930 + idx,
                timeout_seconds=35,
                source='env',
            ))

    or_key = _cfg_or_env('OPENROUTER_API_KEY')
    if or_key and 'openrouter' in allowed:
        for idx, m in enumerate(DEFAULT_OPENROUTER_MODELS):
            specs.append(ProviderConfigSpec(
                id=f'env:openrouter:{idx}',
                name=f'OpenRouter #{idx + 1} (env)',
                provider_type='openrouter',
                api_key=or_key,
                base_url='https://openrouter.ai/api/v1',
                fast_model=m,
                quality_model=m,
                priority=950 + idx,
                timeout_seconds=45,
                source='env',
            ))

    gem_key = _cfg_or_env('GEMINI_API_KEY')
    if gem_key and 'gemini' in allowed:
        for idx, m in enumerate(DEFAULT_GEMINI_MODELS):
            specs.append(ProviderConfigSpec(
                id=f'env:gemini:{idx}',
                name=f'Gemini #{idx + 1} (env)',
                provider_type='gemini',
                api_key=gem_key,
                base_url='https://generativelanguage.googleapis.com/v1beta/models',
                fast_model=m,
                quality_model=m,
                priority=970 + idx,
                timeout_seconds=45,
                source='env',
            ))

    hcnsec_key = _cfg_or_env('HCNSEC_API_KEY')
    hcnsec_url = _cfg_or_env('HCNSEC_BASE_URL', 'https://api.hcnsec.cn/v1')
    if hcnsec_key and 'openai_compatible' in allowed:
        raw_models = _cfg_or_env('HCNSEC_MODELS', 'qwen4-35b-a3b,spark-x2.5')
        h_models = [m.strip() for m in raw_models.split(',') if m.strip()]
        for idx, m in enumerate(h_models):
            specs.append(ProviderConfigSpec(
                id=f'env:hcnsec:{idx}',
                name=f'Hcnsec #{idx + 1} (env)',
                provider_type='openai_compatible',
                api_key=hcnsec_key,
                base_url=hcnsec_url,
                fast_model=m,
                quality_model=m,
                priority=980 + idx,
                timeout_seconds=15,
                supports_tools=False,
                source='env',
            ))

    return specs


def resolve_provider_chain(allowed_providers=None) -> list[ProviderConfigSpec]:
    """Return ordered list of active Platform DB providers followed by env fallbacks."""
    db_specs = _load_db_platform_specs()
    if allowed_providers is not None:
        allowed = _approved_env_providers(allowed_providers)
        db_specs = [s for s in db_specs if s.provider_type.lower() in allowed]
    env_specs = _load_env_fallback_specs(allowed_providers=allowed_providers)
    return db_specs + env_specs


def _classify_failure(exc: ProviderError) -> tuple[int, bool]:
    """Return (cooldown_seconds, open_immediately). cooldown_seconds == 0 means do NOT trip global circuit."""
    sc = exc.status_code
    if sc == 400:
        # Never trip a global provider circuit on client-side bad-request errors.
        return 0, False
    if sc == 429:
        return COOLDOWN_RATE_LIMIT, True
    if sc in (401, 403):
        # Do not trip shared platform circuit breakers on auth/permission errors.
        return 0, False
    if sc == 404:
        return COOLDOWN_BAD_MODEL, False
    return COOLDOWN_SERVER_ERR, False


def complete_with_failover(
    messages: list[dict[str, Any]],
    *,
    pool: str = 'fast',
    max_tokens: int = 1024,
    temperature: float = 0.3,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict | None = None,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
    allowed_providers=None,
    require_tools: bool = False,
    total_timeout: float = 45.0,
) -> LLMResponse | None:
    """
    Execute a chat completion across the resolved provider chain with
    circuit-breaker protection and automatic failover.
    Returns LLMResponse on success, or None if every provider failed/is unavailable.
    """
    chain = resolve_provider_chain(allowed_providers=allowed_providers)
    if not chain:
        log.warning('[ai.registry] No configured LLM providers found in DB or environment')
        return None

    deadline = time.monotonic() + float(total_timeout)
    for spec in chain:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            log.warning('[ai.registry] Total failover deadline (%.1fs) exceeded — aborting chain', total_timeout)
            break
        if require_tools and not spec.supports_tools:
            continue
        model = spec.model_for_pool(pool)
        if not model:
            continue
        if is_circuit_open(spec.id, model):
            continue

        adapter = build_adapter(spec)
        try:
            res = adapter.complete(
                messages,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                tools=tools if spec.supports_tools else None,
                tool_choice=tool_choice if (tools and spec.supports_tools) else None,
                json_mode=json_mode,
                reasoning_effort=reasoning_effort,
                timeout_seconds=min(spec.timeout_seconds, remaining),
            )
            record_success(spec.id, model)
            return res
        except ProviderError as exc:
            cd, immediate = _classify_failure(exc)
            if cd > 0:
                record_failure(spec.id, model, cooldown_seconds=cd, immediate=immediate, reason=str(exc))
            log.warning('[ai.registry] Provider %s (%s) failed: %s — failing over', spec.name, model, exc)
        except Exception as exc:
            record_failure(spec.id, model, cooldown_seconds=COOLDOWN_SERVER_ERR, immediate=False, reason=str(exc))
            log.warning('[ai.registry] Provider %s (%s) unexpected error: %s — failing over', spec.name, model, exc)

    return None


def stream_with_failover(
    messages: list[dict[str, Any]],
    *,
    pool: str = 'fast',
    max_tokens: int = 1024,
    temperature: float = 0.3,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict | None = None,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
    allowed_providers=None,
    require_tools: bool = False,
    total_timeout: float = 45.0,
) -> tuple[ProviderConfigSpec | None, str | None, Iterator[LLMStreamChunk] | None]:
    """
    Select the first healthy provider and return (spec, model, chunk_iterator).
    If a provider fails BEFORE emitting its first chunk, seamlessly fails over
    to the next healthy provider.
    """
    chain = resolve_provider_chain(allowed_providers=allowed_providers)
    deadline = time.monotonic() + float(total_timeout)
    for spec in chain:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            log.warning('[ai.registry] Total stream failover deadline (%.1fs) exceeded — aborting chain', total_timeout)
            break
        if require_tools and not spec.supports_tools:
            continue
        model = spec.model_for_pool(pool)
        if not model or is_circuit_open(spec.id, model):
            continue
        adapter = build_adapter(spec)
        try:
            raw_iter = adapter.stream(
                messages,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                tools=tools if spec.supports_tools else None,
                tool_choice=tool_choice if (tools and spec.supports_tools) else None,
                json_mode=json_mode,
                reasoning_effort=reasoning_effort,
                timeout_seconds=min(spec.timeout_seconds, remaining),
            )
            first_chunk = next(raw_iter)

            def _chained(first=first_chunk, rest=raw_iter, s_id=spec.id, m_id=model):
                try:
                    yield first
                    for c in rest:
                        yield c
                    record_success(s_id, m_id)
                except ProviderError as exc:
                    cd, imm = _classify_failure(exc)
                    if cd > 0:
                        record_failure(s_id, m_id, cooldown_seconds=cd, immediate=imm, reason=str(exc))
                    raise
                except Exception as exc:
                    record_failure(s_id, m_id, cooldown_seconds=COOLDOWN_SERVER_ERR, immediate=False, reason=str(exc))
                    raise

            return spec, model, _chained()
        except StopIteration:
            continue
        except ProviderError as exc:
            cd, imm = _classify_failure(exc)
            if cd > 0:
                record_failure(spec.id, model, cooldown_seconds=cd, immediate=imm, reason=str(exc))
            log.warning('[ai.registry] Stream provider %s (%s) failed pre-chunk: %s — failing over', spec.name, model, exc)
        except Exception as exc:
            record_failure(spec.id, model, cooldown_seconds=COOLDOWN_SERVER_ERR, immediate=False, reason=str(exc))
            log.warning('[ai.registry] Stream provider %s (%s) error: %s — failing over', spec.name, model, exc)

    return None, None, None


def test_provider_spec(spec: ProviderConfigSpec) -> dict[str, Any]:
    """Run a fast live connectivity probe against a single provider spec."""
    t0 = time.time()
    model = spec.model_for_pool('fast')
    adapter = build_adapter(spec)
    try:
        res = adapter.complete(
            [{'role': 'user', 'content': 'Reply with the single word OK.'}],
            model=model,
            max_tokens=16,
            temperature=0.0,
            timeout_seconds=min(int(spec.timeout_seconds or 20), 20),
        )
        latency_ms = int((time.time() - t0) * 1000)
        record_success(spec.id, model)
        return {
            'ok': True,
            'provider': spec.provider_type,
            'model': model,
            'latency_ms': latency_ms,
            'reply_preview': (res.content or '')[:80],
            'usage': res.usage.to_dict(),
        }
    except Exception as exc:
        latency_ms = int((time.time() - t0) * 1000)
        return {
            'ok': False,
            'provider': spec.provider_type,
            'model': model,
            'latency_ms': latency_ms,
            'error': str(exc)[:300],
        }


def env_fallback_summary() -> list[dict[str, Any]]:
    """Non-secret status summary of environment fallback providers for Platform Admin UI."""
    specs = _load_env_fallback_specs()
    seen: set[str] = set()
    out = []
    for s in specs:
        if s.provider_type in seen:
            continue
        seen.add(s.provider_type)
        out.append({
            'id': s.id,
            'name': s.name,
            'provider_type': s.provider_type,
            'fast_model': s.fast_model,
            'quality_model': s.quality_model,
            'source': 'env',
            'circuit_state': get_circuit_status(s.id),
        })
    return out
