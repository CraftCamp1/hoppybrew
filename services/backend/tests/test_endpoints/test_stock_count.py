"""A stock count (stock-take) is saved whole, against the ledger as it stands.

``POST /inventory/stock-count`` takes what was counted on the shelves and
writes one ``adjust_up`` / ``adjust_down`` per item whose count differs from
the ledger's on-hand quantity. What is held down here:

- the difference is against the ledger **at save time**, never a figure the
  client sends (an extra field is refused outright);
- an item whose count matches gets no transaction, and items left out of the
  request are not touched;
- the count is all or nothing: one bad line saves none of it;
- a viewer cannot save a count.
"""

from datetime import date, timedelta

import pytest

import config
from modules import stock_ledger_service
from auth import get_password_hash
from Database.Models.stock_ledger import StockTransaction
from Database.Models.users import Users, UserRole

PASSWORD = "pw12345678"


def _make_item(client, name="Pale Malt", category="fermentable", unit="kg", **extra):
    resp = client.post(
        "/inventory/items",
        json={"name": name, "category": category, "default_unit": unit, **extra},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _add_txn(client, item_id, qty, txn_type="purchase", unit="kg"):
    resp = client.post(
        "/inventory/transactions",
        json={
            "stock_item_id": item_id,
            "transaction_type": txn_type,
            "quantity": qty,
            "unit": unit,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _stocked(client, name, on_hand, unit="kg", category="fermentable"):
    """An item with ``on_hand`` in the ledger."""
    item = _make_item(client, name=name, unit=unit, category=category)
    if on_hand:
        _add_txn(client, item["id"], on_hand, unit=unit)
    return item


def _on_hand(client, item_id):
    resp = client.get(f"/inventory/items/{item_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["current_stock"]


def _count(client, lines, **body):
    return client.post(
        "/inventory/stock-count",
        json={
            "items": [
                {"stock_item_id": item_id, "counted_quantity": qty}
                for item_id, qty in lines
            ],
            **body,
        },
    )


def _adjustments(db_session, item_id=None):
    query = db_session.query(StockTransaction).filter(
        StockTransaction.transaction_type.in_(["adjust_up", "adjust_down"])
    )
    if item_id is not None:
        query = query.filter(StockTransaction.stock_item_id == item_id)
    return query.order_by(StockTransaction.id).all()


# ---------------------------------------------------------------------------
# Up, down, equal
# ---------------------------------------------------------------------------


def test_counting_less_than_the_ledger_writes_one_adjust_down(client, db_session):
    item = _stocked(client, "Munich", 2.2)

    resp = _count(client, [(item["id"], 1.2)], count_date="2026-12-08")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["count_date"] == "2026-12-08"
    assert (body["counted"], body["adjusted"], body["unchanged"]) == (1, 1, 0)
    line = body["items"][0]
    assert line["stock_item_id"] == item["id"]
    assert line["name"] == "Munich"
    assert line["unit"] == "kg"
    assert line["previous_quantity"] == 2.2
    assert line["counted_quantity"] == 1.2
    # 1.2 - 2.2 is -1.0000000000000002 in floating point; the ledger gets -1.
    assert line["difference"] == -1.0
    assert line["transaction_type"] == "adjust_down"

    rows = _adjustments(db_session, item["id"])
    assert len(rows) == 1
    assert rows[0].id == line["transaction_id"]
    assert rows[0].transaction_type == "adjust_down"
    assert rows[0].quantity == -1.0
    assert rows[0].unit == "kg"
    assert rows[0].notes == "Stock count 2026-12-08: counted 1.2 kg, ledger said 2.2 kg"
    assert _on_hand(client, item["id"]) == pytest.approx(1.2)


def test_counting_more_than_the_ledger_writes_one_adjust_up(client, db_session):
    item = _stocked(client, "Cascade", 36, unit="g", category="hop")

    resp = _count(client, [(item["id"], 50)], note="  found a bag in the freezer ")
    assert resp.status_code == 200, resp.text
    line = resp.json()["items"][0]
    assert line["difference"] == 14
    assert line["transaction_type"] == "adjust_up"

    rows = _adjustments(db_session, item["id"])
    assert len(rows) == 1
    assert rows[0].quantity == 14
    assert rows[0].unit == "g"
    today = date.today().isoformat()
    assert rows[0].notes == (
        f"Stock count {today}: counted 50 g, ledger said 36 g. "
        "found a bag in the freezer"
    )
    assert rows[0].transaction_date.date() == date.today()
    assert _on_hand(client, item["id"]) == 50


def test_a_count_that_matches_the_ledger_writes_nothing(client, db_session):
    item = _stocked(client, "Pilsner", 10.8)

    resp = _count(client, [(item["id"], 10.8)])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["counted"], body["adjusted"], body["unchanged"]) == (1, 0, 1)
    line = body["items"][0]
    assert line["difference"] == 0
    assert line["transaction_type"] is None
    assert line["transaction_id"] is None
    assert _adjustments(db_session) == []


def test_float_noise_in_the_ledger_is_not_a_difference(client, db_session):
    """0.1 + 0.2 is 0.30000000000000004 on hand; counting 0.3 changes nothing."""
    item = _make_item(client, name="Crystal")
    _add_txn(client, item["id"], 0.1)
    _add_txn(client, item["id"], 0.2)

    resp = _count(client, [(item["id"], 0.3)])
    assert resp.status_code == 200, resp.text
    assert resp.json()["adjusted"] == 0
    assert _adjustments(db_session) == []


def test_none_left_takes_the_item_to_zero(client, db_session):
    item = _stocked(client, "Wheat", 0.2)

    resp = _count(client, [(item["id"], 0)])
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"][0]["transaction_type"] == "adjust_down"
    assert _on_hand(client, item["id"]) == pytest.approx(0)


def test_a_negative_ledger_balance_is_corrected_upwards(client, db_session):
    """More was recorded as used than was ever bought; the shelf says 20 g."""
    item = _make_item(client, name="Saaz", category="hop", unit="g")
    _add_txn(client, item["id"], -130, txn_type="use", unit="g")

    resp = _count(client, [(item["id"], 20)])
    assert resp.status_code == 200, resp.text
    line = resp.json()["items"][0]
    assert line["previous_quantity"] == -130
    assert line["difference"] == 150
    assert line["transaction_type"] == "adjust_up"
    assert _on_hand(client, item["id"]) == 20


def test_a_mixed_count_adjusts_only_what_differs_and_only_what_was_counted(
    client, db_session
):
    down = _stocked(client, "Down", 5)
    up = _stocked(client, "Up", 1)
    same = _stocked(client, "Same", 3)
    untouched = _stocked(client, "Untouched", 7)

    resp = _count(client, [(down["id"], 4), (up["id"], 2.5), (same["id"], 3)])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["counted"], body["adjusted"], body["unchanged"]) == (3, 2, 1)
    # In the order they were sent.
    assert [line["stock_item_id"] for line in body["items"]] == [
        down["id"], up["id"], same["id"]
    ]
    assert [line["transaction_type"] for line in body["items"]] == [
        "adjust_down", "adjust_up", None
    ]

    rows = _adjustments(db_session)
    assert {(row.stock_item_id, row.quantity) for row in rows} == {
        (down["id"], -1), (up["id"], 1.5)
    }
    assert _on_hand(client, untouched["id"]) == 7


def test_the_difference_is_against_the_ledger_at_save_time(client, db_session):
    """A purchase lands between loading the page and saving the count."""
    item = _stocked(client, "Vienna", 2)
    _add_txn(client, item["id"], 3)  # the page still shows 2

    resp = _count(client, [(item["id"], 4)])
    assert resp.status_code == 200, resp.text
    line = resp.json()["items"][0]
    assert line["previous_quantity"] == 5
    assert line["difference"] == -1
    assert _on_hand(client, item["id"]) == 4


def test_saving_the_same_count_twice_adjusts_once(client, db_session):
    item = _stocked(client, "Rye", 2)

    assert _count(client, [(item["id"], 1.5)]).status_code == 200
    again = _count(client, [(item["id"], 1.5)])
    assert again.status_code == 200, again.text
    assert again.json()["adjusted"] == 0
    assert len(_adjustments(db_session, item["id"])) == 1


def test_a_count_dated_in_the_past_dates_its_adjustments(client, db_session):
    item = _stocked(client, "Oats", 2)
    counted_on = date.today() - timedelta(days=3)

    resp = _count(client, [(item["id"], 1)], count_date=counted_on.isoformat())
    assert resp.status_code == 200, resp.text
    assert resp.json()["count_date"] == counted_on.isoformat()
    row = _adjustments(db_session, item["id"])[0]
    assert row.transaction_date.date() == counted_on
    assert row.notes.startswith(f"Stock count {counted_on.isoformat()}: ")
    assert _on_hand(client, item["id"]) == 1


# ---------------------------------------------------------------------------
# All or nothing
# ---------------------------------------------------------------------------


def test_an_unknown_item_saves_none_of_the_count(client, db_session):
    item = _stocked(client, "Amber", 2)

    resp = _count(client, [(item["id"], 1), (999999, 5)])
    assert resp.status_code == 404
    assert "999999" in resp.json()["detail"]
    assert "Nothing was saved" in resp.json()["detail"]
    assert _adjustments(db_session) == []
    assert _on_hand(client, item["id"]) == 2


def test_an_inactive_item_saves_none_of_the_count(client, db_session):
    item = _stocked(client, "Amber", 2)
    retired = _stocked(client, "Retired Malt", 1)
    resp = client.put(f"/inventory/items/{retired['id']}", json={"is_active": False})
    assert resp.status_code == 200, resp.text

    resp = _count(client, [(item["id"], 1), (retired["id"], 0)])
    assert resp.status_code == 422
    assert "Retired Malt" in resp.json()["detail"]
    assert _adjustments(db_session) == []
    assert _on_hand(client, item["id"]) == 2
    assert _on_hand(client, retired["id"]) == 1


def test_a_failure_halfway_through_rolls_back_what_was_already_written(
    client, db_session, monkeypatch
):
    """Not just validated up front: a write that fails late undoes the early ones."""
    first = _stocked(client, "First", 2)
    second = _stocked(client, "Second", 2)

    real = stock_ledger_service._count_number
    calls = []

    def fails_on_the_second_item(value):
        calls.append(value)
        # Two numbers go into each note; the third call is the second item.
        if len(calls) == 3:
            raise RuntimeError("the database went away")
        return real(value)

    monkeypatch.setattr(stock_ledger_service, "_count_number", fails_on_the_second_item)

    with pytest.raises(RuntimeError):
        _count(client, [(first["id"], 1), (second["id"], 1)])

    assert len(calls) == 3  # the first item's adjustment had been added
    db_session.expire_all()
    assert _adjustments(db_session) == []
    assert _on_hand(client, first["id"]) == 2
    assert _on_hand(client, second["id"]) == 2


# ---------------------------------------------------------------------------
# Refused input
# ---------------------------------------------------------------------------


def test_a_negative_count_is_refused(client, db_session):
    item = _stocked(client, "Amber", 2)
    other = _stocked(client, "Other", 2)

    resp = _count(client, [(other["id"], 1), (item["id"], -0.5)])
    assert resp.status_code == 422
    error = resp.json()["detail"][0]
    assert error["loc"] == ["body", "items", 1, "counted_quantity"]
    assert "greater than or equal to 0" in error["msg"]
    assert _adjustments(db_session) == []


def test_the_same_item_twice_is_refused(client, db_session):
    item = _stocked(client, "Amber", 2)

    resp = _count(client, [(item["id"], 1), (item["id"], 1.5)])
    assert resp.status_code == 422
    message = resp.json()["detail"][0]["msg"]
    assert "only once" in message
    assert str(item["id"]) in message
    assert _adjustments(db_session) == []


@pytest.mark.parametrize(
    "extra",
    [
        {"items": [{"stock_item_id": 1, "counted_quantity": 1, "previous_quantity": 9}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": 1, "unit": "g"}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": 1}], "reason": "count"},
    ],
    ids=["previous_quantity on a line", "unit on a line", "unknown key on the count"],
)
def test_an_unknown_field_is_refused(client, db_session, extra):
    item = _stocked(client, "Amber", 2)
    extra["items"][0]["stock_item_id"] = item["id"]

    resp = client.post("/inventory/stock-count", json=extra)
    assert resp.status_code == 422
    assert any(error["type"] == "extra_forbidden" for error in resp.json()["detail"])
    assert _adjustments(db_session) == []
    assert _on_hand(client, item["id"]) == 2


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"items": []},
        {"items": [{"stock_item_id": 1}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": "lots"}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": True}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": "nan"}]},
        {"items": [{"stock_item_id": 1, "counted_quantity": 1}], "count_date": "soon"},
    ],
    ids=["empty body", "no items", "no quantity", "text", "bool", "nan", "bad date"],
)
def test_a_malformed_count_is_a_422_not_a_500(client, body):
    _make_item(client)
    assert client.post("/inventory/stock-count", json=body).status_code == 422


def test_a_count_dated_in_the_future_is_refused(client, db_session):
    item = _stocked(client, "Amber", 2)
    next_week = (date.today() + timedelta(days=7)).isoformat()

    resp = _count(client, [(item["id"], 1)], count_date=next_week)
    assert resp.status_code == 422
    assert "future" in resp.json()["detail"]
    assert _adjustments(db_session) == []


# ---------------------------------------------------------------------------
# Who may save a count
# ---------------------------------------------------------------------------


def _user(db_session, username, role):
    db_session.add(
        Users(
            username=username,
            email=f"{username}@example.com",
            hashed_password=get_password_hash(PASSWORD),
            role=role,
            is_active=True,
        )
    )
    db_session.commit()


def _headers(client, username):
    resp = client.post("/auth/token", data={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def signed_in(client, db_session, monkeypatch):
    """One stocked item, one account per role, then auth goes on."""
    item = _stocked(client, "Amber", 2)
    _user(db_session, "vera_viewer", UserRole.viewer)
    _user(db_session, "bo_brewer", UserRole.brewer)
    _user(db_session, "ada_admin", UserRole.admin)
    headers = {name: _headers(client, name) for name in (
        "vera_viewer", "bo_brewer", "ada_admin"
    )}
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    return item, headers


def test_a_viewer_cannot_save_a_count(client, db_session, signed_in):
    item, headers = signed_in
    body = {"items": [{"stock_item_id": item["id"], "counted_quantity": 1}]}

    resp = client.post("/inventory/stock-count", json=body, headers=headers["vera_viewer"])
    assert resp.status_code == 403
    assert _adjustments(db_session) == []


def test_nobody_signed_in_cannot_save_a_count(client, db_session, signed_in):
    item, _ = signed_in
    body = {"items": [{"stock_item_id": item["id"], "counted_quantity": 1}]}

    assert client.post("/inventory/stock-count", json=body).status_code == 401
    assert _adjustments(db_session) == []


@pytest.mark.parametrize("username", ["bo_brewer", "ada_admin"])
def test_a_brewer_and_an_admin_can_and_the_count_records_who(
    client, db_session, signed_in, username
):
    item, headers = signed_in
    body = {"items": [{"stock_item_id": item["id"], "counted_quantity": 1}]}

    resp = client.post("/inventory/stock-count", json=body, headers=headers[username])
    assert resp.status_code == 200, resp.text
    rows = _adjustments(db_session, item["id"])
    assert len(rows) == 1
    assert rows[0].created_by == username
