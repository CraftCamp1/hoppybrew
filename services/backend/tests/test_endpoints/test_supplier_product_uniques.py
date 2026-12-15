"""The supplier-product uniqueness rules, as the API answers them (#384).

``uq_sp_sid_extid`` and ``uq_sp_sid_url_noext`` (migration 0049) became real
database rules in release 4. The sweep that went with that release checked
every write path that can hit them:

* ``POST /supplier-products`` already upserts on the same two keys.
* ``Services/scraper_orchestrator._upsert_product`` matches on exactly the
  two predicates, so a re-scrape updates rather than inserts.
* ``modules.supplier_import`` (behind import-csv / import-json) upserts and
  its callers route failures through ``raise_for_db_write``.
* ``PUT /supplier-products/{id}`` did **not**: its body accepts
  ``product_url`` and ``external_product_id``, and its blanket
  ``except Exception`` answered 500. That is what these tests cover.
"""

from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct


def _supplier(db_session, name="Example Homebrew Shop"):
    supplier = ScrapingSupplier(
        name=name,
        website_url=f"https://{name.lower()}.example",
        country_code="NOR",
        currency="NOK",
    )
    db_session.add(supplier)
    db_session.commit()
    return supplier


def _product(db_session, supplier, url, external_id=None, name="Pale Malt"):
    # product_data is {} rather than NULL: the response model declares it a
    # dict, so a row with NULL there fails response validation on read.
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url=url,
        external_product_id=external_id,
        name=name,
        product_data={},
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    return product


def test_moving_a_product_onto_another_url_is_a_409(client, db_session):
    """uq_sp_sid_url_noext. Not a 500 - the caller picked the URL."""
    supplier = _supplier(db_session)
    _product(db_session, supplier, "https://shop.example.com/pilsner")
    mine = _product(
        db_session, supplier, "https://shop.example.com/munich", name="Munich"
    )

    response = client.put(
        f"/supplier-products/{mine.id}",
        json={"product_url": "https://shop.example.com/pilsner"},
    )
    assert response.status_code == 409, response.text
    assert "product URL or external product ID" in response.json()["detail"]

    db_session.expire_all()
    assert (
        db_session.query(SupplierProduct).filter_by(id=mine.id).one().product_url
        == "https://shop.example.com/munich"
    )


def test_taking_another_products_external_id_is_a_409(client, db_session):
    """uq_sp_sid_extid, the other half of the partial pair."""
    supplier = _supplier(db_session, name="Other Example Shop")
    _product(
        db_session, supplier, "https://other-shop.example.com/a", external_id="SKU-1"
    )
    mine = _product(
        db_session,
        supplier,
        "https://other-shop.example.com/b",
        external_id="SKU-2",
        name="Other",
    )

    response = client.put(
        f"/supplier-products/{mine.id}", json={"external_product_id": "SKU-1"}
    )
    assert response.status_code == 409, response.text

    db_session.expire_all()
    assert (
        db_session.query(SupplierProduct)
        .filter_by(id=mine.id)
        .one()
        .external_product_id
        == "SKU-2"
    )


def test_two_suppliers_may_use_the_same_url(client, db_session):
    """Both rules are scoped to the supplier, so this must still work."""
    first = _supplier(db_session, name="Alpha")
    second = _supplier(db_session, name="Beta")
    _product(db_session, first, "https://shared.example/malt")
    mine = _product(db_session, second, "https://beta.example/malt")

    response = client.put(
        f"/supplier-products/{mine.id}",
        json={"product_url": "https://shared.example/malt"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["product_url"] == "https://shared.example/malt"


def test_an_unrelated_update_still_succeeds(client, db_session):
    """The new 409 branch must not swallow ordinary updates."""
    supplier = _supplier(db_session, name="Gamma")
    product = _product(db_session, supplier, "https://gamma.example/hops")

    response = client.put(
        f"/supplier-products/{product.id}", json={"in_stock": False}
    )
    assert response.status_code == 200, response.text
    assert response.json()["in_stock"] is False


def test_posting_a_known_url_upserts_rather_than_conflicting(
    client, db_session
):
    """POST /supplier-products was already aligned with the rules.

    Asserted here so the sweep's conclusion is checked rather than claimed.
    """
    supplier = _supplier(db_session, name="Delta")
    existing = _product(db_session, supplier, "https://delta.example/malt")

    response = client.post(
        "/supplier-products",
        json={
            "supplier_id": supplier.id,
            "product_url": "https://delta.example/malt",
            "name": "Renamed by the scraper",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["id"] == existing.id
    assert response.json()["name"] == "Renamed by the scraper"
    assert db_session.query(SupplierProduct).count() == 1
