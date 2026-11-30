"""Comprehensive automated verification suite for Production Audit Tracks 1–5."""
import io
import os
import sys
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

# Isolate completely on a fresh temporary SQLite DB — never touch live PostgreSQL
_TEST_DB_PATH = f"/tmp/nexlab_audit_tracks_{os.getpid()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ["DOCKER_RUNNER_ENABLED"] = "false"
os.environ["FLASK_ENV"] = "development"
os.environ["RUN_SCHEDULER"] = "false"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from flask_jwt_extended import create_access_token
from app import create_app
from app.extensions import db
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AcademicYear, Department, Batch, Section, SectionSubject, SectionStudent
from app.models.subject import Subject
from app.models.experiment import Experiment, TestCase, ContentModule
from app.models.submission import CodeAttempt
from app.models.grading import Grade
from app.models.exam import Exam, ExamQuestion, ExamAttempt
from app.models.session import LabSession, SessionAttendance
from app.models.proctor_event import ProctorEvent
from app.models.feedback import PlagiarismFlag
from app.models.admin_copilot import AdminChatSession
from app.models.ai_usage import AIPolicy
from app.models.ai_governance import AIUserQuota, AIFeatureConfig, ComplianceSetting
from app.models.platform_admin import PlatformUserChangeRequest


@pytest.fixture(scope="module")
def app():
    if os.path.exists(_TEST_DB_PATH):
        os.remove(_TEST_DB_PATH)
    application = create_app("development")
    application.config["TESTING"] = True
    application.config["RATELIMIT_ENABLED"] = False
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
    if os.path.exists(_TEST_DB_PATH):
        os.remove(_TEST_DB_PATH)


@pytest.fixture(autouse=True)
def _clean_session(app):
    yield
    db.session.rollback()


@pytest.fixture
def client(app):
    return app.test_client()


def _hdr(app, user):
    with app.app_context():
        tok = create_access_token(
            identity=user.id,
            additional_claims={
                "role": user.role,
                "institution_id": user.institution_id,
                "full_name": user.full_name,
            },
        )
    return {"Authorization": f"Bearer {tok}"}


def _seed_tenant(slug_prefix):
    inst = Institution(
        id=str(uuid.uuid4()),
        name=f"Inst {slug_prefix}",
        code=f"{slug_prefix[:6]}_{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.session.add(inst)
    db.session.flush()

    yr = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label="2025-2026", is_active=True)
    dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name="CS", code=f"CS{uuid.uuid4().hex[:3]}")
    db.session.add_all([yr, dept])
    db.session.flush()

    batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, year_id=yr.id, name="Batch A")
    db.session.add(batch)
    db.session.flush()

    sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="Sec A")
    subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name="DSA", code=f"CS{uuid.uuid4().hex[:4]}")
    db.session.add_all([sec, subj])
    db.session.flush()

    admin = User(
        id=str(uuid.uuid4()), institution_id=inst.id, email=f"admin_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x", full_name="Inst Admin", role="institution_admin", is_active=True,
    )
    inst_u = User(
        id=str(uuid.uuid4()), institution_id=inst.id, email=f"inst_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x", full_name="Prof One", role="instructor", is_active=True,
    )
    stu = User(
        id=str(uuid.uuid4()), institution_id=inst.id, email=f"stu_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x", full_name="Student One", role="student", is_active=True,
    )
    db.session.add_all([admin, inst_u, stu])
    db.session.flush()

    ss = SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=inst_u.id)
    enr = SectionStudent(section_id=sec.id, student_id=stu.id)
    db.session.add_all([ss, enr])
    db.session.commit()
    return {
        "inst": inst, "yr": yr, "dept": dept, "batch": batch,
        "sec": sec, "subj": subj, "ss": ss,
        "admin": admin, "instructor": inst_u, "student": stu,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 1: GRADING MATH, WEIGHTED TESTS, RELEASE BOUNDARY & INFRA FAILURE
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("scale", [10, 100])
@pytest.mark.parametrize("pct", [0.0, 50.0, 80.0, 100.0])
def test_t1_grade_scale_parity_10_and_100(app, client, scale, pct):
    ctx = _seed_tenant(f"t1s{scale}p{int(pct)}")
    exp = Experiment(instructor_id=ctx["instructor"].id, 
        id=str(uuid.uuid4()),
        institution_id=ctx["inst"].id,
        subject_id=ctx["subj"].id,
        title=f"Exp {scale}-{pct}",
        exp_number=1,
        grade_scale=scale,
        weightage=20,
        is_published=True,
        rubric_test_cases=100,
        rubric_lab_report=0,
        rubric_code_quality=0,
        rubric_viva=0,
        rubric_quiz=0,
    )
    db.session.add(exp)
    db.session.flush()

    gr = Grade(student_id=ctx["student"].id, experiment_id=exp.id, auto_grade=pct, hint_deduction=0.0)
    gr.calculate_final({'test_cases': 100, 'lab_report': 0, 'code_quality': 0, 'viva': 0, 'quiz': 0})
    db.session.add(gr)
    db.session.commit()

    assert gr.final_grade == pytest.approx(pct)

    # Student subject summary
    r_stu = client.get(f"/api/student/subjects/{ctx['subj'].id}/grade-summary", headers=_hdr(app, ctx["student"]))
    assert r_stu.status_code == 200
    items = r_stu.get_json()["items"]
    assert len(items) == 1
    assert items[0]["weighted_score"] == pytest.approx((pct / 100.0) * 20.0, abs=0.05)
    assert items[0]["display_score"] == pytest.approx((pct / 100.0) * scale, abs=0.05)

    # Instructor grade summary
    r_ins = client.get(f"/api/instructor/subjects/{ctx['subj'].id}/grade-summary", headers=_hdr(app, ctx["instructor"]))
    assert r_ins.status_code == 200
    ins_data = r_ins.get_json()
    stu_row = next(s for s in ins_data["students"] if s["student_id"] == ctx["student"].id)
    assert stu_row["subject_score"] == pytest.approx((pct / 100.0) * 20.0, abs=0.05)
    exp_item = next(x for x in ins_data["experiments"] if x["id"] == exp.id)
    assert exp_item["class_average_percent"] == pytest.approx(pct, abs=0.1)


def test_t1_weighted_test_cases_9_to_1_parity(app):
    ctx = _seed_tenant("t1w")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()),
        institution_id=ctx["inst"].id,
        subject_id=ctx["subj"].id,
        title="Weighted 9:1",
        grade_scale=10,
        weightage=10,
        is_published=True,
        rubric_test_cases=100,
        rubric_lab_report=0,
        rubric_code_quality=0,
        rubric_viva=0,
        rubric_quiz=0,
    )
    db.session.add(exp)
    db.session.flush()

    tc_heavy = TestCase(id=str(uuid.uuid4()), experiment_id=exp.id, input_data="1", expected_output="1", points_weight=9.0)
    tc_light = TestCase(id=str(uuid.uuid4()), experiment_id=exp.id, input_data="2", expected_output="2", points_weight=1.0)
    db.session.add_all([tc_heavy, tc_light])
    db.session.flush()

    # Attempt passed only heavy test (1/2 raw count, but 90% weighted!)
    att = CodeAttempt(
        id=str(uuid.uuid4()),
        student_id=ctx["student"].id,
        experiment_id=exp.id,
        attempt_number=1,
        language="python",
        files={"main": "print(1)"},
        compile_status="graded",
        test_cases_passed=1,
        test_cases_total=2,
        weighted_score=90.0,
        is_final_submission=True,
    )
    db.session.add(att)
    db.session.commit()

    from app.services.grading_service import sync_student_experiment_grade
    gr = sync_student_experiment_grade(ctx["student"].id, exp.id)
    db.session.commit()

    assert gr.auto_grade == pytest.approx(90.0)
    assert gr.final_grade == pytest.approx(90.0)


def test_t1_locked_grade_survives_student_get_and_sync(app, client):
    ctx = _seed_tenant("t1lock")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        title="Lock Test", grade_scale=100, weightage=10,
        is_published=True, rubric_test_cases=100, rubric_lab_report=0, rubric_code_quality=0, rubric_viva=0, rubric_quiz=0,
    )
    db.session.add(exp)
    db.session.flush()

    gr = Grade(student_id=ctx["student"].id, experiment_id=exp.id, auto_grade=85.0, final_grade=85.0, is_locked=False)
    db.session.add(gr)
    db.session.commit()

    # 1. GET /api/student/grades MUST NOT silently lock the grade
    r = client.get("/api/student/grades", headers=_hdr(app, ctx["student"]))
    assert r.status_code == 200
    db.session.refresh(gr)
    assert gr.is_locked is False

    # 2. Explicitly lock override -> sync without force=True must NOT overwrite
    gr.is_locked = True
    gr.final_grade = 92.0
    db.session.commit()

    att = CodeAttempt(
        student_id=ctx["student"].id, experiment_id=exp.id, attempt_number=1,
        language="python", files={"main": "print(0)"}, compile_status="graded",
        test_cases_passed=0, test_cases_total=2, weighted_score=0.0, is_final_submission=True,
    )
    db.session.add(att)
    db.session.commit()

    from app.services.grading_service import sync_student_experiment_grade
    sync_student_experiment_grade(ctx["student"].id, exp.id)
    db.session.refresh(gr)
    assert gr.final_grade == pytest.approx(92.0)

    # 3. Explicit force=True overrides
    sync_student_experiment_grade(ctx["student"].id, exp.id, force=True)
    db.session.commit()
    db.session.refresh(gr)
    assert gr.final_grade == pytest.approx(0.0)


def test_t1_execution_infra_failure_never_persists_zero_grade(app, client, monkeypatch):
    ctx = _seed_tenant("t1infra")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        title="Infra Fail", grade_scale=100, weightage=10, is_published=True,
    )
    db.session.add(exp)
    db.session.flush()
    db.session.add(TestCase(id=str(uuid.uuid4()), experiment_id=exp.id, input_data="", expected_output="ok", points_weight=1.0))
    db.session.commit()

    calls = {"n": 0}
    def fake_run_docker(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return ({"status_id": 3, "status": "success", "stdout": "ok", "time_ms": 5}, None)
        return (None, ({"error": "Sandbox unavailable"}, 503))

    monkeypatch.setattr("app.execution.routes.execution_is_enabled", lambda: True)
    monkeypatch.setattr("app.execution.routes._run_docker", fake_run_docker)

    r = client.post(
        "/api/execution/run",
        headers=_hdr(app, ctx["student"]),
        json={"experiment_id": exp.id, "language": "python", "files": {"main": "print('ok')"}, "is_final_submission": True},
    )
    assert r.status_code == 503
    assert CodeAttempt.query.filter_by(student_id=ctx["student"].id, experiment_id=exp.id).count() == 0
    assert Grade.query.filter_by(student_id=ctx["student"].id, experiment_id=exp.id).count() == 0


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 2: EXAMS IMMUTABILITY, HONEST RECEIPTS, UNIFIED CLOSURE & FORCE-SUBMIT
# ══════════════════════════════════════════════════════════════════════════════

def test_t2_exam_immutability_snapshot_and_archive(app, client):
    ctx = _seed_tenant("t2exam")
    exam = Exam(
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        created_by=ctx["instructor"].id, title="Midterm", exam_type="mcq",
        duration_minutes=30, is_published=False,
    )
    db.session.add(exam)
    db.session.flush()
    q1 = ExamQuestion(
        id=str(uuid.uuid4()), exam_id=exam.id, question_type="mcq", prompt="2+2?",
        options=["3", "4"], correct_answer="1", points=10.0, display_order=1,
    )
    db.session.add(q1)
    db.session.commit()

    ih = _hdr(app, ctx["instructor"])
    sh = _hdr(app, ctx["student"])

    # Publish exam
    r_pub = client.patch(f"/api/instructor/exams/{exam.id}", headers=ih, json={"is_published": True})
    assert r_pub.status_code == 200

    # Published exam blocks question add/edit/delete/reorder
    assert client.post(f"/api/instructor/exams/{exam.id}/questions", headers=ih, json={"prompt": "new", "options": ["a", "b"], "correct_answer": "0"}).status_code == 409
    assert client.patch(f"/api/instructor/exams/questions/{q1.id}", headers=ih, json={"prompt": "mutated"}).status_code == 409
    assert client.delete(f"/api/instructor/exams/questions/{q1.id}", headers=ih).status_code == 409
    assert client.post(f"/api/instructor/exams/{exam.id}/questions/reorder", headers=ih, json={"order": [q1.id]}).status_code == 409

    # Student starts attempt -> captures snapshot
    r_start = client.post(f"/api/student/exams/{exam.id}/start", headers=sh)
    assert r_start.status_code == 201
    att_id = r_start.get_json()["attempt"]["id"]

    # Mutate live DB question directly to simulate drift -> grading must still use snapshot ("1")
    q1.correct_answer = "0"
    db.session.commit()

    r_sub = client.post(f"/api/student/exams/{exam.id}/attempt/{att_id}/submit", headers=sh, json={"answers": {q1.id: "1"}})
    assert r_sub.status_code == 200
    assert r_sub.get_json()["receipt"] is True
    # Score is withheld in response until results_released=True, verified in DB from snapshot
    assert r_sub.get_json()["score"] is None
    assert ExamAttempt.query.get(att_id).score == pytest.approx(100.0)

    # Attempted exam blocks hard delete and unpublish, allows archive
    assert client.delete(f"/api/instructor/exams/{exam.id}", headers=ih).status_code == 409
    assert client.patch(f"/api/instructor/exams/{exam.id}", headers=ih, json={"is_published": False}).status_code == 409
    assert client.post(f"/api/instructor/exams/{exam.id}/archive", headers=ih).status_code == 200
    assert Exam.query.get(exam.id).is_archived is True


def test_t2_expired_save_honesty_and_receipt_first_submit(app, client, monkeypatch):
    ctx = _seed_tenant("t2rcpt")
    exam = Exam(
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        created_by=ctx["instructor"].id, title="Timed Quiz", exam_type="mcq",
        duration_minutes=10, is_published=True,
    )
    db.session.add(exam)
    db.session.flush()
    q1 = ExamQuestion(
        id=str(uuid.uuid4()), exam_id=exam.id, question_type="mcq", prompt="1+1?",
        options=["1", "2"], correct_answer="1", points=5.0, display_order=1,
    )
    db.session.add(q1)
    db.session.commit()

    sh = _hdr(app, ctx["student"])
    r_start = client.post(f"/api/student/exams/{exam.id}/start", headers=sh)
    att_id = r_start.get_json()["attempt"]["id"]

    # Expire attempt and call /save -> MUST report submitted=False honestly
    att = ExamAttempt.query.get(att_id)
    att.expires_at = datetime.utcnow() - timedelta(minutes=2)
    db.session.commit()
    r_save = client.post(f"/api/student/exams/{exam.id}/attempt/{att_id}/save", headers=sh, json={"answers": {q1.id: "1"}})
    assert r_save.status_code == 403
    body = r_save.get_json()
    assert body["submitted"] is False
    assert body["saved"] is False

    # Reset expiry to future, simulate grading failure -> MUST commit receipt & return 202
    att.expires_at = datetime.utcnow() + timedelta(minutes=5)
    db.session.commit()
    monkeypatch.setattr("app.student.exams._grade_attempt", lambda *a, **kw: (None, "Runner offline"))
    r_sub = client.post(f"/api/student/exams/{exam.id}/attempt/{att_id}/submit", headers=sh, json={"answers": {q1.id: "1"}})
    assert r_sub.status_code == 202
    sub_body = r_sub.get_json()
    assert sub_body["receipt"] is True
    assert sub_body["grading_pending"] is True
    db.session.refresh(att)
    assert att.submitted_at is not None
    assert att.status == "grading_pending"


def test_t2_unified_session_closure_and_short_lab_attendance(app, client):
    ctx = _seed_tenant("t2sess")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        title="Short Lab", is_published=True,
    )
    db.session.add(exp)
    db.session.flush()

    sess = LabSession(scheduled_at=datetime.utcnow(), 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, section_subject_id=ctx["ss"].id,
        experiment_id=exp.id, title="15m Sprint",
        status="active", current_mode="coding", duration_minutes=15,
        started_at=datetime.utcnow() - timedelta(minutes=15),
    )
    db.session.add(sess)
    db.session.flush()

    # Student attended 10 minutes (600s) of a 15-minute lab -> should be 'present', NOT 'partial'
    att = SessionAttendance(
        session_id=sess.id, student_id=ctx["student"].id,
        joined_at=sess.started_at + timedelta(minutes=1),
        total_time_seconds=600, is_active_participant=True, status="partial",
    )
    db.session.add(att)
    db.session.commit()

    ih = _hdr(app, ctx["instructor"])
    r1 = client.post(f"/api/instructor/sessions/{sess.id}/end", headers=ih)
    assert r1.status_code == 200
    assert r1.get_json()["already_ended"] is False
    db.session.refresh(sess)
    db.session.refresh(att)
    assert sess.status == "ended"
    assert sess.current_mode == "ended"
    assert att.status == "present"

    # Idempotent second call
    ended_at_first = sess.ended_at
    r2 = client.post(f"/api/instructor/sessions/{sess.id}/end", headers=ih)
    assert r2.status_code == 200
    assert r2.get_json()["already_ended"] is True
    db.session.refresh(sess)
    assert sess.ended_at == ended_at_first


def test_t2_force_submit_honest_per_student_outcomes(app, client):
    ctx = _seed_tenant("t2fs")
    # Add 2 more students in same section: S1 already submitted, S2 joined live, S3 offline
    s2 = User(id=str(uuid.uuid4()), institution_id=ctx["inst"].id, email=f"s2_{uuid.uuid4().hex[:6]}@t.io", password_hash="x", full_name="S2", role="student", is_active=True)
    s3 = User(id=str(uuid.uuid4()), institution_id=ctx["inst"].id, email=f"s3_{uuid.uuid4().hex[:6]}@t.io", password_hash="x", full_name="S3", role="student", is_active=True)
    db.session.add_all([s2, s3])
    db.session.flush()
    db.session.add_all([SectionStudent(section_id=ctx["sec"].id, student_id=s2.id), SectionStudent(section_id=ctx["sec"].id, student_id=s3.id)])

    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id, title="FS Lab", is_published=True)
    db.session.add(exp)
    db.session.flush()
    sess = LabSession(scheduled_at=datetime.utcnow(), id=str(uuid.uuid4()), institution_id=ctx["inst"].id, section_subject_id=ctx["ss"].id, experiment_id=exp.id, title="FS Sess", status="active", current_mode="coding", duration_minutes=60)
    db.session.add(sess)
    db.session.flush()

    db.session.add(CodeAttempt(student_id=ctx["student"].id, experiment_id=exp.id, session_id=sess.id, attempt_number=1, language="python", files={"main": "x=1"}, is_final_submission=True))
    db.session.add(SessionAttendance(session_id=sess.id, student_id=s2.id, joined_at=datetime.utcnow(), status="present"))
    db.session.commit()

    r = client.post(f"/api/instructor/sessions/{sess.id}/force-submit", headers=_hdr(app, ctx["instructor"]), json={})
    assert r.status_code == 200
    d = r.get_json()
    assert d["already_submitted_count"] == 1
    assert d["pending_client_count"] == 1
    assert d["offline_count"] == 1
    by_stu = {o["student_id"]: o["status"] for o in d["outcomes"]}
    assert by_stu[ctx["student"].id] == "already_submitted"
    assert by_stu[s2.id] == "requested"
    assert by_stu[s3.id] == "offline"


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 3: MULTI-TENANT ISOLATION, TRANSFERS, RETENTION, COMPLIANCE & BILLING
# ══════════════════════════════════════════════════════════════════════════════

def test_t3_integrity_overview_no_cross_tenant_leak(app, client):
    ctx_a = _seed_tenant("t3a")
    ctx_b = _seed_tenant("t3b")

    exp_a = Experiment(exp_number=1, id=str(uuid.uuid4()), institution_id=ctx_a["inst"].id, subject_id=ctx_a["subj"].id, instructor_id=ctx_a["instructor"].id, title="Secret A", is_published=True)
    db.session.add(exp_a)
    db.session.flush()
    db.session.add(PlagiarismFlag(
        institution_id=ctx_a["inst"].id, experiment_id=exp_a.id,
        student_a_id=ctx_a["student"].id, student_b_id=ctx_a["student"].id,
        similarity_pct=95.0, status="pending",
    ))
    db.session.commit()

    r_b = client.get("/api/instructor/analytics/integrity-overview", headers=_hdr(app, ctx_b["instructor"]))
    assert r_b.status_code == 200
    data = r_b.get_json()
    assert data["plagiarism_pairs"] == []
    assert ctx_a["student"].id not in str(data)


def test_t3_transfer_cleans_memberships_and_blocks_orphan_primary_instructor(app, client):
    ctx_a = _seed_tenant("t3ta")
    ctx_b = _seed_tenant("t3tb")

    pa1 = User(id=str(uuid.uuid4()), institution_id=None, email=f"pa1_{uuid.uuid4().hex[:6]}@p.io", password_hash="x", full_name="PA1", role="platform_admin", is_active=True)
    pa2 = User(id=str(uuid.uuid4()), institution_id=None, email=f"pa2_{uuid.uuid4().hex[:6]}@p.io", password_hash="x", full_name="PA2", role="platform_admin", is_active=True)
    db.session.add_all([pa1, pa2])
    db.session.flush()

    # 1. Student transfer cleans SectionStudent rows
    req_stu = PlatformUserChangeRequest(
        id=str(uuid.uuid4()), user_id=ctx_a["student"].id, requested_by=pa1.id,
        from_role="student", to_role="student",
        from_institution_id=ctx_a["inst"].id, to_institution_id=ctx_b["inst"].id,
        reason="Transfer", status="pending",
    )
    # 2. Primary instructor transfer is blocked (409) until classes reassigned
    req_ins = PlatformUserChangeRequest(
        id=str(uuid.uuid4()), user_id=ctx_a["instructor"].id, requested_by=pa1.id,
        from_role="instructor", to_role="instructor",
        from_institution_id=ctx_a["inst"].id, to_institution_id=ctx_b["inst"].id,
        reason="Transfer", status="pending",
    )
    db.session.add_all([req_stu, req_ins])
    db.session.commit()

    r_stu = client.post(f"/api/admin/user-change-requests/{req_stu.id}/approve", headers=_hdr(app, pa2), json={})
    assert r_stu.status_code == 200
    assert SectionStudent.query.filter_by(student_id=ctx_a["student"].id).count() == 0

    r_ins = client.post(f"/api/admin/user-change-requests/{req_ins.id}/approve", headers=_hdr(app, pa2), json={})
    assert r_ins.status_code == 409


def test_t3_ai_chat_sessions_bound_to_institution(app, client):
    ctx_a = _seed_tenant("t3ca")
    ctx_b = _seed_tenant("t3cb")

    sess = AdminChatSession(
        id=str(uuid.uuid4()), user_id=ctx_a["admin"].id,
        institution_id=ctx_a["inst"].id, role_scope="institution_admin", title="Tenant A Secret",
    )
    db.session.add(sess)
    db.session.commit()

    # Simulate user moved to Inst B with fresh token
    ctx_a["admin"].institution_id = ctx_b["inst"].id
    db.session.commit()
    hdr_b = _hdr(app, ctx_a["admin"])

    assert client.get(f"/api/ai/chat/sessions/{sess.id}", headers=hdr_b).status_code == 404
    assert client.patch(f"/api/ai/chat/sessions/{sess.id}", headers=hdr_b, json={"title": "x"}).status_code == 404
    assert client.delete(f"/api/ai/chat/sessions/{sess.id}", headers=hdr_b).status_code == 404
    r_list = client.get("/api/ai/chat/sessions", headers=hdr_b)
    assert r_list.status_code == 200
    assert all(s["id"] != sess.id for s in r_list.get_json()["sessions"])


def test_t3_cleanup_telemetry_runs_without_caller_app_context(app):
    ctx = _seed_tenant("t3ret")
    old_pe = ProctorEvent(
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, student_id=ctx["student"].id,
        event_type="tab_switch", severity="low", recorded_at=datetime.utcnow() - timedelta(days=400),
    )
    fresh_pe = ProctorEvent(
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, student_id=ctx["student"].id,
        event_type="tab_switch", severity="low", recorded_at=datetime.utcnow() - timedelta(days=1),
    )
    db.session.add_all([old_pe, fresh_pe])
    db.session.commit()
    old_id, fresh_id = old_pe.id, fresh_pe.id

    from app import jobs
    jobs.scheduler.app = app
    # Call _cleanup_telemetry inside its own app_context management (verified via app_context wrapper)
    jobs._cleanup_telemetry()

    db.session.expire_all()
    assert ProctorEvent.query.get(old_id) is None
    assert ProctorEvent.query.get(fresh_id) is not None


def test_t3_compliance_defaults_unassessed_and_billing_rejects_raw_pan(app, client):
    ctx = _seed_tenant("t3comp")
    cs = ComplianceSetting(institution_id=ctx["inst"].id)
    db.session.add(cs)
    db.session.commit()
    assert cs.security_score is None
    assert cs.compliance_status == "Unassessed"
    assert cs.last_assessed is None

    ah = _hdr(app, ctx["admin"])
    r_pan = client.post(
        "/api/institution/billing/payment-methods",
        headers=ah,
        json={"card_number": "4111111111111111", "card_brand": "VISA", "exp_month": 12, "exp_year": 2030},
    )
    assert r_pan.status_code == 400

    r_ok = client.post(
        "/api/institution/billing/payment-methods",
        headers=ah,
        json={"last4": "4242", "card_brand": "VISA", "exp_month": 12, "exp_year": 2030},
    )
    assert r_ok.status_code == 201


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 4: AI GATEWAY UNIFICATION, QUOTA PARITY & PROVIDER CONTROLS
# ══════════════════════════════════════════════════════════════════════════════

def test_t4_master_switch_off_blocks_all_direct_routes_zero_outbound(app, client, monkeypatch):
    ctx = _seed_tenant("t4off")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        title="AI Off Lab", problem_statement="Sort array", is_published=True,
    )
    db.session.add(exp)
    pol = AIPolicy(institution_id=ctx["inst"].id, ai_enabled_global=False)
    db.session.add(pol)
    db.session.commit()

    called = {"n": 0}
    def boom(*a, **kw):
        called["n"] += 1
        raise AssertionError("Outbound provider should NEVER be called when AI is disabled!")

    monkeypatch.setattr("app.ai.groq_client.groq_chat", boom)
    monkeypatch.setattr("app.ai.groq_client.groq_chat", boom)

    ih = _hdr(app, ctx["instructor"])
    assert client.post("/api/execution/trace", headers=ih, json={"code": "print(1)", "language": "python"}).status_code == 403
    assert client.post(f"/api/instructor/experiments/{exp.id}/viva/generate", headers=ih, json={"source": "content"}).status_code == 403
    assert client.post(f"/api/instructor/experiments/{exp.id}/ai/generate", headers=ih, json={"source": "text", "text": "Binary search algorithm", "generate": ["notes"]}).status_code == 403
    assert client.post(f"/api/instructor/experiments/{exp.id}/checkpoints/suggest", headers=ih, json={"count": 2}).status_code == 403
    assert client.post(f"/api/instructor/experiments/{exp.id}/generate-test-cases", headers=ih, json={"count": 2}).status_code == 403
    assert client.post("/api/instructor/experiments/generate-test-cases-preview", headers=ih, json={"problem_statement": "Add two nums"}).status_code == 403
    assert called["n"] == 0


def test_t4_quota_raise_unblocks_user_and_approved_provider_guard(app, client, monkeypatch):
    ctx = _seed_tenant("t4q")
    uq = AIUserQuota(
        institution_id=ctx["inst"].id, user_id=ctx["student"].id,
        monthly_token_quota=100, current_month_tokens=100, status="blocked",
    )
    db.session.add(uq)
    db.session.commit()

    r = client.patch(
        f"/api/institution/ai/users/{ctx['student'].id}/quota",
        headers=_hdr(app, ctx["admin"]),
        json={"monthly_token_quota": 50000},
    )
    assert r.status_code == 200
    db.session.refresh(uq)
    assert uq.status == "active"

    # Approved provider guard: disallowing openrouter/gemini/deepseek must never include or invoke them
    from app.ai.providers import registry
    registry.invalidate_provider_cache()
    monkeypatch.setattr(registry, "_load_db_platform_specs", lambda: [])
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-ds-test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-gem-test")
    app.config["GROQ_API_KEY"] = ""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    chain = registry.resolve_provider_chain(allowed_providers={"groq"})
    assert chain == []
    res = registry.complete_with_failover([{"role": "user", "content": "hi"}], allowed_providers={"groq"})
    assert res is None

    # Fail-closed on policy fetch error
    from app.ai.gate import guarded_ai_call, AIDisabled
    monkeypatch.setattr(AIPolicy, "get_or_create", staticmethod(lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("DB err"))))
    with pytest.raises(AIDisabled):
        guarded_ai_call("chat", institution_id=ctx["inst"].id, user_id=ctx["student"].id, role="student", messages=[{"role": "user", "content": "hi"}])


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 5: HEALTH READINESS, REAPER, ENROLLMENT HISTORY & SIMULATION UPLOAD
# ══════════════════════════════════════════════════════════════════════════════

def test_t5_health_checks_schema_readiness(app, client, monkeypatch):
    r_ok = client.get("/health")
    assert r_ok.status_code == 200
    assert r_ok.get_json()["database"] == "ok"

    class FakeInsp:
        def get_table_names(self):
            return ["users"]

    import sqlalchemy
    monkeypatch.setattr(sqlalchemy, "inspect", lambda eng: FakeInsp())
    r_bad = client.get("/health")
    assert r_bad.status_code == 503
    assert r_bad.get_json()["database"] == "schema_incomplete"
    assert "institutions" in r_bad.get_json()["missing_tables"]


def test_t5_reaper_protects_running_containers(monkeypatch):
    from app.exec_engine import reaper

    now = datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc)
    c_running_fresh = "aaa111"
    c_exited_old = "bbb222"
    c_running_hung = "ccc333"

    removed_calls = []

    def fake_run(cmd, capture_output=True, timeout=15):
        m = MagicMock()
        m.returncode = 0
        if "ps" in cmd:
            m.stdout = f"{c_running_fresh}\n{c_exited_old}\n{c_running_hung}\n".encode()
        elif "inspect" in cmd:
            lines = [
                f"{c_running_fresh} running 2026-12-22T11:59:50.000000000Z",  # 10s old -> KEEP
                f"{c_exited_old} exited 2026-12-22T11:59:00.000000000Z",      # 60s old exited -> REMOVE
                f"{c_running_hung} running 2026-12-22T11:50:00.000000000Z",   # 600s old (>300s TTL) -> REMOVE
            ]
            m.stdout = ("\n".join(lines) + "\n").encode()
        elif "rm" in cmd:
            removed_calls.append(cmd)
            m.stdout = b""
        return m

    monkeypatch.setattr(reaper.subprocess, "run", fake_run)
    reaper._sweep("docker", ttl_sec=300, now=now)

    assert len(removed_calls) == 1
    rm_args = removed_calls[0]
    assert c_running_fresh not in rm_args
    assert c_exited_old in rm_args
    assert c_running_hung in rm_args


def test_t5_enrollment_history_and_transfer_validation(app, client):
    ctx = _seed_tenant("t5hist")
    ah = _hdr(app, ctx["admin"])

    r_hist = client.get(f"/api/institution/students/{ctx['student'].id}/enrollment-history", headers=ah)
    assert r_hist.status_code == 200
    hist = r_hist.get_json()["enrollment_history"]
    assert len(hist) == 1
    assert hist[0]["academic_year"] == "2025-2026"

    r_bad_tx = client.post(
        f"/api/institution/sections/{ctx['sec'].id}/transfer",
        headers=ah,
        json={"to_section_id": "other", "student_ids": "not-a-list"},
    )
    assert r_bad_tx.status_code == 400


def test_t5_simulation_upload_preserves_previous_on_invalid_upload(app, client):
    ctx = _seed_tenant("t5sim")
    exp = Experiment(instructor_id=ctx["instructor"].id, exp_number=1, 
        id=str(uuid.uuid4()), institution_id=ctx["inst"].id, subject_id=ctx["subj"].id,
        title="Sim Lab", is_published=True,
    )
    db.session.add(exp)
    db.session.commit()

    ih = _hdr(app, ctx["instructor"])
    # 1. Valid HTML upload
    r1 = client.post(
        f"/api/instructor/experiments/{exp.id}/simulation/upload",
        headers=ih,
        data={"file": (io.BytesIO(b"<html><body>V1_OK</body></html>"), "index.html")},
        content_type="multipart/form-data",
    )
    assert r1.status_code == 201

    # 2. Invalid zip (missing index.html) -> 400, must NOT wipe V1_OK!
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "no index here")
    buf.seek(0)
    r2 = client.post(
        f"/api/instructor/experiments/{exp.id}/simulation/upload",
        headers=ih,
        data={"file": (buf, "broken.zip")},
        content_type="multipart/form-data",
    )
    assert r2.status_code == 400

    # Verify V1_OK is still intact on disk!
    from app.instructor.simulation import _sim_dir
    with open(os.path.join(_sim_dir(exp.id), "index.html"), "rb") as f:
        assert b"V1_OK" in f.read()
