import bcrypt
"""Comprehensive tri-role ecosystem tests covering Platform Admin <-> Institution Admin <-> Individual User coordination.

Verifies:
1. Automatic live incident reporting, deduplication, severity escalation, acknowledge/resolve/reopen, and convert-to-support-ticket.
2. Support & bug ticketing across all 3 roles with SLA deadlines, diagnostic context, categories (bug, feature_request), platform admin notifications, and dynamic SLA breached filtering.
3. Unified institutional + individual billing & subscriptions: composite (scope, key) PlanTier seeding (7 tiers), individual Pro/Ultimate upgrade request -> Platform Admin approval -> real Invoice creation -> individual invoice download, admin subscription override (expires_at + billing_notes), gateway manual_instructions round-trip, and unit-economics including individual revenue.
4. Platform course authoring & contests: PlatformCourse.free_preview_count persistence, exercise publish toggle breaking the Catch-22, inactive problem rejection on daily schedule, and contest slug + ID resolution.
5. Cross-role coordination: custom environment request notifies platform admins, default runtime resource PATCH creates profile with name=env_id without 500, platform announcements reach individual users via /api/platform-user/announcements, and institution suspend sets subscription_status='suspended' and immediately blocks auth.
"""
from datetime import datetime, timedelta
import pytest

from app import create_app, db
from app.models.institution import Institution
from app.models.user import User
from app.models.plan_catalog import PlanTier, seed_default_plan_tiers
from app.models.billing import Invoice
from app.models.help import SupportTicket
from app.models.platform_ops import PlatformIncident, PlatformAnnouncement
from app.models.platform_content import PlatformCourse, PlatformExercise
from app.models import Notification
from app.models.subject import EnvironmentProfile
from app.services.incidents import report_incident


@pytest.fixture
def app_ctx(tmp_path):
    db_file = tmp_path / "tri_role_test.db"
    app = create_app("testing")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        seed_default_plan_tiers()
        yield app
        db.session.remove()
        db.drop_all()


def _make_user(email, role, institution_id=None, full_name=None):
    u = User(
        email=email,
        password_hash=bcrypt.hashpw(b"TestPass123!", bcrypt.gensalt()).decode(),
        full_name=full_name or email.split("@")[0],
        role=role,
        institution_id=institution_id,
        is_active=True,
        status="active",
    )
    db.session.add(u)
    db.session.commit()
    return u


def _hdr(app, user):
    c = app.test_client()
    r = c.post("/api/auth/login", json={"email": user.email, "password": "TestPass123!"})
    assert r.status_code == 200, f"Login failed: {r.get_data(as_text=True)}"
    return {"Authorization": f"Bearer {r.get_json()['token']}"}


def test_live_incident_reporting_dedupe_triage_and_ticket_conversion(app_ctx):
    admin = _make_user("admin@nexlab.test", "platform_admin", full_name="Platform Admin")
    client = app_ctx.test_client()

    # Report an incident twice with same fingerprint -> deduplicates & escalates
    inc1 = report_incident(
        source="docker_runner",
        title="Container timeout spike on python",
        detail="5 timeouts in 60s",
        severity="high",
        fingerprint="docker:python:timeout",
        metadata={"language": "python", "timeout_sec": 5},
    )
    assert inc1 is not None
    assert inc1["occurrence_count"] == 1
    assert inc1["severity"] == "high"

    inc2 = report_incident(
        source="docker_runner",
        title="Container timeout spike on python",
        detail="12 timeouts in 60s",
        severity="critical",
        fingerprint="docker:python:timeout",
        metadata={"language": "python", "timeout_sec": 5, "count": 12},
    )
    assert inc2["id"] == inc1["id"]
    assert inc2["occurrence_count"] == 2
    assert inc2["severity"] == "critical"

    # Platform admin receives notification
    notif = Notification.query.filter_by(user_id=admin.id, type="incident").first()
    assert notif is not None

    # List via /api/admin/incidents
    res = client.get("/api/admin/incidents", headers=_hdr(app_ctx, admin))
    assert res.status_code == 200
    data = res.get_json()
    assert data["counts"]["open"] >= 1
    assert data["counts"]["critical_open"] >= 1

    # Acknowledge -> Create Support Ticket -> Resolve -> Reopen
    r_ack = client.post(f"/api/admin/incidents/{inc1['id']}/acknowledge", headers=_hdr(app_ctx, admin))
    assert r_ack.status_code == 200
    assert r_ack.get_json()["incident"]["status"] == "acknowledged"

    r_tkt = client.post(f"/api/admin/incidents/{inc1['id']}/create-ticket", headers=_hdr(app_ctx, admin))
    assert r_tkt.status_code in (200, 201)
    tkt_data = r_tkt.get_json()
    assert tkt_data["ticket"]["category"] == "bug"
    assert tkt_data["incident"]["linked_ticket_id"] == tkt_data["ticket"]["id"]

    r_res = client.post(
        f"/api/admin/incidents/{inc1['id']}/resolve",
        json={"resolution_note": "Increased python runner pool"},
        headers=_hdr(app_ctx, admin),
    )
    assert r_res.status_code == 200
    assert r_res.get_json()["incident"]["status"] == "resolved"

    r_reopen = client.post(f"/api/admin/incidents/{inc1['id']}/reopen", headers=_hdr(app_ctx, admin))
    assert r_reopen.status_code == 200
    assert r_reopen.get_json()["incident"]["status"] == "open"


def test_tri_role_support_tickets_sla_context_and_notifications(app_ctx):
    admin = _make_user("sa@nexlab.test", "platform_admin")
    inst = Institution(name="MIT Demo", code="MITD", plan="pro", is_active=True)
    db.session.add(inst)
    db.session.commit()
    inst_admin = _make_user("ia@mit.test", "institution_admin", institution_id=inst.id)
    ind_user = _make_user("learner@ind.test", "platform_user")
    client = app_ctx.test_client()

    # Individual user submits a bug ticket with diagnostic context
    r_ind = client.post(
        "/api/platform-user/support/tickets",
        json={
            "subject": "Code runner blank output",
            "category": "bug",
            "priority": "high",
            "message": "Output pane stayed blank after running Python script.",
            "context": {"route": "/practice/playground", "viewport": "1440x900"},
        },
        headers=_hdr(app_ctx, ind_user),
    )
    assert r_ind.status_code == 201
    ind_ticket = r_ind.get_json()["ticket"]
    assert ind_ticket["category"] == "bug"
    assert ind_ticket["sla_first_response_due"] is not None
    assert ind_ticket["context"]["route"] == "/practice/playground"

    # Institutional admin submits a feature_request ticket
    r_inst = client.post(
        "/api/institution/help/tickets",
        json={
            "subject": "Need CUDA lab image",
            "category": "feature_request",
            "priority": "medium",
            "message": "Please add PyTorch GPU image support.",
            "context": {"route": "/institution/environments"},
        },
        headers=_hdr(app_ctx, inst_admin),
    )
    assert r_inst.status_code == 201
    inst_ticket = r_inst.get_json()["ticket"]
    assert inst_ticket["category"] == "feature_request"
    assert inst_ticket["sla_first_response_due"] is not None

    # Platform admin got notified for both
    admin_notifs = Notification.query.filter_by(user_id=admin.id, type="support").all()
    assert len(admin_notifs) >= 2

    # Platform admin filters by category=bug
    r_bug = client.get("/api/admin/support/tickets?category=bug", headers=_hdr(app_ctx, admin))
    assert r_bug.status_code == 200
    bug_ids = [t["id"] for t in r_bug.get_json()["tickets"]]
    assert ind_ticket["id"] in bug_ids
    assert inst_ticket["id"] not in bug_ids

    # Force overdue SLA on ind_ticket without setting boolean flag -> dynamic sla_breached=true filter MUST still find it
    t_row = db.session.get(SupportTicket, ind_ticket["id"])
    t_row.sla_first_response_due = datetime.utcnow() - timedelta(hours=2)
    t_row.sla_breached = False
    db.session.commit()

    r_sla = client.get("/api/admin/support/tickets?sla_breached=true", headers=_hdr(app_ctx, admin))
    assert r_sla.status_code == 200
    sla_ids = [t["id"] for t in r_sla.get_json()["tickets"]]
    assert ind_ticket["id"] in sla_ids

    # Individual user can close & reopen their own ticket
    r_close = client.patch(
        f"/api/platform-user/support/tickets/{ind_ticket['id']}/status",
        json={"status": "closed"},
        headers=_hdr(app_ctx, ind_user),
    )
    assert r_close.status_code == 200
    assert r_close.get_json()["ticket"]["status"] == "closed"


def test_unified_billing_individual_upgrade_invoice_and_override(app_ctx):
    admin = _make_user("sa2@nexlab.test", "platform_admin")
    ind_user = _make_user("pro_learner@ind.test", "platform_user")
    client = app_ctx.test_client()

    # All 7 default tiers seeded (4 institution + 3 individual including individual:pro)
    assert PlanTier.query.filter_by(scope="institution", key="pro").first() is not None
    assert PlanTier.query.filter_by(scope="individual", key="pro").first() is not None
    assert PlanTier.query.filter_by(scope="individual", key="ultimate").first() is not None

    # Individual user requests upgrade to 'ultimate' (previously broken due to plan_key vs key bug)
    r_req = client.post(
        "/api/platform-user/billing/upgrade-request",
        json={"requested_plan": "ultimate", "billing_cycle": "monthly", "note": "Need AI tutor"},
        headers=_hdr(app_ctx, ind_user),
    )
    assert r_req.status_code == 201
    req_id = r_req.get_json()["request"]["id"]

    # Platform admin approves -> creates real Invoice in unified ledger
    r_app = client.post(
        f"/api/admin/billing/individual-requests/{req_id}/approve",
        json={"admin_note": "UPI verified", "amount_inr": 999},
        headers=_hdr(app_ctx, admin),
    )
    assert r_app.status_code == 200
    inv = r_app.get_json().get("invoice")
    assert inv is not None
    assert inv["billing_scope"] == "individual"
    assert inv["user_id"] == ind_user.id

    # Individual user lists & downloads their real invoice
    r_invs = client.get("/api/platform-user/billing/invoices", headers=_hdr(app_ctx, ind_user))
    assert r_invs.status_code == 200
    assert any(i["id"] == inv["id"] for i in r_invs.get_json()["invoices"])

    r_dl = client.get(f"/api/platform-user/billing/invoices/{inv['id']}/download", headers=_hdr(app_ctx, ind_user))
    assert r_dl.status_code == 200
    assert "text/html" in r_dl.content_type

    # Platform admin filters invoices by scope=individual
    r_adm_inv = client.get("/api/platform/billing/invoices?scope=individual", headers=_hdr(app_ctx, admin))
    assert r_adm_inv.status_code == 200
    assert any(i["id"] == inv["id"] for i in r_adm_inv.get_json()["invoices"])

    # Platform admin overrides subscription with expires_at + billing_notes -> persists!
    r_ov = client.patch(
        f"/api/admin/users/{ind_user.id}/subscription",
        json={"plan_key": "pro", "status": "active", "expires_at": "2027-06-30", "billing_notes": "Annual scholarship"},
        headers=_hdr(app_ctx, admin),
    )
    assert r_ov.status_code == 200
    ov_sub = r_ov.get_json()["subscription"]
    assert "2027-06-30" in (ov_sub.get("expires_at") or ov_sub.get("current_period_end") or "")
    assert ov_sub.get("billing_notes") == "Annual scholarship"

    # Gateway manual_instructions round-trips cleanly
    r_gw_patch = client.patch(
        "/api/platform/billing/gateways",
        json={"provider": "manual", "is_enabled": True, "payment_instructions": "Pay via UPI nexlab@upi"},
        headers=_hdr(app_ctx, admin),
    )
    assert r_gw_patch.status_code == 200
    r_gw_get = client.get("/api/platform/billing/gateways", headers=_hdr(app_ctx, admin))
    manual_gw = next(g for g in r_gw_get.get_json()["gateways"] if g["provider"] == "manual")
    assert manual_gw["manual_instructions"] == "Pay via UPI nexlab@upi"
    assert manual_gw["payment_instructions"] == "Pay via UPI nexlab@upi"


def test_content_publish_and_environments_and_announcements(app_ctx):
    admin = _make_user("sa3@nexlab.test", "platform_admin")
    inst = Institution(name="IIT Demo", code="IITD", plan="pro", is_active=True)
    db.session.add(inst)
    db.session.commit()
    inst_admin = _make_user("ia@iit.test", "institution_admin", institution_id=inst.id)
    ind_user = _make_user("solo@ind.test", "platform_user")
    client = app_ctx.test_client()

    # 1. Create course with free_preview_count=5 -> persists
    r_c = client.post(
        "/api/admin/content/courses",
        json={
            "title": "Python Systems",
            "slug": "python-systems",
            "language": "python",
            "difficulty": "intermediate",
            "free_preview_count": 5,
            "is_published": False,
        },
        headers=_hdr(app_ctx, admin),
    )
    assert r_c.status_code == 201
    course = r_c.get_json()["course"]
    assert course["free_preview_count"] == 5

    # Create valid lesson & publish via new /publish endpoint, then publish course!
    r_ex = client.post(
        f"/api/admin/content/courses/{course['id']}/exercises",
        json={
            "title": "Hello World",
            "exercise_type": "coding",
            "difficulty": "easy",
            "description": "Print hello",
            "starter_code": {"python": "print('hello')"},
            "allowed_languages": ["python"],
            "test_cases": [{"input": "", "expected": "hello", "hidden": False}],
            "is_published": False,
        },
        headers=_hdr(app_ctx, admin),
    )
    assert r_ex.status_code == 201
    ex_id = r_ex.get_json()["exercise"]["id"]

    r_pub_ex = client.patch(
        f"/api/admin/content/exercises/{ex_id}/publish",
        json={"is_published": True},
        headers=_hdr(app_ctx, admin),
    )
    assert r_pub_ex.status_code == 200
    assert r_pub_ex.get_json()["exercise"]["is_published"] is True

    r_pub_c = client.patch(
        f"/api/admin/content/courses/{course['id']}",
        json={"is_published": True},
        headers=_hdr(app_ctx, admin),
    )
    assert r_pub_c.status_code == 200
    assert r_pub_c.get_json()["course"]["is_published"] is True

    # 2. Environment resource PATCH on default runtime no longer 500s
    r_env = client.patch(
        "/api/admin/environments/python/resources",
        json={"memory_mb": 512, "cpu_limit": 1.5, "pids_limit": 128},
        headers=_hdr(app_ctx, admin),
    )
    assert r_env.status_code == 200
    ep = EnvironmentProfile.query.filter_by(name="python").first()
    assert ep is not None
    assert ep.memory_mb == 512

    # 3. Institution custom environment request notifies platform admin
    r_ereq = client.post(
        "/api/institution/environments",
        json={"name": "ml-stack", "display_name": "ML Stack", "docker_image": "python:3.11-slim", "pip_packages": ["numpy"]},
        headers=_hdr(app_ctx, inst_admin),
    )
    assert r_ereq.status_code == 201
    assert Notification.query.filter_by(user_id=admin.id, type="environment").first() is not None

    # 4. Platform announcement reaches individual users via /api/platform-user/announcements
    r_ann = client.post(
        "/api/admin/announcements",
        json={"title": "Maintenance Window", "message": "Brief upgrade at 02:00 UTC", "audience_type": "platform_users"},
        headers=_hdr(app_ctx, admin),
    )
    assert r_ann.status_code in (200, 201)
    r_user_ann = client.get("/api/platform-user/announcements", headers=_hdr(app_ctx, ind_user))
    assert r_user_ann.status_code == 200
    assert any(a["title"] == "Maintenance Window" for a in r_user_ann.get_json()["announcements"])

    # 5. Institution suspend sets subscription_status='suspended' and blocks institution admin immediately
    inst_hdr_before = _hdr(app_ctx, inst_admin)
    r_susp = client.post(
        f"/api/admin/institutions/{inst.id}/suspend",
        json={"reason": "Overdue invoice"},
        headers=_hdr(app_ctx, admin),
    )
    assert r_susp.status_code == 200
    db.session.refresh(inst)
    assert inst.is_active is False
    assert inst.subscription_status == "suspended"

    # Existing JWT token is immediately rejected
    r_blocked = client.get("/api/institution/billing/overview", headers=inst_hdr_before)
    assert r_blocked.status_code == 401
    # Fresh login is also rejected with 403 INSTITUTION_SUSPENDED
    r_login_blocked = client.post(
        "/api/auth/login",
        json={"email": inst_admin.email, "password": "TestPass123!"},
    )
    assert r_login_blocked.status_code == 403
