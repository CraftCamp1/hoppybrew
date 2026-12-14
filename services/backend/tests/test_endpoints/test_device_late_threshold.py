"""When a device counts as late, as the device responses say it (#563).

The fermentation tab read ``configuration.update_interval``, which nothing
writes, so every device was "longer ago than expected" after a fixed 45
minutes -- an iSpindel set to report hourly was late between every pair of
readings. The iSpindel already sends its own ``interval`` with every reading,
and ``modules/device_quiet`` already turns that into the threshold the
dashboard and the ntfy alert use. The device responses now carry it, so the
page uses the same rule instead of a fourth one.

Driven through the real ingest route, so the interval comes from where the
device actually puts it.
"""

from datetime import datetime

from modules import device_quiet

INGEST = "/ingest/ispindel"


def _batch(client):
    recipe = client.post(
        "/recipes",
        json={
            "name": "Late threshold IPA",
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
    batch = client.post(
        "/batches",
        json={
            "recipe_id": recipe.json()["id"],
            "batch_name": "Late threshold batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 12, 1, 12, 0, 0).isoformat(),
        },
    )
    assert batch.status_code == 201, batch.text
    return batch.json()["id"]


def _device(client, batch_id=None):
    resp = client.post(
        "/devices",
        json={"name": "Cellar iSpindel", "device_type": "ispindel", "batch_id": batch_id},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _report(client, token, interval):
    body = {
        "name": "iSpindel000",
        "ID": 3735928559,
        "token": token,
        "angle": 55.14,
        "temperature": 21.1,
        "temp_units": "C",
        "battery": 4.05,
        "gravity": 1.0121,
        "RSSI": -47,
    }
    if interval is not None:
        body["interval"] = interval
    resp = client.post(INGEST, json=body)
    assert resp.status_code == 200, resp.text


def test_a_new_device_has_no_interval_and_waits_an_hour(client):
    created = _device(client)
    assert created["reported_interval_seconds"] is None
    assert created["quiet_after_seconds"] == 3600

    shown = client.get(f"/devices/{created['id']}").json()
    assert shown["reported_interval_seconds"] is None
    assert shown["quiet_after_seconds"] == 3600


def test_an_hourly_ispindel_is_late_after_three_hours_not_45_minutes(client):
    batch_id = _batch(client)
    created = _device(client, batch_id)
    _report(client, created["token"], interval=3600)

    listed = client.get("/devices", params={"batch_id": batch_id}).json()
    assert len(listed) == 1
    assert listed[0]["reported_interval_seconds"] == 3600
    assert listed[0]["quiet_after_seconds"] == 3 * 3600


def test_the_threshold_is_the_one_the_dashboard_and_ntfy_use(client):
    batch_id = _batch(client)
    created = _device(client, batch_id)
    _report(client, created["token"], interval=900)

    shown = client.get(f"/devices/{created['id']}").json()
    expected = device_quiet.quiet_after(900).total_seconds()
    assert shown["quiet_after_seconds"] == expected == 45 * 60


def test_a_fast_device_still_gets_the_ten_minute_floor(client):
    batch_id = _batch(client)
    created = _device(client, batch_id)
    _report(client, created["token"], interval=60)

    shown = client.get(f"/devices/{created['id']}").json()
    assert shown["reported_interval_seconds"] == 60
    assert shown["quiet_after_seconds"] == 600


def test_a_reading_without_an_interval_falls_back_to_an_hour(client):
    batch_id = _batch(client)
    created = _device(client, batch_id)
    _report(client, created["token"], interval=None)

    shown = client.get(f"/devices/{created['id']}").json()
    assert shown["reported_interval_seconds"] is None
    assert shown["quiet_after_seconds"] == 3600


def test_the_update_response_carries_it_too(client):
    batch_id = _batch(client)
    created = _device(client, batch_id)
    _report(client, created["token"], interval=1800)

    updated = client.put(f"/devices/{created['id']}", json={"description": "Moved"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["quiet_after_seconds"] == 3 * 1800
    # The delete answers 204 with no body since #233, so there is nothing
    # left for it to carry.
