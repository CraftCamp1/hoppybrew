"""Give the four profile tables an owner: ``owner_id`` -> ``user.id`` (#447).

#444 gave ``recipes`` and ``batches`` an owner and stopped there. The owner's
decision on #447 (11 Dec 2026) extends it to the things a brewer sets up and
tunes -- equipment, mash, water and fermentation profiles -- and to nothing
else: inventory and the stock ledgers stay the install's, because two brewers
in one household draw from one shelf.

The shape is #444's, column for column (``0072_recipe_batch_owner``):

* a nullable, indexed ``INTEGER owner_id`` on ``equipment``, ``mash``,
  ``water`` and ``fermentation_profiles``;
* a foreign key to ``"user".id`` with ``ON DELETE RESTRICT``, so deleting an
  account can neither take the profiles with it (CASCADE) nor quietly un-own
  them (SET NULL). ``delete_user`` turns the refusal into a 409 naming the
  counts; this constraint is the backstop for every other path;
* **no server default and no data change.** Every existing profile arrives
  unowned ("Unassigned"). Assigning them is a separate admin step,
  ``POST /users/{id}/adopt-unowned-profiles``, for #444's reasons: no
  username may be baked into the chain (#360), another install has a
  different answer, and a data step that can be re-run is safer than one
  welded to a schema change.

Nullable is not a hedge: an install with ``AUTH_ENABLED=false`` has no
signed-in user to record, and the seeded default water profiles are written
by nobody.

Safe to re-run: a column, index or constraint that is already there is not
added again, and the downgrade only drops what exists. ``ADD COLUMN ... NULL``
with no default does not rewrite the table on PostgreSQL.

The downgrade drops the four constraints, the four indexes and the four
columns, and touches nothing else. The owners recorded since are lost with
the column, which is what dropping it means; the profiles themselves are not.

Note for anyone writing SQL against this by hand: the users table is ``user``,
singular -- a reserved word in PostgreSQL that has to be quoted.

Revision ID: 0086_profile_owners
Revises: 0085_style_ibu_numeric
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0086_profile_owners"
down_revision = "0085_style_ibu_numeric"
branch_labels = None
depends_on = None

# (table, column, index name, fk constraint name)
_OWNED = [
    ("equipment", "owner_id", "ix_equipment_owner_id", "fk_equipment_owner_id_user"),
    ("mash", "owner_id", "ix_mash_owner_id", "fk_mash_owner_id_user"),
    ("water", "owner_id", "ix_water_owner_id", "fk_water_owner_id_user"),
    (
        "fermentation_profiles",
        "owner_id",
        "ix_fermentation_profiles_owner_id",
        "fk_fermentation_profiles_owner_id_user",
    ),
]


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
    for table, column, index_name, fk_name in _OWNED:
        if not insp.has_table(table):
            continue
        if column not in _columns(insp, table):
            op.add_column(table, sa.Column(column, sa.Integer(), nullable=True))
        if index_name not in _indexes(insp, table):
            op.create_index(index_name, table, [column], unique=False)
        if fk_name not in _fks(insp, table):
            # SQLite cannot ALTER a table to add a constraint; batch_alter_table
            # rebuilds it there and is a plain ALTER on PostgreSQL, which is
            # what live runs.
            with op.batch_alter_table(table) as batch_op:
                batch_op.create_foreign_key(
                    fk_name,
                    "user",
                    [column],
                    ["id"],
                    ondelete="RESTRICT",
                )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, column, index_name, fk_name in _OWNED:
        if not insp.has_table(table):
            continue
        if fk_name in _fks(insp, table):
            with op.batch_alter_table(table) as batch_op:
                batch_op.drop_constraint(fk_name, type_="foreignkey")
        if index_name in _indexes(insp, table):
            op.drop_index(index_name, table_name=table)
        if column in _columns(insp, table):
            op.drop_column(table, column)
