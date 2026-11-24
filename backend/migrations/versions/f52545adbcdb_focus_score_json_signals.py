"""Focus score JSON signals

Revision ID: f52545adbcdb
Revises: b7d14d039c02
Create Date: 2026-03-11 08:31:59.677656

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f52545adbcdb'
down_revision = 'b7d14d039c02'
branch_labels = None
depends_on = None


_LEGACY_FOCUS_COLUMNS = (
    ('tab_switches', sa.Integer(), True),
    ('window_blurs', sa.Integer(), True),
    ('idle_seconds', sa.Integer(), True),
    ('copy_paste_count', sa.Integer(), True),
    ('face_present_pct', sa.Float(), True),
    ('gaze_score', sa.Float(), True),
    ('large_paste_detected', sa.Boolean(), True),
    ('typing_speed_avg', sa.Float(), True),
)


def upgrade():
    """Idempotently migrate focus_scores from legacy scalar columns to JSON `signals`."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if 'focus_scores' not in insp.get_table_names():
        return
    cols = {c['name'] for c in insp.get_columns('focus_scores')}
    if 'signals' not in cols:
        op.add_column('focus_scores', sa.Column('signals', sa.JSON(), nullable=True))
    for col_name, _, _ in _LEGACY_FOCUS_COLUMNS:
        if col_name in cols:
            op.drop_column('focus_scores', col_name)


def downgrade():
    """Idempotently restore legacy scalar columns on focus_scores and drop `signals`."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if 'focus_scores' not in insp.get_table_names():
        return
    cols = {c['name'] for c in insp.get_columns('focus_scores')}
    for col_name, col_type, nullable in _LEGACY_FOCUS_COLUMNS:
        if col_name not in cols:
            op.add_column('focus_scores', sa.Column(col_name, col_type, nullable=nullable))
    if 'signals' in cols:
        op.drop_column('focus_scores', 'signals')
