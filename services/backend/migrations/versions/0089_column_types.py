"""Columns that could not hold what the app puts in them (#604, #558, #602, #607).

Five changes, one revision, because they are one kind of bug: a column whose
type or absence loses part of a value that the rest of the app carries whole.

==========================  ==================  =================================
table                       column              change
==========================  ==================  =================================
``inventory_miscs``         ``amount``          INTEGER -> DOUBLE PRECISION
``inventory_miscs``         ``time``            INTEGER -> DOUBLE PRECISION
``inventory_miscs``         ``batch_size``      INTEGER -> DOUBLE PRECISION
``recipe_fermentables``     ``color``           INTEGER -> DOUBLE PRECISION
``inventory_fermentables``  ``color``           INTEGER -> DOUBLE PRECISION
``inventory_fermentables``  ``add_after_boil``  new, BOOLEAN NULL
``stock_transactions``      ``unit_cost``       NUMERIC(10, 4) -> NUMERIC(14, 8)
``wanted_items``            ``received_unit``   new, VARCHAR(20) NULL
==========================  ==================  =================================

**1. A batch's misc keeps its decimals (#604 item 3).** ``inventory_miscs`` is
the batch's copy of ``recipe_miscs``, whose ``amount``, ``time`` and
``batch_size`` are DOUBLE PRECISION. The copy's were INTEGER, so PostgreSQL
rounded on the way in (to the nearest whole number, a half to the even one:
2.5 g of Irish moss became 2, 2.37 g of gypsum 2, 0.4 g of anything 0).
``integer -> double precision`` is exact; no value changes by the cast.

*The rows that were already rounded* get their decimals back where the batch
still knows them: a misc row whose batch's snapshot recipe has **exactly one**
misc of that name (any case or spacing), on a batch with exactly one such row,
takes the snapshot's value in each of the three columns where the snapshot's
has decimals and the batch's is the whole number next to it (no more than 0.5
away -- what either rounding makes of it). That is the difference
``batch_service._same`` allowed for until now, to tell the rounding from a
planning edit; with the decimals back it no longer has to. Everything else is
left as the whole number it is: a name the snapshot has twice or not at all, a
value more than 0.5 away (a planning edit), a snapshot value that is itself
whole.

**2. A malt's colour keeps its decimals (#558 item 2).** ``color`` is SRM on
both tables. As INTEGER a 1.6 SRM pale malt was stored as 2. Exact cast, no
value changes. The decimals lost so far are not recovered -- they were never
stored (and the Brewfather import cut them before the column could, which the
same release fixes) -- so an imported malt stays whole until it is imported
again.

**3. "Add after boil" on the batch's fermentable (#602 item 1).** The recipe's
row has had the flag since the baseline; the batch's copy had no column for
it, so fruit in the fermenter counted towards the mash efficiency. The new
column is nullable, and NULL means "not known".

*Backfill*, for every existing batch row: the flag of the fermentable(s) of
the same name (any case or spacing) in the batch's snapshot recipe, when they
all carry the same one -- every one TRUE, or every one FALSE. When the
snapshot has no fermentable of that name, or none of them says (a snapshot
filled from the batch's own rows by the one-off #577 backfill has no
flags), the same question goes to the recipe the snapshot was made
from. A name whose rows disagree -- or where some say and some do not -- is
left NULL, and ``brew_losses.batch_grain_bill`` goes on reading it by name
from the snapshot at request time, as it has since #601. A row of no batch,
or of a batch with no recipe, stays NULL too.

**4. The ledger's unit cost keeps eight decimals (#607 item 3).** The unit is
a gram for hops and for malt bought by weight: 38.90 for a 25 kg sack is
0.001556 a gram, which NUMERIC(10, 4) stored as 0.0016 -- 40.00 the sack, and
every average taken from the row 3 % high. NUMERIC(14, 8) keeps the same six
integer digits. The cast is exact: 0.0016 becomes 0.00160000.

*Recompute.* ``total_cost`` was worked out from the unit cost before it was
rounded, so it still knows the price. A row's unit cost becomes
``total_cost / |quantity|`` to eight places when **both** hold:

a. the stored unit cost is exactly that figure rounded to four places -- so
   the two are one price, and the stored one is the old column's rounding of
   it (not, say, a total that includes shipping);
b. stored unit cost x quantity no longer comes to the stored total to the
   cent -- so it is a row the rounding actually damaged. A unit cost that was
   entered with four decimals or fewer always reproduces its total, and is
   never touched.

Under (a) the new value differs from the old by less than 0.00005 and rounds
back to it, and new value x quantity is the stored total. ``total_cost``,
``quantity`` and every other column are never written. Rows with no total, no
unit cost or a quantity of 0 are left alone.

**5. The unit a shopping-list row was received in (#607 item 2).**
``received_quantity`` had no unit of its own, so two packs received as 200 g
read "200 pkg". The new column is written on receive.

*Backfill*, for a row that has a ``received_quantity``: the unit of the
purchase(s) on the ledger with this row as their order and that quantity, when
they agree on one. A row whose purchase is gone stays NULL, and the page shows
the row's own unit as it did.

Every data step logs how many rows it changed.

Safe to re-run: a column already of the new type is not altered and a column
already there is not added, and the data steps run only in the run that makes
their schema change -- so a second run does nothing at all.

The type changes are PostgreSQL only, like ``0080`` and ``0085``: SQLite has
no ``ALTER COLUMN TYPE`` and does not enforce a declared type, and a fresh
SQLite database gets these columns from the models. The two new columns and
their backfills run on either.

Five small tables; each ``ALTER ... TYPE`` rewrites its table under an ACCESS
EXCLUSIVE lock for milliseconds.

The downgrade drops the two new columns (what they held goes with them),
rounds ``unit_cost`` back to four places -- which, by (a), gives every
recomputed row the value it had -- and casts the five number columns back to
INTEGER with the cast the old column applied to every value the app wrote to
it (``double precision -> integer``: the nearest whole number, a half to the
even one), so a misc that took its decimals back is the whole number it was.
It logs how many values each rounding changes. A value the old type cannot
hold stops the downgrade before anything is altered.

Revision ID: 0089_column_types
Revises: 0088_drop_inv_txn_created_by
Create Date: 2026-12-12
"""

import logging
from decimal import ROUND_HALF_UP, Decimal

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0089_column_types"
down_revision = "0088_drop_inv_txn_created_by"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

# (table, column): INTEGER -> DOUBLE PRECISION.
_TO_FLOAT = (
    ("inventory_miscs", "amount"),
    ("inventory_miscs", "time"),
    ("inventory_miscs", "batch_size"),
    ("recipe_fermentables", "color"),
    ("inventory_fermentables", "color"),
)
_MISC_COLUMNS = ("amount", "time", "batch_size")

LEDGER = "stock_transactions"
UNIT_COST = "unit_cost"
OLD_PRECISION, OLD_SCALE = 10, 4
NEW_PRECISION, NEW_SCALE = 14, 8

_FOUR_PLACES = Decimal(1).scaleb(-OLD_SCALE)
_EIGHT_PLACES = Decimal(1).scaleb(-NEW_SCALE)
_CENT = Decimal("0.01")

# What INTEGER holds; a double past it cannot be cast back.
_INT_LIMIT = 2147483647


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


def _has_column(insp, table: str, column: str) -> bool:
    return _column_type(insp, table, column) is not None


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


def _name_key(name) -> str:
    return (name or "").strip().lower()


# --------------------------------------------------------------------------
# 1. a batch's misc gets its decimals back
# --------------------------------------------------------------------------


def _restore_misc_decimals(bind, columns) -> None:
    """Un-round the batch misc rows whose snapshot still has the decimals."""
    batch_rows = bind.execute(
        sa.text(
            "SELECT m.id, m.name, m.batch_id, b.recipe_id, m.amount, m.time, "
            "m.batch_size FROM inventory_miscs m "
            "JOIN batches b ON b.id = m.batch_id "
            "WHERE b.recipe_id IS NOT NULL ORDER BY m.id"
        )
    ).mappings().all()
    if not batch_rows:
        return
    snapshot_rows = bind.execute(
        sa.text(
            "SELECT recipe_id, name, amount, time, batch_size FROM recipe_miscs "
            "WHERE recipe_id IN (SELECT recipe_id FROM batches "
            "WHERE recipe_id IS NOT NULL) ORDER BY id"
        )
    ).mappings().all()

    in_snapshot = {}
    for row in snapshot_rows:
        in_snapshot.setdefault((row["recipe_id"], _name_key(row["name"])), []).append(row)
    in_batch = {}
    for row in batch_rows:
        in_batch.setdefault((row["batch_id"], _name_key(row["name"])), []).append(row)

    restored = 0
    for row in batch_rows:
        key = _name_key(row["name"])
        if len(in_batch[(row["batch_id"], key)]) != 1:
            continue
        matches = in_snapshot.get((row["recipe_id"], key), ())
        if len(matches) != 1:
            continue
        values = {}
        for column in columns:
            planned, stored = matches[0][column], row[column]
            if planned is None or stored is None:
                continue
            planned = float(planned)
            if planned != planned or planned in (float("inf"), float("-inf")):
                continue
            if planned == int(planned):
                continue  # nothing was lost
            if abs(float(stored) - planned) <= 0.5:
                values[column] = planned
        if not values:
            continue
        bind.execute(
            sa.text(
                "UPDATE inventory_miscs SET "  # nosec B608 # the columns are module constants
                + ", ".join('"{c}" = :{c}'.format(c=column) for column in values)
                + " WHERE id = :row_id"
            ),
            dict(values, row_id=row["id"]),
        )
        restored += 1
    log.info(
        "0089: %d batch misc row(s) took their decimals back from the batch's "
        "snapshot recipe",
        restored,
    )


# --------------------------------------------------------------------------
# 3. "add after boil", from the snapshot or the recipe it was made from
# --------------------------------------------------------------------------


def _backfill_add_after_boil(bind) -> None:
    rows = bind.execute(
        sa.text(
            "SELECT f.id, f.name, b.recipe_id, r.origin_recipe_id "
            "FROM inventory_fermentables f "
            "JOIN batches b ON b.id = f.batch_id "
            "LEFT JOIN recipes r ON r.id = b.recipe_id "
            "WHERE f.add_after_boil IS NULL ORDER BY f.id"
        )
    ).mappings().all()
    if not rows:
        return
    flags = {}
    for recipe_id, name, flag in bind.execute(
        sa.text("SELECT recipe_id, name, add_after_boil FROM recipe_fermentables")
    ):
        flags.setdefault((recipe_id, _name_key(name)), []).append(
            None if flag is None else bool(flag)
        )

    def decide(recipe_id, key):
        """``(decided, flag)``: not decided means "ask the next recipe"."""
        found = flags.get((recipe_id, key)) if recipe_id is not None else None
        if not found or all(flag is None for flag in found):
            return False, None
        if None in found or len(set(found)) != 1:
            return True, None  # they disagree: left for the read-time rule
        return True, found[0]

    updates = []
    for row in rows:
        key = _name_key(row["name"])
        decided, flag = decide(row["recipe_id"], key)
        if not decided:
            decided, flag = decide(row["origin_recipe_id"], key)
        if flag is not None:
            updates.append({"row_id": row["id"], "flag": flag})

    if updates:
        table = sa.table(
            "inventory_fermentables",
            sa.column("id", sa.Integer),
            sa.column("add_after_boil", sa.Boolean),
        )
        bind.execute(
            table.update()
            .where(table.c.id == sa.bindparam("row_id"))
            .values(add_after_boil=sa.bindparam("flag")),
            updates,
        )
    log.info(
        "0089: add_after_boil set on %d of %d batch fermentable row(s) "
        "(%d of them TRUE); the rest stay NULL",
        len(updates),
        len(rows),
        sum(1 for update in updates if update["flag"]),
    )


# --------------------------------------------------------------------------
# 4. the unit cost a total still knows
# --------------------------------------------------------------------------


def _decimal(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(repr(value))


def _recompute_unit_costs(bind) -> None:
    """Rule (a) and (b) of the module docstring. Never writes ``total_cost``."""
    rows = bind.execute(
        sa.text(
            "SELECT id, quantity, unit_cost, total_cost FROM stock_transactions "
            "WHERE unit_cost IS NOT NULL AND total_cost IS NOT NULL "
            "AND quantity <> 0 ORDER BY id"
        )
    ).all()
    if not rows:
        return
    updates = []
    for row_id, quantity, unit_cost, total_cost in rows:
        quantity = abs(_decimal(quantity))
        unit_cost, total_cost = _decimal(unit_cost), _decimal(total_cost)
        if not (quantity.is_finite() and unit_cost.is_finite() and total_cost.is_finite()):
            continue
        exact = total_cost / quantity
        if exact.quantize(_FOUR_PLACES, rounding=ROUND_HALF_UP) != unit_cost:
            continue  # (a) not the same price
        if (unit_cost * quantity).quantize(_CENT, rounding=ROUND_HALF_UP) == total_cost:
            continue  # (b) the stored unit cost still gives the total
        updates.append(
            {
                "row_id": row_id,
                "unit_cost": exact.quantize(_EIGHT_PLACES, rounding=ROUND_HALF_UP),
            }
        )
    if updates:
        bind.execute(
            sa.text("UPDATE stock_transactions SET unit_cost = :unit_cost WHERE id = :row_id"),
            updates,
        )
    log.info(
        "0089: unit_cost recomputed from total_cost / quantity on %d of %d "
        "ledger row(s) that have both; total_cost untouched",
        len(updates),
        len(rows),
    )


# --------------------------------------------------------------------------
# 5. the unit a row was received in, from its purchase
# --------------------------------------------------------------------------


def _backfill_received_unit(bind) -> None:
    rows = bind.execute(
        sa.text(
            "SELECT id, received_quantity FROM wanted_items "
            "WHERE received_quantity IS NOT NULL AND received_unit IS NULL ORDER BY id"
        )
    ).all()
    if not rows:
        return
    units = {}
    for order_id, quantity, unit in bind.execute(
        sa.text(
            "SELECT order_id, quantity, unit FROM stock_transactions "
            "WHERE order_id IS NOT NULL AND transaction_type = 'purchase'"
        )
    ):
        units.setdefault((order_id, abs(float(quantity))), set()).add(unit)

    updates = []
    for row_id, received_quantity in rows:
        found = units.get((row_id, abs(float(received_quantity))), set())
        if len(found) == 1:
            (unit,) = found
            if unit:
                updates.append({"row_id": row_id, "unit": unit})
    if updates:
        bind.execute(
            sa.text("UPDATE wanted_items SET received_unit = :unit WHERE id = :row_id"),
            updates,
        )
    log.info(
        "0089: received_unit taken from the purchase on %d of %d received "
        "shopping-list row(s)",
        len(updates),
        len(rows),
    )


# --------------------------------------------------------------------------
# upgrade
# --------------------------------------------------------------------------


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    postgres = bind.dialect.name == "postgresql"

    to_float = [
        (table, column)
        for table, column in _TO_FLOAT
        if postgres and _is_integer(_column_type(insp, table, column))
    ]
    widen = postgres and _is_numeric(
        _column_type(insp, LEDGER, UNIT_COST), OLD_PRECISION, OLD_SCALE
    )
    add_flag = insp.has_table("inventory_fermentables") and not _has_column(
        insp, "inventory_fermentables", "add_after_boil"
    )
    add_unit = insp.has_table("wanted_items") and not _has_column(
        insp, "wanted_items", "received_unit"
    )

    # The schema first, then the rows.
    for table in sorted({table for table, _column in to_float}):
        op.execute(
            'ALTER TABLE "{t}" '.format(t=table)
            + ", ".join(
                'ALTER COLUMN "{c}" TYPE double precision '
                'USING "{c}"::double precision'.format(c=column)
                for owner, column in to_float
                if owner == table
            )
        )
    if widen:
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE numeric({p}, {s})'.format(
                t=LEDGER, c=UNIT_COST, p=NEW_PRECISION, s=NEW_SCALE
            )
        )
    if add_flag:
        op.add_column(
            "inventory_fermentables",
            sa.Column("add_after_boil", sa.Boolean(), nullable=True),
        )
    if add_unit:
        op.add_column(
            "wanted_items", sa.Column("received_unit", sa.String(length=20), nullable=True)
        )

    misc_columns = [
        column for table, column in to_float if table == "inventory_miscs"
    ]
    if misc_columns:
        _restore_misc_decimals(bind, misc_columns)
    if add_flag:
        _backfill_add_after_boil(bind)
    if widen:
        _recompute_unit_costs(bind)
    if add_unit:
        _backfill_received_unit(bind)


# --------------------------------------------------------------------------
# downgrade
# --------------------------------------------------------------------------


def _refuse_what_will_not_go_back(bind, to_integer, narrow) -> None:
    """Stop before the first ALTER if a value does not fit the old type."""
    problems = []
    for table, column in to_integer:
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL AND ('  # nosec B608 # table and column come from the _TO_FLOAT constant
                "\"{c}\" = 'NaN'::double precision "
                "OR abs(\"{c}\") = 'Infinity'::double precision "
                'OR abs("{c}") >= {limit} + 0.5)'.format(
                    t=table, c=column, limit=_INT_LIMIT
                )
            )
        ).scalar()
        if count:
            problems.append(
                "%s.%s: %d value(s) do not fit INTEGER" % (table, column, count)
            )
    if narrow:
        limit = 10 ** (OLD_PRECISION - OLD_SCALE)
        count = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" IS NOT NULL '  # nosec B608 # table and column are module constants
                "AND \"{c}\" <> 'NaN'::numeric "
                'AND abs(round("{c}", {s})) >= {limit}'.format(
                    t=LEDGER, c=UNIT_COST, s=OLD_SCALE, limit=limit
                )
            )
        ).scalar()
        if count:
            problems.append(
                "%s.%s: %d value(s) do not fit NUMERIC(%d, %d)"
                % (LEDGER, UNIT_COST, count, OLD_PRECISION, OLD_SCALE)
            )
    if problems:
        raise RuntimeError(
            "0089_column_types downgraded nothing, because it would have had "
            "to drop a value to go on. Correct or clear these values and run "
            "the downgrade again: " + "; ".join(problems)
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    postgres = bind.dialect.name == "postgresql"

    to_integer = [
        (table, column)
        for table, column in _TO_FLOAT
        if postgres and _is_float(_column_type(insp, table, column))
    ]
    narrow = postgres and _is_numeric(
        _column_type(insp, LEDGER, UNIT_COST), NEW_PRECISION, NEW_SCALE
    )
    if postgres:
        _refuse_what_will_not_go_back(bind, to_integer, narrow)

    if _has_column(insp, "wanted_items", "received_unit"):
        with op.batch_alter_table("wanted_items") as batch:
            batch.drop_column("received_unit")
    if _has_column(insp, "inventory_fermentables", "add_after_boil"):
        with op.batch_alter_table("inventory_fermentables") as batch:
            batch.drop_column("add_after_boil")

    if narrow:
        rounded = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" <> round("{c}", {s})'.format(  # nosec B608 # table and column are module constants
                    t=LEDGER, c=UNIT_COST, s=OLD_SCALE
                )
            )
        ).scalar()
        if rounded:
            log.info(
                "0089 downgrade: rounding %d %s.%s value(s) to %d decimals",
                rounded,
                LEDGER,
                UNIT_COST,
                OLD_SCALE,
            )
        op.execute(
            'ALTER TABLE "{t}" ALTER COLUMN "{c}" TYPE numeric({p}, {s}) '
            'USING round("{c}", {s})'.format(
                t=LEDGER, c=UNIT_COST, p=OLD_PRECISION, s=OLD_SCALE
            )
        )

    for table, column in to_integer:
        rounded = bind.execute(
            sa.text(
                'SELECT count(*) FROM "{t}" WHERE "{c}" <> trunc("{c}")'.format(  # nosec B608 # table and column come from the _TO_FLOAT constant
                    t=table, c=column
                )
            )
        ).scalar()
        if rounded:
            log.info(
                "0089 downgrade: rounding %d %s.%s value(s) to a whole number",
                rounded,
                table,
                column,
            )
    for table in sorted({table for table, _column in to_integer}):
        op.execute(
            'ALTER TABLE "{t}" '.format(t=table)
            + ", ".join(
                # The plain cast, not ``round()``: it is what PostgreSQL did
                # to every double the app wrote to the INTEGER column.
                'ALTER COLUMN "{c}" TYPE integer USING "{c}"::integer'.format(c=column)
                for owner, column in to_integer
                if owner == table
            )
        )
