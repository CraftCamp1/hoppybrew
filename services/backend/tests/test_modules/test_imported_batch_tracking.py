"""The tracking view on a Brewfather-imported batch, when ids clash (#598.2).

An imported batch's ``batch_ingredients`` rows hold two kinds of id in
``inventory_item_id`` (#586): the import's rows hold a **stock item's** id,
consumption's rows hold the batch's ``Inventory*`` row id. On a fresh
database the yeast stock item and the batch's ``InventoryYeast`` row are both
id 1, so an import row and a consumed line can both read ``(yeast, 1)``.

``ingredient_tracking`` paired a line with its legacy ``InventoryTransaction``
by ``(type, id)`` in id order, and ``_pair_ledger_rows`` paired a
consumption ``use`` by its ``(yeast 1)`` tag the same way. The import's row
comes first, so it took the consumption's records and the line really
consumed showed none. These tests pin that each record goes to its own kind
of line: consumption records to consumed lines, import uses to import lines.
"""

import copy
from types import SimpleNamespace

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, StockTransaction
from modules import inventory_service
from modules.brewfather_importer import import_brewfather_export


def _export(removed=False, yeast_name="US-05", inventory_name="US-05"):
    """One yeast in the inventory, one recipe and one batch using it."""
    recipe = {
        "_id": "recipe-1",
        "name": "Imported Pale",
        "author": "Tester",
        "batchSize": 20,
        "boilSize": 25,
        "boilTime": 60,
        "fermentables": [],
        "hops": [],
        "yeasts": [
            {
                "_parent": "yeast-1",
                "name": yeast_name,
                "amount": 1,
                "form": "Dry",
                "type": "Ale",
            }
        ],
        "miscs": [],
    }
    return {
        "_type": "Brewfather_Export_User_1",
        "data": {
            "inventory": {
                "fermentables": [],
                "hops": [],
                "yeasts": [
                    {
                        "_id": "yeast-1",
                        "name": inventory_name,
                        "type": "Ale",
                        "form": "Dry",
                        "inventory": 3,
                        "unit": "pkg",
                    }
                ],
                "miscs": [],
            },
            "profiles": {},
            "recipes": [recipe],
            "batches": [
                {
                    "_id": "batch-1",
                    "name": "Imported Pale 1",
                    "batchNo": 1,
                    "status": "completed",
                    "brewDate": 1713571200000,
                    "recipe": copy.deepcopy(recipe),
                    "batchFermentables": [],
                    "batchHops": [],
                    "batchYeasts": [
                        {
                            "_parent": "yeast-1",
                            "name": yeast_name,
                            "amount": 1,
                            "removedFromInventory": removed,
                        }
                    ],
                    "batchMiscs": [],
                }
            ],
        },
    }


def _import_and_consume(db, **kwargs):
    """Import, then consume the batch's yeast: two lines on ``(yeast, 1)``."""
    import_brewfather_export(db, _export(**kwargs))
    db.commit()
    batch = db.query(models.Batches).one()
    (yeast,) = batch.inventory_yeasts
    stock = db.query(StockItem).filter(StockItem.category == "yeast").one()
    assert yeast.id == stock.id
    result = inventory_service.consume_ingredients(
        db,
        batch.id,
        schemas.ConsumeIngredientsRequest(
            ingredients=[
                {
                    "inventory_item_id": yeast.id,
                    "inventory_item_type": "yeast",
                    "quantity_used": 1.0,
                    "unit": "pkg",
                }
            ]
        ),
    )
    assert result["consumed_count"] == 1
    db.expire_all()
    import_line, consumed_line = (
        db.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch.id)
        .order_by(models.BatchIngredient.id)
        .all()
    )
    assert (import_line.inventory_item_type, import_line.inventory_item_id) == (
        consumed_line.inventory_item_type,
        consumed_line.inventory_item_id,
    )
    return batch, stock, import_line, consumed_line


def _entries(db, batch_id):
    tracking = inventory_service.ingredient_tracking(db, batch_id)
    return tracking, {
        entry.batch_ingredient_id: entry
        for entry in tracking.consumption
        if entry.batch_ingredient_id is not None
    }


def test_the_consumed_line_keeps_its_own_records(db_session):
    """#598.2: the import's row (lower id) took the consumption's legacy
    transaction and its tagged ledger ``use``."""
    batch, stock, import_line, consumed_line = _import_and_consume(db_session)
    [legacy] = (
        db_session.query(models.InventoryTransaction)
        .filter(models.InventoryTransaction.reference_id == batch.id)
        .all()
    )
    [use] = (
        db_session.query(StockTransaction)
        .filter(
            StockTransaction.batch_id == batch.id,
            StockTransaction.transaction_type == "use",
        )
        .all()
    )
    assert use.created_by == "consume_ingredients"

    tracking, entries = _entries(db_session, batch.id)

    consumed = entries[consumed_line.id]
    assert consumed.inventory_transaction_id == legacy.id
    assert consumed.stock_transaction_id == use.id
    assert consumed.source == "both"
    imported = entries[import_line.id]
    assert imported.inventory_transaction_id is None
    assert imported.stock_transaction_id is None
    assert imported.source == "legacy"
    # One entry per use: two lines, no unpaired ledger entry.
    assert len(tracking.consumption) == 2


def test_the_import_line_is_named_by_its_stock_item(db_session):
    """The import's row names a stock item, not the batch's ``Inventory*``
    row with the same id: its name is the stock item's."""
    batch, stock, import_line, consumed_line = _import_and_consume(
        db_session, yeast_name="US-05", inventory_name="Safale US-05"
    )

    _tracking, entries = _entries(db_session, batch.id)

    assert entries[import_line.id].name == "Safale US-05"
    assert entries[import_line.id].inventory_transaction_id is None
    assert entries[consumed_line.id].name == "US-05"
    assert entries[consumed_line.id].inventory_transaction_id is not None


def test_an_import_use_pairs_with_the_import_line(db_session):
    """The import's ``use`` and its row are one entry; a later consumption of
    a renamed line on the same ``(yeast, 1)`` keeps its legacy record."""
    import_brewfather_export(db_session, _export(removed=True))
    db_session.commit()
    batch = db_session.query(models.Batches).one()
    (yeast,) = batch.inventory_yeasts
    # Renamed in planning, so the import's use does not cover it.
    yeast.name = "House slurry"
    db_session.commit()
    inventory_service.consume_ingredients(
        db_session,
        batch.id,
        schemas.ConsumeIngredientsRequest(
            ingredients=[
                {
                    "inventory_item_id": yeast.id,
                    "inventory_item_type": "yeast",
                    "quantity_used": 1.0,
                    "unit": "pkg",
                }
            ]
        ),
    )
    db_session.expire_all()
    import_line, consumed_line = (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch.id)
        .order_by(models.BatchIngredient.id)
        .all()
    )
    [import_use] = (
        db_session.query(StockTransaction)
        .filter(
            StockTransaction.batch_id == batch.id,
            StockTransaction.transaction_type == "use",
        )
        .all()
    )

    tracking, entries = _entries(db_session, batch.id)

    assert entries[import_line.id].stock_transaction_id == import_use.id
    assert entries[import_line.id].inventory_transaction_id is None
    assert entries[consumed_line.id].stock_transaction_id is None
    assert entries[consumed_line.id].inventory_transaction_id is not None
    assert entries[consumed_line.id].name == "House slurry"
    assert len(tracking.consumption) == 2


def _line(line_id, item_type, item_id, quantity, unit):
    return SimpleNamespace(
        id=line_id,
        inventory_item_type=item_type,
        inventory_item_id=item_id,
        quantity_used=quantity,
        unit=unit,
    )


def test_an_import_use_never_takes_a_consumed_line():
    """Quantity, unit, type and id all agree, but the line is consumption's:
    the import's ``use`` stays unpaired rather than take it."""
    consumed = _line(7, "yeast", 1, 1.0, "pkg")
    stock = SimpleNamespace(id=1, category="yeast", name="US-05")
    import_use = SimpleNamespace(
        id=3,
        created_by="brewfather_importer",
        notes="Consumed by batch #1 (Imported Pale 1)",
        stock_item_id=1,
        quantity=-1.0,
        unit="pkg",
    )

    paired = inventory_service._pair_ledger_rows(
        [consumed], [(import_use, stock)], import_line_ids=set()
    )

    assert paired == {}


def test_a_consumption_use_never_takes_an_import_line():
    """The tag names ``(yeast 1)``; the import's line on ``(yeast, 1)`` comes
    first but is not the one consumed."""
    imported = _line(5, "yeast", 1, 1.0, "pkg")
    consumed = _line(7, "yeast", 1, 1.0, "pkg")
    stock = SimpleNamespace(id=1, category="yeast", name="US-05")
    use = SimpleNamespace(
        id=9,
        created_by="consume_ingredients",
        notes="Consumed for batch Imported Pale 1 (yeast 1)",
        stock_item_id=1,
        quantity=-1.0,
        unit="pkg",
    )

    paired = inventory_service._pair_ledger_rows(
        [imported, consumed], [(use, stock)], import_line_ids={5}
    )

    assert paired == {9: consumed}
