"""
Instructor — Standalone Timed Exams.

Authoring + management of Exam entities: settings, availability window,
MCQ/coding questions, publish/unpublish, and per-student attempt results.

All routes are scoped to the instructor's institution and require the
'instructor' or 'institution_admin' role.
"""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, request, jsonify, g
from sqlalchemy import func

from app.auth.utils import require_role
from app.extensions import db
from app.models.exam import (
    Exam, ExamQuestion, ExamAttempt,
    normalize_mcq_options, normalize_mcq_correct_answer,
)
from app.models.user import User
from app.models.subject import Subject

exam_bp = Blueprint('instructor_exams', __name__)


def _parse_dt(raw):
    """Parse an ISO-8601 datetime (with/without 'Z' or offset) → naive UTC.

    Converts timezone-aware datetimes to UTC before stripping tzinfo so offsets
    like +05:30 are never silently corrupted.
    """
    if raw is None or raw == '':
        return None
    s = str(raw).replace('Z', '+00:00')
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _instructor_exam_subject_ids():
    from app.models.academic import SectionSubject
    return {
        row[0] for row in db.session.query(SectionSubject.subject_id).filter(
            SectionSubject.institution_id == g.institution_id,
            db.or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).all() if row[0]
    }


def _instructor_section_ids_for_subject(subject_id):
    """Return SectionSubject.section_id set for the instructor's sections in subject_id,
    or None for institution_admin / super_admin."""
    if g.role in ('institution_admin', 'super_admin'):
        return None
    if not subject_id:
        return set()
    from app.models.academic import SectionSubject
    return {
        row[0] for row in db.session.query(SectionSubject.section_id).filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == subject_id,
            db.or_(
                SectionSubject.instructor_id == g.user_id,
                SectionSubject.co_instructor_id == g.user_id,
            ),
        ).all() if row[0]
    }


def _instructor_allowed_student_ids(subject_id):
    """Return set of student_ids enrolled in the instructor's sections for subject_id,
    or None for institution_admin / super_admin."""
    allowed_section_ids = _instructor_section_ids_for_subject(subject_id)
    if allowed_section_ids is None:
        return None
    if not allowed_section_ids:
        return set()
    from app.models.academic import SectionStudent
    return {
        row[0] for row in db.session.query(SectionStudent.student_id).filter(
            SectionStudent.section_id.in_(allowed_section_ids)
        ).all() if row[0]
    }


def _exam_or_404(exam_id):
    from flask import abort
    exam = Exam.query.filter_by(
        id=exam_id, institution_id=g.institution_id
    ).first_or_404()
    if g.role == 'instructor' and exam.created_by != g.user_id:
        subj_ids = _instructor_exam_subject_ids()
        if not exam.subject_id or exam.subject_id not in subj_ids:
            abort(403, description='Forbidden: not assigned to this exam subject.')
    return exam


# ══════════════════════════════════════════════════════════════════
# EXAMS — CRUD
# ══════════════════════════════════════════════════════════════════

def _grade_weight(value):
    """Exam weightage as a FRACTION of the subject total (0..1).

    This used to be silently clamped, which turned an honest mistake -- sending
    25 to mean '25 marks' -- into 1.0, i.e. an exam worth 100% of the subject,
    with no error and a bogus over-allocation banner. Reject it instead.
    """
    if value is None or value == '':
        return 0.0
    import math as _math
    if isinstance(value, bool):
        raise ValueError('grade_weight must be a number between 0 and 1 (a fraction of the subject total).')
    try:
        w = float(value)
    except (TypeError, ValueError):
        raise ValueError('grade_weight must be a number between 0 and 1 (a fraction of the subject total).')
    if not _math.isfinite(w) or w < 0 or w > 1:
        raise ValueError(
            'grade_weight must be between 0 and 1 - it is a fraction of the subject '
            'total (0.25 means 25%%); got %s.' % w)
    return w

@exam_bp.route('/exams', methods=['GET'])
@require_role('instructor', 'institution_admin')
def list_exams():
    """List all exams for the institution (optionally filtered by subject_id)."""
    q = Exam.query.filter_by(institution_id=g.institution_id)
    if g.role == 'instructor':
        my_subj_ids = _instructor_exam_subject_ids()
        if my_subj_ids:
            q = q.filter(db.or_(Exam.created_by == g.user_id, Exam.subject_id.in_(my_subj_ids)))
        else:
            q = q.filter(Exam.created_by == g.user_id)
    subject_id = request.args.get('subject_id')
    if subject_id:
        q = q.filter_by(subject_id=subject_id)
    exams = q.order_by(Exam.created_at.desc()).all()

    # Attempt & question counts per exam (single grouped queries each — zero N+1)
    exam_ids = [e.id for e in exams]
    if g.role == 'instructor' and exam_ids:
        subj_allowed = {
            sid: _instructor_allowed_student_ids(sid)
            for sid in {e.subject_id for e in exams}
        }
        attempt_rows = (
            db.session.query(ExamAttempt.exam_id, ExamAttempt.student_id)
            .filter(ExamAttempt.exam_id.in_(exam_ids))
            .all()
        )
        exam_subj_map = {e.id: e.subject_id for e in exams}
        counts = {}
        for eid, stid in attempt_rows:
            allowed = subj_allowed.get(exam_subj_map.get(eid))
            if allowed is None or stid in allowed:
                counts[eid] = counts.get(eid, 0) + 1
    else:
        counts = dict(
            db.session.query(ExamAttempt.exam_id, func.count(ExamAttempt.id))
            .filter(ExamAttempt.exam_id.in_(exam_ids))
            .group_by(ExamAttempt.exam_id).all()
        ) if exam_ids else {}
    q_counts = dict(
        db.session.query(ExamQuestion.exam_id, func.count(ExamQuestion.id))
        .filter(ExamQuestion.exam_id.in_(exam_ids))
        .group_by(ExamQuestion.exam_id).all()
    ) if exam_ids else {}

    subjects = {s.id: s for s in Subject.query.filter(
        Subject.id.in_({e.subject_id for e in exams if e.subject_id})).all()} if exams else {}

    result = []
    for e in exams:
        d = e.to_dict(include_questions=False)
        d['question_count'] = q_counts.get(e.id, 0)
        d['attempt_count'] = counts.get(e.id, 0)
        subj = subjects.get(e.subject_id)
        d['subject_name'] = subj.name if subj else ''
        d['subject_code'] = subj.code if subj else ''
        d['subject_is_active'] = bool(getattr(subj, 'is_active', True)) if subj else True
        result.append(d)
    return jsonify({'exams': result, 'count': len(result)}), 200


@exam_bp.route('/exams', methods=['POST'])
@require_role('instructor', 'institution_admin')
def create_exam():
    """Create an exam (settings only — questions are added afterwards)."""
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    subject_id = data.get('subject_id')
    if not title:
        return jsonify({'error': 'title is required.'}), 400
    if not subject_id:
        return jsonify({'error': 'subject_id is required.'}), 400
    # Subject must belong to this institution
    subj = Subject.query.filter_by(id=subject_id, institution_id=g.institution_id).first()
    if not subj:
        return jsonify({'error': 'Subject not found for this institution.'}), 404
    if g.role == 'instructor' and subject_id not in _instructor_exam_subject_ids():
        return jsonify({'error': 'Forbidden: you are not assigned to this subject.'}), 403

    exam_type = data.get('exam_type') or 'mcq'
    if exam_type not in ('mcq', 'coding', 'mixed'):
        return jsonify({'error': 'exam_type must be mcq, coding, or mixed.'}), 400

    def _bounded_int(raw, default, lo, hi, field_name):
        val = default if raw is None else raw
        if isinstance(val, bool):
            raise ValueError(f'{field_name} must be an integer.')
        try:
            iv = int(val)
        except (TypeError, ValueError):
            raise ValueError(f'{field_name} must be an integer.')
        if iv < lo or iv > hi:
            raise ValueError(f'{field_name} must be between {lo} and {hi}.')
        return iv

    try:
        dur = _bounded_int(data.get('duration_minutes'), 30, 1, 600, 'duration_minutes')
        grace = _bounded_int(data.get('grace_seconds'), 15, 0, 300, 'grace_seconds')
        max_att = _bounded_int(data.get('max_attempts'), 1, 1, 50, 'max_attempts')
        pass_th = _bounded_int(data.get('pass_threshold'), 40, 0, 100, 'pass_threshold')
        max_viol = _bounded_int(data.get('max_violations'), 0, 0, 100, 'max_violations')
        exam = Exam(
            institution_id=g.institution_id,
            subject_id=subject_id,
            created_by=g.user_id,
            title=title,
            description=data.get('description'),
            exam_type=exam_type,
            duration_minutes=dur,
            grace_seconds=grace,
            max_attempts=max_att,
            pass_threshold=pass_th,
            shuffle_questions=bool(data.get('shuffle_questions', True)),
            is_published=False,
            grade_weight=_grade_weight(data.get('grade_weight')),
            proctor_focus_enabled=bool(data.get('proctor_focus_enabled', False)),
            proctor_lockdown_enabled=bool(data.get('proctor_lockdown_enabled', False)),
            max_violations=max_viol,
        )
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    try:
        exam.available_from = _parse_dt(data.get('available_from'))
        exam.due_at = _parse_dt(data.get('due_at'))
    except ValueError:
        return jsonify({'error': 'Invalid available_from/due_at format (expected ISO-8601).'}), 400
    if exam.available_from and exam.due_at and exam.due_at <= exam.available_from:
        return jsonify({'error': 'due_at must be strictly after available_from.'}), 400

    db.session.add(exam)
    db.session.commit()
    return jsonify({'exam': exam.to_dict()}), 201


@exam_bp.route('/exams/<exam_id>', methods=['GET'])
@require_role('instructor', 'institution_admin')
def get_exam(exam_id):
    """Full exam detail including questions (instructor view — with answers)."""
    exam = _exam_or_404(exam_id)
    subj = Subject.query.get(exam.subject_id)
    d = exam.to_dict(include_questions=True)
    d['subject_name'] = subj.name if subj else ''
    d['subject_code'] = subj.code if subj else ''
    if g.role == 'instructor':
        allowed_student_ids = _instructor_allowed_student_ids(exam.subject_id)
        if allowed_student_ids:
            d['attempt_count'] = exam.attempts.filter(ExamAttempt.student_id.in_(list(allowed_student_ids))).count()
        else:
            d['attempt_count'] = 0
    else:
        d['attempt_count'] = exam.attempts.count()
    return jsonify({'exam': d}), 200


@exam_bp.route('/exams/<exam_id>', methods=['PATCH'])
@require_role('instructor', 'institution_admin')
def update_exam(exam_id):
    """Update exam settings (whitelisted fields only)."""
    exam = _exam_or_404(exam_id)
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    data = request.get_json() or {}

    text_fields = ('title', 'description', 'exam_type')
    int_fields = ('duration_minutes', 'grace_seconds', 'max_attempts', 'pass_threshold')
    bool_fields = ('shuffle_questions', 'is_published',
                   'proctor_focus_enabled', 'proctor_lockdown_enabled')

    # Snapshot before applying, so the publish guard sees the transition.
    was_published = bool(exam.is_published)
    has_attempts = _exam_has_attempts(exam.id)

    if has_attempts:
        if 'questions' in data:
            return jsonify({
                'error': 'Cannot modify questions after students have started attempts.',
                'code': 'exam_locked',
            }), 409
        locked_fields = (
            'exam_type', 'duration_minutes', 'grace_seconds', 'max_attempts',
            'pass_threshold', 'shuffle_questions', 'proctor_focus_enabled',
            'proctor_lockdown_enabled', 'max_violations', 'grade_weight',
        )
        for lf in locked_fields:
            if lf in data and data[lf] is not None:
                cur_val = getattr(exam, lf)
                new_val = data[lf]
                try:
                    if isinstance(cur_val, bool):
                        new_val = bool(new_val)
                    elif isinstance(cur_val, int):
                        new_val = int(new_val)
                    elif isinstance(cur_val, float):
                        new_val = float(new_val)
                except (TypeError, ValueError):
                    pass
                if new_val != cur_val:
                    return jsonify({
                        'error': f'Cannot change {lf} after students have started attempts.',
                        'code': 'exam_locked',
                    }), 409
        if 'due_at' in data:
            try:
                new_due = _parse_dt(data['due_at'])
            except ValueError:
                return jsonify({'error': 'Invalid due_at format (expected ISO-8601).'}), 400
            if new_due != exam.due_at:
                return jsonify({
                    'error': 'Cannot change due_at after students have started attempts.',
                    'code': 'exam_locked',
                }), 409
        if 'is_archived' in data and bool(data['is_archived']) != bool(exam.is_archived):
            return jsonify({
                'error': 'Cannot change is_archived via PATCH after students have started attempts; use /archive.',
                'code': 'exam_locked',
            }), 409
        if 'is_published' in data and not bool(data['is_published']) and was_published:
            return jsonify({
                'error': 'Cannot unpublish an exam that already has student attempts; archive it instead.',
                'code': 'exam_locked',
            }), 409

    for f in text_fields:
        if f in data:
            val = data[f]
            if f == 'title':
                if not isinstance(val, str) or not val.strip():
                    return jsonify({'error': 'title cannot be empty.'}), 400
                val = val.strip()
            setattr(exam, f, val)
    if 'exam_type' in data and exam.exam_type not in ('mcq', 'coding', 'mixed'):
        return jsonify({'error': 'exam_type must be mcq, coding, or mixed.'}), 400
    _int_bounds = {
        'duration_minutes': (1, 600),
        'grace_seconds': (0, 300),
        'max_attempts': (1, 50),
        'pass_threshold': (0, 100),
    }
    for f in int_fields:
        if f in data and data[f] is not None:
            if isinstance(data[f], bool):
                return jsonify({'error': f'{f} must be an integer.'}), 400
            try:
                iv = int(data[f])
            except (TypeError, ValueError):
                return jsonify({'error': f'{f} must be an integer.'}), 400
            lo, hi = _int_bounds.get(f, (0, 10000))
            if iv < lo or iv > hi:
                return jsonify({'error': f'{f} must be between {lo} and {hi}.'}), 400
            setattr(exam, f, iv)
    if 'max_violations' in data and data['max_violations'] is not None:
        if isinstance(data['max_violations'], bool):
            return jsonify({'error': 'max_violations must be an integer.'}), 400
        try:
            mv = int(data['max_violations'])
        except (TypeError, ValueError):
            return jsonify({'error': 'max_violations must be an integer.'}), 400
        if mv < 0 or mv > 100:
            return jsonify({'error': 'max_violations must be between 0 and 100.'}), 400
        exam.max_violations = mv
    for f in bool_fields:
        if f in data:
            setattr(exam, f, bool(data[f]))
    if 'grade_weight' in data and data['grade_weight'] is not None:
        try:
            exam.grade_weight = _grade_weight(data['grade_weight'])
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

    # Publishing an empty exam would hand students a blank paper and a 0 score.
    if 'is_published' in data and bool(data['is_published']) and not was_published:
        q_count = ExamQuestion.query.filter_by(exam_id=exam.id).count()
        if q_count == 0:
            db.session.rollback()
            return jsonify({
                'error': 'Add at least one question before publishing this exam.',
                'question_count': 0,
            }), 400
    for f in ('available_from', 'due_at'):
        if f in data:
            try:
                setattr(exam, f, _parse_dt(data[f]))
            except ValueError:
                return jsonify({'error': f'Invalid {f} format (expected ISO-8601).'}), 400
    if exam.available_from and exam.due_at and exam.due_at <= exam.available_from:
        db.session.rollback()
        return jsonify({'error': 'due_at must be strictly after available_from.'}), 400

    db.session.commit()
    return jsonify({'exam': exam.to_dict()}), 200


def _exam_has_attempts(exam_id) -> bool:
    return db.session.query(ExamAttempt.id).filter_by(exam_id=exam_id).first() is not None


def _guard_paper_mutable(exam):
    if exam.is_published or _exam_has_attempts(exam.id):
        return jsonify({
            'error': 'Published or attempted exams cannot be modified. Unpublish (only if zero attempts) or clone to create a new version.',
            'code': 'exam_locked',
            'is_published': bool(exam.is_published),
            'has_attempts': _exam_has_attempts(exam.id),
        }), 409
    return None


@exam_bp.route('/exams/<exam_id>/archive', methods=['POST'])
@require_role('instructor', 'institution_admin')
def archive_exam(exam_id):
    """Archive an exam safely without destroying historical attempts or grades."""
    exam = _exam_or_404(exam_id)
    exam.is_archived = True
    db.session.commit()
    return jsonify({'exam': exam.to_dict(), 'archived': True}), 200


@exam_bp.route('/exams/<exam_id>/clone', methods=['POST'])
@require_role('instructor', 'institution_admin')
def clone_exam(exam_id):
    """Clone an exam and all its questions into a new unpublished draft."""
    src_exam = _exam_or_404(exam_id)
    cloned = Exam(
        institution_id=g.institution_id,
        subject_id=src_exam.subject_id,
        created_by=g.user_id,
        title=f'{src_exam.title} (Copy)',
        description=src_exam.description,
        exam_type=src_exam.exam_type,
        duration_minutes=src_exam.duration_minutes,
        grace_seconds=src_exam.grace_seconds,
        max_attempts=src_exam.max_attempts,
        pass_threshold=src_exam.pass_threshold,
        shuffle_questions=src_exam.shuffle_questions,
        proctor_focus_enabled=src_exam.proctor_focus_enabled,
        proctor_lockdown_enabled=src_exam.proctor_lockdown_enabled,
        max_violations=src_exam.max_violations,
        grade_weight=src_exam.grade_weight,
        is_published=False,
        is_archived=False,
    )
    db.session.add(cloned)
    db.session.flush()
    for q in ExamQuestion.query.filter_by(exam_id=src_exam.id).order_by(ExamQuestion.display_order).all():
        db.session.add(ExamQuestion(
            exam_id=cloned.id,
            question_type=q.question_type,
            prompt=q.prompt,
            options=q.options,
            correct_answer=q.correct_answer,
            language=q.language,
            starter_code=q.starter_code,
            test_cases=q.test_cases,
            explanation=q.explanation,
            points=q.points,
            display_order=q.display_order,
        ))
    db.session.commit()
    return jsonify({'exam': cloned.to_dict(include_questions=True)}), 201


@exam_bp.route('/exams/<exam_id>', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def delete_exam(exam_id):
    """Delete a draft exam with zero student attempts; block hard-delete once administered."""
    exam = _exam_or_404(exam_id)
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    if not exam:
        return jsonify({'error': 'Exam not found.'}), 404

    if _exam_has_attempts(exam.id):
        return jsonify({
            'error': 'Exams with student attempts cannot be hard-deleted; archive the exam instead.',
            'code': 'exam_has_attempts',
        }), 409

    # questions/attempts cascade via the ORM relationship, but grades and
    # proctor_events hold plain FKs to exams.id with no ON DELETE rule —
    # remove those rows first or the commit fails with ForeignKeyViolation.
    from app.models.grading import Grade
    from app.models.proctor_event import ProctorEvent
    Grade.query.filter_by(exam_id=exam.id).delete(synchronize_session=False)
    ProctorEvent.query.filter_by(exam_id=exam.id).delete(synchronize_session=False)

    db.session.delete(exam)   # cascade='all, delete-orphan' handles children
    db.session.commit()
    return jsonify({'message': 'Exam deleted.', 'id': exam_id}), 200


# ══════════════════════════════════════════════════════════════════
# QUESTIONS — CRUD + reorder
# ══════════════════════════════════════════════════════════════════

def _apply_question_fields(q, data):
    """Copy whitelisted fields while canonicalizing MCQ labels and answer keys."""
    if 'question_type' in data:
        q.question_type = data['question_type']
    if 'prompt' in data:
        q.prompt = data['prompt']
    if 'points' in data and data['points'] is not None:
        import math as _math
        if isinstance(data['points'], bool):
            raise ValueError('points must be a finite non-negative number.')
        pts = float(data['points'])
        if not _math.isfinite(pts) or pts < 0 or pts > 10000:
            raise ValueError('points must be a finite number between 0 and 10000.')
        q.points = pts
    if 'display_order' in data and data['display_order'] is not None:
        if isinstance(data['display_order'], bool):
            raise ValueError('display_order must be an integer.')
        q.display_order = int(data['display_order'])
    if 'explanation' in data:
        q.explanation = data['explanation']
    # MCQ. Normalize imported object options to strings so answer flags can
    # never be persisted as student-visible choices.
    if 'options' in data:
        q.options = (normalize_mcq_options(data['options'])
                     if q.question_type == 'mcq' else data['options'])
    if q.question_type == 'mcq' and ('options' in data or 'correct_answer' in data):
        raw_options = data.get('options', q.options)
        raw_answer = data.get('correct_answer', q.correct_answer)
        norm_opts = normalize_mcq_options(raw_options)
        if not isinstance(norm_opts, list) or len([o for o in norm_opts if str(o).strip()]) < 2:
            raise ValueError('MCQ questions require at least 2 non-empty options.')
        q.options = norm_opts
        norm_ans = normalize_mcq_correct_answer(raw_options, raw_answer)
        valid_indices = {str(i) for i in range(len(norm_opts))}
        if norm_ans is None or str(norm_ans) not in valid_indices:
            valid_letters = [chr(65 + i) for i in range(len(norm_opts))]
            raise ValueError(f'correct_answer must match a valid option ({", ".join(valid_letters)} or index 0..{len(norm_opts) - 1}).')
        q.correct_answer = norm_ans
    # Coding
    if 'language' in data:
        q.language = data['language']
    if 'starter_code' in data:
        q.starter_code = data['starter_code']
    if 'test_cases' in data:
        tc_val = data['test_cases']
        if tc_val is not None:
            if not isinstance(tc_val, list):
                raise ValueError('test_cases must be a list of objects.')
            for idx, tc in enumerate(tc_val):
                if not isinstance(tc, dict):
                    raise ValueError(f'test_cases[{idx}] must be an object.')
                if 'expected' not in tc and 'expected_output' not in tc:
                    raise ValueError(f'test_cases[{idx}] must include expected output.')
                if 'weight' in tc and tc['weight'] is not None:
                    import math as _math
                    if isinstance(tc['weight'], bool):
                        raise ValueError(f'test_cases[{idx}].weight must be numeric.')
                    try:
                        w = float(tc['weight'])
                    except (TypeError, ValueError):
                        raise ValueError(f'test_cases[{idx}].weight must be numeric.')
                    if not _math.isfinite(w) or w <= 0:
                        raise ValueError(f'test_cases[{idx}].weight must be > 0.')
        q.test_cases = tc_val


@exam_bp.route('/exams/<exam_id>/questions', methods=['POST'])
@require_role('instructor', 'institution_admin')
def add_question(exam_id):
    """Add a question to an exam. Appends at the end by default."""
    exam = _exam_or_404(exam_id)
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    if not exam:
        return jsonify({'error': 'Exam not found.'}), 404
    lock = _guard_paper_mutable(exam)
    if lock:
        return lock
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    qtype = data.get('question_type') or 'mcq'
    if qtype not in ('mcq', 'coding'):
        return jsonify({'error': 'question_type must be mcq or coding.'}), 400
    raw_prompt = data.get('prompt')
    prompt = raw_prompt.strip() if isinstance(raw_prompt, str) else ''
    if not prompt:
        return jsonify({'error': 'prompt is required.'}), 400

    max_order = db.session.query(func.max(ExamQuestion.display_order))\
        .filter_by(exam_id=exam.id).scalar() or 0

    try:
        raw_order = data.get('display_order')
        if isinstance(raw_order, bool):
            raise ValueError('display_order must be an integer.')
        order_val = int(raw_order) if raw_order is not None else max_order + 1
        raw_pts = data.get('points')
        if isinstance(raw_pts, bool):
            raise ValueError('points must be a number.')
        pts_val = float(raw_pts) if raw_pts is not None else 1.0
        q = ExamQuestion(
            exam_id=exam.id,
            question_type=qtype,
            display_order=order_val,
            points=pts_val,
        )
        _apply_question_fields(q, data)
    except (ValueError, TypeError) as exc:
        return jsonify({'error': str(exc)}), 400
    db.session.add(q)
    db.session.commit()
    return jsonify({'question': q.to_dict(instructor=True)}), 201


@exam_bp.route('/exams/questions/<qid>', methods=['PATCH'])
@require_role('instructor', 'institution_admin')
def update_question(qid):
    """Update a question (verify it belongs to this institution)."""
    q = ExamQuestion.query.get_or_404(qid)
    exam = _exam_or_404(q.exam_id)   # institution scoping
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    if not exam:
        return jsonify({'error': 'Exam not found.'}), 404
    lock = _guard_paper_mutable(exam)
    if lock:
        return lock
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    if 'question_type' in data and data['question_type'] not in ('mcq', 'coding'):
        return jsonify({'error': 'question_type must be mcq or coding.'}), 400
    try:
        _apply_question_fields(q, data)
    except (ValueError, TypeError) as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    db.session.commit()
    return jsonify({'question': q.to_dict(instructor=True)}), 200


@exam_bp.route('/exams/questions/<qid>', methods=['DELETE'])
@require_role('instructor', 'institution_admin')
def delete_question(qid):
    """Delete a question."""
    q = ExamQuestion.query.get_or_404(qid)
    exam = _exam_or_404(q.exam_id)   # institution scoping
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    if not exam:
        return jsonify({'error': 'Exam not found.'}), 404
    lock = _guard_paper_mutable(exam)
    if lock:
        return lock
    db.session.delete(q)
    db.session.commit()
    return jsonify({'message': 'Question deleted.', 'id': qid}), 200


@exam_bp.route('/exams/<exam_id>/questions/reorder', methods=['POST'])
@require_role('instructor', 'institution_admin')
def reorder_questions(exam_id):
    """Reorder questions. Body: { "order": [qid, qid, ...] }."""
    exam = _exam_or_404(exam_id)
    exam = Exam.query.filter_by(id=exam.id, institution_id=g.institution_id).with_for_update().first()
    if not exam:
        return jsonify({'error': 'Exam not found.'}), 404
    lock = _guard_paper_mutable(exam)
    if lock:
        return lock
    data = request.get_json() or {}
    order = data.get('order') or []
    if not isinstance(order, list):
        return jsonify({'error': 'order must be a list of question ids.'}), 400
    for idx, qid in enumerate(order):
        q = ExamQuestion.query.filter_by(id=qid, exam_id=exam.id).first()
        if q:
            q.display_order = idx + 1
    db.session.commit()
    questions = [q.to_dict(instructor=True) for q in exam.questions.all()]
    return jsonify({'questions': questions}), 200


# ══════════════════════════════════════════════════════════════════
# RESULTS — attempt review
# ══════════════════════════════════════════════════════════════════

@exam_bp.route('/exams/<exam_id>/attempts', methods=['GET'])
@require_role('instructor', 'institution_admin')
def exam_attempts(exam_id):
    """Per-student attempt results for grading review."""
    exam = _exam_or_404(exam_id)
    attempts_q = ExamAttempt.query.filter_by(exam_id=exam.id)
    if g.role == 'instructor':
        allowed_student_ids = _instructor_allowed_student_ids(exam.subject_id)
        if allowed_student_ids:
            attempts_q = attempts_q.filter(ExamAttempt.student_id.in_(list(allowed_student_ids)))
            attempts = attempts_q.order_by(
                ExamAttempt.submitted_at.desc().nullslast(),
                ExamAttempt.started_at.desc(),
            ).all()
        else:
            attempts = []
    else:
        attempts = attempts_q.order_by(
            ExamAttempt.submitted_at.desc().nullslast(),
            ExamAttempt.started_at.desc(),
        ).all()

    students = {u.id: u for u in User.query.filter(
        User.id.in_({a.student_id for a in attempts})).all()} if attempts else {}

    # Question text/options so the instructor can read what the student answered.
    questions = {q.id: q for q in ExamQuestion.query.filter_by(exam_id=exam.id).all()}

    # Proctoring violations recorded during these attempts (including exam-level events with NULL attempt_id).
    from app.models.proctor_event import ProctorEvent
    from sqlalchemy import or_
    violation_by_attempt = {}
    if attempts:
        attempt_ids = [a.id for a in attempts]
        student_ids = list({a.student_id for a in attempts})
        attempts_by_student = {}
        for a in attempts:
            attempts_by_student.setdefault(a.student_id, []).append(a)

        vrows = ProctorEvent.query.filter(
            ProctorEvent.exam_id == exam.id,
            or_(
                ProctorEvent.attempt_id.in_(attempt_ids),
                db.and_(ProctorEvent.attempt_id.is_(None), ProctorEvent.student_id.in_(student_ids)),
            ),
        ).order_by(ProctorEvent.recorded_at).all()

        for v in vrows:
            target_attempt_id = v.attempt_id
            if target_attempt_id is None:
                cands = attempts_by_student.get(v.student_id) or []
                matched = None
                if v.recorded_at:
                    for cand in cands:
                        if cand.started_at and v.recorded_at >= cand.started_at and (
                            cand.submitted_at is None or v.recorded_at <= cand.submitted_at
                        ):
                            matched = cand
                            break
                if matched is None and cands:
                    matched = cands[0]
                if matched is not None:
                    target_attempt_id = matched.id
            if target_attempt_id is not None:
                violation_by_attempt.setdefault(target_attempt_id, []).append({
                    'event_type': v.event_type,
                    'severity': v.severity,
                    'payload': v.payload or {},
                    'recorded_at': v.recorded_at.isoformat() + 'Z' if v.recorded_at else None,
                })

    exam_total_question_points = sum(float(q.points or 0) for q in questions.values())
    result = []
    for a in attempts:
        u = students.get(a.student_id)

        # attempt.answers is {question_id: {answer|code, correct, earned, points, results|test_results, ...}}
        # after grading. Hydrate it into readable per-question rows.
        answers = []
        stored = a.answers if isinstance(a.answers, dict) else {}
        for qid, detail in stored.items():
            q = questions.get(qid)
            if not isinstance(detail, dict):
                detail = {'answer': detail}
            options = q.options if q is not None and isinstance(q.options, list) else []
            is_coding = q is not None and q.question_type == 'coding'
            given = detail.get('code') if (is_coding and detail.get('code') is not None) else detail.get('answer')
            if given is None and detail.get('code') is not None:
                given = detail.get('code')

            def _as_index(value):
                """correct_answer is stored as a letter ("A") or index ("0")."""
                if value is None:
                    return None
                if isinstance(value, int):
                    return value
                text = str(value).strip().upper()
                if text.isdigit():
                    return int(text)
                if len(text) == 1 and 'A' <= text <= 'Z':
                    return ord(text) - ord('A')
                return None

            def _as_text(value):
                idx = _as_index(value)
                if idx is not None and 0 <= idx < len(options):
                    return options[idx]
                return value

            max_q_pts = detail.get('max_points')
            if max_q_pts is None:
                max_q_pts = q.points if (q is not None and q.points is not None) else detail.get('points')
            earned_pts = detail.get('earned')
            if earned_pts is None:
                if detail.get('correct') is True:
                    earned_pts = detail.get('points') if detail.get('points') is not None else max_q_pts
                elif detail.get('correct') is False:
                    earned_pts = 0
                elif detail.get('points') is not None:
                    earned_pts = detail.get('points')
            test_results = detail.get('results') if detail.get('results') is not None else detail.get('test_results')

            correct_answer = getattr(q, 'correct_answer', None) if q is not None else None
            answers.append({
                'question_id': qid,
                'display_order': q.display_order if q is not None else 9999,
                'prompt': q.prompt if q is not None else '(question deleted)',
                'question_type': q.question_type if q is not None else None,
                'options': options,
                'student_answer': given,
                'student_answer_text': _as_text(given),
                'correct_answer': correct_answer,
                'correct_answer_text': _as_text(correct_answer),
                'is_correct': detail.get('correct'),
                'earned': earned_pts,
                'points': max_q_pts,
                'test_results': test_results,
            })
        answers.sort(key=lambda r: (r.get('display_order', 9999), r['prompt'] or ''))

        eff_max_pts = a.max_points if (a.max_points is not None and a.max_points > 0) else (exam_total_question_points or None)
        eff_total_pts = a.total_points
        if (eff_total_pts is None or (eff_total_pts == 0 and any((ans.get('earned') or 0) > 0 for ans in answers))):
            earned_vals = [float(ans['earned']) for ans in answers if ans.get('earned') is not None]
            if earned_vals:
                eff_total_pts = sum(earned_vals)

        result.append({
            'attempt_id': a.id,
            'student_id': a.student_id,
            'student_name': (u.full_name if u else 'Unknown'),
            'student_email': (u.email if u else ''),
            'status': a.status,
            'score': a.score,
            'total_points': eff_total_pts,
            'max_points': eff_max_pts,
            'passed': bool(a.passed),
            'answers': answers,
            'answered_count': len(answers),
            'violations': violation_by_attempt.get(a.id, []),
            'violation_count': len(violation_by_attempt.get(a.id, [])),
            'started_at': a.started_at.isoformat() + 'Z' if a.started_at else None,
            'submitted_at': a.submitted_at.isoformat() + 'Z' if a.submitted_at else None,
        })

    # ── One row per student: the instructor thinks in students, not attempts ──
    grouped = {}
    for row in result:
        sid = row['student_id']
        grp = grouped.setdefault(sid, {
            'student_id': sid,
            'student_name': row['student_name'],
            'student_email': row['student_email'],
            'attempts': [],
        })
        grp['attempts'].append(row)

    students = []
    for grp in grouped.values():
        ats = grp['attempts']
        scored = [x for x in ats if x['score'] is not None]
        best = max(scored, key=lambda x: x['score']) if scored else None
        latest = max(
            ats,
            key=lambda x: (x['submitted_at'] or x['started_at'] or ''),
        )
        students.append({
            'student_id': grp['student_id'],
            'student_name': grp['student_name'],
            'student_email': grp['student_email'],
            'attempts_count': len(ats),
            'attempts_used': len([x for x in ats if x['status'] in ('submitted', 'expired')]),
            'best_score': best['score'] if best else None,
            'best_attempt_id': best['attempt_id'] if best else None,
            'best_passed': bool(best['passed']) if best else False,
            'latest_status': latest['status'],
            'latest_submitted_at': max(
                (x['submitted_at'] for x in ats if x['submitted_at']),
                default=None,
            ),
            'violation_count': sum(x['violation_count'] for x in ats),
            'best_violations': best['violation_count'] if best else 0,
            'attempts': sorted(
                ats,
                key=lambda x: (x['submitted_at'] or x['started_at'] or ''),
                reverse=True,
            ),
        })

    students.sort(key=lambda x: (x['best_score'] is None, -(x['best_score'] or 0)))
    return jsonify({
        'attempts': result,
        'students': students,
        'count': len(result),
        'student_count': len(students),
        'exam': exam.to_dict(),
    }), 200


# ══════════════════════════════════════════════════════════════════
# TIMED EXAMS — LIVE MONITOR & FORCE SUBMIT
# ══════════════════════════════════════════════════════════════════

def _iso_z(dt):
    return (dt.isoformat() + 'Z') if dt else None


@exam_bp.route('/exams/<exam_id>/live', methods=['GET'])
@require_role('instructor', 'institution_admin')
def exam_live_monitor(exam_id):
    """Real-time live monitor snapshot for an active/scheduled timed exam."""
    from app.models.academic import SectionSubject, SectionStudent
    from app.models.proctor_event import ProctorEvent
    from app.models.user import User

    exam = _exam_or_404(exam_id)
    now = datetime.utcnow()
    grace = int(getattr(exam, 'grace_seconds', 15) if getattr(exam, 'grace_seconds', None) is not None else 15)
    total_questions = ExamQuestion.query.filter_by(exam_id=exam.id).count()

    # Enrolled students across sections assigned to this subject
    ss_q = SectionSubject.query.filter_by(
        subject_id=exam.subject_id, institution_id=g.institution_id
    )
    allowed_section_ids = None
    if g.role == 'instructor':
        allowed_section_ids = _instructor_section_ids_for_subject(exam.subject_id)
        if allowed_section_ids:
            ss_q = ss_q.filter(SectionSubject.section_id.in_(allowed_section_ids))
            ss_rows = ss_q.all()
        else:
            ss_rows = []
    else:
        ss_rows = ss_q.all()
    section_ids = [r.section_id for r in ss_rows]
    enrolled_ids = set()
    if section_ids:
        for (sid,) in db.session.query(SectionStudent.student_id).filter(
            SectionStudent.section_id.in_(section_ids)
        ).all():
            enrolled_ids.add(sid)

    if g.role == 'instructor':
        attempts = (
            ExamAttempt.query.filter(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.student_id.in_(list(enrolled_ids)),
            ).order_by(ExamAttempt.started_at.desc()).all()
            if enrolled_ids else []
        )
    else:
        attempts = ExamAttempt.query.filter_by(exam_id=exam.id).order_by(ExamAttempt.started_at.desc()).all()
    latest_by_student = {}
    for a in attempts:
        enrolled_ids.add(a.student_id)
        if a.student_id not in latest_by_student:
            latest_by_student[a.student_id] = a

    users = {
        u.id: u for u in User.query.filter(User.id.in_(list(enrolled_ids))).all()
    } if enrolled_ids else {}

    # Violation counts & latest violation per student
    if g.role == 'instructor':
        viol_rows = (
            ProctorEvent.query.filter(
                ProctorEvent.exam_id == exam.id,
                ProctorEvent.student_id.in_(list(enrolled_ids)),
            ).order_by(ProctorEvent.recorded_at.desc()).all()
            if enrolled_ids else []
        )
    else:
        viol_rows = ProctorEvent.query.filter_by(exam_id=exam.id).order_by(ProctorEvent.recorded_at.desc()).all()
    viol_count = {}
    latest_viol = {}
    for v in viol_rows:
        viol_count[v.student_id] = viol_count.get(v.student_id, 0) + 1
        if v.student_id not in latest_viol:
            latest_viol[v.student_id] = {
                'event_type': v.event_type,
                'severity': v.severity,
                'recorded_at': _iso_z(v.recorded_at),
            }

    students = []
    active_count = submitted_count = expired_count = flagged_count = 0
    for sid in enrolled_ids:
        u = users.get(sid)
        att = latest_by_student.get(sid)
        v_cnt = viol_count.get(sid, 0)
        ans = (att.answers or {}) if att else {}
        answered_count = sum(1 for v in ans.values() if v not in (None, '', {}))
        snap_len = len(att.question_snapshot) if (att and isinstance(att.question_snapshot, list) and att.question_snapshot) else total_questions
        rem_sec = None
        in_grace = False
        if att and att.status == 'in_progress':
            active_count += 1
            if att.expires_at:
                diff = int((att.expires_at - now).total_seconds())
                rem_sec = max(0, diff)
                in_grace = diff < 0 and (now <= att.expires_at + timedelta(seconds=grace))
        elif att and att.status == 'submitted':
            submitted_count += 1
        elif att and att.status == 'expired':
            expired_count += 1

        needs_attention = v_cnt > 0 or (in_grace and att and att.status == 'in_progress')
        if needs_attention:
            flagged_count += 1

        students.append({
            'student_id': sid,
            'full_name': u.full_name if u else 'Student',
            'email': u.email if u else '',
            'roll_number': getattr(u, 'roll_number', None) if u else None,
            'attempt_id': att.id if att else None,
            'status': att.status if att else 'not_started',
            'started_at': _iso_z(att.started_at) if att else None,
            'expires_at': _iso_z(att.expires_at) if att else None,
            'submitted_at': _iso_z(att.submitted_at) if att else None,
            'remaining_seconds': rem_sec,
            'in_grace': in_grace,
            'answered_count': answered_count,
            'total_questions': snap_len,
            'violations_count': v_cnt,
            'latest_violation': latest_viol.get(sid),
            'needs_attention': needs_attention,
            'score': att.score if att else None,
            'passed': att.passed if att else None,
        })

    # Sort: flagged active first, then active, then submitted/expired, then not_started
    order_rank = {'in_progress': 0, 'submitted': 1, 'expired': 2, 'not_started': 3}
    students.sort(key=lambda r: (0 if r['needs_attention'] else 1, order_rank.get(r['status'], 9), r['full_name'].lower()))

    return jsonify({
        'exam': exam.to_dict(include_questions=False),
        'server_now': _iso_z(now),
        'summary': {
            'total_enrolled': len(enrolled_ids),
            'active_count': active_count,
            'submitted_count': submitted_count,
            'expired_count': expired_count,
            'not_started_count': max(0, len(enrolled_ids) - active_count - submitted_count - expired_count),
            'flagged_count': flagged_count,
        },
        'students': students,
    }), 200


@exam_bp.route('/exams/<exam_id>/force-submit', methods=['POST'])
@require_role('instructor', 'institution_admin')
def exam_force_submit(exam_id):
    """Force-submit one in-progress exam attempt (or all active attempts) immediately."""
    from app.models.academic import SectionStudent
    from app.student.exams import _finalize_attempt

    exam = _exam_or_404(exam_id)
    data = request.get_json(silent=True) or {}
    attempt_id = data.get('attempt_id')
    student_id = data.get('student_id')
    submit_all = bool(data.get('all'))

    allowed_student_ids = None
    if g.role == 'instructor':
        allowed_section_ids = _instructor_section_ids_for_subject(exam.subject_id)
        allowed_student_ids = set()
        if allowed_section_ids:
            for (sid,) in db.session.query(SectionStudent.student_id).filter(
                SectionStudent.section_id.in_(allowed_section_ids)
            ).all():
                allowed_student_ids.add(sid)

    q = ExamAttempt.query.filter_by(exam_id=exam.id, status='in_progress')
    if attempt_id:
        if allowed_student_ids is not None:
            cand = ExamAttempt.query.filter_by(exam_id=exam.id, id=attempt_id).first()
            if cand and cand.student_id not in allowed_student_ids:
                return jsonify({'error': 'Forbidden: student is outside your assigned sections.'}), 403
        targets = q.filter_by(id=attempt_id).all()
    elif student_id:
        if allowed_student_ids is not None and student_id not in allowed_student_ids:
            return jsonify({'error': 'Forbidden: student is outside your assigned sections.'}), 403
        targets = q.filter_by(student_id=student_id).all()
    elif submit_all:
        if allowed_student_ids is not None:
            targets = q.filter(ExamAttempt.student_id.in_(list(allowed_student_ids))).all() if allowed_student_ids else []
        else:
            targets = q.all()
    else:
        return jsonify({'error': 'Provide attempt_id, student_id, or all=true.'}), 400

    now = datetime.utcnow()
    finalized_ids = []
    pending_ids = []
    errors = []
    orig_user_id = getattr(g, 'user_id', None)
    for att in targets:
        try:
            g.user_id = att.student_id
            fin, err = _finalize_attempt(exam, att, att.answers or {}, force_expired=False, submitted_at=now)
        finally:
            g.user_id = orig_user_id
        if err:
            errors.append({'attempt_id': att.id, 'error': 'Grading deferred'})
        elif fin:
            finalized_ids.append(fin.id)
        elif att.status == 'grading_pending':
            pending_ids.append(att.id)
            errors.append({'attempt_id': att.id, 'error': 'runner_disabled'})

    return jsonify({
        'submitted_count': len(finalized_ids),
        'attempt_ids': finalized_ids,
        'pending_ids': pending_ids,
        'errors': errors,
    }), 200
