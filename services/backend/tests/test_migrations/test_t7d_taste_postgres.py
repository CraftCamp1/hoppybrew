"""What ``0067`` and ``0068`` do to a PostgreSQL schema, and to live's rows.

``0067_batch_taste_cols`` adds two nullable columns and one CHECK;
``0068_batch_taste_backfill`` copies the tasting record out of
``brewfather_data.notes`` onto 10 of live's 34 batches. What is worth proving is
the set of rows it writes, the rows it deliberately does **not** write -- the
one whose Brewfather rating is 0 -- and that the pair rolls back to exactly
release 10's state.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place these
revisions execute at all is a real server. The CHECK is PostgreSQL-only in the
migration for the reason ``0067``'s docstring gives, which is another thing only
a server can show.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t7d_taste_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from modules.schema_manager import ensure_schema

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "taste migration tests",
)

# This release's two revisions, by name: the one place the chain's current end
# is pinned explicitly, so a revision added without updating this file is
# noticed here rather than nowhere.
TASTE_COLS = "0067_batch_taste_cols"
TASTE_BACKFILL = "0068_batch_taste_backfill"
CHAIN_HEAD = chain_head()
# What release 10 recorded, and what live runs right now: the rollback target,
# and where every downgrade below has to land.
RELEASE_10_HEAD = "0066_batch_conditioning_cols"

TASTE_COLUMNS = {"taste_notes", "taste_rating"}

# Release 10's columns, which `0067` must not disturb on the way past.
EARLIER_COLUMNS = {
    "packaging_date",
    "package_type",
    "measured_abv",
    "carbonation_method",
    "ready_to_drink_date",
    "conditioning_start_date",
    "conditioning_temp_c",
    "planned_packaging_date",
    "conditioning_notes",
}

RELEASE_10_CHECKS = {
    "ck_batches_status",
    "ck_batches_package_type",
    "ck_batches_carbonation_method",
    "ck_batches_priming_sugar_type",
}

TASTE_CHECK = "ck_batches_taste_rating"


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t7d_%s" % uuid.uuid4().hex[:10]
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
def at_release_10(pg_engine):
    """A database built to release 10's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_10_HEAD)
    assert _version(pg_engine) == RELEASE_10_HEAD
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


def _taste(engine):
    """``{id: (notes, rating)}`` for every row that has either."""
    return {
        row["id"]: (row["taste_notes"], row["taste_rating"])
        for row in _rows(
            engine,
            "SELECT id, taste_notes, taste_rating FROM batches "
            "WHERE taste_notes IS NOT NULL OR taste_rating IS NOT NULL "
            "ORDER BY id",
        )
    }


# --------------------------------------------------------------------------
# live's rows, reproduced
# --------------------------------------------------------------------------
#
# Measured on the 2026-10-21 14:32 CEST dump. Live has 34 batches; these are
# the shapes that decide something, with their real ids:
#
# id 2   `complete`, a note and a rating of 100 -- the only non-archived row
#        in the backfill, and the batch the complete card is first seen on.
# id 13  archived, a note and `tasteRating: null` -- notes without a rating.
# id 15  archived, note + 21. Not every rating is 100.
# id 23  archived, note + 3. The low end, and proof nothing clamps.
# id 33  archived, **`tasteRating: 0` and no note** -- the one row the backfill
#        refuses, because 0 and "never rated" are the same thing on a 0-100
#        scale. Left NULL, and logged.
# id 34  `brewing`, no `brewfather_data` at all. 1 of live's 34 rows.
#
# Plus three shapes live does not have today but the mapping has to answer for,
# because an import or a hand-edited blob could produce any of them:
#
# id 90  a whitespace-only note: an empty tasting record reads like a judgement
#        that says nothing, which is worse than "not recorded".
# id 91  a rating of 101 and a rating-shaped string -- out of range, and the
#        wrong type.
# id 92  `tasteRating: true`. A bool is an int in Python, so without a guard
#        this would store a rating of 1.

NOTE_2 = "People tend to say it is a bit bitter, but I like it."
NOTE_13 = "Due to the excessive amount of yeast, the beer is cloudy."
NOTE_15 = "Very boring, there is hardly any flavour to it."
NOTE_23 = "American IPA Batch #1. Perfect carbonation."

SEED = [
    {"id": 2, "status": "complete", "notes": {"tasteNotes": NOTE_2, "tasteRating": 100}},
    {
        "id": 13,
        "status": "archived",
        "notes": {"tasteNotes": NOTE_13, "tasteRating": None},
    },
    {"id": 15, "status": "archived", "notes": {"tasteNotes": NOTE_15, "tasteRating": 21}},
    {"id": 23, "status": "archived", "notes": {"tasteNotes": NOTE_23, "tasteRating": 3}},
    {
        "id": 33,
        "status": "archived",
        "notes": {"tasteNotes": None, "tasteRating": 0, "batchNotes": "kept"},
    },
    {"id": 34, "status": "brewing", "notes": None},
    {"id": 90, "status": "archived", "notes": {"tasteNotes": "   ", "tasteRating": None}},
    {"id": 91, "status": "archived", "notes": {"tasteNotes": None, "tasteRating": 101}},
    {"id": 92, "status": "archived", "notes": {"tasteNotes": None, "tasteRating": True}},
]

# What `0068` must write, and nothing else.
EXPECTED_BACKFILL = {
    2: (NOTE_2, 100),
    13: (NOTE_13, None),
    15: (NOTE_15, 21),
    23: (NOTE_23, 3),
}

# ``brew_date`` as an epoch: it is naive before ``0083_timestamps_utc`` (#318)
# and aware after, and the epoch of a naive value is its wall clock read as
# UTC -- so this still asserts that the instant does not move.
BATCH_SELECT = (
    "SELECT id, batch_name, batch_number, batch_size, status, brewer, "
    "extract(epoch from brew_date) AS brew_date, recipe_id, brewfather_data, packaging_date, measured_abv, "
    "carbonation_method, conditioning_start_date FROM batches ORDER BY id"
)


@pytest.fixture
def seeded(at_release_10):
    """Release 10's schema with live's decisive rows in it."""
    with at_release_10.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T7d')"))
        for row in SEED:
            blob = (
                None
                if row["notes"] is None
                else json.dumps(
                    {
                        "notes": row["notes"],
                        # Enough of the rest of a real record to show the
                        # backfill reads only `notes` and copies nothing else.
                        "measured": {"measuredAbv": 5.6},
                        "carbonation": {"type": "Keg (Force)", "force": 10.8},
                    }
                )
            )
            conn.execute(
                text(
                    "INSERT INTO batches (id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, recipe_id, "
                    "brewfather_data) VALUES (:id, :name, :id, 20, :status, "
                    "'Tester', '2021-05-01 12:00:00', 1, CAST(:data AS json))"
                ),
                {
                    "id": row["id"],
                    "name": "T7d batch %s" % row["id"],
                    "status": row["status"],
                    "data": blob,
                },
            )
    return at_release_10


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_11_is_still_in_the_chain(at_release_10):
    """``0067`` and ``0068`` are still where this module thinks they are.

    This asserted ``CHAIN_HEAD == TASTE_BACKFILL`` while release 11 was the
    head. It cannot keep saying that -- release 12 adds ``0069`` and ``0070``
    (#403) -- and the tripwire it was meant to be now lives in the module for
    whichever release is current, as it already did for ``test_t7b1``. What is
    still worth holding here is that the two revisions these tests upgrade to
    and downgrade from have not been renamed or detached from the chain, and
    that they are still adjacent: the columns, then the data, then nothing
    wedged in between either of them or release 10.
    """
    revisions = chain_revisions()
    assert RELEASE_10_HEAD in revisions
    assert TASTE_COLS in revisions
    assert TASTE_BACKFILL in revisions
    assert revisions.index(RELEASE_10_HEAD) + 1 == revisions.index(TASTE_COLS)
    assert revisions.index(TASTE_COLS) + 1 == revisions.index(TASTE_BACKFILL)
    assert revisions.index(TASTE_BACKFILL) <= revisions.index(CHAIN_HEAD)


def test_release_10_has_neither_column(at_release_10):
    """Live's shape today: a complete phase with nowhere to put a tasting."""
    assert TASTE_COLUMNS.isdisjoint(_columns(at_release_10, "batches"))
    assert TASTE_CHECK not in _constraints(at_release_10, "batches")


def test_release_10_already_has_its_columns_and_checks(at_release_10):
    """What ``0067`` must leave exactly as it found it."""
    assert EARLIER_COLUMNS <= _columns(at_release_10, "batches")
    assert RELEASE_10_CHECKS <= _constraints(at_release_10, "batches")


# --------------------------------------------------------------------------
# 0067 -- the two columns and the CHECK
# --------------------------------------------------------------------------


def test_both_columns_are_added_nullable_with_no_default(at_release_10):
    ensure_schema(at_release_10)
    assert _version(at_release_10) == CHAIN_HEAD
    assert TASTE_COLUMNS <= _columns(at_release_10, "batches")

    for column in TASTE_COLUMNS:
        _data_type, is_nullable, default = _column(at_release_10, "batches", column)
        assert is_nullable == "YES", column
        # No database-side default either: "not recorded" has exactly one
        # representation, and it is NULL. A DEFAULT would hand every one of
        # live's 34 batches a value nobody entered.
        assert default is None, column


def test_the_notes_are_text_and_the_rating_is_a_smallint(at_release_10):
    """The rating's type is part of the decision, not an implementation detail.

    ``SMALLINT`` says a rating is a whole number out of a hundred. A ``FLOAT``
    would admit 83.47, which is false precision about a judgement made by
    drinking a beer.
    """
    ensure_schema(at_release_10)

    assert _column(at_release_10, "batches", "taste_notes")[0] == "text"
    assert _column(at_release_10, "batches", "taste_rating")[0] == "smallint"


def test_the_check_is_created_and_release_10s_four_survive(at_release_10):
    ensure_schema(at_release_10)

    constraints = _constraints(at_release_10, "batches")
    assert TASTE_CHECK in constraints
    assert RELEASE_10_CHECKS <= constraints


@pytest.mark.parametrize("rating", [1, 50, 100, None])
def test_the_check_admits_a_rating_in_range_and_null(seeded, rating):
    ensure_schema(seeded)

    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET taste_rating = :r WHERE id = 34"),
            {"r": rating},
        )

    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 34") == rating


@pytest.mark.parametrize("rating", [0, -1, 101, 1000])
def test_the_check_refuses_a_rating_outside_1_to_100(seeded, rating):
    """0 is refused for the same reason 101 is, and it is the one that matters.

    A stored 0 on a 0-100 scale cannot be told apart from "never rated", so
    admitting it would give "unrated" a second representation that every
    consumer would then have to decide how to render. NULL is the one
    representation; the CHECK is what keeps it the only one, against a bulk
    update or an import rather than against the API -- ``BatchUpdate``'s bound
    is what answers a client.
    """
    ensure_schema(seeded)

    with pytest.raises(IntegrityError):
        with seeded.begin() as conn:
            conn.execute(
                text("UPDATE batches SET taste_rating = :r WHERE id = 34"),
                {"r": rating},
            )


# --------------------------------------------------------------------------
# 0068 -- the backfill
# --------------------------------------------------------------------------


def test_the_backfill_writes_exactly_the_rows_with_a_tasting_record(seeded):
    ensure_schema(seeded)

    assert _taste(seeded) == EXPECTED_BACKFILL


def test_the_rating_of_zero_is_left_unrated(seeded):
    """Live's id 33, and the reason the CHECK excludes 0.

    The source value really is ``0``, and the backfill really does see it --
    ``_is_refused_zero`` logs it by measured id. What it must not do is store
    it, because the complete card would then have to render a 0 out of 100 as
    something, and every option is a lie: a rating nobody gave, or a missing
    value shown as 0.
    """
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 33") is None
    assert _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 33") is None


def test_a_null_rating_leaves_the_note_alone(seeded):
    """``tasteRating: null`` on 24 live rows must not stop the note landing."""
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 13") == NOTE_13
    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 13") is None


def test_an_empty_note_a_bool_and_an_out_of_range_rating_are_all_skipped(seeded):
    """Three shapes that must produce nothing rather than something wrong.

    The bool is the subtle one: ``True`` is an ``int`` in Python, so without
    the guard in ``_as_rating`` it would have been stored as a rating of 1 --
    inside the CHECK, indistinguishable from a real judgement, and wrong.
    """
    ensure_schema(seeded)

    for batch_id in (90, 91, 92):
        assert (
            _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = :i", i=batch_id)
            is None
        ), batch_id
        assert (
            _scalar(
                seeded, "SELECT taste_rating FROM batches WHERE id = :i", i=batch_id
            )
            is None
        ), batch_id


def test_the_backfill_touches_nothing_but_the_two_new_columns(seeded):
    """Including ``brewfather_data`` itself, which is what makes this reversible."""
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)

    assert _rows(seeded, BATCH_SELECT) == before
    # And ``batchNotes`` is still sitting in the blob on id 33, unimported.
    # It is #403, not this release.
    blob = _scalar(seeded, "SELECT brewfather_data FROM batches WHERE id = 33")
    assert blob["notes"]["batchNotes"] == "kept"


def test_a_row_with_no_brewfather_data_is_skipped_entirely(seeded):
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 34") is None
    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 34") is None


def test_the_backfill_is_a_no_op_on_a_second_run(seeded):
    """Guarded on "the column is still NULL", so a re-run changes nothing."""
    ensure_schema(seeded)
    first = _taste(seeded)

    _alembic(seeded, "stamp", TASTE_COLS)
    _alembic(seeded, "upgrade", TASTE_BACKFILL)

    assert _version(seeded) == TASTE_BACKFILL
    assert _taste(seeded) == first


def test_a_re_run_does_not_overwrite_an_edited_tasting_record(seeded):
    """The brewer's correction wins over the Brewfather original.

    This is what "only where the column is still NULL" is for: a note retyped
    through the complete card survives a partial apply, a replay, or a
    downgrade-and-upgrade cycle.
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET taste_notes = 'Tasted again in 2026: "
                "better than I remembered.', taste_rating = 92 WHERE id = 15"
            )
        )

    _alembic(seeded, "stamp", TASTE_COLS)
    _alembic(seeded, "upgrade", TASTE_BACKFILL)

    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 15") == 92
    assert "2026" in _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 15")


# --------------------------------------------------------------------------
# rollback
# --------------------------------------------------------------------------


def test_downgrading_only_the_backfill_clears_what_it_wrote(seeded):
    """Stopping at ``0067`` is a defined state, not a half-applied one."""
    ensure_schema(seeded)
    assert _taste(seeded) == EXPECTED_BACKFILL

    _alembic(seeded, "downgrade", TASTE_COLS)

    assert _version(seeded) == TASTE_COLS
    # The columns are still there -- that is 0067's job to undo -- and empty.
    assert TASTE_COLUMNS <= _columns(seeded, "batches")
    assert _taste(seeded) == {}


def test_downgrading_the_backfill_keeps_an_edited_record(seeded):
    """A downgrade must not destroy data newer than itself.

    The value is cleared only where it still equals what the mapping would
    compute from that row's ``brewfather_data``; id 15's retyped note does not,
    so it stays.
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET taste_notes = 'Tasted again in 2026.', "
                "taste_rating = 92 WHERE id = 15"
            )
        )

    _alembic(seeded, "downgrade", TASTE_COLS)

    assert _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 15") == (
        "Tasted again in 2026."
    )
    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 15") == 92
    # Everything that was still a copy of Brewfather's value is gone.
    assert set(_taste(seeded)) == {15}


def test_downgrade_to_release_10_removes_every_trace(seeded):
    """The rollback target: live exactly as it was before release 11.

    This is the assertion behind the go-live checklist's "downgrade plus the
    previous image". ``0068`` never modified ``brewfather_data``, so once the
    columns are dropped every value it wrote is still sitting in the blob it
    was copied from -- which is why the two revisions ship together and still
    roll back exactly.
    """
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)
    _alembic(seeded, "downgrade", RELEASE_10_HEAD)

    assert _version(seeded) == RELEASE_10_HEAD
    assert TASTE_COLUMNS.isdisjoint(_columns(seeded, "batches"))
    constraints = _constraints(seeded, "batches")
    assert TASTE_CHECK not in constraints
    # Release 10's own work is still there, constraints included.
    assert EARLIER_COLUMNS <= _columns(seeded, "batches")
    assert RELEASE_10_CHECKS <= constraints
    assert _rows(seeded, BATCH_SELECT) == before


def test_upgrade_downgrade_upgrade_lands_in_the_same_place(seeded):
    ensure_schema(seeded)
    first = _taste(seeded)
    rows = _rows(seeded, BATCH_SELECT)

    _alembic(seeded, "downgrade", RELEASE_10_HEAD)
    _alembic(seeded, "upgrade", TASTE_BACKFILL)

    assert _version(seeded) == TASTE_BACKFILL
    assert TASTE_COLUMNS <= _columns(seeded, "batches")
    assert _taste(seeded) == first == EXPECTED_BACKFILL
    assert _rows(seeded, BATCH_SELECT) == rows
