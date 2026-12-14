"""What ``0091_order_vat_currency`` does to a PostgreSQL schema and its rows (#688).

On a database at ``0090`` holding shopping-list rows from orders:

- the four columns arrive as the model declares them, and go again;
- every existing row reads as EUR, 20 %, without VAT, and no other column of
  ``wanted_items`` changes;
- the spending totals of those rows are the old ones exactly: the sum
  without VAT, and that sum times 1.2 with it;
- a second run is harmless in both directions.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "0091_order_vat_currency migration tests",
)

REVISION = "0091_order_vat_currency"
PREVIOUS = "0090_rounding_leftovers"

NEW_COLUMNS = {
    "vat_rate": ("numeric", 5, 4, "YES", None),
    "order_cost_gross": ("numeric", 10, 2, "YES", None),
    "currency": ("character varying", None, None, "NO", "'EUR'::character varying"),
    "original_cost_gross": ("numeric", 14, 2, "YES", None),
}

# status, order_reference, order_cost
ROWS = (
    ("received", "OLD-1", "10.01"),
    ("received", "OLD-1", "3.33"),
    ("received", "OLD-2", "7.77"),
    ("shipped", "OLD-3", "0.10"),
    ("ordered", "OLD-3", None),
    ("wanted", None, None),
    ("cancelled", "OLD-4", "50.00"),
)


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_vat_currency_%s" % uuid.uuid4().hex[:10]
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


def _columns(engine):
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT column_name, data_type, numeric_precision, numeric_scale, "
                "is_nullable, column_default FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'wanted_items'"
            )
        ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


def _old_columns_checksum(engine):
    minus = "".join(" - '%s'" % column for column in NEW_COLUMNS)
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(t)%s)::text), '' ORDER BY id)), "
                "count(*) FROM wanted_items t" % minus
            )
        ).one()


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        supplier = conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, country_code, "
                "currency, is_active) VALUES ('Test Malt Shop', 'https://shop.example', "
                "'SK', 'EUR', true) RETURNING id"
            )
        ).scalar()
        for i, (status, reference, cost) in enumerate(ROWS):
            conn.execute(
                text(
                    "INSERT INTO wanted_items (custom_name, category, quantity, "
                    "priority, status, order_reference, order_cost, "
                    "ordered_from_supplier_id, ordered_at) VALUES (:n, 'hop', 1, "
                    "'normal', :s, :r, :c, :sup, '2025-06-01T10:00:00Z')"
                ),
                {
                    "n": "Row %d" % i, "s": status, "r": reference,
                    "c": None if cost is None else Decimal(cost), "sup": supplier,
                },
            )
    return pg_engine


def test_existing_rows_read_as_eur_20_percent_and_keep_their_totals(seeded):
    before = _old_columns_checksum(seeded)
    assert not set(NEW_COLUMNS) & set(_columns(seeded))

    _alembic(seeded, "upgrade", REVISION)

    columns = _columns(seeded)
    for name, shape in NEW_COLUMNS.items():
        assert columns[name][:4] == shape[:4], name
        if shape[4]:
            assert columns[name][4] == shape[4]
    assert _old_columns_checksum(seeded) == before
    with seeded.connect() as conn:
        assert conn.execute(
            text(
                "SELECT DISTINCT vat_rate, order_cost_gross, currency, "
                "original_cost_gross FROM wanted_items"
            )
        ).all() == [(None, None, "EUR", None)]

    from modules.spending_service import spending_summary

    # The app's models are the head's: ``0093_product_taxonomy`` (#711) added
    # supplier product columns after this one, and the summary loads products.
    _alembic(seeded, "upgrade", chain_head())
    spent = [Decimal(c) for s, _, c in ROWS if c and s in ("ordered", "shipped", "received")]
    with Session(seeded) as session:
        summary = spending_summary(session)
    assert summary["all_time"]["ex_vat"] == float(sum(spent))
    assert summary["all_time"]["gross"] == float(
        (sum(spent) * Decimal("1.2")).quantize(Decimal("0.01"))
    )
    assert summary["all_time"]["orders"] == 3
    assert summary["uncosted_lines"] == 1


def test_runs_twice_and_goes_back(seeded):
    before = _old_columns_checksum(seeded)
    _alembic(seeded, "upgrade", REVISION)
    # A second upgrade over columns that are there already.
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS})
    _alembic(seeded, "upgrade", REVISION)

    _alembic(seeded, "downgrade", PREVIOUS)
    assert not set(NEW_COLUMNS) & set(_columns(seeded))
    assert _old_columns_checksum(seeded) == before
    _alembic(seeded, "upgrade", REVISION)
    assert set(NEW_COLUMNS) <= set(_columns(seeded))


def test_this_release_is_still_in_the_chain():
    """``0091`` follows ``0090`` and is at or before the head.

    This was the head tripwire until ``0092_colour_source`` (#558) went on
    top; the tripwire now lives in ``test_colour_source_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS)
    assert revisions[start:start + 2] == [PREVIOUS, REVISION]
    assert revisions.index(REVISION) <= revisions.index(chain_head())
