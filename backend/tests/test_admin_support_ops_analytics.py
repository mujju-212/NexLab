"""
Wave 1 Worker C test suite:
- P0 Dashboard PlatformUserChangeRequest fix & safe recent_institutions ordering
- Upgraded /api/admin/health (DB, Redis, LiveKit booleans without secret leak, 4 AI providers)
- Unified Support Desk (nullable institution_id, requester_role, SLA, agents, canned replies, /api/support portal)
- PlatformAnnouncement targeting, scheduling, draft & retry
- Governance: Audit CSV N+1 fix (joinedload), jobs run/toggle, integrity escalations, GDPR erasure, expanded features
- Daily metrics enrichment (ai_tokens, ai_cost_usd, ai_failed_calls, exec_errors, proctor_events, plagiarism_flags, mau)
- Executive Analytics & Ops: AI pricing, agent runs, top AI users, institution benchmarking, unit economics, live sessions force-end
"""
import io
import csv
import os
import uuid
from datetime import datetime, timedelta

import bcrypt
import pytest
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token
from sqlalchemy import event

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.extensions import db, limiter
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AuditLog, AcademicYear, Batch, Section, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession
from app.models.platform_admin import PlatformUserChangeRequest
from app.models.help import SupportTicket, SupportTicketReply, SupportCannedReply
from app.models.platform_ops import PlatformAnnouncement, AIModelPricing, seed_default_ai_pricing
from app.models.ai_usage import AIUsageLog, AIAgentRun
from app.models.proctor_event import ProctorEvent
from app.models.feedback import PlagiarismFlag, Notification
from app.models.exam import Exam, ExamAttempt
from app.models.submission import CodeAttempt
from app.models.practice import PracticeSubmission
from app.models.platform_content import PlatformProgress

from app.admin.routes import admin_bp, support_portal_bp
from app.admin.governance import admin_governance_bp
from app.admin.growth import admin_growth_bp
from app.admin.metrics import compute_platform_daily


@pytest.fixture(scope="module")
def app():
    flask_app = Flask(__name__)
    flask_app.config["TESTING"] = True
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    flask_app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    flask_app.config["SECRET_KEY"] = "test-secret-worker-c"
    flask_app.config["JWT_SECRET_KEY"] = "test-jwt-secret-worker-c"
    flask_app.config["RATELIMIT_ENABLED"] = False
    flask_app.config["GROQ_API_KEY"] = "super-secret-groq-key-should-never-leak"
    flask_app.config["LIVEKIT_URL"] = "wss://livekit.example.com"
    flask_app.config["LIVEKIT_API_KEY"] = "lk-key-secret"
    flask_app.config["LIVEKIT_API_SECRET"] = "lk-secret-value"

    db.init_app(flask_app)
    JWTManager(flask_app)
    limiter.enabled = False
    limiter.init_app(flask_app)

    flask_app.register_blueprint(admin_bp, url_prefix="/api/admin")
    flask_app.register_blueprint(admin_governance_bp, url_prefix="/api/admin")
    flask_app.register_blueprint(admin_growth_bp, url_prefix="/api/admin")
    flask_app.register_blueprint(support_portal_bp)

    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture(scope="module")
def seeded(app):
    pw = bcrypt.hashpw(b"Pass1234!", bcrypt.gensalt()).decode()
    with app.app_context():
        inst_a = Institution(name="Alpha University", code="ALPHA", plan="pro", is_active=True, contact_email="a@alpha.edu")
        inst_b = Institution(name="Beta College", code="BETA", plan="free", is_active=True, contact_email="b@beta.edu")
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        admin = User(email="superadmin@nexlab.dev", password_hash=pw, full_name="Super Admin", role="platform_admin", is_active=True)
        inst_admin = User(email="admin@alpha.edu", password_hash=pw, full_name="Alpha Admin", role="institution_admin", institution_id=inst_a.id, is_active=True)
        instructor = User(email="prof@alpha.edu", password_hash=pw, full_name="Prof Alpha", role="instructor", institution_id=inst_a.id, is_active=True)
        student = User(email="stud@alpha.edu", password_hash=pw, full_name="Student Alpha", role="student", institution_id=inst_a.id, is_active=True)
        student_b = User(email="studb@beta.edu", password_hash=pw, full_name="Student Beta", role="student", institution_id=inst_b.id, is_active=True)
        direct_user = User(email="solo@gmail.com", password_hash=pw, full_name="Solo Learner", role="platform_user", institution_id=None, is_active=True)
        db.session.add_all([admin, inst_admin, instructor, student, student_b, direct_user])
        db.session.flush()

        # Pending PlatformUserChangeRequest for P0 dashboard test
        req = PlatformUserChangeRequest(
            user_id=student.id,
            requested_by=admin.id,
            from_role="student",
            from_institution_id=inst_a.id,
            to_role="instructor",
            to_institution_id=inst_a.id,
            reason="Promotion to teaching assistant for spring semester lab courses.",
            status="pending",
        )
        db.session.add(req)

        # Subject & Experiment & Live Session
        subj = Subject(institution_id=inst_a.id, name="Data Structures", code="CS101")
        db.session.add(subj)
        db.session.flush()
        exp = Experiment(institution_id=inst_a.id, subject_id=subj.id, instructor_id=instructor.id, exp_number=1, title="Linked Lists")
        db.session.add(exp)
        db.session.flush()

        ay = AcademicYear(institution_id=inst_a.id, year_label="2026-2027", is_active=True)
        db.session.add(ay)
        db.session.flush()
        batch = Batch(institution_id=inst_a.id, year_id=ay.id, name="CSE 2nd Year")
        db.session.add(batch)
        db.session.flush()
        section = Section(institution_id=inst_a.id, batch_id=batch.id, name="A")
        db.session.add(section)
        db.session.flush()
        sec_subj = SectionSubject(
            institution_id=inst_a.id,
            section_id=section.id,
            subject_id=subj.id,
            instructor_id=instructor.id,
        )
        db.session.add(sec_subj)
        db.session.flush()

        now = datetime.utcnow()
        live_sess = LabSession(
            institution_id=inst_a.id,
            section_subject_id=sec_subj.id,
            experiment_id=exp.id,
            title="Live DS Lab",
            status="active",
            duration_minutes=60,
            scheduled_at=now,
            started_at=now,
        )
        db.session.add(live_sess)
        db.session.flush()

        # AI usage logs (institution + direct user)
        db.session.add_all([
            AIUsageLog(institution_id=inst_a.id, user_id=student.id, role="student", feature="hint",
                       model="llama-3.3-70b-versatile", provider="groq", prompt_tokens=1000, completion_tokens=500,
                       total_tokens=1500, estimated_cost_usd=0.002, success=True, created_at=now),
            AIUsageLog(institution_id=inst_a.id, user_id=student.id, role="student", feature="chat",
                       model="llama-3.3-70b-versatile", provider="groq", prompt_tokens=200, completion_tokens=0,
                       total_tokens=200, estimated_cost_usd=0.0002, success=False, created_at=now),
            AIUsageLog(institution_id=None, user_id=direct_user.id, role="platform_user", feature="code_assist",
                       model="deepseek-v4", provider="deepseek", prompt_tokens=2000, completion_tokens=1000,
                       total_tokens=3000, estimated_cost_usd=0.0006, success=True, created_at=now),
        ])

        # AI Agent Run
        db.session.add(AIAgentRun(
            institution_id=inst_a.id, user_id=instructor.id,
            prompt="Generate rubric for linked lists lab",
            tool_calls='[{"tool": "fetch_exp"}]',
            result="Rubric generated.",
            total_tokens=850, status="completed", created_at=now,
        ))

        # Integrity events
        db.session.add(ProctorEvent(
            institution_id=inst_a.id, session_id=live_sess.id, student_id=student.id,
            event_type="tab_switch", severity="high", recorded_at=now,
        ))
        db.session.add(PlagiarismFlag(
            institution_id=inst_a.id, experiment_id=exp.id, session_id=live_sess.id,
            student_a_id=student.id, student_b_id=student_b.id,
            similarity_pct=92.5, status="pending", detected_at=now,
        ))

        # Audit logs for CSV export
        for i in range(5):
            db.session.add(AuditLog(
                institution_id=inst_a.id, actor_id=admin.id, action=f"test.action.{i}",
                target_type="system", target_id=str(i), detail=f"detail {i}",
                module="Testing", severity="low", created_at=now,
            ))

        db.session.commit()
        return {
            "inst_a_id": inst_a.id,
            "inst_b_id": inst_b.id,
            "admin_id": admin.id,
            "inst_admin_id": inst_admin.id,
            "instructor_id": instructor.id,
            "student_id": student.id,
            "student_b_id": student_b.id,
            "direct_user_id": direct_user.id,
            "live_sess_id": live_sess.id,
        }


def _auth_header(app, user_id, role, institution_id=None):
    with app.app_context():
        token = create_access_token(
            identity=user_id,
            additional_claims={"role": role, "institution_id": institution_id},
        )
    return {"Authorization": f"Bearer {token}"}


def test_dashboard_user_change_requests_p0_fix(app, seeded):
    client = app.test_client()
    hdr = _auth_header(app, seeded["admin_id"], "platform_admin")
    resp = client.get("/api/admin/dashboard", headers=hdr)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["pending_approvals"]["user_change_requests"] == 1
    assert data["pending_approvals"]["total"] >= 1
    assert len(data["recent_institutions"]) == 2


def test_health_endpoint_no_secret_leak(app, seeded):
    client = app.test_client()
    hdr = _auth_header(app, seeded["admin_id"], "platform_admin")
    resp = client.get("/api/admin/health", headers=hdr)
    assert resp.status_code == 200
    raw = resp.get_data(as_text=True)
    assert "super-secret-groq-key-should-never-leak" not in raw
    assert "lk-secret-value" not in raw
    h = resp.get_json()["health"]
    assert h["database"] == "online"
    assert h["livekit"]["configured"] is True
    assert set(h["ai_providers"].keys()) == {"groq", "deepseek", "openrouter", "gemini"}
    assert h["ai_providers"]["groq"]["configured"] is True


def test_unified_support_desk_and_portal(app, seeded):
    client = app.test_client()
    direct_hdr = _auth_header(app, seeded["direct_user_id"], "platform_user")
    inst_hdr = _auth_header(app, seeded["instructor_id"], "instructor", seeded["inst_a_id"])
    admin_hdr = _auth_header(app, seeded["admin_id"], "platform_admin")

    # Direct user creates ticket (institution_id is NULL)
    r1 = client.post("/api/support/tickets", headers=direct_hdr, json={
        "subject": "Cannot run Python snippet",
        "message": "Playground timed out.",
        "priority": "urgent",
        "category": "technical",
    })
    assert r1.status_code == 201
    t1 = r1.get_json()["ticket"]
    assert t1["institution_id"] is None
    assert t1["requester_role"] == "platform_user"
    assert t1["sla_first_response_due"] is not None
    assert t1["sla_status"] == "on_track"

    # Instructor creates ticket
    r2 = client.post("/api/support/tickets", headers=inst_hdr, json={
        "subject": "Viva grading issue",
        "message": "Marks not syncing.",
        "priority": "medium",
    })
    assert r2.status_code == 201
    t2 = r2.get_json()["ticket"]
    assert t2["requester_role"] == "instructor"

    # Admin filters by requester_role=platform_user
    rl = client.get("/api/admin/support/tickets?requester_role=platform_user&page=1&per_page=10", headers=admin_hdr)
    assert rl.status_code == 200
    body = rl.get_json()
    assert body["total"] == 1
    assert body["tickets"][0]["id"] == t1["id"]

    # Admin posts first public reply -> sets first_responded_at
    rr = client.post(f"/api/admin/support/tickets/{t1['id']}/replies", headers=admin_hdr, json={
        "body": "Looking into the playground timeout now.",
        "is_internal": False,
    })
    assert rr.status_code == 201
    assert rr.get_json()["ticket"]["first_responded_at"] is not None

    # Admin PATCH assigns agent and resolves
    ru = client.patch(f"/api/admin/support/tickets/{t1['id']}", headers=admin_hdr, json={
        "assigned_to_user_id": seeded["admin_id"],
        "status": "resolved",
        "resolution_note": "Cleared stale container.",
    })
    assert ru.status_code == 200
    assert ru.get_json()["ticket"]["sla_status"] == "met"

    # Agents list
    ra = client.get("/api/admin/support/agents", headers=admin_hdr)
    assert ra.status_code == 200
    assert any(a["id"] == seeded["admin_id"] for a in ra.get_json()["agents"])

    # Canned replies CRUD
    rc = client.post("/api/admin/support/canned-replies", headers=admin_hdr, json={
        "title": "Timeout Ack", "category": "technical", "body": "We are checking this.", "shortcut": "/timeout",
    })
    assert rc.status_code == 201
    cr_id = rc.get_json()["canned_reply"]["id"]
    assert client.get("/api/admin/support/canned-replies", headers=admin_hdr).status_code == 200
    assert client.patch(f"/api/admin/support/canned-replies/{cr_id}", headers=admin_hdr, json={"title": "Updated Ack"}).status_code == 200
    assert client.delete(f"/api/admin/support/canned-replies/{cr_id}", headers=admin_hdr).status_code == 200


def test_platform_announcements_targeting_and_retry(app, seeded):
    client = app.test_client()
    admin_hdr = _auth_header(app, seeded["admin_id"], "platform_admin")

    prev = client.get("/api/admin/announcements/preview?audience_type=platform_users", headers=admin_hdr)
    assert prev.status_code == 200
    assert prev.get_json()["recipient_count"] == 1

    # Immediate send to platform_users
    rs = client.post("/api/admin/announcements", headers=admin_hdr, json={
        "title": "New Python Track",
        "body": "Try our new Python exercises!",
        "priority": "info",
        "audience_type": "platform_users",
        "expected_recipients": 1,
    })
    assert rs.status_code == 201
    assert rs.get_json()["sent_to"] == 1

    # Create draft & retry
    rd = client.post("/api/admin/announcements", headers=admin_hdr, json={
        "title": "Pro Plan Update",
        "body": "More tokens included.",
        "priority": "warning",
        "audience_type": "plan",
        "target_filter": {"plan": "pro"},
        "status": "draft",
    })
    assert rd.status_code == 201
    ann_id = rd.get_json()["announcement"]["id"]

    r_retry = client.post(f"/api/admin/announcements/{ann_id}/retry", headers=admin_hdr)
    assert r_retry.status_code == 200
    assert r_retry.get_json()["announcement"]["status"] == "sent"
    assert r_retry.get_json()["announcement"]["retry_count"] == 1


def test_governance_audit_csv_no_n_plus_1_and_controls(app, seeded):
    client = app.test_client()
    admin_hdr = _auth_header(app, seeded["admin_id"], "platform_admin")

    # Verify Audit CSV does not lazy-load actor per row
    queries = []
    with app.app_context():
        def _count_sql(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries.append(statement)
        event.listen(db.engine, "before_cursor_execute", _count_sql)
        try:
            resp = client.get("/api/admin/governance/audit-logs/export?days=30", headers=admin_hdr)
        finally:
            event.remove(db.engine, "before_cursor_execute", _count_sql)
    assert resp.status_code == 200
    rows = list(csv.reader(io.StringIO(resp.get_data(as_text=True))))
    assert len(rows) >= 6  # header + 5 logs
    assert len(queries) <= 3  # joinedload prevents per-row SELECTs

    # Jobs endpoints
    assert client.get("/api/admin/jobs", headers=admin_hdr).status_code == 200
    rt = client.post("/api/admin/jobs/platform_metric_snapshots/toggle", headers=admin_hdr, json={"paused": True})
    assert rt.status_code == 200 and rt.get_json()["paused"] is True
    rr = client.post("/api/admin/jobs/nonexistent_demo_job/run", headers=admin_hdr)
    assert rr.status_code == 200 and rr.get_json()["status"] == "recorded"

    # Integrity escalations
    re = client.get("/api/admin/integrity/escalations", headers=admin_hdr)
    assert re.status_code == 200
    esc = re.get_json()
    assert esc["counts"]["proctor_high"] == 1
    assert esc["counts"]["plagiarism_unresolved"] == 1

    # Expanded feature flags
    rf = client.patch("/api/admin/governance/features", headers=admin_hdr, json={"ai_agent_enabled": False, "livekit_enabled": True})
    assert rf.status_code == 200
    assert rf.get_json()["features"]["ai_agent_enabled"] is False
    assert rf.get_json()["features"]["livekit_enabled"] is True

    # GDPR erasure requires confirm=True
    r_bad = client.post(f"/api/admin/users/{seeded['student_b_id']}/gdpr-erase", headers=admin_hdr, json={})
    assert r_bad.status_code == 400
    r_ok = client.post(f"/api/admin/users/{seeded['student_b_id']}/gdpr-erase", headers=admin_hdr, json={"confirm": True})
    assert r_ok.status_code == 200
    assert r_ok.get_json()["erased"] is True
    assert r_ok.get_json()["is_active"] is False


def test_metrics_and_executive_analytics_ops(app, seeded):
    client = app.test_client()
    admin_hdr = _auth_header(app, seeded["admin_id"], "platform_admin")

    with app.app_context():
        m = compute_platform_daily(datetime.utcnow().date())
    assert m["ai_calls"] == 3
    assert m["ai_tokens"] == 4700
    assert m["ai_failed_calls"] == 1
    assert m["proctor_events"] == 1
    assert m["plagiarism_flags"] == 1
    assert m["dau"] >= 2
    assert m["mau"] >= 2

    # AI pricing auto-seed + POST + PATCH
    rp = client.get("/api/admin/ai/pricing", headers=admin_hdr)
    assert rp.status_code == 200
    pricing_list = rp.get_json()["pricing"]
    assert len(pricing_list) >= 5
    rp_new = client.post("/api/admin/ai/pricing", headers=admin_hdr, json={
        "provider": "openai", "model": "gpt-4.1-mini", "prompt_cost_per_1m": 0.4, "completion_cost_per_1m": 1.6,
    })
    assert rp_new.status_code == 201
    pid = rp_new.get_json()["pricing"]["id"]
    rp_upd = client.patch(f"/api/admin/ai/pricing/{pid}", headers=admin_hdr, json={"prompt_cost_per_1m": 0.35})
    assert rp_upd.status_code == 200 and rp_upd.get_json()["pricing"]["prompt_cost_per_1m"] == 0.35

    # Agent runs inspector
    rar = client.get("/api/admin/ai/agent-runs?status=completed", headers=admin_hdr)
    assert rar.status_code == 200
    assert rar.get_json()["total"] == 1

    # Top AI users includes direct platform_user
    rtu = client.get("/api/admin/analytics/ai-usage/users?days=30", headers=admin_hdr)
    assert rtu.status_code == 200
    assert rtu.get_json()["users"][0]["role"] == "platform_user"

    # Institution benchmark
    rb = client.get("/api/admin/analytics/institutions/benchmark", headers=admin_hdr)
    assert rb.status_code == 200
    b_list = rb.get_json()["institutions"]
    assert len(b_list) == 2
    for row in b_list:
        assert 0 <= row["health_score"] <= 100
        assert row["churn_risk"] in ("low", "medium", "high")

    # Unit economics
    rue = client.get("/api/admin/analytics/unit-economics", headers=admin_hdr)
    assert rue.status_code == 200
    ue = rue.get_json()
    assert ue["mrr_inr"] == 4999.0
    assert ue["arr_inr"] == 4999.0 * 12

    # Live sessions monitor & force-end
    rls = client.get("/api/admin/ops/live-sessions", headers=admin_hdr)
    assert rls.status_code == 200
    assert rls.get_json()["count"] == 1
    rfe = client.post(f"/api/admin/ops/live-sessions/{seeded['live_sess_id']}/force-end", headers=admin_hdr, json={"reason": "Safety test"})
    assert rfe.status_code == 200
    assert rfe.get_json()["status"] == "ended"
