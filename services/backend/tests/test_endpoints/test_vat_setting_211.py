"""The install's VAT rate as a setting (2.1.1).

Until 2.1.1 the app had a fixed 20 % default built in: the shopping list's
totals with VAT used it, and so did every ordered row with no ``vat_rate``.
Now it is ``vatRate`` in the install's preferences, blank by default, and an
order's rows keep their own rate. See ``modules/vat_setting.py``.
"""

from decimal import Decimal

import pytest

from Database.Models.app_settings import AppSettings
from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier
from modules import spending_service
from modules.vat_setting import (
    InvalidVatRate,
    install_vat_percent,
    parse_vat_percent,
)


def _supplier_id(db):
    supplier = ScrapingSupplier(
        name="Hop Shop", website_url="https://hop-shop.example",
        country_code="SK", currency="EUR",
    )
    db.add(supplier)
    db.commit()
    return supplier.id


def _wanted(client, name="Gypsum"):
    resp = client.post(
        "/inventory/wanted",
        json={"custom_name": name, "category": "misc", "quantity": 1},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def _order(client, db, item_id, cost="10.00"):
    resp = client.post(
        f"/inventory/wanted/{item_id}/order",
        json={"supplier_id": _supplier_id(db), "order_reference": "VAT-1", "order_cost": cost},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _old_order_row(db, status="received", cost="50.00"):
    """A row as an install before 2.1.1 recorded it: no rate of its own."""
    row = WantedItem(
        custom_name="Old malt", category="fermentable", quantity=1, unit="kg",
        status=status, order_reference="OLD-1", order_cost=Decimal(cost),
        vat_rate=None, currency="EUR",
    )
    db.add(row)
    db.commit()
    return row


# --- the setting -------------------------------------------------------------


def test_a_new_install_has_no_rate(client):
    assert client.get("/settings").json() == {}


def test_the_rate_is_stored_with_the_other_preferences(client):
    prefs = {"currency": "EUR", "vatRate": 21}
    assert client.put("/settings", json=prefs).status_code == 200
    assert client.get("/settings").json() == prefs
    # Cleared: stored as null, and stays null.
    client.put("/settings", json={"currency": "EUR", "vatRate": None})
    assert client.get("/settings").json() == {"currency": "EUR", "vatRate": None}


@pytest.mark.parametrize("bad", [-1, 101, "lots", True, [20]])
def test_a_rate_that_is_not_a_percentage_is_refused(client, bad):
    resp = client.put("/settings", json={"vatRate": bad})
    assert resp.status_code == 422, resp.text
    assert client.get("/settings").json() == {}


def test_parse_vat_percent():
    assert parse_vat_percent(None) is None
    assert parse_vat_percent("") is None
    assert parse_vat_percent(0) == Decimal("0")
    assert parse_vat_percent("7.7") == Decimal("7.7")
    with pytest.raises(InvalidVatRate):
        parse_vat_percent(False)


# --- an install that relied on the old 20 % -----------------------------------


def test_an_install_with_old_orders_reads_20_until_it_chooses(client, db_session):
    _old_order_row(db_session)
    assert client.get("/settings").json() == {"vatRate": 20}
    # Reading wrote nothing.
    assert db_session.get(AppSettings, 1) is None

    client.put("/settings", json={"vatRate": None})
    assert client.get("/settings").json() == {"vatRate": None}


def test_old_rows_keep_their_20_percent_whatever_the_setting(client, db_session):
    row = _old_order_row(db_session)
    before = spending_service.spending_summary(db_session)["all_time"]
    client.put("/settings", json={"vatRate": 7})
    after = spending_service.spending_summary(db_session)["all_time"]
    assert before == after
    assert spending_service.row_amounts(row) == (Decimal("50.00"), Decimal("60.0000"))


def test_an_old_order_marked_received_later_keeps_its_rate(client, db_session):
    row = _old_order_row(db_session, status="ordered")
    client.put("/settings", json={"vatRate": 7})
    resp = client.post(f"/inventory/wanted/{row.id}/ship", json={"tracking_number": "T"})
    assert resp.status_code == 200, resp.text
    db_session.refresh(row)
    assert row.vat_rate is None


def test_an_install_without_orders_has_no_rate(client, db_session):
    # Wishes on the list are not orders at the old rate.
    _wanted(client)
    assert install_vat_percent(db_session) is None


# --- a row leaving the list gets the install's rate -----------------------------


def test_an_order_gets_the_install_rate(client, db_session):
    client.put("/settings", json={"vatRate": 21})
    item = _order(client, db_session, _wanted(client))
    assert Decimal(str(item["vat_rate"])) == Decimal("0.21")


def test_an_order_with_no_rate_set_carries_no_vat(client, db_session):
    item = _order(client, db_session, _wanted(client))
    assert Decimal(str(item["vat_rate"])) == Decimal("0")
    row = db_session.get(WantedItem, item["id"])
    assert spending_service.row_amounts(row) == (Decimal("10.00"), Decimal("10.00"))


def test_an_upgraded_install_carries_on_at_20(client, db_session):
    _old_order_row(db_session)
    item = _order(client, db_session, _wanted(client))
    assert Decimal(str(item["vat_rate"])) == Decimal("0.2")


def test_a_later_setting_does_not_re_rate_an_order(client, db_session):
    client.put("/settings", json={"vatRate": 19})
    item = _order(client, db_session, _wanted(client))
    client.put("/settings", json={"vatRate": 25})
    row = db_session.get(WantedItem, item["id"])
    assert row.vat_rate == Decimal("0.19")


def test_an_imported_order_keeps_its_own_rate(client, db_session):
    """The demo orders are imported at 19 %; the setting does not touch them."""
    client.put("/settings", json={"vatRate": 21})
    resp = client.post(
        "/inventory/orders/import",
        json={
            "supplier_id": _supplier_id(db_session),
            "order_ref": "IMP-19",
            "ordered_at": "2026-11-21",
            "currency": "EUR",
            "vat_rate": 19,
            "prices_include_vat": True,
            "total_gross": "11.90",
            "lines": [{"name": "Pilsner malt", "line_total": "11.90", "category": "fermentable"}],
        },
    )
    assert resp.status_code in (200, 201), resp.text
    rows = db_session.query(WantedItem).filter(WantedItem.order_reference == "IMP-19").all()
    assert rows and all(r.vat_rate == Decimal("0.19") for r in rows)
