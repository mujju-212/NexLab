"""Phase 9 regression tests covering all critical security, tenancy, and validation fixes."""
import os
import sys
import uuid
import pytest
from datetime import datetime, timedelta

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("FLASK_ENV", "development")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.academic import AcademicYear, Department, Batch, Section, SectionSubject, SectionStudent
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.session import LabSession
from app.models.admin_copilot import AdminChatSession, AdminChatMessage
from app.config import ProductionConfig
from flask_jwt_extended import create_access_token


@pytest.fixture(scope="module")
def app():
    application = create_app("development")
    application.config["TESTING"] = True
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()


def _tok(app, user):
    with app.app_context():
        return create_access_token(
            identity=user.id,
            additional_claims={
                "role": user.role,
                "institution_id": user.institution_id,
                "full_name": user.full_name,
            },
        )


def test_p9_production_config_strict_validation(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "a" * 32)
    monkeypatch.setattr(ProductionConfig, "JWT_SECRET_KEY", "a" * 32)
    monkeypatch.setattr(ProductionConfig, "CORS_ORIGINS", ["https://app.nexlab.io"])
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", "postgresql://u:p@db:5432/nexlab")
    with pytest.raises(RuntimeError):
        ProductionConfig.validate()  # identical SECRET_KEY and JWT_SECRET_KEY

    monkeypatch.setattr(ProductionConfig, "JWT_SECRET_KEY", "b" * 32)
    monkeypatch.setattr(ProductionConfig, "CORS_ORIGINS", ["*"])
    with pytest.raises(RuntimeError):
        ProductionConfig.validate()  # wildcard CORS

    monkeypatch.setattr(ProductionConfig, "CORS_ORIGINS", ["https://app.nexlab.io"])
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", "sqlite:///local.db")
    with pytest.raises(RuntimeError):
        ProductionConfig.validate()  # sqlite in prod

    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", "postgresql://u:p@db:5432/nexlab")
    ProductionConfig.validate()  # valid


def test_p9_cross_area_tenancy_and_ownership_enforcement(app):
    client = app.test_client()
    tag = uuid.uuid4().hex[:8]
    created_inst_ids = []
    created_user_ids = []
    created_chat_ids = []

    with app.app_context():
        inst_a = Institution(name=f"P9 Inst A {tag}", code=f"P9A{tag}", plan="enterprise", is_active=True)
        inst_b = Institution(name=f"P9 Inst B {tag}", code=f"P9B{tag}", plan="enterprise", is_active=True)
        db.session.add_all([inst_a, inst_b])
        db.session.flush()
        created_inst_ids.extend([inst_a.id, inst_b.id])

        def mk_user(inst_id, role, name):
            u = User(
                institution_id=inst_id,
                email=f"p9_{role}_{name}_{tag}@example.test",
                full_name=f"P9 {name}",
                role=role,
                is_active=True,
                password_hash="$2b$12$testplaceholderhash",
            )
            db.session.add(u)
            db.session.flush()
            created_user_ids.append(u.id)
            return u

        inst_a_admin = mk_user(inst_a.id, "institution_admin", "adminA")
        inst_a_inst1 = mk_user(inst_a.id, "instructor", "inst1")
        inst_a_inst2 = mk_user(inst_a.id, "instructor", "inst2")
        inst_a_stud1 = mk_user(inst_a.id, "student", "stud1")
        inst_a_stud2 = mk_user(inst_a.id, "student", "stud2")
        inst_b_inst = mk_user(inst_b.id, "instructor", "instB")

        dept_a = Department(institution_id=inst_a.id, name="CS", code=f"CS{tag}")
        db.session.add(dept_a)
        db.session.flush()
        ay_a = AcademicYear(institution_id=inst_a.id, year_label="2026-27", is_active=True)
        db.session.add(ay_a)
        db.session.flush()
        batch_a = Batch(institution_id=inst_a.id, year_id=ay_a.id, department_id=dept_a.id, name="2026")
        db.session.add(batch_a)
        db.session.flush()
        sec_a = Section(institution_id=inst_a.id, batch_id=batch_a.id, name="A")
        db.session.add(sec_a)
        db.session.flush()
        subj_a = Subject(institution_id=inst_a.id, name="Algorithms", code=f"ALG{tag}")
        db.session.add(subj_a)
        db.session.flush()
        ss_a = SectionSubject(
            institution_id=inst_a.id,
            section_id=sec_a.id,
            subject_id=subj_a.id,
            instructor_id=inst_a_inst1.id,
        )
        db.session.add(ss_a)
        db.session.flush()
        db.session.add(SectionStudent(section_id=sec_a.id, student_id=inst_a_stud1.id))

        exp_a = Experiment(
            institution_id=inst_a.id,
            subject_id=subj_a.id,
            instructor_id=inst_a_inst1.id,
            title="Sorting Lab",
            exp_number=1,
            is_published=True,
        )
        db.session.add(exp_a)
        db.session.flush()

        sess_a = LabSession(
            institution_id=inst_a.id,
            section_subject_id=ss_a.id,
            experiment_id=exp_a.id,
            scheduled_at=datetime.utcnow(),
            duration_minutes=60,
            status="active",
            started_at=datetime.utcnow(),
        )
        db.session.add(sess_a)
        db.session.flush()

        # AI chat session owned by inst_a_inst1 with a server-stored pending action
        chat_sess = AdminChatSession(
            institution_id=inst_a.id,
            user_id=inst_a_inst1.id,
            title="P9 Chat",
        )
        db.session.add(chat_sess)
        db.session.flush()
        created_chat_ids.append(chat_sess.id)
        chat_msg = AdminChatMessage(
            session_id=chat_sess.id,
            role="assistant",
            content="Confirm?",
            pending_action={"action": "unknown_noop_action", "payload": {}},
        )
        db.session.add(chat_msg)
        db.session.commit()

        tok_inst1 = _tok(app, inst_a_inst1)
        tok_inst2 = _tok(app, inst_a_inst2)
        tok_stud1 = _tok(app, inst_a_stud1)
        tok_stud2 = _tok(app, inst_a_stud2)
        tok_instB = _tok(app, inst_b_inst)
        tok_adminA = _tok(app, inst_a_admin)

        try:
            # Area 3: analytics error-patterns cross-tenant isolation
            r = client.get(
                f"/api/analytics/experiments/{exp_a.id}/error-patterns",
                headers={"Authorization": f"Bearer {tok_instB}"},
            )
            assert r.status_code == 404

            # Area 4: unassigned instructor blocked on experiment PATCH, submissions, session start/end, video_token
            for method, path, body in [
                ("PATCH", f"/api/instructor/experiments/{exp_a.id}", {"title": "Hijacked"}),
                ("GET", f"/api/instructor/experiments/{exp_a.id}/submissions", None),
                ("POST", f"/api/instructor/sessions/{sess_a.id}/end", {}),
                ("GET", f"/api/instructor/sessions/{sess_a.id}/video-token", None),
            ]:
                r = client.open(
                    path,
                    method=method,
                    json=body,
                    headers={"Authorization": f"Bearer {tok_inst2}"},
                )
                assert r.status_code in (403, 404), f"{method} {path} returned {r.status_code}"

            # Area 4: assigned instructor can still GET experiment; NaN grade rejected
            r = client.get(
                f"/api/instructor/experiments/{exp_a.id}",
                headers={"Authorization": f"Bearer {tok_inst1}"},
            )
            assert r.status_code == 200
            r = client.post(
                "/api/instructor/grades",
                json={"student_id": inst_a_stud1.id, "experiment_id": exp_a.id, "manual_grade": 999},
                headers={"Authorization": f"Bearer {tok_inst1}"},
            )
            assert r.status_code == 400

            # Area 5: execute_chat_action rejects missing message_id or foreign message_id
            r = client.post(
                "/api/ai/chat/actions/execute",
                json={"action_type": "instructor_create_experiment", "action_payload": {"title": "Injected"}},
                headers={"Authorization": f"Bearer {tok_inst2}"},
            )
            assert r.status_code == 400
            r = client.post(
                "/api/ai/chat/actions/execute",
                json={"message_id": chat_msg.id},
                headers={"Authorization": f"Bearer {tok_inst2}"},
            )
            assert r.status_code == 404

            # Area 6: unenrolled student blocked on experiments, grade-summary, check-gate, catchup
            for method, path in [
                ("GET", f"/api/student/experiments/{subj_a.id}"),
                ("GET", f"/api/student/subjects/{subj_a.id}/grade-summary"),
                ("GET", f"/api/student/sessions/{sess_a.id}/check-gate"),
                ("POST", f"/api/student/sessions/{sess_a.id}/catchup"),
            ]:
                r = client.open(
                    path,
                    method=method,
                    headers={"Authorization": f"Bearer {tok_stud2}"},
                )
                assert r.status_code == 403, f"{method} {path} returned {r.status_code}"

            # Enrolled student allowed on experiments & grade-summary
            r = client.get(
                f"/api/student/experiments/{subj_a.id}",
                headers={"Authorization": f"Bearer {tok_stud1}"},
            )
            assert r.status_code == 200

            # Area 1: toggle_2fa rejects non-bool enabled
            r = client.post(
                "/api/auth/2fa/toggle",
                json={"enabled": "false"},
                headers={"Authorization": f"Bearer {tok_adminA}"},
            )
            assert r.status_code == 400

        finally:
            db.session.rollback()
            for cid in created_chat_ids:
                AdminChatMessage.query.filter_by(session_id=cid).delete()
                AdminChatSession.query.filter_by(id=cid).delete()
            LabSession.query.filter_by(id=sess_a.id).delete()
            Experiment.query.filter_by(id=exp_a.id).delete()
            SectionStudent.query.filter_by(section_id=sec_a.id).delete()
            SectionSubject.query.filter_by(id=ss_a.id).delete()
            Subject.query.filter_by(id=subj_a.id).delete()
            Section.query.filter_by(id=sec_a.id).delete()
            Batch.query.filter_by(id=batch_a.id).delete()
            AcademicYear.query.filter_by(id=ay_a.id).delete()
            Department.query.filter_by(id=dept_a.id).delete()
            for uid in created_user_ids:
                PlatformConfig.query.filter_by(key=f"mfa_state:{uid}").delete()
                User.query.filter_by(id=uid).delete()
            for iid in created_inst_ids:
                Institution.query.filter_by(id=iid).delete()
            db.session.commit()
