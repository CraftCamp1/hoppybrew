"""After fermentation: stabilising, back-sweetening and the ABV they leave.

The pure half (``modules/must.py``): the fermented and the final ABV, what a
gravity reading means once a sweetener has gone in, which rows of a batch are
the sweetener, and the ``finishing`` a cider batch says about itself. The
routes are in ``tests/test_endpoints/test_cider_finishing.py``.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from modules import must
from modules.brewing_calculations import ABV_FACTOR, calculate_abv

UTC = timezone.utc
SWEETENED = datetime(2027, 1, 8, 18, 0, tzinfo=UTC)


def row(name="Apple juice", amount=1.0, stage=must.BACK_SWEETEN_STAGE, **fields):
    values = dict(
        id=None, name=name, amount=amount, stage=stage, amount_is_weight=False,
        potential=1.050, yield_=None, not_fermentable=None,
    )
    values.update(fields)
    return SimpleNamespace(**values)


def step(step_key, done_at=SWEETENED, **fields):
    values = dict(
        id=1, step_key=step_key, done_at=done_at, wait_hours=None,
        volume_before_l=None, gravity_before=None, gravity_after=None,
    )
    values.update(fields)
    return SimpleNamespace(**values)


def batch(steps=(), rows=(), beverage_type="cider", **fields):
    values = dict(
        beverage_type=beverage_type, steps=list(steps),
        inventory_fermentables=list(rows), inventory_miscs=[],
        measured_og=1.050, measured_fg=None,
        fermenter_volume_l=None, batch_size=20.0,
    )
    values.update(fields)
    return SimpleNamespace(**values)


# --- the two ABVs ------------------------------------------------------------


def test_the_fermented_abv_is_the_formula_every_other_abv_uses():
    assert must.fermented_abv(1.050, 1.000) == pytest.approx(calculate_abv(1.050, 1.000))
    assert must.fermented_abv(1.050, 0.998) == pytest.approx(0.052 * ABV_FACTOR)


@pytest.mark.parametrize(
    "og, gravity_before",
    [(None, 1.000), (1.050, None), (1.050, 1.050), (1.050, 1.060), (0, 1.0), ("x", 1.0)],
)
def test_the_fermented_abv_is_none_when_it_cannot_be_worked_out(og, gravity_before):
    assert must.fermented_abv(og, gravity_before) is None


def test_the_final_abv_is_the_fermented_one_thinned_by_the_litres_added():
    fermented = must.fermented_abv(1.050, 1.000)
    assert fermented == pytest.approx(6.5625)

    assert must.final_abv(fermented, 19.0, 1.0) == pytest.approx(6.5625 * 19 / 20)
    assert round(must.final_abv(fermented, 19.0, 1.0), 2) == 6.23


@pytest.mark.parametrize(
    "volume_before, volume_added",
    [(19.0, 0), (19.0, None), (None, 1.0), (0, 1.0), (19.0, -1.0)],
)
def test_the_final_abv_is_the_fermented_one_when_nothing_thins_it(
    volume_before, volume_added
):
    assert must.final_abv(6.5, volume_before, volume_added) == 6.5


def test_no_fermented_abv_is_no_final_abv():
    assert must.final_abv(None, 19.0, 1.0) is None


# --- a reading taken after the sweetener went in ------------------------------


def sweetening(**fields):
    values = dict(
        done_at=SWEETENED, gravity_before=1.000, gravity_after=1.012,
        volume_before_l=19.0, volume_added_l=1.0,
    )
    values.update(fields)
    return must.BackSweetening(**values)


def test_a_reading_at_the_gravity_after_holds_the_diluted_fermented_abv():
    event = sweetening()

    assert event.abv(1.050, 1.012) == pytest.approx(6.5625 * 0.95)
    # "OG minus this reading" would say a point of alcohol went missing.
    assert calculate_abv(1.050, 1.012) < event.abv(1.050, 1.012)
    assert event.attenuation(1.050, 1.012) == pytest.approx(100.0)


def test_a_gravity_that_falls_again_is_a_fermentation_that_started_again():
    event = sweetening()

    assert event.abv(1.050, 1.004) == pytest.approx(
        6.5625 * 0.95 + 0.008 * ABV_FACTOR
    )
    # More than the must had: the sweetener's sugar was not in the OG.
    assert event.attenuation(1.050, 1.004) == pytest.approx((50 + 8) / 50 * 100)


def test_a_reading_above_the_gravity_after_takes_nothing_away():
    event = sweetening()

    assert event.abv(1.050, 1.014) == event.abv(1.050, 1.012)
    assert event.attenuation(1.050, 1.014) == pytest.approx(100.0)


def test_without_a_gravity_after_the_figures_are_held_flat():
    event = sweetening(gravity_after=None)

    assert event.abv(1.050, 1.012) == pytest.approx(6.5625 * 0.95)
    assert event.abv(1.050, 1.002) == pytest.approx(6.5625 * 0.95)
    assert event.attenuation(1.050, 1.002) == pytest.approx(100.0)


def test_without_a_gravity_before_there_is_no_figure():
    event = sweetening(gravity_before=None)

    assert event.abv(1.050, 1.012) is None
    assert event.attenuation(1.050, 1.012) is None


def test_a_reading_stands_in_for_a_record_without_a_gravity_before():
    assert sweetening(gravity_before=None).with_gravity_before(1.001).gravity_before == 1.001
    # The record's own is never replaced.
    assert sweetening().with_gravity_before(1.004).gravity_before == 1.000
    assert sweetening(gravity_before=None).with_gravity_before(None).gravity_before is None


def test_which_readings_a_back_sweetening_applies_to():
    event = sweetening()

    assert event.applies_to(SWEETENED) is True
    assert event.applies_to(SWEETENED + timedelta(minutes=1)) is True
    assert event.applies_to(SWEETENED - timedelta(minutes=1)) is False
    # A time without a zone is UTC, as the database hands them back.
    assert event.applies_to(SWEETENED.replace(tzinfo=None)) is True
    assert event.applies_to(None) is False
    assert sweetening(done_at=None).applies_to(SWEETENED) is False


# --- which rows are the sweetener ---------------------------------------------


def test_the_back_sweetening_rows_are_told_by_their_stage():
    must_juice = row(stage=None, amount=20.0)
    mash = row(stage="fermentation", amount=1.0)
    sweet = row(amount=1.0)
    spelled = row(stage=" back-sweeten ", amount=0.5)

    assert must.BACK_SWEETEN_STAGE == "Back-sweeten"
    assert must.starting_rows([must_juice, mash, sweet, spelled]) == [must_juice, mash]
    assert must.back_sweeteners([must_juice, mash, sweet, spelled]) == [sweet, spelled]
    assert must.starting_rows(None) == []


def test_only_the_litres_of_the_sweetener_count_as_volume_added():
    rows = [
        row(stage=None, amount=20.0),
        row(amount=1.0),
        row("Sugar", amount=0.3, amount_is_weight=None, potential=None, yield_=100.0),
        row("Xylitol", amount=0.2, amount_is_weight=True, not_fermentable=True),
        row("Pear juice", amount=0.5),
        row("Nothing", amount=None),
    ]

    assert must.litres_added(rows) == 1.5


def test_a_fermentable_sweetener_is_a_stage_row_the_yeast_can_eat():
    assert must.is_fermentable_sweetener(row()) is True
    assert must.is_fermentable_sweetener(row(not_fermentable=False)) is True
    assert must.is_fermentable_sweetener(row(not_fermentable=True)) is False
    assert must.is_fermentable_sweetener(row(stage=None)) is False


# --- the warning ---------------------------------------------------------------


def test_the_warning_is_the_one_sentence():
    assert must.REFERMENTATION_WARNING == (
        "A fermentable sweetener went in without stabilising: the yeast can start "
        "again. A keg carbonates further and the cider dries out; bottles must "
        "stay cold, or they can burst."
    )


def additive(name, use="Stabilise"):
    return SimpleNamespace(name=name, use=use)


SORBATE = additive("Potassium sorbate (E202)")
CAMPDEN = additive("Campden (potassium metabisulphite, E224)")


def test_the_risk_is_a_fermentable_sweetener_and_no_stabilising():
    sweet = row()

    assert must.refermentation_risk(batch(rows=[sweet])) is True
    assert must.refermentation_risk(batch([step("stabilise")], [sweet])) is False
    assert must.refermentation_risk(batch(rows=[row(not_fermentable=True)])) is False
    assert must.refermentation_risk(batch(rows=[row(stage=None)])) is False
    assert must.refermentation_risk(batch()) is False
    # Never a beer, whatever its rows say.
    assert must.refermentation_risk(batch(rows=[sweet], beverage_type="beer")) is False


def test_what_the_stabilising_additives_say_about_sorbate():
    assert must.sorbate_listed(batch()) is None
    assert must.sorbate_listed(batch(inventory_miscs=[CAMPDEN])) is False
    assert must.sorbate_listed(batch(inventory_miscs=[CAMPDEN, SORBATE])) is True
    # The use is read as the editor writes it, whatever its case.
    assert must.sorbate_listed(batch(inventory_miscs=[additive("Sorbate", " stabilise ")])) is True
    # An additive of another step says nothing about stabilising: Campden in
    # the must is no stabiliser, and neither is a sorbate planned elsewhere.
    assert must.sorbate_listed(batch(inventory_miscs=[additive("Campden tablets", "Must")])) is None
    assert must.sorbate_listed(batch(inventory_miscs=[additive("Sorbate", "Bottling")])) is None
    # A batch without the attribute at all (a stand-in) says nothing.
    assert must.sorbate_listed(SimpleNamespace()) is None


def test_stabilised_with_campden_alone_the_risk_stays():
    sweet, stabilised = row(), [step("stabilise")]
    campden_only = batch(stabilised, [sweet], inventory_miscs=[CAMPDEN])
    both = batch(stabilised, [sweet], inventory_miscs=[CAMPDEN, SORBATE])
    nothing_listed = batch(stabilised, [sweet])

    assert must.refermentation_risk(campden_only) is True
    assert must.refermentation_warning(campden_only) == (
        "A fermentable sweetener went in, and this cider was stabilised without "
        "sorbate: Campden alone does not stop the yeast, so it can start again. "
        "A keg carbonates further and the cider dries out; bottles must stay "
        "cold, or they can burst."
    )
    # Sorbate on the list and the step recorded: stabilised.
    assert must.refermentation_risk(both) is False
    assert must.refermentation_warning(both) is None
    # Nothing listed: the record is trusted.
    assert must.refermentation_risk(nothing_listed) is False
    assert must.refermentation_warning(nothing_listed) is None
    # Sorbate on the list is a plan until the step is recorded.
    planned = batch(rows=[sweet], inventory_miscs=[CAMPDEN, SORBATE])
    assert must.refermentation_risk(planned) is True
    assert must.refermentation_warning(planned) == must.REFERMENTATION_WARNING
    # Campden alone and nothing the yeast can eat: nothing to warn about.
    dry = batch(stabilised, [row(not_fermentable=True)], inventory_miscs=[CAMPDEN])
    assert must.refermentation_risk(dry) is False
    # Never a beer.
    beer = batch(stabilised, [sweet], inventory_miscs=[CAMPDEN], beverage_type="beer")
    assert must.refermentation_warning(beer) is None


@pytest.mark.parametrize("stabilised_h, wait_h, early", [
    ((-24,), 24, False),    # the wait was just over
    ((-23,), 24, True),     # an hour too soon
    ((-1,), None, False),   # recorded without a wait
    ((1,), None, True),     # sweetened first
    ((-30, 5), 24, False),  # stabilised in time, and once more later
])
def test_sweetened_before_the_stabiliser_had_worked(stabilised_h, wait_h, early):
    steps = [
        step("stabilise", SWEETENED + timedelta(hours=h), wait_hours=wait_h)
        for h in stabilised_h
    ] + [step("back_sweeten")]
    cider = batch(steps, [row()], inventory_miscs=[SORBATE])

    assert must.sweetened_early(cider) is early
    assert must.refermentation_risk(cider) is early
    assert must.refermentation_warning(cider) == (
        must.REFERMENTATION_SWEETENED_EARLY_WARNING if early else None
    )
    # Nothing the yeast can eat: the order does not matter.
    assert must.refermentation_risk(batch(steps, [row(not_fermentable=True)])) is False


def test_sweetened_too_early_without_sorbate_says_the_sorbate():
    steps = [step("stabilise", SWEETENED + timedelta(hours=1)), step("back_sweeten")]
    cider = batch(steps, [row()], inventory_miscs=[CAMPDEN])
    assert must.refermentation_warning(cider) == must.REFERMENTATION_WITHOUT_SORBATE_WARNING


def test_what_priming_would_do():
    sweet, stabilised = row(), [step("stabilise")]

    # Stabilised (sorbate listed, or nothing listed): it will not carbonate.
    with_sorbate = batch(stabilised, [sweet], inventory_miscs=[CAMPDEN, SORBATE])
    assert must.priming_warning(with_sorbate) == must.PRIMING_STABILISED_WARNING
    assert must.priming_warning(batch(stabilised)) == must.PRIMING_STABILISED_WARNING
    assert "will not carbonate" in must.PRIMING_STABILISED_WARNING
    assert "Force-carbonate it in a keg, or leave it still" in must.PRIMING_STABILISED_WARNING

    # A fermentable sweetener that can ferment again: it over-carbonates.
    assert must.priming_warning(batch(rows=[sweet])) == must.PRIMING_OVERCARBONATION_WARNING
    campden_only = batch(stabilised, [sweet], inventory_miscs=[CAMPDEN])
    assert must.priming_warning(campden_only) == must.PRIMING_OVERCARBONATION_WARNING
    assert must.PRIMING_OVERCARBONATION_WARNING == (
        "Priming this cider over-carbonates it: the yeast ferments the sweetener "
        "along with the priming sugar, well past the target, and bottles can "
        "burst. Stabilise it with sorbate and force-carbonate it in a keg, or "
        "sweeten with something the yeast leaves alone."
    )

    # Nothing to say: a dry cider, one sweetened with what the yeast leaves
    # alone, one given sulphite only, and any beer.
    assert must.priming_warning(batch()) is None
    assert must.priming_warning(batch(rows=[row(not_fermentable=True)])) is None
    assert must.priming_warning(batch(stabilised, inventory_miscs=[CAMPDEN])) is None
    assert must.priming_warning(batch(stabilised, beverage_type="beer")) is None


# --- what a batch says about itself --------------------------------------------


def test_a_beer_has_no_finishing():
    assert must.finishing_for_batch(batch(beverage_type="beer")) is None
    assert must.finishing_for_batch(batch(beverage_type=None)) is None
    assert must.back_sweetening_for_batch(
        batch([step("back_sweeten")], beverage_type="beer")
    ) is None


def test_the_volume_before_is_the_records_then_the_packaged_volume():
    steps = [step("back_sweeten", gravity_before=1.000)]
    volumes = dict(packaged_volume_l=18.5, fermenter_volume_l=20.5)

    packaged = must.finishing_for_batch(batch(steps, **volumes))
    assert packaged["volume_before_l"] == 18.5

    own = [step("back_sweeten", gravity_before=1.000, volume_before_l=19.0)]
    assert must.finishing_for_batch(batch(own, **volumes))["volume_before_l"] == 19.0

    not_packaged = must.finishing_for_batch(batch(steps, fermenter_volume_l=20.5))
    assert not_packaged["volume_before_l"] == 20.5


def test_a_cider_nothing_was_done_to():
    result = must.finishing_for_batch(batch(measured_fg=0.998, fermenter_volume_l=20.5))

    assert result == {
        "stabilised": False,
        "sorbate": None,
        "stabilised_at": None,
        "stabilise_wait_until": None,
        "back_sweetened": False,
        "back_sweetened_at": None,
        "gravity_before": None,
        "gravity_after": None,
        "volume_before_l": 20.5,
        "volume_added_l": 0.0,
        "sweeteners": [],
        "fermented_abv": 6.83,
        "final_abv": 6.83,
        "refermentation_risk": False,
        "warning": None,
        "priming_warning": None,
    }


def test_a_cider_with_no_gravities_has_no_abv_and_its_size_as_the_volume():
    result = must.finishing_for_batch(batch(measured_og=None))

    assert result["fermented_abv"] is None
    assert result["final_abv"] is None
    assert result["volume_before_l"] == 20.0


def test_a_stabilised_and_back_sweetened_cider():
    stabilised = SWEETENED - timedelta(hours=26)
    steps = [
        step("pitch", SWEETENED - timedelta(days=20)),
        step("stabilise", stabilised, wait_hours=24.0, gravity_before=1.000),
        step(
            "back_sweeten", gravity_before=1.000, gravity_after=1.004,
            volume_before_l=19.0,
        ),
    ]
    rows = [
        row(stage=None, amount=20.0, id=1),
        row(amount=1.0, id=7),
        row("Xylitol", amount=0.2, amount_is_weight=True, not_fermentable=True, id=8),
    ]

    result = must.finishing_for_batch(
        batch(steps, rows, measured_fg=1.004, fermenter_volume_l=20.5)
    )

    assert result == {
        "stabilised": True,
        "sorbate": None,
        "stabilised_at": stabilised,
        "stabilise_wait_until": stabilised + timedelta(hours=24),
        "back_sweetened": True,
        "back_sweetened_at": SWEETENED,
        "gravity_before": 1.000,
        "gravity_after": 1.004,
        "volume_before_l": 19.0,
        "volume_added_l": 1.0,
        "sweeteners": [
            {"id": 7, "name": "Apple juice", "amount": 1.0, "unit": "L", "fermentable": True},
            {"id": 8, "name": "Xylitol", "amount": 0.2, "unit": "kg", "fermentable": False},
        ],
        "fermented_abv": 6.56,
        "final_abv": 6.23,
        "refermentation_risk": False,
        "warning": None,
        # Stabilised, so priming sugar would not carbonate it.
        "priming_warning": must.PRIMING_STABILISED_WARNING,
    }


def test_a_sweetened_cider_that_was_not_stabilised_says_so():
    result = must.finishing_for_batch(
        batch([step("back_sweeten", gravity_before=1.000)], [row()])
    )

    assert result["stabilised"] is False
    assert result["refermentation_risk"] is True
    assert result["warning"] == must.REFERMENTATION_WARNING
    assert result["priming_warning"] == must.PRIMING_OVERCARBONATION_WARNING
    # No volume on the record or the batch's fermenter: the batch size.
    assert result["volume_before_l"] == 20.0
    assert result["final_abv"] == round(6.5625 * 20 / 21, 2)


def test_the_volume_before_falls_back_from_the_record_to_the_fermenter():
    sweetened = batch(
        [step("back_sweeten", gravity_before=1.000)], [row()], fermenter_volume_l=20.5
    )

    assert must.finishing_for_batch(sweetened)["volume_before_l"] == 20.5


def test_the_latest_back_sweetening_is_the_one_read():
    steps = [
        step("back_sweeten", SWEETENED, gravity_before=1.000, id=1),
        step("back_sweeten", SWEETENED + timedelta(days=2), gravity_before=1.002, id=2),
    ]

    event = must.back_sweetening_for_batch(batch(steps, [row()]))

    assert event.done_at == SWEETENED + timedelta(days=2)
    assert event.gravity_before == 1.002


def test_a_back_sweetening_without_a_gravity_before_has_no_abv():
    result = must.finishing_for_batch(batch([step("back_sweeten")], [row()]))

    assert result["back_sweetened"] is True
    assert result["fermented_abv"] is None
    assert result["final_abv"] is None


# --- the helper: how much juice for a target ----------------------------------


def test_juice_for_a_target_gravity_is_a_blend_by_volume():
    plan = must.back_sweeten_plan(19, 1.000, juice_gravity=1.048, target_gravity=1.004)

    assert plan == {
        "juice_l": 1.73, "gravity_after": 1.004, "abv_now": None, "abv_after": None,
    }


def test_the_plan_carries_the_abv_before_and_after_when_there_is_an_og():
    plan = must.back_sweeten_plan(
        19, 1.000, juice_gravity=1.048, original_gravity=1.050, target_gravity=1.006
    )

    assert plan["juice_l"] == 2.71
    assert plan["gravity_after"] == 1.006
    assert plan["abv_now"] == pytest.approx(calculate_abv(1.050, 1.000), abs=0.005)
    # The same dilution the batch's final ABV uses.
    assert plan["abv_after"] == pytest.approx(
        must.final_abv(must.fermented_abv(1.050, 1.000), 19, 2.71), abs=0.005
    )


def test_juice_for_a_target_abv_is_the_dilution_turned_around():
    plan = must.back_sweeten_plan(19, 1.000, original_gravity=1.050, target_abv=6)

    assert plan["juice_l"] == 1.78
    assert plan["abv_after"] == pytest.approx(6.0, abs=0.005)
    # No juice gravity given: the amount still stands, the gravity is not guessed.
    assert plan["gravity_after"] is None

    with_juice = must.back_sweeten_plan(
        19, 1.000, juice_gravity=1.048, original_gravity=1.050, target_abv=6
    )
    assert with_juice["gravity_after"] == 1.0041


@pytest.mark.parametrize(
    "arguments, sentence",
    [
        (dict(juice_gravity=1.048, target_gravity=1.000), "not above the gravity"),
        (dict(juice_gravity=1.048, target_gravity=0.999), "not above the gravity"),
        (dict(juice_gravity=1.048, target_gravity=1.048), "not sweeter than the target"),
        (dict(juice_gravity=1.048, target_gravity=1.060), "not sweeter than the target"),
        (dict(target_gravity=1.004), "needs the gravity of the juice"),
        (dict(target_abv=6), "needs the measured OG"),
        (dict(original_gravity=1.000, target_abv=6), "needs the measured OG"),
        (
            dict(original_gravity=1.050, target_abv=must.fermented_abv(1.050, 1.000)),
            "juice can only thin it",
        ),
        (dict(original_gravity=1.050, target_abv=7), "juice can only thin it"),
        (dict(juice_gravity=1.048), "one of the two"),
        (dict(juice_gravity=1.048, target_gravity=1.004, target_abv=6), "one of the two"),
    ],
)
def test_a_target_no_amount_of_juice_reaches_is_refused_with_its_sentence(
    arguments, sentence
):
    with pytest.raises(ValueError, match=sentence):
        must.back_sweeten_plan(19, 1.000, **arguments)
