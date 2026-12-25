"""Tests for equipment profile endpoints."""

from fastapi.testclient import TestClient
from Database.timestamps import utc_now


def test_create_equipment_profile(client: TestClient):
    """Test creating a new equipment profile."""
    profile_data = {
        "name": "Test Brewery",
        "version": 1,
        "max_volume": 70,
        "tun_volume": 40,
        "evap_rate": 10,
        "brewhouse_efficiency": 75.0,
        "mash_efficiency": 85.0,
        "trub_chiller_loss": 2,
        "lauter_deadspace": 1,
    }

    response = client.post("/equipment-profiles", json=profile_data)
    assert response.status_code == 201

    data = response.json()
    assert data["name"] == "Test Brewery"
    assert data["brewhouse_efficiency"] == 75.0
    assert data["mash_efficiency"] == 85.0
    assert "id" in data


def test_equipment_openapi_uses_typed_schema(root_client: TestClient):
    """Acceptance (#232): OpenAPI documents a typed EquipmentProfile response."""
    spec = root_client.get("/openapi.json").json()
    assert "EquipmentProfile" in spec["components"]["schemas"]

    get_schema = spec["paths"]["/api/equipment-profiles/{profile_id}"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    assert "EquipmentProfile" in get_schema["$ref"]


def test_get_all_equipment_profiles(client: TestClient):
    """Test getting all equipment profiles."""
    # Create a test profile first
    profile_data = {
        "name": "Test Brewery 2",
        "max_volume": 20,
        "brewhouse_efficiency": 70.0,
    }
    client.post("/equipment-profiles", json=profile_data)

    response = client.get("/equipment-profiles")
    assert response.status_code == 200

    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0


def test_get_equipment_profile_by_id(client: TestClient):
    """Test getting a specific equipment profile by ID."""
    # Create a profile
    profile_data = {
        "name": "Test Brewery 3",
        "max_volume": 25,
        "brewhouse_efficiency": 78.5,
        "mash_efficiency": 88.0,
    }
    create_response = client.post("/equipment-profiles", json=profile_data)
    profile_id = create_response.json()["id"]

    # Get the profile
    response = client.get(f"/equipment-profiles/{profile_id}")
    assert response.status_code == 200

    data = response.json()
    assert data["id"] == profile_id
    assert data["name"] == "Test Brewery 3"
    assert data["brewhouse_efficiency"] == 78.5


def test_get_nonexistent_equipment_profile(client: TestClient):
    """Test getting a profile that doesn't exist."""
    response = client.get("/equipment-profiles/99999")
    assert response.status_code == 404


def test_update_equipment_profile(client: TestClient):
    """Test updating an equipment profile."""
    # Create a profile
    profile_data = {
        "name": "Test Brewery 4",
        "max_volume": 20,
        "brewhouse_efficiency": 70.0,
    }
    create_response = client.post("/equipment-profiles", json=profile_data)
    profile_id = create_response.json()["id"]

    # Update the profile
    update_data = {
        "name": "Updated Brewery",
        "brewhouse_efficiency": 80.0,
        "mash_efficiency": 90.0,
    }
    response = client.put(f"/equipment-profiles/{profile_id}", json=update_data)
    assert response.status_code == 200

    data = response.json()
    assert data["name"] == "Updated Brewery"
    assert data["brewhouse_efficiency"] == 80.0
    assert data["mash_efficiency"] == 90.0


def test_update_nonexistent_equipment_profile(client: TestClient):
    """Test updating a profile that doesn't exist."""
    update_data = {"name": "Should Fail"}
    response = client.put("/equipment-profiles/99999", json=update_data)
    assert response.status_code == 404


def test_delete_equipment_profile(client: TestClient):
    """Test deleting an equipment profile."""
    # Create a profile
    profile_data = {
        "name": "Test Brewery 5",
        "max_volume": 20,
    }
    create_response = client.post("/equipment-profiles", json=profile_data)
    profile_id = create_response.json()["id"]

    # Delete the profile
    response = client.delete(f"/equipment-profiles/{profile_id}")
    assert response.status_code == 204

    # Verify it's gone
    get_response = client.get(f"/equipment-profiles/{profile_id}")
    assert get_response.status_code == 404


def test_delete_nonexistent_equipment_profile(client: TestClient):
    """Test deleting a profile that doesn't exist."""
    response = client.delete("/equipment-profiles/99999")
    assert response.status_code == 404


def test_create_duplicate_name_fails(client: TestClient):
    """Test that creating a profile with duplicate name fails."""
    profile_data = {
        "name": "Duplicate Test",
        "max_volume": 20,
    }

    # Create first profile
    response1 = client.post("/equipment-profiles", json=profile_data)
    assert response1.status_code == 201

    # Try to create duplicate
    response2 = client.post("/equipment-profiles", json=profile_data)
    assert response2.status_code == 400
    assert "already exists" in response2.json()["detail"]


def test_update_to_duplicate_name_fails(client: TestClient):
    """Test that updating to an existing name fails."""
    # Create two profiles
    profile1_data = {"name": "Profile A", "max_volume": 20}
    profile2_data = {"name": "Profile B", "max_volume": 25}

    client.post("/equipment-profiles", json=profile1_data)
    create_response = client.post("/equipment-profiles", json=profile2_data)
    profile2_id = create_response.json()["id"]

    # Try to update profile2 to have the same name as profile1
    update_data = {"name": "Profile A"}
    response = client.put(f"/equipment-profiles/{profile2_id}", json=update_data)
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


def test_efficiency_tracking(client: TestClient):
    """Test that efficiency values are properly stored and retrieved."""
    profile_data = {
        "name": "Efficiency Test Brewery",
        "max_volume": 20,
        "brewhouse_efficiency": 72.5,
        "mash_efficiency": 82.5,
    }

    # Create profile
    create_response = client.post("/equipment-profiles", json=profile_data)
    assert create_response.status_code == 201
    profile_id = create_response.json()["id"]

    # Verify efficiency values are returned
    data = create_response.json()
    assert data["brewhouse_efficiency"] == 72.5
    assert data["mash_efficiency"] == 82.5

    # Get profile and verify efficiency values persist
    get_response = client.get(f"/equipment-profiles/{profile_id}")
    assert get_response.status_code == 200
    data = get_response.json()
    assert data["brewhouse_efficiency"] == 72.5
    assert data["mash_efficiency"] == 82.5


def test_partial_update_preserves_fields(client: TestClient):
    """Test that partial updates don't overwrite other fields."""
    profile_data = {
        "name": "Partial Update Test",
        "max_volume": 30,
        "brewhouse_efficiency": 75.0,
        "mash_efficiency": 85.0,
    }

    # Create profile
    create_response = client.post("/equipment-profiles", json=profile_data)
    profile_id = create_response.json()["id"]

    # Update only efficiency
    update_data = {"brewhouse_efficiency": 80.0}
    response = client.put(f"/equipment-profiles/{profile_id}", json=update_data)
    assert response.status_code == 200

    data = response.json()
    assert data["brewhouse_efficiency"] == 80.0
    assert data["mash_efficiency"] == 85.0  # Should be preserved
    assert data["max_volume"] == 30  # Should be preserved
    assert data["name"] == "Partial Update Test"  # Should be preserved


def test_volume_fields(client: TestClient):
    """Test that volume and loss fields are properly handled."""
    profile_data = {
        "name": "Volume Test Brewery",
        "max_volume": 30,
        "tun_volume": 40,
        "trub_chiller_loss": 2,
        "lauter_deadspace": 1,
        "top_up_kettle": 0,
        "top_up_water": 0,
    }

    response = client.post("/equipment-profiles", json=profile_data)
    assert response.status_code == 201

    data = response.json()
    assert data["max_volume"] == 30
    assert data["tun_volume"] == 40
    assert data["trub_chiller_loss"] == 2
    assert data["lauter_deadspace"] == 1


def test_heat_profile_round_trip(client: TestClient):
    """Learned heat profile (issue #66) persists and is returned by the API."""
    create_response = client.post(
        "/equipment-profiles", json={"name": "Kettle Heat Test", "max_volume": 50}
    )
    profile_id = create_response.json()["id"]
    # Newly created profile has no learned heat profile yet.
    assert create_response.json()["heat_profile"] is None

    heat_profile = {
        "ramps": {
            "52": {"avgMin": 6.5, "n": 1},
            "100": {"avgMin": 14.0, "n": 2},
        },
        "updatedAt": "2026-06-09T12:00:00Z",
    }
    update = client.put(f"/equipment-profiles/{profile_id}", json={"heat_profile": heat_profile})
    assert update.status_code == 200
    assert update.json()["heat_profile"] == heat_profile

    # And it round-trips on a fresh GET.
    fetched = client.get(f"/equipment-profiles/{profile_id}")
    assert fetched.json()["heat_profile"]["ramps"]["100"]["avgMin"] == 14.0

    # Sending only heat_profile must not wipe other fields.
    assert fetched.json()["name"] == "Kettle Heat Test"
    assert fetched.json()["max_volume"] == 50


def test_batch_equipment_association(client: TestClient, db_session):
    """Test that batches can be associated with equipment profiles."""
    from Database.Models import Batches, EquipmentProfiles, Recipes

    # Create a recipe first (needed for batch)
    recipe = Recipes(
        name="Test Recipe for Equipment",
        version=1,
        type="Ale",
        brewer="Test Brewer",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)

    # Create an equipment profile
    profile_data = {
        "name": "Test Equipment for Batch",
        "max_volume": 20,
        "brewhouse_efficiency": 75.0,
    }
    equipment_response = client.post("/equipment-profiles", json=profile_data)
    assert equipment_response.status_code == 201
    equipment_id = int(equipment_response.json()["id"])

    # Create a batch with equipment association
    batch = Batches(
        batch_name="Test Batch with Equipment",
        batch_number=1,
        batch_size=20.0,
        brewer="Test Brewer",
        brew_date=utc_now(),
        recipe_id=recipe.id,
        equipment_id=equipment_id,
    )
    db_session.add(batch)
    db_session.commit()
    db_session.refresh(batch)

    # Verify the association
    assert batch.equipment_id == equipment_id
    assert batch.equipment_profile is not None
    assert batch.equipment_profile.name == "Test Equipment for Batch"
    assert batch.equipment_profile.brewhouse_efficiency == 75.0

    # Verify from equipment side
    equipment = (
        db_session.query(EquipmentProfiles)
        .filter(EquipmentProfiles.id == equipment_id)
        .first()
    )
    assert equipment is not None
    assert len(equipment.batches) == 1
    assert equipment.batches[0].id == batch.id


def test_a_new_batch_takes_the_equipment_of_its_recipe(client, db_session):
    """Unless the request names another one."""
    from Database.Models import Batches, Recipes

    pot, other = (
        int(client.post("/equipment-profiles", json={"name": name}).json()["id"]) for name in ("Pot", "Other pot")
    )
    recipe = Recipes(name="A pale ale", batch_size=20.0, equipment_id=pot)
    db_session.add(recipe)
    db_session.commit()

    def start(**more):
        body = {
            "recipe_id": recipe.id, "batch_name": "One", "batch_number": 1, "batch_size": 20.0,
            "brewer": "Me", "brew_date": "2026-12-25T10:00:00Z", **more,
        }
        response = client.post("/batches", json=body)
        assert response.status_code in (200, 201), response.text
        return db_session.get(Batches, response.json()["id"]).equipment_id

    assert start() == pot
    assert start(equipment_id=other) == other
