"""#595.1 on PostgreSQL: a too-long product string is a 422, not a 500.

``supplier_products.package_size`` is ``VARCHAR(50)``, and the product schemas
allowed 100 characters. SQLite ignores a VARCHAR length, so the main suite
stored 51 characters without complaint; PostgreSQL refuses the INSERT and the
route answered 500. Only a real server shows the difference, so this builds
one through the real startup path (``ensure_schema``: the migration chain to
head, as live gets it) and drives the real routes onto it.

They skip without a server and run in the ``migrations`` job of
``.github/workflows/pr-validation.yml``.

    TEST_POSTGRES_URL=postgresql+psycopg://postgres:pg@localhost:5432/postgres \
        python -m pytest tests/test_migrations/test_595_product_lengths_postgres.py

Each test gets its own throwaway database, created and dropped here.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from database import get_db
from main import app
from modules.schema_manager import ensure_schema

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the #595 "
    "product length tests",
)


@pytest.fixture
def pg_engine():
    """An engine onto a brand-new database at the chain's head, dropped afterwards."""
    admin_url = make_url(POSTGRES_URL)
    name = "hb_595_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))

    engine = create_engine(admin_url.set(database=name))
    try:
        ensure_schema(engine)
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
def pg_client(pg_engine):
    """The app's routes, answering from the PostgreSQL database."""
    Session = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)

    def _pg_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _pg_db
    try:
        with TestClient(app, base_url="http://testserver/api") as client:
            yield client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous


@pytest.fixture
def supplier_id(pg_engine):
    with pg_engine.begin() as conn:
        return conn.execute(
            text(
                "INSERT INTO scraping_suppliers (name, website_url, country_code, "
                "currency, is_active, created_at, updated_at) VALUES ('Test Shop', "
                "'https://shop.example', 'SK', 'EUR', true, now(), now()) RETURNING id"
            )
        ).scalar()


def _count(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM supplier_products")).scalar()


def _body(supplier_id, **overrides):
    body = {
        "supplier_id": supplier_id,
        "product_url": "https://shop.example/test-hop",
        "name": "Test Hop",
        "package_size": "100g",
    }
    body.update(overrides)
    return body


def test_the_column_is_still_50(pg_engine):
    """The limit the schema is held to is the one live's table has."""
    with pg_engine.connect() as conn:
        length = conn.execute(
            text(
                "SELECT character_maximum_length FROM information_schema.columns "
                "WHERE table_name = 'supplier_products' AND column_name = 'package_size'"
            )
        ).scalar()
    assert length == 50


def test_create_with_51_characters_is_a_422(pg_client, pg_engine, supplier_id):
    response = pg_client.post(
        "/supplier-products", json=_body(supplier_id, package_size="x" * 51)
    )

    assert response.status_code == 422, response.text
    assert _count(pg_engine) == 0


def test_create_with_50_characters_is_stored(pg_client, pg_engine, supplier_id):
    response = pg_client.post(
        "/supplier-products", json=_body(supplier_id, package_size="x" * 50)
    )

    assert response.status_code == 200, response.text
    with pg_engine.connect() as conn:
        stored = conn.execute(text("SELECT package_size FROM supplier_products")).scalar()
    assert stored == "x" * 50


def test_update_with_51_characters_is_a_422(pg_client, pg_engine, supplier_id):
    created = pg_client.post("/supplier-products", json=_body(supplier_id))
    assert created.status_code == 200, created.text
    product_id = created.json()["id"]

    response = pg_client.put(
        f"/supplier-products/{product_id}", json={"package_size": "x" * 51}
    )

    assert response.status_code == 422, response.text
    with pg_engine.connect() as conn:
        stored = conn.execute(text("SELECT package_size FROM supplier_products")).scalar()
    assert stored == "100g"


@pytest.mark.parametrize(
    "field, column_length",
    [("name", 500), ("category", 100), ("product_url", 1000)],
)
def test_from_url_refuses_an_overlong_field_before_fetching(
    pg_client, pg_engine, supplier_id, field, column_length
):
    """``from-url``'s own body had no limits at all on these three."""
    body = {"supplier_id": supplier_id, "product_url": "https://shop.example/x"}
    body[field] = "https://shop.example/" + "x" * column_length

    response = pg_client.post("/supplier-products/from-url", json=body)

    assert response.status_code == 422, response.text
    assert _count(pg_engine) == 0
