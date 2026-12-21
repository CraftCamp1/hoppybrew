"""What ``0098_packaged_co2_volumes`` does on PostgreSQL (release 2.4.0).

One nullable ``Float`` on ``batches``: the brewer's own figure for the CO2 in
the beer at packaging, where the conditioning page's carbonation estimate
starts. Worth proving on a real server: the column arrives nullable, with no
default and no backfill, so every existing batch reads NULL ("use the
estimate"); nothing else about a batch changes; the downgrade takes exactly
that column away again, and a second upgrade brings it back empty.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0098 tests",
)

REVISION = "0098_packaged_co2_volumes"
PREVIOUS = "0097_beverage_type"
COLUMN = "packaged_co2_volumes"


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0098_%s" % uuid.uuid4().hex[:10]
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


def _columns(engine):
    return {c["name"]: c for c in inspect(engine).get_columns("batches")}


def _checksum(engine):
    """Every batch as it was before the revision: all columns but the new one."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(b) - :c)::text), '' ORDER BY id)), "
                "count(*) FROM batches b"
            ),
            {"c": COLUMN},
        ).one()


@pytest.fixture
def seeded(pg_engine):
    """The revision before, with a kegged, a bottled and a fermenting batch."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size) "
                "VALUES ('Pale', true, 23) RETURNING id"
            )
        ).scalar()
        rows = [
            # name, status, packaged into, target volumes
            ("Kegged", "conditioning", "keg", 2.5),
            ("Bottled", "conditioning", "bottles", 2.3),
            ("In the fermenter", "fermenting", None, None),
        ]
        for number, (name, status, package, target) in enumerate(rows, 1):
            conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, status, brewer, brew_date, package_type, "
                    "target_co2_volumes) VALUES (:r, :n, :num, 23, :s, "
                    "'Brewer', '2026-10-01', :p, :t)"
                ),
                {"r": recipe, "n": name, "num": number, "s": status,
                 "p": package, "t": target},
            )
    return pg_engine


def test_this_revision_is_in_the_chain():
    """In the chain, directly on the revision its ``down_revision`` names.

    Not a "this is the head" tripwire: ``test_migration_chain`` is what
    refuses two heads.
    """
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_upgrade_adds_one_nullable_column_and_touches_no_batch(seeded):
    before_columns = set(_columns(seeded))
    before = _checksum(seeded)
    assert COLUMN not in before_columns

    _alembic(seeded, "upgrade", REVISION)

    columns = _columns(seeded)
    assert set(columns) - before_columns == {COLUMN}
    column = columns[COLUMN]
    assert column["nullable"] is True
    assert column["default"] is None
    assert str(column["type"]).upper() in ("DOUBLE PRECISION", "FLOAT")
    # No backfill: NULL on every batch means "use the estimate".
    with seeded.connect() as conn:
        values = conn.execute(
            text("SELECT packaged_co2_volumes FROM batches ORDER BY id")
        ).scalars().all()
    assert values == [None, None, None]
    assert _checksum(seeded) == before


def test_the_column_takes_a_figure_and_gives_it_back(seeded):
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET packaged_co2_volumes = 1.35 "
                "WHERE batch_name = 'Kegged'"
            )
        )
    with seeded.connect() as conn:
        stored = conn.execute(
            text(
                "SELECT packaged_co2_volumes FROM batches "
                "WHERE batch_name = 'Kegged'"
            )
        ).scalar()
    assert stored == pytest.approx(1.35)


def test_downgrade_drops_only_that_column_and_a_second_upgrade_restores_it(seeded):
    before_columns = set(_columns(seeded))
    before = _checksum(seeded)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE batches SET packaged_co2_volumes = 1.35"))

    _alembic(seeded, "downgrade", PREVIOUS)
    assert set(_columns(seeded)) == before_columns
    assert _checksum(seeded) == before
    with seeded.connect() as conn:
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            == PREVIOUS
        )

    _alembic(seeded, "upgrade", REVISION)
    assert COLUMN in _columns(seeded)
    assert _checksum(seeded) == before
    with seeded.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM batches WHERE packaged_co2_volumes IS NOT NULL")
        ).scalar() == 0


def test_re_running_the_upgrade_keeps_the_column_and_its_figures(seeded):
    """The guard: a hand-stamped or half-applied database gets no second ADD."""
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET packaged_co2_volumes = 1.35 "
                "WHERE batch_name = 'Kegged'"
            )
        )
    before = _columns(seeded)

    # Back to the previous revision on paper only, then up again: the column
    # is still there, so the upgrade has nothing to add.
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)

    assert set(_columns(seeded)) == set(before)
    with seeded.connect() as conn:
        values = conn.execute(
            text("SELECT packaged_co2_volumes FROM batches ORDER BY id")
        ).scalars().all()
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert values == [pytest.approx(1.35), None, None]
    assert version == REVISION
