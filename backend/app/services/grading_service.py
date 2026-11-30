"""Grading Service — Canonical multi-component grading & rollup engine.

Aggregates:
  1. Auto-grade & code quality (0–100 scale) from final CodeAttempt submissions.
  2. Quiz grade (0–100 scale) from ContentModule(module_type='quiz') via ContentProgress.
  3. Viva grade (0–100 scale) from ContentModule(module_type='viva') via ContentProgress or VivaSession fallback.
  4. Hint deductions from HintLog (capped at 15.0%).
  5. Recalculates Grade.final_grade using the Experiment's 5-component rubric.
"""

import math
from datetime import datetime
from app.extensions import db
from app.models.experiment import Experiment, ContentModule, ContentProgress
from app.models.grading import Grade, HintLog
from app.models.submission import CodeAttempt



def _clamp_pct(raw_val):
    if raw_val is None:
        return None
    try:
        val = float(raw_val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    return max(0.0, min(100.0, val))


def _safe_weight(raw_w) -> float:
    if raw_w is None:
        return 0.0
    try:
        w = float(raw_w)
    except (TypeError, ValueError):
        return 0.0
    return w if (math.isfinite(w) and w > 0) else 0.0

def _attempt_weighted_pct(attempt) -> float | None:
    """Return canonical 0-100 weighted test-case percentage for a CodeAttempt."""
    if getattr(attempt, 'weighted_score', None) is not None:
        return max(0.0, min(100.0, float(attempt.weighted_score)))
    # Reconstruct weighted score from TestCaseResult + TestCase.points_weight if present
    try:
        from app.models.conductor import TestCaseResult
        from app.models.experiment import TestCase
        rows = (
            db.session.query(TestCaseResult.passed, TestCase.points_weight)
            .join(TestCase, TestCase.id == TestCaseResult.test_case_id)
            .filter(TestCaseResult.attempt_id == attempt.id)
            .all()
        )
        if rows:
            total_w = 0.0
            earned_w = 0.0
            for passed, raw_w in rows:
                try:
                    w = float(raw_w) if raw_w is not None else 1.0
                except (TypeError, ValueError):
                    w = 1.0
                if w <= 0:
                    w = 1.0
                total_w += w
                if passed:
                    earned_w += w
            if total_w > 0:
                return round((earned_w / total_w) * 100.0, 2)
    except Exception:
        pass
    if attempt.test_cases_total and attempt.test_cases_total > 0 and attempt.test_cases_passed is not None:
        pct = _clamp_pct((float(attempt.test_cases_passed) / float(attempt.test_cases_total)) * 100.0)
        return round(pct, 2) if pct is not None else None
    return None


def sync_student_experiment_grade(
    student_id: str,
    experiment_id: str,
    session_id: str = None,
    manual_grade: float = None,
    manual_feedback: str = None,
    graded_by: str = None,
    component_scores: dict = None,
    assessed: dict = None,
    force: bool = False,
    commit: bool = True,
) -> Grade:
    """Synchronize, calculate, and persist a student's Grade for an experiment.

    Pulls together code attempts, quiz modules, viva modules, and hint logs,
    applies the experiment's full 5-component rubric, and calculates the final grade.
    """
    exp = Experiment.query.get(experiment_id)
    if not exp:
        return None

    rubric = {
        'test_cases':   exp.rubric_test_cases if exp.rubric_test_cases is not None else 60,
        'lab_report':   exp.rubric_lab_report if exp.rubric_lab_report is not None else 20,
        'code_quality': exp.rubric_code_quality if exp.rubric_code_quality is not None else 10,
        'viva':         exp.rubric_viva if exp.rubric_viva is not None else 10,
        'quiz':         exp.rubric_quiz if exp.rubric_quiz is not None else 0,
    }

    grade = Grade.query.filter_by(
        student_id=student_id,
        experiment_id=experiment_id,
    ).first()

    # Release / override boundary: never silently overwrite locked grades unless force=True.
    if grade and grade.is_locked and not force:
        return grade

    is_new_grade = False
    if not grade:
        grade = Grade(
            student_id=student_id,
            experiment_id=experiment_id,
            session_id=session_id,
        )
        db.session.add(grade)
        is_new_grade = True
    elif session_id and not grade.session_id:
        grade.session_id = session_id

    overridden = set(grade.overridden_components or [])

    # 1. Auto Grade and Code Quality bound to the SAME accepted final CodeAttempt
    attempts = CodeAttempt.query.filter_by(
        student_id=student_id,
        experiment_id=experiment_id,
        is_final_submission=True,
    ).all()

    if attempts:
        scored_attempts = [
            (_attempt_weighted_pct(a), a.submitted_at or datetime.min, a)
            for a in attempts
        ]
        scored_attempts.sort(key=lambda item: (item[0] if item[0] is not None else -1.0, item[1]), reverse=True)
        best_pct, _, best_attempt = scored_attempts[0]
        grade.source_attempt_id = best_attempt.id
        if 'test_cases' not in overridden:
            if best_pct is not None:
                grade.auto_grade = round(best_pct, 2)

        # Bind code_quality_grade strictly to best_attempt (never cherry-pick max from another attempt)
        if 'code_quality' not in overridden:
            quality_map = {'A': 100.0, 'B': 85.0, 'C': 70.0, 'D': 55.0, 'E': 40.0, 'F': 25.0}
            if best_attempt.quality_grade in quality_map:
                grade.code_quality_grade = quality_map[best_attempt.quality_grade]
            else:
                grade.code_quality_grade = None

    # 2. Quiz Grade across all 'quiz' ContentModules for this experiment
    quiz_modules = ContentModule.query.filter_by(
        experiment_id=experiment_id,
        module_type='quiz',
    ).all()
    if quiz_modules:
        quiz_mod_ids = [m.id for m in quiz_modules]
        q_progress = ContentProgress.query.filter(
            ContentProgress.student_id == student_id,
            ContentProgress.module_id.in_(quiz_mod_ids),
            ContentProgress.completed == True,  # noqa: E712
        ).all()
        q_by_mod = {}
        for p in q_progress:
            val = _clamp_pct(p.score)
            if val is not None:
                q_by_mod[p.module_id] = val
        if q_by_mod and 'quiz' not in overridden:
            q_weights = [_safe_weight((m.content_data or {}).get('weight')) for m in quiz_modules]
            q_weight_total = sum(w for w in q_weights if w > 0)
            if q_weight_total > 0:
                weighted_sum = sum(q_by_mod.get(m.id, 0.0) * w for m, w in zip(quiz_modules, q_weights) if w > 0)
                grade.quiz_grade = round(_clamp_pct(weighted_sum / q_weight_total) or 0.0, 2)
            else:
                grade.quiz_grade = round(_clamp_pct(sum(q_by_mod.values()) / max(1, len(quiz_modules))) or 0.0, 2)

    # 3. Viva Grade across all 'viva' ContentModules for this experiment
    viva_modules = ContentModule.query.filter_by(
        experiment_id=experiment_id,
        module_type='viva',
    ).all()
    v_scores = []
    if viva_modules:
        viva_mod_ids = [m.id for m in viva_modules]
        v_progress = ContentProgress.query.filter(
            ContentProgress.student_id == student_id,
            ContentProgress.module_id.in_(viva_mod_ids),
            ContentProgress.completed == True,  # noqa: E712
        ).all()
        v_by_mod = {}
        for p in v_progress:
            val = _clamp_pct(p.score)
            if val is not None:
                v_by_mod[p.module_id] = val
        v_scores = list(v_by_mod.values())
    else:
        v_by_mod = {}

    if 'viva' not in overridden:
        if v_scores:
            v_weights = [_safe_weight((m.content_data or {}).get('weight')) for m in viva_modules]
            v_weight_total = sum(w for w in v_weights if w > 0)
            if v_weight_total > 0:
                weighted_sum = sum(v_by_mod.get(m.id, 0.0) * w for m, w in zip(viva_modules, v_weights) if w > 0)
                grade.viva_grade = round(_clamp_pct(weighted_sum / v_weight_total) or 0.0, 2)
            else:
                grade.viva_grade = round(_clamp_pct(sum(v_scores) / max(1, len(viva_modules))) or 0.0, 2)
        else:
            # Fallback to completed VivaSession only if any live viva was finished
            from app.models.grading import VivaSession
            vs = VivaSession.query.filter_by(
                student_id=student_id,
                experiment_id=experiment_id,
                status='completed',
            ).order_by(VivaSession.created_at.desc()).first()
            if vs and vs.total_score is not None:
                v_val = _clamp_pct(vs.total_score)
                if v_val is not None:
                    grade.viva_grade = round(v_val, 2)

    # 4. HintLog deduction (capped at 15.0%) — exclude fallback hints when AI was unavailable
    hint_count = HintLog.query.filter(
        HintLog.student_id == student_id,
        HintLog.experiment_id == experiment_id,
        db.or_(HintLog.is_fallback.is_(False), HintLog.is_fallback.is_(None)),
    ).count()
    hint_schedule = {0: 0.0, 1: 3.0, 2: 7.0, 3: 12.0}
    grade.hint_deduction = min(15.0, float(hint_schedule.get(hint_count, 15.0 if hint_count > 3 else 0.0)))

    # 4b. Per-component overrides. The instructor scores each rubric component
    # 0–100; components the rubric does not use (weight 0) are simply ignored by
    # calculate_final(). Anything not supplied falls back to the auto value.
    if component_scores:
        field_map = {
            'test_cases':   'auto_grade',
            'lab_report':   'manual_grade',
            'code_quality': 'code_quality_grade',
            'viva':         'viva_grade',
            'quiz':         'quiz_grade',
        }
        for key, attr in field_map.items():
            if key not in component_scores:
                continue
            value = component_scores[key]
            if value is None or value == '':
                continue
            if isinstance(value, (dict, list, bool)):
                raise TypeError(f'{key} must be a number between 0 and 100.')
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                raise TypeError(f'{key} must be a number between 0 and 100.')
            import math as _math
            if not _math.isfinite(numeric) or numeric < 0 or numeric > 100:
                raise TypeError(f'{key} must be a finite number between 0 and 100.')
            setattr(grade, attr, round(numeric, 2))
            overridden.add(key)
        grade.overridden_components = sorted(overridden)

    # 4c. "Graded" ticks. {component: bool}. Ticking a component includes its
    # weight in the mark; leaving it unticked removes that weight altogether, so
    # an unmarked component no longer drags the total down as a zero.
    if assessed is not None:
        if not isinstance(assessed, dict):
            raise TypeError('assessed must be an object of {component: true/false}.')
        merged = dict(grade.assessed_components or {})
        for key in ('test_cases', 'lab_report', 'code_quality', 'viva', 'quiz'):
            if key in assessed:
                merged[key] = bool(assessed[key])
        grade.assessed_components = merged

    # 5. Manual overrides (legacy manual_grade maps to lab_report; do not clobber explicit component_scores['lab_report'])
    has_explicit_lab_report = bool(
        component_scores
        and 'lab_report' in component_scores
        and component_scores.get('lab_report') not in (None, '')
    )
    if manual_grade is not None and not has_explicit_lab_report:
        import math as _math
        if isinstance(manual_grade, (dict, list, bool)):
            raise TypeError('manual_grade must be a finite number between 0 and 100.')
        try:
            mg_val = float(manual_grade)
        except (TypeError, ValueError):
            raise TypeError('manual_grade must be a finite number between 0 and 100.')
        if not _math.isfinite(mg_val) or mg_val < 0 or mg_val > 100:
            raise TypeError('manual_grade must be a finite number between 0 and 100.')
        grade.manual_grade = mg_val
        overridden.add('lab_report')
        grade.overridden_components = sorted(overridden)
    if manual_feedback is not None:
        grade.manual_feedback = manual_feedback
    if graded_by is not None:
        grade.graded_by = graded_by

    if not grade.graded_at or manual_grade is not None or manual_feedback is not None or component_scores or graded_by is not None:
        grade.graded_at = datetime.utcnow()

    # 6. Recalculate final score with full rubric.
    # If there is no evidence at all for this student (no code run, no quiz, no
    # viva, no manual grade) do NOT fabricate a 0 — that would record a real
    # failing mark for someone who simply never submitted. Leave them ungraded.
    has_evidence = any(v is not None for v in (
        grade.auto_grade, grade.manual_grade, grade.quiz_grade,
        grade.viva_grade, grade.code_quality_grade,
    ))
    if not has_evidence:
        if is_new_grade and manual_feedback is None and not assessed:
            # Nothing was earned and no feedback was provided: don't leave a blank Grade row behind.
            db.session.expunge(grade)
            return None
        grade.final_grade = None
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return grade

    grade.calculate_final(rubric, assessed=None)
    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return grade
