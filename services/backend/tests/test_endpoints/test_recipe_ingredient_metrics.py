"""The single-ingredient routes keep a recipe's IBU and colour current.

The recipe page adds, edits and removes ingredients one at a time through
``/recipes/{id}/ingredients/{hops|fermentables|yeasts|miscs}``. Before this,
those routes wrote the row and nothing else, so a recipe built in the app kept
the IBU and colour it was created with (usually none) whatever its hops and
malts became. ``recipe_service.refresh_ingredient_metrics`` recomputes them
with ``calculate_recipe_metrics``, the code the scaling preview uses.
"""

import pytest

from modules.brewing_calculations import recipe_ibu
from modules.colour import grist_colour_srm


def _body(name, **fields):
    return {
        "name": name,
        "version": 1,
        "type": "All Grain",
        "batch_size": 20.0,
        "boil_time": 60,
        "hops": [],
        "fermentables": [],
        "yeasts": [],
        "miscs": [],
        **fields,
    }


def _create(client, name, **fields):
    response = client.post("/recipes", json=_body(name, **fields))
    assert response.status_code == 201, response.text
    return response.json()


def _get(client, recipe_id):
    response = client.get(f"/recipes/{recipe_id}")
    assert response.status_code == 200, response.text
    return response.json()


MAGNUM = {"name": "Magnum", "amount": 20.0, "alpha": 12.0, "use": "Boil", "time": 60, "form": "Pellet"}
PALE = {"name": "Pale malt", "type": "Grain", "amount": 4.0, "color": 2.0}


def test_adding_a_hop_sets_the_ibu(client):
    recipe = _create(client, "Hop added", og=1.050, fg=1.010)
    assert recipe["ibu"] is None

    added = client.post(f"/recipes/{recipe['id']}/ingredients/hops", json=MAGNUM)
    assert added.status_code == 201, added.text

    expected = recipe_ibu([MAGNUM], 1.050, 20.0, boil_time_min=60)
    assert _get(client, recipe["id"])["ibu"] == pytest.approx(expected)
    assert expected > 0


def test_changing_a_hops_amount_changes_the_ibu_and_removing_it_clears_it(client):
    recipe = _create(client, "Hop edited", og=1.050)
    hop = client.post(f"/recipes/{recipe['id']}/ingredients/hops", json=MAGNUM).json()
    first = _get(client, recipe["id"])["ibu"]

    doubled = dict(MAGNUM, amount=40.0)
    assert client.put(
        f"/recipes/{recipe['id']}/ingredients/hops/{hop['id']}", json=doubled
    ).status_code == 200
    second = _get(client, recipe["id"])["ibu"]
    assert second == pytest.approx(2 * first)

    assert client.delete(
        f"/recipes/{recipe['id']}/ingredients/hops/{hop['id']}"
    ).status_code == 204
    # No hop left that bitters: the old figure described hops that are gone.
    assert _get(client, recipe["id"])["ibu"] is None


def test_renaming_a_hop_keeps_an_imported_ibu(client):
    recipe = _create(client, "Imported IBU", og=1.050, ibu=33.0, hops=[MAGNUM])
    hop_id = recipe["hops"][0]["id"]

    renamed = dict(MAGNUM, name="Magnum (DE)")
    assert client.put(
        f"/recipes/{recipe['id']}/ingredients/hops/{hop_id}", json=renamed
    ).status_code == 200
    assert _get(client, recipe["id"])["ibu"] == 33.0


def test_without_an_og_the_ibu_is_left_alone(client):
    recipe = _create(client, "No OG", ibu=25.0)
    added = client.post(f"/recipes/{recipe['id']}/ingredients/hops", json=MAGNUM)
    assert added.status_code == 201, added.text
    assert _get(client, recipe["id"])["ibu"] == 25.0


def test_adding_a_malt_sets_the_colour_as_computed(client, db_session):
    recipe = _create(client, "Malt added")
    base = f"/recipes/{recipe['id']}/ingredients/fermentables"
    assert client.post(base, json=PALE).status_code == 201

    crystal = {"name": "Crystal 60", "type": "Grain", "amount": 0.3, "color": 60.0}
    crystal_row = client.post(base, json=crystal).json()

    expected = grist_colour_srm([(4.0, 2.0), (0.3, 60.0)], 20.0)
    after = _get(client, recipe["id"])
    assert after["est_color"] == pytest.approx(expected)

    import Database.Models as models

    db_session.expire_all()
    assert db_session.get(models.Recipes, recipe["id"]).est_color_source == "computed"

    assert client.delete(f"{base}/{crystal_row['id']}").status_code == 204
    lighter = _get(client, recipe["id"])["est_color"]
    assert lighter == pytest.approx(grist_colour_srm([(4.0, 2.0)], 20.0))
    assert lighter < after["est_color"]


def test_misc_and_yeast_changes_leave_the_figures_alone(client):
    recipe = _create(client, "Misc only", og=1.050, ibu=30.0, est_color=8.0)
    rid = recipe["id"]
    assert client.post(
        f"/recipes/{rid}/ingredients/miscs", json={"name": "Whirlfloc", "amount": 1}
    ).status_code == 201
    assert client.post(
        f"/recipes/{rid}/ingredients/yeasts", json={"name": "US-05", "attenuation": 78}
    ).status_code == 201
    after = _get(client, rid)
    assert after["ibu"] == 30.0
    assert after["est_color"] == 8.0
