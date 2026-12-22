"""A cider batch through the API, from its recipe to the glass (docs/beverage-types.md).

What these hold down:

- the whole road: a cider recipe of juice, sugar, an additive and a yeast; a
  batch of it; planning, the must workflow's steps, fermenting from the
  moment the yeast went in, packaging with the measured gravities, then
  conditioning and complete -- with the same routes a beer takes;
- what the batch says about itself on the way: four as-brewed figures and no
  bitterness or colour, volumes and a packaging loss but no efficiency;
- a beer on the same routes says what it said before.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules.brewing_calculations import ABV_FACTOR

CIDER = {"name": "House Cider", "version": 1, "batch_size": 20.0, "beverage_type": "cider"}
BEER = {
    "name": "House Pale", "version": 1, "type": "All Grain", "batch_size": 20.0,
    "efficiency": 75.0, "boil_time": 60,
}
BATCH = {
    "batch_name": "Cider #1",
    "batch_number": 1,
    "batch_size": 20.0,
    "brewer": "Tester",
    "brew_date": "2026-12-21T10:00:00Z",
}

JUICE = {
    "name": "Apple juice", "type": "Juice", "amount": 20, "amount_is_weight": False,
    "potential": 1.050, "pasteurised": False, "has_preservatives": False,
}
SUGAR = {"name": "Table sugar", "type": "Sugar", "amount": 1, "yield_": 100}
CAMPDEN = {"name": "Campden tablets", "type": "Other", "use": "Primary", "amount": 4}
YEAST = {"name": "Cider yeast", "attenuation": 75}
MALT = {"name": "Pale malt", "type": "Grain", "amount": 5, "potential": 1.037, "color": 3.0}

JUICE_KEYS = ["og", "fg", "abv", "attenuation"]
BEER_KEYS = JUICE_KEYS + ["ibu", "colour", "bu_gu"]

PACKAGE = {
    "packaging_date": "2027-01-10",
    "package_type": "keg",
    "packaged_volume_l": 19.0,
    "carbonation_method": "forced",
    "target_co2_volumes": 2.6,
    "carb_pressure_psi": 12.0,
    "carb_temp_c": 4.0,
}


def ok(response, *codes):
    assert response.status_code in (codes or (200, 201)), response.text
    return response.json()


def make_recipe(client, body, **ingredients):
    recipe = ok(client.post("/recipes", json=body))
    for segment, rows in ingredients.items():
        for row in rows:
            ok(client.post(f"/recipes/{recipe['id']}/ingredients/{segment}", json=row))
    return ok(client.get(f"/recipes/{recipe['id']}"))


def cider_recipe(client):
    return make_recipe(
        client, CIDER, fermentables=[JUICE, SUGAR], miscs=[CAMPDEN], yeasts=[YEAST]
    )


def make_batch(client, recipe, **fields):
    return ok(client.post("/batches", json={**BATCH, "recipe_id": recipe["id"], **fields}))


def set_status(client, batch_id, status):
    return ok(client.put(f"/batches/{batch_id}/status", json={"status": status}))


def figures(batch):
    return {row["key"]: row for row in batch["as_brewed"]["figures"]}


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# --- the whole road ----------------------------------------------------------


def test_a_cider_from_its_recipe_to_complete(client, db_session):
    recipe = cider_recipe(client)
    assert recipe["beverage_type"] == "cider"
    planned_og = recipe["est_og"]
    assert 1.06 < planned_og < 1.07
    assert recipe["est_fg"] == 1.0

    # -- a batch of it, in planning --------------------------------------
    batch = make_batch(client, recipe)
    assert batch["beverage_type"] == "cider"
    assert batch["status"] == "planning"
    assert [row["name"] for row in batch["inventory_fermentables"]] == [
        "Apple juice", "Table sugar",
    ]
    juice = batch["inventory_fermentables"][0]
    assert juice["amount_is_weight"] is False and juice["pasteurised"] is False
    assert [row["name"] for row in batch["inventory_miscs"]] == ["Campden tablets"]
    assert [row["name"] for row in batch["inventory_yeasts"]] == ["Cider yeast"]
    rows = figures(batch)
    assert list(rows) == JUICE_KEYS
    assert rows["og"]["planned"] == round(planned_og, 3)
    assert rows["og"]["status"] == "not_recorded"
    assert batch["planned_og_basis"] == {
        "og": planned_og, "efficiency_pct": None, "kettle_sugar_share": None,
    }

    # -- the day the must is made ----------------------------------------
    batch_id = batch["id"]
    assert set_status(client, batch_id, "brewing")["status"] == "brewing"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    prepared = now - timedelta(hours=30)
    treated = now - timedelta(hours=29)
    pitched = now - timedelta(hours=4)
    steps = f"/batches/{batch_id}/steps"
    ok(client.post(steps, json={
        "step_key": "prepare_must", "done_at": prepared.isoformat(),
        "volume_before_l": 20.0, "gravity_before": 1.050, "gravity_after": 1.066,
    }), 201)
    treat = ok(client.post(steps, json={
        "step_key": "treat_must", "done_at": treated.isoformat(),
        "notes": "4 Campden tablets, crushed",
    }), 201)
    assert when(treat["wait_until"]) == treated + timedelta(hours=24)
    ok(client.post(steps, json={"step_key": "pitch", "done_at": pitched.isoformat()}), 201)
    ok(client.post(steps, json={"step_key": "cleaning"}), 201)
    assert [step["step_key"] for step in ok(client.get(steps))] == [
        "prepare_must", "treat_must", "pitch", "cleaning",
    ]
    (task,) = [
        task for task in ok(client.get(f"/batches/{batch_id}/tasks"))
        if task["id"] == treat["task_id"]
    ]
    assert task["title"] == "Campden wait over: pitch the yeast"
    ok(client.put(
        f"/batches/{batch_id}", json={"measured_og": 1.066, "fermenter_volume_l": 20.5}
    ))

    # -- fermenting, from when the yeast went in --------------------------
    fermenting = set_status(client, batch_id, "fermenting")
    assert fermenting["status"] == "fermenting"
    assert when(fermenting["fermentation_started_at"]) == pitched
    rows = figures(fermenting)
    assert list(rows) == JUICE_KEYS
    assert fermenting["as_brewed"]["basis"] is None
    assert rows["og"] == {**rows["og"], "value": 1.066, "status": "measured"}
    assert rows["fg"]["value"] == 1.0
    assert rows["fg"]["status"] == "expected"
    assert rows["fg"]["note"] == "Assuming it ferments dry."
    assert rows["abv"]["value"] == round(0.066 * ABV_FACTOR, 1)
    assert rows["abv"]["status"] == "expected"
    keys = [note["system_key"] for note in ok(client.get(f"/batches/{batch_id}/annotations"))]
    assert "pitch" in keys
    assert {"step:prepare_must", "step:treat_must", "step:cleaning"} <= set(keys)
    assert "step:pitch" not in keys
    ok(client.post(
        f"/batches/{batch_id}/fermentation/readings",
        json={"gravity": 1.004, "temperature": 18.0, "timestamp": now.isoformat()},
    ))

    # -- kegged ----------------------------------------------------------
    packaged = ok(client.post(
        f"/batches/{batch_id}/package",
        json={**PACKAGE, "measured_og": 1.066, "measured_fg": 0.998},
    ))
    kegged = packaged["batch"]
    assert kegged["status"] == "conditioning"
    assert kegged["measured_fg"] == 0.998
    assert kegged["measured_abv"] == pytest.approx(0.068 * ABV_FACTOR)
    assert kegged["conditioning_start_date"] == "2027-01-10"
    assert not any("ABV" in warning for warning in packaged["warnings"])
    rows = figures(kegged)
    assert rows["fg"] == {**rows["fg"], "value": 0.998, "status": "measured", "note": None}
    assert rows["abv"]["value"] == round(0.068 * ABV_FACTOR, 1)
    assert rows["abv"]["status"] == "measured"
    assert rows["attenuation"]["value"] == 103
    losses = kegged["brew_losses"]
    assert losses["mash_efficiency"] is None
    assert losses["brewhouse_efficiency"] is None
    assert losses["planned_efficiency_pct"] is None
    ferment = next(step for step in losses["steps"] if step["key"] == "ferment")
    assert ferment["status"] == "recorded"
    assert ferment["loss_l"] == 1.5
    assert losses["where_it_went"]["end"]["litres"] == 19.0

    # -- and drunk -------------------------------------------------------
    complete = set_status(client, batch_id, "complete")
    assert complete["status"] == "complete"
    assert complete["beverage_type"] == "cider"
    listed = {row["id"]: row for row in ok(client.get("/batches"))}
    assert listed[batch_id]["as_brewed"] == complete["as_brewed"]
    assert listed[batch_id]["brew_losses"] == complete["brew_losses"]
    # The lists that read every batch's losses still answer with a cider in them.
    ok(client.get("/dashboard/summary"))
    # Newest first.
    assert [
        entry["to_status"]
        for entry in ok(client.get(f"/batches/{batch_id}/workflow"))
    ][:4] == ["complete", "conditioning", "fermenting", "brewing"]
    assert db_session.query(models.BatchStep).count() == 4


def test_a_cider_can_be_stabilised_while_it_ferments(client):
    """The fermenting-phase steps are recordable; what they do to the figures
    is a later release's."""
    batch = make_batch(client, cider_recipe(client))
    set_status(client, batch["id"], "brewing")
    set_status(client, batch["id"], "fermenting")

    step = ok(client.post(
        f"/batches/{batch['id']}/steps",
        json={"step_key": "stabilise", "gravity_before": 0.999},
    ), 201)

    assert step["wait_hours"] == 24
    tasks = ok(client.get(f"/batches/{batch['id']}/tasks"))
    assert "Stabiliser wait over: back-sweeten or package" in [t["title"] for t in tasks]


# --- a cider with an equipment profile ---------------------------------------


def test_a_cider_on_a_pot_does_not_move_the_pot_s_measured_efficiency(client, db_session):
    profile = ok(client.post("/equipment-profiles", json={"name": "Fermenter 30 L"}))
    batch = make_batch(client, cider_recipe(client))
    db_batch = db_session.get(models.Batches, batch["id"])
    db_batch.equipment_id = profile["id"]
    db_batch.measured_og = 1.066
    db_batch.post_boil_volume_l = 21.0
    db_batch.fermenter_volume_l = 20.5
    db_batch.packaged_volume_l = 19.0
    db_session.commit()

    profiles = {row["id"]: row for row in ok(client.get("/equipment-profiles"))}

    measured = profiles[profile["id"]]["measured_from_brews"]
    assert measured["brewhouse_efficiency_pct"] == {"mean": None, "brews": 0}
    assert measured["mash_efficiency_pct"] == {"mean": None, "brews": 0}
    assert measured["fermenter_loss_l"] == {"mean": 1.5, "brews": 1}


# --- the stock check of the new-batch form ------------------------------------


def test_the_stock_check_leaves_juice_out_and_keeps_what_is_weighed(client):
    recipe = cider_recipe(client)

    rows = ok(client.get(f"/batches/check-inventory-availability/{recipe['id']}"))

    by_name = {row["name"]: row for row in rows}
    # Juice is litres and is not kept in stock: nothing to be out of.
    assert "Apple juice" not in by_name
    assert by_name["Table sugar"]["inventory_item_type"] == "fermentable"
    assert by_name["Table sugar"]["required_quantity"] == 1
    assert by_name["Table sugar"]["unit"] == "kg"
    assert set(by_name) == {"Table sugar", "Campden tablets", "Cider yeast"}


def test_the_stock_check_of_a_beer_recipe_lists_its_malt_as_before(client):
    recipe = make_recipe(client, BEER, fermentables=[MALT])

    rows = ok(client.get(f"/batches/check-inventory-availability/{recipe['id']}"))

    assert [(row["name"], row["required_quantity"], row["unit"]) for row in rows] == [
        ("Pale malt", 5, "kg"),
    ]


# --- a beer, on the same routes ----------------------------------------------


def test_a_beer_batch_says_what_it_said_before(client, db_session):
    recipe = make_recipe(client, BEER, fermentables=[MALT])
    batch = make_batch(client, recipe, batch_name="Pale #1")
    snapshot = db_session.get(models.Recipes, batch["recipe_id"])
    snapshot.og, snapshot.fg, snapshot.ibu = 1.050, 1.010, 40.0
    db_session.commit()

    body = ok(client.put(
        f"/batches/{batch['id']}",
        json={"measured_og": 1.052, "post_boil_volume_l": 21.0, "fermenter_volume_l": 20.0},
    ))

    assert body["beverage_type"] == "beer"
    assert [row["key"] for row in body["as_brewed"]["figures"]] == BEER_KEYS
    assert body["as_brewed"]["basis"] == "fermenter"
    rows = figures(body)
    assert rows["fg"]["note"] == "At the recipe's attenuation."
    assert rows["fg"]["value"] == round(1 + 0.052 * 0.2, 3)
    assert rows["ibu"]["value"] is not None
    assert rows["colour"]["value"] is not None
    losses = body["brew_losses"]
    assert losses["planned_efficiency_pct"] == 75.0
    assert losses["mash_efficiency"]["status"] == "recorded"
    assert losses["brewhouse_efficiency"]["status"] == "recorded"
    assert losses["brewhouse_efficiency"]["basis"] == "og_fermenter"
    assert body["planned_og_basis"] == {
        "og": 1.050, "efficiency_pct": 75.0, "kettle_sugar_share": 0.0,
    }
