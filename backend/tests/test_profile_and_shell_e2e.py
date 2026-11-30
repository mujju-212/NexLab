"""End-to-end tests for Institution Admin Profile and Global Shell Widgets APIs."""
import io
import uuid
import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Section


@pytest.fixture()
def app_ctx(tmp_path, monkeypatch):
    db_file = tmp_path / "test_profile_shell.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-profile-shell-e2e")
    app = create_app('testing')
    app.config['RATELIMIT_ENABLED'] = False
    with app.app_context():
        db.drop_all()
        db.create_all()
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Apex Tech University",
            code=f"APEX-{uuid.uuid4().hex[:6].upper()}",
            plan="pro",
            is_active=True,
        )
        other_inst = Institution(
            id=str(uuid.uuid4()),
            name="Other College",
            code=f"OTH-{uuid.uuid4().hex[:6].upper()}",
            plan="starter",
            is_active=True,
        )
        db.session.add_all([inst, other_inst])
        db.session.flush()

        pw_hash = bcrypt.hashpw(b"AdminPass123!", bcrypt.gensalt()).decode()
        admin = User(
            id=str(uuid.uuid4()),
            full_name="Dr. Priya Nair",
            email="priya.admin@apextech.edu",
            password_hash=pw_hash,
            role="institution_admin",
            institution_id=inst.id,
            is_active=True,
        )
        student = User(
            id=str(uuid.uuid4()),
            full_name="Aarav Sharma",
            email="aarav.student@apextech.edu",
            password_hash=pw_hash,
            role="student",
            institution_id=inst.id,
            is_active=True,
        )
        other_user = User(
            id=str(uuid.uuid4()),
            full_name="Hidden Student",
            email="hidden@other.edu",
            password_hash=pw_hash,
            role="student",
            institution_id=other_inst.id,
            is_active=True,
        )
        db.session.add_all([admin, student, other_user])
        db.session.flush()

        ay = AcademicYear(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            year_label="2026-27",
            is_active=True,
        )
        db.session.add(ay)
        db.session.flush()

        batch = Batch(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            year_id=ay.id,
            name="CS 2026 Batch",
        )
        db.session.add(batch)
        db.session.flush()

        sec = Section(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            batch_id=batch.id,
            name="Section Alpha",
        )
        db.session.add(sec)
        db.session.commit()

        client = app.test_client()
        r_a = client.post("/api/auth/login", json={"email": "priya.admin@apextech.edu", "password": "AdminPass123!"})
        assert r_a.status_code == 200, r_a.get_json()
        admin_token = r_a.get_json().get("token") or r_a.get_json().get("access_token")
        r_s = client.post("/api/auth/login", json={"email": "aarav.student@apextech.edu", "password": "AdminPass123!"})
        assert r_s.status_code == 200, r_s.get_json()
        student_token = r_s.get_json().get("token") or r_s.get_json().get("access_token")
        yield {
            "app": app,
            "client": client,
            "inst": inst,
            "admin": admin,
            "student": student,
            "batch": batch,
            "section": sec,
            "admin_headers": {
                "Authorization": f"Bearer {admin_token}",
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
            },
            "student_headers": {
                "Authorization": f"Bearer {student_token}",
            },
        }
        db.session.remove()


def test_profile_get_parses_real_user_agent(app_ctx):
    res = app_ctx["client"].get("/api/institution/profile", headers=app_ctx["admin_headers"])
    assert res.status_code == 200
    body = res.get_json()
    device = body["security"]["current_session"]["device"]
    assert "Firefox on Linux" in device
    assert "Chrome on Windows" not in device


def test_profile_patch_validation_and_bio_clearing(app_ctx):
    c = app_ctx["client"]
    h = app_ctx["admin_headers"]

    # Reject unsafe profile_pic_url schemes
    for bad_url in ("javascript:alert(1)", "data:text/html,<script>", "//evil.com/x.png"):
        r = c.patch("/api/institution/profile", json={"profile_pic_url": bad_url}, headers=h)
        assert r.status_code == 400

    # Reject oversized phone (> 15 chars) and non-string types
    r = c.patch("/api/institution/profile", json={"phone": "1" * 25}, headers=h)
    assert r.status_code == 400
    r = c.patch("/api/institution/profile", json={"full_name": ["not", "a", "str"]}, headers=h)
    assert r.status_code == 400

    # Valid update + clearing bio stores None (not hardcoded motto)
    r = c.patch(
        "/api/institution/profile",
        json={
            "full_name": "Dr. Priya K. Nair",
            "phone": "+919876543210",
            "bio": "",
            "profile_pic_url": "/api/uploads/avatars/test.png",
        },
        headers=h,
    )
    assert r.status_code == 200
    user_data = r.get_json()["user"]
    assert user_data["full_name"] == "Dr. Priya K. Nair"
    assert user_data["phone"] == "+919876543210"
    assert user_data["bio"] == ""
    assert db.session.get(User, app_ctx["admin"].id).bio is None
    assert user_data["profile_pic_url"] == "/api/uploads/avatars/test.png"


def test_delete_account_support_ticket_accepts_account_category(app_ctx):
    r = app_ctx["client"].post(
        "/api/institution/help/tickets",
        json={
            "subject": "Administrator Account Ownership Transfer / Decommission",
            "message": "Transferring admin ownership to Dr. Rao.",
            "category": "account",
            "priority": "high",
        },
        headers=app_ctx["admin_headers"],
    )
    assert r.status_code == 201
    assert r.get_json()["ticket"]["category"] == "account"


def test_2fa_disable_blocks_oversized_password(app_ctx):
    admin = db.session.get(User, app_ctx["admin"].id)
    admin.two_factor_enabled = True
    admin.totp_secret = "JBSWY3DPEHPK3PXP"
    db.session.commit()

    r = app_ctx["client"].post(
        "/api/auth/2fa/toggle",
        json={"enabled": False, "password": "A" * 80},
        headers=app_ctx["admin_headers"],
    )
    assert r.status_code == 400
    assert "72 bytes" in r.get_json()["error"]


def test_global_search_resolves_batch_name_and_tenant_isolation(app_ctx):
    r = app_ctx["client"].get("/api/institution/search?q=Alpha", headers=app_ctx["admin_headers"])
    assert r.status_code == 200
    results = r.get_json()["results"]
    sec_hits = [x for x in results if x["type"] == "section"]
    assert len(sec_hits) == 1
    assert sec_hits[0]["sub_label"] == "Batch: CS 2026 Batch"
    assert app_ctx["batch"].id not in sec_hits[0]["sub_label"]

    # Tenant isolation: Hidden Student from other_inst must not appear
    r2 = app_ctx["client"].get("/api/institution/search?q=Hidden", headers=app_ctx["admin_headers"])
    assert r2.status_code == 200
    assert r2.get_json()["results"] == []


def test_rag_upload_defaults_private_and_checks_magic_bytes(app_ctx):
    c = app_ctx["client"]
    ah = app_ctx["admin_headers"]
    sh = app_ctx["student_headers"]

    # Spoofed PDF (bad magic bytes) rejected
    r_bad = c.post(
        "/api/ai/harness/documents/upload",
        data={"file": (io.BytesIO(b"#!/bin/sh\necho pwn"), "fake.pdf")},
        content_type="multipart/form-data",
        headers=ah,
    )
    assert r_bad.status_code == 400
    assert "Invalid PDF" in r_bad.get_json()["error"]

    # Valid .txt upload with no scope_type defaults to 'user' (private to admin)
    r_ok = c.post(
        "/api/ai/harness/documents/upload",
        data={"file": (io.BytesIO(b"Confidential HR salary memo for leadership."), "hr_memo.txt")},
        content_type="multipart/form-data",
        headers=ah,
    )
    assert r_ok.status_code == 201
    doc = r_ok.get_json()["document"]
    assert doc["scope_type"] == "user"

    # Student in same institution must NOT see admin's private document
    r_stu = c.get("/api/ai/harness/documents", headers=sh)
    assert r_stu.status_code == 200
    assert all(d["id"] != doc["id"] for d in r_stu.get_json()["documents"])

    # Clean delete commits DB then removes file
    r_del = c.delete(f"/api/ai/harness/documents/{doc['id']}", headers=ah)
    assert r_del.status_code == 200
