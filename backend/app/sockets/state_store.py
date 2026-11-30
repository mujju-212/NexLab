"""
Multi-node Socket.IO state store (`backend/app/sockets/state_store.py`).

Uses Redis (hashes, sets, and TTL keys) when `USE_REDIS=true` so live session
presence, latest screenshots, heartbeats, and Socket.IO rate limits work cleanly
across multiple Gunicorn/eventlet workers. Falls back transparently to bounded
in-memory structures when `USE_REDIS=false` or Redis is temporarily unreachable.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import deque
from typing import Any

_log = logging.getLogger(__name__)

_SCREENSHOT_TTL = 1800   # 30 min
_SOCKET_TTL = 14400      # 4 hours
_HEARTBEAT_TTL = 7200    # 2 hours
_MAX_LOCAL_SCREENSHOTS = 500
_MAX_LOCAL_HEARTBEATS = 5000
_MAX_LOCAL_RATE_BUCKETS = 5000
_MAX_LOCAL_SOCKETS = 10000
_MAX_LOCAL_SESSION_USERS = 10000

_RATE_LIMIT_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local max_calls = tonumber(ARGV[3])
local member = ARGV[4]
local ttl = tonumber(ARGV[5])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count >= max_calls then
    return 0
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, ttl)
return 1
"""

_REGISTER_SOCKET_LUA = """
local sid_key = KEYS[1]
local new_pair_key = KEYS[2]
local sid = ARGV[1]
local payload = ARGV[2]
local ttl = tonumber(ARGV[3])
local old_raw = redis.call('GET', sid_key)
if old_raw then
    local ok, old_meta = pcall(cjson.decode, old_raw)
    if ok and type(old_meta) == 'table' and old_meta[1] and old_meta[2] then
        local old_pair_key = 'nexlab:sio:su:' .. old_meta[1] .. ':' .. old_meta[2]
        if old_pair_key ~= new_pair_key then
            redis.call('SREM', old_pair_key, sid)
            if redis.call('SCARD', old_pair_key) == 0 then
                redis.call('DEL', old_pair_key)
            end
        end
    end
end
redis.call('SETEX', sid_key, ttl, payload)
redis.call('SADD', new_pair_key, sid)
redis.call('EXPIRE', new_pair_key, ttl)
return 1
"""

_UNREGISTER_SOCKET_LUA = """
local sid_key = KEYS[1]
local sid = ARGV[1]
local raw = redis.call('GET', sid_key)
redis.call('DEL', sid_key)
if not raw then
    return {false, 0}
end
local ok, meta = pcall(cjson.decode, raw)
if not ok or type(meta) ~= 'table' or not meta[1] or not meta[2] then
    return {false, 0}
local pair_key = 'nexlab:sio:su:' .. meta[1] .. ':' .. meta[2]
redis.call('SREM', pair_key, sid)
local rem = redis.call('SCARD', pair_key)
if rem == 0 then
    redis.call('DEL', pair_key)
end
return {raw, rem}
"""


def _evict_oldest(mapping: dict, max_size: int, fraction: float = 0.2) -> None:
    """Evict the oldest fraction of entries from `mapping` when it reaches `max_size`."""
    if len(mapping) < max_size:
        return
    evict_count = max(1, int(max_size * fraction))
    for _ in range(min(evict_count, len(mapping))):
        try:
            oldest_key = next(iter(mapping))
            mapping.pop(oldest_key, None)
        except StopIteration:
            break


def _get_redis_settings() -> tuple[bool, str]:
    """Read USE_REDIS / REDIS_URL from active Flask app config, falling back to os.environ."""
    use_redis = None
    redis_url = None
    try:
        from flask import current_app, has_app_context
        if has_app_context():
            cfg_use = current_app.config.get('USE_REDIS')
            if cfg_use is not None:
                use_redis = bool(cfg_use) if isinstance(cfg_use, bool) else str(cfg_use).lower() == 'true'
            cfg_url = current_app.config.get('REDIS_URL')
            if cfg_url:
                redis_url = str(cfg_url)
    except Exception:
        pass
    if use_redis is None:
        use_redis = os.environ.get('USE_REDIS', 'false').lower() == 'true'
    if not redis_url:
        redis_url = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    return use_redis, redis_url


class SocketStateStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._redis = None
        self._redis_url: str | None = None
        self._redis_checked = False
        self._redis_retry_after = 0.0

        # Bounded in-memory fallback structures
        self._screenshots: dict[tuple[str, str], dict[str, Any]] = {}
        self._active_sockets: dict[str, tuple[str, str, str, str]] = {}
        self._session_user_sids: dict[tuple[str, str], set[str]] = {}
        self._last_heartbeat: dict[tuple[str, str], float] = {}
        self._rate_buckets: dict[tuple[str, str], deque[float]] = {}

    def _get_redis(self):
        use_redis, url = _get_redis_settings()
        if not use_redis:
            return None
        with self._lock:
            now = time.monotonic()
            if self._redis is not None and self._redis_url == url:
                return self._redis
            if self._redis_checked and self._redis_url == url and now < self._redis_retry_after:
                return None
            self._redis_checked = True
            self._redis_url = url
            try:
                import redis
                client = redis.from_url(url, decode_responses=True, socket_connect_timeout=1.0, socket_timeout=1.0)
                client.ping()
                self._redis = client
                return self._redis
            except Exception as exc:
                self._redis = None
                self._redis_retry_after = now + 30.0
                _log.debug('[sockets.state_store] Redis unavailable, using local fallback: %s', exc)
                return None

    def _reset_redis(self) -> None:
        with self._lock:
            self._redis = None
            self._redis_retry_after = time.monotonic() + 30.0

    # ── Rate limiting ────────────────────────────────────────────────────────
    def allow_event(self, user_id: str, event_name: str, max_calls: int, window_sec: float) -> bool:
        if not user_id:
            return False
        r = self._get_redis()
        if r is not None:
            try:
                now = time.time()
                rkey = f"nexlab:sio:rl:{user_id}:{event_name}"
                member = f"{now:.6f}-{time.monotonic_ns()}"
                ttl = max(2, int(window_sec) + 2)
                allowed = r.eval(_RATE_LIMIT_LUA, 1, rkey, now, window_sec, max_calls, member, ttl)
                return bool(int(allowed or 0))
            except Exception:
                self._reset_redis()

        now = time.monotonic()
        key = (user_id, event_name)
        with self._lock:
            bucket = self._rate_buckets.pop(key, None)
            if bucket is None:
                _evict_oldest(self._rate_buckets, _MAX_LOCAL_RATE_BUCKETS)
                bucket = deque()
            self._rate_buckets[key] = bucket
            cutoff = now - window_sec
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_calls:
                return False
            bucket.append(now)
            return True

    # ── Active socket memberships ────────────────────────────────────────────
    def register_socket(self, sid: str, session_id: str, user_id: str, role: str, full_name: str) -> None:
        if not sid:
            return
        r = self._get_redis()
        if r is not None:
            try:
                payload = json.dumps([session_id, user_id, role, full_name])
                sid_key = f"nexlab:sio:sid:{sid}"
                pair_key = f"nexlab:sio:su:{session_id}:{user_id}"
                r.eval(_REGISTER_SOCKET_LUA, 2, sid_key, pair_key, sid, payload, _SOCKET_TTL)
                return
            except Exception:
                self._reset_redis()

        with self._lock:
            # Remove ghost membership if this sid was previously registered to another (session, user)
            prev = self._active_sockets.pop(sid, None)
            if prev and (prev[0], prev[1]) != (session_id, user_id):
                old_pair = (prev[0], prev[1])
                old_sids = self._session_user_sids.get(old_pair)
                if old_sids is not None:
                    old_sids.discard(sid)
                    if not old_sids:
                        self._session_user_sids.pop(old_pair, None)

            if len(self._active_sockets) >= _MAX_LOCAL_SOCKETS:
                evict_count = max(1, int(_MAX_LOCAL_SOCKETS * 0.2))
                for _ in range(min(evict_count, len(self._active_sockets))):
                    try:
                        evicted_sid = next(iter(self._active_sockets))
                    except StopIteration:
                        break
                    evicted_meta = self._active_sockets.pop(evicted_sid, None)
                    if evicted_meta:
                        evicted_pair = (evicted_meta[0], evicted_meta[1])
                        evicted_sids = self._session_user_sids.get(evicted_pair)
                        if evicted_sids is not None:
                            evicted_sids.discard(evicted_sid)
                            if not evicted_sids:
                                self._session_user_sids.pop(evicted_pair, None)
            self._active_sockets[sid] = (session_id, user_id, role, full_name)

            new_pair = (session_id, user_id)
            sids = self._session_user_sids.pop(new_pair, None)
            if sids is None:
                if len(self._session_user_sids) >= _MAX_LOCAL_SESSION_USERS:
                    evict_count = max(1, int(_MAX_LOCAL_SESSION_USERS * 0.2))
                    for _ in range(min(evict_count, len(self._session_user_sids))):
                        try:
                            evicted_pair = next(iter(self._session_user_sids))
                        except StopIteration:
                            break
                        evicted_sids = self._session_user_sids.pop(evicted_pair, None) or ()
                        for esid in evicted_sids:
                            self._active_sockets.pop(esid, None)
                sids = set()
            sids.add(sid)
            self._session_user_sids[new_pair] = sids

    def unregister_socket(self, sid: str) -> tuple[tuple[str, str, str, str] | None, bool]:
        """Remove `sid` and return `(meta, has_remaining_sids_for_user_in_session)`."""
        if not sid:
            return None, False
        r = self._get_redis()
        if r is not None:
            try:
                res = r.eval(_UNREGISTER_SOCKET_LUA, 1, f"nexlab:sio:sid:{sid}", sid)
                if not res or not res[0]:
                    return None, False
                raw, remaining = res[0], int(res[1] or 0)
                meta_list = json.loads(raw)
                meta = (meta_list[0], meta_list[1], meta_list[2], meta_list[3])
                return meta, remaining > 0
            except Exception:
                self._reset_redis()

        with self._lock:
            meta = self._active_sockets.pop(sid, None)
            if not meta:
                return None, False
            pair_key = (meta[0], meta[1])
            sids = self._session_user_sids.get(pair_key)
            if sids is not None:
                sids.discard(sid)
                if not sids:
                    self._session_user_sids.pop(pair_key, None)
                    return meta, False
                return meta, True
            return meta, False

    def leave_session_socket(self, sid: str | None, session_id: str, user_id: str) -> bool:
        """Remove `sid` from `(session_id, user_id)` and return True if other tabs remain."""
        r = self._get_redis()
        if r is not None:
            try:
                pair_key = f"nexlab:sio:su:{session_id}:{user_id}"
                if sid:
                    res = r.eval(_UNREGISTER_SOCKET_LUA, 1, f"nexlab:sio:sid:{sid}", sid)
                    if res and res[0]:
                        meta_list = json.loads(res[0])
                        if (meta_list[0], meta_list[1]) == (session_id, user_id):
                            return int(res[1] or 0) > 0
                    r.srem(pair_key, sid)
                remaining = int(r.scard(pair_key) or 0)
                if remaining == 0:
                    r.delete(pair_key)
                return remaining > 0
            except Exception:
                self._reset_redis()

        with self._lock:
            if sid:
                prev = self._active_sockets.pop(sid, None)
                if prev and (prev[0], prev[1]) != (session_id, user_id):
                    old_sids = self._session_user_sids.get((prev[0], prev[1]))
                    if old_sids is not None:
                        old_sids.discard(sid)
                        if not old_sids:
                            self._session_user_sids.pop((prev[0], prev[1]), None)
            pair_key = (session_id, user_id)
            sids = self._session_user_sids.get(pair_key)
            if sids is not None:
                if sid:
                    sids.discard(sid)
                if not sids:
                    self._session_user_sids.pop(pair_key, None)
                    return False
                return True
            return False

    # ── Heartbeat timestamps ─────────────────────────────────────────────────
    def get_last_heartbeat(self, session_id: str, student_id: str) -> float | None:
        r = self._get_redis()
        if r is not None:
            try:
                val = r.get(f"nexlab:sio:hb:{session_id}:{student_id}")
                return float(val) if val is not None else None
            except Exception:
                self._reset_redis()
        with self._lock:
            return self._last_heartbeat.get((session_id, student_id))

    def set_last_heartbeat(self, session_id: str, student_id: str, ts: float) -> None:
        r = self._get_redis()
        if r is not None:
            try:
                r.setex(f"nexlab:sio:hb:{session_id}:{student_id}", _HEARTBEAT_TTL, str(ts))
                return
            except Exception:
                self._reset_redis()
        with self._lock:
            key = (session_id, student_id)
            self._last_heartbeat.pop(key, None)
            _evict_oldest(self._last_heartbeat, _MAX_LOCAL_HEARTBEATS)
            self._last_heartbeat[key] = ts

    # ── Latest screenshots ───────────────────────────────────────────────────
    def set_screenshot(self, session_id: str, student_id: str, payload: dict[str, Any]) -> None:
        r = self._get_redis()
        if r is not None:
            try:
                hkey = f"nexlab:sio:shots:{session_id}"
                pipe = r.pipeline()
                pipe.hset(hkey, student_id, json.dumps(payload))
                pipe.expire(hkey, _SCREENSHOT_TTL)
                pipe.execute()
                return
            except Exception:
                self._reset_redis()
        with self._lock:
            key = (session_id, student_id)
            self._screenshots.pop(key, None)
            _evict_oldest(self._screenshots, _MAX_LOCAL_SCREENSHOTS)
            self._screenshots[key] = payload

    def get_screenshot(self, session_id: str, student_id: str) -> dict[str, Any] | None:
        r = self._get_redis()
        if r is not None:
            try:
                raw = r.hget(f"nexlab:sio:shots:{session_id}", student_id)
                return json.loads(raw) if raw else None
            except Exception:
                self._reset_redis()
        with self._lock:
            return self._screenshots.get((session_id, student_id))

    def list_session_screenshots(self, session_id: str) -> list[tuple[str, dict[str, Any]]]:
        r = self._get_redis()
        if r is not None:
            try:
                raw_map = r.hgetall(f"nexlab:sio:shots:{session_id}") or {}
                out = []
                for stid, raw in raw_map.items():
                    try:
                        out.append((stid, json.loads(raw)))
                    except Exception:
                        continue
                return out
            except Exception:
                self._reset_redis()
        with self._lock:
            return [
                (stid, shot)
                for (sid, stid), shot in list(self._screenshots.items())
                if sid == session_id
            ]


state_store = SocketStateStore()
