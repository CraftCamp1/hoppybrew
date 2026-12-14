"""A Brewfather-imported batch gets all four kinds of ingredient row (#598).

Until #598 the importer gave a batch ``InventoryYeast`` rows only, so the
planning card, the brew-day workflow and ``consume_ingredients`` saw the
yeast of an imported batch and none of its hops, fermentables or miscs.

These tests run the real importer on a small made-up export:

1. the batch gets a hop, fermentable and misc row for every one in the
   batch's recipe, with the columns ``create_batch`` gives an app-made batch;
2. consuming those rows does not take the import's uses off the ledger a
   second time (#586's ``covered_by_import``);
3. importing again adds no rows to a batch already imported.
"""

import copy
from datetime import datetime, timezone

from sqlalchemy import func, inspect as sa_inspect

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, StockTransaction
from modules import batch_service, brew_losses, inventory_service
from modules.brewfather_importer import import_brewfather_export


def _recipe():
    return {
        "_id": "recipe-1",
        "name": "Imported Pils",
        "author": "Tester",
        "batchSize": 20,
        "boilSize": 25,
        "boilTime": 60,
        "fermentables": [
            {
                "_parent": "ferm-1",
                "name": "Pils Malt",
                "type": "Grain",
                "amount": 4.5,
                "color": 2,
                "potentialPercentage": 81,
                "potential": 1.037,
                "origin": "Germany",
                "supplier": "Maltster",
            }
        ],
        "hops": [
            {
                "_parent": "hop-1",
                "name": "Saaz",
                "amount": 30,
                "alpha": 3.5,
                "use": "Boil",
                "time": 60,
                "type": "Pellet",
                "usage": "Aroma",
                "origin": "Czech Republic",
            },
            {
                "_parent": "hop-1",
                "name": "Saaz",
                "amount": 20,
                "alpha": 3.5,
                "use": "Boil",
                "time": 10,
                "type": "Pellet",
                "usage": "Aroma",
                "origin": "Czech Republic",
            },
        ],
        "yeasts": [
            {
                "_parent": "yeast-1",
                "name": "W-34/70",
                "amount": 2,
                "form": "Dry",
                "type": "Lager",
                "laboratory": "Fermentis",
            }
        ],
        "miscs": [
            {
                "_parent": "misc-1",
                "name": "Irish Moss",
                "amount": 5,
                "use": "Boil",
                "time": 15,
                "type": "Fining",
            }
        ],
    }


def _export(removed=True, batches=1):
    """One of each kind in the inventory and the recipe; ``batches`` brews."""
    recipe = _recipe()
    usage = {
        "batchFermentables": [
            {"_parent": "ferm-1", "name": "Pils Malt", "amount": 4.5}
        ],
        "batchHops": [{"_parent": "hop-1", "name": "Saaz", "amount": 50}],
        "batchYeasts": [{"_parent": "yeast-1", "name": "W-34/70", "amount": 2}],
        "batchMiscs": [{"_parent": "misc-1", "name": "Irish Moss", "amount": 5}],
    }
    for lines in usage.values():
        for line in lines:
            line["removedFromInventory"] = removed
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {
                "fermentables": [
                    {
                        "_id": "ferm-1",
                        "name": "Pils Malt",
                        "type": "Grain",
                        "inventory": 25,
                        "unit": "kg",
                    }
                ],
                "hops": [
                    {
                        "_id": "hop-1",
                        "name": "Saaz",
                        "type": "Pellet",
                        "alpha": 3.5,
                        "inventory": 100,
                        "unit": "g",
                    }
                ],
                "yeasts": [
                    {
                        "_id": "yeast-1",
                        "name": "W-34/70",
                        "type": "Lager",
                        "form": "Dry",
                        "inventory": 5,
                        "unit": "pkg",
                    }
                ],
                "miscs": [
                    {
                        "_id": "misc-1",
                        "name": "Irish Moss",
                        "type": "Fining",
                        "inventory": 50,
                        "unit": "g",
                    }
                ],
            },
            "profiles": {},
            "recipes": [recipe],
            "batches": [
                {
                    "_id": f"batch-{number}",
                    "name": f"Imported Pils {number}",
                    "batchNo": number,
                    "status": "completed",
                    "brewDate": 1713571200000 + number * 86400000,
                    "recipe": copy.deepcopy(recipe),
                    **copy.deepcopy(usage),
                }
                for number in range(1, batches + 1)
            ],
        },
    }


def _import(db, **kwargs):
    import_brewfather_export(db, _export(**kwargs))
    db.commit()
    return db.query(models.Batches).order_by(models.Batches.id).all()


def _stock(db, category):
    return db.query(StockItem).filter(StockItem.category == category).one()


def _uses(db, stock_item_id):
    db.expire_all()
    return (
        db.query(StockTransaction)
        .filter(
            StockTransaction.stock_item_id == stock_item_id,
            StockTransaction.transaction_type == "use",
        )
        .order_by(StockTransaction.id)
        .all()
    )


def _request(*lines):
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


def _every_line(batch):
    """A consume request for every ingredient row of the batch."""
    return _request(
        *[("hop", row.id, row.amount, "g") for row in batch.inventory_hops],
        *[
            ("fermentable", row.id, row.amount, "kg")
            for row in batch.inventory_fermentables
        ],
        *[("yeast", row.id, row.amount, "pkg") for row in batch.inventory_yeasts],
        *[("misc", row.id, row.amount, "g") for row in batch.inventory_miscs],
    )


def _values(row):
    """A row's columns, without its own id and its batch."""
    return {
        attr.key: getattr(row, attr.key)
        for attr in sa_inspect(type(row)).column_attrs
        if attr.key not in {"id", "batch_id"}
    }


# --------------------------------------------------------------------------
# 1. the rows
# --------------------------------------------------------------------------


def test_an_imported_batch_gets_its_hop_fermentable_and_misc_rows(db_session):
    """#598.1: only the yeast was copied into the batch."""
    [batch] = _import(db_session)

    hops = sorted(batch.inventory_hops, key=lambda row: row.id)
    assert [(h.name, h.amount, h.alpha, h.use, h.time) for h in hops] == [
        ("Saaz", 30.0, 3.5, "Boil", 60),
        ("Saaz", 20.0, 3.5, "Boil", 10),
    ]
    [fermentable] = batch.inventory_fermentables
    assert (
        fermentable.name,
        fermentable.amount,
        fermentable.color,
        fermentable.yield_,
    ) == ("Pils Malt", 4.5, 2, 81.0)
    [misc] = batch.inventory_miscs
    assert (misc.name, misc.amount, misc.use, misc.time) == (
        "Irish Moss",
        5.0,
        "Boil",
        15.0,
    )
    [yeast] = batch.inventory_yeasts
    assert (yeast.name, yeast.amount) == ("W-34/70", 2.0)


def test_the_rows_are_the_ones_create_batch_writes_from_the_same_recipe(db_session):
    """Same columns, same values as an app-made batch of the imported recipe:
    the importer and ``create_batch`` share the copy."""
    [imported] = _import(db_session)
    recipe = (
        db_session.query(models.Recipes)
        .filter(models.Recipes.is_batch.is_(False))
        .one()
    )
    made = batch_service.create_batch(
        db_session,
        schemas.BatchCreate(
            recipe_id=recipe.id,
            batch_name="Made here",
            batch_number=2,
            batch_size=20.0,
            brewer="Tester",
            brew_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
        ),
        None,
    )
    db_session.commit()
    db_session.expire_all()

    for attr in (
        "inventory_hops",
        "inventory_fermentables",
        "inventory_yeasts",
        "inventory_miscs",
    ):
        ours = sorted((_values(row) for row in getattr(imported, attr)), key=repr)
        theirs = sorted((_values(row) for row in getattr(made, attr)), key=repr)
        assert ours == theirs, attr


def test_the_import_lines_still_hold_the_stock_item_id(db_session):
    """#586 documented two meanings for ``batch_ingredients.inventory_item_id``:
    the import keeps writing the stock item's id, never an ``Inventory*``
    id, so its rows are read the way #597 reads them."""
    [batch] = _import(db_session)

    lines = {
        (line.inventory_item_type, line.inventory_item_id)
        for line in db_session.query(models.BatchIngredient).filter(
            models.BatchIngredient.batch_id == batch.id
        )
    }
    assert lines == {
        (category, _stock(db_session, category).id)
        for category in ("fermentable", "hop", "yeast", "misc")
    }


# --------------------------------------------------------------------------
# 2. consuming them: not twice
# --------------------------------------------------------------------------


def test_consuming_an_imported_batch_takes_nothing_off_the_ledger_again(db_session):
    """Every line the import took off the stock ledger is skipped: the hops
    (two additions, one import ``use``), the malt, the yeast and the misc."""
    [batch] = _import(db_session, removed=True)
    uses_before = {
        category: [u.id for u in _uses(db_session, _stock(db_session, category).id)]
        for category in ("fermentable", "hop", "yeast", "misc")
    }
    assert all(len(ids) == 1 for ids in uses_before.values())
    hop_amounts = sorted(row.inventory for row in batch.inventory_hops)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _every_line(batch)
    )

    assert result["consumed_count"] == 0
    assert result["ledger_transactions_created"] == 0
    assert result["transactions_created"] == 0
    assert sorted(
        (c["inventory_item_type"], c["inventory_item_id"])
        for c in result["covered_by_import"]
    ) == sorted(
        [("hop", row.id) for row in batch.inventory_hops]
        + [("fermentable", batch.inventory_fermentables[0].id)]
        + [("yeast", batch.inventory_yeasts[0].id)]
        + [("misc", batch.inventory_miscs[0].id)]
    )
    for category, ids in uses_before.items():
        assert [u.id for u in _uses(db_session, _stock(db_session, category).id)] == ids
    # The hop is off the ledger once: 100 g bought, 50 g used by the import.
    assert inventory_service.total_on_hand(db_session, "hop", "Saaz", "g") == 50.0
    db_session.expire_all()
    assert sorted(row.inventory for row in batch.inventory_hops) == hop_amounts


def test_consuming_twice_still_takes_nothing_off_the_ledger(db_session):
    [batch] = _import(db_session, removed=True)
    inventory_service.consume_ingredients(db_session, batch.id, _every_line(batch))

    again = inventory_service.consume_ingredients(
        db_session, batch.id, _every_line(batch)
    )

    assert again["consumed_count"] == 0
    assert len(again["covered_by_import"]) == 5
    assert len(_uses(db_session, _stock(db_session, "hop").id)) == 1


def test_lines_brewfather_did_not_take_off_are_consumed_once(db_session):
    """No import ``use``: the hops come off the ledger by consumption, once,
    even though a hop row's id equals the hop stock item's id (2 on a fresh
    database: the fermentable's stock item is 1)."""
    [batch] = _import(db_session, removed=False)
    hop_stock = _stock(db_session, "hop")
    assert hop_stock.id in {row.id for row in batch.inventory_hops}
    hops = _request(*[("hop", row.id, row.amount, "g") for row in batch.inventory_hops])

    first = inventory_service.consume_ingredients(db_session, batch.id, hops)
    again = inventory_service.consume_ingredients(db_session, batch.id, hops)

    assert first["consumed_count"] == 2
    assert first["already_consumed"] == []
    assert first["covered_by_import"] == []
    assert again["consumed_count"] == 0
    assert len(again["already_consumed"]) == 2
    assert sorted(u.quantity for u in _uses(db_session, hop_stock.id)) == [
        -30.0,
        -20.0,
    ]


# --------------------------------------------------------------------------
# 3. importing again
# --------------------------------------------------------------------------


def test_importing_again_adds_no_rows_to_a_batch_already_imported(db_session):
    """Each batch has its recipe's rows once, however many times the export
    is imported (a re-import makes or skips whole batches, never adds rows
    to an existing one)."""
    [first] = _import(db_session)
    counts = {
        attr: len(getattr(first, attr))
        for attr in (
            "inventory_hops",
            "inventory_fermentables",
            "inventory_yeasts",
            "inventory_miscs",
        )
    }

    import_brewfather_export(db_session, _export())
    db_session.commit()
    db_session.expire_all()

    for batch in db_session.query(models.Batches):
        assert {attr: len(getattr(batch, attr)) for attr in counts} == counts
    assert counts == {
        "inventory_hops": 2,
        "inventory_fermentables": 1,
        "inventory_yeasts": 1,
        "inventory_miscs": 1,
    }


def test_two_batches_of_one_recipe_get_their_own_rows(db_session):
    batches = _import(db_session, batches=2)

    assert len(batches) == 2
    for batch in batches:
        assert len(batch.inventory_hops) == 2
        assert {row.batch_id for row in batch.inventory_hops} == {batch.id}
    assert db_session.query(func.count(models.InventoryHop.id)).scalar() == 4


def test_a_fermentable_added_after_the_boil_stays_out_of_the_mash(db_session):
    """The batch's fermentable rows have no "add after boil" column. Now
    that an imported batch has them, the grain bill still takes the flag
    from the snapshot, so fruit in the fermenter does not count towards the
    mash efficiency (it did not before #598, read from the snapshot)."""
    export = _export()
    fruit = {
        "name": "Raspberry Puree",
        "type": "Fruit",
        "amount": 1.0,
        "potential": 1.01,
        "addAfterBoil": True,
    }
    export["data"]["recipes"][0]["fermentables"].append(dict(fruit))
    export["data"]["batches"][0]["recipe"]["fermentables"].append(dict(fruit))
    import_brewfather_export(db_session, export)
    db_session.commit()
    batch = db_session.query(models.Batches).one()
    assert len(batch.inventory_fermentables) == 2

    bill = brew_losses.batch_grain_bill(batch)

    assert sorted((f.amount_kg, f.after_boil) for f in bill) == [
        (1.0, True),
        (4.5, False),
    ]
    from_snapshot = brew_losses.fermentables_from_rows(batch.recipe.fermentables)
    assert sorted(bill, key=repr) == sorted(from_snapshot, key=repr)
