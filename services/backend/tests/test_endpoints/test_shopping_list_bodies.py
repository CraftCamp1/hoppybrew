"""
The shopping list's order, ship, receive, add and edit, as the app sends them (#538).

The bodies below are the ones ``useInventoryLedger`` builds after the #538
fix, from the forms pages/inventory/shopping-list/index.vue,
shopping-list/[id].vue and orders/[ref].vue start from. Every optional field
left empty goes out as ``null``, never as ``""``.

The receive forms started with ``expiry_date: ""`` and ``manufacture_date:
""``, and the ship forms with ``expected_delivery: ""``. ``ReceiveOrder`` and
``MarkAsShipped`` declare these as ``Optional[date]``, which refuses an empty
string, so receiving without both dates, or shipping without a delivery date,
got a 422. A cleared cost field (``""``) was refused the same way.
"""

import pytest

from Database.Models.Suppliers import supplier as supplier_models


def _supplier(db_session):
    supplier = supplier_models.ScrapingSupplier(
        name="BrewShop", website_url="http://x", country_code="SK", currency="EUR"
    )
    db_session.add(supplier)
    db_session.commit()
    return supplier.id


def _wanted(client, **overrides):
    """The Add Item dialog's body for a custom item, empty fields as null."""
    body = {
        "custom_name": "Crystal 60",
        "product_id": None,
        "stock_item_id": None,
        "quantity": 2,
        "unit": "kg",
        "reason": None,
        "priority": "normal",
        "estimated_cost": None,
        "notes": None,
    }
    body.update(overrides)
    resp = client.post("/inventory/wanted", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _order_body(supplier_id, **overrides):
    body = {"supplier_id": supplier_id, "order_reference": None, "order_cost": None, "notes": None}
    body.update(overrides)
    return body


def _ship_body(**overrides):
    body = {"tracking_number": None, "expected_delivery": None, "notes": None}
    body.update(overrides)
    return body


def _receive_body(**overrides):
    body = {
        "received_quantity": 2,
        "unit": "kg",
        "unit_cost": 3.5,
        "lot_number": None,
        "expiry_date": None,
        "manufacture_date": None,
        "storage_location": None,
        "stock_item_name": "Crystal 60",
        "create_stock_item": True,
        "notes": None,
    }
    body.update(overrides)
    return body


# ---------------------------------------------------------------------------
# Add and edit
# ---------------------------------------------------------------------------
def test_adding_an_item_with_its_empty_fields_as_null_is_accepted(client):
    item = _wanted(client)
    assert item["custom_name"] == "Crystal 60"
    assert item["estimated_cost"] is None
    assert item["reason"] is None


def test_adding_an_item_with_an_empty_string_cost_is_refused(client):
    resp = client.post(
        "/inventory/wanted",
        json={"custom_name": "Crystal 60", "quantity": 2, "estimated_cost": ""},
    )
    assert resp.status_code == 422, resp.text


def test_an_edit_that_empties_fields_clears_them(client):
    item = _wanted(client, reason="For the stout", notes="Any brand", estimated_cost=12.5)
    resp = client.put(
        f"/inventory/wanted/{item['id']}",
        json={
            "quantity": 3,
            "unit": "kg",
            "priority": "normal",
            "reason": None,
            "notes": None,
            "estimated_cost": None,
        },
    )
    assert resp.status_code == 200, resp.text
    row = resp.json()
    assert row["quantity"] == 3
    assert row["reason"] is None
    assert row["notes"] is None
    assert row["estimated_cost"] is None


def test_an_order_edit_with_an_empty_delivery_date_is_accepted(client):
    item = _wanted(client)
    resp = client.put(
        f"/inventory/wanted/{item['id']}",
        json={"tracking_number": "TRK1", "expected_delivery": None},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["tracking_number"] == "TRK1"
    assert resp.json()["expected_delivery"] is None


def test_an_order_edit_with_an_empty_string_delivery_date_is_refused(client):
    item = _wanted(client)
    resp = client.put(f"/inventory/wanted/{item['id']}", json={"expected_delivery": ""})
    assert resp.status_code == 422, resp.text


# ---------------------------------------------------------------------------
# Order, ship, receive
# ---------------------------------------------------------------------------
def test_ordering_with_its_empty_fields_as_null_is_accepted(client, db_session):
    supplier_id = _supplier(db_session)
    item = _wanted(client)
    resp = client.post(f"/inventory/wanted/{item['id']}/order", json=_order_body(supplier_id))
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "ordered"
    assert resp.json()["order_cost"] is None


def test_ordering_with_an_empty_string_cost_is_refused(client, db_session):
    supplier_id = _supplier(db_session)
    item = _wanted(client)
    resp = client.post(
        f"/inventory/wanted/{item['id']}/order", json=_order_body(supplier_id, order_cost="")
    )
    assert resp.status_code == 422, resp.text


def test_shipping_without_a_delivery_date_is_accepted(client, db_session):
    item = _wanted(client)
    resp = client.post(f"/inventory/wanted/{item['id']}/ship", json=_ship_body())
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "shipped"
    assert resp.json()["expected_delivery"] is None


def test_shipping_with_a_delivery_date_keeps_it(client):
    item = _wanted(client)
    resp = client.post(
        f"/inventory/wanted/{item['id']}/ship",
        json=_ship_body(expected_delivery="2026-12-20", tracking_number="TRK1"),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["expected_delivery"] == "2026-12-20"


def test_shipping_with_an_empty_string_delivery_date_is_refused(client):
    """What the ship dialogs used to send."""
    item = _wanted(client)
    resp = client.post(
        f"/inventory/wanted/{item['id']}/ship", json=_ship_body(expected_delivery="")
    )
    assert resp.status_code == 422, resp.text


def test_receiving_without_dates_is_accepted_and_stocks_the_item(client):
    item = _wanted(client)
    resp = client.post(f"/inventory/wanted/{item['id']}/receive", json=_receive_body())
    assert resp.status_code == 200, resp.text
    stock_item_id = resp.json()["stock_item_id"]

    stock = client.get(f"/inventory/items/{stock_item_id}")
    assert stock.status_code == 200, stock.text
    assert stock.json()["current_stock"] == 2

    txns = client.get("/inventory/transactions", params={"stock_item_id": stock_item_id})
    row = txns.json()[0]
    assert row["expiry_date"] is None
    assert row["manufacture_date"] is None


def test_receiving_with_one_date_filled_in_keeps_it(client):
    item = _wanted(client)
    resp = client.post(
        f"/inventory/wanted/{item['id']}/receive",
        json=_receive_body(expiry_date="2027-06-30"),
    )
    assert resp.status_code == 200, resp.text
    txns = client.get(
        "/inventory/transactions", params={"stock_item_id": resp.json()["stock_item_id"]}
    )
    assert txns.json()[0]["expiry_date"] == "2027-06-30"


@pytest.mark.parametrize("field", ["expiry_date", "manufacture_date"])
def test_receiving_with_an_empty_string_date_is_refused(client, field):
    """What the receive dialogs used to send."""
    item = _wanted(client)
    resp = client.post(
        f"/inventory/wanted/{item['id']}/receive", json=_receive_body(**{field: ""})
    )
    assert resp.status_code == 422, resp.text
