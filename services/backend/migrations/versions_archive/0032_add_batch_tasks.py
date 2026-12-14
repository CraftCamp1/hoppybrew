"""replace batch_schedule with batch_tasks

Revision ID: 0032_add_batch_tasks
Revises: 0031_add_batch_schedule
Create Date: 2026-05-07
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import table, column, select
from datetime import datetime

revision = '0032_add_batch_tasks'
down_revision = '0031_add_batch_schedule'
branch_labels = None
depends_on = None

# Title and milestone_type for each old step key
STEP_META = {
    'prep':             ('Preparation Day',        False, None),
    'sanitation':       ('Sanitation & Cleaning',  False, None),
    'water_collection': ('Water Collection',       False, None),
    'brew_day':         ('Brew Day',               True,  'brew_day'),
    'cleanup':          ('Cleanup Day',            False, None),
    'dry_hop':          ('Dry Hop',                True,  'dry_hop'),
    'cold_crash':       ('Cold Crash',             True,  'cold_crash'),
    'keg_prep':         ('Kegging Prep',           False, None),
    'keg_day':          ('Kegging Day',            True,  'keg_day'),
    'conditioning':     ('Conditioning',           False, None),
    'ready':            ('Ready to Drink',         True,  'ready'),
}

STEP_ORDER = ['prep', 'sanitation', 'water_collection', 'brew_day', 'cleanup',
              'dry_hop', 'cold_crash', 'keg_prep', 'keg_day', 'conditioning', 'ready']


def upgrade():
    # 1. Create batch_tasks
    op.create_table(
        'batch_tasks',
        sa.Column('id',             sa.Integer(),     primary_key=True),
        sa.Column('batch_id',       sa.Integer(),     sa.ForeignKey('batches.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title',          sa.String(255),   nullable=False),
        sa.Column('is_milestone',   sa.Boolean(),     nullable=False, server_default='false'),
        sa.Column('milestone_type', sa.String(50),    nullable=True),
        sa.Column('scheduled_date', sa.Date(),        nullable=True),
        sa.Column('duration_days',  sa.Float(),       nullable=True),
        sa.Column('completed_at',   sa.DateTime(),    nullable=True),
        sa.Column('notes',          sa.String(500),   nullable=True),
        sa.Column('sort_order',     sa.Integer(),     nullable=False, server_default='0'),
        sa.Column('created_at',     sa.DateTime(),    nullable=True),
        sa.Column('updated_at',     sa.DateTime(),    nullable=True),
    )
    op.create_index('ix_batch_tasks_batch_id', 'batch_tasks', ['batch_id'])

    # 2. Migrate existing batch_schedule rows → batch_tasks
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, batch_id, step, scheduled_date, completed_date, notes FROM batch_schedule")
    ).fetchall()

    for row in rows:
        step = row[2]
        title, is_milestone, milestone_type = STEP_META.get(step, (step, False, None))
        sort_order = STEP_ORDER.index(step) if step in STEP_ORDER else 99
        completed_at = None
        if row[4]:  # completed_date
            completed_at = datetime.combine(row[4], datetime.min.time())

        connection.execute(
            sa.text(
                "INSERT INTO batch_tasks (batch_id, title, is_milestone, milestone_type, "
                "scheduled_date, completed_at, notes, sort_order, created_at, updated_at) "
                "VALUES (:batch_id, :title, :is_milestone, :milestone_type, "
                ":scheduled_date, :completed_at, :notes, :sort_order, :now, :now)"
            ),
            {
                "batch_id": row[1],
                "title": title,
                "is_milestone": is_milestone,
                "milestone_type": milestone_type,
                "scheduled_date": row[3],
                "completed_at": completed_at,
                "notes": row[5],
                "sort_order": sort_order,
                "now": datetime.now(),
            }
        )

    # 3. Drop the old table
    op.drop_table('batch_schedule')


def downgrade():
    op.create_table(
        'batch_schedule',
        sa.Column('id',             sa.Integer(),  primary_key=True),
        sa.Column('batch_id',       sa.Integer(),  nullable=False),
        sa.Column('step',           sa.String(50), nullable=False),
        sa.Column('scheduled_date', sa.Date(),     nullable=True),
        sa.Column('completed_date', sa.Date(),     nullable=True),
        sa.Column('notes',          sa.String(500), nullable=True),
        sa.Column('created_at',     sa.DateTime(), nullable=True),
        sa.Column('updated_at',     sa.DateTime(), nullable=True),
    )
    op.drop_table('batch_tasks')
