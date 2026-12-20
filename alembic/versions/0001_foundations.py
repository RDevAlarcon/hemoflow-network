from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_foundations"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.execute("CREATE TYPE blood_group AS ENUM ('O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+')")
    op.execute("CREATE TYPE blood_component AS ENUM ('globulos_rojos', 'plaquetas', 'plasma')")
    op.execute("CREATE TYPE unit_state AS ENUM ('disponible', 'reservada', 'transfundida', 'descartada')")
    op.create_table('institutions', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('code', sa.String(32), nullable=False, unique=True), sa.Column('name', sa.String(200), nullable=False), sa.Column('region_code', sa.String(16)), sa.Column('commune_code', sa.String(16)), sa.Column('health_service_code', sa.String(16)), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.create_table('blood_units', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('unit_id', sa.String(64), nullable=False, unique=True), sa.Column('owner_institution_id', sa.Integer(), sa.ForeignKey('institutions.id'), nullable=False), sa.Column('blood_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False), sa.Column('component', postgresql.ENUM(name='blood_component', create_type=False), nullable=False), sa.Column('extraction_date', sa.Date(), nullable=False), sa.Column('expiration_date', sa.Date(), nullable=False), sa.Column('state', postgresql.ENUM(name='unit_state', create_type=False), nullable=False), sa.Column('reservation_at', sa.DateTime(timezone=True)), sa.Column('reservation_date_known', sa.Boolean(), nullable=False, server_default=sa.text('true')), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False), sa.CheckConstraint('expiration_date >= extraction_date', name='ck_unit_dates'))
    op.create_index('ix_units_inventory', 'blood_units', ['owner_institution_id', 'component', 'blood_group', 'state', 'expiration_date'])
    op.create_table('blood_requests', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('request_id', sa.String(64), nullable=False, unique=True), sa.Column('requesting_institution_id', sa.Integer(), sa.ForeignKey('institutions.id'), nullable=False), sa.Column('patient_id', sa.String(128), nullable=False), sa.Column('identifier_type', sa.Integer(), nullable=False), sa.Column('recipient_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False), sa.Column('component', postgresql.ENUM(name='blood_component', create_type=False), nullable=False), sa.Column('quantity', sa.Integer(), nullable=False), sa.Column('functional_fingerprint', sa.String(64), nullable=False), sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False), sa.CheckConstraint('quantity > 0', name='ck_request_positive_quantity'))
    op.create_table('reservations', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('request_id', sa.Integer(), sa.ForeignKey('blood_requests.id'), nullable=False), sa.Column('unit_id', sa.Integer(), sa.ForeignKey('blood_units.id'), nullable=False, unique=True), sa.Column('reserved_at', sa.DateTime(timezone=True)), sa.Column('released_at', sa.DateTime(timezone=True)), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.create_table('transfusions', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('reservation_id', sa.Integer(), sa.ForeignKey('reservations.id'), nullable=False, unique=True), sa.Column('transfused_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('donors', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('donor_id', sa.String(64), nullable=False, unique=True), sa.Column('blood_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False), sa.Column('last_donation_date', sa.Date(), nullable=False), sa.Column('deferred', sa.Boolean(), nullable=False))
    op.create_table('thresholds', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('component', postgresql.ENUM(name='blood_component', create_type=False), nullable=False), sa.Column('blood_group', postgresql.ENUM(name='blood_group', create_type=False), nullable=False), sa.Column('minimum_stock', sa.Integer(), nullable=False), sa.UniqueConstraint('component', 'blood_group'))
    op.create_table('audit_events', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('unit_id', sa.Integer(), sa.ForeignKey('blood_units.id'), nullable=False), sa.Column('previous_state', postgresql.ENUM(name='unit_state', create_type=False)), sa.Column('new_state', postgresql.ENUM(name='unit_state', create_type=False), nullable=False), sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False), sa.Column('reason', sa.String(300), nullable=False), sa.Column('request_id', sa.String(64)), sa.Column('institution_id', sa.Integer(), sa.ForeignKey('institutions.id')), sa.Column('source', sa.String(80), nullable=False))
    op.create_table('catalog_entries', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('catalog', sa.String(80), nullable=False), sa.Column('code', sa.String(32), nullable=False), sa.Column('label', sa.String(300), nullable=False), sa.UniqueConstraint('catalog', 'code'))
    op.create_table('idempotency_keys', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('request_id', sa.String(64), nullable=False, unique=True), sa.Column('functional_fingerprint', sa.String(64), nullable=False), sa.Column('response_status', sa.Integer()), sa.Column('response_body', sa.Text()), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))

def downgrade():
    for table in ['idempotency_keys','catalog_entries','audit_events','thresholds','donors','transfusions','reservations','blood_requests','blood_units','institutions']:
        op.drop_table(table)
    op.execute('DROP TYPE unit_state')
    op.execute('DROP TYPE blood_component')
    op.execute('DROP TYPE blood_group')
