"""Money is NUMERIC in the database and a JSON number on the wire (GitHub #316).

Seven price columns were ``double precision`` long after the ledger, the
shopping list and the supplier catalogue had moved to ``NUMERIC``:
``cost_per_unit`` on the two fermentable tables, ``current_price`` on the four
library tables and ``price_history.price``. ``0080_money_numeric`` converts
them, and SQLAlchemy now hands them back as ``Decimal``.

What is held down here, on SQLite (the conversion itself is proved against a
real PostgreSQL in ``tests/test_migrations/test_money_numeric_postgres.py``):

1. The columns. Each of the seven is ``NUMERIC`` at the scale its values need,
   and no money column anywhere in the models is a float -- a new one fails
   here until it is declared ``Numeric``.
2. The wire. The API still answers with a JSON **number** for every one of
   them. The library cards call ``current_price.toFixed(2)``; pydantic writes a
   ``Decimal`` as a string, and ``"1.15".toFixed`` is a TypeError in the browser.
3. The paths that carry a stored price somewhere else without a schema in
   between: a new batch copies ``cost_per_unit`` off the recipe, a clone copies
   every column, and a version snapshot goes through ``json.dumps``, which
   refuses a ``Decimal``.
4. The rollups. ``/inventory/analytics/costs`` added up ``float(total_cost)``,
   so two purchases of 0.10 and 0.20 came to 0.30000000000000004.
5. The importer, which builds rows without a schema and so has to refuse a
   price its column cannot hold by itself.
"""

import json
import re
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import Float, Numeric

import Database.Models as models
from database import Base
from modules.brewfather_importer import _as_price

# (model, column, precision, scale) -- what 0080_money_numeric converts.
CONVERTED = [
    (models.RecipeFermentable, "cost_per_unit", 10, 4),
    (models.InventoryFermentable, "cost_per_unit", 10, 4),
    (models.LibraryFermentable, "current_price", 12, 6),
    (models.LibraryHop, "current_price", 12, 6),
    (models.LibraryYeast, "current_price", 12, 6),
    (models.LibraryMisc, "current_price", 12, 6),
    (models.PriceHistory, "price", 12, 6),
]

# A column is money if one of the words in its name is "price" or "cost".
_MONEY_NAME = re.compile(r"(^|_)(price|cost)(_|$)")


# ---------------------------------------------------------------------------
# 1. The columns
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model,column,precision,scale",
    CONVERTED,
    ids=["%s.%s" % (model.__tablename__, column) for model, column, _, _ in CONVERTED],
)
def test_the_converted_columns_are_numeric(model, column, precision, scale):
    column_type = model.__table__.columns[column].type

    assert isinstance(column_type, Numeric)
    assert not isinstance(column_type, Float)  # Float subclasses Numeric
    assert (column_type.precision, column_type.scale) == (precision, scale)


def test_the_migration_and_the_models_name_the_same_columns():
    """The revision repeats the list, because a migration must not import models."""
    from pathlib import Path
    import importlib.util

    path = (
        Path(__file__).resolve().parents[2]
        / "migrations"
        / "versions"
        / "0080_money_numeric.py"
    )
    spec = importlib.util.spec_from_file_location("money_numeric_0080", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert sorted(module._MONEY_COLUMNS) == sorted(
        (model.__tablename__, column, precision, scale)
        for model, column, precision, scale in CONVERTED
    )


def test_no_money_column_is_a_float():
    """The drift guard: the next price somebody adds is NUMERIC or fails here."""
    floats = sorted(
        "%s.%s" % (table.name, column.name)
        for table in Base.metadata.tables.values()
        for column in table.columns
        if _MONEY_NAME.search(column.name) and isinstance(column.type, Float)
    )
    assert not floats, (
        "%s hold money as a binary float. Declare them Numeric(10, 2) for an "
        "amount, Numeric(10, 4) for a cost per unit, or Numeric(12, 6) for a "
        "catalogue price that can be per gram (#316)." % floats
    )

    money = [
        column
        for table in Base.metadata.tables.values()
        for column in table.columns
        if _MONEY_NAME.search(column.name) and isinstance(column.type, Numeric)
    ]
    # A floor, so the guard cannot quietly stop matching anything: seven
    # converted here plus the eight that were NUMERIC already.
    assert len(money) >= 15, sorted("%s.%s" % (c.table.name, c.name) for c in money)


# ---------------------------------------------------------------------------
# 2. The wire
# ---------------------------------------------------------------------------


def _is_json_number(response, field):
    """Is ``field`` a bare number in the response *text*, not a quoted one?"""
    return re.search(r'"%s":\s*-?\d' % re.escape(field), response.text) is not None


def test_an_inventory_fermentable_cost_is_a_json_number(client):
    response = client.post(
        "/inventory/fermentables", json={"name": "Pale Malt", "cost_per_unit": 1.15}
    )

    assert response.status_code == 201, response.text
    assert response.json()["cost_per_unit"] == 1.15
    assert _is_json_number(response, "cost_per_unit"), response.text

    listed = client.get("/inventory/fermentables")
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["cost_per_unit"] == 1.15
    assert _is_json_number(listed, "cost_per_unit"), listed.text


LIBRARY = [
    ("fermentables", {"name": "Pilsner Malt"}),
    ("hops", {"name": "Saaz"}),
    ("yeasts", {"name": "Lager Yeast"}),
    ("miscs", {"name": "Irish Moss"}),
]


@pytest.mark.parametrize("kind,body", LIBRARY, ids=[kind for kind, _ in LIBRARY])
def test_a_library_price_is_a_json_number_and_keeps_six_decimals(client, kind, body):
    """Live holds a misc priced to six decimals a gram; four would cut it."""
    created = client.post(
        "/library/%s" % kind, json={**body, "current_price": 0.012345}
    )
    assert created.status_code == 201, created.text
    assert created.json()["current_price"] == 0.012345
    assert _is_json_number(created, "current_price"), created.text

    row_id = created.json()["id"]
    fetched = client.get("/library/%s/%d" % (kind, row_id))
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["current_price"] == 0.012345
    assert _is_json_number(fetched, "current_price"), fetched.text

    updated = client.put(
        "/library/%s/%d" % (kind, row_id), json={"current_price": 12.99}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["current_price"] == 12.99


def test_a_recorded_price_is_a_number_and_becomes_the_current_price(client):
    """``price_history.price`` is copied into ``current_price`` unrounded."""
    misc = client.post("/library/miscs", json={"name": "Gypsum"}).json()

    recorded = client.post(
        "/library/price-history",
        json={
            "ingredient_type": "misc",
            "ingredient_id": misc["id"],
            "price": 0.012345,
            "unit": "per g",
        },
    )
    assert recorded.status_code == 201, recorded.text
    assert recorded.json()["price"] == 0.012345
    assert _is_json_number(recorded, "price"), recorded.text

    history = client.get("/library/price-history")
    assert history.status_code == 200, history.text
    assert [row["price"] for row in history.json()] == [0.012345]

    fetched = client.get("/library/miscs/%d" % misc["id"]).json()
    assert fetched["current_price"] == 0.012345
    assert fetched["price_per_unit"] == "per g"


@pytest.mark.parametrize(
    "path,body,field,limit",
    [
        (
            "/inventory/fermentables",
            {"name": "Pale Malt", "cost_per_unit": 1e6},
            "cost_per_unit",
            "999999.9999",
        ),
        (
            "/library/hops",
            {"name": "Saaz", "current_price": 1e6},
            "current_price",
            "999999.999999",
        ),
        (
            "/library/price-history",
            {"ingredient_type": "hop", "ingredient_id": 1, "price": -1e6},
            "price",
            "-999999.999999",
        ),
    ],
)
def test_a_price_the_column_cannot_hold_is_a_422(client, path, body, field, limit):
    """PostgreSQL answers these with ``numeric field overflow``, which was a 500
    waiting to happen the moment the column stopped being a float (#417)."""
    response = client.post(path, json=body)

    assert response.status_code == 422, response.text
    errors = [e for e in response.json()["detail"] if e["loc"][-1] == field]
    assert errors, response.text
    assert limit in errors[0]["msg"]


# ---------------------------------------------------------------------------
# 3. Where a stored price travels without a schema
# ---------------------------------------------------------------------------


def _recipe(client, name="Costed Ale"):
    response = client.post(
        "/recipes",
        json={
            "name": name,
            "version": 1,
            "type": "Ale",
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
            "hops": [{"name": "Cascade"}],
            "fermentables": [
                {"name": "Pale Malt", "amount": 4.5, "cost_per_unit": 1.15},
                {"name": "Unpriced Malt", "amount": 0.5},
            ],
            "yeasts": [{"name": "Ale Yeast"}],
            "miscs": [{"name": "Irish Moss"}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _costs(fermentables):
    return {row["name"]: row["cost_per_unit"] for row in fermentables}


def test_a_recipe_returns_its_fermentable_cost_as_a_number(client):
    recipe = _recipe(client)

    fetched = client.get("/recipes/%d" % recipe["id"])
    assert fetched.status_code == 200, fetched.text
    assert _costs(fetched.json()["fermentables"]) == {
        "Pale Malt": 1.15,
        "Unpriced Malt": None,  # no price stays no price, never 0
    }
    assert '"cost_per_unit":"' not in fetched.text.replace(" ", "")


def test_the_stored_value_is_a_decimal(client, db_session):
    _recipe(client)

    stored = (
        db_session.query(models.RecipeFermentable)
        .filter(models.RecipeFermentable.name == "Pale Malt")
        .one()
    )
    assert isinstance(stored.cost_per_unit, Decimal)
    assert stored.cost_per_unit == Decimal("1.15")


def test_a_new_batch_copies_the_cost_off_the_recipe(client, db_session):
    recipe = _recipe(client)

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe["id"],
            "batch_name": "Costed Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": "planning",
        },
    )
    assert response.status_code == 201, response.text
    batch = response.json()
    assert _costs(batch["inventory_fermentables"]) == {
        "Pale Malt": 1.15,
        "Unpriced Malt": None,
    }

    stored = (
        db_session.query(models.InventoryFermentable)
        .filter(
            models.InventoryFermentable.batch_id == batch["id"],
            models.InventoryFermentable.name == "Pale Malt",
        )
        .one()
    )
    assert stored.cost_per_unit == Decimal("1.15")


def test_a_clone_keeps_the_cost(client):
    recipe = _recipe(client)

    response = client.post("/recipes/%d/clone" % recipe["id"])

    assert response.status_code == 201, response.text
    assert _costs(response.json()["fermentables"]) == {
        "Pale Malt": 1.15,
        "Unpriced Malt": None,
    }


def test_a_version_snapshot_can_be_written_and_holds_a_number(client):
    """The snapshot is ``json.dumps`` of the recipe, and that refuses a Decimal."""
    recipe = _recipe(client)

    response = client.post(
        "/recipes/%d/version" % recipe["id"], json={"version_name": "before"}
    )

    assert response.status_code == 201, response.text
    snapshot = json.loads(response.json()["recipe_snapshot"])
    assert _costs(snapshot["fermentables"]) == {
        "Pale Malt": 1.15,
        "Unpriced Malt": None,
    }


# ---------------------------------------------------------------------------
# 4. The rollups
# ---------------------------------------------------------------------------


def _stock_item(client, name="Pale Malt", category="fermentable"):
    response = client.post(
        "/inventory/items",
        json={"name": name, "category": category, "default_unit": "kg"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _purchase(client, item, unit_cost, when, supplier="Malt Shop"):
    response = client.post(
        "/inventory/transactions/purchase",
        json={
            "stock_item_id": item["id"],
            "quantity": 1,
            "unit": "kg",
            "unit_cost": unit_cost,
            "supplier_name": supplier,
            "transaction_date": when,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_the_cost_report_adds_up_in_decimals(client):
    """0.1 + 0.2 is 0.3. As floats it is 0.30000000000000004, and it was."""
    assert 0.1 + 0.2 != 0.3  # what the report used to do

    item = _stock_item(client)
    _purchase(client, item, "0.10", "2026-03-10T12:00:00")
    _purchase(client, item, "0.20", "2026-03-11T12:00:00")
    _purchase(client, item, "0.40", "2026-04-02T12:00:00", supplier="Other Shop")

    response = client.get(
        "/inventory/analytics/costs",
        params={"from_date": "2026-03-01", "to_date": "2026-04-30"},
    )

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["total_purchases"] == 0.7
    assert report["by_category"] == [
        {
            "category": "fermentable",
            "total_cost": 0.7,
            "percentage": 100.0,
            "item_count": 3,
        }
    ]
    by_supplier = {row["supplier_name"]: row for row in report["by_supplier"]}
    assert by_supplier["Malt Shop"]["total_cost"] == 0.3
    assert by_supplier["Malt Shop"]["order_count"] == 2
    assert by_supplier["Other Shop"]["total_cost"] == 0.4
    assert report["monthly_trend"] == [
        {"period": "2026-03", "cost": 0.3},
        {"period": "2026-04", "cost": 0.4},
    ]
    # Still JSON numbers, as before.
    assert '"total_purchases":0.7' in response.text.replace(" ", "")


def test_an_empty_cost_report_is_still_zeroes(client):
    response = client.get(
        "/inventory/analytics/costs",
        params={"from_date": "2026-03-01", "to_date": "2026-04-30"},
    )

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["total_purchases"] == 0
    assert report["by_category"] == []
    assert report["by_supplier"] == []
    assert report["monthly_trend"] == []
    assert report["average_cost_per_batch"] is None


def test_the_item_history_averages_in_decimals(client):
    assert (0.1 + 0.2 + 0.3) / 3 != 0.2  # what the history used to do

    item = _stock_item(client)
    for unit_cost, day in (("0.1", 10), ("0.2", 11), ("0.3", 12)):
        _purchase(client, item, unit_cost, "2026-03-%dT12:00:00" % day)

    response = client.get("/inventory/analytics/item/%d/history" % item["id"])

    assert response.status_code == 200, response.text
    history = response.json()
    assert history["purchase_count"] == 3
    assert history["average_cost"] == 0.2
    assert history["min_cost"] == 0.1
    assert history["max_cost"] == 0.3


# ---------------------------------------------------------------------------
# 5. The importer
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        (1.15, 1.15),
        ("0.012345", 0.012345),
        (0, 0.0),
        (999999.9999, 999999.9999),
        (-999999.9999, -999999.9999),
        (None, None),
        ("", None),
        ("free", None),
        (1e6, None),
        (-1e6, None),
        (999999.99996, None),  # rounds to a million at four decimals
        (1e30, None),
        (float("inf"), None),
        (float("-inf"), None),
        (float("nan"), None),
    ],
)
def test_the_importer_leaves_out_a_price_its_column_cannot_hold(value, expected):
    assert _as_price(value, 10, 4) == expected


def test_the_importer_bound_follows_the_scale():
    assert _as_price(999999.999999, 12, 6) == 999999.999999
    assert _as_price(999999.9999996, 12, 6) is None
