"""The inventory service, called directly: no ``TestClient``, no HTTP (#305).

``tests/test_endpoints/test_inventory_management.py`` and
``test_batch_inventory_availability.py`` prove the routes still answer the
same; these pin the service functions themselves.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, StockTransaction
from Database.timestamps import utc_now
from modules import inventory_service
from modules.batch_service import BatchNotFound
from modules.inventory_service import (
    BatchIdMismatch,
    InventoryItemNotFound,
    InventoryItemNotInBatch,
    RecipeNotFound,
)


def _batch(db):
    recipe = models.Recipes(name="Stock Recipe", is_batch=True)
    db.add(recipe)
    db.commit()
    batch = models.Batches(
        recipe_id=recipe.id,
        batch_name="Stock Batch",
        batch_number=1,
        batch_size=20.0,
        brewer="Tester",
        brew_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
    )
    db.add(batch)
    db.commit()
    return batch


def _hop(db, batch_id, inventory=10.0, amount=0.5):
    hop = models.InventoryHop(
        name="Cascade", batch_id=batch_id, inventory=inventory, amount=amount
    )
    db.add(hop)
    db.commit()
    return hop


def _consume(batch_id, item_id, quantity, item_type="hop"):
    return schemas.ConsumeIngredientsRequest(
        ingredients=[
            {
                "batch_id": batch_id,
                "inventory_item_id": item_id,
                "inventory_item_type": item_type,
                "quantity_used": quantity,
                "unit": "kg",
            }
        ]
    )


def _ledger(db, name, category, quantity):
    item = StockItem(name=name, category=category, default_unit="kg", is_active=True)
    db.add(item)
    db.commit()
    db.add(
        StockTransaction(
            stock_item_id=item.id,
            transaction_type="purchase",
            quantity=quantity,
            unit="kg",
            transaction_date=utc_now(),
        )
    )
    db.commit()


# --------------------------------------------------------------------------
# reading a stock level
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [(4, 4.0), (2.5, 2.5), ("4.5 kg", 4.5), (True, 0.0), (None, 0.0), ("n/a", 0.0)],
)
def test_parse_numeric_value(value, expected):
    assert inventory_service.parse_numeric_value(value) == expected


def test_inventory_model_for_an_unknown_type_is_a_value_error():
    assert inventory_service.get_inventory_model("hop") is models.InventoryHop
    with pytest.raises(ValueError):
        inventory_service.get_inventory_model("water")


def test_inventory_stock_prefers_inventory_then_amount():
    stock = inventory_service.get_inventory_stock
    assert stock(SimpleNamespace(inventory=3, amount=9)) == 3.0
    assert stock(SimpleNamespace(inventory="2.5 kg", amount=9)) == 2.5
    assert stock(SimpleNamespace(inventory=None, amount=9)) == 9.0
    assert stock(SimpleNamespace(inventory=None, amount=None)) is None
    assert stock(SimpleNamespace()) is None


# --------------------------------------------------------------------------
# consuming
# --------------------------------------------------------------------------


def test_consume_deducts_and_writes_a_transaction(db_session):
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=10.0)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume(batch.id, hop.id, 0.5)
    )

    assert result == {
        "message": "Ingredients consumed successfully",
        "batch_id": batch.id,
        "consumed_count": 1,
        "transactions_created": 1,
        # #222: no "Cascade" hop on the stock ledger, so it is reported.
        "ledger_transactions_created": 0,
        "ledger_skipped": [
            {
                "inventory_item_id": hop.id,
                "inventory_item_type": "hop",
                "name": "Cascade",
                "reason": (
                    "No hop stock item is named 'Cascade', so the stock "
                    "ledger was not changed for it."
                ),
            }
        ],
        "ledger_warnings": [],
        "already_consumed": [],
        # #586: not a Brewfather-imported batch, so nothing is covered.
        "covered_by_import": [],
    }
    # #602: the batch's row is not deducted from; the record says what was used.
    db_session.refresh(hop)
    assert hop.inventory == 10.0
    [txn] = db_session.query(models.InventoryTransaction).all()
    assert txn.quantity_change == -0.5
    assert (txn.quantity_before, txn.quantity_after) == (10.0, 10.0)
    assert txn.notes == "Consumed for batch Stock Batch"


def test_a_short_legacy_copy_no_longer_refuses(db_session):
    """#577: the batch's ``Inventory*`` copy of a stock level decides nothing
    now. It used to refuse ("Insufficient stock for Cascade. Available: 1.0,
    Required: 2.0"). #602: it is not deducted from at all -- it is not a
    stock level -- and the record still says what the line used."""
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=1.0)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume(batch.id, hop.id, 2.0)
    )

    assert result["consumed_count"] == 1
    assert result["transactions_created"] == 1
    db_session.refresh(hop)
    assert hop.inventory == 1.0
    [txn] = db_session.query(models.InventoryTransaction).all()
    assert (txn.quantity_before, txn.quantity_after) == (1.0, 1.0)
    assert txn.quantity_change == -2.0


def test_a_copy_already_below_zero_is_left_where_it_is(db_session):
    """#602: rows consumed before the fix sit below zero. Another use does
    not take one lower, and does not quietly put it back to zero either."""
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=-3.0)

    inventory_service.consume_ingredients(
        db_session, batch.id, _consume(batch.id, hop.id, 2.0)
    )

    db_session.refresh(hop)
    assert hop.inventory == -3.0
    [txn] = db_session.query(models.InventoryTransaction).all()
    assert (txn.quantity_before, txn.quantity_after) == (-3.0, -3.0)
    assert txn.quantity_change == -2.0


def test_consume_a_missing_item_is_refused(db_session):
    batch = _batch(db_session)
    with pytest.raises(InventoryItemNotFound) as caught:
        inventory_service.consume_ingredients(
            db_session, batch.id, _consume(batch.id, 999, 1.0)
        )
    assert caught.value.detail == "Inventory item 999 of type hop not found"


def test_consume_for_a_missing_batch_is_batch_not_found(db_session):
    with pytest.raises(BatchNotFound):
        inventory_service.consume_ingredients(
            db_session, 999, _consume(999, 1, 1.0)
        )


def test_consume_line_without_batch_id_uses_the_path_batch(db_session):
    """#523: a line's ``batch_id`` is optional; the batch is the path's."""
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=10.0)
    request = schemas.ConsumeIngredientsRequest(
        ingredients=[
            {
                "inventory_item_id": hop.id,
                "inventory_item_type": "hop",
                "quantity_used": 2.0,
                "unit": "g",
            }
        ]
    )

    inventory_service.consume_ingredients(db_session, batch.id, request)

    [row] = db_session.query(models.BatchIngredient).all()
    assert row.batch_id == batch.id
    db_session.refresh(hop)
    assert hop.inventory == 10.0  # #602: the batch's row is not deducted from


def test_consume_line_for_another_batch_is_refused_before_writing(db_session):
    """#523: a mismatching line ``batch_id`` used to be ignored silently."""
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=10.0)

    with pytest.raises(BatchIdMismatch) as caught:
        inventory_service.consume_ingredients(
            db_session, batch.id, _consume(batch.id + 1, hop.id, 1.0)
        )

    assert caught.value.detail.startswith(
        f"ingredients[0].batch_id is {batch.id + 1}, but the request is for "
        f"batch {batch.id}."
    )
    assert db_session.query(models.BatchIngredient).count() == 0
    db_session.refresh(hop)
    assert hop.inventory == 10.0


def test_ingredient_tracking_reads_back_what_was_consumed(db_session):
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id)
    inventory_service.consume_ingredients(
        db_session, batch.id, _consume(batch.id, hop.id, 0.5)
    )

    tracking = inventory_service.ingredient_tracking(db_session, batch.id)

    assert tracking.batch_name == "Stock Batch"
    assert len(tracking.consumed_ingredients) == 1
    assert len(tracking.transactions) == 1


# --------------------------------------------------------------------------
# availability
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "available, required, is_available, warning",
    [
        (10.0, 5.0, True, None),
        (6.0, 5.0, True, "low_stock"),
        (4.0, 5.0, False, "out_of_stock"),
    ],
)
def test_availability_entry_warning_levels(available, required, is_available, warning):
    entry = inventory_service.availability_entry(
        1, "hop", "Cascade", available, required, "kg"
    )
    assert entry.is_available is is_available
    assert entry.warning_level == warning


def test_recipe_availability_for_a_missing_recipe(db_session):
    with pytest.raises(RecipeNotFound) as caught:
        inventory_service.recipe_availability(db_session, 999)
    assert caught.value.detail == "Recipe not found"


def test_recipe_availability_reads_the_stock_ledger(db_session):
    recipe = models.Recipes(
        name="Ledger Pale",
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.add(
        models.RecipeFermentable(recipe_id=recipe.id, name="Pale Malt", amount=5.0)
    )
    db_session.commit()
    _ledger(db_session, "pale malt", "fermentable", 20.0)

    [entry] = inventory_service.recipe_availability(db_session, recipe.id)

    assert entry.inventory_item_type == "fermentable"
    assert entry.available_quantity == 20.0
    assert entry.required_quantity == 5.0
    assert entry.is_available is True
    assert entry.warning_level is None
    assert entry.unit == "kg"


def _stock(db, name, category, entries):
    """One stock item with a purchase per ``(quantity, unit)`` in ``entries``."""
    item = StockItem(name=name, category=category, default_unit="g", is_active=True)
    db.add(item)
    db.commit()
    for quantity, unit in entries:
        db.add(
            StockTransaction(
                stock_item_id=item.id,
                transaction_type="purchase",
                quantity=quantity,
                unit=unit,
                transaction_date=utc_now(),
            )
        )
    db.commit()


def test_recipe_availability_answers_hops_in_grams(db_session):
    """#523: hop amounts are grams since #113, so the answer is "g", not "kg",
    and a ledger written partly in kg is converted before it is compared."""
    recipe = models.Recipes(name="Hoppy", version=1, type="All Grain")
    db_session.add(recipe)
    db_session.commit()
    db_session.add(models.RecipeHop(recipe_id=recipe.id, name="Citra", amount=120.0))
    db_session.commit()
    _stock(db_session, "Citra", "hop", [(0.1, "kg"), (50, "g"), (-20, "g")])

    [entry] = inventory_service.recipe_availability(db_session, recipe.id)

    assert entry.inventory_item_type == "hop"
    assert entry.unit == "g"
    assert entry.available_quantity == pytest.approx(130.0)
    assert entry.required_quantity == 120.0
    assert entry.is_available is True
    assert entry.warning_level == "low_stock"


@pytest.mark.parametrize(
    "quantity, from_unit, to_unit, expected",
    [
        (0.1, "kg", "g", 100.0),
        (250, "g", "kg", 0.25),
        (1, " KG ", "g", 1000.0),
        (1, "oz", "g", 28.349523125),
        (1, "lb", "kg", 0.45359237),
        (5, "ml", "g", None),
        (1, "pkg", "g", None),
        (1, None, "g", None),
    ],
)
def test_convert_mass(quantity, from_unit, to_unit, expected):
    result = inventory_service.convert_mass(quantity, from_unit, to_unit)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


def test_total_on_hand_keeps_a_non_mass_unit_as_written(db_session):
    _stock(db_session, "Lactic Acid", "misc", [(10, "ml"), (5, "g")])
    assert inventory_service.total_on_hand(db_session, "misc", "Lactic Acid") == 15.0
    # Asked for grams, ml cannot convert and is counted as written.
    assert inventory_service.total_on_hand(
        db_session, "misc", "Lactic Acid", "g"
    ) == 15.0


# --------------------------------------------------------------------------
# #222: consuming a batch's ingredients writes the stock ledger
# --------------------------------------------------------------------------


def _brew_setup(db, hop_amount=50.0, purchased=120.0, stock_unit="g"):
    """A recipe with one hop, its stock on the ledger, and a batch of it.

    The batch is made by ``create_batch``, so its ``InventoryHop`` row is the
    copy a real batch consumes from.
    """
    from modules import batch_service

    recipe = models.Recipes(name="Ledger IPA", version=1, type="All Grain")
    db.add(recipe)
    db.commit()
    db.add(
        models.RecipeHop(
            recipe_id=recipe.id, name="Cascade", amount=hop_amount, inventory=500.0
        )
    )
    db.commit()
    stock = StockItem(
        name="cascade", category="hop", default_unit=stock_unit, is_active=True
    )
    db.add(stock)
    db.commit()
    db.add(
        StockTransaction(
            stock_item_id=stock.id,
            transaction_type="purchase",
            quantity=purchased,
            unit=stock_unit,
            transaction_date=utc_now(),
        )
    )
    db.commit()
    batch = batch_service.create_batch(
        db,
        schemas.BatchCreate(
            recipe_id=recipe.id,
            batch_name="Ledger Brew",
            batch_number=1,
            batch_size=20.0,
            brewer="Tester",
            brew_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
        ),
        None,
    )
    db.commit()
    (hop,) = batch.inventory_hops
    return recipe, stock, batch, hop


def _consume_line(item_id, quantity, unit="g", item_type="hop"):
    return schemas.ConsumeIngredientsRequest(
        ingredients=[
            {
                "inventory_item_id": item_id,
                "inventory_item_type": item_type,
                "quantity_used": quantity,
                "unit": unit,
            }
        ]
    )


def _uses(db, stock_item_id):
    db.expire_all()
    return (
        db.query(StockTransaction)
        .filter(
            StockTransaction.stock_item_id == stock_item_id,
            StockTransaction.transaction_type == "use",
        )
        .all()
    )


def test_consuming_lowers_the_ledger_and_the_availability_check(db_session):
    """#222: brewing took stock off the batch's own copy only; the ledger and
    the availability check (which reads the ledger) never moved."""
    recipe, stock, batch, hop = _brew_setup(db_session)
    [before] = inventory_service.recipe_availability(db_session, recipe.id)
    assert before.available_quantity == 120.0

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0)
    )

    assert result["ledger_transactions_created"] == 1
    assert result["ledger_skipped"] == []
    [use] = _uses(db_session, stock.id)
    assert (use.quantity, use.unit, use.batch_id) == (-50.0, "g", batch.id)
    assert use.created_by == "consume_ingredients"
    assert use.notes == f"Consumed for batch Ledger Brew (hop {hop.id})"
    [after] = inventory_service.recipe_availability(db_session, recipe.id)
    assert after.available_quantity == 70.0
    # The batch's row keeps the recipe's figure (#602): only the ledger moves.
    db_session.refresh(hop)
    assert hop.inventory == 500.0


def test_consuming_twice_deducts_once(db_session):
    """#222: a second consume of the same line (a double tap, a retry) is
    reported and deducts nothing, from the ledger or the legacy copy."""
    recipe, stock, batch, hop = _brew_setup(db_session)
    inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0)
    )

    again = inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0)
    )

    assert again["consumed_count"] == 0
    assert again["ledger_transactions_created"] == 0
    assert again["already_consumed"] == [
        {"inventory_item_id": hop.id, "inventory_item_type": "hop", "name": "Cascade"}
    ]
    assert again["message"].startswith("Nothing consumed")
    assert len(_uses(db_session, stock.id)) == 1
    db_session.refresh(hop)
    assert hop.inventory == 500.0
    assert db_session.query(models.BatchIngredient).count() == 1
    assert db_session.query(models.InventoryTransaction).count() == 1
    [after] = inventory_service.recipe_availability(db_session, recipe.id)
    assert after.available_quantity == 70.0


def test_the_same_line_twice_in_one_request_is_consumed_once(db_session):
    _recipe, stock, batch, hop = _brew_setup(db_session)
    line = {
        "inventory_item_id": hop.id,
        "inventory_item_type": "hop",
        "quantity_used": 50.0,
        "unit": "g",
    }

    result = inventory_service.consume_ingredients(
        db_session,
        batch.id,
        schemas.ConsumeIngredientsRequest(ingredients=[line, line]),
    )

    assert (result["consumed_count"], len(result["already_consumed"])) == (1, 1)
    assert len(_uses(db_session, stock.id)) == 1


def test_consumption_is_written_in_the_stock_items_unit(db_session):
    """A stock item's balance is a plain sum, so 50 g out of an item counted
    in kg is -0.05 kg, and the availability check still reads 70 g."""
    recipe, stock, batch, hop = _brew_setup(
        db_session, purchased=0.12, stock_unit="kg"
    )

    inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0, unit="g")
    )

    [use] = _uses(db_session, stock.id)
    assert (use.quantity, use.unit) == (pytest.approx(-0.05), "kg")
    [after] = inventory_service.recipe_availability(db_session, recipe.id)
    assert after.available_quantity == pytest.approx(70.0)


def test_an_ingredient_without_a_stock_item_is_skipped_and_reported(db_session):
    """No stock item is invented; the line is consumed as before."""
    _recipe, stock, batch, hop = _brew_setup(db_session)
    stock.name = "Citra"
    db_session.commit()

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0)
    )

    assert result["consumed_count"] == 1
    assert result["ledger_transactions_created"] == 0
    [skipped] = result["ledger_skipped"]
    assert skipped["name"] == "Cascade"
    assert skipped["reason"].startswith("No hop stock item is named 'Cascade'")
    assert db_session.query(StockTransaction).filter_by(
        transaction_type="use"
    ).count() == 0
    db_session.refresh(hop)
    assert hop.inventory == 500.0


def test_a_unit_the_stock_item_cannot_count_in_is_skipped(db_session):
    _recipe, stock, batch, hop = _brew_setup(db_session)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 1.0, unit="pkg")
    )

    [skipped] = result["ledger_skipped"]
    assert skipped["reason"] == (
        "Used in 'pkg', but the stock item 'cascade' is counted in 'g', so "
        "the stock ledger was not changed for it."
    )
    assert _uses(db_session, stock.id) == []


def test_matching_stock_item_prefers_an_active_then_the_oldest(db_session):
    old_inactive = StockItem(
        name="Cascade", category="hop", default_unit="g", is_active=False
    )
    active = StockItem(name="CASCADE", category="hop", default_unit="g", is_active=True)
    later = StockItem(name="cascade", category="hop", default_unit="g", is_active=True)
    other_type = StockItem(name="Cascade", category="misc", default_unit="g")
    db_session.add_all([old_inactive, active, later, other_type])
    db_session.commit()

    found = inventory_service.matching_stock_item(db_session, "hop", " Cascade ")

    assert found.id == active.id
    assert inventory_service.matching_stock_item(db_session, "hop", "") is None
    assert inventory_service.matching_stock_item(db_session, "yeast", "Cascade") is None


# --------------------------------------------------------------------------
# #577: the ledger decides "enough", lines stay in their batch, tracking
# --------------------------------------------------------------------------

_RECIPE_MODELS = {
    "hop": models.RecipeHop,
    "fermentable": models.RecipeFermentable,
    "yeast": models.RecipeYeast,
    "misc": models.RecipeMisc,
}


def _brew(db, lines, stock=(), batches=1):
    """A recipe of ``lines`` ``[(type, name, amount)]`` with **no stock level
    recorded** (``inventory`` NULL, as on most recipes), the ledger's
    ``stock`` ``[(category, name, quantity, unit)]`` (one stock item and one
    purchase each), and ``batches`` batches made by ``create_batch``.
    """
    from modules import batch_service

    recipe = models.Recipes(name="Ledger Saison", version=1, type="All Grain")
    db.add(recipe)
    db.commit()
    for item_type, name, amount in lines:
        db.add(_RECIPE_MODELS[item_type](recipe_id=recipe.id, name=name, amount=amount))
    db.commit()
    items = []
    for category, name, quantity, unit in stock:
        item = StockItem(name=name, category=category, default_unit=unit, is_active=True)
        db.add(item)
        db.commit()
        db.add(
            StockTransaction(
                stock_item_id=item.id,
                transaction_type="purchase",
                quantity=quantity,
                unit=unit,
                transaction_date=utc_now(),
            )
        )
        db.commit()
        items.append(item)
    made = []
    for number in range(1, batches + 1):
        made.append(
            batch_service.create_batch(
                db,
                schemas.BatchCreate(
                    recipe_id=recipe.id,
                    batch_name=f"Saison {number}",
                    batch_number=number,
                    batch_size=20.0,
                    brewer="Tester",
                    brew_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
                ),
                None,
            )
        )
    db.commit()
    return recipe, items, made


def _lines(*lines):
    return schemas.ConsumeIngredientsRequest(
        ingredients=[
            {
                "inventory_item_id": item_id,
                "inventory_item_type": item_type,
                "quantity_used": quantity,
                "unit": unit,
            }
            for item_type, item_id, quantity, unit in lines
        ]
    )


@pytest.mark.parametrize(
    "item_type, name, relation",
    [("hop", "Saaz", "inventory_hops"), ("misc", "Coriander", "inventory_miscs")],
)
def test_no_recipe_stock_level_no_longer_refuses(db_session, item_type, name, relation):
    """#577: ``create_batch`` writes 0.0 into the batch's copy of a hop or
    misc whose recipe recorded no stock level, and the old check refused it
    ("Insufficient stock for Saaz. Available: 0.0") whatever the ledger held."""
    recipe, [stock], [batch] = _brew(
        db_session, [(item_type, name, 50.0)], [(item_type, name, 120.0, "g")]
    )
    [row] = getattr(batch, relation)
    assert row.inventory == 0.0

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines((item_type, row.id, 50.0, "g"))
    )

    assert result["consumed_count"] == 1
    assert result["ledger_transactions_created"] == 1
    assert result["ledger_warnings"] == []
    [use] = _uses(db_session, stock.id)
    assert use.quantity == -50.0
    [after] = inventory_service.recipe_availability(db_session, recipe.id)
    assert after.available_quantity == 70.0


def test_too_little_on_the_ledger_is_consumed_with_a_warning(db_session):
    """#577: the ledger goes negative, as every other use lets it, and the
    response says so per ingredient; a stock count puts a wrong figure right."""
    from modules import stock_ledger_service

    _recipe, [stock], [batch] = _brew(
        db_session, [("hop", "Saaz", 50.0)], [("hop", "Saaz", 30.0, "g")]
    )
    [hop] = batch.inventory_hops

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines(("hop", hop.id, 50.0, "g"))
    )

    assert result["consumed_count"] == 1
    assert result["ledger_warnings"] == [
        {
            "inventory_item_id": hop.id,
            "inventory_item_type": "hop",
            "name": "Saaz",
            "stock_item_id": stock.id,
            "on_hand": 30.0,
            "used": 50.0,
            "on_hand_after": -20.0,
            "unit": "g",
            "message": (
                "The stock ledger had 30 g of Saaz and 50 g was used, so it now "
                "shows -20 g. Consumed anyway: the brew used it. If the ledger "
                "was wrong, correct it with a stock count."
            ),
        }
    ]
    balance = stock_ledger_service.get_stock_balance(db_session, stock.id)
    assert balance["current_stock"] == -20.0


def test_two_lines_of_one_hop_are_checked_against_what_the_first_left(db_session):
    _recipe, [stock], [batch] = _brew(
        db_session,
        [("hop", "Saaz", 50.0), ("hop", "Saaz", 50.0)],
        [("hop", "Saaz", 0.08, "kg")],
    )
    bittering, dry_hop = sorted(batch.inventory_hops, key=lambda row: row.id)

    result = inventory_service.consume_ingredients(
        db_session,
        batch.id,
        _lines(("hop", bittering.id, 50.0, "g"), ("hop", dry_hop.id, 50.0, "g")),
    )

    assert result["ledger_transactions_created"] == 2
    [warning] = result["ledger_warnings"]
    assert warning["inventory_item_id"] == dry_hop.id
    # In the stock item's unit, kg.
    assert (warning["on_hand"], warning["used"], warning["unit"]) == (
        pytest.approx(0.03),
        pytest.approx(0.05),
        "kg",
    )


def test_enough_is_counted_over_every_matching_stock_item(db_session):
    """The same sum as the availability check: two "Saaz" items of 40 g are
    80 g, so 50 g is no warning (the use is taken off the older one)."""
    _recipe, [older, newer], [batch] = _brew(
        db_session,
        [("hop", "Saaz", 50.0)],
        [("hop", "Saaz", 40.0, "g"), ("hop", "saaz", 40.0, "g")],
    )
    [hop] = batch.inventory_hops

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines(("hop", hop.id, 50.0, "g"))
    )

    assert result["ledger_warnings"] == []
    assert len(_uses(db_session, older.id)) == 1
    assert _uses(db_session, newer.id) == []


def test_no_stock_item_and_a_zero_copy_is_consumed_and_skipped(db_session):
    """#577: legacy behaviour for a line the ledger has no item for -- it is
    consumed and reported -- even when its batch copy says 0.0."""
    _recipe, _items, [batch] = _brew(db_session, [("misc", "Coriander", 15.0)])
    [misc] = batch.inventory_miscs

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines(("misc", misc.id, 15.0, "g"))
    )

    assert result["consumed_count"] == 1
    assert result["ledger_warnings"] == []
    [skipped] = result["ledger_skipped"]
    assert skipped["reason"] == (
        "No misc stock item is named 'Coriander', so the stock ledger was not "
        "changed for it."
    )
    # #602: the copy started at 0.0 and stays there instead of reading -15.
    db_session.refresh(misc)
    assert misc.inventory == 0.0
    # The legacy record is still written: with no stock item it is the only
    # thing beside the ``batch_ingredients`` row that says this was consumed.
    assert result["transactions_created"] == 1
    [txn] = db_session.query(models.InventoryTransaction).all()
    assert (txn.quantity_before, txn.quantity_after) == (0.0, 0.0)
    assert txn.quantity_change == -15.0


@pytest.mark.parametrize(
    "item_type, name, relation",
    [("hop", "Saaz", "inventory_hops"), ("misc", "Coriander", "inventory_miscs")],
)
def test_a_zero_copy_stays_at_zero_and_tracking_is_whole(
    db_session, item_type, name, relation
):
    """#602 item 2: a hop or misc batch row starts at 0.0 (``create_batch``
    writes that when the recipe recorded no stock level), so consuming it
    took the copy to -50. The copy now stays at 0.0; the ledger still goes
    down, and the tracking view still has its one entry with all three
    records behind it."""
    _recipe, [stock], [batch] = _brew(
        db_session, [(item_type, name, 50.0)], [(item_type, name, 120.0, "g")]
    )
    [row] = getattr(batch, relation)
    assert row.inventory == 0.0

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines((item_type, row.id, 50.0, "g"))
    )

    db_session.refresh(row)
    assert row.inventory == 0.0
    assert result["consumed_count"] == 1
    assert result["transactions_created"] == 1
    assert result["ledger_transactions_created"] == 1
    [use] = _uses(db_session, stock.id)
    assert use.quantity == -50.0

    tracking = inventory_service.ingredient_tracking(db_session, batch.id)
    [legacy] = tracking.transactions
    assert legacy.quantity_change == -50.0
    assert (legacy.quantity_before, legacy.quantity_after) == (0.0, 0.0)
    [entry] = tracking.consumption
    assert entry.source == "both"
    assert entry.name == name
    assert (entry.quantity_used, entry.unit) == (50.0, "g")
    assert entry.inventory_transaction_id == legacy.id
    assert entry.stock_transaction_id == use.id
    assert entry.batch_ingredient_id == tracking.consumed_ingredients[0].id

    # And it is still once per line: nothing moves on a second request.
    again = inventory_service.consume_ingredients(
        db_session, batch.id, _lines((item_type, row.id, 50.0, "g"))
    )
    assert again["consumed_count"] == 0
    assert len(again["already_consumed"]) == 1
    db_session.refresh(row)
    assert row.inventory == 0.0


def test_a_line_of_another_batch_is_refused_and_nothing_is_written(db_session):
    """#577: a line could name another batch's ``Inventory*`` row and it was
    consumed under this batch -- off the other batch's copy, onto this
    batch's ledger use."""
    _recipe, [stock], [mine, theirs] = _brew(
        db_session,
        [("hop", "Saaz", 50.0), ("fermentable", "Pilsner", 4.0)],
        [("hop", "Saaz", 120.0, "g")],
        batches=2,
    )
    [my_malt] = mine.inventory_fermentables
    [their_hop] = theirs.inventory_hops
    mine_id, theirs_id = mine.id, theirs.id

    with pytest.raises(InventoryItemNotInBatch) as caught:
        inventory_service.consume_ingredients(
            db_session,
            mine_id,
            _lines(
                ("fermentable", my_malt.id, 4.0, "kg"),
                ("hop", their_hop.id, 50.0, "g"),
            ),
        )

    assert caught.value.detail == (
        f"hop {their_hop.id} ('Saaz') is not an ingredient of batch {mine_id}: "
        f"it belongs to batch {theirs_id}. Nothing was consumed. Consume each "
        "ingredient from its own batch."
    )
    db_session.rollback()
    assert db_session.query(models.BatchIngredient).count() == 0
    assert db_session.query(models.InventoryTransaction).count() == 0
    assert _uses(db_session, stock.id) == []
    db_session.refresh(their_hop)
    db_session.refresh(my_malt)
    assert (their_hop.inventory, my_malt.inventory) == (0.0, None)


def test_a_line_of_no_batch_is_refused(db_session):
    _recipe, _items, [batch] = _brew(db_session, [("hop", "Saaz", 50.0)])
    loose = models.InventoryHop(name="Saaz", batch_id=None, inventory=100.0)
    db_session.add(loose)
    db_session.commit()

    with pytest.raises(InventoryItemNotInBatch) as caught:
        inventory_service.consume_ingredients(
            db_session, batch.id, _lines(("hop", loose.id, 50.0, "g"))
        )

    assert "it belongs to no batch" in caught.value.detail


def test_tracking_shows_a_consumed_line_once_with_both_records(db_session):
    """#577: the ledger ``use`` is in the tracking view, and a line consumed
    since #222 -- a ``batch_ingredients`` row, a legacy transaction and a
    ledger use -- is one entry, not two."""
    _recipe, stock, batch, hop = _brew_setup(db_session)
    inventory_service.consume_ingredients(
        db_session, batch.id, _consume_line(hop.id, 50.0)
    )
    [line] = db_session.query(models.BatchIngredient).all()
    [legacy] = db_session.query(models.InventoryTransaction).all()
    [use] = _uses(db_session, stock.id)

    tracking = inventory_service.ingredient_tracking(db_session, batch.id)

    [ledger_row] = tracking.ledger_transactions
    assert (ledger_row.id, ledger_row.stock_item_name, ledger_row.quantity) == (
        use.id,
        "cascade",
        -50.0,
    )
    assert ledger_row.created_by == "consume_ingredients"
    [entry] = tracking.consumption
    assert entry.model_dump() == {
        "source": "both",
        "inventory_item_type": "hop",
        "inventory_item_id": hop.id,
        "name": "Cascade",
        "quantity_used": 50.0,
        "unit": "g",
        "consumed_at": line.created_at,
        "batch_ingredient_id": line.id,
        "inventory_transaction_id": legacy.id,
        "stock_transaction_id": use.id,
        "stock_item_id": stock.id,
        "stock_quantity": -50.0,
        "stock_unit": "g",
    }
    # The legacy lists are as they were.
    assert len(tracking.consumed_ingredients) == 1
    assert len(tracking.transactions) == 1


def test_tracking_lists_a_skipped_line_and_a_use_of_no_line(db_session):
    """A line left off the ledger is ``legacy``; a use recorded with the batch
    on ``POST /inventory/usage`` is no line's and is ``ledger``."""
    from modules import stock_ledger_service

    _recipe, [stock], [batch] = _brew(
        db_session,
        [("hop", "Saaz", 50.0), ("misc", "Coriander", 15.0)],
        [("hop", "Saaz", 120.0, "g")],
    )
    [misc] = batch.inventory_miscs
    inventory_service.consume_ingredients(
        db_session, batch.id, _lines(("misc", misc.id, 15.0, "g"))
    )
    stock_ledger_service.record_usage(
        db_session,
        schemas.UsageTransaction(
            stock_item_id=stock.id, quantity=10.0, unit="g", batch_id=batch.id
        ),
    )

    tracking = inventory_service.ingredient_tracking(db_session, batch.id)

    assert [
        (e.source, e.inventory_item_type, e.name, e.quantity_used, e.unit)
        for e in tracking.consumption
    ] == [
        ("legacy", "misc", "Coriander", 15.0, "g"),
        ("ledger", "hop", "Saaz", 10.0, "g"),
    ]
    assert tracking.consumption[1].inventory_item_id is None
    assert len(tracking.ledger_transactions) == 1


def test_tracking_pairs_a_brewfather_imported_use_with_its_line(db_session):
    """The importer writes a ``batch_ingredients`` row (with the stock item's
    id) beside each ``use``: one entry, not two."""
    _recipe, [stock], [batch] = _brew(
        db_session, [("hop", "Saaz", 30.0)], [("hop", "Saaz", 120.0, "g")]
    )
    db_session.add_all(
        [
            models.BatchIngredient(
                batch_id=batch.id,
                inventory_item_id=stock.id,
                inventory_item_type="hop",
                quantity_used=30.0,
                unit="g",
            ),
            StockTransaction(
                stock_item_id=stock.id,
                transaction_type="use",
                quantity=-30.0,
                unit="g",
                batch_id=batch.id,
                transaction_date=utc_now(),
                notes="Consumed by batch #1 (Saison 1)",
                created_by="brewfather_importer",
            ),
        ]
    )
    db_session.commit()

    [entry] = inventory_service.ingredient_tracking(db_session, batch.id).consumption

    assert (entry.source, entry.name, entry.quantity_used) == ("both", "Saaz", 30.0)
    assert entry.inventory_transaction_id is None


# --------------------------------------------------------------------------
# #602 item 2: consuming a line leaves the batch's own row alone
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "item_type, name, relation",
    [
        ("hop", "Saaz", "inventory_hops"),
        ("misc", "Coriander", "inventory_miscs"),
        ("fermentable", "Pilsner", "inventory_fermentables"),
        ("yeast", "US-05", "inventory_yeasts"),
    ],
)
def test_consuming_a_line_changes_nothing_on_the_batch_row(
    db_session, item_type, name, relation
):
    """#602 item 2: the legacy deduction is gone. A batch's ``Inventory*``
    row is the batch's recipe line, not a stock level: what was used goes
    on the ledger, the ``batch_ingredients`` row and the legacy record, and
    the row keeps what ``create_batch`` copied. For a yeast that mattered
    most: it has no ``inventory`` column, so the deduction wrote ``amount``,
    and consuming the one packet the batch plans set its pitch to 0."""
    _recipe, [stock], [batch] = _brew(
        db_session, [(item_type, name, 1.0)], [(item_type, name, 5.0, "pkg")]
    )
    [row] = getattr(batch, relation)
    before = {
        column: getattr(row, column)
        for column in ("amount", "inventory")
        if hasattr(row, column)
    }

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _lines((item_type, row.id, 1.0, "pkg"))
    )

    assert result["consumed_count"] == 1
    assert result["ledger_transactions_created"] == 1
    db_session.expire_all()
    row = db_session.get(type(row), row.id)
    assert {column: getattr(row, column) for column in before} == before
    [use] = _uses(db_session, stock.id)
    assert use.quantity == -1.0


def test_the_legacy_record_says_what_was_used_and_that_the_copy_held(db_session):
    """#602 item 2: the record is still written -- ``_consumption_records``
    and the tracking view read it -- with what the line used, and the copy's
    level before and after, which is now the same number."""
    batch = _batch(db_session)
    hop = _hop(db_session, batch.id, inventory=10.0)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _consume(batch.id, hop.id, 12.0)
    )

    assert result["transactions_created"] == 1
    db_session.refresh(hop)
    assert hop.inventory == 10.0
    [txn] = db_session.query(models.InventoryTransaction).all()
    assert txn.quantity_change == -12.0
    assert (txn.quantity_before, txn.quantity_after) == (10.0, 10.0)
