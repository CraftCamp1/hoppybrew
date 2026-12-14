"""A stored row is readable whatever is in it (#317, T9, review round 2).

The #317 bounds are refused on the way **in** and never enforced on the way
out, and this file is what holds that apart.

Why it needs holding apart: almost every bounded field is declared on a
``*Base`` class that the **read** schema inherits too -- ``Recipe(RecipeBase)``,
``FermentationReading(FermentationReadingBase)``, ``RecipeHop(RecipeHopBase)``
and a dozen more -- and FastAPI validates the *response* against that same
class. Written as ``Field(ge=0)``, the bound would therefore be enforced
against rows that are **already stored**, and one such row would take every
endpoint that serialises it down with it. Measured on this branch before the
fix, with the bound as a real constraint:

    GET /recipes                          -> 500 ResponseValidationError
    GET /recipes/{id}                     -> 500
    GET /batches/{id}/fermentation/readings -> 500

That is the same "one value takes the list down" shape that
``strict_input.py``'s docstring cites for NaN, and the same promise its
validator makes in so many words: *a read path must not start failing because
a stored row predates them.*

It is not hypothetical either. Two writers reach these columns without passing
a write schema at all, so neither is covered by the refusals:

- **iSpindel ingest** (``api/endpoints/device_ingest.py``) stores
  ``sg_from(reading.gravity, unit)``, and ``unit_conversions.sg_from`` passes a
  value straight through for any unit that is not Plato -- so a device
  reporting Plato while configured for SG stores 12.5, and a hydrometer lying
  flat out of the beer stores whatever it reads.
- **Brewfather import** (``modules/brewfather_importer``) builds ``Recipes``,
  ``RecipeHop`` and ``RecipeFermentable`` rows directly with ``_as_float``.

Both are left **storing the value as is and reading it back**, which is this
release's decision rather than an oversight: refusing at ingest would drop a
reading the device already took, and refusing at import would drop a recipe
the brewer already owns. The reading and the recipe are visible, and a brewer can
correct either through the UI -- which is exactly what was impossible while one
bad row 500'd the page the correction would be made on.

A third path had to be fixed for the same reason, and it is the subtle one
(review round 3). ``POST /recipes/{id}/scale`` (and ``scale-to-equipment``, removed in #451)
read the recipe, dumped it to a dict, edited the scaled numbers, and rebuilt
``schemas.Recipe(**data)``.
Rebuilding **from a mapping** is exactly what the validator treats as "a client
sent this", so the bounds were judged against stored values and both endpoints
raised a bare ``ValidationError`` -- an unhandled 500. They scale by copying
the models now (``model_copy(update=...)``, which does not validate), and
``scale/apply`` (#452) goes through the same helper, so writing a scaled recipe
is covered here too.

The response path itself is safe for a structural reason worth writing down:
on pydantic v2, FastAPI hands the response object straight to ``field.validate``
and only converts it to a dict for pydantic v1 (``serialize_response`` ->
``if not hasattr(field, "serialize")``). So a returned ORM row is validated by
attribute and a returned model is validated as a model. Neither is a mapping,
and the mapping-only pass never runs. Traced across these endpoints: the bound
check fires **once**, on request-body parsing, and nowhere else.

The rows here are inserted through the ORM on purpose. Going through the API
would prove nothing: the API is the half that refuses them.
"""

from datetime import datetime

import pytest

import Database.Models as models


def make_recipe(db_session, **columns):
    recipe = models.Recipes(is_batch=False, **columns)
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)
    return recipe


def make_batch_with_reading(db_session, **reading_columns):
    recipe = make_recipe(db_session, name="Readings subject")
    batch = models.Batches(
        batch_name="Readings batch",
        batch_number=1,
        batch_size=20.0,
        brewer="Tester",
        brew_date=datetime(2026, 3, 21, 8, 0, 0),
        recipe_id=recipe.id,
    )
    db_session.add(batch)
    db_session.commit()
    db_session.refresh(batch)
    batch_id = batch.id

    reading = models.FermentationReadings(batch_id=batch_id, **reading_columns)
    db_session.add(reading)
    db_session.commit()
    return batch_id


# ---------------------------------------------------------------------------
# The recipe list, which is where an imported recipe would land
# ---------------------------------------------------------------------------

OUT_OF_RANGE_RECIPE_COLUMNS = [
    # (column, value, the bound it is outside, how it gets there)
    ("og", 1.3, "gravity 0.9-1.2", "a Brewfather recipe with a Plato OG"),
    ("fg", 0.5, "gravity 0.9-1.2", "a typo in an imported recipe"),
    ("efficiency", 120.0, "percentage 0-100", "an efficiency recorded as a ratio"),
    ("batch_size", -1.0, "non-negative", "a sign lost in an import"),
    ("primary_temp", -300.0, "at or above absolute zero", "a sensor fault"),
    ("est_color", -5.0, "non-negative", "a colour conversion gone negative"),
]


@pytest.mark.parametrize(
    "column,value,bound,how",
    OUT_OF_RANGE_RECIPE_COLUMNS,
    ids=[c for c, _, _, _ in OUT_OF_RANGE_RECIPE_COLUMNS],
)
def test_a_stored_out_of_range_recipe_is_still_readable(
    client, db_session, column, value, bound, how
):
    """One such row used to be a 500 for the **whole** recipe list."""
    recipe = make_recipe(db_session, name=f"Out of range {column}", **{column: value})

    listing = client.get("/recipes")
    assert listing.status_code == 200, (
        "%s=%r (%s, outside %s) made GET /recipes a %s. One stored row must "
        "not take the list down." % (column, value, how, bound, listing.status_code)
    )
    assert any(r["id"] == recipe.id for r in listing.json())

    detail = client.get(f"/recipes/{recipe.id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()[column] == value


def test_a_stored_out_of_range_ingredient_is_still_readable(client, db_session):
    """The ingredient collections come back inside the recipe, so they count too."""
    recipe = make_recipe(db_session, name="Out of range hop")
    db_session.add(
        models.RecipeHop(recipe_id=recipe.id, name="Cascade", amount=-28.0, alpha=140.0)
    )
    db_session.commit()

    assert client.get("/recipes").status_code == 200
    detail = client.get(f"/recipes/{recipe.id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["hops"][0]["amount"] == -28.0
    assert detail.json()["hops"][0]["alpha"] == 140.0


# ---------------------------------------------------------------------------
# The readings list, which is where an iSpindel reading lands
# ---------------------------------------------------------------------------

OUT_OF_RANGE_READINGS = [
    ("gravity", 12.5, "an iSpindel reporting Plato on a device set to SG"),
    ("gravity", 0.85, "a hydrometer lying flat, out of the beer"),
    ("temperature", -300.0, "a sensor fault"),
    ("ph", 20.0, "a probe out of calibration"),
]


@pytest.mark.parametrize(
    "column,value,how",
    OUT_OF_RANGE_READINGS,
    ids=[f"{c}={v}" for c, v, _ in OUT_OF_RANGE_READINGS],
)
def test_a_stored_out_of_range_reading_is_still_readable(
    client, db_session, column, value, how
):
    """``device_ingest`` writes straight to the column; the list must survive it."""
    batch_id = make_batch_with_reading(db_session, **{column: value})

    response = client.get(f"/batches/{batch_id}/fermentation/readings")

    assert response.status_code == 200, (
        "%s=%r (%s) made the readings list a %s. The brewer could not have seen "
        "the reading to correct it." % (column, value, how, response.status_code)
    )
    readings = response.json()
    assert readings and readings[0][column] == value


# ---------------------------------------------------------------------------
# And the other half: the same values are still refused on the way in
# ---------------------------------------------------------------------------


def test_the_same_values_are_still_refused_from_a_client(client):
    """Readable out does not mean acceptable in. Both halves, in one place.

    Without this, "stored rows stay readable" could be satisfied by deleting
    the bounds, which is the opposite of what #317 asked for.
    """
    body = {
        "name": "Refused on the way in",
        "version": 1,
        "type": "Ale",
        "brewer": "Tester",
        "batch_size": 20.0,
        "boil_size": 25.0,
        "boil_time": 60,
    }
    for column, value, _bound, _how in OUT_OF_RANGE_RECIPE_COLUMNS:
        response = client.post(
            "/recipes", json={**body, "name": f"Refused {column}", column: value}
        )
        assert response.status_code == 422, (
            f"{column}={value!r} was accepted: {response.text}"
        )
        assert [e for e in response.json()["detail"] if e["loc"][-1] == column]


# ---------------------------------------------------------------------------
# The scale endpoints, which rebuilt the read schema from a dict
# ---------------------------------------------------------------------------


# What scaling legitimately rewrites, so the carry-through assertion below
# does not ask a scaled value to equal the stored one: `batch_size` is the
# whole point of the request, and `est_color` is recomputed from the scaled
# ingredients along with `abv`, `est_abv` and `ibu`.
SCALE_REWRITES = {"batch_size", "est_color"}


@pytest.mark.parametrize(
    "column,value,bound,how",
    OUT_OF_RANGE_RECIPE_COLUMNS,
    ids=[c for c, _, _, _ in OUT_OF_RANGE_RECIPE_COLUMNS],
)
def test_scaling_a_stored_out_of_range_recipe_still_works(
    client, db_session, column, value, bound, how
):
    """Both scale endpoints, against a row that already breaks a bound.

    These rebuilt ``schemas.Recipe`` **from a dict**, which the mapping-only
    pass reads as client input -- so a stored `og=1.3` raised a bare
    ``ValidationError`` inside the endpoint and the caller got a 500. Measured
    on `ece272a1` before the fix: 200 for a clean recipe, 500 for every row in
    this list.
    """
    columns = {"batch_size": 20.0, "boil_size": 25.0}
    columns[column] = value  # the parametrised column wins over the default
    recipe = make_recipe(db_session, name=f"Scale {column}", **columns)

    scaled = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 40.0}
    )
    assert scaled.status_code == 200, (
        "%s=%r (%s, outside %s) made POST /recipes/{id}/scale a %s"
        % (column, value, how, bound, scaled.status_code)
    )
    assert scaled.json()["scaled_recipe"]["batch_size"] == 40.0
    if column not in SCALE_REWRITES:
        # Carried through untouched rather than corrected or dropped: scaling
        # is not the place a stored value gets fixed.
        assert scaled.json()["scaled_recipe"][column] == value

    # Applying it is the other half of the same path (#452), and it writes.
    applied = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 40.0}
    )
    assert applied.status_code == 200, (
        "%s=%r (%s, outside %s) made POST /recipes/{id}/scale/apply a %s"
        % (column, value, how, bound, applied.status_code)
    )
    assert applied.json()["batch_size"] == 40.0


def test_scaling_a_recipe_with_a_stored_out_of_range_hop_still_works(
    client, db_session
):
    """The ingredient collections go through the same rebuild.

    ``alpha=140`` and ``amount=-28`` are both outside a bound and both are
    shapes an import can produce.
    """
    recipe = make_recipe(
        db_session, name="Scale bad hop", batch_size=20.0, boil_size=25.0
    )
    db_session.add(
        models.RecipeHop(
            recipe_id=recipe.id, name="Cascade", amount=-28.0, alpha=140.0
        )
    )
    db_session.commit()

    scaled = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 40.0}
    )
    assert scaled.status_code == 200, scaled.text
    # Scaled, not refused and not silently dropped: -28 g at double the batch.
    assert scaled.json()["scaled_recipe"]["hops"][0]["amount"] == -56.0
    assert scaled.json()["scaled_recipe"]["hops"][0]["alpha"] == 140.0

    applied = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 40.0}
    )
    assert applied.status_code == 200, applied.text


def test_scaling_a_clean_recipe_still_scales(client, db_session):
    """The counter-case: `model_copy` must not have stopped it scaling.

    A fix that made the endpoint return the recipe unscaled would also make
    every test above pass.
    """
    recipe = make_recipe(
        db_session, name="Scale clean", batch_size=20.0, boil_size=25.0
    )
    db_session.add(
        models.RecipeHop(recipe_id=recipe.id, name="Cascade", amount=28.0, alpha=5.5)
    )
    db_session.add(
        models.RecipeFermentable(
            recipe_id=recipe.id, name="Pale Malt", amount=4.5, yield_=80.0
        )
    )
    db_session.commit()

    response = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 40.0}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["scale_factor"] == 2.0
    assert body["original_batch_size"] == 20.0
    assert body["scaled_recipe"]["batch_size"] == 40.0
    assert body["scaled_recipe"]["boil_size"] == 50.0
    assert body["scaled_recipe"]["hops"][0]["amount"] == 56.0
    assert body["scaled_recipe"]["fermentables"][0]["amount"] == 9.0
    # Untouched by scaling, and still there after the copy.
    assert body["scaled_recipe"]["hops"][0]["alpha"] == 5.5


def test_scaling_a_misc_scales_its_batch_size(client, db_session):
    """`model_copy` does not coerce, so the scaled value is the field's type.

    The dict rebuild this replaced coerced to the `int` the field was, and
    refused outright with `int_from_float` (a 500) whenever the scaled value
    had a fraction; the fix that followed rounded it, 25 L at x1.5 to 38.
    Since ``0089_column_types`` (#604) the field is a float, as the column is
    on both tables, so the rounding went too (#622): 37.5, not 38 and not an
    error.
    """
    recipe = make_recipe(
        db_session, name="Scale misc", batch_size=20.0, boil_size=25.0
    )
    db_session.add(
        models.RecipeMisc(
            recipe_id=recipe.id, name="Irish Moss", amount=10.0, batch_size=25
        )
    )
    db_session.commit()

    response = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 30.0}
    )

    assert response.status_code == 200, response.text
    scaled_batch_size = response.json()["scaled_recipe"]["miscs"][0]["batch_size"]
    assert scaled_batch_size == 37.5, scaled_batch_size
    assert response.json()["scaled_recipe"]["miscs"][0]["amount"] == 15.0


def test_the_bound_is_only_ever_checked_on_request_parsing(client, db_session):
    """The seam itself, asserted rather than described.

    `InputBound` is metadata pydantic ignores, applied by `WriteModel` only
    when it is handed a mapping. That makes "refused in, never out" a property
    of *where the check runs*, so this counts the runs: a scale request, which
    both reads a stored row and returns a model, must check bounds exactly once
    -- for its own request body (`target_batch_size`).
    """
    from Database.Schemas import strict_input

    recipe = make_recipe(
        db_session, name="Counted", batch_size=20.0, boil_size=25.0, og=1.3
    )

    calls = []
    original = strict_input.WriteModel._bound_errors.__func__

    def counting(cls, name, field, value):
        calls.append(name)
        return original(cls, name, field, value)

    strict_input.WriteModel._bound_errors = classmethod(counting)
    try:
        response = client.post(
            f"/recipes/{recipe.id}/scale", json={"target_batch_size": 40.0}
        )
    finally:
        strict_input.WriteModel._bound_errors = classmethod(original)

    assert response.status_code == 200, response.text
    assert calls == ["target_batch_size"], (
        "the bound was checked on something other than the request body: %s"
        % calls
    )
