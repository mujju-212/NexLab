"""
Base abstractions, normalized response/stream contracts, and shared HTTP client
pooling for NexLab's provider-agnostic LLM layer.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str | None = None
    parse_error: str | None = None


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


PROTECTED_EXTRA_HEADERS = frozenset({
    'host',
    'content-type',
    'authorization',
    'proxy-authorization',
    'cookie',
    'api-key',
    'x-api-key',
    'x-goog-api-key',
    'content-length',
    'transfer-encoding',
})


def merge_extra_headers(base_headers: dict[str, str], extra_headers: dict[str, Any] | None) -> dict[str, str]:
    """Merge user/provider extra_headers while denying protected headers and CRLF/NUL injection."""
    out = dict(base_headers)
    if extra_headers:
        for k, v in extra_headers.items():
            if not k or v is None:
                continue
            ks = str(k).strip()
            vs = str(v)
            if any(ch in ks or ch in vs for ch in ('\r', '\n', '\x00')):
                continue
            if ks.lower() in PROTECTED_EXTRA_HEADERS:
                continue
            out[ks] = vs
    return out


_CGNAT_NET = ipaddress.ip_network('100.64.0.0/10')
_BENCHMARK_NET = ipaddress.ip_network('198.18.0.0/15')


def _allow_local_ai_endpoints() -> bool:
    return os.environ.get('ALLOW_LOCAL_AI_ENDPOINTS', '').strip().lower() in ('1', 'true', 'yes')


def _validate_resolved_ips(
    hostname: str,
    addr_info: list[Any],
    *,
    provider_name: str = 'provider',
    allow_local: bool | None = None,
) -> list[str]:
    """Validate every resolved IP address against the SSRF blocklist and return validated IPs."""
    if allow_local is None:
        allow_local = _allow_local_ai_endpoints()
    validated_ips: list[str] = []
    for info in addr_info:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        # Always block link-local / cloud metadata IPs even when ALLOW_LOCAL_AI_ENDPOINTS=true
        if ip.is_link_local:
            raise ProviderError(
                f'Blocked non-public link-local/metadata base_url IP ({ip_str}) for provider {provider_name}.',
                status_code=400,
                retryable=False,
            )
        if not allow_local:
            is_special_v4 = isinstance(ip, ipaddress.IPv4Address) and (ip in _CGNAT_NET or ip in _BENCHMARK_NET)
            if (
                ip.is_loopback
                or ip.is_private
                or ip.is_unspecified
                or ip.is_multicast
                or ip.is_reserved
                or is_special_v4
            ):
                raise ProviderError(
                    f'Blocked non-public base_url IP ({ip_str}) for provider {provider_name}. '
                    f'Set ALLOW_LOCAL_AI_ENDPOINTS=true to permit local endpoints.',
                    status_code=400,
                    retryable=False,
                )
        if ip_str not in validated_ips:
            validated_ips.append(ip_str)
    if not validated_ips:
        raise ProviderError(
            f'Cannot resolve base_url host for provider {provider_name}: no valid IP addresses returned for {hostname}',
            status_code=400,
            retryable=False,
        )
    return validated_ips


def validate_base_url(url: str, provider_name: str) -> str:
    """Validate provider base_url against SSRF (blocks link-local/metadata always; requires https:// and public IPs unless ALLOW_LOCAL_AI_ENDPOINTS is set)."""
    parsed = urlparse(url)
    allow_local = _allow_local_ai_endpoints()
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise ProviderError(
            f'Invalid base_url for provider {provider_name}: must be https with a valid host',
            status_code=400,
            retryable=False,
        )

    hostname = parsed.hostname
    try:
        addr_info = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ProviderError(
            f'Cannot resolve base_url host for provider {provider_name}: {exc}',
            status_code=400,
            retryable=False,
        )
    _validate_resolved_ips(hostname, addr_info, provider_name=provider_name, allow_local=allow_local)
    if not allow_local and parsed.scheme != 'https':
        raise ProviderError(
            f'Invalid base_url for provider {provider_name}: must use https://',
            status_code=400,
            retryable=False,
        )
    return url


def parse_tool_args(raw: Any) -> tuple[dict[str, Any], str | None, str | None]:
    """
    Parse tool call arguments without silently discarding malformed JSON.
    Returns (arguments_dict, raw_arguments, parse_error).
    """
    if isinstance(raw, dict):
        return raw, None, None
    if raw is None:
        return {}, None, None
    if not isinstance(raw, str):
        err = f'Expected JSON object string or dict for tool arguments, got {type(raw).__name__}'
        return {'_parse_error': err, '_raw': str(raw)}, str(raw), err
    if not raw.strip():
        return {}, None, None
    try:
        parsed = json.loads(raw)
    except Exception as exc:
        err = f'Invalid tool call JSON arguments: {exc}'
        return {'_parse_error': err, '_raw': raw}, raw, err
    if not isinstance(parsed, dict):
        err = f'Tool call arguments must be a JSON object, got {type(parsed).__name__}'
        return {'_parse_error': err, '_raw': raw}, raw, err
    return parsed, None, None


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


# ── Shared PID-Safe Keep-Alive HTTP Client Pool ──────────────────────────────

import httpcore
try:
    from httpcore._backends.sync import SyncBackend as _HttpcoreSyncBackend
except ImportError:
    from httpcore.backends.sync import SyncBackend as _HttpcoreSyncBackend


class _SSRFPinnedSyncBackend(_HttpcoreSyncBackend):
    """
    httpcore SyncBackend that resolves DNS once, validates every returned IP
    against NexLab's SSRF blocklist, and connects directly to the validated IP
    address. httpcore still passes the original hostname to start_tls() for
    TLS SNI and certificate verification.
    """

    def connect_tcp(self, host, port, timeout=None, local_address=None, **kwargs):
        try:
            addr_info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise httpcore.ConnectError(f'DNS resolution failed for {host}: {exc}') from exc

        try:
            validated_ips = _validate_resolved_ips(host, addr_info, provider_name=host)
        except ProviderError as exc:
            raise httpcore.ConnectError(str(exc)) from exc

        last_exc: Exception | None = None
        for ip_str in validated_ips:
            try:
                return super().connect_tcp(
                    ip_str,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    **kwargs,
                )
            except Exception as exc:
                last_exc = exc
        raise httpcore.ConnectError(f'Failed to connect to validated IP(s) for {host}: {last_exc}') from last_exc


_http_lock = threading.Lock()
_shared_clients: dict[int, httpx.Client] = {}


def get_http_client() -> httpx.Client:
    """PID-safe keep-alive httpx.Client with SSRF-pinned DNS, bounded pool, and redirects disabled."""
    pid = os.getpid()
    client = _shared_clients.get(pid)
    if client is not None and not client.is_closed:
        return client
    with _http_lock:
        client = _shared_clients.get(pid)
        if client is None or client.is_closed:
            limits = httpx.Limits(
                max_connections=120,
                max_keepalive_connections=40,
                keepalive_expiry=30.0,
            )
            transport = httpx.HTTPTransport(limits=limits)
            transport._pool._network_backend = _SSRFPinnedSyncBackend()
            client = httpx.Client(
                transport=transport,
                timeout=httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0),
                follow_redirects=False,
            )
            _shared_clients[pid] = client
        return client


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
