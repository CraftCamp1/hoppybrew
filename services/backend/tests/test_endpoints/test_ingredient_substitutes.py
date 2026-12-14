"""
CRUD tests for the ingredient-substitutes endpoints (issue #13).

Covers api/endpoints/ingredient_substitutes.py (mounted at /substitutes):
substitute groups + their entries.
"""


def _make_group(client, name="Base malts", ingredient_type="fermentable"):
    resp = client.post(
        "/substitutes/groups",
        json={"name": name, "ingredient_type": ingredient_type},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------
def test_create_group(client):
    group = _make_group(client, name="Pale base malts")
    assert group["id"] > 0
    assert group["name"] == "Pale base malts"
    assert group["ingredient_type"] == "fermentable"


def test_create_group_with_inline_entries(client):
    resp = client.post(
        "/substitutes/groups",
        json={
            "name": "Citrus hops",
            "ingredient_type": "hop",
            "entries": [
                {"name": "Cascade"},
                {"name": "Centennial"},
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    group_id = resp.json()["id"]
    entries = client.get(f"/substitutes/groups/{group_id}/entries").json()
    assert {e["name"] for e in entries} == {"Cascade", "Centennial"}


def test_list_groups_includes_created(client):
    group = _make_group(client, name="Listed group")
    resp = client.get("/substitutes/groups")
    assert resp.status_code == 200
    assert any(g["id"] == group["id"] for g in resp.json())


def test_get_group(client):
    group = _make_group(client, name="Fetch me")
    resp = client.get(f"/substitutes/groups/{group['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Fetch me"


def test_get_missing_group_is_404(client):
    assert client.get("/substitutes/groups/999999").status_code == 404


def test_update_group_name(client):
    group = _make_group(client, name="Before")
    resp = client.put(
        f"/substitutes/groups/{group['id']}", json={"name": "After"}
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "After"


def test_delete_group_then_404(client):
    group = _make_group(client, name="Removable")
    assert client.delete(f"/substitutes/groups/{group['id']}").status_code == 204
    assert client.get(f"/substitutes/groups/{group['id']}").status_code == 404


# ---------------------------------------------------------------------------
# Entries
# ---------------------------------------------------------------------------
def test_add_entry_to_group(client):
    group = _make_group(client, name="With entries")
    resp = client.post(
        f"/substitutes/groups/{group['id']}/entries",
        json={"name": "Maris Otter"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Maris Otter"


def test_add_entry_to_missing_group_is_404(client):
    resp = client.post(
        "/substitutes/groups/999999/entries", json={"name": "Orphan"}
    )
    assert resp.status_code == 404
