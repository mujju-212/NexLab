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
                return payload

    payload = producer()

    r = _get_redis()
    if r is not None:
        try:
            rk = f'{_REDIS_PREFIX}fn:{v}:{hashlib.sha1(ck.encode("utf-8")).hexdigest()[:24]}'
            r.setex(rk, max(5, int(ttl)), _json.dumps(payload, default=str))
        except Exception:
            _drop_redis()

    with _lock:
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


def install_hooks() -> None:
    """
    Attach a flush hook to the SQLAlchemy session so *every* write path — API
    route, background job, CLI script — invalidates analytics without having to
    remember to call ``bump()``.
    """
    global _installed
    if _installed:
        return

    from sqlalchemy import event
    from sqlalchemy.orm import Session

    @event.listens_for(Session, 'after_flush')
    def _after_flush(session, flush_context):  # noqa: ARG001
        touched = set()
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
                touched.add(inst_id if inst_id is not None else req_inst_id)
        for inst_id in touched:
            bump(inst_id)

    _installed = True


# ── HTTP response cache for analytics endpoints ──────────────────────────────
def init_http_cache(app, ttl: float = 45.0) -> None:
    """
    Cache GET /api/.../analytics... responses keyed by (auth subject, version,
    full path + query) in Redis when reachable, or in-process memory otherwise.
    Entries carry the freshness version they were produced under, so any write
    to a watched table makes them misses immediately.
    """
    from flask import Response, request

    _store: Dict[str, Tuple[int, float, Any]] = {}
    _store_lock = threading.RLock()

    def _subject_key() -> str:
        auth = request.headers.get('Authorization', '') or request.cookies.get('access_token', '')
        return hashlib.sha1(auth.encode('utf-8')).hexdigest()[:16] if auth else 'anon'

    def _eligible() -> bool:
        return (
            request.method == 'GET'
            and '/analytics' in request.path
            and not app.config.get('TESTING')
        )

    def _request_institution_id() -> Optional[str]:
        from flask import g
        iid = getattr(g, 'institution_id', None)
        if iid:
            return iid
        auth = request.headers.get('Authorization', '')
        token = auth[7:].strip() if auth.lower().startswith('bearer ') else (request.cookies.get('access_token', '') or '').strip()
        if token:
            try:
                import base64
                parts = token.split('.')
                if len(parts) == 3:
                    pad = '=' * (-len(parts[1]) % 4)
                    claims = _json.loads(base64.urlsafe_b64decode(parts[1] + pad).decode('utf-8'))
                    return claims.get('institution_id') or claims.get('iid')
            except Exception:
                pass
        return None

    @app.before_request
    def _analytics_cache_hit():
        if not _eligible():
            return None
        inst_id = _request_institution_id()
        key = f'{inst_id or "_global"}|{_subject_key()}|{request.full_path}'
        v = version(inst_id)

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
        inst_id = _request_institution_id()
        key = f'{inst_id or "_global"}|{_subject_key()}|{request.full_path}'
        v = version(inst_id)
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
