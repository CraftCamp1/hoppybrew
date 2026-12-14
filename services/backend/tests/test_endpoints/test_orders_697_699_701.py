"""Orders follow-ups (#699 and #701).

- #699: an order reference with a '/' broke that order's attachments: the
  server decodes ``%2F`` before routing, so ``/inventory/orders/A%2F1/...``
  was a 404. The attachment routes take the reference as a path that may
  hold a '/', and Mark as Ordered and Edit Order (``PUT /wanted/{id}``)
  store '/', '\\', '?', '#' and '%' as '-', as the import does.
- #701.2: a shipping, fee, discount or refund line is received without a
  stock item: ``POST /wanted/{id}/receive-without-stock``.
- #701.3: ``DELETE /wanted/{id}`` is refused only when a stock transaction
  references the row. Imported rows are received with no transaction, so
  they can be deleted; each row says ``on_stock_ledger``.

All fixtures are made up.
"""

import io
from decimal import Decimal
from urllib.parse import quote

import pytest

import api.endpoints.order_attachments as order_attachments_module
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(order_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _supplier(db, name="Test Order Shop"):
    supplier = ScrapingSupplier(
        name=name,
        website_url=f"https://{name.lower().replace(' ', '-')}.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return supplier


def _row(db, supplier, *, category="hop", status="ordered", reference="T-1",
         name="Test hop", cost="10.00"):
    row = WantedItem(
        custom_name=name,
        category=category,
        quantity=1,
        unit="pcs",
        status=status,
        order_reference=reference,
        ordered_from_supplier_id=supplier.id,
        order_cost=Decimal(cost),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _imported_order(client, **over):
    body = {
        "supplier": "Test Import Shop",
        "country": "SK",
        "order_ref": "IMP-1",
        "invoice_refs": ["INV-1"],
        "ordered_at": "2022-05-04",
        "delivered_at": "2022-05-08",
        "currency": "EUR",
        "vat_rate": 0.20,
        "prices_include_vat": True,
        "total_gross": "16.00",
        "status": "received",
        "lines": [
            {"name": "Test malt", "quantity": 5, "unit": "kg",
             "line_total": "12.00", "category": "fermentable"},
            {"name": "Shipping", "line_total": "4.00", "category": "shipping"},
        ],
    }
    body.update(over)
    resp = client.post("/inventory/orders/import", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# #699: attachments of any stored reference
# ---------------------------------------------------------------------------


def _upload(client, path_ref):
    return client.post(
        f"/inventory/orders/{path_ref}/attachments",
        files={"file": ("invoice.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")},
    )


@pytest.mark.parametrize("reference", ["ORD A/1", "2021/04/0042", "R?1#2%3", "a\\b"])
def test_attachments_of_a_reference_with_unsafe_characters(client, upload_dir, reference):
    encoded = quote(reference, safe="")

    upload = _upload(client, encoded)
    assert upload.status_code == 201, upload.text
    attachment = upload.json()
    assert attachment["order_reference"] == reference
    assert (upload_dir / attachment["file_path"]).exists()

    listing = client.get(f"/inventory/orders/{encoded}/attachments")
    assert listing.status_code == 200, listing.text
    assert [a["id"] for a in listing.json()] == [attachment["id"]]
    # The download link the API hands out works as given.
    download_url = listing.json()[0]["download_url"]
    assert download_url.startswith(f"/api/inventory/orders/{encoded}/attachments/")
    download = client.get(download_url.removeprefix("/api"))
    assert download.status_code == 200, download.text
    assert download.content == b"%PDF-1.4 test"

    delete = client.delete(f"/inventory/orders/{encoded}/attachments/{attachment['id']}")
    assert delete.status_code == 204
    assert client.get(f"/inventory/orders/{encoded}/attachments").json() == []


def test_a_slash_reference_does_not_see_another_orders_files(client, upload_dir):
    """"A/1" and "1" are two orders, and "A" a third."""
    assert _upload(client, quote("A/1", safe="")).status_code == 201
    assert _upload(client, "1").status_code == 201
    assert len(client.get("/inventory/orders/A%2F1/attachments").json()) == 1
    assert len(client.get("/inventory/orders/1/attachments").json()) == 1
    assert client.get("/inventory/orders/A/attachments").json() == []
    other = client.get("/inventory/orders/1/attachments").json()[0]["id"]
    # Not reachable through the other order's reference.
    assert client.get(f"/inventory/orders/A%2F1/attachments/{other}/download").status_code == 404
    assert client.delete(f"/inventory/orders/A%2F1/attachments/{other}").status_code == 404


def test_the_import_route_is_not_taken_for_a_reference(client, upload_dir):
    _imported_order(client)
    assert client.get("/inventory/orders/import/attachments").json() == []


# ---------------------------------------------------------------------------
# #699: Edit Order and Mark as Ordered store a safe reference
# ---------------------------------------------------------------------------


def test_edit_order_stores_unsafe_characters_as_dashes(client, db_session):
    row = _row(db_session, _supplier(db_session))
    resp = client.put(f"/inventory/wanted/{row.id}", json={"order_reference": "A/B\\C?D#E%F"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["order_reference"] == "A-B-C-D-E-F"


def test_mark_as_ordered_stores_unsafe_characters_as_dashes(client, db_session):
    supplier = _supplier(db_session)
    row = _row(db_session, supplier, status="wanted", reference=None)
    resp = client.post(
        f"/inventory/wanted/{row.id}/order",
        json={"supplier_id": supplier.id, "order_reference": "2026/12"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["order_reference"] == "2026-12"


def test_a_safe_reference_is_stored_as_given(client, db_session):
    row = _row(db_session, _supplier(db_session))
    resp = client.put(f"/inventory/wanted/{row.id}", json={"order_reference": "INV 24-021.270_b"})
    assert resp.json()["order_reference"] == "INV 24-021.270_b"


# ---------------------------------------------------------------------------
# #701.2: a shipping, fee or discount line received without stock
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("category", ["shipping", "fee", "discount", "refund"])
def test_a_non_stock_line_is_received_without_a_stock_item(client, db_session, category):
    row = _row(db_session, _supplier(db_session), category=category, status="shipped")
    resp = client.post(f"/inventory/wanted/{row.id}/receive-without-stock")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "received"
    assert body["received_at"] is not None
    assert body["received_quantity"] == 1 and body["received_unit"] == "pcs"
    assert body["stock_item_id"] is None
    assert body["on_stock_ledger"] is False
    assert db_session.query(StockItem).count() == 0
    assert db_session.query(StockTransaction).count() == 0


def test_an_ordered_fee_line_is_received_too(client, db_session):
    row = _row(db_session, _supplier(db_session), category="fee", status="ordered")
    assert client.post(f"/inventory/wanted/{row.id}/receive-without-stock").status_code == 200


def test_goods_are_not_received_without_stock(client, db_session):
    row = _row(db_session, _supplier(db_session), category="hop", status="shipped")
    resp = client.post(f"/inventory/wanted/{row.id}/receive-without-stock")
    assert resp.status_code == 422
    assert "Receive" in resp.json()["detail"]
    db_session.expire_all()
    assert db_session.get(WantedItem, row.id).status == "shipped"


def test_a_received_or_cancelled_line_is_not_received_again(client, db_session):
    supplier = _supplier(db_session)
    received = _row(db_session, supplier, category="shipping", status="received")
    cancelled = _row(db_session, supplier, category="shipping", status="cancelled")
    assert client.post(f"/inventory/wanted/{received.id}/receive-without-stock").status_code == 409
    assert client.post(f"/inventory/wanted/{cancelled.id}/receive-without-stock").status_code == 409


def test_receive_without_stock_of_a_missing_row_is_404(client):
    assert client.post("/inventory/wanted/987654/receive-without-stock").status_code == 404


# ---------------------------------------------------------------------------
# #701.3: delete when nothing on the stock ledger references the row
# ---------------------------------------------------------------------------


def test_an_imported_received_row_can_be_deleted(client, db_session):
    order = _imported_order(client)
    row_id = order["items"][0]["id"]
    assert client.get(f"/inventory/wanted/{row_id}").json()["on_stock_ledger"] is False

    resp = client.delete(f"/inventory/wanted/{row_id}")
    assert resp.status_code == 200, resp.text
    assert client.get(f"/inventory/wanted/{row_id}").status_code == 404


def test_a_row_received_into_stock_cannot_be_deleted(client, db_session):
    row = _row(db_session, _supplier(db_session), status="shipped")
    received = client.post(
        f"/inventory/wanted/{row.id}/receive",
        json={"received_quantity": 1, "unit": "pcs", "unit_cost": "10"},
    )
    assert received.status_code == 200, received.text
    assert received.json()["item"]["on_stock_ledger"] is True
    listed = client.get("/inventory/wanted", params={"status": "received"}).json()
    assert [r["on_stock_ledger"] for r in listed if r["id"] == row.id] == [True]

    resp = client.delete(f"/inventory/wanted/{row.id}")
    assert resp.status_code == 409
    assert "stock ledger" in resp.json()["detail"]
    db_session.expire_all()
    assert db_session.get(WantedItem, row.id) is not None


def test_a_line_received_without_stock_can_be_deleted(client, db_session):
    row = _row(db_session, _supplier(db_session), category="shipping", status="ordered")
    client.post(f"/inventory/wanted/{row.id}/receive-without-stock")
    assert client.delete(f"/inventory/wanted/{row.id}").status_code == 200


def test_receiving_without_stock_and_deleting_keep_the_other_totals(client, db_session):
    """The Spending totals move only by the line that was deleted."""
    order = _imported_order(client)
    _imported_order(client, order_ref="IMP-2", status="cancelled")
    before = client.get("/inventory/spending").json()
    assert before["all_time"]["gross"] == 16.0

    shipping = order["items"][1]["id"]
    assert client.delete(f"/inventory/wanted/{shipping}").status_code == 200
    after = client.get("/inventory/spending").json()
    assert after["all_time"]["gross"] == 12.0
