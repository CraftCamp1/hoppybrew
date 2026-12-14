"""Past orders from invoices, and what the hobby costs (#688).

``POST /inventory/orders/import`` records one past order as received
shopping-list rows, with no stock movement; ``GET /inventory/spending`` totals
every ordered, shipped or received row. All fixtures are made up: the shops
are "Test ..." shops on example domains.
"""

from decimal import Decimal

import pytest

import config
from auth import get_password_hash
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier
from Database.Models.users import UserRole, Users
from modules import spending_service

PASSWORD = "pw-123456789"


def _supplier(db, name, website, country="SK", currency="EUR"):
    supplier = ScrapingSupplier(
        name=name, website_url=website, country_code=country, currency=currency
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return supplier


def _order(**over):
    body = {
        "supplier": "Test Malt Shop",
        "country": "SK",
        "order_ref": "T-1001",
        "invoice_refs": ["INV-1001"],
        "ordered_at": "2021-03-04",
        "delivered_at": "2021-03-08",
        "currency": "EUR",
        "vat_rate": 0.20,
        "prices_include_vat": True,
        "total_gross": "54.30",
        "status": "received",
        "notes": "Test order",
        "lines": [
            {"name": "Slad plzensky", "name_en": "Pilsner malt", "quantity": 5,
             "unit": "kg", "unit_price": "2.10", "line_total": "10.50",
             "category": "fermentable"},
            {"name": "Chmel Saaz", "name_en": "Saaz hops", "quantity": 100,
             "unit": "g", "line_total": "6.90", "category": "hop"},
            {"name": "Fermentor 30 l", "quantity": 1, "line_total": "29.90",
             "category": "equipment"},
            {"name": "Doprava", "name_en": "Shipping", "line_total": "4.90",
             "category": "shipping"},
            {"name": "Dobierka", "name_en": "Cash on delivery fee",
             "line_total": "3.10", "category": "fee"},
            {"name": "Zlava", "name_en": "Discount", "line_total": "-1.00",
             "category": "discount"},
        ],
    }
    body.update(over)
    return body


def _import(client, body=None, **params):
    return client.post("/inventory/orders/import", json=body or _order(), params=params)


def _rows(db, reference="T-1001"):
    db.expire_all()
    return (
        db.query(WantedItem)
        .filter(WantedItem.order_reference == reference)
        .order_by(WantedItem.id)
        .all()
    )


# ---------------------------------------------------------------------------
# import
# ---------------------------------------------------------------------------


def test_import_records_received_rows_without_stock(client, db_session):
    resp = _import(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["created"] is True
    assert body["supplier_created"] is True
    assert body["totals"] == {"gross_eur": 54.30, "ex_vat_eur": 45.25}

    rows = _rows(db_session)
    assert [r.category for r in rows] == [
        "fermentable", "hop", "equipment", "shipping", "fee", "discount"
    ]
    assert {r.status for r in rows} == {"received"}
    malt = rows[0]
    assert malt.custom_name == "Slad plzensky"
    assert "EN: Pilsner malt" in malt.notes and "INV-1001" in malt.notes
    assert malt.order_cost_gross == Decimal("10.50")
    assert malt.order_cost == Decimal("8.75")
    assert malt.vat_rate == Decimal("0.2")
    assert malt.currency == "EUR" and malt.original_cost_gross is None
    assert malt.ordered_at.date().isoformat() == "2021-03-04"
    assert malt.received_at.date().isoformat() == "2021-03-08"
    assert malt.received_quantity == 5 and malt.received_unit == "kg"
    # The discount counts against the order.
    assert rows[-1].order_cost_gross == Decimal("-1.00")
    # Nothing on the stock ledger.
    assert db_session.query(StockTransaction).count() == 0
    assert db_session.query(StockItem).count() == 0
    supplier = db_session.query(ScrapingSupplier).filter_by(name="Test Malt Shop").one()
    assert supplier.country_code == "SK" and supplier.is_active is False


def test_second_import_changes_nothing(client, db_session):
    first = _import(client).json()
    again = _import(client, _order(total_gross="99.00", lines=[
        {"name": "Something else", "line_total": "99.00", "category": "misc"}
    ]))
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["created"] is False
    assert [i["id"] for i in body["items"]] == [i["id"] for i in first["items"]]
    assert body["totals"] == first["totals"]
    assert len(_rows(db_session)) == 6
    assert db_session.query(ScrapingSupplier).filter_by(name="Test Malt Shop").count() == 1


def test_replace_stores_the_order_again(client, db_session):
    _import(client)
    resp = _import(
        client,
        _order(total_gross="12.00", lines=[
            {"name": "Kvasnice", "line_total": "12.00", "category": "yeast"}
        ]),
        replace="true",
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["replaced"] is True
    rows = _rows(db_session)
    assert [r.custom_name for r in rows] == ["Kvasnice"]
    assert rows[0].order_cost_gross == Decimal("12.00")


def test_replace_refused_when_the_order_put_stock_on_the_ledger(client, db_session):
    supplier = _supplier(db_session, "Test Hop Shop", "https://hops.example")
    item = client.post("/inventory/wanted", json={"custom_name": "Hops", "category": "hop"}).json()
    client.post(f"/inventory/wanted/{item['id']}/order",
                json={"supplier_id": supplier.id, "order_reference": "T-2000"})
    client.post(f"/inventory/wanted/{item['id']}/ship", json={})
    received = client.post(f"/inventory/wanted/{item['id']}/receive",
                           json={"received_quantity": 100, "unit": "g", "unit_cost": 0.1})
    assert received.status_code == 200, received.text

    resp = _import(client, _order(supplier_id=supplier.id, order_ref="T-2000"), replace="true")
    assert resp.status_code == 409, resp.text
    assert len(_rows(db_session, "T-2000")) == 1


def test_lines_that_do_not_add_up_are_refused(client, db_session):
    resp = _import(client, _order(total_gross="60.00"))
    assert resp.status_code == 422, resp.text
    assert "54.30" in resp.json()["detail"] and "60.00" in resp.json()["detail"]
    assert _rows(db_session) == []
    # The supplier it would have made is not left behind either.
    assert db_session.query(ScrapingSupplier).filter_by(name="Test Malt Shop").count() == 0


def test_a_cent_of_rounding_is_accepted(client, db_session):
    resp = _import(client, _order(total_gross="54.31"))
    assert resp.status_code == 201, resp.text
    # The total is what was paid: the cent goes to the largest line.
    assert resp.json()["totals"]["gross_eur"] == 54.31


def test_prices_without_vat_and_a_foreign_currency(client, db_session):
    _supplier(db_session, "Test Sor Bolt", "https://www.sorbolt.example", "HU", "HUF")
    body = _order(
        supplier="sorbolt.example", country=None, order_ref="HU-7",
        currency="HUF", vat_rate=27, prices_include_vat=False,
        total_gross="12700", total_eur="32.00",
        lines=[
            {"name": "Komlo", "line_total": "8000", "category": "hop"},
            {"name": "Szallitas", "line_total": "2000", "category": "shipping"},
        ],
    )
    resp = _import(client, body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["supplier_created"] is False
    rows = _rows(db_session, "HU-7")
    assert [r.original_cost_gross for r in rows] == [Decimal("10160.00"), Decimal("2540.00")]
    assert {r.currency for r in rows} == {"HUF"}
    assert {r.vat_rate for r in rows} == {Decimal("0.27")}
    assert sum(r.order_cost_gross for r in rows) == Decimal("32.00")
    assert rows[0].order_cost == (rows[0].order_cost_gross / Decimal("1.27")).quantize(Decimal("0.01"))
    assert resp.json()["totals"]["currency"] == "HUF"
    assert resp.json()["totals"]["gross_original"] == 12700.0


def test_foreign_currency_needs_the_eur_total(client):
    resp = _import(client, _order(currency="HUF"))
    assert resp.status_code == 422


def test_refunded_order_has_a_negative_refund_line(client, db_session):
    resp = _import(client, _order(status="refunded", refund_amount="29.90"))
    assert resp.status_code == 201, resp.text
    rows = _rows(db_session)
    refund = rows[-1]
    assert (refund.category, refund.custom_name) == ("refund", "Refund")
    assert refund.order_cost_gross == Decimal("-29.90")
    assert resp.json()["totals"]["gross_eur"] == 24.40


def test_cancelled_order_is_stored_but_not_spent(client, db_session):
    resp = _import(client, _order(status="cancelled"))
    assert resp.status_code == 201, resp.text
    assert {r.status for r in _rows(db_session)} == {"cancelled"}
    assert {r.received_at for r in _rows(db_session)} == {None}
    assert client.get("/inventory/spending").json()["all_time"]["gross"] == 0


def test_line_vat_rate_overrides_the_order_rate(client, db_session):
    body = _order(order_ref="BE-1", vat_rate="0.21", total_gross="18.10", lines=[
        {"name": "Hop", "line_total": "12.10", "category": "hop"},
        {"name": "Book", "line_total": "6.00", "vat_rate": 6, "category": "misc"},
    ])
    assert _import(client, body).status_code == 201
    rows = _rows(db_session, "BE-1")
    assert [r.vat_rate for r in rows] == [Decimal("0.21"), Decimal("0.06")]
    assert [r.order_cost for r in rows] == [Decimal("10.00"), Decimal("5.66")]


# ---------------------------------------------------------------------------
# suppliers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name, website",
    [
        ("Test Pivo z domu", None),          # spaces
        ("TEST PIVOZDOMU", None),            # case
        ("test pívozdómu", None),            # accents
        ("Something else", "pivozdomu.example"),  # the website's domain
        ("Something else", "https://www.pivozdomu.example/kontakt"),
    ],
)
def test_supplier_matched_not_duplicated(client, db_session, name, website):
    shop = _supplier(db_session, "Test Pivozdomu", "https://www.pivozdomu.example")
    resp = _import(client, _order(supplier=name, supplier_website=website))
    assert resp.status_code == 201, resp.text
    assert resp.json()["supplier_id"] == shop.id
    assert db_session.query(ScrapingSupplier).count() == 1


def test_supplier_matched_by_its_domain_name(db_session):
    shop = _supplier(db_session, "Test PZD", "https://pivozdomu.example")
    assert spending_service.find_supplier(db_session, "Pivo z domu", None).id == shop.id


def test_supplier_id_is_used_as_given(client, db_session):
    _supplier(db_session, "Test Malt Shop", "https://malt.example")
    other = _supplier(db_session, "Test Other", "https://other.example")
    resp = _import(client, _order(supplier_id=other.id))
    assert resp.json()["supplier_id"] == other.id
    assert _import(client, _order(supplier_id=99999)).status_code == 404


def test_unknown_supplier_without_country_is_refused(client, db_session):
    resp = _import(client, _order(country=None))
    assert resp.status_code == 422
    assert db_session.query(ScrapingSupplier).count() == 0


# ---------------------------------------------------------------------------
# auth
# ---------------------------------------------------------------------------


@pytest.fixture
def auth_enabled(monkeypatch):
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    yield


def _token(client, db, username, role):
    db.add(Users(username=username, email=f"{username}@example.com",
                 hashed_password=get_password_hash(PASSWORD), role=role, is_active=True))
    db.commit()
    resp = client.post("/auth/token", data={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_import_is_admin_only(client, db_session, auth_enabled):
    brewer = _token(client, db_session, "test-brewer", UserRole.brewer)
    admin = _token(client, db_session, "test-admin", UserRole.admin)
    url = "/inventory/orders/import"
    assert client.post(url, json=_order()).status_code == 401
    assert client.post(url, json=_order(), headers=brewer).status_code == 403
    assert _rows(db_session) == []
    assert client.post(url, json=_order(), headers=admin).status_code == 201
    # Any signed-in user reads the summary, as they read the orders.
    viewer = _token(client, db_session, "test-viewer", UserRole.viewer)
    assert client.get("/inventory/spending", headers=viewer).status_code == 200


# ---------------------------------------------------------------------------
# summary
# ---------------------------------------------------------------------------


def _legacy_row(db, supplier, cost, reference, status="received", category="hop",
                ordered="2026-11-02T10:00:00+00:00"):
    from datetime import datetime

    row = WantedItem(custom_name=f"Legacy {cost}", category=category, quantity=1,
                     status=status, order_reference=reference, order_cost=Decimal(cost),
                     ordered_from_supplier_id=supplier.id,
                     ordered_at=datetime.fromisoformat(ordered))
    db.add(row)
    db.commit()
    return row


def test_rows_from_before_the_change_keep_their_totals(client, db_session):
    """A row with no VAT rate is 20 %, EUR: the total is the old sum x 1.2."""
    shop = _supplier(db_session, "Test Malt Shop", "https://malt.example")
    costs = ["10.01", "3.33", "7.77", "0.10"]
    for i, cost in enumerate(costs):
        _legacy_row(db_session, shop, cost, f"OLD-{i % 2}")
    row = db_session.query(WantedItem).first()
    assert row.vat_rate is None and row.currency == "EUR"
    assert row.order_cost_gross is None and row.original_cost_gross is None

    ex_vat = sum(Decimal(c) for c in costs)
    summary = client.get("/inventory/spending").json()
    assert summary["all_time"]["ex_vat"] == float(ex_vat)
    assert summary["all_time"]["gross"] == float((ex_vat * Decimal("1.2")).quantize(Decimal("0.01")))
    assert summary["all_time"]["orders"] == 2
    # The rows answer as before, with the defaults alongside.
    listed = client.get("/inventory/wanted", params={"status": "received"}).json()
    assert {(r["vat_rate"], r["currency"], r["order_cost_gross"]) for r in listed} == {
        (None, "EUR", None)
    }


def test_summary_groups(client, db_session):
    _import(client)  # 2021, SK, 54.30
    _supplier(db_session, "Test Belgian Shop", "https://be.example", "BE")
    _import(client, _order(supplier="Test Belgian Shop", order_ref="BE-1", vat_rate=21,
                           ordered_at="2024-05-01", delivered_at=None,
                           total_gross="24.20", lines=[
                               {"name": "Bottles", "line_total": "24.20", "category": "packaging"},
                           ]))
    shop = db_session.query(ScrapingSupplier).filter_by(name="Test Malt Shop").one()
    # Ordered from the shopping list, not received yet: counted, and pending.
    _legacy_row(db_session, shop, "10.00", "NEW-1", status="ordered", category="yeast")
    # Not ordered, and not paid: not counted.
    _legacy_row(db_session, shop, "99.00", None, status="wanted")
    _legacy_row(db_session, shop, "99.00", "GONE", status="cancelled")

    s = client.get("/inventory/spending").json()
    assert s["all_time"]["gross"] == 54.30 + 24.20 + 12.00
    assert s["all_time"]["orders"] == 3
    assert s["pending"]["gross"] == 12.00 and s["pending"]["orders"] == 1
    assert {y["key"]: y["gross"] for y in s["by_year"]} == {
        "2021": 54.30, "2024": 24.20, "2026": 12.00
    }
    assert {c["key"]: c["gross"] for c in s["by_country"]} == {"SK": 66.30, "BE": 24.20}
    by_supplier = {e["label"]: e for e in s["by_supplier"]}
    assert by_supplier["Test Belgian Shop"]["country"] == "BE"
    assert by_supplier["Test Malt Shop"]["supplier_id"] == shop.id
    groups = {g["key"]: g["gross"] for g in s["by_group"]}
    assert groups == {
        "ingredients": 10.50 + 6.90 + 12.00,
        "equipment": 29.90,
        "packaging": 24.20,
        "shipping_fees": 8.00,
        "discounts": -1.00,
    }
    assert s["by_year"][0]["ex_vat"] == 45.25


def test_editing_the_cost_drops_the_stale_gross(client, db_session):
    item_id = _import(client).json()["items"][0]["id"]
    resp = client.put(f"/inventory/wanted/{item_id}", json={"order_cost": "9.00"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["order_cost_gross"] is None
    # The order's other fields can change without touching the money.
    other = _import(client).json()["items"][1]["id"]
    client.put(f"/inventory/wanted/{other}", json={"notes": "checked"})
    assert client.get(f"/inventory/wanted/{other}").json()["order_cost_gross"] == "6.90"


def test_a_slash_in_the_reference_is_stored_as_a_dash(client, db_session, tmp_path, monkeypatch):
    """Invoice files are attached by reference, and a '/' made that a 404 (#699)."""
    from api.endpoints import order_attachments

    monkeypatch.setattr(order_attachments, "UPLOAD_DIR", tmp_path)
    resp = _import(client, _order(order_ref="2021/0042"))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["order_reference"] == "2021-0042"
    assert any("2021/0042" in w for w in body["warnings"])
    rows = _rows(db_session, "2021-0042")
    assert len(rows) == 6
    assert "Order reference on the invoice: 2021/0042" in rows[0].notes
    # The same invoice again is the same order.
    again = _import(client, _order(order_ref="2021/0042"))
    assert again.status_code == 200 and again.json()["created"] is False
    upload = client.post(
        "/inventory/orders/2021-0042/attachments",
        files={"file": ("invoice.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text


def test_vat_per_line_with_no_order_rate(client, db_session):
    """One invoice charging 10 % and 20 %, priced without VAT, two cents off."""
    body = _order(
        order_ref="MIX-1", vat_rate=None, prices_include_vat=False,
        # 10.00 x 1.1 + 4.99 x 1.2 = 11.00 + 5.99 = 16.99; the invoice says 17.01.
        total_gross="17.01",
        lines=[
            {"name": "Book", "line_total": "10.00", "vat_rate": 10, "category": "misc"},
            {"name": "Hops", "line_total": "4.99", "vat_rate": 0.2, "category": "hop"},
        ],
    )
    resp = _import(client, body)
    assert resp.status_code == 201, resp.text
    rows = _rows(db_session, "MIX-1")
    assert [r.vat_rate for r in rows] == [Decimal("0.1"), Decimal("0.2")]
    # The invoice total is the truth: the two cents go to the largest line.
    assert sum(r.order_cost_gross for r in rows) == Decimal("17.01")
    assert resp.json()["totals"]["gross_eur"] == 17.01


def test_a_line_without_a_rate_needs_the_order_rate(client):
    body = _order(vat_rate=None)
    assert _import(client, body).status_code == 422


def test_a_refund_takes_the_lines_average_rate(client, db_session):
    body = _order(
        order_ref="REF-1", vat_rate=None, status="refunded", refund_amount="3.59",
        total_gross="17.00",
        lines=[
            {"name": "Book", "line_total": "11.00", "vat_rate": 0.1, "category": "misc"},
            {"name": "Hops", "line_total": "6.00", "vat_rate": 0.2, "category": "hop"},
        ],
    )
    resp = _import(client, body)
    assert resp.status_code == 201, resp.text
    refund = _rows(db_session, "REF-1")[-1]
    # 17.00 with VAT over 15.00 without: 13.33 %.
    assert refund.vat_rate == Decimal("0.1333")
    assert refund.order_cost_gross == Decimal("-3.59")
    assert resp.json()["totals"]["gross_eur"] == 13.41
