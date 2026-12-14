"""What ``0086_profile_owners`` does to a PostgreSQL schema and its rows (#447).

``0086`` adds a nullable ``owner_id`` to ``equipment``, ``mash``, ``water`` and
``fermentation_profiles``, indexed, with a foreign key to ``"user".id`` and
``ON DELETE RESTRICT`` -- ``0072``'s shape for recipes and batches (#444),
proven the way ``test_t15_owner_postgres`` proved that one:

* **the ``ON DELETE`` action** is what PostgreSQL recorded, and deleting an
  owner really is refused (SQLite does not enforce foreign keys unless asked);
* **every existing profile arrives NULL**, with no server default: the
  migration changes no data, and adoption is the separate admin step
  ``POST /users/{id}/adopt-unowned-profiles``;
* **the downgrade is clean**: the four constraints, indexes and columns go and
  nothing else changes, which an image rollback needs;
* **``"user"`` is quoted** -- reserved in PostgreSQL, invisible on SQLite.

It carried the chain's head tripwire until ``0087_video_library`` (#560)
went on top; that tripwire now lives in ``test_video_library_postgres``.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_profile_owners_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #447 "
    "profile-owner migration tests",
)

OWNERS = "0086_profile_owners"
PREVIOUS_HEAD = "0085_style_ibu_numeric"
CHAIN_HEAD = chain_head()

# table -> index name
OWNED = {
    "equipment": "ix_equipment_owner_id",
    "mash": "ix_mash_owner_id",
    "water": "ix_water_owner_id",
    "fermentation_profiles": "ix_fermentation_profiles_owner_id",
}
# The tables #447 decided must *not* get an owner.
NOT_OWNED = ("stock_transactions", "inventory_transactions", "inventory_hops")


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_profown_%s" % uuid.uuid4().hex[:10]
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


@pytest.fixture
def at_previous_head(pg_engine):
    """A database at ``0085_style_ibu_numeric`` -- the revision before this
    one -- with a user and one profile in each of the four tables, the water
    and fermentation ones carrying an old ``updated_at`` so the upgrade can be
    seen not to move it."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _version(pg_engine) == PREVIOUS_HEAD
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                'INSERT INTO "user" (id, username, email, hashed_password, '
                "is_active, is_verified, role) VALUES "
                "(1, 'alice', 'alice@example.com', 'x', true, false, 'brewer')"
            )
        )
        conn.execute(text("INSERT INTO equipment (id, name) VALUES (1001, 'Kettle 70 L')"))
        conn.execute(text("INSERT INTO mash (id, name) VALUES (1001, 'Single infusion')"))
        conn.execute(
            text(
                "INSERT INTO water (id, name, profile_type, calcium, magnesium, "
                "sodium, chloride, sulfate, bicarbonate, is_default, is_custom, "
                "created_at, updated_at) VALUES (1001, 'Tap', 'source', 40, 5, 10, "
                "20, 30, 50, false, true, '2021-05-01 12:00:00+00', "
                "'2021-05-01 12:00:00+00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO fermentation_profiles (id, name, is_pressurized, "
                "is_template, created_at, updated_at) VALUES (1001, 'Clean ale', "
                "false, false, '2021-05-01 12:00:00+00', '2021-05-01 12:00:00+00')"
            )
        )
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``, connection injected as
    ``modules.schema_manager`` does (the root conftest forces SQLite)."""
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


def _columns(engine, table):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = :t"
                ),
                {"t": table},
            )
        }


def _column(engine, table, column):
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT data_type, is_nullable, column_default "
                "FROM information_schema.columns "
                "WHERE table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).one_or_none()


def _indexes(engine, table):
    with engine.connect() as conn:
        return {
            row[0]
            for row in conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE tablename = :t"),
                {"t": table},
            )
        }


def _fk_delete_rule(engine, table, column):
    """The ``ON DELETE`` action PostgreSQL actually recorded for the FK."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT rc.delete_rule "
                "FROM information_schema.table_constraints tc "
                "JOIN information_schema.key_column_usage kcu "
                "  ON tc.constraint_name = kcu.constraint_name "
                "JOIN information_schema.referential_constraints rc "
                "  ON tc.constraint_name = rc.constraint_name "
                "WHERE tc.table_name = :t AND kcu.column_name = :c "
                "  AND tc.constraint_type = 'FOREIGN KEY'"
            ),
            {"t": table, "c": column},
        ).scalar()


def _snapshot(engine):
    """Every row of the four tables, as text, without ``owner_id``."""
    out = {}
    with engine.connect() as conn:
        for table in OWNED:
            cols = sorted(_columns(engine, table) - {"owner_id"})
            out[table] = conn.execute(
                text(
                    "SELECT %s FROM %s ORDER BY id"
                    % (", ".join('"%s"::text' % c for c in cols), table)
                )
            ).all()
    return out


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0086`` follows ``0085_style_ibu_numeric`` directly, with nothing
    wedged in.

    This was the head tripwire until ``0087_video_library`` (#560) went on
    top; the tripwire now lives in ``test_video_library_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, OWNERS]
    assert revisions.index(OWNERS) <= revisions.index(CHAIN_HEAD)


def test_before_the_upgrade_no_profile_references_a_user(at_previous_head):
    for table in OWNED:
        assert "owner_id" not in _columns(at_previous_head, table)


# --------------------------------------------------------------------------
# the upgrade
# --------------------------------------------------------------------------


def test_upgrade_adds_the_four_columns_nullable_with_no_default(at_previous_head):
    """No default, because the migration must not backfill (#360)."""
    _alembic(at_previous_head, "upgrade", OWNERS)

    assert _version(at_previous_head) == OWNERS
    for table in OWNED:
        assert _column(at_previous_head, table, "owner_id") == (
            "integer",
            "YES",
            None,
        ), table


def test_upgrade_leaves_every_existing_profile_unowned_and_unchanged(at_previous_head):
    before = _snapshot(at_previous_head)
    _alembic(at_previous_head, "upgrade", OWNERS)

    with at_previous_head.connect() as conn:
        for table in OWNED:
            assert conn.execute(
                text("SELECT count(*) FROM %s WHERE owner_id IS NOT NULL" % table)
            ).scalar() == 0, table
    # Every other column of every row, updated_at included, is as it was.
    assert _snapshot(at_previous_head) == before


def test_upgrade_indexes_the_four_columns(at_previous_head):
    _alembic(at_previous_head, "upgrade", OWNERS)
    for table, index in OWNED.items():
        assert index in _indexes(at_previous_head, table)


def test_the_foreign_keys_restrict(at_previous_head):
    _alembic(at_previous_head, "upgrade", OWNERS)
    for table in OWNED:
        assert _fk_delete_rule(at_previous_head, table, "owner_id") == "RESTRICT"


def test_deleting_an_owner_is_refused_by_the_database(at_previous_head):
    """The backstop for every path that does not go through ``delete_user``:
    one owned row in any one of the four tables is enough to refuse it."""
    _alembic(at_previous_head, "upgrade", OWNERS)
    for table in OWNED:
        with at_previous_head.begin() as conn:
            for each in OWNED:
                conn.execute(
                    text("UPDATE %s SET owner_id = :o" % each),
                    {"o": 1 if each == table else None},
                )

        with pytest.raises(IntegrityError, match=table):
            with at_previous_head.begin() as conn:
                conn.execute(text('DELETE FROM "user" WHERE id = 1'))

    with at_previous_head.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM "user"')).scalar() == 1


def test_an_owner_id_that_is_not_a_user_is_refused(at_previous_head):
    _alembic(at_previous_head, "upgrade", OWNERS)
    for table in OWNED:
        with pytest.raises(IntegrityError):
            with at_previous_head.begin() as conn:
                conn.execute(text("UPDATE %s SET owner_id = 999 WHERE id = 1001" % table))


def test_inventory_and_the_ledgers_get_no_owner(at_previous_head):
    """The other half of the decision on #447."""
    _alembic(at_previous_head, "upgrade", OWNERS)
    for table in NOT_OWNED:
        assert _columns(at_previous_head, table), table
        assert "owner_id" not in _columns(at_previous_head, table), table


# --------------------------------------------------------------------------
# the downgrade
# --------------------------------------------------------------------------


def test_downgrade_removes_the_columns_indexes_and_constraints(at_previous_head):
    before = {t: _columns(at_previous_head, t) for t in OWNED}
    rows = _snapshot(at_previous_head)
    _alembic(at_previous_head, "upgrade", OWNERS)
    with at_previous_head.begin() as conn:
        for table in OWNED:
            conn.execute(text("UPDATE %s SET owner_id = 1" % table))
    _alembic(at_previous_head, "downgrade", PREVIOUS_HEAD)

    assert _version(at_previous_head) == PREVIOUS_HEAD
    for table, index in OWNED.items():
        assert _columns(at_previous_head, table) == before[table]
        assert index not in _indexes(at_previous_head, table)
    # The profiles themselves survive the rollback, byte for byte.
    assert _snapshot(at_previous_head) == rows
    # And the user can be deleted again, because nothing references it.
    with at_previous_head.begin() as conn:
        conn.execute(text('DELETE FROM "user" WHERE id = 1'))


def test_upgrade_downgrade_upgrade_is_stable(at_previous_head):
    _alembic(at_previous_head, "upgrade", OWNERS)
    _alembic(at_previous_head, "downgrade", PREVIOUS_HEAD)
    _alembic(at_previous_head, "upgrade", OWNERS)

    assert _version(at_previous_head) == OWNERS
    for table, index in OWNED.items():
        assert "owner_id" in _columns(at_previous_head, table)
        assert index in _indexes(at_previous_head, table)
        assert _fk_delete_rule(at_previous_head, table, "owner_id") == "RESTRICT"
