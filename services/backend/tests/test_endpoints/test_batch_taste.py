"""The complete phase: the tasting record, and what a rating may be.

Design note sections 2.4, 3.2 and 4.3. What these hold down:

- ``taste_notes`` and ``taste_rating`` are readable on the batch and editable
  through ``PUT /batches/{id}``, which since #399 cannot touch ``status``;
- the rating is **out of 100** and **1 is the floor**: a 0 is a 422, because
  "unrated" has exactly one representation and it is NULL;
- a refused rating leaves the stored value alone, and leaves the batch list
  serialisable -- the failure mode release 10 fixed for
  ``conditioning_temp_c``;
- the tasting record is editable on an ``archived`` batch. 28 of live's 34
  batches are archived and 8 of the 10 with a tasting note are among them, so
  "I drank a 2021 bottle today and want to write that down" has to work on a
  batch the status machine will never move again;
- ``complete -> archived`` still goes through the validated status endpoint and
  still writes a history row, and archiving does not disturb the record.

``0067``/``0068`` themselves are proved against a real PostgreSQL in
``tests/test_migrations/test_t7d_taste_postgres.py`` -- including the CHECK,
which the migration only creates there. Here the schema comes from
``create_all``, as everywhere else in the SQLite suite.
"""

from datetime import date, datetime

import pytest

import Database.Models as models


def create_batch(client, db_session, status="conditioning", name="Taste Recipe"):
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
            "batch_name": "Taste Batch",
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
# reading
# --------------------------------------------------------------------------


def test_a_new_batch_has_no_tasting_record(client, db_session):
    """Null, not 0 and not an empty string -- the card reads "not recorded"."""
    batch = create_batch(client, db_session)

    assert batch["taste_notes"] is None
    assert batch["taste_rating"] is None

    fetched = client.get(f"/batches/{batch['id']}").json()
    assert fetched["taste_notes"] is None
    assert fetched["taste_rating"] is None


def test_the_tasting_record_is_on_the_batch_list_too(client, db_session):
    """``GET /batches`` is what the batch list and the dashboard read."""
    batch = create_batch(client, db_session)
    client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": "Clean and dry.", "taste_rating": 88},
    )

    listed = client.get("/batches").json()
    row = next(b for b in listed if b["id"] == batch["id"])
    assert row["taste_notes"] == "Clean and dry."
    assert row["taste_rating"] == 88


# --------------------------------------------------------------------------
# writing
# --------------------------------------------------------------------------


def test_both_fields_are_editable_and_come_back(client, db_session):
    batch = create_batch(client, db_session, status="complete")

    response = client.put(
        f"/batches/{batch['id']}",
        json={
            "taste_notes": "Grapefruit on the nose, dry finish.",
            "taste_rating": 81,
        },
    )
    assert response.status_code == 200, response.text

    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_notes"] == "Grapefruit on the nose, dry finish."
    assert stored["taste_rating"] == 81


def test_a_note_without_a_rating_is_fine(client, db_session):
    """2 of live's 10 notes have no rating (ids 13 and 22). Not a validation error.

    Nothing in the complete phase is coupled the way packaging's date and
    status are, which is why this is a plain field PUT and not a named endpoint
    (design note 4.3).
    """
    batch = create_batch(client, db_session, status="complete")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": "Contaminated, whole batch down the drain."},
    )
    assert response.status_code == 200, response.text

    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_notes"].startswith("Contaminated")
    assert stored["taste_rating"] is None


def test_a_rating_without_a_note_is_fine(client, db_session):
    batch = create_batch(client, db_session, status="complete")

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": 100})
    assert response.status_code == 200, response.text

    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == 100


def test_clearing_the_record_is_allowed(client, db_session):
    """An explicit null is how the sheet says "I want this blank again"."""
    batch = create_batch(client, db_session, status="complete")
    client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": "Mistake", "taste_rating": 50},
    )

    response = client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": None, "taste_rating": None},
    )
    assert response.status_code == 200, response.text

    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_notes"] is None
    assert stored["taste_rating"] is None


def test_the_tasting_record_is_editable_on_an_archived_batch(client, db_session):
    """28 of live's 34 batches are archived, and 8 of them carry a tasting note.

    ``archived`` is terminal for the *status machine* -- nothing moves a batch
    out of it. That is not the same as the record being frozen: drinking a
    bottle of a 2021 beer and writing down what it tasted like is exactly the
    thing this phase is for, and it happens years after the batch was archived.
    """
    batch = create_batch(client, db_session, status="archived")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": "Opened the last bottle in 2026. Still good.",
              "taste_rating": 77},
    )
    assert response.status_code == 200, response.text

    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_rating"] == 77
    assert stored["status"] == "archived"


def test_editing_the_tasting_record_still_cannot_set_the_status(client, db_session):
    """#399's rule, which this phase's edits go through like every other."""
    batch = create_batch(client, db_session, status="complete")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"taste_rating": 90, "status": "archived"},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "status"
    assert "PUT /batches/{id}/status" in detail[0]["msg"]
    # And nothing was written, not even the valid half of the payload.
    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_rating"] is None
    assert stored["status"] == "complete"


# --------------------------------------------------------------------------
# what a rating may be
# --------------------------------------------------------------------------
#
# The scale is 0-100 because that is what Brewfather stored and what the
# original install's ratings are on. The *floor* is 1, and that is the decision worth
# testing: on a 0-100 scale a stored 0 cannot be told apart from "never rated",
# and the house rule is that a missing value is never shown as 0. So NULL is
# the one representation of unrated, and a 0 arriving from a client is a 422
# rather than a silent second representation.
#
# This bound is also the only validation there is. The taste sheet sends the
# box as typed rather than clamping it, deliberately, as the conditioning
# sheet does -- so whatever this schema accepts is what gets stored.


@pytest.mark.parametrize("value", [1, 3, 21, 50, 81, 100])
def test_a_rating_in_range_is_accepted(client, db_session, value):
    """Including the two ends, and the three odd ones live actually holds."""
    batch = create_batch(client, db_session, status="complete")

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == value


@pytest.mark.parametrize("value", [0, -1, 101, 1000])
def test_a_rating_outside_1_to_100_is_refused_with_the_input_kept(
    client, db_session, value
):
    batch = create_batch(client, db_session, status="complete")
    client.put(f"/batches/{batch['id']}", json={"taste_rating": 81})

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 422, value
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "taste_rating"
    # The refusal happens before the setattr loop, so the stored rating is the
    # one that was already there -- the sheet shows the sentence and keeps what
    # the brewer typed.
    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == 81


# ``nan`` and the infinities: the batch-list-killer release 10 closed for
# ``conditioning_temp_c``. A rating is an ``int`` field, so
# pydantic refuses these on the type before the bounds are consulted -- but the
# *reason* they must be refused is the same one, and it is worth a test rather
# than a note: PostgreSQL would store NaN in a float column, and one such value
# takes down every endpoint that serialises the row.
NOT_A_RATING = ["nan", "inf", "-inf", "1e999", "Infinity", "", "excellent"]


@pytest.mark.parametrize("value", NOT_A_RATING)
def test_a_non_numeric_rating_is_refused(client, db_session, value):
    batch = create_batch(client, db_session, status="complete")
    client.put(f"/batches/{batch['id']}", json={"taste_rating": 81})

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 422, value
    assert response.json()["detail"][0]["loc"][-1] == "taste_rating"
    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == 81


@pytest.mark.parametrize("value", [True, False])
def test_a_boolean_rating_is_refused(client, db_session, value):
    """A rating is not a flag (found in review).

    ``True`` is an ``int`` in Python and pydantic's lax mode coerces it, so
    before the guard ``{"taste_rating": true}`` returned **200 and stored a
    rating of 1 out of 100** -- inside the CHECK, inside the schema's bounds,
    and indistinguishable on the card from a judgement somebody made. The
    bounds cannot catch it, because 1 is a legal rating.

    ``false`` is refused too, and for the better reason: it would have been 0,
    which the CHECK does block -- so it was a 500-shaped IntegrityError
    waiting rather than a 422. Both go through the same door now.
    """
    batch = create_batch(client, db_session, status="complete")
    client.put(f"/batches/{batch['id']}", json={"taste_rating": 81})

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 422, value
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "taste_rating"
    assert "not true or false" in detail[0]["msg"]
    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == 81


@pytest.mark.parametrize("value,stored", [("50", 50), (50.0, 50), (81.0, 81)])
def test_a_numeric_string_or_an_integral_float_is_accepted(
    client, db_session, value, stored
):
    """The two shapes the bool guard deliberately does **not** refuse.

    Both are unambiguously a number rather than a type confusion, and both are
    what the sibling fields on this model (``conditioning_temp_c``,
    ``batch_size``) already accept -- a rule that holds for one field and not
    its neighbours is how two validations drift apart.

    The taste sheet never sends either: ``ratingPayload()`` sends a JSON number
    whenever the box parses, and only non-numeric text goes as a string, which
    is a 422 anyway. These are pinned so that tightening the field to strict
    later is a deliberate act with a failing test in front of it, rather than
    a silent change to what an API client may send.
    """
    batch = create_batch(client, db_session, status="complete")

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch['id']}").json()["taste_rating"] == stored


@pytest.mark.parametrize("value", [4.5, 81.2, "81.5"])
def test_a_fractional_rating_is_refused_rather_than_rounded(
    client, db_session, value
):
    """``SMALLINT`` could not hold it, and rounding would invent precision.

    A 422 with a sentence beats silently storing 81 for someone who typed 81.5
    and then showing them a number they did not choose.
    """
    batch = create_batch(client, db_session, status="complete")

    response = client.put(f"/batches/{batch['id']}", json={"taste_rating": value})

    assert response.status_code == 422, value
    assert response.json()["detail"][0]["loc"][-1] == "taste_rating"


def test_the_batch_list_still_serialises_after_a_refused_rating(client, db_session):
    """The failure this bound exists to prevent, asserted end to end.

    ``GET /batches`` is ``List[Batch]``, so a single unserialisable value in a
    single column takes down the batch list, the dashboard and the calendar at
    once -- and the card that could correct it never loads. The only way back
    is SQL. Release 10 measured exactly that for ``conditioning_temp_c``.
    """
    batch = create_batch(client, db_session, status="complete")

    for value in ("nan", 0, 101):
        assert (
            client.put(
                f"/batches/{batch['id']}", json={"taste_rating": value}
            ).status_code
            == 422
        )

    listed = client.get("/batches")
    assert listed.status_code == 200, listed.text
    row = next(b for b in listed.json() if b["id"] == batch["id"])
    assert row["taste_rating"] is None


# --------------------------------------------------------------------------
# archiving
# --------------------------------------------------------------------------


def test_archiving_goes_through_the_status_endpoint_and_writes_history(
    client, db_session
):
    """The confirmed archive's one server call, and the row it leaves behind.

    ``complete -> archived`` was already a valid transition and the button was
    already wired, and it had been used **zero times** in the app's life. The
    confirmation step T7d adds is client-side; the contract here is unchanged
    and this test is what says so.
    """
    batch = create_batch(client, db_session, status="complete")
    client.put(
        f"/batches/{batch['id']}",
        json={"taste_notes": "Best IPA ever.", "taste_rating": 100},
    )

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "archived"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "archived"

    history = client.get(f"/batches/{batch['id']}/workflow").json()
    archived = [h for h in history if h["to_status"] == "archived"]
    assert len(archived) == 1
    assert archived[0]["from_status"] == "complete"

    # The tasting record is untouched by the transition.
    stored = client.get(f"/batches/{batch['id']}").json()
    assert stored["taste_notes"] == "Best IPA ever."
    assert stored["taste_rating"] == 100


def test_marking_complete_from_conditioning_writes_history(client, db_session):
    """The other half of design note 4.3's last two rows.

    Nothing more than the packaging record is required to mark a batch
    complete (#640) -- the warning about a ready-to-drink date still in the
    future is a sentence on the card, not a block, because the brewer is standing
    next to a fermenter with wet hands and a refused transition is worse than
    a record with a gap.
    """
    batch = create_batch(client, db_session, status="conditioning")
    # Set through the session: `ready_to_drink_date` is a packaging field, and
    # `BatchUpdate` deliberately does not accept those -- they are written by
    # `POST /batches/{id}/package` so that a date and a status cannot be
    # half-applied (#399).
    db_batch = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch["id"])
        .one()
    )
    db_batch.ready_to_drink_date = date(2099, 1, 1)
    db_batch.packaging_date = date(2026, 10, 21)
    db_session.commit()

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "complete"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "complete"
    history = client.get(f"/batches/{batch['id']}/workflow").json()
    assert [h for h in history if h["to_status"] == "complete"]
