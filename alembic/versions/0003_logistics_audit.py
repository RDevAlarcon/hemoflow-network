"""Metadatos logísticos aditivos; preserva auditorías históricas."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0003_logistics_audit'
down_revision = '0002_network_transfers'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('audit_events', 'unit_id', nullable=True)
    op.add_column('audit_events', sa.Column('logistics', JSONB(), nullable=True))


def downgrade():
    op.execute('DO $$ BEGIN IF EXISTS (SELECT 1 FROM audit_events WHERE unit_id IS NULL) THEN RAISE EXCEPTION \'No se permite eliminar auditorías logísticas históricas\'; END IF; END $$')
    op.drop_column('audit_events', 'logistics')
    op.alter_column('audit_events', 'unit_id', nullable=False)
