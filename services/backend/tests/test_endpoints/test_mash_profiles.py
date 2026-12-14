"""Endpoint tests for the mash_profiles router.

Covers profile CRUD, the templates listing / create-from-template paths, mash
step CRUD, 404s on missing ids and a 422 on an invalid payload.
"""

from fastapi.testclient import TestClient


def _create_profile(client, name="Test Mash"):
    payload = {
        "name": name,
        "version": 1,
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "created in tests",
    }
    resp = client.post("/mash", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_and_get_mash_profile(client):
    created = _create_profile(client)
    profile_id = created["id"]
    assert created["name"] == "Test Mash"

    fetched = client.get(f"/mash/{profile_id}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["name"] == "Test Mash"
    assert fetched.json()["ph"] == 5.4


def test_list_mash_profiles(client):
    _create_profile(client, name="Alpha")
    _create_profile(client, name="Beta")

    resp = client.get("/mash")
    assert resp.status_code == 200
    names = [p["name"] for p in resp.json()]
    assert "Alpha" in names and "Beta" in names


def test_get_mash_profile_missing_returns_404(client):
    resp = client.get("/mash/999")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Mash profile not found"


def test_create_duplicate_name_returns_400(client):
    _create_profile(client, name="Dup")
    resp = client.post("/mash", json={"name": "Dup", "version": 1})
    assert resp.status_code == 400


def test_create_mash_profile_invalid_payload_returns_422(client):
    # grain_temp must be an integer; a non-numeric string cannot coerce.
    resp = client.post("/mash", json={"name": "Bad", "grain_temp": "not-a-number"})
    assert resp.status_code == 422


def test_update_mash_profile(client):
    profile_id = _create_profile(client, name="Before")["id"]
    resp = client.put(f"/mash/{profile_id}", json={"name": "After", "grain_temp": 22})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "After"
    assert resp.json()["grain_temp"] == 22


def test_update_mash_profile_missing_returns_404(client):
    resp = client.put("/mash/999", json={"name": "Nope"})
    assert resp.status_code == 404


def test_delete_mash_profile(client):
    profile_id = _create_profile(client, name="ToDelete")["id"]
    resp = client.delete(f"/mash/{profile_id}")
    assert resp.status_code == 200, resp.text
    assert client.get(f"/mash/{profile_id}").status_code == 404


def test_delete_mash_profile_missing_returns_404(client):
    resp = client.delete("/mash/999")
    assert resp.status_code == 404


def test_get_mash_templates(client):
    resp = client.get("/mash/templates")
    assert resp.status_code == 200
    template_ids = {t["id"] for t in resp.json()}
    assert "single_infusion" in template_ids


def test_create_from_template(client):
    resp = client.post("/mash/from-template/single_infusion")
    assert resp.status_code == 201, resp.text
    assert "id" in resp.json()

    # Template seeded its steps.
    profile_id = int(resp.json()["id"])
    steps = client.get(f"/mash/{profile_id}/steps")
    assert steps.status_code == 200
    assert len(steps.json()) >= 1


def test_create_from_unknown_template_returns_404(client):
    resp = client.post("/mash/from-template/does-not-exist")
    assert resp.status_code == 404


def test_mash_step_crud(client):
    profile_id = _create_profile(client, name="WithSteps")["id"]

    created = client.post(
        f"/mash/{profile_id}/steps",
        json={"name": "Sacc Rest", "type": "Infusion", "step_temp": 66, "step_time": 60},
    )
    assert created.status_code == 201, created.text
    step_id = created.json()["id"]

    steps = client.get(f"/mash/{profile_id}/steps")
    assert steps.status_code == 200
    assert any(s["id"] == step_id for s in steps.json())

    updated = client.put(f"/mash/steps/{step_id}", json={"step_temp": 68})
    assert updated.status_code == 200, updated.text
    assert updated.json()["step_temp"] == 68

    deleted = client.delete(f"/mash/steps/{step_id}")
    assert deleted.status_code == 200


def test_mash_steps_unknown_profile_returns_404(client):
    resp = client.get("/mash/999/steps")
    assert resp.status_code == 404


def test_update_mash_step_missing_returns_404(client):
    resp = client.put("/mash/steps/999", json={"step_temp": 70})
    assert resp.status_code == 404


# --- Typed-response acceptance tests (issue #232) ---


def test_mash_profile_full_round_trip(client: TestClient):
    """create -> list -> get -> update -> delete for a mash profile."""
    profile_data = {
        "name": "Round Trip Mash",
        "version": 1,
        "grain_temp": 20,
        "tun_temp": 21,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "single infusion",
    }

    # create
    create = client.post("/mash", json=profile_data)
    assert create.status_code == 201, create.text
    created = create.json()
    assert created["name"] == "Round Trip Mash"
    assert created["ph"] == 5.4
    # id is now a typed integer (mirrors the water-profile schema)
    assert isinstance(created["id"], int)
    profile_id = created["id"]

    # list
    listing = client.get("/mash")
    assert listing.status_code == 200
    ids = [p["id"] for p in listing.json()]
    assert profile_id in ids

    # get
    got = client.get(f"/mash/{profile_id}")
    assert got.status_code == 200
    assert got.json()["id"] == profile_id
    assert got.json()["sparge_temp"] == 76

    # update
    updated = client.put(f"/mash/{profile_id}", json={"grain_temp": 25})
    assert updated.status_code == 200
    assert updated.json()["grain_temp"] == 25
    assert updated.json()["name"] == "Round Trip Mash"  # preserved

    # delete
    deleted = client.delete(f"/mash/{profile_id}")
    assert deleted.status_code == 200
    body = deleted.json()
    assert body["message"] == "Mash profile deleted successfully"
    assert body["id"] == str(profile_id)

    # gone
    assert client.get(f"/mash/{profile_id}").status_code == 404


def test_mash_step_full_round_trip(client: TestClient):
    """create profile -> add step -> list -> update step -> delete step."""
    profile_id = client.post("/mash", json={"name": "Stepper"}).json()["id"]

    step_payload = {
        "name": "Saccharification",
        "type": "Infusion",
        "step_temp": 66,
        "step_time": 60,
    }
    created = client.post(f"/mash/{profile_id}/steps", json=step_payload)
    assert created.status_code == 201, created.text
    step = created.json()
    assert isinstance(step["id"], int)
    assert step["mash_id"] == profile_id
    step_id = step["id"]

    steps = client.get(f"/mash/{profile_id}/steps")
    assert steps.status_code == 200
    assert [s["id"] for s in steps.json()] == [step_id]

    updated = client.put(f"/mash/steps/{step_id}", json={"step_temp": 68})
    assert updated.status_code == 200
    assert updated.json()["step_temp"] == 68

    deleted = client.delete(f"/mash/steps/{step_id}")
    assert deleted.status_code == 200
    assert deleted.json()["id"] == step_id
    assert deleted.json()["message"] == "Mash step deleted successfully"


def test_mash_templates_and_create_from_template(client: TestClient):
    """Templates list is typed, and a profile can be built from one."""
    templates = client.get("/mash/templates")
    assert templates.status_code == 200
    data = templates.json()
    assert len(data) > 0
    first = data[0]
    assert "id" in first and "name" in first
    assert isinstance(first["steps"], list)

    created = client.post(f"/mash/from-template/{first['id']}")
    assert created.status_code == 201, created.text
    body = created.json()
    assert "message" in body
    # from-template returns a stringified id (unchanged contract)
    assert isinstance(body["id"], str)


def test_mash_openapi_uses_typed_schema(root_client: TestClient):
    """Acceptance: OpenAPI documents typed response schemas (not empty dicts)."""
    spec = root_client.get("/openapi.json").json()
    assert "MashProfile" in spec["components"]["schemas"]

    list_schema = spec["paths"]["/api/mash"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    # A typed list of MashProfile, not a bare object/dict.
    assert list_schema.get("type") == "array"
    assert "MashProfile" in list_schema["items"]["$ref"]
