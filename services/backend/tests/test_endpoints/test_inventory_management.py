import pytest
from datetime import datetime
import Database.Models as models


def create_recipe_with_ingredients(client, db_session):
    """Helper to create a recipe with ingredients"""
    payload = {
        "name": "Test Recipe for Inventory",
        "version": 1,
        "type": "Ale",
        "brewer": "Tester",
        "batch_size": 20.0,
        "boil_size": 25.0,
        "boil_time": 60,
        "hops": [{"name": "Cascade", "amount": 0.5}],
        "fermentables": [{"name": "Pale Malt", "amount": 5.0}],
        "yeasts": [{"name": "Ale Yeast", "amount": 11.5}],
        "miscs": [{"name": "Irish Moss", "amount": 10.0}],
    }

    response = client.post("/recipes", json=payload)
    assert response.status_code == 201, response.text

    recipe = (
        db_session.query(models.Recipes)
        .filter(models.Recipes.name == "Test Recipe for Inventory")
        .one()
    )
    return recipe.id


def create_batch_with_inventory(client, db_session):
    """Helper to create a batch and set up inventory items"""
    recipe_id = create_recipe_with_ingredients(client, db_session)

    # Create batch
    batch_payload = {
        "recipe_id": recipe_id,
        "batch_name": "Test Batch",
        "batch_number": 1,
        "batch_size": 18.5,
        "brewer": "Test Brewer",
        "brew_date": datetime(2024, 1, 1, 12, 0, 0).isoformat(),
    }

    response = client.post("/batches", json=batch_payload)
    assert response.status_code == 201, response.text
    batch = response.json()

    # Get the created inventory items (linked to batch)
    inventory_hops = (
        db_session.query(models.InventoryHop)
        .filter(models.InventoryHop.batch_id == batch["id"])
        .all()
    )
    inventory_fermentables = (
        db_session.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.batch_id == batch["id"])
        .all()
    )

    # Set inventory levels
    for hop in inventory_hops:
        hop.inventory = 10.0  # 10 kg available
        hop.amount = 0.5  # Recipe needs 0.5 kg

    for ferm in inventory_fermentables:
        ferm.inventory = 50.0  # 50 kg available
        ferm.amount = 5.0  # Recipe needs 5 kg

    db_session.commit()

    return batch["id"], inventory_hops, inventory_fermentables


def test_consume_ingredients_success(client, db_session):
    """Test successful ingredient consumption"""
    batch_id, inventory_hops, inventory_fermentables = create_batch_with_inventory(
        client, db_session
    )

    # Prepare consumption request
    consume_request = {
        "ingredients": [
            {
                "batch_id": batch_id,
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "kg",
            },
            {
                "batch_id": batch_id,
                "inventory_item_id": inventory_fermentables[0].id,
                "inventory_item_type": "fermentable",
                "quantity_used": 5.0,
                "unit": "kg",
            },
        ]
    }

    response = client.post(
        f"/batches/{batch_id}/consume-ingredients", json=consume_request
    )
    assert response.status_code == 200, response.text

    result = response.json()
    assert result["batch_id"] == batch_id
    assert result["consumed_count"] == 2
    assert result["transactions_created"] == 2

    # Verify batch_ingredients were created
    batch_ingredients = (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .all()
    )
    assert len(batch_ingredients) == 2

    # The batch's own rows are not deducted from (#602): the stock is the
    # ledger's, and these rows are the batch's recipe lines.
    db_session.refresh(inventory_hops[0])
    assert float(inventory_hops[0].inventory) == pytest.approx(10.0)

    db_session.refresh(inventory_fermentables[0])
    assert float(inventory_fermentables[0].inventory) == pytest.approx(50.0)

    # Verify transactions were created
    transactions = (
        db_session.query(models.InventoryTransaction)
        .filter(
            models.InventoryTransaction.reference_type == "batch",
            models.InventoryTransaction.reference_id == batch_id,
        )
        .all()
    )
    assert len(transactions) == 2

    # Check transaction details
    hop_transaction = [t for t in transactions if t.inventory_item_type == "hop"][0]
    assert hop_transaction.transaction_type == "consumption"
    assert hop_transaction.quantity_change == -0.5
    assert hop_transaction.quantity_before == 10.0
    assert hop_transaction.quantity_after == 10.0


def test_consume_ingredients_short_legacy_copy_is_not_refused(client, db_session):
    """#577: the batch's copied stock level used to refuse this with 400
    "Insufficient stock". Whether there is enough is the stock ledger's
    question now; this hop has no stock item, so it is consumed and reported."""
    batch_id, inventory_hops, _ = create_batch_with_inventory(client, db_session)

    inventory_hops[0].inventory = 0.2
    db_session.commit()

    consume_request = {
        "ingredients": [
            {
                "batch_id": batch_id,
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "kg",
            }
        ]
    }

    response = client.post(
        f"/batches/{batch_id}/consume-ingredients", json=consume_request
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["consumed_count"] == 1
    assert [line["name"] for line in body["ledger_skipped"]] == ["Cascade"]
    assert body["ledger_warnings"] == []


def test_consume_ingredients_line_of_another_batch_is_400(client, db_session):
    """#577: another batch's ``Inventory*`` row was consumed under this one."""
    batch_id, _, _ = create_batch_with_inventory(client, db_session)
    other = client.post(
        "/batches",
        json={
            "recipe_id": db_session.get(models.Batches, batch_id).recipe.origin_recipe_id,
            "batch_name": "Other Batch",
            "batch_number": 2,
            "batch_size": 18.5,
            "brewer": "Test Brewer",
            "brew_date": datetime(2024, 1, 2, 12, 0, 0).isoformat(),
        },
    )
    assert other.status_code == 201, other.text
    other_id = other.json()["id"]
    their_hop = (
        db_session.query(models.InventoryHop)
        .filter(models.InventoryHop.batch_id == other_id)
        .one()
    )

    response = client.post(
        f"/batches/{batch_id}/consume-ingredients",
        json={
            "ingredients": [
                {
                    "inventory_item_id": their_hop.id,
                    "inventory_item_type": "hop",
                    "quantity_used": 0.5,
                    "unit": "kg",
                }
            ]
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        f"hop {their_hop.id} ('Cascade') is not an ingredient of batch "
        f"{batch_id}: it belongs to batch {other_id}. Nothing was consumed. "
        "Consume each ingredient from its own batch."
    )
    assert db_session.query(models.BatchIngredient).count() == 0


def test_a_new_batch_snapshot_lists_its_ingredients(client, db_session):
    """#577: the read-only "recipe as brewed" page (#565) reads the snapshot
    through ``GET /recipes/{id}``, and an app-made batch's had no ingredients."""
    batch_id, _, _ = create_batch_with_inventory(client, db_session)
    snapshot_id = client.get(f"/batches/{batch_id}").json()["recipe_id"]

    response = client.get(f"/recipes/{snapshot_id}")

    assert response.status_code == 200, response.text
    snapshot = response.json()
    assert snapshot["is_batch"] is True
    assert [h["name"] for h in snapshot["hops"]] == ["Cascade"]
    assert [f["name"] for f in snapshot["fermentables"]] == ["Pale Malt"]
    assert [y["name"] for y in snapshot["yeasts"]] == ["Ale Yeast"]
    assert [m["name"] for m in snapshot["miscs"]] == ["Irish Moss"]


def test_consume_ingredients_invalid_batch(client, db_session):
    """Test consumption fails for non-existent batch"""
    consume_request = {
        "ingredients": [
            {
                "batch_id": 9999,
                "inventory_item_id": 1,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "kg",
            }
        ]
    }

    response = client.post("/batches/9999/consume-ingredients", json=consume_request)
    assert response.status_code == 404
    assert "Batch not found" in response.json()["detail"]


def test_consume_ingredients_without_line_batch_id(client, db_session):
    """#523: a line may leave ``batch_id`` out; the path names the batch."""
    batch_id, inventory_hops, _ = create_batch_with_inventory(client, db_session)
    consume_request = {
        "ingredients": [
            {
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "g",
            }
        ]
    }

    response = client.post(
        f"/batches/{batch_id}/consume-ingredients", json=consume_request
    )

    assert response.status_code == 200, response.text
    assert response.json()["consumed_count"] == 1
    [row] = (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .all()
    )
    assert row.inventory_item_id == inventory_hops[0].id


def test_consume_ingredients_mismatching_line_batch_id_is_422(client, db_session):
    """#523: a line naming another batch used to be accepted and ignored."""
    batch_id, inventory_hops, _ = create_batch_with_inventory(client, db_session)
    other = batch_id + 100
    consume_request = {
        "ingredients": [
            {
                "batch_id": other,
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "g",
            }
        ]
    }

    response = client.post(
        f"/batches/{batch_id}/consume-ingredients", json=consume_request
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert f"ingredients[0].batch_id is {other}" in detail
    assert f"batch {batch_id}" in detail
    assert (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .count()
        == 0
    )


def _supplier_product(db_session):
    supplier = models.ScrapingSupplier(
        name="Pairing Supplier",
        website_url="https://pairing.example",
        country_code="NOR",
        currency="NOK",
    )
    db_session.add(supplier)
    db_session.commit()
    product = models.SupplierProduct(
        supplier_id=supplier.id,
        product_url="https://pairing.example/cascade",
        name="Cascade 100 g",
        product_data={},
    )
    db_session.add(product)
    db_session.commit()
    return product


@pytest.mark.parametrize("ingredient_type", ["fermentable", "hop", "misc", "yeast"])
def test_ingredient_sourcing_accepts_each_known_type(
    client, db_session, ingredient_type
):
    batch_id, _, _ = create_batch_with_inventory(client, db_session)
    product = _supplier_product(db_session)

    response = client.patch(
        f"/batches/{batch_id}/ingredient-sourcing",
        json={
            "ingredient_type": ingredient_type,
            "ingredient_name": "Cascade",
            "supplier_product_id": product.id,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["ingredient_sourcing"] == {
        ingredient_type: {"Cascade": product.id}
    }

    # Unpairing needs no product.
    response = client.patch(
        f"/batches/{batch_id}/ingredient-sourcing",
        json={
            "ingredient_type": ingredient_type,
            "ingredient_name": "Cascade",
            "supplier_product_id": None,
        },
    )
    assert response.status_code == 200, response.text


def test_ingredient_sourcing_unknown_type_is_422(client, db_session):
    """#523: any string used to be accepted as a new sourcing bucket."""
    batch_id, _, _ = create_batch_with_inventory(client, db_session)
    product = _supplier_product(db_session)

    response = client.patch(
        f"/batches/{batch_id}/ingredient-sourcing",
        json={
            "ingredient_type": "hops",
            "ingredient_name": "Cascade",
            "supplier_product_id": product.id,
        },
    )

    assert response.status_code == 422
    assert "ingredient_type" in response.text


def test_ingredient_sourcing_unknown_product_is_404(client, db_session):
    """#523: a supplier product that does not exist is a 404, and nothing is saved."""
    batch_id, _, _ = create_batch_with_inventory(client, db_session)

    response = client.patch(
        f"/batches/{batch_id}/ingredient-sourcing",
        json={
            "ingredient_type": "hop",
            "ingredient_name": "Cascade",
            "supplier_product_id": 987654,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Supplier product 987654 not found"
    batch = db_session.get(models.Batches, batch_id)
    db_session.refresh(batch)
    assert not batch.ingredient_sourcing


def test_ingredient_sourcing_unknown_batch_is_404(client, db_session):
    response = client.patch(
        "/batches/9999/ingredient-sourcing",
        json={
            "ingredient_type": "hop",
            "ingredient_name": "Cascade",
            "supplier_product_id": None,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_get_ingredient_tracking(client, db_session):
    """Test retrieving ingredient tracking for a batch"""
    batch_id, inventory_hops, inventory_fermentables = create_batch_with_inventory(
        client, db_session
    )

    # Consume ingredients first
    consume_request = {
        "ingredients": [
            {
                "batch_id": batch_id,
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "kg",
            }
        ]
    }

    consume_response = client.post(
        f"/batches/{batch_id}/consume-ingredients", json=consume_request
    )
    assert consume_response.status_code == 200

    # Get tracking
    response = client.get(f"/batches/{batch_id}/ingredient-tracking")
    assert response.status_code == 200, response.text

    tracking = response.json()
    assert tracking["batch_id"] == batch_id
    assert tracking["batch_name"] == "Test Batch"
    assert len(tracking["consumed_ingredients"]) == 1
    assert len(tracking["transactions"]) == 1

    # Verify consumed ingredient details
    consumed = tracking["consumed_ingredients"][0]
    assert consumed["inventory_item_type"] == "hop"
    assert consumed["quantity_used"] == 0.5
    assert consumed["unit"] == "kg"

    # #577: the merged list, one entry for the one use. No "Cascade" stock
    # item, so there is no ledger row and the entry is the legacy record.
    assert tracking["ledger_transactions"] == []
    [entry] = tracking["consumption"]
    assert (entry["source"], entry["name"], entry["quantity_used"]) == (
        "legacy",
        "Cascade",
        0.5,
    )


def test_get_ingredient_tracking_includes_the_ledger_use(client, db_session):
    """#577: a line consumed onto the stock ledger is one entry, carrying
    both its legacy transaction and its ledger row."""
    batch_id, inventory_hops, _ = create_batch_with_inventory(client, db_session)
    stock = models.StockItem(name="Cascade", category="hop", default_unit="kg")
    db_session.add(stock)
    db_session.commit()
    db_session.add(
        models.StockTransaction(
            stock_item_id=stock.id,
            transaction_type="purchase",
            quantity=2.0,
            unit="kg",
        )
    )
    db_session.commit()
    client.post(
        f"/batches/{batch_id}/consume-ingredients",
        json={
            "ingredients": [
                {
                    "inventory_item_id": inventory_hops[0].id,
                    "inventory_item_type": "hop",
                    "quantity_used": 0.5,
                    "unit": "kg",
                }
            ]
        },
    )

    tracking = client.get(f"/batches/{batch_id}/ingredient-tracking").json()

    [use] = tracking["ledger_transactions"]
    assert (use["stock_item_name"], use["quantity"], use["unit"]) == (
        "Cascade",
        -0.5,
        "kg",
    )
    [entry] = tracking["consumption"]
    assert entry["source"] == "both"
    assert entry["stock_transaction_id"] == use["id"]
    assert entry["inventory_transaction_id"] == tracking["transactions"][0]["id"]


def test_get_ingredient_tracking_empty_batch(client, db_session):
    """Test tracking for batch with no consumed ingredients"""
    batch_id, _, _ = create_batch_with_inventory(client, db_session)

    response = client.get(f"/batches/{batch_id}/ingredient-tracking")
    assert response.status_code == 200, response.text

    tracking = response.json()
    assert tracking["batch_id"] == batch_id
    assert len(tracking["consumed_ingredients"]) == 0
    assert len(tracking["transactions"]) == 0


def test_get_ingredient_tracking_invalid_batch(client, db_session):
    """Test tracking fails for non-existent batch"""
    response = client.get("/batches/9999/ingredient-tracking")
    assert response.status_code == 404
    assert "Batch not found" in response.json()["detail"]


def test_check_inventory_availability(client, db_session):
    """Test checking inventory availability for a recipe"""
    recipe_id = create_recipe_with_ingredients(client, db_session)

    response = client.get(f"/batches/check-inventory-availability/{recipe_id}")
    assert response.status_code == 200, response.text

    availability = response.json()
    assert len(availability) > 0

    # Check structure of availability items
    for item in availability:
        assert "inventory_item_id" in item
        assert "inventory_item_type" in item
        assert "name" in item
        assert "available_quantity" in item
        assert "required_quantity" in item
        assert "unit" in item
        assert "is_available" in item


def test_check_inventory_availability_invalid_recipe(client, db_session):
    """Test availability check fails for non-existent recipe"""
    response = client.get("/batches/check-inventory-availability/9999")
    assert response.status_code == 404
    assert "Recipe not found" in response.json()["detail"]


def test_batch_deletion_removes_batch_ingredients(client, db_session):
    """Test that deleting a batch also removes batch_ingredients"""
    batch_id, inventory_hops, _ = create_batch_with_inventory(client, db_session)

    # Consume ingredients
    consume_request = {
        "ingredients": [
            {
                "batch_id": batch_id,
                "inventory_item_id": inventory_hops[0].id,
                "inventory_item_type": "hop",
                "quantity_used": 0.5,
                "unit": "kg",
            }
        ]
    }

    client.post(f"/batches/{batch_id}/consume-ingredients", json=consume_request)

    # Verify batch_ingredients exist
    batch_ingredients = (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .all()
    )
    assert len(batch_ingredients) > 0

    # Delete batch
    response = client.delete(f"/batches/{batch_id}")
    assert response.status_code == 204

    # Verify batch_ingredients were deleted (cascade)
    batch_ingredients = (
        db_session.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .all()
    )
    assert len(batch_ingredients) == 0
