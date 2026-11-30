"""Phase 3 white-box security & contract regression tests."""
import hashlib
import hmac
import json
import time
import uuid

import pytest
from flask import g
from flask_jwt_extended import create_access_token

from app import create_app
from app.auth.utils import _is_force_logged_out, invalidate_force_logout_cache
from app.extensions import db
from app.models.billing import Invoice
from app.models.institution import Institution
from app.models.platform_content import PlatformCourse, PlatformExercise
from app.models.user import User


@pytest.fixture
def wb_env(tmp_path, monkeypatch):
    db_file = tmp_path / "phase3_wb.db"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "phase3-wb-test-jwt-secret-key-32bytes!")
    monkeypatch.setenv("SECRET_KEY", "phase3-wb-test-flask-secret-key-32bytes!")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")

    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}
    app.config["RATELIMIT_ENABLED"] = False

    with app.app_context():
        db.drop_all()
        db.create_all()

        inst = Institution(
            id=str(uuid.uuid4()),
            name="WB Test University",
            code=f"WBT-{uuid.uuid4().hex[:5].upper()}",
            plan="free",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()

        admin = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="admin@wb.test",
            full_name="WB Admin",
            role="institution_admin",
            password_hash="x",
            is_active=True,
            status="active",
        )
        stu1 = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="stu1@wb.test",
            full_name="WB Student 1",
            role="student",
            password_hash="x",
            is_active=True,
            status="active",
        )
        stu2 = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email="stu2@wb.test",
            full_name="WB Student 2",
            role="student",
            password_hash="x",
            is_active=True,
            status="active",
        )
        db.session.add_all([admin, stu1, stu2])
        db.session.flush()

        inv_rzp = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number=f"INV-RZP-{uuid.uuid4().hex[:6].upper()}",
            amount=1000.0,
            status="pending",
            plan="starter",
        )
        inv_str = Invoice(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            invoice_number=f"INV-STR-{uuid.uuid4().hex[:6].upper()}",
            amount=2000.0,
            status="pending",
            plan="pro",
        )
        db.session.add_all([inv_rzp, inv_str])

        course = PlatformCourse(
            id=str(uuid.uuid4()),
            slug=f"wb-course-{uuid.uuid4().hex[:6]}",
            title="WB Pro Course",
            language="python",
            is_published=True,
            free_preview_count=3,
        )
        db.session.add(course)
        db.session.flush()

        ex = PlatformExercise(
            id=str(uuid.uuid4()),
            course_id=course.id,
            title="Secret Pro Exercise",
            description="Solve this pro problem.",
            difficulty="hard",
            hint_text="SECRET_PRO_HINT_TEXT",
            is_published=True,
            order_index=10,
        )
        db.session.add(ex)
        db.session.commit()

        now_ts = int(time.time())
        admin_tok = create_access_token(
            identity=admin.id,
            additional_claims={"role": "institution_admin", "institution_id": inst.id},
        )
        stu1_tok = create_access_token(
            identity=stu1.id,
            additional_claims={"role": "student", "institution_id": inst.id},
        )
        stu2_tok = create_access_token(
            identity=stu2.id,
            additional_claims={"role": "student", "institution_id": inst.id},
        )

        yield {
            "app": app,
            "client": app.test_client(),
            "inst": inst,
            "admin": admin,
            "stu1": stu1,
            "stu2": stu2,
            "inv_rzp_num": inv_rzp.invoice_number,
            "inv_str_num": inv_str.invoice_number,
            "course_id": course.id,
            "admin_headers": {"Authorization": f"Bearer {admin_tok}"},
            "stu1_headers": {"Authorization": f"Bearer {stu1_tok}"},
            "stu2_headers": {"Authorization": f"Bearer {stu2_tok}"},
            "now_ts": now_ts,
        }
        db.session.remove()
        db.drop_all()


def test_razorpay_and_stripe_webhook_hmac_and_idempotency(wb_env, monkeypatch):
    client = wb_env["client"]

    # 1. Unconfigured secrets -> 503
    monkeypatch.delenv("RAZORPAY_WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    assert client.post("/api/platform/webhooks/razorpay", data=b"{}", content_type="application/json").status_code == 503
    assert client.post("/api/platform/webhooks/stripe", data=b"{}", content_type="application/json").status_code == 503

    # 2. Razorpay bad signature -> 401; valid signature -> 200 processed; replay -> 200 already_paid
    rzp_secret = "rzp_test_hmac_secret_123"
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", rzp_secret)
    rzp_body = json.dumps({
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_wb_001",
                    "amount": 100000,
                    "currency": "INR",
                    "notes": {"invoice_number": wb_env["inv_rzp_num"]},
                }
            }
        },
    }).encode("utf-8")
    assert client.post(
        "/api/platform/webhooks/razorpay",
        data=rzp_body,
        content_type="application/json",
        headers={"X-Razorpay-Signature": "deadbeef"},
    ).status_code == 401

    rzp_sig = hmac.new(rzp_secret.encode("utf-8"), rzp_body, hashlib.sha256).hexdigest()
    r1 = client.post(
        "/api/platform/webhooks/razorpay",
        data=rzp_body,
        content_type="application/json",
        headers={"X-Razorpay-Signature": rzp_sig},
    )
    assert r1.status_code == 200
    assert r1.get_json()["status"] == "processed"

    r2 = client.post(
        "/api/platform/webhooks/razorpay",
        data=rzp_body,
        content_type="application/json",
        headers={"X-Razorpay-Signature": rzp_sig},
    )
    assert r2.status_code == 200
    assert r2.get_json()["status"] == "already_paid"

    # 3. Stripe bad signature -> 401; valid signature -> 200 processed; replay -> 200 already_paid
    str_secret = "whsec_stripe_test_hmac_456"
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", str_secret)
    str_body = json.dumps({
        "type": "invoice.paid",
        "data": {
            "object": {
                "id": "in_wb_001",
                "amount_paid": 200000,
                "currency": "inr",
                "metadata": {"invoice_number": wb_env["inv_str_num"]},
            }
        },
    }).encode("utf-8")
    ts = str(int(time.time()))
    assert client.post(
        "/api/platform/webhooks/stripe",
        data=str_body,
        content_type="application/json",
        headers={"Stripe-Signature": f"t={ts},v1=badbeef"},
    ).status_code == 401

    signed = f"{ts}.".encode("utf-8") + str_body
    str_sig = hmac.new(str_secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    s1 = client.post(
        "/api/platform/webhooks/stripe",
        data=str_body,
        content_type="application/json",
        headers={"Stripe-Signature": f"t={ts},v1={str_sig}"},
    )
    assert s1.status_code == 200
    assert s1.get_json()["status"] == "processed"

    s2 = client.post(
        "/api/platform/webhooks/stripe",
        data=str_body,
        content_type="application/json",
        headers={"Stripe-Signature": f"t={ts},v1={str_sig}"},
    )
    assert s2.status_code == 200
    assert s2.get_json()["status"] == "already_paid"


def test_institution_ai_policy_self_escalation_blocked(wb_env):
    client = wb_env["client"]
    hdrs = wb_env["admin_headers"]

    # Exceeding free plan daily token quota ceiling -> 400
    r_quota = client.patch(
        "/api/institution/ai-policy",
        json={"daily_token_quota": 50_000_000},
        headers=hdrs,
    )
    assert r_quota.status_code == 400

    # Disabling hard_stop on quota-capped plan by non-platform-admin -> 403
    r_hs = client.patch(
        "/api/institution/ai-policy",
        json={"hard_stop": False},
        headers=hdrs,
    )
    assert r_hs.status_code == 403


def test_analytics_student_completion_owner_and_other_student(wb_env):
    client = wb_env["client"]
    stu1_id = wb_env["stu1"].id

    r_owner = client.get(
        f"/api/analytics/student/{stu1_id}/completion",
        headers=wb_env["stu1_headers"],
    )
    assert r_owner.status_code == 200

    r_other = client.get(
        f"/api/analytics/student/{stu1_id}/completion",
        headers=wb_env["stu2_headers"],
    )
    assert r_other.status_code == 403


def test_auth_revoked_memo_switches_roles_without_leaking_stale_db_role(wb_env):
    invalidate_force_logout_cache()
    now_ts = wb_env["now_ts"]
    admin_claims = {"sub": wb_env["admin"].id, "iat": now_ts, "role": "institution_admin"}
    stu_claims = {"sub": wb_env["stu1"].id, "iat": now_ts, "role": "student"}

    assert _is_force_logged_out(admin_claims) is False
    assert g._db_role == "institution_admin"

    assert _is_force_logged_out(stu_claims) is False
    assert g._db_role == "student"

    # Re-checking admin memoized entry restores admin role cleanly
    assert _is_force_logged_out(admin_claims) is False
    assert g._db_role == "institution_admin"


def test_platform_user_editorials_withhold_pro_locked_content(wb_env):
    client = wb_env["client"]
    course_id = wb_env["course_id"]

    # Unauthenticated / non-Pro caller gets locked editorial with null approach and solution_code
    r = client.get(f"/api/platform-user/courses/{course_id}/editorials")
    assert r.status_code == 200
    body = r.get_json()
    assert len(body["editorials"]) == 1
    ed = body["editorials"][0]
    assert ed["locked"] is True
    assert ed["upgrade_required"] is True
    assert ed["approach"] is None
    assert ed["solution_code"] is None
    assert "SECRET_PRO_HINT_TEXT" not in json.dumps(body)
    assert "return 42" not in json.dumps(body)
