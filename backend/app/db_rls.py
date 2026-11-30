"""PostgreSQL Row-Level Security (RLS) tenant context hooks.

Sets transaction-local PostgreSQL session settings:
  - ``app.institution_id``: active tenant institution ID (UUID string or empty)
  - ``app.rls_bypass``: ``'on'`` for platform-level bypass, otherwise ``'off'``

On non-PostgreSQL dialects (such as SQLite in local dev/testing), the SQL
execution is a safe no-op while the active context is still tracked via a
contextvar / Flask ``g`` so tests and middleware can inspect it.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Optional

from sqlalchemy import event, text

logger = logging.getLogger(__name__)

_rls_context_var: ContextVar[Dict[str, Any]] = ContextVar(
    'nexlab_rls_context',
    default={'institution_id': '', 'bypass': False},
)


def get_active_rls_context() -> Dict[str, Any]:
    """Return a copy of the currently active RLS tenant context."""
    ctx = _rls_context_var.get()
    return {
        'institution_id': ctx.get('institution_id') or '',
        'bypass': bool(ctx.get('bypass', False)),
    }


def _apply_rls_to_connection(conn, institution_id: str, bypass: bool) -> None:
    if conn is None or conn.dialect.name != 'postgresql':
        return
    bypass_val = 'on' if bypass else 'off'
    conn.execute(
        text("SELECT set_config('app.institution_id', :inst_id, true), set_config('app.rls_bypass', :bypass_val, true)"),
        {'inst_id': institution_id or '', 'bypass_val': bypass_val},
    )


def set_rls_tenant_context(
    institution_id: Optional[str],
    bypass: bool = False,
    session=None,
) -> Dict[str, Any]:
    """Set the active RLS tenant context for the current request/transaction.

    Uses ``SET LOCAL`` semantics (via ``set_config(..., true)``) on PostgreSQL
    so values are strictly scoped to the current transaction and never leak
    across pooled connections.
    """
    normalized_inst = str(institution_id).strip() if institution_id else ''
    normalized_bypass = bool(bypass)
    ctx = {'institution_id': normalized_inst, 'bypass': normalized_bypass}
    _rls_context_var.set(ctx)

    try:
        from flask import g, has_app_context
        if has_app_context():
            g.rls_context = ctx
    except Exception:
        pass

    if session is not None:
        is_pg = False
        try:
            conn = session.connection()
            is_pg = conn is not None and conn.dialect.name == 'postgresql'
            _apply_rls_to_connection(conn, normalized_inst, normalized_bypass)
        except Exception as exc:
            if is_pg:
                logger.error('Failed to apply PostgreSQL RLS context on session: %s', exc)
                raise
            logger.debug('Skipping RLS context application on non-PostgreSQL session: %s', exc)
    else:
        is_pg = False
        try:
            from flask import has_app_context
            if has_app_context():
                from app.extensions import db
                is_pg = db.engine.dialect.name == 'postgresql'
                if is_pg and db.session().in_transaction():
                    _apply_rls_to_connection(db.session.connection(), normalized_inst, normalized_bypass)
        except Exception as exc:
            if is_pg:
                logger.error('Failed to apply PostgreSQL RLS context on db.session: %s', exc)
                raise
            logger.debug('Skipping RLS context application outside active PostgreSQL transaction: %s', exc)

    return dict(ctx)


def reset_rls_tenant_context() -> None:
    """Reset the active RLS tenant context back to closed default (empty, no bypass)."""
    default_ctx = {'institution_id': '', 'bypass': False}
    _rls_context_var.set(default_ctx)
    try:
        from flask import g, has_app_context
        if has_app_context():
            g.rls_context = dict(default_ctx)
    except Exception:
        pass


@contextmanager
def rls_bypass_context(session=None):
    """Temporarily set ``app.rls_bypass = 'on'`` for narrow pre-auth lookups.

    Always restores the previous context (or closed default if none) in
    ``finally`` so bypass never leaks beyond the ``with`` block.
    """
    prev = get_active_rls_context()
    set_rls_tenant_context(
        prev.get('institution_id') or '',
        bypass=True,
        session=session,
    )
    try:
        yield
    finally:
        try:
            set_rls_tenant_context(
                prev.get('institution_id') or '',
                bypass=bool(prev.get('bypass', False)),
                session=session,
            )
        except Exception as exc:
            logger.debug('Skipping RLS context restore after error: %s', exc)
            prev_ctx = {
                'institution_id': str(prev.get('institution_id') or '').strip(),
                'bypass': bool(prev.get('bypass', False)),
            }
            _rls_context_var.set(prev_ctx)
            try:
                from flask import g, has_app_context
                if has_app_context():
                    g.rls_context = dict(prev_ctx)
            except Exception:
                pass


def _resolve_request_rls_context():
    """Extract (institution_id, bypass) from an authenticated JWT if present."""
    try:
        from flask import current_app, g
        from flask_jwt_extended import verify_jwt_in_request, get_jwt
        verify_jwt_in_request(optional=True)
        claims = get_jwt() or {}
        if not claims:
            return '', False
        role = claims.get('role')
        inst_id = claims.get('institution_id') or ''

        from app.extensions import db as app_db
        sqla_ext = current_app.extensions.get('sqlalchemy') if current_app else None
        if sqla_ext is app_db:
            from app.auth.utils import _is_force_logged_out
            with rls_bypass_context():
                if _is_force_logged_out(claims):
                    return '', False
            db_role = getattr(g, '_db_role', None)
            db_inst_id = getattr(g, '_db_institution_id', None)
            eff_inst_id = (db_inst_id if db_inst_id is not None else inst_id) or ''
            bypass = (role == 'platform_admin' and db_role == 'platform_admin')
            return eff_inst_id, bypass

        db_role = getattr(g, '_db_role', None)
        if db_role is not None:
            return inst_id, (role == 'platform_admin' and db_role == 'platform_admin')
        return inst_id, (role == 'platform_admin')
    except Exception as exc:
        from flask_jwt_extended.exceptions import JWTExtendedException
        from jwt.exceptions import PyJWTError
        if isinstance(exc, (JWTExtendedException, PyJWTError)):
            logger.debug('[rls] unauthenticated or invalid JWT context: %s', exc)
        else:
            logger.exception('[rls] failed to resolve request RLS context')
        return '', False


def register_rls_hooks(app, db) -> None:
    """Register Flask request lifecycle and SQLAlchemy session hooks for RLS."""
    if getattr(app, '_rls_hooks_registered', False):
        return
    app._rls_hooks_registered = True

    @app.before_request
    def _set_rls_before_request():
        inst_id, bypass = _resolve_request_rls_context()
        set_rls_tenant_context(inst_id, bypass=bypass)

    @app.teardown_request
    def _reset_rls_teardown_request(exc=None):
        reset_rls_tenant_context()

    # Apply transaction-local RLS settings whenever a new transaction begins on PostgreSQL
    @event.listens_for(db.session, 'after_begin')
    def _apply_rls_on_after_begin(session, transaction, connection):
        if connection.dialect.name != 'postgresql':
            return
        ctx = get_active_rls_context()
        _apply_rls_to_connection(
            connection,
            ctx.get('institution_id') or '',
            bool(ctx.get('bypass', False)),
        )
