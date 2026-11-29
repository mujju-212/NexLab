"""
Phase 3 Verification Suite:
  - Cross-tenant negative security tests (student & instructor isolation)
  - Student HintLog persistence & progressive Level 1 -> Level 2 advancement
  - Strengthened Socratic guardrail (fenced 4+ lines & unfenced solutions)
  - Real LLM-powered build_complete_exam_v3
  - Structured quiz/viva/multi-lang code in autonomous_add_experiment_content_or_html
  - Institution Admin CRUD, governance, billing, unenroll tools
  - Instructor test-case CRUD, runtime config, roster, announcement, grading, live-session controls
"""
import json
import os
from datetime import datetime
from unittest.mock import patch

import bcrypt
import pytest
from flask import g

os.environ['DOCKER_RUNNER_ENABLED'] = 'false'
os.environ['RUN_SCHEDULER'] = 'false'


@pytest.fixture()
def phase3_env(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///:memory:')
    monkeypatch.setenv('JWT_SECRET_KEY', 'test-secret-phase3')
    from app import create_app
    from app.extensions import db
    from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
    from app.models.experiment import Experiment
    from app.models.institution import Institution
    from app.models.session import LabSession
    from app.models.subject import Subject
    from app.models.user import User

    app = create_app('testing')
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        pw = bcrypt.hashpw(b'TestPass123!', bcrypt.gensalt()).decode()

        inst_a = Institution(name='Alpha Univ', code='ALPHA', contact_email='a@alpha.edu', plan='pro')
        inst_b = Institution(name='Beta Univ', code='BETA', contact_email='b@beta.edu', plan='starter')
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        admin_a = User(email='admin@alpha.edu', full_name='Admin Alpha', password_hash=pw, role='institution_admin', institution_id=inst_a.id)
        instr_a = User(email='prof@alpha.edu', full_name='Prof Alpha', password_hash=pw, role='instructor', institution_id=inst_a.id)
        stu_a = User(email='stu@alpha.edu', full_name='Alice Alpha', roll_number='A001', password_hash=pw, role='student', institution_id=inst_a.id)
        stu_b = User(email='stu@beta.edu', full_name='Bob Beta', roll_number='B001', password_hash=pw, role='student', institution_id=inst_b.id)
        instr_b = User(email='prof@beta.edu', full_name='Prof Beta', password_hash=pw, role='instructor', institution_id=inst_b.id)
        db.session.add_all([admin_a, instr_a, stu_a, stu_b, instr_b])
        db.session.flush()

        ay = AcademicYear(institution_id=inst_a.id, year_label='2026-2027', is_active=True)
        dept = Department(institution_id=inst_a.id, name='Computer Science', code='CSE')
        db.session.add_all([ay, dept])
        db.session.flush()

        batch = Batch(institution_id=inst_a.id, year_id=ay.id, name='CSE 2026', department_id=dept.id)
        db.session.add(batch)
        db.session.flush()

        sec = Section(institution_id=inst_a.id, batch_id=batch.id, name='CSE-A', section_code='CSEA', max_students=60)
        subj = Subject(institution_id=inst_a.id, department_id=dept.id, name='Data Structures Lab', code='CS201')
        db.session.add_all([sec, subj])
        db.session.flush()

        ss = SectionSubject(institution_id=inst_a.id, section_id=sec.id, subject_id=subj.id, instructor_id=instr_a.id)
        db.session.add(ss)
        db.session.add(SectionStudent(section_id=sec.id, student_id=stu_a.id))
        db.session.flush()

        exp_a = Experiment(
            institution_id=inst_a.id,
            subject_id=subj.id,
            instructor_id=instr_a.id,
            exp_number=1,
            title='Binary Search Tree Lab',
            aim='Implement BST insertion and traversal.',
            allowed_languages=['python'],
            allow_ai_hints=True,
            is_published=True,
        )
        db.session.add(exp_a)
        db.session.flush()

        sess_a = LabSession(
            institution_id=inst_a.id,
            section_subject_id=ss.id,
            experiment_id=exp_a.id,
            title='BST Live Lab Session',
            scheduled_at=datetime.utcnow(),
            duration_minutes=90,
            status='scheduled',
        )
        db.session.add(sess_a)
        db.session.commit()

        yield {
            'app': app, 'db': db, 'inst_a': inst_a, 'inst_b': inst_b,
            'admin_a': admin_a, 'instr_a': instr_a, 'stu_a': stu_a,
            'stu_b': stu_b, 'instr_b': instr_b,
            'dept': dept, 'sec': sec, 'subj': subj, 'exp_a': exp_a, 'sess_a': sess_a,
        }
        db.session.remove()
        db.drop_all()


def test_cross_tenant_isolation_and_hintlog_persistence(phase3_env):
    app = phase3_env['app']
    exp_a = phase3_env['exp_a']
    stu_a = phase3_env['stu_a']
    stu_b = phase3_env['stu_b']
    instr_b = phase3_env['instr_b']

    from app.ai.role_tools import student_analyze_my_code, student_get_socratic_hint
    from app.ai.tools_v3 import ToolSecurityError, instructor_manage_test_cases
    from app.models.grading import HintLog

    # 1. Cross-tenant student probe MUST FAIL
    with app.test_request_context('/'):
        g.user_id = stu_b.id
        g.role = 'student'
        g.institution_id = stu_b.institution_id
        with pytest.raises(ToolSecurityError):
            student_analyze_my_code(experiment_id=exp_a.id)
        with pytest.raises(ToolSecurityError):
            student_get_socratic_hint(experiment_id=exp_a.id)

    # 2. Cross-tenant instructor probe MUST FAIL
    with app.test_request_context('/'):
        g.user_id = instr_b.id
        g.role = 'instructor'
        g.institution_id = instr_b.institution_id
        with pytest.raises(ToolSecurityError):
            instructor_manage_test_cases(action='list', experiment_title_or_id=exp_a.id)

    # 3. Same-tenant student hint persists HintLog and advances Level 1 -> Level 2
    with app.test_request_context('/'):
        g.user_id = stu_a.id
        g.role = 'student'
        g.institution_id = stu_a.institution_id
        h1 = student_get_socratic_hint(experiment_id=exp_a.id)
        assert h1['hint_level'] == 1
        assert h1['total_hints_logged'] == 1
        h2 = student_get_socratic_hint(experiment_id=exp_a.id)
        assert h2['hint_level'] == 2
        assert h2['total_hints_logged'] == 2
        assert HintLog.query.filter_by(student_id=stu_a.id, experiment_id=exp_a.id).count() == 2


def test_real_llm_exam_builder_and_structured_studio_blocks(phase3_env):
    app = phase3_env['app']
    instr_a = phase3_env['instr_a']
    exp_a = phase3_env['exp_a']
    from app.ai.providers.base import LLMResponse, LLMUsage
    from app.ai.role_tools import autonomous_add_experiment_content_or_html, build_complete_exam
    from app.models.exam import ExamQuestion
    from app.models.experiment import ContentModule, QuizQuestion

    fake_exam_json = json.dumps({
        'mcqs': [
            {
                'prompt': 'What is the worst-case height of an unbalanced BST with N nodes?',
                'options': ['O(1)', 'O(log N)', 'O(N)', 'O(N log N)'],
                'correct_answer': 'C',
                'explanation': 'Inserting sorted keys produces a skewed chain of height N.',
                'points': 2,
            }
        ],
        'coding': [
            {
                'prompt': 'Given N keys, build a BST and print its inorder traversal.',
                'starter_code': 'def inorder(root):\n    pass\n',
                'test_cases': [{'input': '3\n2 1 3', 'expected': '1 2 3', 'hidden': False, 'weight': 1}],
            }
        ],
    })

    with app.test_request_context('/'):
        g.user_id = instr_a.id
        g.role = 'instructor'
        g.institution_id = instr_a.institution_id
        with patch('app.ai.gate.guarded_ai_complete', return_value=LLMResponse(content=fake_exam_json, usage=LLMUsage(10, 10, 20))):
            res = build_complete_exam(title='BST Midterm', subject_name='Data Structures', topic='Binary Search Trees', mcq_count=1, coding_count=1)
        assert res['ai_generated_questions'] is True
        qs = ExamQuestion.query.filter_by(exam_id=res['exam_id']).order_by(ExamQuestion.display_order.asc()).all()
        assert len(qs) == 2
        assert qs[0].correct_answer == 'C'
        assert 'unbalanced BST' in qs[0].prompt
        assert 'inorder' in qs[1].prompt

        # Quiz block must create real QuizQuestion rows
        q_res = autonomous_add_experiment_content_or_html(
            experiment_title='Binary Search Tree',
            module_type='quiz',
            module_title='BST Quick Check',
            questions=[{'question_text': 'BST inorder is always?', 'options': ['Sorted', 'Random', 'Reverse', 'Empty'], 'correct_answer': 'A'}],
        )
        assert QuizQuestion.query.filter_by(module_id=q_res['module_id']).count() == 1

        # Code block must honor custom language
        c_res = autonomous_add_experiment_content_or_html(
            experiment_title='Binary Search Tree',
            module_type='code',
            module_title='C++ Node Struct',
            language='cpp',
            content_body='struct Node { int val; };',
        )
        mod = ContentModule.query.get(c_res['module_id'])
        assert mod.content_data['language'] == 'cpp'


def test_admin_and_instructor_v3_tools_and_socratic_guardrail(phase3_env):
    app = phase3_env['app']
    admin_a = phase3_env['admin_a']
    instr_a = phase3_env['instr_a']
    stu_a = phase3_env['stu_a']
    exp_a = phase3_env['exp_a']
    sess_a = phase3_env['sess_a']

    from app.ai.harness import enforce_socratic_guardrail
    from app.ai.tools_v3 import (
        admin_get_billing_and_usage_summary,
        admin_manage_academic_entity_crud,
        admin_manage_ai_governance,
        instructor_configure_experiment_runtime,
        instructor_control_live_session,
        instructor_grade_submission,
        instructor_manage_class_roster,
        instructor_manage_test_cases,
        instructor_post_class_announcement,
    )

    # Socratic guardrail catches unfenced complete solutions
    filtered, hit = enforce_socratic_guardrail("Here is how:\ndef solve(a):\n    return sum(a)", 'student')
    assert hit is True
    assert 'Socratic Tutor Guardrail' in filtered

    # Admin tools
    with app.test_request_context('/'):
        g.user_id = admin_a.id
        g.role = 'institution_admin'
        g.institution_id = admin_a.institution_id
        gov = admin_manage_ai_governance(ai_enabled_students=False, monthly_token_quota=500000)
        assert gov['policy']['ai_enabled_students'] is False
        assert gov['policy']['monthly_token_quota'] == 500000
        bill = admin_get_billing_and_usage_summary()
        assert bill['plan'] == 'pro'
        crud = admin_manage_academic_entity_crud(action='update', entity_type='department', entity_id_or_name='CSE', name='Computer Science & AI')
        assert crud['success'] is True

    # Instructor tools
    with app.test_request_context('/'):
        g.user_id = instr_a.id
        g.role = 'instructor'
        g.institution_id = instr_a.institution_id
        tc = instructor_manage_test_cases(action='add', experiment_title_or_id=exp_a.id, input_data='3\n1 2 3', expected_output='6', is_hidden=True)
        assert tc['success'] is True
        tc_list = instructor_manage_test_cases(action='list', experiment_title_or_id=exp_a.id)
        assert tc_list['count'] == 1
        rt = instructor_configure_experiment_runtime(experiment_title_or_id=exp_a.id, allowed_languages=['python', 'cpp'], time_limit_sec=10)
        assert rt['runtime']['allowed_languages'] == ['python', 'cpp']
        roster = instructor_manage_class_roster(action='list', section_name='CSE-A')
        assert roster['count'] == 1
        ann = instructor_post_class_announcement(title='Lab Tomorrow', message='Bring laptops', section_name='CSE-A')
        assert ann['success'] is True
        import uuid as _uuid
        from app.models.submission import CodeAttempt
        phase3_env['db'].session.add(CodeAttempt(id=str(_uuid.uuid4()), student_id=stu_a.id, experiment_id=exp_a.id, attempt_number=1, language='python', files={'main.py': 'print(6)'}, compile_status='success'))
        phase3_env['db'].session.commit()
        gr = instructor_grade_submission(experiment_title_or_id=exp_a.id, student_name_or_email=stu_a.email, manual_grade=92, viva_grade=88, feedback='Clean recursion')
        assert gr['final_grade'] == 90.67
        ls = instructor_control_live_session(session_id_or_title=sess_a.id, action='start', mode='coding')
        assert ls['status'] == 'active'
