"""Hiding bad readings without deleting them, and acting on many at once (0075).

Batch 34 (7 Dec 2026): an iSpindel reports every 15 minutes whatever is
happening to it -- lifted out to look at, moved between FermZillas, shaken
while dry hopping. Those readings are real rows with a real tilt (which a later
calibration recomputes from), so the brewer needs a reversible "leave this off
the chart" as well as delete, and a way to do it for a whole stretch of time on
one fermenter.
"""

from datetime import datetime, timedelta, timezone

import Database.Models as models
from tests.test_endpoints.test_fermentation_readings import create_test_batch

BASE = datetime(2026, 12, 8, 10, 0, 0, tzinfo=timezone.utc)


def _seed(db_session, batch_id):
    """Two fermenters, a reading every 15 min for an hour, plus one manual pH."""
    a = models.Device(name="iSpindel 1 · FermZilla A", device_type="ispindel", is_active=True, batch_id=batch_id)
    b = models.Device(name="iSpindel 2 · FermZilla B", device_type="ispindel", is_active=True, batch_id=batch_id)
    db_session.add_all([a, b])
    db_session.commit()
    rows = []
    for i in range(5):
        for device, sg in ((a, 1.050), (b, 1.051)):
            rows.append(
                models.FermentationReadings(
                    batch_id=batch_id,
                    device_id=device.id,
                    source="device",
                    timestamp=BASE + timedelta(minutes=15 * i, seconds=device.id),
                    gravity=sg - i * 0.001,
                    temperature=18.0,
                    raw={"angle": 55.0},
                )
            )
    rows.append(
        models.FermentationReadings(
            batch_id=batch_id,
            source="manual",
            timestamp=BASE + timedelta(minutes=20),
            ph=4.6,
        )
    )
    db_session.add_all(rows)
    db_session.commit()
    return a, b, rows


def _chart(client, batch_id):
    response = client.get(f"/batches/{batch_id}/fermentation/chart-data")
    assert response.status_code == 200, response.text
    return response.json()


def test_a_new_reading_is_not_excluded(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    created = client.post(
        f"/batches/{batch_id}/fermentation/readings",
        json={"timestamp": BASE.isoformat(), "gravity": 1.060},
    ).json()
    assert created["excluded"] is False
    listed = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert listed[0]["excluded"] is False


def test_an_excluded_reading_leaves_the_chart_but_stays_in_the_list(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    _, _, rows = _seed(db_session, batch_id)
    spike = rows[0]

    response = client.put(f"/fermentation/readings/{spike.id}", json={"excluded": True})
    assert response.status_code == 200, response.text
    assert response.json()["excluded"] is True

    chart = _chart(client, batch_id)
    assert spike.id not in chart["reading_id"]
    assert chart["excluded_reading_id"] == [spike.id]
    assert len(chart["timestamps"]) == len(rows) - 1
    # The arrays stay parallel.
    assert len(chart["gravity"]) == len(chart["device_id"]) == len(chart["reading_id"])

    listed = client.get(f"/batches/{batch_id}/fermentation/readings").json()
    assert {r["id"]: r["excluded"] for r in listed}[spike.id] is True

    # Reversible.
    client.put(f"/fermentation/readings/{spike.id}", json={"excluded": False})
    chart = _chart(client, batch_id)
    assert spike.id in chart["reading_id"]
    assert chart["excluded_reading_id"] == []


def test_excluded_cannot_be_set_to_null(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    _, _, rows = _seed(db_session, batch_id)
    response = client.put(f"/fermentation/readings/{rows[0].id}", json={"excluded": None})
    assert response.status_code == 422


def test_bulk_exclude_a_time_window_on_one_fermenter(client, db_session):
    """FermZilla A's iSpindel was in the brewer's hand from 10:10 to 10:35."""
    batch_id = create_test_batch(client, db_session)["id"]
    a, b, rows = _seed(db_session, batch_id)

    response = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={
            "start": (BASE + timedelta(minutes=10)).isoformat(),
            "end": (BASE + timedelta(minutes=35)).isoformat(),
            "device_id": a.id,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    expected = [
        r.id
        for r in rows
        if r.device_id == a.id
        and BASE + timedelta(minutes=10) <= r.timestamp.replace(tzinfo=timezone.utc) <= BASE + timedelta(minutes=35)
    ]
    assert body["count"] == 2
    assert sorted(body["reading_ids"]) == sorted(expected)

    chart = _chart(client, batch_id)
    assert sorted(chart["excluded_reading_id"]) == sorted(expected)
    # Fermenter B and the manual pH in the same window are untouched.
    for r in rows:
        if r.device_id != a.id:
            assert r.id in chart["reading_id"]

    # A repeat changes nothing and says so.
    again = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={
            "start": (BASE + timedelta(minutes=10)).isoformat(),
            "end": (BASE + timedelta(minutes=35)).isoformat(),
            "device_id": a.id,
        },
    ).json()
    assert again["count"] == 0

    # And it can be undone the same way.
    undone = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={"reading_ids": expected, "excluded": False},
    ).json()
    assert undone["count"] == 2
    assert _chart(client, batch_id)["excluded_reading_id"] == []


def test_bulk_exclude_manual_only_window(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    _, _, rows = _seed(db_session, batch_id)
    manual = [r for r in rows if r.device_id is None]
    body = client.post(
        f"/batches/{batch_id}/fermentation/readings/exclude",
        json={
            "start": BASE.isoformat(),
            "end": (BASE + timedelta(hours=2)).isoformat(),
            "manual_only": True,
        },
    ).json()
    assert body["reading_ids"] == [r.id for r in manual]


def test_bulk_delete_by_ids(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    _, _, rows = _seed(db_session, batch_id)
    doomed = [rows[0].id, rows[1].id]
    response = client.post(
        f"/batches/{batch_id}/fermentation/readings/delete",
        json={"reading_ids": doomed},
    )
    assert response.status_code == 200, response.text
    assert response.json()["count"] == 2
    left = {r["id"] for r in client.get(f"/batches/{batch_id}/fermentation/readings").json()}
    assert not set(doomed) & left
    assert len(left) == len(rows) - 2


def test_bulk_actions_refuse_another_batchs_readings(client, db_session):
    first = create_test_batch(client, db_session, batch_name="Mine")
    mine = first["id"]
    # A second batch of the same recipe (recipe names are unique). Brewed from
    # the recipe itself: the first batch's snapshot is refused (#566).
    origin_id = db_session.get(models.Recipes, first["recipe_id"]).origin_recipe_id
    other_resp = client.post(
        "/batches",
        json={
            "recipe_id": origin_id,
            "batch_name": "Other",
            "batch_number": 2,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2024, 3, 22, 12, 0, 0).isoformat(),
        },
    )
    assert other_resp.status_code == 201, other_resp.text
    other = other_resp.json()["id"]
    _, _, rows = _seed(db_session, other)
    for path in ("exclude", "delete"):
        response = client.post(
            f"/batches/{mine}/fermentation/readings/{path}",
            json={"reading_ids": [rows[0].id]},
        )
        assert response.status_code == 422, response.text
    # Nothing happened to the other batch.
    assert len(client.get(f"/batches/{other}/fermentation/readings").json()) == len(rows)
    assert _chart(client, other)["excluded_reading_id"] == []


def test_bulk_actions_need_ids_or_a_whole_window(client, db_session):
    batch_id = create_test_batch(client, db_session)["id"]
    _seed(db_session, batch_id)
    url = f"/batches/{batch_id}/fermentation/readings/exclude"
    assert client.post(url, json={}).status_code == 422
    assert client.post(url, json={"reading_ids": []}).status_code == 422
    assert client.post(url, json={"start": BASE.isoformat()}).status_code == 422
    assert (
        client.post(
            url,
            json={"start": BASE.isoformat(), "end": (BASE - timedelta(hours=1)).isoformat()},
        ).status_code
        == 422
    )
    assert (
        client.post(
            url,
            json={
                "start": BASE.isoformat(),
                "end": (BASE + timedelta(hours=1)).isoformat(),
                "device_id": 1,
                "manual_only": True,
            },
        ).status_code
        == 422
    )
    assert client.post("/batches/99999/fermentation/readings/exclude", json={"reading_ids": [1]}).status_code == 404


def test_calibration_skips_an_excluded_latest_reading(client, db_session):
    """'Use the latest reading' must not pick the one taken in the brewer's hand."""
    from api.endpoints.devices import _latest_tilt

    batch_id = create_test_batch(client, db_session)["id"]
    a, _, rows = _seed(db_session, batch_id)
    a_rows = sorted((r for r in rows if r.device_id == a.id), key=lambda r: r.timestamp)
    newest = a_rows[-1]
    newest.raw = {"angle": 88.0}
    newest.excluded = True
    a_rows[-2].raw = {"angle": 61.5}
    db_session.commit()

    reading, angle = _latest_tilt(db_session, a)
    assert reading.id == a_rows[-2].id
    assert angle == 61.5
