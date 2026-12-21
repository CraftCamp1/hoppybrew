"""Carbonating in the keg: the conditioning page's carbonation guide, keg
readings taken by hand, and devices taken off a batch when it is packaged.

What these hold down:

- ``PUT /batches/{id}`` saves the guide's target volumes and keg temperature
  (the columns the packaging record also writes), within the packaging
  schema's bounds, and an explicit null clears them;
- a hand-taken reading needs no gravity: a keg reading is a temperature from
  the controller and a pressure from the regulator;
- ``POST /batches/{id}/package`` unassigns every device still on the batch,
  closes its ``device_assignments`` row with a note, names the devices in its
  answer, and leaves another batch's devices alone; a refused packaging leaves
  them where they were.
"""

from datetime import datetime

import Database.Models as models
from Database.Models.fermentation_readings import utcnow


def create_batch(client, db_session, status="conditioning", name="Keg Recipe"):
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
    recipe_id = response.json()["id"]

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe_id,
            "batch_name": name,
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def assign_device(db_session, batch_id, name):
    """A device on the batch with its open assignment row, as the devices page
    leaves it."""
    device = models.Device(name=name, device_type="ispindel", batch_id=batch_id)
    db_session.add(device)
    db_session.flush()
    db_session.add(
        models.DeviceAssignment(
            device_id=device.id,
            batch_id=batch_id,
            assigned_at=utcnow(),
            note="assigned",
        )
    )
    db_session.commit()
    return device.id


PACKAGED = {
    "packaging_date": "2026-12-21",
    "package_type": "keg",
    "carbonation_method": "forced",
    "target_co2_volumes": 2.5,
    "carb_pressure_psi": 10.9,
    "carb_temp_c": 3.0,
}


# ---------------------------------------------------------------------------
# the guide's two fields
# ---------------------------------------------------------------------------


def test_the_guide_saves_target_volumes_and_keg_temperature(client, db_session):
    batch = create_batch(client, db_session)

    response = client.put(
        f"/batches/{batch['id']}",
        json={"target_co2_volumes": 2.5, "carb_temp_c": 3.0},
    )
    assert response.status_code == 200, response.text
    assert response.json()["target_co2_volumes"] == 2.5
    assert response.json()["carb_temp_c"] == 3.0

    # Still conditioning: saving the plan is not packaging.
    assert response.json()["status"] == "conditioning"
    assert response.json()["packaging_date"] is None


def test_the_guide_fields_can_be_cleared(client, db_session):
    batch = create_batch(client, db_session)
    client.put(
        f"/batches/{batch['id']}",
        json={"target_co2_volumes": 2.5, "carb_temp_c": 3.0},
    )

    response = client.put(
        f"/batches/{batch['id']}",
        json={"target_co2_volumes": None, "carb_temp_c": None},
    )
    assert response.status_code == 200, response.text
    assert response.json()["target_co2_volumes"] is None
    assert response.json()["carb_temp_c"] is None


def test_the_guide_fields_are_bounded_like_the_packaging_record(client, db_session):
    batch = create_batch(client, db_session)
    for body in (
        {"target_co2_volumes": 0},
        {"target_co2_volumes": 7},
        {"carb_temp_c": -20},
        {"carb_temp_c": 60},
    ):
        response = client.put(f"/batches/{batch['id']}", json=body)
        assert response.status_code == 422, body


# ---------------------------------------------------------------------------
# keg readings by hand
# ---------------------------------------------------------------------------


def test_a_reading_with_only_a_temperature_is_accepted(client, db_session):
    batch = create_batch(client, db_session)
    response = client.post(
        f"/batches/{batch['id']}/fermentation/readings",
        json={"timestamp": "2026-12-21T08:00:00Z", "temperature": 3.2},
    )
    assert response.status_code == 201, response.text
    assert response.json()["gravity"] is None
    assert response.json()["temperature"] == 3.2


def test_a_reading_with_only_a_pressure_is_accepted_and_charted(client, db_session):
    batch = create_batch(client, db_session)
    response = client.post(
        f"/batches/{batch['id']}/fermentation/readings",
        json={"timestamp": "2026-12-21T08:00:00Z", "pressure_bar": 0.75},
    )
    assert response.status_code == 201, response.text
    assert response.json()["gravity"] is None
    assert response.json()["pressure_bar"] == 0.75

    chart = client.get(f"/batches/{batch['id']}/fermentation/chart-data")
    assert chart.status_code == 200, chart.text
    assert chart.json()["pressure_bar"] == [0.75]
    assert chart.json()["gravity"] == [None]


# ---------------------------------------------------------------------------
# packaging unassigns the batch's devices
# ---------------------------------------------------------------------------


def test_packaging_unassigns_the_batchs_devices(client, db_session):
    batch = create_batch(client, db_session)
    first = assign_device(db_session, batch["id"], "iSpindel B")
    second = assign_device(db_session, batch["id"], "iSpindel A")

    response = client.post(f"/batches/{batch['id']}/package", json=PACKAGED)
    assert response.status_code == 200, response.text
    assert response.json()["unassigned_devices"] == ["iSpindel A", "iSpindel B"]

    db_session.expire_all()
    for device_id in (first, second):
        device = db_session.get(models.Device, device_id)
        assert device.batch_id is None
        rows = (
            db_session.query(models.DeviceAssignment)
            .filter(models.DeviceAssignment.device_id == device_id)
            .all()
        )
        assert len(rows) == 1
        assert rows[0].unassigned_at is not None
        assert rows[0].note == f"assigned; batch {batch['id']} packaged"


def test_packaging_leaves_another_batchs_devices_alone(client, db_session):
    batch = create_batch(client, db_session)
    other = create_batch(client, db_session, status="fermenting", name="Other")
    elsewhere = assign_device(db_session, other["id"], "iSpindel C")

    response = client.post(f"/batches/{batch['id']}/package", json=PACKAGED)
    assert response.status_code == 200, response.text
    assert response.json()["unassigned_devices"] == []

    db_session.expire_all()
    assert db_session.get(models.Device, elsewhere).batch_id == other["id"]
    row = (
        db_session.query(models.DeviceAssignment)
        .filter(models.DeviceAssignment.device_id == elsewhere)
        .one()
    )
    assert row.unassigned_at is None


def test_a_device_without_an_assignment_row_is_still_unassigned(client, db_session):
    batch = create_batch(client, db_session)
    device = models.Device(name="Old iSpindel", device_type="ispindel", batch_id=batch["id"])
    db_session.add(device)
    db_session.commit()

    response = client.post(f"/batches/{batch['id']}/package", json=PACKAGED)
    assert response.status_code == 200, response.text

    db_session.expire_all()
    assert db_session.get(models.Device, device.id).batch_id is None


def test_a_refused_packaging_leaves_the_devices_assigned(client, db_session):
    batch = create_batch(client, db_session, status="fermenting")
    device_id = assign_device(db_session, batch["id"], "iSpindel A")

    response = client.post(f"/batches/{batch['id']}/package", json=PACKAGED)
    assert response.status_code == 400, response.text

    db_session.expire_all()
    assert db_session.get(models.Device, device_id).batch_id == batch["id"]
    row = (
        db_session.query(models.DeviceAssignment)
        .filter(models.DeviceAssignment.device_id == device_id)
        .one()
    )
    assert row.unassigned_at is None


def test_after_packaging_the_device_posts_nothing_onto_the_batch(client, db_session):
    """Ingest itself is unchanged: the unassigned device's next post is the
    409 an unassigned device always gets, so the packaged batch is left with
    the readings it had."""
    batch = create_batch(client, db_session)
    created = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "batch_id": batch["id"],
            "is_active": True,
        },
    )
    assert created.status_code == 201, created.text
    token = created.json()["token"]

    response = client.post(f"/batches/{batch['id']}/package", json=PACKAGED)
    assert response.status_code == 200, response.text
    assert response.json()["unassigned_devices"] == ["Cellar iSpindel"]

    posted = client.post(
        "/ingest/ispindel",
        json={
            "name": "iSpindel000",
            "ID": 3735928559,
            "token": token,
            "angle": 25.0,
            "temperature": 19.0,
            "temp_units": "C",
            "battery": 4.0,
            "gravity": 1.000,
            "interval": 900,
            "RSSI": -60,
        },
    )
    assert posted.status_code == 409, posted.text
    assert (
        db_session.query(models.FermentationReadings)
        .filter(models.FermentationReadings.batch_id == batch["id"])
        .count()
        == 0
    )
