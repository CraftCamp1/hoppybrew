"""Add the missing FK indexes on the hot recipe/batch/water columns (#225).

The hottest join in the app loads a recipe's ingredients by filtering
``recipe_hops`` / ``recipe_fermentables`` / ``recipe_yeasts`` / ``recipe_miscs``
on ``recipe_id``, none of which was indexed. Several ``batches`` profile FKs and
``water.recipe_id`` were unindexed too.

These are declared ``index=True`` (or as an ``Index(...)`` in
``__table_args__``) on the models; this creates the matching indexes on an
existing database. Idempotent: any index that is already there is skipped.

At live's size - 70 recipes - these buy nothing measurable. They are here so the
declaration is honest and the app stays well-behaved as the data grows.

Revision ID: 0045_fk_indexes
Revises: 0044_widen_profile_numerics
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0045_fk_indexes"
down_revision = "0044_widen_profile_numerics"
branch_labels = None
depends_on = None

# (index_name, table, [columns])
_INDEXES = [
    ("ix_recipe_hops_recipe_id", "recipe_hops", ["recipe_id"]),
    ("ix_recipe_fermentables_recipe_id", "recipe_fermentables", ["recipe_id"]),
    ("ix_recipe_yeasts_recipe_id", "recipe_yeasts", ["recipe_id"]),
    ("ix_recipe_miscs_recipe_id", "recipe_miscs", ["recipe_id"]),
    ("ix_batches_equipment_id", "batches", ["equipment_id"]),
    ("ix_batches_source_water_profile_id", "batches", ["source_water_profile_id"]),
    ("ix_batches_target_water_profile_id", "batches", ["target_water_profile_id"]),
    ("ix_batches_fermentation_profile_id", "batches", ["fermentation_profile_id"]),
    ("ix_water_recipe_id", "water", ["recipe_id"]),
]


def _existing(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {index["name"] for index in insp.get_indexes(table)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for name, table, columns in _INDEXES:
        if not insp.has_table(table):
            continue
        if name not in _existing(insp, table):
            op.create_index(name, table, columns, unique=False)


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for name, table, _columns in reversed(_INDEXES):
        if name in _existing(insp, table):
            op.drop_index(name, table_name=table)
