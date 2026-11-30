"""phase6_rls_force_and_child_tables

Revision ID: z3b4c5d6e7f8
Revises: a3b4c5d6e7f8
Create Date: 2026-12-25

Wave 1-A PostgreSQL Row-Level Security hardening:
1. Run ALTER TABLE <table> FORCE ROW LEVEL SECURITY on all existing RLS tables
   from phase 5 so even table owners cannot bypass policies accidentally.
2. Enable & force RLS with EXISTS-based tenant-isolation policies on child
   tables that lack a direct institution_id column:
   - grades (via experiments, exams, or lab_sessions)
   - session_attendance (via lab_sessions)
   - code_attempts (via experiments)
   - exam_attempts (via exams or experiments)
   - hint_logs (via experiments)
   - focus_scores (via lab_sessions)
   - section_students (via sections)
"""
from alembic import op
import sqlalchemy as sa

revision = 'z3b4c5d6e7f8'
down_revision = 'a3b4c5d6e7f8'
branch_labels = None
depends_on = None


RLS_TENANT_TABLES = [
    'users',
    'academic_years',
    'batches',
    'departments',
    'sections',
    'section_subjects',
    'subjects',
    'environment_profiles',
    'experiments',
    'lab_sessions',
    'exams',
    'audit_logs',
    'ai_policy',
    'ai_usage_log',
    'ai_agent_run',
    'ai_user_quotas',
    'ai_feature_configs',
    'ai_provider_configs',
    'ai_harness_runs',
    'security_events',
    'compliance_settings',
    'admin_chat_sessions',
    'institution_documents',
    'ai_generated_documents',
    'ai_document_chunks',
    'plagiarism_flags',
    'proctor_events',
    'session_feedback',
    'announcements',
    'scheduled_announcements',
    'interventions',
    'extensions',
    'concept_mastery',
    'student_rankings',
    'reports',
    'instructor_settings',
    'question_bank',
    'teacher_notes',
    'recurring_plans',
    'invoices',
    'payment_methods',
    'plan_change_requests',
    'support_tickets',
    'issued_certificates',
    'analytics_config',
    'rank_snapshots',
    'student_metric_snapshots',
    'institution_daily_kpis',
]

# Child table -> list of (fk_column, parent_table, parent_pk) used in EXISTS OR-chain
CHILD_RLS_SPECS = [
    ('grades', [('experiment_id', 'experiments', 'id'), ('exam_id', 'exams', 'id'), ('session_id', 'lab_sessions', 'id')]),
    ('session_attendance', [('session_id', 'lab_sessions', 'id')]),
    ('code_attempts', [('experiment_id', 'experiments', 'id')]),
    ('exam_attempts', [('exam_id', 'exams', 'id'), ('experiment_id', 'experiments', 'id')]),
    ('hint_logs', [('experiment_id', 'experiments', 'id')]),
    ('focus_scores', [('session_id', 'lab_sessions', 'id')]),
    ('section_students', [('section_id', 'sections', 'id')]),
]


def _policy_name(table: str) -> str:
    return f'tenant_isolation_{table}'


def _is_offline() -> bool:
    return bool(op.get_context().as_sql)


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == 'postgresql'


def upgrade():
    if not _is_postgres():
        return

    offline = _is_offline()
    insp = None if offline else sa.inspect(op.get_bind())
    existing_tables = set() if offline else set(insp.get_table_names())
    cols_cache = {}

    def _cols(tbl: str):
        if tbl not in cols_cache:
            cols_cache[tbl] = {c['name'] for c in insp.get_columns(tbl)}
        return cols_cache[tbl]

    # 1. Force RLS on all existing phase-5 tenant tables
    for table in RLS_TENANT_TABLES:
        if not offline:
            if table not in existing_tables or 'institution_id' not in _cols(table):
                continue
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')

    # 2. Enable & force RLS + EXISTS policies on child tables lacking institution_id
    for table, parent_links in CHILD_RLS_SPECS:
        valid_links = []
        if offline:
            valid_links = parent_links
        else:
            if table not in existing_tables:
                continue
            child_cols = _cols(table)
            for fk_col, parent_tbl, parent_pk in parent_links:
                if (
                    fk_col in child_cols
                    and parent_tbl in existing_tables
                    and parent_pk in _cols(parent_tbl)
                    and 'institution_id' in _cols(parent_tbl)
                ):
                    valid_links.append((fk_col, parent_tbl, parent_pk))
        if not valid_links:
            continue

        clauses = ["(SELECT current_setting('app.rls_bypass', true)) = 'on'"]
        for fk_col, parent_tbl, parent_pk in valid_links:
            clauses.append(
                f"EXISTS (SELECT 1 FROM {parent_tbl} p "
                f"WHERE p.{parent_pk} = {table}.{fk_col} "
                f"AND (p.institution_id = (SELECT current_setting('app.institution_id', true)) "
                f"OR (p.institution_id IS NULL AND COALESCE((SELECT current_setting('app.institution_id', true)), '') = '')))"
            )
        expr = ' OR '.join(clauses)
        pol = _policy_name(table)

        op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')
        op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
        op.execute(
            f'CREATE POLICY {pol} ON {table} '
            f'USING ({expr}) WITH CHECK ({expr})'
        )


def downgrade():
    if not _is_postgres():
        return

    offline = _is_offline()
    insp = None if offline else sa.inspect(op.get_bind())
    existing_tables = set() if offline else set(insp.get_table_names())

    for table, _ in reversed(CHILD_RLS_SPECS):
        if not offline and table not in existing_tables:
            continue
        pol = _policy_name(table)
        op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
        op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')

    for table in reversed(RLS_TENANT_TABLES):
        if not offline and table not in existing_tables:
            continue
        op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
