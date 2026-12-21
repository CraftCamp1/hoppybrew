"""What ``0095_starter_library`` does on PostgreSQL (release 2.1.0).

The claims that need a real server: the whole chain on a brand-new database
ends with the starter library in it and no model/schema drift; a second start
adds nothing; a deleted entry does not come back on the next start; a database
in use (a user, a recipe or a library row of its own) upgrades through
``0095`` with not one row added; the downgrade leaves the rows. The ``"user"``
table is a reserved word here, which SQLite does not care about.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modules.schema_manager import ensure_schema, log_drift_if_any

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0095 tests",
)

REVISION = "0095_starter_library"
PREVIOUS = "0094_brewday_volumes"

EXPECTED = {
    "library_fermentables": 32,
    "library_hops": 20,
    "library_yeasts": 10,
    "library_miscs": 12,
    "yeast_strains": 10,
}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0095_%s" % uuid.uuid4().hex[:10]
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


def _counts(engine):
    with engine.connect() as conn:
        return {
            table: conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
            for table in EXPECTED
        }


def test_this_revision_is_still_in_the_chain():
    """This was the head tripwire until ``0096_packaging_into_conditioning``
    went on top; the tripwire now lives in that revision's test."""
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_a_fresh_database_gets_the_starter_library(pg_engine):
    assert ensure_schema(pg_engine) == "upgrade"

    assert _counts(pg_engine) == EXPECTED
    with pg_engine.connect() as conn:
        pils = conn.execute(
            text(
                "SELECT color_ebc_min, color_ebc_max, color_srm_max, potential, "
                "is_active, price_currency, aliases "
                "FROM library_fermentables WHERE name = 'Pilsner malt'"
            )
        ).one()
        strain = conn.execute(
            text(
                "SELECT created_at, updated_at, laboratory, product_id "
                "FROM yeast_strains WHERE name = 'German lager'"
            )
        ).one()
    assert tuple(pils) == (3.0, 4.0, 2.03, 1.037, True, "EUR", [])
    assert strain.created_at is not None and strain.updated_at is not None
    assert (strain.laboratory, strain.product_id) == (None, None)
    # The seed writes no column the models do not declare, and no type drift.
    assert log_drift_if_any(pg_engine) == []


def test_a_second_start_adds_nothing_and_a_deleted_entry_stays_deleted(pg_engine):
    ensure_schema(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text("DELETE FROM library_hops WHERE name = 'Cascade'"))
        conn.execute(text("DELETE FROM library_miscs"))
    after_delete = _counts(pg_engine)
    assert after_delete["library_hops"] == EXPECTED["library_hops"] - 1
    assert after_delete["library_miscs"] == 0

    assert ensure_schema(pg_engine) == "upgrade"

    assert _counts(pg_engine) == after_delete


@pytest.mark.parametrize(
    "in_use",
    [
        "INSERT INTO \"user\" (username, email, hashed_password, role, is_active, is_verified) "
        "VALUES ('brewer', 'brewer@example.com', 'x', 'brewer', true, false)",
        "INSERT INTO recipes (name) VALUES ('My recipe')",
        "INSERT INTO library_hops (name) VALUES ('My own hop')",
        "INSERT INTO yeast_strains (name, created_at, updated_at) "
        "VALUES ('House strain', now(), now())",
    ],
    ids=["a user", "a recipe", "a library hop", "a yeast strain"],
)
def test_a_database_in_use_upgrades_without_a_starter_row(pg_engine, in_use):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        conn.execute(text(in_use))
    before = _counts(pg_engine)

    _alembic(pg_engine, "upgrade", REVISION)

    assert _counts(pg_engine) == before


def test_the_downgrade_leaves_the_rows_and_a_re_upgrade_adds_none(pg_engine):
    _alembic(pg_engine, "upgrade", REVISION)
    assert _counts(pg_engine) == EXPECTED

    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert _counts(pg_engine) == EXPECTED

    # The library is not empty any more, so the second pass seeds nothing.
    _alembic(pg_engine, "upgrade", REVISION)
    assert _counts(pg_engine) == EXPECTED
