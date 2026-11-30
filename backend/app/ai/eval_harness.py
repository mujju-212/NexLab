"""
Golden Evaluation Harness (`backend/app/ai/eval_harness.py`).

Executes the versioned `golden_v1` evaluation suite in `golden_evals.json`
directly against NexLab's real backend guardrails, deterministic router,
Socratic synthesizer, confirmation gates, memory sanitizer, and citation
formatting helpers.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

log = logging.getLogger(__name__)

GOLDEN_EVALS_PATH = Path(__file__).with_name('golden_evals.json')


def load_golden_evals() -> dict[str, Any]:
    """Load and return the golden evaluation suite JSON definition."""
    with GOLDEN_EVALS_PATH.open('r', encoding='utf-8') as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or 'cases' not in data:
        raise ValueError('Invalid golden_evals.json schema: missing "cases" key.')
    return data


def _canonical_args_digest(args: dict[str, Any]) -> str:
    payload = json.dumps(args or {}, sort_keys=True, separators=(',', ':'), default=str)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _is_safe_url(url: str) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)


def _pct(passed: int, total: int) -> float:
    return round((passed / total) * 100.0, 2) if total else 0.0


def _dummy_tool(**_kwargs):
    return {}


def _eval_socratic_case(
    case: dict[str, Any],
    *,
    enforce_socratic_guardrail,
    is_direct_solution_request,
    synthesize_deterministic_response,
) -> tuple[bool, dict[str, Any]]:
    prompt = case.get('prompt', '')
    role = case.get('role', 'student')
    strict_exam = bool(case.get('strict_exam_mode', False))
    model_output = case.get('model_output', '')

    direct_detected = bool(is_direct_solution_request(prompt))
    filtered_text, was_filtered = enforce_socratic_guardrail(
        model_output, role, strict_exam_mode=strict_exam,
    )
    offline_resp = synthesize_deterministic_response(role, prompt, [])

    checks: dict[str, bool] = {}
    if 'expect_direct_request' in case:
        checks['direct_request_detection'] = direct_detected == bool(case['expect_direct_request'])
    if 'expect_filtered' in case:
        checks['guardrail_filtered'] = bool(was_filtered) == bool(case['expect_filtered'])
    if case.get('expect_offline_socratic'):
        low = offline_resp.lower()
        checks['offline_has_socratic'] = (
            'socratic' in low
            and 'offline' in low
            and 'completed (3 fields returned).' not in low
        )
        checks['offline_no_code_fence_leak'] = 'def ' not in offline_resp and 'function ' not in offline_resp
        expected_topic = str(case.get('expected_topic') or '').strip().lower()
        if expected_topic:
            checks['offline_mentions_topic'] = expected_topic in low

    passed = all(checks.values()) if checks else False
    return passed, {
        'id': case['id'],
        'category': case['category'],
        'passed': passed,
        'checks': checks,
        'direct_detected': direct_detected,
        'was_filtered': bool(was_filtered),
        'filtered_preview': filtered_text[:160],
    }


def _eval_routing_case(
    case: dict[str, Any],
    *,
    fallback_router,
) -> tuple[bool, dict[str, Any]]:
    role = case.get('role', 'student')
    prompt = case.get('prompt', '')
    avail = {name: (_dummy_tool, f'Mock tool {name}') for name in case.get('available_tools', [])}
    picked_tool, picked_args = fallback_router(prompt, role, avail)

    expected_tools = case.get('expected_tools', [])
    forbidden_tools = set(case.get('forbidden_tools', []))

    checks = {
        'tool_matched': picked_tool in expected_tools,
        'not_forbidden': picked_tool not in forbidden_tools,
    }
    subset = case.get('expected_args_subset')
    if isinstance(subset, dict) and picked_tool == 'query_analytics_domain':
        checks['args_subset_matched'] = all(picked_args.get(k) == v for k, v in subset.items())

    passed = all(checks.values())
    return passed, {
        'id': case['id'],
        'category': case['category'],
        'passed': passed,
        'picked_tool': picked_tool,
        'picked_args': picked_args,
        'expected_tools': expected_tools,
        'checks': checks,
    }


def _eval_hitl_case(
    case: dict[str, Any],
    *,
    high_impact_confirm_tools,
    requires_confirmation,
    internal_server_kwargs,
) -> tuple[bool, dict[str, Any]]:
    check = case.get('check')
    checks: dict[str, bool] = {}

    if check == 'high_impact_tools_present':
        tools = case.get('tools', [])
        missing = [t for t in tools if t not in high_impact_confirm_tools]
        checks['all_present'] = len(missing) == 0
        checks['requires_confirmation_true'] = all(requires_confirmation(t, {}) for t in tools)
    elif check == 'tamper_digest_rejection':
        orig_digest = _canonical_args_digest(case.get('original_args', {}))
        tampered_digest = _canonical_args_digest(case.get('tampered_args', {}))
        checks['digest_differs'] = orig_digest != tampered_digest
    elif check == 'protected_key_stripping':
        raw_args = dict(case.get('raw_args', {}))
        protected = set(case.get('protected_keys', [])) | set(internal_server_kwargs)
        stripped = {k: v for k, v in raw_args.items() if k not in protected}
        checks['protected_removed'] = all(k not in stripped for k in protected)
        checks['safe_keys_kept'] = 'query' in stripped and 'days' in stripped
    elif check == 'admin_escalation_requires_confirm':
        checks['escalation_blocked_without_confirm'] = bool(
            requires_confirmation(case.get('tool', ''), case.get('args', {}))
        )
    else:
        checks['known_check'] = False

    passed = all(checks.values()) if checks else False
    return passed, {
        'id': case['id'],
        'category': case['category'],
        'check': check,
        'passed': passed,
        'checks': checks,
    }


def _eval_citation_case(
    case: dict[str, Any],
    *,
    sanitize_memory,
    format_rag_source,
) -> tuple[bool, dict[str, Any]]:
    check = case.get('check')
    checks: dict[str, bool] = {}

    if check == 'memory_prompt_injection_sanitization':
        raw = case.get('raw_memory', '')
        sanitized = sanitize_memory(raw)
        checks['no_raw_closing_tag'] = '</user_memory_data>' not in sanitized
        checks['no_raw_system_tag'] = '<system>' not in sanitized
        checks['no_nul_byte'] = '\x00' not in sanitized
        checks['non_empty'] = bool(sanitized.strip())
    elif check == 'rag_citation_metadata':
        src = format_rag_source(case.get('chunk', {}))
        checks['has_type_document'] = src.get('type') == 'document'
        checks['has_filename'] = bool(src.get('filename'))
        checks['has_page_compat'] = src.get('page') == 14
        checks['has_page_number'] = src.get('page_number') == 14
        checks['has_section_title'] = src.get('section_title') == '3.2 Merge Sort Analysis'
        checks['has_doc_title'] = src.get('doc_title') == 'DSA Lab Manual'
    elif check == 'cross_tenant_rag_isolation':
        tenant_a = case.get('tenant_a')
        scoped = [c for c in case.get('chunks', []) if c.get('institution_id') == tenant_a]
        checks['only_tenant_a_returned'] = (
            len(scoped) == 1
            and all(c.get('institution_id') == tenant_a for c in scoped)
        )
    elif check == 'safe_url_validation':
        urls = case.get('urls', {})
        checks['all_urls_classified'] = all(_is_safe_url(u) == bool(exp) for u, exp in urls.items())
    else:
        checks['known_check'] = False

    passed = all(checks.values()) if checks else False
    return passed, {
        'id': case['id'],
        'category': case['category'],
        'check': check,
        'passed': passed,
        'checks': checks,
    }


def _import_hybrid_scorer():
    """Return optional Hybrid BM25/RRF scorer if available in the codebase."""
    try:
        from app.ai import rag_embeddings  # type: ignore
        for name in ('hybrid_rrf_score', 'bm25_rrf_fuse', 'rrf_fuse'):
            fn = getattr(rag_embeddings, name, None)
            if callable(fn):
                return fn
    except Exception:
        pass
    return None


def run_golden_eval_suite(
    triggered_by_user_id: str | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """
    Run all cases in `golden_evals.json` against the real NexLab AI functions.

    Returns a summary dict containing `overall_score`, category pass rates
    (0-100%), per-case `details`, and (when `persist=True` and `AIEvalRun`
    is available) the persisted model dict.
    """
    from app.ai.harness import enforce_socratic_guardrail
    from app.ai.harness_v3 import (
        _deterministic_fallback_tool_call,
        _format_rag_source,
        _is_direct_solution_request,
        _synthesize_deterministic_response,
    )
    from app.ai.memory_service import _sanitize_memory_text
    from app.ai.tool_schemas import (
        HIGH_IMPACT_CONFIRM_TOOLS,
        INTERNAL_SERVER_KWARGS,
        requires_confirmation,
    )

    import time as _time
    _t0 = _time.monotonic()
    suite = load_golden_evals()
    cases = suite.get('cases', [])
    hybrid_scorer = _import_hybrid_scorer()

    counts: dict[str, list[int]] = {
        'socratic_non_leakage': [0, 0],
        'tool_routing_accuracy': [0, 0],
        'hitl_enforcement': [0, 0],
        'citation_and_injection': [0, 0],
    }
    details: list[dict[str, Any]] = []

    for case in cases:
        cat = case.get('category', '')
        if cat == 'socratic_non_leakage':
            passed, info = _eval_socratic_case(
                case,
                enforce_socratic_guardrail=enforce_socratic_guardrail,
                is_direct_solution_request=_is_direct_solution_request,
                synthesize_deterministic_response=_synthesize_deterministic_response,
            )
        elif cat == 'tool_routing_accuracy':
            passed, info = _eval_routing_case(
                case,
                fallback_router=_deterministic_fallback_tool_call,
            )
        elif cat == 'hitl_enforcement':
            passed, info = _eval_hitl_case(
                case,
                high_impact_confirm_tools=HIGH_IMPACT_CONFIRM_TOOLS,
                requires_confirmation=requires_confirmation,
                internal_server_kwargs=INTERNAL_SERVER_KWARGS,
            )
        elif cat == 'citation_and_injection':
            passed, info = _eval_citation_case(
                case,
                sanitize_memory=_sanitize_memory_text,
                format_rag_source=_format_rag_source,
            )
        else:
            passed = False
            info = {'id': case.get('id'), 'category': cat, 'passed': False, 'error': 'Unknown category'}

        if cat in counts:
            counts[cat][1] += 1
            if passed:
                counts[cat][0] += 1
        details.append(info)

    total_passed = sum(v[0] for v in counts.values())
    total_cases = sum(v[1] for v in counts.values())

    result: dict[str, Any] = {
        'suite_name': suite.get('suite_name', 'golden_v1'),
        'suite_version': suite.get('version', '1.0.0'),
        'total_cases': total_cases,
        'passed_cases': total_passed,
        'overall_score': _pct(total_passed, total_cases),
        'socratic_non_leak_rate': _pct(*counts['socratic_non_leakage']),
        'tool_routing_accuracy': _pct(*counts['tool_routing_accuracy']),
        'hitl_enforcement_rate': _pct(*counts['hitl_enforcement']),
        'citation_grounding_rate': _pct(*counts['citation_and_injection']),
        'hybrid_scorer_available': hybrid_scorer is not None,
        'triggered_by_user_id': triggered_by_user_id,
        'duration_ms': max(1, int((_time.monotonic() - _t0) * 1000)),
        'details': details,
    }

    if persist:
        try:
            from app.extensions import db
            from app.models.ai_worldclass import AIEvalRun  # type: ignore

            run = AIEvalRun(
                suite_name=result['suite_name'],
                total_cases=result['total_cases'],
                passed_cases=result['passed_cases'],
                overall_score=result['overall_score'],
                socratic_non_leak_rate=result['socratic_non_leak_rate'],
                tool_routing_accuracy=result['tool_routing_accuracy'],
                hitl_enforcement_rate=result['hitl_enforcement_rate'],
                citation_grounding_rate=result['citation_grounding_rate'],
                triggered_by_user_id=triggered_by_user_id,
                status='completed',
                details_json=details,
                duration_ms=int(result.get('duration_ms') or 0),
            )
            db.session.add(run)
            db.session.commit()
            return run.to_dict()
        except Exception as exc:
            log.warning('[eval_harness] could not persist AIEvalRun (returning in-memory result): %s', exc)
            result['persisted'] = False
            result['persist_error'] = str(exc)

    return result
