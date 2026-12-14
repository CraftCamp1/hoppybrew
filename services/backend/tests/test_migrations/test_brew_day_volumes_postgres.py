"""What ``0082_brew_day_volumes`` does to a PostgreSQL schema and its rows (#457).

``0082`` adds four nullable ``double precision`` volume columns to
``batches`` and backfills nothing. It runs on deploy against real batches --
one of them fermenting -- so what is worth proving on a real server:

- the four columns arrive nullable, untyped by a default, and NULL on every
  existing row (no invented 0 L);
- nothing else in ``batches`` changes, through upgrade, downgrade and a second
  upgrade;
- a second run, and a run over a half-applied database, are harmless;
- the downgrade removes exactly the four, and says so when they held values.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #457 "
    "brew-day volume migration tests",
)

VOLUMES = "0082_brew_day_volumes"
PREVIOUS_HEAD = "0081_recipe_audit_cols"
CHAIN_HEAD = chain_head()

COLUMNS = (
    "water_in_volume_l",
    "pre_boil_volume_l",
    "post_boil_volume_l",
    "fermenter_volume_l",
)
DOUBLE_NULLABLE = ("double precision", "YES", None)


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_volumes_%s" % uuid.uuid4().hex[:10]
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


def _column(engine, column):
    """``(data_type, is_nullable, column_default)`` or ``None`` if absent."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT data_type, is_nullable, column_default "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = 'batches' AND column_name = :c"
            ),
            {"c": column},
        ).one_or_none()
    return tuple(row) if row else None


def _batches_checksum(engine):
    """Every column ``batches`` had before ``0082``, every row, in id order."""
    strip = "".join(" - '%s'" % column for column in COLUMNS)
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(b)%s)::text), '' ORDER BY id)), "
                "count(*) FROM batches b" % strip
            )
        ).one()


def _volumes(engine):
    with engine.connect() as conn:
        return [
            tuple(row)
            for row in conn.execute(
                text("SELECT %s FROM batches ORDER BY id" % ", ".join(COLUMNS))
            )
        ]


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, with a packaged and a fermenting batch."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Pale', true, 23) RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, packaged_volume_l, measured_og, "
                "brewfather_data) VALUES "
                "(:r, 'Packaged', 1, 23, 'complete', 'Brewer', '2026-06-01', 21.5, "
                "1.050, '{\"measured\": {\"measuredBoilSize\": 29.5}}'), "
                "(:r, 'Fermenting', 2, 50, 'fermenting', 'Brewer', '2026-12-06', "
                "NULL, 1.060, NULL)"
            ),
            {"r": recipe},
        )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0082`` follows ``0081`` directly, with nothing wedged in.

    This was the head tripwire until ``0083_timestamps_utc`` (#318) went on
    top; the tripwire now lives in ``test_timestamps_utc_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, VOLUMES]
    assert revisions.index(VOLUMES) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the columns
# --------------------------------------------------------------------------


def test_upgrade_adds_four_nullable_volumes_and_the_downgrade_removes_them(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    for column in COLUMNS:
        assert _column(pg_engine, column) is None

    _alembic(pg_engine, "upgrade", VOLUMES)
    for column in COLUMNS:
        assert _column(pg_engine, column) == DOUBLE_NULLABLE
    assert _version(pg_engine) == VOLUMES

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    for column in COLUMNS:
        assert _column(pg_engine, column) is None
    # The neighbour it is subtracted from is not touched.
    assert _column(pg_engine, "packaged_volume_l") == DOUBLE_NULLABLE
    assert _version(pg_engine) == PREVIOUS_HEAD


# --------------------------------------------------------------------------
# the rows that were already there
# --------------------------------------------------------------------------


def test_existing_batches_get_null_not_zero_and_nothing_is_backfilled(seeded):
    """Not even the Brewfather ``measuredBoilSize`` the first batch carries."""
    _alembic(seeded, "upgrade", VOLUMES)

    assert _volumes(seeded) == [(None, None, None, None)] * 2


def test_nothing_else_in_batches_changes(seeded):
    before = _batches_checksum(seeded)
    assert before[1] == 2

    _alembic(seeded, "upgrade", VOLUMES)
    assert _batches_checksum(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _batches_checksum(seeded) == before

    _alembic(seeded, "upgrade", VOLUMES)
    assert _batches_checksum(seeded) == before


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless_and_keeps_what_was_entered(seeded):
    _alembic(seeded, "upgrade", VOLUMES)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET pre_boil_volume_l = 57.5 WHERE batch_number = 2")
        )
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )

    _alembic(seeded, "upgrade", VOLUMES)

    assert _volumes(seeded)[1] == (None, 57.5, None, None)
    assert _version(seeded) == VOLUMES


def test_a_half_applied_database_is_finished(seeded):
    """Two columns added by hand, as after an interrupted manual attempt."""
    with seeded.begin() as conn:
        conn.execute(text("ALTER TABLE batches ADD COLUMN water_in_volume_l double precision"))
        conn.execute(text("ALTER TABLE batches ADD COLUMN post_boil_volume_l double precision"))

    _alembic(seeded, "upgrade", VOLUMES)

    for column in COLUMNS:
        assert _column(seeded, column) == DOUBLE_NULLABLE


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", VOLUMES)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": VOLUMES})

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    for column in COLUMNS:
        assert _column(seeded, column) is None


def test_a_downgrade_that_discards_entered_volumes_says_so(seeded, caplog):
    _alembic(seeded, "upgrade", VOLUMES)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE batches SET fermenter_volume_l = 48 WHERE batch_number = 2")
        )

    with caplog.at_level("WARNING", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert "1 batch(es) had brew-day volumes recorded" in caplog.text
