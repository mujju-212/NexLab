"""Phase 8 E2E regression tests covering all findings from the second 10-area deep audit."""

import os
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

import bcrypt
import pytest
from flask import session as flask_session
from flask_jwt_extended import create_access_token

os.environ["DOCKER_RUNNER_ENABLED"] = "false"

from app import create_app, db
from app.auth.utils import build_jwt_claims
from app.models import AcademicYear, Batch, Department, Experiment, Grade, Institution, LabSession, Section, SectionStudent, SectionSubject, Subject, User


@pytest.fixture(scope="module")
def app_ctx():
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture(scope="module")
def client(app_ctx):
    return app_ctx.test_client()


@pytest.fixture()
def p8_env(app_ctx):
    tag = uuid.uuid4().hex[:8]
    pw_hash = bcrypt.hashpw(b"ValidPass1!", bcrypt.gensalt()).decode()

    inst_a = Institution(name=f"P8 Inst A {tag}", code=f"P8A{tag.upper()[:5]}")
    inst_b = Institution(name=f"P8 Inst B {tag}", code=f"P8B{tag.upper()[:5]}")
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    def mk_user(role, inst_id, label):
        u = User(
            email=f"{label}-p8_{tag}@example.test",
            password_hash=pw_hash,
            full_name=f"P8 {label}",
            role=role,
            institution_id=inst_id,
            is_active=True,
        )
        db.session.add(u)
        return u

    padmin = mk_user("platform_admin", None, "padmin")
    admin_a = mk_user("institution_admin", inst_a.id, "admina")
    instr_a1 = mk_user("instructor", inst_a.id, "instra1")
    instr_a2 = mk_user("instructor", inst_a.id, "instra2")
    stu_a = mk_user("student", inst_a.id, "stua")
    instr_b = mk_user("instructor", inst_b.id, "instrb")
    stu_b = mk_user("student", inst_b.id, "stub")
    db.session.flush()

    dept_a = Department(institution_id=inst_a.id, name="CS", code=f"CS{tag[:4]}")
    db.session.add(dept_a)
    db.session.flush()

    year_a = AcademicYear(institution_id=inst_a.id, year_label=f"2026-{tag[:4]}", is_active=True)
    db.session.add(year_a)
    db.session.flush()
    batch_a = Batch(institution_id=inst_a.id, year_id=year_a.id, department_id=dept_a.id, name=f"P8 Batch {tag[:4]}")
    db.session.add(batch_a)
    db.session.flush()

    sec_a = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="A")
    subj_a = Subject(institution_id=inst_a.id, department_id=dept_a.id, name="Algo", code=f"ALG{tag[:4]}")
    db.session.add_all([sec_a, subj_a])
    db.session.flush()

    ss_a = SectionSubject(
        institution_id=inst_a.id,
        section_id=sec_a.id,
        subject_id=subj_a.id,
        instructor_id=instr_a1.id,
    )
    db.session.add(ss_a)
    db.session.add(SectionStudent(section_id=sec_a.id, student_id=stu_a.id))

    exp_a = Experiment(
        institution_id=inst_a.id,
        subject_id=subj_a.id,
        instructor_id=instr_a1.id,
        title=f"P8 Exp A {tag}",
        exp_number=1,
        is_published=True,
    )
    db.session.add(exp_a)
    db.session.flush()

    sess_a = LabSession(
        institution_id=inst_a.id,
        experiment_id=exp_a.id,
        section_subject_id=ss_a.id,
        scheduled_at=datetime.utcnow() - timedelta(minutes=5),
        duration_minutes=60,
        status="active",
    )
    db.session.add(sess_a)
    db.session.flush()

    grade_a = Grade(student_id=stu_a.id, experiment_id=exp_a.id, session_id=sess_a.id)
    db.session.add(grade_a)
    db.session.commit()

    def hdr(u):
        tok = create_access_token(identity=u.id, additional_claims=build_jwt_claims(u))
        return {"Authorization": f"Bearer {tok}"}

    yield {
        "tag": tag,
        "inst_a": inst_a,
        "inst_b": inst_b,
        "padmin": padmin,
        "admin_a": admin_a,
        "instr_a1": instr_a1,
        "instr_a2": instr_a2,
        "stu_a": stu_a,
        "instr_b": instr_b,
        "stu_b": stu_b,
        "ss_a": ss_a,
        "exp_a": exp_a,
        "sess_a": sess_a,
        "grade_a": grade_a,
        "hdr": hdr,
    }

    # Cleanup in strict FK order (portable across PostgreSQL and SQLite)
    db.session.rollback()
    from sqlalchemy import bindparam, text
    u_ids = [padmin.id, admin_a.id, instr_a1.id, instr_a2.id, stu_a.id, instr_b.id, stu_b.id]
    i_ids = [inst_a.id, inst_b.id]
    db.session.execute(
        text("DELETE FROM audit_logs WHERE actor_id IN :ids").bindparams(bindparam("ids", expanding=True)),
        {"ids": u_ids},
    )
    db.session.execute(text("DELETE FROM inline_comments WHERE grade_id = :gid"), {"gid": grade_a.id})
    db.session.execute(
        text("DELETE FROM grades WHERE experiment_id = :eid OR student_id IN :ids").bindparams(bindparam("ids", expanding=True)),
        {"eid": exp_a.id, "ids": u_ids},
    )
    db.session.execute(text("DELETE FROM lab_sessions WHERE id = :sid"), {"sid": sess_a.id})
    db.session.execute(text("DELETE FROM experiments WHERE id = :eid"), {"eid": exp_a.id})
    db.session.execute(text("DELETE FROM section_students WHERE section_id = :sid"), {"sid": sec_a.id})
    db.session.execute(text("DELETE FROM section_subjects WHERE id = :sid"), {"sid": ss_a.id})
    db.session.execute(text("DELETE FROM subjects WHERE id = :sid"), {"sid": subj_a.id})
    db.session.execute(text("DELETE FROM sections WHERE id = :sid"), {"sid": sec_a.id})
    db.session.execute(text("DELETE FROM batches WHERE id = :bid"), {"bid": batch_a.id})
    db.session.execute(text("DELETE FROM departments WHERE id = :did"), {"did": dept_a.id})
    db.session.execute(text("DELETE FROM academic_years WHERE id = :yid"), {"yid": year_a.id})
    db.session.execute(
        text("DELETE FROM users WHERE id IN :ids").bindparams(bindparam("ids", expanding=True)),
        {"ids": u_ids},
    )
    db.session.execute(
        text("DELETE FROM institutions WHERE id IN :ids").bindparams(bindparam("ids", expanding=True)),
        {"ids": i_ids},
    )
    db.session.commit()


def test_p8_p1_section_analytics_and_student_mastery_scoping(client, p8_env):
    ss_id = p8_env["ss_a"].id
    stu_a_id = p8_env["stu_a"].id
    # Cross-tenant blocked (404)
    assert client.get(f"/api/instructor/analytics/section/{ss_id}", headers=p8_env["hdr"](p8_env["instr_b"])).status_code == 404
    assert client.get(f"/api/instructor/analytics/student/{stu_a_id}/mastery", headers=p8_env["hdr"](p8_env["instr_b"])).status_code == 404
    # Unassigned same-tenant instructor blocked (403)
    assert client.get(f"/api/instructor/analytics/section/{ss_id}", headers=p8_env["hdr"](p8_env["instr_a2"])).status_code == 403
    assert client.get(f"/api/instructor/analytics/student/{stu_a_id}/mastery", headers=p8_env["hdr"](p8_env["instr_a2"])).status_code == 403
    # Assigned instructor & institution admin allowed (200)
    assert client.get(f"/api/instructor/analytics/section/{ss_id}", headers=p8_env["hdr"](p8_env["instr_a1"])).status_code == 200
    assert client.get(f"/api/instructor/analytics/student/{stu_a_id}/mastery", headers=p8_env["hdr"](p8_env["instr_a1"])).status_code == 200
    assert client.get(f"/api/instructor/analytics/student/{stu_a_id}/mastery", headers=p8_env["hdr"](p8_env["admin_a"])).status_code == 200


def test_p8_p1_bulk_grading_blocks_foreign_student_and_bad_types(client, p8_env):
    hdr = p8_env["hdr"](p8_env["instr_a1"])
    exp_id = p8_env["exp_a"].id
    # Cross-tenant student_id blocked with 404
    r_foreign = client.post("/api/instructor/grades/bulk", headers=hdr, json={
        "mode": "batch",
        "experiment_id": exp_id,
        "grades": [{"student_id": p8_env["stu_b"].id, "manual_grade": 90}],
    })
    assert r_foreign.status_code == 404
    # Malformed grades list / entry / numeric value rejected with 400 (never 500)
    assert client.post("/api/instructor/grades/bulk", headers=hdr, json={"mode": "batch", "experiment_id": exp_id, "grades": "not-a-list"}).status_code == 400
    assert client.post("/api/instructor/grades/bulk", headers=hdr, json={"mode": "batch", "experiment_id": exp_id, "grades": ["bad"]}).status_code == 400
    assert client.post("/api/instructor/grades/bulk", headers=hdr, json={
        "mode": "batch",
        "experiment_id": exp_id,
        "grades": [{"student_id": p8_env["stu_a"].id, "manual_grade": "not-a-num"}],
    }).status_code == 400


def test_p8_p1_ai_hint_and_chat_tenant_scoping(client, p8_env):
    hdr_b = p8_env["hdr"](p8_env["stu_b"])
    # Tenant B student requesting hint for Tenant A experiment -> 404
    r_hint = client.post("/api/ai/hint", headers=hdr_b, json={
        "experiment_id": p8_env["exp_a"].id,
        "hint_level": 1,
        "code": "print(1)",
    })
    assert r_hint.status_code == 404
    # Non-list messages on /api/ai/chat -> 400
    r_chat = client.post("/api/ai/chat", headers=hdr_b, json={"messages": "not-a-list"})
    assert r_chat.status_code == 400


def test_p8_p2_global_json_guard_and_string_guards(client, p8_env):
    padmin_hdr = p8_env["hdr"](p8_env["padmin"])
    admin_hdr = p8_env["hdr"](p8_env["admin_a"])
    stu_hdr = p8_env["hdr"](p8_env["stu_a"])

    # Non-dict JSON rejected globally with 400
    assert client.post("/api/auth/register", json=[1, 2, 3]).status_code == 400
    assert client.post("/api/admin/users", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.patch(f"/api/admin/users/{p8_env['stu_a'].id}", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post(f"/api/admin/institutions/{p8_env['inst_a'].id}/suspend", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post("/api/institution/users", headers=admin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post("/api/ai/code-assist", headers=stu_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post("/api/ai/explain-topic", headers=stu_hdr, json=[1, 2, 3]).status_code == 400

    # Non-string fields return 400 (never 500)
    assert client.post("/api/auth/register", json={"email": 123, "password": 456}).status_code in (400, 403)
    assert client.post("/api/admin/users", headers=padmin_hdr, json={"email": 123, "full_name": 456, "role": "student"}).status_code == 400
    assert client.post("/api/institution/users", headers=admin_hdr, json={"email": 123, "full_name": "X", "role": "student"}).status_code == 400
    assert client.post("/api/ai/code-assist", headers=stu_hdr, json={"code": 123}).status_code == 400
    assert client.post("/api/ai/explain-topic", headers=stu_hdr, json={"topic": 123}).status_code == 400


def test_p8_p2_instructor_inline_comment_replay_and_page_ownership(client, p8_env):
    unassigned_hdr = p8_env["hdr"](p8_env["instr_a2"])
    assigned_hdr = p8_env["hdr"](p8_env["instr_a1"])
    grade_id = p8_env["grade_a"].id
    exp_id = p8_env["exp_a"].id
    stu_id = p8_env["stu_a"].id

    # Unassigned instructor blocked on inline-comment and code_replay (403)
    assert client.post(f"/api/instructor/grades/{grade_id}/inline-comment", headers=unassigned_hdr, json={"line_number": 1, "comment": "hi"}).status_code == 403
    assert client.get(f"/api/instructor/replay/{stu_id}/{exp_id}", headers=unassigned_hdr).status_code == 403
    # Assigned instructor allowed on code_replay (200)
    assert client.get(f"/api/instructor/replay/{stu_id}/{exp_id}", headers=assigned_hdr).status_code == 200
    # Foreign page_id rejected with 404 on add_content_module
    r_mod = client.post(f"/api/instructor/experiments/{exp_id}/content", headers=assigned_hdr, json={
        "module_type": "text",
        "title": "Test",
        "page_id": str(uuid.uuid4()),
    })
    assert r_mod.status_code == 404


def test_p8_p2_socket_control_handlers_enforce_instructor_ownership(app_ctx, p8_env):
    from app.sockets.events import (
        handle_broadcast,
        handle_force_submit,
        handle_private_message,
        handle_request_screenshare,
        handle_screenshot_frame,
        handle_session_extended,
    )

    sess_id = p8_env["sess_a"].id
    stu_id = p8_env["stu_a"].id
    unassigned_user = {
        "user_id": p8_env["instr_a2"].id,
        "role": "instructor",
        "institution_id": p8_env["inst_a"].id,
        "full_name": "Unassigned",
    }

    with app_ctx.test_request_context("/"):
        flask_session["user"] = unassigned_user
        with patch("app.sockets.events.emit") as mock_emit:
            handle_broadcast({"session_id": sess_id, "message": "spoofed"})
            handle_private_message({"session_id": sess_id, "student_id": stu_id, "message": "spoofed"})
            handle_session_extended({"session_id": sess_id, "added_minutes": 15})
            handle_force_submit({"session_id": sess_id, "student_id": stu_id, "reason": "spoofed"})
            handle_request_screenshare({"session_id": sess_id, "student_id": stu_id})
            assert mock_emit.call_count == 0

    # Non-data:image screenshot dropped
    stu_user = {
        "user_id": stu_id,
        "role": "student",
        "institution_id": p8_env["inst_a"].id,
        "full_name": "Stu A",
    }
    with app_ctx.test_request_context("/"):
        flask_session["user"] = stu_user
        with patch("app.sockets.events.emit") as mock_emit:
            handle_screenshot_frame({"session_id": sess_id, "frame": "not-an-image-payload"})
            assert mock_emit.call_count == 0
