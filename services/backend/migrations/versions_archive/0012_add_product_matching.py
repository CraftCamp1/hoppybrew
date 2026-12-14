"""Add product matching fields

Revision ID: 0012
Revises: 0011
Create Date: 2025-01-14

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade():
    # Add new matching fields to supplier_products
    op.add_column('supplier_products', sa.Column(
        'matched_item_type', sa.String(length=50), nullable=True))
    op.add_column('supplier_products', sa.Column(
        'matched_item_id', sa.Integer(), nullable=True))
    op.add_column('supplier_products', sa.Column(
        'matched_at', sa.DateTime(), nullable=True))

    # Rename product_name to name for consistency
    op.alter_column('supplier_products', 'product_name',
                    new_column_name='name')

    # Create indexes for better query performance
    op.create_index(op.f('ix_supplier_products_matched_item_type'),
                    'supplier_products', ['matched_item_type'], unique=False)
    op.create_index(op.f('ix_supplier_products_match_confidence'),
                    'supplier_products', ['match_confidence'], unique=False)


def downgrade():
    # Remove indexes
    op.drop_index(op.f('ix_supplier_products_match_confidence'),
                  table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_matched_item_type'),
                  table_name='supplier_products')

    # Rename name back to product_name
    op.alter_column('supplier_products', 'name',
                    new_column_name='product_name')

    # Remove new columns
    op.drop_column('supplier_products', 'matched_at')
    op.drop_column('supplier_products', 'matched_item_id')
    op.drop_column('supplier_products', 'matched_item_type')
