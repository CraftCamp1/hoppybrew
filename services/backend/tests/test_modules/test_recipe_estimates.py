"""The estimated OG, FG and ABV of a recipe (``modules.recipe_estimates``).

The OG is ``brew_losses.estimated_og``, the brewhouse-efficiency maths the
batch page measures with, solved for the OG; these tests pin it to figures
worked out by hand.
"""

from types import SimpleNamespace as Row

import pytest

from modules.brew_losses import (
    PPG_TO_PKL,
    Fermentable,
    efficiencies,
    estimated_og,
    extract_points,
)
from modules.recipe_estimates import (
    TYPICAL_ATTENUATION_PCT,
    TYPICAL_EFFICIENCY_PCT,
    estimate_recipe,
    estimated_fg,
    ibu_gravity,
    recipe_efficiency,
    yeast_attenuation,
)

PALE_5KG = Fermentable(amount_kg=5.0, potential=1.037, kind="Grain")


def test_the_worked_example_5_kg_pale_malt_37_ppg_20_l_75_percent():
    # By hand, in US units: 5 kg = 11.0231 lb, 20 L = 5.28344 gal.
    # 11.0231 lb x 37 ppg x 0.75 / 5.28344 gal = 57.90 points.
    by_hand = 11.0231 * 37 * 0.75 / 5.28344
    assert by_hand == pytest.approx(57.90, abs=0.01)

    og = estimated_og([PALE_5KG], 20.0, 75.0)
    assert (og - 1) * 1000 == pytest.approx(by_hand, abs=0.05)
    assert round(og, 3) == 1.058


def test_the_estimate_is_the_measured_brewhouse_efficiency_run_backwards():
    """One formula: the OG estimated at E gives back E when measured."""
    bill = [PALE_5KG, Fermentable(amount_kg=0.5, potential=1.046, kind="Sugar")]
    og = estimated_og(bill, 23.0, 68.0)
    measured = efficiencies(og, None, 23.0, bill)["brewhouse_efficiency"]
    assert measured["pct"] == pytest.approx(68.0, abs=0.05)


def test_sugar_and_extract_count_at_100_percent_and_grain_at_the_efficiency():
    sugar = Fermentable(amount_kg=1.0, potential=1.046, kind="Sugar")
    sugar_points = 46 * PPG_TO_PKL / 20.0
    assert (estimated_og([sugar], 20.0, 50.0) - 1) * 1000 == pytest.approx(sugar_points)
    assert (estimated_og([sugar], 20.0, 90.0) - 1) * 1000 == pytest.approx(sugar_points)

    grain_at_50 = (estimated_og([PALE_5KG], 20.0, 50.0) - 1) * 1000
    grain_at_100 = (estimated_og([PALE_5KG], 20.0, 100.0) - 1) * 1000
    assert grain_at_100 == pytest.approx(2 * grain_at_50)


def test_an_all_extract_bill_has_an_og_although_it_has_no_efficiency_to_measure():
    dme = Fermentable(amount_kg=3.0, potential=1.044, kind="Dry Extract")
    assert extract_points([dme])[2] is False  # nothing mashed: no efficiency
    assert estimated_og([dme], 20.0, 75.0) == pytest.approx(1 + 3 * 44 * PPG_TO_PKL / 20 / 1000)


def test_yield_is_used_when_there_is_no_potential():
    by_yield = Fermentable(amount_kg=5.0, yield_pct=80.0, kind="Grain")
    assert estimated_og([by_yield], 20.0, 75.0) == pytest.approx(
        1 + 5 * 46 * 0.8 * PPG_TO_PKL * 0.75 / 20 / 1000
    )


@pytest.mark.parametrize(
    "bill, size, efficiency",
    [
        ([Fermentable(amount_kg=5.0, kind="Grain")], 20.0, 75.0),  # no strength
        ([Fermentable(amount_kg=None, potential=1.037)], 20.0, 75.0),  # no amount
        ([], 20.0, 75.0),
        ([PALE_5KG], None, 75.0),
        ([PALE_5KG], 0.0, 75.0),
        ([PALE_5KG], 20.0, None),
        ([PALE_5KG], 20.0, 0.0),
        ([PALE_5KG], 20.0, 120.0),
    ],
)
def test_no_estimate_rather_than_a_guess(bill, size, efficiency):
    assert estimated_og(bill, size, efficiency) is None


def test_fermentables_added_after_the_boil_are_left_out_as_in_the_planner():
    late = Fermentable(amount_kg=1.0, potential=1.035, kind="Grain", after_boil=True)
    assert estimated_og([PALE_5KG, late], 20.0, 75.0) == estimated_og([PALE_5KG], 20.0, 75.0)


def test_fg_from_attenuation_and_the_typical_fallback():
    assert estimated_fg(1.060, 80.0) == pytest.approx(1.012)
    assert estimated_fg(1.060, None) == pytest.approx(1.015)
    assert TYPICAL_ATTENUATION_PCT == 75.0
    assert estimated_fg(None, 80.0) is None


def test_attenuation_is_the_average_of_the_yeasts_that_state_one():
    yeasts = [Row(attenuation=78.0), Row(attenuation=None), Row(attenuation=82.0)]
    assert yeast_attenuation(yeasts) == pytest.approx(80.0)
    assert yeast_attenuation([Row(attenuation=0.81)]) == pytest.approx(81.0)
    assert yeast_attenuation([Row(attenuation=None)]) is None
    assert yeast_attenuation([]) is None


def _recipe(**fields):
    values = dict(
        fermentables=[Row(amount=5.0, potential=1.037, yield_=None, type="Grain", add_after_boil=False)],
        yeasts=[],
        batch_size=20.0,
        efficiency=75.0,
        og=None,
        fg=None,
        est_og=None,
        equipment=None,
    )
    values.update(fields)
    return Row(**values)


def test_estimate_recipe_worked_example_with_no_yeast():
    est = estimate_recipe(_recipe())
    assert est.og == pytest.approx(1.0579, abs=1e-4)
    # FG at the typical 75 %: 57.9 x 0.25 = 14.5 points.
    assert est.fg == pytest.approx(1.0145, abs=1e-4)
    # (1.0579 - 1.0145) x 131.25 = 5.70 %
    assert est.abv == pytest.approx(5.70, abs=0.02)


def test_estimate_recipe_uses_the_yeast_and_the_stated_og_and_fg():
    us05 = [Row(attenuation=80.0)]
    est = estimate_recipe(_recipe(yeasts=us05))
    assert est.fg == pytest.approx(1 + 0.0579 * 0.2, abs=1e-4)

    # A stated OG drives the FG and ABV; est_og is still the bill's.
    stated = estimate_recipe(_recipe(yeasts=us05, og=1.050))
    assert stated.og == pytest.approx(1.0579, abs=1e-4)
    assert stated.fg == pytest.approx(1.010)
    # A stated FG too: the ABV is the two stated gravities'.
    both = estimate_recipe(_recipe(yeasts=us05, og=1.050, fg=1.012))
    assert both.abv == pytest.approx((1.050 - 1.012) * 131.25, abs=0.01)


def test_efficiency_is_the_recipes_else_the_equipments_else_typical():
    pot = Row(brewhouse_efficiency=65.0)
    assert recipe_efficiency(_recipe(efficiency=72.0, equipment=pot)) == 72.0
    assert recipe_efficiency(_recipe(efficiency=None, equipment=pot)) == 65.0
    assert recipe_efficiency(_recipe(efficiency=None)) is None
    assert estimate_recipe(_recipe(efficiency=None)).efficiency_pct == TYPICAL_EFFICIENCY_PCT
    at_65 = estimate_recipe(_recipe(efficiency=None, equipment=pot)).og
    assert (at_65 - 1) * 1000 == pytest.approx(57.9 * 65 / 75, abs=0.1)


def test_the_ibu_gravity_is_the_stated_og_else_the_estimate():
    assert ibu_gravity(Row(og=1.050, est_og=1.060)) == 1.050
    assert ibu_gravity(Row(og=None, est_og=1.060)) == 1.060
    assert ibu_gravity(Row(og=None, est_og=None)) is None
