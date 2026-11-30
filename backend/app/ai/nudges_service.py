"""
Proactive Event-Driven Nudges Service (`backend/app/ai/nudges_service.py`).

Generates role-scoped, live telemetry-driven nudges surfaced as clickable chips
in the AI Harness panel:
  - Instructor: >30% section error cluster or ungraded submissions queue
  - Institution Admin: >=85% seat/AI quota utilization or budget alert
  - Student: upcoming lab/exam pre-lab refresher or error-pattern coaching
  - Platform Admin: pending governance/ticket/upgrade queue
  - Platform User (Direct Learner): today's Daily Challenge / streak & weak-topic nudge
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_

log = logging.getLogger(__name__)

_NUDGES_CACHE_TTL_SECONDS = 60.0
_NUDGES_CACHE_MAX_ENTRIES = 512
_nudges_cache: dict[tuple[str, str, str | None], tuple[float, list[dict[str, Any]]]] = {}
_nudges_cache_lock = threading.Lock()


def clear_nudges_cache() -> None:
    """Clear the in-process nudges TTL cache."""
    with _nudges_cache_lock:
        _nudges_cache.clear()


def _cache_get(key: tuple[str, str, str | None]) -> list[dict[str, Any]] | None:
    now = time.monotonic()
    with _nudges_cache_lock:
        entry = _nudges_cache.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if now >= expires_at:
            _nudges_cache.pop(key, None)
            return None
        return [dict(item) for item in value]


def _cache_set(key: tuple[str, str, str | None], value: list[dict[str, Any]]) -> None:
    now = time.monotonic()
    with _nudges_cache_lock:
        if len(_nudges_cache) >= _NUDGES_CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _nudges_cache.items() if now >= exp]
            for k in expired:
                _nudges_cache.pop(k, None)
            if len(_nudges_cache) >= _NUDGES_CACHE_MAX_ENTRIES:
                oldest_key = min(_nudges_cache.items(), key=lambda kv: kv[1][0])[0]
                _nudges_cache.pop(oldest_key, None)
        _nudges_cache[key] = (now + _NUDGES_CACHE_TTL_SECONDS, [dict(item) for item in value])


def get_role_nudges(
    *,
    user_id: str,
    role: str,
    institution_id: str | None = None,
) -> list[dict[str, Any]]:
    role_key = 'admin' if role == 'platform_admin' else (role or 'student').lower().strip()
    cache_key = (str(user_id or ''), role_key, institution_id)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    nudges: list[dict[str, Any]] = []
    try:
        if role_key == 'instructor':
            nudges.extend(_instructor_nudges(user_id, institution_id))
        elif role_key == 'institution_admin':
            nudges.extend(_institution_admin_nudges(institution_id))
        elif role_key == 'student':
            nudges.extend(_student_nudges(user_id, institution_id))
        elif role_key == 'admin':
            nudges.extend(_platform_admin_nudges())
        elif role_key == 'platform_user':
            nudges.extend(_platform_user_nudges(user_id))
    except Exception:
        log.exception("[nudges] failed generating nudges for user=%s role=%s institution=%s",
                      user_id, role_key, institution_id)

    # Ensure every role always has at least 2 helpful, grounded quick nudges
    if not nudges:
        nudges.extend(_default_nudges_for_role(role_key))

    result = nudges[:4]
    _cache_set(cache_key, result)
    return result


def _instructor_nudges(user_id: str, institution_id: str | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    from app.models.experiment import Experiment
    from app.models.submission import CodeAttempt
    from app.models.grading import Grade

    # 1. Check recent submission error cluster (>30% failing)
    week_ago = datetime.utcnow() - timedelta(days=7)
    exp_q = Experiment.query
    if institution_id:
        exp_q = exp_q.filter_by(institution_id=institution_id)
    exps = exp_q.filter_by(instructor_id=user_id).limit(10).all()
    exp_ids = [e.id for e in exps]

    if exp_ids:
        total_attempts = CodeAttempt.query.filter(
            CodeAttempt.experiment_id.in_(exp_ids),
            CodeAttempt.submitted_at >= week_ago,
        ).count()
        failed_attempts = CodeAttempt.query.filter(
            CodeAttempt.experiment_id.in_(exp_ids),
            CodeAttempt.submitted_at >= week_ago,
            or_(CodeAttempt.compile_status.is_(None), CodeAttempt.compile_status != 'success'),
        ).count()
        if total_attempts >= 3 and (failed_attempts / total_attempts) >= 0.30:
            pct = int(round((failed_attempts / total_attempts) * 100))
            out.append({
                'id': 'instr_error_cluster',
                'severity': 'warning',
                'badge': f'{pct}% Error Cluster',
                'title': 'High student failure rate detected',
                'description': f'{failed_attempts} of {total_attempts} recent lab runs failed across your active experiments.',
                'prompt': 'Analyze common student errors across my sections and suggest targeted lab hints.',
            })

        # 2. Check ungraded submissions
        ungraded = Grade.query.filter(
            Grade.experiment_id.in_(exp_ids),
            Grade.final_grade.is_(None),
        ).count()
        if ungraded > 0:
            out.append({
                'id': 'instr_ungraded_queue',
                'severity': 'info',
                'badge': f'{ungraded} Ungraded',
                'title': 'Submissions waiting for grading',
                'description': f'{ungraded} lab submission(s) are ready for rubric review or bulk autograding.',
                'prompt': 'Review ungraded submissions and prepare a bulk autograde plan for my active lab.',
            })

    if not out:
        out.append({
            'id': 'instr_section_pulse',
            'severity': 'info',
            'badge': 'Section Pulse',
            'title': 'Check section analytics & error clusters',
            'description': 'Spot struggling students and top failure patterns before your next lab.',
            'prompt': 'Show my section analytics and highlight any common student errors.',
        })
    return out


def _institution_admin_nudges(institution_id: str | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not institution_id:
        return out

    from app.models.ai_usage import AIPolicy, AIUsageLog
    from app.ai.gate import get_budget_status, _tokens_used_this_month

    policy = AIPolicy.query.get(institution_id)
    budget = get_budget_status(institution_id)
    if budget.get('monthly_budget_usd') and budget.get('utilization_pct', 0) >= 80:
        out.append({
            'id': 'inst_budget_alert',
            'severity': 'warning',
            'badge': f"{budget['utilization_pct']:.0f}% AI Budget",
            'title': 'Monthly AI spend approaching cap',
            'description': f"${budget['spend_usd']:.2f} of ${budget['monthly_budget_usd']:.2f} used; auto-downgrade {'active' if budget.get('downgraded') else 'armed'}.",
            'prompt': 'Summarize our campus AI usage, top features, and cost optimization options.',
        })

    if policy and policy.monthly_token_quota and policy.monthly_token_quota > 0:
        used_m = _tokens_used_this_month(institution_id)
        pct = (used_m / policy.monthly_token_quota) * 100.0
        if pct >= 85:
            out.append({
                'id': 'inst_token_quota_alert',
                'severity': 'warning',
                'badge': f'{pct:.0f}% Token Quota',
                'title': 'Campus monthly AI token quota alert',
                'description': f'{used_m:,} / {policy.monthly_token_quota:,} tokens consumed this month.',
                'prompt': 'Generate a campus executive summary of AI quota usage and department adoption.',
            })

    out.append({
        'id': 'inst_exec_digest',
        'severity': 'info',
        'badge': 'Campus Pulse',
        'title': 'Review campus structure & accreditation metrics',
        'description': 'Audit departments, sections, and student grade distribution in one view.',
        'prompt': 'Inspect our campus academic structure and summarize grade analytics.',
    })
    return out


def _student_nudges(user_id: str, institution_id: str | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    from app.models.exam import Exam

    now = datetime.utcnow()
    soon = now + timedelta(days=7)
    try:
        q = Exam.query.filter(Exam.available_from >= now, Exam.available_from <= soon)
        if institution_id:
            q = q.filter(Exam.institution_id == institution_id)
        upcoming = q.order_by(Exam.available_from.asc()).first()
        if upcoming:
            out.append({
                'id': f'stu_upcoming_exam_{upcoming.id}',
                'severity': 'warning',
                'badge': 'Upcoming Exam',
                'title': f'Pre-lab refresher: {upcoming.title}',
                'description': 'Review key concepts and edge cases with Socratic flashcards before exam day.',
                'prompt': f'Create a concise pre-exam Socratic refresher and flashcards for "{upcoming.title}".',
            })
    except Exception:
        log.exception("[nudges] failed querying upcoming exams for user=%s institution=%s",
                      user_id, institution_id)

    out.append({
        'id': 'stu_learning_trends',
        'severity': 'info',
        'badge': 'Skill Coach',
        'title': 'Spot your top error patterns',
        'description': 'Analyze your recent lab runs and speed trends to level up faster.',
        'prompt': 'Analyze my learning trends, weak topics, and recent coding mistakes.',
    })
    return out


def _platform_admin_nudges() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        from app.models.support import SupportTicket
        open_tickets = SupportTicket.query.filter(SupportTicket.status.in_(['open', 'in_progress'])).count()
        if open_tickets > 0:
            out.append({
                'id': 'admin_open_tickets',
                'severity': 'warning',
                'badge': f'{open_tickets} Open Tickets',
                'title': 'Support & governance queue needs review',
                'description': f'{open_tickets} active support ticket(s) across institutions.',
                'prompt': 'List open platform incidents and support tickets prioritized by urgency.',
            })
    except Exception:
        log.exception("[nudges] failed querying open support tickets")

    out.append({
        'id': 'admin_platform_pulse',
        'severity': 'info',
        'badge': 'Platform Health',
        'title': 'Cross-tenant AI & tenant overview',
        'description': 'Inspect active institutions, billing upgrades, and runtime health.',
        'prompt': 'Show platform overview and list active institutions with health status.',
    })
    return out


def _platform_user_nudges(user_id: str) -> list[dict[str, Any]]:
    return [
        {
            'id': 'learner_daily_challenge',
            'severity': 'info',
            'badge': 'Daily Challenge',
            'title': 'Keep your coding streak alive',
            'description': 'Check today’s Daily Challenge and XP quest progress.',
            'prompt': 'Show my quests, daily challenge, and recommend my next practice problem.',
        },
        {
            'id': 'learner_weak_topics',
            'severity': 'info',
            'badge': 'Practice Coach',
            'title': 'Target your weakest algorithm topic',
            'description': 'Get a Socratic study plan tailored to your recent submissions.',
            'prompt': 'Analyze my practice stats and build a focused study plan for my weak topics.',
        },
    ]


def _default_nudges_for_role(role_key: str) -> list[dict[str, Any]]:
    defaults = {
        'instructor': [
            {
                'id': 'def_instr_analytics',
                'severity': 'info',
                'badge': 'Section Pulse',
                'title': 'Section analytics & common errors',
                'description': 'Review student error clusters and lab progress.',
                'prompt': 'Show my section analytics and common student errors.',
            }
        ],
        'institution_admin': [
            {
                'id': 'def_inst_structure',
                'severity': 'info',
                'badge': 'Campus Overview',
                'title': 'Inspect campus academic structure',
                'description': 'Review departments, batches, sections, and grades.',
                'prompt': 'Inspect our campus academic structure and grade analytics.',
            }
        ],
        'student': [
            {
                'id': 'def_stu_trends',
                'severity': 'info',
                'badge': 'Study Coach',
                'title': 'Review my learning trends',
                'description': 'See your speed, accuracy, and recommended practice.',
                'prompt': 'Analyze my learning trends and upcoming sessions.',
            }
        ],
        'admin': [
            {
                'id': 'def_admin_overview',
                'severity': 'info',
                'badge': 'Platform Ops',
                'title': 'Platform health & tenants',
                'description': 'Check active institutions, incidents, and billing.',
                'prompt': 'Show platform overview and list active institutions.',
            }
        ],
    }
    return defaults.get(role_key, _platform_user_nudges(''))
