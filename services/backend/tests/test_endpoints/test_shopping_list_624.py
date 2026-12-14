"""``PUT /inventory/wanted/{id}`` and the status (#624.1).

The PUT used to set any status, so an API client could put a received row
back to shipped, receive it a second time (twice the stock) or delete it.
The order steps (``/order``, ``/ship``, ``/receive``) are how a row moves
forward: they stamp the step's date and, for receive, write the purchase.
What the PUT still does with a status:

- the status the row has already (the item page may send it back);
- back a step among wanted, ordered and shipped: the order page's Revert.
  The date of each step taken back is cleared, so the row's history does not
  claim a shipment that was reverted;
- cancel a row that is not received, and put a cancelled row back to wanted.

Everything else is a 409 that changes nothing, nothing leaves received, and
a refused status is not half-applied with the other fields of the request.

And #624.4: the quick-start guide's curl examples sent no token, so with auth
on each one answered 401.
"""

import re
from pathlib import Path

import pytest

from Database.Models.stock_ledger import WantedItem


def _custom(client):
    resp = client.post(
        "/inventory/wanted",
        json={"custom_name": "Gypsum", "category": "misc", "quantity": 1},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _supplier_id(db):
    from Database.Models.Suppliers.supplier import ScrapingSupplier

    supplier = ScrapingSupplier(
        name="Hop Shop",
        website_url="https://hop-shop.example",
        country_code="SK",
        currency="EUR",
    )
    db.add(supplier)
    db.commit()
    return supplier.id


def _order(client, db, item_id):
    resp = client.post(
        f"/inventory/wanted/{item_id}/order",
        json={"supplier_id": _supplier_id(db), "order_reference": "ORD-624"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ship(client, item_id):
    resp = client.post(
        f"/inventory/wanted/{item_id}/ship",
        json={"tracking_number": "TRK", "expected_delivery": "2026-12-20"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _receive(client, item_id):
    resp = client.post(
        f"/inventory/wanted/{item_id}/receive",
        json={"received_quantity": 100, "unit": "g", "unit_cost": 0.1},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _put(client, item_id, **body):
    return client.put(f"/inventory/wanted/{item_id}", json=body)


# ---------------------------------------------------------------------------
# refused
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["wanted", "ordered", "shipped", "cancelled"])
def test_nothing_leaves_received(client, db_session, status):
    item = _custom(client)
    _receive(client, item["id"])

    resp = _put(client, item["id"], status=status)

    assert resp.status_code == 409, resp.text
    assert "received" in resp.json()["detail"]
    db_session.expire_all()
    assert db_session.get(WantedItem, item["id"]).status == "received"
    # So it cannot be received a second time either.
    again = client.post(
        f"/inventory/wanted/{item['id']}/receive",
        json={"received_quantity": 100, "unit": "g", "unit_cost": 0.1},
    )
    assert again.status_code == 409


@pytest.mark.parametrize(
    "start, status, step",
    [
        ("wanted", "ordered", "/order"),
        ("wanted", "shipped", "/ship"),
        ("ordered", "shipped", "/ship"),
        ("wanted", "received", "/receive"),
        ("ordered", "received", "/receive"),
        ("shipped", "received", "/receive"),
    ],
)
def test_a_step_forward_goes_through_its_own_route(
    client, db_session, start, status, step
):
    item = _custom(client)
    if start in ("ordered", "shipped"):
        _order(client, db_session, item["id"])
    if start == "shipped":
        _ship(client, item["id"])

    resp = _put(client, item["id"], status=status)

    assert resp.status_code == 409, resp.text
    assert step in resp.json()["detail"]
    db_session.expire_all()
    assert db_session.get(WantedItem, item["id"]).status == start


@pytest.mark.parametrize("status", ["ordered", "shipped", "received"])
def test_a_cancelled_row_only_goes_back_to_wanted(client, db_session, status):
    item = _custom(client)
    assert _put(client, item["id"], status="cancelled").status_code == 200

    resp = _put(client, item["id"], status=status)

    assert resp.status_code == 409, resp.text
    db_session.expire_all()
    assert db_session.get(WantedItem, item["id"]).status == "cancelled"


def test_a_refused_status_leaves_the_other_fields_alone(client, db_session):
    item = _custom(client)
    _receive(client, item["id"])

    resp = _put(client, item["id"], status="shipped", notes="changed")

    assert resp.status_code == 409, resp.text
    db_session.expire_all()
    assert db_session.get(WantedItem, item["id"]).notes is None


# ---------------------------------------------------------------------------
# allowed
# ---------------------------------------------------------------------------


def test_the_same_status_is_not_a_change(client, db_session):
    item = _custom(client)
    _receive(client, item["id"])

    resp = _put(client, item["id"], status="received", notes="kept in the cellar")

    assert resp.status_code == 200, resp.text
    assert resp.json()["notes"] == "kept in the cellar"


def test_revert_shipped_to_ordered_clears_the_shipped_date(client, db_session):
    item = _custom(client)
    _order(client, db_session, item["id"])
    _ship(client, item["id"])

    resp = _put(client, item["id"], status="ordered")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ordered"
    assert body["shipped_at"] is None
    assert body["ordered_at"] is not None
    # The order's details stay: the row is still part of that order.
    assert body["order_reference"] == "ORD-624"


def test_revert_ordered_to_wanted_clears_the_ordered_date(client, db_session):
    item = _custom(client)
    _order(client, db_session, item["id"])

    resp = _put(client, item["id"], status="wanted")

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "wanted"
    assert resp.json()["ordered_at"] is None


def test_shipped_straight_back_to_wanted(client, db_session):
    item = _custom(client)
    _order(client, db_session, item["id"])
    _ship(client, item["id"])

    resp = _put(client, item["id"], status="wanted")

    assert resp.status_code == 200, resp.text
    assert resp.json()["ordered_at"] is None
    assert resp.json()["shipped_at"] is None


@pytest.mark.parametrize("start", ["wanted", "ordered", "shipped"])
def test_a_row_not_received_can_be_cancelled_and_reopened(client, db_session, start):
    item = _custom(client)
    if start in ("ordered", "shipped"):
        _order(client, db_session, item["id"])
    if start == "shipped":
        _ship(client, item["id"])

    cancelled = _put(client, item["id"], status="cancelled")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    reopened = _put(client, item["id"], status="wanted")
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "wanted"
    assert reopened.json()["ordered_at"] is None
    assert reopened.json()["shipped_at"] is None


# ---------------------------------------------------------------------------
# #624.4: the quick-start guide's curl examples carry the token
# ---------------------------------------------------------------------------

_GUIDE = (
    Path(__file__).resolve().parents[4]
    / "documents" / "guides" / "QUICK_START_DEPLOYMENT.md"
)


def _api_curls():
    """Each curl command in the guide that calls the app's API, one line each."""
    text = _GUIDE.read_text(encoding="utf-8").replace("\\\n", " ")
    return [
        line.strip()
        for line in text.splitlines()
        if re.match(r"\s*(TOKEN=\$\()?curl\b", line) and "localhost:8000/api/" in line
    ]


@pytest.mark.skipif(not _GUIDE.exists(), reason="documents/ not in this checkout")
def test_every_api_curl_in_the_quick_start_guide_sends_the_token():
    curls = _api_curls()
    assert curls, "the guide has no API curl examples"

    sign_in = [c for c in curls if "/api/auth/token" in c]
    assert len(sign_in) == 1, sign_in
    assert "password=" in sign_in[0]

    unauthenticated = [
        c for c in curls
        if "/api/auth/token" not in c and '-H "$AUTH"' not in c
    ]
    assert unauthenticated == []
