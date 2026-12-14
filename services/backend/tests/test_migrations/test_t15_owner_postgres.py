"""What ``0072`` does to a PostgreSQL schema, and to the rows already there (#444).

``0072_recipe_batch_owner`` adds a nullable ``owner_id`` to ``recipes`` and
``batches``, indexed, with a foreign key to ``"user".id`` and
``ON DELETE RESTRICT``. It carries this release's head, so this module is also
where "the chain ends here" is pinned by name -- the tripwire
``test_t16_refresh_counts_postgres`` held while release 18 was current.

Four things need a real server rather than an assertion:

* **The ``ON DELETE`` action.** SQLite does not enforce foreign keys unless
  asked and the test suite runs on SQLite, so "deleting an owner is refused by
  the database" is only true where it is checked. It is the backstop for every
  path that does not go through ``delete_user`` -- hand-run SQL included --
  so it is worth proving against the engine live uses.
* **The column must arrive NULL on every existing row.** The migration
  deliberately changes no data; the rows are assigned afterwards by
  ``POST /users/{id}/adopt-unowned``. A server default would make the
  migration silently do the backfill's job and defeat the separation.
* **The downgrade has to be clean**, because an image rollback after this
  release needs it: it drops the two constraints, the two indexes and the two
  columns and must leave everything else untouched.
* **The table is ``"user"``**, singular and reserved in PostgreSQL. A
  constraint referencing it unquoted is a syntax error that SQLite would
  never show.

It cannot be answered on SQLite: SQLite never runs migrations here
(``modules.schema_manager`` uses ``create_all``), so the only place this
revision executes at all is a real server.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_t15_owner_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the T15 "
    "owner migration tests",
)

# This release's revision, by name: the one place the chain's current end is
# pinned explicitly, so a revision added without updating this file is noticed
# here rather than nowhere.
OWNER = "0072_recipe_batch_owner"
CHAIN_HEAD = chain_head()
# What release 18 recorded, and what live runs right now: the rollback target.
RELEASE_18_HEAD = "0071_refresh_run_counts"

OWNED = {"recipes": "ix_recipes_owner_id", "batches": "ix_batches_owner_id"}


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_t15_%s" % uuid.uuid4().hex[:10]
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
def at_release_18(pg_engine):
    """A database built to release 18's head and no further: live's shape.

    Seeded the way live is: a user, a recipe, the ``is_batch`` snapshot of it
    that ``POST /batches`` writes, and the batch pointing at the snapshot.
    That shape is the point -- live's "70 recipes" are 36 recipes and 34
    snapshots, and the snapshot is a row the migration has to reach too.
    """
    _alembic(pg_engine, "upgrade", RELEASE_18_HEAD)
    assert _version(pg_engine) == RELEASE_18_HEAD
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                'INSERT INTO "user" (id, username, email, hashed_password, '
                "is_active, is_verified, role) VALUES "
                "(1, 'alice', 'alice@example.com', 'x', true, false, 'brewer')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO recipes (id, name, is_batch, brewer) VALUES "
                "(1, 'Experimental IPA', false, 'Example'), "
                "(2, 'Experimental IPA', true, 'Example')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO batches (id, batch_name, batch_number, "
                "batch_size, brewer, brew_date, recipe_id, status, "
                "created_at, updated_at) VALUES "
                "(1, 'Batch 1', 1, 20, 'Alice', '2021-05-01', 2, "
                "'planning', '2021-05-01 12:00:00', '2021-05-01 12:00:00')"
            )
        )
    return pg_engine


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _alembic(engine, command_name, revision):
    """Run an Alembic command on ``engine``.

    The connection is injected through ``config.attributes`` exactly as
    ``modules.schema_manager`` does, because the root ``conftest.py`` forces
    ``DATABASE_URL`` to SQLite before anything imports.
    """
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


# --------------------------------------------------------------------------
# the starting point, asserted so the rest means something
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain(at_release_18):
    """``0072`` is still where this module thinks it is.

    This asserted ``CHAIN_HEAD == OWNER`` while release 19 was the head. The
    next release adds ``0073_notifications``, and the tripwire now lives in
    ``test_t17_notifications_postgres``. What is still worth holding here is
    that ``0072`` comes directly after release 18, with nothing wedged in.
    """
    revisions = chain_revisions()
    assert OWNER in revisions
    assert revisions.index(RELEASE_18_HEAD) + 1 == revisions.index(OWNER)
    assert revisions.index(OWNER) <= revisions.index(CHAIN_HEAD)


def test_release_18_references_nothing_in_the_user_table(at_release_18):
    """Live's shape today: accounts and brewing data, and no column joining them."""
    assert "owner_id" not in _columns(at_release_18, "recipes")
    assert "owner_id" not in _columns(at_release_18, "batches")


# --------------------------------------------------------------------------
# the upgrade
# --------------------------------------------------------------------------


def test_upgrade_adds_both_columns_nullable_with_no_default(at_release_18):
    """Nullable and no default, because the migration must not backfill.

    A server default here would quietly do the adoption step's job, and the
    whole reason adoption is a separate endpoint is that no username may be
    written into the chain (#360).
    """
    _alembic(at_release_18, "upgrade", OWNER)

    assert _version(at_release_18) == OWNER
    for table in OWNED:
        data_type, is_nullable, default = _column(at_release_18, table, "owner_id")
        assert data_type == "integer"
        assert is_nullable == "YES"
        assert default is None


def test_upgrade_leaves_every_existing_row_unowned(at_release_18):
    """Including the ``is_batch`` snapshot, which is a row too."""
    _alembic(at_release_18, "upgrade", OWNER)

    with at_release_18.connect() as conn:
        assert conn.execute(
            text("SELECT count(*) FROM recipes WHERE owner_id IS NOT NULL")
        ).scalar() == 0
        assert conn.execute(
            text("SELECT count(*) FROM batches WHERE owner_id IS NOT NULL")
        ).scalar() == 0
        # And nothing else moved: the 2021 batch is still a 2021 batch.
        assert str(
            conn.execute(text("SELECT updated_at FROM batches WHERE id = 1")).scalar()
        ).startswith("2021-05-01")


def test_upgrade_indexes_both_columns(at_release_18):
    _alembic(at_release_18, "upgrade", OWNER)

    for table, index in OWNED.items():
        assert index in _indexes(at_release_18, table)


def test_the_foreign_key_restricts_rather_than_cascading(at_release_18):
    """RESTRICT, and proven against the engine that enforces it.

    SQLite does not enforce foreign keys unless asked, so this is only a real
    statement on PostgreSQL. CASCADE would delete a brewer's recipes with
    their login; SET NULL would un-own them in silence. Both are worse than a
    refusal, and the refusal is what ``delete_user`` turns into a 409.
    """
    _alembic(at_release_18, "upgrade", OWNER)

    for table in OWNED:
        assert _fk_delete_rule(at_release_18, table, "owner_id") == "RESTRICT"


def test_deleting_an_owner_is_refused_by_the_database(at_release_18):
    """The backstop for every path that does not go through the endpoint."""
    _alembic(at_release_18, "upgrade", OWNER)
    with at_release_18.begin() as conn:
        conn.execute(text("UPDATE recipes SET owner_id = 1"))
        conn.execute(text("UPDATE batches SET owner_id = 1"))

    with pytest.raises(IntegrityError):
        with at_release_18.begin() as conn:
            conn.execute(text('DELETE FROM "user" WHERE id = 1'))

    # Still there, and still owned.
    with at_release_18.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM "user"')).scalar() == 1


def test_an_owner_id_that_is_not_a_user_is_refused(at_release_18):
    _alembic(at_release_18, "upgrade", OWNER)

    with pytest.raises(IntegrityError):
        with at_release_18.begin() as conn:
            conn.execute(text("UPDATE recipes SET owner_id = 999 WHERE id = 1"))


# --------------------------------------------------------------------------
# the downgrade
# --------------------------------------------------------------------------


def test_downgrade_removes_the_columns_indexes_and_constraints(at_release_18):
    """What an image rollback after this release depends on."""
    before = {t: _columns(at_release_18, t) for t in OWNED}
    _alembic(at_release_18, "upgrade", OWNER)
    _alembic(at_release_18, "downgrade", RELEASE_18_HEAD)

    assert _version(at_release_18) == RELEASE_18_HEAD
    for table, index in OWNED.items():
        assert "owner_id" not in _columns(at_release_18, table)
        assert index not in _indexes(at_release_18, table)
        # Every other column is exactly as it was.
        assert _columns(at_release_18, table) == before[table]
    # Deleting the user is allowed again, because nothing references it.
    with at_release_18.begin() as conn:
        conn.execute(text('DELETE FROM "user" WHERE id = 1'))


def test_downgrade_keeps_the_rows(at_release_18):
    """The owner is lost -- that is what dropping the column means -- but the
    recipes, the snapshot and the batch are not."""
    _alembic(at_release_18, "upgrade", OWNER)
    with at_release_18.begin() as conn:
        conn.execute(text("UPDATE recipes SET owner_id = 1"))
        conn.execute(text("UPDATE batches SET owner_id = 1"))
    _alembic(at_release_18, "downgrade", RELEASE_18_HEAD)

    with at_release_18.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM recipes")).scalar() == 2
        assert conn.execute(text("SELECT count(*) FROM batches")).scalar() == 1
        assert conn.execute(
            text("SELECT count(*) FROM recipes WHERE is_batch")
        ).scalar() == 1


def test_upgrade_downgrade_upgrade_is_stable(at_release_18):
    """Re-running the pair must not leave a half-dropped index behind."""
    _alembic(at_release_18, "upgrade", OWNER)
    _alembic(at_release_18, "downgrade", RELEASE_18_HEAD)
    _alembic(at_release_18, "upgrade", OWNER)

    assert _version(at_release_18) == OWNER
    for table, index in OWNED.items():
        assert "owner_id" in _columns(at_release_18, table)
        assert index in _indexes(at_release_18, table)
        assert _fk_delete_rule(at_release_18, table, "owner_id") == "RESTRICT"
