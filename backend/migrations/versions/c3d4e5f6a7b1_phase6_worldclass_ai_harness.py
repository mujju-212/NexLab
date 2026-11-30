"""Phase 6: World-class AI harness tables (approvals, budget alerts, policy versions, eval runs) and RAG chunk citation metadata

Revision ID: c3d4e5f6a7b1
Revises: b2c3d4e5f6a0
Create Date: 2026-12-26 19:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'c3d4e5f6a7b1'
down_revision = 'b2c3d4e5f6a0'
branch_labels = None
depends_on = None


def _table_exists(bind, name: str) -> bool:
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def _column_exists(bind, table: str, col: str) -> bool:
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return False
    return any(c['name'] == col for c in insp.get_columns(table))


def upgrade():
    bind = op.get_bind()

    if not _table_exists(bind, 'ai_approval_requests'):
        op.create_table(
            'ai_approval_requests',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('institution_id', sa.String(36), nullable=True, index=True),
            sa.Column('requester_user_id', sa.String(36), nullable=False, index=True),
            sa.Column('requester_role', sa.String(30), nullable=False),
            sa.Column('reviewer_user_id', sa.String(36), nullable=True),
            sa.Column('escalated_to_role', sa.String(30), nullable=True),
            sa.Column('session_id', sa.String(36), nullable=True),
            sa.Column('run_id', sa.String(36), nullable=True),
            sa.Column('action_name', sa.String(100), nullable=False),
            sa.Column('action_title', sa.String(200), nullable=False),
            sa.Column('action_summary', sa.Text(), nullable=True),
            sa.Column('action_payload', sa.JSON(), nullable=False),
            sa.Column('preview_digest', sa.String(64), nullable=False),
            sa.Column('risk_level', sa.String(20), nullable=True),
            sa.Column('status', sa.String(24), nullable=True, index=True),
            sa.Column('decision_note', sa.Text(), nullable=True),
            sa.Column('execution_result', sa.JSON(), nullable=True),
            sa.Column('expires_at', sa.DateTime(), nullable=True),
            sa.Column('decided_at', sa.DateTime(), nullable=True),
            sa.Column('executed_at', sa.DateTime(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_ai_approval_inst_status', 'ai_approval_requests', ['institution_id', 'status'])
        op.create_index('ix_ai_approval_req_status', 'ai_approval_requests', ['requester_user_id', 'status'])

    if not _table_exists(bind, 'ai_budget_alerts'):
        op.create_table(
            'ai_budget_alerts',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('institution_id', sa.String(36), nullable=True, index=True),
            sa.Column('alert_type', sa.String(40), nullable=False),
            sa.Column('billing_period', sa.String(16), nullable=False),
            sa.Column('severity', sa.String(16), nullable=True),
            sa.Column('current_spend_usd', sa.Numeric(12, 4, asdecimal=False), nullable=True),
            sa.Column('budget_usd', sa.Numeric(12, 4, asdecimal=False), nullable=True),
            sa.Column('pct_used', sa.Float(), nullable=True),
            sa.Column('baseline_daily_usd', sa.Numeric(12, 4, asdecimal=False), nullable=True),
            sa.Column('current_daily_usd', sa.Numeric(12, 4, asdecimal=False), nullable=True),
            sa.Column('message', sa.Text(), nullable=False),
            sa.Column('acknowledged_by', sa.String(36), nullable=True),
            sa.Column('acknowledged_at', sa.DateTime(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_ai_budget_alert_inst_period', 'ai_budget_alerts', ['institution_id', 'billing_period'])

    if not _table_exists(bind, 'ai_policy_versions'):
        op.create_table(
            'ai_policy_versions',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('institution_id', sa.String(36), nullable=True, index=True),
            sa.Column('version_number', sa.Integer(), nullable=False),
            sa.Column('author_user_id', sa.String(36), nullable=True),
            sa.Column('change_summary', sa.String(300), nullable=True),
            sa.Column('policy_snapshot', sa.JSON(), nullable=False),
            sa.Column('prompt_overrides', sa.JSON(), nullable=True),
            sa.Column('diff_json', sa.JSON(), nullable=True),
            sa.Column('rolled_back_from_version', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_ai_policy_ver_inst_num', 'ai_policy_versions', ['institution_id', 'version_number'])

    if not _table_exists(bind, 'ai_eval_runs'):
        op.create_table(
            'ai_eval_runs',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('triggered_by_user_id', sa.String(36), nullable=True),
            sa.Column('suite_name', sa.String(80), nullable=True),
            sa.Column('total_cases', sa.Integer(), nullable=True),
            sa.Column('passed_cases', sa.Integer(), nullable=True),
            sa.Column('overall_score', sa.Float(), nullable=True),
            sa.Column('socratic_non_leak_rate', sa.Float(), nullable=True),
            sa.Column('tool_routing_accuracy', sa.Float(), nullable=True),
            sa.Column('hitl_enforcement_rate', sa.Float(), nullable=True),
            sa.Column('citation_grounding_rate', sa.Float(), nullable=True),
            sa.Column('status', sa.String(24), nullable=True),
            sa.Column('details_json', sa.JSON(), nullable=True),
            sa.Column('duration_ms', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
        )

    if _table_exists(bind, 'ai_document_chunks'):
        if not _column_exists(bind, 'ai_document_chunks', 'page_number'):
            op.add_column('ai_document_chunks', sa.Column('page_number', sa.Integer(), nullable=True))
        if not _column_exists(bind, 'ai_document_chunks', 'section_title'):
            op.add_column('ai_document_chunks', sa.Column('section_title', sa.String(200), nullable=True))

    if bind.dialect.name == 'postgresql':
        rls_tables = ('ai_approval_requests', 'ai_budget_alerts', 'ai_policy_versions')
        expr = (
            "(SELECT current_setting('app.rls_bypass', true)) = 'on' "
            "OR institution_id = (SELECT current_setting('app.institution_id', true)) "
            "OR (institution_id IS NULL AND COALESCE((SELECT current_setting('app.institution_id', true)), '') = '')"
        )
        for tbl in rls_tables:
            if _table_exists(bind, tbl):
                pol = f'tenant_isolation_{tbl}'
                op.execute(f'ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY')
                op.execute(f'ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY')
                op.execute(f'DROP POLICY IF EXISTS {pol} ON {tbl}')
                op.execute(f'CREATE POLICY {pol} ON {tbl} USING ({expr}) WITH CHECK ({expr})')


def downgrade():
    bind = op.get_bind()

    if _table_exists(bind, 'ai_document_chunks'):
        if _column_exists(bind, 'ai_document_chunks', 'section_title'):
            op.drop_column('ai_document_chunks', 'section_title')
        if _column_exists(bind, 'ai_document_chunks', 'page_number'):
            op.drop_column('ai_document_chunks', 'page_number')

    if bind.dialect.name == 'postgresql':
        for tbl in ('ai_policy_versions', 'ai_budget_alerts', 'ai_approval_requests'):
            if _table_exists(bind, tbl):
                pol = f'tenant_isolation_{tbl}'
                op.execute(f'DROP POLICY IF EXISTS {pol} ON {tbl}')
                op.execute(f'ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY')
                op.execute(f'ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY')

    for tbl in ('ai_eval_runs', 'ai_policy_versions', 'ai_budget_alerts', 'ai_approval_requests'):
        if _table_exists(bind, tbl):
            op.drop_table(tbl)
