"""Phase 5 Full-System Audit Regression Suite.

Covers high-impact security, tenant-isolation, billing, execution, socket,
AI harness, and academic-integrity fixes introduced during the 20-subagent audit.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta

import pytest

from app import create_app, db
from app.models.admin_copilot import AIAsyncJob
from app.models.ai_provider import AIProviderConfig
from app.models.billing import Invoice
from app.models.certificates import IssuedCertificate
from app.models.exam import Exam, ExamAttempt, ExamQuestion
from app.models.institution import Institution
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import StudentXP
from app.models.user import User
from app.sockets.state_store import SocketStateStore


@pytest.fixture
def app_ctx(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("JWT_SECRET_KEY", "phase5-audit-jwt-secret-key-32bytes!")
    monkeypatch.setenv("FLASK_ENV", "testing")
    monkeypatch.setenv("RATELIMIT_ENABLED", "false")
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    with app.app_context():
        db.create_all()
        yield app, app.test_client()
        db.session.remove()
        db.drop_all()


def _token_headers(app, user: User) -> dict[str, str]:
    from flask_jwt_extended import create_access_token
    with app.app_context():
        tok = create_access_token(
            identity=user.id,
            additional_claims={
                "role": user.role,
                "institution_id": user.institution_id,
                "email": user.email,
                "full_name": user.full_name,
            },
        )
    return {"Authorization": f"Bearer {tok}"}


def test_cors_allows_x_csrf_token_header(app_ctx):
    """CORS preflight MUST advertise X-CSRF-TOKEN so cookie-auth mutations work cross-origin."""
    _, client = app_ctx
    res = client.options(
        "/api/auth/logout",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-CSRF-TOKEN",
        },
    )
    allow_hdrs = (res.headers.get("Access-Control-Allow-Headers") or "").lower()
    assert "x-csrf-token" in allow_hdrs


def test_webhook_rejects_mismatched_amount_and_void_invoice(app_ctx, monkeypatch):
    """Razorpay/Stripe webhooks MUST reject missing/mismatched amounts and void invoices."""
    app, client = app_ctx
    inst = Institution(id=str(uuid.uuid4()), name="WH Inst", code="WHI-1", plan="free", is_active=True)
    db.session.add(inst)
    db.session.flush()
    inv_open = Invoice(
        id=str(uuid.uuid4()), institution_id=inst.id, invoice_number="INV-P5-OPEN",
        amount=1000.0, currency="₹", status="pending", plan="pro",
    )
    inv_void = Invoice(
        id=str(uuid.uuid4()), institution_id=inst.id, invoice_number="INV-P5-VOID",
        amount=1000.0, currency="₹", status="void", plan="pro",
    )
    db.session.add_all([inv_open, inv_void])
    db.session.commit()

    secret = "rzp_phase5_secret"
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", secret)

    def _post_rzp(payload: dict):
        raw = json.dumps(payload).encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        return client.post(
            "/api/platform/webhooks/razorpay",
            data=raw,
            content_type="application/json",
            headers={"X-Razorpay-Signature": sig},
        )

    # Underpayment (100 INR instead of 1000 INR) -> 400
    r_low = _post_rzp({
        "event": "payment.captured",
        "payload": {"payment": {"entity": {
            "id": "pay_low", "amount": 10000, "currency": "INR",
            "notes": {"invoice_number": "INV-P5-OPEN"},
        }}},
    })
    assert r_low.status_code == 400
    assert Invoice.query.get(inv_open.id).status == "pending"

    # Void invoice -> 409 (must not resurrect)
    r_void = _post_rzp({
        "event": "payment.captured",
        "payload": {"payment": {"entity": {
            "id": "pay_void", "amount": 100000, "currency": "INR",
            "notes": {"invoice_number": "INV-P5-VOID"},
        }}},
    })
    assert r_void.status_code in (400, 409)
    assert Invoice.query.get(inv_void.id).status == "void"


def test_free_preview_count_zero_locks_first_exercise(app_ctx):
    """PlatformCourse.free_preview_count == 0 must lock exercise 0 (not fall back to 3)."""
    app, client = app_ctx
    u = User(
        id=str(uuid.uuid4()), email="free0@p5.test", full_name="Free Learner",
        role="platform_user", password_hash="x", is_active=True, status="active",
    )
    course = PlatformCourse(
        id=str(uuid.uuid4()), slug="p5-zero-preview", title="Zero Preview Course",
        language="python", is_published=True, free_preview_count=0,
    )
    db.session.add_all([u, course])
    db.session.flush()
    ex = PlatformExercise(
        id=str(uuid.uuid4()), course_id=course.id, title="Ex 0",
        description="First exercise", order_index=1, is_published=True,
    )
    db.session.add(ex)
    db.session.commit()

    hdrs = _token_headers(app, u)
    r = client.get(f"/api/platform-user/exercises/{ex.id}", headers=hdrs)
    assert r.status_code == 403


def test_leaderboard_institution_scope_idor_blocked(app_ctx):
    """Requesting scope=institution with another institution_id must be scoped to caller's institution."""
    app, client = app_ctx
    inst_a = Institution(id=str(uuid.uuid4()), name="Inst A", code="P5A", plan="pro", is_active=True)
    inst_b = Institution(id=str(uuid.uuid4()), name="Inst B", code="P5B", plan="pro", is_active=True)
    db.session.add_all([inst_a, inst_b])
    db.session.flush()
    stu_a = User(
        id=str(uuid.uuid4()), institution_id=inst_a.id, email="stua@p5.test",
        full_name="Student A", role="student", password_hash="x", is_active=True, status="active",
    )
    stu_b = User(
        id=str(uuid.uuid4()), institution_id=inst_b.id, email="stub@p5.test",
        full_name="Secret Student B", role="student", password_hash="x", is_active=True, status="active",
    )
    db.session.add_all([stu_a, stu_b])
    db.session.flush()
    db.session.add_all([
        StudentXP(student_id=stu_a.id, total_xp=100, profile_public=True),
        StudentXP(student_id=stu_b.id, total_xp=9999, profile_public=True),
    ])
    db.session.commit()

    hdrs_a = _token_headers(app, stu_a)
    r = client.get(f"/api/platform-user/analytics/leaderboard?scope=institution&scope_id={inst_b.id}", headers=hdrs_a)
    assert r.status_code == 200
    names = [row.get("name") for row in r.get_json().get("leaderboard", [])]
    assert "Secret Student B" not in names


def test_ai_models_redact_provider_headers_and_async_job_input_payload(app_ctx):
    """AIProviderConfig.to_dict() must redact custom_headers and AIAsyncJob.to_dict() must omit input_payload."""
    prov = AIProviderConfig(
        id=str(uuid.uuid4()), name="Custom LLM", provider_type="openai_compat",
        base_url="https://api.example.com/v1",
        extra_headers={"Authorization": "Bearer super-secret-key", "X-Custom": "abc"},
    )
    prov_dict = prov.to_dict()
    assert "super-secret-key" not in json.dumps(prov_dict)
    assert "extra_headers" not in prov_dict or "super-secret-key" not in json.dumps(prov_dict)

    job = AIAsyncJob(
        id=str(uuid.uuid4()), user_id=str(uuid.uuid4()), job_type="pdf_ingest",
        status="queued", input_payload={"raw_secret_doc": "CONFIDENTIAL-PII"},
    )
    job_dict = job.to_dict()
    assert "input_payload" not in job_dict
    assert "CONFIDENTIAL-PII" not in json.dumps(job_dict)


def test_socket_state_store_ghost_presence_and_unregister(app_ctx):
    """Unregistering a socket must return remaining=0 and leave no ghost entries."""
    store = SocketStateStore()
    store.register_socket("sid-1", "s-1", "u-1", "student", "Alice")
    store.register_socket("sid-2", "s-1", "u-1", "student", "Alice")
    meta1, has_remaining1 = store.unregister_socket("sid-1")
    assert meta1 is not None and has_remaining1 is True
    meta2, has_remaining2 = store.unregister_socket("sid-2")
    assert meta2 is not None and has_remaining2 is False
    meta3, has_remaining3 = store.unregister_socket("sid-2")
    assert meta3 is None and has_remaining3 is False


def test_public_certificate_verify_omits_revocation_reason(app_ctx):
    """Public /api/certificates/verify/<code> must not leak internal revocation_reason."""
    app, client = app_ctx
    u = User(
        id=str(uuid.uuid4()), email="certu@p5.test", full_name="Cert Holder",
        role="platform_user", password_hash="x", is_active=True, status="active",
    )
    db.session.add(u)
    db.session.flush()
    cert = IssuedCertificate(
        id=str(uuid.uuid4()), user_id=u.id, recipient_name="Cert Holder",
        course_title="Algorithms", certificate_code="NEX-P5-REVOKED-1",
        status="revoked", revocation_reason="Internal misconduct investigation #42",
    )
    db.session.add(cert)
    db.session.commit()

    r = client.get("/api/certificates/verify/NEX-P5-REVOKED-1")
    assert r.status_code == 200
    body = r.get_json()
    assert body["valid"] is False
    assert body["status"] == "revoked"
    assert "revocation_reason" not in body
    assert "misconduct" not in json.dumps(body)


def test_execution_trace_returns_503_when_execution_disabled(app_ctx):
    """When DOCKER_RUNNER_ENABLED=false and AI is enabled, /api/execution/trace must return 503 (never run local python3)."""
    app, client = app_ctx
    u = User(
        id=str(uuid.uuid4()), email="traceu@p5.test", full_name="Trace User",
        role="platform_user", password_hash="x", is_active=True, status="active",
    )
    db.session.add(u)
    db.session.commit()
    hdrs = _token_headers(app, u)
    r = client.post("/api/execution/trace", headers=hdrs, json={"code": "print(1)", "language": "python"})
    assert r.status_code == 503


# ── Round 2 Deep Adversarial Audit Regression Tests ──────────────────────────

def test_round2_approval_list_reviewer_name_and_no_self_approval(app_ctx):
    """list_approval_requests uses reviewer_user_id without AttributeError, and self-approval is blocked (403)."""
    from app.ai.approval_service import (
        create_approval_request,
        list_approval_requests,
        approve_and_execute_request,
    )
    app, client = app_ctx
    inst = Institution(id=str(uuid.uuid4()), name="R2 Inst", code="R2A", plan="pro", is_active=True)
    db.session.add(inst)
    db.session.flush()
    iadmin = User(
        id=str(uuid.uuid4()), institution_id=inst.id, email="iadmin@r2.test",
        full_name="Inst Admin", role="institution_admin", password_hash="x", is_active=True, status="active",
    )
    db.session.add(iadmin)
    db.session.commit()

    req = create_approval_request(
        requester_user_id=iadmin.id,
        requester_role="institution_admin",
        institution_id=inst.id,
        action_name="bulk_enroll",
        action_title="Self Request",
        action_payload={"count": 5},
    )
    # List must not raise AttributeError
    listed = list_approval_requests("institution_admin", iadmin.id, inst.id)
    assert listed["total"] >= 1

    # Self-approval must be rejected with 403
    body, status = approve_and_execute_request(
        req.id,
        reviewer_user_id=iadmin.id,
        reviewer_role="institution_admin",
        reviewer_institution_id=inst.id,
        expected_digest=req.preview_digest,
    )
    assert status == 403
    assert "own" in body.get("error", "").lower()


def test_round2_normalize_grade_pct_and_nan_guards(app_ctx):
    """_normalize_grade_pct must not inflate canonical 0-100 scores and must reject NaN."""
    from app.student.routes import _normalize_grade_pct
    from app.services.grading_service import _clamp_pct, _safe_weight

    assert _normalize_grade_pct(15.0, 20) == 15.0
    assert _normalize_grade_pct(float("nan"), 100) is None
    assert _normalize_grade_pct(float("inf"), 100) is None
    assert _clamp_pct(float("nan")) is None
    assert _clamp_pct(float("-inf")) is None
    assert _clamp_pct(87.5) == 87.5
    assert _safe_weight(float("nan")) == 0.0
    assert _safe_weight(-5) == 0.0


def test_round2_storage_key_validation_and_provider_ssrf_guard(app_ctx):
    """Storage keys must reject path traversal/backslashes/NUL, and provider SSRF blocks metadata IP even with local endpoints allowed."""
    import os
    from app.services.storage import _validate_storage_key
    from app.ai.providers.base import validate_base_url, merge_extra_headers, ProviderError

    assert _validate_storage_key("certificates/cert_1.pdf") == "certificates/cert_1.pdf"
    for bad in ("../etc/passwd", "/abs/path.pdf", "a\\b.pdf", "a\x00b.pdf", "a/../b.pdf"):
        with pytest.raises(ValueError):
            _validate_storage_key(bad)

    old_val = os.environ.get("ALLOW_LOCAL_AI_ENDPOINTS")
    try:
        os.environ["ALLOW_LOCAL_AI_ENDPOINTS"] = "true"
        with pytest.raises(ProviderError):
            validate_base_url("http://169.254.169.254/latest/meta-data/", "test_prov")
    finally:
        if old_val is None:
            os.environ.pop("ALLOW_LOCAL_AI_ENDPOINTS", None)
        else:
            os.environ["ALLOW_LOCAL_AI_ENDPOINTS"] = old_val

    merged = merge_extra_headers({"Accept": "application/json"}, {"X-Good": "ok", "X-Bad": "val\r\nInjected: 1"})
    assert merged.get("X-Good") == "ok"
    assert "X-Bad" not in merged


def test_round2_certificate_renderer_rejects_css_injection(app_ctx):
    """Malicious accent_color in CertificateTemplate must fall back to safe theme hex."""
    from types import SimpleNamespace
    from app.services.certificate_renderer import render_certificate_html

    evil_tpl = SimpleNamespace(
        issuer_name="NexLab",
        layout_style="executive_parchment",
        accent_color="red; } body { background: url(https://evil.test/x); } /*",
        signatory_name="Dean",
        signatory_title="Director",
    )
    html = render_certificate_html(
        recipient_name="Alice",
        course_title="Algorithms",
        cert_code="NEX-SAFE-1",
        issued_date_str="01 January 2026",
        subtitle_line="completed",
        scope_meta="10 exercises",
        template=evil_tpl,
    )
    assert "evil.test" not in html


def test_round2_compute_quota_uses_real_session_model(app_ctx):
    """check_compute_quota must import app.models.session.LabSession without silent ImportError."""
    from app.institution.quota import check_compute_quota

    inst = Institution(id=str(uuid.uuid4()), name="Quota Inst", code="R2Q", plan="starter", is_active=True)
    db.session.add(inst)
    db.session.commit()
    res = check_compute_quota(inst.id)
    assert "allowed" in res
    assert "usage" in res
