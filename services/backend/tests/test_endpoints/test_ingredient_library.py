"""
CRUD tests for the ingredient-library endpoints (issue #13).

Covers api/endpoints/ingredient_library.py (served at /api/library): the
foundational suppliers resource and the fermentables library as a representative
ingredient type (hops/yeasts/miscs follow the same pattern).
"""


def _make_supplier(client, name="MaltCo"):
    resp = client.post("/library/suppliers", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _make_fermentable(client, name="Pilsner Malt"):
    resp = client.post("/library/fermentables", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
def test_create_supplier(client):
    supplier = _make_supplier(client, name="Crisp Malting")
    assert supplier["id"] > 0
    assert supplier["name"] == "Crisp Malting"


def test_get_supplier(client):
    supplier = _make_supplier(client, name="Weyermann")
    resp = client.get(f"/library/suppliers/{supplier['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Weyermann"


def test_list_suppliers_includes_created(client):
    supplier = _make_supplier(client, name="Listed Supplier")
    resp = client.get("/library/suppliers")
    assert resp.status_code == 200
    assert any(s["id"] == supplier["id"] for s in resp.json())


def test_update_supplier(client):
    supplier = _make_supplier(client, name="Before Co")
    resp = client.put(
        f"/library/suppliers/{supplier['id']}", json={"name": "After Co"}
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "After Co"


def test_delete_supplier_is_soft(client):
    # Supplier delete is a soft delete: the row stays but is_active flips to False.
    supplier = _make_supplier(client, name="Gone Co")
    assert (
        client.delete(f"/library/suppliers/{supplier['id']}").status_code == 204
    )
    resp = client.get(f"/library/suppliers/{supplier['id']}")
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


def test_get_missing_supplier_is_404(client):
    assert client.get("/library/suppliers/999999").status_code == 404


# ---------------------------------------------------------------------------
# Fermentables (representative ingredient type)
# ---------------------------------------------------------------------------
def test_create_fermentable(client):
    ferm = _make_fermentable(client, name="Maris Otter")
    assert ferm["id"] > 0
    assert ferm["name"] == "Maris Otter"


def test_get_fermentable(client):
    ferm = _make_fermentable(client, name="Vienna")
    resp = client.get(f"/library/fermentables/{ferm['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Vienna"


def test_list_fermentables_includes_created(client):
    ferm = _make_fermentable(client, name="Listed Malt")
    resp = client.get("/library/fermentables")
    assert resp.status_code == 200
    assert any(f["id"] == ferm["id"] for f in resp.json())


def test_update_fermentable(client):
    ferm = _make_fermentable(client, name="Old Malt")
    resp = client.put(
        f"/library/fermentables/{ferm['id']}", json={"name": "New Malt"}
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "New Malt"


def test_delete_fermentable_is_soft_by_default(client):
    ferm = _make_fermentable(client, name="Disposable Malt")
    assert (
        client.delete(f"/library/fermentables/{ferm['id']}").status_code == 204
    )
    resp = client.get(f"/library/fermentables/{ferm['id']}")
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


def test_hard_delete_fermentable_removes_it(client):
    ferm = _make_fermentable(client, name="Permanently Gone")
    resp = client.delete(
        f"/library/fermentables/{ferm['id']}?hard_delete=true"
    )
    assert resp.status_code == 204
    assert client.get(f"/library/fermentables/{ferm['id']}").status_code == 404


def test_get_missing_fermentable_is_404(client):
    assert client.get("/library/fermentables/999999").status_code == 404
