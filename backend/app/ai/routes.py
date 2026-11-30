"""
AI Blueprint — Groq API integration
Handles: AI hints, help chat, viva question generation, viva answer evaluation

All AI calls go through guarded_ai_call() (app.ai.gate) which enforces:
  - Platform + institution on/off policy
  - Daily/monthly token quotas
  - Per-student fairness caps
  - AIUsageLog row per call (tokens, cost, latency, model)
"""
import time
from flask import Blueprint, request, jsonify, current_app, g
from werkzeug.utils import secure_filename
from app.auth.utils import require_auth, require_role
from app.extensions import db, limiter
from app.models.grading import HintLog, VivaSession, VivaAnswer
from app.models.experiment import Experiment
from app.ai.gate import guarded_ai_call, AIDisabled, AIQuotaExceeded
from datetime import datetime, timedelta
import os

ai_bp = Blueprint('ai', __name__)

# Groq model pools — rotation across models on rate limits is handled
# by app.ai.groq_client (429 → next model in pool automatically)
POOL_HINTS = 'fast'      # fast, generous free tier
POOL_CHAT  = 'quality'   # better reasoning for chat
POOL_VIVA  = 'quality'   # code-specific questions need quality

# Hint deduction schedule
HINT_DEDUCTIONS = {0: 0.0, 1: 3.0, 2: 7.0, 3: 12.0}
HINT_MAX_DEDUCTION = 15.0


@ai_bp.route('/hint', methods=['POST'])
@require_auth
@limiter.limit("4 per 3 minutes")   # enforce 3-min cooldown between hints
def get_hint():
    """Progressive 3-level hint system"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    experiment_id  = data.get('experiment_id')
    session_id     = data.get('session_id')
    hint_level     = data.get('hint_level', 1)       # 1 | 2 | 3
    code           = data.get('code', '')
    error          = data.get('error', '')
    language       = data.get('language', 'python')

    if not isinstance(experiment_id, str) or not experiment_id.strip():
        return jsonify({'error': 'experiment_id required'}), 400
    for _sf, _sv in (('code', code), ('error', error), ('language', language)):
        if _sv is not None and not isinstance(_sv, str):
            return jsonify({'error': f'{_sf} must be a string'}), 400
    if isinstance(hint_level, bool) or hint_level not in (1, 2, 3):
        return jsonify({'error': 'hint_level must be 1, 2, or 3'}), 400
    blocked = _require_institution_account()
    if blocked:
        return blocked

    # ── Check Groq quota (legacy request-count check — gate also enforces token quota) ──
    if not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI assistance limit reached. Resets at midnight.'}), 429

    # ── Count hints used for deduction calculation ─────────────────────────
    hints_used = HintLog.query.filter_by(
        student_id=g.user_id,
        experiment_id=experiment_id
    ).count()

    # ── Build prompt (Zampirolli paper design) ─────────────────────────────
    experiment = Experiment.query.filter_by(id=experiment_id, institution_id=g.institution_id).first()
    if not experiment:
        return jsonify({'error': 'Experiment not found'}), 404
    if getattr(experiment, 'delivery_mode', None) == 'exam':
        return jsonify({
            'error': 'AI assistance is disabled during an active exam.',
            'code': 'EXAM_IN_PROGRESS',
        }), 403
    exp_title  = experiment.title

    level_instructions = {
        1: "Give a very vague directional hint only. Do not mention the code at all. Point to the general concept area.",
        2: "Be more specific. Point to the area of their code that has the issue. Mention the line range if relevant.",
        3: "Clearly explain what the specific issue is. Do not give any code. Do not give the correct logic directly."
    }

    system_prompt = f"""You are a lab teaching assistant for {exp_title}.
{level_instructions[hint_level]}
STRICT RULES:
- Do NOT provide code snippets or functions
- Do NOT give the correct answer or algorithm
- If there is a compilation error: state the line number and what type of error it is
- Use plain text only — no markdown
- Maximum 400 characters
- Guide toward the solution, never to the solution"""

    user_message = f"Language: {language}\nError: {error or 'None'}\nCode:\n{code[-1500:]}"

    messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user',   'content': user_message},
    ]

    # ── Call via AI gate (enforces policy, quota, usage logging) ────────────
    try:
        hint_text, model_used, is_fallback, _ = guarded_ai_call(
            'hint',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=messages,
            pool=POOL_HINTS,
            max_tokens=120,
            temperature=0.3,
        )
    except AIDisabled as e:
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason, 'quota': e.quota, 'used': e.used}), 429

    start_time = time.time()
    latency_ms = 0  # gate already measures latency internally; kept for HintLog compat

    # ── Log hint ──────────────────────────────────────────────────────────
    log = HintLog(
        student_id=g.user_id,
        experiment_id=experiment_id,
        session_id=session_id,
        hint_level=hint_level,
        prompt_sent=f"{system_prompt}\n---\n{user_message}",
        response_received=hint_text,
        model_used=model_used or 'fallback',
        latency_ms=latency_ms,
        is_fallback=is_fallback
    )
    db.session.add(log)
    db.session.commit()

    _safe_increment_quota(g.institution_id)

    # Compute deduction for this experiment
    total_hints = hints_used + 1
    deduction   = min(HINT_DEDUCTIONS.get(total_hints, HINT_MAX_DEDUCTION), HINT_MAX_DEDUCTION)

    return jsonify({
        'hint': hint_text,
        'hint_level': hint_level,
        'hints_used': total_hints,
        'deduction_pct': deduction,
        'is_fallback': is_fallback,
        'model_used': model_used,
        'latency_ms': latency_ms,
    }), 200


@ai_bp.route('/chat', methods=['POST'])
@limiter.limit("30 per minute")
@require_auth
def help_chat():
    """Multi-turn AI help chat"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    experiment_id = data.get('experiment_id')
    messages      = data.get('messages', [])   # conversation history (last 5)
    if not isinstance(messages, list):
        return jsonify({'error': 'messages must be a list.'}), 400
    sanitized_messages = []
    for _m in messages[-10:]:
        if not isinstance(_m, dict):
            return jsonify({'error': 'Each message must be an object with role and content.'}), 400
        _m_role = _m.get('role')
        _m_content = _m.get('content')
        if _m_role != 'user' or not isinstance(_m_content, str):
            # Ignore/strip assistant or system turns supplied by the client to prevent prompt injection
            continue
        sanitized_messages.append({'role': 'user', 'content': _m_content[:4000]})
    if not sanitized_messages:
        return jsonify({'error': "At least one message with role 'user' and string content is required."}), 400
    language      = data.get('language', 'python')
    if not isinstance(language, str) or not language.strip():
        return jsonify({'error': 'language must be a non-empty string.'}), 400
    language = language.strip()[:40]

    blocked = _require_institution_account()
    if blocked:
        return blocked

    if not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI assistance limit reached.'}), 429

    experiment = (
        Experiment.query.filter_by(id=experiment_id, institution_id=g.institution_id).first()
        if isinstance(experiment_id, str) and experiment_id else None
    )
    if experiment and getattr(experiment, 'delivery_mode', None) == 'exam':
        return jsonify({
            'error': 'AI assistance is disabled during an active exam.',
            'code': 'EXAM_IN_PROGRESS',
        }), 403
    exp_title  = experiment.title if experiment else 'the experiment'
    concepts   = ', '.join(experiment.concept_tags or []) if experiment else 'programming'

    system_prompt = f"""You are a friendly programming lab teaching assistant for {exp_title}.
The student is learning about: {concepts}. Language: {language}.
Help them understand concepts — do not give direct answers or complete code.
Be encouraging. Use simple language. Ask guiding questions."""

    groq_messages = [{'role': 'system', 'content': system_prompt}]
    groq_messages.extend(sanitized_messages)   # last 10 sanitized messages for context

    try:
        response, model_used, is_fallback, _ = guarded_ai_call(
            'chat',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=groq_messages,
            pool=POOL_CHAT,
            max_tokens=400,
            temperature=0.5,
        )
    except AIDisabled as e:
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason}), 429

    _safe_increment_quota(g.institution_id)

    if is_fallback or not response:
        response = "I'm temporarily unavailable. Please try again in a moment."
        is_fallback = True

    return jsonify({
        'response': response,
        'is_fallback': is_fallback,
        'model_used': model_used,
    }), 200


@ai_bp.route('/viva/generate', methods=['POST'])
@limiter.limit("20 per minute")
@require_auth
@require_role('instructor', 'institution_admin')
def generate_viva():
    """Generate viva questions specific to student's submitted code"""
    blocked = _require_institution_account()
    if blocked:
        return blocked
    if g.institution_id and not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI quota reached for your institution.'}), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Invalid JSON payload'}), 400
    raw_student_id = data.get('student_id')
    raw_experiment_id = data.get('experiment_id')
    raw_grade_id = data.get('grade_id')
    raw_code = data.get('code', '')
    student_id    = raw_student_id.strip() if isinstance(raw_student_id, str) else ''
    experiment_id = raw_experiment_id.strip() if isinstance(raw_experiment_id, str) else ''
    grade_id      = raw_grade_id.strip() if isinstance(raw_grade_id, str) and raw_grade_id.strip() else None
    code          = raw_code if isinstance(raw_code, str) else ''
    if not student_id or not experiment_id:
        return jsonify({'error': 'student_id and experiment_id are required'}), 400
    from app.models.experiment import Experiment as _ExpModel
    exp = _ExpModel.query.filter_by(id=experiment_id, institution_id=g.institution_id).first()
    if not exp:
        return jsonify({'error': 'Experiment not found'}), 404
    if g.role == 'instructor' and exp.instructor_id != g.user_id:
        from app.models.academic import SectionSubject
        assigned = SectionSubject.query.filter(
            SectionSubject.institution_id == g.institution_id,
            SectionSubject.subject_id == exp.subject_id,
            db.or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
        ).first()
        if not assigned:
            return jsonify({'error': 'Access denied: not assigned to this experiment'}), 403
    from app.models.user import User as _UserModel
    student = _UserModel.query.filter_by(id=student_id, institution_id=g.institution_id).first()
    if not student:
        return jsonify({'error': 'Student not found in your institution'}), 404
    if grade_id:
        from app.models.grading import Grade as _GradeModel
        grade = _GradeModel.query.filter_by(id=grade_id, student_id=student_id, experiment_id=experiment_id).first()
        if not grade:
            return jsonify({'error': 'Grade record does not match student and experiment'}), 400

    system_prompt = """You are an examiner conducting a technical viva.
Generate exactly 4 short-answer questions about this student's code.
Requirements:
- Questions must be answerable ONLY by someone who wrote this specific code
- Ask about their specific variable names, algorithm choices, edge cases they handled
- Do NOT ask general theory questions
- Return a JSON array: [{"question": "...", "expected_topics": ["..."]}]"""

    user_message = f"Student's submitted code:\n{code[:3000]}"

    viva_messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user',   'content': user_message},
    ]
    try:
        response, _, is_fallback, _ = guarded_ai_call(
            'viva_generate',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=viva_messages,
            pool=POOL_VIVA,
            max_tokens=600,
            temperature=0.3,
        )
    except AIDisabled as e:
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason}), 429

    if is_fallback:
        return jsonify({'error': 'AI is temporarily unavailable (all models rate-limited). Try again in a minute.'}), 503

    # Parse questions from response
    import json, re
    try:
        json_match = re.search(r'\[.*\]', response, re.DOTALL)
        questions  = json.loads(json_match.group()) if json_match else []
    except Exception:
        questions = [{'question': response, 'expected_topics': []}]

    # Create viva session
    viva = VivaSession(
        student_id=student_id,
        experiment_id=experiment_id,
        grade_id=grade_id,
        questions=questions,
        status='active',
        started_at=datetime.utcnow()
    )
    try:
        db.session.add(viva)
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Failed to create viva session'}), 500

    return jsonify({'viva_session_id': viva.id, 'questions': questions}), 200


@ai_bp.route('/viva/evaluate', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def evaluate_viva_answer():
    """Evaluate a student's viva answer"""
    import json, math, re

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_viva_id     = data.get('viva_session_id')
    viva_session_id = raw_viva_id.strip() if isinstance(raw_viva_id, str) else ''
    question_index  = data.get('question_index', 0)
    raw_question    = data.get('question')
    raw_answer      = data.get('answer', '')
    raw_code        = data.get('code', '')

    if not viva_session_id:
        return jsonify({'error': 'viva_session_id is required'}), 400
    if isinstance(question_index, bool):
        return jsonify({'error': 'question_index must be a non-negative integer'}), 400
    try:
        question_index = int(question_index)
        if question_index < 0:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({'error': 'question_index must be a non-negative integer'}), 400
    if raw_question is not None and not isinstance(raw_question, str):
        return jsonify({'error': 'question must be a string'}), 400
    if not isinstance(raw_answer, str) or not raw_answer.strip():
        return jsonify({'error': 'answer must be a non-empty string'}), 400
    if raw_code is not None and not isinstance(raw_code, str):
        return jsonify({'error': 'code must be a string'}), 400
    answer_text = raw_answer.strip()[:4000]
    code = (raw_code or '')[:4000]

    blocked = _require_institution_account()
    if blocked:
        return blocked

    if g.institution_id and not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI quota reached for your institution.'}), 429

    viva = VivaSession.query.filter_by(id=viva_session_id).first()
    if not viva:
        return jsonify({'error': 'Viva session not found'}), 404

    if g.role in ('student', 'platform_user'):
        if viva.student_id != g.user_id:
            return jsonify({'error': 'Access denied'}), 403
        # Prefer authoritative stored code attempt over client-supplied code
        from app.models.submission import CodeAttempt as _VivaCA
        _latest_ca = _VivaCA.query.filter_by(
            student_id=viva.student_id, experiment_id=viva.experiment_id
        ).order_by(_VivaCA.submitted_at.desc()).first()
        if _latest_ca and _latest_ca.files:
            if isinstance(_latest_ca.files, dict):
                _stored_code = '\n\n'.join(
                    f'# {fname}\n{content}' for fname, content in _latest_ca.files.items()
                    if isinstance(content, str)
                )
            elif isinstance(_latest_ca.files, list):
                _stored_code = '\n\n'.join(
                    str(item.get('content', '')) for item in _latest_ca.files
                    if isinstance(item, dict) and item.get('content')
                )
            else:
                _stored_code = str(_latest_ca.files)
            if _stored_code.strip():
                code = _stored_code[:4000]
    elif g.role != 'platform_admin':
        _exp = Experiment.query.get(viva.experiment_id)
        if not _exp or not g.institution_id or _exp.institution_id != g.institution_id:
            return jsonify({'error': 'Viva session not found'}), 404
        if g.role == 'instructor' and _exp.instructor_id != g.user_id:
            from app.models.academic import SectionSubject as _EVSS
            _assigned = _EVSS.query.filter(
                _EVSS.institution_id == g.institution_id,
                _EVSS.subject_id == _exp.subject_id,
                db.or_(_EVSS.instructor_id == g.user_id, _EVSS.co_instructor_id == g.user_id),
            ).first()
            if not _assigned:
                return jsonify({'error': 'Access denied'}), 403

    if viva.status == 'completed':
        return jsonify({'error': 'Viva already completed'}), 400
    if viva.status not in ('active', 'pending'):
        return jsonify({'error': f'Viva session is not evaluable (status: {viva.status})'}), 400

    # Resolve question_text authoritatively from server-stored viva.questions
    stored_questions = viva.questions if isinstance(viva.questions, list) else []
    if stored_questions:
        if question_index >= len(stored_questions):
            return jsonify({'error': 'question_index out of range'}), 400
        q_item = stored_questions[question_index]
        question_text = q_item.get('question', str(q_item)) if isinstance(q_item, dict) else str(q_item)
    else:
        question_text = (raw_question or '').strip()[:2000]
        if not question_text:
            return jsonify({'error': 'question is required'}), 400

    existing_ans = VivaAnswer.query.filter_by(
        viva_session_id=viva_session_id,
        question_index=question_index,
    ).first()
    if existing_ans:
        return jsonify({'error': 'This viva question has already been evaluated'}), 409

    system_prompt = """You are evaluating a student's viva answer.
Return ONLY valid JSON: {"score": <0-10>, "feedback": "<one sentence>"}
Score guidelines: 9-10=excellent, 7-8=good, 5-6=partial, 3-4=weak, 0-2=incorrect"""

    user_message = f"Code: {str(code)[:1000]}\nQuestion: {question_text}\nAnswer: {answer_text}"

    eval_messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user',   'content': user_message},
    ]
    try:
        response, _, is_fallback, _ = guarded_ai_call(
            'viva_evaluate',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=eval_messages,
            pool=POOL_HINTS,
            max_tokens=80,
            temperature=0.3,
        )
    except AIDisabled as e:
        # Governance must win: return the error, don't store a fabricated score.
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason, 'quota': e.quota, 'used': e.used}), 429

    if is_fallback or not response:
        return jsonify({'error': 'AI evaluation is temporarily unavailable. Please try again.'}), 503

    try:
        decoder = json.JSONDecoder()
        raw_result = None
        resp_text = str(response)
        idx = 0
        while idx < len(resp_text):
            brace = resp_text.find('{', idx)
            if brace == -1:
                break
            try:
                candidate, _end = decoder.raw_decode(resp_text, brace)
                if isinstance(candidate, dict) and 'score' in candidate:
                    raw_result = candidate
                    break
                idx = _end
            except json.JSONDecodeError:
                idx = brace + 1
        if not isinstance(raw_result, dict) or 'score' not in raw_result:
            raise ValueError('Missing score object')
        raw_score = float(raw_result['score'])
        if not math.isfinite(raw_score):
            raise ValueError('Non-finite score')
    except (ValueError, TypeError, json.JSONDecodeError):
        return jsonify({'error': 'AI returned an invalid evaluation response. Please retry.'}), 502

    clamped_score = round(max(0.0, min(10.0, raw_score)), 2)
    feedback = str(raw_result.get('feedback') or '').strip()
    result = {'score': clamped_score, 'feedback': feedback}

    # Store answer
    answer = VivaAnswer(
        viva_session_id=viva_session_id,
        question_index=question_index,
        question_text=question_text,
        answer_text=answer_text,
        score=clamped_score,
        ai_feedback=feedback,
        submitted_at=datetime.utcnow()
    )
    db.session.add(answer)
    db.session.commit()

    return jsonify(result), 200


@ai_bp.route('/viva/<viva_session_id>/finish', methods=['POST'])
@require_auth
@require_role('instructor', 'institution_admin')
def finish_viva(viva_session_id):
    """
    Finish a viva session: compute average score → update Grade.viva_grade → recalculate final.
    Called by instructor after all questions are evaluated.
    """
    viva = VivaSession.query.filter_by(id=viva_session_id).first_or_404()
    from app.models.experiment import Experiment as _ExpModel
    _exp = _ExpModel.query.get(viva.experiment_id)
    if g.role != 'platform_admin':
        if not _exp or not g.institution_id or _exp.institution_id != g.institution_id:
            return jsonify({'error': 'Viva session not found'}), 404
        if g.role == 'instructor' and _exp.instructor_id != g.user_id:
            from app.models.academic import SectionSubject
            assigned = SectionSubject.query.filter(
                SectionSubject.institution_id == g.institution_id,
                SectionSubject.subject_id == _exp.subject_id,
                db.or_(SectionSubject.instructor_id == g.user_id, SectionSubject.co_instructor_id == g.user_id),
            ).first()
            if not assigned:
                return jsonify({'error': 'Access denied: not assigned to this experiment'}), 403

    if viva.status == 'completed':
        return jsonify({'error': 'Viva already completed'}), 400

    answers = VivaAnswer.query.filter_by(viva_session_id=viva_session_id).all()
    if not answers:
        return jsonify({'error': 'No answers submitted yet'}), 400

    # Average score of all answers (scale 0–10 → 0–100)
    avg_score = sum(a.score or 0 for a in answers) / len(answers)
    total_score_pct = round(avg_score * 10, 1)   # convert 0–10 → 0–100

    viva.total_score  = total_score_pct
    viva.status       = 'completed'
    viva.completed_at = datetime.utcnow()
    db.session.flush()

    # Push to Grade and recalculate final
    if viva.grade_id:
        from app.models.grading import Grade as GradeModel
        from app.models.experiment import Experiment as ExpModel
        grade = GradeModel.query.get(viva.grade_id)
        if grade and not grade.is_locked and grade.student_id == viva.student_id and grade.experiment_id == viva.experiment_id:
            grade.viva_grade = total_score_pct
            exp = ExpModel.query.get(viva.experiment_id)
            if exp:
                rubric = {
                    'test_cases':   exp.rubric_test_cases,
                    'lab_report':   exp.rubric_lab_report,
                    'code_quality': exp.rubric_code_quality,
                    'viva':         exp.rubric_viva,
                }
                grade.calculate_final(rubric)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Failed to finalize viva session'}), 500

    return jsonify({
        'viva_session_id': viva_session_id,
        'status':          'completed',
        'total_score_pct': total_score_pct,
        'answers_scored':  len(answers),
    }), 200


@ai_bp.route('/viva/<viva_session_id>', methods=['GET'])
@require_auth
def get_viva_session(viva_session_id):
    """Get full viva session record with all answers and scores."""
    viva    = VivaSession.query.filter_by(id=viva_session_id).first_or_404()
    if g.role in ('student', 'platform_user'):
        if viva.student_id != g.user_id:
            return jsonify({'error': 'Access denied'}), 403
    elif g.role != 'platform_admin':
        from app.models.experiment import Experiment as _ExpModel
        _exp = _ExpModel.query.get(viva.experiment_id)
        if not _exp or not g.institution_id or _exp.institution_id != g.institution_id:
            return jsonify({'error': 'Viva session not found'}), 404
        if g.role == 'instructor' and _exp.instructor_id != g.user_id:
            from app.models.academic import SectionSubject as _GVSS
            _assigned = _GVSS.query.filter(
                _GVSS.institution_id == g.institution_id,
                _GVSS.subject_id == _exp.subject_id,
                db.or_(_GVSS.instructor_id == g.user_id, _GVSS.co_instructor_id == g.user_id),
            ).first()
            if not _assigned:
                return jsonify({'error': 'Access denied'}), 403
    answers = VivaAnswer.query.filter_by(
        viva_session_id=viva_session_id
    ).order_by(VivaAnswer.question_index).all()

    return jsonify({
        'id':            viva.id,
        'student_id':    viva.student_id,
        'experiment_id': viva.experiment_id,
        'status':        viva.status,
        'total_score':   viva.total_score,
        'questions':     viva.questions,
        'started_at':    viva.started_at.isoformat() if viva.started_at else None,
        'completed_at':  viva.completed_at.isoformat() if viva.completed_at else None,
        'answers': [{
            'question_index': a.question_index,
            'question_text':  a.question_text,
            'answer_text':    a.answer_text,
            'score':          a.score,
            'ai_feedback':    a.ai_feedback,
        } for a in answers],
    }), 200


# ══ Compiler playground assistant ════════════════════════════════════════════
# Standalone code help for the student Compiler page. Deliberately separate from
# /hint: there is no experiment, no HintLog row and no grade deduction, because
# playground work is not assessed. Same "guide, never solve" pedagogy applies.

_ASSIST_RULES = (
    "STRICT RULES:\n"
    "- Never output the corrected program, a complete function, or a full code block.\n"
    "- At most one single-line fragment, and only if it is unavoidable.\n"
    "- Plain text only. No markdown headings, no fenced code.\n"
    "- Be specific about line numbers and identifiers you can see in their code."
)

_ASSIST_MODES = {
    'hint': {
        'max_tokens': 220,
        'prompt': (
            "You are a programming tutor sitting beside a student in a platform-practice "
            "code playground. They want a nudge, not the answer.\n"
            "Point at the weakest part of their logic, or — if there is an error "
            "message — name its likely cause and the line to inspect.\n"
            f"{_ASSIST_RULES}\n- Maximum 700 characters."
        ),
    },
    'explain_error': {
        'max_tokens': 300,
        'prompt': (
            "You explain compiler and runtime errors to students in plain language.\n"
            "Structure your answer as: (1) one line translating the error into plain "
            "English, (2) the exact line or token at fault if the message names one, "
            "(3) the general class of mistake that produces it.\n"
            f"{_ASSIST_RULES}\n- Maximum 900 characters."
        ),
    },
    'review': {
        'max_tokens': 340,
        'prompt': (
            "You are a lab instructor reviewing a student's program.\n"
            "Give at most 4 bullet points, each starting with '- ', in priority order: "
            "correctness risks and unhandled edge cases, readability and naming, "
            "efficiency, then idiomatic style. Praise one thing if it is genuinely good.\n"
            f"{_ASSIST_RULES}\n- Maximum 900 characters."
        ),
    },
    'ask': {
        'max_tokens': 360,
        'prompt': (
            "You are a friendly programming tutor answering a student's question about "
            "the code they are writing in a practice playground.\n"
            "Answer the question directly and concretely, then stop.\n"
            f"{_ASSIST_RULES}\n- Maximum 900 characters."
        ),
    },
}


@ai_bp.route('/code-assist', methods=['POST'])
@require_auth
@limiter.limit("12 per 5 minutes")
def code_assist():
    """
    Playground code help. mode = hint | explain_error | review | ask.
    Requires no experiment and never affects a grade.
    """
    blocked = _require_institution_account()
    if blocked:
        return blocked
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    for _sf in ('mode', 'code', 'language', 'error', 'stdout', 'question'):
        if data.get(_sf) is not None and not isinstance(data.get(_sf), str):
            return jsonify({'error': f'{_sf} must be a string.'}), 400
    mode     = (data.get('mode') or 'hint').strip().lower()
    code     = (data.get('code') or '').strip()
    language = (data.get('language') or 'python').strip()
    error    = (data.get('error') or '').strip()
    stdout   = (data.get('stdout') or '').strip()
    question = (data.get('question') or '').strip()

    spec = _ASSIST_MODES.get(mode)
    if not spec:
        return jsonify({'error': f"mode must be one of: {', '.join(_ASSIST_MODES)}"}), 400
    if not code:
        return jsonify({'error': 'No code to look at yet — write something first.'}), 400
    if mode == 'explain_error' and not error:
        return jsonify({'error': 'No error output to explain — run the code first.'}), 400
    if mode == 'ask' and not question:
        return jsonify({'error': 'Type a question first.'}), 400

    if not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI assistance limit reached. Resets at midnight.'}), 429

    # Trim from the front: the tail of a file and the tail of an error trace are
    # where the interesting bits live.
    parts = [f"Language: {language}"]
    if question:
        parts.append(f"Student's question: {question[:400]}")
    if error:
        parts.append(f"Error / diagnostics:\n{error[-1200:]}")
    if stdout:
        parts.append(f"Program output:\n{stdout[-500:]}")
    parts.append(f"Code:\n{code[-4000:]}")

    assist_messages = [
        {'role': 'system', 'content': spec['prompt']},
        {'role': 'user',   'content': '\n\n'.join(parts)},
    ]

    try:
        answer, model_used, is_fallback, _ = guarded_ai_call(
            'code_assist',
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
            messages=assist_messages,
            pool=POOL_HINTS,
            max_tokens=spec['max_tokens'],
            temperature=0.3,
        )
    except AIDisabled as e:
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason}), 429

    start = time.time()
    latency_ms = 0  # gate measures internally

    _safe_increment_quota(g.institution_id)

    if is_fallback or not answer:
        answer = "I'm temporarily unavailable. Please try again in a moment."
        is_fallback = True

    return jsonify({
        'mode':        mode,
        'answer':      answer,
        'language':    language,
        'is_fallback': is_fallback,
        'model_used':  model_used,
        'latency_ms':  latency_ms,
    }), 200


def _safe_increment_quota(institution_id):
    """Quota bookkeeping must never cost the student an answer they already got."""
    if not institution_id:
        return
    try:
        _increment_quota(institution_id)
    except Exception:
        db.session.rollback()
        current_app.logger.warning('[ai] quota increment failed', exc_info=True)


# ── Legacy fallback hint helper ─────────────────────────────────────────────

def _get_fallback_hint() -> str:
    """Generic fallback when Groq is unavailable"""
    return ("AI hints are temporarily unavailable. "
            "Review your logic carefully: check loop conditions, "
            "variable initialization, and edge cases.")


def _check_quota(institution_id: str) -> bool:
    """
    True when the caller may still use Groq today.

    Two meters:
      - institution users: legacy request-count meter (`groq_usage`, seeded by
        database/init.sql) + the token quota the AI gate enforces on top.
      - platform-direct users (platform_user / any caller without an institution):
        counted from AIUsageLog against PlatformConfig `platform_user_daily_ai_calls`
        (default 10/day). Previously `None` institution short-circuited to
        always-allow — platform users consumed AI with no meter at all.

    Fails **open** on meter-read failures so the AI tutor never goes down with
    the counter.
    """
    from datetime import date, datetime
    if not institution_id:
        # ── Platform-user meter (per-user, from the usage log we already write) ──
        try:
            from app.platform_user.routes import resolve_user_ai_daily_limit
            from app.models.ai_usage import AIUsageLog
            from sqlalchemy import func
            limit = resolve_user_ai_daily_limit(g.user_id)
            day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            used = db.session.query(func.count(AIUsageLog.id)).filter(
                AIUsageLog.user_id == g.user_id,
                AIUsageLog.created_at >= day_start,
            ).scalar() or 0
            return used < limit
        except Exception:
            current_app.logger.warning('[ai] platform-user quota lookup failed; allowing request', exc_info=True)
            return True
    from datetime import date
    from app.extensions import db
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    today = date.today().isoformat()
    try:
        result = db.session.execute(
            text("SELECT count FROM groq_usage WHERE institution_id = :iid AND usage_date = :date"),
            {'iid': institution_id, 'date': today}
        ).fetchone()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning('[ai] quota lookup failed; allowing request', exc_info=True)
        return True
    limit = current_app.config['GROQ_DAILY_LIMIT_PER_INSTITUTION']
    return (result is None) or (result[0] < limit)


def _require_institution_account():
    """
    Lab AI features (hints, chat, code-assist, viva, explain) exist inside
    institution labs only. Platform-direct accounts have no lab experiments —
    returning 403 also closes the cost/content-leak hole where a platform user
    could hint/assist against someone else's experiment id.
    Returns None when the caller is fine, else a (response, status) tuple.
    """
    if not getattr(g, 'institution_id', None):
        return jsonify({'error': 'Lab AI features require an institution account. '
                                 'Use the Practice Library instead.'}), 403
    return None


def _increment_quota(institution_id: str):
    """Increment Groq usage counter for institution"""
    if not institution_id:
        return               # no meter to move, and NULL breaks the ON CONFLICT key
    from datetime import date
    from app.extensions import db
    from sqlalchemy import text
    today = date.today().isoformat()
    db.session.execute(text("""
        INSERT INTO groq_usage (institution_id, usage_date, count)
        VALUES (:iid, :date, 1)
        ON CONFLICT (institution_id, usage_date)
        DO UPDATE SET count = groq_usage.count + 1
    """), {'iid': institution_id, 'date': today})
    db.session.commit()


# ══════════════════════════════════════════════════════════════════════════════
# P5 — Topic Explainer (institution-gated, no code context)
# ══════════════════════════════════════════════════════════════════════════════

@ai_bp.route('/explain-topic', methods=['POST'])
@require_auth
@limiter.limit("6 per minute")
def explain_topic():
    """
    General topic explanation for students — no code context, no cheating.
    Institution-gated via guarded_ai_call (same policy as hints).
    Explains the concept, its real-world use, and common pitfalls.
    """
    blocked = _require_institution_account()
    if blocked:
        return blocked
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_topic = data.get('topic')
    if raw_topic is not None and not isinstance(raw_topic, str):
        return jsonify({'error': 'topic must be a string.'}), 400
    topic = (raw_topic or '').strip()
    if not topic:
        return jsonify({'error': 'Provide a topic to explain.'}), 400
    if not _check_quota(g.institution_id):
        return jsonify({'error': 'Daily AI assistance limit reached.'}), 429

    system_prompt = (
        "You are a knowledgeable lab tutor. Explain the given topic as if "
        "teaching a first-year university student.\n\n"
        "Structure your answer:\n"
        "1. What it is (plain language, one sentence)\n"
        "2. How it works (the core idea, ~2-3 sentences)\n"
        "3. Real-world example where it's used\n"
        "4. Common mistakes beginners make\n\n"
        "STRICT RULES:\n"
        "- Do NOT write code, pseudocode, or algorithms.\n"
        "- Do NOT solve any specific problem or assignment.\n"
        "- If the topic is unrelated to computer science or engineering, "
        "say 'I can only explain technical topics.'\n"
        "- Maximum 600 characters."
    )

    try:
        text, model, is_fallback, usage = guarded_ai_call(
            feature='chat',
            institution_id=getattr(g, 'institution_id', None),
            user_id=getattr(g, 'user_id', None),
            role=getattr(g, 'role', 'student'),
            messages=[
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': f'Explain: {topic}'},
            ],
            pool='fast',
            max_tokens=400,
            temperature=0.4,
        )
    except AIDisabled as e:
        body = {'error': str(e)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': str(e)}), 429

    if not text:
        text = "I'm temporarily unavailable. Please try again in a moment."
    else:
        _safe_increment_quota(g.institution_id)

    return jsonify({
        'explanation': text,
        'model_used': model,
        'is_fallback': is_fallback,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
# P4 — Agentic AI (WS-D)
# ══════════════════════════════════════════════════════════════════════════════

@ai_bp.route('/agent/query', methods=['POST'])
@require_auth
@require_role('institution_admin')
@limiter.limit("6 per minute")
def agent_query():
    """
    Natural-language agent for the Institution Admin dashboard.

    Accepts a prompt, runs the agent loop (plan → call whitelisted tools →
    synthesise), persists the AIAgentRun, and returns the result.
    """
    import json
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_prompt = data.get('prompt')
    if raw_prompt is not None and not isinstance(raw_prompt, str):
        return jsonify({'error': 'prompt must be a string.'}), 400
    prompt = (raw_prompt or '').strip()

    if not prompt:
        return jsonify({'error': 'prompt is required'}), 400
    if len(prompt) > 2000:
        return jsonify({'error': 'prompt must be 2000 characters or fewer'}), 400

    from app.ai.agent import run_agent, AIDisabled as AgentAIDisabled, AIQuotaExceeded as AgentQuotaExceeded
    from app.models.ai_usage import AIAgentRun

    try:
        result = run_agent(
            prompt=prompt,
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=g.role,
        )
    except AgentAIDisabled as e:
        body = {'error': str(e.reason)}
        if getattr(e, 'code', None):
            body['code'] = e.code
        return jsonify(body), 403
    except AgentQuotaExceeded as e:
        return jsonify({'error': e.reason}), 429

    # Persist the run
    run_row = AIAgentRun(
        institution_id=g.institution_id,
        user_id=g.user_id,
        prompt=prompt,
        tool_calls=json.dumps(result.get('tool_calls', []), default=str),
        result=result.get('answer', ''),
        total_tokens=result.get('total_tokens', 0),
        status=result.get('status', 'completed'),
    )
    db.session.add(run_row)
    db.session.commit()

    from app.institution.audit import write_audit
    write_audit(g.user_id, g.institution_id, 'agent_query', 'agent_run',
                run_row.id, f'Agent run: {prompt[:80]}')

    out = run_row.to_dict()
    out['pending_action'] = result.get('pending_action')
    return jsonify(out), 201


@ai_bp.route('/agent/runs', methods=['GET'])
@require_auth
@require_role('institution_admin')
def agent_runs():
    """
    List agent runs for this institution, newest first.
    ?page=&per_page=  (default 1, 20)
    """
    from app.models.ai_usage import AIAgentRun

    try:
        page     = min(max(1, int(request.args.get('page', 1))), 10000)
        per_page = min(max(1, int(request.args.get('per_page', 20))), 100)
    except (TypeError, ValueError):
        return jsonify({'error': 'page and per_page must be integers'}), 400

    q = AIAgentRun.query.filter_by(institution_id=g.institution_id)
    total = q.count()
    runs  = q.order_by(AIAgentRun.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False,
    )
    return jsonify({
        'total':   total,
        'page':    page,
        'pages':   runs.pages,
        'per_page': per_page,
        'runs':    [r.to_dict() for r in runs.items],
    }), 200


@ai_bp.route('/agent/runs/<run_id>', methods=['GET'])
@require_auth
@require_role('institution_admin')
def agent_run_detail(run_id):
    """Get one agent run with full tool_calls + pending action hint."""
    from app.models.ai_usage import AIAgentRun

    run = AIAgentRun.query.filter_by(id=run_id, institution_id=g.institution_id).first()
    if not run:
        return jsonify({'error': 'Run not found'}), 404

    out = run.to_dict()
    # If the run is pending_confirm, reconstruct the pending action from tool_calls
    if run.status == 'pending_confirm':
        import json
        calls = json.loads(run.tool_calls) if run.tool_calls else []
        for c in calls:
            if c.get('tool') == 'draft_announcement':
                outer = c.get('result', {}) if isinstance(c.get('result'), dict) else {}
                draft = outer.get('draft') if isinstance(outer, dict) else None
                if draft:
                    out['pending_action'] = {'tool': 'draft_announcement', 'payload': draft}
                    break
    return jsonify(out), 200


@ai_bp.route('/agent/runs/<run_id>/apply', methods=['POST'])
@require_auth
@require_role('institution_admin')
def agent_apply(run_id):
    """
    Confirm and apply a pending action from a previous agent run.

    Currently only supports `draft_announcement` — the draft is applied through
    the shared core of the existing `POST /api/institution/announcements/targeted`
    endpoint, so the same permission, tenancy and audit logic applies.
    """
    import json
    from app.models.ai_usage import AIAgentRun

    q = AIAgentRun.query.filter_by(id=run_id, institution_id=g.institution_id)
    try:
        run = q.with_for_update().first()
    except Exception:
        run = q.first()
    if not run:
        return jsonify({'error': 'Run not found'}), 404
    if run.status != 'pending_confirm':
        return jsonify({'error': 'Run is not pending confirmation'}), 409

    # Atomic compare-and-swap transition prevents concurrent clicks (including on SQLite)
    updated = (
        AIAgentRun.query
        .filter_by(id=run_id, institution_id=g.institution_id, status='pending_confirm')
        .update({'status': 'executing'}, synchronize_session=False)
    )
    if updated != 1:
        db.session.rollback()
        return jsonify({'error': 'Run is already executing or has already been confirmed.'}), 409
    db.session.commit()

    # Re-fetch run to read tool_calls safely after lock transition
    run = AIAgentRun.query.filter_by(id=run_id, institution_id=g.institution_id).first()
    if not run:
        return jsonify({'error': 'Run not found'}), 404

    # Reconstruct draft from tool_calls
    calls = json.loads(run.tool_calls) if run.tool_calls else []
    draft = None
    for c in calls:
        if c.get('tool') == 'draft_announcement':
            outer = c.get('result', {}) if isinstance(c.get('result'), dict) else {}
            if isinstance(outer, dict):
                draft = outer.get('draft')
            break
    if not draft:
        run.status = 'pending_confirm'
        db.session.commit()
        return jsonify({'error': 'No draft announcement found in this run'}), 400

    # Apply via the shared core of POST /institution/announcements/targeted —
    # same tenancy filters, notification fan-out, socket emission and audit row
    # as a direct admin call, without an HTTP round trip. Runs inside this
    # admin's own request context, so g.user_id / g.institution_id apply.
    from app.institution.routes import _send_targeted_announcement
    from werkzeug.exceptions import HTTPException

    try:
        payload, status = _send_targeted_announcement(draft)
    except HTTPException as exc:
        payload, status = {'error': exc.description or 'Invalid announcement target'}, exc.code or 400
    except Exception:
        run.status = 'pending_confirm'
        db.session.commit()
        current_app.logger.error('[ai.routes] agent_apply failed for %s', run_id, exc_info=True)
        return jsonify({'error': 'Failed to apply pending action.'}), 500
    if status >= 300:
        run.status = 'pending_confirm'
        db.session.commit()
        return jsonify(payload), status

    # Mark run as completed
    run.status = 'completed'
    db.session.commit()

    from app.institution.audit import write_audit
    write_audit(g.user_id, g.institution_id, 'agent_apply', 'announcement',
                run_id, f'Applied draft from run {run_id}')

    return jsonify({
        'success': True,
        'sent_to': payload.get('sent_to'),
        'target':  payload.get('target'),
        'run_id':  run_id,
    }), 200


# ══════════════════════════════════════════════════════════════════════════════
def _generate_smart_fallback_title(prompt: str) -> str:
    """Generate a clean 3-5 word title from the user prompt by removing conversational boilerplate."""
    cleaned = (prompt or '').strip().rstrip('?.!')
    prefixes = [
        'give me a markdown table of ', 'give me a markdown table comparing ', 'give me a markdown table on ',
        'give me a table of ', 'give me a table comparing ', 'give me a ', 'give me ',
        'compare ', 'comparison between ', 'comparison of ',
        'what are the ', 'what is the ', 'what lab sessions are ', 'what are ', 'what is ',
        'which students are at risk or ', 'which students are at risk ', 'which students are ',
        'can you give me ', 'can you show me ', 'can you tell me ', 'can you ',
        'please provide ', 'please show ', 'please give ', 'please ',
        'show me ', 'tell me about ', 'tell me ', 'who consumed the most '
    ]
    lower = cleaned.lower()
    for p in prefixes:
        if lower.startswith(p):
            cleaned = cleaned[len(p):].strip()
            break
    words = [w for w in cleaned.split() if w]
    if not words:
        words = [w for w in prompt.split() if w]
    return ' '.join(words[:4]).title()


def _scoped_chat_session_query(session_id=None):
    """Return an AdminChatSession query strictly bound to g.user_id and g.institution_id."""
    from app.models.admin_copilot import AdminChatSession
    q = AdminChatSession.query.filter_by(user_id=g.user_id)
    if session_id is not None:
        q = q.filter_by(id=session_id)
    if g.institution_id:
        q = q.filter(AdminChatSession.institution_id == g.institution_id)
    else:
        q = q.filter(AdminChatSession.institution_id.is_(None))
    return q


@ai_bp.route('/chat/sessions', methods=['GET'])
@ai_bp.route('/harness/sessions', methods=['GET'])
@require_auth
def list_chat_sessions():
    """List all AI Harness chat sessions for the authenticated user within their current tenant, pinned first."""
    from app.models.admin_copilot import AdminChatSession
    sessions = _scoped_chat_session_query().order_by(
        AdminChatSession.is_pinned.desc(),
        AdminChatSession.updated_at.desc()
    ).all()
    return jsonify({'sessions': [s.to_dict() for s in sessions]}), 200


@ai_bp.route('/chat/sessions', methods=['POST'])
@ai_bp.route('/harness/sessions', methods=['POST'])
@require_auth
def create_chat_session():
    """Create a new AI Harness conversation thread for any authenticated role."""
    from app.models.admin_copilot import AdminChatSession
    data = request.get_json(silent=True)
    if data is not None and not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    data = data or {}
    raw_title = data.get('title')
    if raw_title is not None and not isinstance(raw_title, str):
        return jsonify({'error': 'title must be a string.'}), 400
    title = (raw_title or '').strip() or 'New Conversation'
    mode = data.get('mode') or 'chat'
    if not isinstance(mode, str) or mode not in ('chat', 'agent'):
        return jsonify({'error': "mode must be 'chat' or 'agent'."}), 400
    page_context = data.get('page_context') if isinstance(data.get('page_context'), dict) else {}
    from app.models.user import User
    current_user = User.query.get(g.user_id)
    if not current_user:
        return jsonify({'error': 'User account not found or session expired. Please log in again.'}), 401

    session = AdminChatSession(
        institution_id=g.institution_id or current_user.institution_id,
        user_id=current_user.id,
        role_scope=current_user.role or g.role or 'student',
        title=title,
        mode=mode,
        page_context=page_context,
    )
    db.session.add(session)
    db.session.commit()
    return jsonify({'session': session.to_dict(include_last_message=False)}), 201


@ai_bp.route('/chat/sessions/<session_id>', methods=['GET'])
@ai_bp.route('/harness/sessions/<session_id>', methods=['GET'])
@require_auth
def get_chat_session(session_id):
    """Get full message history for a specific chat thread owned by the authenticated user."""
    from app.models.admin_copilot import AdminChatMessage
    session = _scoped_chat_session_query(session_id).first()
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    messages = session.messages.order_by(AdminChatMessage.created_at.asc()).all()
    return jsonify({
        'session': session.to_dict(),
        'messages': [m.to_dict() for m in messages],
    }), 200


@ai_bp.route('/chat/sessions/<session_id>', methods=['PATCH'])
@ai_bp.route('/harness/sessions/<session_id>', methods=['PATCH'])
@require_auth
def update_chat_session(session_id):
    """Rename, pin/unpin, or update live page_context on a chat session."""
    session = _scoped_chat_session_query(session_id).first()
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    if 'title' in data:
        if data['title'] is not None and not isinstance(data['title'], str):
            return jsonify({'error': 'title must be a string.'}), 400
        session.title = (data['title'] or '').strip()[:255] or session.title
    if 'is_pinned' in data:
        session.is_pinned = bool(data['is_pinned'])
    if 'page_context' in data and isinstance(data['page_context'], dict):
        session.page_context = data['page_context']
    session.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'session': session.to_dict()}), 200


@ai_bp.route('/chat/sessions/<session_id>', methods=['DELETE'])
@ai_bp.route('/harness/sessions/<session_id>', methods=['DELETE'])
@require_auth
def delete_chat_session(session_id):
    """Delete a chat session and all its messages."""
    session = _scoped_chat_session_query(session_id).first()
    if not session:
        return jsonify({'error': 'Session not found'}), 404

    db.session.delete(session)
    db.session.commit()
    return jsonify({'success': True, 'deleted_id': session_id}), 200


_MAX_ATTACHED_TEXT_BYTES = 32 * 1024       # 32 KB
_MAX_ATTACHED_URL_LEN = 2048
_MAX_ATTACHED_IMAGES = 4
_MAX_ATTACHED_IMAGE_BYTES = 5 * 1024 * 1024 # 5 MB per image
_MAX_PAGE_CONTEXT_BYTES = 16 * 1024         # 16 KB

_PROTECTED_ACTION_KEYS = frozenset({
    'action', 'run_id', 'requires_confirmation', 'preview_digest',
    'institution_id', 'user_id', 'actor_id', 'actor_user_id',
    'role', 'tenant_id', 'organization_id', 'is_admin', 'bypass_approval',
})


def _compute_action_preview_digest(tool_name: str, args: dict | None) -> str:
    """Deterministic SHA-256 digest of (tool_name, canonical_json_args) for HITL approval verification."""
    import hashlib
    import json as _json
    clean_args = {
        k: v for k, v in (args.items() if isinstance(args, dict) else [])
        if k not in _PROTECTED_ACTION_KEYS
    }
    canonical = _json.dumps(
        {'tool': str(tool_name or ''), 'args': clean_args},
        sort_keys=True,
        separators=(',', ':'),
        default=str,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _validate_attached_url(url: str) -> str | None:
    """Return error message if URL is invalid, too long, non-http(s), or targets private/loopback hosts."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    if len(url) > _MAX_ATTACHED_URL_LEN:
        return f'attached_url must be {_MAX_ATTACHED_URL_LEN} characters or fewer.'
    try:
        parsed = urlparse(url)
    except Exception:
        return 'attached_url is malformed.'
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        return 'attached_url must be a valid http or https URL.'
    host = parsed.hostname.strip().lower()
    if host in ('localhost', '0.0.0.0', '::1') or host.endswith('.local'):
        return 'attached_url cannot target local or loopback addresses.'
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return 'attached_url cannot target private or loopback IP ranges.'
    except ValueError:
        try:
            for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP):
                addr = info[4][0]
                ip = ipaddress.ip_address(addr)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                    return 'attached_url resolves to a disallowed private or loopback IP address.'
        except Exception:
            # DNS resolution failure during validation does not bypass server-side fetch checks
            pass
    return None


@ai_bp.route('/chat/message', methods=['POST'])
@ai_bp.route('/harness/message', methods=['POST'])
@require_auth
@limiter.limit("20 per minute")
def send_chat_message():
    """
    Unified Multi-Role AI Harness messaging endpoint (supports all 5 roles:
    student, platform_user, instructor, institution_admin, admin).
    Accepts:
      - session_id: optional (creates new if missing)
      - prompt: string (required)
      - mode: 'chat' | 'agent' (default 'chat')
      - doc_id: optional string (target document for RAG)
      - web_search: optional bool
      - page_context: optional dict (active route, experiment_id, problem_slug, code, error)
    """
    import json
    from app.models.admin_copilot import AdminChatSession, AdminChatMessage
    from app.ai.harness import run_harness_turn, maybe_compact_session_memory
    from app.ai.gate import (
        enforce_ai_policy_and_quota,
        AIDisabled as AgentAIDisabled,
        AIQuotaExceeded as AgentQuotaExceeded,
    )
    from app.models.ai_usage import AIAgentRun

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_prompt = data.get('prompt')
    if raw_prompt is not None and not isinstance(raw_prompt, str):
        return jsonify({'error': 'prompt must be a string.'}), 400
    prompt = (raw_prompt or '').strip()
    mode = data.get('mode') or 'chat'
    if not isinstance(mode, str) or mode not in ('chat', 'agent'):
        return jsonify({'error': "mode must be 'chat' or 'agent'."}), 400
    doc_id = data.get('doc_id')
    web_search = bool(data.get('web_search', False))
    session_id = data.get('session_id')
    page_context = data.get('page_context') if isinstance(data.get('page_context'), dict) else {}
    attached_text = data.get('attached_text') if isinstance(data.get('attached_text'), str) else None
    attached_url = data.get('attached_url').strip() if isinstance(data.get('attached_url'), str) and data.get('attached_url').strip() else None
    raw_images = data.get('attached_images')
    attached_images = None
    wants_stream = bool(data.get('stream', False)) or ('text/event-stream' in (request.headers.get('Accept') or ''))

    # Strict input bounds validation
    if attached_text is not None and len(attached_text.encode('utf-8')) > _MAX_ATTACHED_TEXT_BYTES:
        return jsonify({'error': 'attached_text exceeds maximum size of 32 KB.'}), 400
    if attached_url is not None:
        url_err = _validate_attached_url(attached_url)
        if url_err:
            return jsonify({'error': url_err}), 400
    if raw_images is not None:
        if not isinstance(raw_images, list):
            return jsonify({'error': 'attached_images must be a list.'}), 400
        if len(raw_images) > _MAX_ATTACHED_IMAGES:
            return jsonify({'error': f'Maximum {_MAX_ATTACHED_IMAGES} attached images allowed.'}), 400
        attached_images = []
        for im in raw_images:
            if not isinstance(im, dict):
                return jsonify({'error': 'Each attached image must be an object.'}), 400
            img_data = im.get('data') or im.get('base64') or im.get('data_url') or ''
            if isinstance(img_data, str):
                # Rough decoded size check (base64 is ~4/3 of binary)
                payload_part = img_data.split(',', 1)[1] if ',' in img_data else img_data
                if (len(payload_part) * 3) // 4 > _MAX_ATTACHED_IMAGE_BYTES:
                    return jsonify({'error': 'Each attached image must be 5 MB or smaller.'}), 400
            attached_images.append(im)
    if page_context:
        try:
            ctx_bytes = len(json.dumps(page_context, default=str).encode('utf-8'))
            if ctx_bytes > _MAX_PAGE_CONTEXT_BYTES:
                return jsonify({'error': 'page_context exceeds maximum size of 16 KB.'}), 400
        except Exception:
            return jsonify({'error': 'page_context must be JSON-serializable.'}), 400

    # Students and Platform Users are always in Socratic 'chat' mode (cannot execute administrative agent mutations)
    if g.role in ('student', 'platform_user'):
        mode = 'chat'

    if not prompt:
        return jsonify({'error': 'prompt is required'}), 400
    if len(prompt) > 4000:
        return jsonify({'error': 'prompt must be 4000 characters or fewer'}), 400

    from app.models.user import User
    current_user = User.query.get(g.user_id)
    if not current_user:
        return jsonify({'error': 'User account not found or session expired. Please log in again.'}), 401

    inst_id = g.institution_id or current_user.institution_id

    # Gate BEFORE persisting AdminChatMessage (fail-closed policy / kill switch / active exam lockdown)
    ctx_exp_id = page_context.get('experiment_id') if isinstance(page_context, dict) else None
    if isinstance(ctx_exp_id, str) and ctx_exp_id.strip() and g.role == 'student':
        exp_q = Experiment.query.filter_by(id=ctx_exp_id.strip())
        if inst_id:
            exp_q = exp_q.filter_by(institution_id=inst_id)
        exp_chk = exp_q.first()
        if exp_chk and getattr(exp_chk, 'delivery_mode', None) == 'exam':
            return jsonify({
                'error': 'AI assistance is disabled during an active exam.',
                'code': 'EXAM_IN_PROGRESS',
                'error_code': 'EXAM_IN_PROGRESS',
            }), 403
    try:
        enforce_ai_policy_and_quota(
            'chat',
            institution_id=inst_id,
            user_id=g.user_id,
            role=g.role,
        )
    except AgentAIDisabled as e:
        err_code = getattr(e, 'code', None)
        body = {'error': str(e.reason)}
        if err_code:
            body['code'] = err_code
            body['error_code'] = err_code
        return jsonify(body), 403
    except AgentQuotaExceeded as e:
        return jsonify({'error': e.reason, 'quota': e.quota, 'used': e.used}), 429

    session = None
    if session_id:
        session = _scoped_chat_session_query(session_id).first()

    if not session:
        title = _generate_smart_fallback_title(prompt)
        session = AdminChatSession(
            institution_id=inst_id,
            user_id=current_user.id,
            role_scope=current_user.role or g.role or 'student',
            title=title or 'New Chat',
            mode=mode,
            page_context=page_context,
        )
        db.session.add(session)
        db.session.flush()
    elif page_context or mode:
        if mode:
            session.mode = mode
        if page_context:
            merged_ctx = dict(session.page_context or {})
            merged_ctx.update(page_context)
            session.page_context = merged_ctx

    # Record User Message and COMMIT immediately so we DO NOT hold a DB
    # connection open while waiting on multi-turn LLM HTTP round-trips.
    user_msg = AdminChatMessage(
        session_id=session.id,
        role='user',
        content=prompt,
        mode=mode,
    )
    db.session.add(user_msg)
    db.session.flush()

    # Snapshot all needed values before releasing the DB session
    session_id_val = session.id
    user_msg_dict = user_msg.to_dict()
    effective_page_ctx = dict(session.page_context or page_context or {})
    compact_mem_val = session.compact_memory
    recent_msgs = session.messages.order_by(AdminChatMessage.created_at.desc()).limit(7).all()
    history = [{'role': m.role, 'content': m.content} for m in reversed(recent_msgs) if m.id != user_msg.id]

    db.session.commit()
    db.session.remove()

    from flask import Response, stream_with_context, current_app
    import threading
    import uuid as _uuid
    from app.models.ai_provider import HarnessRun
    from app.ai.harness_v3 import stream_harness_turn
    from app.ai.providers.circuit_breaker import acquire_concurrency_slot, release_concurrency_slot

    tenant_slot_key = f'inst:{inst_id}' if inst_id else f'user:{g.user_id}'
    if not acquire_concurrency_slot(tenant_slot_key, max_concurrent=25):
        return jsonify({'error': 'Too many simultaneous AI requests for your workspace. Please retry in a few seconds.'}), 429

    run_uuid = str(_uuid.uuid4())
    caller_inst_id = g.institution_id
    caller_user_id = g.user_id
    caller_role = g.role
    app_obj = current_app._get_current_object()

    def _finalize_turn(harness_result: dict) -> dict:
        sess = AdminChatSession.query.get(session_id_val)
        if not sess:
            return {'error': 'Chat session no longer exists.'}

        pending_action_payload = harness_result.get('pending_action')
        if isinstance(pending_action_payload, dict):
            pending_action_payload = dict(pending_action_payload)
            p_action_name = pending_action_payload.get('action') or ''
            p_args = pending_action_payload.get('args') if isinstance(pending_action_payload.get('args'), dict) else {}
            pending_action_payload['preview_digest'] = _compute_action_preview_digest(p_action_name, p_args)

        assistant_msg = AdminChatMessage(
            session_id=sess.id,
            role='assistant',
            content=harness_result.get('answer', ''),
            mode=mode,
            tool_calls=harness_result.get('tool_calls', []),
            pending_action=pending_action_payload,
            sources=harness_result.get('sources', []),
            generated_doc=harness_result.get('generated_doc'),
            socratic_filtered=bool(harness_result.get('socratic_filtered', False)),
            total_tokens=harness_result.get('total_tokens', 0),
        )
        db.session.add(assistant_msg)

        # Persist HarnessRun (plan steps + pause/resume state)
        try:
            hrun = HarnessRun(
                id=harness_result.get('run_id') or run_uuid,
                session_id=sess.id,
                institution_id=caller_inst_id,
                user_id=caller_user_id,
                role=caller_role,
                mode=mode,
                status=harness_result.get('status', 'completed'),
                prompt=prompt,
                plan_steps=harness_result.get('plan_steps', []),
                tool_calls=harness_result.get('tool_calls', []),
                pending_action=pending_action_payload,
                resume_state=harness_result.get('resume_state'),
                provider_used=harness_result.get('provider_used'),
                model_used=harness_result.get('model_used'),
                total_tokens=harness_result.get('total_tokens', 0),
                latency_ms=harness_result.get('latency_ms', 0),
                completed_at=datetime.utcnow() if harness_result.get('status') in ('completed', 'failed') else None,
            )
            db.session.add(hrun)
        except Exception:
            pass

        if caller_inst_id or caller_role == 'platform_user':
            try:
                with db.session.begin_nested():
                    run_row = AIAgentRun(
                        institution_id=caller_inst_id,
                        user_id=caller_user_id,
                        prompt=prompt,
                        tool_calls=json.dumps(harness_result.get('tool_calls', []), default=str),
                        result=harness_result.get('answer', ''),
                        total_tokens=harness_result.get('total_tokens', 0),
                        status=harness_result.get('status', 'completed'),
                    )
                    db.session.add(run_row)
                    db.session.flush()
            except Exception:
                pass

        sess.updated_at = datetime.utcnow()
        sess.mode = mode
        msg_count = sess.messages.count()
        if msg_count <= 2 or sess.title.endswith('...') or sess.title in ('New Chat', 'New Conversation'):
            smart_fallback = _generate_smart_fallback_title(prompt)
            if smart_fallback:
                sess.title = smart_fallback

        db.session.commit()
        payload = {
            'session_id': sess.id,
            'session_title': sess.title,
            'user_message': user_msg_dict,
            'assistant_message': assistant_msg.to_dict(),
            'plan_steps': harness_result.get('plan_steps', []),
            'pending_action': pending_action_payload,
            'generated_doc': harness_result.get('generated_doc'),
            'socratic_filtered': harness_result.get('socratic_filtered', False),
            'sources': harness_result.get('sources', []),
            'provider_used': harness_result.get('provider_used'),
            'model_used': harness_result.get('model_used'),
            'run_id': harness_result.get('run_id') or run_uuid,
        }

        # Async background memory compaction (never blocks HTTP response)
        if not app_obj.config.get('TESTING'):
            def _bg_compact(sid=sess.id):
                with app_obj.app_context():
                    try:
                        s_obj = AdminChatSession.query.get(sid)
                        if s_obj:
                            maybe_compact_session_memory(s_obj, caller_inst_id, caller_user_id, caller_role)
                            db.session.commit()
                    except Exception:
                        db.session.rollback()
                    finally:
                        db.session.remove()
            threading.Thread(target=_bg_compact, daemon=True).start()

        return payload

    if wants_stream:
        def _sse_gen():
            final_harness_result = None
            try:
                for evt in stream_harness_turn(
                    prompt=prompt,
                    institution_id=caller_inst_id,
                    user_id=caller_user_id,
                    role=caller_role,
                    mode=mode,
                    doc_id=doc_id,
                    web_search_enabled=web_search,
                    chat_history=history,
                    page_context=effective_page_ctx,
                    compact_memory=compact_mem_val,
                    session_id=session_id_val,
                    run_id=run_uuid,
                    attached_text=attached_text,
                    attached_url=attached_url,
                    attached_images=attached_images,
                ):
                    ename = evt.get('event')
                    edata = evt.get('data') or {}
                    if ename == 'done':
                        final_harness_result = edata
                        persisted = _finalize_turn(final_harness_result)
                        yield f"event: done\ndata: {json.dumps(persisted, default=str)}\n\n"
                    else:
                        yield f"event: {ename}\ndata: {json.dumps(edata, default=str)}\n\n"
            except AgentAIDisabled as e:
                db.session.rollback()
                err_code = getattr(e, 'code', None)
                err_payload = {'error': str(e.reason), 'status': 403}
                if err_code:
                    err_payload['code'] = err_code
                    err_payload['error_code'] = err_code
                yield f"event: error\ndata: {json.dumps(err_payload)}\n\n"
            except AgentQuotaExceeded as e:
                db.session.rollback()
                yield f"event: error\ndata: {json.dumps({'error': str(e.reason), 'status': 429})}\n\n"
            except Exception as exc:
                db.session.rollback()
                import logging
                logging.getLogger(__name__).error("AI Harness SSE error: %s", exc, exc_info=True)
                yield f"event: error\ndata: {json.dumps({'error': 'AI Assistant encountered an internal error.', 'status': 500})}\n\n"
            finally:
                release_concurrency_slot(tenant_slot_key)
                db.session.remove()

        return Response(
            stream_with_context(_sse_gen()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'Connection': 'keep-alive',
            },
        )

    try:
        harness_result = run_harness_turn(
            prompt=prompt,
            institution_id=caller_inst_id,
            user_id=caller_user_id,
            role=caller_role,
            mode=mode,
            doc_id=doc_id,
            web_search_enabled=web_search,
            chat_history=history,
            page_context=effective_page_ctx,
            compact_memory=compact_mem_val,
            session_id=session_id_val,
            run_id=run_uuid,
            attached_text=attached_text,
            attached_url=attached_url,
            attached_images=attached_images,
        )
    except AgentAIDisabled as e:
        db.session.rollback()
        err_code = getattr(e, 'code', None)
        body = {'error': str(e.reason)}
        if err_code:
            body['code'] = err_code
            body['error_code'] = err_code
        return jsonify(body), 403
    except AgentQuotaExceeded as e:
        db.session.rollback()
        return jsonify({'error': e.reason}), 429
    except Exception as exc:
        db.session.rollback()
        import logging
        logging.getLogger(__name__).error("AI Harness turn execution error: %s", exc, exc_info=True)
        return jsonify({'error': 'AI Assistant encountered an internal error.'}), 500
    finally:
        release_concurrency_slot(tenant_slot_key)

    final_payload = _finalize_turn(harness_result)
    if 'error' in final_payload and 'session_id' not in final_payload:
        return jsonify(final_payload), 404
    return jsonify(final_payload), 201


def _check_action_policy_allowed(
    institution_id: str | None,
    user_id: str | None,
    role_key: str,
    action_name: str,
) -> tuple[dict, int] | None:
    """
    Verify global/tenant AI kill switches, institution AIPolicy switches, and
    role disabled_tools policy before executing any confirmed action.
    Returns (error_payload, status_code) if blocked, else None.
    """
    import json as _json
    from app.ai.gate import AIDisabled, get_disabled_tools_for_role
    from app.models.institution import PlatformConfig

    try:
        if PlatformConfig.get('ai_enabled', 'true').lower() == 'false':
            reason = (PlatformConfig.get('ai_global_disabled_reason', '') or '').strip()
            return {
                'error': reason or 'AI features are disabled platform-wide by the administrator.',
                'code': 'AI_KILL_SWITCH_GLOBAL',
            }, 503
        if institution_id:
            raw_overrides = PlatformConfig.get('ai_tenant_kill_switches', '{}') or '{}'
            overrides = _json.loads(raw_overrides)
            if isinstance(overrides, dict):
                t_cfg = overrides.get(str(institution_id))
                if isinstance(t_cfg, dict) and t_cfg.get('disabled'):
                    reason = (t_cfg.get('reason') or '').strip()
                    return {
                        'error': reason or 'AI features are temporarily disabled for your institution by the platform administrator.',
                        'code': 'AI_KILL_SWITCH_TENANT',
                    }, 503
            from app.models.ai_usage import AIPolicy
            policy = AIPolicy.query.filter_by(institution_id=institution_id).first()
            if policy is not None:
                if not policy.ai_enabled_global:
                    return {
                        'error': 'AI features are disabled for your institution.',
                        'code': 'AI_DISABLED_INSTITUTION',
                    }, 403
                if role_key == 'instructor' and not policy.ai_enabled_instructors:
                    return {
                        'error': 'AI features are currently disabled for instructors at your institution.',
                        'code': 'AI_DISABLED_ROLE',
                    }, 403
                if role_key == 'student' and not policy.ai_enabled_students:
                    return {
                        'error': 'AI features are currently disabled for students at your institution.',
                        'code': 'AI_DISABLED_ROLE',
                    }, 403
    except Exception as exc:
        try:
            db.session.rollback()
        except Exception:
            pass
        current_app.logger.error('[ai.routes] AI kill-switch check failed (fail-closed): %s', exc)
        return {
            'error': 'AI platform policy verification failed; blocking action safely.',
            'code': 'AI_POLICY_CHECK_FAILED',
        }, 503

    try:
        disabled_tools = get_disabled_tools_for_role(institution_id, role_key)
    except AIDisabled as exc:
        return {'error': str(exc), 'code': 'AI_POLICY_CHECK_FAILED'}, 503
    if action_name and action_name in disabled_tools:
        return {
            'error': f"Action '{action_name}' is disabled by your institution's AI policy.",
            'code': 'TOOL_DISABLED',
        }, 403
    return None


@ai_bp.route('/chat/actions/execute', methods=['POST'])
@ai_bp.route('/harness/actions/execute', methods=['POST'])
@require_auth
@limiter.limit("20 per minute")
def execute_chat_action():
    """
    Executes a confirmed pending_action for authorized roles (institution_admin, instructor, admin).
    """
    import hmac
    from app.ai.role_tools import execute_role_action, get_tools_for_role, AgentToolError
    from app.ai.tool_schemas import validate_and_coerce_args
    from app.models.admin_copilot import AdminChatMessage, AdminChatSession

    if g.role in ('student', 'platform_user'):
        return jsonify({'error': 'Students and platform learners cannot execute administrative write actions.'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    message_id = data.get('message_id')
    if not isinstance(message_id, str) or not message_id.strip():
        return jsonify({'error': 'message_id referencing a pending action is required'}), 400

    msg_q = (
        AdminChatMessage.query.join(
            AdminChatSession, AdminChatMessage.session_id == AdminChatSession.id
        )
        .filter(
            AdminChatMessage.id == message_id,
            AdminChatSession.user_id == g.user_id,
            AdminChatSession.institution_id == g.institution_id
            if getattr(g, 'institution_id', None) is not None
            else AdminChatSession.institution_id.is_(None),
        )
    )
    try:
        msg = msg_q.with_for_update().first()
    except Exception:
        msg = msg_q.first()
    if not msg or not isinstance(msg.pending_action, dict):
        return jsonify({'error': 'Pending action not found or already executed'}), 404

    action_payload = dict(msg.pending_action)
    immutable_action = action_payload.get('action') or ''
    original_args = action_payload.get('args') if isinstance(action_payload.get('args'), dict) else {}
    stored_digest = action_payload.get('preview_digest')

    # Make preview_digest mandatory whenever pending_action carries one
    client_digest = data.get('preview_digest')
    if stored_digest:
        if not isinstance(client_digest, str) or not hmac.compare_digest(client_digest.strip(), str(stored_digest)):
            return jsonify({
                'error': 'Action preview digest is required and must match the preview before confirming.',
                'code': 'PREVIEW_DIGEST_MISMATCH',
            }), 409
    elif client_digest is not None:
        computed_digest = _compute_action_preview_digest(immutable_action, original_args)
        if not isinstance(client_digest, str) or not hmac.compare_digest(client_digest.strip(), str(computed_digest)):
            return jsonify({
                'error': 'Action preview digest mismatch. Please refresh and review the action before confirming.',
                'code': 'PREVIEW_DIGEST_MISMATCH',
            }), 409

    # v4 Editable Confirmation Card: merge user-edited fields/rows safely while stripping
    # all protected/scoped keys and allowing only explicitly allowlisted top-level fields.
    _ALLOWED_TOP_LEVEL_EDIT_KEYS = frozenset({'args', 'title', 'summary', 'preview_rows'})
    edited_payload = data.get('action_payload')
    args_edited = False
    if isinstance(edited_payload, dict):
        for k, v in edited_payload.items():
            if k in _PROTECTED_ACTION_KEYS or k not in _ALLOWED_TOP_LEVEL_EDIT_KEYS:
                continue
            if k == 'args' and isinstance(v, dict):
                merged_args = {ak: av for ak, av in original_args.items() if ak not in _PROTECTED_ACTION_KEYS}
                for ak, av in v.items():
                    if ak not in _PROTECTED_ACTION_KEYS:
                        merged_args[ak] = av
                        args_edited = True
                action_payload['args'] = merged_args
            else:
                action_payload[k] = v
        if immutable_action:
            action_payload['action'] = immutable_action

    # Always strip protected keys from args before execution
    if isinstance(action_payload.get('args'), dict):
        action_payload['args'] = {
            ak: av for ak, av in action_payload['args'].items()
            if ak not in _PROTECTED_ACTION_KEYS
        }

    role_key = 'admin' if g.role == 'platform_admin' else g.role
    blocked = _check_action_policy_allowed(
        g.institution_id, g.user_id, role_key, immutable_action
    )
    if blocked:
        return jsonify(blocked[0]), blocked[1]

    role_tools = get_tools_for_role(role_key)
    if args_edited and immutable_action in role_tools:
        fn = role_tools[immutable_action][0]
        clean_args, val_err = validate_and_coerce_args(fn, action_payload.get('args') or {})
        if val_err:
            return jsonify({'error': val_err}), 400
        action_payload['args'] = {
            ak: av for ak, av in clean_args.items()
            if ak not in _PROTECTED_ACTION_KEYS
        }

    msg.pending_action = None
    db.session.flush()

    try:
        result = execute_role_action(
            action_payload=action_payload,
            institution_id=g.institution_id,
            user_id=g.user_id,
            role=role_key,
        )
        # Sync any matching HarnessRun so approval state stays consistent across reloads
        run_id_ref = action_payload.get('run_id')
        if run_id_ref:
            from app.models.ai_provider import HarnessRun
            hrun = HarnessRun.query.filter_by(id=run_id_ref, user_id=g.user_id).first()
            if hrun:
                hrun.status = 'completed'
                hrun.pending_action = None
                hrun.completed_at = datetime.utcnow()
        try:
            from app.institution.audit import write_audit
            write_audit(
                g.user_id, g.institution_id, 'harness_action_execute',
                'ai_action', run_id_ref or message_id,
                f"Executed confirmed action '{action_payload.get('action', 'unknown')}'",
            )
        except Exception:
            pass
        db.session.commit()

        return jsonify({
            'success': True,
            'result': result,
        }), 200
    except AgentToolError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Action execution failed'}), 500


@ai_bp.route('/harness/runs/<run_id>/resume', methods=['POST'])
@require_auth
@limiter.limit("20 per minute")
def resume_harness_run(run_id):
    """Confirm and execute a paused HarnessRun's pending_action (with optional edited args)."""
    import hmac
    from app.models.ai_provider import HarnessRun
    from app.models.admin_copilot import AdminChatMessage
    from app.ai.role_tools import execute_role_action, get_tools_for_role, AgentToolError
    from app.ai.tool_schemas import invoke_tool_with_context, validate_and_coerce_args

    if g.role in ('student', 'platform_user'):
        return jsonify({'error': 'Students cannot execute administrative write actions.'}), 403

    inst_id = getattr(g, 'institution_id', None)
    q = HarnessRun.query.filter_by(id=run_id, user_id=g.user_id)
    if inst_id is not None:
        q = q.filter(HarnessRun.institution_id == inst_id)
    else:
        q = q.filter(HarnessRun.institution_id.is_(None))
    try:
        run = q.with_for_update().first()
    except Exception:
        run = q.first()
    if not run:
        return jsonify({'error': 'Harness run not found.'}), 404
    if run.status != 'awaiting_confirmation' or not isinstance(run.pending_action, dict):
        return jsonify({'error': 'Run is not awaiting confirmation.'}), 409

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    action_payload = dict(run.pending_action)
    action_name = action_payload.get('action') or ''
    original_args = action_payload.get('args') if isinstance(action_payload.get('args'), dict) else {}
    stored_digest = action_payload.get('preview_digest')

    # Make preview_digest mandatory when pending_action has a preview_digest
    client_digest = data.get('preview_digest')
    if stored_digest:
        if not isinstance(client_digest, str) or not hmac.compare_digest(client_digest.strip(), str(stored_digest)):
            return jsonify({
                'error': 'Action preview digest is required and must match the preview before confirming.',
                'code': 'PREVIEW_DIGEST_MISMATCH',
            }), 409
    elif client_digest is not None:
        computed_digest = _compute_action_preview_digest(action_name, original_args)
        if not isinstance(client_digest, str) or not hmac.compare_digest(client_digest.strip(), str(computed_digest)):
            return jsonify({
                'error': 'Action preview digest mismatch. Please refresh and review the action before confirming.',
                'code': 'PREVIEW_DIGEST_MISMATCH',
            }), 409

    # Merge edited args safely — NEVER allow overwriting protected/scoped keys
    args_edited = False
    if isinstance(data.get('args'), dict):
        merged_args = {k: v for k, v in original_args.items() if k not in _PROTECTED_ACTION_KEYS}
        for k, v in data['args'].items():
            if k in _PROTECTED_ACTION_KEYS:
                continue
            merged_args[k] = v
            args_edited = True
        action_payload['args'] = merged_args
    else:
        action_payload['args'] = {
            k: v for k, v in original_args.items()
            if k not in _PROTECTED_ACTION_KEYS
        }

    role_key = 'admin' if g.role == 'platform_admin' else g.role
    blocked = _check_action_policy_allowed(
        g.institution_id, g.user_id, role_key, action_name
    )
    if blocked:
        return jsonify(blocked[0]), blocked[1]

    # Atomic CAS transition before executing any side effects to prevent double-execution races
    cas_q = HarnessRun.query.filter(
        HarnessRun.id == run.id,
        HarnessRun.user_id == g.user_id,
        HarnessRun.status == 'awaiting_confirmation',
    )
    if inst_id is not None:
        cas_q = cas_q.filter(HarnessRun.institution_id == inst_id)
    else:
        cas_q = cas_q.filter(HarnessRun.institution_id.is_(None))
    cas_rows = cas_q.update({'status': 'executing'}, synchronize_session=False)
    if cas_rows != 1:
        db.session.rollback()
        return jsonify({'error': 'Run is already executing or no longer awaiting confirmation.'}), 409
    db.session.commit()

    role_tools = get_tools_for_role(role_key)

    try:
        if action_name in role_tools:
            fn = role_tools[action_name][0]
            clean_args, val_err = validate_and_coerce_args(fn, action_payload.get('args') or {})
            if val_err:
                HarnessRun.query.filter_by(id=run.id, status='executing').update({'status': 'awaiting_confirmation'})
                db.session.commit()
                return jsonify({'error': val_err}), 400
            # Double-strip protected keys after coercion before invocation
            safe_args = {k: v for k, v in clean_args.items() if k not in _PROTECTED_ACTION_KEYS}
            result = invoke_tool_with_context(
                fn,
                safe_args,
                institution_id=g.institution_id,
                user_id=g.user_id,
                role=role_key,
            )
        else:
            if args_edited:
                # For non-registered fallback actions, ensure protected keys remain stripped
                action_payload['args'] = {
                    k: v for k, v in (action_payload.get('args') or {}).items()
                    if k not in _PROTECTED_ACTION_KEYS
                }
            result = execute_role_action(
                action_payload=action_payload,
                institution_id=g.institution_id,
                user_id=g.user_id,
                role=role_key,
            )

        run = HarnessRun.query.filter_by(id=run.id).first()
        steps = list(run.plan_steps or [])
        for st in steps:
            if st.get('status') == 'awaiting_confirmation':
                st['status'] = 'done'
                st['summary'] = (result.get('message') if isinstance(result, dict) else 'Confirmed & executed') or 'Executed'
        run.plan_steps = steps
        run.pending_action = None
        run.status = 'completed'
        run.completed_at = datetime.utcnow()

        summary_text = (result.get('message') if isinstance(result, dict) else None) or f"Confirmed and executed `{action_name}`."
        follow_msg = None
        if run.session_id:
            # Clear pending_action ONLY on AdminChatMessage rows matching this run_id
            pending_msgs = AdminChatMessage.query.filter(
                AdminChatMessage.session_id == run.session_id,
                AdminChatMessage.pending_action.isnot(None),
            ).all()
            for pm in pending_msgs:
                if isinstance(pm.pending_action, dict) and pm.pending_action.get('run_id') == run.id:
                    pm.pending_action = None
            follow_msg = AdminChatMessage(
                session_id=run.session_id,
                role='assistant',
                content=summary_text,
                mode=run.mode or 'agent',
                tool_calls=[{'tool': action_name, 'args': action_payload.get('args') or {}, 'result': result}],
            )
            db.session.add(follow_msg)

        try:
            from app.institution.audit import write_audit
            write_audit(
                g.user_id, g.institution_id, 'harness_run_resume',
                'harness_run', run.id,
                f"Confirmed and executed '{action_name}'",
            )
        except Exception:
            pass

        db.session.commit()
        return jsonify({
            'success': True,
            'result': result,
            'run': run.to_dict(),
            'assistant_message': follow_msg.to_dict() if follow_msg else None,
        }), 200
    except AgentToolError as exc:
        db.session.rollback()
        HarnessRun.query.filter_by(id=run_id, status='executing').update({'status': 'awaiting_confirmation'})
        db.session.commit()
        return jsonify({'error': str(exc)}), 400
    except Exception:
        db.session.rollback()
        HarnessRun.query.filter_by(id=run_id, status='executing').update({'status': 'failed'})
        db.session.commit()
        current_app.logger.error('[ai.routes] resume_harness_run failed for %s', run_id, exc_info=True)
        return jsonify({'error': 'Confirmed action failed due to an internal error.'}), 500


@ai_bp.route('/harness/runs/<run_id>/cancel', methods=['POST'])
@require_auth
def cancel_harness_run(run_id):
    """Cancel an active or awaiting_confirmation HarnessRun."""
    from app.models.ai_provider import HarnessRun
    from app.models.admin_copilot import AdminChatMessage

    q = HarnessRun.query.filter_by(id=run_id, user_id=g.user_id)
    if getattr(g, 'institution_id', None):
        q = q.filter(HarnessRun.institution_id == g.institution_id)
    else:
        q = q.filter(HarnessRun.institution_id.is_(None))
    run = q.first()
    if not run:
        return jsonify({'error': 'Harness run not found.'}), 404
    run.status = 'cancelled'
    run.pending_action = None
    run.completed_at = datetime.utcnow()
    if run.session_id:
        pending_msgs = AdminChatMessage.query.filter(
            AdminChatMessage.session_id == run.session_id,
            AdminChatMessage.pending_action.isnot(None),
        ).all()
        for pm in pending_msgs:
            if isinstance(pm.pending_action, dict) and pm.pending_action.get('run_id') in (None, run.id):
                pm.pending_action = None
    db.session.commit()
    return jsonify({'success': True, 'run': run.to_dict()}), 200


# ══════════════════════════════════════════════════════════════════════════════
# Multi-Format Document Management for Scoped RAG + Generated Document Downloads
# ══════════════════════════════════════════════════════════════════════════════

@ai_bp.route('/documents', methods=['GET'])
@ai_bp.route('/harness/documents', methods=['GET'])
@require_auth
def list_documents():
    """List uploaded RAG documents visible to the authenticated user."""
    from app.models.admin_copilot import InstitutionDocument
    from sqlalchemy import or_
    from app.ai.harness import _filter_visible_documents_query
    q = InstitutionDocument.query
    if g.role == 'platform_admin':
        inst_filter = (request.args.get('institution_id') or '').strip()
        if inst_filter:
            q = q.filter(InstitutionDocument.institution_id == inst_filter)
    else:
        q = _filter_visible_documents_query(q, g.institution_id, g.user_id, g.role)
    docs = q.order_by(InstitutionDocument.created_at.desc()).all()
    return jsonify({'documents': [d.to_dict() for d in docs]}), 200


@ai_bp.route('/documents/upload', methods=['POST'])
@ai_bp.route('/harness/documents/upload', methods=['POST'])
@limiter.limit("10 per minute")
@require_auth
def upload_document():
    """
    Upload a document (.pdf, .docx, .xlsx, .csv, .md, .txt), extract text & chunks,
    and index for scoped RAG retrieval.
    """
    import os
    import uuid
    from werkzeug.utils import secure_filename
    from app.models.admin_copilot import InstitutionDocument
    from app.ai.harness import extract_multi_format_chunks, SUPPORTED_RAG_EXTENSIONS

    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if not file or not file.filename:
        return jsonify({'error': 'Filename is empty'}), 400

    orig_filename = secure_filename(file.filename)
    if not orig_filename.lower().endswith(SUPPORTED_RAG_EXTENSIONS):
        return jsonify({
            'error': f"Unsupported file format. Supported formats: {', '.join(SUPPORTED_RAG_EXTENSIONS)}"
        }), 400

    raw_scope_type = (request.form.get('scope_type') or '').strip()
    scope_type = raw_scope_type or 'user'
    if scope_type not in ('institution', 'course', 'section', 'user'):
        return jsonify({'error': 'Invalid scope_type'}), 400
    raw_scope_id = (request.form.get('scope_id') or '').strip() or None
    target_inst_id = g.institution_id
    if scope_type == 'user':
        scope_id = g.user_id
    elif scope_type == 'institution':
        if g.role not in ('institution_admin', 'platform_admin'):
            return jsonify({'error': 'Institution scope requires admin privileges'}), 403
        if g.role != 'platform_admin':
            if raw_scope_id and raw_scope_id != g.institution_id:
                return jsonify({'error': 'Cannot upload documents into another institution'}), 403
            scope_id = g.institution_id
        else:
            scope_id = raw_scope_id or g.institution_id
            target_inst_id = scope_id
    elif scope_type == 'course':
        if g.role not in ('platform_admin', 'institution_admin', 'instructor'):
            return jsonify({'error': 'Only instructors and administrators can upload course-scoped documents'}), 403
        from app.models.subject import Subject as _SubjModel
        subj = _SubjModel.query.get(raw_scope_id) if raw_scope_id else None
        if not subj or (g.role != 'platform_admin' and subj.institution_id != g.institution_id):
            return jsonify({'error': 'Invalid course scope'}), 403
        if g.role == 'instructor':
            from app.models.academic import SectionSubject as _SSModel
            _assigned = _SSModel.query.filter(
                _SSModel.institution_id == g.institution_id,
                _SSModel.subject_id == subj.id,
                db.or_(_SSModel.instructor_id == g.user_id, _SSModel.co_instructor_id == g.user_id),
            ).first()
            if not _assigned:
                return jsonify({'error': 'Forbidden: not assigned to this course'}), 403
        scope_id = subj.id
        target_inst_id = subj.institution_id
    else:  # section
        if g.role not in ('platform_admin', 'institution_admin', 'instructor'):
            return jsonify({'error': 'Only instructors and administrators can upload section-scoped documents'}), 403
        from app.models.academic import Section as _SecModel
        sec = _SecModel.query.get(raw_scope_id) if raw_scope_id else None
        if not sec or (g.role != 'platform_admin' and sec.institution_id != g.institution_id):
            return jsonify({'error': 'Invalid section scope'}), 403
        if g.role == 'instructor':
            from app.models.academic import SectionSubject as _SSModel
            _assigned = _SSModel.query.filter(
                _SSModel.institution_id == g.institution_id,
                _SSModel.section_id == sec.id,
                db.or_(_SSModel.instructor_id == g.user_id, _SSModel.co_instructor_id == g.user_id),
            ).first()
            if not _assigned:
                return jsonify({'error': 'Forbidden: not assigned to this section'}), 403
        scope_id = sec.id
        target_inst_id = sec.institution_id

    if target_inst_id:
        existing_count = InstitutionDocument.query.filter_by(institution_id=target_inst_id).count()
        if existing_count >= 200:
            return jsonify({'error': 'Institution document quota reached (max 200 documents). Delete unused files first.'}), 400

    # Magic-byte validation to block disguised executables/scripts
    head = file.stream.read(16)
    file.stream.seek(0)
    ext_lower = os.path.splitext(orig_filename)[1].lower()
    if ext_lower == '.pdf' and not head.startswith(b'%PDF-'):
        return jsonify({'error': 'Invalid PDF file signature.'}), 400
    if ext_lower in ('.docx', '.xlsx', '.pptx') and not head.startswith(b'PK\x03\x04'):
        return jsonify({'error': f'Invalid {ext_lower} archive signature.'}), 400
    if ext_lower == '.png' and not head.startswith(b'\x89PNG\r\n\x1a\n'):
        return jsonify({'error': 'Invalid PNG image signature.'}), 400
    if ext_lower in ('.jpg', '.jpeg') and not head.startswith(b'\xff\xd8\xff'):
        return jsonify({'error': 'Invalid JPEG image signature.'}), 400
    if ext_lower == '.webp' and not (head.startswith(b'RIFF') and head[8:12] == b'WEBP'):
        return jsonify({'error': 'Invalid WEBP image signature.'}), 400
    if ext_lower in ('.txt', '.md', '.csv', '.tsv', '.json'):
        is_utf16_bom = head.startswith((b'\xff\xfe', b'\xfe\xff'))
        if not is_utf16_bom and b'\x00' in head:
            return jsonify({'error': 'Binary content detected in text document.'}), 400

    upload_dir = os.path.join(current_app.root_path, '..', 'uploads', 'institution_docs')
    os.makedirs(upload_dir, exist_ok=True)

    file_id = str(uuid.uuid4())
    stored_name = f"{file_id}_{orig_filename}"
    file_path = os.path.join(upload_dir, stored_name)
    file.save(file_path)
    file_size = os.path.getsize(file_path)

    def _cleanup_upload():
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except OSError:
            pass

    try:
        chunks, page_count, doc_type = extract_multi_format_chunks(file_path, orig_filename, file_id)
    except Exception as exc:
        _cleanup_upload()
        current_app.logger.warning("[harness.rag] parsing error for %s: %s", orig_filename, exc)
        return jsonify({'error': 'Failed to parse document.'}), 400

    doc = InstitutionDocument(
        id=file_id,
        institution_id=target_inst_id,
        uploaded_by=g.user_id,
        scope_type=scope_type,
        scope_id=scope_id,
        doc_type=doc_type,
        filename=orig_filename,
        file_path=file_path,
        file_size=file_size,
        page_count=page_count,
        chunks=chunks,
        status='indexed',
    )
    try:
        db.session.add(doc)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        _cleanup_upload()
        current_app.logger.error("[harness.rag] failed to persist document %s: %s", orig_filename, exc)
        return jsonify({'error': 'Failed to save uploaded document.'}), 500

    # Index chunk embeddings for semantic retrieval (never blocks upload).
    try:
        from app.models.ai_documents import DocumentChunk
        from app.ai.rag_embeddings import embed_chunks
        chunk_texts = [c.get('text', '') for c in chunks]
        vectors = embed_chunks(chunk_texts, institution_id=target_inst_id)
        for i, (c, vec) in enumerate(zip(chunks, vectors)):
            row = DocumentChunk(
                document_id=doc.id,
                institution_id=target_inst_id,
                scope_type=scope_type,
                scope_id=scope_id,
                chunk_index=i,
                chunk_id=c.get('chunk_id', f"{file_id}_{i}"),
                text=c.get('text', ''),
                page=c.get('page'),
                embedding=vec,
            )
            db.session.add(row)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("[harness.rag] chunk embedding skipped for %s: %s", orig_filename, exc)

    if g.institution_id and g.role == 'institution_admin':
        try:
            from app.institution.audit import write_audit
            write_audit(g.user_id, g.institution_id, 'upload_document', 'document', doc.id,
                        f"Uploaded {doc_type.upper()} '{orig_filename}' ({page_count} pages, {len(chunks)} chunks)")
        except Exception:
            pass

    return jsonify({
        'success': True,
        'document': doc.to_dict(),
        'message': f"Document '{orig_filename}' indexed with {len(chunks)} searchable chunks.",
    }), 201


@ai_bp.route('/documents/<doc_id>', methods=['DELETE'])
@ai_bp.route('/harness/documents/<doc_id>', methods=['DELETE'])
@require_auth
def delete_document(doc_id):
    """Delete an uploaded RAG document."""
    import os
    from app.models.admin_copilot import InstitutionDocument

    q = InstitutionDocument.query.filter_by(id=doc_id)
    if g.role == 'platform_admin':
        pass
    elif g.role == 'institution_admin' and g.institution_id:
        q = q.filter(
            InstitutionDocument.institution_id == g.institution_id,
            db.or_(InstitutionDocument.uploaded_by == g.user_id, InstitutionDocument.scope_type != 'user'),
        )
    else:
        q = q.filter_by(uploaded_by=g.user_id)
    doc = q.first()
    if not doc:
        return jsonify({'error': 'Document not found or permission denied'}), 404

    file_to_remove = doc.file_path
    try:
        from app.models.ai_documents import DocumentChunk
        DocumentChunk.query.filter_by(document_id=doc_id).delete()
        db.session.delete(doc)
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Failed to delete document'}), 500

    if file_to_remove:
        try:
            if os.path.exists(file_to_remove):
                os.remove(file_to_remove)
        except OSError as exc:
            current_app.logger.warning("[harness.rag] failed to unlink %s: %s", file_to_remove, exc)
    return jsonify({'success': True, 'deleted_id': doc_id}), 200


@ai_bp.route('/generated-docs/<doc_id>/download', methods=['GET'])
@require_auth
def download_generated_document(doc_id):
    """Download an on-demand AI-generated study sheet, cheat sheet, study plan, or report."""
    import os
    import io
    from flask import send_file
    from app.models.admin_copilot import AIGeneratedDocument

    doc = AIGeneratedDocument.query.filter_by(id=doc_id).first()
    if not doc:
        return jsonify({'error': 'Generated document not found'}), 404
    is_owner = (doc.user_id == g.user_id)
    is_platform = g.role in ('platform_admin', 'admin')
    is_same_tenant_admin = (
        g.role == 'institution_admin'
        and bool(g.institution_id)
        and doc.institution_id == g.institution_id
    )
    if not (is_owner or is_platform or is_same_tenant_admin):
        return jsonify({'error': 'Access denied'}), 403

    mime_map = {
        'md': 'text/markdown',
        'csv': 'text/csv',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'pdf': 'application/pdf',
        'txt': 'text/plain',
    }
    mimetype = mime_map.get(doc.format, 'application/octet-stream')
    safe_title = secure_filename((doc.title or 'document').replace(' ', '_')) or 'document'
    dl_name = f"{safe_title}.{doc.format}"

    if doc.file_path and os.path.exists(doc.file_path):
        allowed_base = os.path.realpath(os.path.join(current_app.root_path, '..', 'uploads'))
        real_target = os.path.realpath(doc.file_path)
        if os.path.commonpath([allowed_base, real_target]) == allowed_base:
            return send_file(real_target, mimetype=mimetype, as_attachment=True, download_name=dl_name)

    # Fallback to serving content_text from DB
    buf = io.BytesIO((doc.content_text or '').encode('utf-8'))
    return send_file(buf, mimetype=mimetype, as_attachment=True, download_name=dl_name)


@ai_bp.route('/harness/quota', methods=['GET'])
@require_auth
def get_harness_quota():
    """Return live AI Coach daily call/token quota for the authenticated learner."""
    from app.ai.platform_mentor_tools import platform_get_my_ai_quota_and_plan
    info = platform_get_my_ai_quota_and_plan(g.user_id, getattr(g, 'institution_id', None))
    return jsonify(info), 200


# ══════════════════════════════════════════════════════════════════════════════
# AI Harness v4 Endpoints: Memory, Proactive Nudges, Async Jobs, Feedback,
# Platform Admin Trace Inspector, and Granular Tool Policy / Budget Controls
# ══════════════════════════════════════════════════════════════════════════════

@ai_bp.route('/harness/memories', methods=['GET'])
@require_auth
def list_harness_memories():
    from app.ai.memory_service import list_user_memories
    include_inactive = request.args.get('include_inactive', 'true').lower() != 'false'
    items = list_user_memories(
        g.user_id,
        include_inactive=include_inactive,
        institution_id=getattr(g, 'institution_id', None),
    )
    return jsonify({'memories': items}), 200


@ai_bp.route('/harness/memories', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def create_harness_memory():
    from app.ai.memory_service import create_user_memory
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    try:
        mem = create_user_memory(
            user_id=g.user_id,
            institution_id=getattr(g, 'institution_id', None),
            content=data.get('content') or '',
            category=data.get('category') or 'preference',
            source='user_explicit',
        )
        return jsonify({'memory': mem.to_dict()}), 201
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400


@ai_bp.route('/harness/memories/<memory_id>', methods=['PATCH'])
@require_auth
@limiter.limit("30 per minute")
def update_harness_memory(memory_id):
    from app.ai.memory_service import update_user_memory
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    try:
        mem = update_user_memory(
            memory_id=memory_id,
            user_id=g.user_id,
            institution_id=getattr(g, 'institution_id', None),
            content=data.get('content'),
            category=data.get('category'),
            is_active=data.get('is_active') if 'is_active' in data else None,
        )
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    if not mem:
        return jsonify({'error': 'Memory not found'}), 404
    return jsonify({'memory': mem.to_dict()}), 200


@ai_bp.route('/harness/memories/<memory_id>', methods=['DELETE'])
@require_auth
@limiter.limit("30 per minute")
def delete_harness_memory(memory_id):
    from app.ai.memory_service import delete_user_memory
    ok = delete_user_memory(
        memory_id=memory_id,
        user_id=g.user_id,
        institution_id=getattr(g, 'institution_id', None),
    )
    if not ok:
        return jsonify({'error': 'Memory not found'}), 404
    return jsonify({'success': True, 'deleted_id': memory_id}), 200


@ai_bp.route('/harness/nudges', methods=['GET'])
@require_auth
def get_harness_nudges():
    from app.ai.nudges_service import get_role_nudges
    nudges = get_role_nudges(
        user_id=g.user_id,
        role=g.role,
        institution_id=getattr(g, 'institution_id', None),
    )
    return jsonify({'nudges': nudges}), 200


@ai_bp.route('/harness/jobs', methods=['POST'])
@require_auth
@limiter.limit("10 per minute")
def create_harness_async_job():
    from app.ai.async_jobs import start_async_harness_job
    if g.role in ('student', 'platform_user'):
        return jsonify({'error': 'Background administrative jobs require instructor or admin privileges.'}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    job_type = data.get('job_type') or 'report_export'
    if not isinstance(job_type, str):
        return jsonify({'error': 'job_type must be a string.'}), 400
    raw_title = data.get('title')
    if raw_title is not None and not isinstance(raw_title, str):
        return jsonify({'error': 'title must be a string.'}), 400
    title = (raw_title or '').strip() or job_type.replace('_', ' ').title()
    input_payload = data.get('input_payload') if isinstance(data.get('input_payload'), dict) else {}
    try:
        job = start_async_harness_job(
            user_id=g.user_id,
            institution_id=getattr(g, 'institution_id', None),
            role=g.role,
            job_type=job_type,
            title=title,
            input_payload=input_payload,
        )
        return jsonify({'job': job.to_dict()}), 202
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400


@ai_bp.route('/harness/jobs', methods=['GET'])
@require_auth
def list_harness_async_jobs():
    from app.models.admin_copilot import AIAsyncJob
    inst_id = getattr(g, 'institution_id', None)
    q = AIAsyncJob.query.filter_by(user_id=g.user_id)
    if inst_id is not None:
        q = q.filter(AIAsyncJob.institution_id == inst_id)
    else:
        q = q.filter(AIAsyncJob.institution_id.is_(None))
    rows = (
        q.order_by(AIAsyncJob.created_at.desc())
        .limit(20)
        .all()
    )
    return jsonify({'jobs': [r.to_dict() for r in rows]}), 200


@ai_bp.route('/harness/jobs/<job_id>', methods=['GET'])
@require_auth
def get_harness_async_job(job_id):
    from app.models.admin_copilot import AIAsyncJob
    inst_id = getattr(g, 'institution_id', None)
    q = AIAsyncJob.query.filter_by(id=job_id, user_id=g.user_id)
    if inst_id is not None:
        q = q.filter(AIAsyncJob.institution_id == inst_id)
    else:
        q = q.filter(AIAsyncJob.institution_id.is_(None))
    job = q.first()
    if not job:
        return jsonify({'error': 'Background job not found'}), 404
    return jsonify({'job': job.to_dict()}), 200


@ai_bp.route('/harness/messages/<message_id>/feedback', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def submit_harness_message_feedback(message_id):
    from app.models.admin_copilot import AdminChatMessage, AdminChatSession
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    rating = data.get('rating')
    if rating is not None and rating not in ('up', 'down'):
        return jsonify({'error': "rating must be 'up', 'down', or null"}), 400
    note = data.get('note')
    if note is not None and not isinstance(note, str):
        return jsonify({'error': 'note must be a string'}), 400

    inst_id = getattr(g, 'institution_id', None)
    msg = (
        AdminChatMessage.query
        .join(AdminChatSession, AdminChatMessage.session_id == AdminChatSession.id)
        .filter(
            AdminChatMessage.id == message_id,
            AdminChatSession.user_id == g.user_id,
            AdminChatSession.institution_id == inst_id
            if inst_id is not None
            else AdminChatSession.institution_id.is_(None),
        )
        .first()
    )
    if not msg:
        return jsonify({'error': 'Message not found'}), 404
    if msg.role != 'assistant':
        return jsonify({'error': 'Feedback can only be submitted on assistant messages'}), 400

    msg.feedback_rating = rating
    msg.feedback_note = (note or '').strip()[:500] or None
    msg.feedback_at = datetime.utcnow() if rating else None
    db.session.commit()
    return jsonify({'success': True, 'message': msg.to_dict()}), 200


@ai_bp.route('/harness/admin/traces', methods=['GET'])
@require_auth
@require_role('platform_admin', 'admin')
def get_harness_admin_traces():
    """Platform Admin AI Trace Inspector: paginated, filterable traces with tool call payloads, latency, cost, and feedback."""
    import json as _json
    import math
    from app.models.ai_provider import HarnessRun
    from app.models.admin_copilot import AdminChatMessage
    from app.models.user import User
    from app.models.institution import Institution
    from app.models.ai_usage import _estimate_cost

    def _safe_serialize_payload(val, max_len: int = 8000):
        if val is None:
            return None
        try:
            dumped = _json.dumps(val, default=str)
            if len(dumped) <= max_len:
                return _json.loads(dumped)
            return {'_truncated': True, 'preview': dumped[:max_len]}
        except Exception:
            return str(val)[:max_len]

    page = max(1, request.args.get('page', 1, type=int) or 1)
    per_page = min(100, max(1, request.args.get('per_page', 25, type=int) or 25))
    days = min(90, max(1, request.args.get('days', 30, type=int) or 30))
    role_filter = (request.args.get('role') or '').strip()
    status_filter = (request.args.get('status') or '').strip()
    inst_filter = (request.args.get('institution_id') or '').strip()
    search_q = (request.args.get('search') or '').strip()
    since = datetime.utcnow() - timedelta(days=days)

    q = HarnessRun.query.filter(HarnessRun.created_at >= since)
    if role_filter:
        q = q.filter(HarnessRun.role == role_filter)
    if status_filter:
        q = q.filter(HarnessRun.status == status_filter)
    if inst_filter:
        q = q.filter(HarnessRun.institution_id == inst_filter)
    if search_q:
        like_pat = f'%{search_q}%'
        q = q.filter(
            db.or_(
                HarnessRun.prompt.ilike(like_pat),
                HarnessRun.model_used.ilike(like_pat),
                HarnessRun.provider_used.ilike(like_pat),
            )
        )

    total = q.count()
    pages = max(1, math.ceil(total / per_page)) if total else 0
    runs = (
        q.order_by(HarnessRun.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    user_ids = {r.user_id for r in runs if r.user_id}
    inst_ids = {r.institution_id for r in runs if r.institution_id}
    users_map = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    insts_map = {i.id: i for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}

    tool_stats: dict[str, dict] = {}
    trace_rows = []
    for r in runs:
        tcalls = r.tool_calls if isinstance(r.tool_calls, list) else []
        serialized_tcalls = []
        for tc in tcalls:
            if not isinstance(tc, dict):
                continue
            tname = tc.get('tool') or tc.get('name') or 'unknown'
            dur_ms = int(tc.get('duration_ms') or tc.get('latency_ms') or 0)
            raw_args = tc.get('args') if 'args' in tc else tc.get('arguments')
            st = tool_stats.setdefault(tname, {'tool': tname, 'calls': 0, 'errors': 0, 'total_ms': 0})
            st['calls'] += 1
            if tc.get('error'):
                st['errors'] += 1
            st['total_ms'] += dur_ms
            serialized_tcalls.append({
                'tool': tname,
                'args': _safe_serialize_payload(raw_args),
                'result': _safe_serialize_payload(tc.get('result')),
                'duration_ms': dur_ms,
                'ok': not bool(tc.get('error')),
                'error': str(tc.get('error'))[:500] if tc.get('error') else None,
            })

        u = users_map.get(r.user_id)
        inst = insts_map.get(r.institution_id)
        est_cost = _estimate_cost(r.model_used or '', r.total_tokens or 0)
        trace_rows.append({
            'id': r.id,
            'session_id': r.session_id,
            'user_id': r.user_id,
            'user_name': u.full_name if u else 'Unknown',
            'user_email': u.email if u else '',
            'role': r.role,
            'institution_id': r.institution_id,
            'institution_name': inst.name if inst else 'Platform / Individual',
            'prompt': (r.prompt or '')[:500],
            'status': r.status,
            'provider_used': r.provider_used or 'deterministic',
            'model_used': r.model_used or 'offline-fallback',
            'total_tokens': r.total_tokens or 0,
            'estimated_cost_usd': est_cost,
            'latency_ms': r.latency_ms or 0,
            'tool_count': len(serialized_tcalls),
            'tool_calls': serialized_tcalls,
            'created_at': r.created_at.isoformat() if r.created_at else None,
        })

    per_tool_summary = []
    for st in sorted(tool_stats.values(), key=lambda x: x['calls'], reverse=True)[:20]:
        avg_ms = int(round(st['total_ms'] / st['calls'])) if st['calls'] else 0
        fail_pct = round((st['errors'] / st['calls']) * 100.0, 1) if st['calls'] else 0.0
        per_tool_summary.append({
            'tool': st['tool'],
            'calls': st['calls'],
            'errors': st['errors'],
            'failure_rate_pct': fail_pct,
            'avg_latency_ms': avg_ms,
        })

    up_count = AdminChatMessage.query.filter(
        AdminChatMessage.feedback_rating == 'up',
        AdminChatMessage.created_at >= since,
    ).count()
    down_count = AdminChatMessage.query.filter(
        AdminChatMessage.feedback_rating == 'down',
        AdminChatMessage.created_at >= since,
    ).count()
    total_rated = up_count + down_count
    satisfaction_pct = round((up_count / total_rated) * 100.0, 1) if total_rated > 0 else None

    return jsonify({
        'traces': trace_rows,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages,
        'per_tool_metrics': per_tool_summary,
        'feedback_summary': {
            'thumbs_up': up_count,
            'thumbs_down': down_count,
            'total_rated': total_rated,
            'satisfaction_pct': satisfaction_pct,
        },
    }), 200


@ai_bp.route('/harness/admin/kill-switch', methods=['GET', 'PUT'])
@require_auth
@require_role('platform_admin', 'admin')
def manage_admin_kill_switch():
    """Get or toggle global and per-tenant AI kill switches (persisted in PlatformConfig)."""
    import json as _json
    from app.models.institution import PlatformConfig, Institution

    def _load_overrides() -> dict:
        raw = PlatformConfig.get('ai_tenant_kill_switches', '{}') or '{}'
        try:
            parsed = _json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    if request.method == 'PUT':
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400

        reason_val = str(data.get('reason') or '').strip()[:500]
        if 'global_disabled' in data:
            g_disabled = bool(data.get('global_disabled'))
            PlatformConfig.set('ai_enabled', 'false' if g_disabled else 'true', updated_by=g.user_id)
            PlatformConfig.set('ai_global_disabled_reason', reason_val if g_disabled else '', updated_by=g.user_id)
            PlatformConfig.invalidate_cache('ai_enabled')
            PlatformConfig.invalidate_cache('ai_global_disabled_reason')

        if 'institution_id' in data and data.get('institution_id'):
            tid = str(data.get('institution_id')).strip()
            inst = Institution.query.get(tid)
            if not inst:
                return jsonify({'error': 'Institution not found.'}), 404
            t_disabled = bool(data.get('disabled', False))
            overrides = _load_overrides()
            if t_disabled:
                overrides[tid] = {
                    'disabled': True,
                    'reason': reason_val,
                    'updated_at': datetime.utcnow().isoformat(),
                    'updated_by': g.user_id,
                }
            else:
                overrides.pop(tid, None)
            PlatformConfig.set('ai_tenant_kill_switches', _json.dumps(overrides), updated_by=g.user_id)
            PlatformConfig.invalidate_cache('ai_tenant_kill_switches')

        db.session.commit()

    global_disabled = PlatformConfig.get('ai_enabled', 'true').lower() == 'false'
    global_reason = (PlatformConfig.get('ai_global_disabled_reason', '') or '').strip()
    overrides = _load_overrides()
    inst_ids = list(overrides.keys())
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}

    tenant_overrides = []
    for tid, cfg in overrides.items():
        if not isinstance(cfg, dict):
            continue
        tenant_overrides.append({
            'institution_id': tid,
            'institution_name': inst_map.get(tid, 'Unknown Institution'),
            'disabled': bool(cfg.get('disabled', False)),
            'reason': cfg.get('reason') or '',
            'updated_at': cfg.get('updated_at'),
        })

    return jsonify({
        'global_disabled': global_disabled,
        'global_reason': global_reason,
        'tenant_overrides': tenant_overrides,
    }), 200


@ai_bp.route('/harness/admin/provider-health', methods=['GET'])
@require_auth
@require_role('platform_admin', 'admin')
def get_admin_provider_health():
    """Return live provider circuit-breaker states from the provider registry."""
    from app.ai.providers.registry import resolve_provider_chain
    from app.ai.providers.circuit_breaker import get_circuit_status, _mem_circuits, _lock as _cb_lock

    chain = resolve_provider_chain()
    seen: dict[str, dict] = {}
    for spec in chain:
        key = spec.provider_type
        c_status = get_circuit_status(spec.id)
        if key not in seen:
            # Count consecutive failures from in-memory fallback if available
            consecutive_failures = 0
            with _cb_lock:
                prefix = f'nexlab:ai:cb:{spec.id}:'
                for mk, entry in _mem_circuits.items():
                    if mk.startswith(prefix):
                        consecutive_failures = max(consecutive_failures, int(entry.get('failures', 0)))
            seen[key] = {
                'provider': key,
                'provider_id': spec.id,
                'configured': True,
                'state': c_status.get('state', 'closed'),
                'consecutive_failures': consecutive_failures,
                'cooldown_remaining_s': c_status.get('cooldown_remaining_s', 0),
                'in_flight': 0,
                'last_error': c_status.get('reason'),
            }
        else:
            if c_status.get('state') == 'open':
                seen[key]['state'] = 'open'
                seen[key]['cooldown_remaining_s'] = max(
                    seen[key]['cooldown_remaining_s'],
                    c_status.get('cooldown_remaining_s', 0),
                )
                seen[key]['last_error'] = c_status.get('reason') or seen[key]['last_error']

    return jsonify({'providers': list(seen.values())}), 200


@ai_bp.route('/harness/admin/provider-health/<provider>/reset', methods=['POST'])
@require_auth
@require_role('platform_admin', 'admin')
def reset_admin_provider_health(provider):
    """Reset circuit breaker state for a provider (by provider_type or provider_id)."""
    from app.ai.providers.circuit_breaker import reset_circuit
    from app.ai.providers.registry import resolve_provider_chain

    target = (provider or '').strip()
    if not target:
        return jsonify({'error': 'provider is required'}), 400

    reset_ids = set()
    reset_circuit(target)
    reset_ids.add(target)

    for spec in resolve_provider_chain():
        if spec.provider_type.lower() == target.lower() or spec.id == target:
            reset_circuit(spec.id)
            reset_ids.add(spec.id)

    return jsonify({
        'success': True,
        'provider': target,
        'reset_ids': sorted(reset_ids),
    }), 200


@ai_bp.route('/harness/policy/tools', methods=['GET', 'PUT'])
@require_auth
@require_role('platform_admin', 'admin', 'institution_admin')
def manage_harness_tool_policy():
    """Get or update granular per-role disabled tools & monthly USD budget auto-downgrade."""
    import json
    from app.models.ai_usage import AIPolicy
    from app.ai.gate import get_budget_status
    from app.ai.role_tools import get_tools_for_role

    target_inst = (request.args.get('institution_id') or '').strip() if g.role in ('platform_admin', 'admin') else g.institution_id
    from app.models.institution import Institution
    if not target_inst and g.role in ('platform_admin', 'admin'):
        first_inst = Institution.query.first()
        target_inst = first_inst.id if first_inst else None
    if not target_inst:
        return jsonify({'error': 'institution_id is required'}), 400
    if not Institution.query.get(target_inst):
        return jsonify({'error': 'Institution not found'}), 404

    policy = AIPolicy.get_or_create(target_inst, updated_by=g.user_id)

    if request.method == 'PUT':
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Request body must be a JSON object.'}), 400
        if 'disabled_tools' in data:
            raw_map = data.get('disabled_tools')
            if not isinstance(raw_map, dict):
                return jsonify({'error': 'disabled_tools must be an object mapping role -> list of tool names'}), 400
            clean_map = {}
            for k, v in raw_map.items():
                if isinstance(v, list):
                    clean_map[str(k)] = sorted({str(x).strip() for x in v if str(x).strip()})
            policy.disabled_tools_json = json.dumps(clean_map)
        if 'monthly_budget_usd' in data:
            val = data.get('monthly_budget_usd')
            if val is None or val == '':
                policy.monthly_budget_usd = None
            else:
                try:
                    fval = float(val)
                    if fval < 0:
                        return jsonify({'error': 'monthly_budget_usd must be >= 0'}), 400
                    policy.monthly_budget_usd = fval
                except (TypeError, ValueError):
                    return jsonify({'error': 'monthly_budget_usd must be a number'}), 400
        if 'auto_downgrade_at_pct' in data:
            try:
                pct = int(data.get('auto_downgrade_at_pct'))
                if not (10 <= pct <= 100):
                    return jsonify({'error': 'auto_downgrade_at_pct must be between 10 and 100'}), 400
                policy.auto_downgrade_at_pct = pct
            except (TypeError, ValueError):
                return jsonify({'error': 'auto_downgrade_at_pct must be an integer'}), 400
        policy.updated_by = g.user_id
        policy.updated_at = datetime.utcnow()
        db.session.commit()
        try:
            from app.ai.policy_version_service import snapshot_policy_version
            snapshot_policy_version(
                institution_id=target_inst,
                author_user_id=g.user_id,
                policy_snapshot={
                    'monthly_budget_usd': policy.monthly_budget_usd,
                    'auto_downgrade_at_pct': policy.auto_downgrade_at_pct,
                    'disabled_tools_json': policy.disabled_tools_json,
                    'ai_enabled_global': policy.ai_enabled_global,
                    'ai_enabled_students': policy.ai_enabled_students,
                    'ai_enabled_instructors': policy.ai_enabled_instructors,
                    'daily_token_quota': policy.daily_token_quota,
                    'monthly_token_quota': policy.monthly_token_quota,
                    'hard_stop': policy.hard_stop,
                },
                change_summary=str(data.get('change_summary') or 'Updated tool & budget policy'),
            )
        except Exception:
            pass

    available_tools = {
        r: sorted(list(get_tools_for_role(r).keys()))
        for r in ('student', 'instructor', 'institution_admin')
    }
    return jsonify({
        'policy': policy.to_dict(),
        'budget_status': get_budget_status(target_inst),
        'available_tools': available_tools,
    }), 200
