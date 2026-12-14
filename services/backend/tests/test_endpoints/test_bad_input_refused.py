"""The 422 a brewer actually sees, through the API (T9).

``test_write_schema_input.py`` sweeps the schemas; this proves the same
refusals end to end on the endpoints the task names, and -- the part a schema
test cannot show -- that **the row is unchanged afterwards**. The bug in GitHub
#412 was not only the 500: ``exclude_unset`` keeps a key sent as null, so the
``setattr`` loop wrote NULL into a ``nullable=False`` column and whether
anything else in the same request had already landed depended on where the
integrity error surfaced.
"""

from datetime import datetime

import pytest

import Database.Models as models

RECIPE = {
    "name": "T9 Recipe",
    "version": 1,
    "type": "Ale",
    "brewer": "Tester",
    "batch_size": 20.0,
    "boil_size": 25.0,
    "boil_time": 60,
}


def make_batch(client, db_session, name="T9 Recipe"):
    """A batch created through the API, as its neighbouring tests do."""
    response = client.post("/recipes", json={**RECIPE, "name": name})
    assert response.status_code == 201, response.text
    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "T9 Batch",
            "batch_number": 7,
            "batch_size": 20.0,
            "brewer": "Alice",
            "brew_date": datetime(2026, 3, 21, 8, 0, 0).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# GitHub #412: an explicit null for a NOT NULL column
# ---------------------------------------------------------------------------

NOT_NULLABLE_ON_BATCH = [
    ("batch_name", "T9 Batch"),
    ("batch_number", 7),
    ("batch_size", 20.0),
    ("brewer", "Alice"),
    ("brew_date", None),  # compared through the API below, not by value
]


@pytest.mark.parametrize("key,_before", NOT_NULLABLE_ON_BATCH, ids=[k for k, _ in NOT_NULLABLE_ON_BATCH])
def test_null_for_a_not_null_batch_field_is_a_422(client, db_session, key, _before):
    """Was an unhandled 500 (#412). The field is named in ``loc``."""
    batch = make_batch(client, db_session, name=f"T9 null {key}")
    before = client.get(f"/batches/{batch['id']}").json()

    response = client.put(f"/batches/{batch['id']}", json={key: None})

    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert [e for e in detail if e["loc"][-1] == key], detail
    assert "cannot be empty" in detail[0]["msg"], detail

    after = client.get(f"/batches/{batch['id']}").json()
    assert after[key] == before[key]
    assert after == before


def test_a_null_refused_alongside_a_good_value_writes_neither(client, db_session):
    """The whole body is refused, so a partial write cannot happen."""
    batch = make_batch(client, db_session, name="T9 null partial")
    before = client.get(f"/batches/{batch['id']}").json()

    response = client.put(
        f"/batches/{batch['id']}",
        json={"brewer": None, "batch_name": "Should not land"},
    )

    assert response.status_code == 422, response.text
    after = client.get(f"/batches/{batch['id']}").json()
    assert after["batch_name"] == before["batch_name"]


def test_a_nullable_column_still_takes_an_explicit_null(client, db_session):
    """The counter-case. ``notes`` is nullable, and clearing it is a real intent.

    Without this, "refuse null" could be read as "refuse null everywhere" and
    take away the only way to empty a box (#403 settled that for ``notes``).
    """
    batch = make_batch(client, db_session, name="T9 null notes")
    assert (
        client.put(f"/batches/{batch['id']}", json={"notes": "a note"}).status_code
        == 200
    )
    response = client.put(f"/batches/{batch['id']}", json={"notes": None})
    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch['id']}").json()["notes"] is None


def test_null_for_a_defaulted_not_null_column_is_a_422(client, db_session):
    """``water.calcium`` is NOT NULL **with a default**, and that is not a get-out.

    A Python-side or server default fires on ``INSERT``. An ``UPDATE`` that
    writes NULL violates the constraint, and what came back before was a bare
    409 "Request conflicts with existing data" -- true, and no use to anyone
    looking for the box to fix.
    """
    created = client.post(
        "/water-profiles",
        json={"name": "T9 Water", "profile_type": "source", "calcium": 50},
    )
    assert created.status_code in (200, 201), created.text
    profile_id = created.json()["id"]

    response = client.put(f"/water-profiles/{profile_id}", json={"calcium": None})

    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert [e for e in detail if e["loc"][-1] == "calcium"], detail

    assert float(client.get(f"/water-profiles/{profile_id}").json()["calcium"]) == 50.0


# ---------------------------------------------------------------------------
# A number is not a flag (the taste-rating trap, on the rest of the fields)
# ---------------------------------------------------------------------------


def test_true_for_a_batch_number_is_a_422(client, db_session):
    """It used to come back 200 as batch number 1."""
    batch = make_batch(client, db_session, name="T9 flag")

    response = client.put(f"/batches/{batch['id']}", json={"batch_number": True})

    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert [e for e in detail if e["loc"][-1] == "batch_number"], detail
    assert "not true or false" in detail[0]["msg"], detail
    assert client.get(f"/batches/{batch['id']}").json()["batch_number"] == 7


def test_true_for_a_recipe_number_is_a_422(client):
    """The same rule on a different write path, so it is the rule and not a fix."""
    response = client.post("/recipes", json={**RECIPE, "efficiency": True})
    assert response.status_code == 422, response.text
    assert [
        e for e in response.json()["detail"] if e["loc"][-1] == "efficiency"
    ], response.text


# ---------------------------------------------------------------------------
# GitHub #317: physically impossible values
# ---------------------------------------------------------------------------

IMPOSSIBLE = [
    ("batch_size", -1.0, "a negative volume"),
    ("boil_time", -30, "a negative time"),
    ("est_color", -5.0, "a negative colour"),
    ("og", 2.0, "a gravity denser than any wort"),
    ("fg", 0.5, "a gravity below ethanol"),
    ("efficiency", 150.0, "a percentage over 100"),
    ("efficiency", -10.0, "a negative percentage"),
    ("primary_temp", -300.0, "below absolute zero"),
]


@pytest.mark.parametrize(
    "key,value,why", IMPOSSIBLE, ids=[f"{k}={v}" for k, v, _ in IMPOSSIBLE]
)
def test_an_impossible_recipe_value_is_a_422(client, key, value, why):
    """Each bound was checked against a dump of live before it was added."""
    response = client.post("/recipes", json={**RECIPE, key: value})
    assert response.status_code == 422, f"{why} was accepted: {response.text}"
    assert [
        e for e in response.json()["detail"] if e["loc"][-1] == key
    ], response.text


POSSIBLE = [
    ("primary_temp", -2.0, "a cold crash; 3 live fermentation steps are below zero"),
    ("og", 1.0987, "the highest gravity on live"),
    ("efficiency", 100.0, "an exact 100%; live malts are at exactly 100 yield"),
    ("boil_time", 0, "a no-boil recipe"),
    ("est_color", 0.0, "live holds 0 colour on 273 recipe fermentables"),
]


@pytest.mark.parametrize(
    "key,value,why", POSSIBLE, ids=[f"{k}={v}" for k, v, _ in POSSIBLE]
)
def test_a_real_value_at_the_edge_of_a_bound_is_still_accepted(client, key, value, why):
    """The half of #317 that matters more: a bound that refuses real brewing.

    Every value here came off the live dump or out of the reason the bound was
    chosen. A bound live data breaks is not a bound, it is a bug.
    """
    response = client.post(
        "/recipes", json={**RECIPE, "name": f"T9 edge {key} {value}", key: value}
    )
    assert response.status_code == 201, f"{why} was refused: {response.text}"


def test_a_negative_ingredient_inventory_is_still_accepted(client):
    """Deliberately unbounded: live has 50 recipe-ingredient rows below zero.

    ``recipe_hops.inventory`` goes to -168.6 and ``recipe_miscs.inventory`` to
    -33.5 -- what Brewfather exported. A non-negative bound here would refuse
    the brewer's own data, so ``inventory`` has no bound anywhere and this test
    is what stops one being added by analogy with ``amount``.
    """
    response = client.post(
        "/recipes",
        json={
            **RECIPE,
            "name": "T9 negative inventory",
            "hops": [{"name": "Cascade", "amount": 28.0, "inventory": -168.6}],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["hops"][0]["inventory"] == -168.6


def test_a_negative_ingredient_amount_is_refused(client):
    """But the amount itself is bounded: live's smallest is 0.07 kg."""
    response = client.post(
        "/recipes",
        json={
            **RECIPE,
            "name": "T9 negative amount",
            "hops": [{"name": "Cascade", "amount": -28.0}],
        },
    )
    assert response.status_code == 422, response.text
    assert [
        e for e in response.json()["detail"] if e["loc"][-1] == "amount"
    ], response.text


def test_the_ispindel_gravity_is_not_bounded_to_specific_gravity(client):
    """Deliberately unbounded, unlike every other gravity in the app.

    ``ISpindelReading.gravity`` is "gravity in the unit configured for this
    device", so a device set to Plato reports 12.5 and one set to Brix reports
    12.3. A 0.9-1.2 bound would refuse both, and refusing a reading a device
    already sent is worse than storing it in the unit it was sent in: the
    conversion is HoppyBrew's job, not the firmware's.
    """
    from Database.Schemas.device_ingest import ISpindelReading

    assert ISpindelReading.model_validate({"gravity": 12.5}).gravity == 12.5
    # Non-finite is still refused, because that is never a reading.
    with pytest.raises(Exception):
        ISpindelReading.model_validate({"gravity": "nan"})
