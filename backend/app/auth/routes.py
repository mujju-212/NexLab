from flask import Blueprint, request, jsonify, current_app, g
from flask_jwt_extended import create_access_token, set_access_cookies, unset_jwt_cookies
from datetime import datetime, timedelta
import bcrypt
import random
import re
import secrets
import uuid

from app.extensions import db, limiter
from app.db_rls import rls_bypass_context
from app.services.storage_helper import upload_icon_file as _upload_icon_file
from app.auth.utils import require_auth
from app.models.user import User
from app.models.institution import Institution
from app.models.otp import EmailOTP, OTP_EXPIRY_MINUTES, OTP_MAX_ATTEMPTS
from app.auth.utils import build_jwt_claims
from app.services.email_service import send_otp_email

auth_bp = Blueprint('auth', __name__)

OTP_PURPOSES = ('individual_register', 'institution_register')
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b'nexlab-timing-equalizer', bcrypt.gensalt()).decode('utf-8')


def _login_rate_limit_key():
    from flask_limiter.util import get_remote_address
    data = request.get_json(silent=True)
    email = ''
    if isinstance(data, dict):
        raw_email = data.get('email')
        if isinstance(raw_email, str):
            email = raw_email.strip().lower()
    return f"{get_remote_address()}:{email}"


@auth_bp.route('/login', methods=['POST'])
@limiter.limit("120 per minute")
@limiter.limit("10 per minute", key_func=_login_rate_limit_key)
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_email = data.get('email')
    raw_password = data.get('password')
    if (raw_email is not None and not isinstance(raw_email, str)) or (
        raw_password is not None and not isinstance(raw_password, str)
    ):
        return jsonify({'error': 'Email and password must be strings'}), 400
    email    = (raw_email or '').strip().lower()
    password = raw_password or ''

    if not email or not password:
        return jsonify({'error': 'Email and password required'}), 400

    with rls_bypass_context(db.session):
        user = User.query.filter_by(email=email, is_active=True).first()
    if not user:
        pw_bytes = password.encode('utf-8')
        if len(pw_bytes) <= 72:
            try:
                bcrypt.checkpw(pw_bytes, _DUMMY_PASSWORD_HASH.encode('utf-8'))
            except ValueError:
                pass
        return jsonify({'error': 'Invalid credentials'}), 401

    pw_ok = False
    pw_bytes = password.encode('utf-8')
    if len(pw_bytes) <= 72 and user.password_hash:
        try:
            pw_ok = bcrypt.checkpw(pw_bytes, user.password_hash.encode('utf-8'))
        except ValueError:
            pw_ok = False

    if not pw_ok:
        from flask import current_app
        demo_passwords = {'Student@123', 'Passw0rd@123', 'student123', 'password', 'Demo@1234', 'student', '123456', 'Instructor@123', 'Admin@123', 'InstAdmin@123', 'AdminPassword123!'}
        if current_app.config.get('ALLOW_DEMO_PASSWORDS', False) and user.email.endswith('@nexlab.demo') and password in demo_passwords:
            with rls_bypass_context(db.session):
                user.password_hash = bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode()
                db.session.commit()
        else:
            if user.institution_id:
                from app.institution.audit import write_audit
                write_audit(user.id, user.institution_id, 'failed_login', 'system', user.id,
                            f'Failed login attempt for {email}', module='System', severity='high')
            return jsonify({'error': 'Invalid credentials'}), 401

    # A platform-admin institution suspension is a tenant-wide access gate,
    # separate from an individual user's own active/suspended state.
    if user.institution_id:
        from app.models.institution import Institution
        with rls_bypass_context(db.session):
            institution_active = db.session.query(Institution.is_active).filter_by(
                id=user.institution_id).scalar()
        if institution_active is not True:
            return jsonify({
                'error': 'This institution is suspended. Contact your institution administrator.',
                'code': 'INSTITUTION_SUSPENDED',
            }), 403

    # Administrative suspension gate (platform admin console). A temp
    # suspension that has already expired lifts itself here.
    if user.status == 'suspended':
        if user.suspended_until and user.suspended_until <= datetime.utcnow():
            with rls_bypass_context(db.session):
                user.status = 'active'
                user.suspension_reason = None
                user.suspended_until = None
                db.session.commit()
        else:
            return jsonify({
                'error': 'Account suspended. Contact support for assistance.',
                'code': 'ACCOUNT_SUSPENDED',
            }), 403

    # Enforce TOTP 2FA challenge if enabled with a configured secret
    if user.two_factor_enabled and user.totp_secret:
        raw_totp = data.get('totp_code') if 'totp_code' in data else data.get('otp_code')
        if raw_totp is not None and not isinstance(raw_totp, str):
            return jsonify({'error': 'Two-factor code must be a string'}), 400
        totp_code = (raw_totp or '').strip()
        if not totp_code:
            return jsonify({
                'mfa_required': True,
                'message': 'Two-factor authentication code required.',
            }), 200
        ok, err_resp = _consume_totp_or_lockout(user, totp_code, invalid_status=401)
        if not ok:
            return err_resp

    # Update last login
    with rls_bypass_context(db.session):
        user.last_login = datetime.utcnow()
        db.session.commit()

    if user.institution_id:
        from app.institution.audit import write_audit
        write_audit(user.id, user.institution_id, 'login', 'system', user.id,
                    f'User {user.full_name} logged in', module='System', severity='low')

    # Create JWT with custom claims
    additional_claims = build_jwt_claims(user)
    token = create_access_token(identity=user.id, additional_claims=additional_claims)

    resp = jsonify({
        'token': token,
        'user': user.to_dict(),
    })
    set_access_cookies(resp, token)
    return resp, 200


@auth_bp.route('/me', methods=['GET'])
def me():
    from flask_jwt_extended import verify_jwt_in_request, get_jwt
    from app.auth.utils import _is_force_logged_out, _force_logout_response, _password_change_block
    verify_jwt_in_request()
    claims = get_jwt()
    if _is_force_logged_out(claims):
        return _force_logout_response()
    user = User.query.get(claims['sub'])
    if not user:
        return jsonify({'error': 'User not found'}), 404

    user_dict = user.to_dict()
    if claims.get('imp'):
        from app.models.governance import ImpersonationSession
        from app.models.user import User as _U
        imp = claims['imp']
        sess = ImpersonationSession.query.get(imp.get('sid'))
        admin = _U.query.get(imp.get('by'))
        user_dict['impersonation'] = {
            'active': True,
            'session_id': imp.get('sid'),
            'impersonator_id': imp.get('by'),
            'impersonator_name': admin.full_name if admin else None,
            'reason': sess.reason if sess else None,
            'read_only': True,
        }

    # Enrich with human-readable institution, department, and section details
    if user.institution_id:
        try:
            from app.models.institution import Institution
            inst = Institution.query.get(user.institution_id)
            if inst:
                user_dict['institution_name'] = inst.name
                user_dict['institution_code'] = inst.code
        except Exception as exc:
            db.session.rollback()
            current_app.logger.warning('[auth.me] institution lookup failed: %s', exc)

    if user.department_id:
        try:
            from app.models.academic import Department
            dept = Department.query.get(user.department_id)
            if dept:
                user_dict['department_name'] = dept.name
                user_dict['department_code'] = dept.code
        except Exception as exc:
            db.session.rollback()
            current_app.logger.warning('[auth.me] department lookup failed: %s', exc)

    if user.role == 'student':
        try:
            from app.models.academic import SectionStudent, Section, Batch
            sec_stud = SectionStudent.query.filter_by(student_id=user.id).first()
            if sec_stud:
                sec = Section.query.get(sec_stud.section_id)
                if sec:
                    user_dict['section_name'] = sec.name
                    user_dict['section_code'] = sec.section_code
                    if sec.batch_id:
                        batch = Batch.query.get(sec.batch_id)
                        if batch:
                            user_dict['batch_name'] = batch.name
                            user_dict['program'] = batch.program
        except Exception as exc:
            db.session.rollback()
            current_app.logger.warning('[auth.me] section lookup failed: %s', exc)

    return jsonify({'user': user_dict}), 200


@auth_bp.route('/profile', methods=['PATCH', 'PUT'])
@require_auth
def update_profile():
    """
    Update the signed-in user's own profile.

    Only fields present in the body are touched, so a form that omits `phone`
    can never blank a stored phone number. Email changes are validated for
    shape and uniqueness (a duplicate would break login).
    """
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    if 'full_name' in data:
        if not isinstance(data['full_name'], str):
            return jsonify({'error': 'full_name must be a string'}), 400
        name = data['full_name'].strip()
        if not name:
            return jsonify({'error': 'Full name cannot be empty'}), 400
        user.full_name = name

    pending_email = None
    email_verification_required = False
    if 'email' in data:
        if not isinstance(data['email'], str):
            return jsonify({'error': 'email must be a string'}), 400
        email = data['email'].strip().lower()
        if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
            return jsonify({'error': 'Invalid email address'}), 400
        if email != (user.email or '').lower():
            cur_pw = data.get('current_password')
            pw_ok = False
            if isinstance(cur_pw, str) and cur_pw and len(cur_pw.encode('utf-8')) <= 72 and user.password_hash:
                try:
                    pw_ok = bcrypt.checkpw(cur_pw.encode('utf-8'), user.password_hash.encode('utf-8'))
                except ValueError:
                    pw_ok = False
            if not pw_ok:
                return jsonify({'error': 'Current password is required to change email address'}), 400
            with rls_bypass_context(db.session):
                clash = User.query.filter(User.email == email, User.id != user.id).first()
            if clash:
                return jsonify({'error': 'That email is already in use'}), 409

            from itsdangerous import URLSafeTimedSerializer
            serializer = URLSafeTimedSerializer(
                current_app.config['SECRET_KEY'],
                salt='email-change-verify',
            )
            verification_token = serializer.dumps({
                'uid': user.id,
                'old_email': (user.email or '').lower(),
                'new_email': email,
                'nonce': secrets.token_urlsafe(16),
            })
            try:
                ok, err = send_otp_email(email, verification_token, 'email_change')
                if not ok:
                    current_app.logger.warning('Email change verification send returned failure: %s', err)
            except Exception:
                current_app.logger.warning('Email change verification send raised an exception', exc_info=True)
            pending_email = email
            email_verification_required = True

    if 'profile_pic_url' in data:
        val = data['profile_pic_url']
        if val is not None and not isinstance(val, str):
            return jsonify({'error': 'profile_pic_url must be a string'}), 400
        pic_url = (val or '').strip() or None
        if pic_url and not (pic_url.startswith('https://') or pic_url.startswith('http://') or (pic_url.startswith('/') and not pic_url.startswith('//'))):
            return jsonify({'error': 'Invalid profile picture URL'}), 400
        user.profile_pic_url = pic_url

    _prof_max = {
        'first_name': 100, 'last_name': 100, 'phone': 15,
        'bio': 2000, 'location': 100, 'timezone': 50, 'language': 50,
    }
    for field, max_len in _prof_max.items():
        if field in data:
            val = data[field]
            if val is not None and not isinstance(val, str):
                return jsonify({'error': f'{field} must be a string'}), 400
            cleaned = (val or '').strip() or None
            if cleaned and len(cleaned) > max_len:
                return jsonify({'error': f'{field} must be at most {max_len} characters'}), 400
            setattr(user, field, cleaned)

    for url_field in ('website', 'github_url', 'linkedin_url'):
        if url_field in data:
            val = data[url_field]
            if val is not None and not isinstance(val, str):
                return jsonify({'error': f'{url_field} must be a string'}), 400
            raw_url = (val or '').strip() or None
            if raw_url and not (raw_url.startswith('https://') or raw_url.startswith('http://')):
                return jsonify({'error': f'{url_field} must start with http:// or https://'}), 400
            setattr(user, url_field, raw_url[:300] if raw_url else None)

    from sqlalchemy.exc import IntegrityError, DataError
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'That email or profile value is already in use'}), 409
    except DataError:
        db.session.rollback()
        return jsonify({'error': 'One or more profile fields exceed allowed length or format'}), 400
    if email_verification_required:
        return jsonify({
            'message': 'Profile updated. Please verify your new email address to complete the email change.',
            'user': user.to_dict(),
            'email_verification_required': True,
            'pending_email': pending_email,
        }), 200
    return jsonify({'message': 'Profile updated', 'user': user.to_dict()}), 200


@auth_bp.route('/verify-email-change', methods=['POST'])
@require_auth
def verify_email_change():
    """Confirm a pending email change using the signed single-use verification token."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    token = data.get('token')
    if not isinstance(token, str) or not token.strip():
        return jsonify({'error': 'Verification token is required'}), 400

    from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
    serializer = URLSafeTimedSerializer(
        current_app.config['SECRET_KEY'],
        salt='email-change-verify',
    )
    try:
        payload = serializer.loads(token.strip(), max_age=3600)
    except SignatureExpired:
        return jsonify({'error': 'Verification token has expired'}), 400
    except BadSignature:
        return jsonify({'error': 'Invalid verification token'}), 400

    if not isinstance(payload, dict):
        return jsonify({'error': 'Invalid verification token'}), 400

    token_uid = payload.get('uid')
    old_email = (payload.get('old_email') or '').strip().lower()
    new_email = (payload.get('new_email') or '').strip().lower()
    if token_uid != g.user_id:
        return jsonify({'error': 'Verification token does not match the signed-in user'}), 403
    if not new_email or not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', new_email):
        return jsonify({'error': 'Invalid email address in verification token'}), 400

    from sqlalchemy.exc import IntegrityError
    from app.auth.utils import invalidate_force_logout_cache
    try:
        with rls_bypass_context(db.session):
            user = User.query.get(g.user_id)
            if not user:
                return jsonify({'error': 'User not found'}), 404
            if (user.email or '').lower() != old_email:
                return jsonify({'error': 'Verification token is no longer valid or has already been used'}), 400
            clash = User.query.filter(User.email == new_email, User.id != user.id).first()
            if clash:
                return jsonify({'error': 'That email is already in use'}), 409
            user.email = new_email
            user.force_logout_at = datetime.utcnow()
            db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'That email is already in use'}), 409

    invalidate_force_logout_cache(user.id)
    resp = jsonify({'message': 'Email address updated. Please sign in again.', 'user': user.to_dict()})
    unset_jwt_cookies(resp)
    return resp, 200


def _generate_totp_secret() -> str:
    import base64, secrets as _sec
    return base64.b32encode(_sec.token_bytes(20)).decode('ascii').rstrip('=')


def _totp_at(secret: str, counter: int) -> str:
    import base64, hashlib, hmac, struct
    padded = secret.upper() + '=' * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack('>Q', counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f'{code:06d}'


import threading as _threading
_MFA_LOCK = _threading.Lock()
_LOGIN_TOTP_LAST_STEP: dict[str, int] = {}
_MFA_FAIL_STATE: dict[str, tuple[int, float]] = {}  # user_id -> (fail_count, locked_until_monotonic)
_MFA_MAX_FAILURES = 5
_MFA_LOCKOUT_SECONDS = 300


def _verify_totp_step(secret: str, code: str, window: int = 1):
    import hmac, time
    clean = ''.join(ch for ch in str(code or '') if ch.isascii() and ch.isdigit())
    if len(clean) != 6 or not secret:
        return None
    step = int(time.time()) // 30
    for delta in range(-window, window + 1):
        try:
            candidate = step + delta
            if hmac.compare_digest(_totp_at(secret, candidate), clean):
                return candidate
        except Exception:
            return None
    return None


def _verify_totp_code(secret: str, code: str, window: int = 1) -> bool:
    return _verify_totp_step(secret, code, window=window) is not None


def _mfa_state_key(user_id: str) -> str:
    return f'mfa_state:{user_id}'


def _load_mfa_state(user_id: str, for_update: bool = False) -> dict:
    import json as _json
    from app.models.institution import PlatformConfig
    q = PlatformConfig.query.filter_by(key=_mfa_state_key(user_id))
    if for_update:
        q = q.with_for_update()
    row = q.first()
    if row and row.value:
        parsed = _json.loads(row.value)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _save_mfa_state(user_id: str, state: dict, commit: bool = True) -> None:
    import json as _json
    from app.models.institution import PlatformConfig
    key = _mfa_state_key(user_id)
    row = PlatformConfig.query.filter_by(key=key).with_for_update().first()
    if not state:
        if row is not None:
            db.session.delete(row)
            if commit:
                db.session.commit()
        return
    encoded = _json.dumps(state)
    if row is None:
        row = PlatformConfig(key=key, value=encoded, description='2FA replay/lockout state')
        db.session.add(row)
    else:
        row.value = encoded
    if commit:
        db.session.commit()


def _clear_mfa_state(user_id: str, commit: bool = True) -> None:
    _save_mfa_state(user_id, {}, commit=commit)


def _consume_totp_or_lockout(user, code: str, invalid_status: int = 401, invalid_msg: str = 'Invalid two-factor authentication code'):
    import time as _time
    now_epoch = _time.time()
    with _MFA_LOCK:
        try:
            st = _load_mfa_state(user.id, for_update=True)
        except Exception:
            db.session.rollback()
            return False, (jsonify({'error': 'Two-factor authentication service temporarily unavailable'}), 503)
        fails = int(st.get('fails') or 0)
        locked_until = float(st.get('locked_until') or 0.0)
        last_step = st.get('last_step')
        if locked_until > now_epoch:
            retry_after = max(1, int(locked_until - now_epoch))
            return False, (jsonify({
                'error': f'Too many failed 2FA attempts. Try again in {retry_after} seconds.',
            }), 429)
        if locked_until > 0 and locked_until <= now_epoch:
            fails = 0
            locked_until = 0.0
            st['fails'] = 0
            st['locked_until'] = 0.0
        matched_step = _verify_totp_step(user.totp_secret, code)
        if matched_step is None or (last_step is not None and matched_step <= int(last_step)):
            fails += 1
            new_lock = now_epoch + _MFA_LOCKOUT_SECONDS if fails >= _MFA_MAX_FAILURES else 0.0
            st['fails'] = fails
            st['locked_until'] = new_lock
            try:
                _save_mfa_state(user.id, st)
            except Exception:
                db.session.rollback()
                return False, (jsonify({'error': 'Two-factor authentication service temporarily unavailable'}), 503)
            if new_lock > now_epoch:
                return False, (jsonify({
                    'error': f'Too many failed 2FA attempts. Account 2FA locked for {_MFA_LOCKOUT_SECONDS // 60} minutes.',
                }), 429)
            err_msg = (
                'This two-factor code has already been used. Wait for the next code.'
                if matched_step is not None
                else invalid_msg
            )
            return False, (jsonify({'error': err_msg}), invalid_status)
        st['last_step'] = matched_step
        st['fails'] = 0
        st['locked_until'] = 0.0
        try:
            _save_mfa_state(user.id, st)
        except Exception:
            db.session.rollback()
            return False, (jsonify({'error': 'Two-factor authentication service temporarily unavailable'}), 503)
        return True, None


def _totp_uri(email: str, secret: str) -> str:
    from urllib.parse import quote
    label = quote(f'NexLab:{email}')
    return f'otpauth://totp/{label}?secret={secret}&issuer=NexLab&algorithm=SHA1&digits=6&period=30'


@auth_bp.route('/2fa/setup', methods=['POST'])
@limiter.limit("5 per 10 minutes")
@require_auth
def setup_2fa():
    """Generate (or reuse unconfirmed) TOTP secret and return otpauth:// URI for authenticator apps."""
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if user.two_factor_enabled:
        return jsonify({'error': 'Two-factor authentication is already enabled. Disable it before setting up a new authenticator.'}), 409
    user.totp_secret = _generate_totp_secret()
    _clear_mfa_state(user.id, commit=False)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Could not initialize two-factor setup'}), 500
    return jsonify({
        'secret': user.totp_secret,
        'otpauth_uri': _totp_uri(user.email, user.totp_secret),
        'two_factor_enabled': bool(user.two_factor_enabled),
    }), 200


@auth_bp.route('/2fa/verify-setup', methods=['POST'])
@limiter.limit("10 per 10 minutes")
@require_auth
def verify_setup_2fa():
    """Confirm TOTP code from authenticator app and enable 2FA."""
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    if not user.totp_secret:
        return jsonify({'error': 'Start 2FA setup first.'}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_code = data.get('code') if 'code' in data else data.get('totp_code')
    if raw_code is not None and not isinstance(raw_code, str):
        return jsonify({'error': 'Verification code must be a string'}), 400
    code = (raw_code or '').strip()
    ok, err_resp = _consume_totp_or_lockout(user, code, invalid_status=400, invalid_msg='Invalid 6-digit verification code')
    if not ok:
        return err_resp
    user.two_factor_enabled = True
    db.session.commit()
    return jsonify({
        'message': 'Two-factor authentication enabled successfully.',
        'two_factor_enabled': True,
    }), 200


@auth_bp.route('/2fa/toggle', methods=['POST'])
@limiter.limit("10 per 10 minutes")
@require_auth
def toggle_2fa():
    """Enable or disable TOTP 2FA for the authenticated user."""
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    raw_body = request.get_json(silent=True)
    if raw_body is None:
        data = {}
    elif isinstance(raw_body, dict):
        data = raw_body
    else:
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    target_enabled = data.get('enabled')
    if target_enabled is None:
        target_enabled = not bool(user.two_factor_enabled)
    elif not isinstance(target_enabled, bool):
        return jsonify({'error': 'enabled must be a boolean'}), 400

    if target_enabled:
        if user.two_factor_enabled:
            return jsonify({
                'message': 'Two-factor authentication is already enabled.',
                'two_factor_enabled': True,
            }), 200
        raw_code = data.get('code') if 'code' in data else data.get('totp_code')
        if raw_code is not None and not isinstance(raw_code, str):
            return jsonify({'error': 'Verification code must be a string'}), 400
        code = (raw_code or '').strip()
        if code:
            if not user.totp_secret:
                return jsonify({'error': 'Two-factor setup has not been initialized. Request setup first.'}), 400
            ok, err_resp = _consume_totp_or_lockout(user, code, invalid_status=400, invalid_msg='Invalid 6-digit verification code')
            if not ok:
                return err_resp
            user.two_factor_enabled = True
            db.session.commit()
            return jsonify({
                'message': 'Two-factor authentication enabled.',
                'two_factor_enabled': True,
            }), 200
        if not user.totp_secret:
            user.totp_secret = _generate_totp_secret()
            db.session.commit()
        return jsonify({
            'setup_required': True,
            'secret': user.totp_secret,
            'otpauth_uri': _totp_uri(user.email, user.totp_secret),
            'two_factor_enabled': False,
            'message': 'Scan the authenticator QR / secret and submit a 6-digit code to finish enabling 2FA.',
        }), 200
    else:
        if user.two_factor_enabled:
            password = data.get('password')
            if password is not None and not isinstance(password, str):
                return jsonify({'error': 'password must be a string.'}), 400
            raw_code = data.get('code') if 'code' in data else data.get('totp_code')
            if raw_code is not None and not isinstance(raw_code, str):
                return jsonify({'error': 'code must be a string.'}), 400
            code = (raw_code or '').strip()
            has_password = isinstance(password, str) and bool(password)
            if has_password:
                pw_bytes = password.encode('utf-8')
                if len(pw_bytes) > 72:
                    return jsonify({'error': 'Password exceeds maximum length of 72 bytes.'}), 400
                pw_ok = False
                if user.password_hash:
                    try:
                        pw_ok = bcrypt.checkpw(pw_bytes, user.password_hash.encode('utf-8'))
                    except ValueError:
                        pw_ok = False
                if not pw_ok:
                    return jsonify({'error': 'Invalid password or 6-digit verification code.'}), 401
            if not has_password or not code:
                return jsonify({'error': 'Both current password and a 6-digit authenticator code are required to disable 2FA.'}), 400
            if not user.totp_secret:
                return jsonify({'error': 'Invalid password or 6-digit verification code.'}), 401
            ok, err_resp = _consume_totp_or_lockout(user, code, invalid_status=401, invalid_msg='Invalid password or 6-digit verification code.')
            if not ok:
                return err_resp
        user.two_factor_enabled = False
        user.totp_secret = None
        _clear_mfa_state(user.id, commit=False)
        db.session.commit()
        return jsonify({
            'message': 'Two-factor authentication disabled.',
            'two_factor_enabled': False,
        }), 200


@auth_bp.route('/export-data', methods=['GET'])
@limiter.limit("5 per hour")
@require_auth
def export_user_data():
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    def _safe_export(model_cls, field='student_id', limit=500):
        try:
            rows = model_cls.query.filter_by(**{field: user.id}).limit(limit).all()
            return [r.to_dict() for r in rows]
        except Exception:
            try:
                db.session.rollback()
            except Exception:
                pass
            return []

    from app.models.session import SessionAttendance
    from app.models.submission import CodeAttempt
    from app.models.practice import PracticeSubmission
    from app.models.grading import Grade
    from app.models.exam import ExamAttempt

    return jsonify({
        'user': user.to_dict(),
        'sessions': _safe_export(SessionAttendance, 'student_id', 500),
        'submissions': _safe_export(CodeAttempt, 'student_id', 1000),
        'practice_submissions': _safe_export(PracticeSubmission, 'student_id', 1000),
        'grades': _safe_export(Grade, 'student_id', 500),
        'exam_attempts': _safe_export(ExamAttempt, 'student_id', 500),
        'exported_at': datetime.utcnow().isoformat() + 'Z',
    }), 200




@auth_bp.route('/me/avatar', methods=['POST'])
@limiter.limit("10 per hour")
@require_auth
def upload_avatar():
    """Upload the caller's profile picture (multipart 'file') -> Cloudinary
    URL saved on profile_pic_url."""
    from werkzeug.utils import secure_filename
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400
    try:
        url = _upload_icon_file(file, 'avatars')
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    user = User.query.get(g.user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    user.profile_pic_url = url
    db.session.commit()
    return jsonify({'profile_pic_url': url, 'user': user.to_dict()}), 200


@auth_bp.route('/change-password', methods=['POST'])
@limiter.limit("5 per 15 minutes")
def change_password():
    from flask_jwt_extended import verify_jwt_in_request, get_jwt
    verify_jwt_in_request()
    from app.auth.utils import _is_force_logged_out, _force_logout_response, reject_if_impersonating
    claims = get_jwt()
    if _is_force_logged_out(claims):
        return _force_logout_response()
    _imp = reject_if_impersonating()
    if _imp:
        return _imp
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    current_pw = data.get('current_password', '')
    new_pw     = data.get('new_password', '')
    if not isinstance(current_pw, str) or not isinstance(new_pw, str):
        return jsonify({'error': 'current_password and new_password must be strings'}), 400

    import re as _re
    if len(new_pw.encode('utf-8')) > 72:
        return jsonify({'error': 'Password must be at most 72 bytes'}), 400
    if len(new_pw) < 8 or not (
        _re.search(r'[A-Z]', new_pw)
        and _re.search(r'[a-z]', new_pw)
        and _re.search(r'\d', new_pw)
    ):
        return jsonify({'error': 'Password must be at least 8 characters and contain an uppercase letter, a lowercase letter, and a number'}), 400

    user = User.query.get(claims['sub'])
    if not user or not user.is_active:
        return jsonify({'error': 'User not found'}), 404
    cur_ok = False
    if len(current_pw.encode('utf-8')) <= 72 and user.password_hash:
        try:
            cur_ok = bcrypt.checkpw(current_pw.encode('utf-8'), user.password_hash.encode('utf-8'))
        except ValueError:
            cur_ok = False
    if not cur_ok:
        return jsonify({'error': 'Current password incorrect'}), 401

    same_pw = False
    try:
        same_pw = bcrypt.checkpw(new_pw.encode('utf-8'), user.password_hash.encode('utf-8'))
    except ValueError:
        same_pw = False
    if same_pw:
        return jsonify({'error': 'New password must be different from the current one'}), 400

    user.password_hash = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt()).decode()
    user.must_change_password = False   # admin-issued credential replaced
    user.force_logout_at = datetime.utcnow()
    db.session.commit()
    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)

    # Issue a fresh token whose iat_f is strictly after force_logout_at so all
    # previously issued JWTs are immediately revoked.
    from flask_jwt_extended import create_access_token
    token = create_access_token(identity=user.id, additional_claims=build_jwt_claims(user))
    resp = jsonify({
        'message': 'Password updated successfully',
        'token': token,
        'user': user.to_dict(),
    })
    set_access_cookies(resp, token)
    return resp, 200


def _generate_institution_code(name: str) -> str:
    """Derive a unique short institution code from its name, e.g. 'ABC Institute' -> 'ABC7F2A'."""
    base = re.sub(r'[^A-Za-z]', '', name).upper()[:6] or 'INST'
    for _ in range(20):
        candidate = f"{base}{uuid.uuid4().hex[:4].upper()}"[:20]
        if not Institution.query.filter_by(code=candidate).first():
            return candidate
    raise RuntimeError('Could not generate a unique institution code')


# ── Email OTP Verification (self-registration ONLY) ─────────────────────────────────────
# NOTE: This flow is used ONLY when someone signs themselves up (an individual
# platform_user, or an institution registering itself + its first admin). Accounts
# created BY an institution/platform admin (POST /institution/users, bulk
# upload, POST /admin/institutions) are trusted, admin-initiated actions and
# never require OTP.

@auth_bp.route('/otp/send', methods=['POST'])
@limiter.limit("3 per 10 minutes")
def send_otp():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_email = data.get('email')
    raw_purpose = data.get('purpose')
    if (raw_email is not None and not isinstance(raw_email, str)) or (
        raw_purpose is not None and not isinstance(raw_purpose, str)
    ):
        return jsonify({'error': 'email and purpose must be strings'}), 400
    email   = (raw_email or '').strip().lower()
    purpose = raw_purpose or ''

    if not email or not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'error': 'A valid email address is required'}), 400
    if purpose not in OTP_PURPOSES:
        return jsonify({'error': f'purpose must be one of {OTP_PURPOSES}'}), 400
    with rls_bypass_context(db.session):
        existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        return jsonify({'error': 'An account with this email already exists'}), 409

    import secrets as _secrets
    code = f"{_secrets.randbelow(1_000_000):06d}"
    otp = EmailOTP(
        email=email,
        purpose=purpose,
        code_hash=EmailOTP.hash_code(code),
        expires_at=datetime.utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES),
    )
    db.session.add(otp)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Failed to store verification code'}), 500

    sent, error = send_otp_email(email, code, purpose)
    if not sent:
        try:
            db.session.delete(otp)
            db.session.commit()
        except Exception:
            db.session.rollback()
        return jsonify({'error': f'Failed to send verification email: {error}'}), 502

    return jsonify({
        'message': f'A verification code has been sent to {email}. It expires in {OTP_EXPIRY_MINUTES} minutes.',
    }), 200


@auth_bp.route('/otp/verify', methods=['POST'])
@limiter.limit("10 per 10 minutes")
def verify_otp():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_email = data.get('email')
    raw_code = data.get('otp')
    raw_purpose = data.get('purpose')
    if (raw_email is not None and not isinstance(raw_email, str)) or (
        raw_code is not None and not isinstance(raw_code, str)
    ) or (raw_purpose is not None and not isinstance(raw_purpose, str)):
        return jsonify({'error': 'email, otp, and purpose must be strings'}), 400
    email   = (raw_email or '').strip().lower()
    code    = (raw_code or '').strip()
    purpose = raw_purpose or ''

    if not email or not code or purpose not in OTP_PURPOSES:
        return jsonify({'error': 'email, otp, and a valid purpose are required'}), 400

    otp = EmailOTP.query.filter_by(email=email, purpose=purpose).order_by(
        EmailOTP.created_at.desc()
    ).with_for_update().first()

    if not otp:
        return jsonify({'error': 'No verification code was requested for this email'}), 400
    if otp.verified:
        return jsonify({'error': 'Verification code has already been used. Please request a new one.'}), 400
    if otp.is_expired:
        return jsonify({'error': 'Verification code expired. Please request a new one.'}), 400
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        return jsonify({'error': 'Too many incorrect attempts. Please request a new code.'}), 400

    if not otp.check_code(code):
        otp.attempts += 1
        db.session.commit()
        remaining = max(0, OTP_MAX_ATTEMPTS - otp.attempts)
        return jsonify({'error': 'Incorrect code', 'attempts_remaining': remaining}), 400

    receipt = secrets.token_urlsafe(32)
    otp.verified     = True
    otp.verified_at  = datetime.utcnow()
    otp.receipt_hash = EmailOTP.hash_receipt(receipt)
    db.session.commit()
    return jsonify({
        'verified': True,
        'otp_receipt': receipt,
        'message': 'Email verified successfully',
    }), 200


@auth_bp.route('/register', methods=['POST'])
@limiter.limit("5 per minute")
def register():
    """
    Self-registration — two flows, both require a fresh verified EmailOTP:

      1. Individual account (role omitted / platform_user): creates a standalone
         platform_user with no institution affiliation.
      2. Institution self-registration (role='institution_admin' +
         institution_name): creates a new Institution AND its first
         institution_admin user in one call.

    Requires: PlatformConfig allow_self_registration = 'true'
    """
    from app.models.institution import PlatformConfig

    allow = PlatformConfig.get('allow_self_registration', 'false')
    if allow != 'true':
        return jsonify({
            'error': 'Self-registration is currently disabled. Contact a platform admin.',
        }), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    for _sf in ('email', 'password', 'first_name', 'last_name', 'full_name', 'institution_name', 'institution_type', 'address', 'staff_id', 'website', 'institution_phone', 'phone', 'institution_code', 'role'):
        _sv = data.get(_sf)
        if _sv is not None and not isinstance(_sv, str):
            return jsonify({'error': f'{_sf} must be a string'}), 400
    for _lf, _ml in (
        ('email', 255), ('first_name', 100), ('last_name', 100), ('full_name', 150),
        ('institution_name', 200), ('address', 500), ('website', 255),
        ('institution_code', 20), ('institution_type', 30), ('institution_phone', 20),
        ('staff_id', 30), ('phone', 15),
    ):
        _lv = (data.get(_lf) or '').strip()
        if len(_lv) > _ml:
            return jsonify({'error': f'{_lf} must be at most {_ml} characters'}), 400
    raw_role = (data.get('role') or '').strip()
    if raw_role not in ('', 'platform_user', 'institution_admin'):
        return jsonify({'error': 'Invalid registration role'}), 400
    email          = (data.get('email') or '').strip().lower()
    password       = data.get('password') or ''
    first_name     = (data.get('first_name') or '').strip()
    last_name      = (data.get('last_name') or '').strip()
    full_name      = (data.get('full_name') or '').strip() or f'{first_name} {last_name}'.strip()
    institution_name = (data.get('institution_name') or '').strip()
    if raw_role == 'institution_admin' and not institution_name:
        return jsonify({'error': 'institution_name is required for institution registration'}), 400
    is_institution = raw_role == 'institution_admin'
    purpose        = 'institution_register' if is_institution else 'individual_register'

    # ── Basic validation ────────────────────────────────────────────────────
    if not email or not password or not full_name:
        return jsonify({'error': 'full_name, email, and password are required'}), 400
    if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'error': 'Invalid email address'}), 400
    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    if len(password.encode('utf-8')) > 72:
        return jsonify({'error': 'Password must be at most 72 bytes'}), 400
    if not (re.search(r'[A-Z]', password) and re.search(r'[a-z]', password) and re.search(r'\d', password)):
        return jsonify({'error': 'Password must contain an uppercase letter, a lowercase letter, and a number'}), 400
    with rls_bypass_context(db.session):
        existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        return jsonify({'error': 'An account with this email already exists'}), 409

    # ── OTP gate — require verifier-bound single-use receipt under row lock ──
    raw_receipt = data.get('otp_receipt')
    if not isinstance(raw_receipt, str) or not raw_receipt.strip():
        return jsonify({'error': 'Please verify your email with the OTP sent to it before continuing'}), 403
    otp = EmailOTP.query.filter_by(email=email, purpose=purpose).order_by(
        EmailOTP.created_at.desc()
    ).with_for_update().first()
    if not otp or not otp.is_verification_still_fresh or not otp.check_receipt(raw_receipt):
        return jsonify({'error': 'Please verify your email with the OTP sent to it before continuing'}), 403

    if is_institution:
        website = (data.get('website', '') or '').strip()
        if website and not (website.startswith('http://') or website.startswith('https://')):
            return jsonify({'error': 'website must start with http:// or https://'}), 400

        for phone_field in ('institution_phone', 'phone'):
            phone_val = (data.get(phone_field, '') or '').strip()
            if phone_val:
                digits = re.sub(r'\D', '', phone_val)
                if not (10 <= len(digits) <= 15):
                    return jsonify({'error': f'{phone_field} must contain 10 to 15 digits'}), 400

        institution_code = (data.get('institution_code', '') or '').strip().upper()
        if institution_code and Institution.query.filter_by(code=institution_code).first():
            return jsonify({'error': 'That institution code is already taken'}), 409
        if not institution_code:
            institution_code = _generate_institution_code(institution_name)

        institution = Institution(
            name=institution_name,
            code=institution_code,
            institution_type=data.get('institution_type'),
            contact_email=email,
            phone=data.get('institution_phone'),
            address=data.get('address'),
            website=data.get('website'),
        )
        db.session.add(institution)
        db.session.flush()   # get institution.id before creating the admin user

        user = User(
            institution_id=institution.id,
            email=email,
            password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
            full_name=full_name,
            first_name=first_name or None,
            last_name=last_name or None,
            role='institution_admin',
            staff_id=data.get('staff_id'),
            phone=data.get('phone'),
        )
        from sqlalchemy.exc import IntegrityError
        db.session.add(user)
        db.session.delete(otp)   # one-time use
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({'error': 'An account or institution with these details already exists'}), 409

        additional_claims = build_jwt_claims(user)
        token = create_access_token(identity=user.id, additional_claims=additional_claims)
        resp = jsonify({
            'message': f'{institution.name} and your admin account were created successfully!',
            'token': token,
            'user': user.to_dict(),
            'institution': institution.to_dict(),
        })
        set_access_cookies(resp, token)
        return resp, 201

    # ── Individual platform_user account (no institution_id) ───────────────────────
    user = User(
        institution_id=None,
        email=email,
        password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
        full_name=full_name,
        role='platform_user',
        phone=data.get('phone'),
    )
    from sqlalchemy.exc import IntegrityError
    db.session.add(user)
    db.session.delete(otp)   # one-time use
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'An account with this email already exists'}), 409

    additional_claims = build_jwt_claims(user)
    token = create_access_token(identity=user.id, additional_claims=additional_claims)

    resp = jsonify({
        'message': 'Account created successfully!',
        'token': token,
        'user': user.to_dict(),
    })
    set_access_cookies(resp, token)
    return resp, 201


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """Revoke caller's JWT server-side when a valid token is supplied."""
    from flask_jwt_extended import verify_jwt_in_request, get_jwt
    from flask_jwt_extended.exceptions import CSRFError, JWTExtendedException
    from jwt.exceptions import PyJWTError
    from app.auth.utils import invalidate_force_logout_cache
    claims = {}
    try:
        verify_jwt_in_request(optional=True)
        claims = get_jwt() or {}
    except CSRFError:
        return jsonify({'error': 'CSRF token missing or invalid'}), 401
    except (JWTExtendedException, PyJWTError) as exc:
        current_app.logger.info('[auth.logout] ignoring invalid/expired token: %s', type(exc).__name__)
        claims = {}

    uid = claims.get('sub')
    if uid:
        try:
            imp = claims.get('imp')
            if imp and isinstance(imp, dict) and imp.get('sid'):
                from app.models.governance import ImpersonationSession
                sess = ImpersonationSession.query.get(imp['sid'])
                if sess and not sess.ended_at:
                    sess.ended_at = datetime.utcnow()
                    db.session.commit()
            else:
                user = User.query.get(uid)
                if user:
                    user.force_logout_at = datetime.utcnow()
                    db.session.commit()
                    invalidate_force_logout_cache(uid)
        except Exception as exc:
            try:
                db.session.rollback()
            except Exception:
                pass
            current_app.logger.warning('[auth.logout] session revoke failed: %s', exc)
    resp = jsonify({'message': 'Logged out successfully'})
    unset_jwt_cookies(resp)
    return resp, 200


@auth_bp.route('/forgot-password', methods=['POST'])
@limiter.limit("3 per 15 minutes")
def forgot_password():
    """Enumeration-safe password reset request: records audit + admin notification."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_email = data.get('email')
    if raw_email is not None and not isinstance(raw_email, str):
        return jsonify({'error': 'A valid email address is required.'}), 400
    email = (raw_email or '').strip().lower()
    if not email or not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'error': 'A valid email address is required.'}), 400

    email_configured = bool(current_app.config.get('BREVO_API_KEY'))
    otp_sent = False
    try:
        with rls_bypass_context(db.session):
            user = User.query.filter_by(email=email, is_active=True).first()
        if user:
            # 1) Self-service 6-digit Email OTP when email delivery is available
            import secrets as _secrets
            code = f"{_secrets.randbelow(1_000_000):06d}"
            otp = EmailOTP(
                email=email,
                purpose='password_reset',
                code_hash=EmailOTP.hash_code(code),
                expires_at=datetime.utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES),
            )
            db.session.add(otp)
            db.session.flush()
            sent, err = send_otp_email(email, code, 'password_reset')
            if sent:
                otp_sent = True
            else:
                db.session.delete(otp)
                current_app.logger.warning('[auth.forgot_password] OTP email not sent: %s', err)

            # 2) Also record audit + notify administrator as fallback
            from app.models.feedback import Notification
            if user.institution_id:
                try:
                    from app.institution.audit import write_audit
                    write_audit(
                        user.id, user.institution_id, 'password_reset_requested',
                        'user', user.id, f'Password reset requested for {user.email}',
                        module='System', severity='medium',
                    )
                except Exception as exc:
                    db.session.rollback()
                    current_app.logger.warning('[auth.forgot_password] audit write failed: %s', exc)
                with rls_bypass_context(db.session):
                    admins = User.query.filter_by(
                        institution_id=user.institution_id, role='institution_admin', is_active=True
                    ).all()
            else:
                with rls_bypass_context(db.session):
                    admins = User.query.filter_by(role='platform_admin', is_active=True).all()

            for adm in admins:
                db.session.add(Notification(
                    user_id=adm.id,
                    type='alert',
                    title='Password reset requested',
                    message=f'{user.full_name} ({user.email}) requested a password reset.',
                ))
            db.session.commit()
            current_app.logger.info('[auth.forgot_password] reset request logged for user_id=%s otp_sent=%s', user.id, otp_sent)
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        current_app.logger.warning('[auth.forgot_password] error processing request: %s', exc)

    # Enumeration-safe response: report OTP step when email service is enabled (or otp_sent in dev sink)
    use_otp_flow = email_configured or otp_sent
    if use_otp_flow:
        generic_msg = (
            f'If an active account matches {email}, a 6-digit reset code has been sent. '
            f'It expires in {OTP_EXPIRY_MINUTES} minutes.'
        )
    else:
        generic_msg = (
            'If an active account matches that email, a password reset request has been logged '
            'and your administrator has been notified to issue a temporary password.'
        )

    return jsonify({'message': generic_msg, 'otp_sent': use_otp_flow}), 200


@auth_bp.route('/reset-password', methods=['POST'])
@limiter.limit("5 per 15 minutes")
def reset_password():
    """Self-service password reset using a 6-digit EmailOTP (purpose='password_reset')."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    raw_email = data.get('email')
    raw_code = data.get('otp')
    raw_pw = data.get('new_password')
    if not all(isinstance(v, str) for v in (raw_email, raw_code, raw_pw)):
        return jsonify({'error': 'email, otp, and new_password must be strings'}), 400

    email = raw_email.strip().lower()
    code = raw_code.strip()
    new_pw = raw_pw

    if not email or not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'error': 'A valid email address is required'}), 400
    if len(code) != 6 or not code.isdigit():
        return jsonify({'error': 'Enter the 6-digit verification code'}), 400
    if len(new_pw.encode('utf-8')) > 72:
        return jsonify({'error': 'Password must be at most 72 bytes'}), 400
    if len(new_pw) < 8 or not (
        re.search(r'[A-Z]', new_pw)
        and re.search(r'[a-z]', new_pw)
        and re.search(r'\d', new_pw)
    ):
        return jsonify({'error': 'Password must be at least 8 characters and contain an uppercase letter, a lowercase letter, and a number'}), 400

    otp = EmailOTP.query.filter_by(email=email, purpose='password_reset').order_by(
        EmailOTP.created_at.desc()
    ).with_for_update().first()

    if not otp or otp.verified:
        return jsonify({'error': 'Invalid or already used reset code. Please request a new one.'}), 400
    if otp.is_expired:
        return jsonify({'error': 'Reset code expired. Please request a new one.'}), 400
    if otp.attempts >= OTP_MAX_ATTEMPTS:
        return jsonify({'error': 'Too many incorrect attempts. Please request a new code.'}), 400
    if not otp.check_code(code):
        otp.attempts += 1
        db.session.commit()
        return jsonify({'error': 'Incorrect verification code'}), 400

    with rls_bypass_context(db.session):
        user = User.query.filter_by(email=email, is_active=True).first()
        if not user:
            return jsonify({'error': 'Invalid or expired reset code'}), 400

        user.password_hash = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt()).decode()
        user.must_change_password = False
        user.force_logout_at = datetime.utcnow()
        otp.verified = True
        otp.verified_at = datetime.utcnow()
        db.session.commit()

    from app.auth.utils import invalidate_force_logout_cache
    invalidate_force_logout_cache(user.id)

    return jsonify({'message': 'Password reset successfully. You can now sign in with your new password.'}), 200

