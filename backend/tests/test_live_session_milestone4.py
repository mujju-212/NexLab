"""Milestone 4 backend tests: Live Session Teaching -> Lab -> Monitoring flow."""
import uuid
from datetime import datetime, timedelta

import pytest
from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import Department, AcademicYear, Batch, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment, ContentPage, ContentModule, ContentProgress
from app.models.session import LabSession, SessionAttendance
from app.models.submission import CodeAttempt


@pytest.fixture
def app():
    application = create_app('testing')
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _auth_header(app, user_id, inst_id, role='student'):
    from flask_jwt_extended import create_access_token
    with app.app_context():
        token = create_access_token(
            identity=user_id,
            additional_claims={'role': role, 'institution_id': inst_id},
        )
    return {'Authorization': f'Bearer {token}'}


def _seed_live_session(app):
    with app.app_context():
        inst = Institution(id=str(uuid.uuid4()), name='M4 Univ', code=f'M4{uuid.uuid4().hex[:4]}', is_active=True)
        db.session.add(inst); db.session.flush()

        dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name='CS', code='CS')
        db.session.add(dept); db.session.flush()

        subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name='OS Lab', code='CS302')
        db.session.add(subj); db.session.flush()

        prof = User(id=str(uuid.uuid4()), institution_id=inst.id, email=f'prof_{uuid.uuid4().hex[:6]}@m4.edu', full_name='Prof M4', role='instructor', password_hash='x', is_active=True, status='active')
        stu = User(id=str(uuid.uuid4()), institution_id=inst.id, email=f'stu_{uuid.uuid4().hex[:6]}@m4.edu', full_name='Ravi Kumar', role='student', password_hash='x', is_active=True, status='active')
        db.session.add_all([prof, stu]); db.session.flush()

        ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label='2025-26', is_active=True)
        db.session.add(ay); db.session.flush()
        batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, year_id=ay.id, name='Batch A')
        db.session.add(batch); db.session.flush()
        sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name='Sec 1')
        db.session.add(sec); db.session.flush()
        db.session.add(SectionStudent(section_id=sec.id, student_id=stu.id))
        ss = SectionSubject(institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=prof.id)
        db.session.add(ss); db.session.flush()

        exp = Experiment(
            id=str(uuid.uuid4()), institution_id=inst.id, subject_id=subj.id, instructor_id=prof.id,
            exp_number=1, title='Process Scheduling', aim='Implement Round Robin.', is_published=True,
        )
        db.session.add(exp); db.session.flush()

        page = ContentPage(id=str(uuid.uuid4()), experiment_id=exp.id, title='Lab Steps', display_order=0, is_live=True)
        db.session.add(page); db.session.flush()

        m_md = ContentModule(experiment_id=exp.id, page_id=page.id, module_type='markdown', title='Intro', content_data={'md': 'Hi'}, display_order=0)
        m_quiz = ContentModule(experiment_id=exp.id, page_id=page.id, module_type='quiz', title='Quick Check', content_data={'pass_threshold': 60}, display_order=1)
        db.session.add_all([m_md, m_quiz]); db.session.flush()

        # Student completed Intro but NOT the quiz yet (so gate_passed is False, soft badge only!)
        db.session.add(ContentProgress(student_id=stu.id, module_id=m_md.id, completed=True))

        now = datetime.utcnow()
        sess = LabSession(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            section_subject_id=ss.id,
            experiment_id=exp.id,
            scheduled_at=now - timedelta(minutes=5),
            started_at=now - timedelta(minutes=5),
            duration_minutes=90,
            status='active',
            current_mode='briefing',
            jitsi_room_name=f'nexlab-{uuid.uuid4().hex[:8]}',
            focus_ml_enabled=False,
            lockdown_enabled=False,
        )
        db.session.add(sess)
        db.session.flush()

        # CodeAttempt without CodeVersion to test fallback in student-code endpoint
        att = CodeAttempt(
            student_id=stu.id,
            experiment_id=exp.id,
            session_id=sess.id,
            attempt_number=1,
            language='python',
            files={'main.py': 'print("round robin")\n'},
            compile_status='Accepted',
            test_cases_passed=2,
            test_cases_total=2,
            weighted_score=100.0,
            is_final_submission=False,
        )
        db.session.add(att)
        db.session.commit()

        return {
            'inst_id': inst.id, 'prof_id': prof.id, 'stu_id': stu.id,
            'sess_id': sess.id, 'exp_id': exp.id, 'page_id': page.id, 'quiz_id': m_quiz.id,
        }


def test_soft_prelab_progress_and_live_page_state_in_check_gate(app, client):
    s = _seed_live_session(app)
    prof_hdr = _auth_header(app, s['prof_id'], s['inst_id'], role='instructor')
    stu_hdr = _auth_header(app, s['stu_id'], s['inst_id'], role='student')

    # Instructor launches page and quiz
    r_lp = client.post(f"/api/instructor/sessions/{s['sess_id']}/launch-page", json={'page_id': s['page_id'], 'timer_sec': 300}, headers=prof_hdr)
    assert r_lp.status_code == 200
    r_lq = client.post(f"/api/instructor/sessions/{s['sess_id']}/launch-quiz", json={'module_id': s['quiz_id']}, headers=prof_hdr)
    assert r_lq.status_code == 200

    # Student check-gate allows entry (soft badge) and returns prelab_progress + live_page_state
    r_gate = client.get(f"/api/student/sessions/{s['sess_id']}/check-gate", headers=stu_hdr)
    assert r_gate.status_code == 200
    body = r_gate.get_json()
    assert body['can_join_live'] is True
    assert body['gate_passed'] is False
    assert body['prelab_progress']['completed_modules'] == 1
    assert body['prelab_progress']['total_modules'] == 2
    assert body['prelab_progress']['total_quizzes'] == 1
    assert body['prelab_progress']['completed_quizzes'] == 0
    assert body['live_page_state']['current_page_id'] == s['page_id']
    assert body['live_page_state']['launched_quiz_module_id'] == s['quiz_id']


def test_student_code_snapshot_falls_back_to_code_attempt(app, client):
    s = _seed_live_session(app)
    prof_hdr = _auth_header(app, s['prof_id'], s['inst_id'], role='instructor')

    r = client.get(f"/api/instructor/sessions/{s['sess_id']}/student-code/{s['stu_id']}", headers=prof_hdr)
    assert r.status_code == 200
    body = r.get_json()
    assert body['source'] == 'code_attempt'
    assert 'round robin' in body['files']['main.py']
    assert body['test_cases_passed'] == 2
    assert body['weighted_score'] == 100.0


def test_remove_student_persists_attendance_and_blocks_rejoin(app, client):
    s = _seed_live_session(app)
    prof_hdr = _auth_header(app, s['prof_id'], s['inst_id'], role='instructor')
    stu_hdr = _auth_header(app, s['stu_id'], s['inst_id'], role='student')

    r_rm = client.post(
        f"/api/instructor/sessions/{s['sess_id']}/video-control",
        json={'action': 'remove', 'student_id': s['stu_id']},
        headers=prof_hdr,
    )
    assert r_rm.status_code == 200

    # Verify SessionAttendance persisted as removed
    with app.app_context():
        att = SessionAttendance.query.filter_by(session_id=s['sess_id'], student_id=s['stu_id']).first()
        assert att is not None
        assert att.status == 'removed'
        assert att.left_at is not None

    # Verify check-gate blocks immediate rejoin
    r_gate = client.get(f"/api/student/sessions/{s['sess_id']}/check-gate", headers=stu_hdr)
    assert r_gate.status_code == 200
    body = r_gate.get_json()
    assert body['removed'] is True
    assert body['can_join_live'] is False
    assert 'removed' in (body['window_message'] or '').lower()
