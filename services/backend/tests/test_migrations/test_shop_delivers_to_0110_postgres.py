"""What ``0110_shop_delivers_to`` does to a PostgreSQL schema and its rows.

One new nullable column, ``scraping_suppliers.delivers_to``. Proved on a real
server: a shop that was there stays as it is, a second run is harmless, and the
downgrade takes the column away and nothing else.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0110 tests",
)

REVISION = "0110_shop_delivers_to"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0110", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0110_%s" % uuid.uuid4().hex[:10]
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


def _shape(engine):
    return {
        c["name"]: (str(c["type"]), c["nullable"])
        for c in inspect(engine).get_columns("scraping_suppliers")
    }


def _run(engine, sql):
    with engine.begin() as conn:
        return conn.execute(text(sql))


def _shops(engine):
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM scraping_suppliers ORDER BY id")).mappings().all()
    return [{k: v for k, v in row.items() if k != "delivers_to"} for row in rows]


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(
        pg_engine,
        "INSERT INTO scraping_suppliers (name, website_url, country_code, currency, is_active) "
        "VALUES ('A Shop', 'https://shop.example', 'SK', 'EUR', true)",
    )
    return pg_engine


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_it_adds_one_empty_column_and_a_second_run_keeps_it(seeded):
    shape, shops = _shape(seeded), _shops(seeded)
    _alembic(seeded, "upgrade", REVISION)
    assert _shape(seeded) == {**shape, "delivers_to": ("JSON", True)}
    assert _shops(seeded) == shops
    _run(seeded, """UPDATE scraping_suppliers SET delivers_to = '["SK"]'""")
    _alembic(seeded, "stamp", PREVIOUS)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.connect() as conn:
        assert conn.execute(text("SELECT delivers_to FROM scraping_suppliers")).scalar() == ["SK"]


@needs_postgres
def test_the_downgrade_takes_the_column_and_nothing_else(seeded):
    shape, shops = _shape(seeded), _shops(seeded)
    _alembic(seeded, "upgrade", REVISION)
    for _ in range(2):
        _alembic(seeded, "downgrade", PREVIOUS)
        assert _shape(seeded) == shape and _shops(seeded) == shops
        # And once more, for a downgrade that was interrupted.
        _run(seeded, "UPDATE alembic_version SET version_num = '%s'" % REVISION)
