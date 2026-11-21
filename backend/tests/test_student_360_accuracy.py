"""
Comprehensive mathematical & holistic data accuracy tests for Student 360
(GET /api/institution/analytics/student-360/<student_id>).
"""
import os
import sys
import uuid
from datetime import datetime, date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['DOCKER_RUNNER_ENABLED'] = 'false'
os.environ['FLASK_ENV'] = 'development'
os.environ['DATABASE_URL'] = 'sqlite:////tmp/nexlab_s360_test.db'

from app import create_app
from app.extensions import db
from flask_jwt_extended import create_access_token
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import (
    AcademicYear, Batch, Department, Section, SectionStudent, SectionSubject,
)
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.exam import Exam, ExamAttempt
from app.models.grading import Grade
from app.models.session import LabSession, SessionAttendance
from app.models.knowledge import ConceptMastery, FocusScore
from app.models.proctor_event import ProctorEvent
from app.models.analytics_snapshot import StudentMetricSnapshot
from app.models.analytics_config import AnalyticsConfig
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import (
    StudyPlan, StudyPlanProgress, StudentXP, StudentBadge, PlatformRating,
)


@pytest.fixture
def client():
    if os.path.exists('/tmp/nexlab_s360_test.db'):
        os.remove('/tmp/nexlab_s360_test.db')
    app = create_app('development')
    app.config['TESTING'] = True
    app.config['RATELIMIT_ENABLED'] = False
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def _auth_header(user):
    tok = create_access_token(
        identity=user.id,
        additional_claims={'role': user.role, 'institution_id': user.institution_id},
    )
    return {'Authorization': f'Bearer {tok}'}


def test_student_360_end_to_end_math_and_holistic_history(client):
    with client.application.app_context():
        now = datetime.utcnow()
        inst = Institution(id=str(uuid.uuid4()), name='NexLab Institute', code='NXI')
        db.session.add(inst)
        db.session.flush()

        admin = User(
            id=str(uuid.uuid4()), institution_id=inst.id, role='institution_admin',
            full_name='Admin User', email='admin@nxi.edu', is_active=True, password_hash='x',
        )
        instructor = User(
            id=str(uuid.uuid4()), institution_id=inst.id, role='instructor',
            full_name='Dr. Meera Rao', email='meera@nxi.edu', is_active=True, password_hash='x',
        )

        dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name='Computer Science', code='CSE')
        other_dept = Department(id=str(uuid.uuid4()), institution_id=inst.id, name='Mechanical', code='MECH')
        db.session.add_all([admin, instructor, dept, other_dept])
        db.session.flush()

        # Target student + higher-scoring peer + inactive peer + ungraded peer
        student = User(
            id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id,
            role='student', full_name='Aarav Sharma', email='aarav@nxi.edu',
            roll_number='CS2024001', year_of_study=2, semester=4, is_active=True, password_hash='x',
        )
        top_peer = User(
            id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id,
            role='student', full_name='Top Peer', email='top@nxi.edu', is_active=True, password_hash='x',
        )
        inactive_peer = User(
            id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id,
            role='student', full_name='Inactive Peer', email='inactive@nxi.edu', is_active=False, password_hash='x',
        )
        ungraded_peer = User(
            id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id,
            role='student', full_name='Fresh Student', email='fresh@nxi.edu', is_active=True, password_hash='x',
        )
        db.session.add_all([student, top_peer, inactive_peer, ungraded_peer])
        db.session.flush()

        # Two academic years: Previous (2024-25) and Active (2025-26)
        ay_prev = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label='2024-25', is_active=False)
        ay_curr = AcademicYear(id=str(uuid.uuid4()), institution_id=inst.id, year_label='2025-26', is_active=True)
        db.session.add_all([ay_prev, ay_curr])
        db.session.flush()

        batch_prev = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=ay_prev.id, department_id=dept.id, name='B.Tech CSE Y1', program='B.Tech')
        batch_curr = Batch(id=str(uuid.uuid4()), institution_id=inst.id, year_id=ay_curr.id, department_id=dept.id, name='B.Tech CSE Y2', program='B.Tech')
        db.session.add_all([batch_prev, batch_curr])
        db.session.flush()

        sec_prev = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch_prev.id, name='CSE-1A', is_active=False)
        sec_curr = Section(id=str(uuid.uuid4()), institution_id=inst.id, batch_id=batch_curr.id, name='CSE-2A', is_active=True)
        db.session.add_all([sec_prev, sec_curr])
        db.session.flush()

        # Enroll in both sections (previous year earlier, current year later)
        db.session.add(SectionStudent(section_id=sec_prev.id, student_id=student.id, enrolled_at=now - timedelta(days=300)))
        db.session.add(SectionStudent(section_id=sec_curr.id, student_id=student.id, enrolled_at=now - timedelta(days=40)))

        # Subjects: DSA (current), Python Basics (previous), Thermodynamics (UNENROLLED!)
        subj_dsa = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name='Data Structures', code='CS201')
        subj_py = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=dept.id, name='Python Fundamentals', code='CS101')
        subj_mech = Subject(id=str(uuid.uuid4()), institution_id=inst.id, department_id=other_dept.id, name='Thermodynamics', code='ME101')
        db.session.add_all([subj_dsa, subj_py, subj_mech])
        db.session.flush()

        ss_curr = SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec_curr.id, subject_id=subj_dsa.id, instructor_id=instructor.id)
        ss_prev = SectionSubject(id=str(uuid.uuid4()), institution_id=inst.id, section_id=sec_prev.id, subject_id=subj_py.id, instructor_id=instructor.id)
        db.session.add_all([ss_curr, ss_prev])
        db.session.flush()

        # Experiments: 2 in DSA (enrolled), 1 in Python (enrolled), 5 in Mech (UNENROLLED - must NOT pollute denominator!)
        exp1 = Experiment(id=str(uuid.uuid4()), institution_id=inst.id, instructor_id=instructor.id, subject_id=subj_dsa.id, exp_number=1, title='Binary Trees Lab', experiment_type='lab', grade_scale=10, weightage=20, is_published=True)
        exp2 = Experiment(id=str(uuid.uuid4()), institution_id=inst.id, instructor_id=instructor.id, subject_id=subj_dsa.id, exp_number=2, title='Graph Traversal Lab', experiment_type='coding', grade_scale=100, weightage=20, is_published=True)
        exp3 = Experiment(id=str(uuid.uuid4()), institution_id=inst.id, instructor_id=instructor.id, subject_id=subj_py.id, exp_number=1, title='Loops & Recursion', experiment_type='lab', grade_scale=100, weightage=10, is_published=True)
        db.session.add_all([exp1, exp2, exp3])
        db.session.flush()
        for i in range(5):
            db.session.add(Experiment(id=str(uuid.uuid4()), institution_id=inst.id, instructor_id=instructor.id, subject_id=subj_mech.id, exp_number=i+1, title=f'Mech Exp {i}', is_published=True))

        # Grades:
        # Target student: exp1 final_grade=35.0 (FAIL on 0-100 scale even though grade_scale=10!), exp3 final_grade=85.0 (PASS)
        # Avg of [35.0, 85.0] = 60.0; weighted in 90d window: (35*20 + 85*10)/30 = 1550/30 = 51.67
        g1 = Grade(id=str(uuid.uuid4()), student_id=student.id, experiment_id=exp1.id, final_grade=35.0, auto_grade=35.0, created_at=now - timedelta(days=5))
        g2 = Grade(id=str(uuid.uuid4()), student_id=student.id, experiment_id=exp3.id, final_grade=85.0, auto_grade=85.0, created_at=now - timedelta(days=10))
        # Top peer: 92.0 (active -> ranks #1); Inactive peer: 99.0 (inactive -> MUST NOT outrank!)
        g_top = Grade(id=str(uuid.uuid4()), student_id=top_peer.id, experiment_id=exp1.id, final_grade=92.0, created_at=now - timedelta(days=3))
        g_inact = Grade(id=str(uuid.uuid4()), student_id=inactive_peer.id, experiment_id=exp1.id, final_grade=99.0, created_at=now - timedelta(days=3))
        db.session.add_all([g1, g2, g_top, g_inact])

        # Standalone Exam + Attempt
        exam1 = Exam(id=str(uuid.uuid4()), institution_id=inst.id, subject_id=subj_dsa.id, created_by=instructor.id, title='DSA Midterm Exam', exam_type='mixed', pass_threshold=50, grade_weight=0.3, is_published=True)
        db.session.add(exam1)
        db.session.flush()
        att_exam = ExamAttempt(id=str(uuid.uuid4()), exam_id=exam1.id, student_id=student.id, score=78.0, total_points=39.0, max_points=50.0, passed=True, status='submitted', submitted_at=now - timedelta(days=2))
        db.session.add(att_exam)

        # Attendance: 1 present (1.0), 1 late (0.8), 1 partial (0.6), 1 absent (0.0) + 1 CANCELLED (must be ignored!)
        # Weighted rate = (1.0 + 0.8 + 0.6 + 0.0) / 4 * 100 = 60.0%
        for idx, (status, sess_status) in enumerate([
            ('present', 'ended'), ('late', 'ended'), ('partial', 'ended'), ('absent', 'ended'), ('absent', 'cancelled')
        ]):
            ls = LabSession(
                id=str(uuid.uuid4()), institution_id=inst.id, section_subject_id=ss_curr.id,
                title=f'DSA Session {idx+1}', status=sess_status, duration_minutes=60, scheduled_at=now - timedelta(days=idx + 1),
            )
            db.session.add(ls)
            db.session.flush()
            db.session.add(SessionAttendance(
                session_id=ls.id, student_id=student.id,
                status=status, total_time_seconds=3600 if status != 'absent' else 0,
            ))

        # Concept Mastery (with real experiment_count)
        db.session.add(ConceptMastery(student_id=student.id, institution_id=inst.id, concept='trees', mastery_score=74.5, experiment_count=3, last_updated=now - timedelta(days=1)))
        db.session.add(ConceptMastery(student_id=student.id, institution_id=inst.id, concept='unused_zero', mastery_score=10.0, experiment_count=0, last_updated=now))

        # 35 historical snapshots (must return LATEST 30 in ascending order, and prior snapshot sets previous_risk!)
        for d_off in range(35, 0, -1):
            snap_dt = date.today() - timedelta(days=d_off)
            db.session.add(StudentMetricSnapshot(
                id=str(uuid.uuid4()), institution_id=inst.id, student_id=student.id,
                snapshot_date=snap_dt,
                metrics={'grade_avg': 50.0 + d_off * 0.5, 'risk': {'risk_score': 75.0 if d_off == 1 else 60.0}},
            ))

        # Individual Practice: XP, Course, StudyPlan, Badge, Rating
        db.session.add(StudentXP(student_id=student.id, total_xp=420, level=3, level_name='Apprentice', streak_days=6, problems_solved=14, easy_solved=9, medium_solved=4, hard_solved=1))
        pc = PlatformCourse(id=str(uuid.uuid4()), slug='python-dsa', title='Python DSA Track', difficulty='intermediate', language='python', is_published=True)
        db.session.add(pc)
        db.session.flush()
        pe1 = PlatformExercise(id=str(uuid.uuid4()), course_id=pc.id, title='Two Sum', difficulty='easy', xp_reward=10, is_published=True)
        pe2 = PlatformExercise(id=str(uuid.uuid4()), course_id=pc.id, title='LRU Cache', difficulty='medium', xp_reward=25, is_published=True)
        db.session.add_all([pe1, pe2])
        db.session.flush()
        db.session.add(PlatformProgress(user_id=student.id, exercise_id=pe1.id, course_id=pc.id, status='solved', attempts=1, best_score=100.0, xp_earned=10, solved_at=now - timedelta(days=1)))
        sp = StudyPlan(id=str(uuid.uuid4()), slug='nexlab-75', title='NexLab 75', total_problems=10, difficulty_mix='Easy-Hard')
        db.session.add(sp)
        db.session.flush()
        db.session.add(StudyPlanProgress(student_id=student.id, plan_id=sp.id, solved_slugs=['two-sum', 'valid-parens', 'merge-lists']))
        db.session.add(StudentBadge(student_id=student.id, badge_id='first_solve'))
        db.session.add(PlatformRating(student_id=student.id, rating=1425.5, global_rank=12, global_percentile=88.4, problems_solved=14))

        db.session.commit()

        # Call Student 360 for target student
        headers = _auth_header(admin)
        resp = client.get(f'/api/institution/analytics/student-360/{student.id}', headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        data = resp.get_json()

        # 1. Active section & multi-year history
        assert data['student']['section_name'] == 'CSE-2A'
        assert data['student']['academic_year'] == '2025-26'
        assert len(data['academic_history']) == 2
        assert data['academic_history'][0]['academic_year'] == '2025-26'
        assert data['academic_history'][0]['is_current'] is True
        assert data['academic_history'][1]['academic_year'] == '2024-25'
        assert data['academic_history'][1]['is_current'] is False

        # 2. Subject-scoped completion (3 enrolled experiments, NOT 8 institution-wide!)
        assert data['kpis']['total_assigned'] == 3
        assert data['kpis']['completed_count'] == 2
        assert data['kpis']['completion_pct'] == 66.7

        # 3. Grade scale bug fixed: 35.0 on grade_scale=10 MUST be is_passing=False!
        g_by_exp = {g['experiment_id']: g for g in data['grades']}
        assert g_by_exp[exp1.id]['is_passing'] is False
        assert g_by_exp[exp1.id]['type'] == 'lab'
        assert g_by_exp[exp3.id]['is_passing'] is True

        # 4. Unified attendance (60.0%, cancelled excluded, matches KPI)
        assert data['attendance']['total_count'] == 4
        assert data['attendance']['rate'] == 60.0
        assert data['kpis']['attendance_rate'] == 60.0

        # 5. Radar filters experiment_count > 0 and returns real count=3
        assert len(data['radar']) == 1
        assert data['radar'][0]['concept'] == 'trees'
        assert data['radar'][0]['attempts'] == 3

        # 6. Ranking: active students only (top_peer #1, student #2; inactive_peer ignored!)
        assert data['kpis']['total_institution_students'] == 3  # student, top_peer, ungraded_peer
        assert data['kpis']['institution_rank'] == 2
        assert data['kpis']['platform_rank'] == 2

        # 7. Trends: latest 30 snapshots in ascending chronological order
        assert len(data['trends']) == 30
        assert data['trends'][-1]['date'] == (date.today() - timedelta(days=1)).isoformat()
        assert data['trends'][0]['date'] == (date.today() - timedelta(days=30)).isoformat()

        # 8. Risk trend uses previous_risk (75.0 from yesterday's snapshot)
        assert data['risk']['risk_delta'] is not None
        assert data['risk']['trend_arrow'] in ('rising', 'falling', 'stable')

        # 9. Per-subject breakdown & exams
        assert len(data['subjects']) == 2
        dsa_subj = next(s for s in data['subjects'] if s['subject_code'] == 'CS201')
        assert dsa_subj['total_assigned'] == 2
        assert dsa_subj['completed_count'] == 1
        assert dsa_subj['avg_grade'] == 35.0
        assert dsa_subj['exam_avg'] == 78.0
        assert dsa_subj['attendance_rate'] == 60.0
        assert len(data['exams']) == 1
        assert data['exams'][0]['title'] == 'DSA Midterm Exam'
        assert data['exams'][0]['passed'] is True

        # 10. Individual Practice courses, study plans, XP, badges, rating
        prac = data['practice']
        assert prac['total_xp'] == 420
        assert prac['streak_days'] == 6
        assert prac['problems_solved'] == 14
        assert len(prac['courses']) == 1
        assert prac['courses'][0]['title'] == 'Python DSA Track'
        assert prac['courses'][0]['solved_count'] == 1
        assert prac['courses'][0]['total_exercises'] == 2
        assert prac['courses'][0]['completion_pct'] == 50.0
        assert len(prac['study_plans']) == 1
        assert prac['study_plans'][0]['completion_pct'] == 30.0
        assert len(prac['badges']) == 1
        assert prac['rating']['rating'] == 1425.5

        # 11. Ungraded student gets None for ranks & grade_avg (never fake #1 or 0.0)
        resp2 = client.get(f'/api/institution/analytics/student-360/{ungraded_peer.id}', headers=headers)
        assert resp2.status_code == 200
        d2 = resp2.get_json()
        assert d2['kpis']['institution_rank'] is None
        assert d2['kpis']['platform_rank'] is None
        assert d2['kpis']['grade_avg'] is None
        assert d2['kpis']['attendance_rate'] is None
        assert d2['integrity']['sessions_monitored'] == 0
