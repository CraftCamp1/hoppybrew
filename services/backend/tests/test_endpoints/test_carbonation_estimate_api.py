"""The carbonation estimate over the API, and what it is built from.

- ``GET /batches/{id}/conditioning/carbonation`` answers for a kegged and a
  bottled batch, says why when there is nothing to estimate, and always gives
  the target (the maths is in
  ``tests/test_modules/test_carbonation_estimate.py``);
- it starts at the moment the batch moved into conditioning, from the CO2
  fermentation left in the beer, and follows the readings typed in since:
  a hydrometer's readings and hidden ones are not the keg's;
- ``PUT /batches/{id}`` saves the brewer's own starting figure
  (``packaged_co2_volumes``), and null goes back to the estimate;
- ``GET /batches/{id}/fermentation/readings`` can be narrowed by ``source``
  and ``since``, which is how the conditioning page asks for its readings.

``0098`` itself is proved on PostgreSQL in
``tests/test_migrations/test_packaged_co2_volumes_0098_postgres.py``.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules import carbonation_estimate as ce
from modules.brewing_calculations import (
    PSI_TO_BAR,
    calculate_carbonation,
    co2_volumes_from_pressure,
)

UTC = timezone.utc


def create_batch(client, status="fermenting", name="Estimate Recipe"):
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
            "brew_date": (datetime.now(UTC) - timedelta(days=30)).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_reading(db_session, batch_id, when, source="manual", **values):
    reading = models.FermentationReadings(
        batch_id=batch_id, timestamp=when, source=source, **values
    )
    db_session.add(reading)
    db_session.commit()
    return reading.id


def kegged(client, db_session, days_ago=2.0, **record):
    """A batch kegged ``days_ago`` days ago at 3 C and 11 psi.

    Fermented at 19.5 C until the day before, with the packaging run -- the
    record and the move into conditioning -- dated back to then.
    """
    batch = create_batch(client)
    moved = datetime.now(UTC) - timedelta(days=days_ago)
    for hours_before in (60, 48, 36, 30):
        add_reading(
            db_session,
            batch["id"],
            moved - timedelta(hours=hours_before),
            source="device",
            gravity=1.012,
            temperature=19.5,
        )
    body = {
        "packaging_date": moved.date().isoformat(),
        "package_type": "keg",
        "carbonation_method": "forced",
        "target_co2_volumes": 2.5,
        "carb_pressure_psi": 11.0,
        "carb_temp_c": 3.0,
        **record,
    }
    response = client.post(f"/batches/{batch['id']}/package", json=body)
    assert response.status_code == 200, response.text
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch["id"],
        models.BatchWorkflowHistory.to_status == "conditioning",
    ).update({"changed_at": moved})
    db_session.commit()
    return batch["id"], moved


def estimate(client, batch_id, **params):
    response = client.get(
        f"/batches/{batch_id}/conditioning/carbonation", params=params
    )
    assert response.status_code == 200, response.text
    return response.json()


def when(text):
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


# ---------------------------------------------------------------------------
# nothing to estimate from
# ---------------------------------------------------------------------------


def test_an_unknown_batch_is_a_404(client):
    assert client.get("/batches/999999/conditioning/carbonation").status_code == 404


def test_without_a_packaging_record_there_is_a_target_and_no_estimate(client):
    batch = create_batch(client, status="conditioning")
    body = estimate(client, batch["id"])

    assert body["available"] is False
    assert body["reason"] == "no_packaging_record"
    assert body["curve"] == [] and body["current_volumes"] is None
    # The keg's target all the same: 2.4 volumes at 3 C until told otherwise.
    target = body["target"]
    assert (target["volumes"], target["source"]) == (2.4, "default")
    assert target["temperature_c"] == 3.0
    assert target["pressure_psi"] == pytest.approx(
        calculate_carbonation(3.0, 2.4)["psi"], abs=0.01
    )
    assert target["pressure_bar"] == pytest.approx(
        target["pressure_psi"] * PSI_TO_BAR, abs=0.001
    )


def test_the_target_is_the_batch_s_then_the_request_s(client):
    batch = create_batch(client, status="conditioning")
    asked = estimate(client, batch["id"], target_co2_volumes=2.1)["target"]
    assert (asked["volumes"], asked["source"]) == (2.1, "request")

    client.put(
        f"/batches/{batch['id']}",
        json={"target_co2_volumes": 2.6, "conditioning_temp_c": 5.0},
    )
    saved = estimate(client, batch["id"], target_co2_volumes=2.1)["target"]
    assert (saved["volumes"], saved["source"]) == (2.6, "batch")
    assert saved["temperature_c"] == 5.0

    for refused in (0, 7, "lots"):
        response = client.get(
            f"/batches/{batch['id']}/conditioning/carbonation",
            params={"target_co2_volumes": refused},
        )
        assert response.status_code == 422, refused


def test_a_beer_packaged_still_is_not_estimated(client, db_session):
    batch_id, _ = kegged(client, db_session, carbonation_method="none")
    body = estimate(client, batch_id)
    assert body["available"] is False
    assert body["reason"] == "not_carbonated"
    assert body["target"] is None


# ---------------------------------------------------------------------------
# kegs
# ---------------------------------------------------------------------------


def test_a_kegged_batch_is_estimated_from_the_move_into_conditioning(
    client, db_session
):
    batch_id, moved = kegged(client, db_session, days_ago=2.0)
    body = estimate(client, batch_id)

    assert body["available"] is True and body["method"] == "keg"
    assert when(body["started_at"]) == moved

    # It starts with what the warm beer held: 19.5 C, no pressure known.
    start = body["start"]
    assert start["source"] == "estimate"
    assert start["temperature_c"] == 19.5
    assert (start["temperature_source"], start["pressure_source"]) == (
        "readings",
        "none",
    )
    warm = co2_volumes_from_pressure(0, 19.5)
    assert start["volumes"] == start["estimated_volumes"] == pytest.approx(
        warm, abs=0.001
    )

    # Two days at the recorded 3 C and 11 psi.
    settles = co2_volumes_from_pressure(11, 3)
    expected = settles + (warm - settles) * 2.718281828 ** (-2 / 3)
    assert body["current_volumes"] == pytest.approx(expected, abs=0.005)
    assert body["percent"] == pytest.approx(expected / 2.5 * 100, abs=0.3)
    assert body["settles_at_volumes"] == pytest.approx(settles, abs=0.001)
    assert body["outcome"] == "carbonating"
    assert body["time_constant_days"] == ce.KEG_TIME_CONSTANT_DAYS
    assert body["conditions"] == {
        "temperature_c": 3.0,
        "pressure_psi": 11.0,
        "pressure_bar": pytest.approx(11 * PSI_TO_BAR, abs=0.001),
        "source": "record",
    }
    assert body["target"]["source"] == "batch"

    # Ready about eight and a half days after kegging; the curve runs there.
    ready = when(body["ready_at"])
    assert timedelta(days=8) < ready - moved < timedelta(days=9)
    curve = body["curve"]
    assert when(curve[0]["time"]) == moved
    assert curve[0]["volumes"] == start["volumes"]
    assert abs(when(curve[-1]["time"]) - ready) < timedelta(seconds=1)
    assert curve[-1]["volumes"] == pytest.approx(2.4, abs=0.001)


# ---------------------------------------------------------------------------
# kegs listed one by one
# ---------------------------------------------------------------------------

UNEVEN = [
    {"size_l": 19.0, "volume_l": 19.0},
    {"size_l": 19.0, "volume_l": 19.0},
    {"label": "Third", "size_l": 19.0, "volume_l": 9.5},
]


def test_a_batch_that_does_not_list_its_kegs_has_no_per_keg_figures(
    client, db_session
):
    batch_id, _ = kegged(client, db_session, packaged_volume_l=9.5)
    body = estimate(client, batch_id)
    assert body["kegs"] == [] and body["curves"] == []
    # One total says nothing about how full any keg is: the full keg's pace.
    assert body["time_constant_days"] == ce.KEG_TIME_CONSTANT_DAYS


def test_each_keg_is_followed_at_its_own_pace(client, db_session):
    batch_id, moved = kegged(client, db_session, days_ago=2.0, kegs=UNEVEN)
    body = estimate(client, batch_id)

    # Two fill levels, so two curves: the slowest first.
    curves = body["curves"]
    assert [(c["time_constant_days"], c["kegs"]) for c in curves] == [
        (3.0, [1, 2]),
        (1.5, [3]),
    ]
    kegs = body["kegs"]
    assert [(k["position"], k["label"], k["size_l"], k["volume_l"]) for k in kegs] == [
        (1, None, 19.0, 19.0),
        (2, None, 19.0, 19.0),
        (3, "Third", 19.0, 9.5),
    ]
    assert [(k["curve"], k["time_constant_days"]) for k in kegs] == [
        (0, 3.0),
        (0, 3.0),
        (1, 1.5),
    ]

    # Everything but the pace is shared: start, equilibrium, target.
    warm = body["start"]["volumes"]
    settles = co2_volumes_from_pressure(11, 3)
    for keg in kegs:
        tau = keg["time_constant_days"]
        expected = settles + (warm - settles) * 2.718281828 ** (-2 / tau)
        assert keg["current_volumes"] == pytest.approx(expected, abs=0.005)
        assert keg["percent"] == pytest.approx(expected / 2.5 * 100, abs=0.3)
        assert keg["outcome"] == "carbonating"
    full, _, half = kegs
    assert half["current_volumes"] > full["current_volumes"]
    # Half the beer, half the wait.
    full_wait = when(full["ready_at"]) - moved
    half_wait = when(half["ready_at"]) - moved
    assert half_wait.total_seconds() == pytest.approx(
        full_wait.total_seconds() / 2, rel=0.001
    )

    # The fields the page already read are the slowest keg's: "ready" is
    # when every keg is.
    assert body["time_constant_days"] == 3.0
    assert body["current_volumes"] == full["current_volumes"]
    assert body["ready_at"] == full["ready_at"]
    assert body["curve"] == curves[0]["points"]
    # Both curves start together and are drawn to the same end.
    for curve in curves:
        points = curve["points"]
        assert when(points[0]["time"]) == moved
        assert points[0]["volumes"] == warm
        assert abs(when(points[-1]["time"]) - when(full["ready_at"])) < timedelta(
            seconds=1
        )
    assert curves[1]["points"][-1]["volumes"] > curves[0]["points"][-1]["volumes"]


def test_a_keg_ready_before_the_others_says_so(client, db_session):
    # Five days in: the half-full keg is there, the full ones are not.
    batch_id, _ = kegged(client, db_session, days_ago=5.0, kegs=UNEVEN)
    body = estimate(client, batch_id)
    assert [k["outcome"] for k in body["kegs"]] == [
        "carbonating",
        "carbonating",
        "ready",
    ]
    assert body["outcome"] == "carbonating"


def test_kegs_equally_full_share_one_curve(client, db_session):
    batch_id, _ = kegged(client, db_session, kegs=UNEVEN[:2])
    body = estimate(client, batch_id)
    assert len(body["curves"]) == 1
    assert body["curves"][0]["kegs"] == [1, 2]
    assert [k["curve"] for k in body["kegs"]] == [0, 0]


def test_a_keg_set_too_low_is_short_in_every_keg(client, db_session):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=6.0, kegs=UNEVEN)
    body = estimate(client, batch_id)
    assert body["outcome"] == "short" and body["ready_at"] is None
    assert {k["outcome"] for k in body["kegs"]} == {"short"}
    assert all(k["ready_at"] is None for k in body["kegs"])


def test_only_readings_typed_in_since_kegging_move_the_estimate(client, db_session):
    batch_id, moved = kegged(client, db_session, days_ago=2.0)
    untouched = estimate(client, batch_id)["current_volumes"]

    # A hydrometer still reporting, a hidden reading, and one from before.
    add_reading(db_session, batch_id, moved + timedelta(hours=1), source="device",
                temperature=18.0, pressure_bar=0.0)
    hidden = add_reading(db_session, batch_id, moved + timedelta(hours=2),
                         temperature=3.0, pressure_bar=3.0)
    db_session.get(models.FermentationReadings, hidden).excluded = True
    db_session.commit()
    add_reading(db_session, batch_id, moved - timedelta(hours=1),
                temperature=3.0, pressure_bar=3.0)
    assert estimate(client, batch_id)["current_volumes"] == pytest.approx(
        untouched, abs=0.002
    )

    # The regulator turned up a day ago: faster from there, and it says so.
    add_reading(db_session, batch_id, moved + timedelta(days=1),
                pressure_bar=30 * PSI_TO_BAR)
    body = estimate(client, batch_id)
    assert body["current_volumes"] > untouched + 0.2
    assert body["conditions"]["source"] == "reading"
    assert body["conditions"]["pressure_psi"] == pytest.approx(30, abs=0.01)
    # The temperature the reading left out is still the keg's 3 C.
    assert body["conditions"]["temperature_c"] == 3.0
    assert body["outcome"] == "over"
    assert body["settles_at_volumes"] > 2.8


def test_a_keg_set_too_low_gets_no_ready_date(client, db_session):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=7.0)
    body = estimate(client, batch_id)
    assert body["outcome"] == "short"
    assert body["ready_at"] is None
    assert body["settles_at_volumes"] == pytest.approx(
        co2_volumes_from_pressure(7, 3), abs=0.001
    )


def test_without_a_recorded_pressure_the_keg_is_taken_to_be_at_the_target(
    client, db_session
):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=None)
    body = estimate(client, batch_id)
    assert body["conditions"]["source"] == "target"
    assert body["conditions"]["pressure_psi"] == body["target"]["pressure_psi"]
    assert body["settles_at_volumes"] == pytest.approx(2.5, abs=0.002)


def test_the_start_follows_the_fermentation_plan_s_pressure(client, db_session):
    batch = create_batch(client, name="Spunded Recipe")
    profile = client.post(
        "/fermentation-profiles",
        json={
            "name": "Under pressure (estimate test)",
            "is_pressurized": True,
            "is_template": False,
            "steps": [
                {"step_order": 1, "name": "Primary", "step_type": "primary",
                 "temperature": 19, "duration_days": 40, "ramp_days": 0,
                 "pressure_psi": 10},
            ],
        },
    )
    assert profile.status_code == 201, profile.text
    pitched = datetime.now(UTC) - timedelta(days=20)
    response = client.put(
        f"/batches/{batch['id']}",
        json={
            "fermentation_profile_id": profile.json()["id"],
            "fermentation_started_at": pitched.isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    add_reading(db_session, batch["id"], datetime.now(UTC) - timedelta(hours=5),
                source="device", temperature=19.5)
    response = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": datetime.now(UTC).date().isoformat(),
            "package_type": "keg",
            "carbonation_method": "forced",
            "carb_pressure_psi": 11.0,
            "carb_temp_c": 3.0,
        },
    )
    assert response.status_code == 200, response.text

    start = estimate(client, batch["id"])["start"]
    assert (start["pressure_psi"], start["pressure_source"]) == (10.0, "plan")
    assert start["volumes"] == pytest.approx(
        co2_volumes_from_pressure(10, 19.5), abs=0.001
    )


def test_the_brewer_s_own_starting_figure_replaces_the_estimate(client, db_session):
    batch_id, _ = kegged(client, db_session)
    estimated = estimate(client, batch_id)

    response = client.put(
        f"/batches/{batch_id}", json={"packaged_co2_volumes": 1.6}
    )
    assert response.status_code == 200, response.text
    assert response.json()["packaged_co2_volumes"] == 1.6
    assert client.get(f"/batches/{batch_id}").json()["packaged_co2_volumes"] == 1.6

    body = estimate(client, batch_id)
    assert (body["start"]["volumes"], body["start"]["source"]) == (1.6, "override")
    # The estimate it replaces is still told, for the page to show beside it.
    assert body["start"]["estimated_volumes"] == estimated["start"]["volumes"]
    assert body["current_volumes"] > estimated["current_volumes"]
    assert when(body["ready_at"]) < when(estimated["ready_at"])

    for refused in (-0.1, 6.5, "flat"):
        response = client.put(
            f"/batches/{batch_id}", json={"packaged_co2_volumes": refused}
        )
        assert response.status_code == 422, refused

    # Null clears it, and the estimate is used again.
    response = client.put(
        f"/batches/{batch_id}", json={"packaged_co2_volumes": None}
    )
    assert response.json()["packaged_co2_volumes"] is None
    assert estimate(client, batch_id)["start"]["source"] == "estimate"


def test_editing_the_packaging_record_keeps_the_starting_figure(client, db_session):
    batch_id, moved = kegged(client, db_session)
    client.put(f"/batches/{batch_id}", json={"packaged_co2_volumes": 1.6})
    response = client.post(
        f"/batches/{batch_id}/package",
        json={
            "packaging_date": moved.date().isoformat(),
            "package_type": "keg",
            "carbonation_method": "forced",
            "carb_pressure_psi": 12.0,
            "carb_temp_c": 3.0,
        },
    )
    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch_id}").json()["packaged_co2_volumes"] == 1.6


def test_a_finished_batch_s_curve_stops_where_it_left_conditioning(
    client, db_session
):
    batch_id, moved = kegged(client, db_session, days_ago=20.0)
    response = client.put(f"/batches/{batch_id}/status", json={"status": "complete"})
    assert response.status_code == 200, response.text
    finished = moved + timedelta(days=12)
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch_id,
        models.BatchWorkflowHistory.to_status == "complete",
    ).update({"changed_at": finished})
    db_session.commit()

    body = estimate(client, batch_id)
    assert when(body["as_of"]) == finished
    assert when(body["curve"][-1]["time"]) == finished
    assert body["outcome"] == "ready"


# ---------------------------------------------------------------------------
# bottles
# ---------------------------------------------------------------------------


def test_a_bottled_batch_rises_to_its_priming_target(client, db_session):
    batch = create_batch(client, name="Bottled Recipe")
    moved = datetime.now(UTC) - timedelta(days=5)
    response = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": moved.date().isoformat(),
            "package_type": "bottles",
            "packaged_volume_l": 19.0,
            "carbonation_method": "priming",
            "target_co2_volumes": 2.3,
            "priming_sugar_type": "table",
            "priming_sugar_g": 110.0,
            "priming_temp_c": 18.0,
        },
    )
    assert response.status_code == 200, response.text
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch["id"],
        models.BatchWorkflowHistory.to_status == "conditioning",
    ).update({"changed_at": moved})
    db_session.commit()
    client.put(f"/batches/{batch['id']}", json={"conditioning_temp_c": 20.0})

    body = estimate(client, batch["id"])
    assert body["method"] == "bottles"
    # No pressure anywhere; the range to keep them in instead.
    target = body["target"]
    assert target["pressure_psi"] is None and target["temperature_c"] is None
    assert target["temperature_range_c"] == [18.0, 22.0]
    assert body["conditions"]["pressure_psi"] is None
    assert body["conditions"]["temperature_c"] == 20.0

    residual = co2_volumes_from_pressure(0, 18)
    start = body["start"]
    assert start["volumes"] == pytest.approx(residual, abs=0.001)
    assert (start["temperature_source"], start["temperature_c"]) == ("bottling", 18.0)
    expected = 2.3 + (residual - 2.3) * 2.718281828 ** (-5 / 5)
    assert body["current_volumes"] == pytest.approx(expected, abs=0.005)
    assert body["settles_at_volumes"] == 2.3
    assert body["time_constant_days"] == ce.BOTTLE_TIME_CONSTANT_DAYS
    assert body["outcome"] == "carbonating"

    # Moved to a cold cellar: the yeast stops, and there is no date.
    add_reading(db_session, batch["id"], moved + timedelta(days=4), temperature=8.0)
    cold = estimate(client, batch["id"])
    assert cold["outcome"] == "too_cold"
    assert cold["ready_at"] is None
    assert cold["current_volumes"] < body["current_volumes"]


# ---------------------------------------------------------------------------
# the readings list, narrowed
# ---------------------------------------------------------------------------


def test_the_readings_list_can_be_narrowed_by_source_and_time(client, db_session):
    batch = create_batch(client, name="Narrowed Recipe")
    base = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    device = add_reading(db_session, batch["id"], base, source="device",
                         gravity=1.012, temperature=19.0)
    early = add_reading(db_session, batch["id"], base + timedelta(days=1),
                        gravity=1.011)
    late = add_reading(db_session, batch["id"], base + timedelta(days=3),
                       temperature=3.0, pressure_bar=0.75)
    url = f"/batches/{batch['id']}/fermentation/readings"

    def ids(**params):
        response = client.get(url, params=params)
        assert response.status_code == 200, response.text
        return [r["id"] for r in response.json()]

    assert ids() == [device, early, late]
    assert ids(source="manual") == [early, late]
    assert ids(source="device") == [device]
    since = (base + timedelta(days=2)).isoformat()
    assert ids(since=since) == [late]
    assert ids(source="manual", since=(base + timedelta(days=1)).isoformat()) == [
        early,
        late,
    ]
    # A time without a zone is read as UTC.
    assert ids(since="2026-03-04T12:00:00") == [late]
    assert ids(since="2026-03-04T12:00:01") == []
    assert client.get(url, params={"source": "sensor"}).status_code == 422
