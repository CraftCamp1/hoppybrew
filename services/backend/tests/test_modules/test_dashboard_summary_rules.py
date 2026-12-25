"""The control-room rules, without a database (``modules/dashboard_summary``).

Numbers are batch 34's where they matter: pitched 7 Dec 2026 ~17:45 UTC, OG
1.060, primary at 18 C, two iSpindels reporting every 900 s.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from modules import dashboard_summary as ds
from modules import fermentation_plan
from modules.must import BackSweetening

UTC = timezone.utc
PITCH = datetime(2026, 12, 7, 17, 45, tzinfo=UTC)
TODAY = date(2026, 12, 8)
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


class Step:
    def __init__(self, order, name, temp, hold, ramp=0, psi=None):
        self.step_order = order
        self.name = name
        self.step_type = "primary"
        self.temperature = temp
        self.duration_days = hold
        self.ramp_days = ramp
        self.pressure_psi = psi
        self.notes = None


STEPS = [
    Step(1, "Primary", 18, 4, psi=10),
    Step(2, "Free rise / clean-up", 20, 1, ramp=1, psi=12),
    Step(3, "Dry hop", 20, 4, psi=10),
]


def plan(now=NOW):
    return fermentation_plan.build_plan(STEPS, PITCH, now)


def reading(minutes_ago, gravity=1.050, temperature=18.0, angle=60.0, battery=4.1, interval=900, **kw):
    return ds.Reading(
        time=NOW - timedelta(minutes=minutes_ago),
        gravity=gravity,
        temperature=temperature,
        raw={"angle": angle, "battery": battery, "interval": interval},
        **kw,
    )


def vessel(readings, last_seen_minutes=5, plan_data=None, og=1.060):
    return ds.Vessel(
        device_id=1,
        device_name="iSpindel 1 · FermZilla A",
        device_type="ispindel",
        batch_id=34,
        batch_name="Autumn's Amber",
        batch_status="fermenting",
        last_seen_at=NOW - timedelta(minutes=last_seen_minutes),
        readings=readings,
        plan=plan() if plan_data is None else plan_data,
        og=og,
        og_source="measured",
    )


# --- target interpolation ----------------------------------------------------


def test_target_follows_the_ramp_between_steps():
    target = plan()["target"]
    # Primary holds 18 C for 4 days, then a 1-day ramp to 20 C.
    assert ds.target_at(target, PITCH + timedelta(days=1)) == 18
    assert ds.target_at(target, PITCH + timedelta(days=4, hours=12)) == pytest.approx(19.0)
    assert ds.target_at(target, PITCH + timedelta(days=5, hours=12)) == 20
    # Before the pitch and after the end there is no target.
    assert ds.target_at(target, PITCH - timedelta(hours=1)) is None
    assert ds.target_at(target, PITCH + timedelta(days=30)) is None


# --- vessel tile -------------------------------------------------------------


def test_vessel_reports_step_latest_values_and_derived_figures():
    view = ds.vessel_view(vessel([reading(30, gravity=1.054), reading(15, gravity=1.051, temperature=18.4)]), NOW)
    assert view["step"]["name"] == "Primary"
    assert view["step"]["day"] == 1
    assert view["step"]["days"] == 4
    assert view["gravity"] == 1.051
    assert view["temperature_c"] == 18.4
    assert view["target_temperature_c"] == 18
    assert view["temperature_delta_c"] == pytest.approx(0.4)
    assert view["attenuation_pct"] == pytest.approx(15.0)
    assert view["abv_pct"] == pytest.approx(1.18, abs=0.01)
    assert view["quiet"] is False
    assert view["next_step"]["name"] == "Free rise / clean-up"
    assert len(view["series"]) == 2


def test_flat_and_excluded_readings_never_become_latest_gravity():
    readings = [
        reading(60, gravity=1.052),
        reading(30, gravity=1.140, angle=89.0),  # charging on the bench
        reading(15, gravity=1.000, excluded=True),  # the brewer hid it
    ]
    view = ds.vessel_view(vessel(readings), NOW)
    assert view["gravity"] == 1.052
    # The flat reading keeps its temperature on the sparkline, not its gravity;
    # the excluded one is not on it at all.
    assert [p["gravity"] for p in view["series"]] == [1.052, None]


def test_sparkline_covers_48_hours_but_latest_can_be_older():
    readings = [reading(60 * 72, gravity=1.030)]
    view = ds.vessel_view(vessel(readings, last_seen_minutes=60 * 72), NOW)
    assert view["series"] == []
    assert view["gravity"] == 1.030


def test_og_missing_means_no_attenuation_rather_than_zero():
    view = ds.vessel_view(vessel([reading(10)], og=None), NOW)
    assert view["attenuation_pct"] is None
    assert view["abv_pct"] is None


def test_a_reading_above_og_is_no_attenuation_never_a_negative_one():
    """#542: 1.064 against an OG of 1.060 used to show -6.7 %."""
    view = ds.vessel_view(vessel([reading(15, gravity=1.064)]), NOW)
    assert view["attenuation_pct"] is None
    assert view["abv_pct"] is None
    assert ds.attenuation_pct(1.054, 1.058) is None


def test_attenuation_and_abv_follow_the_shared_helpers_refusals():
    """``brewing_calculations`` refuses a gravity at or above the OG and an
    OG of 1.000 or less; the dashboard shows no figure for those."""
    assert ds.attenuation_pct(1.054, 1.054) is None
    assert ds.abv_pct(1.054, 1.054) is None
    assert ds.attenuation_pct(1.000, 0.998) is None
    # An ordinary reading is the shared helper's figure, rounded.
    assert ds.attenuation_pct(1.054, 1.012) == 77.8
    assert ds.abv_pct(1.054, 1.012) == 5.51


# --- attention rules ---------------------------------------------------------


def kinds(items):
    return [i["kind"] for i in items]


def test_temperature_within_a_degree_is_not_a_problem():
    readings = [reading(10, temperature=18.9)]
    view = ds.vessel_view(vessel(readings), NOW)
    assert ds.vessel_attention(view, readings, NOW) == []


def test_temperature_off_plan_warns_and_goes_critical_past_three_degrees():
    warm = [reading(10, temperature=19.6)]
    view = ds.vessel_view(vessel(warm), NOW)
    items = ds.vessel_attention(view, warm, NOW)
    assert kinds(items) == ["temperature_off_plan"]
    assert items[0]["severity"] == "warning"
    assert "1.6 °C above plan" in items[0]["title"]
    assert items[0]["link"] == "/batches/34"

    cold = [reading(10, temperature=14.0)]
    view = ds.vessel_view(vessel(cold), NOW)
    item = ds.vessel_attention(view, cold, NOW)[0]
    assert item["severity"] == "critical"
    assert "below plan" in item["title"]


def test_no_temperature_alarm_without_a_running_plan():
    readings = [reading(10, temperature=25.0)]
    view = ds.vessel_view(vessel(readings, plan_data={}), NOW)
    assert "temperature_off_plan" not in kinds(ds.vessel_attention(view, readings, NOW))


def test_quiet_device_uses_the_ntfy_watchers_rule():
    # 900 s interval -> quiet after 45 minutes (three intervals).
    readings = [reading(50)]
    view = ds.vessel_view(vessel(readings, last_seen_minutes=50), NOW)
    items = ds.vessel_attention(view, readings, NOW)
    assert kinds(items) == ["device_quiet"]
    assert "50 min ago" in items[0]["detail"]

    fresh = ds.vessel_view(vessel(readings, last_seen_minutes=40), NOW)
    assert fresh["quiet"] is False


def test_low_battery_and_gravity_jump():
    readings = [reading(30, gravity=1.050, battery=3.5), reading(15, gravity=1.063, battery=3.5)]
    view = ds.vessel_view(vessel(readings), NOW)
    found = kinds(ds.vessel_attention(view, readings, NOW))
    assert "battery_low" in found
    assert "suspicious_reading" in found


def test_a_task_that_runs_for_days_is_overdue_only_after_its_last_day():
    def kinds(start, days):
        task = ds.Task(18, 34, "Conditioning", start, duration_days=days)
        return [i["kind"] for i in ds.task_attention([task], {34: "Red"}, TODAY)]

    assert kinds(TODAY, 14) == ["task_today"]
    assert kinds(TODAY - timedelta(days=2), 14) == []
    assert kinds(TODAY - timedelta(days=13), 14) == []  # its last day
    assert kinds(TODAY - timedelta(days=14), 14) == ["task_overdue"]
    for one_day in (None, 0, 0.5, 1):
        assert kinds(TODAY - timedelta(days=1), one_day) == ["task_overdue"]


def _old_schedule():
    day = TODAY - timedelta(days=1)
    return [
        ds.Task(12, 34, "Brew Day", day, is_milestone=True, milestone_type="brew_day"),
        ds.Task(16, 34, "Sanitation & Cleaning", day),
        ds.Task(17, 34, "Cleanup Day", day),
        ds.Task(21, 34, "Cold crash!", day, is_milestone=True, milestone_type="cold_crash"),
        ds.Task(22, 34, "Kegging Prep", day),
        ds.Task(19, 34, "Kegging Day", day, is_milestone=True, milestone_type="keg_day"),
        ds.Task(24, 34, "Buy new hoses", day),
    ]


@pytest.mark.parametrize(
    "status, left",
    [
        ("planning", [12, 16, 17, 21, 22, 19, 24]),
        ("fermenting", [17, 21, 22, 19, 24]),
        ("conditioning", [17, 24]),
    ],
)
def test_a_batch_that_moved_on_leaves_its_finished_tasks_behind(status, left):
    items = ds.task_attention(_old_schedule(), {34: "Red"}, TODAY, {34: status})
    assert [i["task_id"] for i in items] == left


def test_a_beer_kegged_early_has_no_cold_crash_ahead():
    tasks = [
        ds.Task(21, 34, "Cold Crash", TODAY, is_milestone=True, milestone_type="cold_crash"),
        ds.Task(20, 34, "Ready to Drink", TODAY, is_milestone=True, milestone_type="ready"),
    ]
    rows = ds.upcoming(tasks, {34: "Red"}, TODAY, {34: "conditioning"})
    assert [r["task_id"] for r in rows] == [20]


def test_tasks_overdue_and_today_only_for_ongoing_batches():
    tasks = [
        ds.Task(1, 34, "Cleanup Day", date(2026, 12, 7)),
        ds.Task(2, 34, "Check gravity", TODAY),
        ds.Task(3, 34, "Dry Hop", date(2026, 12, 13), is_milestone=True),
        ds.Task(4, 34, "Done already", date(2026, 12, 6), completed=True),
        ds.Task(5, 99, "Archived batch task", date(2026, 1, 1)),
    ]
    items = ds.task_attention(tasks, {34: "Autumn's Amber"}, TODAY)
    assert [(i["kind"], i["severity"], i["task_id"]) for i in items] == [
        ("task_overdue", "warning", 1),
        ("task_today", "info", 2),
    ]


def test_stale_batches_are_flagged_by_phase():
    batches = [
        ds.Batch(4, "Batch", "conditioning", brew_date=date(2021, 12, 10)),
        ds.Batch(5, "Batch", "planning", brew_date=date(2023, 2, 22)),
        ds.Batch(34, "Autumn's Amber", "fermenting", brew_date=date(2026, 12, 6)),
    ]
    items = ds.stale_attention(batches, TODAY)
    assert [i["batch_id"] for i in items] == [4, 5]
    assert all(i["severity"] == "info" for i in items)


def test_attention_sorted_by_severity():
    items = [
        {"kind": "task_today", "severity": "info"},
        {"kind": "temperature_off_plan", "severity": "critical"},
        {"kind": "device_quiet", "severity": "warning"},
    ]
    assert [i["severity"] for i in ds.sort_attention(items)] == ["critical", "warning", "info"]


# --- next up, pipeline, figures ----------------------------------------------


def test_upcoming_is_the_next_fourteen_days():
    tasks = [
        ds.Task(13, 34, "Dry Hop", date(2026, 12, 13), is_milestone=True, milestone_type="dry_hop"),
        ds.Task(21, 34, "Cold Crash", date(2026, 12, 17), is_milestone=True),
        ds.Task(20, 34, "Ready to Drink", date(2026, 12, 30), is_milestone=True, milestone_type="ready"),
        ds.Task(17, 34, "Cleanup Day", date(2026, 12, 7)),  # overdue: attention, not here
    ]
    rows = ds.upcoming(tasks, {34: "Autumn's Amber"}, TODAY)
    assert [(r["title"], r["days_until"]) for r in rows] == [("Dry Hop", 5), ("Cold Crash", 9)]


def test_pipeline_lists_only_ongoing_batches_with_litres():
    batches = [
        ds.Batch(34, "Autumn's Amber", "fermenting", batch_size=50),
        ds.Batch(4, "Batch", "conditioning", batch_size=50),
        ds.Batch(1, "Done", "complete", batch_size=50),
        ds.Batch(8, "Old", "archived", batch_size=50),
    ]
    lanes = ds.pipeline(batches)
    assert [lane["status"] for lane in lanes] == list(ds.PIPELINE_LANES)
    listed = [b["id"] for lane in lanes for b in lane["batches"]]
    assert listed == [34, 4]
    fermenting = next(lane for lane in lanes if lane["status"] == "fermenting")
    assert fermenting["litres"] == 50


def test_pipeline_says_what_each_batch_makes():
    lanes = ds.pipeline([
        ds.Batch(34, "Autumn's Amber", "fermenting", batch_size=50),
        ds.Batch(35, "House Cider", "fermenting", batch_size=20, beverage_type="cider"),
    ])
    fermenting = next(lane for lane in lanes if lane["status"] == "fermenting")
    assert {b["name"]: b["beverage_type"] for b in fermenting["batches"]} == {
        "Autumn's Amber": "beer", "House Cider": "cider",
    }


def test_pipeline_has_the_colour_of_each_beer():
    lanes = ds.pipeline([
        ds.Batch(34, "Autumn's Amber", "fermenting", est_color=12.5),
        ds.Batch(35, "House Cider", "fermenting", beverage_type="cider"),
    ])
    fermenting = next(lane for lane in lanes if lane["status"] == "fermenting")
    assert {b["id"]: b["est_color"] for b in fermenting["batches"]} == {34: 12.5, 35: None}


def test_figures_count_finished_batches_but_state_sample_sizes():
    batches = [
        ds.Batch(34, "Autumn's Amber", "fermenting", batch_size=50, brew_date=date(2026, 12, 6),
                 measured_og=1.060, recipe_og=1.060, recipe_fg=1.015),
        ds.Batch(30, "Spring Ale", "complete", batch_size=20, brew_date=date(2026, 4, 2),
                 measured_og=1.050, measured_fg=1.010, recipe_og=1.052, recipe_fg=1.012,
                 packaged_volume_l=18),
        ds.Batch(31, "Planned", "planning", batch_size=40, brew_date=date(2026, 12, 20)),
        ds.Batch(2, "Old", "archived", batch_size=50, brew_date=date(2024, 5, 28)),
    ]
    result = ds.figures(batches, {34: date(2026, 12, 30)}, TODAY)
    assert result["litres_ytd"] == 70
    assert result["batches_ytd"] == 2
    assert len(result["litres_by_month"]) == 12
    assert result["litres_by_month"][3] == 20 and result["litres_by_month"][11] == 50
    assert result["next_ready"] == {
        "batch_id": 34, "batch_name": "Autumn's Amber", "beverage_type": "beer",
        "date": date(2026, 12, 30), "days_until": 22,
    }
    # One drink: the totals are its figures, and there is nothing to split.
    assert result["by_type"] == []
    assert result["og"]["sample_size"] == 2
    assert result["og"]["mean_delta"] == pytest.approx(-0.001)
    assert result["fg"]["sample_size"] == 1
    assert result["volume"] == {"sample_size": 1, "mean_delta": -2.0, "last_planned": 20, "last_actual": 18}
    assert result["attenuation"] == {"sample_size": 1, "mean_pct": 80.0}
    assert result["efficiency"] == {"sample_size": 0, "mean_pct": None, "source": "none"}


def test_efficiency_is_the_mean_the_brews_measured():
    # Batch 34 measured 74.2 % (the #534 worked example); batch 30 measured
    # 70.0 %; batch 31 has an OG but no fermenter volume, so no figure; and
    # the planned batch cannot have one.
    batches = [
        ds.Batch(34, "Autumn's Amber", "fermenting", brew_date=date(2026, 12, 6),
                 brewhouse_efficiency_pct=74.2),
        ds.Batch(30, "Spring Ale", "complete", brew_date=date(2026, 4, 2),
                 brewhouse_efficiency_pct=70.0),
        ds.Batch(31, "No volume", "complete", brew_date=date(2026, 5, 2), measured_og=1.05),
        ds.Batch(35, "Planned", "planning"),
    ]
    result = ds.figures(batches, {}, TODAY)
    assert result["efficiency"] == {"sample_size": 2, "mean_pct": 72.1, "source": "measured"}


def test_efficiency_averages_only_the_newest_brews():
    # The same window as the equipment card's "measured over N brews".
    old = [
        ds.Batch(i, f"Old {i}", "complete", brew_date=date(2025, 1, i), brewhouse_efficiency_pct=50.0)
        for i in range(1, 6)
    ]
    new = [
        ds.Batch(100 + i, f"New {i}", "complete", brew_date=date(2026, 6, i),
                 brewhouse_efficiency_pct=80.0)
        for i in range(1, ds.RECENT_BREWS + 1)
    ]
    result = ds.figures(old + new, {}, TODAY)
    assert result["efficiency"] == {
        "sample_size": ds.RECENT_BREWS, "mean_pct": 80.0, "source": "measured",
    }


def test_figures_with_no_data_say_none_not_zero():
    result = ds.figures([], {}, TODAY)
    assert result["next_ready"] is None
    assert result["og"] == {"sample_size": 0, "mean_delta": None, "last_planned": None, "last_actual": None}
    assert result["attenuation"]["mean_pct"] is None


def test_ready_date_comes_from_the_ready_milestone():
    tasks = [
        ds.Task(20, 34, "Ready to Drink", date(2026, 12, 30), is_milestone=True, milestone_type="ready"),
        ds.Task(21, 34, "Ready to Drink", date(2027, 1, 7)),
        ds.Task(22, 35, "Ready to drink", date(2026, 12, 1), completed=True),
    ]
    assert ds.ready_dates_from_tasks(tasks) == {34: date(2026, 12, 30)}


def test_expiring_stock_links_to_the_inventory_page_itself():
    """``/inventory`` is only a redirect to ``/inventory/manage`` (#130, #634)."""
    assert ds.stock_attention(0) == []
    (item,) = ds.stock_attention(2)
    assert item["kind"] == "stock_expiring"
    assert item["link"] == "/inventory/manage"


# --- a cider that was back-sweetened ------------------------------------------


def sweetened(minutes_ago, **fields):
    values = dict(
        done_at=NOW - timedelta(minutes=minutes_ago), gravity_before=1.000,
        gravity_after=1.012, volume_before_l=19.0, volume_added_l=1.0,
    )
    values.update(fields)
    return BackSweetening(**values)


def cider_vessel(readings, sweetening=None, og=1.050):
    cider = vessel(readings, og=og)
    cider.back_sweetening = sweetening
    return cider


def test_a_jump_that_spans_a_back_sweetening_is_not_suspicious():
    readings = [reading(45, gravity=1.000), reading(30, gravity=1.000), reading(15, gravity=1.012)]

    plain = ds.vessel_view(cider_vessel(readings), NOW)
    told = ds.vessel_view(cider_vessel(readings, sweetened(20)), NOW)

    assert "suspicious_reading" in kinds(ds.vessel_attention(plain, readings, NOW))
    assert plain["back_sweetened_at"] is None
    assert "suspicious_reading" not in kinds(ds.vessel_attention(told, readings, NOW))
    assert told["back_sweetened_at"] == NOW - timedelta(minutes=20)


@pytest.mark.parametrize("minutes_ago", [20, 30, 15, 89, -44])
def test_the_recorded_time_may_be_an_hour_off_either_side(minutes_ago):
    """Between the two readings (30 and 15 minutes ago), or up to an hour
    before the first or after the second."""
    readings = [reading(30, gravity=1.000), reading(15, gravity=1.012)]
    at = NOW - timedelta(minutes=minutes_ago)

    assert ds.gravity_jumps(readings, at) == []


@pytest.mark.parametrize("minutes_ago", [91, 300, -46])
def test_a_jump_far_from_the_back_sweetening_is_still_a_jump(minutes_ago):
    readings = [reading(30, gravity=1.000), reading(15, gravity=1.012)]
    at = NOW - timedelta(minutes=minutes_ago)

    assert len(ds.gravity_jumps(readings, at)) == 1
    assert len(ds.gravity_jumps(readings)) == 1


def test_only_the_jump_at_the_back_sweetening_is_forgiven():
    readings = [
        reading(600, gravity=1.020), reading(585, gravity=1.002),
        reading(30, gravity=1.000), reading(15, gravity=1.012),
    ]

    [(before, after)] = ds.gravity_jumps(readings, NOW - timedelta(minutes=20))

    assert (before.gravity, after.gravity) == (1.020, 1.002)


def test_the_vessel_s_abv_after_a_back_sweetening_is_not_og_minus_the_reading():
    readings = [reading(30, gravity=1.000), reading(15, gravity=1.012)]

    plain = ds.vessel_view(cider_vessel(readings), NOW)
    told = ds.vessel_view(cider_vessel(readings, sweetened(20)), NOW)

    # As for every batch without one: 38 points of alcohol.
    assert plain["abv_pct"] == 4.99
    assert plain["attenuation_pct"] == 76.0
    # 50 points fermented, thinned 19 : 20.
    assert told["abv_pct"] == 6.23
    assert told["attenuation_pct"] == 100.0


def test_a_fermentation_that_started_again_adds_to_the_vessel_s_abv():
    readings = [reading(30, gravity=1.000), reading(15, gravity=1.012), reading(5, gravity=1.008)]

    told = ds.vessel_view(cider_vessel(readings, sweetened(20)), NOW)

    assert told["abv_pct"] == round(6.5625 * 0.95 + 0.004 * 131.25, 2)
    assert told["attenuation_pct"] == 108.0


def test_the_last_reading_before_stands_in_for_a_missing_gravity_before():
    readings = [reading(45, gravity=1.004), reading(30, gravity=1.003), reading(15, gravity=1.012)]

    told = ds.vessel_view(
        cider_vessel(readings, sweetened(20, gravity_before=None, gravity_after=None)), NOW
    )

    # 47 points, thinned 19 : 20.
    assert told["abv_pct"] == 5.86
    assert told["attenuation_pct"] == 94.0


def test_a_reading_before_the_back_sweetening_is_read_as_ever():
    readings = [reading(30, gravity=1.010), reading(15, gravity=1.004)]

    told = ds.vessel_view(cider_vessel(readings, sweetened(5)), NOW)
    plain = ds.vessel_view(cider_vessel(readings), NOW)

    assert told["abv_pct"] == plain["abv_pct"] == 6.04
    assert told["attenuation_pct"] == plain["attenuation_pct"] == 92.0


def test_with_nothing_to_go_on_the_vessel_falls_back_to_the_plain_figure():
    readings = [reading(15, gravity=1.012)]

    told = ds.vessel_view(
        cider_vessel(readings, sweetened(20, gravity_before=None)), NOW
    )

    assert told["abv_pct"] == 4.99


# --- the figures, per drink ---------------------------------------------------


def brewery():
    return [
        ds.Batch(34, "Autumn's Amber", "fermenting", batch_size=50, brew_date=date(2026, 12, 6),
                 measured_og=1.060, recipe_og=1.060, recipe_fg=1.015),
        ds.Batch(30, "Spring Ale", "complete", batch_size=20, brew_date=date(2026, 4, 2),
                 measured_og=1.050, measured_fg=1.010, recipe_og=1.052, recipe_fg=1.012,
                 packaged_volume_l=18),
        ds.Batch(40, "House Cider", "conditioning", beverage_type="cider", batch_size=20,
                 brew_date=date(2026, 10, 3), measured_og=1.050, measured_fg=1.012,
                 recipe_og=1.050, recipe_fg=1.000, packaged_volume_l=19,
                 fermented_gravity=1.000),
        ds.Batch(41, "Planned Cider", "planning", beverage_type="cider", batch_size=20,
                 brew_date=date(2026, 12, 20)),
        ds.Batch(2, "Old", "archived", batch_size=50, brew_date=date(2024, 5, 28)),
    ]


def test_figures_are_split_by_drink_once_there_is_more_than_one():
    result = ds.figures(brewery(), {40: date(2026, 12, 20), 34: date(2026, 12, 30)}, TODAY)

    assert [row["beverage_type"] for row in result["by_type"]] == ["beer", "cider"]
    beer, cider = result["by_type"]
    assert beer == {
        "beverage_type": "beer", "label": "Beer",
        "litres_ytd": 70, "batches_ytd": 2,
        "og": {"sample_size": 2, "mean_delta": pytest.approx(-0.001),
               "last_planned": 1.060, "last_actual": 1.060},
        "fg": {"sample_size": 1, "mean_delta": pytest.approx(-0.002),
               "last_planned": 1.012, "last_actual": 1.010},
        "volume": {"sample_size": 1, "mean_delta": -2.0, "last_planned": 20, "last_actual": 18},
        "attenuation": {"sample_size": 1, "mean_pct": 80.0},
    }
    assert cider == {
        "beverage_type": "cider", "label": "Cider",
        "litres_ytd": 20, "batches_ytd": 1,
        "og": {"sample_size": 1, "mean_delta": 0.0, "last_planned": 1.050, "last_actual": 1.050},
        # To the gravity before the sweetener, which is no part of the plan.
        "fg": {"sample_size": 1, "mean_delta": 0.0, "last_planned": 1.000, "last_actual": 1.000},
        "volume": {"sample_size": 1, "mean_delta": -1.0, "last_planned": 20, "last_actual": 19},
        # The same: the sweetened FG says 76 %.
        "attenuation": {"sample_size": 1, "mean_pct": 100.0},
    }
    # The totals are every drink's, as they were.
    assert result["litres_ytd"] == 90
    assert result["batches_ytd"] == 3
    assert result["og"]["sample_size"] == 3
    assert result["attenuation"] == {"sample_size": 2, "mean_pct": 90.0}
    assert result["next_ready"] == {
        "batch_id": 40, "batch_name": "House Cider", "beverage_type": "cider",
        "date": date(2026, 12, 20), "days_until": 12,
    }


def test_a_drink_that_was_only_planned_is_no_reason_to_split():
    batches = [b for b in brewery() if b.id != 40]

    assert ds.figures(batches, {}, TODAY)["by_type"] == []


def test_a_brewery_of_cider_alone_is_not_split_either():
    batches = [b for b in brewery() if b.beverage_type == "cider"]

    result = ds.figures(batches, {}, TODAY)

    assert result["by_type"] == []
    assert result["batches_ytd"] == 1


def test_a_drink_with_nothing_brewed_this_year_still_has_its_row():
    batches = brewery()
    batches[2].brew_date = date(2025, 10, 3)

    cider = ds.figures(batches, {}, TODAY)["by_type"][1]

    assert (cider["litres_ytd"], cider["batches_ytd"]) == (0, 0)
    assert cider["og"]["sample_size"] == 1


def test_the_totals_of_a_beer_brewery_are_what_they_were():
    """Every key and value ``figures`` gave before it knew of drinks."""
    batches = [b for b in brewery() if b.beverage_type == "beer"]

    result = ds.figures(batches, {34: date(2026, 12, 30)}, TODAY)

    assert result == {
        "year": 2026,
        "litres_ytd": 70,
        "batches_ytd": 2,
        "litres_by_month": [0, 0, 0, 20, 0, 0, 0, 0, 0, 0, 0, 50],
        "next_ready": {
            "batch_id": 34, "batch_name": "Autumn's Amber", "beverage_type": "beer",
            "date": date(2026, 12, 30), "days_until": 22,
        },
        "og": {"sample_size": 2, "mean_delta": pytest.approx(-0.001),
               "last_planned": 1.060, "last_actual": 1.060},
        "fg": {"sample_size": 1, "mean_delta": pytest.approx(-0.002),
               "last_planned": 1.012, "last_actual": 1.010},
        "volume": {"sample_size": 1, "mean_delta": -2.0, "last_planned": 20, "last_actual": 18},
        "attenuation": {"sample_size": 1, "mean_pct": 80.0},
        "by_type": [],
        "efficiency": {"sample_size": 0, "mean_pct": None, "source": "none"},
    }
