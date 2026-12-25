"""A cider after fermentation, through the API: stabilised, back-sweetened, kegged.

What these hold down (``modules/must.py``, docs/beverage-types.md):

- the batch says what was done to it (``finishing``): stabilised and until
  when to wait, what it was sweetened with, the fermented and the final ABV,
  and whether it can ferment again;
- what goes in at back-sweetening is a fermentable row of the batch with the
  stage "Back-sweeten", made, changed and removed with the inventory routes,
  and it is never read as the starting must: not by the brewed-recipe
  snapshot and not by scaling;
- the as-brewed figures, the packaging record's ABV, the chart's ABV line and
  the dashboard's vessel all count the alcohol to the gravity before the
  sweetener, and the dashboard does not call the gravity rise a suspicious
  reading;
- the dashboard's figures are split by drink once there is more than one, and
  Home Assistant is told what a batch makes;
- a beer, and a cider nothing was done to, say what they said before.
"""

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import event

import config
import Database.Models as models
from modules import must
from modules.brewing_calculations import ABV_FACTOR, calculate_abv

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
YEAST = {"name": "Cider yeast", "attenuation": 75}
MALT = {"name": "Pale malt", "type": "Grain", "amount": 5, "potential": 1.037, "color": 3.0}
PACKAGE = {
    "packaging_date": "2027-01-10",
    "package_type": "keg",
    "packaged_volume_l": 19.5,
    "carbonation_method": "forced",
    "target_co2_volumes": 2.6,
    "carb_pressure_psi": 12.0,
    "carb_temp_c": 4.0,
}

# What goes in at back-sweetening: a litre of the same juice, and a sweetener
# the yeast leaves alone.
SWEET_JUICE = {
    "name": "Apple juice", "type": "Juice", "amount": 1.0, "amount_is_weight": False,
    "potential": 1.050, "stage": "Back-sweeten",
}
XYLITOL = {
    "name": "Xylitol", "type": "Sugar", "amount": 0.2, "yield_": 100,
    "not_fermentable": True, "stage": "Back-sweeten",
}

JUICE_KEYS = ["og", "fg", "abv", "attenuation"]
SWEETENED_KEYS = ["og", "fg", "abv_fermented", "abv", "attenuation"]
FERMENTED = 0.050 * ABV_FACTOR  # 6.5625 %: 1.050 down to 1.000
FINAL = FERMENTED * 19 / 20  # 6.234 %: a litre of juice into 19


def ok(response, *codes):
    assert response.status_code in (codes or (200, 201)), response.text
    return response.json() if response.content else None


def make_recipe(client, body, **ingredients):
    recipe = ok(client.post("/recipes", json=body))
    for segment, rows in ingredients.items():
        for row in rows:
            ok(client.post(f"/recipes/{recipe['id']}/ingredients/{segment}", json=row))
    return ok(client.get(f"/recipes/{recipe['id']}"))


def make_batch(client, recipe, **fields):
    return ok(client.post("/batches", json={**BATCH, "recipe_id": recipe["id"], **fields}))


def set_status(client, batch_id, status):
    return ok(client.put(f"/batches/{batch_id}/status", json={"status": status}))


def get(client, batch_id):
    return ok(client.get(f"/batches/{batch_id}"))


def figures(batch):
    return {row["key"]: row for row in batch["as_brewed"]["figures"]}


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def fermenting_cider(client, recipe_name=CIDER["name"], **fields):
    """A cider of 20 L of juice at 1.050, measured, with the yeast in."""
    recipe = make_recipe(
        client, {**CIDER, "name": recipe_name}, fermentables=[JUICE], yeasts=[YEAST]
    )
    batch = make_batch(client, recipe, **fields)
    set_status(client, batch["id"], "brewing")
    ok(client.put(f"/batches/{batch['id']}", json={"measured_og": 1.050}))
    return set_status(client, batch["id"], "fermenting")


def fermenting_beer(client, **fields):
    recipe = make_recipe(client, BEER, fermentables=[MALT])
    batch = make_batch(client, recipe, batch_name="Pale #1", **fields)
    set_status(client, batch["id"], "brewing")
    ok(client.put(f"/batches/{batch['id']}", json={"measured_og": 1.050}))
    return set_status(client, batch["id"], "fermenting")


def record(client, batch_id, step_key, **body):
    return ok(client.post(f"/batches/{batch_id}/steps", json={"step_key": step_key, **body}))


def stabilise(client, batch_id):
    """Recorded 26 hours ago: its wait of a day is over before :func:`back_sweeten`."""
    return record(client, batch_id, "stabilise", done_at=(now() - timedelta(hours=26)).isoformat())


def sweeten(client, batch_id, row=SWEET_JUICE):
    return ok(client.post("/inventory/fermentables", json={**row, "batch_id": batch_id}), 201)


def back_sweeten(client, batch_id, done_at=None, **body):
    """The step record, with the gravities and the volume of the examples."""
    values = {
        "done_at": (done_at or now() - timedelta(hours=2)).isoformat(),
        "volume_before_l": 19.0, "gravity_before": 1.000, "gravity_after": 1.004,
    }
    values.update(body)
    return record(client, batch_id, "back_sweeten", **values)


def package(client, batch_id, **body):
    values = {**PACKAGE, "measured_og": 1.050, "measured_fg": 1.004}
    values.update(body)
    return ok(client.post(
        f"/batches/{batch_id}/package",
        json={key: value for key, value in values.items() if value is not None},
    ))


# --- the whole road ----------------------------------------------------------


def test_a_cider_is_stabilised_back_sweetened_and_kegged(client):
    batch = fermenting_cider(client)
    batch_id = batch["id"]
    assert batch["finishing"] == {
        "stabilised": False, "sorbate": None,
        "stabilised_at": None, "stabilise_wait_until": None,
        "back_sweetened": False, "back_sweetened_at": None,
        "gravity_before": None, "gravity_after": None,
        "volume_before_l": 20.0, "volume_added_l": 0.0, "sweeteners": [],
        "fermented_abv": None, "final_abv": None,
        "refermentation_risk": False, "warning": None, "priming_warning": None,
    }

    # -- stabilised, and a day to wait ------------------------------------
    stabilised = now() - timedelta(hours=26)
    record(client, batch_id, "stabilise", done_at=stabilised.isoformat(), gravity_before=1.000)
    finishing = get(client, batch_id)["finishing"]
    assert finishing["stabilised"] is True
    assert when(finishing["stabilised_at"]) == stabilised
    assert when(finishing["stabilise_wait_until"]) == stabilised + timedelta(hours=24)
    assert finishing["back_sweetened"] is False

    # -- back-sweetened: what went in, then the record of it ---------------
    juice = sweeten(client, batch_id)
    xylitol = sweeten(client, batch_id, XYLITOL)
    assert juice["batch_id"] == batch_id and juice["stage"] == "Back-sweeten"
    sweetened = now() - timedelta(hours=2)
    back_sweeten(client, batch_id, sweetened)

    body = get(client, batch_id)
    finishing = body["finishing"]
    assert finishing == {
        "stabilised": True,
        "sorbate": None,
        "stabilised_at": finishing["stabilised_at"],
        "stabilise_wait_until": finishing["stabilise_wait_until"],
        "back_sweetened": True,
        "back_sweetened_at": finishing["back_sweetened_at"],
        "gravity_before": 1.0,
        "gravity_after": 1.004,
        "volume_before_l": 19.0,
        "volume_added_l": 1.0,
        "sweeteners": [
            {"id": juice["id"], "name": "Apple juice", "amount": 1.0, "unit": "L",
             "fermentable": True},
            {"id": xylitol["id"], "name": "Xylitol", "amount": 0.2, "unit": "kg",
             "fermentable": False},
        ],
        "fermented_abv": 6.56,
        "final_abv": 6.23,
        "refermentation_risk": False,
        "warning": None,
        "priming_warning": must.PRIMING_STABILISED_WARNING,
    }
    assert when(finishing["back_sweetened_at"]) == sweetened
    rows = figures(body)
    assert list(rows) == SWEETENED_KEYS
    assert (rows["abv_fermented"]["label"], rows["abv_fermented"]["value"]) == ("Fermented ABV", 6.6)
    assert (rows["abv"]["label"], rows["abv"]["value"]) == ("Final ABV", 6.2)
    assert rows["attenuation"]["value"] == 100
    assert rows["fg"]["value"] == 1.004
    # The marker of the trend: the step's note on the timeline.
    keys = [note["system_key"] for note in ok(client.get(f"/batches/{batch_id}/annotations"))]
    assert "step:back_sweeten" in keys and "step:stabilise" in keys

    # -- kegged: the ABV stored is the final one ---------------------------
    packaged = package(client, batch_id)
    kegged = packaged["batch"]
    assert kegged["status"] == "conditioning"
    assert kegged["measured_fg"] == 1.004
    assert kegged["measured_abv"] == pytest.approx(FINAL)
    # Not what the sweetened FG would give.
    assert calculate_abv(1.050, 1.004) == pytest.approx(6.0375)
    assert packaged["warnings"] == []
    assert kegged["finishing"] == finishing
    assert figures(kegged)["abv"]["value"] == 6.2
    listed = {row["id"]: row for row in ok(client.get("/batches"))}
    assert listed[batch_id]["finishing"] == finishing
    assert listed[batch_id]["as_brewed"] == kegged["as_brewed"]


# --- can it ferment again ------------------------------------------------------


def test_a_fermentable_sweetener_without_stabilising_is_a_risk(client):
    batch_id = fermenting_cider(client)["id"]
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)

    finishing = get(client, batch_id)["finishing"]
    packaged = package(client, batch_id)

    assert finishing["stabilised"] is False
    assert finishing["refermentation_risk"] is True
    assert finishing["warning"] == must.REFERMENTATION_WARNING
    assert packaged["warnings"] == [must.REFERMENTATION_WARNING]
    assert packaged["batch"]["measured_abv"] == pytest.approx(FINAL)

    # Stabilised after all (from Conditioning), with the sweetener already in:
    # the yeast may be at work, and sorbate does not stop it then.
    record(client, batch_id, "stabilise")
    after = get(client, batch_id)["finishing"]
    assert after["stabilised"] is True and after["refermentation_risk"] is True
    assert after["warning"] == must.REFERMENTATION_SWEETENED_EARLY_WARNING
    assert package(client, batch_id)["warnings"] == [must.REFERMENTATION_SWEETENED_EARLY_WARNING]


def test_sweetened_while_the_wait_was_running_is_said_at_packaging(client):
    batch_id = fermenting_cider(client)["id"]
    record(client, batch_id, "stabilise", done_at=(now() - timedelta(hours=10)).isoformat())
    sweeten(client, batch_id)
    # A sweetener that is only planned yet says nothing.
    assert get(client, batch_id)["finishing"]["warning"] is None
    back_sweeten(client, batch_id)

    assert get(client, batch_id)["finishing"]["warning"] == must.REFERMENTATION_SWEETENED_EARLY_WARNING
    assert package(client, batch_id)["warnings"] == [must.REFERMENTATION_SWEETENED_EARLY_WARNING]


SORBATE = {
    "name": "Potassium sorbate (E202)", "type": "Stabiliser", "use": "Stabilise",
    "amount": 3.8, "amount_is_weight": True,
}
CAMPDEN = {
    "name": "Campden (potassium metabisulphite, E224)", "type": "Stabiliser",
    "use": "Stabilise", "amount": 1.9, "amount_is_weight": True,
}


def add_additive(client, batch_id, row):
    return ok(client.post("/inventory/miscs", json={**row, "batch_id": batch_id}), 201)


def test_stabilised_with_campden_alone_the_warning_stays(client):
    """Sulphite does not stop the yeast: the step alone is not enough."""
    batch_id = fermenting_cider(client)["id"]
    add_additive(client, batch_id, CAMPDEN)
    stabilise(client, batch_id)
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)

    finishing = get(client, batch_id)["finishing"]
    assert finishing["stabilised"] is True
    assert finishing["sorbate"] is False
    assert finishing["refermentation_risk"] is True
    assert finishing["warning"] == must.REFERMENTATION_WITHOUT_SORBATE_WARNING
    assert "Campden alone does not stop the yeast" in finishing["warning"]
    # The same sentence in the save's warnings and on the batch list.
    assert package(client, batch_id)["warnings"] == [finishing["warning"]]
    listed = {row["id"]: row for row in ok(client.get("/batches"))}
    assert listed[batch_id]["finishing"]["warning"] == finishing["warning"]

    # Sorbate added to the batch: stabilised, and the warning is gone.
    add_additive(client, batch_id, SORBATE)
    after = get(client, batch_id)["finishing"]
    assert after["sorbate"] is True
    assert after["refermentation_risk"] is False and after["warning"] is None
    assert package(client, batch_id)["warnings"] == []


def test_priming_a_stabilised_cider_is_said_not_to_carbonate(client):
    batch_id = fermenting_cider(client)["id"]
    add_additive(client, batch_id, SORBATE)
    add_additive(client, batch_id, CAMPDEN)
    stabilise(client, batch_id)
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)
    primed = dict(
        package_type="bottles", carbonation_method="priming", priming_sugar_type="table",
        priming_sugar_g=120.0, priming_temp_c=18.0, carb_pressure_psi=None, carb_temp_c=None,
    )

    finishing = get(client, batch_id)["finishing"]
    assert finishing["warning"] is None
    assert finishing["priming_warning"] == must.PRIMING_STABILISED_WARNING

    assert package(client, batch_id, **primed)["warnings"] == [must.PRIMING_STABILISED_WARNING]
    # Force-carbonated or left still, there is nothing to say.
    assert package(client, batch_id)["warnings"] == []
    still = dict(carbonation_method="none", target_co2_volumes=None, carb_pressure_psi=None,
                 carb_temp_c=None)
    assert package(client, batch_id, **still)["warnings"] == []


def test_priming_a_cider_that_can_ferment_again_is_said_to_overcarbonate(client):
    batch_id = fermenting_cider(client)["id"]
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)
    primed = dict(
        package_type="bottles", carbonation_method="priming", priming_sugar_type="table",
        priming_sugar_g=120.0, priming_temp_c=18.0, carb_pressure_psi=None, carb_temp_c=None,
    )

    finishing = get(client, batch_id)["finishing"]
    assert finishing["priming_warning"] == must.PRIMING_OVERCARBONATION_WARNING

    assert package(client, batch_id, **primed)["warnings"] == [
        must.REFERMENTATION_WARNING, must.PRIMING_OVERCARBONATION_WARNING,
    ]
    # In a keg on gas it is the general warning alone.
    assert package(client, batch_id)["warnings"] == [must.REFERMENTATION_WARNING]


def test_priming_a_beer_or_a_dry_cider_says_nothing_new(client):
    primed = dict(
        package_type="bottles", carbonation_method="priming", priming_sugar_type="table",
        priming_sugar_g=120.0, priming_temp_c=18.0, carb_pressure_psi=None, carb_temp_c=None,
    )
    cider_id = fermenting_cider(client)["id"]
    beer_id = fermenting_beer(client)["id"]

    assert get(client, cider_id)["finishing"]["priming_warning"] is None
    assert package(client, cider_id, **primed)["warnings"] == []
    assert get(client, beer_id)["finishing"] is None
    assert package(client, beer_id, **primed)["warnings"] == []


def test_a_sweetener_the_yeast_leaves_alone_is_no_risk(client):
    batch_id = fermenting_cider(client)["id"]
    sweeten(client, batch_id, XYLITOL)
    back_sweeten(client, batch_id)

    finishing = get(client, batch_id)["finishing"]

    assert finishing["refermentation_risk"] is False
    assert finishing["warning"] is None
    assert finishing["volume_added_l"] == 0.0
    # Nothing thinned it.
    assert finishing["fermented_abv"] == finishing["final_abv"] == 6.56
    assert package(client, batch_id)["warnings"] == []


def test_the_risk_is_told_by_the_rows_before_the_step_is_recorded(client):
    """The sweetener is saved first; a failed second request still warns."""
    batch_id = fermenting_cider(client)["id"]
    sweeten(client, batch_id)

    finishing = get(client, batch_id)["finishing"]

    assert finishing["back_sweetened"] is False
    assert finishing["refermentation_risk"] is True
    assert len(finishing["sweeteners"]) == 1
    assert list(figures(get(client, batch_id))) == JUICE_KEYS


# --- the packaging record's ABV -------------------------------------------------


def test_an_abv_the_brewer_typed_wins_over_the_final_abv(client):
    batch_id = fermenting_cider(client)["id"]
    stabilise(client, batch_id)
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)

    kegged = package(client, batch_id, measured_abv=6.0)["batch"]

    assert kegged["measured_abv"] == 6.0
    # The derived figures still say what the gravities say.
    assert kegged["finishing"]["final_abv"] == 6.23


def test_the_final_abv_does_not_wait_for_an_fg(client):
    batch_id = fermenting_cider(client)["id"]
    stabilise(client, batch_id)
    sweeten(client, batch_id)
    back_sweeten(client, batch_id)

    packaged = package(client, batch_id, measured_fg=None)

    assert packaged["batch"]["measured_fg"] is None
    assert packaged["batch"]["measured_abv"] == pytest.approx(FINAL)
    assert packaged["warnings"] == []


def test_a_back_sweetening_without_a_gravity_before_is_packaged_as_ever(client):
    batch_id = fermenting_cider(client)["id"]
    stabilise(client, batch_id)
    sweeten(client, batch_id)
    record(client, batch_id, "back_sweeten")

    packaged = package(client, batch_id)

    assert packaged["batch"]["measured_abv"] == pytest.approx(calculate_abv(1.050, 1.004))
    assert packaged["batch"]["finishing"]["final_abv"] is None
    assert packaged["warnings"] == []


def test_a_cider_nothing_was_done_to_is_packaged_as_before(client):
    batch_id = fermenting_cider(client)["id"]

    packaged = package(client, batch_id, measured_fg=0.998)
    kegged = packaged["batch"]

    assert kegged["measured_abv"] == pytest.approx(calculate_abv(1.050, 0.998))
    assert packaged["warnings"] == []
    rows = figures(kegged)
    assert list(rows) == JUICE_KEYS
    assert rows["abv"]["label"] == "ABV"
    assert rows["abv"]["value"] == 6.8
    assert kegged["finishing"]["fermented_abv"] == kegged["finishing"]["final_abv"] == 6.83
    assert kegged["finishing"]["back_sweetened"] is False


def test_a_cider_nothing_was_done_to_is_still_told_its_fg_is_missing(client):
    batch_id = fermenting_cider(client)["id"]

    packaged = package(client, batch_id, measured_fg=None)

    assert packaged["batch"]["measured_abv"] is None
    assert packaged["warnings"] == [
        "No measured FG recorded, so the final ABV cannot be computed."
    ]


def test_a_beer_is_packaged_as_before_and_has_no_finishing(client, db_session):
    batch_id = fermenting_beer(client)["id"]
    # Even with a row that says "Back-sweeten": a beer has no such step.
    sweeten(client, batch_id)

    body = get(client, batch_id)
    packaged = package(client, batch_id, measured_fg=1.010)
    without_fg = package(client, batch_id, measured_fg=None)

    assert body["finishing"] is None
    assert packaged["batch"]["finishing"] is None
    assert packaged["batch"]["measured_abv"] == pytest.approx(calculate_abv(1.050, 1.010))
    assert packaged["warnings"] == []
    assert without_fg["batch"]["measured_abv"] is None
    assert without_fg["warnings"] == [
        "No measured FG recorded, so the final ABV cannot be computed."
    ]
    listed = {row["id"]: row for row in ok(client.get("/batches"))}
    assert listed[batch_id]["finishing"] is None
    # A beer cannot record the step at all.
    refused = client.post(f"/batches/{batch_id}/steps", json={"step_key": "back_sweeten"})
    assert refused.status_code == 422
    assert db_session.query(models.BatchStep).count() == 0


# --- the sweetener is a row of the batch ----------------------------------------


def test_a_back_sweetening_row_is_made_changed_and_removed(client):
    batch_id = fermenting_cider(client)["id"]

    created = client.post("/inventory/fermentables", json={
        **SWEET_JUICE, "batch_id": batch_id, "yield_": None, "not_fermentable": False,
    })
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["batch_id"] == batch_id
    assert (row["stage"], row["amount"], row["amount_is_weight"]) == ("Back-sweeten", 1.0, False)
    assert (row["type"], row["potential"], row["not_fermentable"]) == ("Juice", 1.05, False)
    on_batch = get(client, batch_id)
    assert [(r["name"], r["stage"]) for r in on_batch["inventory_fermentables"]] == [
        ("Apple juice", None), ("Apple juice", "Back-sweeten"),
    ]
    assert on_batch["finishing"]["volume_added_l"] == 1.0

    # Changed, with a body that does not name the batch: it stays on it.
    changed = ok(client.put(
        f"/inventory/fermentables/{row['id']}", json={**SWEET_JUICE, "amount": 1.5}
    ))
    assert changed["batch_id"] == batch_id
    assert changed["amount"] == 1.5
    finishing = get(client, batch_id)["finishing"]
    assert finishing["volume_added_l"] == 1.5
    assert finishing["sweeteners"] == [
        {"id": row["id"], "name": "Apple juice", "amount": 1.5, "unit": "L", "fermentable": True},
    ]

    assert client.delete(f"/inventory/fermentables/{row['id']}").status_code == 204
    after = get(client, batch_id)
    assert after["finishing"]["sweeteners"] == []
    assert after["finishing"]["refermentation_risk"] is False
    assert [r["name"] for r in after["inventory_fermentables"]] == ["Apple juice"]


def test_a_row_for_a_batch_that_does_not_exist_is_refused(client):
    response = client.post("/inventory/fermentables", json={**SWEET_JUICE, "batch_id": 99999})

    assert response.status_code == 404
    assert response.json()["detail"] == "Batch not found"


def test_a_stock_row_is_made_as_before(client):
    row = ok(client.post("/inventory/fermentables", json={"name": "Pale malt", "amount": 25}), 201)

    assert row["batch_id"] is None
    assert row["stage"] is None
    changed = ok(client.put(
        f"/inventory/fermentables/{row['id']}", json={"name": "Pale malt", "amount": 20}
    ))
    assert changed["batch_id"] is None and changed["amount"] == 20


# --- and never the starting must ------------------------------------------------


def test_the_brewed_recipe_and_scaling_leave_the_sweetener_alone(client, db_session):
    """The litre it was sweetened with has the must's own name: it must not
    pair with the must's row in the snapshot, nor be added to it as more must,
    nor be multiplied when the batch is scaled."""
    batch = fermenting_cider(client)
    batch_id = batch["id"]
    [must_row] = batch["inventory_fermentables"]
    sweetener = sweeten(client, batch_id)
    back_sweeten(client, batch_id)
    planned_og = db_session.get(models.Recipes, batch["recipe_id"]).est_og

    # A correction after must day: the snapshot follows the batch's rows.
    ok(client.patch(
        f"/batches/{batch_id}/ingredients/fermentables/{must_row['id']}",
        json={"amount": 21.0},
    ))
    db_session.expire_all()
    snapshot = db_session.get(models.Recipes, batch["recipe_id"])
    assert [(row.name, row.amount) for row in snapshot.fermentables] == [("Apple juice", 21.0)]
    assert snapshot.est_og == planned_og

    scaled = ok(client.post(f"/batches/{batch_id}/scale", json={"target_batch_size": 10.0}))
    amounts = {row["id"]: row["amount"] for row in scaled["inventory_fermentables"]}
    assert amounts == {must_row["id"]: 10.5, sweetener["id"]: 1.0}
    db_session.expire_all()
    snapshot = db_session.get(models.Recipes, batch["recipe_id"])
    assert [(row.name, row.amount) for row in snapshot.fermentables] == [("Apple juice", 10.5)]
    assert figures(scaled)["og"]["planned"] == round(planned_og, 3)
    assert scaled["finishing"]["volume_added_l"] == 1.0


# --- the chart's ABV line --------------------------------------------------------


def read(client, batch_id, at, gravity):
    return ok(client.post(
        f"/batches/{batch_id}/fermentation/readings",
        json={"gravity": gravity, "temperature": 18.0, "timestamp": at.isoformat()},
    ), 201)


def chart(client, batch_id):
    return ok(client.get(f"/batches/{batch_id}/fermentation/chart-data"))


def test_the_chart_counts_the_alcohol_to_the_gravity_before_the_sweetener(client):
    batch_id = fermenting_cider(client)["id"]
    sweetened = now() - timedelta(days=2)
    read(client, batch_id, sweetened - timedelta(days=5), 1.020)
    read(client, batch_id, sweetened - timedelta(hours=1), 1.000)
    read(client, batch_id, sweetened + timedelta(hours=1), 1.004)
    read(client, batch_id, sweetened + timedelta(days=1), 1.001)
    before = chart(client, batch_id)
    assert before["abv"] == [3.94, 6.56, 6.04, 6.43]
    assert before["attenuation"] == [60.0, 100.0, 92.0, 98.0]

    sweeten(client, batch_id)
    back_sweeten(client, batch_id, sweetened)
    after = chart(client, batch_id)

    assert after["gravity"] == [1.020, 1.000, 1.004, 1.001]
    # Before it as it was; at it the fermented ABV thinned 19 : 20; then
    # three points of a fermentation that started again.
    assert after["abv"] == [3.94, 6.56, 6.23, round(FINAL + 0.003 * ABV_FACTOR, 2)]
    assert after["attenuation"] == [60.0, 100.0, 100.0, 106.0]
    assert {key: value for key, value in after.items() if key not in ("abv", "attenuation")} == {
        key: value for key, value in before.items() if key not in ("abv", "attenuation")
    }


def test_the_chart_reads_the_gravity_before_off_the_last_reading(client):
    """A record without gravities: the last reading before it is the gravity
    before, and the line is held flat after it."""
    batch_id = fermenting_cider(client)["id"]
    sweetened = now() - timedelta(days=2)
    read(client, batch_id, sweetened - timedelta(hours=1), 1.002)
    read(client, batch_id, sweetened + timedelta(hours=1), 1.012)
    read(client, batch_id, sweetened + timedelta(days=1), 1.006)
    sweeten(client, batch_id)
    record(client, batch_id, "back_sweeten", done_at=sweetened.isoformat())

    after = chart(client, batch_id)

    held = round(0.048 * ABV_FACTOR * 20 / 21, 2)  # no volume recorded: the batch's 20 L
    assert after["abv"] == [6.3, held, held]
    assert after["attenuation"] == [96.0, 96.0, 96.0]


def test_a_cider_s_chart_without_a_back_sweetening_is_as_it_was(client):
    batch_id = fermenting_cider(client)["id"]
    start = now() - timedelta(days=3)
    read(client, batch_id, start, 1.020)
    read(client, batch_id, start + timedelta(days=1), 1.012)
    stabilise(client, batch_id)

    data = chart(client, batch_id)

    assert data["abv"] == [3.94, 4.99]
    assert data["attenuation"] == [60.0, 76.0]


def test_a_beer_s_chart_is_as_it_was(client):
    batch_id = fermenting_beer(client)["id"]
    start = now() - timedelta(days=3)
    read(client, batch_id, start, 1.020)
    read(client, batch_id, start + timedelta(days=1), 1.012)
    sweeten(client, batch_id)

    data = chart(client, batch_id)

    assert data["abv"] == [3.94, 4.99]
    assert data["attenuation"] == [60.0, 76.0]


# --- the dashboard ---------------------------------------------------------------


def hydrometer(db_session, batch_id, readings):
    """An iSpindel on the batch with ``(minutes ago, gravity)`` readings."""
    moment = now()
    device = models.Device(
        name="iSpindel 1", device_type="ispindel", is_active=True, batch_id=batch_id,
        last_seen_at=moment - timedelta(minutes=5),
    )
    db_session.add(device)
    db_session.commit()
    db_session.add_all([
        models.FermentationReadings(
            batch_id=batch_id, device_id=device.id, source="device",
            timestamp=moment - timedelta(minutes=minutes), gravity=gravity,
            temperature=18.0, raw={"angle": 40.0, "battery": 4.1, "interval": 900},
        )
        for minutes, gravity in readings
    ])
    db_session.commit()
    return moment


def test_the_dashboard_does_not_call_a_back_sweetening_a_suspicious_reading(client, db_session):
    batch_id = fermenting_cider(client)["id"]
    moment = hydrometer(db_session, batch_id, [(60, 1.000), (45, 1.000), (15, 1.012)])

    plain = ok(client.get("/dashboard/summary"))
    [vessel] = plain["vessels"]
    assert "suspicious_reading" in [item["kind"] for item in plain["attention"]]
    assert vessel["back_sweetened_at"] is None
    assert vessel["abv_pct"] == 4.99

    sweeten(client, batch_id)
    back_sweeten(client, batch_id, moment - timedelta(minutes=30), gravity_after=1.012)
    told = ok(client.get("/dashboard/summary"))

    [vessel] = told["vessels"]
    assert "suspicious_reading" not in [item["kind"] for item in told["attention"]]
    assert when(vessel["back_sweetened_at"]) == moment - timedelta(minutes=30)
    assert vessel["gravity"] == 1.012
    assert vessel["abv_pct"] == 6.23
    assert vessel["attenuation_pct"] == 100.0


def test_the_dashboard_s_figures_are_split_by_drink(client):
    today = date.today()
    brewed = f"{today.year}-01-01T00:00:00Z"
    ready = (today + timedelta(days=10)).isoformat()
    cider_id = fermenting_cider(client, brew_date=brewed)["id"]
    fermenting_beer(client, brew_date=brewed, batch_size=25.0)
    stabilise(client, cider_id)
    sweeten(client, cider_id)
    back_sweeten(client, cider_id, gravity_after=1.012)
    package(
        client, cider_id, measured_fg=1.012, packaging_date=today.isoformat(),
        ready_to_drink_date=ready,
    )

    body = ok(client.get("/dashboard/summary", params={"today": today.isoformat()}))
    result = body["figures"]

    assert result["batches_ytd"] == 2
    assert result["litres_ytd"] == 45.0
    assert result["next_ready"] == {
        "batch_id": cider_id, "batch_name": "Cider #1", "beverage_type": "cider",
        "date": ready, "days_until": 10,
    }
    empty = {"sample_size": 0, "mean_delta": None, "last_planned": None, "last_actual": None}
    assert result["by_type"] == [
        {
            "beverage_type": "beer", "label": "Beer", "litres_ytd": 25.0, "batches_ytd": 1,
            # Nobody typed an OG over the recipe: its estimate is the plan.
            "og": {"sample_size": 1, "mean_delta": -0.008, "last_planned": 1.0579,
                   "last_actual": 1.05},
            "fg": empty, "volume": empty,
            "attenuation": {"sample_size": 0, "mean_pct": None},
        },
        {
            "beverage_type": "cider", "label": "Cider", "litres_ytd": 20.0, "batches_ytd": 1,
            "og": {"sample_size": 1, "mean_delta": 0.0, "last_planned": 1.05,
                   "last_actual": 1.05},
            # As far as it fermented, not the 1.012 the sweetener made of it.
            "fg": {"sample_size": 1, "mean_delta": 0.0, "last_planned": 1.0,
                   "last_actual": 1.0},
            "volume": {"sample_size": 1, "mean_delta": -0.5, "last_planned": 20.0,
                       "last_actual": 19.5},
            # To the gravity before the sweetener: the sweetened FG says 76 %.
            "attenuation": {"sample_size": 1, "mean_pct": 100.0},
        },
    ]
    assert result["attenuation"] == {"sample_size": 1, "mean_pct": 100.0}
    assert result["efficiency"] == {"sample_size": 0, "mean_pct": None, "source": "none"}


def test_the_dashboard_of_one_drink_is_not_split(client):
    fermenting_beer(client)

    result = ok(client.get("/dashboard/summary"))["figures"]

    assert result["by_type"] == []
    assert result["next_ready"] is None


# --- Home Assistant --------------------------------------------------------------


def test_home_assistant_is_told_what_a_batch_makes(client, monkeypatch):
    monkeypatch.setattr(config.settings, "HOME_ASSISTANT_ENABLED", True)
    cider_id = fermenting_cider(client)["id"]
    beer_id = fermenting_beer(client)["id"]

    sensors = {
        sensor["attributes"]["batch_id"]: sensor["attributes"]["beverage_type"]
        for sensor in ok(client.get("/homeassistant/batches"))
    }
    cider = ok(client.get(f"/homeassistant/batches/{cider_id}"))
    beer = ok(client.get(f"/homeassistant/batches/{beer_id}"))

    assert sensors == {cider_id: "cider", beer_id: "beer"}
    assert cider["attributes"]["beverage_type"] == "cider"
    assert beer["attributes"]["beverage_type"] == "beer"


# --- the batch list does not ask once per cider ----------------------------------


def _statements(run):
    from database import engine

    seen = []

    def before(conn, cursor, statement, params, context, executemany):
        low = statement.strip().lower()
        if "sqlite_master" in low or low.startswith(("pragma", "create")):
            return
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    try:
        run()
    finally:
        event.remove(engine, "before_cursor_execute", before)
    return len(seen)


def test_the_batch_list_loads_the_steps_in_one_query(client):
    def a_sweetened_cider(number):
        batch_id = fermenting_cider(client, f"Cider {number}", batch_number=number)["id"]
        stabilise(client, batch_id)
        sweeten(client, batch_id)
        back_sweeten(client, batch_id)

    a_sweetened_cider(1)
    one = _statements(lambda: ok(client.get("/batches")))
    a_sweetened_cider(2)
    a_sweetened_cider(3)
    three = _statements(lambda: ok(client.get("/batches")))

    assert len(ok(client.get("/batches"))) == 3
    assert three == one


# --- the helper's endpoint -----------------------------------------------------


def test_the_helper_answers_with_the_juice_and_what_it_leaves(client):
    body = ok(client.post("/calculators/back-sweeten", json={
        "volume_l": 19, "gravity": 1.000, "juice_gravity": 1.048,
        "original_gravity": 1.050, "target_gravity": 1.006,
    }))

    assert body == {
        "juice_l": 2.71, "gravity_after": 1.006, "abv_now": 6.56, "abv_after": 5.74,
    }


@pytest.mark.parametrize(
    "request_body, sentence",
    [
        ({"juice_gravity": 1.048, "target_gravity": 1.000}, "not above the gravity"),
        ({"juice_gravity": 1.010, "target_gravity": 1.012}, "not sweeter than the target"),
        ({"target_abv": 6}, "needs the measured OG"),
        ({"original_gravity": 1.050, "target_abv": 8}, "juice can only thin it"),
        ({"juice_gravity": 1.048}, "one of the two"),
    ],
)
def test_the_helper_refuses_a_target_out_of_reach_with_its_sentence(
    client, request_body, sentence
):
    response = client.post(
        "/calculators/back-sweeten",
        json={"volume_l": 19, "gravity": 1.000, **request_body},
    )

    assert response.status_code == 422
    assert sentence in response.json()["detail"]


def test_the_helper_takes_no_key_it_does_not_know(client):
    response = client.post("/calculators/back-sweeten", json={
        "volume_l": 19, "gravity": 1.000, "juice_gravity": 1.048,
        "target_gravity": 1.004, "juice_l": 2,
    })

    assert response.status_code == 422


# --- the shared fermentation tracking, pressure included --------------------------


PRESSURE_PLAN = {
    "name": "Cider under pressure",
    "is_pressurized": True,
    "is_template": False,
    "steps": [
        {"step_order": 1, "name": "Primary", "step_type": "primary", "temperature": 16,
         "duration_days": 10, "ramp_days": 0, "pressure_psi": 10},
        {"step_order": 2, "name": "Cold crash", "step_type": "cold_crash", "temperature": 2,
         "duration_days": 2, "ramp_days": 1, "pressure_psi": 12},
    ],
}


def test_a_cider_ferments_under_pressure_with_the_plan_and_readings_a_beer_has(client):
    """One fermentation tracking for every drink: nothing in it asks the type."""
    cider = fermenting_cider(client)
    beer = fermenting_beer(client)
    profile = ok(client.post("/fermentation-profiles", json=PRESSURE_PLAN))
    pitched = now() - timedelta(days=3)
    plans, charts = {}, {}
    for batch in (cider, beer):
        ok(client.put(f"/batches/{batch['id']}", json={
            "fermentation_profile_id": profile["id"],
            "fermentation_started_at": pitched.isoformat(),
        }))
        for hours, gravity, bar in ((60, 1.030, 0.55), (30, 1.018, 0.68), (2, 1.008, 0.70)):
            reading = ok(client.post(f"/batches/{batch['id']}/fermentation/readings", json={
                "timestamp": (now() - timedelta(hours=hours)).isoformat(),
                "gravity": gravity, "temperature": 16.2, "pressure_bar": bar,
            }))
            assert reading["pressure_bar"] == bar
        plans[batch["id"]] = ok(client.get(f"/batches/{batch['id']}/fermentation/plan"))
        charts[batch["id"]] = ok(client.get(f"/batches/{batch['id']}/fermentation/chart-data"))

    plan, chart = plans[cider["id"]], charts[cider["id"]]
    assert get(client, cider["id"])["beverage_type"] == "cider"
    assert plan["status"] == "in_progress" and plan["profile"]["is_pressurized"] is True
    assert [step["pressure_bar"] for step in plan["steps"]] == [
        pytest.approx(0.69, abs=0.005), pytest.approx(0.83, abs=0.005),
    ]
    assert plan["current_index"] == 0 and plan["target"]
    assert chart["pressure_bar"] == [0.55, 0.68, 0.70]
    assert chart["gravity"] == [1.030, 1.018, 1.008]

    # The beer's plan and chart are the same, reading for reading.
    def comparable(body, *dropped):
        return {key: value for key, value in body.items() if key not in dropped}

    # "now" is the moment each plan was asked for, so it is not part of the comparison.
    assert comparable(plan, "batch_id", "now") == comparable(plans[beer["id"]], "batch_id", "now")
    for key in ("pressure_bar", "gravity", "temperature", "abv", "attenuation"):
        assert chart[key] == charts[beer["id"]][key], key
