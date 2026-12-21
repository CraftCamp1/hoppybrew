"""What ``0096_packaging_into_conditioning`` does on PostgreSQL (release 2.3.0).

Packaging is the step into conditioning, not a phase. The revision moves every
batch still in ``packaging`` to ``conditioning`` and gives one with no
conditioning start date its packaging date. Worth proving on a real server:
only those batches change; a recorded start date is kept; the history rows
stay as they were; the status CHECK still accepts ``packaging``; a database
with none, a second run and the downgrade change nothing.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0096 tests",
)

REVISION = "0096_packaging_into_conditioning"
PREVIOUS = "0095_starter_library"


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0096_%s" % uuid.uuid4().hex[:10]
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


def _batches(engine):
    with engine.connect() as conn:
        return {
            row.batch_name: (row.status, row.conditioning_start_date)
            for row in conn.execute(
                text(
                    "SELECT batch_name, status, conditioning_start_date "
                    "FROM batches ORDER BY id"
                )
            )
        }


def _checksum(engine, where):
    """Every column of the batches ``where`` matches, every row, in id order."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5(to_jsonb(b)::text), '' ORDER BY id)), "
                "count(*) FROM batches b WHERE %s" % where
            )
        ).one()


def _history(engine):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT batch_id, from_status, to_status, changed_at "
                "FROM batch_workflow_history ORDER BY id"
            )
        ).all()


@pytest.fixture
def seeded(pg_engine):
    """Release 2.2's head with a batch in every state the revision meets."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Pale', true, 23) RETURNING id"
            )
        ).scalar()
        rows = [
            # name, status, packaging date, conditioning start
            ("Packaged, no start", "packaging", "2026-11-02", None),
            ("Packaged, with start", "packaging", "2026-11-10", "2026-11-01"),
            ("Kegged by hand", "conditioning", None, "2026-12-21"),
            ("Finished", "complete", "2024-08-29", None),
            ("Old", "archived", "2021-12-27", None),
            ("In the fermenter", "fermenting", None, None),
        ]
        for number, (name, status, packaged, started) in enumerate(rows, 1):
            batch = conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, packaging_date, "
                    "conditioning_start_date) VALUES (:r, :n, :num, 23, :s, "
                    "'Brewer', '2026-10-01', :p, :c) RETURNING id"
                ),
                {"r": recipe, "n": name, "num": number, "s": status,
                 "p": packaged, "c": started},
            ).scalar()
            conn.execute(
                text(
                    "INSERT INTO batch_workflow_history (batch_id, from_status, "
                    "to_status, changed_at) VALUES (:b, 'conditioning', :s, "
                    "'2026-11-02 18:00:00')"
                ),
                {"b": batch, "s": status},
            )
    return pg_engine


def test_this_revision_is_still_in_the_chain():
    """This was the head tripwire until the next revision went on top."""
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_upgrade_moves_only_the_packaging_batches(seeded):
    untouched = "status <> 'packaging'"
    before = _checksum(seeded, untouched)
    history = _history(seeded)

    _alembic(seeded, "upgrade", REVISION)

    assert _batches(seeded) == {
        "Packaged, no start": ("conditioning", date(2026, 11, 2)),
        "Packaged, with start": ("conditioning", date(2026, 11, 1)),
        "Kegged by hand": ("conditioning", date(2026, 12, 21)),
        "Finished": ("complete", None),
        "Old": ("archived", None),
        "In the fermenter": ("fermenting", None),
    }
    # The four batches that were not in packaging are byte for byte the same.
    assert _checksum(seeded, "batch_name NOT LIKE 'Packaged,%'") == before
    # The history is the record of what happened, and stays.
    assert _history(seeded) == history


def test_the_status_check_still_accepts_packaging(seeded):
    """``packaging`` stays a valid value for old rows and imports."""
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET status = 'packaging' WHERE batch_name = 'Old'")
        )


def test_a_database_without_packaging_batches_is_not_touched(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM batches")).scalar() == 0
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            == REVISION
        )


def test_downgrade_and_a_second_upgrade_change_nothing(seeded):
    _alembic(seeded, "upgrade", REVISION)
    after = _checksum(seeded, "true")

    _alembic(seeded, "downgrade", PREVIOUS)
    assert _checksum(seeded, "true") == after

    _alembic(seeded, "upgrade", REVISION)
    assert _checksum(seeded, "true") == after
