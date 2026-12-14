"""Notes on the fermentation timeline over the API (``0076``).

Batch 34 (7 Dec 2026): pitched at 18:45, a heat belt on FermZilla A at 19:45,
A's temperature jumping around 18:16 -- and nowhere on the chart to say so.

- the brewer's notes: create, list, change, delete, and the 422s (a window
  that ends before it starts, another batch's fermenter, an ``auto`` kind);
- HoppyBrew's own notes (``modules/batch_annotations``): pitch and plan-step
  starts, written by the writes that change the plan (pitch time, profile,
  profile steps) and listed once their step has started; status changes; and
  hidden readings -- each idempotent through ``system_key``;
- the list is read-only: it writes no row and commits nothing (#672);
- a dismissed system note stays dismissed, and the brewer's text on a system
  note survives a change to the plan.

``0076`` itself is proved on PostgreSQL in
``tests/test_migrations/test_t20_batch_annotations_postgres.py``.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from tests.test_endpoints.test_fermentation_plan_api import create_batch, with_profile

PITCH = datetime(2026, 12, 7, 17, 45, 0, tzinfo=timezone.utc)


def _aware(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _device(db_session, batch_id, name="iSpindel 1 · FermZilla A"):
    device = models.Device(
        name=name, device_type="ispindel", is_active=True, batch_id=batch_id
    )
    db_session.add(device)
    db_session.commit()
    return device


def _notes(client, batch_id):
    response = client.get(f"/batches/{batch_id}/annotations")
    assert response.status_code == 200, response.text
    return response.json()


def _user_notes(client, batch_id):
    return [n for n in _notes(client, batch_id) if n["source"] == "user"]


# ---------------------------------------------------------------------------
# The brewer's notes
# ---------------------------------------------------------------------------


def test_a_note_round_trips_with_its_fermenter(client, db_session):
    batch = create_batch(client, db_session, name="Note Recipe")
    a = _device(db_session, batch["id"])

    response = client.post(
        f"/batches/{batch['id']}/annotations",
        json={
            "starts_at": "2026-12-07T18:45:00Z",
            "device_id": a.id,
            "kind": "setup",
            "title": "  Heat belt on  ",
            "body": "A was at 17.4 C",
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["title"] == "Heat belt on"
    assert created["source"] == "user" and created["system_key"] is None
    assert created["device_id"] == a.id
    assert created["device_name"] == "iSpindel 1 · FermZilla A"
    assert created["ends_at"] is None

    listed = _notes(client, batch["id"])
    assert [n["id"] for n in listed] == [created["id"]]
    assert _aware(listed[0]["starts_at"]) == datetime(2026, 12, 7, 18, 45, tzinfo=timezone.utc)


def test_a_window_and_a_whole_batch_note(client, db_session):
    batch = create_batch(client, db_session, name="Window Recipe")
    response = client.post(
        f"/batches/{batch['id']}/annotations",
        json={
            "starts_at": "2026-12-08T10:05:00Z",
            "ends_at": "2026-12-08T10:40:00Z",
            "kind": "action",
            "title": "Dry hop",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["device_id"] is None and body["device_name"] is None
    assert _aware(body["ends_at"]) - _aware(body["starts_at"]) == timedelta(minutes=35)


def test_notes_come_back_oldest_first(client, db_session):
    batch = create_batch(client, db_session, name="Order Recipe")
    for title, when in (("Second", "2026-12-08T12:00:00Z"), ("First", "2026-12-08T09:00:00Z")):
        client.post(
            f"/batches/{batch['id']}/annotations",
            json={"starts_at": when, "title": title},
        )
    assert [n["title"] for n in _notes(client, batch["id"])] == ["First", "Second"]


@pytest.mark.parametrize(
    "payload, detail",
    [
        (
            {"starts_at": "2026-12-08T10:40:00Z", "ends_at": "2026-12-08T10:05:00Z", "title": "x"},
            "ends before it starts",
        ),
        ({"starts_at": "2026-12-08T10:00:00Z", "title": ""}, None),
        ({"starts_at": "2026-12-08T10:00:00Z", "title": "x" * 121}, None),
        ({"starts_at": "2026-12-08T10:00:00Z", "title": "x", "kind": "auto"}, None),
        ({"starts_at": "2026-12-08T10:00:00Z", "title": "x", "kind": "gossip"}, None),
        ({"title": "no time"}, None),
    ],
)
def test_a_bad_note_is_a_422(client, db_session, payload, detail):
    batch = create_batch(client, db_session, name="Bad Note Recipe")
    response = client.post(f"/batches/{batch['id']}/annotations", json=payload)
    assert response.status_code == 422, response.text
    if detail:
        assert detail in response.json()["detail"]


def test_another_batchs_fermenter_is_refused(client, db_session):
    mine = create_batch(client, db_session, name="Mine Recipe")
    theirs = create_batch(client, db_session, name="Theirs Recipe")
    their_device = _device(db_session, theirs["id"], name="iSpindel 9")

    response = client.post(
        f"/batches/{mine['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "x", "device_id": their_device.id},
    )
    assert response.status_code == 422
    assert "not one this batch has used" in response.json()["detail"]

    response = client.post(
        f"/batches/{mine['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "x", "device_id": 999999},
    )
    assert response.status_code == 422


def test_a_fermenter_that_has_moved_on_still_counts(client, db_session):
    """Its readings are still on this batch's chart, so notes about it are too."""
    batch = create_batch(client, db_session, name="Moved Recipe")
    other = create_batch(client, db_session, name="Next Recipe")
    device = _device(db_session, other["id"])
    db_session.add(
        models.FermentationReadings(
            batch_id=batch["id"], device_id=device.id, source="device",
            timestamp=PITCH, gravity=1.050,
        )
    )
    db_session.commit()

    response = client.post(
        f"/batches/{batch['id']}/annotations",
        json={"starts_at": PITCH.isoformat(), "title": "Lifted out", "device_id": device.id},
    )
    assert response.status_code == 201, response.text


def test_unknown_batch_and_note_are_404s(client, db_session):
    assert client.get("/batches/999999/annotations").status_code == 404
    assert client.post(
        "/batches/999999/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "x"},
    ).status_code == 404
    batch = create_batch(client, db_session, name="404 Recipe")
    assert client.put(f"/batches/{batch['id']}/annotations/999999", json={"title": "y"}).status_code == 404
    assert client.delete(f"/batches/{batch['id']}/annotations/999999").status_code == 404


def test_a_note_cannot_be_reached_through_another_batch(client, db_session):
    a = create_batch(client, db_session, name="A Recipe")
    b = create_batch(client, db_session, name="B Recipe")
    note = client.post(
        f"/batches/{a['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "A's"},
    ).json()
    assert client.put(f"/batches/{b['id']}/annotations/{note['id']}", json={"title": "y"}).status_code == 404
    assert client.delete(f"/batches/{b['id']}/annotations/{note['id']}").status_code == 404


def test_a_note_is_changed_and_its_window_checked(client, db_session):
    batch = create_batch(client, db_session, name="Edit Recipe")
    a = _device(db_session, batch["id"])
    note = client.post(
        f"/batches/{batch['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "Jump", "device_id": a.id},
    ).json()
    url = f"/batches/{batch['id']}/annotations/{note['id']}"

    response = client.put(url, json={"kind": "problem", "body": "iSpindel lifted out", "device_id": None})
    assert response.status_code == 200, response.text
    assert response.json()["kind"] == "problem"
    assert response.json()["device_id"] is None
    assert response.json()["title"] == "Jump"

    # Against the stored start: an end before it is refused.
    response = client.put(url, json={"ends_at": "2026-12-08T09:00:00Z"})
    assert response.status_code == 422
    response = client.put(url, json={"ends_at": "2026-12-08T10:30:00Z"})
    assert response.status_code == 200
    # NOT NULL columns refuse an explicit null.
    assert client.put(url, json={"title": None}).status_code == 422
    assert client.put(url, json={"starts_at": None}).status_code == 422


def test_a_users_note_is_deleted(client, db_session):
    batch = create_batch(client, db_session, name="Delete Recipe")
    note = client.post(
        f"/batches/{batch['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "Oops"},
    ).json()
    response = client.delete(f"/batches/{batch['id']}/annotations/{note['id']}")
    assert response.status_code == 204
    assert _notes(client, batch["id"]) == []
    assert db_session.query(models.BatchAnnotation).filter_by(id=note["id"]).first() is None


def test_deleting_the_batch_takes_its_notes(client, db_session):
    batch = create_batch(client, db_session, name="Cascade Recipe")
    client.post(
        f"/batches/{batch['id']}/annotations",
        json={"starts_at": "2026-12-08T10:00:00Z", "title": "x"},
    )
    assert client.delete(f"/batches/{batch['id']}").status_code in (200, 204)
    assert db_session.query(models.BatchAnnotation).filter_by(batch_id=batch["id"]).count() == 0


# ---------------------------------------------------------------------------
# HoppyBrew's own notes
# ---------------------------------------------------------------------------


def _system(notes):
    return {n["system_key"]: n for n in notes if n["source"] == "system"}


def test_no_pitch_time_no_pitch_note(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Unpitched Recipe")
    assert _notes(client, batch["id"]) == []


def test_the_pitch_note_is_written_once_and_follows_the_pitch_time(client, db_session):
    batch = create_batch(client, db_session, name="Pitch Recipe")
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": PITCH.isoformat()})

    first = _system(_notes(client, batch["id"]))
    assert set(first) == {"pitch"}
    assert first["pitch"]["title"] == "Pitched"
    assert first["pitch"]["kind"] == "auto"
    assert _aware(first["pitch"]["starts_at"]) == PITCH

    # Reloads write nothing new.
    _notes(client, batch["id"])
    again = _system(_notes(client, batch["id"]))
    assert again["pitch"]["id"] == first["pitch"]["id"]
    assert db_session.query(models.BatchAnnotation).filter_by(batch_id=batch["id"]).count() == 1

    # Batch 34: the button and the yeast were 8 hours apart; the note moves.
    corrected = PITCH + timedelta(hours=1)
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": corrected.isoformat()})
    moved = _system(_notes(client, batch["id"]))["pitch"]
    assert moved["id"] == first["pitch"]["id"]
    assert _aware(moved["starts_at"]) == corrected


def test_plan_step_notes_only_for_steps_that_have_started(client, db_session):
    batch = with_profile(client, db_session, name="Steps Recipe")
    # 5 d 2 h in: the free rise (step 1) has started, the cold crash has not.
    pitched = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=5, hours=2)
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": pitched.isoformat()})

    notes = _system(_notes(client, batch["id"]))
    assert set(notes) == {"pitch", "plan-step:1"}
    step = notes["plan-step:1"]
    assert step["title"] == "Plan: Free rise / clean-up"
    # Both pressure units (owner, 12 Dec 2026): the profile's 12 psi, and bar.
    assert step["body"] == "Target 20 °C, 12 psi (0.83 bar)"
    # Ramp starts at the end of the 4-day primary.
    assert _aware(step["starts_at"]) == pitched + timedelta(days=4)

    # Idempotent, and the read itself writes nothing (#672): the notes were
    # written by the PUT that set the pitch time.
    before = db_session.query(models.BatchAnnotation).filter_by(batch_id=batch["id"]).count()
    _notes(client, batch["id"])
    assert db_session.query(models.BatchAnnotation).filter_by(batch_id=batch["id"]).count() == before

    # Pitch moved later so no step after the first has started: the step note goes.
    client.put(
        f"/batches/{batch['id']}",
        json={"fermentation_started_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()},
    )
    assert set(_system(_notes(client, batch["id"]))) == {"pitch"}


def test_a_system_note_takes_a_body_but_not_a_new_time(client, db_session):
    batch = create_batch(client, db_session, name="System Edit Recipe")
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": PITCH.isoformat()})
    pitch = _system(_notes(client, batch["id"]))["pitch"]
    url = f"/batches/{batch['id']}/annotations/{pitch['id']}"

    response = client.put(url, json={"body": "WLP001, two packs"})
    assert response.status_code == 200, response.text
    assert response.json()["body"] == "WLP001, two packs"

    response = client.put(url, json={"starts_at": "2026-12-07T12:00:00Z"})
    assert response.status_code == 422
    response = client.put(url, json={"title": "Pitch!"})
    assert response.status_code == 422

    # The brewer's text survives a sync.
    assert _system(_notes(client, batch["id"]))["pitch"]["body"] == "WLP001, two packs"


def test_a_dismissed_system_note_stays_dismissed(client, db_session):
    batch = create_batch(client, db_session, name="Dismiss Recipe")
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": PITCH.isoformat()})
    pitch = _system(_notes(client, batch["id"]))["pitch"]

    assert client.delete(f"/batches/{batch['id']}/annotations/{pitch['id']}").status_code == 204
    assert _notes(client, batch["id"]) == []
    assert _notes(client, batch["id"]) == []  # not written back
    row = db_session.query(models.BatchAnnotation).filter_by(id=pitch["id"]).one()
    assert row.dismissed is True
    # And it can no longer be edited.
    assert client.put(f"/batches/{batch['id']}/annotations/{pitch['id']}", json={"body": "x"}).status_code == 404


def test_status_changes_leave_a_note_except_into_fermenting(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Status Recipe")
    batch_id = batch["id"]
    assert client.put(f"/batches/{batch_id}/status", json={"status": "fermenting"}).status_code == 200
    response = client.put(
        f"/batches/{batch_id}/status",
        json={"status": "conditioning", "notes": "Gravity stable 3 days"},
    )
    assert response.status_code == 200, response.text

    notes = _system(_notes(client, batch_id))
    status_notes = [n for key, n in notes.items() if key.startswith("status:")]
    assert len(status_notes) == 1
    assert status_notes[0]["title"] == "Status: conditioning"
    assert "From fermenting." in status_notes[0]["body"]
    assert "Gravity stable 3 days" in status_notes[0]["body"]
    # The pitch note marks the move into fermenting.
    assert "pitch" in notes


def test_a_refused_status_change_writes_no_note(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Refused Recipe")
    response = client.put(f"/batches/{batch['id']}/status", json={"status": "completed"})
    assert response.status_code >= 400
    assert db_session.query(models.BatchAnnotation).filter_by(batch_id=batch["id"]).count() == 0


# ---------------------------------------------------------------------------
# Hiding readings
# ---------------------------------------------------------------------------

BASE = datetime(2026, 12, 8, 10, 0, 0, tzinfo=timezone.utc)


def _seed_readings(db_session, batch_id):
    a = _device(db_session, batch_id, "iSpindel 1 · FermZilla A")
    b = _device(db_session, batch_id, "iSpindel 2 · FermZilla B")
    rows = []
    for i in range(5):
        for device in (a, b):
            rows.append(
                models.FermentationReadings(
                    batch_id=batch_id, device_id=device.id, source="device",
                    timestamp=BASE + timedelta(minutes=15 * i, seconds=device.id),
                    gravity=1.050, temperature=18.0,
                )
            )
    db_session.add_all(rows)
    db_session.commit()
    return a, b, rows


def test_hiding_a_window_leaves_one_window_note_once(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Hide Recipe")
    batch_id = batch["id"]
    a, _, _ = _seed_readings(db_session, batch_id)
    request = {
        "start": BASE.isoformat(),
        "end": (BASE + timedelta(minutes=40)).isoformat(),
        "device_id": a.id,
    }

    response = client.post(f"/batches/{batch_id}/fermentation/readings/exclude", json=request)
    assert response.status_code == 200, response.text
    assert response.json()["count"] == 3
    assert len(response.json()["annotation_ids"]) == 1

    notes = _notes(client, batch_id)
    assert len(notes) == 1
    note = notes[0]
    assert note["source"] == "system" and note["kind"] == "auto"
    assert note["title"] == "Readings hidden"
    assert note["body"] == "3 readings hidden from the chart."
    assert note["device_id"] == a.id
    assert _aware(note["starts_at"]) == BASE
    assert _aware(note["ends_at"]) == BASE + timedelta(minutes=40)

    # The same request again changes nothing and writes nothing.
    again = client.post(f"/batches/{batch_id}/fermentation/readings/exclude", json=request)
    assert again.json()["count"] == 0 and again.json()["annotation_ids"] == []
    assert len(_notes(client, batch_id)) == 1

    # Putting them back leaves the note: it records that they were hidden.
    back = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude", json={**request, "excluded": False}
    )
    assert back.json()["count"] == 3
    assert len(_notes(client, batch_id)) == 1


def test_hiding_ticked_readings_writes_one_note_per_fermenter(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Ticked Recipe")
    batch_id = batch["id"]
    a, b, rows = _seed_readings(db_session, batch_id)
    a_rows = [r for r in rows if r.device_id == a.id][1:3]
    b_rows = [r for r in rows if r.device_id == b.id][:1]

    response = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={"reading_ids": [r.id for r in a_rows + b_rows]},
    )
    assert response.status_code == 200, response.text
    notes = {n["device_id"]: n for n in _notes(client, batch_id)}
    assert set(notes) == {a.id, b.id}
    assert _aware(notes[a.id]["starts_at"]) == _aware(a_rows[0].timestamp.isoformat())
    assert _aware(notes[a.id]["ends_at"]) == _aware(a_rows[-1].timestamp.isoformat())
    # A single reading is a moment, not a window.
    assert notes[b.id]["ends_at"] is None
    assert notes[b.id]["body"] == "1 reading hidden from the chart."


def test_hide_and_add_a_note_in_one_go(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Hide Note Recipe")
    batch_id = batch["id"]
    a, _, _ = _seed_readings(db_session, batch_id)

    response = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={
            "start": BASE.isoformat(),
            "end": (BASE + timedelta(minutes=40)).isoformat(),
            "device_id": a.id,
            "note_title": "iSpindel lifted out",
            "note_body": "Checked the krausen",
        },
    )
    assert response.status_code == 200, response.text
    (note,) = _notes(client, batch_id)
    assert note["source"] == "user"
    assert note["kind"] == "action"
    assert note["title"] == "iSpindel lifted out"
    assert note["body"].startswith("Checked the krausen")
    assert note["body"].endswith("3 readings hidden from the chart.")
    # The brewer's own note: every field can be edited.
    response = client.put(
        f"/batches/{batch_id}/annotations/{note['id']}", json={"title": "Lifted out to look"}
    )
    assert response.status_code == 200


def test_hiding_one_reading_by_itself_writes_no_note(client, db_session):
    """The readings table's eye button: a stray spike, not an event."""
    batch = create_batch(client, db_session, status="brewing", name="One Recipe")
    batch_id = batch["id"]
    _, _, rows = _seed_readings(db_session, batch_id)
    response = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={"reading_ids": [rows[0].id]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["count"] == 1
    assert response.json()["annotation_ids"] == []
    assert _notes(client, batch_id) == []


def test_a_plan_step_note_puts_the_preferred_pressure_unit_first(client, db_session):
    db_session.add(models.AppSettings(id=1, preferences={"pressureUnit": "bar"}))
    db_session.commit()
    batch = with_profile(client, db_session, name="Bar First Recipe")
    pitched = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=5, hours=2)
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": pitched.isoformat()})

    step = _system(_notes(client, batch["id"]))["plan-step:1"]
    assert step["body"] == "Target 20 °C, 0.83 bar (12 psi)"


# ---------------------------------------------------------------------------
# The read writes nothing; the writes that change a plan write its notes (#672)
# ---------------------------------------------------------------------------


@pytest.fixture
def flushed():
    """Every row any session inserts, changes or deletes while this is on."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    seen = []

    def record(session, _context, _instances=None):
        for row in list(session.new) + list(session.deleted):
            seen.append(type(row).__name__)
        for row in session.dirty:
            if session.is_modified(row):
                seen.append(type(row).__name__)

    event.listen(Session, "before_flush", record)
    yield seen
    event.remove(Session, "before_flush", record)


@pytest.fixture
def commits(monkeypatch):
    """Every ``Session.commit`` while this is on."""
    from sqlalchemy.orm import Session

    seen = []
    real = Session.commit

    def commit(self):
        seen.append(True)
        return real(self)

    monkeypatch.setattr(Session, "commit", commit)
    return seen


def _rows(db_session, batch_id):
    db_session.expire_all()
    return {
        row.system_key or f"user:{row.id}": row
        for row in db_session.query(models.BatchAnnotation).filter_by(batch_id=batch_id)
    }


def _pitched_days_ago(days, hours=0):
    return datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=days, hours=hours)


def _pitch(client, batch_id, when):
    response = client.put(f"/batches/{batch_id}", json={"fermentation_started_at": when.isoformat()})
    assert response.status_code == 200, response.text


def test_reading_the_notes_writes_nothing(client, db_session, flushed, commits):
    batch = with_profile(client, db_session, name="Read Only Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    before = {key: (row.id, row.starts_at, row.title, row.body) for key, row in _rows(db_session, batch["id"]).items()}
    flushed.clear()
    commits.clear()

    for _ in range(3):
        _notes(client, batch["id"])

    assert flushed == []
    assert commits == []
    after = {key: (row.id, row.starts_at, row.title, row.body) for key, row in _rows(db_session, batch["id"]).items()}
    assert after == before


def test_a_pitch_time_with_no_notes_yet_is_not_filled_in_on_read(client, db_session, flushed, commits):
    """A batch pitched before #672 whose notes were never written (or, like
    batch 34's plan note on 12 Dec 2026, deleted on purpose): the read shows
    what is stored; writing it is not a read's job (#672)."""
    batch = with_profile(client, db_session, name="Old Data Recipe")
    row = db_session.get(models.Batches, batch["id"])
    row.fermentation_started_at = _pitched_days_ago(5, 2)
    db_session.commit()
    flushed.clear()
    commits.clear()

    assert _notes(client, batch["id"]) == []
    assert flushed == [] and commits == []
    assert _rows(db_session, batch["id"]) == {}


def test_setting_the_pitch_time_writes_the_whole_plan_and_the_read_shows_what_has_started(client, db_session):
    batch = with_profile(client, db_session, name="Whole Plan Recipe")
    pitched = _pitched_days_ago(5, 2)
    _pitch(client, batch["id"], pitched)

    stored = _rows(db_session, batch["id"])
    # Written by the PUT, before anything was read: every step after the
    # first, the future one included.
    assert set(stored) == {"pitch", "plan-step:1", "plan-step:2"}
    assert _aware(stored["plan-step:2"].starts_at.isoformat()) == pitched + timedelta(days=7)
    assert stored["plan-step:2"].body == "Target 2 °C, 15 psi (1.03 bar)"

    # The cold crash has not started: not on the timeline yet.
    assert set(_system(_notes(client, batch["id"]))) == {"pitch", "plan-step:1"}


def test_a_step_that_has_not_started_cannot_be_reached(client, db_session):
    batch = with_profile(client, db_session, name="Hidden Step Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    future = _rows(db_session, batch["id"])["plan-step:2"]
    url = f"/batches/{batch['id']}/annotations/{future.id}"
    assert client.put(url, json={"body": "x"}).status_code == 404
    assert client.delete(url).status_code == 404


def test_entering_fermenting_writes_the_pitch_note(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Enter Recipe")
    assert client.put(f"/batches/{batch['id']}/status", json={"status": "fermenting"}).status_code == 200
    stored = _rows(db_session, batch["id"])
    assert "pitch" in stored
    pitched = db_session.get(models.Batches, batch["id"]).fermentation_started_at
    assert stored["pitch"].starts_at == pitched


def test_assigning_or_clearing_the_profile_writes_or_removes_the_plan_notes(client, db_session):
    batch = create_batch(client, db_session, name="Assign Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    assert set(_rows(db_session, batch["id"])) == {"pitch"}

    profile = client.post("/fermentation-profiles", json={**PROFILE_FOR_NOTES, "name": "Assign profile"}).json()
    response = client.put(f"/batches/{batch['id']}", json={"fermentation_profile_id": profile["id"]})
    assert response.status_code == 200, response.text
    assert set(_rows(db_session, batch["id"])) == {"pitch", "plan-step:1", "plan-step:2"}

    response = client.put(f"/batches/{batch['id']}", json={"fermentation_profile_id": None})
    assert response.status_code == 200, response.text
    assert set(_rows(db_session, batch["id"])) == {"pitch"}


def _profile_steps(client, profile_id):
    response = client.get(f"/fermentation-profiles/{profile_id}/steps")
    assert response.status_code == 200, response.text
    return response.json()


def test_editing_a_step_moves_its_notes_and_keeps_what_the_brewer_wrote(client, db_session):
    batch = with_profile(client, db_session, name="Step Edit Recipe")
    pitched = _pitched_days_ago(5, 2)
    _pitch(client, batch["id"], pitched)
    profile_id = batch["fermentation_profile_id"]
    primary, free_rise, cold_crash = _profile_steps(client, profile_id)

    started = _system(_notes(client, batch["id"]))["plan-step:1"]
    url = f"/batches/{batch['id']}/annotations/{started['id']}"
    assert client.put(url, json={"body": "Heat belt to 20"}).status_code == 200

    # A longer primary moves both later steps; a new cold-crash temperature is
    # in the future step's text (nobody has seen it yet) but the started
    # step's text is the brewer's and stays.
    response = client.put(
        f"/fermentation-steps/{primary['id']}", json={"duration_days": 5}
    )
    assert response.status_code == 200, response.text
    response = client.put(
        f"/fermentation-steps/{cold_crash['id']}", json={"temperature": 1}
    )
    assert response.status_code == 200, response.text
    response = client.put(
        f"/fermentation-steps/{free_rise['id']}", json={"temperature": 21}
    )
    assert response.status_code == 200, response.text

    stored = _rows(db_session, batch["id"])
    assert _aware(stored["plan-step:1"].starts_at.isoformat()) == pitched + timedelta(days=5)
    assert stored["plan-step:1"].body == "Heat belt to 20"
    assert _aware(stored["plan-step:2"].starts_at.isoformat()) == pitched + timedelta(days=8)
    assert stored["plan-step:2"].body == "Target 1 °C, 15 psi (1.03 bar)"


def test_removing_a_step_or_the_profile_removes_its_notes(client, db_session):
    batch = with_profile(client, db_session, name="Step Remove Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    profile_id = batch["fermentation_profile_id"]
    _primary, _free_rise, cold_crash = _profile_steps(client, profile_id)

    assert client.delete(f"/fermentation-steps/{cold_crash['id']}").status_code in (200, 204)
    assert set(_rows(db_session, batch["id"])) == {"pitch", "plan-step:1"}

    assert client.delete(f"/fermentation-profiles/{profile_id}").status_code in (200, 204)
    assert set(_rows(db_session, batch["id"])) == {"pitch"}
    assert db_session.get(models.Batches, batch["id"]).fermentation_profile_id is None


def test_adding_a_step_writes_its_note(client, db_session):
    batch = with_profile(client, db_session, name="Step Add Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    profile_id = batch["fermentation_profile_id"]
    response = client.post(
        f"/fermentation-profiles/{profile_id}/steps",
        json={"step_order": 4, "name": "Keg", "step_type": "conditioning", "temperature": 2,
              "duration_days": 1, "ramp_days": 0},
    )
    assert response.status_code in (200, 201), response.text
    stored = _rows(db_session, batch["id"])
    assert stored["plan-step:3"].title == "Plan: Keg"


def test_a_dismissed_plan_note_stays_dismissed_through_a_profile_edit(client, db_session):
    batch = with_profile(client, db_session, name="Dismiss Step Recipe")
    _pitch(client, batch["id"], _pitched_days_ago(5, 2))
    step = _system(_notes(client, batch["id"]))["plan-step:1"]
    assert client.delete(f"/batches/{batch['id']}/annotations/{step['id']}").status_code == 204

    primary = _profile_steps(client, batch["fermentation_profile_id"])[0]
    client.put(f"/fermentation-steps/{primary['id']}", json={"duration_days": 3})
    _pitch(client, batch["id"], _pitched_days_ago(5, 3))

    assert "plan-step:1" not in _system(_notes(client, batch["id"]))
    row = _rows(db_session, batch["id"])["plan-step:1"]
    assert row.dismissed is True and row.id == step["id"]


def test_a_profile_edit_leaves_batches_without_a_pitch_time_alone(client, db_session):
    batch = with_profile(client, db_session, name="Unpitched Edit Recipe")
    primary = _profile_steps(client, batch["fermentation_profile_id"])[0]
    client.put(f"/fermentation-steps/{primary['id']}", json={"duration_days": 3})
    assert _rows(db_session, batch["id"]) == {}


PROFILE_FOR_NOTES = {
    "is_pressurized": True,
    "is_template": False,
    "steps": [
        {"step_order": 1, "name": "Primary", "step_type": "primary", "temperature": 18,
         "duration_days": 4, "ramp_days": 0, "pressure_psi": 10},
        {"step_order": 2, "name": "Free rise / clean-up", "step_type": "primary", "temperature": 20,
         "duration_days": 2, "ramp_days": 1, "pressure_psi": 12},
        {"step_order": 3, "name": "Cold crash", "step_type": "cold_crash", "temperature": 2,
         "duration_days": 2, "ramp_days": 1, "pressure_psi": 15},
    ],
}
