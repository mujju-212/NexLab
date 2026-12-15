"""
Instructor Co-Pilot Full Tool Suite & Hardened Bug-Fix Overrides
(`backend/app/ai/instructor_copilot_tools.py`).

Exports:
  - `_get_instructor_scope(instructor_id, institution_id)`
  - `FIXED_INSTRUCTOR_OVERRIDES`: dict of bug-fixed replacements for `role_tools.py`:
      - `autonomous_grant_extension_or_intervention`
      - `instructor_get_student_360`
      - `autonomous_bulk_autograde`
      - `autonomous_live_session_conductor`
      - `autonomous_schedule_sessions`
      - `instructor_get_section_analytics`
      - `instructor_get_common_errors`
  - `EXTRA_INSTRUCTOR_TOOLS`: dict matching `role_tools.py` tuple format
    `(callable, description, 'both')`:
      - `instructor_manage_rubrics`
      - `instructor_deep_analytics`
      - `instructor_generate_gradebook_report`
      - `instructor_review_student_submission`
"""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import os
import re
from collections import defaultdict


def _safe_float(value, default=None):
    if value is None or isinstance(value, bool):
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return num if math.isfinite(num) else default


def _safe_int(value, default=0, *, min_val=None, max_val=None):
    f = _safe_float(value, default=None)
    num = default if f is None else int(f)
    if min_val is not None:
        num = max(min_val, num)
    if max_val is not None:
        num = min(max_val, num)
    return num
from datetime import date, datetime, timedelta
from typing import Any

from flask import g
from sqlalchemy import func, or_

from app.extensions import db
from app.institution.audit import write_audit
from app.models.academic import Section, SectionStudent, SectionSubject
from app.models.conductor import SessionModeTransition
from app.models.enhancements import SessionPoll
from app.models.experiment import Experiment, TestCase
from app.models.feedback import Notification
from app.models.grading import Grade, HintLog
from app.models.intervention import Extension, Intervention
from app.models.knowledge import ConceptMastery, StudentRanking
from app.models.planner import RecurringPlan
from app.models.proctor_event import ProctorEvent
from app.models.session import LabSession, SessionAttendance
from app.models.subject import Subject
from app.models.submission import CodeAttempt, CodeVersion
from app.models.user import User

log = logging.getLogger(__name__)


class InstructorToolError(ValueError):
    """Raised when an instructor co-pilot tool fails validation or tenant/scope checks."""


# ══════════════════════════════════════════════════════════════════════════════
# SHARED HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _get_instructor_scope(instructor_id: Any, institution_id: Any) -> tuple[list[str], list[str], list[str]]:
    """Return `(section_subject_ids, section_ids, subject_ids)` strictly scoped
    to the instructor's assigned `SectionSubject` rows within `institution_id`.
    """
    if not instructor_id or not institution_id:
        return [], [], []
    rows = SectionSubject.query.filter(
        SectionSubject.institution_id == institution_id,
        or_(
            SectionSubject.instructor_id == instructor_id,
            SectionSubject.co_instructor_id == instructor_id,
        ),
    ).all()
    ss_ids = [r.id for r in rows if r.id]
    sec_ids = list({r.section_id for r in rows if r.section_id})
    subj_ids = list({r.subject_id for r in rows if r.subject_id})
    return ss_ids, sec_ids, subj_ids


def _require_instructor_context() -> tuple[str, str, str]:
    uid = getattr(g, 'user_id', None)
    role = (getattr(g, 'role', '') or '').lower()
    iid = getattr(g, 'institution_id', None)
    if not uid or not iid:
        raise InstructorToolError('Authenticated institution context is required.')
    if role not in ('instructor', 'institution_admin', 'admin', 'platform_admin'):
        raise InstructorToolError('Instructor or institution admin role required.')
    return uid, role, iid


def _allowed_student_ids(uid: str, role: str, iid: str, section_ids: list[str] | None = None) -> set[str] | None:
    """Return set of student IDs in instructor's sections, or None for institution_admin unrestricted."""
    if role == 'instructor':
        if section_ids is None:
            _, section_ids, _ = _get_instructor_scope(uid, iid)
        if not section_ids:
            return set()
        rows = (
            db.session.query(SectionStudent.student_id)
            .join(User, User.id == SectionStudent.student_id)
            .filter(
                SectionStudent.section_id.in_(section_ids),
                User.institution_id == iid,
            )
            .all()
        )
        return {r[0] for r in rows if r[0]}
    return None


def _attempt_error_text(att: CodeAttempt) -> str:
    return (att.stderr or att.compile_output or '').strip()


def _code_text(files: Any) -> str:
    if isinstance(files, dict):
        return '\n\n'.join(f"# {k}\n{v}" for k, v in files.items() if isinstance(v, str))
    if isinstance(files, list):
        return '\n\n'.join(str(x.get('content') or '') for x in files if isinstance(x, dict))
    return str(files or '')


def _safe_audit(actor_id: str, institution_id: str, action: str, target_type: str, target_id: str, detail: Any = ''):
    """Best-effort audit wrapper using the real `write_audit(actor_id, institution_id, ...)` signature."""
    try:
        write_audit(
            actor_id=actor_id,
            institution_id=institution_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id or ''),
            detail=detail,
            module='ai_harness',
        )
    except Exception as exc:
        log.debug('[instructor_copilot_tools] audit skipped: %s', exc)


def _experiment_rubric_dict(exp: Experiment) -> dict[str, int]:
    return {
        'test_cases': int(exp.rubric_test_cases or 0),
        'lab_report': int(exp.rubric_lab_report or 0),
        'code_quality': int(exp.rubric_code_quality or 0),
        'viva': int(exp.rubric_viva or 0),
        'quiz': int(exp.rubric_quiz or 0),
    }


def _resolve_experiment(exp_ref: str | None, uid: str, role: str, iid: str, subj_ids: list[str]) -> Experiment:
    q = Experiment.query.filter(Experiment.institution_id == iid)
    if role == 'instructor':
        if subj_ids:
            q = q.filter(or_(Experiment.instructor_id == uid, Experiment.subject_id.in_(subj_ids)))
        else:
            q = q.filter(Experiment.instructor_id == uid)
    if exp_ref:
        ref = str(exp_ref).strip()
        found = q.filter(Experiment.id == ref).first()
        if not found:
            found = q.filter(Experiment.title.ilike(f'%{ref}%')).order_by(Experiment.created_at.desc()).first()
        if found:
            return found
        raise InstructorToolError(f"No authorized experiment found matching '{ref}'.")
    found = q.order_by(Experiment.created_at.desc()).first()
    if not found:
        raise InstructorToolError('No authorized experiments found for your account.')
    return found


def _save_report_artifact(title: str, fmt: str, headers: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Save a CSV / XLSX / PDF / JSON / Markdown report artifact using NexLab's document helper if available."""
    norm_fmt = (fmt or 'csv').lower().strip('.')
    if norm_fmt == 'excel':
        norm_fmt = 'xlsx'
    elif norm_fmt == 'markdown':
        norm_fmt = 'md'
    if norm_fmt not in ('csv', 'xlsx', 'pdf', 'json', 'md'):
        norm_fmt = 'csv'

    def _csv_safe(val):
        s = '' if val is None else str(val)
        if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
            return "'" + s
        return val if isinstance(val, (int, float)) else s

    content_text = ''
    if norm_fmt == 'csv':
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([_csv_safe(h) for h in headers])
        writer.writerows([[_csv_safe(c) for c in r] for r in rows])
        content_text = buf.getvalue()
    elif norm_fmt == 'json':
        records = [dict(zip(headers, r)) for r in rows]
        content_text = json.dumps(records, indent=2, default=str)
    else:
        lines = [
            '| ' + ' | '.join(str(h) for h in headers) + ' |',
            '| ' + ' | '.join('---' for _ in headers) + ' |',
        ]
        for r in rows:
            lines.append('| ' + ' | '.join(str(c) for c in r) + ' |')
        content_text = '\n'.join(lines)

    # Reuse `save_generated_document` from role_tools for csv/xlsx/pdf/md so download links match the UI
    if norm_fmt in ('csv', 'xlsx', 'pdf', 'md'):
        try:
            from app.ai.role_tools import save_generated_document
            return save_generated_document(
                title=title,
                fmt=norm_fmt,
                content_text=content_text,
                headers=headers,
                rows=rows,
            )
        except Exception as exc:
            log.debug('[instructor_copilot_tools] save_generated_document fallback: %s', exc)

    # Fallback local write under app/reports_out
    safe_title = re.sub(r'[^a-zA-Z0-9_-]+', '_', title).strip('_')[:80] or 'report'
    ts = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    filename = f"{safe_title}_{ts}.{norm_fmt}"
    out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'reports_out'))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, filename)
    with open(out_path, 'w', encoding='utf-8') as fh:
        fh.write(content_text)
    return {
        'filename': filename,
        'format': norm_fmt,
        'path': out_path,
        'size_bytes': len(content_text.encode('utf-8')),
    }


def _emit_socket(event_name: str, payload: dict[str, Any], room: str):
    try:
        from app.extensions import socketio
        socketio.emit(event_name, payload, room=room)
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════════════
# 1. FIXED REPLACEMENT IMPLEMENTATIONS (`FIXED_INSTRUCTOR_OVERRIDES`)
# ══════════════════════════════════════════════════════════════════════════════

def autonomous_grant_extension_or_intervention(
    student_name: str = None,
    record_type: str = 'intervention',
    experiment_title: str = None,
    extra_days: int = 3,
    action_type: str = 'tutoring',
    note: str = None,
    **_,
) -> dict:
    """Grant a deadline Extension or record an Intervention and notify the student
    using REAL `Notification` columns (`user_id`, `type`, `title`, `message`, `is_read`).
    """
    uid, role, iid = _require_instructor_context()
    if not student_name:
        raise InstructorToolError('student_name is required.')

    ss_ids, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    allowed_sids = _allowed_student_ids(uid, role, iid, sec_ids)

    q = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(
            User.full_name.ilike(f"%{student_name.strip()}%"),
            User.roll_number.ilike(f"%{student_name.strip()}%"),
            User.email.ilike(f"%{student_name.strip()}%"),
        ),
    )
    if allowed_sids is not None:
        if not allowed_sids:
            raise InstructorToolError('No students assigned to your instructor account.')
        q = q.filter(User.id.in_(list(allowed_sids)))
    stu = q.first()
    if not stu:
        raise InstructorToolError(f"No authorized student matching '{student_name}' found.")

    r_type = (record_type or 'intervention').lower().strip()
    if r_type == 'extension':
        exp = _resolve_experiment(experiment_title, uid, role, iid, subj_ids)
        days = max(1, int(extra_days or 3))
        deadline = datetime.utcnow() + timedelta(days=days)
        ext = Extension(
            institution_id=iid,
            student_id=stu.id,
            experiment_id=exp.id,
            granted_by=uid,
            reason=note or f'{days}-day deadline extension granted.',
            extension_until=deadline,
            excused=True,
        )
        db.session.add(ext)
        db.session.add(Notification(
            user_id=stu.id,
            type='catchup_available',
            title=f'Deadline Extended: {exp.title}',
            message=f"Your deadline for '{exp.title}' has been extended until {deadline.strftime('%Y-%m-%d %H:%M UTC')}.",
            is_read=False,
        ))
        db.session.commit()
        _safe_audit(uid, iid, 'extension.granted', 'extension', ext.id, {
            'student_id': stu.id, 'experiment_id': exp.id, 'extra_days': days,
        })
        return {
            'success': True,
            'extension_id': ext.id,
            'student_name': stu.full_name,
            'experiment_title': exp.title,
            'extension_until': deadline.strftime('%Y-%m-%d %H:%M UTC'),
            'message': f"Granted {days}-day extension to {stu.full_name} for '{exp.title}' and notified the student.",
        }

    iv = Intervention(
        institution_id=iid,
        student_id=stu.id,
        created_by=uid,
        action_type=action_type or 'tutoring',
        note=note or f"Academic support follow-up for {stu.full_name}.",
        outcome='open',
    )
    db.session.add(iv)
    db.session.add(Notification(
        user_id=stu.id,
        type='alert',
        title='Instructor Academic Support Note',
        message=note or 'Your instructor shared an academic support check-in. Check your dashboard for details.',
        is_read=False,
    ))
    db.session.commit()
    _safe_audit(uid, iid, 'intervention.recorded', 'intervention', iv.id, {
        'student_id': stu.id, 'action_type': iv.action_type,
    })
    return {
        'success': True,
        'intervention_id': iv.id,
        'student_name': stu.full_name,
        'action_type': iv.action_type,
        'message': f"Recorded '{iv.action_type}' intervention for {stu.full_name} and notified the student.",
    }


def instructor_get_student_360(student_name_or_roll: str = None, **_) -> dict:
    """Get a complete 360-degree profile for a student in the instructor's sections.
    Uses REAL `StudentRanking.rank_score` (never nonexistent `overall_score`).
    """
    uid, role, iid = _require_instructor_context()
    if not student_name_or_roll:
        raise InstructorToolError('student_name_or_roll is required.')

    ss_ids, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    allowed_sids = _allowed_student_ids(uid, role, iid, sec_ids)

    q = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(
            User.full_name.ilike(f"%{student_name_or_roll.strip()}%"),
            User.roll_number.ilike(f"%{student_name_or_roll.strip()}%"),
            User.email.ilike(f"%{student_name_or_roll.strip()}%"),
        ),
    )
    if allowed_sids is not None:
        if not allowed_sids:
            return {'found': False, 'message': 'No students assigned to your instructor account.'}
        q = q.filter(User.id.in_(list(allowed_sids)))
    stu = q.first()
    if not stu:
        return {'found': False, 'message': f"No authorized student matching '{student_name_or_roll}' found."}

    # Scope grades to institution and instructor's assigned subjects (fail-closed if empty)
    gr_q = Grade.query.join(Experiment, Experiment.id == Grade.experiment_id).filter(
        Grade.student_id == stu.id,
        Experiment.institution_id == iid,
    )
    if role == 'instructor':
        gr_q = gr_q.filter(Experiment.subject_id.in_(subj_ids)) if subj_ids else gr_q.filter(False)
    grades = gr_q.all()
    g_scores = [float(gr.final_grade) for gr in grades if gr.final_grade is not None]
    avg_grade = round(sum(g_scores) / len(g_scores), 1) if g_scores else 0.0

    # Scope attendance to institution and instructor's sessions (fail-closed if empty)
    att_q = SessionAttendance.query.join(LabSession, LabSession.id == SessionAttendance.session_id).filter(
        SessionAttendance.student_id == stu.id,
        LabSession.institution_id == iid,
    )
    if role == 'instructor':
        att_q = att_q.filter(LabSession.section_subject_id.in_(ss_ids)) if ss_ids else att_q.filter(False)
    atts = att_q.all()
    present_cnt = sum(1 for a in atts if a.status in ('present', 'late', 'partial'))
    att_rate = round((present_cnt / len(atts)) * 100.0, 1) if atts else 100.0

    rk_q = StudentRanking.query.filter(
        StudentRanking.student_id == stu.id,
        StudentRanking.institution_id == iid,
    )
    if role == 'instructor':
        rk_q = rk_q.filter(StudentRanking.section_subject_id.in_(ss_ids)) if ss_ids else rk_q.filter(False)
    ranking = rk_q.order_by(StudentRanking.updated_at.desc()).first()

    iv_q = Intervention.query.filter_by(institution_id=iid, student_id=stu.id)
    if role == 'instructor':
        iv_q = iv_q.filter(Intervention.created_by == uid)
    interventions = iv_q.order_by(Intervention.created_at.desc()).limit(5).all()

    ext_q = Extension.query.join(Experiment, Experiment.id == Extension.experiment_id).filter(
        Extension.institution_id == iid,
        Extension.student_id == stu.id,
        Experiment.institution_id == iid,
    )
    if role == 'instructor':
        if subj_ids:
            ext_q = ext_q.filter(or_(Extension.granted_by == uid, Experiment.subject_id.in_(subj_ids)))
        else:
            ext_q = ext_q.filter(Extension.granted_by == uid)
    extensions = ext_q.order_by(Extension.created_at.desc()).limit(5).all()

    pe_q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == iid,
        ProctorEvent.student_id == stu.id,
        ProctorEvent.severity == 'high',
    )
    if role == 'instructor':
        if ss_ids:
            instr_sess_ids = [
                r[0] for r in db.session.query(LabSession.id).filter(
                    LabSession.institution_id == iid,
                    LabSession.section_subject_id.in_(ss_ids),
                ).all()
            ]
            pe_q = pe_q.filter(ProctorEvent.session_id.in_(instr_sess_ids)) if instr_sess_ids else pe_q.filter(False)
        else:
            pe_q = pe_q.filter(False)
    proctor_high = pe_q.count()

    return {
        'found': True,
        'student': {
            'id': stu.id,
            'full_name': stu.full_name,
            'roll_number': stu.roll_number,
            'email': stu.email,
        },
        'academic_summary': {
            'graded_experiments': len(g_scores),
            'avg_grade_pct': avg_grade,
            'attendance_rate_pct': att_rate,
            'sessions_attended': f"{present_cnt}/{len(atts)}",
            'spark_rank_score': round(float(ranking.rank_score), 1) if (ranking and ranking.rank_score is not None) else None,
            'spark_rank_position': ranking.rank_position if ranking else None,
            'spark_components': ranking.to_dict().get('components') if ranking else None,
            'high_severity_proctor_flags': proctor_high,
        },
        'interventions': [iv.to_dict() for iv in interventions],
        'extensions': [ex.to_dict() for ex in extensions],
    }


def autonomous_bulk_autograde(
    experiment_title: str = None,
    publish_immediately: bool = True,
    **_,
) -> dict:
    """Auto-grade submissions for an experiment strictly within instructor scope.
    - NEVER overwrites `is_locked=True` grades.
    - NEVER sets nonexistent `Grade.is_published`.
    - Respects experiment rubric weights via `Grade.calculate_final(rubric)`.
    - Writes an audit log entry.
    """
    uid, role, iid = _require_instructor_context()
    _, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    exp = _resolve_experiment(experiment_title, uid, role, iid, subj_ids)
    allowed_sids = _allowed_student_ids(uid, role, iid, sec_ids)

    att_q = CodeAttempt.query.join(User, User.id == CodeAttempt.student_id).filter(
        CodeAttempt.experiment_id == exp.id,
        User.institution_id == iid,
    )
    if allowed_sids is not None:
        if not allowed_sids:
            return {
                'success': True,
                'experiment_id': exp.id,
                'experiment_title': exp.title,
                'graded_count': 0,
                'skipped_locked_count': 0,
                'message': 'No students in your assigned sections submitted yet.',
            }
        att_q = att_q.filter(CodeAttempt.student_id.in_(list(allowed_sids)))

    attempts = att_q.order_by(CodeAttempt.submitted_at.asc()).all()
    best_by_student: dict[str, tuple[float, str]] = {}
    for att in attempts:
        if att.weighted_score is not None:
            pct = max(0.0, min(100.0, float(att.weighted_score)))
        else:
            pct = (float(att.test_cases_passed or 0) / max(int(att.test_cases_total or 1), 1)) * 100.0
        pct = round(pct, 1)
        prev = best_by_student.get(att.student_id)
        if prev is None or pct >= prev[0]:
            best_by_student[att.student_id] = (pct, att.id)

    existing_grades = {
        g_row.student_id: g_row
        for g_row in Grade.query.filter(
            Grade.experiment_id == exp.id,
            Grade.student_id.in_(list(best_by_student.keys())),
        ).all()
    } if best_by_student else {}

    rubric = _experiment_rubric_dict(exp)
    has_rubric = sum(rubric.values()) > 0
    graded_count = 0
    skipped_locked = 0
    now = datetime.utcnow()

    for sid, (auto_sc, src_att_id) in best_by_student.items():
        gr = existing_grades.get(sid)
        if gr and gr.is_locked:
            skipped_locked += 1
            continue
        if not gr:
            gr = Grade(student_id=sid, experiment_id=exp.id)
            db.session.add(gr)

        gr.auto_grade = auto_sc
        gr.source_attempt_id = src_att_id
        assessed = dict(gr.assessed_components) if isinstance(gr.assessed_components, dict) else {}
        assessed['test_cases'] = True
        gr.assessed_components = assessed

        if has_rubric:
            gr.calculate_final(rubric, assessed=assessed)
        else:
            ded = float(gr.hint_deduction or 0.0)
            gr.final_grade = max(0.0, min(100.0, round(auto_sc - ded, 1)))

        gr.graded_by = uid
        gr.graded_at = now
        graded_count += 1

    try:
        write_audit(
            actor_id=uid,
            institution_id=iid,
            action='grades.bulk_autograded',
            target_type='experiment',
            target_id=str(exp.id or ''),
            detail={
                'experiment_title': exp.title,
                'graded_count': graded_count,
                'skipped_locked_count': skipped_locked,
                'rubric_weights': rubric,
            },
            module='ai_harness',
            commit=False,
            raise_on_error=True,
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return {
        'success': True,
        'experiment_id': exp.id,
        'experiment_title': exp.title,
        'graded_count': graded_count,
        'skipped_locked_count': skipped_locked,
        'rubric_applied': rubric if has_rubric else None,
        'message': (
            f"Auto-graded {graded_count} submission(s) for '{exp.title}'"
            + (f" (skipped {skipped_locked} locked grade(s))." if skipped_locked else '.')
        ),
    }


def autonomous_live_session_conductor(
    session_id: str = None,
    command: str = 'switch_mode',
    target_mode: str = 'working',
    poll_question: str = None,
    poll_options: list = None,
    **_,
) -> dict:
    """Control an active or scheduled LabSession strictly within instructor scope.
    Uses REAL `LabSession.started_at` (never nonexistent `actual_start`).
    """
    uid, role, iid = _require_instructor_context()
    ss_ids, _, _ = _get_instructor_scope(uid, iid)

    sess = None
    if session_id:
        sq = LabSession.query.filter_by(id=session_id, institution_id=iid)
        if role == 'instructor':
            if not ss_ids:
                raise InstructorToolError('No lab sessions assigned to your instructor account.')
            sq = sq.filter(LabSession.section_subject_id.in_(ss_ids))
        sess = sq.first()
        if not sess:
            raise InstructorToolError('Lab session not found or access denied.')
    else:
        sq = LabSession.query.filter(
            LabSession.institution_id == iid,
            LabSession.status.in_(['active', 'scheduled']),
        )
        if role == 'instructor':
            if not ss_ids:
                raise InstructorToolError('No lab sessions assigned to your instructor account.')
            sq = sq.filter(LabSession.section_subject_id.in_(ss_ids))
        sess = sq.order_by(LabSession.scheduled_at.desc()).first()

    if not sess:
        raise InstructorToolError('No active or scheduled lab session found in your scope.')

    cmd = (command or 'switch_mode').lower().strip()
    now = datetime.utcnow()
    if cmd == 'start_session':
        old_mode = sess.current_mode or 'briefing'
        sess.status = 'active'
        sess.current_mode = 'working'
        sess.started_at = sess.started_at or now
        db.session.add(SessionModeTransition(session_id=sess.id, from_mode=old_mode, to_mode='working', actor_id=uid))
        db.session.commit()
        _emit_socket('session_mode_changed', {'session_id': sess.id, 'mode': 'working'}, f"session_{sess.id}_students")
        _safe_audit(uid, iid, 'session.started', 'session', sess.id, {'mode': 'working'})
        return {
            'success': True,
            'session_id': sess.id,
            'started_at': sess.started_at.isoformat() if sess.started_at else None,
            'message': f"Session '{sess.title}' is now LIVE in 'working' mode.",
        }

    if cmd == 'end_session':
        old_mode = sess.current_mode or 'working'
        sess.status = 'ended'
        sess.current_mode = 'ended'
        sess.ended_at = now
        db.session.add(SessionModeTransition(session_id=sess.id, from_mode=old_mode, to_mode='ended', actor_id=uid))
        db.session.commit()
        _emit_socket('session_mode_changed', {'session_id': sess.id, 'mode': 'ended'}, f"session_{sess.id}_students")
        _safe_audit(uid, iid, 'session.ended', 'session', sess.id, {})
        return {'success': True, 'session_id': sess.id, 'message': f"Session '{sess.title}' has been ended."}

    if cmd == 'launch_poll':
        poll = SessionPoll(
            session_id=sess.id,
            created_by=uid,
            question=poll_question or 'How is the lab pacing so far?',
            options=poll_options or ['Clear & on track', 'Need a quick example', 'Stuck on test cases'],
            is_open=True,
            responses={},
        )
        db.session.add(poll)
        db.session.commit()
        _emit_socket('poll_started', poll.to_dict(), f"session_{sess.id}_students")
        _safe_audit(uid, iid, 'session.poll_launched', 'session', sess.id, {'poll_id': poll.id})
        return {'success': True, 'poll_id': poll.id, 'message': f"Launched live poll '{poll.question}' to students."}

    old_mode = sess.current_mode or 'briefing'
    new_mode = (target_mode or 'working').lower().strip()
    allowed_modes = ('briefing', 'working', 'quiz_active', 'paused', 'debrief')
    if new_mode not in allowed_modes:
        raise InstructorToolError(f"Unsupported mode '{new_mode}'. Choose from {allowed_modes}.")
    sess.current_mode = new_mode
    db.session.add(SessionModeTransition(session_id=sess.id, from_mode=old_mode, to_mode=new_mode, actor_id=uid))
    db.session.commit()
    _emit_socket('session_mode_changed', {'session_id': sess.id, 'mode': new_mode}, f"session_{sess.id}_students")
    _safe_audit(uid, iid, 'session.mode_changed', 'session', sess.id, {'from': old_mode, 'to': new_mode})
    return {
        'success': True,
        'session_id': sess.id,
        'message': f"Switched session '{sess.title}' mode from '{old_mode}' to '{new_mode}'.",
    }


def autonomous_schedule_sessions(
    title: str = None,
    section_name: str = None,
    subject_name: str = None,
    schedule_days: list = None,
    date_str: str = None,
    start_time: str = '10:00',
    duration_minutes: int = 90,
    recurring_weeks: int = 0,
    **_,
) -> dict:
    """Schedule a single LabSession or recurring weekly timetable.
    Enforces `_get_instructor_scope` so instructors cannot schedule sessions
    for unassigned sections or subjects.
    """
    from app.institution.planner import _generate_sessions_for_plan, _parse_time_str

    uid, role, iid = _require_instructor_context()
    ss_ids, sec_ids, subj_ids = _get_instructor_scope(uid, iid)

    sec_q = Section.query.filter(Section.institution_id == iid)
    subj_q = Subject.query.filter(Subject.institution_id == iid)
    if role == 'instructor':
        if not ss_ids or not sec_ids or not subj_ids:
            raise InstructorToolError('No sections or subjects are assigned to your instructor account.')
        sec_q = sec_q.filter(Section.id.in_(sec_ids))
        subj_q = subj_q.filter(Subject.id.in_(subj_ids))

    if section_name:
        cleaned_sec = section_name.replace('Section', '').strip()
        sec = sec_q.filter(
            or_(Section.id == section_name.strip(), Section.name.ilike(f"%{cleaned_sec}%"))
        ).first()
    else:
        sec = sec_q.first()

    if subject_name:
        cleaned_subj = subject_name.strip()
        subj = subj_q.filter(
            or_(
                Subject.id == cleaned_subj,
                Subject.name.ilike(f"%{cleaned_subj}%"),
                Subject.code.ilike(f"%{cleaned_subj}%"),
            )
        ).first()
    else:
        subj = subj_q.first()

    if not sec or not subj:
        raise InstructorToolError(
            f"No authorized section/subject found matching section='{section_name or ''}', subject='{subject_name or ''}'."
        )

    ss = SectionSubject.query.filter_by(institution_id=iid, section_id=sec.id, subject_id=subj.id).first()
    if role == 'instructor':
        if not ss or ss.id not in ss_ids:
            raise InstructorToolError(
                f"Access denied: you are not assigned to teach '{subj.name}' for section '{sec.name}'."
            )
    elif not ss:
        instr = User.query.filter_by(institution_id=iid, role='instructor').first() or db.session.get(User, uid)
        ss = SectionSubject(institution_id=iid, section_id=sec.id, subject_id=subj.id, instructor_id=instr.id)
        db.session.add(ss)
        db.session.flush()

    if int(recurring_weeks or 0) > 0 or (isinstance(schedule_days, list) and len(schedule_days) > 0):
        wks = max(2, min(int(recurring_weeks or 6), 20))
        days = schedule_days if isinstance(schedule_days, list) and schedule_days else ['Tue', 'Thu']
        plan = RecurringPlan(
            institution_id=iid,
            name=title or f"{subj.name} — Section {sec.name} Weekly Lab",
            sections_json=json.dumps([sec.name]),
            subjects_json=json.dumps([subj.name]),
            schedule_days_json=json.dumps(days),
            start_time=start_time or '10:00',
            duration_minutes=int(duration_minutes or 90),
            start_date=date.today(),
            end_date=date.today() + timedelta(weeks=wks),
            room='Virtual Lab Studio 1',
            instructor_id=ss.instructor_id,
            status='active',
        )
        db.session.add(plan)
        db.session.flush()
        cnt = _generate_sessions_for_plan(plan)
        plan.sessions_generated_count = cnt
        db.session.commit()
        _safe_audit(uid, iid, 'schedule_recurring_plan', 'recurring_plan', plan.id, f"Generated {cnt} sessions for {plan.name}")
        return {
            'success': True,
            'mode': 'recurring_plan',
            'plan_id': plan.id,
            'plan_name': plan.name,
            'sessions_generated': cnt,
            'schedule_days': days,
            'start_time': start_time,
            'message': f"Created recurring timetable '{plan.name}' and scheduled {cnt} lab sessions across {wks} weeks.",
        }

    target_d = date.today() + timedelta(days=1)
    if date_str:
        dl = date_str.lower().strip()
        if dl == 'today':
            target_d = date.today()
        elif dl == 'tomorrow':
            target_d = date.today() + timedelta(days=1)
        else:
            try:
                target_d = datetime.strptime(dl[:10], '%Y-%m-%d').date()
            except ValueError:
                raise InstructorToolError(
                    f"Invalid date_str '{date_str}'. Expected ISO format YYYY-MM-DD (e.g. '2026-12-30'), 'today', or 'tomorrow'."
                )

    hr, mn = _parse_time_str(start_time or '10:00')
    sched_dt = datetime(target_d.year, target_d.month, target_d.day, hr, mn)
    sess = LabSession(
        institution_id=iid,
        section_subject_id=ss.id,
        title=title or f"{subj.name} — Section {sec.name} Lab",
        scheduled_at=sched_dt,
        duration_minutes=int(duration_minutes or 90),
        status='scheduled',
    )
    db.session.add(sess)
    db.session.commit()
    _safe_audit(uid, iid, 'schedule_session', 'session', sess.id, f"Scheduled {sess.title} at {sched_dt}")
    return {
        'success': True,
        'mode': 'single_session',
        'session_id': sess.id,
        'title': sess.title,
        'section': sec.name,
        'subject': subj.name,
        'scheduled_at': sched_dt.strftime('%Y-%m-%d %H:%M UTC'),
        'duration_minutes': sess.duration_minutes,
        'message': f"Scheduled '{sess.title}' for {sched_dt.strftime('%Y-%m-%d %H:%M UTC')} ({sess.duration_minutes} mins).",
    }


def instructor_get_section_analytics(section_name: str = None, subject_name: str = None, **_) -> dict:
    """Get grade, attendance, submission, and at-risk analytics strictly scoped to
    each `SectionSubject`'s `subject_id` (no cross-subject grade leakage!).
    """
    uid, role, iid = _require_instructor_context()
    if role == 'instructor':
        ss_ids, _, _ = _get_instructor_scope(uid, iid)
        if not ss_ids:
            return {'found': False, 'sections_analyzed': 0, 'analytics': [], 'message': 'No sections assigned.'}
        ss_rows = SectionSubject.query.filter(
            SectionSubject.institution_id == iid,
            SectionSubject.id.in_(ss_ids),
        ).all()
    else:
        ss_rows = SectionSubject.query.filter_by(institution_id=iid).all()

    if not ss_rows:
        return {'found': False, 'sections_analyzed': 0, 'analytics': [], 'message': 'No section-subjects found.'}

    sec_ids = list({ss.section_id for ss in ss_rows if ss.section_id})
    subj_ids = list({ss.subject_id for ss in ss_rows if ss.subject_id})
    sec_map = {s.id: s for s in Section.query.filter(Section.id.in_(sec_ids)).all()} if sec_ids else {}
    subj_map = {s.id: s for s in Subject.query.filter(Subject.id.in_(subj_ids)).all()} if subj_ids else {}

    matched_ss = []
    for ss in ss_rows:
        sec = sec_map.get(ss.section_id)
        subj = subj_map.get(ss.subject_id)
        if section_name and (not sec or section_name.lower() not in sec.name.lower()):
            continue
        if subject_name and (not subj or subject_name.lower() not in subj.name.lower()):
            continue
        matched_ss.append((ss, sec, subj))

    if not matched_ss:
        return {'found': False, 'sections_analyzed': 0, 'analytics': [], 'message': 'No assigned section/subject matched filter.'}

    summaries = []
    for ss, sec, subj in matched_ss:
        stu_ids = [
            r.student_id for r in
            SectionStudent.query.join(User, User.id == SectionStudent.student_id).filter(
                SectionStudent.section_id == ss.section_id,
                User.institution_id == iid,
            ).all()
        ]
        # Strictly filter grades to THIS subject's experiments (prevents cross-subject leakage)
        subj_exp_ids = [
            e.id for e in Experiment.query.filter_by(institution_id=iid, subject_id=ss.subject_id).all()
        ]
        grades = (
            Grade.query.filter(
                Grade.student_id.in_(stu_ids),
                Grade.experiment_id.in_(subj_exp_ids),
                Grade.final_grade.isnot(None),
            ).all()
            if (stu_ids and subj_exp_ids)
            else []
        )
        scores = [float(gr.final_grade) for gr in grades]
        avg_grade = round(sum(scores) / len(scores), 1) if scores else 0.0
        pass_rate = round((sum(1 for s in scores if s >= 50.0) / len(scores)) * 100.0, 1) if scores else 0.0

        sess_ids = [s.id for s in LabSession.query.filter_by(section_subject_id=ss.id).all()]
        atts = SessionAttendance.query.filter(SessionAttendance.session_id.in_(sess_ids)).all() if sess_ids else []
        present_cnt = sum(1 for a in atts if a.status in ('present', 'late', 'partial'))
        att_rate = round((present_cnt / len(atts)) * 100.0, 1) if atts else 0.0

        stu_scores: dict[str, list[float]] = defaultdict(list)
        for gr in grades:
            stu_scores[gr.student_id].append(float(gr.final_grade))

        users_map = {u.id: u for u in User.query.filter(User.id.in_(stu_ids)).all()} if stu_ids else {}
        at_risk_students = []
        for sid in stu_ids:
            s_list = stu_scores.get(sid, [])
            s_avg = round(sum(s_list) / len(s_list), 1) if s_list else None
            if s_avg is not None and s_avg < 50.0:
                u_obj = users_map.get(sid)
                at_risk_students.append({
                    'student_id': sid,
                    'student_name': u_obj.full_name if u_obj else sid,
                    'roll_number': u_obj.roll_number if u_obj else '',
                    'avg_grade': s_avg,
                })

        summaries.append({
            'section_subject_id': ss.id,
            'section_id': ss.section_id,
            'section': sec.name if sec else 'Section',
            'subject_id': ss.subject_id,
            'subject': subj.name if subj else 'Subject',
            'students_count': len(stu_ids),
            'experiments_count': len(subj_exp_ids),
            'avg_grade_pct': avg_grade,
            'pass_rate_pct': pass_rate,
            'attendance_rate_pct': att_rate,
            'at_risk_count': len(at_risk_students),
            'at_risk_students': sorted(at_risk_students, key=lambda x: x['avg_grade'])[:10],
        })

    return {'found': True, 'sections_analyzed': len(summaries), 'analytics': summaries}


def instructor_get_common_errors(experiment_title: str = None, limit: int = 15, **_) -> dict:
    """Cluster recent compiler/runtime errors and failed test cases strictly filtered
    to students enrolled in the instructor's assigned sections (no cross-section leakage!).
    """
    uid, role, iid = _require_instructor_context()
    _, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    allowed_sids = _allowed_student_ids(uid, role, iid, sec_ids)

    if role == 'instructor' and (not subj_ids or not allowed_sids):
        return {'total_failed_attempts_inspected': 0, 'error_clusters': []}

    exp_q = Experiment.query.filter(Experiment.institution_id == iid)
    if role == 'instructor':
        exp_q = exp_q.filter(Experiment.subject_id.in_(subj_ids))
    if experiment_title:
        exp_q = exp_q.filter(Experiment.title.ilike(f"%{experiment_title.strip()}%"))
    exps = exp_q.all()
    exp_ids = [e.id for e in exps]
    exp_map = {e.id: e.title for e in exps}

    if not exp_ids:
        return {'total_failed_attempts_inspected': 0, 'error_clusters': []}

    att_q = CodeAttempt.query.join(User, User.id == CodeAttempt.student_id).filter(
        User.institution_id == iid,
        CodeAttempt.experiment_id.in_(exp_ids),
        or_(
            CodeAttempt.stderr.isnot(None),
            CodeAttempt.compile_output.isnot(None),
            CodeAttempt.test_cases_passed < CodeAttempt.test_cases_total,
            CodeAttempt.test_cases_total == 0,
        ),
    )
    if allowed_sids is not None:
        att_q = att_q.filter(CodeAttempt.student_id.in_(list(allowed_sids)))

    failed = att_q.order_by(CodeAttempt.submitted_at.desc()).limit(100).all()

    clusters = defaultdict(lambda: {'count': 0, 'students': set(), 'experiments': set(), 'sample_error': ''})
    for att in failed:
        err_raw = _attempt_error_text(att)
        if not err_raw:
            err_type = 'Logic / Wrong Output on Test Cases'
        elif 'SyntaxError' in err_raw or 'IndentationError' in err_raw:
            err_type = 'Syntax / Indentation Error'
        elif 'IndexError' in err_raw or 'OutOfBounds' in err_raw:
            err_type = 'Array Index Out of Bounds'
        elif 'KeyError' in err_raw or 'TypeError' in err_raw or 'AttributeError' in err_raw:
            err_type = 'Type / Key / Attribute Error'
        elif 'TimeLimit' in err_raw or 'timeout' in err_raw.lower():
            err_type = 'Time Limit Exceeded (Infinite Loop / O(N^2))'
        else:
            err_type = err_raw.splitlines()[-1][:60]

        c = clusters[err_type]
        c['count'] += 1
        c['students'].add(att.student_id)
        c['experiments'].add(exp_map.get(att.experiment_id, 'Lab'))
        if not c['sample_error'] and err_raw:
            c['sample_error'] = err_raw[:240]

    ranked = sorted(
        [
            {
                'error_pattern': k,
                'occurrences': v['count'],
                'affected_students_count': len(v['students']),
                'affected_experiments': list(v['experiments'])[:4],
                'sample_stderr': v['sample_error'],
            }
            for k, v in clusters.items()
        ],
        key=lambda x: x['occurrences'],
        reverse=True,
    )
    return {
        'total_failed_attempts_inspected': len(failed),
        'error_clusters': ranked[:min(int(limit or 10), 15)],
    }


# ══════════════════════════════════════════════════════════════════════════════
# 2. NEW INSTRUCTOR CO-PILOT TOOLS (`EXTRA_INSTRUCTOR_TOOLS`)
# ══════════════════════════════════════════════════════════════════════════════

def instructor_manage_rubrics(
    action: str = 'list',
    experiment_id: str = None,
    criteria: dict | list = None,
    **_,
) -> dict:
    """View or update an experiment's grading rubric weights (test_cases, lab_report,
    code_quality, viva, quiz). Normalizes weights cleanly to sum to 100 and writes audit.
    """
    uid, role, iid = _require_instructor_context()
    _, _, subj_ids = _get_instructor_scope(uid, iid)
    act = (action or 'list').lower().strip()

    if act == 'list' and not experiment_id:
        q = Experiment.query.filter(Experiment.institution_id == iid)
        if role == 'instructor':
            if subj_ids:
                q = q.filter(or_(Experiment.instructor_id == uid, Experiment.subject_id.in_(subj_ids)))
            else:
                q = q.filter(Experiment.instructor_id == uid)
        exps = q.order_by(Experiment.created_at.desc()).limit(20).all()
        return {
            'success': True,
            'count': len(exps),
            'rubrics': [
                {
                    'experiment_id': e.id,
                    'title': e.title,
                    'rubric': _experiment_rubric_dict(e),
                    'sum': sum(_experiment_rubric_dict(e).values()),
                }
                for e in exps
            ],
            'message': f"Retrieved grading rubrics for {len(exps)} experiment(s).",
        }

    exp = _resolve_experiment(experiment_id, uid, role, iid, subj_ids)
    current = _experiment_rubric_dict(exp)

    if act == 'list':
        return {
            'success': True,
            'experiment_id': exp.id,
            'title': exp.title,
            'rubric': current,
            'sum': sum(current.values()),
            'message': f"Current rubric for '{exp.title}' sums to {sum(current.values())}.",
        }

    if act not in ('update', 'set'):
        raise InstructorToolError("action must be 'list', 'update', or 'set'.")

    if not criteria:
        raise InstructorToolError('criteria dict (or list of {name, weight}) is required to update rubric.')

    # Normalize criteria input into dict
    alias_map = {
        'test_cases': 'test_cases', 'tests': 'test_cases', 'auto': 'test_cases', 'coding': 'test_cases',
        'lab_report': 'lab_report', 'report': 'lab_report', 'manual': 'lab_report',
        'code_quality': 'code_quality', 'quality': 'code_quality', 'style': 'code_quality',
        'viva': 'viva', 'oral': 'viva',
        'quiz': 'quiz', 'prelab': 'quiz',
    }
    raw_updates: dict[str, float] = {}
    if isinstance(criteria, dict):
        for k, v in criteria.items():
            key = alias_map.get(str(k).lower().strip())
            if key:
                fv = _safe_float(v)
                if fv is not None:
                    raw_updates[key] = max(0.0, fv)
    elif isinstance(criteria, list):
        for item in criteria:
            if isinstance(item, dict):
                name = str(item.get('name') or item.get('criterion') or item.get('key') or '').lower().strip()
                key = alias_map.get(name)
                if key and item.get('weight') is not None:
                    fv = _safe_float(item['weight'])
                    if fv is not None:
                        raw_updates[key] = max(0.0, fv)

    if not raw_updates:
        raise InstructorToolError(
            'No valid rubric keys found. Valid keys: test_cases, lab_report, code_quality, viva, quiz.'
        )

    merged = {k: float(current.get(k, 0)) for k in ('test_cases', 'lab_report', 'code_quality', 'viva', 'quiz')}
    merged.update(raw_updates)
    total = sum(merged.values())
    if total <= 0:
        raise InstructorToolError('Rubric weights must have a positive total.')

    normalized = False
    int_weights: dict[str, int] = {}
    if abs(total - 100.0) > 1e-6:
        # Clean largest-remainder normalization to sum exactly to 100
        normalized = True
        exact = {k: (v / total) * 100.0 for k, v in merged.items()}
        floors = {k: int(exact[k]) for k in exact}
        remainder = 100 - sum(floors.values())
        order = sorted(exact.keys(), key=lambda k: exact[k] - floors[k], reverse=True)
        for k in order[:remainder]:
            floors[k] += 1
        int_weights = floors
    else:
        int_weights = {k: int(round(v)) for k, v in merged.items()}
        diff = 100 - sum(int_weights.values())
        if diff != 0:
            top_k = max(int_weights, key=lambda k: int_weights[k])
            int_weights[top_k] += diff

    exp.rubric_test_cases = int_weights['test_cases']
    exp.rubric_lab_report = int_weights['lab_report']
    exp.rubric_code_quality = int_weights['code_quality']
    exp.rubric_viva = int_weights['viva']
    exp.rubric_quiz = int_weights['quiz']
    db.session.commit()

    _safe_audit(uid, iid, 'rubric.updated', 'experiment', exp.id, {
        'previous': current,
        'updated': int_weights,
        'normalized_from_total': round(total, 2) if normalized else 100,
    })
    return {
        'success': True,
        'experiment_id': exp.id,
        'title': exp.title,
        'previous_rubric': current,
        'rubric': int_weights,
        'normalized': normalized,
        'message': (
            f"Updated rubric for '{exp.title}': {int_weights}"
            + (f" (auto-normalized from sum={round(total, 1)} to 100)." if normalized else '.')
        ),
    }


def instructor_deep_analytics(
    focus: str = 'concept_mastery',
    section_id: str = None,
    subject_id: str = None,
    **_,
) -> dict:
    """Deep instructor analytics strictly scoped via `_get_instructor_scope`.
    Supports `focus`:
      - `concept_mastery`
      - `grade_distribution`
      - `top_performers`
      - `at_risk_students`
      - `section_comparison`
    """
    uid, role, iid = _require_instructor_context()
    ss_ids, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    if role == 'instructor' and not ss_ids:
        return {'success': True, 'focus': focus, 'kpis': {}, 'data': [], 'suggestions': ['No sections assigned yet.']}

    # Apply optional section_id / subject_id narrowing strictly inside instructor scope
    eff_sec_ids = sec_ids
    eff_subj_ids = subj_ids
    if section_id:
        if role == 'instructor' and section_id not in sec_ids:
            raise InstructorToolError('Access denied: requested section is outside your assigned scope.')
        eff_sec_ids = [section_id]
    if subject_id:
        if role == 'instructor' and subject_id not in subj_ids:
            raise InstructorToolError('Access denied: requested subject is outside your assigned scope.')
        eff_subj_ids = [subject_id]

    if role == 'instructor':
        scoped_sids = list(_allowed_student_ids(uid, role, iid, eff_sec_ids) or set())
    else:
        stu_q = db.session.query(SectionStudent.student_id).join(User, User.id == SectionStudent.student_id).filter(
            User.institution_id == iid
        )
        if section_id:
            stu_q = stu_q.filter(SectionStudent.section_id == section_id)
        scoped_sids = list({r[0] for r in stu_q.all() if r[0]})

    exp_q = Experiment.query.filter(Experiment.institution_id == iid)
    if role == 'instructor' or subject_id:
        exp_q = exp_q.filter(Experiment.subject_id.in_(eff_subj_ids)) if eff_subj_ids else exp_q.filter(False)
    exp_ids = [e.id for e in exp_q.all()]

    f_mode = (focus or 'concept_mastery').lower().strip()

    if f_mode == 'concept_mastery':
        if not scoped_sids:
            return {'success': True, 'focus': f_mode, 'kpis': {'concepts_tracked': 0}, 'data': [], 'suggestions': []}
        rows = ConceptMastery.query.filter(
            ConceptMastery.institution_id == iid,
            ConceptMastery.student_id.in_(scoped_sids),
        ).all()
        by_concept: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            by_concept[r.concept].append(float(r.mastery_score or 0.0))
        items = sorted(
            [
                {
                    'concept': c,
                    'avg_mastery_pct': round(sum(vals) / len(vals), 1),
                    'students_count': len(vals),
                    'weak_students_count': sum(1 for v in vals if v < 50.0),
                }
                for c, vals in by_concept.items()
            ],
            key=lambda x: x['avg_mastery_pct'],
        )
        weakest = [i['concept'] for i in items[:3] if i['avg_mastery_pct'] < 65.0]
        return {
            'success': True,
            'focus': f_mode,
            'kpis': {
                'concepts_tracked': len(items),
                'students_analyzed': len(scoped_sids),
                'avg_overall_mastery_pct': round(sum(i['avg_mastery_pct'] for i in items) / len(items), 1) if items else 0.0,
            },
            'data': items,
            'suggestions': (
                [f"Schedule a targeted recap lab on weakest concepts: {', '.join(weakest)}."]
                if weakest else ['Concept mastery looks healthy across your cohort.']
            ),
        }

    if f_mode == 'grade_distribution':
        grades = (
            Grade.query.filter(
                Grade.student_id.in_(scoped_sids),
                Grade.experiment_id.in_(exp_ids),
                Grade.final_grade.isnot(None),
            ).all()
            if (scoped_sids and exp_ids) else []
        )
        scores = [float(gr.final_grade) for gr in grades]
        buckets = {'90-100 (A+)': 0, '80-89 (A)': 0, '70-79 (B)': 0, '60-69 (C)': 0, '50-59 (D)': 0, '<50 (At Risk)': 0}
        for s in scores:
            if s >= 90:
                buckets['90-100 (A+)'] += 1
            elif s >= 80:
                buckets['80-89 (A)'] += 1
            elif s >= 70:
                buckets['70-79 (B)'] += 1
            elif s >= 60:
                buckets['60-69 (C)'] += 1
            elif s >= 50:
                buckets['50-59 (D)'] += 1
            else:
                buckets['<50 (At Risk)'] += 1
        avg_sc = round(sum(scores) / len(scores), 1) if scores else 0.0
        at_risk_cnt = buckets['<50 (At Risk)']
        return {
            'success': True,
            'focus': f_mode,
            'kpis': {
                'total_graded': len(scores),
                'avg_score_pct': avg_sc,
                'min_score_pct': round(min(scores), 1) if scores else 0.0,
                'max_score_pct': round(max(scores), 1) if scores else 0.0,
                'pass_rate_pct': round(((len(scores) - at_risk_cnt) / len(scores)) * 100.0, 1) if scores else 0.0,
            },
            'distribution': [{'bucket': k, 'count': v} for k, v in buckets.items()],
            'suggestions': (
                [f"{at_risk_cnt} graded submission(s) scored below 50%. Consider offering office hours or deadline extensions."]
                if at_risk_cnt > 0 else ['No failing grades in the selected scope.']
            ),
        }

    if f_mode in ('top_performers', 'at_risk_students'):
        grades = (
            Grade.query.filter(
                Grade.student_id.in_(scoped_sids),
                Grade.experiment_id.in_(exp_ids),
                Grade.final_grade.isnot(None),
            ).all()
            if (scoped_sids and exp_ids) else []
        )
        by_stu: dict[str, list[float]] = defaultdict(list)
        for gr in grades:
            by_stu[gr.student_id].append(float(gr.final_grade))

        users = {u.id: u for u in User.query.filter(User.id.in_(scoped_sids)).all()} if scoped_sids else {}
        if scoped_sids:
            rk_q = StudentRanking.query.filter(
                StudentRanking.institution_id == iid,
                StudentRanking.student_id.in_(scoped_sids),
            )
            if role == 'instructor':
                rk_q = rk_q.filter(StudentRanking.section_subject_id.in_(ss_ids)) if ss_ids else rk_q.filter(False)
            rk_rows = rk_q.all()
        else:
            rk_rows = []
        rk_map = {}
        for rk in rk_rows:
            if rk.student_id not in rk_map or float(rk.rank_score or 0) > float(rk_map[rk.student_id] or 0):
                rk_map[rk.student_id] = round(float(rk.rank_score or 0.0), 1)

        records = []
        for sid in scoped_sids:
            u = users.get(sid)
            s_list = by_stu.get(sid, [])
            avg_sc = round(sum(s_list) / len(s_list), 1) if s_list else 0.0
            records.append({
                'student_id': sid,
                'student_name': u.full_name if u else sid,
                'roll_number': u.roll_number if u else '',
                'graded_count': len(s_list),
                'avg_score_pct': avg_sc,
                'spark_rank_score': rk_map.get(sid),
            })

        if f_mode == 'top_performers':
            ranked = sorted(records, key=lambda x: (x['avg_score_pct'], x['spark_rank_score'] or 0), reverse=True)[:10]
            return {
                'success': True,
                'focus': f_mode,
                'kpis': {'students_evaluated': len(records), 'top_score_pct': ranked[0]['avg_score_pct'] if ranked else 0.0},
                'data': ranked,
                'suggestions': ['Consider inviting top performers as peer mentors during live lab sessions.'],
            }

        at_risk = sorted(
            [r for r in records if r['graded_count'] == 0 or r['avg_score_pct'] < 55.0],
            key=lambda x: x['avg_score_pct'],
        )
        return {
            'success': True,
            'focus': f_mode,
            'kpis': {'students_evaluated': len(records), 'at_risk_count': len(at_risk)},
            'data': at_risk[:15],
            'suggestions': (
                [f"Prioritize interventions or tutoring check-ins for the {len(at_risk)} student(s) scoring <55% or with 0 submissions."]
                if at_risk else ['All students are currently above the 55% threshold.']
            ),
        }

    if f_mode == 'section_comparison':
        base = instructor_get_section_analytics()
        items = base.get('analytics') or []
        if section_id:
            items = [i for i in items if i.get('section_id') == section_id]
        if subject_id:
            items = [i for i in items if i.get('subject_id') == subject_id]
        return {
            'success': True,
            'focus': f_mode,
            'kpis': {
                'sections_compared': len(items),
                'avg_grade_across_sections': round(sum(i['avg_grade_pct'] for i in items) / len(items), 1) if items else 0.0,
            },
            'data': items,
            'suggestions': ['Compare attendance and pass rates side-by-side to spot sections needing pacing adjustments.'],
        }

    raise InstructorToolError(
        "Unsupported focus. Choose from: concept_mastery, grade_distribution, top_performers, at_risk_students, section_comparison."
    )


def instructor_generate_gradebook_report(
    section_id: str = None,
    subject_id: str = None,
    report_format: str = 'csv',
    **_,
) -> dict:
    """Build a real per-student gradebook & performance summary (name, roll number,
    submissions completed, avg score, attendance/live sessions, risk level) and write a
    downloadable CSV/JSON/Markdown artifact while returning structured data + KPIs.
    """
    uid, role, iid = _require_instructor_context()
    ss_ids, sec_ids, subj_ids = _get_instructor_scope(uid, iid)

    if section_id and role == 'instructor' and section_id not in sec_ids:
        raise InstructorToolError('Access denied: section is outside your assigned scope.')
    if subject_id and role == 'instructor' and subject_id not in subj_ids:
        raise InstructorToolError('Access denied: subject is outside your assigned scope.')

    eff_sec_ids = [section_id] if section_id else sec_ids
    eff_subj_ids = [subject_id] if subject_id else subj_ids

    if role == 'instructor':
        stu_ids = list(_allowed_student_ids(uid, role, iid, eff_sec_ids) or set())
    else:
        sq = db.session.query(SectionStudent.student_id).join(User, User.id == SectionStudent.student_id).filter(
            User.institution_id == iid
        )
        if section_id:
            sq = sq.filter(SectionStudent.section_id == section_id)
        stu_ids = list({r[0] for r in sq.all() if r[0]})

    exp_q = Experiment.query.filter(Experiment.institution_id == iid)
    if role == 'instructor' or subject_id:
        exp_q = exp_q.filter(Experiment.subject_id.in_(eff_subj_ids)) if eff_subj_ids else exp_q.filter(False)
    exp_ids = [e.id for e in exp_q.all()]

    sess_q = LabSession.query.filter(LabSession.institution_id == iid)
    if role == 'instructor':
        sess_q = sess_q.filter(LabSession.section_subject_id.in_(ss_ids)) if ss_ids else sess_q.filter(False)
    if section_id or subject_id:
        filtered_ss = SectionSubject.query.filter_by(institution_id=iid)
        if section_id:
            filtered_ss = filtered_ss.filter(SectionSubject.section_id == section_id)
        if subject_id:
            filtered_ss = filtered_ss.filter(SectionSubject.subject_id == subject_id)
        f_ss_ids = [r.id for r in filtered_ss.all()]
        sess_q = sess_q.filter(LabSession.section_subject_id.in_(f_ss_ids)) if f_ss_ids else sess_q.filter(False)
    sess_ids = [s.id for s in sess_q.all()]

    users = User.query.filter(User.id.in_(stu_ids)).order_by(User.full_name.asc()).all() if stu_ids else []
    grades = (
        Grade.query.filter(Grade.student_id.in_(stu_ids), Grade.experiment_id.in_(exp_ids)).all()
        if (stu_ids and exp_ids) else []
    )
    attempts = (
        CodeAttempt.query.filter(CodeAttempt.student_id.in_(stu_ids), CodeAttempt.experiment_id.in_(exp_ids)).all()
        if (stu_ids and exp_ids) else []
    )
    atts = (
        SessionAttendance.query.filter(
            SessionAttendance.student_id.in_(stu_ids),
            SessionAttendance.session_id.in_(sess_ids),
        ).all()
        if (stu_ids and sess_ids) else []
    )

    grades_by_stu: dict[str, list[float]] = defaultdict(list)
    for gr in grades:
        if gr.final_grade is not None:
            grades_by_stu[gr.student_id].append(float(gr.final_grade))

    subs_by_stu: dict[str, set[str]] = defaultdict(set)
    for a in attempts:
        subs_by_stu[a.student_id].add(a.experiment_id)

    att_by_stu: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))
    for a in atts:
        p, t = att_by_stu[a.student_id]
        att_by_stu[a.student_id] = (p + (1 if a.status in ('present', 'late', 'partial') else 0), t + 1)

    headers = ['Student Name', 'Roll Number', 'Submissions Completed', 'Avg Score (%)', 'Sessions Attended', 'Attendance (%)', 'Risk Level']
    rows: list[list[Any]] = []
    structured_rows: list[dict[str, Any]] = []
    at_risk_total = 0

    for u in users:
        s_scores = grades_by_stu.get(u.id, [])
        avg_sc = round(sum(s_scores) / len(s_scores), 1) if s_scores else 0.0
        sub_cnt = len(subs_by_stu.get(u.id, set()))
        pres, tot_sess = att_by_stu.get(u.id, (0, 0))
        att_pct = round((pres / tot_sess) * 100.0, 1) if tot_sess > 0 else 100.0
        if (s_scores and avg_sc < 50.0) or (tot_sess > 0 and att_pct < 60.0) or (sub_cnt == 0 and len(exp_ids) > 0):
            risk = 'high'
            at_risk_total += 1
        elif (s_scores and avg_sc < 70.0) or (tot_sess > 0 and att_pct < 75.0):
            risk = 'medium'
        else:
            risk = 'low'

        row = [u.full_name, u.roll_number or '', sub_cnt, avg_sc, f"{pres}/{tot_sess}", att_pct, risk]
        rows.append(row)
        structured_rows.append({
            'student_id': u.id,
            'student_name': u.full_name,
            'roll_number': u.roll_number or '',
            'submissions_completed': sub_cnt,
            'total_experiments': len(exp_ids),
            'avg_score_pct': avg_sc,
            'sessions_attended': f"{pres}/{tot_sess}",
            'attendance_pct': att_pct,
            'risk_level': risk,
        })

    doc_meta = _save_report_artifact(
        title=f"Gradebook_Report_{section_id or 'All'}",
        fmt=report_format,
        headers=headers,
        rows=rows,
    )
    overall_avg = round(sum(r['avg_score_pct'] for r in structured_rows) / len(structured_rows), 1) if structured_rows else 0.0
    return {
        'success': True,
        'kpis': {
            'total_students': len(structured_rows),
            'total_experiments': len(exp_ids),
            'class_avg_score_pct': overall_avg,
            'at_risk_students': at_risk_total,
        },
        'gradebook': structured_rows,
        'generated_document': doc_meta,
        'message': f"Generated gradebook report for {len(structured_rows)} student(s) (format: {report_format}).",
    }


def instructor_review_student_submission(
    student_query: str = '',
    experiment_id: str = None,
    **_,
) -> dict:
    """Inspect a student's latest submission code, test-case pass/fail breakdown,
    execution time/errors, and draft structured rubric-aligned feedback.
    """
    uid, role, iid = _require_instructor_context()
    if not student_query or not student_query.strip():
        raise InstructorToolError('student_query (name, roll number, or email) is required.')

    _, sec_ids, subj_ids = _get_instructor_scope(uid, iid)
    allowed_sids = _allowed_student_ids(uid, role, iid, sec_ids)
    sref = student_query.strip()

    q = User.query.filter(
        User.institution_id == iid,
        User.role == 'student',
        or_(
            User.full_name.ilike(f'%{sref}%'),
            User.roll_number.ilike(f'%{sref}%'),
            User.email.ilike(f'%{sref}%'),
        ),
    )
    if allowed_sids is not None:
        if not allowed_sids:
            raise InstructorToolError('No students assigned to your instructor account.')
        q = q.filter(User.id.in_(list(allowed_sids)))
    stu = q.first()
    if not stu:
        raise InstructorToolError(f"No authorized student matching '{sref}' found.")

    exp = _resolve_experiment(experiment_id, uid, role, iid, subj_ids) if experiment_id else None
    att_q = CodeAttempt.query.join(Experiment, Experiment.id == CodeAttempt.experiment_id).filter(
        CodeAttempt.student_id == stu.id,
        Experiment.institution_id == iid,
    )
    if exp:
        att_q = att_q.filter(CodeAttempt.experiment_id == exp.id)
    elif role == 'instructor':
        att_q = att_q.filter(Experiment.subject_id.in_(subj_ids)) if subj_ids else att_q.filter(False)
    latest = att_q.order_by(CodeAttempt.submitted_at.desc()).first()
    if not latest:
        return {
            'success': False,
            'student_name': stu.full_name,
            'experiment_title': exp.title if exp else None,
            'approval_required': True,
            'mutation_applied': False,
            'message': f"No code submission found for {stu.full_name}" + (f" on '{exp.title}'." if exp else '.'),
        }

    if not exp:
        exp = db.session.get(Experiment, latest.experiment_id)

    code_str = _code_text(latest.files)
    if not code_str and exp:
        ver = CodeVersion.query.filter_by(student_id=stu.id, experiment_id=exp.id).order_by(CodeVersion.version_number.desc()).first()
        if ver:
            code_str = _code_text(ver.files)

    passed = int(latest.test_cases_passed or 0)
    total = int(latest.test_cases_total or 0)
    pass_pct = round((passed / max(total, 1)) * 100.0, 1) if total > 0 else 0.0
    err_text = _attempt_error_text(latest)
    rubric = _experiment_rubric_dict(exp) if exp else {}
    hints_used = HintLog.query.filter_by(student_id=stu.id, experiment_id=latest.experiment_id).count()
    existing_grade = Grade.query.filter_by(student_id=stu.id, experiment_id=latest.experiment_id).first()

    # Per-test-case pass/fail breakdown (rubric-grounded evidence)
    test_case_breakdown: list[dict[str, Any]] = []
    try:
        from app.models.conductor import TestCaseResult
        tcr_rows = (
            db.session.query(TestCaseResult, TestCase)
            .join(TestCase, TestCase.id == TestCaseResult.test_case_id)
            .filter(TestCaseResult.attempt_id == latest.id)
            .all()
        )
        for tcr, tc in tcr_rows:
            test_case_breakdown.append({
                'test_case_id': tc.id,
                'description': tc.description or ('Hidden test case' if tc.is_hidden else 'Visible test case'),
                'is_hidden': bool(tc.is_hidden),
                'points_weight': float(tc.points_weight or 1.0),
                'passed': bool(tcr.passed),
                'execution_time_ms': tcr.execution_time_ms,
                'output_preview': (tcr.output or '')[:240] if not tc.is_hidden else ('[passed]' if tcr.passed else '[failed — hidden test]'),
            })
    except Exception as exc:
        log.debug('[instructor_review_student_submission] TestCaseResult lookup skipped: %s', exc)

    # Cited code excerpts with 1-based line numbers (error-line window if present, plus entry snippet)
    code_lines = code_str.splitlines() if code_str else []
    cited_code_excerpts: list[dict[str, Any]] = []
    if code_lines:
        err_line_match = re.search(r'line\s+(\d+)', err_text or '', re.IGNORECASE)
        if err_line_match:
            err_ln = max(1, min(int(err_line_match.group(1)), len(code_lines)))
            start_ln = max(1, err_ln - 3)
            end_ln = min(len(code_lines), err_ln + 3)
            cited_code_excerpts.append({
                'label': f'Around error line {err_ln}',
                'start_line': start_ln,
                'end_line': end_ln,
                'snippet': '\n'.join(f'{i}: {code_lines[i - 1]}' for i in range(start_ln, end_ln + 1))[:1200],
            })
        top_end = min(len(code_lines), 20)
        cited_code_excerpts.append({
            'label': f'Submission excerpt (lines 1-{top_end})',
            'start_line': 1,
            'end_line': top_end,
            'snippet': '\n'.join(f'{i}: {code_lines[i - 1]}' for i in range(1, top_end + 1))[:1500],
        })
        if len(code_lines) > 25:
            tail_start = max(21, len(code_lines) - 14)
            cited_code_excerpts.append({
                'label': f'Trailing logic (lines {tail_start}-{len(code_lines)})',
                'start_line': tail_start,
                'end_line': len(code_lines),
                'snippet': '\n'.join(f'{i}: {code_lines[i - 1]}' for i in range(tail_start, len(code_lines) + 1))[:1200],
            })

    # Rubric criteria mapping linking weights to observed submission evidence
    auto_score = round(float(latest.weighted_score), 1) if latest.weighted_score is not None else pass_pct
    rubric_criteria_mapping = [
        {
            'criterion': 'test_cases',
            'weight_pct': rubric.get('test_cases', 0),
            'observed_value': f"{passed}/{total} passed ({auto_score}%)",
            'status': 'met' if (total > 0 and passed == total) else ('partial' if passed > 0 else 'needs_review'),
            'evidence': (
                f"{sum(1 for t in test_case_breakdown if t['passed'])}/{len(test_case_breakdown)} recorded test results passed"
                if test_case_breakdown else f"compile_status={latest.compile_status or 'unknown'}"
            ),
        },
        {
            'criterion': 'code_quality',
            'weight_pct': rubric.get('code_quality', 0),
            'observed_value': latest.quality_grade or 'ungraded',
            'status': 'met' if latest.quality_grade in ('A', 'B') else ('partial' if latest.quality_grade == 'C' else 'needs_review'),
            'evidence': f"LOC={latest.loc if latest.loc is not None else 'n/a'}, complexity={latest.cyclomatic_complexity if latest.cyclomatic_complexity is not None else 'n/a'}",
        },
        {
            'criterion': 'lab_report',
            'weight_pct': rubric.get('lab_report', 0),
            'observed_value': existing_grade.manual_grade if (existing_grade and existing_grade.manual_grade is not None) else 'pending',
            'status': 'met' if (existing_grade and existing_grade.manual_grade is not None) else 'pending',
            'evidence': 'Manual instructor evaluation required (approval-gated).',
        },
        {
            'criterion': 'viva',
            'weight_pct': rubric.get('viva', 0),
            'observed_value': existing_grade.viva_grade if (existing_grade and existing_grade.viva_grade is not None) else 'pending',
            'status': 'met' if (existing_grade and existing_grade.viva_grade is not None) else 'pending',
            'evidence': f"{hints_used} AI hint(s) logged for this experiment.",
        },
        {
            'criterion': 'quiz',
            'weight_pct': rubric.get('quiz', 0),
            'observed_value': existing_grade.quiz_grade if (existing_grade and existing_grade.quiz_grade is not None) else 'pending',
            'status': 'met' if (existing_grade and existing_grade.quiz_grade is not None) else 'pending',
            'evidence': 'Auto-populated from linked quiz module progress when completed.',
        },
    ]

    # Build constructive rubric-aligned draft feedback
    strengths = []
    improvements = []
    if passed == total and total > 0:
        strengths.append(f"Passed all {total}/{total} automated test cases.")
    elif passed > 0:
        strengths.append(f"Passed {passed}/{total} ({pass_pct}%) test cases.")
        improvements.append(f"Investigate the remaining {total - passed} failing test case(s), especially boundary/hidden cases.")
    else:
        improvements.append("No test cases passed yet; revisit core algorithm logic and input/output formatting.")

    if err_text:
        improvements.append(f"Resolve runtime/compiler issue: {err_text.splitlines()[-1][:140]}")
    if latest.quality_grade in ('A', 'B'):
        strengths.append(f"Strong code quality rating ({latest.quality_grade}).")
    elif latest.quality_grade in ('D', 'E', 'F'):
        improvements.append(f"Refactor complex functions to improve maintainability (current quality grade: {latest.quality_grade}).")
    if hints_used == 0 and pass_pct >= 80:
        strengths.append("Solved independently without using AI hints.")
    elif hints_used >= 3:
        improvements.append(f"Used {hints_used} AI hints — review the underlying concepts to build independent fluency.")

    draft_feedback = {
        'strengths': strengths,
        'areas_for_improvement': improvements,
        'rubric_weights': rubric,
        'rubric_criteria_mapping': rubric_criteria_mapping,
        'suggested_auto_score_pct': auto_score,
        'summary_paragraph': (
            f"{stu.full_name} achieved {passed}/{total} ({pass_pct}%) on '{exp.title if exp else 'Lab'}'. "
            + (' '.join(strengths) + ' ' if strengths else '')
            + ('Next steps: ' + ' '.join(improvements) if improvements else '')
        ).strip(),
    }

    return {
        'success': True,
        'approval_required': True,
        'mutation_applied': False,
        'student': {'id': stu.id, 'full_name': stu.full_name, 'roll_number': stu.roll_number},
        'experiment': {'id': exp.id, 'title': exp.title} if exp else None,
        'submission': {
            'attempt_id': latest.id,
            'language': latest.language,
            'submitted_at': latest.submitted_at.isoformat() if latest.submitted_at else None,
            'compile_status': latest.compile_status,
            'test_cases_passed': passed,
            'test_cases_total': total,
            'pass_rate_pct': pass_pct,
            'execution_time_ms': latest.execution_time_ms,
            'memory_used_kb': latest.memory_used_kb,
            'error_output': err_text[:800] if err_text else None,
            'loc': latest.loc,
            'quality_grade': latest.quality_grade,
            'hints_used': hints_used,
            'test_case_breakdown': test_case_breakdown,
            'cited_code_excerpts': cited_code_excerpts,
            'code_preview': code_str[:3000],
        },
        'rubric_criteria_mapping': rubric_criteria_mapping,
        'existing_grade': existing_grade.to_dict() if existing_grade else None,
        'draft_feedback': draft_feedback,
        'message': (
            f"Reviewed latest submission for {stu.full_name} ({passed}/{total} tests passed). "
            "Read-only draft — instructor approval is required before applying any grade change."
        ),
    }


def instructor_detect_struggling_students(
    section_id: str = None,
    experiment_id: str = None,
    days: int = 14,
    **_,
) -> dict:
    """Detect and prioritize struggling/at-risk students strictly within the instructor's
    assigned sections and subjects over the last `days` window.

    Signals analyzed:
      - Failed recent `CodeAttempt`s (`compile_status` in compile_error/runtime_error/timeout
        or failed test cases)
      - Low grades (`Grade.final_grade` < 50 critical / < 65 moderate)
      - Stalled progress (repeated failed attempts with no passing attempt, or inactivity)
      - Missed deadlines (`Experiment.due_at < now` with no final submission / grade and no active Extension)
    """
    uid, role, iid = _require_instructor_context()
    _, sec_ids, subj_ids = _get_instructor_scope(uid, iid)

    if role == 'instructor' and (not sec_ids or not subj_ids):
        return {
            'success': True,
            'window_days': max(1, min(int(days or 14), 90)),
            'students_analyzed': 0,
            'struggling_count': 0,
            'students': [],
            'message': 'No assigned sections or subjects found for your instructor account.',
        }

    if section_id and role == 'instructor' and str(section_id) not in sec_ids:
        raise InstructorToolError('Access denied: requested section is outside your assigned scope.')

    eff_sec_ids = [str(section_id)] if section_id else sec_ids
    window_days = max(1, min(int(days or 14), 90))
    now = datetime.utcnow()
    cutoff = now - timedelta(days=window_days)

    if role == 'instructor':
        stu_ids = list(_allowed_student_ids(uid, role, iid, eff_sec_ids) or set())
    else:
        stu_q = db.session.query(SectionStudent.student_id).join(User, User.id == SectionStudent.student_id).filter(
            User.institution_id == iid,
            User.role == 'student',
        )
        if section_id:
            stu_q = stu_q.filter(SectionStudent.section_id == str(section_id))
        stu_ids = list({r[0] for r in stu_q.all() if r[0]})

    if not stu_ids:
        return {
            'success': True,
            'window_days': window_days,
            'students_analyzed': 0,
            'struggling_count': 0,
            'students': [],
            'message': 'No students found in the selected scope.',
        }

    if experiment_id:
        exp = _resolve_experiment(str(experiment_id), uid, role, iid, subj_ids)
        exps = [exp]
    else:
        exp_q = Experiment.query.filter(Experiment.institution_id == iid)
        if role == 'instructor':
            exp_q = exp_q.filter(Experiment.subject_id.in_(subj_ids))
        exps = exp_q.all()
    exp_ids = [e.id for e in exps]
    exp_map = {e.id: e for e in exps}

    if not exp_ids:
        return {
            'success': True,
            'window_days': window_days,
            'students_analyzed': len(stu_ids),
            'struggling_count': 0,
            'students': [],
            'message': 'No experiments found in the selected scope.',
        }

    users = {u.id: u for u in User.query.filter(User.institution_id == iid, User.id.in_(stu_ids)).all()}
    recent_attempts = CodeAttempt.query.filter(
        CodeAttempt.student_id.in_(stu_ids),
        CodeAttempt.experiment_id.in_(exp_ids),
        CodeAttempt.submitted_at >= cutoff,
    ).order_by(CodeAttempt.submitted_at.desc()).all()

    all_final_exp_by_stu: dict[str, set[str]] = defaultdict(set)
    for row in db.session.query(CodeAttempt.student_id, CodeAttempt.experiment_id).filter(
        CodeAttempt.student_id.in_(stu_ids),
        CodeAttempt.experiment_id.in_(exp_ids),
        CodeAttempt.is_final_submission.is_(True),
    ).all():
        all_final_exp_by_stu[row[0]].add(row[1])

    grades = Grade.query.filter(
        Grade.student_id.in_(stu_ids),
        Grade.experiment_id.in_(exp_ids),
    ).all()
    grades_by_stu: dict[str, list[Grade]] = defaultdict(list)
    for gr in grades:
        grades_by_stu[gr.student_id].append(gr)

    active_ext_keys = {
        (ext.student_id, ext.experiment_id)
        for ext in Extension.query.filter(
            Extension.institution_id == iid,
            Extension.student_id.in_(stu_ids),
            Extension.experiment_id.in_(exp_ids),
            Extension.extension_until >= now,
        ).all()
    }

    attempts_by_stu: dict[str, list[CodeAttempt]] = defaultdict(list)
    for att in recent_attempts:
        attempts_by_stu[att.student_id].append(att)

    past_due_exps = [e for e in exps if e.due_at and e.due_at < now]
    prioritized: list[dict[str, Any]] = []

    for sid in stu_ids:
        u = users.get(sid)
        if not u:
            continue
        s_atts = attempts_by_stu.get(sid, [])
        s_grades = grades_by_stu.get(sid, [])

        failed_statuses = ('compile_error', 'runtime_error', 'timeout')
        failed_compile_cnt = sum(1 for a in s_atts if (a.compile_status or '').lower() in failed_statuses)
        failed_test_cnt = sum(
            1 for a in s_atts
            if (a.compile_status or '').lower() not in failed_statuses
            and int(a.test_cases_total or 0) > 0
            and int(a.test_cases_passed or 0) < int(a.test_cases_total or 0)
        )
        total_failed = failed_compile_cnt + failed_test_cnt
        passed_cnt = sum(
            1 for a in s_atts
            if int(a.test_cases_total or 0) > 0
            and int(a.test_cases_passed or 0) >= int(a.test_cases_total or 0)
            and (a.compile_status or '').lower() == 'success'
        )

        final_scores = [float(gr.final_grade) for gr in s_grades if gr.final_grade is not None]
        avg_score = round(sum(final_scores) / len(final_scores), 1) if final_scores else None
        graded_exp_ids = {gr.experiment_id for gr in s_grades if gr.final_grade is not None}

        missed_due = [
            e.title for e in past_due_exps
            if e.id not in all_final_exp_by_stu.get(sid, set())
            and e.id not in graded_exp_ids
            and (sid, e.id) not in active_ext_keys
        ]

        reasons: list[str] = []
        interventions: list[str] = []
        risk_score = 0

        if failed_compile_cnt >= 3:
            risk_score += min(30, failed_compile_cnt * 6)
            reasons.append(f"{failed_compile_cnt} compile/runtime/timeout error(s) in last {window_days}d")
            interventions.append('Share targeted debugging walkthrough or office-hours pairing on syntax/runtime errors.')
        elif failed_compile_cnt >= 1:
            risk_score += failed_compile_cnt * 5
            reasons.append(f"{failed_compile_cnt} compile/runtime/timeout error(s) in last {window_days}d")

        if total_failed >= 3 and passed_cnt == 0:
            risk_score += 25
            reasons.append(f"Stalled: {total_failed} failed attempt(s) with 0 passing submissions in last {window_days}d")
            interventions.append('Trigger 1:1 Socratic check-in or schedule a live hint review session.')
        elif failed_test_cnt >= 2:
            risk_score += min(15, failed_test_cnt * 4)
            reasons.append(f"{failed_test_cnt} attempt(s) failing test cases")

        if avg_score is not None:
            if avg_score < 50.0:
                risk_score += 35
                reasons.append(f"Low average grade: {avg_score}%")
                interventions.append('Record academic support intervention and offer structured remediation plan.')
            elif avg_score < 65.0:
                risk_score += 20
                reasons.append(f"Below-target average grade: {avg_score}%")
                interventions.append('Send encouraging check-in pointing to weak rubric criteria.')

        if missed_due:
            risk_score += min(35, len(missed_due) * 15)
            preview = ', '.join(missed_due[:3])
            reasons.append(f"Missed {len(missed_due)} deadline(s) with no extension: {preview}")
            interventions.append('Consider granting a catch-up deadline extension or verifying attendance blocker.')

        if not s_atts and not final_scores and exps:
            risk_score += 20
            reasons.append(f"No coding activity or grades recorded in last {window_days}d")
            interventions.append('Reach out to confirm lab access and onboarding status.')

        if risk_score <= 0:
            continue

        risk_level = 'critical' if risk_score >= 55 else ('high' if risk_score >= 30 else 'medium')
        prioritized.append({
            'student_id': u.id,
            'student_name': u.full_name,
            'roll_number': u.roll_number or '',
            'email': u.email,
            'risk_score': min(100, risk_score),
            'risk_level': risk_level,
            'reasons': reasons,
            'recommended_interventions': list(dict.fromkeys(interventions)) or ['Monitor progress in next lab session.'],
            'signals': {
                'recent_attempts': len(s_atts),
                'failed_compile_or_runtime': failed_compile_cnt,
                'failed_test_attempts': failed_test_cnt,
                'passing_attempts': passed_cnt,
                'avg_grade_pct': avg_score,
                'missed_deadlines_count': len(missed_due),
                'missed_deadlines': missed_due[:5],
            },
        })

    prioritized.sort(key=lambda x: (-x['risk_score'], x['student_name']))
    return {
        'success': True,
        'window_days': window_days,
        'section_id': section_id,
        'experiment_id': experiment_id,
        'students_analyzed': len(stu_ids),
        'struggling_count': len(prioritized),
        'students': prioritized[:25],
        'message': (
            f"Detected {len(prioritized)} struggling/at-risk student(s) out of {len(stu_ids)} "
            f"over the last {window_days} day(s)."
        ),
    }


# ══════════════════════════════════════════════════════════════════════════════
# 3. EXPORTS FOR `role_tools.py`
# ══════════════════════════════════════════════════════════════════════════════

FIXED_INSTRUCTOR_OVERRIDES = {
    'autonomous_grant_extension_or_intervention': autonomous_grant_extension_or_intervention,
    'instructor_get_student_360': instructor_get_student_360,
    'autonomous_bulk_autograde': autonomous_bulk_autograde,
    'autonomous_live_session_conductor': autonomous_live_session_conductor,
    'autonomous_schedule_sessions': autonomous_schedule_sessions,
    'instructor_get_section_analytics': instructor_get_section_analytics,
    'instructor_get_common_errors': instructor_get_common_errors,
}

EXTRA_INSTRUCTOR_TOOLS = {
    'instructor_manage_rubrics': (
        instructor_manage_rubrics,
        "instructor_manage_rubrics(action='list'|'update', experiment_id?, criteria?) — View or update experiment grading rubric criteria & weights (auto-normalizes weights to sum to 100 and writes audit log)",
        'both',
    ),
    'instructor_deep_analytics': (
        instructor_deep_analytics,
        "instructor_deep_analytics(focus='concept_mastery'|'grade_distribution'|'top_performers'|'at_risk_students'|'section_comparison', section_id?, subject_id?) — Run deep, scope-isolated cohort analytics with KPIs, chart-ready distributions, and intervention suggestions",
        'both',
    ),
    'instructor_generate_gradebook_report': (
        instructor_generate_gradebook_report,
        "instructor_generate_gradebook_report(section_id?, subject_id?, report_format='csv'|'xlsx'|'pdf'|'json'|'md') — Build a per-student gradebook & performance summary and save a downloadable report artifact with KPIs",
        'both',
    ),
    'instructor_review_student_submission': (
        instructor_review_student_submission,
        "instructor_review_student_submission(student_query, experiment_id?) — Inspect a student's latest submission with rubric-grounded evidence (per-test-case pass/fail breakdown, criteria mapping, cited code excerpts) and approval-gated draft feedback",
        'both',
    ),
    'instructor_detect_struggling_students': (
        instructor_detect_struggling_students,
        "instructor_detect_struggling_students(section_id?, experiment_id?, days=14) — Detect and prioritize struggling/at-risk students from failed CodeAttempts (compile_status), low grades, stalled progress, and missed deadlines within instructor scope",
        'both',
    ),
}
