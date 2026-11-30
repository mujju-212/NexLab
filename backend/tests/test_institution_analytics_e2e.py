import os
import sys
import uuid
from datetime import datetime, date, timedelta

import bcrypt
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession, SessionAttendance
from app.models.grading import Grade
from app.models.submission import CodeAttempt
from app.models.proctor_event import ProctorEvent
from app.models.ai_usage import AIUsageLog, AIPolicy
from app.analytics import freshness


@pytest.fixture
def analytics_env(tmp_path):
    db_file = tmp_path / "analytics_e2e.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["JWT_SECRET_KEY"] = "test-analytics-secret-key-at-least-32-bytes"
    os.environ["SECRET_KEY"] = "test-analytics-flask-secret-at-least-32-bytes"
    os.environ["DOCKER_RUNNER_ENABLED"] = "false"
    os.environ["RATELIMIT_ENABLED"] = "false"

    app = create_app('testing')
    app.config["RATELIMIT_ENABLED"] = False
    with app.app_context():
        db.drop_all()
        db.create_all()
        inst = Institution(
            id=str(uuid.uuid4()),
            name="Apex Analytics University",
            code="APEX-AN",
            institution_type="university",
            email_domain="apexan.edu",
            plan="pro",
            is_active=True,
        )
        db.session.add(inst)
        db.session.flush()

        pw = bcrypt.hashpw(b"AdminPass123!", bcrypt.gensalt()).decode()
        admin = User(
            id=str(uuid.uuid4()),
            full_name="Dr. Meera Admin",
            email="admin@apexan.edu",
            password_hash=pw,
            role="institution_admin",
            institution_id=inst.id,
            is_active=True,
        )
        dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name="Computer Science", code="CSE")
        db.session.add_all([admin, dept])
        db.session.flush()

        instr = User(
            id=str(uuid.uuid4()),
            full_name="Prof. Vikram Rao",
            email="vikram@apexan.edu",
            password_hash=pw,
            role="instructor",
            institution_id=inst.id,
            department_id=dept.id,
            is_active=True,
        )
        s1 = User(
            id=str(uuid.uuid4()),
            full_name="Aanya Sharma",
            email="aanya@apexan.edu",
            password_hash=pw,
            role="student",
            roll_number="CSE001",
            institution_id=inst.id,
            department_id=dept.id,
            is_active=True,
        )
        s2 = User(
            id=str(uuid.uuid4()),
            full_name="Rohan Verma",
            email="rohan@apexan.edu",
            password_hash=pw,
            role="student",
            roll_number="CSE002",
            institution_id=inst.id,
            department_id=dept.id,
            is_active=True,
        )
        db.session.add_all([instr, s1, s2])
        db.session.flush()

        # Two academic years: archived 2024-25 + current 2025-26
        yr_old = AcademicYear(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            year_label="2024-2025",
            is_active=False,
        )
        yr_cur = AcademicYear(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            year_label="2025-2026",
            is_active=True,
        )
        db.session.add_all([yr_old, yr_cur])
        db.session.flush()

        b_old = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=yr_old.id, department_id=dept.id, name="CSE 2024")
        b_cur = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=yr_cur.id, department_id=dept.id, name="CSE 2025")
        db.session.add_all([b_old, b_cur])
        db.session.flush()

        sec_old = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=b_old.id, name="Sec A (2024)")
        sec_cur = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=b_cur.id, name="Sec A (2025)")
        db.session.add_all([sec_old, sec_cur])
        db.session.flush()

        db.session.add_all([
            SectionStudent(section_id=sec_cur.id, student_id=s1.id),
            SectionStudent(section_id=sec_cur.id, student_id=s2.id),
            SectionStudent(section_id=sec_old.id, student_id=s1.id),
        ])

        subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name="Data Structures", code="CS201")
        db.session.add(subj)
        db.session.flush()

        ss_cur = SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec_cur.id, subject_id=subj.id, instructor_id=instr.id)
        db.session.add(ss_cur)
        db.session.flush()

        exp = Experiment(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            subject_id=subj.id,
            instructor_id=instr.id,
            exp_number=1,
            title="Binary Search Trees",
            difficulty_level=2,
            is_published=True,
            grade_scale=100,
            weightage=1.0,
        )
        db.session.add(exp)
        db.session.flush()

        now = datetime.utcnow()
        sess = LabSession(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            section_subject_id=ss_cur.id,
            experiment_id=exp.id,
            title="BST Lab 1",
            duration_minutes=120,
            scheduled_at=now - timedelta(days=2),
            started_at=now - timedelta(days=2),
            ended_at=now - timedelta(days=2) + timedelta(hours=2),
            status="completed",
        )
        db.session.add(sess)
        db.session.flush()

        # Attendance: s1 present (1.0), s2 late (0.8) -> canonical weighted avg = 90.0%
        db.session.add_all([
            SessionAttendance(session_id=sess.id, student_id=s1.id, status="present", total_time_seconds=3600),
            SessionAttendance(session_id=sess.id, student_id=s2.id, status="late", total_time_seconds=3000),
        ])

        # Grades: s1 = 85.0 (pass), s2 = 42.0 (fail at 50% threshold)
        db.session.add_all([
            Grade(
                id=str(uuid.uuid4()),
                student_id=s1.id,
                experiment_id=exp.id,
                session_id=sess.id,
                final_grade=85.0,
                graded_at=now - timedelta(days=1),
                created_at=now - timedelta(days=1),
            ),
            Grade(
                id=str(uuid.uuid4()),
                student_id=s2.id,
                experiment_id=exp.id,
                session_id=sess.id,
                final_grade=42.0,
                graded_at=now - timedelta(days=1),
                created_at=now - timedelta(days=1),
            ),
        ])

        # Final submission for s1
        db.session.add(CodeAttempt(
            id=str(uuid.uuid4()),
            student_id=s1.id,
            experiment_id=exp.id,
            files={"main.py": "print('ok')"},
            attempt_number=1,
            language="python",
            is_final_submission=True,
            submitted_at=now - timedelta(days=1),
        ))

        # Proctor event for s2 (1 high -> canonical score = 100 - 6 = 94.0)
        db.session.add(ProctorEvent(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            session_id=sess.id,
            student_id=s2.id,
            event_type="tab_switch",
            severity="high",
            recorded_at=now - timedelta(days=2),
        ))

        # Real AI usage log + policy
        db.session.add(AIPolicy(
            institution_id=inst.id,
            monthly_token_quota=100000,
        ))
        db.session.add(AIUsageLog(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            user_id=s1.id,
            role="student",
            feature="hint",
            provider="groq",
            model="llama-3.3-70b-versatile",
            prompt_tokens=400,
            completion_tokens=200,
            total_tokens=600,
            estimated_cost_usd=0.0012,
            latency_ms=420,
            success=True,
            created_at=now - timedelta(days=1),
        ))
        db.session.commit()

        client = app.test_client()
        login_res = client.post("/api/auth/login", json={"email": "admin@apexan.edu", "password": "AdminPass123!"})
        assert login_res.status_code == 200
        body = login_res.get_json()
        token = body.get("token") or body.get("access_token")
        headers = {"Authorization": f"Bearer {token}"}

        yield {
            "client": client,
            "headers": headers,
            "inst_id": inst.id,
            "sec_cur_id": sec_cur.id,
            "yr_cur_id": yr_cur.id,
            "yr_old_id": yr_old.id,
            "s1_id": s1.id,
            "s2_id": s2.id,
        }


def test_canonical_formulas_and_endpoints(analytics_env):
    c = analytics_env["client"]
    h = analytics_env["headers"]

    # 1. Config GET & PUT with pass_threshold
    cfg_r = c.get("/api/institution/analytics/config", headers=h)
    assert cfg_r.status_code == 200
    assert cfg_r.get_json()["config"]["pass_threshold"] == 50.0

    upd_r = c.put("/api/institution/analytics/config", headers=h, json={"pass_threshold": 60.0})
    assert upd_r.status_code == 200
    assert upd_r.get_json()["config"]["pass_threshold"] == 60.0

    # Reset back to 50.0
    c.put("/api/institution/analytics/config", headers=h, json={"pass_threshold": 50.0})

    # 2. Attendance uses canonical ATT_CREDIT_MAP (present=1.0, late=0.8 -> 90.0%)
    att_r = c.get("/api/institution/analytics/attendance?days=30", headers=h)
    assert att_r.status_code == 200
    assert att_r.get_json()["avg_attendance_rate"] == 90.0

    # 3. Grades: Lab vs Exam split + canonical pass_threshold
    grd_r = c.get("/api/institution/analytics/grades?days=30", headers=h)
    assert grd_r.status_code == 200
    gk = grd_r.get_json()["kpis"]
    assert gk["lab_avg"] == 63.5
    assert gk["lab_count"] == 2
    assert gk["exam_avg"] is None
    assert gk["pass_rate"] == 50.0
    assert gk["pass_threshold"] == 50.0

    # 4. Integrity uses canonical score_events (1 high = -6 -> 94.0)
    int_r = c.get("/api/institution/analytics/integrity?days=30", headers=h)
    assert int_r.status_code == 200
    assert int_r.get_json()["campus_integrity_score"] == 94.0

    # 5. Engagement returns None for avg_focus (no synthetic fabrication)
    eng_r = c.get("/api/institution/analytics/engagement?days=30", headers=h)
    assert eng_r.status_code == 200
    assert eng_r.get_json()["kpis"]["avg_focus_score"] is None

    # 6. AI Usage uses real AIUsageLog tokens (600), real cost (0.0012), real latency (420)
    ai_r = c.get("/api/institution/analytics/ai-usage?days=30", headers=h)
    assert ai_r.status_code == 200
    aid = ai_r.get_json()
    assert aid["total_tokens"] == 600
    assert aid["cost_projection"]["cost_usd"] == 0.0012
    assert aid["avg_latency_ms"] == 420.0
    assert aid["top_consumers"][0]["tokens"] == 600

    # 7. Experiment usage no longer crashes with AttributeError on e.difficulty
    eu_r = c.get("/api/institution/analytics/experiment-usage?days=30", headers=h)
    assert eu_r.status_code == 200

    # 8. Risk overview & instructors & outcomes & benchmark all return 200 without TypeError
    for ep in [
        "/api/institution/analytics/risk/overview?days=30",
        "/api/institution/analytics/instructors?days=30",
        "/api/institution/analytics/outcomes?days=30",
        "/api/institution/analytics/benchmark?entity_type=section&days=30",
        f"/api/institution/analytics/benchmark?entity_type=section&academic_year_id={analytics_env['yr_cur_id']}&days=30",
    ]:
        r = c.get(ep, headers=h)
        assert r.status_code == 200, f"{ep} failed: {r.get_data(as_text=True)}"


def test_academic_years_compare_and_section_detail(analytics_env):
    c = analytics_env["client"]
    h = analytics_env["headers"]

    # 1. Year-over-Year comparison across archived + current AcademicYears
    yoy_r = c.get("/api/institution/analytics/academic-years-compare", headers=h)
    assert yoy_r.status_code == 200
    years = yoy_r.get_json()["years"]
    assert len(years) == 2
    by_name = {y["name"]: y for y in years}
    assert by_name["2024-2025"]["is_archived"] is True
    assert by_name["2025-2026"]["is_current"] is True
    assert by_name["2025-2026"]["students"] == 2
    assert by_name["2025-2026"]["attendance_rate"] == 90.0
    assert by_name["2025-2026"]["avg_score"] == 63.5
    assert by_name["2025-2026"]["pass_rate"] == 50.0

    # 2. Real Section Detail drilldown
    sec_r = c.get(f"/api/institution/analytics/section-detail/{analytics_env['sec_cur_id']}?days=30", headers=h)
    assert sec_r.status_code == 200
    sd = sec_r.get_json()
    assert sd["section"]["name"] == "Sec A (2025)"
    assert sd["kpis"]["lab_avg"] == 63.5
    assert sd["kpis"]["pass_rate"] == 50.0
    assert len(sd["students"]) == 2
    assert len(sd["subjects"]) == 1

    # 3. Freshness cache bump works cleanly
    v0 = freshness.version(analytics_env["inst_id"])
    freshness.bump(analytics_env["inst_id"])
    assert freshness.version(analytics_env["inst_id"]) == v0 + 1
