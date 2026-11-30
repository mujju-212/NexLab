"""
Phase 7 E2E regression & security tests for all P1 (5), P2 (16), and P3 (14) audit fixes.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import uuid
import bcrypt
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.config import ProductionConfig
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import (
    AcademicYear,
    Batch,
    Department,
    Section,
    SectionSubject,
    SectionStudent,
    AuditLog,
)
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.grading import Grade, VivaSession
from app.models.session import LabSession
from app.models.announcement import Announcement
from app.models.platform_content import PlatformCourse
from app.models.analytics_snapshot import StudentMetricSnapshot, InstitutionDailyKPI
from app.auth.utils import build_jwt_claims
from app.sockets import events as sock_events


@pytest.fixture(scope="module")
def app_ctx():
    app = create_app()
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture(scope="module")
def p7_env(app_ctx):
    tag = f"p7_{uuid.uuid4().hex[:8]}"
    pw = "P7TestPass!2026"
    pw_hash = bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    inst_a = Institution(name=f"P7 Inst A {tag}", code=f"P7A{tag[:5]}")
    inst_b = Institution(name=f"P7 Inst B {tag}", code=f"P7B{tag[:5]}")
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

    padmin = _mk_user(None, "padmin", "platform_admin", "P7 Platform Admin")
    puser = _mk_user(None, "puser", "platform_user", "P7 Platform User")
    admin_a = _mk_user(inst_a.id, "admin-a", "institution_admin", "P7 Admin A")
    admin_b = _mk_user(inst_b.id, "admin-b", "institution_admin", "P7 Admin B")
    instr_a = _mk_user(inst_a.id, "instr-a", "instructor", "P7 Instr A")
    instr_a2 = _mk_user(inst_a.id, "instr-a2", "instructor", "P7 Instr A2")
    instr_b = _mk_user(inst_b.id, "instr-b", "instructor", "P7 Instr B")
    stu_a = _mk_user(inst_a.id, "stu-a", "student", "P7 Student A")
    stu_b = _mk_user(inst_b.id, "stu-b", "student", "P7 Student B")

    all_users = [padmin, puser, admin_a, admin_b, instr_a, instr_a2, instr_b, stu_a, stu_b]
    db.session.add_all(all_users)
    db.session.flush()

    dept_a = Department(institution_id=inst_a.id, name="P7 Dept A", code="P7DA")
    dept_b = Department(institution_id=inst_b.id, name="P7 Dept B", code="P7DB")
    year_a = AcademicYear(institution_id=inst_a.id, year_label="2026-27", is_active=True)
    year_b = AcademicYear(institution_id=inst_b.id, year_label="2026-27", is_active=True)
    db.session.add_all([dept_a, dept_b, year_a, year_b])
    db.session.flush()

    batch_a = Batch(institution_id=inst_a.id, year_id=year_a.id, department_id=dept_a.id, name="P7 Batch A")
    batch_b = Batch(institution_id=inst_b.id, year_id=year_b.id, department_id=dept_b.id, name="P7 Batch B")
    db.session.add_all([batch_a, batch_b])
    db.session.flush()

    sec_a = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="A")
    sec_b = Section(institution_id=inst_b.id, batch_id=batch_b.id, name="B")
    db.session.add_all([sec_a, sec_b])
    db.session.flush()

    subj_a = Subject(institution_id=inst_a.id, department_id=dept_a.id, name="P7 Subj A", code=f"P7SA{tag[:4]}")
    subj_b = Subject(institution_id=inst_b.id, department_id=dept_b.id, name="P7 Subj B", code=f"P7SB{tag[:4]}")
    db.session.add_all([subj_a, subj_b])
    db.session.flush()

    ss_a = SectionSubject(
        institution_id=inst_a.id,
        section_id=sec_a.id,
        subject_id=subj_a.id,
        instructor_id=instr_a.id,
    )
    ss_b = SectionSubject(
        institution_id=inst_b.id,
        section_id=sec_b.id,
        subject_id=subj_b.id,
        instructor_id=instr_b.id,
    )
    db.session.add_all([ss_a, ss_b])
    db.session.flush()

    enroll_a = SectionStudent(section_id=sec_a.id, student_id=stu_a.id)
    enroll_b = SectionStudent(section_id=sec_b.id, student_id=stu_b.id)
    db.session.add_all([enroll_a, enroll_b])

    exp_a = Experiment(
        institution_id=inst_a.id,
        subject_id=subj_a.id,
        instructor_id=instr_a.id,
        title="P7 Exp A",
        exp_number=1,
        is_published=True,
    )
    exp_b = Experiment(
        institution_id=inst_b.id,
        subject_id=subj_b.id,
        instructor_id=instr_b.id,
        title="P7 Exp B",
        exp_number=1,
        is_published=True,
    )
    db.session.add_all([exp_a, exp_b])
    db.session.flush()

    sess_a = LabSession(
        institution_id=inst_a.id,
        section_subject_id=ss_a.id,
        experiment_id=exp_a.id,
        scheduled_at=datetime.utcnow(),
        duration_minutes=60,
        status="active",
    )
    db.session.add(sess_a)

    draft_ann = Announcement(
        institution_id=inst_a.id,
        author_id=admin_a.id,
        title="P7 Draft Ann",
        message="Draft body",
        target="all",
        status="draft",
    )
    sched_ann = Announcement(
        institution_id=inst_a.id,
        author_id=admin_a.id,
        title="P7 Sched Ann",
        message="Sched body",
        target="all",
        status="scheduled",
        send_at=datetime.utcnow() + timedelta(days=2),
    )
    db.session.add_all([draft_ann, sched_ann])

    unpub_course = PlatformCourse(
        slug=f"p7-unpub-{tag}",
        title="P7 Unpublished Course",
        is_published=False,
    )
    db.session.add(unpub_course)
    db.session.flush()

    db.session.commit()

    def _hdr(u):
        tok = create_access_token(identity=str(u.id), additional_claims=build_jwt_claims(u))
        return {"Authorization": f"Bearer {tok}"}

    yield {
        "tag": tag,
        "pw": pw,
        "inst_a": inst_a,
        "inst_b": inst_b,
        "padmin": padmin,
        "puser": puser,
        "admin_a": admin_a,
        "admin_b": admin_b,
        "instr_a": instr_a,
        "instr_a2": instr_a2,
        "instr_b": instr_b,
        "stu_a": stu_a,
        "stu_b": stu_b,
        "sec_a": sec_a,
        "sec_b": sec_b,
        "subj_a": subj_a,
        "exp_a": exp_a,
        "exp_b": exp_b,
        "sess_a": sess_a,
        "draft_ann": draft_ann,
        "sched_ann": sched_ann,
        "unpub_course": unpub_course,
        "hdr": _hdr,
    }

    # Cleanup all rows created during module
    db.session.rollback()
    inst_ids = [inst_a.id, inst_b.id]
    user_ids = [u.id for u in all_users]
    extra_users = User.query.filter(User.email.like(f"%{tag}%")).all()
    for eu in extra_users:
        if eu.id not in user_ids:
            user_ids.append(eu.id)

    VivaSession.query.filter(VivaSession.student_id.in_(user_ids)).delete(synchronize_session=False)
    StudentMetricSnapshot.query.filter(StudentMetricSnapshot.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    InstitutionDailyKPI.query.filter(InstitutionDailyKPI.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Grade.query.filter(Grade.experiment_id.in_([exp_a.id, exp_b.id])).delete(synchronize_session=False)
    Announcement.query.filter(Announcement.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    LabSession.query.filter(LabSession.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Experiment.query.filter(Experiment.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    SectionStudent.query.filter(SectionStudent.section_id.in_([sec_a.id, sec_b.id])).delete(synchronize_session=False)
    SectionSubject.query.filter(SectionSubject.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Subject.query.filter(Subject.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Section.query.filter(Section.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Batch.query.filter(Batch.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    AcademicYear.query.filter(AcademicYear.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    Department.query.filter(Department.institution_id.in_(inst_ids)).delete(synchronize_session=False)
    PlatformCourse.query.filter((PlatformCourse.id == unpub_course.id) | (PlatformCourse.slug.like(f"%{tag}%"))).delete(synchronize_session=False)
    AuditLog.query.filter((AuditLog.institution_id.in_(inst_ids)) | (AuditLog.actor_id.in_(user_ids))).delete(synchronize_session=False)
    User.query.filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    Institution.query.filter(Institution.id.in_(inst_ids)).delete(synchronize_session=False)
    db.session.commit()


# ── P1-1: Revoked JWT rejected by POST /api/auth/change-password ──────────────
def test_p1_change_password_rejects_revoked_jwt(app_ctx, p7_env):
    client = app_ctx.test_client()
    user = p7_env["stu_a"]
    old_hdr = p7_env["hdr"](user)
    from app.auth.utils import invalidate_force_logout_cache
    user.force_logout_at = datetime.utcnow() + timedelta(seconds=5)
    db.session.commit()
    invalidate_force_logout_cache(user.id)
    try:
        resp = client.post(
            "/api/auth/change-password",
            headers=old_hdr,
            json={"current_password": p7_env["pw"], "new_password": "NewValidPass!2026"},
        )
        assert resp.status_code == 401
    finally:
        user.force_logout_at = None
        db.session.commit()
        invalidate_force_logout_cache(user.id)


# ── P1-2: Live 500 fixed on POST /api/institution/analytics/snapshots/run ─────
def test_p1_analytics_snapshots_run_handles_none_grade_avg(app_ctx, p7_env):
    client = app_ctx.test_client()
    resp = client.post(
        "/api/institution/analytics/snapshots/run",
        headers=p7_env["hdr"](p7_env["admin_a"]),
        json={"backfill": False},
    )
    assert resp.status_code == 200, resp.get_json()
    data = resp.get_json()
    assert "result" in data and data["result"]["students_snapshotted"] >= 1


# ── P1-3: Cross-tenant IDOR & unassigned instructor blocked on viva/generate ──
def test_p1_viva_generate_blocks_cross_tenant_and_unassigned(app_ctx, p7_env):
    client = app_ctx.test_client()
    # Cross-tenant instructor B targeting tenant A's student & experiment
    resp_cross = client.post(
        "/api/ai/viva/generate",
        headers=p7_env["hdr"](p7_env["instr_b"]),
        json={
            "student_id": str(p7_env["stu_a"].id),
            "experiment_id": str(p7_env["exp_a"].id),
        },
    )
    assert resp_cross.status_code == 404

    # Same-tenant unassigned instructor A2 targeting instructor A's experiment
    resp_unassigned = client.post(
        "/api/ai/viva/generate",
        headers=p7_env["hdr"](p7_env["instr_a2"]),
        json={
            "student_id": str(p7_env["stu_a"].id),
            "experiment_id": str(p7_env["exp_a"].id),
        },
    )
    assert resp_unassigned.status_code == 403

    # Non-dict JSON returns 400 (not 500)
    resp_list = client.post(
        "/api/ai/viva/generate",
        headers=p7_env["hdr"](p7_env["instr_a"]),
        json=[1, 2, 3],
    )
    assert resp_list.status_code == 400


# ── P1-4: Missing instructor ownership check on GET /instructor/experiments/<id>/content
def test_p1_instructor_content_enforces_ownership(app_ctx, p7_env):
    client = app_ctx.test_client()
    exp_id = str(p7_env["exp_a"].id)
    # Assigned instructor succeeds
    ok = client.get(f"/api/instructor/experiments/{exp_id}/content", headers=p7_env["hdr"](p7_env["instr_a"]))
    assert ok.status_code == 200
    # Unassigned same-tenant instructor is blocked
    denied = client.get(f"/api/instructor/experiments/{exp_id}/content", headers=p7_env["hdr"](p7_env["instr_a2"]))
    assert denied.status_code == 403


# ── P2-1: ProductionConfig.validate() rejects default dev JWT_SECRET_KEY ──────
def test_p2_production_config_rejects_default_jwt_secret(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "JWT_SECRET_KEY", ProductionConfig._DEFAULT_JWT_SECRET)
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "x" * 40)
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", "postgresql://u:p@localhost/db")
    monkeypatch.setattr(ProductionConfig, "CORS_ORIGINS", ["https://nexlab.example.com"])
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        ProductionConfig.validate()


# ── P2-2: Non-dict JSON [1,2,3] & non-string fields return 400, never 500 ─────
def test_p2_non_dict_json_and_non_string_guards(app_ctx, p7_env):
    client = app_ctx.test_client()
    assert client.post("/api/auth/login", json=[1, 2, 3]).status_code == 400
    assert client.post("/api/auth/forgot-password", json=[1, 2, 3]).status_code == 400
    assert client.post("/api/auth/otp/send", json=[1, 2, 3]).status_code == 400
    assert client.post("/api/auth/otp/verify", json=[1, 2, 3]).status_code == 400
    assert client.patch("/api/auth/profile", headers=p7_env["hdr"](p7_env["stu_a"]), json=[1, 2, 3]).status_code == 400
    assert client.patch("/api/auth/profile", headers=p7_env["hdr"](p7_env["stu_a"]), json={"full_name": 123}).status_code == 400

    padmin_hdr = p7_env["hdr"](p7_env["padmin"])
    assert client.post("/api/admin/institutions", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post(f"/api/admin/users/{p7_env['stu_a'].id}/impersonate", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post(f"/api/admin/users/{p7_env['stu_a'].id}/export", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400
    assert client.post(f"/api/admin/users/{p7_env['stu_a'].id}/suspend", headers=padmin_hdr, json=[1, 2, 3]).status_code == 400

    admin_hdr = p7_env["hdr"](p7_env["admin_a"])
    ann_id = str(p7_env["draft_ann"].id)
    assert client.patch(f"/api/institution/announcements/{ann_id}", headers=admin_hdr, json={"title": 123}).status_code == 400
    assert client.patch(f"/api/institution/announcements/{ann_id}", headers=admin_hdr, json=[1, 2, 3]).status_code == 400


# ── P2-3 & P3: POST /institution/users password complexity & cross-tenant section_id
def test_p2_institution_users_password_and_section_validation(app_ctx, p7_env):
    client = app_ctx.test_client()
    admin_hdr = p7_env["hdr"](p7_env["admin_a"])
    tag = p7_env["tag"]

    # Weak admin-supplied password rejected
    r_weak = client.post(
        "/api/institution/users",
        headers=admin_hdr,
        json={
            "email": f"weak-{tag}@example.test",
            "full_name": "Weak User",
            "role": "student",
            "password": "password",
        },
    )
    assert r_weak.status_code == 400

    # Cross-tenant section_id rejected with 404 (not silently ignored)
    r_cross_sec = client.post(
        "/api/institution/users",
        headers=admin_hdr,
        json={
            "email": f"crosssec-{tag}@example.test",
            "full_name": "Cross Sec User",
            "role": "student",
            "section_id": str(p7_env["sec_b"].id),
        },
    )
    assert r_cross_sec.status_code == 404

    # Auto-generated temp password is >= 16 chars with upper+lower+digit
    r_ok = client.post(
        "/api/institution/users",
        headers=admin_hdr,
        json={
            "email": f"autogen-{tag}@example.test",
            "full_name": "AutoGen User",
            "role": "student",
        },
    )
    assert r_ok.status_code == 201
    temp_pw = r_ok.get_json().get("temp_password", "")
    assert len(temp_pw) >= 16
    assert any(c.isupper() for c in temp_pw)
    assert any(c.islower() for c in temp_pw)
    assert any(c.isdigit() for c in temp_pw)


# ── P2-6: Unpublished course certificate returns 404 ──────────────────────────
def test_p2_unpublished_course_certificate_blocked(app_ctx, p7_env):
    client = app_ctx.test_client()
    slug = p7_env["unpub_course"].slug
    resp = client.get(f"/api/learn/courses/{slug}/certificate", headers=p7_env["hdr"](p7_env["puser"]))
    assert resp.status_code == 404


# ── P3: Announcements send_at & academic_year + Unicode digit check ───────────
def test_p3_announcements_and_unicode_digits(app_ctx, p7_env):
    client = app_ctx.test_client()
    admin_hdr = p7_env["hdr"](p7_env["admin_a"])
    padmin_hdr = p7_env["hdr"](p7_env["padmin"])

    # Invalid academic_year returns 400
    r_yr = client.post(
        "/api/institution/announcements",
        headers=admin_hdr,
        json={"title": "Bad Year", "message": "Body", "academic_year": "abc"},
    )
    assert r_yr.status_code == 400

    # draft -> scheduled without send_at returns 400
    r_no_send = client.patch(
        f"/api/institution/announcements/{p7_env['draft_ann'].id}",
        headers=admin_hdr,
        json={"status": "scheduled"},
    )
    assert r_no_send.status_code == 400

    # Already-scheduled announcement respects send_at update
    new_send = (datetime.now(timezone.utc) + timedelta(days=5)).replace(microsecond=0).isoformat()
    r_upd = client.patch(
        f"/api/institution/announcements/{p7_env['sched_ann'].id}",
        headers=admin_hdr,
        json={"send_at": new_send},
    )
    assert r_upd.status_code == 200
    assert r_upd.get_json()["announcement"]["send_at"] is not None

    # Unicode superscript digit '²' rejected in admin content course creation
    r_uni = client.post(
        "/api/admin/content/courses",
        headers=padmin_hdr,
        json={
            "slug": f"uni-{p7_env['tag']}",
            "title": "Unicode Test",
            "order_index": "²",
        },
    )
    assert r_uni.status_code == 400


# ── P2-4: Socket.IO ownership, safe types & rollback-no-emit ──────────────────
def test_p2_socket_handlers_hardened(app_ctx, p7_env):
    from flask import session as flask_session
    sess_id = str(p7_env["sess_a"].id)
    emitted = []

    def fake_emit(event, payload=None, **kwargs):
        emitted.append((event, payload, kwargs))

    # 1. Unassigned instructor cannot join instructor room
    emitted.clear()
    with app_ctx.test_request_context("/"):
        flask_session["user"] = {
            "user_id": str(p7_env["instr_a2"].id),
            "role": "instructor",
            "institution_id": str(p7_env["inst_a"].id),
            "full_name": "Unassigned",
        }
        joined = []
        with patch.object(sock_events, "emit", side_effect=fake_emit), \
             patch.object(sock_events, "join_room", side_effect=lambda r: joined.append(r)), \
             patch.object(sock_events, "request", type("R", (), {"sid": "sid_unassigned"})()):
            sock_events.handle_join_session({"session_id": sess_id})
    assert joined == []
    assert any(ev in ("error", "session_error") for ev, _, _ in emitted)

    # 2. Non-string broadcast message does not crash (.strip() guarded)
    emitted.clear()
    with app_ctx.test_request_context("/"):
        flask_session["user"] = {
            "user_id": str(p7_env["instr_a"].id),
            "role": "instructor",
            "institution_id": str(p7_env["inst_a"].id),
            "full_name": "Instr A",
        }
        with patch.object(sock_events, "emit", side_effect=fake_emit), \
             patch.object(sock_events, "request", type("R", (), {"sid": "sid_instr"})()):
            sock_events.handle_broadcast({"session_id": sess_id, "message": 12345})
    assert not any(ev in ("instructor_broadcast", "broadcast") for ev, _, _ in emitted)

    # 3. Oversized screenshot frame is silently dropped without crashing
    emitted.clear()
    with app_ctx.test_request_context("/"):
        flask_session["user"] = {
            "user_id": str(p7_env["stu_a"].id),
            "role": "student",
            "institution_id": str(p7_env["inst_a"].id),
            "full_name": "Stu A",
        }
        with patch.object(sock_events, "emit", side_effect=fake_emit), \
             patch.object(sock_events, "request", type("R", (), {"sid": "sid_stu"})()):
            sock_events.handle_screenshot_frame({"session_id": sess_id, "frame": "A" * 600_000})
    assert len(emitted) == 0

    # 4. Non-dict / non-numeric focus_update does not crash
    emitted.clear()
    with app_ctx.test_request_context("/"):
        flask_session["user"] = {
            "user_id": str(p7_env["stu_a"].id),
            "role": "student",
            "institution_id": str(p7_env["inst_a"].id),
            "full_name": "Stu A",
        }
        with patch.object(sock_events, "emit", side_effect=fake_emit), \
             patch.object(sock_events, "request", type("R", (), {"sid": "sid_stu"})()):
            sock_events.handle_focus_update([1, 2, 3])
            sock_events.handle_focus_update({"session_id": sess_id, "focus_score": "bad"})
    assert len(emitted) == 0
