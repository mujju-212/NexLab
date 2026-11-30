"""
Phase 4 Regression Suite — Track C2: Instructor Workflows, Validation Bounds, Interventions & Subject Duplication/Deletion.

Runs against the live PostgreSQL instance with deterministic self-cleaning fixtures.
"""
import os
import uuid
from datetime import datetime, timedelta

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


def _cleanup_fixture_data(inst_ids: list[str], user_ids: list[str]) -> None:
    db.session.rollback()
    if user_ids:
        Notification.query.filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
    if user_ids or inst_ids:
        conds = []
        if user_ids:
            conds.append(AuditLog.actor_id.in_(user_ids))
        if inst_ids:
            conds.append(AuditLog.institution_id.in_(inst_ids))
        AuditLog.query.filter(db.or_(*conds)).delete(synchronize_session=False)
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
def workflow_env(app_ctx):
    tag = uuid.uuid4().hex[:8]
    pw_hash = bcrypt.hashpw(b"TestPass123!", bcrypt.gensalt()).decode()

    inst = Institution(name=f"P4 Workflow Inst {tag}", code=f"P4W{tag[:5].upper()}")
    db.session.add(inst)
    db.session.flush()

    dept = Department(institution_id=inst.id, name="Computer Science", code="CS")
    db.session.add(dept)
    db.session.flush()

    instructor = User(
        institution_id=inst.id,
        email=f"p4_wf_instr_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Workflow Instructor",
        role="instructor",
        department_id=dept.id,
        is_active=True,
    )
    stu1 = User(
        institution_id=inst.id,
        email=f"p4_wf_stu1_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Student One",
        role="student",
        department_id=dept.id,
        is_active=True,
    )
    stu2 = User(
        institution_id=inst.id,
        email=f"p4_wf_stu2_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Student Two",
        role="student",
        department_id=dept.id,
        is_active=True,
    )
    outsider = User(
        institution_id=inst.id,
        email=f"p4_wf_out_{tag}@example.test",
        password_hash=pw_hash,
        full_name="P4 Outsider Student",
        role="student",
        department_id=dept.id,
        is_active=True,
    )
    db.session.add_all([instructor, stu1, stu2, outsider])
    db.session.flush()

    ay = AcademicYear(institution_id=inst.id, year_label=f"2026-27-{tag[:4]}")
    db.session.add(ay)
    db.session.flush()

    batch = Batch(institution_id=inst.id, year_id=ay.id, name="Batch A", department_id=dept.id)
    db.session.add(batch)
    db.session.flush()

    section = Section(institution_id=inst.id, batch_id=batch.id, name="Sec A")
    db.session.add(section)
    db.session.flush()

    subj = Subject(institution_id=inst.id, department_id=dept.id, name="Data Structures", code=f"DS{tag[:4].upper()}")
    db.session.add(subj)
    db.session.flush()

    ss = SectionSubject(
        institution_id=inst.id,
        section_id=section.id,
        subject_id=subj.id,
        instructor_id=instructor.id,
    )
    db.session.add(ss)
    db.session.add_all([
        SectionStudent(section_id=section.id, student_id=stu1.id),
        SectionStudent(section_id=section.id, student_id=stu2.id),
    ])
    db.session.flush()

    exp = Experiment(
        institution_id=inst.id,
        subject_id=subj.id,
        instructor_id=instructor.id,
        exp_number=1,
        title="Binary Search Lab",
    )
    db.session.add(exp)
    db.session.flush()

    tc = TestCase(experiment_id=exp.id, input_data="5\n1 2 3 4 5\n3", expected_output="2", points_weight=1.0)
    db.session.add(tc)

    sched_session = LabSession(
        institution_id=inst.id,
        section_subject_id=ss.id,
        experiment_id=exp.id,
        title="Scheduled Lab 1",
        scheduled_at=datetime.utcnow() + timedelta(days=1),
        duration_minutes=90,
        status="scheduled",
    )
    active_session = LabSession(
        institution_id=inst.id,
        section_subject_id=ss.id,
        experiment_id=exp.id,
        title="Active Lab 2",
        scheduled_at=datetime.utcnow(),
        duration_minutes=90,
        status="active",
    )
    db.session.add_all([sched_session, active_session])
    db.session.flush()

    flag = PlagiarismFlag(
        institution_id=inst.id,
        experiment_id=exp.id,
        session_id=sched_session.id,
        student_a_id=stu1.id,
        student_b_id=stu2.id,
        similarity_pct=88.5,
        status="pending",
    )
    db.session.add(flag)
    db.session.commit()

    client = app_ctx.test_client()
    token = client.post(
        "/api/auth/login",
        json={"email": instructor.email, "password": "TestPass123!"},
    ).get_json()["token"]

    env = {
        "inst_ids": [inst.id],
        "user_ids": [instructor.id, stu1.id, stu2.id, outsider.id],
        "headers": {"Authorization": f"Bearer {token}"},
        "subj_id": subj.id,
        "exp_id": exp.id,
        "sched_session_id": sched_session.id,
        "active_session_id": active_session.id,
        "flag_id": flag.id,
        "stu1_id": stu1.id,
        "stu2_id": stu2.id,
        "outsider_id": outsider.id,
    }
    try:
        yield env
    finally:
        _cleanup_fixture_data(env["inst_ids"], env["user_ids"])


def test_review_flag_validation(app_ctx, workflow_env):
    client = app_ctx.test_client()
    h = workflow_env["headers"]
    fid = workflow_env["flag_id"]

    # Invalid status -> 400
    r_bad = client.patch(f"/api/instructor/plagiarism-flags/{fid}", json={"status": "ignored"}, headers=h)
    assert r_bad.status_code == 400

    # Valid statuses -> 200
    r_clr = client.patch(
        f"/api/instructor/plagiarism-flags/{fid}",
        json={"status": "cleared", "review_notes": "Boilerplate only"},
        headers=h,
    )
    assert r_clr.status_code == 200
    assert r_clr.get_json()["flag"]["status"] == "cleared"

    r_act = client.patch(
        f"/api/instructor/plagiarism-flags/{fid}",
        json={"status": "actioned", "review_notes": "Confirmed copy"},
        headers=h,
    )
    assert r_act.status_code == 200
    assert r_act.get_json()["flag"]["status"] == "actioned"


def test_add_test_case_validation(app_ctx, workflow_env):
    client = app_ctx.test_client()
    h = workflow_env["headers"]
    eid = workflow_env["exp_id"]

    # Bad shape -> 400
    r_shape = client.post(f"/api/instructor/experiments/{eid}/test-cases", json=["not-a-dict"], headers=h)
    assert r_shape.status_code == 400

    # Bad weight -> 400
    r_weight = client.post(
        f"/api/instructor/experiments/{eid}/test-cases",
        json={"input_data": "1", "expected_output": "1", "points_weight": "abc"},
        headers=h,
    )
    assert r_weight.status_code == 400

    # Valid -> 201
    r_ok = client.post(
        f"/api/instructor/experiments/{eid}/test-cases",
        json={"input_data": "2", "expected_output": "4", "points_weight": 2.5},
        headers=h,
    )
    assert r_ok.status_code == 201
    assert r_ok.get_json()["created"] == 1


def test_patch_session_bounds_and_active_guard(app_ctx, workflow_env):
    client = app_ctx.test_client()
    h = workflow_env["headers"]

    # Active session cannot be modified -> 400
    r_act = client.patch(
        f"/api/instructor/sessions/{workflow_env['active_session_id']}",
        json={"title": "Illegal Rename"},
        headers=h,
    )
    assert r_act.status_code == 400

    sid = workflow_env["sched_session_id"]
    # Out-of-range duration_minutes -> 400
    assert client.patch(f"/api/instructor/sessions/{sid}", json={"duration_minutes": 9999}, headers=h).status_code == 400
    assert client.patch(f"/api/instructor/sessions/{sid}", json={"duration_minutes": "abc"}, headers=h).status_code == 400
    # Out-of-range gate_score_threshold -> 400
    assert client.patch(f"/api/instructor/sessions/{sid}", json={"gate_score_threshold": 150}, headers=h).status_code == 400
    # Out-of-range late_join_window_min -> 400
    assert client.patch(f"/api/instructor/sessions/{sid}", json={"late_join_window_min": -5}, headers=h).status_code == 400

    # Valid update -> 200
    r_ok = client.patch(
        f"/api/instructor/sessions/{sid}",
        json={"title": "Updated Scheduled Lab", "duration_minutes": 120, "gate_score_threshold": 60, "late_join_window_min": 15},
        headers=h,
    )
    assert r_ok.status_code == 200
    assert r_ok.get_json()["session"]["duration_minutes"] == 120


def test_single_and_bulk_interventions_with_notifications(app_ctx, workflow_env):
    client = app_ctx.test_client()
    h = workflow_env["headers"]

    # Single intervention with notify_student=True
    r_one = client.post(
        "/api/instructor/interventions",
        json={
            "student_id": workflow_env["stu1_id"],
            "action_type": "talked_to_student",
            "note": "Please attend next lab",
            "notify_student": True,
            "notification_title": "Lab Check-in",
        },
        headers=h,
    )
    assert r_one.status_code == 201
    n1 = Notification.query.filter_by(user_id=workflow_env["stu1_id"], title="Lab Check-in").first()
    assert n1 is not None

    # Bulk validation: empty list -> 400
    assert client.post("/api/instructor/interventions/bulk", json={"student_ids": [], "action_type": "talked_to_student"}, headers=h).status_code == 400
    # Bulk validation: only outsider -> 403
    assert client.post(
        "/api/instructor/interventions/bulk",
        json={"student_ids": [workflow_env["outsider_id"]], "action_type": "talked_to_student"},
        headers=h,
    ).status_code == 403

    # Bulk valid with duplicate + outsider -> deduped & scoped
    r_bulk = client.post(
        "/api/instructor/interventions/bulk",
        json={
            "student_ids": [workflow_env["stu1_id"], workflow_env["stu1_id"], workflow_env["stu2_id"], workflow_env["outsider_id"]],
            "action_type": "talked_to_student",
            "note": "Attendance follow-up",
            "notify_student": True,
            "notification_title": "Bulk Follow-up",
        },
        headers=h,
    )
    assert r_bulk.status_code == 201
    body = r_bulk.get_json()
    assert body["created"] == 2
    assert body["skipped"] == 1
    n2 = Notification.query.filter_by(user_id=workflow_env["stu2_id"], title="Bulk Follow-up").first()
    assert n2 is not None


def test_subject_duplicate_and_delete_endpoints(app_ctx, workflow_env):
    client = app_ctx.test_client()
    h = workflow_env["headers"]

    # Original subject has lab sessions -> DELETE must return 409
    r_del_busy = client.delete(f"/api/instructor/subjects/{workflow_env['subj_id']}", headers=h)
    assert r_del_busy.status_code == 409

    # Duplicate subject -> 201 with cloned experiments
    r_dup = client.post(f"/api/instructor/subjects/{workflow_env['subj_id']}/duplicate", headers=h)
    assert r_dup.status_code == 201
    dup_data = r_dup.get_json()
    cloned_id = dup_data["subject"]["id"]
    assert dup_data["subject"]["name"].endswith("(Copy)")
    assert dup_data["experiments_cloned"] >= 1

    # Cloned subject has no lab sessions -> DELETE succeeds (200)
    r_del_copy = client.delete(f"/api/instructor/subjects/{cloned_id}", headers=h)
    assert r_del_copy.status_code == 200
