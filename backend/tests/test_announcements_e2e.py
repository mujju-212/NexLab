"""
End-to-end backend tests for multi-level institutional announcements:
- Targeting isolation (all, students, instructors, department, academic year, batch, section, section-subject)
- Admin & Instructor full lifecycle (create, draft, schedule with timezone offset, dispatch, edit, pin, resend, delete)
- Authenticated file/media attachment upload, serving, tenant/cohort isolation, and disk cleanup
- Student feed (no Batch.academic_year crash), read, read-all, like, pinned ordering
- Instructor feed (includes dept-targeted admin notices + own drafts/scheduled, enforces access guards)
"""
import io
import os
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import Department, AcademicYear, Batch, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.announcement import Announcement, AnnouncementInteraction
from app.models.feedback import Notification
from flask_jwt_extended import create_access_token
from app.auth.utils import build_jwt_claims
from app.institution.announcements import UPLOAD_FOLDER, dispatch_due_announcements


@pytest.fixture
def env():
    app = create_app('testing')
    with app.app_context():
        db.create_all()

        # Primary institution
        inst = Institution(name='Apex Engineering', code='APEX')
        other_inst = Institution(name='Other College', code='OTHER')
        db.session.add_all([inst, other_inst])
        db.session.flush()

        # Departments
        dept_cse = Department(institution_id=inst.id, name='Computer Science', code='CSE')
        dept_ece = Department(institution_id=inst.id, name='Electronics', code='ECE')
        db.session.add_all([dept_cse, dept_ece])
        db.session.flush()

        # Academic years
        yr_2026 = AcademicYear(institution_id=inst.id, year_label='2026-27')
        yr_2025 = AcademicYear(institution_id=inst.id, year_label='2025-26')
        db.session.add_all([yr_2026, yr_2025])
        db.session.flush()

        # Batches
        batch_cse = Batch(institution_id=inst.id, department_id=dept_cse.id, year_id=yr_2026.id, name='CSE 2026')
        batch_ece = Batch(institution_id=inst.id, department_id=dept_ece.id, year_id=yr_2025.id, name='ECE 2025')
        db.session.add_all([batch_cse, batch_ece])
        db.session.flush()

        # Sections
        sec_a = Section(institution_id=inst.id, batch_id=batch_cse.id, name='A')
        sec_b = Section(institution_id=inst.id, batch_id=batch_ece.id, name='B')
        db.session.add_all([sec_a, sec_b])
        db.session.flush()

        # Users
        admin = User(email='admin@apex.edu', full_name='Apex Admin', role='institution_admin',
                     institution_id=inst.id, is_active=True)
        inst_cse = User(email='inst.cse@apex.edu', full_name='Prof CSE', role='instructor',
                        institution_id=inst.id, department_id=dept_cse.id, is_active=True)
        inst_ece = User(email='inst.ece@apex.edu', full_name='Prof ECE', role='instructor',
                        institution_id=inst.id, department_id=dept_ece.id, is_active=True)
        stu_a = User(email='stu.a@apex.edu', full_name='Student A', role='student',
                     institution_id=inst.id, department_id=dept_cse.id, is_active=True)
        stu_b = User(email='stu.b@apex.edu', full_name='Student B', role='student',
                     institution_id=inst.id, department_id=dept_ece.id, is_active=True)
        other_admin = User(email='admin@other.edu', full_name='Other Admin', role='institution_admin',
                           institution_id=other_inst.id, is_active=True)
        for u in (admin, inst_cse, inst_ece, stu_a, stu_b, other_admin):
            u.password_hash = 'hashed_pw'
        db.session.add_all([admin, inst_cse, inst_ece, stu_a, stu_b, other_admin])
        db.session.flush()

        # Enroll students
        db.session.add_all([
            SectionStudent(section_id=sec_a.id, student_id=stu_a.id),
            SectionStudent(section_id=sec_b.id, student_id=stu_b.id),
        ])

        # Subject & SectionSubject
        subj = Subject(institution_id=inst.id, name='Data Structures', code='CS201')
        db.session.add(subj)
        db.session.flush()
        ss_a = SectionSubject(institution_id=inst.id, section_id=sec_a.id, subject_id=subj.id, instructor_id=inst_cse.id)
        db.session.add(ss_a)
        db.session.commit()

        def hdrs(u):
            return {'Authorization': f'Bearer {create_access_token(identity=str(u.id), additional_claims=build_jwt_claims(u))}'}

        yield {
            'app': app,
            'client': app.test_client(),
            'inst': inst,
            'dept_cse': dept_cse,
            'dept_ece': dept_ece,
            'batch_cse': batch_cse,
            'batch_ece': batch_ece,
            'sec_a': sec_a,
            'sec_b': sec_b,
            'ss_a': ss_a,
            'admin': admin,
            'inst_cse': inst_cse,
            'inst_ece': inst_ece,
            'stu_a': stu_a,
            'stu_b': stu_b,
            'other_admin': other_admin,
            'hdrs': hdrs,
        }

        db.session.remove()
        db.drop_all()


def test_multilevel_targeting_and_no_batch_crash(env):
    c = env['client']
    h_admin = env['hdrs'](env['admin'])
    h_stu_a = env['hdrs'](env['stu_a'])
    h_stu_b = env['hdrs'](env['stu_b'])
    h_inst_cse = env['hdrs'](env['inst_cse'])
    h_inst_ece = env['hdrs'](env['inst_ece'])

    # 1. Institution-wide
    r = c.post('/api/institution/announcements', json={
        'title': 'Campus Holiday', 'message': 'Closed Friday', 'target': 'all', 'priority': 'normal'
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 4  # 2 instructors + 2 students

    # 2. Instructors-only
    r = c.post('/api/institution/announcements', json={
        'title': 'Faculty Meeting', 'message': '3 PM Senate Hall', 'target': 'instructors'
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 2

    # 3. CSE Department custom (should reach CSE student AND CSE instructor, NOT ECE)
    r = c.post('/api/institution/announcements', json={
        'title': 'CSE Dept Notice', 'message': 'Server maintenance', 'target': 'custom',
        'department_id': env['dept_cse'].id, 'is_pinned': True
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 2  # inst_cse + stu_a
    cse_ann_id = r.get_json()['announcement']['id']

    # 4. Academic year 2026 custom (should reach stu_a only, NOT stu_b)
    r = c.post('/api/institution/announcements', json={
        'title': 'Year 2026 Orientation', 'message': 'Welcome 2026 batch', 'target': 'custom',
        'academic_year': '2026-27'
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 1

    # 5. Batch CSE custom
    r = c.post('/api/institution/announcements', json={
        'title': 'Batch CSE Lab Kit', 'message': 'Collect kits', 'target': 'custom',
        'batch_id': env['batch_cse'].id
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 1

    # 6. Section A custom
    r = c.post('/api/institution/announcements', json={
        'title': 'Sec A Room Shift', 'message': 'Room 304', 'target': 'custom',
        'section_id': env['sec_a'].id
    }, headers=h_admin)
    assert r.status_code == 201
    assert r.get_json()['sent_to'] == 1

    # Verify Student A feed (previously crashed with AttributeError: 'Batch' object has no attribute 'academic_year')
    r = c.get('/api/student/announcements', headers=h_stu_a)
    assert r.status_code == 200
    a_data = r.get_json()
    a_titles = [a['title'] for a in a_data['announcements']]
    assert a_titles[0] == 'CSE Dept Notice'  # Pinned item first!
    assert set(a_titles) == {
        'Campus Holiday', 'CSE Dept Notice', 'Year 2026 Orientation', 'Batch CSE Lab Kit', 'Sec A Room Shift'
    }
    assert 'Faculty Meeting' not in a_titles

    # Verify Student B feed (isolated from CSE / 2026 / Batch CSE / Sec A)
    r = c.get('/api/student/announcements', headers=h_stu_b)
    assert r.status_code == 200
    b_titles = [a['title'] for a in r.get_json()['announcements']]
    assert b_titles == ['Campus Holiday']

    # Verify Student B cannot mark CSE notice read or like it
    assert c.post(f'/api/student/announcements/{cse_ann_id}/read', headers=h_stu_b).status_code == 404
    assert c.post(f'/api/student/announcements/{cse_ann_id}/like', headers=h_stu_b).status_code == 404

    # Verify Student A mark-all-read works
    r = c.post('/api/student/announcements/read-all', headers=h_stu_a)
    assert r.status_code == 200
    assert r.get_json()['marked_count'] == 5
    r = c.get('/api/student/announcements', headers=h_stu_a)
    assert r.get_json()['unread_count'] == 0

    # Verify Instructor CSE sees Campus Holiday, Faculty Meeting, AND CSE Dept Notice
    r = c.get('/api/instructor/announcements', headers=h_inst_cse)
    assert r.status_code == 200
    ic_titles = {a['title'] for a in r.get_json()['announcements']}
    assert ic_titles == {'Campus Holiday', 'Faculty Meeting', 'CSE Dept Notice'}

    # Verify Instructor ECE does NOT see CSE Dept Notice and gets 404 on /read
    r = c.get('/api/instructor/announcements', headers=h_inst_ece)
    assert r.status_code == 200
    ie_titles = {a['title'] for a in r.get_json()['announcements']}
    assert ie_titles == {'Campus Holiday', 'Faculty Meeting'}
    assert c.post(f'/api/instructor/announcements/{cse_ann_id}/read', headers=h_inst_ece).status_code == 404


def test_scheduling_timezone_and_dispatch(env):
    c = env['client']
    h_admin = env['hdrs'](env['admin'])
    h_stu_a = env['hdrs'](env['stu_a'])

    # Schedule with +05:30 timezone offset in the future
    future_ist = (datetime.utcnow() + timedelta(hours=6, minutes=30)).strftime('%Y-%m-%dT%H:%M:%S+05:30')
    r = c.post('/api/institution/announcements', json={
        'title': 'Scheduled Exam Notice',
        'message': 'Midterm schedule released',
        'status': 'scheduled',
        'send_at': future_ist,
        'target': 'students',
        'category': 'exam',
    }, headers=h_admin)
    assert r.status_code == 201
    ann_id = r.get_json()['announcement']['id']
    assert r.get_json()['announcement']['status'] == 'scheduled'

    # Resend on scheduled must return 409
    assert c.post(f'/api/institution/announcements/{ann_id}/resend', headers=h_admin).status_code == 409

    # Student does NOT see it yet
    assert c.get('/api/student/announcements', headers=h_stu_a).get_json()['total'] == 0

    # Move send_at to past and trigger dispatcher
    ann = Announcement.query.get(ann_id)
    ann.send_at = datetime.utcnow() - timedelta(minutes=2)
    db.session.commit()

    count = dispatch_due_announcements()
    assert count == 1

    # Now student sees it and admin can resend it
    r = c.get('/api/student/announcements', headers=h_stu_a)
    assert [a['title'] for a in r.get_json()['announcements']] == ['Scheduled Exam Notice']
    assert c.post(f'/api/institution/announcements/{ann_id}/resend', headers=h_admin).status_code == 200


def test_instructor_full_lifecycle_and_socket_isolation(env):
    c = env['client']
    h_inst_cse = env['hdrs'](env['inst_cse'])
    h_inst_ece = env['hdrs'](env['inst_ece'])
    h_stu_a = env['hdrs'](env['stu_a'])
    h_stu_b = env['hdrs'](env['stu_b'])

    # Create draft as instructor
    r = c.post('/api/instructor/announcements', json={
        'section_subject_id': env['ss_a'].id,
        'title': 'Lab 4 Draft',
        'message': 'Bring laptops',
        'status': 'draft',
        'priority': 'important',
        'category': 'schedule',
        'is_pinned': True,
    }, headers=h_inst_cse)
    assert r.status_code == 201
    draft_id = r.get_json()['announcement']['id']
    assert r.get_json()['announcement']['status'] == 'draft'

    # Draft visible to author in GET /api/instructor/announcements, NOT to student
    r = c.get('/api/instructor/announcements', headers=h_inst_cse)
    assert any(a['id'] == draft_id and a['status'] == 'draft' for a in r.get_json()['announcements'])
    assert c.get('/api/student/announcements', headers=h_stu_a).get_json()['total'] == 0

    # Other instructor cannot edit or delete it
    assert c.patch(f'/api/instructor/announcements/{draft_id}', json={'title': 'Hijack'}, headers=h_inst_ece).status_code == 404
    assert c.delete(f'/api/instructor/announcements/{draft_id}', headers=h_inst_ece).status_code == 404

    # Publish draft & verify SocketIO emits only to stu_a room (NOT institution room!)
    with patch('app.institution.announcements.socketio.emit') as mock_emit:
        r = c.patch(f'/api/instructor/announcements/{draft_id}', json={
            'title': 'Lab 4 Published',
            'status': 'sent',
        }, headers=h_inst_cse)
        assert r.status_code == 200
        assert r.get_json()['announcement']['status'] == 'sent'
        emitted_events = [call.args[0] for call in mock_emit.call_args_list]
        emitted_rooms = [call.kwargs.get('room') for call in mock_emit.call_args_list]
        assert len(mock_emit.call_args_list) == 2
        assert set(emitted_rooms) == {f"user_{env['stu_a'].id}"}
        assert emitted_events == ['new_announcement', 'new_notification']

    # Visible to stu_a, NOT to stu_b
    assert [a['title'] for a in c.get('/api/student/announcements', headers=h_stu_a).get_json()['announcements']] == ['Lab 4 Published']
    assert c.get('/api/student/announcements', headers=h_stu_b).get_json()['total'] == 0

    # Delete as author
    assert c.delete(f'/api/instructor/announcements/{draft_id}', headers=h_inst_cse).status_code == 200


def test_attachment_upload_auth_isolation_and_cleanup(env):
    c = env['client']
    h_admin = env['hdrs'](env['admin'])
    h_stu_a = env['hdrs'](env['stu_a'])
    h_stu_b = env['hdrs'](env['stu_b'])
    h_other = env['hdrs'](env['other_admin'])

    # Upload a PDF file
    r = c.post('/api/institution/announcements/upload', data={
        'file': (io.BytesIO(b'%PDF-1.4 sample content'), 'syllabus.pdf')
    }, content_type='multipart/form-data', headers=h_admin)
    assert r.status_code == 200
    up = r.get_json()
    assert up['url'].startswith('/api/institution/announcements/files/')
    fname = up['url'].split('/')[-1]
    disk_path = os.path.join(UPLOAD_FOLDER, fname)
    assert os.path.isfile(disk_path)

    # Create section-A-only announcement with that attachment
    r = c.post('/api/institution/announcements', json={
        'title': 'Sec A Syllabus',
        'message': 'Attached PDF',
        'target': 'custom',
        'section_id': env['sec_a'].id,
        'attachment_name': up['filename'],
        'attachment_url': up['url'],
        'attachment_size': up['size'],
    }, headers=h_admin)
    assert r.status_code == 201
    ann_id = r.get_json()['announcement']['id']

    # Admin and eligible Student A can fetch the file
    assert c.get(up['url'], headers=h_admin).status_code == 200
    assert c.get(up['url'], headers=h_stu_a).status_code == 200

    # Ineligible Student B and other institution get 404
    assert c.get(up['url'], headers=h_stu_b).status_code == 404
    assert c.get(up['url'], headers=h_other).status_code == 404

    # Deleting announcement removes file from disk
    assert c.delete(f'/api/institution/announcements/{ann_id}', headers=h_admin).status_code == 200
    assert not os.path.exists(disk_path)
