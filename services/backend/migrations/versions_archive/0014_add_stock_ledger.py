"""Add stock ledger tables

Revision ID: 0014_add_stock_ledger
Revises: 0013_add_ingredient_substitutes
Create Date: 2024-12-17

This migration adds the transaction-based inventory management system:
- stock_items: Master list of trackable items
- stock_transactions: Ledger of all stock movements
- wanted_items: Shopping list / wishlist
- cost_analysis_summary: Pre-computed cost analytics
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0014_add_stock_ledger'
down_revision = '0013_add_ingredient_substitutes'
branch_labels = None
depends_on = None


def upgrade():
    # ==========================================================================
    # stock_items - Master record for trackable items
    # ==========================================================================
    op.create_table(
        'stock_items',
        sa.Column('id', sa.Integer(), nullable=False),

        # Links to product catalog
        sa.Column('product_id', sa.Integer(), nullable=True),

        # Links to library specs
        sa.Column('library_fermentable_id', sa.Integer(), nullable=True),
        sa.Column('library_hop_id', sa.Integer(), nullable=True),
        sa.Column('library_yeast_id', sa.Integer(), nullable=True),
        sa.Column('library_misc_id', sa.Integer(), nullable=True),

        # Item identification
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('subcategory', sa.String(100), nullable=True),
        sa.Column('default_unit', sa.String(20),
                  nullable=False, server_default='g'),

        # Reorder settings
        sa.Column('reorder_point', sa.Float(), nullable=True),
        sa.Column('reorder_quantity', sa.Float(), nullable=True),
        sa.Column('preferred_supplier_id', sa.Integer(), nullable=True),

        # Storage
        sa.Column('storage_location', sa.String(100), nullable=True),
        sa.Column('storage_notes', sa.Text(), nullable=True),

        # Status
        sa.Column('is_active', sa.Boolean(), server_default='true'),

        # Metadata
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.func.now(), onupdate=sa.func.now()),

        # Primary key
        sa.PrimaryKeyConstraint('id')
    )

    # Foreign keys for stock_items
    op.create_foreign_key('fk_stock_items_product', 'stock_items', 'supplier_products', [
                          'product_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_items_lib_fermentable', 'stock_items', 'library_fermentables', [
                          'library_fermentable_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_items_lib_hop', 'stock_items', 'library_hops', [
                          'library_hop_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_items_lib_yeast', 'stock_items', 'library_yeasts', [
                          'library_yeast_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_items_lib_misc', 'stock_items', 'library_miscs', [
                          'library_misc_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_items_supplier', 'stock_items', 'scraping_suppliers', [
                          'preferred_supplier_id'], ['id'], ondelete='SET NULL')

    # Indexes for stock_items
    op.create_index('ix_stock_items_id', 'stock_items', ['id'])
    op.create_index('ix_stock_items_name', 'stock_items', ['name'])
    op.create_index('ix_stock_items_category', 'stock_items', ['category'])
    op.create_index('ix_stock_items_product_id', 'stock_items', ['product_id'])
    op.create_index('ix_stock_items_category_name',
                    'stock_items', ['category', 'name'])

    # ==========================================================================
    # wanted_items - Shopping list / wishlist (created before stock_transactions
    # because stock_transactions references it)
    # ==========================================================================
    op.create_table(
        'wanted_items',
        sa.Column('id', sa.Integer(), nullable=False),

        # What to buy
        sa.Column('product_id', sa.Integer(), nullable=True),
        sa.Column('stock_item_id', sa.Integer(), nullable=True),
        sa.Column('custom_name', sa.String(255), nullable=True),
        sa.Column('category', sa.String(50), nullable=True),

        # Quantity
        sa.Column('quantity', sa.Float(), nullable=False, server_default='1'),
        sa.Column('unit', sa.String(20), nullable=True),

        # Priority
        sa.Column('priority', sa.String(20), server_default='normal'),

        # Reason
        sa.Column('reason', sa.String(255), nullable=True),
        sa.Column('recipe_id', sa.Integer(), nullable=True),

        # Price comparison
        sa.Column('price_notes', sa.Text(), nullable=True),
        sa.Column('estimated_cost', sa.Numeric(10, 2), nullable=True),

        # Status
        sa.Column('status', sa.String(20), server_default='wanted'),

        # Order tracking
        sa.Column('ordered_at', sa.DateTime(), nullable=True),
        sa.Column('ordered_from_supplier_id', sa.Integer(), nullable=True),
        sa.Column('order_reference', sa.String(100), nullable=True),
        sa.Column('order_cost', sa.Numeric(10, 2), nullable=True),

        # Shipping
        sa.Column('shipped_at', sa.DateTime(), nullable=True),
        sa.Column('tracking_number', sa.String(100), nullable=True),
        sa.Column('expected_delivery', sa.Date(), nullable=True),

        # Received
        sa.Column('received_at', sa.DateTime(), nullable=True),
        sa.Column('received_quantity', sa.Float(), nullable=True),

        # Metadata
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.func.now(), onupdate=sa.func.now()),

        sa.PrimaryKeyConstraint('id')
    )

    # Foreign keys for wanted_items
    op.create_foreign_key('fk_wanted_items_product', 'wanted_items', 'supplier_products', [
                          'product_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_wanted_items_stock_item', 'wanted_items', 'stock_items', [
                          'stock_item_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_wanted_items_recipe', 'wanted_items', 'recipes', [
                          'recipe_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_wanted_items_supplier', 'wanted_items', 'scraping_suppliers', [
                          'ordered_from_supplier_id'], ['id'], ondelete='SET NULL')

    # Indexes for wanted_items
    op.create_index('ix_wanted_items_id', 'wanted_items', ['id'])
    op.create_index('ix_wanted_items_product_id',
                    'wanted_items', ['product_id'])
    op.create_index('ix_wanted_items_status', 'wanted_items', ['status'])
    op.create_index('ix_wanted_items_priority_status',
                    'wanted_items', ['priority', 'status'])

    # ==========================================================================
    # stock_transactions - The ledger
    # ==========================================================================
    op.create_table(
        'stock_transactions',
        sa.Column('id', sa.Integer(), nullable=False),

        # What item
        sa.Column('stock_item_id', sa.Integer(), nullable=False),

        # Transaction details
        sa.Column('transaction_type', sa.String(30), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(20), nullable=False),

        # Cost tracking
        sa.Column('unit_cost', sa.Numeric(10, 4), nullable=True),
        sa.Column('total_cost', sa.Numeric(10, 2), nullable=True),
        sa.Column('currency', sa.String(3), server_default='EUR'),

        # Source/destination
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        sa.Column('supplier_name', sa.String(255), nullable=True),
        sa.Column('batch_id', sa.Integer(), nullable=True),

        # Lot tracking
        sa.Column('lot_number', sa.String(100), nullable=True),
        sa.Column('expiry_date', sa.Date(), nullable=True),
        sa.Column('manufacture_date', sa.Date(), nullable=True),

        # Order tracking
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('order_reference', sa.String(100), nullable=True),

        # Location
        sa.Column('location', sa.String(100), nullable=True),

        # Metadata
        sa.Column('transaction_date', sa.DateTime(),
                  nullable=False, server_default=sa.func.now()),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('created_by', sa.String(100), nullable=True),

        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "transaction_type IN ('purchase', 'use', 'sample', 'waste', 'adjust_up', 'adjust_down', 'transfer_in', 'transfer_out', 'return', 'gift_in', 'gift_out')",
            name='ck_transaction_type'
        )
    )

    # Foreign keys for stock_transactions
    op.create_foreign_key('fk_stock_trans_item', 'stock_transactions', 'stock_items', [
                          'stock_item_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('fk_stock_trans_supplier', 'stock_transactions',
                          'scraping_suppliers', ['supplier_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_trans_batch', 'stock_transactions', 'batches', [
                          'batch_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_stock_trans_order', 'stock_transactions', 'wanted_items', [
                          'order_id'], ['id'], ondelete='SET NULL')

    # Indexes for stock_transactions
    op.create_index('ix_stock_transactions_id', 'stock_transactions', ['id'])
    op.create_index('ix_stock_transactions_item',
                    'stock_transactions', ['stock_item_id'])
    op.create_index('ix_stock_transactions_type',
                    'stock_transactions', ['transaction_type'])
    op.create_index('ix_stock_transactions_batch',
                    'stock_transactions', ['batch_id'])
    op.create_index('ix_stock_transactions_item_date', 'stock_transactions', [
                    'stock_item_id', 'transaction_date'])
    op.create_index('ix_stock_transactions_type_date', 'stock_transactions', [
                    'transaction_type', 'transaction_date'])
    op.create_index('ix_stock_transactions_lot', 'stock_transactions', [
                    'stock_item_id', 'lot_number'])

    # ==========================================================================
    # cost_analysis_summary - Pre-computed analytics
    # ==========================================================================
    op.create_table(
        'cost_analysis_summary',
        sa.Column('id', sa.Integer(), nullable=False),

        # Time period
        sa.Column('period_type', sa.String(20), nullable=False),
        sa.Column('period_start', sa.Date(), nullable=False),
        sa.Column('period_end', sa.Date(), nullable=False),

        # Category
        sa.Column('category', sa.String(50), nullable=True),

        # Metrics
        sa.Column('total_purchases', sa.Numeric(12, 2), server_default='0'),
        sa.Column('total_items_purchased', sa.Integer(), server_default='0'),
        sa.Column('total_batches', sa.Integer(), server_default='0'),
        sa.Column('cost_per_batch_avg', sa.Numeric(10, 2), nullable=True),

        # Top items (JSON)
        sa.Column('top_items_by_cost', sa.Text(), nullable=True),
        sa.Column('top_items_by_quantity', sa.Text(), nullable=True),

        # Computed at
        sa.Column('computed_at', sa.DateTime(), server_default=sa.func.now()),

        sa.PrimaryKeyConstraint('id')
    )

    # Indexes for cost_analysis_summary
    op.create_index('ix_cost_analysis_period', 'cost_analysis_summary', [
                    'period_type', 'period_start'])
    op.create_index('ix_cost_analysis_category',
                    'cost_analysis_summary', ['category', 'period_start'])


def downgrade():
    # Drop tables in reverse order (respecting foreign keys)
    op.drop_table('cost_analysis_summary')
    op.drop_table('stock_transactions')
    op.drop_table('wanted_items')
    op.drop_table('stock_items')
