"""
Student — Standalone Timed Exams.

Discovery, attempt lifecycle, and results for Exam entities. Server time is
authoritative for every deadline (window + per-attempt countdown); the client
only renders countdowns derived from the server-provided timestamps.

Timing model:
  - Window      : available_from → due_at        (when a student may start/submit)
  - Per-attempt : started_at + duration_minutes → expires_at (capped at due_at)
  - Grace       : a small (~15s) allowance past expires_at before an attempt is
                  force-marked 'expired' (still graded from saved answers).
"""
import math
import random
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify, g, current_app

from app.auth.utils import require_role
from app.extensions import db, limiter
from app.exec_engine.availability import execution_is_enabled
from app.models.exam import (
    Exam, ExamQuestion, ExamAttempt,
    normalize_mcq_options, normalize_mcq_correct_answer,
)
from app.models.experiment import Experiment
from app.models.academic import SectionSubject, SectionStudent
from app.models.session import _iso_z
from sqlalchemy import or_

student_exam_bp = Blueprint('student_exams', __name__)

_GRACE_SECONDS = 15

def _exam_grace_seconds(exam) -> int:
    val = getattr(exam, 'grace_seconds', None)
    if val is None:
        return _GRACE_SECONDS
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return _GRACE_SECONDS


def _attempt_questions_source(exam, attempt):
    """Return frozen question_snapshot dicts when present, else live exam question dicts."""
    snap = getattr(attempt, 'question_snapshot', None) if attempt else None
    if isinstance(snap, list) and len(snap) > 0:
        return snap
    return [q.to_dict(instructor=True) for q in _get_exam_questions_list(exam)]


def _exam_requires_runner(exam) -> bool:
    """Return True if the exam contains coding questions requiring the execution runner."""
    if isinstance(exam, Experiment):
        from app.models.experiment import TestCase
        return (
            TestCase.query.filter_by(experiment_id=exam.id).first() is not None
            or getattr(exam, 'starter_code', None) is not None
        )
    return (
        getattr(exam, 'exam_type', None) in ('coding', 'mixed')
        or ExamQuestion.query.filter_by(exam_id=exam.id, question_type='coding').first() is not None
    )


def _compute_lock_info(exam, now, attempts_remaining, has_in_progress, code_execution_available=True):
    """Return (is_locked, lock_reason, lock_message) for the Student Locked Exam Banner."""
    state = exam.window_state(now)
    if not getattr(exam, 'is_published', True):
        return True, 'unpublished', 'This exam is currently locked by the instructor.'
    if not code_execution_available:
        return True, 'code_runner_unavailable', 'Code execution is temporarily unavailable for this coding exam.'
    if state == 'upcoming':
        return True, 'upcoming', 'This exam has not opened yet. You can start once the scheduled window begins.'
    if state == 'closed':
        return True, 'closed', 'This exam window has closed and no longer accepts new attempts.'
    if not has_in_progress and attempts_remaining <= 0:
        return True, 'no_attempts', 'You have used all allowed attempts for this exam.'
    return False, None, None


# ══════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════

def _enrolled_subject_ids():
    """Subject ids the current student is enrolled in (via section → section-subject)."""
    section_ids = [e.section_id for e in
                   SectionStudent.query.filter_by(student_id=g.user_id).all()]
    if not section_ids:
        return set()
    rows = SectionSubject.query.filter(
        SectionSubject.section_id.in_(section_ids),
        SectionSubject.institution_id == g.institution_id,
    ).all()
    return {r.subject_id for r in rows if r.subject_id}


def _norm_mcq(val):
    """Normalize an MCQ answer to a canonical string index.

    Accepts a 0-based index (int/str) or a letter A-D. Both the stored
    correct_answer and the student's submission pass through here so they
    compare consistently regardless of how the authoring UI saved them.
    """
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    if len(s) == 1 and s.isalpha():
        return str(ord(s.upper()) - ord('A'))
    try:
        return str(int(s))
    except ValueError:
        return s.lower()


def _visible_exam_or_404(exam_id, allow_archived=False):
    """Return (exam, None) if published + the student is enrolled; else (None, err)."""
    exam = Exam.query.filter_by(id=exam_id, institution_id=g.institution_id).first()
    if not exam:
        from app.models.experiment import Experiment
        exp = Experiment.query.filter_by(
            id=exam_id, institution_id=g.institution_id, delivery_mode='exam'
        ).first()
        if exp:
            exam = exp
    if not exam or not exam.is_published or (getattr(exam, 'is_archived', False) and not allow_archived):
        return None, (jsonify({'error': 'Exam not found.'}), 404)
    if exam.subject_id not in _enrolled_subject_ids():
        return None, (jsonify({'error': 'You are not enrolled in this exam.'}), 403)
    return exam, None


def _attempts_for(exam_id):
    from sqlalchemy import or_
    return ExamAttempt.query.filter(
        ExamAttempt.student_id == g.user_id,
        or_(ExamAttempt.exam_id == exam_id, ExamAttempt.experiment_id == exam_id)
    ).all()


def _get_exam_questions_list(exam):
    """Return list of questions for Exam or Experiment."""
    if hasattr(exam, 'questions') and exam.questions.count() > 0:
        return list(exam.questions.all())
    if hasattr(exam, 'exam_questions') and exam.exam_questions.count() > 0:
        return list(exam.exam_questions.all())
    # If it's an Experiment with test_cases, adapt as a coding question
    adapted = []
    if hasattr(exam, 'test_cases') and exam.test_cases.count() > 0:
        class AdaptedCodingQuestion:
            def __init__(self, exp):
                self.id = f"exp_code_{exp.id}"
                self.question_type = 'coding'
                self.prompt = exp.problem_statement or exp.aim or exp.title
                self.points = 100.0
                self.language = (exp.allowed_languages or ['python'])[0] if exp.allowed_languages else 'python'
                self.starter_code = ''
                self.test_cases = [
                    {'input': tc.input_data, 'expected': tc.expected_output, 'hidden': tc.is_hidden, 'weight': tc.points_weight}
                    for tc in exp.test_cases.all()
                ]
                self.explanation = None
            def to_dict(self, instructor=False):
                return {
                    'id': self.id,
                    'question_type': 'coding',
                    'prompt': self.prompt,
                    'points': self.points,
                    'language': self.language,
                    'starter_code': self.starter_code,
                    'test_cases': self.test_cases if instructor else [
                        {'input': c['input'], 'expected': c['expected'], 'hidden': False}
                        for c in self.test_cases if not c.get('hidden')
                    ],
                    'explanation': None
                }
        adapted.append(AdaptedCodingQuestion(exam))
    return adapted


def _grade_attempt(exam, raw_answers):
    """Grade a submission. Returns (result_dict, None) or (None, error_response).

    result_dict = {detail, score, earned, max_points, passed}
    MCQ  : exact match on normalized answer → full points.
    Coding: weighted % of test cases passing (docker), scaled by question points.
    """
    from app.execution.routes import _run_docker
    from app.execution.languages import resolve as resolve_language
    from app.student.routes import _norm_output

    # Support frozen attempt question_snapshot dicts as well as live ExamQuestion rows
    if isinstance(exam, tuple):
        exam, snapshot_questions = exam
    else:
        snapshot_questions = None

    if snapshot_questions is not None:
        questions = snapshot_questions
    else:
        questions = _get_exam_questions_list(exam)

    def _qget(qobj, key, default=None):
        return qobj.get(key, default) if isinstance(qobj, dict) else getattr(qobj, key, default)

    max_points = 0.0
    earned_total = 0.0
    detail = {}

    for q in questions:
        qid = _qget(q, 'id')
        try:
            _raw_pts = float(_qget(q, 'points') or 0)
        except (TypeError, ValueError):
            _raw_pts = 0.0
        pts = _raw_pts if (math.isfinite(_raw_pts) and _raw_pts > 0) else 0.0
        max_points += pts
        raw = (raw_answers or {}).get(qid)
        qtype = _qget(q, 'question_type') or 'mcq'

        if qtype == 'mcq':
            correct_key = normalize_mcq_correct_answer(_qget(q, 'options'), _qget(q, 'correct_answer'))
            correct = _norm_mcq(raw) is not None and _norm_mcq(raw) == _norm_mcq(correct_key)
            earned = pts if correct else 0.0
            earned_total += earned
            detail[qid] = {'answer': raw, 'correct': correct, 'earned': earned, 'points': pts}
            continue

        # ── Coding question ────────────────────────────────────────────────
        code = raw.strip() if isinstance(raw, str) else ''
        cases = _qget(q, 'test_cases') or []
        language = _qget(q, 'language') or 'python'
        spec = resolve_language(language)
        if not code or not spec or not cases:
            detail[qid] = {'answer': raw, 'correct': False, 'earned': 0.0,
                           'points': pts, 'results': []}
            continue
        if spec['engine'] == 'browser':
            detail[qid] = {'answer': raw, 'correct': False, 'earned': 0.0,
                           'points': pts, 'results': [], 'error': 'browser-language'}
            continue

        q_earned_w = 0.0
        q_total_w = 0.0
        results = []
        docker_error = None
        if not execution_is_enabled():
            return None, 'runner_disabled'
        import math as _math
        for i, tc in enumerate(cases):
            try:
                raw_w = tc.get('weight', 1)
                weight = 1.0 if isinstance(raw_w, bool) or raw_w is None else float(raw_w)
                if not _math.isfinite(weight) or weight <= 0:
                    weight = 1.0
            except (TypeError, ValueError):
                weight = 1.0
            q_total_w += weight
            stdin = str(tc.get('input', '') or '')
            result, error = _run_docker(code, spec['id'], stdin, g.user_id)
            if error:
                docker_error = error      # queue full (429) / engine down (503)
                break
            ok = (result.get('status_id') == 3
                  and _norm_output(result.get('stdout')) == _norm_output(str(tc.get('expected', ''))))
            if ok:
                q_earned_w += weight
            hidden = bool(tc.get('hidden'))
            row = {'index': i, 'passed': ok, 'hidden': hidden}
            if not hidden:
                row.update({
                    'input': stdin,
                    'expected': str(tc.get('expected', '')),
                    'actual': result.get('stdout', ''),
                })
            results.append(row)
        if docker_error:
            return None, docker_error

        frac = (q_earned_w / q_total_w) if q_total_w > 0 else 0.0
        earned = pts * frac
        earned_total += earned
        detail[qid] = {'answer': raw, 'correct': frac >= 1.0, 'earned': round(earned, 4),
                       'points': pts, 'results': results,
                       'passed_weight': q_earned_w, 'total_weight': q_total_w}

    score = (earned_total / max_points * 100) if max_points > 0 else 0.0
    passed = score >= (exam.pass_threshold or 0)
    return {
        'detail': detail,
        'score': round(score, 2),
        'earned': round(earned_total, 4),
        'max_points': round(max_points, 4),
        'passed': bool(passed),
    }, None


def _answers_released(exam) -> bool:
    return bool(getattr(exam, 'results_released', False))


def _effective_expires_at(exam, attempt):
    """Return the tighter of attempt.expires_at and a shortened exam.due_at."""
    due = getattr(exam, 'due_at', None)
    exp = getattr(attempt, 'expires_at', None)
    if exp and due:
        return min(exp, due)
    return exp or due


def _strip_unreleased_attempt(att_dict, exam):
    """Null out scores and answers on an attempt dict when results_released is False."""
    if not isinstance(att_dict, dict) or _answers_released(exam):
        return att_dict
    for key in ('score', 'total_points', 'max_points', 'passed', 'total_score', 'max_score', 'percentage', 'answers'):
        if key in att_dict:
            att_dict[key] = None
    return att_dict


def _attempt_payload(attempt):
    """Return attempt dict with an ISO updated_at timestamp for offline-draft comparison."""
    d = attempt.to_dict()
    d['updated_at'] = _iso_z(
        getattr(attempt, 'updated_at', None)
        or attempt.submitted_at
        or attempt.started_at
        or attempt.created_at
    )
    return d


def _is_grading_pending(attempt) -> bool:
    if attempt.status not in ('submitted', 'expired', 'grading_pending'):
        return False
    gs = getattr(attempt, 'grading_status', None)
    return attempt.score is None or gs in ('pending', 'failed')


def _finalize_attempt(exam, attempt, raw_answers, force_expired=False, submitted_at=None, already_claimed=False):
    """Grade + persist an attempt using an atomic claim, receipt-first timestamp, and frozen question snapshot."""
    receipt_at = submitted_at or attempt.submitted_at or datetime.utcnow()
    eff_expires = _effective_expires_at(exam, attempt)
    expired = force_expired or (eff_expires and receipt_at > eff_expires + timedelta(seconds=_exam_grace_seconds(exam)))

    if not already_claimed:
        claimed = ExamAttempt.query.filter_by(
            id=attempt.id, status='in_progress'
        ).update(
            {'status': 'grading', 'grading_status': 'pending'},
            synchronize_session=False,
        )
        db.session.commit()
        if claimed != 1:
            db.session.refresh(attempt)
            return None, 'already_grading'
        db.session.refresh(attempt)

    # Commit server-timestamped receipt BEFORE running grading with NULL score so runner
    # errors never record a fake 0 score or flip an on-time submission to expired.
    attempt.answers = raw_answers
    attempt.submitted_at = receipt_at
    attempt.score = None
    attempt.total_points = None
    attempt.max_points = None
    attempt.passed = None
    attempt.status = 'grading'
    attempt.grading_status = 'pending'
    attempt.grading_error = None
    db.session.commit()

    grade_target = (exam, attempt.question_snapshot) if getattr(attempt, 'question_snapshot', None) else exam
    graded, err = _grade_attempt(grade_target, raw_answers)
    if err == 'runner_disabled':
        attempt.status = 'grading_pending'
        attempt.grading_status = 'pending'
        attempt.grading_error = 'Code execution runner is temporarily unavailable.'
        attempt.score = None
        attempt.passed = None
        db.session.commit()
        return None, None
    if err:
        attempt.status = 'grading_pending'
        attempt.grading_status = 'failed'
        attempt.grading_error = str(err)[:500]
        attempt.score = None
        attempt.passed = None
        db.session.commit()
        return None, err
    now = datetime.utcnow()
    attempt.answers = graded['detail']
    attempt.score = graded['score']
    attempt.total_points = graded['earned']
    attempt.max_points = graded['max_points']
    attempt.passed = graded['passed']
    attempt.submitted_at = receipt_at
    attempt.status = 'expired' if expired else 'submitted'
    attempt.grading_status = 'graded'
    attempt.grading_error = None

    # Sync the exam result into the canonical Grade model so it rolls up to the
    # Subject total. A Grade row belongs to EITHER a lab Experiment (attempts on
    # an Experiment delivered as an exam) OR a standalone Exam row.
    from app.models.grading import Grade

    grade = None
    if attempt.experiment_id:
        grade = Grade.query.filter_by(
            student_id=attempt.student_id,
            experiment_id=attempt.experiment_id,
        ).first()
        if not grade:
            grade = Grade(student_id=attempt.student_id,
                          experiment_id=attempt.experiment_id)
            db.session.add(grade)
    elif attempt.exam_id:
        grade = Grade.query.filter_by(
            student_id=attempt.student_id,
            exam_id=attempt.exam_id,
        ).first()
        if not grade:
            grade = Grade(student_id=attempt.student_id, exam_id=attempt.exam_id)
            db.session.add(grade)

    if grade is not None and not getattr(grade, 'is_locked', False):
        # Keep the best result across attempts; never let a worse retake
        # overwrite a better score, and never overwrite a real 0 with null.
        current_final = grade.final_grade
        if current_final is None or attempt.score >= current_final:
            grade.final_grade = attempt.score
            grade.auto_grade = attempt.score
            grade.quiz_grade = attempt.score
        grade.graded_at = now

    db.session.commit()
    return attempt, None


def _proctor_config(exam):
    """Proctoring settings the student client must honour for this exam."""
    return {
        'focus_enabled':    bool(getattr(exam, 'proctor_focus_enabled', False)),
        'lockdown_enabled': bool(getattr(exam, 'proctor_lockdown_enabled', False)),
        'max_violations':   int(getattr(exam, 'max_violations', 0) or 0),
    }


def _violation_summary(exam_id, attempt_id):
    """How many proctoring violations this attempt has accumulated."""
    from app.models.proctor_event import ProctorEvent
    rows = ProctorEvent.query.filter_by(exam_id=exam_id, attempt_id=attempt_id).all()
    counts = {}
    for r in rows:
        counts[r.event_type] = counts.get(r.event_type, 0) + 1
    return {'total': len(rows), 'by_type': counts}


def _snapshot_questions(exam, attempt_id):
    """Capture an immutable instructor-complete question snapshot bound to an attempt."""
    questions = _get_exam_questions_list(exam)
    if getattr(exam, 'shuffle_questions', False):
        random.Random(attempt_id).shuffle(questions)
    return [q.to_dict(instructor=True) for q in questions]


def _student_safe_snapshot(snapshot):
    out = []
    for q in snapshot or []:
        item = {
            'id': q.get('id'),
            'exam_id': q.get('exam_id'),
            'experiment_id': q.get('experiment_id'),
            'question_type': q.get('question_type') or 'mcq',
            'prompt': q.get('prompt'),
            'points': q.get('points'),
            'display_order': q.get('display_order'),
            'explanation': None,
        }
        if item['question_type'] == 'mcq':
            item['options'] = q.get('options') or []
        else:
            item['language'] = q.get('language')
            item['starter_code'] = q.get('starter_code')
            item['test_cases'] = [
                {'input': c.get('input', ''), 'expected': c.get('expected', ''), 'hidden': False}
                for c in (q.get('test_cases') or []) if not c.get('hidden')
            ]
        out.append(item)
    return out


def _questions_for_attempt(exam, attempt):
    """Student-safe question list, reading frozen snapshot when present."""
    if getattr(attempt, 'question_snapshot', None):
        return _student_safe_snapshot(attempt.question_snapshot)
    questions = _get_exam_questions_list(exam)
    if exam.shuffle_questions:
        random.Random(attempt.id).shuffle(questions)
    return [q.to_dict(instructor=False) for q in questions]


# ══════════════════════════════════════════════════════════════════
# Routes
# ══════════════════════════════════════════════════════════════════

@student_exam_bp.route('/exams', methods=['GET'])
@require_role('student')
def list_exams():
    from sqlalchemy import or_
    """Published exams for the student's enrolled subjects, with attempt state."""
    subject_ids = _enrolled_subject_ids()
    if not subject_ids:
        return jsonify({'exams': [], 'count': 0, 'server_now': _iso_z(datetime.utcnow())}), 200

    from app.models.experiment import Experiment

    exams = Exam.query.filter(
        Exam.institution_id == g.institution_id,
        Exam.subject_id.in_(subject_ids),
        Exam.is_published.is_(True),
        or_(Exam.is_archived.is_(False), Exam.is_archived.is_(None)),
    ).order_by(Exam.due_at.asc().nullsfirst(), Exam.created_at.desc()).all()

    # Also include experiments authored with delivery_mode == 'exam'
    exps = Experiment.query.filter(
        Experiment.institution_id == g.institution_id,
        Experiment.subject_id.in_(subject_ids),
        Experiment.delivery_mode == 'exam',
        Experiment.is_published.is_(True),
    ).all()

    exam_ids = {e.id for e in exams}
    all_assessment_items = list(exams) + [e for e in exps if e.id not in exam_ids]
    all_ids = [e.id for e in all_assessment_items]

    # or_ imported at top
    my_attempts = ExamAttempt.query.filter(
        ExamAttempt.student_id == g.user_id,
        or_(ExamAttempt.exam_id.in_(all_ids), ExamAttempt.experiment_id.in_(all_ids)),
    ).all() if all_ids else []

    by_exam = {}
    for a in my_attempts:
        key = a.exam_id or a.experiment_id
        if key:
            by_exam.setdefault(key, []).append(a)

    from app.models.subject import Subject

    subject_map = {
        s.id: s for s in Subject.query.filter(Subject.id.in_(subject_ids)).all()
    }

    # Batch-fetch question / test-case counts to avoid N+1 per-exam queries.
    from sqlalchemy import func as _func
    from app.models.experiment import TestCase as _TestCase
    _exam_ids = [e.id for e in all_assessment_items if not isinstance(e, Experiment)]
    _exp_ids = [e.id for e in all_assessment_items if isinstance(e, Experiment)]
    _eq_counts = {}
    if _exam_ids:
        for eid, cnt in (
            db.session.query(ExamQuestion.exam_id, _func.count(ExamQuestion.id))
            .filter(ExamQuestion.exam_id.in_(_exam_ids))
            .group_by(ExamQuestion.exam_id)
            .all()
        ):
            _eq_counts[eid] = int(cnt)
    _tc_counts = {}
    if _exp_ids:
        for xid, cnt in (
            db.session.query(_TestCase.experiment_id, _func.count(_TestCase.id))
            .filter(_TestCase.experiment_id.in_(_exp_ids))
            .group_by(_TestCase.experiment_id)
            .all()
        ):
            _tc_counts[xid] = int(cnt)

    result = []
    for e in all_assessment_items:
        atts = by_exam.get(e.id, [])
        latest = max(atts, key=lambda a: a.started_at or a.created_at) if atts else None
        completed_attempts = [a for a in atts if a.status in ('submitted', 'expired', 'grading_pending')]
        released = _answers_released(e)
        best_score = max([a.score for a in completed_attempts if a.score is not None], default=None) if released else None

        if isinstance(e, Experiment):
            q_count = _tc_counts.get(e.id, 0)
        else:
            q_count = _eq_counts.get(e.id, 0)

        dur = getattr(e, 'duration_minutes', None)
        if dur is None:
            time_sec = getattr(e, 'time_limit_sec', None)
            dur = (time_sec // 60) if time_sec else 30

        sub = subject_map.get(e.subject_id)
        sub_name = sub.name if sub else 'General'
        sub_code = sub.code if sub else ''
        sub_color = sub.color if sub else '#7c3aed'

        submitted_at = None
        passed_any = False
        if atts:
            passed_any = any(bool(a.passed) for a in completed_attempts) if released else False
            completed_atts = [a for a in atts if a.submitted_at]
            if completed_atts:
                latest_sub = max(completed_atts, key=lambda a: a.submitted_at)
                submitted_at = _iso_z(latest_sub.submitted_at)
            elif latest and latest.created_at:
                submitted_at = _iso_z(latest.created_at)

        result.append({
            'id': e.id,
            'title': e.title,
            'description': getattr(e, 'description', None) or getattr(e, 'aim', None),
            'exam_type': getattr(e, 'exam_type', None) or getattr(e, 'experiment_type', 'mcq'),
            'subject_id': e.subject_id,
            'subject_name': sub_name,
            'subject_code': sub_code,
            'subject_color': sub_color,
            'available_from': _iso_z(e.available_from),
            'due_at': _iso_z(e.due_at),
            'duration_minutes': dur,
            'max_attempts': e.max_attempts or 1,
            'pass_threshold': e.pass_threshold or 40,
            'question_count': q_count,
            'window_state': e.window_state(),
            'attempts_used': len(atts),
            'attempts_remaining': max(0, (e.max_attempts or 1) - len(atts)),
            'latest_status': latest.status if latest else None,
            'best_score': best_score if released else None,
            'passed': (passed_any or (best_score is not None and best_score >= (e.pass_threshold or 40))) if released else None,
            'results_released': released,
            'submitted_at': submitted_at,
            'has_in_progress': any(a.status == 'in_progress' for a in atts),
        })
    return jsonify({'exams': result, 'count': len(result),
                    'server_now': _iso_z(datetime.utcnow())}), 200


@student_exam_bp.route('/exams/<exam_id>', methods=['GET'])
@require_role('student')
def exam_detail(exam_id):
    """Instructions + window + attempts remaining. No questions/answers."""
    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err
    now = datetime.utcnow()
    atts = _attempts_for(exam_id)
    in_progress = next((a for a in atts if a.status == 'in_progress'), None)
    latest = max(atts, key=lambda a: a.started_at or a.created_at) if atts else None
    attempts_used = len(atts)
    attempts_remaining = max(0, (exam.max_attempts or 1) - attempts_used)

    has_coding = _exam_requires_runner(exam)
    code_execution_available = not has_coding or execution_is_enabled()
    can_start = (
        exam.window_state(now) == 'open'
        and (in_progress is not None or attempts_remaining > 0)
        and code_execution_available
    )
    exam_dict = exam.to_dict()
    from app.models.subject import Subject
    sub = Subject.query.get(exam.subject_id)
    if sub:
        exam_dict['subject_name'] = sub.name
        exam_dict['subject_code'] = sub.code or ''
        exam_dict['subject_color'] = sub.color or '#7c3aed'

    is_locked, lock_reason, lock_message = _compute_lock_info(
        exam, now, attempts_remaining, in_progress is not None, code_execution_available
    )
    return jsonify({
        'exam': exam_dict,
        'server_now': _iso_z(now),
        'grace_seconds': _exam_grace_seconds(exam),
        'attempts_used': attempts_used,
        'attempts_remaining': attempts_remaining,
        'can_start': can_start,
        'is_locked': is_locked,
        'lock_reason': lock_reason,
        'lock_message': lock_message,
        'code_execution_available': code_execution_available,
        'in_progress_attempt': _attempt_payload(in_progress) if in_progress else None,
        'latest_attempt': _strip_unreleased_attempt(latest.to_dict(), exam) if latest else None,
    }), 200


@student_exam_bp.route('/exams/<exam_id>/start', methods=['POST'])
@require_role('student')
@limiter.limit("10 per minute")
def start_exam(exam_id):
    """Start (or resume) an attempt. Enforces window + attempt limit server-side."""
    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err
    now = datetime.utcnow()

    # Reject if a coding exam can't be graded (engine off) — fail fast before starting.
    has_coding = _exam_requires_runner(exam)
    if has_coding and not execution_is_enabled():
        return jsonify({'error': 'Code execution is disabled by the platform or unavailable on this server.'}), 503

    # Lock exam row to serialize concurrent start requests (no-op fallback on SQLite).
    _is_unified_lock = isinstance(exam, Experiment) or not hasattr(exam, 'duration_minutes')
    _exam_lock_model = Experiment if _is_unified_lock else Exam
    try:
        _exam_lock_model.query.filter_by(id=exam.id).with_for_update().first()
    except Exception:
        db.session.rollback()

    atts = _attempts_for(exam_id)
    in_progress = next((a for a in atts if a.status == 'in_progress'), None)

    # Window state is evaluated before resume too: if the instructor has closed
    # the exam, a live attempt is finalised rather than handed back.
    state = exam.window_state(now)

    # Resume a live attempt, or auto-finalize a stale (expired) one.
    if in_progress:
        eff_exp = _effective_expires_at(exam, in_progress)
        if state == 'closed':
            _, ferr = _finalize_attempt(exam, in_progress, in_progress.answers or {}, force_expired=True)
            if ferr and ferr != 'already_grading':
                if isinstance(ferr, tuple):
                    return ferr
                return jsonify({'error': 'Exam submission is still finalizing. Please retry shortly.'}), 202
            in_progress = None
        elif eff_exp and now > eff_exp + timedelta(seconds=_exam_grace_seconds(exam)):
            _, ferr = _finalize_attempt(exam, in_progress, in_progress.answers or {}, force_expired=True)
            if ferr and ferr != 'already_grading':
                if isinstance(ferr, tuple):
                    return ferr
                return jsonify({'error': 'Exam submission is still finalizing. Please retry shortly.'}), 202
            in_progress = None
        else:
            return jsonify({
                'attempt': _attempt_payload(in_progress),
                'exam': exam.to_dict(),
                'questions': _questions_for_attempt(exam, in_progress),
                'answers': in_progress.answers or {},
                'expires_at': _iso_z(eff_exp),
                'server_now': _iso_z(now),
                'resumed': True,
                'grace_seconds': _exam_grace_seconds(exam),
                'proctor': _proctor_config(exam),
                'violations': _violation_summary(
                    getattr(exam, 'id', exam_id), in_progress.id),
            }), 200

    # Window guards
    if state == 'upcoming':
        return jsonify({'error': 'This exam has not started yet.',
                        'available_from': _iso_z(exam.available_from)}), 403
    if state == 'closed':
        return jsonify({'error': 'The submission deadline for this exam has passed.',
                        'due_at': _iso_z(exam.due_at)}), 403

    attempts_used = len(atts)
    if attempts_used >= (exam.max_attempts or 1):
        return jsonify({'error': 'You have used all your attempts for this exam.'}), 403

    is_unified = isinstance(exam, Experiment) or not hasattr(exam, 'duration_minutes')
    dur_mins = max(1, (getattr(exam, 'time_limit_sec', 3600) or 3600) // 60) if is_unified else (exam.duration_minutes or 30)
    natural_expiry = now + timedelta(minutes=dur_mins)
    expires_at = min(natural_expiry, exam.due_at) if exam.due_at else natural_expiry

    # Guard against concurrent duplicate in_progress attempts (no-op lock on SQLite).
    _lock_q = ExamAttempt.query.filter_by(student_id=g.user_id, status='in_progress')
    _lock_q = _lock_q.filter_by(experiment_id=exam.id) if is_unified else _lock_q.filter_by(exam_id=exam.id)
    try:
        _existing_live = _lock_q.with_for_update().first()
    except Exception:
        db.session.rollback()
        _existing_live = _lock_q.first()
    if _existing_live:
        return jsonify({
            'attempt': _attempt_payload(_existing_live),
            'exam': exam.to_dict(),
            'questions': _questions_for_attempt(exam, _existing_live),
            'answers': _existing_live.answers or {},
            'expires_at': _iso_z(_effective_expires_at(exam, _existing_live)),
            'server_now': _iso_z(now),
            'resumed': True,
            'grace_seconds': _exam_grace_seconds(exam),
            'proctor': _proctor_config(exam),
            'violations': _violation_summary(
                getattr(exam, 'id', exam_id), _existing_live.id),
        }), 200

    import uuid as _uuid
    new_attempt_id = str(_uuid.uuid4())
    snapshot = _snapshot_questions(exam, new_attempt_id)
    if not snapshot or any(not isinstance(q, dict) or not q.get('id') or not str(q.get('prompt', '')).strip() for q in snapshot):
        return jsonify({
            'error': 'This exam has no valid questions configured yet.',
            'code': 'invalid_question_snapshot',
        }), 400
    attempt = ExamAttempt(
        id=new_attempt_id,
        exam_id=None if is_unified else exam.id,
        experiment_id=exam.id if is_unified else None,
        student_id=g.user_id,
        started_at=now,
        expires_at=expires_at,
        status='in_progress',
        answers={},
        question_snapshot=snapshot,
    )
    db.session.add(attempt)
    db.session.commit()

    return jsonify({
        'attempt': _attempt_payload(attempt),
        'exam': exam.to_dict(),
        'questions': _questions_for_attempt(exam, attempt),
        'answers': {},
        'expires_at': _iso_z(expires_at),
        'server_now': _iso_z(now),
        'resumed': False,
        'grace_seconds': _exam_grace_seconds(exam),
        'proctor': _proctor_config(exam),
        'violations': {'total': 0, 'by_type': {}},
    }), 201


_VIOLATION_TYPES = {
    'tab_switch': 'high',
    'focus_lost': 'medium',
    'fullscreen_exit': 'high',
    'copy': 'medium',
    'paste': 'high',
    'context_menu': 'low',
    'devtools': 'high',
    'screen_share_stop': 'high',
}


@student_exam_bp.route('/exams/<exam_id>/attempt/<attempt_id>/violation', methods=['POST'])
@require_role('student')
@limiter.limit("30 per minute")
def record_violation(exam_id, attempt_id):
    """Record one proctoring violation against a timed-exam attempt.

    Only accepted when the instructor enabled proctoring for this exam, and only
    while the attempt is live. When `max_violations` is reached the attempt is
    finalised automatically so the result cannot be gamed by ignoring warnings.
    """
    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err

    _att_q = ExamAttempt.query.filter(
        ExamAttempt.id == attempt_id,
        ExamAttempt.student_id == g.user_id,
        or_(ExamAttempt.exam_id == exam_id, ExamAttempt.experiment_id == exam_id),
    )
    try:
        attempt = _att_q.with_for_update().first_or_404()
    except Exception:
        db.session.rollback()
        attempt = _att_q.first_or_404()

    cfg = _proctor_config(exam)
    if not (cfg['focus_enabled'] or cfg['lockdown_enabled']):
        return jsonify({'error': 'Proctoring is not enabled for this exam.'}), 400
    if attempt.status != 'in_progress':
        return jsonify({'error': 'This attempt is no longer active.',
                        'finalized': True}), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    event_type = str(data.get('event_type') or '').strip()
    if event_type == 'devtools_shortcut':
        event_type = 'devtools'
    if event_type not in _VIOLATION_TYPES:
        return jsonify({
            'error': f'event_type must be one of: {", ".join(sorted(_VIOLATION_TYPES))}',
        }), 400

    from app.models.proctor_event import ProctorEvent
    row = ProctorEvent(
        institution_id=g.institution_id,
        session_id=None,
        exam_id=getattr(exam, 'id', exam_id),
        attempt_id=attempt.id,
        student_id=g.user_id,
        event_type=event_type,
        severity=_VIOLATION_TYPES[event_type],
        payload={
            'detail': (str(data.get('detail'))[:300] if data.get('detail') else None),
            'client_ts': data.get('client_ts'),
            'question_id': data.get('question_id'),
        },
    )
    db.session.add(row)
    db.session.commit()

    summary = _violation_summary(row.exam_id, attempt.id)
    limit = cfg['max_violations']
    auto_submitted = False
    finalize_error = None
    if limit and summary['total'] >= limit:
        _, ferr = _finalize_attempt(exam, attempt, attempt.answers or {}, force_expired=False)
        if ferr is None or ferr == 'already_grading':
            auto_submitted = True
        else:
            db.session.rollback()
            finalize_error = 'Auto-submission grading deferred due to an internal error.'

    return jsonify({
        'recorded': True,
        'event_type': event_type,
        'severity': _VIOLATION_TYPES[event_type],
        'violations': summary,
        'max_violations': limit,
        'remaining_before_auto_submit': max(0, limit - summary['total']) if limit else None,
        'auto_submitted': auto_submitted,
        'finalize_error': finalize_error,
        'server_now': _iso_z(datetime.utcnow()),
    }), 201


@student_exam_bp.route('/exams/<exam_id>/attempt/<attempt_id>/save', methods=['POST'])
@require_role('student')
def save_attempt(exam_id, attempt_id):
    """Auto-save partial answers during an in-progress attempt."""
    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err
    _save_q = ExamAttempt.query.filter(
        ExamAttempt.id == attempt_id,
        ExamAttempt.student_id == g.user_id,
        or_(ExamAttempt.exam_id == exam_id, ExamAttempt.experiment_id == exam_id),
    )
    try:
        attempt = _save_q.with_for_update().first()
    except Exception:
        db.session.rollback()
        attempt = _save_q.first()
    if not attempt:
        return jsonify({'error': 'Attempt not found'}), 404
    if attempt.status != 'in_progress':
        return jsonify({'error': 'This attempt is no longer active.'}), 409

    # The clock is the clock: once effective expires_at (min of attempt.expires_at
    # and exam.due_at) has passed (plus a small grace for network latency), answers
    # can no longer be changed.
    now = datetime.utcnow()
    eff_expires = _effective_expires_at(exam, attempt)
    if eff_expires and now > eff_expires + timedelta(seconds=_exam_grace_seconds(exam)):
        return jsonify({
            'error': 'Time is up for this attempt. New changes were not saved; submit to finalize previously saved answers.',
            'saved': False,
            'submitted': False,
            'expired': True,
            'attempt_status': attempt.status,
            'expires_at': _iso_z(eff_expires),
            'server_now': _iso_z(now),
        }), 403

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    raw = data.get('answers') or {}
    if not isinstance(raw, dict):
        return jsonify({'error': 'answers must be an object keyed by question id.'}), 400
    valid_qids = {str(q.get('id')) for q in _attempt_questions_source(exam, attempt) if q.get('id')}
    filtered_raw = {str(k): v for k, v in raw.items() if str(k) in valid_qids}
    merged = dict(attempt.answers or {})
    merged.update(filtered_raw)
    updated = (
        ExamAttempt.query.filter(
            ExamAttempt.id == attempt.id,
            ExamAttempt.status == 'in_progress',
        ).update({'answers': merged}, synchronize_session=False)
    )
    if updated != 1:
        db.session.rollback()
        return jsonify({'error': 'This attempt is no longer active.'}), 409
    db.session.commit()
    return jsonify({'saved': True, 'server_now': _iso_z(datetime.utcnow())}), 200


@student_exam_bp.route('/exams/<exam_id>/attempt/<attempt_id>/submit', methods=['POST'])
@require_role('student')
@limiter.limit("10 per minute")
def submit_attempt(exam_id, attempt_id):
    """Submit + grade an attempt. Enforces expires_at (with a small grace)."""
    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err
    _att_q = ExamAttempt.query.filter(
        ExamAttempt.id == attempt_id,
        ExamAttempt.student_id == g.user_id,
        or_(ExamAttempt.exam_id == exam_id, ExamAttempt.experiment_id == exam_id),
    )
    try:
        attempt = _att_q.with_for_update().first_or_404()
    except Exception:
        db.session.rollback()
        attempt = _att_q.first_or_404()

    if attempt.status == 'grading':
        return jsonify({
            'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
            'receipt': True,
            'submitted_at': _iso_z(attempt.submitted_at),
            'score': None,
            'passed': None,
            'status': 'grading',
            'grading_pending': True,
            'already_submitted': True,
            'error': 'Submission is currently being graded.',
        }), 202

    if attempt.status != 'in_progress':
        if _is_grading_pending(attempt):
            prev_status = attempt.status
            claimed = ExamAttempt.query.filter(
                ExamAttempt.id == attempt.id,
                ExamAttempt.status == prev_status,
                or_(
                    ExamAttempt.grading_status.in_(['pending', 'failed']),
                    ExamAttempt.grading_status.is_(None),
                ),
            ).update(
                {'status': 'grading', 'grading_status': 'pending'},
                synchronize_session=False,
            )
            db.session.commit()
            if claimed != 1:
                db.session.refresh(attempt)
                return jsonify({
                    'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
                    'receipt': True,
                    'submitted_at': _iso_z(attempt.submitted_at),
                    'score': None,
                    'passed': None,
                    'status': attempt.status,
                    'grading_pending': True,
                    'already_submitted': True,
                    'error': 'Submission received and timestamped; grading is still pending.',
                }), 202
            db.session.refresh(attempt)
            # Retryable grading recovery: re-grade stored receipt without losing original timestamp.
            finalized, ferr = _finalize_attempt(
                exam,
                attempt,
                attempt.answers or {},
                force_expired=(prev_status == 'expired'),
                submitted_at=attempt.submitted_at,
                already_claimed=True,
            )
            if ferr or finalized is None:
                return jsonify({
                    'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
                    'receipt': True,
                    'submitted_at': _iso_z(attempt.submitted_at),
                    'score': None,
                    'passed': None,
                    'status': attempt.status,
                    'grading_pending': True,
                    'already_submitted': True,
                    'error': 'Submission received and timestamped; grading is still pending.',
                }), 202
            released = _answers_released(exam)
            return jsonify({
                'attempt': _strip_unreleased_attempt(finalized.to_dict(include_answers=released), exam),
                'receipt': True,
                'submitted_at': _iso_z(finalized.submitted_at),
                'score': finalized.score if released else None,
                'passed': finalized.passed if released else None,
                'status': finalized.status,
                'grading_pending': False,
                'answers_released': released,
                'already_submitted': True,
            }), 200
        released = _answers_released(exam)
        return jsonify({
            'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=released), exam),
            'score': attempt.score if released else None,
            'passed': (bool(attempt.passed) if attempt.passed is not None else None) if released else None,
            'status': attempt.status,
            'grading_pending': False,
            'answers_released': released,
            'already_submitted': True,
            'error': 'This attempt has already been submitted.',
        }), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    body_answers = data.get('answers') or {}
    if not isinstance(body_answers, dict):
        return jsonify({'error': 'answers must be an object keyed by question id.'}), 400

    # Atomically claim the attempt before releasing the DB lock to run Docker grading.
    claimed = ExamAttempt.query.filter_by(
        id=attempt.id, status='in_progress'
    ).update(
        {'status': 'grading', 'grading_status': 'pending'},
        synchronize_session=False,
    )
    db.session.commit()
    if claimed != 1:
        db.session.refresh(attempt)
        return jsonify({
            'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
            'score': None,
            'passed': None,
            'status': attempt.status,
            'grading_pending': attempt.status in ('grading', 'grading_pending') or _is_grading_pending(attempt),
            'already_submitted': True,
            'error': 'This attempt has already been submitted.',
        }), 409
    db.session.refresh(attempt)
    # Reject fresh body_answers after effective expiry + grace; grade only previously saved answers as expired.
    now = datetime.utcnow()
    eff_expires = _effective_expires_at(exam, attempt)
    is_past_deadline = bool(eff_expires and now > eff_expires + timedelta(seconds=_exam_grace_seconds(exam)))
    raw = dict(attempt.answers or {})
    if not is_past_deadline:
        valid_qids = {str(q.get('id')) for q in _attempt_questions_source(exam, attempt) if q.get('id')}
        raw.update({str(k): v for k, v in body_answers.items() if str(k) in valid_qids})

    finalized, ferr = _finalize_attempt(
        exam, attempt, raw, force_expired=is_past_deadline, submitted_at=now, already_claimed=True
    )
    if ferr or finalized is None:
        return jsonify({
            'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
            'receipt': True,
            'submitted_at': _iso_z(attempt.submitted_at),
            'score': None,
            'passed': None,
            'status': attempt.status,
            'grading_pending': True,
            'error': 'Submission received and timestamped; grading is temporarily deferred.',
        }), 202
    released = _answers_released(exam)
    return jsonify({'attempt': _strip_unreleased_attempt(finalized.to_dict(include_answers=released), exam),
                    'receipt': True,
                    'submitted_at': _iso_z(finalized.submitted_at),
                    'score': finalized.score if released else None,
                    'passed': finalized.passed if released else None,
                    'status': finalized.status, 'grading_pending': False,
                    'answers_released': released}), 200


@student_exam_bp.route('/exams/<exam_id>/result', methods=['GET'])
@require_role('student')
def exam_result(exam_id):
    """Per-question review of the student's latest graded attempt."""
    exam, err = _visible_exam_or_404(exam_id, allow_archived=True)
    if err:
        return err
    atts = _attempts_for(exam_id)
    if getattr(exam, 'is_archived', False) and not atts:
        return jsonify({'error': 'Exam not found.'}), 404
    graded = [a for a in atts if a.status in ('submitted', 'expired', 'grading_pending')]
    if not graded:
        return jsonify({'error': 'No submitted attempt found for this exam.'}), 404
    attempt = max(graded, key=lambda a: a.submitted_at or a.started_at or a.created_at)
    exam_meta = {
        'id': exam.id,
        'title': exam.title,
        'pass_threshold': getattr(exam, 'pass_threshold', 40.0),
        'exam_type': getattr(exam, 'exam_type', None) or getattr(exam, 'experiment_type', 'mcq'),
    }
    if _is_grading_pending(attempt):
        return jsonify({
            'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
            'exam': exam_meta,
            'score': None,
            'passed': None,
            'total_points': None,
            'max_points': None,
            'grading_pending': True,
            'answers_released': False,
            'receipt': True,
            'review': [],
        }), 200

    answers_released = _answers_released(exam)
    answers = attempt.answers if isinstance(attempt.answers, dict) else {}
    review = []
    for q in _attempt_questions_source(exam, attempt):
        qid = q.get('id')
        qtype = q.get('question_type')
        raw_d = answers.get(qid)
        if isinstance(raw_d, dict):
            d = raw_d
        else:
            if (qtype or 'mcq') == 'mcq':
                norm_correct = normalize_mcq_correct_answer(q.get('options'), q.get('correct_answer'))
                norm_ans = normalize_mcq_correct_answer(q.get('options'), raw_d) if raw_d is not None else None
                is_ok = bool(norm_ans is not None and norm_correct and str(norm_ans).strip().upper() == str(norm_correct).strip().upper())
                d = {'answer': norm_ans, 'correct': is_ok, 'earned': float(q.get('points') or 0) if is_ok else 0.0}
            else:
                d = {'answer': raw_d}
        item = {
            'id': qid,
            'question_type': qtype,
            'prompt': q.get('prompt'),
            'points': q.get('points'),
            'your_answer': d.get('answer') if answers_released else None,
            'earned': d.get('earned', 0.0) if answers_released else None,
            'correct': d.get('correct', False) if answers_released else None,
            'explanation': q.get('explanation') if answers_released else None,
        }
        if (qtype or 'mcq') == 'mcq':
            item['options'] = normalize_mcq_options(q.get('options'))
            if answers_released:
                item['correct_answer'] = normalize_mcq_correct_answer(q.get('options'), q.get('correct_answer'))
        else:
            if answers_released:
                item['results'] = d.get('results', [])  # hidden cases already masked at grade time
            else:
                item['results'] = []
        review.append(item)

    return jsonify({
        'attempt': _strip_unreleased_attempt(attempt.to_dict(include_answers=False), exam),
        'exam': exam_meta,
        'score': attempt.score if answers_released else None,
        'passed': (bool(attempt.passed) if attempt.passed is not None else None) if answers_released else None,
        'total_points': attempt.total_points if answers_released else None,
        'max_points': attempt.max_points if answers_released else None,
        'grading_pending': False,
        'answers_released': answers_released,
        'review': review,
    }), 200


@student_exam_bp.route('/exams/<exam_id>/run-code', methods=['POST'])
@require_role('student')
@limiter.limit("30 per minute")
def run_exam_code(exam_id):
    """
    Execute student code against visible/sample test cases during a timed exam
    without consuming attempts or recording grades.
    """
    from app.execution.routes import _run_docker
    from app.execution.languages import resolve as resolve_language
    from app.student.routes import _norm_output

    exam, err = _visible_exam_or_404(exam_id)
    if err:
        return err
    if exam.window_state() != 'open':
        return jsonify({'error': 'Exam is not currently open for code execution.'}), 403
    _is_u = isinstance(exam, Experiment) or not hasattr(exam, 'duration_minutes')
    _att_q = ExamAttempt.query.filter_by(student_id=g.user_id, status='in_progress')
    _att_q = _att_q.filter_by(experiment_id=exam.id) if _is_u else _att_q.filter_by(exam_id=exam.id)
    _live_att = _att_q.order_by(ExamAttempt.started_at.desc()).first()
    _eff_exp = _effective_expires_at(exam, _live_att) if _live_att else None
    if not _live_att or (_eff_exp and datetime.utcnow() > _eff_exp + timedelta(seconds=_exam_grace_seconds(exam))):
        return jsonify({'error': 'An active in-progress exam attempt is required to run code.'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload.'}), 400
    question_id = data.get('question_id')
    raw_code = data.get('code')
    if not isinstance(raw_code, str) or not raw_code.strip():
        return jsonify({'error': 'No code provided.'}), 400
    code = raw_code.strip()

    q = None
    q_snap = None
    snap_list = getattr(_live_att, 'question_snapshot', None)
    if isinstance(snap_list, list) and snap_list:
        q_snap = next((item for item in snap_list if isinstance(item, dict) and item.get('id') == question_id), None)
    else:
        questions = _get_exam_questions_list(exam)
        q = next((item for item in questions if item.id == question_id), None)

    q_lang = (q_snap.get('language') if q_snap else None) or (getattr(q, 'language', None) if q else None)
    allowed_langs = getattr(exam, 'allowed_languages', None) or []
    raw_lang = data.get('language')
    if raw_lang is not None and not isinstance(raw_lang, str):
        return jsonify({'error': 'language must be a string.'}), 400
    req_lang = raw_lang.strip() if isinstance(raw_lang, str) and raw_lang.strip() else None
    if q_lang:
        language = q_lang
    elif allowed_langs:
        if req_lang and req_lang.lower() not in [str(l).lower() for l in allowed_langs]:
            return jsonify({'error': f'Language {req_lang} is not allowed for this exam.'}), 400
        language = req_lang or str(allowed_langs[0])
    else:
        language = req_lang or 'python'
    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec.get('engine') == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400

    # Extract non-hidden test cases only
    sample_cases = []
    if q_snap and q_snap.get('test_cases'):
        sample_cases = [tc for tc in q_snap['test_cases'] if not tc.get('hidden')]
    elif q and getattr(q, 'test_cases', None):
        sample_cases = [tc for tc in q.test_cases if not tc.get('hidden')]
    elif isinstance(exam, Experiment):
        from app.models.experiment import TestCase
        tcs = TestCase.query.filter_by(experiment_id=exam.id, is_hidden=False).all()
        sample_cases = [{'input': tc.input_data or '', 'expected': tc.expected_output or ''} for tc in tcs]

    if not sample_cases:
        custom_in = data.get('stdin', '')
        sample_cases = [{'input': custom_in, 'expected': None}]

    results = []
    for i, tc in enumerate(sample_cases):
        tc_in = str(tc.get('input', '') or '')
        res, rerr = _run_docker(code, spec['id'], tc_in, g.user_id)
        if rerr:
            return jsonify({'error': 'Code execution engine unavailable. Try again shortly.'}), 503

        stdout = res.get('stdout') or ''
        stderr = res.get('stderr') or ''
        compile_out = res.get('compile_output') or ''
        status_desc = res.get('status_description') or 'Executed'

        expected = tc.get('expected')
        passed = False
        if expected is not None:
            passed = (res.get('status_id') == 3 and _norm_output(stdout) == _norm_output(str(expected)))
        else:
            passed = res.get('status_id') == 3

        results.append({
            'index': i + 1,
            'input': tc_in,
            'expected': expected,
            'actual': stdout,
            'stderr': stderr,
            'compile_output': compile_out,
            'passed': passed,
            'status': status_desc,
            'time_ms': res.get('time_ms'),
            'memory_kb': res.get('memory_kb'),
        })

    return jsonify({'results': results, 'language': language}), 200

