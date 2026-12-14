"""Importing the same Brewfather export twice adds nothing (#566).

Before this, a second import of the same file wrote every batch, library
ingredient and stock item again -- and each stock item with its opening
purchase, so the stock was counted twice. The fixture
``tests/fixtures/brewfather_export_reimport.json`` is shaped like a real
"Export all" file and carries the cases name matching would get wrong: two
inventory lots both called "Pilsner Malt" (different maltsters), two batches
both called "Batch" (Brewfather's default name), an item with a price but no
stock, and one with neither.
"""

import copy
import io
import json
from pathlib import Path

from sqlalchemy import func

import Database.Models as models


FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "brewfather_export_reimport.json"
)

COUNTED = (
    models.Recipes,
    models.Batches,
    models.BatchIngredient,
    models.InventoryYeast,
    models.LibraryFermentable,
    models.LibraryHop,
    models.LibraryYeast,
    models.LibraryMisc,
    models.StockItem,
    models.StockTransaction,
    models.Supplier,
    models.BeerStyle,
    models.EquipmentProfiles,
    models.MashProfiles,
    models.FermentationProfiles,
    models.WaterProfiles,
)


def _export():
    return json.loads(FIXTURE.read_text())


def _import(client, export):
    payload = json.dumps(export).encode("utf-8")
    response = client.post(
        "/imports/brewfather",
        files={"file": ("brewfather.json", io.BytesIO(payload), "application/json")},
    )
    assert response.status_code == 200, response.text
    return response.json()["stats"]


def _counts(db_session):
    db_session.expire_all()
    return {model.__name__: db_session.query(model).count() for model in COUNTED}


def _stock_levels(db_session):
    """On-hand per stock item: the sum of its ledger, keyed by name + id."""
    db_session.expire_all()
    rows = (
        db_session.query(
            models.StockItem.id,
            models.StockItem.name,
            func.coalesce(func.sum(models.StockTransaction.quantity), 0),
        )
        .outerjoin(
            models.StockTransaction,
            models.StockTransaction.stock_item_id == models.StockItem.id,
        )
        .group_by(models.StockItem.id, models.StockItem.name)
        .all()
    )
    return {(stock_id, name): round(float(total), 6) for stock_id, name, total in rows}


def test_the_first_import_reads_the_fixture_as_expected(client, db_session):
    stats = _import(client, _export())

    assert stats["library_fermentables"] == 3
    assert stats["library_hops"] == 2
    assert stats["library_yeasts"] == 1
    assert stats["library_miscs"] == 2
    # Whirlfloc has neither stock nor a price, so it gets no stock item;
    # Carapils has a price only, so it gets one without a purchase.
    assert stats["stock_items"] == 7
    assert stats["recipes"] == 2
    assert stats["batches"] == 2
    assert stats["skipped"] == []

    levels = _stock_levels(db_session)
    pils = sorted(v for (_, name), v in levels.items() if name == "Pilsner Malt")
    # 12.5 kg less the 4.6 kg batch 41 used; the second lot is untouched.
    assert pils == [4.0, 7.9]


def test_a_second_import_of_the_same_export_adds_nothing(client, db_session):
    _import(client, _export())
    counts = _counts(db_session)
    levels = _stock_levels(db_session)

    stats = _import(client, _export())

    assert _counts(db_session) == counts
    assert _stock_levels(db_session) == levels
    for key in (
        "library_fermentables",
        "library_hops",
        "library_yeasts",
        "library_miscs",
        "stock_items",
        "stock_transactions",
        "recipes",
        "batches",
        "snapshot_recipes",
        "batch_ingredients",
        "suppliers",
    ):
        assert stats[key] == 0, key
    assert (
        "Inventory already imported, left unchanged and its stock not counted "
        "again: 3 fermentables, 2 hops, 1 yeasts, 2 miscs"
    ) in stats["skipped"]
    assert "Batch #41 'Batch' is already imported; left unchanged" in stats["skipped"]
    assert "Batch #42 'Batch' is already imported; left unchanged" in stats["skipped"]


def test_a_re_import_never_writes_a_second_opening_purchase(client, db_session):
    _import(client, _export())
    _import(client, _export())
    _import(client, _export())

    db_session.expire_all()
    purchases = (
        db_session.query(
            models.StockTransaction.stock_item_id, func.count()
        )
        .filter(models.StockTransaction.transaction_type == "purchase")
        .group_by(models.StockTransaction.stock_item_id)
        .all()
    )
    assert purchases and all(count == 1 for _, count in purchases)
    uses = (
        db_session.query(models.StockTransaction)
        .filter(models.StockTransaction.transaction_type == "use")
        .count()
    )
    assert uses == 4  # batch 41's four removed ingredients, once


def test_a_newer_export_adds_only_what_is_new(client, db_session):
    _import(client, _export())
    counts = _counts(db_session)

    newer = _export()
    data = newer["data"]
    data["inventory"]["hops"].append(
        {
            "_id": "hx0000000000000000000003",
            "name": "Hallertauer Mittelfrueh",
            "type": "Pellet",
            "alpha": 4,
            "inventory": 100,
            "costPerAmount": 0.06,
            "unit": "g",
        }
    )
    batch = copy.deepcopy(data["batches"][0])
    batch.update({"_id": "bx0000000000000000000003", "batchNo": 43})
    batch["brewDate"] = 1765000000000
    data["batches"].append(batch)

    stats = _import(client, newer)

    assert stats["library_hops"] == 1
    assert stats["stock_items"] == 1
    assert stats["batches"] == 1
    after = _counts(db_session)
    assert after["LibraryHop"] == counts["LibraryHop"] + 1
    assert after["LibraryFermentable"] == counts["LibraryFermentable"]
    assert after["StockItem"] == counts["StockItem"] + 1
    assert after["Batches"] == counts["Batches"] + 1

    # The new batch takes its malt out of the stock item the first import
    # made, not out of a copy.
    db_session.expire_all()
    new_batch = (
        db_session.query(models.Batches)
        .filter(models.Batches.batch_number == 43)
        .one()
    )
    malt_use = (
        db_session.query(models.StockTransaction)
        .join(models.StockItem)
        .filter(
            models.StockTransaction.batch_id == new_batch.id,
            models.StockItem.name == "Pilsner Malt",
        )
        .one()
    )
    first_pils = (
        db_session.query(models.StockItem)
        .filter(models.StockItem.name == "Pilsner Malt")
        .order_by(models.StockItem.id)
        .first()
    )
    assert malt_use.stock_item_id == first_pils.id


def test_items_sharing_a_name_are_still_two_items(client, db_session):
    """The match is the Brewfather id, never the name."""
    _import(client, _export())
    _import(client, _export())

    db_session.expire_all()
    assert (
        db_session.query(models.LibraryFermentable)
        .filter(models.LibraryFermentable.name == "Pilsner Malt")
        .count()
        == 2
    )
    assert (
        db_session.query(models.Batches)
        .filter(models.Batches.batch_name == "Batch")
        .count()
        == 2
    )


def test_the_same_id_twice_in_one_file_is_imported_once(client, db_session):
    export = _export()
    hops = export["data"]["inventory"]["hops"]
    hops.append(copy.deepcopy(hops[0]))
    batches = export["data"]["batches"]
    batches.append(copy.deepcopy(batches[0]))

    stats = _import(client, export)

    assert stats["library_hops"] == 2
    assert stats["batches"] == 2
    assert "Batch #41 'Batch' is already imported; left unchanged" in stats["skipped"]


def test_a_batch_without_an_id_matches_on_name_number_and_brew_date(
    client, db_session
):
    export = _export()
    for batch in export["data"]["batches"]:
        batch.pop("_id")

    _import(client, export)
    counts = _counts(db_session)
    stats = _import(client, export)

    assert stats["batches"] == 0
    assert _counts(db_session) == counts

    # A different brew date is a different batch.
    export["data"]["batches"][0]["brewDate"] += 86_400_000
    stats = _import(client, export)
    assert stats["batches"] == 1
