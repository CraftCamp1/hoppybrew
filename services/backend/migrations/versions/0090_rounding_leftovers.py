"""Rounding leftovers (#622) and the library SRM of EBC 0 (#618).

What ``0089_column_types`` left: two more columns that round what the app puts
in them, and two kinds of row that an app bug left short of a value the row
itself still knows.

==========================  ==================  ==============================
table                       column              change
==========================  ==================  ==============================
``supplier_products``       ``price_per_unit``  NUMERIC(10, 4) -> NUMERIC(14, 8)
``recipe_hops``             ``time``            INTEGER -> DOUBLE PRECISION
``inventory_hops``          ``time``            INTEGER -> DOUBLE PRECISION
``beer_styles``             ``ibu_min/_max``    data only (NUMERIC since 0085)
``library_fermentables``    ``color_srm_*``     data only
==========================  ==================  ==============================

**1. A product's price per gram keeps eight decimals (#622 item 1).**
``price_per_unit`` is ``price / package_size_value`` -- the price of a gram or
a millilitre -- and NUMERIC(10, 4) stored 38.90 for a 25 kg sack as 0.0016,
the rounding #607 found on the ledger's unit cost. NUMERIC(14, 8) keeps the
same six integer digits. The cast is exact.

*Recompute.* A row's ``price_per_unit`` becomes ``price /
package_size_value`` to eight places when both are there (size above 0) and
the stored value is exactly that figure rounded to four places -- it is the
old column's rounding of that very price. A value that is something else (a
per-kg price the shop quoted apart from the pack's) is left as it is, and so
is every other column. A scrape writes the column again anyway; this is for
the products not scraped since.

**2. A hop's time keeps its decimals (#622 item 4).** BeerXML's hop TIME is
a float; the columns were INTEGER, so PostgreSQL rounded 7.5 minutes to 8 (a
half to the even number), and a fractional value on SQLite failed the ``int``
response schema. Both the recipe's row and the batch's copy become DOUBLE
PRECISION, the type ``recipe_miscs.time`` has. The cast is exact.

*Restore.* A row whose own ``display_time`` states the minutes with decimals
("7.5 min", "7.5") and whose ``time`` is the whole number next to it (no more
than 0.5 away) takes the number from ``display_time``. The BeerXML import
writes both from the same file; the batch's copy carries its recipe row's
``display_time``. Nothing else is guessed: a hop imported from Brewfather had
its time cut by ``int()`` before the column could and has no
``display_time``, so it stays whole.

**3. A Brewfather style's IBU keeps its decimals (#622 item 2).** The import
read ``ibuMin``/``ibuMax`` with ``int()`` after 0085 made the columns NUMERIC,
so 18.5 was stored as 18. No type change.

*Restore.* The import keeps Brewfather's style block on each recipe as text
(``styles``, one row per recipe), so the decimals are still there. A
``beer_styles`` value takes the IBU from the ``styles`` rows of the recipes
that point at that style when every one of them gives the same number, it has
decimals, and the stored value is that number cut to a whole one, as
``int()`` cut it. Two decimals, the column's.

**4. The SRM of a library fermentable created with EBC 0 (#618).**
``create_fermentable`` derived the SRM only from an EBC that was truthy, so
EBC 0 stored SRM NULL. No type change. *Fill*: ``color_srm_min`` (``_max``)
becomes 0 where ``color_ebc_min`` (``_max``) is 0 and the SRM is NULL --
0 / 1.97.

Every data step logs how many rows it changed, of how many it looked at.

Safe to re-run: a column already of the new type is not altered. Steps 1 and
2 run only in the run that makes their type change, so a second run does not
"repair" what the app has written since. Steps 3 and 4 have no type change to
go with them and run every time; each changes only a row that still has the
exact damage it describes, which the fixed app no longer makes, so a second
run finds nothing.

The type changes are PostgreSQL only, like ``0080``, ``0085`` and ``0089``:
SQLite has no ``ALTER COLUMN TYPE``, does not enforce a declared type and so
never rounded, and a fresh SQLite database gets these columns from the models.
Steps 3 and 4 run on either.

Four small tables; each ``ALTER ... TYPE`` rewrites its table under an ACCESS
EXCLUSIVE lock for milliseconds.

The downgrade rounds ``price_per_unit`` back to four places (every recomputed
row gets the value it had) and casts the two hop times back to INTEGER with
the cast the old column applied (a half to the even number), so a time that
took its decimals back is the whole number it was. It logs how many values
each rounding changes, and a value the old type cannot hold stops it before
anything is altered. Steps 3 and 4 are not undone: the old schema holds those
values as they are, and the old app reads them.

Revision ID: 0090_rounding_leftovers
Revises: 0089_column_types
Create Date: 2026-12-12
"""

import logging
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0090_rounding_leftovers"
down_revision = "0089_column_types"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

PRODUCTS = "supplier_products"
PRICE_PER_UNIT = "price_per_unit"
OLD_PRECISION, OLD_SCALE = 10, 4
NEW_PRECISION, NEW_SCALE = 14, 8

HOP_TABLES = ("recipe_hops", "inventory_hops")
HOP_TIME = "time"

IBU_COLUMNS = ("ibu_min", "ibu_max")
IBU_SCALE = 2
IBU_LIMIT = Decimal(10) ** (6 - IBU_SCALE)  # NUMERIC(6, 2)

_FOUR_PLACES = Decimal(1).scaleb(-OLD_SCALE)
_EIGHT_PLACES = Decimal(1).scaleb(-NEW_SCALE)
_TWO_PLACES = Decimal(1).scaleb(-IBU_SCALE)

# What INTEGER holds; a double past it cannot be cast back.
_INT_LIMIT = 2147483647

# "7.5", "7.5 min", "7,5 mins", "7.5 minutes": minutes, the unit of ``time``.
_MINUTES = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*(?:m|min|mins|minute|minutes)?\.?\s*$", re.IGNORECASE
)


# --------------------------------------------------------------------------
# reflection
# --------------------------------------------------------------------------


def _column_type(insp, table: str, column: str):
    """The reflected type of ``table.column``, or ``None`` if it is not there."""
    if not insp.has_table(table):
        return None
    for col in insp.get_columns(table):
        if col["name"] == column:
            return col["type"]
    return None


def _is_integer(column_type) -> bool:
    return isinstance(column_type, sa.Integer)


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


def _decimal(value):
    """``value`` as a finite Decimal, or ``None``."""
    if value is None:
        return None
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


# --------------------------------------------------------------------------
# 1. a product's price per gram, from its price and its size
# --------------------------------------------------------------------------


def _recompute_prices_per_unit(bind) -> None:
    rows = bind.execute(
        sa.text(
            "SELECT id, price, package_size_value, price_per_unit FROM supplier_products "
            "WHERE price IS NOT NULL AND package_size_value > 0 "
            "AND price_per_unit IS NOT NULL ORDER BY id"
        )
    ).all()
    updates = []
    for row_id, price, size, stored in rows:
        price, size, stored = _decimal(price), _decimal(size), _decimal(stored)
        if price is None or size is None or stored is None:
            continue
        exact = price / size
        if exact.quantize(_FOUR_PLACES, rounding=ROUND_HALF_UP) != stored:
            continue  # not the old column's rounding of this price
        new = exact.quantize(_EIGHT_PLACES, rounding=ROUND_HALF_UP)
        if new != stored:
            updates.append({"row_id": row_id, "value": new})
    if updates:
        bind.execute(
            sa.text("UPDATE supplier_products SET price_per_unit = :value WHERE id = :row_id"),
            updates,
        )
    log.info(
        "0090: price_per_unit recomputed from price / package_size_value on %d "
        "of %d supplier product(s) that have all three",
        len(updates),
        len(rows),
    )


# --------------------------------------------------------------------------
# 2. a hop's time, from its own display_time
# --------------------------------------------------------------------------


def _minutes(display_time):
    """The minutes ``display_time`` states, if it states them with decimals."""
    match = _MINUTES.match(display_time or "")
    if not match:
        return None
    minutes = float(match.group(1).replace(",", "."))
    return None if minutes == int(minutes) else minutes


def _restore_hop_times(bind, table: str) -> None:
    rows = bind.execute(
        sa.text(
            'SELECT id, time, display_time FROM "{t}" '  # nosec B608 # the table is a module constant
            "WHERE time IS NOT NULL AND display_time IS NOT NULL "
            "AND display_time <> '' ORDER BY id".format(t=table)
        )
    ).all()
    updates = []
    for row_id, stored, display_time in rows:
        minutes = _minutes(display_time)
        if minutes is not None and abs(float(stored) - minutes) <= 0.5:
            updates.append({"row_id": row_id, "minutes": minutes})
    if updates:
        bind.execute(
            sa.text(
                'UPDATE "{t}" SET time = :minutes WHERE id = :row_id'.format(  # nosec B608 # the table is a module constant
                    t=table
                )
            ),
            updates,
        )
    log.info(
        "0090: %s.time took its decimals back from display_time on %d of %d "
        "row(s) that have both",
        table,
        len(updates),
        len(rows),
    )


# --------------------------------------------------------------------------
# 3. a Brewfather style's IBU, from the recipes' copy of the style
# --------------------------------------------------------------------------


def _restore_style_ibus(bind) -> None:
    insp = sa.inspect(bind)
    if not all(insp.has_table(t) for t in ("beer_styles", "recipes", "styles")):
        return
    rows = bind.execute(
        sa.text(
            "SELECT b.id, b.ibu_min, b.ibu_max, s.ibu_min, s.ibu_max "
            "FROM beer_styles b JOIN recipes r ON r.style_id = b.id "
            "JOIN styles s ON s.recipe_id = r.id ORDER BY b.id, s.id"
        )
    ).all()
    stored = {}
    sources = {}
    for style_id, stored_min, stored_max, source_min, source_max in rows:
        stored[style_id] = dict(zip(IBU_COLUMNS, (stored_min, stored_max)))
        for column, text in zip(IBU_COLUMNS, (source_min, source_max)):
            if text is not None and str(text).strip() != "":
                sources.setdefault((style_id, column), []).append(text)

    changed_styles = set()
    for (style_id, column), texts in sources.items():
        values = {_decimal(text) for text in texts}
        if len(values) != 1 or None in values:
            continue  # the recipes disagree, or one is not a number
        (value,) = values
        current = _decimal(stored[style_id][column])
        if current is None or value == value.to_integral_value():
            continue  # nothing to restore, or nothing was lost
        restored = value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
        if restored == restored.to_integral_value() or abs(restored) >= IBU_LIMIT:
            continue
        # ``int()`` cut towards zero: 18.5 became 18, never 19.
        if current != Decimal(int(value)):
            continue
        bind.execute(
            sa.text(
                "UPDATE beer_styles SET {c} = :value WHERE id = :style_id".format(  # nosec B608 # the column is a module constant
                    c=column
                )
            ),
            {"value": restored, "style_id": style_id},
        )
        changed_styles.add(style_id)
    log.info(
        "0090: beer_styles IBU took its decimals back from the recipes' copy "
        "on %d of %d style(s) that recipes keep a copy of",
        len(changed_styles),
        len(stored),
    )


# --------------------------------------------------------------------------
# 4. the SRM of EBC 0
# --------------------------------------------------------------------------


def _fill_srm_of_ebc_zero(bind) -> None:
    if not sa.inspect(bind).has_table("library_fermentables"):
        return
    counts = []
    for bound in ("min", "max"):
        result = bind.execute(
            sa.text(
                "UPDATE library_fermentables SET color_srm_{b} = 0 "  # nosec B608 # the bound is a literal of this function
                "WHERE color_ebc_{b} = 0 AND color_srm_{b} IS NULL".format(b=bound)
            )
        )
        counts.append(result.rowcount)
    log.info(
        "0090: SRM 0 filled in beside EBC 0 on library fermentables: "
        "%d color_srm_min, %d color_srm_max",
        *counts,
    )


# --------------------------------------------------------------------------
# upgrade
# --------------------------------------------------------------------------


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    postgres = bind.dialect.name == "postgresql"

    widen = postgres and _is_numeric(
        _column_type(insp, PRODUCTS, PRICE_PER_UNIT), OLD_PRECISION, OLD_SCALE
    )
    hop_tables = [
        table
        for table in HOP_TABLES
        if postgres and _is_integer(_column_type(insp, table, HOP_TIME))
    ]

    # The schema first, then the rows.
    if widen:
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE numeric({p}, {s})'.format(
                t=PRODUCTS, c=PRICE_PER_UNIT, p=NEW_PRECISION, s=NEW_SCALE
            )
        )
    for table in hop_tables:
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE double precision '
            'USING "{c}"::double precision'.format(t=table, c=HOP_TIME)
        )

    if widen:
        _recompute_prices_per_unit(bind)
    for table in hop_tables:
        _restore_hop_times(bind, table)
    _restore_style_ibus(bind)
    _fill_srm_of_ebc_zero(bind)


# --------------------------------------------------------------------------
# downgrade
# --------------------------------------------------------------------------


def _refuse_what_will_not_go_back(bind, narrow, hop_tables) -> None:
    """Stop before the first ALTER if a value does not fit the old type."""
    problems = []
    if narrow:
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL '  # nosec B608 # table and column are module constants
                "AND \"{c}\" <> 'NaN'::numeric "
                'AND abs(round("{c}", {s})) >= {limit}'.format(
                    t=PRODUCTS,
                    c=PRICE_PER_UNIT,
                    s=OLD_SCALE,
                    limit=10 ** (OLD_PRECISION - OLD_SCALE),
                )
            )
        ).scalar()
        if count:
            problems.append(
                "%s.%s: %d value(s) do not fit NUMERIC(%d, %d)"
                % (PRODUCTS, PRICE_PER_UNIT, count, OLD_PRECISION, OLD_SCALE)
            )
    for table in hop_tables:
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL AND ('  # nosec B608 # table and column are module constants
                "\"{c}\" = 'NaN'::double precision "
                "OR abs(\"{c}\") = 'Infinity'::double precision "
                'OR abs("{c}") >= {limit} + 0.5)'.format(t=table, c=HOP_TIME, limit=_INT_LIMIT)
            )
        ).scalar()
        if count:
            problems.append("%s.%s: %d value(s) do not fit INTEGER" % (table, HOP_TIME, count))
    if problems:
        raise RuntimeError(
            "0090_rounding_leftovers downgraded nothing, because it would have "
            "had to drop a value to go on. Correct or clear these values and "
            "run the downgrade again: " + "; ".join(problems)
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    postgres = bind.dialect.name == "postgresql"

    narrow = postgres and _is_numeric(
        _column_type(insp, PRODUCTS, PRICE_PER_UNIT), NEW_PRECISION, NEW_SCALE
    )
    hop_tables = [
        table
        for table in HOP_TABLES
        if postgres and _is_float(_column_type(insp, table, HOP_TIME))
    ]
    if postgres:
        _refuse_what_will_not_go_back(bind, narrow, hop_tables)

    if narrow:
        rounded = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" <> round("{c}", {s})'.format(  # nosec B608 # table and column are module constants
                    t=PRODUCTS, c=PRICE_PER_UNIT, s=OLD_SCALE
                )
            )
        ).scalar()
        log.info(
            "0090 downgrade: rounding %d %s.%s value(s) to %d decimals",
            rounded,
            PRODUCTS,
            PRICE_PER_UNIT,
            OLD_SCALE,
        )
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE numeric({p}, {s}) '
            'USING round("{c}", {s})'.format(
                t=PRODUCTS, c=PRICE_PER_UNIT, p=OLD_PRECISION, s=OLD_SCALE
            )
        )

    for table in hop_tables:
        rounded = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" <> trunc("{c}")'.format(  # nosec B608 # table and column are module constants
                    t=table, c=HOP_TIME
                )
            )
        ).scalar()
        log.info(
            "0090 downgrade: rounding %d %s.%s value(s) to a whole number",
            rounded,
            table,
            HOP_TIME,
        )
        # The plain cast, not ``round()``: it is what PostgreSQL did to every
        # double the app wrote to the INTEGER column.
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE integer '
            'USING "{c}"::integer'.format(t=table, c=HOP_TIME)
        )
