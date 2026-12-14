"""What ``0074_fermentation_plan`` does to a PostgreSQL schema, and to live's rows.

``0074`` adds ``batches.fermentation_started_at`` (timestamptz) and
``fermentation_readings.pressure_bar`` (float), both nullable, and backfills
the first from the latest ``batch_workflow_history`` row moving a batch *to*
``fermenting``. Worth proving on a real server: the naive history timestamp is
read as UTC (``AT TIME ZONE 'UTC'``), a batch without such a row is left NULL,
a value already there is never overwritten, and the downgrade returns the
release-20 shape. It carries this release's head, so this module is also where
"the chain ends here" is pinned by name.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T18 "
    "fermentation plan migration tests",
)

PLAN = "0074_fermentation_plan"
CHAIN_HEAD = chain_head()
PREVIOUS_HEAD = "0073_notifications"
NEW_COLUMNS = {
    ("batches", "fermentation_started_at"),
    ("fermentation_readings", "pressure_bar"),
}


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t18_%s" % uuid.uuid4().hex[:10]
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


def _columns(engine, table):
    return {c["name"] for c in inspect(engine).get_columns(table)}


def _has(engine):
    return {(t, c) for t, c in NEW_COLUMNS if c in _columns(engine, t)}


@pytest.fixture
def seeded(pg_engine):
    """Release 20's schema with three batches like live's.

    1: moved to fermenting twice (the latest row wins) -- batch 34's shape.
    2: an imported batch with no history at all -- stays NULL.
    3: fermenting, but with no history row *to* fermenting -- stays NULL.
    """
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T18')"))
        for batch_id, status in ((1, "fermenting"), (2, "complete"), (3, "fermenting")):
            conn.execute(
                text(
                    "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                    "status, brewer, brew_date, recipe_id) VALUES (:id, :name, :id, "
                    "20, :status, 'Tester', '2026-12-06 09:00:00', 1)"
                ),
                {"id": batch_id, "name": "T18 batch %s" % batch_id, "status": status},
            )
        for batch_id, to_status, when in (
            (1, "fermenting", "2026-12-01 08:00:00"),
            (1, "brewing", "2026-12-02 08:00:00"),
            (1, "fermenting", "2026-12-07 09:38:04"),
            (3, "brewing", "2026-12-07 10:00:00"),
        ):
            conn.execute(
                text(
                    "INSERT INTO batch_workflow_history (batch_id, from_status, "
                    "to_status, changed_at) VALUES (:b, 'planning', :to, :at)"
                ),
                {"b": batch_id, "to": to_status, "at": when},
            )
    return pg_engine


def test_this_release_is_still_in_the_chain():
    """``0074`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == PLAN`` while it was the head. The next release
    adds ``0075_reading_excluded``, and the tripwire now lives in
    ``test_t19_reading_excluded_postgres``. What is still worth holding here is
    that ``0074`` comes directly after ``0073``, with nothing wedged in.
    """
    revisions = chain_revisions()
    assert PLAN in revisions
    assert revisions.index(PREVIOUS_HEAD) + 1 == revisions.index(PLAN)
    assert revisions.index(PLAN) <= revisions.index(CHAIN_HEAD)


def test_upgrade_adds_both_columns_and_the_downgrade_removes_them(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _has(pg_engine) == set()

    _alembic(pg_engine, "upgrade", PLAN)
    assert _has(pg_engine) == NEW_COLUMNS

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _has(pg_engine) == set()


def _started(engine):
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, fermentation_started_at FROM batches ORDER BY id")
        ).all()
    return dict(rows)


def test_the_backfill_takes_the_latest_move_to_fermenting_as_utc(seeded):
    _alembic(seeded, "upgrade", PLAN)
    started = _started(seeded)
    assert started[1] == datetime(2026, 12, 7, 9, 38, 4, tzinfo=timezone.utc)
    assert started[2] is None
    assert started[3] is None


def test_the_backfill_never_overwrites_a_value(seeded):
    _alembic(seeded, "upgrade", PLAN)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET fermentation_started_at = "
                "'2026-12-07 17:45:00+00' WHERE id = 1"
            )
        )
        # Back to the previous version marker without dropping anything, then up.
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )
    _alembic(seeded, "upgrade", PLAN)
    assert _started(seeded)[1] == datetime(2026, 12, 7, 17, 45, tzinfo=timezone.utc)
