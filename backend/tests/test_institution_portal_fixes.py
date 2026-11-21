"""
Regression tests for Worker 1 hardening fixes:
  (a) Cross-tenant attempt_replay returns no cross-tenant data (404 / empty payload).
  (b) normalize_mastery_pct(1.0) does not inflate 1% to 100%.
  (c) HTTP analytics cache invalidates immediately after a tenant write.
  (d) /ai-usage summary matches filtered logs (?feature=...).
  (e) Backward-compatible pagination metadata & limits on announcements, invoices,
      section students, session students, and ai quotas.
  (f) Formula consistency: delta_vs_previous when previous == 0, risk band_percentages
      denominator matches at_risk_pct, session_students does not fabricate NDU2024 roll numbers.
"""
import base64
import json
import uuid
from datetime import datetime, timedelta

import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.analytics.metrics import normalize_mastery_pct
from app.analytics.composite import delta_vs_previous
from app.analytics.risk import compute_cohort_risk_summary
from app.analytics.advanced import get_attempt_replay
from app.analytics import freshness
from app.models.institution import Institution
from app.models.user import User
from app.models.subject import Subject
from app.models.experiment import Experiment
from app.models.submission import CodeAttempt, CodeVersion
from app.models.academic import AcademicYear, Batch, Section, SectionStudent, SectionSubject
from app.models.session import LabSession
from app.models.ai_usage import AIUsageLog
from app.models.ai_governance import AIUserQuota
from app.models.announcement import Announcement
from app.models.billing import Invoice


@pytest.fixture
def app_ctx():
    app = create_app()
    app.config.update({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:',
        'SQLALCHEMY_ENGINE_OPTIONS': {},
        'JWT_SECRET_KEY': 'test-portal-fixes-secret',
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def seed(app_ctx):
    now = datetime.utcnow()
    sfx = uuid.uuid4().hex[:6].upper()
    inst_a = Institution(id=str(uuid.uuid4()), name='Inst A', code=f'INSTA-{sfx}', plan='pro', is_active=True)
    inst_b = Institution(id=str(uuid.uuid4()), name='Inst B', code=f'INSTB-{sfx}', plan='free', is_active=True)
    db.session.add_all([inst_a, inst_b])
    db.session.flush()

    pw = bcrypt.hashpw(b'Secret123!', bcrypt.gensalt()).decode()
    admin_a = User(id=str(uuid.uuid4()), institution_id=inst_a.id, email='admin_a@insta.edu', full_name='Admin A', role='institution_admin', password_hash=pw, is_active=True)
    stu_a = User(id=str(uuid.uuid4()), institution_id=inst_a.id, email='stu_a@insta.edu', full_name='Student A', role='student', password_hash=pw, is_active=True, roll_number=None)
    stu_a2 = User(id=str(uuid.uuid4()), institution_id=inst_a.id, email='stu_a2@insta.edu', full_name='Student A2', role='student', password_hash=pw, is_active=True, roll_number='CS102')
    stu_b = User(id=str(uuid.uuid4()), institution_id=inst_b.id, email='stu_b@instb.edu', full_name='Student B', role='student', password_hash=pw, is_active=True)
    inst_user_a = User(id=str(uuid.uuid4()), institution_id=inst_a.id, email='prof_a@insta.edu', full_name='Prof A', role='instructor', password_hash=pw, is_active=True)
    db.session.add_all([admin_a, stu_a, stu_a2, stu_b, inst_user_a])
    db.session.flush()

    subj_a = Subject(id=str(uuid.uuid4()), institution_id=inst_a.id, name='DSA', code='CS201')
    subj_b = Subject(id=str(uuid.uuid4()), institution_id=inst_b.id, name='OS', code='CS301')
    db.session.add_all([subj_a, subj_b])
    db.session.flush()

    exp_b = Experiment(id=str(uuid.uuid4()), institution_id=inst_b.id, instructor_id=stu_b.id, subject_id=subj_b.id, exp_number=1, title='Secret Inst B Exp', experiment_type='coding', is_published=True)
    db.session.add(exp_b)
    db.session.flush()

    # Cross-tenant version/attempt rows attached to exp_b
    db.session.add(CodeVersion(id=str(uuid.uuid4()), student_id=stu_a.id, experiment_id=exp_b.id, version_number=1, save_type='manual', is_full_snapshot=True, files={'main.py': 'print(1)'}, saved_at=now))
    db.session.add(CodeAttempt(id=str(uuid.uuid4()), student_id=stu_a.id, experiment_id=exp_b.id, attempt_number=1, language='python', files={'main.py': 'print(1)'}, compile_status='success', test_cases_passed=1, test_cases_total=1, submitted_at=now))

    # Academic structure for Inst A
    ay = AcademicYear(id=str(uuid.uuid4()), institution_id=inst_a.id, year_label='2025-26', is_active=True)
    db.session.add(ay)
    db.session.flush()
    batch = Batch(id=str(uuid.uuid4()), institution_id=inst_a.id, year_id=ay.id, name='Batch 1')
    db.session.add(batch)
    db.session.flush()
    section = Section(id=str(uuid.uuid4()), institution_id=inst_a.id, batch_id=batch.id, name='Sec A')
    db.session.add(section)
    db.session.flush()
    db.session.add_all([
        SectionStudent(section_id=section.id, student_id=stu_a.id),
        SectionStudent(section_id=section.id, student_id=stu_a2.id),
    ])
    ss = SectionSubject(id=str(uuid.uuid4()), institution_id=inst_a.id, section_id=section.id, subject_id=subj_a.id, instructor_id=inst_user_a.id)
    db.session.add(ss)
    db.session.flush()
    sess = LabSession(id=str(uuid.uuid4()), institution_id=inst_a.id, section_subject_id=ss.id, title='Lab 1', status='active', scheduled_at=now, duration_minutes=60)
    db.session.add(sess)

    # AI usage logs for /ai-usage consistency
    db.session.add_all([
        AIUsageLog(id=str(uuid.uuid4()), institution_id=inst_a.id, user_id=stu_a.id, role='student', feature='hint', model='llama-3', total_tokens=100, success=True, created_at=now),
        AIUsageLog(id=str(uuid.uuid4()), institution_id=inst_a.id, user_id=stu_a.id, role='student', feature='hint', model='llama-3', total_tokens=50, success=False, created_at=now),
        AIUsageLog(id=str(uuid.uuid4()), institution_id=inst_a.id, user_id=stu_a.id, role='student', feature='chat', model='llama-3', total_tokens=500, success=True, created_at=now),
    ])

    # Quotas for pagination
    db.session.add_all([
        AIUserQuota(id=str(uuid.uuid4()), institution_id=inst_a.id, user_id=stu_a.id, monthly_token_quota=50000, current_month_tokens=1000),
        AIUserQuota(id=str(uuid.uuid4()), institution_id=inst_a.id, user_id=stu_a2.id, monthly_token_quota=50000, current_month_tokens=2000),
    ])

    # Announcements for pagination
    for i in range(5):
        db.session.add(Announcement(id=str(uuid.uuid4()), institution_id=inst_a.id, title=f'Ann {i}', message='Body', author_id=admin_a.id, status='sent'))

    # Invoices for pagination
    for i in range(4):
        db.session.add(Invoice(id=str(uuid.uuid4()), institution_id=inst_a.id, invoice_number=f'INV-{i}', billing_date=now - timedelta(days=i), amount=1000, status='paid'))

    db.session.commit()

    client = app_ctx.test_client()
    login_res = client.post('/api/auth/login', json={'email': 'admin_a@insta.edu', 'password': 'Secret123!'})
    assert login_res.status_code == 200
    body = login_res.get_json()
    access_token = body.get('token') or body.get('access_token')
    headers = {'Authorization': f'Bearer {access_token}'}
    return {
        'inst_a': inst_a, 'inst_b': inst_b,
        'admin_a': admin_a, 'stu_a': stu_a, 'stu_a2': stu_a2, 'stu_b': stu_b,
        'exp_b': exp_b, 'section': section, 'session': sess,
        'headers': headers, 'access_token': access_token,
    }


def test_normalize_mastery_pct_no_inflation():
    assert normalize_mastery_pct(1.0) == 1.0
    assert normalize_mastery_pct(0.5) == 50.0
    assert normalize_mastery_pct(0.0) == 0.0
    assert normalize_mastery_pct(1.0, is_fraction=True) == 100.0
    assert normalize_mastery_pct(74.5) == 74.5
    assert normalize_mastery_pct(120.0) == 100.0


def test_delta_vs_previous_zero():
    res = delta_vs_previous(50.0, 0.0, absolute=False)
    assert res['delta'] is None
    assert res['is_available'] is False
    abs_res = delta_vs_previous(50.0, 0.0, absolute=True)
    assert abs_res['delta'] == 50.0
    assert abs_res['is_available'] is True


def test_risk_band_percentages_denominator():
    summary = compute_cohort_risk_summary([
        {'risk': {'risk_band': 'high', 'risk_score': 70.0, 'primary_reason': 'Low grade'}},
        {'risk': {'risk_band': 'ok', 'risk_score': 20.0, 'primary_reason': 'On track'}},
        {'risk': {'risk_band': 'unknown', 'risk_score': None, 'primary_reason': 'No data'}},
    ])
    assert summary['at_risk_pct'] == 50.0
    assert summary['band_percentages']['high'] == 50.0
    assert summary['band_percentages']['ok'] == 50.0


def test_attempt_replay_blocks_cross_tenant(app_ctx, seed):
    client = app_ctx.test_client()
    # Direct function check
    res = get_attempt_replay(seed['stu_a'].id, seed['exp_b'].id, institution_id=seed['inst_a'].id)
    assert res.get('error') == 'Experiment not found'
    assert res['total_versions'] == 0
    assert res['total_attempts'] == 0
    assert res['versions'] == []

    # HTTP route check
    resp = client.get(
        f"/api/analytics/attempt-replay/{seed['stu_a'].id}/{seed['exp_b'].id}",
        headers=seed['headers'],
    )
    assert resp.status_code == 404
    data = resp.get_json()
    assert data.get('total_versions', 0) == 0


def test_analytics_http_cache_invalidates_on_tenant_write(app_ctx, seed):
    # Temporarily disable TESTING flag so freshness cache engages
    app_ctx.config['TESTING'] = False
    try:
        client = app_ctx.test_client()
        url = '/api/institution/analytics/benchmark?type=section'
        r1 = client.get(url, headers=seed['headers'])
        assert r1.status_code == 200
        assert r1.headers.get('X-Analytics-Cache', '').startswith('stored-')

        r2 = client.get(url, headers=seed['headers'])
        assert r2.status_code == 200
        assert r2.headers.get('X-Analytics-Cache', '').startswith('hit-')

        # Tenant write bumps version for inst_a immediately
        freshness.bump(seed['inst_a'].id)

        r3 = client.get(url, headers=seed['headers'])
        assert r3.status_code == 200
        assert r3.headers.get('X-Analytics-Cache', '').startswith('stored-')
    finally:
        app_ctx.config['TESTING'] = True


def test_ai_usage_summary_matches_filtered_logs(app_ctx, seed):
    client = app_ctx.test_client()
    resp = client.get('/api/institution/ai-usage?feature=hint&days=7', headers=seed['headers'])
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['total'] == 2
    assert len(data['logs']) == 2
    assert data['summary']['total_requests'] == 2
    assert data['summary']['successful_requests'] == 1
    assert data['summary']['failed_requests'] == 1
    assert data['summary']['calls'] == 1
    assert data['summary']['tokens'] == 100
    assert 'chat' not in data['summary']['by_feature']


def test_pagination_endpoints_and_no_synthetic_roll(app_ctx, seed):
    client = app_ctx.test_client()
    h = seed['headers']

    # Announcements
    r_ann = client.get('/api/institution/announcements?page=1&per_page=2', headers=h)
    assert r_ann.status_code == 200
    d_ann = r_ann.get_json()
    assert len(d_ann['announcements']) == 2
    assert d_ann['total'] == 5
    assert d_ann['pagination'] == {'page': 1, 'per_page': 2, 'total': 5, 'total_pages': 3}

    # Invoices
    r_inv = client.get('/api/institution/billing/invoices?page=2&per_page=2', headers=h)
    assert r_inv.status_code == 200
    d_inv = r_inv.get_json()
    assert len(d_inv['invoices']) == 2
    assert d_inv['total'] == 4
    assert d_inv['pagination'] == {'page': 2, 'per_page': 2, 'total': 4, 'total_pages': 2}

    # Section students
    r_sec = client.get(f"/api/institution/sections/{seed['section'].id}/students?page=1&per_page=1", headers=h)
    assert r_sec.status_code == 200
    d_sec = r_sec.get_json()
    assert len(d_sec['students']) == 1
    assert d_sec['total'] == 2
    assert d_sec['count'] == 2
    assert d_sec['pagination'] == {'page': 1, 'per_page': 1, 'total': 2, 'total_pages': 2}

    # Session students + no synthetic NDU2024 roll number
    r_sess = client.get(f"/api/institution/sessions/{seed['session'].id}/students?page=1&per_page=10", headers=h)
    assert r_sess.status_code == 200
    d_sess = r_sess.get_json()
    assert d_sess['total'] == 2
    assert d_sess['total_enrolled'] == 2
    assert d_sess['pagination'] == {'page': 1, 'per_page': 10, 'total': 2, 'total_pages': 1}
    rolls = {s['student_id']: s['roll_number'] for s in d_sess['students']}
    assert rolls[seed['stu_a'].id] is None
    assert rolls[seed['stu_a2'].id] == 'CS102'

    # AI quotas
    r_q = client.get('/api/institution/ai/quotas?page=1&per_page=1', headers=h)
    assert r_q.status_code == 200
    d_q = r_q.get_json()
    assert len(d_q['user_quotas']) == 1
    assert d_q['total'] == 2
    assert d_q['pagination'] == {'page': 1, 'per_page': 1, 'total': 2, 'total_pages': 2}
