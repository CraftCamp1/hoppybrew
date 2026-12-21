import math

import pytest

from modules.brewing_calculations import (
    calculate_abv,
    calculate_attenuation,
    calculate_ibu_tinseth,
    tinseth_utilization,
    calculate_srm_morey,
    calculate_strike_water,
    residual_co2_volumes,
    calculate_priming_sugar,
    co2_volumes_from_priming,
    calculate_yeast_starter,
    calculate_dilution,
    calculate_carbonation,
    co2_volumes_from_pressure,
)
from modules.unit_conversions import plato_to_sg, sg_to_plato

# 1.050 in degrees Plato by the standard relation (12.39), which the starter
# has used since #542; the old points/4 rule said 12.5.
PLATO_1050 = sg_to_plato(1.050)


def test_calculate_abv_standard_reading():
    abv = calculate_abv(1.050, 1.010)
    assert math.isclose(abv, 5.25, rel_tol=1e-4)


def test_calculate_abv_invalid_gravity_order():
    with pytest.raises(ValueError):
        calculate_abv(1.010, 1.050)


def test_calculate_abv_requires_positive_values():
    with pytest.raises(ValueError):
        calculate_abv(-1.050, 1.010)


def test_calculate_attenuation_standard():
    """Test standard attenuation calculation"""
    # OG = 1.050, FG = 1.010
    # Attenuation = ((1.050 - 1.010) / (1.050 - 1.0)) * 100 = 80%
    attenuation = calculate_attenuation(1.050, 1.010)
    assert math.isclose(attenuation, 80.0, rel_tol=1e-3)


def test_calculate_attenuation_high():
    """Test high attenuation"""
    # OG = 1.048, FG = 1.008
    attenuation = calculate_attenuation(1.048, 1.008)
    assert math.isclose(attenuation, 83.33, rel_tol=1e-2)


def test_calculate_attenuation_partial():
    """Test partial attenuation (mid-fermentation)"""
    # OG = 1.048, current = 1.032
    attenuation = calculate_attenuation(1.048, 1.032)
    assert math.isclose(attenuation, 33.33, rel_tol=1e-2)


def test_calculate_attenuation_invalid_gravity_order():
    """Test that FG > OG raises error"""
    with pytest.raises(ValueError):
        calculate_attenuation(1.010, 1.050)


def test_calculate_attenuation_same_gravity():
    """Test that OG == FG raises error"""
    with pytest.raises(ValueError):
        calculate_attenuation(1.050, 1.050)


def test_calculate_attenuation_og_too_low():
    """Test that OG <= 1.0 raises error"""
    with pytest.raises(ValueError):
        calculate_attenuation(1.0, 0.998)


def test_calculate_attenuation_negative_values():
    """Test that negative values raise error"""
    with pytest.raises(ValueError):
        calculate_attenuation(-1.050, 1.010)


# --------------------------------------------------------------------------- #
# IBU (Tinseth), in grams and litres since T12 (#401)
#
# An IBU is a milligram of isomerised alpha acid per litre, so grams and litres
# are the model's native units:
#
#   IBU = U * (alpha_fraction * grams * 1000) / litres
#
# Palmer, "How to Brew", chapter 5: "IBUs = decimal alpha acid utilization x
# mg/l of added alpha acids", where the US form of the second factor is
# "(decimal AA x oz x 7490) / gallons". The 7490 is this same 1000 carried
# through the unit conversion (1000 * 28.349523 / 3.785412 = 7489.15), which is
# what the equivalence test below checks.
# --------------------------------------------------------------------------- #

_GRAMS_PER_OUNCE = 28.349523125
_LITRES_PER_GALLON = 3.785411784


def test_calculate_ibu_tinseth_published_value():
    """A fixed anchor, so a change to the formula itself cannot pass quietly.

    57 g of 12 % hops, 60 minutes, 20 L at 1.050. Tinseth's utilization at
    those terms is 0.23066 (bigness 1.65 * 0.000125^0.05 = 1.05286, time
    (1 - e^-2.4) / 4.15 = 0.21909), and 0.12 * 57 * 1000 * 0.23066 / 20 = 78.9.
    """
    ibu = calculate_ibu_tinseth(
        alpha_acid=12.0,
        weight_g=57.0,
        boil_time_min=60.0,
        batch_size_l=20.0,
        gravity=1.050,
    )

    assert math.isclose(ibu, 78.887, abs_tol=0.001)


def test_calculate_ibu_tinseth_metric_matches_the_published_us_form():
    """The same brew, weighed and measured the American way.

    57 g is 2.0106 oz and 20 L is 5.2834 gal. Fed through the published US
    form of the formula -- the 7490 constant this function used until T12 --
    the two agree to 0.012 %, which is the rounding in 7490 itself. This is the
    check that the move to grams and litres did not change an answer.
    """
    utilization = (1.65 * math.pow(0.000125, 0.050)) * (
        (1 - math.exp(-0.04 * 60.0)) / 4.15
    )
    us_form = (
        0.12 * (57.0 / _GRAMS_PER_OUNCE) * 7490 * utilization
    ) / (20.0 / _LITRES_PER_GALLON)

    metric = calculate_ibu_tinseth(12.0, 57.0, 60.0, 20.0, 1.050)

    assert math.isclose(metric, us_form, rel_tol=2e-4)


def test_calculate_ibu_tinseth_zero_inputs():
    assert calculate_ibu_tinseth(0.0, 57.0, 60.0, 20.0, 1.050) == 0.0
    assert calculate_ibu_tinseth(12.0, 0.0, 60.0, 20.0, 1.050) == 0.0
    assert calculate_ibu_tinseth(12.0, 57.0, 0.0, 20.0, 1.050) == 0.0


def test_calculate_ibu_tinseth_negative_volume():
    with pytest.raises(ValueError):
        calculate_ibu_tinseth(12.0, 57.0, 60.0, -20.0, 1.050)


def test_tinseth_utilization_is_the_one_shared_term():
    """The hop-schedule endpoint reports this alongside an IBU from the same
    function; before T12 it carried its own copy with 2.71828 in place of e."""
    utilization = tinseth_utilization(1.050, 60.0)

    assert math.isclose(utilization, 0.23066, abs_tol=1e-5)
    # And it is exactly the term the IBU calculation divides out.
    ibu = calculate_ibu_tinseth(12.0, 57.0, 60.0, 20.0, 1.050)
    assert math.isclose(ibu, 0.12 * 57.0 * 1000.0 * utilization / 20.0)


def test_tinseth_utilization_falls_with_gravity_and_rises_with_time():
    assert tinseth_utilization(1.080, 60.0) < tinseth_utilization(1.040, 60.0)
    assert tinseth_utilization(1.050, 15.0) < tinseth_utilization(1.050, 60.0)


# --------------------------------------------------------------------------- #
# Colour (Morey), in kilograms and litres since T12 (#401)
#
# Malt colour units are pounds of grain per US gallon by definition, so the
# metric input converts inside the formula: 2.2046226 lb/kg over 0.2641720
# gal/L is one factor of 8.3454045.
#
#   Dan Morey, "Approximating SRM Beer Color" (1992):
#       SRM = 1.4922 * MCU^0.6859
# --------------------------------------------------------------------------- #


def test_calculate_srm_morey_published_value():
    """4.5 kg of 3 degL malt in 20 L.

    MCU = 8.3454045 * 4.5 * 3 / 20 = 5.6331, and 1.4922 * 5.6331^0.6859 = 4.88
    SRM -- a pale gold, which is what 3 degL base malt at a normal strength is.
    """
    srm = calculate_srm_morey(
        grain_color=3.0,
        grain_weight_kg=4.5,
        batch_size_l=20.0,
    )

    assert math.isclose(srm, 4.884, abs_tol=0.001)


def test_calculate_srm_morey_metric_matches_the_imperial_mcu():
    """The same grist in pounds and gallons, through MCU's own definition."""
    mcu = (12.0 * 2.20462262185 * 50.0) / (20.0 * 0.264172052358)
    expected = 1.4922 * math.pow(mcu, 0.6859)

    srm = calculate_srm_morey(
        grain_color=50.0,
        grain_weight_kg=12.0,
        batch_size_l=20.0,
    )

    assert math.isclose(srm, expected, rel_tol=1e-6)


def test_calculate_srm_morey_handles_zero_inputs():
    assert calculate_srm_morey(0.0, 5.0, 20.0) == 0.0
    assert calculate_srm_morey(10.0, 0.0, 20.0) == 0.0


def test_calculate_srm_morey_negative_batch_size():
    with pytest.raises(ValueError):
        calculate_srm_morey(10.0, 5.0, 0.0)


# --------------------------------------------------------------------------- #
# Strike water, in kilograms, litres and Celsius since T12 (#401)
#
#   Palmer, "How to Brew", "Strike Water Temperature":
#       Tw = (0.2 / R) * (T2 - T1) + T2,  R in quarts per pound
#
# The 0.2 is malt's specific heat (about 0.4 BTU/lb/F) over the 2.0864 lb of
# water in a US quart; in litres per kilogram the quart folds out again and the
# coefficient is 0.4173, of which this module uses the published metric 0.41.
#
# Until T12 the module applied 0.41 to a ratio in **quarts per pound**, which
# is 2.09 times too much overshoot: Palmer's worked example below came back as
# 178.9 F instead of 165 F, 7.7 C too hot. These tests pin the answer to
# Palmer's number, so that cannot come back.
# --------------------------------------------------------------------------- #

_LITRES_PER_QUART = 0.946352946
_KILOGRAMS_PER_POUND = 0.45359237
_QUARTS_PER_POUND_IN_L_PER_KG = _LITRES_PER_QUART / _KILOGRAMS_PER_POUND


def _f_to_c(temp_f: float) -> float:
    return (temp_f - 32.0) * 5.0 / 9.0


def test_calculate_strike_water_matches_palmers_worked_example():
    """Palmer's own numbers, converted: 10 lb of grain at 70 F, 152 F target,
    1.25 quarts per pound.

    Palmer answers 152 + (0.2 / 1.25) * 82 = 165.1 F. In metric that is
    4.536 kg at 21.1 C, a 66.7 C target and 2.608 L/kg, and this function
    returns 73.83 C = 164.9 F. The 0.13 C gap is 0.41 against the exact
    0.4173 conversion of Palmer's constant -- a tenth of a degree, below the
    resolution of any mash thermometer, and the price of using the same
    constant as the frontend.
    """
    result = calculate_strike_water(
        grain_weight_kg=10.0 * _KILOGRAMS_PER_POUND,
        mash_temp_c=_f_to_c(152.0),
        grain_temp_c=_f_to_c(70.0),
        water_to_grain_ratio=1.25 * _QUARTS_PER_POUND_IN_L_PER_KG,
    )

    assert math.isclose(
        result["temperature_c"], _f_to_c(165.12), abs_tol=0.2
    )
    # 12.5 quarts, which is Palmer's volume for the same example.
    assert math.isclose(
        result["volume_l"], 12.5 * _LITRES_PER_QUART, rel_tol=1e-6
    )


def test_calculate_strike_water_no_longer_overshoots_by_a_quart_per_pound():
    """The regression for the bug T12 fixed.

    The old module answered Palmer's example with 178.9 F = 81.6 C, because it
    used the metric 0.41 against a ratio in quarts per pound. Anything near
    that number means the factor-of-2.09 error is back.
    """
    result = calculate_strike_water(
        grain_weight_kg=10.0 * _KILOGRAMS_PER_POUND,
        mash_temp_c=_f_to_c(152.0),
        grain_temp_c=_f_to_c(70.0),
        water_to_grain_ratio=1.25 * _QUARTS_PER_POUND_IN_L_PER_KG,
    )

    assert result["temperature_c"] < 75.0, (
        "strike temperature is back above what Palmer's example allows"
    )


def test_calculate_strike_water_realistic_metric_brew():
    """5 kg at 20 C, 67 C mash, 3 L/kg -- the shape of a typical brew day."""
    result = calculate_strike_water(
        grain_weight_kg=5.0,
        mash_temp_c=67.0,
        grain_temp_c=20.0,
        water_to_grain_ratio=3.0,
    )

    assert math.isclose(result["volume_l"], 15.0, rel_tol=1e-9)
    # 67 + (0.41 / 3) * 47
    assert math.isclose(result["temperature_c"], 73.4233, abs_tol=0.001)


def test_calculate_strike_water_thinner_mash_needs_less_overshoot():
    thick = calculate_strike_water(5.0, 67.0, 20.0, water_to_grain_ratio=2.0)
    thin = calculate_strike_water(5.0, 67.0, 20.0, water_to_grain_ratio=4.0)

    assert thin["temperature_c"] < thick["temperature_c"]
    assert thin["volume_l"] > thick["volume_l"]


def test_calculate_strike_water_default_ratio_is_metric():
    """The default is 3.0 L/kg since T12, where it was 1.25 quarts/lb."""
    result = calculate_strike_water(
        grain_weight_kg=5.0, mash_temp_c=67.0, grain_temp_c=20.0
    )

    assert math.isclose(result["volume_l"], 15.0, rel_tol=1e-9)


def test_calculate_strike_water_invalid_inputs():
    with pytest.raises(ValueError):
        calculate_strike_water(-10.0, 67.0, 20.0)


def test_calculate_strike_water_rejects_a_fahrenheit_mash_temperature():
    """152 is Fahrenheit nobody converted, and no mash reaches 152 C."""
    with pytest.raises(ValueError, match="Celsius"):
        calculate_strike_water(5.0, 152.0, 20.0)


def test_calculate_strike_water_accepts_grain_from_a_cold_garage():
    result = calculate_strike_water(5.0, 67.0, -2.0)

    assert result["temperature_c"] > 67.0


# Priming Sugar Calculator Tests


# --------------------------------------------------------------------------- #
# Residual CO2
#
# The polynomial 3.0378 - 0.050062*T + 0.00026555*T^2 takes **Fahrenheit**.
# Feeding it Celsius is the defect that made the Tools priming tab return a
# fifth of the right answer (#398), so these two anchors exist to pin the
# unit, not just the arithmetic: at 4 C the Celsius-fed version would return
# about 2.84 volumes and at 20 C about 2.14, neither of which is near the
# published value.
#
# Reference values: John Palmer, "How to Brew", chapter on priming and
# bottling (the ProMash residual-CO2 formula). Published tables give ~1.46-1.48
# volumes at 39.2 F and ~0.86 at 68 F.
# --------------------------------------------------------------------------- #


def test_residual_co2_at_4c_matches_published_table():
    # 4 C == 39.2 F
    assert math.isclose(residual_co2_volumes(4.0), 1.483, abs_tol=0.001)


def test_residual_co2_at_20c_matches_published_table():
    # 20 C == 68 F
    assert math.isclose(residual_co2_volumes(20.0), 0.861, abs_tol=0.001)


def test_residual_co2_falls_as_beer_warms():
    """Warm beer holds less CO2. Monotone across the whole accepted range."""
    temps = [-5.0, 0.0, 4.0, 10.0, 15.0, 20.0, 25.0, 30.0]
    residuals = [residual_co2_volumes(t) for t in temps]
    assert residuals == sorted(residuals, reverse=True)


def test_residual_co2_rejects_fahrenheit_sized_input():
    """A caller that still thinks in Fahrenheit must fail loudly."""
    with pytest.raises(ValueError):
        residual_co2_volumes(68.0)


# --------------------------------------------------------------------------- #
# Priming sugar
#
# Worked reference case (#368):
#
#   19 L, target 2.4 volumes, beer last at 20 C
#   residual 0.861 vol -> 1.539 volumes to add -> 57.3 g of CO2
#   sucrose  (0.5143 g CO2 per g) -> 111 g
#   dextrose monohydrate (0.4442) -> 129 g
#
# The 129 g is cross-checked against the textbook rule of thumb of about
# 4.5 oz of corn sugar for 5 gallons (129 g = 4.55 oz, 19 L = 5.02 gal).
# --------------------------------------------------------------------------- #


def test_calculate_priming_sugar_table_sugar_reference_case():
    result = calculate_priming_sugar(
        volume_l=19.0,
        carbonation_level=2.4,
        temp_c=20.0,
        sugar_type="table",
    )

    assert math.isclose(result["grams"], 111.0, abs_tol=1.0)
    assert math.isclose(result["residual_co2_volumes"], 0.861, abs_tol=0.001)
    assert math.isclose(result["co2_volumes_to_add"], 1.539, abs_tol=0.001)
    assert math.isclose(result["oz"], result["grams"] / 28.3495, rel_tol=1e-9)


def test_calculate_priming_sugar_corn_sugar_reference_case():
    result = calculate_priming_sugar(
        volume_l=19.0,
        carbonation_level=2.4,
        temp_c=20.0,
        sugar_type="corn",
    )

    assert math.isclose(result["grams"], 129.0, abs_tol=1.0)
    # The rule of thumb: about 4.5 oz of corn sugar for 5 gallons.
    assert math.isclose(result["oz"], 4.5, abs_tol=0.1)


def test_corn_sugar_takes_more_grams_than_table_sugar():
    """
    Replaces test_calculate_priming_sugar_corn_sugar, which asserted the
    opposite.

    Dextrose monohydrate carries a water of crystallisation that sucrose does
    not, so a gram of it yields less CO2 (0.4442 against 0.5143) and more
    grams are needed for the same carbonation. The old test asserted
    "corn sugar should require less than table sugar", which is physically
    false; replacing it was approved in the design note (decision 7.1) before this
    change was written.
    """
    table = calculate_priming_sugar(19.0, 2.4, 20.0, "table")
    corn = calculate_priming_sugar(19.0, 2.4, 20.0, "corn")

    assert corn["grams"] > table["grams"]


def test_priming_sugar_ordering_across_all_four_sugars():
    """Table < corn < DME and honey, in grams, for the same target."""
    grams = {
        sugar: calculate_priming_sugar(19.0, 2.4, 20.0, sugar)["grams"]
        for sugar in ("table", "corn", "dme", "honey")
    }

    assert grams["table"] < grams["corn"]
    assert grams["corn"] < grams["dme"]
    assert grams["corn"] < grams["honey"]


def test_priming_sugar_honey_matches_palmers_published_equivalence():
    """
    John Palmer, "Sweetness: Brewing Sugars & How To Use Them", Brew Your Own,
    https://byo.com/articles/sweetness-brewing-sugars-how-to-use-them/ :

        "(4 oz)(90%)(100%) = (X)(82%)(95%) ... it equals 4.62 oz. (131 g).
        So, priming with 4.62 oz. (131 g) of honey should give carbonation
        equal to priming with 4 oz. (113 g) of corn sugar."

    So honey takes 4.62 / 4.00 = 1.155 grams per gram of corn sugar. This is
    the pin for honey; the factor is not stoichiometry, because honey's
    fermentable fraction varies.
    """
    corn = calculate_priming_sugar(19.0, 2.4, 20.0, "corn")["grams"]
    honey = calculate_priming_sugar(19.0, 2.4, 20.0, "honey")["grams"]

    assert math.isclose(honey / corn, 4.62 / 4.00, rel_tol=1e-6)


def test_priming_sugar_dme_sits_inside_palmers_fermentability_range():
    """
    The same article gives extract fermentability as "varying from 60-85% ...
    A typical fermentability for extract is probably about 75%". We ship 75 %,
    which puts DME at 5.08 g/L/vol; the stated range spans 4.48 to 6.35. This
    test holds the shipped value to the published typical figure and documents
    that the number is a default rather than a constant.
    """
    table = calculate_priming_sugar(19.0, 2.4, 20.0, "table")["grams"]
    dme = calculate_priming_sugar(19.0, 2.4, 20.0, "dme")["grams"]

    # DME's fermentable extract is maltose, which has sucrose's CO2 yield, so
    # the gram ratio against table sugar is exactly 1 / fermentability.
    assert math.isclose(dme / table, 1 / 0.75, rel_tol=1e-6)


def test_priming_sugar_subtracts_residual_co2():
    """
    Cold beer holds more CO2, so it needs less sugar for the same target.

    Before #398 this function ignored residual CO2 entirely and both results
    here would have been identical -- and both 62 % too high.
    """
    from_cold = calculate_priming_sugar(19.0, 2.4, 4.0, "table")
    from_warm = calculate_priming_sugar(19.0, 2.4, 20.0, "table")

    assert from_cold["grams"] < from_warm["grams"]
    assert from_cold["residual_co2_volumes"] > from_warm["residual_co2_volumes"]


def test_priming_sugar_target_below_residual_returns_zero_not_negative():
    """
    Beer held at 4 C already carries 1.48 volumes, so a 1.0-volume target
    needs no sugar at all. The answer is zero grams, never a negative mass,
    and residual_co2_volumes is reported so a caller can say why.
    """
    result = calculate_priming_sugar(19.0, 1.0, 4.0, "table")

    assert result["grams"] == 0.0
    assert result["oz"] == 0.0
    assert result["co2_volumes_to_add"] == 0.0
    assert math.isclose(result["residual_co2_volumes"], 1.483, abs_tol=0.001)


def test_calculate_priming_sugar_invalid_type():
    with pytest.raises(ValueError):
        calculate_priming_sugar(19.0, 2.4, 20.0, "invalid")


def test_calculate_priming_sugar_rejects_fahrenheit_temperature():
    with pytest.raises(ValueError):
        calculate_priming_sugar(19.0, 2.4, 68.0, "table")


# --------------------------------------------------------------------------- #
# Priming, inverted
# --------------------------------------------------------------------------- #


def test_co2_volumes_from_priming_round_trips():
    """What the calculator asked for is what the brewer gets back."""
    for sugar in ("table", "corn", "dme", "honey"):
        grams = calculate_priming_sugar(19.0, 2.4, 20.0, sugar)["grams"]
        assert math.isclose(
            co2_volumes_from_priming(19.0, grams, 20.0, sugar),
            2.4,
            abs_tol=1e-9,
        )


def test_co2_volumes_from_priming_with_no_sugar_is_the_residual():
    assert math.isclose(
        co2_volumes_from_priming(19.0, 0.0, 20.0, "table"),
        residual_co2_volumes(20.0),
        abs_tol=1e-12,
    )


def test_co2_volumes_from_priming_matches_the_rule_of_thumb():
    """
    4 oz (113 g) of corn sugar into 5 US gallons (18.93 L) of beer that sat
    at 20 C: the textbook standard bottling charge. It should land near the
    2.2-2.4 volumes an ordinary ale is bottled at.
    """
    volumes = co2_volumes_from_priming(18.93, 113.0, 20.0, "corn")
    assert 2.2 < volumes < 2.4


# Yeast Starter Calculator Tests


def test_calculate_yeast_starter_baseline():
    result = calculate_yeast_starter(
        og=1.050,
        volume_l=20.0,
        yeast_age_months=2.0,
    )

    assert "cells_needed_billions" in result
    assert "packages" in result
    assert "starter_size_ml" in result
    assert result["cells_needed_billions"] > 0
    assert result["packages"] >= 1


def test_calculate_yeast_starter_published_ale_pitch_rate():
    """0.75 million cells per mL per degree Plato, the standard ale rate in
    White and Zainasheff, "Yeast" (Brewers Publications, 2010).

    20 L at 1.050 is 12.39 degP by the standard Plato/SG relation, so
    0.75 * 20 * 12.39 = 185.8 billion cells. In litres the rate is exact; the
    old version multiplied 5.283 gallons by 3.78541 to get there.
    """
    result = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=0.0
    )

    assert math.isclose(
        result["cells_needed_billions"], 185.78, abs_tol=0.01
    )


def test_calculate_yeast_starter_metric_matches_the_old_gallon_call():
    """20 L is 5.2834 gal; the old code's gallons * 3.78541 is the same litre."""
    metric = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=0.0
    )
    old_form_litres = (20.0 / 3.785411784) * 3.78541

    assert math.isclose(
        metric["cells_needed_billions"],
        0.75 * old_form_litres * PLATO_1050,
        rel_tol=1e-5,
    )


def test_yeast_starter_plato_is_the_standard_relation():
    """#542: the Plato is ``unit_conversions.sg_to_plato``, the inverse of the
    relation the iSpindel readings use, not gravity points / 4.

    1.060 is 14.74 degP (the ASBC table), where points / 4 said 15.0.
    """
    result = calculate_yeast_starter(og=1.060, volume_l=20.0, yeast_age_months=0)
    assert result["gravity_plato"] == pytest.approx(14.738, abs=0.001)
    assert plato_to_sg(result["gravity_plato"]) == pytest.approx(1.060, abs=1e-9)


def test_yeast_starter_worked_example_one_fresh_pack():
    """#542's worked example: 20 L at 1.060, ale rate, one fresh pack.

    14.738 degP * 0.75 * 20 L = 221.07 billion cells. A fresh pack holds 100
    billion, so pitched straight that is 3 packs; or one pack and a starter
    that grows the other 121.07 billion at 1 L per 100 billion: 1211 mL.
    It used to be 1000 mL whatever the batch.
    """
    result = calculate_yeast_starter(og=1.060, volume_l=20.0, yeast_age_months=0)
    assert result["cells_needed_billions"] == pytest.approx(221.07, abs=0.01)
    assert result["packages"] == 3
    assert result["starter_size_ml"] == 1211


def test_yeast_starter_grows_with_the_shortfall():
    """A lager pitch needs twice the cells, so a much bigger starter."""
    ale = calculate_yeast_starter(og=1.050, volume_l=20.0, yeast_age_months=0)
    lager = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=0, pitch_rate=1.5
    )
    # 371.56 - 100 = 271.56 billion to grow.
    assert lager["starter_size_ml"] == 2716
    assert lager["starter_size_ml"] > ale["starter_size_ml"]


def test_yeast_starter_older_yeast_needs_a_bigger_starter():
    """Two months at -20 %/month: a pack holds 60 billion, so 125.78 to grow."""
    fresh = calculate_yeast_starter(og=1.050, volume_l=20.0, yeast_age_months=0)
    aged = calculate_yeast_starter(og=1.050, volume_l=20.0, yeast_age_months=2)
    assert aged["starter_size_ml"] == 1258
    assert aged["starter_size_ml"] > fresh["starter_size_ml"]


def test_yeast_starter_is_at_least_a_litre_when_one_is_needed():
    """85.78 billion short is 858 mL by the rule; a litre is the smallest."""
    result = calculate_yeast_starter(og=1.050, volume_l=20.0, yeast_age_months=0)
    assert result["starter_size_ml"] == 1000


def test_yeast_starter_is_zero_when_one_pack_is_enough():
    """10 L at 1.040 needs 74.9 billion cells: one fresh pack, no starter."""
    result = calculate_yeast_starter(og=1.040, volume_l=10.0, yeast_age_months=0)
    assert result["packages"] == 1
    assert result["starter_size_ml"] == 0


def test_yeast_starter_package_size_defaults_to_100_billion():
    """Leaving the package size out is the 100 billion the module assumed."""
    for age in (0, 1, 2, 5):
        assert calculate_yeast_starter(
            og=1.060, volume_l=20.0, yeast_age_months=age
        ) == calculate_yeast_starter(
            og=1.060, volume_l=20.0, yeast_age_months=age, cells_per_package=100
        )


def test_yeast_starter_with_a_200_billion_pack():
    """221.07 billion from 200 billion packs: two straight, or one and a
    starter for the other 21.07 billion -- 211 mL by the rule, so 1 L."""
    result = calculate_yeast_starter(
        og=1.060, volume_l=20.0, yeast_age_months=0, cells_per_package=200
    )
    assert result["packages"] == 2
    assert result["starter_size_ml"] == 1000


def test_yeast_starter_ages_the_package_it_is_given():
    """Two months at -20 %/month: a 200 billion pack holds 120 billion, so
    185.78 billion is 65.78 to grow (1 L floor) and two packs straight."""
    result = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=2, cells_per_package=200
    )
    assert result["packages"] == 2
    assert result["starter_size_ml"] == 1000
    # Five months is the 20 % floor: 40 billion, 145.78 to grow.
    old = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=5, cells_per_package=200
    )
    assert (old["packages"], old["starter_size_ml"]) == (5, 1458)


def test_yeast_starter_refuses_an_empty_package():
    with pytest.raises(ValueError, match="cells_per_package"):
        calculate_yeast_starter(1.050, 20.0, 0, cells_per_package=0)


def test_yeast_starter_refuses_a_gravity_of_water():
    """1.000 has no extract to pitch for; it used to answer 0 packages."""
    with pytest.raises(ValueError, match="og must be greater than 1.0"):
        calculate_yeast_starter(og=1.000, volume_l=20.0, yeast_age_months=0)


def test_calculate_yeast_starter_fresh_yeast():
    result = calculate_yeast_starter(
        og=1.050,
        volume_l=20.0,
        yeast_age_months=0.0,
    )

    # Fresh yeast should require fewer packages
    assert result["packages"] >= 1


def test_calculate_yeast_starter_custom_cell_count():
    result = calculate_yeast_starter(
        og=1.050,
        volume_l=20.0,
        yeast_age_months=0.0,
        target_cell_count=200.0,
    )

    assert math.isclose(result["cells_needed_billions"], 200.0, rel_tol=1e-4)


# Dilution Calculator Tests


def test_calculate_dilution_baseline():
    result = calculate_dilution(
        current_og=1.060,
        current_volume_l=20.0,
        target_og=1.050,
    )

    assert "water_to_add_l" in result
    assert "final_volume_l" in result
    assert result["water_to_add_l"] > 0
    assert result["final_volume_l"] > 20.0


def test_calculate_dilution_published_worked_example():
    """C1*V1 = C2*V2 on gravity points, which is unit-agnostic.

    20 L of 1.060 wort has 60 * 20 = 1200 gravity-point-litres. Diluting to
    1.050 needs 1200 / 50 = 24 L, so 4 L of water. Palmer, "How to Brew",
    chapter 21, states the same relation for correcting a too-high gravity.
    """
    result = calculate_dilution(
        current_og=1.060, current_volume_l=20.0, target_og=1.050
    )

    assert math.isclose(result["final_volume_l"], 24.0, abs_tol=1e-9)
    assert math.isclose(result["water_to_add_l"], 4.0, abs_tol=1e-9)


def test_calculate_dilution_refuses_a_target_of_water():
    """1.000 has no gravity points; this used to be a ZeroDivisionError."""
    with pytest.raises(ValueError, match="target_og"):
        calculate_dilution(1.060, 20.0, 1.000)


def test_calculate_yeast_starter_pitch_rate():
    """0.75 M cells/mL/degP for ales, 1.5 for lagers (White & Zainasheff)."""
    ale = calculate_yeast_starter(og=1.050, volume_l=20.0, yeast_age_months=0)
    lager = calculate_yeast_starter(
        og=1.050, volume_l=20.0, yeast_age_months=0, pitch_rate=1.5
    )
    assert ale["cells_needed_billions"] == pytest.approx(0.75 * 20 * PLATO_1050)
    assert lager["cells_needed_billions"] == pytest.approx(1.5 * 20 * PLATO_1050)
    with pytest.raises(ValueError):
        calculate_yeast_starter(1.050, 20.0, 0, pitch_rate=0)


def test_calculate_dilution_no_dilution_needed():
    result = calculate_dilution(
        current_og=1.050,
        current_volume_l=20.0,
        target_og=1.060,
    )

    assert result["water_to_add_l"] == 0.0
    assert result["final_volume_l"] == 20.0


def test_calculate_dilution_gravity_conservation():
    # Test that gravity * volume is conserved
    current_og = 1.060
    current_volume = 20.0
    target_og = 1.050

    result = calculate_dilution(current_og, current_volume, target_og)

    current_points = (current_og - 1) * 1000
    target_points = (target_og - 1) * 1000

    # Points before = points after
    points_before = current_points * current_volume
    points_after = target_points * result["final_volume_l"]

    assert math.isclose(points_before, points_after, rel_tol=1e-3)


# Carbonation Calculator Tests


# --------------------------------------------------------------------------- #
# Equilibrium pressure
#
# PRIMARY SOURCE for the anchors below -- read off the printed chart itself,
# not computed from this fit or from any other:
#
#   "Solubility of Carbon Dioxide in Beer - Pressure-Temperature
#   Relationships". Results expressed as volumes CO2 (0 C, 760 mm) per volume
#   beer. Conversion scale, specific gravity of beer 1.015. Data taken from
#   "Methods of Analysis", American Society of Brewing Chemists, 5th edition,
#   1949. Copies available from Zahm & Nagel Co., Inc., 210 Vermont Street,
#   Holland, NY 14080, USA.
#
# _ASBC_CHART holds five of its temperature rows. Each row is a list of
# volumes of CO2, one per gauge pressure, starting at _ASBC_FIRST_PSI = 5 psi
# and stepping by 1 psi. 88 cells in all.
#
# These rows are the reason the tests do not rest on an agreement between two
# fits: the chart is the thing both fits are approximations of.
# --------------------------------------------------------------------------- #

_ASBC_FIRST_PSI = 5

_ASBC_CHART = {
    37: [1.94, 2.04, 2.14, 2.24, 2.33, 2.42, 2.52, 2.62,
         2.71, 2.80, 2.90, 3.00, 3.09, 3.18, 3.27],
    38: [1.90, 2.00, 2.10, 2.20, 2.29, 2.38, 2.48, 2.57,
         2.66, 2.75, 2.85, 2.94, 3.03, 3.12, 3.21],
    40: [1.83, 1.92, 2.01, 2.10, 2.20, 2.30, 2.39, 2.47, 2.56,
         2.65, 2.75, 2.84, 2.93, 3.01, 3.10, 3.19, 3.28],
    45: [1.66, 1.75, 1.84, 1.91, 2.00, 2.08, 2.17, 2.26, 2.34, 2.42,
         2.51, 2.60, 2.69, 2.77, 2.86, 2.94, 3.02, 3.11, 3.19],
    50: [1.50, 1.59, 1.66, 1.74, 1.82, 1.90, 1.98, 2.06, 2.14, 2.21, 2.30,
         2.38, 2.46, 2.54, 2.62, 2.70, 2.78, 2.86, 2.94, 3.02, 3.10, 3.17],
}


def _fahrenheit_to_celsius(temp_f):
    return (temp_f - 32.0) * 5.0 / 9.0


def _asbc_cells():
    """Yield (temp_f, psi, volumes) for every cell of the chart above."""
    for temp_f, volumes in _ASBC_CHART.items():
        for index, value in enumerate(volumes):
            yield temp_f, _ASBC_FIRST_PSI + index, value


def test_asbc_chart_transcription_is_the_expected_size():
    """Guards the transcription itself: 88 cells across five rows."""
    assert len(list(_asbc_cells())) == 88


def test_calculate_carbonation_matches_the_asbc_chart():
    """
    The forward fit against all 88 chart cells.

    Two things are asserted, and the second is the one that catches the
    missing V^2 term. The error is small (within 0.4 psi), and it *changes
    sign* across the chart -- which is what a least-squares fit to that chart
    must do. The truncated fit this replaced reads high at every single cell
    (the next test), which is the signature of a dropped term rather than of
    fitting error.
    """
    errors = [
        calculate_carbonation(_fahrenheit_to_celsius(temp_f), volumes)["psi"]
        - psi
        for temp_f, psi, volumes in _asbc_cells()
    ]

    assert max(abs(e) for e in errors) < 0.4
    assert sum(abs(e) for e in errors) / len(errors) < 0.1
    assert min(errors) < 0 < max(errors)


def test_truncated_fit_reads_high_at_every_chart_cell():
    """
    The bug in #397, stated as a property of the old formula rather than of
    one sample point.

    Before the fix this module computed `a + b*V` and dropped the
    `- 0.0684226*V^2` term. Against the chart that form is high at all 88
    cells, by +0.07 to +0.73 psi. This test recreates the old formula and
    pins that one-sided bias, so that if anyone ever drops the term again the
    difference between the two is already measured here.
    """
    high_everywhere = []
    for temp_f, psi, volumes in _asbc_cells():
        truncated = calculate_carbonation(
            _fahrenheit_to_celsius(temp_f), volumes
        )["psi"] + 0.0684226 * volumes * volumes
        high_everywhere.append(truncated - psi)

    assert min(high_everywhere) > 0.0
    assert math.isclose(min(high_everywhere), 0.073, abs_tol=0.01)
    assert math.isclose(max(high_everywhere), 0.730, abs_tol=0.01)


def test_calculate_carbonation_cold_keg_is_not_zero():
    """
    38 F (3.33 C) at 2.5 volumes -- the most common force-carbonation
    question there is -- returned 0.0 psi before #397, because the function
    subtracted residual CO2 computed from a Fahrenheit polynomial fed
    Celsius and then bailed out when the subtraction went negative.

    The ASBC chart puts 2.5 volumes at 38 F between 11 and 12 psi
    (11 psi -> 2.48, 12 psi -> 2.57).
    """
    result = calculate_carbonation(_fahrenheit_to_celsius(38.0), 2.5)

    assert 11.0 < result["psi"] < 12.0


def test_calculate_carbonation_does_not_subtract_residual_co2():
    """
    Equilibrium pressure holds the *total* carbonation in solution, so the
    CO2 already dissolved is part of what the pressure holds, not something
    to deduct first. A regression test for the double-count: at 4 C the
    residual is 1.48 volumes, so a function that subtracted it would answer a
    2.4-volume target as if it were a 0.92-volume one -- which is a negative
    gauge pressure, not 10.8 psi.
    """
    result = calculate_carbonation(4.0, 2.4)
    as_if_residual_subtracted = calculate_carbonation(
        4.0, 2.4 - residual_co2_volumes(4.0)
    )

    assert math.isclose(result["psi"], 10.79, abs_tol=0.01)
    assert as_if_residual_subtracted["psi"] < 0


def test_calculate_carbonation_higher_temp():
    cold_result = calculate_carbonation(_fahrenheit_to_celsius(38.0), 2.5)
    warm_result = calculate_carbonation(_fahrenheit_to_celsius(68.0), 2.5)

    # Higher temp requires higher pressure for same CO2 volumes
    assert warm_result["psi"] > cold_result["psi"]
    # ...and with real numbers, not just an ordering that 0.0 would satisfy.
    assert math.isclose(cold_result["psi"], 11.25, abs_tol=0.01)
    assert math.isclose(warm_result["psi"], 27.65, abs_tol=0.01)


def test_calculate_carbonation_bar_conversion():
    result = calculate_carbonation(_fahrenheit_to_celsius(38.0), 2.5)

    # Verify PSI to bar conversion (1 PSI = 0.0689476 bar)
    assert math.isclose(result["bar"], result["psi"] * 0.0689476, rel_tol=1e-4)


@pytest.mark.parametrize(
    "volumes, temp_c, psi, bar",
    [
        # The cold-keg settings the conditioning page's carbonation guide
        # names most often, in psi gauge and in bar.
        (2.5, 3.0, 10.9, 0.75),
        (2.4, 4.0, 10.8, 0.74),
        (2.5, 2.0, 10.0, 0.69),
    ],
)
def test_calculate_carbonation_cold_keg_settings(volumes, temp_c, psi, bar):
    """Pressure to set for a target at a keg temperature, as the guide words
    it: psi to one decimal, bar to two."""
    result = calculate_carbonation(temp_c, volumes)
    assert round(result["psi"], 1) == psi
    assert round(result["bar"], 2) == bar


def test_calculate_carbonation_rejects_fahrenheit_temperature():
    """A Fahrenheit value in the Celsius field is refused, not read as Celsius.

    68 is an ordinary cellar temperature in Fahrenheit (20 C) and an
    impossible one in Celsius, so it lands outside the window
    ``_coerce_temperature_c`` accepts. Corrected in review: the docstring
    said "38 F" while the call has always passed 68.0, which made the test
    look like it was checking a different value than it is.
    """
    with pytest.raises(ValueError):
        calculate_carbonation(68.0, 2.5)


def _henrys_law_psi(temp_f, volumes):
    """
    An independent formulation, solved for pressure:

        V = (P + 14.695) * (0.01821 + 0.09011 * exp(-(T - 32) / 43.11))
            - 0.003342

    Kept as a second opinion on the regression, not as a source. It is a
    different functional form fitted to the same physics, so where the two
    agree neither is likely to be carrying an algebra mistake.
    """
    k = 0.01821 + 0.09011 * math.exp(-(temp_f - 32.0) / 43.11)
    return (volumes + 0.003342) / k - 14.695


def test_regression_agrees_with_henrys_law_form_over_the_cold_keg_range():
    """
    37-43 F and 2.4-3.9 volumes, within 0.1 psi.

    The design note proposed this over 37-50 F. That is not true:
    measured, the two diverge to 0.61 psi at 50 F / 3.9 volumes, because the
    note's own sample table sat almost entirely at 37-39 F. The honest
    envelope is 0.0997 psi over the corner asserted here (worst case at
    38.7 F / 3.39 volumes) and 0.65 psi over the wider rectangle, which the
    next test pins.
    """
    worst = 0.0
    temp_f = 37.0
    while temp_f <= 43.0001:
        volumes = 2.4
        while volumes <= 3.9001:
            gap = abs(
                calculate_carbonation(
                    _fahrenheit_to_celsius(temp_f), volumes
                )["psi"]
                - _henrys_law_psi(temp_f, volumes)
            )
            worst = max(worst, gap)
            volumes += 0.05
        temp_f += 0.5

    assert worst < 0.1


def test_regression_stays_close_to_henrys_law_form_over_the_wider_range():
    """37-50 F and 2.4-3.9 volumes: looser, but still far tighter than the
    0.39-1.13 psi by which the truncated fit missed both."""
    worst = 0.0
    temp_f = 37.0
    while temp_f <= 50.0001:
        volumes = 2.4
        while volumes <= 3.9001:
            gap = abs(
                calculate_carbonation(
                    _fahrenheit_to_celsius(temp_f), volumes
                )["psi"]
                - _henrys_law_psi(temp_f, volumes)
            )
            worst = max(worst, gap)
            volumes += 0.05
        temp_f += 0.5

    assert worst < 0.65


# --------------------------------------------------------------------------- #
# Equilibrium pressure, inverted
# --------------------------------------------------------------------------- #


def test_co2_volumes_from_pressure_round_trips_exactly():
    """
    Forward then back, to four decimals, at the four cases named in the
    design note.
    """
    for temp_c, volumes in ((3.0, 2.4), (4.0, 2.5), (10.0, 3.0), (2.0, 3.9)):
        psi = calculate_carbonation(temp_c, volumes)["psi"]
        assert math.isclose(
            co2_volumes_from_pressure(psi, temp_c), volumes, abs_tol=1e-4
        )


def test_co2_volumes_from_pressure_matches_the_asbc_chart():
    """The inverse, against all 88 cells, in volumes."""
    errors = [
        co2_volumes_from_pressure(psi, _fahrenheit_to_celsius(temp_f))
        - volumes
        for temp_f, psi, volumes in _asbc_cells()
    ]

    assert max(abs(e) for e in errors) < 0.04


def test_naive_linear_inverse_reads_low_at_every_chart_cell():
    """
    `(psi - a) / b` is the inverse of the *truncated* fit, and it is the
    obvious wrong way to invert this. It reads low at all 88 chart cells, by
    0.006 to 0.057 volumes -- another one-sided bias, and the mirror image of
    the forward error.
    """
    low_everywhere = []
    for temp_f, psi, volumes in _asbc_cells():
        a = -16.6999 - 0.0101059 * temp_f + 0.00116512 * temp_f * temp_f
        b = 0.173354 * temp_f + 4.24267
        low_everywhere.append((psi - a) / b - volumes)

    assert max(low_everywhere) < 0.0
    assert math.isclose(max(low_everywhere), -0.006, abs_tol=0.005)
    assert math.isclose(min(low_everywhere), -0.057, abs_tol=0.005)


def test_co2_volumes_from_pressure_identifies_the_brewfather_keg_pressures():
    """
    The live database holds three distinct `carbonation.force` values on 26
    imported batches. Reading them as psi at a 4 C keg temperature puts them
    on coherent brewing numbers, and 10.8 psi -- 22 of the 26 rows -- lands
    on exactly 2.40 volumes, Brewfather's default carbonation target. That is
    what identifies the unit as psi, and T7b1's backfill depends on it.
    """
    assert math.isclose(
        co2_volumes_from_pressure(10.8, 4.0), 2.40, abs_tol=0.005
    )
    assert math.isclose(
        co2_volumes_from_pressure(15.1, 4.0), 2.80, abs_tol=0.005
    )
    assert math.isclose(
        co2_volumes_from_pressure(26.1, 4.0), 3.84, abs_tol=0.005
    )


def test_co2_volumes_from_pressure_takes_the_physical_root():
    """
    The quadratic has two roots. The parabola's vertex sits above 76 volumes
    at every keg temperature, so the physical answer is always the lower,
    monotonically increasing branch -- the minus root. If the plus root were
    taken, the answers here would be in the seventies.
    """
    for temp_c in (0.0, 4.0, 10.0):
        assert co2_volumes_from_pressure(12.0, temp_c) < 5.0

    # Monotone in pressure, which only the lower branch is.
    volumes = [co2_volumes_from_pressure(p, 4.0) for p in range(5, 31)]
    assert volumes == sorted(volumes)


# Water chemistry and mash pH moved to modules/mash_ph.py (#429); their tests
# are in tests/test_modules/test_mash_ph.py.
