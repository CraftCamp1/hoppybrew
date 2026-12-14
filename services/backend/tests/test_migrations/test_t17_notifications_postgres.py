"""What ``0073_notifications`` does to a PostgreSQL schema.

``0073`` adds two tables and touches nothing else: ``notification_settings``
(per-user ntfy settings, with the write-only access token in its own column)
and ``notification_log`` (whose unique ``dedupe_key`` is the send-once
guarantee). It carried the chain's head until ``0074_fermentation_plan``;
the "chain ends here" tripwire is now in
``test_t18_fermentation_plan_postgres``.

Needs a real server because SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), and because the two things
worth proving are PostgreSQL behaviour: the unique constraint rejecting a
second claim, and the foreign key to the reserved table name ``"user"``.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T17 "
    "notification migration tests",
)

# This release's revision, by name: the one place the chain's current end is
# pinned explicitly.
NOTIFICATIONS = "0073_notifications"
CHAIN_HEAD = chain_head()
# The previous release's head: the rollback target.
PREVIOUS_HEAD = "0072_recipe_batch_owner"
TABLES = ("notification_settings", "notification_log")


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t17_%s" % uuid.uuid4().hex[:10]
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
    """Run an Alembic command on ``engine`` (connection injected, as T15 does)."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2]
    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(backend / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def _tables(engine):
    return set(inspect(engine).get_table_names())


@pytest.fixture
def at_previous(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    return pg_engine


def test_this_release_is_still_in_the_chain():
    """``0073`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == NOTIFICATIONS`` while it was the head. The
    next release adds ``0074_fermentation_plan``, and the tripwire now lives in
    ``test_t18_fermentation_plan_postgres``. What is still worth holding here
    is that ``0073`` comes directly after ``0072``, with nothing wedged in.
    """
    revisions = chain_revisions()
    assert NOTIFICATIONS in revisions
    assert revisions.index(PREVIOUS_HEAD) + 1 == revisions.index(NOTIFICATIONS)
    assert revisions.index(NOTIFICATIONS) <= revisions.index(CHAIN_HEAD)


def test_upgrade_adds_both_tables_and_the_downgrade_removes_them(at_previous):
    before = _tables(at_previous)
    assert not set(TABLES) & before

    _alembic(at_previous, "upgrade", NOTIFICATIONS)
    assert _tables(at_previous) == before | set(TABLES)

    _alembic(at_previous, "downgrade", PREVIOUS_HEAD)
    assert _tables(at_previous) == before


def test_the_upgrade_is_a_no_op_when_run_twice(at_previous):
    _alembic(at_previous, "upgrade", NOTIFICATIONS)
    # Back to the previous version marker without dropping anything, then up.
    with at_previous.begin() as conn:
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )
    _alembic(at_previous, "upgrade", NOTIFICATIONS)
    assert set(TABLES) <= _tables(at_previous)


def test_dedupe_key_is_unique(at_previous):
    _alembic(at_previous, "upgrade", NOTIFICATIONS)
    insert = text(
        "INSERT INTO notification_log (dedupe_key, event) VALUES ('k1', 'mash_complete')"
    )
    with at_previous.begin() as conn:
        conn.execute(insert)
    with pytest.raises(IntegrityError):
        with at_previous.begin() as conn:
            conn.execute(insert)


def test_settings_follow_their_user(at_previous):
    """One row per user, and deleting the user deletes their settings."""
    _alembic(at_previous, "upgrade", NOTIFICATIONS)
    with at_previous.begin() as conn:
        conn.execute(
            text(
                'INSERT INTO "user" (id, username, email, hashed_password, '
                "is_active, is_verified, role) VALUES "
                "(1, 'alice', 'alice@example.com', 'x', true, false, 'brewer')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO notification_settings (user_id, enabled, access_token) "
                "VALUES (1, true, 'tk_x')"
            )
        )
    with pytest.raises(IntegrityError):
        with at_previous.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO notification_settings (user_id, enabled) "
                    "VALUES (1, false)"
                )
            )
    with at_previous.begin() as conn:
        conn.execute(text('DELETE FROM "user" WHERE id = 1'))
        remaining = conn.execute(
            text("SELECT count(*) FROM notification_settings")
        ).scalar()
    assert remaining == 0
