"""add parent_id to batch_tasks for sub-task support

Revision ID: 0033_add_task_parent_id
Revises: ec2bebd571de
Branch labels: None
Depends on: None
"""
from alembic import op
import sqlalchemy as sa

revision = '0033_add_task_parent_id'
down_revision = '0032_add_batch_tasks'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'batch_tasks',
        sa.Column(
            'parent_id',
            sa.Integer(),
            sa.ForeignKey('batch_tasks.id', ondelete='CASCADE'),
            nullable=True,
        ),
    )
    op.create_index('ix_batch_tasks_parent_id', 'batch_tasks', ['parent_id'])


def downgrade():
    op.drop_index('ix_batch_tasks_parent_id', table_name='batch_tasks')
    op.drop_column('batch_tasks', 'parent_id')
