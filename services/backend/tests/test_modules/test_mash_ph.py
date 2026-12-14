"""Mash pH has one model, and the grain bill is in it (GitHub #429).

Three implementations disagreed before this: the backend's ignored the grain
bill it asked for, the Tools page added a flat 30 ppm per kilogram of any
grain, and the brew-day screen carried a third copy of the first. The
reference points below are Kai Troester's published measurements ("The
effect of brewing water and grist composition on the pH of the mash",
braukaiser.com, 2009), the EZ Water class values the model uses, and Palmer's
form of Kolbach's residual alkalinity.
"""

import pytest

from modules import mash_ph
from modules.mash_ph import (
    classify_malt,
    estimate_mash_ph,
    malt_distilled_water_ph,
    ra_ph_slope,
    residual_alkalinity_meq_l,
)

DISTILLED = {"calcium": 0, "magnesium": 0, "bicarbonate": 0}
PPM_CACO3_PER_MEQ = 50.0435


def pilsner(kilograms=5.0):
    return {"name": "Pilsner", "weight_kg": kilograms, "color": 1.8}


def estimate(water, grist, litres=None):
    return estimate_mash_ph(water, grist, litres, 5.4, "lovibond")


# --------------------------------------------------------------------------- #
# Residual alkalinity
# --------------------------------------------------------------------------- #


def test_residual_alkalinity_is_palmers_form_of_kolbach():
    """RA = alkalinity - Ca/1.4 - Mg/1.7, all as ppm CaCO3 (How to Brew).

    Kolbach's 3.5 and 7 divide **equivalents** of hardness. On ion ppm they
    become 1.4 and 1.7; the code this replaces divided the ppm by 3.5.
    """
    ra = residual_alkalinity_meq_l(50, 10, 80) * PPM_CACO3_PER_MEQ
    alkalinity = 80 * 50.0435 / 61.016
    assert ra == pytest.approx(alkalinity - 50 / 1.4 - 10 / 1.7, abs=0.1)
    assert ra == pytest.approx(24.0, abs=0.1)
    # The old arithmetic, for the record: calcium counted 2.5 times too little.
    assert 80 * 0.8202 - (50 / 3.5 + 10 / 7.0) == pytest.approx(49.9, abs=0.1)


def test_calcium_without_alkalinity_gives_a_negative_residual_alkalinity():
    """100 ppm of calcium in otherwise pure water is about -71 ppm as CaCO3."""
    ra = residual_alkalinity_meq_l(100, 0, 0) * PPM_CACO3_PER_MEQ
    assert ra == pytest.approx(-71.4, abs=0.1)


def test_residual_alkalinity_refuses_a_negative_concentration():
    with pytest.raises(ValueError):
        residual_alkalinity_meq_l(-1, 0, 0)
    with pytest.raises(ValueError):
        residual_alkalinity_meq_l(0, 0, "hard")


# --------------------------------------------------------------------------- #
# Troester's measurements
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "thickness, measured_slope",
    [(2.0, 0.042), (3.0, 0.058), (4.0, 0.066), (5.0, 0.080)],
    ids=["2 L/kg", "3 L/kg", "4 L/kg", "5 L/kg"],
)
def test_the_water_moves_the_ph_as_troester_measured(thickness, measured_slope):
    """Troester (2009), table 15: pH per mEq/L of alkalinity for Pilsner malt
    at four mash thicknesses, and his fit through them, 0.013 * R + 0.013."""
    assert ra_ph_slope(thickness) == pytest.approx(0.013 * thickness + 0.013)
    # The straight line misses his points by at most 0.006 (at 3 L/kg).
    assert ra_ph_slope(thickness) == pytest.approx(measured_slope, abs=0.0065)

    # And it is that slope the estimate applies: 2 mEq/L of bicarbonate.
    alkaline = {"calcium": 0, "magnesium": 0, "bicarbonate": 2 * 61.016}
    in_distilled = estimate(DISTILLED, [pilsner()], 5.0 * thickness)["estimated_ph"]
    in_alkaline = estimate(alkaline, [pilsner()], 5.0 * thickness)["estimated_ph"]
    assert in_alkaline - in_distilled == pytest.approx(
        2 * ra_ph_slope(thickness), abs=1e-6
    )


def test_a_thin_mash_feels_the_same_water_more():
    assert ra_ph_slope(4.0) > ra_ph_slope(3.0) > ra_ph_slope(2.0) > 0
    with pytest.raises(ValueError):
        ra_ph_slope(0)


def test_lightly_kilned_base_malt_in_distilled_water_is_5_7_to_5_8():
    """Troester: "Most malt has a natural buffer that creates a distilled water
    mash pH of about 5.7 - 5.8"."""
    assert 5.7 <= estimate(DISTILLED, [pilsner()])["estimated_ph"] <= 5.8
    pale = {"name": "Pale ale", "weight_kg": 5, "color": 3}
    assert 5.7 <= estimate(DISTILLED, [pale])["estimated_ph"] <= 5.8


def test_darker_base_malt_and_wheat_follow_the_published_direction():
    """Darker kilned base malt sits lower (loosely: Troester's r2 is 0.54) and
    wheat higher, in the class values the model uses."""
    munich = {"name": "Munich", "weight_kg": 5, "color": 8}
    vienna = {"name": "Vienna", "weight_kg": 5, "color": 4}
    wheat = {"name": "Wheat malt", "weight_kg": 5, "color": 2}
    ph = {
        name: estimate(DISTILLED, [malt])["estimated_ph"]
        for name, malt in (("munich", munich), ("vienna", vienna), ("wheat", wheat))
    }
    pils = estimate(DISTILLED, [pilsner()])["estimated_ph"]
    assert ph["munich"] < ph["vienna"] < pils < ph["wheat"]


def test_each_percent_of_acidulated_malt_is_a_tenth_of_a_ph():
    """Weyermann's rule of thumb: 1 % acidulated malt lowers mash pH by 0.1."""
    plain = estimate(DISTILLED, [pilsner(5.0)])["estimated_ph"]
    with_acid = estimate(
        DISTILLED,
        [pilsner(4.9), {"name": "Acidulated malt", "weight_kg": 0.1, "color": 2}],
    )
    assert plain - with_acid["estimated_ph"] == pytest.approx(0.2, abs=1e-9)
    assert any("Acidulated malt is 2.0 %" in note for note in with_acid["notes"])


def test_crystal_gets_more_acidic_with_colour_and_roast_does_not():
    """Troester: crystal malt acidity rises with colour, and "roasted malts
    have a specific acidity of about 40 mEq/kg regardless of their color"."""
    assert malt_distilled_water_ph("crystal", 120) < malt_distilled_water_ph(
        "crystal", 60
    )
    assert malt_distilled_water_ph("crystal", 60) == pytest.approx(4.918, abs=0.001)
    assert malt_distilled_water_ph("roast", 300) == malt_distilled_water_ph(
        "roast", 600
    )
    assert malt_distilled_water_ph("roast", 500) == pytest.approx(4.71)


# --------------------------------------------------------------------------- #
# The grain bill is in the answer -- the point of #429
# --------------------------------------------------------------------------- #

TAP = {"calcium": 50, "magnesium": 10, "bicarbonate": 80}


def test_two_kilograms_and_ten_kilograms_no_longer_get_the_same_ph():
    """The issue's own example: same water, same volume, different grain bill."""
    pale = {"name": "Pale ale", "color": 3}
    small = estimate(TAP, [{**pale, "weight_kg": 2.0}], 23.0)
    large = estimate(TAP, [{**pale, "weight_kg": 10.0}], 23.0)

    assert small["residual_alkalinity"] == large["residual_alkalinity"]
    # More grain buffers the same water harder, so the pH sits nearer the
    # malt's own.
    assert large["estimated_ph"] < small["estimated_ph"]
    assert small["estimated_ph"] - large["estimated_ph"] > 0.05
    assert large["grist_ph"] == small["grist_ph"] == pytest.approx(5.70)


def test_a_pale_grist_and_a_stout_no_longer_get_the_same_ph():
    pale = [{"name": "Pale ale", "weight_kg": 5.0, "color": 3}]
    stout = [
        {"name": "Pale ale", "weight_kg": 4.0, "color": 3},
        {"name": "Crystal 60", "weight_kg": 0.5, "color": 60},
        {"name": "Roasted barley", "weight_kg": 0.5, "color": 500},
    ]
    pale_ph = estimate(TAP, pale, 15.0)["estimated_ph"]
    stout_ph = estimate(TAP, stout, 15.0)["estimated_ph"]
    assert pale_ph - stout_ph == pytest.approx(0.177, abs=0.005)


def test_the_result_says_how_each_malt_was_read():
    result = estimate(
        TAP,
        [
            {"name": "Pale ale", "weight_kg": 4.0, "color": 3},
            {"name": "Crystal 60", "weight_kg": 0.5, "color": 60},
            {"name": "Dextrose", "weight_kg": 0.5, "color": 0, "type": "Sugar"},
        ],
        13.5,
    )
    assert [m["kind"] for m in result["malts"]] == ["base", "crystal", "non_malt"]
    assert result["malts"][2]["distilled_water_ph"] is None
    # Sugar is not in the mash: 13.5 L over 4.5 kg of grain, not over 5 kg.
    assert result["mash_thickness_l_per_kg"] == pytest.approx(3.0)
    assert result["uncertainty_ph"] == mash_ph.TYPICAL_UNCERTAINTY_PH
    assert result["ph_difference"] == pytest.approx(result["estimated_ph"] - 5.4)
    assert result["residual_alkalinity"] == pytest.approx(
        result["residual_alkalinity_meq_l"] * PPM_CACO3_PER_MEQ
    )


def test_colour_is_converted_from_the_unit_it_arrives_in():
    """A 150 EBC caramel malt and the same malt as 56.8 degL are one malt."""
    as_ebc = estimate_mash_ph(
        DISTILLED, [{"name": "Caramel", "weight_kg": 1, "color": 150}], None, 5.4, "ebc"
    )
    as_lovibond = estimate_mash_ph(
        DISTILLED,
        [{"name": "Caramel", "weight_kg": 1, "color": 56.7711}],
        None,
        5.4,
        "lovibond",
    )
    assert as_ebc["estimated_ph"] == pytest.approx(as_lovibond["estimated_ph"], abs=1e-4)
    # And as stored (SRM) when no unit is given.
    stored = estimate_mash_ph(
        DISTILLED, [{"name": "Caramel", "weight_kg": 1, "color": 76.142}]
    )
    assert stored["estimated_ph"] == pytest.approx(as_ebc["estimated_ph"], abs=1e-4)


# --------------------------------------------------------------------------- #
# The guess the app has to make, because it stores no acidity per malt
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "name, lovibond, ingredient_type, kind",
    [
        ("Pilsen", 1.3, "Grain", "base"),
        ("Munich", 8, "Grain", "base"),
        ("Melanoidin", 27, "Grain", "base"),
        ("Red Active", 15.3, "Grain", "base"),
        ("Wheat", 2, "Grain", "wheat"),
        ("Carapils", 2, "Grain", "crystal"),
        ("Caramel 150", 56.7, "Grain", "crystal"),
        ("Special B", 140, "Grain", "crystal"),
        ("Caramel Wheat", 45, "Grain", "crystal"),
        ("Chocolate Light", 150, "Grain", "roast"),
        ("Carafa II", 400, "Grain", "roast"),
        ("Roasted Barley", 500, "Grain", "roast"),
        ("Sauermalz", 2, "Grain", "acidulated"),
        ("Acidulated malt", 2, "Grain", "acidulated"),
        ("Dextrose", 0, "Sugar", "non_malt"),
        ("Dry Malt Extract", 4, "Dry Extract", "non_malt"),
        ("Honey", 1, None, "non_malt"),
        # No name to go on: the colour decides.
        (None, 3, None, "base"),
        ("Unlabelled", 40, None, "crystal"),
        ("Unlabelled", 300, None, "roast"),
    ],
)
def test_classification_by_name_and_colour(name, lovibond, ingredient_type, kind):
    assert classify_malt(name, lovibond, ingredient_type) == kind


def test_a_caller_that_knows_the_malt_overrules_the_guess():
    guessed = estimate(DISTILLED, [{"name": "House malt", "weight_kg": 5, "color": 40}])
    told = estimate(
        DISTILLED,
        [{"name": "House malt", "weight_kg": 5, "color": 40, "kind": "base"}],
    )
    assert guessed["malts"][0]["kind"] == "crystal"
    assert told["malts"][0]["kind"] == "base"
    assert told["estimated_ph"] > guessed["estimated_ph"]
    with pytest.raises(ValueError):
        malt_distilled_water_ph("mystery", 10)


# --------------------------------------------------------------------------- #
# Saying what was assumed
# --------------------------------------------------------------------------- #


def test_a_missing_mash_volume_is_assumed_and_said():
    result = estimate(TAP, [pilsner()])
    assert result["mash_thickness_l_per_kg"] == mash_ph.DEFAULT_MASH_THICKNESS_L_PER_KG
    assert any("3 L/kg is assumed" in note for note in result["notes"])


def test_a_thickness_outside_the_measured_range_is_said():
    thin = estimate(TAP, [pilsner(2.0)], 23.0)
    assert any("outside the 2-5 L/kg" in note for note in thin["notes"])
    assert estimate(TAP, [pilsner(5.0)], 15.0)["notes"] == []


def test_a_dark_grist_and_a_lot_of_acid_malt_carry_a_warning():
    dark = estimate(
        TAP,
        [pilsner(3.0), {"name": "Crystal 60", "weight_kg": 1.5, "color": 60}],
        13.5,
    )
    assert any("least accurate" in note for note in dark["notes"])
    sour = estimate(
        TAP,
        [pilsner(4.5), {"name": "Acidulated malt", "weight_kg": 0.5, "color": 2}],
        15.0,
    )
    assert any("above 5 %" in note for note in sour["notes"])


def test_the_estimate_is_not_clamped():
    """The old code pinned every answer into 5.0-6.0, which hid bad input.

    Very alkaline water on a thin pale mash is above 6; the model says so.
    """
    chalky = {"calcium": 20, "magnesium": 5, "bicarbonate": 500}
    assert estimate(chalky, [pilsner()], 20.0)["estimated_ph"] > 6.0


def test_a_grain_bill_with_nothing_to_mash_is_refused():
    with pytest.raises(ValueError, match="at least one malt"):
        estimate(TAP, [])
    with pytest.raises(ValueError, match="at least one malt"):
        estimate(TAP, [{"name": "Dextrose", "weight_kg": 1, "color": 0}])
    with pytest.raises(ValueError, match="at least one malt"):
        estimate(TAP, [pilsner(0.0)])


def test_bad_water_and_bad_volumes_are_refused():
    with pytest.raises(ValueError, match="bicarbonate"):
        estimate({"calcium": 50, "magnesium": 10}, [pilsner()])
    with pytest.raises(ValueError):
        estimate(TAP, [pilsner()], 0)
    with pytest.raises(ValueError):
        estimate(TAP, [{"name": "Pilsner", "weight_kg": -1, "color": 2}])
