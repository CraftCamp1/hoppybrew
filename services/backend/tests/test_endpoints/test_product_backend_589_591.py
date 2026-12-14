"""Product and supplier backend fixes from #589 and #591.

- #591.1: Add to List on a product whose category is "malt" answered 500 from
  ``POST /inventory/wanted/from-product`` and still wrote the row, so a retry
  added it twice.
- #589.3: that route stored the product's pack unit with the number of packs,
  so one 100 g pack read "1 g".
- #591.2 / #589.5: ``import-csv`` stored ``product_data`` as JSON null and
  ``GET /supplier-products`` then answered 500 for every such row.
- #591.3: ``GET /suppliers/{id}/scraper-config`` answered 500 when a JSON
  list or mapping column was NULL.
- #589.4: ``POST /supplier-products`` dropped ``package_size_value`` and
  ``price_per_unit``.
"""

import io
from decimal import Decimal

import pytest
from sqlalchemy import text

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import (
    ScraperConfiguration,
    ScrapingSupplier,
    SupplierProduct,
)
from modules.wanted_item_cost import estimate_wanted_cost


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


def _product(db, *, category="malt", price=Decimal("9.90"), package_size="100g",
             package_unit="g", package_size_value=None, product_data=None, name="Test Malt"):
    supplier = _supplier(db)
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{name.lower().replace(' ', '-')}",
        name=name,
        category=category,
        price=price,
        package_size=package_size,
        package_unit=package_unit,
        package_size_value=package_size_value,
        product_data=product_data,
    )
    db.add(product)
    db.commit()
    return product


def _wanted_count(db):
    db.expire_all()
    return db.query(WantedItem).count()


# ---------------------------------------------------------------------------
# #591.1: a "malt" product goes on the list once, as a fermentable
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "product_category, expected",
    [
        ("malt", "fermentable"),
        ("Malts", "fermentable"),
        ("fermentable", "fermentable"),
        ("adjunct", "fermentable"),
        ("hops", "hop"),
        ("yeast", "yeast"),
        ("misc", "misc"),
        ("equipment", "equipment"),
        ("kegging", "other"),
        (None, "other"),
    ],
)
def test_from_product_maps_the_category(client, db_session, product_category, expected):
    product = _product(db_session, category=product_category)

    response = client.post(f"/inventory/wanted/from-product/{product.id}")

    assert response.status_code == 200, response.text
    assert response.json()["category"] == expected
    assert _wanted_count(db_session) == 1


def test_from_product_refuses_a_bad_priority_without_writing(client, db_session):
    """A value the response cannot carry is a 422, and nothing is stored."""
    product = _product(db_session)

    response = client.post(
        f"/inventory/wanted/from-product/{product.id}", params={"priority": "someday"}
    )

    assert response.status_code == 422, response.text
    assert _wanted_count(db_session) == 0


def test_from_product_refuses_a_zero_quantity_without_writing(client, db_session):
    product = _product(db_session)

    response = client.post(
        f"/inventory/wanted/from-product/{product.id}", params={"quantity": 0}
    )

    assert response.status_code == 422, response.text
    assert _wanted_count(db_session) == 0


# ---------------------------------------------------------------------------
# #589.3: the quantity is a number of packs, and the unit says so
# ---------------------------------------------------------------------------

def test_from_product_stores_packs_not_the_pack_unit(client, db_session):
    product = _product(db_session, category="hop", package_size="100g", package_unit="g")

    response = client.post(
        f"/inventory/wanted/from-product/{product.id}", params={"quantity": 2}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["quantity"], body["unit"]) == (2, "pkg")
    assert float(body["estimated_cost"]) == pytest.approx(19.80)
    # The shopping list's own fallback reads the row the same way.
    assert estimate_wanted_cost(product, body["quantity"], body["unit"]) == pytest.approx(19.80)


# ---------------------------------------------------------------------------
# #591.2 / #589.5: product_data is never stored as null, and a null reads as {}
# ---------------------------------------------------------------------------

def test_csv_import_stores_an_empty_product_data(client, db_session):
    supplier = _supplier(db_session)
    csv_text = "name,category,price,currency,url,sku\nTest Pils,malt,1.50,EUR,https://x.test/p,SKU1\n"

    response = client.post(
        f"/suppliers/{supplier.id}/import-csv",
        files={"file": ("products.csv", io.BytesIO(csv_text.encode()), "text/csv")},
    )

    assert response.status_code == 200, response.text
    db_session.expire_all()
    product = db_session.query(SupplierProduct).one()
    assert product.product_data == {}
    stored = db_session.execute(
        text("SELECT product_data FROM supplier_products WHERE id = :id"), {"id": product.id}
    ).scalar()
    assert stored not in (None, "null")

    listed = client.get("/supplier-products")
    assert listed.status_code == 200, listed.text
    assert listed.json()["products"][0]["product_data"] == {}


def test_csv_reimport_mends_a_null_product_data(client, db_session):
    product = _product(db_session, product_data=None, name="Test Pils")
    csv_text = f"name,url\nTest Pils,{product.product_url}\n"

    response = client.post(
        f"/suppliers/{product.supplier_id}/import-csv",
        files={"file": ("products.csv", io.BytesIO(csv_text.encode()), "text/csv")},
    )

    assert response.status_code == 200, response.text
    assert response.json()["updated"] == 1
    db_session.expire_all()
    assert db_session.get(SupplierProduct, product.id).product_data == {}


@pytest.mark.parametrize("stored_as", ["json_null", "sql_null"])
def test_products_with_null_product_data_still_list(client, db_session, stored_as):
    """Rows written before the fix (JSON null) or by hand (SQL NULL) read as {}."""
    product = _product(db_session, product_data=None)
    if stored_as == "sql_null":
        db_session.execute(
            text("UPDATE supplier_products SET product_data = NULL WHERE id = :id"),
            {"id": product.id},
        )
        db_session.commit()

    for path in (
        "/supplier-products",
        f"/supplier-products/{product.id}",
        f"/suppliers/{product.supplier_id}/products",
    ):
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
        body = response.json()
        row = body["products"][0] if isinstance(body, dict) and "products" in body else (
            body[0] if isinstance(body, list) else body
        )
        assert row["product_data"] == {}, path


# ---------------------------------------------------------------------------
# #591.3: a scraper configuration with NULL JSON columns still reads
# ---------------------------------------------------------------------------

def test_scraper_config_with_null_json_columns_reads(client, db_session):
    supplier = _supplier(db_session)
    db_session.add(ScraperConfiguration(
        supplier_id=supplier.id,
        scraper_type="generic",
        base_url="https://shop.example",
        selectors={"product_card": ".card"},
        pagination_config=None,
        request_headers=None,
        include_categories=None,
        exclude_categories=None,
    ))
    db_session.commit()

    response = client.get(f"/suppliers/{supplier.id}/scraper-config")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["request_headers"] == {}
    assert body["include_categories"] == []
    assert body["exclude_categories"] == []
    assert body["pagination_config"] == {}
    assert body["selectors"] == {"product_card": ".card"}


# ---------------------------------------------------------------------------
# #589.4: POST /supplier-products keeps every field it accepts
# ---------------------------------------------------------------------------

def test_create_product_keeps_package_size_value_and_price_per_unit(client, db_session):
    supplier = _supplier(db_session)

    response = client.post("/supplier-products", json={
        "supplier_id": supplier.id,
        "product_url": "https://shop.example/test-hop",
        "name": "Test Hop 100 g",
        "category": "hop",
        "price": "9.90",
        "package_size": "100g",
        "package_unit": "g",
        "package_size_value": "100",
        "price_per_unit": "0.099",
        "alpha_acid": "12.5",
        "harvest_year": 2025,
        "ebc_color": "3-4",
        "description": "A test hop.",
    })

    assert response.status_code == 200, response.text
    body = response.json()
    assert Decimal(str(body["package_size_value"])) == Decimal("100")
    assert Decimal(str(body["price_per_unit"])) == Decimal("0.099")
    db_session.expire_all()
    stored = db_session.query(SupplierProduct).one()
    assert stored.package_size_value == Decimal("100")
    assert stored.price_per_unit == Decimal("0.099")
    assert stored.alpha_acid == Decimal("12.5")
    assert stored.harvest_year == 2025
    assert stored.ebc_color == "3-4"
    assert stored.description == "A test hop."
