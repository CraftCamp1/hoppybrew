"""What ``0084_image_refresh_attempt`` does to a PostgreSQL schema and its rows (#536).

``0084`` adds one nullable ``timestamptz`` column,
``supplier_products.image_refresh_attempted_at``, and backfills nothing. What
is worth proving on a real server:

- the column arrives nullable, without a default, and NULL on every existing
  product;
- nothing else in ``supplier_products`` changes, through upgrade, downgrade
  and a second upgrade;
- a second run, and a downgrade run twice, are harmless;
- the downgrade removes exactly that column, and says so when it held values.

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #536 "
    "image-refresh migration tests",
)

ATTEMPT = "0084_image_refresh_attempt"
PREVIOUS_HEAD = "0083_timestamps_utc"
CHAIN_HEAD = chain_head()

COLUMN = "image_refresh_attempted_at"
TIMESTAMPTZ_NULLABLE = ("timestamp with time zone", "YES", None)


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new empty database, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_imgattempt_%s" % uuid.uuid4().hex[:10]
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


def _column(engine):
    """``(data_type, is_nullable, column_default)`` or ``None`` if absent."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT data_type, is_nullable, column_default "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = 'supplier_products' AND column_name = :c"
            ),
            {"c": COLUMN},
        ).one_or_none()
    return tuple(row) if row else None


def _products_checksum(engine):
    """Every column ``supplier_products`` had before ``0084``, every row."""
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(p) - '%s')::text), '' "
                "ORDER BY id)), count(*) FROM supplier_products p" % COLUMN
            )
        ).one()


def _attempts(engine):
    with engine.connect() as conn:
        return [
            row[0]
            for row in conn.execute(
                text("SELECT %s FROM supplier_products ORDER BY id" % COLUMN)
            )
        ]


@pytest.fixture
def seeded(pg_engine):
    """The schema before this release, with one product with an image and one without."""
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    with pg_engine.begin() as conn:
        supplier = conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, country_code, currency, "
                "is_active) VALUES ('Shop', 'https://shop.example', 'SK', 'EUR', true) "
                "RETURNING id"
            )
        ).scalar()
        conn.execute(
            text(
                "INSERT INTO supplier_products (supplier_id, product_url, name, currency, "
                "in_stock, match_status, manually_reviewed, image_url) VALUES "
                "(:s, 'https://shop.example/a', 'Has image', 'EUR', true, 'pending', "
                "false, 'https://shop.example/a.jpg'), "
                "(:s, 'https://shop.example/b', 'No image', 'EUR', true, 'pending', "
                "false, NULL)"
            ),
            {"s": supplier},
        )
    return pg_engine


# --------------------------------------------------------------------------
# where this sits
# --------------------------------------------------------------------------


def test_this_release_is_still_in_the_chain():
    """``0084`` follows ``0083`` directly, with nothing wedged in.

    This was the head tripwire until ``0085_style_ibu_numeric`` (#550) went on
    top; the tripwire now lives in ``test_style_ibu_numeric_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS_HEAD)
    assert revisions[start:start + 2] == [PREVIOUS_HEAD, ATTEMPT]
    assert revisions.index(ATTEMPT) <= revisions.index(CHAIN_HEAD)


# --------------------------------------------------------------------------
# the column
# --------------------------------------------------------------------------


def test_upgrade_adds_a_nullable_timestamptz_and_the_downgrade_removes_it(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS_HEAD)
    assert _column(pg_engine) is None

    _alembic(pg_engine, "upgrade", ATTEMPT)
    assert _column(pg_engine) == TIMESTAMPTZ_NULLABLE
    assert _version(pg_engine) == ATTEMPT

    _alembic(pg_engine, "downgrade", PREVIOUS_HEAD)
    assert _column(pg_engine) is None
    assert _version(pg_engine) == PREVIOUS_HEAD


# --------------------------------------------------------------------------
# the rows that were already there
# --------------------------------------------------------------------------


def test_existing_products_get_null_and_nothing_else_changes(seeded):
    before = _products_checksum(seeded)
    assert before[1] == 2

    _alembic(seeded, "upgrade", ATTEMPT)
    assert _attempts(seeded) == [None, None]
    assert _products_checksum(seeded) == before

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    assert _products_checksum(seeded) == before

    _alembic(seeded, "upgrade", ATTEMPT)
    assert _products_checksum(seeded) == before


# --------------------------------------------------------------------------
# running it again
# --------------------------------------------------------------------------


def test_upgrade_twice_is_harmless_and_keeps_what_was_recorded(seeded):
    _alembic(seeded, "upgrade", ATTEMPT)
    with seeded.begin() as conn:
        conn.execute(
            text(
                "UPDATE supplier_products SET %s = '2026-12-10T12:00:00Z' "
                "WHERE name = 'No image'" % COLUMN
            )
        )
        conn.execute(
            text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS_HEAD}
        )

    _alembic(seeded, "upgrade", ATTEMPT)

    attempts = _attempts(seeded)
    assert attempts[0] is None
    assert attempts[1] is not None
    assert _version(seeded) == ATTEMPT


def test_downgrade_twice_is_harmless(seeded):
    _alembic(seeded, "upgrade", ATTEMPT)
    _alembic(seeded, "downgrade", PREVIOUS_HEAD)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": ATTEMPT})

    _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert _column(seeded) is None


def test_a_downgrade_says_how_many_attempts_it_drops(seeded, caplog):
    _alembic(seeded, "upgrade", ATTEMPT)
    with seeded.begin() as conn:
        conn.execute(text("UPDATE supplier_products SET %s = now()" % COLUMN))

    with caplog.at_level("INFO", logger="alembic.runtime.migration"):
        _alembic(seeded, "downgrade", PREVIOUS_HEAD)

    assert "attempt time of 2 product(s)" in caplog.text
