"""Runtime availability for server-side code execution.

The infrastructure switch prevents attempts when Docker is absent; the
platform setting is the administrator's live kill switch. Both must be on,
unless the opt-in local subprocess fallback (`NEXLAB_LOCAL_EXEC_FALLBACK=true`)
is explicitly enabled for local development/QA without Docker.
"""
import os
from flask import current_app


_ALLOWED_LOCAL_FALLBACK_ENVS = frozenset({'development', 'testing', 'local'})


def local_fallback_enabled() -> bool:
    flask_env = os.environ.get('FLASK_ENV', '').strip().lower()
    app_env = os.environ.get('APP_ENV', '').strip().lower()
    if not flask_env and not app_env:
        return False
    if flask_env and flask_env not in _ALLOWED_LOCAL_FALLBACK_ENVS:
        return False
    if app_env and app_env not in _ALLOWED_LOCAL_FALLBACK_ENVS:
        return False
    return os.environ.get('NEXLAB_LOCAL_EXEC_FALLBACK', 'false').strip().lower() in ('1', 'true', 'yes')


def execution_is_enabled() -> bool:
    if not current_app.config.get('DOCKER_RUNNER_ENABLED', False) and not local_fallback_enabled():
        return False
    try:
        from app.models.institution import PlatformConfig
        return str(PlatformConfig.get('code_execution_enabled', 'true')).strip().lower() == 'true'
    except Exception:
        # Fail closed if the platform control cannot be read.
        current_app.logger.exception('Could not read the platform code-execution flag')
        return False
