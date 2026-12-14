"""Give recipes and batches an owner: ``owner_id`` -> ``user.id`` (#444).

Until now **nothing in the schema referenced ``user.id``**. A recipe or a batch
did not belong to anybody; the install had users and it had brewing data, and
no column connected the two. This adds that column to the two tables that
carry the brewer's own work.

**This migration changes no data.** It adds two nullable columns, their
indexes and their foreign keys, and stops. Assigning the rows that already
exist is a separate, visible step -- ``POST /users/{id}/adopt-unowned``, an
admin action -- for three reasons: the app is being prepared for open source
(#360), so a username must not be baked into the chain; an install other than
this one has different users and may want a different answer; and a data
change that can be re-run after the fact is safer than one welded to a schema
change that cannot.

**``ON DELETE RESTRICT``, deliberately.** The alternatives are both worse.
``CASCADE`` would delete a brewer's recipes and batches along with their
account. ``SET NULL`` is quieter and nearly as bad: deleting an account would
silently un-own every row that pointed at it, and nobody would find out until
the pages read "Unassigned". ``delete_user`` therefore refuses such a delete
with a 409 that names the counts, and this constraint is the backstop for
every path that does not go through the endpoint -- including hand-run SQL.
(#436's own ``delete_user`` docstring asked T15 for exactly this.)

Nullable is not a hedge: an install with ``AUTH_ENABLED=false`` has no
logged-in user to record, and every row written before this migration has no
owner until somebody says who it is.

Note for anyone writing SQL against this by hand: the users table is ``user``,
singular -- a reserved word in PostgreSQL that has to be quoted.

Revision ID: 0072_recipe_batch_owner
Revises: 0071_refresh_run_counts
Create Date: 2026-10-25
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0072_recipe_batch_owner"
down_revision = "0071_refresh_run_counts"
branch_labels = None
depends_on = None

# (table, column, index name, fk constraint name)
_OWNED = [
    ("recipes", "owner_id", "ix_recipes_owner_id", "fk_recipes_owner_id_user"),
    ("batches", "owner_id", "ix_batches_owner_id", "fk_batches_owner_id_user"),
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
