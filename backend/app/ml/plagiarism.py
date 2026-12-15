"""
Plagiarism Detection — Token-based TF-IDF similarity.
Runs as background job ~5 seconds after session ends (see app/jobs.py).
No ML training needed.

Two-stage approach:
  Stage 1: TF-IDF cosine similarity pre-filter on token-normalized code (with token-overlap fallback)
  Stage 2: SequenceMatcher verification ratio (seq_sim) on candidate pairs

False-positive protections:
  - Minimum non-boilerplate token guard (MIN_NON_BOILERPLATE_TOKENS = 28) prevents short canonical
    programs (e.g. `a + b`) from triggering 100% flags.
  - Optional starter-code subtraction strips shared template scaffolding before comparison.
  - Respects each institution's `operational_settings.plagiarism_threshold_pct` (fallback: app config).
"""
import re
from difflib import SequenceMatcher
from datetime import datetime

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    _HAS_SKLEARN = True
except ImportError:
    TfidfVectorizer = None
    cosine_similarity = None
    _HAS_SKLEARN = False


# ── Code Normalization ─────────────────────────────────────────────────────────

def _strip_comments(code: str) -> str:
    """Remove single-line and block comments"""
    code = re.sub(r'#.*$',      '', code, flags=re.MULTILINE)
    code = re.sub(r'//.*$',     '', code, flags=re.MULTILINE)
    code = re.sub(r'/\*.*?\*/', '', code, flags=re.DOTALL)
    return code


def _normalize_identifiers(code: str) -> str:
    """Replace all variable/function names with generic tokens.
    Keeps language keywords and structure intact.
    This prevents trivial renaming from defeating plagiarism detection.
    """
    # Python/C/Java/JS keywords to keep as-is
    KEYWORDS = {
        'if','else','elif','for','while','do','return','break','continue',
        'class','def','import','from','in','not','and','or','is','None',
        'True','False','void','int','float','double','char','String','bool',
        'public','private','static','final','new','this','super','extends',
        'try','except','catch','finally','throw','throws','raise',
        'print','len','range','append','input','output','main','self',
    }

    seen = {}
    counter = [0]

    def replace_token(match):
        word = match.group(0)
        if word in KEYWORDS:
            return word
        if word not in seen:
            seen[word] = f'VAR{counter[0]}'
            counter[0] += 1
        return seen[word]

    return re.sub(r'[A-Za-z_][A-Za-z0-9_]*', replace_token, code)


def normalize_code(code: str) -> str:
    """Full normalization pipeline"""
    code = _strip_comments(code)
    code = _normalize_identifiers(code)
    code = re.sub(r'\s+', ' ', code).strip()
    return code


MIN_NON_BOILERPLATE_TOKENS = 28


def _strip_starter_code(code: str, starter_code: str | None) -> str:
    """Remove lines that appear verbatim (trimmed) in the experiment's starter template."""
    if not code or not starter_code:
        return code
    starter_lines = {
        ln.strip() for ln in _strip_comments(starter_code).splitlines() if ln.strip()
    }
    if not starter_lines:
        return code
    kept = [
        ln for ln in code.splitlines()
        if ln.strip() not in starter_lines
    ]
    return '\n'.join(kept)


def _count_tokens(norm_code: str) -> int:
    """Count meaningful code tokens in normalized code."""
    if not norm_code:
        return 0
    return len(re.findall(r'[A-Za-z_][A-Za-z0-9_]*|\d+|==|!=|<=|>=|\S', norm_code))


def _resolve_threshold(institution_obj, fallback_threshold: float = 0.85) -> float:
    """Use institution operational_settings.plagiarism_threshold_pct when valid, else fallback."""
    try:
        ops = getattr(institution_obj, 'operational_settings', None) or {}
        if isinstance(ops, dict) and ops.get('plagiarism_threshold_pct') is not None:
            pct = float(ops['plagiarism_threshold_pct'])
            if 50.0 <= pct <= 99.0:
                return pct / 100.0
    except (TypeError, ValueError):
        pass
    try:
        fb = float(fallback_threshold)
        return max(0.50, min(0.99, fb))
    except (TypeError, ValueError):
        return 0.85


def _get_experiment_starter_code(experiment_id: str) -> str:
    """Best-effort extraction of starter code template from ContentModule rows."""
    try:
        from app.models.experiment import ContentModule
        mods = ContentModule.query.filter_by(experiment_id=experiment_id).all()
        chunks = []
        for m in mods:
            cd = m.content_data if isinstance(m.content_data, dict) else {}
            sc = cd.get('starter_code')
            if isinstance(sc, str) and sc.strip():
                chunks.append(sc)
            elif isinstance(sc, dict):
                chunks.extend(v for v in sc.values() if isinstance(v, str) and v.strip())
        return '\n'.join(chunks)
    except Exception:
        return ''


def _token_set(norm_code: str) -> set[str]:
    return set(re.findall(r'[A-Za-z_][A-Za-z0-9_]*|\d+|\S', norm_code))


def _token_overlap_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    union = len(tokens_a | tokens_b)
    return (len(tokens_a & tokens_b) / union) if union else 0.0


# ── Similarity Functions ───────────────────────────────────────────────────────

def compute_difflib_similarity(code_a: str, code_b: str) -> float:
    """Fast SequenceMatcher similarity — used as verification/fallback."""
    return SequenceMatcher(None, normalize_code(code_a), normalize_code(code_b)).ratio()


def compute_tfidf_similarity(codes: list[str], normalized: list[str] | None = None) -> list[list[float]]:
    """
    Compute pairwise TF-IDF cosine similarity for a batch of code strings.
    More accurate than difflib — detects structural similarity even after
    identifier renaming.

    Returns NxN matrix of similarity scores (0.0 to 1.0).
    """
    norm_codes = normalized if normalized is not None else [normalize_code(c) for c in codes]
    if _HAS_SKLEARN and TfidfVectorizer is not None and cosine_similarity is not None:
        vectorizer = TfidfVectorizer(
            analyzer='char_wb',   # character n-grams — language-agnostic
            ngram_range=(3, 5),   # 3–5 char n-grams capture code structure
            min_df=1,
            sublinear_tf=True,
        )
        try:
            tfidf_matrix = vectorizer.fit_transform(norm_codes)
            sim_matrix   = cosine_similarity(tfidf_matrix)
            return sim_matrix.tolist()
        except Exception:
            pass

    # Fallback when sklearn is unavailable or vectorization fails: token-set Jaccard overlap
    n = len(norm_codes)
    token_sets = [_token_set(nc) for nc in norm_codes]
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        matrix[i][i] = 1.0
        for j in range(i + 1, n):
            score = _token_overlap_similarity(token_sets[i], token_sets[j])
            matrix[i][j] = score
            matrix[j][i] = score
    return matrix


# ── Session-Level Check ────────────────────────────────────────────────────────

def check_session_plagiarism(session_id: str, experiment_id: str,
                              institution_id: str) -> list:
    """
    Compare all final submissions in a session.
    Two-stage: TF-IDF sparse cosine similarity (or token-set overlap fallback)
    pre-filter → SequenceMatcher verification on candidate pairs only.
    Returns list of flagged pairs above threshold.
    """
    from flask import current_app
    from app.extensions import db
    from app.models.submission import CodeAttempt
    from app.models.feedback import PlagiarismFlag

    threshold = current_app.config.get('PLAGIARISM_THRESHOLD', 0.80)

    from app.models.session import LabSession
    from app.models.experiment import Experiment
    from app.models.institution import Institution
    if not institution_id:
        return []
    sess = LabSession.query.filter_by(id=session_id, institution_id=institution_id).first()
    exp = Experiment.query.get(experiment_id) if not institution_id else Experiment.query.filter_by(id=experiment_id, institution_id=institution_id).first()
    if not sess or not exp:
        return []

    inst = Institution.query.get(institution_id)
    threshold = _resolve_threshold(inst, fallback_threshold=current_app.config.get('PLAGIARISM_THRESHOLD', 0.85))
    starter_code = _get_experiment_starter_code(experiment_id)

    submissions = CodeAttempt.query.filter_by(
        session_id=session_id,
        experiment_id=experiment_id,
        is_final_submission=True
    ).all()

    if len(submissions) < 2:
        return []

    raw_codes = [_get_primary_code(s.files) for s in submissions]
    codes = [_strip_starter_code(c, starter_code) if c else '' for c in raw_codes]
    sids  = [s.student_id for s in submissions]
    normalized = [normalize_code(c) if c else '' for c in codes]
    token_counts = [_count_tokens(nc) for nc in normalized]

    # Stage 1: TF-IDF cosine similarity pre-filter (or token-set overlap fallback)
    prefilter_threshold = max(0.2, threshold * 0.5)
    sim_matrix = compute_tfidf_similarity(codes, normalized=normalized)

    candidates = []
    for i in range(len(submissions)):
        if not normalized[i] or token_counts[i] < MIN_NON_BOILERPLATE_TOKENS:
            continue
        for j in range(i + 1, len(submissions)):
            if not normalized[j] or token_counts[j] < MIN_NON_BOILERPLATE_TOKENS:
                continue
            if sids[i] == sids[j]:
                continue
            pre_sim = sim_matrix[i][j]
            if pre_sim >= prefilter_threshold:
                candidates.append((i, j, pre_sim))

    if not candidates:
        return []

    # Bulk-prefetch existing PlagiarismFlag rows to avoid N+1 queries
    existing_rows = PlagiarismFlag.query.filter_by(
        session_id=session_id,
        experiment_id=experiment_id,
    ).all()
    existing_map = {
        (row.student_a_id, row.student_b_id): row for row in existing_rows
    }

    # Stage 2: Verify candidate pairs with SequenceMatcher before flagging
    flagged = []
    for i, j, tfidf_sim in candidates:
        if sids[i] == sids[j]:
            continue
        difflib_sim = SequenceMatcher(None, normalized[i], normalized[j]).ratio()
        if tfidf_sim >= threshold and difflib_sim >= max(0.5, threshold * 0.75):
            sa, sb = sorted([sids[i], sids[j]])
            existing = existing_map.get((sa, sb))
            if existing:
                existing.similarity_pct = round(tfidf_sim * 100, 1)
                existing.detected_at = datetime.utcnow()
            else:
                flag = PlagiarismFlag(
                    institution_id=institution_id,
                    experiment_id=experiment_id,
                    session_id=session_id,
                    student_a_id=sa,
                    student_b_id=sb,
                    similarity_pct=round(tfidf_sim * 100, 1),
                    detected_at=datetime.utcnow(),
                    status='pending'
                )
                db.session.add(flag)
                existing_map[(sa, sb)] = flag
            flagged.append({
                'student_a':      sids[i],
                'student_b':      sids[j],
                'similarity_pct': round(tfidf_sim * 100, 1),
                'difflib_pct':    round(difflib_sim * 100, 1),
                'method':         'tfidf_cosine+seq' if _HAS_SKLEARN else 'token_overlap+seq',
            })

    if flagged:
        db.session.commit()

    return flagged


MAX_CODE_CHARS = 100_000


def _get_primary_code(files: dict) -> str:
    """Extract primary file code from files JSON with type and size guards."""
    if not isinstance(files, dict) or not files:
        return ''
    raw = files['main'] if 'main' in files else next(iter(files.values()), '')
    if not isinstance(raw, str):
        return ''
    return raw[:MAX_CODE_CHARS]


# ── Standalone test (no DB needed) ────────────────────────────────────────────

def check_two_codes(code_a: str, code_b: str, starter_code: str | None = None,
                    threshold: float | None = None) -> dict:
    """
    Compare exactly two code strings.
    Applies optional starter-code subtraction and minimum non-boilerplate token guard.
    """
    eff_threshold = 0.85 if threshold is None else max(0.50, min(0.99, float(threshold)))
    clean_a = _strip_starter_code(code_a or '', starter_code)
    clean_b = _strip_starter_code(code_b or '', starter_code)
    norm_a = normalize_code(clean_a)
    norm_b = normalize_code(clean_b)
    tok_a = _count_tokens(norm_a)
    tok_b = _count_tokens(norm_b)

    difflib_sim = SequenceMatcher(None, norm_a, norm_b).ratio() if (norm_a and norm_b) else 0.0
    tfidf_sim = compute_tfidf_similarity([clean_a, clean_b], normalized=[norm_a, norm_b])[0][1] if (norm_a and norm_b) else 0.0

    if min(tok_a, tok_b) < MIN_NON_BOILERPLATE_TOKENS:
        verdict = 'CLEAN'
        reason = 'below_min_length'
    elif tfidf_sim >= eff_threshold and difflib_sim >= max(0.5, eff_threshold * 0.75):
        verdict = 'FLAGGED'
        reason = 'similarity_above_threshold'
    elif tfidf_sim >= max(0.60, eff_threshold - 0.20):
        verdict = 'SUSPICIOUS'
        reason = 'moderate_similarity'
    else:
        verdict = 'CLEAN'
        reason = 'below_threshold'

    return {
        'difflib_similarity': round(difflib_sim * 100, 1),
        'tfidf_similarity':   round(tfidf_sim * 100, 1),
        'verdict':            verdict,
        'reason':             reason,
        'token_count_a':      tok_a,
        'token_count_b':      tok_b,
        'min_tokens_required': MIN_NON_BOILERPLATE_TOKENS,
        'threshold_pct':      round(eff_threshold * 100, 1),
    }
