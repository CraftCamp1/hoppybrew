"""The Style box on the recipe detail page, and the door behind it (#413, T9).

The edit card on ``pages/recipes/[id].vue`` had a free-text "Style" box, and
``saveRecipeChanges`` sent it as a key called ``style``. ``RecipePatch`` has no
such key -- a recipe is linked to a style by ``style_id``, and ``style`` is the
relationship the backend resolves from it -- so pydantic dropped the key before
the ``setattr`` loop could see it, the request answered **200**, and the next
page load showed the old style. The same shape as #371 on the new-recipe form
and #403 on the batch planning card.

What these hold down:

- ``style_id`` is writable through ``PATCH /recipes/{id}`` and survives a
  refetch, with the resolved ``style`` coming back with it;
- an explicit ``null`` clears the style, because a recipe without one is a
  valid recipe;
- **an undeclared key is a 422**, not a silent drop (``extra="forbid"``). That
  is the regression guard for the class, not only for ``style``;
- every key the frontend sends to this endpoint is declared and accepted
  together. That inventory is why ``extra="forbid"`` could be switched on, and
  pinning it is what makes the next field added to the card fail in CI rather
  than in a brewer's browser.
"""

import pytest

import Database.Models as models

RECIPE = {
    "name": "Style Recipe",
    "version": 1,
    "type": "Ale",
    "brewer": "Tester",
    "batch_size": 20.0,
    "boil_size": 25.0,
    "boil_time": 60,
}


def make_recipe(client, db_session, name="Style Recipe"):
    response = client.post("/recipes", json={**RECIPE, "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def make_style(db_session, name="American IPA", code="21A"):
    """A style row straight through the session.

    The catalogue is normally seeded, and a style needs a category and a
    guideline source above it; none of that is what these tests are about.
    """
    style = models.BeerStyle(name=name, style_code=code)
    db_session.add(style)
    db_session.commit()
    db_session.refresh(style)
    return style


# ---------------------------------------------------------------------------
# The bug
# ---------------------------------------------------------------------------


def test_a_free_text_style_is_refused_instead_of_dropped(client, db_session):
    """Was 200 with the value discarded. Now a 422 that names ``style``."""
    recipe = make_recipe(client, db_session, name="Style refused")

    response = client.patch(
        f"/recipes/{recipe['id']}", json={"style": "American IPA"}
    )

    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert [e for e in detail if e["loc"][-1] == "style"], detail

    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["style_id"] is None
    assert after["style"] is None


def test_the_style_the_picker_sends_is_saved_and_read_back(client, db_session):
    """What the box does now: ``style_id``, and the resolved style comes back."""
    recipe = make_recipe(client, db_session, name="Style saved")
    style = make_style(db_session)

    response = client.patch(
        f"/recipes/{recipe['id']}", json={"style_id": style.id}
    )
    assert response.status_code == 200, response.text

    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["style_id"] == style.id
    assert after["style"]["name"] == "American IPA"


def test_an_explicit_null_clears_the_style(client, db_session):
    """The picker's "No style" option on a recipe that already has one.

    ``recipes.style_id`` is nullable, so this is a real intent rather than the
    #412 shape -- which is why the ``null``-refusal list is derived from the
    columns and not from "every optional key".
    """
    recipe = make_recipe(client, db_session, name="Style cleared")
    style = make_style(db_session, name="Czech Pale Lager", code="3A")

    assert (
        client.patch(
            f"/recipes/{recipe['id']}", json={"style_id": style.id}
        ).status_code
        == 200
    )
    response = client.patch(f"/recipes/{recipe['id']}", json={"style_id": None})
    assert response.status_code == 200, response.text

    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["style_id"] is None
    assert after["style"] is None


def test_the_whole_recipe_object_is_refused(client, db_session):
    """Why ``pages/recipes/[id]/edit.vue`` had to be narrowed first.

    That page sent ``recipe.value`` -- the entire payload from
    ``GET /recipes/{id}`` -- and every key ``RecipePatch`` does not declare was
    dropped in silence. With ``extra="forbid"`` the save would have been
    refused outright, so the page now sends the five boxes it has. This is the
    test that fails if it ever goes back to sending the lot.
    """
    recipe = make_recipe(client, db_session, name="Whole object")
    whole = client.get(f"/recipes/{recipe['id']}").json()

    response = client.patch(f"/recipes/{recipe['id']}", json=whole)

    assert response.status_code == 422, response.text
    refused = {e["loc"][-1] for e in response.json()["detail"]}
    # The immutable identity keys and the collections, which is the point:
    # PATCH must not be a way to re-point or rewrite any of them.
    assert {"id", "is_batch", "hops", "fermentables"} <= refused, refused


# ---------------------------------------------------------------------------
# The caller inventory
# ---------------------------------------------------------------------------

# Every key any frontend caller sends to PATCH /recipes/{id}, read off the
# three call sites (all of them go through ``useRecipes().update()``):
#
#   pages/recipes/[id].vue      saveImageUrl       image_url
#   pages/recipes/[id].vue      saveRecipeChanges  name, type, style_id,
#                                                  batch_size, boil_time,
#                                                  efficiency, notes
#   pages/recipes/[id]/edit.vue saveRecipe         name, type, brewer,
#                                                  batch_size, notes
#
# That last line said four keys in the first pass and the page has five boxes:
# Batch Size is bound with `v-model.number=`, which the grep that produced the
# list did not match. The frontend spec reads the boxes out of the rendered
# page now; this list is the backend half of the same inventory.
FRONTEND_KEYS = [
    "image_url",
    "name",
    "type",
    "style_id",
    "batch_size",
    "boil_time",
    "efficiency",
    "notes",
    "brewer",
    # The recipe page's edit form since 2.1.0 (OG and FG boxes).
    "og",
    "fg",
]


@pytest.mark.parametrize("key", FRONTEND_KEYS)
def test_every_key_the_frontend_sends_is_declared(key):
    """A unit check on the model, so a miss names the field directly."""
    import Database.Schemas as schemas

    assert key in schemas.RecipePatch.model_fields, (
        "%s is sent to PATCH /recipes/{id} by the frontend but is not declared "
        'on RecipePatch, so extra="forbid" now answers 422' % key
    )


def test_the_whole_frontend_payload_is_accepted_at_once(client, db_session):
    """Every key above in one body, which is what production has to do."""
    recipe = make_recipe(client, db_session, name="Inventory")
    style = make_style(db_session, name="Saison", code="25B")

    response = client.patch(
        f"/recipes/{recipe['id']}",
        json={
            "image_url": "data:image/png;base64,iVBORw0KGgo=",
            "name": "Renamed",
            "type": "All Grain",
            "style_id": style.id,
            "batch_size": 21.5,
            "boil_time": 75,
            "efficiency": 72.5,
            "notes": "Dry hopped on day four.",
            "brewer": "Alice",
        },
    )

    assert response.status_code == 200, response.text
    after = client.get(f"/recipes/{recipe['id']}").json()
    assert after["name"] == "Renamed"
    assert after["brewer"] == "Alice"
    assert after["boil_time"] == 75
    assert after["efficiency"] == 72.5
    assert after["notes"] == "Dry hopped on day four."
    assert after["style_id"] == style.id
