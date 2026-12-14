"""Normalize every ``inventory`` column to double precision (#221).

The on-hand quantity column had drifted into three different types across the
sibling ingredient tables:

* String  - recipe_hops, inventory_hops, recipe_yeasts, recipe_miscs,
            recipe_fermentables
* Integer - inventory_miscs, water
* Float   - inventory_fermentables

Text quantities cannot be summed, compared or filtered reliably (``'9' > '10'``
is true as text), which is a data-integrity landmine for the stock and
availability logic. Every one of them becomes ``double precision``, matching the
sibling ``amount`` columns and the ``Optional[float]`` API contract.

The String -> numeric conversion uses a defensive cast: every character that is
not a digit, dot or minus is stripped, and the result is only cast when it is a
well-formed number; anything else becomes NULL rather than aborting the ALTER.

    '4.5 kg' -> 4.5      '18.0' -> 18.0      '-3' -> -3.0
    ''       -> NULL     'n/a'  -> NULL      '1.2.3' -> NULL

A European-style '1,5' has its comma stripped and becomes 15, treating the comma
as a thousands separator. Measured against a copy of live before shipping: 525
non-null text values across the five String columns, of which **0** would be
nulled and 0 would even change their text - every stored value is already
canonical numeric text. So on live this cast is lossless.

Postgres only: SQLite cannot run ``ALTER ... TYPE ... USING``, and a fresh
SQLite database materialises these columns from the models as Float anyway.

Revision ID: 0043_inventory_numeric
Revises: 0042_seed_catalog
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0043_inventory_numeric"
down_revision = "0042_seed_catalog"
branch_labels = None
depends_on = None

COLUMN = "inventory"

# Every table carrying an ``inventory`` column, with its pre-0043 type. The
# upgrade detects the live type by introspection, so it also copes with a
# database that drifted; the map only drives the downgrade.
_INVENTORY_COLS = [
    ("recipe_hops", "String"),
    ("inventory_hops", "String"),
    ("recipe_yeasts", "String"),
    ("recipe_miscs", "String"),
    ("recipe_fermentables", "String"),
    ("inventory_miscs", "Integer"),
    ("water", "Integer"),
    ("inventory_fermentables", "Float"),
]

_CLEAN = "regexp_replace({col}, '[^0-9.-]', '', 'g')".format(col=COLUMN)
_STRING_USING = (
    "CASE WHEN {clean} ~ '^-?[0-9]+(\\.[0-9]+)?$' "
    "THEN {clean}::double precision ELSE NULL END".format(clean=_CLEAN)
)
_NUMERIC_USING = "{col}::double precision".format(col=COLUMN)


def _has_column(bind, table: str, column: str) -> bool:
    insp = sa.inspect(bind)
    if not insp.has_table(table):
        return False
    return column in [c["name"] for c in insp.get_columns(table)]


def _is_text_column(bind, table: str, column: str) -> bool:
    for col in sa.inspect(bind).get_columns(table):
        if col["name"] == column:
            return isinstance(col["type"], sa.String)
    return False


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table, _original in _INVENTORY_COLS:
        if not _has_column(bind, table, COLUMN):
            continue
        using = (
            _STRING_USING if _is_text_column(bind, table, COLUMN) else _NUMERIC_USING
        )
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN {c} TYPE double precision '
            "USING {u}".format(t=table, c=COLUMN, u=using)
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table, original in _INVENTORY_COLS:
        if not _has_column(bind, table, COLUMN):
            continue
        if original == "String":
            op.execute(
                'ALTER TABLE "{t}" ALTER COLUMN {c} TYPE varchar '
                "USING {c}::text".format(t=table, c=COLUMN)
            )
        elif original == "Integer":
            # Lossy by nature: a fraction stored while the column was double
            # precision cannot survive a trip back to integer.
            op.execute(
                'ALTER TABLE "{t}" ALTER COLUMN {c} TYPE integer '
                "USING round({c})::integer".format(t=table, c=COLUMN)
            )
        # Float columns were already double precision - nothing to revert.
