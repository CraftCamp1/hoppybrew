"""
Record Purchase, Record Usage and Adjust as Manage Inventory sends them (#538).

The bodies below are the ones ``useInventoryLedger`` builds after the #538
fix: every optional field the brewer left empty goes out as ``null``, never as
``""`` and never as ``0`` for an id.

- Record Purchase always failed with a 422: the dialog sent
  ``manufacture_date: ""`` (and ``expiry_date: ""``), which ``Optional[date]``
  refuses.
- Record Usage with the dialog's default Batch ID of 0 gave a 404 "Batch not
  found", although the field is labelled optional. The schema also required a
  batch, so an empty field could not be sent at all; a use without a batch is
  now stored without one.
"""

import pytest


def _make_item(client, name="Maris Otter", category="fermentable", unit="g"):
    resp = client.post(
        "/inventory/items",
        json={"name": name, "category": category, "default_unit": unit},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _stock_of(client, item_id):
    resp = client.get(f"/inventory/items/{item_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["current_stock"]


def _purchase_body(item_id, **overrides):
    body = {
        "stock_item_id": item_id,
        "quantity": 1000,
        "unit": "g",
        "unit_cost": 0.004,
        "currency": "EUR",
        "supplier_id": None,
        "supplier_name": None,
        "lot_number": None,
        "expiry_date": None,
        "manufacture_date": None,
        "order_id": None,
        "order_reference": None,
        # The dialog's date field: a calendar day, not a timestamp.
        "transaction_date": "2026-12-10",
        "notes": None,
    }
    body.update(overrides)
    return body


# ---------------------------------------------------------------------------
# Record Purchase
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("field", ["manufacture_date", "expiry_date"])
def test_a_purchase_with_an_empty_string_date_is_refused(client, field):
    """What the dialog used to send, and why Record Purchase always failed."""
    item = _make_item(client)
    resp = client.post(
        "/inventory/transactions/purchase",
        json=_purchase_body(item["id"], **{field: ""}),
    )
    assert resp.status_code == 422, resp.text


def test_a_purchase_with_its_empty_fields_sent_as_null_is_recorded(client):
    item = _make_item(client)
    resp = client.post("/inventory/transactions/purchase", json=_purchase_body(item["id"]))
    assert resp.status_code == 200, resp.text
    row = resp.json()
    assert row["transaction_type"] == "purchase"
    assert row["quantity"] == 1000
    assert row["expiry_date"] is None
    assert row["manufacture_date"] is None
    assert row["transaction_date"].startswith("2026-12-10")
    assert _stock_of(client, item["id"]) == 1000


def test_a_purchase_with_its_dates_filled_in_keeps_them(client):
    item = _make_item(client)
    resp = client.post(
        "/inventory/transactions/purchase",
        json=_purchase_body(
            item["id"], expiry_date="2027-06-30", manufacture_date="2026-11-01"
        ),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["expiry_date"] == "2027-06-30"
    assert resp.json()["manufacture_date"] == "2026-11-01"


def test_a_purchase_without_a_date_is_dated_now(client):
    item = _make_item(client)
    resp = client.post(
        "/inventory/transactions/purchase",
        json=_purchase_body(item["id"], transaction_date=None),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["transaction_date"]


# ---------------------------------------------------------------------------
# Record Usage
# ---------------------------------------------------------------------------
def _use(client, body):
    return client.post("/inventory/transactions/use", json=body)


def test_usage_without_a_batch_is_recorded(client):
    """Batch ID left empty (or at its default of 0) is sent as ``null``."""
    item = _make_item(client, name="Citra", category="hop")
    client.post(
        "/inventory/transactions/purchase", json=_purchase_body(item["id"], quantity=100)
    )

    resp = _use(
        client,
        {
            "stock_item_id": item["id"],
            "batch_id": None,
            "quantity": 30,
            "unit": "g",
            "lot_number": None,
            "notes": None,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["batch_id"] is None
    assert resp.json()["quantity"] == -30
    assert _stock_of(client, item["id"]) == 70


def test_usage_may_leave_the_batch_out_altogether(client):
    item = _make_item(client, name="Citra", category="hop")
    resp = _use(client, {"stock_item_id": item["id"], "quantity": 5, "unit": "g"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["batch_id"] is None


def test_usage_in_a_batch_is_still_linked_to_it(client, sample_batch):
    item = _make_item(client, name="Citra", category="hop")
    resp = _use(
        client,
        {
            "stock_item_id": item["id"],
            "batch_id": sample_batch["id"],
            "quantity": 5,
            "unit": "g",
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["batch_id"] == sample_batch["id"]


def test_usage_in_a_batch_that_does_not_exist_is_still_404(client):
    item = _make_item(client, name="Citra", category="hop")
    resp = _use(
        client,
        {"stock_item_id": item["id"], "batch_id": 999999, "quantity": 5, "unit": "g"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Adjust
# ---------------------------------------------------------------------------
def test_an_adjustment_with_its_empty_fields_sent_as_null_is_recorded(client):
    item = _make_item(client)
    resp = client.post(
        "/inventory/transactions/adjust",
        json={
            "stock_item_id": item["id"],
            "new_quantity": 250,
            "unit": "g",
            "reason": "Counted",
            "location": None,
            "notes": None,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["quantity"] == 250
    assert _stock_of(client, item["id"]) == 250
