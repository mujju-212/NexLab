"""
Phase 4 Regression Suite — Track C1: Auth, Security Headers, TOTP 2FA, Forgot Password & Tenant Isolation.

Runs against the live PostgreSQL instance with deterministic self-cleaning fixtures.
"""
import base64
import hashlib
import hmac
import os
import struct
import time
import uuid

import pytest
import bcrypt

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

from app import create_app
from app.auth.utils import invalidate_force_logout_cache
from app.extensions import db, limiter
from app.models import (
    AcademicYear,
    AuditLog,
    Batch,
    Department,
    Experiment,
    Institution,
    Intervention,
    LabSession,
    Notification,
    PlagiarismFlag,
    Section,
    SectionStudent,
    SectionSubject,
    Subject,
    TestCase,
    User,
)


def _compute_totp(secret_b32: str, step: int = 30, ts: float | None = None) -> str:
    padded = secret_b32.strip().upper()
    padded += "=" * ((8 - len(padded) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = int((time.time() if ts is None else ts) // step)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def _cleanup_fixture_data(inst_ids: list[str], user_ids: list[str]) -> None:
    db.session.rollback()
    if user_ids:
        Notification.query.filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
    if user_ids or inst_ids:
        q = AuditLog.query
        conds = []
        if user_ids:
            conds.append(AuditLog.actor_id.in_(user_ids))
        if inst_ids:
            conds.append(AuditLog.institution_id.in_(inst_ids))
        q.filter(db.or_(*conds)).delete(synchronize_session=False)
    if inst_ids:
        Intervention.query.filter(Intervention.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        PlagiarismFlag.query.filter(PlagiarismFlag.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        exp_ids = [r[0] for r in db.session.query(Experiment.id).filter(Experiment.institution_id.in_(inst_ids)).all()]
        if exp_ids:
            TestCase.query.filter(TestCase.experiment_id.in_(exp_ids)).delete(synchronize_session=False)
        LabSession.query.filter(LabSession.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Experiment.query.filter(Experiment.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        sec_ids = [r[0] for r in db.session.query(Section.id).filter(Section.institution_id.in_(inst_ids)).all()]
        if sec_ids or user_ids:
            ss_conds = []
            if sec_ids:
                ss_conds.append(SectionStudent.section_id.in_(sec_ids))
            if user_ids:
                ss_conds.append(SectionStudent.student_id.in_(user_ids))
            SectionStudent.query.filter(db.or_(*ss_conds)).delete(synchronize_session=False)
        SectionSubject.query.filter(SectionSubject.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Section.query.filter(Section.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Batch.query.filter(Batch.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        AcademicYear.query.filter(AcademicYear.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Subject.query.filter(Subject.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    if user_ids:
        from app.models.institution import PlatformConfig
        PlatformConfig.query.filter(
            PlatformConfig.key.in_([f"mfa_state:{uid}" for uid in user_ids])
        ).delete(synchronize_session=False)
        User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    if inst_ids:
        Department.query.filter(Department.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Institution.query.filter(Institution.id.in_(inst_ids)).delete(synchronize_session=False)
    db.session.commit()
    for uid in user_ids:
        invalidate_force_logout_cache(uid)


@pytest.fixture(scope="module")
def app_ctx():
    app = create_app()
    app.config["TESTING"] = True
    app.config["RATELIMIT_ENABLED"] = False
    limiter.enabled = False
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture(scope="module")
def tenant_env(app_ctx):
    tag = uuid.uuid4().hex[:8]
    pw_hash = bcrypt.hashpw(b"TestPass123!", bcrypt.gensalt()).decode()

    inst_a = Institution(name=f"P4 Auth Inst A {tag}", code=f"P4A{tag[:5].upper()}")
    inst_b = Institution(name=f"P4 Auth Inst B {tag}", code=f"P4B{tag[:5].upper()}")
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    admin_a = User(
        institution_id=inst_a.id,
        email=f"p4_admin_a_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Admin A",
        role="institution_admin",
        is_active=True,
    )
    inst_user_a = User(
        institution_id=inst_a.id,
        email=f"p4_instr_a_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Instructor A",
        role="instructor",
        is_active=True,
    )
    inst_user_b = User(
        institution_id=inst_b.id,
        email=f"p4_instr_b_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Instructor B",
        role="instructor",
        is_active=True,
    )
    db.session.add_all([admin_a, inst_user_a, inst_user_b])
    db.session.flush()

    subj_b = Subject(
        institution_id=inst_b.id,
        name=f"P4 Secret Subject B {tag}",
        code=f"SB{tag[:4].upper()}",
    )
    db.session.add(subj_b)
    db.session.flush()

    exp_b = Experiment(
        institution_id=inst_b.id,
        subject_id=subj_b.id,
        instructor_id=inst_user_b.id,
        exp_number=1,
        title=f"P4 Isolated Exp B {tag}",
    )
    db.session.add(exp_b)
    db.session.commit()

    env = {
        "tag": tag,
        "inst_ids": [inst_a.id, inst_b.id],
        "user_ids": [admin_a.id, inst_user_a.id, inst_user_b.id],
        "admin_a_id": admin_a.id,
        "admin_a_email": admin_a.email,
        "instr_a_id": inst_user_a.id,
        "instr_a_email": inst_user_a.email,
        "instr_b_email": inst_user_b.email,
        "exp_b_id": exp_b.id,
        "password": "TestPass123!",
    }
    try:
        yield env
    finally:
        _cleanup_fixture_data(env["inst_ids"], env["user_ids"])


def _login(client, email: str, password: str, totp_code: str | None = None):
    payload = {"email": email, "password": password}
    if totp_code is not None:
        payload["totp_code"] = totp_code
    return client.post("/api/auth/login", json=payload)


def test_health_and_security_headers(app_ctx):
    client = app_ctx.test_client()
    res = client.get("/health", headers={"X-Request-ID": "req-p4-health-001"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert isinstance(body["db_latency_ms"], (int, float))
    assert body["request_id"] == "req-p4-health-001"
    assert res.headers.get("X-Request-ID") == "req-p4-health-001"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in res.headers


def test_json_404_and_405_handlers(app_ctx):
    client = app_ctx.test_client()
    r404 = client.get("/api/does-not-exist-p4")
    assert r404.status_code == 404
    assert r404.is_json
    assert "error" in r404.get_json()

    r405 = client.delete("/health")
    assert r405.status_code == 405
    assert r405.is_json
    assert "error" in r405.get_json()


def test_auth_cache_control_no_store(app_ctx, tenant_env):
    client = app_ctx.test_client()
    res = _login(client, tenant_env["instr_a_email"], tenant_env["password"])
    assert res.status_code == 200
    assert "no-store" in (res.headers.get("Cache-Control") or "")


def test_totp_2fa_full_lifecycle(app_ctx, tenant_env):
    client = app_ctx.test_client()
    login_res = _login(client, tenant_env["instr_a_email"], tenant_env["password"])
    assert login_res.status_code == 200
    token = login_res.get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start setup
    setup_res = client.post("/api/auth/2fa/setup", headers=headers)
    assert setup_res.status_code == 200
    setup_data = setup_res.get_json()
    secret = setup_data["secret"]
    assert secret and setup_data["otpauth_uri"].startswith("otpauth://totp/")
    assert setup_data["two_factor_enabled"] is False

    # 2. Invalid verify-setup code -> 400
    bad_ver = client.post("/api/auth/2fa/verify-setup", json={"code": "000000"}, headers=headers)
    assert bad_ver.status_code == 400

    # 3. Valid verify-setup code -> 200
    valid_code = _compute_totp(secret)
    ok_ver = client.post("/api/auth/2fa/verify-setup", json={"code": valid_code}, headers=headers)
    assert ok_ver.status_code == 200
    assert ok_ver.get_json()["two_factor_enabled"] is True

    # 4. Login without TOTP -> mfa_required
    mfa_challenge = _login(client, tenant_env["instr_a_email"], tenant_env["password"])
    assert mfa_challenge.status_code == 200
    assert mfa_challenge.get_json().get("mfa_required") is True
    assert "token" not in mfa_challenge.get_json()

    # 5. Login with invalid TOTP -> 401
    bad_login = _login(client, tenant_env["instr_a_email"], tenant_env["password"], totp_code="000000")
    assert bad_login.status_code == 401

    # 5b. Replaying the same TOTP step used in verify-setup -> 401
    replay_login = _login(client, tenant_env["instr_a_email"], tenant_env["password"], totp_code=valid_code)
    assert replay_login.status_code == 401

    # 6. Login with next-window valid TOTP -> 200 + token
    from unittest.mock import patch as _patch
    t_next = time.time() + 30
    with _patch("time.time", return_value=t_next):
        good_login = _login(client, tenant_env["instr_a_email"], tenant_env["password"], totp_code=_compute_totp(secret, ts=t_next))
    assert good_login.status_code == 200
    assert "token" in good_login.get_json()

    # 6b. Calling /2fa/setup while already enabled -> 409 (no active secret leak)
    dup_setup = client.post("/api/auth/2fa/setup", headers=headers)
    assert dup_setup.status_code == 409
    assert "secret" not in dup_setup.get_json()

    # 7a. Disable 2FA without password or TOTP code -> 400
    dis_missing = client.post("/api/auth/2fa/toggle", json={"enabled": False}, headers=headers)
    assert dis_missing.status_code == 400

    # 7b. Disable 2FA with wrong password -> 401
    dis_bad_pw = client.post(
        "/api/auth/2fa/toggle",
        json={"enabled": False, "password": "WrongPassword!999"},
        headers=headers,
    )
    assert dis_bad_pw.status_code == 401

    # 7c. Disable 2FA with TOTP-only (missing password) -> 400
    t_dis = t_next + 30
    with _patch("time.time", return_value=t_dis):
        dis_totp_only = client.post(
            "/api/auth/2fa/toggle",
            json={"enabled": False, "code": _compute_totp(secret, ts=t_dis)},
            headers=headers,
        )
    assert dis_totp_only.status_code == 400

    # 7d. Disable 2FA with password-only (missing TOTP) -> 400
    dis_pw_only = client.post(
        "/api/auth/2fa/toggle",
        json={"enabled": False, "password": tenant_env["password"]},
        headers=headers,
    )
    assert dis_pw_only.status_code == 400

    # 7e. Disable 2FA with both current password and next-window valid TOTP -> 200
    with _patch("time.time", return_value=t_dis):
        dis_both = client.post(
            "/api/auth/2fa/toggle",
            json={
                "enabled": False,
                "password": tenant_env["password"],
                "code": _compute_totp(secret, ts=t_dis),
            },
            headers=headers,
        )
    assert dis_both.status_code == 200
    assert dis_both.get_json()["two_factor_enabled"] is False


def test_forgot_password_enumeration_safe_and_admin_notified(app_ctx, tenant_env):
    client = app_ctx.test_client()

    # Invalid email format -> 400
    r_bad = client.post("/api/auth/forgot-password", json={"email": "not-an-email"})
    assert r_bad.status_code == 400

    # Unknown email vs existing email -> identical 200 message
    r_unknown = client.post("/api/auth/forgot-password", json={"email": "nobody-p4-nonexistent@example.test"})
    r_known = client.post("/api/auth/forgot-password", json={"email": tenant_env["instr_a_email"]})
    assert r_unknown.status_code == 200
    assert r_known.status_code == 200
    assert r_unknown.get_json()["message"] == r_known.get_json()["message"]

    # Admin of Inst A should have received a notification
    notif = Notification.query.filter_by(user_id=tenant_env["admin_a_id"]).first()
    assert notif is not None
    assert tenant_env["instr_a_email"] in (notif.message or "")


def test_cross_tenant_experiment_isolation(app_ctx, tenant_env):
    client = app_ctx.test_client()
    token_a = _login(client, tenant_env["instr_a_email"], tenant_env["password"]).get_json()["token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Instructor from Institution A must get 404 on Institution B's experiment
    res = client.get(f"/api/instructor/experiments/{tenant_env['exp_b_id']}", headers=headers_a)
    assert res.status_code == 404
