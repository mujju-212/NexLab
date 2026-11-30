"""
Live Lab Conductor — backend for the flagship instructor page.

Provides the unified live-state endpoint plus every control action that
persists and relays: session mode machine (D1), page/quiz launch (D-Push,
D-QuizFetch), granular proctor override (D-Proctor), SPARK checkpoint
overrides (D-S1/S4), live chat (D13), force-submit, broadcast, code
snapshots (D-S5) and grade finalization (D3).

Design contract (Part III):
  - LabSession.current_mode is the moment; LivePageState is the content.
  - All live control events persist (auditability) and relay over the
    session socket rooms.
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_role
from app.extensions import db, socketio
from app.models.session import LabSession, SessionAttendance
from app.models.experiment import Experiment, ContentPage, ContentModule, ContentProgress
from app.models.conductor import (
    Checkpoint, CheckpointProgress, LivePageState, ProctorPolicy,
    SessionModeTransition, ChatMessage,
)
from app.models.submission import CodeAttempt, CodeVersion
from app.models.academic import SectionSubject, SectionStudent
from app.models.user import User
from app.models.knowledge import FocusScore
from app.models.grading import Grade
from app.models.proctor_event import ProctorEvent
from collections import defaultdict
from sqlalchemy import or_
from datetime import datetime, timedelta
import uuid
import threading
import logging

conductor_bp = Blueprint('instructor_conductor', __name__)

# Mode -> capability rules relayed to students (D2)
MODE_RULES = {
    'briefing':    {'code': 'read_only', 'quiz': 'locked',     'submit': False, 'proctor': 'passive', 'label': 'Briefing'},
    'working':     {'code': 'active',    'quiz': 'locked',     'submit': True,  'proctor': 'off',     'label': 'Working'},
    'quiz_active': {'code': 'locked',    'quiz': 'active',     'submit': 'quiz', 'proctor': 'off',    'label': 'Quiz'},
    'paused':      {'code': 'frozen',    'quiz': 'frozen',     'submit': False, 'proctor': 'frozen',  'label': 'Paused'},
    'debrief':     {'code': 'read_only', 'quiz': 'locked',     'submit': False, 'proctor': 'passive', 'label': 'Debrief'},
    'ended':       {'code': 'read_only', 'quiz': 'locked',     'submit': False, 'proctor': 'off',     'label': 'Ended'},
}


def _effective_mode_rules(sess, mode=None, page_id=None):
    """Return mode rules with 'proctor' derived from actual policy and session flags."""
    effective_mode = mode or sess.current_mode
    if effective_mode not in MODE_RULES:
        effective_mode = 'working' if effective_mode == 'lab' else 'briefing'
    rules = dict(MODE_RULES.get(effective_mode, {}))
    if effective_mode in ('working', 'quiz_active'):
        pol = _resolve_policy(sess, page_id=page_id)
        monitoring_on = bool(
            getattr(sess, 'focus_ml_enabled', False)
            or getattr(sess, 'lockdown_enabled', False)
            or pol.get('focus_ml')
            or pol.get('lockdown_fullscreen')
            or pol.get('webcam_required')
        )
        rules['proctor'] = 'full' if monitoring_on else 'off'
    return rules


def _require_my_session(session_id):
    """Fetch a session the current instructor teaches (or institution admin), or None."""
    sess = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id
    ).first()
    if not sess:
        return None
    if g.role == 'institution_admin':
        return sess
    ss = SectionSubject.query.filter(
        SectionSubject.id == sess.section_subject_id,
        or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        )
    ).first()
    if not ss:
        return None
    return sess


def _get_or_create_live_state(session_id, actor_id):
    lps = LivePageState.query.filter_by(session_id=session_id).first()
    if not lps:
        lps = LivePageState(session_id=session_id, updated_by=actor_id)
        db.session.add(lps)
        db.session.flush()
        sess = LabSession.query.get(session_id)
        sess.live_page_state_id = lps.id
    lps.updated_by = actor_id
    lps.updated_at = datetime.utcnow()
    return lps


def _resolve_policy(session, page_id=None):
    """Merge proctor policy: session override > experiment defaults > defaults."""
    # Session-level override
    pol = ProctorPolicy.query.filter_by(
        session_id=session.id, page_id=page_id).first()
    if pol:
        return pol.to_dict()
    # Experiment defaults (JSON on experiment)
    exp = Experiment.query.get(session.experiment_id) if session.experiment_id else None
    if exp and exp.proctor_defaults:
        return {
            'lockdown_fullscreen': bool(exp.proctor_defaults.get('lockdown_fullscreen', False)),
            'block_copy_paste':    bool(exp.proctor_defaults.get('block_copy_paste', False)),
            'block_tab_switch':    bool(exp.proctor_defaults.get('block_tab_switch', False)),
            'plagiarism_scan':     bool(exp.proctor_defaults.get('plagiarism_scan', False)),
            'focus_ml':            bool(exp.proctor_defaults.get('focus_ml', False)),
            'webcam_required':     bool(exp.proctor_defaults.get('webcam_required', False)),
        }
    # Defaults (fail-safe: unconfigured monitoring is off)
    return {
        'lockdown_fullscreen': False,
        'block_copy_paste':    False,
        'block_tab_switch':    False,
        'plagiarism_scan':     False,
        'focus_ml':            False,
        'webcam_required':     False,
    }


# ══════════════════════════════════════════════════════════════════════════════
# GET unified live state
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/live', methods=['GET'])
@require_role('instructor', 'institution_admin')
def live_state(session_id):
    """Unified Conductor state: mode, live page state, experiment pages,
    checkpoints, SPARK grid (students x checkpoints), proctor policy,
    attendance and chat history."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    lps = LivePageState.query.filter_by(session_id=session_id).first()
    exp = Experiment.query.get(sess.experiment_id) if sess.experiment_id else None

    # ── Checkpoints + SPARK grid ───────────────────────────────────────────
    checkpoints = []
    spark_grid  = []
    if exp:
        cps = Checkpoint.query.filter_by(experiment_id=exp.id).order_by(Checkpoint.order).all()
        for cp in cps:
            checkpoints.append(cp.to_dict())

        # Students in this section
        section = SectionSubject.query.get(sess.section_subject_id)
        students = []
        if section:
            rows = SectionStudent.query.filter_by(section_id=section.section_id).all()
            student_ids = [r.student_id for r in rows]
            users_map = {u.id: u for u in User.query.filter(User.id.in_(student_ids)).all()}
            students = [
                {'student_id': sid, 'full_name': users_map[sid].full_name,
                 'roll_number': users_map[sid].roll_number}
                for sid in student_ids if sid in users_map
            ]

        # Progress per (student, checkpoint)
        if students:
            cp_ids = [cp.id for cp in cps] if cps else []
            progress_rows = CheckpointProgress.query.filter(
                CheckpointProgress.session_id == session_id,
                CheckpointProgress.student_id.in_([s['student_id'] for s in students]),
                CheckpointProgress.checkpoint_id.in_(cp_ids),
            ).all() if cp_ids else []
            prog_by_key = {
                (p.student_id, p.checkpoint_id): p
                for p in progress_rows
            }

            # Latest focus per student — ONE batched query (SQLite & PostgreSQL compatible)
            from app.models.knowledge import FocusScore
            focus_map = {}
            if students:
                sids = [s['student_id'] for s in students]
                focus_rows = (
                    FocusScore.query
                    .filter(
                        FocusScore.session_id == session_id,
                        FocusScore.student_id.in_(sids),
                    )
                    # newest row per student: order by recorded_at desc, dedupe in Python
                    .order_by(FocusScore.recorded_at.desc())
                    .with_entities(FocusScore.student_id, FocusScore.focus_score)
                    .all()
                )
                for sid, score in focus_rows:
                    if sid not in focus_map:
                        focus_map[sid] = score

            # Proctor event counts per student
            from app.models.proctor_event import ProctorEvent
            pe_rows = ProctorEvent.query.filter(
                ProctorEvent.session_id == session_id,
                ProctorEvent.student_id.in_([s['student_id'] for s in students]),
            ).with_entities(ProctorEvent.student_id, ProctorEvent.event_type).all()
            from collections import defaultdict
            pe_counts = defaultdict(int)
            for sid, etype in pe_rows:
                pe_counts[sid] += 1

            # Attempts scoped to (session, experiment, student)
            attempt_rows = CodeAttempt.query.filter(
                CodeAttempt.session_id == session_id,
                CodeAttempt.experiment_id == exp.id,
                CodeAttempt.student_id.in_([s['student_id'] for s in students]),
            ).with_entities(CodeAttempt.student_id, CodeAttempt.id).all()
            attempt_counts = defaultdict(int)
            for sid, _aid in attempt_rows:
                attempt_counts[sid] += 1

            for st in students:
                sid = st['student_id']
                cell_states = {}
                verified_count = 0
                for cp in cps:
                    p = prog_by_key.get((sid, cp.id))
                    status = p.status if p else 'pending'
                    cell_states[cp.id] = status
                    if status in ('verified', 'manual_pass'):
                        verified_count += 1

                spark_grid.append({
                    'student_id': sid,
                    'full_name': st['full_name'],
                    'roll_number': st['roll_number'],
                    'focus_score': focus_map.get(sid),
                    'attempts': attempt_counts.get(sid, 0),
                    'proctor_events': pe_counts.get(sid, 0),
                    'verified_checkpoints': verified_count,
                    'checkpoints': cell_states,
                })

            # Priority: behind*3 + low-focus*2 + proctor*1
            for row in spark_grid:
                behind = len(cps) - row['verified_checkpoints']
                row['priority_score'] = (
                    behind * 3
                    + (2 if (row['focus_score'] is not None and row['focus_score'] < 40) else 0)
                    + row['proctor_events'] * 1
                )
            spark_grid.sort(key=lambda r: r['priority_score'], reverse=True)

    # ── Attendance summary ─────────────────────────────────────────────────
    att_rows = SessionAttendance.query.filter_by(session_id=session_id).all()
    attendance = [a.to_dict() for a in att_rows]

    # ── Chat history (last 100) ────────────────────────────────────────────
    chat_rows = ChatMessage.query.filter_by(session_id=session_id).order_by(
        ChatMessage.at.desc()).limit(100).all()
    chat = [c.to_dict() for c in reversed(chat_rows)]
    chat_user_ids = {c['from_id'] for c in chat} | {c['to_id'] for c in chat if c['to_id']}
    chat_users = {u.id: u.full_name for u in User.query.filter(User.id.in_(chat_user_ids)).all()}
    for c in chat:
        c['from_name'] = chat_users.get(c['from_id'], '')
        c['to_name'] = chat_users.get(c['to_id'], '')

    # ── Content pages for Present & Pace ───────────────────────────────────
    pages = []
    if exp:
        pg_rows = ContentPage.query.filter_by(experiment_id=exp.id).order_by(
            ContentPage.display_order).all()
        pages = [p.to_dict() for p in pg_rows]

    # ── Quiz modules for launch-live ───────────────────────────────────────
    exp_dict = exp.to_dict() if exp else None
    if exp_dict and exp:
        modules = ContentModule.query.filter_by(experiment_id=exp.id).order_by(
            ContentModule.display_order).all()
        exp_dict['content_modules'] = [
            {'id': m.id, 'title': m.title, 'module_type': m.module_type}
            for m in modules
        ]

    # ── Live proctor feed (last 40 events, newest first) ───────────────────
    # A proctor console has to show what is happening, not just a count per
    # student: severity, who, when, and what they did.
    feed_q = ProctorEvent.query.filter(ProctorEvent.session_id == session_id,
                                       ProctorEvent.event_type != 'force_submit')
    feed_rows = feed_q.order_by(ProctorEvent.recorded_at.desc()).limit(40).all()
    pe_names = {u.id: u.full_name for u in User.query.filter(
        User.id.in_({e.student_id for e in feed_rows})).all()} if feed_rows else {}
    proctor_feed = [{
        'id':           e.id,
        'student_id':   e.student_id,
        'student_name': pe_names.get(e.student_id, ''),
        'event_type':   e.event_type,
        'severity':     e.severity or 'low',
        'payload':      e.payload or {},
        'recorded_at':  e.recorded_at.isoformat() if e.recorded_at else None,
    } for e in feed_rows]

    from app.models.exam import Exam as _CExam
    _ss_obj = SectionSubject.query.get(sess.section_subject_id) if sess.section_subject_id else None
    _subj_id = _ss_obj.subject_id if _ss_obj else (exp.subject_id if exp else None)
    subject_exams = []
    launched_exam_dict = None
    if _subj_id:
        _ex_rows = _CExam.query.filter_by(
            subject_id=_subj_id,
            institution_id=sess.institution_id,
            is_archived=False,
        ).order_by(_CExam.created_at.desc()).all()
        for _ex in _ex_rows:
            _ed = {
                'id': _ex.id,
                'title': _ex.title,
                'duration_minutes': _ex.duration_minutes,
                'grace_seconds': getattr(_ex, 'grace_seconds', 15) or 15,
                'is_published': bool(_ex.is_published),
                'exam_type': _ex.exam_type,
                'question_count': _ex.questions.count() if hasattr(_ex, 'questions') else 0,
            }
            subject_exams.append(_ed)
            if lps and lps.launched_exam_id == _ex.id:
                launched_exam_dict = _ed

    return jsonify({
        'session': sess.to_dict(),
        'subject_exams': subject_exams,
        'launched_exam': launched_exam_dict,
        'mode': (sess.current_mode if sess.current_mode in MODE_RULES else ('working' if sess.current_mode == 'lab' else 'briefing')),
        'proctor_feed': proctor_feed,
        'focus_ml_enabled': bool(sess.focus_ml_enabled),
        'mode_rules': _effective_mode_rules(sess, page_id=lps.current_page_id if lps else None),
        'live_page_state': lps.to_dict() if lps else None,
        'experiment': exp_dict,
        'checkpoints': checkpoints,
        'spark_grid': spark_grid,
        'pages': pages,
        'attendance': attendance,
        'chat': chat,
        'proctor_policy': _resolve_policy(sess, lps.current_page_id if lps else None),
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# Session mode machine (D1)
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/mode', methods=['POST'])
@require_role('instructor', 'institution_admin')
def set_mode(session_id):
    """Set the session mode with state-machine validation + audit log.
    Relays capability rules to all students via socket."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    sess = LabSession.query.filter_by(id=session_id).with_for_update().first()
    if not sess or sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409

    data = request.get_json() or {}
    to_mode = data.get('mode')
    reason = data.get('reason', '')

    if to_mode not in SessionModeTransition.VALID_MODES:
        return jsonify({'error': f'Invalid mode "{to_mode}". Valid: {sorted(SessionModeTransition.VALID_MODES)}'}), 400

    from_mode = sess.current_mode or 'briefing'
    legal = SessionModeTransition.LEGAL_TRANSITIONS.get(from_mode, set())
    if to_mode not in legal:
        return jsonify({'error': f'Invalid transition {from_mode} → {to_mode}'}), 409

    effective_rules = _effective_mode_rules(sess, mode=to_mode)
    if to_mode == 'ended':
        from app.services.session_closure import finalize_session_close
        finalize_session_close(
            sess,
            reason=reason or 'conductor_end',
            actor_id=g.user_id,
            emit_sockets=True,
            record_transition=True,
        )
    else:
        sess.current_mode = to_mode
        db.session.add(SessionModeTransition(
            session_id=session_id, from_mode=from_mode, to_mode=to_mode,
            actor_id=g.user_id, reason=reason,
        ))
        db.session.commit()

        socketio.emit('session_mode_changed', {
            'mode': to_mode,
            'rules': effective_rules,
            'from': from_mode,
            'reason': reason,
        }, room=f"session_{session_id}_students")

        # Personal rooms are joined at connect and survive a missed session-room
        # join, so mode changes reach every student even after a reconnect.
        from app.models.academic import SectionSubject as _SS, SectionStudent as _SStu
        _ss = _SS.query.get(sess.section_subject_id)
        _roster = [e.student_id for e in
                   _SStu.query.filter_by(section_id=_ss.section_id).all()] if _ss else []
        for _sid in _roster:
            socketio.emit('session_mode_changed', {
                'mode': to_mode,
                'rules': effective_rules,
                'from': from_mode,
                'reason': reason,
            }, room=f"user_{_sid}")

    return jsonify({
        'mode': to_mode,
        'rules': effective_rules,
        'transitions': [t.to_dict() for t in SessionModeTransition.query.filter_by(
            session_id=session_id).order_by(SessionModeTransition.at.desc()).limit(20).all()],
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# Present & Pace — page launch (D-Push) and quiz launch (D-QuizFetch)
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/launch-page', methods=['POST'])
@require_role('instructor', 'institution_admin')
def launch_page(session_id):
    """Launch a content page for all students, optionally with a timer.
    In 'briefing' the push is hard (student UI force-navigates); in 'working'
    it is a soft banner. Server relays the event + mode together."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404
    if sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    page_id = data.get('page_id')
    if not isinstance(page_id, str) or not page_id.strip():
        return jsonify({'error': 'page_id is required.'}), 400
    raw_timer = data.get('timer_sec')
    timer_sec = None
    if raw_timer is not None:
        if isinstance(raw_timer, bool):
            return jsonify({'error': 'timer_sec must be an integer between 0 and 14400.'}), 400
        try:
            timer_sec = int(raw_timer)
        except (TypeError, ValueError):
            return jsonify({'error': 'timer_sec must be an integer between 0 and 14400.'}), 400
        if timer_sec < 0 or timer_sec > 14400:
            return jsonify({'error': 'timer_sec must be between 0 and 14400.'}), 400

    page = ContentPage.query.get(page_id)
    if not page:
        return jsonify({'error': 'Page not found.'}), 404
    page_exp = Experiment.query.filter_by(id=page.experiment_id, institution_id=g.institution_id).first()
    if not page_exp:
        return jsonify({'error': 'Page not found.'}), 404
    if sess.experiment_id and page.experiment_id != sess.experiment_id:
        return jsonify({'error': 'Page does not belong to this session\'s experiment.'}), 400
    if not sess.experiment_id and g.role == 'instructor' and page_exp.instructor_id != g.user_id:
        _ss_ok = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == page_exp.subject_id,
            db.or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
        ).first() if page_exp.subject_id else None
        if not _ss_ok:
            return jsonify({'error': 'Access denied for this content page.'}), 403

    lps = _get_or_create_live_state(session_id, g.user_id)
    lps.current_page_id = page_id
    launched = list(lps.launched_page_ids or [])
    if page_id not in launched:
        launched.append(page_id)
    lps.launched_page_ids = launched
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(lps, 'launched_page_ids')
    lps.page_timer_ends_at = (
        datetime.utcnow() + timedelta(seconds=timer_sec)
        if timer_sec else None
    )
    db.session.commit()

    mode = sess.current_mode or 'briefing'
    lp_payload = {
        'page_id': page_id,
        'page_title': page.title,
        'mode': mode,
        'timer_ends_at': lps.page_timer_ends_at.isoformat() if lps.page_timer_ends_at else None,
    }
    socketio.emit('student_page_launched', lp_payload, room=f"session_{session_id}_students")
    try:
        from app.models.academic import SectionSubject as _LPSS, SectionStudent as _LPSSt
        _lp_ss = _LPSS.query.get(sess.section_subject_id) if sess.section_subject_id else None
        if _lp_ss:
            for (sid,) in db.session.query(_LPSSt.student_id).filter_by(section_id=_lp_ss.section_id).all():
                socketio.emit('student_page_launched', lp_payload, room=f"user_{sid}")
    except Exception:
        pass

    # Instructor-side confirmation
    socketio.emit('conductor_page_launched', {
        'page_id': page_id,
        'page_title': page.title,
        'mode': mode,
    }, room=f"session_{session_id}_instructor")

    return jsonify({'live_page_state': lps.to_dict()}), 200




@conductor_bp.route('/sessions/<session_id>/launch-exam', methods=['POST'])
@require_role('instructor', 'institution_admin')
def launch_exam(session_id):
    """Publish & push a subject Timed Exam live to all students in the active session."""
    from app.models.exam import Exam
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404
    if sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409
    data = request.get_json(silent=True) or {}
    exam_id = data.get('exam_id')
    if not exam_id:
        return jsonify({'error': 'exam_id is required'}), 400
    exam = Exam.query.filter_by(id=exam_id, institution_id=sess.institution_id).first()
    if not exam:
        return jsonify({'error': 'Exam not found'}), 404

    from app.models.academic import SectionSubject as _LESS_Check
    from app.models.experiment import Experiment as _ExpCheck
    _ss_check = _LESS_Check.query.get(sess.section_subject_id) if sess.section_subject_id else None
    _sess_subject_id = _ss_check.subject_id if _ss_check else None
    if not _sess_subject_id and sess.experiment_id:
        _exp_check = _ExpCheck.query.get(sess.experiment_id)
        _sess_subject_id = _exp_check.subject_id if _exp_check else None
    if not _sess_subject_id or str(exam.subject_id) != str(_sess_subject_id):
        return jsonify({'error': 'Exam does not belong to this session subject.'}), 403
    if getattr(exam, 'is_archived', False):
        return jsonify({'error': 'Cannot launch an archived exam.'}), 409
    if exam.questions.count() == 0:
        return jsonify({'error': 'Cannot launch an exam with no questions.', 'question_count': 0}), 400

    now = datetime.utcnow()
    exam.is_published = True
    if exam.available_from and exam.available_from > now:
        exam.available_from = now
    if exam.due_at and exam.due_at <= now:
        from datetime import timedelta
        exam.due_at = now + timedelta(minutes=(exam.duration_minutes or 30) + 15)

    lps = LivePageState.query.filter_by(session_id=session_id).first()
    if not lps:
        lps = LivePageState(session_id=session_id, updated_by=g.user_id)
        db.session.add(lps)
    lps.launched_exam_id = exam.id
    lps.updated_by = g.user_id
    lps.updated_at = now
    db.session.commit()

    payload = {
        'session_id': session_id,
        'exam_id': exam.id,
        'title': exam.title,
        'duration_minutes': exam.duration_minutes,
        'grace_seconds': getattr(exam, 'grace_seconds', 15) or 15,
        'url': f'/student/exams/{exam.id}',
    }
    try:
        from app.extensions import socketio
        socketio.emit('student_exam_launched', payload, room=f'session_{session_id}_students')
        socketio.emit('conductor_exam_launched', payload, room=f'session_{session_id}_instructor')
        from app.models.academic import SectionSubject as _LESS, SectionStudent as _LEST
        _ss = _LESS.query.get(sess.section_subject_id) if sess.section_subject_id else None
        if _ss:
            for (sid,) in db.session.query(_LEST.student_id).filter_by(section_id=_ss.section_id).all():
                socketio.emit('student_exam_launched', payload, room=f'user_{sid}')
    except Exception:
        pass
    return jsonify({'launched_exam': payload, 'live_page_state': lps.to_dict()}), 200

@conductor_bp.route('/sessions/<session_id>/launch-quiz', methods=['POST'])
@require_role('instructor', 'institution_admin')
def launch_quiz(session_id):
    """Push a quiz module live even if unpublished (session whitelist)."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404
    if sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409

    data = request.get_json() or {}
    module_id = data.get('module_id')
    module = ContentModule.query.get(module_id)
    if not module or module.module_type != 'quiz' or module.experiment_id != sess.experiment_id:
        return jsonify({'error': 'Quiz module not found for this session experiment.'}), 404

    lps = _get_or_create_live_state(session_id, g.user_id)
    lps.launched_quiz_module_id = module_id
    db.session.commit()

    lq_payload = {
        'module_id': module_id,
        'module_title': module.title,
    }
    socketio.emit('student_quiz_launched', lq_payload, room=f"session_{session_id}_students")
    socketio.emit('conductor_quiz_launched', lq_payload, room=f"session_{session_id}_instructor")
    try:
        from app.models.academic import SectionSubject as _LQSS, SectionStudent as _LQSSt
        _lq_ss = _LQSS.query.get(sess.section_subject_id) if sess.section_subject_id else None
        if _lq_ss:
            for (sid,) in db.session.query(_LQSSt.student_id).filter_by(section_id=_lq_ss.section_id).all():
                socketio.emit('student_quiz_launched', lq_payload, room=f"user_{sid}")
    except Exception:
        pass

    return jsonify({'live_page_state': lps.to_dict()}), 200


# ══════════════════════════════════════════════════════════════════════════════
# Live Control — proctor override (D-Proctor), force-submit, broadcast
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/set-proctor', methods=['POST'])
@require_role('instructor', 'institution_admin')
def set_proctor(session_id):
    """Flip a granular proctoring control, per page, mid-session.
    Persists to ProctorPolicy and relays the new rules to students."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404
    if sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409

    data = request.get_json() or {}
    page_id = data.get('page_id')   # optional — NULL = session-wide
    if page_id is not None:
        if not isinstance(page_id, str) or not sess.experiment_id or not ContentPage.query.filter_by(id=page_id, experiment_id=sess.experiment_id).first():
            return jsonify({'error': 'Page not found for this session.'}), 404
    allowed_keys = {
        'lockdown_fullscreen', 'block_copy_paste', 'block_tab_switch',
        'plagiarism_scan', 'focus_ml', 'webcam_required',
    }
    changes = {k: bool(v) for k, v in data.items() if k in allowed_keys}
    if not changes:
        return jsonify({'error': 'No proctor settings provided.'}), 400

    pol = ProctorPolicy.query.filter_by(
        session_id=session_id, page_id=page_id).first()
    if not pol:
        pol = ProctorPolicy(session_id=session_id, page_id=page_id)
        db.session.add(pol)
    for k, v in changes.items():
        setattr(pol, k, v)

    # The Focus ML switch is not just a UI preference: it decides whether the
    # behavioural pipeline runs at all. Keep the session-level flag (which the
    # socket handler and the student both read) in step with the policy, or the
    # instructor sees focus scores for monitoring they switched off.
    if 'focus_ml' in changes:
        sess.focus_ml_enabled = changes['focus_ml']
    if 'lockdown_fullscreen' in changes:
        sess.lockdown_enabled = changes['lockdown_fullscreen']
    db.session.commit()

    policy = pol.to_dict()
    payload = {
        'policy': policy,
        'page_id': page_id,
        'focus_ml_enabled': bool(sess.focus_ml_enabled),
        'lockdown_enabled': bool(sess.lockdown_enabled),
    }
    socketio.emit('proctor_policy_updated', payload, room=f"session_{session_id}_students")
    try:
        from app.models.academic import SectionSubject as _PPSS, SectionStudent as _PPSSt
        _pp_ss = _PPSS.query.get(sess.section_subject_id) if sess.section_subject_id else None
        if _pp_ss:
            for (sid,) in db.session.query(_PPSSt.student_id).filter_by(section_id=_pp_ss.section_id).all():
                socketio.emit('proctor_policy_updated', payload, room=f"user_{sid}")
    except Exception:
        pass

    return jsonify({'policy': policy, 'page_id': page_id}), 200


@conductor_bp.route('/sessions/<session_id>/force-submit', methods=['POST'])
@require_role('instructor', 'institution_admin')
def force_submit(session_id):
    """Force-submit a single student or all students."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404
    if sess.status != 'active':
        return jsonify({'error': 'Session is not active.'}), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    student_id = data.get('student_id')
    if student_id is not None and not isinstance(student_id, str):
        return jsonify({'error': 'student_id must be a string.'}), 400
    # A force-submit is not the end of the session; saying it is confuses the
    # student about whether they can keep working.
    raw_reason = data.get('reason')
    reason = raw_reason if isinstance(raw_reason, str) and raw_reason.strip() else 'The instructor submitted your work'

    payload = {'reason': reason, 'timestamp': datetime.utcnow().isoformat()}

    # Who is this for?  Resolve the roster so the order can be delivered to each
    # student's own room as well as the session room, and so it can be recorded
    # against them (a missed socket event must not mean a missed submission).
    from app.models.academic import SectionSubject, SectionStudent
    ss = SectionSubject.query.get(sess.section_subject_id)
    targets = []
    if student_id:
        stu = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
        if not stu:
            return jsonify({'error': 'Student not found.'}), 404
        if not ss or not SectionStudent.query.filter_by(section_id=ss.section_id, student_id=student_id).first():
            return jsonify({'error': 'Student is not enrolled in this session.'}), 403
        targets = [student_id]
    elif ss:
        targets = [e.student_id for e in
                   SectionStudent.query.filter_by(section_id=ss.section_id).all()]

    from app.models.proctor_event import ProctorEvent
    for tid in targets:
        db.session.add(ProctorEvent(
            institution_id=sess.institution_id,
            session_id=session_id,
            student_id=tid,
            event_type='force_submit',
            severity='low',
            payload={'reason': reason,
                     'target': student_id or 'all',
                     'by': g.user_id},
        ))
    db.session.commit()

    if student_id:
        socketio.emit('force_submission', payload, room=f"student_{student_id}")
        socketio.emit('force_submission', payload, room=f"user_{student_id}")
    else:
        socketio.emit('force_submission', payload, room=f"session_{session_id}_students")
        for tid in targets:
            socketio.emit('force_submission', payload, room=f"user_{tid}")

    from app.models.submission import CodeAttempt
    from app.models.session import SessionAttendance

    final_by_student = {}
    if targets and sess.experiment_id:
        for att in CodeAttempt.query.filter(
            CodeAttempt.session_id == session_id,
            CodeAttempt.experiment_id == sess.experiment_id,
            CodeAttempt.student_id.in_(targets),
            CodeAttempt.is_final_submission.is_(True),
        ).order_by(CodeAttempt.submitted_at.desc()).all():
            final_by_student.setdefault(att.student_id, att.id)

    joined_sids = set()
    if targets:
        for sa in SessionAttendance.query.filter(
            SessionAttendance.session_id == session_id,
            SessionAttendance.student_id.in_(targets),
            SessionAttendance.joined_at.isnot(None),
        ).all():
            joined_sids.add(sa.student_id)

    outcomes = []
    already_submitted_count = 0
    pending_client_count = 0
    offline_count = 0
    for tid in targets:
        if tid in final_by_student:
            already_submitted_count += 1
            outcomes.append({'student_id': tid, 'status': 'already_submitted', 'attempt_id': final_by_student[tid]})
        elif tid in joined_sids:
            pending_client_count += 1
            outcomes.append({'student_id': tid, 'status': 'requested', 'attempt_id': None})
        else:
            offline_count += 1
            outcomes.append({'student_id': tid, 'status': 'offline', 'attempt_id': None})

    return jsonify({
        'ok': True,
        'target': student_id or 'all',
        'requested_count': len(targets),
        'delivered_to': already_submitted_count + pending_client_count,
        'already_submitted_count': already_submitted_count,
        'pending_client_count': pending_client_count,
        'offline_count': offline_count,
        'outcomes': outcomes,
    }), 200


@conductor_bp.route('/sessions/<session_id>/broadcast', methods=['POST'])
@require_role('instructor', 'institution_admin')
def broadcast(session_id):
    """Instructor broadcast to all students + persist a chat message."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'JSON body must be an object.'}), 400
    raw_message = data.get('message')
    if not isinstance(raw_message, str) or not raw_message.strip():
        return jsonify({'error': 'Message must be a non-empty string.'}), 400
    message = raw_message.strip()

    chat = ChatMessage(session_id=session_id, from_id=g.user_id, to_id=None, text=message)
    db.session.add(chat)
    db.session.commit()

    instr = User.query.get(g.user_id)
    sender_name = instr.full_name if instr else 'Instructor'

    socketio.emit('instructor_message', {
        'message': message,
        'from': sender_name,        'timestamp': datetime.utcnow().isoformat(),
    }, room=f"session_{session_id}_students")

    # The instructor's own log and student chat logs must show this broadcast
    payload = chat.to_dict()
    payload['from_name'] = sender_name
    socketio.emit('chat_message', payload, room=f"session_{session_id}_students")
    socketio.emit('chat_message', payload, room=f"session_{session_id}_instructor")

    # Belt and braces: the session room only works if the student's socket joined
    # it. Their personal room is joined at connect, so a broadcast still lands
    # after a reconnect or a late join.
    from app.models.academic import SectionSubject, SectionStudent
    ss = SectionSubject.query.get(sess.section_subject_id)
    if ss:
        for e in SectionStudent.query.filter_by(section_id=ss.section_id).all():
            socketio.emit('instructor_message', {
                'message': message,
                'from': sender_name,
                'timestamp': datetime.utcnow().isoformat(),
            }, room=f"user_{e.student_id}")
            socketio.emit('chat_message', payload, room=f"user_{e.student_id}")

    return jsonify({'message': payload}), 200


# ══════════════════════════════════════════════════════════════════════════════
# SPARK — checkpoint override (D-S1 authoritative)
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/checkpoints/<checkpoint_id>/override', methods=['POST'])
@require_role('instructor', 'institution_admin')
def checkpoint_override(session_id, checkpoint_id):
    """Instructor manually passes/fails a student's checkpoint.
    Authoritative — overrides any self-report or execution verdict."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    student_id = data.get('student_id')
    status = data.get('status')   # manual_pass | manual_fail
    if not isinstance(student_id, str) or not student_id.strip():
        return jsonify({'error': 'student_id is required.'}), 400
    if status not in ('manual_pass', 'manual_fail'):
        return jsonify({'error': 'Status must be manual_pass or manual_fail.'}), 400

    stu = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not stu:
        return jsonify({'error': 'Student not found.'}), 404
    from app.models.academic import SectionSubject as _CoSS, SectionStudent as _CoSSt
    _co_ss = _CoSS.query.get(sess.section_subject_id)
    if not _co_ss or not _CoSSt.query.filter_by(section_id=_co_ss.section_id, student_id=student_id).first():
        return jsonify({'error': 'Student is not enrolled in this session.'}), 403
    cp_obj = Checkpoint.query.get(checkpoint_id)
    if not sess.experiment_id or not cp_obj or cp_obj.experiment_id != sess.experiment_id:
        return jsonify({'error': 'Checkpoint not found for this session.'}), 404

    progress = CheckpointProgress.query.filter_by(
        session_id=session_id, student_id=student_id, checkpoint_id=checkpoint_id).first()
    if not progress:
        progress = CheckpointProgress(
            session_id=session_id, student_id=student_id, checkpoint_id=checkpoint_id)
        db.session.add(progress)
    progress.status = status
    progress.passed_at = datetime.utcnow() if status == 'manual_pass' else None
    progress.last_signal_at = datetime.utcnow()
    db.session.commit()

    # Relay to instructor grid + student
    payload = {
        'checkpoint_id': checkpoint_id,
        'student_id': student_id,
        'status': status,
    }
    socketio.emit('checkpoint_update', payload, room=f"session_{session_id}_instructor")
    socketio.emit('my_checkpoint_update', payload, room=f"student_{student_id}")

    return jsonify(payload), 200


# ══════════════════════════════════════════════════════════════════════════════
# Live chat (D13) — instructor broadcasts & 1:1, student->instructor only
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/chat', methods=['GET'])
@require_role('instructor', 'institution_admin', 'student')
def get_chat(session_id):
    """Fetch missed chat messages since ?since=<iso-ts> (late-join)."""
    sess = LabSession.query.get(session_id)
    if not sess or not g.institution_id or sess.institution_id != g.institution_id:
        return jsonify({'error': 'Session not found.'}), 404
    if g.role == 'student':
        ss = SectionSubject.query.get(sess.section_subject_id) if sess.section_subject_id else None
        enrolled = SectionStudent.query.filter_by(section_id=ss.section_id, student_id=g.user_id).first() if ss else None
        if not enrolled:
            return jsonify({'error': 'You are not enrolled in this session.'}), 403
    elif g.role == 'instructor':
        from app.instructor.routes import _require_instructor_session
        if not _require_instructor_session(session_id):
            return jsonify({'error': 'Session not found.'}), 404
    since = request.args.get('since')
    q = ChatMessage.query.filter_by(session_id=session_id)
    if g.role == 'student':
        from sqlalchemy import or_ as _or
        q = q.filter(_or(ChatMessage.to_id.is_(None), ChatMessage.to_id == g.user_id, ChatMessage.from_id == g.user_id))
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
            q = q.filter(ChatMessage.at > since_dt)
        except ValueError:
            pass
    rows = q.order_by(ChatMessage.at.asc()).limit(200).all()
    user_ids = set()
    for c in rows:
        if c.from_id:
            user_ids.add(c.from_id)
        if c.to_id:
            user_ids.add(c.to_id)
    users = User.query.filter(User.id.in_(list(user_ids))).all() if user_ids else []
    name_map = {u.id: u.full_name for u in users}
    res = []
    for c in rows:
        d = c.to_dict()
        d['from_name'] = name_map.get(c.from_id, 'User')
        if c.to_id:
            d['to_name'] = name_map.get(c.to_id, 'User')
        res.append(d)
    return jsonify({'messages': res}), 200


@conductor_bp.route('/sessions/<session_id>/chat', methods=['POST'])
@require_role('instructor', 'institution_admin', 'student')
def send_chat(session_id):
    """Send a chat message. Students may message the group (to_id null) or instructor;
    instructors may broadcast (to_id null) or message one student."""
    data = request.get_json() or {}
    text = (data.get('text') or '').strip()
    to_id = data.get('to_id')
    if not text:
        return jsonify({'error': 'Message is empty.'}), 400

    role = getattr(g, 'role', None)

    # Verify session exists AND belongs to the sender's institution
    sess = LabSession.query.get(session_id)
    if not sess:
        return jsonify({'error': 'Session not found.'}), 404
    if not g.institution_id or getattr(sess, 'institution_id', None) != g.institution_id:
        return jsonify({'error': 'Session not found.'}), 404

    # Students may only chat inside a live session they attend.
    if role == 'student':
        ss_obj = SectionSubject.query.get(sess.section_subject_id) if sess.section_subject_id else None
        enrolled = SectionStudent.query.filter_by(
            section_id=ss_obj.section_id,
            student_id=g.user_id,
        ).first() if ss_obj else None
        if not enrolled:
            return jsonify({'error': 'You are not enrolled in this session.'}), 403
    elif role == 'instructor':
        if not _require_my_session(session_id):
            return jsonify({'error': 'Forbidden: not assigned to this session.'}), 403

    if role == 'student':
        # If student specified a target (direct chat with instructor), resolve instructor ID
        if to_id:
            ss = SectionSubject.query.get(sess.section_subject_id) if sess.section_subject_id else None
            if not ss or not ss.instructor_id:
                return jsonify({'error': 'Instructor not found for this session.'}), 400
            to_id = ss.instructor_id
        else:
            to_id = None
    else:
        # Instructor can broadcast (to_id is None) or target an enrolled student in this tenant
        if to_id:
            if not isinstance(to_id, str):
                return jsonify({'error': 'Invalid recipient id.'}), 400
            _target_u = User.query.filter_by(id=to_id, institution_id=g.institution_id).first()
            if not _target_u:
                return jsonify({'error': 'Recipient not found in this institution.'}), 404
            _ss_chat = SectionSubject.query.get(sess.section_subject_id)
            if _ss_chat and not SectionStudent.query.filter_by(section_id=_ss_chat.section_id, student_id=to_id).first():
                return jsonify({'error': 'Recipient is not enrolled in this session.'}), 403
        else:
            to_id = None

    chat = ChatMessage(session_id=session_id, from_id=g.user_id, to_id=to_id, text=text)
    db.session.add(chat)
    db.session.commit()

    payload = chat.to_dict()
    sender = User.query.get(g.user_id)
    payload['from_name'] = sender.full_name if sender else ''
    # Include the recipient's name for 1:1 DMs so the UI can label the thread.
    if to_id:
        recipient = User.query.filter_by(id=to_id, institution_id=g.institution_id).first()
        payload['to_name'] = recipient.full_name if recipient else ''

    if not to_id:
        # Group broadcast: send to both student room and instructor room
        socketio.emit('chat_message', payload, room=f"session_{session_id}_students")
        socketio.emit('chat_message', payload, room=f"session_{session_id}_instructor")
    else:
        # Direct 1:1 message
        socketio.emit('chat_message', payload, room=f"student_{to_id}")
        socketio.emit('chat_message', payload, room=f"student_{g.user_id}")
        socketio.emit('chat_message', payload, room=f"session_{session_id}_instructor")

    return jsonify({'message': payload}), 200


# ══════════════════════════════════════════════════════════════════════════════
# Code snapshot (D-S5) — on-demand read-only editor state
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/student-code/<student_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def student_code_snapshot(session_id, student_id):
    """Return the latest CodeVersion for a student in this session (read-only)."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    stu = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not stu:
        return jsonify({'error': 'Student not found.'}), 404
    from app.models.academic import SectionSubject as _ScSS, SectionStudent as _ScSSt
    _sc_ss = _ScSS.query.get(sess.section_subject_id)
    if _sc_ss and not _ScSSt.query.filter_by(section_id=_sc_ss.section_id, student_id=student_id).first():
        return jsonify({'error': 'Student is not enrolled in this session.'}), 403

    version = CodeVersion.query.filter_by(
        session_id=session_id, student_id=student_id
    ).order_by(CodeVersion.saved_at.desc()).first()

    if version:
        return jsonify({
            'student_id': student_id,
            'student_name': stu.full_name,
            'files': version.files,
            'saved_at': version.saved_at.isoformat() if version.saved_at else None,
            'version_number': version.version_number,
            'save_type': version.save_type,
            'source': 'code_version',
        }), 200

    # Fallback to latest CodeAttempt (prefer this session, then experiment)
    attempt = (
        CodeAttempt.query.filter_by(session_id=session_id, student_id=student_id)
        .order_by(CodeAttempt.submitted_at.desc()).first()
        or CodeAttempt.query.filter_by(experiment_id=sess.experiment_id, student_id=student_id)
        .order_by(CodeAttempt.submitted_at.desc()).first()
    )
    if not attempt:
        return jsonify({'error': 'No code saved yet for this student.'}), 404

    return jsonify({
        'student_id': student_id,
        'student_name': stu.full_name,
        'files': attempt.files or {},
        'language': attempt.language,
        'saved_at': attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        'version_number': attempt.attempt_number,
        'save_type': 'final_submission' if attempt.is_final_submission else 'attempt',
        'test_cases_passed': attempt.test_cases_passed,
        'test_cases_total': attempt.test_cases_total,
        'weighted_score': attempt.weighted_score,
        'source': 'code_attempt',
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# Student detail — full per-student dossier for the Conductor "View" page
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/student/<student_id>/detail', methods=['GET'])
@require_role('instructor', 'institution_admin')
def student_detail(session_id, student_id):
    """Everything the Student Details page shows: identity, focus timeline,
    checkpoints, quiz/assignment grades, code executions, submissions,
    proctor breakdown, files, and the latest code snapshot."""
    sess = _require_my_session(session_id)
    if not sess:
        return jsonify({'error': 'Session not found or not assigned to you.'}), 404

    stu = User.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not stu:
        return jsonify({'error': 'Student not found.'}), 404
    from app.models.academic import SectionSubject as _SdSS, SectionStudent as _SdSSt
    _sd_ss = _SdSS.query.get(sess.section_subject_id)
    if _sd_ss and not _SdSSt.query.filter_by(section_id=_sd_ss.section_id, student_id=student_id).first():
        return jsonify({'error': 'Student is not enrolled in this session.'}), 403

    exp_id = sess.experiment_id
    from app.models.knowledge import FocusScore
    from app.models.proctor_event import ProctorEvent
    from app.models.grading import Grade
    from app.models.experiment import ContentModule, ContentProgress

    # ── Focus timeline (this session, chronological) ───────────────────────
    focus_rows = FocusScore.query.filter_by(
        session_id=session_id, student_id=student_id
    ).order_by(FocusScore.recorded_at.asc()).all()
    focus_timeline = [
        {'at': f.recorded_at.isoformat() if f.recorded_at else None, 'score': f.focus_score}
        for f in focus_rows if f.focus_score is not None
    ]
    latest_focus = focus_timeline[-1]['score'] if focus_timeline else None

    # ── Checkpoints (with this student's status) ───────────────────────────
    checkpoints = []
    verified_count = 0
    if exp_id:
        cps = Checkpoint.query.filter_by(experiment_id=exp_id).order_by(Checkpoint.order).all()
        prog = {
            p.checkpoint_id: p for p in CheckpointProgress.query.filter_by(
                session_id=session_id, student_id=student_id).all()
        }
        for cp in cps:
            p = prog.get(cp.id)
            status = p.status if p else 'pending'
            if status in ('verified', 'manual_pass'):
                verified_count += 1
            checkpoints.append({
                'id': cp.id, 'order': cp.order, 'title': cp.title, 'status': status,
                'passed_at': p.passed_at.isoformat() if (p and p.passed_at) else None,
            })

    # ── Code attempts (executions + final submissions) ─────────────────────
    attempts = CodeAttempt.query.filter_by(
        session_id=session_id, student_id=student_id
    ).order_by(CodeAttempt.submitted_at.desc()).all() if exp_id else []
    exec_count = len(attempts)
    finals = [a for a in attempts if a.is_final_submission]

    # ── Grade (quiz + assignment scores) ───────────────────────────────────
    grade = Grade.query.filter_by(
        student_id=student_id, experiment_id=exp_id, session_id=session_id
    ).first() if exp_id else None

    # ── Quiz progress (best score across quiz modules of this experiment) ──
    quiz_status, quiz_score = 'not_started', None
    if exp_id:
        quiz_mods = ContentModule.query.filter_by(experiment_id=exp_id, module_type='quiz').all()
        quiz_ids = [m.id for m in quiz_mods]
        if quiz_ids:
            qps = ContentProgress.query.filter(
                ContentProgress.module_id.in_(quiz_ids),
                ContentProgress.student_id == student_id,
            ).all()
            scored = [p.score for p in qps if p.score is not None]
            if scored:
                quiz_score = round(max(scored), 1)
                quiz_status = 'submitted'

    assign_status = 'submitted' if finals else ('in_progress' if attempts else 'not_started')
    assign_score = None
    if finals:
        best = max((a.test_cases_passed / a.test_cases_total * 100 if a.test_cases_total else 0) for a in finals)
        assign_score = round(best, 1)

    # ── Proctor event breakdown ────────────────────────────────────────────
    from collections import defaultdict
    pe_counts = defaultdict(int)
    for pe in ProctorEvent.query.filter_by(session_id=session_id, student_id=student_id).all():
        pe_counts[pe.event_type] += 1

    # ── Submissions list (quiz/assignment/code rows with full details) ───
    submissions = []
    if exp_id:
        quiz_mods = ContentModule.query.filter_by(experiment_id=exp_id, module_type='quiz').all()
        for qmod in quiz_mods:
            qp = ContentProgress.query.filter_by(module_id=qmod.id, student_id=student_id).first()
            if qp and (qp.completed or qp.score is not None or qp.answers):
                questions_data = []
                cdata = qmod.content_data or {}
                raw_questions = cdata.get('questions', [])
                student_answers = qp.answers or {}
                for idx, q in enumerate(raw_questions):
                    qid = str(q.get('id', idx))
                    user_ans = student_answers.get(qid, {})
                    chosen = user_ans.get('answer') if isinstance(user_ans, dict) else user_ans
                    is_correct = user_ans.get('correct') if isinstance(user_ans, dict) else None
                    questions_data.append({
                        'id': qid,
                        'question': q.get('question', q.get('title', f'Question {idx + 1}')),
                        'options': q.get('options', []),
                        'selected': chosen,
                        'correct_answer': q.get('correct_answer'),
                        'is_correct': is_correct if is_correct is not None else (chosen == q.get('correct_answer')),
                        'explanation': q.get('explanation', ''),
                    })

                submissions.append({
                    'id': f'quiz-{qp.module_id}',
                    'type': 'Quiz',
                    'title': qmod.title or 'Concept Quiz',
                    'status': 'graded' if qp.score is not None else 'submitted',
                    'score': round(qp.score, 1) if qp.score is not None else None,
                    'at': qp.completed_at.isoformat() if qp.completed_at else (qp.last_attempt_at.isoformat() if qp.last_attempt_at else None),
                    'questions': questions_data,
                    'total_questions': len(raw_questions),
                })

    if not any(s['type'] == 'Quiz' for s in submissions) and grade and grade.quiz_grade is not None:
        submissions.insert(0, {
            'id': 'quiz-grade',
            'type': 'Quiz',
            'title': 'Pre-Lab Quiz',
            'status': 'graded',
            'score': grade.quiz_grade,
            'at': grade.graded_at.isoformat() if grade.graded_at else None,
            'questions': [],
            'total_questions': 0,
        })

    attempts_to_show = finals[:10] if finals else attempts[:5]
    for a in attempts_to_show:
        submissions.append({
            'id': a.id,
            'type': 'Assignment' if a.is_final_submission else 'Execution',
            'title': f'Attempt #{a.attempt_number}' + (' (Final)' if a.is_final_submission else ''),
            'status': 'submitted',
            'score': (round(a.test_cases_passed / a.test_cases_total * 100, 1) if a.test_cases_total else None),
            'at': a.submitted_at.isoformat() if a.submitted_at else None,
            'tests': f'{a.test_cases_passed or 0}/{a.test_cases_total or 0}',
            'language': a.language,
            'compile_status': a.compile_status,
            'compile_output': a.compile_output,
            'stdout': a.stdout,
            'stderr': a.stderr,
            'files': a.files,
            'execution_time_ms': a.execution_time_ms,
            'loc': a.loc,
            'quality_grade': a.quality_grade,
        })

    # ── Latest code snapshot / files ───────────────────────────────────────
    version = CodeVersion.query.filter_by(
        session_id=session_id, student_id=student_id
    ).order_by(CodeVersion.saved_at.desc()).first()

    # ── Attendance / activity ──────────────────────────────────────────────
    att = SessionAttendance.query.filter_by(session_id=session_id, student_id=student_id).first()
    att_status = att.status if att else 'not_joined'
    if att and (att.joined_at or att.status in ('present', 'joined')):
        att_status = 'present'
    elif focus_timeline or attempts:
        att_status = 'present'

    return jsonify({
        'student': {
            'id': stu.id, 'full_name': stu.full_name, 'roll_number': stu.roll_number,
            'email': stu.email,
        },
        'attendance_status': att_status,
        'joined_at': att.joined_at.isoformat() if (att and att.joined_at) else None,
        'total_time_sec': att.total_time_seconds if att else 0,
        'focus_score': latest_focus,
        'focus_timeline': focus_timeline,
        'checkpoints': checkpoints,
        'checkpoints_done': verified_count,
        'checkpoints_total': len(checkpoints),
        'code_executions': exec_count,
        'last_attempt_at': attempts[0].submitted_at.isoformat() if (attempts and attempts[0].submitted_at) else None,
        'quiz_status': quiz_status,
        'quiz_score': quiz_score,
        'assignment_status': assign_status,
        'assignment_score': assign_score,
        'final_grade': grade.final_grade if grade else None,
        'proctor_events': {
            'tab_switch': pe_counts.get('tab_switch', 0),
            'fullscreen_exit': pe_counts.get('fullscreen_exit', 0),
            'copy_paste': pe_counts.get('copy_paste', 0) + pe_counts.get('paste', 0) + pe_counts.get('cut', 0),
            'lockdown_violation': pe_counts.get('lockdown_violation', 0),
            'total': sum(pe_counts.values()),
        },
        'submissions': submissions,
        'latest_code': {
            'files': version.files if version else None,
            'saved_at': version.saved_at.isoformat() if (version and version.saved_at) else None,
            'save_type': version.save_type if version else None,
        },
        'experiment': {'id': exp_id, 'title': (Experiment.query.get(exp_id).title if exp_id else None)},
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# Grade finalization (D3) — quiz grade population + final blend recompute
# ══════════════════════════════════════════════════════════════════════════════

@conductor_bp.route('/sessions/<session_id>/finalize-grades', methods=['POST'])
@require_role('instructor', 'institution_admin')
def finalize_grades(session_id):
    """Recompute grades for every (student, experiment) in this session.
    quiz_grade = best QuizAttempt score % across modules; then calculate_final()
    using the experiment rubric (including quiz weight). Idempotent."""
    sess = _require_my_session(session_id)
    if not sess or not sess.experiment_id:
        return jsonify({'error': 'Session has no experiment to grade.'}), 400

    updated, count, ungraded = _finalize_grades_core(sess)
    return jsonify({
        'updated': updated,
        'count': count,
        'ungraded': ungraded,
        'ungraded_count': len(ungraded),
    }), 200


def _finalize_grades_core(sess):
    """Grade finalization shared by the HTTP route and the session-end
    background worker (D3: mode → ended triggers this automatically)."""
    exp = Experiment.query.get(sess.experiment_id)
    session_id = sess.id
    if not exp:
        return [], 0, []

    # Students who attended or submitted in this session
    attempts = CodeAttempt.query.filter(
        CodeAttempt.session_id == session_id,
        CodeAttempt.experiment_id == exp.id,
    ).all()
    student_ids = {a.student_id for a in attempts}
    attendance = SessionAttendance.query.filter_by(session_id=session_id).all()
    student_ids |= {a.student_id for a in attendance if a.status != 'absent'}

    from app.services.grading_service import sync_student_experiment_grade
    updated = []
    ungraded = []
    for sid in student_ids:
        grade = sync_student_experiment_grade(sid, exp.id, session_id=session_id)
        if grade and grade.final_grade is not None:
            updated.append({
                'student_id': sid,
                'auto_grade': grade.auto_grade,
                'quiz_grade': grade.quiz_grade,
                'quality_grade': grade.code_quality_grade,
                'final_grade': grade.final_grade,
            })
        else:
            # Nothing earned yet — report it rather than recording a 0.
            ungraded.append(sid)

    return updated, len(updated), ungraded


def _spawn_finalize_worker(session_id):
    """D3 — on session end, grade finalization runs in the background so the
    HTTP response returns immediately. Separate app context, like the report
    worker; failures are logged, never raised into the request."""
    def _worker():
        from app import create_app
        worker_app = create_app()
        with worker_app.app_context():
            try:
                sess = db.session.get(LabSession, session_id)
                if sess and sess.experiment_id:
                    _finalize_grades_core(sess)
            except Exception as exc:
                db.session.rollback()
                logging.getLogger(__name__).warning(
                    '[conductor] auto-finalize failed for session %s: %s',
                    session_id, exc)

    threading.Thread(target=_worker, daemon=True).start()
