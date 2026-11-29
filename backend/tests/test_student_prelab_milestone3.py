"""Milestone 3 backend tests: Student Pre-Lab Parity & Feedback Visibility."""
import uuid
from unittest.mock import patch

from app.extensions import db
import pytest
from app import create_app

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

from app.models.institution import Institution
from app.models.user import User
from app.models.academic import Department, AcademicYear, Batch, Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.experiment import Experiment, ContentPage, ContentModule, QuizQuestion, ContentProgress
from app.models.grading import Grade, InlineComment, VivaSession, VivaAnswer
from app.models.submission import CodeAttempt


def _auth_header(app, user_id, inst_id, role='student'):
    from flask_jwt_extended import create_access_token
    with app.app_context():
        token = create_access_token(
            identity=user_id,
            additional_claims={'role': role, 'institution_id': inst_id},
        )
    return {'Authorization': f'Bearer {token}'}


def _seed_student_course(app):
    with app.app_context():
        inst = Institution(id=str(uuid.uuid4()), name='M3 Univ', code=f'M3{uuid.uuid4().hex[:4]}', is_active=True)
        other_inst = Institution(id=str(uuid.uuid4()), name='Other Univ', code=f'OT{uuid.uuid4().hex[:4]}', is_active=True)
        db.session.add_all([inst, other_inst]); db.session.flush()

        dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name='CS', code='CS')
        db.session.add(dept); db.session.flush()

        subj = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name='Algorithms Lab', code='CS301')
        db.session.add(subj); db.session.flush()

        prof = User(id=str(uuid.uuid4()), institution_id=inst.id, email=f'prof_{uuid.uuid4().hex[:6]}@m3.edu', full_name='Prof M3', role='instructor', password_hash='x', is_active=True, status='active')
        stu = User(id=str(uuid.uuid4()), institution_id=inst.id, email=f'stu_{uuid.uuid4().hex[:6]}@m3.edu', full_name='Asha Rao', role='student', password_hash='x', is_active=True, status='active')
        other_stu = User(id=str(uuid.uuid4()), institution_id=other_inst.id, email=f'other_{uuid.uuid4().hex[:6]}@ot.edu', full_name='Other Student', role='student', password_hash='x', is_active=True, status='active')
        db.session.add_all([prof, stu, other_stu]); db.session.flush()

        ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label='2025-26', is_active=True)
        db.session.add(ay); db.session.flush()
        batch = Batch(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, year_id=ay.id, name='Batch A')
        db.session.add(batch); db.session.flush()
        sec = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch.id, name='Sec 1')
        db.session.add(sec); db.session.flush()
        db.session.add(SectionStudent(section_id=sec.id, student_id=stu.id))
        db.session.add(SectionSubject(institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=prof.id))

        exp = Experiment(
            id=str(uuid.uuid4()), institution_id=inst.id, subject_id=subj.id, instructor_id=prof.id,
            exp_number=1, title='Dijkstra Shortest Path', aim='Implement Dijkstra.',
            is_published=True, rubric_test_cases=50, rubric_lab_report=20, rubric_code_quality=10, rubric_viva=10, rubric_quiz=10,
        )
        db.session.add(exp); db.session.flush()

        page = ContentPage(id=str(uuid.uuid4()), experiment_id=exp.id, title='Page 1', display_order=0, is_live=True)
        db.session.add(page); db.session.flush()

        m_md = ContentModule(experiment_id=exp.id, page_id=page.id, module_type='markdown', title='Notes', content_data={'md': 'Hello'}, display_order=0)
        m_quiz = ContentModule(experiment_id=exp.id, page_id=page.id, module_type='quiz', title='6-Opt Quiz', content_data={'pass_threshold': 70, 'max_attempts': 3, 'cooldown_minutes': 0}, display_order=1)
        m_viva = ContentModule(
            experiment_id=exp.id, page_id=page.id, module_type='viva', title='Oral Viva',
            content_data={
                'pass_threshold': 60,
                'questions': [
                    {'question': 'Why does Dijkstra fail with negative weights?', 'expected_answer': 'Greedy choice assumes distances never decrease once settled.', 'topics': ['Graphs'], 'difficulty': 2},
                ],
            },
            display_order=2,
        )
        m_assign = ContentModule(
            experiment_id=exp.id, page_id=page.id, module_type='assign', title='Warmup Code',
            content_data={'language': 'python', 'instructions': 'Print 42', 'starter_code': 'print(42)', 'test_cases': [{'input': '', 'expected': '42', 'hidden': False}]},
            display_order=3,
        )
        db.session.add_all([m_md, m_quiz, m_viva, m_assign]); db.session.flush()

        q1 = QuizQuestion(
            module_id=m_quiz.id,
            question_text='Which data structure gives O((V+E) log V) for Dijkstra?',
            options=['Array', 'Linked List', 'Stack', 'Queue', 'Min-Heap', 'Trie'],
            correct_answer='E',
            points=1,
            explanation='A binary min-heap extracts the minimum vertex in O(log V).',
        )
        q2 = QuizQuestion(
            module_id=m_quiz.id,
            question_text='Dijkstra handles negative edge weights.',
            options=['True', 'False'],
            correct_answer='B',
            points=1,
            explanation='Use Bellman-Ford for negative edges.',
        )
        db.session.add_all([q1, q2])
        db.session.commit()
        return {
            'stu_id': stu.id, 'inst_id': inst.id, 'other_stu_id': other_stu.id, 'other_inst_id': other_inst.id, 'exp_id': exp.id,
            'md_id': m_md.id, 'quiz_id': m_quiz.id, 'viva_id': m_viva.id, 'assign_id': m_assign.id,
            'q1_id': q1.id, 'q2_id': q2.id,
        }


def test_array_quiz_two_to_six_options_and_feedback(app, client):
    s = _seed_student_course(app)
    hdr = _auth_header(app, s['stu_id'], s['inst_id'])

    # Submit lowercase 'e' and numeric index 1 ('B') — both should normalize & pass 100%
    res = client.post(
        f"/api/student/prelab/{s['quiz_id']}/quiz/submit",
        headers=hdr,
        json={'answers': {s['q1_id']: 'e', s['q2_id']: 1}},
    )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body['passed'] is True
    assert body['score'] == 100.0
    assert len(body['question_feedback']) == 2
    fb_by_q = {f['question_id']: f for f in body['question_feedback']}
    assert fb_by_q[s['q1_id']]['is_correct'] is True
    assert 'min-heap' in fb_by_q[s['q1_id']]['explanation'].lower()
    assert fb_by_q[s['q1_id']]['correct_answer'] == 'E'

    # mark_module_complete must reject quiz, assign, viva, but allow markdown
    for graded_id in (s['quiz_id'], s['assign_id'], s['viva_id']):
        r = client.post(f"/api/student/prelab/{graded_id}/complete", headers=hdr)
        assert r.status_code == 400
    r_ok = client.post(f"/api/student/prelab/{s['md_id']}/complete", headers=hdr)
    assert r_ok.status_code == 200


def test_db_persisted_viva_hydrates_across_reloads(app, client):
    s = _seed_student_course(app)
    hdr = _auth_header(app, s['stu_id'], s['inst_id'])

    fake_ai = ('{"score": 9, "feedback": "Accurate explanation of the greedy invariant."}', {}, False, None)
    with patch('app.ai.gate.guarded_ai_call', return_value=fake_ai):
        res = client.post(
            f"/api/student/prelab/{s['viva_id']}/viva/submit",
            headers=hdr,
            json={'answers': {'0': 'Once a node is popped from the heap, negative edges could relax it later.'}},
        )
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body['score'] == 90.0
    assert body['passed'] is True

    # Reload pre-lab content and confirm last_attempt is hydrated from DB
    prelab = client.get(f"/api/student/prelab/{s['exp_id']}", headers=hdr)
    assert prelab.status_code == 200
    mods = {m['id']: m for m in prelab.get_json()['modules']}
    vc = mods[s['viva_id']]['viva_config']
    assert vc['attempts_used'] == 1
    assert vc['best_score'] == 90.0
    assert vc['last_attempt']['score'] == 90.0
    assert vc['last_attempt']['answers']['0'].startswith('Once a node')
    assert vc['last_attempt']['per_question'][0]['feedback'] == 'Accurate explanation of the greedy invariant.'

    # Verify VivaSession and VivaAnswer rows exist in DB
    with app.app_context():
        vs = VivaSession.query.filter_by(student_id=s['stu_id'], experiment_id=s['exp_id']).first()
        assert vs is not None
        assert vs.total_score == 90.0
        va = VivaAnswer.query.filter_by(viva_session_id=vs.id).all()
        assert len(va) == 1
        assert va[0].score == 9.0


def test_student_feedback_rubric_and_inline_comments_tenant_scoped(app, client):
    s = _seed_student_course(app)
    with app.app_context():
        att = CodeAttempt(
            student_id=s['stu_id'], experiment_id=s['exp_id'], attempt_number=1,
            language='python', files={'main.py': 'import heapq\ndef dijkstra():\n    return 42\n'},
            compile_status='success', stdout='42', test_cases_passed=4, test_cases_total=5,
            weighted_score=80.0, is_final_submission=True,
        )
        grade = Grade(
            student_id=s['stu_id'], experiment_id=s['exp_id'],
            auto_grade=80.0, manual_grade=88.0,
            manual_feedback='Clean priority queue usage; handle disconnected nodes.',
            code_quality_grade=92.0, viva_grade=90.0, quiz_grade=100.0,
            hint_deduction=2.0, final_grade=85.2,
            assessed_components={'test_cases': True, 'lab_report': True, 'code_quality': True, 'viva': True, 'quiz': True},
        )
        db.session.add_all([att, grade]); db.session.flush()
        db.session.add_all([
            InlineComment(grade_id=grade.id, file_name='main.py', line_number=2, comment='Add type hints for graph parameter.'),
            InlineComment(grade_id=grade.id, file_name='main.py', line_number=3, comment='Initialize dist map with float("inf").'),
        ])
        db.session.commit()

    hdr = _auth_header(app, s['stu_id'], s['inst_id'])
    other_hdr = _auth_header(app, s['other_stu_id'], s['other_inst_id'])

    # Cross-institution student must get 404
    res_other = client.get(f"/api/student/experiments/{s['exp_id']}/feedback", headers=other_hdr)
    assert res_other.status_code == 404

    # Enrolled student gets full rubric + manual feedback + ordered inline comments + latest submission
    res = client.get(f"/api/student/experiments/{s['exp_id']}/feedback", headers=hdr)
    assert res.status_code == 200
    fb = res.get_json()
    assert fb['grade']['manual_grade'] == 88.0
    assert 'disconnected nodes' in fb['grade']['manual_feedback']
    assert fb['grade']['provisional'] is False
    assert fb['experiment']['rubric']['test_cases'] == 50
    assert len(fb['inline_comments']) == 2
    assert fb['inline_comments'][0]['line_number'] == 2
    assert fb['inline_comments'][1]['line_number'] == 3
    assert 'import heapq' in fb['latest_submission']['files']['main.py']

    # History endpoint also surfaces feedback badges
    hist = client.get('/api/student/history', headers=hdr)
    assert hist.status_code == 200
    rows = {r['experiment_id']: r for r in hist.get_json()['history']}
    row = rows[s['exp_id']]
    assert row['has_feedback'] is True
    assert row['inline_comment_count'] == 2
    assert row['manual_grade'] == 88.0
