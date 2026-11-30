"""Batch A: Monetary Float -> Numeric precision & persistent upvote dedup tables

Revision ID: b2c3d4e5f6a0
Revises: a1b2c3d4e5f9
Create Date: 2026-12-26 18:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = 'b2c3d4e5f6a0'
down_revision = 'a1b2c3d4e5f9'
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
    is_pg = bind.dialect.name == 'postgresql'

    # 1. Monetary & AI cost columns: Float -> Numeric
    money_changes = [
        ('invoices', 'amount', sa.Numeric(12, 2), False),
        ('plan_tiers', 'price_monthly', sa.Numeric(12, 2), True),
        ('plan_tiers', 'price_yearly', sa.Numeric(12, 2), True),
        ('user_plan_requests', 'amount_inr', sa.Numeric(12, 2), True),
        ('ai_feature_configs', 'cost_per_1k', sa.Numeric(12, 6), True),
        ('ai_model_pricing', 'prompt_cost_per_1m', sa.Numeric(12, 6), False),
        ('ai_model_pricing', 'completion_cost_per_1m', sa.Numeric(12, 6), False),
    ]
    for table, col, new_type, nullable in money_changes:
        if not _column_exists(bind, table, col):
            continue
        if is_pg:
            prec = 6 if new_type.scale == 6 else 2
            op.alter_column(
                table,
                col,
                existing_type=sa.Float(),
                type_=new_type,
                existing_nullable=nullable,
                postgresql_using=f'{col}::numeric(12,{prec})',
            )
        else:
            with op.batch_alter_table(table) as batch_op:
                batch_op.alter_column(
                    col,
                    existing_type=sa.Float(),
                    type_=new_type,
                    existing_nullable=nullable,
                )

    # 2. Persistent upvote deduplication tables
    if not _table_exists(bind, 'course_discussion_upvotes'):
        op.create_table(
            'course_discussion_upvotes',
            sa.Column('id', sa.String(length=36), primary_key=True),
            sa.Column('discussion_id', sa.String(length=36), sa.ForeignKey('course_discussions.id', ondelete='CASCADE'), nullable=False),
            sa.Column('user_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('discussion_id', 'user_id', name='uq_course_discussion_upvote_user'),
        )
        op.create_index('ix_course_discussion_upvotes_discussion_id', 'course_discussion_upvotes', ['discussion_id'])
        op.create_index('ix_course_discussion_upvotes_user_id', 'course_discussion_upvotes', ['user_id'])

    if not _table_exists(bind, 'session_feedback_upvotes'):
        op.create_table(
            'session_feedback_upvotes',
            sa.Column('id', sa.String(length=36), primary_key=True),
            sa.Column('feedback_id', sa.String(length=36), sa.ForeignKey('session_feedback.id', ondelete='CASCADE'), nullable=False),
            sa.Column('user_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('feedback_id', 'user_id', name='uq_session_feedback_upvote_user'),
        )
        op.create_index('ix_session_feedback_upvotes_feedback_id', 'session_feedback_upvotes', ['feedback_id'])
        op.create_index('ix_session_feedback_upvotes_user_id', 'session_feedback_upvotes', ['user_id'])


def downgrade():
    bind = op.get_bind()
    if _table_exists(bind, 'session_feedback_upvotes'):
        op.drop_table('session_feedback_upvotes')
    if _table_exists(bind, 'course_discussion_upvotes'):
        op.drop_table('course_discussion_upvotes')

    money_changes = [
        ('invoices', 'amount', sa.Numeric(12, 2), False),
        ('plan_tiers', 'price_monthly', sa.Numeric(12, 2), True),
        ('plan_tiers', 'price_yearly', sa.Numeric(12, 2), True),
        ('user_plan_requests', 'amount_inr', sa.Numeric(12, 2), True),
        ('ai_feature_configs', 'cost_per_1k', sa.Numeric(12, 6), True),
        ('ai_model_pricing', 'prompt_cost_per_1m', sa.Numeric(12, 6), False),
        ('ai_model_pricing', 'completion_cost_per_1m', sa.Numeric(12, 6), False),
    ]
    for table, col, old_type, nullable in money_changes:
        if not _column_exists(bind, table, col):
            continue
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                col,
                existing_type=old_type,
                type_=sa.Float(),
                existing_nullable=nullable,
            )
