"""
Native Tool Schema Generator, Argument Validator, Domain Router, and Risk Classifier
for NexLab's Claude-Code-Grade AI Harness v3.

Automatically derives OpenAI/Anthropic/Gemini JSON-Schema definitions from any
registered Python tool function, validates & coerces arguments before execution
(enabling bounded LLM self-correction), routes tools dynamically by active screen
and prompt domain, and classifies high-impact/destructive mutations for confirmation gating.
"""
from __future__ import annotations

import inspect
import re
from typing import Any, Callable, get_type_hints

# Tools that MUST pause for explicit user confirmation before mutating state
HIGH_IMPACT_CONFIRM_TOOLS = frozenset({
    'propose_force_logout_users',
    'reschedule_or_cancel_session',
    'admin_manage_tenant_lifecycle',
    'autonomous_bulk_autograde',
    'end_live_session',
    'delete_experiment',
    'delete_academic_entity',
    'archive_academic_entity',
    'remove_student_from_section',
    'delete_announcement',
    'delete_session',
})

DESTRUCTIVE_PREFIXES = (
    'delete_',
    'destroy_',
    'force_logout',
    'suspend_',
    'terminate_',
    'revoke_',
    'purge_',
)

# Domain classification keywords for smart tool routing (eliminates 18-tool blind truncation)
DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    'analytics': ('analytic', 'kpi', 'metric', 'risk', 'attendance', 'performance', 'trend', 'report', 'benchmark', 'mastery', 'plagiarism', 'integrity', 'score', 'grade', 'rank', 'dashboard', 'insight', 'summary', 'export'),
    'academics': ('department', 'year', 'batch', 'section', 'subject', 'course', 'enroll', 'roster', 'campus', 'setup', 'academic', 'curriculum', 'assign', 'instructor'),
    'sessions': ('session', 'schedule', 'timetable', 'recurring', 'lab', 'live', 'conductor', 'reschedule', 'cancel', 'broadcast', 'timer', 'checkpoint'),
    'experiments': ('experiment', 'studio', 'module', 'content', 'markdown', 'simulation', 'html', 'test case', 'testcase', 'dependency', 'package', 'rubric', 'quiz', 'viva', 'notes', 'starter'),
    'exams': ('exam', 'test', 'mcq', 'proctor', 'timed', 'assessment', 'question bank'),
    'grading': ('grade', 'autograde', 'submission', 'evaluate', 'feedback', 'viva', 'plagiarism', 'mark'),
    'approvals': ('approval', 'approve', 'reject', 'pending', 'request', 'change request', 'review'),
    'environments': ('environment', 'docker', 'runtime', 'package', 'image', 'cpu', 'memory', 'sandbox', 'compiler', 'limit'),
    'billing': ('billing', 'invoice', 'plan', 'subscription', 'quota', 'token', 'usage', 'cost', 'upgrade', 'limit'),
    'users': ('user', 'student', 'instructor', 'admin', 'account', 'onboard', 'password', 'logout', 'announcement', 'notify', 'policy', 'governance', 'security'),
    'student_tutor': ('hint', 'explain', 'debug', 'error', 'code', 'bug', 'help', 'practice', 'problem', 'study', 'flashcard', 'collection', 'playground', 'socratic', 'concept'),
}

ROUTE_TO_DOMAINS: dict[str, tuple[str, ...]] = {
    '/instructor/experiments': ('experiments', 'grading', 'sessions'),
    '/instructor/exams': ('exams', 'grading', 'experiments'),
    '/instructor/sessions': ('sessions', 'academics', 'experiments'),
    '/instructor/grading': ('grading', 'analytics', 'experiments'),
    '/instructor/management': ('users', 'academics', 'analytics', 'sessions'),
    '/instructor/analytics': ('analytics', 'grading', 'users'),
    '/instructor/announcements': ('users', 'sessions'),
    '/instructor/live': ('sessions', 'grading', 'experiments'),
    '/institution/dashboard': ('analytics', 'academics', 'users', 'billing'),
    '/institution/academic': ('academics', 'users', 'sessions'),
    '/institution/users': ('users', 'academics', 'approvals'),
    '/institution/sessions': ('sessions', 'academics'),
    '/institution/analytics': ('analytics', 'grading', 'users'),
    '/institution/billing': ('billing', 'analytics'),
    '/institution/environments': ('environments', 'approvals'),
    '/institution/announcements': ('users', 'sessions'),
    '/institution/ai-usage': ('billing', 'analytics', 'users'),
    '/admin/': ('users', 'billing', 'analytics', 'approvals', 'environments'),
    '/student/live-lab': ('student_tutor', 'experiments', 'sessions'),
    '/student/pre-lab': ('student_tutor', 'experiments'),
    '/practice': ('student_tutor',),
}


def classify_tool_risk(tool_name: str, args: dict[str, Any] | None = None) -> str:
    """Return 'read' | 'write_low' | 'write_high' | 'destructive'."""
    low = (tool_name or '').lower()
    if any(low.startswith(p) for p in DESTRUCTIVE_PREFIXES):
        return 'destructive'
    if low in HIGH_IMPACT_CONFIRM_TOOLS:
        # Bulk autograde with publish_immediately=False is safer, True is write_high
        if low == 'autonomous_bulk_autograde' and isinstance(args, dict) and args.get('publish_immediately') is False:
            return 'write_low'
        return 'write_high'
    if low == 'autonomous_onboard_users' and isinstance(args, dict):
        # Creating institution_admin accounts is high impact
        users = args.get('users') or []
        role_arg = str(args.get('role') or '').lower()
        if role_arg in ('institution_admin', 'admin', 'platform_admin') or any(
            isinstance(u, dict) and str(u.get('role') or '').lower() in ('institution_admin', 'admin', 'platform_admin')
            for u in (users if isinstance(users, list) else [])
        ):
            return 'write_high'
    if any(low.startswith(p) for p in ('get_', 'list_', 'query_', 'search_', 'analyze_', 'student_get_', 'student_analyze_', 'check_', 'inspect_')):
        return 'read'
    return 'write_low'


def requires_tool_confirmation(tool_name: str, args: dict[str, Any] | None = None, role_key: str = '') -> bool:
    risk = classify_tool_risk(tool_name, args)
    return risk in ('write_high', 'destructive')


def _py_type_to_json_type(ann: Any) -> dict[str, Any]:
    if ann is inspect.Parameter.empty or ann is Any:
        return {'type': 'string'}
    origin = getattr(ann, '__origin__', None)
    if origin is list:
        return {'type': 'array', 'items': {'type': 'string'}}
    if origin is dict:
        return {'type': 'object'}
    if ann is bool:
        return {'type': 'boolean'}
    if ann is int:
        return {'type': 'integer'}
    if ann is float:
        return {'type': 'number'}
    if ann is str:
        return {'type': 'string'}
    ann_str = str(ann).lower()
    if 'bool' in ann_str:
        return {'type': 'boolean'}
    if 'int' in ann_str:
        return {'type': 'integer'}
    if 'float' in ann_str:
        return {'type': 'number'}
    if 'list' in ann_str:
        return {'type': 'array', 'items': {'type': 'string'}}
    if 'dict' in ann_str:
        return {'type': 'object'}
    return {'type': 'string'}


def build_openai_tool_schema(tool_name: str, fn: Callable, description: str) -> dict[str, Any]:
    """Derive a clean OpenAI-format function tool definition from a Python callable."""
    properties: dict[str, Any] = {}
    required: list[str] = []

    try:
        sig = inspect.signature(fn)
        try:
            hints = get_type_hints(fn)
        except Exception:
            hints = {}
        for pname, param in sig.parameters.items():
            if pname in ('self', 'cls', 'institution_id', 'user_id', 'role'):
                continue
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            ann = hints.get(pname, param.annotation)
            prop = _py_type_to_json_type(ann)
            if param.default is not inspect.Parameter.empty and param.default is not None:
                if isinstance(param.default, (str, int, float, bool)):
                    prop['default'] = param.default
            elif param.default is inspect.Parameter.empty:
                required.append(pname)
            properties[pname] = prop
    except Exception:
        pass

    schema: dict[str, Any] = {
        'type': 'object',
        'properties': properties,
    }
    if required:
        schema['required'] = required

    return {
        'type': 'function',
        'function': {
            'name': tool_name,
            'description': (description or tool_name)[:480],
            'parameters': schema,
        },
    }


def validate_and_coerce_args(fn: Callable, raw_args: dict[str, Any] | None) -> tuple[dict[str, Any], str | None]:
    """
    Validate incoming LLM tool arguments against the Python function signature.
    - Strips unknown kwargs if function does not accept **kwargs (or reports error if required missing)
    - Coerces basic scalar types (e.g. "10" -> 10 for int, "true" -> True for bool)
    - Strips internal identity kwargs (`institution_id`, `user_id`, `role`) so LLM can NEVER spoof tenant/user!
    Returns (cleaned_args, error_message_or_None).
    """
    args = dict(raw_args) if isinstance(raw_args, dict) else {}
    # Security: never allow LLM-supplied tenant/user spoofing
    for forbidden in ('institution_id', 'user_id', 'actor_id'):
        args.pop(forbidden, None)

    try:
        sig = inspect.signature(fn)
    except Exception:
        return args, None

    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    try:
        hints = get_type_hints(fn)
    except Exception:
        hints = {}

    cleaned: dict[str, Any] = {}
    missing_required: list[str] = []

    for pname, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        if pname in args:
            val = args[pname]
            ann = hints.get(pname, param.annotation)
            if val is not None:
                if ann is int and isinstance(val, str) and re.fullmatch(r'-?\d+', val.strip()):
                    val = int(val.strip())
                elif ann is float and isinstance(val, str):
                    try:
                        val = float(val.strip())
                    except ValueError:
                        pass
                elif ann is bool and isinstance(val, str):
                    if val.strip().lower() in ('true', '1', 'yes'):
                        val = True
                    elif val.strip().lower() in ('false', '0', 'no'):
                        val = False
            cleaned[pname] = val
        elif param.default is inspect.Parameter.empty and pname not in ('institution_id', 'user_id', 'role'):
            missing_required.append(pname)

    if has_var_kw:
        for k, v in args.items():
            if k not in cleaned:
                cleaned[k] = v

    if missing_required:
        return cleaned, f"Missing required parameter(s): {', '.join(missing_required)}"

    return cleaned, None


def infer_active_domains(prompt: str, page_context: dict[str, Any] | None = None) -> set[str]:
    """Determine which functional domains are relevant from prompt + current UI route."""
    domains: set[str] = set()
    route = str((page_context or {}).get('route') or '').lower()
    for prefix, doms in ROUTE_TO_DOMAINS.items():
        if route.startswith(prefix):
            domains.update(doms)

    p_low = (prompt or '').lower()
    for dom, kws in DOMAIN_KEYWORDS.items():
        if any(kw in p_low for kw in kws):
            domains.add(dom)
    return domains


def select_tools_for_turn(
    role_tools: dict[str, tuple],
    role_key: str,
    mode: str,
    prompt: str,
    page_context: dict[str, Any] | None = None,
    max_tools: int = 32,
) -> dict[str, tuple]:
    """
    Dynamically score and select tools for the current turn without blind 18-tool
    truncation. Institution Admins and Instructors get up to 32 relevant tools
    ranked by active screen route + prompt domain + token overlap.
    """
    if len(role_tools) <= max_tools:
        return dict(role_tools)

    active_domains = infer_active_domains(prompt, page_context)
    p_tokens = set(re.findall(r'[a-z0-9_]{3,}', (prompt or '').lower()))
    scored: list[tuple[int, str, tuple]] = []

    for name, entry in role_tools.items():
        desc = str(entry[1] if len(entry) > 1 else '')
        hay = f'{name} {desc}'.lower()
        score = 1
        # Token overlap with prompt
        for tok in p_tokens:
            if tok in hay:
                score += 4
        # Domain match boost
        for dom in active_domains:
            kws = DOMAIN_KEYWORDS.get(dom, ())
            if any(kw in hay for kw in kws):
                score += 6
        # Agent mode boosts autonomous builders/mutations
        if mode == 'agent' and any(k in name for k in ('autonomous_', 'build_', 'create_', 'manage_', 'update_', 'delete_', 'approve_', 'schedule_')):
            score += 3
        scored.append((score, name, entry))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return {name: entry for _, name, entry in scored[:max_tools]}


def humanize_tool_label(tool_name: str) -> str:
    """Readable step label for the live sidebar tool timeline."""
    clean = re.sub(r'^(autonomous_|instructor_|student_|admin_|tool_)', '', tool_name or '')
    return clean.replace('_', ' ').strip().title() or tool_name
