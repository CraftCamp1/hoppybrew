"""Deleting a supplier, or a supplier product, that has price history (#681).

``DELETE /suppliers/{id}`` was a 500 once any of the supplier's products had a
price record: the ORM set ``product_price_history.product_id`` to NULL, which
the column does not allow, and the page said "Error deleting supplier".

Price history cannot be re-scraped, so it is never deleted without being
asked for by name:

- ``GET /suppliers/{id}/delete-impact`` counts what a delete would take with
  it, for the confirmation to name;
- a delete that would take price records is a 409 that names them and offers
  deactivation, unless it carries ``delete_price_history=true``;
- with it, the supplier, its products, their price history and the scraper
  logs go together, and inventory items keep their stock but lose the link.

A supplier product follows the same rule.
"""

from decimal import Decimal

from fastapi.testclient import TestClient

from Database.Models.Suppliers.supplier import (
    ProductPriceHistory,
    ScraperLog,
    ScrapingSupplier,
    SupplierProduct,
)
from Database.Models.stock_ledger import StockItem
from Database.timestamps import utc_now
from main import app


def _lenient_client():
    """A client that answers a server error with the sanitized 500 rather
    than raising it into the test."""
    return TestClient(
        app, base_url="http://testserver/api", raise_server_exceptions=False)


def _supplier_with_history(db, *, name="Example Homebrew Shop", products=2, records_each=2):
    supplier = ScrapingSupplier(
        name=name, website_url="https://malt.example", country_code="SK")
    db.add(supplier)
    db.flush()
    for n in range(products):
        product = SupplierProduct(
            supplier_id=supplier.id, name=f"Malt {n}",
            product_url=f"https://malt.example/{name}/{n}", price=Decimal("10"))
        db.add(product)
        db.flush()
        for r in range(records_each):
            db.add(ProductPriceHistory(
                product_id=product.id, price=Decimal(10 + r), currency="EUR"))
    db.add(ScraperLog(supplier_id=supplier.id, started_at=utc_now(), status="success"))
    db.commit()
    return supplier.id


def _counts(db, supplier_id):
    db.expire_all()
    product_ids = [p.id for p in db.query(SupplierProduct).filter_by(supplier_id=supplier_id)]
    return {
        "supplier": db.query(ScrapingSupplier).filter_by(id=supplier_id).count(),
        "products": len(product_ids),
        "history": db.query(ProductPriceHistory).filter(
            ProductPriceHistory.product_id.in_(product_ids)).count() if product_ids else 0,
        "logs": db.query(ScraperLog).filter_by(supplier_id=supplier_id).count(),
    }


# ------------------------------------------------------------ delete impact


def test_delete_impact_counts_what_a_delete_takes(client, db_session):
    supplier_id = _supplier_with_history(db_session, products=3, records_each=2)
    product = db_session.query(SupplierProduct).filter_by(supplier_id=supplier_id).first()
    db_session.add(StockItem(name="Sack", category="fermentable", product_id=product.id, default_unit="g"))
    db_session.commit()

    resp = client.get(f"/suppliers/{supplier_id}/delete-impact")

    assert resp.status_code == 200
    assert resp.json() == {
        "supplier_id": supplier_id,
        "name": "Example Homebrew Shop",
        "is_active": True,
        "products": 3,
        "price_records": 6,
        "scraper_logs": 1,
        "stock_items": 1,
    }


def test_delete_impact_of_a_missing_supplier_is_a_404(client):
    resp = client.get("/suppliers/999/delete-impact")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Supplier 999 not found"


def test_delete_impact_writes_nothing(client, db_session):
    supplier_id = _supplier_with_history(db_session)
    before = _counts(db_session, supplier_id)
    client.get(f"/suppliers/{supplier_id}/delete-impact")
    assert _counts(db_session, supplier_id) == before


# ------------------------------------------------------------ supplier delete


def test_deleting_a_supplier_with_price_history_is_a_409_naming_it(db_session):
    supplier_id = _supplier_with_history(db_session, products=2, records_each=3)

    with _lenient_client() as lenient:
        resp = lenient.delete(f"/suppliers/{supplier_id}")

    assert resp.status_code == 409
    assert resp.json()["detail"] == (
        "Example Homebrew Shop has 2 products with 6 price records, which a delete would "
        "lose. Deactivate the supplier to keep them, or delete it together "
        "with its price history."
    )
    assert _counts(db_session, supplier_id) == {
        "supplier": 1, "products": 2, "history": 6, "logs": 1}


def test_a_confirmed_delete_takes_products_history_and_logs(client, db_session):
    supplier_id = _supplier_with_history(db_session, products=2, records_each=3)
    product = db_session.query(SupplierProduct).filter_by(supplier_id=supplier_id).first()
    item = StockItem(name="Sack", category="fermentable", product_id=product.id, default_unit="g")
    db_session.add(item)
    db_session.commit()
    item_id = item.id

    resp = client.delete(
        f"/suppliers/{supplier_id}", params={"delete_price_history": "true"})

    assert resp.status_code == 204
    assert _counts(db_session, supplier_id) == {
        "supplier": 0, "products": 0, "history": 0, "logs": 0}
    assert db_session.query(ProductPriceHistory).count() == 0
    # The inventory item and its stock stay; the catalog link is the
    # database's ON DELETE SET NULL (not enforced by the SQLite suite).
    assert db_session.get(StockItem, item_id) is not None


def test_a_supplier_without_price_history_deletes_as_before(client, db_session):
    supplier_id = _supplier_with_history(db_session, products=2, records_each=0)

    resp = client.delete(f"/suppliers/{supplier_id}")

    assert resp.status_code == 204
    assert _counts(db_session, supplier_id)["supplier"] == 0
    assert _counts(db_session, supplier_id)["products"] == 0


def test_the_confirmation_leaves_other_suppliers_history_alone(client, db_session):
    gone = _supplier_with_history(db_session, name="Gone", products=1, records_each=2)
    kept = _supplier_with_history(db_session, name="Kept", products=1, records_each=2)

    client.delete(f"/suppliers/{gone}", params={"delete_price_history": "true"})

    assert _counts(db_session, kept) == {
        "supplier": 1, "products": 1, "history": 2, "logs": 1}


def test_deactivating_keeps_products_and_history(client, db_session):
    supplier_id = _supplier_with_history(db_session)

    resp = client.put(f"/suppliers/{supplier_id}", json={"is_active": False})

    assert resp.status_code == 200
    assert resp.json()["is_active"] is False
    assert _counts(db_session, supplier_id) == {
        "supplier": 1, "products": 2, "history": 4, "logs": 1}


# ------------------------------------------------------------ product delete


def _product_with_history(db, records=2):
    supplier_id = _supplier_with_history(db, products=1, records_each=records)
    return db.query(SupplierProduct).filter_by(supplier_id=supplier_id).one().id


def test_deleting_a_product_with_price_history_is_a_409_naming_it(db_session):
    product_id = _product_with_history(db_session, records=3)

    with _lenient_client() as lenient:
        resp = lenient.delete(f"/supplier-products/{product_id}")

    assert resp.status_code == 409
    assert resp.json()["detail"] == (
        "Malt 0 has 3 price records, which a delete would lose. Open the "
        "product to delete it together with its price history."
    )
    db_session.expire_all()
    assert db_session.get(SupplierProduct, product_id) is not None
    assert db_session.query(ProductPriceHistory).filter_by(product_id=product_id).count() == 3


def test_a_confirmed_product_delete_takes_its_history(client, db_session):
    product_id = _product_with_history(db_session, records=3)

    resp = client.delete(
        f"/supplier-products/{product_id}", params={"delete_price_history": "true"})

    assert resp.status_code == 204
    db_session.expire_all()
    assert db_session.get(SupplierProduct, product_id) is None
    assert db_session.query(ProductPriceHistory).filter_by(product_id=product_id).count() == 0


def test_a_product_without_price_history_deletes_as_before(client, db_session):
    product_id = _product_with_history(db_session, records=0)

    resp = client.delete(f"/supplier-products/{product_id}")

    assert resp.status_code == 204
    db_session.expire_all()
    assert db_session.get(SupplierProduct, product_id) is None


def test_the_refusal_words_single_counts(db_session):
    supplier_id = _supplier_with_history(
        db_session, name="Other Example Shop", products=1, records_each=1)

    with _lenient_client() as lenient:
        resp = lenient.delete(f"/suppliers/{supplier_id}")

    assert resp.status_code == 409
    assert resp.json()["detail"].startswith(
        "Other Example Shop has 1 product with 1 price record, which a delete would lose.")
