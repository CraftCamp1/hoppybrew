"""An order's VAT rate and currency on each of its rows (#688).

The Orders page groups ``wanted_items`` by ``order_reference`` and treated
every ``order_cost`` as EUR without VAT at one flat 20 %. An order from a
Hungarian shop (27 %, maybe in HUF) or a Belgian one (21 %) could not be
recorded so that it totals what was paid. Four columns on ``wanted_items``:

=========================  ================  ====================================
column                     type              meaning
=========================  ================  ====================================
``vat_rate``               NUMERIC(5, 4)     the row's VAT rate as a fraction;
                                             NULL is the old flat 20 %
``order_cost_gross``       NUMERIC(10, 2)    EUR with VAT as invoiced; NULL is
                                             ``order_cost * (1 + vat_rate)``
``currency``               VARCHAR(3)        the currency the shop charged in;
                                             NOT NULL, default ``'EUR'``
``original_cost_gross``    NUMERIC(14, 2)    with VAT, in ``currency``; NULL
                                             when the currency is EUR
=========================  ================  ====================================

``order_cost`` keeps its meaning (EUR without VAT), so nothing that reads it
changes. **No data step**: every existing row gets ``vat_rate`` NULL,
``order_cost_gross`` NULL, ``original_cost_gross`` NULL and ``currency``
``'EUR'`` -- which is exactly "EUR, 20 %, without VAT", what the page assumed.
Its totals are the same numbers as before.

Line categories (shipping, fee, discount, refund, packaging) need no change:
``category`` is VARCHAR(50) with no CHECK.

Safe to re-run: a column that is there already is not added again.

The downgrade drops the four columns. ``order_cost`` stays, so every row
keeps its EUR amount without VAT; what is lost is the rate (an old row reads
as 20 % again), the gross amount and the original currency. The count of rows
that held something other than the defaults is logged first.

Revision ID: 0091_order_vat_currency
Revises: 0090_rounding_leftovers
Create Date: 2026-12-12
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0091_order_vat_currency"
down_revision = "0090_rounding_leftovers"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "wanted_items"


def _new_columns():
    return [
        sa.Column("vat_rate", sa.Numeric(5, 4), nullable=True),
        sa.Column("order_cost_gross", sa.Numeric(10, 2), nullable=True),
        sa.Column(
            "currency", sa.String(3), nullable=False, server_default="EUR"
        ),
        sa.Column("original_cost_gross", sa.Numeric(14, 2), nullable=True),
    ]


def _columns(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {column["name"] for column in insp.get_columns(table)}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table(TABLE):
        return
    present = _columns(insp, TABLE)
    for column in _new_columns():
        if column.name not in present:
            op.add_column(TABLE, column)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    present = _columns(insp, TABLE)
    names = [column.name for column in _new_columns() if column.name in present]
    if not names:
        return
    if {"vat_rate", "order_cost_gross", "currency", "original_cost_gross"} <= present:
        held = bind.execute(
            sa.text(
                "SELECT count(*) FROM wanted_items WHERE vat_rate IS NOT NULL "
                "OR order_cost_gross IS NOT NULL OR currency <> 'EUR' "
                "OR original_cost_gross IS NOT NULL"
            )
        ).scalar()
        if held:
            log.warning(
                "0091 downgrade: %d wanted_items row(s) lose their VAT rate, "
                "gross amount or original currency; order_cost (EUR without "
                "VAT) stays",
                held,
            )
    with op.batch_alter_table(TABLE) as batch:
        for name in names:
            batch.drop_column(name)
