"""End-to-end backend tests for Institution Admin Academic Management & integrations."""
import os
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ["DOCKER_RUNNER_ENABLED"] = "false"

from datetime import datetime, timedelta
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession, SessionAttendance
from app.models.grading import Grade
import bcrypt
from flask_jwt_extended import create_access_token


def _make_app():
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["DOCKER_RUNNER_ENABLED"] = "false"
    app = create_app("testing")
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        WTF_CSRF_ENABLED=False,
    )
    return app


def _login_headers(client, email, password="Password123!"):
    user = User.query.filter_by(email=email).first()
    assert user is not None, f"User not found: {email}"
    token = create_access_token(
        identity=user.id,
        additional_claims={"role": user.role, "institution_id": user.institution_id},
    )
    return {"Authorization": f"Bearer {token}"}


def test_academic_full_lifecycle_validation_and_integrations():
    app = _make_app()
    with app.app_context():
        db.create_all()

        inst = Institution(name="NexLab Test Univ", code="NTU01", is_active=True)
        db.session.add(inst)
        db.session.flush()

        admin = User(
            institution_id=inst.id,
            email="admin@nexlab.test",
            full_name="Admin User",
            role="institution_admin",
            is_active=True,
        )
        admin.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        inst1 = User(
            institution_id=inst.id,
            email="lead@nexlab.test",
            full_name="Dr. Lead",
            role="instructor",
            is_active=True,
        )
        inst1.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        inst2 = User(
            institution_id=inst.id,
            email="co@nexlab.test",
            full_name="Prof. Co",
            role="instructor",
            is_active=True,
        )
        inst2.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        inactive_inst = User(
            institution_id=inst.id,
            email="inactive@nexlab.test",
            full_name="Inactive Inst",
            role="instructor",
            is_active=False,
        )
        inactive_inst.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        stu1 = User(
            institution_id=inst.id,
            email="stu1@nexlab.test",
            full_name="Student One",
            role="student",
            roll_number="CS001",
            is_active=True,
        )
        stu1.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        stu2 = User(
            institution_id=inst.id,
            email="stu2@nexlab.test",
            full_name="Student Two",
            role="student",
            roll_number="CS002",
            is_active=True,
        )
        stu2.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        stu3 = User(
            institution_id=inst.id,
            email="stu3@nexlab.test",
            full_name="Student Three",
            role="student",
            roll_number="CS003",
            is_active=True,
        )
        stu3.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        inactive_stu = User(
            institution_id=inst.id,
            email="stu_off@nexlab.test",
            full_name="Inactive Student",
            role="student",
            roll_number="CS099",
            is_active=False,
        )
        inactive_stu.password_hash = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode("utf-8")

        db.session.add_all([admin, inst1, inst2, inactive_inst, stu1, stu2, stu3, inactive_stu])
        db.session.commit()

        client = app.test_client()
        h = _login_headers(client, "admin@nexlab.test")

        # 1. Department CRUD + case-insensitive duplicate & code normalization
        r = client.post("/api/institution/departments", json={
            "name": "Computer Science",
            "code": "cse",
            "description": "CS Dept",
            "color": "#7c3aed",
            "is_active": True,
        }, headers=h)
        assert r.status_code == 201, r.get_json()
        dept = r.get_json()["department"]
        assert dept["code"] == "CSE"

        # Duplicate name / code rejected with 409
        r_dup = client.post("/api/institution/departments", json={"name": "computer science", "code": "CS2"}, headers=h)
        assert r_dup.status_code == 409
        r_dup2 = client.post("/api/institution/departments", json={"name": "Data Science", "code": "cse"}, headers=h)
        assert r_dup2.status_code == 409

        # Invalid is_active type rejected with 400 (not 500)
        r_bad = client.post("/api/institution/departments", json={"name": "Bad Dept", "is_active": "yes"}, headers=h)
        assert r_bad.status_code == 400

        # Update department normalizes code
        r_upd = client.patch(f"/api/institution/departments/{dept['id']}", json={"code": " cse "}, headers=h)
        assert r_upd.status_code == 200
        assert r_upd.get_json()["department"]["code"] == "CSE"

        # 2. Academic Year CRUD + single-active exclusivity + created_at
        r_y1 = client.post("/api/institution/academic-years", json={"year_label": "2024-2025", "is_active": True}, headers=h)
        assert r_y1.status_code == 201
        y1 = r_y1.get_json()["year"]
        assert y1["is_active"] is True
        assert y1["created_at"] is not None

        # Creating a second active year deactivates the first
        r_y2 = client.post("/api/institution/academic-years", json={"year_label": "2025-2026", "is_active": True}, headers=h)
        assert r_y2.status_code == 201
        y2 = r_y2.get_json()["year"]
        assert y2["is_active"] is True

        years_list = client.get("/api/institution/academic-years", headers=h).get_json()["years"]
        active_labels = [y["year_label"] for y in years_list if y["is_active"]]
        assert active_labels == ["2025-2026"]

        # Duplicate year rejected
        assert client.post("/api/institution/academic-years", json={"year_label": "2025-2026"}, headers=h).status_code == 409
        # Invalid PATCH rejected
        assert client.patch(f"/api/institution/academic-years/{y2['id']}", json={"year_label": ""}, headers=h).status_code == 400

        # 3. Batch CRUD + department_id + duplicate check + delete guard
        r_b = client.post("/api/institution/batches", json={
            "year_id": y2["id"],
            "name": "B.Tech CSE 2025",
            "program": "B.Tech",
            "department_id": dept["id"],
            "total_sections": 2,
            "max_students": 2,
        }, headers=h)
        assert r_b.status_code == 201, r_b.get_json()
        batch = r_b.get_json()["batch"]
        assert batch["year_label"] == "2025-2026"
        assert batch["department_id"] == dept["id"]
        assert batch["sections_count"] == 2

        # Duplicate batch name in same year -> 409
        assert client.post("/api/institution/batches", json={
            "year_id": y2["id"], "name": "b.tech cse 2025"
        }, headers=h).status_code == 409

        # Empty name on PATCH -> 400 (not 500)
        assert client.patch(f"/api/institution/batches/{batch['id']}", json={"name": ""}, headers=h).status_code == 400

        # Delete batch while sections exist -> 409
        assert client.delete(f"/api/institution/batches/{batch['id']}", headers=h).status_code == 409
        # Delete academic year while batches exist -> 409
        assert client.delete(f"/api/institution/academic-years/{y2['id']}", headers=h).status_code == 409

        # 4. Sections: department_id filter works immediately via Batch.department_id!
        r_secs = client.get(f"/api/institution/sections?department_id={dept['id']}", headers=h)
        assert r_secs.status_code == 200
        secs = sorted(r_secs.get_json()["sections"], key=lambda x: x["name"])
        assert [s["name"] for s in secs] == ["A", "B"]
        sec_a, sec_b = secs[0], secs[1]

        # Duplicate section name in same batch -> 409
        assert client.post("/api/institution/sections", json={"batch_id": batch["id"], "name": "a"}, headers=h).status_code == 409

        # Assigning inactive instructor as class_teacher -> 400
        assert client.patch(f"/api/institution/sections/{sec_a['id']}", json={"class_teacher_id": inactive_inst.id}, headers=h).status_code == 400
        # Assigning active instructor -> 200
        assert client.patch(f"/api/institution/sections/{sec_a['id']}", json={"class_teacher_id": inst1.id}, headers=h).status_code == 200

        # 5. Enrollment: type validation, inactive student rejected, capacity enforced
        assert client.post(f"/api/institution/sections/{sec_a['id']}/enroll", json={"student_ids": "not-a-list"}, headers=h).status_code == 400

        # Capacity is 2: trying to enroll 3 active students -> 400
        r_cap = client.post(f"/api/institution/sections/{sec_a['id']}/enroll", json={
            "student_ids": [stu1.id, stu2.id, stu3.id]
        }, headers=h)
        assert r_cap.status_code == 400

        # Enrolling 2 active + 1 inactive -> 2 enrolled, 1 rejected
        r_enr = client.post(f"/api/institution/sections/{sec_a['id']}/enroll", json={
            "student_ids": [stu1.id, stu2.id, inactive_stu.id]
        }, headers=h)
        assert r_enr.status_code == 200
        assert r_enr.get_json()["enrolled"] == 2
        assert inactive_stu.id in r_enr.get_json()["rejected"]

        # Transfer stu2 from sec_a -> sec_b
        r_tr = client.post(f"/api/institution/sections/{sec_a['id']}/transfer", json={
            "student_ids": [stu2.id],
            "to_section_id": sec_b["id"],
        }, headers=h)
        assert r_tr.status_code == 200
        assert r_tr.get_json()["moved"] == 1

        # 6. Subject CRUD + validation + multipart string bool/int handling
        r_sub_bad = client.post("/api/institution/subjects", json={"name": "Bad Marks", "total_marks": "abc"}, headers=h)
        assert r_sub_bad.status_code == 400

        r_sub = client.post("/api/institution/subjects", json={
            "name": "Data Structures",
            "code": "cs201",
            "department_id": dept["id"],
            "icon": "graph",
            "color": "#7c3aed",
            "subject_type": "Lab",
            "total_marks": 100,
            "is_active": True,
        }, headers=h)
        assert r_sub.status_code == 201, r_sub.get_json()
        sub = r_sub.get_json()["subject"]
        assert sub["code"] == "CS201"
        assert sub["icon"] == "graph"

        # Duplicate subject code -> 409
        assert client.post("/api/institution/subjects", json={"name": "Other DSA", "code": "CS201"}, headers=h).status_code == 409

        # 7. Section-Subject assign + inactive instructor rejected + copy + co-instructor
        assert client.post("/api/institution/section-subjects", json={
            "section_id": sec_a["id"],
            "subject_id": sub["id"],
            "instructor_id": inactive_inst.id,
        }, headers=h).status_code == 400

        r_ss = client.post("/api/institution/section-subjects", json={
            "section_id": sec_a["id"],
            "subject_id": sub["id"],
            "instructor_id": inst1.id,
            "co_instructor_id": inst2.id,
        }, headers=h)
        assert r_ss.status_code == 201, r_ss.get_json()
        ss_a = r_ss.get_json()["section_subject"]

        # Copy assignments sec_a -> sec_b
        r_cp = client.post("/api/institution/section-subjects/copy", json={
            "source_section_id": sec_a["id"],
            "target_section_ids": [sec_b["id"]],
        }, headers=h)
        assert r_cp.status_code == 201
        assert r_cp.get_json()["created"] == 1

        # 8. Consolidated /academic/structure checks
        struct = client.get("/api/institution/academic/structure", headers=h).get_json()
        assert struct["stats"]["total_enrolled_students"] == 2
        assert any(s["id"] == sec_a["id"] and s["department_id"] == dept["id"] for s in struct["sections"])
        assert any(a["id"] == ss_a["id"] and a["instructor_email"] == "lead@nexlab.test" for a in struct["assignments"])

        # 9. Downstream P0 fix: /sessions/history with COMBINED academic filters does not 500
        sess = LabSession(
            institution_id=inst.id,
            section_subject_id=ss_a["id"],
            title="Graph Lab 1",
            status="completed",
            scheduled_at=datetime.utcnow() - timedelta(days=1),
            duration_minutes=60,
        )
        db.session.add(sess)
        db.session.flush()
        db.session.add(SessionAttendance(session_id=sess.id, student_id=stu1.id, status="present"))
        stu1.department_id = dept["id"]
        db.session.commit()

        r_hist = client.get(
            f"/api/institution/sessions/history?department_id={dept['id']}&batch_id={batch['id']}&section_id={sec_a['id']}&subject_id={sub['id']}&instructor_id={inst2.id}",
            headers=h,
        )
        assert r_hist.status_code == 200, f"Combined session history failed: {r_hist.status_code} {r_hist.get_json()}"
        hist_items = r_hist.get_json().get("sessions", [])
        assert len(hist_items) == 1

        # 10. Downstream P1 fix: department_analytics computes accurate attendance without broken subquery
        r_da = client.get(f"/api/institution/departments/{dept['id']}/analytics", headers=h)
        assert r_da.status_code == 200
        assert r_da.get_json()["avg_attendance"] == 100.0

        # 11. Downstream P1 fix: co-instructor can scope class reports without ValueError
        from app.instructor.features import _report_section_subjects
        with app.test_request_context("/"):
            from flask import g
            g.user_id = inst2.id
            g.institution_id = inst.id
            scoped = _report_section_subjects({"section_id": sec_a["id"]})
            assert len(scoped) == 1
            assert scoped[0].id == ss_a["id"]


def test_subject_custom_icon_upload_and_instructor_edit():
    """Verify custom subject icon uploads, URL serving, icon validation, and instructor/co-instructor subject editing."""
    import io

    # Minimal valid 1x1 PNG bytes
    valid_png = (
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01'
        b'\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00'
        b'\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01'
        b'\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82'
    )

    app = _make_app()
    with app.app_context():
        db.create_all()
        pw = bcrypt.hashpw(b"Password123!", bcrypt.gensalt()).decode()
        inst = Institution(name="NexLab Icon Univ", code="NIU01", is_active=True)
        db.session.add(inst)
        db.session.flush()

        admin = User(institution_id=inst.id, email="admin@icon.test", full_name="Admin", role="institution_admin", password_hash=pw, is_active=True)
        instr1 = User(institution_id=inst.id, email="instr1@icon.test", full_name="Primary Instr", role="instructor", password_hash=pw, is_active=True)
        instr2 = User(institution_id=inst.id, email="instr2@icon.test", full_name="Co Instr", role="instructor", password_hash=pw, is_active=True)
        instr3 = User(institution_id=inst.id, email="instr3@icon.test", full_name="Other Instr", role="instructor", password_hash=pw, is_active=True)
        db.session.add_all([admin, instr1, instr2, instr3])
        db.session.commit()

        client = app.test_client()
        admin_hdr = _login_headers(client, admin.email)
        instr1_hdr = _login_headers(client, instr1.email)
        instr2_hdr = _login_headers(client, instr2.email)
        instr3_hdr = _login_headers(client, instr3.email)

        # 1. Institution Admin uploads valid custom PNG icon
        r = client.post(
            '/api/institution/subjects/upload-icon',
            data={'icon_file': (io.BytesIO(valid_png), 'custom_logo.png')},
            content_type='multipart/form-data',
            headers=admin_hdr,
        )
        assert r.status_code == 201, r.get_json()
        uploaded_url = r.get_json()['url']
        assert uploaded_url.startswith('/api/uploads/'), uploaded_url

        # 2. Served image endpoint returns 200 with the uploaded PNG bytes
        r_serve = client.get(uploaded_url)
        assert r_serve.status_code == 200
        assert r_serve.data == valid_png

        # 3. Reject invalid magic bytes and unsupported extension
        assert client.post(
            '/api/institution/subjects/upload-icon',
            data={'icon_file': (io.BytesIO(b'not-a-real-png'), 'fake.png')},
            content_type='multipart/form-data',
            headers=admin_hdr,
        ).status_code == 400

        assert client.post(
            '/api/institution/subjects/upload-icon',
            data={'icon_file': (io.BytesIO(b'<svg></svg>'), 'xss.svg')},
            content_type='multipart/form-data',
            headers=admin_hdr,
        ).status_code == 400

        # 4. Reject unsafe javascript: icon scheme on subject create
        assert client.post('/api/institution/subjects', json={
            'name': 'Unsafe Icon Subject',
            'code': 'XSS101',
            'icon': 'javascript:alert(1)',
        }, headers=admin_hdr).status_code == 400

        # 5. Create subject with custom uploaded icon URL
        r_sub = client.post('/api/institution/subjects', json={
            'name': 'Custom Logo Lab',
            'code': 'CLL101',
            'icon': uploaded_url,
            'total_marks': 100,
        }, headers=admin_hdr)
        assert r_sub.status_code == 201, r_sub.get_json()
        subj_id = r_sub.get_json()['subject']['id']
        assert r_sub.get_json()['subject']['icon'] == uploaded_url

        # Assign instr1 as primary and instr2 as co-instructor on a section
        yr = AcademicYear(institution_id=inst.id, year_label='2026 - 2027', is_active=True)
        db.session.add(yr)
        db.session.flush()
        batch = Batch(institution_id=inst.id, year_id=yr.id, name='B.Tech Icon QA')
        db.session.add(batch)
        db.session.flush()
        sec = Section(institution_id=inst.id, batch_id=batch.id, name='A')
        db.session.add(sec)
        db.session.flush()
        ss = SectionSubject(
            institution_id=inst.id,
            section_id=sec.id,
            subject_id=subj_id,
            instructor_id=instr1.id,
            co_instructor_id=instr2.id,
        )
        db.session.add(ss)
        db.session.commit()

        # 6. Instructor uploads a custom icon & updates subject (primary instructor)
        r_iu = client.post(
            '/api/instructor/subjects/upload-icon',
            data={'icon_file': (io.BytesIO(valid_png), 'instr_custom.png')},
            content_type='multipart/form-data',
            headers=instr1_hdr,
        )
        assert r_iu.status_code == 201, r_iu.get_json()
        instr_url = r_iu.get_json()['url']

        r_ipatch = client.patch(f'/api/instructor/subjects/{subj_id}', json={
            'name': 'Custom Logo Lab v2',
            'code': 'CLL102',
            'description': 'Updated by primary instructor',
            'icon': instr_url,
            'total_marks': 150,
        }, headers=instr1_hdr)
        assert r_ipatch.status_code == 200, r_ipatch.get_json()
        assert r_ipatch.get_json()['subject']['icon'] == instr_url
        assert r_ipatch.get_json()['subject']['total_marks'] == 150

        # 7. Co-instructor can also update the assigned subject (fixed 403 bug)
        r_co = client.patch(f'/api/instructor/subjects/{subj_id}', json={
            'icon': 'cybersecurity',
            'description': 'Updated by co-instructor',
        }, headers=instr2_hdr)
        assert r_co.status_code == 200, r_co.get_json()
        assert r_co.get_json()['subject']['icon'] == 'cybersecurity'

        # 8. Unassigned instructor gets 403
        assert client.patch(f'/api/instructor/subjects/{subj_id}', json={'name': 'Hijack'}, headers=instr3_hdr).status_code == 403

        # 9. Validation rejects empty name, negative total_marks, and unsafe icon URL
        assert client.patch(f'/api/instructor/subjects/{subj_id}', json={'name': '   '}, headers=instr1_hdr).status_code == 400
        assert client.patch(f'/api/instructor/subjects/{subj_id}', json={'total_marks': -5}, headers=instr1_hdr).status_code == 400
        assert client.patch(f'/api/instructor/subjects/{subj_id}', json={'icon': 'javascript:void(0)'}, headers=instr1_hdr).status_code == 400
