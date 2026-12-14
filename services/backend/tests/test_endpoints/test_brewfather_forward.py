"""Forwarding an iSpindel reading on to Brewfather.

**Nothing in here can reach Brewfather.** Every test posts to a stub HTTP
server on 127.0.0.1 that this module starts and stops itself, so the transcript
is exactly what would have been sent, and a machine with no network runs the
suite unchanged.

The stub is reached by writing the URL straight on to the device row, not
through the API -- the API's allowlist refuses any host but
``log.brewfather.net`` and that is tested in ``test_devices.py`` and
``test_modules/test_brewfather_url.py``. The split is the design: the allowlist
belongs to the boundary where a value enters the database, and the forwarder
posts to what it is given.

Starlette's ``TestClient`` runs a response's background tasks before
``client.post`` returns, so "after the response" is still deterministic here.
"""

import itertools
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

import Database.Models as models
from modules import brewfather_forward
from modules.brewfather_forward import STATUS_FAILED, STATUS_SENT, STATUS_SKIPPED

INGEST = "/ingest/ispindel"

# A plausible-looking logging id that is not one: nothing in this repo, its
# fixtures or its documentation carries a real Brewfather id.
STUB_LOGGING_ID = "stubLoggingId00"


# --- the stub --------------------------------------------------------------


class _Stub:
    """A one-endpoint Brewfather, recording what it is sent."""

    def __init__(self):
        self.received = []
        self.status = 200
        self.delay = 0.0
        self.url = ""

    def last_body(self):
        assert self.received, "the stub was never called"
        return self.received[-1]["body"]


@pytest.fixture
def stub():
    state = _Stub()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            state.received.append(
                {
                    "path": self.path,
                    "raw": raw.decode("utf-8"),
                    "body": json.loads(raw or b"{}"),
                    "content_type": self.headers.get("Content-Type"),
                }
            )
            if state.delay:
                time.sleep(state.delay)
            self.send_response(state.status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):  # keep pytest output readable
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state.url = (
        f"http://127.0.0.1:{server.server_address[1]}/ispindel?id={STUB_LOGGING_ID}"
    )
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# --- fixtures mirroring the real setup -------------------------------------


_SEQUENCE = itertools.count(1)


def _ispindel_body(token, **overrides):
    """The stock firmware's HTTP ("generic") body, field names included."""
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


def _make_batch(client):
    number = next(_SEQUENCE)
    recipe = client.post(
        "/recipes",
        json={
            "name": f"Forward test IPA {number}",
            "version": 1,
            "type": "All Grain",
            "brewer": "Test Brewer",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
            "og": 1.048,
            "fg": 1.012,
        },
    )
    assert recipe.status_code == 201, recipe.text
    resp = client.post(
        "/batches",
        json={
            "recipe_id": recipe.json()["id"],
            "batch_name": f"Forward test batch {number}",
            "batch_number": number,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 10, 21, 12, 0, 0).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _make_device(client, batch_id=None, **overrides):
    payload = {
        "name": "Cellar iSpindel",
        "device_type": "ispindel",
        "batch_id": batch_id,
        "is_active": True,
    }
    payload.update(overrides)
    resp = client.post("/devices", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"], resp.json()["token"]


def _point_at(db_session, device_id, url):
    """Write the destination on to the row, bypassing the API's allowlist.

    This is how a stub is reached at all: the allowlist accepts only
    ``log.brewfather.net``, which is the property the app is supposed to have.
    """
    device = (
        db_session.query(models.Device).filter(models.Device.id == device_id).first()
    )
    device.brewfather_url = url
    db_session.commit()
    return device


def _device_row(db_session, device_id):
    db_session.expire_all()
    return (
        db_session.query(models.Device).filter(models.Device.id == device_id).first()
    )


# --- the happy path -------------------------------------------------------


def test_a_stored_reading_is_forwarded_with_the_firmware_body(client, db_session, stub):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    resp = client.post(INGEST, json=_ispindel_body(token))
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "stored"

    assert len(stub.received) == 1
    call = stub.received[0]
    # The URL's path and query reach Brewfather unchanged: the id in the query
    # is how Brewfather knows whose account this is.
    assert call["path"] == f"/ispindel?id={STUB_LOGGING_ID}"
    assert call["content_type"] == "application/json"

    body = call["body"]
    # The device's own name, untouched: Brewfather identifies the device by it,
    # so his existing Brewfather device and its batch link stay the same.
    assert body["name"] == "iSpindel000"
    assert body["ID"] == 3735928559
    # Gravity and temperature as the firmware sent them, in the device's own
    # units -- not HoppyBrew's converted values. The body Brewfather gets is the
    # body it got before HoppyBrew was in the path.
    assert body["gravity"] == 1.0121
    assert body["temperature"] == 21.1
    assert body["temp_units"] == "C"
    assert body["angle"] == 55.14
    assert body["battery"] == 4.05
    assert body["RSSI"] == -47
    assert body["interval"] == 900


def test_our_token_is_not_in_what_brewfather_receives(client, db_session, stub):
    """The one field that must not travel. It is a credential for HoppyBrew."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    client.post(INGEST, json=_ispindel_body(token))

    assert "token" not in stub.last_body()
    assert token not in stub.received[0]["raw"]


def test_a_successful_forward_is_recorded_on_the_device(client, db_session, stub):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    client.post(INGEST, json=_ispindel_body(token))

    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_SENT
    assert device.last_forward_detail == "HTTP 200"
    assert device.last_forwarded_at is not None

    shown = client.get(f"/devices/{device_id}").json()
    assert shown["last_forward_status"] == "sent"
    assert shown["last_forward_detail"] == "HTTP 200"


def test_extra_firmware_fields_are_passed_through(client, db_session, stub):
    """A firmware fork's unknown key is relayed, not dropped on the floor."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    client.post(INGEST, json=_ispindel_body(token, tilt_corrected=55.2))

    assert stub.last_body()["tilt_corrected"] == 55.2


# --- the rate gate --------------------------------------------------------


def test_a_second_reading_inside_the_window_is_stored_but_not_forwarded(
    client, db_session, stub
):
    """Two real posts, a second apart. HoppyBrew keeps both, Brewfather gets one.

    ``min_interval_seconds: 0`` switches off the *ingest* dedupe so that both
    readings are stored and the forward gate is the only thing being measured.
    The sleep is not decoration: readings carry a per-second unique index per
    device, so two posts inside one second are a duplicate by a different rule
    than the one under test.
    """
    batch_id = _make_batch(client)
    device_id, token = _make_device(
        client, batch_id=batch_id, configuration={"min_interval_seconds": 0}
    )
    _point_at(db_session, device_id, stub.url)

    first = client.post(INGEST, json=_ispindel_body(token))
    time.sleep(1.1)
    second = client.post(INGEST, json=_ispindel_body(token, gravity=1.0100))

    assert first.json()["status"] == "stored"
    assert second.json()["status"] == "stored", "the reading is ours to keep"
    assert len(stub.received) == 1, "Brewfather ignores more than one per 15 min"

    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_SKIPPED
    assert "under 14 min" in device.last_forward_detail
    assert (
        db_session.query(models.FermentationReadings)
        .filter(models.FermentationReadings.device_id == device_id)
        .count()
        == 2
    )


def _age_last_forward(db_session, device_id, seconds):
    """Pretend the last forward attempt was ``seconds`` ago."""
    device = (
        db_session.query(models.Device).filter(models.Device.id == device_id).first()
    )
    device.last_forwarded_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    db_session.commit()


def test_the_gate_opens_again_once_the_window_has_passed(client, db_session, stub):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    _age_last_forward(
        db_session, device_id, brewfather_forward.DEFAULT_MIN_INTERVAL_SECONDS + 1
    )

    client.post(INGEST, json=_ispindel_body(token))

    assert len(stub.received) == 1


def test_the_default_gate_is_under_fifteen_minutes():
    """Why 840 and not 900.

    Brewfather ignores anything logged less than 15 minutes after what it last
    accepted. An ESP8266's deep-sleep clock is not accurate, so a device set to
    900 s posts at roughly 890-930 s. A gate of exactly 900 s would drop the
    early ones here, and the reading after that would land ~1790 s after the
    last forward -- so Brewfather would receive every second reading. Under 15
    minutes, our gate only stops a genuinely over-frequent device and
    Brewfather's own rule stays the authority on what it accepts.
    """
    assert brewfather_forward.DEFAULT_MIN_INTERVAL_SECONDS < 900


def test_a_device_may_set_its_own_gate(client, db_session, stub):
    """A minute-old forward is inside the default window but outside this one."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(
        client,
        batch_id=batch_id,
        configuration={"brewfather_min_interval_seconds": 60},
    )
    _point_at(db_session, device_id, stub.url)
    _age_last_forward(db_session, device_id, 61)

    client.post(INGEST, json=_ispindel_body(token))

    assert len(stub.received) == 1


def test_a_zero_gate_is_clamped_rather_than_obeyed(client, db_session, stub):
    """A configuration mistake must not let us hammer a third party."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(
        client,
        batch_id=batch_id,
        configuration={"brewfather_min_interval_seconds": 0},
    )
    _point_at(db_session, device_id, stub.url)
    _age_last_forward(db_session, device_id, 10)

    client.post(INGEST, json=_ispindel_body(token))

    assert stub.received == [], "clamped to the floor, not switched off"
    assert _device_row(db_session, device_id).last_forward_status == STATUS_SKIPPED


# --- failure never touches the reading ------------------------------------


def _assert_reading_survived(client, db_session, device_id, response):
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "stored"
    assert (
        db_session.query(models.FermentationReadings)
        .filter(models.FermentationReadings.device_id == device_id)
        .count()
        == 1
    )


def test_a_503_from_brewfather_still_stores_and_answers_the_device(
    client, db_session, stub, caplog
):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    stub.status = 503

    with caplog.at_level(logging.WARNING):
        resp = client.post(INGEST, json=_ispindel_body(token))

    _assert_reading_survived(client, db_session, device_id, resp)
    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_FAILED
    assert device.last_forward_detail == "HTTP 503"

    warnings = [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and "brewfather forward" in r.getMessage()
    ]
    assert len(warnings) == 1, warnings
    assert "Cellar iSpindel" in warnings[0]
    assert "503" in warnings[0]


def test_a_timeout_still_stores_and_answers_the_device(
    client, db_session, stub, monkeypatch, caplog
):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    # The real read timeout is 5 s; shortened here so the suite does not wait.
    monkeypatch.setattr(brewfather_forward, "READ_TIMEOUT_SECONDS", 0.3)
    stub.delay = 2.0

    with caplog.at_level(logging.WARNING):
        resp = client.post(INGEST, json=_ispindel_body(token))

    _assert_reading_survived(client, db_session, device_id, resp)
    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_FAILED
    assert "no answer" in device.last_forward_detail


def test_brewfather_not_listening_still_stores_and_answers_the_device(
    client, db_session, caplog
):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    # Port 1 on localhost: nothing is there, and the refusal is immediate.
    _point_at(db_session, device_id, "http://127.0.0.1:1/ispindel?id=nobody")

    with caplog.at_level(logging.WARNING):
        resp = client.post(INGEST, json=_ispindel_body(token))

    _assert_reading_survived(client, db_session, device_id, resp)
    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_FAILED
    assert device.last_forward_detail == "could not connect to Brewfather"


def test_a_failed_forward_is_not_retried(client, db_session, stub):
    """One reading, one attempt. The next reading is 15 minutes away."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    stub.status = 500

    client.post(INGEST, json=_ispindel_body(token))

    assert len(stub.received) == 1


def test_a_redirect_is_not_followed(client, db_session, stub):
    """A redirect would move the destination after it had been validated."""
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    stub.status = 302

    resp = client.post(INGEST, json=_ispindel_body(token))

    assert resp.json()["status"] == "stored"
    assert len(stub.received) == 1
    device = _device_row(db_session, device_id)
    assert device.last_forward_status == STATUS_FAILED
    assert device.last_forward_detail == "HTTP 302"


# --- off means off --------------------------------------------------------


def test_a_device_without_a_url_makes_no_outbound_call(
    client, db_session, monkeypatch
):
    """The default state, and live's only state so far: nothing leaves."""

    def _refuse(*args, **kwargs):
        raise AssertionError("no outbound call may be made for this device")

    monkeypatch.setattr(requests, "post", _refuse)

    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)

    resp = client.post(INGEST, json=_ispindel_body(token))

    assert resp.json()["status"] == "stored"
    device = _device_row(db_session, device_id)
    assert device.has_brewfather_url is False
    assert device.last_forwarded_at is None
    assert device.last_forward_status is None


def test_an_inactive_device_forwards_nothing(client, db_session, stub):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id, is_active=False)
    _point_at(db_session, device_id, stub.url)

    resp = client.post(INGEST, json=_ispindel_body(token))

    assert resp.json()["status"] == "ignored"
    assert stub.received == []


def test_clearing_the_url_stops_forwarding_and_forgets_the_state(
    client, db_session, stub
):
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)
    client.post(INGEST, json=_ispindel_body(token))
    assert len(stub.received) == 1

    cleared = client.put(f"/devices/{device_id}", json={"brewfather_url": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["has_brewfather_url"] is False
    assert cleared.json()["brewfather_url_masked"] is None
    # No stale "sent 12:15" against a destination that is no longer configured.
    assert cleared.json()["last_forward_status"] is None
    assert cleared.json()["last_forwarded_at"] is None

    client.post(INGEST, json=_ispindel_body(token, gravity=1.0100))
    assert len(stub.received) == 1


# --- the unassigned device, which is the interesting one ------------------


def test_a_reading_we_cannot_store_is_still_forwarded(client, db_session, stub):
    """A gap on HoppyBrew's side must not cost him his Brewfather history.

    The device is not assigned to a batch, so there is nowhere here to put the
    reading and the device is told so -- but Brewfather was receiving these
    readings before HoppyBrew was in the path, and it still does.
    """
    device_id, token = _make_device(client, batch_id=None)
    _point_at(db_session, device_id, stub.url)

    resp = client.post(INGEST, json=_ispindel_body(token))

    assert resp.status_code == 409
    assert "not assigned to a batch" in resp.json()["detail"]
    assert len(stub.received) == 1
    assert stub.last_body()["gravity"] == 1.0121
    assert _device_row(db_session, device_id).last_forward_status == STATUS_SENT


# --- the URL is a credential ---------------------------------------------


def test_no_endpoint_returns_the_url(client, db_session, stub):
    batch_id = _make_batch(client)
    device_id, _token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    detail = client.get(f"/devices/{device_id}")
    listed = client.get("/devices")

    for response in (detail, listed):
        assert STUB_LOGGING_ID not in response.text
    # Not "the key is absent from this payload" but "no field carries it": the
    # response schema has no ``brewfather_url`` at all, only the masked form.
    assert "brewfather_url" not in detail.json()
    assert all("brewfather_url" not in d for d in listed.json())

    assert detail.json()["has_brewfather_url"] is True
    masked = detail.json()["brewfather_url_masked"]
    assert masked.startswith("127.0.0.1/ispindel?id=...")
    assert STUB_LOGGING_ID[:-4] not in masked


def test_the_url_never_reaches_the_log(client, db_session, stub, caplog):
    """Not on success, not on failure, and not inside an exception message.

    ``requests`` puts the full request URL into its own exception messages,
    which is why failures are reported by exception class instead.
    """
    batch_id = _make_batch(client)
    device_id, token = _make_device(client, batch_id=batch_id)
    _point_at(db_session, device_id, stub.url)

    with caplog.at_level(logging.DEBUG):
        client.post(INGEST, json=_ispindel_body(token))
        client.put(f"/devices/{device_id}", json={"brewfather_url": None})
        _point_at(db_session, device_id, "http://127.0.0.1:1/ispindel?id=nobody")
        client.post(INGEST, json=_ispindel_body(token, gravity=1.01))

    assert STUB_LOGGING_ID not in caplog.text
    assert "id=nobody" not in caplog.text
    assert "/ispindel?id=" not in caplog.text
