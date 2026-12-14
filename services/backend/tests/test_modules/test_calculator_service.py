"""Unit tests for ``modules.calculator_service`` (#305).

These call the service directly, with no ``TestClient``. The formulas are
tested in ``test_brewing_calculations.py``, ``test_colour.py`` and
``test_mash_ph.py``; what is held here is what the service adds around them:
which calculations turn a ``ValueError`` into ``CalculatorInputRefused`` (the
router's 422) and which let it through as before, the colour-unit conversion
before Morey, the hop-schedule rounding, the substitution table lookup and the
hop-decay answer.
"""

import math

import pytest

from modules import calculator_service as svc
from modules.brewing_calculations import (
    calculate_carbonation,
    calculate_ibu_tinseth,
    calculate_priming_sugar,
    calculate_yeast_starter,
    co2_volumes_from_pressure,
    co2_volumes_from_priming,
    PELLET_UTILISATION_FACTOR,
    tinseth_utilization,
)
from modules.colour import calculate_srm_morey, srm_to_ebc, to_lovibond


# --------------------------------------------------------------------------- #
# Refusals
# --------------------------------------------------------------------------- #


def test_refusal_carries_the_modules_sentence():
    with pytest.raises(svc.CalculatorInputRefused) as caught:
        svc.abv(1.010, 1.050)
    assert caught.value.detail == "original_gravity must be greater than final_gravity."
    assert isinstance(caught.value, svc.CalculatorError)
    # Chained to the module's ValueError, but not one itself: the router maps
    # the class, not a ValueError.
    assert isinstance(caught.value.__cause__, ValueError)
    assert not isinstance(caught.value, ValueError)


@pytest.mark.parametrize(
    "call, detail",
    [
        (lambda: svc.ibu(12.0, 28.0, 60.0, 0, 1.050), "batch_size_l must be greater than zero."),
        (lambda: svc.srm_and_ebc(6.0, "ebc", 4.5, 0), "batch_size_l must be greater than zero."),
        (lambda: svc.strike_water(5.0, 152.0, 20.0, 3.0), None),
        (lambda: svc.yeast_starter(1.050, 20.0, 1.0, None, 0), "pitch_rate must be greater than zero."),
        (lambda: svc.dilution(1.060, 20.0, 1.0), "target_og must be greater than 1.000."),
    ],
    ids=["ibu", "srm", "strike-water", "yeast-starter", "dilution"],
)
def test_the_answered_calculations_refuse_with_the_domain_error(call, detail):
    with pytest.raises(svc.CalculatorInputRefused) as caught:
        call()
    if detail is not None:
        assert caught.value.detail == detail
    else:
        assert "Celsius" in caught.value.detail


def test_strike_water_names_the_fahrenheit_mistake():
    with pytest.raises(svc.CalculatorInputRefused) as caught:
        svc.strike_water(5.0, 152.0, 20.0, 3.0)
    assert caught.value.detail.startswith("mash_temp_c must be between 20.0 and 90.0")


@pytest.mark.parametrize(
    "call",
    [
        lambda: svc.priming_sugar(19.0, 2.4, 20.0, "molasses"),
        lambda: svc.co2_from_priming(19.0, 100.0, 20.0, "molasses"),
        lambda: svc.carbonation(4.0, 0),
        lambda: svc.hop_schedule(
            [{"name": "X", "alpha_acid": 10, "amount_g": 10, "time_min": 60}],
            0,
            1.050,
        ),
        lambda: svc.hop_decay(-1.0, 30.0, 10.0, 20.0),
    ],
    ids=["priming-sugar", "co2-from-priming", "carbonation", "hop-schedule", "hop-decay"],
)
def test_the_other_calculations_let_value_error_through(call):
    """These routes never went through ``_answer``; a refusal there was, and
    stays, an unmapped ``ValueError``."""
    with pytest.raises(ValueError):
        call()


def test_mash_ph_refuses_a_grist_with_nothing_mashable():
    with pytest.raises(svc.CalculatorInputRefused) as caught:
        svc.water_chemistry(
            {"calcium": 50, "magnesium": 10, "bicarbonate": 80},
            [{"name": "Table sugar", "weight_kg": 0.5, "color": 0, "type": "Sugar"}],
            mash_water_l=None,
            target_ph=5.4,
            color_unit="ebc",
        )
    assert "at least one malt" in caught.value.detail


# --------------------------------------------------------------------------- #
# Answers
# --------------------------------------------------------------------------- #


def test_abv_and_ibu_are_the_module_answers():
    assert math.isclose(svc.abv(1.050, 1.010), 5.25, rel_tol=1e-9)
    assert svc.ibu(12.0, 57.0, 60.0, 20.0, 1.050) == calculate_ibu_tinseth(
        12.0, 57.0, 60.0, 20.0, 1.050
    )


@pytest.mark.parametrize("unit", ["ebc", "srm", "lovibond"])
def test_srm_converts_the_grain_colour_before_morey(unit):
    result = svc.srm_and_ebc(6.0, unit, 4.5, 20.0)
    expected = calculate_srm_morey(to_lovibond(6.0, unit), 4.5, 20.0)
    assert result == {"srm": expected, "ebc": srm_to_ebc(expected)}


def test_srm_scales_disagree_so_the_unit_matters():
    ebc = svc.srm_and_ebc(30.0, "ebc", 4.5, 20.0)["srm"]
    lovibond = svc.srm_and_ebc(30.0, "lovibond", 4.5, 20.0)["srm"]
    assert ebc < lovibond


def test_strike_water_yeast_and_dilution_return_the_module_dicts():
    strike = svc.strike_water(5.0, 67.0, 20.0, 3.0)
    assert set(strike) == {"volume_l", "temperature_c"}
    assert math.isclose(strike["volume_l"], 15.0)

    starter = svc.yeast_starter(1.050, 20.0, 0.0, None, 0.75)
    assert starter == calculate_yeast_starter(1.050, 20.0, 0.0, None, 0.75)
    assert starter["packages"] == 2

    diluted = svc.dilution(1.060, 20.0, 1.050)
    assert diluted["final_volume_l"] == pytest.approx(24.0)
    assert diluted["water_to_add_l"] == pytest.approx(4.0)
    # A target at or above the current gravity needs no water.
    assert svc.dilution(1.050, 20.0, 1.060) == {
        "water_to_add_l": 0.0,
        "final_volume_l": 20.0,
    }


def test_packaging_calculations_are_the_module_answers():
    assert svc.priming_sugar(19.0, 2.4, 20.0, "table") == calculate_priming_sugar(
        19.0, 2.4, 20.0, "table"
    )
    assert svc.carbonation(4.0, 2.5) == calculate_carbonation(4.0, 2.5)
    assert svc.co2_from_priming(19.0, 111.0, 20.0, "corn") == co2_volumes_from_priming(
        19.0, 111.0, 20.0, "corn"
    )
    assert svc.co2_from_pressure(10.8, 4.0) == co2_volumes_from_pressure(10.8, 4.0)


def test_water_chemistry_takes_plain_dicts_and_any_iterable_grist():
    grist = (
        malt
        for malt in [
            {"name": "Pilsner", "weight_kg": 4.5, "color": 3.5},
            {"name": "Caramel 150", "weight_kg": 0.5, "color": 150},
        ]
    )
    result = svc.water_chemistry(
        {"calcium": 50, "magnesium": 10, "bicarbonate": 80, "sodium": 15},
        grist,
        mash_water_l=15.0,
        target_ph=5.4,
        color_unit="ebc",
    )
    assert [malt["name"] for malt in result["malts"]] == ["Pilsner", "Caramel 150"]
    assert result["ph_target"] == 5.4
    assert 5.0 < result["estimated_ph"] < 6.0


# --------------------------------------------------------------------------- #
# Hops
# --------------------------------------------------------------------------- #


def test_hop_schedule_rounds_each_row_and_sums_before_rounding():
    hops = [
        {"name": "Magnum", "alpha_acid": 12.0, "amount_g": 28.0, "time_min": 60.0,
         "type": "Bittering", "form": "Pellet"},
        {"name": "Cascade", "alpha_acid": 5.5, "amount_g": 28.0, "time_min": 15.0},
    ]
    result = svc.hop_schedule(hops, 20.0, 1.050)

    # The Magnum is a pellet, so it gets Brewfather's 10 % (#454); the Cascade
    # names no form and is Tinseth as published.
    raw = [
        calculate_ibu_tinseth(12.0, 28.0, 60.0, 20.0, 1.050) * PELLET_UTILISATION_FACTOR,
        calculate_ibu_tinseth(5.5, 28.0, 15.0, 20.0, 1.050),
    ]
    assert result["total_ibu"] == round(sum(raw), 1)
    first, second = result["hop_contributions"]
    assert first == {
        "name": "Magnum",
        "time_min": 60.0,
        "amount_g": 28.0,
        "ibu": round(raw[0], 1),
        "utilization": round(
            tinseth_utilization(1.050, 60.0) * PELLET_UTILISATION_FACTOR * 100, 1
        ),
        "type": "Bittering",
        "form": "Pellet",
    }
    # type and form are optional on an addition.
    assert second["type"] is None and second["form"] is None


def test_hop_schedule_of_nothing_is_zero():
    assert svc.hop_schedule([], 20.0, 1.050) == {"total_ibu": 0.0, "hop_contributions": []}


def test_hop_substitutions_match_case_and_whitespace_and_sort_by_score():
    result = svc.hop_substitutions("  cascade ")
    assert result["original_hop"] == "Cascade"
    scores = [sub["similarity_score"] for sub in result["substitutes"]]
    assert scores == sorted(scores, reverse=True)
    assert result["substitutes"][0] == {
        "name": "Centennial",
        "alpha_acid_range": "9-12%",
        "similarity_score": 85.0,
        "characteristics": "Citrus, floral, pine",
        "origin": "USA",
    }


def test_unknown_hop_answers_the_trimmed_name_and_no_substitutes():
    """#542: the same trimming as a known hop gets; it used to come back
    exactly as sent, spaces and all."""
    assert svc.hop_substitutions(" Unobtanium ") == {
        "original_hop": "Unobtanium",
        "substitutes": [],
    }


def test_every_substitute_has_its_own_row():
    """#542: a substitute without a row was silently dropped, and 11 had none."""
    missing = {
        name
        for info in svc.HOP_SUBSTITUTES.values()
        for name in info["substitutes"]
        if name not in svc.HOP_SUBSTITUTES
    }
    assert missing == set()


@pytest.mark.parametrize("hop", sorted(svc.HOP_SUBSTITUTES))
def test_every_listed_substitute_comes_back(hop):
    listed = set(svc.HOP_SUBSTITUTES[hop]["substitutes"])
    returned = {sub["name"] for sub in svc.hop_substitutions(hop)["substitutes"]}
    assert returned == listed


def test_fuggle_gets_all_three_of_its_substitutes():
    """It used to get East Kent Golding only."""
    result = svc.hop_substitutions("Fuggle")
    assert [sub["name"] for sub in result["substitutes"]] == [
        "Willamette",
        "Styrian Golding",
        "East Kent Golding",
    ]
    assert result["substitutes"][0] == {
        "name": "Willamette",
        "alpha_acid_range": "4-6%",
        "similarity_score": 88.0,
        "characteristics": "Mild, slightly spicy, pleasant",
        "origin": "USA",
    }


def test_every_listed_score_is_a_valid_similarity():
    for info in svc.HOP_SUBSTITUTES.values():
        for score in info["substitutes"].values():
            assert 0 <= score <= 100


@pytest.mark.parametrize("hop", sorted(svc.HOP_SUBSTITUTES))
def test_every_alpha_range_reads_as_low_to_high(hop):
    low, high = svc.alpha_bounds(svc.HOP_SUBSTITUTES[hop]["alpha_range"])
    assert 0 < low < high < 25


def test_alpha_acid_ranks_the_closest_alpha_first():
    """#542: ``alpha_acid`` was accepted and ignored.

    Cascade's substitutes by similarity are Centennial (9-12 %), Amarillo
    (8-11 %), Citra (11-13 %), Columbus (14-18 %). For a 5.5 % lot the
    closest alpha is Amarillo (2.5 points below its range), then Centennial
    (3.5), Citra (5.5), Columbus (8.5).
    """
    result = svc.hop_substitutions("Cascade", alpha_acid=5.5)
    assert [sub["name"] for sub in result["substitutes"]] == [
        "Amarillo",
        "Centennial",
        "Citra",
        "Columbus",
    ]


def test_alpha_acid_inside_several_ranges_falls_back_to_similarity():
    """Saaz at 3.5 %: inside Liberty, Tettnanger and Hallertau, so those go by
    score (82, 78, 75); Sterling (6-9 %) scores 85 but is 2.5 points off."""
    result = svc.hop_substitutions("Saaz", alpha_acid=3.5)
    assert [sub["name"] for sub in result["substitutes"]] == [
        "Liberty",
        "Tettnanger",
        "Hallertau",
        "Sterling",
    ]


def test_without_alpha_acid_the_order_is_by_similarity():
    result = svc.hop_substitutions("Saaz")
    assert [sub["name"] for sub in result["substitutes"]] == [
        "Sterling",
        "Liberty",
        "Tettnanger",
        "Hallertau",
    ]


def test_hop_decay_without_a_recipe_has_no_compensation():
    result = svc.hop_decay(10.0, 30.0, 182.5, 20.0)
    assert result["current_alpha"] == pytest.approx(7.0, abs=0.01)
    assert result["decay_factor"] == pytest.approx(0.7, abs=0.001)
    assert result["compensated_weight"] is None
    assert result["compensation_factor"] is None


def test_hop_decay_compensates_a_recipe_addition():
    result = svc.hop_decay(10.0, 30.0, 182.5, 20.0, recipe_weight=50.0, recipe_ref_alpha=10.0)
    assert result["compensation_factor"] == round(10.0 / result["current_alpha"], 3)
    assert result["compensated_weight"] == round(50.0 * 10.0 / result["current_alpha"], 2)


def test_hop_decay_needs_both_recipe_fields_to_compensate():
    result = svc.hop_decay(10.0, 30.0, 100.0, 20.0, recipe_weight=50.0)
    assert result["compensated_weight"] is None


def test_fresh_hops_have_not_decayed():
    result = svc.hop_decay(12.0, 30.0, 0.0, 20.0)
    assert result["current_alpha"] == 12.0
    assert result["decay_factor"] == 1.0
