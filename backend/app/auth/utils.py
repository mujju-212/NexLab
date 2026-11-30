from datetime import datetime
from functools import wraps
from flask import g, jsonify, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt

# Endpoints a user may still call while their password is forced-expired —
# enough to change the password and read their own identity. Everything else
# returns 403 PASSWORD_CHANGE_REQUIRED.
_PASSWORD_GATE_EXEMPT = (
    '/api/auth/change-password',
    '/api/auth/me',
    '/api/auth/logout',
)


def _password_change_block(claims: dict):
    """
    403 response when the user's credentials are admin-issued temp passwords
    they have not replaced yet. Returns None when the request may proceed.
    """
    db_mcp = getattr(g, '_db_must_change_password', None)
    if not (db_mcp if db_mcp is not None else claims.get('must_change_password')):
        return None
    path = (request.path or '').rstrip('/')
    if path in _PASSWORD_GATE_EXEMPT:
        return None
    return jsonify({
        'error': 'You must change your password before continuing.',
        'code': 'PASSWORD_CHANGE_REQUIRED',
    }), 403


import threading as _threading
import time as _time

_FORCE_LOGOUT_CACHE_LOCK = _threading.Lock()
_FORCE_LOGOUT_CACHE: dict = {}  # Retained as empty compat symbol; no cross-request TTL caching.


def invalidate_force_logout_cache(user_id: str = None) -> None:
    """Clear per-request auth memoization (no-op for cross-worker cache, which is disabled)."""
    try:
        memo = getattr(g, '_auth_revoked_memo', None)
        if memo is not None:
            if user_id:
                for k in [k for k in memo if k[0] == user_id]:
                    memo.pop(k, None)
            else:
                memo.clear()
    except RuntimeError:
        pass


invalidate_auth_cache = invalidate_force_logout_cache
_AUTH_USER_CACHE = _FORCE_LOGOUT_CACHE


def _force_logout_response():
    return jsonify({
        'error': 'Your session is invalid or has expired. Please log in again.'
    }), 401


def _is_force_logged_out(claims: dict) -> bool:
    """Reject revoked, inactive, suspended, deleted, or tenant-blocked sessions.

    Queries user and institution state directly on every request (memoized only
    within the current Flask request ``g``) so revocation, role changes, and
    tenant suspensions take effect immediately across all workers.
    """
    iat = claims.get('iat')
    uid = claims.get('sub')
    if not iat or not uid:
        g._db_role = None
        return True

    memo_key = (uid, iat, claims.get('iat_f'), bool(claims.get('imp')), claims.get('institution_id'))
    memo = getattr(g, '_auth_revoked_memo', None)
    if memo is not None and memo_key in memo:
        revoked, db_role, db_inst_id, db_mcp = memo[memo_key]
        g._db_role = db_role
        g._db_institution_id = db_inst_id
        g._db_must_change_password = db_mcp
        return revoked

    from app.extensions import db
    from app.models.user import User
    queried = db.session.query(
        User.id, User.force_logout_at, User.status, User.suspended_until,
        User.is_active, User.institution_id, User.role, User.must_change_password,
    ).filter_by(id=uid).first()
    row = tuple(queried) if queried else None
    if not row:
        g._db_role = None
        return True
    force_dt = row[1]
    suspended = (row[2] == 'suspended') and (
        row[3] is None or row[3] > datetime.utcnow())
    user_active = bool(row[4])
    institution_id = row[5]
    db_role = row[6]
    db_mcp = bool(row[7]) if len(row) > 7 else bool(claims.get('must_change_password'))
    g._db_role = db_role
    g._db_institution_id = institution_id
    g._db_must_change_password = db_mcp
    if db_role != 'platform_admin' and 'institution_id' in claims and claims.get('institution_id') != institution_id:
        return True

    if not user_active or suspended:
        return True

    imp = claims.get('imp')
    if imp:
        from app.models.governance import ImpersonationSession
        sid = imp.get('sid') if isinstance(imp, dict) else None
        if not sid:
            return True
        imp_row = db.session.query(
            ImpersonationSession.ended_at, ImpersonationSession.revoked
        ).filter_by(id=sid).first()
        if not imp_row or imp_row[0] is not None or imp_row[1]:
            return True

    if institution_id:
        from app.models.institution import Institution
        institution_active = db.session.query(Institution.is_active).filter_by(
            id=institution_id).scalar()
        if institution_active is not True:
            return True

    if force_dt is None:
        res = False
    else:
        # 'iat_f' preserves sub-second precision; older tokens only have integer iat.
        iat_f = claims.get('iat_f')
        if iat_f is not None:
            res = force_dt > datetime.utcfromtimestamp(float(iat_f))
        else:
            from datetime import timedelta as _td
            res = force_dt > datetime.utcfromtimestamp(float(iat)) + _td(seconds=1)
    if memo is None:
        g._auth_revoked_memo = {memo_key: (res, db_role, institution_id, db_mcp)}
    else:
        memo[memo_key] = (res, db_role, institution_id, db_mcp)
    return res


def validate_manual_token_user(token: str):
    """Decode and validate a manually supplied JWT access token.

    Returns ``(user, None)`` on success, or
    ``(None, (jsonify({'error': msg}), status_code))`` on failure:
      - 401 for invalid, expired, or revoked tokens
      - 403 for suspended/inactive users, forced password change, or inactive institution
    """
    from flask_jwt_extended import decode_token
    from app.extensions import db
    from app.models.user import User

    if not token or not isinstance(token, str):
        return None, (jsonify({'error': 'Invalid authorization token'}), 401)
    try:
        decoded = decode_token(token)
    except Exception:
        return None, (jsonify({'error': 'Invalid or expired authorization token'}), 401)

    uid = decoded.get('sub')
    iat = decoded.get('iat')
    if not uid or not iat:
        return None, (jsonify({'error': 'Invalid authorization token'}), 401)

    user = db.session.get(User, uid)
    if not user or not user.is_active:
        return None, (jsonify({'error': 'Account not found or inactive'}), 403)

    if user.status == 'suspended' and (
        user.suspended_until is None or user.suspended_until > datetime.utcnow()
    ):
        return None, (jsonify({'error': 'Account suspended'}), 403)

    if user.must_change_password:
        return None, (jsonify({
            'error': 'You must change your password before continuing.',
            'code': 'PASSWORD_CHANGE_REQUIRED',
        }), 403)

    if user.institution_id:
        from app.models.institution import Institution
        inst_active = db.session.query(Institution.is_active).filter_by(
            id=user.institution_id
        ).scalar()
        if inst_active is not True:
            return None, (jsonify({'error': 'Institution is suspended or inactive'}), 403)

    if _is_force_logged_out(decoded):
        return None, _force_logout_response()

    imp_block = _impersonation_write_block(decoded)
    if imp_block is not None:
        return None, imp_block

    return user, None


def _impersonation_write_block(claims):
    """
    Impersonated sessions are READ-ONLY by policy. The minted token carries
    the TARGET's role, so role checks alone would happily let an impersonated
    instructor save grades or an impersonated student hijack the account via
    change-password — every non-GET request on an impersonation token is
    refused here, except ending the session itself.
    """
    if not claims.get('imp') or request.method in ('GET', 'HEAD', 'OPTIONS'):
        return None
    path = (request.path or '').rstrip('/')
    if path == '/api/admin/impersonation/end':
        return None
    return jsonify({
        'error': 'Read-only mode: this action is not available while impersonating.',
        'code': 'IMPERSONATING',
    }), 403


def reject_if_impersonating():
    """Explicit guard for JWT-handling routes outside the decorators."""
    return _impersonation_write_block(get_jwt())


def require_auth(f):
    """Verify JWT and inject user context into Flask g"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.method == 'OPTIONS':
            return f(*args, **kwargs)
        verify_jwt_in_request()
        claims = get_jwt()
        if _is_force_logged_out(claims):
            return _force_logout_response()
        blocked = _password_change_block(claims)
        if blocked:
            return blocked
        blocked = _impersonation_write_block(claims)
        if blocked:
            return blocked
        g.user_id        = claims['sub']
        g.institution_id = getattr(g, '_db_institution_id', claims.get('institution_id'))
        g.role           = getattr(g, '_db_role', None) or claims.get('role')
        return f(*args, **kwargs)
    return decorated


def require_role(*roles):
    """Restrict endpoint to specific roles"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if request.method == 'OPTIONS':
                return f(*args, **kwargs)
            verify_jwt_in_request()
            claims = get_jwt()
            if _is_force_logged_out(claims):
                return _force_logout_response()
            blocked = _password_change_block(claims)
            if blocked:
                return blocked
            token_role = claims.get('role')
            db_role = getattr(g, '_db_role', None)
            if token_role not in roles or db_role not in roles:
                return jsonify({'error': 'Insufficient permissions'}), 403
            blocked = _impersonation_write_block(claims)
            if blocked:
                return blocked
            g.user_id        = claims['sub']
            g.institution_id = getattr(g, '_db_institution_id', claims.get('institution_id'))
            g.role           = db_role
            return f(*args, **kwargs)
        return decorated
    return decorator


def require_institution(f):
    """Ensure request comes from an institution user (not platform_admin)"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.method == 'OPTIONS':
            return f(*args, **kwargs)
        verify_jwt_in_request()
        claims = get_jwt()
        if _is_force_logged_out(claims):
            return _force_logout_response()
        blocked = _password_change_block(claims)
        if blocked:
            return blocked
        eff_inst_id = getattr(g, '_db_institution_id', claims.get('institution_id'))
        if not eff_inst_id:
            return jsonify({'error': 'Institution context required'}), 403
        blocked = _impersonation_write_block(claims)
        if blocked:
            return blocked
        g.user_id        = claims['sub']
        g.institution_id = eff_inst_id
        g.role           = getattr(g, '_db_role', None) or claims.get('role')
        return f(*args, **kwargs)
    return decorated



def build_jwt_claims(user):
    """Build additional claims for JWT token"""
    import time as _t
    return {
        'institution_id': user.institution_id,
        'role': user.role,
        'full_name': user.full_name,
        'must_change_password': bool(user.must_change_password),
        # float-precision issue time — the force-logout check needs more
        # resolution than flask-jwt's whole-second 'iat'.
        'iat_f': _t.time(),
    }
