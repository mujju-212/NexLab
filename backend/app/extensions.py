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
    return get_remote_address()


# Rate-limiter storage: memory:// locally, redis:// in multi-worker prod so
# counters are shared. Set RATELIMIT_STORAGE_URI in the environment (.env is
# loaded before this module is imported).
limiter = Limiter(
    key_func=_rate_limit_key,
    storage_uri=os.environ.get('RATELIMIT_STORAGE_URI', 'memory://'),
)
