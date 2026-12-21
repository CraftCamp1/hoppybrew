"""``beverage_type`` on recipes and batches (docs/beverage-types.md).

What these hold down:

- a recipe made without a type is a beer, and so is everything an import
  makes; a recipe may be made as any known type, and an unknown one is a 422;
- a recipe's type is fixed once it exists: ``PUT`` takes the value it already
  has and answers 409 to another, ``PATCH`` has no key for it;
- a batch takes its type from its recipe, and so does its recipe copy; no
  batch request has a key for it;
- a clone makes what the original makes;
- both lists can be narrowed with ``?beverage_type=``, total included;
- the database itself refuses a value that is not a known type.
"""

import copy
import io
import json
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

import Database.Models as models
from Database.enums import BEVERAGE_TYPES
from modules.brewfather_importer import import_brewfather_export

RECIPE = {
    "name": "Typed Recipe",
    "version": 1,
    "type": "All Grain",
    "brewer": "Tester",
    "batch_size": 20.0,
}

BATCH = {
    "batch_name": "Typed Batch",
    "batch_number": 1,
    "batch_size": 20.0,
    "brewer": "Tester",
    "brew_date": "2026-12-21T10:00:00Z",
}

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def make_recipe(client, name="Typed Recipe", **fields):
    response = client.post("/recipes", json={**RECIPE, "name": name, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def make_batch(client, recipe_id, name="Typed Batch", **fields):
    response = client.post(
        "/batches", json={**BATCH, "batch_name": name, "recipe_id": recipe_id, **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- recipes -----------------------------------------------------------------


def test_a_recipe_made_without_a_type_is_a_beer(client):
    recipe = make_recipe(client)
    assert recipe["beverage_type"] == "beer"
    assert client.get(f"/recipes/{recipe['id']}").json()["beverage_type"] == "beer"


def test_an_explicit_null_is_no_type_given(client):
    assert make_recipe(client, beverage_type=None)["beverage_type"] == "beer"


@pytest.mark.parametrize("beverage_type", BEVERAGE_TYPES)
def test_a_recipe_can_be_made_as_any_known_type(client, beverage_type):
    recipe = make_recipe(client, beverage_type=beverage_type)
    assert recipe["beverage_type"] == beverage_type
    assert (
        client.get(f"/recipes/{recipe['id']}").json()["beverage_type"] == beverage_type
    )


def test_an_unknown_type_is_refused(client, db_session):
    response = client.post("/recipes", json={**RECIPE, "beverage_type": "sake"})
    assert response.status_code == 422
    assert "beverage_type" in response.text
    assert db_session.query(models.Recipes).count() == 0


def test_put_keeps_the_type_when_it_is_left_out_or_sent_back(client):
    recipe = make_recipe(client, beverage_type="cider")

    left_out = client.put(
        f"/recipes/{recipe['id']}", json={**RECIPE, "notes": "Dry"}
    )
    assert left_out.status_code == 200, left_out.text
    assert left_out.json()["beverage_type"] == "cider"
    assert left_out.json()["notes"] == "Dry"

    sent_back = client.put(
        f"/recipes/{recipe['id']}", json={**RECIPE, "beverage_type": "cider"}
    )
    assert sent_back.status_code == 200, sent_back.text
    assert sent_back.json()["beverage_type"] == "cider"


@pytest.mark.parametrize("made_as, asked_for", [("beer", "cider"), ("cider", "beer")])
def test_put_refuses_another_type_and_changes_nothing(client, made_as, asked_for):
    recipe = make_recipe(client, beverage_type=made_as)

    response = client.put(
        f"/recipes/{recipe['id']}",
        json={**RECIPE, "beverage_type": asked_for, "notes": "Changed"},
    )

    assert response.status_code == 409
    assert "beverage type" in response.json()["detail"]
    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["beverage_type"] == made_as
    assert after["notes"] is None


def test_patch_has_no_key_for_the_type(client):
    recipe = make_recipe(client)

    response = client.patch(
        f"/recipes/{recipe['id']}", json={"beverage_type": "cider", "notes": "x"}
    )

    assert response.status_code == 422
    assert "beverage_type" in response.text
    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["beverage_type"] == "beer"
    assert after["notes"] is None


def test_a_patch_of_something_else_leaves_the_type_alone(client):
    recipe = make_recipe(client, beverage_type="cider")
    response = client.patch(f"/recipes/{recipe['id']}", json={"notes": "Dry"})
    assert response.status_code == 200, response.text
    assert response.json()["beverage_type"] == "cider"


def test_a_clone_makes_what_the_original_makes(client):
    recipe = make_recipe(client, beverage_type="cider")
    response = client.post(f"/recipes/{recipe['id']}/clone")
    assert response.status_code == 201, response.text
    assert response.json()["beverage_type"] == "cider"


def test_the_recipe_list_can_be_narrowed_to_a_type(client):
    make_recipe(client, "Pale")
    make_recipe(client, "Stout")
    make_recipe(client, "Dry Cider", beverage_type="cider")

    everything = client.get("/recipes")
    assert everything.headers["X-Total-Count"] == "3"
    assert {r["beverage_type"] for r in everything.json()} == {"beer", "cider"}

    ciders = client.get("/recipes", params={"beverage_type": "cider"})
    assert ciders.status_code == 200
    assert [r["name"] for r in ciders.json()] == ["Dry Cider"]
    assert ciders.headers["X-Total-Count"] == "1"

    beers = client.get("/recipes", params={"beverage_type": "beer", "limit": 1})
    assert len(beers.json()) == 1
    assert beers.headers["X-Total-Count"] == "2"

    assert client.get("/recipes", params={"beverage_type": "sake"}).status_code == 422


# --- batches -----------------------------------------------------------------


@pytest.mark.parametrize("beverage_type", BEVERAGE_TYPES)
def test_a_batch_takes_its_type_from_its_recipe(client, db_session, beverage_type):
    recipe = make_recipe(client, beverage_type=beverage_type)

    batch = make_batch(client, recipe["id"])

    assert batch["beverage_type"] == beverage_type
    assert batch["recipe"]["beverage_type"] == beverage_type
    fetched = client.get(f"/batches/{batch['id']}").json()
    assert fetched["beverage_type"] == beverage_type
    # The batch's own recipe copy makes the same thing.
    snapshot = db_session.get(models.Recipes, batch["recipe_id"])
    assert snapshot.is_batch is True
    assert snapshot.beverage_type == beverage_type


def test_a_batch_cannot_be_made_as_another_type_than_its_recipe(client, db_session):
    recipe = make_recipe(client)

    response = client.post(
        "/batches", json={**BATCH, "recipe_id": recipe["id"], "beverage_type": "cider"}
    )

    assert response.status_code == 422
    assert "beverage_type" in response.text
    assert db_session.query(models.Batches).count() == 0


def test_a_batch_update_has_no_key_for_the_type(client):
    recipe = make_recipe(client)
    batch = make_batch(client, recipe["id"])

    response = client.put(
        f"/batches/{batch['id']}", json={"beverage_type": "cider", "notes": "x"}
    )

    assert response.status_code == 422
    assert "beverage_type" in response.text
    after = client.get(f"/batches/{batch['id']}").json()
    assert after["beverage_type"] == "beer"
    assert after["notes"] is None


def test_an_update_and_a_status_change_leave_the_type_alone(client):
    recipe = make_recipe(client, beverage_type="cider")
    batch = make_batch(client, recipe["id"])

    updated = client.put(f"/batches/{batch['id']}", json={"notes": "Juice day"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["beverage_type"] == "cider"

    moved = client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"})
    assert moved.status_code == 200, moved.text
    assert moved.json()["beverage_type"] == "cider"


def test_the_batch_list_can_be_narrowed_to_a_type(client):
    beer = make_recipe(client, "Pale")
    cider = make_recipe(client, "Dry Cider", beverage_type="cider")
    make_batch(client, beer["id"], "Pale #1")
    make_batch(client, beer["id"], "Pale #2", batch_number=2)
    make_batch(client, cider["id"], "Dry Cider #1")

    everything = client.get("/batches")
    assert everything.headers["X-Total-Count"] == "3"

    ciders = client.get("/batches", params={"beverage_type": "cider"})
    assert ciders.status_code == 200
    assert [b["batch_name"] for b in ciders.json()] == ["Dry Cider #1"]
    assert ciders.headers["X-Total-Count"] == "1"

    beers = client.get("/batches", params={"beverage_type": "beer", "limit": 1})
    assert len(beers.json()) == 1
    assert beers.headers["X-Total-Count"] == "2"

    assert client.get("/batches", params={"beverage_type": "sake"}).status_code == 422


def test_the_recipe_list_still_leaves_batch_copies_out_when_narrowed(client):
    cider = make_recipe(client, "Dry Cider", beverage_type="cider")
    make_batch(client, cider["id"])
    ciders = client.get("/recipes", params={"beverage_type": "cider"})
    assert [r["id"] for r in ciders.json()] == [cider["id"]]
    assert ciders.headers["X-Total-Count"] == "1"


# --- the paths that never name a type ----------------------------------------


def test_a_beerxml_import_makes_beer(client, db_session):
    content = (FIXTURES / "beerxml_required_only.xml").read_bytes()
    response = client.post(
        "/recipes/import/beerxml",
        files={"file": ("recipes.xml", io.BytesIO(content), "application/xml")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["imported_count"] >= 1
    recipes = db_session.query(models.Recipes).all()
    assert recipes and {r.beverage_type for r in recipes} == {"beer"}


def test_a_brewfather_import_makes_beer(db_session):
    export = json.loads((FIXTURES / "brewfather_export_reimport.json").read_text())
    import_brewfather_export(db_session, copy.deepcopy(export))
    db_session.commit()
    recipes = db_session.query(models.Recipes).all()
    batches = db_session.query(models.Batches).all()
    assert recipes and {r.beverage_type for r in recipes} == {"beer"}
    assert batches and {b.beverage_type for b in batches} == {"beer"}


def test_rows_written_without_the_column_are_beer(sample_batch, db_session):
    """``sample_batch`` builds both rows the way a seed does: no type named."""
    batch = db_session.get(models.Batches, sample_batch["id"])
    assert batch.beverage_type == "beer"
    assert batch.recipe.beverage_type == "beer"


# --- the database ------------------------------------------------------------


@pytest.mark.parametrize("model", [models.Recipes, models.Batches])
def test_the_database_refuses_a_type_it_does_not_know(sample_batch, db_session, model):
    row = db_session.query(model).first()
    row.beverage_type = "sake"
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
