"""What ``0094_brewday_volumes`` does to a PostgreSQL schema and its rows (#457).

Five nullable columns on ``batches`` -- two leftovers, a spill and its step,
the pre-boil gravity -- and nothing backfilled. Worth proving on a real
server: they arrive nullable with no default and NULL on every existing row;
nothing else in ``batches`` changes through upgrade, downgrade and upgrade
again; a second run is harmless; the downgrade removes exactly the five.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0094 tests",
)

REVISION = "0094_brewday_volumes"
PREVIOUS = "0093_product_taxonomy"

COLUMNS = {
    "kettle_left_volume_l": ("double precision", "YES", None),
    "fermenter_left_volume_l": ("double precision", "YES", None),
    "spilled_volume_l": ("double precision", "YES", None),
    "spilled_step": ("character varying", "YES", None),
    "pre_boil_gravity": ("double precision", "YES", None),
}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0094_%s" % uuid.uuid4().hex[:10]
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


def _column(engine, column):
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


def _checksum(engine):
    """Every column ``batches`` had before ``0094``, every row, in id order."""
    strip = "".join(" - '%s'" % column for column in COLUMNS)
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(b)%s)::text), '' ORDER BY id)), "
                "count(*) FROM batches b" % strip
            )
        ).one()


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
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
                "status, brewer, brew_date, pre_boil_volume_l, fermenter_volume_l, "
                "packaged_volume_l, measured_og) VALUES "
                "(:r, 'Packaged', 1, 23, 'complete', 'Brewer', '2026-06-01', 29.5, "
                "23, 21.5, 1.050), "
                "(:r, 'Fermenting', 2, 50, 'fermenting', 'Brewer', '2026-12-06', "
                "NULL, NULL, NULL, 1.060)"
            ),
            {"r": recipe},
        )
    return pg_engine


def test_this_revision_sits_right_after_the_previous_one():
    """``0094`` follows ``PREVIOUS`` directly and is still in the chain.

    This was the head tripwire until ``0095_starter_library`` went on top; the
    tripwire now lives in ``test_starter_library_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS)
    assert revisions[start:start + 2] == [PREVIOUS, REVISION]
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_upgrade_adds_five_nullable_columns_and_touches_nothing_else(seeded):
    before = _checksum(seeded)

    _alembic(seeded, "upgrade", REVISION)

    for column, shape in COLUMNS.items():
        assert _column(seeded, column) == shape
    with seeded.connect() as conn:
        held = conn.execute(
            text("SELECT %s FROM batches ORDER BY id" % ", ".join(COLUMNS))
        ).all()
    assert [tuple(row) for row in held] == [(None,) * len(COLUMNS)] * 2
    assert _checksum(seeded) == before


def test_a_second_upgrade_is_harmless_and_the_downgrade_removes_exactly_five(seeded):
    before = _checksum(seeded)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text(
            "UPDATE batches SET kettle_left_volume_l = 1.5, spilled_step = 'mash' "
            "WHERE batch_number = 1"
        ))

    _alembic(seeded, "downgrade", PREVIOUS)

    for column in COLUMNS:
        assert _column(seeded, column) is None
    assert _checksum(seeded) == before

    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "upgrade", REVISION)
    for column, shape in COLUMNS.items():
        assert _column(seeded, column) == shape
