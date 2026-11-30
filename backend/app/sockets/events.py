"""
Socket.io event handlers for live session real-time communication.
All events here — zero ML logic. Pure routing and relay.
"""
from flask import g, current_app, request
from flask_socketio import join_room, leave_room, emit
from flask_jwt_extended import decode_token

from app.extensions import socketio, db
from app.models.session import SessionAttendance, LabSession
from app.models.submission import CodeVersion
from datetime import datetime
import json
import logging

_log = logging.getLogger(__name__)

import time as _time
from app.sockets.state_store import state_store as _state_store
# Backward-compatible aliases to local fallback dicts for unit tests & diagnostics
_LATEST_SCREENSHOTS = _state_store._screenshots
_ACTIVE_SOCKETS = _state_store._active_sockets
_ACTIVE_SESSION_USER_SIDS = _state_store._session_user_sids
_LAST_HEARTBEAT = _state_store._last_heartbeat
_SOCKET_RATE_BUCKETS = _state_store._rate_buckets

# Max high-severity proctor events that receive inline base64 screenshot evidence per (session_id, student_id)
_MAX_SCREENSHOT_EVIDENCE_PER_SESSION = 3
_MAX_SCREENSHOT_BYTES = 512 * 1024


def _is_valid_image_data_url(frame) -> bool:
    """Validate data-URL prefix, base64 encoding, size limit, and real magic bytes for JPEG/PNG/WebP."""
    import base64
    if not isinstance(frame, str) or len(frame) > _MAX_SCREENSHOT_BYTES:
        return False
    allowed = (
        ('data:image/jpeg;base64,', 'jpeg'),
        ('data:image/png;base64,', 'png'),
        ('data:image/webp;base64,', 'webp'),
    )
    img_type = None
    b64_part = None
    for prefix, kind in allowed:
        if frame.startswith(prefix):
            img_type = kind
            b64_part = frame[len(prefix):]
            break
    if not img_type or not b64_part:
        return False
    try:
        raw = base64.b64decode(b64_part, validate=True)
    except Exception:
        return False
    if img_type == 'jpeg':
        return raw.startswith(b'\xff\xd8\xff')
    if img_type == 'png':
        return raw.startswith(b'\x89PNG\r\n\x1a\n')
    if img_type == 'webp':
        return len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP'
    return False


def _count_screenshot_evidence(session_id: str, student_id: str, institution_id: str | None = None) -> int:
    """Count high/critical ProctorEvent rows that actually contain an evidence_screenshot."""
    from app.models.proctor_event import ProctorEvent
    q = ProctorEvent.query.filter(
        ProctorEvent.session_id == session_id,
        ProctorEvent.student_id == student_id,
        ProctorEvent.severity.in_(['high', 'critical']),
        ProctorEvent.payload.isnot(None),
    )
    if institution_id:
        q = q.filter(ProctorEvent.institution_id == institution_id)
    rows = q.with_entities(ProctorEvent.payload).all()
    return sum(1 for (pl,) in rows if isinstance(pl, dict) and pl.get('evidence_screenshot'))


def _allow_socket_event(user_id: str, event_name: str, max_calls: int, window_sec: float) -> bool:
    return _state_store.allow_event(user_id, event_name, max_calls, window_sec)


def _get_live_socket_user():
    """Return fresh DB-verified socket user dict, or None if revoked/deactivated/suspended."""
    from flask import session as sock_session
    user = sock_session.get('user')
    if not user or not user.get('user_id'):
        return None
    try:
        from app.models.user import User
        from app.models.institution import Institution
        u = User.query.get(user['user_id'])
        if not u or not u.is_active or getattr(u, 'must_change_password', False):
            return None
        if getattr(u, 'status', None) == 'suspended':
            sup_until = getattr(u, 'suspended_until', None)
            if sup_until is None or sup_until > datetime.utcnow():
                return None
        conn_ts = user.get('connected_at')
        if conn_ts is not None and getattr(u, 'force_logout_at', None):
            if u.force_logout_at > datetime.utcfromtimestamp(float(conn_ts)):
                return None
        if u.institution_id:
            inst = Institution.query.get(u.institution_id)
            if not inst or not inst.is_active:
                return None
        user['role'] = u.role
        user['institution_id'] = u.institution_id
        user['full_name'] = u.full_name or user.get('full_name')
        sock_session['user'] = user
        return user
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets] _get_live_socket_user failed: %s', exc)
        return None


def _persist_proctor_event(institution_id: str, session_id: str, student_id: str,
                            event_type: str, payload: dict, severity: str) -> bool:
    """Write one ProctorEvent row. Returns True on commit success, False on rollback."""
    try:
        from app.models.proctor_event import ProctorEvent
        if not institution_id:
            if session_id:
                from app.models.session import LabSession
                sess = LabSession.query.get(session_id)
                if sess and sess.institution_id:
                    institution_id = sess.institution_id
            if not institution_id and student_id:
                from app.models.user import User
                u = User.query.get(student_id)
                if u and u.institution_id:
                    institution_id = u.institution_id

        if severity in ('high', 'critical') and not payload.get('evidence_screenshot'):
            cached_shot = _state_store.get_screenshot(session_id, student_id)
            if cached_shot and cached_shot.get('frame'):
                existing_with_evidence = _count_screenshot_evidence(
                    session_id, student_id, institution_id=institution_id
                )
                if existing_with_evidence < _MAX_SCREENSHOT_EVIDENCE_PER_SESSION:
                    payload['evidence_screenshot'] = cached_shot['frame']

        row = ProctorEvent(
            institution_id = institution_id,
            session_id     = session_id,
            student_id     = student_id,
            event_type     = event_type,
            payload        = payload,
            severity       = severity,
        )
        db.session.add(row)
        db.session.commit()
        return True
    except Exception as exc:
        _log.warning('[sockets] proctor_event persist failed: %s', exc)
        try:
            db.session.rollback()
        except Exception:
            pass
        return False


def _get_session_or_none(session_id, require_active=False):
    """
    Resolve a LabSession for socket handlers, enforcing tenancy (and optionally
    sess.status == 'active').
    """
    if not session_id:
        return None
    user = _get_live_socket_user() or {}
    try:
        sess = LabSession.query.get(session_id)
        if not sess:
            return None
        if require_active and sess.status != 'active':
            return None
        inst_id = user.get('institution_id')
        if not inst_id and user.get('user_id'):
            from app.models.user import User
            u = User.query.get(user['user_id'])
            if u:
                inst_id = u.institution_id
                user['institution_id'] = inst_id
        if user.get('role') != 'platform_admin':
            if not inst_id or not sess.institution_id or sess.institution_id != inst_id:
                return None
        return sess
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets] _get_session_or_none failed: %s', exc)
        return None



def _is_enrolled_student(sess, user_id) -> bool:
    if not sess or not user_id:
        return False
    try:
        from app.models.academic import SectionSubject, SectionStudent
        ss = SectionSubject.query.get(sess.section_subject_id)
        return bool(ss and SectionStudent.query.filter_by(
            section_id=ss.section_id, student_id=user_id
        ).first())
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets] _is_enrolled_student failed: %s', exc)
        return False


def _is_same_tenant_student(student_id, user) -> bool:
    """Verify target student belongs to the caller's institution (bypass for platform_admin)."""
    if not student_id or not user:
        return False
    if user.get('role') == 'platform_admin':
        return True
    inst_id = user.get('institution_id')
    if not inst_id:
        return False
    try:
        from app.models.user import User
        target = User.query.get(student_id)
        return bool(target and target.institution_id == inst_id)
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets] _is_same_tenant_student failed: %s', exc)
        return False


def _is_assigned_instructor(sess, user) -> bool:
    if not sess or not user:
        return False
    role = user.get('role')
    if role in ('platform_admin', 'institution_admin'):
        return True
    if role != 'instructor':
        return False
    uid = user.get('user_id')
    if not uid:
        return False
    if getattr(sess, 'instructor_id', None) == uid:
        return True
    try:
        from app.models.academic import SectionSubject
        ss = SectionSubject.query.get(sess.section_subject_id)
        return bool(ss and uid in (ss.instructor_id, ss.co_instructor_id))
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets] _is_assigned_instructor failed: %s', exc)
        return False


def _safe_float(val, default=0.0):
    import math
    if isinstance(val, bool):
        return default
    try:
        num = float(val)
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def _safe_int(val, default=0) -> int:
    if isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _cap_elapsed(raw) -> int:
    """
    Heartbeat elapsed_seconds sanity cap. A well-behaved client sends ~30s;
    anything above 90s is treated as clock skew / tampering and clamped so
    presence time can't be inflated by a modified client.
    """
    if isinstance(raw, bool):
        return 0
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return 0
    return max(0, min(val, 90))


def get_user_from_token(token):
    """Extract user claims from JWT token passed in Socket.io auth"""
    try:
        decoded = decode_token(token)
        if decoded.get('type', 'access') != 'access':
            return None
        if decoded.get('must_change_password'):
            return None
        # Block read-only impersonation tokens from connecting to stateful Socket.IO
        if decoded.get('imp'):
            return None
        # Honor admin force-logout: reject tokens issued before force_logout_at
        from app.auth.utils import _is_force_logged_out
        if _is_force_logged_out(decoded):
            return None
        from app.models.user import User
        from app.models.institution import Institution
        u = User.query.get(decoded['sub'])
        if not u or not u.is_active or getattr(u, 'must_change_password', False):
            return None
        if getattr(u, 'status', None) == 'suspended':
            sup_until = getattr(u, 'suspended_until', None)
            if sup_until is None or sup_until > datetime.utcnow():
                return None
        if u.institution_id:
            inst = Institution.query.get(u.institution_id)
            if not inst or not inst.is_active:
                return None
        return {
            'user_id': u.id,
            'institution_id': u.institution_id,
            'role': u.role,
            'full_name': u.full_name or decoded.get('full_name'),
            'connected_at': float(decoded.get('iat_f') or decoded.get('iat') or _time.time()),
        }
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass
        return None


# ── Connection Events ──────────────────────────────────────────────────────────

@socketio.on('connect')
def handle_connect(auth):
    if auth is not None and not isinstance(auth, dict):
        return False
    token = auth.get('token') if isinstance(auth, dict) else None
    from_cookie = False
    if not token:
        cookie_name = current_app.config.get('JWT_ACCESS_COOKIE_NAME', 'nexlab_access')
        token = request.cookies.get(cookie_name) or request.cookies.get('access_token')
        from_cookie = bool(token)
    if not token:
        return False   # reject connection

    if from_cookie:
        origin = (request.headers.get('Origin') or '').strip().rstrip('/')
        if origin:
            allowed_raw = current_app.config.get('CORS_ORIGINS') or []
            if isinstance(allowed_raw, str):
                allowed_list = [o.strip().rstrip('/') for o in allowed_raw.split(',') if o.strip()]
            else:
                allowed_list = [str(o).strip().rstrip('/') for o in allowed_raw if o and str(o).strip()]
            if not allowed_list:
                fallback = current_app.config.get('FRONTEND_URL') or ''
                if fallback:
                    allowed_list = [str(fallback).strip().rstrip('/')]
            if '*' not in allowed_list and origin not in allowed_list:
                _log.warning('[sockets] Rejected cookie-authenticated connect from disallowed Origin: %s', origin)
                return False

    user = get_user_from_token(token)
    if not user:
        return False

    # Store user info in session context (flask_socketio uses flask session)
    from flask import session as sock_session
    sock_session['user'] = user

    # Automatically join personal and role rooms for real-time routing
    uid = user.get('user_id')
    if uid:
        join_room(f"user_{uid}")
        if user.get('role') == 'student':
            join_room(f"student_{uid}")
    role = user.get('role')
    if role:
        join_room(f"role_{role}")
    inst_id = user.get('institution_id')
    if inst_id:
        join_room(f"institution_{inst_id}")


@socketio.on('disconnect')
def handle_disconnect():
    sid = getattr(request, 'sid', None)
    meta, has_other_tabs = _state_store.unregister_socket(sid) if sid else (None, False)
    if not meta:
        return
    session_id, user_id, role, full_name = meta
    if role == 'student' and session_id:
        if has_other_tabs:
            # Another tab for this student is still connected to this session.
            return
        try:
            att = SessionAttendance.query.filter_by(
                session_id=session_id, student_id=user_id
            ).first()
            if att:
                att.left_at = datetime.utcnow()
                db.session.commit()
        except Exception as exc:
            _log.warning('[sockets] disconnect attendance update failed (sid=%s): %s', sid, exc)
            try:
                db.session.rollback()
            except Exception:
                pass
            return
        emit('student_left', {
            'student_id': user_id,
            'full_name': full_name,
            'timestamp': datetime.utcnow().isoformat(),
        }, room=f"session_{session_id}_instructor")


# ── Session Room Management ────────────────────────────────────────────────────

@socketio.on('join_session')
def handle_join_session(data):
    """Student or instructor joins a session room"""
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user:
        return

    session_id = data.get('session_id')
    role = user['role']

    # Tenancy + liveness: reject sessions that don't exist, aren't ours, or aren't live.
    sess = _get_session_or_none(session_id)
    if not sess:
        emit('session_error', {'error': 'Session not found, not active, or not in your institution'})
        return

    if role in ('instructor', 'institution_admin', 'platform_admin'):
        if not _is_assigned_instructor(sess, user):
            emit('session_error', {'error': 'Not assigned to this session.'})
            return
        # Instructor joins instructor room
        join_room(f"session_{session_id}_instructor")
        emit('joined', {'room': 'instructor', 'session_id': session_id})
        # Hydrate instructor with latest screenshots cached for this session
        for stid, shot in _state_store.list_session_screenshots(session_id):
            emit('student_screenshot', {
                'student_id': stid,
                'full_name':  shot.get('full_name', ''),
                'frame':      shot.get('frame', ''),
                'timestamp':  shot.get('timestamp', ''),
            })
    else:
        if not _is_enrolled_student(sess, user['user_id']):
            emit('session_error', {'error': 'You are not enrolled in this session.'})
            return

        from app.services.session_utils import evaluate_student_session_admission
        adm = evaluate_student_session_admission(sess, user['user_id'], mint_token=False)
        if adm['was_removed'] or (sess.status == 'active' and not adm['allowed']):
            emit('session_error', {'error': adm['error'] or 'Unable to join this session.'})
            return

        attendance_status = 'present'
        if sess.status == 'active':
            # Update attendance record BEFORE registering socket or joining rooms
            try:
                attendance = SessionAttendance.query.filter_by(
                    session_id=session_id, student_id=user['user_id']
                ).first()
                if not attendance:
                    attendance = SessionAttendance(
                        session_id=session_id,
                        student_id=user['user_id'],
                        status='present',
                        total_time_seconds=0,
                        reconnect_count=0,
                    )
                    db.session.add(attendance)
                else:
                    if attendance.status == 'absent':
                        attendance.status = 'present'
                if not attendance.joined_at:
                    attendance.joined_at = datetime.utcnow()
                else:
                    attendance.reconnect_count = (attendance.reconnect_count or 0) + 1
                attendance_status = attendance.status
                db.session.commit()
            except Exception as exc:
                db.session.rollback()
                _log.warning('[sockets] join_session attendance commit failed: %s', exc)
                emit('session_error', {'error': 'Could not join session.'})
                return

        # Track active socket even for non-active sessions so disconnect cleans up properly
        sid = getattr(request, 'sid', None)
        if sid:
            _state_store.register_socket(sid, session_id, user['user_id'], role, user.get('full_name', ''))

        join_room(f"session_{session_id}_students")
        join_room(f"student_{user['user_id']}")  # private room for targeted messages

        if sess.status == 'active':
            # Notify instructor
            emit('student_joined', {
                'student_id': user['user_id'],
                'full_name': user['full_name'],
                'status': attendance_status,
                'timestamp': datetime.utcnow().isoformat(),
            }, room=f"session_{session_id}_instructor")

        emit('joined', {'room': 'student', 'session_id': session_id})

        # ── State snapshot ────────────────────────────────────────────────
        # Sockets are fire-and-forget: anything the instructor pushed while this
        # student was connecting, reconnecting or on another tab was lost with no
        # trace. Sending the whole current state on join means a student is
        # always correct on arrival, whatever they missed.
        try:
            from app.instructor.conductor import MODE_RULES
            from app.models.conductor import ChatMessage as _Chat
            from app.models.proctor_event import ProctorEvent as _PE

            mode = sess.current_mode or 'briefing'
            rules = MODE_RULES.get(mode, MODE_RULES.get('working'))

            # Has the instructor force-submitted this student since they joined?
            fs = (_PE.query
                  .filter(_PE.session_id == session_id,
                          _PE.event_type == 'force_submit',
                          _PE.student_id == user['user_id'])
                  .order_by(_PE.recorded_at.desc())
                  .first())
            force_payload = None
            if fs and fs.payload:
                force_payload = {
                    'reason':    fs.payload.get('reason') or 'Session ended by instructor',
                    'timestamp': fs.recorded_at.isoformat() if fs.recorded_at else None,
                }

            msgs = (_Chat.query.filter(
                        _Chat.session_id == session_id,
                        db.or_(_Chat.to_id.is_(None), _Chat.to_id == user['user_id']),
                    )
                    .order_by(_Chat.at.desc()).limit(25).all())[::-1]
            from app.models.user import User as _U
            author_ids = list({m.from_id for m in msgs if m.from_id})
            author_map = {}
            if author_ids:
                try:
                    author_map = {u.id: u.full_name for u in _U.query.filter(_U.id.in_(author_ids)).all()}
                except Exception:
                    author_map = {}
            chat = []
            for m in msgs:
                d = m.to_dict()
                d['from_name'] = author_map.get(m.from_id) or 'Instructor'
                chat.append(d)

            from app.instructor.conductor import _resolve_policy
            from app.models.conductor import LivePageState as _LPS
            _lps = _LPS.query.filter_by(session_id=session_id).first()
            emit('session_state', {
                'session_id':        session_id,
                'status':            sess.status,
                'ended':             sess.status == 'ended',
                'mode':              mode,
                'rules':             rules,
                'live_page_state':   _lps.to_dict() if _lps else None,
                'proctor_policy':    _resolve_policy(sess),
                'focus_ml_enabled':  bool(sess.focus_ml_enabled),
                'lockdown_enabled':  bool(sess.lockdown_enabled),
                'force_submit':      force_payload,
                'chat':              chat,
            })
        except Exception as exc:   # never block the join itself; do not touch expired ORM state
            try:
                db.session.rollback()
            except Exception:
                pass
            _log.warning('[sockets] session_state snapshot failed: %s', exc)


@socketio.on('leave_session')
def handle_leave_session(data):
    user = _get_live_socket_user()
    if not user or not isinstance(data, dict):
        return

    session_id = data.get('session_id')

    sid = getattr(request, 'sid', None)

    if user['role'] == 'student':
        sess = _get_session_or_none(session_id)
        if not sess or not _is_enrolled_student(sess, user['user_id']):
            return
        leave_room(f"session_{session_id}_students")
        if _state_store.leave_session_socket(sid, session_id, user['user_id']):
            return
        try:
            if session_id:
                attendance = SessionAttendance.query.filter_by(
                    session_id=session_id, student_id=user['user_id']
                ).first()
                if attendance:
                    attendance.left_at = datetime.utcnow()
                    db.session.commit()
        except Exception as exc:
            _log.warning('[sockets] leave_session attendance update failed: %s', exc)
            try:
                db.session.rollback()
            except Exception:
                pass
            return

        # Notify instructor
        emit('student_left', {
            'student_id': user['user_id'],
            'full_name': user.get('full_name', ''),
            'timestamp': datetime.utcnow().isoformat(),
        }, room=f"session_{session_id}_instructor")
    elif user['role'] in ('instructor', 'institution_admin', 'platform_admin') and isinstance(session_id, str) and session_id:
        if sid:
            _state_store.unregister_socket(sid)
        leave_room(f"session_{session_id}_instructor")



@socketio.on('heartbeat')
def handle_heartbeat(data):
    """Student sends a heartbeat every 30s while in the live-lab page.

    Accumulates total_time_seconds on the attendance row so that
    _finalize_attendance can correctly grade presence (requires >= 1800s).
    Frontend sends: {session_id, elapsed_seconds}  (elapsed since last heartbeat)
    """
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return

    if not isinstance(data, dict):
        return
    session_id    = data.get('session_id')
    elapsed       = _cap_elapsed(data.get('elapsed_seconds', 30))

    # Tenancy: only accumulate time on a live session in the caller's institution.
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return

    from app.services.session_utils import evaluate_student_session_admission
    adm = evaluate_student_session_admission(sess, user['user_id'], mint_token=False)
    if adm['was_removed'] or not adm['allowed']:
        return

    now_epoch = _time.time()
    last_ts = _state_store.get_last_heartbeat(session_id, user['user_id'])
    if last_ts is not None:
        wall_delta = max(0, int(now_epoch - last_ts))
        if wall_delta < 5:
            return
        elapsed = min(elapsed, wall_delta)
    else:
        elapsed = min(elapsed, 35)
    _state_store.set_last_heartbeat(session_id, user['user_id'], now_epoch)

    try:
        attendance = SessionAttendance.query.filter_by(
            session_id=session_id, student_id=user['user_id']
        ).first()
        if attendance and attendance.joined_at is not None and attendance.status != 'removed':
            attendance.total_time_seconds = (attendance.total_time_seconds or 0) + elapsed
            db.session.commit()
    except Exception as exc:
        db.session.rollback()
        _log.warning('[sockets] heartbeat attendance update failed: %s', exc)


# ── Checkpoint Events ──────────────────────────────────────────────────────────

# ── Poll voting (T2-10) ────────────────────────────────────────────────────────

@socketio.on('poll_vote')
def handle_poll_vote(data):
    """Student votes on an open poll; server tallies and relays to both rooms."""
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return

    if not isinstance(data, dict):
        return
    from app.models.enhancements import SessionPoll
    poll_id = data.get('poll_id')
    option_idx = data.get('option_idx')
    if not isinstance(poll_id, str) or not poll_id:
        return
    try:
        poll_preview = SessionPoll.query.filter_by(id=poll_id).first()
    except Exception as exc:
        db.session.rollback()
        _log.warning('[sockets] poll lookup failed: %s', exc)
        return
    if not poll_preview or not poll_preview.is_open:
        return

    sess = _get_session_or_none(poll_preview.session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return
    from app.services.session_utils import evaluate_student_session_admission
    adm = evaluate_student_session_admission(sess, user['user_id'], mint_token=False)
    if adm['was_removed'] or not adm['allowed']:
        return

    if isinstance(option_idx, bool):
        return
    try:
        option_idx = int(option_idx)
    except (TypeError, ValueError):
        return
    if option_idx < 0 or option_idx >= len(poll_preview.options or []):
        return

    try:
        poll = SessionPoll.query.filter_by(id=poll_id).with_for_update().first()
    except Exception as exc:
        db.session.rollback()
        _log.warning('[sockets] poll lock failed: %s', exc)
        return
    if not poll or not poll.is_open:
        return

    responses = dict(poll.responses or {})
    responses[user['user_id']] = option_idx
    poll.responses = responses
    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        _log.warning('[sockets] poll_vote commit failed: %s', exc)
        return

    results = poll.results()
    payload = {'poll_id': poll.id, 'results': results,
               'responses_count': len(responses)}
    emit('poll_update', payload, room=f"session_{poll.session_id}_instructor")
    emit('my_poll_vote', {'poll_id': poll.id, 'option_idx': option_idx})


# ── Checkpoint Events ──────────────────────────────────────────────────────────

@socketio.on('checkpoint_passed')
def handle_checkpoint(data):
    """Student passed a checkpoint — persist to CheckpointProgress and relay to instructor"""
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user.get('role') != 'student':
        return

    session_id      = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return
    checkpoint_num  = data.get('checkpoint_number')
    if isinstance(checkpoint_num, bool):
        return
    test_cases_done = max(0, _safe_int(data.get('test_cases_passed', 0), 0))
    checkpoint_id   = data.get('checkpoint_id')   # optional — direct CP id

    from app.models.conductor import Checkpoint
    if checkpoint_id is not None:
        if not isinstance(checkpoint_id, str) or not checkpoint_id:
            return
        try:
            cp_exists = Checkpoint.query.filter_by(
                id=checkpoint_id, experiment_id=sess.experiment_id
            ).first()
        except Exception as exc:
            db.session.rollback()
            _log.warning('[sockets] checkpoint validation failed: %s', exc)
            return
        if not cp_exists:
            return
    elif session_id and checkpoint_num is not None:
        try:
            cp_num_int = int(checkpoint_num)
            if sess.experiment_id:
                cp_row = Checkpoint.query.filter_by(
                    experiment_id=sess.experiment_id,
                    order=cp_num_int,
                ).first()
                if not cp_row:
                    cps_all = Checkpoint.query.filter_by(experiment_id=sess.experiment_id).order_by(Checkpoint.order.asc()).all()
                    idx_cp = max(0, cp_num_int - 1)
                    if idx_cp < len(cps_all):
                        cp_row = cps_all[idx_cp]
                if cp_row:
                    checkpoint_id = cp_row.id
        except Exception as exc:
            db.session.rollback()
            _log.warning('[sockets] checkpoint lookup failed: %s', exc)
            return

    # Persist to CheckpointProgress (D-S1 Hybrid model)
    if checkpoint_id and session_id:
        try:
            from app.models.conductor import CheckpointProgress
            cp = CheckpointProgress.query.filter_by(
                session_id=session_id,
                student_id=user['user_id'],
                checkpoint_id=checkpoint_id,
            ).first()
            if not cp:
                cp = CheckpointProgress(
                    session_id=session_id,
                    student_id=user['user_id'],
                    checkpoint_id=checkpoint_id,
                )
                db.session.add(cp)
            # Only upgrade: pending -> claimed (don't downgrade verified)
            if cp.status in ('pending', 'claimed'):
                cp.status = 'claimed'
                cp.last_signal_at = datetime.utcnow()
                cp.attempts = (cp.attempts or 0) + 1
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            _log.warning('[sockets] checkpoint progress commit failed: %s', exc)
            return

    emit('student_checkpoint_update', {
        'student_id':       user['user_id'],
        'full_name':        user.get('full_name', ''),
        'checkpoint_number': checkpoint_num,
        'test_cases_passed': test_cases_done,
        'checkpoint_id':    checkpoint_id,
        'timestamp':        datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


# ── Focus Score Events ─────────────────────────────────────────────────────────

@socketio.on('focus_score_update')
def handle_focus_update(data):
    """Focus score computed by ML microservice — relay to instructor.

    Auth: instructor/admin only. A student must never be able to inject
    focus scores or integrity alerts for themselves or classmates — the
    student-side path is `behavioral_signals` (server-scored) instead.
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id  = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_assigned_instructor(sess, user):
        return
    student_id  = data.get('student_id')
    if not _is_enrolled_student(sess, student_id):
        return
    raw_score = data.get('focus_score')
    focus_score = _safe_float(raw_score, default=None) if raw_score is not None else None
    if focus_score is not None:
        focus_score = max(0.0, min(100.0, focus_score))

    # Check alert thresholds and add flags
    alerts = []
    signals = data.get('signals') if isinstance(data.get('signals'), dict) else {}
    if _safe_int(signals.get('tab_switches', 0), 0) >= 3:
        alerts.append('tab_switch_excessive')
    if _safe_float(signals.get('face_present_pct', 1.0), 1.0) < 0.3:
        alerts.append('face_not_detected')
    if signals.get('large_paste_detected', False):
        alerts.append('large_paste')
    if focus_score is not None and focus_score < 40:
        alerts.append('low_focus_score')

    emit('student_focus_update', {
        'student_id':  student_id,
        'focus_score': focus_score,
        'alerts':      alerts,
        'timestamp':   datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


# ── Instructor Control Events ──────────────────────────────────────────────────

@socketio.on('instructor_broadcast')
def handle_broadcast(data):
    """Instructor sends message to all students. Auth: instructor/admin only."""
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_assigned_instructor(sess, user):
        return
    raw_message = data.get('message')
    message = raw_message.strip()[:4000] if isinstance(raw_message, str) else ''
    if not message:
        return

    try:
        from app.models.conductor import ChatMessage
        db.session.add(ChatMessage(
            session_id=session_id,
            from_id=user['user_id'],
            to_id=None,
            text=message,
        ))
        db.session.commit()
    except Exception as exc:
        _log.warning('[sockets] broadcast chat persist failed: %s', exc)
        db.session.rollback()
        return

    emit('instructor_message', {
        'message':   message,
        'from':      user['full_name'],
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_students")


@socketio.on('message_student')
def handle_private_message(data):
    """Instructor sends private message to one student.

    Auth: instructor/admin only — a student must not be able to spoof
    'instructor' DMs into another student's private room.
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id = data.get('session_id')
    student_id = data.get('student_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_assigned_instructor(sess, user) or not _is_enrolled_student(sess, student_id):
        return
    raw_message = data.get('message')
    message = raw_message.strip()[:4000] if isinstance(raw_message, str) else ''
    if not message:
        return

    try:
        from app.models.conductor import ChatMessage
        db.session.add(ChatMessage(
            session_id=session_id,
            from_id=user['user_id'],
            to_id=student_id,
            text=message,
        ))
        db.session.commit()
    except Exception as exc:
        _log.warning('[sockets] private chat persist failed: %s', exc)
        db.session.rollback()
        return

    emit('private_message', {
        'message':   message,
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"student_{student_id}")


@socketio.on('session_extended')
def handle_session_extended(data):
    """Instructor extends session time. Auth: instructor/admin only."""
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id     = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_assigned_instructor(sess, user):
        return
    raw_added = data.get('added_minutes')
    if isinstance(raw_added, bool):
        return
    try:
        added_minutes = int(raw_added or 0)
    except (TypeError, ValueError):
        return
    if added_minutes <= 0 or added_minutes > 240:
        return
    try:
        sess.duration_minutes = (sess.duration_minutes or 60) + added_minutes
        db.session.commit()
    except Exception as exc:
        _log.warning('[sockets] session_extended persist failed: %s', exc)
        db.session.rollback()
        return
    emit('session_time_extended', {
        'added_minutes': added_minutes,
        'duration_minutes': sess.duration_minutes,
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_students")


@socketio.on('force_submit')
def handle_force_submit(data):
    """Force one student to submit. Auth: instructor/admin only — this is a
    destructive classroom action a student must never be able to trigger."""
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id = data.get('session_id')
    student_id = data.get('student_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_assigned_instructor(sess, user) or not _is_enrolled_student(sess, student_id):
        return
    raw_reason = data.get('reason')
    reason = raw_reason.strip()[:500] if isinstance(raw_reason, str) and raw_reason.strip() else 'Session ended by instructor'
    if not _persist_proctor_event(
        institution_id=sess.institution_id or user.get('institution_id', ''),
        session_id=session_id,
        student_id=student_id,
        event_type='force_submit',
        payload={'reason': reason, 'by': user.get('user_id')},
        severity='high',
    ):
        return
    emit('force_submission', {
        'reason':    reason,
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"student_{student_id}")


# ── Proctoring Events (from frontend JS) ──────────────────────────────────────

@socketio.on('tab_switch')
def handle_tab_switch(data):
    """Student switched tab — Page Visibility API detected it.
    Frontend sends: {session_id, count}
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'tab_switch', 20, 60.0):
        return

    session_id   = data.get('session_id')
    raw_count    = data.get('count', 1)
    parsed_count = _safe_float(raw_count, default=-1.0)
    if parsed_count < 0:
        return
    switch_count = max(1, min(1000, int(parsed_count)))
    severity     = 'high' if switch_count >= 3 else 'medium'

    # Tenancy: a forged/foreign session_id must not poison integrity analytics.
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return

    # Persist event for analytics
    if not _persist_proctor_event(
        institution_id = user.get('institution_id', ''),
        session_id     = session_id,
        student_id     = user['user_id'],
        event_type     = 'tab_switch',
        payload        = {'count': switch_count},
        severity       = severity,
    ):
        return

    emit('proctor_alert', {
        'type':        'tab_switch',
        'student_id':  user['user_id'],
        'full_name':   user.get('full_name', ''),
        'detail':      f"Tab switched {switch_count} time(s)",
        'count':       switch_count,
        'severity':    severity,
        'timestamp':   datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


@socketio.on('fullscreen_exit')
def handle_fullscreen_exit(data):
    """Student exited fullscreen during lockdown mode.
    Frontend sends: {session_id}
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'fullscreen_exit', 15, 60.0):
        return

    session_id = data.get('session_id')

    # Tenancy: a forged/foreign session_id must not poison integrity analytics.
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return

    # Persist event for analytics
    if not _persist_proctor_event(
        institution_id = user.get('institution_id', ''),
        session_id     = session_id,
        student_id     = user['user_id'],
        event_type     = 'fullscreen_exit',
        payload        = {},
        severity       = 'high',
    ):
        return

    emit('proctor_alert', {
        'type':       'fullscreen_exit',
        'student_id': user['user_id'],
        'full_name':  user.get('full_name', ''),
        'detail':     'Student exited fullscreen',
        'severity':   'high',
        'timestamp':  datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")

    # Warn student to return to fullscreen
    emit('lockdown_warning', {
        'message':   'Please return to fullscreen. Repeated violations will be flagged.',
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"student_{user['user_id']}")


@socketio.on('instructor_request_screenshare')
def handle_request_screenshare(data):
    """Instructor requests an on-demand live screen-share from a student.

    D14 — consent required: the request is forwarded to the student's private
    room, the student client prompts [Allow]/[Decline], and the student's reply
    is relayed back to the instructor (screen-share_stopped / screenshot grid
    remain the fallback if declined).
    Frontend sends: {session_id, student_id}
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] not in ('instructor', 'institution_admin', 'platform_admin'):
        return

    session_id = data.get('session_id')
    student_id = data.get('student_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not student_id or not sess or not _is_assigned_instructor(sess, user) or not _is_enrolled_student(sess, student_id):
        return

    emit('screenshare_request', {
        'session_id': session_id,
        'instructor_id': user['user_id'],
        'instructor_name': user.get('full_name', 'Instructor'),
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"student_{student_id}")


@socketio.on('screenshare_response')
def handle_screenshare_response(data):
    """Student's consent reply to an instructor screen-share request.
    Frontend sends: {session_id, accepted: bool}
    Relayed to the instructor room — the instructor client then starts the
    LiveKit screen-share session (accepted) or stays on the screenshot grid.
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return

    session_id = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return
    accepted = bool(data.get('accepted'))

    emit('screenshare_response_relay', {
        'session_id': session_id,
        'student_id': user['user_id'],
        'full_name': user.get('full_name', ''),
        'accepted': accepted,
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


@socketio.on('screen_share_stopped')
def handle_screen_share_stopped(data):
    """Student stopped screen sharing during proctored session.
    Frontend: Jitsi IFrame API 'screenSharingStatusChanged' event.
    Sends: {session_id}
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'screen_share_stopped', 10, 60.0):
        return

    session_id = data.get('session_id')

    # Tenancy: a forged/foreign session_id must not poison integrity analytics.
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return

    # Persist event for analytics
    if not _persist_proctor_event(
        institution_id = user.get('institution_id', ''),
        session_id     = session_id,
        student_id     = user['user_id'],
        event_type     = 'screen_share_stop',
        payload        = {},
        severity       = 'high',
    ):
        return

    emit('proctor_alert', {
        'type':       'screen_share_stopped',
        'student_id': user['user_id'],
        'full_name':  user.get('full_name', ''),
        'detail':     'Student stopped sharing screen',
        'severity':   'high',
        'timestamp':  datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")

    # Request student to reshare
    emit('reshare_screen_request', {
        'message':   'Please share your screen to continue the proctored session.',
        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"student_{user['user_id']}")


@socketio.on('screenshot_frame')
def handle_screenshot_frame(data):
    """Student sends a periodic JPEG screenshot for instructor monitoring grid.

    Frontend sends every ~30 s:
      { session_id: str, frame: '<base64 jpeg data-url>' }

    The frame is forwarded directly to the instructor socket room — it is never
    persisted to the database.  The instructor page stores the latest frame per
    student in React state and renders a thumbnail grid.
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'screenshot_frame', 6, 60.0):
        return

    session_id = data.get('session_id')
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return
    frame = data.get('frame')
    if not _is_valid_image_data_url(frame):
        return

    # If any recent high-severity ProctorEvent occurred within the last 60s, attach screenshot evidence BEFORE caching/emitting
    try:
        from app.models.proctor_event import ProctorEvent
        from datetime import timedelta
        cutoff_dt = datetime.utcnow() - timedelta(seconds=60)
        # Count existing high/critical events that already hold an evidence screenshot
        attached = _count_screenshot_evidence(
            session_id, user['user_id'], institution_id=sess.institution_id
        )
        if attached < _MAX_SCREENSHOT_EVIDENCE_PER_SESSION:
            recent_high_events = ProctorEvent.query.filter(
                ProctorEvent.institution_id == sess.institution_id,
                ProctorEvent.session_id == session_id,
                ProctorEvent.student_id == user['user_id'],
                ProctorEvent.severity.in_(['high', 'critical']),
                ProctorEvent.recorded_at >= cutoff_dt,
            ).order_by(ProctorEvent.recorded_at.desc()).limit(_MAX_SCREENSHOT_EVIDENCE_PER_SESSION).all()
            modified = False
            for pe in recent_high_events:
                if attached >= _MAX_SCREENSHOT_EVIDENCE_PER_SESSION:
                    break
                p_load = dict(pe.payload or {})
                if p_load.get('evidence_screenshot'):
                    continue
                p_load['evidence_screenshot'] = frame
                pe.payload = p_load
                attached += 1
                modified = True
            if modified:
                db.session.commit()
    except Exception as exc:
        db.session.rollback()
        _log.warning('[sockets] screenshot evidence attach failed: %s', exc)
        return

    ts = datetime.utcnow().isoformat()
    _state_store.set_screenshot(session_id, user['user_id'], {
        'full_name': user.get('full_name', ''),
        'frame':     frame,
        'timestamp': ts,
    })

    emit('student_screenshot', {
        'student_id': user['user_id'],
        'full_name':  user.get('full_name', ''),
        'frame':      frame,
        'timestamp':  ts,
    }, room=f"session_{session_id}_instructor")


@socketio.on('lockdown_violation')
def handle_lockdown_violation(data):
    """Student tried a blocked action (copy/paste/right-click/dev-tools).
    Frontend sends: {session_id, action}  e.g. action='copy', 'paste', 'devtools'
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'lockdown_violation', 20, 60.0):
        return

    session_id = data.get('session_id')
    raw_action = data.get('action')
    action     = raw_action.strip()[:64] if isinstance(raw_action, str) and raw_action.strip() else 'unknown'

    # Tenancy: a forged/foreign session_id must not poison integrity analytics.
    sess = _get_session_or_none(session_id, require_active=True)
    if not sess or not _is_enrolled_student(sess, user['user_id']):
        return

    # Persist event for analytics
    if not _persist_proctor_event(
        institution_id = user.get('institution_id', ''),
        session_id     = session_id,
        student_id     = user['user_id'],
        event_type     = 'lockdown_violation',
        payload        = {'action': action},
        severity       = 'medium',
    ):
        return

    emit('proctor_alert', {
        'type':       'lockdown_violation',
        'student_id': user['user_id'],
        'full_name':  user.get('full_name', ''),
        'detail':     f"Blocked action attempted: {action}",
        'severity':   'medium',
        'timestamp':  datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


@socketio.on('behavioral_signals')
def handle_behavioral_signals(data):
    """Student frontend sends 6 behavioral signals every 30s.
    Server calls ML focus endpoint and stores + relays the score.

    Frontend sends:
    {
        session_id,
        tab_switches_per_min,
        idle_seconds,
        typing_speed_wpm,
        backspace_ratio,
        copy_paste_count,
        window_focus_ratio
    }
    """
    if not isinstance(data, dict):
        return
    user = _get_live_socket_user()
    if not user or user['role'] != 'student':
        return
    if not _allow_socket_event(user['user_id'], 'behavioral_signals', 6, 60.0):
        return

    session_id = data.get('session_id')
    student_id = user['user_id']

    # Auto-resolve session_id if missing
    if not session_id:
        try:
            from app.models.session import SessionAttendance
            att = SessionAttendance.query.filter_by(student_id=student_id, left_at=None).order_by(SessionAttendance.joined_at.desc()).first()
            if not att:
                att = SessionAttendance.query.filter_by(student_id=student_id).order_by(SessionAttendance.joined_at.desc()).first()
            if att:
                session_id = att.session_id
            else:
                from app.models.academic import SectionStudent, SectionSubject
                from app.models.session import LabSession
                my_secs = [s.section_id for s in SectionStudent.query.filter_by(student_id=student_id).all()]
                if my_secs:
                    active_s = LabSession.query.join(
                        SectionSubject, SectionSubject.id == LabSession.section_subject_id
                    ).filter(
                        SectionSubject.section_id.in_(my_secs),
                        LabSession.status == 'active'
                    ).order_by(LabSession.started_at.desc()).first()
                    if active_s:
                        session_id = active_s.id
        except Exception as exc:
            db.session.rollback()
            _log.warning('[sockets] behavioral_signals active session lookup failed: %s', exc)

    # Enforce Focus ML monitoring toggle AFTER resolving session_id
    sess_for_focus = _get_session_or_none(session_id, require_active=True)
    if not sess_for_focus or not _is_enrolled_student(sess_for_focus, user['user_id']):
        return
    if not sess_for_focus.focus_ml_enabled:
        return

    def _validated_signal_float(key: str, default: float, upper: float) -> float | None:
        if key not in data or data.get(key) is None:
            return default
        val = _safe_float(data.get(key), default=float('nan'))
        import math
        if not math.isfinite(val) or val < 0.0:
            return None
        return min(val, upper)

    tab_sw = _validated_signal_float('tab_switches_per_min', 0.0, 120.0)
    idle_s = _validated_signal_float('idle_seconds', 0.0, 86400.0)
    wpm = _validated_signal_float('typing_speed_wpm', 0.0, 300.0)
    bs_ratio = _validated_signal_float('backspace_ratio', 0.0, 1.0)
    cp_raw = _validated_signal_float('copy_paste_count', 0.0, 1000.0)
    wf_ratio = _validated_signal_float('window_focus_ratio', 1.0, 1.0)
    if None in (tab_sw, idle_s, wpm, bs_ratio, cp_raw, wf_ratio):
        return

    signals = {
        'tab_switches_per_min': tab_sw,
        'idle_seconds':         idle_s,
        'typing_speed_wpm':     wpm,
        'backspace_ratio':      bs_ratio,
        'copy_paste_count':     int(cp_raw),
        'window_focus_ratio':   wf_ratio,
    }

    # Score via ML model
    try:
        from app.ml.focus_model import predict_focus_score
        focus_score = predict_focus_score(signals)
    except Exception:
        # Rule-based fallback
        focus_score = max(0, min(100,
            100
            - signals['tab_switches_per_min'] * 15
            - (signals['idle_seconds'] / 300) * 30
            - signals['copy_paste_count'] * 5
            + signals['window_focus_ratio'] * 20
        ))

    # Persist to DB.
    # NOTE: predict_focus_score() returns a numpy.float64. psycopg2 renders that
    # as `np.float64(...)`, which Postgres rejects with
    #   InvalidSchemaName: schema "np" does not exist
    # and the old bare `except: rollback()` hid it, so NO focus score was ever
    # stored — the live number appeared on screen but the sparkline, the
    # spark_grid and the ranking engagement score all stayed empty. Coerce to a
    # builtin float and log failures instead of swallowing them.
    if session_id:
        try:
            from app.models.knowledge import FocusScore as FocusScoreModel
            fs = FocusScoreModel(
                student_id=student_id,
                session_id=session_id,
                focus_score=round(float(focus_score), 1),
                signals=signals,
            )
            db.session.add(fs)
            db.session.commit()
        except Exception as exc:
            current_app.logger.warning(
                'focus score not persisted (student=%s session=%s): %s',
                student_id, session_id, exc)
            try:
                db.session.rollback()
            except Exception:
                pass
            return

    # Build alerts list
    alerts = []
    if signals['tab_switches_per_min'] >= 2:
        alerts.append('tab_switch_high')
    if signals['idle_seconds'] > 120:
        alerts.append('idle_detected')
    if signals['copy_paste_count'] >= 3:
        alerts.append('copy_paste_high')
    if signals['window_focus_ratio'] < 0.5:
        alerts.append('window_focus_low')
    if focus_score < 40:
        alerts.append('low_focus_score')

    # Relay to instructor dashboard
    emit('student_focus_update', {
        'student_id':  student_id,
        'full_name':   user.get('full_name', ''),
        'focus_score': round(float(focus_score), 1),
        'signals':     signals,
        'alerts':      alerts,
        'timestamp':   datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_instructor")


# ── AI Harness Real-Time Streaming Socket Handler ─────────────────────────────

@socketio.on('ai:message')
def handle_ai_harness_message(data):
    """
    Real-time Socket.IO entrypoint for the Unified AI Harness (`ai:message`).
    Emits `ai:tool_start`, `ai:tool_result`, `ai:confirm_action`, `ai:token`, and `ai:done`
    to the caller's personal room (`user_<user_id>`).
    """
    if not isinstance(data, dict):
        emit('ai:error', {'error': 'Invalid payload'})
        return
    user = _get_live_socket_user()
    if not user or not user.get('user_id'):
        emit('ai:error', {'error': 'Authentication required'})
        return
    if not _allow_socket_event(user['user_id'], 'ai:message', 15, 60.0):
        emit('ai:error', {'error': 'Too many AI requests. Please wait a moment.'})
        return

    raw_prompt = data.get('prompt')
    prompt = raw_prompt.strip() if isinstance(raw_prompt, str) else ''
    if not prompt:
        emit('ai:error', {'error': 'prompt is required'})
        return
    if len(prompt) > 8000:
        emit('ai:error', {'error': 'prompt exceeds maximum length of 8000 characters'})
        return

    uid = user['user_id']
    iid = user.get('institution_id')
    role = user.get('role') or 'student'
    raw_mode = data.get('mode') or 'chat'
    mode = 'chat' if role in ('student', 'platform_user') else (raw_mode if raw_mode in ('chat', 'agent') else 'chat')
    raw_sid = data.get('session_id')
    session_id = raw_sid if isinstance(raw_sid, str) and raw_sid.strip() else None
    page_context = data.get('page_context') if isinstance(data.get('page_context'), dict) else {}

    _sentinel = object()
    prev_uid = getattr(g, 'user_id', _sentinel)
    prev_iid = getattr(g, 'institution_id', _sentinel)
    prev_role = getattr(g, 'role', _sentinel)
    g.user_id = uid
    g.institution_id = iid
    g.role = role

    try:
        from app.ai.routes import _check_quota, _safe_increment_quota
        if not _check_quota(iid):
            emit('ai:error', {'error': 'AI quota exceeded for your institution'})
            return
        from app.ai.harness import run_harness_turn
        res = run_harness_turn(
            prompt=prompt,
            institution_id=iid,
            user_id=uid,
            role=role,
            mode=mode,
            page_context=page_context,
            session_id=session_id,
        )
        _safe_increment_quota(iid)
        emit('ai:response', res)
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        _log.warning('[sockets.ai] ai:message error: %s', exc)
        emit('ai:error', {'error': 'AI request failed. Please try again.'})
    finally:
        for _attr, _prev in (('user_id', prev_uid), ('institution_id', prev_iid), ('role', prev_role)):
            if _prev is _sentinel:
                try:
                    delattr(g, _attr)
                except Exception:
                    pass
            else:
                setattr(g, _attr, _prev)
