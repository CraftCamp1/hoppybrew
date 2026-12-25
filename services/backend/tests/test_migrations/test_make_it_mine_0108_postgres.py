"""What ``0108_make_it_mine`` does to a PostgreSQL schema and its rows.

Two new nullable columns: ``recipes.made_from_recipe_id`` and
``scraping_suppliers.delivery``. Proved on a real server: no row that was there
changes, a second run is harmless, deleting an original leaves its version
without the link, and the downgrade takes both columns away and nothing else.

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
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0108 tests",
)

REVISION = "0108_make_it_mine"
NEW = {"recipes": "made_from_recipe_id", "scraping_suppliers": "delivery"}


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0108", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0108_%s" % uuid.uuid4().hex[:10]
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


def _shape(engine):
    insp = inspect(engine)
    return {
        table: (
            {c["name"]: (str(c["type"]), c["nullable"]) for c in insp.get_columns(table)},
            sorted(i["name"] for i in insp.get_indexes(table)),
            sorted(f["name"] for f in insp.get_foreign_keys(table)),
        )
        for table in NEW
    }


def _rows(engine):
    """Every row as it is without the new column."""
    with engine.connect() as conn:
        return [
            conn.execute(text(
                "SELECT md5(string_agg(((to_jsonb(t) - '%s')::text), '' ORDER BY id)), "
                'count(*) FROM "%s" t' % (column, table)
            )).one()
            for table, column in NEW.items()
        ]


def _run(engine, sql):
    with engine.begin() as conn:
        return conn.execute(text(sql))


def _value(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "INSERT INTO recipes (name, is_batch) VALUES ('Theirs', false), ('Mine', false)")
    _run(
        pg_engine,
        "INSERT INTO scraping_suppliers (name, website_url, country_code, currency, is_active) "
        "VALUES ('A Shop', 'https://shop.example', 'SK', 'EUR', true)",
    )
    return pg_engine


def _link(engine):
    _run(
        engine,
        "UPDATE recipes SET made_from_recipe_id = (SELECT id FROM recipes WHERE name = 'Theirs') "
        "WHERE name = 'Mine'",
    )


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_upgrade_adds_two_empty_columns(seeded):
    shape, rows = _shape(seeded), _rows(seeded)
    _alembic(seeded, "upgrade", REVISION)
    after = _shape(seeded)
    for table, column in NEW.items():
        added = {k: v for k, v in after[table][0].items() if k not in shape[table][0]}
        assert list(added) == [column] and added[column][1] is True
        assert _value(seeded, 'SELECT count("%s") FROM "%s"' % (column, table)) == 0
    assert _rows(seeded) == rows


@needs_postgres
def test_deleting_the_original_leaves_the_version(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _link(seeded)
    _run(seeded, "DELETE FROM recipes WHERE name = 'Theirs'")
    assert _value(seeded, "SELECT count(*) FROM recipes WHERE name = 'Mine'") == 1
    assert _value(seeded, "SELECT made_from_recipe_id FROM recipes WHERE name = 'Mine'") is None


@needs_postgres
def test_a_second_upgrade_keeps_the_link(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _link(seeded)
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _value(seeded, "SELECT made_from_recipe_id FROM recipes WHERE name = 'Mine'")


@needs_postgres
def test_the_downgrade_removes_both_columns_and_nothing_else(seeded):
    shape, rows = _shape(seeded), _rows(seeded)
    _alembic(seeded, "upgrade", REVISION)
    _link(seeded)
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _shape(seeded) == shape
    assert _rows(seeded) == rows
    # And once more, for a downgrade that was interrupted.
    _run(seeded, "UPDATE alembic_version SET version_num = '%s'" % REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _shape(seeded) == shape
