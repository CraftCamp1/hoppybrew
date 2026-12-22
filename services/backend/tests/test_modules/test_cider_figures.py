"""A cider batch's figures on read: no hops, no grain, no mash (docs/beverage-types.md).

``modules/as_brewed`` and ``modules/brew_losses`` give a batch of a drink
that is not made from wort (``beverage_types.is_wort_based``) the figures it
can have and none of the ones it cannot -- and give a beer exactly what they
gave it before.
"""

from types import SimpleNamespace

import pytest

from modules import as_brewed, beverage_types, brew_losses, must
from modules.as_brewed import derive_juice_as_brewed
from modules.brewing_calculations import ABV_FACTOR

JUICE_KEYS = ["og", "fg", "abv", "attenuation"]
BEER_KEYS = JUICE_KEYS + ["ibu", "colour", "bu_gu"]


def figures(result):
    return {row["key"]: row for row in result["figures"]}


def _row(amount, type_="Grain", **fields):
    values = dict(
        amount=amount, potential=1.0368, yield_=80.0, type=type_, color=3.0,
        add_after_boil=None, name=type_, amount_is_weight=None, not_fermentable=None,
    )
    values.update(fields)
    return SimpleNamespace(**values)


def _batch(beverage_type="beer", rows=None, recipe=None, **fields):
    if rows is None:
        rows = [_row(5.0)]
    recipe_values = dict(
        og=1.050, fg=1.010, est_og=None, est_fg=None, ibu=40.0, batch_size=20.0,
        boil_time=60, efficiency=75.0, fermentables=rows,
    )
    recipe_values.update(recipe or {})
    values = dict(
        beverage_type=beverage_type,
        measured_og=None, measured_fg=None, measured_abv=None,
        water_in_volume_l=None, pre_boil_volume_l=None, post_boil_volume_l=None,
        fermenter_volume_l=None, packaged_volume_l=None, pre_boil_gravity=None,
        kettle_left_volume_l=None, fermenter_left_volume_l=None,
        spilled_volume_l=None, spilled_step=None,
        inventory_fermentables=rows, equipment_profile=None,
        recipe=SimpleNamespace(**recipe_values),
    )
    values.update(fields)
    return SimpleNamespace(**values)


JUICE = [_row(20.0, "Juice", potential=1.050, yield_=None, color=None, amount_is_weight=False)]
CIDER_RECIPE = dict(og=None, fg=None, est_og=1.050, est_fg=1.000, ibu=None, efficiency=75.0)


# --- which types are made from wort ------------------------------------------


def test_beer_is_made_from_wort_and_cider_is_not():
    assert beverage_types.is_wort_based("beer") is True
    assert beverage_types.is_wort_based("cider") is False
    assert beverage_types.definition("beer").wort is True
    assert beverage_types.definition("cider").wort is False


@pytest.mark.parametrize("value", [None, "", "sake", 7])
def test_no_type_or_an_unknown_one_is_read_as_the_default(value):
    """A figure is never dropped on a guess."""
    assert beverage_types.is_wort_based(value) is True


# --- as brewed: the pure function ---------------------------------------------


def test_a_cider_has_four_figures_and_no_basis():
    result = derive_juice_as_brewed(measured_og=None, recipe_og=1.050, recipe_fg=1.000)

    assert [row["key"] for row in result["figures"]] == JUICE_KEYS
    assert result["basis"] is None
    rows = figures(result)
    for key in JUICE_KEYS:
        assert rows[key]["value"] is None
        assert rows[key]["status"] == "not_recorded"
        assert set(rows[key]) == {"key", "label", "unit", "value", "planned", "status", "note"}
    assert rows["og"]["planned"] == 1.050
    assert rows["fg"]["planned"] == 1.000
    assert rows["abv"]["planned"] == round(0.050 * ABV_FACTOR, 1)
    assert rows["attenuation"]["planned"] == 100


def test_the_expected_fg_is_the_recipe_s_and_says_it_assumes_dry():
    rows = figures(derive_juice_as_brewed(measured_og=1.058, recipe_og=1.050, recipe_fg=1.000))

    assert rows["og"] == {**rows["og"], "value": 1.058, "status": "measured"}
    assert rows["fg"]["value"] == 1.000
    assert rows["fg"]["status"] == "expected"
    assert rows["fg"]["note"] == "Assuming it ferments dry."
    assert rows["abv"]["value"] == round(0.058 * ABV_FACTOR, 1)
    assert rows["abv"]["status"] == "expected"
    assert rows["attenuation"]["value"] == 100
    assert rows["attenuation"]["status"] == "expected"


def test_a_sweetened_recipe_s_fg_does_not_grow_with_the_og():
    """Lactose leaves the same points whatever the juice started at; a beer's
    attenuation applied to the higher OG would say 1.006."""
    rows = figures(derive_juice_as_brewed(measured_og=1.060, recipe_og=1.050, recipe_fg=1.005))

    assert rows["fg"]["value"] == 1.005
    assert rows["fg"]["status"] == "expected"
    assert rows["fg"]["note"] == "The recipe's FG: what its unfermentable sugar leaves."
    assert rows["attenuation"]["planned"] == 90
    assert rows["attenuation"]["value"] == 92


def test_a_measured_fg_under_one_is_a_measurement():
    rows = figures(derive_juice_as_brewed(
        measured_og=1.052, measured_fg=0.998, recipe_og=1.050, recipe_fg=1.000))

    assert rows["fg"] == {**rows["fg"], "value": 0.998, "status": "measured", "note": None}
    assert rows["abv"]["value"] == round(0.054 * ABV_FACTOR, 1)
    assert rows["abv"]["status"] == "measured"
    # More than all of it, as an apparent attenuation is under 1.000.
    assert rows["attenuation"]["value"] == 104
    assert rows["attenuation"]["status"] == "measured"


def test_the_abv_stored_at_packaging_wins_and_implies_an_fg():
    rows = figures(derive_juice_as_brewed(
        measured_og=1.050, measured_abv=6.3, recipe_og=1.050, recipe_fg=1.000))

    assert rows["abv"] == {**rows["abv"], "value": 6.3, "status": "measured"}
    assert rows["fg"]["value"] == round(1.050 - 6.3 / ABV_FACTOR, 3)
    assert rows["fg"]["status"] == "measured"
    assert rows["fg"]["note"] == "From the measured OG and ABV."


def test_no_plan_is_no_expectation():
    rows = figures(derive_juice_as_brewed(measured_og=1.050))

    assert rows["og"]["value"] == 1.050
    for key in ("fg", "abv", "attenuation"):
        assert rows[key]["value"] is None
        assert rows[key]["status"] == "not_recorded"
        assert rows[key]["planned"] is None


@pytest.mark.parametrize("fg", [0.5, 0.97, 1.3, "x", 0, -1])
def test_a_final_gravity_that_is_none_is_not_read_as_one(fg):
    rows = figures(derive_juice_as_brewed(measured_og=1.050, measured_fg=fg))
    assert rows["fg"]["value"] is None


# --- as brewed: for a batch --------------------------------------------------


def test_a_cider_batch_plans_from_the_must_estimate():
    batch = _batch("cider", JUICE, CIDER_RECIPE, measured_og=1.049)

    result = as_brewed.derive_for_batch(batch)

    assert [row["key"] for row in result["figures"]] == JUICE_KEYS
    assert result["basis"] is None
    rows = figures(result)
    assert rows["og"]["planned"] == 1.050
    assert rows["fg"]["planned"] == 1.000
    assert rows["fg"]["value"] == 1.000


def test_a_cider_recipe_s_own_og_and_fg_win_over_the_estimate():
    recipe = {**CIDER_RECIPE, "og": 1.055, "fg": 1.004}

    rows = figures(as_brewed.derive_for_batch(_batch("cider", JUICE, recipe)))

    assert rows["og"]["planned"] == 1.055
    assert rows["fg"]["planned"] == 1.004


def test_a_volume_gives_a_cider_no_basis_and_no_bitterness():
    batch = _batch(
        "cider", JUICE, {**CIDER_RECIPE, "ibu": 12.0},
        measured_og=1.050, post_boil_volume_l=21.0, fermenter_volume_l=19.0,
        equipment_profile=SimpleNamespace(trub_chiller_loss=1.0),
    )

    result = as_brewed.derive_for_batch(batch)

    assert result["basis"] is None
    assert [row["key"] for row in result["figures"]] == JUICE_KEYS


def test_a_beer_batch_is_given_what_derive_as_brewed_gives():
    batch = _batch(
        "beer", measured_og=1.060, fermenter_volume_l=19.0,
    )

    result = as_brewed.derive_for_batch(batch)

    assert result == as_brewed.derive_as_brewed(
        measured_og=1.060, recipe_og=1.050, recipe_fg=1.010, recipe_ibu=40.0,
        batch_size_l=20.0, fermenter_l=19.0, grain_bill=[(5.0, 3.0)],
    )
    assert [row["key"] for row in result["figures"]] == BEER_KEYS
    assert result["basis"] == "fermenter"
    assert figures(result)["fg"]["note"] == "At the recipe's attenuation."
    # And a batch that does not say what it is, is a beer.
    untyped = _batch(None, measured_og=1.060, fermenter_volume_l=19.0)
    del untyped.beverage_type
    assert as_brewed.derive_for_batch(untyped) == result


# --- brew losses -------------------------------------------------------------

VOLUMES = dict(
    measured_og=1.050, post_boil_volume_l=21.0, fermenter_volume_l=20.0,
    packaged_volume_l=18.5,
)


def test_a_cider_batch_has_no_efficiency():
    batch = _batch("cider", JUICE, CIDER_RECIPE, **VOLUMES)

    losses = brew_losses.derive_for_batch(batch)

    assert losses["mash_efficiency"] is None
    assert losses["brewhouse_efficiency"] is None
    assert losses["planned_efficiency_pct"] is None
    assert set(losses) == {
        "steps", "boil_minutes", "planned_efficiency_pct", "where_it_went",
        "mash_efficiency", "brewhouse_efficiency",
    }


def test_a_cider_batch_keeps_its_volumes_and_its_packaging_loss():
    batch = _batch("cider", JUICE, CIDER_RECIPE, **VOLUMES)
    beer = _batch("beer", **VOLUMES)

    losses = brew_losses.derive_for_batch(batch)

    as_beer = brew_losses.derive_for_batch(beer)
    assert losses["steps"] == as_beer["steps"]
    assert losses["where_it_went"] == as_beer["where_it_went"]
    ferment = next(step for step in losses["steps"] if step["key"] == "ferment")
    assert ferment["status"] == "recorded"
    assert ferment["loss_l"] == 1.5


def test_juice_is_not_counted_as_grain_in_the_mash_loss_per_kg():
    """20 L of juice is not 20 kg of grain."""
    volumes = dict(water_in_volume_l=25.0, pre_boil_volume_l=22.0)
    batch = _batch("cider", JUICE, CIDER_RECIPE, **volumes)

    mash = next(
        step for step in brew_losses.derive_for_batch(batch)["steps"] if step["key"] == "mash"
    )

    assert mash["loss_l"] == 3.0
    assert mash["rate_l_per_kg"] is None


def test_a_beer_batch_s_losses_are_what_they_were():
    batch = _batch("beer", **VOLUMES)

    losses = brew_losses.derive_for_batch(batch)

    assert losses == brew_losses.derive_brew_losses(
        post_boil_l=21.0, fermenter_l=20.0, packaged_l=18.5, boil_minutes=60,
        measured_og=1.050, grain_bill=brew_losses.batch_grain_bill(batch),
        planned_efficiency_pct=75.0,
    )
    assert losses["planned_efficiency_pct"] == 75.0
    assert losses["mash_efficiency"]["status"] == "recorded"
    assert losses["brewhouse_efficiency"]["status"] == "recorded"
    assert losses["brewhouse_efficiency"]["pct"] == pytest.approx(
        50 * 20.0 / (5.0 * 36.8 * brew_losses.PPG_TO_PKL) * 100, abs=0.1
    )


def test_an_equipment_average_skips_a_batch_with_no_efficiency():
    cider = brew_losses.derive_for_batch(_batch("cider", JUICE, CIDER_RECIPE, **VOLUMES))
    beer = brew_losses.derive_for_batch(_batch("beer", **VOLUMES))

    averages = brew_losses.equipment_averages([cider, beer])

    assert averages["brewhouse_efficiency_pct"] == {
        "mean": beer["brewhouse_efficiency"]["pct"], "brews": 1,
    }
    assert averages["mash_efficiency_pct"]["brews"] == 1
    # The volumes of both count: a litre lost is a litre lost.
    assert averages["fermenter_loss_l"]["brews"] == 2


# --- the planned OG's basis --------------------------------------------------


def test_a_cider_s_planned_og_has_no_efficiency_behind_it():
    batch = _batch("cider", JUICE, CIDER_RECIPE)

    assert brew_losses.planned_og_basis_for_batch(batch) == {
        "og": 1.050, "efficiency_pct": None, "kettle_sugar_share": None,
    }


def test_a_cider_recipe_s_own_og_is_the_planned_one():
    batch = _batch("cider", JUICE, {**CIDER_RECIPE, "og": 1.055})
    assert brew_losses.planned_og_basis_for_batch(batch)["og"] == 1.055


def test_a_cider_with_no_og_at_all_has_none():
    batch = _batch("cider", JUICE, {**CIDER_RECIPE, "est_og": None})
    assert brew_losses.planned_og_basis_for_batch(batch) == {
        "og": None, "efficiency_pct": None, "kettle_sugar_share": None,
    }


def test_a_beer_s_planned_og_basis_is_what_it_was():
    batch = _batch("beer")

    assert brew_losses.planned_og_basis_for_batch(batch) == {
        "og": 1.050, "efficiency_pct": 75.0, "kettle_sugar_share": 0.0,
    }
    assert brew_losses.planned_og_basis_for_batch(batch) == brew_losses.planned_og_basis(
        1.050, 75.0, brew_losses.batch_grain_bill(batch)
    )


# --- as brewed: a cider that was back-sweetened --------------------------------

SWEETENED_KEYS = ["og", "fg", "abv_fermented", "abv", "attenuation"]


def _sweetening(**fields):
    values = dict(
        gravity_before=1.000, gravity_after=1.012, volume_before_l=19.0,
        volume_added_l=1.0,
    )
    values.update(fields)
    return must.BackSweetening(**values)


def test_a_back_sweetened_cider_has_the_fermented_abv_before_the_final_one():
    result = derive_juice_as_brewed(
        measured_og=1.050, measured_fg=1.012, measured_abv=0.038 * ABV_FACTOR,
        recipe_og=1.050, recipe_fg=1.000, back_sweetening=_sweetening(),
    )

    assert [row["key"] for row in result["figures"]] == SWEETENED_KEYS
    assert result["basis"] is None
    rows = figures(result)
    assert rows["abv_fermented"] == {
        "key": "abv_fermented", "label": "Fermented ABV", "unit": "%", "value": 6.6,
        "planned": 6.6, "status": "measured", "note": None,
    }
    # Not the 5.0 % that "OG minus the sweetened FG" stored.
    assert rows["abv"] == {
        "key": "abv", "label": "Final ABV", "unit": "%", "value": 6.2,
        "planned": 6.6, "status": "measured",
        "note": "The fermented ABV, thinned by what the back-sweetening added.",
    }
    assert rows["fg"] == {**rows["fg"], "value": 1.012, "status": "measured", "note": None}
    # To the gravity before the sweetener, not the 76 % the sweetened FG gives.
    assert rows["attenuation"] == {
        **rows["attenuation"], "value": 100, "status": "measured",
        "note": "To the gravity before back-sweetening.",
    }


def test_a_weighed_sweetener_leaves_the_final_abv_at_the_fermented_one():
    rows = figures(derive_juice_as_brewed(
        measured_og=1.050, measured_fg=1.006, recipe_og=1.050, recipe_fg=1.000,
        back_sweetening=_sweetening(volume_added_l=0.0),
    ))

    assert rows["abv_fermented"]["value"] == rows["abv"]["value"] == 6.6
    assert rows["abv"]["label"] == "Final ABV"
    assert rows["abv"]["note"] is None


def test_a_back_sweetening_without_a_gravity_before_keeps_the_stored_abv():
    rows = figures(derive_juice_as_brewed(
        measured_og=1.050, measured_fg=1.012, measured_abv=6.1,
        recipe_og=1.050, recipe_fg=1.000,
        back_sweetening=_sweetening(gravity_before=None),
    ))

    assert rows["abv_fermented"]["value"] is None
    assert rows["abv_fermented"]["status"] == "not_recorded"
    assert rows["abv_fermented"]["note"] == "No gravity was recorded before the back-sweetening."
    assert rows["abv"] == {**rows["abv"], "label": "Final ABV", "value": 6.1, "status": "measured"}
    # Not counted to the sweetened FG.
    assert rows["attenuation"]["value"] is None
    assert rows["attenuation"]["status"] == "not_recorded"


def test_a_back_sweetened_cider_s_fg_is_never_the_recipe_s_dry_one():
    unpackaged = figures(derive_juice_as_brewed(
        measured_og=1.050, recipe_og=1.050, recipe_fg=1.000,
        back_sweetening=_sweetening(),
    ))
    unknown = figures(derive_juice_as_brewed(
        measured_og=1.050, measured_abv=6.2, recipe_og=1.050, recipe_fg=1.000,
        back_sweetening=_sweetening(gravity_after=None),
    ))

    assert unpackaged["fg"]["value"] == 1.012
    assert unpackaged["fg"]["status"] == "measured"
    assert unpackaged["fg"]["note"] == "The gravity after back-sweetening."
    assert unpackaged["abv"]["value"] == 6.2
    # Nor implied from an ABV that is no longer "OG minus FG".
    assert unknown["fg"]["value"] is None
    assert unknown["fg"]["status"] == "not_recorded"


def _step(step_key, **fields):
    values = dict(
        id=1, step_key=step_key, done_at=None, wait_hours=None,
        volume_before_l=None, gravity_before=None, gravity_after=None,
    )
    values.update(fields)
    return SimpleNamespace(**values)


def test_a_cider_batch_with_a_back_sweeten_record_gets_the_five_rows():
    sweetener = _row(
        1.0, "Juice", potential=1.050, yield_=None, color=None,
        amount_is_weight=False, stage=must.BACK_SWEETEN_STAGE,
    )
    batch = _batch(
        "cider", JUICE + [sweetener], CIDER_RECIPE,
        measured_og=1.050, measured_fg=1.012, measured_abv=4.99, batch_size=20.0,
        steps=[_step("back_sweeten", gravity_before=1.000, volume_before_l=19.0)],
    )

    result = as_brewed.derive_for_batch(batch)

    assert [row["key"] for row in result["figures"]] == SWEETENED_KEYS
    assert figures(result)["abv"]["value"] == 6.2
    assert figures(result)["abv_fermented"]["value"] == 6.6


def test_a_cider_batch_that_was_only_stabilised_keeps_its_four_rows():
    plain = _batch("cider", JUICE, CIDER_RECIPE, measured_og=1.050, measured_fg=0.998)
    stabilised = _batch(
        "cider", JUICE, CIDER_RECIPE, measured_og=1.050, measured_fg=0.998,
        steps=[_step("stabilise"), _step("pitch")],
    )

    assert as_brewed.derive_for_batch(stabilised) == as_brewed.derive_for_batch(plain)
    assert [row["key"] for row in as_brewed.derive_for_batch(plain)["figures"]] == JUICE_KEYS
    assert figures(as_brewed.derive_for_batch(plain))["abv"]["label"] == "ABV"


def test_a_beer_batch_is_not_asked_about_back_sweetening():
    """Whatever steps it has: its seven rows are worked out as before."""
    beer = _batch(measured_og=1.052, fermenter_volume_l=20.0)
    with_steps = _batch(
        measured_og=1.052, fermenter_volume_l=20.0,
        steps=[_step("back_sweeten", gravity_before=1.010)],
    )

    assert as_brewed.derive_for_batch(with_steps) == as_brewed.derive_for_batch(beer)
    assert [row["key"] for row in as_brewed.derive_for_batch(beer)["figures"]] == BEER_KEYS
