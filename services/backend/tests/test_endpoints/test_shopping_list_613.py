"""Shopping-list follow-ups (#613 items 1, 2, 4 and 6).

- #613.1: ``PUT /inventory/wanted/{id}``, ``/order`` and ``/ship`` answered
  with the bare row, so ``product_name``, ``supplier_name`` and the other
  linked names were null. They answer with the row as ``GET
  /inventory/wanted/{id}`` gives it.
- #613.2: receiving did not store the stock item it used or created on the
  shopping-list row, so the received row could not link to it.
- #613.4: changing the quantity, unit or product of a row left its stored
  estimate as it was. It is worked out again with
  ``modules.wanted_item_cost``'s rule, unless the same request sets an
  estimate of its own.
- #613.6: deleting a received row took it out of Orders and out of the order
  totals, while its purchase stayed on the stock ledger with the order link
  cleared. A received row cannot be deleted (409).
- #613.7: ``documents/guides/QUICK_START_DEPLOYMENT.md`` used ``/api/v1/...``;
  the API lives under ``/api``.
"""

import re
from decimal import Decimal
from pathlib import Path

import pytest

from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


def _supplier(db, name="Hop Shop"):
    supplier = ScrapingSupplier(
        name=name,
        website_url=f"https://{name.lower().replace(' ', '-')}.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier=None, *, name="Cascade 100 g", price=Decimal("9.90"),
             size="100g", unit="g", size_value=100):
    supplier = supplier or _supplier(db)
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{name.lower().replace(' ', '-')}",
        name=name,
        category="hops",
        price=price,
        package_size=size,
        package_unit=unit,
        package_size_value=size_value,
    )
    db.add(product)
    db.commit()
    return product


def _from_product(client, product, quantity=1):
    resp = client.post(
        f"/inventory/wanted/from-product/{product.id}?quantity={quantity}"
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _custom(client, **body):
    resp = client.post(
        "/inventory/wanted",
        json={"custom_name": "Gypsum", "category": "misc", "quantity": 1, **body},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _receive(client, item_id, **body):
    return client.post(
        f"/inventory/wanted/{item_id}/receive",
        json={"received_quantity": 100, "unit": "g", "unit_cost": 0.099, **body},
    )


# ---------------------------------------------------------------------------
# #613.1: the write answers carry the linked names
# ---------------------------------------------------------------------------


def test_put_answers_with_the_linked_names(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.put(f"/inventory/wanted/{wanted['id']}", json={"priority": "high"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["product_name"] == "Cascade 100 g"
    assert body["supplier_name"] == "Hop Shop"
    assert body["priority"] == "high"
    assert body == client.get(f"/inventory/wanted/{wanted['id']}").json()


def test_order_answers_with_the_linked_names(client, db_session):
    product = _product(db_session)
    other = _supplier(db_session, "Malt House")
    wanted = _from_product(client, product)

    resp = client.post(
        f"/inventory/wanted/{wanted['id']}/order",
        json={"supplier_id": other.id, "order_reference": "ORD-1"},
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["product_name"] == "Cascade 100 g"
    # The supplier it was ordered from, not the one it was listed with.
    assert body["supplier_name"] == "Malt House"
    assert body == client.get(f"/inventory/wanted/{wanted['id']}").json()


def test_ship_answers_with_the_linked_names(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.post(
        f"/inventory/wanted/{wanted['id']}/ship", json={"tracking_number": "TR-1"}
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["product_name"] == "Cascade 100 g"
    assert body["supplier_name"] == "Hop Shop"
    assert body["status"] == "shipped"
    assert body == client.get(f"/inventory/wanted/{wanted['id']}").json()


def test_a_stock_item_row_answers_with_its_stock_item_name(client, db_session):
    stock = StockItem(name="Irish moss", category="misc", default_unit="g")
    db_session.add(stock)
    db_session.commit()
    created = client.post(
        "/inventory/wanted", json={"stock_item_id": stock.id, "quantity": 50}
    )
    assert created.status_code == 200, created.text
    assert created.json()["stock_item_name"] == "Irish moss"

    resp = client.put(f"/inventory/wanted/{created.json()['id']}", json={"quantity": 60})

    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_item_name"] == "Irish moss"


# ---------------------------------------------------------------------------
# #613.2: receive stores the stock item on the row
# ---------------------------------------------------------------------------


def test_receive_links_the_stock_item_it_created(client):
    wanted = _custom(client)

    resp = _receive(client, wanted["id"], stock_item_name="Gypsum (salts)")

    assert resp.status_code == 200, resp.text
    answer = resp.json()
    row = client.get(f"/inventory/wanted/{wanted['id']}").json()
    assert row["stock_item_id"] == answer["stock_item_id"]
    assert row["stock_item_name"] == "Gypsum (salts)"
    # The answer carries the row as received, in the shape GET gives it.
    assert answer["item"] == row
    assert answer["item"]["status"] == "received"


def test_receive_answers_with_the_unit_it_was_received_in(client, db_session):
    """#613.5: two packs received as 200 g read 200 g, in the answer too."""
    product = _product(db_session)
    wanted = _from_product(client, product, quantity=2)

    resp = _receive(client, wanted["id"], received_quantity=200, unit="g")

    assert resp.status_code == 200, resp.text
    item = resp.json()["item"]
    assert (item["quantity"], item["unit"]) == (2, "pkg")
    assert (item["received_quantity"], item["received_unit"]) == (200, "g")
    assert item == client.get(f"/inventory/wanted/{wanted['id']}").json()


def test_receive_links_the_product_s_existing_stock_item(client, db_session):
    product = _product(db_session)
    stock = StockItem(
        name="Cascade", category="hop", default_unit="g", product_id=product.id
    )
    db_session.add(stock)
    db_session.commit()
    wanted = _from_product(client, product)

    resp = _receive(client, wanted["id"])

    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_item_id"] == stock.id
    db_session.expire_all()
    assert db_session.get(WantedItem, wanted["id"]).stock_item_id == stock.id


def test_receive_keeps_the_stock_item_a_row_already_named(client, db_session):
    stock = StockItem(name="Irish moss", category="misc", default_unit="g")
    db_session.add(stock)
    db_session.commit()
    wanted = client.post(
        "/inventory/wanted", json={"stock_item_id": stock.id, "quantity": 50}
    ).json()

    resp = _receive(client, wanted["id"])

    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_item_id"] == stock.id
    assert resp.json()["item"]["stock_item_id"] == stock.id


# ---------------------------------------------------------------------------
# #613.4: the estimate follows the quantity, unit and product
# ---------------------------------------------------------------------------


def _estimate(body):
    value = body["estimated_cost"]
    return None if value is None else Decimal(str(value))


def _stored_estimate(db, item_id):
    db.expire_all()
    return db.get(WantedItem, item_id).estimated_cost


def test_changing_the_quantity_recomputes_the_estimate(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)
    assert _estimate(wanted) == Decimal("9.90")

    resp = client.put(f"/inventory/wanted/{wanted['id']}", json={"quantity": 3})

    assert resp.status_code == 200, resp.text
    assert _estimate(resp.json()) == Decimal("29.70")
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("29.70")


def test_changing_the_unit_recomputes_the_estimate_in_pack_terms(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}", json={"quantity": 250, "unit": "g"}
    )

    assert resp.status_code == 200, resp.text
    # 250 g of a 100 g pack at 9.90 is two and a half packs.
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("24.75")


def test_the_item_page_s_save_echoing_the_old_estimate_still_recomputes(
    client, db_session
):
    """The page sends every field of its form, the estimate as it was too."""
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}",
        json={"quantity": 2, "unit": "pkg", "priority": "normal",
              "estimated_cost": 9.9},
    )

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("19.80")


def test_echoing_the_shown_fallback_estimate_still_recomputes(client, db_session):
    """No stored estimate: the page shows the list's fallback and sends it back."""
    product = _product(db_session)
    row = WantedItem(product_id=product.id, category="hop", quantity=1,
                     unit="pkg", estimated_cost=None)
    db_session.add(row)
    db_session.commit()
    shown = client.get(f"/inventory/wanted/{row.id}").json()["estimated_cost"]

    resp = client.put(
        f"/inventory/wanted/{row.id}", json={"quantity": 4, "estimated_cost": shown}
    )

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, row.id) == Decimal("39.60")


def test_an_estimate_set_in_the_same_request_is_kept(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}",
        json={"quantity": 3, "estimated_cost": 25},
    )

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("25")


def test_changing_the_product_recomputes_the_estimate(client, db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier)
    pricier = _product(db_session, supplier, name="Citra 100 g", price=Decimal("14.00"))
    wanted = _from_product(client, product, quantity=2)

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}", json={"product_id": pricier.id}
    )

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("28.00")
    assert resp.json()["product_name"] == "Citra 100 g"


def test_a_unit_the_pack_cannot_be_put_in_clears_the_estimate(client, db_session):
    """No number rather than the old one, now wrong (the module's rule)."""
    product = _product(db_session)
    wanted = _from_product(client, product)

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}", json={"quantity": 500, "unit": "ml"}
    )

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, wanted["id"]) is None
    assert resp.json()["estimated_cost"] is None


def test_other_fields_leave_the_estimate_alone(client, db_session):
    product = _product(db_session)
    wanted = _from_product(client, product)
    # A hand-set estimate that the rule would not give.
    client.put(f"/inventory/wanted/{wanted['id']}", json={"estimated_cost": 8})

    resp = client.put(
        f"/inventory/wanted/{wanted['id']}",
        json={"priority": "urgent", "notes": "Before Friday", "quantity": 1,
              "unit": "pkg"},
    )

    assert resp.status_code == 200, resp.text
    # Quantity and unit sent as they were: nothing to recompute.
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("8")


def test_a_row_without_a_product_keeps_its_estimate(client, db_session):
    wanted = _custom(client, estimated_cost=4.5)

    resp = client.put(f"/inventory/wanted/{wanted['id']}", json={"quantity": 3})

    assert resp.status_code == 200, resp.text
    assert _stored_estimate(db_session, wanted["id"]) == Decimal("4.50")


# ---------------------------------------------------------------------------
# #613.6: a received row stays in the order history
# ---------------------------------------------------------------------------


def test_a_received_row_cannot_be_deleted(client, db_session):
    wanted = _custom(client)
    client.post(
        f"/inventory/wanted/{wanted['id']}/order",
        json={"supplier_id": _supplier(db_session).id, "order_reference": "ORD-9"},
    )
    received = _receive(client, wanted["id"])
    assert received.status_code == 200, received.text

    resp = client.delete(f"/inventory/wanted/{wanted['id']}")

    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert "received" in detail and "stock ledger" in detail
    db_session.expire_all()
    assert db_session.get(WantedItem, wanted["id"]) is not None
    purchase = db_session.get(StockTransaction, received.json()["transaction_id"])
    assert purchase.order_id == wanted["id"]
    assert client.get(f"/inventory/wanted/{wanted['id']}").json()["status"] == "received"


@pytest.mark.parametrize("status", ["wanted", "ordered", "shipped", "cancelled"])
def test_a_row_not_received_can_still_be_deleted(client, db_session, status):
    wanted = _custom(client)
    # Forward through the order steps: the PUT only corrects a status (#624).
    if status in ("ordered", "shipped"):
        client.post(
            f"/inventory/wanted/{wanted['id']}/order",
            json={"supplier_id": _supplier(db_session).id},
        )
    if status == "shipped":
        client.post(f"/inventory/wanted/{wanted['id']}/ship", json={})
    if status == "cancelled":
        client.put(f"/inventory/wanted/{wanted['id']}", json={"status": status})
    assert client.get(f"/inventory/wanted/{wanted['id']}").json()["status"] == status

    resp = client.delete(f"/inventory/wanted/{wanted['id']}")

    assert resp.status_code == 200, resp.text
    db_session.expire_all()
    assert db_session.get(WantedItem, wanted["id"]) is None


# ---------------------------------------------------------------------------
# #613.7: the quick-start guide's API paths are the API's
# ---------------------------------------------------------------------------

_GUIDE = (
    Path(__file__).resolve().parents[4]
    / "documents" / "guides" / "QUICK_START_DEPLOYMENT.md"
)


def _guide_paths():
    """Each ``/api/...`` path the guide names, without its query string."""
    text = _GUIDE.read_text(encoding="utf-8")
    return sorted({m.split("?")[0] for m in re.findall(r"/api/[^\s\"'`)]+", text)})


def _route_pattern(template: str):
    parts = re.split(r"\{[^}]+\}", template)
    return re.compile("^" + r"[^/]+".join(re.escape(p) for p in parts) + "$")


@pytest.mark.skipif(not _GUIDE.exists(), reason="documents/ not in this checkout")
def test_every_api_path_in_the_quick_start_guide_is_a_route():
    from main import app

    routes = [_route_pattern(path) for path in app.openapi()["paths"]]
    paths = _guide_paths()

    assert paths, "the guide names no /api paths"
    missing = [p for p in paths if not any(r.match(p) for r in routes)]
    assert missing == []
