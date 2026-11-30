"""
Async Background Execution Service for Heavy AI Harness Runs (`backend/app/ai/async_jobs.py`).

Executes long-running agentic workflows (bulk CSV import, bulk autograde,
multi-algorithm experiment suite, executive report export) in a background thread,
persisting step progress to `AIAsyncJob` and emitting live Socket.IO `ai:job_progress`
events to `user:{user_id}`.
"""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

from flask import current_app

from app.extensions import db, socketio
from app.models.admin_copilot import AIAsyncJob

log = logging.getLogger(__name__)

ALLOWED_JOB_TYPES = (
    'bulk_autograde',
    'bulk_csv_import',
    'experiment_suite',
    'report_export',
)

DEFAULT_MAX_WORKERS = max(1, int(os.environ.get('AI_ASYNC_JOB_MAX_WORKERS', '4') or '4'))
DEFAULT_JOB_TIMEOUT_SECONDS = max(30, int(os.environ.get('AI_ASYNC_JOB_TIMEOUT_SECONDS', '300') or '300'))
DEFAULT_MAX_ATTEMPTS = max(1, int(os.environ.get('AI_ASYNC_JOB_MAX_ATTEMPTS', '3') or '3'))
DEFAULT_BACKOFF_BASE_SECONDS = max(0.0, float(os.environ.get('AI_ASYNC_JOB_BACKOFF_BASE_SEC', '1.0') or '1.0'))
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"

_TRANSIENT_ERROR_KEYWORDS = (
    'timeout',
    'timed out',
    'connection',
    'temporarily unavailable',
    'rate limit',
    '429',
    '502',
    '503',
    '504',
    'deadlock',
    'lock timeout',
    'try again',
    'reset by peer',
    'broken pipe',
    'service unavailable',
)

_executor_lock = threading.Lock()
_executor: ThreadPoolExecutor | None = None
_cancel_lock = threading.Lock()
_cancelled_jobs: set[str] = set()


def _is_transient_error(exc: Exception) -> bool:
    """Return True if an exception is likely transient and safe to retry."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    try:
        from sqlalchemy.exc import OperationalError
        if isinstance(exc, OperationalError):
            return True
    except Exception:
        pass
    msg = str(exc or '').lower()
    return any(kw in msg for kw in _TRANSIENT_ERROR_KEYWORDS)


def _get_result_meta(job: AIAsyncJob) -> dict[str, Any]:
    return dict(job.result_payload) if isinstance(job.result_payload, dict) else {}


def _stamp_heartbeat(
    job: AIAsyncJob,
    *,
    worker_id: str,
    attempt_count: int,
    max_attempts: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = _get_result_meta(job)
    meta['worker_id'] = worker_id
    meta['attempt_count'] = attempt_count
    meta['max_attempts'] = max_attempts
    meta['last_heartbeat_at'] = datetime.utcnow().isoformat()
    if extra:
        meta.update(extra)
    job.result_payload = meta
    return meta


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=DEFAULT_MAX_WORKERS, thread_name_prefix='nexlab-ai-job')
        return _executor


def cancel_async_job(job_id: str) -> bool:
    """Request cancellation of a queued or running async harness job."""
    with _cancel_lock:
        _cancelled_jobs.add(job_id)
    job = AIAsyncJob.query.get(job_id)
    if not job:
        return False
    if job.status in ('completed', 'failed', 'cancelled'):
        return False
    job.status = 'cancelled'
    job.step_message = 'Cancelled by user request.'
    job.error_message = 'Job cancelled.'
    job.completed_at = datetime.utcnow()
    job.updated_at = datetime.utcnow()
    db.session.commit()
    _emit_job_progress(job)
    return True


def is_job_cancelled(job_id: str) -> bool:
    with _cancel_lock:
        if job_id in _cancelled_jobs:
            return True
    job = AIAsyncJob.query.get(job_id)
    return bool(job and job.status == 'cancelled')


def reap_stale_jobs(max_age_seconds: int = DEFAULT_JOB_TIMEOUT_SECONDS) -> int:
    """Mark stale running jobs stuck past max_age_seconds as failed using atomic CAS."""
    cutoff = datetime.utcnow() - timedelta(seconds=max_age_seconds)
    reaped = 0
    try:
        stale = (
            AIAsyncJob.query
            .filter(AIAsyncJob.status == 'running')
            .filter(AIAsyncJob.updated_at < cutoff)
            .all()
        )
        now = datetime.utcnow()
        reaped_jobs = []
        for job in stale:
            res = db.session.execute(
                db.update(AIAsyncJob)
                .where(
                    AIAsyncJob.id == job.id,
                    AIAsyncJob.status == 'running',
                    AIAsyncJob.updated_at < cutoff,
                )
                .values(
                    status='failed',
                    error_message=f'Job timed out after {max_age_seconds}s without progress.',
                    step_message=f'Failed: timed out after {max_age_seconds}s.',
                    completed_at=now,
                    updated_at=now,
                )
            )
            if res and res.rowcount == 1:
                reaped += 1
                reaped_jobs.append(job)
        if reaped:
            db.session.commit()
            for job in reaped_jobs:
                db.session.refresh(job)
                _emit_job_progress(job)
    except Exception as exc:
        log.debug('[ai.async_jobs] Stale job reaper skipped: %s', exc)
        db.session.rollback()
    return reaped


def _emit_job_progress(job: AIAsyncJob) -> None:
    try:
        payload = job.to_dict()
        socketio.emit('ai:job_progress', payload, room=f"user_{job.user_id}")
    except Exception:
        pass


def start_async_harness_job(
    *,
    user_id: str,
    institution_id: str | None,
    role: str,
    job_type: str,
    title: str,
    input_payload: dict[str, Any] | None = None,
) -> AIAsyncJob:
    clean_type = (job_type or 'report_export').strip().lower()
    if clean_type not in ALLOWED_JOB_TYPES:
        raise ValueError(f"Unsupported job_type '{clean_type}'. Allowed: {', '.join(ALLOWED_JOB_TYPES)}")

    payload_copy = dict(input_payload or {})
    redis_enabled = (
        os.environ.get('USE_REDIS', 'false').lower() == 'true'
        and os.environ.get('RUN_EXTERNAL_WORKER', 'false').lower() == 'true'
    )
    app_obj = current_app._get_current_object()
    if app_obj.config.get('TESTING'):
        payload_copy['queue_backend'] = 'inline_test'
    elif redis_enabled:
        payload_copy['queue_backend'] = 'redis_worker'
    else:
        payload_copy['queue_backend'] = 'thread_pool'

    job = AIAsyncJob(
        institution_id=institution_id,
        user_id=user_id,
        role='admin' if role == 'platform_admin' else role,
        job_type=clean_type,
        title=(title or clean_type.replace('_', ' ').title())[:250],
        status='queued',
        progress_pct=5,
        step_message='Job queued for background execution...',
        input_payload=payload_copy,
        result_payload={
            'attempt_count': 0,
            'max_attempts': DEFAULT_MAX_ATTEMPTS,
            'queue_backend': payload_copy['queue_backend'],
        },
    )
    db.session.add(job)
    db.session.commit()
    _emit_job_progress(job)

    job_id = job.id

    if app_obj.config.get('TESTING'):
        execute_ai_async_job(app_obj, job_id)
        db.session.expire_all()
        return AIAsyncJob.query.get(job_id) or job

    if redis_enabled:
        from app.services.background_jobs import _push_to_redis_queue
        if _push_to_redis_queue(job_id):
            return job
        # Redis enqueue failed -> mark fallback backend and run in bounded thread pool
        fallback_payload = dict(job.input_payload or {})
        fallback_payload['queue_backend'] = 'thread_pool'
        job.input_payload = fallback_payload
        meta = _get_result_meta(job)
        meta['queue_backend'] = 'thread_pool'
        job.result_payload = meta
        db.session.commit()

    _get_executor().submit(_run_job_worker, app_obj, job_id)
    return job


def _update_job(job: AIAsyncJob, *, status: str | None = None, pct: int | None = None, step: str | None = None) -> None:
    if status is not None:
        job.status = status
    if pct is not None:
        job.progress_pct = max(0, min(100, int(pct)))
    if step is not None:
        job.step_message = step[:250]
    job.updated_at = datetime.utcnow()
    db.session.commit()
    _emit_job_progress(job)


def _fail_job(job: AIAsyncJob, error_message: str) -> None:
    job.status = 'failed'
    job.error_message = (error_message or 'Unknown error')[:500]
    job.step_message = f'Failed: {job.error_message[:180]}'
    job.completed_at = datetime.utcnow()
    job.updated_at = datetime.utcnow()
    db.session.commit()
    _emit_job_progress(job)


def _check_abort(job: AIAsyncJob, deadline: float) -> bool:
    """Return True if job should abort (cancelled or timed out)."""
    if is_job_cancelled(job.id):
        return True
    if time.monotonic() >= deadline:
        _fail_job(job, f'Job exceeded timeout of {DEFAULT_JOB_TIMEOUT_SECONDS}s.')
        return True
    return False


def execute_ai_async_job(app_obj, job_id: str) -> bool:
    """
    Execute an AIAsyncJob with worker heartbeat metadata, cancellation checks,
    transient-error exponential backoff retry, and dead-letter marking.

    Returns True if the job completed successfully, False otherwise.
    """
    deadline = time.monotonic() + DEFAULT_JOB_TIMEOUT_SECONDS
    is_testing = bool(app_obj.config.get('TESTING'))

    with app_obj.app_context():
        try:
            while True:
                job = AIAsyncJob.query.get(job_id)
                if not job or job.status in ('cancelled', 'completed'):
                    return False
                if is_job_cancelled(job_id):
                    return False

                meta = _get_result_meta(job)
                max_attempts = max(1, int(meta.get('max_attempts') or DEFAULT_MAX_ATTEMPTS))
                attempt_count = int(meta.get('attempt_count') or 0) + 1
                queue_backend = (job.input_payload or {}).get('queue_backend') or meta.get('queue_backend') or 'thread_pool'

                if attempt_count > max_attempts:
                    _stamp_heartbeat(
                        job,
                        worker_id=WORKER_ID,
                        attempt_count=attempt_count - 1,
                        max_attempts=max_attempts,
                        extra={'dead_letter': True, 'queue_backend': queue_backend},
                    )
                    _fail_job(job, f'Exceeded max attempts ({max_attempts}); moved to dead-letter.')
                    return False

                try:
                    if _check_abort(job, deadline):
                        return False

                    _stamp_heartbeat(
                        job,
                        worker_id=WORKER_ID,
                        attempt_count=attempt_count,
                        max_attempts=max_attempts,
                        extra={'queue_backend': queue_backend},
                    )
                    _update_job(
                        job,
                        status='running',
                        pct=20,
                        step=f'Initializing scoped AI harness worker (attempt {attempt_count}/{max_attempts})...',
                    )

                    from app.models.user import User
                    requester = User.query.get(job.user_id)
                    def _norm_role(r: str | None) -> str:
                        val = (r or '').strip().lower()
                        return 'admin' if val == 'platform_admin' else val
                    stale_reason = None
                    if not requester:
                        stale_reason = 'Requester account no longer exists.'
                    elif not bool(getattr(requester, 'is_active', False)):
                        stale_reason = 'Requester account is inactive.'
                    elif bool(getattr(requester, 'is_suspended', False)):
                        stale_reason = 'Requester account is suspended.'
                    elif job.institution_id is not None and getattr(requester, 'institution_id', None) != job.institution_id:
                        stale_reason = 'Requester no longer belongs to the job institution.'
                    elif _norm_role(getattr(requester, 'role', None)) != _norm_role(job.role):
                        stale_reason = f'Requester role changed from "{job.role}" to "{getattr(requester, "role", None)}".'
                    if stale_reason:
                        _fail_job(job, f'Job aborted: {stale_reason}')
                        return False

                    from flask import g
                    g.user_id = job.user_id
                    g.institution_id = job.institution_id
                    g.role = job.role

                    from app.ai.gate import (
                        AIDisabled,
                        AIQuotaExceeded,
                        enforce_ai_policy_and_quota,
                        get_disabled_tools_for_role,
                    )
                    try:
                        enforce_ai_policy_and_quota(
                            'async_job',
                            institution_id=job.institution_id,
                            user_id=job.user_id,
                            role=job.role,
                        )
                    except (AIDisabled, AIQuotaExceeded) as policy_exc:
                        _stamp_heartbeat(
                            job,
                            worker_id=WORKER_ID,
                            attempt_count=attempt_count,
                            max_attempts=max_attempts,
                            extra={'dead_letter': False, 'queue_backend': queue_backend},
                        )
                        _fail_job(job, str(policy_exc))
                        return False

                    payload = job.input_payload or {}
                    result: dict[str, Any] = {}

                    from app.ai.role_tools import get_tools_for_role
                    from app.ai.tool_schemas import invoke_tool_with_context
                    tools = get_tools_for_role(job.role)
                    try:
                        disabled_tools = get_disabled_tools_for_role(job.institution_id, job.role)
                    except AIDisabled as policy_exc:
                        _stamp_heartbeat(
                            job,
                            worker_id=WORKER_ID,
                            attempt_count=attempt_count,
                            max_attempts=max_attempts,
                            extra={'dead_letter': False, 'queue_backend': queue_backend},
                        )
                        _fail_job(job, str(policy_exc))
                        return False

                    if _check_abort(job, deadline):
                        return False

                    if job.job_type == 'bulk_autograde':
                        _stamp_heartbeat(job, worker_id=WORKER_ID, attempt_count=attempt_count, max_attempts=max_attempts)
                        _update_job(job, pct=50, step='Evaluating submissions against experiment rubric...')
                        tname = 'autonomous_bulk_autograde'
                        if tname not in tools or tname in disabled_tools:
                            _fail_job(job, f"Tool '{tname}' is not available for role '{job.role}'.")
                            return False
                        fn = tools[tname][0]
                        result = invoke_tool_with_context(
                            fn,
                            {'publish_immediately': False},
                            institution_id=job.institution_id,
                            user_id=job.user_id,
                            role=job.role,
                        )

                    elif job.job_type in ('bulk_csv_import', 'bulk_csv_repair'):
                        _stamp_heartbeat(job, worker_id=WORKER_ID, attempt_count=attempt_count, max_attempts=max_attempts)
                        _update_job(job, pct=55, step='Validating and repairing spreadsheet rows...')
                        tname = 'institution_inspect_and_repair_spreadsheet'
                        if tname not in tools or tname in disabled_tools:
                            _fail_job(job, f"Tool '{tname}' is not available for role '{job.role}'.")
                            return False
                        if not payload.get('doc_id'):
                            _fail_job(job, f"Missing required 'doc_id' for {job.job_type} job.")
                            return False
                        result = invoke_tool_with_context(
                            tools[tname][0],
                            {'doc_id': payload['doc_id']},
                            institution_id=job.institution_id,
                            user_id=job.user_id,
                            role=job.role,
                        )

                    elif job.job_type in ('experiment_suite', 'experiment_builder'):
                        _stamp_heartbeat(job, worker_id=WORKER_ID, attempt_count=attempt_count, max_attempts=max_attempts)
                        _update_job(job, pct=55, step='Synthesizing experiment suite, test cases, and rubric...')
                        tname = 'build_complete_experiment_suite'
                        if tname not in tools or tname in disabled_tools:
                            _fail_job(job, f"Tool '{tname}' is not available for role '{job.role}'.")
                            return False
                        result = invoke_tool_with_context(
                            tools[tname][0],
                            {'title': payload.get('title') or job.title},
                            institution_id=job.institution_id,
                            user_id=job.user_id,
                            role=job.role,
                        )

                    else:  # report_export, course_outline, ai_*
                        _stamp_heartbeat(job, worker_id=WORKER_ID, attempt_count=attempt_count, max_attempts=max_attempts)
                        _update_job(job, pct=60, step='Compiling live institutional analytics & executive report...')
                        if 'generate_executive_report' in tools and 'generate_executive_report' not in disabled_tools:
                            result = invoke_tool_with_context(
                                tools['generate_executive_report'][0],
                                {'report_type': payload.get('report_type') or 'executive_summary'},
                                institution_id=job.institution_id,
                                user_id=job.user_id,
                                role=job.role,
                            )
                        elif 'get_platform_overview' in tools and 'get_platform_overview' not in disabled_tools:
                            result = invoke_tool_with_context(
                                tools['get_platform_overview'][0],
                                {},
                                institution_id=job.institution_id,
                                user_id=job.user_id,
                                role=job.role,
                            )
                        elif 'instructor_deep_analytics' in tools and 'instructor_deep_analytics' not in disabled_tools:
                            result = invoke_tool_with_context(
                                tools['instructor_deep_analytics'][0],
                                {},
                                institution_id=job.institution_id,
                                user_id=job.user_id,
                                role=job.role,
                            )
                        elif 'get_section_analytics' in tools and 'get_section_analytics' not in disabled_tools:
                            result = invoke_tool_with_context(
                                tools['get_section_analytics'][0],
                                {},
                                institution_id=job.institution_id,
                                user_id=job.user_id,
                                role=job.role,
                            )
                        else:
                            _fail_job(job, f"No report export tool is available for role '{job.role}'.")
                            return False

                    if _check_abort(job, deadline):
                        return False

                    result_dict = result if isinstance(result, dict) else {'output': str(result)}
                    heartbeat_meta = {
                        'worker_id': WORKER_ID,
                        'attempt_count': attempt_count,
                        'max_attempts': max_attempts,
                        'queue_backend': queue_backend,
                        'last_heartbeat_at': datetime.utcnow().isoformat(),
                    }
                    result_dict = {**heartbeat_meta, **result_dict}
                    if result_dict.get('error') or result_dict.get('status') in ('error', 'failed'):
                        err_msg = str(result_dict.get('error') or result_dict.get('message') or 'Tool reported failure.')
                        job.result_payload = result_dict
                        _fail_job(job, err_msg)
                        return False

                    _update_job(job, pct=90, step='Finalizing results and saving audit snapshot...')
                    job.result_payload = result_dict
                    job.status = 'completed'
                    job.progress_pct = 100
                    job.step_message = (
                        job.result_payload.get('message')
                        or job.result_payload.get('summary')
                        or 'Background job completed successfully.'
                    )[:250]
                    job.completed_at = datetime.utcnow()
                    job.updated_at = datetime.utcnow()
                    db.session.commit()
                    _emit_job_progress(job)
                    return True

                except Exception as exc:
                    log.warning(
                        '[ai.async_jobs] Job %s attempt %d/%d error: %s',
                        job_id,
                        attempt_count,
                        max_attempts,
                        exc,
                    )
                    db.session.rollback()
                    job = AIAsyncJob.query.get(job_id)
                    if not job or job.status == 'cancelled' or is_job_cancelled(job_id):
                        return False

                    transient = _is_transient_error(exc)
                    if transient and attempt_count < max_attempts:
                        delay_sec = DEFAULT_BACKOFF_BASE_SECONDS * (2 ** (attempt_count - 1))
                        retry_extra = {
                            'queue_backend': queue_backend,
                            'last_error': str(exc)[:300],
                            'last_backoff_seconds': delay_sec,
                            'retry_scheduled_at': datetime.utcnow().isoformat(),
                        }
                        _stamp_heartbeat(
                            job,
                            worker_id=WORKER_ID,
                            attempt_count=attempt_count,
                            max_attempts=max_attempts,
                            extra=retry_extra,
                        )
                        job.status = 'queued'
                        job.progress_pct = 5
                        job.error_message = str(exc)[:500]
                        job.step_message = (
                            f'Transient error; scheduling retry {attempt_count + 1}/{max_attempts}...'
                        )[:250]
                        job.updated_at = datetime.utcnow()
                        db.session.commit()
                        _emit_job_progress(job)

                        if queue_backend == 'redis_worker':
                            from app.services.background_jobs import _push_to_redis_queue
                            if _push_to_redis_queue(job_id):
                                return False

                        sleep_sec = 0.0 if is_testing else min(delay_sec, 10.0)
                        if sleep_sec > 0:
                            time.sleep(sleep_sec)
                        if is_job_cancelled(job_id):
                            return False
                        continue

                    # Non-transient error or retries exhausted -> dead-letter
                    is_dead_letter = transient and attempt_count >= max_attempts
                    _stamp_heartbeat(
                        job,
                        worker_id=WORKER_ID,
                        attempt_count=attempt_count,
                        max_attempts=max_attempts,
                        extra={
                            'queue_backend': queue_backend,
                            'dead_letter': True,
                            'last_error': str(exc)[:500],
                        },
                    )
                    if is_dead_letter:
                        err_msg = (
                            f'Dead-lettered after {attempt_count}/{max_attempts} attempts: '
                            f'{str(exc)[:300]}'
                        )
                    else:
                        err_msg = f'Dead-lettered (non-retryable error): {str(exc)[:300]}'
                    _fail_job(job, err_msg)
                    return False
        finally:
            with _cancel_lock:
                _cancelled_jobs.discard(job_id)
            db.session.remove()


def _run_job_worker(app_obj, job_id: str) -> None:
    """Backward-compatible wrapper around `execute_ai_async_job`."""
    execute_ai_async_job(app_obj, job_id)
