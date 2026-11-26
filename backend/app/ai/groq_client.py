"""
Backward-compatible LLM client shim powered by NexLab's provider-agnostic
ProviderRegistry (`app.ai.providers.registry`).

Every existing caller of `groq_chat()` and `groq_single()` automatically gains:
  - Platform-Admin-configured encrypted API keys for ANY provider
    (OpenAI, Anthropic, Gemini, Groq, OpenRouter, DeepSeek, Custom OpenAI-compat)
  - Dynamic env-var fallback (read at runtime, never frozen at import time)
  - Redis-backed circuit-breaker failover across workers
  - Shared keep-alive HTTP connection pooling
"""
from __future__ import annotations

import os
from typing import Any

from app.ai.providers.circuit_breaker import all_open_circuits
from app.ai.providers.registry import (
    DEFAULT_GROQ_POOL_FAST,
    DEFAULT_GROQ_POOL_QUALITY,
    complete_with_failover,
)

DEFAULT_POOLS = {
    'fast': list(DEFAULT_GROQ_POOL_FAST),
    'quality': list(DEFAULT_GROQ_POOL_QUALITY),
}


def get_pool(name: str) -> list[str]:
    env = os.environ.get(f'GROQ_POOL_{name.upper()}')
    if env:
        models = [m.strip() for m in env.split(',') if m.strip()]
        if models:
            return models
    return DEFAULT_POOLS.get(name, DEFAULT_POOLS['fast'])


def groq_chat(
    messages: list[dict[str, Any]],
    pool: str = 'fast',
    max_tokens: int = 200,
    temperature: float = 0.3,
    json_mode: bool = False,
    reasoning_effort: str | None = None,
    allowed_providers=None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict | None = None,
):
    """
    Backward-compatible chat completion returning:
      (text, model_used, is_fallback, usage_dict)
    """
    res = complete_with_failover(
        messages,
        pool=pool,
        max_tokens=max_tokens,
        temperature=temperature,
        tools=tools,
        tool_choice=tool_choice,
        json_mode=json_mode,
        reasoning_effort=reasoning_effort,
        allowed_providers=allowed_providers,
    )
    if res is None:
        return None, None, True, None
    return res.content, res.raw_model_tag or res.model, False, res.usage.to_dict()


def groq_single(
    user_message: str,
    pool: str = 'fast',
    system_prompt: str | None = None,
    max_tokens: int = 200,
    temperature: float = 0.3,
):
    """Convenience single-turn wrapper around groq_chat."""
    messages: list[dict[str, Any]] = []
    if system_prompt:
        messages.append({'role': 'system', 'content': system_prompt})
    messages.append({'role': 'user', 'content': user_message})
    return groq_chat(messages, pool=pool, max_tokens=max_tokens, temperature=temperature)


def rotation_status() -> dict[str, int]:
    """Snapshot of currently open provider/model circuits."""
    return all_open_circuits()
