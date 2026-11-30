"""Phase 6B: Harden PostgreSQL RLS policies (fail-closed NULL handling) & add missing child-table RLS.

Revision ID: d4e5f6a7b8c2
Revises: c3d4e5f6a7b1
Create Date: 2026-12-26 14:48:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'd4e5f6a7b8c2'
down_revision = 'c3d4e5f6a7b1'
branch_labels = None
depends_on = None


# Direct institution_id tables whose RLS policy previously included
# `OR (institution_id IS NULL AND COALESCE(current_setting('app.institution_id', true), '') = '')`.
# Tightening to strict NULLIF matching ensures unauthenticated or empty-context
# sessions cannot read/write global/NULL rows outside explicit rls_bypass_context().
DIRECT_TENANT_TABLES = [
    'academic_years',
    'admin_chat_sessions',
    'ai_approval_requests',
    'ai_async_jobs',
    'ai_budget_alerts',
    'ai_agent_run',
    'ai_document_chunks',
    'ai_feature_configs',
    'ai_harness_runs',
    'ai_policy',
    'ai_policy_versions',
    'ai_provider_configs',
    'ai_usage_log',
    'ai_user_memories',
    'ai_user_quotas',
    'analytics_config',
    'announcements',
    'audit_logs',
    'batches',
    'code_executions',
    'concept_mastery',
    'course_enrollments',
    'departments',
    'environment_profiles',
    'exam_schedule_slots',
    'exams',
    'experiments',
    'institution_documents',
    'instructor_settings',
    'invoices',
    'issued_certificates',
    'lab_sessions',
    'notification_preferences',
    'plagiarism_flags',
    'platform_incidents',
    'proctor_events',
    'rank_snapshots',
    'reports',
    'rubrics',
    'section_subjects',
    'sections',
    'session_feedback',
    'student_metric_snapshots',
    'subjects',
    'support_tickets',
    'upgrade_requests',
    'user_preferences',
    'users',
]


# Tenant-scoped child tables without a direct institution_id column:
# (child_table, child_fk_col, parent_table, parent_pk_col)
CHILD_RLS_SPECS = [
    ('admin_chat_messages', 'session_id', 'admin_chat_sessions', 'id'),
    ('announcement_interactions', 'announcement_id', 'announcements', 'id'),
    ('chat_messages', 'session_id', 'lab_sessions', 'id'),
    ('checkpoint_progress', 'session_id', 'lab_sessions', 'id'),
    ('checkpoints', 'experiment_id', 'experiments', 'id'),
    ('code_versions', 'experiment_id', 'experiments', 'id'),
    ('concept_prereqs', 'subject_id', 'subjects', 'id'),
    ('content_modules', 'experiment_id', 'experiments', 'id'),
    ('content_pages', 'experiment_id', 'experiments', 'id'),
    ('content_progress', 'experiment_id', 'experiments', 'id'),
    ('exam_questions', 'exam_id', 'exams', 'id'),
    ('experiment_concepts', 'experiment_id', 'experiments', 'id'),
    ('live_page_states', 'session_id', 'lab_sessions', 'id'),
    ('notifications', 'user_id', 'users', 'id'),
    ('proctor_policies', 'experiment_id', 'experiments', 'id'),
    ('session_feedback_receipts', 'session_id', 'lab_sessions', 'id'),
    ('session_feedback_upvotes', 'feedback_id', 'session_feedback', 'id'),
    ('session_mode_transitions', 'session_id', 'lab_sessions', 'id'),
    ('session_polls', 'session_id', 'lab_sessions', 'id'),
    ('support_ticket_replies', 'ticket_id', 'support_tickets', 'id'),
    ('test_case_results', 'experiment_id', 'experiments', 'id'),
    ('test_cases', 'experiment_id', 'experiments', 'id'),
    ('viva_sessions', 'experiment_id', 'experiments', 'id'),
]


def _pg_table_has_columns(bind, table_name, cols):
    rows = bind.execute(sa.text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = :t
    """), {'t': table_name}).fetchall()
    existing = {r[0] for r in rows}
    return all(c in existing for c in cols)


def _apply_strict_direct_rls(bind, table_name):
    if not _pg_table_has_columns(bind, table_name, ['institution_id']):
        return
    policy_name = f"tenant_isolation_{table_name}"
    op.execute(sa.text(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{policy_name}" ON "{table_name}"'))
    op.execute(sa.text(f"""
        CREATE POLICY "{policy_name}" ON "{table_name}"
        USING (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
        )
        WITH CHECK (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
        )
    """))


def _apply_child_rls(bind, child_table, fk_col, parent_table, parent_pk):
    if not _pg_table_has_columns(bind, child_table, [fk_col]):
        return
    if not _pg_table_has_columns(bind, parent_table, [parent_pk, 'institution_id']):
        return
    policy_name = f"tenant_isolation_{child_table}"
    op.execute(sa.text(f'ALTER TABLE "{child_table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{child_table}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{policy_name}" ON "{child_table}"'))
    op.execute(sa.text(f"""
        CREATE POLICY "{policy_name}" ON "{child_table}"
        USING (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR EXISTS (
                SELECT 1 FROM "{parent_table}" p
                WHERE p."{parent_pk}" = "{child_table}"."{fk_col}"
                  AND p.institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
            )
        )
        WITH CHECK (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR EXISTS (
                SELECT 1 FROM "{parent_table}" p
                WHERE p."{parent_pk}" = "{child_table}"."{fk_col}"
                  AND p.institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
            )
        )
    """))


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != 'postgresql':
        return

    for table_name in DIRECT_TENANT_TABLES:
        _apply_strict_direct_rls(bind, table_name)

    for child_table, fk_col, parent_table, parent_pk in CHILD_RLS_SPECS:
        _apply_child_rls(bind, child_table, fk_col, parent_table, parent_pk)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != 'postgresql':
        return

    for child_table, _fk, _parent, _pk in CHILD_RLS_SPECS:
        if _pg_table_has_columns(bind, child_table, []):
            policy_name = f"tenant_isolation_{child_table}"
            op.execute(sa.text(f'DROP POLICY IF EXISTS "{policy_name}" ON "{child_table}"'))
            op.execute(sa.text(f'ALTER TABLE "{child_table}" NO FORCE ROW LEVEL SECURITY'))
            op.execute(sa.text(f'ALTER TABLE "{child_table}" DISABLE ROW LEVEL SECURITY'))
