"""The iSpindel LAN ingest endpoint, through the endpoint.

Every constraint and every 4xx path this release adds is exercised here by
making the request, not by calling a helper -- the T4 runbook rule, and the
reason #296's VARCHAR(32) landmine was found at all.

The request bodies below are the stock iSpindel firmware's HTTP ("generic")
format, field names and capitalisation included.
"""

import itertools
import logging
from datetime import datetime, timezone

import pytest

import Database.Models as models
from Database.Models.fermentation_readings import SOURCE_DEVICE
from rate_limit import limiter
from utils.device_tokens import hash_token


INGEST = "/ingest/ispindel"


def _ispindel_body(token, **overrides):
    """What the firmware posts. No timestamp: it does not send one."""
    body = {
        "name": "iSpindel000",
        "ID": 3735928559,
        "token": token,
        "angle": 55.14,
        "temperature": 21.1,
        "temp_units": "C",
        "battery": 4.05,
        "gravity": 1.0121,
        "interval": 900,
        "RSSI": -47,
    }
    body.update(overrides)
    return body


_BATCH_SEQUENCE = itertools.count(1)


def _make_batch(client, og=1.048):
    """A batch with a recipe, so the chart-data route can derive ABV from OG."""
    number = next(_BATCH_SEQUENCE)
    recipe = client.post(
        "/recipes",
        json={
            # Recipe names are unique since #224 (migration 0047).
            "name": f"Ingest test IPA {number}",
            "version": 1,
            "type": "All Grain",
            "brewer": "Test Brewer",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
            "og": og,
            "fg": 1.012,
        },
    )
    assert recipe.status_code == 201, recipe.text

    resp = client.post(
        "/batches",
        json={
            "recipe_id": recipe.json()["id"],
            "batch_name": f"Ingest test batch {number}",
            "batch_number": number,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 10, 21, 12, 0, 0).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _make_device(client, batch_id=None, **overrides):
    """Create a device and return (id, plaintext token) -- the token once."""
    payload = {
        "name": "Cellar iSpindel",
        "device_type": "ispindel",
        "batch_id": batch_id,
        "is_active": True,
    }
    payload.update(overrides)
    resp = client.post("/devices", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return body["id"], body["token"]


# --- the token is issued once and never readable again ---------------------


def test_create_device_returns_a_token_exactly_once(client):
    device_id, token = _make_device(client)
    assert token and len(token) >= 40

    detail = client.get(f"/devices/{device_id}").json()
    assert "token" not in detail
    assert "api_token" not in detail
    assert detail["has_token"] is True
    assert detail["token_set_at"] is not None

    listed = client.get("/devices").json()
    assert all("token" not in d and "api_token" not in d for d in listed)


def test_the_database_stores_a_digest_not_the_token(client, db_session):
    _, token = _make_device(client)
    device = db_session.query(models.Device).first()
    assert device.token_hash == hash_token(token)
    assert device.token_hash != token
    assert len(device.token_hash) == 64


def test_regenerating_a_token_invalidates_the_old_one(client):
    batch_id = _make_batch(client)
    device_id, old_token = _make_device(client, batch_id=batch_id)

    resp = client.post(f"/devices/{device_id}/token")
    assert resp.status_code == 200, resp.text
    new_token = resp.json()["token"]
    assert new_token != old_token

    assert client.post(INGEST, json=_ispindel_body(old_token)).status_code == 401
    assert client.post(INGEST, json=_ispindel_body(new_token)).status_code == 200


def test_create_device_tells_the_caller_where_to_post(client):
    _, _ = _make_device(client)
    resp = client.post("/devices", json={"name": "B", "device_type": "ispindel"})
    # The full path a device is configured with, not the router-relative one.
    assert resp.json()["ingest_path"] == "/api/ingest/ispindel"


# --- the happy path --------------------------------------------------------


def test_a_reading_lands_on_the_assigned_batch(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)

    resp = client.post(INGEST, json=_ispindel_body(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "stored"
    assert body["batch_id"] == batch_id
    assert body["gravity"] == pytest.approx(1.0121)
    assert body["temperature"] == pytest.approx(21.1)

    readings = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert len(readings) == 1
    assert readings[0]["source"] == SOURCE_DEVICE
    assert readings[0]["gravity"] == pytest.approx(1.0121)


def test_a_stored_reading_reaches_the_chart(client):
    """The charts are the whole point; nothing new was built for them."""
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)
    client.post(INGEST, json=_ispindel_body(token))

    chart = client.get(f"/batches/{batch_id}/fermentation/chart-data").json()
    assert len(chart["timestamps"]) == 1
    assert chart["gravity"] == [pytest.approx(1.0121)]
    assert chart["temperature"] == [pytest.approx(21.1)]


def test_the_raw_blob_keeps_the_extras_and_drops_the_token(client, db_session):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)
    client.post(
        INGEST, json=_ispindel_body(token, **{"unknown_firmware_field": 7})
    )

    reading = db_session.query(models.FermentationReadings).one()
    assert reading.raw["angle"] == pytest.approx(55.14)
    assert reading.raw["battery"] == pytest.approx(4.05)
    assert reading.raw["rssi"] == -47
    assert reading.raw["interval"] == 900
    assert reading.raw["device_name"] == "iSpindel000"
    assert reading.raw["extra"] == {"unknown_firmware_field": 7}
    # The credential must not be recoverable from a database dump.
    assert token not in str(reading.raw)
    assert "token" not in reading.raw


def test_the_token_may_be_sent_as_a_bearer_header(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)
    body = _ispindel_body(token)
    del body["token"]

    resp = client.post(
        INGEST, json=body, headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "stored"


def test_contact_advances_last_seen(client, db_session):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    assert client.get(f"/devices/{device_id}").json()["last_seen_at"] is None

    client.post(INGEST, json=_ispindel_body(token))
    assert client.get(f"/devices/{device_id}").json()["last_seen_at"] is not None


# --- units: declared, never guessed ---------------------------------------


def test_a_plato_device_is_stored_as_specific_gravity(client):
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"gravity_unit": "plato"}
    )

    resp = client.post(INGEST, json=_ispindel_body(token, gravity=10.0))
    assert resp.json()["gravity"] == pytest.approx(1.04003, abs=5e-5)


def test_a_low_plato_reading_is_not_mistaken_for_specific_gravity(client):
    """2.0 P is a terminal gravity. A magnitude heuristic would store 1.002."""
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"gravity_unit": "plato"}
    )

    resp = client.post(INGEST, json=_ispindel_body(token, gravity=2.0))
    assert resp.json()["gravity"] == pytest.approx(1.00778, abs=5e-5)


def test_fahrenheit_is_stored_as_celsius(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)

    resp = client.post(
        INGEST, json=_ispindel_body(token, temperature=68.0, temp_units="F")
    )
    assert resp.json()["temperature"] == pytest.approx(20.0)


def test_kelvin_is_stored_as_celsius(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)

    resp = client.post(
        INGEST, json=_ispindel_body(token, temperature=293.15, temp_units="K")
    )
    assert resp.json()["temperature"] == pytest.approx(20.0)


def test_the_received_values_and_units_are_kept(client, db_session):
    """A mis-set unit has to be recoverable, not silently baked in."""
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"gravity_unit": "plato"}
    )
    client.post(
        INGEST, json=_ispindel_body(token, gravity=10.0, temperature=68.0,
                                    temp_units="F")
    )

    raw = db_session.query(models.FermentationReadings).one().raw
    assert raw["gravity_received"] == pytest.approx(10.0)
    assert raw["gravity_unit"] == "plato"
    assert raw["temperature_received"] == pytest.approx(68.0)
    assert raw["temp_units"] == "F"


def test_a_missing_gravity_is_stored_as_missing_not_zero(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)
    body = _ispindel_body(token)
    del body["gravity"]

    resp = client.post(INGEST, json=body)
    assert resp.status_code == 200, resp.text
    assert resp.json()["gravity"] is None
    readings = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert readings[0]["gravity"] is None


# --- authentication: one 401 for every failure -----------------------------


def test_a_wrong_token_is_rejected(client):
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id)

    resp = client.post(INGEST, json=_ispindel_body("not-the-right-token"))
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid device token"


def test_a_missing_token_is_rejected(client):
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id)
    body = _ispindel_body("x")
    del body["token"]

    resp = client.post(INGEST, json=body)
    assert resp.status_code == 401


def test_an_empty_token_is_rejected(client):
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id)

    assert client.post(INGEST, json=_ispindel_body("")).status_code == 401


def test_an_unknown_device_is_rejected_identically(client):
    """No device at all answers exactly what a wrong token answers.

    Otherwise the endpoint becomes an oracle for which tokens exist.
    """
    unknown = client.post(INGEST, json=_ispindel_body("a" * 43))
    assert unknown.status_code == 401
    assert unknown.json()["detail"] == "Invalid device token"


def test_a_rejected_request_stores_nothing(client, db_session):
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id)
    client.post(INGEST, json=_ispindel_body("wrong"))
    assert db_session.query(models.FermentationReadings).count() == 0


def test_the_device_name_is_not_a_credential(client):
    """A correct device name with a wrong token gets nowhere."""
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id, name="iSpindel000")

    resp = client.post(
        INGEST, json=_ispindel_body("wrong-token", name="iSpindel000")
    )
    assert resp.status_code == 401


# --- a refusal is worth a log line, and the log line is worth auditing -----
#
# A review follow-up. This is the one route an unauthenticated caller can reach,
# so a refused token is the signal that something is pointed at it wrongly -- a
# device with a stale token after a regenerate, or something scanning. It is
# also the single most dangerous line in the file to write carelessly.


def test_a_refused_token_is_logged_with_its_source(client, caplog):
    batch_id = _make_batch(client)
    _make_device(client, batch_id=batch_id)

    with caplog.at_level(logging.WARNING):
        assert client.post(INGEST, json=_ispindel_body("wrong-token")).status_code == 401

    refusals = [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and "result=refused" in r.getMessage()
    ]
    assert len(refusals) == 1, refusals
    # TestClient's own client address. In production this is the device's LAN
    # address, or the reverse proxy's when the request came in from outside --
    # which is itself the interesting distinction.
    assert "source=testclient" in refusals[0]


def test_a_missing_token_is_logged_too(client, caplog):
    """Every refusal reason logs, matching the single 401 the caller gets."""
    with caplog.at_level(logging.WARNING):
        body = _ispindel_body(None)
        body.pop("token")
        assert client.post(INGEST, json=body).status_code == 401

    assert any("result=refused" in r.getMessage() for r in caplog.records)


def test_the_refused_token_is_not_in_the_log(client, caplog):
    """Neither the token, nor its digest, nor a prefix of either.

    A log file is read by more eyes and kept in more places than the database,
    and a digest is enough to recognise a token that is in use elsewhere.
    """
    batch_id = _make_batch(client)
    _device_id, good_token = _make_device(client, batch_id=batch_id)
    secret = "sup3rSecretTokenThatMustNotBeLogged"

    with caplog.at_level(logging.DEBUG):
        client.post(INGEST, json=_ispindel_body(secret))
        client.post(INGEST, json=_ispindel_body(good_token[:-1] + "x"))

    assert secret not in caplog.text
    assert hash_token(secret) not in caplog.text
    assert hash_token(secret)[:8] not in caplog.text
    assert good_token[:-1] not in caplog.text


def test_a_refused_bearer_token_is_not_in_the_log(client, caplog):
    """The header spelling has to be as careful as the body spelling."""
    secret = "sup3rSecretBearerTokenThatMustNotBeLogged"
    body = _ispindel_body(None)
    body.pop("token")

    with caplog.at_level(logging.DEBUG):
        resp = client.post(
            INGEST, json=body, headers={"Authorization": f"Bearer {secret}"}
        )

    assert resp.status_code == 401
    assert secret not in caplog.text


# --- the refusals ----------------------------------------------------------


def test_an_unassigned_device_is_refused_with_409(client, db_session):
    device_id, token = _make_device(client, batch_id=None)

    resp = client.post(INGEST, json=_ispindel_body(token))
    assert resp.status_code == 409
    assert "not assigned to a batch" in resp.json()["detail"]
    assert db_session.query(models.FermentationReadings).count() == 0


def test_an_unassigned_device_still_advances_last_seen(client):
    """Refusing the reading must not lose the signal that it is alive."""
    device_id, token = _make_device(client, batch_id=None)
    client.post(INGEST, json=_ispindel_body(token))

    assert client.get(f"/devices/{device_id}").json()["last_seen_at"] is not None


def test_an_inactive_device_is_ignored(client, db_session):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id, is_active=False)

    resp = client.post(INGEST, json=_ispindel_body(token))
    assert resp.status_code == 200
    assert resp.json()["status"] == "ignored"
    assert db_session.query(models.FermentationReadings).count() == 0


def test_a_device_of_another_type_is_refused(client):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id, device_type="tilt")

    resp = client.post(INGEST, json=_ispindel_body(token))
    assert resp.status_code == 409
    assert "not configured as an iSpindel" in resp.json()["detail"]


# --- idempotency -----------------------------------------------------------


def test_a_repeat_inside_the_window_does_not_duplicate(client, db_session):
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)

    first = client.post(INGEST, json=_ispindel_body(token))
    second = client.post(INGEST, json=_ispindel_body(token, gravity=1.0100))

    assert first.json()["status"] == "stored"
    assert second.status_code == 200
    assert second.json()["status"] == "ignored"
    assert "less than" in second.json()["reason"]
    assert db_session.query(models.FermentationReadings).count() == 1
    # The stored value is the first one; the duplicate changed nothing.
    assert db_session.query(models.FermentationReadings).one().gravity == (
        pytest.approx(1.0121)
    )


def test_the_dedupe_window_is_per_device(client, db_session):
    """Two devices on one batch must not silence each other."""
    batch_id = _make_batch(client)
    _, token_a = _make_device(client, batch_id=batch_id, name="A")
    _, token_b = _make_device(client, batch_id=batch_id, name="B")

    assert client.post(INGEST, json=_ispindel_body(token_a)).json()["status"] == (
        "stored"
    )
    assert client.post(INGEST, json=_ispindel_body(token_b)).json()["status"] == (
        "stored"
    )
    assert db_session.query(models.FermentationReadings).count() == 2


def test_a_zero_window_accepts_consecutive_readings(
    client, db_session, monkeypatch
):
    """Turning the window off leaves only the per-second unique index.

    The clock is pinned (#407). With the window off, "the same second" is the
    whole of what this test is about -- and two real HTTP requests are free to
    straddle a wall-clock second, which stored the second reading and failed
    CI once on release 9. ``utcnow`` is what the endpoint stamps a reading
    with and what the unique index is on, so fixing it is fixing exactly the
    thing the test means by "consecutive", and nothing about the rule it
    asserts changes.
    """
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"min_interval_seconds": 0}
    )

    fixed = datetime(2026, 10, 21, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr("api.endpoints.device_ingest.utcnow", lambda: fixed)

    first = client.post(INGEST, json=_ispindel_body(token))
    second = client.post(INGEST, json=_ispindel_body(token))

    assert first.json()["status"] == "stored"
    # Same second -> the partial unique index catches it instead.
    assert second.status_code == 200
    assert second.json()["status"] == "ignored"
    assert db_session.query(models.FermentationReadings).count() == 1


def test_a_zero_window_stores_the_next_second(client, db_session, monkeypatch):
    """The other half of the rule, and why the test above needs a fixed clock.

    With the window off, a reading one second later is a *different* reading
    and is stored. That is exactly what happened to the test above when its
    two requests landed either side of a second boundary -- so this pins the
    behaviour deliberately instead of leaving it to be rediscovered by a red
    CI run (#407).
    """
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"min_interval_seconds": 0}
    )

    clock = iter(
        [
            datetime(2026, 10, 21, 12, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 10, 21, 12, 0, 1, tzinfo=timezone.utc),
        ]
    )
    monkeypatch.setattr("api.endpoints.device_ingest.utcnow", lambda: next(clock))

    assert client.post(INGEST, json=_ispindel_body(token)).json()["status"] == (
        "stored"
    )
    assert client.post(INGEST, json=_ispindel_body(token)).json()["status"] == (
        "stored"
    )
    assert db_session.query(models.FermentationReadings).count() == 2


def test_an_absurd_window_is_clamped_not_trusted(client, db_session):
    batch_id = _make_batch(client)
    _, token = _make_device(
        client,
        batch_id=batch_id,
        configuration={"min_interval_seconds": 10_000_000},
    )
    client.post(INGEST, json=_ispindel_body(token))
    assert db_session.query(models.FermentationReadings).count() == 1


def test_a_nonsense_window_falls_back_to_the_default(client, db_session):
    batch_id = _make_batch(client)
    _, token = _make_device(
        client, batch_id=batch_id, configuration={"min_interval_seconds": "soon"}
    )
    assert client.post(INGEST, json=_ispindel_body(token)).json()["status"] == (
        "stored"
    )
    assert client.post(INGEST, json=_ispindel_body(token)).json()["status"] == (
        "ignored"
    )
    assert db_session.query(models.FermentationReadings).count() == 1


def test_the_manual_path_is_unaffected_by_the_device_unique_index(client):
    """Two hand-entered readings at the same instant stay legal.

    This is why the unique index is partial (WHERE device_id IS NOT NULL).
    """
    batch_id = _make_batch(client)
    stamp = "2026-10-21T12:00:00Z"
    for _ in range(2):
        resp = client.post(
            f"/batches/{batch_id}/fermentation/readings",
            json={"timestamp": stamp, "gravity": 1.030},
        )
        assert resp.status_code == 201, resp.text

    readings = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert len(readings) == 2
    assert all(r["source"] == "manual" for r in readings)
    assert all(r["device_id"] is None for r in readings)


# --- rate limit ------------------------------------------------------------


@pytest.fixture
def rate_limiting_enabled():
    limiter.reset()
    limiter.enabled = True
    try:
        yield
    finally:
        limiter.enabled = False
        limiter.reset()


def test_the_ingest_endpoint_answers_429_when_hammered(
    client, rate_limiting_enabled
):
    """The one unauthenticated path is capped. 30/minute by default."""
    batch_id = _make_batch(client)
    _, token = _make_device(client, batch_id=batch_id)

    statuses = [
        client.post(INGEST, json=_ispindel_body(token)).status_code
        for _ in range(40)
    ]
    assert 429 in statuses
    # And the cap bites before 40 requests, not at the very end by luck.
    assert statuses.index(429) <= 31


def test_a_rejected_token_still_counts_against_the_limit(
    client, rate_limiting_enabled
):
    """Otherwise an unauthenticated caller gets an unlimited guessing budget."""
    statuses = [
        client.post(INGEST, json=_ispindel_body("wrong")).status_code
        for _ in range(40)
    ]
    assert 429 in statuses


# --- deleting things -------------------------------------------------------


def test_deleting_a_device_keeps_its_readings(client, db_session):
    """ON DELETE SET NULL: the hardware goes, the measurements stay."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    client.post(INGEST, json=_ispindel_body(token))

    assert client.delete(f"/devices/{device_id}").status_code == 204

    readings = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert len(readings) == 1
    assert readings[0]["device_id"] is None
    assert readings[0]["source"] == SOURCE_DEVICE


# --- assignment history ----------------------------------------------------


def test_assigning_a_device_records_history(client):
    batch_a = _make_batch(client)
    batch_b = _make_batch(client)
    device_id, _ = _make_device(client, batch_id=batch_a)

    resp = client.put(f"/devices/{device_id}", json={"batch_id": batch_b})
    assert resp.status_code == 200, resp.text

    history = client.get(f"/devices/{device_id}/assignments").json()
    assert len(history) == 2
    assert history[0]["batch_id"] == batch_b
    assert history[0]["unassigned_at"] is None
    assert history[1]["batch_id"] == batch_a
    assert history[1]["unassigned_at"] is not None


def test_unassigning_closes_the_open_row_and_opens_none(client):
    batch_id = _make_batch(client)
    device_id, _ = _make_device(client, batch_id=batch_id)

    client.put(f"/devices/{device_id}", json={"batch_id": None})

    history = client.get(f"/devices/{device_id}/assignments").json()
    assert len(history) == 1
    assert history[0]["unassigned_at"] is not None


def test_reassigning_to_the_same_batch_adds_no_history(client):
    batch_id = _make_batch(client)
    device_id, _ = _make_device(client, batch_id=batch_id)

    client.put(f"/devices/{device_id}", json={"batch_id": batch_id})

    assert len(client.get(f"/devices/{device_id}/assignments").json()) == 1


def test_a_device_cannot_be_assigned_to_a_batch_that_does_not_exist(client):
    device_id, _ = _make_device(client)
    resp = client.put(f"/devices/{device_id}", json={"batch_id": 999999})
    assert resp.status_code == 404

    resp = client.post(
        "/devices",
        json={"name": "X", "device_type": "ispindel", "batch_id": 999999},
    )
    assert resp.status_code == 404


def test_devices_can_be_filtered_by_batch(client):
    """What a batch's fermentation tab asks: who feeds this batch?"""
    batch_a = _make_batch(client)
    batch_b = _make_batch(client)
    _make_device(client, batch_id=batch_a, name="On A")
    _make_device(client, batch_id=batch_b, name="On B")

    on_a = client.get(f"/devices?batch_id={batch_a}").json()
    assert [d["name"] for d in on_a] == ["On A"]


# --- a device needs a usable name -----------------------------------------
#
# Found by driving the Add Device dialog end to end for the screenshots: the
# dialog created devices with an empty name, and the API accepted them. Two
# separate defects, one on each side; this is the API half.


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_a_device_cannot_be_created_without_a_name(client, name):
    """The name is the card title, the fermentation-tab label and the only
    identifier in every ingest log line. A blank one makes all three unreadable.
    """
    resp = client.post("/devices", json={"name": name, "device_type": "ispindel"})
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize("device_type", ["", "  "])
def test_a_device_cannot_be_created_without_a_type(client, device_type):
    resp = client.post("/devices", json={"name": "Named", "device_type": device_type})
    assert resp.status_code == 422, resp.text


def test_a_device_name_cannot_be_blanked_by_an_update(client):
    device_id, _ = _make_device(client)
    assert client.put(f"/devices/{device_id}", json={"name": "  "}).status_code == 422
    assert client.get(f"/devices/{device_id}").json()["name"] == "Cellar iSpindel"


def test_surrounding_whitespace_is_stripped_rather_than_stored(client):
    resp = client.post(
        "/devices", json={"name": "  Padded iSpindel  ", "device_type": " ispindel "}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Padded iSpindel"
    assert resp.json()["device_type"] == "ispindel"


def test_reading_a_device_whose_stored_name_is_blank_still_works(client, db_session):
    """The response schema must render what is there, not re-validate it.

    Rows like this exist on the preview from before the rule above. A response
    model with the same constraint as the request would turn them into a 500 on
    read -- the mistake #219 T4 found twice with `HopBase.inventory`.
    """
    db_session.add(models.Device(name="", device_type="ispindel", is_active=True))
    db_session.commit()

    assert client.get("/devices").status_code == 200
    stored = db_session.query(models.Device).filter(models.Device.name == "").one()
    assert client.get(f"/devices/{stored.id}").status_code == 200
