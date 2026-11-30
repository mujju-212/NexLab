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
COOLDOWN_BAD_MODEL  = 300    # 401 / 403 / 404 (never trip on client 400)
COOLDOWN_SERVER_ERR = 120    # 5xx / timeout / connection error
MAX_BACKOFF_SECONDS = 600    # cap exponential backoff at 10 minutes
HALF_OPEN_PROBE_TTL = 30     # seconds before an uncompleted half_open probe expires
FAILURE_THRESHOLD   = 2      # consecutive transient errors before opening circuit

_lock = threading.Lock()
_mem_circuits: dict[str, dict] = {}
_mem_counters: dict[str, tuple[int, float]] = {}
_mem_slots: dict[str, list[float]] = {}
_redis_client = None
_redis_retry_after = 0.0
_REDIS_RETRY_COOLDOWN = 60.0

_ACQUIRE_SLOT_LUA = """
local key = KEYS[1]
local max_c = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])
local cur = tonumber(redis.call('GET', key) or '0')
if cur >= max_c then
    if redis.call('TTL', key) < 0 then
        redis.call('EXPIRE', key, ttl)
    end
    return 0
end
local next_v = redis.call('INCR', key)
if next_v == 1 or redis.call('TTL', key) < 0 then
    redis.call('EXPIRE', key, ttl)
end
return 1
"""

_RELEASE_SLOT_LUA = """
local key = KEYS[1]
local cur = tonumber(redis.call('GET', key) or '0')
if cur <= 1 then
    redis.call('DEL', key)
    return 0
end
return redis.call('DECR', key)
"""


def _get_redis():
    """Return a connected Redis client if REDIS_URL is configured and reachable, else None."""
    global _redis_client, _redis_retry_after
    if _redis_client is not None:
        return _redis_client
    now = time.monotonic()
    if now < _redis_retry_after:
        return None
    url = os.environ.get('REDIS_URL') or os.environ.get('RATELIMIT_STORAGE_URI', '')
    if not url or not url.startswith(('redis://', 'rediss://')):
        _redis_retry_after = now + _REDIS_RETRY_COOLDOWN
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
        log.info('[ai.circuit] Redis unavailable (%s) — using in-process fallback (retry in %.0fs)', exc, _REDIS_RETRY_COOLDOWN)
        _redis_client = None
        _redis_retry_after = now + _REDIS_RETRY_COOLDOWN
        return None


def _circuit_key(provider_id: str, model: str) -> str:
    return f'nexlab:ai:cb:{provider_id}:{model}'


_CB_CHECK_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local probe_ttl = tonumber(ARGV[2])
local expire_ttl = tonumber(ARGV[3])
local state = redis.call('HGET', key, 'state')
if not state then
    return 0
end
local open_until = tonumber(redis.call('HGET', key, 'open_until') or '0')
if open_until > now then
    return 1
end
local probe_until = tonumber(redis.call('HGET', key, 'probe_until') or '0')
if state == 'open' or (state == 'half_open' and probe_until <= now) then
    redis.call('HSET', key, 'state', 'half_open', 'probe_until', tostring(now + probe_ttl), 'updated_at', tostring(now))
    redis.call('EXPIRE', key, expire_ttl)
    return 0
end
if state == 'half_open' and probe_until > now then
    return 1
end
return 0
"""


def is_circuit_open(provider_id: str, model: str) -> bool:
    """
    True when the provider/model circuit blocks requests.
    Transitions `open` -> `half_open` atomically after cooldown expires, allowing exactly
    one probe request through (subsequent concurrent callers wait until it finishes
    or HALF_OPEN_PROBE_TTL elapses).
    """
    key = _circuit_key(provider_id, model)
    now = time.time()
    r = _get_redis()
    if r is not None:
        try:
            blocked = r.eval(
                _CB_CHECK_LUA,
                1,
                key,
                str(now),
                str(HALF_OPEN_PROBE_TTL),
                str(max(HALF_OPEN_PROBE_TTL + 60, 180)),
            )
            return bool(int(blocked or 0))
        except Exception:
            pass

    with _lock:
        entry = _mem_circuits.get(key)
        if not entry:
            return False
        state = entry.get('state', 'closed')
        open_until = entry.get('open_until', 0.0)
        if open_until > now:
            return True
        if state == 'open' or (state == 'half_open' and entry.get('probe_until', 0.0) <= now):
            entry['state'] = 'half_open'
            entry['probe_until'] = now + HALF_OPEN_PROBE_TTL
            entry['updated_at'] = now
            return False
        if state == 'half_open' and entry.get('probe_until', 0.0) > now:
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


def _compute_backoff(base_cooldown: int, backoff_level: int) -> int:
    if backoff_level <= 0:
        return min(int(base_cooldown), MAX_BACKOFF_SECONDS)
    scaled = int(base_cooldown) * (2 ** min(backoff_level, 4))
    return min(scaled, MAX_BACKOFF_SECONDS)


def record_failure(
    provider_id: str,
    model: str,
    cooldown_seconds: int = COOLDOWN_SERVER_ERR,
    immediate: bool = False,
    reason: str = '',
) -> None:
    """
    Record a failure for (provider_id, model).
    When `immediate=True` (e.g. 429 rate-limit, 401 auth error), state is `half_open`,
    or consecutive failures reach FAILURE_THRESHOLD, opens the circuit with
    exponential backoff capped at MAX_BACKOFF_SECONDS.
    """
    if cooldown_seconds <= 0:
        return
    key = _circuit_key(provider_id, model)
    now = time.time()
    r = _get_redis()
    if r is not None:
        try:
            data = r.hgetall(key) or {}
            prev_state = data.get('state') or 'closed'
            prev_open = float(data.get('open_until') or 0)
            was_open = prev_open > now
            backoff_level = int(data.get('backoff_level') or 0)
            fails = r.hincrby(key, 'failures', 1)
            if prev_state == 'half_open':
                backoff_level += 1
            if immediate or prev_state == 'half_open' or fails >= FAILURE_THRESHOLD:
                effective_cd = _compute_backoff(cooldown_seconds, backoff_level)
                open_until = now + effective_cd
                r.hset(key, mapping={
                    'state': 'open',
                    'open_until': str(open_until),
                    'probe_until': '0',
                    'backoff_level': str(backoff_level),
                    'reason': (reason or '')[:200],
                    'updated_at': str(now),
                })
                r.expire(key, max(effective_cd + 60, 180))
                if not was_open:
                    _report_circuit_open(provider_id, model, effective_cd, reason, fails)
            else:
                r.hset(key, mapping={
                    'state': 'closed',
                    'reason': (reason or '')[:200],
                    'updated_at': str(now),
                })
                r.expire(key, 120)
            return
        except Exception:
            pass

    opened_now = False
    fails = 0
    effective_cd = cooldown_seconds
    with _lock:
        entry = _mem_circuits.get(key, {
            'state': 'closed',
            'failures': 0,
            'open_until': 0.0,
            'probe_until': 0.0,
            'backoff_level': 0,
            'reason': '',
            'updated_at': now,
        })
        prev_state = entry.get('state', 'closed')
        was_open = entry.get('open_until', 0.0) > now
        entry['failures'] = entry.get('failures', 0) + 1
        fails = entry['failures']
        entry['reason'] = (reason or '')[:200]
        entry['updated_at'] = now
        if prev_state == 'half_open':
            entry['backoff_level'] = entry.get('backoff_level', 0) + 1
        if immediate or prev_state == 'half_open' or entry['failures'] >= FAILURE_THRESHOLD:
            effective_cd = _compute_backoff(cooldown_seconds, entry.get('backoff_level', 0))
            entry['state'] = 'open'
            entry['open_until'] = now + effective_cd
            entry['probe_until'] = 0.0
            opened_now = not was_open
        _mem_circuits[key] = entry
    if opened_now:
        _report_circuit_open(provider_id, model, effective_cd, reason, fails)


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


def reset_provider(provider_name: str) -> None:
    """Public alias for Platform Admin provider-health endpoints to reset a provider circuit."""
    reset_circuit(provider_name)


def get_circuit_status(provider_id: str, model: str = None) -> dict:
    """Return human-readable circuit state for admin monitoring."""
    now = time.time()
    prefix = _circuit_key(provider_id, model) if model else f'nexlab:ai:cb:{provider_id}:'
    worst_state = 'closed'
    worst_remaining = 0
    worst_reason = ''
    total_failures = 0

    def _merge(data: dict) -> None:
        nonlocal worst_state, worst_remaining, worst_reason, total_failures
        open_until = float(data.get('open_until') or 0)
        rem = int(open_until - now)
        state = data.get('state') or ('open' if rem > 0 else 'closed')
        if state == 'open' and rem <= 0:
            state = 'half_open'
        total_failures += int(data.get('failures') or 0)
        if state == 'open' and rem > worst_remaining:
            worst_state = 'open'
            worst_remaining = rem
            worst_reason = data.get('reason') or ''
        elif state == 'half_open' and worst_state != 'open':
            worst_state = 'half_open'
            worst_reason = data.get('reason') or ''

    r = _get_redis()
    if r is not None:
        try:
            keys = [prefix] if model else list(r.scan_iter(match=f'{prefix}*'))
            for k in keys:
                _merge(r.hgetall(k) or {})
            return {
                'state': worst_state,
                'cooldown_remaining_s': max(0, worst_remaining),
                'failures': total_failures,
                'reason': worst_reason or None,
            }
        except Exception:
            pass

    with _lock:
        for k, entry in _mem_circuits.items():
            if (model and k == prefix) or (not model and k.startswith(prefix)):
                _merge(entry)
    return {
        'state': worst_state,
        'cooldown_remaining_s': max(0, worst_remaining),
        'failures': total_failures,
        'reason': worst_reason or None,
    }


def get_all_provider_states() -> dict[str, dict]:
    """Return full state snapshot for all tracked provider/model circuits."""
    now = time.time()
    out: dict[str, dict] = {}
    r = _get_redis()
    if r is not None:
        try:
            for k in r.scan_iter(match='nexlab:ai:cb:*'):
                data = r.hgetall(k) or {}
                short = k.replace('nexlab:ai:cb:', '', 1)
                open_until = float(data.get('open_until') or 0)
                rem = max(0, int(open_until - now))
                state = data.get('state') or ('open' if rem > 0 else 'closed')
                if state == 'open' and rem <= 0:
                    state = 'half_open'
                out[short] = {
                    'state': state,
                    'cooldown_remaining_s': rem,
                    'failures': int(data.get('failures') or 0),
                    'backoff_level': int(data.get('backoff_level') or 0),
                    'reason': data.get('reason') or None,
                }
            return out
        except Exception:
            pass
    with _lock:
        for k, entry in _mem_circuits.items():
            short = k.replace('nexlab:ai:cb:', '', 1)
            open_until = float(entry.get('open_until') or 0)
            rem = max(0, int(open_until - now))
            state = entry.get('state') or ('open' if rem > 0 else 'closed')
            if state == 'open' and rem <= 0:
                state = 'half_open'
            out[short] = {
                'state': state,
                'cooldown_remaining_s': rem,
                'failures': int(entry.get('failures') or 0),
                'backoff_level': int(entry.get('backoff_level') or 0),
                'reason': entry.get('reason') or None,
            }
    return out


def all_open_circuits() -> dict[str, int]:
    """Snapshot of all currently open circuits (compat with rotation_status)."""
    return {
        k: v['cooldown_remaining_s']
        for k, v in get_all_provider_states().items()
        if v['state'] == 'open' and v['cooldown_remaining_s'] > 0
    }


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
    Uses an atomic Redis Lua script with guaranteed TTL, and a thread-safe
    TTL-bounded in-memory fallback so crashed workers never lock out a tenant.
    """
    global _redis_client, _redis_retry_after
    full_key = f'nexlab:ai:conc:{tenant_key}'
    r = _get_redis()
    if r is not None:
        try:
            acquired = r.eval(_ACQUIRE_SLOT_LUA, 1, full_key, int(max_concurrent), int(ttl_seconds))
            return bool(int(acquired or 0))
        except Exception:
            _redis_client = None
            _redis_retry_after = time.monotonic() + _REDIS_RETRY_COOLDOWN

    now = time.monotonic()
    with _lock:
        active = [exp for exp in _mem_slots.get(full_key, ()) if exp > now]
        if len(active) >= max_concurrent:
            _mem_slots[full_key] = active
            return False
        active.append(now + float(ttl_seconds))
        _mem_slots[full_key] = active
        return True


def release_concurrency_slot(tenant_key: str) -> None:
    global _redis_client, _redis_retry_after
    full_key = f'nexlab:ai:conc:{tenant_key}'
    r = _get_redis()
    if r is not None:
        try:
            r.eval(_RELEASE_SLOT_LUA, 1, full_key)
            return
        except Exception:
            _redis_client = None
            _redis_retry_after = time.monotonic() + _REDIS_RETRY_COOLDOWN

    now = time.monotonic()
    with _lock:
        active = [exp for exp in _mem_slots.get(full_key, ()) if exp > now]
        if active:
            active.pop(0)
        if active:
            _mem_slots[full_key] = active
        else:
            _mem_slots.pop(full_key, None)
