"""What ``0075_reading_excluded`` does to a PostgreSQL schema, and to live's rows.

``0075`` adds ``fermentation_readings.excluded`` (boolean, NOT NULL, default
false). Worth proving on a real server: existing readings come out of the
upgrade as ``false`` (so every one stays charted), a new row that does not
mention the column gets ``false`` from the server default, and the downgrade
returns the release-21 shape.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T19 "
    "reading-excluded migration tests",
)

EXCLUDED = "0075_reading_excluded"
CHAIN_HEAD = chain_head()
PREVIOUS_HEAD = "0074_fermentation_plan"


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t19_%s" % uuid.uuid4().hex[:10]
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


def _column(engine):
    for col in inspect(engine).get_columns("fermentation_readings"):
        if col["name"] == "excluded":
            return col
    return None


@pytest.fixture
def seeded(pg_engine):
    """Release 21's schema with a batch and two readings, as on live."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T19')"))
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, recipe_id) VALUES (1, 'T19 batch', 1, "
                "20, 'fermenting', 'Tester', '2026-12-06 09:00:00', 1)"
            )
        )
        for minute in (0, 15):
            conn.execute(
                text(
                    "INSERT INTO fermentation_readings (batch_id, timestamp, gravity, "
                    "source, created_at) VALUES (1, :ts, 1.060, 'manual', now())"
                ),
                {"ts": "2026-12-07 18:%02d:00+00" % minute},
            )
    return pg_engine


def test_this_release_is_still_in_the_chain():
    """``0075`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == EXCLUDED`` while it was the head. The next
    release adds ``0076_batch_annotations``, and the tripwire now lives in
    ``test_t20_batch_annotations_postgres``. What is still worth holding here
    is that ``0075`` comes directly after ``0074``, with nothing wedged in.
    """
    revisions = chain_revisions()
    assert EXCLUDED in revisions
    assert revisions.index(PREVIOUS_HEAD) + 1 == revisions.index(EXCLUDED)
    assert revisions.index(EXCLUDED) <= revisions.index(CHAIN_HEAD)


def test_upgrade_adds_the_column_and_the_downgrade_removes_it(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _column(pg_engine) is None

    _alembic(pg_engine, "upgrade", EXCLUDED)
    col = _column(pg_engine)
    assert col is not None
    assert col["nullable"] is False

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _column(pg_engine) is None


def test_existing_and_new_readings_are_not_excluded(seeded):
    _alembic(seeded, "upgrade", EXCLUDED)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fermentation_readings (batch_id, timestamp, gravity, "
                "source, created_at) VALUES (1, '2026-12-07 18:30:00+00', 1.059, "
                "'manual', now())"
            )
        )
        values = conn.execute(
            text("SELECT excluded FROM fermentation_readings ORDER BY timestamp")
        ).scalars().all()
    assert values == [False, False, False]


def test_upgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", EXCLUDED)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE fermentation_readings SET excluded = true WHERE gravity = 1.060"))
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )
    _alembic(seeded, "upgrade", EXCLUDED)
    with seeded.connect() as conn:
        values = conn.execute(text("SELECT excluded FROM fermentation_readings")).scalars().all()
    # The flag the brewer set survives a re-run.
    assert values == [True, True]
