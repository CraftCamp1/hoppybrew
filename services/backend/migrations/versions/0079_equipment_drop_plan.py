"""Drop the recipe's numbers from the equipment profile (#451).

Part three of three. ``0077`` added the columns, ``0078`` merged the rows, and
this removes the four that made a pot look like a plan:

================  ==========================================================
column            why it goes
================  ==========================================================
``batch_size``    Equalled the owning recipe's ``batch_size`` in **40 of 40**
                  live rows. The owner: *"the batch size has nothing to do with
                  the hardware."*
``boil_size``     The recipe's ``boil_size`` truncated to a whole number
                  (57.04 -> 57, 28.25 -> 28, 32.8 -> 32) -- residue of the
                  Integer columns #220 widened.
``boil_time``     Equalled the recipe's ``boil_time`` in **40 of 40** rows.
``recipe_id``     Made a library row belong to one recipe, which is what
                  forced a copy of the same pot per recipe. The link runs the
                  right way round now as ``recipes.equipment_id``.
================  ==========================================================

The three ``display_*`` strings for those volumes go with them: a rendered
"6 gal" about a column that no longer exists is worse than nothing.

Why drop rather than leave unused. A column the API still returns is one
somebody wires back up in six months, and this is the second time these three
have caused a bug -- #220 was the first. The owner chose dropping over keeping
them for a release (2026-10-25) with the redundancy measured in front of
them.

The downgrade re-adds all four columns and **refills them from the recipe**,
which it can do exactly because they were copies: ``batch_size`` and
``boil_time`` come straight back, and ``boil_size`` comes back as the
truncated integer the old importer would have written. ``recipe_id`` is
refilled from ``recipes.equipment_id`` (lowest recipe id per profile, since it
is a scalar). What a downgrade cannot restore is the 35 rows ``0078`` deleted;
see that revision's docstring. The rollback for this release is the pre-deploy
dump plus the previous image.

Revision ID: 0079_equipment_drop_plan
Revises: 0078_equipment_merge
Create Date: 2026-10-25
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0079_equipment_drop_plan"
down_revision = "0078_equipment_merge"
branch_labels = None
depends_on = None

_DROPPED = (
    ("batch_size", sa.Float()),
    ("boil_size", sa.Float()),
    ("boil_time", sa.Integer()),
    ("display_batch_size", sa.String(length=255)),
    ("display_boil_size", sa.String(length=255)),
    ("recipe_id", sa.Integer()),
)

_RECIPE_FK_ON_EQUIPMENT = "equipment_recipe_id_fkey"
_RECIPE_INDEX_ON_EQUIPMENT = "ix_equipment_recipe_id"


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
    if not insp.has_table("equipment"):
        return
    present = _columns(insp, "equipment")

    # The FK and index on recipe_id go first; PostgreSQL would drop them with
    # the column, SQLite's table rebuild would not.
    if "recipe_id" in present:
        for fk_name in _fks(insp, "equipment"):
            if fk_name == _RECIPE_FK_ON_EQUIPMENT:
                with op.batch_alter_table("equipment") as batch_op:
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
        if _RECIPE_INDEX_ON_EQUIPMENT in _indexes(insp, "equipment"):
            op.drop_index(_RECIPE_INDEX_ON_EQUIPMENT, table_name="equipment")

    for column, _type in _DROPPED:
        if column in present:
            op.drop_column("equipment", column)


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("equipment"):
        return
    present = _columns(insp, "equipment")

    for column, column_type in _DROPPED:
        if column not in present:
            op.add_column("equipment", sa.Column(column, column_type, nullable=True))

    if not insp.has_table("recipes"):
        return
    if "equipment_id" not in _columns(insp, "recipes"):
        return

    bind = op.get_bind()
    # Refill the three plan columns from the recipe that points at each
    # profile. They were copies of exactly these values, which is why the
    # upgrade could drop them; `boil_size` comes back truncated because that is
    # what was there.
    bind.execute(
        sa.text(
            "UPDATE equipment SET"
            "  recipe_id = (SELECT MIN(r.id) FROM recipes r"
            "               WHERE r.equipment_id = equipment.id),"
            "  batch_size = (SELECT MIN(r.batch_size) FROM recipes r"
            "                WHERE r.equipment_id = equipment.id),"
            "  boil_time = (SELECT MIN(r.boil_time) FROM recipes r"
            "               WHERE r.equipment_id = equipment.id),"
            "  boil_size = CAST((SELECT MIN(r.boil_size) FROM recipes r"
            "                    WHERE r.equipment_id = equipment.id) AS INTEGER)"
        )
    )

    if _RECIPE_INDEX_ON_EQUIPMENT not in _indexes(insp, "equipment"):
        op.create_index(
            _RECIPE_INDEX_ON_EQUIPMENT, "equipment", ["recipe_id"], unique=False
        )
