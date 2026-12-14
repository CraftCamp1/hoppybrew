"""The parts inside the brew-day steps, through the API (#457, 0094).

- ``PUT /batches/{id}`` takes the two leftovers, a spill and its step, the
  pre-boil gravity and the OG -- alone, and null clears each;
- impossible values are a 422 and leave the stored value alone;
- the batch's ``brew_losses`` splits the steps and lists where every litre
  went;
- the equipment profile averages leave a spill out and report the leftovers.

The arithmetic is pinned in ``tests/test_modules/test_brew_losses_breakdown.py``.
"""

from datetime import datetime

import pytest

from tests.test_endpoints.test_batch_brew_volumes import create_batch, make_equipment

FULL_DAY = {
    "water_in_volume_l": 36.0,
    "pre_boil_volume_l": 29.5,
    "post_boil_volume_l": 25.5,
    "fermenter_volume_l": 23.0,
    "kettle_left_volume_l": 1.5,
    "spilled_volume_l": 0.5,
    "spilled_step": "mash",
    "pre_boil_gravity": 1.046,
    "measured_og": 1.052,
}


def steps(batch):
    return {step["key"]: step for step in batch["brew_losses"]["steps"]}


def test_the_new_measurements_are_saved_and_split_the_steps(client, db_session):
    batch = create_batch(client, db_session)

    response = client.put(f"/batches/{batch['id']}", json=FULL_DAY)

    assert response.status_code == 200, response.text
    saved = response.json()
    for column, value in FULL_DAY.items():
        assert saved[column] == value
    kettle = steps(saved)["kettle"]
    assert [(p["key"], p["loss_l"]) for p in kettle["parts"]] == [
        ("kettle_left", 1.5), ("rest", 1.0),
    ]
    mash = steps(saved)["mash"]
    assert mash["spilled_l"] == 0.5
    # 6.0 L over the batch's 5 kg, not 6.5: the spill is not absorption.
    assert mash["rate_l_per_kg"] == pytest.approx(1.2)

    went = saved["brew_losses"]["where_it_went"]
    assert went["start"] == {"volume": "water_in", "litres": 36.0, "pct": None}
    assert went["end"]["volume"] == "fermenter"
    assert went["end"]["pct"] == pytest.approx(63.9)  # 23 / 36

    # 46 points x 29.5 L over 5 kg of pale malt (1535.55 points x L).
    mash_eff = saved["brew_losses"]["mash_efficiency"]
    assert mash_eff["basis"] == "pre_boil_gravity"
    assert mash_eff["pct"] == pytest.approx(88.4)


def test_the_og_can_be_saved_on_the_brew_day(client, db_session):
    """Not only by the packaging run: the hydrometer is in the wort on the day."""
    batch = create_batch(client, db_session)

    response = client.put(f"/batches/{batch['id']}", json={
        "measured_og": 1.052, "fermenter_volume_l": 23.0,
    })

    assert response.status_code == 200, response.text
    assert response.json()["brew_losses"]["brewhouse_efficiency"]["pct"] == pytest.approx(77.9)


def test_null_clears_each_new_field(client, db_session):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json=FULL_DAY)

    cleared = {k: None for k in (
        "kettle_left_volume_l", "spilled_volume_l", "spilled_step", "pre_boil_gravity",
    )}
    response = client.put(f"/batches/{batch['id']}", json=cleared)

    assert response.status_code == 200, response.text
    for column in cleared:
        assert response.json()[column] is None
    assert response.json()["water_in_volume_l"] == 36.0


@pytest.mark.parametrize("body", [
    {"kettle_left_volume_l": 0},
    {"fermenter_left_volume_l": -1},
    {"spilled_volume_l": 2001},
    {"spilled_step": "garage"},
    {"pre_boil_gravity": 46},
    {"measured_og": 1.4},
])
def test_an_impossible_value_is_refused_and_nothing_changes(client, db_session, body):
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json=FULL_DAY)

    response = client.put(f"/batches/{batch['id']}", json=body)

    assert response.status_code == 422
    after = client.get(f"/batches/{batch['id']}").json()
    for column, value in FULL_DAY.items():
        assert after[column] == value


def test_the_profile_averages_leave_the_boil_over_out(client, db_session):
    """Two brews of 4 L lost over 90 min; the second boiled over by 1.5 L.
    Evaporation (4.0 + 2.5) / 2 = 3.25 L over 1.5 h = 2.17 L/h."""
    equipment = make_equipment(client)
    first = create_batch(client, db_session, "Brew One", equipment["id"],
                         brew_date=datetime(2026, 9, 1))
    second = create_batch(client, db_session, "Brew Two", equipment["id"],
                          brew_date=datetime(2026, 10, 1))
    client.put(f"/batches/{first['id']}", json={
        "pre_boil_volume_l": 30, "post_boil_volume_l": 26, "fermenter_volume_l": 24,
        "kettle_left_volume_l": 1.2,
    })
    client.put(f"/batches/{second['id']}", json={
        "pre_boil_volume_l": 30, "post_boil_volume_l": 26,
        "spilled_volume_l": 1.5, "spilled_step": "boil",
    })

    measured = client.get(f"/equipment-profiles/{equipment['id']}").json()["measured_from_brews"]

    assert measured["evaporation_l_per_h"] == {"mean": pytest.approx(2.17), "brews": 2}
    assert measured["kettle_left_l"] == {"mean": 1.2, "brews": 1}
    assert measured["fermenter_left_l"] == {"mean": None, "brews": 0}
