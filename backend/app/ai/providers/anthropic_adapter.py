"""
Anthropic Claude Messages API Adapter.
Supports native `tool_use`, system prompts, streaming SSE, and exact token usage.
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
    parse_tool_args,
    validate_base_url,
)

DEFAULT_ANTHROPIC_BASE_URL = 'https://api.anthropic.com/v1'
ANTHROPIC_VERSION = '2023-06-01'


def _content_to_anthropic_blocks(content: Any) -> list[dict[str, Any]]:
    """Convert OpenAI-style text or multimodal content list into Anthropic content blocks."""
    if content is None:
        return []
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}] if content else []
    if isinstance(content, list):
        blocks: list[dict[str, Any]] = []
        for item in content:
            if isinstance(item, str):
                if item:
                    blocks.append({'type': 'text', 'text': item})
                continue
            if not isinstance(item, dict):
                continue
            itype = item.get('type')
            if itype == 'text':
                txt = item.get('text')
                if txt is not None and str(txt) != '':
                    blocks.append({'type': 'text', 'text': str(txt)})
            elif itype == 'image_url':
                img_obj = item.get('image_url') or {}
                url = img_obj.get('url') if isinstance(img_obj, dict) else str(img_obj or '')
                url = str(url or '')
                if url.startswith('data:') and ';base64,' in url:
                    header, b64_data = url.split(';base64,', 1)
                    media_type = header[5:] or 'image/png'
                    blocks.append({
                        'type': 'image',
                        'source': {'type': 'base64', 'media_type': media_type, 'data': b64_data},
                    })
                elif url.startswith(('https://', 'http://')):
                    blocks.append({
                        'type': 'image',
                        'source': {'type': 'url', 'url': url},
                    })
            elif itype == 'image' and isinstance(item.get('source'), dict):
                blocks.append({'type': 'image', 'source': item['source']})
            elif 'text' in item:
                blocks.append({'type': 'text', 'text': str(item['text'])})
        return blocks
    return [{'type': 'text', 'text': str(content)}]


def _convert_messages_to_anthropic(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Convert OpenAI-format messages (including multimodal and tool calls/results) into Anthropic format."""
    system_parts: list[str] = []
    out: list[dict[str, Any]] = []

    for m in messages:
        role = m.get('role')
        content = m.get('content')
        if role == 'system':
            if isinstance(content, list):
                text_chunks = [str(p.get('text', '')) for p in content if isinstance(p, dict) and p.get('text')]
                if text_chunks:
                    system_parts.append('\n'.join(text_chunks))
            elif content:
                system_parts.append(str(content))
            continue

        if role == 'tool':
            if isinstance(content, list):
                tool_content: Any = _content_to_anthropic_blocks(content)
            elif isinstance(content, dict):
                tool_content = json.dumps(content)
            else:
                tool_content = str(content or '')
            block = {
                'type': 'tool_result',
                'tool_use_id': m.get('tool_call_id') or 'call_unknown',
                'content': tool_content,
            }
            if out and out[-1]['role'] == 'user' and isinstance(out[-1]['content'], list):
                out[-1]['content'].append(block)
            else:
                out.append({'role': 'user', 'content': [block]})
            continue

        if role == 'assistant' and m.get('tool_calls'):
            blocks: list[dict[str, Any]] = _content_to_anthropic_blocks(content)
            for tc in m.get('tool_calls') or []:
                fn = tc.get('function') or {}
                parsed_args, _, _ = parse_tool_args(fn.get('arguments'))
                blocks.append({
                    'type': 'tool_use',
                    'id': tc.get('id') or f'toolu_{uuid.uuid4().hex[:12]}',
                    'name': fn.get('name') or '',
                    'input': parsed_args,
                })
            out.append({'role': 'assistant', 'content': blocks})
            continue

        mapped_role = 'assistant' if role == 'assistant' else 'user'
        if isinstance(content, list):
            c_blocks = _content_to_anthropic_blocks(content)
            if not c_blocks:
                continue
            if out and out[-1]['role'] == mapped_role:
                if isinstance(out[-1]['content'], list):
                    out[-1]['content'].extend(c_blocks)
                else:
                    out[-1]['content'] = [{'type': 'text', 'text': out[-1]['content']}] + c_blocks
            else:
                out.append({'role': mapped_role, 'content': c_blocks})
        else:
            text_val = str(content or '')
            if not text_val:
                continue
            if out and out[-1]['role'] == mapped_role and isinstance(out[-1]['content'], str):
                out[-1]['content'] = f"{out[-1]['content']}\n\n{text_val}"
            elif out and out[-1]['role'] == mapped_role and isinstance(out[-1]['content'], list):
                out[-1]['content'].append({'type': 'text', 'text': text_val})
            else:
                out.append({'role': mapped_role, 'content': text_val})

    return '\n\n'.join(system_parts), out


def _convert_tools_to_anthropic(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for t in tools or []:
        fn = t.get('function') if t.get('type') == 'function' else t
        if not isinstance(fn, dict) or not fn.get('name'):
            continue
        converted.append({
            'name': fn['name'],
            'description': fn.get('description') or '',
            'input_schema': fn.get('parameters') or {'type': 'object', 'properties': {}},
        })
    return converted


class AnthropicProvider(BaseLLMProvider):
    """Adapter for Anthropic Messages API (`/v1/messages`)."""

    def _endpoint(self) -> str:
        base = (self.spec.base_url or DEFAULT_ANTHROPIC_BASE_URL).strip()
        base = validate_base_url(base, self.spec.name).rstrip('/')
        if base.endswith('/messages'):
            return base
        return f'{base}/messages'

    def _headers(self) -> dict[str, str]:
        from app.ai.providers.base import merge_extra_headers
        headers = {
            'Content-Type': 'application/json',
            'x-api-key': self.spec.api_key or '',
            'anthropic-version': ANTHROPIC_VERSION,
        }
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
        stream: bool,
    ) -> dict[str, Any]:
        system_prompt, anthropic_msgs = _convert_messages_to_anthropic(messages)
        payload: dict[str, Any] = {
            'model': model,
            'max_tokens': max(1, int(max_tokens)),
            'temperature': temperature,
            'messages': anthropic_msgs or [{'role': 'user', 'content': 'Hello'}],
        }
        if system_prompt:
            payload['system'] = system_prompt
        if stream:
            payload['stream'] = True
        if tools and self.spec.supports_tools:
            anth_tools = _convert_tools_to_anthropic(tools)
            if anth_tools:
                payload['tools'] = anth_tools
                if tool_choice == 'required':
                    payload['tool_choice'] = {'type': 'any'}
                elif tool_choice == 'auto':
                    payload['tool_choice'] = {'type': 'auto'}
                elif isinstance(tool_choice, dict) and tool_choice.get('function', {}).get('name'):
                    payload['tool_choice'] = {'type': 'tool', 'name': tool_choice['function']['name']}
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
        payload = self._build_payload(
            messages, model=model, max_tokens=max_tokens, temperature=temperature,
            tools=tools, tool_choice=tool_choice, stream=False,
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
                retryable=resp.status_code in (429, 500, 502, 503, 504, 529),
            )

        data = resp.json()
        text_parts: list[str] = []
        tool_calls: list[LLMToolCall] = []
        for block in (data.get('content') or []):
            btype = block.get('type')
            if btype == 'text' and block.get('text'):
                text_parts.append(str(block['text']))
            elif btype == 'tool_use' and block.get('name'):
                args, raw_args, parse_err = parse_tool_args(block.get('input'))
                tool_calls.append(LLMToolCall(
                    id=block.get('id') or f'toolu_{uuid.uuid4().hex[:12]}',
                    name=str(block['name']),
                    arguments=args,
                    raw_arguments=raw_args,
                    parse_error=parse_err,
                ))

        content = '\n'.join(text_parts).strip()
        raw_usage = data.get('usage') or {}
        pt = int(raw_usage.get('input_tokens') or 0)
        ct = int(raw_usage.get('output_tokens') or 0)
        usage = LLMUsage(prompt_tokens=pt, completion_tokens=ct, total_tokens=pt + ct) if (pt or ct) else estimate_usage(messages, content)

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            provider='anthropic',
            model=model,
            usage=usage,
            finish_reason=data.get('stop_reason') or 'end_turn',
            raw_model_tag=f'anthropic:{model}',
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
        url = self._endpoint()
        headers = self._headers()
        read_timeout = float(timeout_seconds or self.spec.timeout_seconds or 60)
        payload = self._build_payload(
            messages, model=model, max_tokens=max_tokens, temperature=temperature,
            tools=tools, tool_choice=tool_choice, stream=True,
        )
        client = get_http_client()
        accumulated: list[str] = []
        active_tools: dict[int, dict[str, str]] = {}
        in_tokens = 0
        out_tokens = 0
        stop_reason = 'end_turn'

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
                        retryable=resp.status_code in (429, 500, 502, 503, 504, 529),
                    )
                for raw_line in resp.iter_lines():
                    line = (raw_line or '').strip()
                    if not line.startswith('data:'):
                        continue
                    try:
                        evt = json.loads(line[5:].strip())
                    except Exception:
                        continue
                    etype = evt.get('type')
                    if etype == 'message_start':
                        u = (evt.get('message') or {}).get('usage') or {}
                        in_tokens = int(u.get('input_tokens') or 0)
                    elif etype == 'content_block_start':
                        cb = evt.get('content_block') or {}
                        if cb.get('type') == 'tool_use':
                            active_tools[int(evt.get('index', 0))] = {
                                'id': cb.get('id') or f'toolu_{uuid.uuid4().hex[:12]}',
                                'name': cb.get('name') or '',
                                'json': '',
                            }
                    elif etype == 'content_block_delta':
                        delta = evt.get('delta') or {}
                        dtype = delta.get('type')
                        if dtype == 'text_delta' and delta.get('text'):
                            t = str(delta['text'])
                            accumulated.append(t)
                            yield LLMStreamChunk(type='text', text=t)
                        elif dtype == 'input_json_delta' and delta.get('partial_json'):
                            idx = int(evt.get('index', 0))
                            if idx in active_tools:
                                active_tools[idx]['json'] += str(delta['partial_json'])
                    elif etype == 'message_delta':
                        u = evt.get('usage') or {}
                        out_tokens = int(u.get('output_tokens') or out_tokens)
                        if (evt.get('delta') or {}).get('stop_reason'):
                            stop_reason = evt['delta']['stop_reason']
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream timeout: {exc}', status_code=504, retryable=True)
        except httpx.HTTPError as exc:
            raise ProviderError(f'{self.spec.name} ({model}) stream error: {exc}', status_code=503, retryable=True)

        for idx in sorted(active_tools.keys()):
            tb = active_tools[idx]
            if tb['name']:
                args, raw_args, parse_err = parse_tool_args(tb['json'])
                yield LLMStreamChunk(
                    type='tool_call',
                    tool_call=LLMToolCall(
                        id=tb['id'],
                        name=tb['name'],
                        arguments=args,
                        raw_arguments=raw_args,
                        parse_error=parse_err,
                    ),
                )

        usage = (
            LLMUsage(prompt_tokens=in_tokens, completion_tokens=out_tokens, total_tokens=in_tokens + out_tokens)
            if (in_tokens or out_tokens)
            else estimate_usage(messages, ''.join(accumulated))
        )
        yield LLMStreamChunk(type='done', usage=usage, finish_reason=stop_reason)
