"""Add order_attachments table for purchase order file storage.

Revision ID: 0030_add_order_attachments
Revises: 0029_recipe_stock_links
Create Date: 2026-05-07
"""

from alembic import op
import sqlalchemy as sa

revision = '0030_add_order_attachments'
down_revision = '0029_recipe_stock_links'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'order_attachments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_reference', sa.String(100), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('stored_filename', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(512), nullable=False),
        sa.Column('mime_type', sa.String(100), nullable=True),
        sa.Column('file_size', sa.BigInteger(), nullable=True),
        sa.Column('category', sa.String(50), nullable=True),
        sa.Column('description', sa.String(500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_order_attachments_id', 'order_attachments', ['id'])
    op.create_index('ix_order_attachments_order_reference', 'order_attachments', ['order_reference'])


def downgrade():
    op.drop_index('ix_order_attachments_order_reference', table_name='order_attachments')
    op.drop_index('ix_order_attachments_id', table_name='order_attachments')
    op.drop_table('order_attachments')
