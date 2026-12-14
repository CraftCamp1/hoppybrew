"""A new recipe stores "not recorded", not 0, for what nobody filled in (#414).

``pages/recipes/newRecipe.vue`` declared ~40 keys of ``RecipeBase`` with ``0``
in every numeric one and ``''`` in every string one, and posted the lot.
Fifteen of those numbers had no box on the form and existed only to be posted
as 0. Every one of those columns is nullable, so a field the brewer never
touched was stored as a measured 0 and the recipe page read it back as FG
0.000, 0 EBC, ABV 0.0%.

Two halves are pinned here, both on the server:

- **an omitted key becomes NULL**, which is what makes "post only what was
  entered" a complete fix. ``create_recipe`` builds the model from
  ``recipe.model_dump()`` with no ``exclude_unset``, so a key the request left
  out arrives as ``None`` and is written as NULL rather than skipped. That is
  the behaviour the frontend now depends on, so it is held down here rather
  than assumed.
- **the payload the form used to send is refused outright.** Since release 13
  ``og``, ``fg``, ``est_og`` and ``est_fg`` carry the ``Gravity`` input bound
  (``ge=0.9``, #317), so a 0 in any of them is a 422. ``est_og`` and ``est_fg``
  have no box on the form at all, which means no way of filling it in could
  save: the Create Recipe page was dead on live, not merely untruthful. This
  test is the record of why the form must omit rather than zero-fill, and it
  fails if someone widens the bound to paper over a form that still posts 0.
"""

import pytest

# The columns the form posts nothing for when their box is empty. Each is
# nullable, and each used to arrive as 0.
UNFILLED_NUMERIC_COLUMNS = [
    "boil_size",
    "efficiency",
    # `og` is not here: it is one of the five boxes the payload below fills in.
    "fg",
    "est_og",
    "est_fg",
    "est_color",
    "ibu",
    "abv",
    "est_abv",
    "taste_rating",
    "fermentation_stages",
    "primary_age",
    "primary_temp",
    "secondary_age",
    "secondary_temp",
    "tertiary_age",
    "age",
    "age_temp",
    "actual_efficiency",
    "calories",
]

UNFILLED_STRING_COLUMNS = [
    "brewer",
    "asst_brewer",
    "notes",
    "taste_notes",
    "carbonation_used",
    "ibu_method",
    "display_batch_size",
    "display_boil_size",
    "display_og",
    "display_fg",
    "display_primary_temp",
    "display_secondary_temp",
    "display_tertiary_temp",
    "display_age_temp",
]

# What the fixed form sends for "name, type, batch size, boil time and OG" --
# the acceptance case on the task. Nothing else.
ONLY_WHAT_WAS_ENTERED = {
    "name": "Only What Was Entered",
    "version": 1,
    "type": "All Grain",
    "batch_size": 20.0,
    "boil_time": 60,
    "og": 1.050,
}


def test_an_omitted_key_is_stored_as_null(client):
    created = client.post("/recipes", json=ONLY_WHAT_WAS_ENTERED)
    assert created.status_code == 201, created.text

    # Read it back through the API the recipe page uses, not off the session,
    # so this covers the round trip the brewer actually sees.
    recipe_id = created.json()["id"]
    fetched = client.get(f"/recipes/{recipe_id}")
    assert fetched.status_code == 200, fetched.text
    body = fetched.json()

    for column in UNFILLED_NUMERIC_COLUMNS:
        assert body[column] is None, f"{column} came back as {body[column]!r}, not null"
    for column in UNFILLED_STRING_COLUMNS:
        assert body[column] is None, f"{column} came back as {body[column]!r}, not null"


def test_what_was_entered_is_stored(client):
    created = client.post(
        "/recipes", json={**ONLY_WHAT_WAS_ENTERED, "name": "Entered Survives"}
    )
    assert created.status_code == 201, created.text

    body = client.get(f"/recipes/{created.json()['id']}").json()
    assert body["name"] == "Entered Survives"
    assert body["type"] == "All Grain"
    assert body["batch_size"] == 20.0
    assert body["boil_time"] == 60
    assert body["og"] == pytest.approx(1.050)
    assert body["version"] == 1


def test_a_typed_zero_is_kept(client):
    """"Not recorded" and "measured 0" are different claims.

    0 IBU on a no-hop recipe is a real measurement, so an explicit 0 has to
    survive. Only an *absent* key means "not recorded".
    """
    created = client.post(
        "/recipes",
        json={**ONLY_WHAT_WAS_ENTERED, "name": "Measured Zero", "ibu": 0},
    )
    assert created.status_code == 201, created.text

    body = client.get(f"/recipes/{created.json()['id']}").json()
    assert body["ibu"] == 0
    # ...and the neighbouring unfilled one is still null, so the two are really
    # being told apart.
    assert body["abv"] is None


@pytest.mark.parametrize("field", ["og", "fg", "est_og", "est_fg"])
def test_a_zero_gravity_is_refused(client, field):
    """The reason the form must omit instead of posting 0.

    ``Gravity`` is bounded ``ge=0.9``: a gravity of 0 is not a reading, it is
    an unfilled box. Posting one is a 422, which is what made the old form
    unable to save at all.
    """
    response = client.post(
        "/recipes",
        json={**ONLY_WHAT_WAS_ENTERED, "name": f"Zero {field}", field: 0},
    )
    assert response.status_code == 422, response.text
    assert any(
        error["loc"][-1] == field for error in response.json()["detail"]
    ), response.text


def test_the_payload_the_old_form_sent_is_refused(client):
    """Verbatim regression guard for the dead Create Recipe page.

    This is the body ``newRecipe.vue`` built for "name, type, batch size, boil
    time and OG" before #414: every other number zero-filled. It is refused on
    three keys, two of which (``est_og``, ``est_fg``) the form had no box for.
    """
    old_payload = {
        "name": "The Old Payload",
        "version": 0,
        "type": "All Grain",
        "brewer": "",
        "asst_brewer": "",
        "batch_size": 20.0,
        "boil_size": 0,
        "boil_time": 60,
        "efficiency": 0,
        "notes": "",
        "taste_notes": "",
        "taste_rating": 0,
        "og": 1.050,
        "fg": 0,
        "fermentation_stages": 0,
        "primary_age": 0,
        "primary_temp": 0,
        "secondary_age": 0,
        "secondary_temp": 0,
        "tertiary_age": 0,
        "age": 0,
        "age_temp": 0,
        "carbonation_used": "",
        "est_og": 0,
        "est_fg": 0,
        "est_color": 0,
        "ibu": 0,
        "ibu_method": "",
        "est_abv": 0,
        "abv": 0,
        "actual_efficiency": 0,
        "calories": 0,
        "display_batch_size": "",
        "hops": [],
        "fermentables": [],
        "miscs": [],
        "yeasts": [],
    }

    response = client.post("/recipes", json=old_payload)
    assert response.status_code == 422, response.text

    refused = {tuple(error["loc"])[-1] for error in response.json()["detail"]}
    assert refused == {"fg", "est_og", "est_fg"}, refused
