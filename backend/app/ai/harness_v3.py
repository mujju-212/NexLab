"""
NexLab Claude-Code-Grade AI Harness Engine v3 (`backend/app/ai/harness_v3.py`).

Upgrades over v2:
  1. Native tool calling (`tools` / `tool_choice`) across OpenAI, Anthropic, Gemini,
     Groq, DeepSeek, OpenRouter, and custom OpenAI-compatible endpoints (with seamless
     JSON-in-text fallback for legacy models).
  2. Strict argument validation & type coercion (`validate_and_coerce_args`) with
     bounded LLM self-correction on invalid/missing parameters.
  3. Explicit persisted `plan_steps` todo checklist emitted in real time.
  4. Unified `ToolPermissionContext` confirmation gating BEFORE high-impact /
     destructive mutations, persisting `resume_state` on `HarnessRun` so confirmed
     runs execute and synthesize cleanly.
  5. True end-to-end SSE streaming (`run_start`, `plan_update`, `tool_start`,
     `tool_result`, `confirmation_required`, `token`, `done`).
  6. Dynamic screen + domain tool routing (up to 32 tools, fixing the 18-tool
     Institution Admin truncation bug).
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Iterator

from flask import g

from app.ai.claw_runtime import QueryEngineConfig, UsageSummary, match_slash_command

ENGINE_CONFIG = QueryEngineConfig()
from app.ai.gate import enforce_ai_policy_and_quota, guarded_ai_complete, guarded_ai_stream
from app.ai.tool_schemas import (
    build_openai_tool_schema,
    classify_tool_risk,
    humanize_tool_label,
    requires_tool_confirmation,
    select_tools_for_turn,
    validate_and_coerce_args,
)
from app.models.institution import Institution
from app.models.user import User

log = logging.getLogger(__name__)


def _summarize_tool_result(result: Any) -> str:
    if isinstance(result, dict):
        for key in ('message', 'summary', 'title', 'status'):
            if result.get(key):
                return str(result[key])[:180]
        if result.get('error'):
            return str(result['error'])[:180]
        return f"Returned {len(result)} field(s)"
    if isinstance(result, list):
        return f"Returned {len(result)} item(s)"
    return str(result or 'Completed')[:180]


def _format_screen_context_block(page_context: dict[str, Any] | None) -> str:
    if not isinstance(page_context, dict) or not page_context:
        return ''
    parts = []
    if page_context.get('route'):
        parts.append(f"Route: {page_context['route']}")
    if page_context.get('page_title'):
        parts.append(f"Page: {page_context['page_title']}")
    if page_context.get('active_tab'):
        parts.append(f"Active Tab: {page_context['active_tab']}")
    for k in ('experiment_id', 'exam_id', 'session_id', 'section_id', 'student_id', 'subject_id', 'course_slug', 'exercise_id', 'exercise_title', 'problem_slug', 'problem_title', 'difficulty', 'selected_block_id'):
        if page_context.get(k):
            parts.append(f"{k}: {page_context[k]}")
    if page_context.get('language'):
        parts.append(f"Editor Language: {page_context['language']}")
    live_code = page_context.get('editor_code') or page_context.get('code')
    if live_code:
        code_snip = str(live_code)[:2500]
        parts.append(f"Live Editor Code:\n```\n{code_snip}\n```")
    live_err = page_context.get('compiler_stderr') or page_context.get('last_error') or page_context.get('error')
    if live_err:
        err_snip = str(live_err)[:1000]
        parts.append(f"Live Compiler/Runtime Error:\n{err_snip}")
    live_out = page_context.get('compiler_stdout') or page_context.get('last_output')
    if live_out:
        out_snip = str(live_out)[:800]
        parts.append(f"Live Output:\n{out_snip}")
    if page_context.get('visible_errors'):
        parts.append(f"Visible UI Errors: {str(page_context['visible_errors'])[:400]}")
    if page_context.get('active_filters'):
        parts.append(f"Active Filters: {json.dumps(page_context['active_filters'], default=str)[:300]}")
    return '\n'.join(parts)


def stream_harness_turn(
    *,
    prompt: str,
    institution_id: str | None,
    user_id: str,
    role: str,
    mode: str = 'chat',
    doc_id: str | None = None,
    web_search_enabled: bool = False,
    chat_history: list[dict[str, Any]] | None = None,
    page_context: dict[str, Any] | None = None,
    compact_memory: str | None = None,
    session_id: str | None = None,
    run_id: str | None = None,
    attached_text: str | None = None,
    attached_url: str | None = None,
) -> Iterator[dict[str, Any]]:
    """
    Generator yielding structured real-time events for a single AI Harness turn:
      - run_start
      - plan_update
      - tool_start
      - tool_result
      - confirmation_required
      - token
      - done
    """
    from app.ai.agent import AgentToolError, _extract_json, _truncate, run_web_search
    from app.ai.harness import (
        _emit_ai_event,
        _extract_experiment_build_args,
        _has_experiment_create_intent,
        build_six_layer_prompt,
        enforce_socratic_guardrail,
        search_scoped_documents,
    )
    from app.ai.learner_context import build_role_context
    from app.ai.role_tools import CONFIRM_ACTION_NAMES, get_tools_for_role

    t_start = time.time()
    run_id = run_id or str(uuid.uuid4())
    raw_role = (role or 'student').lower().strip()
    role_key = 'admin' if raw_role == 'platform_admin' else raw_role

    g.user_id = user_id
    g.institution_id = institution_id
    g.role = role_key
    g.harness_page_context = page_context or {}

    yield {
        'event': 'run_start',
        'data': {
            'run_id': run_id,
            'session_id': session_id,
            'role': role_key,
            'mode': mode,
        },
    }

    user_obj = User.query.get(user_id) if user_id else None
    inst_obj = Institution.query.get(institution_id) if institution_id else None

    try:
        role_context_block = build_role_context(user_obj) if user_obj else ''
    except Exception:
        role_context_block = ''

    role_tools = get_tools_for_role(role_key)
    matched_cmd, effective_prompt = match_slash_command(prompt, role_key)

    selected_tools = select_tools_for_turn(
        role_tools=role_tools,
        role_key=role_key,
        mode=mode,
        prompt=effective_prompt,
        page_context=page_context,
        max_tools=32,
    )
    openai_tool_defs = [
        build_openai_tool_schema(name, entry[0], entry[1] if len(entry) > 1 else name)
        for name, entry in selected_tools.items()
    ]
    catalog_lines = [
        f"- `{name}`: {(entry[1] if len(entry) > 1 else '')[:220]}"
        for name, entry in selected_tools.items()
    ]
    catalog_str = '\n'.join(catalog_lines)

    plan_steps: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    usage_summary = UsageSummary()
    provider_used = ''
    model_used = ''
    pending_action = None
    generated_doc = None
    sources: list[dict[str, Any]] = []
    pre_observations: list[str] = []

    # Optional inline attachment context (from unified VS Code sidebar + Attach menu)
    if attached_text and attached_text.strip():
        pre_observations.append(f"Attached Reference Text:\n{attached_text.strip()[:6000]}")
    if attached_url and attached_url.strip():
        pre_observations.append(f"Attached URL Reference: {attached_url.strip()}")

    # 1. Optional Web Search
    if web_search_enabled:
        step_id = f'step_{len(plan_steps) + 1}'
        plan_steps.append({'id': step_id, 'title': 'Search the web', 'tool': 'search_web', 'status': 'running'})
        yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}
        yield {'event': 'tool_start', 'data': {'step_id': step_id, 'tool': 'search_web', 'label': 'Web Search', 'args': {'query': effective_prompt}}}
        _emit_ai_event(user_id, 'ai:tool_start', {'tool': 'search_web', 'session_id': session_id})
        t0 = time.time()
        web_res = run_web_search(effective_prompt, max_results=4)
        dur = int((time.time() - t0) * 1000)
        tool_calls.append({'tool': 'search_web', 'args': {'query': effective_prompt}, 'result': web_res, 'duration_ms': dur})
        sources.extend([
            {'type': 'web', 'title': w.get('title'), 'url': w.get('url'), 'snippet': w.get('snippet')}
            for w in web_res if isinstance(w, dict) and w.get('url')
        ])
        pre_observations.append(f"Web Search Results:\n{_truncate(web_res)}")
        plan_steps[-1]['status'] = 'done'
        plan_steps[-1]['summary'] = f'Found {len(web_res)} results'
        yield {'event': 'tool_result', 'data': {'step_id': step_id, 'tool': 'search_web', 'ok': True, 'duration_ms': dur, 'summary': plan_steps[-1]['summary']}}
        yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}

    # 2. Scoped RAG Search
    rag_chunks = []
    p_lower = (effective_prompt or '').lower()
    if doc_id or any(k in p_lower for k in ('pdf', 'document', 'syllabus', 'manual', 'handout', 'uploaded', 'policy', 'notes')):
        rag_chunks = search_scoped_documents(institution_id, user_id, raw_role, effective_prompt, doc_id=doc_id, top_k=4)
        if rag_chunks:
            tool_calls.append({'tool': 'search_uploaded_documents', 'args': {'query': effective_prompt, 'doc_id': doc_id}, 'result': rag_chunks})
            sources.extend([
                {'type': 'document', 'filename': c.get('filename'), 'page': c.get('page'), 'text': c.get('text')}
                for c in rag_chunks
            ])
            pre_observations.append(f"Document RAG Context:\n{_truncate(rag_chunks)}")

    # 3. Build System Prompt + Live Screen Context
    base_sys = build_six_layer_prompt(
        role=role_key,
        mode=mode,
        user=user_obj,
        inst=inst_obj,
        page_context=page_context,
        compact_memory=compact_memory,
        rag_chunks=rag_chunks,
        catalog_str=catalog_str,
        is_planner=True,
        role_context=role_context_block,
    )
    screen_block = _format_screen_context_block(page_context)
    if screen_block:
        base_sys += f"\n\n## LIVE SCREEN CONTEXT (User's Current View)\n{screen_block}"
    base_sys += (
        "\n\n## EXECUTION RULES (Harness v3)\n"
        "- Prefer native tool calls whenever you need live database facts, analytics, or to create/modify resources.\n"
        "- Chain multiple tool calls when a task requires multiple steps (e.g. read -> create -> configure -> verify).\n"
        "- Never fabricate IDs, metrics, or completed mutations. If no tool is needed, answer directly and concisely."
    )

    messages: list[dict[str, Any]] = [{'role': 'system', 'content': base_sys}]
    if chat_history:
        for m in chat_history[-6:]:
            r = 'user' if m.get('role') == 'user' else 'assistant'
            messages.append({'role': r, 'content': (m.get('content') or m.get('text') or '')[:1400]})

    user_content = effective_prompt
    if matched_cmd:
        user_content += f"\n(Slash command `{matched_cmd.name}` matched -> prioritize `{matched_cmd.target_tool}`)"
    if pre_observations:
        user_content += "\n\nContext & Attachments:\n" + "\n\n".join(pre_observations)
    messages.append({'role': 'user', 'content': user_content})

    gate_feature = 'chat' if role_key in ('student', 'platform_user') else 'agent'
    create_experiment_intent = role_key in ('instructor', 'institution_admin') and _has_experiment_create_intent(
        effective_prompt,
        slash_matched=bool(matched_cmd and matched_cmd.target_tool == 'build_complete_experiment_suite'),
    )

    # Enforce AI policy & quota gate unconditionally BEFORE any greeting/fast-path bypass.
    # Lets AIDisabled (403) / AIQuotaExceeded (429) propagate without persisting a turn.
    enforce_ai_policy_and_quota(
        gate_feature,
        institution_id=institution_id,
        user_id=user_id,
        role=role_key,
    )

    # Fast greeting bypass (policy & quota already verified above)
    is_pure_convo = False
    if mode == 'chat' and not matched_cmd and not doc_id and not web_search_enabled and not attached_text:
        trimmed = p_lower.strip(' ?.!/,')
        if trimmed in ('hi', 'hello', 'hey', 'greetings', 'help', 'what can you do', 'who are you'):
            is_pure_convo = True

    direct_answer = ''
    planner_unavailable = False
    forced_experiment_build = False
    validation_retries = 0
    turn_limit = 5 if mode == 'chat' else max(ENGINE_CONFIG.max_turns, 8)

    # 4. Native Multi-Turn Tool-Calling Loop
    if not is_pure_convo:
        for _turn in range(turn_limit):
            if usage_summary.total_tokens >= ENGINE_CONFIG.max_budget_tokens:
                break

            res = guarded_ai_complete(
                gate_feature,
                institution_id=institution_id,
                user_id=user_id,
                role=role_key,
                messages=messages,
                pool='quality',
                max_tokens=1024,
                temperature=0.1,
                reasoning_effort='low',
                tools=openai_tool_defs if openai_tool_defs else None,
                tool_choice='auto' if openai_tool_defs else None,
            )
            if res is None:
                planner_unavailable = True
                break

            provider_used = res.provider or provider_used
            model_used = res.model or model_used
            usage_summary = usage_summary.add(res.usage.to_dict())

            # Collect tool calls (native first, JSON-in-text fallback second)
            requested_calls: list[tuple[str, str, dict[str, Any]]] = []
            if res.tool_calls:
                for tc in res.tool_calls:
                    requested_calls.append((tc.id, tc.name, tc.arguments))
            elif res.content:
                parsed = _extract_json(res.content)
                if isinstance(parsed, dict) and parsed.get('tool'):
                    tname = str(parsed['tool'])
                    targs = parsed.get('args') if isinstance(parsed.get('args'), dict) else {}
                    requested_calls.append((f'call_{uuid.uuid4().hex[:10]}', tname, targs))
                elif isinstance(parsed, dict) and parsed.get('tool') is None and 'reason' in parsed:
                    # Legacy planner explicitly concluded no more tools
                    break
                else:
                    # Native model answered directly without needing more tools!
                    direct_answer = res.content.strip()
                    break

            if not requested_calls:
                break

            # Record assistant tool-call turn in transcript
            messages.append({
                'role': 'assistant',
                'content': res.content or '',
                'tool_calls': [
                    {
                        'id': cid,
                        'type': 'function',
                        'function': {'name': cname, 'arguments': json.dumps(cargs, default=str)},
                    }
                    for cid, cname, cargs in requested_calls
                ],
            })

            stop_loop = False
            for cid, tool_name, raw_args in requested_calls:
                entry = role_tools.get(tool_name)
                if not entry:
                    messages.append({
                        'role': 'tool',
                        'tool_call_id': cid,
                        'name': tool_name,
                        'content': json.dumps({'error': f"Unknown tool '{tool_name}'. Choose a valid tool from the catalog."}),
                    })
                    continue

                fn = entry[0]
                validated_args, val_err = validate_and_coerce_args(fn, raw_args)
                if val_err and validation_retries < ENGINE_CONFIG.structured_retry_limit:
                    validation_retries += 1
                    messages.append({
                        'role': 'tool',
                        'tool_call_id': cid,
                        'name': tool_name,
                        'content': json.dumps({'error': f'Invalid arguments: {val_err}. Please fix and retry.'}),
                    })
                    continue

                # Guard against misrouting explicit new-experiment builds
                successful_exp_build = any(
                    c.get('tool') == 'build_complete_experiment_suite' and not c.get('error')
                    for c in tool_calls
                )
                if create_experiment_intent and not successful_exp_build and tool_name != 'build_complete_experiment_suite':
                    forced_experiment_build = True
                    stop_loop = True
                    break

                step_id = f'step_{len(plan_steps) + 1}'
                label = humanize_tool_label(tool_name)

                # Confirmation Gate BEFORE executing high-impact/destructive mutations
                if requires_tool_confirmation(tool_name, validated_args, role_key) and tool_name not in CONFIRM_ACTION_NAMES:
                    risk = classify_tool_risk(tool_name, validated_args)
                    pending_action = {
                        'action': tool_name,
                        'title': label,
                        'summary': f"Confirm `{label}` ({risk.replace('_', ' ')} action)",
                        'args': validated_args,
                        'risk_level': risk,
                        'requires_confirmation': True,
                        'run_id': run_id,
                    }
                    plan_steps.append({
                        'id': step_id,
                        'title': label,
                        'tool': tool_name,
                        'status': 'awaiting_confirmation',
                        'summary': 'Waiting for your approval',
                    })
                    yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}
                    yield {'event': 'confirmation_required', 'data': {'run_id': run_id, 'pending_action': pending_action, 'plan_steps': list(plan_steps)}}
                    _emit_ai_event(user_id, 'ai:confirm_action', {'pending_action': pending_action, 'session_id': session_id})
                    stop_loop = True
                    break

                plan_steps.append({'id': step_id, 'title': label, 'tool': tool_name, 'status': 'running'})
                yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}
                yield {'event': 'tool_start', 'data': {'step_id': step_id, 'tool': tool_name, 'label': label, 'args': validated_args}}
                _emit_ai_event(user_id, 'ai:tool_start', {'tool': tool_name, 'args': validated_args, 'session_id': session_id})

                t0 = time.time()
                try:
                    result = fn(**validated_args)
                    dur = int((time.time() - t0) * 1000)
                    call_record = {'tool': tool_name, 'args': validated_args, 'result': result, 'duration_ms': dur}

                    if tool_name in CONFIRM_ACTION_NAMES or (isinstance(result, dict) and result.get('requires_confirmation')):
                        pending_action = result.get('draft') or result
                        if isinstance(pending_action, dict):
                            pending_action.setdefault('run_id', run_id)
                        plan_steps[-1]['status'] = 'awaiting_confirmation'
                        plan_steps[-1]['summary'] = 'Waiting for confirmation'
                        yield {'event': 'confirmation_required', 'data': {'run_id': run_id, 'pending_action': pending_action, 'plan_steps': list(plan_steps)}}
                        _emit_ai_event(user_id, 'ai:confirm_action', {'pending_action': pending_action, 'session_id': session_id})
                        stop_loop = True
                    else:
                        plan_steps[-1]['status'] = 'done'
                        plan_steps[-1]['summary'] = _summarize_tool_result(result)

                    if isinstance(result, dict) and result.get('generated_document'):
                        generated_doc = result.get('generated_document')
                    if tool_name == 'search_uploaded_documents' and isinstance(result, dict):
                        for src in result.get('sources', []):
                            sources.append({'type': 'document', 'filename': src.get('filename'), 'page': src.get('page'), 'text': src.get('text')})
                    elif tool_name == 'search_web' and isinstance(result, dict):
                        for w in result.get('results', []):
                            sources.append({'type': 'web', 'title': w.get('title'), 'url': w.get('url'), 'snippet': w.get('snippet')})

                    yield {
                        'event': 'tool_result',
                        'data': {'step_id': step_id, 'tool': tool_name, 'ok': True, 'duration_ms': dur, 'summary': plan_steps[-1].get('summary', '')},
                    }
                except AgentToolError as exc:
                    dur = int((time.time() - t0) * 1000)
                    call_record = {'tool': tool_name, 'args': validated_args, 'error': str(exc), 'duration_ms': dur}
                    plan_steps[-1]['status'] = 'error'
                    plan_steps[-1]['summary'] = str(exc)[:160]
                    yield {'event': 'tool_result', 'data': {'step_id': step_id, 'tool': tool_name, 'ok': False, 'duration_ms': dur, 'error': str(exc)}}
                except Exception as exc:
                    dur = int((time.time() - t0) * 1000)
                    log.warning('[harness_v3.tool] %s failed: %s', tool_name, exc)
                    call_record = {'tool': tool_name, 'args': validated_args, 'error': f'Tool error: {exc}', 'duration_ms': dur}
                    plan_steps[-1]['status'] = 'error'
                    plan_steps[-1]['summary'] = f'Error: {str(exc)[:140]}'
                    yield {'event': 'tool_result', 'data': {'step_id': step_id, 'tool': tool_name, 'ok': False, 'duration_ms': dur, 'error': str(exc)}}

                _emit_ai_event(user_id, 'ai:tool_result', {'tool': tool_name, 'session_id': session_id})
                yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}
                tool_calls.append(call_record)

                messages.append({
                    'role': 'tool',
                    'tool_call_id': cid,
                    'name': tool_name,
                    'content': _truncate(call_record.get('result') if 'result' in call_record else {'error': call_record.get('error')}),
                })

                if stop_loop:
                    break

            if stop_loop or pending_action:
                break

    # 4b. Forced experiment build safety path
    if forced_experiment_build:
        build_entry = role_tools.get('build_complete_experiment_suite')
        if build_entry:
            build_args = _extract_experiment_build_args(effective_prompt)
            step_id = f'step_{len(plan_steps) + 1}'
            plan_steps.append({'id': step_id, 'title': 'Build Complete Experiment Suite', 'tool': 'build_complete_experiment_suite', 'status': 'running'})
            yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}
            yield {'event': 'tool_start', 'data': {'step_id': step_id, 'tool': 'build_complete_experiment_suite', 'label': 'Build Complete Experiment Suite', 'args': build_args}}
            t0 = time.time()
            try:
                build_result = build_entry[0](**build_args)
                dur = int((time.time() - t0) * 1000)
                call_record = {'tool': 'build_complete_experiment_suite', 'args': build_args, 'result': build_result, 'duration_ms': dur}
                plan_steps[-1]['status'] = 'done'
                plan_steps[-1]['summary'] = _summarize_tool_result(build_result)
                yield {'event': 'tool_result', 'data': {'step_id': step_id, 'tool': 'build_complete_experiment_suite', 'ok': True, 'duration_ms': dur, 'summary': plan_steps[-1]['summary']}}
            except Exception as exc:
                dur = int((time.time() - t0) * 1000)
                call_record = {'tool': 'build_complete_experiment_suite', 'args': build_args, 'error': str(exc), 'duration_ms': dur}
                plan_steps[-1]['status'] = 'error'
                plan_steps[-1]['summary'] = str(exc)[:160]
                yield {'event': 'tool_result', 'data': {'step_id': step_id, 'tool': 'build_complete_experiment_suite', 'ok': False, 'duration_ms': dur, 'error': str(exc)}}
            tool_calls.append(call_record)
            yield {'event': 'plan_update', 'data': {'run_id': run_id, 'plan_steps': list(plan_steps)}}

    # 5. Synthesis (Streamed token-by-token when possible)
    answer = ''
    emitted_tokens = False
    if pending_action and not direct_answer:
        title = pending_action.get('title') or humanize_tool_label(pending_action.get('action', 'action'))
        answer = f"I've prepared **{title}** for your review. Please confirm or adjust the details below to continue."
        if role_key not in ('student', 'platform_user'):
            yield {'event': 'token', 'data': {'delta': answer}}
            emitted_tokens = True
    elif direct_answer and not tool_calls:
        answer = direct_answer
        if role_key not in ('student', 'platform_user'):
            yield {'event': 'token', 'data': {'delta': answer}}
            emitted_tokens = True
    elif planner_unavailable and not tool_calls:
        answer = "I couldn't reach a configured AI provider right now, so no tools or database actions were run. Please verify your Platform Admin AI provider settings or try again later."
        if role_key not in ('student', 'platform_user'):
            yield {'event': 'token', 'data': {'delta': answer}}
            emitted_tokens = True
    else:
        obs_summary = '\n\n'.join(
            f"Tool '{c['tool']}' -> " + _truncate(c.get('result') if 'result' in c else {'error': c.get('error')})
            for c in tool_calls
        )
        if pre_observations and not obs_summary:
            obs_summary = '\n\n'.join(pre_observations)

        answer_sys = build_six_layer_prompt(
            role=role_key,
            mode=mode,
            user=user_obj,
            inst=inst_obj,
            page_context=page_context,
            compact_memory=compact_memory,
            rag_chunks=rag_chunks,
            is_planner=False,
            role_context=role_context_block,
        )
        if screen_block:
            answer_sys += f"\n\n## LIVE SCREEN CONTEXT\n{screen_block}"

        synth_msgs = [
            {'role': 'system', 'content': answer_sys},
            {
                'role': 'user',
                'content': (
                    f"User Prompt: {prompt}\n\n"
                    f"Executed Tools & Database Results:\n{obs_summary or '(No database tools invoked)'}"
                ),
            },
        ]

        # For students, buffer before emitting so Socratic guardrail filters BEFORE tokens reach UI
        buffer_for_socratic = role_key in ('student', 'platform_user')
        spec, smodel, chunk_iter = guarded_ai_stream(
            gate_feature,
            institution_id=institution_id,
            user_id=user_id,
            role=role_key,
            messages=synth_msgs,
            pool='quality',
            max_tokens=1800,
            temperature=0.25,
            skip_policy_check=True,
        )
        if chunk_iter is not None:
            provider_used = (spec.provider_type if spec else provider_used)
            model_used = smodel or model_used
            parts: list[str] = []
            try:
                for chunk in chunk_iter:
                    if chunk.type == 'text' and chunk.text:
                        parts.append(chunk.text)
                        if not buffer_for_socratic:
                            yield {'event': 'token', 'data': {'delta': chunk.text}}
                    elif chunk.type == 'done' and chunk.usage:
                        usage_summary = usage_summary.add(chunk.usage.to_dict())
            except Exception as exc:
                log.warning('[harness_v3] synthesis stream error: %s', exc)
            answer = ''.join(parts).strip()

        if not answer:
            # Deterministic honest fallback from tool results
            msgs = []
            for c in tool_calls:
                r = c.get('result')
                if isinstance(r, dict) and r.get('message'):
                    msgs.append(f"- **{humanize_tool_label(c['tool'])}**: {r['message']}")
            if msgs:
                answer = "### Execution Summary\n\n" + "\n".join(msgs)
            else:
                answer = "I couldn't reach a configured AI provider right now. Please check the Platform Admin AI Provider settings and try again."
            if not buffer_for_socratic:
                yield {'event': 'token', 'data': {'delta': answer}}

    # 6. Socratic Guardrail for students / platform learners
    socratic_filtered = False
    if role_key in ('student', 'platform_user'):
        answer, socratic_filtered = enforce_socratic_guardrail(answer, role_key)
        if not emitted_tokens:
            yield {'event': 'token', 'data': {'delta': answer}}
            emitted_tokens = True

    # Strip hallucinated confirmation language when no pending_action exists
    if not pending_action and answer:
        answer = re.sub(
            r'\*?\*?Please click\s+"?Confirm\s*&\s*Apply"?.*?(?:\.|\n|$)',
            '',
            answer,
            flags=re.IGNORECASE,
        ).strip()

    status = 'awaiting_confirmation' if pending_action else ('failed' if planner_unavailable and not tool_calls else 'completed')
    latency_ms = int((time.time() - t_start) * 1000)

    resume_state = None
    if pending_action:
        resume_state = {
            'prompt': prompt,
            'mode': mode,
            'role': role_key,
            'page_context': page_context or {},
            'plan_steps': plan_steps,
            'tool_calls_so_far': tool_calls,
            'pending_action': pending_action,
        }

    done_payload = {
        'run_id': run_id,
        'answer': answer,
        'tool_calls': tool_calls,
        'plan_steps': plan_steps,
        'pending_action': pending_action,
        'resume_state': resume_state,
        'generated_doc': generated_doc,
        'socratic_filtered': socratic_filtered,
        'sources': sources,
        'total_tokens': usage_summary.total_tokens,
        'provider_used': provider_used,
        'model_used': model_used,
        'latency_ms': latency_ms,
        'status': status,
    }
    _emit_ai_event(user_id, 'ai:done', {'session_id': session_id, 'run_id': run_id, 'status': status})
    yield {'event': 'done', 'data': done_payload}


def run_harness_turn_v3(**kwargs) -> dict[str, Any]:
    """Synchronous wrapper returning the final `done` payload from `stream_harness_turn`."""
    final_payload: dict[str, Any] = {}
    for evt in stream_harness_turn(**kwargs):
        if evt.get('event') == 'done':
            final_payload = evt.get('data') or {}
    return final_payload
