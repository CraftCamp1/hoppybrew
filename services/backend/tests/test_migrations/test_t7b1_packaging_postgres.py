"""What the packaging migrations do to a PostgreSQL schema, and to live's rows.

``0064`` adds 14 nullable columns and three CHECKs; ``0065`` is the first data
migration in this chain that writes real live data -- 33 of 34 rows. Neither
can be answered on SQLite:

- SQLite never runs migrations here (``modules.schema_manager`` uses
  ``create_all``), so the only place the revisions execute at all is a real
  server;
- the three CHECKs are PostgreSQL-only by design (see ``0064``'s docstring),
  so their existence and their effect are PostgreSQL facts;
- ``0065``'s whole point is the mapping from ``brewfather_data``, and the
  fixture below reproduces live's exact shapes -- including the two rows that
  decide a mapping each (the ``Sugar``-with-a-bottling-temperature row and the
  row bottled before it was brewed).

They skip without a server and run in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t7b1_packaging_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modules.schema_manager import ensure_schema

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "packaging migration tests",
)

# This release's head, by name: the one place the chain's current end is
# pinned explicitly, so a revision added without updating this file is noticed
# here rather than nowhere.
RELEASE_8_HEAD = "0065_batch_packaging_backfill"
CHAIN_HEAD = chain_head()
# What release 7 recorded, and what live runs right now: the rollback target,
# and where every downgrade below has to land.
RELEASE_7_HEAD = "0063_devices_forward_state"
COLUMNS_REVISION = "0064_batch_packaging_cols"

PACKAGING_COLUMNS = {
    "packaging_date",
    "package_type",
    "packaged_volume_l",
    "measured_og",
    "measured_fg",
    "measured_abv",
    "carbonation_method",
    "target_co2_volumes",
    "priming_sugar_type",
    "priming_sugar_g",
    "priming_temp_c",
    "carb_pressure_psi",
    "carb_temp_c",
    "ready_to_drink_date",
}

PACKAGING_CHECKS = {
    "ck_batches_package_type",
    "ck_batches_carbonation_method",
    "ck_batches_priming_sugar_type",
}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t7b1_%s" % uuid.uuid4().hex[:10]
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


@pytest.fixture
def at_release_7(pg_engine):
    """A database built to release 7's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_7_HEAD)
    assert _version(pg_engine) == RELEASE_7_HEAD
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``.

    The connection is injected through ``config.attributes`` exactly as
    ``modules.schema_manager`` does, because the root ``conftest.py`` forces
    ``DATABASE_URL`` to SQLite before anything imports.
    """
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


def _columns(engine, table):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = :t"
                ),
                {"t": table},
            )
        }


def _column(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type, is_nullable, character_maximum_length "
                "FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()


def _constraints(engine, table):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT con.conname FROM pg_constraint con "
                    "JOIN pg_class rel ON rel.oid = con.conrelid "
                    "WHERE rel.relname = :t AND con.contype = 'c'"
                ),
                {"t": table},
            )
        }


def _rows(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).mappings().all()


def _scalar(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


# --------------------------------------------------------------------------
# live's rows, reproduced
# --------------------------------------------------------------------------
#
# Not the whole 34: the shapes that decide something. Measured against a
# read-only pg_dump of hoppybrew-db taken 2026-10-21 08:30 CEST.
#
# id 1   a plain Keg (Force) row with OG but no FG -- 25 of live's 26 forced rows
# id 2   the only Sugar row with a measuredBottlingTemp -- live's id 24, and
#        also live's one row bottled before it was brewed
# id 3   a Sugar row with nothing but a date, ABV and a type -- live's other 6
# id 4   a Keg (Force) row with FG and a bottling size -- live's ids 16/23/28
# id 5   measuredOg = 1, the Brewfather placeholder -- live's id 27
# id 6   a bottlingDate at local midnight: 22:00 UTC, which is the next day in
#        Europe/Oslo. 9 of live's 33 are this shape and they are the reason the
#        conversion names a zone.
# id 7   no brewfather_data at all -- live's id 34, the one real in-flight batch

SEED = [
    {
        "id": 1,
        "brew_date": "2021-05-01 12:00:00",
        "data": {
            "bottlingDate": 1620583749000,  # 2021-05-09 18:09 UTC
            "carbonation": {"type": "Keg (Force)", "force": 10.8},
            "measured": {"measuredAbv": 5.6, "measuredOg": 1.054},
        },
    },
    {
        "id": 2,
        "brew_date": "2022-05-14 22:00:00",
        "data": {
            "bottlingDate": 1651003649000,  # 2022-04-26 20:07 UTC
            "carbonation": {"type": "Sugar", "force": None},
            "measured": {"measuredAbv": 4.8, "measuredBottlingTemp": 20},
        },
    },
    {
        "id": 3,
        "brew_date": "2021-07-01 12:00:00",
        "data": {
            "bottlingDate": 1625237249000,  # 2021-07-02 14:47 UTC
            "carbonation": {"type": "Sugar", "force": None},
            "measured": {"measuredAbv": 5.1},
        },
    },
    {
        "id": 4,
        "brew_date": "2021-04-20 12:00:00",
        "data": {
            "bottlingDate": 1619628749000,  # 2021-04-28 16:52 UTC
            "carbonation": {"type": "Keg (Force)", "force": 26.1},
            "measured": {
                "measuredAbv": 8.5,
                "measuredOg": 1.074,
                "measuredFg": 1.011,
                "measuredBottlingSize": 14,
            },
        },
    },
    {
        "id": 5,
        "brew_date": "2021-10-01 12:00:00",
        "data": {
            "bottlingDate": 1634671949000,  # 2021-10-19 19:32 UTC
            "carbonation": {"type": "Keg (Force)", "force": 10.8},
            "measured": {"measuredAbv": 5.9, "measuredOg": 1},
        },
    },
    {
        "id": 6,
        "brew_date": "2021-04-20 12:00:00",
        "data": {
            "bottlingDate": 1619647200000,  # 2021-04-28 22:00 UTC
            "carbonation": {"type": "Keg (Force)", "force": 10.8},
            "measured": {"measuredAbv": 5.0},
        },
    },
    {"id": 7, "brew_date": "2026-06-06 12:00:00", "data": None},
]


@pytest.fixture
def seeded(at_release_7):
    """Release 7's schema with live's decisive rows in it."""
    with at_release_7.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T7b1')"))
        for row in SEED:
            conn.execute(
                text(
                    "INSERT INTO batches (id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, recipe_id, "
                    "brewfather_data) VALUES (:id, :name, :id, 20, "
                    "'archived', 'Tester', :brew_date, 1, "
                    "CAST(:data AS json))"
                ),
                {
                    "id": row["id"],
                    "name": "T7b1 batch %s" % row["id"],
                    "brew_date": row["brew_date"],
                    "data": json.dumps(row["data"]) if row["data"] else None,
                },
            )
    return at_release_7


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_8_is_still_in_the_chain(at_release_7):
    """``0064`` and ``0065`` are still where this module thinks they are.

    This asserted ``CHAIN_HEAD == RELEASE_8_HEAD`` while release 8 was the
    head. It cannot keep saying that -- release 10 adds ``0066`` -- and the
    tripwire it was meant to be now lives in the module for whichever release
    is current. What is still worth holding here is that the two revisions
    these tests upgrade to and downgrade from have not been renamed or
    detached from the chain.
    """
    revisions = chain_revisions()
    assert RELEASE_7_HEAD in revisions
    assert COLUMNS_REVISION in revisions
    assert RELEASE_8_HEAD in revisions
    assert revisions.index(RELEASE_7_HEAD) < revisions.index(COLUMNS_REVISION)
    assert revisions.index(COLUMNS_REVISION) < revisions.index(RELEASE_8_HEAD)
    assert revisions.index(RELEASE_8_HEAD) <= revisions.index(CHAIN_HEAD)


def test_release_7_has_none_of_this(at_release_7):
    """Live's shape today: 33 packaging records locked inside a JSON blob."""
    assert PACKAGING_COLUMNS.isdisjoint(_columns(at_release_7, "batches"))
    assert PACKAGING_CHECKS.isdisjoint(_constraints(at_release_7, "batches"))


def test_release_7_already_has_the_status_check(at_release_7):
    """``0064`` must not disturb it.

    This is the constraint a SQLite ``batch_alter_table`` would have dropped
    while adding the three new ones, which is why they are PostgreSQL-only.
    """
    assert "ck_batches_status" in _constraints(at_release_7, "batches")


# --------------------------------------------------------------------------
# 0064 -- the columns and the CHECKs
# --------------------------------------------------------------------------


def test_all_fourteen_columns_are_added_nullable(at_release_7):
    ensure_schema(at_release_7)
    assert _version(at_release_7) == CHAIN_HEAD
    assert PACKAGING_COLUMNS <= _columns(at_release_7, "batches")

    for column in PACKAGING_COLUMNS:
        assert _column(at_release_7, "batches", column)[1] == "YES", column


def test_the_dates_are_dates_and_the_numbers_are_doubles(at_release_7):
    """A date, not a timestamp: the brewer packaged on a day, not at an
    instant, and ``bottlingDate``'s own time-of-day is an import artefact."""
    ensure_schema(at_release_7)

    for column in ("packaging_date", "ready_to_drink_date"):
        assert _column(at_release_7, "batches", column)[0] == "date", column
    for column in ("packaged_volume_l", "carb_pressure_psi", "measured_og"):
        assert (
            _column(at_release_7, "batches", column)[0] == "double precision"
        ), column


def test_the_closed_set_columns_are_bounded_varchars(at_release_7):
    ensure_schema(at_release_7)

    for column in ("package_type", "carbonation_method", "priming_sugar_type"):
        assert _column(at_release_7, "batches", column)[2] == 16, column


def test_the_three_checks_exist_and_the_status_check_survived(at_release_7):
    ensure_schema(at_release_7)

    constraints = _constraints(at_release_7, "batches")
    assert PACKAGING_CHECKS <= constraints
    assert "ck_batches_status" in constraints


def test_the_checks_refuse_a_value_outside_the_set(seeded):
    ensure_schema(seeded)

    for column, bad in (
        ("package_type", "firkin"),
        ("carbonation_method", "magic"),
        ("priming_sugar_type", "maple"),
    ):
        with pytest.raises(Exception) as excinfo:
            with seeded.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE batches SET {c} = :v WHERE id = 1".format(c=column)
                    ),
                    {"v": bad},
                )
        assert "ck_batches_%s" % column in str(excinfo.value), column


def test_the_checks_still_accept_null(seeded):
    """Nullable is the design: 33 of 34 rows never get most of these."""
    ensure_schema(seeded)

    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET package_type = NULL, "
                "carbonation_method = NULL, priming_sugar_type = NULL "
                "WHERE id = 1"
            )
        )


def test_0064_alone_touches_no_rows(seeded):
    """Metadata only: the data arrives in ``0065``."""
    _alembic(seeded, "upgrade", COLUMNS_REVISION)

    rows = _rows(
        seeded,
        "SELECT packaging_date, package_type, carbonation_method, measured_abv "
        "FROM batches ORDER BY id",
    )
    assert len(rows) == len(SEED)
    for row in rows:
        assert set(row.values()) == {None}


# --------------------------------------------------------------------------
# 0065 -- the backfill
# --------------------------------------------------------------------------


def test_the_packaging_date_is_read_in_the_brewers_timezone(seeded):
    """The measurement the design note stops short of.

    Id 6's ``bottlingDate`` is 22:00 UTC, which is 00:00 the next day in
    Europe/Oslo -- a date-only entry. 9 of live's 33 rows are this shape, and
    reading them in UTC would record every one of them a day early.
    """
    ensure_schema(seeded)

    assert _scalar(
        seeded, "SELECT packaging_date FROM batches WHERE id = 6"
    ) == date(2021, 4, 29)
    # A row with a real time-of-day is unaffected by the choice.
    assert _scalar(
        seeded, "SELECT packaging_date FROM batches WHERE id = 1"
    ) == date(2021, 5, 9)


def test_the_carbonation_method_maps_both_brewfather_words(seeded):
    ensure_schema(seeded)

    methods = {
        row["id"]: row["carbonation_method"]
        for row in _rows(seeded, "SELECT id, carbonation_method FROM batches")
    }
    assert methods == {
        1: "forced",
        2: "priming",
        3: "priming",
        4: "forced",
        5: "forced",
        6: "forced",
        7: None,
    }


def test_only_keg_force_implies_a_vessel(seeded):
    """``Sugar`` means priming, and a keg can be primed -- so bottles would be
    an inference, not data. The ``Sugar`` rows stay NULL."""
    ensure_schema(seeded)

    types = {
        row["id"]: row["package_type"]
        for row in _rows(seeded, "SELECT id, package_type FROM batches")
    }
    assert types == {1: "keg", 2: None, 3: None, 4: "keg", 5: "keg", 6: "keg", 7: None}


def test_the_bottling_temperature_is_mapped_by_method(seeded):
    """The mapping an earlier draft of the design note got wrong.

    Id 2 is ``Sugar`` with no ``force``, so its 20 C is the beer temperature at
    bottling -- the input to the priming residual-CO2 term -- and belongs in
    ``priming_temp_c``. Sent to ``carb_temp_c`` it would be a keg temperature
    on a batch that was never force-carbonated.
    """
    ensure_schema(seeded)

    row = _rows(
        seeded,
        "SELECT priming_temp_c, carb_temp_c FROM batches WHERE id = 2",
    )[0]
    assert row["priming_temp_c"] == 20.0
    assert row["carb_temp_c"] is None

    # And nothing anywhere else.
    assert (
        _scalar(seeded, "SELECT count(*) FROM batches WHERE carb_temp_c IS NOT NULL")
        == 0
    )


def test_a_placeholder_gravity_is_not_stored(seeded):
    """Id 5's ``measuredOg`` is exactly 1, which is water, not a reading.

    Live has one such row (id 27). Stored it would render as a real OG of
    1.000 and would make ``calculate_abv`` raise for anyone who later added an
    FG. Same rule the design note applies to ``tasteRating = 0``.
    """
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT measured_og FROM batches WHERE id = 5") is None
    # Its ABV is a real imported figure and is kept.
    assert _scalar(seeded, "SELECT measured_abv FROM batches WHERE id = 5") == 5.9


def test_the_thin_measurements_land_where_they_exist_and_nowhere_else(seeded):
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT measured_fg FROM batches WHERE id = 4") == 1.011
    assert (
        _scalar(seeded, "SELECT packaged_volume_l FROM batches WHERE id = 4") == 14.0
    )
    assert _scalar(seeded, "SELECT count(*) FROM batches WHERE measured_fg IS NOT NULL") == 1
    assert (
        _scalar(
            seeded, "SELECT count(*) FROM batches WHERE packaged_volume_l IS NOT NULL"
        )
        == 1
    )


def test_the_four_deliberate_omissions_stay_empty(seeded):
    """Each is a decision not to invent data (design note 3.4).

    ``carb_pressure_psi`` above all: 22 of live's 26 ``force`` values are the
    identical 10.8, which is Brewfather's derived default for its own default
    2.4-volume target. Writing it would dress a number the brewer never chose as
    a measurement.
    """
    ensure_schema(seeded)

    for column in (
        "carb_pressure_psi",
        "target_co2_volumes",
        "ready_to_drink_date",
        "priming_sugar_type",
        "priming_sugar_g",
    ):
        assert (
            _scalar(
                seeded,
                "SELECT count(*) FROM batches WHERE {c} IS NOT NULL".format(c=column),
            )
            == 0
        ), column


def test_the_row_bottled_before_it_was_brewed_keeps_its_date(seeded):
    """Id 2 stands for such a row on live. It is the brewer's own record and dropping it
    silently is worse than showing it; the endpoint warns instead."""
    ensure_schema(seeded)

    row = _rows(
        seeded, "SELECT brew_date, packaging_date FROM batches WHERE id = 2"
    )[0]
    assert row["packaging_date"] == date(2022, 4, 26)
    assert row["packaging_date"] < row["brew_date"].date()


def test_the_anomaly_warning_names_the_rows_it_measured(seeded, caplog):
    """The ids are derived, not hard-coded.

    An earlier draft logged a fixed id 24, which is true of live and a false
    claim on any other database. Here the anomalous row is **id 2** and no
    other, so a warning that still said "24" -- or that stayed silent -- would
    fail this.
    """
    import logging

    with caplog.at_level(logging.WARNING, logger="alembic.runtime.migration"):
        ensure_schema(seeded)

    warnings = [
        r.getMessage()
        for r in caplog.records
        if "earlier than its brew date" in r.getMessage()
    ]
    assert len(warnings) == 1, warnings
    assert "batch id 2 " in warnings[0]
    assert "2022-04-26" in warnings[0]
    # ... and the brew date it was compared against.
    assert "2022-05-14" in warnings[0]


def test_brewfather_data_is_not_modified(seeded):
    """What makes the whole thing reversible: the raw record survives."""
    before = {
        row["id"]: row["brewfather_data"]
        for row in _rows(seeded, "SELECT id, brewfather_data FROM batches")
    }

    ensure_schema(seeded)

    after = {
        row["id"]: row["brewfather_data"]
        for row in _rows(seeded, "SELECT id, brewfather_data FROM batches")
    }
    assert after == before


def test_a_batch_with_no_brewfather_data_is_left_alone(seeded):
    """Live's id 34, the one genuinely in-flight batch."""
    ensure_schema(seeded)

    row = _rows(
        seeded,
        "SELECT packaging_date, package_type, carbonation_method, measured_abv "
        "FROM batches WHERE id = 7",
    )[0]
    assert set(row.values()) == {None}


def test_the_backfill_is_a_no_op_on_a_second_run(seeded):
    """Every write is conditional on the column still being NULL."""
    ensure_schema(seeded)
    before = _rows(
        seeded,
        "SELECT id, packaging_date, package_type, carbonation_method, "
        "measured_og, measured_fg, measured_abv, packaged_volume_l, "
        "priming_temp_c FROM batches ORDER BY id",
    )

    _alembic(seeded, "downgrade", COLUMNS_REVISION)
    _alembic(seeded, "upgrade", RELEASE_8_HEAD)
    # ... and again from the already-filled state.
    _alembic(seeded, "stamp", COLUMNS_REVISION)
    _alembic(seeded, "upgrade", RELEASE_8_HEAD)

    assert (
        _rows(
            seeded,
            "SELECT id, packaging_date, package_type, carbonation_method, "
            "measured_og, measured_fg, measured_abv, packaged_volume_l, "
            "priming_temp_c FROM batches ORDER BY id",
        )
        == before
    )


def test_the_backfill_does_not_overwrite_a_later_edit(seeded):
    """A re-run must not undo what the brewer has since typed in."""
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET package_type = 'bottles' WHERE id = 1")
        )

    _alembic(seeded, "stamp", COLUMNS_REVISION)
    _alembic(seeded, "upgrade", RELEASE_8_HEAD)

    assert _scalar(seeded, "SELECT package_type FROM batches WHERE id = 1") == (
        "bottles"
    )


# --------------------------------------------------------------------------
# rollback
# --------------------------------------------------------------------------


def test_downgrade_to_release_7_removes_every_trace(seeded):
    """The rollback target: live exactly as it was before release 8.

    This is what lets the go-live checklist say "downgrade + previous image"
    rather than "restore the pre-deploy dump": ``0065`` only ever copied
    values that are still sitting in ``brewfather_data``, and ``0064``'s
    downgrade takes the columns with it.
    """
    before = _rows(
        seeded,
        "SELECT id, batch_name, batch_number, batch_size, status, brewer, "
        "brew_date, recipe_id, brewfather_data FROM batches ORDER BY id",
    )

    ensure_schema(seeded)
    _alembic(seeded, "downgrade", RELEASE_7_HEAD)

    assert _version(seeded) == RELEASE_7_HEAD
    assert PACKAGING_COLUMNS.isdisjoint(_columns(seeded, "batches"))
    assert PACKAGING_CHECKS.isdisjoint(_constraints(seeded, "batches"))
    assert "ck_batches_status" in _constraints(seeded, "batches")
    assert (
        _rows(
            seeded,
            "SELECT id, batch_name, batch_number, batch_size, status, brewer, "
            "brew_date, recipe_id, brewfather_data FROM batches ORDER BY id",
        )
        == before
    )


def test_upgrade_downgrade_upgrade_lands_in_the_same_place(seeded):
    ensure_schema(seeded)
    first = _rows(
        seeded,
        "SELECT id, packaging_date, package_type, carbonation_method, "
        "measured_og, measured_fg, measured_abv, packaged_volume_l, "
        "priming_temp_c, carb_temp_c FROM batches ORDER BY id",
    )

    _alembic(seeded, "downgrade", RELEASE_7_HEAD)
    _alembic(seeded, "upgrade", RELEASE_8_HEAD)

    assert _version(seeded) == RELEASE_8_HEAD
    assert (
        _rows(
            seeded,
            "SELECT id, packaging_date, package_type, carbonation_method, "
            "measured_og, measured_fg, measured_abv, packaged_volume_l, "
            "priming_temp_c, carb_temp_c FROM batches ORDER BY id",
        )
        == first
    )


def test_downgrading_only_0065_clears_what_it_wrote(seeded):
    """Stopping at ``0064`` is a defined state, not a half-applied one."""
    ensure_schema(seeded)
    _alembic(seeded, "downgrade", COLUMNS_REVISION)

    assert _version(seeded) == COLUMNS_REVISION
    assert PACKAGING_COLUMNS <= _columns(seeded, "batches")
    for column in (
        "packaging_date",
        "package_type",
        "carbonation_method",
        "measured_abv",
        "measured_og",
        "measured_fg",
        "packaged_volume_l",
        "priming_temp_c",
    ):
        assert (
            _scalar(
                seeded,
                "SELECT count(*) FROM batches WHERE {c} IS NOT NULL".format(c=column),
            )
            == 0
        ), column


def test_downgrading_0065_leaves_a_later_edit_alone(seeded):
    """A downgrade must not destroy data newer than itself."""
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET package_type = 'bottles', "
                "priming_sugar_g = 90 WHERE id = 1"
            )
        )

    _alembic(seeded, "downgrade", COLUMNS_REVISION)

    row = _rows(
        seeded,
        "SELECT package_type, priming_sugar_g, packaging_date FROM batches "
        "WHERE id = 1",
    )[0]
    assert row["package_type"] == "bottles"
    assert row["priming_sugar_g"] == 90.0
    # The untouched values this revision did write are still cleared.
    assert row["packaging_date"] is None
