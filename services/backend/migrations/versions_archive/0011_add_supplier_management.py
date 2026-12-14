"""Add supplier management models for web scraping

Revision ID: 0009
Revises: 0008
Create Date: 2025-12-14 22:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0011'
down_revision = '0009_add_ingredient_library'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create suppliers table
    op.create_table(
        'scraping_suppliers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('website_url', sa.String(length=500), nullable=False),
        sa.Column('country_code', sa.String(length=3), nullable=False),
        sa.Column('currency', sa.String(length=3),
                  nullable=False, server_default='EUR'),
        sa.Column('contact_email', sa.String(length=255), nullable=True),
        sa.Column('contact_phone', sa.String(length=50), nullable=True),
        sa.Column('is_active', sa.Boolean(),
                  nullable=False, server_default='true'),
        sa.Column('last_scraped_at', sa.DateTime(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scraping_suppliers_id'), 'scraping_suppliers', ['id'], unique=False)
    op.create_index(op.f('ix_scraping_suppliers_name'),
                    'scraping_suppliers', ['name'], unique=True)

    # Create scraper_configurations table
    op.create_table(
        'scraper_configurations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('supplier_id', sa.Integer(), nullable=False),
        sa.Column('scraper_type', sa.String(length=100), nullable=False),
        sa.Column('base_url', sa.String(length=500), nullable=False),
        sa.Column('selectors', postgresql.JSON(
            astext_type=sa.Text()), nullable=False),
        sa.Column('pagination_config', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('rate_limit_seconds', sa.Integer(),
                  nullable=False, server_default='3'),
        sa.Column('request_headers', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('include_categories', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('exclude_categories', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('is_active', sa.Boolean(),
                  nullable=False, server_default='true'),
        sa.Column('last_validated_at', sa.DateTime(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(
            ['supplier_id'], ['scraping_suppliers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scraper_configurations_id'),
                    'scraper_configurations', ['id'], unique=False)
    op.create_index(op.f('ix_scraper_configurations_supplier_id'),
                    'scraper_configurations', ['supplier_id'], unique=True)

    # Create supplier_products table
    op.create_table(
        'supplier_products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('supplier_id', sa.Integer(), nullable=False),
        sa.Column('external_product_id', sa.String(length=255), nullable=True),
        sa.Column('product_url', sa.String(length=1000), nullable=False),
        sa.Column('library_fermentable_id', sa.Integer(), nullable=True),
        sa.Column('library_hop_id', sa.Integer(), nullable=True),
        sa.Column('library_yeast_id', sa.Integer(), nullable=True),
        sa.Column('product_name', sa.String(length=500), nullable=False),
        sa.Column('manufacturer', sa.String(length=255), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('currency', sa.String(length=3),
                  nullable=False, server_default='EUR'),
        sa.Column('package_size', sa.String(length=50), nullable=True),
        sa.Column('package_unit', sa.String(length=20), nullable=True),
        sa.Column('in_stock', sa.Boolean(),
                  nullable=False, server_default='true'),
        sa.Column('stock_quantity', sa.Integer(), nullable=True),
        sa.Column('product_data', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('image_url', sa.String(length=1000), nullable=True),
        sa.Column('image_local_path', sa.String(length=500), nullable=True),
        sa.Column('match_confidence', sa.Numeric(
            precision=5, scale=2), nullable=True),
        sa.Column('match_status', sa.String(length=50),
                  nullable=False, server_default='pending'),
        sa.Column('manually_reviewed', sa.Boolean(),
                  nullable=False, server_default='false'),
        sa.Column('first_seen_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('disappeared_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['library_fermentable_id'], [
                                'library_fermentables.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_hop_id'], [
                                'library_hops.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_yeast_id'], [
                                'library_yeasts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(
            ['supplier_id'], ['scraping_suppliers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_supplier_products_id'),
                    'supplier_products', ['id'], unique=False)
    op.create_index(op.f('ix_supplier_products_supplier_id'),
                    'supplier_products', ['supplier_id'], unique=False)
    op.create_index(op.f('ix_supplier_products_library_fermentable_id'),
                    'supplier_products', ['library_fermentable_id'], unique=False)
    op.create_index(op.f('ix_supplier_products_library_hop_id'),
                    'supplier_products', ['library_hop_id'], unique=False)
    op.create_index(op.f('ix_supplier_products_library_yeast_id'),
                    'supplier_products', ['library_yeast_id'], unique=False)

    # Create scraper_logs table
    op.create_table(
        'scraper_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('supplier_id', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('duration_seconds', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('products_found', sa.Integer(),
                  nullable=False, server_default='0'),
        sa.Column('products_created', sa.Integer(),
                  nullable=False, server_default='0'),
        sa.Column('products_updated', sa.Integer(),
                  nullable=False, server_default='0'),
        sa.Column('products_unchanged', sa.Integer(),
                  nullable=False, server_default='0'),
        sa.Column('products_disappeared', sa.Integer(),
                  nullable=False, server_default='0'),
        sa.Column('errors', postgresql.JSON(
            astext_type=sa.Text()), nullable=True),
        sa.Column('log_message', sa.Text(), nullable=True),
        sa.Column('triggered_by', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(
            ['supplier_id'], ['scraping_suppliers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scraper_logs_id'),
                    'scraper_logs', ['id'], unique=False)
    op.create_index(op.f('ix_scraper_logs_supplier_id'),
                    'scraper_logs', ['supplier_id'], unique=False)
    op.create_index(op.f('ix_scraper_logs_started_at'),
                    'scraper_logs', ['started_at'], unique=False)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_index(op.f('ix_scraper_logs_started_at'),
                  table_name='scraper_logs')
    op.drop_index(op.f('ix_scraper_logs_supplier_id'),
                  table_name='scraper_logs')
    op.drop_index(op.f('ix_scraper_logs_id'), table_name='scraper_logs')
    op.drop_table('scraper_logs')

    op.drop_index(op.f('ix_supplier_products_library_yeast_id'),
                  table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_library_hop_id'),
                  table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_library_fermentable_id'),
                  table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_supplier_id'),
                  table_name='supplier_products')
    op.drop_index(op.f('ix_supplier_products_id'),
                  table_name='supplier_products')
    op.drop_table('supplier_products')

    op.drop_index(op.f('ix_scraper_configurations_supplier_id'),
                  table_name='scraper_configurations')
    op.drop_index(op.f('ix_scraper_configurations_id'),
                  table_name='scraper_configurations')
    op.drop_table('scraper_configurations')

    op.drop_index(op.f('ix_scraping_suppliers_name'), table_name='scraping_suppliers')
    op.drop_index(op.f('ix_scraping_suppliers_id'), table_name='scraping_suppliers')
    op.drop_table('scraping_suppliers')
