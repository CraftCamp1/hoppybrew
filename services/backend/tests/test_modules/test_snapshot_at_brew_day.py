"""The brewed snapshot is taken again on brew day (#586, item 3).

A batch's ``is_batch`` snapshot gets its ingredient rows when the batch is
created (#577). The planning phase changes the batch's own ``Inventory*`` rows
-- the planning card's "Add misc" is a ``POST /inventory/miscs`` with the
batch's id -- and not the snapshot, so the "recipe as brewed" page showed the
recipe as it stood when the batch was created.

The owner's decision (option B in #597): when the batch moves from planning
to brewing, the snapshot's ingredient rows are refreshed from the batch's
``Inventory*`` rows, once, and frozen from then on. These tests pin:

1. what the refresh takes from the batch, and what it keeps of the recipe
   rows (stock link, stage, duration, hop oils...);
2. when it runs, and when it does not (imported batches, a batch that was
   already brewed, a refused transition);
3. the metrics it recomputes, and only when their inputs changed;
4. that the snapshot's public write routes are still refused.
"""

import pytest

import Database.Models as models
from Database.Models.stock_ledger import StockItem
from modules import batch_service
from modules.recipe_service import calculate_recipe_metrics

READ_ONLY = "This is the recipe a batch was brewed from"


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------


def _recipe(db, *, name="Brew Day Pale", with_oils=True, **fields):
    """A recipe with recipe-only columns set on every ingredient row.

    Built on the models, not ``POST /recipes``, because the write schema has
    no hop oils and those are among the columns a refresh must keep.
    """
    stock = StockItem(name="Magnum pellets", category="hop", default_unit="g")
    db.add(stock)
    db.flush()
    recipe = models.Recipes(
        name=name,
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
        og=1.050,
        fg=1.010,
        # The figures an imported or hand-entered recipe carries. The app's
        # own recomputation would give something else for every one of them.
        ibu=33.3,
        est_color=7.7,
        abv=5.1,
        est_abv=5.1,
        **fields,
    )
    recipe.hops = [
        models.RecipeHop(
            name="Magnum", alpha=12.0, amount=20.0, use="Boil", time=60,
            form="Pellet", display_amount="20 g", display_time="60 min",
            stock_item_id=stock.id, stage="boil", duration=60,
            myrcene=30.0 if with_oils else None, version=1,
        ),
        models.RecipeHop(
            name="Citra", alpha=13.0, amount=15.0, use="Boil", time=10,
            form="Pellet", stage="boil", duration=10,
        ),
        models.RecipeHop(
            name="Citra", alpha=13.0, amount=50.0, use="Dry Hop", time=0,
            form="Pellet", stage="fermentation", duration=4320,
        ),
    ]
    recipe.fermentables = [
        models.RecipeFermentable(
            name="Pale Ale Malt", type="Grain", color=3.0, amount=4.5,
            stage="mash", moisture=4.0, diastatic_power=50.0,
        ),
        models.RecipeFermentable(
            name="Crystal 60", type="Grain", color=60.0, amount=0.3,
            stage="mash",
        ),
    ]
    recipe.yeasts = [
        models.RecipeYeast(
            name="US-05", type="Ale", form="Dry", amount=1.0,
            laboratory="Fermentis", stage="fermentation", culture_date="2026-11-01",
        )
    ]
    recipe.miscs = [
        models.RecipeMisc(
            name="Irish Moss", type="Fining", use="Boil", amount=2.5, time=15,
            stage="boil", duration=15,
        )
    ]
    db.add(recipe)
    db.commit()
    return recipe


def _create_batch(client, recipe_id, **fields):
    body = {
        "recipe_id": recipe_id,
        "batch_name": "Brew Day Batch",
        "batch_number": 1,
        "batch_size": 20.0,
        "brewer": "Tester",
        "brew_date": "2026-12-01",
    }
    body.update(fields)
    response = client.post("/batches", json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def _status(client, batch_id, status):
    response = client.put(f"/batches/{batch_id}/status", json={"status": status})
    assert response.status_code == 200, response.text
    return response.json()


def _snapshot(client, snapshot_id):
    response = client.get(f"/recipes/{snapshot_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _named(rows, name):
    return [row for row in rows if row["name"] == name]


def _batch_rows(db, model_cls, batch_id):
    db.expire_all()
    return (
        db.query(model_cls)
        .filter(model_cls.batch_id == batch_id)
        .order_by(model_cls.id)
        .all()
    )


@pytest.fixture()
def planned(client, db_session):
    """A recipe, a batch of it in planning, and the batch's snapshot id."""
    recipe = _recipe(db_session)
    batch = _create_batch(client, recipe.id)
    return {
        "recipe_id": recipe.id,
        "batch_id": batch["id"],
        "snapshot_id": batch["recipe_id"],
    }


def _plan_changes(client, db, batch_id):
    """What the planning phase does to the batch's ``Inventory*`` rows.

    Magnum goes from 20 g to 30 g, the Crystal is dropped, the 10-minute
    Citra is dropped (the dry-hop Citra stays and goes to 60 g), and a misc is
    added the way the planning card adds one.
    """
    hops = _batch_rows(db, models.InventoryHop, batch_id)
    magnum = next(h for h in hops if h.name == "Magnum")
    magnum.amount = 30.0
    boil_citra = next(h for h in hops if h.name == "Citra" and h.use == "Boil")
    dry_citra = next(h for h in hops if h.name == "Citra" and h.use == "Dry Hop")
    dry_citra.amount = 60.0
    db.delete(boil_citra)
    db.commit()  # before the next read, which expires the session
    crystal = next(
        f for f in _batch_rows(db, models.InventoryFermentable, batch_id)
        if f.name == "Crystal 60"
    )
    db.delete(crystal)
    db.commit()

    response = client.post(
        "/inventory/miscs",
        json={
            "name": "Yeast Nutrient", "type": "Other", "use": "Boil",
            "amount": 5, "time": 10, "batch_id": batch_id,
        },
    )
    assert response.status_code == 201, response.text


# --------------------------------------------------------------------------
# 1. What the refresh takes, and what it keeps
# --------------------------------------------------------------------------


def test_planning_changes_are_not_on_the_snapshot_before_brew_day(
    client, db_session, planned
):
    _plan_changes(client, db_session, planned["batch_id"])

    snapshot = _snapshot(client, planned["snapshot_id"])

    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0
    assert len(_named(snapshot["fermentables"], "Crystal 60")) == 1
    assert _named(snapshot["miscs"], "Yeast Nutrient") == []


def test_brew_day_takes_the_snapshot_from_the_batch_s_ingredients(
    client, db_session, planned
):
    before = _snapshot(client, planned["snapshot_id"])
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")
    after = _snapshot(client, planned["snapshot_id"])

    # Changed rows take the batch's amount.
    magnum = _named(after["hops"], "Magnum")
    assert [h["amount"] for h in magnum] == [30.0]
    citra = _named(after["hops"], "Citra")
    assert [(h["use"], h["amount"]) for h in citra] == [("Dry Hop", 60.0)]
    # Removed rows are gone, added rows are there.
    assert _named(after["fermentables"], "Crystal 60") == []
    nutrient = _named(after["miscs"], "Yeast Nutrient")
    assert len(nutrient) == 1
    assert nutrient[0]["amount"] == 5.0
    assert nutrient[0]["time"] == 10
    # Untouched rows are untouched.
    assert _named(after["yeasts"], "US-05") == _named(before["yeasts"], "US-05")
    assert _named(after["fermentables"], "Pale Ale Malt") == _named(
        before["fermentables"], "Pale Ale Malt"
    )
    assert _named(after["miscs"], "Irish Moss") == _named(
        before["miscs"], "Irish Moss"
    )


def test_a_changed_row_keeps_its_recipe_only_columns_and_its_id(
    client, db_session, planned
):
    before = _snapshot(client, planned["snapshot_id"])
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    magnum_before = _named(before["hops"], "Magnum")[0]
    magnum = db_session.get(models.RecipeHop, magnum_before["id"])
    assert magnum is not None and magnum.amount == 30.0
    assert magnum.stock_item_id == magnum_before["stock_item_id"] is not None
    assert (magnum.stage, magnum.duration, magnum.myrcene, magnum.version) == (
        "boil", 60, 30.0, 1,
    )
    # The dry-hop Citra was matched to the dry-hop recipe row, not to the
    # 10-minute one that was dropped, so it keeps the fermentation stage.
    dry_before = next(
        h for h in _named(before["hops"], "Citra") if h["use"] == "Dry Hop"
    )
    dry = db_session.get(models.RecipeHop, dry_before["id"])
    assert (dry.amount, dry.stage, dry.duration) == (60.0, "fermentation", 4320)


def test_an_added_row_has_the_copied_columns_only(client, db_session, planned):
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    added = (
        db_session.query(models.RecipeMisc)
        .filter(
            models.RecipeMisc.recipe_id == planned["snapshot_id"],
            models.RecipeMisc.name == "Yeast Nutrient",
        )
        .one()
    )
    assert (added.type, added.use, added.amount, added.time) == (
        "Other", "Boil", 5.0, 10,
    )
    assert added.stock_item_id is None
    assert added.stage is None and added.duration is None
    # The batch row's "" display strings are not carried over as text.
    assert added.display_amount is None and added.display_time is None


def test_a_changed_amount_drops_the_display_text_that_named_the_old_one(
    client, db_session, planned
):
    """``display_amount`` wins over ``amount`` on the recipe page, so a "20 g"
    left beside an amount of 30 would show the old amount."""
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    magnum = _named(_snapshot(client, planned["snapshot_id"])["hops"], "Magnum")[0]
    assert magnum["amount"] == 30.0
    assert magnum["display_amount"] is None
    # The time did not change, so its text stays.
    assert magnum["display_time"] == "60 min"


def test_the_batch_copy_of_a_fractional_misc_is_not_a_change(
    client, db_session, planned
):
    """``inventory_miscs.amount`` and ``.time`` were integers until
    ``0089_column_types``, so on Postgres the batch copy of a 2.5 g misc held
    a whole number, and #603 compared the two rounded. The copy now holds
    2.5 itself: brew day finds nothing to take."""
    misc = next(
        m for m in _batch_rows(db_session, models.InventoryMisc, planned["batch_id"])
        if m.name == "Irish Moss"
    )
    assert misc.amount == 2.5
    before = _snapshot(client, planned["snapshot_id"])
    batch = db_session.get(models.Batches, planned["batch_id"])

    assert batch_service.refresh_brewed_snapshot(db_session, batch) is False

    after = _snapshot(client, planned["snapshot_id"])
    assert _named(after["miscs"], "Irish Moss") == _named(before["miscs"], "Irish Moss")


@pytest.mark.parametrize("planned_amount", [2, 3])
def test_a_misc_changed_by_half_a_gram_is_a_change(
    client, db_session, planned, planned_amount
):
    """2.5 g planned down to 2 or up to 3 is an edit like any other. While
    the column was an integer it was taken for the column's own rounding and
    the snapshot kept 2.5."""
    misc = next(
        m for m in _batch_rows(db_session, models.InventoryMisc, planned["batch_id"])
        if m.name == "Irish Moss"
    )
    misc.amount = planned_amount
    db_session.commit()

    _status(client, planned["batch_id"], "brewing")

    moss = _named(_snapshot(client, planned["snapshot_id"])["miscs"], "Irish Moss")
    assert [m["amount"] for m in moss] == [planned_amount]


def test_names_match_whatever_their_case_and_spacing(client, db_session, planned):
    before = _snapshot(client, planned["snapshot_id"])
    yeast = _batch_rows(db_session, models.InventoryYeast, planned["batch_id"])[0]
    yeast.name = " us-05 "
    yeast.amount = 2.0
    db_session.commit()

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    yeast_before = before["yeasts"][0]
    row = db_session.get(models.RecipeYeast, yeast_before["id"])
    assert row is not None, "the yeast row was replaced instead of matched"
    assert row.amount == 2.0
    assert (row.stage, row.culture_date) == ("fermentation", "2026-11-01")


def test_the_batch_s_equipment_goes_onto_the_snapshot(client, db_session, planned):
    pot = models.EquipmentProfiles(name="Brew Day Kettle 40L")
    db_session.add(pot)
    db_session.commit()
    response = client.put(
        f"/batches/{planned['batch_id']}", json={"equipment_id": pot.id}
    )
    assert response.status_code == 200, response.text

    _status(client, planned["batch_id"], "brewing")

    assert _snapshot(client, planned["snapshot_id"])["equipment_id"] == pot.id


def test_the_batch_s_size_goes_onto_the_snapshot(client, db_session, planned):
    """The snapshot is the batch as it stands on brew day, its size included.

    Until #604 the size was left alone, because the planning card's scale
    saved ``batch_size`` and no amount: the amounts were still the recipe's.
    Scaling now saves both (``scale_batch``), so the batch's size is the size
    its amounts are for. ``test_batch_planning_amounts.py`` has the scaled
    cases and what happens to the stored figures.
    """
    response = client.put(
        f"/batches/{planned['batch_id']}", json={"batch_size": 30.0}
    )
    assert response.status_code == 200, response.text

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["batch_size"] == 30.0
    assert snapshot["boil_size"] == pytest.approx(37.5)  # 25 L x 30/20


def test_a_batch_with_no_size_leaves_the_snapshot_s_size(
    client, db_session, planned
):
    """0 L is "not set" (the new-batch form's default), not a size to record."""
    response = client.put(f"/batches/{planned['batch_id']}", json={"batch_size": 0})
    assert response.status_code == 200, response.text

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert (snapshot["batch_size"], snapshot["boil_size"]) == (20.0, 25.0)
    assert (snapshot["ibu"], snapshot["est_color"]) == (33.3, 7.7)


# --------------------------------------------------------------------------
# 2. When it runs
# --------------------------------------------------------------------------


def test_after_brew_day_the_snapshot_is_frozen(client, db_session, planned):
    _status(client, planned["batch_id"], "brewing")
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "fermenting")
    _status(client, planned["batch_id"], "conditioning")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0
    assert _named(snapshot["miscs"], "Yeast Nutrient") == []


def test_back_to_planning_before_anything_was_brewed_refreshes_again(
    client, db_session, planned
):
    _status(client, planned["batch_id"], "brewing")
    _status(client, planned["batch_id"], "planning")
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 30.0
    assert len(_named(snapshot["miscs"], "Yeast Nutrient")) == 1


def test_a_batch_that_was_fermenting_keeps_its_snapshot(
    client, db_session, planned
):
    _status(client, planned["batch_id"], "brewing")
    _status(client, planned["batch_id"], "fermenting")
    _status(client, planned["batch_id"], "planning")
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0
    assert _named(snapshot["miscs"], "Yeast Nutrient") == []


def test_a_batch_with_consumption_recorded_keeps_its_snapshot(
    client, db_session, planned
):
    _status(client, planned["batch_id"], "brewing")
    _status(client, planned["batch_id"], "planning")
    db_session.add(
        models.BatchIngredient(
            batch_id=planned["batch_id"], inventory_item_id=1,
            inventory_item_type="yeast", quantity_used=1.0, unit="pkg",
        )
    )
    db_session.commit()
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0


def test_the_first_brew_day_refreshes_even_with_consumption_recorded(
    client, db_session, planned
):
    """Consumed during planning, the lines consumed are the batch rows the
    refresh reads, so the first brew day still takes them."""
    db_session.add(
        models.BatchIngredient(
            batch_id=planned["batch_id"], inventory_item_id=1,
            inventory_item_type="yeast", quantity_used=1.0, unit="pkg",
        )
    )
    db_session.commit()
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 30.0


def test_an_imported_batch_s_snapshot_is_left_alone(client, db_session, planned):
    """A Brewfather batch's snapshot is Brewfather's own as-brewed recipe."""
    batch = db_session.get(models.Batches, planned["batch_id"])
    batch.brewfather_data = {"brewfather_id": "bf-1"}
    db_session.commit()
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0
    assert len(_named(snapshot["fermentables"], "Crystal 60")) == 1


def test_archiving_from_planning_does_not_refresh(client, db_session, planned):
    _plan_changes(client, db_session, planned["batch_id"])

    _status(client, planned["batch_id"], "archived")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0


def test_a_refused_transition_writes_nothing_to_the_snapshot(
    client, db_session, planned
):
    _plan_changes(client, db_session, planned["batch_id"])

    response = client.put(
        f"/batches/{planned['batch_id']}/status", json={"status": "fermenting"}
    )

    assert response.status_code == 400, response.text
    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["amount"] == 20.0


def test_the_service_refreshes_on_planning_to_brewing(db_session, client, planned):
    """The hook is ``batch_service.change_status`` itself, not the route."""
    _plan_changes(client, db_session, planned["batch_id"])
    batch = db_session.get(models.Batches, planned["batch_id"])

    batch_service.change_status(db_session, batch, "brewing", None)

    db_session.expire_all()
    amounts = [
        h.amount for h in db_session.query(models.RecipeHop).filter(
            models.RecipeHop.recipe_id == planned["snapshot_id"],
            models.RecipeHop.name == "Magnum",
        )
    ]
    assert amounts == [30.0]


# --------------------------------------------------------------------------
# 3. Metrics
# --------------------------------------------------------------------------


def test_no_change_leaves_the_stored_figures_alone(client, db_session, planned):
    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert (snapshot["ibu"], snapshot["est_color"], snapshot["abv"]) == (
        33.3, 7.7, 5.1,
    )


def test_changed_hops_recompute_the_ibu_and_nothing_else(
    client, db_session, planned
):
    hop = next(
        h for h in _batch_rows(db_session, models.InventoryHop, planned["batch_id"])
        if h.name == "Magnum"
    )
    hop.amount = 30.0
    db_session.commit()

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    snapshot_row = db_session.get(models.Recipes, planned["snapshot_id"])
    expected = calculate_recipe_metrics(
        snapshot_row, snapshot_row.batch_size, snapshot_row.boil_size
    )
    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["ibu"] == pytest.approx(expected.ibu)
    assert snapshot["ibu"] != 33.3
    assert snapshot["est_color"] == 7.7
    assert snapshot["abv"] == 5.1


def test_changed_malts_recompute_the_colour_and_nothing_else(
    client, db_session, planned
):
    crystal = next(
        f for f in _batch_rows(
            db_session, models.InventoryFermentable, planned["batch_id"]
        )
        if f.name == "Crystal 60"
    )
    crystal.amount = 0.6
    db_session.commit()

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    snapshot_row = db_session.get(models.Recipes, planned["snapshot_id"])
    expected = calculate_recipe_metrics(
        snapshot_row, snapshot_row.batch_size, snapshot_row.boil_size
    )
    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["est_color"] == pytest.approx(expected.srm)
    assert snapshot["est_color"] != 7.7
    assert snapshot["ibu"] == 33.3


def test_a_hop_note_is_not_a_reason_to_recompute_the_ibu(
    client, db_session, planned
):
    hop = next(
        h for h in _batch_rows(db_session, models.InventoryHop, planned["batch_id"])
        if h.name == "Magnum"
    )
    hop.notes = "from the open bag"
    db_session.commit()

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert _named(snapshot["hops"], "Magnum")[0]["notes"] == "from the open bag"
    assert snapshot["ibu"] == 33.3


# --------------------------------------------------------------------------
# 4. The public write routes stay refused, and the page can tell the phases
# --------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["planning", "brewing"])
def test_the_snapshot_s_write_routes_are_still_refused(
    client, db_session, planned, status
):
    if status == "brewing":
        _status(client, planned["batch_id"], "brewing")
    snapshot_id = planned["snapshot_id"]

    responses = [
        client.patch(f"/recipes/{snapshot_id}", json={"notes": "edited"}),
        client.post(f"/recipes/{snapshot_id}/ingredients/hops", json={"name": "Saaz"}),
    ]

    for response in responses:
        assert response.status_code == 409, response.text
        assert READ_ONLY in response.json()["detail"]


def test_the_snapshot_names_its_batch_s_status(client, db_session, planned):
    """The recipe page says "as planned" until brew day, "as brewed" after."""
    assert _snapshot(client, planned["snapshot_id"])["brewed_batch"]["status"] == (
        "planning"
    )
    _status(client, planned["batch_id"], "brewing")
    assert _snapshot(client, planned["snapshot_id"])["brewed_batch"]["status"] == (
        "brewing"
    )


def test_a_batch_created_after_planning_has_its_creation_snapshot(
    client, db_session
):
    """Created straight into brewing, the batch never had a planning phase:
    its ``Inventory*`` rows and its snapshot are the same copy of the recipe."""
    recipe = _recipe(db_session, name="Straight To Brewing")
    batch = _create_batch(client, recipe.id, status="brewing")

    _status(client, batch["id"], "fermenting")

    snapshot = _snapshot(client, batch["recipe_id"])
    assert sorted(h["amount"] for h in snapshot["hops"]) == [15.0, 20.0, 50.0]


# --------------------------------------------------------------------------
# 5. The column lists are ``create_batch``'s
# --------------------------------------------------------------------------


def test_every_listed_column_is_on_both_tables():
    from sqlalchemy import inspect as sa_inspect

    from modules.recipe_service import RECIPE_INGREDIENTS

    for attr, (batch_attr, columns, identity) in batch_service.SNAPSHOT_KINDS.items():
        recipe_cls = RECIPE_INGREDIENTS[attr][0]
        batch_cls = getattr(models.Batches, batch_attr).property.mapper.class_
        recipe_cols = {a.key for a in sa_inspect(recipe_cls).column_attrs}
        batch_cols = {a.key for a in sa_inspect(batch_cls).column_attrs}
        assert set(columns) <= recipe_cols & batch_cols, attr
        assert set(identity) <= set(columns), attr
        assert "inventory" not in columns, attr


def test_a_batch_fresh_from_create_batch_has_nothing_to_refresh(
    client, db_session, planned
):
    """A listed column ``create_batch`` did not copy would read as an edit."""
    batch = db_session.get(models.Batches, planned["batch_id"])

    assert batch_service.refresh_brewed_snapshot(db_session, batch) is False
    db_session.rollback()
