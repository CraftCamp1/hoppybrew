"""Per-device calibration through the API and the ingest path.

Batch 34, 7 Dec 2026: two iSpindels floating in wort of OG 1.060 read 1.078
and 1.080 on the firmware's default polynomial. These tests drive the brewer's
fix end to end -- tell HoppyBrew "this reading is 1.060", have new readings
come in calibrated, and recompute the ones already stored.
"""

import itertools
from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules.unit_conversions import plato_to_sg

INGEST = "/ingest/ispindel"
DEFAULT = "-0.00031*tilt^2+0.557*tilt-14.054"
TILT_A = 61.97405  # iSpindel 1 in FermZilla A, 7 Dec 2026 17:47

_SEQUENCE = itertools.count(1)


def _make_batch(client):
    number = next(_SEQUENCE)
    recipe = client.post(
        "/recipes",
        json={
            "name": f"Calibration test IPA {number}",
            "version": 1,
            "type": "All Grain",
            "brewer": "Test Brewer",
            "batch_size": 50.0,
            "boil_size": 59.0,
            "boil_time": 60,
            "og": 1.060,
            "fg": 1.015,
        },
    )
    assert recipe.status_code == 201, recipe.text
    resp = client.post(
        "/batches",
        json={
            "recipe_id": recipe.json()["id"],
            "batch_name": f"Calibration test batch {number}",
            "batch_number": 900 + number,
            "batch_size": 50.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 12, 6, 12, 0, 0).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _make_device(client, batch_id):
    resp = client.post(
        "/devices",
        json={
            "name": "iSpindel 1 - FermZilla A",
            "device_type": "ispindel",
            "batch_id": batch_id,
            "is_active": True,
            "calibration_data": {"polynomial": DEFAULT, "output": "plato", "temp_units": "C"},
            "configuration": {"gravity_unit": "plato", "min_interval_seconds": 0},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"], resp.json()["token"]


def _plato(tilt):
    return -0.00031 * tilt**2 + 0.557 * tilt - 14.054


def _body(token, tilt, **overrides):
    """What the firmware posts: its own gravity, in Plato, from its polynomial."""
    body = {
        "name": "iSpindel_1",
        "ID": 6182275,
        "token": token,
        "angle": tilt,
        "temperature": 17.0,
        "temp_units": "C",
        "battery": 4.1,
        "gravity": _plato(tilt),
        "interval": 900,
        "RSSI": -60,
    }
    body.update(overrides)
    return body


def _stored(db_session, device_id, when, tilt, batch_id):
    """A reading as the ingest path stored it before any calibration existed."""
    reading = models.FermentationReadings(
        batch_id=batch_id,
        device_id=device_id,
        source="device",
        timestamp=when,
        gravity=plato_to_sg(_plato(tilt)),
        temperature=17.0,
        raw={"angle": tilt, "gravity_received": _plato(tilt), "gravity_unit": "plato"},
    )
    db_session.add(reading)
    db_session.commit()
    return reading


@pytest.fixture(autouse=True)
def _ticking_clock(monkeypatch):
    """A minute per ingest, so two posts in one test never share a second.

    The per-device unique index is on (device_id, timestamp) to the second;
    without this, a fast test machine turns the second post into a duplicate.
    """
    start = datetime(2026, 12, 7, 17, 0, tzinfo=timezone.utc)
    clock = (start + timedelta(minutes=i) for i in itertools.count())
    monkeypatch.setattr("api.endpoints.device_ingest.utcnow", lambda: next(clock))


@pytest.fixture
def floating(client, db_session):
    """A device on a batch with one reading floating in 1.060 wort."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id)
    resp = client.post(INGEST, json=_body(token, TILT_A))
    assert resp.status_code == 200, resp.text
    assert resp.json()["gravity"] == pytest.approx(1.0798, abs=1e-4)
    return batch_id, device_id, token


def test_no_calibration_reports_the_device_polynomial(client, floating):
    _, device_id, _ = floating
    body = client.get(f"/devices/{device_id}/calibration").json()
    assert body["fit"] is None
    assert body["device_polynomial"] == DEFAULT
    assert body["device_polynomial_unit"] == "plato"


def test_one_point_from_the_latest_reading(client, db_session, floating):
    """The brewer's flow: "what it reads now is 1.060"."""
    _, device_id, _ = floating
    resp = client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"from_latest_reading": True, "gravity_sg": 1.060, "note": "OG"}]},
    )
    assert resp.status_code == 200, resp.text
    fit = resp.json()["fit"]
    assert fit["method"] == "offset"
    assert fit["base_polynomial"] == DEFAULT
    assert fit["formula"].startswith("Plato = ")
    [point] = fit["points"]
    assert point["angle"] == pytest.approx(TILT_A)
    assert point["source"] == "latest_reading"
    assert point["reading_id"] is not None
    assert point["note"] == "OG"
    assert point["predicted_sg"] == pytest.approx(1.060, abs=1e-9)
    assert point["residual_sg"] == pytest.approx(0.0, abs=1e-9)

    # The device's own polynomial is still on record beside the fit.
    device = db_session.get(models.Device, device_id)
    db_session.refresh(device)
    assert device.calibration_data["polynomial"] == DEFAULT
    assert device.calibration_data["fit"]["method"] == "offset"


def test_new_readings_are_calibrated(client, db_session, floating):
    _, device_id, token = floating
    client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": TILT_A, "gravity_sg": 1.060}]},
    )
    resp = client.post(INGEST, json=_body(token, TILT_A - 0.5))
    assert resp.status_code == 200, resp.text
    assert resp.json()["gravity"] == pytest.approx(1.0585, abs=5e-4)

    reading = (
        db_session.query(models.FermentationReadings)
        .filter_by(device_id=device_id)
        .order_by(models.FermentationReadings.id.desc())
        .first()
    )
    assert reading.raw["calibrated"] is True
    # What the device sent is kept as sent.
    assert reading.raw["gravity_received"] == pytest.approx(_plato(TILT_A - 0.5))
    assert reading.temperature == pytest.approx(17.0)


def test_without_a_calibration_ingest_is_unchanged(client, db_session, floating):
    _, device_id, token = floating
    resp = client.post(INGEST, json=_body(token, 55.0))
    assert resp.json()["gravity"] == pytest.approx(plato_to_sg(_plato(55.0)))
    reading = (
        db_session.query(models.FermentationReadings)
        .filter_by(device_id=device_id)
        .order_by(models.FermentationReadings.id.desc())
        .first()
    )
    assert "calibrated" not in reading.raw


def test_flat_readings_are_still_stored(client, floating):
    _, device_id, token = floating
    client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": TILT_A, "gravity_sg": 1.060}]},
    )
    resp = client.post(INGEST, json=_body(token, 89.3))
    assert resp.status_code == 200
    assert resp.json()["status"] == "stored"


def test_latest_reading_lying_flat_is_refused(client, floating):
    _, device_id, token = floating
    client.post(INGEST, json=_body(token, 89.3))
    resp = client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"from_latest_reading": True, "gravity_sg": 1.060}]},
    )
    assert resp.status_code == 422
    assert "lying flat" in resp.json()["detail"]


def test_latest_reading_needs_a_reading(client):
    batch_id = _make_batch(client)
    device_id, _ = _make_device(client, batch_id)
    resp = client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"from_latest_reading": True, "gravity_sg": 1.060}]},
    )
    assert resp.status_code == 422
    assert "no reading" in resp.json()["detail"]


@pytest.mark.parametrize(
    "points",
    [
        [],
        [{"gravity_sg": 1.060}],
        [{"angle": 91, "gravity_sg": 1.060}],
        [{"angle": 60, "gravity_sg": 14.7}],
        [{"angle": 60, "gravity_sg": 1.06}, {"angle": 60, "gravity_sg": 1.05}],
        [{"angle": "nan", "gravity_sg": 1.06}],
        [{"angle": True, "gravity_sg": 1.06}],
    ],
)
def test_bad_points_are_refused(client, floating, points):
    _, device_id, _ = floating
    resp = client.put(f"/devices/{device_id}/calibration", json={"points": points})
    assert resp.status_code == 422, resp.text
    assert client.get(f"/devices/{device_id}/calibration").json()["fit"] is None


def test_unknown_device_is_404(client):
    assert client.get("/devices/9999/calibration").status_code == 404
    assert client.put(
        "/devices/9999/calibration", json={"points": [{"angle": 60, "gravity_sg": 1.06}]}
    ).status_code == 404
    assert client.delete("/devices/9999/calibration").status_code == 404
    assert client.post("/devices/9999/calibration/apply").status_code == 404


def test_two_and_three_points(client, floating):
    _, device_id, _ = floating
    two = client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": 25.0, "gravity_sg": 1.000}, {"angle": TILT_A, "gravity_sg": 1.060}]},
    ).json()["fit"]
    assert two["method"] == "linear" and two["unit"] == "sg"
    three = client.put(
        f"/devices/{device_id}/calibration",
        json={
            "points": [
                {"angle": 25.0, "gravity_sg": 1.000},
                {"angle": 45.0, "gravity_sg": 1.030},
                {"angle": TILT_A, "gravity_sg": 1.060},
            ]
        },
    ).json()["fit"]
    assert three["method"] == "quadratic"
    assert len(three["points"]) == 3
    assert all(abs(p["residual_sg"]) < 1e-9 for p in three["points"])


def test_apply_recomputes_stored_readings_and_is_idempotent(client, db_session, floating):
    batch_id, device_id, _ = floating
    base = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)
    older = [_stored(db_session, device_id, base + timedelta(minutes=15 * i), TILT_A - i, batch_id) for i in range(3)]
    manual = models.FermentationReadings(
        batch_id=batch_id, source="manual", timestamp=base, gravity=1.061, ph=5.2
    )
    no_angle = models.FermentationReadings(
        batch_id=batch_id, device_id=device_id, source="device",
        timestamp=base + timedelta(hours=2), gravity=1.07, raw={"battery": 4.0},
    )
    db_session.add_all([manual, no_angle])
    db_session.commit()

    client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": TILT_A, "gravity_sg": 1.060}]},
    )
    first = client.post(f"/devices/{device_id}/calibration/apply", json={"batch_id": batch_id})
    assert first.status_code == 200, first.text
    # The fixture's ingested reading plus the three stored; the one without a
    # tilt is skipped, the manual one is not this device's.
    assert first.json() == {"updated": 4, "skipped": 1, "calibrated": True}

    for reading in older:
        db_session.refresh(reading)
        assert reading.raw["calibrated"] is True
    db_session.refresh(older[0])
    assert older[0].gravity == pytest.approx(1.060, abs=1e-9)
    db_session.refresh(manual)
    db_session.refresh(no_angle)
    assert manual.gravity == 1.061 and manual.ph == 5.2
    assert no_angle.gravity == 1.07

    gravities = [r.gravity for r in older]
    second = client.post(f"/devices/{device_id}/calibration/apply", json={"batch_id": batch_id})
    assert second.json()["updated"] == 4
    for reading in older:
        db_session.refresh(reading)
    assert [r.gravity for r in older] == pytest.approx(gravities)


def test_clear_then_apply_restores_what_the_device_sent(client, db_session, floating):
    batch_id, device_id, _ = floating
    reading = _stored(db_session, device_id, datetime(2026, 12, 7, 19, 0, tzinfo=timezone.utc), 60.0, batch_id)
    sent = reading.gravity
    client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": TILT_A, "gravity_sg": 1.060}]},
    )
    client.post(f"/devices/{device_id}/calibration/apply")
    db_session.refresh(reading)
    assert reading.gravity < sent - 0.015

    cleared = client.delete(f"/devices/{device_id}/calibration")
    assert cleared.status_code == 204
    assert cleared.content == b""
    state = client.get(f"/devices/{device_id}/calibration").json()
    assert state["fit"] is None
    assert state["device_polynomial"] == DEFAULT

    restored = client.post(f"/devices/{device_id}/calibration/apply")
    assert restored.json()["calibrated"] is False
    db_session.refresh(reading)
    assert reading.gravity == pytest.approx(sent)
    assert "calibrated" not in reading.raw


def test_apply_to_an_unknown_batch_is_404(client, floating):
    _, device_id, _ = floating
    resp = client.post(f"/devices/{device_id}/calibration/apply", json={"batch_id": 99999})
    assert resp.status_code == 404


def test_editing_a_device_keeps_its_calibration(client, floating):
    """The settings form PUTs name/type/configuration, never calibration_data."""
    _, device_id, _ = floating
    client.put(
        f"/devices/{device_id}/calibration",
        json={"points": [{"angle": TILT_A, "gravity_sg": 1.060}]},
    )
    resp = client.put(
        f"/devices/{device_id}",
        json={"name": "Renamed", "configuration": {"gravity_unit": "plato"}},
    )
    assert resp.status_code == 200
    assert client.get(f"/devices/{device_id}/calibration").json()["fit"]["method"] == "offset"
