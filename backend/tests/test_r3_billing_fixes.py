"""Round 3 Track 2 regression tests: billing, webhooks, subscriptions, invoices & plan quotas."""
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.institution.quota import (
    QuotaCheckError,
    _load_db_plan_tier,
    check_compute_quota,
    get_plans_catalog,
    to_minor_units,
)
from app.models.billing import Invoice, WebhookEvent
from app.models.certificates import UserPlanRequest, UserSubscription
from app.models.institution import Institution
from app.models.plan_catalog import PlanTier
from app.models.subject import Subject
from app.models.user import User


@pytest.fixture
def r3_env(tmp_path, monkeypatch):
    db_file = tmp_path / "r3_billing.db"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "r3-billing-test-jwt-secret-32bytes!!")
    monkeypatch.setenv("SECRET_KEY", "r3-billing-test-flask-secret-32bytes")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "rzp_wh_secret_test")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_stripe_test")
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    app.config["RATELIMIT_ENABLED"] = False
    app.config["JWT_COOKIE_SECURE"] = False

    with app.app_context():
        db.drop_all()
        db.create_all()

        pw_hash = bcrypt.hashpw(b"StrongPass123!", bcrypt.gensalt()).decode("utf-8")

        inst = Institution(
            id=str(uuid.uuid4()),
            name="R3 Univ",
            code=f"R3-{uuid.uuid4().hex[:5].upper()}",
            plan="pro",
            subscription_status="active",
            billing_cycle="monthly",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()

        platform_admin = User(
            id=str(uuid.uuid4()),
            institution_id=None,
            email="super@r3.test",
            full_name="Super Admin",
            role="platform_admin",
            password_hash=pw_hash,
            is_active=True,
        )
        inst_admin = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="instadmin@r3.test",
            full_name="Inst Admin",
            role="institution_admin",
            password_hash=pw_hash,
            is_active=True,
        )
        learner = User(
            id=str(uuid.uuid4()),
            institution_id=None,
            email="learner@r3.test",
            full_name="Learner",
            role="platform_user",
            password_hash=pw_hash,
            is_active=True,
        )
        db.session.add_all([platform_admin, inst_admin, learner])

        tiers = [
            PlanTier(key="free", scope="institution", name="Free Tier", price_monthly=0.0, price_yearly=0.0, currency="INR", students_limit=100, instructors_limit=10, subjects_limit=15, is_active=True),
            PlanTier(key="pro", scope="institution", name="NexLab Pro", price_monthly=4999.0, price_yearly=49990.0, currency="INR", students_limit=500, instructors_limit=50, subjects_limit=100, is_active=True),
            PlanTier(key="pro_usd", scope="institution", name="NexLab Pro USD", price_monthly=99.0, price_yearly=990.0, currency="USD", students_limit=500, instructors_limit=50, subjects_limit=100, is_active=True),
            PlanTier(key="individual_free", scope="individual", name="Basic", price_monthly=0.0, price_yearly=0.0, currency="INR", is_active=True),
            PlanTier(key="individual_pro", scope="individual", name="Pro", price_monthly=499.0, price_yearly=4990.0, currency="INR", is_active=True),
            PlanTier(key="individual_ultra", scope="individual", name="Ultimate", price_monthly=19.0, price_yearly=190.0, currency="USD", is_active=True),
        ]
        db.session.add_all(tiers)
        db.session.commit()

        yield {
            "app": app,
            "client": app.test_client(),
            "inst": inst,
            "platform_admin": platform_admin,
            "inst_admin": inst_admin,
            "learner": learner,
            "pw_hash": pw_hash,
        }
        db.session.remove()
        db.drop_all()


def _login_headers(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": "StrongPass123!"})
    assert r.status_code == 200, r.get_data(as_text=True)
    return {"Authorization": f"Bearer {r.get_json()['token']}"}


def _sign_razorpay(secret: str, raw_body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _sign_stripe(secret: str, raw_body: bytes, ts: int | None = None) -> str:
    ts = int(ts if ts is not None else time.time())
    signed = f"{ts}.".encode("utf-8") + raw_body
    sig = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


# ── Medium 1: compute quota fail-closed & enforcement ────────────────────────

def test_check_compute_quota_fails_closed(r3_env):
    app = r3_env["app"]
    inst = r3_env["inst"]
    with app.app_context():
        with patch("app.models.session.LabSession.query") as mock_q:
            mock_q.filter_by.side_effect = RuntimeError("db boom")
            with pytest.raises(QuotaCheckError):
                check_compute_quota(inst.id)


def test_run_docker_enforces_compute_quota_429_and_503(r3_env):
    from app.execution.routes import _run_docker

    app = r3_env["app"]
    inst = r3_env["inst"]
    user = r3_env["inst_admin"]
    with app.app_context():
        with patch("app.institution.quota.check_compute_quota", return_value={"allowed": False, "reason": "limit hit"}):
            res, err = _run_docker("print(1)", "python", "", user.id, institution_id=inst.id)
            assert res is None
            assert err[1] == 429

        with patch("app.institution.quota.check_compute_quota", side_effect=QuotaCheckError("unavailable")):
            res, err = _run_docker("print(1)", "python", "", user.id, institution_id=inst.id)
            assert res is None
            assert err[1] == 503


# ── Medium 2: paid invoice reversion + webhook deduplication ─────────────────

def test_paid_invoice_cannot_revert_but_allows_refunded(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]
    headers = _login_headers(client, "super@r3.test")

    with app.app_context():
        inv = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number="INV-R3-PAID-1",
            amount=4999.0,
            currency="₹",
            plan="pro",
            status="paid",
            paid_at=datetime.utcnow(),
        )
        db.session.add(inv)
        db.session.commit()
        inv_id = inv.id

    for bad_status in ("pending", "overdue", "failed", "void"):
        r = client.patch(f"/api/platform/invoices/{inv_id}", json={"status": bad_status}, headers=headers)
        assert r.status_code == 400, f"Expected 400 for {bad_status}, got {r.status_code}"

    r_same = client.patch(f"/api/platform/invoices/{inv_id}", json={"status": "paid"}, headers=headers)
    assert r_same.status_code == 200

    r_ref = client.patch(f"/api/platform/invoices/{inv_id}", json={"status": "refunded"}, headers=headers)
    assert r_ref.status_code == 200
    assert r_ref.get_json()["invoice"]["status"] == "refunded"


def test_razorpay_and_stripe_webhooks_deduplicated(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]

    with app.app_context():
        inv_rzp = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number="INV-WH-RZP-1",
            amount=4999.0,
            currency="INR",
            plan="pro",
            billing_cycle="monthly",
            status="pending",
        )
        inv_str = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number="INV-WH-STR-1",
            amount=4999.0,
            currency="INR",
            plan="pro",
            billing_cycle="monthly",
            status="pending",
        )
        db.session.add_all([inv_rzp, inv_str])
        db.session.commit()

    # Razorpay webhook with X-Razorpay-Event-Id
    rzp_body = json.dumps({
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_r3_001",
                    "order_id": "order_r3_001",
                    "amount": 499900,
                    "currency": "INR",
                    "notes": {"invoice_number": "INV-WH-RZP-1"},
                }
            }
        },
    }).encode("utf-8")
    rzp_headers = {
        "Content-Type": "application/json",
        "X-Razorpay-Signature": _sign_razorpay("rzp_wh_secret_test", rzp_body),
        "X-Razorpay-Event-Id": "evt_rzp_unique_1",
    }
    r1 = client.post("/api/platform/webhooks/razorpay", data=rzp_body, headers=rzp_headers)
    assert r1.status_code == 200
    assert r1.get_json()["status"] == "processed"

    # Re-deliver same event (even if invoice status were mutated back to pending, WebhookEvent blocks replay)
    with app.app_context():
        inv_check = Invoice.query.filter_by(invoice_number="INV-WH-RZP-1").first()
        inv_check.status = "pending"
        db.session.commit()
    r2 = client.post("/api/platform/webhooks/razorpay", data=rzp_body, headers=rzp_headers)
    assert r2.status_code == 200
    assert r2.get_json()["status"] == "already_processed"

    # Stripe webhook with payload id
    str_body = json.dumps({
        "id": "evt_stripe_unique_1",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_r3_001",
                "payment_intent": "pi_r3_001",
                "payment_status": "paid",
                "amount_total": 499900,
                "currency": "inr",
                "metadata": {"invoice_number": "INV-WH-STR-1"},
            }
        },
    }).encode("utf-8")
    str_headers = {
        "Content-Type": "application/json",
        "Stripe-Signature": _sign_stripe("whsec_stripe_test", str_body),
    }
    s1 = client.post("/api/platform/webhooks/stripe", data=str_body, headers=str_headers)
    assert s1.status_code == 200
    assert s1.get_json()["status"] == "processed"

    with app.app_context():
        assert WebhookEvent.query.filter_by(provider="razorpay", event_id="evt_rzp_unique_1").count() == 1
        assert WebhookEvent.query.filter_by(provider="stripe", event_id="evt_stripe_unique_1").count() == 1
        inv_check = Invoice.query.filter_by(invoice_number="INV-WH-STR-1").first()
        inv_check.status = "pending"
        db.session.commit()

    s2 = client.post("/api/platform/webhooks/stripe", data=str_body, headers=str_headers)
    assert s2.status_code == 200
    assert s2.get_json()["status"] == "already_processed"


# ── Medium 3 & Low 4: server-authoritative gateway orders/sessions ───────────

def test_server_authoritative_checkout_orders_and_fail_closed(r3_env, monkeypatch):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]

    with app.app_context():
        inst_row = db.session.get(Institution, inst.id)
        inst_row.plan = "free"
        db.session.commit()

    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_stripe")

    inst_headers = _login_headers(client, "instadmin@r3.test")
    learner_headers = _login_headers(client, "learner@r3.test")

    # Razorpay success for institution
    with patch("app.institution.quota._create_razorpay_order", return_value={"id": "order_RZP_999"}) as mock_rzp:
        r = client.post("/api/institution/billing/checkout", json={"plan_key": "pro", "billing_cycle": "monthly", "provider": "razorpay"}, headers=inst_headers)
        assert r.status_code == 201
        body = r.get_json()
        assert body["order_id"] == "order_RZP_999"
        assert body["provider_reference"] == "order_RZP_999"
        assert mock_rzp.called

    # Stripe success for individual (also verifies L4 single provider_reference)
    with patch("app.institution.quota._create_stripe_checkout_session", return_value={"id": "cs_STR_888", "url": "https://checkout.stripe.test/cs_STR_888"}) as mock_str:
        r = client.post("/api/platform-user/billing/checkout", json={"plan_key": "individual_pro", "billing_cycle": "monthly", "provider": "stripe"}, headers=learner_headers)
        assert r.status_code == 201
        body = r.get_json()
        assert body["session_id"] == "cs_STR_888"
        assert body["checkout_url"] == "https://checkout.stripe.test/cs_STR_888"
        assert body["provider_reference"] == "cs_STR_888"
        assert mock_str.called

    # Fail closed 503 when Razorpay order creation raises
    with patch("app.institution.quota._create_razorpay_order", side_effect=RuntimeError("Razorpay down")):
        r = client.post("/api/platform-user/billing/checkout", json={"plan_key": "individual_pro", "billing_cycle": "monthly", "provider": "razorpay"}, headers=learner_headers)
        assert r.status_code == 503


# ── Medium 4: multi-currency MRR & exclude trialing/expired subs ─────────────

def test_billing_summary_currency_buckets_and_active_only(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    pw_hash = r3_env["pw_hash"]
    headers = _login_headers(client, "super@r3.test")

    with app.app_context():
        usd_inst = Institution(
            id=str(uuid.uuid4()),
            name="USD Univ",
            code=f"USD-{uuid.uuid4().hex[:5].upper()}",
            plan="pro_usd",
            subscription_status="active",
            billing_cycle="monthly",
            is_active=True,
        )
        u_active = User(id=str(uuid.uuid4()), email="uact@r3.test", full_name="A", role="platform_user", password_hash=pw_hash, is_active=True)
        u_trial = User(id=str(uuid.uuid4()), email="utri@r3.test", full_name="T", role="platform_user", password_hash=pw_hash, is_active=True)
        u_exp = User(id=str(uuid.uuid4()), email="uexp@r3.test", full_name="E", role="platform_user", password_hash=pw_hash, is_active=True)
        db.session.add_all([usd_inst, u_active, u_trial, u_exp])
        db.session.flush()

        now = datetime.utcnow()
        db.session.add_all([
            UserSubscription(user_id=u_active.id, plan_key="individual_pro", status="active", billing_cycle="monthly", current_period_end=now + timedelta(days=20)),
            UserSubscription(user_id=u_trial.id, plan_key="individual_pro", status="trialing", billing_cycle="monthly", current_period_end=now + timedelta(days=10)),
            UserSubscription(user_id=u_exp.id, plan_key="individual_pro", status="active", billing_cycle="monthly", current_period_end=now - timedelta(days=1)),
        ])
        db.session.commit()

    r = client.get("/api/platform/billing/summary", headers=headers)
    assert r.status_code == 200
    data = r.get_json()
    # Only the 1 active non-expired individual_pro sub counts (499 INR)
    assert data["individual_active_count"] == 1
    assert data["individual_mrr"] == 499.0
    # USD institution MRR stays isolated in USD bucket, not added to INR mrr
    assert data["mrr_by_currency"]["USD"] == 99.0
    assert data["mrr_by_currency"]["INR"] == 4999.0 + 499.0
    assert data["arr_by_currency"]["USD"] == 99.0 * 12
    assert data["arr_by_currency"]["INR"] == (4999.0 + 499.0) * 12


# ── Medium 5: no bare db.session.rollback() in quota helpers ─────────────────

def test_quota_helpers_never_call_outer_rollback(r3_env):
    app = r3_env["app"]
    with app.app_context():
        with patch.object(db.session, "rollback") as mock_rb:
            with patch("app.models.plan_catalog.PlanTier.query") as mock_q:
                mock_q.filter_by.side_effect = RuntimeError("table error")
                assert _load_db_plan_tier("pro") is None
                get_plans_catalog("institution")
            mock_rb.assert_not_called()


# ── Low 1: zero student_cap preserved ────────────────────────────────────────

def test_billing_overview_preserves_zero_student_cap(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]
    headers = _login_headers(client, "instadmin@r3.test")

    inst_row = db.session.get(Institution, inst.id)
    inst_row.custom_limits_json = json.dumps({"students_limit": 0})
    db.session.commit()

    r = client.get("/api/institution/billing/overview", headers=headers)
    assert r.status_code == 200
    body = r.get_json()
    assert body["usage"]["students"]["limit"] == 0


# ── Low 2: downgrade checks instructor & subject quotas ──────────────────────

def test_downgrade_to_free_checks_instructors_and_subjects(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]
    pw_hash = r3_env["pw_hash"]
    headers = _login_headers(client, "instadmin@r3.test")

    with app.app_context():
        for i in range(11):
            db.session.add(User(
                id=str(uuid.uuid4()),
                institution_id=inst.id,
                email=f"instr_{i}@r3.test",
                full_name=f"Instr {i}",
                role="instructor",
                password_hash=pw_hash,
                is_active=True,
            ))
        db.session.commit()

    r = client.patch("/api/institution/billing/plan", json={"plan": "free"}, headers=headers)
    assert r.status_code == 409
    assert "instructor" in r.get_json()["error"].lower()

    with app.app_context():
        User.query.filter_by(institution_id=inst.id, role="instructor").delete()
        for i in range(16):
            db.session.add(Subject(
                id=str(uuid.uuid4()),
                institution_id=inst.id,
                name=f"Subj {i}",
                code=f"S{i:02d}",
                is_active=True,
            ))
        db.session.commit()

    r2 = client.patch("/api/institution/billing/plan", json={"plan": "free"}, headers=headers)
    assert r2.status_code == 409
    assert "subject" in r2.get_json()["error"].lower()


# ── Low 3: Content-Disposition filename sanitization ─────────────────────────

def test_invoice_download_sanitizes_content_disposition(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    inst = r3_env["inst"]
    headers = _login_headers(client, "instadmin@r3.test")

    with app.app_context():
        inv = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number='INV/../evil"hdr\r\n',
            amount=100.0,
            currency="₹",
            plan="pro",
            status="paid",
        )
        db.session.add(inv)
        db.session.commit()
        inv_id = inv.id

    r_json = client.get(f"/api/institution/billing/invoices/{inv_id}/download?format=json", headers=headers)
    assert r_json.status_code == 200
    cd_json = r_json.headers.get("Content-Disposition", "")
    assert ".." not in cd_json and "\r" not in cd_json and "\n" not in cd_json

    r_html = client.get(f"/api/institution/billing/invoices/{inv_id}/download?format=html", headers=headers)
    assert r_html.status_code == 200
    cd_html = r_html.headers.get("Content-Disposition", "")
    assert ".." not in cd_html and "\r" not in cd_html and "\n" not in cd_html


# ── Low 5: ISO 4217 minor-unit conversion ────────────────────────────────────

def test_to_minor_units_currency_precision():
    assert to_minor_units(4999, "INR") == 499900
    assert to_minor_units(19.99, "USD") == 1999
    assert to_minor_units(1500, "JPY") == 1500
    assert to_minor_units(50000, "KRW") == 50000
    assert to_minor_units(100000, "VND") == 100000
    assert to_minor_units(12.345, "KWD") == 12345
    assert to_minor_units(5.5, "BHD") == 5500
    assert to_minor_units(7.25, "JOD") == 7250
    assert to_minor_units(1.0, "OMR") == 1000
    assert to_minor_units(2.5, "TND") == 2500


# ── Low 6: individual plan alias canonicalization ────────────────────────────

def test_individual_upgrade_request_canonicalizes_aliases(r3_env):
    client = r3_env["client"]
    app = r3_env["app"]
    learner = r3_env["learner"]
    headers = _login_headers(client, "learner@r3.test")

    # Active subscription stored as 'individual_pro', request made as 'pro' -> 409
    with app.app_context():
        sub = UserSubscription(
            user_id=learner.id,
            plan_key="individual_pro",
            status="active",
            billing_cycle="monthly",
            current_period_end=datetime.utcnow() + timedelta(days=20),
        )
        db.session.add(sub)
        db.session.commit()

    r = client.post("/api/platform-user/billing/upgrade-request", json={"requested_plan": "pro"}, headers=headers)
    assert r.status_code == 409

    # Pending request stored as 'individual_ultra', second request as 'ultimate' -> already_requested
    with app.app_context():
        UserSubscription.query.filter_by(user_id=learner.id).delete()
        db.session.add(UserPlanRequest(
            user_id=learner.id,
            current_plan="individual_free",
            requested_plan="individual_ultra",
            billing_cycle="monthly",
            status="pending",
        ))
        db.session.commit()

    r2 = client.post("/api/platform-user/billing/upgrade-request", json={"requested_plan": "ultimate"}, headers=headers)
    assert r2.status_code == 200
    assert r2.get_json()["status"] == "already_requested"
