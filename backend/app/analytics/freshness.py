"""
Analytics freshness layer (Redis-backed with automatic process-local fallback).

Why this exists
---------------
Analytics is read far more often than it is written, but a read must never show
a number that is older than the last write to the rows behind it. This module
gives us both: a fast Redis (or in-memory) cache for expensive aggregates,
invalidated immediately by SQLAlchemy write hooks instead of waiting on a
nightly job.

Two primitives
--------------
``bump(institution_id)``
    Called automatically via SQLAlchemy flush hooks whenever a row that can
    move an analytics number is inserted/updated/deleted. Increments a
    per-institution + global version counter in Redis (and locally).

``cached(key, producer, ttl, institution_id)``
    Returns the cached payload while the version is unchanged and the TTL has
    not expired, otherwise recomputes and stores it.
"""

import hashlib
import json as _json
import os
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

_lock = threading.RLock()

# Process-local fallback store
_versions: Dict[str, int] = {}
_entries: Dict[str, Tuple[int, float, Any]] = {}
_MAX_ENTRIES = 5000

DEFAULT_TTL = 60.0  # seconds

# Lazy Redis client (never blocks startup; retries after cooldown on failure)
_redis_client = None
_redis_retry_after = 0.0
_REDIS_PREFIX = 'nexlab:analytics:'


def _get_redis():
    """Return a live Redis client if REDIS_URL is configured and reachable, else None."""
    global _redis_client, _redis_retry_after
    now = time.monotonic()
    if _redis_client is not None:
        return _redis_client
    if now < _redis_retry_after:
        return None
    url = os.environ.get('REDIS_URL', '').strip()
    if not url or not url.startswith(('redis://', 'rediss://')):
        _redis_retry_after = now + 300.0
        return None
    try:
        import redis
        client = redis.from_url(
            url,
            socket_connect_timeout=0.25,
            socket_timeout=0.25,
            decode_responses=True,
        )
        client.ping()
        _redis_client = client
        return _redis_client
    except Exception:
        _redis_client = None
        _redis_retry_after = now + 30.0
        return None


def _drop_redis():
    global _redis_client, _redis_retry_after
    _redis_client = None
    _redis_retry_after = time.monotonic() + 30.0


def _key(institution_id: Optional[str]) -> str:
    return institution_id or '_global'


def version(institution_id: Optional[str] = None) -> int:
    """None returns the global counter (moves on *any* analytics-affecting write)."""
    k = _key(institution_id)
    r = _get_redis()
    if r is not None:
        try:
            if k == '_global':
                raw = r.get(f'{_REDIS_PREFIX}ver:_global')
                if raw is not None:
                    return int(raw)
            else:
                vals = r.mget(f'{_REDIS_PREFIX}ver:{k}', f'{_REDIS_PREFIX}ver:_global')
                if any(v is not None for v in vals):
                    return sum(int(v) for v in vals if v is not None)
        except Exception:
            _drop_redis()
    with _lock:
        if k == '_global':
            return _versions.get('_global', 0)
        return _versions.get(k, 0) + _versions.get('_global', 0)


def bump(institution_id: Optional[str] = None) -> None:
    """Invalidate every cached analytics payload for an institution."""
    k = _key(institution_id)
    r = _get_redis()
    if r is not None:
        try:
            r.incr(f'{_REDIS_PREFIX}ver:{k}')
        except Exception:
            _drop_redis()

    with _lock:
        _versions[k] = _versions.get(k, 0) + 1
        stale = list(_entries.keys()) if k == '_global' else [ck for ck in _entries if ck.startswith(k + '|')]
        for ck in stale:
            _entries.pop(ck, None)


def clear() -> None:
    with _lock:
        _entries.clear()


def cached(
    key: str,
    producer: Callable[[], Any],
    ttl: float = DEFAULT_TTL,
    institution_id: Optional[str] = None,
) -> Any:
    """Version-aware, TTL-bounded memoisation (Redis when available, else local)."""
    k = _key(institution_id)
    ck = f'{k}|{key}'
    v = version(institution_id)

    r = _get_redis()
    if r is not None:
        try:
            rk = f'{_REDIS_PREFIX}fn:{v}:{hashlib.sha1(ck.encode("utf-8")).hexdigest()[:24]}'
            raw = r.get(rk)
            if raw is not None:
                return _json.loads(raw)
        except Exception:
            _drop_redis()

    with _lock:
        hit = _entries.get(ck)
        if hit is not None:
            hit_version, computed_at, payload = hit
            if hit_version == v and (time.monotonic() - computed_at) < ttl:
                import copy
                return copy.deepcopy(payload)

    payload = producer()

    r = _get_redis()
    if r is not None:
        try:
            rk = f'{_REDIS_PREFIX}fn:{v}:{hashlib.sha1(ck.encode("utf-8")).hexdigest()[:24]}'
            r.setex(rk, max(5, int(ttl)), _json.dumps(payload, default=str))
        except Exception:
            _drop_redis()

    with _lock:
        if ck not in _entries:
            while len(_entries) >= _MAX_ENTRIES:
                del _entries[next(iter(_entries))]
        _entries[ck] = (v, time.monotonic(), payload)
    return payload


def stats() -> Dict[str, Any]:
    with _lock:
        return {
            'backend': 'redis' if _get_redis() is not None else 'memory',
            'entries': len(_entries),
            'institutions': {k: v for k, v in _versions.items()},
        }


# ── Automatic invalidation on write ───────────────────────────────────────────
_installed = False

# Any of these changing can move a KPI, a trend, a risk score, or a rank.
_WATCHED_TABLES = {
    'grades',
    'session_attendance',
    'proctor_events',
    'code_attempts',
    'concept_mastery',
    'focus_scores',
    'hint_logs',
    'lab_sessions',
    'exam_attempts',
    'exams',
    'academic_years',
    'analytics_config',
    'interventions',
    'ai_usage_log',
    'ai_policies',
    'session_feedback',
    'sections',
    'section_students',
    'section_subjects',
    'users',
    'experiments',
    'batches',
    'departments',
    'plagiarism_flags',
}


_PENDING_DIRTY_KEY = '_analytics_dirty_institutions'


def install_hooks() -> None:
    """
    Attach session lifecycle hooks to SQLAlchemy so *every* write path — API
    route, background job, CLI script — invalidates analytics on commit without
    having to remember to call ``bump()``.
    """
    global _installed
    if _installed:
        return

    from sqlalchemy import event
    from sqlalchemy.orm import Session

    @event.listens_for(Session, 'after_flush')
    def _after_flush(session, flush_context):  # noqa: ARG001
        pending = session.info.setdefault(_PENDING_DIRTY_KEY, set())
        req_inst_id = None
        try:
            from flask import g, has_request_context
            if has_request_context():
                req_inst_id = getattr(g, 'institution_id', None)
        except Exception:
            req_inst_id = None
        for obj in list(session.new) + list(session.dirty) + list(session.deleted):
            table = getattr(getattr(obj, '__table__', None), 'name', None)
            if table in _WATCHED_TABLES:
                inst_id = getattr(obj, 'institution_id', None)
                pending.add(inst_id if inst_id is not None else req_inst_id)

    @event.listens_for(Session, 'after_commit')
    def _after_commit(session):
        pending = session.info.pop(_PENDING_DIRTY_KEY, None)
        if pending:
            for inst_id in pending:
                bump(inst_id)

    @event.listens_for(Session, 'after_rollback')
    def _after_rollback(session):
        session.info.pop(_PENDING_DIRTY_KEY, None)

    _installed = True


# ── HTTP response cache for analytics endpoints ──────────────────────────────
def init_http_cache(app, ttl: float = 45.0) -> None:
    """
    Cache GET /api/.../analytics... responses keyed by (verified institution_id,
    sub, role, version, canonical path + sorted query) in Redis when reachable,
    or in-process memory otherwise. Entries carry the freshness version they were
    produced under, so any write to a watched table makes them misses immediately.
    """
    from urllib.parse import urlencode
    from flask import Response, g, request

    _store: Dict[str, Tuple[int, float, Any]] = {}
    _store_lock = threading.RLock()

    def _eligible() -> bool:
        return (
            request.method == 'GET'
            and '/analytics' in request.path
            and not app.config.get('TESTING')
        )

    def _canonical_cache_key(inst_id: Optional[str], sub: str, role: str) -> str:
        qs = urlencode(sorted(request.args.items(multi=True)))
        path_with_qs = f'{request.path}?{qs}' if qs else request.path
        return f'{inst_id or "_global"}|{sub}|{role}|{path_with_qs}'

    def _verify_claims() -> Optional[Dict[str, Any]]:
        try:
            from flask_jwt_extended import verify_jwt_in_request, get_jwt
            from app.auth.utils import _is_force_logged_out

            verify_jwt_in_request(optional=False)
            claims = get_jwt() or {}
            if not claims or not claims.get('sub'):
                return None
            if claims.get('must_change_password') or claims.get('imp'):
                return None
            if _is_force_logged_out(claims):
                return None
            db_role = getattr(g, '_db_role', None)
            if db_role is None or claims.get('role') != db_role:
                return None
            return claims
        except Exception:
            return None

    @app.before_request
    def _analytics_cache_hit():
        if not _eligible():
            return None
        claims = _verify_claims()
        if claims is None:
            g._analytics_cache_key = None
            g._analytics_cache_version = None
            return None

        inst_id = claims.get('institution_id') or None
        sub = str(claims.get('sub'))
        role = str(getattr(g, '_db_role', None) or '')
        key = _canonical_cache_key(inst_id, sub, role)
        v = version(inst_id)
        g._analytics_cache_key = key
        g._analytics_cache_version = v

        r = _get_redis()
        if r is not None:
            try:
                rk = f'{_REDIS_PREFIX}http:{v}:{hashlib.sha1(key.encode("utf-8")).hexdigest()[:24]}'
                cached_body = r.get(rk)
                if cached_body is not None:
                    resp = Response(cached_body, mimetype='application/json')
                    resp.headers['X-Analytics-Cache'] = 'hit-redis'
                    resp.headers['Cache-Control'] = 'private, max-age=15, stale-while-revalidate=30'
                    return resp
            except Exception:
                _drop_redis()

        with _store_lock:
            hit = _store.get(key)
        if hit and hit[0] == v and (time.monotonic() - hit[1]) < ttl:
            resp = Response(hit[2], mimetype='application/json')
            resp.headers['X-Analytics-Cache'] = 'hit-mem'
            resp.headers['Cache-Control'] = 'private, max-age=15, stale-while-revalidate=30'
            return resp
        return None

    @app.after_request
    def _analytics_cache_store(response):
        if not _eligible() or response.status_code != 200 or not response.is_json:
            return response
        if response.headers.get('X-Analytics-Cache', '').startswith('hit-'):
            return response
        key = getattr(g, '_analytics_cache_key', None)
        v = getattr(g, '_analytics_cache_version', None)
        if key is None or v is None:
            return response
        try:
            payload = response.get_data(as_text=True)
        except Exception:
            return response

        stored_backend = 'stored-mem'
        r = _get_redis()
        if r is not None:
            try:
                rk = f'{_REDIS_PREFIX}http:{v}:{hashlib.sha1(key.encode("utf-8")).hexdigest()[:24]}'
                r.setex(rk, max(5, int(ttl)), payload)
                stored_backend = 'stored-redis'
            except Exception:
                _drop_redis()

        with _store_lock:
            if len(_store) > 2000:
                _store.clear()
            _store[key] = (v, time.monotonic(), payload)

        response.headers['X-Analytics-Cache'] = stored_backend
        response.headers['Cache-Control'] = 'private, max-age=15, stale-while-revalidate=30'
        return response
