"""Which stock item an ingredient is, taking it on brew day, putting it back.

One rule (``inventory_service.StockBook.find``) answers for the availability
check of a recipe, for the planning cards and the list on brew day
(``GET /batches/{id}/stock``) and for what a brew takes
(``consume-ingredients``): the batch's link to a shop's product, the recipe's
link to a stock item, then the exact name.
"""

import pytest

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.batch_ingredients import BatchIngredient
from Database.Models.stock_ledger import StockItem, StockTransaction
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from Database.timestamps import utc_now
from modules import inventory_service


def _stock(db, name, category="fermentable", quantity=0.0, unit="kg", **extra):
    item = StockItem(name=name, category=category, default_unit=unit, **extra)
    db.add(item)
    db.commit()
    if quantity:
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
    return item


def _product(db, name="Maltings Pale 5 kg", category="fermentable"):
    supplier = ScrapingSupplier(
        name="Made-up Malts", website_url="https://malts.test", country_code="SK"
    )
    db.add(supplier)
    db.commit()
    product = SupplierProduct(
        supplier_id=supplier.id,
        name=name,
        category=category,
        product_url="https://malts.test/pale",
    )
    db.add(product)
    db.commit()
    return product


def _batch(db, malts=(("Pale Malt", 5.0),), hops=(), miscs=(), yeasts=(), **links):
    """A batch in planning; ``links`` maps a malt to the recipe's stock item."""
    recipe = models.Recipes(name="Test Bitter", is_batch=True)
    db.add(recipe)
    db.commit()
    batch = models.Batches(
        recipe_id=recipe.id,
        batch_name="Test Bitter",
        batch_number=1,
        batch_size=20.0,
        brewer="Tester",
        brew_date=utc_now(),
        status="planning",
    )
    db.add(batch)
    db.commit()
    for name, amount in malts:
        db.add(
            models.RecipeFermentable(
                recipe_id=recipe.id,
                name=name,
                amount=amount,
                stock_item_id=links.get("recipe_links", {}).get(name),
            )
        )
        db.add(models.InventoryFermentable(batch_id=batch.id, name=name, amount=amount))
    for name, amount in hops:
        db.add(models.InventoryHop(batch_id=batch.id, name=name, amount=amount))
    for row in miscs:
        db.add(models.InventoryMisc(batch_id=batch.id, **row))
    for row in yeasts:
        db.add(models.InventoryYeast(batch_id=batch.id, **row))
    batch.ingredient_sourcing = links.get("sourcing")
    db.commit()
    db.refresh(batch)
    return batch


def _on_hand(db, item):
    return sum(
        t.quantity for t in db.query(StockTransaction).filter_by(stock_item_id=item.id)
    )


def _line(client, batch, name="Pale Malt"):
    answer = client.get(f"/batches/{batch.id}/stock")
    assert answer.status_code == 200, answer.text
    return next(line for line in answer.json() if line["name"] == name)


def _take(client, batch, *lines, status=200):
    answer = client.post(
        f"/batches/{batch.id}/consume-ingredients", json={"ingredients": list(lines)}
    )
    assert answer.status_code == status, answer.text
    return answer.json()


def _use(line, quantity=None, unit=None, **extra):
    """What the page sends for a line of ``GET /batches/{id}/stock``."""
    return {
        "inventory_item_type": line["inventory_item_type"],
        "inventory_item_id": line["inventory_item_id"],
        "quantity_used": quantity or line["amount"],
        "unit": unit or line["unit"],
        **extra,
    }


# --------------------------------------------------------------------------
# the rule
# --------------------------------------------------------------------------


def test_the_batch_link_then_the_recipe_link_then_the_name(client, db_session):
    db = db_session
    product = _product(db)
    bought = _stock(db, "Maltings Pale 5 kg", quantity=5, product_id=product.id)
    linked = _stock(db, "Shelf malt", quantity=3)
    named = _stock(db, "  pale   MALT ", quantity=1)
    batch = _batch(
        db,
        sourcing={"fermentable": {"Pale Malt": product.id}},
        recipe_links={"Pale Malt": linked.id},
    )

    line = _line(client, batch)
    assert (line["matched_by"], line["stock_item"]["id"]) == ("product", bought.id)
    assert line["on_hand"] == 5

    batch.ingredient_sourcing = None
    db.commit()
    line = _line(client, batch)
    assert (line["matched_by"], line["stock_item"]["id"]) == ("recipe", linked.id)
    assert line["on_hand"] == 3

    db.query(models.RecipeFermentable).update({"stock_item_id": None})
    db.commit()
    line = _line(client, batch)
    assert (line["matched_by"], line["stock_item"]["id"]) == ("name", named.id)
    assert line["on_hand"] == 1


def test_a_link_with_no_stock_item_falls_through_to_the_name(client, db_session):
    db = db_session
    product = _product(db)  # ordered, never received
    named = _stock(db, "Pale Malt", quantity=2)
    batch = _batch(db, sourcing={"fermentable": {"Pale Malt": product.id}})
    assert _line(client, batch)["stock_item"]["id"] == named.id


def test_a_retired_item_is_passed_over_and_found_by_name_only_alone(client, db_session):
    db = db_session
    retired = _stock(db, "Pale Malt", quantity=9, is_active=False)
    batch = _batch(db, recipe_links={"Pale Malt": retired.id})
    line = _line(client, batch)
    assert (line["matched_by"], line["stock_item"]["id"]) == ("name", retired.id)

    current = _stock(db, "Pale Malt", quantity=2)
    line = _line(client, batch)
    assert line["stock_item"]["id"] == current.id
    assert line["on_hand"] == 2


def test_of_two_items_with_the_name_the_fuller_one_is_taken_from(client, db_session):
    db = db_session
    _stock(db, "Pale Malt", quantity=1)
    fuller = _stock(db, "Pale Malt", quantity=4000, unit="g")
    batch = _batch(db)
    line = _line(client, batch)
    assert line["stock_item"] == {
        "id": fuller.id, "name": "Pale Malt", "unit": "g", "on_hand": 4000,
    }
    # Both are on hand.
    assert line["on_hand"] == 5


def test_another_kind_is_never_found_by_name(client, db_session):
    _stock(db_session, "Pale Malt", category="misc", quantity=5)
    batch = _batch(db_session)
    line = _line(client, batch)
    assert line["stock_item"] is None
    assert line["matched_by"] is None
    assert line["on_hand"] == 0


def test_a_recipe_check_follows_the_recipe_link(client, db_session):
    db = db_session
    linked = _stock(db, "Maltings Pale 5 kg", quantity=5)
    batch = _batch(db, recipe_links={"Pale Malt": linked.id})
    answer = client.get(f"/batches/check-inventory-availability/{batch.recipe_id}")
    assert answer.status_code == 200, answer.text
    (entry,) = [i for i in answer.json() if i["name"] == "Pale Malt"]
    assert entry["available_quantity"] == 5


# --------------------------------------------------------------------------
# taking
# --------------------------------------------------------------------------


def test_a_brew_takes_from_the_item_the_list_showed(client, db_session):
    db = db_session
    product = _product(db)
    bought = _stock(db, "Maltings Pale 5 kg", quantity=5000, unit="g", product_id=product.id)
    named = _stock(db, "Pale Malt", quantity=1)
    batch = _batch(db, sourcing={"fermentable": {"Pale Malt": product.id}})

    answer = _take(client, batch, _use(_line(client, batch), 4.5))
    assert answer["ledger_skipped"] == answer["ledger_warnings"] == []
    assert _on_hand(db, bought) == 500
    assert _on_hand(db, named) == 1

    line = _line(client, batch)
    assert line["status"] == "taken"
    assert line["taken"] == {
        "quantity": 4.5, "unit": "kg", "stock_item_name": "Maltings Pale 5 kg",
    }
    # Sent again: nothing more is taken.
    again = _take(client, batch, _use(line, 4.5))
    assert len(again["already_consumed"]) == 1
    assert _on_hand(db, bought) == 500


def test_the_item_the_person_chose_is_used(client, db_session):
    db = db_session
    named = _stock(db, "Pale Malt", quantity=5)
    chosen = _stock(db, "Old sack of barley", quantity=5)
    batch = _batch(db)
    _take(client, batch, _use(_line(client, batch), stock_item_id=chosen.id))
    assert _on_hand(db, named) == 5
    assert _on_hand(db, chosen) == 0
    # The tag that ties the use to its line is still read back.
    tracking = client.get(f"/batches/{batch.id}/ingredient-tracking").json()
    assert "Old sack of barley" in str(tracking)


def test_an_unknown_chosen_item_takes_nothing_at_all(client, db_session):
    db = db_session
    named = _stock(db, "Pale Malt", quantity=5)
    hop = _stock(db, "Fuggle", "hop", 100, "g")
    batch = _batch(db, hops=(("Fuggle", 30),))
    answer = _take(
        client,
        batch,
        _use(_line(client, batch, "Fuggle")),
        _use(_line(client, batch), stock_item_id=9999),
        status=404,
    )
    assert "Nothing was taken" in answer["detail"]
    assert (_on_hand(db, named), _on_hand(db, hop)) == (5, 100)
    assert db.query(BatchIngredient).count() == 0


@pytest.mark.parametrize(
    "quantity, unit, stock_unit, expected",
    [(250, "ml", "l", 0.25), (0.5, "L", "ml", 500), (5, "ml", "g", None)],
)
def test_volumes_are_converted_like_weights(quantity, unit, stock_unit, expected):
    assert inventory_service.ledger_quantity(quantity, unit, stock_unit) == expected


# --------------------------------------------------------------------------
# the list
# --------------------------------------------------------------------------


def test_the_list_says_what_each_amount_is_in(client, db_session):
    batch = _batch(
        db_session,
        hops=(("Fuggle", 30),),
        miscs=(
            {"name": "Irish Moss", "amount": 5, "display_amount": "5 g"},
            {"name": "Whirlfloc", "amount": 1},
        ),
        yeasts=(
            {"name": "House Ale", "amount": 2, "amount_is_weight": False},
            {"name": "Old Import", "amount": 0.0115, "amount_is_weight": True},
        ),
    )
    lines = client.get(f"/batches/{batch.id}/stock").json()
    assert [(line["name"], line["unit"]) for line in lines] == [
        ("Pale Malt", "kg"),
        ("Fuggle", "g"),
        ("Irish Moss", "g"),
        ("Whirlfloc", None),
        ("House Ale", "pkg"),
        ("Old Import", None),
    ]
    assert {line["status"] for line in lines} == {"open"}


def test_juice_and_an_ingredient_left_out_are_not_listed(client, db_session):
    db = db_session
    batch = _batch(db, malts=(("Pale Malt", 5.0), ("Left Out", 0.0)))
    db.add(
        models.InventoryFermentable(
            batch_id=batch.id, name="Apple Juice", amount=10, amount_is_weight=False
        )
    )
    db.commit()
    names = [line["name"] for line in client.get(f"/batches/{batch.id}/stock").json()]
    assert names == ["Pale Malt"]


def test_the_list_of_a_batch_that_does_not_exist_is_a_404(client):
    assert client.get("/batches/9999/stock").status_code == 404


# --------------------------------------------------------------------------
# putting back
# --------------------------------------------------------------------------


def _put_back(client, batch, *lines):
    answer = client.post(
        f"/batches/{batch.id}/return-ingredients",
        json={
            "ingredients": [
                {k: line[k] for k in ("inventory_item_type", "inventory_item_id")}
                for line in lines
            ]
        },
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_put_back_leaves_the_stock_as_it_was_and_the_line_to_take_again(
    client, db_session
):
    db = db_session
    malt = _stock(db, "Pale Malt", quantity=6)
    hop = _stock(db, "Fuggle", "hop", 100, "g")
    batch = _batch(db, hops=(("Fuggle", 30),))
    pale, fuggle = _line(client, batch), _line(client, batch, "Fuggle")
    _take(client, batch, _use(pale), _use(fuggle))
    assert (_on_hand(db, malt), _on_hand(db, hop)) == (1, 70)

    answer = _put_back(client, batch, pale)
    assert (answer["returned_count"], answer["not_taken"]) == (1, [])
    # Only that line, and all three of its records.
    assert (_on_hand(db, malt), _on_hand(db, hop)) == (6, 70)
    assert db.query(BatchIngredient).count() == 1
    assert db.query(models.InventoryTransaction).count() == 1
    assert _line(client, batch)["status"] == "open"
    assert _line(client, batch, "Fuggle")["status"] == "taken"

    # Twice is once.
    assert _put_back(client, batch, pale)["returned_count"] == 0
    assert _on_hand(db, malt) == 6

    _take(client, batch, _use(pale, 4))
    assert _on_hand(db, malt) == 2


def test_put_back_leaves_other_uses_of_the_batch_alone(client, db_session):
    """A use written by hand on the ledger page is not this consumption's."""
    db = db_session
    malt = _stock(db, "Pale Malt", quantity=6)
    batch = _batch(db)
    db.add(
        StockTransaction(
            stock_item_id=malt.id,
            batch_id=batch.id,
            transaction_type="use",
            quantity=-0.5,
            unit="kg",
            transaction_date=utc_now(),
        )
    )
    db.commit()
    pale = _line(client, batch)
    assert _put_back(client, batch, pale)["not_taken"]
    assert _on_hand(db, malt) == 5.5


def test_the_schema_lists_only_the_statuses_the_page_knows():
    field = schemas.BatchStockLine.model_fields["status"]
    assert set(field.annotation.__args__) == {"open", "taken", "imported"}
