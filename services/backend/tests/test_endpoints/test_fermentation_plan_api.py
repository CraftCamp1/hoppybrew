"""Fermentation plan vs actual over the API (batch 34, 7 Dec 2026).

- ``GET /batches/{id}/fermentation/plan`` lays the batch's profile out from
  its pitch time (the maths itself is in ``tests/test_modules/test_fermentation_plan_maths.py``);
- entering ``fermenting`` sets ``fermentation_started_at`` once, and the
  brewer can correct it through ``PUT /batches/{id}``;
- a hand-read pressure can be stored on a reading and comes back in the
  chart data.

``0074`` itself is proved on PostgreSQL in
``tests/test_migrations/test_t18_fermentation_plan_postgres.py``.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models


def create_batch(client, db_session, status="fermenting", name="Plan Recipe"):
    """A batch in ``status``, created through the API (as the conditioning
    tests do): created *in* the status, so the transition tests walk it."""
    response = client.post(
        "/recipes",
        json={
            "name": name,
            "version": 1,
            "type": "Ale",
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
        },
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/batches",
        json={
            "recipe_id": response.json()["id"],
            "batch_name": f"{name} batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 12, 6, 9, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


PROFILE = {
    "name": "Autumn's Amber (test)",
    "is_pressurized": True,
    "is_template": False,
    "steps": [
        {"step_order": 1, "name": "Primary", "step_type": "primary", "temperature": 18,
         "duration_days": 4, "ramp_days": 0, "pressure_psi": 10, "notes": "Yeast eats most of the sugar."},
        {"step_order": 2, "name": "Free rise / clean-up", "step_type": "primary", "temperature": 20,
         "duration_days": 2, "ramp_days": 1, "pressure_psi": 12},
        {"step_order": 3, "name": "Cold crash", "step_type": "cold_crash", "temperature": 2,
         "duration_days": 2, "ramp_days": 1, "pressure_psi": 15},
    ],
}


def with_profile(client, db_session, status="fermenting", name="Plan Profile Recipe"):
    batch = create_batch(client, db_session, status=status, name=name)
    response = client.post("/fermentation-profiles", json=PROFILE)
    assert response.status_code == 201, response.text
    response = client.put(
        f"/batches/{batch['id']}", json={"fermentation_profile_id": response.json()["id"]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_a_batch_without_a_profile_has_no_plan(client, db_session):
    batch = create_batch(client, db_session, name="No Profile Recipe")
    response = client.get(f"/batches/{batch['id']}/fermentation/plan")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "no_profile"
    assert body["profile"] is None and body["steps"] == []


def test_an_unknown_batch_is_a_404(client, db_session):
    assert client.get("/batches/999999/fermentation/plan").status_code == 404


def test_without_a_pitch_time_the_steps_have_no_dates(client, db_session):
    batch = with_profile(client, db_session)
    body = client.get(f"/batches/{batch['id']}/fermentation/plan").json()
    assert body["status"] == "not_started"
    assert body["profile"]["name"] == PROFILE["name"]
    assert [s["name"] for s in body["steps"]] == ["Primary", "Free rise / clean-up", "Cold crash"]
    assert body["steps"][0]["notes"] == "Yeast eats most of the sugar."
    assert all(s["start"] is None for s in body["steps"])


def test_a_pitch_time_lays_the_plan_out_and_says_where_we_are(client, db_session):
    batch = with_profile(client, db_session)
    pitched = datetime.now(timezone.utc) - timedelta(days=5, hours=2)
    response = client.put(
        f"/batches/{batch['id']}", json={"fermentation_started_at": pitched.isoformat()}
    )
    assert response.status_code == 200, response.text

    body = client.get(f"/batches/{batch['id']}/fermentation/plan").json()
    assert body["status"] == "in_progress"
    # 5 d 2 h in: past the 4-day primary and the free rise's 1-day ramp
    # (days 4 -> 5), so 2 hours into its hold, on the step's second day.
    assert body["current_index"] == 1
    assert body["current_phase"] == "hold"
    assert body["day_of_step"] == 2
    assert body["next_index"] == 2
    assert body["steps"][1]["pressure_bar"] == pytest.approx(0.83, abs=0.005)
    assert body["target"], "a laid-out plan has a target series to draw"
    assert body["target"][0]["temperature_c"] == 18


def test_entering_fermenting_sets_the_pitch_time(client, db_session):
    batch = create_batch(client, db_session, status="brewing", name="Anchor Recipe")
    before = datetime.now(timezone.utc) - timedelta(seconds=5)

    response = client.put(f"/batches/{batch['id']}/status", json={"status": "fermenting"})

    assert response.status_code == 200, response.text
    started = datetime.fromisoformat(response.json()["fermentation_started_at"])
    if started.tzinfo is None:  # SQLite hands back naive UTC
        started = started.replace(tzinfo=timezone.utc)
    assert started >= before


def test_a_corrected_pitch_time_survives_later_transitions(client, db_session):
    """Batch 34: the button at 09:38 UTC, the yeast at 17:45 UTC."""
    batch = create_batch(client, db_session, status="brewing", name="Corrected Recipe")
    batch_id = batch["id"]
    client.put(f"/batches/{batch_id}/status", json={"status": "fermenting"})
    client.put(f"/batches/{batch_id}", json={"fermentation_started_at": "2026-12-07T17:45:00Z"})

    client.put(f"/batches/{batch_id}/status", json={"status": "conditioning"})
    client.put(f"/batches/{batch_id}/status", json={"status": "fermenting"})

    body = client.get(f"/batches/{batch_id}").json()
    assert body["fermentation_started_at"].startswith("2026-12-07T17:45:00")


def test_other_transitions_do_not_set_the_pitch_time(client, db_session):
    batch = create_batch(client, db_session, status="planning", name="Planning Recipe")
    response = client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})
    assert response.status_code == 200, response.text
    assert response.json()["fermentation_started_at"] is None


def test_a_naive_pitch_time_is_stored_as_utc(client, db_session):
    batch = create_batch(client, db_session, name="Naive Recipe")
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": "2026-12-07T17:45:00"})
    stored = db_session.get(models.Batches, batch["id"])
    db_session.refresh(stored)
    value = stored.fermentation_started_at
    assert value.replace(tzinfo=None) == datetime(2026, 12, 7, 17, 45)


def test_the_pitch_time_can_be_cleared(client, db_session):
    batch = create_batch(client, db_session, name="Clear Recipe")
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": "2026-12-07T17:45:00Z"})
    response = client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": None})
    assert response.status_code == 200, response.text
    assert response.json()["fermentation_started_at"] is None


# ---------------------------------------------------------------------------
# hand-read pressure
# ---------------------------------------------------------------------------


def test_a_manual_reading_can_carry_a_pressure(client, db_session):
    batch = create_batch(client, db_session, name="Pressure Recipe")
    response = client.post(
        f"/batches/{batch['id']}/fermentation/readings",
        json={"timestamp": "2026-12-09T08:00:00Z", "pressure_bar": 0.7, "notes": "spunding gauge"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["pressure_bar"] == 0.7

    chart = client.get(f"/batches/{batch['id']}/fermentation/chart-data").json()
    assert chart["pressure_bar"] == [0.7]
    assert len(chart["pressure_bar"]) == len(chart["timestamps"])


def test_a_pressure_can_be_edited(client, db_session):
    batch = create_batch(client, db_session, name="Pressure Edit Recipe")
    reading = client.post(
        f"/batches/{batch['id']}/fermentation/readings",
        json={"timestamp": "2026-12-09T08:00:00Z", "pressure_bar": 0.7},
    ).json()
    response = client.put(f"/fermentation/readings/{reading['id']}", json={"pressure_bar": 0.9})
    assert response.status_code == 200, response.text
    assert response.json()["pressure_bar"] == 0.9


@pytest.mark.parametrize("value", [-0.1, 10.0, 35.0])
def test_an_impossible_pressure_is_refused(client, db_session, value):
    """35 is the psi rating of a FermZilla typed into the bar box."""
    batch = create_batch(client, db_session, name=f"Bad Pressure {value}")
    response = client.post(
        f"/batches/{batch['id']}/fermentation/readings",
        json={"timestamp": "2026-12-09T08:00:00Z", "pressure_bar": value},
    )
    assert response.status_code == 422
