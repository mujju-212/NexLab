"""Shared pytest configuration and isolated fixtures for NexLab backend tests."""
from __future__ import annotations

import os
import tempfile

import pytest

# Set safe deterministic test environment defaults BEFORE importing/creating the app.
os.environ.setdefault('TESTING', '1')
os.environ.setdefault('APP_ENV', 'testing')
os.environ.setdefault('DATABASE_URL', 'sqlite:///:memory:')
os.environ.setdefault('RATELIMIT_ENABLED', 'false')
os.environ.setdefault('JWT_SECRET_KEY', 'nexlab-test-jwt-secret-key-at-least-32-chars')
os.environ.setdefault('AI_KEY_ENCRYPTION_SECRET', 'nexlab-test-ai-key-encryption-secret-32c')
os.environ.setdefault('DOCKER_RUNNER_ENABLED', 'false')
os.environ.setdefault('RUN_SCHEDULER', 'false')


@pytest.fixture()
def app():
    """Isolated Flask app backed by a temporary SQLite database per test."""
    tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
    tmp.close()
    prev_db_url = os.environ.get('DATABASE_URL')
    os.environ['DATABASE_URL'] = f'sqlite:///{tmp.name}'

    from app import create_app
    from app.extensions import db
    from app.ai.providers.registry import invalidate_provider_cache

    flask_app = create_app('testing')
    flask_app.config['TESTING'] = True
    flask_app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{tmp.name}'

    with flask_app.app_context():
        db.create_all()
        invalidate_provider_cache()
        yield flask_app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()

    if prev_db_url is None:
        os.environ.pop('DATABASE_URL', None)
    else:
        os.environ['DATABASE_URL'] = prev_db_url
    try:
        os.unlink(tmp.name)
    except OSError:
        pass


@pytest.fixture()
def client(app):
    """Flask test client bound to the isolated test app."""
    return app.test_client()


@pytest.fixture()
def db_session(app):
    """SQLAlchemy scoped session bound to the isolated test app context."""
    from app.extensions import db

    yield db.session
    db.session.rollback()
    db.session.remove()
