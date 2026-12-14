"""The two columns an equipment profile needs to describe a pot (#451).

Part one of three. This one is purely additive and changes no data:

- ``equipment.max_volume`` -- how much the vessel holds, in litres. The number
  that actually defines a pot, and the one this table has never had. The owner:
  *"a 70 liter pot can take up to 70 liters. and a 40 liter can take up to 40
  liters. because that is the size of the pots."*
- ``recipes.equipment_id`` -- which brewhouse a recipe is written for, as a
  plain reference to a shared library row.

The second is the one that matters structurally. The link used to run the
other way round, as ``equipment.recipe_id`` with ``cascade="all,
delete-orphan"``, which made a profile **belong** to one recipe -- so every
recipe needed its own copy of the same pot, and live grew 40 rows for 5 pots.
It also put a library table into ``recipe_ownership``'s detach list so that
deleting a recipe would not empty the brewer's equipment library (#411 note 7).
Both are the same mistake, and inverting the link ends both.

``ON DELETE SET NULL``, matching ``batches.equipment_id`` since #223: deleting
a pot from the library leaves the recipe, which is still a recipe without one.
Not ``CASCADE``, which would delete recipes when a profile goes, and not
``RESTRICT``, which would make a library row undeletable because something once
pointed at it.

Split from the merge (``0078``) and the column drops (``0079``) so that each
can be read, reviewed and reasoned about on its own: this one is safe to apply
and re-apply, the next changes data, and the one after is irreversible for row
counts.

Revision ID: 0077_equipment_pot_cols
Revises: 0076_batch_annotations
Create Date: 2026-10-25
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0077_equipment_pot_cols"
down_revision = "0076_batch_annotations"
branch_labels = None
depends_on = None

_RECIPE_FK = "fk_recipes_equipment_id_equipment"
_RECIPE_INDEX = "ix_recipes_equipment_id"


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def _indexes(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {index["name"] for index in insp.get_indexes(table)}


def _fks(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {fk["name"] for fk in insp.get_foreign_keys(table) if fk.get("name")}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if insp.has_table("equipment") and "max_volume" not in _columns(insp, "equipment"):
        op.add_column("equipment", sa.Column("max_volume", sa.Float(), nullable=True))

    if not insp.has_table("recipes"):
        return
    if "equipment_id" not in _columns(insp, "recipes"):
        op.add_column("recipes", sa.Column("equipment_id", sa.Integer(), nullable=True))
    if _RECIPE_INDEX not in _indexes(insp, "recipes"):
        op.create_index(_RECIPE_INDEX, "recipes", ["equipment_id"], unique=False)
    if _RECIPE_FK not in _fks(insp, "recipes"):
        # SQLite cannot ALTER a table to add a constraint; batch_alter_table
        # rebuilds it there and is a plain ALTER on PostgreSQL, which is what
        # live runs.
        with op.batch_alter_table("recipes") as batch_op:
            batch_op.create_foreign_key(
                _RECIPE_FK, "equipment", ["equipment_id"], ["id"], ondelete="SET NULL"
            )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if insp.has_table("recipes"):
        if _RECIPE_FK in _fks(insp, "recipes"):
            with op.batch_alter_table("recipes") as batch_op:
                batch_op.drop_constraint(_RECIPE_FK, type_="foreignkey")
        if _RECIPE_INDEX in _indexes(insp, "recipes"):
            op.drop_index(_RECIPE_INDEX, table_name="recipes")
        if "equipment_id" in _columns(insp, "recipes"):
            op.drop_column("recipes", "equipment_id")

    if insp.has_table("equipment") and "max_volume" in _columns(insp, "equipment"):
        op.drop_column("equipment", "max_volume")
