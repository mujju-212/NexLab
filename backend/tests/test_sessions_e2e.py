"""
End-to-end backend tests for Institution Admin, Instructor, and Student
Sessions & Timetable management.
"""
import os
from datetime import datetime, timedelta
import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("JWT_SECRET_KEY", "test-sessions-secret-key-0123456789abcdef")

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Section, SectionSubject, SectionStudent, Department
from app.models.subject import Subject
from app.models.session import LabSession, SessionAttendance
from flask_jwt_extended import create_access_token


@pytest.fixture()
def ctx():
    app = create_app("testing")
    with app.app_context():
        db.create_all()

        inst = Institution(name="NexLab Test Univ", code="NEXSESS")
        db.session.add(inst)
        db.session.flush()

        admin = User(
            institution_id=inst.id,
            email="admin@sessions.test",
            full_name="Admin User",
            role="institution_admin",
            password_hash="x",
            is_active=True,
        )
        instr1 = User(
            institution_id=inst.id,
            email="instr1@sessions.test",
            full_name="Dr. Arjun Mehta",
            role="instructor",
            password_hash="x",
            is_active=True,
        )
        instr2 = User(
            institution_id=inst.id,
            email="instr2@sessions.test",
            full_name="Prof. Sneha Rao",
            role="instructor",
            password_hash="x",
            is_active=True,
        )
        student = User(
            institution_id=inst.id,
            email="student@sessions.test",
            full_name="Aarav Sharma",
            role="student",
            password_hash="x",
            is_active=True,
        )
        db.session.add_all([admin, instr1, instr2, student])
        db.session.flush()

        dept = Department(institution_id=inst.id, name="Computer Science", code="CSE")
        db.session.add(dept)
        db.session.flush()

        ay = AcademicYear(institution_id=inst.id, year_label="2026-2027", is_active=True)
        db.session.add(ay)
        db.session.flush()

        batch = Batch(institution_id=inst.id, year_id=ay.id, name="B.Tech CSE 2026", program="B.Tech")
        db.session.add(batch)
        db.session.flush()

        sec_a = Section(institution_id=inst.id, batch_id=batch.id, name="Section A")
        sec_b = Section(institution_id=inst.id, batch_id=batch.id, name="Section B")
        db.session.add_all([sec_a, sec_b])
        db.session.flush()

        db.session.add(SectionStudent(section_id=sec_a.id, student_id=student.id))

        subj1 = Subject(institution_id=inst.id, department_id=dept.id, name="Data Structures", code="CS201")
        subj2 = Subject(institution_id=inst.id, department_id=dept.id, name="Operating Systems", code="CS301")
        db.session.add_all([subj1, subj2])
        db.session.flush()

        ss1 = SectionSubject(
            institution_id=inst.id,
            section_id=sec_a.id,
            subject_id=subj1.id,
            instructor_id=instr1.id,
            co_instructor_id=instr2.id,
        )
        ss2 = SectionSubject(
            institution_id=inst.id,
            section_id=sec_b.id,
            subject_id=subj2.id,
            instructor_id=instr1.id,
        )
        db.session.add_all([ss1, ss2])
        db.session.commit()

        def hdr(u):
            tok = create_access_token(identity=u.id, additional_claims={'role': u.role, 'institution_id': inst.id})
            return {"Authorization": f"Bearer {tok}"}

        yield {
            "client": app.test_client(),
            "inst": inst,
            "admin": admin,
            "instr1": instr1,
            "instr2": instr2,
            "student": student,
            "sec_a": sec_a,
            "sec_b": sec_b,
            "subj1": subj1,
            "subj2": subj2,
            "ss1": ss1,
            "ss2": ss2,
            "h_admin": hdr(admin),
            "h_instr1": hdr(instr1),
            "h_instr2": hdr(instr2),
            "h_student": hdr(student),
        }
        db.session.remove()
        db.drop_all()


def test_admin_schedule_conflict_live_terminate_history_and_cross_portal(ctx):
    c = ctx["client"]
    base_time = (datetime.utcnow() + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    iso_t1 = base_time.isoformat() + "Z"

    # 1. Admin creates a timetable session for Section A (CS201, instr1 + co-instr2)
    r = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "DS Lab 1 — Linked Lists",
            "section_id": ctx["sec_a"].id,
            "subject_id": ctx["subj1"].id,
            "scheduled_at": iso_t1,
            "duration_minutes": 90,
            "room": "Lab 204 (Block B)",
        },
    )
    assert r.status_code == 201, r.get_json()
    s1 = r.get_json()["session"]
    assert s1["room"] == "Lab 204 (Block B)"
    assert s1["instructor_online"] is False  # NOT hardcoded True!

    # 2. Server-side conflict detection blocks double-booking instr1 on Section B at overlapping time
    r_clash = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "OS Lab Clash",
            "section_id": ctx["sec_b"].id,
            "subject_id": ctx["subj2"].id,
            "scheduled_at": (base_time + timedelta(minutes=30)).isoformat() + "Z",
            "duration_minutes": 60,
        },
    )
    assert r_clash.status_code == 409
    assert r_clash.get_json()["conflicts"][0]["type"] == "instructor_clash"

    # 3. Instructor 1 & Co-Instructor 2 both see the Admin-created session with exact room & Z timestamps
    for hdr in (ctx["h_instr1"], ctx["h_instr2"]):
        r_ins = c.get("/api/instructor/sessions?status=scheduled", headers=hdr)
        assert r_ins.status_code == 200
        rows = r_ins.get_json()["sessions"]
        assert len(rows) == 1
        assert rows[0]["id"] == s1["id"]
        assert rows[0]["room"] == "Lab 204 (Block B)"
        assert rows[0]["scheduled_at"].endswith("Z")
        assert rows[0]["subject_name"] == "Data Structures"
        assert rows[0]["section_name"] == "Section A"

    # 4. Student sees the Admin-created session with full enriched metadata (no 'Laboratory Subject' fallback needed)
    r_stu = c.get("/api/student/sessions", headers=ctx["h_student"])
    assert r_stu.status_code == 200
    stu_rows = r_stu.get_json()["sessions"]
    assert len(stu_rows) == 1
    assert stu_rows[0]["subject_name"] == "Data Structures"
    assert stu_rows[0]["subject_code"] == "CS201"
    assert stu_rows[0]["section_name"] == "Section A"
    assert stu_rows[0]["instructor_name"] == "Dr. Arjun Mehta"
    assert stu_rows[0]["room"] == "Lab 204 (Block B)"

    # 5. Co-instructor can edit the admin-created session (with timezone offset parsing!)
    # +05:30 offset should convert cleanly to UTC
    r_patch = c.patch(
        f"/api/instructor/sessions/{s1['id']}",
        headers=ctx["h_instr2"],
        json={
            "title": "DS Lab 1 — Singly Linked Lists",
            "scheduled_at": base_time.strftime("%Y-%m-%dT15:30:00+05:30"),
            "duration_minutes": 120,
            "room": "Lab 205 (Block B)",
        },
    )
    assert r_patch.status_code == 200, r_patch.get_json()
    patched = r_patch.get_json()["session"]
    assert patched["title"] == "DS Lab 1 — Singly Linked Lists"
    assert patched["duration_minutes"] == 120
    assert patched["room"] == "Lab 205 (Block B)"
    # 15:30 IST == 10:00 UTC
    assert patched["scheduled_at"].endswith("T10:00:00Z")

    # 6. Instructor adds an additional non-overlapping session & cancels it
    iso_t2 = (base_time + timedelta(hours=3)).isoformat() + "Z"
    r_add = c.post(
        "/api/instructor/sessions",
        headers=ctx["h_instr1"],
        json={
            "section_subject_id": ctx["ss1"].id,
            "title": "Extra Doubt-Clearing Lab",
            "scheduled_at": iso_t2,
            "duration_minutes": 60,
            "room": "Lab 101",
        },
    )
    assert r_add.status_code == 201, r_add.get_json()
    s2_id = r_add.get_json()["session"]["id"]

    # Student immediately sees both sessions
    r_stu2 = c.get("/api/student/sessions", headers=ctx["h_student"])
    assert len(r_stu2.get_json()["sessions"]) == 2

    # Instructor cancels s2
    r_canc = c.post(
        f"/api/instructor/sessions/{s2_id}/cancel",
        headers=ctx["h_instr1"],
        json={"reason": "Moved to next week"},
    )
    assert r_canc.status_code == 200
    assert r_canc.get_json()["session"]["status"] == "cancelled"

    # Admin reschedules cancelled s2 -> strips [CANCELLED] prefix and restores status='scheduled'
    iso_t3 = (base_time + timedelta(days=1)).isoformat() + "Z"
    r_resched = c.post(
        f"/api/institution/sessions/{s2_id}/reschedule",
        headers=ctx["h_admin"],
        json={"scheduled_at": iso_t3, "reason": "New slot"},
    )
    assert r_resched.status_code == 200, r_resched.get_json()
    s2_obj = LabSession.query.get(s2_id)
    assert s2_obj.status == "scheduled"
    assert not s2_obj.title.startswith("[CANCELLED]")

    # Instructor deletes scheduled s2 (no student activity)
    r_del = c.delete(f"/api/instructor/sessions/{s2_id}", headers=ctx["h_instr1"])
    assert r_del.status_code == 200

    # 7a. Proctored immediate start fails closed with 503 when LiveKit is unconfigured
    r_live_fail = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "Live OS Lab Proctored",
            "section_id": ctx["sec_b"].id,
            "subject_id": ctx["subj2"].id,
            "duration_minutes": 60,
            "start_immediately": True,
            "focus_ml_enabled": True,
        },
    )
    assert r_live_fail.status_code == 503

    # 7b. Admin starts a non-proctored immediate live session -> GET /sessions/live MUST NOT crash with AttributeError!
    r_live_create = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "Live OS Lab",
            "section_id": ctx["sec_b"].id,
            "subject_id": ctx["subj2"].id,
            "duration_minutes": 60,
            "start_immediately": True,
            "focus_ml_enabled": False,
            "lockdown_enabled": False,
        },
    )
    assert r_live_create.status_code == 201
    live_id = r_live_create.get_json()["session"]["id"]

    r_live = c.get("/api/institution/sessions/live", headers=ctx["h_admin"])
    assert r_live.status_code == 200, r_live.get_json()
    live_data = r_live.get_json()
    assert live_data["count"] == 1
    assert any(a["event_type"] == "instructor_joined" for a in live_data["recent_activity"])

    # Deleting an active live session is blocked with 409
    r_del_active = c.delete(f"/api/institution/sessions/{live_id}", headers=ctx["h_admin"])
    assert r_del_active.status_code == 409

    # Terminating an active live session finalizes it as 'ended' so it appears in History!
    r_term = c.post(f"/api/institution/sessions/{live_id}/terminate", headers=ctx["h_admin"])
    assert r_term.status_code == 200
    assert LabSession.query.get(live_id).status == "ended"

    r_hist = c.get("/api/institution/sessions/history?search=Operating", headers=ctx["h_admin"])
    assert r_hist.status_code == 200
    hist_data = r_hist.get_json()
    assert hist_data["total"] == 1
    assert hist_data["stats"]["total_sessions"] == 1
    assert hist_data["stats"]["completed"] == 1


def test_planner_conflicts_instructor_isolation(ctx):
    c = ctx["client"]
    # Seed a deliberate overlapping pair on instr1 (Section A + Section B) using force_overlap
    t = (datetime.utcnow() + timedelta(days=5)).replace(hour=9, minute=0, second=0, microsecond=0)
    r1 = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "Clash A",
            "section_id": ctx["sec_a"].id,
            "subject_id": ctx["subj1"].id,
            "scheduled_at": t.isoformat() + "Z",
            "duration_minutes": 60,
        },
    )
    assert r1.status_code == 201
    r2 = c.post(
        "/api/institution/sessions",
        headers=ctx["h_admin"],
        json={
            "title": "Clash B",
            "section_id": ctx["sec_b"].id,
            "subject_id": ctx["subj2"].id,
            "scheduled_at": (t + timedelta(minutes=15)).isoformat() + "Z",
            "duration_minutes": 60,
            "force_overlap": True,
        },
    )
    assert r2.status_code == 201

    # Admin sees the real conflict in /recurring-plans/conflicts and in /recurring-plans stats
    rc = c.get("/api/institution/recurring-plans/conflicts", headers=ctx["h_admin"])
    assert rc.status_code == 200
    assert rc.get_json()["has_conflicts"] is True
    assert rc.get_json()["conflict_count"] == 1

    rp = c.get("/api/institution/recurring-plans", headers=ctx["h_admin"])
    assert rp.status_code == 200
    assert rp.get_json()["stats"]["conflict_count"] == 1
    assert rp.get_json()["stats"]["conflict_rate"] > 0

    # instr2 is only co-instructor on ss1 (not ss2), so instr2 only sees their own scoped session (0 clashes)
    rc_i2 = c.get("/api/institution/recurring-plans/conflicts", headers=ctx["h_instr2"])
    assert rc_i2.status_code == 200
    assert rc_i2.get_json()["conflict_count"] == 0
