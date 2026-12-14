"""The recipe's figures re-worked from what was measured (``modules/as_brewed``)."""

import pytest

from modules.as_brewed import derive_as_brewed, volume_ratio
from modules.colour import grist_colour_srm, srm_to_ebc

RECIPE = dict(recipe_og=1.050, recipe_fg=1.010, recipe_ibu=40.0, batch_size_l=23.0)
BILL = [(5.0, 3.0), (0.3, 60.0)]


def figures(result):
    return {row["key"]: row for row in result["figures"]}


def test_nothing_measured_is_nothing_expected():
    rows = figures(derive_as_brewed(measured_og=None, **RECIPE))
    for key in ("og", "fg", "abv", "attenuation", "ibu", "colour", "bu_gu"):
        assert rows[key]["value"] is None
        assert rows[key]["status"] == "not_recorded"
    # The recipe's own figures still stand beside the gaps.
    assert rows["og"]["planned"] == 1.050
    assert rows["abv"]["planned"] == pytest.approx(5.25, abs=0.06)


def test_the_fg_follows_the_measured_og_at_the_recipes_attenuation():
    rows = figures(derive_as_brewed(measured_og=1.060, **RECIPE))
    # 80 % apparent attenuation of 60 points leaves 12.
    assert rows["fg"]["value"] == 1.012
    assert rows["fg"]["status"] == "expected"
    assert rows["abv"]["value"] == pytest.approx(48 * 0.13125, abs=0.05)
    assert rows["abv"]["status"] == "expected"
    assert rows["attenuation"]["value"] == 80


def test_a_measured_fg_and_abv_win():
    rows = figures(derive_as_brewed(
        measured_og=1.060, measured_fg=1.015, measured_abv=5.8, **RECIPE))
    assert rows["fg"] == {**rows["fg"], "value": 1.015, "status": "measured"}
    assert rows["abv"]["value"] == 5.8
    assert rows["abv"]["status"] == "measured"
    assert rows["attenuation"]["status"] == "measured"


def test_a_measured_abv_without_an_fg_is_measured_and_implies_the_fg():
    # Batch 2's shape: OG 1.053 and 5.6 % recorded, no FG.
    rows = figures(derive_as_brewed(measured_og=1.053, measured_abv=5.6, **RECIPE))
    assert rows["abv"]["value"] == 5.6
    assert rows["abv"]["status"] == "measured"
    assert rows["fg"]["value"] == pytest.approx(1.053 - 5.6 / 131.25, abs=0.0006)
    assert rows["fg"]["status"] == "measured"
    assert rows["fg"]["note"] == "From the measured OG and ABV."
    assert rows["attenuation"]["status"] == "measured"


def test_a_measured_fg_without_a_stored_abv_derives_it():
    rows = figures(derive_as_brewed(measured_og=1.060, measured_fg=1.015, **RECIPE))
    assert rows["abv"]["value"] == pytest.approx(45 * 0.13125, abs=0.05)
    assert rows["abv"]["status"] == "measured"


def test_less_wort_than_planned_is_more_bitter():
    rows = figures(derive_as_brewed(
        measured_og=1.050, fermenter_l=20.0, **RECIPE))
    assert rows["ibu"]["value"] == pytest.approx(40 * 23 / 20, abs=0.5)
    assert rows["ibu"]["planned"] == 40


def test_a_higher_og_lowers_utilisation():
    rows = figures(derive_as_brewed(measured_og=1.060, fermenter_l=23.0, **RECIPE))
    assert rows["ibu"]["value"] == pytest.approx(40 * 0.000125 ** 0.010, abs=0.5)
    assert rows["ibu"]["value"] < 40


def test_post_boil_volume_is_used_when_the_trub_loss_is_known():
    ratio, basis = volume_ratio(post_boil_l=25.0, fermenter_l=21.0,
                                batch_size_l=23.0, trub_chiller_loss_l=2.0)
    assert basis == "post_boil"
    assert ratio == pytest.approx(1.0)
    # A trub loss of 0 is the import's "never measured", not a measurement.
    ratio, basis = volume_ratio(post_boil_l=25.0, fermenter_l=21.0,
                                batch_size_l=23.0, trub_chiller_loss_l=0)
    assert basis == "fermenter"
    assert ratio == pytest.approx(23 / 21)


def test_no_volume_scales_the_bitterness_by_the_og_alone():
    result = derive_as_brewed(measured_og=1.050, **RECIPE)
    rows = figures(result)
    assert result["basis"] is None
    assert rows["ibu"]["value"] == 40
    assert "OG only" in rows["ibu"]["note"]


def test_colour_is_the_same_grain_in_the_volume_made():
    rows = figures(derive_as_brewed(
        measured_og=1.050, fermenter_l=20.0, grain_bill=BILL, **RECIPE))
    assert rows["colour"]["planned"] == round(srm_to_ebc(grist_colour_srm(BILL, 23.0)))
    assert rows["colour"]["value"] == round(srm_to_ebc(grist_colour_srm(BILL, 20.0)))
    assert rows["colour"]["value"] > rows["colour"]["planned"]


def test_colour_needs_a_volume_to_compare():
    rows = figures(derive_as_brewed(measured_og=1.050, grain_bill=BILL, **RECIPE))
    assert rows["colour"]["value"] is None
    assert rows["colour"]["planned"] is not None


def test_bu_gu_is_bitterness_over_gravity_points():
    rows = figures(derive_as_brewed(measured_og=1.050, fermenter_l=23.0, **RECIPE))
    assert rows["bu_gu"]["value"] == pytest.approx(0.8, abs=0.01)
    assert rows["bu_gu"]["planned"] == pytest.approx(0.8, abs=0.01)


@pytest.mark.parametrize("og", [0.998, 1.0, 1.5, "x", -1])
def test_a_gravity_that_is_not_one_is_not_recorded(og):
    rows = figures(derive_as_brewed(measured_og=og, **RECIPE))
    assert rows["og"]["status"] == "not_recorded"
    assert rows["abv"]["value"] is None
