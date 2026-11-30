"""Phase 2 adversarial tests: exam recovery & answer-key gating, grade integrity
& instructor section scoping, publishing/pre-lab/quiz server timing, and
enrollment capacity / instructor quota enforcement.
"""
from __future__ import annotations

import io
import os
import sys
import uuid
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-phase2")
os.environ.setdefault("ALLOW_HOST_FALLBACK_IN_PROD", "false")

from app import create_app
from app.extensions import db
from flask_jwt_extended import create_access_token
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
from app.models.experiment import ContentModule, ContentProgress, Experiment, QuizQuestion
from app.models.subject import Subject
from app.models.exam import Exam, ExamAttempt, ExamQuestion
from app.models.submission import CodeAttempt
from app.models.grading import Grade


@pytest.fixture
def app_ctx(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("JWT_SECRET", "test-secret-phase2")
    app = create_app()
    app.config["TESTING"] = True
    app.config["RATELIMIT_ENABLED"] = False
    with app.app_context():
        db.create_all()
        yield app, app.test_client()
        db.session.remove()
        db.drop_all()


def _make_inst(name: str, custom_limits: dict | None = None) -> Institution:
    import json
    inst = Institution(
        id=str(uuid.uuid4()),
        name=name,
        code=f"INST-{uuid.uuid4().hex[:6].upper()}",
        plan="pro",
        custom_limits_json=json.dumps(custom_limits) if custom_limits else None,
    )
    db.session.add(inst)
    db.session.flush()
    return inst


def _make_user(role: str, inst_id: str, name: str):
    email = f"{role}.{uuid.uuid4().hex[:8]}@nexlab.test"
    u = User(
        id=str(uuid.uuid4()),
        institution_id=inst_id,
        email=email,
        password_hash="x",
        full_name=name,
        role=role,
        is_active=True,
    )
    db.session.add(u)
    db.session.flush()
    tok = create_access_token(identity=u.id, additional_claims={"role": role, "institution_id": inst_id})
    return u, tok, {"Authorization": f"Bearer {tok}"}


def _make_section_graph(inst: Institution):
    dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name="CSE", code="CSE")
    ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label="2026-27", is_active=True)
    db.session.add_all([dept, ay])
    db.session.flush()
    batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=ay.id, name="B26", program="BTech", department_id=dept.id)
    subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name="DSA", code=f"CS{uuid.uuid4().hex[:4]}")
    db.session.add_all([batch, subj])
    db.session.flush()
    return dept, ay, batch, subj


def test_exam_recovery_pending_null_score_and_answer_key_gating(app_ctx, monkeypatch):
    _, client = app_ctx
    inst = _make_inst("Exam Inst")
    instr, _, _ = _make_user("instructor", inst.id, "Instr")
    stud, _, hdr_stud = _make_user("student", inst.id, "Stud")
    _, _, batch, subj = _make_section_graph(inst)
    sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="A", max_students=30)
    db.session.add(sec)
    db.session.flush()
    db.session.add(SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=instr.id))
    db.session.add(SectionStudent(section_id=sec.id, student_id=stud.id))

    exam = Exam(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        subject_id=subj.id,
        created_by=instr.id,
        title="Midterm Coding + MCQ",
        exam_type="mixed",
        duration_minutes=60,
        available_from=datetime.utcnow() - timedelta(hours=1),
        due_at=datetime.utcnow() + timedelta(hours=4),
        is_published=True,
        results_released=False,
    )
    db.session.add(exam)
    db.session.flush()

    q_mcq = ExamQuestion(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        question_type="mcq",
        prompt="2 + 2 = ?",
        options=["3", "4", "5", "6"],
        correct_answer="B",
        explanation="Basic arithmetic",
        points=10,
        display_order=0,
    )
    q_code = ExamQuestion(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        question_type="coding",
        prompt="Print 42",
        language="python",
        test_cases=[{"input": "", "expected": "42", "is_hidden": False}],
        points=10,
        display_order=1,
    )
    db.session.add_all([q_mcq, q_code])
    db.session.commit()

    monkeypatch.setattr('app.student.exams.execution_is_enabled', lambda: True)

    # Start exam
    r_start = client.post(f"/api/student/exams/{exam.id}/start", headers=hdr_stud)
    assert r_start.status_code in (200, 201)
    att_id = r_start.get_json()["attempt"]["id"]

    # 1) Simulate Docker runner outage on submit -> 202 with NULL score (never 0)
    import app.execution.routes as exec_routes_mod
    monkeypatch.setattr(exec_routes_mod, "_run_docker", lambda *a, **kw: (None, "Docker daemon unreachable"))

    r_sub_fail = client.post(
        f"/api/student/exams/{exam.id}/attempt/{att_id}/submit",
        json={"answers": {q_mcq.id: "B", q_code.id: "print(42)"}},
        headers=hdr_stud,
    )
    assert r_sub_fail.status_code == 202
    fail_data = r_sub_fail.get_json()
    assert fail_data["grading_pending"] is True
    assert fail_data["score"] is None
    assert fail_data["passed"] is None

    att_row = ExamAttempt.query.get(att_id)
    assert att_row.score is None
    assert att_row.grading_status == "failed"

    # 2) Result endpoint while grading_pending must return safe receipt (no AttributeError, no 0 score)
    r_res_pending = client.get(f"/api/student/exams/{exam.id}/result", headers=hdr_stud)
    assert r_res_pending.status_code == 200
    pend_data = r_res_pending.get_json()
    assert pend_data["grading_pending"] is True
    assert pend_data["score"] is None
    assert pend_data["review"] == []

    # 3) Runner recovers -> retry submit re-grades stored receipt cleanly!
    monkeypatch.setattr(exec_routes_mod, "_run_docker", lambda *a, **kw: ({"stdout": "42\n", "stderr": "", "exit_code": 0, "status_id": 3}, None))
    r_sub_retry = client.post(
        f"/api/student/exams/{exam.id}/attempt/{att_id}/submit",
        json={},
        headers=hdr_stud,
    )
    assert r_sub_retry.status_code == 200
    retry_data = r_sub_retry.get_json()
    assert retry_data["grading_pending"] is False
    # Score is withheld in response while results_released=False, but persisted in DB
    assert retry_data["score"] is None
    assert retry_data["passed"] is None
    db.session.refresh(att_row)
    assert att_row.score == 100.0
    assert att_row.passed is True

    # 4) While exam window is STILL open & results_released=False, answer key MUST NOT leak
    r_res_open = client.get(f"/api/student/exams/{exam.id}/result", headers=hdr_stud)
    assert r_res_open.status_code == 200
    open_data = r_res_open.get_json()
    assert open_data["answers_released"] is False
    mcq_item = next(item for item in open_data["review"] if item["id"] == q_mcq.id)
    assert "correct_answer" not in mcq_item
    assert mcq_item["explanation"] is None
    assert mcq_item["correct"] is None

    # 5) Once instructor releases results (or window closes), answer key is returned
    exam.results_released = True
    db.session.commit()
    r_res_rel = client.get(f"/api/student/exams/{exam.id}/result", headers=hdr_stud)
    assert r_res_rel.status_code == 200
    rel_data = r_res_rel.get_json()
    assert rel_data["answers_released"] is True
    mcq_item_rel = next(item for item in rel_data["review"] if item["id"] == q_mcq.id)
    assert mcq_item_rel["correct_answer"] == "1"
    assert mcq_item_rel["explanation"] == "Basic arithmetic"
    assert mcq_item_rel["correct"] is True


def test_grade_integrity_and_instructor_section_scoping(app_ctx):
    _, client = app_ctx
    from app.services.grading_service import sync_student_experiment_grade

    inst = _make_inst("Grade Inst")
    instr_a, _, hdr_instr_a = _make_user("instructor", inst.id, "Instr A")
    instr_b, _, _ = _make_user("instructor", inst.id, "Instr B")
    stud_a, _, _ = _make_user("student", inst.id, "Stud A")
    stud_b, _, _ = _make_user("student", inst.id, "Stud B")
    _, _, batch, subj = _make_section_graph(inst)

    sec_a = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="Sec A", max_students=30)
    sec_b = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="Sec B", max_students=30)
    db.session.add_all([sec_a, sec_b])
    db.session.flush()
    db.session.add_all([
        SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec_a.id, subject_id=subj.id, instructor_id=instr_a.id),
        SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec_b.id, subject_id=subj.id, instructor_id=instr_b.id),
        SectionStudent(section_id=sec_a.id, student_id=stud_a.id),
        SectionStudent(section_id=sec_b.id, student_id=stud_b.id),
    ])
    exp = Experiment(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        subject_id=subj.id,
        instructor_id=instr_a.id,
        exp_number=1,
        title="Sorting",
        problem_statement="Sort an array",
        is_published=True,
    )
    db.session.add(exp)
    db.session.flush()

    # Attempt 1: low score (40%), high quality ('A' = 100)
    att1 = CodeAttempt(
        id=str(uuid.uuid4()), student_id=stud_a.id, experiment_id=exp.id, attempt_number=1,
        language="python", files={"main.py": "pass"}, weighted_score=40.0,
        quality_grade="A", is_final_submission=True,
    )
    # Attempt 2: high score (90%), medium quality ('C' = 60)
    att2 = CodeAttempt(
        id=str(uuid.uuid4()), student_id=stud_a.id, experiment_id=exp.id, attempt_number=2,
        language="python", files={"main.py": "print(1)"}, weighted_score=90.0,
        quality_grade="C", is_final_submission=True,
    )
    att_b = CodeAttempt(
        id=str(uuid.uuid4()), student_id=stud_b.id, experiment_id=exp.id, attempt_number=1,
        language="python", files={"main.py": "print(2)"}, weighted_score=80.0,
        quality_grade="B", is_final_submission=True,
    )
    db.session.add_all([att1, att2, att_b])
    db.session.commit()

    # 1) code_quality_grade must bind to best_attempt (att2 -> 60.0), NOT cherry-pick att1's 100.0
    g_a = sync_student_experiment_grade(stud_a.id, exp.id)
    assert g_a.source_attempt_id == att2.id
    assert g_a.auto_grade == 90.0
    assert g_a.code_quality_grade == 70.0

    # 2) Manual override must survive subsequent auto-sync
    g_a = sync_student_experiment_grade(stud_a.id, exp.id, component_scores={"code_quality": 85.0})
    assert g_a.code_quality_grade == 85.0
    assert "code_quality" in (g_a.overridden_components or [])
    g_a_resync = sync_student_experiment_grade(stud_a.id, exp.id)
    assert g_a_resync.code_quality_grade == 85.0

    # 3) Instructor A cannot see Sec B in subject_grade_summary or list_submissions, nor grade Stud B
    r_sum_b = client.get(f"/api/instructor/subjects/{subj.id}/grade-summary?section_id={sec_b.id}", headers=hdr_instr_a)
    assert r_sum_b.status_code == 403

    r_sum_all = client.get(f"/api/instructor/subjects/{subj.id}/grade-summary", headers=hdr_instr_a)
    assert r_sum_all.status_code == 200
    sum_student_ids = {row["student_id"] for row in r_sum_all.get_json().get("students", [])}
    assert stud_a.id in sum_student_ids
    assert stud_b.id not in sum_student_ids

    r_sub_b = client.get(f"/api/instructor/submissions/{exp.id}?section_id={sec_b.id}", headers=hdr_instr_a)
    assert r_sub_b.status_code == 403

    r_sub_all = client.get(f"/api/instructor/submissions/{exp.id}", headers=hdr_instr_a)
    assert r_sub_all.status_code == 200
    sub_student_ids = {row["student_id"] for row in r_sub_all.get_json().get("submissions", [])}
    assert stud_b.id not in sub_student_ids

    r_save_b = client.post(
        "/api/instructor/grades",
        json={"student_id": stud_b.id, "experiment_id": exp.id, "manual_grade": 95},
        headers=hdr_instr_a,
    )
    assert r_save_b.status_code == 403


def test_publishing_prelab_access_and_server_side_quiz_timing(app_ctx):
    _, client = app_ctx
    inst = _make_inst("Pub Inst")
    instr, _, hdr_instr = _make_user("instructor", inst.id, "Instr")
    stud, _, hdr_stud = _make_user("student", inst.id, "Stud")
    _, _, batch, subj = _make_section_graph(inst)
    sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="A", max_students=30)
    db.session.add(sec)
    db.session.flush()
    db.session.add(SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=instr.id))
    db.session.add(SectionStudent(section_id=sec.id, student_id=stud.id))

    # 1) Blank graded experiment cannot be published
    blank_exp = Experiment(
        id=str(uuid.uuid4()), institution_id=inst.id, subject_id=subj.id, instructor_id=instr.id,
        exp_number=1, title="Blank Lab", is_published=False,
    )
    db.session.add(blank_exp)
    db.session.commit()

    r_pub_blank = client.put(
        f"/api/instructor/experiments/{blank_exp.id}",
        json={"is_published": True},
        headers=hdr_instr,
    )
    assert r_pub_blank.status_code == 400

    # 2) Unpublished or upcoming experiment blocks direct quiz module access
    mod = ContentModule(
        id=str(uuid.uuid4()),
        experiment_id=blank_exp.id,
        module_type="quiz",
        title="Pre-Lab Quiz",
        display_order=1,
        content_data={"title": "Pre-Lab Quiz", "time_limit_minutes": 1, "max_attempts": 0, "cooldown_minutes": 0},
    )
    db.session.add(mod)
    db.session.flush()
    q = QuizQuestion(
        id=str(uuid.uuid4()), module_id=mod.id, question_text="1+1?",
        options=["1", "2", "3", "4"], correct_answer="B", points=1,
    )
    db.session.add(q)
    db.session.commit()

    assert client.get(f"/api/student/prelab/{mod.id}/quiz/start", headers=hdr_stud).status_code == 403

    # Publish with future available_from -> still blocked (upcoming)
    blank_exp.rubric_test_cases = 0
    blank_exp.available_from = datetime.utcnow() + timedelta(days=2)
    db.session.commit()
    r_pub_ok = client.put(f"/api/instructor/experiments/{blank_exp.id}", json={"is_published": True}, headers=hdr_instr)
    assert r_pub_ok.status_code == 200
    assert client.get(f"/api/student/prelab/{mod.id}/quiz/start", headers=hdr_stud).status_code == 403

    # Open window -> submit without starting must fail (400); starting sets server quiz_started_at
    blank_exp.available_from = datetime.utcnow() - timedelta(hours=1)
    db.session.commit()

    r_sub_unstarted = client.post(
        f"/api/student/prelab/{mod.id}/quiz/submit",
        json={"answers": {q.id: "B"}, "started_at": datetime.utcnow().isoformat() + "Z"},
        headers=hdr_stud,
    )
    assert r_sub_unstarted.status_code == 400

    # max_attempts=0 (unlimited) must allow starting!
    r_qstart = client.get(f"/api/student/prelab/{mod.id}/quiz/start", headers=hdr_stud)
    assert r_qstart.status_code == 200

    # Backdate server quiz_started_at by 120s and try forging a fresh client started_at -> 403 timed_out
    cp = ContentProgress.query.filter_by(student_id=stud.id, module_id=mod.id).first()
    assert cp is not None and cp.quiz_started_at is not None
    cp.quiz_started_at = datetime.utcnow() - timedelta(seconds=120)
    db.session.commit()

    r_sub_late = client.post(
        f"/api/student/prelab/{mod.id}/quiz/submit",
        json={"answers": {q.id: "B"}, "started_at": datetime.utcnow().isoformat() + "Z"},
        headers=hdr_stud,
    )
    assert r_sub_late.status_code == 403
    assert r_sub_late.get_json()["timed_out"] is True


def test_enrollment_capacity_secondary_preservation_and_instructor_quota(app_ctx):
    _, client = app_ctx
    inst = _make_inst("Quota Inst", custom_limits={"instructors_limit": 1, "students_limit": 20})
    admin, _, hdr_admin = _make_user("institution_admin", inst.id, "Admin")
    _instr1, _, _ = _make_user("instructor", inst.id, "Existing Instr")  # fills the 1 instructor seat
    s1, _, _ = _make_user("student", inst.id, "Stud 1")
    s2, _, _ = _make_user("student", inst.id, "Stud 2")
    _, _, batch, _ = _make_section_graph(inst)

    sec_full = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="FullSec", max_students=1)
    sec_extra = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="ExtraSec", max_students=10)
    db.session.add_all([sec_full, sec_extra])
    db.session.flush()
    db.session.add(SectionStudent(section_id=sec_full.id, student_id=s1.id))
    db.session.commit()

    # 1) Create student into full section -> 409 and no orphaned user created
    r_create_full = client.post(
        "/api/institution/users",
        json={"email": "overflow@nexlab.test", "full_name": "Overflow", "role": "student", "section_id": sec_full.id},
        headers=hdr_admin,
    )
    assert r_create_full.status_code == 409
    assert User.query.filter_by(email="overflow@nexlab.test").first() is None

    # 2) PATCH user into full section -> 409
    r_patch_full = client.patch(
        f"/api/institution/users/{s2.id}",
        json={"section_id": sec_full.id},
        headers=hdr_admin,
    )
    assert r_patch_full.status_code == 409

    # 3) Bulk section_assign into full section -> 409
    r_bulk_full = client.post(
        "/api/institution/users/bulk-action",
        json={"action": "section_assign", "user_ids": [s2.id], "section_id": sec_full.id},
        headers=hdr_admin,
    )
    assert r_bulk_full.status_code == 409

    # 4) Updating s1 to add sec_extra preserves existing sec_full membership!
    r_patch_add = client.patch(
        f"/api/institution/users/{s1.id}",
        json={"section_id": sec_extra.id},
        headers=hdr_admin,
    )
    assert r_patch_add.status_code == 200
    s1_secs = {r.section_id for r in SectionStudent.query.filter_by(student_id=s1.id).all()}
    assert s1_secs == {sec_full.id, sec_extra.id}

    # 5) Role change to instructor blocked by instructor_headroom (403)
    r_role_blocked = client.patch(
        f"/api/institution/users/{s1.id}/role",
        json={"role": "instructor"},
        headers=hdr_admin,
    )
    assert r_role_blocked.status_code == 403

    # 6) Role change away from student (to institution_admin) clears SectionStudent memberships
    r_role_admin = client.patch(
        f"/api/institution/users/{s1.id}/role",
        json={"role": "institution_admin"},
        headers=hdr_admin,
    )
    assert r_role_admin.status_code == 200
    assert SectionStudent.query.filter_by(student_id=s1.id).count() == 0

    # 7) Bulk CSV upload enforces instructor_quota
    csv_bytes = b"email,full_name,role\ninstr.over@nexlab.test,Over Instr,instructor\nstud.ok@nexlab.test,Ok Stud,student\n"
    r_csv = client.post(
        "/api/institution/users/bulk-upload",
        data={"file": (io.BytesIO(csv_bytes), "users.csv")},
        content_type="multipart/form-data",
        headers=hdr_admin,
    )
    assert r_csv.status_code == 201
    csv_data = r_csv.get_json()
    assert csv_data["created"] == 1
    assert "instr.over@nexlab.test" in csv_data.get("rejected_over_limit", [])
