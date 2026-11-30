"""
backend/app/exec_engine/admission.py
Concurrency guard for the Docker execution engine (§13.2).

Prevents:
  - More than MAX_CONCURRENT_RUNS containers alive at once
  - More than PER_USER_CONCURRENT runs from the same user
  - Unbounded queue growth (RUN_QUEUE_MAX)

429 responses include a Retry-After header so the client can back off.
"""
import threading
from contextlib import contextmanager
from flask import current_app


class _UserCounter:
    """Thread-safe per-user run counter."""
    def __init__(self):
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {}

    def acquire(self, user_id: str, limit: int) -> bool:
        with self._lock:
            n = self._counts.get(user_id, 0)
            if n >= limit:
                return False
            self._counts[user_id] = n + 1
            return True

    def release(self, user_id: str):
        with self._lock:
            n = self._counts.get(user_id, 0)
            if n <= 1:
                self._counts.pop(user_id, None)
            else:
                self._counts[user_id] = n - 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {k: v for k, v in self._counts.items() if v > 0}


class AdmissionControl:
    """
    Singleton-ish — one instance per app, created in reaper.py init.
    Uses a semaphore for total concurrency, per-user & per-institution caps,
    and a bounded wait queue.
    """
    def __init__(self, max_concurrent: int, queue_max: int,
                 per_user: int, wait_timeout: int):
        self._max_concurrent = max_concurrent
        self._sem            = threading.Semaphore(max_concurrent)
        self._queue_lock     = threading.Lock()
        self._queue_size     = 0
        self._queue_max      = queue_max
        self._active_lock    = threading.Lock()
        self._active_runs    = 0
        self._per_user       = per_user
        self._wait_timeout   = wait_timeout
        self._user_counter   = _UserCounter()
        self._tenant_counter = _UserCounter()

    def stats(self) -> dict:
        """Thread-safe snapshot of current admission control utilization."""
        with self._active_lock:
            active = self._active_runs
        with self._queue_lock:
            queued = self._queue_size
        return {
            'active_runs': active,
            'queued_runs': queued,
            'max_concurrent': self._max_concurrent,
            'per_institution_active': self._tenant_counter.snapshot(),
        }

    @contextmanager
    def acquire(self, user_id: str,
                institution_id: str | None = None,
                tenant_limit: int | None = None):
        """
        Context manager — yields inside the guard, raises AdmissionError on failure.
        Enforces per-user cap, optional per-institution fair concurrency cap,
        global queue cap, and global semaphore slot.
        """
        # Per-user cap
        if not self._user_counter.acquire(user_id, self._per_user):
            raise AdmissionError(
                f"You already have {self._per_user} run(s) in progress. "
                "Wait for one to finish before submitting again.",
                retry_after=5
            )
        tenant_acquired = False
        try:
            # Optional per-institution fair concurrency cap (prevents noisy-neighbor starvation)
            if institution_id:
                cap = None
                if tenant_limit is not None:
                    try:
                        parsed = int(tenant_limit)
                        cap = parsed if parsed > 0 else None
                    except (TypeError, ValueError):
                        cap = None
                if cap is not None:
                    if not self._tenant_counter.acquire(institution_id, cap):
                        raise AdmissionError(
                            f"Your institution has reached its concurrent run limit ({cap}). "
                            "Please try again shortly.",
                            retry_after=5
                        )
                    tenant_acquired = True
                else:
                    # Still track per-institution active count for telemetry even without a hard cap
                    self._tenant_counter.acquire(institution_id, self._max_concurrent + self._queue_max + 1000)
                    tenant_acquired = True

            # Global queue cap
            saturated = False
            with self._queue_lock:
                if self._queue_size >= self._queue_max:
                    saturated = True
                else:
                    self._queue_size += 1
            if saturated:
                _report_admission_saturation(
                    'Execution queue saturated',
                    f'Queue reached max capacity ({self._queue_max}).',
                    self.stats(),
                )
                raise AdmissionError(
                    "The lab is busy. Please try again in a few seconds.",
                    retry_after=10
                )
            dequeued = False
            try:
                # Wait for a concurrency slot
                acquired = self._sem.acquire(timeout=self._wait_timeout)
                if not acquired:
                    _report_admission_saturation(
                        'Execution admission wait timeout',
                        f'Request waited {self._wait_timeout}s without obtaining a runner slot.',
                        self.stats(),
                    )
                    raise AdmissionError(
                        "The lab is busy. Please try again in a few seconds.",
                        retry_after=self._wait_timeout
                    )
                with self._queue_lock:
                    self._queue_size = max(0, self._queue_size - 1)
                dequeued = True
                with self._active_lock:
                    self._active_runs += 1
                try:
                    yield
                finally:
                    with self._active_lock:
                        self._active_runs = max(0, self._active_runs - 1)
                    self._sem.release()
            finally:
                if not dequeued:
                    with self._queue_lock:
                        self._queue_size = max(0, self._queue_size - 1)
        finally:
            if tenant_acquired and institution_id:
                self._tenant_counter.release(institution_id)
            self._user_counter.release(user_id)


class AdmissionError(Exception):
    def __init__(self, message: str, retry_after: int = 10):
        super().__init__(message)
        self.retry_after = retry_after


def _report_admission_saturation(title: str, detail: str, stats: dict) -> None:
    try:
        from app.services.incidents import report_incident
        report_incident(
            source='docker_runner',
            severity='high',
            title=title,
            detail=detail,
            fingerprint=f'docker_runner:admission:{title.lower().replace(" ", "_")}',
            metadata=stats,
        )
    except Exception:
        pass


# Module-level singleton, initialised by reaper.init_app()
_admission: AdmissionControl | None = None


def get() -> AdmissionControl:
    global _admission
    if _admission is None:
        from app.exec_engine.availability import local_fallback_enabled
        if local_fallback_enabled():
            _admission = AdmissionControl(max_concurrent=4, queue_max=12, per_user=2, wait_timeout=20)
        else:
            raise RuntimeError("AdmissionControl not initialised — call admission.init_app(app) first")
    return _admission


def init_app(app):
    """Call once from app/__init__.py after config is loaded."""
    global _admission
    with app.app_context():
        _admission = AdmissionControl(
            max_concurrent=app.config.get('EXEC_MAX_CONCURRENT_RUNS', 4),
            queue_max=app.config.get('EXEC_RUN_QUEUE_MAX', 12),
            per_user=app.config.get('EXEC_PER_USER_CONCURRENT', 2),
            wait_timeout=app.config.get('EXEC_QUEUE_WAIT_TIMEOUT', 20),
        )
