"""Product and supplier backend fixes from #595 (items 1 and 4).

- #595.1: the product schemas allowed ``package_size`` up to 100 characters
  but the column is ``VARCHAR(50)``. SQLite ignores the length, so the suite
  never saw it; on PostgreSQL a 51-100 character value got past validation and
  failed on the write as a 500. The other string fields of the same schemas
  are held to their columns too (the PostgreSQL proof is in
  ``tests/test_migrations/test_595_product_lengths_postgres.py``).
- #595.4: ``PUT /suppliers/{id}/scraper-config`` stored an explicit ``null``
  for the category lists, the request headers and the pagination config. Reads
  tolerate that since #591, but the row should hold ``[]`` / ``{}``.
"""

from typing import get_args

import pytest
from pydantic import BaseModel
from sqlalchemy import String

import Database.Schemas.supplier_schemas as schemas
from api.endpoints.supplier_products import ProductFromUrlRequest
from Database.Models.Suppliers.supplier import (
    ScraperConfiguration,
    ScrapingSupplier,
    SupplierProduct,
)


def _supplier(db, name="Test Malt Shop"):
    supplier = ScrapingSupplier(
        name=name,
        website_url="https://shop.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    return supplier


# ---------------------------------------------------------------------------
# #595.1: no string field accepts more than its column holds
# ---------------------------------------------------------------------------

#: Every write schema on the product and supplier routes, with the table its
#: fields land in. A field that shares its name with a ``String(n)`` column is
#: written to that column, so its limit may not exceed ``n``.
WRITE_SCHEMAS = [
    (schemas.SupplierProductBase, SupplierProduct),
    (schemas.SupplierProductCreate, SupplierProduct),
    (schemas.SupplierProductUpdate, SupplierProduct),
    (ProductFromUrlRequest, SupplierProduct),
    (schemas.ScrapingSupplierCreate, ScrapingSupplier),
    (schemas.ScrapingSupplierUpdate, ScrapingSupplier),
    (schemas.ScraperConfigCreate, ScraperConfiguration),
    (schemas.ScraperConfigUpdate, ScraperConfiguration),
]


def _is_str(annotation):
    return annotation is str or str in get_args(annotation)


def _max_length(field):
    for item in field.metadata:
        limit = getattr(item, "max_length", None)
        if limit is not None:
            return limit
    return None


def _string_fields(schema: type[BaseModel], model):
    columns = model.__table__.columns
    for name, field in schema.model_fields.items():
        if name not in columns or not _is_str(field.annotation):
            continue
        column_type = columns[name].type
        if isinstance(column_type, String) and column_type.length:
            yield name, _max_length(field), column_type.length


@pytest.mark.parametrize(
    "schema, model", WRITE_SCHEMAS, ids=[s.__name__ for s, _ in WRITE_SCHEMAS]
)
def test_no_string_field_is_longer_than_its_column(schema, model):
    too_long = [
        f"{name}: schema {limit}, column {length}"
        for name, limit, length in _string_fields(schema, model)
        if limit is None or limit > length
    ]
    assert too_long == []


def test_the_sweep_sees_package_size():
    """Guard the guard: the sweep really pairs the field this issue is about."""
    pairs = {
        name: length
        for name, _, length in _string_fields(schemas.SupplierProductUpdate, SupplierProduct)
    }
    assert pairs["package_size"] == 50


def _product_body(supplier_id, **overrides):
    body = {
        "supplier_id": supplier_id,
        "product_url": "https://shop.example/test-hop",
        "name": "Test Hop",
        "package_size": "100g",
    }
    body.update(overrides)
    return body


def test_create_refuses_a_package_size_longer_than_the_column(client, db_session):
    supplier = _supplier(db_session)

    response = client.post(
        "/supplier-products", json=_product_body(supplier.id, package_size="x" * 51)
    )

    assert response.status_code == 422, response.text
    assert "package_size" in response.text
    db_session.expire_all()
    assert db_session.query(SupplierProduct).count() == 0


def test_create_keeps_a_package_size_of_exactly_50(client, db_session):
    supplier = _supplier(db_session)

    response = client.post(
        "/supplier-products", json=_product_body(supplier.id, package_size="x" * 50)
    )

    assert response.status_code == 200, response.text
    assert response.json()["package_size"] == "x" * 50


def test_update_refuses_a_package_size_longer_than_the_column(client, db_session):
    supplier = _supplier(db_session)
    created = client.post("/supplier-products", json=_product_body(supplier.id))
    assert created.status_code == 200, created.text
    product_id = created.json()["id"]

    response = client.put(
        f"/supplier-products/{product_id}", json={"package_size": "x" * 51}
    )

    assert response.status_code == 422, response.text
    db_session.expire_all()
    assert db_session.get(SupplierProduct, product_id).package_size == "100g"


# ---------------------------------------------------------------------------
# #595.4: the scraper-config PUT stores empty, never null
# ---------------------------------------------------------------------------

EMPTY_WHEN_NULL = {
    "include_categories": [],
    "exclude_categories": [],
    "request_headers": {},
    "pagination_config": {},
}


def _create_config(client, supplier_id):
    response = client.post(f"/suppliers/{supplier_id}/scraper-config", json={
        "supplier_id": supplier_id,
        "scraper_type": "generic",
        "base_url": "https://shop.example",
        "selectors": {"product_card": ".card"},
        "pagination_config": {"param": "page"},
        "request_headers": {"Accept-Language": "en"},
        "include_categories": ["malt"],
        "exclude_categories": ["gifts"],
    })
    assert response.status_code == 201, response.text


def test_scraper_config_put_stores_empty_for_explicit_nulls(client, db_session):
    supplier = _supplier(db_session)
    _create_config(client, supplier.id)

    response = client.put(
        f"/suppliers/{supplier.id}/scraper-config",
        json={field: None for field in EMPTY_WHEN_NULL},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    for field, empty in EMPTY_WHEN_NULL.items():
        assert body[field] == empty, field

    # What the row holds, not what the read schema makes of it: reads have
    # tolerated null since #591, so the answer alone cannot tell.
    db_session.expire_all()
    stored = db_session.query(ScraperConfiguration).one()
    for field, empty in EMPTY_WHEN_NULL.items():
        assert getattr(stored, field) == empty, field
    assert stored.selectors == {"product_card": ".card"}


def test_scraper_config_put_leaves_unsent_fields_alone(client, db_session):
    supplier = _supplier(db_session)
    _create_config(client, supplier.id)

    response = client.put(
        f"/suppliers/{supplier.id}/scraper-config",
        json={"include_categories": None},
    )

    assert response.status_code == 200, response.text
    db_session.expire_all()
    stored = db_session.query(ScraperConfiguration).one()
    assert stored.include_categories == []
    assert stored.exclude_categories == ["gifts"]
    assert stored.request_headers == {"Accept-Language": "en"}
    assert stored.pagination_config == {"param": "page"}
