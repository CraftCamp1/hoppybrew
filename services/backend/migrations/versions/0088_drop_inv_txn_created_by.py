"""The last dead ``created_by`` goes: ``inventory_transactions.created_by`` (#446).

#446 found four columns that all read as "who made this" and meant four
different things. ``0081`` dropped the one the issue named,
``beer_styles.created_by``. #491 (the PR that wrote ``0081``) found a second
column nothing writes and left it for a decision; this is that column.

``inventory_transactions.created_by`` is a nullable VARCHAR. Its only writer,
``consume_ingredients`` (``modules/inventory_service.py``), has never set it --
not in this version and not in any earlier one -- and no request body has
ever carried it to the table: the schema that declares it,
``InventoryTransactionBase``, is only used in the ``transactions`` list of
``GET /batches/{id}/ingredient-tracking``, where it was always ``null``. The
frontend does not read it. #491 measured the table empty on live.

Keeping it would leave a column named like an account, typed as free text,
holding nothing, beside ``stock_transactions.created_by`` -- which *is*
written and is *not* the same thing. That is the trap #446 is about.

What stays: ``stock_transactions.created_by`` (free text: a process name or,
for a stock count, a username; see ``Database/Models/stock_ledger.py``) and
the ``owner_id`` foreign keys on recipes, batches and the four profile tables.

If a value is found anyway, its count is logged and it goes with the column,
the same as ``0081`` did for ``beer_styles.created_by``: nothing in the
application can show it or write another.

Safe to re-run: a column that is already gone is not dropped again.

The downgrade puts the column back as the nullable VARCHAR it was, empty.

Revision ID: 0088_drop_inv_txn_created_by
Revises: 0087_video_library
Create Date: 2026-12-12
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0088_drop_inv_txn_created_by"
down_revision = "0087_video_library"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "inventory_transactions"
COLUMN = "created_by"


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if COLUMN not in _columns(insp, TABLE):
        return

    held = bind.execute(
        sa.text("SELECT count(*) FROM inventory_transactions WHERE created_by IS NOT NULL")
    ).scalar()
    if held:
        log.warning(
            "0088: inventory_transactions.created_by held %d value(s) that no "
            "version of the application wrote; they go with the column",
            held,
        )
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column(COLUMN)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table(TABLE) and COLUMN not in _columns(insp, TABLE):
        op.add_column(TABLE, sa.Column(COLUMN, sa.String(), nullable=True))
