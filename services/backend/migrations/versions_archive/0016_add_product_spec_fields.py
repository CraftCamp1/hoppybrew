"""Add product specification fields for supplier products.

Revision ID: 0016_add_product_spec_fields
Revises: 0015_inv_to_ledger
Create Date: 2025-01-14

Adds fields for:
- alpha_acid: For hops - percentage like 12.5
- harvest_year: For hops - year like 2024
- ebc_color: For malts - color range like "3-4.2"
- description: Full product description text
- package_size_value: Numeric value for comparison (100 for "100g")
- price_per_unit: Calculated price per gram/kg for comparison
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0016_add_product_spec_fields'
down_revision = '0015_inv_to_ledger'
branch_labels = None
depends_on = None


def upgrade():
    # Add hop/ingredient specification fields
    op.add_column('supplier_products',
                  sa.Column('alpha_acid', sa.Numeric(5, 2), nullable=True,
                            comment='Alpha acid percentage for hops (e.g., 12.5 = 12.5%)'))

    op.add_column('supplier_products',
                  sa.Column('harvest_year', sa.Integer(), nullable=True,
                            comment='Harvest year for hops (e.g., 2024)'))

    op.add_column('supplier_products',
                  sa.Column('ebc_color', sa.String(20), nullable=True,
                            comment='EBC color value/range for malts (e.g., "3-4.2")'))

    op.add_column('supplier_products',
                  sa.Column('description', sa.Text(), nullable=True,
                            comment='Full product description from supplier'))

    # Add normalized package/price comparison fields
    op.add_column('supplier_products',
                  sa.Column('package_size_value', sa.Numeric(10, 3), nullable=True,
                            comment='Numeric package size value (100 for "100g")'))

    op.add_column('supplier_products',
                  sa.Column('price_per_unit', sa.Numeric(10, 4), nullable=True,
                            comment='Calculated price per gram/kg for comparison'))

    # Add indexes for filtering
    op.create_index('ix_supplier_products_alpha_acid',
                    'supplier_products', ['alpha_acid'])
    op.create_index('ix_supplier_products_harvest_year',
                    'supplier_products', ['harvest_year'])
    op.create_index('ix_supplier_products_price_per_unit',
                    'supplier_products', ['price_per_unit'])


def downgrade():
    # Drop indexes
    op.drop_index('ix_supplier_products_price_per_unit',
                  table_name='supplier_products')
    op.drop_index('ix_supplier_products_harvest_year',
                  table_name='supplier_products')
    op.drop_index('ix_supplier_products_alpha_acid',
                  table_name='supplier_products')

    # Drop columns
    op.drop_column('supplier_products', 'price_per_unit')
    op.drop_column('supplier_products', 'package_size_value')
    op.drop_column('supplier_products', 'description')
    op.drop_column('supplier_products', 'ebc_color')
    op.drop_column('supplier_products', 'harvest_year')
    op.drop_column('supplier_products', 'alpha_acid')
