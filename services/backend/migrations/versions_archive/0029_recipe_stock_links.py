"""Link recipe ingredients to inventory (stock_items).

Recipes should reference on-hand inventory items for availability checks.
The previous library_* links added in 0028 are removed to avoid dead fields.

Revision ID: 0029_recipe_stock_links
Revises: 0028_recipe_ing_links
Create Date: 2025-12-22
"""

from alembic import op
import sqlalchemy as sa


revision = "0029_recipe_stock_links"
down_revision = "0028_recipe_ing_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the library link columns introduced in 0028.
    op.drop_index("ix_rf_libferm", table_name="recipe_fermentables")
    op.drop_constraint("fk_rf_libferm", "recipe_fermentables", type_="foreignkey")
    op.drop_column("recipe_fermentables", "library_fermentable_id")

    op.drop_index("ix_rh_libh", table_name="recipe_hops")
    op.drop_constraint("fk_rh_libh", "recipe_hops", type_="foreignkey")
    op.drop_column("recipe_hops", "library_hop_id")

    op.drop_index("ix_ry_liby", table_name="recipe_yeasts")
    op.drop_constraint("fk_ry_liby", "recipe_yeasts", type_="foreignkey")
    op.drop_column("recipe_yeasts", "library_yeast_id")

    op.drop_index("ix_rm_libm", table_name="recipe_miscs")
    op.drop_constraint("fk_rm_libm", "recipe_miscs", type_="foreignkey")
    op.drop_column("recipe_miscs", "library_misc_id")

    # Add stock_item links.
    op.add_column(
        "recipe_fermentables",
        sa.Column("stock_item_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rf_stock",
        "recipe_fermentables",
        "stock_items",
        ["stock_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_rf_stock", "recipe_fermentables", ["stock_item_id"])

    op.add_column(
        "recipe_hops",
        sa.Column("stock_item_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rh_stock",
        "recipe_hops",
        "stock_items",
        ["stock_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_rh_stock", "recipe_hops", ["stock_item_id"])

    op.add_column(
        "recipe_yeasts",
        sa.Column("stock_item_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_ry_stock",
        "recipe_yeasts",
        "stock_items",
        ["stock_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_ry_stock", "recipe_yeasts", ["stock_item_id"])

    op.add_column(
        "recipe_miscs",
        sa.Column("stock_item_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rm_stock",
        "recipe_miscs",
        "stock_items",
        ["stock_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_rm_stock", "recipe_miscs", ["stock_item_id"])


def downgrade() -> None:
    # Drop stock links.
    op.drop_index("ix_rm_stock", table_name="recipe_miscs")
    op.drop_constraint("fk_rm_stock", "recipe_miscs", type_="foreignkey")
    op.drop_column("recipe_miscs", "stock_item_id")

    op.drop_index("ix_ry_stock", table_name="recipe_yeasts")
    op.drop_constraint("fk_ry_stock", "recipe_yeasts", type_="foreignkey")
    op.drop_column("recipe_yeasts", "stock_item_id")

    op.drop_index("ix_rh_stock", table_name="recipe_hops")
    op.drop_constraint("fk_rh_stock", "recipe_hops", type_="foreignkey")
    op.drop_column("recipe_hops", "stock_item_id")

    op.drop_index("ix_rf_stock", table_name="recipe_fermentables")
    op.drop_constraint("fk_rf_stock", "recipe_fermentables", type_="foreignkey")
    op.drop_column("recipe_fermentables", "stock_item_id")

    # Restore library links from 0028.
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
    op.create_index("ix_rf_libferm", "recipe_fermentables", ["library_fermentable_id"])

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
    op.create_index("ix_rh_libh", "recipe_hops", ["library_hop_id"])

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
    op.create_index("ix_ry_liby", "recipe_yeasts", ["library_yeast_id"])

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
    op.create_index("ix_rm_libm", "recipe_miscs", ["library_misc_id"])

