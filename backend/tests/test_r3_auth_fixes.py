"""Regression tests for Round 3 Auth, Session, RBAC, Impersonation & Tenant RLS fixes."""
import inspect
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import bcrypt
import pytest
from flask import g
from flask_jwt_extended import create_access_token
from itsdangerous import URLSafeTimedSerializer

from app import db
from app.auth import routes as auth_routes
from app.auth import utils as auth_utils
from app.models.otp import EmailOTP
from app.models.user import User


def _hash_pw(password: str = 'ValidPass123!') -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def _make_user(
    db_session,
    *,
    email: str,
    password: str = 'ValidPass123!',
    role: str = 'student',
    full_name: str = 'Test User',
    institution_id: str | None = None,
    is_active: bool = True,
    status: str = 'active',
    must_change_password: bool = False,
) -> User:
    user = User(
        email=email,
        password_hash=_hash_pw(password),
        role=role,
        full_name=full_name,
        institution_id=institution_id,
        is_active=is_active,
        status=status,
        must_change_password=must_change_password,
    )
    db_session.add(user)
    db_session.commit()
    return user


def _auth_headers(app, user: User, extra_claims: dict | None = None) -> dict:
    claims = {'role': user.role, 'institution_id': user.institution_id}
    if extra_claims:
        claims.update(extra_claims)
    with app.app_context():
        token = create_access_token(identity=user.id, additional_claims=claims)
    return {'Authorization': f'Bearer {token}'}


# ---------------------------------------------------------------------------
# [Medium 1] login & reset_password keep user mutations + commit inside rls_bypass_context
# ---------------------------------------------------------------------------

def test_login_and_reset_password_commit_inside_rls_bypass():
    login_src = inspect.getsource(auth_routes.login)
    assert 'with rls_bypass_context(db.session):' in login_src
    assert 'user.last_login = datetime.utcnow()' in login_src
    last_login_idx = login_src.index('user.last_login = datetime.utcnow()')
    bypass_idx = login_src.rindex('with rls_bypass_context(db.session):', 0, last_login_idx)
    commit_idx = login_src.index('db.session.commit()', last_login_idx)
    assert bypass_idx < last_login_idx < commit_idx

    reset_src = inspect.getsource(auth_routes.reset_password)
    assert 'with rls_bypass_context(db.session):' in reset_src
    r_bypass_idx = reset_src.index('with rls_bypass_context(db.session):')
    r_pw_idx = reset_src.index('user.password_hash =')
    r_logout_idx = reset_src.index('user.force_logout_at =')
    r_commit_idx = reset_src.index('db.session.commit()', r_bypass_idx)
    assert r_bypass_idx < r_pw_idx < r_logout_idx < r_commit_idx


def test_reset_password_updates_user_and_marks_otp_verified(app, client, db_session):
    user = _make_user(db_session, email='r3_reset@example.com', must_change_password=True)
    otp = EmailOTP(
        email=user.email,
        purpose='password_reset',
        code_hash=EmailOTP.hash_code('123456'),
        expires_at=datetime.utcnow() + timedelta(minutes=10),
    )
    db_session.add(otp)
    db_session.commit()

    bypass_active = {'depth': 0}
    commit_depths = []
    real_bypass = auth_routes.rls_bypass_context
    real_commit = db.session.commit

    @contextmanager
    def tracking_bypass(session):
        bypass_active['depth'] += 1
        try:
            with real_bypass(session):
                yield
        finally:
            bypass_active['depth'] -= 1

    def tracking_commit():
        commit_depths.append(bypass_active['depth'])
        return real_commit()

    with patch.object(auth_routes, 'rls_bypass_context', tracking_bypass), \
            patch.object(db.session, 'commit', tracking_commit):
        resp = client.post('/api/auth/reset-password', json={
            'email': user.email,
            'otp': '123456',
            'new_password': 'NewStrongPassword9!',
        })

    assert resp.status_code == 200
    assert any(d > 0 for d in commit_depths)
    db_session.refresh(user)
    db_session.refresh(otp)
    assert user.must_change_password is False
    assert user.force_logout_at is not None
    assert otp.verified is True


# ---------------------------------------------------------------------------
# [Medium 2] No 5s process-local _FORCE_LOGOUT_CACHE + imp write block
# ---------------------------------------------------------------------------

def test_force_logout_check_reads_db_directly_without_ttl_cache(app, db_session):
    user = _make_user(db_session, email='r3_revoked@example.com')
    import time as _time
    issued_at = int(_time.time()) - 10

    with app.test_request_context('/'):
        assert auth_utils._is_force_logged_out({'sub': user.id, 'iat': issued_at}) is False

    # Mutate DB directly WITHOUT calling invalidate_force_logout_cache
    user.force_logout_at = datetime.utcnow()
    db_session.commit()

    # Simulate a fresh HTTP request (clear per-request g memo since pytest fixture holds outer app_context)
    with app.app_context():
        if hasattr(g, '_auth_revoked_memo'):
            delattr(g, '_auth_revoked_memo')
        with app.test_request_context('/'):
            assert auth_utils._is_force_logged_out({'sub': user.id, 'iat': issued_at}) is True

    # Compatibility helper remains callable
    auth_utils.invalidate_force_logout_cache(user.id)


def test_validate_manual_token_user_blocks_impersonated_writes(app, db_session):
    from app.models.governance import ImpersonationSession
    admin = _make_user(db_session, email='r3_imp_admin@example.com', role='platform_admin')
    user = _make_user(db_session, email='r3_imp_target@example.com')
    imp_sess = ImpersonationSession(
        admin_id=admin.id,
        target_id=user.id,
        reason='Audit test',
    )
    db_session.add(imp_sess)
    db_session.commit()
    with app.app_context():
        token = create_access_token(
            identity=user.id,
            additional_claims={'role': user.role, 'imp': {'sid': imp_sess.id, 'by': admin.id}},
        )

    with app.test_request_context('/api/some/mutation', method='POST'):
        resolved, err = auth_utils.validate_manual_token_user(token)
        assert resolved is None
        assert err is not None
        resp, status = err
        assert status == 403
        assert resp.get_json().get('code') == 'IMPERSONATING'

    with app.test_request_context('/api/some/read', method='GET'):
        resolved, err = auth_utils.validate_manual_token_user(token)
        assert err is None
        assert resolved.id == user.id


# ---------------------------------------------------------------------------
# [Medium 3] Pending-email verification flow on update_profile + /verify-email-change
# ---------------------------------------------------------------------------

def test_update_profile_defers_email_change_until_verified(app, client, db_session):
    user = _make_user(db_session, email='r3_old@example.com', full_name='Old Name')
    other = _make_user(db_session, email='r3_taken@example.com')
    headers = _auth_headers(app, user)

    sent = {}

    def fake_send_otp(to_email, code, purpose):
        sent['to_email'] = to_email
        sent['code'] = code
        sent['purpose'] = purpose
        return True, None

    with patch.object(auth_routes, 'send_otp_email', fake_send_otp):
        resp = client.patch('/api/auth/profile', headers=headers, json={
            'full_name': 'Updated Name',
            'email': 'r3_new@example.com',
            'current_password': 'ValidPass123!',
        })

    assert resp.status_code == 200
    body = resp.get_json()
    assert body['email_verification_required'] is True
    assert body['pending_email'] == 'r3_new@example.com'
    assert sent.get('to_email') == 'r3_new@example.com'
    assert sent.get('purpose') == 'email_change'
    token = sent['code']

    # Email must NOT be overwritten yet, while non-email fields apply immediately
    db_session.refresh(user)
    assert user.email == 'r3_old@example.com'
    assert user.full_name == 'Updated Name'

    # Wrong user cannot consume token
    other_headers = _auth_headers(app, other)
    resp_wrong = client.post('/api/auth/verify-email-change', headers=other_headers, json={'token': token})
    assert resp_wrong.status_code == 403

    # Tampered token rejected
    resp_bad = client.post('/api/auth/verify-email-change', headers=headers, json={'token': token + 'x'})
    assert resp_bad.status_code == 400

    # Valid token completes email change and sets force_logout_at
    resp_ok = client.post('/api/auth/verify-email-change', headers=headers, json={'token': token})
    assert resp_ok.status_code == 200
    db_session.refresh(user)
    assert user.email == 'r3_new@example.com'
    assert user.force_logout_at is not None

    # Replay fails because old_email no longer matches
    fresh_headers = _auth_headers(app, user)
    resp_replay = client.post('/api/auth/verify-email-change', headers=fresh_headers, json={'token': token})
    assert resp_replay.status_code == 400

    # Duplicate email token rejected with 409
    with app.app_context():
        s = URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='email-change-verify')
        dup_token = s.dumps({'uid': user.id, 'old_email': user.email, 'new_email': other.email, 'nonce': 'n1'})
    resp_dup = client.post('/api/auth/verify-email-change', headers=fresh_headers, json={'token': dup_token})
    assert resp_dup.status_code == 409


# ---------------------------------------------------------------------------
# [Medium 4] serve_local_upload & serve_lab_record use DB institution_id + must_change_password
# ---------------------------------------------------------------------------

def test_file_serving_enforces_must_change_password_and_db_institution_id(app, client, db_session):
    from app.models.institution import Institution
    inst = Institution(name='R3 File Inst', code='R3FILE01')
    db_session.add(inst)
    db_session.commit()
    user = _make_user(
        db_session,
        email='r3_files@example.com',
        must_change_password=True,
        institution_id=inst.id,
    )
    headers = _auth_headers(app, user)
    stale_headers = _auth_headers(app, user, extra_claims={'institution_id': 'inst-stale'})

    for path in ('/api/uploads/some/file.txt', '/lab_records/some_record.txt'):
        resp_stale = client.get(path, headers=stale_headers)
        assert resp_stale.status_code == 401
        resp = client.get(path, headers=headers)
        assert resp.status_code == 403
        assert resp.get_json().get('code') == 'PASSWORD_CHANGE_REQUIRED'


# ---------------------------------------------------------------------------
# [Low 1] impersonate rejects inactive/suspended targets & locks admin row
# ---------------------------------------------------------------------------

def test_impersonate_rejects_inactive_and_suspended_targets(app, client, db_session):
    admin = _make_user(db_session, email='r3_admin@example.com', role='platform_admin')
    inactive = _make_user(db_session, email='r3_inactive@example.com', is_active=False)
    suspended = _make_user(db_session, email='r3_suspended@example.com', status='suspended')
    headers = _auth_headers(app, admin)

    resp_inactive = client.post(f'/api/admin/users/{inactive.id}/impersonate', headers=headers, json={})
    assert resp_inactive.status_code in (400, 403)

    resp_suspended = client.post(f'/api/admin/users/{suspended.id}/impersonate', headers=headers, json={})
    assert resp_suspended.status_code in (400, 403)


def test_impersonate_locks_admin_row_with_for_update():
    from app.admin import governance
    src = inspect.getsource(governance.impersonate)
    assert 'with_for_update()' in src


# ---------------------------------------------------------------------------
# [Low 2] Frontend removes legacy localStorage / JS-readable access_token fallbacks
# ---------------------------------------------------------------------------

def test_frontend_no_legacy_token_cookie_or_localstorage_fallback():
    repo_root = Path(__file__).resolve().parents[2]
    banner_src = (repo_root / 'frontend/components/shared/ImpersonationBanner.tsx').read_text(encoding='utf-8')
    guard_src = (repo_root / 'frontend/components/layout/PortalAuthGuard.tsx').read_text(encoding='utf-8')

    for text in (banner_src, guard_src):
        assert 'imp_admin_backup' not in text
        assert 'localStorage' not in text
        assert "Cookies.get('access_token')" not in text
        assert "Cookies.set('access_token'" not in text
        assert "Cookies.remove('access_token'" not in text
