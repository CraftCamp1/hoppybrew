"""What ``0103_batch_taste_flavours`` does to a PostgreSQL schema and its rows.

One new nullable JSON column, ``batches.taste_flavours``. Proved on a real
server: the column is what the model says, no batch that was there changes, a
second run is harmless, and the downgrade takes the column away and nothing
else -- the tasting notes and the rating stay.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0103 tests",
)

REVISION = "0103_batch_taste_flavours"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_taste_flavours", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_flavours_%s" % uuid.uuid4().hex[:10]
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
                "WHERE table_schema = 'public' AND table_name = 'batches'"
            ))
        }


def _batches(engine):
    """Every batch as it is without the new column."""
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT md5(string_agg(((to_jsonb(b) - 'taste_flavours')::text), '' "
            "ORDER BY id)), count(*) FROM batches b"
        )).one()


def _pick(engine):
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE batches SET taste_flavours = CAST(:f AS json) "
                "WHERE batch_name = 'Tasted'"
            ),
            {"f": json.dumps(["soapy", "biscuit"])},
        )


def _picked(engine, name):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT taste_flavours FROM batches WHERE batch_name = :n"), {"n": name}
        ).scalar()


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text("INSERT INTO recipes (name, is_batch) VALUES ('R', true) RETURNING id")
        ).scalar()
        for number, (name, notes, rating) in enumerate(
            (("Plain", None, None), ("Tasted", "A bit soapy.", 55)), start=1
        ):
            conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, brewer, brew_date, status, taste_notes, taste_rating) "
                    "VALUES (:r, :n, :i, 20, 'T', now(), 'complete', :t, :s)"
                ),
                {"r": recipe, "n": name, "i": number, "t": notes, "s": rating},
            )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_upgrade_adds_one_empty_column(seeded):
    columns, before = _columns(seeded), _batches(seeded)
    _alembic(seeded, "upgrade", REVISION)
    after = _columns(seeded)
    assert {k: v for k, v in after.items() if k not in columns} == {
        "taste_flavours": ("json", "YES", None)
    }
    assert {k: v for k, v in after.items() if k in columns} == columns
    assert _batches(seeded) == before
    assert _picked(seeded, "Plain") is None and _picked(seeded, "Tasted") is None


@needs_postgres
def test_a_second_upgrade_keeps_the_flavours(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _pick(seeded)
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _picked(seeded, "Tasted") == ["soapy", "biscuit"]


@needs_postgres
def test_the_downgrade_removes_the_column_and_nothing_else(seeded):
    columns, before = _columns(seeded), _batches(seeded)
    _alembic(seeded, "upgrade", REVISION)
    _pick(seeded)
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _columns(seeded) == columns
    assert _batches(seeded) == before
    _alembic(seeded, "upgrade", REVISION)
    assert _picked(seeded, "Tasted") is None


@needs_postgres
def test_a_second_downgrade_is_harmless(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})
    _alembic(seeded, "downgrade", PREVIOUS)
    assert "taste_flavours" not in _columns(seeded)


@needs_postgres
def test_the_model_writes_null_and_reads_back_what_it_wrote(seeded):
    _alembic(seeded, "upgrade", chain_head())
    with Session(seeded) as db:
        db.query(models.Batches).filter_by(batch_name="Tasted").one().taste_flavours = [
            "soapy"
        ]
        db.query(models.Batches).filter_by(batch_name="Plain").one().taste_flavours = None
        db.commit()
        assert db.query(models.Batches.batch_name).filter(
            models.Batches.taste_flavours.is_(None)
        ).all() == [("Plain",)]
        assert db.query(models.Batches).filter_by(
            batch_name="Tasted"
        ).one().taste_flavours == ["soapy"]
