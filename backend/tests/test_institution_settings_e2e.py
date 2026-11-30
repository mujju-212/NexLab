"""End-to-end tests for Institution Settings, Logo Upload, Policy Reset, and Live Enforcement."""
import io
import uuid
import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User


# Minimal valid 1x1 PNG bytes
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def settings_ctx(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-inst-settings-e2e")
    app = create_app("testing")
    app.config["RATELIMIT_ENABLED"] = False
    with app.app_context():
        db.drop_all()
        db.create_all()
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Apex Tech University",
            code=f"APEX-{uuid.uuid4().hex[:5].upper()}",
            plan="pro",
            is_active=True,
        )
        db.session.add(inst)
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
        db.session.add(admin)
        db.session.commit()

        client = app.test_client()
        r = client.post("/api/auth/login", json={"email": "priya.admin@apextech.edu", "password": "AdminPass123!"})
        assert r.status_code == 200
        tok = r.get_json()["token"]
        yield {
            "app": app,
            "client": client,
            "inst": inst,
            "headers": {"Authorization": f"Bearer {tok}"},
        }


def test_settings_get_and_validation_guards(settings_ctx):
    c = settings_ctx["client"]
    h = settings_ctx["headers"]

    r = c.get("/api/institution/settings", headers=h)
    assert r.status_code == 200
    body = r.get_json()
    assert body["name"] == "Apex Tech University"
    assert body["operational_settings"]["default_session_duration_mins"] == 90
    assert body["operational_settings"]["enforce_email_domain"] is False

    # Cannot enable enforce_email_domain when email_domain is blank
    r_bad_dom = c.patch(
        "/api/institution/settings",
        json={"operational_settings": {"enforce_email_domain": True}},
        headers=h,
    )
    assert r_bad_dom.status_code == 400
    assert "Verified Email Domain" in r_bad_dom.get_json()["error"]

    # Reject unsafe logo_url schemes and out-of-range operational values
    for bad_logo in ("javascript:alert(1)", "//evil.com/x.png"):
        r_l = c.patch("/api/institution/settings", json={"logo_url": bad_logo}, headers=h)
        assert r_l.status_code == 400

    r_bad_dur = c.patch(
        "/api/institution/settings",
        json={"operational_settings": {"default_session_duration_mins": 999}},
        headers=h,
    )
    assert r_bad_dur.status_code == 400

    r_bad_auto = c.patch(
        "/api/institution/settings",
        json={"operational_settings": {"auto_close_session_mins": 10}},
        headers=h,
    )
    assert r_bad_auto.status_code == 400


def test_settings_enforcement_on_user_creation_and_reset(settings_ctx):
    c = settings_ctx["client"]
    h = settings_ctx["headers"]

    # Save verified domain + enable domain enforcement + custom defaults
    r = c.patch(
        "/api/institution/settings",
        json={
            "email_domain": "apextech.edu",
            "logo_url": "/api/uploads/logos/campus.png",
            "operational_settings": {
                "enforce_email_domain": True,
                "require_password_reset_first_login": False,
                "default_timezone": "(GMT+00:00) UTC",
                "default_language": "English (US)",
                "default_session_duration_mins": 120,
                "default_passing_score": 55,
                "plagiarism_threshold_pct": 75,
                "allow_student_certificates": False,
            },
        },
        headers=h,
    )
    assert r.status_code == 200, r.get_json()
    op = r.get_json()["operational_settings"]
    assert op["enforce_email_domain"] is True
    assert op["default_passing_score"] == 55
    assert op["plagiarism_threshold_pct"] == 75

    # Creating a user outside @apextech.edu must be blocked with 400
    r_blocked = c.post(
        "/api/institution/users",
        json={"full_name": "External User", "email": "outsider@gmail.com", "role": "student"},
        headers=h,
    )
    assert r_blocked.status_code == 400
    assert "@apextech.edu" in r_blocked.get_json()["error"]

    # Creating a user inside @apextech.edu succeeds and inherits operational defaults
    r_ok = c.post(
        "/api/institution/users",
        json={"full_name": "Meera Rao", "email": "meera@apextech.edu", "role": "student"},
        headers=h,
    )
    assert r_ok.status_code == 201, r_ok.get_json()
    created = r_ok.get_json()["user"]
    assert created["must_change_password"] is False
    assert created["timezone"] == "(GMT+00:00) UTC"
    assert created["language"] == "English (US)"

    # Reset operational defaults preserves email_domain while resetting policies
    r_reset = c.post("/api/institution/settings/reset-defaults", headers=h)
    assert r_reset.status_code == 200
    reset_op = r_reset.get_json()["operational_settings"]
    assert reset_op["enforce_email_domain"] is False
    assert reset_op["default_session_duration_mins"] == 90
    assert reset_op["default_passing_score"] == 40
    assert r_reset.get_json()["institution"]["email_domain"] == "apextech.edu"


def test_institution_logo_upload_validation(settings_ctx):
    c = settings_ctx["client"]
    h = settings_ctx["headers"]

    # Spoofed non-image rejected
    r_bad = c.post(
        "/api/institution/settings/logo",
        data={"file": (io.BytesIO(b"not an image"), "fake.png")},
        content_type="multipart/form-data",
        headers=h,
    )
    assert r_bad.status_code == 400

    # Valid PNG accepted
    r_good = c.post(
        "/api/institution/settings/logo",
        data={"file": (io.BytesIO(VALID_PNG_BYTES), "campus_logo.png")},
        content_type="multipart/form-data",
        headers=h,
    )
    assert r_good.status_code == 200, r_good.get_json()
    assert r_good.get_json()["logo_url"]
