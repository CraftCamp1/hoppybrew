"""What ``0069`` and ``0070`` do to a PostgreSQL schema, and to live's rows (T8).

``0069_batch_notes_col`` adds one nullable TEXT column;
``0070_batch_notes_backfill`` copies ``brewfather_data.notes.batchNotes`` into
it on 6 of live's 34 batches. What is worth proving is the set of rows it
writes, the row it deliberately does **not** write -- the one whose
``batchNotes`` is a string that is empty once stripped -- and that the pair
rolls back to exactly release 11's state.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place these
revisions execute at all is a real server.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t8_notes_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modules.schema_manager import ensure_schema

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T8 notes "
    "migration tests",
)

# This release's two revisions, by name: the one place the chain's current end
# is pinned explicitly, so a revision added without updating this file is
# noticed here rather than nowhere.
NOTES_COL = "0069_batch_notes_col"
NOTES_BACKFILL = "0070_batch_notes_backfill"
CHAIN_HEAD = chain_head()
# What release 11 recorded, and what live runs right now: the rollback target,
# and where every downgrade below has to land.
RELEASE_11_HEAD = "0068_batch_taste_backfill"

NOTES_COLUMNS = {"notes"}

# Release 11's columns, which ``0069`` must not disturb on the way past. The
# last two are the ones most easily confused with this release's: one is the
# conditioning phase's own record, the other is the tasting note.
EARLIER_COLUMNS = {
    "packaging_date",
    "package_type",
    "carbonation_method",
    "conditioning_start_date",
    "conditioning_notes",
    "taste_notes",
    "taste_rating",
}

RELEASE_11_CHECKS = {
    "ck_batches_status",
    "ck_batches_package_type",
    "ck_batches_carbonation_method",
    "ck_batches_priming_sugar_type",
    "ck_batches_taste_rating",
}

# CHECKs on ``batches`` from revisions after the two this file is about.
LATER_BATCH_CHECKS = {
    "ck_batches_beverage_type",  # 0097_beverage_type
}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t8_%s" % uuid.uuid4().hex[:10]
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
def at_release_11(pg_engine):
    """A database built to release 11's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_11_HEAD)
    assert _version(pg_engine) == RELEASE_11_HEAD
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


def _notes(engine):
    """``{id: notes}`` for every row that has one."""
    return {
        row["id"]: row["notes"]
        for row in _rows(
            engine,
            "SELECT id, notes FROM batches WHERE notes IS NOT NULL ORDER BY id",
        )
    }


# --------------------------------------------------------------------------
# live's rows, reproduced
# --------------------------------------------------------------------------
#
# Measured on the 2026-10-21 17:33 CEST dump. Live has 34 batches, 33 of them
# with `brewfather_data`; by JSON type `notes.batchNotes` is null on 26, a
# string on 7, and absent on 1. These are the shapes that decide something,
# with their real ids:
#
# id 1   archived, `batchNotes` is a string that is **empty once stripped** --
#        the one row the backfill refuses, because an empty note reads like
#        something deliberately written blank. Left NULL, and logged.
# id 4   archived, a multi-line brew-day correction. The longest shape.
# id 11  archived, a one-line correction.
# id 16  archived, a note **and** a tasting note -- the two columns must not be
#        confused, and `0068` already filled the other one.
# id 23  archived, the long "lessons learned" note.
# id 26  archived, `batchNotes: null`. 26 live rows look like this.
# id 34  `brewing`, no `brewfather_data` at all. 1 of live's 34 rows.
#
# Plus two shapes live does not have today but the mapping has to answer for,
# because an import or a hand-edited blob could produce any of them:
#
# id 90  `batchNotes` is a number -- the wrong type, and `str` is the only one
#        a TEXT column should take from a blob without comment.
# id 91  `notes` itself is absent from the blob.

NOTE_4 = (
    "-PH measured to 5,35 during Mash In\n"
    "-pre boil volume 53 liters, should be closer to 57"
)
NOTE_11 = "Forgot to add Irish mos at the end of the boil."
NOTE_16 = "Everything went very well this time."
NOTE_23 = "Lessons learned from the first Brew Batch.\n\n----\n\nBoil harder."

SEED = [
    {"id": 1, "status": "archived", "notes": {"batchNotes": "   "}},
    {"id": 4, "status": "archived", "notes": {"batchNotes": NOTE_4}},
    {"id": 11, "status": "archived", "notes": {"batchNotes": NOTE_11}},
    {
        "id": 16,
        "status": "archived",
        "notes": {"batchNotes": NOTE_16, "tasteNotes": "Clean.", "tasteRating": 100},
    },
    {"id": 23, "status": "archived", "notes": {"batchNotes": NOTE_23}},
    {"id": 26, "status": "archived", "notes": {"batchNotes": None}},
    {"id": 34, "status": "brewing", "notes": None},
    {"id": 90, "status": "archived", "notes": {"batchNotes": 42}},
    {"id": 91, "status": "archived", "notes": {}},
]

# What ``0070`` must write, and nothing else.
EXPECTED_BACKFILL = {
    4: NOTE_4,
    11: NOTE_11,
    16: NOTE_16,
    23: NOTE_23,
}

# ``brew_date`` as an epoch: it is naive before ``0083_timestamps_utc`` (#318)
# and aware after, and the epoch of a naive value is its wall clock read as
# UTC -- so this still asserts that the instant does not move.
BATCH_SELECT = (
    "SELECT id, batch_name, batch_number, batch_size, status, brewer, "
    "extract(epoch from brew_date) AS brew_date, recipe_id, brewfather_data, conditioning_notes, taste_notes, "
    "taste_rating FROM batches ORDER BY id"
)


@pytest.fixture
def seeded(at_release_11):
    """Release 11's schema with live's decisive rows in it.

    Seeded *before* ``0069`` exists, so the backfill sees the same thing the
    live deploy will: rows whose ``notes`` column has just been added and is
    NULL on every one of them.
    """
    with at_release_11.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T8')"))
        for row in SEED:
            blob = (
                None
                if row["notes"] is None
                else json.dumps(
                    {
                        "notes": row["notes"],
                        # Enough of the rest of a real record to show the
                        # backfill reads only ``notes.batchNotes`` and copies
                        # nothing else.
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
                    "name": "T8 batch %s" % row["id"],
                    "status": row["status"],
                    "data": blob,
                },
            )
    return at_release_11


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_12_is_still_in_the_chain(at_release_11):
    """``0069`` and ``0070`` are still where this module thinks they are.

    This asserted ``CHAIN_HEAD == NOTES_BACKFILL`` while release 12 was the
    head. It cannot keep saying that -- release 18 adds ``0071`` (#438) -- and
    the tripwire it was meant to be now lives in the module for whichever
    release is current, as it already did for ``test_t7b1`` and ``test_t7d``.
    What is still worth holding here is that the two revisions these tests
    upgrade to and downgrade from have not been renamed or detached, and that
    they are still adjacent: the column, then the data, then nothing wedged in
    between either of them or release 11.
    """
    revisions = chain_revisions()
    assert RELEASE_11_HEAD in revisions
    assert NOTES_COL in revisions
    assert NOTES_BACKFILL in revisions
    assert revisions.index(RELEASE_11_HEAD) + 1 == revisions.index(NOTES_COL)
    assert revisions.index(NOTES_COL) + 1 == revisions.index(NOTES_BACKFILL)
    assert revisions.index(NOTES_BACKFILL) <= revisions.index(CHAIN_HEAD)


def test_release_11_has_no_notes_column(at_release_11):
    """Live's shape today: a notes box with nowhere to put a note."""
    assert NOTES_COLUMNS.isdisjoint(_columns(at_release_11, "batches"))


def test_release_11_already_has_its_columns_and_checks(at_release_11):
    """What ``0069`` must leave exactly as it found it."""
    assert EARLIER_COLUMNS <= _columns(at_release_11, "batches")
    assert RELEASE_11_CHECKS <= _constraints(at_release_11, "batches")


# --------------------------------------------------------------------------
# 0069 -- the column
# --------------------------------------------------------------------------


def test_the_column_is_added_nullable_text_with_no_default(at_release_11):
    ensure_schema(at_release_11)
    assert _version(at_release_11) == CHAIN_HEAD
    assert NOTES_COLUMNS <= _columns(at_release_11, "batches")

    data_type, is_nullable, default = _column(at_release_11, "batches", "notes")
    assert data_type == "text"
    assert is_nullable == "YES"
    # No database-side default either: "no note" has exactly one
    # representation, and it is NULL. A DEFAULT of '' would hand all 34 of
    # live's batches an empty note nobody wrote.
    assert default is None


def test_the_column_addition_adds_no_constraint(at_release_11):
    """Free text has nothing to constrain, and release 11's five survive.

    ``ensure_schema`` runs the chain to its head, so the CHECKs that later
    revisions put on ``batches`` arrive with it: those are named, and nothing
    else may appear.
    """
    before = _constraints(at_release_11, "batches")

    ensure_schema(at_release_11)

    assert _constraints(at_release_11, "batches") == before | LATER_BATCH_CHECKS
    assert RELEASE_11_CHECKS <= before
    assert LATER_BATCH_CHECKS.isdisjoint(before)


def test_a_long_note_is_stored_whole(seeded):
    """TEXT, not VARCHAR(n).

    The July ``VARCHAR(32)`` landmine is the reason this is asserted rather
    than assumed: a length-bounded column truncates or raises on the longest
    real note, and live's longest ``batchNotes`` is several paragraphs.
    """
    ensure_schema(seeded)
    long_note = "Lessons learned.\n\n" + ("x" * 20000)

    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET notes = :n WHERE id = 34"), {"n": long_note}
        )

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 34") == long_note


# --------------------------------------------------------------------------
# 0070 -- the backfill
# --------------------------------------------------------------------------


def test_the_backfill_writes_exactly_the_rows_with_a_note(seeded):
    ensure_schema(seeded)

    assert _notes(seeded) == EXPECTED_BACKFILL


def test_an_empty_note_is_left_as_no_note(seeded):
    """Live's id 1, and the one judgement call in the mapping.

    The source value really is a string, and the backfill really does see it --
    ``_is_refused_empty`` logs it by measured id. What it must not do is store
    it, because the card would then have to render an empty note as something,
    and "written blank" reads worse than "no notes".
    """
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 1") is None


def test_a_json_null_a_number_and_a_missing_key_are_all_skipped(seeded):
    """Three shapes that must produce nothing rather than something wrong.

    The JSON null is the common one -- 26 of live's 33 rows -- and it is why
    the mapping tests the *value* rather than the presence of the key: in SQL,
    ``brewfather_data->'notes' ? 'batchNotes'`` counts 32.
    """
    ensure_schema(seeded)

    for batch_id in (26, 90, 91):
        assert (
            _scalar(seeded, "SELECT notes FROM batches WHERE id = :i", i=batch_id)
            is None
        ), batch_id


def test_the_note_and_the_tasting_note_do_not_collide(seeded):
    """Id 16 carries both facts. ``0070`` must fill one and leave the other.

    They are different things -- "what happened on brew day" and "what it
    tasted like" -- and the whole reason #403 got its own column instead of
    being folded into an existing one.

    The taste columns are written by hand here rather than left to ``0068``,
    because the fixture builds to release 11's head *before* seeding: ``0068``
    has already run by the time these rows exist, so it never sees them. That
    is also what live looks like -- the tasting record is in the columns, not
    waiting in the blob -- and it is the state ``0070`` has to run next to.
    """
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET taste_notes = 'Clean.', taste_rating = 100, "
                "conditioning_notes = 'Two weeks cold.' WHERE id = 16"
            )
        )

    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 16") == NOTE_16
    assert _scalar(seeded, "SELECT taste_notes FROM batches WHERE id = 16") == "Clean."
    assert _scalar(seeded, "SELECT taste_rating FROM batches WHERE id = 16") == 100
    assert _scalar(
        seeded, "SELECT conditioning_notes FROM batches WHERE id = 16"
    ) == "Two weeks cold."


def test_the_backfill_touches_nothing_but_the_new_column(seeded):
    """Including ``brewfather_data`` itself, which is what makes this reversible."""
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)

    assert _rows(seeded, BATCH_SELECT) == before
    # And ``batchNotes`` is still sitting in the blob, which is where the
    # downgrade gets to put it back from.
    blob = _scalar(seeded, "SELECT brewfather_data FROM batches WHERE id = 4")
    assert blob["notes"]["batchNotes"] == NOTE_4


def test_a_row_with_no_brewfather_data_is_skipped_entirely(seeded):
    ensure_schema(seeded)

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 34") is None


def test_the_backfill_is_a_no_op_on_a_second_run(seeded):
    """Guarded on "the column is still NULL", so a re-run changes nothing."""
    ensure_schema(seeded)
    first = _notes(seeded)

    _alembic(seeded, "stamp", NOTES_COL)
    _alembic(seeded, "upgrade", NOTES_BACKFILL)

    assert _version(seeded) == NOTES_BACKFILL
    assert _notes(seeded) == first


def test_a_re_run_does_not_overwrite_an_edited_note(seeded):
    """The brewer's correction wins over the Brewfather original.

    This is what "only where the column is still NULL" is for: a note retyped
    in the planning box survives a partial apply, a replay, or a
    downgrade-and-upgrade cycle.
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET notes = 'Rewritten in 2026.' WHERE id = 11")
        )

    _alembic(seeded, "stamp", NOTES_COL)
    _alembic(seeded, "upgrade", NOTES_BACKFILL)

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 11") == (
        "Rewritten in 2026."
    )


# --------------------------------------------------------------------------
# rollback
# --------------------------------------------------------------------------


def test_downgrading_only_the_backfill_clears_what_it_wrote(seeded):
    """Stopping at ``0069`` is a defined state, not a half-applied one."""
    ensure_schema(seeded)
    assert _notes(seeded) == EXPECTED_BACKFILL

    _alembic(seeded, "downgrade", NOTES_COL)

    assert _version(seeded) == NOTES_COL
    # The column is still there -- that is 0069's job to undo -- and empty.
    assert NOTES_COLUMNS <= _columns(seeded, "batches")
    assert _notes(seeded) == {}


def test_downgrading_the_backfill_keeps_an_edited_note(seeded):
    """A downgrade must not destroy data newer than itself.

    The value is cleared only where it still equals what the mapping would
    compute from that row's ``brewfather_data``; id 11's retyped note does not,
    so it stays.
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET notes = 'Rewritten in 2026.' WHERE id = 11")
        )

    _alembic(seeded, "downgrade", NOTES_COL)

    assert _notes(seeded) == {11: "Rewritten in 2026."}


def test_downgrading_the_backfill_keeps_a_note_on_an_unimported_batch(seeded):
    """A note typed onto a batch that never came from Brewfather.

    Id 34 has no ``brewfather_data`` at all, so the mapping computes nothing
    for it and the downgrade has nothing to compare against -- which must mean
    "leave it alone", not "clear it".
    """
    ensure_schema(seeded)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE batches SET notes = 'Typed by hand.' WHERE id = 34"))

    _alembic(seeded, "downgrade", NOTES_COL)

    assert _scalar(seeded, "SELECT notes FROM batches WHERE id = 34") == (
        "Typed by hand."
    )


def test_downgrade_to_release_11_removes_every_trace(seeded):
    """The rollback target: live exactly as it was before release 12.

    This is the assertion behind the go-live checklist's "downgrade plus the
    previous image". ``0070`` never modified ``brewfather_data``, so once the
    column is dropped every value it wrote is still sitting in the blob it was
    copied from -- which is why the two revisions ship together and still roll
    back exactly.
    """
    before = _rows(seeded, BATCH_SELECT)

    ensure_schema(seeded)
    _alembic(seeded, "downgrade", RELEASE_11_HEAD)

    assert _version(seeded) == RELEASE_11_HEAD
    assert NOTES_COLUMNS.isdisjoint(_columns(seeded, "batches"))
    # Release 11's own work is still there, constraints included.
    assert EARLIER_COLUMNS <= _columns(seeded, "batches")
    assert RELEASE_11_CHECKS <= _constraints(seeded, "batches")
    assert _rows(seeded, BATCH_SELECT) == before


def test_upgrade_downgrade_upgrade_lands_in_the_same_place(seeded):
    ensure_schema(seeded)
    first = _notes(seeded)
    rows = _rows(seeded, BATCH_SELECT)

    _alembic(seeded, "downgrade", RELEASE_11_HEAD)
    _alembic(seeded, "upgrade", NOTES_BACKFILL)

    assert _version(seeded) == NOTES_BACKFILL
    assert NOTES_COLUMNS <= _columns(seeded, "batches")
    assert _notes(seeded) == first == EXPECTED_BACKFILL
    assert _rows(seeded, BATCH_SELECT) == rows
