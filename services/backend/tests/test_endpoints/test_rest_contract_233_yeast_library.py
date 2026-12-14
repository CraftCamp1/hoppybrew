"""The REST contract (#233) for yeast, the ingredient library, substitutes,
batch notes and the log.

The convention: a create answers ``201`` with the created row, a delete
answers ``204`` with no body, resources are plural kebab-case with no
trailing slash and one path-parameter name per resource. This file pins it,
from the OpenAPI document, for the routers of this slice: inventory yeasts,
yeast management (strains, harvests, viability), the ingredient library
(``/library/suppliers`` included), ingredient substitutes, batch annotations
and the log. Behaviour is checked for every delete that changed.

One path is renamed, and its old URL answers for one release:

- ``/yeasts/inventory/{inventory_id}/viability`` ->
  ``/inventory/yeasts/{yeast_id}/viability``: it is the viability of an
  inventory yeast, which lives at ``/inventory/yeasts/{yeast_id}``; there is
  no ``/yeasts`` resource for it to hang under.

An old URL answers as the new one does, says ``Deprecation: true``, logs one
warning, and is left out of the OpenAPI document.
"""

import logging
import re

import pytest

from main import app

# Every DELETE of the routers in this slice that removes (or retires) one thing.
DELETES = [
    "/api/inventory/yeasts/{yeast_id}",
    "/api/yeast-strains/{strain_id}",
    "/api/yeast-harvests/{harvest_id}",
    "/api/library/suppliers/{supplier_id}",
    "/api/library/fermentables/{fermentable_id}",
    "/api/library/hops/{hop_id}",
    "/api/library/yeasts/{yeast_id}",
    "/api/library/miscs/{misc_id}",
    "/api/substitutes/groups/{group_id}",
    "/api/substitutes/entries/{entry_id}",
    "/api/batches/{batch_id}/annotations/{annotation_id}",
]

# Every create of the routers in this slice.
CREATES = [
    "/api/inventory/yeasts",
    "/api/yeast-strains",
    "/api/yeast-harvests",
    "/api/library/suppliers",
    "/api/library/price-history",
    "/api/library/fermentables",
    "/api/library/hops",
    "/api/library/yeasts",
    "/api/library/miscs",
    "/api/substitutes/groups",
    "/api/substitutes/groups/{group_id}/entries",
    "/api/batches/{batch_id}/annotations",
]

# POSTs that create nothing one could fetch back: they answer 200.
ACTIONS = [
    # A pure calculation.
    "/api/yeasts/calculate-viability",
    # A bulk action that answers what it did (counts), like
    # DELETE /beer-styles/bulk-delete.
    "/api/substitutes/bulk-import",
]

# The old URLs, kept for one release: none of them is in the document.
RENAMED = {
    "/api/yeasts/inventory/{inventory_id}/viability": (
        "/api/inventory/yeasts/{yeast_id}/viability"
    ),
}

# Each resource of this slice, with the one path-parameter name it uses.
PARAM_NAMES = {
    "/api/inventory/yeasts/": "yeast_id",
    "/api/yeast-strains/": "strain_id",
    "/api/yeast-harvests/": "harvest_id",
    "/api/library/suppliers/": "supplier_id",
    "/api/library/fermentables/": "fermentable_id",
    "/api/library/hops/": "hop_id",
    "/api/library/yeasts/": "yeast_id",
    "/api/library/miscs/": "misc_id",
    "/api/substitutes/groups/": "group_id",
    "/api/substitutes/entries/": "entry_id",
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


@pytest.mark.parametrize("path", ACTIONS)
def test_an_action_that_creates_nothing_answers_200(paths, path):
    assert "200" in paths[path]["post"]["responses"]


def test_the_log_is_read_only(paths):
    assert set(paths["/api/logs"]) == {"get"}
    assert "200" in paths["/api/logs"]["get"]["responses"]


@pytest.mark.parametrize("old, new", sorted(RENAMED.items()))
def test_a_renamed_path_is_in_the_document_under_its_new_name_only(
    paths, old, new
):
    assert new in paths
    assert old not in paths


@pytest.mark.parametrize("prefix, name", sorted(PARAM_NAMES.items()))
def test_one_path_parameter_name_per_resource(paths, prefix, name):
    first_params = {
        re.match(r"\{([^}]+)\}", path[len(prefix):]).group(1)
        for path in paths
        if path.startswith(prefix) and path[len(prefix):].startswith("{")
    }
    assert first_params == {name}


# --------------------------------------------------------------------------- #
# Behaviour: 204, no body, then the row is gone (or retired); 404 unchanged
# --------------------------------------------------------------------------- #


def _deleted(client, path):
    resp = client.delete(path)
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    return resp


def _created(client, path, payload):
    resp = client.post(path, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_an_inventory_yeast_delete_answers_204(client):
    yeast = _created(client, "/inventory/yeasts", {"name": "Contract yeast"})
    path = f"/inventory/yeasts/{yeast['id']}"
    _deleted(client, path)
    assert client.get(path).status_code == 404
    missing = client.delete(path)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Yeast not found"


def test_strain_and_harvest_deletes_answer_204(client):
    strain = _created(client, "/yeast-strains", {"name": "Contract strain"})
    harvest = _created(
        client,
        "/yeast-harvests",
        {"yeast_strain_id": strain["id"], "generation": 1, "quantity_harvested": 200},
    )

    _deleted(client, f"/yeast-harvests/{harvest['id']}")
    assert client.get(f"/yeast-harvests/{harvest['id']}").status_code == 404
    assert client.delete(f"/yeast-harvests/{harvest['id']}").status_code == 404

    _deleted(client, f"/yeast-strains/{strain['id']}")
    assert client.get(f"/yeast-strains/{strain['id']}").status_code == 404
    assert client.delete(f"/yeast-strains/{strain['id']}").status_code == 404


def test_a_library_supplier_delete_retires_it_and_answers_204(client):
    supplier = _created(client, "/library/suppliers", {"name": "Contract supplier"})
    path = f"/library/suppliers/{supplier['id']}"
    _deleted(client, path)
    # A soft delete: the row stays, retired.
    assert client.get(path).json()["is_active"] is False
    assert client.delete("/library/suppliers/999999").status_code == 404


@pytest.mark.parametrize("kind", ["fermentables", "hops", "yeasts", "miscs"])
def test_a_library_ingredient_delete_answers_204_soft_or_hard(client, kind):
    soft = _created(client, f"/library/{kind}", {"name": f"Soft {kind}"})
    hard = _created(client, f"/library/{kind}", {"name": f"Hard {kind}"})

    _deleted(client, f"/library/{kind}/{soft['id']}")
    assert client.get(f"/library/{kind}/{soft['id']}").json()["is_active"] is False

    _deleted(client, f"/library/{kind}/{hard['id']}?hard_delete=true")
    assert client.get(f"/library/{kind}/{hard['id']}").status_code == 404

    assert client.delete(f"/library/{kind}/999999").status_code == 404


def test_substitute_group_and_entry_deletes_answer_204(client):
    group = _created(
        client,
        "/substitutes/groups",
        {"name": "Contract malts", "ingredient_type": "fermentable"},
    )
    entry = _created(
        client, f"/substitutes/groups/{group['id']}/entries", {"name": "Pils"}
    )

    _deleted(client, f"/substitutes/entries/{entry['id']}")
    assert client.get(f"/substitutes/groups/{group['id']}/entries").json() == []
    assert client.delete(f"/substitutes/entries/{entry['id']}").status_code == 404

    _deleted(client, f"/substitutes/groups/{group['id']}")
    assert client.get(f"/substitutes/groups/{group['id']}").status_code == 404
    assert client.delete(f"/substitutes/groups/{group['id']}").status_code == 404


# --------------------------------------------------------------------------- #
# The old viability URL answers for one release
# --------------------------------------------------------------------------- #


def _deprecation_warnings(caplog):
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING and "deprecated path" in r.getMessage()
    ]


def test_the_viability_answers_on_the_new_path_and_the_old(client, caplog):
    yeast = _created(
        client, "/inventory/yeasts", {"name": "Viable yeast", "form": "Dry"}
    )

    new = client.get(f"/inventory/yeasts/{yeast['id']}/viability")
    assert new.status_code == 200, new.text
    assert "Deprecation" not in new.headers

    with caplog.at_level(logging.WARNING):
        old = client.get(f"/yeasts/inventory/{yeast['id']}/viability")
    assert old.status_code == 200, old.text
    assert old.headers["Deprecation"] == "true"
    assert old.json() == new.json()
    assert _deprecation_warnings(caplog) == [
        "deprecated path GET /api/yeasts/inventory/{yeast_id}/viability called; "
        "use GET /api/inventory/yeasts/{yeast_id}/viability",
    ]


def test_the_old_viability_path_still_refuses_an_unknown_yeast(client, caplog):
    with caplog.at_level(logging.WARNING):
        old = client.get("/yeasts/inventory/999999/viability")
    new = client.get("/inventory/yeasts/999999/viability")
    assert old.status_code == new.status_code == 404
    assert old.json() == new.json()


def test_the_old_viability_path_keeps_the_router_guard(client, monkeypatch):
    import config

    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    for path in (
        "/yeasts/inventory/1/viability",
        "/inventory/yeasts/1/viability",
    ):
        assert client.get(path).status_code == 401, path
