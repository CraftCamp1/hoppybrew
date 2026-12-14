"""Add ingredient_sourcing JSON to batches and preferred_label to supplier_products

Revision ID: 0034_add_batch_ingredient_sourcing
Revises: 0033_add_task_parent_id
Create Date: 2026-05-08
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0034_ingredient_sourcing'
down_revision = '0033_add_task_parent_id'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('batches', sa.Column('ingredient_sourcing', sa.JSON(), nullable=True))


def downgrade():
    op.drop_column('batches', 'ingredient_sourcing')
