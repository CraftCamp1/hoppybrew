"""What ``0097_beverage_type`` does to a PostgreSQL schema and its rows.

One column on ``recipes`` and one on ``batches`` -- ``beverage_type``, NOT
NULL, default ``beer`` -- and a CHECK on each. Worth proving on a real server:
every existing recipe and batch becomes a beer; no other column of either
table changes through upgrade, downgrade and upgrade again; the CHECKs hold
the value to ``Database.enums.BEVERAGE_TYPES`` and the default covers an
insert that does not name the column; a second run is harmless; the downgrade
removes exactly what the upgrade added.

The parent revision is read from the migration itself, so re-pointing its
``down_revision`` (another revision merged first) needs no change here.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from Database.enums import BEVERAGE_TYPES, DEFAULT_BEVERAGE_TYPE

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0097 tests",
)

BACKEND = Path(__file__).resolve().parents[2]
REVISION = "0097_beverage_type"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0097", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Whatever the revision sits on: ``0096`` as written, another revision if one
#: was merged first.
PREVIOUS = _migration().down_revision

TABLES = ("recipes", "batches")
CHECKS = {
    "recipes": "ck_recipes_beverage_type",
    "batches": "ck_batches_beverage_type",
}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0097_%s" % uuid.uuid4().hex[:10]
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
    from alembic import command
    from alembic.config import Config

    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _column(engine, table):
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT data_type, character_maximum_length, is_nullable, "
                "column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :t "
                "AND column_name = 'beverage_type'"
            ),
            {"t": table},
        ).one_or_none()
    return tuple(row) if row else None


def _check(engine, table):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname = :t AND c.conname = :n AND c.contype = 'c'"
            ),
            {"t": table, "n": CHECKS[table]},
        ).scalar()


def _checksum(engine, table):
    """Every column ``table`` had before ``0097``, every row, in id order."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(r) - 'beverage_type')::text), "
                "'' ORDER BY id)), count(*) FROM %s r" % table
            )
        ).one()


def _types(engine, table):
    with engine.connect() as conn:
        return [
            row[0]
            for row in conn.execute(
                text("SELECT beverage_type FROM %s ORDER BY id" % table)
            )
        ]


@pytest.fixture
def seeded(pg_engine):
    """The parent revision with recipes and batches of every kind it holds."""
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, batch_size, type, og, ibu) "
                "VALUES ('Pale', false, 23, 'All Grain', 1.050, 35) RETURNING id"
            )
        ).scalar()
        snapshot = conn.execute(
            text(
                "INSERT INTO recipes (name, is_batch, origin_recipe_id, batch_size) "
                "VALUES ('Pale', true, :o, 23) RETURNING id"
            ),
            {"o": recipe},
        ).scalar()
        conn.execute(
            text("INSERT INTO recipes (name) VALUES ('Bare, nothing but a name')")
        )
        conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                "batch_size, status, brewer, brew_date, measured_og) VALUES "
                "(:r, 'Finished', 1, 23, 'complete', 'Brewer', '2026-06-01', 1.050), "
                "(:r, 'Old', 2, 23, 'archived', 'Brewer', '2021-12-27', NULL), "
                "(:r, 'In the fermenter', 3, 50, 'fermenting', 'Brewer', "
                "'2026-12-06', 1.060)"
            ),
            {"r": snapshot},
        )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    """In the chain, directly on the revision its ``down_revision`` names.

    Not a "this is the head" tripwire: two revisions may be written against
    the same parent, and whichever is merged second moves on top of the
    other. ``test_migration_chain`` is what refuses two heads.
    """
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_the_values_fit_the_column():
    length = _migration().BEVERAGE_TYPE_LENGTH
    assert all(len(value) <= length for value in BEVERAGE_TYPES)
    assert DEFAULT_BEVERAGE_TYPE in BEVERAGE_TYPES


@needs_postgres
def test_upgrade_makes_every_existing_row_a_beer_and_touches_nothing_else(seeded):
    before = {table: _checksum(seeded, table) for table in TABLES}
    assert before["recipes"][1] == 3 and before["batches"][1] == 3

    _alembic(seeded, "upgrade", REVISION)

    for table in TABLES:
        assert _column(seeded, table) == (
            "character varying", 16, "NO", "'beer'::character varying",
        )
        assert _types(seeded, table) == ["beer"] * 3
        assert _checksum(seeded, table) == before[table]


@needs_postgres
def test_the_checks_hold_the_value_to_the_known_types(seeded):
    _alembic(seeded, "upgrade", REVISION)

    for table in TABLES:
        definition = _check(seeded, table)
        assert definition is not None
        for value in BEVERAGE_TYPES:
            assert "'%s'" % value in definition

    for value in BEVERAGE_TYPES:
        with seeded.begin() as conn:
            conn.execute(
                text("UPDATE recipes SET beverage_type = :v WHERE name = 'Pale'"),
                {"v": value},
            )
    for table, statement in (
        ("recipes", "UPDATE recipes SET beverage_type = 'sake'"),
        ("batches", "UPDATE batches SET beverage_type = 'sake'"),
        ("recipes", "UPDATE recipes SET beverage_type = NULL"),
        ("batches", "UPDATE batches SET beverage_type = NULL"),
    ):
        with pytest.raises(IntegrityError):
            with seeded.begin() as conn:
                conn.execute(text(statement))


@needs_postgres
def test_an_insert_that_does_not_name_the_column_makes_a_beer(seeded):
    """What an importer, a seed or hand-run SQL from before the column does."""
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        recipe = conn.execute(
            text("INSERT INTO recipes (name, is_batch) VALUES ('New', true) RETURNING id")
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                "batch_size, status, brewer, brew_date) VALUES "
                "(:r, 'New', 9, 20, 'planning', 'Brewer', '2026-12-21')"
            ),
            {"r": recipe},
        )
    assert _types(seeded, "recipes")[-1] == "beer"
    assert _types(seeded, "batches")[-1] == "beer"


@needs_postgres
def test_a_second_upgrade_is_harmless_and_the_downgrade_removes_what_was_added(seeded):
    before = {table: _checksum(seeded, table) for table in TABLES}
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE recipes SET beverage_type = 'cider' WHERE name = 'Bare, nothing but a name'")
        )

    _alembic(seeded, "downgrade", PREVIOUS)

    for table in TABLES:
        assert _column(seeded, table) is None
        assert _check(seeded, table) is None
        assert _checksum(seeded, table) == before[table]

    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "upgrade", REVISION)
    for table in TABLES:
        assert _column(seeded, table) is not None
        assert _check(seeded, table) is not None
        # The downgrade dropped the column, so the cider is a beer again:
        # nothing recorded it elsewhere.
        assert _types(seeded, table) == ["beer"] * 3
        assert _checksum(seeded, table) == before[table]


@needs_postgres
def test_the_chain_from_empty_ends_with_both_columns(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    for table in TABLES:
        assert _column(pg_engine, table) is not None
        assert _check(pg_engine, table) is not None
