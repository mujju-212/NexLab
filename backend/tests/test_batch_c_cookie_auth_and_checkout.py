"""Batch C regression tests: HttpOnly cookie JWT + CSRF protection and Billing Checkout endpoints."""
import uuid
import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.plan_catalog import PlanTier
from app.models.user import User


@pytest.fixture
def batch_c_env(tmp_path, monkeypatch):
    db_file = tmp_path / "batch_c.db"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "batch-c-test-jwt-secret-key-32bytes!!")
    monkeypatch.setenv("SECRET_KEY", "batch-c-test-flask-secret-key-32bytes!")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    app.config["RATELIMIT_ENABLED"] = False
    app.config["JWT_COOKIE_SECURE"] = False  # test client uses HTTP

    with app.app_context():
        db.drop_all()
        db.create_all()
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Batch C Univ",
            code=f"BC-{uuid.uuid4().hex[:5].upper()}",
            plan="free",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()

        pw_hash = bcrypt.hashpw(b"StrongPass123!", bcrypt.gensalt()).decode("utf-8")
        admin = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="admin@batchc.test",
            full_name="Batch C Admin",
            role="institution_admin",
            password_hash=pw_hash,
            is_active=True,
        )
        learner = User(
            id=str(uuid.uuid4()),
            institution_id=None,
            email="learner@batchc.test",
            full_name="Batch C Learner",
            role="platform_user",
            password_hash=pw_hash,
            is_active=True,
        )
        tier = PlanTier(
            key="pro",
            scope="institution",
            name="NexLab Pro",
            price_monthly=4999.00,
            price_yearly=49990.00,
            currency="INR",
            is_active=True,
        )
        db.session.add_all([admin, learner, tier])
        db.session.commit()
        yield {"app": app, "client": app.test_client()}
        db.session.remove()
        db.drop_all()


def test_httponly_cookie_login_csrf_and_logout(batch_c_env):
    """Login sets HttpOnly nexlab_access + csrf_access_token cookies; GET /me works via cookie; logout clears them."""
    client = batch_c_env["client"]
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@batchc.test", "password": "StrongPass123!"},
    )
    assert resp.status_code == 200
    set_cookies = resp.headers.getlist("Set-Cookie")
    assert any("nexlab_access=" in c and "HttpOnly" in c for c in set_cookies)
    assert any("csrf_access_token=" in c for c in set_cookies)

    # Authenticated GET /api/auth/me succeeds using ONLY the HttpOnly cookie (no Authorization header)
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.get_json()["user"]["email"] == "admin@batchc.test"

    # Extract CSRF token for mutating POST /logout
    csrf_val = None
    for c in set_cookies:
        if c.startswith("csrf_access_token="):
            csrf_val = c.split("=", 1)[1].split(";", 1)[0]
    assert csrf_val

    # POST without CSRF header fails (401 CSRF missing)
    bad_post = client.post("/api/institution/billing/checkout", json={"plan_key": "pro"})
    assert bad_post.status_code == 401

    # POST with valid X-CSRF-TOKEN succeeds
    ok_post = client.post(
        "/api/institution/billing/checkout",
        json={"plan_key": "pro", "billing_cycle": "yearly"},
        headers={"X-CSRF-TOKEN": csrf_val},
    )
    assert ok_post.status_code == 201
    body = ok_post.get_json()
    assert body["mode"] == "manual_request"
    assert body["amount"] == 49990.0

    # Logout clears cookies
    lo = client.post("/api/auth/logout", headers={"X-CSRF-TOKEN": csrf_val})
    assert lo.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_individual_checkout_gateway_and_fallback(batch_c_env, monkeypatch):
    """Individual checkout returns manual_request without keys and gateway payload when Razorpay keys are set."""
    client = batch_c_env["client"]
    login = client.post(
        "/api/auth/login",
        json={"email": "learner@batchc.test", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    token = login.get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Unconfigured -> graceful manual_request fallback
    r1 = client.post(
        "/api/platform-user/billing/checkout",
        json={"plan_key": "individual_pro", "billing_cycle": "monthly"},
        headers=headers,
    )
    assert r1.status_code == 201
    assert r1.get_json()["mode"] == "manual_request"

    # Configured Razorpay -> gateway payload with server-authoritative order_id and paise amount
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_123456")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_secret_654321")
    monkeypatch.setattr(
        "app.institution.quota._create_razorpay_order",
        lambda amount_minor, currency, receipt, key_id, key_secret, notes=None: {
            "id": "order_mock_batchc",
            "amount": amount_minor,
            "currency": currency,
            "receipt": receipt,
        },
    )
    r2 = client.post(
        "/api/platform-user/billing/checkout",
        json={"plan_key": "individual_pro", "billing_cycle": "yearly", "provider": "razorpay"},
        headers=headers,
    )
    assert r2.status_code == 201
    j2 = r2.get_json()
    assert j2["mode"] == "gateway"
    assert j2["provider"] == "razorpay"
    assert j2["key_id"] == "rzp_test_123456"
    assert j2["amount_paise"] == 499000
