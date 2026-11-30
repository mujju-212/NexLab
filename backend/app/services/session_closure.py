"""Unified, idempotent LabSession closure service.

Single source of truth for ending a live lab session across:
  1. Timer auto-end (`app/jobs.py:_auto_end_expired_sessions`)
  2. Manual instructor End (`app/instructor/routes.py:end_session`)
  3. Conductor mode transition to 'ended' (`app/instructor/conductor.py:set_mode`)
"""

import logging
from datetime import datetime, timedelta

from app.extensions import db

logger = logging.getLogger(__name__)


def _emit_session_ended(session, from_mode='briefing', reason=''):
    """Broadcast terminal session_mode_changed + session_ended to session and personal rooms."""
    try:
        from app.extensions import socketio
        from app.models.academic import SectionSubject, SectionStudent

        session_id = session.id
        mode_payload = {
            'mode': 'ended',
            'rules': {
                'code': 'read_only',
                'quiz': 'locked',
                'submit': False,
                'proctor': 'off',
                'label': 'Ended',
            },
            'from': from_mode,
            'reason': reason,
        }
        ended_payload = {
            'session_id': session_id,
            'message': 'Session has ended. Please submit if you have not already.',
        }

        socketio.emit('session_mode_changed', mode_payload, room=f'session_{session_id}_students')
        socketio.emit('session_ended', ended_payload, room=f'session_{session_id}_students')

        ss = SectionSubject.query.get(session.section_subject_id) if session.section_subject_id else None
        if ss:
            students = SectionStudent.query.filter_by(section_id=ss.section_id).all()
            for enrollment in students:
                socketio.emit('session_mode_changed', mode_payload, room=f'user_{enrollment.student_id}')
                socketio.emit('session_ended', {
                    'session_id': session_id,
                    'message': 'Session has ended.',
                }, room=f'user_{enrollment.student_id}')
    except Exception as exc:
        logger.warning('[session_closure] socket emit failed for %s: %s', session.id, exc)


def _trigger_post_session_jobs_safe(session):
    """Best-effort post-session jobs without failing session closure."""
    try:
        from app.jobs import _trigger_post_session_jobs
        _trigger_post_session_jobs(session)
    except Exception as exc:
        logger.warning('[session_closure] post-session job trigger failed for %s: %s', session.id, exc)


def finalize_session_close(
    session,
    *,
    ended_at=None,
    reason: str = '',
    actor_id: str = None,
    emit_sockets: bool = True,
    record_transition: bool = True,
) -> dict:
    """Idempotently close a LabSession and finalize attendance + grades.

    Safe to invoke repeatedly from timer auto-end, manual /end, or conductor mode='ended'.
    """
    from app.models.conductor import SessionModeTransition
    from app.models.session import LabSession
    from app.instructor.routes import _finalize_attendance, _finalize_session_grades

    locked_session = LabSession.query.filter_by(id=session.id).with_for_update().first()
    if locked_session is not None:
        session = locked_session

    if session.status == 'ended':
        return {
            'status': 'ended',
            'already_ended': True,
            'grades_finalized': True,
            'ended_at': session.ended_at.isoformat() if session.ended_at else None,
        }

    already_ended = False
    from_mode = session.current_mode or 'briefing'

    if not already_ended:
        session.status = 'ended'
        session.current_mode = 'ended'
        if session.ended_at is None:
            session.ended_at = ended_at or datetime.utcnow()
        if record_transition and actor_id and from_mode != 'ended':
            db.session.add(SessionModeTransition(
                session_id=session.id,
                from_mode=from_mode,
                to_mode='ended',
                actor_id=actor_id,
                reason=reason,
            ))

    # Finalize attendance and persist session terminal state FIRST so a downstream
    # grade sync failure can never roll back session closure.
    _finalize_attendance(session.id)
    db.session.commit()

    grades_finalized = True
    try:
        with db.session.begin_nested():
            _finalize_session_grades(session.id, session.experiment_id, commit=False)
        db.session.commit()
    except Exception as exc:
        grades_finalized = False
        db.session.rollback()
        logger.warning('[session_closure] grade finalization failed for %s: %s', session.id, exc)

    if not already_ended:
        _trigger_post_session_jobs_safe(session)
        if emit_sockets:
            _emit_session_ended(session, from_mode=from_mode, reason=reason)

    return {
        'status': 'ended',
        'already_ended': already_ended,
        'grades_finalized': grades_finalized,
        'ended_at': session.ended_at.isoformat() if session.ended_at else None,
    }
