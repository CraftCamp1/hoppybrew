"""The must estimate behind a cider recipe's OG, FG and ABV (``modules.must``).

Worked through by hand in each test, so a changed constant or assumption
fails with the arithmetic beside it.
"""

from types import SimpleNamespace

import pytest

from modules.brew_losses import PPG_TO_PKL, SUCROSE_PPG
from modules.brewing_calculations import ABV_FACTOR
from modules.must import (
    DRY_FG,
    SUGAR_LITRES_PER_KG,
    MustRow,
    blend_gravity,
    estimate_must,
    must_abv,
    must_rows,
)
from modules.recipe_estimates import estimate_recipe

SUGAR_PKL = SUCROSE_PPG * PPG_TO_PKL  # 383.9 points x L per kg of sucrose


def juice(litres, gravity, **extra):
    return MustRow(amount=litres, is_volume=True, potential=gravity, **extra)


def sugar(kg, yield_pct=100.0, **extra):
    return MustRow(amount=kg, yield_pct=yield_pct, **extra)


# --- the blend ---------------------------------------------------------------


def test_one_juice_is_its_own_gravity():
    assert blend_gravity([(20, 1.050)]) == pytest.approx(1.050)


def test_two_juices_blend_by_volume():
    # (15 x 50 + 5 x 60) / 20 = 52.5 points
    assert blend_gravity([(15, 1.050), (5, 1.060)]) == pytest.approx(1.0525)


def test_water_dilutes():
    # 18 L at 1.050 and 2 L of water: 18 x 50 / 20 = 45 points
    assert blend_gravity([(18, 1.050), (2, 1.000)]) == pytest.approx(1.045)


def test_nothing_to_blend_has_no_gravity():
    assert blend_gravity([]) is None
    assert blend_gravity([(0, 1.050)]) is None


def test_the_estimate_of_liquids_alone_is_the_blend():
    must = estimate_must([juice(15, 1.050), juice(5, 1.060)])
    assert must.og == pytest.approx(1.0525)
    assert must.volume_l == pytest.approx(20)
    assert must.fg == DRY_FG


# --- sugar -------------------------------------------------------------------


def test_sugar_adds_its_points_and_its_volume():
    # 20 L at 1.050 is 1000 points x L. 1 kg of sugar adds 383.9 and 0.62 L:
    # 1383.9 / 20.62 = 67.1 points.
    must = estimate_must([juice(20, 1.050), sugar(1)])
    assert must.volume_l == pytest.approx(20 + SUGAR_LITRES_PER_KG)
    assert must.og == pytest.approx(1 + (1000 + SUGAR_PKL) / 20.62 / 1000)
    assert must.og == pytest.approx(1.0671, abs=0.0001)


def test_a_syrup_brings_its_water_too():
    # 1 kg of 70 Brix concentrate: 0.7 kg of sugar (0.434 L) and 0.3 L of water.
    row = sugar(1, yield_pct=70)
    assert row.points() == pytest.approx(0.7 * SUGAR_PKL)
    assert row.litres() == pytest.approx(0.7 * SUGAR_LITRES_PER_KG + 0.3)


def test_a_weighed_row_reads_potential_before_yield():
    # Honey at 1.035 (35 ppg): 35 x 8.3454 = 292.1 points x L per kg.
    row = MustRow(amount=3, potential=1.035, yield_pct=99)
    assert row.points() == pytest.approx(3 * 35 * PPG_TO_PKL)


def test_sugar_alone_is_not_a_must():
    assert estimate_must([sugar(1)]) == estimate_must([])
    assert estimate_must([sugar(1)]).og is None


# --- what the yeast leaves ---------------------------------------------------


def test_fermentables_ferment_out_whatever_the_must():
    assert estimate_must([juice(20, 1.050), sugar(2)]).fg == DRY_FG


def test_a_non_fermentable_sweetener_stays_in_the_fg():
    # 0.5 kg of lactose at 76 %: 0.5 x 0.76 x 383.9 = 145.9 points x L, in
    # 20 + 0.5 x (0.76 x 0.62 + 0.24) = 20.356 L: 7.2 points left behind.
    lactose = sugar(0.5, yield_pct=76, fermentable=False)
    must = estimate_must([juice(20, 1.050), lactose])
    kept = 0.5 * 0.76 * SUGAR_PKL
    volume = 20 + 0.5 * (0.76 * SUGAR_LITRES_PER_KG + 0.24)
    assert must.fg == pytest.approx(1 + kept / volume / 1000)
    assert must.fg == pytest.approx(1.0072, abs=0.0001)
    assert must.og == pytest.approx(1 + (1000 + kept) / volume / 1000)
    # The ABV is the juice's own, less the little the lactose dilutes it.
    assert must_abv(must.og, must.fg) == pytest.approx(1000 / volume / 1000 * ABV_FACTOR)


def test_the_fg_is_never_below_dry():
    assert estimate_must([juice(20, 0.998)]).fg == DRY_FG


# --- unknowns ----------------------------------------------------------------


@pytest.mark.parametrize(
    "row",
    [
        MustRow(amount=None, is_volume=True, potential=1.050),
        MustRow(amount=5, is_volume=True, potential=None),
        MustRow(amount=1),  # weighed, no potential and no yield
        MustRow(amount=-1, is_volume=True, potential=1.050),
    ],
)
def test_an_unknown_fermentable_row_means_no_estimate(row):
    must = estimate_must([juice(20, 1.050), row])
    assert (must.og, must.fg, must.volume_l) == (None, None, None)


def test_an_unknown_sweetener_is_left_out_rather_than_guessed():
    stevia = MustRow(amount=0.005, fermentable=False)
    must = estimate_must([juice(20, 1.050), stevia])
    assert must.og == pytest.approx(1.050)
    assert must.fg == DRY_FG


def test_no_abv_without_both_gravities_or_with_them_reversed():
    assert must_abv(None, 1.0) is None
    assert must_abv(1.05, None) is None
    assert must_abv(1.0, 1.0) is None
    assert must_abv(1.0, 1.01) is None


# --- from recipe rows --------------------------------------------------------


def row(**fields):
    base = dict(
        amount=None, amount_is_weight=None, potential=None, yield_=None, not_fermentable=None
    )
    return SimpleNamespace(**{**base, **fields})


def test_litres_only_when_the_row_says_so():
    rows = must_rows(
        [
            row(amount=20, amount_is_weight=False, potential=1.05),
            row(amount=1, amount_is_weight=True, yield_=100),
            row(amount=1, yield_=100),
            row(amount=0.5, yield_=76, not_fermentable=True),
        ]
    )
    assert [r.is_volume for r in rows] == [True, False, False, False]
    assert [r.fermentable for r in rows] == [True, True, True, False]


def cider(fermentables, **fields):
    base = dict(
        beverage_type="cider", fermentables=fermentables, yeasts=[], batch_size=20,
        efficiency=None, og=None, fg=None, equipment=None,
    )
    return SimpleNamespace(**{**base, **fields})


def test_a_cider_recipe_is_estimated_from_its_must():
    estimates = estimate_recipe(
        cider([row(amount=20, amount_is_weight=False, potential=1.050)])
    )
    assert estimates.og == 1.05
    assert estimates.fg == 1.0
    assert estimates.abv == round(0.05 * ABV_FACTOR, 2)  # 6.56
    # Neither enters a cider's figures.
    assert estimates.efficiency_pct is None
    assert estimates.attenuation_pct is None


def test_a_cider_ignores_the_yeast_attenuation_and_the_batch_size():
    yeast = SimpleNamespace(attenuation=70)
    one = estimate_recipe(cider([row(amount=20, amount_is_weight=False, potential=1.050)]))
    other = estimate_recipe(
        cider(
            [row(amount=20, amount_is_weight=False, potential=1.050)],
            yeasts=[yeast], batch_size=5, efficiency=60,
        )
    )
    assert (other.og, other.fg, other.abv) == (one.og, one.fg, one.abv)


def test_the_recipes_own_gravities_take_precedence_for_the_abv():
    estimates = estimate_recipe(
        cider([row(amount=20, amount_is_weight=False, potential=1.050)], og=1.060, fg=1.010)
    )
    assert (estimates.og, estimates.fg) == (1.05, 1.0)  # the estimates themselves
    assert estimates.abv == round(0.05 * ABV_FACTOR, 2)  # 1.060 -> 1.010


def test_a_cider_without_juice_has_no_estimate():
    assert not estimate_recipe(cider([])).any
    assert not estimate_recipe(cider([row(amount=1, yield_=100)])).any


def test_the_same_rows_in_a_beer_go_through_the_grain_bill():
    """Beer is untouched: the type decides which estimate runs."""
    rows = [row(amount=5, potential=1.037, type="Grain", add_after_boil=False)]
    beer = SimpleNamespace(
        beverage_type="beer", fermentables=rows, yeasts=[], batch_size=20,
        efficiency=75, og=None, fg=None, equipment=None,
    )
    untyped = SimpleNamespace(
        fermentables=rows, yeasts=[], batch_size=20,
        efficiency=75, og=None, fg=None, equipment=None,
    )
    assert estimate_recipe(beer).og == pytest.approx(1.0579, abs=0.0001)
    assert estimate_recipe(untyped) == estimate_recipe(beer)
    assert estimate_recipe(beer).efficiency_pct == 75
