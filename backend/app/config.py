import os
from datetime import timedelta
from dotenv import load_dotenv

# Ensure .env is always loaded when config is accessed
_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_backend_dir, '.env'))


def _get_db_url():
    """Return the application database URL. Enforces PostgreSQL without falling back to SQLite."""
    return os.environ.get('DATABASE_URL', 'postgresql://postgres:vlabpass@localhost:5433/virtuallab')



class Config:
    # ── Flask Core ────────────────────────────────────────────────────────
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-change-in-prod')
    DEBUG = False
    TESTING = False
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH_MB', 25)) * 1024 * 1024

    # ── Database ──────────────────────────────────────────────────────────
    SQLALCHEMY_DATABASE_URI = _get_db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    if SQLALCHEMY_DATABASE_URI.startswith('sqlite'):
        SQLALCHEMY_ENGINE_OPTIONS = {}
    else:
        # Sized to cover waitress' default 16 threads with burst headroom so a
        # page fan-out (dashboard = 6 concurrent queries) never queues on the
        # pool. pool_pre_ping keeps recycled-after-idle connections from
        # 500-ing when Postgres has closed them server-side.
        SQLALCHEMY_ENGINE_OPTIONS = {
            'pool_size': 10,
            'max_overflow': 20,
            'pool_recycle': 300,
            'pool_pre_ping': True,
            'pool_timeout': 20,
        }



    # ── JWT ───────────────────────────────────────────────────────────────
    _DEFAULT_JWT_SECRET = 'dev-only-jwt-secret-key-rotate-in-production-32b'
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', _DEFAULT_JWT_SECRET)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(seconds=int(os.environ.get('JWT_ACCESS_TOKEN_EXPIRES', 86400)))
    JWT_TOKEN_LOCATION = ['headers', 'cookies']
    JWT_HEADER_NAME = 'Authorization'
    JWT_HEADER_TYPE = 'Bearer'
    JWT_ACCESS_COOKIE_NAME = 'nexlab_access'
    JWT_COOKIE_SECURE = os.environ.get('FLASK_ENV', '').lower() == 'production'
    JWT_COOKIE_SAMESITE = 'Lax'
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_ACCESS_CSRF_COOKIE_NAME = 'csrf_access_token'
    JWT_ACCESS_CSRF_HEADER_NAME = 'X-CSRF-TOKEN'

    # ── CORS ──────────────────────────────────────────────────────────────
    FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:3000')
    _raw_cors = os.environ.get('CORS_ORIGINS', '')
    CORS_ORIGINS = [o.strip() for o in _raw_cors.split(',') if o.strip()] or list(dict.fromkeys([
        FRONTEND_URL,
        'http://localhost:3000',
        'http://127.0.0.1:3000',
    ]))
    ALLOW_DEMO_PASSWORDS = os.environ.get('ALLOW_DEMO_PASSWORDS', 'false').lower() == 'true'

    # ── Groq API ──────────────────────────────────────────────────────────
    GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')
    OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY', '')
    GROQ_DAILY_LIMIT_PER_INSTITUTION = int(os.environ.get('GROQ_DAILY_LIMIT_PER_INSTITUTION', 500))

    # ── Gemini API (fallback when all Groq models are rate-limited) ───────
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')

    # ── Cloudinary ────────────────────────────────────────────────────────
    CLOUDINARY_CLOUD_NAME = os.environ.get('CLOUDINARY_CLOUD_NAME', '')
    CLOUDINARY_API_KEY = os.environ.get('CLOUDINARY_API_KEY', '')
    CLOUDINARY_API_SECRET = os.environ.get('CLOUDINARY_API_SECRET', '')

    # ── Brevo (transactional email — OTP verification only) ────────────────
    BREVO_API_KEY      = os.environ.get('BREVO_API_KEY', '')
    BREVO_SENDER_EMAIL = os.environ.get('BREVO_SENDER_EMAIL', 'no-reply@nexlab.app')
    BREVO_SENDER_NAME  = os.environ.get('BREVO_SENDER_NAME', 'NexLab')

    # ── Redis ─────────────────────────────────────────────────────────────
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    USE_REDIS = os.environ.get('USE_REDIS', 'false').lower() == 'true'

    # ── ML Models ─────────────────────────────────────────────────────────
    ML_MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'ml_models')
    FOCUS_MODEL_PATH = os.path.join(ML_MODELS_DIR, 'focus_rf.pkl')

    # ── Misc ──────────────────────────────────────────────────────────────
    BASE_URL = os.environ.get('BASE_URL', 'http://localhost:5000')
    JITSI_DOMAIN = os.environ.get('JITSI_DOMAIN', 'meet.jit.si')  # kept for backward compat

    # ── LiveKit Cloud (replaces Jitsi for live session video) ─────────────
    LIVEKIT_URL        = os.environ.get('LIVEKIT_URL', '')
    LIVEKIT_API_KEY    = os.environ.get('LIVEKIT_API_KEY', '')
    LIVEKIT_API_SECRET = os.environ.get('LIVEKIT_API_SECRET', '')

    # Plagiarism threshold
    PLAGIARISM_THRESHOLD = 0.85      # 85% similarity → flag

    # Code quality
    COMPLEXITY_WARN_THRESHOLD = 10   # Cyclomatic complexity > 10 = warning

    # ── Execution Engine (Docker runner) ──────────────────────────────────
    # Master switch for code execution. When false, /run and /playground return
    # 503 — Docker is the only execution path (Judge0 was removed).
    DOCKER_RUNNER_ENABLED = os.environ.get('DOCKER_RUNNER_ENABLED', 'false').lower() == 'true'
    # Path to the docker binary (override for unusual installs)
    DOCKER_BIN = os.environ.get('DOCKER_BIN', 'docker')
    # Concurrency / queue knobs (§13.2)
    EXEC_MAX_CONCURRENT_RUNS = int(os.environ.get('EXEC_MAX_CONCURRENT_RUNS', 4))
    EXEC_RUN_QUEUE_MAX       = int(os.environ.get('EXEC_RUN_QUEUE_MAX', 12))
    EXEC_PER_USER_CONCURRENT = int(os.environ.get('EXEC_PER_USER_CONCURRENT', 2))
    EXEC_QUEUE_WAIT_TIMEOUT  = int(os.environ.get('EXEC_QUEUE_WAIT_TIMEOUT', 20))
    # Timeout (seconds) for each phase
    EXEC_COMPILE_TIMEOUT_SEC = int(os.environ.get('EXEC_COMPILE_TIMEOUT_SEC', 10))
    EXEC_RUN_TIMEOUT_SEC     = int(os.environ.get('EXEC_RUN_TIMEOUT_SEC', 5))
    # Memory cap for containers (MB)
    EXEC_MEMORY_MB           = int(os.environ.get('EXEC_MEMORY_MB', 256))
    # Per-stream output truncation (KB)
    EXEC_OUTPUT_CAP_KB       = int(os.environ.get('EXEC_OUTPUT_CAP_KB', 256))
    # Orphan-container reaper interval (seconds)
    EXEC_REAPER_INTERVAL_SEC = int(os.environ.get('EXEC_REAPER_INTERVAL_SEC', 300))
    # Per-language engine overrides, e.g. "html=browser" (docker|browser only)
    EXEC_ENGINE_OVERRIDES    = os.environ.get('EXEC_ENGINE_OVERRIDES', '')
    SESSION_COOKIE_HTTPONLY  = True
    SESSION_COOKIE_SAMESITE  = 'Lax'


class DevelopmentConfig(Config):
    DEBUG = True
    ALLOW_DEMO_PASSWORDS = os.environ.get('ALLOW_DEMO_PASSWORDS', 'false').lower() == 'true'


class ProductionConfig(Config):
    DEBUG = False
    ALLOW_DEMO_PASSWORDS = False
    SESSION_COOKIE_SECURE = True
    JWT_COOKIE_SECURE = True
    _prod_cors = os.environ.get('CORS_ORIGINS', '')
    CORS_ORIGINS = [o.strip() for o in _prod_cors.split(',') if o.strip()]
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': int(os.environ.get('DB_POOL_SIZE', 5)),
        'max_overflow': int(os.environ.get('DB_MAX_OVERFLOW', 5)),
        'pool_timeout': 30,
        'pool_recycle': 1800,
        'pool_pre_ping': True,
    }

    @classmethod
    def validate(cls):
        weak = {'', 'dev-secret-change-in-prod', 'jwt-secret-change-in-prod', 'change-me', cls._DEFAULT_JWT_SECRET}
        sk = cls.SECRET_KEY or ''
        jsk = cls.JWT_SECRET_KEY or ''
        if sk in weak or len(sk.encode('utf-8')) < 32:
            raise RuntimeError('ProductionConfig requires a strong SECRET_KEY (>= 32 bytes).')
        if jsk in weak or len(jsk.encode('utf-8')) < 32:
            raise RuntimeError('ProductionConfig requires a strong JWT_SECRET_KEY (>= 32 bytes).')
        if sk == jsk:
            raise RuntimeError('ProductionConfig requires distinct SECRET_KEY and JWT_SECRET_KEY.')
        raw_cors = os.environ.get('CORS_ORIGINS', '')
        origins = [o.strip() for o in (cls.CORS_ORIGINS or []) if o and o.strip()]
        if not origins:
            raise RuntimeError('ProductionConfig requires non-empty CORS_ORIGINS.')
        if '*' in raw_cors or any('*' in o for o in origins):
            raise RuntimeError('ProductionConfig forbids wildcard CORS_ORIGINS (*).')
        if os.environ.get('ALLOW_LOCAL_CORS_IN_PROD', 'false').lower() != 'true':
            _local_prefixes = (
                'http://localhost', 'https://localhost',
                'http://127.0.0.1', 'https://127.0.0.1',
                'http://[::1]', 'https://[::1]',
                'http://0.0.0.0', 'https://0.0.0.0',
            )
            if any(o.lower().startswith(_local_prefixes) for o in origins):
                raise RuntimeError('ProductionConfig forbids localhost origins in CORS_ORIGINS.')
        db_url = (cls.SQLALCHEMY_DATABASE_URI or '').strip()
        default_dev_db = 'postgresql://postgres:vlabpass@localhost:5433/virtuallab'
        if not db_url or db_url.startswith('sqlite') or db_url == default_dev_db:
            raise RuntimeError('ProductionConfig requires a non-default PostgreSQL DATABASE_URL.')
        rl_uri = (os.environ.get('RATELIMIT_STORAGE_URI', 'memory://') or 'memory://').strip().lower()
        if rl_uri.startswith('memory://'):
            import logging
            logging.getLogger(__name__).warning(
                'ProductionConfig: RATELIMIT_STORAGE_URI is memory:// — rate limits will NOT be shared across Gunicorn workers. '
                'Configure redis:// (recommended) or sqlite:////path/to/ratelimits.db for multi-worker enforcement.'
            )


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('TEST_DATABASE_URL', 'sqlite:///:memory:')
    SQLALCHEMY_ENGINE_OPTIONS = {}


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}
