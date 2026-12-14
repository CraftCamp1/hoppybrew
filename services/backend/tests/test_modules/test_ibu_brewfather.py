"""A recipe's IBU, computed the way Brewfather computes it (GitHub #454).

The recipes on live were designed in Brewfather and carry its IBU. The
investigation on #454 found this app's recompute 20-44 % low on every
boil-only recipe and about 3x high on the all-hop-stand ones; recipe 18 looked
fine (96.9 against Brewfather's 89.2) only because two large errors cancelled:

1. the hop-stand ("Aroma") additions were counted as if boiled for their stand
   minutes, which was 61 % of the app's figure on recipe 18, and
2. every addition was divided by the pre-boil volume (23.75 L) rather than the
   batch volume (19 L), with no pellet factor, which understated the boil part.

Each cause has a test below, and recipe 18 is rebuilt from the hop rows the
issue lists. The model and its sources are written up beside the code, in
``modules/brewing_calculations.py``.
"""

import math

import pytest

from modules.brewing_calculations import (
    HOP_STAND_DEFAULT_TEMP_C,
    HOP_USE_BOIL,
    HOP_USE_FIRST_WORT,
    HOP_USE_HOP_STAND,
    PELLET_UTILISATION_FACTOR,
    calculate_ibu_tinseth,
    hop_addition_ibu,
    hop_form_factor,
    hop_stand_relative_utilisation,
    hop_use_kind,
    hop_utilisation,
    recipe_ibu,
    tinseth_utilization,
)

# --------------------------------------------------------------------------- #
# A triple IPA from the original install, as the investigation on #454 lists it:
# 19 L batch, 23.75 L pre-boil, OG 1.0987, Brewfather's stored IBU 89.2.
# (minutes, grams, alpha %). The forms are not in the issue; 252 of the 264
# boil and hop-stand rows on live are pellets, so these are taken as pellets.
# --------------------------------------------------------------------------- #
R18_OG = 1.0987
R18_BATCH_L = 19.0
R18_PRE_BOIL_L = 23.75
R18_BREWFATHER_IBU = 89.2
R18_BOIL = [
    (20, 16, 11.1), (20, 15, 12.0), (15, 16, 11.1), (15, 15, 12.0),
    (10, 17, 11.1), (10, 16, 12.0), (5, 17, 11.1), (5, 16, 12.0),
]
R18_STAND = [(15, 50, 11.1), (15, 50, 14.0), (15, 50, 12.7)]
R18_DRY = [(3, 40, 11.1)] * 4  # 3 days


def _rows(rows, use, form="Pellet"):
    return [
        {"time": minutes, "amount": grams, "alpha": alpha, "use": use, "form": form}
        for minutes, grams, alpha in rows
    ]


def _recipe_18():
    return (
        _rows(R18_BOIL, "Boil")
        + _rows(R18_STAND, "Aroma")
        + _rows(R18_DRY, "Dry Hop")
    )


def test_the_fixture_is_recipe_18_reproduces_the_old_96_9():
    """The rows above are the issue's: the old model gives the old 96.9.

    The old model: every boil / aroma row as a boil addition for its minutes,
    at the OG, divided by the pre-boil volume, no pellet factor.
    """
    old = sum(
        calculate_ibu_tinseth(alpha, grams, minutes, R18_PRE_BOIL_L, R18_OG)
        for minutes, grams, alpha in R18_BOIL + R18_STAND
    )
    assert old == pytest.approx(96.9, abs=0.05)


def test_recipe_18_each_cause_and_the_total():
    """Boil part over the batch volume with the pellet factor, the stand at 80 C,
    and the boil additions' extra isomerisation through the 15-minute stand."""
    relative = hop_stand_relative_utilisation(80.0)

    boil = sum(
        calculate_ibu_tinseth(alpha, grams, minutes, R18_BATCH_L, R18_OG)
        for minutes, grams, alpha in R18_BOIL
    ) * PELLET_UTILISATION_FACTOR
    stand = sum(
        calculate_ibu_tinseth(alpha, grams, minutes, R18_BATCH_L, R18_OG)
        for minutes, grams, alpha in R18_STAND
    ) * PELLET_UTILISATION_FACTOR * relative
    through_the_stand = sum(
        alpha / 100 * grams * 1000 / R18_BATCH_L * relative * (
            tinseth_utilization(R18_OG, minutes + 15) - tinseth_utilization(R18_OG, minutes)
        )
        for minutes, grams, alpha in R18_BOIL
    ) * PELLET_UTILISATION_FACTOR

    # The hop stand was 58.8 of the old 96.9; boiled-for-15-minutes it is not.
    assert boil == pytest.approx(52.4, abs=0.05)
    assert stand == pytest.approx(18.5, abs=0.05)
    assert through_the_stand == pytest.approx(9.05, abs=0.005)

    total = recipe_ibu(_recipe_18(), R18_OG, R18_BATCH_L)
    assert total == pytest.approx(boil + stand + through_the_stand, rel=1e-12)
    assert total == pytest.approx(80.0, abs=0.05)
    # Brewfather's 89.2 is about 10 % higher. Recipe 18 implies a hotter stand
    # than 80 C (about 0.45 of a boil, i.e. ~90 C, per the issue), and its
    # stand temperature is one of the things the importer does not keep.
    assert abs(total - R18_BREWFATHER_IBU) / R18_BREWFATHER_IBU < 0.11


def test_the_volume_is_the_batch_not_the_boil():
    """Tinseth's concentration is per litre of finished beer."""
    hops = [{"time": 60, "amount": 30.0, "alpha": 10.0, "use": "Boil"}]
    assert recipe_ibu(hops, 1.050, 20.0) == pytest.approx(
        calculate_ibu_tinseth(10.0, 30.0, 60, 20.0, 1.050)
    )


def test_a_boil_only_recipe_is_tinseth_over_the_batch_with_the_pellet_factor():
    """What reproduced Brewfather within 1 % on #454's 50 L recipes 2, 24, 32."""
    hops = [
        {"time": 60, "amount": 80.0, "alpha": 12.0, "use": "Boil", "form": "Pellet"},
        {"time": 15, "amount": 60.0, "alpha": 7.0, "use": "Boil", "form": "Pellet"},
    ]
    tinseth = calculate_ibu_tinseth(12.0, 80.0, 60, 50.0, 1.055) + calculate_ibu_tinseth(
        7.0, 60.0, 15, 50.0, 1.055
    )
    assert recipe_ibu(hops, 1.055, 50.0) == pytest.approx(tinseth * 1.10)


def test_a_hop_stand_is_a_fraction_of_the_same_minutes_boiled():
    """0.229 at 80 C: the 0.23-0.26 #454 measured on recipes 4, 17 and 19."""
    stand = hop_addition_ibu(12.0, 50.0, 20, 20.0, 1.060, use="Aroma")
    boiled = hop_addition_ibu(12.0, 50.0, 20, 20.0, 1.060, use="Boil")
    assert stand / boiled == pytest.approx(0.229, abs=0.001)

    # An all-hop-stand recipe is therefore no longer ~3x Brewfather's figure.
    assert recipe_ibu(
        [{"time": 20, "amount": 50.0, "alpha": 12.0, "use": "Whirlpool"}], 1.060, 20.0
    ) == pytest.approx(stand)


@pytest.mark.parametrize(
    "temp_c, expected",
    [(100.0, 1.0), (90.0, 0.491), (80.0, 0.229), (70.0, 0.102), (60.0, 0.044)],
)
def test_the_hop_stand_rate_falls_with_temperature(temp_c, expected):
    """Hosom's fit to Malowicki: U_rel = 2.39e11 x e^(-9773 / T)."""
    assert hop_stand_relative_utilisation(temp_c) == pytest.approx(expected, abs=0.001)


def test_the_hop_stand_rate_formula_and_its_default():
    kelvin = 85.0 + 273.15
    assert hop_stand_relative_utilisation(85.0) == pytest.approx(
        2.39e11 * math.exp(-9773 / kelvin)
    )
    assert HOP_STAND_DEFAULT_TEMP_C == 80.0
    assert hop_stand_relative_utilisation() == hop_stand_relative_utilisation(80.0)


def test_a_fahrenheit_stand_temperature_is_refused():
    with pytest.raises(ValueError, match="Celsius"):
        hop_stand_relative_utilisation(176.0)


def test_boil_hops_keep_isomerising_through_the_stand():
    """Brewfather: the aroma utilisation also raises the boil hops' IBU when
    there is a hop stand. At 80 C for 30 minutes a 0-minute addition gets
    0.229 x Tinseth(30)."""
    flameout = {"time": 0, "amount": 40.0, "alpha": 10.0, "use": "Boil"}
    assert recipe_ibu([flameout], 1.050, 20.0) is None  # no stand: no bitterness

    stand = {"time": 30, "amount": 1.0, "alpha": 0.0, "use": "Aroma"}
    with_stand = recipe_ibu([flameout, stand], 1.050, 20.0)
    assert with_stand == pytest.approx(
        0.10 * 40.0 * 1000 / 20.0 * hop_stand_relative_utilisation(80.0)
        * tinseth_utilization(1.050, 30)
    )


def test_the_stand_lasts_as_long_as_its_longest_addition():
    boil = {"time": 60, "amount": 20.0, "alpha": 12.0, "use": "Boil"}
    short = {"time": 10, "amount": 1.0, "alpha": 0.0, "use": "Aroma"}
    long = {"time": 30, "amount": 1.0, "alpha": 0.0, "use": "Aroma"}
    assert recipe_ibu([boil, short, long], 1.050, 20.0) == pytest.approx(
        hop_addition_ibu(12.0, 20.0, 60, 20.0, 1.050, hop_stand_minutes=30)
    )


def test_first_wort_is_a_boil_addition_for_the_boil_time():
    """Brewfather documents no first-wort bonus, so none is added."""
    fwh = {"time": 60, "amount": 20.0, "alpha": 12.0, "use": "First Wort"}
    boil = {"time": 60, "amount": 20.0, "alpha": 12.0, "use": "Boil"}
    assert recipe_ibu([fwh], 1.050, 20.0) == recipe_ibu([boil], 1.050, 20.0)

    # A first-wort row with no time is in for the whole boil.
    untimed = {"time": 0, "amount": 20.0, "alpha": 12.0, "use": "First Wort"}
    assert recipe_ibu([untimed], 1.050, 20.0, boil_time_min=60) == recipe_ibu(
        [boil], 1.050, 20.0
    )


@pytest.mark.parametrize("use", ["Dry Hop", "dry hop", "Mash", "", None, "Bottling"])
def test_dry_hop_mash_and_unknown_uses_add_no_bitterness(use):
    hops = [{"time": 60, "amount": 50.0, "alpha": 12.0, "use": use}]
    assert recipe_ibu(hops, 1.050, 20.0) is None


@pytest.mark.parametrize(
    "use, kind",
    [
        ("Boil", HOP_USE_BOIL),
        ("boil", HOP_USE_BOIL),
        ("First Wort", HOP_USE_FIRST_WORT),
        ("Aroma", HOP_USE_HOP_STAND),
        ("Whirlpool", HOP_USE_HOP_STAND),
        ("Hopstand", HOP_USE_HOP_STAND),
        ("Hop Stand", HOP_USE_HOP_STAND),
        ("Flameout", HOP_USE_HOP_STAND),
        ("Dry Hop", None),
        ("Mash", None),
        (None, None),
    ],
)
def test_hop_use_kind(use, kind):
    assert hop_use_kind(use) == kind


@pytest.mark.parametrize(
    "form, factor",
    [("Pellet", 1.10), ("pellet", 1.10), ("Cryo", 1.10), ("Whole", 1.0),
     ("Leaf", 1.0), ("Plug", 1.0), ("CO2 Extract", 1.0), (None, 1.0)],
)
def test_hop_form_factor(form, factor):
    assert hop_form_factor(form) == factor


def test_the_defaults_are_tinseth_as_published():
    """The IBU calculator's answer and its contract cases do not move."""
    assert hop_utilisation(1.050, 60) == tinseth_utilization(1.050, 60)
    assert hop_addition_ibu(12.0, 28.0, 60, 20.0, 1.05) == pytest.approx(38.751565)


def test_scaling_leaves_the_ibu_where_it_was():
    """#452: hops and batch volume x factor, same OG and times, same IBU."""
    factor = 50.0 / 19.0
    scaled = [dict(row, amount=row["amount"] * factor) for row in _recipe_18()]
    assert recipe_ibu(scaled, R18_OG, R18_BATCH_L * factor) == pytest.approx(
        recipe_ibu(_recipe_18(), R18_OG, R18_BATCH_L)
    )


def test_bad_rows_are_skipped_and_nothing_left_is_none():
    good = {"time": 60, "amount": 20.0, "alpha": 12.0, "use": "Boil"}
    bad = {"time": 60, "amount": -5.0, "alpha": 12.0, "use": "Boil"}
    missing = {"time": 60, "amount": None, "alpha": 12.0, "use": "Boil"}
    assert recipe_ibu([good, bad, missing], 1.050, 20.0) == recipe_ibu([good], 1.050, 20.0)
    assert recipe_ibu([bad, missing], 1.050, 20.0) is None
    assert recipe_ibu([], 1.050, 20.0) is None
    # No batch volume: no IBU, rather than an error.
    assert recipe_ibu([good], 1.050, 0) is None


def test_orm_style_rows_work_too():
    """Recipe metrics pass schema objects, not dicts."""
    from types import SimpleNamespace

    row = SimpleNamespace(time=60, amount=20.0, alpha=12.0, use="Boil", form="Pellet")
    assert recipe_ibu([row], 1.050, 20.0) == pytest.approx(
        calculate_ibu_tinseth(12.0, 20.0, 60, 20.0, 1.050) * 1.10
    )
