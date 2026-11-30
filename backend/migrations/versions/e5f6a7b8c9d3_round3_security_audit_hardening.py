"""Round 3 security audit hardening: webhook_events deduplication table & active impersonation partial unique index.

Revision ID: e5f6a7b8c9d3
Revises: d4e5f6a7b8c2
Create Date: 2026-12-26 21:35:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'e5f6a7b8c9d3'
down_revision = 'd4e5f6a7b8c2'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'webhook_events' not in existing_tables:
        op.create_table(
            'webhook_events',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('provider', sa.String(length=32), nullable=False),
            sa.Column('event_id', sa.String(length=128), nullable=False),
            sa.Column('event_type', sa.String(length=64), nullable=True),
            sa.Column('processed_at', sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('provider', 'event_id', name='uq_webhook_events_provider_event_id'),
        )

    if 'impersonation_sessions' in existing_tables:
        existing_indexes = {
            idx.get('name') for idx in inspector.get_indexes('impersonation_sessions')
        }
        if 'uq_impersonation_sessions_active_admin' not in existing_indexes:
            op.create_index(
                'uq_impersonation_sessions_active_admin',
                'impersonation_sessions',
                ['admin_id'],
                unique=True,
                postgresql_where=sa.text('ended_at IS NULL AND revoked = FALSE'),
                sqlite_where=sa.text('ended_at IS NULL AND revoked = 0'),
            )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'impersonation_sessions' in existing_tables:
        existing_indexes = {
            idx.get('name') for idx in inspector.get_indexes('impersonation_sessions')
        }
        if 'uq_impersonation_sessions_active_admin' in existing_indexes:
            op.drop_index('uq_impersonation_sessions_active_admin', table_name='impersonation_sessions')

    if 'webhook_events' in existing_tables:
        op.drop_table('webhook_events')
