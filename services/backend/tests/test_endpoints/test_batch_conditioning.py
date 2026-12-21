"""The conditioning phase: the four columns, and who may write them.

Design note sections 2.1, 3.2 and 4.3. What these hold down:

- entering conditioning dates the phase **in the server**, inside the
  validated transition, and never overwrites a date that is already there;
- the four fields are readable on the batch and editable through
  ``PUT /batches/{id}``, which since #399 cannot touch ``status``;
- ``planned_packaging_date`` keeps the ``keg_day`` milestone task in step,
  except once the batch has actually been packaged, where the real
  ``packaging_date`` wins;
- nothing defaults to 0 or to today behind the brewer's back.

``0066`` itself is proved against a real PostgreSQL in
``tests/test_migrations/test_t7c_conditioning_postgres.py``; here the schema
comes from ``create_all``, as everywhere else in the SQLite suite.
"""

from datetime import date, datetime

import pytest

import Database.Models as models


def create_batch(client, db_session, status="fermenting", name="Conditioning Recipe"):
    """A batch in ``status``, created through the API like its neighbours do.

    Created *in* the status rather than walked into it, so that the tests about
    the transition can do the walking themselves and the ones that are not
    about the transition do not accidentally depend on it.
    """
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
            "batch_name": "Conditioning Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def keg_day_task(db_session, batch_id):
    return (
        db_session.query(models.BatchTask)
        .filter(
            models.BatchTask.batch_id == batch_id,
            models.BatchTask.milestone_type == "keg_day",
        )
        .one_or_none()
    )


# ---------------------------------------------------------------------------
# the columns exist and start empty
# ---------------------------------------------------------------------------


def test_a_new_batch_has_no_conditioning_record(client, db_session):
    """Empty is ``null``, not 0 and not today.

    The house rule, and the thing ``0066`` guarantees by backfilling nothing:
    every live batch reads "not recorded" the moment this release lands.
    """
    batch = create_batch(client, db_session, status="planning")

    body = client.get(f"/batches/{batch['id']}").json()
    assert body["conditioning_start_date"] is None
    assert body["conditioning_temp_c"] is None
    assert body["planned_packaging_date"] is None
    assert body["conditioning_notes"] is None


# ---------------------------------------------------------------------------
# entering conditioning dates the phase (design note 4.3)
# ---------------------------------------------------------------------------


def test_entering_conditioning_sets_the_start_date_to_today(client, db_session):
    batch = create_batch(client, db_session, status="fermenting")

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "conditioning"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["conditioning_start_date"] == date.today().isoformat()


def test_a_second_transition_does_not_overwrite_the_start_date(client, db_session):
    """The column answers "when did this beer go into conditioning".

    Not "when was this status last set" -- that is what
    ``batch_workflow_history`` is for. A batch moved back to conditioning to
    re-record a packaging run keeps the date it actually started on.
    """
    batch = create_batch(client, db_session, status="fermenting")
    batch_id = batch["id"]

    client.put(f"/batches/{batch_id}/status", json={"status": "conditioning"})
    # An older start date, as the brewer would correct it to.
    client.put(
        f"/batches/{batch_id}",
        json={"conditioning_start_date": "2026-09-20"},
    )

    # Recorded as packaged later (record only), then back to fermenting and
    # on again: two more writes that must not move it.
    packaged = client.post(
        f"/batches/{batch_id}/package",
        json={"packaging_date": "2026-10-21", "package_type": "keg"},
    )
    assert packaged.status_code == 200, packaged.text
    assert packaged.json()["batch"]["conditioning_start_date"] == "2026-09-20"
    for status in ("fermenting", "conditioning"):
        response = client.put(
            f"/batches/{batch_id}/status", json={"status": status}
        )
        assert response.status_code == 200, response.text

    assert response.json()["conditioning_start_date"] == "2026-09-20"


def test_a_refused_transition_writes_no_start_date(client, db_session):
    """Validated first, dated second.

    ``planning -> conditioning`` is not in the transitions map, and a 400 has
    to leave the batch exactly as it was -- including the column this endpoint
    would otherwise have filled in.
    """
    batch = create_batch(client, db_session, status="planning")

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "conditioning"}
    )
    assert response.status_code == 400

    body = client.get(f"/batches/{batch['id']}").json()
    assert body["status"] == "planning"
    assert body["conditioning_start_date"] is None


def test_other_transitions_do_not_date_conditioning(client, db_session):
    """Only arriving in conditioning fills it in."""
    batch = create_batch(client, db_session, status="brewing")

    response = client.put(
        f"/batches/{batch['id']}/status", json={"status": "fermenting"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["conditioning_start_date"] is None


# ---------------------------------------------------------------------------
# editing the record
# ---------------------------------------------------------------------------


def test_the_four_fields_are_editable_and_come_back(client, db_session):
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(
        f"/batches/{batch['id']}",
        json={
            "conditioning_start_date": "2026-10-10",
            "conditioning_temp_c": 2.5,
            "planned_packaging_date": "2026-10-24",
            "conditioning_notes": "Gelatine on the 12th, 10 C.",
        },
    )
    assert response.status_code == 200, response.text

    body = client.get(f"/batches/{batch['id']}").json()
    assert body["conditioning_start_date"] == "2026-10-10"
    assert body["conditioning_temp_c"] == 2.5
    assert body["planned_packaging_date"] == "2026-10-24"
    assert body["conditioning_notes"] == "Gelatine on the 12th, 10 C."


def test_a_non_number_temperature_is_refused_with_a_sentence(client, db_session):
    """What the card's inline error shows.

    The sheet sends a temperature box that holds something non-numeric as
    typed rather than quietly converting it to null, so this 422 is the one the
    brewer actually sees -- and the batch must be untouched behind it.
    """
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(
        f"/batches/{batch['id']}", json={"conditioning_temp_c": "cold"}
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "conditioning_temp_c"

    assert client.get(f"/batches/{batch['id']}").json()["conditioning_temp_c"] is None


def test_clearing_a_field_is_allowed(client, db_session):
    """An explicit null empties the column, rather than being ignored."""
    batch = create_batch(client, db_session, status="conditioning")
    batch_id = batch["id"]

    client.put(f"/batches/{batch_id}", json={"conditioning_temp_c": 2.5})
    response = client.put(f"/batches/{batch_id}", json={"conditioning_temp_c": None})

    assert response.status_code == 200, response.text
    assert response.json()["conditioning_temp_c"] is None


def test_editing_conditioning_still_cannot_set_the_status(client, db_session):
    """#399 holds: the field PUT is fields only, whatever else it carries."""
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(
        f"/batches/{batch['id']}",
        json={"conditioning_temp_c": 2.0, "status": "packaging"},
    )
    assert response.status_code == 422
    assert client.get(f"/batches/{batch['id']}").json()["status"] == "conditioning"


# ---------------------------------------------------------------------------
# planned_packaging_date and the keg_day milestone (design note 4.2 part 3)
# ---------------------------------------------------------------------------


def test_a_planned_date_creates_the_keg_day_milestone(client, db_session):
    batch = create_batch(client, db_session, status="conditioning")

    client.put(
        f"/batches/{batch['id']}", json={"planned_packaging_date": "2026-10-24"}
    )

    task = keg_day_task(db_session, batch["id"])
    assert task is not None
    assert task.is_milestone is True
    assert task.scheduled_date == date(2026, 10, 24)
    # The calendar's own label for this milestone type, so one batch does not
    # read two ways.
    assert task.title == "Package / Keg"


def test_a_planned_date_moves_an_existing_keg_day_milestone(client, db_session):
    """Live's batches 3 and 34 each have one of these already."""
    batch = create_batch(client, db_session, status="conditioning")
    db_session.add(
        models.BatchTask(
            batch_id=batch["id"],
            title="Kegging Day",
            is_milestone=True,
            milestone_type="keg_day",
            scheduled_date=date(2026, 10, 1),
        )
    )
    db_session.commit()

    client.put(
        f"/batches/{batch['id']}", json={"planned_packaging_date": "2026-10-24"}
    )

    task = keg_day_task(db_session, batch["id"])
    # Moved, not duplicated, and its own title is left alone.
    assert task.scheduled_date == date(2026, 10, 24)
    assert task.title == "Kegging Day"


def test_an_edit_that_does_not_mention_the_planned_date_leaves_the_task_alone(
    client, db_session
):
    """The guard that stops the card wiping an existing plan.

    Saving the temperature must not count as "the planned date is now empty".
    """
    batch = create_batch(client, db_session, status="conditioning")
    db_session.add(
        models.BatchTask(
            batch_id=batch["id"],
            title="Kegging Day",
            is_milestone=True,
            milestone_type="keg_day",
            scheduled_date=date(2026, 10, 1),
        )
    )
    db_session.commit()

    client.put(f"/batches/{batch['id']}", json={"conditioning_temp_c": 2.0})

    assert keg_day_task(db_session, batch["id"]).scheduled_date == date(2026, 10, 1)


def test_clearing_the_planned_date_clears_the_milestone_date(client, db_session):
    """Explicitly clearing it does empty the task, without deleting the row.

    The brewer may have written notes on that task or ticked it off, and
    throwing those away is not this endpoint's call -- the same rule
    ``_upsert_milestone`` already applies for packaging.
    """
    batch = create_batch(client, db_session, status="conditioning")
    client.put(
        f"/batches/{batch['id']}", json={"planned_packaging_date": "2026-10-24"}
    )

    client.put(f"/batches/{batch['id']}", json={"planned_packaging_date": None})

    task = keg_day_task(db_session, batch["id"])
    assert task is not None
    assert task.scheduled_date is None


def test_no_planned_date_creates_no_task(client, db_session):
    """No real date, no event, and no empty task invented to hold one."""
    batch = create_batch(client, db_session, status="conditioning")

    client.put(f"/batches/{batch['id']}", json={"planned_packaging_date": None})

    assert keg_day_task(db_session, batch["id"]) is None


def test_a_packaged_batch_keeps_its_real_keg_day_date(client, db_session):
    """An actual ``packaging_date`` always wins.

    Without the ``packaging_date IS NULL`` guard, editing the planned date on a
    batch that has already been packaged would drag its Kegging Day task back
    off the date the beer really went into the keg.
    """
    batch = create_batch(client, db_session, status="conditioning")
    batch_id = batch["id"]

    response = client.post(
        f"/batches/{batch_id}/package",
        json={"packaging_date": "2026-10-20", "package_type": "keg"},
    )
    assert response.status_code == 200, response.text
    assert keg_day_task(db_session, batch_id).scheduled_date == date(2026, 10, 20)

    client.put(f"/batches/{batch_id}", json={"planned_packaging_date": "2026-11-30"})

    # The column records what he had planned; the task still says what happened.
    body = client.get(f"/batches/{batch_id}").json()
    assert body["planned_packaging_date"] == "2026-11-30"
    assert keg_day_task(db_session, batch_id).scheduled_date == date(2026, 10, 20)


# ---------------------------------------------------------------------------
# the values that would poison the row (found in review)
# ---------------------------------------------------------------------------
#
# `conditioning_temp_c` was a bare `Optional[float]`, and pydantic reads the
# JSON strings "nan", "inf" and "1e999" as floats. PostgreSQL's
# `double precision` stores NaN and Infinity happily; Starlette's JSONResponse
# refuses them on the way out. So one such value took down `GET /batches`
# (`List[Batch]`), i.e. the batch list and the calendar, and the card that
# could have corrected it never loaded again.
#
# Measured before the fix: `{"conditioning_temp_c": "inf"}` **committed the
# row and then raised** while serialising the response -- the write that broke
# the app also looked like a server error, and every later read of that row
# raised too.
#
# The sheet sends a non-numeric box as typed on purpose, so this schema is all
# the validation there is.

NOT_FINITE = ["nan", "inf", "-inf", "1e999", "Infinity"]


@pytest.mark.parametrize("value", NOT_FINITE)
def test_a_non_finite_temperature_is_refused(client, db_session, value):
    batch = create_batch(client, db_session, status="conditioning")
    batch_id = batch["id"]
    client.put(f"/batches/{batch_id}", json={"conditioning_temp_c": 2.5})

    response = client.put(
        f"/batches/{batch_id}", json={"conditioning_temp_c": value}
    )

    assert response.status_code == 422, value
    detail = response.json()["detail"]
    assert detail[0]["loc"][-1] == "conditioning_temp_c"
    assert "finite" in detail[0]["msg"]
    # Nothing was written: the refusal happens before the setattr loop.
    assert client.get(f"/batches/{batch_id}").json()["conditioning_temp_c"] == 2.5


@pytest.mark.parametrize("value", [-500.0, 500.0, -10.01, 50.01])
def test_an_out_of_range_temperature_is_refused(client, db_session, value):
    """Finite but impossible, including a Fahrenheit value typed by mistake.

    The same window the packaging temperatures use, from one definition in
    ``Database.enums`` -- 50 C is a warm bottle-conditioning cupboard and
    -10 C is below any cold crash, so anything outside is a unit mix-up.
    """
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(
        f"/batches/{batch['id']}", json={"conditioning_temp_c": value}
    )

    assert response.status_code == 422, value
    assert response.json()["detail"][0]["loc"][-1] == "conditioning_temp_c"
    assert client.get(f"/batches/{batch['id']}").json()["conditioning_temp_c"] is None


@pytest.mark.parametrize("value", [-10.0, 0.0, 2.5, 20.0, 50.0])
def test_the_ordinary_temperatures_are_still_accepted(client, db_session, value):
    """Including 0 C, which is an ordinary cold crash and not "unset"."""
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(
        f"/batches/{batch['id']}", json={"conditioning_temp_c": value}
    )

    assert response.status_code == 200, response.text
    assert response.json()["conditioning_temp_c"] == value


def test_the_batch_list_still_serialises_after_a_refused_temperature(
    client, db_session
):
    """The damage this prevents, asserted end to end.

    `GET /batches` is `List[Batch]`; one unserialisable float in one row broke
    the list, the calendar and that batch's own page at once.
    """
    batch = create_batch(client, db_session, status="conditioning")

    for value in NOT_FINITE:
        assert (
            client.put(
                f"/batches/{batch['id']}", json={"conditioning_temp_c": value}
            ).status_code
            == 422
        )

    assert client.get("/batches").status_code == 200
    assert client.get(f"/batches/{batch['id']}").status_code == 200


# ---------------------------------------------------------------------------
# the same hole, everywhere else on the batch write schemas
# ---------------------------------------------------------------------------
#
# `allow_inf_nan=False` is set on the model, not on the one field that
# prompted it, because the hole is "a bare float on a batch write schema" --
# `batch_size` had it too, since long before this release.


@pytest.mark.parametrize("value", NOT_FINITE)
def test_a_non_finite_batch_size_is_refused_on_update(client, db_session, value):
    batch = create_batch(client, db_session, status="conditioning")

    response = client.put(f"/batches/{batch['id']}", json={"batch_size": value})

    assert response.status_code == 422, value
    assert response.json()["detail"][0]["loc"][-1] == "batch_size"
    assert client.get(f"/batches/{batch['id']}").json()["batch_size"] == 20.0


@pytest.mark.parametrize("value", NOT_FINITE)
def test_a_non_finite_batch_size_is_refused_on_create(client, db_session, value):
    """``BatchCreate`` inherits the same guard from ``BatchBase``."""
    existing = create_batch(client, db_session, status="planning")

    response = client.post(
        "/batches",
        json={
            "recipe_id": existing["recipe_id"],
            "batch_name": "Not finite",
            "batch_number": 99,
            "batch_size": value,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": "planning",
        },
    )

    assert response.status_code == 422, value
    assert response.json()["detail"][0]["loc"][-1] == "batch_size"
