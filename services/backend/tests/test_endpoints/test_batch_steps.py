"""``/batches/{id}/steps``: the process steps a batch records as done (``0100``).

What these hold down (``modules/batch_steps``, docs/beverage-types.md):

- a step is one of the batch's type's, and a key of another type's is a 422
  that names the ones it may be;
- a step is recorded once: the first request is a 201 and a later one for the
  same step changes that record and is a 200, keeping what it does not send;
- a step with a wait has a Brew Schedule task on the day the wait ends --
  made, moved and removed with the record, and left alone once ticked off;
- a recorded step has a note on the fermentation timeline -- written, moved
  and removed with the record, never written again once the brewer deleted
  it, and never for the pitch;
- entering fermenting takes the pitch time from the recorded pitch step;
- a batch's own fermentable rows can say their stage, and nothing copies one
  into them.

That a viewer reads the list and is refused every write is in
``tests/test_authz_viewer_reads.py``, which sweeps every route of the router.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules import batch_steps, beverage_types

CIDER = {"name": "Dry Cider", "version": 1, "batch_size": 20.0, "beverage_type": "cider"}
BEER = {"name": "Pale Ale", "version": 1, "type": "All Grain", "batch_size": 20.0}
BATCH = {
    "batch_name": "Steps Batch",
    "batch_number": 1,
    "batch_size": 20.0,
    "brewer": "Tester",
    "brew_date": "2026-12-21T10:00:00Z",
}

DONE = datetime(2026, 12, 21, 18, 30, tzinfo=timezone.utc)


def make_batch(client, recipe=CIDER, **fields):
    response = client.post("/recipes", json=recipe)
    assert response.status_code == 201, response.text
    response = client.post(
        "/batches", json={**BATCH, "recipe_id": response.json()["id"], **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


def record(client, batch_id, expect=(200, 201), **body):
    response = client.post(f"/batches/{batch_id}/steps", json=body)
    assert response.status_code in expect, response.text
    return response.json()


def steps(client, batch_id):
    response = client.get(f"/batches/{batch_id}/steps")
    assert response.status_code == 200, response.text
    return response.json()


def tasks(client, batch_id):
    response = client.get(f"/batches/{batch_id}/tasks")
    assert response.status_code == 200, response.text
    return response.json()


def notes(client, batch_id, prefix=batch_steps.STEP_NOTE_PREFIX):
    response = client.get(f"/batches/{batch_id}/annotations")
    assert response.status_code == 200, response.text
    return [
        note for note in response.json() if (note["system_key"] or "").startswith(prefix)
    ]


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def set_status(client, batch_id, status):
    response = client.put(f"/batches/{batch_id}/status", json={"status": status})
    assert response.status_code == 200, response.text
    return response.json()


# --- the list ----------------------------------------------------------------


def test_a_new_batch_has_recorded_no_step(client):
    batch = make_batch(client)
    assert steps(client, batch["id"]) == []


def test_an_unknown_batch_is_a_404_on_every_route(client):
    assert client.get("/batches/999/steps").status_code == 404
    assert (
        client.post("/batches/999/steps", json={"step_key": "pitch"}).status_code == 404
    )
    assert client.delete("/batches/999/steps/1").status_code == 404


def test_the_list_is_oldest_first(client):
    batch = make_batch(client)
    record(client, batch["id"], step_key="pitch", done_at="2026-12-22T19:00:00Z")
    record(client, batch["id"], step_key="prepare_must", done_at="2026-12-21T17:00:00Z")
    record(client, batch["id"], step_key="treat_must", done_at="2026-12-21T18:30:00Z")

    assert [step["step_key"] for step in steps(client, batch["id"])] == [
        "prepare_must", "treat_must", "pitch",
    ]


# --- recording ---------------------------------------------------------------


def test_recording_a_step_answers_201_with_the_whole_record(client):
    batch = make_batch(client)

    response = client.post(
        f"/batches/{batch['id']}/steps",
        json={
            "step_key": "prepare_must",
            "done_at": DONE.isoformat(),
            "volume_before_l": 20.5,
            "gravity_before": 1.048,
            "gravity_after": 1.062,
            "notes": "1 kg of sugar stirred in",
        },
    )

    assert response.status_code == 201, response.text
    step = response.json()
    assert set(step) == {
        "id", "batch_id", "step_key", "done_at", "wait_hours", "wait_until",
        "volume_before_l", "gravity_before", "gravity_after", "notes", "task_id",
        "created_at", "updated_at",
    }
    assert step["batch_id"] == batch["id"]
    assert step["step_key"] == "prepare_must"
    assert when(step["done_at"]) == DONE
    assert step["volume_before_l"] == 20.5
    assert step["gravity_before"] == 1.048
    assert step["gravity_after"] == 1.062
    assert step["notes"] == "1 kg of sugar stirred in"
    # The step has no wait of its own, so none, and no task for one.
    assert step["wait_hours"] is None
    assert step["wait_until"] is None
    assert step["task_id"] is None
    assert steps(client, batch["id"]) == [step]


def test_a_step_without_a_time_was_done_now(client):
    batch = make_batch(client)
    before = datetime.now(timezone.utc)

    step = record(client, batch["id"], step_key="prepare_must")

    done_at = when(step["done_at"])
    assert done_at.tzinfo is not None
    assert before - timedelta(seconds=5) <= done_at <= datetime.now(timezone.utc)


def test_a_step_with_a_wait_of_its_own_gets_it_when_none_is_named(client):
    batch = make_batch(client)

    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    assert step["wait_hours"] == 24
    assert when(step["wait_until"]) == DONE + timedelta(hours=24)
    assert step["task_id"] is not None


@pytest.mark.parametrize("wait", [0, None])
def test_a_wait_named_as_nothing_is_no_wait(client, wait):
    batch = make_batch(client)

    step = record(
        client, batch["id"], step_key="treat_must", done_at=DONE.isoformat(),
        wait_hours=wait,
    )

    assert step["wait_hours"] == wait
    assert step["wait_until"] is None
    assert step["task_id"] is None
    assert tasks(client, batch["id"]) == []


def test_a_wait_of_its_own_length_is_kept(client):
    batch = make_batch(client)

    step = record(
        client, batch["id"], step_key="treat_must", done_at=DONE.isoformat(),
        wait_hours=36,
    )

    assert step["wait_hours"] == 36
    assert when(step["wait_until"]) == DONE + timedelta(hours=36)


def test_recording_a_step_again_changes_its_record_and_answers_200(client):
    batch = make_batch(client)
    first = record(
        client, batch["id"], expect=(201,), step_key="treat_must",
        done_at=DONE.isoformat(), gravity_before=1.050, notes="Half a tablet short",
    )

    response = client.post(
        f"/batches/{batch['id']}/steps",
        json={"step_key": "treat_must", "done_at": "2026-12-21T20:00:00Z", "notes": None},
    )

    assert response.status_code == 200, response.text
    second = response.json()
    assert second["id"] == first["id"]
    assert when(second["done_at"]) == datetime(2026, 12, 21, 20, tzinfo=timezone.utc)
    # Sent as null: cleared. Not sent: kept, the wait included.
    assert second["notes"] is None
    assert second["gravity_before"] == 1.050
    assert second["wait_hours"] == 24
    assert when(second["wait_until"]) == datetime(2026, 12, 22, 20, tzinfo=timezone.utc)
    assert [step["id"] for step in steps(client, batch["id"])] == [first["id"]]


def test_a_key_of_no_step_is_a_422_that_names_the_steps(client):
    batch = make_batch(client)

    response = client.post(f"/batches/{batch['id']}/steps", json={"step_key": "mashing"})

    assert response.status_code == 422
    detail = response.json()["detail"]
    for key in beverage_types.step_keys("cider"):
        assert key in detail
    assert "mashing" in detail
    assert steps(client, batch["id"]) == []


def test_a_beer_batch_records_its_own_steps_and_refuses_a_cider_s(client):
    batch = make_batch(client, BEER)
    assert batch["beverage_type"] == "beer"

    for key in beverage_types.step_keys("beer"):
        record(client, batch["id"], expect=(201,), step_key=key)
    response = client.post(
        f"/batches/{batch['id']}/steps", json={"step_key": "treat_must"}
    )

    assert response.status_code == 422
    for key in beverage_types.step_keys("beer"):
        assert key in response.json()["detail"]
    assert len(steps(client, batch["id"])) == len(beverage_types.step_keys("beer"))
    # No beer step has a wait, so none made a task.
    assert tasks(client, batch["id"]) == []


def test_a_key_the_schema_does_not_declare_is_refused(client):
    batch = make_batch(client)

    response = client.post(
        f"/batches/{batch['id']}/steps",
        json={"step_key": "pitch", "temperature_c": 18},
    )

    assert response.status_code == 422
    assert "temperature_c" in response.text
    assert steps(client, batch["id"]) == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("wait_hours", -1),
        ("wait_hours", 721),
        ("wait_hours", True),
        ("volume_before_l", -0.5),
        ("gravity_before", 2.0),
        ("gravity_after", 0.5),
        ("notes", "x" * 2001),
        ("step_key", ""),
        ("done_at", "yesterday"),
        ("wait_ends_on", "soon"),
    ],
)
def test_a_value_out_of_bounds_is_refused(client, field, value):
    batch = make_batch(client)

    response = client.post(
        f"/batches/{batch['id']}/steps", json={"step_key": "treat_must", field: value}
    )

    assert response.status_code == 422, response.text
    assert field in response.text
    assert steps(client, batch["id"]) == []


def test_a_cider_s_final_gravity_may_be_under_one(client):
    batch = make_batch(client)

    step = record(
        client, batch["id"], step_key="stabilise", gravity_before=0.998, wait_hours=0
    )

    assert step["gravity_before"] == 0.998


# --- undoing -----------------------------------------------------------------


def test_deleting_a_record_answers_204_and_it_is_gone(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="prepare_must")

    response = client.delete(f"/batches/{batch['id']}/steps/{step['id']}")

    assert response.status_code == 204
    assert steps(client, batch["id"]) == []
    assert client.delete(f"/batches/{batch['id']}/steps/{step['id']}").status_code == 404


def test_another_batch_s_record_is_a_404(client):
    batch = make_batch(client)
    other = make_batch(client, {**CIDER, "name": "Other Cider"}, batch_name="Other")
    step = record(client, batch["id"], step_key="prepare_must")

    response = client.delete(f"/batches/{other['id']}/steps/{step['id']}")

    assert response.status_code == 404
    assert len(steps(client, batch["id"])) == 1


def test_a_step_can_be_recorded_again_after_it_was_undone(client):
    batch = make_batch(client)
    first = record(client, batch["id"], step_key="treat_must")
    client.delete(f"/batches/{batch['id']}/steps/{first['id']}")

    second = record(client, batch["id"], expect=(201,), step_key="treat_must")

    assert steps(client, batch["id"]) == [second]
    assert len(tasks(client, batch["id"])) == 1
    assert len(notes(client, batch["id"])) == 1


def test_deleting_the_batch_deletes_its_records(client, db_session):
    batch = make_batch(client)
    record(client, batch["id"], step_key="prepare_must")
    record(client, batch["id"], step_key="treat_must")
    assert db_session.query(models.BatchStep).count() == 2

    response = client.delete(f"/batches/{batch['id']}")

    assert response.status_code in (200, 204), response.text
    db_session.expire_all()
    assert db_session.query(models.BatchStep).count() == 0
    assert db_session.query(models.BatchTask).count() == 0


# --- the task for a wait -----------------------------------------------------


def test_a_wait_makes_a_task_on_the_day_it_ends(client):
    batch = make_batch(client)

    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    (task,) = tasks(client, batch["id"])
    assert task["id"] == step["task_id"]
    assert task["title"] == "Campden wait over: pitch the yeast"
    assert task["scheduled_date"] == "2026-12-22"
    assert task["is_milestone"] is False
    assert task["milestone_type"] is None
    assert task["completed_at"] is None


def test_the_stabiliser_s_wait_has_its_own_title(client):
    batch = make_batch(client)

    record(client, batch["id"], step_key="stabilise", done_at=DONE.isoformat())

    (task,) = tasks(client, batch["id"])
    assert task["title"] == "Stabiliser wait over: back-sweeten or package"


def test_a_wait_on_a_step_with_none_of_its_own_still_gets_a_task(client):
    batch = make_batch(client)

    record(
        client, batch["id"], step_key="prepare_must", done_at=DONE.isoformat(),
        wait_hours=2,
    )

    (task,) = tasks(client, batch["id"])
    assert task["title"] == "Prepare must: wait over"
    assert task["scheduled_date"] == "2026-12-21"


def test_recording_again_moves_the_task_and_makes_no_second_one(client):
    batch = make_batch(client)
    first = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    second = record(
        client, batch["id"], expect=(200,), step_key="treat_must", wait_hours=48
    )

    (task,) = tasks(client, batch["id"])
    assert task["id"] == first["task_id"] == second["task_id"]
    assert task["scheduled_date"] == "2026-12-23"


def test_a_wait_taken_away_deletes_its_task(client):
    batch = make_batch(client)
    record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    step = record(client, batch["id"], step_key="treat_must", wait_hours=0)

    assert step["task_id"] is None
    assert step["wait_until"] is None
    assert tasks(client, batch["id"]) == []


def test_deleting_the_record_deletes_its_task(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    client.delete(f"/batches/{batch['id']}/steps/{step['id']}")

    assert tasks(client, batch["id"]) == []


def _tick_off(client, batch_id, task_id):
    response = client.patch(
        f"/batches/{batch_id}/tasks/{task_id}",
        json={"completed_at": "2026-12-22T19:00:00Z"},
    )
    assert response.status_code == 200, response.text


def test_a_task_ticked_off_is_left_when_the_wait_is_taken_away(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())
    _tick_off(client, batch["id"], step["task_id"])

    after = record(client, batch["id"], step_key="treat_must", wait_hours=None)

    assert after["task_id"] is None
    (task,) = tasks(client, batch["id"])
    assert task["id"] == step["task_id"]
    assert task["completed_at"] is not None
    assert task["scheduled_date"] == "2026-12-22"


def test_a_task_ticked_off_is_left_when_the_record_is_deleted(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())
    _tick_off(client, batch["id"], step["task_id"])

    response = client.delete(f"/batches/{batch['id']}/steps/{step['id']}")

    assert response.status_code == 204
    (task,) = tasks(client, batch["id"])
    assert task["id"] == step["task_id"]
    assert task["completed_at"] is not None


def test_a_task_the_brewer_deleted_is_made_again_by_the_next_record(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())

    response = client.delete(f"/batches/{batch['id']}/tasks/{step['task_id']}")
    assert response.status_code == 204
    (listed,) = steps(client, batch["id"])
    assert listed["task_id"] is None
    assert listed["wait_hours"] == 24

    again = record(client, batch["id"], expect=(200,), step_key="treat_must")

    (task,) = tasks(client, batch["id"])
    assert again["task_id"] == task["id"]
    assert task["title"] == "Campden wait over: pitch the yeast"
    assert task["completed_at"] is None


@pytest.mark.parametrize(
    "brewer_day,expected",
    [
        # 23:30 UTC + 24 h is the 22nd in UTC and already the 23rd in Bratislava.
        ("2026-12-23", "2026-12-23"),
        ("2026-12-21", "2026-12-21"),
        (None, "2026-12-22"),
        # More than a day off the server's: a wrong clock.
        ("2026-12-25", "2026-12-22"),
        ("2026-12-01", "2026-12-22"),
    ],
)
def test_the_task_s_day_is_the_brewer_s_when_it_is_within_a_day(
    client, brewer_day, expected
):
    batch = make_batch(client)
    body = {"step_key": "treat_must", "done_at": "2026-12-21T23:30:00Z"}
    if brewer_day is not None:
        body["wait_ends_on"] = brewer_day

    record(client, batch["id"], **body)

    (task,) = tasks(client, batch["id"])
    assert task["scheduled_date"] == expected


def test_wait_day_is_the_rule_on_its_own():
    ends = datetime(2026, 12, 22, 23, 30, tzinfo=timezone.utc)
    assert batch_steps.wait_day(ends, None) == date(2026, 12, 22)
    assert batch_steps.wait_day(ends, date(2026, 12, 23)) == date(2026, 12, 23)
    assert batch_steps.wait_day(ends, date(2026, 12, 24)) == date(2026, 12, 22)
    # A time in another zone is judged by its instant.
    local = datetime(2026, 12, 23, 0, 30, tzinfo=timezone(timedelta(hours=1)))
    assert batch_steps.wait_day(local, None) == date(2026, 12, 22)


# --- the note on the timeline ------------------------------------------------


def test_a_recorded_step_has_a_note_on_the_timeline(client):
    batch = make_batch(client)

    record(
        client, batch["id"], step_key="treat_must", done_at=DONE.isoformat(),
        notes="4 Campden tablets",
    )

    (note,) = notes(client, batch["id"])
    assert note["system_key"] == "step:treat_must"
    assert note["kind"] == "auto"
    assert note["source"] == "system"
    assert note["title"] == "Treat must"
    assert note["body"] == "4 Campden tablets"
    assert when(note["starts_at"]) == DONE
    assert when(note["ends_at"]) == DONE + timedelta(hours=24)


def test_a_step_without_a_wait_is_a_moment_with_no_text(client):
    batch = make_batch(client)

    record(client, batch["id"], step_key="prepare_must", done_at=DONE.isoformat())

    (note,) = notes(client, batch["id"])
    assert note["title"] == "Prepare must"
    assert note["body"] is None
    assert note["ends_at"] is None


def test_recording_again_moves_the_note(client):
    batch = make_batch(client)
    record(
        client, batch["id"], step_key="treat_must", done_at=DONE.isoformat(),
        notes="4 tablets",
    )
    (first,) = notes(client, batch["id"])

    record(
        client, batch["id"], step_key="treat_must", done_at="2026-12-21T20:00:00Z",
        wait_hours=0, notes="5 tablets",
    )

    (note,) = notes(client, batch["id"])
    assert note["id"] == first["id"]
    assert when(note["starts_at"]) == datetime(2026, 12, 21, 20, tzinfo=timezone.utc)
    assert note["ends_at"] is None
    assert note["body"] == "5 tablets"


def test_a_text_the_brewer_wrote_on_the_note_is_kept(client):
    batch = make_batch(client)
    record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat(), notes="A")
    (note,) = notes(client, batch["id"])
    response = client.put(
        f"/batches/{batch['id']}/annotations/{note['id']}",
        json={"body": "Smelled of sulphur for an hour"},
    )
    assert response.status_code == 200, response.text

    record(
        client, batch["id"], step_key="treat_must", done_at="2026-12-21T20:00:00Z",
        notes="B",
    )

    (after,) = notes(client, batch["id"])
    assert after["body"] == "Smelled of sulphur for an hour"
    assert when(after["starts_at"]) == datetime(2026, 12, 21, 20, tzinfo=timezone.utc)


def test_deleting_the_record_removes_its_note(client):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())
    record(client, batch["id"], step_key="prepare_must", done_at=DONE.isoformat())

    client.delete(f"/batches/{batch['id']}/steps/{step['id']}")

    assert [note["system_key"] for note in notes(client, batch["id"])] == [
        "step:prepare_must"
    ]


def test_a_note_the_brewer_deleted_is_not_written_again(client, db_session):
    batch = make_batch(client)
    step = record(client, batch["id"], step_key="treat_must", done_at=DONE.isoformat())
    (note,) = notes(client, batch["id"])
    response = client.delete(f"/batches/{batch['id']}/annotations/{note['id']}")
    assert response.status_code == 204

    # Recorded again, undone, and recorded afresh: still no note.
    record(client, batch["id"], step_key="treat_must", done_at="2026-12-21T20:00:00Z")
    assert notes(client, batch["id"]) == []
    client.delete(f"/batches/{batch['id']}/steps/{step['id']}")
    record(client, batch["id"], expect=(201,), step_key="treat_must")

    assert notes(client, batch["id"]) == []
    kept = (
        db_session.query(models.BatchAnnotation)
        .filter(models.BatchAnnotation.system_key == "step:treat_must")
        .one()
    )
    assert kept.dismissed is True
    # Where it was when the brewer deleted it: nothing moved it afterwards.
    assert kept.starts_at == DONE


def test_the_pitch_step_writes_no_note_of_its_own(client):
    batch = make_batch(client)

    step = record(client, batch["id"], step_key="pitch", done_at=DONE.isoformat())

    assert notes(client, batch["id"]) == []
    assert step["task_id"] is None
    # Nor does undoing it look for one.
    assert client.delete(f"/batches/{batch['id']}/steps/{step['id']}").status_code == 204


# --- the pitch time ----------------------------------------------------------


def test_entering_fermenting_takes_the_pitch_time_from_the_pitch_step(client):
    batch = make_batch(client)
    set_status(client, batch["id"], "brewing")
    pitched = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=8)
    record(client, batch["id"], step_key="pitch", done_at=pitched.isoformat())

    after = set_status(client, batch["id"], "fermenting")

    assert when(after["fermentation_started_at"]) == pitched
    # And the timeline's pitch note sits there too.
    (pitch,) = notes(client, batch["id"], prefix="pitch")
    assert when(pitch["starts_at"]) == pitched


def test_a_pitch_still_to_come_is_not_when_fermentation_started(client):
    batch = make_batch(client)
    set_status(client, batch["id"], "brewing")
    later = datetime.now(timezone.utc) + timedelta(hours=6)
    record(client, batch["id"], step_key="pitch", done_at=later.isoformat())
    before = datetime.now(timezone.utc)

    after = set_status(client, batch["id"], "fermenting")

    started = when(after["fermentation_started_at"])
    assert before - timedelta(seconds=5) <= started <= datetime.now(timezone.utc)


def test_a_cider_with_no_pitch_step_recorded_starts_now(client):
    batch = make_batch(client)
    set_status(client, batch["id"], "brewing")
    record(client, batch["id"], step_key="prepare_must", done_at=DONE.isoformat())
    before = datetime.now(timezone.utc)

    after = set_status(client, batch["id"], "fermenting")

    started = when(after["fermentation_started_at"])
    assert before - timedelta(seconds=5) <= started <= datetime.now(timezone.utc)


def test_a_beer_entering_fermenting_starts_now_as_before(client):
    batch = make_batch(client, BEER)
    set_status(client, batch["id"], "brewing")
    for key in beverage_types.step_keys("beer"):
        record(
            client, batch["id"], step_key=key,
            done_at=(datetime.now(timezone.utc) - timedelta(hours=5)).isoformat(),
        )
    before = datetime.now(timezone.utc)

    after = set_status(client, batch["id"], "fermenting")

    started = when(after["fermentation_started_at"])
    assert before - timedelta(seconds=5) <= started <= datetime.now(timezone.utc)


def test_a_pitch_time_already_set_is_not_rewritten_by_the_step(client):
    batch = make_batch(client)
    set_status(client, batch["id"], "brewing")
    first = set_status(client, batch["id"], "fermenting")["fermentation_started_at"]
    set_status(client, batch["id"], "brewing")
    record(
        client, batch["id"], step_key="pitch",
        done_at=(datetime.now(timezone.utc) - timedelta(hours=8)).isoformat(),
    )

    after = set_status(client, batch["id"], "fermenting")

    assert after["fermentation_started_at"] == first


# --- the definitions the steps are held to -----------------------------------


def test_every_step_has_a_label_and_every_wait_has_a_task_title():
    for definition in beverage_types.BEVERAGE_TYPE_DEFINITIONS.values():
        for step in definition.steps:
            assert step.label, (definition.key, step.key)
            assert len(step.label) <= 120
            assert definition.step(step.key) is step
            if step.wait_hours:
                assert step.wait_task_title, (definition.key, step.key)
                assert len(step.wait_task_title) <= 255
            assert len(step.key) <= 32
        assert definition.step("no-such-step") is None
    assert [step.label for step in beverage_types.definition("cider").steps] == [
        "Prepare must", "Treat must", "Pitch yeast", "Cleaning", "Stabilise",
        "Back-sweeten",
    ]
    assert [step.label for step in beverage_types.definition("beer").steps] == [
        "Initialization", "Mashing", "Boil", "Chilling", "Cleaning",
    ]


# --- the stage of a batch's own fermentable ----------------------------------


def test_a_batch_fermentable_can_say_its_stage(client, db_session):
    batch = make_batch(client)
    row = models.InventoryFermentable(
        name="Apple juice concentrate", type="Juice", amount=1.0, batch_id=batch["id"]
    )
    db_session.add(row)
    db_session.commit()
    listed = client.get(f"/batches/{batch['id']}").json()["inventory_fermentables"]
    assert [item["stage"] for item in listed] == [None]

    response = client.put(
        f"/inventory/fermentables/{row.id}",
        json={
            "name": "Apple juice concentrate", "type": "Juice", "amount": 1.0,
            "stage": "fermentation",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "fermentation"
    listed = client.get(f"/batches/{batch['id']}").json()["inventory_fermentables"]
    assert [item["stage"] for item in listed] == ["fermentation"]


def test_a_stock_fermentable_can_be_made_with_a_stage(client):
    response = client.post(
        "/inventory/fermentables", json={"name": "Honey", "stage": "fermentation"}
    )

    assert response.status_code == 201, response.text
    assert response.json()["stage"] == "fermentation"


def test_creating_a_batch_copies_no_stage_into_its_rows(client, db_session):
    recipe = client.post("/recipes", json=BEER).json()
    response = client.post(
        f"/recipes/{recipe['id']}/ingredients/fermentables",
        json={"name": "Pale malt", "amount": 5, "potential": 1.037, "stage": "mash"},
    )
    assert response.status_code in (200, 201), response.text

    response = client.post("/batches", json={**BATCH, "recipe_id": recipe["id"]})
    assert response.status_code == 201, response.text

    (row,) = (
        db_session.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.batch_id == response.json()["id"])
        .all()
    )
    assert row.name == "Pale malt"
    assert row.stage is None
