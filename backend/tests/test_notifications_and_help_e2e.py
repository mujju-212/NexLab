"""End-to-end tests for Institution Notifications, Enforced Alert Preferences,
and Institution <-> Platform Admin Support Ticket Lifecycle."""
import os
import uuid
import bcrypt
import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-notif-help-e2e-32bytes")
os.environ.setdefault("SECRET_KEY", "test-flask-secret-for-notif-help-e2e-32bytes")
os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("RATELIMIT_ENABLED", "false")

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.feedback import Notification


@pytest.fixture()
def client():
    app = create_app("testing")
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        inst1 = Institution(
            id=str(uuid.uuid4()),
            name="Apex Tech University",
            code=f"APX-{uuid.uuid4().hex[:4].upper()}",
            plan="pro",
            is_active=True,
        )
        inst2 = Institution(
            id=str(uuid.uuid4()),
            name="Other College",
            code=f"OTH-{uuid.uuid4().hex[:4].upper()}",
            plan="starter",
            is_active=True,
        )
        db.session.add_all([inst1, inst2])
        db.session.flush()

        admin1 = User(
            id=str(uuid.uuid4()),
            email="admin1@apextech.edu",
            full_name="Dr. Priya Nair",
            role="institution_admin",
            institution_id=inst1.id,
            is_active=True,
        )
        admin1.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode()

        admin2 = User(
            id=str(uuid.uuid4()),
            email="admin2@other.edu",
            full_name="Other Admin",
            role="institution_admin",
            institution_id=inst2.id,
            is_active=True,
        )
        admin2.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode()

        padmin = User(
            id=str(uuid.uuid4()),
            email="super@nexlab.io",
            full_name="Platform Support Lead",
            role="platform_admin",
            is_active=True,
        )
        padmin.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode()

        db.session.add_all([admin1, admin2, padmin])
        db.session.commit()

        tc = app.test_client()
        tok_inst1 = tc.post("/api/auth/login", json={"email": "admin1@apextech.edu", "password": "Password123!"}).get_json()["token"]
        tok_inst2 = tc.post("/api/auth/login", json={"email": "admin2@other.edu", "password": "Password123!"}).get_json()["token"]
        tok_plat = tc.post("/api/auth/login", json={"email": "super@nexlab.io", "password": "Password123!"}).get_json()["token"]

        yield {
            "client": tc,
            "h_inst1": {"Authorization": f"Bearer {tok_inst1}"},
            "h_inst2": {"Authorization": f"Bearer {tok_inst2}"},
            "h_plat": {"Authorization": f"Bearer {tok_plat}"},
            "inst1_id": inst1.id,
            "admin1_id": admin1.id,
            "padmin_id": padmin.id,
        }
        db.session.remove()
        db.drop_all()


def test_notifications_inbox_unread_toggle_and_type_counts(client):
    c = client["client"]
    h = client["h_inst1"]

    # Send test notification
    r = c.post("/api/institution/notifications/test", json={"channel": "in_app"}, headers=h)
    assert r.status_code == 200

    # List notifications with type_counts
    r = c.get("/api/notifications", headers=h)
    assert r.status_code == 200
    d = r.get_json()
    assert d["unread"] == 1
    assert d["type_counts"].get("alert", 0) == 1
    nid = d["notifications"][0]["id"]

    # Mark read -> unread=0
    assert c.post(f"/api/notifications/{nid}/read", headers=h).status_code == 200
    assert c.get("/api/notifications/unread", headers=h).get_json()["unread"] == 0

    # Mark unread -> unread=1
    assert c.post(f"/api/notifications/{nid}/unread", headers=h).status_code == 200
    assert c.get("/api/notifications/unread", headers=h).get_json()["unread"] == 1

    # Filter by type & search
    r_filt = c.get("/api/notifications?type=alert&filter=unread&q=temporary", headers=h)
    assert r_filt.status_code == 200
    assert len(r_filt.get_json()["notifications"]) == 1

    # Mark read & clear read
    assert c.post(f"/api/notifications/{nid}/read", headers=h).status_code == 200
    r_clear = c.delete("/api/notifications/clear-read", headers=h)
    assert r_clear.status_code == 200
    assert r_clear.get_json()["deleted"] == 1


def test_end_to_end_support_ticket_lifecycle_and_pref_enforcement(client):
    c = client["client"]
    h1 = client["h_inst1"]
    h2 = client["h_inst2"]
    hp = client["h_plat"]

    # 1. Institution Admin creates a ticket -> Platform Admin gets notified
    r_create = c.post("/api/institution/help/tickets", json={
        "subject": "Need increased AI quota for finals week",
        "category": "ai",
        "priority": "urgent",
        "message": "We have 400 students taking lab finals next Monday.",
    }, headers=h1)
    assert r_create.status_code == 201
    ticket = r_create.get_json()["ticket"]
    tid = ticket["id"]

    p_notifs = c.get("/api/notifications?type=support", headers=hp).get_json()
    assert p_notifs["unread"] >= 1
    assert any(ticket["ticket_number"] in n["title"] for n in p_notifs["notifications"])

    # 2. Cross-tenant isolation: inst2 cannot access/reply/update inst1's ticket
    assert c.get(f"/api/institution/help/tickets/{tid}", headers=h2).status_code == 404
    assert c.post(f"/api/institution/help/tickets/{tid}/replies", json={"body": "hijack"}, headers=h2).status_code == 404
    assert c.patch(f"/api/institution/help/tickets/{tid}/status", json={"status": "closed"}, headers=h2).status_code == 404

    # 3. Platform Admin lists tickets & sees urgent_open == 1
    r_admin_list = c.get("/api/admin/support/tickets?status=open", headers=hp)
    assert r_admin_list.status_code == 200
    ald = r_admin_list.get_json()
    assert ald["counts"]["open"] == 1
    assert ald["counts"]["urgent_open"] == 1
    assert ald["tickets"][0]["institution_name"] == "Apex Tech University"

    # 4. Platform Admin posts internal note -> hidden from institution admin
    r_int = c.post(f"/api/admin/support/tickets/{tid}/replies", json={
        "body": "Internal check: account is on Pro plan, approve +50k tokens.",
        "is_internal": True,
    }, headers=hp)
    assert r_int.status_code == 201
    assert r_int.get_json()["ticket"]["status"] == "open"  # internal note doesn't flip status

    inst_detail = c.get(f"/api/institution/help/tickets/{tid}", headers=h1).get_json()["ticket"]
    assert len(inst_detail["replies"]) == 0  # internal note must NEVER leak

    # 5. Mute support_updates preference -> verify Platform Admin reply does NOT notify inst1
    assert c.patch("/api/institution/notifications/preferences", json={"support_updates": False}, headers=h1).status_code == 200
    before_count = c.get("/api/notifications?type=support", headers=h1).get_json()["total"]

    r_pub = c.post(f"/api/admin/support/tickets/{tid}/replies", json={
        "body": "We have increased your AI quota for finals week!",
        "is_internal": False,
    }, headers=hp)
    assert r_pub.status_code == 201
    assert r_pub.get_json()["ticket"]["status"] == "in_progress"

    after_muted = c.get("/api/notifications?type=support", headers=h1).get_json()["total"]
    assert after_muted == before_count  # muted preference enforced!

    # 6. Re-enable preferences via reset -> Platform Admin resolves ticket -> inst1 IS notified!
    r_reset = c.post("/api/institution/notifications/preferences/reset", headers=h1)
    assert r_reset.status_code == 200
    assert r_reset.get_json()["preferences"]["support_updates"] is True

    r_res = c.patch(f"/api/admin/support/tickets/{tid}", json={
        "status": "resolved",
        "resolution_note": "Added 50k bonus tokens to Pro tier for 14 days.",
    }, headers=hp)
    assert r_res.status_code == 200
    assert r_res.get_json()["ticket"]["status"] == "resolved"
    assert r_res.get_json()["ticket"]["resolved_at"] is not None

    after_unmuted = c.get("/api/notifications?type=support", headers=h1).get_json()
    assert after_unmuted["total"] == before_count + 1
    assert any("Resolved" in n["title"] for n in after_unmuted["notifications"])

    # 7. Institution Admin posts follow-up reply -> ticket auto-reopens to open
    r_inst_reply = c.post(f"/api/institution/help/tickets/{tid}/replies", json={
        "body": "Confirmed! Can we also confirm the billing cycle won't change?",
    }, headers=h1)
    assert r_inst_reply.status_code == 201
    assert r_inst_reply.get_json()["ticket"]["status"] == "open"
    assert len(r_inst_reply.get_json()["ticket"]["replies"]) == 2  # public admin reply + inst reply

    # 8. Institution Admin closes ticket
    r_close = c.patch(f"/api/institution/help/tickets/{tid}/status", json={"status": "closed"}, headers=h1)
    assert r_close.status_code == 200
    assert r_close.get_json()["ticket"]["status"] == "closed"


def test_help_overview_rating_and_assistant(client):
    c = client["client"]
    h1 = client["h_inst1"]

    r = c.get("/api/institution/help/overview?category=users", headers=h1)
    assert r.status_code == 200
    d = r.get_json()
    assert len(d["faqs"]) >= 1
    faq_id = d["faqs"][0]["id"]

    r_rate = c.post(f"/api/institution/help/faqs/{faq_id}/rate", json={"helpful": True}, headers=h1)
    assert r_rate.status_code == 200
    assert r_rate.get_json()["helpful_count"] == 1

    r_bot = c.post("/api/institution/help/assistant", json={"message": "How do I bulk CSV import students?"}, headers=h1)
    assert r_bot.status_code == 200
    assert r_bot.get_json()["suggest_ticket"] is False

    r_miss = c.post("/api/institution/help/assistant", json={"message": "zzqxxyy nonexistent widget"}, headers=h1)
    assert r_miss.status_code == 200
    assert r_miss.get_json()["suggest_ticket"] is True
