"""
Wave 1 Worker A test suite:
- PlanTier & PaymentGatewayConfig models + idempotent seeding
- Institution new billing/hierarchy columns
- P0/P1 fixes (ai/gate.py None policy, engine-health RBAC & python:3.14, invoice audit flush order)
- Instructor & Subject quota enforcement + custom_limits overrides
- Global Billing, Plan Catalog, Gateways, Trials, AI Policy, Custom Limits, Campuses, Bulk Status, Tenant Analytics
"""
import json
import os
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

import bcrypt
import pytest
from flask import Flask

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.extensions import db, jwt, limiter
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AuditLog
from app.models import Notification
from app.models.subject import Subject
from app.models.billing import Invoice, PlanChangeRequest
from app.models.ai_usage import AIPolicy, AIUsageLog
from app.models.plan_catalog import (
    PlanTier,
    PaymentGatewayConfig,
    seed_default_plan_tiers,
    seed_default_gateways,
)
from app.admin.platform import platform_bp
from app.admin.tenant import admin_tenant_bp
from app.exec_engine.routes_v2 import exec_v2_bp
from app.institution.routes import institution_bp
from app.auth.routes import auth_bp


@pytest.fixture(scope="module")
def test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret-key-for-worker-a"
    app.config["JWT_SECRET_KEY"] = "test-jwt-secret-key-for-worker-a"
    app.config["RATELIMIT_ENABLED"] = False

    db.init_app(app)
    jwt.init_app(app)
    limiter.enabled = False
    limiter.init_app(app)

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(platform_bp, url_prefix="/api/admin")
    app.register_blueprint(admin_tenant_bp, url_prefix="/api/admin")
    app.register_blueprint(exec_v2_bp, url_prefix="/api/execution")
    app.register_blueprint(institution_bp, url_prefix="/api/institution")

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def ctx(test_app):
    with test_app.app_context():
        # Clean mutable tables between tests for isolation
        for model in (
            Notification,
            AuditLog,
            Invoice,
            PlanChangeRequest,
            AIUsageLog,
            AIPolicy,
            Subject,
            PaymentGatewayConfig,
            PlatformConfig,
            PlanTier,
            User,
            Institution,
        ):
            model.query.delete()
        db.session.commit()
        yield test_app


def _make_user(email, role, institution_id=None, password="TestPass123!"):
    u = User(
        institution_id=institution_id,
        email=email,
        password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
        full_name=email.split("@")[0].replace(".", " ").title(),
        role=role,
        is_active=True,
    )
    db.session.add(u)
    db.session.commit()
    return u


def _auth_header(app, email, password="TestPass123!"):
    client = app.test_client()
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Login failed: {resp.get_data(as_text=True)}"
    token = resp.get_json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _make_inst(name="Alpha University", code=None, plan="free", **kwargs):
    inst = Institution(
        name=name,
        code=code or f"C{uuid.uuid4().hex[:6].upper()}",
        plan=plan,
        is_active=True,
        **kwargs,
    )
    db.session.add(inst)
    db.session.commit()
    return inst


def test_plan_catalog_and_gateway_seeding_idempotent(ctx):
    assert seed_default_plan_tiers() == 7
    assert seed_default_plan_tiers() == 0
    assert PlanTier.query.filter_by(scope="institution").count() == 4
    assert PlanTier.query.filter_by(scope="individual").count() == 3

    assert seed_default_gateways() == 3
    assert seed_default_gateways() == 0
    manual = PaymentGatewayConfig.query.filter_by(provider="manual").first()
    stripe = PaymentGatewayConfig.query.filter_by(provider="stripe").first()
    razorpay = PaymentGatewayConfig.query.filter_by(provider="razorpay").first()
    assert manual.is_enabled is True
    assert stripe.is_enabled is False and stripe.mode == "test"
    assert razorpay.is_enabled is False and razorpay.mode == "test"


def test_institution_new_fields_in_to_dict(ctx):
    parent = _make_inst("Parent Group", code="PAR1", plan="enterprise")
    trial_end = datetime.utcnow() + timedelta(days=10)
    child = _make_inst(
        "Child Campus",
        code="CHD1",
        plan="pro",
        parent_institution_id=parent.id,
        subscription_status="trialing",
        trial_ends_at=trial_end,
        custom_limits_json=json.dumps({"students_limit": 750}),
    )
    d = child.to_dict()
    assert d["subscription_status"] == "trialing"
    assert d["trial_ends_at"] is not None
    assert d["parent_institution_id"] == parent.id
    assert d["custom_limits"] == {"students_limit": 750}
    assert d["created_at"] is not None


def test_engine_health_rbac_and_python_314(ctx):
    inst = _make_inst()
    _make_user("sa@nexlab.test", "platform_admin")
    _make_user("stud@nexlab.test", "student", institution_id=inst.id)
    sa_h = _auth_header(ctx, "sa@nexlab.test")
    st_h = _auth_header(ctx, "stud@nexlab.test")
    client = ctx.test_client()

    r_forbidden = client.get("/api/execution/engine-health", headers=st_h)
    assert r_forbidden.status_code == 403

    r_ok = client.get("/api/execution/engine-health", headers=sa_h)
    assert r_ok.status_code == 200
    body = r_ok.get_json()
    assert "nexlab/python:3.12" in body["images"]
    assert "nexlab/python:3.14" not in body["images"]


def test_ai_gate_monthly_quota_no_policy_crash(ctx):
    """Regression: policy=None must raise AIQuotaExceeded using eff_monthly, not AttributeError."""
    from app.ai.gate import AIQuotaExceeded, guarded_ai_call

    inst = _make_inst(plan="free")
    student = _make_user("ai_stud@nexlab.test", "student", institution_id=inst.id)
    assert AIPolicy.query.get(inst.id) is None

    # Seed a log consuming more than the free plan's 500,000 monthly tokens
    log_row = AIUsageLog(
        institution_id=inst.id,
        user_id=student.id,
        feature="hint",
        total_tokens=600_000,
        success=True,
        created_at=datetime.utcnow(),
    )
    db.session.add(log_row)
    db.session.commit()

    with patch("app.ai.gate._tokens_used_today", return_value=0):
        with pytest.raises(AIQuotaExceeded) as exc_info:
            guarded_ai_call(
                feature="hint",
                messages=[{"role": "user", "content": "hi"}],
                user_id=student.id,
                role="student",
                institution_id=inst.id,
            )
    assert exc_info.value.quota == 500_000


def test_invoice_audit_target_id_populated(ctx):
    _make_user("sa@nexlab.test", "platform_admin")
    inst = _make_inst("Billing Uni", plan="pro")
    sa_h = _auth_header(ctx, "sa@nexlab.test")
    client = ctx.test_client()

    resp = client.post(
        f"/api/admin/institutions/{inst.id}/invoices",
        json={"amount": 4999, "status": "pending", "billing_cycle": "monthly"},
        headers=sa_h,
    )
    assert resp.status_code == 201
    inv_id = resp.get_json()["invoice"]["id"]
    audit = AuditLog.query.filter_by(action="admin.billing.invoice_create").first()
    assert audit is not None
    assert audit.target_id == inv_id


def test_instructor_and_subject_quota_enforcement_with_custom_override(ctx):
    seed_default_plan_tiers()
    # Set a tight custom limit via PlanTier
    free_tier = PlanTier.query.filter_by(key="free").first()
    free_tier.instructors_limit = 1
    free_tier.subjects_limit = 1
    db.session.commit()

    inst = _make_inst("Quota College", plan="free")
    _make_user("admin@quota.test", "institution_admin", institution_id=inst.id)
    _make_user("sa@nexlab.test", "platform_admin")
    adm_h = _auth_header(ctx, "admin@quota.test")
    sa_h = _auth_header(ctx, "sa@nexlab.test")
    client = ctx.test_client()

    # First instructor succeeds, second returns 403
    r1 = client.post(
        "/api/institution/users",
        json={"full_name": "Inst One", "email": "i1@quota.test", "role": "instructor"},
        headers=adm_h,
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/institution/users",
        json={"full_name": "Inst Two", "email": "i2@quota.test", "role": "instructor"},
        headers=adm_h,
    )
    assert r2.status_code == 403
    assert "Instructor limit reached" in r2.get_json()["error"]

    # First subject succeeds, second returns 403
    s1 = client.post("/api/institution/subjects", json={"name": "DSA", "code": "CS101"}, headers=adm_h)
    assert s1.status_code == 201
    s2 = client.post("/api/institution/subjects", json={"name": "DBMS", "code": "CS102"}, headers=adm_h)
    assert s2.status_code == 403
    assert "Subject limit reached" in s2.get_json()["error"]

    # Platform admin overrides custom limits -> creation succeeds again
    ov = client.patch(
        f"/api/admin/institutions/{inst.id}/custom-limits",
        json={"instructors_limit": 5, "subjects_limit": 5},
        headers=sa_h,
    )
    assert ov.status_code == 200
    r3 = client.post(
        "/api/institution/users",
        json={"full_name": "Inst Three", "email": "i3@quota.test", "role": "instructor"},
        headers=adm_h,
    )
    assert r3.status_code == 201
    s3 = client.post("/api/institution/subjects", json={"name": "OS", "code": "CS103"}, headers=adm_h)
    assert s3.status_code == 201


def test_global_billing_plans_summary_invoices_trials_gateways(ctx, monkeypatch):
    _make_user("sa@nexlab.test", "platform_admin")
    sa_h = _auth_header(ctx, "sa@nexlab.test")
    client = ctx.test_client()

    # Auto-seed on GET
    plans_resp = client.get("/api/admin/billing/plans", headers=sa_h)
    assert plans_resp.status_code == 200
    assert len(plans_resp.get_json()["plans"]) == 7

    ind_resp = client.get("/api/admin/billing/plans?scope=individual", headers=sa_h)
    assert ind_resp.status_code == 200
    assert len(ind_resp.get_json()["plans"]) == 3

    # Create / Patch / Delete custom plan
    create_resp = client.post(
        "/api/admin/billing/plans",
        json={
            "key": "individual_team",
            "scope": "individual",
            "name": "Individual Team",
            "price_monthly": 999,
            "price_label": "₹999/mo",
            "features": ["Shared sandboxes"],
        },
        headers=sa_h,
    )
    assert create_resp.status_code == 201
    pid = create_resp.get_json()["plan"]["id"]

    patch_resp = client.patch(
        f"/api/admin/billing/plans/{pid}",
        json={"price_monthly": 1299, "name": "Individual Team Plus"},
        headers=sa_h,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["plan"]["price_monthly"] == 1299

    del_resp = client.delete(f"/api/admin/billing/plans/{pid}", headers=sa_h)
    assert del_resp.status_code == 200

    # Institutions & invoices for summary + ledger
    inst1 = _make_inst("Pro Uni", plan="pro", billing_cycle="monthly")
    inst2 = _make_inst(
        "Trial Uni",
        plan="starter",
        subscription_status="trialing",
        trial_ends_at=datetime.utcnow() + timedelta(days=5),
    )

    # Cannot delete a plan in use by an institution
    del_in_use = client.delete("/api/admin/billing/plans/pro", headers=sa_h)
    assert del_in_use.status_code == 409

    # Create paid and overdue invoices
    inv_paid = Invoice(
        institution_id=inst1.id,
        invoice_number="INV-TEST-PAID",
        amount=4999,
        status="paid",
        billing_date=datetime.utcnow(),
        due_date=datetime.utcnow() + timedelta(days=10),
    )
    inv_overdue = Invoice(
        institution_id=inst2.id,
        invoice_number="INV-TEST-OVERDUE",
        amount=1999,
        status="pending",
        billing_date=datetime.utcnow() - timedelta(days=30),
        due_date=datetime.utcnow() - timedelta(days=10),
    )
    db.session.add_all([inv_paid, inv_overdue])
    db.session.commit()

    summary = client.get("/api/admin/billing/summary", headers=sa_h).get_json()
    assert summary["mrr"] == 4999.0
    assert summary["arr"] == 4999.0 * 12
    assert summary["collected_total"] == 4999.0
    assert summary["pending_total"] == 1999.0
    assert summary["overdue_total"] == 1999.0
    assert summary["overdue_count"] == 1
    assert summary["expiring_trials_count"] == 1
    assert summary["plan_distribution"]["pro"] == 1
    assert summary["plan_distribution"]["starter"] == 1

    # Global invoices ledger with overdue filter & search
    ledger_overdue = client.get("/api/admin/billing/invoices?overdue_only=true", headers=sa_h).get_json()
    assert ledger_overdue["total"] == 1
    assert ledger_overdue["invoices"][0]["invoice_number"] == "INV-TEST-OVERDUE"
    assert ledger_overdue["invoices"][0]["is_overdue"] is True

    ledger_search = client.get("/api/admin/billing/invoices?search=Pro Uni", headers=sa_h).get_json()
    assert ledger_search["total"] == 1
    assert ledger_search["invoices"][0]["institution_name"] == "Pro Uni"

    # Extend trial
    ext = client.post(
        f"/api/admin/billing/trials/{inst1.id}/extend",
        json={"days": 21, "reason": "Pilot extension"},
        headers=sa_h,
    )
    assert ext.status_code == 200
    assert ext.get_json()["subscription_status"] == "trialing"

    # Gateways GET/PATCH (masked hint)
    gws = client.get("/api/admin/billing/gateways", headers=sa_h)
    assert gws.status_code == 200
    assert len(gws.get_json()["gateways"]) == 3

    gw_patch = client.patch(
        "/api/admin/billing/gateways",
        json={
            "provider": "stripe",
            "is_enabled": True,
            "mode": "test",
            "public_key_hint": "pk_test_1234567890abcdef1234",
            "has_secret_configured": True,
        },
        headers=sa_h,
    )
    assert gw_patch.status_code == 200
    gw_out = gw_patch.get_json()["gateway"]
    assert gw_out["is_enabled"] is True
    assert "..." in gw_out["public_key_hint"]
    assert gw_out["has_secret_configured"] is False
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_1234567890")
    gw_patch2 = client.patch(
        "/api/admin/billing/gateways",
        json={"provider": "stripe", "is_enabled": True, "mode": "test"},
        headers=sa_h,
    )
    assert gw_patch2.status_code == 200
    assert gw_patch2.get_json()["gateway"]["has_secret_configured"] is True

    # PlanChangeRequest approve with custom invoice_amount, billing_cycle, invoice_status, due_date
    pcr = PlanChangeRequest(
        institution_id=inst2.id,
        current_plan="starter",
        requested_plan="enterprise",
        billing_cycle="yearly",
        status="pending",
    )
    db.session.add(pcr)
    db.session.commit()
    apr = client.post(
        f"/api/admin/billing/requests/{pcr.id}/approve",
        json={
            "create_invoice": True,
            "invoice_amount": 150000,
            "billing_cycle": "yearly",
            "invoice_status": "paid",
            "due_date": "2027-01-31",
            "review_note": "Custom annual enterprise deal",
        },
        headers=sa_h,
    )
    assert apr.status_code == 200
    inv = apr.get_json()["invoice"]
    assert inv["amount"] == 150000.0
    assert inv["billing_cycle"] == "yearly"
    assert inv["status"] == "paid"
    assert inv["due_date"].startswith("2027-01-31")


def test_ai_policy_campuses_bulk_status_and_tenant_analytics(ctx):
    _make_user("sa@nexlab.test", "platform_admin")
    sa_h = _auth_header(ctx, "sa@nexlab.test")
    client = ctx.test_client()

    parent = _make_inst("State University", code="STATE1", plan="enterprise")
    child = _make_inst("North Campus", code="NORTH1", plan="pro")

    # Self-parent rejected
    bad_parent = client.patch(
        f"/api/admin/institutions/{parent.id}/custom-limits",
        json={"parent_institution_id": parent.id},
        headers=sa_h,
    )
    assert bad_parent.status_code == 400

    # Link child to parent
    link = client.patch(
        f"/api/admin/institutions/{child.id}/custom-limits",
        json={"parent_institution_id": parent.id, "storage_gb": 250.5},
        headers=sa_h,
    )
    assert link.status_code == 200
    assert link.get_json()["parent_institution_id"] == parent.id
    assert link.get_json()["custom_limits"]["storage_gb"] == 250.5

    # Campuses endpoint
    camp = client.get(f"/api/admin/institutions/{parent.id}/campuses", headers=sa_h)
    assert camp.status_code == 200
    assert camp.get_json()["count"] == 1
    assert camp.get_json()["campuses"][0]["id"] == child.id

    # AI Policy GET/PATCH
    pol_get = client.get(f"/api/admin/institutions/{parent.id}/ai-policy", headers=sa_h)
    assert pol_get.status_code == 200
    pol_patch = client.patch(
        f"/api/admin/institutions/{parent.id}/ai-policy",
        json={
            "monthly_token_quota": 10_000_000,
            "daily_token_quota": 400_000,
            "per_student_daily_quota": 10_000,
            "hard_stop": False,
            "features_enabled": {"agent": False},
        },
        headers=sa_h,
    )
    assert pol_patch.status_code == 200
    p = pol_patch.get_json()["ai_policy"]
    assert p["monthly_token_quota"] == 10_000_000
    assert p["daily_token_quota"] == 400_000
    assert p["per_student_daily_quota"] == 10_000
    assert p["hard_stop"] is False
    assert p["features_enabled"]["agent"] is False

    # Tenant analytics includes new metadata
    analytics = client.get(f"/api/admin/institutions/{parent.id}/analytics", headers=sa_h)
    assert analytics.status_code == 200
    adata = analytics.get_json()
    assert adata["campuses_count"] == 1
    assert adata["ai_policy"]["monthly_token_quota"] == 10_000_000
    assert adata["subscription_status"] == "active"
    assert "custom_limits" in adata
    assert "trial_ends_at" in adata

    # Bulk suspend requires reason
    no_reason = client.post(
        "/api/admin/institutions/bulk-status",
        json={"institution_ids": [child.id], "action": "suspend"},
        headers=sa_h,
    )
    assert no_reason.status_code == 400

    bulk_susp = client.post(
        "/api/admin/institutions/bulk-status",
        json={"institution_ids": [child.id], "action": "suspend", "reason": "Non-payment"},
        headers=sa_h,
    )
    assert bulk_susp.status_code == 200
    db.session.refresh(child)
    assert child.is_active is False
    assert child.subscription_status == "suspended"

    bulk_act = client.post(
        "/api/admin/institutions/bulk-status",
        json={"institution_ids": [child.id], "action": "activate"},
        headers=sa_h,
    )
    assert bulk_act.status_code == 200
    db.session.refresh(child)
    assert child.is_active is True
    assert child.subscription_status == "active"
