"""add_gps_tracking_system

Revision ID: e9f1a2b3c4d5
Revises: d8e3f01b2c4a
Create Date: 2026-11-27 22:40:00.000000+00:00

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9f1a2b3c4d5'
down_revision: Union[str, None] = 'd8e3f01b2c4a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Product GPS opt-in & home location columns
    op.add_column('products', sa.Column('gps_tracking_enabled', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('products', sa.Column('gps_tracker_id', sa.String(length=64), nullable=True))
    op.add_column('products', sa.Column('gps_home_lat', sa.Numeric(precision=9, scale=6), nullable=True))
    op.add_column('products', sa.Column('gps_home_lng', sa.Numeric(precision=9, scale=6), nullable=True))
    op.add_column('products', sa.Column('gps_geofence_radius_km', sa.Numeric(precision=6, scale=2), server_default='25.0', nullable=False))

    # 2. Booking GPS fee snapshot columns (extra 7% owner system fee)
    op.add_column('bookings', sa.Column('gps_tracking_enabled', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('bookings', sa.Column('gps_fee_rate', sa.Numeric(precision=5, scale=2), server_default='0.0', nullable=False))
    op.add_column('bookings', sa.Column('gps_fee_amount', sa.Numeric(precision=10, scale=2), server_default='0.0', nullable=False))

    # 3. gps_tracking_sessions table
    op.create_table(
        'gps_tracking_sessions',
        sa.Column('booking_id', sa.UUID(), nullable=False),
        sa.Column('product_id', sa.UUID(), nullable=False),
        sa.Column('owner_id', sa.UUID(), nullable=False),
        sa.Column('tracker_id', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('simulation_scenario', sa.String(length=30), nullable=False),
        sa.Column('simulation_speed', sa.Integer(), nullable=False),
        sa.Column('origin_lat', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('origin_lng', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('geofence_radius_km', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('current_lat', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('current_lng', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('speed_kmh', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('heading_deg', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('battery_pct', sa.Integer(), nullable=False),
        sa.Column('signal_strength', sa.String(length=20), nullable=False),
        sa.Column('is_outside_geofence', sa.Boolean(), nullable=False),
        sa.Column('total_distance_km', sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column('route_waypoints', sa.JSON(), nullable=False),
        sa.Column('waypoint_index', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_ping_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_log_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_gps_tracking_sessions_booking_id'), 'gps_tracking_sessions', ['booking_id'], unique=True)
    op.create_index(op.f('ix_gps_tracking_sessions_owner_id'), 'gps_tracking_sessions', ['owner_id'], unique=False)
    op.create_index(op.f('ix_gps_tracking_sessions_product_id'), 'gps_tracking_sessions', ['product_id'], unique=False)
    op.create_index(op.f('ix_gps_tracking_sessions_status'), 'gps_tracking_sessions', ['status'], unique=False)

    # 4. gps_telemetry_logs table
    op.create_table(
        'gps_telemetry_logs',
        sa.Column('session_id', sa.UUID(), nullable=False),
        sa.Column('booking_id', sa.UUID(), nullable=False),
        sa.Column('latitude', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('longitude', sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column('speed_kmh', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('heading_deg', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('battery_pct', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.String(length=30), nullable=False),
        sa.Column('is_outside_geofence', sa.Boolean(), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['session_id'], ['gps_tracking_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_gps_telemetry_logs_booking_id'), 'gps_telemetry_logs', ['booking_id'], unique=False)
    op.create_index(op.f('ix_gps_telemetry_logs_recorded_at'), 'gps_telemetry_logs', ['recorded_at'], unique=False)
    op.create_index(op.f('ix_gps_telemetry_logs_session_id'), 'gps_telemetry_logs', ['session_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_gps_telemetry_logs_session_id'), table_name='gps_telemetry_logs')
    op.drop_index(op.f('ix_gps_telemetry_logs_recorded_at'), table_name='gps_telemetry_logs')
    op.drop_index(op.f('ix_gps_telemetry_logs_booking_id'), table_name='gps_telemetry_logs')
    op.drop_table('gps_telemetry_logs')

    op.drop_index(op.f('ix_gps_tracking_sessions_status'), table_name='gps_tracking_sessions')
    op.drop_index(op.f('ix_gps_tracking_sessions_product_id'), table_name='gps_tracking_sessions')
    op.drop_index(op.f('ix_gps_tracking_sessions_owner_id'), table_name='gps_tracking_sessions')
    op.drop_index(op.f('ix_gps_tracking_sessions_booking_id'), table_name='gps_tracking_sessions')
    op.drop_table('gps_tracking_sessions')

    op.drop_column('bookings', 'gps_fee_amount')
    op.drop_column('bookings', 'gps_fee_rate')
    op.drop_column('bookings', 'gps_tracking_enabled')

    op.drop_column('products', 'gps_geofence_radius_km')
    op.drop_column('products', 'gps_home_lng')
    op.drop_column('products', 'gps_home_lat')
    op.drop_column('products', 'gps_tracker_id')
    op.drop_column('products', 'gps_tracking_enabled')
