"""Stricter ON DELETE actions on six FKs (#385, design finding F4).

These six actions existed only in the pre-#219 chain, which live was never on.
The #219 baseline followed the models, so live's looser shape won and the
stricter actions were dropped. This puts them back, in the models and in the
schema.

Five on ``ingredient_substitute_entries``: ``supplier_product_id`` and the four
``library_*_id`` columns are nullable convenience links, so deleting the product
or the library item should clear the link and leave the substitute entry intact.
As NO ACTION, the delete fails with an FK error instead.

One on ``recipe_versions.recipe_id``: a version is a snapshot of one recipe and
has no meaning without it, so it CASCADEs. As NO ACTION, deleting a recipe that
has versions fails.

``ingredient_substitute_entries.group_id`` is already CASCADE and is left alone.

Both tables have 0 rows on live, so the six constraint rebuilds are instant and
cannot fail there. There is no impact today; the point is that once
``recipe_versions`` has rows, deleting a recipe would start failing.

Revision ID: 0050_substitute_fk_actions
Revises: 0049_supplier_prod_uniqs
Create Date: 2026-10-21
"""

from alembic import op


# revision identifiers, used by Alembic.
revision = "0050_substitute_fk_actions"
down_revision = "0049_supplier_prod_uniqs"
branch_labels = None
depends_on = None

SUBSTITUTES = "ingredient_substitute_entries"

# (constraint_name, table, [local_columns], referred_table, ondelete)
_FOREIGN_KEYS = [
    (
        "ingredient_substitute_entries_supplier_product_id_fkey",
        SUBSTITUTES,
        ["supplier_product_id"],
        "supplier_products",
        "SET NULL",
    ),
    (
        "ingredient_substitute_entries_library_fermentable_id_fkey",
        SUBSTITUTES,
        ["library_fermentable_id"],
        "library_fermentables",
        "SET NULL",
    ),
    (
        "ingredient_substitute_entries_library_hop_id_fkey",
        SUBSTITUTES,
        ["library_hop_id"],
        "library_hops",
        "SET NULL",
    ),
    (
        "ingredient_substitute_entries_library_yeast_id_fkey",
        SUBSTITUTES,
        ["library_yeast_id"],
        "library_yeasts",
        "SET NULL",
    ),
    (
        "ingredient_substitute_entries_library_misc_id_fkey",
        SUBSTITUTES,
        ["library_misc_id"],
        "library_miscs",
        "SET NULL",
    ),
    (
        "recipe_versions_recipe_id_fkey",
        "recipe_versions",
        ["recipe_id"],
        "recipes",
        "CASCADE",
    ),
]


def _rebuild(ondelete) -> None:
    """Drop and re-add each FK with (or without) an ON DELETE action."""
    for name, table, columns, referred, action in _FOREIGN_KEYS:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(name, type_="foreignkey")
            batch_op.create_foreign_key(
                name,
                referred,
                columns,
                ["id"],
                ondelete=action if ondelete else None,
            )


def upgrade() -> None:
    _rebuild(ondelete=True)


def downgrade() -> None:
    _rebuild(ondelete=False)
