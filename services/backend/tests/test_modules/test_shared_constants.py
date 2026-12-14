"""One copy of each brewing constant and conversion in the backend (#542).

The ABV factor 131.25 and the psi-to-bar factor 0.0689476 were each written
out as a literal in several modules, and the starter calculator worked out
Plato with its own rule. Each now has one definition, and the others use it.
The colour constants (EBC per SRM, the Lovibond line, Morey's fit; #427) are
held to the same rule, with ``modules/colour.py`` as their one home.
Tinseth's constants joined them with #454: the as-brewed bitterness carried
its own 0.000125.
These tests find a second literal in code (comments and docstrings may still
quote the number) and check the shared names are the same objects.
"""

import io
import tokenize
from pathlib import Path

import pytest

from modules import (
    as_brewed,
    brewing_calculations,
    calculator_service,
    colour,
    dashboard_summary,
    fermentation_plan,
    ispindel_calibration,
    recipe_service,
    unit_conversions,
)

_BACKEND = Path(__file__).resolve().parents[2]
_SOURCE_DIRS = ("modules", "api", "Database", "utils", "Services")


def _number_literals(value):
    """Every (file, line) where ``value`` is a number token in backend code."""
    hits = []
    for folder in _SOURCE_DIRS:
        root = _BACKEND / folder
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            for token in tokenize.generate_tokens(io.StringIO(source).readline):
                if token.type == tokenize.NUMBER and _as_float(token.string) == value:
                    hits.append((str(path.relative_to(_BACKEND)), token.start[0]))
    return hits


def _as_float(text):
    try:
        return float(text.replace("_", ""))
    except ValueError:  # hex, octal, complex: not one of ours
        return None


@pytest.mark.parametrize(
    "value, name, home",
    [
        (131.25, "ABV_FACTOR", "modules/brewing_calculations.py"),
        (0.0689476, "PSI_TO_BAR", "modules/brewing_calculations.py"),
        # Colour (#427): defined in ``modules/colour.py`` (which
        # brewing_calculations imports from, so it cannot live there) and
        # re-exported by brewing_calculations under the same names.
        (1.97, "EBC_PER_SRM", "modules/colour.py"),
        (1.3546, "LOVIBOND_SLOPE", "modules/colour.py"),
        (0.76, "LOVIBOND_OFFSET", "modules/colour.py"),
        (1.4922, "MOREY_COEFFICIENT", "modules/colour.py"),
        (0.6859, "MOREY_EXPONENT", "modules/colour.py"),
        # Tinseth and the hop-stand rate (#454): the recipe IBU, the IBU and
        # hop-schedule calculators and the as-brewed bitterness all read these.
        (1.65, "TINSETH_BIGNESS_SCALE", "modules/brewing_calculations.py"),
        (0.000125, "TINSETH_BIGNESS_BASE", "modules/brewing_calculations.py"),
        (0.04, "TINSETH_TIME_RATE", "modules/brewing_calculations.py"),
        (4.15, "TINSETH_TIME_DIVISOR", "modules/brewing_calculations.py"),
        (1.10, "PELLET_UTILISATION_FACTOR", "modules/brewing_calculations.py"),
        (2.39e11, "_HOP_STAND_RATE_SCALE", "modules/brewing_calculations.py"),
        (9773.0, "_HOP_STAND_RATE_KELVIN", "modules/brewing_calculations.py"),
    ],
)
def test_the_factor_is_written_once(value, name, home):
    hits = _number_literals(value)
    assert [path for path, _ in hits] == [home], hits
    assert getattr(brewing_calculations, name) == value


@pytest.mark.parametrize(
    "name",
    [
        "EBC_PER_SRM",
        "LOVIBOND_SLOPE",
        "LOVIBOND_OFFSET",
        "MOREY_COEFFICIENT",
        "MOREY_EXPONENT",
    ],
)
def test_the_colour_constants_are_the_colour_modules_own(name):
    assert getattr(brewing_calculations, name) is getattr(colour, name)


def test_the_fermentation_plan_converts_psi_with_the_shared_factor():
    assert fermentation_plan.PSI_TO_BAR is brewing_calculations.PSI_TO_BAR
    result = brewing_calculations.calculate_carbonation(4.0, 2.5)
    assert fermentation_plan.psi_to_bar(result["psi"]) == round(result["bar"], 2)


def test_as_brewed_reads_the_fg_back_with_the_shared_factor():
    assert as_brewed.ABV_FACTOR is brewing_calculations.ABV_FACTOR


def test_as_brewed_moves_the_ibu_with_the_shared_bigness_factor():
    """It kept its own 0.000125 until #454."""
    assert as_brewed.tinseth_bigness is brewing_calculations.tinseth_bigness


def test_one_ibu_function_behind_the_recipe_and_both_calculators():
    """Recipe metrics, the IBU calculator and the hop schedule (#454)."""
    assert recipe_service.recipe_ibu is brewing_calculations.recipe_ibu
    assert calculator_service.hop_addition_ibu is brewing_calculations.hop_addition_ibu
    assert calculator_service.calculate_ibu_tinseth is (
        brewing_calculations.calculate_ibu_tinseth
    )
    assert not hasattr(recipe_service, "BOIL_UTILIZATION_USES")
    assert not hasattr(as_brewed, "_TINSETH_BIGNESS_BASE")


def test_one_kelvin_offset():
    assert brewing_calculations.ZERO_CELSIUS_IN_KELVIN is (
        unit_conversions.ZERO_CELSIUS_IN_KELVIN
    )
    assert unit_conversions.celsius_from(373.15, "K") == pytest.approx(100.0)


def test_the_dashboard_uses_the_shared_abv_and_attenuation():
    assert dashboard_summary.abv_pct(1.050, 1.010) == round(
        brewing_calculations.calculate_abv(1.050, 1.010), 2
    )
    assert dashboard_summary.attenuation_pct(1.050, 1.010) == round(
        brewing_calculations.calculate_attenuation(1.050, 1.010), 1
    )


def test_one_sg_to_plato():
    assert ispindel_calibration.sg_to_plato is unit_conversions.sg_to_plato
    starter = brewing_calculations.calculate_yeast_starter(1.060, 20.0, 0)
    assert starter["gravity_plato"] == unit_conversions.sg_to_plato(1.060)
