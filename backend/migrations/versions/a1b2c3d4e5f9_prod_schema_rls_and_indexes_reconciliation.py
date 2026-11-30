"""prod_schema_rls_and_indexes_reconciliation

Revision ID: a1b2c3d4e5f9
Revises: z3b4c5d6e7f8
Create Date: 2026-12-26

Production schema, RLS, and index reconciliation:
1. Ensure any SQLAlchemy model table missing from the current database is created
   via `table.create(bind, checkfirst=True)` without clashing with existing tables.
2. Add missing `institution_id` indexes on the 6 unindexed tenant tables:
   - environment_profiles
   - instructor_settings
   - recurring_plans
   - session_feedback
   - student_rankings
   - teacher_notes
3. On PostgreSQL, enable & force Row-Level Security (RLS) with the standard
   `tenant_isolation_<table>` policy (matching phase-5 / phase-6 style) on:
   - ai_async_jobs
   - ai_user_memories
   - platform_incidents
   whenever those tables exist and carry an `institution_id` column.
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1b2c3d4e5f9'
down_revision = 'z3b4c5d6e7f8'
branch_labels = None
depends_on = None


UNINDEXED_TENANT_TABLES = [
    'environment_profiles',
    'instructor_settings',
    'recurring_plans',
    'session_feedback',
    'student_rankings',
    'teacher_notes',
]

NEW_RLS_TENANT_TABLES = [
    'ai_async_jobs',
    'ai_user_memories',
    'platform_incidents',
]


def _policy_name(table: str) -> str:
    return f'tenant_isolation_{table}'


def _index_name(table: str) -> str:
    return f'ix_{table}_institution_id'


def _is_offline() -> bool:
    return bool(op.get_context().as_sql)


def _is_postgres(bind) -> bool:
    return bind.dialect.name == 'postgresql'


def upgrade():
    bind = op.get_bind()
    offline = _is_offline()

    # 1. Create any model tables missing from the live database schema
    if not offline:
        from app.extensions import db
        import app.models  # noqa: F401 — ensure all model classes are registered

        insp = sa.inspect(bind)
        existing_tables = set(insp.get_table_names())
        for table in db.metadata.sorted_tables:
            if table.name not in existing_tables:
                table.create(bind, checkfirst=True)
                existing_tables.add(table.name)

        # Refresh inspector after creating any missing tables
        insp = sa.inspect(bind)
        existing_tables = set(insp.get_table_names())
    else:
        insp = None
        existing_tables = set()

    # 2. Create missing institution_id indexes on the 6 unindexed tenant tables
    for table in UNINDEXED_TENANT_TABLES:
        idx_name = _index_name(table)
        if offline:
            op.create_index(idx_name, table, ['institution_id'], unique=False)
            continue

        if table not in existing_tables:
            continue
        cols = {c['name'] for c in insp.get_columns(table)}
        if 'institution_id' not in cols:
            continue
        existing_indexes = insp.get_indexes(table)
        has_inst_idx = any(
            idx.get('name') == idx_name
            or (idx.get('column_names') and idx['column_names'][0] == 'institution_id')
            for idx in existing_indexes
        )
        if not has_inst_idx:
            op.create_index(idx_name, table, ['institution_id'], unique=False)

    # 3. Enable & force RLS + tenant_isolation policy on PostgreSQL
    if _is_postgres(bind):
        expr = (
            "(SELECT current_setting('app.rls_bypass', true)) = 'on' "
            "OR institution_id = (SELECT current_setting('app.institution_id', true)) "
            "OR (institution_id IS NULL AND COALESCE((SELECT current_setting('app.institution_id', true)), '') = '')"
        )
        for table in NEW_RLS_TENANT_TABLES:
            if not offline:
                if table not in existing_tables:
                    continue
                cols = {c['name'] for c in insp.get_columns(table)}
                if 'institution_id' not in cols:
                    continue
            pol = _policy_name(table)
            op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE {table} FORCE ROW LEVEL SECURITY')
            op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
            op.execute(
                f'CREATE POLICY {pol} ON {table} '
                f'USING ({expr}) WITH CHECK ({expr})'
            )


def downgrade():
    bind = op.get_bind()
    offline = _is_offline()
    insp = None if offline else sa.inspect(bind)
    existing_tables = set() if offline else set(insp.get_table_names())

    # 1. Disable & remove RLS policies added by this migration on PostgreSQL
    if _is_postgres(bind):
        for table in reversed(NEW_RLS_TENANT_TABLES):
            if not offline and table not in existing_tables:
                continue
            pol = _policy_name(table)
            op.execute(f'DROP POLICY IF EXISTS {pol} ON {table}')
            op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')

    # 2. Drop only the exact indexes created by this migration (if present)
    for table in reversed(UNINDEXED_TENANT_TABLES):
        idx_name = _index_name(table)
        if offline:
            op.drop_index(idx_name, table_name=table)
            continue
        if table not in existing_tables:
            continue
        existing_idx_names = {idx.get('name') for idx in insp.get_indexes(table)}
        if idx_name in existing_idx_names:
            op.drop_index(idx_name, table_name=table)

    # Note: reconciled missing tables are intentionally NOT dropped in downgrade()
    # to prevent accidental data loss on production rollbacks.
