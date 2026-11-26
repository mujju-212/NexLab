"""
Google Gemini REST API Provider Adapter.
Supports native `functionDeclarations` / `functionCall`, systemInstruction,
JSON mode, exact `usageMetadata`, and SSE streaming (`streamGenerateContent?alt=sse`).
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Iterator

import httpx

from app.ai.providers.base import (
    BaseLLMProvider,
    LLMResponse,
    LLMStreamChunk,
    LLMToolCall,
    LLMUsage,
    ProviderError,
    estimate_usage,
    get_http_client,
)

DEFAULT_GEMINI_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/models'
GEMINI_MIN_OUTPUT_TOKENS = 1024


def _clean_schema_for_gemini(schema: Any) -> Any:
    """Strip JSON-Schema keywords rejected by Gemini functionDeclarations (e.g. additionalProperties)."""
    if isinstance(schema, list):
        return [_clean_schema_for_gemini(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for k, v in schema.items():
        if k in ('additionalProperties', '$schema', 'default'):
            continue
        out[k] = _clean_schema_for_gemini(v)
    return out


def _convert_messages_to_gemini(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    system_parts: list[str] = []
    contents: list[dict[str, Any]] = []

    for m in messages:
        role = m.get('role')
        content = m.get('content')
        if role == 'system':
            if content:
                system_parts.append(str(content))
            continue

        if role == 'tool':
            fn_name = m.get('name') or 'tool_result'
            try:
                parsed = json.loads(content) if isinstance(content, str) else content
                if not isinstance(parsed, dict):
                    parsed = {'result': parsed}
            except Exception:
                parsed = {'result': str(content or '')}
            contents.append({
                'role': 'user',
                'parts': [{'functionResponse': {'name': fn_name, 'response': parsed}}],
            })
            continue

        if role == 'assistant' and m.get('tool_calls'):
            parts: list[dict[str, Any]] = []
            if content:
                parts.append({'text': str(content)})
            for tc in m.get('tool_calls') or []:
                fn = tc.get('function') or {}
                raw_args = fn.get('arguments')
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args) if raw_args.strip() else {}
                    except Exception:
                        args = {}
                elif isinstance(raw_args, dict):
                    args = raw_args
                else:
                    args = {}
                parts.append({'functionCall': {'name': fn.get('name') or '', 'args': args}})
            contents.append({'role': 'model', 'parts': parts})
            continue

        g_role = 'model' if role == 'assistant' else 'user'
        text_val = str(content or '')
        if not text_val:
            continue
        contents.append({'role': g_role, 'parts': [{'text': text_val}]})

    return '\n\n'.join(system_parts), contents


def _convert_tools_to_gemini(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    decls = []
    for t in tools or []:
        fn = t.get('function') if t.get('type') == 'function' else t
        if not isinstance(fn, dict) or not fn.get('name'):
            continue
        decl: dict[str, Any] = {
            'name': fn['name'],
            'description': fn.get('description') or '',
        }
        params = fn.get('parameters')
        if isinstance(params, dict) and params.get('properties'):
            decl['parameters'] = _clean_schema_for_gemini(params)
        decls.append(decl)
    return [{'functionDeclarations': decls}] if decls else []


class GeminiProvider(BaseLLMProvider):
    """Adapter for Google Gemini REST API."""

    def _endpoint(self, model: str, stream: bool = False) -> str:
        base = (self.spec.base_url or DEFAULT_GEMINI_BASE_URL).strip().rstrip('/')
        action = 'streamGenerateContent?alt=sse' if stream else 'generateContent'
        return f'{base}/{model}:{action}'

    def _headers(self) -> dict[str, str]:
        headers = {
            'Content-Type': 'application/json',
            'x-goog-api-key': self.spec.api_key or '',
        }
        if self.spec.extra_headers:
            for k, v in self.spec.extra_headers.items():
                if k and v is not None:
                    headers[str(k)] = str(v)
        return headers

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        *,
        max_tokens: int,
        temperature: float,
        tools: list[dict[str, Any]] | None,
        json_mode: bool,
    ) -> dict[str, Any]:
        system_prompt, contents = _convert_messages_to_gemini(messages)
        gen_cfg: dict[str, Any] = {
            'maxOutputTokens': max(int(max_tokens), GEMINI_MIN_OUTPUT_TOKENS),
            'temperature': temperature,
        }
        if json_mode and self.spec.supports_json_mode and not tools:
            gen_cfg['responseMimeType'] = 'application/json'

        payload: dict[str, Any] = {
            'contents': contents or [{'role': 'user', 'parts': [{'text': 'Hello'}]}],
            'generationConfig': gen_cfg,
        }
        if system_prompt:
            payload['systemInstruction'] = {'parts': [{'text': system_prompt}]}
        if tools and self.spec.supports_tools:
            g_tools = _convert_tools_to_gemini(tools)
            if g_tools:
                payload['tools'] = g_tools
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
        url = self._endpoint(model, stream=False)
        headers = self._headers()
        read_timeout = float(timeout_seconds or self.spec.timeout_seconds or 45)
        payload = self._build_payload(
            messages, max_tokens=max_tokens, temperature=temperature,
            tools=tools, json_mode=json_mode,
        )
        client = get_http_client()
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

        if resp.status_code != 200:
            raise ProviderError(
                f'{self.spec.name} ({model}) HTTP {resp.status_code}: {(resp.text or "")[:260]}',
                status_code=resp.status_code,
                retryable=resp.status_code in (429, 500, 502, 503, 504),
            )

        data = resp.json()
        candidates = data.get('candidates') or []
        if not candidates:
            raise ProviderError(f'{self.spec.name} ({model}) returned no candidates', status_code=502, retryable=True)

        cand = candidates[0] or {}
        parts = (cand.get('content') or {}).get('parts') or []
        text_parts: list[str] = []
        tool_calls: list[LLMToolCall] = []
        for p in parts:
            if p.get('text'):
                text_parts.append(str(p['text']))
            elif p.get('functionCall'):
                fc = p['functionCall']
                if fc.get('name'):
                    tool_calls.append(LLMToolCall(
                        id=f'call_{uuid.uuid4().hex[:12]}',
                        name=str(fc['name']),
                        arguments=fc.get('args') if isinstance(fc.get('args'), dict) else {},
                    ))

        content = '\n'.join(text_parts).strip()
        if not content and not tool_calls:
            raise ProviderError(f'{self.spec.name} ({model}) returned empty content', status_code=502, retryable=True)

        um = data.get('usageMetadata') or {}
        pt = int(um.get('promptTokenCount') or 0)
        ct = int(um.get('candidatesTokenCount') or 0)
        tt = int(um.get('totalTokenCount') or (pt + ct))
        usage = LLMUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=tt) if tt else estimate_usage(messages, content)

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            provider='gemini',
            model=model,
            usage=usage,
            finish_reason=cand.get('finishReason') or 'STOP',
            raw_model_tag=f'gemini:{model}',
        )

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
        url = self._endpoint(model, stream=True)
        headers = self._headers()
        read_timeout = float(timeout_seconds or self.spec.timeout_seconds or 60)
        payload = self._build_payload(
            messages, max_tokens=max_tokens, temperature=temperature,
            tools=tools, json_mode=json_mode,
        )
        client = get_http_client()
        accumulated: list[str] = []
        final_usage: LLMUsage | None = None
        finish_reason = 'STOP'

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
                    if not line.startswith('data:'):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip())
                    except Exception:
                        continue
                    um = chunk.get('usageMetadata')
                    if um:
                        pt = int(um.get('promptTokenCount') or 0)
                        ct = int(um.get('candidatesTokenCount') or 0)
                        tt = int(um.get('totalTokenCount') or (pt + ct))
                        final_usage = LLMUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=tt)
                    cands = chunk.get('candidates') or []
                    if not cands:
                        continue
                    c0 = cands[0] or {}
                    if c0.get('finishReason'):
                        finish_reason = c0['finishReason']
                    for p in (c0.get('content') or {}).get('parts') or []:
                        if p.get('text'):
                            t = str(p['text'])
                            accumulated.append(t)
                            yield LLMStreamChunk(type='text', text=t)
                        elif p.get('functionCall'):
                            fc = p['functionCall']
                            if fc.get('name'):
                                yield LLMStreamChunk(
                                    type='tool_call',
                                    tool_call=LLMToolCall(
                                        id=f'call_{uuid.uuid4().hex[:12]}',
                                        name=str(fc['name']),
                                        arguments=fc.get('args') if isinstance(fc.get('args'), dict) else {},
                                    ),
                                )
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream timeout: {exc}', status_code=504, retryable=True)
        except httpx.HTTPError as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream error: {exc}', status_code=503, retryable=True)

        if final_usage is None:
            final_usage = estimate_usage(messages, ''.join(accumulated))
        yield LLMStreamChunk(type='done', usage=final_usage, finish_reason=finish_reason)
