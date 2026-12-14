"""Add ingredient library tables

Revision ID: 0009_add_ingredient_library
Revises: 0008_add_equipment_enhancements
Create Date: 2025-12-14 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0009_add_ingredient_library'
down_revision = '0008_add_equipment_enhancements'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add ingredient library (master catalog) tables"""

    # Create suppliers table
    op.create_table(
        'suppliers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('website', sa.String(500), nullable=True),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(50), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('country', sa.String(100), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_suppliers_id', 'suppliers', ['id'])
    op.create_index('ix_suppliers_name', 'suppliers', ['name'])

    # Create price_history table
    op.create_table(
        'price_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ingredient_type', sa.String(50), nullable=False),
        sa.Column('ingredient_id', sa.Integer(), nullable=False),
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        sa.Column('price', sa.Float(), nullable=False),
        sa.Column('currency', sa.String(10), default='EUR'),
        sa.Column('unit', sa.String(50), nullable=True),
        sa.Column('package_size', sa.Float(), nullable=True),
        sa.Column('package_unit', sa.String(20), nullable=True),
        sa.Column('recorded_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_price_history_id', 'price_history', ['id'])
    op.create_index('ix_price_history_ingredient', 'price_history', [
                    'ingredient_type', 'ingredient_id'])

    # Create library_fermentables table
    op.create_table(
        'library_fermentables',
        sa.Column('id', sa.Integer(), nullable=False),
        # Basic identification
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('name_local', sa.String(255), nullable=True),
        sa.Column('type', sa.String(50), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        # Origin & Supplier
        sa.Column('origin', sa.String(100), nullable=True),
        sa.Column('manufacturer', sa.String(255), nullable=True),
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        sa.Column('product_code', sa.String(100), nullable=True),
        # Color
        sa.Column('color_ebc_min', sa.Float(), nullable=True),
        sa.Column('color_ebc_max', sa.Float(), nullable=True),
        sa.Column('color_srm_min', sa.Float(), nullable=True),
        sa.Column('color_srm_max', sa.Float(), nullable=True),
        sa.Column('color_lovibond', sa.Float(), nullable=True),
        # Yield & Extract
        sa.Column('yield_percent', sa.Float(), nullable=True),
        sa.Column('yield_fine_coarse_diff', sa.Float(), nullable=True),
        sa.Column('potential', sa.Float(), nullable=True),
        # Technical Parameters
        sa.Column('moisture_max', sa.Float(), nullable=True),
        sa.Column('protein_max', sa.Float(), nullable=True),
        sa.Column('soluble_nitrogen_min', sa.Float(), nullable=True),
        sa.Column('soluble_nitrogen_max', sa.Float(), nullable=True),
        sa.Column('free_amino_nitrogen_min', sa.Float(), nullable=True),
        sa.Column('friability_min', sa.Float(), nullable=True),
        sa.Column('diastatic_power_min', sa.Float(), nullable=True),
        sa.Column('diastatic_power_lintner', sa.Float(), nullable=True),
        sa.Column('beta_glucan_max', sa.Float(), nullable=True),
        sa.Column('viscosity_max', sa.Float(), nullable=True),
        # Usage
        sa.Column('max_in_batch_percent', sa.Float(), nullable=True),
        sa.Column('recommend_mash', sa.Boolean(), default=True),
        sa.Column('add_after_boil', sa.Boolean(), default=False),
        # Flavor Profile (0-10 scale)
        sa.Column('flavor_cereal', sa.Float(), nullable=True),
        sa.Column('flavor_cookie', sa.Float(), nullable=True),
        sa.Column('flavor_malty', sa.Float(), nullable=True),
        sa.Column('flavor_sweet', sa.Float(), nullable=True),
        sa.Column('flavor_green', sa.Float(), nullable=True),
        sa.Column('flavor_nutty', sa.Float(), nullable=True),
        sa.Column('flavor_fruity', sa.Float(), nullable=True),
        sa.Column('flavor_caramel', sa.Float(), nullable=True),
        sa.Column('flavor_toffee', sa.Float(), nullable=True),
        sa.Column('flavor_coffee', sa.Float(), nullable=True),
        sa.Column('flavor_chocolate', sa.Float(), nullable=True),
        sa.Column('flavor_treacle', sa.Float(), nullable=True),
        sa.Column('flavor_burnt', sa.Float(), nullable=True),
        sa.Column('flavor_roasted', sa.Float(), nullable=True),
        sa.Column('flavor_smoky', sa.Float(), nullable=True),
        sa.Column('flavor_harsh_bitter', sa.Float(), nullable=True),
        sa.Column('flavor_sulphury', sa.Float(), nullable=True),
        sa.Column('flavor_solvent', sa.Float(), nullable=True),
        sa.Column('flavor_astringent', sa.Float(), nullable=True),
        sa.Column('flavor_linger', sa.Float(), nullable=True),
        # Aroma Profile
        sa.Column('aroma_cereal', sa.Float(), nullable=True),
        sa.Column('aroma_malty', sa.Float(), nullable=True),
        sa.Column('aroma_sweet', sa.Float(), nullable=True),
        sa.Column('aroma_nutty', sa.Float(), nullable=True),
        sa.Column('aroma_caramel', sa.Float(), nullable=True),
        sa.Column('aroma_coffee', sa.Float(), nullable=True),
        sa.Column('aroma_chocolate', sa.Float(), nullable=True),
        sa.Column('aroma_roasted', sa.Float(), nullable=True),
        # Descriptions
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('characteristics', sa.Text(), nullable=True),
        sa.Column('characteristics_local', sa.Text(), nullable=True),
        sa.Column('usage_notes', sa.Text(), nullable=True),
        sa.Column('flavor_description', sa.Text(), nullable=True),
        sa.Column('storage_notes', sa.Text(), nullable=True),
        # Substitutes
        sa.Column('substitutes', sa.Text(), nullable=True),
        # Availability
        sa.Column('available_sizes', sa.JSON(), nullable=True),
        # Pricing
        sa.Column('current_price', sa.Float(), nullable=True),
        sa.Column('price_currency', sa.String(10), default='EUR'),
        sa.Column('price_per_unit', sa.String(20), nullable=True),
        # Documents
        sa.Column('product_sheet_url', sa.String(500), nullable=True),
        sa.Column('image_url', sa.String(500), nullable=True),
        # Metadata
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_library_fermentables_id',
                    'library_fermentables', ['id'])
    op.create_index('ix_library_fermentables_name',
                    'library_fermentables', ['name'])

    # Create library_hops table
    op.create_table(
        'library_hops',
        sa.Column('id', sa.Integer(), nullable=False),
        # Basic identification
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('name_local', sa.String(255), nullable=True),
        sa.Column('type', sa.String(50), nullable=True),
        sa.Column('form', sa.String(50), nullable=True),
        # Origin & Supplier
        sa.Column('origin', sa.String(100), nullable=True),
        sa.Column('manufacturer', sa.String(255), nullable=True),
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        sa.Column('product_code', sa.String(100), nullable=True),
        # Alpha/Beta Acids
        sa.Column('alpha_acid_min', sa.Float(), nullable=True),
        sa.Column('alpha_acid_max', sa.Float(), nullable=True),
        sa.Column('alpha_acid_typical', sa.Float(), nullable=True),
        sa.Column('beta_acid_min', sa.Float(), nullable=True),
        sa.Column('beta_acid_max', sa.Float(), nullable=True),
        # Oil Content
        sa.Column('total_oil_min', sa.Float(), nullable=True),
        sa.Column('total_oil_max', sa.Float(), nullable=True),
        sa.Column('myrcene_min', sa.Float(), nullable=True),
        sa.Column('myrcene_max', sa.Float(), nullable=True),
        sa.Column('humulene_min', sa.Float(), nullable=True),
        sa.Column('humulene_max', sa.Float(), nullable=True),
        sa.Column('caryophyllene_min', sa.Float(), nullable=True),
        sa.Column('caryophyllene_max', sa.Float(), nullable=True),
        sa.Column('farnesene_min', sa.Float(), nullable=True),
        sa.Column('farnesene_max', sa.Float(), nullable=True),
        sa.Column('geraniol', sa.Float(), nullable=True),
        sa.Column('linalool', sa.Float(), nullable=True),
        sa.Column('cohumulone_min', sa.Float(), nullable=True),
        sa.Column('cohumulone_max', sa.Float(), nullable=True),
        # Storage
        sa.Column('hsi', sa.Float(), nullable=True),
        # Flavor Profile
        sa.Column('flavor_profile', sa.JSON(), nullable=True),
        sa.Column('aroma_intensity', sa.Float(), nullable=True),
        # Detailed flavor scores
        sa.Column('flavor_citrus', sa.Float(), nullable=True),
        sa.Column('flavor_tropical', sa.Float(), nullable=True),
        sa.Column('flavor_stone_fruit', sa.Float(), nullable=True),
        sa.Column('flavor_berry', sa.Float(), nullable=True),
        sa.Column('flavor_floral', sa.Float(), nullable=True),
        sa.Column('flavor_herbal', sa.Float(), nullable=True),
        sa.Column('flavor_spicy', sa.Float(), nullable=True),
        sa.Column('flavor_woody', sa.Float(), nullable=True),
        sa.Column('flavor_earthy', sa.Float(), nullable=True),
        sa.Column('flavor_pine', sa.Float(), nullable=True),
        sa.Column('flavor_resinous', sa.Float(), nullable=True),
        sa.Column('flavor_grassy', sa.Float(), nullable=True),
        sa.Column('flavor_onion_garlic', sa.Float(), nullable=True),
        # Usage
        sa.Column('typical_use', sa.String(100), nullable=True),
        sa.Column('beer_styles', sa.Text(), nullable=True),
        # Descriptions
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('characteristics', sa.Text(), nullable=True),
        sa.Column('usage_notes', sa.Text(), nullable=True),
        # Substitutes
        sa.Column('substitutes', sa.Text(), nullable=True),
        # Pricing
        sa.Column('current_price', sa.Float(), nullable=True),
        sa.Column('price_currency', sa.String(10), default='EUR'),
        sa.Column('price_per_unit', sa.String(20), nullable=True),
        sa.Column('available_sizes', sa.JSON(), nullable=True),
        # Documents
        sa.Column('product_sheet_url', sa.String(500), nullable=True),
        sa.Column('image_url', sa.String(500), nullable=True),
        # Metadata
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_library_hops_id', 'library_hops', ['id'])
    op.create_index('ix_library_hops_name', 'library_hops', ['name'])

    # Create library_yeasts table
    op.create_table(
        'library_yeasts',
        sa.Column('id', sa.Integer(), nullable=False),
        # Basic identification
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('product_id', sa.String(100), nullable=True),
        sa.Column('type', sa.String(50), nullable=True),
        sa.Column('form', sa.String(50), nullable=True),
        # Lab & Supplier
        sa.Column('laboratory', sa.String(255), nullable=True),
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        # Fermentation characteristics
        sa.Column('attenuation_min', sa.Float(), nullable=True),
        sa.Column('attenuation_max', sa.Float(), nullable=True),
        sa.Column('attenuation_typical', sa.Float(), nullable=True),
        sa.Column('temp_min', sa.Float(), nullable=True),
        sa.Column('temp_max', sa.Float(), nullable=True),
        sa.Column('temp_optimal_min', sa.Float(), nullable=True),
        sa.Column('temp_optimal_max', sa.Float(), nullable=True),
        sa.Column('alcohol_tolerance', sa.Float(), nullable=True),
        sa.Column('flocculation', sa.String(50), nullable=True),
        # Cell counts
        sa.Column('cells_per_pack', sa.Float(), nullable=True),
        sa.Column('cells_per_gram', sa.Float(), nullable=True),
        # Flavor profile
        sa.Column('flavor_profile', sa.JSON(), nullable=True),
        sa.Column('produces_phenols', sa.Boolean(), default=False),
        sa.Column('produces_esters', sa.Boolean(), default=False),
        # Detailed flavor scores
        sa.Column('flavor_fruity', sa.Float(), nullable=True),
        sa.Column('flavor_estery', sa.Float(), nullable=True),
        sa.Column('flavor_spicy', sa.Float(), nullable=True),
        sa.Column('flavor_phenolic', sa.Float(), nullable=True),
        sa.Column('flavor_clean', sa.Float(), nullable=True),
        sa.Column('flavor_malty', sa.Float(), nullable=True),
        sa.Column('flavor_neutral', sa.Float(), nullable=True),
        # Usage
        sa.Column('beer_styles', sa.Text(), nullable=True),
        sa.Column('max_reuse', sa.Integer(), nullable=True),
        # Dosage
        sa.Column('dosage_per_liter', sa.Float(), nullable=True),
        # Descriptions
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('characteristics', sa.Text(), nullable=True),
        sa.Column('usage_notes', sa.Text(), nullable=True),
        # Substitutes
        sa.Column('substitutes', sa.Text(), nullable=True),
        # Pricing
        sa.Column('current_price', sa.Float(), nullable=True),
        sa.Column('price_currency', sa.String(10), default='EUR'),
        sa.Column('price_per_unit', sa.String(20), nullable=True),
        sa.Column('available_sizes', sa.JSON(), nullable=True),
        # Documents
        sa.Column('product_sheet_url', sa.String(500), nullable=True),
        sa.Column('image_url', sa.String(500), nullable=True),
        # Metadata
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_library_yeasts_id', 'library_yeasts', ['id'])
    op.create_index('ix_library_yeasts_name', 'library_yeasts', ['name'])

    # Create library_miscs table
    op.create_table(
        'library_miscs',
        sa.Column('id', sa.Integer(), nullable=False),
        # Basic identification
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('name_local', sa.String(255), nullable=True),
        sa.Column('type', sa.String(50), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        # Supplier
        sa.Column('supplier_id', sa.Integer(), nullable=True),
        sa.Column('product_code', sa.String(100), nullable=True),
        # Usage
        sa.Column('use', sa.String(50), nullable=True),
        sa.Column('use_for', sa.Text(), nullable=True),
        sa.Column('amount_typical', sa.Float(), nullable=True),
        sa.Column('amount_unit', sa.String(20), nullable=True),
        sa.Column('amount_per_liter', sa.Float(), nullable=True),
        # Water chemistry
        sa.Column('calcium_ppm_per_gram', sa.Float(), nullable=True),
        sa.Column('magnesium_ppm_per_gram', sa.Float(), nullable=True),
        sa.Column('sodium_ppm_per_gram', sa.Float(), nullable=True),
        sa.Column('chloride_ppm_per_gram', sa.Float(), nullable=True),
        sa.Column('sulfate_ppm_per_gram', sa.Float(), nullable=True),
        sa.Column('bicarbonate_ppm_per_gram', sa.Float(), nullable=True),
        # Descriptions
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('usage_notes', sa.Text(), nullable=True),
        # Pricing
        sa.Column('current_price', sa.Float(), nullable=True),
        sa.Column('price_currency', sa.String(10), default='EUR'),
        sa.Column('price_per_unit', sa.String(20), nullable=True),
        sa.Column('available_sizes', sa.JSON(), nullable=True),
        # Documents
        sa.Column('product_sheet_url', sa.String(500), nullable=True),
        sa.Column('image_url', sa.String(500), nullable=True),
        # Metadata
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(['supplier_id'], ['suppliers.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_library_miscs_id', 'library_miscs', ['id'])
    op.create_index('ix_library_miscs_name', 'library_miscs', ['name'])


def downgrade() -> None:
    """Remove ingredient library tables"""
    op.drop_index('ix_library_miscs_name', table_name='library_miscs')
    op.drop_index('ix_library_miscs_id', table_name='library_miscs')
    op.drop_table('library_miscs')

    op.drop_index('ix_library_yeasts_name', table_name='library_yeasts')
    op.drop_index('ix_library_yeasts_id', table_name='library_yeasts')
    op.drop_table('library_yeasts')

    op.drop_index('ix_library_hops_name', table_name='library_hops')
    op.drop_index('ix_library_hops_id', table_name='library_hops')
    op.drop_table('library_hops')

    op.drop_index('ix_library_fermentables_name',
                  table_name='library_fermentables')
    op.drop_index('ix_library_fermentables_id',
                  table_name='library_fermentables')
    op.drop_table('library_fermentables')

    op.drop_index('ix_price_history_ingredient', table_name='price_history')
    op.drop_index('ix_price_history_id', table_name='price_history')
    op.drop_table('price_history')

    op.drop_index('ix_suppliers_name', table_name='suppliers')
    op.drop_index('ix_suppliers_id', table_name='suppliers')
    op.drop_table('suppliers')
