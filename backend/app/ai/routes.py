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
        return jsonify({'error': str(e.reason)}), 403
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
        if _m_role not in ('user', 'assistant') or not isinstance(_m_content, str):
            return jsonify({'error': "Each message must have role 'user' or 'assistant' and string content."}), 400
        sanitized_messages.append({'role': _m_role, 'content': _m_content[:4000]})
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
        return jsonify({'error': str(e.reason)}), 403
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
        return jsonify({'error': str(e.reason)}), 403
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
        return jsonify({'error': str(e.reason)}), 403
    except AIQuotaExceeded as e:
        return jsonify({'error': e.reason, 'quota': e.quota, 'used': e.used}), 429

    if is_fallback or not response:
        return jsonify({'error': 'AI evaluation is temporarily unavailable. Please try again.'}), 503

    try:
        json_match = re.search(r'\{.*?\}', response, re.DOTALL)
        raw_result = json.loads(json_match.group()) if json_match else None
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
        return jsonify({'error': str(e.reason)}), 403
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


# ── Groq helpers ────────────────────────────────────────────────────────────

def _call_groq(system_prompt: str, user_message: str, pool: str, max_tokens: int = 200):
    """Single-turn Groq call with automatic model rotation on rate limits."""
    from app.ai.groq_client import groq_single
    text, model, is_fallback, _ = groq_single(
        user_message, pool=pool, system_prompt=system_prompt,
        max_tokens=max_tokens, temperature=0.3
    )
    if text is None:
        return _get_fallback_hint(), None, True
    return text, model, is_fallback


def _call_groq_messages(messages: list, pool: str, max_tokens: int = 400):
    """Multi-turn Groq call with automatic model rotation on rate limits."""
    from app.ai.groq_client import groq_chat
    text, model, is_fallback, _ = groq_chat(
        messages, pool=pool, max_tokens=max_tokens, temperature=0.5
    )
    if text is None:
        return "I'm temporarily unavailable. Please try again in a moment.", None, True
    return text, model, is_fallback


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
        return jsonify({'error': str(e)}), 403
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
        return jsonify({'error': str(e.reason)}), 403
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

    run = AIAgentRun.query.filter_by(id=run_id, institution_id=g.institution_id).first()
    if not run:
        return jsonify({'error': 'Run not found'}), 404
    if run.status != 'pending_confirm':
        return jsonify({'error': 'Run is not pending confirmation'}), 400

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
    if status >= 300:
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
    from app.ai.gate import AIDisabled as AgentAIDisabled, AIQuotaExceeded as AgentQuotaExceeded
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
    attached_url = data.get('attached_url') if isinstance(data.get('attached_url'), str) else None
    wants_stream = bool(data.get('stream', False)) or ('text/event-stream' in (request.headers.get('Accept') or ''))

    # Students and Platform Users are always in Socratic 'chat' mode (cannot execute administrative agent mutations)
    if g.role in ('student', 'platform_user'):
        mode = 'chat'

    if not prompt:
        return jsonify({'error': 'prompt is required'}), 400
    if len(prompt) > 4000:
        return jsonify({'error': 'prompt must be 4000 characters or fewer'}), 400

    session = None
    if session_id:
        session = _scoped_chat_session_query(session_id).first()

    from app.models.user import User
    current_user = User.query.get(g.user_id)
    if not current_user:
        return jsonify({'error': 'User account not found or session expired. Please log in again.'}), 401

    inst_id = g.institution_id or current_user.institution_id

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

        assistant_msg = AdminChatMessage(
            session_id=sess.id,
            role='assistant',
            content=harness_result.get('answer', ''),
            mode=mode,
            tool_calls=harness_result.get('tool_calls', []),
            pending_action=harness_result.get('pending_action'),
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
                pending_action=harness_result.get('pending_action'),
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

        if caller_inst_id:
            try:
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
            'pending_action': harness_result.get('pending_action'),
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
                yield f"event: error\ndata: {json.dumps({'error': str(e.reason), 'status': 403})}\n\n"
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
        )
    except AgentAIDisabled as e:
        db.session.rollback()
        return jsonify({'error': str(e.reason)}), 403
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


@ai_bp.route('/chat/actions/execute', methods=['POST'])
@ai_bp.route('/harness/actions/execute', methods=['POST'])
@require_auth
def execute_chat_action():
    """
    Executes a confirmed pending_action for authorized roles (institution_admin, instructor, admin).
    """
    from app.ai.role_tools import execute_role_action, AgentToolError
    from app.models.admin_copilot import AdminChatMessage, AdminChatSession

    if g.role in ('student', 'platform_user'):
        return jsonify({'error': 'Students and platform learners cannot execute administrative write actions.'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    message_id = data.get('message_id')
    if not isinstance(message_id, str) or not message_id.strip():
        return jsonify({'error': 'message_id referencing a pending action is required'}), 400

    msg = (
        AdminChatMessage.query.join(
            AdminChatSession, AdminChatMessage.session_id == AdminChatSession.id
        )
        .filter(
            AdminChatMessage.id == message_id,
            AdminChatSession.user_id == g.user_id,
            AdminChatSession.institution_id == g.institution_id,
        )
        .with_for_update()
        .first()
    )
    if not msg or not isinstance(msg.pending_action, dict):
        return jsonify({'error': 'Pending action not found or already executed'}), 404

    action_payload = dict(msg.pending_action)
    msg.pending_action = None
    db.session.flush()

    try:
        result = execute_role_action(
            action_payload=action_payload,
            institution_id=g.institution_id,
            user_id=g.user_id,
            role='admin' if g.role == 'platform_admin' else g.role,
        )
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
def resume_harness_run(run_id):
    """Confirm and execute a paused HarnessRun's pending_action (with optional edited args)."""
    from app.models.ai_provider import HarnessRun
    from app.models.admin_copilot import AdminChatMessage
    from app.ai.role_tools import execute_role_action, get_tools_for_role, AgentToolError
    from app.ai.tool_schemas import validate_and_coerce_args

    if g.role in ('student', 'platform_user'):
        return jsonify({'error': 'Students cannot execute administrative write actions.'}), 403

    run = HarnessRun.query.filter_by(id=run_id, user_id=g.user_id).with_for_update().first()
    if not run:
        return jsonify({'error': 'Harness run not found.'}), 404
    if run.status != 'awaiting_confirmation' or not isinstance(run.pending_action, dict):
        return jsonify({'error': 'Run is not awaiting confirmation.'}), 409

    data = request.get_json(silent=True) or {}
    action_payload = dict(run.pending_action)
    if isinstance(data.get('args'), dict):
        merged_args = dict(action_payload.get('args') or {})
        merged_args.update(data['args'])
        action_payload['args'] = merged_args

    role_key = 'admin' if g.role == 'platform_admin' else g.role
    action_name = action_payload.get('action') or ''
    role_tools = get_tools_for_role(role_key)

    try:
        if action_name in role_tools:
            fn = role_tools[action_name][0]
            clean_args, val_err = validate_and_coerce_args(fn, action_payload.get('args') or {})
            if val_err:
                return jsonify({'error': val_err}), 400
            result = fn(**clean_args)
        else:
            result = execute_role_action(
                action_payload=action_payload,
                institution_id=g.institution_id,
                user_id=g.user_id,
                role=role_key,
            )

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
            follow_msg = AdminChatMessage(
                session_id=run.session_id,
                role='assistant',
                content=summary_text,
                mode=run.mode or 'agent',
                tool_calls=[{'tool': action_name, 'args': action_payload.get('args') or {}, 'result': result}],
            )
            db.session.add(follow_msg)
        db.session.commit()
        return jsonify({
            'success': True,
            'result': result,
            'run': run.to_dict(),
            'assistant_message': follow_msg.to_dict() if follow_msg else None,
        }), 200
    except AgentToolError as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': f'Confirmed action failed: {exc}'}), 500


@ai_bp.route('/harness/runs/<run_id>/cancel', methods=['POST'])
@require_auth
def cancel_harness_run(run_id):
    """Cancel an active or awaiting_confirmation HarnessRun."""
    from app.models.ai_provider import HarnessRun

    run = HarnessRun.query.filter_by(id=run_id, user_id=g.user_id).first()
    if not run:
        return jsonify({'error': 'Harness run not found.'}), 404
    run.status = 'cancelled'
    run.pending_action = None
    run.completed_at = datetime.utcnow()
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
    if ext_lower in ('.txt', '.md', '.csv', '.json') and b'\x00' in head:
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
        vectors = embed_chunks(chunk_texts)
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
