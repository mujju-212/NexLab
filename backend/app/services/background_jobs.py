"""
Unified Asynchronous Background Job Service (`backend/app/services/background_jobs.py`).

Supports heavy institutional/platform jobs (large CSV user imports, bulk PDF/report
exports, email batches) without blocking Gunicorn request workers.
- When `USE_REDIS=true` and `RUN_EXTERNAL_WORKER=true`, pushes job IDs to Redis
  list `nexlab:jobs:queue` consumed by `backend/worker.py`.
- Otherwise executes in a daemon background thread with an isolated Flask app
  context so single-node & dev/test environments work out of the box.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
import secrets
import string
import threading
from datetime import datetime
from typing import Any

from flask import current_app

from app.extensions import db, socketio
from app.models.admin_copilot import AIAsyncJob

_log = logging.getLogger(__name__)
REDIS_QUEUE_KEY = 'nexlab:jobs:queue'


def _emit_progress(job: AIAsyncJob) -> None:
    try:
        socketio.emit('background:job_progress', job.to_dict(), room=f"user_{job.user_id}")
    except Exception:
        pass


def _push_to_redis_queue(job_id: str) -> bool:
    if os.environ.get('USE_REDIS', 'false').lower() != 'true':
        return False
    if os.environ.get('RUN_EXTERNAL_WORKER', 'false').lower() != 'true':
        return False
    try:
        import redis
        r = redis.from_url(os.environ.get('REDIS_URL', 'redis://localhost:6379/0'), decode_responses=True, socket_timeout=2.0)
        r.lpush(REDIS_QUEUE_KEY, job_id)
        return True
    except Exception as exc:
        _log.warning('[background_jobs] Redis enqueue failed, falling back to local thread: %s', exc)
        return False


MAX_BULK_UPLOAD_ROWS = 5000


def _parse_optional_int(raw: Any, min_val: int, max_val: int) -> int | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        v = int(s)
    except (TypeError, ValueError):
        return None
    return v if min_val <= v <= max_val else None


def _run_bulk_user_upload(job: AIAsyncJob, payload: dict[str, Any]) -> dict[str, Any]:
    from sqlalchemy.exc import IntegrityError
    from app.models.user import User
    from app.models.institution import Institution
    from app.models.academic import Department
    from app.institution.quota import student_quota, instructor_quota
    from app.institution.audit import write_audit

    institution_id = job.institution_id
    csv_text = payload.get('csv_text') or ''
    reader = csv.DictReader(io.StringIO(csv_text))
    rows_all = []
    for row in reader:
        rows_all.append(row)
        if len(rows_all) > MAX_BULK_UPLOAD_ROWS:
            raise ValueError(f'CSV exceeds maximum allowed {MAX_BULK_UPLOAD_ROWS} rows per job.')
    total = len(rows_all)

    dept_by_code = {
        d.code.strip().upper(): d.id
        for d in Department.query.filter_by(institution_id=institution_id).all()
        if d.code
    }
    # Lock Institution row when computing and enforcing seat quotas
    inst_obj = (
        db.session.query(Institution)
        .filter_by(id=institution_id)
        .with_for_update()
        .first()
    )
    op_cfg = inst_obj.get_operational_settings() if inst_obj else Institution.OPERATIONAL_DEFAULTS
    allowed_domain = (
        inst_obj.email_domain.strip().lstrip('@').lower()
        if (op_cfg.get('enforce_email_domain') and inst_obj and inst_obj.email_domain)
        else None
    )
    email_re = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    alphabet = string.ascii_letters + string.digits

    seats = student_quota(institution_id)['remaining']
    instr_seats = instructor_quota(institution_id)['remaining']
    created, skipped, failed = [], [], []
    seen_emails: set[str] = set()
    new_students, new_instructors = 0, 0

    import bcrypt as _bcrypt

    for idx, row in enumerate(rows_all, start=2):
        email = (row.get('email') or '').lower().strip()
        if not email:
            continue
        if email in seen_emails:
            skipped.append(email)
            continue
        seen_emails.add(email)
        if not email_re.match(email):
            failed.append({'row': idx, 'email': email, 'reason': 'Invalid email format'})
            continue
        if allowed_domain and not email.endswith(f'@{allowed_domain}'):
            failed.append({'row': idx, 'email': email, 'reason': f'Must match @{allowed_domain}'})
            continue
        full_name = (row.get('full_name') or '').strip()
        if not full_name:
            failed.append({'row': idx, 'email': email, 'reason': 'Full name is required'})
            continue
        if User.query.filter_by(email=email).first():
            skipped.append(email)
            continue

        raw_role = (row.get('role', '') or '').strip().lower()
        role = raw_role or 'student'
        if role not in ('student', 'instructor'):
            failed.append({'row': idx, 'email': email, 'reason': f'Invalid role: {role}'})
            continue

        if role == 'student':
            if seats is not None and new_students >= seats:
                failed.append({'row': idx, 'email': email, 'reason': 'Student seat quota exceeded'})
                continue
        else:
            if instr_seats is not None and new_instructors >= instr_seats:
                failed.append({'row': idx, 'email': email, 'reason': 'Instructor seat quota exceeded'})
                continue

        dept_code = (row.get('department_code') or '').strip().upper()
        year_of_study = _parse_optional_int(row.get('year_of_study'), 1, 8) if role == 'student' else None
        semester = _parse_optional_int(row.get('semester'), 1, 16) if role == 'student' else None
        temp_pw = ''.join(secrets.choice(alphabet) for _ in range(12))
        pw_hash = _bcrypt.hashpw(temp_pw.encode('utf-8'), _bcrypt.gensalt()).decode('utf-8')
        try:
            with db.session.begin_nested():
                u = User(
                    institution_id=institution_id,
                    email=email,
                    full_name=full_name,
                    role=role,
                    password_hash=pw_hash,
                    department_id=dept_by_code.get(dept_code),
                    roll_number=(row.get('roll_number') or '').strip() or None,
                    staff_id=(row.get('staff_id') or '').strip() or None,
                    year_of_study=year_of_study,
                    semester=semester,
                    phone=(row.get('phone') or '').strip() or None,
                    is_active=True,
                    must_change_password=True,
                )
                db.session.add(u)
                db.session.flush()
            if role == 'student':
                new_students += 1
            else:
                new_instructors += 1
            created.append(email)
        except IntegrityError:
            skipped.append(email)
            continue
        except Exception as row_exc:
            failed.append({'row': idx, 'email': email, 'reason': str(row_exc)[:120]})
            continue

        if len(created) % 100 == 0:
            pct = min(95, int(((idx - 1) / max(1, total)) * 90) + 5)
            job.progress_pct = pct
            job.step_message = f'Processed {idx - 1} of {total} rows...'
            job.updated_at = datetime.utcnow()
            db.session.commit()
            _emit_progress(job)

    db.session.commit()

    write_audit(
        actor_id=job.user_id,
        institution_id=institution_id,
        action='bulk_user_upload',
        target_type='ai_async_job',
        target_id=job.id,
        detail={
            'total_rows': total,
            'created_count': len(created),
            'new_students': new_students,
            'new_instructors': new_instructors,
            'skipped_count': len(skipped),
            'failed_count': len(failed),
        },
        commit=False,
    )
    return {
        'total_rows': total,
        'created_count': len(created),
        'skipped_count': len(skipped),
        'failed_count': len(failed),
        'failed_sample': failed[:50],
        'credentials_summary': {
            'generated_count': len(created),
            'must_change_password': True,
            'note': 'Temporary passwords were hashed and never stored in plaintext; users must reset or change on first login.',
        },
    }


def _scrub_job_input(job: AIAsyncJob) -> None:
    """Remove raw CSV text from input_payload once a job finishes."""
    if isinstance(job.input_payload, dict) and 'csv_text' in job.input_payload:
        scrubbed = dict(job.input_payload)
        scrubbed['csv_text'] = '<scrubbed>'
        scrubbed['csv_scrubbed'] = True
        job.input_payload = scrubbed


AI_ASYNC_JOB_TYPES = frozenset({
    'bulk_autograde',
    'bulk_csv_import',
    'bulk_csv_repair',
    'experiment_suite',
    'experiment_builder',
    'report_export',
    'course_outline',
})


def _is_ai_async_job_type(job_type: str | None) -> bool:
    jt = (job_type or '').strip().lower()
    return jt in AI_ASYNC_JOB_TYPES or jt.startswith('ai_')


def recover_stale_running_jobs(app, stale_minutes: int = 15) -> int:
    """Re-queue or fail jobs left in 'running' state past `stale_minutes`."""
    from datetime import timedelta
    with app.app_context():
        cutoff = datetime.utcnow() - timedelta(minutes=max(1, stale_minutes))
        try:
            stale_rows = (
                db.session.query(AIAsyncJob)
                .filter(
                    AIAsyncJob.status == 'running',
                    AIAsyncJob.updated_at < cutoff,
                )
                .all()
            )
            count = 0
            requeue_ids: list[str] = []
            recovered_jobs: list[AIAsyncJob] = []
            for job in stale_rows:
                now = datetime.utcnow()
                if _is_ai_async_job_type(job.job_type):
                    meta = dict(job.result_payload) if isinstance(job.result_payload, dict) else {}
                    attempt_count = int(meta.get('attempt_count') or 0) + 1
                    max_attempts = max(1, int(meta.get('max_attempts') or 3))
                    meta['attempt_count'] = attempt_count
                    meta['max_attempts'] = max_attempts
                    meta['recovered_at'] = now.isoformat()
                    if attempt_count < max_attempts:
                        values = {
                            'status': 'queued',
                            'progress_pct': 5,
                            'step_message': f'Recovered stale job; re-queued (attempt {attempt_count}/{max_attempts})',
                            'error_message': f'Recovered stale running job older than {stale_minutes} minutes; re-queued',
                            'updated_at': now,
                            'result_payload': meta,
                        }
                        will_requeue = True
                    else:
                        meta['dead_letter'] = True
                        values = {
                            'status': 'failed',
                            'step_message': 'Job timed out or worker restarted (dead-letter)',
                            'error_message': (
                                f'Recovered stale running AI job older than {stale_minutes} minutes '
                                f'after {attempt_count}/{max_attempts} attempts (dead-letter)'
                            ),
                            'completed_at': now,
                            'updated_at': now,
                            'result_payload': meta,
                            'input_payload': {'scrubbed': True},
                        }
                        will_requeue = False
                else:
                    values = {
                        'status': 'failed',
                        'step_message': 'Job timed out or worker restarted',
                        'error_message': f'Recovered stale running job older than {stale_minutes} minutes',
                        'completed_at': now,
                        'updated_at': now,
                        'input_payload': {'scrubbed': True},
                    }
                    will_requeue = False

                res = db.session.execute(
                    db.update(AIAsyncJob)
                    .where(
                        AIAsyncJob.id == job.id,
                        AIAsyncJob.status == 'running',
                        AIAsyncJob.updated_at < cutoff,
                    )
                    .values(**values)
                )
                if res and res.rowcount == 1:
                    count += 1
                    if will_requeue:
                        requeue_ids.append(job.id)
                    recovered_jobs.append(job)
            if count:
                db.session.commit()
                for job in recovered_jobs:
                    db.session.refresh(job)
                    _emit_progress(job)
                for jid in requeue_ids:
                    _push_to_redis_queue(jid)
                _log.warning(
                    '[background_jobs] Recovered %d stale running job(s) (%d re-queued)',
                    count,
                    len(requeue_ids),
                )
            return count
        except Exception as exc:
            db.session.rollback()
            _log.warning('[background_jobs] Stale job recovery failed: %s', exc)
            return 0


def process_background_job(app, job_id: str) -> None:
    """Execute a queued background job inside an application context using atomic DB claim."""
    with app.app_context():
        now = datetime.utcnow()
        claim = db.session.execute(
            db.update(AIAsyncJob)
            .where(AIAsyncJob.id == job_id, AIAsyncJob.status == 'queued')
            .values(
                status='running',
                progress_pct=10,
                step_message='Processing background job...',
                updated_at=now,
            )
        )
        db.session.commit()
        if not claim or claim.rowcount != 1:
            return

        job = db.session.get(AIAsyncJob, job_id)
        if not job:
            return

        if _is_ai_async_job_type(job.job_type):
            from app.ai.async_jobs import execute_ai_async_job
            try:
                execute_ai_async_job(app, job_id)
            except Exception as exc:
                db.session.rollback()
                _log.exception('[background_jobs] AI async job %s crashed unexpectedly', job_id)
                failed_job = db.session.get(AIAsyncJob, job_id)
                if failed_job and failed_job.status in ('queued', 'running'):
                    now_fail = datetime.utcnow()
                    failed_job.status = 'failed'
                    failed_job.step_message = 'Failed due to unexpected worker error'
                    failed_job.error_message = f'Worker execution error: {type(exc).__name__}'
                    failed_job.completed_at = now_fail
                    failed_job.updated_at = now_fail
                    _scrub_job_input(failed_job)
                    db.session.commit()
                    _emit_progress(failed_job)
            return

        _emit_progress(job)

        try:
            payload = job.input_payload if isinstance(job.input_payload, dict) else {}
            if job.job_type == 'bulk_user_upload':
                result = _run_bulk_user_upload(job, payload)
            else:
                result = {'message': f'Completed job {job.job_type}', 'payload_keys': list(payload.keys())}

            job.status = 'completed'
            job.progress_pct = 100
            job.step_message = 'Completed successfully'
            job.result_payload = result
            job.completed_at = datetime.utcnow()
            job.updated_at = job.completed_at
            _scrub_job_input(job)
            db.session.commit()
            _emit_progress(job)
        except Exception as exc:
            db.session.rollback()
            job = db.session.get(AIAsyncJob, job_id)
            if job:
                job.status = 'failed'
                job.error_message = str(exc)[:1000]
                job.step_message = 'Job failed'
                job.completed_at = datetime.utcnow()
                job.updated_at = job.completed_at
                _scrub_job_input(job)
                db.session.commit()
                _emit_progress(job)
            _log.exception('[background_jobs] Job %s failed', job_id)


def enqueue_background_job(
    *,
    user_id: str,
    institution_id: str | None,
    role: str,
    job_type: str,
    title: str,
    input_payload: dict[str, Any],
) -> AIAsyncJob:
    job = AIAsyncJob(
        institution_id=institution_id,
        user_id=user_id,
        role='admin' if role == 'platform_admin' else role,
        job_type=job_type,
        title=title[:250],
        status='queued',
        progress_pct=5,
        step_message='Queued for background worker...',
        input_payload=input_payload,
    )
    db.session.add(job)
    db.session.commit()
    _emit_progress(job)

    if not _push_to_redis_queue(job.id):
        app = current_app._get_current_object()
        t = threading.Thread(target=process_background_job, args=(app, job.id), daemon=True)
        t.start()
    return job
