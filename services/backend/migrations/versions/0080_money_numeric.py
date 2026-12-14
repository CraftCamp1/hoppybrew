"""The last seven money columns stop being binary floats (#316).

Every price and cost the newer tables hold is ``NUMERIC`` --
``stock_transactions.unit_cost`` (10, 4) and ``total_cost`` (10, 2),
``wanted_items``, ``supplier_products``, ``product_price_history``. Seven
columns from before that convention were still ``double precision``:

==========================  =================  ==============
table                       column             becomes
==========================  =================  ==============
``recipe_fermentables``     ``cost_per_unit``  NUMERIC(10, 4)
``inventory_fermentables``  ``cost_per_unit``  NUMERIC(10, 4)
``library_fermentables``    ``current_price``  NUMERIC(12, 6)
``library_hops``            ``current_price``  NUMERIC(12, 6)
``library_yeasts``          ``current_price``  NUMERIC(12, 6)
``library_miscs``           ``current_price``  NUMERIC(12, 6)
``price_history``           ``price``          NUMERIC(12, 6)
==========================  =================  ==============

Why not ``NUMERIC(10, 2)`` everywhere, which is what the issue proposed. None
of the seven is an amount paid; all of them are a price *per unit*, and the
unit is a gram for hops and for most miscs. Measured on a read-only copy of
live before this was written (136 non-null values): at two decimals 14 of them
would have been changed, at four decimals one still would (a misc priced to
six decimals a gram), at six none. So:

- ``cost_per_unit`` takes the type its namesake already has in the ledger,
  ``stock_transactions.unit_cost``: NUMERIC(10, 4). Live's finest value there
  has three decimals.
- the catalogue price and its history take NUMERIC(12, 6): six decimals, and
  the same six integer digits as (10, 4). ``price_history.price`` is what
  ``POST /api/library/price-history`` copies into ``current_price``, so the
  two must be the same type or the copy would round.

The cast is ``USING round(col::numeric, scale)``. ``double precision ->
numeric`` goes through the double's 15 significant digits, so
``12.990000000000002`` arrives as ``12.99`` on its own, and the ``round`` only
ever touches a value that really has more decimals than the column keeps.

Proved on the newest backup of live restored into a throwaway server: 366 rows
in the six tables that have any (``price_history`` is empty), 136 non-null
values, **0 changed**, no NULL became a value or the other way round, and each
column's total is the same decimal number before and after. The float
artefacts on live turned out to be in the *adding*, not in the rows: no stored
value had one, but ``sum()`` over four of the six columns did, and those four
totals are exact now.

What it refuses to do. A value the new column cannot hold -- ``Infinity``, or
a price of a million or more a unit -- would make PostgreSQL abort the ALTER
with ``numeric field overflow`` half-way down the list. This checks all seven
first and stops with the table, the column and the count instead, before
anything has been altered. It does not null or clip them: this migration
changes types, not prices. (``NaN`` fits a NUMERIC column and passes through
as ``NaN``.) Live has none of either.

Seven small tables, one ``ALTER`` each; the rewrite takes an ACCESS EXCLUSIVE
lock for a few milliseconds per table.

Safe to re-run: a column that is already the target type is left alone.

Postgres only, like ``0043`` and ``0044``: SQLite has no ``ALTER COLUMN TYPE``
and does not enforce a declared type, and a fresh SQLite database gets these
columns from the models as NUMERIC anyway.

The downgrade casts back to ``double precision``, which holds every value
these columns can -- nothing is lost in that direction either, beyond what a
double is.

Revision ID: 0080_money_numeric
Revises: 0079_equipment_drop_plan
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0080_money_numeric"
down_revision = "0079_equipment_drop_plan"
branch_labels = None
depends_on = None

# (table, column, precision, scale)
_MONEY_COLUMNS = (
    ("recipe_fermentables", "cost_per_unit", 10, 4),
    ("inventory_fermentables", "cost_per_unit", 10, 4),
    ("library_fermentables", "current_price", 12, 6),
    ("library_hops", "current_price", 12, 6),
    ("library_yeasts", "current_price", 12, 6),
    ("library_miscs", "current_price", 12, 6),
    ("price_history", "price", 12, 6),
)


def _column_type(insp, table: str, column: str):
    """The reflected type of ``table.column``, or ``None`` if it is not there."""
    if not insp.has_table(table):
        return None
    for col in insp.get_columns(table):
        if col["name"] == column:
            return col["type"]
    return None


def _is_float(column_type) -> bool:
    return isinstance(column_type, sa.Float)


def _is_numeric(column_type, precision: int, scale: int) -> bool:
    # ``Float`` is a subclass of ``Numeric`` in SQLAlchemy, so say so twice.
    return (
        isinstance(column_type, sa.Numeric)
        and not isinstance(column_type, sa.Float)
        and column_type.precision == precision
        and (column_type.scale or 0) == scale
    )


def _refuse_what_will_not_fit(bind, pending) -> None:
    """Stop before the first ALTER if any value cannot be stored afterwards.

    Rounded first, because that is what the cast does: 999999.99996 fits
    NUMERIC(10, 4) as a double but rounds to a million, which does not.
    ``NaN`` compares greater than every number in PostgreSQL, so it is let
    through by name -- a NUMERIC column holds it.
    """
    problems = []
    for table, column, precision, scale in pending:
        limit = 10 ** (precision - scale)
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL '  # nosec B608 # table and column come from the _MONEY_COLUMNS constant
                "AND \"{c}\" <> 'NaN'::double precision "
                "AND CASE WHEN abs(\"{c}\") = 'Infinity'::double precision "
                "    THEN true "
                '    ELSE abs(round("{c}"::numeric, {s})) >= {limit} END'.format(
                    t=table, c=column, s=scale, limit=limit
                )
            )
        ).scalar()
        if count:
            problems.append(
                "%s.%s: %d value(s) do not fit NUMERIC(%d, %d)"
                % (table, column, count, precision, scale)
            )
    if problems:
        raise RuntimeError(
            "0080_money_numeric changed nothing, because it would have had to "
            "change a price to go on. Correct or clear these values and run "
            "the upgrade again: " + "; ".join(problems)
        )


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    insp = sa.inspect(bind)

    pending = [
        (table, column, precision, scale)
        for table, column, precision, scale in _MONEY_COLUMNS
        if _is_float(_column_type(insp, table, column))
    ]
    _refuse_what_will_not_fit(bind, pending)

    for table, column, precision, scale in pending:
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE numeric({p}, {s}) '
            'USING round("{c}"::numeric, {s})'.format(
                t=table, c=column, p=precision, s=scale
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    insp = sa.inspect(bind)

    for table, column, precision, scale in _MONEY_COLUMNS:
        if _is_numeric(_column_type(insp, table, column), precision, scale):
            op.execute(
                'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE double precision '
                'USING "{c}"::double precision'.format(t=table, c=column)
            )
