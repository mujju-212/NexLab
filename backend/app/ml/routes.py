"""
ML Blueprint — routes for all ML inference endpoints.

Endpoints:
  POST /api/ml/focus-score          — behavioral signals → score + alerts
  POST /api/ml/update-mastery       — update concept mastery after submission
  GET  /api/ml/mastery-map/<id>     — get mastery map for a student
  GET  /api/ml/weak-concepts        — get student's weak concepts
  POST /api/ml/compute-rank         — recompute holistic rank
  POST /api/ml/plagiarism-check     — pairwise plagiarism check for a session
  POST /api/ml/code-quality         — analyze code quality metrics
  POST /api/ml/compare-code         — compare exactly 2 code snippets
  GET  /api/ml/session-focus/<id>   — get all focus scores for a session
"""
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_auth, require_role
from app.extensions import db
from app.models.knowledge import FocusScore
from app.ml.focus_model import predict_focus_score, get_alerts
from app.ml.knowledge_tracing import update_concept_mastery, get_mastery_map, get_weak_concepts
from app.ml.ranking import compute_holistic_rank, compute_rankings_for_section_subject
from app.ml.plagiarism import check_session_plagiarism, check_two_codes
from app.ml.code_quality import analyze_code_quality, quality_to_score
from datetime import datetime
import math
import statistics

ml_bp = Blueprint('ml', __name__)


# ── 1. Focus Scoring ──────────────────────────────────────────────────────────

@ml_bp.route('/focus-score', methods=['POST'])
@require_auth
def focus_score():
    """
    Receive 6 behavioral signals from student browser every 30s.
    Returns focus score (0-100) and alert codes.
    Also relays to instructor room via SocketIO.

    Body: {
        session_id,
        signals: {
            tab_switches_per_min, idle_seconds, typing_speed_wpm,
            backspace_ratio, copy_paste_count, window_focus_ratio
        }
    }
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    signals    = data.get('signals', {})
    session_id = data.get('session_id')

    if not isinstance(signals, dict) or not signals:
        return jsonify({'error': 'signals required'}), 400
    if session_id is not None and not isinstance(session_id, str):
        return jsonify({'error': 'session_id must be a string'}), 400

    # Auto-resolve session_id if not explicitly provided
    if not session_id:
        from app.models.session import SessionAttendance
        att = SessionAttendance.query.filter_by(student_id=g.user_id, left_at=None).order_by(SessionAttendance.joined_at.desc()).first()
        if not att:
            att = SessionAttendance.query.filter_by(student_id=g.user_id).order_by(SessionAttendance.joined_at.desc()).first()
        if att:
            session_id = att.session_id
        else:
            from app.models.academic import SectionStudent, SectionSubject
            from app.models.session import LabSession
            my_secs = [s.section_id for s in SectionStudent.query.filter_by(student_id=g.user_id).all()]
            if my_secs:
                active_s = LabSession.query.join(
                    SectionSubject, SectionSubject.id == LabSession.section_subject_id
                ).filter(
                    SectionSubject.section_id.in_(my_secs),
                    LabSession.status == 'active'
                ).order_by(LabSession.started_at.desc()).first()
                if active_s:
                    session_id = active_s.id

    # Validate session tenancy, enrollment, and feature flag before ML inference
    if session_id:
        from app.models.session import LabSession as _MlLS
        from app.models.academic import SectionSubject as _MlSS, SectionStudent as _MlSSt
        _ml_sess = _MlLS.query.filter_by(id=session_id).first()
        if not _ml_sess or _ml_sess.status != 'active' or not _require_tenant_match(_ml_sess.institution_id):
            return jsonify({'error': 'Active session not found'}), 404
        if g.role == 'student':
            _ml_ss = _MlSS.query.get(_ml_sess.section_subject_id)
            if not _ml_ss or not _MlSSt.query.filter_by(
                section_id=_ml_ss.section_id, student_id=g.user_id
            ).first():
                return jsonify({'error': 'Not enrolled in this session'}), 403
        elif g.role not in ('instructor', 'institution_admin', 'platform_admin'):
            return jsonify({'error': 'Access denied'}), 403
        if _ml_sess.focus_ml_enabled is False:
            return jsonify({'error': 'Focus scoring is disabled for this session'}), 403

    _bounds = {
        'window_focus_ratio': (0.0, 1.0),
        'backspace_ratio': (0.0, 1.0),
        'tab_switches_per_min': (0.0, 1000.0),
        'idle_seconds': (0.0, 86400.0),
        'typing_speed_wpm': (0.0, 500.0),
        'copy_paste_count': (0.0, 1000.0),
    }
    clean_signals = {}
    for k, v in signals.items():
        if isinstance(v, bool):
            return jsonify({'error': f'signal {k} must be numeric'}), 400
        try:
            fv = float(v)
        except (ValueError, TypeError):
            return jsonify({'error': f'signal {k} must be numeric'}), 400
        if not math.isfinite(fv):
            return jsonify({'error': f'signal {k} must be a finite number'}), 400
        lo, hi = _bounds.get(k, (0.0, 100.0))
        clean_signals[k] = max(lo, min(hi, fv))
    signals = clean_signals

    try:
        score = float(predict_focus_score(signals))
        if not math.isfinite(score):
            return jsonify({'error': 'Computed focus score is invalid'}), 400
        score = max(0.0, min(100.0, score))
        alerts = get_alerts(signals, score)
    except (ValueError, TypeError):
        return jsonify({'error': 'signals must contain numeric values'}), 400

    # Persist to DB when session is identified
    if session_id:
        try:
            # float(): predict_focus_score returns numpy.float64, which psycopg2
            # cannot adapt ("schema np does not exist").
            record = FocusScore(
                student_id=g.user_id,
                session_id=session_id,
                focus_score=float(score),
                signals=signals,
                recorded_at=datetime.utcnow()
            )
            db.session.add(record)
            db.session.commit()

            # Relay to instructor via Socket.io
            from app.extensions import socketio
            socketio.emit('student_focus_update', {
                'student_id':  g.user_id,
                'focus_score': score,
                'alerts':      alerts,
                'signals':     signals,
                'timestamp':   datetime.utcnow().isoformat(),
            }, room=f"session_{session_id}_instructor")
        except Exception:
            db.session.rollback()

    return jsonify({'focus_score': score, 'alerts': alerts}), 200


MAX_CODE_CHARS = 100_000


def _require_tenant_match(entity_institution_id) -> bool:
    if g.role == 'platform_admin':
        return True
    return bool(g.institution_id and entity_institution_id == g.institution_id)


def _instructor_assigned_ss_ids() -> set:
    from app.models.academic import SectionSubject
    rows = SectionSubject.query.filter(
        SectionSubject.institution_id == g.institution_id,
        db.or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        ),
    ).all()
    return {r.id for r in rows}


def _instructor_can_access_ss(ss) -> bool:
    if g.role in ('platform_admin', 'institution_admin'):
        return True
    return bool(ss and (ss.instructor_id == g.user_id or ss.co_instructor_id == g.user_id))


def _instructor_can_access_student(student_id: str) -> bool:
    if g.role in ('platform_admin', 'institution_admin'):
        return True
    from app.models.academic import SectionSubject, SectionStudent
    assigned = SectionSubject.query.filter(
        SectionSubject.institution_id == g.institution_id,
        db.or_(
            SectionSubject.instructor_id == g.user_id,
            SectionSubject.co_instructor_id == g.user_id,
        ),
    ).all()
    sec_ids = [s.section_id for s in assigned if s.section_id]
    if not sec_ids:
        return False
    return SectionStudent.query.filter(
        SectionStudent.section_id.in_(sec_ids),
        SectionStudent.student_id == student_id,
    ).first() is not None


@ml_bp.route('/session-focus/<session_id>', methods=['GET'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def session_focus(session_id):
    """
    Get all focus score records for a session.
    Instructor uses this to build timeline charts.
    """
    from app.models.session import LabSession
    sess = LabSession.query.get_or_404(session_id)
    if not _require_tenant_match(sess.institution_id):
        return jsonify({'error': 'Session not found'}), 404
    if g.role == 'instructor' and sess.section_subject_id not in _instructor_assigned_ss_ids():
        return jsonify({'error': 'Session not found'}), 404
    student_id = request.args.get('student_id')
    query = FocusScore.query.filter_by(session_id=session_id)
    if student_id:
        query = query.filter_by(student_id=student_id)
    records = query.order_by(FocusScore.recorded_at).all()

    return jsonify({'focus_records': [
        {
            'student_id':  r.student_id,
            'focus_score': r.focus_score,
            'signals':     r.signals,
            'recorded_at': r.recorded_at.isoformat() if r.recorded_at else None,
        } for r in records
    ]}), 200


# ── 2. Knowledge Tracing ──────────────────────────────────────────────────────

@ml_bp.route('/update-mastery', methods=['POST'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def update_mastery():
    """
    Update concept mastery after a student submits an experiment.
    Restricted to instructor/admin roles to prevent student mastery forgery.

    Body: {
        student_id?: str,
        concept_tags: ['loops', 'recursion', ...],
        result: {
            passed: bool,
            score_pct: 0.0-1.0,
            attempt_count: int,
            hints_used: int,
            difficulty: 1-4
        }
    }
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    target_student_id = data.get('student_id') or g.user_id
    if not isinstance(target_student_id, str) or not target_student_id.strip():
        return jsonify({'error': 'student_id must be a string'}), 400
    eff_inst = g.institution_id
    if target_student_id != g.user_id:
        from app.models.user import User
        target_user = User.query.get_or_404(target_student_id)
        if not _require_tenant_match(target_user.institution_id):
            return jsonify({'error': 'Student not found'}), 404
        if g.role == 'instructor' and not _instructor_can_access_student(target_student_id):
            return jsonify({'error': 'Student not found'}), 404
        eff_inst = target_user.institution_id if (g.role == 'platform_admin' and not g.institution_id) else g.institution_id
    concept_tags = data.get('concept_tags', [])
    result_payload = data.get('result', {})
    if not isinstance(concept_tags, list) or not isinstance(result_payload, dict):
        return jsonify({'error': 'concept_tags must be a list and result must be an object'}), 400
    if not all(isinstance(t, str) and t.strip() for t in concept_tags):
        return jsonify({'error': 'concept_tags must contain non-empty strings'}), 400
    try:
        raw_score_pct = result_payload.get('score_pct', 0.0)
        raw_attempts = result_payload.get('attempt_count', 1)
        raw_hints = result_payload.get('hints_used', 0)
        raw_difficulty = result_payload.get('difficulty', 1)
        if any(isinstance(v, bool) for v in (raw_score_pct, raw_attempts, raw_hints, raw_difficulty)):
            return jsonify({'error': 'result fields must have valid numeric values'}), 400
        score_pct = float(raw_score_pct)
        attempt_count = int(raw_attempts)
        hints_used = int(raw_hints)
        difficulty = int(raw_difficulty)
        if not math.isfinite(score_pct) or score_pct < 0.0 or score_pct > 1.0:
            return jsonify({'error': 'score_pct must be a finite number between 0.0 and 1.0'}), 400
        if attempt_count < 1:
            return jsonify({'error': 'attempt_count must be >= 1'}), 400
        if hints_used < 0:
            return jsonify({'error': 'hints_used must be >= 0'}), 400
        if difficulty < 1 or difficulty > 4:
            return jsonify({'error': 'difficulty must be between 1 and 4'}), 400
        cleaned_result = {
            'passed': bool(result_payload.get('passed', False)),
            'score_pct': score_pct,
            'attempt_count': attempt_count,
            'hints_used': hints_used,
            'difficulty': difficulty,
        }
        result = update_concept_mastery(
            student_id=target_student_id,
            institution_id=eff_inst,
            concept_tags=concept_tags,
            result=cleaned_result
        )
    except (ValueError, TypeError):
        return jsonify({'error': 'result fields must have valid numeric values'}), 400
    return jsonify({'updated_concepts': result}), 200


@ml_bp.route('/mastery-map/<student_id>', methods=['GET'])
@require_auth
def mastery_map(student_id):
    """
    Get concept mastery map for a student.
    Students can only view their own. Instructors can view students in their assigned sections.
    """
    if g.role in ('student', 'platform_user') and g.user_id != student_id:
        return jsonify({'error': 'Forbidden'}), 403
    if g.user_id != student_id and g.role != 'platform_admin':
        from app.models.user import User
        student = User.query.get_or_404(student_id)
        if not _require_tenant_match(student.institution_id):
            return jsonify({'error': 'Student not found'}), 404
        if g.role == 'instructor' and not _instructor_can_access_student(student_id):
            return jsonify({'error': 'Student not found'}), 404
    mastery = get_mastery_map(student_id)
    weak    = get_weak_concepts(student_id)
    return jsonify({'mastery_map': mastery, 'weak_concepts': weak}), 200


@ml_bp.route('/weak-concepts', methods=['GET'])
@require_auth
def my_weak_concepts():
    """Get current student's weak concepts (< 50% mastery)"""
    try:
        threshold = float(request.args.get('threshold', 50.0))
    except (ValueError, TypeError):
        return jsonify({'error': 'threshold must be a number'}), 400
    if not math.isfinite(threshold) or threshold < 0.0 or threshold > 100.0:
        return jsonify({'error': 'threshold must be a finite number between 0 and 100'}), 400
    weak = get_weak_concepts(g.user_id, threshold)
    return jsonify({'weak_concepts': weak}), 200


# ── 3. Holistic Ranking ───────────────────────────────────────────────────────

@ml_bp.route('/compute-rank', methods=['POST'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def compute_rank():
    """
    Compute (or recompute) holistic rank for a student in a section-subject.
    Called by background job after each session ends.
    Can also be triggered manually by instructor.
    """
    from app.models.academic import SectionSubject
    from app.models.user import User
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    student_id = data.get('student_id')
    section_subject_id = data.get('section_subject_id')
    if not isinstance(student_id, str) or not isinstance(section_subject_id, str):
        return jsonify({'error': 'student_id and section_subject_id must be strings'}), 400
    ss = SectionSubject.query.get_or_404(section_subject_id)
    student = User.query.get_or_404(student_id)
    if not _require_tenant_match(ss.institution_id) or not _require_tenant_match(student.institution_id):
        return jsonify({'error': 'Resource not found'}), 404
    if g.role == 'instructor' and not _instructor_can_access_ss(ss):
        return jsonify({'error': 'Resource not found'}), 404
    eff_inst = ss.institution_id if (g.role == 'platform_admin' and not g.institution_id) else g.institution_id
    score = compute_holistic_rank(
        student_id=student_id,
        section_subject_id=section_subject_id,
        institution_id=eff_inst
    )
    return jsonify({'rank_score': score}), 200


@ml_bp.route('/compute-rank/batch', methods=['POST'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def compute_rank_batch():
    """
    Recompute holistic rank for ALL students in a section-subject.
    Called by background job after session ends.
    """
    from app.models.academic import SectionStudent, SectionSubject
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    section_subject_id = data.get('section_subject_id')
    if not isinstance(section_subject_id, str) or not section_subject_id.strip():
        return jsonify({'error': 'section_subject_id must be a string'}), 400

    ss = SectionSubject.query.get_or_404(section_subject_id)
    if not _require_tenant_match(ss.institution_id):
        return jsonify({'error': 'Section subject not found'}), 404
    if g.role == 'instructor' and not _instructor_can_access_ss(ss):
        return jsonify({'error': 'Section subject not found'}), 404
    eff_inst = ss.institution_id if (g.role == 'platform_admin' and not g.institution_id) else g.institution_id
    enrollments = SectionStudent.query.filter_by(section_id=ss.section_id).all()

    results = {}
    try:
        rows = compute_rankings_for_section_subject(section_subject_id, eff_inst)
        score_map = {
            r['student_id']: (float(r['rank_score']) if r.get('rank_score') is not None else 0.0)
            for r in rows
            if isinstance(r, dict) and r.get('student_id') is not None
        }
        for enrollment in enrollments:
            results[enrollment.student_id] = score_map.get(enrollment.student_id, 0.0)
    except Exception:
        for enrollment in enrollments:
            results[enrollment.student_id] = 'error'
        return jsonify({'error': 'Failed to compute rankings', 'results': results, 'count': len(results)}), 500

    return jsonify({'results': results, 'count': len(results)}), 200


# ── 4. Plagiarism Detection ───────────────────────────────────────────────────

@ml_bp.route('/plagiarism-check', methods=['POST'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def plagiarism_check():
    """
    Run two-stage plagiarism check (difflib + TF-IDF cosine)
    on all final submissions for a session+experiment.
    Flags pairs above 80% similarity.
    """
    from app.models.session import LabSession
    from app.models.experiment import Experiment
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    session_id = data.get('session_id')
    experiment_id = data.get('experiment_id')
    if not isinstance(session_id, str):
        return jsonify({'error': 'session_id must be a string'}), 400
    sess = LabSession.query.get_or_404(session_id)
    if not experiment_id:
        experiment_id = sess.experiment_id
    if not isinstance(experiment_id, str):
        return jsonify({'error': 'experiment_id is required (session has no linked experiment)'}), 400
    exp = Experiment.query.get_or_404(experiment_id)
    if not _require_tenant_match(sess.institution_id) or not _require_tenant_match(exp.institution_id):
        return jsonify({'error': 'Resource not found'}), 404
    if g.role == 'instructor' and sess.section_subject_id not in _instructor_assigned_ss_ids():
        return jsonify({'error': 'Resource not found'}), 404
    if sess.experiment_id and str(sess.experiment_id) != str(exp.id):
        return jsonify({'error': 'Experiment does not belong to this session'}), 400
    if sess.section_subject_id and exp.subject_id:
        from app.models.academic import SectionSubject
        ss_obj = SectionSubject.query.get(sess.section_subject_id)
        if ss_obj and str(ss_obj.subject_id) != str(exp.subject_id):
            return jsonify({'error': 'Experiment does not match session subject'}), 400
    eff_inst = sess.institution_id if (g.role == 'platform_admin' and not g.institution_id) else g.institution_id
    flags = check_session_plagiarism(
        session_id=session_id,
        experiment_id=experiment_id,
        institution_id=eff_inst
    )
    return jsonify({'flagged_pairs': flags, 'count': len(flags)}), 200


@ml_bp.route('/compare-code', methods=['POST'])
@require_role('instructor', 'institution_admin', 'platform_admin')
def compare_code():
    """
    Compare exactly two code strings on demand.
    Returns difflib + TF-IDF similarity and a verdict.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    code_a = data.get('code_a', '')
    code_b = data.get('code_b', '')
    if not isinstance(code_a, str) or not isinstance(code_b, str) or not code_a or not code_b:
        return jsonify({'error': 'code_a and code_b required'}), 400
    if len(code_a) > MAX_CODE_CHARS or len(code_b) > MAX_CODE_CHARS:
        return jsonify({'error': f'code snippets must not exceed {MAX_CODE_CHARS} characters'}), 413
    result = check_two_codes(code_a, code_b)
    return jsonify(result), 200


# ── 5. Code Quality Analysis ──────────────────────────────────────────────────

@ml_bp.route('/code-quality', methods=['POST'])
@require_auth
def code_quality():
    """
    Analyze code quality metrics for a submission.
    Python: full radon analysis (LOC, cyclomatic complexity, MI).
    Other languages: basic LOC metrics.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    code     = data.get('code', '')
    language = data.get('language', 'python')

    if not isinstance(code, str) or not code:
        return jsonify({'error': 'code required'}), 400
    if len(code) > MAX_CODE_CHARS:
        return jsonify({'error': f'code must not exceed {MAX_CODE_CHARS} characters'}), 413
    if not isinstance(language, str):
        return jsonify({'error': 'language must be a string'}), 400

    metrics = analyze_code_quality(code, language)
    score   = quality_to_score(metrics)
    return jsonify({'metrics': metrics, 'quality_score': score}), 200


# ── ML Health Check ───────────────────────────────────────────────────────────

@ml_bp.route('/health', methods=['GET'])
def ml_health():
    """Check all ML models are loaded and working."""
    from app.ml.focus_model import load_model as load_focus
    focus_data = load_focus()
    return jsonify({
        'focus_model': {
            'loaded': focus_data is not None,
            'auc':    round(focus_data['auc'], 4) if focus_data else None,
        },
        'knowledge_tracing': {'loaded': True, 'type': 'formula-based'},
        'plagiarism':        {'loaded': True, 'type': 'tfidf-cosine'},
        'ranking':           {'loaded': True, 'type': 'weighted-formula'},
        'code_quality':      {'loaded': True, 'type': 'radon-metrics'},
        'status': 'ok'
    }), 200
