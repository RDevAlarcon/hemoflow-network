"""Institutional RBC overrides; global official thresholds remain unchanged."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0004_institutional_thresholds'
down_revision = '0003_logistics_audit'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'institutional_thresholds',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('institution_id', sa.Integer(), sa.ForeignKey('institutions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('blood_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False),
        sa.Column('minimum_stock', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.CheckConstraint('minimum_stock >= 0', name='ck_institutional_threshold_nonnegative'),
        sa.UniqueConstraint('institution_id', 'blood_group', name='uq_institutional_threshold_group'),
    )


def downgrade():
    op.drop_table('institutional_thresholds')
