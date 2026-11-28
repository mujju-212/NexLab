"""
Shared Redis-backed (with thread-safe in-memory fallback) primitives for:
  1. Provider / model circuit breaker (closed -> open -> half_open)
  2. Token quota counter cache (avoids 20-30 SUM queries per harness turn)
  3. Per-tenant AI concurrency semaphore (prevents classroom stampedes)
"""
import logging
import os
import threading
import time
from datetime import datetime

log = logging.getLogger(__name__)

COOLDOWN_RATE_LIMIT = 60     # 429
COOLDOWN_BAD_MODEL  = 1800   # 400 / 404
COOLDOWN_SERVER_ERR = 120    # 5xx / timeout / connection error
FAILURE_THRESHOLD   = 2      # consecutive transient errors before opening circuit

_lock = threading.Lock()
_mem_circuits: dict[str, dict] = {}
_mem_counters: dict[str, tuple[int, float]] = {}
_mem_slots: dict[str, int] = {}
_redis_client = None
_redis_checked = False


def _get_redis():
    """Return a connected Redis client if REDIS_URL is configured and reachable, else None."""
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    url = os.environ.get('REDIS_URL') or os.environ.get('RATELIMIT_STORAGE_URI', '')
    if not url or not url.startswith('redis://'):
        return None
    try:
        import redis
        client = redis.Redis.from_url(
            url,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
            decode_responses=True,
        )
        client.ping()
        _redis_client = client
        return _redis_client
    except Exception as exc:
        log.info('[ai.circuit] Redis unavailable (%s) — using in-process fallback', exc)
        _redis_client = None
        return None


def _circuit_key(provider_id: str, model: str) -> str:
    return f'nexlab:ai:cb:{provider_id}:{model}'


def is_circuit_open(provider_id: str, model: str) -> bool:
    """True when the provider/model circuit is OPEN and cooldown has not expired."""
    key = _circuit_key(provider_id, model)
    now = time.time()
    r = _get_redis()
    if r is not None:
        try:
            open_until = r.hget(key, 'open_until')
            if open_until and float(open_until) > now:
                return True
            return False
        except Exception:
            pass

    with _lock:
        entry = _mem_circuits.get(key)
        if not entry:
            return False
        if entry.get('open_until', 0) > now:
            return True
        return False


def record_success(provider_id: str, model: str) -> None:
    key = _circuit_key(provider_id, model)
    r = _get_redis()
    if r is not None:
        try:
            r.delete(key)
            return
        except Exception:
            pass
    with _lock:
        _mem_circuits.pop(key, None)


def record_failure(
    provider_id: str,
    model: str,
    cooldown_seconds: int = COOLDOWN_SERVER_ERR,
    immediate: bool = False,
    reason: str = '',
) -> None:
    """
    Record a failure for (provider_id, model).
    When `immediate=True` (e.g. 429 rate-limit, 401 auth error, 404 bad model) or
    consecutive failures reach FAILURE_THRESHOLD, opens the circuit for cooldown_seconds.
    """
    key = _circuit_key(provider_id, model)
    now = time.time()
    r = _get_redis()
    if r is not None:
        try:
            prev_open = r.hget(key, 'open_until')
            was_open = bool(prev_open and float(prev_open) > now)
            fails = r.hincrby(key, 'failures', 1)
            if immediate or fails >= FAILURE_THRESHOLD:
                open_until = now + cooldown_seconds
                r.hset(key, mapping={
                    'open_until': str(open_until),
                    'reason': (reason or '')[:200],
                    'updated_at': str(now),
                })
                r.expire(key, max(cooldown_seconds + 60, 180))
                if not was_open:
                    _report_circuit_open(provider_id, model, cooldown_seconds, reason, fails)
            else:
                r.expire(key, 120)
            return
        except Exception:
            pass

    opened_now = False
    fails = 0
    with _lock:
        entry = _mem_circuits.get(key, {'failures': 0, 'open_until': 0.0, 'reason': ''})
        was_open = entry.get('open_until', 0.0) > now
        entry['failures'] = entry.get('failures', 0) + 1
        fails = entry['failures']
        entry['reason'] = (reason or '')[:200]
        if immediate or entry['failures'] >= FAILURE_THRESHOLD:
            entry['open_until'] = now + cooldown_seconds
            opened_now = not was_open
        _mem_circuits[key] = entry
    if opened_now:
        _report_circuit_open(provider_id, model, cooldown_seconds, reason, fails)


def _report_circuit_open(provider_id: str, model: str, cooldown_seconds: int, reason: str, failures: int) -> None:
    try:
        from app.services.incidents import report_incident
        report_incident(
            source='ai_provider',
            severity='high',
            title=f'AI provider circuit opened: {provider_id}/{model}',
            detail=(reason or f'Circuit opened for {cooldown_seconds}s after {failures} failure(s).'),
            fingerprint=f'ai_provider:{provider_id}:{model}',
            metadata={
                'provider_id': provider_id,
                'model': model,
                'cooldown_seconds': cooldown_seconds,
                'failures': failures,
                'reason': (reason or '')[:200],
            },
        )
    except Exception:
        pass


def reset_circuit(provider_id: str, model: str = None) -> None:
    r = _get_redis()
    if model:
        record_success(provider_id, model)
        return
    prefix = f'nexlab:ai:cb:{provider_id}:'
    if r is not None:
        try:
            for k in r.scan_iter(match=f'{prefix}*'):
                r.delete(k)
        except Exception:
            pass
    with _lock:
        for k in [k for k in _mem_circuits if k.startswith(prefix)]:
            _mem_circuits.pop(k, None)


def get_circuit_status(provider_id: str, model: str = None) -> dict:
    """Return human-readable circuit state for admin monitoring."""
    now = time.time()
    prefix = _circuit_key(provider_id, model) if model else f'nexlab:ai:cb:{provider_id}:'
    worst_remaining = 0
    worst_reason = ''

    r = _get_redis()
    if r is not None:
        try:
            keys = [prefix] if model else list(r.scan_iter(match=f'{prefix}*'))
            for k in keys:
                data = r.hgetall(k)
                rem = int(float(data.get('open_until', 0)) - now)
                if rem > worst_remaining:
                    worst_remaining = rem
                    worst_reason = data.get('reason', '')
            return {
                'state': 'open' if worst_remaining > 0 else 'closed',
                'cooldown_remaining_s': max(0, worst_remaining),
                'reason': worst_reason or None,
            }
        except Exception:
            pass

    with _lock:
        for k, entry in _mem_circuits.items():
            if (model and k == prefix) or (not model and k.startswith(prefix)):
                rem = int(entry.get('open_until', 0) - now)
                if rem > worst_remaining:
                    worst_remaining = rem
                    worst_reason = entry.get('reason', '')
    return {
        'state': 'open' if worst_remaining > 0 else 'closed',
        'cooldown_remaining_s': max(0, worst_remaining),
        'reason': worst_reason or None,
    }


def all_open_circuits() -> dict[str, int]:
    """Snapshot of all currently open circuits (compat with rotation_status)."""
    now = time.time()
    out = {}
    r = _get_redis()
    if r is not None:
        try:
            for k in r.scan_iter(match='nexlab:ai:cb:*'):
                open_until = r.hget(k, 'open_until')
                if open_until and float(open_until) > now:
                    short = k.replace('nexlab:ai:cb:', '', 1)
                    out[short] = int(float(open_until) - now)
            return out
        except Exception:
            pass
    with _lock:
        for k, entry in _mem_circuits.items():
            rem = int(entry.get('open_until', 0) - now)
            if rem > 0:
                out[k.replace('nexlab:ai:cb:', '', 1)] = rem
    return out


# ── Token Usage Counter Cache (reduces AIUsageLog SUM/COUNT DB load) ──────────

def _today_tag() -> str:
    return datetime.utcnow().strftime('%Y%m%d')


def _month_tag() -> str:
    return datetime.utcnow().strftime('%Y%m')


def get_cached_token_count(scope_key: str) -> int | None:
    """Return cached token count or None on cache miss."""
    full_key = f'nexlab:ai:tok:{scope_key}'
    r = _get_redis()
    if r is not None:
        try:
            val = r.get(full_key)
            return int(val) if val is not None else None
        except Exception:
            pass
    now = time.time()
    with _lock:
        item = _mem_counters.get(full_key)
        if item and item[1] > now:
            return item[0]
        if item:
            _mem_counters.pop(full_key, None)
    return None


def set_cached_token_count(scope_key: str, value: int, ttl_seconds: int = 120) -> None:
    full_key = f'nexlab:ai:tok:{scope_key}'
    r = _get_redis()
    if r is not None:
        try:
            r.set(full_key, int(value), ex=ttl_seconds)
            return
        except Exception:
            pass
    with _lock:
        _mem_counters[full_key] = (int(value), time.time() + ttl_seconds)


def bump_cached_token_count(scope_key: str, delta: int) -> None:
    if delta <= 0:
        return
    full_key = f'nexlab:ai:tok:{scope_key}'
    r = _get_redis()
    if r is not None:
        try:
            if r.exists(full_key):
                r.incrby(full_key, int(delta))
            return
        except Exception:
            pass
    now = time.time()
    with _lock:
        item = _mem_counters.get(full_key)
        if item and item[1] > now:
            _mem_counters[full_key] = (item[0] + int(delta), item[1])


def token_scope_keys(institution_id: str = None, user_id: str = None) -> dict[str, str]:
    day = _today_tag()
    month = _month_tag()
    keys = {}
    if institution_id:
        keys['inst_day'] = f'inst:{institution_id}:d:{day}'
        keys['inst_month'] = f'inst:{institution_id}:m:{month}'
        if user_id:
            keys['student_day'] = f'stu:{institution_id}:{user_id}:d:{day}'
    elif user_id:
        keys['user_day'] = f'usr:{user_id}:d:{day}'
    return keys


# ── Per-Tenant Concurrency Slot Guard ─────────────────────────────────────────

def acquire_concurrency_slot(tenant_key: str, max_concurrent: int = 25, ttl_seconds: int = 180) -> bool:
    """
    Acquire a bounded concurrency slot for a tenant (institution or user) so
    a single classroom burst cannot starve the entire worker pool.
    """
    full_key = f'nexlab:ai:conc:{tenant_key}'
    r = _get_redis()
    if r is not None:
        try:
            count = r.incr(full_key)
            if count == 1:
                r.expire(full_key, ttl_seconds)
            if count > max_concurrent:
                r.decr(full_key)
                return False
            return True
        except Exception:
            return True

    with _lock:
        cur = _mem_slots.get(full_key, 0)
        if cur >= max_concurrent:
            return False
        _mem_slots[full_key] = cur + 1
        return True


def release_concurrency_slot(tenant_key: str) -> None:
    full_key = f'nexlab:ai:conc:{tenant_key}'
    r = _get_redis()
    if r is not None:
        try:
            val = r.decr(full_key)
            if val <= 0:
                r.delete(full_key)
            return
        except Exception:
            return
    with _lock:
        cur = _mem_slots.get(full_key, 0)
        if cur <= 1:
            _mem_slots.pop(full_key, None)
        else:
            _mem_slots[full_key] = cur - 1
