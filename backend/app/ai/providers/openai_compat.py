"""
OpenAI-Compatible LLM Provider Adapter.
Supports: OpenAI, Groq, OpenRouter, DeepSeek, Ollama, vLLM, Azure/LiteLLM,
and any custom OpenAI-compatible `/chat/completions` endpoint.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import uuid
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx

from app.ai.providers.base import (
    BaseLLMProvider,
    LLMResponse,
    LLMStreamChunk,
    LLMToolCall,
    LLMUsage,
    ProviderConfigSpec,
    ProviderError,
    estimate_usage,
    get_http_client,
    parse_tool_args,
    validate_base_url,
)

DEFAULT_BASE_URLS = {
    'openai': 'https://api.openai.com/v1',
    'groq': 'https://api.groq.com/openai/v1',
    'openrouter': 'https://openrouter.ai/api/v1',
    'deepseek': 'https://api.deepseek.com/v1',
    'openai_compatible': 'http://localhost:11434/v1',
}

GROQ_REASONING_MODELS = {'qwen/qwen3.8-27b'}

_validate_base_url = validate_base_url


def _parse_tool_args(raw: Any) -> dict[str, Any]:
    args, _, _ = parse_tool_args(raw)
    return args


class OpenAICompatibleProvider(BaseLLMProvider):
    """Unified adapter for any OpenAI Chat Completions compatible API."""

    def _endpoint(self) -> str:
        base = (self.spec.base_url or DEFAULT_BASE_URLS.get(self.spec.provider_type) or '').strip()
        if not base:
            raise ProviderError(f'Missing base_url for provider {self.spec.name}', status_code=400, retryable=False)
        base = _validate_base_url(base, self.spec.name).rstrip('/')
        if base.endswith('/chat/completions'):
            return base
        return f'{base}/chat/completions'

    def _headers(self) -> dict[str, str]:
        from app.ai.providers.base import merge_extra_headers
        headers = {'Content-Type': 'application/json'}
        if self.spec.api_key:
            headers['Authorization'] = f'Bearer {self.spec.api_key}'
        if self.spec.provider_type == 'openrouter':
            headers.setdefault('HTTP-Referer', 'https://nexlab.app')
            headers.setdefault('X-Title', 'NexLab AI Harness')
        return merge_extra_headers(headers, self.spec.extra_headers)

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        tools: list[dict[str, Any]] | None,
        tool_choice: str | dict | None,
        json_mode: bool,
        reasoning_effort: str | None,
        stream: bool,
        include_reasoning_flags: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            'model': model,
            'messages': messages,
            'max_tokens': max_tokens,
            'temperature': temperature,
        }
        if stream:
            payload['stream'] = True
            if self.spec.provider_type in ('openai', 'groq', 'deepseek'):
                payload['stream_options'] = {'include_usage': True}
        if tools and self.spec.supports_tools:
            payload['tools'] = tools
            if tool_choice is not None:
                payload['tool_choice'] = tool_choice
        if json_mode and self.spec.supports_json_mode and not tools:
            payload['response_format'] = {'type': 'json_object'}
        if include_reasoning_flags:
            if self.spec.provider_type == 'groq' and model in GROQ_REASONING_MODELS:
                payload['reasoning_format'] = 'hidden'
            elif self.spec.provider_type == 'openrouter' and reasoning_effort:
                payload['reasoning'] = {'effort': reasoning_effort}
        return payload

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
        url = self._endpoint()
        headers = self._headers()
        read_timeout = float(timeout_seconds or self.spec.timeout_seconds or 45)
        if max_tokens >= 2000:
            read_timeout = max(read_timeout, 60.0)
        client = get_http_client()

        # Attempt 1 with reasoning flags; if HTTP 400 mentions reasoning/response_format, retry cleanly once
        for attempt in range(2):
            payload = self._build_payload(
                messages,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                tools=tools,
                tool_choice=tool_choice,
                json_mode=json_mode if attempt == 0 else False,
                reasoning_effort=reasoning_effort if attempt == 0 else None,
                stream=False,
                include_reasoning_flags=(attempt == 0),
            )
            try:
                resp = client.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=httpx.Timeout(connect=10.0, read=read_timeout, write=15.0, pool=10.0),
                )
            except httpx.TimeoutException as exc:
                raise ProviderError(f'{self.spec.name} ({model}) timed out: {exc}', status_code=504, retryable=True)
            except httpx.HTTPError as exc:
                raise ProviderError(f'{self.spec.name} ({model}) network error: {exc}', status_code=503, retryable=True)

            if resp.status_code == 400 and attempt == 0:
                body_low = (resp.text or '').lower()
                if any(k in body_low for k in ('reasoning', 'response_format', 'json_object')):
                    continue

            if resp.status_code != 200:
                snippet = (resp.text or '')[:260]
                retryable = resp.status_code in (429, 500, 502, 503, 504)
                raise ProviderError(
                    f'{self.spec.name} ({model}) HTTP {resp.status_code}: {snippet}',
                    status_code=resp.status_code,
                    retryable=retryable,
                )

            data = resp.json()
            choices = data.get('choices') or []
            if not choices:
                raise ProviderError(f'{self.spec.name} ({model}) returned empty choices', status_code=502, retryable=True)

            choice = choices[0] or {}
            msg = choice.get('message') or {}
            content = (msg.get('content') or '').strip()
            if not content and msg.get('reasoning_content'):
                content = str(msg.get('reasoning_content')).strip()
            if not content and msg.get('reasoning') and not msg.get('tool_calls'):
                content = str(msg.get('reasoning')).strip()

            parsed_tool_calls: list[LLMToolCall] = []
            for tc in (msg.get('tool_calls') or []):
                fn = tc.get('function') or {}
                fn_name = fn.get('name') or ''
                if fn_name:
                    args, raw_args, parse_err = parse_tool_args(fn.get('arguments'))
                    parsed_tool_calls.append(LLMToolCall(
                        id=tc.get('id') or f'call_{uuid.uuid4().hex[:12]}',
                        name=fn_name,
                        arguments=args,
                        raw_arguments=raw_args,
                        parse_error=parse_err,
                    ))

            if not content and not parsed_tool_calls:
                raise ProviderError(f'{self.spec.name} ({model}) returned empty content', status_code=502, retryable=True)

            raw_usage = data.get('usage') or {}
            if raw_usage.get('total_tokens') or raw_usage.get('prompt_tokens'):
                usage = LLMUsage(
                    prompt_tokens=int(raw_usage.get('prompt_tokens') or 0),
                    completion_tokens=int(raw_usage.get('completion_tokens') or 0),
                    total_tokens=int(raw_usage.get('total_tokens') or 0),
                )
            else:
                usage = estimate_usage(messages, content)

            tag_prefix = self.spec.provider_type
            raw_model_tag = f'{tag_prefix}:{model}' if tag_prefix != 'groq' else model
            return LLMResponse(
                content=content,
                tool_calls=parsed_tool_calls,
                provider=self.spec.provider_type,
                model=model,
                usage=usage,
                finish_reason=choice.get('finish_reason') or 'stop',
                raw_model_tag=raw_model_tag,
            )

        raise ProviderError(f'{self.spec.name} ({model}) failed after retries', status_code=500, retryable=True)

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
        if not self.spec.supports_streaming:
            res = self.complete(
                messages, model=model, max_tokens=max_tokens, temperature=temperature,
                tools=tools, tool_choice=tool_choice, json_mode=json_mode,
                reasoning_effort=reasoning_effort, timeout_seconds=timeout_seconds,
            )
            if res.content:
                yield LLMStreamChunk(type='text', text=res.content)
            for tc in res.tool_calls:
                yield LLMStreamChunk(type='tool_call', tool_call=tc)
            yield LLMStreamChunk(type='done', usage=res.usage, finish_reason=res.finish_reason)
            return

        url = self._endpoint()
        headers = self._headers()
        read_timeout = float(timeout_seconds or self.spec.timeout_seconds or 60)
        payload = self._build_payload(
            messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
            tool_choice=tool_choice,
            json_mode=json_mode,
            reasoning_effort=reasoning_effort,
            stream=True,
        )
        client = get_http_client()
        accumulated_text: list[str] = []
        tc_buffers: dict[int, dict[str, str]] = {}
        final_usage: LLMUsage | None = None
        finish_reason = 'stop'

        try:
            with client.stream(
                'POST',
                url,
                headers=headers,
                json=payload,
                timeout=httpx.Timeout(connect=10.0, read=read_timeout, write=15.0, pool=10.0),
            ) as resp:
                if resp.status_code != 200:
                    body = resp.read().decode('utf-8', errors='replace')[:260]
                    raise ProviderError(
                        f'{self.spec.name} ({model}) stream HTTP {resp.status_code}: {body}',
                        status_code=resp.status_code,
                        retryable=resp.status_code in (429, 500, 502, 503, 504),
                    )
                for raw_line in resp.iter_lines():
                    line = (raw_line or '').strip()
                    if not line or not line.startswith('data:'):
                        continue
                    data_str = line[5:].strip()
                    if data_str == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data_str)
                    except Exception:
                        continue

                    if chunk.get('usage'):
                        u = chunk['usage']
                        final_usage = LLMUsage(
                            prompt_tokens=int(u.get('prompt_tokens') or 0),
                            completion_tokens=int(u.get('completion_tokens') or 0),
                            total_tokens=int(u.get('total_tokens') or 0),
                        )

                    choices = chunk.get('choices') or []
                    if not choices:
                        continue
                    c0 = choices[0] or {}
                    if c0.get('finish_reason'):
                        finish_reason = c0['finish_reason']
                    delta = c0.get('delta') or {}

                    text_part = delta.get('content')
                    if text_part:
                        accumulated_text.append(text_part)
                        yield LLMStreamChunk(type='text', text=text_part)

                    for tc_delta in (delta.get('tool_calls') or []):
                        idx = int(tc_delta.get('index', 0))
                        buf = tc_buffers.setdefault(idx, {'id': '', 'name': '', 'arguments': ''})
                        if tc_delta.get('id'):
                            buf['id'] = tc_delta['id']
                        fn = tc_delta.get('function') or {}
                        if fn.get('name'):
                            buf['name'] += fn['name']
                        if fn.get('arguments'):
                            buf['arguments'] += fn['arguments']
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream timeout: {exc}', status_code=504, retryable=True)
        except httpx.HTTPError as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream error: {exc}', status_code=503, retryable=True)

        for idx in sorted(tc_buffers.keys()):
            buf = tc_buffers[idx]
            if buf['name']:
                args, raw_args, parse_err = parse_tool_args(buf['arguments'])
                yield LLMStreamChunk(
                    type='tool_call',
                    tool_call=LLMToolCall(
                        id=buf['id'] or f'call_{uuid.uuid4().hex[:12]}',
                        name=buf['name'],
                        arguments=args,
                        raw_arguments=raw_args,
                        parse_error=parse_err,
                    ),
                )

        if final_usage is None:
            final_usage = estimate_usage(messages, ''.join(accumulated_text))
        yield LLMStreamChunk(type='done', usage=final_usage, finish_reason=finish_reason)
