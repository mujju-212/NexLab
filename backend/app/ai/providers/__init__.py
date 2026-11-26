"""
NexLab Provider-Agnostic LLM Layer.
Supports OpenAI, Anthropic, Gemini, Groq, OpenRouter, DeepSeek, and custom
OpenAI-compatible endpoints managed by Platform Admin.
"""
from app.ai.providers.base import (
    BaseLLMProvider,
    LLMResponse,
    LLMStreamChunk,
    LLMToolCall,
    LLMUsage,
    ProviderConfigSpec,
    ProviderError,
)
from app.ai.providers.circuit_breaker import (
    acquire_concurrency_slot,
    all_open_circuits,
    bump_cached_token_count,
    get_cached_token_count,
    get_circuit_status,
    release_concurrency_slot,
    reset_circuit,
    set_cached_token_count,
    token_scope_keys,
)
from app.ai.providers.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from app.ai.providers.registry import (
    complete_with_failover,
    env_fallback_summary,
    invalidate_provider_cache,
    resolve_provider_chain,
    stream_with_failover,
    test_provider_spec,
)

__all__ = [
    'BaseLLMProvider', 'LLMResponse', 'LLMStreamChunk', 'LLMToolCall', 'LLMUsage',
    'ProviderConfigSpec', 'ProviderError',
    'acquire_concurrency_slot', 'all_open_circuits', 'bump_cached_token_count',
    'get_cached_token_count', 'get_circuit_status', 'release_concurrency_slot',
    'reset_circuit', 'set_cached_token_count', 'token_scope_keys',
    'decrypt_api_key', 'encrypt_api_key', 'mask_api_key',
    'complete_with_failover', 'env_fallback_summary', 'invalidate_provider_cache',
    'resolve_provider_chain', 'stream_with_failover', 'test_provider_spec',
]
