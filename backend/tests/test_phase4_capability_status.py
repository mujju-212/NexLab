"""Phase 4 Adversarial Tests: Execution Capability Status RBAC & No Internal Leakage."""
import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.extensions import db
from app.models.institution import Institution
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


def test_execution_capability_status_rbac_and_minimal_payload(app_ctx):
    inst = Institution(name='Cap Inst', code='CAP1', plan='pro', subscription_status='active', is_active=True)
    db.session.add(inst)
    db.session.flush()

    student = _seed_user('stu@cap.edu', 'Student One', 'student', inst.id)
    instructor = _seed_user('ins@cap.edu', 'Instructor One', 'instructor', inst.id)
    inst_admin = _seed_user('ia@cap.edu', 'Inst Admin', 'institution_admin', inst.id)
    plat_admin = _seed_user('pa@nexlab.io', 'Platform Admin', 'platform_admin', None)
    db.session.commit()

    client = app_ctx.test_client()

    # Unauthenticated -> 401
    assert client.get('/api/execution/capability-status').status_code == 401

    # Student -> 403
    assert client.get('/api/execution/capability-status', headers=_auth_header(student)).status_code == 403

    # Instructor -> 200 with minimal safe payload (no Docker daemon/internal container diagnostics)
    r_ins = client.get('/api/execution/capability-status', headers=_auth_header(instructor))
    assert r_ins.status_code == 200
    body = r_ins.get_json()
    assert set(body.keys()) == {'enabled', 'ready', 'status'}
    assert isinstance(body['enabled'], bool)
    assert isinstance(body['ready'], bool)
    assert body['status'] in ('available', 'unavailable')

    # Institution Admin -> 200
    r_ia = client.get('/api/execution/capability-status', headers=_auth_header(inst_admin))
    assert r_ia.status_code == 200

    # Platform Admin -> 200
    r_pa = client.get('/api/execution/capability-status', headers=_auth_header(plat_admin))
    assert r_pa.status_code == 200

    # Verify /api/execution/engine-health remains strictly platform_admin-only
    assert client.get('/api/execution/engine-health', headers=_auth_header(instructor)).status_code == 403
    assert client.get('/api/execution/engine-health', headers=_auth_header(inst_admin)).status_code == 403
    assert client.get('/api/execution/engine-health', headers=_auth_header(plat_admin)).status_code == 200
