import os
from flask import Blueprint, request, jsonify, current_app, g
from app.auth.utils import require_auth
from app.extensions import db, limiter
from app.exec_engine.availability import execution_is_enabled, local_fallback_enabled
from app.models.submission import CodeVersion, CodeAttempt
from app.ml.code_quality import analyze_code_quality, quality_to_score
from app.execution.languages import (
    GROUP_ORDER,
    catalog,
    resolve as resolve_language,
)
from datetime import datetime

execution_bp = Blueprint('execution', __name__)


# ── Playground / run guard rails ──────────────────────────────────────────────
MAX_CODE_CHARS  = 60_000    # ~1.5k lines — generous for a lab exercise
MAX_STDIN_CHARS = 20_000
MAX_EXTRA_FILES = 20
MAX_EXTRA_FILES_BYTES = 1024 * 1024   # 1 MB total


def _validate_extra_files(extra_files) -> tuple[bool, tuple | None]:
    """Validate extra_files dict type, count (<= 20), and total UTF-8 size (<= 1 MB)."""
    if extra_files is None:
        return True, None
    if not isinstance(extra_files, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in extra_files.items()
    ):
        return False, (jsonify({'error': 'extra_files must be an object mapping filenames to strings.'}), 400)
    if len(extra_files) > MAX_EXTRA_FILES:
        return False, (jsonify({'error': f'Too many files (limit {MAX_EXTRA_FILES}).'}), 400)
    total_bytes = sum(len(v.encode('utf-8')) for v in extra_files.values())
    if total_bytes > MAX_EXTRA_FILES_BYTES:
        return False, (jsonify({'error': f'Total file size exceeds {MAX_EXTRA_FILES_BYTES:,} bytes limit.'}), 413)
    return True, None


# ── Shared Docker execution path ──────────────────────────────────────────────
def _run_docker(code: str, lang_id: str, stdin: str, user_id, packages=None, extra_files=None, institution_id=None):
    """
    Execute code in the Docker sandbox under admission control.

    Returns (result, error) where exactly one is non-None:
      result — the runner.run() dict (status_id / stdout / stderr / time_ms / …)
      error  — a ready (response, status_code) tuple to hand straight back:
                 429 + Retry-After when the queue is full / per-user cap hit,
                 503 when the engine itself failed (status_id 13, not the code).
    A compile/runtime error (status 6/11/…) is a normal `result`, not an error —
    the caller still stores it, because a failed attempt is a real attempt.
    """
    from app.exec_engine import runner as _runner
    from app.exec_engine import admission as _adm
    if institution_id is None:
        try:
            institution_id = getattr(g, 'institution_id', None)
        except RuntimeError:
            institution_id = None
    if institution_id is not None:
        from app.institution.quota import check_compute_quota, QuotaCheckError
        try:
            _cq = check_compute_quota(institution_id)
        except QuotaCheckError as exc:
            return None, (jsonify({'error': str(exc)}), 503)
        if not _cq.get('allowed', True):
            return None, (jsonify({
                'error': _cq.get('reason') or 'Compute quota exceeded for your institution plan.',
                'code': 'compute_quota_exceeded',
                'quota': _cq,
            }), 429)
    tenant_limit = current_app.config.get('EXEC_TENANT_CONCURRENCY_LIMIT', 10)
    try:
        with _adm.get().acquire(user_id, institution_id=institution_id, tenant_limit=tenant_limit):
            result = _runner.run(
                code=code,
                language=lang_id,
                stdin=stdin,
                packages=packages,
                extra_files=extra_files,
                institution_id=institution_id,
            )
    except _adm.AdmissionError as exc:
        resp = jsonify({'error': str(exc)})
        resp.headers['Retry-After'] = str(exc.retry_after)
        return None, (resp, 429)
    if result.get('status_id') == 13:   # Internal Error — platform, never the student
        return None, (jsonify({'error': result.get('note') or 'Execution engine error.'}), 503)
    return result, None


# ── Live-session rules (server-side enforcement of D2 + Stage-0 gate) ────────
def _enforce_live_session_rules(session_id):
    """
    Enforce, server-side, what the student client previously enforced alone:
      a) enrollment  — only students of the session's section may run code in it
      b) mode matrix — code execution only during the 'working' phase (D2)
      c) pre-lab gate — every gate quiz of the experiment passed at threshold
    Returns None when execution may proceed, or a (response, status) tuple.

    Only applies while the session is ACTIVE: practice outside class,
    catch-up after the session ended, and pre-lab submissions are unaffected.
    Instructors/admins are exempt (they may demo inside a live session).
    """
    if not session_id or getattr(g, 'role', None) != 'student':
        return None

    from app.models.session import LabSession
    from app.models.academic import SectionSubject, SectionStudent
    from app.models.experiment import ContentModule, ContentProgress

    sess = LabSession.query.filter_by(
        id=session_id, institution_id=g.institution_id).first()
    if not sess:
        return jsonify({'error': 'Session not found in your institution.'}), 404

    # a) Enrollment — enforced regardless of session status
    ss = SectionSubject.query.get(sess.section_subject_id)
    enrolled = ss and SectionStudent.query.filter_by(
        section_id=ss.section_id, student_id=g.user_id).first()
    if not enrolled:
        return jsonify({'error': 'You are not enrolled in this session.'}), 403

    if sess.status != 'active':
        return None   # ended/scheduled → normal rules (catch-up, practice)

    # b) Mode capability matrix — 'working' is the only exec-friendly phase
    mode = sess.current_mode or 'briefing'
    MODE_BLOCK = {
        'briefing':    'the instructor has not opened the working phase yet',
        'quiz_active': 'a quiz is active — the editor is locked',
        'paused':      'the session is paused by the instructor',
        'debrief':     'the working phase is over — editor is read-only',
        'ended':       'the session has ended',
    }
    if mode in MODE_BLOCK:
        return jsonify({'error': f'Code execution is disabled: {MODE_BLOCK[mode]}.'}), 403

    # ── Pre-lab gate: REMOVED as a blocker (product decision — it broke the
    # join flow). The quiz remains available in pre-lab content and its score
    # is still reported via check-gate; it simply no longer stops execution.
    return None




def _authorize_experiment_execution(user_id, role, institution_id, experiment_id,
                                    session_id=None, check_live_mode=False, is_submit=False):
    """
    Centralized server-side authorization guard for experiment execution, auto-save,
    and test-case grading. Enforces tenant isolation, published/launched state,
    section/subject enrollment, and session-experiment alignment.
    Returns (exp, sess, error_tuple_or_None).
    """
    from app.models.experiment import Experiment
    from app.models.session import LabSession
    from app.models.academic import SectionSubject, SectionStudent

    exp = Experiment.query.get(experiment_id)
    if not exp:
        return None, None, (jsonify({'error': 'Experiment not found'}), 404)

    if role != 'platform_admin' and exp.institution_id != institution_id:
        return None, None, (jsonify({'error': 'Experiment not found'}), 404)

    sess = None
    if session_id:
        sess = LabSession.query.get(session_id)
        if not sess or (role != 'platform_admin' and sess.institution_id != institution_id):
            return None, None, (jsonify({'error': 'Session not found in your institution.'}), 404)
        if sess.experiment_id is not None and sess.experiment_id != exp.id:
            return None, None, (jsonify({'error': 'Session does not match this experiment.'}), 403)
        if sess.experiment_id is None and role == 'student':
            return None, None, (jsonify({'error': 'Session has no attached experiment.'}), 403)

    if role == 'platform_admin':
        return exp, sess, None

    if role == 'institution_admin':
        return exp, sess, None

    if role == 'instructor':
        if sess is not None:
            assigned_ss = SectionSubject.query.filter(
                SectionSubject.id == sess.section_subject_id,
                SectionSubject.institution_id == exp.institution_id,
                db.or_(
                    SectionSubject.instructor_id == user_id,
                    SectionSubject.co_instructor_id == user_id,
                ),
            ).first()
            if not assigned_ss:
                return None, None, (jsonify({'error': 'Not authorized for this session.'}), 403)
            return exp, sess, None
        owns_exp = (exp.instructor_id == user_id)
        assigned_ss = SectionSubject.query.filter(
            SectionSubject.institution_id == exp.institution_id,
            SectionSubject.subject_id == exp.subject_id,
            db.or_(
                SectionSubject.instructor_id == user_id,
                SectionSubject.co_instructor_id == user_id,
            ),
        ).first()
        if not owns_exp and not assigned_ss:
            return None, None, (jsonify({'error': 'Not authorized for this experiment.'}), 403)
        return exp, sess, None

    if role == 'student':
        # Must be published OR actively launched in the provided session
        is_launched_here = bool(sess and sess.status == 'active' and sess.experiment_id == exp.id)
        if not exp.is_published and not is_launched_here:
            return None, None, (jsonify({'error': 'Experiment is not published or launched.'}), 403)

        # Enrollment check
        if sess is not None:
            ss = SectionSubject.query.get(sess.section_subject_id)
            enrolled = bool(
                ss and SectionStudent.query.filter_by(
                    section_id=ss.section_id, student_id=user_id
                ).first()
            )
        else:
            enrolled = bool(
                db.session.query(SectionStudent.student_id)
                .join(SectionSubject, SectionSubject.section_id == SectionStudent.section_id)
                .filter(
                    SectionStudent.student_id == user_id,
                    SectionSubject.institution_id == exp.institution_id,
                    SectionSubject.subject_id == exp.subject_id,
                )
                .first()
            )
        if not enrolled:
            return None, None, (jsonify({'error': 'You are not enrolled in this experiment.'}), 403)

        if (getattr(exp, 'delivery_mode', None) or '').lower() == 'exam' and not is_submit:
            from app.models.exam import ExamAttempt
            wstate = exp.window_state() if hasattr(exp, 'window_state') else 'open'
            active_attempt = ExamAttempt.query.filter_by(
                student_id=user_id,
                experiment_id=exp.id,
                status='in_progress',
            ).first()
            if wstate != 'open' or not active_attempt:
                return None, None, (jsonify({'error': 'Exam execution requires an open exam window and an active attempt.'}), 403)

        if check_live_mode and sess is not None and sess.status == 'active':
            mode = sess.current_mode or 'briefing'
            MODE_BLOCK = {
                'briefing':    'the instructor has not opened the working phase yet',
                'quiz_active': 'a quiz is active — the editor is locked',
                'paused':      'the session is paused by the instructor',
                'debrief':     'the working phase is over — editor is read-only',
                'ended':       'the session has ended',
            }
            if mode in MODE_BLOCK:
                return None, None, (jsonify({'error': f'Code execution is disabled: {MODE_BLOCK[mode]}.'}), 403)

        return exp, sess, None

    return None, None, (jsonify({'error': 'Not authorized to execute this experiment.'}), 403)


@execution_bp.route('/run', methods=['POST'])
@require_auth
@limiter.limit("10 per minute")   # prevent Run-button spam
def run_code():
    """
    Execute student code in the Docker sandbox.
    Stores every attempt (even failed/non-compiling) per srcML-DKT paper.
    """
    data          = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    code_files    = data.get('files', {})       # {"main": "code..."} or multi-file
    language      = data.get('language', 'python')
    stdin         = data.get('stdin', '')
    packages      = data.get('packages')
    experiment_id = data.get('experiment_id')
    session_id    = data.get('session_id')
    is_submit     = data.get('is_final_submission', False)

    if not isinstance(code_files, dict) or not code_files or not all(isinstance(k, str) and isinstance(v, str) for k, v in code_files.items()):
        return jsonify({'error': 'Invalid files payload — expected a non-empty object mapping filenames to strings.'}), 400
    ef_ok, ef_err = _validate_extra_files(code_files)
    if not ef_ok:
        return ef_err
    if not isinstance(language, str):
        return jsonify({'error': 'language must be a string'}), 400
    if stdin is None:
        stdin = ''
    if not isinstance(stdin, str):
        return jsonify({'error': 'stdin must be a string'}), 400
    total_code_len = sum(len(v) for v in code_files.values())
    if total_code_len > MAX_CODE_CHARS:
        return jsonify({'error': f'Source is too large (limit {MAX_CODE_CHARS:,} characters).'}), 413
    if len(stdin) > MAX_STDIN_CHARS:
        return jsonify({'error': f'Input is too large (limit {MAX_STDIN_CHARS:,} characters).'}), 413

    spec = resolve_language(language)
    if not code_files or not spec:
        return jsonify({'error': 'Invalid code or language'}), 400
    if spec['engine'] == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400
    if not execution_is_enabled():
        return jsonify({'error': 'Code execution engine is not enabled on this server.'}), 503

    # Centralized tenant, publication, enrollment, and session authorization.
    if experiment_id:
        _auth_exp, _, auth_err = _authorize_experiment_execution(
            g.user_id, g.role, g.institution_id, experiment_id,
            session_id=session_id, check_live_mode=True, is_submit=bool(is_submit),
        )
        if auth_err:
            return auth_err
        if is_submit and _auth_exp and (getattr(_auth_exp, 'delivery_mode', None) or '').lower() == 'exam':
            return jsonify({'error': 'Exam experiments cannot be finalized via /run. Use the exam submission endpoint.'}), 403
        if g.role == 'student' and is_submit and _auth_exp and (getattr(_auth_exp, 'delivery_mode', None) or '').lower() != 'exam':
            wstate = _auth_exp.window_state() if hasattr(_auth_exp, 'window_state') else 'open'
            if wstate in ('closed', 'upcoming'):
                return jsonify({'error': 'Submission window is closed.'}), 403
    elif session_id:
        blocked = _enforce_live_session_rules(session_id)
        if blocked:
            return blocked

    # For single execution, use main file
    primary_code = code_files.get('main', next(iter(code_files.values()), ''))

    # ── Execute in the Docker sandbox ─────────────────────────────────────
    result, error = _run_docker(primary_code, spec['id'], stdin, g.user_id, packages=packages, extra_files=code_files, institution_id=g.institution_id)
    if error:
        return error

    # ── Test Cases Evaluation (Live Lab & Grading) ────────────────────────
    tc_results = []
    tc_passed = 0
    tc_total = 0
    tc_weighted_score = None
    if experiment_id:
        from app.models.experiment import TestCase
        cases = TestCase.query.filter_by(experiment_id=experiment_id).all()
        if cases:
            tc_total = len(cases)
            total_weight = 0.0
            earned_weight = 0.0
            for tc in cases:
                tc_in = tc.input_data or ''
                c_res, c_err = _run_docker(primary_code, spec['id'], tc_in, g.user_id, packages=packages, extra_files=code_files, institution_id=g.institution_id)
                if c_err:
                    db.session.rollback()
                    return c_err
                if not isinstance(c_res, dict) or c_res.get('status_id') is None:
                    db.session.rollback()
                    return jsonify({'error': 'Code execution runner failed; submission was not graded.', 'infra_error': True}), 503
                actual_stdout = c_res.get('stdout') or ''
                ok = bool(c_res.get('status_id') == 3 and _norm_stdout(actual_stdout) == _norm_stdout(tc.expected_output))
                try:
                    w = float(tc.points_weight) if tc.points_weight is not None else 1.0
                except (TypeError, ValueError):
                    w = 1.0
                if w <= 0:
                    w = 1.0
                total_weight += w
                if ok:
                    tc_passed += 1
                    earned_weight += w
                tc_results.append({
                    'test_case_id': tc.id,
                    'passed': ok,
                    'weight': w,
                    'execution_time_ms': int(c_res.get('time_ms') or 0),
                    'is_hidden': bool(tc.is_hidden),
                    'input': tc_in if not tc.is_hidden else None,
                    'expected': tc.expected_output if not tc.is_hidden else None,
                    'actual': actual_stdout if not tc.is_hidden else None,
                    'status': c_res.get('status') or 'error'
                })
            tc_weighted_score = round((earned_weight / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
            result['test_cases_passed'] = tc_passed
            result['test_cases_total'] = tc_total
            result['weighted_score'] = tc_weighted_score
            result['test_results'] = [
                {
                    'test_case_id': r['test_case_id'],
                    'passed': r['passed'],
                    'is_hidden': r['is_hidden'],
                    'input': r['input'],
                    'expected': r['expected'],
                    'actual': r['actual'],
                    'status': r['status'],
                }
                for r in tc_results
            ]

    # ── Store attempt (EVERY run, not just final) ─────────────────────────
    if experiment_id:
        attempt_count = CodeAttempt.query.filter_by(
            student_id=g.user_id,
            experiment_id=experiment_id
        ).count()

        quality_metrics = {}
        quality_score   = None
        if is_submit:
            quality_metrics = analyze_code_quality(primary_code, language)
            quality_score   = quality_to_score(quality_metrics)

        attempt = CodeAttempt(
            student_id=g.user_id,
            experiment_id=experiment_id,
            session_id=session_id,
            attempt_number=attempt_count + 1,
            language=language,
            files=code_files,
            stdin=stdin,
            compile_status=result.get('status'),
            compile_output=result.get('compile_output'),
            stdout=result.get('stdout'),
            stderr=result.get('stderr'),
            test_cases_passed=tc_passed if tc_total > 0 else result.get('test_cases_passed', 0),
            test_cases_total=tc_total if tc_total > 0 else result.get('test_cases_total', 0),
            weighted_score=tc_weighted_score,
            # runner.run() reports wall time already in ms and memory in KB —
            # no Judge0-style seconds→ms conversion needed.
            execution_time_ms=int(result.get('time_ms') or 0),
            memory_used_kb=result.get('memory_kb') or None,
            loc=quality_metrics.get('loc'),
            cyclomatic_complexity=quality_metrics.get('cyclomatic_complexity'),
            quality_grade=quality_metrics.get('quality_grade'),
            is_final_submission=is_submit,
        )
        db.session.add(attempt)
        db.session.flush()

        # Save TestCaseResult rows
        if tc_results:
            from app.models.conductor import TestCaseResult, CheckpointProgress, Checkpoint
            for row in tc_results:
                db.session.add(TestCaseResult(
                    attempt_id=attempt.id,
                    test_case_id=row['test_case_id'],
                    passed=row['passed'],
                    execution_time_ms=row['execution_time_ms'],
                ))

            # Auto-verify checkpoints if mapped test cases all passed
            if session_id:
                passed_ids = {r['test_case_id'] for r in tc_results if r['passed']}
                checkpoints = Checkpoint.query.filter_by(experiment_id=experiment_id).all()
                newly_verified = []
                for cp in checkpoints:
                    mapped = set(cp.test_case_ids or [])
                    is_cp_verified = (mapped.issubset(passed_ids) if mapped else (tc_total > 0 and tc_passed == tc_total))
                    if is_cp_verified:
                        prog = CheckpointProgress.query.filter_by(
                            session_id=session_id, student_id=g.user_id, checkpoint_id=cp.id).first()
                        if not prog:
                            prog = CheckpointProgress(
                                session_id=session_id, student_id=g.user_id, checkpoint_id=cp.id)
                            db.session.add(prog)
                        if prog.status in ('pending', 'claimed', 'failed'):
                            prog.status = 'verified'
                            prog.passed_at = datetime.utcnow()
                            prog.last_signal_at = datetime.utcnow()
                            newly_verified.append(cp.id)

                if newly_verified:
                    try:
                        from app.extensions import socketio as _sio
                        for cp_id in newly_verified:
                            payload = {'checkpoint_id': cp_id, 'student_id': g.user_id, 'status': 'verified'}
                            _sio.emit('checkpoint_update', payload, room=f"session_{session_id}_instructor")
                            _sio.emit('my_checkpoint_update', payload, room=f"student_{g.user_id}")
                    except Exception:
                        pass

        # Save code version on every run
        _save_code_version(g.user_id, experiment_id, session_id, code_files, 'on_run')
        db.session.commit()

        if is_submit and result.get('status') not in ('infra_error', 'engine_unavailable', 'error'):
            result['quality_metrics'] = quality_metrics
            result['quality_score']   = quality_score

            # ── Real Data Collection: Persist Grade & Concept Mastery ──
            try:
                passed_cases = attempt.test_cases_passed or 0
                total_cases = attempt.test_cases_total or 0
                if total_cases > 0:
                    grade_val = round(float(tc_weighted_score), 1) if tc_weighted_score is not None else round((passed_cases / total_cases) * 100.0, 1)
                else:
                    grade_val = float(quality_score) if quality_score is not None else (100.0 if result.get('status') == 'success' else 0.0)

                from app.services.grading_service import sync_student_experiment_grade
                sync_student_experiment_grade(
                    student_id=g.user_id,
                    experiment_id=experiment_id,
                    session_id=session_id,
                )

                # Update Concept Mastery
                from app.models.experiment import Experiment
                from app.ml.knowledge_tracing import update_concept_mastery
                exp = Experiment.query.get(experiment_id)
                if exp:
                    inst_id = getattr(g, 'institution_id', None)
                    if not inst_id:
                        from app.models.user import User
                        u = User.query.get(g.user_id)
                        inst_id = u.institution_id if u else None

                    if inst_id:
                        tags = list(exp.concept_tags or [])
                        if not tags:
                            if exp.title:
                                tags.append(exp.title)
                            if exp.subject and exp.subject.name:
                                tags.append(exp.subject.name)
                        if not tags:
                            tags = ['Programming Fundamentals']

                        is_passed = (passed_cases == total_cases and total_cases > 0) if total_cases > 0 else (grade_val >= 50.0)
                        update_concept_mastery(
                            student_id=g.user_id,
                            institution_id=inst_id,
                            concept_tags=tags,
                            result={
                                'passed': is_passed,
                                'score_pct': grade_val / 100.0,
                                'attempt_count': attempt.attempt_number or 1,
                                'hints_used': 0,
                                'difficulty': exp.difficulty_level or 1,
                            }
                        )
            except Exception as exc:
                current_app.logger.warning(f"[execution] Grade / Mastery persistence failed (non-fatal): {exc}")
                try:
                    db.session.rollback()
                except Exception:
                    pass

    return jsonify(result), 200


@execution_bp.route('/save', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def auto_save():
    """Auto-save code version every 30 seconds"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    experiment_id = data.get('experiment_id')
    session_id = data.get('session_id')
    if not experiment_id:
        return jsonify({'error': 'experiment_id is required'}), 400
    _, _, auth_err = _authorize_experiment_execution(
        g.user_id, g.role, g.institution_id, experiment_id,
        session_id=session_id, check_live_mode=False,
    )
    if auth_err:
        return auth_err
    _save_code_version(
        student_id=g.user_id,
        experiment_id=experiment_id,
        session_id=session_id,
        files=data.get('files', {}),
        save_type='auto'
    )
    db.session.commit()
    return jsonify({'status': 'saved'}), 200


def grade_against_test_cases(code, language, experiment_id, student_id, session_id=None,
                             packages=None, persist_attempt=True, institution_id=None):
    """
    Run `code` against the experiment's `test_cases` table rows (the SPARK source
    of truth — D4), writing one `TestCaseResult` row per case, updating the
    aggregate CodeAttempt counters, and auto-verifying checkpoints whose mapped
    test cases all pass (C16).

    Returns (passed, total) on success, or None on hard engine failure.

    Falls back to no-op when the experiment has no TestCase rows (embedded
    content_data cases are handled by the caller).
    """
    from app.models.experiment import Experiment, TestCase
    from app.models.submission import CodeAttempt as _CA
    from app.models.conductor import CheckpointProgress, Checkpoint, TestCaseResult

    exp = Experiment.query.get(experiment_id)
    if not exp:
        return None
    student_inst_id = institution_id
    if student_inst_id is None:
        try:
            student_inst_id = getattr(g, 'institution_id', None) if getattr(g, 'user_id', None) == student_id else None
        except RuntimeError:
            student_inst_id = None
    if student_inst_id is None:
        from app.models.user import User
        student_user = User.query.get(student_id)
        student_inst_id = student_user.institution_id if student_user else None
    if not student_inst_id:
        return None
    _, _, auth_err = _authorize_experiment_execution(
        student_id, 'student', student_inst_id, experiment_id,
        session_id=session_id, check_live_mode=False,
    )
    if auth_err:
        return None

    cases = TestCase.query.filter_by(experiment_id=experiment_id).all()
    if not cases:
        return None

    try:
        from app.execution.languages import resolve as _resolve
        spec = _resolve(language)
        if not spec or spec['engine'] != 'docker':
            return None
    except Exception:
        return None

    passed = 0
    per_case = []
    for tc in cases:
        stdin = tc.input_data or ''
        result, error = _run_docker(code, spec['id'], stdin, student_id, packages=packages, institution_id=student_inst_id)
        if error:
            # queue full / engine down — surface, grade nothing
            return None
        ok = (result.get('status_id') == 3
              and _norm_stdout(result.get('stdout')) == _norm_stdout(tc.expected_output))
        if ok:
            passed += 1
        per_case.append({'test_case_id': tc.id, 'passed': ok,
                         'execution_time_ms': int(result.get('time_ms') or 0)})

    total = len(cases)

    attempt = None
    if persist_attempt:
        attempt_count = _CA.query.filter_by(
            student_id=student_id, experiment_id=experiment_id).count()
        attempt = _CA(
            student_id=student_id,
            experiment_id=experiment_id,
            session_id=session_id,
            attempt_number=attempt_count + 1,
            language=language,
            files={'main': code},
            stdin='',
            compile_status='graded',
            test_cases_passed=passed,
            test_cases_total=total,
            is_final_submission=True,
        )
        from app.extensions import db
        db.session.add(attempt)
        db.session.flush()

    # ── TestCaseResult rows (B12) ───────────────────────────────────────────
    from app.extensions import db
    for row in per_case:
        db.session.add(TestCaseResult(
            attempt_id=attempt.id if attempt else None,
            test_case_id=row['test_case_id'],
            passed=row['passed'],
            execution_time_ms=row['execution_time_ms'],
        ))

    # ── Auto-verify checkpoints (C16): verified iff ALL mapped cases passed ──
    if session_id and attempt:
        passed_ids = {r['test_case_id'] for r in per_case if r['passed']}
        checkpoints = Checkpoint.query.filter_by(experiment_id=experiment_id).all()
        newly_verified = []
        for cp in checkpoints:
            mapped = set(cp.test_case_ids or [])
            if mapped and mapped.issubset(passed_ids):
                prog = CheckpointProgress.query.filter_by(
                    session_id=session_id, student_id=student_id, checkpoint_id=cp.id).first()
                if not prog:
                    prog = CheckpointProgress(
                        session_id=session_id, student_id=student_id, checkpoint_id=cp.id)
                    db.session.add(prog)
                from datetime import datetime as _dt
                if prog.status in ('pending', 'claimed', 'failed'):
                    prog.status = 'verified'
                    prog.passed_at = _dt.utcnow()
                    prog.last_signal_at = _dt.utcnow()
                    # D-S1 relay: execution verdicts update the SPARK grid live —
                    # otherwise the instructor only sees verified on manual refresh.
                    newly_verified.append(cp.id)

        if newly_verified:
            try:
                from app.extensions import socketio as _sio
                for cp_id in newly_verified:
                    payload = {'checkpoint_id': cp_id, 'student_id': student_id, 'status': 'verified'}
                    _sio.emit('checkpoint_update', payload, room=f"session_{session_id}_instructor")
                    _sio.emit('my_checkpoint_update', payload, room=f"student_{student_id}")
            except Exception:
                pass   # relay is best-effort; persistence already committed

    from app.extensions import db
    db.session.commit()
    return passed, total


def _norm_stdout(s):
    """Trailing-space + trailing-newline tolerant comparison key."""
    text = (s or '').replace('\r\n', '\n').rstrip('\n')
    return '\n'.join(line.rstrip() for line in text.split('\n'))


def _save_code_version(student_id, experiment_id, session_id, files, save_type):
    if not experiment_id:
        return
    version_num = CodeVersion.query.filter_by(
        student_id=student_id,
        experiment_id=experiment_id
    ).count() + 1

    is_snapshot = (version_num == 1 or version_num % 10 == 0)
    version = CodeVersion(
        student_id=student_id,
        experiment_id=experiment_id,
        session_id=session_id,
        version_number=version_num,
        files=files,
        is_full_snapshot=is_snapshot,
        saved_at=datetime.utcnow(),
        save_type=save_type
    )
    db.session.add(version)


# ══ Compiler / Playground ═════════════════════════════════════════════════════
# Free-form code execution for the student Compiler page. Unlike /run it is not
# tied to an experiment, so it never writes CodeAttempt or CodeVersion rows and
# never touches grading.

@execution_bp.route('/languages', methods=['GET', 'OPTIONS'])
def list_languages():
    if request.method == 'OPTIONS':
        return '', 204
    """Language catalog for the compiler picker (ids, versions, starter code)."""
    return jsonify({
        'languages': catalog(),
        'groups': GROUP_ORDER,
        'docker_runner_enabled': execution_is_enabled(),
    }), 200


@execution_bp.route('/playground', methods=['POST'])
@require_auth
@limiter.limit("20 per minute")
def playground_run():
    """
    Execute arbitrary code in any supported language and return the full
    terminal picture: stdout, stderr, compiler diagnostics, exit code,
    wall time and peak memory — all from the Docker sandbox.
    """
    data        = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    code        = data.get('code', '')
    stdin       = data.get('stdin', '')
    language    = data.get('language', 'python')
    packages    = data.get('packages')
    extra_files = data.get('files') or data.get('extra_files')

    if code is None:
        code = ''
    if stdin is None:
        stdin = ''
    if language is None:
        language = 'python'
    if not isinstance(code, str) or not isinstance(stdin, str) or not isinstance(language, str):
        return jsonify({'error': 'code, stdin, and language must be strings.'}), 400
    ef_ok, ef_err = _validate_extra_files(extra_files)
    if not ef_ok:
        return ef_err

    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec['engine'] == 'browser':
        # client renders these in a sandboxed iframe; never a backend call
        return jsonify({'error': 'Browser languages run client-side only.'}), 400
    if not code.strip():
        return jsonify({'error': 'Nothing to run — the editor is empty.'}), 400
    if len(code) > MAX_CODE_CHARS:
        return jsonify({'error': f'Source is too large (limit {MAX_CODE_CHARS:,} characters).'}), 413
    if len(stdin) > MAX_STDIN_CHARS:
        return jsonify({'error': f'Input is too large (limit {MAX_STDIN_CHARS:,} characters).'}), 413
    if not execution_is_enabled():
        return jsonify({'error': 'Code execution engine is not enabled on this server.'}), 503

    result, error = _run_docker(code, spec['id'], stdin, g.user_id, packages=packages, extra_files=extra_files, institution_id=g.institution_id)
    if error:
        return error

    result['language'] = spec['id']
    result['label']    = f"{spec['label']} {spec['version']}"
    result.setdefault('engine', 'docker')
    return jsonify(result), 200


def _clean_and_parse_json(raw: str):
    if not raw:
        return None
    text = raw.strip()
    if text.startswith('```'):
        lines = text.split('\n')
        if lines[0].startswith('```'):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith('```'):
            lines = lines[:-1]
        text = '\n'.join(lines).strip()
    import json
    try:
        return json.loads(text)
    except Exception:
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start:end+1])
            except Exception:
                pass
    return None


def _generate_ai_execution_trace(code: str, language: str, stdin: str = '', actual_stdout: str = '', compile_error: str = '', institution_id: str = None, user_id: str = None, user_role: str = 'student'):
    if compile_error:
        return {'steps': [], 'tail': '', 'error': compile_error, 'success': False}

    from app.ai.groq_client import groq_chat

    numbered_code = "\n".join(f"{i+1:2d} | {line}" for i, line in enumerate(code.split("\n")))

    system_prompt = (
        "You are an expert compiler and runtime debugger execution tracer for an educational CS IDE.\n"
        "Your task is to generate a step-by-step runtime execution trace of code in any language (such as C, C++, Java, JavaScript, TypeScript, C#, Python, etc.).\n\n"
        "You must output ONLY a valid JSON object matching this schema:\n"
        "{\n"
        '  "steps": [\n'
        "    {\n"
        '      "line": <1-based integer line number currently being executed in the user code>,\n'
        '      "event": "line" | "call" | "return",\n'
        '      "out": "<new stdout text emitted on this specific step, or empty string>",\n'
        '      "scopes": [\n'
        "        {\n"
        '          "name": "<function name or \'main\' or \'Global\'>",\n'
        '          "vars": {\n'
        '            "<var_name>": "<string representation of current value>"\n'
        "          }\n"
        "        }\n"
        "      ],\n"
        '      "ret": <string return value if event is \'return\', otherwise null>,\n'
        '      "explanation": "<short clear 1-sentence plain-English explanation of what happens on this step>"\n'
        "    }\n"
        "  ],\n"
        '  "tail": ""\n'
        "}\n\n"
        "Rules:\n"
        "1. 'line' must match the line numbers in the provided code.\n"
        "2. Trace strictly in order of execution (control flow, loops, conditions, method calls).\n"
        "3. 'out' must ONLY contain the new text printed during that step. The concatenated sequence of all 'out' deltas must match the actual output.\n"
        "4. Maximum steps: 60. If loops run for many iterations, trace the first 10-15 iterations and then finish with the final return step.\n"
        "5. Keep variable string values compact and readable (e.g. '1', '\"NexLab\"', '[1, 2]').\n"
        "6. Output ONLY raw JSON, with no markdown fences or introductory comments."
    )

    user_prompt = (
        f"Language: {language}\n\n"
        f"Source Code:\n{numbered_code}\n\n"
        f"Standard Input (stdin):\n{stdin or '(none)'}\n\n"
        f"Actual Program Output:\n{actual_stdout or '(no output)'}\n\n"
        "Generate the complete execution trace JSON now:"
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]

    from app.ai.gate import guarded_ai_call, AIDisabled, AIQuotaExceeded
    try:
        content, model, is_fallback, _usage = guarded_ai_call(
            feature='code_assist',
            institution_id=institution_id,
            user_id=user_id,
            role=user_role,
            messages=messages,
            pool="fast",
            max_tokens=2500,
            temperature=0.1,
            json_mode=True,
        )
        parsed = _clean_and_parse_json(content) if content else None
        if parsed and isinstance(parsed.get('steps'), list) and len(parsed['steps']) > 0:
            steps = []
            for s in parsed['steps']:
                if not isinstance(s, dict):
                    continue
                line = s.get('line')
                if not isinstance(line, int):
                    try:
                        line = int(line)
                    except (ValueError, TypeError):
                        continue
                scopes = s.get('scopes') if isinstance(s.get('scopes'), list) else []
                clean_scopes = []
                for sc in scopes:
                    if isinstance(sc, dict):
                        clean_scopes.append({
                            'name': str(sc.get('name') or 'Scope'),
                            'vars': {str(k): str(v) for k, v in (sc.get('vars') or {}).items()} if isinstance(sc.get('vars'), dict) else {}
                        })
                steps.append({
                    'line': line,
                    'event': s.get('event') if s.get('event') in ('line', 'call', 'return') else 'line',
                    'out': str(s.get('out') or ''),
                    'scopes': clean_scopes,
                    'ret': str(s.get('ret')) if s.get('ret') is not None else None,
                    'explanation': str(s.get('explanation') or ''),
                })
            if steps:
                return {'steps': steps, 'tail': str(parsed.get('tail') or ''), 'success': True}
    except (AIDisabled, AIQuotaExceeded):
        raise
    except Exception as e:
        current_app.logger.warning(f"AI trace generation error: {e}")

    return {
        'steps': [],
        'tail': '',
        'error': 'Could not generate visualizer trace for this code. Please try again.',
        'success': False
    }


def _run_python_local_trace(code: str, stdin: str = '', max_steps: int = 60) -> dict | None:
    """Deterministic Python step-by-step execution tracer using sys.settrace in a bounded subprocess."""
    import subprocess, tempfile, json as _json
    tracer_script = r"""
import sys, io, json

code = sys.stdin.buffer.read().decode('utf-8')
payload = json.loads(code)
src = payload['code']
stdin_data = payload.get('stdin', '')
max_steps = int(payload.get('max_steps', 60))

sys.stdin = io.StringIO(stdin_data)
out_buf = io.StringIO()
old_stdout = sys.stdout
sys.stdout = out_buf

steps = []
last_out_len = 0
src_lines = src.splitlines()

def _fmt(v):
    try:
        r = repr(v)
        return r if len(r) <= 80 else r[:77] + '...'
    except Exception:
        return '<unprintable>'

def _collect_scopes(frame):
    scopes = []
    cur = frame
    while cur is not None:
        if cur.f_code.co_filename == '<user_code>':
            name = 'Global' if cur.f_code.co_name == '<module>' else cur.f_code.co_name
            vdict = {}
            for k, val in cur.f_locals.items():
                if k.startswith('__') or callable(val) or type(val).__name__ == 'module':
                    continue
                vdict[k] = _fmt(val)
            scopes.append({'name': name, 'vars': vdict})
        cur = cur.f_back
    scopes.reverse()
    return scopes or [{'name': 'Global', 'vars': {}}]

def _tracer(frame, event, arg):
    global last_out_len
    if frame.f_code.co_filename != '<user_code>':
        return None
    if event not in ('line', 'call', 'return'):
        return _tracer
    if len(steps) >= max_steps:
        return None
    cur_out = out_buf.getvalue()
    delta = cur_out[last_out_len:]
    last_out_len = len(cur_out)
    lineno = frame.f_lineno
    line_txt = src_lines[lineno - 1].strip() if 1 <= lineno <= len(src_lines) else ''
    if event == 'call':
        expl = f"Calling {frame.f_code.co_name}()" if frame.f_code.co_name != '<module>' else "Starting program execution"
    elif event == 'return':
        expl = f"Returning {_fmt(arg)}" if frame.f_code.co_name != '<module>' else "Program finished"
    else:
        expl = f"Executing: {line_txt[:70]}" if line_txt else f"Line {lineno}"
    steps.append({
        'line': lineno,
        'event': event,
        'out': delta,
        'scopes': _collect_scopes(frame),
        'ret': _fmt(arg) if event == 'return' and frame.f_code.co_name != '<module>' else None,
        'explanation': expl,
    })
    return _tracer

err_msg = ''
try:
    compiled = compile(src, '<user_code>', 'exec')
    ns = {'__name__': '__main__'}
    sys.settrace(_tracer)
    exec(compiled, ns, ns)
    sys.settrace(None)
except Exception as e:
    sys.settrace(None)
    err_msg = f"{type(e).__name__}: {e}"
finally:
    sys.stdout = old_stdout

cur_out = out_buf.getvalue()
tail = cur_out[last_out_len:]
if err_msg and not steps:
    steps.append({
        'line': 1,
        'event': 'line',
        'out': '',
        'scopes': [{'name': 'Global', 'vars': {}}],
        'ret': None,
        'explanation': err_msg,
    })
print(json.dumps({'steps': steps, 'tail': tail, 'error': err_msg or None}))
"""
    try:
        import signal
        from app.exec_engine.runner import _make_posix_rlimit_preexec
        with tempfile.TemporaryDirectory(prefix='nexlab_trace_') as tmpdir:
            safe_env = {
                'PATH': os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'),
                'HOME': tmpdir,
                'TMPDIR': tmpdir,
                'PYTHONIOENCODING': 'utf-8',
                'LANG': 'C.UTF-8',
            }
            preexec = _make_posix_rlimit_preexec(
                cpu_sec=4,
                mem_mb=256,
                nofile=64,
                fsize_bytes=8 * 1024 * 1024,
            )
            proc = subprocess.Popen(
                ['python3', '-I', '-c', tracer_script],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=tmpdir,
                env=safe_env,
                start_new_session=(os.name == 'posix'),
                preexec_fn=preexec,
            )
            try:
                out, _err = proc.communicate(
                    input=_json.dumps({'code': code, 'stdin': stdin, 'max_steps': max_steps}).encode('utf-8'),
                    timeout=3,
                )
            except subprocess.TimeoutExpired:
                if os.name == 'posix':
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except (ProcessLookupError, OSError):
                        pass
                else:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                try:
                    proc.communicate(timeout=2)
                except Exception:
                    pass
                return None
            if proc.returncode == 0 and out:
                data = _json.loads(out.decode('utf-8', errors='replace'))
                if isinstance(data.get('steps'), list) and len(data['steps']) > 0:
                    return {'steps': data['steps'], 'tail': data.get('tail', '')}
    except Exception:
        pass
    return None

@execution_bp.route('/trace', methods=['POST', 'OPTIONS'])
@require_auth
@limiter.limit("20 per minute")
def playground_trace():
    if request.method == 'OPTIONS':
        return '', 204
    """
    Generate step-through execution trace for any supported programming language.
    Executes in sandbox (when enabled) to capture real compile errors and stdout,
    then generates a synchronized step-through trace state.
    """
    data        = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    code        = data.get('code', '')
    stdin       = data.get('stdin', '')
    language    = data.get('language', 'python')
    packages    = data.get('packages')
    extra_files = data.get('files') or data.get('extra_files')

    if code is None:
        code = ''
    if stdin is None:
        stdin = ''
    if language is None:
        language = 'python'
    if not isinstance(code, str) or not isinstance(stdin, str) or not isinstance(language, str):
        return jsonify({'error': 'code, stdin, and language must be strings.'}), 400
    ef_ok, ef_err = _validate_extra_files(extra_files)
    if not ef_ok:
        return ef_err

    spec = resolve_language(language)
    if not spec:
        return jsonify({'error': f'Unsupported language: {language}'}), 400
    if spec['engine'] == 'browser':
        return jsonify({'error': 'Browser languages run client-side only.'}), 400
    if not code.strip():
        return jsonify({'error': 'Nothing to visualize — editor is empty.'}), 400
    if len(code) > MAX_CODE_CHARS:
        return jsonify({'error': f'Source is too large (limit {MAX_CODE_CHARS:,} characters).'}), 413
    if len(stdin) > MAX_STDIN_CHARS:
        return jsonify({'error': f'Input is too large (limit {MAX_STDIN_CHARS:,} characters).'}), 413
    from app.ai.gate import enforce_ai_policy_and_quota, AIDisabled as _TraceAIDisabled, AIQuotaExceeded as _TraceAIQuotaExceeded
    try:
        enforce_ai_policy_and_quota(
            feature='code_assist',
            institution_id=getattr(g, 'institution_id', None),
            user_id=getattr(g, 'user_id', None),
            role=getattr(g, 'role', 'student'),
        )
    except _TraceAIDisabled as exc:
        return jsonify({'error': str(exc)}), 403
    except _TraceAIQuotaExceeded as exc:
        return jsonify({'error': str(exc)}), 429

    if not execution_is_enabled():
        return jsonify({'error': 'Code execution engine is not enabled on this server.'}), 503

    # Deterministic Python local trace ONLY when explicit dev/test/local fallback flag is enabled
    if spec['id'] == 'python' and local_fallback_enabled():
        from app.exec_engine import admission as _adm
        try:
            with _adm.get().acquire(g.user_id, institution_id=g.institution_id):
                local_trace = _run_python_local_trace(code=code, stdin=stdin, max_steps=60)
        except _adm.AdmissionError as exc:
            resp = jsonify({'error': str(exc)})
            resp.headers['Retry-After'] = str(exc.retry_after)
            return resp, 429
        if local_trace and local_trace.get('steps'):
            return jsonify(local_trace), 200

    actual_stdout = ''
    compile_err = ''
    execution_skipped = False
    execution_note = None

    # Execute in the sandbox to obtain real stdout or compilation errors
    result, error = _run_docker(
        code, spec['id'], stdin, g.user_id,
        packages=packages, extra_files=extra_files, institution_id=g.institution_id,
    )
    if error:
        return error
    if result:
        if result.get('is_compile_error') or result.get('compile_output'):
            compile_err = result.get('compile_output') or result.get('stderr') or 'Compilation error'
        actual_stdout = result.get('stdout') or ''

    from app.ai.gate import AIDisabled, AIQuotaExceeded
    try:
        trace_data = _generate_ai_execution_trace(
            code=code,
            language=spec['id'],
            stdin=stdin,
            actual_stdout=actual_stdout,
            compile_error=compile_err,
            institution_id=getattr(g, 'institution_id', None),
            user_id=getattr(g, 'user_id', None),
            user_role=getattr(g, 'role', 'student'),
        )
    except AIDisabled as exc:
        return jsonify({'error': str(exc)}), 403
    except AIQuotaExceeded as exc:
        return jsonify({'error': str(exc)}), 429
    if execution_skipped and isinstance(trace_data, dict):
        trace_data['execution_skipped'] = True
        trace_data['execution_note'] = execution_note
    return jsonify(trace_data), 200
