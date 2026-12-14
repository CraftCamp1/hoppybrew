"""Scaling a recipe to a different batch size (#452).

The owner's words: *"if i however do have a recipe which is scaled to lets say 15
liters, and id like to scale it up to 50 liters, it would be very helpful to
have a auto scaling button."*

``POST /recipes/{id}/scale`` already computed a scaled recipe before this
change -- and threw it away. It returned the scaled numbers and wrote nothing,
so no button could be wired to it: pressing it would show new weights and the
next page load would show the old ones. ``POST /recipes/{id}/scale/apply`` is
the half that was missing.

## Why uniform scaling is the right maths, and what that makes testable

Multiplying every weight and every volume by the same factor leaves the beer
unchanged. Three independent reasons, each a formula the app already
implements:

- **Gravity.** Gravity points are ``(weight x yield x efficiency) / volume``
  (Palmer, *How to Brew*, 3rd ed., ch. 12 "Understanding Efficiency"). Both
  weight and volume carry the factor, so it cancels: OG and FG come out
  identical, which is why they are carried through rather than recomputed.
- **Bitterness.** Tinseth IBU is ``utilisation x (alpha acid mg / litre)``
  (Glenn Tinseth, "The Hop Page", the formula in
  ``modules.brewing_calculations.recipe_ibu``). Utilisation depends on the OG,
  the times and the hop use, none of which the factor touches; mg/L has the
  factor top and bottom. So IBU is invariant.
- **Colour.** Morey's equation takes MCU = ``(weight x colour) / volume``
  (Dan Morey, "Approximating SRM"), invariant for the same reason.

So the acceptance test for a scaler is not "the numbers got bigger". It is
**the beer did not change**: scale by any factor and OG, FG, ABV, IBU and
colour must come back the same. That is what ``test_scaling_holds_the_beer_*``
asserts, and it is a far stronger check than comparing against a table of
expected grams, because it fails if any one amount is scaled by the wrong
factor, is missed, or is scaled twice.

Cross-check against Brewfather, which is what the original install's recipes
were imported from: its recipe scaler reports an unchanged OG/IBU/EBC when the
batch size is changed with "scale recipe" on, and BeerSmith's "Scale Recipe"
tool behaves the same way. The invariance here is the same contract.

## What is deliberately not scaled

- Times, temperatures and percentages: a 50 L batch is not boiled for three
  times as long.
- Hop alpha acids: a property of the hop, not of how much you use.
- **Water ion concentrations.** ``water`` stores ppm, which is already
  per-litre, so scaling those would be a chemistry error -- double the water
  and the calcium concentration is unchanged. Only ``water.amount``, a volume,
  scales.
- ``style_id`` and the style guideline rows: scaling does not change the style.

## Why ``display_amount`` is cleared rather than kept

The recipe page renders ``formatAmount(amount, display_amount)``, whose first
line is ``if (displayAmount) return displayAmount``. So a stale string does not
merely look untidy, it **wins over the scaled number** and the page shows the
pre-scale weight. Live has ``display_amount`` NULL on all 900 recipe-ingredient
rows today, but the BeerXML importer sets it, so the hazard is real rather than
theoretical. Clearing it is the honest answer: the string said "2 oz" about an
amount that no longer exists, and recomputing it would mean guessing which unit
the brewer had meant.
"""

import json

import pytest

import Database.Models as models
from modules.brewing_calculations import calculate_ibu_tinseth, calculate_srm_morey
from modules.colour import stored_malt_colour_to_lovibond


# A recipe worth scaling: two fermentables so the colour average is weighted by
# something, and three hop additions at different times so utilisation differs
# per addition. A single addition would pass a scaler that mixed up which hop
# got which factor.
def _make_recipe(db_session, **overrides):
    columns = {
        "name": "Scaling subject",
        "batch_size": 15.0,
        "boil_size": 18.0,
        "boil_time": 60,
        "efficiency": 75.0,
        "og": 1.055,
        "fg": 1.012,
    }
    columns.update(overrides)
    recipe = models.Recipes(**columns)
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)
    return recipe


def _add_ingredients(db_session, recipe_id):
    db_session.add_all(
        [
            # kilograms, as recipes persist fermentables
            models.RecipeFermentable(
                recipe_id=recipe_id, name="Pilsner malt", amount=4.2, color=3.0
            ),
            models.RecipeFermentable(
                recipe_id=recipe_id, name="Munich malt", amount=0.8, color=15.0
            ),
            # grams, as recipes persist hops
            models.RecipeHop(
                recipe_id=recipe_id,
                name="Magnum",
                amount=12.0,
                alpha=12.0,
                time=60,
                use="Boil",
            ),
            models.RecipeHop(
                recipe_id=recipe_id,
                name="Citra",
                amount=30.0,
                alpha=11.5,
                time=10,
                use="Boil",
            ),
            models.RecipeHop(
                recipe_id=recipe_id,
                name="Mosaic",
                amount=50.0,
                alpha=12.5,
                time=0,
                use="Dry Hop",
            ),
            models.RecipeMisc(
                recipe_id=recipe_id, name="Calcium chloride", amount=3.0, time=60.0
            ),
            models.RecipeYeast(
                recipe_id=recipe_id, name="SafAle US-05", amount=11.5
            ),
        ]
    )
    db_session.commit()


def _by_name(rows):
    return {row["name"]: row for row in rows}


# --------------------------------------------------------------------------
# The invariant: scaling must not change the beer
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "target,factor_label",
    [
        (50.0, "15 -> 50 L, the case the owner asked for"),
        (5.0, "scaling down, 15 -> 5 L"),
        (33.0, "a non-integer factor, 15 -> 33 L"),
    ],
)
def test_scaling_holds_the_beer_identical_on_preview(
    client, db_session, target, factor_label
):
    """OG, FG, ABV, IBU and colour must come back unchanged. See module docstring."""
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    before = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 15.0}
    )
    after = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": target}
    )
    assert before.status_code == 200 and after.status_code == 200

    b, a = before.json(), after.json()
    assert a["scaled_recipe"]["og"] == b["scaled_recipe"]["og"], factor_label
    assert a["scaled_recipe"]["fg"] == b["scaled_recipe"]["fg"], factor_label
    for metric in ("abv", "ibu", "srm"):
        expected, actual = b["metrics"][metric], a["metrics"][metric]
        assert expected is not None, f"{metric} not computed for the baseline"
        assert actual == pytest.approx(expected, rel=1e-9), (
            "%s changed under scaling (%s): %r -> %r"
            % (metric, factor_label, expected, actual)
        )


def test_every_amount_carries_the_same_factor(client, db_session):
    """One factor, applied once, to all four ingredient collections."""
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 50.0}
    )
    assert response.status_code == 200
    body = response.json()
    factor = 50.0 / 15.0
    assert body["scale_factor"] == pytest.approx(factor)

    scaled = body["scaled_recipe"]
    assert scaled["batch_size"] == 50.0
    assert scaled["boil_size"] == pytest.approx(18.0 * factor)

    hops = _by_name(scaled["hops"])
    assert hops["Magnum"]["amount"] == pytest.approx(12.0 * factor)
    assert hops["Citra"]["amount"] == pytest.approx(30.0 * factor)
    assert hops["Mosaic"]["amount"] == pytest.approx(50.0 * factor)
    # Not scaled: a property of the hop, not of the batch.
    assert hops["Magnum"]["alpha"] == 12.0
    assert hops["Citra"]["time"] == 10

    fermentables = _by_name(scaled["fermentables"])
    assert fermentables["Pilsner malt"]["amount"] == pytest.approx(4.2 * factor)
    assert fermentables["Munich malt"]["amount"] == pytest.approx(0.8 * factor)
    assert fermentables["Munich malt"]["color"] == 15.0

    assert _by_name(scaled["miscs"])["Calcium chloride"]["amount"] == pytest.approx(
        3.0 * factor
    )
    assert _by_name(scaled["yeasts"])["SafAle US-05"]["amount"] == pytest.approx(
        11.5 * factor
    )


def test_the_invariant_is_the_app_s_own_arithmetic(client, db_session):
    """The same claim, computed directly, so the test does not just compare the
    endpoint with itself.

    ``calculate_ibu_tinseth`` and ``calculate_srm_morey`` are called here with
    hand-scaled inputs. If the endpoint and these formulas ever disagree about
    what scaling means, this fails even though the invariance test above would
    not.
    """
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)
    factor = 50.0 / 15.0

    # Tinseth, computed by hand over the scaled batch volume (#454: the batch
    # volume, not the boil size). Only the two boil additions bitter; the dry
    # hop has time=0 and use="Dry Hop". No form, so no pellet factor.
    expected_ibu = calculate_ibu_tinseth(
        alpha_acid=12.0,
        weight_g=12.0 * factor,
        boil_time_min=60.0,
        batch_size_l=15.0 * factor,
        gravity=1.055,
    ) + calculate_ibu_tinseth(
        alpha_acid=11.5,
        weight_g=30.0 * factor,
        boil_time_min=10.0,
        batch_size_l=15.0 * factor,
        gravity=1.055,
    )
    # Morey, with the weighted average colour of the two fermentables -- each
    # converted from the unit it is stored in to the degrees Lovibond the
    # equation takes (#427).
    total_kg = (4.2 + 0.8) * factor
    avg_color = (
        4.2 * stored_malt_colour_to_lovibond(3.0)
        + 0.8 * stored_malt_colour_to_lovibond(15.0)
    ) / (4.2 + 0.8)
    expected_srm = calculate_srm_morey(avg_color, total_kg, 50.0)

    body = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 50.0}
    ).json()
    assert body["metrics"]["ibu"] == pytest.approx(expected_ibu, rel=1e-9)
    assert body["metrics"]["srm"] == pytest.approx(expected_srm, rel=1e-9)


# --------------------------------------------------------------------------
# Applying the scale: the half that was missing
# --------------------------------------------------------------------------


def test_apply_persists_the_scaled_recipe(client, db_session):
    """The preview endpoint wrote nothing. This one must write everything."""
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0}
    )
    assert response.status_code == 200, response.text
    factor = 50.0 / 15.0

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.batch_size == 50.0
    assert stored.boil_size == pytest.approx(18.0 * factor)

    hops = {
        hop.name: hop
        for hop in db_session.query(models.RecipeHop).filter_by(recipe_id=recipe.id)
    }
    assert hops["Magnum"].amount == pytest.approx(12.0 * factor)
    assert hops["Mosaic"].amount == pytest.approx(50.0 * factor)
    fermentables = {
        f.name: f
        for f in db_session.query(models.RecipeFermentable).filter_by(
            recipe_id=recipe.id
        )
    }
    assert fermentables["Pilsner malt"].amount == pytest.approx(4.2 * factor)
    assert (
        db_session.query(models.RecipeMisc)
        .filter_by(recipe_id=recipe.id)
        .one()
        .amount
        == pytest.approx(3.0 * factor)
    )
    assert (
        db_session.query(models.RecipeYeast)
        .filter_by(recipe_id=recipe.id)
        .one()
        .amount
        == pytest.approx(11.5 * factor)
    )


def test_apply_survives_a_reload(client, db_session):
    """What the brewer actually checks: open the recipe again."""
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})
    reloaded = client.get(f"/recipes/{recipe.id}")
    assert reloaded.status_code == 200
    body = reloaded.json()
    assert body["batch_size"] == 50.0
    assert _by_name(body["hops"])["Magnum"]["amount"] == pytest.approx(
        12.0 * 50.0 / 15.0
    )


def test_apply_holds_the_beer_identical(client, db_session):
    """The invariant again, this time against what was written to the database.

    Scaling in place is only safe if the stored estimates still describe the
    stored recipe afterwards. A preview that holds OG/IBU/colour and an apply
    that stores something else would be worse than no button at all.
    """
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    before = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 15.0}
    ).json()["metrics"]
    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})
    after = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 50.0}
    ).json()["metrics"]

    for metric in ("abv", "ibu", "srm"):
        assert after[metric] == pytest.approx(before[metric], rel=1e-9), metric

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.og == 1.055, "OG must not drift: scaling does not change gravity"
    assert stored.fg == 1.012


def test_apply_does_not_overwrite_the_stored_estimates(client, db_session):
    """A stored IBU that disagrees with the app's own sum is left alone.

    Found on the preview against a triple IPA on the original install, whose
    Brewfather-imported ``ibu`` is 89.2 while this app's Tinseth sum over the
    same hops is 96.9. The first version of ``scale/apply`` recomputed the
    estimates and wrote them, so scaling that recipe moved its bitterness by
    nearly 8 IBU -- and from the brewer's side the cause was pressing Scale.

    Scaling has no business changing them: they are invariant under a uniform
    factor, which is the entire argument for scaling this way. The
    app-versus-Brewfather disagreement is real and worth settling (#454), but
    not here and not silently.
    """
    recipe = _make_recipe(db_session, ibu=89.2, est_color=8.1, abv=12.08)
    _add_ingredients(db_session, recipe.id)

    computed = client.post(
        f"/recipes/{recipe.id}/scale", json={"target_batch_size": 15.0}
    ).json()["metrics"]
    assert computed["ibu"] != pytest.approx(89.2, abs=0.5), (
        "this test is only meaningful while the app's IBU differs from the "
        "stored one; it computes %r" % (computed["ibu"],)
    )

    assert (
        client.post(
            f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0}
        ).status_code
        == 200
    )

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.ibu == 89.2, "the stored bitterness must survive scaling"
    assert stored.est_color == 8.1
    assert stored.abv == 12.08


def test_apply_keeps_the_stored_ibu_for_a_hand_set_boil_size(client, db_session):
    """A boil size chosen by hand no longer moves the bitterness (#454).

    Until #454 this was the one case that recomputed: the app divided by the
    boil size, so a different one gave a different IBU. The IBU is now over
    the batch volume at the OG, as Brewfather computes it, so the boil size
    does not enter it and a recompute would only replace the imported figure
    with the app's own -- exactly what scaling must not do (#452).
    """
    recipe = _make_recipe(db_session, ibu=89.2)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply",
        # Proportional would be 60 L; 75 L is a deliberately different boil.
        json={"target_batch_size": 50.0, "target_boil_size": 75.0},
    )
    assert response.status_code == 200, response.text

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.boil_size == 75.0
    assert stored.ibu == 89.2


def test_apply_leaves_the_stored_ibu_alone_for_a_proportional_boil_size(
    client, db_session
):
    """Sending the proportional boil size explicitly is still just scaling."""
    recipe = _make_recipe(db_session, ibu=89.2)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply",
        # 18 L * (50/15) = 60 L, i.e. exactly what scaling would have chosen.
        json={"target_batch_size": 50.0, "target_boil_size": 60.0},
    )
    assert response.status_code == 200, response.text

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.boil_size == 60.0
    assert stored.ibu == 89.2


def test_ingredients_keep_their_order_across_a_scale(client, db_session):
    """Two additions of the same hop must not swap places.

    Found on the preview, and it reads as an arithmetic bug rather than an
    ordering one. The ingredient collections had no ``order_by``, so Postgres
    returned them in heap order -- and an UPDATE moves a rewritten row to the
    end of the heap. Scaling live recipe 18 therefore reordered its 15 hop
    rows, and anything pairing two responses by position (the scaling sheet's
    before/after table is exactly that) showed the scaled weight of the 17 g
    addition beside the 16 g one.
    """
    recipe = _make_recipe(db_session)
    # Four additions of one hop at four different times, in a known order.
    for amount, minutes in ((16.0, 60), (17.0, 15), (50.0, 5), (40.0, 0)):
        db_session.add(
            models.RecipeHop(
                recipe_id=recipe.id,
                name="Azacca",
                amount=amount,
                alpha=12.0,
                time=minutes,
                use="Boil",
            )
        )
    db_session.add_all(
        [
            models.RecipeFermentable(
                recipe_id=recipe.id, name="Pale Ale", amount=6.0736, color=3.0
            ),
            models.RecipeFermentable(
                recipe_id=recipe.id, name="Dextrose", amount=1.3312, color=0.0
            ),
        ]
    )
    db_session.commit()

    def amounts(payload):
        return [
            (key, item["name"], item["amount"])
            for key in ("fermentables", "hops", "miscs", "yeasts")
            for item in payload[key]
        ]

    before = amounts(client.get(f"/recipes/{recipe.id}").json())
    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})
    after = amounts(client.get(f"/recipes/{recipe.id}").json())

    factor = 50.0 / 15.0
    assert [(k, n) for k, n, _ in after] == [(k, n) for k, n, _ in before], (
        "the collections came back in a different order: %r vs %r"
        % ([n for _, n, _ in before], [n for _, n, _ in after])
    )
    for (_, name, was), (_, _, now) in zip(before, after):
        assert now == pytest.approx(was * factor), name


def test_apply_snapshots_the_original_first(client, db_session):
    """There is something to go back to.

    ``recipe_versions`` exists and has 0 rows on live -- nothing used it. An
    irreversible rewrite of a recipe a brewer has brewed dozens of batches from is not
    something to ship without an undo, and the table for it was already there.
    """
    recipe = _make_recipe(db_session)
    _add_ingredients(db_session, recipe.id)

    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})

    versions = (
        db_session.query(models.RecipeVersion).filter_by(recipe_id=recipe.id).all()
    )
    assert len(versions) == 1, "the pre-scale recipe must be snapshotted"
    snapshot = json.loads(versions[0].recipe_snapshot)
    assert snapshot["batch_size"] == 15.0, "the snapshot holds the recipe as it was"
    assert _by_name(snapshot["hops"])["Magnum"]["amount"] == 12.0
    assert "15" in (versions[0].version_name or "") and "50" in (
        versions[0].version_name or ""
    ), "the version should say what it was scaled from and to: %r" % (
        versions[0].version_name,
    )


def test_apply_clears_stale_display_amounts(client, db_session):
    """A display string that wins over the scaled number must not survive.

    ``formatAmount`` in the recipe blocks returns ``display_amount`` when it is
    set, so leaving "12 g" on a hop that now holds 40 g would show the brewer
    the pre-scale weight on the page they scaled.
    """
    recipe = _make_recipe(db_session)
    recipe.display_batch_size = "15 L"
    recipe.display_boil_size = "18 L"
    db_session.add(
        models.RecipeHop(
            recipe_id=recipe.id,
            name="Magnum",
            amount=12.0,
            alpha=12.0,
            time=60,
            use="Boil",
            display_amount="12 g",
        )
    )
    db_session.add(
        models.RecipeFermentable(
            recipe_id=recipe.id,
            name="Pilsner malt",
            amount=4.2,
            color=3.0,
            display_amount="4.2 kg",
        )
    )
    db_session.commit()

    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})

    db_session.expire_all()
    stored = db_session.query(models.Recipes).filter_by(id=recipe.id).one()
    assert stored.display_batch_size is None
    assert stored.display_boil_size is None
    assert (
        db_session.query(models.RecipeHop)
        .filter_by(recipe_id=recipe.id)
        .one()
        .display_amount
        is None
    )
    assert (
        db_session.query(models.RecipeFermentable)
        .filter_by(recipe_id=recipe.id)
        .one()
        .display_amount
        is None
    )


def test_apply_scales_the_water_volume_but_not_its_chemistry(client, db_session):
    """ppm is already per-litre. Doubling the water does not double the calcium."""
    recipe = _make_recipe(db_session)
    water = models.WaterProfiles(
        name="Recipe water",
        profile_type="source",
        calcium=50,
        magnesium=10,
        sodium=15,
        chloride=60,
        sulfate=80,
        bicarbonate=40,
        amount=18,
        is_default=False,
        is_custom=True,
        recipe_id=recipe.id,
    )
    db_session.add(water)
    db_session.commit()
    water_id = water.id

    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0})

    db_session.expire_all()
    stored = db_session.query(models.WaterProfiles).filter_by(id=water_id).one()
    assert stored.amount == round(18 * 50.0 / 15.0), "the volume scales"
    assert float(stored.calcium) == 50.0, "the concentration does not"
    assert float(stored.sulfate) == 80.0


# --------------------------------------------------------------------------
# Refusals: an apply that writes is a write worth guarding
# --------------------------------------------------------------------------


def test_apply_refuses_an_unknown_recipe(client):
    assert (
        client.post(
            "/recipes/999999/scale/apply", json={"target_batch_size": 50.0}
        ).status_code
        == 404
    )


@pytest.mark.parametrize("target", [0, -5])
def test_apply_refuses_a_target_that_is_not_a_volume(client, db_session, target):
    recipe = _make_recipe(db_session)
    response = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": target}
    )
    assert response.status_code == 422, response.text


def test_apply_refuses_a_recipe_with_no_batch_size(client, db_session):
    """There is no factor without a starting volume, and 0 is not an answer."""
    recipe = _make_recipe(db_session, batch_size=None)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0}
    )
    assert response.status_code == 400
    assert "batch_size" in response.text

    db_session.expire_all()
    assert (
        db_session.query(models.RecipeHop)
        .filter_by(recipe_id=recipe.id, name="Magnum")
        .one()
        .amount
        == 12.0
    ), "a refused scale must leave every amount untouched"
    assert (
        db_session.query(models.RecipeVersion).filter_by(recipe_id=recipe.id).count()
        == 0
    ), "a refused scale must not leave a snapshot behind"


def test_apply_refuses_a_batch_copy(client, db_session):
    """A brewed batch's frozen recipe copy is history, not a plan.

    ``is_batch`` recipes are the snapshot a batch was brewed from (#403 note 2
    and 7). Rewriting one would change what the app says you brewed, so the
    scaler refuses rather than offering an edit the app cannot honour.
    """
    recipe = _make_recipe(db_session, name="Brewed copy", is_batch=True)
    _add_ingredients(db_session, recipe.id)

    response = client.post(
        f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 50.0}
    )
    assert response.status_code == 409, response.text

    db_session.expire_all()
    assert (
        db_session.query(models.RecipeHop)
        .filter_by(recipe_id=recipe.id, name="Magnum")
        .one()
        .amount
        == 12.0
    )


def test_preview_still_works_on_a_batch_copy(client, db_session):
    """Refusing to *write* one is not a reason to refuse to *show* the numbers.

    Seeing what a brewed 15 L batch would look like at 50 L is exactly how a
    brewer decides to scale the recipe it came from.
    """
    recipe = _make_recipe(db_session, name="Brewed copy", is_batch=True)
    _add_ingredients(db_session, recipe.id)

    assert (
        client.post(
            f"/recipes/{recipe.id}/scale", json={"target_batch_size": 50.0}
        ).status_code
        == 200
    )
