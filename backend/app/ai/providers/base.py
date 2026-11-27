"""
Base abstractions, normalized response/stream contracts, and shared HTTP client
pooling for NexLab's provider-agnostic LLM layer.
"""
from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Iterator

import httpx


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def to_dict(self) -> dict[str, int]:
        total = self.total_tokens or (self.prompt_tokens + self.completion_tokens)
        return {
            'prompt_tokens': int(self.prompt_tokens or 0),
            'completion_tokens': int(self.completion_tokens or 0),
            'total_tokens': int(total or 0),
        }


@dataclass
class LLMResponse:
    content: str = ''
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    provider: str = ''
    model: str = ''
    usage: LLMUsage = field(default_factory=LLMUsage)
    finish_reason: str = 'stop'
    raw_model_tag: str = ''  # e.g. "openai:gpt-4o-mini" or "anthropic:claude-3-5-sonnet"


@dataclass
class LLMStreamChunk:
    """Normalized streaming delta emitted by provider.stream()."""
    type: str  # 'text' | 'tool_call' | 'done'
    text: str = ''
    tool_call: LLMToolCall | None = None
    usage: LLMUsage | None = None
    finish_reason: str = ''


@dataclass
class ProviderConfigSpec:
    """Runtime-resolved provider specification (from DB or env fallback)."""
    id: str
    name: str
    provider_type: str  # openai | anthropic | gemini | groq | openrouter | deepseek | openai_compatible
    api_key: str
    base_url: str = ''
    fast_model: str = ''
    quality_model: str = ''
    code_model: str = ''
    extra_headers: dict[str, str] = field(default_factory=dict)
    priority: int = 100
    timeout_seconds: int = 45
    supports_tools: bool = True
    supports_streaming: bool = True
    supports_json_mode: bool = True
    source: str = 'db'  # 'db' | 'env'

    def model_for_pool(self, pool: str = 'fast') -> str:
        p = (pool or 'fast').lower()
        if p == 'code' and self.code_model:
            return self.code_model
        if p == 'quality' and self.quality_model:
            return self.quality_model
        return self.fast_model or self.quality_model


class ProviderError(Exception):
    """Structured provider failure for circuit-breaker classification."""
    def __init__(self, message: str, status_code: int | None = None, retryable: bool = True):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


def estimate_usage(messages: list[dict], content: str) -> LLMUsage:
    prompt_chars = 0
    for m in messages or []:
        c = m.get('content')
        if isinstance(c, str):
            prompt_chars += len(c)
        elif isinstance(c, list):
            for part in c:
                if isinstance(part, dict):
                    prompt_chars += len(str(part.get('text') or ''))
    comp_chars = len(content or '')
    pt = prompt_chars // 4
    ct = comp_chars // 4
    return LLMUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=pt + ct)


# ── Shared Keep-Alive HTTP Client Pool ───────────────────────────────────────

_http_lock = threading.Lock()
_shared_client: httpx.Client | None = None


def get_http_client() -> httpx.Client:
    """Process-wide keep-alive httpx.Client with bounded connection pool."""
    global _shared_client
    if _shared_client is not None and not _shared_client.is_closed:
        return _shared_client
    with _http_lock:
        if _shared_client is None or _shared_client.is_closed:
            limits = httpx.Limits(
                max_connections=120,
                max_keepalive_connections=40,
                keepalive_expiry=30.0,
            )
            _shared_client = httpx.Client(
                limits=limits,
                timeout=httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0),
                follow_redirects=True,
            )
        return _shared_client


class BaseLLMProvider(ABC):
    """Protocol implemented by every LLM provider adapter."""

    def __init__(self, spec: ProviderConfigSpec):
        self.spec = spec

    @abstractmethod
    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = None,
        json_mode: bool = False,
        reasoning_effort: str | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMResponse:
        ...

    @abstractmethod
    def stream(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.3,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict | None = None,
        json_mode: bool = False,
        reasoning_effort: str | None = None,
        timeout_seconds: float | None = None,
    ) -> Iterator[LLMStreamChunk]:
        ...
