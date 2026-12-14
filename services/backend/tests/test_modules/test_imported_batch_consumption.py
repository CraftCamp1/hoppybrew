"""Consuming ingredients on a Brewfather-imported batch (#586).

The importer writes one ``batch_ingredients`` row per Brewfather usage line,
with the **stock item's** id in ``inventory_item_id``, and, when Brewfather
had taken the line off its inventory, a ledger ``use`` for it. Consumption
reads ``batch_ingredients`` as "this ``Inventory*`` row was consumed", and
writes its own ledger ``use``. These tests run the real importer, then
``consume_ingredients``:

1. an import row is not mistaken for a consumed line whose ``Inventory*`` id
   happens to equal the stock item's id;
2. a line the import already took off the stock ledger is not taken off again.
"""

import copy
from datetime import datetime, timezone

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, StockTransaction
from modules import inventory_service
from modules.brewfather_importer import import_brewfather_export


def _export(removed=True, yeast_name="US-05", inventory_name="US-05"):
    """One yeast in the inventory, one recipe using it, one brewed batch.

    Only the yeast is in the inventory, so on a fresh database its stock item
    and the batch's ``InventoryYeast`` row both get id 1: the clash #586 is
    about, as it happens on live, where the ids are unrelated but collide.
    """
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
                        "laboratory": "Fermentis",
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


def _import(db, **kwargs):
    import_brewfather_export(db, _export(**kwargs))
    db.commit()
    batch = db.query(models.Batches).one()
    (yeast,) = batch.inventory_yeasts
    stock = db.query(StockItem).filter(StockItem.category == "yeast").one()
    return batch, yeast, stock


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


def _lines(db, batch_id):
    db.expire_all()
    return (
        db.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .order_by(models.BatchIngredient.id)
        .all()
    )


# --------------------------------------------------------------------------
# 1. an import row is not a consumed line
# --------------------------------------------------------------------------


def test_the_import_row_clashes_with_the_yeast_line_on_a_fresh_database(db_session):
    """The fixture is the live shape: the import's ``batch_ingredients`` row
    says ``(yeast, <stock item id>)``, and that id is also the batch's own
    ``InventoryYeast`` row's."""
    batch, yeast, stock = _import(db_session, removed=False)

    [line] = _lines(db_session, batch.id)
    assert (line.inventory_item_type, line.inventory_item_id) == ("yeast", stock.id)
    assert yeast.id == stock.id
    assert _uses(db_session, stock.id) == []


def test_an_import_row_is_not_read_as_a_consumed_line(db_session):
    """#586.1: the import's row for the stock item was taken for "the
    ``InventoryYeast`` row with that id was consumed", so the batch's yeast
    was reported ``already_consumed`` and nothing was taken off."""
    batch, yeast, stock = _import(db_session, removed=False)

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _request(("yeast", yeast.id, 1.0, "pkg"))
    )

    assert result["already_consumed"] == []
    assert result["covered_by_import"] == []
    assert result["consumed_count"] == 1
    assert result["ledger_transactions_created"] == 1
    [use] = _uses(db_session, stock.id)
    assert (use.quantity, use.unit, use.created_by) == (
        -1.0,
        "pkg",
        "consume_ingredients",
    )
    # The import's row is still there, beside the new one.
    assert len(_lines(db_session, batch.id)) == 2


def test_a_line_consumed_on_an_imported_batch_is_still_consumed_once(db_session):
    """The check still finds real consumption on an imported batch, even
    with the import's row on the same ``(type, id)``."""
    batch, yeast, stock = _import(db_session, removed=False)
    request = _request(("yeast", yeast.id, 1.0, "pkg"))
    inventory_service.consume_ingredients(db_session, batch.id, request)

    again = inventory_service.consume_ingredients(db_session, batch.id, request)

    assert again["consumed_count"] == 0
    assert again["already_consumed"] == [
        {"inventory_item_id": yeast.id, "inventory_item_type": "yeast", "name": "US-05"}
    ]
    assert len(_uses(db_session, stock.id)) == 1


def test_a_line_consumed_with_no_other_record_still_counts(db_session):
    """A consumed line whose id names no stock item cannot be an import row,
    so it counts even when nothing else recorded it (no stock level on the
    copy, no stock item): the check is not narrowed for ordinary batches."""
    batch, yeast, stock = _import(db_session, removed=False)
    hop = models.InventoryHop(name="Unlisted Hop", batch_id=batch.id)
    db_session.add(hop)
    db_session.commit()
    # The row's id is the yeast stock item's too, but no hop stock item's.
    assert hop.id == stock.id
    request = _request(("hop", hop.id, 5.0, "g"))
    first = inventory_service.consume_ingredients(db_session, batch.id, request)
    assert first["consumed_count"] == 1
    assert first["transactions_created"] == 0
    assert first["ledger_transactions_created"] == 0

    again = inventory_service.consume_ingredients(db_session, batch.id, request)

    assert again["consumed_count"] == 0
    assert [entry["inventory_item_id"] for entry in again["already_consumed"]] == [
        hop.id
    ]


# --------------------------------------------------------------------------
# 2. a use the import already put on the ledger is not written again
# --------------------------------------------------------------------------


def test_a_line_the_import_took_off_the_ledger_is_skipped(db_session):
    """#586.2: the import wrote the batch's yeast ``use``; consuming the
    batch wrote a second one, so the yeast left the ledger twice."""
    batch, yeast, stock = _import(db_session, removed=True)
    [imported_use] = _uses(db_session, stock.id)
    assert imported_use.created_by == "brewfather_importer"
    amount_before = yeast.amount

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _request(("yeast", yeast.id, 1.0, "pkg"))
    )

    assert result["consumed_count"] == 0
    assert result["ledger_transactions_created"] == 0
    assert result["transactions_created"] == 0
    assert result["already_consumed"] == []
    [covered] = result["covered_by_import"]
    assert covered["inventory_item_id"] == yeast.id
    assert covered["inventory_item_type"] == "yeast"
    assert covered["name"] == "US-05"
    assert covered["stock_transaction_ids"] == [imported_use.id]
    assert "Brewfather import" in covered["reason"]
    assert "1 pkg" in covered["reason"]
    assert result["message"].startswith("Nothing consumed")
    # Nothing written: one use (the import's), the import's line only, and
    # the batch's legacy copy untouched.
    assert [use.id for use in _uses(db_session, stock.id)] == [imported_use.id]
    assert len(_lines(db_session, batch.id)) == 1
    db_session.refresh(yeast)
    assert yeast.amount == amount_before


def test_an_imported_use_is_not_taken_off_the_ledger_twice(db_session):
    """#586.2 without the id clash: the batch's ``InventoryYeast`` row and
    the stock item have different ids, so nothing masks the second use."""
    db_session.add(models.InventoryYeast(name="Spare yeast row", amount=1))
    db_session.commit()
    batch, yeast, stock = _import(db_session, removed=True)
    assert yeast.id != stock.id

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _request(("yeast", yeast.id, 1.0, "pkg"))
    )

    assert result["consumed_count"] == 0
    assert [c["inventory_item_id"] for c in result["covered_by_import"]] == [yeast.id]
    [use] = _uses(db_session, stock.id)
    assert use.created_by == "brewfather_importer"


def test_the_import_is_recognised_by_the_snapshots_stock_link(db_session):
    """The recipe names the yeast "US-05", the Brewfather inventory item is
    "Safale US-05", and an unrelated "US-05" stock item exists: consumption
    would have taken the yeast off that one, after the import took it off
    the other. The snapshot's yeast row links the line to the import's stock
    item, so it is skipped all the same."""
    batch, yeast, imported_stock = _import(
        db_session, removed=True, yeast_name="US-05", inventory_name="Safale US-05"
    )
    other = StockItem(name="US-05", category="yeast", default_unit="pkg", is_active=True)
    db_session.add(other)
    db_session.commit()

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _request(("yeast", yeast.id, 1.0, "pkg"))
    )

    assert result["consumed_count"] == 0
    assert [c["inventory_item_id"] for c in result["covered_by_import"]] == [yeast.id]
    assert _uses(db_session, other.id) == []
    assert len(_uses(db_session, imported_stock.id)) == 1


def test_lines_the_import_did_not_cover_are_still_consumed(db_session):
    """A hop added to the imported batch in planning is consumed; the
    imported yeast beside it is skipped, in the same request."""
    batch, yeast, stock = _import(db_session, removed=True)
    hop_stock = StockItem(name="Saaz", category="hop", default_unit="g", is_active=True)
    db_session.add(hop_stock)
    db_session.commit()
    db_session.add(
        StockTransaction(
            stock_item_id=hop_stock.id,
            transaction_type="purchase",
            quantity=100.0,
            unit="g",
            transaction_date=datetime(2026, 10, 1, tzinfo=timezone.utc),
        )
    )
    hop = models.InventoryHop(name="Saaz", batch_id=batch.id, amount=30.0)
    db_session.add(hop)
    db_session.commit()

    result = inventory_service.consume_ingredients(
        db_session,
        batch.id,
        _request(("yeast", yeast.id, 1.0, "pkg"), ("hop", hop.id, 30.0, "g")),
    )

    assert result["consumed_count"] == 1
    assert result["ledger_transactions_created"] == 1
    assert result["message"] == "Ingredients consumed successfully"
    assert [c["inventory_item_id"] for c in result["covered_by_import"]] == [yeast.id]
    [hop_use] = _uses(db_session, hop_stock.id)
    assert hop_use.quantity == -30.0
    assert len(_uses(db_session, stock.id)) == 1


def test_an_ordinary_batch_has_nothing_covered_by_an_import(db_session):
    """A ``use`` someone recorded against the batch by hand
    (``POST /inventory/usage``) is not the import's: the line is consumed."""
    batch, yeast, stock = _import(db_session, removed=False)
    db_session.add(
        StockTransaction(
            stock_item_id=stock.id,
            transaction_type="use",
            quantity=-1.0,
            unit="pkg",
            batch_id=batch.id,
            transaction_date=datetime(2026, 10, 2, tzinfo=timezone.utc),
            created_by="tester",
        )
    )
    db_session.commit()

    result = inventory_service.consume_ingredients(
        db_session, batch.id, _request(("yeast", yeast.id, 1.0, "pkg"))
    )

    assert result["consumed_count"] == 1
    assert result["covered_by_import"] == []


def test_the_endpoint_reports_lines_covered_by_the_import(client, db_session):
    """Through HTTP: import the export, then consume the batch's yeast."""
    import io
    import json

    response = client.post(
        "/imports/brewfather",
        files={
            "file": (
                "brewfather.json",
                io.BytesIO(json.dumps(_export(removed=True)).encode("utf-8")),
                "application/json",
            )
        },
    )
    assert response.status_code == 200, response.text
    batch = db_session.query(models.Batches).one()
    (yeast,) = batch.inventory_yeasts

    response = client.post(
        f"/batches/{batch.id}/consume-ingredients",
        json={
            "ingredients": [
                {
                    "inventory_item_id": yeast.id,
                    "inventory_item_type": "yeast",
                    "quantity_used": 1.0,
                    "unit": "pkg",
                }
            ]
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["consumed_count"] == 0
    assert [c["inventory_item_id"] for c in body["covered_by_import"]] == [yeast.id]
