"""Phase 1 Adversarial Security Hardening Regression Suite."""
import json
import os
import uuid
from datetime import datetime, timedelta

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.academic import AuditLog, AcademicYear, Department, Batch, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment, TestCase
from app.models.institution import Institution
from app.models.otp import EmailOTP
from app.models.session import LabSession, SessionAttendance
from app.models.submission import CodeAttempt
from app.models.grading import Grade
from app.models.user import User


@pytest.fixture
def app_ctx():
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["LIVEKIT_URL"] = ""
    app.config["LIVEKIT_API_KEY"] = ""
    app.config["LIVEKIT_API_SECRET"] = ""
    with app.app_context():
        db.create_all()
        yield app, app.test_client()
        db.session.remove()
        db.drop_all()


def _make_inst(name="Tenant A"):
    uid = str(uuid.uuid4())
    inst = Institution(
        id=uid,
        name=name,
        code=f"T{uid[:6].upper()}",
        is_active=True,
    )
    db.session.add(inst)
    db.session.flush()
    return inst


def _make_user(role="student", inst_id=None, name="Test User", extra_claims=None):
    uid = str(uuid.uuid4())
    u = User(
        id=uid,
        email=f"{role}_{uid[:8]}@nexlab.test",
        full_name=name,
        role=role,
        institution_id=inst_id,
        password_hash="not-used",
        is_active=True,
    )
    db.session.add(u)
    db.session.flush()
    claims = {"role": role, "institution_id": inst_id, "email": u.email}
    if extra_claims:
        claims.update(extra_claims)
    tok = create_access_token(identity=u.id, additional_claims=claims)
    return u, tok, {"Authorization": f"Bearer {tok}"}


def _seed_course_graph(inst, instructor, student, published=False):
    dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name="CS", code=f"CS{inst.id[:4]}")
    db.session.add(dept)
    db.session.flush()
    ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label="2026-27", is_active=True)
    db.session.add(ay)
    db.session.flush()
    batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=ay.id, department_id=dept.id, name="2026")
    db.session.add(batch)
    db.session.flush()
    sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name="A", max_students=30)
    subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name="Python", code=f"PY{inst.id[:4]}")
    db.session.add_all([sec, subj])
    db.session.flush()
    ss = SectionSubject(
        id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec.id,
        subject_id=subj.id, instructor_id=instructor.id,
    )
    db.session.add(ss)
    if student:
        db.session.add(SectionStudent(section_id=sec.id, student_id=student.id))
    exp = Experiment(
        id=str(uuid.uuid4()), institution_id=inst.id, subject_id=subj.id,
        instructor_id=instructor.id, exp_number=1, title="Lab 1", is_published=published,
    )
    db.session.add(exp)
    db.session.flush()
    tc = TestCase(id=str(uuid.uuid4()), experiment_id=exp.id, input_data="", expected_output="42", is_hidden=False)
    db.session.add(tc)
    db.session.commit()
    return dept, sec, subj, ss, exp, tc


def test_cross_tenant_and_unpublished_execution_blocked(app_ctx, monkeypatch):
    app, client = app_ctx
    inst_a = _make_inst("Inst A")
    inst_b = _make_inst("Inst B")
    instr_a, _, _ = _make_user("instructor", inst_a.id, "Instr A")
    stud_a, _, hdr_a = _make_user("student", inst_a.id, "Stud A")
    stud_b, _, hdr_b = _make_user("student", inst_b.id, "Stud B")
    _, _, _, _, exp_a, _ = _seed_course_graph(inst_a, instr_a, stud_a, published=False)

    import app.execution.routes as exec_routes
    monkeypatch.setattr(exec_routes, "execution_is_enabled", lambda: True)
    monkeypatch.setattr(
        exec_routes, "_run_docker",
        lambda *a, **kw: ({"status_id": 3, "stdout": "42\n", "stderr": "", "time_ms": 5}, None),
    )

    # Cross-tenant student cannot run or save against Inst A's experiment
    r1 = client.post(
        "/api/execution/run",
        json={"files": {"main": "print(42)"}, "language": "python", "experiment_id": exp_a.id, "is_final_submission": True},
        headers=hdr_b,
    )
    assert r1.status_code == 404
    assert CodeAttempt.query.count() == 0
    assert Grade.query.count() == 0

    r_save = client.post(
        "/api/execution/save",
        json={"files": {"main": "print(42)"}, "experiment_id": exp_a.id},
        headers=hdr_b,
    )
    assert r_save.status_code == 404

    # Same-tenant enrolled student cannot run unpublished experiment without active session
    r2 = client.post(
        "/api/execution/run",
        json={"files": {"main": "print(42)"}, "language": "python", "experiment_id": exp_a.id},
        headers=hdr_a,
    )
    assert r2.status_code == 403


def test_sandbox_unconditional_network_none_and_non_root():
    from app.exec_engine.sandbox import build_flags
    flags = build_flags("python:3.14-slim", allow_network=True, user="0:0")
    net_idx = flags.index("--network")
    assert flags[net_idx + 1] == "none"
    user_idx = flags.index("--user")
    assert flags[user_idx + 1] == "65534:65534"


def test_otp_receipt_binding_prevents_hijack_and_replay(app_ctx):
    app, client = app_ctx
    email = "newlearner@nexlab.test"
    otp = EmailOTP(
        email=email,
        purpose="individual_register",
        code_hash=EmailOTP.hash_code("123456"),
        expires_at=datetime.utcnow() + timedelta(minutes=10),
    )
    db.session.add(otp)
    db.session.commit()

    # Verify OTP -> returns bound receipt token
    rv = client.post("/api/auth/otp/verify", json={"email": email, "otp": "123456", "purpose": "individual_register"})
    assert rv.status_code == 200
    body = rv.get_json()
    assert body["verified"] is True
    receipt = body.get("otp_receipt")
    assert isinstance(receipt, str) and len(receipt) >= 20

    # Attacker without receipt is rejected (403)
    r_no = client.post("/api/auth/register", json={
        "full_name": "Attacker", "email": email, "password": "Password1",
    })
    assert r_no.status_code == 403

    # Attacker with wrong receipt is rejected (403)
    r_bad = client.post("/api/auth/register", json={
        "full_name": "Attacker", "email": email, "password": "Password1", "otp_receipt": "wrong-token",
    })
    assert r_bad.status_code == 403

    # Legitimate client with valid receipt succeeds (201)
    r_ok = client.post("/api/auth/register", json={
        "full_name": "Real User", "email": email, "password": "Password1", "otp_receipt": receipt,
    })
    assert r_ok.status_code == 201
    assert EmailOTP.query.filter_by(email=email).count() == 0


def test_uploads_require_auth_for_non_public_prefixes(app_ctx, tmp_path, monkeypatch):
    app, client = app_ctx
    import app.services.storage as storage_mod
    monkeypatch.setattr(storage_mod, "UPLOAD_ROOT", tmp_path)

    (tmp_path / "logos").mkdir()
    (tmp_path / "logos" / "brand.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "temp_secret.txt").write_text("top-secret")

    # Public logo image allowed
    r_pub = client.get("/api/uploads/logos/brand.png")
    assert r_pub.status_code == 200

    # Temporary/unclassified upload denied when unauthenticated (401)
    r_anon = client.get("/api/uploads/files/temp_secret.txt")
    assert r_anon.status_code == 401

    # Regular student also denied (403)
    inst = _make_inst("Upload Inst")
    _, _, hdr_stud = _make_user("student", inst.id, "Stud")
    db.session.commit()
    r_stud = client.get("/api/uploads/files/temp_secret.txt", headers=hdr_stud)
    assert r_stud.status_code == 403


def test_impersonation_token_blocked_on_socketio(app_ctx):
    app, _ = app_ctx
    inst = _make_inst("Imp Inst")
    _, imp_tok, _ = _make_user("student", inst.id, "Target", extra_claims={"imp": {"by": "admin-1", "sid": "sid-1"}})
    db.session.commit()

    from app.sockets.events import get_user_from_token
    assert get_user_from_token(imp_tok) is None


def test_shared_admission_and_livekit_room_isolation(app_ctx):
    app, _ = app_ctx
    inst_a = _make_inst("Room Inst A")
    inst_b = _make_inst("Room Inst B")
    instr_a, _, _ = _make_user("instructor", inst_a.id, "IA")
    instr_b, _, _ = _make_user("instructor", inst_b.id, "IB")
    stud_a, _, _ = _make_user("student", inst_a.id, "SA")
    _, _, _, ss_a, exp_a, _ = _seed_course_graph(inst_a, instr_a, stud_a, published=True)
    _, _, _, ss_b, exp_b, _ = _seed_course_graph(inst_b, instr_b, None, published=True)

    now = datetime.utcnow()
    s_a = LabSession(
        id=str(uuid.uuid4()), institution_id=inst_a.id, section_subject_id=ss_a.id,
        experiment_id=exp_a.id, title="S1", scheduled_at=now - timedelta(hours=3),
        started_at=now - timedelta(hours=3), duration_minutes=60, status="active",
        focus_ml_enabled=True, jitsi_room_name="Lab 1",
    )
    s_b = LabSession(
        id=str(uuid.uuid4()), institution_id=inst_b.id, section_subject_id=ss_b.id,
        experiment_id=exp_b.id, title="S2", scheduled_at=now,
        started_at=now, duration_minutes=60, status="active",
        focus_ml_enabled=False, jitsi_room_name="Lab 1",
    )
    db.session.add_all([s_a, s_b])
    db.session.commit()

    from app.services.session_utils import evaluate_student_session_admission, livekit_room_id
    # Same display room name -> distinct tenant-scoped LiveKit room IDs
    assert livekit_room_id(s_a) != livekit_room_id(s_b)
    assert inst_a.id[:8] in livekit_room_id(s_a)
    assert inst_b.id[:8] in livekit_room_id(s_b)

    # Closed window + unconfigured LiveKit -> denied
    adm = evaluate_student_session_admission(s_a, stud_a.id, mint_token=False)
    assert adm["allowed"] is False
    assert adm["window_state"] == "closed"


def test_admin_immediate_start_preflight_blocks_without_livekit(app_ctx):
    app, client = app_ctx
    inst = _make_inst("Preflight Inst")
    admin, _, hdr_admin = _make_user("institution_admin", inst.id, "Admin")
    instr, _, _ = _make_user("instructor", inst.id, "Instr")
    _, sec, subj, _, _, _ = _seed_course_graph(inst, instr, None, published=True)

    r = client.post(
        "/api/institution/sessions",
        json={
            "title": "Immediate Proctored",
            "subject_id": subj.id,
            "section_ids": [sec.id],
            "scheduled_at": datetime.utcnow().isoformat() + "Z",
            "duration_minutes": 60,
            "start_immediately": True,
            "focus_ml_enabled": True,
        },
        headers=hdr_admin,
    )
    assert r.status_code == 503


def test_force_submit_scopes_to_current_session(app_ctx):
    app, client = app_ctx
    inst = _make_inst("Conductor Inst")
    instr, _, hdr_instr = _make_user("instructor", inst.id, "Instr")
    stud, _, _ = _make_user("student", inst.id, "Stud")
    _, _, _, ss, exp, _ = _seed_course_graph(inst, instr, stud, published=True)

    s_old = LabSession(
        id=str(uuid.uuid4()), institution_id=inst.id, section_subject_id=ss.id,
        experiment_id=exp.id, title="Old", scheduled_at=datetime.utcnow() - timedelta(days=2),
        duration_minutes=60, status="ended", jitsi_room_name="R1",
    )
    s_new = LabSession(
        id=str(uuid.uuid4()), institution_id=inst.id, section_subject_id=ss.id,
        experiment_id=exp.id, title="New", scheduled_at=datetime.utcnow(),
        started_at=datetime.utcnow(), duration_minutes=60, status="active", jitsi_room_name="R1",
    )
    db.session.add_all([s_old, s_new])
    db.session.flush()
    db.session.add(CodeAttempt(
        id=str(uuid.uuid4()), student_id=stud.id, experiment_id=exp.id,
        session_id=s_old.id, attempt_number=1, language="python", files={"main.py": "print(1)"},
        is_final_submission=True,
    ))
    db.session.add(SessionAttendance(
        session_id=s_new.id, student_id=stud.id, status="present", joined_at=datetime.utcnow(),
    ))
    db.session.commit()

    r = client.post(f"/api/instructor/sessions/{s_new.id}/force-submit", json={}, headers=hdr_instr)
    assert r.status_code == 200
    data = r.get_json()
    # Student must NOT be counted as already_submitted from s_old
    assert data["already_submitted_count"] == 0
    assert data["pending_client_count"] == 1


def test_ai_governance_greeting_blocked_and_tools_v3_hardened(app_ctx):
    app, _ = app_ctx
    from flask import g
    from app.ai.gate import AIDisabled
    from app.ai.harness_v3 import stream_harness_turn
    from app.ai.tools_v3 import (
        ToolSecurityError,
        instructor_control_live_session,
        instructor_grade_submission,
    )
    from app.models.institution import PlatformConfig

    inst = _make_inst("AI Inst")
    instr_assigned, _, _ = _make_user("instructor", inst.id, "Assigned Instr")
    instr_unassigned, _, _ = _make_user("instructor", inst.id, "Unassigned Instr")
    stud_enrolled, _, _ = _make_user("student", inst.id, "Enrolled Stud")
    stud_unenrolled, _, _ = _make_user("student", inst.id, "Unenrolled Stud")
    _, _, _, ss, exp, _ = _seed_course_graph(inst, instr_assigned, stud_enrolled, published=True)

    sess = LabSession(
        id=str(uuid.uuid4()), institution_id=inst.id, section_subject_id=ss.id,
        experiment_id=exp.id, title="Live Lab", scheduled_at=datetime.utcnow(),
        started_at=datetime.utcnow(), duration_minutes=60, status="active", jitsi_room_name="R1",
    )
    db.session.add(sess)
    PlatformConfig.set("ai_enabled", "false")
    db.session.commit()

    # 1) Greeting must raise AIDisabled (never bypass policy via is_pure_convo)
    with pytest.raises(AIDisabled):
        list(stream_harness_turn(
            prompt="hi",
            mode="chat",
            role="student",
            user_id=stud_enrolled.id,
            institution_id=inst.id,
            page_context={},
        ))

    # 2) Unassigned instructor cannot control another instructor's session
    with app.test_request_context("/"):
        g.user_id = instr_unassigned.id
        g.role = "instructor"
        g.institution_id = inst.id
        with pytest.raises(ToolSecurityError):
            instructor_control_live_session(sess.id, action="end")

    # 3) AI grade tool rejects unenrolled student, missing attempt, and locked grade, and writes JSON audit on valid update
    with app.test_request_context("/"):
        g.user_id = instr_assigned.id
        g.role = "instructor"
        g.institution_id = inst.id

        # Unenrolled student rejected
        with pytest.raises(ToolSecurityError):
            instructor_grade_submission(exp.id, stud_unenrolled.email, manual_grade=85)

        # Enrolled student with NO attempt rejected
        with pytest.raises(ToolSecurityError):
            instructor_grade_submission(exp.id, stud_enrolled.email, manual_grade=85)

        # Add attempt -> valid grade update writes Grade + valid JSON AuditLog
        db.session.add(CodeAttempt(
            id=str(uuid.uuid4()), student_id=stud_enrolled.id, experiment_id=exp.id,
            attempt_number=1, language="python", files={"main.py": "print(42)"}, is_final_submission=True,
        ))
        db.session.commit()

        res = instructor_grade_submission(exp.id, stud_enrolled.email, manual_grade=91, lock_grade=True)
        assert res["success"] is True
        assert res["is_locked"] is True

        audit = AuditLog.query.filter_by(action="grade.updated", target_id=res["grade_id"]).first()
        assert audit is not None
        parsed = json.loads(audit.detail)
        assert parsed["student_id"] == stud_enrolled.id
        assert parsed["final_grade"] == 91.0

        # Locked grade cannot be overwritten
        with pytest.raises(ToolSecurityError):
            instructor_grade_submission(exp.id, stud_enrolled.email, manual_grade=42)
