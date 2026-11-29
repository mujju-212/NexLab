"""Phase 3 Adversarial Tests: Cross-Tenant Privacy & Analytics Reconciliation."""
from datetime import datetime, timedelta
import json
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.academic import (
    AcademicYear, Department, Batch, Section, SectionSubject, SectionStudent,
)
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.exam import Exam, ExamAttempt
from app.models.session import LabSession, SessionAttendance
from app.models.practice import StudentXP, PlatformRating
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.billing import Invoice
from app.platform_rank.leaderboard import get_platform_leaderboard
from flask_jwt_extended import create_access_token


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
    token = create_access_token(identity=user.id, additional_claims={"role": user.role, "institution_id": user.institution_id})
    return {'Authorization': f'Bearer {token}'}


def _seed_inst(code='INST1', name='Inst One', plan='free', sub_status='active', tz='(GMT+05:30) Asia/Kolkata'):
    inst = Institution(
        name=name,
        code=code,
        plan=plan,
        subscription_status=sub_status,
        is_active=True,
        operational_settings=json.dumps({'default_timezone': tz}),
    )
    db.session.add(inst)
    db.session.flush()
    return inst


def _seed_user(email, full_name, role='student', institution_id=None):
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


# ── 3A: Integrity Queue Scope + Leaderboards PII Masking + 0-Solve Rank Gating ──

def test_integrity_review_queue_blocks_non_platform_admin_platform_scope(app_ctx):
    inst = _seed_inst('IQ1', 'IQ Inst')
    inst_admin = _seed_user('ia@iq.edu', 'Inst Admin', role='institution_admin', institution_id=inst.id)
    instructor = _seed_user('ins@iq.edu', 'Instructor One', role='instructor', institution_id=inst.id)
    plat_admin = _seed_user('pa@nexlab.io', 'Platform Admin', role='platform_admin', institution_id=None)
    db.session.commit()

    client = app_ctx.test_client()
    r1 = client.get(
        '/api/analytics/integrity/review-queue?scope_level=platform',
        headers=_auth_header(inst_admin),
    )
    assert r1.status_code == 403

    r2 = client.get(
        '/api/analytics/integrity/review-queue?scope_level=PLATFORM',
        headers=_auth_header(instructor),
    )
    assert r2.status_code == 403

    r3 = client.get(
        '/api/analytics/integrity/review-queue?scope_level=platform',
        headers=_auth_header(plat_admin),
    )
    assert r3.status_code == 200


def test_platform_leaderboard_masks_non_public_and_guards_empty_institution_scope(app_ctx):
    inst1 = _seed_inst('LB1', 'LB Inst 1')
    inst2 = _seed_inst('LB2', 'LB Inst 2')
    u_priv = _seed_user('priv@lb1.edu', 'Secret Student', role='student', institution_id=inst1.id)
    u_pub = _seed_user('pub@lb2.edu', 'Public Coder', role='student', institution_id=inst2.id)
    u_me = _seed_user('me@lb1.edu', 'Viewer Student', role='student', institution_id=inst1.id)

    db.session.add_all([
        StudentXP(student_id=u_priv.id, total_xp=500, problems_solved=5, profile_public=False),
        StudentXP(student_id=u_pub.id, total_xp=400, problems_solved=4, profile_public=True, profile_slug='public-coder'),
        StudentXP(student_id=u_me.id, total_xp=300, problems_solved=3, profile_public=False),
        PlatformRating(student_id=u_priv.id, rating=1500.0, problems_solved=5),
        PlatformRating(student_id=u_pub.id, rating=1400.0, problems_solved=4),
        PlatformRating(student_id=u_me.id, rating=1300.0, problems_solved=3),
    ])
    db.session.commit()

    # Empty institution scope_id must return empty board (not leak global users)
    empty_inst = get_platform_leaderboard(scope='institution', scope_id=None, current_student_id=u_me.id)
    assert empty_inst['cohort_size'] == 0
    assert empty_inst['leaderboard'] == []

    # Global board masks u_priv, reveals u_pub (profile_public=True) and u_me (self)
    glob = get_platform_leaderboard(scope='global', current_student_id=u_me.id)
    rows = glob['leaderboard']
    assert len(rows) == 3
    assert rows[0]['name'] == 'Anonymous Coder'
    assert rows[0]['student_id'] != u_priv.id
    assert rows[0]['student_id'].startswith('anon-')
    assert rows[1]['name'] == 'Public Coder'
    assert rows[1]['student_id'] == u_pub.id
    assert rows[1]['profile_slug'] == 'public-coder'
    assert rows[2]['name'] == 'Viewer Student'
    assert rows[2]['student_id'] == u_me.id
    assert rows[2]['is_current_user'] is True

    # Institution board reveals same-institution students even when profile_public=False
    inst_board = get_platform_leaderboard(scope='institution', scope_id=inst1.id, current_student_id=u_me.id)
    inst_names = [r['name'] for r in inst_board['leaderboard']]
    assert 'Secret Student' in inst_names
    assert 'Public Coder' not in inst_names


def test_course_and_quest_leaderboards_mask_non_public_users(app_ctx):
    inst1 = _seed_inst('CQ1', 'CQ Inst 1')
    inst2 = _seed_inst('CQ2', 'CQ Inst 2')
    u_priv = _seed_user('priv@cq1.edu', 'Private Alice', role='student', institution_id=inst1.id)
    u_pub = _seed_user('pub@cq2.edu', 'Public Bob', role='student', institution_id=inst2.id)
    u_viewer = _seed_user('viewer@cq2.edu', 'Viewer Carol', role='student', institution_id=inst2.id)

    db.session.add_all([
        StudentXP(student_id=u_priv.id, total_xp=200, problems_solved=2, profile_public=False),
        StudentXP(student_id=u_pub.id, total_xp=150, problems_solved=2, profile_public=True),
        StudentXP(student_id=u_viewer.id, total_xp=50, problems_solved=1, profile_public=False),
    ])
    course = PlatformCourse(title='Python 101', slug='python-101', is_published=True)
    db.session.add(course)
    db.session.flush()
    ex = PlatformExercise(course_id=course.id, title='Ex 1', is_published=True, xp_reward=50)
    db.session.add(ex)
    db.session.flush()
    db.session.add_all([
        PlatformProgress(user_id=u_priv.id, course_id=course.id, exercise_id=ex.id, status='solved', xp_earned=50),
        PlatformProgress(user_id=u_pub.id, course_id=course.id, exercise_id=ex.id, status='solved', xp_earned=40),
    ])
    db.session.commit()

    client = app_ctx.test_client()
    # Unauthenticated course leaderboard must mask Private Alice
    r_course = client.get(f'/api/platform-user/leaderboard/{course.slug}')
    assert r_course.status_code == 200
    lb = r_course.get_json()['leaderboard']
    assert lb[0]['name'] == 'Anonymous'
    assert lb[0]['user_id'] != u_priv.id
    assert lb[1]['name'] == 'Public Bob'
    assert lb[1]['user_id'] == u_pub.id

    # Quest leaderboard global scope masks Private Alice for Viewer Carol
    r_quest = client.get('/api/practice/quest/leaderboard?scope=global', headers=_auth_header(u_viewer))
    assert r_quest.status_code == 200
    qlb = r_quest.get_json()['leaderboard']
    assert qlb[0]['name'] == 'Anonymous Learner'
    assert qlb[0]['student_id'] != u_priv.id
    assert qlb[1]['name'] == 'Public Bob'
    assert qlb[2]['name'] == 'Viewer Carol'
    assert qlb[2]['is_me'] is True


def test_zero_solve_checkin_user_gets_no_global_rank_or_percentile(app_ctx):
    u_checkin = _seed_user('checkin@nexlab.io', 'Daily Checkin Only', role='platform_user', institution_id=None)
    db.session.add(StudentXP(student_id=u_checkin.id, total_xp=5, problems_solved=0))
    course = PlatformCourse(title='DSA Basics', slug='dsa-basics', is_published=True)
    db.session.add(course)
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get(f'/api/platform-user/courses/{course.slug}', headers=_auth_header(u_checkin))
    assert r.status_code == 200
    prog = r.get_json()['user_progress']
    assert prog['global_rank'] is None
    assert prog['top_percentile'] is None


# ── 3B: Instructor Grading Hub & Institution Grades Empty Trend Buckets ──

def test_grading_hub_null_unattempted_exam_denominator_and_real_attendance(app_ctx):
    inst = _seed_inst('GH1', 'GH Inst')
    instructor = _seed_user('inst@gh1.edu', 'Prof GH', role='instructor', institution_id=inst.id)
    stu = _seed_user('stu@gh1.edu', 'Student GH', role='student', institution_id=inst.id)

    ay = AcademicYear(institution_id=inst.id, year_label='2026-27', is_active=True)
    db.session.add(ay)
    db.session.flush()
    dept = Department(institution_id=inst.id, name='CSE', code='CSE')
    db.session.add(dept)
    db.session.flush()
    batch = Batch(institution_id=inst.id, department_id=dept.id, year_id=ay.id, name='2026')
    db.session.add(batch)
    db.session.flush()
    sec = Section(institution_id=inst.id, batch_id=batch.id, name='Sec A')
    db.session.add(sec)
    db.session.flush()
    subj = Subject(institution_id=inst.id, department_id=dept.id, name='OS Lab', code='OS101', total_marks=100)
    db.session.add(subj)
    db.session.flush()
    ss = SectionSubject(institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=instructor.id)
    db.session.add(ss)
    db.session.add(SectionStudent(section_id=sec.id, student_id=stu.id))
    db.session.flush()

    exp = Experiment(
        institution_id=inst.id, subject_id=subj.id, instructor_id=instructor.id, exp_number=1, title='Lab 1',
        weightage=50, grade_scale=100, is_published=True,
    )
    exam = Exam(
        institution_id=inst.id, subject_id=subj.id, title='Midterm Exam',
        grade_weight=0.5, is_published=True,
    )
    db.session.add_all([exp, exam])
    db.session.flush()

    # Real attendance: 1 present, 1 absent => 50.0%
    now_dt = datetime.utcnow()
    s1 = LabSession(institution_id=inst.id, section_subject_id=ss.id, title='S1', status='completed', scheduled_at=now_dt - timedelta(days=2), duration_minutes=60)
    s2 = LabSession(institution_id=inst.id, section_subject_id=ss.id, title='S2', status='completed', scheduled_at=now_dt - timedelta(days=1), duration_minutes=60)
    db.session.add_all([s1, s2])
    db.session.flush()
    db.session.add_all([
        SessionAttendance(session_id=s1.id, student_id=stu.id, status='present'),
        SessionAttendance(session_id=s2.id, student_id=stu.id, status='absent'),
    ])
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get(f'/api/instructor/subjects/{subj.id}/grade-summary', headers=_auth_header(instructor))
    assert r.status_code == 200
    data = r.get_json()
    stu_row = data['students'][0]
    # Unattempted standalone exam must be None (not 0.0)
    assert stu_row['experiment_scores'][exam.id] is None
    # Attendance comes from SessionAttendance (1/2 = 50.0%)
    assert stu_row['attendance_pct'] == 50.0
    # Denominator includes both 1 published lab + 1 standalone exam = 2 expected
    assert data['stats']['not_submitted_count'] == 2


def test_institution_grades_empty_trend_buckets_return_none_with_sample_size(app_ctx):
    inst = _seed_inst('IG1', 'IG Inst')
    admin = _seed_user('admin@ig1.edu', 'IG Admin', role='institution_admin', institution_id=inst.id)
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get('/api/institution/analytics/grades', headers=_auth_header(admin))
    assert r.status_code == 200
    trends = r.get_json().get('trends', [])
    assert len(trends) > 0
    for pt in trends:
        assert pt['institution_avg'] is None
        assert pt['department_avg'] is None
        assert pt['top_performers'] is None
        assert pt['sample_size'] == 0


# ── 3C: Attendance Matrix Timezone Binning & Dashboard Live vs Scheduled ──

def test_attendance_heatmap_uses_institution_timezone_and_dashboard_splits_live_scheduled(app_ctx):
    inst = _seed_inst('TZ1', 'IST Inst', tz='(GMT+05:30) Asia/Kolkata')
    admin = _seed_user('admin@tz1.edu', 'TZ Admin', role='institution_admin', institution_id=inst.id)
    instructor = _seed_user('inst@tz1.edu', 'TZ Prof', role='instructor', institution_id=inst.id)
    stu = _seed_user('stu@tz1.edu', 'TZ Student', role='student', institution_id=inst.id)

    ay = AcademicYear(institution_id=inst.id, year_label='2026-27', is_active=True)
    db.session.add(ay)
    db.session.flush()
    dept = Department(institution_id=inst.id, name='ECE', code='ECE')
    db.session.add(dept)
    db.session.flush()
    batch = Batch(institution_id=inst.id, department_id=dept.id, year_id=ay.id, name='2026')
    db.session.add(batch)
    db.session.flush()
    sec = Section(institution_id=inst.id, batch_id=batch.id, name='Sec 1')
    db.session.add(sec)
    db.session.flush()
    subj = Subject(institution_id=inst.id, department_id=dept.id, name='DSP', code='DSP1')
    db.session.add(subj)
    db.session.flush()
    ss = SectionSubject(institution_id=inst.id, section_id=sec.id, subject_id=subj.id, instructor_id=instructor.id)
    db.session.add(ss)
    db.session.add(SectionStudent(section_id=sec.id, student_id=stu.id))
    db.session.flush()

    # Recent Monday at 04:30 UTC => 10:00 AM IST (Mon 10AM)
    now = datetime.utcnow()
    days_since_mon = now.weekday()
    monday_utc = (now - timedelta(days=days_since_mon)).replace(hour=4, minute=30, second=0, microsecond=0)
    if monday_utc > now:
        monday_utc -= timedelta(days=7)

    s_live = LabSession(
        institution_id=inst.id, section_subject_id=ss.id,
        title='Live Lab', status='active', scheduled_at=monday_utc, duration_minutes=60,
    )
    s_sched1 = LabSession(
        institution_id=inst.id, section_subject_id=ss.id,
        title='Sched 1', status='scheduled', scheduled_at=now + timedelta(days=1), duration_minutes=60,
    )
    s_sched2 = LabSession(
        institution_id=inst.id, section_subject_id=ss.id,
        title='Sched 2', status='scheduled', scheduled_at=now + timedelta(days=2), duration_minutes=60,
    )
    db.session.add_all([s_live, s_sched1, s_sched2])
    db.session.flush()
    db.session.add(SessionAttendance(session_id=s_live.id, student_id=stu.id, status='present'))
    db.session.commit()

    client = app_ctx.test_client()
    # Dashboard separates live_sessions (1) and scheduled_sessions (2)
    r_dash = client.get('/api/institution/dashboard', headers=_auth_header(admin))
    assert r_dash.status_code == 200
    stats = r_dash.get_json()['stats']
    assert stats['live_sessions'] == 1
    assert stats['scheduled_sessions'] == 2
    assert stats['active_sessions'] == 3

    # Attendance heatmap bins 04:30 UTC Monday into Mon 10AM IST
    r_att = client.get('/api/institution/analytics/attendance?days=30', headers=_auth_header(admin))
    assert r_att.status_code == 200
    heatmap = r_att.get_json()['heatmap']
    mon_10 = next(c for c in heatmap if c['day'] == 'Mon' and c['hour'] == 10)
    assert mon_10['session_count'] == 1
    assert mon_10['attendance_rate'] == 100.0


# ── 3D: Admin Growth Assigned-Plan Run Rate vs Invoiced Collected Revenue ──

def test_admin_unit_economics_separates_assigned_plan_mrr_from_invoiced_paid(app_ctx):
    plat_admin = _seed_user('pa@econ.io', 'Plat Admin', role='platform_admin', institution_id=None)
    _seed_inst('FREE1', 'Free College', plan='free', sub_status='active')
    paid_inst = _seed_inst('STARTER1', 'Starter College', plan='starter', sub_status='active')
    _seed_inst('PASTDUE1', 'Past Due College', plan='pro', sub_status='past_due')

    now = datetime.utcnow()
    db.session.add_all([
        Invoice(institution_id=paid_inst.id, invoice_number='INV-001', amount=1999.0, status='paid', billing_date=now - timedelta(days=2)),
        Invoice(institution_id=paid_inst.id, invoice_number='INV-002', amount=500.0, status='pending', billing_date=now - timedelta(days=1)),
    ])
    db.session.commit()

    client = app_ctx.test_client()
    r = client.get('/api/admin/analytics/unit-economics?days=30', headers=_auth_header(plat_admin))
    assert r.status_code == 200
    body = r.get_json()
    assert body['active_institutions'] == 3
    assert body['billed_institutions'] == 1
    assert body['past_due_institutions'] == 1
    assert body['assigned_plan_mrr_inr'] == body['mrr_inr']
    assert body['assigned_plan_mrr_inr'] > 0
    assert body['invoiced_paid_inr_window'] == 1999.0
    assert body['invoiced_pending_inr_window'] == 500.0
    assert body['collected_mrr_inr'] == 1999.0
