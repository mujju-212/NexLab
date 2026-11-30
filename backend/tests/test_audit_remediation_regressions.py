"""Comprehensive regression test suite verifying all 15 audit remediation fixes."""
import os
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta

import pytest

# Isolate completely on a fresh temporary SQLite DB — never touch live PostgreSQL
_TEST_DB_PATH = f"/tmp/nexlab_audit_regressions_{os.getpid()}.db"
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
from app.models.academic import (
    AcademicYear,
    Department,
    Batch,
    Section,
    SectionSubject,
    SectionStudent,
)
from app.models.subject import Subject
from app.models.experiment import Experiment, ContentModule, ContentProgress
from app.models.submission import CodeAttempt
from app.models.grading import Grade
from app.models.exam import Exam, ExamQuestion, ExamAttempt
from app.models.session import LabSession, SessionAttendance
from app.models.platform_ops import PlatformIncident
from app.models.creator import PersonalCourse, PersonalCourseLesson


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


def _seed_tenant(slug_prefix="reg"):
    inst = Institution(
        id=str(uuid.uuid4()),
        name=f"Inst {slug_prefix}",
        code=f"{slug_prefix[:6]}_{uuid.uuid4().hex[:6]}",
        is_active=True,
    )
    db.session.add(inst)
    db.session.flush()

    yr = AcademicYear(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        year_label="2025-2026",
        is_active=True,
    )
    dept = Department(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        name="CS",
        code=f"CS{uuid.uuid4().hex[:3]}",
    )
    db.session.add_all([yr, dept])
    db.session.flush()

    batch = Batch(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        department_id=dept.id,
        year_id=yr.id,
        name="Batch A",
    )
    db.session.add(batch)
    db.session.flush()

    sec_a = Section(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        batch_id=batch.id,
        name="Sec A",
    )
    sec_b = Section(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        batch_id=batch.id,
        name="Sec B",
    )
    subj = Subject(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        department_id=dept.id,
        name="DSA",
        code=f"CS{uuid.uuid4().hex[:4]}",
    )
    db.session.add_all([sec_a, sec_b, subj])
    db.session.flush()

    admin = User(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        email=f"admin_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x",
        full_name="Inst Admin",
        role="institution_admin",
        is_active=True,
    )
    instr_a = User(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        email=f"insta_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x",
        full_name="Prof A",
        role="instructor",
        is_active=True,
    )
    instr_b = User(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        email=f"instb_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x",
        full_name="Prof B",
        role="instructor",
        is_active=True,
    )
    stu_a = User(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        email=f"stua_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x",
        full_name="Student A",
        role="student",
        is_active=True,
    )
    stu_b = User(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        email=f"stub_{uuid.uuid4().hex[:6]}@t.io",
        password_hash="x",
        full_name="Student B",
        role="student",
        is_active=True,
    )
    db.session.add_all([admin, instr_a, instr_b, stu_a, stu_b])
    db.session.flush()

    ss_a = SectionSubject(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        section_id=sec_a.id,
        subject_id=subj.id,
        instructor_id=instr_a.id,
    )
    ss_b = SectionSubject(
        id=str(uuid.uuid4()),
        institution_id=inst.id,
        section_id=sec_b.id,
        subject_id=subj.id,
        instructor_id=instr_b.id,
    )
    enr_a = SectionStudent(section_id=sec_a.id, student_id=stu_a.id)
    enr_b = SectionStudent(section_id=sec_b.id, student_id=stu_b.id)
    db.session.add_all([ss_a, ss_b, enr_a, enr_b])
    db.session.commit()
    return {
        "inst": inst,
        "subj": subj,
        "sec_a": sec_a,
        "sec_b": sec_b,
        "ss_a": ss_a,
        "ss_b": ss_b,
        "admin": admin,
        "instr_a": instr_a,
        "instr_b": instr_b,
        "stu_a": stu_a,
        "stu_b": stu_b,
    }


def _make_experiment(t, **overrides):
    defaults = dict(
        id=str(uuid.uuid4()),
        institution_id=t["inst"].id,
        subject_id=t["subj"].id,
        instructor_id=t["instr_a"].id,
        exp_number=1,
        title=f"Exp {uuid.uuid4().hex[:6]}",
        is_published=True,
        delivery_mode="lab",
    )
    defaults.update(overrides)
    exp = Experiment(**defaults)
    db.session.add(exp)
    db.session.commit()
    return exp


# 1. AdmissionControl saturation (no deadlock) & accurate queued_runs
def test_admission_control_saturation_no_deadlock_and_accurate_queue_count():
    from app.exec_engine.admission import AdmissionControl, AdmissionError

    ac = AdmissionControl(max_concurrent=1, queue_max=1, per_user=2, wait_timeout=1)

    active_entered = threading.Event()
    release_active = threading.Event()
    queued_done = threading.Event()
    queued_err = []

    def worker_active():
        with ac.acquire("u1"):
            active_entered.set()
            release_active.wait(timeout=5)

    def worker_queued():
        try:
            with ac.acquire("u2"):
                pass
        except AdmissionError as exc:
            queued_err.append(exc)
        finally:
            queued_done.set()

    t1 = threading.Thread(target=worker_active)
    t1.start()
    assert active_entered.wait(timeout=2), "Worker 1 failed to acquire active slot"

    # With 1 active job and 0 waiting, queued_runs must be 0 (not 1)
    st = ac.stats()
    assert st["active_runs"] == 1
    assert st["queued_runs"] == 0

    t2 = threading.Thread(target=worker_queued)
    t2.start()
    # Wait until worker 2 has entered the queue
    deadline = time.monotonic() + 2.0
    while ac.stats()["queued_runs"] < 1 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert ac.stats()["queued_runs"] == 1

    # 3rd acquire must immediately raise AdmissionError(retry_after=10) without deadlocking
    t0 = time.monotonic()
    with pytest.raises(AdmissionError) as exc_info:
        with ac.acquire("u3"):
            pass
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0, f"Saturation check took too long ({elapsed:.3f}s) — possible deadlock"
    assert exc_info.value.retry_after == 10

    release_active.set()
    t1.join(timeout=3)
    t2.join(timeout=3)
    assert queued_done.is_set()
    assert ac.stats()["active_runs"] == 0
    assert ac.stats()["queued_runs"] == 0


# 2. local_fallback_enabled blocked in production
def test_local_fallback_blocked_in_production(monkeypatch):
    from app.exec_engine.availability import local_fallback_enabled

    monkeypatch.setenv("NEXLAB_LOCAL_EXEC_FALLBACK", "true")
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.delenv("APP_ENV", raising=False)
    assert local_fallback_enabled() is False

    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("APP_ENV", "production")
    assert local_fallback_enabled() is False

    monkeypatch.setenv("APP_ENV", "development")
    assert local_fallback_enabled() is True


# 3. Upload path canonicalization blocks directory traversal
def test_upload_path_canonicalization_blocks_traversal(client):
    res = client.get("/api/uploads/logos/../institutions/inst1/private/secret.png")
    assert res.status_code == 404


# 4. Incident dedup is tenant-scoped
def test_incident_dedup_is_tenant_scoped(app):
    from app.services.incidents import report_incident

    fp = f"shared_fp_{uuid.uuid4().hex[:8]}"
    with app.app_context():
        report_incident(
            source="docker_runner",
            title="Runner timeout",
            detail="Tenant A detail",
            severity="high",
            fingerprint=fp,
            metadata={"tenant": "A", "marker": "alpha"},
            institution_id="inst_a",
        )
        report_incident(
            source="docker_runner",
            title="Runner timeout",
            detail="Tenant B detail",
            severity="high",
            fingerprint=fp,
            metadata={"tenant": "B", "marker": "beta"},
            institution_id="inst_b",
        )

        rows_a = PlatformIncident.query.filter_by(institution_id="inst_a").all()
        rows_b = PlatformIncident.query.filter_by(institution_id="inst_b").all()
        assert len(rows_a) == 1
        assert len(rows_b) == 1
        assert rows_a[0].fingerprint != rows_b[0].fingerprint
        assert '"marker": "alpha"' in (rows_a[0].metadata_json or "")
        assert '"marker": "beta"' in (rows_b[0].metadata_json or "")


# 5. No duplicate Flask routes across blueprints
def test_no_duplicate_flask_routes(app):
    seen = {}
    duplicates = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        for method in (rule.methods or set()) - {"HEAD", "OPTIONS"}:
            key = (method, rule.rule)
            if key in seen:
                duplicates.append((method, rule.rule, seen[key], rule.endpoint))
            else:
                seen[key] = rule.endpoint

    assert not duplicates, f"Duplicate Flask routes found: {duplicates}"
    assert ("GET", "/api/institution/analytics/attendance") in seen
    assert ("GET", "/api/institution/analytics/attendance/summary") in seen


# 6. Locked grade not overwritten by _finalize_attempt
def test_locked_grade_not_overwritten_by_exam_finalize(app):
    from app.student.exams import _finalize_attempt

    with app.app_context():
        t = _seed_tenant("lock")
        exam = Exam(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            subject_id=t["subj"].id,
            created_by=t["instr_a"].id,
            title="Locked Grade Exam",
            exam_type="mcq",
            duration_minutes=30,
            is_published=True,
        )
        db.session.add(exam)
        db.session.flush()

        q = ExamQuestion(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            question_type="mcq",
            prompt="2 + 2?",
            options=["3", "4"],
            correct_answer="B",
            points=10.0,
        )
        db.session.add(q)
        db.session.flush()

        locked_grade = Grade(
            id=str(uuid.uuid4()),
            student_id=t["stu_a"].id,
            exam_id=exam.id,
            final_grade=37.0,
            auto_grade=37.0,
            is_locked=True,
        )
        db.session.add(locked_grade)
        db.session.flush()

        attempt = ExamAttempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=t["stu_a"].id,
            status="in_progress",
            started_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
        )
        db.session.add(attempt)
        db.session.commit()

        fin, err = _finalize_attempt(exam, attempt, {q.id: "B"})
        assert err is None
        assert fin is not None
        assert fin.score == 100.0

        db.session.refresh(locked_grade)
        assert locked_grade.final_grade == 37.0
        assert locked_grade.is_locked is True


# 7. Stale rubric code_quality_grade reset on new higher-scoring attempt with quality_grade=None
def test_stale_rubric_code_quality_reset_on_new_attempt(app):
    from app.services.grading_service import sync_student_experiment_grade

    with app.app_context():
        t = _seed_tenant("rubric")
        exp = _make_experiment(t, rubric_test_cases=60, rubric_code_quality=20, rubric_lab_report=20, rubric_viva=0, rubric_quiz=0)

        a1 = CodeAttempt(
            id=str(uuid.uuid4()),
            student_id=t["stu_a"].id,
            experiment_id=exp.id,
            attempt_number=1,
            files={"main": "print(1)"},
            language="python",
            test_cases_passed=5,
            test_cases_total=10,
            quality_grade="A",
            is_final_submission=True,
            submitted_at=datetime.utcnow() - timedelta(minutes=5),
        )
        db.session.add(a1)
        db.session.commit()

        g1 = sync_student_experiment_grade(student_id=t["stu_a"].id, experiment_id=exp.id)
        assert g1.code_quality_grade == 100.0

        a2 = CodeAttempt(
            id=str(uuid.uuid4()),
            student_id=t["stu_a"].id,
            experiment_id=exp.id,
            attempt_number=2,
            files={"main": "print(2)"},
            language="python",
            test_cases_passed=10,
            test_cases_total=10,
            quality_grade=None,
            is_final_submission=True,
            submitted_at=datetime.utcnow(),
        )
        db.session.add(a2)
        db.session.commit()

        g2 = sync_student_experiment_grade(student_id=t["stu_a"].id, experiment_id=exp.id)
        assert g2.source_attempt_id == a2.id
        assert g2.auto_grade == 100.0
        assert g2.code_quality_grade is None


# 8. Archived exam receipt visible to student who submitted
def test_archived_exam_receipt_visible_to_owner(app, client):
    with app.app_context():
        t = _seed_tenant("arch")
        exam = Exam(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            subject_id=t["subj"].id,
            created_by=t["instr_a"].id,
            title="Archived Exam",
            exam_type="mcq",
            duration_minutes=20,
            is_published=True,
            is_archived=True,
        )
        db.session.add(exam)
        db.session.flush()

        att = ExamAttempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=t["stu_a"].id,
            status="submitted",
            grading_status="graded",
            score=85.0,
            passed=True,
            total_points=8.5,
            max_points=10.0,
            started_at=datetime.utcnow() - timedelta(minutes=15),
            submitted_at=datetime.utcnow() - timedelta(minutes=5),
            answers={},
        )
        db.session.add(att)
        db.session.commit()
        exam_id = exam.id
        hdr = _hdr(app, t["stu_a"])

    # Before results_released=True, archived exam receipt is visible with score withheld
    res_hidden = client.get(f"/api/student/exams/{exam_id}/result", headers=hdr)
    assert res_hidden.status_code == 200
    assert res_hidden.get_json()["score"] is None

    with app.app_context():
        ex_obj = Exam.query.get(exam_id)
        ex_obj.results_released = True
        db.session.commit()

    res = client.get(f"/api/student/exams/{exam_id}/result", headers=hdr)
    assert res.status_code == 200
    body = res.get_json()
    assert body["score"] == 85.0


# 9. Cross-section exam live monitor and force-submit blocked
def test_cross_section_exam_monitor_and_force_submit_blocked(app, client):
    with app.app_context():
        t = _seed_tenant("xsec")
        exam = Exam(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            subject_id=t["subj"].id,
            created_by=t["instr_a"].id,
            title="Cross Section Exam",
            exam_type="mcq",
            duration_minutes=30,
            is_published=True,
        )
        db.session.add(exam)
        db.session.flush()

        att_b = ExamAttempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=t["stu_b"].id,
            status="in_progress",
            started_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
        )
        db.session.add(att_b)
        db.session.commit()
        exam_id = exam.id
        att_b_id = att_b.id
        stu_b_id = t["stu_b"].id
        hdr_a = _hdr(app, t["instr_a"])

    live_res = client.get(f"/api/instructor/exams/{exam_id}/live", headers=hdr_a)
    assert live_res.status_code == 200
    visible_ids = {s["student_id"] for s in live_res.get_json()["students"]}
    assert stu_b_id not in visible_ids

    fs_res = client.post(
        f"/api/instructor/exams/{exam_id}/force-submit",
        json={"attempt_id": att_b_id},
        headers=hdr_a,
    )
    assert fs_res.status_code == 403


# 10. Late lab submission and future exam run rejected
def test_late_lab_submission_and_future_exam_run_rejected(app, client, monkeypatch):
    import app.execution.routes as exec_routes

    monkeypatch.setattr(exec_routes, "execution_is_enabled", lambda: True)
    with app.app_context():
        t = _seed_tenant("win")
        PlatformConfig.set("code_execution_enabled", "true")
        closed_lab = _make_experiment(
            t,
            title="Closed Lab",
            exp_number=1,
            delivery_mode="lab",
            due_at=datetime.utcnow() - timedelta(hours=2),
        )
        future_exam = _make_experiment(
            t,
            title="Future Exam",
            exp_number=2,
            delivery_mode="exam",
            available_from=datetime.utcnow() + timedelta(days=2),
            due_at=datetime.utcnow() + timedelta(days=3),
        )
        closed_lab_id = closed_lab.id
        future_exam_id = future_exam.id
        hdr = _hdr(app, t["stu_a"])

    res_lab = client.post(
        "/api/execution/run",
        json={
            "experiment_id": closed_lab_id,
            "language": "python",
            "files": {"main": "print(1)"},
            "is_final_submission": True,
        },
        headers=hdr,
    )
    assert res_lab.status_code == 403

    res_exam = client.post(
        "/api/execution/run",
        json={
            "experiment_id": future_exam_id,
            "language": "python",
            "files": {"main": "print(1)"},
            "is_final_submission": False,
        },
        headers=hdr,
    )
    assert res_exam.status_code == 403


# 11. Timed quiz expiry consumes attempt and sets cooldown
def test_timed_quiz_expiry_consumes_attempt_and_sets_cooldown(app, client):
    with app.app_context():
        t = _seed_tenant("quiz")
        exp = _make_experiment(t, title="Timed Quiz Exp")
        mod = ContentModule(
            id=str(uuid.uuid4()),
            experiment_id=exp.id,
            module_type="quiz",
            title="Prelab Quiz",
            display_order=1,
            content_data={
                "time_limit_minutes": 1,
                "cooldown_minutes": 30,
                "max_attempts": 3,
                "pass_threshold": 70,
            },
        )
        db.session.add(mod)
        db.session.flush()

        prog = ContentProgress(
            student_id=t["stu_a"].id,
            module_id=mod.id,
            attempts=0,
            quiz_started_at=datetime.utcnow() - timedelta(minutes=5),
        )
        db.session.add(prog)
        db.session.commit()
        mod_id = mod.id
        stu_a_id = t["stu_a"].id
        hdr = _hdr(app, t["stu_a"])

    res = client.post(
        f"/api/student/prelab/{mod_id}/quiz/submit",
        json={"answers": {}},
        headers=hdr,
    )
    assert res.status_code == 403
    assert res.get_json().get("timed_out") is True

    with app.app_context():
        refreshed = ContentProgress.query.filter_by(student_id=stu_a_id, module_id=mod_id).first()
        assert refreshed.attempts == 1
        assert refreshed.last_attempt_at is not None
        assert refreshed.quiz_started_at is None


# 12. Manual grade update rolls back atomically on audit failure
def test_manual_grade_update_rolls_back_on_audit_failure(app, client, monkeypatch):
    import app.instructor.routes as instr_routes

    with app.app_context():
        t = _seed_tenant("audit")
        exp = _make_experiment(t, title="Audit Rollback Exp")
        grade = Grade(
            id=str(uuid.uuid4()),
            student_id=t["stu_a"].id,
            experiment_id=exp.id,
            manual_grade=50.0,
            final_grade=50.0,
            is_locked=False,
        )
        db.session.add(grade)
        db.session.commit()
        grade_id = grade.id
        exp_id = exp.id
        stu_a_id = t["stu_a"].id
        hdr = _hdr(app, t["instr_a"])

    def _boom(*args, **kwargs):
        raise RuntimeError("audit db down")

    monkeypatch.setattr(instr_routes, "write_audit", _boom)

    # Note: manual grade upsert endpoint in app/instructor/routes.py is POST /api/instructor/grades
    res = client.post(
        "/api/instructor/grades",
        json={
            "student_id": stu_a_id,
            "experiment_id": exp_id,
            "manual_grade": 99.0,
        },
        headers=hdr,
    )
    assert res.status_code == 500

    with app.app_context():
        refreshed = db.session.get(Grade, grade_id)
        assert refreshed.manual_grade == 50.0
        assert refreshed.final_grade == 50.0


# 13. Creator workspace strict publish validation and revision fetch
def test_creator_workspace_strict_publish_validation_and_revision_fetch(app, client):
    with app.app_context():
        t = _seed_tenant("creator")
        user = t["stu_a"]

        # 1) Empty text lesson -> 400
        c1 = PersonalCourse(
            id=str(uuid.uuid4()),
            creator_user_id=user.id,
            title="Bad Text Course",
            slug=f"bad-text-{uuid.uuid4().hex[:6]}",
            status="draft",
            visibility="private",
            published_version=0,
        )
        db.session.add(c1)
        db.session.flush()
        db.session.add(PersonalCourseLesson(
            id=str(uuid.uuid4()),
            course_id=c1.id,
            title="Empty Text",
            lesson_type="text",
            content_markdown="   ",
            order_index=1,
        ))

        # 2) Bad simulation path '../bad' -> 400
        c2 = PersonalCourse(
            id=str(uuid.uuid4()),
            creator_user_id=user.id,
            title="Bad Sim Course",
            slug=f"bad-sim-{uuid.uuid4().hex[:6]}",
            status="draft",
            visibility="private",
            published_version=0,
        )
        db.session.add(c2)
        db.session.flush()
        db.session.add(PersonalCourseLesson(
            id=str(uuid.uuid4()),
            course_id=c2.id,
            title="Traversal Sim",
            lesson_type="simulation",
            simulation_path="../bad",
            order_index=1,
        ))

        # 3) Quiz with out-of-bounds answer -> 400
        c3 = PersonalCourse(
            id=str(uuid.uuid4()),
            creator_user_id=user.id,
            title="Bad Quiz Course",
            slug=f"bad-quiz-{uuid.uuid4().hex[:6]}",
            status="draft",
            visibility="private",
            published_version=0,
        )
        db.session.add(c3)
        db.session.flush()
        db.session.add(PersonalCourseLesson(
            id=str(uuid.uuid4()),
            course_id=c3.id,
            title="OOB Quiz",
            lesson_type="quiz",
            quiz_questions=[{"question": "Q1", "options": ["A", "B"], "answer": 5}],
            order_index=1,
        ))

        # 4) Valid course -> publish 201 and GET revisions/1 200 with snapshot
        c4 = PersonalCourse(
            id=str(uuid.uuid4()),
            creator_user_id=user.id,
            title="Valid Course",
            slug=f"valid-{uuid.uuid4().hex[:6]}",
            status="draft",
            visibility="private",
            published_version=0,
        )
        db.session.add(c4)
        db.session.flush()
        db.session.add(PersonalCourseLesson(
            id=str(uuid.uuid4()),
            course_id=c4.id,
            title="Good Text",
            lesson_type="text",
            content_markdown="# Hello\nValid lesson content.",
            order_index=1,
        ))
        db.session.commit()
        c1_id, c2_id, c3_id, c4_id = c1.id, c2.id, c3.id, c4.id
        hdr = _hdr(app, user)

    assert client.post(f"/api/practice/creator/courses/{c1_id}/publish", headers=hdr).status_code == 400
    assert client.post(f"/api/practice/creator/courses/{c2_id}/publish", headers=hdr).status_code == 400
    assert client.post(f"/api/practice/creator/courses/{c3_id}/publish", headers=hdr).status_code == 400

    pub_res = client.post(f"/api/practice/creator/courses/{c4_id}/publish", headers=hdr)
    assert pub_res.status_code == 201

    rev_res = client.get(f"/api/practice/creator/courses/{c4_id}/revisions/1", headers=hdr)
    assert rev_res.status_code == 200
    rev_body = rev_res.get_json()
    assert rev_body["revision"]["version_number"] == 1
    assert isinstance(rev_body["revision"].get("snapshot_json"), dict)


# 14. Invalid send_at in POST /api/institution/announcements returns 400 (not 500)
def test_parse_iso_to_utc_invalid_returns_400(app, client):
    with app.app_context():
        t = _seed_tenant("ann")
        hdr = _hdr(app, t["admin"])

    res = client.post(
        "/api/institution/announcements",
        json={
            "title": "Bad Schedule",
            "body": "Testing invalid ISO date",
            "status": "scheduled",
            "send_at": "not-a-valid-iso-date",
        },
        headers=hdr,
    )
    assert res.status_code == 400


# 15. Heartbeat without joined_at or on an expired/ended session does not increment total_time_seconds
def test_heartbeat_without_admission_or_join_rejected(app, monkeypatch):
    import app.sockets.events as sock_events

    with app.app_context():
        t = _seed_tenant("hb")
        exp = _make_experiment(t, title="HB Exp")

        # Active session where student has NO joined_at
        sess_active = LabSession(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            section_subject_id=t["ss_a"].id,
            experiment_id=exp.id,
            title="Active HB Session",
            scheduled_at=datetime.utcnow(),
            duration_minutes=60,
            status="active",
        )
        # Ended/expired session where student has joined_at
        sess_ended = LabSession(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            section_subject_id=t["ss_a"].id,
            experiment_id=exp.id,
            title="Ended HB Session",
            scheduled_at=datetime.utcnow() - timedelta(hours=2),
            duration_minutes=60,
            status="ended",
        )
        db.session.add_all([sess_active, sess_ended])
        db.session.flush()

        att_no_join = SessionAttendance(
            session_id=sess_active.id,
            student_id=t["stu_a"].id,
            joined_at=None,
            total_time_seconds=0,
        )
        att_ended = SessionAttendance(
            session_id=sess_ended.id,
            student_id=t["stu_a"].id,
            joined_at=datetime.utcnow() - timedelta(minutes=10),
            total_time_seconds=0,
        )
        db.session.add_all([att_no_join, att_ended])
        db.session.commit()

        sock_events._LAST_HEARTBEAT.clear()
        monkeypatch.setattr(
            sock_events,
            "_get_live_socket_user",
            lambda: {
                "user_id": t["stu_a"].id,
                "role": "student",
                "institution_id": t["inst"].id,
                "full_name": t["stu_a"].full_name,
            },
        )
        monkeypatch.setattr(
            "app.services.session_utils.evaluate_student_session_admission",
            lambda sess, uid, mint_token=False: {"was_removed": False, "allowed": True},
        )

        # Case A: active session but joined_at is None
        sock_events.handle_heartbeat({"session_id": sess_active.id, "elapsed_seconds": 30})
        db.session.refresh(att_no_join)
        assert (att_no_join.total_time_seconds or 0) == 0

        # Case B: ended/expired session even with joined_at set
        sock_events.handle_heartbeat({"session_id": sess_ended.id, "elapsed_seconds": 30})
        db.session.refresh(att_ended)
        assert (att_ended.total_time_seconds or 0) == 0


def test_w4b_exam_attempts_cross_section_scoping(app, client):
    """Instructor must only see attempts & counts for students in their assigned section."""
    with app.app_context():
        t = _seed_tenant("w4b_exam")
        exam = Exam(
            id=str(uuid.uuid4()),
            institution_id=t["inst"].id,
            subject_id=t["subj"].id,
            created_by=t["instr_a"].id,
            title="W4B Scoped Exam",
            exam_type="mixed",
            duration_minutes=30,
            is_published=True,
        )
        db.session.add(exam)
        db.session.flush()
        att_a = ExamAttempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=t["stu_a"].id,
            status="submitted",
            score=85.0,
            started_at=datetime.utcnow() - timedelta(minutes=20),
            submitted_at=datetime.utcnow() - timedelta(minutes=5),
        )
        att_b = ExamAttempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=t["stu_b"].id,
            status="submitted",
            score=90.0,
            started_at=datetime.utcnow() - timedelta(minutes=20),
            submitted_at=datetime.utcnow() - timedelta(minutes=5),
        )
        db.session.add_all([att_a, att_b])
        db.session.commit()
        exam_id = exam.id
        subj_id = t["subj"].id
        stu_a_id = t["stu_a"].id
        stu_b_id = t["stu_b"].id
        hdr = _hdr(app, t["instr_a"])

    # instr_a is assigned to sec_a (stu_a only)
    r_list = client.get(
        f"/api/instructor/exams?subject_id={subj_id}",
        headers=hdr,
    )
    assert r_list.status_code == 200
    row = next(e for e in r_list.get_json()["exams"] if e["id"] == exam_id)
    assert row["attempt_count"] == 1

    r_get = client.get(f"/api/instructor/exams/{exam_id}", headers=hdr)
    assert r_get.status_code == 200
    assert r_get.get_json()["exam"]["attempt_count"] == 1

    r_att = client.get(f"/api/instructor/exams/{exam_id}/attempts", headers=hdr)
    assert r_att.status_code == 200
    sids = {a["student_id"] for a in r_att.get_json()["attempts"]}
    assert sids == {stu_a_id}
    assert stu_b_id not in sids


def test_w4b_student_coding_submit_closed_window(app, client):
    """Alternate coding submission path must reject closed experiment windows with 403."""
    with app.app_context():
        t = _seed_tenant("w4b_win")
        exp = _make_experiment(
            t,
            exp_number=94,
            title="W4B Closed Window Exp",
            due_at=datetime.utcnow() - timedelta(hours=2),
        )
        mod = ContentModule(
            id=str(uuid.uuid4()),
            experiment_id=exp.id,
            module_type="assign",
            title="Closed Coding Module",
            display_order=1,
            content_data={"language": "python", "test_cases": [{"input": "", "expected": "ok"}]},
        )
        db.session.add(mod)
        db.session.commit()
        mod_id = mod.id
        hdr = _hdr(app, t["stu_a"])

    r = client.post(
        f"/api/student/prelab/{mod_id}/assignment/submit",
        headers=hdr,
        json={"code": "print('ok')", "language": "python"},
    )
    assert r.status_code == 403
    assert "closed" in (r.get_json() or {}).get("error", "").lower()


def test_w4b_institution_watch_threshold_default_35():
    """Verify institution students_at_risk defaults watch threshold to 35.0."""
    src_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "app", "institution", "routes.py")
    )
    with open(src_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "bands_cfg.get('watch', 35.0)" in src
    assert "bands_cfg.get('watch', 30.0)" not in src


def test_w4b_creator_order_index_rejects_bool(app, client):
    """creator_add_lesson and creator_update_lesson must reject boolean order_index."""
    with app.app_context():
        t = _seed_tenant("w4b_bool")
        hdr = _hdr(app, t["stu_a"])

    r_course = client.post(
        "/api/practice/creator/courses",
        headers=hdr,
        json={"title": "W4B Bool Order Course", "language": "python"},
    )
    assert r_course.status_code == 201
    cid = r_course.get_json()["course"]["id"]

    r_add_bool = client.post(
        f"/api/practice/creator/courses/{cid}/lessons",
        headers=hdr,
        json={"title": "Bad Bool Lesson", "lesson_type": "code", "order_index": True},
    )
    assert r_add_bool.status_code == 400

    r_add_ok = client.post(
        f"/api/practice/creator/courses/{cid}/lessons",
        headers=hdr,
        json={"title": "Good Lesson", "lesson_type": "code", "order_index": 1},
    )
    assert r_add_ok.status_code == 201
    lid = r_add_ok.get_json()["lesson"]["id"]

    r_upd_bool = client.put(
        f"/api/practice/creator/courses/{cid}/lessons/{lid}",
        headers=hdr,
        json={"order_index": False},
    )
    assert r_upd_bool.status_code == 400
