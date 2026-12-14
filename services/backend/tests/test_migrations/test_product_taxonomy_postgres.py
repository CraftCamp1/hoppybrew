"""What ``0093_product_taxonomy`` does to a PostgreSQL schema and its rows (#711).

On a database at ``0092`` holding scraped products:

- the four columns, the tag table and both indexes arrive as the model
  declares them, and go again;
- every existing product is classified and tagged once, from its shop
  category path, name and coarse category; no other column changes;
- a second run is harmless in both directions.

Skips without a server; runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the "
    "0093_product_taxonomy migration tests",
)

REVISION = "0093_product_taxonomy"
PREVIOUS = "0092_colour_source"

NEW_COLUMNS = {
    "taxonomy_category": ("character varying", 40, "YES"),
    "taxonomy_subcategory": ("character varying", 40, "YES"),
    "taxonomy_source": ("character varying", 10, "YES"),
    "taxonomy_version": ("integer", None, "YES"),
}

# name, coarse category, shop category path
PRODUCTS = (
    ("NARÁŽAČ BALL LOCK NC 7/16 – PLYN NEREZ", "equipment", "Narážače > Narážače na kyvety"),
    ("Tesnenie silikónové Tri Clamp 50,5mm (1,5″)", "equipment",
     "Varenie piva > Kvasenie a ležanie > Príslušenstvo kvasných nádob"),
    ("CASCADE Pelety", "hop", None),
    ("Something unheard of", "equipment", None),
)


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_taxonomy_%s" % uuid.uuid4().hex[:10]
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
                "SELECT column_name, data_type, character_maximum_length, is_nullable "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'supplier_products'"
            )
        ).all()
    return {row[0]: tuple(row[1:]) for row in rows}


def _indexes(engine):
    with engine.connect() as conn:
        return {
            row[0]: row[1] for row in conn.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' "
                    "AND tablename IN ('supplier_products', 'supplier_product_tags')"
                )
            )
        }


def _has_tag_table(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT to_regclass('public.supplier_product_tags')")).scalar() is not None


def _old_columns_checksum(engine):
    minus = "".join(" - '%s'" % column for column in NEW_COLUMNS)
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT md5(string_agg(md5((to_jsonb(t)%s)::text), '' ORDER BY id)), "
                "count(*) FROM supplier_products t" % minus
            )
        ).one()


@pytest.fixture
def seeded(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        supplier = conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, country_code, "
                "currency, is_active) VALUES ('Test Shop', 'https://shop.example', "
                "'SK', 'EUR', true) RETURNING id"
            )
        ).scalar()
        for i, (name, coarse, path) in enumerate(PRODUCTS):
            data = {"shop_category_path": path} if path else {}
            conn.execute(
                text(
                    "INSERT INTO supplier_products (supplier_id, product_url, name, category, "
                    "currency, in_stock, match_status, manually_reviewed, product_data) "
                    "VALUES (:s, :u, :n, :c, 'EUR', true, 'pending', false, CAST(:d AS json))"
                ),
                {"s": supplier, "u": "https://shop.example/%d" % i, "n": name, "c": coarse,
                 "d": json.dumps(data)},
            )
    return pg_engine


def test_columns_table_and_indexes_arrive_and_every_product_is_classified(seeded):
    before = _old_columns_checksum(seeded)
    assert not set(NEW_COLUMNS) & set(_columns(seeded))
    assert not _has_tag_table(seeded)

    _alembic(seeded, "upgrade", REVISION)

    columns = _columns(seeded)
    for name, shape in NEW_COLUMNS.items():
        assert columns[name] == shape, name
    indexes = _indexes(seeded)
    assert "(taxonomy_category, taxonomy_subcategory)" in indexes["ix_sp_taxonomy"]
    assert "(tag)" in indexes["ix_supplier_product_tags_tag"]
    assert "supplier_product_tags_pkey" in indexes
    assert _old_columns_checksum(seeded) == before

    with seeded.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT name, taxonomy_category, taxonomy_subcategory, taxonomy_source, "
                "taxonomy_version FROM supplier_products ORDER BY id"
            )
        ).all()
        tags = conn.execute(
            text(
                "SELECT p.name, t.tag FROM supplier_product_tags t "
                "JOIN supplier_products p ON p.id = t.product_id ORDER BY p.id, t.tag"
            )
        ).all()
    assert [r[1:4] for r in rows] == [
        ("kegging", "couplers", "path"),
        ("seals-parts", "seals", "name"),
        ("ingredients", "hops", "name"),
        ("other", "other-misc", "none"),
    ]
    assert {r[4] for r in rows} == {1}
    by_name = {}
    for name, tag in tags:
        by_name.setdefault(name, []).append(tag)
    assert by_name[PRODUCTS[0][0]] == ["ball-lock", "gas-side", "mfl", "stainless"]
    assert by_name[PRODUCTS[1][0]] == ["silicone", "tc-1.5", "tri-clamp"]


def test_tags_go_with_their_product(seeded):
    _alembic(seeded, "upgrade", REVISION)
    with seeded.begin() as conn:
        conn.execute(text("DELETE FROM supplier_products"))
        assert conn.execute(text("SELECT count(*) FROM supplier_product_tags")).scalar() == 0


def test_runs_twice_and_goes_back(seeded):
    before = _old_columns_checksum(seeded)
    _alembic(seeded, "upgrade", REVISION)
    with seeded.connect() as conn:
        tags_before = conn.execute(text("SELECT count(*) FROM supplier_product_tags")).scalar()
    # A second upgrade over a schema that is there already.
    with seeded.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = :v"), {"v": PREVIOUS})
    _alembic(seeded, "upgrade", REVISION)
    with seeded.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM supplier_product_tags")).scalar() == tags_before

    _alembic(seeded, "downgrade", PREVIOUS)
    assert not set(NEW_COLUMNS) & set(_columns(seeded))
    assert not _has_tag_table(seeded)
    assert "ix_sp_taxonomy" not in _indexes(seeded)
    assert _old_columns_checksum(seeded) == before
    _alembic(seeded, "upgrade", REVISION)
    assert set(NEW_COLUMNS) <= set(_columns(seeded))


def test_this_revision_sits_right_after_the_previous_one():
    """``0093`` follows ``PREVIOUS`` directly and is still in the chain.

    This was the head tripwire until ``0094_brewday_volumes`` (#457) went
    on top; the tripwire now lives in ``test_brewday_volumes_0094_postgres``.
    """
    revisions = chain_revisions()
    start = revisions.index(PREVIOUS)
    assert revisions[start:start + 2] == [PREVIOUS, REVISION]
    assert revisions.index(REVISION) <= revisions.index(chain_head())
