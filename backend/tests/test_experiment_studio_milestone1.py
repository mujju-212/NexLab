"""Milestone 1 regression tests: Experiment Studio metadata, checkpoint validation, and tenant-scoped responses."""
import os
import sys
import uuid
import bcrypt
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

from app import create_app
from app.extensions import db
from app.models.experiment import ContentProgress
from app.models import (
    AcademicYear,
    Batch,
    ContentModule,
    ContentPage,
    Department,
    Experiment,
    Institution,
    Section,
    SectionStudent,
    SectionSubject,
    Subject,
    User,
)


def _hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


@pytest.fixture
def m1_env(tmp_path):
    db_path = tmp_path / "m1_test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
    os.environ["TESTING"] = "1"
    os.environ["JWT_SECRET_KEY"] = "test-secret-m1"
    os.environ["DOCKER_RUNNER_ENABLED"] = "false"

    from app.config import config as app_config_map
    app_config_map["testing"].SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
    app_config_map["testing"].SQLALCHEMY_ENGINE_OPTIONS = {}
    app_config_map["testing"].RATELIMIT_ENABLED = False
    app = create_app("testing")

    with app.app_context():
        db.create_all()

        inst_a = Institution(id=str(uuid.uuid4()), name="Inst A", code="INSTA")
        inst_b = Institution(id=str(uuid.uuid4()), name="Inst B", code="INSTB")
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        ay_a = AcademicYear(id=str(uuid.uuid4()), institution_id=inst_a.id, year_label="2026-27", is_active=True)
        dept_a = Department(id=str(uuid.uuid4()), institution_id=inst_a.id, name="CS", code="CS")
        db.session.add_all([ay_a, dept_a])
        db.session.flush()

        batch_a = Batch(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            year_id=ay_a.id,
            department_id=dept_a.id,
            name="CSE 2026",
        )
        db.session.add(batch_a)
        db.session.flush()

        sec_a = Section(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            batch_id=batch_a.id,
            name="A",
        )
        subj_a = Subject(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            department_id=dept_a.id,
            name="Data Structures",
            code="CS201",
        )
        db.session.add_all([sec_a, subj_a])
        db.session.flush()

        pw_hash = _hash_pw("Pass@123")
        instructor = User(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            email="inst@insta.edu",
            full_name="Prof. Ada",
            password_hash=pw_hash,
            role="instructor",
            is_active=True,
        )
        enrolled_student = User(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            email="enrolled@insta.edu",
            full_name="Enrolled Student",
            password_hash=pw_hash,
            role="student",
            is_active=True,
        )
        unenrolled_student = User(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            email="unenrolled@insta.edu",
            full_name="Unenrolled Student",
            password_hash=pw_hash,
            role="student",
            is_active=True,
        )
        other_inst_student = User(
            id=str(uuid.uuid4()),
            institution_id=inst_b.id,
            email="external@instb.edu",
            full_name="External Student",
            password_hash=pw_hash,
            role="student",
            is_active=True,
        )
        db.session.add_all([instructor, enrolled_student, unenrolled_student, other_inst_student])
        db.session.flush()

        ss = SectionSubject(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            section_id=sec_a.id,
            subject_id=subj_a.id,
            instructor_id=instructor.id,
        )
        enroll = SectionStudent(
            student_id=enrolled_student.id,
            section_id=sec_a.id,
        )
        db.session.add_all([ss, enroll])
        db.session.commit()

        client = app.test_client()
        login_res = client.post("/api/auth/login", json={"email": "inst@insta.edu", "password": "Pass@123"})
        assert login_res.status_code == 200, login_res.get_json()
        login_body = login_res.get_json()
        token = login_body.get("access_token") or login_body.get("token")
        headers = {"Authorization": f"Bearer {token}"}

        yield {
            "app": app,
            "client": client,
            "headers": headers,
            "subject_id": subj_a.id,
            "instructor_id": instructor.id,
            "enrolled_student_id": enrolled_student.id,
            "unenrolled_student_id": unenrolled_student.id,
            "other_inst_student_id": other_inst_student.id,
        }

        db.session.remove()


def test_experiment_persists_prerequisites_outcomes_and_zero_pass_threshold(m1_env):
    client = m1_env["client"]
    headers = m1_env["headers"]

    res = client.post(
        "/api/instructor/experiments",
        headers=headers,
        json={
            "subject_id": m1_env["subject_id"],
            "exp_number": 1,
            "title": "Stack Implementation",
            "aim": "Build a fixed-size stack.",
            "prerequisites": "Arrays and functions",
            "learning_outcomes": "Implement O(1) push and pop.",
            "concept_tags": ["stacks", "arrays"],
            "allowed_languages": ["python"],
            "delivery_mode": "exam",
            "pass_threshold": 0,
            "time_limit_sec": 1800,
        },
    )
    assert res.status_code == 201, res.get_json()
    exp = res.get_json()["experiment"]
    assert exp["prerequisites"] == "Arrays and functions"
    assert exp["learning_outcomes"] == "Implement O(1) push and pop."
    assert exp["pass_threshold"] == 0

    exp_id = exp["id"]
    upd = client.put(
        f"/api/instructor/experiments/{exp_id}",
        headers=headers,
        json={
            "prerequisites": "Pointers and arrays",
            "learning_outcomes": "Analyze amortized complexity.",
            "pass_threshold": 0,
        },
    )
    assert upd.status_code == 200, upd.get_json()
    updated = upd.get_json()["experiment"]
    assert updated["prerequisites"] == "Pointers and arrays"
    assert updated["learning_outcomes"] == "Analyze amortized complexity."
    assert updated["pass_threshold"] == 0


def test_checkpoint_strict_integer_and_range_validation(m1_env):
    client = m1_env["client"]
    headers = m1_env["headers"]

    exp_res = client.post(
        "/api/instructor/experiments",
        headers=headers,
        json={
            "subject_id": m1_env["subject_id"],
            "exp_number": 2,
            "title": "Queue Lab",
            "concept_tags": ["queues"],
            "allowed_languages": ["python"],
        },
    )
    assert exp_res.status_code == 201
    exp_id = exp_res.get_json()["experiment"]["id"]

    for bad_payload in [
        {"title": "Bad bool weight", "weight": True},
        {"title": "Negative order", "order": -1},
        {"title": "Weight > 100", "weight": 150},
        {"title": "String order", "order": "two"},
    ]:
        r = client.post(f"/api/instructor/experiments/{exp_id}/checkpoints", headers=headers, json=bad_payload)
        assert r.status_code == 400, f"Expected 400 for {bad_payload}, got {r.status_code}"

    ok = client.post(
        f"/api/instructor/experiments/{exp_id}/checkpoints",
        headers=headers,
        json={"title": "Implement enqueue", "order": 1, "weight": 25, "is_gated": True},
    )
    assert ok.status_code == 201, ok.get_json()
    cp_id = ok.get_json()["checkpoint"]["id"]

    bad_patch = client.patch(
        f"/api/instructor/experiments/{exp_id}/checkpoints/{cp_id}",
        headers=headers,
        json={"weight": False},
    )
    assert bad_patch.status_code == 400

    good_patch = client.patch(
        f"/api/instructor/experiments/{exp_id}/checkpoints/{cp_id}",
        headers=headers,
        json={"order": 2, "weight": 0},
    )
    assert good_patch.status_code == 200
    assert good_patch.get_json()["checkpoint"]["order"] == 2
    assert good_patch.get_json()["checkpoint"]["weight"] == 0


def test_component_responses_scoped_to_enrolled_institution_students(m1_env):
    client = m1_env["client"]
    headers = m1_env["headers"]

    exp_res = client.post(
        "/api/instructor/experiments",
        headers=headers,
        json={
            "subject_id": m1_env["subject_id"],
            "exp_number": 3,
            "title": "Linked List Lab",
            "concept_tags": ["linked-list"],
            "allowed_languages": ["python"],
        },
    )
    assert exp_res.status_code == 201
    exp_id = exp_res.get_json()["experiment"]["id"]

    with m1_env["app"].app_context():
        page = ContentPage(id=str(uuid.uuid4()), experiment_id=exp_id, title="Page 1", display_order=0, is_live=True)
        mod = ContentModule(
            id=str(uuid.uuid4()),
            experiment_id=exp_id,
            page_id=page.id,
            module_type="quiz",
            title="Concept Check",
            display_order=0,
            content_data={"weight": 20},
        )
        db.session.add(page)
        db.session.flush()
        db.session.add(mod)
        db.session.flush()

        db.session.add_all([
            ContentProgress(
                student_id=m1_env["enrolled_student_id"],
                module_id=mod.id,
                completed=True,
                score=90.0,
                attempts=1,
                answers={"q1": "O(1)"},
            ),
            ContentProgress(
                student_id=m1_env["unenrolled_student_id"],
                module_id=mod.id,
                completed=True,
                score=100.0,
                attempts=1,
                answers={"q1": "O(n)"},
            ),
            ContentProgress(
                student_id=m1_env["other_inst_student_id"],
                module_id=mod.id,
                completed=True,
                score=100.0,
                attempts=1,
                answers={"q1": "O(log n)"},
            ),
        ])
        db.session.commit()

    resp = client.get(f"/api/instructor/experiments/{exp_id}/component-responses", headers=headers)
    assert resp.status_code == 200, resp.get_json()
    body = resp.get_json()
    assert body["enrolled_count"] == 1
    assert len(body["submissions"]) == 1
    assert len(body["modules"]) == 1
    mod_row = body["modules"][0]
    assert mod_row["completed_count"] == 1
    assert len(mod_row["responses"]) == 1
    assert mod_row["responses"][0]["student_id"] == m1_env["enrolled_student_id"]
    assert mod_row["responses"][0]["answers"] == {"q1": "O(1)"}
