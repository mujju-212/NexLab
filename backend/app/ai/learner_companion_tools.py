"""Adaptive AI Companion tools shared between institutional `student` and direct `platform_user`.

All functions strictly scope queries to the authenticated `user_id` (falling back to
`flask.g.user_id` when invoked inside the harness without an explicit argument).
Exported registries:
  - EXTRA_STUDENT_TOOLS
  - EXTRA_PLATFORM_USER_TOOLS
matching `role_tools.py` tuple format: `(callable, description_str, 'both')`.
"""
from __future__ import annotations

import logging
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from flask import g

from app.extensions import db

logger = logging.getLogger(__name__)


def _resolve_user_id(user_id: str | None) -> str | None:
    if user_id:
        return str(user_id)
    try:
        uid = getattr(g, 'user_id', None)
        return str(uid) if uid else None
    except RuntimeError:
        return None


def _classify_error_category(status: str = '', stderr: str = '', compile_output: str = '') -> str:
    """Classify a submission status / stderr / compile_output into a canonical error bucket."""
    s = (status or '').strip().lower()
    blob = f"{stderr or ''} {compile_output or ''}".lower()

    if s in ('syntax error', 'syntax_error') or 'syntaxerror' in blob or 'indentationerror' in blob:
        return 'SyntaxError'
    if s in ('ce', 'compile_error', 'compilation error') or 'compile_error' in s or (
        'error:' in blob and any(k in blob for k in ('expected', 'undeclared', 'cannot find symbol', 'no matching function'))
    ):
        return 'Compilation Error'
    if s in ('tle', 'timeout', 'time limit exceeded') or 'time limit' in blob or 'timed out' in blob:
        return 'Time Limit Exceeded'
    if s in ('re', 'runtime_error', 'runtime error') or any(
        tok in blob for tok in (
            'traceback', 'exception', 'indexerror', 'keyerror', 'typeerror', 'valueerror',
            'zerodivisionerror', 'attributeerror', 'nameerror', 'nullpointer', 'segfault',
            'segmentation fault', 'outofbounds', 'stack overflow', 'recursionerror',
        )
    ):
        return 'RuntimeError/IndexError/NullPointer'
    if s in ('accepted', 'ac', 'success', 'passed'):
        return 'Accepted'
    return 'Wrong Answer / Edge Cases'


def _load_learner_topic_buckets(user_id: str) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (strengths, genuine_weaknesses, unexplored_topics) without labeling 0-attempt topics as weak."""
    strengths: list[dict] = []
    weaknesses: list[dict] = []
    unexplored: list[dict] = []
    seen_topics: set[str] = set()

    try:
        from app.platform_user_analytics.activity import get_practice_topic_mastery
        topics = get_practice_topic_mastery(user_id) or []
        for t in topics:
            name = str(t.get('topic') or 'General')
            seen_topics.add(name.lower())
            attempts = 0
            for k in ('attempts', 'total_attempts', 'attempted', 'submissions'):
                if t.get(k) is not None:
                    attempts = int(t.get(k) or 0)
                    break
            solved = int(t.get('total_solved') or 0)
            if attempts == 0 and solved == 0:
                unexplored.append({'topic': name, 'attempts': 0, 'solved': 0, 'mastery_pct': 0.0})
                continue
            strength = round(float(t.get('strength') or 0), 1)
            entry = {'topic': name, 'attempts': max(attempts, solved), 'solved': solved, 'mastery_pct': strength}
            if strength >= 65.0:
                strengths.append(entry)
            else:
                weaknesses.append(entry)
    except Exception as exc:
        logger.warning('Failed to load practice topic mastery for user %s: %s', user_id, exc)

    # Merge institutional ConceptMastery when present
    try:
        from app.models.knowledge import ConceptMastery
        rows = ConceptMastery.query.filter_by(student_id=user_id).all()
        for m in rows:
            name = str(m.concept or 'General')
            if name.lower() in seen_topics:
                continue
            seen_topics.add(name.lower())
            attempts = int(getattr(m, 'experiment_count', 0) or 0)
            score = round(float(m.mastery_score or 0), 1)
            if attempts == 0:
                unexplored.append({'topic': name, 'attempts': 0, 'solved': 0, 'mastery_pct': 0.0})
            elif score >= 65.0:
                strengths.append({'topic': name, 'attempts': attempts, 'solved': None, 'mastery_pct': score})
            else:
                weaknesses.append({'topic': name, 'attempts': attempts, 'solved': None, 'mastery_pct': score})
    except Exception as exc:
        logger.warning('Failed to load ConceptMastery for user %s: %s', user_id, exc)

    strengths.sort(key=lambda x: -x['mastery_pct'])
    weaknesses.sort(key=lambda x: x['mastery_pct'])
    return strengths, weaknesses, unexplored


def companion_analyze_learning_behavior(
    user_id: str | None = None,
    institution_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Analyze BOTH institutional CodeAttempt and PracticeSubmission habits, speed, errors, and topic mastery."""
    uid = _resolve_user_id(user_id)
    if not uid:
        return {'error': 'Unable to determine authenticated user_id.'}

    from app.models.practice import PracticeSubmission, Problem, StudentXP

    now = datetime.utcnow()
    cutoff_7d = now - timedelta(days=7)
    cutoff_14d = now - timedelta(days=14)

    error_counter: Counter[str] = Counter()
    exec_times_ms: list[int] = []
    attempts_to_first_ac: list[int] = []
    recent_7d = 0
    prior_7d = 0
    practice_total = 0
    practice_accepted = 0
    lab_total = 0
    lab_accepted = 0

    # 1. PracticeSubmission analysis
    p_subs = (
        PracticeSubmission.query
        .filter_by(student_id=uid, is_run=False)
        .order_by(PracticeSubmission.submitted_at.asc())
        .limit(400)
        .all()
    )
    prob_attempt_seq: dict[str, int] = defaultdict(int)
    prob_first_ac_recorded: set[str] = set()
    for s in p_subs:
        practice_total += 1
        pid = s.problem_id
        prob_attempt_seq[pid] += 1
        if s.time_ms is not None and s.time_ms >= 0:
            exec_times_ms.append(int(s.time_ms))
        if s.submitted_at:
            if s.submitted_at >= cutoff_7d:
                recent_7d += 1
            elif s.submitted_at >= cutoff_14d:
                prior_7d += 1
        is_acc = (s.status or '').strip().lower() == 'accepted'
        if is_acc:
            practice_accepted += 1
            if pid not in prob_first_ac_recorded:
                prob_first_ac_recorded.add(pid)
                attempts_to_first_ac.append(prob_attempt_seq[pid])
        else:
            cat = _classify_error_category(
                s.status,
                getattr(s, 'stderr', '') or '',
                getattr(s, 'compile_output', '') or '',
            )
            error_counter[cat] += 1

    # 2. Institutional CodeAttempt analysis
    try:
        from app.models.submission import CodeAttempt
        c_atts = (
            CodeAttempt.query
            .filter_by(student_id=uid)
            .order_by(CodeAttempt.submitted_at.asc())
            .limit(300)
            .all()
        )
        exp_attempt_seq: dict[str, int] = defaultdict(int)
        exp_first_ac_recorded: set[str] = set()
        for a in c_atts:
            lab_total += 1
            eid = a.experiment_id
            exp_attempt_seq[eid] += 1
            if a.execution_time_ms is not None and a.execution_time_ms >= 0:
                exec_times_ms.append(int(a.execution_time_ms))
            if a.submitted_at:
                if a.submitted_at >= cutoff_7d:
                    recent_7d += 1
                elif a.submitted_at >= cutoff_14d:
                    prior_7d += 1
            tc_total = int(a.test_cases_total or 0)
            tc_passed = int(a.test_cases_passed or 0)
            status_ok = (a.compile_status or '').strip().lower() in ('success', 'accepted', '')
            is_full_pass = status_ok and (tc_total > 0 and tc_passed >= tc_total)
            if is_full_pass:
                lab_accepted += 1
                if eid not in exp_first_ac_recorded:
                    exp_first_ac_recorded.add(eid)
                    attempts_to_first_ac.append(exp_attempt_seq[eid])
            else:
                if not status_ok:
                    cat = _classify_error_category(a.compile_status, a.stderr, a.compile_output)
                else:
                    cat = 'Wrong Answer / Edge Cases'
                error_counter[cat] += 1
    except Exception as exc:
        logger.warning('Failed to analyze lab CodeAttempts for user %s: %s', uid, exc)

    # Fallback topic breakdown from practice submissions if analytics returned nothing
    strengths, weaknesses, unexplored = _load_learner_topic_buckets(uid)
    if not strengths and not weaknesses and p_subs:
        p_ids = list({s.problem_id for s in p_subs if s.problem_id})
        pmap = {p.id: p for p in Problem.query.filter(Problem.id.in_(p_ids)).all()} if p_ids else {}
        t_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s in p_subs:
            p = pmap.get(s.problem_id)
            t_name = (getattr(p, 'nexlab_topic', None) or 'General') if p else 'General'
            t_stats[t_name][0] += 1
            if (s.status or '').lower() == 'accepted':
                t_stats[t_name][1] += 1
        for t_name, (tot, acc) in t_stats.items():
            pct = round((acc / max(tot, 1)) * 100.0, 1)
            entry = {'topic': t_name, 'attempts': tot, 'solved': acc, 'mastery_pct': pct}
            if pct >= 65.0:
                strengths.append(entry)
            else:
                weaknesses.append(entry)
        strengths.sort(key=lambda x: -x['mastery_pct'])
        weaknesses.sort(key=lambda x: x['mastery_pct'])

    avg_attempts = round(sum(attempts_to_first_ac) / len(attempts_to_first_ac), 2) if attempts_to_first_ac else None
    avg_exec_ms = round(sum(exec_times_ms) / len(exec_times_ms), 1) if exec_times_ms else None
    median_exec_ms = round(float(statistics.median(exec_times_ms)), 1) if exec_times_ms else None

    if avg_attempts is None:
        solver_profile = 'getting-started'
    elif avg_attempts <= 1.6:
        solver_profile = 'fast-solver'
    elif avg_attempts <= 3.0:
        solver_profile = 'balanced-builder'
    else:
        solver_profile = 'careful-debugger'

    if recent_7d > prior_7d:
        momentum = 'accelerating'
    elif recent_7d < prior_7d:
        momentum = 'cooling'
    else:
        momentum = 'steady'

    total_errors = sum(error_counter.values())
    error_taxonomy = [
        {
            'category': cat,
            'count': cnt,
            'percentage': round((cnt / total_errors) * 100.0, 1) if total_errors else 0.0,
        }
        for cat, cnt in error_counter.most_common()
    ]

    xp = StudentXP.query.filter_by(student_id=uid).first()
    tips: list[str] = []
    if error_taxonomy:
        dom = error_taxonomy[0]['category']
        if 'Wrong Answer' in dom:
            tips.append('Before submitting, dry-run 3 edge cases (empty input, duplicates, boundary values) to cut Wrong Answers.')
        elif 'Time Limit' in dom:
            tips.append('Spot nested loops early and check if a hash map, prefix sum, or sliding window reduces O(n²) to O(n).')
        elif 'RuntimeError' in dom:
            tips.append('Guard array indices and None/null checks at the top of helper functions before diving into core logic.')
        elif 'SyntaxError' in dom or 'Compilation' in dom:
            tips.append('Do a quick read-through for unmatched brackets, colons, indentation, and variable names before running.')
    if weaknesses:
        tips.append(f"Target your top genuine weak topic next: '{weaknesses[0]['topic']}' ({weaknesses[0]['mastery_pct']}% mastery).")
    if momentum == 'cooling':
        tips.append('Your 7-day volume dipped compared to the prior week — try one quick 10-minute Easy problem today to rebuild momentum.')
    elif not tips:
        tips.append('Great consistency! Mix in one Medium problem slightly outside your comfort zone to accelerate growth.')

    total_attempts_all = practice_total + lab_total
    total_accepted_all = practice_accepted + lab_accepted

    return {
        'kpis': {
            'total_attempts': total_attempts_all,
            'practice_attempts': practice_total,
            'lab_attempts': lab_total,
            'overall_accuracy_pct': round((total_accepted_all / total_attempts_all) * 100.0, 1) if total_attempts_all else 0.0,
            'avg_attempts_to_first_ac': avg_attempts,
            'avg_execution_time_ms': avg_exec_ms,
            'median_execution_time_ms': median_exec_ms,
            'solver_profile': solver_profile,
            'recent_7d_attempts': recent_7d,
            'prior_7d_attempts': prior_7d,
            'momentum': momentum,
            'total_xp': int(xp.total_xp or 0) if xp else 0,
            'streak_days': int(xp.streak_days or 0) if xp else 0,
        },
        'error_taxonomy': error_taxonomy,
        'charts': {
            'error_bar_series': [
                {'label': e['category'], 'value': e['count'], 'pct': e['percentage']}
                for e in error_taxonomy
            ],
            'velocity_bar_series': [
                {'label': 'Prior 7 Days', 'value': prior_7d},
                {'label': 'Recent 7 Days', 'value': recent_7d},
            ],
            'topic_mastery_series': [
                {'label': t['topic'], 'value': t['mastery_pct']}
                for t in (strengths[:4] + weaknesses[:4])
            ],
        },
        'true_strengths': strengths[:5],
        'genuine_weaknesses': weaknesses[:5],
        'unexplored_topics': unexplored[:6],
        'coaching_tips': tips,
    }


_TEASE_LIBRARY = [
    {
        'key': 'off_by_one',
        'topics': ('array', 'loop', 'binary search', 'string', 'wrong answer'),
        'difficulty': 'easy',
        'tease_hook': "Think you've tamed loops? Bet you miss this classic off-by-one trap in 5 seconds!",
        'challenge_prompt': 'What does this function print when called with `nums = [10, 20, 30]`?',
        'code_snippet': (
            "def sum_all(nums):\n"
            "    total = 0\n"
            "    for i in range(len(nums) - 1):\n"
            "        total += nums[i]\n"
            "    return total\n"
            "print(sum_all([10, 20, 30]))"
        ),
        'options': ['A) 60', 'B) 30', 'C) IndexError', 'D) 50'],
        'hidden_hint': 'Look closely at what `range(len(nums) - 1)` stops BEFORE.',
        'learning_goal': 'Spot off-by-one upper bounds (`range(n - 1)` skips index `n - 1`).',
    },
    {
        'key': 'mutable_default',
        'topics': ('python', 'function', 'runtime', 'list', 'edge'),
        'difficulty': 'medium',
        'tease_hook': "Python loves playing practical jokes on confident coders. Ready for one?",
        'challenge_prompt': 'What does the SECOND call `append_item(2)` return?',
        'code_snippet': (
            "def append_item(x, bucket=[]):\n"
            "    bucket.append(x)\n"
            "    return bucket\n\n"
            "append_item(1)\n"
            "print(append_item(2))"
        ),
        'options': ['A) [2]', 'B) [1, 2]', 'C) [1]', 'D) TypeError'],
        'hidden_hint': 'Default argument objects in Python are created ONCE at function definition time, not on every call.',
        'learning_goal': 'Avoid mutable default arguments (`def f(x, bucket=None):`).',
    },
    {
        'key': 'recursion_base_case',
        'topics': ('recursion', 'tree', 'dfs', 'dp', 'dynamic'),
        'difficulty': 'medium',
        'tease_hook': "Recursion feels magical… right until your call stack blows up! Catch the bug?",
        'challenge_prompt': 'What happens when you call `countdown(3)`?',
        'code_snippet': (
            "def countdown(n):\n"
            "    if n == 1:\n"
            "        return 'Go!'\n"
            "    return countdown(n - 2)\n"
            "print(countdown(3))  # then try countdown(4)"
        ),
        'options': [
            'A) Both return Go!',
            'B) countdown(3) returns Go!, countdown(4) hits RecursionError',
            'C) countdown(3) hits RecursionError',
            'D) Both return None',
        ],
        'hidden_hint': 'Trace `n = 4 -> 2 -> 0 -> -2 -> ...`. Does it ever equal `1`?',
        'learning_goal': 'Always use inequality base cases (`n <= 1`) when decrementing by more than 1.',
    },
    {
        'key': 'sql_null_trap',
        'topics': ('sql', 'database', 'null'),
        'difficulty': 'easy',
        'tease_hook': "SQL NULLs break more dashboards than typos. Think you're immune?",
        'challenge_prompt': 'Which rows are returned by `WHERE bonus != 500` when `bonus` values are `[500, 1000, NULL]`?',
        'code_snippet': (
            "SELECT employee_id, bonus\n"
            "FROM employees\n"
            "WHERE bonus != 500;"
        ),
        'options': [
            'A) 1000 and NULL',
            'B) Only 1000',
            'C) Only NULL',
            'D) 500, 1000, and NULL',
        ],
        'hidden_hint': 'In SQL three-valued logic, `NULL != 500` evaluates to `UNKNOWN`, not `TRUE`.',
        'learning_goal': 'Handle NULL explicitly with `IS NULL` / `IS NOT NULL` or `COALESCE`.',
    },
    {
        'key': 'tle_quadratic',
        'topics': ('tle', 'time limit', 'hash', 'complexity', 'performance', 'medium', 'hard'),
        'difficulty': 'medium',
        'tease_hook': "This passes sample tests in 1ms—and crashes on judge test #47! Why?",
        'challenge_prompt': 'What is the hidden time complexity bottleneck when `n = 100_000`?',
        'code_snippet': (
            "def has_duplicates(nums):\n"
            "    seen = []\n"
            "    for x in nums:\n"
            "        if x in seen:\n"
            "            return True\n"
            "        seen.append(x)\n"
            "    return False"
        ),
        'options': [
            'A) O(n) — totally fine',
            'B) O(n²) because `x in list` is linear scan',
            'C) O(n log n)',
            'D) MemoryError from append',
        ],
        'hidden_hint': 'Check the type of `seen` — changing one character pair drops it from O(n²) to O(n).',
        'learning_goal': 'Use `set()` instead of `list` for repeated membership checks.',
    },
]


def companion_interactive_tease_and_challenge(
    topic: str = '',
    difficulty: str = 'adaptive',
    user_id: str | None = None,
    institution_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Generate a playful, targeted micro-challenge tailored to the learner's weak topic or top error pattern."""
    uid = _resolve_user_id(user_id)
    target_topic = (topic or '').strip().lower()
    detected_context = ''

    if not target_topic and uid:
        behavior = companion_analyze_learning_behavior(user_id=uid, institution_id=institution_id)
        weak = behavior.get('genuine_weaknesses') or []
        errs = behavior.get('error_taxonomy') or []
        if weak:
            target_topic = str(weak[0]['topic']).lower()
            detected_context = f"weak topic '{weak[0]['topic']}'"
        elif errs:
            target_topic = str(errs[0]['category']).lower()
            detected_context = f"frequent error '{errs[0]['category']}'"

    chosen = _TEASE_LIBRARY[0]
    if target_topic:
        for item in _TEASE_LIBRARY:
            if any(k in target_topic or target_topic in k for k in item['topics']):
                chosen = item
                break

    resolved_diff = chosen['difficulty'] if difficulty in ('', 'adaptive', None) else str(difficulty).lower()

    return {
        'topic_focus': topic or detected_context or 'Bug Hunting & Edge Cases',
        'difficulty': resolved_diff,
        'tease_hook': chosen['tease_hook'],
        'challenge_prompt': chosen['challenge_prompt'],
        'code_snippet': chosen['code_snippet'],
        'options': chosen['options'],
        'hidden_hint': chosen['hidden_hint'],
        'learning_goal': chosen['learning_goal'],
        'interactive_type': 'bug_hunt_mcq',
    }


def companion_generate_dynamic_study_sheet(
    topic: str = '',
    focus: str = 'weak_areas',
    user_id: str | None = None,
    institution_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Generate a personalized study sheet with 6 tailored flashcards, mental models, traps, and a 3-step drill."""
    uid = _resolve_user_id(user_id)
    weak_names: list[str] = []
    err_names: list[str] = []
    if uid:
        behavior = companion_analyze_learning_behavior(user_id=uid, institution_id=institution_id)
        weak_names = [w['topic'] for w in (behavior.get('genuine_weaknesses') or [])[:3]]
        err_names = [e['category'] for e in (behavior.get('error_taxonomy') or [])[:2]]

    primary_topic = (topic or '').strip() or (weak_names[0] if weak_names else 'Core Data Structures & Problem Solving')
    secondary_topic = weak_names[1] if len(weak_names) > 1 else 'Edge-Case Debugging'
    top_error = err_names[0] if err_names else 'Wrong Answer / Edge Cases'

    flashcards = [
        {
            'front': f"What is the #1 mental model for solving {primary_topic} problems?",
            'back': f"Identify the invariant/state first on a 3-element example, then choose the minimal data structure that maintains it cleanly.",
        },
        {
            'front': f"Which input shapes most often break {primary_topic} solutions?",
            'back': "Empty input, single-element input, all duplicates, negative/zero values, and maximum constraint size (N ≥ 10⁵).",
        },
        {
            'front': f"How do you systematically eliminate '{top_error}' errors?",
            'back': "Trace the first failing edge case line-by-line, verify loop bounds and None/null guards, and check time complexity before re-submitting.",
        },
        {
            'front': "When should you swap a nested loop for a Hash Map / Set?",
            'back': "Whenever the inner loop searches for existence, complement, or frequency — turns O(n²) into O(n) average time.",
        },
        {
            'front': f"What is the time/space trade-off to watch in {secondary_topic}?",
            'back': "Caching or auxiliary structures reduce repeated work from exponential/quadratic down to linear, usually costing O(n) memory.",
        },
        {
            'front': "Before pressing Submit, what is the 30-second sanity checklist?",
            'back': "1) Base/empty cases handled? 2) Off-by-one loop bounds verified? 3) Return type/format exact? 4) Complexity fits N?",
        },
    ]

    mental_models = [
        f"Start Concrete → Abstract ({primary_topic}): Hand-trace 1 normal + 1 tiny edge case before writing loop code.",
        "Invariant-Driven Coding: Write down what must stay true at the end of every loop iteration.",
        "Complexity Budget: n ≤ 10³ allows O(n²); n ≤ 10⁵ demands O(n log n) or O(n).",
    ]

    traps_to_avoid = [
        f"Ignoring your dominant error pattern ({top_error}) by blindly tweaking code instead of tracing state.",
        "Mutating a list/collection while iterating directly over it.",
        "Confusing `range(len(a) - 1)` with `range(len(a))` (off-by-one skips the last element).",
        "Using `list` instead of `set` for repeated membership lookups.",
    ]

    practice_drill = [
        {'step': 1, 'goal': f"Warm-up ({primary_topic})", 'action': f"Solve 1 Easy {primary_topic} problem focusing strictly on first-try accuracy (dry-run before submitting)."},
        {'step': 2, 'goal': f"Trap Check ({top_error})", 'action': f"Write 3 adversarial test cases (empty, duplicates, max/boundary) against your own code before running the judge."},
        {'step': 3, 'goal': "Stretch & Consolidate", 'action': f"Attempt 1 Medium problem combining {primary_topic} with {secondary_topic}; explain your complexity out loud."},
    ]

    return {
        'topic': primary_topic,
        'focus': focus,
        'personalized_for_weak_topics': weak_names,
        'dominant_error_addressed': top_error,
        'flashcards': flashcards,
        'flashcard_count': len(flashcards),
        'mental_models': mental_models,
        'common_traps': traps_to_avoid,
        'practice_drill_sequence': practice_drill,
    }


def companion_explain_practice_or_lab_error(
    error_message: str = '',
    code: str = '',
    problem_title: str = '',
    user_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Classify root cause of a lab/practice error, point to exact line/concept, and give a guided fix without spoiling answers."""
    uid = _resolve_user_id(user_id)
    err_text = (error_message or '').strip()
    code_text = (code or '').strip()
    title = (problem_title or '').strip()

    # If caller didn't paste an error, fetch latest non-accepted lab/practice error for this user
    if not err_text and uid:
        try:
            from app.models.submission import CodeAttempt
            att = (
                CodeAttempt.query.filter_by(student_id=uid)
                .order_by(CodeAttempt.submitted_at.desc())
                .first()
            )
            if att and ((att.stderr or att.compile_output or '').strip()):
                err_text = (att.stderr or att.compile_output or '').strip()
                if not code_text and isinstance(att.files, dict) and att.files:
                    code_text = str(next(iter(att.files.values())))
                if not title:
                    from app.models.experiment import Experiment
                    exp = db.session.get(Experiment, att.experiment_id)
                    title = exp.title if exp else 'Latest Lab Attempt'
        except Exception as exc:
            logger.warning('Failed to fetch latest CodeAttempt for user %s: %s', uid, exc)

    if not err_text and not code_text:
        return {
            'error': 'Please provide an error_message or code snippet (no recent failing attempt with stderr was found).',
        }

    category = _classify_error_category('', err_text, '')
    line_match = re.search(r'(?:line\s+|:)(\d+)', err_text, re.IGNORECASE)
    line_number = int(line_match.group(1)) if line_match else None
    code_line = None
    if line_number and code_text:
        code_lines = code_text.splitlines()
        if 1 <= line_number <= len(code_lines):
            code_line = code_lines[line_number - 1].strip()

    el = err_text.lower()
    if 'indexerror' in el or 'outofbounds' in el:
        why = 'Your code accessed an index that is outside the valid range `0 .. len(seq) - 1`.'
        strategy = 'Check loop limits (`< n` instead of `<= n`), empty list guards, and expressions like `arr[i + 1]` on the final iteration.'
    elif 'keyerror' in el:
        why = 'You tried to look up a dictionary/map key that has not been inserted yet.'
        strategy = 'Use `.get(key, default)`, check `if key in d:`, or initialize with `collections.defaultdict`.'
    elif 'zerodivision' in el:
        why = 'A denominator evaluated to `0` at runtime.'
        strategy = 'Guard every division/modulo with `if denom == 0:` before computing the quotient.'
    elif 'none' in el and 'attribute' in el or 'nullpointer' in el:
        why = 'You dereferenced a variable holding `None` / `null` (common at list tails, tree leaves, or failed lookups).'
        strategy = 'Add an explicit `if node is None:` base/guard check before accessing fields or methods.'
    elif 'typeerror' in el:
        why = 'An operation received an incompatible value type (e.g., adding `str` and `int`, or calling a non-function).'
        strategy = 'Inspect the exact types of operands on the failing line and convert explicitly (`int()`, `str()`, etc.) only where safe.'
    elif 'recursionerror' in el or 'stack overflow' in el:
        why = 'Recursion never hit its stopping condition, exhausting the call stack.'
        strategy = 'Verify that every recursive call strictly shrinks the problem toward a reachable base case.'
    elif 'syntaxerror' in el or 'indentationerror' in el:
        why = 'The parser could not read the code structure (missing colon, unmatched quote/bracket, or inconsistent indentation).'
        strategy = 'Check the reported line AND the line immediately above it for unclosed `(`, `[`, `{`, quotes, or missing `:`.'
    elif 'time limit' in el or 'tle' in el or 'timed out' in el:
        why = 'Your algorithm did too many operations for the largest test cases.'
        strategy = 'Replace nested scans with a hash map/set, prefix sums, sorting + two pointers, or memoization.'
    elif 'compile' in el or category == 'Compilation Error':
        why = 'The compiler rejected a syntax, type, or missing-symbol declaration before execution.'
        strategy = 'Fix the FIRST reported compiler error first — later errors are often cascading side effects.'
    else:
        why = 'Your code ran or failed assertions in a way that did not match expected output for at least one edge case.'
        strategy = 'Dry-run your code on the smallest failing test case, print intermediate state, and verify boundary conditions.'

    return {
        'problem_title': title or 'Code Error',
        'error_category': category,
        'reported_line': line_number,
        'suspect_code_line': code_line,
        'why_it_happened': why,
        'guided_fix_strategy': strategy,
        'spoiler_free': True,
        'raw_error_excerpt': err_text[:300],
    }


def companion_get_certificates_and_achievements(
    user_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Return unified XP, streak, level, badges, and earned certificates for both students and platform users."""
    uid = _resolve_user_id(user_id)
    if not uid:
        return {'error': 'Unable to determine authenticated user_id.'}

    from app.models.practice import StudentXP, StudentBadge
    xp = StudentXP.query.filter_by(student_id=uid).first()
    badges = StudentBadge.query.filter_by(student_id=uid).order_by(StudentBadge.earned_at.desc()).all()

    certs_out = []
    try:
        from app.models.certificates import IssuedCertificate
        certs = (
            IssuedCertificate.query.filter_by(user_id=uid)
            .order_by(IssuedCertificate.issued_at.desc())
            .limit(20)
            .all()
        )
        certs_out = [
            {
                'certificate_code': c.certificate_code,
                'course_title': c.course_title,
                'status': c.status,
                'issued_at': c.issued_at.isoformat() if c.issued_at else None,
                'verify_url': f'/verify/{c.certificate_code}',
            }
            for c in certs
        ]
    except Exception as exc:
        logger.warning('Failed to load IssuedCertificate rows for user %s: %s', uid, exc)

    return {
        'xp_profile': {
            'total_xp': int(xp.total_xp or 0) if xp else 0,
            'level': int(xp.level or 1) if xp else 1,
            'level_name': xp.level_name if xp else 'Newcomer',
            'streak_days': int(xp.streak_days or 0) if xp else 0,
            'problems_solved': int(xp.problems_solved or 0) if xp else 0,
            'easy_solved': int(xp.easy_solved or 0) if xp else 0,
            'medium_solved': int(xp.medium_solved or 0) if xp else 0,
            'hard_solved': int(xp.hard_solved or 0) if xp else 0,
        },
        'badges_count': len(badges),
        'badges': [b.to_dict() for b in badges],
        'certificates_count': len(certs_out),
        'certificates': certs_out,
        'progress_url': '/practice/progress',
    }


def companion_creator_workspace_summary(
    user_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Summarize a platform user's Creator Workspace: authored PersonalCourses, lesson counts, and publish status."""
    uid = _resolve_user_id(user_id)
    if not uid:
        return {'error': 'Unable to determine authenticated user_id.'}

    courses_out = []
    published_count = 0
    draft_count = 0
    total_lessons = 0

    try:
        from app.models.creator import PersonalCourse
        courses = (
            PersonalCourse.query.filter_by(creator_user_id=uid)
            .order_by(PersonalCourse.updated_at.desc())
            .all()
        )
        for c in courses:
            lesson_cnt = c.lessons.count()
            total_lessons += lesson_cnt
            if (c.status or '').lower() == 'published':
                published_count += 1
            else:
                draft_count += 1
            courses_out.append({
                'id': c.id,
                'title': c.title,
                'slug': c.slug,
                'language': c.language,
                'status': c.status,
                'published_version': int(c.published_version or 0),
                'lesson_count': lesson_cnt,
                'updated_at': c.updated_at.isoformat() if c.updated_at else None,
            })
    except Exception as exc:
        logger.warning('Failed to load PersonalCourse summary for user %s: %s', uid, exc)

    return {
        'total_courses': len(courses_out),
        'published_courses': published_count,
        'draft_courses': draft_count,
        'total_lessons': total_lessons,
        'enrollment_note': 'PersonalCourses are currently private creator-workspace courses (0 external enrollments).',
        'courses': courses_out,
    }


def _infer_edge_case_pattern(
    root_cause: str,
    status: str = '',
    stderr: str = '',
    compile_output: str = '',
    expected: str = '',
    actual: str = '',
    passed: int = 0,
    total: int = 0,
) -> tuple[str, str]:
    """Return (failing_edge_case_pattern, guided_next_question) without spoiling solution code."""
    blob = f'{status} {stderr} {compile_output}'.lower()
    exp_s = (expected or '').strip()
    act_s = (actual or '').strip()

    if root_cause == 'SyntaxError':
        line_match = re.search(r'(?:line\s+|:)(\d+)', f'{stderr}\n{compile_output}', re.IGNORECASE)
        line_hint = f' around line {line_match.group(1)}' if line_match else ''
        return (
            f'Syntax or indentation mismatch{line_hint} prevented execution before any test cases ran.',
            f'What punctuation, bracket, colon, or indentation rule is broken{line_hint}?',
        )
    if root_cause == 'Compilation Error':
        return (
            'Type, symbol, or declaration error during compilation.',
            'Which identifier or type in the compiler diagnostic is undeclared or mismatched with its function signature?',
        )
    if root_cause == 'Time Limit Exceeded':
        return (
            'Algorithmic complexity or non-terminating loop exceeded the execution time budget.',
            'Is there a nested loop or missing loop-termination update that grows too quickly as input size increases?',
        )
    if root_cause == 'RuntimeError/IndexError/NullPointer':
        if 'index' in blob or 'outofbounds' in blob or 'range' in blob:
            return (
                'Off-by-one or empty-container index access.',
                'When the input has 0 or 1 elements, or on the last loop iteration, what exact index are you accessing?',
            )
        if 'zerodivision' in blob or 'divide by zero' in blob:
            return (
                'Unprotected division by zero on a boundary input.',
                'What input makes your denominator equal to 0, and what should your function do in that case?',
            )
        if 'recursion' in blob or 'stack overflow' in blob:
            return (
                'Unbounded recursion or missing reachable base case.',
                'Does every recursive call strictly shrink the problem toward a base case that always terminates?',
            )
        if 'keyerror' in blob:
            return (
                'Dictionary/map lookup performed before checking key existence.',
                'Which key could be absent from your map on the failing input, and how could you guard or initialize it?',
            )
        return (
            'Unhandled runtime exception on a specific input path.',
            'Trace the variable values right before the exception line — which assumption about the input broke?',
        )

    # Wrong Answer / Output diff heuristics
    if exp_s and act_s:
        if exp_s.lower() == act_s.lower() and exp_s != act_s:
            return (
                'Case-sensitivity mismatch between expected and actual output.',
                'Should your output match exact letter casing, and where might case normalization be missing?',
            )
        if re.sub(r'\s+', '', exp_s) == re.sub(r'\s+', '', act_s):
            return (
                'Whitespace, trailing newline, or delimiter formatting mismatch.',
                'Compare spacing, commas, and newlines between your actual output and the expected format — where do they differ?',
            )
        try:
            exp_num, act_num = float(exp_s), float(act_s)
            if abs(exp_num - act_num) == 1:
                return (
                    'Off-by-one numeric result.',
                    'Why is your answer off by exactly 1? Check whether your loop bounds or initial counter should be inclusive or exclusive.',
                )
            if exp_num == -act_num and exp_num != 0:
                return (
                    'Sign inversion in calculation or comparison.',
                    'Your magnitude matches the expected answer with the opposite sign — which subtraction or condition is reversed?',
                )
        except (TypeError, ValueError):
            pass

    if total > 0 and passed > 0 and passed < total:
        return (
            f'Partial pass ({passed}/{total}): core happy path works, failing on boundary/hidden edge cases.',
            'What edge cases (empty input, single element, duplicates, negative values, or maximum constraints) have you not hand-traced yet?',
        )
    if total > 0 and passed == 0:
        return (
            'All test cases failed: likely a mismatch in input parsing, return value vs. print, or core invariant.',
            'Walk through the very first sample input line by line by hand — at which step does your state diverge from the expected result?',
        )
    return (
        'Output diverges from expected test result.',
        'Which assumption about the input ordering, uniqueness, or boundary condition might not hold on the failing test?',
    )


def learner_failing_test_diff_coach(
    submission_id: str | int | None = None,
    problem_id: str | int | None = None,
    experiment_id: str | None = None,
    user_id: str | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Inspect a learner's latest failed CodeAttempt or PracticeSubmission and return Socratic diff diagnostics.

    NEVER leaks full solution code or hidden test-case secrets.
    """
    uid = _resolve_user_id(user_id)
    if not uid:
        return {'error': 'Unable to determine authenticated user_id.'}

    from app.models.practice import PracticeSubmission, Problem

    sub_id_str = str(submission_id).strip() if submission_id is not None else ''
    prob_id_str = str(problem_id).strip() if problem_id is not None else ''
    exp_id_str = str(experiment_id).strip() if experiment_id else ''

    source_kind: str | None = None
    record_id: str | None = None
    title = ''
    language = ''
    compile_status = ''
    stderr = ''
    compile_output = ''
    passed = 0
    total = 0
    expected_sample = ''
    actual_sample = ''
    diff_summary = ''
    submitted_at_iso = None

    # 1. Try matching PracticeSubmission first if problem_id given or submission_id matches
    p_sub = None
    if sub_id_str:
        try:
            p_sub = PracticeSubmission.query.filter_by(id=sub_id_str, student_id=uid).first()
        except Exception as exc:
            logger.warning('Failed PracticeSubmission lookup by id=%s: %s', sub_id_str, exc)

    # 2. Try matching CodeAttempt by submission_id if not found in PracticeSubmission
    c_att = None
    if not p_sub and (sub_id_str or exp_id_str or not prob_id_str):
        try:
            from app.models.submission import CodeAttempt
            if sub_id_str:
                c_att = CodeAttempt.query.filter_by(id=sub_id_str, student_id=uid).first()
            elif exp_id_str:
                c_att = (
                    CodeAttempt.query.filter(
                        CodeAttempt.student_id == uid,
                        CodeAttempt.experiment_id == exp_id_str,
                        db.or_(
                            db.func.lower(db.func.coalesce(CodeAttempt.compile_status, '')) != 'success',
                            CodeAttempt.test_cases_passed < CodeAttempt.test_cases_total,
                            CodeAttempt.test_cases_total == 0,
                        ),
                    )
                    .order_by(CodeAttempt.submitted_at.desc())
                    .first()
                )
        except Exception as exc:
            logger.warning('Failed CodeAttempt lookup for user %s: %s', uid, exc)

    # 3. Fallback: latest failed PracticeSubmission (filtered by problem_id/slug when provided)
    if not p_sub and not c_att:
        try:
            q = PracticeSubmission.query.filter(
                PracticeSubmission.student_id == uid,
                db.func.lower(db.func.coalesce(PracticeSubmission.status, '')) != 'accepted',
            )
            if prob_id_str:
                prob = Problem.query.filter(
                    db.or_(Problem.id == prob_id_str, Problem.slug == prob_id_str)
                ).first()
                if prob:
                    q = q.filter(PracticeSubmission.problem_id == prob.id)
                else:
                    q = q.filter(PracticeSubmission.problem_id == prob_id_str)
            p_sub = q.order_by(PracticeSubmission.submitted_at.desc()).first()
        except Exception as exc:
            logger.warning('Failed latest PracticeSubmission lookup for user %s: %s', uid, exc)

    # 4. Final fallback: latest failed CodeAttempt for this user
    if not p_sub and not c_att:
        try:
            from app.models.submission import CodeAttempt
            c_att = (
                CodeAttempt.query.filter(
                    CodeAttempt.student_id == uid,
                    db.or_(
                        db.func.lower(db.func.coalesce(CodeAttempt.compile_status, '')) != 'success',
                        CodeAttempt.test_cases_passed < CodeAttempt.test_cases_total,
                    ),
                )
                .order_by(CodeAttempt.submitted_at.desc())
                .first()
            )
        except Exception as exc:
            logger.warning('Failed fallback CodeAttempt lookup for user %s: %s', uid, exc)

    if not p_sub and not c_att:
        return {
            'found_failed_submission': False,
            'message': 'No recent failed submission or lab attempt was found for your account.',
            'spoiler_free': True,
        }

    if p_sub:
        source_kind = 'practice_submission'
        record_id = str(p_sub.id)
        language = str(p_sub.language or '')
        compile_status = str(p_sub.status or '')
        stderr = str(getattr(p_sub, 'stderr', None) or '')
        compile_output = str(getattr(p_sub, 'compile_output', None) or '')
        passed = int(p_sub.passed or 0)
        total = int(p_sub.total or 0)
        submitted_at_iso = p_sub.submitted_at.isoformat() if p_sub.submitted_at else None
        try:
            prob = db.session.get(Problem, p_sub.problem_id) if p_sub.problem_id else None
            title = prob.title if prob else 'Practice Problem'
        except Exception as exc:
            logger.warning('Failed Problem lookup for submission %s: %s', p_sub.id, exc)
            title = 'Practice Problem'
        if total > 0:
            diff_summary = f'Passed {passed}/{total} test cases (status: {compile_status}).'
        else:
            diff_summary = f'Submission finished with status: {compile_status}.'
    else:
        source_kind = 'code_attempt'
        record_id = str(c_att.id)
        language = str(c_att.language or '')
        compile_status = str(c_att.compile_status or '')
        stderr = str(getattr(c_att, 'stderr', None) or '')
        compile_output = str(getattr(c_att, 'compile_output', None) or '')
        passed = int(c_att.test_cases_passed or 0)
        total = int(c_att.test_cases_total or 0)
        submitted_at_iso = c_att.submitted_at.isoformat() if c_att.submitted_at else None
        try:
            from app.models.experiment import Experiment
            exp = db.session.get(Experiment, c_att.experiment_id) if c_att.experiment_id else None
            title = exp.title if exp else 'Lab Experiment'
        except Exception as exc:
            logger.warning('Failed Experiment lookup for attempt %s: %s', c_att.id, exc)
            title = 'Lab Experiment'

        # Safely extract a single visible/non-hidden test diff if recorded
        test_results = getattr(c_att, 'test_results', None)
        if isinstance(test_results, list):
            for tr in test_results:
                if isinstance(tr, dict) and not tr.get('passed') and not tr.get('is_hidden'):
                    expected_sample = str(tr.get('expected_output') or tr.get('expected') or '')[:300]
                    actual_sample = str(tr.get('actual_output') or tr.get('actual') or tr.get('stdout') or '')[:300]
                    break
        if not actual_sample and getattr(c_att, 'stdout', None):
            actual_sample = str(c_att.stdout)[:300]
        if total > 0:
            diff_summary = f'Passed {passed}/{total} test cases (compile_status: {compile_status or "unknown"}).'
        else:
            diff_summary = f'Lab attempt finished with compile_status: {compile_status or "unknown"}.'

    root_cause_category = _classify_error_category(compile_status, stderr, compile_output)
    edge_case_pattern, guided_next_question = _infer_edge_case_pattern(
        root_cause=root_cause_category,
        status=compile_status,
        stderr=stderr,
        compile_output=compile_output,
        expected=expected_sample,
        actual=actual_sample,
        passed=passed,
        total=total,
    )

    return {
        'found_failed_submission': True,
        'source_kind': source_kind,
        'submission_id': record_id,
        'title': title,
        'language': language,
        'submitted_at': submitted_at_iso,
        'compile_status': compile_status,
        'passed': passed,
        'total': total,
        'root_cause_category': root_cause_category,
        'failing_edge_case_pattern': edge_case_pattern,
        'guided_next_question': guided_next_question,
        'diff_summary': diff_summary,
        'stderr_excerpt': stderr[:500] if stderr else None,
        'compile_output_excerpt': compile_output[:500] if compile_output else None,
        'expected_vs_actual': (
            {'expected_excerpt': expected_sample or None, 'actual_excerpt': actual_sample or None}
            if (expected_sample or actual_sample)
            else None
        ),
        'spoiler_free': True,
        'socratic_rule': 'STRICT: Guide the learner using the root-cause category, edge-case pattern, and guided_next_question. NEVER output the full solution code.',
    }


# ── Exported Registries (matching role_tools.py tuple format) ────────────────

EXTRA_STUDENT_TOOLS = {
    'companion_analyze_learning_behavior': (
        companion_analyze_learning_behavior,
        'companion_analyze_learning_behavior() — Analyze my solving speed, attempt velocity, error taxonomy, strengths, genuine weaknesses, and unexplored topics across both labs and practice',
        'both',
    ),
    'companion_interactive_tease_and_challenge': (
        companion_interactive_tease_and_challenge,
        'companion_interactive_tease_and_challenge(topic="", difficulty="adaptive") — Generate a playful bug-hunt or predict-the-output micro-challenge tailored to my weak topic or frequent error',
        'both',
    ),
    'companion_generate_dynamic_study_sheet': (
        companion_generate_dynamic_study_sheet,
        'companion_generate_dynamic_study_sheet(topic="", focus="weak_areas") — Generate personalized flashcards, mental models, traps to avoid, and a 3-step practice drill from my real data',
        'both',
    ),
    'companion_explain_practice_or_lab_error': (
        companion_explain_practice_or_lab_error,
        'companion_explain_practice_or_lab_error(error_message="", code="", problem_title="") — Explain root cause, line/concept, and guided fix strategy for any lab or practice error without spoiling answers',
        'both',
    ),
    'companion_get_certificates_and_achievements': (
        companion_get_certificates_and_achievements,
        'companion_get_certificates_and_achievements() — View my unified XP, level, streak, badges, and earned NexLab certificates',
        'both',
    ),
    'learner_failing_test_diff_coach': (
        learner_failing_test_diff_coach,
        'learner_failing_test_diff_coach(submission_id?, problem_id?, experiment_id?) — Inspect my latest failed CodeAttempt or PracticeSubmission and return Socratic root-cause, edge-case pattern, and guided diff hints without leaking solution code',
        'both',
    ),
}

EXTRA_PLATFORM_USER_TOOLS = {
    **EXTRA_STUDENT_TOOLS,
    'companion_creator_workspace_summary': (
        companion_creator_workspace_summary,
        'companion_creator_workspace_summary() — Summarize my authored Creator Workspace courses, lesson counts, and publish status',
        'both',
    ),
}
