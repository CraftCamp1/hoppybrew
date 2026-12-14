"""Orders round 6 (#715.2, #722.1, #719.10).

- #715.2: Edit Order's rename (``POST /inventory/orders/rename``) moves the
  order's rows and its attachments -- the rows and the files -- to the new
  reference in one transaction. A failure part-way leaves everything where
  it was.
- #722.1: each shopping-list row carries the product it is linked to
  (``linked_product``), so the shopping list and the orders no longer look it
  up in the first 1000 products of the catalogue.
- #719.10: a row linked to a product and with no category of its own reads
  as the product's category, and is stored with it when created.

All fixtures are made up.
"""

import io
import os
from decimal import Decimal
from urllib.parse import quote

import pytest

import api.endpoints.order_attachments as order_attachments_module
from Database.Models.order_attachments import OrderAttachment
from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(order_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _supplier(db, name="Test Rename Shop"):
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


def _row(db, supplier, *, reference="OLD-1", name="Test hop", cost="10.00",
         status="ordered", category="hop", vat_rate=None, gross=None):
    row = WantedItem(
        custom_name=name,
        category=category,
        quantity=1,
        unit="pcs",
        status=status,
        order_reference=reference,
        ordered_from_supplier_id=supplier.id if supplier else None,
        order_cost=Decimal(cost),
        vat_rate=Decimal(vat_rate) if vat_rate else None,
        order_cost_gross=Decimal(gross) if gross else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _upload(client, reference, content=b"%PDF-1.4 test"):
    resp = client.post(
        f"/inventory/orders/{quote(reference, safe='')}/attachments",
        files={"file": ("invoice.pdf", io.BytesIO(content), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _rename(client, reference, supplier_id, new_reference):
    return client.post(
        "/inventory/orders/rename",
        json={"reference": reference, "supplier_id": supplier_id, "new_reference": new_reference},
    )


def _attachments(client, reference):
    resp = client.get(f"/inventory/orders/{quote(reference, safe='')}/attachments")
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# #715.2: a rename takes the attachments along
# ---------------------------------------------------------------------------


def test_rename_moves_rows_attachment_rows_and_files(client, db_session, upload_dir):
    shop = _supplier(db_session)
    rows = [_row(db_session, shop, name="Test hop"), _row(db_session, shop, name="Test malt")]
    first = _upload(client, "OLD-1", b"first")
    second = _upload(client, "OLD-1", b"second")

    resp = _rename(client, "OLD-1", shop.id, "NEW 2")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "order_reference": "NEW 2", "supplier_id": shop.id,
        "rows": 2, "attachments": 2, "attachments_kept": False,
    }

    db_session.expire_all()
    assert {r.order_reference for r in db_session.query(WantedItem).filter(
        WantedItem.id.in_([r.id for r in rows]))} == {"NEW 2"}
    assert _attachments(client, "OLD-1") == []
    moved = _attachments(client, "NEW 2")
    assert {a["id"] for a in moved} == {first["id"], second["id"]}
    # The files went with them, and download from the new reference.
    for attachment, content in ((first, b"first"), (second, b"second")):
        stored = db_session.get(OrderAttachment, attachment["id"])
        assert stored.file_path.startswith("orders/NEW_2/")
        assert (upload_dir / stored.file_path).read_bytes() == content
        assert not (upload_dir / attachment["file_path"]).exists()
        url = next(a["download_url"] for a in moved if a["id"] == attachment["id"])
        download = client.get(url.removeprefix("/api"))
        assert download.status_code == 200, download.text
        assert download.content == content
    # The old folder is tidied away once empty.
    assert not (upload_dir / "orders" / "OLD-1").exists()


def test_rename_stores_unsafe_characters_as_dashes(client, db_session, upload_dir):
    shop = _supplier(db_session)
    _row(db_session, shop)
    _upload(client, "OLD-1")
    resp = _rename(client, "OLD-1", shop.id, " 2026/07#1 ")
    assert resp.status_code == 200, resp.text
    assert resp.json()["order_reference"] == "2026-07-1"
    assert len(_attachments(client, "2026-07-1")) == 1


def test_rename_moves_only_that_suppliers_rows(client, db_session, upload_dir):
    """The order is (supplier, reference) (#701); the other shop's order with
    the same reference keeps its rows, and the files stay with the reference
    while it still has it (attachments have no supplier yet, #715.1)."""
    shop, other = _supplier(db_session), _supplier(db_session, "Test Other Shop")
    mine = _row(db_session, shop)
    theirs = _row(db_session, other)
    _upload(client, "OLD-1")

    resp = _rename(client, "OLD-1", shop.id, "NEW-1")
    assert resp.status_code == 200, resp.text
    assert resp.json()["attachments"] == 0
    assert resp.json()["attachments_kept"] is True

    db_session.expire_all()
    assert db_session.get(WantedItem, mine.id).order_reference == "NEW-1"
    assert db_session.get(WantedItem, theirs.id).order_reference == "OLD-1"
    assert len(_attachments(client, "OLD-1")) == 1


def test_rename_of_the_rows_with_no_supplier(client, db_session, upload_dir):
    shop = _supplier(db_session)
    loose = _row(db_session, None)
    supplied = _row(db_session, shop)

    resp = _rename(client, "OLD-1", None, "NEW-1")
    assert resp.status_code == 200, resp.text
    db_session.expire_all()
    assert db_session.get(WantedItem, loose.id).order_reference == "NEW-1"
    assert db_session.get(WantedItem, supplied.id).order_reference == "OLD-1"


def test_rename_into_an_order_that_has_files_keeps_both(client, db_session, upload_dir):
    shop = _supplier(db_session)
    _row(db_session, shop, reference="OLD-1")
    _row(db_session, shop, reference="NEW-1")
    _upload(client, "OLD-1", b"old")
    _upload(client, "NEW-1", b"new")
    assert _rename(client, "OLD-1", shop.id, "NEW-1").status_code == 200
    assert sorted(
        client.get(a["download_url"].removeprefix("/api")).content
        for a in _attachments(client, "NEW-1")
    ) == [b"new", b"old"]


def test_rename_refusals(client, db_session, upload_dir):
    shop = _supplier(db_session)
    _row(db_session, shop)
    assert _rename(client, "NOPE", shop.id, "NEW-1").status_code == 404
    assert _rename(client, "OLD-1", shop.id + 999, "NEW-1").status_code == 404
    assert _rename(client, "OLD-1", shop.id, "   ").status_code == 422
    # The supplier must be said, even when it is none.
    resp = client.post("/inventory/orders/rename", json={"reference": "OLD-1", "new_reference": "X"})
    assert resp.status_code == 422
    # The same reference changes nothing.
    same = _rename(client, "OLD-1", shop.id, "OLD-1")
    assert same.status_code == 200
    assert same.json()["attachments"] == 0


def test_a_failed_rename_leaves_rows_and_files_where_they_were(
    client, db_session, upload_dir, monkeypatch
):
    """The second file's move fails: the first is put back, and no row moved."""
    shop = _supplier(db_session)
    row = _row(db_session, shop)
    first = _upload(client, "OLD-1", b"first")
    second = _upload(client, "OLD-1", b"second")

    import modules.order_rename_service as service
    real_replace = os.replace
    calls = []

    def flaky_replace(src, dst):
        calls.append((src, dst))
        if len(calls) == 2:
            raise OSError("disk trouble")
        return real_replace(src, dst)

    monkeypatch.setattr(service.os, "replace", flaky_replace)
    with pytest.raises(OSError):
        client.post(
            "/inventory/orders/rename",
            json={"reference": "OLD-1", "supplier_id": shop.id, "new_reference": "NEW-1"},
        )
    monkeypatch.setattr(service.os, "replace", real_replace)

    db_session.expire_all()
    assert db_session.get(WantedItem, row.id).order_reference == "OLD-1"
    for attachment, content in ((first, b"first"), (second, b"second")):
        stored = db_session.get(OrderAttachment, attachment["id"])
        assert stored.order_reference == "OLD-1"
        assert stored.file_path == attachment["file_path"]
        assert (upload_dir / stored.file_path).read_bytes() == content
    assert _attachments(client, "NEW-1") == []


def test_a_failed_commit_puts_the_files_back(client, db_session, upload_dir, monkeypatch):
    import modules.order_rename_service as service

    shop = _supplier(db_session)
    row = _row(db_session, shop)
    attachment = _upload(client, "OLD-1", b"kept")

    def failing_commit():
        raise RuntimeError("commit refused")

    monkeypatch.setattr(db_session, "commit", failing_commit)
    with pytest.raises(RuntimeError):
        service.rename_order(
            db_session, reference="OLD-1", supplier_id=shop.id,
            new_reference="NEW-1", upload_dir=upload_dir,
        )

    db_session.expire_all()
    assert db_session.get(WantedItem, row.id).order_reference == "OLD-1"
    stored = db_session.get(OrderAttachment, attachment["id"])
    assert stored.order_reference == "OLD-1"
    assert stored.file_path == attachment["file_path"]
    assert (upload_dir / attachment["file_path"]).read_bytes() == b"kept"
    assert not list((upload_dir / "orders").glob("NEW-1/*"))


def test_rename_keeps_the_spending_totals_to_the_cent(client, db_session, upload_dir):
    shop = _supplier(db_session)
    _row(db_session, shop, cost="12.34", vat_rate="0.27", gross="15.67")
    _row(db_session, shop, cost="0.10")
    _row(db_session, shop, cost="99.99", status="received")
    before = client.get("/inventory/spending").json()
    assert _rename(client, "OLD-1", shop.id, "NEW-1").status_code == 200
    after = client.get("/inventory/spending").json()
    assert after["all_time"] == before["all_time"]
    assert after["pending"] == before["pending"]
    # 15.67 + 0.10 * 1.2 + 99.99 * 1.2 = 15.67 + 0.12 + 119.988 = 135.778
    assert after["all_time"]["gross"] == 135.78
    assert after["all_time"]["ex_vat"] == 112.43


# ---------------------------------------------------------------------------
# #722.1 and #719.10: the linked product on each row
# ---------------------------------------------------------------------------


def _product(db, supplier, *, name="Test Pils Malt", category="malt", price="3490",
             currency="HUF", image_local_path=None):
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{name.lower().replace(' ', '-')}",
        name=name,
        category=category,
        price=Decimal(price),
        currency=currency,
        package_size="5kg",
        package_unit="kg",
        package_size_value=Decimal("5"),
        image_url="https://shop.example/pils.jpg",
        image_local_path=image_local_path,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def test_rows_carry_their_linked_product(client, db_session):
    shop = _supplier(db_session)
    product = _product(db_session, shop, image_local_path="products/ab/abcdef.jpg")
    row = WantedItem(product_id=product.id, category="fermentable", quantity=1,
                     unit="pkg", status="wanted")
    db_session.add(row)
    db_session.commit()

    listed = next(i for i in client.get("/inventory/wanted").json() if i["id"] == row.id)
    assert listed["linked_product"] == {
        "id": product.id,
        "name": "Test Pils Malt",
        "category": "malt",
        "supplier_id": shop.id,
        "price": 3490.0,
        "currency": "HUF",
        "package_size": "5kg",
        "package_unit": "kg",
        "package_size_value": 5.0,
        "price_per_unit": None,
        "image_url": "https://shop.example/pils.jpg",
        "image_local_path": "products/ab/abcdef.jpg",
    }
    one = client.get(f"/inventory/wanted/{row.id}").json()
    assert one["linked_product"]["currency"] == "HUF"


def test_a_row_with_no_product_has_no_linked_product(client, db_session):
    resp = client.post("/inventory/wanted", json={"custom_name": "Test thing", "category": "misc"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["linked_product"] is None


def test_a_row_without_category_reads_as_its_products(client, db_session):
    """#719.10: it used to show "Other"."""
    shop = _supplier(db_session)
    hop = _product(db_session, shop, name="Test Saaz", category="Hops", currency="EUR", price="4.50")
    row = WantedItem(product_id=hop.id, category=None, quantity=1, unit="pkg", status="wanted")
    db_session.add(row)
    db_session.commit()

    assert client.get(f"/inventory/wanted/{row.id}").json()["category"] == "hop"
    # Shown, not stored: the row is left as it was.
    db_session.expire_all()
    assert db_session.get(WantedItem, row.id).category is None


def test_a_row_added_with_a_product_and_no_category_stores_the_products(client, db_session):
    shop = _supplier(db_session)
    yeast = _product(db_session, shop, name="Test Ale Yeast", category="yeast", currency="EUR", price="3.20")
    resp = client.post("/inventory/wanted", json={"product_id": yeast.id, "quantity": 1})
    assert resp.status_code == 200, resp.text
    assert resp.json()["category"] == "yeast"
    db_session.expire_all()
    assert db_session.get(WantedItem, resp.json()["id"]).category == "yeast"
    # A category that was given is kept.
    kept = client.post("/inventory/wanted", json={"product_id": yeast.id, "category": "misc"})
    assert kept.json()["category"] == "misc"
