"""Unit conversions the device ingest path depends on.

Brewing math, so every value below is a reference point from a cited source
rather than a number this implementation happened to produce. A device reports
gravity in whatever unit its firmware is configured for and temperature in C, F
or K; HoppyBrew stores specific gravity and Celsius, so a wrong conversion here
silently draws a wrong fermentation curve.
"""

import pytest

from modules.unit_conversions import (
    celsius_from,
    plato_to_sg,
    sg_from,
    sg_to_plato,
)


# --- specific gravity -> Plato (#542) -----------------------------------------
#
# The exact inverse of the relation below, so the ASBC points read back. The
# yeast starter uses it; points / 4 would say 10.0, 15.0 and 20.75 here.
@pytest.mark.parametrize(
    "sg,expected_plato",
    [(1.04003, 10.00), (1.060, 14.74), (1.08299, 20.00)],
)
def test_sg_to_plato_reads_the_asbc_points_back(sg, expected_plato):
    assert sg_to_plato(sg) == pytest.approx(expected_plato, abs=0.01)


# --- Plato -> specific gravity ---------------------------------------------
#
# SG = 1 + P / (258.6 - (P / 258.2) * 227.1)
#
# The standard Plato/SG relation: published by Brewer's Friend
# (brewersfriend.com/plato-to-sg-conversion-chart/) and the same relation
# Brewfather and BeerSmith apply when a gravity is entered in degrees Plato.
# Cross-checked against the ASBC extract table, which gives 10.00 P = 1.0400
# and 20.00 P = 1.0829 -- both reproduced to four decimals below.
#
# The three points are chosen to pin the curve where it matters: a terminal
# gravity (2.5 P), a typical ale original gravity (10 P) and a strong wort
# (20 P), where a linear approximation would already be visibly wrong.
@pytest.mark.parametrize(
    "plato,expected_sg",
    [
        (0.0, 1.00000),
        (2.50, 1.00975),  # ASBC table: 1.0098
        (10.00, 1.04003),  # ASBC table: 1.0400
        (20.00, 1.08299),  # ASBC table: 1.0829
    ],
)
def test_plato_to_sg_matches_reference_table(plato, expected_sg):
    assert plato_to_sg(plato) == pytest.approx(expected_sg, abs=5e-5)


def test_plato_to_sg_is_monotonic_over_the_brewing_range():
    """More extract is never less gravity, across the range a device can send."""
    values = [plato_to_sg(p) for p in range(0, 36)]
    assert values == sorted(values)


# --- gravity dispatch on the device's declared unit ------------------------
#
# The unit is declared per device, never inferred from the magnitude. The
# magnitude heuristic ("below 1.2 means SG") is wrong exactly where it matters:
# a fully attenuated light beer reads about 1.5-2.5 P, which that rule would
# record as SG 1.0015-1.0025. These tests pin the declared-unit behaviour so
# nobody reintroduces the heuristic.
def test_sg_from_sg_device_passes_the_value_through():
    assert sg_from(1.0121, "sg") == pytest.approx(1.0121)


def test_sg_from_plato_device_converts():
    assert sg_from(10.0, "plato") == pytest.approx(1.04003, abs=5e-5)


def test_sg_from_a_low_plato_value_is_not_mistaken_for_sg():
    """2.0 P is a terminal gravity, not SG 1.002 -- the heuristic's failure."""
    assert sg_from(2.0, "plato") == pytest.approx(1.00778, abs=5e-5)


def test_sg_from_defaults_to_sg_when_the_unit_is_unknown():
    """An unset or unrecognised unit means 'as sent'; it never guesses Plato."""
    assert sg_from(1.0121, None) == pytest.approx(1.0121)
    assert sg_from(1.0121, "") == pytest.approx(1.0121)
    assert sg_from(1.0121, "nonsense") == pytest.approx(1.0121)


def test_sg_from_is_case_and_space_insensitive():
    assert sg_from(10.0, " Plato ") == pytest.approx(1.04003, abs=5e-5)
    assert sg_from(10.0, "P") == pytest.approx(1.04003, abs=5e-5)


def test_sg_from_passes_none_through():
    """A device that sends no gravity stores no gravity -- never 0."""
    assert sg_from(None, "plato") is None


# --- temperature -----------------------------------------------------------
#
# F -> C: (F - 32) * 5/9, and K -> C: K - 273.15. Both are definitions, not
# approximations: the Fahrenheit relation is fixed by the scale's definition
# and the Kelvin offset by the SI definition of the degree Celsius (BIPM SI
# Brochure, 9th ed.: t/degC = T/K - 273.15).
@pytest.mark.parametrize(
    "value,units,expected_c",
    [
        (20.0, "C", 20.0),
        (21.1, "C", 21.1),
        (68.0, "F", 20.0),
        (32.0, "F", 0.0),
        (212.0, "F", 100.0),
        (-40.0, "F", -40.0),  # the scales cross here
        (293.15, "K", 20.0),
        (273.15, "K", 0.0),
    ],
)
def test_celsius_from_reference_points(value, units, expected_c):
    assert celsius_from(value, units) == pytest.approx(expected_c, abs=1e-9)


def test_celsius_from_defaults_to_celsius_when_units_are_missing():
    """The iSpindel always sends temp_units; a stand-in device may not."""
    assert celsius_from(18.5, None) == pytest.approx(18.5)
    assert celsius_from(18.5, "") == pytest.approx(18.5)


def test_celsius_from_is_case_insensitive():
    assert celsius_from(68.0, "f") == pytest.approx(20.0)
    assert celsius_from(293.15, "k") == pytest.approx(20.0)


def test_celsius_from_passes_none_through():
    assert celsius_from(None, "F") is None
