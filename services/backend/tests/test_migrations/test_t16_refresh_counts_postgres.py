"""What ``0071`` does to a PostgreSQL schema, and to the rows already there (#438).

``0071_refresh_run_counts`` adds two nullable INTEGER columns to
``beer_style_refresh_runs``. It carried the chain's head while release 18 was
current; release 19 adds ``0072`` (#444), so the "the chain ends here"
tripwire has moved on to ``test_t15_owner_postgres`` and what is left here is
that ``0071`` is still attached where this module expects it.

Two things are worth a real server rather than an assertion. The columns must
arrive **nullable with no default**, because live's two historical runs (both
from 2026-07-08) genuinely do not know what they updated and reading them as 0
would be a claim the data does not support. And the migration must leave every
existing row alone, including the counts those rows already carry.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place this
revision executes at all is a real server.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t16_refresh_counts_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T16 "
    "refresh-count migration tests",
)

# This release's revision, by name: the one place the chain's current end is
# pinned explicitly, so a revision added without updating this file is noticed
# here rather than nowhere.
REFRESH_COUNTS = "0071_refresh_run_counts"
CHAIN_HEAD = chain_head()
# What release 12 recorded, and what live runs right now: the rollback target.
RELEASE_12_HEAD = "0070_batch_notes_backfill"

TABLE = "beer_style_refresh_runs"
NEW_COLUMNS = {"updated_count", "unchanged_count"}
# The columns the run row has had since #46, which ``0071`` must not disturb.
EARLIER_COLUMNS = {
    "id",
    "status",
    "started_at",
    "finished_at",
    "imported_count",
    "total_count",
    "error_message",
    "created_at",
}

# Live's two runs, as of the 2026-10-25 dump: both "success", both reporting
# nothing imported, because the refresh they ran wrote a table the app does
# not read.
SEED = [
    {"id": 1, "status": "success", "imported_count": 0, "total_count": 390},
    {"id": 2, "status": "success", "imported_count": 0, "total_count": 390},
]


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t16_%s" % uuid.uuid4().hex[:10]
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
def at_release_12(pg_engine):
    """A database built to release 12's head and no further: live's shape."""
    _alembic(pg_engine, "upgrade", RELEASE_12_HEAD)
    assert _version(pg_engine) == RELEASE_12_HEAD
    with pg_engine.begin() as conn:
        for row in SEED:
            conn.execute(
                text(
                    "INSERT INTO beer_style_refresh_runs "
                    "(id, status, imported_count, total_count, created_at) "
                    "VALUES (:id, :status, :imported_count, :total_count, "
                    "'2026-07-08 12:00:00')"
                ),
                row,
            )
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
        ).one()


def _runs(engine):
    with engine.connect() as conn:
        return [
            dict(row._mapping)
            for row in conn.execute(
                text(
                    "SELECT id, status, imported_count, total_count "
                    "FROM beer_style_refresh_runs ORDER BY id"
                )
            )
        ]


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_release_18_is_still_in_the_chain(at_release_12):
    """``0071`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == REFRESH_COUNTS`` while release 18 was the
    head. It cannot keep saying that -- release 19 adds ``0072`` (#444) -- and
    the tripwire it was meant to be now lives in the module for whichever
    release is current, exactly as this module did for ``test_t8`` when it was
    written. What is still worth holding here is that the revision these tests
    upgrade to has not been renamed or detached, and that it still sits
    **directly** after release 12 with nothing wedged in between.
    """
    revisions = chain_revisions()
    assert RELEASE_12_HEAD in revisions
    assert REFRESH_COUNTS in revisions
    assert revisions.index(RELEASE_12_HEAD) + 1 == revisions.index(REFRESH_COUNTS)
    assert revisions.index(REFRESH_COUNTS) <= revisions.index(CHAIN_HEAD)


def test_release_12_has_neither_column(at_release_12):
    """Live's shape today: a run row that can only say what it added."""
    assert NEW_COLUMNS.isdisjoint(_columns(at_release_12, TABLE))
    assert EARLIER_COLUMNS <= _columns(at_release_12, TABLE)


# --------------------------------------------------------------------------
# the upgrade
# --------------------------------------------------------------------------


def test_upgrade_adds_both_columns(at_release_12):
    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)

    assert _version(at_release_12) == REFRESH_COUNTS
    assert NEW_COLUMNS <= _columns(at_release_12, TABLE)
    assert EARLIER_COLUMNS <= _columns(at_release_12, TABLE)


def test_the_new_columns_are_nullable_integers_with_no_default(at_release_12):
    """A run that does not know what it updated must read as nothing, not 0."""
    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)

    for column in sorted(NEW_COLUMNS):
        data_type, is_nullable, default = _column(at_release_12, TABLE, column)
        assert data_type == "integer"
        assert is_nullable == "YES"
        assert default is None


def test_the_rows_already_there_are_untouched(at_release_12):
    """Metadata-only: live's two runs keep every value they had."""
    before = _runs(at_release_12)

    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)

    assert _runs(at_release_12) == before
    with at_release_12.connect() as conn:
        counts = conn.execute(
            text(
                "SELECT updated_count, unchanged_count "
                "FROM beer_style_refresh_runs ORDER BY id"
            )
        ).all()
    assert counts == [(None, None), (None, None)]


def test_upgrading_twice_is_a_no_op(at_release_12):
    """The guard off the inspector, exercised rather than asserted."""
    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)
    _alembic(at_release_12, "downgrade", RELEASE_12_HEAD)
    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)

    assert NEW_COLUMNS <= _columns(at_release_12, TABLE)


# --------------------------------------------------------------------------
# the downgrade
# --------------------------------------------------------------------------


def test_downgrade_returns_the_table_to_release_12(at_release_12):
    before_columns = _columns(at_release_12, TABLE)
    before_rows = _runs(at_release_12)

    _alembic(at_release_12, "upgrade", REFRESH_COUNTS)
    _alembic(at_release_12, "downgrade", RELEASE_12_HEAD)

    assert _version(at_release_12) == RELEASE_12_HEAD
    assert _columns(at_release_12, TABLE) == before_columns
    assert _runs(at_release_12) == before_rows
