"""What ``0076_batch_annotations`` does to a PostgreSQL schema.

``0076`` adds one table, ``batch_annotations``, and touches nothing else.
Worth proving on a real server: the constraints the API leans on hold there
(one system note per key per batch, a window that cannot end before it starts,
the kind and source enums), the foreign keys do what the model says (a batch
takes its notes with it, a device leaves them behind), a re-run is harmless,
and the downgrade returns the release-22 shape. It carried the chain's head
until ``0077_equipment_pot_cols`` (#451); the tripwire is in
``test_equipment_merge_postgres`` now.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T20 "
    "batch annotations migration tests",
)

ANNOTATIONS = "0076_batch_annotations"
CHAIN_HEAD = chain_head()
PREVIOUS_HEAD = "0075_reading_excluded"


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t20_%s" % uuid.uuid4().hex[:10]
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


def _has_table(engine):
    return inspect(engine).has_table("batch_annotations")


@pytest.fixture
def upgraded(pg_engine):
    """This release's schema with a batch and a device in it."""
    _alembic(pg_engine, "upgrade", ANNOTATIONS)
    with pg_engine.begin() as conn:
        conn.execute(text("INSERT INTO recipes (id, name) VALUES (1, 'T20')"))
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, batch_size, "
                "status, brewer, brew_date, recipe_id) VALUES (1, 'T20 batch', 1, "
                "20, 'fermenting', 'Tester', '2026-12-06 09:00:00', 1)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO devices (id, name, device_type, is_active, batch_id) "
                "VALUES (1, 'iSpindel 1', 'ispindel', true, 1)"
            )
        )
    return pg_engine


def _insert(conn, **values):
    row = {
        "batch_id": 1,
        "starts_at": "2026-12-07 18:45:00+00",
        "ends_at": None,
        "device_id": None,
        "kind": "observation",
        "title": "x",
        "source": "user",
        "system_key": None,
    }
    row.update(values)
    conn.execute(
        text(
            "INSERT INTO batch_annotations (batch_id, starts_at, ends_at, device_id, "
            "kind, title, source, system_key) VALUES (:batch_id, :starts_at, "
            ":ends_at, :device_id, :kind, :title, :source, :system_key)"
        ),
        row,
    )


def test_this_release_is_still_in_the_chain():
    """``0076`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == ANNOTATIONS`` while it was the head. The next
    release adds ``0077``-``0079`` (#451), and the tripwire now lives in
    ``test_equipment_merge_postgres``. What is still worth holding here is
    that ``0076`` comes directly after ``0075``, with nothing wedged in.
    """
    revisions = chain_revisions()
    assert ANNOTATIONS in revisions
    assert revisions.index(PREVIOUS_HEAD) + 1 == revisions.index(ANNOTATIONS)
    assert revisions.index(ANNOTATIONS) <= revisions.index(CHAIN_HEAD)


def test_upgrade_adds_the_table_and_the_downgrade_removes_it(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert not _has_table(pg_engine)

    _alembic(pg_engine, "upgrade", ANNOTATIONS)
    assert _has_table(pg_engine)
    columns = {c["name"]: c for c in inspect(pg_engine).get_columns("batch_annotations")}
    assert columns["starts_at"]["nullable"] is False
    assert columns["ends_at"]["nullable"] is True
    assert columns["dismissed"]["nullable"] is False

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert not _has_table(pg_engine)


def test_defaults_fill_the_bookkeeping_columns(upgraded):
    with upgraded.begin() as conn:
        _insert(conn)
        row = conn.execute(
            text("SELECT dismissed, created_at, updated_at FROM batch_annotations")
        ).one()
    assert row.dismissed is False
    assert row.created_at is not None and row.updated_at is not None


def test_one_system_note_per_key_per_batch(upgraded):
    with upgraded.begin() as conn:
        _insert(conn, source="system", kind="auto", system_key="pitch")
        # Any number of user notes without a key.
        _insert(conn)
        _insert(conn)
    with pytest.raises(IntegrityError):
        with upgraded.begin() as conn:
            _insert(conn, source="system", kind="auto", system_key="pitch")


@pytest.mark.parametrize(
    "values",
    [
        {"ends_at": "2026-12-07 18:00:00+00"},
        {"kind": "gossip"},
        {"source": "robot"},
    ],
)
def test_the_check_constraints_hold(upgraded, values):
    with pytest.raises(IntegrityError):
        with upgraded.begin() as conn:
            _insert(conn, **values)


def test_a_batch_takes_its_notes_and_a_device_leaves_them(upgraded):
    with upgraded.begin() as conn:
        _insert(conn, device_id=1)
        conn.execute(text("DELETE FROM devices WHERE id = 1"))
        assert conn.execute(text("SELECT device_id FROM batch_annotations")).scalar() is None
        conn.execute(text("DELETE FROM batches WHERE id = 1"))
        assert conn.execute(text("SELECT count(*) FROM batch_annotations")).scalar() == 0


def test_upgrade_twice_is_harmless(upgraded):
    with upgraded.begin() as conn:
        _insert(conn, title="kept")
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD})
    _alembic(upgraded, "upgrade", ANNOTATIONS)
    with upgraded.connect() as conn:
        titles = conn.execute(text("SELECT title FROM batch_annotations")).scalars().all()
    assert titles == ["kept"]
