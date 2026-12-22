"""The carbonation estimate's maths (``modules/carbonation_estimate``), no
database.

A model, not a measurement, so what is held down here is the model as it is
documented: the equilibrium is the existing ASBC regression and nothing else;
a keg closes the gap with a 3-day time constant, piece by piece between
readings; bottles rise to the priming target, slower when colder; "ready" is
within 0.1 volumes of the target; and the CO2 the beer starts with is the
equilibrium at the warm end of fermentation.
"""

import math
from datetime import datetime, timedelta, timezone

import pytest

from modules import carbonation_estimate as ce
from modules import fermentation_plan
from modules.brewing_calculations import (
    PSI_TO_BAR,
    calculate_carbonation,
    co2_volumes_from_pressure,
)

UTC = timezone.utc
KEGGED = datetime(2026, 3, 21, 14, 30, tzinfo=UTC)


def days(n):
    return timedelta(days=n)


def hours(n):
    return timedelta(hours=n)


# -- equilibrium ---------------------------------------------------------------


def test_the_equilibrium_is_the_existing_regression():
    for temperature, psi in ((3, 11), (19.5, 10), (20, 0), (5, 15)):
        assert ce.equilibrium_volumes(temperature, psi) == pytest.approx(
            co2_volumes_from_pressure(psi, temperature)
        )


def test_the_equilibrium_never_leaves_what_the_regression_answers():
    # A gauge reads no less than zero, and the fit covers -10 to 50 C.
    assert ce.equilibrium_volumes(20, -3) == ce.equilibrium_volumes(20, 0)
    assert ce.equilibrium_volumes(70, 5) == ce.equilibrium_volumes(50, 5)
    assert ce.equilibrium_volumes(50, 0) >= 0


def test_the_target_pressure_is_the_calculator_s_and_never_negative():
    assert ce.pressure_for_volumes(3, 2.5) == pytest.approx(
        calculate_carbonation(3, 2.5)["psi"]
    )
    # Cold beer already holds 1 volume without pressure: nothing to set.
    assert ce.pressure_for_volumes(2, 1.0) == 0


# -- kegs ----------------------------------------------------------------------


def test_the_keg_s_time_constant_is_three_days():
    """About 90 % of the gap in a week and 96 % in ten days."""
    assert ce.KEG_TIME_CONSTANT_DAYS == 3.0
    piece = ce.keg_pieces(KEGGED, 1.0, [], temperature_c=3, pressure_psi=11)[0]
    gap = piece.equilibrium - 1.0
    closed = lambda d: (piece.volumes_after(d) - 1.0) / gap  # noqa: E731
    assert closed(7) == pytest.approx(0.903, abs=0.001)
    assert closed(10) == pytest.approx(0.964, abs=0.001)


def test_a_keg_with_less_in_it_has_a_shorter_time_constant():
    """It scales with the depth of the beer; a corny is as wide at every size."""
    full = ce.KEG_TIME_CONSTANT_DAYS
    assert ce.keg_time_constant(19, 19) == full
    assert ce.keg_time_constant(9.5, 19) == pytest.approx(full / 2)
    # 9.5 L is as deep in a 9.5 L corny as in a 19 L one.
    assert ce.keg_time_constant(9.5, 9.5) == pytest.approx(full / 2)
    assert ce.keg_time_constant(5, 9.5) == pytest.approx(full * 5 / 19)
    # A larger keg is another shape: its fill fraction stands in.
    assert ce.keg_time_constant(50, 50) == full
    assert ce.keg_time_constant(25, 50) == pytest.approx(full / 2)
    # A floor, and the full keg's figure when nothing is known.
    assert ce.keg_time_constant(0.5, 19) == ce.KEG_MIN_TIME_CONSTANT_DAYS
    assert 0 < ce.KEG_MIN_TIME_CONSTANT_DAYS < full / 2
    for volume, size in ((None, 19), (19, None), (0, 19), (19, 0), (None, None)):
        assert ce.keg_time_constant(volume, size) == full


def test_a_half_full_keg_is_ready_in_half_the_time():
    full = ce.keg_pieces(KEGGED, 1.3, [], temperature_c=3, pressure_psi=11)
    half = ce.keg_pieces(
        KEGGED, 1.3, [], temperature_c=3, pressure_psi=11,
        tau_days=ce.keg_time_constant(9.5, 19),
    )
    # The same equilibrium and the same start: only the pace differs.
    assert half[0].equilibrium == full[0].equilibrium
    assert half[0].start_volumes == full[0].start_volumes == 1.3
    assert half[0].tau_days == 1.5
    full_days = (ce.ready_time(full, 2.5) - KEGGED) / days(1)
    half_days = (ce.ready_time(half, 2.5) - KEGGED) / days(1)
    assert half_days == pytest.approx(full_days / 2)
    a_day_in = KEGGED + days(1)
    assert ce.volumes_at(half, a_day_in) > ce.volumes_at(full, a_day_in)


def test_a_quicker_keg_s_curve_can_be_drawn_as_far_as_the_slowest_one_s():
    full = ce.summarise(
        "keg",
        ce.keg_pieces(KEGGED, 1.3, [], temperature_c=3, pressure_psi=11),
        2.5,
        KEGGED + days(1),
    )
    end = full["curve"][-1]["time"]
    pieces = ce.keg_pieces(
        KEGGED, 1.3, [], temperature_c=3, pressure_psi=11, tau_days=1.5
    )
    alone = ce.summarise("keg", pieces, 2.5, KEGGED + days(1))
    together = ce.summarise("keg", pieces, 2.5, KEGGED + days(1), draw_until=end)
    assert alone["curve"][-1]["time"] == alone["ready_at"] < end
    assert together["curve"][-1]["time"] == end
    # Only the drawing changes.
    for key in ("current_volumes", "ready_at", "outcome", "time_constant_days"):
        assert together[key] == alone[key]


def test_a_keg_approaches_the_equilibrium_of_its_conditions():
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=11)
    equilibrium = co2_volumes_from_pressure(11, 3)
    assert ce.volumes_at(pieces, KEGGED) == pytest.approx(1.4)
    assert ce.volumes_at(pieces, KEGGED - days(1)) == pytest.approx(1.4)
    one_day = equilibrium + (1.4 - equilibrium) * math.exp(-1 / 3)
    assert ce.volumes_at(pieces, KEGGED + days(1)) == pytest.approx(one_day)
    assert ce.volumes_at(pieces, KEGGED + days(60)) == pytest.approx(
        equilibrium, abs=1e-6
    )


def test_each_reading_starts_a_new_piece_and_carries_what_it_leaves_out():
    readings = [
        # Pressure only: the temperature stays the batch's 3 C.
        ce.Reading(KEGGED + days(2), pressure_psi=30.0),
        # Temperature only: the pressure stays the 30 psi just read.
        ce.Reading(KEGGED + days(3), temperature_c=10.0),
        # Nothing the keg is judged by: no new piece.
        ce.Reading(KEGGED + days(4)),
        # Before the beer was kegged: not the keg's reading.
        ce.Reading(KEGGED - hours(3), temperature_c=19.0, pressure_psi=0.0),
    ]
    pieces = ce.keg_pieces(KEGGED, 1.4, readings, temperature_c=3, pressure_psi=11)

    assert [(p.temperature_c, p.pressure_psi, p.source) for p in pieces] == [
        (3, 11, "record"),
        (3, 30.0, "reading"),
        (10.0, 30.0, "reading"),
    ]
    # Continuous where the pieces meet.
    first = pieces[0].volumes_after(2)
    assert pieces[1].start_volumes == pytest.approx(first)
    assert pieces[2].start_volumes == pytest.approx(pieces[1].volumes_after(1))
    assert pieces[1].equilibrium == pytest.approx(co2_volumes_from_pressure(30, 3))
    assert pieces[2].equilibrium == pytest.approx(co2_volumes_from_pressure(30, 10))
    # The projection holds the last conditions.
    assert ce.volumes_at(pieces, KEGGED + days(90)) == pytest.approx(
        pieces[2].equilibrium, abs=1e-6
    )


def test_ready_is_the_first_moment_within_a_tenth_of_the_target():
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=11)
    equilibrium = pieces[0].equilibrium
    ready = ce.ready_time(pieces, 2.5)
    expected = -3.0 * math.log((2.4 - equilibrium) / (1.4 - equilibrium))
    assert (ready - KEGGED).total_seconds() / 86400 == pytest.approx(expected)
    assert 7.0 < expected < 7.5
    assert ce.volumes_at(pieces, ready) == pytest.approx(2.4)


def test_a_beer_that_starts_at_the_target_is_ready_at_once():
    pieces = ce.keg_pieces(KEGGED, 2.45, [], temperature_c=3, pressure_psi=11)
    assert ce.ready_time(pieces, 2.5) == KEGGED


def test_a_keg_that_settles_short_has_no_ready_date():
    # 7 psi at 3 C settles near 2.1 volumes: never within 0.1 of 2.5.
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=7)
    summary = ce.summarise("keg", pieces, 2.5, KEGGED + days(2))
    assert summary["outcome"] == "short"
    assert summary["ready_at"] is None
    assert summary["settles_at_volumes"] == pytest.approx(
        co2_volumes_from_pressure(7, 3)
    )
    assert summary["settles_at_volumes"] < 2.4
    # Drawn until it has all but settled, so the plateau shows.
    assert summary["curve"][-1]["time"] == KEGGED + days(15)


def test_a_keg_heading_well_past_the_target_is_flagged():
    # 30 psi at 3 C settles near 4.4 volumes.
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=30)
    summary = ce.summarise("keg", pieces, 2.5, KEGGED + hours(6))
    assert summary["outcome"] == "over"
    assert summary["settles_at_volumes"] > 2.8
    # It still passes through the target on the way: that is when to act.
    assert summary["ready_at"] is not None
    assert ce.volumes_at(pieces, summary["ready_at"]) == pytest.approx(2.4)


def test_the_summary_is_for_now_and_the_curve_runs_to_the_ready_date():
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=11)
    now = KEGGED + days(1)
    summary = ce.summarise("keg", pieces, 2.5, now)

    assert summary["outcome"] == "carbonating"
    assert summary["current_volumes"] == pytest.approx(ce.volumes_at(pieces, now))
    assert summary["percent"] == pytest.approx(summary["current_volumes"] / 2.5 * 100)
    assert summary["time_constant_days"] == 3.0
    assert summary["conditions"] == {
        "temperature_c": 3,
        "pressure_psi": 11,
        "source": "record",
    }
    curve = summary["curve"]
    assert curve[0] == {"time": KEGGED, "volumes": pytest.approx(1.4)}
    assert curve[-1]["time"] == summary["ready_at"]
    assert [p["time"] for p in curve] == sorted(p["time"] for p in curve)
    assert all(a["volumes"] <= b["volumes"] for a, b in zip(curve, curve[1:]))
    assert len(curve) <= 245

    later = ce.summarise("keg", pieces, 2.5, KEGGED + days(20))
    assert later["outcome"] == "ready"
    assert later["curve"][-1]["time"] == KEGGED + days(20)


def test_without_a_known_end_the_summary_is_for_the_end_of_the_curve():
    """A finished batch whose history does not say when it left conditioning."""
    pieces = ce.keg_pieces(KEGGED, 1.4, [], temperature_c=3, pressure_psi=11)
    summary = ce.summarise("keg", pieces, 2.5, None)
    assert summary["as_of"] == summary["ready_at"]
    assert summary["outcome"] == "ready"
    assert summary["current_volumes"] == pytest.approx(2.4)


def test_the_curve_has_a_point_where_the_conditions_change():
    change = KEGGED + days(2) + timedelta(minutes=7)
    pieces = ce.keg_pieces(
        KEGGED, 1.4, [ce.Reading(change, pressure_psi=20.0)], 3, 11
    )
    times = [t for t, _ in ce.sample(pieces, KEGGED + days(6))]
    assert change in times
    assert times[0] == KEGGED and times[-1] == KEGGED + days(6)


# -- bottles -------------------------------------------------------------------


def test_bottles_take_five_days_at_twenty_degrees_and_longer_when_colder():
    assert ce.bottle_time_constant(20) == 5.0
    # Not credited as faster when warmer.
    assert ce.bottle_time_constant(25) == 5.0
    # Twice as long for every 8 C colder.
    assert ce.bottle_time_constant(12) == pytest.approx(10.0)
    assert ce.bottle_time_constant(16) == pytest.approx(5.0 * math.sqrt(2))
    # Too cold to carbonate at all.
    assert ce.bottle_time_constant(11.9) is None


def test_bottles_rise_from_the_residual_to_the_priming_target():
    start = ce.bottling_co2(18.0)
    assert start.volumes == pytest.approx(co2_volumes_from_pressure(0, 18))
    assert (start.temperature_source, start.pressure_source) == ("bottling", "none")

    pieces = ce.bottle_pieces(KEGGED, start.volumes, 2.3, [], temperature_c=20)
    assert pieces[0].pressure_psi is None
    after_five = 2.3 + (start.volumes - 2.3) * math.exp(-1)
    assert ce.volumes_at(pieces, KEGGED + days(5)) == pytest.approx(after_five)

    summary = ce.summarise("bottles", pieces, 2.3, KEGGED + days(3))
    assert summary["outcome"] == "carbonating"
    ready_after = (summary["ready_at"] - KEGGED).total_seconds() / 86400
    assert ready_after == pytest.approx(-5 * math.log(0.1 / (2.3 - start.volumes)))
    assert ce.summarise("bottles", pieces, 2.3, KEGGED + days(30))["outcome"] == "ready"


def test_bottles_ignore_pressure_and_stall_in_the_cold():
    readings = [
        ce.Reading(KEGGED + days(2), pressure_psi=12.0),
        ce.Reading(KEGGED + days(4), temperature_c=8.0),
    ]
    pieces = ce.bottle_pieces(KEGGED, 0.8, 2.3, readings, temperature_c=20)
    # The pressure reading changed nothing; the cold one stopped the yeast.
    assert [p.temperature_c for p in pieces] == [20, 8.0]
    reached = ce.volumes_at(pieces, KEGGED + days(4))
    assert ce.volumes_at(pieces, KEGGED + days(40)) == pytest.approx(reached)

    summary = ce.summarise("bottles", pieces, 2.3, KEGGED + days(6))
    assert summary["outcome"] == "too_cold"
    assert summary["ready_at"] is None
    assert summary["time_constant_days"] is None
    assert summary["conditions"]["pressure_psi"] is None


def test_bottles_already_at_the_target_do_not_lose_co2():
    pieces = ce.bottle_pieces(KEGGED, 2.6, 2.3, [], temperature_c=20)
    assert ce.volumes_at(pieces, KEGGED + days(10)) == pytest.approx(2.6)


# -- where it starts -----------------------------------------------------------

PITCH = KEGGED - days(14)
PROFILE = [
    {"step_order": 1, "name": "Primary", "temperature": 18.0, "duration_days": 5,
     "ramp_days": 0, "pressure_psi": 10.0},
    {"step_order": 2, "name": "Dry hop", "temperature": 20.0, "duration_days": 5,
     "ramp_days": 1, "pressure_psi": 12.0},
    {"step_order": 3, "name": "Cold crash", "temperature": 2.0, "duration_days": 3,
     "ramp_days": 1, "pressure_psi": 15.0},
]


def fermentation(crash_days=3.5, warm=19.5, cold=5.0, spike=None):
    """Hourly readings: warm, then chilled for ``crash_days`` before kegging."""
    readings = []
    moment = PITCH
    crash = KEGGED - days(crash_days)
    while moment < KEGGED:
        if moment < crash:
            temperature = warm
        else:
            # Down to the cold level within twelve hours.
            fallen = min((moment - crash) / hours(12), 1.0)
            temperature = warm - (warm - cold) * fallen
        if spike and spike[0] <= moment < spike[0] + hours(2):
            temperature = spike[1]
        readings.append(ce.Reading(moment, temperature_c=temperature))
        moment += hours(1)
    return readings


def test_the_start_is_the_equilibrium_at_the_warm_end_of_fermentation():
    steps = fermentation_plan.lay_out(PROFILE, PITCH)
    start = ce.starting_co2(fermentation(), KEGGED, steps)

    # The warm 19.5 C, not the 5 C of the cold crash, at the plan's pressure
    # for the step the beer was in then.
    assert start.temperature_c == 19.5
    assert start.temperature_source == "readings"
    assert (start.pressure_psi, start.pressure_source) == (12.0, "plan")
    assert start.volumes == pytest.approx(co2_volumes_from_pressure(12.0, 19.5))


def test_the_warmest_reading_of_the_warm_end_counts():
    spike = (KEGGED - days(4), 22.5)
    start = ce.starting_co2(fermentation(spike=spike), KEGGED, [])
    assert start.temperature_c == 22.5
    # No plan and no gauge reading: an airlock.
    assert (start.pressure_psi, start.pressure_source) == (0.0, "none")
    assert start.volumes == pytest.approx(co2_volumes_from_pressure(0, 22.5))


def test_a_spike_before_the_warm_end_does_not_count():
    spike = (KEGGED - days(9), 25.0)
    start = ce.starting_co2(fermentation(spike=spike), KEGGED, [])
    assert start.temperature_c == 19.5


def test_without_a_cold_crash_the_warm_end_runs_up_to_packaging():
    readings = fermentation(crash_days=0, warm=12.0)
    readings.append(ce.Reading(KEGGED - hours(2), temperature_c=13.0))
    start = ce.starting_co2(readings, KEGGED, [])
    assert start.temperature_c == 13.0


def test_a_gauge_reading_from_the_warm_end_beats_the_plan():
    steps = fermentation_plan.lay_out(PROFILE, PITCH)
    readings = fermentation() + [
        ce.Reading(KEGGED - days(6), pressure_psi=0.69 / PSI_TO_BAR),
        ce.Reading(KEGGED - days(5), pressure_psi=0.80 / PSI_TO_BAR),
        # Read during the cold crash: not the pressure the warm beer was at.
        ce.Reading(KEGGED - days(1), pressure_psi=1.2 / PSI_TO_BAR),
    ]
    start = ce.starting_co2(readings, KEGGED, steps)
    assert start.pressure_source == "reading"
    assert start.pressure_psi == pytest.approx(0.80 / PSI_TO_BAR)


def test_readings_after_packaging_are_not_fermentation():
    readings = fermentation() + [ce.Reading(KEGGED + hours(1), temperature_c=30.0)]
    assert ce.starting_co2(readings, KEGGED, []).temperature_c == 19.5


def test_without_readings_the_plan_s_warmest_step_is_used():
    steps = fermentation_plan.lay_out(PROFILE, PITCH)
    start = ce.starting_co2([], KEGGED, steps)
    assert (start.temperature_c, start.temperature_source) == (20.0, "plan")
    assert (start.pressure_psi, start.pressure_source) == (12.0, "plan")

    # A plan with no pitch time has no dates, and is still the profile.
    undated = fermentation_plan.lay_out(PROFILE, None)
    assert ce.starting_co2([], KEGGED, undated).temperature_c == 20.0


def test_with_nothing_to_go_by_it_is_twenty_degrees_and_an_airlock():
    start = ce.starting_co2([], KEGGED, [])
    assert (start.temperature_c, start.temperature_source) == (20.0, "default")
    assert (start.pressure_psi, start.pressure_source) == (0.0, "none")
    assert start.volumes == pytest.approx(co2_volumes_from_pressure(0, 20))


def test_a_reading_row_s_bar_is_read_as_psi():
    class Row:
        timestamp = datetime(2026, 3, 21, 15, 0)  # naive, as SQLite returns it
        temperature = 3.0
        pressure_bar = 0.758

    reading = ce.reading_from_row(Row())
    assert reading.time == datetime(2026, 3, 21, 15, 0, tzinfo=UTC)
    assert reading.pressure_psi == pytest.approx(0.758 / PSI_TO_BAR)
    assert reading.temperature_c == 3.0
