"""
Code Quality Metrics using radon library.
Calculates: Lines of Code (LOC), Cyclomatic Complexity, Maintainability Index.
Runs on final submission before grading.
"""

COMPLEXITY_WARN_THRESHOLD = 10   # default — overridden by Flask config if available


MAX_CODE_CHARS = 100_000


def analyze_code_quality(code: str, language: str) -> dict:
    """
    Analyze code quality for Python code.
    For C/C++/Java — returns basic LOC metrics only (radon is Python-only).
    """
    result = {
        'loc': 0,
        'lloc': 0,                  # logical lines of code
        'sloc': 0,                  # source lines (non-blank, non-comment)
        'cyclomatic_complexity': None,
        'maintainability_index': None,
        'quality_grade': 'N/A',
        'complexity_warning': False,
        'complexity_detail': []
    }

    if not isinstance(code, str) or not code:
        return result

    if len(code) > MAX_CODE_CHARS:
        code = code[:MAX_CODE_CHARS]

    if language == 'python':
        result = _analyze_python(code)
    else:
        result = _analyze_generic(code)

    return result


def _analyze_python(code: str) -> dict:
    """Full radon analysis for Python code"""
    try:
        from radon.metrics import mi_visit, mi_rank
        from radon.complexity import cc_visit, cc_rank, average_complexity
        from radon.raw import analyze

        # Raw metrics
        raw  = analyze(code)
        loc  = raw.loc
        lloc = raw.lloc
        sloc = raw.sloc

        # Cyclomatic complexity per function/class
        cc_results = cc_visit(code)
        avg_cc     = average_complexity(cc_results) if cc_results else 0.0

        # Maintainability index (0-100, higher = better)
        mi       = mi_visit(code, multi=True)
        mi_grade = mi_rank(mi)

        # Threshold — read from Flask config if available, else use module default
        warn_threshold = COMPLEXITY_WARN_THRESHOLD
        try:
            from flask import current_app
            warn_threshold = current_app.config.get(
                'COMPLEXITY_WARN_THRESHOLD', COMPLEXITY_WARN_THRESHOLD
            )
        except RuntimeError:
            pass  # running outside Flask context

        complex_detail = [
            {'name': b.name, 'complexity': b.complexity, 'grade': cc_rank(b.complexity)}
            for b in cc_results
        ]

        return {
            'loc':                    loc,
            'lloc':                   lloc,
            'sloc':                   sloc,
            'cyclomatic_complexity':  round(avg_cc, 2),
            'maintainability_index':  round(mi, 2),
            'quality_grade':          mi_grade,
            'complexity_warning':     avg_cc > warn_threshold,
            'complexity_detail':      complex_detail,
        }

    except Exception as e:
        print(f"[CodeQuality] Analysis failed: {e}")
        return _analyze_generic(code)



def _analyze_generic(code: str) -> dict:
    """Fair language-agnostic structural quality analysis for non-Python languages."""
    import re
    lines = code.split('\n')
    loc   = len(lines)
    non_empty = [l for l in lines if l.strip()]
    comment_lines = [l for l in non_empty if l.strip().startswith(('//', '#', '/*', '*', '*/'))]
    code_lines = [l for l in non_empty if not l.strip().startswith(('//', '#', '/*', '*', '*/'))]
    sloc  = len(code_lines)

    # Approximate cyclomatic complexity from common control-flow constructs
    branch_pattern = re.compile(r'\b(if|else\s+if|elif|for|while|case|catch|switch)\b|&&|\|\|')
    branches = sum(len(branch_pattern.findall(l)) for l in code_lines)
    avg_cc = round(1.0 + (branches / max(1, sloc / 15.0)), 2)

    # Maintainability score (0-100) using line clarity, comment ratio, and complexity
    avg_line_len = (sum(len(l) for l in code_lines) / len(code_lines)) if code_lines else 0.0
    len_penalty = max(0.0, (avg_line_len - 80.0) * 0.25)
    cc_penalty = max(0.0, (avg_cc - 5.0) * 3.0)
    comment_bonus = min(10.0, (len(comment_lines) / max(1, len(non_empty))) * 40.0)
    mi = max(0.0, min(100.0, 85.0 + comment_bonus - len_penalty - cc_penalty))

    if mi >= 80:
        grade = 'A'
    elif mi >= 65:
        grade = 'B'
    elif mi >= 50:
        grade = 'C'
    elif mi >= 35:
        grade = 'D'
    elif mi >= 20:
        grade = 'E'
    else:
        grade = 'F'

    warn_threshold = COMPLEXITY_WARN_THRESHOLD
    try:
        from flask import current_app
        warn_threshold = current_app.config.get(
            'COMPLEXITY_WARN_THRESHOLD', COMPLEXITY_WARN_THRESHOLD
        )
    except RuntimeError:
        pass

    return {
        'loc': loc,
        'lloc': sloc,
        'sloc': sloc,
        'cyclomatic_complexity': avg_cc,
        'maintainability_index': round(mi, 2),
        'quality_grade': grade,
        'complexity_warning': avg_cc > warn_threshold,
        'complexity_detail': [],
    }


def quality_to_score(metrics: dict, max_score: float = 10.0) -> float:
    """
    Convert quality metrics to a numerical score (0–max_score).
    Used for the code quality component of final grade.
    """
    grade_map = {'A': 1.0, 'B': 0.85, 'C': 0.70, 'D': 0.55, 'E': 0.40, 'F': 0.25, 'N/A': 0.70}
    grade = metrics.get('quality_grade', 'N/A')
    multiplier = grade_map.get(grade, 0.70)

    # Penalty for very high complexity
    if metrics.get('complexity_warning', False):
        multiplier = max(0.25, multiplier - 0.15)

    return round(multiplier * max_score, 2)
