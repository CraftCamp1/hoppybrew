"""Where the liquid went, part by part: the losses the brewer named (#457, round 6).

The owner's list, from the issue: "hoses, the bottom sludge of the fermenter,
evaporation, chiller and occasional spills, when taking out the mash basket".
The four volumes of 0082 give one loss per step; three optional measurements
(0094) split those steps into the parts he named:

- **left in the kettle** after the transfer splits trub from chiller and hoses;
- **left in the fermenter** after packaging splits the sludge from the
  transfer;
- a **spill**, with the step it happened at, is taken out of that step -- so a
  boil-over is not evaporation and a dropped mash basket is not grain
  absorption, and neither lands in the equipment profile's averages.

Plus the **pre-boil gravity**: the mash efficiency measured in the kettle,
before the boil, rather than worked back from the OG.

Every example below is worked through by hand in its docstring.
"""

import pytest

from modules.brew_losses import (
    INCONSISTENT,
    NOT_RECORDED,
    RECORDED,
    Fermentable,
    derive_brew_losses,
    equipment_averages,
)

PALE = Fermentable(amount_kg=5.0, potential=1.0368, yield_pct=80, kind="Grain")
# 5 kg x 36.8 points x 8.3454 = 1535.55 points x L at 100 %.
GRAIN_POINTS = 5.0 * 36.8 * 8.3454

# A whole brew day, every box filled in.
#
#   water in        36.0 L   (0.5 L spilled lifting the mash basket)
#   pre-boil        29.5 L   at 1.046
#   post-boil       25.5 L   after 60 min
#   left in kettle   1.5 L
#   fermenter       23.0 L   at OG 1.052
#   left in ferm.    1.4 L
#   packaged        21.0 L
OWNER_DAY = dict(
    water_in_l=36.0,
    pre_boil_l=29.5,
    post_boil_l=25.5,
    fermenter_l=23.0,
    packaged_l=21.0,
    boil_minutes=60,
    kettle_left_l=1.5,
    fermenter_left_l=1.4,
    spilled_l=0.5,
    spilled_step="mash",
    pre_boil_gravity=1.046,
    measured_og=1.052,
    grain_bill=[PALE],
    mashed_kg=5.0,
)


def steps(result):
    return {step["key"]: step for step in result["steps"]}


def parts(step):
    return {part["key"]: part for part in step["parts"]}


# --------------------------------------------------------------------------
# each step, split into what it is made of
# --------------------------------------------------------------------------


def test_a_spill_on_the_mash_is_taken_out_of_grain_absorption():
    """Mash: 36.0 - 29.5 = 6.5 L lost, 0.5 L of it spilled -> 6.0 L absorbed.

    The per-kg figure the planner reads is the 6.0 L over 5 kg = 1.2 L/kg,
    not 6.5 / 5 = 1.3: the spill was an accident, not the grain.
    """
    mash = steps(derive_brew_losses(**OWNER_DAY))["mash"]

    assert mash["loss_l"] == 6.5
    assert mash["spilled_l"] == 0.5
    assert mash["gear_loss_l"] == 6.0
    assert mash["rate_l_per_kg"] == pytest.approx(1.2)
    split = parts(mash)
    assert list(split) == ["spilled", "rest"]
    assert split["spilled"]["loss_l"] == 0.5
    assert split["rest"]["loss_l"] == 6.0
    assert split["rest"]["label"] == "Grain absorption and mash tun deadspace"
    assert all(p["status"] == RECORDED for p in split.values())


def test_left_in_the_kettle_splits_trub_from_chiller_and_hoses():
    """Kettle: 25.5 - 23.0 = 2.5 L; 1.5 L stayed in the kettle -> 1.0 L in
    the chiller and hoses. Shares are of the post-boil volume: 1.5 / 25.5 =
    5.9 %, 1.0 / 25.5 = 3.9 %."""
    kettle = steps(derive_brew_losses(**OWNER_DAY))["kettle"]

    split = parts(kettle)
    assert list(split) == ["kettle_left", "rest"]
    assert split["kettle_left"]["loss_l"] == 1.5
    assert split["kettle_left"]["loss_pct"] == pytest.approx(5.9)
    assert split["rest"]["loss_l"] == 1.0
    assert split["rest"]["loss_pct"] == pytest.approx(3.9)
    assert split["rest"]["label"] == "Chiller, hoses and transfer"
    # No spill on this step, so the gear lost all of it.
    assert kettle["spilled_l"] is None
    assert kettle["gear_loss_l"] == 2.5


def test_left_in_the_fermenter_splits_the_sludge_from_the_transfer():
    """Ferment: 23.0 - 21.0 = 2.0 L; 1.4 L of sludge -> 0.6 L in the hoses."""
    ferment = steps(derive_brew_losses(**OWNER_DAY))["ferment"]

    split = parts(ferment)
    assert split["fermenter_left"]["loss_l"] == 1.4
    assert split["rest"]["loss_l"] == 0.6
    assert split["rest"]["label"] == "Hoses and transfer to packaging"


def test_without_the_split_a_step_is_one_part_with_its_old_label():
    """Nothing extra measured: one part, the whole loss, named as before."""
    plain = steps(derive_brew_losses(post_boil_l=25.5, fermenter_l=23.0))["kettle"]

    assert [(p["key"], p["loss_l"], p["label"]) for p in plain["parts"]] == [
        ("rest", 2.5, "Trub, chiller and hoses")
    ]


def test_a_boil_over_is_not_evaporation():
    """Boil: 29.5 - 25.5 = 4.0 L, of which 0.8 L boiled over -> 3.2 L
    evaporated, 3.2 L/h over the hour and 3.2 / 29.5 = 10.8 %/h."""
    boil = steps(
        derive_brew_losses(
            pre_boil_l=29.5, post_boil_l=25.5, boil_minutes=60,
            spilled_l=0.8, spilled_step="boil",
        )
    )["boil"]

    assert boil["loss_l"] == 4.0
    assert boil["gear_loss_l"] == pytest.approx(3.2)
    assert boil["rate_l_per_h"] == pytest.approx(3.2)
    assert boil["rate_pct_per_h"] == pytest.approx(10.8)
    assert parts(boil)["spilled"]["label"] == "Boil-over"


def test_parts_bigger_than_the_loss_are_inconsistent_not_a_negative_rest():
    """2.5 L lost between post-boil and fermenter, but 3.0 L said to be left
    in the kettle: one of the numbers is off by at least 0.5 L."""
    kettle = steps(
        derive_brew_losses(post_boil_l=25.5, fermenter_l=23.0, kettle_left_l=3.0)
    )["kettle"]

    rest = parts(kettle)["rest"]
    assert rest["status"] == INCONSISTENT
    assert rest["loss_l"] is None
    assert rest["excess_l"] == 0.5
    # The measured part is still shown as measured.
    assert parts(kettle)["kettle_left"]["loss_l"] == 3.0
    assert kettle["gear_loss_l"] == 2.5


def test_a_spill_on_an_unrecorded_step_still_has_its_litres():
    """The spill is a measurement of its own: it does not need the volumes."""
    mash = steps(derive_brew_losses(spilled_l=0.5, spilled_step="mash"))["mash"]

    assert mash["status"] == NOT_RECORDED
    assert mash["spilled_l"] == 0.5
    assert mash["parts"] == []


def test_a_spill_without_a_step_is_taken_as_the_mash():
    """The owner's usual spill is lifting the mash basket."""
    mash = steps(derive_brew_losses(water_in_l=36.0, pre_boil_l=29.5, spilled_l=0.5))["mash"]

    assert mash["spilled_l"] == 0.5


# --------------------------------------------------------------------------
# where the liquid went, from the water in to the keg
# --------------------------------------------------------------------------


def test_where_it_went_accounts_for_every_litre_of_the_water_in():
    """36.0 L in, 21.0 L packaged (58.3 %). The 15.0 L between, as shares of
    the 36.0 L water in:

        spilled                 0.5 L   1.4 %
        grain + deadspace       6.0 L  16.7 %
        evaporation             4.0 L  11.1 %
        left in kettle          1.5 L   4.2 %
        chiller and hoses       1.0 L   2.8 %
        left in fermenter       1.4 L   3.9 %
        transfer to packaging   0.6 L   1.7 %
    """
    went = derive_brew_losses(**OWNER_DAY)["where_it_went"]

    assert went["status"] == RECORDED
    assert went["start"] == {"volume": "water_in", "litres": 36.0}
    assert went["end"] == {"volume": "packaged", "litres": 21.0, "pct": 58.3}
    rows = [(r["key"], r["litres"], r["pct"]) for r in went["rows"]]
    assert rows == [
        ("mash.spilled", 0.5, 1.4),
        ("mash.rest", 6.0, 16.7),
        ("boil.rest", 4.0, 11.1),
        ("kettle.kettle_left", 1.5, 4.2),
        ("kettle.rest", 1.0, 2.8),
        ("ferment.fermenter_left", 1.4, 3.9),
        ("ferment.rest", 0.6, 1.7),
    ]
    assert sum(r["litres"] for r in went["rows"]) + 21.0 == pytest.approx(36.0)


def test_a_skipped_volume_merges_the_two_losses_either_side_of_it():
    """No post-boil volume: 29.5 - 23.0 = 6.5 L between pre-boil and the
    fermenter. 1.5 L of it was left in the kettle; the other 5.0 L is
    evaporation, chiller and hoses together, and says why."""
    went = derive_brew_losses(
        pre_boil_l=29.5, fermenter_l=23.0, kettle_left_l=1.5
    )["where_it_went"]

    assert went["start"] == {"volume": "pre_boil", "litres": 29.5}
    assert went["end"] == {"volume": "fermenter", "litres": 23.0, "pct": 78.0}
    rows = {r["key"]: r for r in went["rows"]}
    assert list(rows) == ["kettle.kettle_left", "boil+kettle.rest"]
    merged = rows["boil+kettle.rest"]
    assert merged["litres"] == 5.0
    assert merged["label"] == "Evaporation + chiller, hoses and transfer"
    assert merged["merged_over"] == ["post_boil_volume_l"]
    assert merged["steps"] == ["boil", "kettle"]


def test_where_it_went_needs_two_volumes():
    went = derive_brew_losses(pre_boil_l=29.5)["where_it_went"]

    assert went["status"] == NOT_RECORDED
    assert went["rows"] == []
    assert went["end"] is None


def test_a_span_that_gained_volume_is_flagged_and_the_rest_still_shown():
    """Post-boil 26 L, fermenter 27 L: 1 L appeared from nowhere (an
    unrecorded top-up?). The mash loss before it is still a fact."""
    went = derive_brew_losses(
        water_in_l=36.0, pre_boil_l=30.0, post_boil_l=26.0, fermenter_l=27.0
    )["where_it_went"]

    assert went["status"] == INCONSISTENT
    rows = {r["key"]: r for r in went["rows"]}
    assert rows["mash.rest"]["litres"] == 6.0
    assert rows["kettle.rest"]["status"] == INCONSISTENT
    assert rows["kettle.rest"]["litres"] is None
    assert rows["kettle.rest"]["gain_l"] == 1.0


# --------------------------------------------------------------------------
# efficiency from the gravities
# --------------------------------------------------------------------------


def test_mash_efficiency_comes_from_the_pre_boil_gravity_when_measured():
    """46 points x 29.5 L = 1357 points x L in the kettle before the boil,
    over 1535.55 at 100 % = 88.4 %. (From the OG it would be 52 x 25.5 /
    1535.55 = 86.4 %: the two differ by what the measurements disagree.)"""
    result = derive_brew_losses(**OWNER_DAY)

    mash = result["mash_efficiency"]
    assert mash["status"] == RECORDED
    assert mash["pct"] == pytest.approx(46 * 29.5 / GRAIN_POINTS * 100, abs=0.05)
    assert mash["pct"] == pytest.approx(88.4)
    assert mash["basis"] == "pre_boil_gravity"


def test_mash_efficiency_falls_back_to_the_og_and_the_post_boil_volume():
    result = derive_brew_losses(**{**OWNER_DAY, "pre_boil_gravity": None})

    assert result["mash_efficiency"]["pct"] == pytest.approx(86.4)
    assert result["mash_efficiency"]["basis"] == "og_post_boil"


def test_brewhouse_efficiency_is_the_og_into_the_fermenter():
    """52 x 23.0 / 1535.55 = 77.9 %."""
    result = derive_brew_losses(**OWNER_DAY)

    assert result["brewhouse_efficiency"]["pct"] == pytest.approx(77.9)
    assert result["brewhouse_efficiency"]["basis"] == "og_fermenter"


# --------------------------------------------------------------------------
# equipment averages leave the accidents out
# --------------------------------------------------------------------------


def test_equipment_averages_leave_spills_out_and_carry_the_parts():
    """Two brews. The second boiled over by 1 L and spilled 0.5 L on the
    transfer; the averages are of what the gear lost:

        evaporation   (4.0 + (4.0 - 1.0)) / 2 = 3.5 L/h
        trub/chiller  (2.5 + (2.5 - 0.5)) / 2 = 2.25 L
        left in kettle (1.5 + 1.0) / 2        = 1.25 L
    """
    first = derive_brew_losses(**OWNER_DAY)
    second = derive_brew_losses(
        pre_boil_l=29.5, post_boil_l=25.5, fermenter_l=23.0, boil_minutes=60,
        kettle_left_l=1.0, spilled_l=1.0, spilled_step="boil",
    )
    third = derive_brew_losses(
        post_boil_l=25.5, fermenter_l=23.0, spilled_l=0.5, spilled_step="kettle",
    )

    figures = equipment_averages([first, second])
    assert figures["evaporation_l_per_h"] == {"mean": 3.5, "brews": 2}
    assert figures["kettle_left_l"] == {"mean": 1.25, "brews": 2}
    assert figures["fermenter_left_l"] == {"mean": 1.4, "brews": 1}

    assert equipment_averages([first, third])["trub_chiller_loss_l"] == {
        "mean": 2.25, "brews": 2,
    }
