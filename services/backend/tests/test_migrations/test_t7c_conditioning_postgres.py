"""What ``0066`` does to a PostgreSQL schema, and to live's rows.

``0066_batch_conditioning_cols`` adds four nullable columns and nothing else:
no CHECK constraints, because none of the four is a closed set, and no
backfill, because there is nothing honest to backfill from. So what is worth
proving is mostly what it does *not* do -- 0 rows touched, nothing invented,
and a downgrade that leaves release 9's shape exactly as it was.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place the
revision executes at all is a real server.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t7c_conditioning_postgres.py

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
    "conditioning migration tests",
)

# This release's head, by name: the one place the chain's current end is
# pinned explicitly, so a revision added without updating this file is noticed
# here rather than nowhere.
RELEASE_10_HEAD = "0066_batch_conditioning_cols"
CHAIN_HEAD = chain_head()
# What release 9 recorded, and what live runs right now: the rollback target,
# and where every downgrade below has to land.
RELEASE_9_HEAD = "0065_batch_packaging_backfill"

CONDITIONING_COLUMNS = {
    "conditioning_start_date",
    "conditioning_temp_c",
    "planned_packaging_date",
    "conditioning_notes",
}

# Release 9's columns, which `0066` must not disturb on the way past.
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

BATCH_CHECKS = {
    "ck_batches_status",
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
    name = "hb_t7c_%s" % uuid.uuid4().hex[:10]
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
def at_release_9(pg_engine):
    """A database built to release 9's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_9_HEAD)
    assert _version(pg_engine) == RELEASE_9_HEAD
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
                "SELECT data_type, is_nullable, column_default "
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
# Only the shapes that decide something here, since nothing is backfilled:
#
# id 4   live's batch 4 -- the one batch in `conditioning`, a 2021 Brewfather
#        import that release 9's backfill already gave a packaging record. The
#        batch this release's card is first looked at on.
# id 34  live's batch 34 -- `brewing`, no brewfather_data, and one of the two
#        batches that carry a `keg_day` milestone task.
# id 3   the other `keg_day` task holder.
#
# The packaging columns are written here rather than left to ``0065``, because
# the fixture below starts *at* release 9: the backfill has already run on live
# and these are the values it left. Writing them explicitly is also what makes
# "a release-10 rollback does not cost the release-9 record" a real assertion.

SEED = [
    {
        "id": 3,
        "status": "archived",
        "brew_date": "2021-05-01 12:00:00",
        "data": {
            "bottlingDate": 1620583749000,
            "carbonation": {"type": "Keg (Force)", "force": 10.8},
            "measured": {"measuredAbv": 5.6, "measuredOg": 1.054},
        },
        "packaging": {
            "packaging_date": "2021-05-09",
            "package_type": "keg",
            "carbonation_method": "forced",
            "measured_abv": 5.6,
        },
        "keg_day": "2021-05-17",
    },
    {
        "id": 4,
        "status": "conditioning",
        "brew_date": "2021-12-10 12:00:00",
        "data": {
            "bottlingDate": 1640559600000,  # 2021-12-27 in Europe/Oslo
            "carbonation": {"type": "Sugar", "force": None},
            "measured": {"measuredAbv": 5.6},
        },
        # Only ``Keg (Force)`` implies a vessel, so this row has no
        # ``package_type`` -- exactly as live's batch 4 reads today.
        "packaging": {
            "packaging_date": "2021-12-27",
            "package_type": None,
            "carbonation_method": "priming",
            "measured_abv": 5.6,
        },
        "keg_day": None,
    },
    {
        "id": 34,
        "status": "brewing",
        "brew_date": "2026-06-06 12:00:00",
        "data": None,
        "packaging": None,
        "keg_day": "2026-06-22",
    },
]

# ``brew_date`` as an epoch: it is naive before ``0083_timestamps_utc`` (#318)
# and aware after, and the epoch of a naive value is its wall clock read as
# UTC -- so this still asserts that the instant does not move.
BATCH_SELECT = (
    "SELECT id, batch_name, batch_number, batch_size, status, brewer, "
    "extract(epoch from brew_date) AS brew_date, recipe_id, brewfather_data, packaging_date, package_type, "
    "measured_abv, carbonation_method FROM batches ORDER BY id"
)


@pytest.fixture
def seeded(at_release_9):
    """Release 9's schema with live's decisive rows in it."""
    with at_release_9.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T7c')"))
        for row in SEED:
            conn.execute(
                text(
                    "INSERT INTO batches (id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, recipe_id, "
                    "brewfather_data) VALUES (:id, :name, :id, 20, "
                    ":status, 'Tester', :brew_date, 1, CAST(:data AS json))"
                ),
                {
                    "id": row["id"],
                    "name": "T7c batch %s" % row["id"],
                    "status": row["status"],
                    "brew_date": row["brew_date"],
                    "data": json.dumps(row["data"]) if row["data"] else None,
                },
            )
            if row["packaging"]:
                conn.execute(
                    text(
                        "UPDATE batches SET packaging_date = :packaging_date, "
                        "package_type = :package_type, carbonation_method = "
                        ":carbonation_method, measured_abv = :measured_abv "
                        "WHERE id = :id"
                    ),
                    {"id": row["id"], **row["packaging"]},
                )
            if row["keg_day"]:
                conn.execute(
                    text(
                        "INSERT INTO batch_tasks (batch_id, title, "
                        "is_milestone, milestone_type, scheduled_date, "
                        "sort_order) VALUES (:id, 'Kegging Day', true, "
                        "'keg_day', :scheduled, 0)"
                    ),
                    {"id": row["id"], "scheduled": row["keg_day"]},
                )
    return at_release_9


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_10s_revision_is_still_in_the_chain(at_release_9):
    """``0066`` is still there, and still straight after release 9.

    This asserted ``CHAIN_HEAD == RELEASE_10_HEAD`` while release 10 *was* the
    head. Release 11 added ``0067`` and ``0068``, so it now asserts
    what ``chain.py`` says a past release's module should: "my revision is
    still in the chain, and the chain still goes through it in the right
    place". Pinning the head here instead means every later release breaks a
    test that says nothing about that release.
    """
    revisions = chain_revisions()
    assert RELEASE_10_HEAD in revisions
    # Straight after release 9, with nothing wedged in between.
    assert revisions[revisions.index(RELEASE_10_HEAD) - 1] == RELEASE_9_HEAD
    # And the head has moved past it, which is what release 11 did.
    assert CHAIN_HEAD != RELEASE_10_HEAD


def test_release_9_has_none_of_this(at_release_9):
    """Live's shape today: a conditioning phase that records nothing."""
    assert CONDITIONING_COLUMNS.isdisjoint(_columns(at_release_9, "batches"))


def test_release_9_already_has_its_columns_and_checks(at_release_9):
    """What ``0066`` must leave exactly as it found it."""
    assert PACKAGING_COLUMNS <= _columns(at_release_9, "batches")
    assert BATCH_CHECKS <= _constraints(at_release_9, "batches")


# --------------------------------------------------------------------------
# 0066 -- the four columns
# --------------------------------------------------------------------------


def test_all_four_columns_are_added_nullable(at_release_9):
    ensure_schema(at_release_9)
    assert _version(at_release_9) == CHAIN_HEAD
    assert CONDITIONING_COLUMNS <= _columns(at_release_9, "batches")

    for column in CONDITIONING_COLUMNS:
        data_type, is_nullable, default = _column(at_release_9, "batches", column)
        assert is_nullable == "YES", column
        # No database-side default either: "not recorded" has exactly one
        # representation, and it is NULL. A DEFAULT would hand every one of
        # live's 34 batches a value nobody entered.
        assert default is None, column


def test_the_dates_are_dates_the_temperature_is_a_double_notes_are_text(
    at_release_9,
):
    """Each column's type carries its meaning, which is why these are columns.

    ``conditioning_temp_c`` is named for its unit, unlike
    ``brewfather_data.carbonation.force`` -- 26 rows of a bare number whose
    unit took a reverse-engineered calculation to establish (design note 3.1).
    """
    ensure_schema(at_release_9)

    assert _column(at_release_9, "batches", "conditioning_start_date")[0] == "date"
    assert _column(at_release_9, "batches", "planned_packaging_date")[0] == "date"
    assert (
        _column(at_release_9, "batches", "conditioning_temp_c")[0]
        == "double precision"
    )
    assert _column(at_release_9, "batches", "conditioning_notes")[0] == "text"


def test_0066_adds_no_constraints_and_disturbs_none(at_release_9):
    """No closed sets here, so no CHECKs -- and release 9's four survive.

    Upgraded to ``0066`` specifically rather than through ``ensure_schema``,
    which goes to the head: release 11's ``0067`` adds
    ``ck_batches_taste_rating``, so "the constraint set is unchanged" is only a
    statement about ``0066`` if ``0066`` is where it stops.
    """
    before = _constraints(at_release_9, "batches")

    _alembic(at_release_9, "upgrade", RELEASE_10_HEAD)

    assert _version(at_release_9) == RELEASE_10_HEAD
    assert _constraints(at_release_9, "batches") == before
    assert BATCH_CHECKS <= before


def test_0066_touches_no_rows(seeded):
    """Metadata only, and no backfill: 34 live batches, 0 rows changed."""
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)

    after = _rows(seeded, BATCH_SELECT)
    assert after == before
    # And the four new columns are empty on every row, including the one batch
    # that really is in conditioning.
    for row in _rows(
        seeded,
        "SELECT conditioning_start_date, conditioning_temp_c, "
        "planned_packaging_date, conditioning_notes FROM batches ORDER BY id",
    ):
        assert set(row.values()) == {None}


def test_nothing_is_inferred_from_the_workflow_history(seeded):
    """The backfill that was considered and rejected.

    ``batch_workflow_history`` has 3 ``fermenting -> conditioning`` rows on
    live, and their ``changed_at`` could be read as a conditioning start date.
    Two of those batches have long since moved on and the third was bottled in
    2021, so writing it would invent a fact rather than recover one. This test
    exists so that reading it back in later is a deliberate change with a
    failing test in front of it.
    """
    with seeded.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO batch_workflow_history (batch_id, from_status, "
                "to_status, changed_at) VALUES (4, 'fermenting', "
                "'conditioning', '2021-12-20 10:00:00')"
            )
        )

    ensure_schema(seeded)

    assert (
        _scalar(seeded, "SELECT conditioning_start_date FROM batches WHERE id = 4")
        is None
    )


def test_the_keg_day_tasks_are_left_alone(seeded):
    """Batches 3 and 34 keep their Kegging Day tasks untouched.

    ``planned_packaging_date`` is authoritative over this task and the write
    path upserts it, but the *migration* writes nothing -- so until a planned
    date is entered, both facts are exactly where release 9 left them.
    """
    before = _rows(
        seeded,
        "SELECT batch_id, title, milestone_type, scheduled_date FROM "
        "batch_tasks ORDER BY batch_id",
    )
    assert len(before) == 2

    ensure_schema(seeded)

    assert (
        _rows(
            seeded,
            "SELECT batch_id, title, milestone_type, scheduled_date FROM "
            "batch_tasks ORDER BY batch_id",
        )
        == before
    )
    assert before[0]["scheduled_date"] == date(2021, 5, 17)
    assert before[1]["scheduled_date"] == date(2026, 6, 22)


def test_the_upgrade_is_a_no_op_on_a_second_run(seeded):
    """Guarded per column, so a partial apply or a re-run changes nothing."""
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET conditioning_start_date = '2026-10-15', "
                "conditioning_temp_c = 2.5 WHERE id = 4"
            )
        )

    _alembic(seeded, "downgrade", RELEASE_9_HEAD)
    _alembic(seeded, "upgrade", RELEASE_10_HEAD)
    # And again, from the head, which is what a re-run of the upgrade is.
    _alembic(seeded, "upgrade", RELEASE_10_HEAD)

    assert _version(seeded) == RELEASE_10_HEAD
    assert CONDITIONING_COLUMNS <= _columns(seeded, "batches")


# --------------------------------------------------------------------------
# rollback
# --------------------------------------------------------------------------


def test_downgrade_to_release_9_removes_every_trace(seeded):
    """The rollback target: live exactly as it was before release 10.

    Nothing was backfilled, so the only thing a downgrade can lose is what was
    typed into the conditioning card after the release -- which is what lets
    the go-live checklist say "downgrade plus the previous image" rather than
    "restore the pre-deploy dump".
    """
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)
    _alembic(seeded, "downgrade", RELEASE_9_HEAD)

    assert _version(seeded) == RELEASE_9_HEAD
    assert CONDITIONING_COLUMNS.isdisjoint(_columns(seeded, "batches"))
    # Release 9's own work is still there, constraints included.
    assert PACKAGING_COLUMNS <= _columns(seeded, "batches")
    assert BATCH_CHECKS <= _constraints(seeded, "batches")
    assert _rows(seeded, BATCH_SELECT) == before


def test_downgrade_keeps_a_typed_conditioning_record_out_of_the_way(seeded):
    """A downgrade after real use drops the columns and nothing else.

    The packaging record ``0065`` gave batch 4 has to survive a release-10
    rollback -- that is the whole point of the two releases being separable.
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET conditioning_start_date = '2026-10-15', "
                "conditioning_notes = 'gelatine' WHERE id = 4"
            )
        )

    _alembic(seeded, "downgrade", RELEASE_9_HEAD)

    assert CONDITIONING_COLUMNS.isdisjoint(_columns(seeded, "batches"))
    assert _scalar(
        seeded, "SELECT packaging_date FROM batches WHERE id = 4"
    ) == date(2021, 12, 27)
    assert (
        _scalar(seeded, "SELECT carbonation_method FROM batches WHERE id = 4")
        == "priming"
    )


def test_upgrade_downgrade_upgrade_lands_in_the_same_place(seeded):
    ensure_schema(seeded)
    first = _rows(seeded, BATCH_SELECT)

    _alembic(seeded, "downgrade", RELEASE_9_HEAD)
    _alembic(seeded, "upgrade", RELEASE_10_HEAD)

    assert _version(seeded) == RELEASE_10_HEAD
    assert CONDITIONING_COLUMNS <= _columns(seeded, "batches")
    assert _rows(seeded, BATCH_SELECT) == first
