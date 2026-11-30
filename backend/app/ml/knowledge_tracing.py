"""
ML Model 2: Knowledge Tracing — Concept Mastery Update
Formula-based (DPKT paper difficulty-aware weighting).
No training needed. Runs after each experiment submission.
"""
from datetime import datetime
from app.extensions import db
from app.models.knowledge import ConceptMastery


# Difficulty weights from DPKT paper
DIFFICULTY_WEIGHTS = {1: 0.6, 2: 0.8, 3: 1.0, 4: 1.2}

# Hint deduction lookup
HINT_DEDUCTIONS = {0: 0.0, 1: 0.03, 2: 0.07, 3: 0.12}


def update_concept_mastery(student_id: str, institution_id: str,
                           concept_tags: list, result: dict) -> dict:
    """
    Update mastery for all concepts tagged on a submitted experiment.

    result dict expected:
        passed (bool)         — did student pass all required test cases
        score_pct (float)     — 0.0–1.0 final score percentage
        attempt_count (int)   — number of attempts before passing
        hints_used (int)      — number of hints used (0–3+)
        difficulty (int)      — experiment difficulty level (1–4)
    """
    import math
    passed = bool(result.get('passed', False))
    raw_score_pct = result.get('score_pct', 0.0)
    raw_attempts = result.get('attempt_count', 1)
    raw_hints = result.get('hints_used', 0)
    raw_difficulty = result.get('difficulty', 1)

    if any(isinstance(v, bool) for v in (raw_score_pct, raw_attempts, raw_hints, raw_difficulty)):
        raise ValueError('score_pct, attempt_count, hints_used, and difficulty must be numeric.')

    score_pct = float(raw_score_pct)
    if not math.isfinite(score_pct) or score_pct < 0.0 or score_pct > 1.0:
        raise ValueError('score_pct must be a finite number between 0.0 and 1.0.')

    attempts = int(raw_attempts)
    if attempts < 1:
        raise ValueError('attempt_count must be >= 1.')

    hints_val = int(raw_hints)
    if hints_val < 0:
        raise ValueError('hints_used must be >= 0.')
    hints = min(hints_val, 3)

    difficulty = int(raw_difficulty)
    if difficulty < 1 or difficulty > 4:
        raise ValueError('difficulty must be between 1 and 4.')

    diff_weight   = DIFFICULTY_WEIGHTS.get(difficulty, 1.0)
    attempt_factor = max(0.5, 1 - (attempts - 1) * 0.1)
    hint_factor   = max(0.6, 1 - hints * 0.1)

    updates = {}
    for concept in (concept_tags or []):
        # Fetch or create mastery record
        mastery = ConceptMastery.query.filter_by(
            student_id=student_id, concept=concept
        ).first()

        if not mastery:
            mastery = ConceptMastery(
                student_id=student_id,
                institution_id=institution_id,
                concept=concept,
                mastery_score=0.0,
                experiment_count=0
            )
            db.session.add(mastery)

        current = mastery.mastery_score

        # Realistic baseline anchor + performance-scaled EMA
        target_perf = 100.0 * score_pct * attempt_factor * hint_factor * min(1.15, 0.75 + 0.1 * difficulty)
        target_perf = max(0.0, min(100.0, target_perf))

        if mastery.experiment_count == 0:
            new_score = target_perf * 0.85 if passed else max(10.0, target_perf * 0.35)
        else:
            alpha = 0.45 if passed else 0.25
            new_score = (1 - alpha) * current + alpha * target_perf

        new_score = max(0.0, min(100.0, new_score))

        mastery.mastery_score   = round(new_score, 2)
        mastery.experiment_count += 1
        mastery.last_updated    = datetime.utcnow()

        updates[concept] = round(new_score, 2)

    db.session.commit()
    return updates


def get_mastery_map(student_id: str) -> dict:
    """Return all concept mastery scores for a student"""
    records = ConceptMastery.query.filter_by(student_id=student_id).all()
    return {r.concept: r.mastery_score for r in records}


def get_weak_concepts(student_id: str, threshold: float = 50.0) -> list:
    """Return concepts below mastery threshold — used for adaptive content suggestions"""
    records = ConceptMastery.query.filter_by(student_id=student_id).filter(
        ConceptMastery.mastery_score < threshold
    ).all()
    return [{'concept': r.concept, 'mastery': r.mastery_score} for r in records]
