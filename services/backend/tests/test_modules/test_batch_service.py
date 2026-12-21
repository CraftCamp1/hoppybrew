"""The batch service, called directly: no ``TestClient``, no HTTP (#305).

The endpoint tests in ``tests/test_endpoints/test_batch*.py`` prove the routes
still answer the same; these pin the service functions themselves, including
that every refusal is raised before anything is written.
"""

from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import func

import Database.Models as models
import Database.Schemas as schemas
from Database.enums import BatchStatus
from modules import batch_service
from modules.batch_service import (
    BatchHasNoRecipe,
    BatchNotFound,
    InvalidBatchStatus,
    InvalidStatusTransition,
    PackagingNotAllowed,
    RecipeNotFound,
    SupplierProductNotFound,
)

BREW_DAY = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)


def _recipe(db, name="Service IPA", is_batch=True, origin_recipe_id=None):
    recipe = models.Recipes(
        name=name,
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
        is_batch=is_batch,
        origin_recipe_id=origin_recipe_id,
    )
    db.add(recipe)
    db.commit()
    return recipe


def _batch(db, recipe_id=None, status=BatchStatus.PLANNING, **fields):
    if recipe_id is None:
        recipe_id = _recipe(db).id
    batch = models.Batches(
        recipe_id=recipe_id,
        batch_name="Service Batch",
        batch_number=1,
        batch_size=20.0,
        brewer="Tester",
        brew_date=BREW_DAY,
        status=status.value,
        **fields,
    )
    db.add(batch)
    db.commit()
    return batch


def _history(db, batch_id):
    return (
        db.query(models.BatchWorkflowHistory)
        .filter(models.BatchWorkflowHistory.batch_id == batch_id)
        .all()
    )


def _milestone(db, batch_id, milestone_type):
    return (
        db.query(models.BatchTask)
        .filter(
            models.BatchTask.batch_id == batch_id,
            models.BatchTask.milestone_type == milestone_type,
        )
        .one_or_none()
    )


def _packaging_request(**overrides):
    fields = {name: None for name in batch_service.PACKAGING_FIELDS}
    fields.update(
        packaging_date=date(2026, 10, 21),
        package_type="keg",
        carbonation_method="forced",
        notes=None,
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------


def test_get_batch_raises_batch_not_found_with_the_old_detail(db_session):
    with pytest.raises(BatchNotFound) as caught:
        batch_service.get_batch(db_session, 999)
    assert caught.value.detail == "Batch not found"

    with pytest.raises(BatchNotFound):
        batch_service.get_batch_detail(db_session, 999)


def test_list_query_and_count_see_every_batch(db_session):
    _batch(db_session)
    _batch(db_session)
    assert batch_service.count_batches(db_session) == 2
    assert len(batch_service.batch_list_query(db_session).all()) == 2


def test_status_transitions_reads_the_state_machine(db_session):
    batch = _batch(db_session, status=BatchStatus.PLANNING)
    current, allowed = batch_service.status_transitions(db_session, batch.id)
    assert current is BatchStatus.PLANNING
    assert allowed == [BatchStatus.BREWING, BatchStatus.ARCHIVED]


# --------------------------------------------------------------------------
# the state machine
# --------------------------------------------------------------------------


def test_a_move_to_the_same_status_is_refused():
    with pytest.raises(InvalidStatusTransition) as caught:
        batch_service.ensure_transition_allowed(
            BatchStatus.BREWING, BatchStatus.BREWING
        )
    assert caught.value.detail == "Batch is already in brewing status"


def test_an_illegal_move_names_the_legal_ones():
    with pytest.raises(InvalidStatusTransition) as caught:
        batch_service.ensure_transition_allowed(
            BatchStatus.PLANNING, BatchStatus.COMPLETE
        )
    assert caught.value.detail == (
        "Invalid status transition from planning to complete. "
        "Valid transitions: brewing, archived"
    )


def test_a_legal_move_passes():
    batch_service.ensure_transition_allowed(
        BatchStatus.PLANNING, BatchStatus.BREWING
    )


def test_change_status_refuses_an_unknown_status_and_writes_nothing(db_session):
    batch = _batch(db_session)
    with pytest.raises(InvalidBatchStatus) as caught:
        batch_service.change_status(db_session, batch, "boiling", None)
    assert caught.value.detail.startswith("Invalid status 'boiling'. Valid statuses: ")
    db_session.rollback()
    assert _history(db_session, batch.id) == []


def test_change_status_records_history_and_anchors_fermentation(db_session):
    batch = _batch(db_session, status=BatchStatus.BREWING)

    batch_service.change_status(db_session, batch, "fermenting", "pitched")

    assert batch.status == "fermenting"
    assert batch.fermentation_started_at is not None
    [entry] = _history(db_session, batch.id)
    assert (entry.from_status, entry.to_status, entry.notes) == (
        "brewing",
        "fermenting",
        "pitched",
    )


def test_entering_conditioning_keeps_an_existing_start_date(db_session):
    started = date(2026, 10, 10)
    batch = _batch(
        db_session,
        status=BatchStatus.FERMENTING,
        conditioning_start_date=started,
    )
    batch_service.change_status(db_session, batch, "conditioning", None)
    assert batch.conditioning_start_date == started


# --------------------------------------------------------------------------
# editing
# --------------------------------------------------------------------------


def test_update_batch_with_a_style_but_no_recipe_is_refused(db_session):
    # ``batches.recipe_id`` is NOT NULL, so this is a batch whose recipe row
    # is gone; a stand-in object is the honest way to get one.
    batch = SimpleNamespace(recipe=None)
    with pytest.raises(BatchHasNoRecipe) as caught:
        batch_service.update_batch(db_session, batch, {"style_id": None})
    assert caught.value.detail == "Batch has no recipe assigned"


def test_update_batch_points_keg_day_at_the_planned_date(db_session):
    batch = _batch(db_session)
    planned = date(2026, 11, 2)

    batch_service.update_batch(
        db_session, batch, {"planned_packaging_date": planned, "brewer": "Alice"}
    )

    assert batch.brewer == "Alice"
    assert _milestone(db_session, batch.id, "keg_day").scheduled_date == planned


def test_update_batch_does_not_mutate_the_callers_payload(db_session):
    batch = _batch(db_session, recipe_id=_recipe(db_session).id)
    payload = {"style_id": None}
    batch_service.update_batch(db_session, batch, payload)
    assert payload == {"style_id": None}


def test_set_owner_moves_the_snapshot_but_not_the_source_recipe(db_session):
    user = models.Users(username="bob", email="bob@example.org")
    db_session.add(user)
    db_session.commit()
    source = _recipe(db_session, name="Source", is_batch=False)
    snapshot = _recipe(db_session, origin_recipe_id=source.id)
    batch = _batch(db_session, recipe_id=snapshot.id)

    batch_service.set_owner(db_session, batch, user.id)

    assert batch.owner_id == user.id
    assert snapshot.owner_id == user.id
    assert source.owner_id is None


def _supplier_product(db):
    supplier = models.ScrapingSupplier(
        name="Sourcing Supplier",
        website_url="https://sourcing.example",
        country_code="NOR",
        currency="NOK",
    )
    db.add(supplier)
    db.commit()
    product = models.SupplierProduct(
        supplier_id=supplier.id,
        product_url="https://sourcing.example/cascade",
        name="Cascade 100 g",
        product_data={},
    )
    db.add(product)
    db.commit()
    return product


def test_ingredient_sourcing_pairs_and_unpairs(db_session):
    batch = _batch(db_session)
    product = _supplier_product(db_session)

    batch_service.set_ingredient_sourcing(
        db_session, batch, "hop", "Cascade", product.id
    )
    assert batch.ingredient_sourcing == {"hop": {"Cascade": product.id}}

    batch_service.set_ingredient_sourcing(db_session, batch, "hop", "Cascade", None)
    assert batch.ingredient_sourcing == {"hop": {}}


def test_ingredient_sourcing_to_a_missing_product_is_refused(db_session):
    """#523: an unknown supplier product is refused before anything is written."""
    batch = _batch(db_session)

    with pytest.raises(SupplierProductNotFound) as caught:
        batch_service.set_ingredient_sourcing(db_session, batch, "hop", "Cascade", 999)

    assert caught.value.detail == "Supplier product 999 not found"
    db_session.refresh(batch)
    assert not batch.ingredient_sourcing


# --------------------------------------------------------------------------
# deleting
# --------------------------------------------------------------------------


def test_delete_batch_takes_its_snapshot_and_keeps_the_source(db_session):
    source = _recipe(db_session, name="Source", is_batch=False)
    snapshot = _recipe(db_session, origin_recipe_id=source.id)
    batch = _batch(db_session, recipe_id=snapshot.id)
    batch_id, snapshot_id, source_id = batch.id, snapshot.id, source.id

    batch_service.delete_batch(db_session, batch_id)

    assert db_session.get(models.Batches, batch_id) is None
    assert db_session.get(models.Recipes, snapshot_id) is None
    assert db_session.get(models.Recipes, source_id) is not None


def test_delete_batch_never_takes_an_ordinary_recipe(db_session):
    recipe = _recipe(db_session, is_batch=False)
    batch = _batch(db_session, recipe_id=recipe.id)
    recipe_id = recipe.id

    batch_service.delete_batch(db_session, batch.id)

    assert db_session.get(models.Recipes, recipe_id) is not None


def test_delete_batch_closes_an_open_device_assignment(db_session):
    batch = _batch(db_session)
    device = models.Device(name="iSpindel 1", device_type="ispindel")
    db_session.add(device)
    db_session.commit()
    assignment = models.DeviceAssignment(
        device_id=device.id, batch_id=batch.id, note="device created"
    )
    db_session.add(assignment)
    db_session.commit()
    batch_id = batch.id

    batch_service.delete_batch(db_session, batch_id)

    db_session.refresh(assignment)
    assert assignment.unassigned_at is not None
    assert assignment.note == f"device created; batch {batch_id} deleted"


def test_delete_a_missing_batch_is_batch_not_found(db_session):
    with pytest.raises(BatchNotFound):
        batch_service.delete_batch(db_session, 999)


# --------------------------------------------------------------------------
# packaging
# --------------------------------------------------------------------------


def test_suggested_ready_to_drink_date():
    packaged = date(2026, 10, 21)
    assert batch_service.suggested_ready_to_drink_date(packaged, "forced") == date(
        2026, 10, 28
    )
    assert batch_service.suggested_ready_to_drink_date(packaged, "priming") == date(
        2026, 11, 4
    )
    assert batch_service.suggested_ready_to_drink_date(packaged, "none") is None
    assert batch_service.suggested_ready_to_drink_date(None, "forced") is None


def test_packaging_outside_fermenting_and_conditioning_is_refused_before_any_write(
    db_session,
):
    batch = _batch(db_session, status=BatchStatus.COMPLETE, measured_og=1.050)

    with pytest.raises(PackagingNotAllowed) as caught:
        batch_service.record_packaging(db_session, batch, _packaging_request())

    assert "this batch is complete" in caught.value.detail
    assert batch.status == "complete"
    assert batch.measured_og == 1.050
    assert _history(db_session, batch.id) == []


def test_packaging_writes_the_record_and_the_transition(db_session):
    batch = _batch(db_session, status=BatchStatus.FERMENTING)
    request = _packaging_request(
        measured_og=1.050,
        measured_fg=1.010,
        ready_to_drink_date=date(2026, 10, 28),
    )

    packaged, warnings = batch_service.record_packaging(db_session, batch, request)

    assert packaged.status == "conditioning"
    assert packaged.conditioning_start_date == date(2026, 10, 21)
    assert packaged.measured_abv == pytest.approx(5.25, abs=0.1)
    [entry] = _history(db_session, batch.id)
    assert (entry.from_status, entry.to_status) == ("fermenting", "conditioning")
    assert _milestone(db_session, batch.id, "keg_day").scheduled_date == date(
        2026, 10, 21
    )
    assert _milestone(db_session, batch.id, "ready").scheduled_date == date(
        2026, 10, 28
    )
    # forced, no keg pressure recorded
    assert warnings == [
        "No keg pressure recorded, so the carbonation this batch reached "
        "cannot be worked out."
    ]


def test_packaging_with_og_not_above_fg_warns_instead_of_refusing(db_session):
    batch = _batch(db_session, status=BatchStatus.CONDITIONING)
    request = _packaging_request(
        measured_og=1.010, measured_fg=1.012, carb_pressure_psi=12.0
    )

    packaged, warnings = batch_service.record_packaging(db_session, batch, request)

    # Already conditioning: the record only, no move.
    assert packaged.status == "conditioning"
    assert _history(db_session, batch.id) == []
    assert packaged.measured_abv is None
    assert warnings[-1].startswith("The measured OG is not above the measured FG")


def test_upsert_milestone_clears_but_never_deletes(db_session):
    batch = _batch(db_session)
    batch_service.upsert_milestone(db_session, batch.id, "ready", date(2026, 11, 1))
    db_session.commit()

    batch_service.upsert_milestone(db_session, batch.id, "ready", None)
    db_session.commit()

    task = _milestone(db_session, batch.id, "ready")
    assert task is not None and task.scheduled_date is None
    assert task.title == "Ready to Drink"


def test_upsert_milestone_creates_nothing_for_no_date(db_session):
    batch = _batch(db_session)
    batch_service.upsert_milestone(db_session, batch.id, "keg_day", None)
    db_session.commit()
    assert _milestone(db_session, batch.id, "keg_day") is None


# --------------------------------------------------------------------------
# creating
# --------------------------------------------------------------------------


def _recipe_with_ingredients(db, hop_inventory=3.5, misc_inventory=None):
    recipe = _recipe(db, name="Source IPA", is_batch=False)
    db.add_all(
        [
            models.RecipeHop(
                name="Cascade", amount=0.03, inventory=hop_inventory, recipe_id=recipe.id
            ),
            models.RecipeFermentable(name="Pale Malt", amount=5.0, recipe_id=recipe.id),
            models.RecipeMisc(
                name="Irish Moss", amount=0.005, inventory=misc_inventory, recipe_id=recipe.id
            ),
            models.RecipeYeast(name="US-05", amount=1.0, recipe_id=recipe.id),
        ]
    )
    db.commit()
    return recipe


def _batch_create(recipe_id, **fields):
    return schemas.BatchCreate(
        recipe_id=recipe_id,
        batch_name="Created Batch",
        batch_number=7,
        batch_size=20.0,
        brewer="Tester",
        brew_date=BREW_DAY,
        **fields,
    )


def _count(db, model_cls):
    return db.query(func.count(model_cls.id)).scalar()


def test_create_batch_refuses_a_missing_recipe_before_adding_anything(db_session):
    with pytest.raises(RecipeNotFound) as caught:
        batch_service.create_batch(db_session, _batch_create(999), None)

    assert caught.value.detail == "Recipe not found"
    assert not db_session.new


def test_create_batch_stages_the_copy_the_batch_history_and_ingredients(db_session):
    recipe = _recipe_with_ingredients(db_session)
    owner = models.Users(
        username="creator", email="creator@example.com", hashed_password="x", is_active=True
    )
    db_session.add(owner)
    db_session.commit()

    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), owner.id)
    db_session.commit()

    copy = batch.recipe
    assert copy.id != recipe.id
    assert copy.is_batch is True
    assert copy.origin_recipe_id == recipe.id
    assert copy.name == "Source IPA"
    # #444: the creator owns both the batch and its snapshot.
    assert batch.owner_id == owner.id and copy.owner_id == owner.id
    assert batch.status == BatchStatus.PLANNING.value

    (history,) = _history(db_session, batch.id)
    assert history.from_status is None
    assert history.to_status == "planning"
    assert history.notes == "Batch created"

    assert [h.name for h in batch.inventory_hops] == ["Cascade"]
    assert batch.inventory_hops[0].inventory == 3.5
    assert [f.name for f in batch.inventory_fermentables] == ["Pale Malt"]
    assert [m.name for m in batch.inventory_miscs] == ["Irish Moss"]
    # parse_numeric_value turns "no stock recorded" into 0.0.
    assert batch.inventory_miscs[0].inventory == 0.0
    assert [y.name for y in batch.inventory_yeasts] == ["US-05"]


def test_create_batch_does_not_commit(db_session):
    """The router owns the one commit (#411): a rollback leaves nothing."""
    recipe = _recipe_with_ingredients(db_session)
    tables = (
        models.Batches,
        models.Recipes,
        models.BatchWorkflowHistory,
        models.InventoryHop,
        models.InventoryFermentable,
        models.InventoryMisc,
        models.InventoryYeast,
        # #577: and the snapshot's own ingredient rows.
        models.RecipeHop,
        models.RecipeFermentable,
        models.RecipeMisc,
        models.RecipeYeast,
    )
    before = [_count(db_session, model_cls) for model_cls in tables]

    batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.rollback()

    assert [_count(db_session, model_cls) for model_cls in tables] == before


def test_create_batch_reads_stock_through_the_parse_numeric_it_is_given(db_session):
    recipe = _recipe_with_ingredients(db_session, hop_inventory=2.0, misc_inventory=1.0)
    seen = []

    def parse(value):
        seen.append(value)
        return 42.0

    batch = batch_service.create_batch(
        db_session, _batch_create(recipe.id), None, parse_numeric=parse
    )

    assert seen == [2.0, 1.0]  # the hop, then the misc
    db_session.flush()  # the session does not autoflush
    hop = db_session.query(models.InventoryHop).filter_by(batch_id=batch.id).one()
    assert hop.inventory == 42.0
    db_session.rollback()


def test_create_batch_takes_the_default_source_water_unless_one_is_given(db_session):
    recipe = _recipe_with_ingredients(db_session)
    default = models.WaterProfiles(name="Tap", profile_type="source", is_default=True)
    other = models.WaterProfiles(name="Spring", profile_type="source", is_default=False)
    db_session.add_all([default, other])
    db_session.commit()

    implicit = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    explicit = batch_service.create_batch(
        db_session, _batch_create(recipe.id, source_water_profile_id=other.id), None
    )
    db_session.commit()

    assert implicit.source_water_profile_id == default.id
    assert explicit.source_water_profile_id == other.id


def test_create_batch_copies_style_picture_and_pot(db_session):
    """#561: the snapshot lost the recipe's style, image and equipment."""
    recipe = _recipe_with_ingredients(db_session)
    source = models.StyleGuidelineSource(name="BJCP 2021", year=2021)
    db_session.add(source)
    db_session.flush()
    style = models.BeerStyle(guideline_source_id=source.id, name="American IPA")
    pot = models.EquipmentProfiles(name="Kettle 70L")
    db_session.add_all([style, pot])
    db_session.flush()
    recipe.style_id = style.id
    recipe.image_url = "/uploads/recipes/ipa.jpg"
    recipe.equipment_id = pot.id
    db_session.commit()

    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.commit()

    copy = batch.recipe
    assert (copy.style_id, copy.image_url, copy.equipment_id) == (
        style.id,
        "/uploads/recipes/ipa.jpg",
        pot.id,
    )


def test_create_batch_copies_a_fermentable_stock_level(db_session):
    """#561: hops and miscs got the recipe's stock level, fermentables not.

    A fermentable with none recorded stays NULL, so the legacy stock check
    still falls back to its amount as before rather than seeing 0.0.
    """
    recipe = _recipe_with_ingredients(db_session)
    db_session.add(
        models.RecipeFermentable(
            name="Munich", amount=1.0, inventory=12.5, recipe_id=recipe.id
        )
    )
    db_session.commit()

    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.commit()

    stock = {f.name: f.inventory for f in batch.inventory_fermentables}
    assert stock == {"Pale Malt": None, "Munich": 12.5}


def _rows(db, model_cls, recipe_id):
    return (
        db.query(model_cls)
        .filter(model_cls.recipe_id == recipe_id)
        .order_by(model_cls.id)
        .all()
    )


def test_create_batch_copies_the_ingredient_rows_onto_the_snapshot(db_session):
    """#577: the snapshot got the recipe row and none of its ingredients, so
    "the recipe as brewed" (#565's read-only page) listed nothing."""
    recipe = _recipe_with_ingredients(db_session)
    stock = models.StockItem(name="Cascade", category="hop", default_unit="g")
    db_session.add(stock)
    db_session.commit()
    hop = _rows(db_session, models.RecipeHop, recipe.id)[0]
    hop.stock_item_id = stock.id
    hop.use = "Boil"
    hop.time = 60
    db_session.commit()

    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.commit()

    snapshot_id = batch.recipe_id
    [copied_hop] = _rows(db_session, models.RecipeHop, snapshot_id)
    assert copied_hop.id != hop.id
    assert (
        copied_hop.name,
        copied_hop.amount,
        copied_hop.use,
        copied_hop.time,
        copied_hop.inventory,
    ) == ("Cascade", 0.03, "Boil", 60, 3.5)
    # The stock link is kept, as a clone keeps it.
    assert copied_hop.stock_item_id == stock.id
    assert [f.name for f in _rows(db_session, models.RecipeFermentable, snapshot_id)] == [
        "Pale Malt"
    ]
    assert [m.name for m in _rows(db_session, models.RecipeMisc, snapshot_id)] == [
        "Irish Moss"
    ]
    assert [y.name for y in _rows(db_session, models.RecipeYeast, snapshot_id)] == [
        "US-05"
    ]
    # The source recipe keeps its own rows, one of each.
    assert len(_rows(db_session, models.RecipeHop, recipe.id)) == 1
    # The batch's own copies are still written beside them.
    assert [h.name for h in batch.inventory_hops] == ["Cascade"]


def test_the_snapshot_answers_the_availability_check(db_session):
    """#577: the check on a batch's snapshot id listed nothing."""
    from modules import inventory_service

    recipe = _recipe_with_ingredients(db_session)
    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.commit()

    entries = inventory_service.recipe_availability(db_session, batch.recipe_id)

    assert [(e.inventory_item_type, e.name) for e in entries] == [
        ("hop", "Cascade"),
        ("fermentable", "Pale Malt"),
        ("yeast", "US-05"),
        ("misc", "Irish Moss"),
    ]


def test_deleting_a_created_batch_takes_its_snapshots_ingredients(db_session):
    recipe = _recipe_with_ingredients(db_session)
    batch = batch_service.create_batch(db_session, _batch_create(recipe.id), None)
    db_session.commit()
    snapshot_id = batch.recipe_id

    batch_service.delete_batch(db_session, batch.id)

    assert db_session.get(models.Recipes, snapshot_id) is None
    for model_cls in (
        models.RecipeHop,
        models.RecipeFermentable,
        models.RecipeMisc,
        models.RecipeYeast,
    ):
        assert _rows(db_session, model_cls, snapshot_id) == []
        assert len(_rows(db_session, model_cls, recipe.id)) == 1


def test_create_batch_refuses_a_brewed_snapshot(db_session):
    """#566: a batch from a snapshot is a copy of a copy; 409 like #551."""
    snapshot = _recipe(db_session, is_batch=True)

    with pytest.raises(batch_service.RecipeIsBrewedSnapshot) as caught:
        batch_service.create_batch(db_session, _batch_create(snapshot.id), None)

    assert caught.value.detail == (
        "This is the recipe a batch was brewed from, so it is a record of "
        "that brew and cannot start a new batch. Start the batch from the "
        "recipe it came from instead."
    )
    assert not db_session.new
