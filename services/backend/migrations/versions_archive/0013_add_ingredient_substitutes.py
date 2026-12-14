"""Add ingredient substitution tables

Revision ID: 0013_add_ingredient_substitutes
Revises: 0012_add_product_matching
Create Date: 2024-12-16 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0013_add_ingredient_substitutes'
down_revision: Union[str, None] = 'ec2bebd571de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add ingredient substitution tables"""

    # Create ingredient_substitute_groups table
    op.create_table(
        'ingredient_substitute_groups',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('ingredient_type', sa.String(50),
                  nullable=False, server_default='fermentable'),
        sa.Column('ebc_min', sa.Float(), nullable=True),
        sa.Column('ebc_max', sa.Float(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ingredient_substitute_groups_id',
                    'ingredient_substitute_groups', ['id'])
    op.create_index('ix_ingredient_substitute_groups_name',
                    'ingredient_substitute_groups', ['name'])
    op.create_index('ix_sub_groups_type_name', 'ingredient_substitute_groups', [
                    'ingredient_type', 'name'])

    # Create ingredient_substitute_entries table
    op.create_table(
        'ingredient_substitute_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(255), nullable=True),
        sa.Column('manufacturer', sa.String(255), nullable=True),
        sa.Column('supplier_product_id', sa.Integer(), nullable=True),
        sa.Column('library_fermentable_id', sa.Integer(), nullable=True),
        sa.Column('library_hop_id', sa.Integer(), nullable=True),
        sa.Column('library_yeast_id', sa.Integer(), nullable=True),
        sa.Column('library_misc_id', sa.Integer(), nullable=True),
        sa.Column('ebc_value', sa.String(50), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('is_verified', sa.Boolean(), server_default='false'),
        sa.Column('created_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('updated_at', sa.DateTime(),
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.ForeignKeyConstraint(
            ['group_id'], ['ingredient_substitute_groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['supplier_product_id'], [
                                'supplier_products.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_fermentable_id'], [
                                'library_fermentables.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_hop_id'], [
                                'library_hops.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_yeast_id'], [
                                'library_yeasts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['library_misc_id'], [
                                'library_miscs.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ingredient_substitute_entries_id',
                    'ingredient_substitute_entries', ['id'])
    op.create_index('ix_sub_entries_group_manufacturer',
                    'ingredient_substitute_entries', ['group_id', 'manufacturer'])


def downgrade() -> None:
    """Remove ingredient substitution tables"""
    op.drop_index('ix_sub_entries_group_manufacturer',
                  table_name='ingredient_substitute_entries')
    op.drop_index('ix_ingredient_substitute_entries_id',
                  table_name='ingredient_substitute_entries')
    op.drop_table('ingredient_substitute_entries')

    op.drop_index('ix_sub_groups_type_name',
                  table_name='ingredient_substitute_groups')
    op.drop_index('ix_ingredient_substitute_groups_name',
                  table_name='ingredient_substitute_groups')
    op.drop_index('ix_ingredient_substitute_groups_id',
                  table_name='ingredient_substitute_groups')
    op.drop_table('ingredient_substitute_groups')
