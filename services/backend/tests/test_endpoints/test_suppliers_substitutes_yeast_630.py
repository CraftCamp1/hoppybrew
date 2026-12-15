"""Suppliers, substitutes and yeast over HTTP (GitHub #630).

Each test is one item of the issue, reproduced through the route: a rename
onto a taken supplier name, the country filter's case, a second substitute
group with the same name and type, manufacturers of inactive groups, a parent
harvest of another strain, the import's one commit, and the viability
calculator's error path.
"""

import io

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import api.endpoints.yeast_management as yeast_routes
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from main import app


def _lenient_client():
    """A client that answers a server error with the sanitized 500 rather
    than raising it into the test."""
    return TestClient(
        app, base_url="http://testserver/api", raise_server_exceptions=False)


def _supplier(client, name, **fields):
    body = {"name": name, "website_url": "https://malt.example", "country_code": "SK"}
    body.update(fields)
    resp = client.post("/suppliers", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


# ----------------------------------------------------------------- item 1


def test_renaming_a_supplier_onto_a_taken_name_is_a_409(client):
    _supplier(client, "Example Homebrew Shop")
    other = _supplier(client, "Other Example Shop")

    resp = client.put(f"/suppliers/{other['id']}", json={"name": "Example Homebrew Shop"})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Supplier with name 'Example Homebrew Shop' already exists"
    assert client.get(f"/suppliers/{other['id']}").json()["name"] == "Other Example Shop"


def test_creating_a_supplier_with_a_taken_name_is_a_409(client):
    _supplier(client, "Example Homebrew Shop")

    resp = client.post("/suppliers", json={
        "name": "Example Homebrew Shop", "website_url": "https://x.example", "country_code": "SK"})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Supplier with name 'Example Homebrew Shop' already exists"


def test_a_supplier_keeps_its_own_name_on_update(client):
    supplier = _supplier(client, "Example Homebrew Shop")

    resp = client.put(f"/suppliers/{supplier['id']}", json={"name": "Example Homebrew Shop", "notes": "x"})

    assert resp.status_code == 200
    assert resp.json()["notes"] == "x"


# ----------------------------------------------------------------- item 2


def test_country_code_is_stored_upper_case_and_filtered_in_any_case(client):
    created = _supplier(client, "Lowercase", country_code="dk")
    assert created["country_code"] == "DK"

    for query in ("dk", "DK", "Dk"):
        body = client.get("/suppliers", params={"country_code": query}).json()
        assert [s["name"] for s in body["suppliers"]] == ["Lowercase"], query

    updated = client.put(f"/suppliers/{created['id']}", json={"country_code": "cz"})
    assert updated.json()["country_code"] == "CZ"


def test_an_existing_lower_case_row_is_found_by_the_filter(client, db_session):
    # A row written before codes were upper-cased on write.
    db_session.add(ScrapingSupplier(
        name="Old", website_url="https://old.example", country_code="dk"))
    db_session.commit()

    body = client.get("/suppliers", params={"country_code": "DK"}).json()
    assert [s["name"] for s in body["suppliers"]] == ["Old"]


# ----------------------------------------------------------------- item 3


def test_a_second_substitute_group_with_the_same_name_and_type_is_a_409(client):
    first = client.post("/substitutes/groups", json={"name": "Pilsner malt"})
    assert first.status_code == 201

    again = client.post("/substitutes/groups", json={"name": "Pilsner malt"})

    assert again.status_code == 409
    assert again.json()["detail"] == (
        "A fermentable substitute group named 'Pilsner malt' already exists")
    groups = client.get("/substitutes/groups").json()
    assert [g["name"] for g in groups] == ["Pilsner malt"]

    # Same name, other type: a group of its own, as the bulk import has it.
    hop = client.post(
        "/substitutes/groups", json={"name": "Pilsner malt", "ingredient_type": "hop"})
    assert hop.status_code == 201


def test_renaming_a_substitute_group_onto_a_taken_name_is_a_409(client):
    client.post("/substitutes/groups", json={"name": "Pilsner malt"})
    vienna = client.post("/substitutes/groups", json={"name": "Vienna"}).json()

    resp = client.put(f"/substitutes/groups/{vienna['id']}", json={"name": "Pilsner malt"})

    assert resp.status_code == 409
    assert client.get(f"/substitutes/groups/{vienna['id']}").json()["name"] == "Vienna"


# ----------------------------------------------------------------- item 4


def test_manufacturers_of_inactive_groups_are_not_listed(client):
    client.post("/substitutes/groups", json={
        "name": "Pilsner malt",
        "entries": [{"name": "W", "manufacturer": "Weyermann"}],
    })
    client.post("/substitutes/groups", json={
        "name": "Retired", "is_active": False,
        "entries": [{"name": "G", "manufacturer": "Gone Maltings"}],
    })

    assert client.get("/substitutes/manufacturers").json() == ["Weyermann"]
    assert client.get(
        "/substitutes/manufacturers", params={"ingredient_type": "fermentable"}
    ).json() == ["Weyermann"]


# ----------------------------------------------------------------- item 5


def test_a_parent_harvest_of_another_strain_is_refused(client):
    a = client.post("/yeast-strains", json={"name": "WLP001"}).json()
    b = client.post("/yeast-strains", json={"name": "WLP002"}).json()
    parent = client.post("/yeast-harvests", json={
        "yeast_strain_id": a["id"], "quantity_harvested": 200}).json()

    resp = client.post("/yeast-harvests", json={
        "yeast_strain_id": b["id"], "parent_harvest_id": parent["id"],
        "quantity_harvested": 100})

    assert resp.status_code == 422
    assert resp.json()["detail"] == (
        "The parent harvest is of another yeast strain")
    assert len(client.get("/yeast-harvests").json()) == 1

    same = client.post("/yeast-harvests", json={
        "yeast_strain_id": a["id"], "parent_harvest_id": parent["id"],
        "quantity_harvested": 100})
    assert same.status_code == 201


# ----------------------------------------------------------------- item 6


def test_a_failed_import_commit_saves_no_products(client, db_session, monkeypatch):
    supplier = _supplier(client, "Example Homebrew Shop")
    real_commit = Session.commit

    def commit(self):
        # Fail the commit that carries the import's last_scraped_at stamp.
        stamped = [
            obj for obj in self.dirty
            if isinstance(obj, ScrapingSupplier) and obj.last_scraped_at is not None
        ]
        if stamped:
            raise RuntimeError("disk full")
        return real_commit(self)

    monkeypatch.setattr(Session, "commit", commit)
    resp = _lenient_client().post(
        f"/suppliers/{supplier['id']}/import-csv",
        files={"file": ("p.csv", io.BytesIO(
            b"name,url,price\nPils,https://m.example/p,2\n"), "text/csv")},
    )
    monkeypatch.setattr(Session, "commit", real_commit)

    assert resp.status_code == 500
    db_session.expire_all()
    assert db_session.query(SupplierProduct).count() == 0


# ----------------------------------------------------------------- item 7


def test_a_viability_calculation_error_is_not_handled_as_a_db_write(
    client, monkeypatch
):
    calls = []

    def spy(exc, db=None, **kwargs):
        calls.append(exc)
        raise exc

    monkeypatch.setattr(yeast_routes, "raise_for_db_write", spy, raising=False)

    def broken(**kwargs):
        raise ZeroDivisionError("bad maths")

    monkeypatch.setattr(
        yeast_routes.YeastViabilityCalculator, "calculate_viability", broken)

    resp = _lenient_client().post(
        "/yeasts/calculate-viability", json={"yeast_form": "Liquid"})

    assert resp.status_code == 500
    assert calls == []
