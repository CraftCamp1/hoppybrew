"""What ``0088_drop_inv_txn_created_by`` does to a PostgreSQL schema (#446).

``0088`` drops one column nothing ever wrote,
``inventory_transactions.created_by``, and changes nothing else. Worth
proving on a real server:

- the column goes, and the rows of the table are otherwise untouched;
- the downgrade puts it back as the nullable VARCHAR it was, empty;
- running either direction twice is harmless;
- a value written by hand does not stop the upgrade, and its count is logged;
- ``stock_transactions.created_by``, the one that is written, stays.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #446 "
    "inventory_transactions.created_by migration tests",
)

DROP = "0088_drop_inv_txn_created_by"
PREVIOUS_HEAD = "0087_video_library"
CHAIN_HEAD = chain_head()

# What 0040_baseline created and 0087 still has.
AS_IT_WAS = ("character varying", "YES", None)

# Every column of the table but the one that goes, for comparing rows.
KEPT = (
    "id, inventory_item_id, inventory_item_type, transaction_type, "
    "quantity_change, quantity_before, quantity_after, unit, reference_type, "
    "reference_id, notes, created_at"
)


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_invtxn_%s" % uuid.uuid4().hex[:10]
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


def _version(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _set_version(engine, revision):
    with engine.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": revision})


def _column(engine, table, column):
    """``(data_type, is_nullable, column_default)`` or ``None`` if absent."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT data_type, is_nullable, column_default "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()
    return tuple(row) if row else None


def _rows(engine):
    with engine.connect() as conn:
        return [
            tuple(row)
            for row in conn.execute(
                text("SELECT %s FROM inventory_transactions ORDER BY id" % KEPT)
            )
        ]


@pytest.fixture
def seeded(pg_engine):
    """A database at ``0087`` with two consumption rows, as
    ``consume_ingredients`` writes them: ``created_by`` NULL."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        for item_id, change in ((3, -0.5), (4, -5.0)):
            conn.execute(
                text(
                    "INSERT INTO inventory_transactions (inventory_item_id, "
                    "inventory_item_type, transaction_type, quantity_change, "
                    "quantity_before, quantity_after, unit, reference_type, "
                    "reference_id, notes, created_at) VALUES (:i, 'hop', "
                    "'consumption', :c, 10, 10 + :c, 'kg', 'batch', 1, "
                    "'Consumed for batch Tracked', '2026-12-01 10:00:00+00')"
                ),
                {"i": item_id, "c": change},
            )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0088`` follows ``0087`` directly, with nothing wedged in.

    This was the head tripwire until ``0089_column_types`` (#604, #558, #602,
    #607) went on top; the tripwire now lives in
    ``test_column_types_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, DROP]
    assert revisions.index(DROP) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the column
# --------------------------------------------------------------------------


def test_upgrade_drops_the_column_and_the_downgrade_puts_it_back(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "inventory_transactions", "created_by") == AS_IT_WAS

    _alembic(pg_engine, "upgrade", DROP)
    assert _column(pg_engine, "inventory_transactions", "created_by") is None
    assert _version(pg_engine) == DROP

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _column(pg_engine, "inventory_transactions", "created_by") == AS_IT_WAS
    assert _version(pg_engine) == PREVIOUS_HEAD

    _alembic(pg_engine, "upgrade", DROP)
    assert _column(pg_engine, "inventory_transactions", "created_by") is None


def test_the_ledger_created_by_stays(pg_engine):
    _alembic(pg_engine, "upgrade", DROP)
    assert _column(pg_engine, "stock_transactions", "created_by") == (
        "character varying",
        "YES",
        None,
    )


def test_the_rows_are_kept_and_otherwise_unchanged(seeded):
    before = _rows(seeded)
    assert len(before) == 2

    _alembic(seeded, "upgrade", DROP)
    assert _rows(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _rows(seeded) == before


def test_the_restored_column_is_empty(seeded):
    _alembic(seeded, "upgrade", DROP)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    with seeded.connect() as conn:
        held = conn.execute(
            text("SELECT count(*) FROM inventory_transactions WHERE created_by IS NOT NULL")
        ).scalar()
    assert held == 0


def test_a_value_written_by_hand_does_not_stop_the_upgrade(seeded, caplog):
    """No version of the app wrote one; hand-written SQL could have.

    The column still goes -- nothing can read it -- and the count is logged.
    """
    with seeded.begin() as conn:
        conn.execute(
            text("UPDATE inventory_transactions SET created_by = 'alice' WHERE inventory_item_id = 3")
        )

    with caplog.at_level("WARNING", logger="alembic.runtime.migration"):
        _alembic(seeded, "upgrade", DROP)

    assert _column(seeded, "inventory_transactions", "created_by") is None
    assert "inventory_transactions.created_by held 1 value(s)" in caplog.text


# --------------------------------------------------------------------------
# re-running
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", DROP)
    before = _rows(seeded)
    _set_version(seeded, PREVIOUS_HEAD)

    _alembic(seeded, "upgrade", DROP)

    assert _column(seeded, "inventory_transactions", "created_by") is None
    assert _rows(seeded) == before
    assert _version(seeded) == DROP


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", DROP)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    _set_version(seeded, DROP)

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _column(seeded, "inventory_transactions", "created_by") == AS_IT_WAS
    assert _version(seeded) == PREVIOUS_HEAD
