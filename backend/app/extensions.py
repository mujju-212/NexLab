"""
Flask extensions — initialized here, wired to app in create_app()
Import from here everywhere else to avoid circular imports
"""
import os

from flask import g
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_socketio import SocketIO
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import app.rate_limit_storage  # noqa: F401 — registers sqlite:// shared limiter storage

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
cors = CORS()
socketio = SocketIO()


def _rate_limit_key() -> str:
    """
    Key rate limits by authenticated user_id (so students in a campus lab
    sharing one Wi-Fi NAT IP never throttle each other). Falls back to
    client IP for unauthenticated endpoints.
    """
    uid = getattr(g, 'user_id', None)
    if uid:
        return f'user:{uid}'
    try:
        from flask import request
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            token = auth_header[7:].strip()
            if token:
                from flask_jwt_extended import decode_token
                decoded = decode_token(token, allow_expired=False)
                sub = decoded.get('sub')
                if sub:
                    return f'user:{sub}'
    except Exception:
        pass
    return get_remote_address()


# Rate-limiter storage: memory:// locally, redis:// in multi-worker prod so
# counters are shared. Set RATELIMIT_STORAGE_URI in the environment (.env is
# loaded before this module is imported).
limiter = Limiter(
    key_func=_rate_limit_key,
    storage_uri=os.environ.get('RATELIMIT_STORAGE_URI', 'memory://'),
)
