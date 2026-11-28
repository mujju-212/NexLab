"""Tri-role ecosystem: platform_incidents, unified invoices, plan_tiers (scope, key), support context, course free_preview_count

Revision ID: a3b4c5d6e7f8
Revises: z2a3b4c5d6e7
Create Date: 2026-12-25 00:05:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'a3b4c5d6e7f8'
down_revision = 'z2a3b4c5d6e7'
branch_labels = None
depends_on = None


def _table_exists(inspector, name: str) -> bool:
    return name in inspector.get_table_names()


def _column_exists(inspector, table: str, column: str) -> bool:
    if not _table_exists(inspector, table):
        return False
    return any(c['name'] == column for c in inspector.get_columns(table))


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    dialect = bind.dialect.name

    # 1. Create platform_incidents table for automatic live incident reporting
    if not _table_exists(inspector, 'platform_incidents'):
        op.create_table(
            'platform_incidents',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('fingerprint', sa.String(length=128), nullable=False),
            sa.Column('source', sa.String(length=40), nullable=False),
            sa.Column('severity', sa.String(length=20), nullable=False, server_default='high'),
            sa.Column('title', sa.String(length=255), nullable=False),
            sa.Column('detail', sa.Text(), nullable=True),
            sa.Column('metadata_json', sa.Text(), nullable=True),
            sa.Column('institution_id', sa.String(length=36), nullable=True),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('occurrence_count', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('first_seen_at', sa.DateTime(), nullable=False),
            sa.Column('last_seen_at', sa.DateTime(), nullable=False),
            sa.Column('status', sa.String(length=24), nullable=False, server_default='open'),
            sa.Column('acknowledged_by', sa.String(length=36), nullable=True),
            sa.Column('acknowledged_at', sa.DateTime(), nullable=True),
            sa.Column('resolved_by', sa.String(length=36), nullable=True),
            sa.Column('resolved_at', sa.DateTime(), nullable=True),
            sa.Column('resolution_note', sa.Text(), nullable=True),
            sa.Column('linked_ticket_id', sa.String(length=36), nullable=True),
            sa.ForeignKeyConstraint(['linked_ticket_id'], ['support_tickets.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_platform_incidents_fingerprint', 'platform_incidents', ['fingerprint'])
        op.create_index('ix_platform_incidents_source', 'platform_incidents', ['source'])
        op.create_index('ix_platform_incidents_institution_id', 'platform_incidents', ['institution_id'])
        op.create_index('ix_platform_incidents_user_id', 'platform_incidents', ['user_id'])
        op.create_index('ix_platform_incidents_last_seen_at', 'platform_incidents', ['last_seen_at'])
        op.create_index('ix_platform_incidents_status', 'platform_incidents', ['status'])

    # 2. support_tickets.context_json
    if _table_exists(inspector, 'support_tickets') and not _column_exists(inspector, 'support_tickets', 'context_json'):
        op.add_column('support_tickets', sa.Column('context_json', sa.Text(), nullable=True))

    # 3. platform_courses.free_preview_count
    if _table_exists(inspector, 'platform_courses') and not _column_exists(inspector, 'platform_courses', 'free_preview_count'):
        op.add_column('platform_courses', sa.Column('free_preview_count', sa.Integer(), nullable=False, server_default='3'))

    # 4. invoices: unified institutional + individual billing ledger
    if _table_exists(inspector, 'invoices'):
        with op.batch_alter_table('invoices', schema=None) as batch_op:
            batch_op.alter_column('institution_id', existing_type=sa.String(length=36), nullable=True)
            if not _column_exists(inspector, 'invoices', 'user_id'):
                batch_op.add_column(sa.Column('user_id', sa.String(length=36), nullable=True))
                batch_op.create_index('ix_invoices_user_id', ['user_id'])
            if not _column_exists(inspector, 'invoices', 'billing_scope'):
                batch_op.add_column(sa.Column('billing_scope', sa.String(length=20), nullable=False, server_default='institution'))
            if not _column_exists(inspector, 'invoices', 'payment_provider'):
                batch_op.add_column(sa.Column('payment_provider', sa.String(length=32), nullable=True))
            if not _column_exists(inspector, 'invoices', 'provider_reference'):
                batch_op.add_column(sa.Column('provider_reference', sa.String(length=128), nullable=True))

    # 5. plan_tiers: composite unique (scope, key) replacing single-column key uniqueness
    if _table_exists(inspector, 'plan_tiers'):
        existing_uqs = {uq['name'] for uq in inspector.get_unique_constraints('plan_tiers') if uq.get('name')}
        if 'uq_plan_tier_scope_key' not in existing_uqs:
            if dialect == 'postgresql':
                for uq in inspector.get_unique_constraints('plan_tiers'):
                    if uq.get('column_names') == ['key'] and uq.get('name'):
                        op.drop_constraint(uq['name'], 'plan_tiers', type_='unique')
                op.create_unique_constraint('uq_plan_tier_scope_key', 'plan_tiers', ['scope', 'key'])
            else:
                with op.batch_alter_table('plan_tiers', schema=None) as batch_op:
                    batch_op.create_unique_constraint('uq_plan_tier_scope_key', ['scope', 'key'])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _table_exists(inspector, 'platform_incidents'):
        op.drop_table('platform_incidents')
    if _table_exists(inspector, 'support_tickets') and _column_exists(inspector, 'support_tickets', 'context_json'):
        op.drop_column('support_tickets', 'context_json')
    if _table_exists(inspector, 'platform_courses') and _column_exists(inspector, 'platform_courses', 'free_preview_count'):
        op.drop_column('platform_courses', 'free_preview_count')
