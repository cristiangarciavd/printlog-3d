"""Initial schema: users, printers, filaments, print_jobs (spec §3.1).

Revision ID: 0001
Revises:
Create Date: 2026-12-03 21:13:59.104923

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from printlog.models.types import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('filaments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('brand', sa.String(length=100), nullable=False),
    sa.Column('material', sa.String(length=50), nullable=False),
    sa.Column('color', sa.String(length=50), nullable=False),
    sa.Column('price_per_kg', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('printers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('power_watts', sa.Integer(), nullable=False),
    sa.Column('wear_cost_per_hour', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=50), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('created_at', UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )
    op.create_table('print_jobs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('part_name', sa.String(length=150), nullable=False),
    sa.Column('printer_id', sa.Integer(), nullable=False),
    sa.Column('filament_id', sa.Integer(), nullable=False),
    sa.Column('grams_used', sa.Numeric(precision=10, scale=1), nullable=False),
    sa.Column('print_time_minutes', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('failure_reason', sa.Text(), nullable=True),
    sa.Column('image_path', sa.String(length=255), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('printed_at', UTCDateTime(), nullable=False),
    sa.Column('printer_name_snapshot', sa.String(length=100), nullable=False),
    sa.Column('filament_label_snapshot', sa.String(length=210), nullable=False),
    sa.Column('filament_price_kg_snapshot', sa.Integer(), nullable=False),
    sa.Column('printer_power_watts_snapshot', sa.Integer(), nullable=False),
    sa.Column('printer_wear_per_hour_snapshot', sa.Integer(), nullable=False),
    sa.Column('kwh_cost_snapshot', sa.Integer(), nullable=False),
    sa.Column('production_cost', sa.Integer(), nullable=False),
    sa.Column('price_2x', sa.Integer(), nullable=True),
    sa.Column('price_3x', sa.Integer(), nullable=True),
    sa.Column('price_4x', sa.Integer(), nullable=True),
    sa.Column('created_at', UTCDateTime(), nullable=False),
    sa.Column('updated_at', UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['filament_id'], ['filaments.id'], ),
    sa.ForeignKeyConstraint(['printer_id'], ['printers.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )


def downgrade() -> None:
    op.drop_table('print_jobs')
    op.drop_table('users')
    op.drop_table('printers')
    op.drop_table('filaments')
