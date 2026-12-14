"""What ``0089_column_types`` does to a PostgreSQL schema and its rows.

``0089`` (#604, #558, #602, #607) changes the type of six columns, adds two,
and has four data steps. Worth proving on a real server, on a database that
looks like live's -- recipes with their batch snapshots, batches with their
own ingredient rows, a ledger with purchases, a shopping list with received
rows:

- every column arrives as the type the model declares, and goes back;
- no existing value is changed by a cast, and no other column of the six
  tables is touched;
- the four data steps change exactly the rows their rule names, and nothing
  when the rule does not hold;
- ``total_cost`` is never written;
- a second run is harmless in both directions;
- the downgrade rounds and says so, gives every row 0089 changed the value it
  had, and stops before altering anything when a value will not go back.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "0089_column_types migration tests",
)

TYPES = "0089_column_types"
PREVIOUS_HEAD = "0088_drop_inv_txn_created_by"
CHAIN_HEAD = chain_head()

# (table, column): INTEGER before, DOUBLE PRECISION after.
NUMBER_COLUMNS = (
    ("inventory_miscs", "amount"),
    ("inventory_miscs", "time"),
    ("inventory_miscs", "batch_size"),
    ("recipe_fermentables", "color"),
    ("inventory_fermentables", "color"),
)

# ``(data_type, numeric_precision, numeric_scale, character_maximum_length,
# is_nullable)`` from information_schema.
INTEGER = ("integer", 32, 0, None, "YES")
DOUBLE = ("double precision", 53, None, None, "YES")
UNIT_COST_BEFORE = ("numeric", 10, 4, None, "YES")
UNIT_COST_AFTER = ("numeric", 14, 8, None, "YES")
FLAG = ("boolean", None, None, None, "YES")
RECEIVED_UNIT = ("character varying", None, None, 20, "YES")

BEFORE = {
    **{pair: INTEGER for pair in NUMBER_COLUMNS},
    ("stock_transactions", "unit_cost"): UNIT_COST_BEFORE,
    ("inventory_fermentables", "add_after_boil"): None,
    ("wanted_items", "received_unit"): None,
}
AFTER = {
    **{pair: DOUBLE for pair in NUMBER_COLUMNS},
    ("stock_transactions", "unit_cost"): UNIT_COST_AFTER,
    ("inventory_fermentables", "add_after_boil"): FLAG,
    ("wanted_items", "received_unit"): RECEIVED_UNIT,
}

# What each table's rows are compared by, with the columns 0089 writes left out.
WRITTEN = {
    "inventory_miscs": ("amount", "time", "batch_size"),
    "recipe_miscs": (),
    "recipe_fermentables": ("color",),
    "inventory_fermentables": ("color", "add_after_boil"),
    "stock_transactions": ("unit_cost",),
    "wanted_items": ("received_unit",),
    "recipes": (),
    "batches": (),
    "stock_items": (),
}


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_coltypes_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            conn.execute(text('DROP DATABASE IF EXISTS "%s"' % name))
        admin.dispose()


def _alembic(engine, command_name, revision):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(backend / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _version(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _set_version(engine, revision):
    with engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": revision})


def _columns(engine):
    """``{(table, column): type tuple or None}`` for the eight columns."""
    found = dict.fromkeys(BEFORE)
    with engine.connect() as conn:
        for table, column in BEFORE:
            row = conn.execute(
                text(
                    "SELECT data_type, numeric_precision, numeric_scale, "
                    "character_maximum_length, is_nullable "
                    "FROM information_schema.columns WHERE table_schema = 'public' "
                    "AND table_name = :t AND column_name = :c"
                ),
                {"t": table, "c": column},
            ).one_or_none()
            found[(table, column)] = tuple(row) if row else None
    return found


def _others(engine):
    """Per table: a checksum of every row with 0089's columns left out."""
    sums = {}
    with engine.connect() as conn:
        for table, written in WRITTEN.items():
            minus = "".join(" - '%s'" % column for column in written)
            sums[table] = tuple(
                conn.execute(
                    text(
                        "SELECT md5(coalesce(string_agg(md5((to_jsonb(t)%s)::text), '' "
                        'ORDER BY id), \'\')), count(*) FROM "%s" t' % (minus, table)
                    )
                ).one()
            )
    return sums


def _values(engine, table, columns, key="name"):
    """``{key: (columns...)}`` for every row of ``table``."""
    with engine.connect() as conn:
        rows = conn.execute(
            text('SELECT "%s", %s FROM "%s" ORDER BY id' % (key, ", ".join(columns), table))
        ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


# --------------------------------------------------------------------------
# a database that looks like live's, at the revision before this one
# --------------------------------------------------------------------------

# name, colour, add_after_boil
WHEAT_BILL = (
    ("Wheat Malt", 2, False),
    ("Pilsner Malt", 2, False),
    ("Raspberry Puree", 3, True),
    # Entered in the app: the recipe form has no "add after boil".
    ("Table Sugar", 0, None),
)

# name, amount, time, batch_size -- as the recipe side holds them
WHEAT_MISCS = (
    ("Irish Moss", 2.5, 15, 23),
    ("Gypsum", 2.37, 60.5, 23.5),
    ("Whirlfloc", 1, 10, 23),
    ("Yeast Nutrient", 2.5, 10, 23),
)


def _recipe(conn, name, is_batch=False, origin=None):
    return conn.execute(
        text(
            "INSERT INTO recipes (name, is_batch, batch_size, origin_recipe_id) "
            "VALUES (:n, :b, 23, :o) RETURNING id"
        ),
        {"n": name, "b": is_batch, "o": origin},
    ).scalar()


def _batch(conn, recipe_id, name, number, status="planning"):
    return conn.execute(
        text(
            "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, "
            "status, brewer, brew_date) VALUES (:r, :n, :no, 23, :s, 'Brewer', "
            "'2026-12-01') RETURNING id"
        ),
        {"r": recipe_id, "n": name, "no": number, "s": status},
    ).scalar()


def _recipe_fermentable(conn, recipe_id, name, colour, flag, amount=1.0):
    conn.execute(
        text(
            "INSERT INTO recipe_fermentables (recipe_id, name, type, color, amount, "
            "potential, add_after_boil) VALUES (:r, :n, 'Grain', :c, :a, 1.037, :f)"
        ),
        {"r": recipe_id, "n": name, "c": colour, "a": amount, "f": flag},
    )


def _batch_fermentable(conn, batch_id, name, colour=2, amount=1.0):
    conn.execute(
        text(
            "INSERT INTO inventory_fermentables (batch_id, name, type, color, amount, "
            "potential, cost_per_unit) VALUES (:b, :n, 'Grain', :c, :a, 1.037, 1.25)"
        ),
        {"b": batch_id, "n": name, "c": colour, "a": amount},
    )


def _recipe_misc(conn, recipe_id, name, amount, time, batch_size):
    conn.execute(
        text(
            "INSERT INTO recipe_miscs (recipe_id, name, type, use, amount, time, "
            "batch_size) VALUES (:r, :n, 'Water Agent', 'Boil', :a, :t, :s)"
        ),
        {"r": recipe_id, "n": name, "a": amount, "t": time, "s": batch_size},
    )


def _batch_misc(conn, batch_id, name, amount, time, batch_size):
    conn.execute(
        text(
            "INSERT INTO inventory_miscs (batch_id, name, type, use, amount, time, "
            "batch_size, display_amount, inventory) VALUES (:b, :n, 'Water Agent', "
            "'Boil', :a, :t, :s, '', 0.0)"
        ),
        {"b": batch_id, "n": name, "a": amount, "t": time, "s": batch_size},
    )


def _stock_item(conn, name, category, unit):
    return conn.execute(
        text(
            "INSERT INTO stock_items (name, category, default_unit, is_active) "
            "VALUES (:n, :c, :u, true) RETURNING id"
        ),
        {"n": name, "c": category, "u": unit},
    ).scalar()


def _transaction(conn, item, notes, quantity, unit, unit_cost, total_cost,
                 kind="purchase", order_id=None):
    conn.execute(
        text(
            "INSERT INTO stock_transactions (stock_item_id, transaction_type, "
            "quantity, unit, unit_cost, total_cost, currency, order_id, notes, "
            "transaction_date) VALUES (:i, :k, :q, :u, :uc, :tc, 'EUR', :o, :n, "
            "'2026-11-20 10:00:00+00')"
        ),
        {
            "i": item, "k": kind, "q": quantity, "u": unit,
            "uc": None if unit_cost is None else Decimal(unit_cost),
            "tc": None if total_cost is None else Decimal(total_cost),
            "o": order_id, "n": notes,
        },
    )


def _wanted(conn, name, quantity, unit, status, received_quantity=None):
    return conn.execute(
        text(
            "INSERT INTO wanted_items (custom_name, category, quantity, unit, "
            "priority, status, received_quantity, received_at) VALUES (:n, 'hop', "
            ":q, :u, 'normal', :s, :rq, CAST(:at AS timestamptz)) RETURNING id"
        ),
        {
            "n": name, "q": quantity, "u": unit, "s": status, "rq": received_quantity,
            "at": None if received_quantity is None else "2026-11-20 10:00:00+00",
        },
    ).scalar()


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, holding what 0089's rules are about.

    Every number in an INTEGER column is what PostgreSQL made of the recipe
    side's value when the app copied the row: 2.5 -> 2, 2.37 -> 2, 60.5 -> 60,
    23.5 -> 24.
    """
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        # -- a recipe, and a batch of it made since #577: the snapshot has the
        #    recipe's rows, flags and all.
        wheat = _recipe(conn, "Raspberry Wheat")
        snapshot = _recipe(conn, "Raspberry Wheat", is_batch=True, origin=wheat)
        for recipe_id in (wheat, snapshot):
            for name, colour, flag in WHEAT_BILL:
                _recipe_fermentable(conn, recipe_id, name, colour, flag)
            for name, amount, time, batch_size in WHEAT_MISCS:
                _recipe_misc(conn, recipe_id, name, amount, time, batch_size)
        planned = _batch(conn, snapshot, "Planned Wheat", 1)
        _batch_fermentable(conn, planned, "Wheat Malt", colour=2, amount=2.5)
        _batch_fermentable(conn, planned, "Pilsner Malt", colour=2, amount=2.0)
        # The name as somebody retyped it on the planning card.
        _batch_fermentable(conn, planned, " raspberry PUREE", colour=3)
        _batch_fermentable(conn, planned, "Table Sugar", colour=0, amount=0.2)
        # Added on the planning card: in neither recipe.
        _batch_fermentable(conn, planned, "Flaked Oats", colour=1, amount=0.3)
        _batch_misc(conn, planned, "Irish Moss", 2, 15, 23)
        _batch_misc(conn, planned, "gypsum ", 2, 60, 24)
        _batch_misc(conn, planned, "Whirlfloc", 1, 10, 23)
        # Planned up from 2.5 g to 5 g: an edit, not the column's rounding.
        _batch_misc(conn, planned, "Yeast Nutrient", 5, 10, 23)

        # -- a batch from before #577, whose snapshot was filled from the
        #    batch's own rows by the one-off #577 backfill: no flags
        #    there, so the recipe it was made from is asked.
        old_snapshot = _recipe(conn, "Raspberry Wheat", is_batch=True, origin=wheat)
        for name, colour, _flag in WHEAT_BILL[:3]:
            _recipe_fermentable(conn, old_snapshot, name, colour, None)
        old = _batch(conn, old_snapshot, "Old Wheat", 2, status="complete")
        for name, colour, _flag in WHEAT_BILL[:3]:
            _batch_fermentable(conn, old, name, colour=colour)

        # -- a recipe that uses one name twice, each way.
        mead = _recipe(conn, "Braggot")
        mead_snapshot = _recipe(conn, "Braggot", is_batch=True, origin=mead)
        for recipe_id in (mead, mead_snapshot):
            _recipe_fermentable(conn, recipe_id, "Honey", 4, False)
            _recipe_fermentable(conn, recipe_id, "Honey", 4, True)
            _recipe_fermentable(conn, recipe_id, "Maris Otter", 3, False)
            _recipe_misc(conn, recipe_id, "Lactic Acid", 1.5, 0, 23)
            _recipe_misc(conn, recipe_id, "Lactic Acid", 2.5, 0, 23)
        braggot = _batch(conn, mead_snapshot, "Braggot", 3)
        _batch_fermentable(conn, braggot, "Honey", colour=4)
        _batch_fermentable(conn, braggot, "Honey", colour=4)
        _batch_fermentable(conn, braggot, "Maris Otter", colour=3)
        _batch_misc(conn, braggot, "Lactic Acid", 2, 0, 23)
        _batch_misc(conn, braggot, "Lactic Acid", 2, 0, 23)

        # -- rows that belong to no batch (POST /inventory/... with no batch).
        _batch_fermentable(conn, None, "Raspberry Puree", colour=3)
        _batch_misc(conn, None, "Irish Moss", 2, 15, 23)

        # -- the ledger.
        malt = _stock_item(conn, "Pilsner Malt", "fermentable", "g")
        hops = _stock_item(conn, "Saaz", "hop", "g")
        # A 25 kg sack at 38.90: 0.001556 a gram, stored as 0.0016.
        _transaction(conn, malt, "sack", 25000, "g", "0.0016", "38.90")
        # 11.80 over 200 g is 0.059 exactly: four places were enough.
        _transaction(conn, hops, "two packs", 200, "g", "0.0590", "11.80")
        # 12.50 over 300 g: 0.041666..., stored as 0.0417 (12.51).
        _transaction(conn, hops, "odd pack", 300, "g", "0.0417", "12.50")
        # Entered as 0.0129 a gram; 7 g of it is 0.0903, stored as 0.09.
        _transaction(conn, hops, "typed price", 7, "g", "0.0129", "0.09")
        # A total that is not quantity x unit cost (shipping on top).
        _transaction(conn, hops, "with shipping", 1000, "g", "0.0100", "14.90")
        # No total to recompute from.
        _transaction(conn, malt, "no total", 5000, "g", "1.2500", None)
        # Too little of it for the total to know the price: 3 g is 0.00.
        _transaction(conn, malt, "three grams", 3, "g", "0.0016", "0.00")
        # A use, as consume_ingredients writes it.
        _transaction(conn, malt, "use", -4500, "g", None, None, kind="use")
        # The sack sent back: a negative quantity with a cost.
        _transaction(conn, malt, "sack returned", -25000, "g", "0.0016", "38.90",
                     kind="return")

        # -- the shopping list.
        packs = _wanted(conn, "Saaz 100 g", 2, "pkg", "received", 200)
        _transaction(conn, hops, "received packs", 200, "g", "0.0590", "11.80",
                     order_id=packs)
        _wanted(conn, "Purchase gone", 1, "pkg", "received", 100)
        ordered = _wanted(conn, "Still ordered", 1, "pkg", "ordered")
        _transaction(conn, hops, "bought early", 50, "g", "0.0500", "2.50",
                     order_id=ordered)
        twice = _wanted(conn, "Received twice", 1, "pkg", "received", 500)
        _transaction(conn, hops, "first receive", 500, "g", "0.0100", "5.00",
                     order_id=twice)
        _transaction(conn, hops, "second receive", 500, "kg", "0.0100", "5.00",
                     order_id=twice)
        sack = _wanted(conn, "Pilsner sack", 1, "pkg", "received", 25)
        _transaction(conn, malt, "received sack", 25, "kg", "1.5560", "38.90",
                     order_id=sack)
        # Another purchase booked against the same order, by hand.
        _transaction(conn, malt, "extra bag", 5, "g", "0.0020", "0.01",
                     order_id=sack)
    return pg_engine


def _batch_rows(engine, table, batch_name, columns):
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                'SELECT t.name, %s FROM "%s" t JOIN batches b ON b.id = t.batch_id '
                "WHERE b.batch_name = :b ORDER BY t.id"
                % (", ".join("t.%s" % column for column in columns), table)
            ),
            {"b": batch_name},
        ).all()
    return [(row[0].strip().lower(),) + tuple(row[1:]) for row in rows]


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0089`` follows ``0088`` directly, with nothing wedged in.

    This was the head tripwire until ``0090_rounding_leftovers`` (#622, #618)
    went on top; the tripwire now lives in
    ``test_rounding_leftovers_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, TYPES]
    assert revisions.index(TYPES) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_upgrade_changes_the_eight_columns_and_the_downgrade_puts_them_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == BEFORE

    _alembic(pg_engine, "upgrade", TYPES)
    assert _columns(pg_engine) == AFTER
    assert _version(pg_engine) == TYPES

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _columns(pg_engine) == BEFORE
    assert _version(pg_engine) == PREVIOUS_HEAD

    _alembic(pg_engine, "upgrade", TYPES)
    assert _columns(pg_engine) == AFTER


def test_the_models_and_the_upgraded_schema_agree(pg_engine):
    """``alembic check`` through this revision: autogenerate finds nothing.

    To the head of the chain, not to ``0089`` itself: the models are the
    head's, and ``0090_rounding_leftovers`` retyped columns after this one.
    """
    from modules.schema_manager import schema_diff

    _alembic(pg_engine, "upgrade", CHAIN_HEAD)

    with pg_engine.connect() as conn:
        assert schema_diff(conn) == []


def test_the_columns_take_decimals_after_the_upgrade(seeded):
    _alembic(seeded, "upgrade", TYPES)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE inventory_miscs SET amount = 0.4, time = 7.5, "
                "batch_size = 20.5 WHERE batch_id IS NULL"
            )
        )
        conn.execute(text("UPDATE recipe_fermentables SET color = 1.6 WHERE name = 'Maris Otter'"))
        conn.execute(
            text("UPDATE inventory_fermentables SET color = 1.6 WHERE name = 'Maris Otter'")
        )
        conn.execute(
            text("UPDATE stock_transactions SET unit_cost = 0.00155612 WHERE notes = 'no total'")
        )

    with seeded.connect() as conn:
        misc = conn.execute(
            text("SELECT amount, time, batch_size FROM inventory_miscs WHERE batch_id IS NULL")
        ).one()
        recipe_colours = conn.execute(
            text("SELECT color FROM recipe_fermentables WHERE name = 'Maris Otter'")
        ).scalars().all()
        batch_colour = conn.execute(
            text("SELECT color FROM inventory_fermentables WHERE name = 'Maris Otter'")
        ).scalar()
        unit_cost = conn.execute(
            text("SELECT unit_cost FROM stock_transactions WHERE notes = 'no total'")
        ).scalar()
    assert tuple(misc) == (0.4, 7.5, 20.5)
    assert recipe_colours == [1.6, 1.6]
    assert batch_colour == 1.6
    assert unit_cost == Decimal("0.00155612")


# --------------------------------------------------------------------------
# the rows that were already there
# --------------------------------------------------------------------------


def test_no_other_column_of_any_table_is_touched(seeded):
    before = _others(seeded)
    assert before["stock_transactions"][1] == 15
    assert before["inventory_fermentables"][1] == 12

    _alembic(seeded, "upgrade", TYPES)
    assert _others(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _others(seeded) == before


def test_a_colour_is_the_same_number_after_the_cast(seeded):
    recipe_before = _values(seeded, "recipe_fermentables", ("color",), key="id")
    batch_before = _values(seeded, "inventory_fermentables", ("color",), key="id")
    assert {colour for (colour,) in recipe_before.values()} == {0, 2, 3, 4}

    _alembic(seeded, "upgrade", TYPES)

    assert _values(seeded, "recipe_fermentables", ("color",), key="id") == recipe_before
    assert _values(seeded, "inventory_fermentables", ("color",), key="id") == batch_before


def test_the_recipe_side_of_a_misc_is_not_written(seeded):
    before = _values(seeded, "recipe_miscs", ("amount", "time", "batch_size"), key="id")

    _alembic(seeded, "upgrade", TYPES)

    assert _values(seeded, "recipe_miscs", ("amount", "time", "batch_size"), key="id") == before


# --------------------------------------------------------------------------
# 1. a batch's misc gets its decimals back
# --------------------------------------------------------------------------


def test_a_rounded_misc_takes_its_decimals_back_from_the_snapshot(seeded, caplog):
    columns = ("amount", "time", "batch_size")
    assert _batch_rows(seeded, "inventory_miscs", "Planned Wheat", columns) == [
        ("irish moss", 2, 15, 23),
        ("gypsum", 2, 60, 24),
        ("whirlfloc", 1, 10, 23),
        ("yeast nutrient", 5, 10, 23),
    ]

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", TYPES)

    assert _batch_rows(seeded, "inventory_miscs", "Planned Wheat", columns) == [
        # 2.5 g had become 2; the time and the size were whole all along.
        ("irish moss", 2.5, 15, 23),
        # All three had decimals; the name matches whatever its case.
        ("gypsum", 2.37, 60.5, 23.5),
        # Nothing was lost.
        ("whirlfloc", 1, 10, 23),
        # 5 is not what 2.5 rounds to: a planning edit, kept.
        ("yeast nutrient", 5, 10, 23),
    ]
    assert "2 batch misc row(s) took their decimals back" in caplog.text


def test_a_misc_name_the_snapshot_has_twice_is_left_alone(seeded):
    _alembic(seeded, "upgrade", TYPES)

    assert _batch_rows(seeded, "inventory_miscs", "Braggot", ("amount",)) == [
        ("lactic acid", 2),
        ("lactic acid", 2),
    ]


def test_a_misc_of_no_batch_is_left_alone(seeded):
    _alembic(seeded, "upgrade", TYPES)

    with seeded.connect() as conn:
        row = conn.execute(
            text("SELECT amount, time, batch_size FROM inventory_miscs WHERE batch_id IS NULL")
        ).one()
    assert tuple(row) == (2, 15, 23)


# --------------------------------------------------------------------------
# 3. "add after boil"
# --------------------------------------------------------------------------


def test_the_flag_comes_from_the_snapshot_by_name(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", TYPES)

    assert _batch_rows(
        seeded, "inventory_fermentables", "Planned Wheat", ("add_after_boil",)
    ) == [
        ("wheat malt", False),
        ("pilsner malt", False),
        ("raspberry puree", True),
        # The recipe does not say, so the batch does not.
        ("table sugar", None),
        # In neither recipe.
        ("flaked oats", None),
    ]
    # 2 + 1 of Planned Wheat, 2 + 1 of Old Wheat, Maris Otter of Braggot.
    assert (
        "add_after_boil set on 7 of 11 batch fermentable row(s) (2 of them TRUE)"
        in caplog.text
    )


def test_a_snapshot_without_flags_asks_the_recipe_it_was_made_from(seeded):
    _alembic(seeded, "upgrade", TYPES)

    assert _batch_rows(
        seeded, "inventory_fermentables", "Old Wheat", ("add_after_boil",)
    ) == [
        ("wheat malt", False),
        ("pilsner malt", False),
        ("raspberry puree", True),
    ]


def test_a_name_whose_rows_disagree_is_left_null(seeded):
    _alembic(seeded, "upgrade", TYPES)

    assert _batch_rows(
        seeded, "inventory_fermentables", "Braggot", ("add_after_boil",)
    ) == [
        ("honey", None),
        ("honey", None),
        ("maris otter", False),
    ]


def test_a_fermentable_of_no_batch_is_left_null(seeded):
    _alembic(seeded, "upgrade", TYPES)

    with seeded.connect() as conn:
        flag = conn.execute(
            text("SELECT add_after_boil FROM inventory_fermentables WHERE batch_id IS NULL")
        ).scalar()
    assert flag is None


def test_the_recipe_side_flags_are_not_written(seeded):
    before = _values(seeded, "recipe_fermentables", ("add_after_boil",), key="id")

    _alembic(seeded, "upgrade", TYPES)

    assert _values(seeded, "recipe_fermentables", ("add_after_boil",), key="id") == before


# --------------------------------------------------------------------------
# 4. the ledger's unit cost
# --------------------------------------------------------------------------

COSTS = ("unit_cost", "total_cost")


def test_a_unit_cost_is_recomputed_only_where_the_total_still_knows_it(seeded, caplog):
    before = _values(seeded, "stock_transactions", COSTS, key="notes")

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", TYPES)

    after = _values(seeded, "stock_transactions", COSTS, key="notes")
    changed = {
        notes: after[notes][0] for notes in after if after[notes][0] != before[notes][0]
    }
    assert changed == {
        "sack": Decimal("0.00155600"),
        "sack returned": Decimal("0.00155600"),
        "odd pack": Decimal("0.04166667"),
    }
    assert "unit_cost recomputed from total_cost / quantity on 3 of 13" in caplog.text


def test_a_recomputed_unit_cost_gives_the_stored_total(seeded):
    _alembic(seeded, "upgrade", TYPES)

    with seeded.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT notes, round(unit_cost * abs(quantity)::numeric, 2), total_cost "
                "FROM stock_transactions WHERE notes IN ('sack', 'sack returned', 'odd pack')"
            )
        ).all()
    assert len(rows) == 3
    assert all(product == total for _notes, product, total in rows)


def test_a_unit_cost_the_rule_does_not_name_only_changes_type(seeded):
    before = _values(seeded, "stock_transactions", COSTS, key="notes")

    _alembic(seeded, "upgrade", TYPES)

    after = _values(seeded, "stock_transactions", COSTS, key="notes")
    for notes, expected in {
        # Already exact at four places.
        "two packs": "0.05900000",
        # Entered with four places: 0.0129 x 7 is still 0.09.
        "typed price": "0.01290000",
        # The total is another price (14.90 / 1000 is 0.0149, not 0.0100).
        "with shipping": "0.01000000",
        # 0.00 over 3 g says nothing about the price.
        "three grams": "0.00160000",
    }.items():
        assert str(after[notes][0]) == expected, notes
    assert after["no total"] == (Decimal("1.25"), None)
    assert after["use"] == (None, None)
    assert before["sack"] == (Decimal("0.0016"), Decimal("38.90"))


def test_no_total_cost_is_ever_written(seeded):
    before = _values(seeded, "stock_transactions", ("total_cost", "quantity"), key="id")

    _alembic(seeded, "upgrade", TYPES)
    assert _values(seeded, "stock_transactions", ("total_cost", "quantity"), key="id") == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _values(seeded, "stock_transactions", ("total_cost", "quantity"), key="id") == before


def test_the_average_cost_of_the_sack_is_its_price_again(seeded):
    """What the app's weighted average makes of the rows: 38.90 the sack."""
    average = (
        "SELECT sum(unit_cost * quantity) / sum(quantity) FROM stock_transactions "
        "WHERE notes = 'sack'"
    )
    with seeded.connect() as conn:
        assert round(float(conn.execute(text(average)).scalar()) * 25000, 2) == 40.00

    _alembic(seeded, "upgrade", TYPES)

    with seeded.connect() as conn:
        assert round(float(conn.execute(text(average)).scalar()) * 25000, 2) == 38.90


# --------------------------------------------------------------------------
# 5. the unit a row was received in
# --------------------------------------------------------------------------


def test_the_received_unit_comes_from_the_purchase(seeded, caplog):
    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", TYPES)

    columns = ("quantity", "unit", "received_quantity", "received_unit")
    assert _values(seeded, "wanted_items", columns, key="custom_name") == {
        # Two packs, received as 200 g.
        "Saaz 100 g": (2, "pkg", 200, "g"),
        # Its purchase is no longer on the ledger.
        "Purchase gone": (1, "pkg", 100, None),
        # Not received, whatever was booked against it.
        "Still ordered": (1, "pkg", None, None),
        # Two purchases of that quantity, in two units.
        "Received twice": (1, "pkg", 500, None),
        # The purchase of the received quantity, not the other one.
        "Pilsner sack": (1, "pkg", 25, "kg"),
    }
    assert "received_unit taken from the purchase on 2 of 4" in caplog.text


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def _state(engine):
    """The eight column types, and every row of the tables 0089 writes."""
    rows = {}
    with engine.connect() as conn:
        for table in WRITTEN:
            rows[table] = {
                row_id: row
                for row_id, row in conn.execute(
                    text('SELECT id, to_jsonb(t) FROM "%s" t ORDER BY id' % table)
                )
            }
    return _columns(engine), rows


def test_upgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", TYPES)
    with seeded.begin() as conn:
        # What the app may have written since, which a second run must not
        # "repair": a flag cleared, a unit cost and a total that disagree, a
        # whole amount beside a snapshot with decimals, a unit removed.
        conn.execute(
            text("UPDATE inventory_fermentables SET add_after_boil = NULL WHERE name = 'Wheat Malt'")
        )
        conn.execute(
            text(
                "UPDATE stock_transactions SET unit_cost = 0.0016, total_cost = 38.90 "
                "WHERE notes = 'no total'"
            )
        )
        conn.execute(text("UPDATE inventory_miscs SET amount = 3 WHERE name = 'Irish Moss'"))
        conn.execute(
            text("UPDATE wanted_items SET received_unit = NULL WHERE custom_name = 'Saaz 100 g'")
        )
    before = _state(seeded)
    _set_version(seeded, PREVIOUS_HEAD)

    _alembic(seeded, "upgrade", TYPES)

    assert _state(seeded) == before
    assert _version(seeded) == TYPES


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", TYPES)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    before = _state(seeded)
    _set_version(seeded, TYPES)

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _state(seeded) == before
    assert _version(seeded) == PREVIOUS_HEAD


# --------------------------------------------------------------------------
# going back
# --------------------------------------------------------------------------


def test_the_downgrade_gives_every_changed_row_the_value_it_had(seeded, caplog):
    """A recomputed unit cost rounds back to the four places it had, and a
    misc that took its decimals back is cast to the whole number it was."""
    before = _state(seeded)
    _alembic(seeded, "upgrade", TYPES)
    assert _state(seeded) != before

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _state(seeded) == before
    assert "rounding 3 stock_transactions.unit_cost value(s) to 4 decimals" in caplog.text
    assert "rounding 2 inventory_miscs.amount value(s) to a whole number" in caplog.text
    assert "rounding 1 inventory_miscs.time value(s)" in caplog.text
    assert "rounding 1 inventory_miscs.batch_size value(s)" in caplog.text


def test_the_downgrade_rounds_a_colour_and_says_so(seeded, caplog):
    _alembic(seeded, "upgrade", TYPES)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE recipe_fermentables SET color = 1.6 WHERE name = 'Maris Otter'"))
        conn.execute(
            text("UPDATE inventory_fermentables SET color = 3.5 WHERE name = 'Maris Otter'")
        )

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    with seeded.connect() as conn:
        recipe_colours = conn.execute(
            text("SELECT color FROM recipe_fermentables WHERE name = 'Maris Otter'")
        ).scalars().all()
        batch_colour = conn.execute(
            text("SELECT color FROM inventory_fermentables WHERE name = 'Maris Otter'")
        ).scalar()
    assert recipe_colours == [2, 2]
    # What the INTEGER column made of 3.5 when the app wrote it: the even one.
    assert batch_colour == 4
    assert "rounding 2 recipe_fermentables.color value(s) to a whole number" in caplog.text
    assert "rounding 1 inventory_fermentables.color value(s)" in caplog.text


@pytest.mark.parametrize(
    "statement, problem",
    [
        (
            "UPDATE stock_transactions SET unit_cost = 999999.99996 WHERE notes = 'no total'",
            r"stock_transactions\.unit_cost: 1 value\(s\) do not fit NUMERIC\(10, 4\)",
        ),
        (
            "UPDATE inventory_miscs SET amount = 3000000000 WHERE name = 'Whirlfloc'",
            r"inventory_miscs\.amount: 1 value\(s\) do not fit INTEGER",
        ),
        (
            "UPDATE recipe_fermentables SET color = 'NaN' WHERE name = 'Maris Otter'",
            r"recipe_fermentables\.color: 2 value\(s\) do not fit INTEGER",
        ),
    ],
)
def test_a_value_that_will_not_go_back_stops_the_downgrade_before_any_change(
    seeded, statement, problem
):
    _alembic(seeded, "upgrade", TYPES)
    with seeded.begin() as conn:
        conn.execute(text(statement))

    with pytest.raises(RuntimeError, match=problem):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _columns(seeded) == AFTER
    assert _version(seeded) == TYPES
