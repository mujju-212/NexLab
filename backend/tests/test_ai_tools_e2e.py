import json
import uuid
from datetime import datetime, timedelta

import bcrypt
import pytest

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.ai_usage import AIUsageLog
from app.models.ai_governance import AIUserQuota, AIFeatureConfig
from app.models.academic import AuditLog
from app.ai.gate import guarded_ai_call, AIQuotaExceeded


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///:memory:')
    monkeypatch.setenv('JWT_SECRET_KEY', 'test-secret-ai-tools-e2e')
    app = create_app('testing')
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def _login(client, email: str, password: str) -> dict:
    resp = client.post('/api/auth/login', json={'email': email, 'password': password})
    assert resp.status_code == 200, resp.get_data(as_text=True)
    data = resp.get_json()
    token = data.get('token') or data.get('access_token')
    assert token
    return {'Authorization': f'Bearer {token}'}


def _seed_env():
    inst = Institution(
        id=str(uuid.uuid4()),
        name='AI Governance Academy',
        code='AIGA',
        plan='pro',
        is_active=True,
        onboarding_status='approved',
    )
    db.session.add(inst)
    db.session.flush()

    padmin = User(
        id=str(uuid.uuid4()),
        email='padmin@nexlab.test',
        full_name='Platform Admin',
        password_hash=_hash('Pass123!'),
        role='platform_admin',
        is_active=True,
    )
    iadmin = User(
        id=str(uuid.uuid4()),
        email='iadmin@aiga.edu',
        full_name='Inst Admin',
        password_hash=_hash('Pass123!'),
        role='institution_admin',
        institution_id=inst.id,
        is_active=True,
    )
    student = User(
        id=str(uuid.uuid4()),
        email='stu@aiga.edu',
        full_name='Asha Student',
        password_hash=_hash('Pass123!'),
        role='student',
        institution_id=inst.id,
        is_active=True,
    )
    instructor = User(
        id=str(uuid.uuid4()),
        email='prof@aiga.edu',
        full_name='Prof Vikram',
        password_hash=_hash('Pass123!'),
        role='instructor',
        institution_id=inst.id,
        is_active=True,
    )
    db.session.add_all([padmin, iadmin, student, instructor])
    db.session.flush()

    # Seed AI usage logs (success + failed + platform unscoped)
    now = datetime.utcnow()
    db.session.add_all([
        AIUsageLog(
            institution_id=inst.id,
            user_id=student.id,
            feature='code_hint',
            model='llama-3.3-70b-versatile',
            prompt_tokens=400,
            completion_tokens=600,
            total_tokens=1000,
            estimated_cost_usd=0.0012,
            latency_ms=320,
            success=True,
            created_at=now,
        ),
        AIUsageLog(
            institution_id=inst.id,
            user_id=instructor.id,
            feature='quiz_generate',
            model='llama-3.3-70b-versatile',
            prompt_tokens=1000,
            completion_tokens=1500,
            total_tokens=2500,
            estimated_cost_usd=0.0031,
            latency_ms=480,
            success=False,
            created_at=now,
        ),
        AIUsageLog(
            institution_id=None,
            user_id=padmin.id,
            feature='agent',
            model='llama-3.3-70b-versatile',
            prompt_tokens=200,
            completion_tokens=300,
            total_tokens=500,
            estimated_cost_usd=0.0006,
            latency_ms=210,
            success=True,
            created_at=now,
        ),
    ])

    # Seed quota over 100% for student to verify 'Blocked' status & gate enforcement
    db.session.add(AIUserQuota(
        institution_id=inst.id,
        user_id=student.id,
        monthly_token_quota=500,
        current_month_tokens=1000,
    ))

    # Seed AuditLogs with different severities & ages
    db.session.add_all([
        AuditLog(
            institution_id=inst.id,
            actor_id=padmin.id,
            action='suspend_institution',
            severity='high',
            module='Tenants',
            detail='Test high severity audit',
            created_at=now - timedelta(days=1),
        ),
        AuditLog(
            institution_id=inst.id,
            actor_id=iadmin.id,
            action='update_ai_governance',
            severity='low',
            module='AI Governance',
            detail='Test low severity audit',
            created_at=now - timedelta(days=15),
        ),
    ])
    db.session.commit()
    return inst, padmin, iadmin, student, instructor


def test_ai_gate_rate_limit_and_quota_enforcement(client):
    with client.application.app_context():
        inst, _, _, student, _ = _seed_env()
        # Rate limit config must not raise NameError for timedelta
        cfg = AIFeatureConfig(
            institution_id=inst.id,
            feature_id='code_hint',
            name='Code Hint Assistant',
            enabled=True,
            rate_limit_per_hour=10,
        )
        db.session.add(cfg)
        db.session.commit()

        # Student already exceeded 500 monthly_token_quota (used 1000) -> AIQuotaExceeded
        with pytest.raises(AIQuotaExceeded) as exc_info:
            guarded_ai_call(
                'code_hint',
                institution_id=inst.id,
                user_id=student.id,
                role='student',
                messages=[{'role': 'user', 'content': 'Give me a hint'}],
            )
        assert exc_info.value.quota == 500
        assert exc_info.value.used >= 1000


def test_institution_ai_usage_governance_and_features_e2e(client):
    with client.application.app_context():
        _seed_env()

    headers = _login(client, 'iadmin@aiga.edu', 'Pass123!')

    # 1. Governance toggle persists data_retention & reflects in overview
    res = client.patch('/api/institution/ai/governance', headers=headers, json={
        'data_retention': False,
        'content_safety_filter': True,
        'allow_students': True,
    })
    assert res.status_code == 200, res.get_data(as_text=True)

    ov = client.get('/api/institution/ai/overview?days=30', headers=headers)
    assert ov.status_code == 200
    ov_data = ov.get_json()
    assert ov_data['governance']['data_retention'] is False
    assert ov_data['governance']['content_safety_filter'] is True

    # 2. Features endpoint returns real 30-day usage_stats & toggle persists JSON text cleanly
    feats = client.get('/api/institution/ai/features', headers=headers)
    assert feats.status_code == 200
    feat_list = feats.get_json()['features']
    assert len(feat_list) > 0
    first_feat = feat_list[0]
    assert 'usage_stats' in first_feat
    assert 'calls_30d' in first_feat['usage_stats']

    tog = client.patch(f"/api/institution/ai/features/{first_feat['feature_id']}", headers=headers, json={
        'enabled': False,
    })
    assert tog.status_code == 200, tog.get_data(as_text=True)

    # 3. Users accepts singular role & uses real cost
    u_res = client.get('/api/institution/ai/users?role=student', headers=headers)
    assert u_res.status_code == 200
    u_data = u_res.get_json()
    assert any(u['email'] == 'stu@aiga.edu' for u in u_data['users'])

    # 4. Quotas marks >=100% user as Blocked
    q_res = client.get('/api/institution/ai/quotas', headers=headers)
    assert q_res.status_code == 200
    q_users = q_res.get_json()['user_quotas']
    stu_q = next(u for u in q_users if u['email'] == 'stu@aiga.edu')
    assert stu_q['status'] == 'Blocked'

    # 5. Logs supports role-aware user_id filter
    l_res = client.get('/api/institution/ai/logs?user_id=students', headers=headers)
    assert l_res.status_code == 200
    logs = l_res.get_json()['logs']
    assert len(logs) >= 1
    assert all(l['role'].lower() == 'student' for l in logs)


def test_institution_help_faq_and_tickets_e2e(client):
    with client.application.app_context():
        _seed_env()

    headers = _login(client, 'iadmin@aiga.edu', 'Pass123!')

    # Overview auto-seeds real DB FAQs & aligns category IDs
    ov = client.get('/api/institution/help/overview?category=users', headers=headers)
    assert ov.status_code == 200
    data = ov.get_json()
    assert len(data['faqs']) >= 1
    assert all(f['category'] == 'users' for f in data['faqs'])
    assert any(t['id'] == 'users' and t['article_count'] >= 1 for t in data['topics'])

    # Rating real seeded FAQ succeeds
    faq_id = data['faqs'][0]['id']
    r = client.post(f'/api/institution/help/faqs/{faq_id}/rate', headers=headers, json={'helpful': True})
    assert r.status_code == 200
    assert r.get_json()['helpful_count'] == 1

    # Assistant searches real seeded DB FAQs
    a = client.post('/api/institution/help/assistant', headers=headers, json={'message': 'How do I reset password?'})
    assert a.status_code == 200
    assert len(a.get_json()['matched_articles']) >= 1

    # Ticket validation rejects invalid priority & accepts valid ticket
    bad = client.post('/api/institution/help/tickets', headers=headers, json={
        'subject': 'Test', 'message': 'Body', 'priority': 'super_duper',
    })
    assert bad.status_code == 400

    ok = client.post('/api/institution/help/tickets', headers=headers, json={
        'subject': 'AI Quota Increase', 'message': 'Need higher pro limit', 'category': 'ai', 'priority': 'high',
    })
    assert ok.status_code == 201
    t_num = ok.get_json()['ticket']['ticket_number']
    assert f"TICK-{datetime.utcnow().year}-" in t_num


def test_platform_admin_ai_monitoring_and_security_e2e(client):
    with client.application.app_context():
        inst, _, _, _, _ = _seed_env()
        inst_id = inst.id

    headers = _login(client, 'padmin@nexlab.test', 'Pass123!')

    # 1. Enriched /api/admin/groq-usage
    gu = client.get('/api/admin/groq-usage', headers=headers)
    assert gu.status_code == 200
    usage = gu.get_json()['usage']
    inst_row = next(u for u in usage if u['institution_id'] == inst_id)
    assert inst_row['institution_name'] == 'AI Governance Academy'
    assert inst_row['plan'] == 'pro'
    assert inst_row['count'] == 1  # only success=True counted
    assert inst_row['tokens'] == 1000

    # 2. Institution detail uses AIUsageLog for groq_today
    det = client.get(f'/api/admin/institutions/{inst_id}', headers=headers)
    assert det.status_code == 200
    assert det.get_json()['stats']['groq_today'] == 1

    # 3. Cross-institution AI usage includes utilization, failure rate, latency, and platform_unscoped
    ci = client.get('/api/platform/analytics/ai-usage/cross-institution?days=30', headers=headers)
    assert ci.status_code == 200
    ci_data = ci.get_json()
    assert ci_data['platform_unscoped']['calls'] == 1
    assert ci_data['platform_unscoped']['tokens'] == 500
    row = next(r for r in ci_data['institutions'] if r['institution_id'] == inst_id)
    assert row['calls'] == 2
    assert row['failed_calls'] == 1
    assert row['failure_rate_pct'] == 50.0
    assert row['monthly_token_quota'] > 0
    assert row['avg_latency_ms'] > 0

    # 4. Audit logs severity filter + summary respects days
    al = client.get('/api/platform/audit-logs?days=30&severity=high', headers=headers)
    assert al.status_code == 200
    logs = al.get_json()['logs']
    assert len(logs) == 1
    assert logs[0]['severity'] == 'high'

    s7 = client.get('/api/platform/audit-logs/summary?days=7', headers=headers)
    assert s7.status_code == 200
    assert 'suspend_institution' in s7.get_json()['summary']
    assert 'update_ai_governance' not in s7.get_json()['summary']
