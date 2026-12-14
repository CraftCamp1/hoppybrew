"""What startup does to a PostgreSQL schema (#219, design note T2/T3).

Everything here needs PostgreSQL, for reasons that are the point rather than an
inconvenience: the bug being fixed is a PostgreSQL-only schema that SQLite
cannot have, and ``0041``'s DDL widens a ``VARCHAR`` length SQLite ignores
entirely. So these tests skip without a server and run in the ``migrations`` job
of ``.github/workflows/pr-validation.yml``, which already has a
``postgres:16-alpine`` service.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_startup_postgres.py

Each test gets its own throwaway database, created and dropped here.

**This file used to be ``test_adoption_postgres.py``.** T2's
``adopt_legacy_create_all_db`` brought the one create_all-managed database that
existed (live) onto the baselined chain on 2026-10-21, and T3 deleted it. The
cases that only described adoption went with it - D1 both ways, the C3
stamp-loss regression, the C1/C2 refusals - and their record is issue #219.
What remains is every claim
that is still true with no adoption in the code: a fresh database builds from
the baseline and gets the catalog, a second start is a plain ``upgrade head``, a
populated database with no version row is refused by name, a chain-built
``0039`` database fails hard, and ``log_drift_if_any`` reports without
repairing.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from modules.schema_manager import (
    UnversionedDatabaseError,
    ensure_schema,
    log_drift_if_any,
)

from .chain import chain_head

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #219 "
    "startup tests",
)

# See tests/test_migrations/chain.py: the head is read from the chain, because
# what these tests mean is "startup reaches the end of it".
CHAIN_HEAD = chain_head()

# What a database built by the pre-#219 chain records. The baseline chain cannot
# locate it, which is the intended hard failure for dev and CI databases.
OLD_CHAIN_VERSION = "0039_add_equipment_heat_profile"

CATALOG_TEMPLATES = 4
CATALOG_TEMPLATE_STEPS = 12
CATALOG_TARGET_WATER = 4


# --------------------------------------------------------------------------
# throwaway databases
# --------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = f"hb_t3_{uuid.uuid4().hex[:10]}"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))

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
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _build_create_all_db(engine, version=None):
    """A create_all schema, optionally with a hand-written version row.

    With ``version=None`` this is the shape live had before anyone stamped it:
    application tables and no ``alembic_version`` at all.
    """
    from database import Base
    import Database.Models  # noqa: F401 - register every table on Base

    Base.metadata.create_all(bind=engine)
    if version is None:
        return
    with engine.begin() as conn:
        # Alembic's own table, in the narrow shape live had it in from 2026-07
        # until 0041 widened it to VARCHAR(64).
        conn.execute(
            text(
                "CREATE TABLE alembic_version ("
                "  version_num VARCHAR(32) NOT NULL,"
                "  CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
            )
        )
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:v)"),
            {"v": version},
        )


def _version_num(engine):
    """Read ``alembic_version`` on a **fresh** connection.

    Kept deliberately: this is the read that detected T2's stamp-loss trap,
    where asserting on the connection that did the writing passed even though
    the transaction was rolled back on close.
    """
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _counts(engine):
    with engine.connect() as conn:
        return {
            "templates": conn.execute(
                text(
                    "SELECT count(*) FROM fermentation_profiles "
                    "WHERE is_template = true"
                )
            ).scalar(),
            "profiles": conn.execute(
                text("SELECT count(*) FROM fermentation_profiles")
            ).scalar(),
            "steps": conn.execute(
                text("SELECT count(*) FROM fermentation_steps")
            ).scalar(),
            "water": conn.execute(text("SELECT count(*) FROM water")).scalar(),
            "catalog_water": conn.execute(
                text(
                    "SELECT count(*) FROM water WHERE profile_type = 'target' "
                    "AND recipe_id IS NULL AND is_custom = false"
                )
            ).scalar(),
        }


def _version_num_column_length(engine):
    for column in inspect(engine).get_columns("alembic_version"):
        if column["name"] == "version_num":
            return getattr(column["type"], "length", None)
    raise AssertionError("alembic_version.version_num is missing")


# --------------------------------------------------------------------------
# a fresh install
# --------------------------------------------------------------------------


def test_a_fresh_database_upgrades_and_gets_the_catalog(pg_engine):
    """The whole chain on an empty database: schema, catalog, no drift."""
    assert ensure_schema(pg_engine) == "upgrade"

    assert _version_num(pg_engine) == CHAIN_HEAD
    # 0041's DDL ran on the real column.
    assert _version_num_column_length(pg_engine) == 64
    counts = _counts(pg_engine)
    assert counts["templates"] == CATALOG_TEMPLATES
    assert counts["steps"] == CATALOG_TEMPLATE_STEPS
    assert counts["catalog_water"] == CATALOG_TARGET_WATER
    # The baseline builds a schema the models agree with, with no drift.
    assert log_drift_if_any(pg_engine) == []


def test_the_second_start_is_a_plain_upgrade_head(pg_engine):
    """Restarting the container changes nothing.

    The claim that matters for release 3 specifically: with adoption deleted
    there is no branch left that can act on an already-migrated database, so
    every start after the first is an ``upgrade head`` with nothing to do. Row
    counts prove the catalog seed does not run twice.
    """
    ensure_schema(pg_engine)
    after_first = _counts(pg_engine)

    assert ensure_schema(pg_engine) == "upgrade"

    assert _version_num(pg_engine) == CHAIN_HEAD
    assert _counts(pg_engine) == after_first


# --------------------------------------------------------------------------
# databases this app refuses
# --------------------------------------------------------------------------


def test_a_populated_database_with_no_version_row_refuses_loudly(pg_engine):
    """The branch that caused #219 is gone, and this is what replaced it.

    The old code stamped ``head`` on exactly this database and verified
    nothing, which is how live came to record ``0029`` with a ``0039``-level
    schema. Startup now refuses by name, before running anything, with the
    remedy in the message - rather than letting ``0040_baseline`` fail halfway
    through creating tables that already exist, which is loud but reads like a
    bug in the migration.
    """
    _build_create_all_db(pg_engine)

    with pytest.raises(UnversionedDatabaseError) as caught:
        ensure_schema(pg_engine)

    message = str(caught.value)
    assert "no alembic_version" in message
    # The remedy is in the message, not only in the docs.
    assert "alembic stamp 0040_baseline" in message
    # Refused before touching anything: no version table was invented.
    assert not inspect(pg_engine).has_table("alembic_version")


def test_a_database_built_by_the_old_chain_fails_hard(pg_engine):
    """A dev or CI database at 0039: refuse, loudly, and change nothing.

    The baseline chain starts at ``0040_baseline`` and cannot locate ``0039``,
    so ``upgrade head`` raises and the container never comes up. That is the
    intended outcome - such a database carries the 124 chain-shaped differences
    and is not adoptable. The remedy is to drop it and let the baseline rebuild
    it, never a hand-written stamp (``DEVELOPMENT_GUIDE.md``).
    """
    _build_create_all_db(pg_engine, version=OLD_CHAIN_VERSION)

    with pytest.raises(Exception) as caught:
        ensure_schema(pg_engine)

    assert OLD_CHAIN_VERSION in str(caught.value)
    # Nothing was stamped or migrated on the way out.
    assert _version_num(pg_engine) == OLD_CHAIN_VERSION
    assert _version_num_column_length(pg_engine) == 32


# --------------------------------------------------------------------------
# drift reporting replaces drift mutation
# --------------------------------------------------------------------------


def test_log_drift_if_any_reports_and_does_not_mutate(pg_engine):
    """What replaced ``sync_missing_columns``: notice drift, never write DDL.

    The old safety net added missing nullable columns at runtime, which is how
    a schema nobody declared became serveable. This reports and returns, and it
    deliberately does not abort - a cosmetic diff must not be able to take live
    down. The hard gate is ``alembic check`` on every PR.
    """
    ensure_schema(pg_engine)
    assert log_drift_if_any(pg_engine) == []

    with pg_engine.begin() as conn:
        conn.execute(text("ALTER TABLE batches ADD COLUMN hb_drift_marker integer"))

    diff = log_drift_if_any(pg_engine)

    assert diff, "an undeclared column is drift and has to be reported"
    assert "hb_drift_marker" in repr(diff)
    # Reported, not repaired.
    assert "hb_drift_marker" in {
        column["name"] for column in inspect(pg_engine).get_columns("batches")
    }
