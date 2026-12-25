"""Brew-day volumes on the batch, and the losses derived from them (#457).

What the API has to do with the four new columns:

- ``PUT /batches/{id}`` takes each of them, alone or together, and an explicit
  null clears one (that is how "not recorded" is stored);
- 0, negative, non-finite and absurd volumes are a 422 and leave the stored
  value alone;
- every batch response carries ``brew_losses``, derived on read: a new batch
  has four "not recorded" losses, never zeros, and a pair that gained volume
  is "inconsistent", never a negative loss;
- the measured efficiency uses the measured OG and the batch's own grain bill;
- the equipment endpoints report what brews on that gear measured.

The arithmetic itself is pinned in ``tests/test_modules/test_brew_losses.py``.
"""

from datetime import datetime

import pytest

import Database.Models as models


def create_batch(client, db_session, name="Volumes Recipe", equipment_id=None,
                 brew_date=datetime(2026, 9, 1, 12, 0, 0)):
    recipe_payload = {
        "name": name,
        "version": 1,
        "type": "All Grain",
        "brewer": "Tester",
        "batch_size": 23.0,
        "boil_size": 29.5,
        "boil_time": 90,
        "efficiency": 75.0,
        "hops": [{"name": "Cascade"}],
        "fermentables": [
            {"name": "Pale Malt", "type": "Grain", "amount": 5.0,
             "potential": 1.0368, "yield_": 80.0},
        ],
        "yeasts": [{"name": "Ale Yeast"}],
        "miscs": [],
    }
    response = client.post("/recipes", json=recipe_payload)
    assert response.status_code == 201, response.text
    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()

    body = {
        "recipe_id": recipe.id,
        "batch_name": name,
        "batch_number": 1,
        "batch_size": 23.0,
        "brewer": "Test Brewer",
        "brew_date": brew_date.isoformat(),
    }
    response = client.post("/batches", json=body)
    assert response.status_code == 201, response.text
    batch = response.json()
    if equipment_id is not None:
        response = client.put(f"/batches/{batch['id']}", json={"equipment_id": equipment_id})
        assert response.status_code == 200, response.text
    return batch


VOLUMES = {
    "water_in_volume_l": 36.0,
    "pre_boil_volume_l": 29.5,
    "post_boil_volume_l": 25.5,
    "fermenter_volume_l": 23.0,
}


def losses_by_key(batch):
    return {step["key"]: step for step in batch["brew_losses"]["steps"]}


def test_a_new_batch_has_no_volumes_and_four_unrecorded_losses(client, db_session):
    batch = create_batch(client, db_session)

    for column in VOLUMES:
        assert batch[column] is None
    losses = batch["brew_losses"]
    assert [s["status"] for s in losses["steps"]] == ["not_recorded"] * 4
    assert all(s["loss_l"] is None for s in losses["steps"])
    assert losses["mash_efficiency"]["status"] == "not_recorded"
    assert losses["planned_efficiency_pct"] == 75.0
    assert losses["boil_minutes"] == 90


def test_the_four_volumes_are_saved_and_the_losses_derived(client, db_session):
    batch = create_batch(client, db_session)

    response = client.put(f"/batches/{batch['id']}", json=VOLUMES)
    assert response.status_code == 200, response.text
    saved = response.json()
    for column, value in VOLUMES.items():
        assert saved[column] == value

    steps = losses_by_key(client.get(f"/batches/{batch['id']}").json())
    assert steps["mash"]["loss_l"] == 6.5
    # 6.5 L over the batch's own 5 kg of grain: what the planner calls
    # grain absorption (#457).
    assert steps["mash"]["rate_l_per_kg"] == pytest.approx(1.3)
    assert steps["boil"]["loss_l"] == 4.0
    # 4 L over a 90-minute boil.
    assert steps["boil"]["rate_l_per_h"] == pytest.approx(2.67)
    assert steps["kettle"]["loss_l"] == 2.5
    # No packaged volume yet: the last loss is a gap, not 23 L.
    assert steps["ferment"]["status"] == "not_recorded"
    assert steps["ferment"]["missing"] == ["packaged_volume_l"]


def test_one_volume_at_a_time_leaves_the_others_alone(client, db_session):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"pre_boil_volume_l": 29.5})

    response = client.put(f"/batches/{batch['id']}", json={"post_boil_volume_l": 25.0})

    assert response.status_code == 200
    assert response.json()["pre_boil_volume_l"] == 29.5
    assert response.json()["post_boil_volume_l"] == 25.0


def test_null_clears_a_volume(client, db_session):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json=VOLUMES)

    response = client.put(f"/batches/{batch['id']}", json={"post_boil_volume_l": None})

    assert response.status_code == 200
    saved = response.json()
    assert saved["post_boil_volume_l"] is None
    assert losses_by_key(saved)["boil"]["status"] == "not_recorded"


@pytest.mark.parametrize("value", [0, -1.5, 2000.5, "nan", "inf", True, "lots"])
def test_an_impossible_volume_is_refused_and_nothing_changes(client, db_session, value):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"fermenter_volume_l": 23.0})

    response = client.put(f"/batches/{batch['id']}", json={"fermenter_volume_l": value})

    assert response.status_code == 422, response.text
    assert client.get(f"/batches/{batch['id']}").json()["fermenter_volume_l"] == 23.0


def test_packaged_volume_is_not_editable_here(client, db_session):
    """It belongs to the packaging run; ``extra="forbid"`` refuses it by name."""
    batch = create_batch(client, db_session)

    response = client.put(f"/batches/{batch['id']}", json={"packaged_volume_l": 20.0})

    assert response.status_code == 422
    assert "packaged_volume_l" in response.text


def test_a_gain_is_flagged_inconsistent_not_shown_as_a_negative_loss(client, db_session):
    batch = create_batch(client, db_session)

    response = client.put(
        f"/batches/{batch['id']}",
        json={"post_boil_volume_l": 24.0, "fermenter_volume_l": 26.0},
    )

    kettle = losses_by_key(response.json())["kettle"]
    assert kettle["status"] == "inconsistent"
    assert kettle["loss_l"] is None
    assert kettle["gain_l"] == 2.0


def test_measured_efficiency_uses_the_og_and_the_batch_grain_bill(client, db_session):
    batch = create_batch(client, db_session)
    db_batch = db_session.get(models.Batches, batch["id"])
    db_batch.measured_og = 1.050
    db_session.commit()

    response = client.put(f"/batches/{batch['id']}", json=VOLUMES)

    losses = response.json()["brew_losses"]
    grain_points = 5.0 * 36.8 * 8.3454
    assert losses["brewhouse_efficiency"]["status"] == "recorded"
    assert losses["brewhouse_efficiency"]["pct"] == pytest.approx(
        50 * 23.0 / grain_points * 100, abs=0.05
    )
    assert losses["mash_efficiency"]["pct"] == pytest.approx(
        50 * 25.5 / grain_points * 100, abs=0.05
    )


def test_a_batch_carries_its_planned_og_basis_and_changes_no_recipe_figure(client, db_session):
    """What the planner re-works the recipe's OG from (#457): read, never written."""
    batch = create_batch(client, db_session)
    db_batch = db_session.get(models.Batches, batch["id"])
    db_batch.recipe.og = 1.050
    db_batch.measured_og = 1.050
    db_session.commit()

    response = client.put(f"/batches/{batch['id']}", json=VOLUMES)
    body = response.json()

    # 5 kg of pale malt and no kettle sugar: every point moves with the efficiency.
    assert body["planned_og_basis"] == {
        "og": 1.050, "efficiency_pct": 75.0, "kettle_sugar_share": 0.0,
    }
    listed = {b["id"]: b for b in client.get("/batches").json()}
    assert listed[batch["id"]]["planned_og_basis"] == body["planned_og_basis"]
    # A measured efficiency is shown, not stored: the recipe copy keeps its own.
    db_session.expire_all()
    recipe = db_session.get(models.Batches, batch["id"]).recipe
    assert recipe.efficiency == 75.0
    assert recipe.og == 1.050
    assert recipe.actual_efficiency is None


def test_the_batch_list_carries_the_losses_too(client, db_session):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json=VOLUMES)

    listed = {b["id"]: b for b in client.get("/batches").json()}

    assert losses_by_key(listed[batch["id"]])["boil"]["loss_l"] == 4.0


# --------------------------------------------------------------------------
# the equipment profile: measured over N brews
# --------------------------------------------------------------------------


def make_equipment(client, name="Kettle 30"):
    response = client.post("/equipment-profiles", json={"name": name, "max_volume": 30})
    assert response.status_code == 201, response.text
    return response.json()


def test_a_profile_with_no_measured_brews_says_so(client, db_session):
    equipment = make_equipment(client)

    measured = equipment["measured_from_brews"]
    for figure in measured.values():
        assert figure == {"mean": None, "brews": 0}


def test_a_profile_averages_the_brews_on_it(client, db_session):
    equipment = make_equipment(client)
    other = make_equipment(client, "Kettle 70")
    first = create_batch(client, db_session, "Brew One", equipment["id"],
                         brew_date=datetime(2026, 9, 1))
    second = create_batch(client, db_session, "Brew Two", equipment["id"],
                          brew_date=datetime(2026, 10, 1))
    elsewhere = create_batch(client, db_session, "Elsewhere", other["id"])
    # 4 L and 6 L over 90 minutes; the other pot's 10 L must not count.
    client.put(f"/batches/{first['id']}", json={"pre_boil_volume_l": 30, "post_boil_volume_l": 26})
    client.put(f"/batches/{second['id']}", json={
        "water_in_volume_l": 35, "pre_boil_volume_l": 30, "post_boil_volume_l": 24,
        "fermenter_volume_l": 22,
    })
    client.put(f"/batches/{elsewhere['id']}", json={"pre_boil_volume_l": 60, "post_boil_volume_l": 50})

    measured = client.get(f"/equipment-profiles/{equipment['id']}").json()["measured_from_brews"]

    assert measured["evaporation_l_per_h"] == {"mean": pytest.approx(3.33), "brews": 2}
    assert measured["trub_chiller_loss_l"] == {"mean": 2.0, "brews": 1}
    assert measured["fermenter_loss_l"] == {"mean": None, "brews": 0}
    # 5 L lost in the mash over 5 kg of grain, on the one brew that recorded it.
    assert measured["grain_absorption_l_per_kg"] == {"mean": 1.0, "brews": 1}

    listed = {p["id"]: p for p in client.get("/equipment-profiles").json()}
    assert listed[equipment["id"]]["measured_from_brews"] == measured
    assert listed[other["id"]]["measured_from_brews"]["evaporation_l_per_h"]["brews"] == 1


def test_saving_a_profile_does_not_store_the_measured_figures(client, db_session):
    """The averages are not a setting.

    Sending back the object it read is a 422 naming them since #430 (the page
    now picks the settings out of it, ``pickWriteFields``); the settings alone
    save, and there is still nowhere to store the averages.
    """
    equipment = make_equipment(client)

    # ``owner_id`` / ``owner`` are response-only too since #447.
    response_only = {"id", "measured_from_brews", "owner_id", "owner"}
    echoed = client.put(f"/equipment-profiles/{equipment['id']}", json=equipment)
    assert echoed.status_code == 422
    assert {e["loc"][-1] for e in echoed.json()["detail"]} == response_only

    settings = {k: v for k, v in equipment.items() if k not in response_only}
    response = client.put(f"/equipment-profiles/{equipment['id']}", json=settings)

    assert response.status_code == 200, response.text
    assert not hasattr(models.EquipmentProfiles, "measured_from_brews")


def test_a_recipe_with_only_estimates_still_gives_its_batch_a_plan(client, db_session):
    """Every recipe written in the app: nobody typed an OG, so ``og`` is empty."""
    batch = create_batch(client, db_session)
    recipe = db_session.get(models.Batches, batch["id"]).recipe
    recipe.og = recipe.fg = recipe.abv = None
    recipe.est_og, recipe.est_fg, recipe.est_abv = 1.060, 1.012, 6.3
    db_session.commit()

    body = client.get(f"/batches/{batch['id']}").json()
    assert body["planned_og_basis"]["og"] == 1.060
    planned = body["recipe"]
    assert (planned["og"], planned["est_og"], planned["est_fg"], planned["est_abv"]) == (
        None, 1.060, 1.012, 6.3,
    )
    client.post(f"/batches/{batch['id']}/fermentation/readings", json={
        "timestamp": "2026-12-10T10:00:00Z", "gravity": 1.030, "temperature": 20,
    })
    chart = client.get(f"/batches/{batch['id']}/fermentation/chart-data").json()
    assert chart["abv"][0] > 3

    planned = {row["key"]: row["planned"] for row in body["as_brewed"]["figures"]}
    assert (planned["og"], planned["fg"]) == (1.060, 1.012)
