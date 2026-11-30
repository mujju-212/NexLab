"""
Phase 5 E2E regression & security tests for the 1 P0 + 9 P1 audit fixes.

Covers:
  P0   — POST /api/ai/viva/evaluate ownership/tenant/status checks, AI failure 503/502, score clamping
  P1#1 — GET /api/admin/institutions/<iid>/analytics (no NameError on _bounded_int)
  P1#2 — GET /api/institution/ai/logs (no NameError on sqlalchemy.case)
  P1#3 — PATCH /api/institution/users/<id> cross-tenant department_id rejection + null clear
  P1#4 — PATCH /api/institution/sections/<id> cross-tenant batch_id rejection + class_teacher_id clear
         + bonus PATCH /api/institution/batches/<id> cross-tenant year_id/department_id rejection
  P1#5 — GET/POST /api/instructor/experiments/<id>/test-cases cross-tenant & unassigned-instructor isolation
  P1#6 — GET /api/instructor/catchups unassigned instructor returns empty (no institution-wide fallback)
  P1#7 — Covered in test_p4_auth_and_security.py (setup 409 when enabled; toggle disable 400/401/200)
  P1#8 — _instructor_snapshot scopes PlagiarismFlag count by institution_id
  P1#9 — guarded_ai_call enforces daily token quota for platform_user (institution_id=None)
"""
from datetime import datetime, timedelta
from unittest.mock import patch
import uuid
import bcrypt
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment, TestCase
from app.models.session import LabSession
from app.models.grading import VivaSession, VivaAnswer
from app.models.feedback import PlagiarismFlag
from app.models.ai_usage import AIUsageLog
from app.auth.utils import build_jwt_claims
from app.ai.gate import guarded_ai_call, AIQuotaExceeded
from app.ai.learner_context import _instructor_snapshot


@pytest.fixture(scope="module")
def app_ctx():
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture(scope="module")
def p5_env(app_ctx):
    tag = f"p5_{uuid.uuid4().hex[:8]}"
    pw = "P5TestPass!2026"
    pw_hash = bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    inst_a = Institution(name=f"P5 Inst A {tag}", code=f"P5A{tag[:5]}")
    inst_b = Institution(name=f"P5 Inst B {tag}", code=f"P5B{tag[:5]}")
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    platform_admin = User(
        institution_id=None, email=f"padmin-{tag}@example.test",
        full_name="P5 Platform Admin", role="platform_admin", is_active=True,
    )
    platform_admin.password_hash = pw_hash

    platform_user = User(
        institution_id=None, email=f"puser-{tag}@example.test",
        full_name="P5 Platform User", role="platform_user", is_active=True,
    )
    platform_user.password_hash = pw_hash

    admin_a = User(
        institution_id=inst_a.id, email=f"admin-a-{tag}@example.test",
        full_name="P5 Admin A", role="institution_admin", is_active=True,
    )
    admin_a.password_hash = pw_hash

    admin_b = User(
        institution_id=inst_b.id, email=f"admin-b-{tag}@example.test",
        full_name="P5 Admin B", role="institution_admin", is_active=True,
    )
    admin_b.password_hash = pw_hash

    instr_a = User(
        institution_id=inst_a.id, email=f"instr-a-{tag}@example.test",
        full_name="P5 Instructor A", role="instructor", is_active=True,
    )
    instr_a.password_hash = pw_hash

    instr_a_unassigned = User(
        institution_id=inst_a.id, email=f"instr-a2-{tag}@example.test",
        full_name="P5 Unassigned Instructor A", role="instructor", is_active=True,
    )
    instr_a_unassigned.password_hash = pw_hash

    instr_b = User(
        institution_id=inst_b.id, email=f"instr-b-{tag}@example.test",
        full_name="P5 Instructor B", role="instructor", is_active=True,
    )
    instr_b.password_hash = pw_hash

    student_a = User(
        institution_id=inst_a.id, email=f"stu-a-{tag}@example.test",
        full_name="P5 Student A", role="student", is_active=True,
    )
    student_a.password_hash = pw_hash

    student_a2 = User(
        institution_id=inst_a.id, email=f"stu-a2-{tag}@example.test",
        full_name="P5 Student A2", role="student", is_active=True,
    )
    student_a2.password_hash = pw_hash

    student_b = User(
        institution_id=inst_b.id, email=f"stu-b-{tag}@example.test",
        full_name="P5 Student B", role="student", is_active=True,
    )
    student_b.password_hash = pw_hash

    db.session.add_all([
        platform_admin, platform_user, admin_a, admin_b,
        instr_a, instr_a_unassigned, instr_b, student_a, student_a2, student_b,
    ])
    db.session.flush()

    dept_a = Department(institution_id=inst_a.id, name="P5 Dept A", code="P5DA")
    dept_b = Department(institution_id=inst_b.id, name="P5 Dept B", code="P5DB")
    year_a = AcademicYear(institution_id=inst_a.id, year_label="2026-27", is_active=True)
    year_b = AcademicYear(institution_id=inst_b.id, year_label="2026-27", is_active=True)
    db.session.add_all([dept_a, dept_b, year_a, year_b])
    db.session.flush()

    batch_a = Batch(institution_id=inst_a.id, year_id=year_a.id, department_id=dept_a.id, name="BTech A")
    batch_b = Batch(institution_id=inst_b.id, year_id=year_b.id, department_id=dept_b.id, name="BTech B")
    db.session.add_all([batch_a, batch_b])
    db.session.flush()

    sec_a = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="Sec A", class_teacher_id=instr_a.id)
    sec_b = Section(institution_id=inst_b.id, batch_id=batch_b.id, name="Sec B")
    db.session.add_all([sec_a, sec_b])
    db.session.flush()

    subj_a = Subject(institution_id=inst_a.id, name="P5 Algorithms", code=f"ALG-{tag[:4]}")
    db.session.add(subj_a)
    db.session.flush()

    ss_a = SectionSubject(
        institution_id=inst_a.id, section_id=sec_a.id, subject_id=subj_a.id, instructor_id=instr_a.id
    )
    db.session.add(ss_a)
    db.session.flush()

    exp_a = Experiment(
        institution_id=inst_a.id,
        subject_id=subj_a.id,
        instructor_id=instr_a.id,
        exp_number=1,
        title="P5 Hidden TC Exp",
        problem_statement="Add two integers.",
    )
    db.session.add(exp_a)
    db.session.flush()

    tc_a = TestCase(
        experiment_id=exp_a.id,
        input_data="2 3",
        expected_output="5",
        is_hidden=True,
        description="Secret hidden case",
    )
    db.session.add(tc_a)

    lab_session_a = LabSession(
        institution_id=inst_a.id,
        section_subject_id=ss_a.id,
        experiment_id=exp_a.id,
        scheduled_at=datetime.utcnow() - timedelta(hours=2),
        duration_minutes=60,
        status="ended",
        catchup_enabled=True,
        catchup_deadline=datetime.utcnow() + timedelta(days=2),
        started_at=datetime.utcnow() - timedelta(hours=2),
        ended_at=datetime.utcnow() - timedelta(hours=1),
    )
    db.session.add(lab_session_a)
    db.session.flush()

    viva_active = VivaSession(
        student_id=student_a.id,
        experiment_id=exp_a.id,
        status="active",
        questions=[{"index": 0, "question": "Explain time complexity."}],
    )
    viva_completed = VivaSession(
        student_id=student_a.id,
        experiment_id=exp_a.id,
        status="completed",
        questions=[{"index": 0, "question": "Explain space complexity."}],
    )
    db.session.add_all([viva_active, viva_completed])

    flag_b = PlagiarismFlag(
        institution_id=inst_b.id,
        session_id=lab_session_a.id,
        experiment_id=exp_a.id,
        student_a_id=student_b.id,
        student_b_id=student_b.id,
        similarity_pct=95.0,
    )
    db.session.add(flag_b)

    ai_log_a = AIUsageLog(
        institution_id=inst_a.id,
        user_id=student_a.id,
        role="student",
        feature="hint",
        model="llama-3.1-8b-instant",
        provider="groq",
        prompt_tokens=100,
        completion_tokens=50,
        total_tokens=150,
        success=True,
    )
    db.session.add(ai_log_a)
    db.session.commit()

    def _hdr(u):
        return {"Authorization": f"Bearer {create_access_token(identity=u.id, additional_claims=build_jwt_claims(u))}"}

    env = {
        "inst_a_id": inst_a.id,
        "inst_b_id": inst_b.id,
        "dept_a_id": dept_a.id,
        "dept_b_id": dept_b.id,
        "year_a_id": year_a.id,
        "year_b_id": year_b.id,
        "batch_a_id": batch_a.id,
        "batch_b_id": batch_b.id,
        "sec_a_id": sec_a.id,
        "sec_b_id": sec_b.id,
        "exp_a_id": exp_a.id,
        "viva_active_id": viva_active.id,
        "viva_completed_id": viva_completed.id,
        "student_a_id": student_a.id,
        "student_b_id": student_b.id,
        "instr_a_id": instr_a.id,
        "platform_user_id": platform_user.id,
        "hdr_padmin": _hdr(platform_admin),
        "hdr_puser": _hdr(platform_user),
        "hdr_admin_a": _hdr(admin_a),
        "hdr_admin_b": _hdr(admin_b),
        "hdr_instr_a": _hdr(instr_a),
        "hdr_instr_a_unassigned": _hdr(instr_a_unassigned),
        "hdr_instr_b": _hdr(instr_b),
        "hdr_student_a": _hdr(student_a),
        "hdr_student_a2": _hdr(student_a2),
        "hdr_student_b": _hdr(student_b),
    }

    try:
        yield env
    finally:
        db.session.rollback()
        user_ids = [
            platform_admin.id, platform_user.id, admin_a.id, admin_b.id,
            instr_a.id, instr_a_unassigned.id, instr_b.id,
            student_a.id, student_a2.id, student_b.id,
        ]
        inst_ids = [inst_a.id, inst_b.id]
        VivaAnswer.query.filter(VivaAnswer.viva_session_id.in_([viva_active.id, viva_completed.id])).delete(synchronize_session=False)
        VivaSession.query.filter(VivaSession.id.in_([viva_active.id, viva_completed.id])).delete(synchronize_session=False)
        PlagiarismFlag.query.filter(PlagiarismFlag.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        AIUsageLog.query.filter(
            db.or_(AIUsageLog.institution_id.in_(inst_ids), AIUsageLog.user_id.in_(user_ids))
        ).delete(synchronize_session=False)
        from app.models.academic import AuditLog
        AuditLog.query.filter(
            db.or_(AuditLog.institution_id.in_(inst_ids), AuditLog.actor_id.in_(user_ids))
        ).delete(synchronize_session=False)
        LabSession.query.filter(LabSession.id == lab_session_a.id).delete(synchronize_session=False)
        TestCase.query.filter(TestCase.experiment_id == exp_a.id).delete(synchronize_session=False)
        Experiment.query.filter(Experiment.id == exp_a.id).delete(synchronize_session=False)
        SectionSubject.query.filter(SectionSubject.id == ss_a.id).delete(synchronize_session=False)
        Subject.query.filter(Subject.id == subj_a.id).delete(synchronize_session=False)
        Section.query.filter(Section.id.in_([sec_a.id, sec_b.id])).delete(synchronize_session=False)
        Batch.query.filter(Batch.id.in_([batch_a.id, batch_b.id])).delete(synchronize_session=False)
        AcademicYear.query.filter(AcademicYear.id.in_([year_a.id, year_b.id])).delete(synchronize_session=False)
        User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        Department.query.filter(Department.id.in_([dept_a.id, dept_b.id])).delete(synchronize_session=False)
        Institution.query.filter(Institution.id.in_(inst_ids)).delete(synchronize_session=False)
        db.session.commit()


# ── P0: POST /api/ai/viva/evaluate ────────────────────────────────────────────

def test_p0_viva_evaluate_idor_status_fallback_and_clamping(app_ctx, p5_env):
    client = app_ctx.test_client()
    base_payload = {
        "viva_session_id": p5_env["viva_active_id"],
        "question": "Explain time complexity.",
        "answer": "It is O(n).",
        "question_index": 0,
    }

    # 1. Another student in same tenant -> 403
    r_other_stu = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_student_a2"])
    assert r_other_stu.status_code == 403

    # 2. Cross-tenant student -> 403/404
    r_cross_stu = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_student_b"])
    assert r_cross_stu.status_code in (403, 404)

    # 3. Cross-tenant instructor -> 404
    r_cross_instr = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_instr_b"])
    assert r_cross_instr.status_code == 404

    # 4. Completed viva session -> 400
    r_completed = client.post(
        "/api/ai/viva/evaluate",
        json={**base_payload, "viva_session_id": p5_env["viva_completed_id"]},
        headers=p5_env["hdr_student_a"],
    )
    assert r_completed.status_code == 400

    # 5. AI unavailable (response=None / is_fallback=True) -> 503, NO fabricated score persisted
    before_count = VivaAnswer.query.filter_by(viva_session_id=p5_env["viva_active_id"]).count()
    with patch("app.ai.routes.guarded_ai_call", return_value=(None, "fallback", True, {})):
        r_503 = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_student_a"])
    assert r_503.status_code == 503
    assert VivaAnswer.query.filter_by(viva_session_id=p5_env["viva_active_id"]).count() == before_count

    # 6. Malformed AI JSON -> 502, NO fabricated score persisted
    with patch("app.ai.routes.guarded_ai_call", return_value=("not valid json", "llama", False, {})):
        r_502 = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_student_a"])
    assert r_502.status_code == 502
    assert VivaAnswer.query.filter_by(viva_session_id=p5_env["viva_active_id"]).count() == before_count

    # 7. Valid owner + out-of-range AI score (99) -> 200 and clamped to 10.0
    with patch(
        "app.ai.routes.guarded_ai_call",
        return_value=('{"score": 99, "feedback": "Great answer."}', "llama", False, {}),
    ):
        r_ok = client.post("/api/ai/viva/evaluate", json=base_payload, headers=p5_env["hdr_student_a"])
    assert r_ok.status_code == 200
    body = r_ok.get_json()
    assert body["score"] == 10.0
    assert body["feedback"] == "Great answer."


# ── P1 #1: GET /api/admin/institutions/<iid>/analytics ────────────────────────

def test_p1_1_admin_institution_analytics_no_500(app_ctx, p5_env):
    client = app_ctx.test_client()
    r = client.get(
        f"/api/admin/institutions/{p5_env['inst_a_id']}/analytics?days=14",
        headers=p5_env["hdr_padmin"],
    )
    assert r.status_code == 200
    data = r.get_json()
    assert data["institution"]["id"] == p5_env["inst_a_id"]
    assert "people" in data and "ai" in data


# ── P1 #2: GET /api/institution/ai/logs ───────────────────────────────────────

def test_p1_2_institution_ai_logs_no_500(app_ctx, p5_env):
    client = app_ctx.test_client()
    r = client.get("/api/institution/ai/logs?days=30", headers=p5_env["hdr_admin_a"])
    assert r.status_code == 200
    data = r.get_json()
    assert "logs" in data


# ── P1 #3: PATCH /api/institution/users/<id> cross-tenant department_id ───────

def test_p1_3_update_user_department_tenant_isolation(app_ctx, p5_env):
    client = app_ctx.test_client()
    # Cross-tenant department_id -> 404
    r_bad = client.patch(
        f"/api/institution/users/{p5_env['student_b_id']}",
        json={"department_id": p5_env["dept_a_id"]},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_bad.status_code == 404

    # Same-tenant department_id -> 200
    r_ok = client.patch(
        f"/api/institution/users/{p5_env['student_b_id']}",
        json={"department_id": p5_env["dept_b_id"]},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_ok.status_code == 200
    assert r_ok.get_json()["user"]["department_id"] == p5_env["dept_b_id"]

    # Clearing department_id with "" -> None
    r_clr = client.patch(
        f"/api/institution/users/{p5_env['student_b_id']}",
        json={"department_id": "   "},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_clr.status_code == 200
    assert r_clr.get_json()["user"]["department_id"] is None


# ── P1 #4: PATCH /api/institution/sections/<id> & batches/<id> FK isolation ───

def test_p1_4_update_section_and_batch_tenant_isolation(app_ctx, p5_env):
    client = app_ctx.test_client()
    # Cross-tenant batch_id on section -> 404
    r_bad_sec = client.patch(
        f"/api/institution/sections/{p5_env['sec_b_id']}",
        json={"batch_id": p5_env["batch_a_id"]},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_bad_sec.status_code == 404

    # Empty batch_id on section -> 400
    r_empty_sec = client.patch(
        f"/api/institution/sections/{p5_env['sec_b_id']}",
        json={"batch_id": ""},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_empty_sec.status_code == 400

    # Clearing class_teacher_id with "" -> None (200)
    r_clr_teacher = client.patch(
        f"/api/institution/sections/{p5_env['sec_a_id']}",
        json={"class_teacher_id": ""},
        headers=p5_env["hdr_admin_a"],
    )
    assert r_clr_teacher.status_code == 200
    assert r_clr_teacher.get_json()["section"]["class_teacher_id"] is None

    # Bonus: cross-tenant year_id & department_id on update_batch -> 404
    r_bad_year = client.patch(
        f"/api/institution/batches/{p5_env['batch_b_id']}",
        json={"year_id": p5_env["year_a_id"]},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_bad_year.status_code == 404

    r_bad_dept = client.patch(
        f"/api/institution/batches/{p5_env['batch_b_id']}",
        json={"department_id": p5_env["dept_a_id"]},
        headers=p5_env["hdr_admin_b"],
    )
    assert r_bad_dept.status_code == 404


# ── P1 #5: Instructor experiment test-cases tenant + assignment scoping ───────

def test_p1_5_instructor_test_cases_isolation(app_ctx, p5_env):
    client = app_ctx.test_client()
    # Cross-tenant instructor -> 404
    r_cross = client.get(
        f"/api/instructor/experiments/{p5_env['exp_a_id']}/test-cases",
        headers=p5_env["hdr_instr_b"],
    )
    assert r_cross.status_code == 404

    # Same-tenant unassigned instructor -> 403
    r_unassigned = client.get(
        f"/api/instructor/experiments/{p5_env['exp_a_id']}/test-cases",
        headers=p5_env["hdr_instr_a_unassigned"],
    )
    assert r_unassigned.status_code == 403

    r_unassigned_post = client.post(
        f"/api/instructor/experiments/{p5_env['exp_a_id']}/test-cases",
        json={"input_data": "1 1", "expected_output": "2"},
        headers=p5_env["hdr_instr_a_unassigned"],
    )
    assert r_unassigned_post.status_code == 403

    # Owner instructor -> 200
    r_owner = client.get(
        f"/api/instructor/experiments/{p5_env['exp_a_id']}/test-cases",
        headers=p5_env["hdr_instr_a"],
    )
    assert r_owner.status_code == 200
    assert len(r_owner.get_json()["test_cases"]) == 1

    # Same-tenant institution_admin -> 200
    r_admin = client.get(
        f"/api/instructor/experiments/{p5_env['exp_a_id']}/test-cases",
        headers=p5_env["hdr_admin_a"],
    )
    assert r_admin.status_code == 200


# ── P1 #6: GET /api/instructor/catchups unassigned instructor scoping ─────────

def test_p1_6_instructor_catchups_unassigned_empty(app_ctx, p5_env):
    client = app_ctx.test_client()
    # Unassigned instructor must see empty lists, NOT institution-wide sessions
    r_unassigned = client.get("/api/instructor/catchups", headers=p5_env["hdr_instr_a_unassigned"])
    assert r_unassigned.status_code == 200
    data_u = r_unassigned.get_json()
    assert data_u["enabled_sessions"] == []
    assert data_u["attempts"] == []

    # Assigned instructor sees their catch-up session
    r_assigned = client.get("/api/instructor/catchups", headers=p5_env["hdr_instr_a"])
    assert r_assigned.status_code == 200
    assert len(r_assigned.get_json()["enabled_sessions"]) == 1

    # Institution admin still gets institution-wide fallback
    r_admin = client.get("/api/instructor/catchups", headers=p5_env["hdr_admin_a"])
    assert r_admin.status_code == 200
    assert len(r_admin.get_json()["enabled_sessions"]) == 1


# ── P1 #8: _instructor_snapshot PlagiarismFlag tenant scoping ─────────────────

def test_p1_8_instructor_snapshot_scopes_plagiarism_flags(app_ctx, p5_env):
    # Inst B has 1 PlagiarismFlag; Inst A has 0.
    instr_a = db.session.get(User, p5_env["instr_a_id"])
    snap_a = _instructor_snapshot(instr_a)
    assert "0 plagiarism flags this week" in snap_a

    puser = db.session.get(User, p5_env["platform_user_id"])
    snap_none = _instructor_snapshot(puser)
    assert "No institution assigned" in snap_none


# ── P1 #9: guarded_ai_call enforces daily token cap for platform_user ─────────

def test_p1_9_guarded_ai_call_platform_user_daily_quota(app_ctx, p5_env):
    # Seed usage >= default 50,000 tokens for platform_user today
    log_row = AIUsageLog(
        institution_id=None,
        user_id=p5_env["platform_user_id"],
        role="platform_user",
        feature="chat",
        model="llama-3.1-8b-instant",
        provider="groq",
        prompt_tokens=30000,
        completion_tokens=25000,
        total_tokens=55000,
        success=True,
    )
    db.session.add(log_row)
    db.session.commit()

    with pytest.raises(AIQuotaExceeded) as exc_info:
        guarded_ai_call(
            feature="chat",
            institution_id=None,
            user_id=p5_env["platform_user_id"],
            role="platform_user",
            messages=[{"role": "user", "content": "hi"}],
        )
    assert exc_info.value.quota == int(PlatformConfig.get("platform_user_daily_tokens", "50000"))
    assert exc_info.value.used >= 55000
