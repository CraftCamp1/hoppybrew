"""The fermentation plan maths (``modules/fermentation_plan``), no database.

Uses batch 34's real plan (profile 103, agreed 7 Dec 2026): primary 18 C for 4
days, a 1-day ramp to 20 C held 2 days, dry hop 4 days at 20 C, a 1-day ramp
to a 2 C cold crash held 2 days, then keg at 3 C for 7 days; pressures in psi.
"""

from datetime import datetime, timedelta, timezone

import pytest

from modules import fermentation_plan as fp

UTC = timezone.utc
PITCH = datetime(2026, 12, 7, 17, 45, tzinfo=UTC)

BATCH_34 = [
    {"step_order": 1, "name": "Primary", "step_type": "primary", "temperature": 18.0,
     "duration_days": 4, "ramp_days": 0, "pressure_psi": 10.0, "notes": "Yeast eats most of the sugar."},
    {"step_order": 2, "name": "Free rise / clean-up", "step_type": "primary", "temperature": 20.0,
     "duration_days": 2, "ramp_days": 1, "pressure_psi": 12.0, "notes": "Clean up diacetyl."},
    {"step_order": 3, "name": "Dry hop", "step_type": "dry hop", "temperature": 20.0,
     "duration_days": 4, "ramp_days": 0, "pressure_psi": 10.0, "notes": None},
    {"step_order": 4, "name": "Cold crash", "step_type": "cold crash", "temperature": 2.0,
     "duration_days": 2, "ramp_days": 1, "pressure_psi": 15.0, "notes": None},
    {"step_order": 5, "name": "Keg & carbonate", "step_type": "carbonation", "temperature": 3.0,
     "duration_days": 7, "ramp_days": 0, "pressure_psi": 13.0, "notes": None},
]


def days(n):
    return timedelta(days=n)


def test_steps_ramp_then_hold_from_the_pitch_time():
    planned = fp.lay_out(BATCH_34, PITCH)

    assert [s.name for s in planned] == [
        "Primary", "Free rise / clean-up", "Dry hop", "Cold crash", "Keg & carbonate",
    ]
    primary, free_rise, dry_hop, crash, keg = planned
    assert (primary.start, primary.end) == (PITCH, PITCH + days(4))
    # The ramp comes first and adds to the step's length.
    assert free_rise.start == PITCH + days(4)
    assert free_rise.hold_start == PITCH + days(5)
    assert free_rise.end == PITCH + days(7)
    assert free_rise.total_days == 3
    assert dry_hop.start == dry_hop.hold_start == PITCH + days(7)
    assert crash.hold_start == PITCH + days(12)
    assert keg.end == PITCH + days(21)


def test_the_first_steps_ramp_is_ignored():
    """Nothing to ramp from: the wort is pitched at whatever it is."""
    steps = [dict(BATCH_34[0], ramp_days=3)]
    (only,) = fp.lay_out(steps, PITCH)
    assert only.ramp_days == 0
    assert only.end == PITCH + days(4)


def test_steps_are_ordered_by_step_order_not_by_list_order():
    planned = fp.lay_out(list(reversed(BATCH_34)), PITCH)
    assert planned[0].name == "Primary"


def test_pressure_is_given_in_bar_as_well():
    (primary, *_rest) = fp.lay_out(BATCH_34, PITCH)
    assert primary.pressure_bar == pytest.approx(0.69, abs=0.005)


def test_without_a_pitch_time_there_are_steps_but_no_dates():
    plan = fp.build_plan(BATCH_34, None, PITCH)
    assert plan["status"] == "not_started"
    assert len(plan["steps"]) == 5
    assert all(s["start"] is None for s in plan["steps"])
    assert plan["target"] == []
    assert plan["current_index"] is None
    # What comes first is still known, just not when.
    assert plan["next_index"] == 0 and plan["next_starts_at"] is None


def test_without_steps_there_is_no_plan():
    plan = fp.build_plan([], PITCH, PITCH)
    assert plan["status"] == "no_profile"
    assert plan["steps"] == [] and plan["target"] == []


def test_before_the_pitch_the_first_step_is_next():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH - timedelta(hours=1))
    assert plan["status"] == "not_started"
    assert plan["current_index"] is None
    assert plan["next_index"] == 0
    assert plan["next_starts_at"] == PITCH


def test_on_the_evening_of_the_pitch_it_is_day_1_of_primary():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH + timedelta(hours=2))
    assert plan["status"] == "in_progress"
    assert plan["current_index"] == 0
    assert plan["day_of_step"] == 1
    assert plan["current_phase"] == "hold"
    assert plan["next_index"] == 1
    assert plan["next_starts_at"] == PITCH + days(4)


def test_during_a_ramp_the_phase_says_so():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH + days(4) + timedelta(hours=6))
    assert plan["current_index"] == 1
    assert plan["current_phase"] == "ramp"
    assert plan["day_of_step"] == 1


def test_day_of_step_counts_from_the_step_start():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH + days(9) + timedelta(hours=1))
    assert plan["current_index"] == 2  # dry hop, 7 -> 11 days
    assert plan["day_of_step"] == 3


def test_a_step_boundary_belongs_to_the_next_step():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH + days(4))
    assert plan["current_index"] == 1


def test_after_the_last_step_the_plan_is_complete():
    plan = fp.build_plan(BATCH_34, PITCH, PITCH + days(30))
    assert plan["status"] == "complete"
    assert plan["current_index"] is None
    assert plan["next_index"] is None
    assert plan["ends_at"] == PITCH + days(21)


def test_naive_datetimes_are_utc():
    naive = PITCH.replace(tzinfo=None)
    plan = fp.build_plan(BATCH_34, naive, PITCH + timedelta(hours=1))
    assert plan["started_at"] == PITCH
    assert plan["current_index"] == 0


def test_the_target_ramps_temperature_and_steps_pressure():
    target = fp.target_series(fp.lay_out(BATCH_34, PITCH))
    temps = [(p["time"], p["temperature_c"]) for p in target]

    # Primary: flat at 18.
    assert temps[0] == (PITCH, 18.0)
    assert temps[1] == (PITCH + days(4), 18.0)
    # Free rise starts at 18 (ramp start) and reaches 20 one day later.
    assert (PITCH + days(4), 18.0) in temps[2:3]
    assert (PITCH + days(5), 20.0) in temps
    # The cold crash ramps down from 20 to 2 over a day.
    assert (PITCH + days(11), 20.0) in temps
    assert (PITCH + days(12), 2.0) in temps
    # Keg has no ramp: a vertical step from 2 to 3 at its start.
    assert (PITCH + days(14), 2.0) in temps
    assert (PITCH + days(14), 3.0) in temps
    assert temps[-1] == (PITCH + days(21), 3.0)

    # Pressure changes at each step's start, already on the ramp-start point.
    at_free_rise = [p for p in target if p["time"] == PITCH + days(4) and p["step_index"] == 1]
    assert at_free_rise and at_free_rise[0]["pressure_psi"] == 12.0
    assert at_free_rise[0]["pressure_bar"] == pytest.approx(0.83, abs=0.005)


def test_a_step_without_a_temperature_leaves_a_gap_not_a_zero():
    steps = [BATCH_34[0], dict(BATCH_34[1], temperature=None)]
    target = fp.target_series(fp.lay_out(steps, PITCH))
    free_rise = [p for p in target if p["step_index"] == 1]
    # The ramp start still holds the previous temperature; its hold is unknown.
    assert free_rise[0]["temperature_c"] == 18.0
    assert all(p["temperature_c"] is None for p in free_rise[1:])


def test_orm_like_objects_and_decimal_strings_are_accepted():
    class Row:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    rows = [Row(**{**s, "temperature": str(s["temperature"])}) for s in BATCH_34]
    planned = fp.lay_out(rows, PITCH)
    assert planned[0].temperature_c == 18.0
