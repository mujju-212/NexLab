"""Phase 5 Track 5C verification: Practice Bank de-branding & provenance cleanup."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
PROBLEMS_JSON = BACKEND / "database" / "problems_nexlab.json"

TARGET_CODE_FILES = [
    BACKEND / "app" / "models" / "practice.py",
    BACKEND / "scripts" / "seed_problems.py",
    BACKEND / "seed_test_cases.py",
    FRONTEND / "components" / "practice" / "ProblemSolverPage.tsx",
]


def test_problems_json_valid_count_and_unique_slugs():
    data = json.loads(PROBLEMS_JSON.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    assert len(data) == 2776
    slugs = [p["slug"] for p in data]
    assert len(set(slugs)) == 2776


def test_problems_json_source_is_community():
    data = json.loads(PROBLEMS_JSON.read_text(encoding="utf-8"))
    non_community = [p["slug"] for p in data if p.get("source") != "community"]
    assert non_community == [], f"Unexpected source values on: {non_community[:10]}"


def test_zero_leetcode_and_asset_urls_in_problems_json():
    raw = PROBLEMS_JSON.read_text(encoding="utf-8")
    assert "assets.leetcode.com" not in raw.lower()
    assert "leetcode" not in raw.lower()


def test_zero_leetcode_in_target_code_files():
    for path in TARGET_CODE_FILES:
        content = path.read_text(encoding="utf-8")
        assert "leetcode" not in content.lower(), f"Found 'leetcode' in {path}"


def test_practice_problem_source_default_is_community():
    import sys

    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))

    from app.models.practice import Problem as PracticeProblem

    assert PracticeProblem.source.default.arg == "community"
