"""The batch's size and the brewed-recipe copy (#628, items 3, 6 and 7).

3. **A batch made at another size than the recipe's is scaled.** ``POST
   /batches`` copied the recipe's amounts beside whatever size the form sent,
   so a 25 L batch of a 20 L recipe held the 20 L amounts. The batch's own
   rows are now scaled as ``POST /batches/{id}/scale`` would; the snapshot
   stays the recipe as written until brew day takes it from the batch. A
   size of 0 (the form's old default) is the recipe's size.

6. **An amount changed, or the batch scaled, after brew day reaches the
   brewed-recipe copy.** Brew day takes the snapshot from the batch's rows
   once; the planning card stays open afterwards for corrections ("changes
   you make here are saved straight to it"), and those corrections now
   refresh the snapshot in the same commit. A batch in planning leaves its
   snapshot alone (brew day takes it), and so does a Brewfather import,
   whose snapshot is Brewfather's own record.

7. ``batch_service.unscaled_batch_candidates`` lists batches whose size was
   changed before #627 while their amounts stayed the recipe's.
"""

import pytest

import Database.Models as models
from modules import batch_service
from tests.test_endpoints.test_batch_planning_amounts import (
    _amounts,
    _batch,
    _create_batch,
    _recipe,
    _row,
    _scale,
    _set_amount,
    _snapshot,
    _status,
)


@pytest.fixture()
def recipe(db_session):
    return _recipe(db_session)


def _snapshot_amounts(snapshot):
    return {
        kind: {row["name"]: row["amount"] for row in snapshot[kind]}
        for kind in ("fermentables", "hops", "miscs", "yeasts")
    }


RECIPE_AMOUNTS = {
    "fermentables": {"Pale Ale Malt": 4.5, "Crystal 60": 0.33},
    "hops": {"Magnum": 20.0, "Citra": 45.0},
    "miscs": {"Irish Moss": 4.0},
    "yeasts": {"US-05": 11.5},
}


# --------------------------------------------------------------------------
# 3. A new batch at another size
# --------------------------------------------------------------------------


def test_a_batch_made_at_another_size_is_scaled_to_it(client, recipe):
    created = _create_batch(client, recipe.id, batch_size=25.0)

    batch = _batch(client, created["id"])
    assert batch["batch_size"] == 25
    assert _amounts(batch) == {
        # 4.5 kg x 1.25 = 5.625 -> 5.63; 0.33 x 1.25 = 0.4125 -> 0.41.
        "inventory_fermentables": {"Pale Ale Malt": 5.63, "Crystal 60": 0.41},
        # Grams, whole: 45 x 1.25 = 56.25 -> 56.
        "inventory_hops": {"Magnum": 25, "Citra": 56},
        "inventory_miscs": {"Irish Moss": 5.0},
        # The yeast is a pack, as on the planning card.
        "inventory_yeasts": {"US-05": 11.5},
    }
    misc = _row(batch, "inventory_miscs", "Irish Moss")
    assert misc["batch_size"] == 25


def test_the_scaled_rows_drop_the_text_that_named_the_recipe_s_amounts(
    client, recipe
):
    created = _create_batch(client, recipe.id, batch_size=25.0)
    batch = _batch(client, created["id"])
    assert _row(batch, "inventory_hops", "Magnum")["display_amount"] in (None, "")


def test_the_snapshot_stays_the_recipe_until_brew_day(client, recipe):
    created = _create_batch(client, recipe.id, batch_size=25.0)

    snapshot = _snapshot(client, created["recipe_id"])
    assert snapshot["batch_size"] == 20
    assert _snapshot_amounts(snapshot) == RECIPE_AMOUNTS

    _status(client, created["id"], "brewing")

    snapshot = _snapshot(client, created["recipe_id"])
    assert snapshot["batch_size"] == 25
    assert snapshot["hops"] and {
        h["name"]: h["amount"] for h in snapshot["hops"]
    } == {"Magnum": 25, "Citra": 56}
    # Scaled with the batch: the same beer, so the stored figures stand.
    assert (snapshot["ibu"], snapshot["est_color"]) == (33.3, 7.7)


def test_a_batch_made_at_the_recipe_s_size_keeps_its_amounts(client, recipe):
    created = _create_batch(client, recipe.id, batch_size=20.0)
    batch = _batch(client, created["id"])
    assert batch["batch_size"] == 20
    assert _amounts(batch)["inventory_hops"] == {"Magnum": 20, "Citra": 45}


def test_a_size_of_nothing_is_the_recipe_s_size(client, recipe):
    """The new-batch form sent 0 when its size box was left alone."""
    created = _create_batch(client, recipe.id, batch_size=0)
    batch = _batch(client, created["id"])
    assert batch["batch_size"] == 20
    assert _amounts(batch)["inventory_hops"] == {"Magnum": 20, "Citra": 45}


def test_a_recipe_with_no_size_leaves_the_amounts_as_written(
    client, db_session, recipe
):
    recipe.batch_size = None
    db_session.commit()

    created = _create_batch(client, recipe.id, batch_size=25.0)

    batch = _batch(client, created["id"])
    assert batch["batch_size"] == 25
    assert _amounts(batch)["inventory_hops"] == {"Magnum": 20, "Citra": 45}


# --------------------------------------------------------------------------
# 6. Edits after brew day reach the brewed-recipe copy
# --------------------------------------------------------------------------


def _brewed(client, recipe, status="fermenting"):
    created = _create_batch(client, recipe.id)
    _status(client, created["id"], "brewing")
    if status == "fermenting":
        _status(client, created["id"], "fermenting")
    return created


@pytest.mark.parametrize("status", ["brewing", "fermenting"])
def test_an_amount_changed_after_brew_day_reaches_the_snapshot(
    client, recipe, status
):
    created = _brewed(client, recipe, status)
    batch = _batch(client, created["id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200

    snapshot = _snapshot(client, created["recipe_id"])
    magnum = next(h for h in snapshot["hops"] if h["name"] == "Magnum")
    assert magnum["amount"] == 30
    # A changed hop is a changed beer: the IBU is the app's own now (#586).
    assert snapshot["ibu"] != 33.3


def test_a_batch_scaled_after_brew_day_scales_the_snapshot(client, recipe):
    created = _brewed(client, recipe)

    assert _scale(client, created["id"], 25).status_code == 200

    snapshot = _snapshot(client, created["recipe_id"])
    assert snapshot["batch_size"] == 25
    assert snapshot["boil_size"] == pytest.approx(31.25)
    assert {h["name"]: h["amount"] for h in snapshot["hops"]} == {
        "Magnum": 25, "Citra": 56,
    }
    assert {f["name"]: f["amount"] for f in snapshot["fermentables"]} == {
        "Pale Ale Malt": 5.63, "Crystal 60": 0.41,
    }
    # Scaling alone keeps the stored figures.
    assert (snapshot["ibu"], snapshot["est_color"]) == (33.3, 7.7)


def test_a_planning_batch_s_edits_leave_the_snapshot_alone(client, recipe):
    created = _create_batch(client, recipe.id)
    batch = _batch(client, created["id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200
    assert _scale(client, batch["id"], 25).status_code == 200

    snapshot = _snapshot(client, created["recipe_id"])
    assert snapshot["batch_size"] == 20
    assert _snapshot_amounts(snapshot) == RECIPE_AMOUNTS


def test_a_brewfather_batch_s_snapshot_is_left_alone(client, db_session, recipe):
    created = _brewed(client, recipe)
    row = db_session.get(models.Batches, created["id"])
    row.brewfather_data = {"brewfather_id": "bf-628"}
    db_session.commit()
    batch = _batch(client, created["id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200
    assert _scale(client, batch["id"], 25).status_code == 200

    snapshot = _snapshot(client, created["recipe_id"])
    assert snapshot["batch_size"] == 20
    assert {h["name"]: h["amount"] for h in snapshot["hops"]} == {
        "Magnum": 20, "Citra": 45,
    }


def test_a_shared_snapshot_is_left_alone(client, db_session, recipe):
    created = _brewed(client, recipe)
    other = _create_batch(client, recipe.id, batch_name="Other")
    row = db_session.get(models.Batches, other["id"])
    row.recipe_id = created["recipe_id"]
    db_session.commit()
    batch = _batch(client, created["id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200

    snapshot = _snapshot(client, created["recipe_id"])
    assert next(h for h in snapshot["hops"] if h["name"] == "Magnum")["amount"] == 20


# --------------------------------------------------------------------------
# 7. Batches scaled before #627
# --------------------------------------------------------------------------


def _resized_without_amounts(client, recipe, size=30, **fields):
    """What the planning card did before #627: the size alone."""
    created = _create_batch(client, recipe.id, **fields)
    response = client.put(f"/batches/{created['id']}", json={"batch_size": size})
    assert response.status_code == 200, response.text
    return created


def test_a_batch_resized_without_its_amounts_is_listed(
    client, db_session, recipe
):
    created = _resized_without_amounts(client, recipe)

    found = batch_service.unscaled_batch_candidates(db_session)

    assert [c.batch_id for c in found] == [created["id"]]
    candidate = found[0]
    assert (candidate.batch_name, candidate.status) == ("Planning Batch", "planning")
    assert (candidate.batch_size, candidate.snapshot_size) == (30, 20)
    assert "20" in candidate.repair_hint and "30" in candidate.repair_hint


def test_scaled_and_unchanged_batches_are_not_listed(client, db_session, recipe):
    _create_batch(client, recipe.id, batch_name="As planned")
    scaled = _create_batch(client, recipe.id, batch_name="Scaled")
    assert _scale(client, scaled["id"], 25).status_code == 200
    _create_batch(client, recipe.id, batch_name="Made at 25", batch_size=25.0)

    assert batch_service.unscaled_batch_candidates(db_session) == []


def test_a_batch_whose_amounts_were_edited_by_hand_is_not_listed(
    client, db_session, recipe
):
    """Amounts that are neither the recipe's nor scaled were chosen."""
    created = _resized_without_amounts(client, recipe)
    batch = _batch(client, created["id"])
    for name, amount in (("Magnum", 31), ("Citra", 70)):
        hop = _row(batch, "inventory_hops", name)
        _set_amount(client, batch["id"], "hops", hop["id"], amount)
    for name, amount in (("Pale Ale Malt", 6.9), ("Crystal 60", 0.5)):
        ferm = _row(batch, "inventory_fermentables", name)
        _set_amount(client, batch["id"], "fermentables", ferm["id"], amount)

    assert batch_service.unscaled_batch_candidates(db_session) == []


def test_a_brewfather_batch_is_not_listed(client, db_session, recipe):
    created = _resized_without_amounts(client, recipe)
    row = db_session.get(models.Batches, created["id"])
    row.brewfather_data = {"brewfather_id": "bf-628"}
    db_session.commit()

    assert batch_service.unscaled_batch_candidates(db_session) == []


def test_listing_writes_nothing(client, db_session, recipe):
    created = _resized_without_amounts(client, recipe)
    before = _batch(client, created["id"])

    batch_service.unscaled_batch_candidates(db_session)

    assert not db_session.dirty and not db_session.new
    assert _batch(client, created["id"]) == before
