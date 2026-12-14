"""The cost report's period is whole days, and the last day is one of them.

``GET /inventory/analytics/costs`` takes ``from_date`` and ``to_date`` as
dates and compared them with two timestamp columns. A date compared with a
timestamp is that day's midnight, so ``<= to_date`` ended the period at 00:00
on its last day. With the default period -- the last 365 days up to today --
that meant a purchase recorded today was not in the report until tomorrow.

Confirmed on PostgreSQL 16 before the fix: a purchase recorded "now" gave
``total_purchases`` 0.0 with the default period and with ``to_date`` set to
today, and 2.5 with ``to_date`` set to tomorrow. SQLite compares the same way
(SQLAlchemy binds the date as ``YYYY-MM-DD 00:00:00.000000``), which is why
these can run here.
"""

from datetime import date, datetime, timedelta

import Database.Models as models
from Database.timestamps import utc_now


def _stock_item(client, name="Pale Malt", category="fermentable"):
    response = client.post(
        "/inventory/items",
        json={"name": name, "category": category, "default_unit": "kg"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _purchase(client, item, unit_cost, when=None):
    body = {
        "stock_item_id": item["id"],
        "quantity": 1,
        "unit": "kg",
        "unit_cost": unit_cost,
        "supplier_name": "Malt Shop",
    }
    if when is not None:
        body["transaction_date"] = when
    response = client.post("/inventory/transactions/purchase", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _report(client, **params):
    response = client.get("/inventory/analytics/costs", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _batch(db_session, created_at):
    recipe = models.Recipes(name="Period Recipe")
    db_session.add(recipe)
    db_session.flush()
    batch = models.Batches(
        recipe_id=recipe.id,
        batch_name="Period Batch",
        batch_number=1,
        batch_size=20.0,
        brewer="Test Brewer",
        brew_date=created_at,
        created_at=created_at,
    )
    db_session.add(batch)
    db_session.commit()
    return batch


# ---------------------------------------------------------------------------
# the default period
# ---------------------------------------------------------------------------


def test_a_purchase_recorded_just_now_is_in_the_default_report(client):
    """The reported bug: no dates given, bought today, total was 0."""
    item = _stock_item(client)
    # No ``transaction_date``: recorded by the endpoint's own clock.
    recorded = _purchase(client, item, "2.50")

    report = _report(client)

    assert report["total_purchases"] == 2.5
    assert report["monthly_trend"] == [
        {"period": recorded["transaction_date"][:7], "cost": 2.5}
    ]


def test_the_default_period_is_the_last_365_days_up_to_today(client):
    today = date.today()
    item = _stock_item(client)
    first_day = today - timedelta(days=365)
    _purchase(client, item, "1.00", "%sT00:00:00" % first_day.isoformat())
    _purchase(
        client,
        item,
        "8.00",
        "%sT23:59:59" % (first_day - timedelta(days=1)).isoformat(),
    )

    report = _report(client)

    assert report["period_start"] == first_day.isoformat()
    assert report["period_end"] == today.isoformat()
    assert report["total_purchases"] == 1.0


def test_a_batch_created_today_is_counted_by_default(client, db_session):
    item = _stock_item(client)
    _purchase(client, item, "3.00")
    _batch(db_session, utc_now())

    report = _report(client)

    assert report["total_batches"] == 1
    assert report["average_cost_per_batch"] == 3.0


# ---------------------------------------------------------------------------
# an explicit period
# ---------------------------------------------------------------------------


def test_to_date_includes_the_whole_of_that_day(client):
    item = _stock_item(client)
    _purchase(client, item, "1.00", "2026-04-30T00:00:00")
    _purchase(client, item, "2.00", "2026-04-30T12:30:00")
    _purchase(client, item, "4.00", "2026-04-30T23:59:59.999999")
    _purchase(client, item, "8.00", "2026-05-01T00:00:00")  # the day after

    report = _report(client, from_date="2026-04-01", to_date="2026-04-30")

    assert report["total_purchases"] == 7.0
    assert report["period_start"] == "2026-04-01"
    assert report["period_end"] == "2026-04-30"


def test_from_date_still_starts_at_midnight(client):
    item = _stock_item(client)
    _purchase(client, item, "8.00", "2026-03-31T23:59:59.999999")  # the day before
    _purchase(client, item, "1.00", "2026-04-01T00:00:00")

    report = _report(client, from_date="2026-04-01", to_date="2026-04-30")

    assert report["total_purchases"] == 1.0


def test_a_one_day_period_is_that_day(client):
    """``from_date == to_date`` used to match only the stroke of midnight."""
    item = _stock_item(client)
    _purchase(client, item, "8.00", "2026-04-14T23:59:59")
    _purchase(client, item, "1.00", "2026-04-15T09:00:00")
    _purchase(client, item, "2.00", "2026-04-15T21:00:00")
    _purchase(client, item, "8.00", "2026-04-16T00:00:00")

    report = _report(client, from_date="2026-04-15", to_date="2026-04-15")

    assert report["total_purchases"] == 3.0


def test_batches_are_counted_through_the_last_day_too(client, db_session):
    _batch(db_session, datetime(2026, 4, 30, 18, 0, 0))

    assert _report(client, from_date="2026-04-01", to_date="2026-04-30")[
        "total_batches"
    ] == 1
    assert _report(client, from_date="2026-04-01", to_date="2026-04-29")[
        "total_batches"
    ] == 0


def test_the_last_date_there_is_does_not_overflow(client):
    """``to_date + 1 day`` would have; the bound is built without adding."""
    item = _stock_item(client)
    _purchase(client, item, "1.00", "2026-04-15T09:00:00")

    report = _report(client, from_date="2026-04-01", to_date="9999-12-31")

    assert report["total_purchases"] == 1.0
