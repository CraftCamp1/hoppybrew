"""Shopping-list follow-ups (#607 items 1 and 4).

- #607.1: the item page (``/inventory/shopping-list/{id}``) had no way to ask
  for one row. It read the list, which by default holds only the active rows
  (wanted, ordered, shipped), so the row it had just received was "not found".
  ``GET /inventory/wanted/{id}`` answers for a row in any status, with the same
  names and estimate the list gives it.
- #607.4: Match All takes its threshold as the query parameter
  ``auto_link_threshold``; that is now said where the API is documented.
"""

from decimal import Decimal

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from main import app


def _product(db, *, price=Decimal("9.90")):
    supplier = ScrapingSupplier(
        name="Hop Shop",
        website_url="https://shop.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url="https://shop.example/cascade-100g",
        name="Cascade 100 g",
        category="hops",
        price=price,
        package_size="100g",
        package_unit="g",
        package_size_value=100,
    )
    db.add(product)
    db.commit()
    return product


def _custom(client, **body):
    resp = client.post(
        "/inventory/wanted",
        json={"custom_name": "Gypsum", "category": "misc", "quantity": 1, **body},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# #607.1: one shopping-list row by id, whatever its status
# ---------------------------------------------------------------------------


def test_one_wanted_item_is_read_by_id(client):
    wanted = _custom(client, quantity=2, unit="kg", reason="Water salts")

    resp = client.get(f"/inventory/wanted/{wanted['id']}")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == wanted["id"]
    assert body["custom_name"] == "Gypsum"
    assert (body["quantity"], body["unit"], body["status"]) == (2, "kg", "wanted")
    assert body["reason"] == "Water salts"


def test_a_received_item_is_still_read_by_id(client):
    """The list leaves it out; the item page asks for it by id."""
    wanted = _custom(client)
    received = client.post(
        f"/inventory/wanted/{wanted['id']}/receive",
        json={"received_quantity": 500, "unit": "g", "unit_cost": 0.01},
    )
    assert received.status_code == 200, received.text
    assert client.get("/inventory/wanted").json() == []

    resp = client.get(f"/inventory/wanted/{wanted['id']}")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "received"
    assert body["received_quantity"] == 500
    assert body["received_at"] is not None


def test_a_cancelled_item_is_still_read_by_id(client):
    wanted = _custom(client)
    cancelled = client.put(
        f"/inventory/wanted/{wanted['id']}", json={"status": "cancelled"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert client.get("/inventory/wanted").json() == []

    resp = client.get(f"/inventory/wanted/{wanted['id']}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"


def test_one_wanted_item_carries_the_names_and_estimate_the_list_gives_it(
    client, db_session
):
    product = _product(db_session)
    row = WantedItem(
        product_id=product.id,
        ordered_from_supplier_id=product.supplier_id,
        category="hop",
        quantity=2,
        unit="pkg",
        # No estimate stored: the list falls back to the product's price.
        estimated_cost=None,
    )
    db_session.add(row)
    db_session.commit()

    one = client.get(f"/inventory/wanted/{row.id}")
    [listed] = client.get("/inventory/wanted").json()

    assert one.status_code == 200, one.text
    body = one.json()
    assert body["product_name"] == "Cascade 100 g"
    assert body["supplier_name"] == "Hop Shop"
    assert Decimal(str(body["estimated_cost"])) == Decimal("19.80")
    assert body == listed
    # Reading does not store the fallback.
    db_session.expire_all()
    assert db_session.get(WantedItem, row.id).estimated_cost is None


def test_an_unknown_wanted_item_is_a_404(client):
    resp = client.get("/inventory/wanted/987654")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Wanted item not found"


def test_reading_one_wanted_item_changes_nothing(client, db_session):
    wanted = _custom(client)
    db_session.expire_all()
    before = db_session.get(WantedItem, wanted["id"]).updated_at

    for _ in range(2):
        assert client.get(f"/inventory/wanted/{wanted['id']}").status_code == 200

    db_session.expire_all()
    assert db_session.get(WantedItem, wanted["id"]).updated_at == before
    assert db_session.query(WantedItem).count() == 1


# ---------------------------------------------------------------------------
# #607.4: where Match All's threshold goes
# ---------------------------------------------------------------------------


def _match_all_operation():
    return app.openapi()["paths"]["/api/suppliers/{supplier_id}/match-all"]["post"]


def test_match_all_documents_its_threshold_as_a_query_parameter():
    operation = _match_all_operation()
    [threshold] = [
        p for p in operation["parameters"] if p["name"] == "auto_link_threshold"
    ]

    assert threshold["in"] == "query"
    assert threshold["schema"]["default"] == 90.0
    assert "0" in threshold["description"] and "100" in threshold["description"]
    assert "query parameter" in operation["description"]
    assert "auto_link_threshold" in operation["description"]
    # The route reads no body: a threshold sent in one is not looked at.
    assert "requestBody" not in operation


# ---------------------------------------------------------------------------
# #607.4: a product Match All links reads "matched"
# ---------------------------------------------------------------------------


def _match_setup(db):
    from Database.Models.Ingredients.ingredient_library import LibraryHop

    db.add_all([LibraryHop(name="Cascade"), LibraryHop(name="Mosaic")])
    supplier = ScrapingSupplier(
        name="Match Shop",
        website_url="https://match.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    for index, name in enumerate(["Cascade", "Mosaic Cryo", "Mystery salt"]):
        db.add(
            SupplierProduct(
                supplier_id=supplier.id,
                product_url=f"https://match.example/{index}",
                name=name,
                category="hops",
                price=Decimal("5.00"),
            )
        )
    db.commit()
    return supplier


def _statuses(db, supplier):
    db.expire_all()
    return {
        p.name: (p.match_status, p.matched_item_id is not None)
        for p in db.query(SupplierProduct).filter_by(supplier_id=supplier.id)
    }


def test_match_all_marks_a_linked_product_matched(client, db_session):
    """#607.4: Match All linked a product (``matched_item_id``) but left its
    ``match_status`` at "pending", so the product dialog said Pending, the
    catalog's Matched tile said 0, and the linked product was still counted
    under Pending Review. A product it leaves for review or finds nothing
    for keeps its status, as before."""
    supplier = _match_setup(db_session)

    resp = client.post(f"/suppliers/{supplier.id}/match-all")
    assert resp.status_code == 200, resp.text
    assert resp.json()["auto_linked"] == 1
    assert _statuses(db_session, supplier) == {
        "Cascade": ("matched", True),
        "Mosaic Cryo": ("pending", False),
        "Mystery salt": ("pending", False),
    }

    resp = client.post(
        f"/suppliers/{supplier.id}/match-all", params={"auto_link_threshold": 65}
    )
    assert resp.json()["auto_linked"] == 1
    assert _statuses(db_session, supplier)["Mosaic Cryo"] == ("matched", True)


def test_matching_one_product_marks_it_matched_when_it_links(client, db_session):
    """#607.4: the one-product match route's auto-link had the same gap."""
    supplier = _match_setup(db_session)
    cascade = (
        db_session.query(SupplierProduct)
        .filter_by(supplier_id=supplier.id, name="Cascade")
        .one()
    )

    resp = client.post(f"/suppliers/{supplier.id}/products/{cascade.id}/match")
    assert resp.status_code == 200, resp.text
    assert resp.json()["auto_linked"] is True
    assert _statuses(db_session, supplier)["Cascade"] == ("matched", True)
