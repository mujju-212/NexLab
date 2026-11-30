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
import types
from typing import Any, Callable, Literal, Union, get_args, get_origin, get_type_hints

# Internal server-injected kwargs that MUST NEVER be exposed to or spoofed by the LLM
INTERNAL_SERVER_KWARGS = frozenset({
    'self',
    'cls',
    'institution_id',
    'user_id',
    'actor_id',
    'actor_user_id',
    'role',
})

# Tools that MUST pause for explicit user confirmation before mutating state
HIGH_IMPACT_CONFIRM_TOOLS = frozenset({
    # Platform Admin
    'autonomous_update_tenant_or_platform_config',
    'platform_admin_safe_tenant_lifecycle',
    'platform_admin_targeted_announcement',
    'autonomous_onboard_institution',
    'autonomous_create_platform_course_or_contest',
    # Institution Admin
    'institution_bulk_import_users_confirmed',
    'institution_rollback_bulk_import',
    'admin_propose_force_logout_users',
    'admin_manage_ai_governance',
    'manage_ai_governance',
    'admin_unenroll_student_from_section',
    'unenroll_student_from_section',
    'autonomous_delete_or_archive',
    'autonomous_broadcast_announcement',
    'autonomous_campus_setup',
    'autonomous_assign_and_enroll',
    # Instructor
    'instructor_post_class_announcement',
    'post_class_announcement',
    'autonomous_grant_extension_or_intervention',
    'autonomous_bulk_autograde',
})

# Tools that require confirmation only when invoked with specific high-impact actions
ACTION_LEVEL_CONFIRM_TRIGGERS: dict[str, frozenset[str]] = {
    'manage_academic_entity_crud': frozenset({'delete', 'archive'}),
    'admin_manage_academic_entity_crud': frozenset({'delete', 'archive'}),
    'control_live_session': frozenset({'end', 'end_session', 'cancel', 'terminate'}),
    'instructor_control_live_session': frozenset({'end', 'end_session', 'cancel', 'terminate'}),
    'end_session': frozenset({'end', 'end_session', 'cancel', 'terminate'}),
    'manage_class_roster': frozenset({'remove', 'drop'}),
    'instructor_manage_class_roster': frozenset({'remove', 'drop'}),
    'manage_test_cases': frozenset({'delete'}),
    'instructor_manage_test_cases': frozenset({'delete'}),
    'autonomous_manage_user_and_governance': frozenset({
        'deactivate', 'delete', 'bulk_deactivate', 'force_logout',
        'suspend', 'reset_password', 'change_role', 'update_role',
    }),
    'platform_admin_billing_and_subscriptions': frozenset({'approve_upgrade', 'reject_upgrade'}),
    'platform_admin_manage_docker_envs': frozenset({'approve', 'reject'}),
    'platform_admin_manage_incidents': frozenset({'resolve', 'create_ticket'}),
    'platform_admin_manage_support_desk': frozenset({'resolve', 'escalate'}),
    'platform_admin_manage_courses_and_problems': frozenset({'update_course'}),
    'institution_manage_docker_env_requests': frozenset({'submit', 'create', 'request'}),
    'autonomous_schedule_sessions': frozenset({'cancel', 'delete', 'reschedule'}),
    'autonomous_live_session_conductor': frozenset({'end', 'terminate', 'broadcast'}),
    'instructor_grade_submission': frozenset({'override', 'reset', 'sync'}),
    'grade_submission': frozenset({'override', 'reset', 'sync'}),
    'instructor_review_student_submission': frozenset({'override', 'finalize'}),
}

DESTRUCTIVE_PREFIXES = (
    'delete_',
    'destroy_',
    'force_logout',
    'suspend_',
    'terminate_',
    'revoke_',
    'purge_',
    'rollback_',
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
    'users': ('user', 'student', 'instructor', 'admin', 'account', 'onboard', 'password', 'logout', 'announcement', 'notify', 'policy', 'governance', 'security', 'csv', 'xlsx', 'excel', 'spreadsheet', 'import'),
    'student_tutor': ('hint', 'explain', 'debug', 'error', 'code', 'bug', 'help', 'practice', 'problem', 'study', 'flashcard', 'collection', 'playground', 'socratic', 'concept', 'quiz', 'behavior', 'speed', 'tease'),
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


def requires_confirmation(tool_name: str, args: dict[str, Any] | None = None) -> bool:
    """Return True if tool_name (with optional args) requires explicit user approval."""
    low = (tool_name or '').lower().strip()
    if not low:
        return False
    if low in HIGH_IMPACT_CONFIRM_TOOLS:
        return True
    if any(low.startswith(p) for p in DESTRUCTIVE_PREFIXES):
        return True
    triggers = ACTION_LEVEL_CONFIRM_TRIGGERS.get(low)
    if triggers and isinstance(args, dict):
        act = str(
            args.get('action')
            or args.get('action_kind')
            or args.get('operation')
            or args.get('command')
            or ''
        ).lower().strip()
        if act in triggers:
            return True
    if low == 'autonomous_manage_user_and_governance' and isinstance(args, dict):
        act = str(args.get('action') or args.get('operation') or '').lower().strip()
        role_arg = str(args.get('target_role') or args.get('new_role') or args.get('role') or '').lower().strip()
        if act == 'create_user' and role_arg in ('institution_admin', 'admin', 'platform_admin'):
            return True
    if low == 'autonomous_onboard_users' and isinstance(args, dict):
        users = args.get('users') or []
        role_arg = str(args.get('role') or '').lower()
        if role_arg in ('institution_admin', 'admin', 'platform_admin') or any(
            isinstance(u, dict) and str(u.get('role') or '').lower() in ('institution_admin', 'admin', 'platform_admin')
            for u in (users if isinstance(users, list) else [])
        ):
            return True
    return False


def classify_tool_risk(tool_name: str, args: dict[str, Any] | None = None) -> str:
    """Return 'read' | 'write_low' | 'write_high' | 'destructive'."""
    low = (tool_name or '').lower()
    if any(low.startswith(p) for p in DESTRUCTIVE_PREFIXES):
        return 'destructive'
    if low == 'autonomous_delete_or_archive':
        return 'destructive'
    if requires_confirmation(low, args):
        return 'write_high'
    if any(low.startswith(p) for p in ('get_', 'list_', 'query_', 'search_', 'analyze_', 'student_get_', 'student_analyze_', 'check_', 'inspect_')):
        return 'read'
    return 'write_low'


def requires_tool_confirmation(tool_name: str, args: dict[str, Any] | None = None, role_key: str = '') -> bool:
    return requires_confirmation(tool_name, args)


def _py_type_to_json_type(ann: Any) -> dict[str, Any]:
    if ann is inspect.Parameter.empty or ann is Any or ann is None or ann is type(None):
        return {'type': 'string'}

    origin = get_origin(ann)
    args = get_args(ann)

    # Literal[...] -> enum
    if origin is Literal:
        vals = list(args)
        if not vals:
            return {'type': 'string'}
        if all(isinstance(v, bool) for v in vals):
            return {'type': 'boolean', 'enum': vals}
        if all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
            return {'type': 'integer', 'enum': vals}
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
            return {'type': 'number', 'enum': vals}
        return {'type': 'string', 'enum': vals}

    # Optional[T], Union[T, None], T | None (Python 3.10+ types.UnionType)
    if origin is Union or isinstance(ann, types.UnionType):
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1:
            return _py_type_to_json_type(non_none[0])
        if non_none:
            return _py_type_to_json_type(non_none[0])
        return {'type': 'string'}

    # list[T] / tuple[T, ...] / set[T]
    if origin in (list, set, frozenset):
        item_schema = _py_type_to_json_type(args[0]) if args else {'type': 'string'}
        return {'type': 'array', 'items': item_schema}
    if origin is tuple:
        item_schema = _py_type_to_json_type(args[0]) if args else {'type': 'string'}
        return {'type': 'array', 'items': item_schema}

    # dict[K, V]
    if origin is dict:
        schema: dict[str, Any] = {'type': 'object'}
        if len(args) == 2 and args[1] is not Any:
            schema['additionalProperties'] = _py_type_to_json_type(args[1])
        return schema

    if ann is bool:
        return {'type': 'boolean'}
    if ann is int:
        return {'type': 'integer'}
    if ann is float:
        return {'type': 'number'}
    if ann is str:
        return {'type': 'string'}
    if ann is list:
        return {'type': 'array', 'items': {'type': 'string'}}
    if ann is dict:
        return {'type': 'object'}

    # Stringified annotation fallback (e.g. from `from __future__ import annotations`)
    ann_str = str(ann).strip()
    low = ann_str.lower()
    if low.startswith('literal[') and low.endswith(']'):
        inner = ann_str[8:-1]
        parts = [p.strip().strip("'\"") for p in inner.split(',') if p.strip()]
        if parts:
            return {'type': 'string', 'enum': parts}
    if low.startswith(('list[', 'typing.list[')):
        inner = ann_str[ann_str.index('[') + 1:-1].strip().lower()
        if inner.startswith('dict'):
            return {'type': 'array', 'items': {'type': 'object'}}
        if inner == 'int':
            return {'type': 'array', 'items': {'type': 'integer'}}
        if inner == 'float':
            return {'type': 'array', 'items': {'type': 'number'}}
        if inner == 'bool':
            return {'type': 'array', 'items': {'type': 'boolean'}}
        return {'type': 'array', 'items': {'type': 'string'}}
    if 'bool' in low:
        return {'type': 'boolean'}
    if 'int' in low:
        return {'type': 'integer'}
    if 'float' in low:
        return {'type': 'number'}
    if 'dict' in low:
        return {'type': 'object'}
    if 'list' in low:
        return {'type': 'array', 'items': {'type': 'string'}}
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
            if pname in INTERNAL_SERVER_KWARGS:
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
    - Strips internal identity kwargs (`institution_id`, `user_id`, `actor_id`, `actor_user_id`, `role`) so LLM can NEVER spoof tenant/user/role!
    Returns (cleaned_args, error_message_or_None).
    """
    args = dict(raw_args) if isinstance(raw_args, dict) else {}
    # Security: never allow LLM-supplied tenant/user/role spoofing
    for forbidden in INTERNAL_SERVER_KWARGS:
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
        elif param.default is inspect.Parameter.empty and pname not in INTERNAL_SERVER_KWARGS:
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


def invoke_tool_with_context(
    fn: Any,
    args: dict[str, Any] | None,
    *,
    user_id: str | None = None,
    institution_id: str | None = None,
    role: str | None = None,
) -> Any:
    """Safely invoke any role tool with server-verified user_id/institution_id injection."""
    call_kwargs = dict(args or {})
    try:
        sig = inspect.signature(fn)
        params = sig.parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if 'user_id' in params:
            call_kwargs['user_id'] = user_id
        if 'actor_user_id' in params:
            call_kwargs['actor_user_id'] = user_id
        if 'actor_id' in params:
            call_kwargs['actor_id'] = user_id
        if 'institution_id' in params:
            call_kwargs['institution_id'] = institution_id
        if 'role' in params:
            call_kwargs['role'] = role
        if not has_var_kw:
            call_kwargs = {k: v for k, v in call_kwargs.items() if k in params}
    except (TypeError, ValueError):
        pass
    return fn(**call_kwargs)
