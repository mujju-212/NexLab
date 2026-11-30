"""Batch A regression tests: Numeric monetary columns, persistent upvote dedup, and S3/R2 storage."""
from unittest.mock import MagicMock, patch
import pytest
import sqlalchemy as sa
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.billing import Invoice
from app.models.plan_catalog import PlanTier
from app.models.certificates import UserPlanRequest
from app.models.ai_governance import AIFeatureConfig
from app.models.platform_ops import AIModelPricing
from app.models.practice_extras import CourseDiscussion, CourseDiscussionUpvote
from app.models.platform_content import PlatformCourse
from app.models.user import User
from app.services.storage import store_bytes, get_s3_presigned_url


@pytest.fixture
def batch_a_app(tmp_path, monkeypatch):
    db_file = tmp_path / "batch_a.db"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "batch-a-test-jwt-secret-key-32bytes!!")
    monkeypatch.setenv("SECRET_KEY", "batch-a-test-flask-secret-key-32bytes!")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")

    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    app.config["RATELIMIT_ENABLED"] = False

    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_monetary_columns_use_numeric_type(batch_a_app):
    """All 7 monetary/cost columns must use SQLAlchemy Numeric, not Float."""
    checks = [
        (Invoice, 'amount', 12, 2),
        (PlanTier, 'price_monthly', 12, 2),
        (PlanTier, 'price_yearly', 12, 2),
        (UserPlanRequest, 'amount_inr', 12, 2),
        (AIFeatureConfig, 'cost_per_1k', 12, 6),
        (AIModelPricing, 'prompt_cost_per_1m', 12, 6),
        (AIModelPricing, 'completion_cost_per_1m', 12, 6),
    ]
    for model, col_name, precision, scale in checks:
        col = model.__table__.columns[col_name]
        assert isinstance(col.type, sa.Numeric), f"{model.__name__}.{col_name} must be Numeric"
        assert col.type.precision == precision
        assert col.type.scale == scale


def test_discussion_upvote_persisted_in_db(batch_a_app):
    """Course discussion upvote dedup must be persisted in course_discussion_upvotes table."""
    client = batch_a_app.test_client()
    with batch_a_app.app_context():
        u = User(
            email='batch_a_learner@example.com',
            full_name='Batch A Learner',
            role='platform_user',
            is_active=True,
            password_hash='x',
        )
        db.session.add(u)
        c = PlatformCourse(
            slug='batch-a-course',
            title='Batch A Course',
            description='Test',
            is_published=True,
        )
        db.session.add(c)
        db.session.flush()
        post = CourseDiscussion(
            course_id=c.id,
            user_id=u.id,
            title='Numeric Question',
            body='Why Numeric?',
            upvotes=0,
        )
        db.session.add(post)
        db.session.commit()
        token = create_access_token(identity=u.id, additional_claims={'role': 'platform_user'})
        cid, pid, uid = c.id, post.id, u.id

    headers = {'Authorization': f'Bearer {token}'}
    r1 = client.post(f'/api/platform-user/courses/{cid}/discussions/{pid}/upvote', headers=headers)
    assert r1.status_code == 200
    assert r1.get_json()['upvotes'] == 1
    assert r1.get_json()['already_upvoted'] is False

    # Second attempt by same user must be rejected via DB unique row, not in-memory dict
    r2 = client.post(f'/api/platform-user/courses/{cid}/discussions/{pid}/upvote', headers=headers)
    assert r2.status_code == 409
    assert r2.get_json()['already_upvoted'] is True

    with batch_a_app.app_context():
        row = CourseDiscussionUpvote.query.filter_by(discussion_id=pid, user_id=uid).first()
        assert row is not None


def test_s3_storage_adapter_sigv4_and_fallback(batch_a_app, monkeypatch):
    """S3/R2 adapter signs PUT requests via SigV4, generates presigned URLs, and falls back locally if unconfigured."""
    monkeypatch.setenv('STORAGE_BACKEND', 's3')
    monkeypatch.delenv('S3_BUCKET', raising=False)
    monkeypatch.delenv('S3_ACCESS_KEY_ID', raising=False)
    monkeypatch.delenv('S3_SECRET_ACCESS_KEY', raising=False)

    with batch_a_app.app_context():
        res_local = store_bytes('test_batch_a/fallback.txt', b'hello-local')
        assert res_local['backend'] == 'local'
        assert get_s3_presigned_url('test_batch_a/fallback.txt') is None

        monkeypatch.setenv('S3_BUCKET', 'nexlab-prod-bucket')
        monkeypatch.setenv('S3_REGION', 'auto')
        monkeypatch.setenv('S3_ENDPOINT_URL', 'https://r2.example.cloudflarestorage.com')
        monkeypatch.setenv('S3_ACCESS_KEY_ID', 'AKIA_TEST_KEY')
        monkeypatch.setenv('S3_SECRET_ACCESS_KEY', 'SECRET_TEST_KEY')
        monkeypatch.setenv('S3_PUBLIC_BASE_URL', 'https://cdn.nexlab.example')

        mock_resp = MagicMock(status_code=200)
        with patch('app.services.storage.requests.put', return_value=mock_resp) as mock_put:
            res_s3 = store_bytes('test_batch_a/cert.pdf', b'%PDF-1.4')
            assert res_s3['backend'] == 's3'
            assert res_s3['url'] == 'https://cdn.nexlab.example/test_batch_a/cert.pdf'
            _, kwargs = mock_put.call_args
            assert kwargs['headers']['Authorization'].startswith('AWS4-HMAC-SHA256 Credential=AKIA_TEST_KEY/')
            assert 'x-amz-content-sha256' in kwargs['headers']

        signed = get_s3_presigned_url('test_batch_a/cert.pdf', expires_in=300)
        assert signed is not None
        assert 'X-Amz-Algorithm=AWS4-HMAC-SHA256' in signed
        assert 'X-Amz-Expires=300' in signed
        assert 'X-Amz-Signature=' in signed
