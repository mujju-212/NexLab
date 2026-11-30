"""Milestone 2 verification tests for Pre-Lab Content Studio backend routes."""
import io
import uuid
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import Department, AcademicYear, Batch, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment, ContentPage, ContentModule, QuizQuestion


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_ENGINE_OPTIONS = {}
    RATELIMIT_ENABLED = False
    JWT_SECRET_KEY = 'milestone2-test-secret-key-32bytes!'
    SECRET_KEY = 'milestone2-flask-secret-key-32bytes!'


@pytest.fixture
def env():
    app = create_app('testing')
    with app.app_context():
        db.create_all()

        inst_a = Institution(id=str(uuid.uuid4()), name='Inst A', code='INSTA', is_active=True)
        inst_b = Institution(id=str(uuid.uuid4()), name='Inst B', code='INSTB', is_active=True)
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        dept_a = Department(id=str(uuid.uuid4()), institution_id=inst_a.id, name='CS', code='CS')
        db.session.add(dept_a)
        db.session.flush()

        subj_a = Subject(
            id=str(uuid.uuid4()), institution_id=inst_a.id, department_id=dept_a.id,
            name='Data Structures', code='CS201'
        )
        db.session.add(subj_a)
        db.session.flush()

        inst_user_a = User(
            id=str(uuid.uuid4()), institution_id=inst_a.id, email='prof.a@insta.edu',
            full_name='Prof A', role='instructor', password_hash='x', is_active=True, status='active'
        )
        student_a = User(
            id=str(uuid.uuid4()), institution_id=inst_a.id, email='stu.a@insta.edu',
            full_name='Student A', role='student', password_hash='x', is_active=True, status='active'
        )
        other_inst_user = User(
            id=str(uuid.uuid4()), institution_id=inst_b.id, email='prof.b@instb.edu',
            full_name='Prof B', role='instructor', password_hash='x', is_active=True, status='active'
        )
        db.session.add_all([inst_user_a, student_a, other_inst_user])
        db.session.flush()

        year_a = AcademicYear(id=str(uuid.uuid4()), institution_id=inst_a.id, year_label='2025-26', is_active=True)
        db.session.add(year_a)
        db.session.flush()
        batch_a = Batch(id=str(uuid.uuid4()), institution_id=inst_a.id, year_id=year_a.id, department_id=dept_a.id, name='2025')
        db.session.add(batch_a)
        db.session.flush()
        sec_a = Section(id=str(uuid.uuid4()), institution_id=inst_a.id, batch_id=batch_a.id, name='A')
        db.session.add(sec_a)
        db.session.flush()
        db.session.add(SectionSubject(
            id=str(uuid.uuid4()), institution_id=inst_a.id, section_id=sec_a.id,
            subject_id=subj_a.id, instructor_id=inst_user_a.id,
        ))
        db.session.add(SectionStudent(
            section_id=sec_a.id,
            student_id=student_a.id,
        ))
        db.session.flush()

        exp = Experiment(
            id=str(uuid.uuid4()),
            institution_id=inst_a.id,
            subject_id=subj_a.id,
            instructor_id=inst_user_a.id,
            exp_number=1,
            title='Milestone 2 Studio Lab',
            aim='Test studio features',
            theory='Theory text',
        )
        db.session.add(exp)
        db.session.commit()

        tok_prof = create_access_token(
            identity=inst_user_a.id,
            additional_claims={'role': 'instructor', 'institution_id': inst_a.id},
        )
        tok_stu = create_access_token(
            identity=student_a.id,
            additional_claims={'role': 'student', 'institution_id': inst_a.id},
        )
        tok_other = create_access_token(
            identity=other_inst_user.id,
            additional_claims={'role': 'instructor', 'institution_id': inst_b.id},
        )

        yield {
            'app': app,
            'client': app.test_client(),
            'exp_id': exp.id,
            'prof_headers': {'Authorization': f'Bearer {tok_prof}'},
            'stu_token': tok_stu,
            'other_headers': {'Authorization': f'Bearer {tok_other}'},
        }
        db.session.remove()
        db.drop_all()


def test_media_upload_and_tenant_scoped_serving(env):
    client = env['client']
    exp_id = env['exp_id']

    # Reject disallowed extension for image kind
    bad = client.post(
        f'/api/instructor/experiments/{exp_id}/content/upload',
        headers=env['prof_headers'],
        data={'kind': 'image', 'file': (io.BytesIO(b'#!/bin/sh'), 'evil.sh')},
        content_type='multipart/form-data',
    )
    assert bad.status_code == 400

    # Valid PNG upload
    png_bytes = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
    ok = client.post(
        f'/api/instructor/experiments/{exp_id}/content/upload',
        headers=env['prof_headers'],
        data={'kind': 'image', 'file': (io.BytesIO(png_bytes), 'diagram.png')},
        content_type='multipart/form-data',
    )
    assert ok.status_code == 201
    body = ok.get_json()
    assert body['url'].startswith(f'/api/instructor/experiments/{exp_id}/content/media/')
    assert body['filename'] == 'diagram.png'

    media_url = body['url']

    # Unauthenticated request rejected
    unauth = client.get(media_url)
    assert unauth.status_code == 401

    # Cross-tenant request rejected
    cross = client.get(media_url, headers=env['other_headers'])
    assert cross.status_code == 403

    # Same-tenant student gets 404 while experiment is unpublished (draft)
    client.set_cookie('access_token', env['stu_token'])
    cookie_draft = client.get(media_url)
    assert cookie_draft.status_code == 404

    # Once published with the uploaded filename referenced, student cookie access succeeds
    exp = db.session.get(Experiment, exp_id)
    exp.is_published = True
    exp.published_content = {'media': [media_url.rsplit('/', 1)[-1]]}
    db.session.commit()
    cookie_ok = client.get(media_url)
    assert cookie_ok.status_code == 200
    assert cookie_ok.data == png_bytes


def test_page_reorder_and_default_page_move(env):
    client = env['client']
    exp_id = env['exp_id']
    hdrs = env['prof_headers']

    p1 = client.post(f'/api/instructor/experiments/{exp_id}/pages', headers=hdrs, json={'title': 'First', 'display_order': 0}).get_json()['page']
    p2 = client.post(f'/api/instructor/experiments/{exp_id}/pages', headers=hdrs, json={'title': 'Second', 'display_order': 1}).get_json()['page']
    p3 = client.post(f'/api/instructor/experiments/{exp_id}/pages', headers=hdrs, json={'title': 'Third', 'display_order': 2}).get_json()['page']

    reord = client.post(
        f'/api/instructor/experiments/{exp_id}/pages/reorder',
        headers=hdrs,
        json={'order': [p3['id'], p1['id'], p2['id']]},
    )
    assert reord.status_code == 200
    assert reord.get_json()['count'] == 3

    listed = client.get(f'/api/instructor/experiments/{exp_id}/content', headers=hdrs).get_json()['pages']
    assert [p['title'] for p in listed] == ['Third', 'First', 'Second']

    # Create block on default page via empty string sentinel, move to p1, then move back to default via '__default__'
    mod = client.post(
        f'/api/instructor/experiments/{exp_id}/content',
        headers=hdrs,
        json={'module_type': 'markdown', 'title': 'Intro Note', 'content_data': {'md': '# Hi'}, 'page_id': ''},
    )
    assert mod.status_code == 201
    mod_id = mod.get_json()['module']['id']
    assert mod.get_json()['module']['page_id'] is None

    m1 = client.patch(
        f'/api/instructor/experiments/{exp_id}/content/{mod_id}',
        headers=hdrs,
        json={'page_id': p1['id']},
    )
    assert m1.status_code == 200
    assert m1.get_json()['module']['page_id'] == p1['id']

    m2 = client.patch(
        f'/api/instructor/experiments/{exp_id}/content/{mod_id}',
        headers=hdrs,
        json={'page_id': '__default__'},
    )
    assert m2.status_code == 200
    assert m2.get_json()['module']['page_id'] is None


def test_quiz_two_to_six_options_and_duplicate_copies_questions(env):
    client = env['client']
    exp_id = env['exp_id']
    hdrs = env['prof_headers']

    mod_res = client.post(
        f'/api/instructor/experiments/{exp_id}/content',
        headers=hdrs,
        json={'module_type': 'quiz', 'title': 'Pre-Lab Quiz', 'content_data': {'pass_threshold': 70}},
    )
    assert mod_res.status_code == 201
    quiz_id = mod_res.get_json()['module']['id']

    # 2 options (True/False)
    q2 = client.post(
        f'/api/instructor/content/{quiz_id}/questions',
        headers=hdrs,
        json={'question_text': 'Is stack LIFO?', 'options': ['True', 'False'], 'correct_answer': 'A'},
    )
    assert q2.status_code == 201

    # 5 options with answer E
    q5 = client.post(
        f'/api/instructor/content/{quiz_id}/questions',
        headers=hdrs,
        json={
            'question_text': 'Pick 5th',
            'options': ['One', 'Two', 'Three', 'Four', 'Five'],
            'correct_answer': 'E',
        },
    )
    assert q5.status_code == 201

    # Reject out-of-range letter F for 5 options
    bad_letter = client.post(
        f'/api/instructor/content/{quiz_id}/questions',
        headers=hdrs,
        json={
            'question_text': 'Bad answer',
            'options': ['One', 'Two', 'Three', 'Four', 'Five'],
            'correct_answer': 'F',
        },
    )
    assert bad_letter.status_code == 400

    # Duplicate quiz using copy_questions_from -> preserves both questions
    dup = client.post(
        f'/api/instructor/experiments/{exp_id}/content',
        headers=hdrs,
        json={
            'module_type': 'quiz',
            'title': 'Pre-Lab Quiz (copy)',
            'content_data': {'pass_threshold': 70},
            'copy_questions_from': quiz_id,
        },
    )
    assert dup.status_code == 201
    dup_mod = dup.get_json()['module']
    assert dup_mod['question_count'] == 2
    assert len(dup_mod['questions']) == 2
