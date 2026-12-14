import Database.Models as models


def test_create_and_get_device(client):
    """Test creating a new device and retrieving it"""
    payload = {
        "name": "Test iSpindel",
        "device_type": "ispindel",
        "description": "Test device for fermentation monitoring",
        "calibration_data": {
            "polynomial": [0.0, 0.0, 0.0, 1.0],
            "temp_correction": True,
        },
        "configuration": {"update_interval": 900, "battery_warning_threshold": 3.5},
        "is_active": True,
    }

    # Create device
    create_resp = client.post("/devices", json=payload)
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()

    assert created["name"] == "Test iSpindel"
    assert created["device_type"] == "ispindel"
    assert created["is_active"] is True
    assert "id" in created
    # The token is issued by the server and returned once, here. The
    # request no longer carries one, and no later response does either.
    assert created["token"]
    assert created["has_token"] is True

    # Get device by ID
    detail_resp = client.get(f"/devices/{created['id']}")
    assert detail_resp.status_code == 200
    device = detail_resp.json()
    assert device["name"] == "Test iSpindel"
    assert device["calibration_data"]["polynomial"] == [0.0, 0.0, 0.0, 1.0]


def test_get_all_devices(client):
    """Test retrieving all devices"""
    # Create two devices
    device1 = {"name": "Device 1", "device_type": "ispindel", "is_active": True}
    device2 = {"name": "Device 2", "device_type": "tilt", "is_active": False}

    client.post("/devices", json=device1)
    client.post("/devices", json=device2)

    # Get all devices
    response = client.get("/devices")
    assert response.status_code == 200
    devices = response.json()
    assert len(devices) >= 2

    names = [d["name"] for d in devices]
    assert "Device 1" in names
    assert "Device 2" in names


def test_update_device(client):
    """Test updating a device"""
    # Create device
    payload = {"name": "Original Name", "device_type": "ispindel", "is_active": True}
    create_resp = client.post("/devices", json=payload)
    device_id = create_resp.json()["id"]

    # Update device
    update_payload = {"name": "Updated Name", "is_active": False}
    update_resp = client.put(f"/devices/{device_id}", json=update_payload)
    assert update_resp.status_code == 200
    updated = update_resp.json()

    assert updated["name"] == "Updated Name"
    assert updated["is_active"] is False
    assert updated["device_type"] == "ispindel"  # Should remain unchanged


def test_delete_device(client, db_session):
    """Test deleting a device"""
    # Create device
    payload = {"name": "Device to Delete", "device_type": "ispindel", "is_active": True}
    create_resp = client.post("/devices", json=payload)
    device_id = create_resp.json()["id"]

    # Delete device
    delete_resp = client.delete(f"/devices/{device_id}")
    assert delete_resp.status_code == 204
    assert delete_resp.content == b""

    # Verify deletion
    get_resp = client.get(f"/devices/{device_id}")
    assert get_resp.status_code == 404

    # Verify in database
    device = db_session.query(models.Device).filter_by(id=device_id).first()
    assert device is None


def test_device_not_found_returns_404(client):
    """Test that requesting a non-existent device returns 404"""
    response = client.get("/devices/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Device not found"


def test_update_device_not_found_returns_404(client):
    """Test that updating a non-existent device returns 404"""
    update_payload = {"name": "New Name"}
    response = client.put("/devices/9999", json=update_payload)
    assert response.status_code == 404
    assert response.json()["detail"] == "Device not found"


def test_delete_device_not_found_returns_404(client):
    """Test that deleting a non-existent device returns 404"""
    response = client.delete("/devices/9999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Device not found"


# --- the Brewfather forwarding destination -------------------------------
#
# Set through the API, which is the only place the allowlist applies. The
# forward itself is covered in test_brewfather_forward.py.

BREWFATHER_URL = "http://log.brewfather.net/ispindel?id=JgOXLRAVuBZa3b"


def test_a_device_can_be_given_a_brewfather_url_on_create(client):
    created = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "brewfather_url": BREWFATHER_URL,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["has_brewfather_url"] is True
    # Write-only, like the token: what comes back is the masked form only.
    assert body["brewfather_url_masked"] == "log.brewfather.net/ispindel?id=...Za3b"
    assert "brewfather_url" not in body
    assert "JgOXLRAVuBZa3b" not in created.text


def test_forwarding_is_off_unless_a_url_is_given(client):
    """The default, and the only state live has ever been in."""
    created = client.post(
        "/devices", json={"name": "Plain iSpindel", "device_type": "ispindel"}
    )
    body = created.json()
    assert body["has_brewfather_url"] is False
    assert body["brewfather_url_masked"] is None
    assert body["last_forwarded_at"] is None
    assert body["last_forward_status"] is None


def test_a_brewfather_url_can_be_set_and_cleared_through_update(client):
    device_id = client.post(
        "/devices", json={"name": "Cellar iSpindel", "device_type": "ispindel"}
    ).json()["id"]

    on = client.put(f"/devices/{device_id}", json={"brewfather_url": BREWFATHER_URL})
    assert on.status_code == 200, on.text
    assert on.json()["has_brewfather_url"] is True

    # An empty string is how a cleared form field arrives.
    off = client.put(f"/devices/{device_id}", json={"brewfather_url": ""})
    assert off.status_code == 200, off.text
    assert off.json()["has_brewfather_url"] is False
    assert off.json()["brewfather_url_masked"] is None


def test_an_unrelated_update_leaves_the_url_alone(client):
    """``exclude_unset``: renaming a device must not switch forwarding off."""
    device_id = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "brewfather_url": BREWFATHER_URL,
        },
    ).json()["id"]

    renamed = client.put(f"/devices/{device_id}", json={"name": "Shed iSpindel"})

    assert renamed.json()["name"] == "Shed iSpindel"
    assert renamed.json()["has_brewfather_url"] is True


def test_another_host_is_refused(client):
    """The allowlist, at the boundary. Without it this is an SSRF form field."""
    refused = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "brewfather_url": "http://192.0.2.10:8000/ispindel?id=x",
        },
    )
    assert refused.status_code == 422, refused.text
    assert "log.brewfather.net" in refused.text


def test_the_custom_stream_url_is_refused_with_an_explanation(client):
    """It would log a device with no temperature: the field is named ``temp``."""
    refused = client.post(
        "/devices",
        json={
            "name": "Cellar iSpindel",
            "device_type": "ispindel",
            "brewfather_url": "http://log.brewfather.net/stream?id=x",
        },
    )
    assert refused.status_code == 422, refused.text
    assert "/ispindel" in refused.text


def test_a_url_without_an_id_is_refused(client):
    refused = client.put(
        "/devices/1", json={"brewfather_url": "http://log.brewfather.net/ispindel"}
    )
    assert refused.status_code == 422, refused.text
    assert "id" in refused.text


def test_a_refused_url_is_not_stored(client, db_session):
    """A 422 must not leave half a destination behind."""
    device_id = client.post(
        "/devices", json={"name": "Cellar iSpindel", "device_type": "ispindel"}
    ).json()["id"]

    client.put(f"/devices/{device_id}", json={"brewfather_url": "http://evil.example/"})

    device = db_session.query(models.Device).filter_by(id=device_id).first()
    assert device.brewfather_url is None
