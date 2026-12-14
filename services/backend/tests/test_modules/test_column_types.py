"""Five columns that could not hold what the app puts in them (0089).

``0089_column_types`` changes the schema; these pin the models, the schemas
and the services that go with it, on the SQLite test database. What the
migration does to a PostgreSQL schema and its rows is in
``tests/test_migrations/test_column_types_postgres.py``.

1. #604 item 3: ``inventory_miscs.amount``, ``.time`` and ``.batch_size`` were
   INTEGER beside FLOAT on ``recipe_miscs``, so the batch's copy of a 2.5 g
   misc held 2 on PostgreSQL.
2. #558 item 2: ``recipe_fermentables.color`` and
   ``inventory_fermentables.color`` were INTEGER, and the Brewfather import
   cut a 1.6 SRM malt to 1 before the column could.
3. #602 item 1: a batch's fermentable rows had no "add after boil" flag.
4. #607 item 3: ``stock_transactions.unit_cost`` kept four decimals, so a
   25 kg sack at 38.90 cost 0.0016 a gram -- 40.00 the sack.
5. #607 item 2: a shopping-list row did not say which unit it was received
   in.
"""

from decimal import Decimal

import pytest
from sqlalchemy import Boolean, Float, Numeric, String

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Schemas.stock_ledger import (
    PurchaseTransaction,
    ReceiveOrder,
    WantedItemResponse,
)
from modules import batch_service, brew_losses, stock_ledger_service
from modules.brewfather_importer import import_brewfather_export


def _type(model_cls, column):
    return model_cls.__table__.c[column].type


# --------------------------------------------------------------------------
# the columns, as the models declare them
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model_cls, column",
    [
        (models.InventoryMisc, "amount"),
        (models.InventoryMisc, "time"),
        (models.InventoryMisc, "batch_size"),
        (models.RecipeFermentable, "color"),
        (models.InventoryFermentable, "color"),
    ],
)
def test_the_column_holds_decimals(model_cls, column):
    assert isinstance(_type(model_cls, column), Float)


@pytest.mark.parametrize("column", ["amount", "time", "batch_size"])
def test_a_batch_misc_column_has_the_recipe_side_type(column):
    """The batch's row is a copy of the recipe's: the same type, or the copy
    is not the same number."""
    assert type(_type(models.InventoryMisc, column)) is type(
        _type(models.RecipeMisc, column)
    )


@pytest.mark.parametrize("kind", sorted(batch_service.SNAPSHOT_KINDS))
def test_every_column_brew_day_compares_has_one_type_on_both_sides(kind):
    """Why ``batch_service._same`` no longer compares a batch value rounded
    (#603's workaround for the integer misc columns): no column it compares
    is a different type on the batch's row than on the recipe's."""
    from modules.recipe_service import RECIPE_INGREDIENTS

    batch_attr, columns, _identity = batch_service.SNAPSHOT_KINDS[kind]
    recipe_cls = RECIPE_INGREDIENTS[kind][0]
    batch_cls = getattr(models.Batches, batch_attr).property.mapper.class_

    different = {
        column: (type(_type(recipe_cls, column)), type(_type(batch_cls, column)))
        for column in columns
        if type(_type(recipe_cls, column)) is not type(_type(batch_cls, column))
    }
    assert different == {}


def test_the_ledger_unit_cost_keeps_eight_decimals():
    column_type = _type(StockTransaction, "unit_cost")

    assert isinstance(column_type, Numeric) and not isinstance(column_type, Float)
    # Six integer digits, as NUMERIC(10, 4) had; eight decimals.
    assert (column_type.precision, column_type.scale) == (14, 8)


def test_a_batch_fermentable_has_the_add_after_boil_flag():
    column = models.InventoryFermentable.__table__.c["add_after_boil"]

    assert isinstance(column.type, Boolean)
    assert column.nullable


def test_a_shopping_list_row_has_a_received_unit():
    column = WantedItem.__table__.c["received_unit"]

    assert isinstance(column.type, String)
    # The length ``unit`` has on the row and on the purchase it is copied from.
    assert column.type.length == WantedItem.__table__.c["unit"].type.length == 20
    assert column.nullable


# --------------------------------------------------------------------------
# #604 item 3: a batch's misc keeps its half gram
# --------------------------------------------------------------------------


def _recipe(db, **fields):
    recipe = models.Recipes(
        name="Column Types Pale", version=1, type="All Grain", brewer="Tester",
        batch_size=20.0, boil_size=25.0, boil_time=60, efficiency=75.0,
        og=1.050, fg=1.010, **fields,
    )
    recipe.fermentables = [
        models.RecipeFermentable(
            name="Pale Ale Malt", type="Grain", color=3.5, amount=4.5,
            potential=1.037, add_after_boil=False,
        ),
        models.RecipeFermentable(
            name="Raspberry Puree", type="Fruit", color=1.6, amount=1.0,
            potential=1.010, add_after_boil=True,
        ),
        # Entered in the app: the recipe form has no "add after boil".
        models.RecipeFermentable(
            name="Table Sugar", type="Sugar", color=0.0, amount=0.2,
            potential=1.046,
        ),
    ]
    recipe.miscs = [
        models.RecipeMisc(
            name="Irish Moss", type="Fining", use="Boil", amount=2.5, time=7.5,
            batch_size=20.5,
        )
    ]
    db.add(recipe)
    db.commit()
    return recipe


def _batch_of(client, recipe_id):
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe_id,
            "batch_name": "Column Types Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": "2026-12-01",
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


def test_the_batch_copy_of_a_misc_is_the_recipe_misc(client, db_session):
    recipe = _recipe(db_session)

    batch = _batch_of(client, recipe.id)

    detail = client.get(f"/batches/{batch['id']}").json()
    (moss,) = detail["inventory_miscs"]
    assert (moss["amount"], moss["time"], moss["batch_size"]) == (2.5, 7.5, 20.5)


def test_a_misc_takes_a_fractional_time_and_batch_size(client):
    """The write schema said ``int`` for both, which is what the column was."""
    response = client.post(
        "/inventory/miscs",
        json={"name": "Yeast Nutrient", "amount": 2.5, "time": 7.5, "batch_size": 20.5},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["amount"], body["time"], body["batch_size"]) == (2.5, 7.5, 20.5)


def test_a_recipe_misc_with_a_fractional_time_can_be_read(client, db_session):
    """``recipe_miscs.time`` has always been FLOAT; the response schema said
    ``int``, so a recipe holding 7.5 could not be serialised."""
    recipe = _recipe(db_session)

    response = client.get(f"/recipes/{recipe.id}")

    assert response.status_code == 200, response.text
    (moss,) = response.json()["miscs"]
    assert (moss["time"], moss["batch_size"]) == (7.5, 20.5)


# --------------------------------------------------------------------------
# #558 item 2: a malt colour keeps its decimals
# --------------------------------------------------------------------------


def _brewfather_export(colour):
    recipe = {
        "_id": "recipe-1",
        "name": "Imported Pils",
        "author": "Tester",
        "batchSize": 20,
        "boilSize": 25,
        "boilTime": 60,
        "fermentables": [
            {
                "name": "Pils Malt",
                "type": "Grain",
                "amount": 4.5,
                "color": colour,
                "potential": 1.037,
            }
        ],
    }
    return {"_type": "Brewfather_Export_User_1", "data": {"recipes": [recipe]}}


def test_the_brewfather_import_keeps_a_malt_colour_decimals(db_session):
    """``int(1.6)`` is 1: a pale malt lost 40 % of its colour on the way in."""
    import_brewfather_export(db_session, _brewfather_export(1.6))
    db_session.commit()

    (malt,) = db_session.query(models.RecipeFermentable).all()
    assert malt.color == 1.6


def test_the_batch_copy_of_a_malt_has_its_colour(client, db_session):
    recipe = _recipe(db_session)

    batch = _batch_of(client, recipe.id)

    colours = {
        row["name"]: row["color"]
        for row in client.get(f"/batches/{batch['id']}").json()["inventory_fermentables"]
    }
    assert colours == {"Pale Ale Malt": 3.5, "Raspberry Puree": 1.6, "Table Sugar": 0.0}


# --------------------------------------------------------------------------
# #602 item 1: "add after boil" is on the batch's own row
# --------------------------------------------------------------------------


def _batch_rows(db, batch_id):
    db.expire_all()
    return {
        row.name: row
        for row in db.query(models.InventoryFermentable).filter(
            models.InventoryFermentable.batch_id == batch_id
        )
    }


def test_create_batch_copies_the_flag_onto_the_batch_row(client, db_session):
    recipe = _recipe(db_session)

    batch = _batch_of(client, recipe.id)

    flags = {
        name: row.add_after_boil
        for name, row in _batch_rows(db_session, batch["id"]).items()
    }
    assert flags == {
        "Pale Ale Malt": False,
        "Raspberry Puree": True,
        # Not known on the recipe, not known on the batch.
        "Table Sugar": None,
    }


def test_the_grain_bill_reads_the_flag_from_the_batch_row(client, db_session):
    """The snapshot is not asked when the row says: here it has lost the
    fruit altogether, and the fruit still stays out of the mash."""
    recipe = _recipe(db_session)
    batch_id = _batch_of(client, recipe.id)["id"]
    batch = db_session.get(models.Batches, batch_id)
    for row in list(batch.recipe.fermentables):
        if row.name == "Raspberry Puree":
            batch.recipe.fermentables.remove(row)
    db_session.commit()
    db_session.expire_all()

    bill = brew_losses.batch_grain_bill(db_session.get(models.Batches, batch_id))

    assert sorted((f.amount_kg, f.after_boil) for f in bill) == [
        (0.2, False),
        (1.0, True),
        (4.5, False),
    ]


def test_a_row_that_says_no_is_not_overruled_by_a_namesake_in_the_snapshot(
    client, db_session
):
    """Marked in the mash on the batch: the snapshot's row of that name being
    an after-boil addition does not move it."""
    recipe = _recipe(db_session)
    batch_id = _batch_of(client, recipe.id)["id"]
    rows = _batch_rows(db_session, batch_id)
    rows["Raspberry Puree"].add_after_boil = False
    db_session.commit()
    db_session.expire_all()

    bill = brew_losses.batch_grain_bill(db_session.get(models.Batches, batch_id))

    assert [f.after_boil for f in bill] == [False, False, False]


def test_a_row_with_no_flag_still_takes_it_from_the_snapshot_by_name(
    client, db_session
):
    """#601's rule, kept for a row that does not say: one made before the
    column, or added on the planning card."""
    recipe = _recipe(db_session)
    batch_id = _batch_of(client, recipe.id)["id"]
    rows = _batch_rows(db_session, batch_id)
    rows["Raspberry Puree"].add_after_boil = None
    db_session.commit()
    db_session.expire_all()

    bill = brew_losses.batch_grain_bill(db_session.get(models.Batches, batch_id))

    assert sorted((f.amount_kg, f.after_boil) for f in bill) == [
        (0.2, False),
        (1.0, True),
        (4.5, False),
    ]


def _brew(client, batch_id):
    response = client.put(f"/batches/{batch_id}/status", json={"status": "brewing"})
    assert response.status_code == 200, response.text


def _snapshot_flags(db, batch_id):
    db.expire_all()
    batch = db.get(models.Batches, batch_id)
    return {row.name: row.add_after_boil for row in batch.recipe.fermentables}


def test_brew_day_takes_the_flag_from_the_batch_row(client, db_session):
    recipe = _recipe(db_session)
    batch_id = _batch_of(client, recipe.id)["id"]
    rows = _batch_rows(db_session, batch_id)
    rows["Table Sugar"].add_after_boil = True
    db_session.commit()

    _brew(client, batch_id)

    assert _snapshot_flags(db_session, batch_id) == {
        "Pale Ale Malt": False,
        "Raspberry Puree": True,
        "Table Sugar": True,
    }


def test_brew_day_keeps_the_snapshot_flag_when_the_batch_row_has_none(
    client, db_session
):
    """No flag on the batch row is "not known", not "no": the snapshot's is
    what ``batch_grain_bill`` falls back to, so it must survive brew day."""
    recipe = _recipe(db_session)
    batch_id = _batch_of(client, recipe.id)["id"]
    rows = _batch_rows(db_session, batch_id)
    rows["Raspberry Puree"].add_after_boil = None
    rows["Raspberry Puree"].amount = 1.5  # a planning edit, so the row is taken
    db_session.commit()

    _brew(client, batch_id)

    assert _snapshot_flags(db_session, batch_id)["Raspberry Puree"] is True
    db_session.expire_all()
    bill = brew_losses.batch_grain_bill(db_session.get(models.Batches, batch_id))
    assert (1.5, True) in [(f.amount_kg, f.after_boil) for f in bill]


def test_the_flag_is_one_of_the_columns_brew_day_copies():
    _attr, columns, _identity = batch_service.SNAPSHOT_KINDS["fermentables"]

    assert "add_after_boil" in columns


def test_the_flag_is_not_a_write_field_of_the_inventory_route():
    """Neither the recipe's nor the batch's fermentable schema carries the
    flag: a page that sends a row back whole must not start getting a 422."""
    assert "add_after_boil" not in schemas.InventoryFermentable.model_fields
    assert "add_after_boil" not in schemas.RecipeFermentable.model_fields


# --------------------------------------------------------------------------
# #607 item 3: the unit cost of a sack, per gram
# --------------------------------------------------------------------------


def _stock_item(db, name="Pilsner Malt", unit="g"):
    item = StockItem(name=name, category="fermentable", default_unit=unit)
    db.add(item)
    db.commit()
    return item


SACK_PER_GRAM = "0.001556"  # 38.90 over 25 000 g


def test_a_purchase_keeps_the_unit_cost_it_was_given(db_session):
    item = _stock_item(db_session)

    purchase = stock_ledger_service.record_purchase(
        db_session,
        PurchaseTransaction(
            stock_item_id=item.id, quantity=25000, unit="g", unit_cost=SACK_PER_GRAM
        ),
    )

    db_session.expire_all()
    stored = db_session.get(StockTransaction, purchase.id)
    assert stored.unit_cost == Decimal("0.00155600")
    assert stored.total_cost == Decimal("38.90")


def test_the_average_cost_of_a_sack_is_not_rounded_to_four_places(db_session):
    """0.0016 a gram is 40.00 for the sack that cost 38.90."""
    item = _stock_item(db_session)
    stock_ledger_service.record_purchase(
        db_session,
        PurchaseTransaction(
            stock_item_id=item.id, quantity=25000, unit="g", unit_cost=SACK_PER_GRAM
        ),
    )

    single = stock_ledger_service.get_stock_balance(db_session, item.id)
    many = stock_ledger_service.get_stock_balances(db_session, [item.id])
    history = stock_ledger_service.item_cost_history(db_session, item.id)
    dashboard = stock_ledger_service.inventory_dashboard(db_session)

    assert single["average_cost"] == Decimal("0.001556")
    assert many[item.id]["average_cost"] == Decimal("0.001556")
    assert history["average_cost"] == 0.001556
    assert history["history"][0]["unit_cost"] == 0.001556
    assert dashboard["total_value"] == pytest.approx(38.90, abs=0.005)


def test_an_average_is_rounded_to_the_eight_places_the_column_keeps(db_session):
    item = _stock_item(db_session, unit="kg")
    for quantity, unit_cost in ((1, "1"), (2, "0")):
        stock_ledger_service.record_purchase(
            db_session,
            PurchaseTransaction(
                stock_item_id=item.id, quantity=quantity, unit="kg", unit_cost=unit_cost
            ),
        )

    balance = stock_ledger_service.get_stock_balance(db_session, item.id)

    assert str(balance["average_cost"]) == "0.33333333"


@pytest.mark.parametrize(
    "schema, extra",
    [
        (PurchaseTransaction, {"stock_item_id": 1, "quantity": 1}),
        (ReceiveOrder, {"received_quantity": 1}),
    ],
)
def test_the_unit_cost_bound_is_still_six_integer_digits(schema, extra):
    """Widening the scale did not change how large a unit cost may be."""
    schema(unit="g", unit_cost="999999.99999999", **extra)
    with pytest.raises(ValueError):
        schema(unit="g", unit_cost="1000000", **extra)


# --------------------------------------------------------------------------
# #607 item 2: the unit a row was received in
# --------------------------------------------------------------------------


def _wanted(db, **fields):
    values = {"custom_name": "Saaz 100 g", "category": "hop", "quantity": 2, "unit": "pkg"}
    values.update(fields)
    wanted = WantedItem(status="ordered", **values)
    db.add(wanted)
    db.commit()
    return wanted


def test_receive_records_the_unit_beside_the_quantity(db_session):
    """Two packs received as 200 g: the row said 200, and its unit said pkg."""
    wanted = _wanted(db_session)

    stock_ledger_service.receive_order(
        db_session,
        wanted.id,
        ReceiveOrder(received_quantity=200, unit="g", unit_cost="0.059"),
    )

    db_session.refresh(wanted)
    assert (wanted.received_quantity, wanted.received_unit) == (200, "g")
    # What was ordered is not rewritten.
    assert (wanted.quantity, wanted.unit) == (2, "pkg")


def test_the_received_unit_is_in_the_shopping_list_response(client, db_session):
    wanted = _wanted(db_session)

    received = client.post(
        f"/inventory/wanted/{wanted.id}/receive",
        json={"received_quantity": 200, "unit": "g", "unit_cost": 0.059},
    )
    assert received.status_code == 200, received.text

    rows = client.get("/inventory/wanted", params={"status": "received"}).json()
    (row,) = [r for r in rows if r["id"] == wanted.id]
    assert (row["received_quantity"], row["received_unit"]) == (200, "g")
    assert (row["quantity"], row["unit"]) == (2, "pkg")


def test_a_row_that_was_not_received_has_no_received_unit(db_session):
    wanted = _wanted(db_session)

    response = WantedItemResponse.model_validate(wanted)

    assert response.received_unit is None
