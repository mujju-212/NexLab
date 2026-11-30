"""
Phase 4 Regression Suite — Track C3: Admin Growth & Audit Parameter Resilience + PostgreSQL Composite Index Verification.

Runs against the live PostgreSQL instance with deterministic self-cleaning fixtures.
"""
import os
import uuid

import pytest
from sqlalchemy import text
import bcrypt

os.environ.setdefault("DOCKER_RUNNER_ENABLED", "false")

from app import create_app
from app.auth.utils import invalidate_force_logout_cache
from app.extensions import db, limiter
from app.models import AuditLog, Notification, User


EXPECTED_PHASE3_INDEXES = {
    "ix_academic_years_institution_id",
    "ix_batches_inst_dept",
    "ix_batches_year_id",
    "ix_departments_inst_active",
    "ix_sections_inst_batch",
    "ix_sections_class_teacher_id",
    "ix_proctor_events_session_student",
    "ix_ai_agent_run_inst_created",
    "ix_ai_agent_run_user_created",
    "ix_inline_comments_grade_id",
    "ix_viva_sessions_student_exp",
    "ix_viva_answers_viva_session_id",
}


@pytest.fixture(scope="module")
def app_ctx():
    app = create_app()
    app.config["TESTING"] = True
    app.config["RATELIMIT_ENABLED"] = False
    limiter.enabled = False
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()


@pytest.fixture(scope="module")
def super_admin_headers(app_ctx):
    tag = uuid.uuid4().hex[:8]
    sa = User(
        institution_id=None,
        email=f"p4_sa_{tag}@example.test",
        password_hash=bcrypt.hashpw(b"TestPass123!", bcrypt.gensalt()).decode(),
        full_name="P4 Super Admin",
        role="platform_admin",
        is_active=True,
    )
    db.session.add(sa)
    db.session.commit()
    sa_id = sa.id

    client = app_ctx.test_client()
    token = client.post(
        "/api/auth/login",
        json={"email": sa.email, "password": "TestPass123!"},
    ).get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    try:
        yield headers
    finally:
        db.session.rollback()
        Notification.query.filter_by(user_id=sa_id).delete(synchronize_session=False)
        AuditLog.query.filter_by(actor_id=sa_id).delete(synchronize_session=False)
        User.query.filter_by(id=sa_id).delete(synchronize_session=False)
        db.session.commit()
        invalidate_force_logout_cache(sa_id)


def test_admin_growth_endpoints_valid_and_malformed_params(app_ctx, super_admin_headers):
    client = app_ctx.test_client()
    h = super_admin_headers

    # Funnel: valid + malformed days
    assert client.get("/api/admin/analytics/funnel?days=30", headers=h).status_code == 200
    assert client.get("/api/admin/analytics/funnel?days=abc", headers=h).status_code == 200
    assert client.get("/api/admin/analytics/funnel?days=-99", headers=h).status_code == 200

    # Cohorts: valid + malformed weeks
    assert client.get("/api/admin/analytics/cohorts?weeks=8", headers=h).status_code == 200
    assert client.get("/api/admin/analytics/cohorts?weeks=xyz", headers=h).status_code == 200
    assert client.get("/api/admin/analytics/cohorts?weeks=-5", headers=h).status_code == 200
    assert client.get("/api/admin/analytics/cohorts?weeks=999", headers=h).status_code == 200

    # Platform users: valid + malformed pagination
    r_pu = client.get("/api/admin/analytics/platform-users?page=abc&per_page=9999", headers=h)
    assert r_pu.status_code == 200


def test_platform_audit_logs_malformed_query_params(app_ctx, super_admin_headers):
    client = app_ctx.test_client()
    r = client.get(
        "/api/platform/audit-logs?days=abc&page=-3&per_page=9999",
        headers=super_admin_headers,
    )
    assert r.status_code == 200
    body = r.get_json()
    assert "logs" in body or "items" in body or "audit_logs" in body


def test_postgresql_phase3_composite_indexes_present(app_ctx):
    if db.engine.dialect.name != 'postgresql':
        pytest.skip("PostgreSQL-only pg_indexes verification")
    rows = db.session.execute(
        text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
    ).fetchall()
    existing = {row[0] for row in rows}
    missing = EXPECTED_PHASE3_INDEXES - existing
    assert not missing, f"Missing expected PostgreSQL composite indexes: {sorted(missing)}"
