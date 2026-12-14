"""Stock expiry is judged on the brewer's day, not the server's (#628, point 8).

The server's day is UTC (the container has no ``TZ``). West of Greenwich it is
already tomorrow in the evening, so a lot that expires today dropped out of
"nearest expiry" as if it had gone off; just after local midnight east of UTC it
is still yesterday, so a lot that expired yesterday was still shown as the
nearest. The browser now sends its own day as ``today``, as it does for the
control-room dashboard and a status change (#604). A ``today`` more than a
day from the server's is a wrong clock, and the server's day is used.

The server's day is pinned to ``SERVER_DAY`` for every test here. These dates
are worked out when the module is imported; a run that is collected just before
midnight UTC and reaches these tests just after it had the server a day ahead,
so ``WEST`` was two days off, counted as a wrong clock, and the tests failed.
"""

from datetime import date, timedelta

import pytest

from modules import batch_service


def _stock_item(client, name="Pale Malt"):
    response = client.post(
        "/inventory/items",
        json={"name": name, "category": "fermentable", "default_unit": "kg"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _purchase(client, item, expiry):
    response = client.post(
        "/inventory/transactions/purchase",
        json={
            "stock_item_id": item["id"],
            "quantity": 5,
            "unit": "kg",
            "unit_cost": "1.00",
            "expiry_date": expiry.isoformat(),
        },
    )
    assert response.status_code == 200, response.text


def _items(client, **params):
    response = client.get("/inventory/items", params=params)
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()}


SERVER_DAY = date.today()
WEST = SERVER_DAY - timedelta(days=1)  # evening in the Americas
EAST = SERVER_DAY + timedelta(days=1)  # just after midnight east of Greenwich


class _ServerDay(date):
    """``date`` whose ``today()`` stays ``SERVER_DAY`` past midnight."""

    @classmethod
    def today(cls):
        return SERVER_DAY


@pytest.fixture(autouse=True)
def _pin_the_servers_day(monkeypatch):
    monkeypatch.setattr(batch_service, "date", _ServerDay)


def test_a_lot_expiring_on_the_brewers_today_is_still_the_nearest(client):
    item = _stock_item(client)
    _purchase(client, item, WEST)

    assert _items(client, today=WEST.isoformat())["Pale Malt"]["nearest_expiry"] == WEST.isoformat()
    single = client.get(f"/inventory/items/{item['id']}", params={"today": WEST.isoformat()})
    assert single.status_code == 200, single.text
    assert single.json()["nearest_expiry"] == WEST.isoformat()


def test_a_lot_that_expired_on_the_brewers_yesterday_is_not_the_nearest(client):
    item = _stock_item(client)
    _purchase(client, item, SERVER_DAY)

    assert _items(client, today=EAST.isoformat())["Pale Malt"]["nearest_expiry"] is None
    single = client.get(f"/inventory/items/{item['id']}", params={"today": EAST.isoformat()})
    assert single.json()["nearest_expiry"] is None


def test_without_a_day_the_servers_day_is_used(client):
    item = _stock_item(client)
    _purchase(client, item, SERVER_DAY)
    _purchase(client, _stock_item(client, "Old Malt"), WEST)

    rows = _items(client)
    assert rows["Pale Malt"]["nearest_expiry"] == SERVER_DAY.isoformat()
    assert rows["Old Malt"]["nearest_expiry"] is None


@pytest.mark.parametrize("days", [2, -2])
def test_a_day_further_off_than_any_zone_is_a_wrong_clock(client, days):
    item = _stock_item(client)
    _purchase(client, item, SERVER_DAY)

    wrong = (SERVER_DAY + timedelta(days=days)).isoformat()
    assert _items(client, today=wrong)["Pale Malt"]["nearest_expiry"] == SERVER_DAY.isoformat()


def test_the_inventory_dashboards_thirty_days_start_on_the_brewers_day(client):
    item = _stock_item(client)
    # 30 days from the server's day is 31 from the brewer's in the west.
    _purchase(client, item, SERVER_DAY + timedelta(days=30))

    def expiring(**params):
        response = client.get("/inventory/dashboard", params=params)
        assert response.status_code == 200, response.text
        return response.json()["expiring_soon_count"]

    assert expiring() == 1
    assert expiring(today=WEST.isoformat()) == 0


def test_the_control_room_dashboard_passes_its_day_on(client):
    item = _stock_item(client)
    _purchase(client, item, SERVER_DAY + timedelta(days=30))

    def expiring(today):
        response = client.get("/dashboard/summary", params={"today": today.isoformat()})
        assert response.status_code == 200, response.text
        return next(
            (
                entry
                for entry in response.json()["attention"]
                if entry.get("kind") == "stock_expiring"
            ),
            None,
        )

    assert expiring(SERVER_DAY) is not None
    assert expiring(WEST) is None
