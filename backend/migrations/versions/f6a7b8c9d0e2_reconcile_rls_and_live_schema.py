"""Reconcile live schema drift, missing indexes/FKs/constraints, pg_trgm, and complete strict RLS coverage.

Revision ID: f6a7b8c9d0e2
Revises: e5f6a7b8c9d3
Create Date: 2026-12-27 00:30:00.000000

Reconciles:
1. Installs `pg_trgm` extension on PostgreSQL (leaving `vector` intact).
2. Makes `invoices.institution_id` nullable so individual invoices (`billing_scope='individual'`) succeed.
3. Converts the 7 monetary/AI-cost columns to `NUMERIC(12,2)` / `NUMERIC(12,6)` if still float.
4. Widens `ai_usage_log.provider` from `VARCHAR(20)` to `VARCHAR(40)` for `deterministic_fallback`.
5. Restores missing `NOT NULL` constraints on 15 ORM-required columns (only when 0 NULL rows exist).
6. Restores missing `uq_plan_tier_scope_key` unique constraint on `plan_tiers (scope, key)`.
7. Restores 4 missing foreign keys (`institutions.parent_institution_id`, `invoices.{user_id,issued_by_user_id}`, `support_tickets.assigned_to_user_id`).
8. Restores 23 missing ORM indexes, `uq_impersonation_sessions_active_admin`, and 7 `pg_trgm` GIN indexes.
9. Enables & forces strict fail-closed `NULLIF(...)` PostgreSQL RLS on all 54 direct `institution_id`
   ORM tables (closing the 13 tables omitted by `d4e5f6a7b8c2`) and all 28 valid 1-hop child tables.

Intentionally preserves legacy/non-ORM tables still used by the app (`groq_usage`, `platform_metrics_daily`)
and preserves `ai_document_chunks.embedding` as `vector(768)`.
"""
from alembic import op
import sqlalchemy as sa


revision = 'f6a7b8c9d0e2'
down_revision = 'e5f6a7b8c9d3'
branch_labels = None
depends_on = None


# All 54 ORM tables carrying a direct `institution_id` column.
ALL_DIRECT_TENANT_TABLES = [
    'academic_years',
    'admin_chat_sessions',
    'ai_agent_run',
    'ai_approval_requests',
    'ai_async_jobs',
    'ai_budget_alerts',
    'ai_document_chunks',
    'ai_feature_configs',
    'ai_generated_documents',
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
    'compliance_settings',
    'concept_mastery',
    'departments',
    'environment_profiles',
    'exams',
    'experiments',
    'extensions',
    'institution_daily_kpis',
    'institution_documents',
    'instructor_settings',
    'interventions',
    'invoices',
    'issued_certificates',
    'lab_sessions',
    'payment_methods',
    'plagiarism_flags',
    'plan_change_requests',
    'platform_incidents',
    'proctor_events',
    'question_bank',
    'rank_snapshots',
    'recurring_plans',
    'reports',
    'scheduled_announcements',
    'section_subjects',
    'sections',
    'security_events',
    'session_feedback',
    'student_metric_snapshots',
    'student_rankings',
    'subjects',
    'support_tickets',
    'teacher_notes',
    'users',
]


# Valid 1-hop child tables without direct `institution_id`:
# (child_table, [(fk_col, parent_table, parent_pk), ...])
CHILD_RLS_SPECS = [
    ('grades', [('experiment_id', 'experiments', 'id'), ('exam_id', 'exams', 'id'), ('session_id', 'lab_sessions', 'id')]),
    ('session_attendance', [('session_id', 'lab_sessions', 'id')]),
    ('code_attempts', [('experiment_id', 'experiments', 'id')]),
    ('exam_attempts', [('exam_id', 'exams', 'id'), ('experiment_id', 'experiments', 'id')]),
    ('hint_logs', [('experiment_id', 'experiments', 'id')]),
    ('focus_scores', [('session_id', 'lab_sessions', 'id')]),
    ('section_students', [('section_id', 'sections', 'id')]),
    ('admin_chat_messages', [('session_id', 'admin_chat_sessions', 'id')]),
    ('announcement_interactions', [('announcement_id', 'announcements', 'id')]),
    ('chat_messages', [('session_id', 'lab_sessions', 'id')]),
    ('checkpoint_progress', [('session_id', 'lab_sessions', 'id')]),
    ('checkpoints', [('experiment_id', 'experiments', 'id')]),
    ('code_versions', [('experiment_id', 'experiments', 'id')]),
    ('concept_prereqs', [('subject_id', 'subjects', 'id')]),
    ('content_modules', [('experiment_id', 'experiments', 'id')]),
    ('content_pages', [('experiment_id', 'experiments', 'id')]),
    ('exam_questions', [('exam_id', 'exams', 'id')]),
    ('experiment_concepts', [('experiment_id', 'experiments', 'id')]),
    ('live_page_states', [('session_id', 'lab_sessions', 'id')]),
    ('notifications', [('user_id', 'users', 'id')]),
    ('proctor_policies', [('experiment_id', 'experiments', 'id')]),
    ('session_feedback_receipts', [('session_id', 'lab_sessions', 'id')]),
    ('session_feedback_upvotes', [('feedback_id', 'session_feedback', 'id')]),
    ('session_mode_transitions', [('session_id', 'lab_sessions', 'id')]),
    ('session_polls', [('session_id', 'lab_sessions', 'id')]),
    ('support_ticket_replies', [('ticket_id', 'support_tickets', 'id')]),
    ('test_cases', [('experiment_id', 'experiments', 'id')]),
    ('viva_sessions', [('experiment_id', 'experiments', 'id')]),
]


MONEY_PRECISION_COLS = [
    ('invoices', 'amount', 12, 2),
    ('plan_tiers', 'price_monthly', 12, 2),
    ('plan_tiers', 'price_yearly', 12, 2),
    ('user_plan_requests', 'amount_inr', 12, 2),
    ('ai_feature_configs', 'cost_per_1k', 12, 6),
    ('ai_model_pricing', 'prompt_cost_per_1m', 12, 6),
    ('ai_model_pricing', 'completion_cost_per_1m', 12, 6),
]


NOT_NULL_COLS = [
    ('ai_document_chunks', 'is_fallback'),
    ('ai_policy', 'auto_downgrade_at_pct'),
    ('announcements', 'is_pinned'),
    ('certificate_templates', 'layout_style'),
    ('environment_profiles', 'allow_network'),
    ('environment_profiles', 'compile_timeout_sec'),
    ('environment_profiles', 'cpu_limit'),
    ('environment_profiles', 'disk_mb'),
    ('environment_profiles', 'memory_mb'),
    ('environment_profiles', 'pids_limit'),
    ('environment_profiles', 'timeout_sec'),
    ('invoices', 'billing_scope'),
    ('platform_courses', 'free_preview_count'),
    ('support_tickets', 'requester_role'),
    ('support_tickets', 'sla_breached'),
]


MISSING_FKS = [
    ('institutions', 'fk_institutions_parent_institution_id', ['parent_institution_id'], 'institutions', ['id']),
    ('invoices', 'fk_invoices_issued_by_user_id', ['issued_by_user_id'], 'users', ['id']),
    ('invoices', 'fk_invoices_user_id', ['user_id'], 'users', ['id']),
    ('support_tickets', 'fk_support_tickets_assigned_to_user_id', ['assigned_to_user_id'], 'users', ['id']),
]


MISSING_INDEXES = [
    ('email_otps', 'ix_email_otps_receipt_hash', ['receipt_hash']),
    ('environment_profiles', 'ix_environment_profiles_institution_id', ['institution_id']),
    ('institutions', 'ix_institutions_created_at', ['created_at']),
    ('institutions', 'ix_institutions_is_active', ['is_active']),
    ('institutions', 'ix_institutions_onboarding_status', ['onboarding_status']),
    ('institutions', 'ix_institutions_parent_institution_id', ['parent_institution_id']),
    ('institutions', 'ix_institutions_plan', ['plan']),
    ('institutions', 'ix_institutions_subscription_status', ['subscription_status']),
    ('institutions', 'ix_institutions_trial_ends_at', ['trial_ends_at']),
    ('instructor_settings', 'ix_instructor_settings_institution_id', ['institution_id']),
    ('invoices', 'ix_invoices_user_id', ['user_id']),
    ('recurring_plans', 'ix_recurring_plans_institution_id', ['institution_id']),
    ('session_feedback', 'ix_session_feedback_institution_id', ['institution_id']),
    ('student_rankings', 'ix_student_rankings_institution_id', ['institution_id']),
    ('support_tickets', 'ix_support_tickets_assigned_to_user_id', ['assigned_to_user_id']),
    ('support_tickets', 'ix_support_tickets_category', ['category']),
    ('support_tickets', 'ix_support_tickets_created_at', ['created_at']),
    ('support_tickets', 'ix_support_tickets_priority', ['priority']),
    ('support_tickets', 'ix_support_tickets_requester_role', ['requester_role']),
    ('support_tickets', 'ix_support_tickets_sla_breached', ['sla_breached']),
    ('support_tickets', 'ix_support_tickets_status', ['status']),
    ('support_tickets', 'ix_support_tickets_updated_at', ['updated_at']),
    ('teacher_notes', 'ix_teacher_notes_institution_id', ['institution_id']),
]


TRIGRAM_INDEXES = [
    ('trgm_users_full_name', 'users', 'full_name'),
    ('trgm_users_email', 'users', 'email'),
    ('trgm_users_roll_number', 'users', 'roll_number'),
    ('trgm_users_staff_id', 'users', 'staff_id'),
    ('trgm_audit_detail', 'audit_logs', 'detail'),
    ('trgm_session_title', 'lab_sessions', 'title'),
    ('trgm_section_name', 'sections', 'name'),
]


def _pg_col_info(bind, table: str, col: str):
    return bind.execute(sa.text("""
        SELECT data_type, character_maximum_length, numeric_precision, numeric_scale, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = :t AND column_name = :c
    """), {'t': table, 'c': col}).fetchone()


def _pg_table_cols(bind, table: str) -> set[str]:
    rows = bind.execute(sa.text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = :t
    """), {'t': table}).fetchall()
    return {r[0] for r in rows}


def _apply_strict_direct_rls(bind, table_name: str):
    if 'institution_id' not in _pg_table_cols(bind, table_name):
        return
    pol = f'tenant_isolation_{table_name}'
    op.execute(sa.text(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{pol}" ON "{table_name}"'))
    op.execute(sa.text(f"""
        CREATE POLICY "{pol}" ON "{table_name}"
        USING (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
        )
        WITH CHECK (
            COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'
            OR institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), '')
        )
    """))


def _apply_strict_child_rls(bind, child_table: str, parent_links: list[tuple[str, str, str]]):
    child_cols = _pg_table_cols(bind, child_table)
    if not child_cols:
        return
    valid = []
    for fk_col, parent_tbl, parent_pk in parent_links:
        pcols = _pg_table_cols(bind, parent_tbl)
        if fk_col in child_cols and parent_pk in pcols and 'institution_id' in pcols:
            valid.append((fk_col, parent_tbl, parent_pk))
    if not valid:
        return

    clauses = ["COALESCE((SELECT current_setting('app.rls_bypass', true)), 'off') = 'on'"]
    for fk_col, parent_tbl, parent_pk in valid:
        clauses.append(
            f'EXISTS (SELECT 1 FROM "{parent_tbl}" p '
            f'WHERE p."{parent_pk}" = "{child_table}"."{fk_col}" '
            f"AND p.institution_id = NULLIF((SELECT current_setting('app.institution_id', true)), ''))"
        )
    expr = ' OR '.join(clauses)
    pol = f'tenant_isolation_{child_table}'
    op.execute(sa.text(f'ALTER TABLE "{child_table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{child_table}" FORCE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{pol}" ON "{child_table}"'))
    op.execute(sa.text(f'CREATE POLICY "{pol}" ON "{child_table}" USING ({expr}) WITH CHECK ({expr})'))


def upgrade():
    bind = op.get_bind()
    is_pg = bind.dialect.name == 'postgresql'
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    # 1. PostgreSQL pg_trgm extension
    if is_pg:
        op.execute(sa.text('CREATE EXTENSION IF NOT EXISTS pg_trgm'))

    # 2. Make invoices.institution_id nullable for individual billing
    if is_pg and 'invoices' in existing_tables:
        info = _pg_col_info(bind, 'invoices', 'institution_id')
        if info and info[4] == 'NO':
            op.execute(sa.text('ALTER TABLE "invoices" ALTER COLUMN "institution_id" DROP NOT NULL'))

    # 3. Convert monetary / AI cost columns to Numeric precision (PG only)
    if is_pg:
        for tbl, col, prec, scale in MONEY_PRECISION_COLS:
            if tbl not in existing_tables:
                continue
            info = _pg_col_info(bind, tbl, col)
            if not info:
                continue
            if info[0] != 'numeric' or info[2] != prec or info[3] != scale:
                op.execute(sa.text(
                    f'ALTER TABLE "{tbl}" ALTER COLUMN "{col}" '
                    f'TYPE NUMERIC({prec},{scale}) USING "{col}"::numeric({prec},{scale})'
                ))

    # 4. Widen ai_usage_log.provider to VARCHAR(40)
    if is_pg and 'ai_usage_log' in existing_tables:
        info = _pg_col_info(bind, 'ai_usage_log', 'provider')
        if info and info[0] == 'character varying' and (info[1] is None or info[1] < 40):
            op.execute(sa.text('ALTER TABLE "ai_usage_log" ALTER COLUMN "provider" TYPE VARCHAR(40)'))

    # 5. Restore missing NOT NULL constraints (only when 0 NULL rows exist)
    if is_pg:
        for tbl, col in NOT_NULL_COLS:
            if tbl not in existing_tables:
                continue
            info = _pg_col_info(bind, tbl, col)
            if not info or info[4] == 'NO':
                continue
            null_cnt = bind.execute(sa.text(f'SELECT COUNT(*) FROM "{tbl}" WHERE "{col}" IS NULL')).scalar()
            if null_cnt == 0:
                op.execute(sa.text(f'ALTER TABLE "{tbl}" ALTER COLUMN "{col}" SET NOT NULL'))

    # 6. Restore uq_plan_tier_scope_key unique constraint on plan_tiers (scope, key)
    if is_pg and 'plan_tiers' in existing_tables:
        has_uq = bind.execute(sa.text("""
            SELECT 1
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
            WHERE tc.table_schema = 'public'
              AND tc.table_name = 'plan_tiers'
              AND tc.constraint_type = 'UNIQUE'
            GROUP BY tc.constraint_name
            HAVING array_agg(kcu.column_name::text ORDER BY kcu.column_name::text) = ARRAY['key', 'scope']
        """)).fetchone()
        if not has_uq:
            dup = bind.execute(sa.text("""
                SELECT 1 FROM plan_tiers GROUP BY scope, key HAVING COUNT(*) > 1 LIMIT 1
            """)).fetchone()
            if not dup:
                op.create_unique_constraint('uq_plan_tier_scope_key', 'plan_tiers', ['scope', 'key'])

    # 7. Restore missing foreign keys
    if is_pg:
        for tbl, fk_name, local_cols, ref_tbl, ref_cols in MISSING_FKS:
            if tbl not in existing_tables or ref_tbl not in existing_tables:
                continue
            existing_fks = {
                tuple(fk['constrained_columns'])
                for fk in insp.get_foreign_keys(tbl)
            }
            if tuple(local_cols) not in existing_fks:
                op.create_foreign_key(fk_name, tbl, ref_tbl, local_cols, ref_cols)

    # 8a. Restore missing ORM indexes
    for tbl, idx_name, cols in MISSING_INDEXES:
        if tbl not in existing_tables:
            continue
        tcols = _pg_table_cols(bind, tbl) if is_pg else {c['name'] for c in insp.get_columns(tbl)}
        if not all(c in tcols for c in cols):
            continue
        existing_idxs = {i.get('name') for i in insp.get_indexes(tbl)}
        if idx_name not in existing_idxs:
            op.create_index(idx_name, tbl, cols, unique=False)

    # 8b. Ensure partial unique index on impersonation_sessions
    if 'impersonation_sessions' in existing_tables:
        existing_idxs = {i.get('name') for i in insp.get_indexes('impersonation_sessions')}
        if 'uq_impersonation_sessions_active_admin' not in existing_idxs:
            op.create_index(
                'uq_impersonation_sessions_active_admin',
                'impersonation_sessions',
                ['admin_id'],
                unique=True,
                postgresql_where=sa.text('ended_at IS NULL AND revoked = FALSE'),
                sqlite_where=sa.text('ended_at IS NULL AND revoked = 0'),
            )

    # 8c. Restore 7 pg_trgm GIN indexes on PostgreSQL
    if is_pg:
        for idx_name, tbl, col in TRIGRAM_INDEXES:
            if tbl not in existing_tables:
                continue
            if col not in _pg_table_cols(bind, tbl):
                continue
            existing_idxs = {i.get('name') for i in insp.get_indexes(tbl)}
            if idx_name not in existing_idxs:
                op.execute(sa.text(
                    f'CREATE INDEX "{idx_name}" ON "{tbl}" USING gin ("{col}" gin_trgm_ops)'
                ))

    # 9. Complete & harden strict fail-closed PostgreSQL RLS across all 54 direct + 28 child tables
    if is_pg:
        for tbl in ALL_DIRECT_TENANT_TABLES:
            if tbl in existing_tables:
                _apply_strict_direct_rls(bind, tbl)
        for child_tbl, links in CHILD_RLS_SPECS:
            if child_tbl in existing_tables:
                _apply_strict_child_rls(bind, child_tbl, links)


def downgrade():
    # Intentionally conservative: only drops indexes created solely by this reconciliation
    # revision and leaves RLS/data types intact to avoid destructive rollbacks on live DBs.
    bind = op.get_bind()
    is_pg = bind.dialect.name == 'postgresql'
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if is_pg:
        for idx_name, _, _ in TRIGRAM_INDEXES:
            op.execute(sa.text(f'DROP INDEX IF EXISTS "{idx_name}"'))

    for tbl, idx_name, _ in reversed(MISSING_INDEXES):
        if tbl not in existing_tables:
            continue
        existing_idxs = {i.get('name') for i in insp.get_indexes(tbl)}
        if idx_name in existing_idxs:
            op.drop_index(idx_name, table_name=tbl)
