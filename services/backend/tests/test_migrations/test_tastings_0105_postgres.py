"""What ``0105_tastings`` does to a PostgreSQL schema and its rows.

Proved on a real server: every batch with something in ``taste_*`` gets one
tasting that says the same, with no date; nothing about a batch changes; a
second run is harmless; and the downgrade leaves each batch its latest tasting.

The parent revision is read from the migration itself, so re-pointing its
``down_revision`` (another revision merged first) needs no change here.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models as models
from modules import tasting_service

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0105 tests",
)

REVISION = "0105_tastings"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_tastings", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision

#: name, notes, rating, flavours as stored -> the flavour keys of the tasting,
#: or None when there is nothing to copy.
ROWS = (
    ("Plain", None, None, None, None),
    ("Blank", "  \n", None, "[]", None),
    ("JSON null", None, None, "null", None),
    ("Odd", None, None, '{"soapy": 1}', None),
    ("Full", "A bit soapy.", 55, '["soapy", "biscuit"]', ["soapy", "biscuit"]),
    ("Note", "Fine.", None, None, []),
    ("Rated", None, 81, None, []),
    ("Half odd", None, None, '["from-the-future", 3, null, "", "soapy", "soapy"]',
     ["from-the-future", "soapy"]),
)


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_tastings_%s" % uuid.uuid4().hex[:10]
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


def _batches(engine):
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT md5(string_agg(to_jsonb(b)::text, '' ORDER BY id)), count(*) FROM batches b"
        )).one()


def _tastings(engine):
    """``{batch name: [(tasted_at, rating, notes, flavours, user_id)]}``."""
    found: dict = {}
    with engine.connect() as conn:
        for name, *rest in conn.execute(text(
            "SELECT b.batch_name, t.tasted_at, t.rating, t.notes, t.flavours, t.user_id "
            "FROM tastings t JOIN batches b ON b.id = t.batch_id ORDER BY t.id"
        )):
            found.setdefault(name, []).append(tuple(rest))
    return found


def _taste_columns(engine, name):
    with engine.connect() as conn:
        return tuple(conn.execute(text(
            "SELECT taste_notes, taste_rating, taste_flavours FROM batches WHERE batch_name = :n"
        ), {"n": name}).one())


def _add(engine, batch, tasted_at, rating, notes=None, flavours=None):
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO tastings (batch_id, tasted_at, rating, notes, flavours, created_at, updated_at) "
            "SELECT id, :at, :r, :t, CAST(:f AS json), now(), now() FROM batches WHERE batch_name = :n"
        ), {"n": batch, "at": tasted_at, "r": rating, "t": notes,
            "f": None if flavours is None else json.dumps(flavours)})


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        recipe = conn.execute(
            text("INSERT INTO recipes (name, is_batch) VALUES ('R', true) RETURNING id")
        ).scalar()
        for number, (name, notes, rating, flavours, _keys) in enumerate(ROWS, start=1):
            conn.execute(
                text(
                    "INSERT INTO batches (recipe_id, batch_name, batch_number, "
                    "batch_size, brewer, brew_date, status, taste_notes, taste_rating, taste_flavours) "
                    "VALUES (:r, :n, :i, 20, 'T', now(), 'complete', :t, :s, CAST(:f AS json))"
                ),
                {"r": recipe, "n": name, "i": number, "t": notes, "s": rating, "f": flavours},
            )
    return pg_engine


EXPECTED = {
    name: [(None, rating, notes, [{"key": k, "strength": None} for k in keys] or None, None)]
    for name, notes, rating, _stored, keys in ROWS if keys is not None
}


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_every_tasting_is_copied_without_a_date_and_no_batch_changes(seeded):
    before = _batches(seeded)
    _alembic(seeded, "upgrade", REVISION)
    assert _tastings(seeded) == EXPECTED
    assert _batches(seeded) == before


@needs_postgres
def test_an_empty_database_gets_an_empty_table(pg_engine):
    _alembic(pg_engine, "upgrade", REVISION)
    assert _tastings(pg_engine) == {}


@needs_postgres
def test_a_second_upgrade_adds_nothing(seeded):
    _alembic(seeded, "upgrade", REVISION)
    _add(seeded, "Plain", "2026-12-01", 40)
    once = _tastings(seeded)
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    assert _tastings(seeded) == once


@needs_postgres
def test_up_and_down_alone_changes_nothing(seeded):
    before = _batches(seeded)
    tables = set(inspect(seeded).get_table_names())
    _alembic(seeded, "upgrade", REVISION)
    _alembic(seeded, "downgrade", PREVIOUS)
    assert set(inspect(seeded).get_table_names()) == tables
    assert _batches(seeded) == before
    # And a second downgrade is harmless.
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": REVISION})
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _batches(seeded) == before


@needs_postgres
def test_the_downgrade_keeps_the_latest_tasting(seeded, caplog):
    """Even where the batch's own columns were left behind, as SQL can do."""
    _alembic(seeded, "upgrade", REVISION)
    _add(seeded, "Full", "2026-12-20", 90, "Lovely.", [{"key": "orange", "strength": 3}])
    _add(seeded, "Full", "2026-12-08", 70, "Better.")
    _add(seeded, "Plain", "2026-12-08", 33)
    with seeded.begin() as conn:
        conn.execute(text(
            "INSERT INTO tastings (notes, created_at, updated_at) VALUES ('no batch', now(), now())"
        ))
    with caplog.at_level(logging.WARNING):
        _alembic(seeded, "downgrade", PREVIOUS)
    assert _taste_columns(seeded, "Full") == ("Lovely.", 90, ["orange"])
    assert _taste_columns(seeded, "Plain") == (None, 33, None)
    assert _taste_columns(seeded, "Note") == ("Fine.", None, None)
    # The two older ones of "Full" and the one without a batch.
    assert "0105 downgrade: 3 tasting(s) are deleted" in caplog.text


@needs_postgres
def test_the_downgrade_keeps_what_only_the_batch_says(seeded):
    """A column edited in SQL after the upgrade is in no tasting: it stays."""
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text(
            "UPDATE batches SET taste_notes = 'Tasted again.' WHERE batch_name = 'Full'"
        ))
        conn.execute(text(
            "UPDATE batches SET taste_notes = NULL WHERE batch_name = 'Note'"
        ))
    before = _taste_columns(seeded, "Full")
    assert before[0] == "Tasted again."
    _alembic(seeded, "downgrade", PREVIOUS)
    assert _taste_columns(seeded, "Full") == before
    # Nothing left on the batch: the tasting is the only copy, and comes back.
    assert _taste_columns(seeded, "Note") == ("Fine.", None, None)


@needs_postgres
def test_what_the_database_itself_guards(seeded):
    _alembic(seeded, "upgrade", chain_head())
    for rating in (0, 101):
        with pytest.raises(IntegrityError):
            _add(seeded, "Plain", None, rating)
    with seeded.begin() as conn:
        user = conn.execute(text(
            "INSERT INTO \"user\" (username, email, hashed_password, role, is_active, is_verified) "
            "VALUES ('t', 't@example.com', 'x', 'brewer', true, true) RETURNING id"
        )).scalar()
        conn.execute(text("UPDATE tastings SET user_id = :u"), {"u": user})
        conn.execute(text('DELETE FROM "user" WHERE id = :u'), {"u": user})
        assert conn.execute(text("SELECT count(*), count(user_id) FROM tastings")).one() == (len(EXPECTED), 0)
        conn.execute(text("DELETE FROM batches WHERE batch_name = 'Full'"))
        assert conn.execute(text("SELECT count(*) FROM tastings")).scalar() == len(EXPECTED) - 1


@needs_postgres
def test_the_service_agrees_with_the_migration_about_the_latest(seeded):
    """On PostgreSQL, where NULLs would sort first, and with its row lock."""
    _alembic(seeded, "upgrade", chain_head())
    with Session(seeded) as db:
        batch = db.query(models.Batches).filter_by(batch_name="Full").one()
        tasting_service.add(db, batch, {"rating": 77}, None)
        assert [t.rating for t in tasting_service.list_for_batch(db, batch.id)] == [77, 55]
        assert (batch.taste_rating, batch.taste_notes, batch.taste_flavours) == (77, None, None)
        assert db.query(models.Batches.batch_name).filter(
            models.Batches.batch_name == "Full", models.Batches.taste_flavours.is_(None)
        ).count() == 1
        tasting_service.save_latest(db, batch, {"taste_rating": 78}, None)
        db.commit()
        assert [t.rating for t in tasting_service.list_for_batch(db, batch.id)] == [78, 55]
