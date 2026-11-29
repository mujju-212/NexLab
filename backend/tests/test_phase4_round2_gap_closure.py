"""Phase 4 Round-2 Gap-Closure Adversarial Regression Tests (Batch R2-A)."""
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models.academic import AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject
from app.models.ai_usage import AIPolicy, AIUsageLog  # noqa: F401
from app.models.subject import Subject
from app.models.billing import Invoice
from app.models.exam import Exam, ExamAttempt
from app.models.experiment import Experiment, TestCase
from app.models.feedback import PlagiarismFlag
from app.models.grading import Grade
from app.models.institution import Institution
from app.models.plan_catalog import (
    PaymentGatewayConfig,
    PlanTier,
    seed_default_gateways,
    seed_default_plan_tiers,
)
from app.models.practice import StudentXP
from app.models.proctor_event import ProctorEvent
from app.models.session import LabSession
from app.models.submission import CodeAttempt
from app.models.user import User


@pytest.fixture()
def app_ctx():
    app = create_app()
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def _auth_header(user: User):
    token = create_access_token(
        identity=user.id,
        additional_claims={"role": user.role, "institution_id": user.institution_id},
    )
    return {'Authorization': f'Bearer {token}'}


def _seed_user(email, full_name, role, institution_id=None):
    u = User(
        email=email,
        full_name=full_name,
        role=role,
        institution_id=institution_id,
        is_active=True,
        password_hash='hashed-dummy',
    )
    db.session.add(u)
    db.session.flush()
    return u


def _seed_academic_chain(inst_id, inst_instructor_id, code_suffix='1'):
    dept = Department(institution_id=inst_id, name=f'CS {code_suffix}', code=f'CS{code_suffix}')
    db.session.add(dept)
    db.session.flush()
    ay = AcademicYear(institution_id=inst_id, year_label=f'2025-26-{code_suffix}', is_active=True)
    db.session.add(ay)
    db.session.flush()
    batch = Batch(
        institution_id=inst_id, department_id=dept.id, year_id=ay.id,
        name=f'BTech {code_suffix}', program='BTech',
    )
    db.session.add(batch)
    db.session.flush()
    sec = Section(institution_id=inst_id, batch_id=batch.id, name=f'A{code_suffix}', max_students=5)
    db.session.add(sec)
    db.session.flush()
    subj = Subject(institution_id=inst_id, department_id=dept.id, name=f'Algo {code_suffix}', code=f'ALG{code_suffix}', total_marks=100)
    db.session.add(subj)
    db.session.flush()
    ss = SectionSubject(
        institution_id=inst_id,
        section_id=sec.id,
        subject_id=subj.id,
        instructor_id=inst_instructor_id,
    )
    db.session.add(ss)
    db.session.flush()
    return dept, ay, batch, sec, subj, ss


# 1. runner.py symlink-safe reads
def test_01_runner_safe_read_rejects_symlinks(tmp_path):
    from app.exec_engine import runner

    outside = tmp_path / 'secret.txt'
    outside.write_text('TOP_SECRET', encoding='utf-8')
    work = tmp_path / 'work'
    work.mkdir()
    link = work / 'timeout.txt'
    link.symlink_to(outside)

    assert runner._safe_read_work_file(work, link, binary=False, max_bytes=64 * 1024) == ''

    real = work / 'meta.json'
    real.write_text('{"run_exit": 0}', encoding='utf-8')
    assert runner._safe_read_work_file(work, real, binary=False, max_bytes=64 * 1024) == '{"run_exit": 0}'

    # Ensure runner.py uses _safe_read_work_file for timeout.txt, phase.txt, meta.json
    src = Path(runner.__file__).read_text(encoding='utf-8')
    assert 'timeout_file.read_text()' not in src
    assert 'phase_file.read_text()' not in src
    assert 'meta_file.read_text()' not in src


# 2. /health detects missing exams / ai_policies
def test_02_health_checks_required_tables(app_ctx):
    client = app_ctx.test_client()
    ok_resp = client.get('/health')
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()['database'] == 'ok'

    with patch('sqlalchemy.inspect') as mock_insp:
        mock_insp.return_value.get_table_names.return_value = [
            'institutions', 'users', 'sections', 'section_students',
        ]
        deg = client.get('/health')
        assert deg.status_code == 503
        body = deg.get_json()
        assert body['database'] == 'schema_incomplete'
        for tbl in ('exams', 'exam_attempts', 'ai_policy', 'ai_usage_log', 'audit_logs'):
            assert tbl in body['missing_tables']


# 3. instructor/analytics.py empty my_exp_ids plagiarism isolation
def test_03_instructor_analytics_plagiarism_empty_exps_source_and_tenant():
    src = Path('app/instructor/analytics.py').read_text(encoding='utf-8')
    assert 'PlagiarismFlag.institution_id == g.institution_id' in src
    assert 'if not my_exp_ids:' in src
    assert 'plagiarism = []' in src


# 4. analytics/integrity.py cross-experiment instant_solution_leap & tenant isolation
def test_04_integrity_cross_experiment_no_false_positive(app_ctx):
    from app.analytics.integrity import get_integrity_review_queue

    inst_a = Institution(name='Inst A', code='INTA', plan='pro', subscription_status='active', is_active=True)
    inst_b = Institution(name='Inst B', code='INTB', plan='pro', subscription_status='active', is_active=True)
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    ins_a = _seed_user('insa@a.edu', 'Ins A', 'instructor', inst_a.id)
    stu_a = _seed_user('stua@a.edu', 'Stu A', 'student', inst_a.id)
    stu_b = _seed_user('stub@b.edu', 'Stu B', 'student', inst_b.id)
    _, _, _, sec_a, subj_a, _ = _seed_academic_chain(inst_a.id, ins_a.id, '4A')
    db.session.add(SectionStudent(section_id=sec_a.id, student_id=stu_a.id))

    exp1 = Experiment(
        institution_id=inst_a.id, subject_id=subj_a.id, instructor_id=ins_a.id,
        exp_number=1, title='Exp 1', is_published=True,
    )
    exp2 = Experiment(
        institution_id=inst_a.id, subject_id=subj_a.id, instructor_id=ins_a.id,
        exp_number=2, title='Exp 2', is_published=True,
    )
    db.session.add_all([exp1, exp2])
    db.session.flush()

    t0 = datetime.utcnow() - timedelta(minutes=20)
    # Proctor event so student appears in review queue (high severity triggers review_recommended)
    db.session.add(ProctorEvent(
        institution_id=inst_a.id, student_id=stu_a.id, event_type='tab_switch', severity='high', recorded_at=t0
    ))
    # Cross-tenant proctor event for stu_b (should never appear for inst_a)
    db.session.add(ProctorEvent(
        institution_id=inst_b.id, student_id=stu_b.id, event_type='tab_switch', severity='high', recorded_at=t0
    ))
    # Cross-experiment attempts: 0/5 on exp1, 5/5 on exp2 -> NOT a leap
    db.session.add(CodeAttempt(
        student_id=stu_a.id, experiment_id=exp1.id, attempt_number=1,
        language='python', files={'main.py': 'x=1'}, compile_status='success',
        test_cases_passed=0, test_cases_total=5, submitted_at=t0,
    ))
    db.session.add(CodeAttempt(
        student_id=stu_a.id, experiment_id=exp2.id, attempt_number=1,
        language='python', files={'main.py': 'x=2'}, compile_status='success',
        test_cases_passed=5, test_cases_total=5, submitted_at=t0 + timedelta(minutes=1),
    ))
    db.session.commit()

    queue = get_integrity_review_queue('institution', inst_a.id, institution_id=inst_a.id)
    assert len(queue) == 1
    assert queue[0]['student_id'] == stu_a.id
    assert queue[0]['code_anomalies'] == []

    # Same-experiment leap: 0/5 then 5/5 on exp1 -> SHOULD fire
    db.session.add(CodeAttempt(
        student_id=stu_a.id, experiment_id=exp1.id, attempt_number=2,
        language='python', files={'main.py': 'x=3'}, compile_status='success',
        test_cases_passed=5, test_cases_total=5, submitted_at=t0 + timedelta(minutes=2),
    ))
    db.session.commit()

    queue2 = get_integrity_review_queue('institution', inst_a.id, institution_id=inst_a.id)
    assert len(queue2[0]['code_anomalies']) == 1
    assert queue2[0]['code_anomalies'][0]['type'] == 'instant_solution_leap'
    assert queue2[0]['code_anomalies'][0]['experiment_id'] == exp1.id


# 5. ai/gate.py AIUserQuota fail-closed
def test_05_ai_gate_user_quota_fail_closed(app_ctx):
    from app.ai import gate

    inst = Institution(name='Gate Inst', code='GAT1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    stu = _seed_user('stu@gate.edu', 'Gate Stu', 'student', inst.id)
    db.session.commit()

    with patch('app.models.ai_governance.AIUserQuota') as mock_uq:
        mock_uq.query.filter_by.side_effect = RuntimeError('db boom')
        with pytest.raises(gate.AIDisabled, match='Unable to verify AI quota policy'):
            gate.enforce_ai_policy_and_quota(
                'hints',
                institution_id=inst.id,
                user_id=stu.id,
                role='student',
            )


# 6. ai/tools_v3.py rubric sync & transactional audit on session control
def test_06_tools_v3_rubric_sync_and_transactional_audit(app_ctx):
    from app.ai import tools_v3

    inst = Institution(name='T3 Inst', code='T3I1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins = _seed_user('ins@t3.edu', 'Ins T3', 'instructor', inst.id)
    stu = _seed_user('stu@t3.edu', 'Stu T3', 'student', inst.id)
    _, _, _, sec, subj, ss = _seed_academic_chain(inst.id, ins.id, '6T')
    db.session.add(SectionStudent(section_id=sec.id, student_id=stu.id))
    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=ins.id,
        exp_number=1, title='Weighted Exp', is_published=True,
        rubric_test_cases=80, rubric_lab_report=20, rubric_code_quality=0, rubric_viva=0, rubric_quiz=0,
    )
    db.session.add(exp)
    db.session.flush()
    db.session.add(CodeAttempt(
        student_id=stu.id, experiment_id=exp.id, attempt_number=1,
        language='python', files={'main.py': 'print(1)'}, compile_status='success',
        test_cases_passed=10, test_cases_total=10, is_final_submission=True,
    ))
    sess = LabSession(
        institution_id=inst.id, section_subject_id=ss.id, experiment_id=exp.id,
        title='Live Lab T3', scheduled_at=datetime.utcnow(), duration_minutes=60, status='scheduled', current_mode='briefing',
    )
    db.session.add(sess)
    db.session.commit()

    with app_ctx.test_request_context():
        from flask import g
        g.institution_id = inst.id
        g.user_id = ins.id
        g.role = 'instructor'
        with patch.object(tools_v3, '_require_tenant', return_value=(ins.id, 'instructor', inst.id)), \
             patch.object(tools_v3, '_instructor_section_subjects', return_value=[ss]):
            res = tools_v3.instructor_grade_submission(
                student_name_or_email=stu.email,
                experiment_title_or_id=exp.id,
                manual_grade=50.0,
            )
            assert res['success'] is True
            # Weighted: 0.8 * 100 + 0.2 * 50 = 90.0 (NOT unweighted avg 75.0)
            assert res['final_grade'] == 90.0

            # Audit failure in instructor_control_live_session must roll back status change
            with patch.object(tools_v3, '_audit', side_effect=RuntimeError('audit fail')):
                with pytest.raises(RuntimeError, match='audit fail'):
                    tools_v3.instructor_control_live_session(session_id_or_title=sess.id, action='start')
            db.session.refresh(sess)
            assert sess.status == 'scheduled'


# 7. instructor/conductor.py dynamic proctor rules & fail-safe defaults
def test_07_conductor_non_proctored_rules(app_ctx):
    from app.instructor.conductor import MODE_RULES, _effective_mode_rules, _resolve_policy

    assert MODE_RULES['working']['proctor'] == 'off'
    assert MODE_RULES['quiz_active']['proctor'] == 'off'

    inst = Institution(name='Cond Inst', code='CND1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins = _seed_user('ins@cnd.edu', 'Ins Cnd', 'instructor', inst.id)
    _, _, _, _, subj, ss = _seed_academic_chain(inst.id, ins.id, '7C')
    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=ins.id,
        exp_number=1, title='Non-Proctored Exp', is_published=True,
    )
    db.session.add(exp)
    db.session.flush()
    sess = LabSession(
        institution_id=inst.id, section_subject_id=ss.id, experiment_id=exp.id,
        title='Normal Lab', scheduled_at=datetime.utcnow(), duration_minutes=60, status='active', current_mode='working',
        focus_ml_enabled=False, lockdown_enabled=False,
    )
    db.session.add(sess)
    db.session.commit()

    pol = _resolve_policy(sess)
    assert all(v is False for v in pol.values())
    assert _effective_mode_rules(sess, mode='working')['proctor'] == 'off'

    sess.focus_ml_enabled = True
    assert _effective_mode_rules(sess, mode='working')['proctor'] == 'full'


# 8. execution/routes.py section-scoped instructor check, exam /run rejection, weighted mastery
def test_08_execution_section_auth_and_exam_rejection(app_ctx):
    from app.execution.routes import _authorize_experiment_execution

    inst = Institution(name='Exec Inst', code='EXE1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins1 = _seed_user('ins1@exe.edu', 'Ins One', 'instructor', inst.id)
    ins2 = _seed_user('ins2@exe.edu', 'Ins Two', 'instructor', inst.id)
    stu = _seed_user('stu@exe.edu', 'Stu One', 'student', inst.id)
    _, _, batch, sec1, subj, ss1 = _seed_academic_chain(inst.id, ins1.id, '8E')
    sec2 = Section(institution_id=inst.id, batch_id=batch.id, name='B8E', max_students=5)
    db.session.add(sec2)
    db.session.flush()
    ss2 = SectionSubject(institution_id=inst.id, section_id=sec2.id, subject_id=subj.id, instructor_id=ins2.id)
    db.session.add(ss2)
    db.session.add(SectionStudent(section_id=sec1.id, student_id=stu.id))
    exp_exam = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=ins1.id,
        exp_number=1, title='Exam Exp', delivery_mode='exam', is_published=True,
    )
    db.session.add(exp_exam)
    db.session.flush()
    sess2 = LabSession(
        institution_id=inst.id, section_subject_id=ss2.id, experiment_id=exp_exam.id,
        title='Other Section Session', scheduled_at=datetime.utcnow(), duration_minutes=60, status='active', current_mode='working',
    )
    db.session.add(sess2)
    db.session.commit()

    # ins1 owns exp_exam and teaches ss1, NOT ss2 -> must be 403 on sess2
    _, _, err = _authorize_experiment_execution(ins1.id, 'instructor', inst.id, exp_exam.id, session_id=sess2.id)
    assert err is not None and err[1] == 403

    # /run rejects is_final_submission=True for delivery_mode='exam'
    client = app_ctx.test_client()
    with patch('app.execution.routes.execution_is_enabled', return_value=True):
        r = client.post(
            '/api/execution/run',
            headers=_auth_header(stu),
            json={
                'files': {'main': 'print(1)'},
                'language': 'python',
                'experiment_id': exp_exam.id,
                'is_final_submission': True,
            },
        )
    assert r.status_code == 403
    assert 'Exam experiments cannot be finalized via /run' in r.get_json()['error']

    exec_src = Path('app/execution/routes.py').read_text(encoding='utf-8')
    assert 'tc_weighted_score' in exec_src


# 9. grading_service.py no bogus auto_grade=100.0 & lab_report overridden_components
def test_09_grading_service_no_fake_100_and_override_flag(app_ctx):
    from app.services.grading_service import sync_student_experiment_grade

    inst = Institution(name='Grd Inst', code='GRD1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins = _seed_user('ins@grd.edu', 'Ins Grd', 'instructor', inst.id)
    stu = _seed_user('stu@grd.edu', 'Stu Grd', 'student', inst.id)
    _, _, _, _, subj, _ = _seed_academic_chain(inst.id, ins.id, '9G')
    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=ins.id,
        exp_number=1, title='No Tests Exp', is_published=True,
    )
    db.session.add(exp)
    db.session.flush()
    db.session.add(CodeAttempt(
        student_id=stu.id, experiment_id=exp.id, attempt_number=1,
        language='python', files={'main.py': 'print(1)'}, compile_status='success',
        test_cases_passed=0, test_cases_total=0, is_final_submission=True,
    ))
    db.session.commit()

    gr = sync_student_experiment_grade(student_id=stu.id, experiment_id=exp.id)
    assert gr is None or gr.auto_grade is None

    gr2 = sync_student_experiment_grade(student_id=stu.id, experiment_id=exp.id, manual_grade=82.5, graded_by=ins.id)
    assert gr2.manual_grade == 82.5
    assert gr2.auto_grade is None
    assert 'lab_report' in (gr2.overridden_components or [])


# 10. content_publish.py rubric requires test cases / quiz questions
def test_10_content_publish_rubric_readiness(app_ctx):
    from app.services.content_publish import validate_experiment_publishable

    inst = Institution(name='Pub Inst', code='PUB1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins = _seed_user('ins@pub.edu', 'Ins Pub', 'instructor', inst.id)
    _, _, _, _, subj, _ = _seed_academic_chain(inst.id, ins.id, '10P')
    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=ins.id,
        exp_number=1, title='Lab With Rubric', problem_statement='Solve it',
        rubric_test_cases=50, rubric_quiz=0,
    )
    db.session.add(exp)
    db.session.commit()

    err_tc = validate_experiment_publishable(exp)
    assert err_tc is not None and 'test cases' in err_tc.lower()

    db.session.add(TestCase(experiment_id=exp.id, input_data='1', expected_output='1'))
    exp.rubric_quiz = 20
    db.session.commit()
    err_q = validate_experiment_publishable(exp)
    assert err_q is not None and 'quiz' in err_q.lower()

    exp.rubric_quiz = 0
    db.session.commit()
    assert validate_experiment_publishable(exp) is None


# 11. instructor/routes.py exam_submitted_counts & enrolled roster scoping
def test_11_instructor_gradebook_exam_submitted_counts_and_roster(app_ctx):
    inst = Institution(name='GB Inst', code='GBI1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    ins = _seed_user('ins@gb.edu', 'Ins GB', 'instructor', inst.id)
    ia = _seed_user('ia@gb.edu', 'IA GB', 'institution_admin', inst.id)
    stu_in = _seed_user('in@gb.edu', 'In Stu', 'student', inst.id)
    stu_out = _seed_user('out@gb.edu', 'Out Stu', 'student', inst.id)
    _, _, _, sec, subj, _ = _seed_academic_chain(inst.id, ins.id, '11G')
    db.session.add(SectionStudent(section_id=sec.id, student_id=stu_in.id))

    exam = Exam(
        institution_id=inst.id, subject_id=subj.id, title='Midterm',
        is_published=True, grade_weight=0.5, created_by=ins.id,
    )
    db.session.add(exam)
    db.session.flush()
    # Enrolled student submitted an ungraded exam attempt (score=None)
    db.session.add(ExamAttempt(exam_id=exam.id, student_id=stu_in.id, status='submitted', score=None))
    # Non-enrolled student has a graded exam row (must be excluded)
    db.session.add(Grade(exam_id=exam.id, student_id=stu_out.id, final_grade=95.0))
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get(f'/api/instructor/subjects/{subj.id}/grade-summary', headers=_auth_header(ia))
    assert r.status_code == 200
    body = r.get_json()
    exam_item = next(x for x in body['experiments'] if x['id'] == exam.id)
    assert exam_item['submitted_count'] == 1
    assert exam_item['graded_count'] == 0


# 12. institution/extended.py avg_gpa=None & _pass_thresh
def test_12_institution_extended_null_gpa_and_pass_thresh():
    src = Path('app/institution/extended.py').read_text(encoding='utf-8')
    assert 'avg_gpa = None' in src
    assert 's >= 50.0' not in src
    assert 's < 50.0' not in src


# 13. institution/routes.py with_for_update() row locks
def test_13_institution_routes_with_for_update():
    src = Path('app/institution/routes.py').read_text(encoding='utf-8')
    assert src.count('.with_for_update()') >= 2


# 14. practice/routes.py quest_leaderboard excludes 0-solve users
def test_14_quest_leaderboard_excludes_zero_solved(app_ctx):
    inst = Institution(name='Pr Inst', code='PRI1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()
    stu_zero = _seed_user('z@pr.edu', 'Zero Solve', 'student', inst.id)
    stu_real = _seed_user('r@pr.edu', 'Real Solver', 'student', inst.id)
    db.session.add(StudentXP(student_id=stu_zero.id, total_xp=50, problems_solved=0))
    db.session.add(StudentXP(student_id=stu_real.id, total_xp=10, problems_solved=1))
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get('/api/practice/quest/leaderboard?scope=institution', headers=_auth_header(stu_real))
    assert r.status_code == 200
    ids = [e['student_id'] for e in r.get_json().get('leaderboard', [])]
    assert stu_real.id in ids
    assert stu_zero.id not in ids


# 15. plan_catalog.py & admin/platform.py IntegrityError safety
def test_15_seed_plan_tiers_and_gateways_integrity_error_safe(app_ctx):
    with patch.object(db.session, 'commit', side_effect=IntegrityError('stmt', {}, Exception('dup'))):
        assert seed_default_plan_tiers() == 0
        assert seed_default_gateways() == 0
    assert PlanTier.query.count() == 0
    assert PaymentGatewayConfig.query.count() == 0


# 16. admin/growth.py invoiced_institutions
def test_16_growth_billing_analytics_invoiced_institutions(app_ctx):
    pa = _seed_user('pa@grow.io', 'PA Grow', 'platform_admin', None)
    inst1 = Institution(name='Paid Inst', code='PD1', plan='pro', subscription_status='active', is_active=True)
    inst2 = Institution(name='Unpaid Inst', code='UP1', plan='pro', subscription_status='active', is_active=True)
    db.session.add_all([inst1, inst2])
    db.session.flush()
    db.session.add(Invoice(
        institution_id=inst1.id, invoice_number='INV-R2-001', amount=10000.0, status='paid', billing_date=datetime.utcnow()
    ))
    db.session.add(Invoice(
        institution_id=inst1.id, invoice_number='INV-R2-002', amount=10000.0, status='paid', billing_date=datetime.utcnow()
    ))
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get('/api/admin/analytics/unit-economics?days=30', headers=_auth_header(pa))
    assert r.status_code == 200
    body = r.get_json()
    assert 'invoiced_institutions' in body
    assert body['invoiced_institutions'] == 1
    assert body['billed_institutions'] == 2
