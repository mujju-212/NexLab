"""Milestone 5 backend verification:
- 6-toggle ProctorPolicy persistence on session schedule/patch + attention_flags_count
- Timed Exam configurable grace_seconds, MCQ option validation, question_snapshot validation
- Student Locked Exam Banner payload (is_locked, lock_reason, lock_message, grace_seconds)
- Instructor Timed Exam Live Monitor (/live) & Force Submit (/force-submit)
"""
from datetime import datetime, timedelta
import uuid
import pytest
import bcrypt

from app import create_app, db
from app.models.institution import Institution
from app.models.user import User
from app.models.subject import Subject
from app.models.academic import AcademicYear, Batch, Section, SectionSubject, SectionStudent
from app.models.session import LabSession
from app.models.exam import Exam, ExamQuestion, ExamAttempt
from app.models.proctor_event import ProctorEvent


@pytest.fixture
def m5_env():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        pw = bcrypt.hashpw(b'Pass1234!', bcrypt.gensalt()).decode()
        inst = Institution(id=str(uuid.uuid4()), name='M5 Uni', code='M5U')
        db.session.add(inst)
        db.session.flush()

        instructor = User(
            id=str(uuid.uuid4()), institution_id=inst.id, role='instructor',
            email='inst.m5@nexlab.edu', password_hash=pw, full_name='Prof M5', is_active=True,
        )
        student = User(
            id=str(uuid.uuid4()), institution_id=inst.id, role='student',
            email='stu.m5@nexlab.edu', password_hash=pw, full_name='Asha M5',
            roll_number='CS501', is_active=True,
        )
        db.session.add_all([instructor, student])
        db.session.flush()

        subj = Subject(
            id=str(uuid.uuid4()), institution_id=inst.id, name='Algorithms',
            code='CS301', is_active=True,
        )
        ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label='2026-27', is_active=True)
        db.session.add(ay)
        db.session.flush()
        batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=ay.id, name='2026')
        db.session.add(batch)
        db.session.flush()
        sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name='Sec A')
        db.session.add_all([subj, sec])
        db.session.flush()

        ss = SectionSubject(
            id=str(uuid.uuid4()), institution_id=inst.id,
            section_id=sec.id, subject_id=subj.id, instructor_id=instructor.id,
        )
        db.session.add(ss)
        db.session.add(SectionStudent(section_id=sec.id, student_id=student.id))
        db.session.commit()

        client = app.test_client()

        def _auth(email):
            r = client.post('/api/auth/login', json={'email': email, 'password': 'Pass1234!'})
            assert r.status_code == 200, r.get_json()
            tok = r.get_json().get('access_token') or r.get_json().get('token')
            return {'Authorization': f'Bearer {tok}'}

        yield {
            'app': app,
            'client': client,
            'inst_hdr': _auth('inst.m5@nexlab.edu'),
            'stu_hdr': _auth('stu.m5@nexlab.edu'),
            'institution_id': inst.id,
            'subject_id': subj.id,
            'section_subject_id': ss.id,
            'instructor_id': instructor.id,
            'student_id': student.id,
        }
        db.session.remove()
        db.drop_all()


def test_session_six_proctor_toggles_and_attention_flags(m5_env):
    c = m5_env['client']
    hdr = m5_env['inst_hdr']
    start = (datetime.utcnow() + timedelta(hours=2)).isoformat() + 'Z'
    r = c.post('/api/instructor/sessions', headers=hdr, json={
        'section_subject_id': m5_env['section_subject_id'],
        'title': 'Graphs Live Lab',
        'scheduled_at': start,
        'duration_minutes': 90,
        'proctor_policy': {
            'lockdown_fullscreen': True,
            'block_copy_paste': False,
            'block_tab_switch': True,
            'plagiarism_scan': True,
            'focus_ml': False,
            'webcam_required': True,
        },
    })
    assert r.status_code == 201, r.get_json()
    sess = r.get_json()['session']
    pp = sess['proctor_policy']
    assert pp == {
        'lockdown_fullscreen': True,
        'block_copy_paste': False,
        'block_tab_switch': True,
        'plagiarism_scan': True,
        'focus_ml': False,
        'webcam_required': True,
    }
    assert sess['attention_flags_count'] == 0

    # Add a ProctorEvent and patch toggles
    db.session.add(ProctorEvent(
        institution_id=m5_env['institution_id'],
        session_id=sess['id'],
        student_id=m5_env['student_id'],
        event_type='tab_switch',
        severity='high',
    ))
    db.session.commit()

    r2 = c.patch(f"/api/instructor/sessions/{sess['id']}", headers=hdr, json={
        'proctor_policy': {'webcam_required': False, 'focus_ml': True},
    })
    assert r2.status_code == 200, r2.get_json()
    s2 = r2.get_json()['session']
    assert s2['proctor_policy']['webcam_required'] is False
    assert s2['proctor_policy']['focus_ml'] is True
    assert s2['proctor_policy']['block_tab_switch'] is True
    assert s2['attention_flags_count'] == 1


def test_exam_grace_seconds_mcq_validation_and_locked_banner(m5_env):
    c = m5_env['client']
    ih = m5_env['inst_hdr']
    sh = m5_env['stu_hdr']

    # Invalid grace_seconds rejected
    r_bad = c.post('/api/instructor/exams', headers=ih, json={
        'subject_id': m5_env['subject_id'],
        'title': 'Bad Grace',
        'grace_seconds': 999,
    })
    assert r_bad.status_code == 400

    # Create upcoming exam with custom 45s grace_seconds
    r = c.post('/api/instructor/exams', headers=ih, json={
        'subject_id': m5_env['subject_id'],
        'title': 'Midterm Timed Exam',
        'exam_type': 'mcq',
        'duration_minutes': 20,
        'grace_seconds': 45,
        'available_from': (datetime.utcnow() + timedelta(hours=1)).isoformat() + 'Z',
        'due_at': (datetime.utcnow() + timedelta(hours=3)).isoformat() + 'Z',
    })
    assert r.status_code == 201, r.get_json()
    exam = r.get_json()['exam']
    assert exam['grace_seconds'] == 45

    # Reject MCQ with < 2 non-empty options
    r_qbad = c.post(f"/api/instructor/exams/{exam['id']}/questions", headers=ih, json={
        'question_type': 'mcq',
        'prompt': 'Only one choice?',
        'options': ['Only A', '   '],
        'correct_answer': 'A',
    })
    assert r_qbad.status_code == 400

    # Add valid MCQ & publish
    r_q = c.post(f"/api/instructor/exams/{exam['id']}/questions", headers=ih, json={
        'question_type': 'mcq',
        'prompt': 'Time complexity of binary search?',
        'options': ['O(1)', 'O(log n)', 'O(n)', 'O(n log n)'],
        'correct_answer': 'B',
        'points': 10,
    })
    assert r_q.status_code == 201, r_q.get_json()

    r_pub = c.patch(f"/api/instructor/exams/{exam['id']}", headers=ih, json={'is_published': True})
    assert r_pub.status_code == 200

    # Student detail sees Locked Exam Banner payload (upcoming)
    r_det = c.get(f"/api/student/exams/{exam['id']}", headers=sh)
    assert r_det.status_code == 200, r_det.get_json()
    d = r_det.get_json()
    assert d['is_locked'] is True
    assert d['lock_reason'] == 'upcoming'
    assert d['grace_seconds'] == 45
    assert 'not opened yet' in (d['lock_message'] or '').lower()


def test_exam_live_monitor_and_force_submit(m5_env):
    c = m5_env['client']
    ih = m5_env['inst_hdr']
    sh = m5_env['stu_hdr']

    now = datetime.utcnow()
    r = c.post('/api/instructor/exams', headers=ih, json={
        'subject_id': m5_env['subject_id'],
        'title': 'Live Monitor Quiz',
        'exam_type': 'mcq',
        'duration_minutes': 30,
        'grace_seconds': 25,
        'proctor_focus_enabled': True,
        'available_from': (now - timedelta(minutes=5)).isoformat() + 'Z',
        'due_at': (now + timedelta(hours=1)).isoformat() + 'Z',
    })
    assert r.status_code == 201
    eid = r.get_json()['exam']['id']

    rq = c.post(f'/api/instructor/exams/{eid}/questions', headers=ih, json={
        'question_type': 'mcq',
        'prompt': '2 + 2 = ?',
        'options': ['3', '4', '5'],
        'correct_answer': 'B',
        'points': 5,
    })
    assert rq.status_code == 201
    qid = rq.get_json()['question']['id']

    assert c.patch(f'/api/instructor/exams/{eid}', headers=ih, json={'is_published': True}).status_code == 200

    # Student starts attempt and saves answer + records a violation
    rs = c.post(f'/api/student/exams/{eid}/start', headers=sh)
    assert rs.status_code == 201, rs.get_json()
    start_data = rs.get_json()
    assert start_data['grace_seconds'] == 25
    att_id = start_data['attempt']['id']

    assert c.post(f'/api/student/exams/{eid}/attempt/{att_id}/save', headers=sh, json={
        'answers': {qid: 'B'},
    }).status_code == 200
    assert c.post(f'/api/student/exams/{eid}/attempt/{att_id}/violation', headers=sh, json={
        'event_type': 'tab_switch',
    }).status_code == 201

    # Instructor opens Live Monitor
    rl = c.get(f'/api/instructor/exams/{eid}/live', headers=ih)
    assert rl.status_code == 200, rl.get_json()
    live = rl.get_json()
    assert live['summary']['active_count'] == 1
    assert live['summary']['flagged_count'] == 1
    stu_row = live['students'][0]
    assert stu_row['answered_count'] == 1
    assert stu_row['violations_count'] == 1
    assert stu_row['needs_attention'] is True

    # Instructor force-submits the student attempt
    rf = c.post(f'/api/instructor/exams/{eid}/force-submit', headers=ih, json={'attempt_id': att_id})
    assert rf.status_code == 200, rf.get_json()
    assert rf.get_json()['submitted_count'] == 1

    # Live Monitor now shows submitted_count == 1, active_count == 0, score == 100
    rl2 = c.get(f'/api/instructor/exams/{eid}/live', headers=ih)
    live2 = rl2.get_json()
    assert live2['summary']['active_count'] == 0
    assert live2['summary']['submitted_count'] == 1
    assert live2['students'][0]['status'] == 'submitted'
    assert live2['students'][0]['score'] == 100.0
