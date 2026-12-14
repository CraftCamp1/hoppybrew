"""Cloning a recipe copies what it owns and shares what it does not (#375, T11).

The "Clone" item in the recipe detail page's actions menu has never worked.
``cloneRecipe()`` posted to ``/recipes/{id}/clone`` without ``buildUrl``, so the
request went to the Nuxt app's own origin -- and ``asgi.py`` routes everything
outside ``/api/**``, ``/health`` and the docs paths to the SPA. The browser got
``index.html`` with a 200, the page read an ``id`` off an HTML string, and
navigated to ``/recipes/undefined``. There was also no backend route to hit.

This file is the ownership half of the fix, and it is a direct descendant of
T8 (``modules/recipe_ownership.py``). A recipe has ten ``delete-orphan``
relationships, and only four of them are rows the recipe owns. The other six
are the brewer's **library** -- equipment, water, styles, style guidelines --
where ``recipe_id`` is import provenance left by the 2026-04-21 BeerXML import,
not ownership. T8 proved what happens when a delete path forgets that: deleting
one archived batch took an equipment profile 13 other batches were using.

A copy path can get the same thing wrong in two new ways, and both are tested
here:

* **copying** a library row would grow the brewer's equipment/water/style lists
  by four rows every time a recipe is cloned, silently;
* **moving** one (re-pointing ``recipe_id`` at the copy) would strip it from
  the original -- the T8 failure with the sign flipped.

So the clone leaves all four alone, and the round trip
``clone -> delete the clone`` has to leave the four library tables and the
original recipe exactly as they were. That round trip is the last test here,
because it is the one a brewer actually performs.
"""

import pytest

import Database.Models as models


# The library tables that still carry `recipe_id`. Equipment left this list
# in #451: it has no `recipe_id` any more, so a clone cannot copy or move it
# even in principle -- the recipe points at a shared profile instead, and
# `clone_equipment_is_shared_not_copied` below is what proves the clone shares
# it rather than minting a second pot.
LIBRARY_MODELS = (
    models.WaterProfiles,
    models.Styles,
    models.StyleGuidelines,
)


def make_recipe(client, name="Clonable", **overrides):
    """A recipe with one of each ingredient, created through the API."""
    payload = {
        "name": name,
        "version": 1,
        "type": "Ale",
        "brewer": "Tester",
        "batch_size": 20.0,
        "boil_size": 25.0,
        "boil_time": 60,
        "efficiency": 72.0,
        "notes": "Original notes",
        "hops": [
            {"name": "Cascade", "use": "Boil", "time": 60, "amount": 30.0},
            {"name": "Citra", "use": "Dry Hop", "time": 0, "amount": 50.0},
        ],
        "fermentables": [{"name": "Pale Malt", "amount": 5.0, "yield_": 80.0}],
        "yeasts": [{"name": "US-05", "type": "Ale", "attenuation": 78.0}],
        "miscs": [{"name": "Irish Moss", "type": "Fining", "use": "Boil"}],
    }
    payload.update(overrides)
    response = client.post("/recipes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def attach_library_rows(db_session, recipe_id):
    """Give the recipe the four library rows an imported recipe carries.

    This is what the BeerXML importer leaves behind: a water profile, a style
    and a style guideline, each with ``recipe_id`` set, plus an equipment
    profile the recipe *points at* (#451). They are what the clone must not
    touch.
    """
    equipment = models.EquipmentProfiles(name="Kettle 70L")
    db_session.add(equipment)
    db_session.flush()
    db_session.query(models.Recipes).filter(
        models.Recipes.id == recipe_id
    ).one().equipment_id = equipment.id
    db_session.add(models.WaterProfiles(name="Pilsen", recipe_id=recipe_id))
    db_session.add(models.Styles(name="American IPA", recipe_id=recipe_id))
    # StyleGuidelines has no `name`; its heading column is `block_heading`.
    db_session.add(
        models.StyleGuidelines(block_heading="BJCP 21A", recipe_id=recipe_id)
    )
    db_session.commit()


def library_snapshot(db_session):
    """Row count per library table, plus which recipe each row is attached to."""
    snapshot = {}
    for model_cls in LIBRARY_MODELS:
        rows = db_session.query(model_cls.id, model_cls.recipe_id).all()
        snapshot[model_cls.__tablename__] = sorted(
            (row.id, row.recipe_id) for row in rows
        )
    return snapshot


def ingredient_counts(db_session, recipe_id):
    return {
        "hops": db_session.query(models.RecipeHop)
        .filter(models.RecipeHop.recipe_id == recipe_id)
        .count(),
        "fermentables": db_session.query(models.RecipeFermentable)
        .filter(models.RecipeFermentable.recipe_id == recipe_id)
        .count(),
        "yeasts": db_session.query(models.RecipeYeast)
        .filter(models.RecipeYeast.recipe_id == recipe_id)
        .count(),
        "miscs": db_session.query(models.RecipeMisc)
        .filter(models.RecipeMisc.recipe_id == recipe_id)
        .count(),
    }


# --------------------------------------------------------------------------- #
# The copy itself
# --------------------------------------------------------------------------- #

def test_clone_returns_a_new_recipe_with_a_copy_name(client):
    original = make_recipe(client, name="Summer Ale")

    response = client.post(f"/recipes/{original['id']}/clone")
    assert response.status_code == 201, response.text
    clone = response.json()

    assert clone["id"] != original["id"]
    assert clone["name"] == "Summer Ale (copy)"


def test_clone_copies_the_scalar_fields(client):
    original = make_recipe(client, name="Scalars")

    clone = client.post(f"/recipes/{original['id']}/clone").json()

    for field in ("type", "brewer", "batch_size", "boil_size", "boil_time",
                  "efficiency", "notes", "version"):
        assert clone[field] == original[field], field


def test_clone_gets_its_own_ingredient_rows(client, db_session):
    original = make_recipe(client, name="Ingredients")

    clone = client.post(f"/recipes/{original['id']}/clone").json()

    # Same ingredients...
    assert [h["name"] for h in clone["hops"]] == [h["name"] for h in original["hops"]]
    assert [f["name"] for f in clone["fermentables"]] == [
        f["name"] for f in original["fermentables"]
    ]
    assert [y["name"] for y in clone["yeasts"]] == [
        y["name"] for y in original["yeasts"]
    ]
    assert [m["name"] for m in clone["miscs"]] == [
        m["name"] for m in original["miscs"]
    ]

    # ...on rows of its own, not the original's rows re-pointed.
    original_hop_ids = {h["id"] for h in original["hops"]}
    clone_hop_ids = {h["id"] for h in clone["hops"]}
    assert original_hop_ids.isdisjoint(clone_hop_ids)
    assert ingredient_counts(db_session, original["id"]) == ingredient_counts(
        db_session, clone["id"]
    )


def test_clone_copies_ingredient_values_not_just_names(client):
    original = make_recipe(client, name="Values")

    clone = client.post(f"/recipes/{original['id']}/clone").json()

    by_name = {h["name"]: h for h in clone["hops"]}
    for hop in original["hops"]:
        copied = by_name[hop["name"]]
        assert copied["amount"] == hop["amount"]
        assert copied["use"] == hop["use"]
        assert copied["time"] == hop["time"]


def test_clone_is_a_recipe_not_a_batch_copy(client, db_session):
    """``is_batch`` False and ``origin_recipe_id`` NULL, or it is not a recipe.

    ``is_batch=True`` would hide the copy from ``GET /recipes`` entirely -- the
    list filters those out as internal batch working copies. And
    ``origin_recipe_id`` means "brewed snapshot of": ``delete_recipe`` counts
    batches on a recipe *and its snapshots*, so a clone carrying it would start
    blocking deletion of the original for no reason.
    """
    original = make_recipe(client, name="Not A Batch")

    clone = client.post(f"/recipes/{original['id']}/clone").json()

    row = db_session.query(models.Recipes).filter(
        models.Recipes.id == clone["id"]
    ).one()
    assert row.is_batch is False
    assert row.origin_recipe_id is None


def test_the_clone_is_listed_by_get_recipes(client):
    """The feature is pointless if the copy does not appear in the list."""
    original = make_recipe(client, name="Listed")
    assert client.post(f"/recipes/{original['id']}/clone").status_code == 201

    names = {r["name"] for r in client.get("/recipes").json()}
    assert {"Listed", "Listed (copy)"} <= names


def test_cloning_twice_does_not_collide(client):
    """Two clones of the same recipe get distinct names.

    ``create_recipe`` rejects a duplicate name with a 400, so handing both
    copies the same name would make "clone this again" fail with an error the
    brewer cannot act on.
    """
    original = make_recipe(client, name="Twice")

    first = client.post(f"/recipes/{original['id']}/clone").json()
    second = client.post(f"/recipes/{original['id']}/clone").json()

    assert first["name"] == "Twice (copy)"
    assert second["name"] == "Twice (copy 2)"
    assert first["id"] != second["id"]


def test_cloning_a_clone_works(client):
    original = make_recipe(client, name="Chain")
    first = client.post(f"/recipes/{original['id']}/clone").json()

    second = client.post(f"/recipes/{first['id']}/clone").json()

    assert second["name"] == "Chain (copy) (copy)"
    assert len(second["hops"]) == len(original["hops"])


def test_clone_of_a_missing_recipe_is_404(client):
    response = client.post("/recipes/999999/clone")
    assert response.status_code == 404
    assert response.json()["detail"] == "Recipe not found"


def test_clone_of_a_recipe_with_no_ingredients_works(client):
    """An empty recipe is a legitimate thing to clone, not an error."""
    original = make_recipe(
        client, name="Empty", hops=[], fermentables=[], yeasts=[], miscs=[]
    )

    response = client.post(f"/recipes/{original['id']}/clone")

    assert response.status_code == 201, response.text
    clone = response.json()
    assert clone["hops"] == []
    assert clone["fermentables"] == []


# --------------------------------------------------------------------------- #
# The library (T8's rule, applied to a copy path)
# --------------------------------------------------------------------------- #

def test_clone_does_not_copy_the_library_rows(client, db_session):
    """Four library rows in, four library rows out.

    Copying them would add an equipment profile, a water profile, a style and a
    guideline to the brewer's library on every single clone -- rows that show up
    in the batch planning pickers and that nobody asked for.
    """
    original = make_recipe(client, name="Library Copy")
    attach_library_rows(db_session, original["id"])
    before = library_snapshot(db_session)

    client.post(f"/recipes/{original['id']}/clone")

    db_session.expire_all()
    assert library_snapshot(db_session) == before


def test_clone_does_not_move_the_library_rows_off_the_original(client, db_session):
    """The T8 failure with the sign flipped.

    Re-pointing ``recipe_id`` at the copy would leave the same number of rows
    in each table -- so the count test above would pass -- while quietly
    stripping the original recipe of the equipment and water it was imported
    with. Hence the snapshot carries ``recipe_id``, not just a count.
    """
    original = make_recipe(client, name="Library Move")
    attach_library_rows(db_session, original["id"])

    clone = client.post(f"/recipes/{original['id']}/clone").json()

    db_session.expire_all()
    for model_cls in LIBRARY_MODELS:
        owned_by_original = db_session.query(model_cls).filter(
            model_cls.recipe_id == original["id"]
        ).count()
        owned_by_clone = db_session.query(model_cls).filter(
            model_cls.recipe_id == clone["id"]
        ).count()
        assert owned_by_original == 1, model_cls.__tablename__
        assert owned_by_clone == 0, model_cls.__tablename__


def test_deleting_the_clone_leaves_the_original_and_the_library_intact(
    client, db_session
):
    """The round trip a brewer actually performs: clone, look, delete.

    This is the test T8 would have wanted before ``delete_batch`` ate the
    equipment library. Everything here -- the original's row, its ingredients,
    and all four library tables -- must come back to exactly where it started.
    """
    original = make_recipe(client, name="Round Trip")
    attach_library_rows(db_session, original["id"])

    library_before = library_snapshot(db_session)
    ingredients_before = ingredient_counts(db_session, original["id"])
    recipe_count_before = db_session.query(models.Recipes).count()

    clone = client.post(f"/recipes/{original['id']}/clone").json()
    delete = client.delete(f"/recipes/{clone['id']}")
    assert delete.status_code == 204, delete.text

    db_session.expire_all()
    assert library_snapshot(db_session) == library_before
    assert ingredient_counts(db_session, original["id"]) == ingredients_before
    assert db_session.query(models.Recipes).count() == recipe_count_before
    assert (
        db_session.query(models.Recipes)
        .filter(models.Recipes.id == original["id"])
        .one()
        .name
        == "Round Trip"
    )


def test_deleting_the_clone_leaves_no_orphan_ingredient_rows(client, db_session):
    """The copy's own rows go with it -- the other half of T8's lesson."""
    original = make_recipe(client, name="No Orphans")
    clone = client.post(f"/recipes/{original['id']}/clone").json()

    client.delete(f"/recipes/{clone['id']}")

    db_session.expire_all()
    assert ingredient_counts(db_session, clone["id"]) == {
        "hops": 0,
        "fermentables": 0,
        "yeasts": 0,
        "miscs": 0,
    }


def test_deleting_the_original_still_leaves_the_clone(client, db_session):
    """A clone is not a snapshot, so the original's deletion must not take it."""
    original = make_recipe(client, name="Independent")
    clone = client.post(f"/recipes/{original['id']}/clone").json()

    response = client.delete(f"/recipes/{original['id']}")
    assert response.status_code == 204, response.text

    db_session.expire_all()
    survivor = db_session.query(models.Recipes).filter(
        models.Recipes.id == clone["id"]
    ).one_or_none()
    assert survivor is not None
    assert survivor.name == "Independent (copy)"


# --------------------------------------------------------------------------- #
# Rows that belong to the original and must not follow the copy
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("model_name", "label"),
    [("RecipeVersion", "version history"), ("RecipeAttachment", "attachments")],
)
def test_clone_starts_with_no_history_or_attachments(
    client, db_session, model_name, label
):
    """A version history and an uploaded file belong to the recipe they were made on.

    Both are ``NOT NULL`` on ``recipe_id`` (so they cannot be shared even in
    principle) and neither has meaning on a copy: the clone has not been edited
    yet, and duplicating an attachment row would point two recipes at one file
    on disk, so deleting either would break the other.
    """
    original = make_recipe(client, name=f"No {label}")
    clone = client.post(f"/recipes/{original['id']}/clone").json()

    model_cls = getattr(models, model_name)
    assert (
        db_session.query(model_cls).filter(model_cls.recipe_id == clone["id"]).count()
        == 0
    )
