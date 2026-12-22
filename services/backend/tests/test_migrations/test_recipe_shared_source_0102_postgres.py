"""What ``0102_recipe_shared_source`` does to a PostgreSQL schema and its rows.

One new nullable JSON column, ``recipes.shared_source``: the credit of a recipe
copied from the Shared Recipes page. Proved on a real server: the column is
what the model says, no recipe that was there changes and none gets a credit
nobody gave it, a second run is harmless, and the downgrade takes the column
away and nothing else.

The parent revision is read from the migration itself, so re-pointing its
``down_revision`` (another revision merged first) needs no change here.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import Database.Models as models

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0102 tests",
)

REVISION = "0102_recipe_shared_source"
CREDIT = {"name": "Shared Ale", "author": "Somebody", "licence": "CC-BY-4.0"}


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0102", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0102_%s" % uuid.uuid4().hex[:10]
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


def _columns(engine):
    with engine.connect() as conn:
        return {
            row[0]: (row[1], row[2], row[3])
            for row in conn.execute(text(
                "SELECT column_name, data_type, is_nullable, column_default "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'recipes'"
            ))
        }


def _recipes(engine):
    """Every recipe as it is without the new column."""
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT md5(string_agg(((to_jsonb(r) - 'shared_source')::text), '' "
            "ORDER BY id)), count(*) FROM recipes r"
        )).one()


def _credit(engine, name):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT shared_source FROM recipes WHERE name = :n"), {"n": name}
        ).scalar()


def _give_credit(engine):
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE recipes SET shared_source = CAST(:c AS json) WHERE name = 'Copied'"),
            {"c": json.dumps(CREDIT)},
        )


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        for name, brewer in (("Mine", None), ("Copied", "Somebody")):
            conn.execute(
                text("INSERT INTO recipes (name, brewer, is_batch) VALUES (:n, :b, false)"),
                {"n": name, "b": brewer},
            )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_upgrade_adds_one_empty_column(seeded):
    columns, before = _columns(seeded), _recipes(seeded)
    _alembic(seeded, "upgrade", REVISION)
    after = _columns(seeded)
    assert {k: v for k, v in after.items() if k not in columns} == {
        "shared_source": ("json", "YES", None)
    }
    assert {k: v for k, v in after.items() if k in columns} == columns
    assert _recipes(seeded) == before
    assert _credit(seeded, "Mine") is None and _credit(seeded, "Copied") is None


@needs_postgres
def test_a_second_upgrade_keeps_the_credit(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _give_credit(seeded)
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _credit(seeded, "Copied") == CREDIT


@needs_postgres
def test_the_downgrade_removes_the_column_and_nothing_else(seeded):
    columns, before = _columns(seeded), _recipes(seeded)
    _alembic(seeded, "upgrade", REVISION)
    _give_credit(seeded)
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _columns(seeded) == columns
    # The author is still named where every recipe names one.
    assert _recipes(seeded) == before
    _alembic(seeded, "upgrade", REVISION)
    assert _credit(seeded, "Copied") is None


@needs_postgres
def test_a_second_downgrade_is_harmless(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})
    _alembic(seeded, "downgrade", PREVIOUS)
    assert "shared_source" not in _columns(seeded)


@needs_postgres
def test_the_model_writes_null_and_reads_back_what_it_wrote(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    with Session(pg_engine) as db:
        db.add_all([
            models.Recipes(name="Mine", shared_source=None),
            models.Recipes(name="Copied", shared_source=CREDIT),
        ])
        db.commit()
        assert db.query(models.Recipes.name).filter(
            models.Recipes.shared_source.is_(None)
        ).all() == [("Mine",)]
        assert db.query(models.Recipes).filter_by(name="Copied").one().shared_source == CREDIT
