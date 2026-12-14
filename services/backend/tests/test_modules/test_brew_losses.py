"""Where the wort went: losses and efficiency from brew-day volumes (#457).

The rules these pin down, from the issue:

- a loss is the difference between two recorded volumes;
- a missing volume makes that loss "not recorded" -- never 0 -- and leaves
  every loss that does not depend on it alone;
- more out than in is "inconsistent", with the gain as a positive number and
  no negative litre count;
- evaporation per hour comes from the boil length;
- measured mash and brewhouse efficiency come from the OG, the volumes and the
  grain bill, with kettle sugar counted at 100 %.
"""

from types import SimpleNamespace

import pytest

from modules.brew_losses import (
    INCONSISTENT,
    NOT_RECORDED,
    RECORDED,
    Fermentable,
    derive_brew_losses,
    derive_for_batch,
    efficiencies,
    equipment_averages,
    extract_points,
    kettle_sugar_share,
    mashed_grain_kg,
    planned_og_basis,
    planned_og_basis_for_batch,
)


def steps(result):
    return {step["key"]: step for step in result["steps"]}


FULL_DAY = dict(
    water_in_l=36.0,
    pre_boil_l=29.5,
    post_boil_l=25.5,
    fermenter_l=23.0,
    packaged_l=21.0,
    boil_minutes=60,
)


# --------------------------------------------------------------------------
# losses
# --------------------------------------------------------------------------


def test_every_loss_is_the_difference_between_two_neighbours():
    result = steps(derive_brew_losses(**FULL_DAY))

    assert [k for k in result] == ["mash", "boil", "kettle", "ferment"]
    assert result["mash"]["loss_l"] == 6.5
    assert result["boil"]["loss_l"] == 4.0
    assert result["kettle"]["loss_l"] == 2.5
    assert result["ferment"]["loss_l"] == 2.0
    for step in result.values():
        assert step["status"] == RECORDED
        assert step["missing"] == []
        assert step["gain_l"] is None


def test_each_loss_is_also_a_share_of_the_volume_it_came_from():
    result = steps(derive_brew_losses(**FULL_DAY))

    assert result["mash"]["loss_pct"] == pytest.approx(18.1)  # 6.5 / 36
    assert result["kettle"]["loss_pct"] == pytest.approx(9.8)  # 2.5 / 25.5


def test_evaporation_per_hour_comes_from_the_boil_length():
    result = steps(derive_brew_losses(**{**FULL_DAY, "boil_minutes": 90}))
    boil = result["boil"]

    # 4 L over 1.5 h, and 4 / 29.5 of the pre-boil volume over 1.5 h.
    assert boil["rate_l_per_h"] == pytest.approx(2.67)
    assert boil["rate_pct_per_h"] == pytest.approx(9.0)
    # Only the boil step has a rate.
    assert result["kettle"]["rate_l_per_h"] is None


@pytest.mark.parametrize("boil_minutes", [None, 0])
def test_no_boil_length_means_no_rate_but_still_a_loss(boil_minutes):
    result = derive_brew_losses(**{**FULL_DAY, "boil_minutes": boil_minutes})
    boil = steps(result)["boil"]

    assert boil["loss_l"] == 4.0
    assert boil["rate_l_per_h"] is None
    assert boil["rate_pct_per_h"] is None
    assert result["boil_minutes"] is None


def test_a_missing_volume_is_not_recorded_and_never_zero():
    """Skip the post-boil volume: the two losses that need it are gaps."""
    result = steps(derive_brew_losses(**{**FULL_DAY, "post_boil_l": None}))

    assert result["boil"]["status"] == NOT_RECORDED
    assert result["boil"]["loss_l"] is None
    assert result["boil"]["missing"] == ["post_boil_volume_l"]
    assert result["kettle"]["status"] == NOT_RECORDED
    assert result["kettle"]["missing"] == ["post_boil_volume_l"]
    # The rest do not depend on it.
    assert result["mash"]["loss_l"] == 6.5
    assert result["ferment"]["loss_l"] == 2.0


def test_nothing_recorded_is_four_gaps():
    result = derive_brew_losses()

    for step in result["steps"]:
        assert step["status"] == NOT_RECORDED
        assert step["loss_l"] is None
        assert len(step["missing"]) == 2
    assert result["mash_efficiency"]["status"] == NOT_RECORDED
    assert result["brewhouse_efficiency"]["status"] == NOT_RECORDED


@pytest.mark.parametrize("stored", [0, 0.0, -3.0, "abc"])
def test_a_stored_volume_that_is_not_a_positive_number_is_not_recorded(stored):
    """The write schema refuses these; a row written another way is a gap."""
    result = steps(derive_brew_losses(**{**FULL_DAY, "pre_boil_l": stored}))

    assert result["mash"]["status"] == NOT_RECORDED
    assert result["boil"]["status"] == NOT_RECORDED


def test_more_out_than_in_is_inconsistent_not_a_negative_loss():
    """A top-up in the fermenter that was not recorded, say."""
    result = steps(derive_brew_losses(**{**FULL_DAY, "packaged_l": 24.5}))
    ferment = result["ferment"]

    assert ferment["status"] == INCONSISTENT
    assert ferment["loss_l"] is None
    assert ferment["loss_pct"] is None
    assert ferment["gain_l"] == 1.5
    # The others are untouched.
    assert result["kettle"]["status"] == RECORDED


def test_an_inconsistent_boil_has_no_evaporation_rate():
    result = steps(derive_brew_losses(**{**FULL_DAY, "post_boil_l": 30.0}))

    assert result["boil"]["status"] == INCONSISTENT
    assert result["boil"]["gain_l"] == 0.5
    assert result["boil"]["rate_l_per_h"] is None


def test_no_loss_at_all_is_a_recorded_zero():
    """Equal volumes are a measurement of nothing lost, not a gap."""
    result = steps(derive_brew_losses(fermenter_l=20.1, packaged_l=20.1))

    assert result["ferment"]["status"] == RECORDED
    assert result["ferment"]["loss_l"] == 0
    assert result["ferment"]["gain_l"] is None


def test_floating_point_noise_is_not_a_gain():
    result = steps(derive_brew_losses(fermenter_l=0.1 + 0.2, packaged_l=0.3))

    assert result["ferment"]["status"] == RECORDED


# --------------------------------------------------------------------------
# efficiency
# --------------------------------------------------------------------------

# 5 kg of an 80 %-yield malt: 5 x 36.8 x 8.3454 = 1535.55 points x L.
PALE = Fermentable(amount_kg=5.0, potential=1.0368, yield_pct=80, kind="Grain")
GRAIN_POINTS = 5.0 * 36.8 * 8.3454


def test_brewhouse_efficiency_is_og_points_times_fermenter_volume_over_potential():
    result = efficiencies(1.050, 26.0, 23.0, [PALE])

    expected = 50 * 23.0 / GRAIN_POINTS * 100
    assert result["brewhouse_efficiency"]["status"] == RECORDED
    assert result["brewhouse_efficiency"]["pct"] == pytest.approx(expected, abs=0.05)


def test_mash_efficiency_uses_the_post_boil_volume():
    result = efficiencies(1.050, 26.0, 23.0, [PALE])

    expected = 50 * 26.0 / GRAIN_POINTS * 100
    assert result["mash_efficiency"]["pct"] == pytest.approx(expected, abs=0.05)
    assert result["mash_efficiency"]["pct"] > result["brewhouse_efficiency"]["pct"]


def test_potential_falls_back_to_yield():
    by_yield = Fermentable(amount_kg=5.0, potential=None, yield_pct=80, kind="Grain")

    assert efficiencies(1.050, 26.0, 23.0, [by_yield]) == efficiencies(
        1.050, 26.0, 23.0, [PALE]
    )


def test_kettle_sugar_counts_at_full_strength_and_is_not_credited_to_the_mash():
    # 0.5 kg of sucrose: 0.5 x 46 x 8.3454 = 191.94 points x L.
    sugar = Fermentable(amount_kg=0.5, potential=1.046, yield_pct=100, kind="Sugar")
    sugar_points = 0.5 * 46 * 8.3454

    result = efficiencies(1.055, 26.0, 23.0, [PALE, sugar])

    mash = (55 * 26.0 - sugar_points) / GRAIN_POINTS * 100
    brewhouse = (55 * 23.0 - sugar_points * 23.0 / 26.0) / GRAIN_POINTS * 100
    assert result["mash_efficiency"]["pct"] == pytest.approx(mash, abs=0.05)
    assert result["brewhouse_efficiency"]["pct"] == pytest.approx(brewhouse, abs=0.05)


def test_a_fermentable_added_after_the_boil_is_left_out():
    late = Fermentable(amount_kg=1.0, potential=1.046, kind="Sugar", after_boil=True)

    assert efficiencies(1.050, 26.0, 23.0, [PALE, late]) == efficiencies(
        1.050, 26.0, 23.0, [PALE]
    )


def test_each_efficiency_names_what_it_is_missing():
    result = efficiencies(None, None, 23.0, [PALE])

    assert result["mash_efficiency"]["missing"] == ["measured_og", "post_boil_volume_l"]
    assert result["brewhouse_efficiency"]["missing"] == ["measured_og"]
    assert result["brewhouse_efficiency"]["pct"] is None


def test_brewhouse_needs_no_post_boil_volume_without_kettle_sugar():
    result = efficiencies(1.050, None, 23.0, [PALE])

    assert result["mash_efficiency"]["status"] == NOT_RECORDED
    assert result["brewhouse_efficiency"]["status"] == RECORDED


@pytest.mark.parametrize(
    "bill",
    [
        [],
        [Fermentable(amount_kg=None, potential=1.037, kind="Grain")],
        [PALE, Fermentable(amount_kg=1.0, potential=None, yield_pct=None, kind="Grain")],
        # All extract: there is no mash to be efficient.
        [Fermentable(amount_kg=3.0, potential=1.044, kind="Dry Extract")],
    ],
)
def test_an_unknown_or_grainless_bill_is_not_recorded(bill):
    result = efficiencies(1.050, 26.0, 23.0, bill)

    assert result["mash_efficiency"]["missing"] == ["grain_bill"]
    assert result["brewhouse_efficiency"]["missing"] == ["grain_bill"]


def test_an_efficiency_over_100_percent_is_inconsistent():
    """Impossible, so a wrong OG or volume -- shown as such, with the number."""
    result = efficiencies(1.090, 40.0, 38.0, [PALE])

    figure = result["brewhouse_efficiency"]
    assert figure["status"] == INCONSISTENT
    assert figure["pct"] is None
    assert figure["implausible_pct"] > 100


def test_the_planned_efficiency_is_passed_along():
    result = derive_brew_losses(planned_efficiency_pct=75.04)

    assert result["planned_efficiency_pct"] == 75.0


# --------------------------------------------------------------------------
# equipment averages
# --------------------------------------------------------------------------


def test_equipment_averages_count_only_the_brews_that_recorded_each_figure():
    full = derive_brew_losses(
        **FULL_DAY, measured_og=1.050, grain_bill=[PALE]
    )
    boil_only = derive_brew_losses(pre_boil_l=30.0, post_boil_l=27.0, boil_minutes=60)
    inconsistent = derive_brew_losses(pre_boil_l=30.0, post_boil_l=31.0, boil_minutes=60)

    figures = equipment_averages([full, boil_only, inconsistent])

    # (4 + 3) / 2 litres an hour; the inconsistent brew is not a data point.
    assert figures["evaporation_l_per_h"] == {"mean": 3.5, "brews": 2}
    assert figures["trub_chiller_loss_l"] == {"mean": 2.5, "brews": 1}
    assert figures["brewhouse_efficiency_pct"]["brews"] == 1


def test_equipment_averages_carry_the_mash_loss_per_kg_of_grain():
    """What the batch planner reads as its grain absorption."""
    six_kg = derive_brew_losses(water_in_l=36.0, pre_boil_l=30.0, mashed_kg=6.0)
    five_kg = derive_brew_losses(water_in_l=30.0, pre_boil_l=25.0, mashed_kg=5.0)
    no_weight = derive_brew_losses(water_in_l=30.0, pre_boil_l=20.0)

    figures = equipment_averages([six_kg, five_kg, no_weight])

    assert figures["grain_absorption_l_per_kg"] == {"mean": 1.0, "brews": 2}


def test_equipment_averages_with_no_brews_are_null_not_zero():
    figures = equipment_averages([])

    for figure in figures.values():
        assert figure == {"mean": None, "brews": 0}


def test_equipment_averages_take_only_the_most_recent_brews():
    newest_first = [
        derive_brew_losses(pre_boil_l=30.0, post_boil_l=30.0 - lost, boil_minutes=60)
        for lost in (5.0, 5.0, 1.0)
    ]

    figures = equipment_averages(newest_first, recent=2)

    assert figures["evaporation_l_per_h"] == {"mean": 5.0, "brews": 2}


# --------------------------------------------------------------------------
# which grain bill a batch uses
# --------------------------------------------------------------------------


def _row(amount):
    return SimpleNamespace(amount=amount, potential=1.0368, yield_=80.0, type="Grain")


def _batch(inventory, recipe_rows):
    return SimpleNamespace(
        water_in_volume_l=None, pre_boil_volume_l=None, post_boil_volume_l=26.0,
        fermenter_volume_l=23.0, packaged_volume_l=None, measured_og=1.050,
        inventory_fermentables=inventory,
        recipe=SimpleNamespace(boil_time=60, efficiency=75.0, fermentables=recipe_rows),
    )


def test_an_app_batch_uses_its_own_inventory_grain_bill():
    """What the planning card shows and edits; the recipe copy is ignored."""
    result = derive_for_batch(_batch([_row(5.0)], [_row(50.0)]))

    assert result["brewhouse_efficiency"]["pct"] == pytest.approx(
        50 * 23.0 / GRAIN_POINTS * 100, abs=0.05
    )


def test_an_imported_batch_falls_back_to_its_recipe_copy():
    """The imported batches have no inventory rows at all."""
    result = derive_for_batch(_batch([], [_row(5.0)]))

    assert result["brewhouse_efficiency"]["status"] == RECORDED


def test_no_measured_og_reads_no_grain_bill():
    class Exploding:
        def __iter__(self):
            raise AssertionError("the grain bill was read")

    batch = _batch(Exploding(), Exploding())
    batch.measured_og = None

    assert derive_for_batch(batch)["brewhouse_efficiency"]["missing"] == ["measured_og"]


# --------------------------------------------------------------------------
# mash loss per kg of grain (what the planner calls grain absorption)
# --------------------------------------------------------------------------


def test_the_mash_loss_per_kg_is_the_mash_loss_over_the_mashed_grain():
    result = steps(derive_brew_losses(**FULL_DAY, mashed_kg=6.5))

    # 36 - 29.5 = 6.5 L over 6.5 kg.
    assert result["mash"]["rate_l_per_kg"] == pytest.approx(1.0)
    assert result["boil"]["rate_l_per_kg"] is None


@pytest.mark.parametrize("kg", [None, 0.0])
def test_no_grain_weight_means_no_mash_rate_but_still_a_loss(kg):
    mash = steps(derive_brew_losses(**FULL_DAY, mashed_kg=kg))["mash"]

    assert mash["loss_l"] == pytest.approx(6.5)
    assert mash["rate_l_per_kg"] is None


def test_an_inconsistent_mash_has_no_rate():
    mash = steps(derive_brew_losses(water_in_l=20.0, pre_boil_l=22.0, mashed_kg=5.0))["mash"]

    assert mash["status"] == INCONSISTENT
    assert mash["rate_l_per_kg"] is None


def test_mashed_grain_leaves_out_kettle_sugar_and_late_additions():
    bill = [
        PALE,
        Fermentable(amount_kg=1.0, potential=1.046, kind="Sugar"),
        Fermentable(amount_kg=0.5, potential=1.040, kind="Grain", after_boil=True),
    ]

    assert mashed_grain_kg(bill) == pytest.approx(5.0)
    assert mashed_grain_kg([PALE, Fermentable(amount_kg=None, kind="Grain")]) is None
    assert mashed_grain_kg([]) is None


def test_a_batch_with_water_in_and_pre_boil_reads_its_grain_bill_for_the_mash_rate():
    batch = _batch([_row(5.0), _row(1.5)], [])
    batch.water_in_volume_l = 34.0
    batch.pre_boil_volume_l = 27.5
    batch.measured_og = None

    result = derive_for_batch(batch)

    assert steps(result)["mash"]["rate_l_per_kg"] == pytest.approx(1.0)
    # Read for the mash rate only: the efficiencies still name only the OG.
    assert result["brewhouse_efficiency"]["missing"] == ["measured_og"]


def test_the_planner_worked_example_measures_what_its_spec_feeds_back():
    """The figures ``useBatchWaterVolumes.spec.ts`` plans one brew back from.

    The planner takes evaporation as a share of the pre-boil volume per hour,
    the base this module measures it on; that spec checks that these figures
    give back 70 / 59 / 54 / 52 L.
    """
    result = derive_brew_losses(
        water_in_l=70.0, pre_boil_l=59.0, post_boil_l=54.0, fermenter_l=52.0,
        boil_minutes=60, mashed_kg=13.8,
    )
    figures = equipment_averages([result])

    assert figures["evaporation_pct_per_h"] == {"mean": 8.5, "brews": 1}
    assert figures["grain_absorption_l_per_kg"] == {"mean": 0.797, "brews": 1}
    assert figures["trub_chiller_loss_l"] == {"mean": 2.0, "brews": 1}


# --------------------------------------------------------------------------
# batch 34: the measured brewhouse efficiency, worked through by hand
# --------------------------------------------------------------------------

# A batch on the original install, on a 70 L pot, read with SELECTs only on
# 10 Dec 2026: measured OG 1.060, 52 L into the
# fermenter, no post-boil volume, and its recipe copy planned 75 % for an OG
# of 1.060. Its grain bill (inventory_fermentables), all Grain:
BATCH_34_BILL = [
    # (name, kg, potential)
    ("Munich", 1.0, 1.03588),
    ("Caramel 100", 0.2, 1.03588),
    ("Caramel 150", 0.2, 1.03542),
    ("Pilsner", 2.0, 1.03749),
    ("Pale Ale", 7.6, 1.0368),
    ("Caramel 30", 1.6, 1.0345),
    ("Dextrin", 1.2, 1.0368),
]


def _batch_34_bill():
    return [
        Fermentable(amount_kg=kg, potential=potential, kind="Grain")
        for _, kg, potential in BATCH_34_BILL
    ]


def test_batch_34_worked_example():
    """Each row gives (potential - 1) x 1000 x 8.3454 points x L per kg:

    Munich 1.0 x 35.88 x 8.3454 = 299.43, Caramel 100 59.89, Caramel 150 59.12,
    Pilsner 625.74, Pale Ale 2334.04, Caramel 30 460.67, Dextrin 368.53;
    4207.42 points x L in all. The wort holds 60 points x 52 L = 3120, so
    the brewhouse efficiency is 3120 / 4207.42 = 74.16 %, shown as 74.2 %.
    """
    grain, kettle, known = extract_points(_batch_34_bill())
    assert known
    assert kettle == 0
    assert grain == pytest.approx(4207.42, abs=0.01)

    result = efficiencies(1.060, None, 52.0, _batch_34_bill())

    assert result["brewhouse_efficiency"] == {
        "status": RECORDED, "pct": 74.2, "implausible_pct": None, "missing": [],
        "basis": "og_fermenter",
    }
    # No post-boil volume was recorded, so there is no mash efficiency.
    assert result["mash_efficiency"]["missing"] == ["post_boil_volume_l"]
    # And it is the pot's mean over its one measured brew.
    figures = equipment_averages([derive_brew_losses(
        fermenter_l=52.0, measured_og=1.060, grain_bill=_batch_34_bill(),
    )])
    assert figures["brewhouse_efficiency_pct"] == {"mean": 74.2, "brews": 1}


def test_batch_34_planned_og_basis():
    """An all-grain bill: every point of the recipe's OG moves with the efficiency.

    The planner then shows 60 x 74.2 / 75 = 59.36 points: OG 1.059 at the
    pot's measured 74.2 %, beside the recipe's own 1.060 at 75 %.
    """
    basis = planned_og_basis(1.060, 75.0, _batch_34_bill())

    assert basis == {"og": 1.060, "efficiency_pct": 75.0, "kettle_sugar_share": 0.0}


# --------------------------------------------------------------------------
# the recipe's OG at another efficiency: how the planned OG splits
# --------------------------------------------------------------------------


def test_kettle_sugar_is_the_part_of_the_og_an_efficiency_does_not_move():
    # 5 kg pale at 75 %: 1535.55 x 0.75 = 1151.66 points x L from the mash;
    # 0.5 kg sucrose: 191.94 in full. 191.94 / 1343.60 = 14.29 % of the OG.
    sugar = Fermentable(amount_kg=0.5, potential=1.046, kind="Sugar")
    sugar_points = 0.5 * 46 * 8.3454

    share = kettle_sugar_share([PALE, sugar], 75.0)

    assert share == pytest.approx(sugar_points / (GRAIN_POINTS * 0.75 + sugar_points), abs=1e-4)
    assert share == pytest.approx(0.1429, abs=1e-4)


def test_an_all_grain_bill_needs_no_potentials_to_split():
    """With no kettle sugar the split is 0 whatever each malt's strength."""
    unknown = Fermentable(amount_kg=None, potential=None, kind="Grain")

    assert kettle_sugar_share([unknown], 75.0) == 0.0
    assert kettle_sugar_share([PALE], None) == 0.0


@pytest.mark.parametrize(
    "bill, planned",
    [
        # No bill at all: nothing to say how the OG splits.
        ([], 75.0),
        # Kettle sugar of unknown size, or an unknown malt beside it.
        ([PALE, Fermentable(amount_kg=None, potential=1.046, kind="Sugar")], 75.0),
        ([Fermentable(amount_kg=5.0, potential=None, kind="Grain"),
          Fermentable(amount_kg=0.5, potential=1.046, kind="Sugar")], 75.0),
        # Kettle sugar but no planned efficiency to weigh the mash part by.
        ([PALE, Fermentable(amount_kg=0.5, potential=1.046, kind="Sugar")], None),
    ],
)
def test_a_split_that_cannot_be_worked_out_is_unknown_not_zero(bill, planned):
    assert kettle_sugar_share(bill, planned) is None


def test_sugar_added_after_the_boil_does_not_count_as_kettle_sugar():
    late = Fermentable(amount_kg=1.0, potential=1.046, kind="Sugar", after_boil=True)

    assert kettle_sugar_share([PALE, late], 75.0) == 0.0


@pytest.mark.parametrize(
    "og, efficiency, expected",
    [
        (None, 75.0, {"og": None, "efficiency_pct": 75.0}),
        (1.0, 75.0, {"og": None, "efficiency_pct": 75.0}),
        (1.060, None, {"og": 1.060, "efficiency_pct": None}),
        (1.060, 0.0, {"og": 1.060, "efficiency_pct": None}),
        (1.060, 140.0, {"og": 1.060, "efficiency_pct": None}),
    ],
)
def test_a_planned_figure_that_is_missing_or_impossible_is_null(og, efficiency, expected):
    basis = planned_og_basis(og, efficiency, [PALE])

    assert {k: basis[k] for k in expected} == expected


def test_the_planned_og_basis_reads_the_batch_own_recipe_copy_and_bill():
    batch = _batch([_row(5.0)], [])
    batch.recipe.og = 1.052
    batch.measured_og = None

    assert planned_og_basis_for_batch(batch) == {
        "og": 1.052, "efficiency_pct": 75.0, "kettle_sugar_share": 0.0,
    }
