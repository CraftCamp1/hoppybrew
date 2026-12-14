"""What ``0080_money_numeric`` does to a PostgreSQL schema, and to stored prices (#316).

``0080`` turns the last seven ``double precision`` money columns into
``NUMERIC``. It runs on deploy against real prices, so what is proved here, on
a real server, is the part a review cannot see by reading it:

- every value that fits its new column comes out **the same number** -- a float
  artefact like ``12.990000000000002`` as the ``12.99`` it always meant, a
  six-decimal price a gram with all six decimals, NULL as NULL;
- a ``sum()`` over the column is exact afterwards, which it was not before;
- a value the new column cannot hold stops the upgrade **before anything has
  been altered**, with the table and column in the message;
- a second run, and a run over a half-converted database, are harmless;
- the downgrade returns ``double precision`` with the same values.

SQLite cannot show any of it: it has no ``ALTER COLUMN TYPE`` and does not
enforce a declared type, which is why the revision does nothing there.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #316 "
    "money-numeric migration tests",
)

MONEY = "0080_money_numeric"
PREVIOUS_HEAD = "0079_equipment_drop_plan"
CHAIN_HEAD = chain_head()

# (table, column, precision, scale), as in the revision.
COLUMNS = [
    ("recipe_fermentables", "cost_per_unit", 10, 4),
    ("inventory_fermentables", "cost_per_unit", 10, 4),
    ("library_fermentables", "current_price", 12, 6),
    ("library_hops", "current_price", 12, 6),
    ("library_yeasts", "current_price", 12, 6),
    ("library_miscs", "current_price", 12, 6),
    ("price_history", "price", 12, 6),
]

DOUBLE = ("double precision", None)


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_money_%s" % uuid.uuid4().hex[:10]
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


def _types(engine):
    """``{(table, column): (data_type, (precision, scale) or None)}``."""
    found = {}
    with engine.connect() as conn:
        for table, column, _, _ in COLUMNS:
            row = conn.execute(
                text(
                    "SELECT data_type, numeric_precision, numeric_scale "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = :t "
                    "AND column_name = :c"
                ),
                {"t": table, "c": column},
            ).one()
            found[(table, column)] = (
                row[0],
                (row[1], row[2]) if row[0] == "numeric" else None,
            )
    return found


ALL_DOUBLE = {(table, column): DOUBLE for table, column, _, _ in COLUMNS}
ALL_NUMERIC = {
    (table, column): ("numeric", (precision, scale))
    for table, column, precision, scale in COLUMNS
}

# What goes in as a double, and the number it has to come out as. The inputs
# are SQL expressions so the artefacts are made by PostgreSQL's own float
# arithmetic rather than typed in.
PRICES = [
    ("0.1::float8 + 0.2::float8", Decimal("0.3")),  # 0.30000000000000004
    ("12.990000000000002::float8", Decimal("12.99")),
    ("1.15::float8", Decimal("1.15")),
    ("0.035::float8", Decimal("0.035")),
    ("0::float8", Decimal("0")),
    ("NULL::float8", None),
]

# Only the catalogue columns keep six decimals.
SIX_DECIMALS = ("0.012345::float8", Decimal("0.012345"))


def _insert(conn, table, column, expression, label):
    """One row holding ``expression`` in ``table.column``."""
    if table == "price_history":
        conn.execute(
            text(
                "INSERT INTO price_history (ingredient_type, ingredient_id, price, "
                "notes) VALUES ('hop', 1, %s, :label)" % expression
            ),
            {"label": label},
        )
    else:
        conn.execute(
            text(
                'INSERT INTO "%s" (name, "%s") VALUES (:label, %s)'
                % (table, column, expression)
            ),
            {"label": label},
        )


def _label_column(table):
    return "notes" if table == "price_history" else "name"


def _expected_rows(table, scale):
    rows = list(PRICES)
    if scale == 6:
        rows.append(SIX_DECIMALS)
    if table == "price_history":
        # ``price`` is NOT NULL there.
        rows = [row for row in rows if row[1] is not None]
    return rows


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, with float prices in all seven columns."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        for table, column, _, scale in COLUMNS:
            for index, (expression, _) in enumerate(_expected_rows(table, scale)):
                _insert(conn, table, column, expression, "row %d" % index)
    return pg_engine


def _values(engine, table, column):
    """``{label: value}`` for every seeded row of one column."""
    with engine.connect() as conn:
        return dict(
            conn.execute(
                text(
                    'SELECT "%s", "%s" FROM "%s"'
                    % (_label_column(table), column, table)
                )
            ).all()
        )


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0080`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == MONEY`` while ``0080`` was the head.
    ``0081_recipe_audit_cols`` (#318, #446) went on top, and the tripwire now
    lives in ``test_recipe_audit_cols_postgres``. What is still worth holding
    here is that ``0080`` follows ``0079`` directly, with nothing wedged in.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, MONEY]
    assert revisions.index(MONEY) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the types
# --------------------------------------------------------------------------


def test_upgrade_makes_all_seven_numeric_and_the_downgrade_takes_them_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _types(pg_engine) == ALL_DOUBLE

    _alembic(pg_engine, "upgrade", MONEY)
    assert _types(pg_engine) == ALL_NUMERIC
    assert _version(pg_engine) == MONEY

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _types(pg_engine) == ALL_DOUBLE
    assert _version(pg_engine) == PREVIOUS_HEAD

    _alembic(pg_engine, "upgrade", MONEY)
    assert _types(pg_engine) == ALL_NUMERIC


def test_price_history_price_stays_not_null(pg_engine):
    _alembic(pg_engine, "upgrade", MONEY)
    with pg_engine.connect() as conn:
        nullable = conn.execute(
            text(
                "SELECT is_nullable FROM information_schema.columns WHERE "
                "table_name = 'price_history' AND column_name = 'price'"
            )
        ).scalar()
    assert nullable == "NO"


# --------------------------------------------------------------------------
# the values
# --------------------------------------------------------------------------


def test_the_seed_really_holds_a_float_artefact(seeded):
    """Otherwise the tests below would pass on values that were clean anyway."""
    with seeded.connect() as conn:
        clean = conn.execute(
            text(
                "SELECT cost_per_unit = 0.3::float8 FROM recipe_fermentables "
                "WHERE name = 'row 0'"
            )
        ).scalar()
        total = conn.execute(
            text("SELECT sum(cost_per_unit)::text FROM recipe_fermentables")
        ).scalar()
    assert clean is False
    assert Decimal(total) != Decimal("14.475")


@pytest.mark.parametrize(
    "table,column,precision,scale",
    COLUMNS,
    ids=["%s.%s" % (table, column) for table, column, _, _ in COLUMNS],
)
def test_every_value_comes_out_the_number_it_meant(
    seeded, table, column, precision, scale
):
    _alembic(seeded, "upgrade", MONEY)

    expected = {
        "row %d" % index: value
        for index, (_, value) in enumerate(_expected_rows(table, scale))
    }
    assert _values(seeded, table, column) == expected


def test_a_sum_is_exact_afterwards(seeded):
    _alembic(seeded, "upgrade", MONEY)
    with seeded.connect() as conn:
        total = conn.execute(
            text("SELECT sum(cost_per_unit) FROM recipe_fermentables")
        ).scalar()
    # 0.3 + 12.99 + 1.15 + 0.035 + 0
    assert total == Decimal("14.475")


def test_a_value_with_more_decimals_than_the_column_is_rounded_not_cut(pg_engine):
    """Half away from zero, at the column's own scale, and only there."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        _insert(conn, "inventory_fermentables", "cost_per_unit", "1.23456::float8", "a")
        _insert(conn, "inventory_fermentables", "cost_per_unit", "1.23454::float8", "b")
        _insert(conn, "library_hops", "current_price", "0.0361234567::float8", "a")

    _alembic(pg_engine, "upgrade", MONEY)

    assert _values(pg_engine, "inventory_fermentables", "cost_per_unit") == {
        "a": Decimal("1.2346"),
        "b": Decimal("1.2345"),
    }
    assert _values(pg_engine, "library_hops", "current_price") == {
        "a": Decimal("0.036123")
    }


def test_the_downgrade_keeps_every_value(seeded):
    _alembic(seeded, "upgrade", MONEY)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _types(seeded) == ALL_DOUBLE
    for table, column, _, scale in COLUMNS:
        expected = {
            "row %d" % index: (None if value is None else float(value))
            for index, (_, value) in enumerate(_expected_rows(table, scale))
        }
        assert _values(seeded, table, column) == expected, table


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", MONEY)
    before = {
        (table, column): _values(seeded, table, column)
        for table, column, _, _ in COLUMNS
    }
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )

    _alembic(seeded, "upgrade", MONEY)

    assert _types(seeded) == ALL_NUMERIC
    assert before == {
        (table, column): _values(seeded, table, column)
        for table, column, _, _ in COLUMNS
    }


def test_a_half_converted_database_is_finished(seeded):
    """Two columns already NUMERIC, as after an interrupted manual attempt."""
    with seeded.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE library_hops ALTER COLUMN current_price "
                "TYPE numeric(12, 6) USING round(current_price::numeric, 6)"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE recipe_fermentables ALTER COLUMN cost_per_unit "
                "TYPE numeric(10, 4) USING round(cost_per_unit::numeric, 4)"
            )
        )

    _alembic(seeded, "upgrade", MONEY)

    assert _types(seeded) == ALL_NUMERIC
    assert _values(seeded, "library_hops", "current_price")["row 0"] == Decimal("0.3")


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", MONEY)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": MONEY})

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _types(seeded) == ALL_DOUBLE


# --------------------------------------------------------------------------
# what it refuses
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table,column,expression",
    [
        ("library_miscs", "current_price", "1000000::float8"),
        ("library_miscs", "current_price", "-1000000::float8"),
        ("library_miscs", "current_price", "'Infinity'::float8"),
        ("library_miscs", "current_price", "'-Infinity'::float8"),
        ("price_history", "price", "1e30::float8"),
        # Fits as a double, but rounds to a million at four decimals.
        ("inventory_fermentables", "cost_per_unit", "999999.99996::float8"),
    ],
)
def test_a_value_that_cannot_be_stored_stops_the_upgrade_before_any_change(
    seeded, table, column, expression
):
    with seeded.begin() as conn:
        _insert(conn, table, column, expression, "too big")
    before = {
        (t, c): _values(seeded, t, c) for t, c, _, _ in COLUMNS
    }

    with pytest.raises(RuntimeError) as refused:
        _alembic(seeded, "upgrade", MONEY)

    assert "%s.%s: 1 value(s) do not fit" % (table, column) in str(refused.value)
    # Nothing was altered -- not even the six columns that had no problem.
    assert _types(seeded) == ALL_DOUBLE
    assert _version(seeded) == PREVIOUS_HEAD
    assert before == {(t, c): _values(seeded, t, c) for t, c, _, _ in COLUMNS}

    # Clearing the value is all it takes to go on.
    with seeded.begin() as conn:
        conn.execute(
            text(
                'DELETE FROM "%s" WHERE "%s" = \'too big\''
                % (table, _label_column(table))
            )
        )
    _alembic(seeded, "upgrade", MONEY)
    assert _types(seeded) == ALL_NUMERIC


def test_the_largest_value_that_fits_is_converted(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        _insert(
            conn, "inventory_fermentables", "cost_per_unit", "999999.9999::float8", "a"
        )
        _insert(
            conn, "inventory_fermentables", "cost_per_unit", "-999999.9999::float8", "b"
        )

    _alembic(pg_engine, "upgrade", MONEY)

    assert _values(pg_engine, "inventory_fermentables", "cost_per_unit") == {
        "a": Decimal("999999.9999"),
        "b": Decimal("-999999.9999"),
    }


def test_nan_is_carried_over_as_nan(pg_engine):
    """NUMERIC holds NaN, so this is a type change like any other -- the
    migration does not decide that somebody's NaN should become NULL."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        _insert(conn, "library_yeasts", "current_price", "'NaN'::float8", "nan")

    _alembic(pg_engine, "upgrade", MONEY)

    assert _types(pg_engine) == ALL_NUMERIC
    value = _values(pg_engine, "library_yeasts", "current_price")["nan"]
    assert value.is_nan()
