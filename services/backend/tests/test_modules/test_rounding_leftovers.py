"""Rounding and length leftovers (#622), on the SQLite test database.

``0090_rounding_leftovers`` changes the schema; these pin the models, the
schemas and the code that goes with it. What the migration does to a
PostgreSQL schema and its rows is in
``tests/test_migrations/test_rounding_leftovers_postgres.py``; #618's service
fix is in ``test_ingredient_library_service.py``.

1. ``supplier_products.price_per_unit`` kept four decimals of a price per gram.
2. The Brewfather import wrote a style's IBU with ``int()``.
3. Four ledger write schemas had no ``max_length`` on their strings, while the
   columns are VARCHAR: a longer value was a 500 on PostgreSQL.
4. ``recipe_hops.time`` and ``inventory_hops.time`` were INTEGER.
5. Recipe scaling rounded a misc's ``batch_size``.
"""

from decimal import Decimal
from typing import get_args

import pytest
from sqlalchemy import Float, Numeric, String

import Database.Models as models
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from Database.Schemas.stock_ledger import (
    AdjustmentTransaction,
    PurchaseTransaction,
    ReceiveOrder,
    UsageTransaction,
)
from modules.brewfather_importer import import_brewfather_export


# --------------------------------------------------------------------------
# 1. a product's price per gram
# --------------------------------------------------------------------------

SACK_PER_GRAM = "0.001556"  # 38.90 over 25 000 g


def test_price_per_unit_keeps_eight_decimals():
    column_type = SupplierProduct.__table__.c["price_per_unit"].type

    assert isinstance(column_type, Numeric) and not isinstance(column_type, Float)
    assert (column_type.precision, column_type.scale) == (14, 8)


def test_a_product_keeps_the_price_per_gram_it_was_given(client, db_session):
    supplier = ScrapingSupplier(
        name="Test Malt Shop", website_url="https://shop.example",
        country_code="SK", currency="EUR",
    )
    db_session.add(supplier)
    db_session.commit()

    response = client.post(
        "/supplier-products",
        json={
            "supplier_id": supplier.id,
            "product_url": "https://shop.example/pilsner-25kg",
            "name": "Pilsner Malt 25 kg",
            "price": 38.90,
            "package_size": "25kg",
            "package_size_value": 25000,
            "price_per_unit": SACK_PER_GRAM,
        },
    )

    # Refused before (``decimal_places=4``): a 422 for the shop's own price.
    assert response.status_code == 200, response.text
    db_session.expire_all()
    stored = db_session.get(SupplierProduct, response.json()["id"])
    assert stored.price_per_unit == Decimal("0.00155600")
    assert stored.price_per_unit * 25000 == Decimal("38.90")


# --------------------------------------------------------------------------
# 2 and 4: what the Brewfather import keeps
# --------------------------------------------------------------------------


def _brewfather_export():
    recipe = {
        "_id": "recipe-1",
        "name": "Imported Pils",
        "author": "Tester",
        "batchSize": 20,
        "boilSize": 25,
        "boilTime": 60,
        "style": {
            "name": "Czech Premium Pale Lager",
            "styleGuide": "BJCP 2015",
            "category": "Czech Lager",
            "ibuMin": 30.5,
            "ibuMax": 45.5,
        },
        "hops": [
            {"name": "Saaz", "amount": 30, "alpha": 3.5, "use": "Boil", "time": 7.5}
        ],
    }
    return {"_type": "Brewfather_Export_User_1", "data": {"recipes": [recipe]}}


def test_the_brewfather_import_keeps_a_style_ibu_decimals(db_session):
    """``int(30.5)`` is 30, into a NUMERIC(6, 2) column since 0085."""
    import_brewfather_export(db_session, _brewfather_export())
    db_session.commit()

    (style,) = db_session.query(models.BeerStyle).all()
    assert (style.ibu_min, style.ibu_max) == (Decimal("30.5"), Decimal("45.5"))


def test_the_brewfather_import_keeps_a_hop_time_decimals(db_session):
    import_brewfather_export(db_session, _brewfather_export())
    db_session.commit()

    (hop,) = db_session.query(models.RecipeHop).all()
    assert hop.time == 7.5
    # ``duration`` is whole minutes, and stays so.
    assert hop.duration == 7


# --------------------------------------------------------------------------
# 3. no ledger string longer than its column
# --------------------------------------------------------------------------

#: (schema, the model its fields land in, field -> column where they differ).
LEDGER_SCHEMAS = [
    (PurchaseTransaction, StockTransaction, {}),
    (UsageTransaction, StockTransaction, {}),
    (AdjustmentTransaction, StockTransaction, {}),
    (ReceiveOrder, StockTransaction, {}),
    # Receive makes the stock item when there is none.
    (ReceiveOrder, StockItem, {"unit": "default_unit", "stock_item_name": "name"}),
    (ReceiveOrder, WantedItem, {"unit": "received_unit"}),
]


def _max_length(field):
    for item in field.metadata:
        limit = getattr(item, "max_length", None)
        if limit is not None:
            return limit
    return None


def _string_fields(schema, model, renames):
    columns = model.__table__.columns
    for name, field in schema.model_fields.items():
        column = renames.get(name, name)
        if column not in columns:
            continue
        if not (field.annotation is str or str in get_args(field.annotation)):
            continue
        column_type = columns[column].type
        if isinstance(column_type, String) and column_type.length:
            yield name, _max_length(field), column_type.length


@pytest.mark.parametrize(
    "schema, model, renames",
    LEDGER_SCHEMAS,
    ids=[f"{s.__name__}-{m.__tablename__}" for s, m, _ in LEDGER_SCHEMAS],
)
def test_no_ledger_string_is_longer_than_its_column(schema, model, renames):
    too_long = [
        f"{name}: schema {limit}, column {length}"
        for name, limit, length in _string_fields(schema, model, renames)
        if limit is None or limit > length
    ]
    assert too_long == []


def test_the_sweep_sees_every_unit():
    """Guard the guard: each schema's ``unit`` is paired with a VARCHAR(20)."""
    for schema, model, renames in LEDGER_SCHEMAS:
        pairs = {name: length for name, _, length in _string_fields(schema, model, renames)}
        assert pairs["unit"] == 20, (schema.__name__, model.__tablename__)


def _item(db):
    item = StockItem(name="Saaz", category="hop", default_unit="g")
    db.add(item)
    db.commit()
    return item


@pytest.mark.parametrize(
    "path, body",
    [
        ("purchase", {"quantity": 100, "unit_cost": 0.05}),
        ("use", {"quantity": 10}),
        ("adjust", {"new_quantity": 50, "reason": "count"}),
    ],
)
def test_a_unit_longer_than_the_column_is_a_422(client, db_session, path, body):
    item = _item(db_session)

    response = client.post(
        f"/inventory/transactions/{path}",
        json={"stock_item_id": item.id, "unit": "x" * 21, **body},
    )

    assert response.status_code == 422, response.text
    assert "unit" in response.text
    db_session.expire_all()
    assert db_session.query(StockTransaction).count() == 0


def test_a_unit_of_twenty_characters_is_still_recorded(client, db_session):
    item = _item(db_session)

    response = client.post(
        "/inventory/transactions/purchase",
        json={"stock_item_id": item.id, "quantity": 1, "unit": "x" * 20, "unit_cost": 1},
    )

    assert response.status_code == 200, response.text
    assert response.json()["unit"] == "x" * 20


def test_receive_refuses_a_unit_longer_than_the_column(client, db_session):
    wanted = WantedItem(
        custom_name="Saaz 100 g", category="hop", quantity=1, unit="pkg", status="ordered"
    )
    db_session.add(wanted)
    db_session.commit()

    response = client.post(
        f"/inventory/wanted/{wanted.id}/receive",
        json={"received_quantity": 100, "unit": "x" * 21, "unit_cost": 0.05},
    )

    assert response.status_code == 422, response.text
    db_session.refresh(wanted)
    assert wanted.status == "ordered"


# --------------------------------------------------------------------------
# 4. a hop's time keeps its decimals
# --------------------------------------------------------------------------


@pytest.mark.parametrize("model_cls", [models.RecipeHop, models.InventoryHop])
def test_a_hop_time_holds_decimals(model_cls):
    assert isinstance(model_cls.__table__.c["time"].type, Float)


def test_a_batch_hop_takes_a_fractional_time(client):
    response = client.post(
        "/inventory/hops", json={"name": "Saaz", "amount": 30, "time": 7.5}
    )

    assert response.status_code == 201, response.text
    assert response.json()["time"] == 7.5


def _recipe_with_hop(db):
    recipe = models.Recipes(
        name="Hop Time Pils", version=1, type="All Grain", brewer="Tester",
        batch_size=20.0, boil_size=25.0, boil_time=60, efficiency=75.0,
        og=1.048, fg=1.012,
    )
    recipe.hops = [
        models.RecipeHop(
            name="Saaz", alpha=3.5, amount=30.0, use="Boil", time=7.5,
            display_time="7.5 min",
        )
    ]
    db.add(recipe)
    db.commit()
    return recipe


def test_a_recipe_hop_with_a_fractional_time_can_be_read(client, db_session):
    """The response schema said ``int``: a 7.5 on SQLite was a 500."""
    recipe = _recipe_with_hop(db_session)

    response = client.get(f"/recipes/{recipe.id}")

    assert response.status_code == 200, response.text
    (hop,) = response.json()["hops"]
    assert hop["time"] == 7.5


def test_the_batch_copy_of_a_hop_has_its_time(client, db_session):
    recipe = _recipe_with_hop(db_session)

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id, "batch_name": "Hop Time Batch", "batch_number": 1,
            "batch_size": 20.0, "brewer": "Tester", "brew_date": "2026-12-01",
        },
    )
    assert response.status_code in (200, 201), response.text

    detail = client.get(f"/batches/{response.json()['id']}").json()
    (hop,) = detail["inventory_hops"]
    assert hop["time"] == 7.5


# --------------------------------------------------------------------------
# 5. scaling a misc's batch size
# --------------------------------------------------------------------------


def test_applying_a_scale_does_not_round_a_misc_batch_size(client, db_session):
    recipe = models.Recipes(
        name="Scale misc", version=1, type="All Grain", brewer="Tester",
        batch_size=20.0, boil_size=25.0, boil_time=60,
    )
    recipe.miscs = [
        models.RecipeMisc(name="Irish Moss", amount=10.0, batch_size=25)
    ]
    db_session.add(recipe)
    db_session.commit()

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 30.0}
    )

    assert response.status_code == 200, response.text
    db_session.expire_all()
    (misc,) = db_session.query(models.RecipeMisc).filter_by(recipe_id=recipe.id).all()
    assert misc.batch_size == 37.5
    assert misc.amount == 15.0
