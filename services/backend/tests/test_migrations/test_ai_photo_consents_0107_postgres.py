"""What ``0107_ai_photo_consents`` does to a PostgreSQL schema.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

import Database.Models as models
from modules.ai_chat import photo_consent
from modules.ai_chat.providers import Connection

from .chain import chain_head, chain_revisions
from .test_ai_chat_0104_postgres import (  # noqa: F401 - pg_engine is a fixture
    BACKEND,
    _alembic,
    _schema,
    needs_postgres,
    pg_engine,
)

REVISION = "0107_ai_photo_consents"
TABLE = "ai_photo_consents"


def _migration():
    path = BACKEND / "migrations" / "versions" / f"{REVISION}.py"
    spec = importlib.util.spec_from_file_location("migration_0107", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_up_down_and_up_again(pg_engine):  # noqa: F811
    _alembic(pg_engine, "upgrade", PREVIOUS)
    before = _schema(pg_engine)
    _alembic(pg_engine, "upgrade", REVISION)
    after = _schema(pg_engine)
    assert before < after and {row[0] for row in after - before} == {TABLE}
    home = Connection("compatible", "http://192.0.2.20:11434/v1", "m")
    with Session(pg_engine) as db:
        assert not photo_consent.given(db, None, home)
        photo_consent.give(db, None, home)
    # Again, over a table that is there: what was agreed stays.
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    assert _schema(pg_engine) == after
    with Session(pg_engine) as db:
        assert photo_consent.given(db, None, home)
    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert _schema(pg_engine) == before
    # And a second downgrade is harmless.
    with pg_engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})
    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert _schema(pg_engine) == before


@needs_postgres
def test_the_table_is_what_the_model_says_and_goes_with_the_account(pg_engine):  # noqa: F811
    _alembic(pg_engine, "upgrade", chain_head())
    insp = inspect(pg_engine)
    table = models.AIPhotoConsent.__table__
    stored = {column["name"]: column for column in insp.get_columns(TABLE)}
    assert set(stored) == set(table.columns.keys())
    for column in table.columns:
        assert stored[column.name]["nullable"] == column.nullable, column
        length = getattr(column.type, "length", None)
        assert getattr(stored[column.name]["type"], "length", None) == length, column
    assert {i["name"] for i in insp.get_indexes(TABLE)} == {i.name for i in table.indexes}
    with Session(pg_engine) as db:
        user = models.Users(username="u", email="u@example.com")
        db.add(user)
        db.commit()
        photo_consent.give(db, user.id, Connection("openai", "https://api.openai.com/v1", "m", "k"))
        db.execute(text('DELETE FROM "user"'))
        db.commit()
        assert db.query(models.AIPhotoConsent).count() == 0
