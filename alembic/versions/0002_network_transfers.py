from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '0002_network_transfers'
down_revision = '0001_foundations'
branch_labels=None
depends_on=None
def upgrade():
    op.execute("CREATE TYPE transfer_state AS ENUM ('SOLICITADA','RESERVADA','EN_TRANSITO','RECIBIDA','CANCELADA','EXPIRADA')")
    op.create_table(
        'network_transfers',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('transfer_id', sa.String(64), unique=True, nullable=False),
        sa.Column('request_id', sa.String(64), unique=True, nullable=False),
        sa.Column('source_institution_id', sa.Integer(), sa.ForeignKey('institutions.id'), nullable=False),
        sa.Column('destination_institution_id', sa.Integer(), sa.ForeignKey('institutions.id'), nullable=False),
        sa.Column('recipient_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False),
        sa.Column('component', postgresql.ENUM(name='blood_component', create_type=False), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('state', postgresql.ENUM(name='transfer_state', create_type=False), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('reserved_at', sa.DateTime(timezone=True)),
        sa.Column('dispatched_at', sa.DateTime(timezone=True)),
        sa.Column('received_at', sa.DateTime(timezone=True)),
        sa.Column('cancel_reason', sa.String(300)),
        sa.CheckConstraint('quantity > 0', 'ck_transfer_qty'),
        sa.CheckConstraint('source_institution_id <> destination_institution_id', 'ck_transfer_diff_institutions'),
    )
    op.create_table(
        'network_transfer_units',
        sa.Column('transfer_id', sa.Integer(), sa.ForeignKey('network_transfers.id'), primary_key=True),
        sa.Column('unit_id', sa.Integer(), sa.ForeignKey('blood_units.id'), primary_key=True, unique=True),
    )
def downgrade():
    op.drop_table('network_transfer_units')
    op.drop_table('network_transfers')
    op.execute('DROP TYPE transfer_state')
