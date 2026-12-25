"""What ``0109_ai_batch_profiles`` does to a PostgreSQL schema and its rows.

``ai_proposals`` gains ``batch_id`` and the kind ``batch``. Proved on a real
server: a suggestion that was there stays as it is, a second run is harmless,
and the downgrade takes the new kind away and nothing else.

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
from sqlalchemy.exc import IntegrityError

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0109 tests",
)

REVISION = "0109_ai_batch_profiles"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0109", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0109_%s" % uuid.uuid4().hex[:10]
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
    return (
        {c["name"]: (str(c["type"]), c["nullable"]) for c in insp.get_columns("ai_proposals")},
        sorted(i["name"] for i in insp.get_indexes("ai_proposals")),
        sorted(f["name"] for f in insp.get_foreign_keys("ai_proposals")),
        sorted((c["name"], c["sqltext"]) for c in insp.get_check_constraints("ai_proposals")),
    )


def _run(engine, sql):
    with engine.begin() as conn:
        return conn.execute(text(sql))


def _value(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


def _propose(engine, kind, columns="", values=""):
    _run(engine, "INSERT INTO ai_proposals (chat_id, kind, body, summary%s) "
                 "SELECT id, '%s', '{}', '{}'%s FROM ai_chats" % (columns, kind, values))


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "INSERT INTO ai_chats (title) VALUES ('A chat')")
    _propose(pg_engine, "new")
    _run(pg_engine, "INSERT INTO recipes (name, is_batch) VALUES ('R', true)")
    _run(
        pg_engine,
        "INSERT INTO batches (recipe_id, batch_name, batch_number, batch_size, brewer, brew_date, status) "
        "SELECT id, 'B', 1, 20, 'x', now(), 'planning' FROM recipes",
    )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_a_batch_may_be_named_and_no_other_kind(seeded):
    with pytest.raises(IntegrityError):
        _propose(seeded, "batch")
    _alembic(seeded, "upgrade", REVISION)
    assert _value(seeded, "SELECT count(*) FROM ai_proposals WHERE kind = 'new' AND batch_id IS NULL") == 1
    _propose(seeded, "batch", ", batch_id", ", (SELECT id FROM batches)")
    with pytest.raises(IntegrityError):
        _propose(seeded, "other")
    # A deleted batch leaves the chat as it was.
    _run(seeded, "DELETE FROM batches")
    assert _value(seeded, "SELECT count(*) FROM ai_proposals WHERE kind = 'batch' AND batch_id IS NULL") == 1


@needs_postgres
def test_a_second_upgrade_changes_nothing(seeded):
    _alembic(seeded, "upgrade", REVISION)
    shape = _shape(seeded)
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _shape(seeded) == shape


@needs_postgres
def test_the_downgrade_takes_the_new_kind_and_nothing_else(seeded):
    shape = _shape(seeded)
    _alembic(seeded, "upgrade", REVISION)
    _propose(seeded, "batch", ", batch_id", ", (SELECT id FROM batches)")
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _shape(seeded) == shape
    assert _value(seeded, "SELECT string_agg(kind, ',') FROM ai_proposals") == "new"
    assert _value(seeded, "SELECT count(*) FROM batches") == 1
