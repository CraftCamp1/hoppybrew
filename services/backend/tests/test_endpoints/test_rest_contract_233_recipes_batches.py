"""The REST contract (#233) for recipes, batches, equipment, ingredients and styles.

The convention: a create answers ``201`` with the created row, a delete
answers ``204`` with no body, resources are plural kebab-case with no
trailing slash. This file pins it, from the OpenAPI document, for the routers
this slice covers: batches, recipes, recipe attachments, equipment profiles,
inventory hops / miscs / fermentables, references, questions, style
guidelines and beer styles. Each router's own test file checks the behaviour.

Two resources are renamed, and their old URLs answer for one release:

- ``/equipment`` -> ``/equipment-profiles`` (singular, beside
  ``/water-profiles`` and ``/fermentation-profiles``);
- ``/style_guidelines`` -> ``/style-guidelines`` (the one snake_case resource).

An old URL answers as the new one does, says ``Deprecation: true``, logs one
warning, and is left out of the OpenAPI document.
"""

import logging

import pytest

from main import app

# Every DELETE of the routers in this slice that removes one thing.
DELETES = [
    "/api/batches/{batch_id}",
    "/api/recipes/{recipe_id}",
    "/api/recipes/{recipe_id}/ingredients/hops/{ingredient_id}",
    "/api/recipes/{recipe_id}/ingredients/fermentables/{ingredient_id}",
    "/api/recipes/{recipe_id}/ingredients/miscs/{ingredient_id}",
    "/api/recipes/{recipe_id}/ingredients/yeasts/{ingredient_id}",
    "/api/recipes/{recipe_id}/ingredients/{ingredient_type}/{ingredient_id}/link",
    "/api/recipes/{recipe_id}/attachments/{attachment_id}",
    "/api/equipment-profiles/{profile_id}",
    "/api/inventory/hops/{hop_id}",
    "/api/inventory/miscs/{misc_id}",
    "/api/inventory/fermentables/{fermentable_id}",
    "/api/references/{reference_id}",
    "/api/questions/{question_id}",
    "/api/style-guidelines/{guideline_id}",
    "/api/beer-styles/{style_id}",
    "/api/style-categories/{category_id}",
    "/api/style-guideline-sources/{source_id}",
]

# Every create of the routers in this slice.
CREATES = [
    "/api/batches",
    "/api/recipes",
    "/api/recipes/{recipe_id}/clone",
    "/api/recipes/{recipe_id}/version",
    "/api/recipes/{recipe_id}/ingredients/hops",
    "/api/recipes/{recipe_id}/ingredients/fermentables",
    "/api/recipes/{recipe_id}/ingredients/miscs",
    "/api/recipes/{recipe_id}/ingredients/yeasts",
    "/api/recipes/{recipe_id}/attachments",
    "/api/equipment-profiles",
    "/api/inventory/hops",
    "/api/inventory/miscs",
    "/api/inventory/fermentables",
    "/api/references",
    "/api/questions",
    "/api/style-guidelines",
    "/api/beer-styles",
    "/api/style-categories",
    "/api/style-guideline-sources",
]

# The old URLs, kept for one release: none of them is in the document.
RENAMED = {
    "/api/equipment": "/api/equipment-profiles",
    "/api/equipment/{profile_id}": "/api/equipment-profiles/{profile_id}",
    "/api/equipment/{profile_id}/owner": "/api/equipment-profiles/{profile_id}/owner",
    "/api/style_guidelines": "/api/style-guidelines",
    "/api/style_guidelines/{guideline_id}": "/api/style-guidelines/{guideline_id}",
}


@pytest.fixture(scope="module")
def paths():
    return app.openapi()["paths"]


@pytest.mark.parametrize("path", DELETES)
def test_a_delete_answers_204_with_no_body(paths, path):
    responses = paths[path]["delete"]["responses"]
    assert "204" in responses, sorted(responses)
    assert "200" not in responses
    assert "content" not in responses["204"]


@pytest.mark.parametrize("path", CREATES)
def test_a_create_answers_201(paths, path):
    responses = paths[path]["post"]["responses"]
    assert "201" in responses, sorted(responses)
    assert "200" not in responses


def test_the_bulk_style_delete_still_answers_what_it_kept(paths):
    """``DELETE /beer-styles/bulk-delete`` reports what it deleted and what it
    kept (custom styles, styles in use). That count is its answer, so it
    stays 200 with a body, like the other bulk actions."""
    assert "200" in paths["/api/beer-styles/bulk-delete"]["delete"]["responses"]


@pytest.mark.parametrize("old, new", sorted(RENAMED.items()))
def test_a_renamed_resource_is_in_the_document_under_its_new_name_only(
    paths, old, new
):
    assert new in paths
    assert old not in paths


# --------------------------------------------------------------------------- #
# Deletes that had no test of their own: 204, no body, and the row is gone
# --------------------------------------------------------------------------- #


def _deleted(client, path):
    resp = client.delete(path)
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    return resp


def test_an_inventory_fermentable_delete_answers_204(client):
    created = client.post("/inventory/fermentables", json={"name": "Contract malt"})
    assert created.status_code == 201, created.text
    path = f"/inventory/fermentables/{created.json()['id']}"
    _deleted(client, path)
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404


def test_a_reference_delete_answers_204(client):
    created = client.post("/references", json={"name": "Contract ref", "url": "http://x"})
    assert created.status_code == 201, created.text
    path = f"/references/{created.json()['id']}"
    _deleted(client, path)
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404


def test_style_category_and_source_deletes_answer_204(client):
    source = client.post(
        "/style-guideline-sources", json={"name": "Contract source", "year": 2026}
    )
    assert source.status_code == 201, source.text
    source_id = source.json()["id"]
    category = client.post(
        "/style-categories",
        json={"guideline_source_id": source_id, "name": "Contract category", "code": "99"},
    )
    assert category.status_code == 201, category.text

    _deleted(client, f"/style-categories/{category.json()['id']}")
    assert client.get(f"/style-categories/{category.json()['id']}").status_code == 404
    _deleted(client, f"/style-guideline-sources/{source_id}")
    assert client.get(f"/style-guideline-sources/{source_id}").status_code == 404


# --------------------------------------------------------------------------- #
# The old URLs answer for one release
# --------------------------------------------------------------------------- #


def _deprecation_warnings(caplog):
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and "deprecated path" in r.getMessage()
    ]


def test_equipment_round_trip_on_the_new_path(client):
    created = client.post(
        "/equipment-profiles", json={"name": "Contract kettle", "max_volume": 30}
    )
    assert created.status_code == 201, created.text
    profile_id = created.json()["id"]
    assert "Deprecation" not in created.headers

    listed = client.get("/equipment-profiles")
    assert listed.status_code == 200
    assert profile_id in {p["id"] for p in listed.json()}

    updated = client.put(
        f"/equipment-profiles/{profile_id}", json={"name": "Contract kettle", "max_volume": 35}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["max_volume"] == 35

    deleted = client.delete(f"/equipment-profiles/{profile_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(f"/equipment-profiles/{profile_id}").status_code == 404


def test_the_old_equipment_paths_still_answer_and_say_they_are_deprecated(
    client, caplog
):
    with caplog.at_level(logging.WARNING):
        created = client.post("/equipment", json={"name": "Old bundle pot", "max_volume": 20})
        assert created.status_code == 201, created.text
        profile_id = created.json()["id"]

        listed = client.get("/equipment", params={"limit": 1})
        one = client.get(f"/equipment/{profile_id}")
        updated = client.put(
            f"/equipment/{profile_id}", json={"name": "Old bundle pot", "max_volume": 25}
        )
        deleted = client.delete(f"/equipment/{profile_id}")
        gone = client.get(f"/equipment-profiles/{profile_id}")

    assert listed.status_code == 200
    assert listed.headers["X-Total-Count"] == "1"
    assert len(listed.json()) == 1
    assert one.status_code == 200 and one.json()["name"] == "Old bundle pot"
    assert updated.status_code == 200 and updated.json()["max_volume"] == 25
    assert deleted.status_code == 204 and deleted.content == b""
    assert gone.status_code == 404
    for resp in (created, listed, one, updated, deleted):
        assert resp.headers["Deprecation"] == "true"
    assert _deprecation_warnings(caplog) == [
        "deprecated path POST /api/equipment called; use POST /api/equipment-profiles",
        "deprecated path GET /api/equipment called; use GET /api/equipment-profiles",
        "deprecated path GET /api/equipment/{profile_id} called; "
        "use GET /api/equipment-profiles/{profile_id}",
        "deprecated path PUT /api/equipment/{profile_id} called; "
        "use PUT /api/equipment-profiles/{profile_id}",
        "deprecated path DELETE /api/equipment/{profile_id} called; "
        "use DELETE /api/equipment-profiles/{profile_id}",
    ]


def test_an_old_path_still_refuses_what_the_new_one_refuses(client, caplog):
    with caplog.at_level(logging.WARNING):
        missing = client.get("/equipment/999999")
        bad = client.post("/equipment", json={"max_volume": "lots"})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Equipment profile not found"
    assert bad.status_code == 422


def test_style_guidelines_round_trip_on_the_new_path_and_the_old(client, caplog):
    from tests.test_endpoints.test_style_guidelines import build_guideline_payload

    created = client.post("/style-guidelines", json=build_guideline_payload())
    assert created.status_code == 201, created.text
    guideline_id = created.json()["id"]
    assert client.get(f"/style-guidelines/{guideline_id}").status_code == 200

    with caplog.at_level(logging.WARNING):
        old_list = client.get("/style_guidelines")
        old_delete = client.delete(f"/style_guidelines/{guideline_id}")
    assert old_list.status_code == 200
    assert guideline_id in {g["id"] for g in old_list.json()}
    assert old_delete.status_code == 204 and old_delete.content == b""
    assert old_delete.headers["Deprecation"] == "true"
    assert client.get(f"/style-guidelines/{guideline_id}").status_code == 404
    assert _deprecation_warnings(caplog) == [
        "deprecated path GET /api/style_guidelines called; use GET /api/style-guidelines",
        "deprecated path DELETE /api/style_guidelines/{guideline_id} called; "
        "use DELETE /api/style-guidelines/{guideline_id}",
    ]


def test_the_old_paths_keep_the_router_guard(client, monkeypatch):
    """An alias is registered on the same router, so it is included with the
    same guard as the new path: no token, no answer."""
    import config

    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    for path in ("/equipment", "/equipment-profiles", "/style_guidelines"):
        assert client.get(path).status_code == 401, path
