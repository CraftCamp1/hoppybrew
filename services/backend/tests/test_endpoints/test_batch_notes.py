"""Batch notes, and the door that was left open behind them (#403, T8).

The notes box on the planning card saved into nothing. `BatchUpdate` had no
``notes`` field, pydantic drops what it does not declare, and ``update_batch``
applies the payload with ``model_dump(exclude_unset=True)`` -- so the key was
gone before the ``setattr`` loop could see it, the request answered **200**,
and the next page load showed an empty box. There was no ``batches.notes``
column for it to land in either.

What these hold down:

- ``notes`` is writable through ``PUT /batches/{id}``, readable on the batch
  and on the batch list, and survives a refetch;
- an explicit ``null`` clears it, because emptying the box is something a
  brewer can mean, and NULL stays the one representation of "no note";
- **an undeclared key is now a 422**, not a silent drop -- ``extra="forbid"``
  on ``BatchUpdate``. This is the regression guard for the whole bug class, not
  only for ``notes``;
- every key the frontend actually sends to this endpoint is accepted. That
  inventory is the reason ``extra="forbid"`` could finally be switched on, and
  pinning it here is what stops the next field added to the planning card from
  422-ing in production instead of in CI.

``0069``/``0070`` are proved against a real PostgreSQL in
``tests/test_migrations/test_t8_notes_postgres.py``; here the schema comes from
``create_all``, as everywhere else in the SQLite suite.
"""

from datetime import datetime

import pytest

import Database.Models as models


def create_batch(client, db_session, status="planning", name="Notes Recipe"):
    """A batch in ``status``, created through the API like its neighbours do."""
    recipe_payload = {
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
    response = client.post("/recipes", json=recipe_payload)
    assert response.status_code == 201, response.text
    recipe = db_session.query(models.Recipes).filter(models.Recipes.name == name).one()

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Notes Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------
# the bug itself
# --------------------------------------------------------------------------


def test_a_new_batch_has_no_notes(client, db_session):
    """Null, not an empty string -- the box reads empty, not "written blank"."""
    batch = create_batch(client, db_session)

    assert batch["notes"] is None
    assert client.get(f"/batches/{batch['id']}").json()["notes"] is None


def test_a_note_survives_the_save(client, db_session):
    """The whole of #403: type a note, save, read it back.

    Before the column and the field existed this returned 200 with
    ``notes`` absent from the response and nothing written, which is exactly
    what made the loss silent.
    """
    batch = create_batch(client, db_session)
    note = "Forgot the Irish moss. pH measured 5.35 at mash in."

    response = client.put(f"/batches/{batch['id']}", json={"notes": note})
    assert response.status_code == 200, response.text
    assert response.json()["notes"] == note

    # The refetch is the half that used to fail: the PUT "succeeded" either way.
    assert client.get(f"/batches/{batch['id']}").json()["notes"] == note


def test_notes_are_on_the_batch_list_too(client, db_session):
    """``GET /batches`` is what the batch list and the dashboard read."""
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"notes": "Pre-boil 53 L."})

    listed = client.get("/batches").json()
    mine = [b for b in listed if b["id"] == batch["id"]]
    assert len(mine) == 1
    assert mine[0]["notes"] == "Pre-boil 53 L."


def test_an_explicit_null_clears_the_note(client, db_session):
    """Emptying the box is a thing someone can mean.

    And it has to land as NULL rather than ``""``: two representations of "no
    note" would force the card to render one of them as a note that says
    nothing. The planning box sends null for exactly this reason, and
    ``0070._as_notes`` applies the same rule to the Brewfather import.
    """
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"notes": "Temporary."})

    response = client.put(f"/batches/{batch['id']}", json={"notes": None})
    assert response.status_code == 200, response.text
    assert response.json()["notes"] is None
    assert client.get(f"/batches/{batch['id']}").json()["notes"] is None


def test_notes_are_untouched_by_an_unrelated_edit(client, db_session):
    """``exclude_unset``: a PUT that does not mention notes must not clear them."""
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"notes": "Keep me."})

    response = client.put(f"/batches/{batch['id']}", json={"brewer": "Someone Else"})
    assert response.status_code == 200, response.text
    assert response.json()["brewer"] == "Someone Else"
    assert response.json()["notes"] == "Keep me."


def test_notes_are_separate_from_the_conditioning_notes(client, db_session):
    """Two fields, two meanings, one not overwriting the other.

    ``conditioning_notes`` (``0066``) is the conditioning phase's own record.
    This is the batch's general note. The #368 design note chose a new column
    over overloading that one, and this is what that choice has to mean.
    """
    batch = create_batch(client, db_session)

    client.put(
        f"/batches/{batch['id']}",
        json={"notes": "General.", "conditioning_notes": "Cold crashed 3 days."},
    )

    fetched = client.get(f"/batches/{batch['id']}").json()
    assert fetched["notes"] == "General."
    assert fetched["conditioning_notes"] == "Cold crashed 3 days."


def test_a_long_note_is_not_truncated(client, db_session):
    """TEXT, no length bound.

    Live's longest ``batchNotes`` is a multi-paragraph "lessons learned from
    the first brew batch" on batch 23. A brewer mid-brew-day should not lose a
    long note to a limit nobody picked for a reason.
    """
    batch = create_batch(client, db_session)
    note = "Lessons learned.\n\n" + ("x" * 5000)

    response = client.put(f"/batches/{batch['id']}", json={"notes": note})
    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch['id']}").json()["notes"] == note


# --------------------------------------------------------------------------
# extra="forbid": the bug class, not the bug
# --------------------------------------------------------------------------


def test_an_undeclared_key_is_refused_rather_than_dropped(client, db_session):
    """The regression guard for every future #403.

    An undeclared key used to be removed by pydantic and answered 200. Now it
    is a 422 that names the key, so the next field that goes missing is a bug
    report rather than a mystery.
    """
    batch = create_batch(client, db_session)

    response = client.put(
        f"/batches/{batch['id']}", json={"nots": "a typo for notes"}
    )
    assert response.status_code == 422, response.text
    assert "nots" in response.text


def test_a_refused_key_writes_nothing_at_all(client, db_session):
    """A 422 is a refusal of the whole body, not of the bad key only.

    Validation happens before the handler, so the declared keys alongside the
    undeclared one must not land either. A half-applied PUT would be worse than
    the silent drop it replaced.
    """
    batch = create_batch(client, db_session)
    client.put(f"/batches/{batch['id']}", json={"notes": "Original."})

    response = client.put(
        f"/batches/{batch['id']}",
        json={"notes": "Replacement.", "made_up_field": 1},
    )
    assert response.status_code == 422, response.text
    assert client.get(f"/batches/{batch['id']}").json()["notes"] == "Original."


def test_recipe_id_is_refused_on_a_batch_update(client, db_session):
    """The other key the planning card used to send (#403, #411).

    The Batch Information form had a dropdown of every recipe that emitted
    ``recipe_id`` on change, and this schema has never declared it -- so
    picking a different recipe returned 200 and changed nothing.

    It is refused rather than declared, and that is the point. A batch does not
    point at the recipe it was made from: ``create_batch`` freezes an
    ``is_batch`` copy and points the batch at the copy. Re-pointing
    ``recipe_id`` would orphan that copy -- the bug #411 exists to stop -- and
    leave the batch carrying another recipe's ingredients. The dropdown is now
    a read-only row.
    """
    batch = create_batch(client, db_session)
    other = create_batch(client, db_session, name="Another Recipe")

    response = client.put(
        f"/batches/{batch['id']}", json={"recipe_id": other["recipe_id"]}
    )
    assert response.status_code == 422, response.text
    assert "recipe_id" in response.text

    # And the batch still points where it did.
    assert client.get(f"/batches/{batch['id']}").json()["recipe_id"] == (
        batch["recipe_id"]
    )


def test_status_is_still_refused_with_its_own_sentence(client, db_session):
    """``extra="forbid"`` must not swallow #399's message.

    ``status`` is declared and rejected by a field validator precisely so an
    old client gets a sentence naming the endpoint it should use. If the field
    were simply deleted, ``extra="forbid"`` would answer "extra inputs are not
    permitted" instead, and the caller would be none the wiser.
    """
    batch = create_batch(client, db_session)

    response = client.put(f"/batches/{batch['id']}", json={"status": "brewing"})
    assert response.status_code == 422, response.text
    assert "PUT /batches/{id}/status" in response.text


# --------------------------------------------------------------------------
# the caller inventory
# --------------------------------------------------------------------------
#
# Every key the frontend sends to ``PUT /batches/{id}``, by its source. This is
# the inventory that justified switching ``extra="forbid"`` on, taken on
# 2026-10-21 over `composables/useBatches.ts` and the two components that feed
# its `update()`, plus the one caller that bypasses the composable entirely:
#
#   BatchEditDialog `@save`               batch_name, brewer, batch_size,
#                                         brew_date
#   BatchPlanningPhase applyScaling       batch_size
#   BatchPlanningPhase saveInfo           batch_name, batch_number, brewer,
#                                         brew_date
#   BatchPlanningPhase mash picker        mash_profile_id
#   BatchPlanningPhase source water       source_water_profile_id
#   BatchPlanningPhase target water       target_water_profile_id,
#                                         water_profile_id
#   BatchPlanningPhase fermentation       fermentation_profile_id
#   BatchPlanningPhase equipment          equipment_id
#   BatchPlanningPhase yeast calculator   yeast_calc_settings
#   BatchPlanningPhase style dialog       style_id
#   BatchPlanningPhase notes box          notes
#   useBatches.updateConditioning         conditioning_start_date,
#                                         conditioning_temp_c,
#                                         planned_packaging_date,
#                                         conditioning_notes
#   (clients before 0105)                 taste_notes, taste_rating
#   useBatches.updateBrewVolumes          water_in_volume_l,
#     (BatchBrewVolumesSheet, #457)       pre_boil_volume_l,
#                                         post_boil_volume_l,
#                                         fermenter_volume_l
#   BrewDayWorkflow.vue persistState      brew_day_state
#
# Of the six phase components that declare an `update-batch` emit, only
# `BatchPlanningPhase` ever fires one.
#
# `BrewDayWorkflow.vue` is the exception to "everything goes through
# `useBatches.ts`", and the first sweep missed it (found in review). It PUTs
# with a bare debounced `fetch` on purpose -- going through the parent's update
# handler refetched the whole batch and made the page jump and the pH input
# lose focus on every keystroke. Its one key is declared, so `extra="forbid"`
# does not refuse it; it now checks `response.ok` as well, because an unchecked
# response is how a future 422 there would become the next silent drop.
#
# The other two direct PUTs under `components/batch/` are not this endpoint:
# `BrewDayWorkflow.vue`'s `saveLearnedRamps` is `PUT /equipment/{id}` (and does
# check `res.ok`), and `FermentationTracker.vue` is
# `PUT /fermentation/readings/{id}`.

FRONTEND_KEYS = [
    "batch_name",
    "batch_number",
    "batch_size",
    "brewer",
    "brew_date",
    "equipment_id",
    "mash_profile_id",
    "water_profile_id",
    "source_water_profile_id",
    "target_water_profile_id",
    "fermentation_profile_id",
    "yeast_calc_settings",
    "brew_day_state",
    "notes",
    "conditioning_start_date",
    "conditioning_temp_c",
    "planned_packaging_date",
    "conditioning_notes",
    "taste_notes",
    "taste_rating",
    "water_in_volume_l",
    "pre_boil_volume_l",
    "post_boil_volume_l",
    "fermenter_volume_l",
    "style_id",
]


@pytest.mark.parametrize("key", FRONTEND_KEYS)
def test_every_key_the_frontend_sends_is_declared(key):
    """Declared on the schema, so ``extra="forbid"`` cannot refuse it.

    A unit check on the model rather than a request, so it names the missing
    field directly instead of failing somewhere downstream, and so it costs
    nothing to run for all 25 keys.
    """
    import Database.Schemas as schemas

    assert key in schemas.BatchUpdate.model_fields, (
        "%s is sent to PUT /batches/{id} by the frontend but is not declared "
        "on BatchUpdate, so extra=\"forbid\" now answers 422" % key
    )


def test_the_whole_frontend_payload_is_accepted_at_once(client, db_session):
    """Every key above in one body, which is the thing production has to do.

    The parametrised test proves the fields exist; this proves the endpoint
    takes them together and comes back 200, which also catches a field that
    exists but whose type the frontend's value does not satisfy.

    ``status`` is deliberately absent: it is declared and always refused
    (#399), and the frontend sends it to ``PUT /batches/{id}/status`` instead.
    """
    batch = create_batch(client, db_session)

    response = client.put(
        f"/batches/{batch['id']}",
        json={
            "batch_name": "Renamed",
            "batch_number": 4,
            "batch_size": 21.5,
            "brewer": "Alice",
            "brew_date": datetime(2026, 9, 2, 10, 0, 0).isoformat(),
            "equipment_id": None,
            "mash_profile_id": None,
            "water_profile_id": None,
            "source_water_profile_id": None,
            "target_water_profile_id": None,
            "fermentation_profile_id": None,
            "yeast_calc_settings": {"og": 1.05},
            "brew_day_state": {"stage": "mash"},
            "notes": "Everything at once.",
            "conditioning_start_date": "2026-09-20",
            "conditioning_temp_c": 4.0,
            "planned_packaging_date": "2026-10-01",
            "conditioning_notes": "Cold.",
            "taste_notes": "Good.",
            "taste_rating": 90,
            "water_in_volume_l": 36.0,
            "pre_boil_volume_l": 29.5,
            "post_boil_volume_l": 25.5,
            "fermenter_volume_l": 23.0,
            "style_id": None,
        },
    )
    assert response.status_code == 200, response.text

    fetched = client.get(f"/batches/{batch['id']}").json()
    assert fetched["notes"] == "Everything at once."
    assert fetched["batch_name"] == "Renamed"
    assert fetched["taste_rating"] == 90
