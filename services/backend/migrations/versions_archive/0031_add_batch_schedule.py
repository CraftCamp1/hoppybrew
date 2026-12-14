"""add batch_schedule table

Revision ID: 0031_add_batch_schedule
Revises: 0030_add_order_attachments
Create Date: 2026-05-07
"""
from alembic import op
import sqlalchemy as sa

revision = '0031_add_batch_schedule'
down_revision = '0030_add_order_attachments'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'batch_schedule',
        sa.Column('id',             sa.Integer(),     primary_key=True),
        sa.Column('batch_id',       sa.Integer(),     sa.ForeignKey('batches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('step',           sa.String(50),    nullable=False),
        sa.Column('scheduled_date', sa.Date(),        nullable=True),
        sa.Column('completed_date', sa.Date(),        nullable=True),
        sa.Column('notes',          sa.String(500),   nullable=True),
        sa.Column('created_at',     sa.DateTime(),    nullable=True),
        sa.Column('updated_at',     sa.DateTime(),    nullable=True),
    )
    op.create_index('ix_batch_schedule_batch_id', 'batch_schedule', ['batch_id'])
    op.create_unique_constraint('uq_batch_schedule_batch_step', 'batch_schedule', ['batch_id', 'step'])


def downgrade():
    op.drop_table('batch_schedule')
