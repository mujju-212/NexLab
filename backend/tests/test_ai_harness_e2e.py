"""Comprehensive E2E regression tests for the NexLab Multi-Role AI Agent Harness."""
import os
import io
import json
import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")
os.environ.setdefault("RATELIMIT_ENABLED", "false")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-ai-harness-e2e-suite")

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.ai_provider import HarnessRun
from app.models.admin_copilot import AdminChatSession, AdminChatMessage
from app.ai.role_tools import get_tools_for_role
from app.ai.tool_schemas import requires_confirmation
from app.ai.csv_repair_service import inspect_and_repair_spreadsheet, commit_cleaned_user_import
from app.ai.harness import enforce_socratic_guardrail


@pytest.fixture()
def app_ctx():
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["RATELIMIT_ENABLED"] = "false"
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_all_five_roles_have_complete_tool_registries(app_ctx):
    pa = get_tools_for_role("platform_admin")
    ia = get_tools_for_role("institution_admin")
    inst = get_tools_for_role("instructor")
    st = get_tools_for_role("student")
    pu = get_tools_for_role("platform_user")

    assert "platform_admin_manage_incidents" in pa
    assert "platform_admin_manage_support_desk" in pa
    assert "platform_admin_billing_and_subscriptions" in pa
    assert "platform_admin_manage_docker_envs" in pa
    assert "platform_admin_manage_courses_and_problems" in pa
    assert "platform_admin_targeted_announcement" in pa
    assert "platform_admin_safe_tenant_lifecycle" in pa
    assert "platform_admin_deep_growth_analytics" in pa

    assert "institution_inspect_and_repair_spreadsheet" in ia
    assert "institution_bulk_import_users_confirmed" in ia
    assert "institution_deep_analytics" in ia
    assert "institution_manage_docker_env_requests" in ia
    assert "institution_manage_help_tickets" in ia

    assert "instructor_manage_rubrics" in inst
    assert "instructor_deep_analytics" in inst
    assert "instructor_generate_gradebook_report" in inst
    assert "instructor_review_student_submission" in inst

    for role_tools in (st, pu):
        assert "companion_analyze_learning_behavior" in role_tools
        assert "companion_interactive_tease_and_challenge" in role_tools
        assert "companion_generate_dynamic_study_sheet" in role_tools
        assert "companion_explain_practice_or_lab_error" in role_tools
        assert "companion_get_certificates_and_achievements" in role_tools
        assert "platform_get_my_practice_stats" in role_tools

    assert "platform_get_socratic_hint" in pu
    assert "companion_creator_workspace_summary" in pu

    # RBAC isolation: student/platform_user must never see admin tools
    assert "platform_admin_safe_tenant_lifecycle" not in st
    assert "institution_bulk_import_users_confirmed" not in pu
    assert "instructor_manage_rubrics" not in st


def test_confirmation_gates_block_high_impact_and_allow_reads():
    assert requires_confirmation("institution_bulk_import_users_confirmed", {}) is True
    assert requires_confirmation("platform_admin_safe_tenant_lifecycle", {"action": "suspend"}) is True
    assert requires_confirmation("platform_admin_targeted_announcement", {}) is True
    assert requires_confirmation("manage_academic_entity_crud", {"action": "delete"}) is True
    assert requires_confirmation("manage_academic_entity_crud", {"action": "list"}) is False
    assert requires_confirmation("control_live_session", {"action": "end"}) is True
    assert requires_confirmation("control_live_session", {"action": "status"}) is False
    assert requires_confirmation("platform_admin_billing_and_subscriptions", {"action": "approve_upgrade"}) is True
    assert requires_confirmation("platform_admin_billing_and_subscriptions", {"action": "overview"}) is False


def test_messy_csv_repair_and_quota_checked_bulk_import(app_ctx):
    inst = Institution(name="Apex Tech", code="APEXTECH", plan="pro", is_active=True)
    db.session.add(inst)
    db.session.flush()
    admin_u = User(
        institution_id=inst.id,
        email="admin@apextech.edu",
        full_name="Apex Admin",
        role="institution_admin",
        password_hash="hashed",
        is_active=True,
    )
    db.session.add(admin_u)
    db.session.commit()

    # Messy semicolon-delimited UTF-16 CSV with typos, duplicates, weird headers, and invalid row
    messy_csv = (
        "Student Name;E-mail;Roll No;Dept;Section;Type\n"
        "  Aarav   Verma ; AARAV @ gamil.com ; CS001 ; CSE ; A ; stud \n"
        "Priya Nair;priya.nair@apextech.edu,;CS002;CSE;A;learner\n"
        "Aarav Duplicate;aarav@gmail.com;CS001;CSE;A;student\n"
        ";bad-row-no-name-or-email;;;;\n"
        "Dr. Meera Rao;meera@apextech.edu;;CSE;;prof\n"
    ).encode("utf-16")

    inspected = inspect_and_repair_spreadsheet(messy_csv, "messy_roster.csv", inst.id, default_role="student")
    assert inspected["status"] in ("ok", "ready")
    assert inspected["valid_rows_count"] == 3
    assert inspected["duplicate_rows_count"] == 1
    assert inspected["invalid_rows_count"] == 1
    assert inspected["repaired_rows_count"] >= 2
    assert any(r["email"] == "aarav@gmail.com" for r in inspected["cleaned_rows"])
    assert any(r["role"] == "instructor" and r["email"] == "meera@apextech.edu" for r in inspected["cleaned_rows"])

    res = commit_cleaned_user_import(inst.id, admin_u.id, inspected["cleaned_rows"], default_role="student")
    assert res["created_count"] == 3
    assert User.query.filter_by(email="aarav@gmail.com", institution_id=inst.id).first() is not None
    assert User.query.filter_by(email="meera@apextech.edu", role="instructor").first() is not None


def test_socratic_guardrail_mode_aware():
    go_solution = "Here is the code:\n```go\npackage main\nfunc main() {\n  println(42)\n}\n```"
    filtered_exam, flagged_exam = enforce_socratic_guardrail(go_solution, "student", strict_exam_mode=True)
    assert flagged_exam is True
    assert "package main" not in filtered_exam

    short_hint = "Think about using a loop like:\n```python\nfor i in range(n):\n    pass\n```"
    filtered_prac, flagged_prac = enforce_socratic_guardrail(short_hint, "student", strict_exam_mode=False)
    assert flagged_prac is False


def test_companion_tools_execute_cleanly(app_ctx):
    u = User(
        email="solo@nexlab.dev",
        full_name="Solo Learner",
        role="platform_user",
        password_hash="hashed",
        is_active=True,
    )
    db.session.add(u)
    db.session.commit()

    pu_tools = get_tools_for_role("platform_user")
    beh = pu_tools["companion_analyze_learning_behavior"][0](user_id=u.id)
    assert isinstance(beh, dict)
    assert "kpis" in beh or "behavior_profile" in beh or "summary" in beh

    tease = pu_tools["companion_interactive_tease_and_challenge"][0](topic="arrays", user_id=u.id)
    assert isinstance(tease, dict)
    assert tease.get("tease_hook") and tease.get("challenge_prompt")

    sheet = pu_tools["companion_generate_dynamic_study_sheet"][0](topic="recursion", user_id=u.id)
    assert isinstance(sheet, dict)
    assert len(sheet.get("flashcards", [])) >= 5
