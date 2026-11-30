"""
Dedicated Background Worker Entrypoint (`backend/worker.py`).

Consumes heavy async jobs (large CSV imports, bulk PDF exports, email batches)
from Redis list `nexlab:jobs:queue` outside Gunicorn HTTP workers.
"""
import logging
import os
import signal
import sys
import time

os.environ.setdefault('RUN_SCHEDULER', 'false')

from app import create_app
from app.services.background_jobs import (
    REDIS_QUEUE_KEY,
    process_background_job,
    recover_stale_running_jobs,
)

logging.basicConfig(level=logging.INFO, format='[worker] %(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('nexlab.worker')

_STOP = False
_STALE_RECOVERY_INTERVAL_SEC = 300.0
_STALE_JOB_MINUTES = 15


def _handle_stop(signum, _frame):
    global _STOP
    log.info('Received signal %s; shutting down gracefully after current job...', signum)
    _STOP = True


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    import redis
    app = create_app(os.environ.get('FLASK_ENV', 'production'))
    redis_url = app.config.get('REDIS_URL') or os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    client = redis.from_url(redis_url, decode_responses=True, socket_timeout=10.0)

    try:
        recover_stale_running_jobs(app, stale_minutes=_STALE_JOB_MINUTES)
    except Exception as exc:
        log.warning('Startup stale-job recovery error: %s', exc)
    last_recovery_at = time.monotonic()

    log.info('Worker started; listening on %s', REDIS_QUEUE_KEY)

    while not _STOP:
        now = time.monotonic()
        if now - last_recovery_at >= _STALE_RECOVERY_INTERVAL_SEC:
            last_recovery_at = now
            try:
                recover_stale_running_jobs(app, stale_minutes=_STALE_JOB_MINUTES)
            except Exception as exc:
                log.warning('Periodic stale-job recovery error: %s', exc)

        try:
            item = client.brpop(REDIS_QUEUE_KEY, timeout=5)
            if not item:
                continue
            _, job_id = item
            log.info('Processing job %s', job_id)
            try:
                process_background_job(app, job_id)
            except Exception:
                log.exception('Unhandled exception while processing job %s; continuing loop', job_id)
        except Exception as exc:
            log.warning('Worker loop error: %s', exc)
            time.sleep(2.0)

    log.info('Worker exited cleanly.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
