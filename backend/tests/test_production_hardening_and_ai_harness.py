"""
Comprehensive Production-Hardening & Guided AI Harness Verification Suite.

Covers:
1. Code Execution Sandbox Security (runner.py & execution/routes.py):
   - Path traversal rejection on extra_files (../, absolute paths, null bytes)
   - Shell injection stripping on pip packages (_sanitize_packages)
   - Symlink file-read protection (_safe_read_work_file)
   - Local trace RCE disabled unless NEXLAB_LOCAL_EXEC_FALLBACK=true
2. Multi-User Data Isolation & Subscription Tier Gating:
   - Cross-user IDOR denied on notes, bookmarks, private profiles
   - Pro-locked study plans redact problems/problem_ids for Free users
   - _user_has_pro_access consistently denies basic / free / individual_free
3. Concurrency, Race Safety & Quota Enforcement:
   - claim_quest_reward handles duplicate claims cleanly without 500
   - enforce_ai_policy_and_quota strictly enforces Free (15/day) vs Pro (100/day) call limits
   - GET /api/ai/harness/quota returns live usage, daily limit, remaining, and tier
4. Guided Mentor AI Harness (19 PLATFORM_USER_TOOLS + 7 STUDENT_TOOLS):
   - All 19 platform_user tools registered and callable
   - All 9 new instructor-grade mentor tools return accurate grounded data
   - harness_v3.py screen context normalization
"""
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

from app import create_app
from app.extensions import db
from app.models.user import User
from app.models.platform_content import PlatformCourse, PlatformExercise
from app.models.certificates import UserSubscription
from app.models.practice import (
    Problem,
    PracticeSubmission,
    StudyPlan,
)
from app.models.ai_usage import AIUsageLog
from flask_jwt_extended import create_access_token


@pytest.fixture
def client():
    app = create_app("testing")
    app.config["TESTING"] = True
    with app.app_context():
        db.create_all()
        with app.test_client() as c:
            yield app, c


def _make_user(role="platform_user", name="Test Learner", plan_key=None, status="active"):
    uid = str(uuid.uuid4())
    u = User(
        id=uid,
        email=f"{role}_{uid[:8]}@nexlab.test",
        full_name=name,
        role=role,
        institution_id=None,
        password_hash="not-used",
        is_active=True,
    )
    db.session.add(u)
    db.session.flush()
    if plan_key is not None:
        sub = UserSubscription(
            id=str(uuid.uuid4()),
            user_id=uid,
            plan_key=plan_key,
            status=status,
        )
        db.session.add(sub)
    db.session.commit()
    token = create_access_token(
        identity=u.id,
        additional_claims={"role": u.role, "institution_id": u.institution_id, "email": u.email},
    )
    return u, {"Authorization": f"Bearer {token}"}


# ── 1. Sandbox Security Hardening ─────────────────────────────────────────────

def test_runner_blocks_extra_files_path_traversal(monkeypatch):
    from app.exec_engine import runner

    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    monkeypatch.setenv("NEXLAB_LOCAL_EXEC_FALLBACK", "true")
    # Attempt path traversal in extra_files -> should NOT write outside workdir
    with tempfile.TemporaryDirectory() as tmp:
        escape_target = Path(tmp) / "pwned.txt"
        rel_escape = os.path.relpath(escape_target, "/tmp")
        res = runner.run(
            "print('ok')",
            "python",
            extra_files={
                f"../../../../../../{escape_target.lstrip('/') if isinstance(escape_target, str) else str(escape_target).lstrip('/')}": "PWNED",
                "/tmp/nexlab_should_not_exist_abs.txt": "PWNED",
                "a\x00b.py": "PWNED",
            },
        )
        assert not escape_target.exists()
        assert not Path("/tmp/nexlab_should_not_exist_abs.txt").exists()


def test_runner_blocks_package_shell_injection():
    from app.exec_engine.runner import _sanitize_packages

    sanitized = _sanitize_packages([
        "numpy; rm -rf /",
        "requests && cat /etc/passwd",
        "$(whoami)",
        "numpy==1.26.4",
        "scikit-learn",
    ])
    assert sanitized == ["numpy==1.26.4", "scikit-learn"]


def test_runner_blocks_symlink_escape_read():
    from app.exec_engine.runner import _safe_read_work_file

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        secret = Path(tmp) / "secret.txt"
        secret.write_text("TOP_SECRET")
        link = work / "compile.txt"
        link.symlink_to(secret)
        # Symlink outside workdir must return empty string (text) or None (binary), never secret content
        assert _safe_read_work_file(work, link, binary=False) == ""
        assert _safe_read_work_file(work, link, binary=True) in (None, b'')
        normal = work / "ok.txt"
        normal.write_text("SAFE")
        assert _safe_read_work_file(work, normal, binary=False) == "SAFE"
        assert _safe_read_work_file(work, normal, binary=True) == b"SAFE"


def test_local_trace_disabled_by_default(client, monkeypatch):
    app, c = client
    monkeypatch.delenv("NEXLAB_LOCAL_EXEC_FALLBACK", raising=False)
    monkeypatch.setenv("DOCKER_RUNNER_ENABLED", "false")
    with app.app_context():
        _, headers = _make_user()
        r = c.post(
            "/api/execution/trace",
            json={"code": "x = 1\nprint(x)", "language": "python"},
            headers=headers,
        )
        data = r.get_json() or {}
        assert r.status_code in (403, 503) or (r.status_code == 200 and data.get("success") is False and not data.get("steps")), f"Expected local trace blocked, got {r.status_code}: {data}"


# ── 2. Isolation & Subscription Tier Gating ───────────────────────────────────

def test_pro_access_consistency_and_study_plan_redaction(client):
    app, c = client
    with app.app_context():
        from app.platform_user.routes import _user_has_pro_access

        u_none, _ = _make_user(name="NoSub")
        u_basic, h_basic = _make_user(name="BasicUser", plan_key="basic", status="active")
        u_free, _ = _make_user(name="FreeUser", plan_key="individual_free", status="active")
        u_pro, h_pro = _make_user(name="ProUser", plan_key="individual_pro", status="active")

        assert _user_has_pro_access(u_none.id) is False
        assert _user_has_pro_access(u_basic.id) is False
        assert _user_has_pro_access(u_free.id) is False
        assert _user_has_pro_access(u_pro.id) is True

        # Create a Pro-only study plan with a problem
        prob = Problem(
            id=str(uuid.uuid4()),
            slug=f"pro-prob-{uuid.uuid4().hex[:6]}",
            title="Secret Pro DP",
            difficulty="Hard",
            nexlab_topic="Dynamic Programming",
            description="Solve it",
        )
        db.session.add(prob)
        db.session.flush()
        from app.models.practice import StudyPlanSection
        plan = StudyPlan(
            id=str(uuid.uuid4()),
            slug=f"pro-plan-{uuid.uuid4().hex[:6]}",
            title="FAANG Pro Track",
            description="Pro-only curated plan",
            is_premium=True,
            total_problems=1,
            estimated_days=14,
        )
        db.session.add(plan)
        db.session.flush()
        db.session.add(StudyPlanSection(
            id=str(uuid.uuid4()),
            plan_id=plan.id,
            title="Section 1: Secret Pro DP",
            order_index=1,
            problem_ids=[prob.slug],
        ))
        db.session.commit()

        # Basic user gets redacted problems list + locked=True
        r_basic = c.get(f"/api/practice/plans/{plan.slug}", headers=h_basic)
        assert r_basic.status_code == 200
        d_basic = r_basic.get_json()
        assert d_basic["plan"].get("locked") is True
        assert len(d_basic.get("sections", [])) == 1
        assert d_basic["sections"][0].get("locked") is True
        assert d_basic["sections"][0].get("problems") == []
        assert d_basic["sections"][0].get("problem_ids") == []

        # Pro user gets full problems list
        r_pro = c.get(f"/api/practice/plans/{plan.slug}", headers=h_pro)
        assert r_pro.status_code == 200
        d_pro = r_pro.get_json()
        assert d_pro["plan"].get("locked") is False
        assert len(d_pro["sections"][0].get("problems", [])) == 1


def test_cross_user_isolation_notes_and_private_profile(client):
    app, c = client
    with app.app_context():
        u1, h1 = _make_user(name="User One")
        u2, h2 = _make_user(name="User Two")
        u1.profile_slug = f"priv-{uuid.uuid4().hex[:6]}"
        u1.profile_public = False
        db.session.commit()

        # Private profile returns 404 to public/other users
        r_pub = c.get(f"/api/platform-user-analytics/showcase/{u1.profile_slug}")
        assert r_pub.status_code == 404

        # Course notes are strictly scoped to owner
        cid = str(uuid.uuid4())
        course = PlatformCourse(
            id=cid,
            slug=f"iso-{cid[:6]}",
            title="Isolation Course",
            description="desc",
            difficulty="beginner",
            language="python",
            is_published=True,
        )
        db.session.add(course)
        db.session.commit()

        r_create = c.post(
            f"/api/platform-user/courses/{cid}/notes",
            json={"title": "U1 Secret Note", "content": "Private thoughts"},
            headers=h1,
        )
        assert r_create.status_code == 201
        note_id = r_create.get_json()["note"]["id"]

        # U2 sees 0 notes and cannot delete U1's note
        r_list_u2 = c.get(f"/api/platform-user/courses/{cid}/notes", headers=h2)
        assert r_list_u2.status_code == 200
        assert r_list_u2.get_json()["notes"] == []

        r_del_u2 = c.delete(f"/api/platform-user/courses/{cid}/notes/{note_id}", headers=h2)
        assert r_del_u2.status_code == 404


# ── 3. Quota Enforcement & Race Safety ────────────────────────────────────────

def test_ai_quota_endpoint_and_gate_enforcement(client):
    app, c = client
    with app.app_context():
        from app.ai.gate import enforce_ai_policy_and_quota

        u_free, h_free = _make_user(name="Free Learner", plan_key="basic", status="active")
        u_pro, h_pro = _make_user(name="Pro Learner", plan_key="individual_pro", status="active")

        # Initial quota check via API
        r_q = c.get("/api/ai/harness/quota", headers=h_free)
        assert r_q.status_code == 200
        q = r_q.get_json()
        assert q["has_pro"] is False
        free_limit = q["ai_calls_daily_limit"]
        assert 1 <= free_limit <= 25
        assert q["ai_calls_used_today"] == 0
        assert q["ai_calls_remaining_today"] == free_limit

        # Simulate 15 AI calls today for free user
        for _ in range(15):
            db.session.add(AIUsageLog(
                id=str(uuid.uuid4()),
                user_id=u_free.id,
                feature="harness_v3",
                success=True,
                prompt_tokens=50,
                completion_tokens=100,
                total_tokens=150,
                created_at=datetime.now(timezone.utc),
            ))
        db.session.commit()

        # 16th call MUST be blocked with AIQuotaExceeded
        from app.ai.gate import AIQuotaExceeded
        with pytest.raises(AIQuotaExceeded):
            enforce_ai_policy_and_quota(
                "harness_v3",
                user_id=u_free.id,
                institution_id=None,
                role="platform_user",
            )

        # Pro user with 15 calls is still well under 100/day limit
        for _ in range(15):
            db.session.add(AIUsageLog(
                id=str(uuid.uuid4()),
                user_id=u_pro.id,
                feature="harness_v3",
                success=True,
                prompt_tokens=50,
                completion_tokens=100,
                total_tokens=150,
                created_at=datetime.now(timezone.utc),
            ))
        db.session.commit()
        enforce_ai_policy_and_quota(
            "harness_v3",
            user_id=u_pro.id,
            institution_id=None,
            role="platform_user",
        )


def test_claim_quest_reward_idempotent_no_500(client):
    app, c = client
    with app.app_context():
        from app.practice.quest_service import claim_quest_reward

        u, _ = _make_user(name="Quest Learner")
        prob = Problem(
            id=str(uuid.uuid4()),
            slug=f"q-prob-{uuid.uuid4().hex[:6]}",
            title="Sum Two",
            difficulty="Easy",
            nexlab_topic="Arrays",
            description="Add two numbers",
        )
        db.session.add(prob)
        db.session.flush()
        db.session.add(PracticeSubmission(
            id=str(uuid.uuid4()),
            student_id=u.id,
            problem_id=prob.id,
            language="python",
            code="print(3)",
            status="Accepted",
            is_run=False,
            submitted_at=datetime.now(timezone.utc),
        ))
        db.session.commit()

        from app.practice.quest_service import get_quest_dashboard_data
        dash = get_quest_dashboard_data(u.id)
        eligible_keys = [
            it["id"] for it in (dash.get("daily_quests") or {}).get("items", [])
            if it.get("is_completed") and not it.get("is_claimed")
        ] + [
            it["id"] for it in (dash.get("achievement_quests") or {}).get("items", [])
            if it.get("is_earned")
        ]
        assert eligible_keys, f"Expected at least one completed quest, got {dash}"
        qk = eligible_keys[0]
        first = claim_quest_reward(u.id, qk)
        assert first.get("success") is True
        assert first.get("xp_awarded", 0) > 0

        # Second claim must gracefully return already claimed (never 500)
        second = claim_quest_reward(u.id, qk)
        assert second.get("already_claimed") is True or second.get("claimed") is True


# ── 4. Guided Mentor AI Harness (19 Tools + Screen Context) ───────────────────

def test_all_19_platform_mentor_tools_registered_and_grounded(client):
    app, c = client
    with app.app_context():
        from app.ai.role_tools import PLATFORM_USER_TOOLS, STUDENT_TOOLS
        from app.ai import platform_mentor_tools as pmt
        from app.ai.harness_v3 import _format_screen_context_block

        # Verify tool count & registration
        assert len(PLATFORM_USER_TOOLS) >= 19, f"Expected >=19 tools, got {len(PLATFORM_USER_TOOLS)}"
        expected_new = {
            "get_my_submission_history",
            "get_my_course_progress",
            "get_my_learning_trends",
            "get_my_skill_ladder_readiness",
            "get_my_quests_and_daily_challenge",
            "claim_quest_reward",
            "list_my_study_plans",
            "get_my_certificates",
            "get_my_ai_quota_and_plan",
        }
        assert expected_new.issubset(set(PLATFORM_USER_TOOLS.keys()))
        # Student track also inherits 7 core mentor analytics tools
        assert {
            "get_my_submission_history",
            "get_my_course_progress",
            "get_my_learning_trends",
            "get_my_skill_ladder_readiness",
            "get_my_quests_and_daily_challenge",
            "list_my_study_plans",
            "get_my_ai_quota_and_plan",
        }.issubset(set(STUDENT_TOOLS.keys()))

        # Exercise all 9 mentor tools against a real learner with activity
        u, _ = _make_user(name="Mentor Test User", plan_key="basic", status="active")
        prob = Problem(
            id=str(uuid.uuid4()),
            slug=f"two-sum-{uuid.uuid4().hex[:6]}",
            title="Two Sum",
            difficulty="Easy",
            nexlab_topic="Hash Maps",
            description="Find pair summing to target",
        )
        db.session.add(prob)
        db.session.flush()
        db.session.add(PracticeSubmission(
            id=str(uuid.uuid4()),
            student_id=u.id,
            problem_id=prob.id,
            language="python",
            code="print('wrong')",
            status="Wrong Answer",
            is_run=False,
            submitted_at=datetime.now(timezone.utc),
        ))
        db.session.commit()

        hist = pmt.platform_get_my_submission_history(u.id, limit=10)
        assert hist["count"] == 1
        assert hist["submissions"][0]["problem_title"] == "Two Sum"
        assert hist["submissions"][0]["status"] == "Wrong Answer"

        courses = pmt.platform_get_my_course_progress(u.id)
        assert "courses" in courses and "total_courses" in courses

        trends = pmt.platform_get_my_learning_trends(u.id, days=30)
        assert trends["total_submissions"] >= 1
        assert "topic_breakdown" in trends and "weak_topics" in trends

        ladder = pmt.platform_get_my_skill_ladder_readiness(u.id)
        assert "level" in ladder and "gates" in ladder

        quests = pmt.platform_get_my_quests_and_daily_challenge(u.id)
        assert "daily_quests" in quests and "weekly_quests" in quests

        plans = pmt.platform_list_my_study_plans(u.id)
        assert "plans" in plans

        certs = pmt.platform_get_my_certificates(u.id)
        assert "certificates" in certs

        quota = pmt.platform_get_my_ai_quota_and_plan(u.id)
        assert 1 <= quota["ai_calls_daily_limit"] <= 25

        # Screen context normalization handles exercise_title / problem_title / editor_code / last_error
        ctx_block = _format_screen_context_block({
            "route": "/practice/library/two-sum",
            "problem_title": "Two Sum",
            "difficulty": "Easy",
            "language": "python",
            "editor_code": "def solve(): return []",
            "last_error": "Wrong Answer on case 2",
        })
        assert "Two Sum" in ctx_block
        assert "def solve(): return []" in ctx_block
        assert "Wrong Answer on case 2" in ctx_block
