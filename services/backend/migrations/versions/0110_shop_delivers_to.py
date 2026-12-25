"""Which countries a shop delivers to.

One nullable column, empty after the upgrade: ``scraping_suppliers.delivers_to``,
a JSON list of country codes (``["SK", "CZ"]``). NULL means nobody has said, and
the app then goes by the shop's own country and by whether somebody entered what
it charges for delivery (``lib/shops.ts``).

Safe to re-run: a column that is there already is not added again. The
downgrade drops it, and logs first how many rows held something.

Revision ID: 0110_shop_delivers_to
Revises: 0109_ai_batch_profiles
Create Date: 2026-12-25
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0110_shop_delivers_to"
down_revision = "0109_ai_batch_profiles"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "scraping_suppliers"


def _columns() -> set:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(TABLE):
        return set()
    return {column["name"] for column in insp.get_columns(TABLE)}


def upgrade() -> None:
    columns = _columns()
    if columns and "delivers_to" not in columns:
        op.add_column(TABLE, sa.Column("delivers_to", sa.JSON(), nullable=True))


def downgrade() -> None:
    if "delivers_to" not in _columns():
        return
    held = op.get_bind().execute(
        sa.text(f"SELECT count(*) FROM {TABLE} WHERE delivers_to IS NOT NULL")
    ).scalar()
    log.info("0110 downgrade: the delivery countries of %s shops go", held)
    op.drop_column(TABLE, "delivers_to")
