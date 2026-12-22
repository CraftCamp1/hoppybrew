"""What ``0104_ai_chat`` does to a PostgreSQL schema, and what the schema does.

Five new tables. Proved on a real server: they are the only change and they are
empty, a second run is harmless, the downgrade takes them away and nothing
else, deleting an account or a chat takes along what hangs on it (SQLite, which
the rest of the suite runs on, does not enforce that), and the daily limit
holds for an install with and without sign-in.

The parent revision is read from the migration itself, so re-pointing its
``down_revision`` (another revision merged first) needs no change here.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models as models
from modules.ai_chat import chats

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0104 tests",
)

REVISION = "0104_ai_chat"
TABLES = {"ai_settings", "ai_chats", "ai_messages", "ai_proposals", "ai_usage"}


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0104", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0104_%s" % uuid.uuid4().hex[:10]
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


def _schema(engine):
    """Every column of every table, as text."""
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT table_name, column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns WHERE table_schema = 'public'"
        ))
        return {tuple(row) for row in rows}


def _tables(engine):
    return {row[0] for row in _schema(engine)}


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_up_down_and_up_again(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    before = _schema(pg_engine)
    _alembic(pg_engine, "upgrade", REVISION)
    after = _schema(pg_engine)
    assert before < after and {row[0] for row in after - before} == TABLES
    with pg_engine.begin() as conn:
        for table in TABLES:
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0
        conn.execute(text("INSERT INTO ai_chats (title) VALUES ('Kept')"))
    # Again, over tables that are there: nothing is lost.
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT title FROM ai_chats")).scalar() == "Kept"
    assert _schema(pg_engine) == after

    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert _schema(pg_engine) == before
    _alembic(pg_engine, "stamp", REVISION)
    _alembic(pg_engine, "downgrade", PREVIOUS)  # a second one is harmless
    _alembic(pg_engine, "upgrade", REVISION)
    assert _schema(pg_engine) == after


@needs_postgres
def test_what_goes_with_an_account_a_chat_and_a_recipe(pg_engine):
    _alembic(pg_engine, "upgrade", chain_head())
    with Session(pg_engine, autoflush=False) as db:
        people = [
            models.Users(username=n, email=f"{n}@example.com", hashed_password="x", role="brewer")
            for n in ("one", "two")
        ]
        recipe = models.Recipes(name="Ale")
        db.add_all([*people, recipe])
        db.commit()
        one, two, recipe_id = people[0].id, people[1].id, recipe.id
        for user_id in (one, one, two):
            asked = chats.ask(db, user_id, None, "Hi", None, 5)
            proposal = models.AIProposal(
                chat_id=asked.chat_id, kind="change", recipe_id=recipe_id, body={}, summary={"name": "Ale"})
            db.add(proposal)
            db.commit()
        first = chats.list_chats(db, one)[0].id
        chats.delete_chat(db, first, one)
        assert db.query(models.AIMessage).count() == 2 and db.query(models.AIProposal).count() == 2
        db.execute(text("DELETE FROM recipes"))
        db.commit()
        db.expire_all()
        assert [p.recipe_id for p in db.query(models.AIProposal)] == [None, None]
        db.execute(text('DELETE FROM "user" WHERE id = :i'), {"i": one})
        db.commit()
        for model in (models.AIChat, models.AIMessage, models.AIProposal, models.AIUsage):
            assert db.query(model).count() == 1, model
        assert chats.delete_all(db, two) == 1 and db.query(models.AIMessage).count() == 0


@needs_postgres
@pytest.mark.parametrize("signed_in", [True, False])
def test_the_daily_limit_holds_when_questions_come_together(pg_engine, signed_in):
    _alembic(pg_engine, "upgrade", chain_head())
    user_id = None
    with Session(pg_engine) as db:
        if signed_in:
            user = models.Users(username="u", email="u@example.com", hashed_password="x", role="viewer")
            db.add(user)
            db.commit()
            user_id = user.id

    def one(_number):
        with Session(pg_engine, autoflush=False) as db:
            try:
                chats.ask(db, user_id, None, "Hi", None, 5)
                return True
            except chats.DailyLimitReached:
                db.rollback()
                return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(one, range(16))) == 5
    with Session(pg_engine) as db:
        assert chats.used_today(db, user_id) == 5
        chats.give_back(db, user_id)
        assert chats.used_today(db, user_id) == 4
        db.add(models.AIUsage(user_id=user_id, day=chats.today()))
        with pytest.raises(IntegrityError):
            db.commit()
