"""Persist recipe ingredient links to the ingredient library.

The UI allows linking recipe ingredients to master catalog entries (library_*).
Store these links on the recipe ingredient rows so they survive refreshes.

Revision ID: 0028_recipe_ing_links
Revises: 0027_variant_uniqs
Create Date: 2025-12-22
"""

from alembic import op
import sqlalchemy as sa


revision = "0028_recipe_ing_links"
down_revision = "0027_variant_uniqs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "recipe_fermentables",
        sa.Column("library_fermentable_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rf_libferm",
        "recipe_fermentables",
        "library_fermentables",
        ["library_fermentable_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_rf_libferm",
        "recipe_fermentables",
        ["library_fermentable_id"],
    )

    op.add_column(
        "recipe_hops",
        sa.Column("library_hop_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rh_libh",
        "recipe_hops",
        "library_hops",
        ["library_hop_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_rh_libh",
        "recipe_hops",
        ["library_hop_id"],
    )

    op.add_column(
        "recipe_yeasts",
        sa.Column("library_yeast_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_ry_liby",
        "recipe_yeasts",
        "library_yeasts",
        ["library_yeast_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_ry_liby",
        "recipe_yeasts",
        ["library_yeast_id"],
    )

    op.add_column(
        "recipe_miscs",
        sa.Column("library_misc_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rm_libm",
        "recipe_miscs",
        "library_miscs",
        ["library_misc_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_rm_libm",
        "recipe_miscs",
        ["library_misc_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_rm_libm", table_name="recipe_miscs")
    op.drop_constraint("fk_rm_libm", "recipe_miscs", type_="foreignkey")
    op.drop_column("recipe_miscs", "library_misc_id")

    op.drop_index("ix_ry_liby", table_name="recipe_yeasts")
    op.drop_constraint("fk_ry_liby", "recipe_yeasts", type_="foreignkey")
    op.drop_column("recipe_yeasts", "library_yeast_id")

    op.drop_index("ix_rh_libh", table_name="recipe_hops")
    op.drop_constraint("fk_rh_libh", "recipe_hops", type_="foreignkey")
    op.drop_column("recipe_hops", "library_hop_id")

    op.drop_index("ix_rf_libferm", table_name="recipe_fermentables")
    op.drop_constraint("fk_rf_libferm", "recipe_fermentables", type_="foreignkey")
    op.drop_column("recipe_fermentables", "library_fermentable_id")

