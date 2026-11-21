import uuid
import bcrypt
import pytest
from app import create_app
from app.extensions import db
from app.models.institution import Institution, PlatformConfig
from app.models.user import User
from app.models.billing import Invoice, PlanChangeRequest
from app.models.subject import EnvironmentProfile
from app.models.feedback import Notification
from app.models.academic import AuditLog


@pytest.fixture()
def client():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        PlatformConfig.seed_defaults()

        inst = Institution(
            id=str(uuid.uuid4()),
            name='Apex Engineering College',
            code='APEX-MGMT',
            email_domain='apex.edu',
            plan='free',
            billing_cycle='monthly',
            is_active=True,
        )
        db.session.add(inst)

        pw_hash = bcrypt.hashpw(b'TestPass123!', bcrypt.gensalt()).decode()
        inst_admin = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email='admin@apex.edu',
            password_hash=pw_hash,
            full_name='Apex Admin',
            role='institution_admin',
            is_active=True,
        )
        plat_admin = User(
            id=str(uuid.uuid4()),
            institution_id=None,
            email='super@nexlab.io',
            password_hash=pw_hash,
            full_name='Platform Super Admin',
            role='platform_admin',
            is_active=True,
        )
        # Active + inactive student to verify active-only counting
        s_active = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email='s1@apex.edu',
            password_hash=pw_hash,
            full_name='Active Student',
            role='student',
            is_active=True,
        )
        s_inactive = User(
            id=str(uuid.uuid4()),
            institution_id=inst.id,
            email='s2@apex.edu',
            password_hash=pw_hash,
            full_name='Inactive Student',
            role='student',
            is_active=False,
        )
        db.session.add_all([inst_admin, plat_admin, s_active, s_inactive])
        db.session.commit()

        c = app.test_client()

        def _login(email):
            r = c.post('/api/auth/login', json={'email': email, 'password': 'TestPass123!'})
            assert r.status_code == 200, r.get_json()
            d = r.get_json(); return d.get('access_token') or d.get('token')

        yield {
            'app': app,
            'client': c,
            'inst_id': inst.id,
            'inst_token': _login('admin@apex.edu'),
            'plat_token': _login('super@nexlab.io'),
        }

        db.session.remove()
        db.drop_all()


def _hdr(token):
    return {'Authorization': f'Bearer {token}'}


def test_billing_upgrade_request_approval_and_invoice_e2e(client):
    c = client['client']
    inst_h = _hdr(client['inst_token'])
    plat_h = _hdr(client['plat_token'])
    iid = client['inst_id']

    # 1. Overview works cleanly (active students == 1, unified 4-tier catalog)
    r = c.get('/api/institution/billing/overview', headers=inst_h)
    assert r.status_code == 200, r.get_json()
    ov = r.get_json()
    assert ov['plan']['id'] == 'free'
    assert ov['usage']['students']['used'] == 1
    assert ov['usage']['students']['limit'] == 100
    assert [p['key'] for p in ov['plans_catalog']] == ['free', 'starter', 'pro', 'enterprise']

    # 2. Institution admin CANNOT self-escalate to Pro without Platform Admin approval
    r = c.patch('/api/institution/billing/plan', headers=inst_h, json={
        'plan': 'pro', 'billing_cycle': 'yearly', 'notes': 'Need 500 seats for Fall semester',
    })
    assert r.status_code == 202, r.get_json()
    body = r.get_json()
    assert body['status'] == 'pending_approval'
    req_id = body['request']['id']

    # Duplicate pending request blocked with 409
    r_dup = c.patch('/api/institution/billing/plan', headers=inst_h, json={'plan': 'starter'})
    assert r_dup.status_code == 409

    # Institution is STILL on free until approved
    r = c.get('/api/institution/billing/overview', headers=inst_h)
    assert r.get_json()['plan']['id'] == 'free'
    assert len(r.get_json()['pending_requests']) == 1

    # 3. Platform Admin sees pending request on dashboard & requests queue
    r_dash = c.get('/api/admin/dashboard', headers=plat_h)
    assert r_dash.status_code == 200
    assert r_dash.get_json()['pending_approvals']['plan_requests'] == 1

    r_reqs = c.get('/api/platform/billing/requests?status=pending', headers=plat_h)
    assert r_reqs.status_code == 200
    assert len(r_reqs.get_json()['requests']) == 1
    assert r_reqs.get_json()['requests'][0]['id'] == req_id

    # 4. Platform Admin approves request AND creates an invoice
    r_app = c.post(f'/api/platform/billing/requests/{req_id}/approve', headers=plat_h, json={
        'review_note': 'PO #9942 verified',
        'create_invoice': True,
        'amount': 47988,
        'invoice_status': 'paid',
    })
    assert r_app.status_code == 200, r_app.get_json()
    inv = r_app.get_json()['invoice']
    assert inv is not None
    assert inv['status'] == 'paid'
    assert inv['amount'] == 47988

    # 5. Institution overview reflects Pro plan, yearly cycle, real plan_history (no log.details crash!), and invoice
    r = c.get('/api/institution/billing/overview', headers=inst_h)
    assert r.status_code == 200, r.get_json()
    ov2 = r.get_json()
    assert ov2['plan']['id'] == 'pro'
    assert ov2['plan']['billing_cycle'] == 'yearly'
    assert ov2['usage']['students']['limit'] == 500
    assert len(ov2['recent_invoices']) == 1
    assert len(ov2['plan_history']) >= 1

    # 6. Platform Admin can also create & update a manual invoice
    r_inv = c.post(f'/api/platform/institutions/{iid}/invoices', headers=plat_h, json={
        'amount': 1999, 'status': 'pending', 'plan': 'Add-on AI Pack', 'notes': 'Extra quota',
    })
    assert r_inv.status_code == 201, r_inv.get_json()
    inv2_id = r_inv.get_json()['invoice']['id']

    r_inv_upd = c.patch(f'/api/platform/invoices/{inv2_id}', headers=plat_h, json={'status': 'paid'})
    assert r_inv_upd.status_code == 200
    assert r_inv_upd.get_json()['invoice']['status'] == 'paid'

    # 7. Institution lists all invoices & downloads printable HTML + JSON invoice
    r_list = c.get('/api/institution/billing/invoices', headers=inst_h)
    assert r_list.status_code == 200
    assert r_list.get_json()['total'] == 2

    r_html = c.get(f'/api/institution/billing/invoices/{inv["id"]}/download', headers=inst_h)
    assert r_html.status_code == 200
    assert 'text/html' in r_html.content_type
    assert 'Apex Engineering College' in r_html.get_data(as_text=True)

    r_json = c.get(f'/api/institution/billing/invoices/{inv["id"]}/download?format=json', headers=inst_h)
    assert r_json.status_code == 200
    assert r_json.get_json()['invoice_number'] == inv['invoice_number']


def test_notifications_audit_environments_and_settings_e2e(client):
    c = client['client']
    inst_h = _hdr(client['inst_token'])
    plat_h = _hdr(client['plat_token'])

    # 1. Notifications: test push + filter/search/pagination + delete
    r_t = c.post('/api/institution/notifications/test', headers=inst_h, json={'channel': 'in_app'})
    assert r_t.status_code == 200

    r_n = c.get('/api/notifications?filter=unread&q=temporary&page=1&per_page=10', headers=inst_h)
    assert r_n.status_code == 200
    nd = r_n.get_json()
    assert nd['total'] >= 1
    nid = nd['notifications'][0]['id']

    r_del = c.delete(f'/api/notifications/{nid}', headers=inst_h)
    assert r_del.status_code == 200

    # 2. Audit Log: stats have no fake fallback IP or fake insights; export defaults to 30 days & utf-8
    r_stats = c.get('/api/institution/audit-log/stats?days=30', headers=inst_h)
    assert r_stats.status_code == 200, r_stats.get_json()
    st = r_stats.get_json()
    assert st['kpis']['total_events'] >= 1
    assert '192.168.1.24' not in str(st)

    r_exp = c.get('/api/institution/audit-log/export', headers=inst_h)
    assert r_exp.status_code == 200
    assert 'charset=utf-8' in r_exp.content_type

    # 3. Environments: request -> platform dashboard pending count -> approve with review_note
    r_env = c.post('/api/institution/environments', headers=inst_h, json={
        'name': 'ml-pytorch',
        'display_name': 'ML PyTorch Lab',
        'docker_image': 'python:3.11-slim',
        'pip_packages': ['numpy', 'pandas'],
        'apt_packages': [],
    })
    assert r_env.status_code == 201, r_env.get_json()
    env_id = r_env.get_json()['profile']['id']

    r_dash = c.get('/api/admin/dashboard', headers=plat_h)
    assert r_dash.status_code == 200
    assert r_dash.get_json()['pending_approvals']['environments'] == 1

    r_pend = c.get('/api/admin/environments/pending?status=pending', headers=plat_h)
    assert r_pend.status_code == 200
    assert len(r_pend.get_json()['environments']) == 1
    assert r_pend.get_json()['environments'][0]['institution_name'] == 'Apex Engineering College'

    r_app = c.post(f'/api/admin/environments/{env_id}/approve', headers=plat_h, json={
        'review_note': 'Approved for Fall ML lab track',
    })
    assert r_app.status_code == 200
    assert r_app.get_json()['profile']['review_note'] == 'Approved for Fall ML lab track'
    assert r_app.get_json()['profile']['decided_at'] is not None

    # 4. Institution Settings validation & persistence
    r_bad = c.patch('/api/institution/settings', headers=inst_h, json={'website': 'ftp://bad.site'})
    assert r_bad.status_code == 400

    r_ok = c.patch('/api/institution/settings', headers=inst_h, json={
        'website': 'https://apex.edu',
        'phone': '+91 9876543210',
        'email_domain': '@APEX.EDU',
        'institution_type': 'University',
    })
    assert r_ok.status_code == 200, r_ok.get_json()
    assert r_ok.get_json()['institution']['email_domain'] == 'apex.edu'
