"""Colour conversion has one implementation, held to published numbers (#427).

Before this there were five places converting between EBC, SRM and Lovibond
with four different constants (1.97, 0.508, ``(EBC + 0.76) / 1.97`` and nothing
at all), and recipe metrics fed the stored malt colour into Morey's equation --
which takes degrees Lovibond -- without converting it.

The reference values are in ``tests/fixtures/colour_reference.json``, which
the frontend's ``lib/colour.ts`` is tested against too, so the browser and the
server cannot disagree about a colour again.
"""

import ast
import json
import math
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import colour
from modules.recipe_service import calculate_recipe_metrics

_BACKEND = Path(__file__).resolve().parents[2]
REFERENCE = json.loads(
    (_BACKEND / "tests" / "fixtures" / "colour_reference.json").read_text()
)


def _pairs(table):
    return [tuple(pair) for pair in REFERENCE[table]["values"]]


# --------------------------------------------------------------------------- #
# The scales, against the reference file
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("srm, ebc", _pairs("srm_to_ebc"))
def test_srm_to_ebc_and_back(srm, ebc):
    tolerance = REFERENCE["srm_to_ebc"]["tolerance"]
    assert colour.srm_to_ebc(srm) == pytest.approx(ebc, abs=tolerance)
    assert colour.ebc_to_srm(ebc) == pytest.approx(srm, abs=tolerance)


@pytest.mark.parametrize("lovibond, srm", _pairs("lovibond_to_srm"))
def test_lovibond_to_srm(lovibond, srm):
    tolerance = REFERENCE["lovibond_to_srm"]["tolerance"]
    assert colour.lovibond_to_srm(lovibond) == pytest.approx(srm, abs=tolerance)
    assert colour.srm_to_lovibond(srm) == pytest.approx(lovibond, abs=tolerance)


@pytest.mark.parametrize("srm, lovibond", _pairs("srm_to_lovibond"))
def test_srm_to_lovibond_matches_an_independent_implementation(srm, lovibond):
    """Malt colours as another brewing program exports them: SRM beside degL."""
    tolerance = REFERENCE["srm_to_lovibond"]["tolerance"]
    assert colour.srm_to_lovibond(srm) == pytest.approx(lovibond, abs=tolerance)


@pytest.mark.parametrize("ebc, lovibond", _pairs("ebc_to_lovibond"))
def test_ebc_to_lovibond_goes_through_srm(ebc, lovibond):
    tolerance = REFERENCE["ebc_to_lovibond"]["tolerance"]
    assert colour.ebc_to_lovibond(ebc) == pytest.approx(lovibond, abs=tolerance)
    assert colour.lovibond_to_ebc(lovibond) == pytest.approx(ebc, rel=1e-3)


def test_the_two_conversions_this_replaces_were_both_wrong_for_10_ebc():
    """The numbers in #427, so the reason for the module stays readable."""
    right = colour.ebc_to_lovibond(10)
    assert right == pytest.approx(4.31, abs=0.005)
    # brewing_calculations.calculate_ebc_from_fermentables, now deleted.
    assert (10 + 0.76) / 1.97 == pytest.approx(5.46, abs=0.005)
    assert (10 + 0.76) / 1.97 > right * 1.25
    # recipe_service, which did not convert at all.
    assert 10 > right * 2.3


@pytest.mark.parametrize("mcu, srm", _pairs("morey"))
def test_morey(mcu, srm):
    assert colour.morey_srm(mcu) == pytest.approx(
        srm, abs=REFERENCE["morey"]["tolerance"]
    )


def test_morey_of_nothing_is_no_colour():
    assert colour.morey_srm(0) == 0.0
    assert colour.calculate_srm_morey(0, 5, 20) == 0.0
    assert colour.calculate_srm_morey(10, 0, 20) == 0.0


@pytest.mark.parametrize(
    "case", REFERENCE["grist"]["values"], ids=lambda c: f'{c["colour"]}{c["unit"]}'
)
def test_a_grist_through_morey(case):
    tolerance = REFERENCE["grist"]["tolerance"]
    srm = colour.grist_colour_srm(
        [(case["weight_kg"], case["colour"])], case["litres"], unit=case["unit"]
    )
    assert srm == pytest.approx(case["srm"], abs=tolerance)
    assert colour.srm_to_ebc(srm) == pytest.approx(case["ebc"], abs=tolerance)
    # The single-malt function is the same arithmetic, not a second copy.
    assert colour.calculate_srm_morey(
        colour.to_lovibond(case["colour"], case["unit"]),
        case["weight_kg"],
        case["litres"],
    ) == pytest.approx(srm, rel=1e-12)


# --------------------------------------------------------------------------- #
# Edges
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("unit", ["ebc", "srm", "lovibond"])
def test_no_colour_stays_no_colour_on_every_scale(unit):
    """The Lovibond relation has an offset: 0 SRM would be 0.56 degL.

    A stored 0 is sugar, or a field nobody filled in. It must not become half
    a degree of malt colour per kilogram.
    """
    assert colour.to_lovibond(0, unit) == 0.0
    assert colour.malt_colour_units(0, unit) == {"ebc": 0.0, "srm": 0.0, "lovibond": 0.0}


def test_one_colour_on_all_three_scales():
    units = colour.malt_colour_units(200, "ebc")
    assert units["ebc"] == pytest.approx(200)
    assert units["srm"] == pytest.approx(101.52, abs=0.01)
    assert units["lovibond"] == pytest.approx(75.51, abs=0.01)


def test_an_unknown_unit_and_a_negative_colour_are_refused():
    with pytest.raises(ValueError):
        colour.to_lovibond(10, "plato")
    with pytest.raises(ValueError):
        colour.to_lovibond(-1, "ebc")
    with pytest.raises(ValueError):
        colour.to_lovibond("dark", "ebc")
    with pytest.raises(ValueError):
        colour.calculate_srm_morey(10, 5, 0)
    with pytest.raises(ValueError):
        colour.morey_srm(float("nan"))


def test_malt_colour_units_add_up_before_the_fit_not_after():
    """MCU is additive; SRM is not. Two malts are one grist, not two beers."""
    together = colour.grist_colour_srm([(4.0, 3), (1.0, 60)], 20, unit="lovibond")
    apart = colour.calculate_srm_morey(3, 4.0, 20) + colour.calculate_srm_morey(
        60, 1.0, 20
    )
    assert together < apart
    average = (4.0 * 3 + 1.0 * 60) / 5.0
    assert together == pytest.approx(
        colour.calculate_srm_morey(average, 5.0, 20), rel=1e-12
    )


def test_a_grist_with_nothing_usable_has_no_computed_colour():
    assert colour.grist_colour_srm([], 20) is None
    assert colour.grist_colour_srm([(None, 10), (5, None)], 20) is None
    # A malt with a weight and a colour of 0 is a grist: colourless, not unknown.
    assert colour.grist_colour_srm([(5, 0)], 20) == 0.0
    # One unreadable line does not lose the rest.
    assert colour.grist_colour_srm(
        [("x", 3), (5, 3), (-1, 3)], 20, unit="lovibond"
    ) == pytest.approx(colour.calculate_srm_morey(3, 5, 20))


# --------------------------------------------------------------------------- #
# What the app stores, and what recipe metrics do with it
# --------------------------------------------------------------------------- #


def test_the_stored_unit_is_the_one_the_reference_file_names():
    """One declaration per side; the frontend reads the same file."""
    assert colour.STORED_MALT_COLOUR_UNIT == REFERENCE["stored_malt_colour_unit"]


def test_stored_malt_colour_is_converted_before_morey():
    """The defect in #427: the stored colour went into Morey as if it were degL.

    A 76 SRM caramel malt (150 EBC) is 56.7 degL, not 76.
    """
    assert colour.stored_malt_colour_to_lovibond(76) == pytest.approx(56.67, abs=0.01)


def _recipe(fermentables):
    return SimpleNamespace(og=None, fg=None, hops=[], fermentables=fermentables)


def test_recipe_metrics_convert_each_malt_and_report_both_scales():
    grist = [
        SimpleNamespace(amount=5.0, color=3),
        SimpleNamespace(amount=0.5, color=76),
    ]
    metrics = calculate_recipe_metrics(_recipe(grist), 25.0, None)

    expected = colour.grist_colour_srm([(5.0, 3), (0.5, 76)], 25.0)
    assert metrics.srm == pytest.approx(expected, rel=1e-12)
    assert metrics.ebc == pytest.approx(expected * 1.97, rel=1e-12)

    # And not what it was: the stored number straight into the equation.
    unconverted = colour.calculate_srm_morey((5.0 * 3 + 0.5 * 76) / 5.5, 5.5, 25.0)
    assert metrics.srm < unconverted
    assert metrics.srm == pytest.approx(9.16, abs=0.01)
    assert unconverted == pytest.approx(10.71, abs=0.01)


def test_recipe_metrics_without_a_grain_bill_report_no_colour():
    metrics = calculate_recipe_metrics(_recipe([]), 25.0, None)
    assert metrics.srm is None
    assert metrics.ebc is None
    no_colour = [SimpleNamespace(amount=5.0, color=None)]
    assert calculate_recipe_metrics(_recipe(no_colour), 25.0, None).srm is None


# --------------------------------------------------------------------------- #
# Nothing else in the backend converts colour
# --------------------------------------------------------------------------- #

_COLOUR_CONSTANTS = re.compile(r"\b(1\.97|0\.508|1\.3546|0\.6859|1\.4922)\b")


def _code_lines(path):
    """Source lines with docstrings and comments blanked out."""
    source = path.read_text()
    lines = source.splitlines()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ) and ast.get_docstring(node):
            doc = node.body[0]
            for number in range(doc.lineno, doc.end_lineno + 1):
                lines[number - 1] = ""
    return [line.split("#", 1)[0] for line in lines]


def test_no_other_backend_module_carries_a_colour_constant():
    """A conversion written inline is how the scales came to disagree.

    Every ``.py`` file under the app directories is read; a colour constant in
    code (not in a comment or a docstring) anywhere but ``modules/colour.py``
    fails this test and names the line.
    """
    offenders = []
    for folder in ("api", "modules", "Services", "Database", "utils"):
        for path in sorted((_BACKEND / folder).rglob("*.py")):
            if path.name == "colour.py":
                continue
            for number, line in enumerate(_code_lines(path), start=1):
                if _COLOUR_CONSTANTS.search(line):
                    offenders.append(
                        f"{path.relative_to(_BACKEND)}:{number}: {line.strip()}"
                    )
    assert offenders == []


def test_morey_is_not_nan_for_any_sane_grist():
    for kilograms in (0.1, 5, 50):
        for lovibond in (1, 50, 600):
            assert math.isfinite(colour.calculate_srm_morey(lovibond, kilograms, 20))


# --------------------------------------------------------------------------- #
# Writers convert into the stored unit (BeerXML, Brewfather library)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "value, unit, stored",
    [
        (60.0, "lovibond", 80.516),  # Crystal 60: 1.3546 * 60 - 0.76
        (10.0, "ebc", 5.0761),  # 10 EBC / 1.97
        (8.0, "srm", 8.0),
        (0, "lovibond", 0.0),  # no colour stays no colour
        (0.3, "lovibond", 0.0),  # below the line's zero: floored, not negative
        (None, "lovibond", None),  # not given stays not given
    ],
)
def test_to_stored_malt_colour(value, unit, stored):
    result = colour.to_stored_malt_colour(value, unit)
    if stored is None:
        assert result is None
    else:
        assert result == pytest.approx(stored, abs=1e-3)


@pytest.mark.parametrize("unit", ["ebc", "srm", "lovibond"])
@pytest.mark.parametrize("value", [1.5, 6.0, 60.0, 500.0])
def test_stored_malt_colour_round_trips(unit, value):
    stored = colour.to_stored_malt_colour(value, unit)
    assert colour.stored_malt_colour_in(stored, unit) == pytest.approx(value)


def test_stored_malt_colour_in_ebc_is_1_97_times_the_stored_srm():
    assert colour.stored_malt_colour_in(76, "ebc") == pytest.approx(149.72)
    assert colour.stored_malt_colour_in(None, "ebc") is None


@pytest.mark.parametrize(
    "fermentable_type, unit",
    [
        ("Grain", "lovibond"),
        ("Sugar", "lovibond"),
        ("Dry Extract", "lovibond"),
        ("Adjunct", "lovibond"),
        ("Extract", "srm"),  # BeerXML 1.0: "SRM for liquid extracts"
        (" extract ", "srm"),
        (None, "lovibond"),
    ],
)
def test_beerxml_fermentable_colour_unit(fermentable_type, unit):
    assert colour.beerxml_fermentable_colour_unit(fermentable_type) == unit
