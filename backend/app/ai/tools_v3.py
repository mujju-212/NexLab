"""
NexLab Phase 3 Multi-Role Tool Suite & Tenant Security Hardening (`backend/app/ai/tools_v3.py`).

Provides:
  - Centralized tenant/role/ownership validation + `write_audit()` helper (`ToolContext`).
  - Hardened Student tools (`student_analyze_my_code_v3`, `student_get_socratic_hint_v3` with HintLog persistence).
  - Real LLM-powered `build_complete_exam_v3` replacing hardcoded stubs.
  - Missing Institution Admin tools: academic CRUD (update/archive/delete), student un-enrollment,
    AI governance toggles, billing & usage summary, runtime environment configuration.
  - Missing Instructor tools: test-case CRUD, experiment runtime/dependencies/limits, class roster
    management, class announcements, manual/viva grading, and live session controls.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime, timedelta
from typing import Any


def _safe_float(value: Any, default: float | None = None, *, label: str = 'value') -> float | None:
    if value is None:
        return default
    if isinstance(value, bool):
        raise ValueError(f"Invalid {label}: boolean not allowed.")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {label}: must be a finite number.") from exc
    if not math.isfinite(num):
        raise ValueError(f"Invalid {label}: must be finite (NaN/Inf rejected).")
    return num


def _safe_int(value: Any, default: int = 0, *, min_val: int | None = None, max_val: int | None = None) -> int:
    if value is None or isinstance(value, bool):
        num = default
    else:
        try:
            f = float(value)
            if not math.isfinite(f):
                num = default
            else:
                num = int(f)
        except (TypeError, ValueError):
            num = default
    if min_val is not None:
        num = max(min_val, num)
    if max_val is not None:
        num = min(max_val, num)
    return num

from flask import g
from sqlalchemy import func, or_

from app.extensions import db
from app.models.academic import (
    AcademicYear,
    Batch,
    Department,
    Section,
    SectionStudent,
    SectionSubject,
)
from app.models.ai_usage import AIPolicy, AIUsageLog
from app.models.announcement import Announcement
from app.models.billing import Invoice, PlanChangeRequest
from app.models.exam import Exam, ExamQuestion
from app.models.experiment import ContentModule, ContentPage, Experiment, QuizQuestion, TestCase
from app.models.grading import Grade, HintLog
from app.models.institution import Institution
from app.models.session import LabSession
from app.models.subject import Subject
from app.models.submission import CodeAttempt, CodeVersion
from app.models.user import User

log = logging.getLogger(__name__)


class ToolSecurityError(ValueError):
    """Raised when a tool call violates tenant, role, or ownership isolation."""


def _require_tenant() -> tuple[str, str, str]:
    uid = getattr(g, 'user_id', None)
    role = (getattr(g, 'role', '') or '').lower()
    iid = getattr(g, 'institution_id', None)
    if not uid:
        raise ToolSecurityError('Unauthenticated tool execution blocked.')
    if role not in ('admin', 'platform_admin', 'platform_user') and not iid:
        raise ToolSecurityError('Missing institution scope.')
    return uid, role, iid


def _audit(action: str, target_type: str, target_id: str | None = None, detail: dict | None = None,
           severity: str = 'info', commit: bool = True, raise_on_error: bool = False):
    try:
        import json as _json
        from app.institution.audit import write_audit
        iid = getattr(g, 'institution_id', None)
        uid = getattr(g, 'user_id', None)
        if not (iid and uid):
            if raise_on_error:
                raise RuntimeError('Missing institution_id or actor user_id for audit log')
            return
        detail_str = _json.dumps(detail or {}, default=str) if isinstance(detail, (dict, list)) else str(detail or '')
        write_audit(
            institution_id=iid,
            actor_id=uid,
            action=action,
            target_type=target_type,
            target_id=str(target_id or ''),
            detail=detail_str,
            module='ai_harness',
            severity=severity,
            commit=commit,
            raise_on_error=raise_on_error,
        )
    except Exception as exc:
        if raise_on_error:
            raise
        log.debug('[tools_v3.audit] skipped: %s', exc)


def _instructor_section_subjects(uid: str, iid: str) -> list[SectionSubject]:
    return SectionSubject.query.filter(
        SectionSubject.institution_id == iid,
        or_(SectionSubject.instructor_id == uid, SectionSubject.co_instructor_id == uid),
    ).all()


def _resolve_experiment_scoped(exp_ref: str | None, uid: str, role: str, iid: str) -> Experiment:
    q = Experiment.query.filter_by(institution_id=iid)
    if role == 'instructor':
        ss_rows = _instructor_section_subjects(uid, iid)
        subj_ids = list({ss.subject_id for ss in ss_rows if ss.subject_id})
        if not subj_ids:
            q = q.filter(Experiment.instructor_id == uid)
        else:
            q = q.filter(or_(Experiment.instructor_id == uid, Experiment.subject_id.in_(subj_ids)))
    if exp_ref:
        ref = str(exp_ref).strip()
        by_id = q.filter(Experiment.id == ref).first()
        if by_id:
            return by_id
        by_title = q.filter(Experiment.title.ilike(f'%{ref}%')).order_by(Experiment.created_at.desc()).first()
        if by_title:
            return by_title
        raise ToolSecurityError(f"No authorized experiment found matching '{ref}'.")
    ctx = getattr(g, 'harness_page_context', None) or {}
    if ctx.get('experiment_id'):
        by_ctx = q.filter(Experiment.id == ctx['experiment_id']).first()
        if by_ctx:
            return by_ctx
    raise ToolSecurityError('Please specify an experiment_title_or_id.')


def _resolve_section_scoped(section_ref: str, uid: str, role: str, iid: str) -> Section:
    ref = (section_ref or '').strip()
    if not ref:
        raise ToolSecurityError('section_name is required.')
    q = Section.query.filter_by(institution_id=iid)
    if role == 'instructor':
        ss_rows = _instructor_section_subjects(uid, iid)
        sec_ids = list({ss.section_id for ss in ss_rows if ss.section_id})
        if not sec_ids:
            raise ToolSecurityError('You are not assigned to any sections.')
        q = q.filter(Section.id.in_(sec_ids))
    sec = q.filter(or_(Section.id == ref, Section.name.ilike(f'%{ref}%'), Section.section_code.ilike(f'%{ref}%'))).first()
    if not sec:
        raise ToolSecurityError(f"No authorized section found matching '{ref}'.")
    return sec


def _code_text(files: Any) -> str:
    if isinstance(files, dict):
        return '\n\n'.join(f"# {k}\n{v}" for k, v in files.items() if isinstance(v, str))
    if isinstance(files, list):
        return '\n\n'.join(str(x.get('content') or '') for x in files if isinstance(x, dict))
    return str(files or '')


def _attempt_err(att: CodeAttempt) -> str:
    return (att.stderr or att.compile_output or '').strip()


# ══════════════════════════════════════════════════════════════════════════════
# 1. HARDENED STUDENT TOOLS (Tenant-Scoped + HintLog Persistence)
# ══════════════════════════════════════════════════════════════════════════════

def student_analyze_my_code_v3(
    experiment_id: str = None,
    code: str = None,
    language: str = None,
    error: str = None,
    **_,
) -> dict:
    """Tenant-scoped student code analyzer. Blocks cross-institution experiment_id probing."""
    uid, role, iid = _require_tenant()
    ctx = getattr(g, 'harness_page_context', None) or {}
    exp_id = experiment_id or ctx.get('experiment_id')
    editor_code = code or ctx.get('code') or ''
    lang = language or ctx.get('language') or 'python'
    err_text = error or ctx.get('error') or ''

    exp = None
    if exp_id:
        exp_q = Experiment.query.filter_by(id=exp_id)
        if iid:
            exp_q = exp_q.filter_by(institution_id=iid)
        exp = exp_q.first()
        if not exp:
            raise ToolSecurityError('Experiment not found in your institution.')

    latest_attempt = None
    if not editor_code and exp:
        latest_ver = CodeVersion.query.filter_by(
            student_id=uid, experiment_id=exp.id
        ).order_by(CodeVersion.version_number.desc()).first()
        if latest_ver:
            editor_code = _code_text(latest_ver.files)

    if exp:
        latest_attempt = CodeAttempt.query.filter_by(
            student_id=uid, experiment_id=exp.id
        ).order_by(CodeAttempt.submitted_at.desc()).first()
    else:
        latest_attempt = CodeAttempt.query.filter_by(
            student_id=uid
        ).order_by(CodeAttempt.submitted_at.desc()).first()
        if latest_attempt and not exp:
            exp_q = Experiment.query.filter_by(id=latest_attempt.experiment_id)
            if iid:
                exp_q = exp_q.filter_by(institution_id=iid)
            exp = exp_q.first()

    if latest_attempt:
        if not editor_code:
            editor_code = _code_text(latest_attempt.files)
        lang = latest_attempt.language or lang

    visible_tests = []
    if exp:
        for tc in TestCase.query.filter_by(experiment_id=exp.id, is_hidden=False).limit(4).all():
            visible_tests.append({
                'input': (tc.input_data or '')[:200],
                'expected_output': (tc.expected_output or '')[:200],
                'description': tc.description or '',
            })

    attempt_summary = None
    if latest_attempt:
        attempt_summary = {
            'submitted_at': latest_attempt.submitted_at.isoformat() if latest_attempt.submitted_at else None,
            'passed_count': latest_attempt.test_cases_passed,
            'total_count': latest_attempt.test_cases_total,
            'error': _attempt_err(latest_attempt) or None,
            'execution_time_ms': latest_attempt.execution_time_ms,
        }

    return {
        'experiment_title': exp.title if exp else 'Current Coding Workspace',
        'aim': (exp.aim or exp.problem_statement or '')[:500] if exp else '',
        'concept_tags': (exp.concept_tags or []) if exp else [],
        'language': lang,
        'code_line_count': len(editor_code.splitlines()) if editor_code else 0,
        'student_code_snippet': editor_code[-2000:] if editor_code else '(No code in editor yet)',
        'live_error_output': err_text[:600] if err_text else None,
        'latest_submission_result': attempt_summary,
        'visible_sample_test_cases': visible_tests,
        'socratic_instruction': (
            'Analyze the logic flaw, edge case, or syntax error in student_code_snippet. '
            'Ask a guiding question or point to the specific line range. NEVER write the corrected code.'
        ),
    }


def student_get_socratic_hint_v3(experiment_id: str = None, level: int = None, **_) -> dict:
    """Tenant-scoped progressive 3-level Socratic hint that persists a HintLog row on every hint."""
    uid, role, iid = _require_tenant()
    ctx = getattr(g, 'harness_page_context', None) or {}
    exp_id = experiment_id or ctx.get('experiment_id')

    if not exp_id:
        last_att = CodeAttempt.query.filter_by(student_id=uid).order_by(CodeAttempt.submitted_at.desc()).first()
        if last_att:
            exp_id = last_att.experiment_id

    exp = None
    if exp_id:
        exp_q = Experiment.query.filter_by(id=exp_id)
        if iid:
            exp_q = exp_q.filter_by(institution_id=iid)
        exp = exp_q.first()
        if not exp:
            raise ToolSecurityError('Experiment not found in your institution.')
        if exp.allow_ai_hints is False:
            raise ToolSecurityError('AI hints are disabled by your instructor for this experiment.')

    prior_hints = HintLog.query.filter_by(student_id=uid, experiment_id=exp.id).count() if exp else 0
    failed_attempts = CodeAttempt.query.filter(
        CodeAttempt.student_id == uid,
        CodeAttempt.experiment_id == exp.id,
        or_(CodeAttempt.test_cases_passed < CodeAttempt.test_cases_total, CodeAttempt.test_cases_total == 0),
    ).count() if exp else 0

    if level in (1, 2, 3):
        target_level = int(level)
    else:
        if prior_hints == 0 and failed_attempts < 2:
            target_level = 1
        elif prior_hints == 1 or failed_attempts < 4:
            target_level = 2
        else:
            target_level = 3

    level_descriptions = {
        1: 'Level 1 (Conceptual Nudge): Name the underlying data structure, invariant, or algorithm family and ask a guiding question.',
        2: 'Level 2 (Structural Pointer): Identify the specific step, loop boundary, or condition in the student’s approach that needs rethinking.',
        3: 'Level 3 (Concrete Diagnostic): Describe a small, concrete counter-example input that breaks their current logic and trace why.',
    }

    # Persist HintLog row so progressive levels & instructor analytics reflect actual hint usage
    if exp:
        try:
            hl = HintLog(
                student_id=uid,
                experiment_id=exp.id,
                session_id=ctx.get('session_id'),
                hint_level=target_level,
                prompt_sent=f"Socratic hint request (level {target_level})",
                response_received=level_descriptions[target_level],
                model_used='harness_v3',
                is_fallback=False,
            )
            db.session.add(hl)
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            log.warning('[student_get_socratic_hint_v3] HintLog persist failed: %s', exc)

    return {
        'experiment_id': exp.id if exp else None,
        'experiment_title': exp.title if exp else 'Current Lab Exercise',
        'hint_level': target_level,
        'level_guidance': level_descriptions[target_level],
        'prior_hints_used': prior_hints,
        'total_hints_logged': prior_hints + (1 if exp else 0),
        'failed_attempts_count': failed_attempts,
        'socratic_rule': 'STRICT: Provide only the Socratic hint at this level. Zero code blocks allowed.',
    }


# ══════════════════════════════════════════════════════════════════════════════
# 2. REAL LLM-POWERED EXAM BUILDER (Replaces Hardcoded Stub)
# ══════════════════════════════════════════════════════════════════════════════

def _extract_json_block(text: str) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
    if m:
        cleaned = m.group(1)
    start = cleaned.find('{')
    end = cleaned.rfind('}')
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except Exception:
            return None
    return None


def _build_deterministic_mcqs(topic_str: str, subject_name: str, lang: str, count: int) -> list[dict]:
    """Generate distinct, topic-aware MCQ templates when LLM is offline."""
    templates = [
        {
            'prompt': f"In {subject_name} ({topic_str}), what is the primary advantage of validating input constraints and boundary conditions before core processing in {lang}?",
            'options': [
                f"It prevents undefined behavior on empty, null, or extreme {topic_str} inputs",
                "It eliminates the need for any time complexity analysis",
                "It automatically converts O(n^2) algorithms into O(1)",
                "It removes all memory allocation requirements",
            ],
            'correct_answer': 'A',
            'explanation': f"Guard clauses and boundary checks ensure {topic_str} logic handles edge cases safely without crashing.",
            'points': 2.0,
        },
        {
            'prompt': f"When evaluating an algorithm for {topic_str} as input size n grows large, which metric best captures asymptotic runtime scaling?",
            'options': [
                "Wall-clock runtime on a single 3-element test case",
                "Worst-case Big-O growth rate of operations as a function of n",
                "Number of blank lines in the source file",
                "Length of variable names used in the implementation",
            ],
            'correct_answer': 'B',
            'explanation': "Big-O notation characterizes how runtime scales with input size independent of hardware quirks.",
            'points': 2.0,
        },
        {
            'prompt': f"Which testing strategy gives the strongest confidence that a {topic_str} implementation in {lang} is correct?",
            'options': [
                "Testing only a single hardcoded happy-path input",
                "Skipping negative and duplicate values",
                "Combining nominal cases, boundary values (0, 1, max), and adversarial/duplicate inputs",
                "Relying solely on successful compilation without running test cases",
            ],
            'correct_answer': 'C',
            'explanation': "Coverage across nominal, boundary, and edge inputs exposes off-by-one and invariant bugs.",
            'points': 2.0,
        },
        {
            'prompt': f"A student's {topic_str} solution passes small visible tests but fails with a timeout on large hidden tests. What is the most likely root cause?",
            'options': [
                "Wrong print formatting on single-line outputs",
                "Missing docstrings or comments",
                "Using descriptive function names",
                "Excessive asymptotic complexity (e.g., nested loops or missing memoization/termination)",
            ],
            'correct_answer': 'D',
            'explanation': "Time Limit Exceeded on large inputs typically stems from suboptimal time complexity or an infinite loop.",
            'points': 2.0,
        },
        {
            'prompt': f"In {topic_str}, maintaining a clear invariant across loop iterations or recursive calls primarily guarantees:",
            'options': [
                "Correctness of the final result upon termination",
                "Zero memory usage regardless of input size",
                "That the code requires no base case",
                "That the compiler skips optimization passes",
            ],
            'correct_answer': 'A',
            'explanation': "Loop/recursion invariants link initialization, maintenance, and termination to prove correctness.",
            'points': 2.0,
        },
        {
            'prompt': f"Which debugging step is most effective when a {topic_str} program produces incorrect output on a specific input?",
            'options': [
                "Randomly changing operators until one test passes",
                "Tracing intermediate state transitions on the minimal failing input",
                "Increasing the memory limit blindly",
                "Deleting the failing test case from the suite",
            ],
            'correct_answer': 'B',
            'explanation': "Tracing state on a minimal counter-example isolates the exact step where actual behavior diverges from the invariant.",
            'points': 2.0,
        },
        {
            'prompt': f"When refactoring a {lang} solution for {topic_str} to improve maintainability, what should remain unchanged?",
            'options': [
                "The exact whitespace inside comments",
                "The use of global mutable variables",
                "Its externally observable input/output contract and edge-case behavior",
                "The total number of lines of code",
            ],
            'correct_answer': 'C',
            'explanation': "Refactoring preserves functional behavior and interface contracts while improving clarity or structure.",
            'points': 2.0,
        },
        {
            'prompt': f"Why are hidden test cases included alongside visible sample tests in {subject_name} lab assessments on {topic_str}?",
            'options': [
                "To penalize students who write comments",
                "To make compilation slower",
                "To replace problem specifications",
                "To verify genuine generalization beyond hardcoded sample outputs",
            ],
            'correct_answer': 'D',
            'explanation': "Hidden tests check edge cases, scale, and ensure solutions implement the actual algorithm rather than hardcoding outputs.",
            'points': 2.0,
        },
    ]
    out = []
    for i in range(count):
        base = dict(templates[i % len(templates)])
        if i >= len(templates):
            base['prompt'] = f"[Set {i // len(templates) + 1}] {base['prompt']}"
        out.append(base)
    return out


def _build_deterministic_coding(topic_str: str, subject_name: str, lang: str, count: int) -> list[dict]:
    """Generate distinct, runnable coding problems with visible + hidden test cases when LLM is offline."""
    starter_map = {
        'python': (
            f"import sys\n\ndef solve(data):\n    # Implement your {topic_str} solution here\n    return ''\n\n"
            "if __name__ == '__main__':\n    raw = sys.stdin.read().strip().split()\n    if raw:\n        print(solve(raw))\n"
        ),
        'cpp': (
            f"#include <iostream>\n#include <vector>\nusing namespace std;\n\n"
            f"int main() {{\n    // Implement your {topic_str} solution here\n    int n;\n    if (!(cin >> n)) return 0;\n    return 0;\n}}\n"
        ),
        'c': (
            f"#include <stdio.h>\n\nint main() {{\n    /* Implement your {topic_str} solution here */\n"
            "    int n;\n    if (scanf(\"%d\", &n) != 1) return 0;\n    return 0;\n}\n"
        ),
        'java': (
            f"import java.util.*;\n\npublic class Main {{\n    public static void main(String[] args) {{\n"
            f"        // Implement your {topic_str} solution here\n        Scanner sc = new Scanner(System.in);\n    }}\n}}\n"
        ),
    }
    starter = starter_map.get(lang, starter_map['python'])
    templates = [
        {
            'prompt': (
                f"[{topic_str} — Core Problem] Given integer N followed by N space-separated integers on stdin, "
                f"compute and print the total sum of all elements. Handle N=1 and negative values properly ({subject_name})."
            ),
            'starter_code': starter,
            'points': 10.0,
            'test_cases': [
                {'input': '5\n1 2 3 4 5', 'expected': '15', 'hidden': False, 'weight': 1},
                {'input': '1\n42', 'expected': '42', 'hidden': True, 'weight': 2},
                {'input': '4\n-3 7 -2 8', 'expected': '10', 'hidden': True, 'weight': 2},
            ],
        },
        {
            'prompt': (
                f"[{topic_str} — Frequency & Boundary Check] Given integer N followed by N integers on stdin, "
                f"output the maximum value present in the sequence. Ensure negative-only sequences work accurately."
            ),
            'starter_code': starter,
            'points': 10.0,
            'test_cases': [
                {'input': '5\n3 9 1 7 4', 'expected': '9', 'hidden': False, 'weight': 1},
                {'input': '3\n-10 -4 -25', 'expected': '-4', 'hidden': True, 'weight': 2},
                {'input': '1\n0', 'expected': '0', 'hidden': True, 'weight': 2},
            ],
        },
        {
            'prompt': (
                f"[{topic_str} — Filtering & Counting] Given integer N followed by N integers on stdin, "
                f"count how many elements are strictly positive (> 0) and print the count."
            ),
            'starter_code': starter,
            'points': 10.0,
            'test_cases': [
                {'input': '6\n-2 0 4 5 -1 9', 'expected': '3', 'hidden': False, 'weight': 1},
                {'input': '3\n-5 -1 0', 'expected': '0', 'hidden': True, 'weight': 2},
                {'input': '4\n1 2 3 4', 'expected': '4', 'hidden': True, 'weight': 2},
            ],
        },
        {
            'prompt': (
                f"[{topic_str} — Sequence Reversal] Given integer N followed by N integers on stdin, "
                f"print the sequence in reverse order separated by single spaces."
            ),
            'starter_code': starter,
            'points': 10.0,
            'test_cases': [
                {'input': '4\n1 2 3 4', 'expected': '4 3 2 1', 'hidden': False, 'weight': 1},
                {'input': '1\n99', 'expected': '99', 'hidden': True, 'weight': 2},
                {'input': '5\n10 20 30 40 50', 'expected': '50 40 30 20 10', 'hidden': True, 'weight': 2},
            ],
        },
    ]
    out = []
    for i in range(count):
        out.append(dict(templates[i % len(templates)]))
    return out


def build_complete_exam_v3(
    title: str = None,
    subject_name: str = None,
    topic: str = None,
    exam_type: str = 'mixed',
    language: str = 'python',
    duration_minutes: int = 45,
    mcq_count: int = 3,
    coding_count: int = 1,
    pass_threshold: int = 40,
    days_open: int = 7,
    publish_immediately: bool = False,
    **_,
) -> dict:
    """
    Create a timed Exam (`exams` + `exam_questions`) with topic-specific MCQ and coding
    questions generated via the configured LLM provider (with rich deterministic offline
    fallback). Saved as a draft (`is_published=False`) by default unless
    `publish_immediately=True` is explicitly passed.
    """
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can build exams.')

    subj = None
    if role == 'instructor':
        ss_rows = _instructor_section_subjects(uid, iid)
        subj_ids = list({ss.subject_id for ss in ss_rows if ss.subject_id})
        if subj_ids:
            q = Subject.query.filter(Subject.institution_id == iid, Subject.id.in_(subj_ids))
            if subject_name:
                subj = q.filter(Subject.name.ilike(f'%{subject_name.strip()}%')).first()
            else:
                subj = q.first()
        if not subj:
            raise ToolSecurityError(
                f"No assigned subject matched '{subject_name or ''}'. Please specify one of your assigned subjects."
            )
    else:
        q = Subject.query.filter_by(institution_id=iid)
        if subject_name:
            subj = q.filter(Subject.name.ilike(f'%{subject_name.strip()}%')).first()
        else:
            subj = q.first()
        if not subj:
            raise ToolSecurityError(f"No subject found matching '{subject_name or ''}' in this institution.")

    e_type = (exam_type or 'mixed').lower().strip()
    if e_type not in ('mcq', 'coding', 'mixed'):
        e_type = 'mixed'
    lang = (language or 'python').lower().strip()
    n_mcq = max(1, min(int(mcq_count or 3), 12)) if e_type in ('mcq', 'mixed') else 0
    n_code = max(1, min(int(coding_count or 1), 4)) if e_type in ('coding', 'mixed') else 0
    topic_str = (topic or title or subj.name).strip()
    exam_title = (title or f"{subj.name} — {topic_str} Assessment").strip()

    # Generate topic-specific questions via LLM
    generated_mcqs: list[dict] = []
    generated_coding: list[dict] = []
    used_llm = False
    try:
        from app.ai.gate import guarded_ai_complete
        prompt_text = (
            f"Generate a university-level lab exam on '{topic_str}' for subject '{subj.name}' "
            f"(programming language: {lang}).\n"
            f"Return ONLY valid JSON with exact keys:\n"
            f'{{"mcqs": [{{"prompt": "...", "options": ["optA", "optB", "optC", "optD"], '
            f'"correct_answer": "A"|"B"|"C"|"D", "explanation": "...", "points": 2}}], '
            f'"coding": [{{"prompt": "...", "starter_code": "...", '
            f'"test_cases": [{{"input": "...", "expected": "...", "hidden": false, "weight": 1}}]}}]}}\n'
            f"Create exactly {n_mcq} distinct MCQs (vary correct_answer across A/B/C/D) and "
            f"{n_code} distinct coding problems with at least 3 test cases each (1 visible, 2 hidden)."
        )
        res = guarded_ai_complete(
            'exam_generation',
            institution_id=iid,
            user_id=uid,
            role=role or 'instructor',
            messages=[
                {'role': 'system', 'content': 'You are a university computer science professor creating rigorous assessments. Output strict JSON only.'},
                {'role': 'user', 'content': prompt_text},
            ],
            pool='quality',
            temperature=0.35,
            max_tokens=2200,
        )
        if res is not None and getattr(res, 'content', None):
            parsed = _extract_json_block(res.content)
            if isinstance(parsed, dict):
                generated_mcqs = [
                    m for m in (parsed.get('mcqs') or [])
                    if isinstance(m, dict) and m.get('prompt')
                    and isinstance(m.get('options'), list) and len(m['options']) >= 2
                ]
                generated_coding = [
                    c for c in (parsed.get('coding') or [])
                    if isinstance(c, dict) and c.get('prompt')
                ]
                used_llm = bool(generated_mcqs or generated_coding)
    except Exception as exc:
        log.warning('[build_complete_exam_v3] LLM generation fallback: %s', exc)

    # Deterministic offline fallback for any missing questions
    fallback_mcqs = _build_deterministic_mcqs(topic_str, subj.name, lang, n_mcq) if len(generated_mcqs) < n_mcq else []
    fallback_coding = _build_deterministic_coding(topic_str, subj.name, lang, n_code) if len(generated_coding) < n_code else []

    should_publish = bool(publish_immediately)
    now = datetime.utcnow()
    exam = Exam(
        institution_id=iid,
        subject_id=subj.id,
        created_by=uid,
        title=exam_title,
        description=f"Timed {e_type.upper()} assessment covering {topic_str} ({subj.name}).",
        exam_type=e_type,
        available_from=now - timedelta(minutes=5),
        due_at=now + timedelta(days=max(1, int(days_open or 7))),
        duration_minutes=max(5, int(duration_minutes or 45)),
        max_attempts=1,
        pass_threshold=max(1, min(100, int(pass_threshold or 40))),
        shuffle_questions=True,
        is_published=should_publish,
        grade_weight=0.2,
    )
    db.session.add(exam)
    db.session.flush()

    order_idx = 1
    created_qs = []

    for i in range(n_mcq):
        item = generated_mcqs[i] if i < len(generated_mcqs) else fallback_mcqs[i]
        ans = str(item.get('correct_answer') or 'A').strip().upper()[:1]
        if ans not in ('A', 'B', 'C', 'D'):
            ans = 'A'
        opts = [str(o) for o in (item.get('options') or [])[:4]]
        q = ExamQuestion(
            exam_id=exam.id,
            question_type='mcq',
            display_order=order_idx,
            points=float(item.get('points') or 2.0),
            prompt=str(item['prompt']),
            options=opts,
            correct_answer=ans,
            explanation=str(item.get('explanation') or ''),
        )
        db.session.add(q)
        created_qs.append('mcq')
        order_idx += 1

    for i in range(n_code):
        item = generated_coding[i] if i < len(generated_coding) else fallback_coding[i]
        tcs = item.get('test_cases') or []
        if not isinstance(tcs, list) or not tcs:
            tcs = [
                {'input': '5\n1 2 3 4 5', 'expected': '15', 'hidden': False, 'weight': 1},
                {'input': '1\n42', 'expected': '42', 'hidden': True, 'weight': 2},
                {'input': '3\n-1 0 1', 'expected': '0', 'hidden': True, 'weight': 2},
            ]
        q = ExamQuestion(
            exam_id=exam.id,
            question_type='coding',
            display_order=order_idx,
            points=float(item.get('points') or 10.0),
            prompt=str(item['prompt']),
            language=lang,
            starter_code=str(item.get('starter_code') or f"# Implement your {topic_str} solution in {lang}\n"),
            test_cases=tcs,
        )
        db.session.add(q)
        created_qs.append('coding')
        order_idx += 1

    db.session.commit()
    _audit(
        'exam.created_by_ai',
        'exam',
        exam.id,
        {
            'title': exam.title,
            'questions': len(created_qs),
            'used_llm': used_llm,
            'is_published': should_publish,
        },
    )
    status_label = 'published' if should_publish else 'saved as DRAFT (review before publishing)'
    gen_note = 'LLM-generated' if used_llm else 'deterministic offline template (review questions before publishing)'
    return {
        'success': True,
        'exam_id': exam.id,
        'title': exam.title,
        'subject_name': subj.name,
        'topic': topic_str,
        'exam_type': exam.exam_type,
        'language': lang,
        'duration_minutes': exam.duration_minutes,
        'questions_created': len(created_qs),
        'ai_generated_questions': used_llm,
        'generation_mode': 'llm' if used_llm else 'deterministic_fallback',
        'is_published': should_publish,
        'message': (
            f"Created Exam '{exam.title}' ({len(created_qs)} questions, {exam.duration_minutes} mins) "
            f"under {subj.name} — {status_label}. Source: {gen_note}."
        ),
    }


# ══════════════════════════════════════════════════════════════════════════════
# 3. INSTITUTION ADMIN NEW TOOLS (CRUD, Un-enroll, Governance, Billing, Runtime)
# ══════════════════════════════════════════════════════════════════════════════

def admin_manage_academic_entity_crud(
    action: str,
    entity_type: str,
    entity_id_or_name: str,
    name: str = None,
    code: str = None,
    max_students: int = None,
    is_active: bool = None,
    **_,
) -> dict:
    """Update, archive, or delete a Department, Batch, Section, Subject, or AcademicYear."""
    uid, role, iid = _require_tenant()
    if role != 'institution_admin':
        raise ToolSecurityError('Only institution admins can manage academic entity CRUD.')

    act = (action or '').lower().strip()
    etype = (entity_type or '').lower().strip()
    ref = (entity_id_or_name or '').strip()
    if act not in ('update', 'archive', 'delete') or not ref:
        raise ToolSecurityError("action must be 'update'|'archive'|'delete' and entity_id_or_name is required.")

    model_map = {
        'department': (Department, 'name', 'code'),
        'batch': (Batch, 'name', None),
        'section': (Section, 'name', 'section_code'),
        'subject': (Subject, 'name', 'code'),
        'academic_year': (AcademicYear, 'year_label', None),
    }
    if etype not in model_map:
        raise ToolSecurityError(f"Unsupported entity_type '{etype}'.")

    cls, name_col, code_col = model_map[etype]
    q = cls.query.filter_by(institution_id=iid)
    filters = [cls.id == ref, getattr(cls, name_col).ilike(f'%{ref}%')]
    if code_col:
        filters.append(getattr(cls, code_col).ilike(f'%{ref}%'))
    obj = q.filter(or_(*filters)).first()
    if not obj:
        raise ToolSecurityError(f"{etype} matching '{ref}' not found in your institution.")

    if act == 'update':
        if name:
            setattr(obj, name_col, name.strip())
        if code and code_col:
            setattr(obj, code_col, code.strip())
        if max_students is not None and hasattr(obj, 'max_students'):
            obj.max_students = max(1, int(max_students))
        if is_active is not None and hasattr(obj, 'is_active'):
            obj.is_active = bool(is_active)
        db.session.commit()
        _audit(f'{etype}.updated', etype, obj.id, {'name': getattr(obj, name_col, '')})
        return {'success': True, 'action': 'update', 'entity_type': etype, 'id': obj.id, 'message': f"Updated {etype} '{getattr(obj, name_col, ref)}'."}

    if act == 'archive':
        if hasattr(obj, 'is_active'):
            obj.is_active = False
            db.session.commit()
            _audit(f'{etype}.archived', etype, obj.id, {})
            return {'success': True, 'action': 'archive', 'entity_type': etype, 'id': obj.id, 'message': f"Archived {etype} '{getattr(obj, name_col, ref)}'."}
        raise ToolSecurityError(f"{etype} does not support archiving; use action='delete'.")

    # act == 'delete'
    label = getattr(obj, name_col, ref)
    oid = obj.id
    db.session.delete(obj)
    db.session.commit()
    _audit(f'{etype}.deleted', etype, oid, {'label': label}, severity='warning')
    return {'success': True, 'action': 'delete', 'entity_type': etype, 'id': oid, 'message': f"Deleted {etype} '{label}'."}


def admin_unenroll_student_from_section(student_name_or_email: str, section_name: str, **_) -> dict:
    """Remove a student's enrollment from a section within the institution."""
    uid, role, iid = _require_tenant()
    if role != 'institution_admin':
        raise ToolSecurityError('Only institution admins can unenroll students via this tool.')
    sec = _resolve_section_scoped(section_name, uid, role, iid)
    sref = (student_name_or_email or '').strip()
    student = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(User.email.ilike(f'%{sref}%'), User.full_name.ilike(f'%{sref}%'), User.roll_number.ilike(f'%{sref}%')),
    ).first()
    if not student:
        raise ToolSecurityError(f"Student matching '{sref}' not found in your institution.")
    row = SectionStudent.query.filter_by(section_id=sec.id, student_id=student.id).first()
    if not row:
        return {'success': False, 'message': f"{student.full_name} is not enrolled in section {sec.name}."}
    db.session.delete(row)
    db.session.commit()
    _audit('section.student_unenrolled', 'section', sec.id, {'student_id': student.id, 'student_email': student.email})
    return {'success': True, 'message': f"Unenrolled {student.full_name} from section {sec.name}."}


def admin_manage_ai_governance(
    ai_enabled_global: bool = None,
    ai_enabled_students: bool = None,
    ai_enabled_instructors: bool = None,
    daily_token_quota: int = None,
    monthly_token_quota: int = None,
    per_student_daily_quota: int = None,
    hard_stop: bool = None,
    **_,
) -> dict:
    """Inspect or update institutional AI governance policy (enable/disable roles, quotas, hard_stop)."""
    uid, role, iid = _require_tenant()
    if role != 'institution_admin':
        raise ToolSecurityError('Only institution admins can update institutional AI governance.')
    policy = AIPolicy.get_or_create(iid)
    changed = {}
    for field_name, val in [
        ('ai_enabled_global', ai_enabled_global),
        ('ai_enabled_students', ai_enabled_students),
        ('ai_enabled_instructors', ai_enabled_instructors),
        ('daily_token_quota', daily_token_quota),
        ('monthly_token_quota', monthly_token_quota),
        ('per_student_daily_quota', per_student_daily_quota),
        ('hard_stop', hard_stop),
    ]:
        if val is not None:
            setattr(policy, field_name, val)
            changed[field_name] = val
    if changed:
        policy.updated_by = uid
        policy.updated_at = datetime.utcnow()
        db.session.commit()
        _audit('ai_policy.updated', 'ai_policy', iid, changed)
    return {
        'success': True,
        'changed': changed,
        'policy': {
            'ai_enabled_global': policy.ai_enabled_global,
            'ai_enabled_students': policy.ai_enabled_students,
            'ai_enabled_instructors': policy.ai_enabled_instructors,
            'daily_token_quota': policy.daily_token_quota,
            'monthly_token_quota': policy.monthly_token_quota,
            'per_student_daily_quota': policy.per_student_daily_quota,
            'hard_stop': policy.hard_stop,
        },
        'message': f"AI governance updated ({len(changed)} field(s))." if changed else 'Current AI governance policy retrieved.',
    }


def admin_get_billing_and_usage_summary(**_) -> dict:
    """Get institution subscription plan, AI token usage vs quota, invoices, and pending plan requests."""
    uid, role, iid = _require_tenant()
    if role != 'institution_admin':
        raise ToolSecurityError('Only institution admins can view institutional billing.')
    inst = db.session.get(Institution, iid)
    policy = AIPolicy.get_or_create(iid)
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    month_tokens = db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0)).filter(
        AIUsageLog.institution_id == iid, AIUsageLog.created_at >= month_start
    ).scalar() or 0
    day_tokens = db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0)).filter(
        AIUsageLog.institution_id == iid, AIUsageLog.created_at >= day_start
    ).scalar() or 0

    invoices = Invoice.query.filter_by(institution_id=iid).order_by(Invoice.billing_date.desc()).limit(5).all()
    pending_reqs = PlanChangeRequest.query.filter_by(institution_id=iid, status='pending').all()

    return {
        'institution_name': inst.name if inst else '',
        'plan': inst.plan if inst else 'free',
        'subscription_status': getattr(inst, 'subscription_status', 'active'),
        'billing_cycle': getattr(inst, 'billing_cycle', 'monthly'),
        'ai_usage': {
            'today_tokens': int(day_tokens),
            'daily_quota': int(policy.daily_token_quota or 0),
            'month_tokens': int(month_tokens),
            'monthly_quota': int(policy.monthly_token_quota or 0),
            'ai_enabled_global': policy.ai_enabled_global,
        },
        'recent_invoices': [
            {'invoice_number': inv.invoice_number, 'amount': inv.amount, 'currency': inv.currency, 'status': inv.status}
            for inv in invoices
        ],
        'pending_plan_requests': [
            {'id': r.id, 'requested_plan': r.requested_plan, 'status': r.status}
            for r in pending_reqs
        ],
        'message': f"Plan: {inst.plan if inst else 'free'} · Month AI usage: {int(month_tokens):,} / {int(policy.monthly_token_quota or 0):,} tokens.",
    }


# ══════════════════════════════════════════════════════════════════════════════
# 4. INSTRUCTOR NEW TOOLS (Test Cases, Runtime, Roster, Announcements, Grading, Live Session)
# ══════════════════════════════════════════════════════════════════════════════

def instructor_manage_test_cases(
    action: str,
    experiment_title_or_id: str,
    input_data: str = None,
    expected_output: str = None,
    is_hidden: bool = False,
    points_weight: float = 1.0,
    description: str = None,
    test_case_id: str = None,
    **_,
) -> dict:
    """List, add, update, or delete Docker-graded TestCases for an experiment."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can manage test cases.')
    exp = _resolve_experiment_scoped(experiment_title_or_id, uid, role, iid)
    act = (action or 'list').lower().strip()

    if act == 'list':
        tcs = TestCase.query.filter_by(experiment_id=exp.id).all()
        return {
            'experiment_id': exp.id,
            'experiment_title': exp.title,
            'count': len(tcs),
            'test_cases': [
                {
                    'id': tc.id,
                    'input_data': tc.input_data,
                    'expected_output': tc.expected_output,
                    'is_hidden': tc.is_hidden,
                    'points_weight': tc.points_weight,
                    'description': tc.description,
                }
                for tc in tcs
            ],
            'message': f"Found {len(tcs)} test case(s) on '{exp.title}'.",
        }

    if act == 'add':
        if expected_output is None:
            raise ToolSecurityError('expected_output is required to add a test case.')
        tc = TestCase(
            experiment_id=exp.id,
            input_data=str(input_data or ''),
            expected_output=str(expected_output),
            is_hidden=bool(is_hidden),
            points_weight=float(points_weight or 1.0),
            description=(description or '').strip()[:255],
        )
        db.session.add(tc)
        db.session.commit()
        _audit('test_case.added', 'experiment', exp.id, {'test_case_id': tc.id, 'is_hidden': tc.is_hidden})
        return {'success': True, 'test_case_id': tc.id, 'experiment_id': exp.id, 'message': f"Added test case to '{exp.title}'."}

    if act == 'update':
        tc = TestCase.query.filter_by(id=test_case_id, experiment_id=exp.id).first()
        if not tc:
            raise ToolSecurityError(f"TestCase '{test_case_id}' not found on '{exp.title}'.")
        if input_data is not None:
            tc.input_data = str(input_data)
        if expected_output is not None:
            tc.expected_output = str(expected_output)
        if is_hidden is not None:
            tc.is_hidden = bool(is_hidden)
        if points_weight is not None:
            tc.points_weight = float(points_weight)
        if description is not None:
            tc.description = str(description)[:255]
        db.session.commit()
        _audit('test_case.updated', 'experiment', exp.id, {'test_case_id': tc.id})
        return {'success': True, 'test_case_id': tc.id, 'message': f"Updated test case on '{exp.title}'."}

    if act == 'delete':
        tc = TestCase.query.filter_by(id=test_case_id, experiment_id=exp.id).first()
        if not tc:
            raise ToolSecurityError(f"TestCase '{test_case_id}' not found on '{exp.title}'.")
        db.session.delete(tc)
        db.session.commit()
        _audit('test_case.deleted', 'experiment', exp.id, {'test_case_id': test_case_id}, severity='warning')
        return {'success': True, 'message': f"Deleted test case '{test_case_id}' from '{exp.title}'."}

    raise ToolSecurityError("action must be 'list', 'add', 'update', or 'delete'.")


def instructor_configure_experiment_runtime(
    experiment_title_or_id: str,
    allowed_languages: list = None,
    time_limit_sec: int = None,
    memory_limit_kb: int = None,
    allow_ai_hints: bool = None,
    enable_lockdown: bool = None,
    enable_viva: bool = None,
    is_published: bool = None,
    max_attempts: int = None,
    **_,
) -> dict:
    """Configure runtime languages, CPU/memory limits, lockdown, viva, AI hints, and publish state."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can configure experiment runtime.')
    exp = _resolve_experiment_scoped(experiment_title_or_id, uid, role, iid)

    changed = {}
    if allowed_languages is not None:
        langs = [str(l).lower().strip() for l in (allowed_languages if isinstance(allowed_languages, list) else [allowed_languages]) if str(l).strip()]
        if langs:
            exp.allowed_languages = langs
            changed['allowed_languages'] = langs
    if time_limit_sec is not None:
        exp.time_limit_sec = max(1, min(60, int(time_limit_sec)))
        changed['time_limit_sec'] = exp.time_limit_sec
    if memory_limit_kb is not None:
        exp.memory_limit_kb = max(16384, min(2097152, int(memory_limit_kb)))
        changed['memory_limit_kb'] = exp.memory_limit_kb
    if allow_ai_hints is not None:
        exp.allow_ai_hints = bool(allow_ai_hints)
        changed['allow_ai_hints'] = exp.allow_ai_hints
    if enable_lockdown is not None:
        exp.enable_lockdown = bool(enable_lockdown)
        changed['enable_lockdown'] = exp.enable_lockdown
    if enable_viva is not None:
        exp.enable_viva = bool(enable_viva)
        changed['enable_viva'] = exp.enable_viva
    if is_published is not None:
        exp.is_published = bool(is_published)
        changed['is_published'] = exp.is_published
    if max_attempts is not None:
        exp.max_attempts = max(1, int(max_attempts))
        changed['max_attempts'] = exp.max_attempts

    if changed:
        db.session.commit()
        _audit('experiment.runtime_updated', 'experiment', exp.id, changed)

    return {
        'success': True,
        'experiment_id': exp.id,
        'experiment_title': exp.title,
        'changed': changed,
        'runtime': {
            'allowed_languages': exp.allowed_languages,
            'time_limit_sec': exp.time_limit_sec,
            'memory_limit_kb': exp.memory_limit_kb,
            'allow_ai_hints': exp.allow_ai_hints,
            'enable_lockdown': exp.enable_lockdown,
            'enable_viva': exp.enable_viva,
            'is_published': exp.is_published,
        },
        'message': f"Updated runtime config for '{exp.title}' ({len(changed)} change(s)).",
    }


def instructor_manage_class_roster(
    action: str,
    section_name: str,
    student_name_or_email: str = None,
    **_,
) -> dict:
    """List students in an assigned section, or enroll/remove a student."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can manage class rosters.')
    sec = _resolve_section_scoped(section_name, uid, role, iid)
    act = (action or 'list').lower().strip()

    if act == 'list':
        rows = db.session.query(User).join(SectionStudent, SectionStudent.student_id == User.id).filter(
            SectionStudent.section_id == sec.id, User.institution_id == iid
        ).order_by(User.full_name.asc()).all()
        return {
            'section_id': sec.id,
            'section_name': sec.name,
            'count': len(rows),
            'students': [
                {'id': u.id, 'full_name': u.full_name, 'email': u.email, 'roll_number': u.roll_number}
                for u in rows
            ],
            'message': f"Section {sec.name} has {len(rows)} enrolled student(s).",
        }

    sref = (student_name_or_email or '').strip()
    if not sref:
        raise ToolSecurityError('student_name_or_email is required.')
    student = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(User.email.ilike(f'%{sref}%'), User.full_name.ilike(f'%{sref}%'), User.roll_number.ilike(f'%{sref}%')),
    ).first()
    if not student:
        raise ToolSecurityError(f"Student matching '{sref}' not found in your institution.")

    if act == 'enroll':
        exists = SectionStudent.query.filter_by(section_id=sec.id, student_id=student.id).first()
        if exists:
            return {'success': True, 'message': f"{student.full_name} is already enrolled in {sec.name}."}
        db.session.add(SectionStudent(section_id=sec.id, student_id=student.id))
        db.session.commit()
        _audit('roster.student_enrolled', 'section', sec.id, {'student_id': student.id})
        return {'success': True, 'message': f"Enrolled {student.full_name} into section {sec.name}."}

    if act == 'remove':
        row = SectionStudent.query.filter_by(section_id=sec.id, student_id=student.id).first()
        if not row:
            return {'success': False, 'message': f"{student.full_name} is not in section {sec.name}."}
        db.session.delete(row)
        db.session.commit()
        _audit('roster.student_removed', 'section', sec.id, {'student_id': student.id}, severity='warning')
        return {'success': True, 'message': f"Removed {student.full_name} from section {sec.name}."}

    raise ToolSecurityError("action must be 'list', 'enroll', or 'remove'.")


def instructor_post_class_announcement(
    title: str,
    message: str,
    section_name: str = None,
    priority: str = 'normal',
    **_,
) -> dict:
    """Publish an announcement to an instructor's assigned section(s)."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can post class announcements.')
    if not title or not message:
        raise ToolSecurityError('title and message are required.')
    if not section_name or not str(section_name).strip():
        if role == 'instructor':
            ss_rows = _instructor_section_subjects(uid, iid)
            sec_ids = list({ss.section_id for ss in ss_rows if ss.section_id})
            if not sec_ids:
                raise ToolSecurityError(
                    'You have no assigned sections to post an announcement to.'
                )
            secs = Section.query.filter(
                Section.institution_id == iid,
                Section.id.in_(sec_ids),
            ).order_by(Section.name.asc()).all()
            sec_names = ', '.join(s.name for s in secs)
            raise ToolSecurityError(
                f"section_name is required for class announcements (institution-wide broadcast blocked). "
                f"Please specify one of your assigned sections: {sec_names}."
            )
        secs = Section.query.filter_by(institution_id=iid).order_by(Section.name.asc()).limit(20).all()
        sec_names = ', '.join(s.name for s in secs) or 'none'
        raise ToolSecurityError(
            f"section_name is required for class announcements (institution-wide broadcast blocked). "
            f"Please specify a section: {sec_names}."
        )
    sec = _resolve_section_scoped(section_name, uid, role, iid)
    ann = Announcement(
        institution_id=iid,
        author_id=uid,
        author_role=role,
        title=title.strip()[:200],
        message=message.strip(),
        priority=(priority or 'normal').lower().strip(),
        category='class',
        target='students',
        section_id=sec.id,
        status='sent',
        sent_at=datetime.utcnow(),
    )
    db.session.add(ann)
    db.session.commit()
    _audit('announcement.created', 'announcement', ann.id, {'section_id': sec.id})
    return {
        'success': True,
        'announcement_id': ann.id,
        'section_id': sec.id,
        'section_name': sec.name,
        'message': f"Posted announcement '{ann.title}' to section {sec.name}.",
    }


def instructor_grade_submission(
    experiment_title_or_id: str,
    student_name_or_email: str,
    manual_grade: float = None,
    viva_grade: float = None,
    feedback: str = None,
    lock_grade: bool = False,
    **_,
) -> dict:
    """Record or update manual/viva grade and feedback for a student's experiment submission."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can grade submissions.')
    exp = _resolve_experiment_scoped(experiment_title_or_id, uid, role, iid)
    sref = (student_name_or_email or '').strip()
    student = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(User.email.ilike(f'%{sref}%'), User.full_name.ilike(f'%{sref}%'), User.roll_number.ilike(f'%{sref}%')),
    ).first()
    if not student:
        raise ToolSecurityError(f"Student matching '{sref}' not found in your institution.")

    # Verify student is enrolled in a section for this experiment (and assigned to instructor)
    if role == 'instructor':
        assigned_ss = _instructor_section_subjects(uid, iid)
        allowed_sec_ids = [
            ss.section_id for ss in assigned_ss
            if not exp.subject_id or ss.subject_id == exp.subject_id
        ]
        if not allowed_sec_ids or not SectionStudent.query.filter(
            SectionStudent.student_id == student.id,
            SectionStudent.section_id.in_(allowed_sec_ids),
        ).first():
            raise ToolSecurityError(
                f"Student '{student.full_name}' is not enrolled in any of your assigned sections for '{exp.title}'."
            )
    else:
        if exp.subject_id:
            subj_sec_ids = [
                ss.section_id for ss in SectionSubject.query.filter_by(
                    institution_id=iid, subject_id=exp.subject_id
                ).all()
            ]
            if not subj_sec_ids or not SectionStudent.query.filter(
                SectionStudent.student_id == student.id,
                SectionStudent.section_id.in_(subj_sec_ids),
            ).first():
                raise ToolSecurityError(
                    f"Student '{student.full_name}' is not enrolled in any section for '{exp.title}'."
                )

    # Require at least one attempt (or existing grade record) before creating a new grade
    gr = Grade.query.filter_by(student_id=student.id, experiment_id=exp.id).first()
    has_attempt = CodeAttempt.query.filter_by(student_id=student.id, experiment_id=exp.id).first()
    if not gr and not has_attempt:
        raise ToolSecurityError(
            f"No submission attempt found for {student.full_name} on '{exp.title}'."
        )
    if gr and gr.is_locked:
        raise ToolSecurityError(
            f"Grade for {student.full_name} on '{exp.title}' is locked and cannot be overwritten."
        )

    try:
        from app.services.grading_service import sync_student_experiment_grade
        mv = _safe_float(manual_grade, label='manual_grade')
        vv = _safe_float(viva_grade, label='viva_grade')
        clamped_manual = max(0.0, min(100.0, mv)) if mv is not None else None
        clamped_viva = max(0.0, min(100.0, vv)) if vv is not None else None
        comp_scores = {'viva': clamped_viva} if clamped_viva is not None else None
        gr = sync_student_experiment_grade(
            student_id=student.id,
            experiment_id=exp.id,
            manual_grade=clamped_manual,
            manual_feedback=str(feedback).strip() if feedback is not None else None,
            graded_by=uid,
            component_scores=comp_scores,
            commit=False,
        ) or gr
        if not gr:
            gr = Grade(student_id=student.id, experiment_id=exp.id)
            db.session.add(gr)
        if lock_grade:
            gr.is_locked = True
        gr.graded_by = uid
        gr.graded_at = datetime.utcnow()
        db.session.flush()
        _audit(
            'grade.updated', 'grade', gr.id,
            {
                'student_id': student.id,
                'experiment_id': exp.id,
                'manual_grade': gr.manual_grade,
                'viva_grade': gr.viva_grade,
                'final_grade': gr.final_grade,
                'is_locked': gr.is_locked,
            },
            commit=False,
            raise_on_error=True,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return {
        'success': True,
        'grade_id': gr.id,
        'student_name': student.full_name,
        'experiment_title': exp.title,
        'final_grade': gr.final_grade,
        'is_locked': gr.is_locked,
        'message': f"Graded {student.full_name} on '{exp.title}' (final={gr.final_grade}).",
    }


def instructor_control_live_session(
    session_id_or_title: str,
    action: str = 'status',
    mode: str = None,
    **_,
) -> dict:
    """Inspect, start, pause, resume, or end a LabSession."""
    uid, role, iid = _require_tenant()
    if role not in ('instructor', 'institution_admin'):
        raise ToolSecurityError('Only instructors or institution admins can control live sessions.')
    ref = (session_id_or_title or '').strip()
    q = LabSession.query.filter_by(institution_id=iid)
    if role == 'instructor':
        ss_ids = [ss.id for ss in _instructor_section_subjects(uid, iid)]
        if not ss_ids:
            raise ToolSecurityError('You have no assigned classes for live session control.')
        q = q.filter(LabSession.section_subject_id.in_(ss_ids))
    sess = q.filter(or_(LabSession.id == ref, LabSession.title.ilike(f'%{ref}%'))).order_by(LabSession.scheduled_at.desc()).first()
    if not sess:
        raise ToolSecurityError(f"No authorized session found matching '{ref}'.")

    act = (action or 'status').lower().strip()
    if act not in ('status', 'start', 'pause', 'resume', 'end'):
        return {
            'success': False,
            'error': f"Unsupported action '{act}'. Allowed actions: status, start, pause, resume, end.",
        }
    now = datetime.utcnow()
    if act == 'start':
        sess.status = 'active'
        sess.started_at = sess.started_at or now
        if not mode:
            sess.current_mode = 'working'
    elif act == 'pause':
        sess.status = 'active'
        sess.current_mode = 'paused'
    elif act == 'resume':
        sess.status = 'active'
        if not mode and sess.current_mode == 'paused':
            sess.current_mode = 'working'
    elif act == 'end':
        sess.status = 'ended'
        sess.current_mode = 'ended'
        sess.ended_at = now
    if mode:
        sess.current_mode = mode.strip()
    if act != 'status' or mode:
        try:
            db.session.flush()
            _audit(
                f'session.{act}', 'lab_session', sess.id,
                {'status': sess.status, 'mode': sess.current_mode},
                commit=False,
                raise_on_error=True,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    return {
        'success': True,
        'session_id': sess.id,
        'title': sess.title,
        'status': sess.status,
        'current_mode': sess.current_mode,
        'message': f"Session '{sess.title}' is now '{sess.status}'.",
    }
