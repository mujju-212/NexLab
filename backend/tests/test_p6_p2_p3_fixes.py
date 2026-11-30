"""
Phase 6 E2E regression & security tests for all P2 (15) + P3 (10) audit fixes.
"""
from datetime import datetime, timedelta
from unittest.mock import patch
import uuid
import bcrypt
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import AcademicYear, Batch, Department, Section, SectionSubject, SectionStudent, AuditLog
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession
from app.models.feedback import PlagiarismFlag
from app.models.ai_usage import AIUsageLog
from app.models.announcement import Announcement
from app.auth.utils import build_jwt_claims
from app.ai.learner_context import build_role_context
from app.ai.gate import _log_usage
from app.sockets import events as sock_events


@pytest.fixture(scope="module")
def app_ctx(tmp_path_factory):
    import os as _os
    from app.config import TestingConfig
    db_url = _os.environ.get("TEST_DATABASE_URL") or _os.environ.get("DATABASE_URL") or ""
    use_tmp_sqlite = (not db_url) or db_url.startswith("sqlite")
    orig_uri = TestingConfig.SQLALCHEMY_DATABASE_URI
    if use_tmp_sqlite:
        db_file = tmp_path_factory.mktemp("p6_db") / "test_p6.db"
        TestingConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
    try:
        app = create_app("testing")
        app.config["TESTING"] = True
        with app.app_context():
            db.create_all()
            yield app
            db.session.remove()
    finally:
        TestingConfig.SQLALCHEMY_DATABASE_URI = orig_uri


@pytest.fixture(scope="module")
def p6_env(app_ctx):
    tag = f"p6_{uuid.uuid4().hex[:8]}"
    pw = "P6TestPass!2026"
    pw_hash = bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    inst_a = Institution(name=f"P6 Inst A {tag}", code=f"P6A{tag[:5]}")
    inst_b = Institution(name=f"P6 Inst B {tag}", code=f"P6B{tag[:5]}")
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    def _mk_user(iid, prefix, role, name):
        u = User(
            institution_id=iid,
            email=f"{prefix}-{tag}@example.test",
            full_name=name,
            role=role,
            is_active=True,
        )
        u.password_hash = pw_hash
        return u

    padmin = _mk_user(None, "padmin", "platform_admin", "P6 Platform Admin")
    admin_a = _mk_user(inst_a.id, "admin-a", "institution_admin", "P6 Admin A")
    admin_b = _mk_user(inst_b.id, "admin-b", "institution_admin", "P6 Admin B")
    instr_a = _mk_user(inst_a.id, "instr-a", "instructor", "P6 Instr A")
    instr_a2 = _mk_user(inst_a.id, "instr-a2", "instructor", "P6 Instr A2")
    co_instr_a = _mk_user(inst_a.id, "co-instr-a", "instructor", "P6 CoInstr A")
    stu_a = _mk_user(inst_a.id, "stu-a", "student", "=CMD|' /C calc'!A0")
    stu_a2 = _mk_user(inst_a.id, "stu-a2", "student", "P6 Student A2")
    stu_b = _mk_user(inst_b.id, "stu-b", "student", "P6 Student B")

    all_users = [padmin, admin_a, admin_b, instr_a, instr_a2, co_instr_a, stu_a, stu_a2, stu_b]
    db.session.add_all(all_users)
    db.session.flush()

    dept_a = Department(institution_id=inst_a.id, name="P6 Dept A", code="P6DA")
    dept_b = Department(institution_id=inst_b.id, name="P6 Dept B", code="P6DB")
    year_a = AcademicYear(institution_id=inst_a.id, year_label="2026-27", is_active=True)
    year_b = AcademicYear(institution_id=inst_b.id, year_label="2026-27", is_active=True)
    db.session.add_all([dept_a, dept_b, year_a, year_b])
    db.session.flush()

    batch_a = Batch(institution_id=inst_a.id, year_id=year_a.id, department_id=dept_a.id, name="P6 Batch A")
    batch_b = Batch(institution_id=inst_b.id, year_id=year_b.id, department_id=dept_b.id, name="P6 Batch B")
    db.session.add_all([batch_a, batch_b])
    db.session.flush()

    sec_a1 = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="P6 Sec A1")
    sec_a2 = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="P6 Sec A2")
    sec_b = Section(institution_id=inst_b.id, batch_id=batch_b.id, name="P6 Sec B")
    db.session.add_all([sec_a1, sec_a2, sec_b])
    db.session.flush()

    enroll_a = SectionStudent(section_id=sec_a1.id, student_id=stu_a.id)
    db.session.add(enroll_a)

    subj_a = Subject(institution_id=inst_a.id, name="P6 Subj A", code=f"P6S-{tag[:4]}")
    subj_b = Subject(institution_id=inst_b.id, name="P6 Subj B", code=f"P6B-{tag[:4]}")
    db.session.add_all([subj_a, subj_b])
    db.session.flush()

    ss_a1 = SectionSubject(
        institution_id=inst_a.id, section_id=sec_a1.id, subject_id=subj_a.id,
        instructor_id=instr_a.id, co_instructor_id=co_instr_a.id,
    )
    ss_a2 = SectionSubject(
        institution_id=inst_a.id, section_id=sec_a2.id, subject_id=subj_a.id,
        instructor_id=instr_a.id,
    )
    db.session.add_all([ss_a1, ss_a2])
    db.session.flush()

    exp_a = Experiment(
        institution_id=inst_a.id, subject_id=subj_a.id, instructor_id=instr_a.id,
        exp_number=1, title="P6 Exp A", problem_statement="Solve it.",
        concept_tags=["arrays"], difficulty_level=2,
    )
    db.session.add(exp_a)
    db.session.flush()

    now = datetime.utcnow()
    sess_sched = LabSession(
        institution_id=inst_a.id, section_subject_id=ss_a1.id, experiment_id=exp_a.id,
        title="P6 Scheduled Session", scheduled_at=now + timedelta(hours=3),
        duration_minutes=60, status="scheduled",
    )
    sess_active = LabSession(
        institution_id=inst_a.id, section_subject_id=ss_a1.id, experiment_id=exp_a.id,
        title="P6 Active Session", scheduled_at=now - timedelta(minutes=10),
        duration_minutes=60, status="active",
    )
    sess_ended = LabSession(
        institution_id=inst_a.id, section_subject_id=ss_a1.id, experiment_id=exp_a.id,
        title="P6 Ended Session", scheduled_at=now - timedelta(hours=3),
        duration_minutes=60, status="ended",
    )
    db.session.add_all([sess_sched, sess_active, sess_ended])
    db.session.flush()

    flag_a = PlagiarismFlag(
        institution_id=inst_a.id, session_id=sess_active.id, experiment_id=exp_a.id,
        student_a_id=stu_a.id, student_b_id=stu_a2.id, similarity_pct=92.0, status="pending",
    )
    db.session.add(flag_a)
    db.session.commit()

    def _hdr(u):
        return {"Authorization": f"Bearer {create_access_token(identity=u.id, additional_claims=build_jwt_claims(u))}"}

    extra_inst_ids = []
    extra_subj_ids = []

    env = {
        "tag": tag, "pw": pw,
        "inst_a_id": inst_a.id, "inst_b_id": inst_b.id,
        "dept_a_id": dept_a.id, "dept_b_id": dept_b.id,
        "batch_a_id": batch_a.id, "batch_b_id": batch_b.id,
        "sec_a1_id": sec_a1.id, "sec_a2_id": sec_a2.id, "sec_b_id": sec_b.id,
        "subj_a_id": subj_a.id, "subj_b_id": subj_b.id,
        "ss_a1_id": ss_a1.id, "ss_a2_id": ss_a2.id,
        "exp_a_id": exp_a.id,
        "sess_sched_id": sess_sched.id,
        "sess_active_id": sess_active.id,
        "sess_ended_id": sess_ended.id,
        "flag_a_id": flag_a.id,
        "stu_a_id": stu_a.id, "stu_a2_id": stu_a2.id,
        "admin_a_id": admin_a.id,
        "padmin_id": padmin.id,
        "hdr_padmin": _hdr(padmin),
        "hdr_admin_a": _hdr(admin_a),
        "hdr_admin_b": _hdr(admin_b),
        "hdr_instr_a": _hdr(instr_a),
        "hdr_instr_a2": _hdr(instr_a2),
        "hdr_co_instr_a": _hdr(co_instr_a),
        "hdr_stu_a": _hdr(stu_a),
        "extra_inst_ids": extra_inst_ids,
        "extra_subj_ids": extra_subj_ids,
    }

    try:
        yield env
    finally:
        db.session.rollback()
        inst_ids = [inst_a.id, inst_b.id] + extra_inst_ids
        user_ids = [u.id for u in all_users]
        # Clean any extra users created by starter institution test
        extra_users = User.query.filter(User.institution_id.in_(extra_inst_ids)).all() if extra_inst_ids else []
        user_ids.extend([u.id for u in extra_users])
        subj_ids = [subj_a.id, subj_b.id] + extra_subj_ids

        Announcement.query.filter(Announcement.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        PlagiarismFlag.query.filter(PlagiarismFlag.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        AIUsageLog.query.filter(
            db.or_(AIUsageLog.institution_id.in_(inst_ids), AIUsageLog.user_id.in_(user_ids))
        ).delete(synchronize_session=False)
        AuditLog.query.filter(
            db.or_(AuditLog.institution_id.in_(inst_ids), AuditLog.actor_id.in_(user_ids))
        ).delete(synchronize_session=False)
        LabSession.query.filter(LabSession.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Experiment.query.filter(Experiment.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        SectionSubject.query.filter(SectionSubject.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        SectionStudent.query.filter(SectionStudent.section_id.in_([sec_a1.id, sec_a2.id, sec_b.id])).delete(synchronize_session=False)
        Subject.query.filter(Subject.id.in_(subj_ids)).delete(synchronize_session=False)
        Section.query.filter(Section.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Batch.query.filter(Batch.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        AcademicYear.query.filter(AcademicYear.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        Department.query.filter(Department.institution_id.in_(inst_ids)).delete(synchronize_session=False)
        Institution.query.filter(Institution.id.in_(inst_ids)).delete(synchronize_session=False)
        db.session.commit()


def test_p6_admin_metrics_jobs_csv_and_starter_plan(app_ctx, p6_env):
    client = app_ctx.test_client()

    # 1. Invalid days -> 400 (no 500)
    r_bad = client.get("/api/admin/analytics/snapshots?days=abc", headers=p6_env["hdr_padmin"])
    assert r_bad.status_code == 400
    r_bf = client.post("/api/admin/analytics/snapshots/backfill", json={"days": "abc"}, headers=p6_env["hdr_padmin"])
    assert r_bf.status_code == 400

    # 2. /api/admin/jobs no double timezone suffix (+00:00Z)
    r_jobs = client.get("/api/admin/jobs", headers=p6_env["hdr_padmin"])
    assert r_jobs.status_code == 200
    for j in r_jobs.get_json().get("jobs", []):
        if j.get("next_run"):
            assert "+00:00Z" not in j["next_run"]
    for m in r_jobs.get_json().get("metric_snapshots", []):
        if m.get("last_computed"):
            assert "+00:00Z" not in m["last_computed"]

    # 3. CSV formula sanitization in growth export
    r_csv = client.get("/api/admin/analytics/export?report=users", headers=p6_env["hdr_padmin"])
    assert r_csv.status_code == 200
    csv_text = r_csv.get_data(as_text=True)
    assert "'=CMD|" in csv_text

    # 4. Plan 'starter' allowed on POST /api/admin/institutions
    code = f"P6ST{p6_env['tag'][:4].upper()}"
    r_inst = client.post(
        "/api/admin/institutions",
        json={
            "name": f"P6 Starter Inst {p6_env['tag']}",
            "code": code,
            "contact_email": f"starter-{p6_env['tag']}@example.test",
            "plan": "starter",
        },
        headers=p6_env["hdr_padmin"],
    )
    assert r_inst.status_code == 201
    created = r_inst.get_json()["institution"]
    assert created["plan"] == "starter"
    p6_env["extra_inst_ids"].append(created["id"])


def test_p6_announcements_and_reset_password(app_ctx, p6_env):
    client = app_ctx.test_client()

    # Cross-tenant department_id on POST -> 400
    r_ct = client.post(
        "/api/institution/announcements",
        json={"title": "T", "message": "M", "status": "draft", "target": "custom", "department_id": p6_env["dept_b_id"]},
        headers=p6_env["hdr_admin_a"],
    )
    assert r_ct.status_code == 400

    # Bad attachment_url scheme on POST -> 400
    r_att = client.post(
        "/api/institution/announcements",
        json={"title": "T", "message": "M", "status": "draft", "target": "all", "attachment_url": "javascript:alert(1)"},
        headers=p6_env["hdr_admin_a"],
    )
    assert r_att.status_code == 400

    # Create valid draft, then test PATCH validations
    r_ok = client.post(
        "/api/institution/announcements",
        json={"title": "Draft", "message": "Body", "status": "draft", "target": "all", "attachment_url": "https://example.com/doc.pdf"},
        headers=p6_env["hdr_admin_a"],
    )
    assert r_ok.status_code == 201
    ann_id = r_ok.get_json()["announcement"]["id"]

    assert client.patch(
        f"/api/institution/announcements/{ann_id}",
        json={"status": "scheduled", "send_at": "not-a-date"},
        headers=p6_env["hdr_admin_a"],
    ).status_code == 400

    assert client.patch(
        f"/api/institution/announcements/{ann_id}",
        json={"priority": "super_urgent"},
        headers=p6_env["hdr_admin_a"],
    ).status_code == 400

    assert client.patch(
        f"/api/institution/announcements/{ann_id}",
        json={"category": "bogus"},
        headers=p6_env["hdr_admin_a"],
    ).status_code == 400

    assert client.patch(
        f"/api/institution/announcements/{ann_id}",
        json={"target": "custom", "section_id": p6_env["sec_b_id"]},
        headers=p6_env["hdr_admin_a"],
    ).status_code == 400

    # reset-password weak password rejection & strong generated password
    r_weak = client.post(
        f"/api/institution/users/{p6_env['stu_a2_id']}/reset-password",
        json={"new_password": "alllowercase"},
        headers=p6_env["hdr_admin_a"],
    )
    assert r_weak.status_code == 400

    r_gen = client.post(
        f"/api/institution/users/{p6_env['stu_a2_id']}/reset-password",
        json={},
        headers=p6_env["hdr_admin_a"],
    )
    assert r_gen.status_code == 200
    tmp = r_gen.get_json()["temp_password"]
    assert len(tmp) >= 18
    assert not tmp.startswith("NexLab#")


def test_p6_auth_change_password_export_and_headers(app_ctx, p6_env):
    client = app_ctx.test_client()

    # CSP header present + JWT_SECRET_KEY >= 32 bytes
    r_h = client.get("/health")
    assert r_h.status_code == 200
    assert "Content-Security-Policy" in r_h.headers
    assert len((app_ctx.config.get("JWT_SECRET_KEY") or "").encode("utf-8")) >= 32

    # /export-data includes sessions, submissions, grades
    r_exp = client.get("/api/auth/export-data", headers=p6_env["hdr_stu_a"])
    assert r_exp.status_code == 200
    body = r_exp.get_json()
    for key in ("user", "sessions", "submissions", "practice_submissions", "grades", "exam_attempts"):
        assert key in body

    # /change-password rejects weak password, revokes old JWT on success
    old_hdr = p6_env["hdr_stu_a"]
    r_weak = client.post(
        "/api/auth/change-password",
        json={"current_password": p6_env["pw"], "new_password": "alllowercase"},
        headers=old_hdr,
    )
    assert r_weak.status_code == 400

    r_ok = client.post(
        "/api/auth/change-password",
        json={"current_password": p6_env["pw"], "new_password": "NewStrongPass!99"},
        headers=old_hdr,
    )
    assert r_ok.status_code == 200
    new_token = r_ok.get_json()["token"]
    # Old JWT must now be rejected (force_logout_at)
    assert client.get("/api/auth/me", headers=old_hdr).status_code == 401
    # New JWT works (and refresh p6_env header for downstream tests)
    p6_env["hdr_stu_a"] = {"Authorization": f"Bearer {new_token}"}
    assert client.get("/api/auth/me", headers=p6_env["hdr_stu_a"]).status_code == 200

    # TOTP replay protection + 5-failure lockout on /api/auth/login
    import base64, hashlib, hmac, struct, time
    from app.auth.routes import _LOGIN_TOTP_LAST_STEP, _MFA_FAIL_STATE
    u = db.session.get(User, p6_env["stu_a_id"])
    secret = base64.b32encode(b"P6TOTPTESTSECRET1234").decode("ascii").rstrip("=")
    u.two_factor_enabled = True
    u.totp_secret = secret
    db.session.commit()
    _LOGIN_TOTP_LAST_STEP.pop(u.id, None)
    _MFA_FAIL_STATE.pop(u.id, None)

    pad = "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(secret + pad)
    step = int(time.time()) // 30
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code = f"{(struct.unpack('>I', digest[off:off+4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"

    # First login with valid TOTP -> 200
    r_mfa1 = client.post("/api/auth/login", json={"email": u.email, "password": "NewStrongPass!99", "totp_code": code})
    assert r_mfa1.status_code == 200
    # Immediate replay of same TOTP code in same 30s window -> 401
    r_replay = client.post("/api/auth/login", json={"email": u.email, "password": "NewStrongPass!99", "totp_code": code})
    assert r_replay.status_code == 401
    assert "already been used" in r_replay.get_json().get("error", "").lower()
    # 4 more bad codes (total 5 failures) -> 429 lockout
    for _ in range(3):
        assert client.post("/api/auth/login", json={"email": u.email, "password": "NewStrongPass!99", "totp_code": "000000"}).status_code == 401
    r_lock = client.post("/api/auth/login", json={"email": u.email, "password": "NewStrongPass!99", "totp_code": "000000"})
    assert r_lock.status_code == 429
    # Reset 2FA & lockout state cleanly
    u.two_factor_enabled = False
    u.totp_secret = None
    from app.models.institution import PlatformConfig as _PC
    _PC.query.filter_by(key=f"mfa_state:{u.id}").delete()
    db.session.commit()
    _LOGIN_TOTP_LAST_STEP.pop(u.id, None)
    _MFA_FAIL_STATE.pop(u.id, None)


def test_p6_instructor_rubric_sessions_conflicts_plagiarism_and_broadcast(app_ctx, p6_env):
    client = app_ctx.test_client()

    # Rubric non-integer weight -> 400; institution_admin -> 200
    assert client.patch(
        f"/api/instructor/experiments/{p6_env['exp_a_id']}/rubric",
        json={"rubric": {"test_cases": "abc"}},
        headers=p6_env["hdr_instr_a"],
    ).status_code == 400

    assert client.patch(
        f"/api/instructor/experiments/{p6_env['exp_a_id']}/rubric",
        json={"rubric": {"test_cases": 60, "lab_report": 20, "code_quality": 10, "viva": 10, "quiz": 0}},
        headers=p6_env["hdr_admin_a"],
    ).status_code == 200

    # POST /sessions invalid catchup_deadline -> 400
    assert client.post(
        "/api/instructor/sessions",
        json={
            "section_subject_id": p6_env["ss_a1_id"],
            "scheduled_at": (datetime.utcnow() + timedelta(days=2)).isoformat(),
            "duration_minutes": 60,
            "catchup_deadline": "not-a-date",
        },
        headers=p6_env["hdr_instr_a"],
    ).status_code == 400

    # PATCH /sessions invalid dates -> 400; unrelated instructor -> 403
    assert client.patch(
        f"/api/instructor/sessions/{p6_env['sess_sched_id']}",
        json={"title": "Hijacked"},
        headers=p6_env["hdr_instr_a2"],
    ).status_code == 403

    assert client.patch(
        f"/api/instructor/sessions/{p6_env['sess_sched_id']}",
        json={"scheduled_at": "bad-date"},
        headers=p6_env["hdr_instr_a"],
    ).status_code == 400

    assert client.patch(
        f"/api/instructor/sessions/{p6_env['sess_sched_id']}",
        json={"catchup_deadline": "bad-date"},
        headers=p6_env["hdr_instr_a"],
    ).status_code == 400

    # check-conflict detects same instructor across different section (ss_a2 vs ss_a1)
    r_conf = client.post(
        "/api/instructor/sessions/check-conflict",
        json={
            "section_subject_id": p6_env["ss_a2_id"],
            "scheduled_at": (datetime.utcnow() + timedelta(hours=3, minutes=15)).isoformat(),
            "duration_minutes": 60,
        },
        headers=p6_env["hdr_instr_a"],
    )
    assert r_conf.status_code == 200
    conf_data = r_conf.get_json()
    assert conf_data["clear"] is False
    assert len(conf_data["conflicts"]) >= 1

    # Plagiarism scoping: unassigned instructor gets empty / 403
    r_pf_un = client.get("/api/instructor/plagiarism-flags", headers=p6_env["hdr_instr_a2"])
    assert r_pf_un.status_code == 200 and r_pf_un.get_json()["flags"] == []
    assert client.patch(
        f"/api/instructor/plagiarism-flags/{p6_env['flag_a_id']}",
        json={"status": "cleared"},
        headers=p6_env["hdr_instr_a2"],
    ).status_code == 403
    assert client.get(
        f"/api/instructor/sessions/{p6_env['sess_active_id']}/plagiarism",
        headers=p6_env["hdr_instr_a2"],
    ).status_code == 403
    # Assigned instructor & admin succeed
    assert len(client.get("/api/instructor/plagiarism-flags", headers=p6_env["hdr_instr_a"]).get_json()["flags"]) >= 1
    assert client.get(
        f"/api/instructor/sessions/{p6_env['sess_active_id']}/plagiarism",
        headers=p6_env["hdr_admin_a"],
    ).status_code == 200

    # Broadcast non-string message -> 400
    assert client.post(
        f"/api/instructor/sessions/{p6_env['sess_active_id']}/broadcast",
        json={"message": 12345},
        headers=p6_env["hdr_instr_a"],
    ).status_code == 400

    # Duplicate as institution_admin creates SectionSubject link
    r_dup = client.post(
        f"/api/instructor/subjects/{p6_env['subj_a_id']}/duplicate",
        headers=p6_env["hdr_admin_a"],
    )
    assert r_dup.status_code == 201
    dup_subj_id = r_dup.get_json()["subject"]["id"]
    p6_env["extra_subj_ids"].append(dup_subj_id)
    assert SectionSubject.query.filter_by(subject_id=dup_subj_id).first() is not None

    # Co-instructor delete detaches co_instructor_id (200) without deleting primary SectionSubject
    r_co_del = client.delete(
        f"/api/instructor/subjects/{p6_env['subj_a_id']}",
        headers=p6_env["hdr_co_instr_a"],
    )
    assert r_co_del.status_code == 200
    ss_reloaded = db.session.get(SectionSubject, p6_env["ss_a1_id"])
    assert ss_reloaded is not None and ss_reloaded.co_instructor_id is None


def test_p6_sockets_hardening(app_ctx, p6_env):
    # Non-dict auth returns False cleanly
    assert sock_events.handle_connect("not-a-dict") is False
    assert sock_events.handle_connect(123) is False

    # Non-dict payloads to handlers do not raise
    with app_ctx.test_request_context("/"):
        for fn in (
            sock_events.handle_join_session,
            sock_events.handle_checkpoint,
            sock_events.handle_focus_update,
            sock_events.handle_broadcast,
            sock_events.handle_private_message,
            sock_events.handle_session_extended,
            sock_events.handle_force_submit,
            sock_events.handle_tab_switch,
            sock_events.handle_fullscreen_exit,
            sock_events.handle_request_screenshare,
            sock_events.handle_screenshare_response,
            sock_events.handle_screen_share_stopped,
            sock_events.handle_screenshot_frame,
            sock_events.handle_lockdown_violation,
            sock_events.handle_behavioral_signals,
        ):
            fn(None)
            fn("bad")
            fn([1, 2])

        # _get_session_or_none(require_active=True) rejects ended session, accepts active
        from flask import session as sock_session
        sock_session["user"] = {"user_id": p6_env["stu_a_id"], "role": "student", "institution_id": p6_env["inst_a_id"]}
        assert sock_events._get_session_or_none(p6_env["sess_ended_id"], require_active=False) is not None
        assert sock_events._get_session_or_none(p6_env["sess_ended_id"], require_active=True) is None
        active_sess = sock_events._get_session_or_none(p6_env["sess_active_id"], require_active=True)
        assert active_sess is not None

        # Enrollment check
        assert sock_events._is_enrolled_student(active_sess, p6_env["stu_a_id"]) is True
        assert sock_events._is_enrolled_student(active_sess, p6_env["stu_a2_id"]) is False


def test_p6_ai_context_gate_and_student_404s(app_ctx, p6_env):
    client = app_ctx.test_client()

    # institution_admin role context is non-empty and scoped
    admin_a = db.session.get(User, p6_env["admin_a_id"])
    ctx = build_role_context(admin_a)
    assert "INSTITUTION CONTEXT" in ctx
    assert "active sessions" in ctx

    # _log_usage uses independent session (does not commit caller's uncommitted transaction)
    pending_dept = Department(institution_id=p6_env["inst_a_id"], name="P6 Uncommitted Dept", code="P6UC")
    db.session.add(pending_dept)
    db.session.flush()
    _log_usage(
        p6_env["inst_a_id"], p6_env["admin_a_id"], "institution_admin", "test_p6",
        "llama-3.1-8b-instant", "groq", {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
        0.0, 12, True, None,
    )
    db.session.rollback()
    # Uncommitted dept was rolled back cleanly (proves _log_usage did NOT commit db.session)
    assert Department.query.filter_by(institution_id=p6_env["inst_a_id"], code="P6UC").first() is None
    if db.engine.dialect.name == "sqlite":
        # SQLite permits only one concurrent writer across separate connections.
        # Verify the independent-session write persists cleanly once db.session is idle.
        _log_usage(
            p6_env["inst_a_id"], p6_env["admin_a_id"], "institution_admin", "test_p6",
            "llama-3.1-8b-instant", "groq", {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
            0.0, 12, True, None,
        )
    # Usage row WAS persisted on its independent session
    assert AIUsageLog.query.filter_by(user_id=p6_env["admin_a_id"], feature="test_p6").first() is not None

    # Student 404s on nonexistent and cross-tenant subjects (PDF never generated)
    assert client.get(f"/api/student/experiments/{uuid.uuid4()}", headers=p6_env["hdr_stu_a"]).status_code == 404
    assert client.get(f"/api/student/experiments/{p6_env['subj_b_id']}", headers=p6_env["hdr_stu_a"]).status_code == 404

    with patch("app.services.pdf_service.generate_lab_record_pdf") as mock_pdf:
        r_dl = client.get(f"/api/student/lab-record/{uuid.uuid4()}/download", headers=p6_env["hdr_stu_a"])
        assert r_dl.status_code == 404
        mock_pdf.assert_not_called()

    # Platform-user 404s on nonexistent course_id
    assert client.get(f"/api/platform-user/progress/{uuid.uuid4()}", headers=p6_env["hdr_stu_a"]).status_code == 404
    assert client.get(f"/api/platform-user/leaderboard/{uuid.uuid4()}").status_code == 404
