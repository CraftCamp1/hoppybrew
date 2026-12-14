import pytest
from datetime import datetime
from decimal import Decimal
import Database.Models as models
from api.endpoints.batches import parse_numeric_value


def create_base_recipe(client, db_session, name="Test Recipe"):
    payload = {
        "name": name,
        "version": 1,
        "type": "Ale",
        "brewer": "Tester",
        "batch_size": 20.0,
        "boil_size": 25.0,
        "boil_time": 60,
        "hops": [{"name": "Cascade"}],
        "fermentables": [{"name": "Pale Malt"}],
        "yeasts": [{"name": "Ale Yeast"}],
        "miscs": [{"name": "Irish Moss"}],
    }

    response = client.post("/recipes", json=payload)
    assert response.status_code == 201, response.text

    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()
    return recipe.id


def build_batch_payload(recipe_id, suffix="001"):
    return {
        "recipe_id": recipe_id,
        "batch_name": f"Batch {suffix}",
        "batch_number": int(suffix),
        "batch_size": 18.5,
        "brewer": "Batch Brewer",
        "brew_date": datetime(2024, 1, 1, 12, 0, 0).isoformat(),
    }


def test_create_batch_copies_recipe_inventory(client, db_session):
    recipe_id = create_base_recipe(client, db_session)

    response = client.post("/batches", json=build_batch_payload(recipe_id))
    assert response.status_code == 201, response.text
    batch = response.json()

    assert batch["batch_name"] == "Batch 001"
    assert batch["recipe_id"] != recipe_id  # cloned recipe

    detail = client.get(f"/batches/{batch['id']}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()

    assert len(payload["inventory_hops"]) == 1
    assert len(payload["inventory_fermentables"]) == 1
    assert len(payload["inventory_miscs"]) == 1
    assert len(payload["inventory_yeasts"]) == 1


def test_create_batch_from_a_brewed_snapshot_is_a_409(client, db_session):
    """#566: a batch from another batch's snapshot is refused like #551."""
    recipe_id = create_base_recipe(client, db_session)
    first = client.post("/batches", json=build_batch_payload(recipe_id)).json()
    batches_before = db_session.query(models.Batches).count()
    recipes_before = db_session.query(models.Recipes).count()

    response = client.post(
        "/batches", json=build_batch_payload(first["recipe_id"], suffix="002")
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"].startswith(
        "This is the recipe a batch was brewed from"
    )
    assert db_session.query(models.Batches).count() == batches_before
    assert db_session.query(models.Recipes).count() == recipes_before


def test_batch_carries_its_recipes_boil_time(client, db_session):
    """The brew day reads the boil length off ``batch.recipe`` (GitHub #425).

    ``BatchRecipeRef`` is deliberately minimal and had no ``boil_time``, so the
    frontend's ``batch.recipe.boil_time`` was always undefined and a 90 minute
    recipe was boiled against the equipment profile's 60, putting every hop
    addition half an hour early. The value comes from the batch's own frozen
    copy of the recipe, on the single-batch read and on the list alike.
    """
    recipe_id = create_base_recipe(client, db_session, name="Ninety Minute Boil")
    recipe = db_session.get(models.Recipes, recipe_id)
    recipe.boil_time = 90
    db_session.commit()

    created = client.post("/batches", json=build_batch_payload(recipe_id))
    assert created.status_code == 201, created.text
    batch_id = created.json()["id"]

    detail = client.get(f"/batches/{batch_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["recipe"]["boil_time"] == 90

    listed = client.get("/batches")
    assert listed.status_code == 200, listed.text
    row = next(b for b in listed.json() if b["id"] == batch_id)
    assert row["recipe"]["boil_time"] == 90


def test_batch_recipe_boil_time_is_null_when_the_recipe_has_none(
    client, db_session
):
    """No recorded boil time reads as null, never as an invented 60."""
    recipe_id = create_base_recipe(client, db_session, name="No Boil Time")
    recipe = db_session.get(models.Recipes, recipe_id)
    recipe.boil_time = None
    db_session.commit()

    created = client.post("/batches", json=build_batch_payload(recipe_id))
    assert created.status_code == 201, created.text

    detail = client.get(f"/batches/{created.json()['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["recipe"]["boil_time"] is None


def test_create_batch_keeps_its_fermentation_profile(client, db_session):
    """``POST /batches`` used to drop ``fermentation_profile_id`` (#538).

    ``BatchCreate`` accepts it and ``batches.fermentation_profile_id`` exists,
    but the create path built the row from a hand-picked list of fields that
    left it out, so the batch came back with no profile and no plan. The same
    list left out the other optional fields of ``BatchBase``; they are kept
    too, and an explicit source water profile wins over the default one.
    """
    recipe_id = create_base_recipe(client, db_session, name="Profiled Recipe")
    profile = client.post(
        "/fermentation-profiles",
        json={"name": "Ale 18 C", "is_pressurized": False, "is_template": False},
    )
    assert profile.status_code == 201, profile.text
    profile_id = profile.json()["id"]

    payload = {
        **build_batch_payload(recipe_id, "538"),
        "fermentation_profile_id": profile_id,
        "yeast_calc_settings": {"pitch_rate": 0.75},
    }
    created = client.post("/batches", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["fermentation_profile_id"] == profile_id
    assert created.json()["yeast_calc_settings"] == {"pitch_rate": 0.75}

    detail = client.get(f"/batches/{created.json()['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["fermentation_profile_id"] == profile_id

    stored = db_session.get(models.Batches, created.json()["id"])
    assert stored.fermentation_profile_id == profile_id


def test_create_batch_without_a_fermentation_profile_has_none(client, db_session):
    recipe_id = create_base_recipe(client, db_session, name="Unprofiled Recipe")
    created = client.post("/batches", json=build_batch_payload(recipe_id, "539"))
    assert created.status_code == 201, created.text
    assert created.json()["fermentation_profile_id"] is None


def test_create_batch_with_unknown_recipe_returns_404(client):
    response = client.post("/batches", json=build_batch_payload(999))
    assert response.status_code == 404
    assert response.json()["detail"] == "Recipe not found"


def test_create_batch_from_a_recipe_whose_inventory_is_a_number(
    client, db_session
):
    """The "New Batch" 500: an ingredient stock level that is already a float.

    GitHub #409. ``recipe_hops.inventory``, ``recipe_miscs.inventory`` and
    ``recipe_fermentables.inventory`` are ``Float`` columns, so the value
    ``create_batch`` hands to ``parse_numeric_value`` is normally a number --
    and ``re.match`` raises ``TypeError`` on a number. The blanket
    ``except Exception`` in ``create_batch`` turned that into a 500, so the
    front door of the batch workflow was broken for every recipe that had a
    stock level recorded against one of its hops or miscs: 20 of the 36
    recipes on live's New Batch dropdown.

    The stock levels are set through the session rather than the recipe POST
    because the recipe schema does not expose ``inventory``; what matters is
    the column type the endpoint reads back, which is the same either way.
    """
    recipe_id = create_base_recipe(client, db_session, name="Numeric Inventory")

    recipe = (
        db_session.query(models.Recipes)
        .filter(models.Recipes.id == recipe_id)
        .one()
    )
    # A float, an int-valued float and a whole number: the three shapes the
    # column can hand back.
    recipe.hops[0].inventory = 4.5
    recipe.miscs[0].inventory = 120.0
    recipe.fermentables[0].inventory = 18
    db_session.commit()

    response = client.post("/batches", json=build_batch_payload(recipe_id, "409"))
    assert response.status_code == 201, response.text
    batch = response.json()

    detail = client.get(f"/batches/{batch['id']}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()

    # Copied through as the numbers they already were, not truncated and not
    # replaced by the old 0.0 fallback.
    assert payload["inventory_hops"][0]["inventory"] == 4.5
    assert payload["inventory_miscs"][0]["inventory"] == 120.0


@pytest.mark.parametrize(
    "value,expected",
    [
        # The shape that crashed: a number, which is what a Float column
        # always hands back.
        (4.5, 4.5),
        (120.0, 120.0),
        (18, 18.0),
        (0, 0.0),
        (Decimal("2.25"), 2.25),
        # The shape the function was written for. Reachable through
        # ``_get_inventory_stock``, which branches on ``isinstance(str)``
        # before calling this, and through any row a pre-Float import left
        # behind.
        ("4.5 kg", 4.5),
        ("120", 120.0),
        # Nothing numeric at the front, and nothing numeric at all: 0.0, which
        # is what these have always returned. Turning that into None is a
        # different decision from fixing the crash.
        ("no stock", 0.0),
        ("", 0.0),
        (None, 0.0),
        # A bool is an int in Python and would otherwise come back as 1.0.
        # Stock is not a flag.
        (True, 0.0),
        ([], 0.0),
    ],
)
def test_parse_numeric_value_accepts_every_shape_the_column_returns(
    value, expected
):
    """``parse_numeric_value`` over each type that reaches it (#409).

    The crash was narrow -- ``re.match`` raises ``TypeError`` on anything that
    is not a string or bytes -- but the two call sites in ``create_batch`` sit
    behind a blanket ``except Exception`` that turns it into a 500, so the
    helper is where the contract belongs rather than at each call site.
    """
    assert parse_numeric_value(value) == expected


def test_update_batch_persists_changes(client, db_session):
    recipe_id = create_base_recipe(client, db_session, name="Update Recipe")

    create_resp = client.post("/batches", json=build_batch_payload(recipe_id))
    batch_id = create_resp.json()["id"]

    source = models.StyleGuidelineSource(name="Test Source", year=2025)
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    style = models.BeerStyle(
        guideline_source_id=source.id,
        name="Test Style",
        style_code="TST",
        is_custom=True,
        abv_min=4.0,
        abv_max=8.0,
        ibu_min=20,
        ibu_max=60,
        og_min=1.040,
        og_max=1.070,
    )
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)

    update_payload = {
        "batch_name": "Batch Updated",
        "batch_number": 42,
        "batch_size": 20.5,
        "brewer": "Updated Brewer",
        "brew_date": datetime(2024, 2, 2, 10, 30, 0).isoformat(),
        "style_id": style.id,
    }
    response = client.put(f"/batches/{batch_id}", json=update_payload)
    assert response.status_code == 200, response.text

    updated = response.json()
    assert updated["batch_name"] == "Batch Updated"
    assert updated["batch_number"] == 42
    assert updated["batch_size"] == pytest.approx(20.5)
    assert updated["brewer"] == "Updated Brewer"
    assert updated["recipe"]["style_id"] == style.id


def test_delete_batch_removes_inventory(client, db_session):
    recipe_id = create_base_recipe(client, db_session, name="Delete Recipe")
    create_resp = client.post("/batches", json=build_batch_payload(recipe_id))
    batch_id = create_resp.json()["id"]

    response = client.delete(f"/batches/{batch_id}")
    assert response.status_code == 204
    assert response.content == b""

    missing = client.get(f"/batches/{batch_id}")
    assert missing.status_code == 404

    assert (
        db_session.query(models.InventoryHop).filter_by(batch_id=batch_id).count() == 0
    )
    assert (
        db_session.query(models.InventoryFermentable)
        .filter_by(batch_id=batch_id)
        .count()
        == 0
    )
    assert (
        db_session.query(models.InventoryMisc).filter_by(batch_id=batch_id).count() == 0
    )
    assert (
        db_session.query(models.InventoryYeast).filter_by(batch_id=batch_id).count()
        == 0
    )


def _make_batch(client, db_session, name):
    recipe_id = create_base_recipe(client, db_session, name=name)
    resp = client.post("/batches", json=build_batch_payload(recipe_id))
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_delete_batch_with_tasks_succeeds(client, db_session):
    """#315: deleting a batch that has tasks must not 500. batch_id is NOT NULL,
    so the old un-cascaded relationship tried to UPDATE it to NULL."""
    batch_id = _make_batch(client, db_session, name="Tasks Recipe")
    db_session.add(models.BatchTask(batch_id=batch_id, title="Mash in"))
    db_session.commit()

    resp = client.delete(f"/batches/{batch_id}")
    assert resp.status_code == 204, resp.text
    assert (
        db_session.query(models.BatchTask).filter_by(batch_id=batch_id).count() == 0
    )


def test_delete_batch_with_schedule_succeeds(client, db_session):
    """#315: deleting a batch that has schedule rows must not 500."""
    batch_id = _make_batch(client, db_session, name="Schedule Recipe")
    db_session.add(models.BatchSchedule(batch_id=batch_id, step="primary"))
    db_session.commit()

    resp = client.delete(f"/batches/{batch_id}")
    assert resp.status_code == 204, resp.text
    assert (
        db_session.query(models.BatchSchedule).filter_by(batch_id=batch_id).count()
        == 0
    )


def test_delete_batch_with_yeast_harvest_preserves_harvest(client, db_session):
    """#315: deleting a batch you harvested yeast from must succeed; the harvest
    survives with source_batch_id cleared (it's a lineage record worth keeping)."""
    batch_id = _make_batch(client, db_session, name="Harvest Recipe")
    strain = models.YeastStrain(name="US-05")
    db_session.add(strain)
    db_session.commit()
    harvest = models.YeastHarvest(
        yeast_strain_id=strain.id,
        source_batch_id=batch_id,
        quantity_harvested=200.0,
    )
    db_session.add(harvest)
    db_session.commit()
    harvest_id = harvest.id

    resp = client.delete(f"/batches/{batch_id}")
    assert resp.status_code == 204, resp.text

    db_session.expire_all()
    surviving = db_session.query(models.YeastHarvest).filter_by(id=harvest_id).one()
    assert surviving.source_batch_id is None


def test_delete_batch_closes_the_open_device_assignment(client, db_session):
    """A deleted batch must not leave a device assignment open.

    ``devices.batch_id`` is ON DELETE SET NULL, so the hardware unassigns
    itself. ``device_assignments`` is the history, and its ``batch_id`` is SET
    NULL too -- so an untouched open row would claim forever that the device is
    *currently* reporting into a batch, and would no longer say which.
    """
    batch_id = _make_batch(client, db_session, name="Assignment Recipe")
    created = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "batch_id": batch_id,
        },
    )
    assert created.status_code == 201, created.text
    device_id = created.json()["id"]

    open_rows = client.get(f"/devices/{device_id}/assignments").json()
    assert len(open_rows) == 1
    assert open_rows[0]["unassigned_at"] is None

    resp = client.delete(f"/batches/{batch_id}")
    assert resp.status_code == 204, resp.text

    history = client.get(f"/devices/{device_id}/assignments").json()
    assert len(history) == 1, "the history row survives the batch"
    assert history[0]["unassigned_at"] is not None, "and is closed"
    # The batch id survives in the note -- appended, so the "device created"
    # note is not thrown away. It has to survive there because on PostgreSQL
    # the FK is ON DELETE SET NULL and the column is emptied by the delete.
    # (SQLite does not enforce FK actions unless asked, so ``batch_id`` is not
    # asserted here; the PostgreSQL behaviour is in
    # tests/test_migrations/test_t6_schema_postgres.py.)
    assert f"batch {batch_id} deleted" in history[0]["note"]
    assert "device created" in history[0]["note"]

    # And the device itself survives the batch.
    assert client.get(f"/devices/{device_id}").status_code == 200


def test_delete_batch_leaves_a_closed_assignment_alone(client, db_session):
    """A device moved off the batch earlier keeps the date it was moved."""
    first = _make_batch(client, db_session, name="Moved From Recipe")
    second = _make_batch(client, db_session, name="Moved To Recipe")
    device_id = client.post(
        "/devices",
        json={"name": "Cellar iSpindel", "device_type": "ispindel", "batch_id": first},
    ).json()["id"]
    client.put(f"/devices/{device_id}", json={"batch_id": second})

    closed_before = [
        row
        for row in client.get(f"/devices/{device_id}/assignments").json()
        if row["batch_id"] == first
    ][0]

    client.delete(f"/batches/{first}")

    closed_after = [
        row
        for row in client.get(f"/devices/{device_id}/assignments").json()
        if row["unassigned_at"] == closed_before["unassigned_at"]
    ]
    assert len(closed_after) == 1
    assert closed_after[0]["note"] == closed_before["note"]


def test_get_all_batches_returns_empty_list_when_no_batches(client):
    response = client.get("/batches")
    assert response.status_code == 200
    assert response.json() == []


def test_get_all_batches_returns_list_with_inventory(client, db_session):
    recipe_id = create_base_recipe(client, db_session, name="List Recipe")
    client.post("/batches", json=build_batch_payload(recipe_id, "001"))
    client.post("/batches", json=build_batch_payload(recipe_id, "002"))

    response = client.get("/batches")
    assert response.status_code == 200
    batches = response.json()

    assert len(batches) == 2

    # Verify each batch has the required inventory relationships loaded
    for batch in batches:
        assert "inventory_hops" in batch
        assert "inventory_fermentables" in batch
        assert "inventory_miscs" in batch
        assert "inventory_yeasts" in batch
        assert isinstance(batch["inventory_hops"], list)
        assert isinstance(batch["inventory_fermentables"], list)
        assert isinstance(batch["inventory_miscs"], list)
        assert isinstance(batch["inventory_yeasts"], list)
