"""
Wave 1 Worker B test suite:
- CertificateTemplate, IssuedCertificate, UserSubscription, UserPlanRequest,
  QuestDefinition, BadgeDefinition models + idempotent seed helpers
- Admin certificates CRUD, revoke/reissue, templates CRUD, public verification
- Direct individual user billing requests, approval/rejection, subscription override
- Content library pagination, daily schedule, study plans/sections, quests, badges, contests CRUD
- User-360 enriched payload + XP adjust, badge grant/revoke, moderation controls
- Idempotent certificate persistence on platform_user & practice certificate endpoints
"""
import os
import uuid
from datetime import datetime, timedelta

import bcrypt
import pytest
from flask import Flask
from flask_jwt_extended import create_access_token

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.extensions import db, jwt, limiter
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AuditLog
from app.models.ai_usage import AIUsageLog
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import (
    Problem,
    PracticeTestCase,
    PracticeSubmission,
    StudyPlan,
    StudyPlanSection,
    StudyPlanProgress,
    StudentXP,
    StudentBadge,
)
from app.models.practice_extras import PlaygroundSession, CodingContest
from app.models.grading import Grade
from app.models.exam import Exam, ExamAttempt
from app.models.experiment import Experiment
from app.models.help import SupportTicket, SupportTicketReply
from app.models.certificates import (
    CertificateTemplate,
    IssuedCertificate,
    UserSubscription,
    UserPlanRequest,
    QuestDefinition,
    BadgeDefinition,
    seed_default_certificate_template,
    seed_default_quests_and_badges,
)
from app.admin.certificates import admin_certs_bp, public_certs_bp
from app.admin.content import admin_content_bp
from app.admin.users import admin_users_bp
from app.platform_user.routes import platform_user_bp
from app.practice.routes import practice_bp, _generate_plan_certificate


def _make_pw_hash(pw="secret123!"):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def _token(app, user):
    with app.app_context():
        return create_access_token(
            identity=user.id,
            additional_claims={
                "role": user.role,
                "institution_id": user.institution_id,
                "email": user.email,
            },
        )


def _auth_hdr(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def app():
    application = Flask(__name__)
    application.config["TESTING"] = True
    application.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    application.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    application.config["SECRET_KEY"] = "test-secret-worker-b"
    application.config["JWT_SECRET_KEY"] = "test-jwt-secret-worker-b-32-bytes-ok"
    application.config["RATELIMIT_ENABLED"] = False

    db.init_app(application)
    jwt.init_app(application)
    limiter.enabled = False
    limiter.init_app(application)

    application.register_blueprint(admin_certs_bp)
    application.register_blueprint(public_certs_bp)
    application.register_blueprint(admin_content_bp, url_prefix="/api/admin")
    application.register_blueprint(admin_users_bp, url_prefix="/api/admin")
    application.register_blueprint(platform_user_bp, url_prefix="/api/platform-user")
    application.register_blueprint(practice_bp, url_prefix="/api/practice")

    with application.app_context():
        db.create_all()
        seed_default_certificate_template()
        seed_default_quests_and_badges()

        inst = Institution(id=str(uuid.uuid4()), name="Test College", code="TC01", is_active=True)
        db.session.add(inst)

        admin = User(
            id=str(uuid.uuid4()),
            email="admin@nexlab.dev",
            password_hash=_make_pw_hash(),
            full_name="Platform Admin",
            role="platform_admin",
            institution_id=None,
            is_active=True,
            status="active",
        )
        direct_user = User(
            id=str(uuid.uuid4()),
            email="learner@example.com",
            password_hash=_make_pw_hash(),
            full_name="Direct Learner",
            role="platform_user",
            institution_id=None,
            is_active=True,
            status="active",
        )
        student = User(
            id=str(uuid.uuid4()),
            email="student@tc01.edu",
            password_hash=_make_pw_hash(),
            full_name="Inst Student",
            role="student",
            institution_id=inst.id,
            is_active=True,
            status="active",
        )
        db.session.add_all([admin, direct_user, student])
        db.session.commit()

        application._test_ids = {
            "inst_id": inst.id,
            "admin_id": admin.id,
            "direct_id": direct_user.id,
            "student_id": student.id,
        }

    yield application

    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def tokens(app):
    with app.app_context():
        admin = User.query.get(app._test_ids["admin_id"])
        direct = User.query.get(app._test_ids["direct_id"])
        student = User.query.get(app._test_ids["student_id"])
        return {
            "admin": _token(app, admin),
            "direct": _token(app, direct),
            "student": _token(app, student),
        }


# ── 1. Seeds & Templates ─────────────────────────────────────────────────────

def test_seed_helpers_idempotent(app):
    with app.app_context():
        seed_default_certificate_template()
        seed_default_quests_and_badges()
        assert CertificateTemplate.query.filter_by(slug="nexlab-default").count() == 1
        assert QuestDefinition.query.count() >= 3
        assert BadgeDefinition.query.count() >= 9


def test_certificate_template_crud(client, tokens):
    hdr = _auth_hdr(tokens["admin"])
    res = client.get("/api/admin/certificate-templates", headers=hdr)
    assert res.status_code == 200
    assert len(res.get_json()["templates"]) >= 1

    create_res = client.post(
        "/api/admin/certificate-templates",
        headers=hdr,
        json={
            "name": "Honors Template",
            "slug": "honors-tpl",
            "accent_color": "#7c3aed",
            "signatory_name": "Dr. Rao",
            "signatory_title": "Dean",
            "issuer_name": "NexLab Honors",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201
    tpl_id = create_res.get_json()["template"]["id"]

    patch_res = client.patch(
        f"/api/admin/certificate-templates/{tpl_id}",
        headers=hdr,
        json={"name": "Honors Gold Template", "is_active": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["template"]["name"] == "Honors Gold Template"
    assert patch_res.get_json()["template"]["is_active"] is False

    del_res = client.delete(f"/api/admin/certificate-templates/{tpl_id}", headers=hdr)
    assert del_res.status_code == 200
    assert del_res.get_json()["deleted"] is True


# ── 2. Certificates CRUD & Public Verification ───────────────────────────────

def test_certificates_issue_verify_revoke_reissue(app, client, tokens):
    hdr = _auth_hdr(tokens["admin"])
    direct_id = app._test_ids["direct_id"]
    student_id = app._test_ids["student_id"]

    # RBAC check
    assert client.get("/api/admin/certificates", headers=_auth_hdr(tokens["direct"])).status_code == 403

    # Manual issue to direct user
    issue_res = client.post(
        "/api/admin/certificates",
        headers=hdr,
        json={
            "user_id": direct_id,
            "course_title": "Python Foundations",
            "course_slug": "python-foundations",
            "track_type": "manual",
            "metadata": {"score": 98},
        },
    )
    assert issue_res.status_code == 201
    cert = issue_res.get_json()["certificate"]
    cert_id = cert["id"]
    code = cert["certificate_code"]
    assert cert["status"] == "active"

    # Also issue to institution student
    client.post(
        "/api/admin/certificates",
        headers=hdr,
        json={
            "user_id": student_id,
            "course_title": "DSA Bootcamp",
            "track_type": "course",
        },
    )

    # Filter direct_only=true
    list_res = client.get("/api/admin/certificates?direct_only=true&search=Python", headers=hdr)
    assert list_res.status_code == 200
    body = list_res.get_json()
    assert body["total"] == 1
    assert body["certificates"][0]["certificate_code"] == code

    # Public verify (unauthenticated)
    ver = client.get(f"/api/certificates/verify/{code}")
    assert ver.status_code == 200
    vdata = ver.get_json()
    assert vdata["valid"] is True
    assert vdata["status"] == "active"
    assert vdata["recipient_name"] == "Direct Learner"
    assert vdata["issuer_name"] == "NexLab"

    # Revoke requires reason
    assert client.post(f"/api/admin/certificates/{cert_id}/revoke", headers=hdr, json={}).status_code == 400
    rev = client.post(
        f"/api/admin/certificates/{cert_id}/revoke",
        headers=hdr,
        json={"reason": "Issued in error"},
    )
    assert rev.status_code == 200
    assert rev.get_json()["certificate"]["status"] == "revoked"

    ver_rev = client.get(f"/api/certificates/verify/{code}")
    assert ver_rev.status_code == 200
    assert ver_rev.get_json()["valid"] is False
    assert ver_rev.get_json()["status"] == "revoked"

    # Reissue requires a non-empty reason
    reissue_empty = client.post(f"/api/admin/certificates/{cert_id}/reissue", headers=hdr, json={})
    assert reissue_empty.status_code == 400
    # Reissue with reason generates new code and reactivates
    reissue = client.post(
        f"/api/admin/certificates/{cert_id}/reissue",
        headers=hdr,
        json={"reason": "Student appeal approved"},
    )
    assert reissue.status_code == 200
    new_cert = reissue.get_json()["certificate"]
    assert new_cert["status"] == "active"
    assert new_cert["certificate_code"] != code

    # Missing code verify
    assert client.get("/api/certificates/verify/NEX-DOES-NOT-EXIST").status_code == 404


# ── 3. Direct Individual User Billing & Subscription Queue ───────────────────

def test_individual_billing_upgrade_approve_reject_override(app, client, tokens):
    user_hdr = _auth_hdr(tokens["direct"])
    admin_hdr = _auth_hdr(tokens["admin"])
    direct_id = app._test_ids["direct_id"]

    # Initial billing snapshot
    inv0 = client.get("/api/platform-user/billing/invoices", headers=user_hdr)
    assert inv0.status_code == 200
    assert inv0.get_json()["plan"] == "individual_free"
    assert len(inv0.get_json()["available_plans"]) >= 2

    # User submits upgrade request
    up = client.post(
        "/api/platform-user/billing/upgrade-request",
        headers=user_hdr,
        json={"billing_cycle": "yearly", "requested_plan": "individual_pro", "notes": "Need AI tutor"},
    )
    assert up.status_code == 201
    req_id = up.get_json()["request_id"]
    assert up.get_json()["status"] == "requested"

    # Duplicate pending returns already_requested
    dup = client.post("/api/platform-user/billing/upgrade-request", headers=user_hdr, json={"billing_cycle": "monthly"})
    assert dup.status_code == 200
    assert dup.get_json()["status"] == "already_requested"

    # Admin lists queue
    q_res = client.get("/api/admin/billing/individual-requests?status=pending", headers=admin_hdr)
    assert q_res.status_code == 200
    assert q_res.get_json()["total"] == 1

    # Admin approves request
    app_res = client.post(
        f"/api/admin/billing/individual-requests/{req_id}/approve",
        headers=admin_hdr,
        json={"admin_note": "UPI verified", "amount_inr": 4999},
    )
    assert app_res.status_code == 200
    assert app_res.get_json()["request"]["status"] == "approved"
    assert app_res.get_json()["subscription"]["plan_key"] == "individual_pro"
    assert app_res.get_json()["subscription"]["billing_cycle"] == "yearly"

    # User sees live upgraded plan
    inv1 = client.get("/api/platform-user/billing/invoices", headers=user_hdr)
    assert inv1.status_code == 200
    assert inv1.get_json()["plan"] == "individual_pro"
    assert inv1.get_json()["has_pending_upgrade"] is False

    # Reject flow (create another request first)
    up2 = client.post(
        "/api/platform-user/billing/upgrade-request",
        headers=user_hdr,
        json={"billing_cycle": "monthly", "requested_plan": "individual_ultra"},
    )
    assert up2.status_code == 201
    req2_id = up2.get_json()["request_id"]
    assert client.post(f"/api/admin/billing/individual-requests/{req2_id}/reject", headers=admin_hdr, json={}).status_code == 400
    rej = client.post(
        f"/api/admin/billing/individual-requests/{req2_id}/reject",
        headers=admin_hdr,
        json={"admin_note": "Payment not received"},
    )
    assert rej.status_code == 200
    assert rej.get_json()["request"]["status"] == "rejected"

    # Direct admin override
    ovr = client.patch(
        f"/api/admin/users/{direct_id}/subscription",
        headers=admin_hdr,
        json={"plan_key": "individual_pro", "status": "trialing", "custom_ai_daily_calls": 250},
    )
    assert ovr.status_code == 200
    assert ovr.get_json()["subscription"]["custom_ai_daily_calls"] == 250
    assert ovr.get_json()["subscription"]["status"] == "trialing"


# ── 4. Content Library CRUD (Daily, Study Plans, Quests, Badges, Contests) ───

def test_content_library_crud(client, tokens):
    hdr = _auth_hdr(tokens["admin"])

    # Paginated courses + free_preview_count safe update
    c_res = client.post(
        "/api/admin/content/courses",
        headers=hdr,
        json={"title": "Intro Python", "slug": "intro-py-b", "difficulty": "beginner"},
    )
    assert c_res.status_code == 201
    cid = c_res.get_json()["course"]["id"]
    assert client.patch(f"/api/admin/content/courses/{cid}", headers=hdr, json={"free_preview_count": 3}).status_code == 200
    clist = client.get("/api/admin/content/courses?page=1&per_page=10", headers=hdr)
    assert clist.status_code == 200
    assert "total" in clist.get_json() and "pages" in clist.get_json()

    # Problem with daily schedule
    p_res = client.post(
        "/api/admin/content/problems",
        headers=hdr,
        json={
            "title": "Sum Two",
            "slug": "sum-two-b",
            "difficulty": "Easy",
            "nexlab_topic": "Array",
            "description": "Add two numbers",
            "is_daily": True,
            "daily_date": "2026-12-25",
            "is_active": True,
            "test_cases": [{"input_data": "1 2", "expected": "3", "is_sample": True}],
        },
    )
    assert p_res.status_code == 201
    pid = p_res.get_json()["problem"]["id"]
    assert p_res.get_json()["problem"]["is_daily"] is True

    ds_list = client.get("/api/admin/content/daily-schedule?start=2026-12-01&end=2026-12-31", headers=hdr)
    assert ds_list.status_code == 200
    assert any(item["slug"] == "sum-two-b" for item in ds_list.get_json()["schedule"])

    ds_assign = client.post(
        "/api/admin/content/daily-schedule",
        headers=hdr,
        json={"date": "2026-12-26", "problem_id": pid},
    )
    assert ds_assign.status_code == 200
    assert ds_assign.get_json()["assignment"]["date"] == "2026-12-26"

    # Study Plan & Section CRUD
    sp = client.post(
        "/api/admin/content/study-plans",
        headers=hdr,
        json={"slug": "neet-10", "title": "Neet 10", "difficulty_mix": "Easy-Medium"},
    )
    assert sp.status_code == 201
    sp_id = sp.get_json()["study_plan"]["id"]
    assert client.patch(f"/api/admin/content/study-plans/{sp_id}", headers=hdr, json={"title": "Neet 10 Updated"}).status_code == 200
    sec = client.post(
        f"/api/admin/content/study-plans/{sp_id}/sections",
        headers=hdr,
        json={"title": "Arrays", "problem_ids": ["sum-two-b"]},
    )
    assert sec.status_code == 201
    sec_id = sec.get_json()["section"]["id"]
    assert client.get("/api/admin/content/study-plans", headers=hdr).status_code == 200
    assert client.delete(f"/api/admin/content/study-plans/{sp_id}/sections/{sec_id}", headers=hdr).status_code == 200
    assert client.delete(f"/api/admin/content/study-plans/{sp_id}", headers=hdr).status_code == 200

    # Quest CRUD
    q = client.post(
        "/api/admin/content/quests",
        headers=hdr,
        json={"slug": "weekend-3", "title": "Weekend 3", "quest_type": "weekly", "target_count": 3, "xp_reward": 75},
    )
    assert q.status_code == 201
    qid = q.get_json()["quest"]["id"]
    assert client.get("/api/admin/content/quests", headers=hdr).status_code == 200
    assert client.patch(f"/api/admin/content/quests/{qid}", headers=hdr, json={"xp_reward": 90}).status_code == 200
    assert client.delete(f"/api/admin/content/quests/{qid}", headers=hdr).status_code == 200

    # Badge CRUD
    b = client.post(
        "/api/admin/content/badges",
        headers=hdr,
        json={"slug": "bug-hunter", "name": "Bug Hunter", "category": "special", "criteria": {"bugs": 5}},
    )
    assert b.status_code == 201
    bid = b.get_json()["badge"]["id"]
    assert client.get("/api/admin/content/badges", headers=hdr).status_code == 200
    assert client.patch(f"/api/admin/content/badges/{bid}", headers=hdr, json={"name": "Master Bug Hunter"}).status_code == 200
    assert client.delete(f"/api/admin/content/badges/{bid}", headers=hdr).status_code == 200

    # Contest CRUD
    now = datetime.utcnow()
    ct = client.post(
        "/api/admin/content/contests",
        headers=hdr,
        json={
            "title": "Winter Weekly #1",
            "starts_at": (now + timedelta(days=1)).isoformat() + "Z",
            "ends_at": (now + timedelta(days=1, hours=2)).isoformat() + "Z",
            "problem_ids": ["sum-two-b"],
        },
    )
    assert ct.status_code == 201
    ct_id = ct.get_json()["contest"]["id"]
    assert client.get("/api/admin/content/contests", headers=hdr).status_code == 200
    assert client.patch(f"/api/admin/content/contests/{ct_id}", headers=hdr, json={"title": "Winter Weekly #1 (Rated)"}).status_code == 200
    assert client.delete(f"/api/admin/content/contests/{ct_id}", headers=hdr).status_code == 200


# ── 5. User-360 Enrichment & Learner Controls ────────────────────────────────

def test_user_360_and_learner_controls(app, client, tokens):
    hdr = _auth_hdr(tokens["admin"])
    direct_id = app._test_ids["direct_id"]

    with app.app_context():
        db.session.add(AIUsageLog(
            institution_id=None,
            user_id=direct_id,
            role="platform_user",
            feature="chat",
            model="llama-3.1-8b-instant",
            provider="groq",
            total_tokens=1000,
            estimated_cost_usd=0.0005,
        ))
        pg = PlaygroundSession(
            user_id=direct_id,
            title="Shared Snippet",
            language="python",
            code="print(1)",
            is_shared=True,
            share_slug="sh123456",
        )
        db.session.add(pg)
        db.session.commit()

    # Adjust XP
    xp_res = client.post(
        f"/api/admin/users/{direct_id}/adjust-xp",
        headers=hdr,
        json={"delta": 150, "reason": "Contest winner bonus"},
    )
    assert xp_res.status_code == 200
    assert xp_res.get_json()["new_xp"] == 150

    # Grant & revoke badge
    bg = client.post(
        f"/api/admin/users/{direct_id}/badges",
        headers=hdr,
        json={"badge_id": "first_solve", "action": "grant", "reason": "Manual grant"},
    )
    assert bg.status_code == 200
    assert bg.get_json()["action"] == "granted"

    # Moderation: make profile_public=True then False, unshare playgrounds
    mod = client.patch(
        f"/api/admin/users/{direct_id}/moderation",
        headers=hdr,
        json={"profile_public": True, "unshare_playgrounds": True},
    )
    assert mod.status_code == 200
    assert mod.get_json()["profile_public"] is True
    assert mod.get_json()["unshared_playgrounds"] == 1

    # User-360 enriched response
    u360 = client.get(f"/api/admin/users/{direct_id}", headers=hdr)
    assert u360.status_code == 200
    data = u360.get_json()
    assert data["subscription"]["plan_key"] == "individual_pro"
    assert data["learner_progress"]["total_xp"] == 150
    assert data["learner_progress"]["profile_public"] is True
    assert data["learner_progress"]["shared_playgrounds_count"] == 0
    assert data["ai_usage_summary"]["calls"] == 1
    assert data["ai_usage_summary"]["tokens"] == 1000
    assert data["certificates_count"] >= 1

    # Revoke badge
    br = client.post(
        f"/api/admin/users/{direct_id}/badges",
        headers=hdr,
        json={"badge_id": "first_solve", "action": "revoke", "reason": "Cleanup"},
    )
    assert br.status_code == 200
    assert br.get_json()["action"] == "revoked"


# ── 6. Idempotent Study Plan Certificate Persistence ─────────────────────────

def test_plan_certificate_persists_issued_certificate(app):
    with app.app_context():
        direct_id = app._test_ids["direct_id"]
        plan = StudyPlan(slug="cert-plan-1", title="Cert Plan 1", difficulty_mix="Easy")
        db.session.add(plan)
        db.session.commit()

        from unittest.mock import patch
        with patch("app.services.pdf_service._render_pdf", return_value=b"%PDF-1.4 mock"):
            path1 = _generate_plan_certificate(direct_id, plan)
            path2 = _generate_plan_certificate(direct_id, plan)
            db.session.commit()

        assert path1 == path2
        certs = IssuedCertificate.query.filter_by(
            user_id=direct_id, course_slug="cert-plan-1", track_type="study_plan"
        ).all()
        assert len(certs) == 1
        assert certs[0].status == "active"
