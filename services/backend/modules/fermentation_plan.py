"""A fermentation profile laid out in time: the plan the readings are judged by.

A batch on the original install (7 Dec 2026) had a five-step profile -- primary
18 C, free rise to 20 C, dry hop, cold crash under pressure, keg -- and a chart
of iSpindel readings, and the fermentation page showed only the second. Nobody
could see whether 17.4 C in FermZilla A was on plan, or which step the beer was
in. This module turns ``(profile steps, pitch time, now)`` into dates, a
"you are here", and a target series to draw behind the readings.

**Ramp, then hold.** Each step first ramps from the previous step's
temperature, over ``ramp_days``, and then holds its own temperature for
``duration_days``. A step therefore lasts ``ramp_days + duration_days``. The
first step's ramp is ignored: there is no previous temperature to ramp from,
the wort is pitched at whatever it is. This is exactly how
``components/batch/ProfileTemperatureChart.vue`` -- the chart on the planning
page and the profile editor -- has always drawn a profile, so a brewer sees
the same shape on both pages.

**Pressure** is stepped, not ramped: a spunding valve is turned to a new
setting, it does not glide. A step's target pressure applies from the start
of its ramp. ``pressure_psi`` is what the profile stores; bar is added because
that is what the gauges on the fermenters read (1 psi = 0.0689476 bar).

Pure functions, no database: the endpoint loads, this computes, and the tests
need no fixtures. Everything is timezone-aware UTC; a naive datetime (SQLite in
the tests returns those) is taken as UTC.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, List, Optional

# One factor for the app, shared with the carbonation calculator (#542).
from modules.brewing_calculations import PSI_TO_BAR


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _days(value: Any) -> float:
    number = _num(value)
    return max(0.0, number) if number is not None else 0.0


def psi_to_bar(psi: Optional[float]) -> Optional[float]:
    return None if psi is None else round(psi * PSI_TO_BAR, 2)


@dataclass
class PlannedStep:
    index: int
    step_order: int
    name: str
    step_type: Optional[str]
    temperature_c: Optional[float]
    pressure_psi: Optional[float]
    pressure_bar: Optional[float]
    ramp_days: float
    hold_days: float
    notes: Optional[str]
    start: Optional[datetime]  # ramp start (= hold start when there is no ramp)
    hold_start: Optional[datetime]
    end: Optional[datetime]

    @property
    def total_days(self) -> float:
        return self.ramp_days + self.hold_days


def _step_fields(step: Any) -> dict:
    get = step.get if isinstance(step, dict) else lambda k, d=None: getattr(step, k, d)
    return {
        "step_order": int(get("step_order", 0) or 0),
        "name": get("name") or (get("step_type") or "Step").replace("_", " ").title(),
        "step_type": get("step_type"),
        "temperature_c": _num(get("temperature")),
        "pressure_psi": _num(get("pressure_psi")),
        "ramp_days": _days(get("ramp_days")),
        "hold_days": _days(get("duration_days")),
        "notes": get("notes"),
    }


def lay_out(steps: Iterable[Any], started_at: Optional[datetime]) -> List[PlannedStep]:
    """The steps in order, with planned start/hold/end times if there is a start.

    Accepts ORM rows or dicts. Steps are sorted by ``step_order`` (profile 31
    on live numbers from 0, the templates from 1; only the order matters).
    """
    started_at = _aware(started_at)
    fields = sorted((_step_fields(s) for s in steps), key=lambda f: f["step_order"])
    planned: List[PlannedStep] = []
    cursor = started_at
    for index, f in enumerate(fields):
        ramp = 0.0 if index == 0 else f["ramp_days"]
        f = {**f, "ramp_days": ramp}
        if cursor is not None:
            start = cursor
            hold_start = start + timedelta(days=ramp)
            end = hold_start + timedelta(days=f["hold_days"])
            cursor = end
        else:
            start = hold_start = end = None
        planned.append(
            PlannedStep(
                index=index,
                pressure_bar=psi_to_bar(f["pressure_psi"]),
                start=start,
                hold_start=hold_start,
                end=end,
                **f,
            )
        )
    return planned


def current_index(planned: List[PlannedStep], now: datetime) -> Optional[int]:
    """The step ``now`` falls in, or None before the start and after the end."""
    now = _aware(now)
    for step in planned:
        if step.start is None or step.end is None:
            return None
        if step.start <= now < step.end:
            return step.index
    return None


def status(planned: List[PlannedStep], now: datetime) -> str:
    """``no_profile``, ``not_started`` (no pitch time, or before it),
    ``in_progress`` or ``complete``."""
    now = _aware(now)
    if not planned:
        return "no_profile"
    first, last = planned[0], planned[-1]
    if first.start is None or now < first.start:
        return "not_started"
    if now >= last.end:
        return "complete"
    return "in_progress"


def target_series(planned: List[PlannedStep]) -> List[dict]:
    """Points ``{time, temperature_c, pressure_psi, pressure_bar}`` to chart.

    Temperature follows ramp-then-hold, so each step contributes its hold
    start (end of the diagonal) and its end (end of the flat). A step without
    a ramp after a different temperature gives two points at the same time,
    which a line chart draws as a vertical step. Pressure is held per step and
    changes at the step's start, so every step boundary also carries the new
    step's pressure at that instant.
    """
    points: List[dict] = []
    if not planned or planned[0].start is None:
        return points

    def point(when, temperature, step):
        return {
            "time": when,
            "temperature_c": temperature,
            "pressure_psi": step.pressure_psi,
            "pressure_bar": step.pressure_bar,
            "step_index": step.index,
        }

    previous_temperature: Optional[float] = None
    for step in planned:
        # Where the step begins: still at the previous temperature (the ramp
        # starts from there) but already at this step's pressure.
        start_temperature = (
            previous_temperature
            if step.ramp_days > 0 and previous_temperature is not None
            else step.temperature_c
        )
        points.append(point(step.start, start_temperature, step))
        if step.hold_start != step.start:
            points.append(point(step.hold_start, step.temperature_c, step))
        points.append(point(step.end, step.temperature_c, step))
        if step.temperature_c is not None:
            previous_temperature = step.temperature_c
    return points


def build_plan(
    steps: Iterable[Any],
    started_at: Optional[datetime],
    now: datetime,
    profile: Optional[dict] = None,
) -> dict:
    """Everything the fermentation page needs, as plain data."""
    now = _aware(now)
    planned = lay_out(steps, started_at)
    index = current_index(planned, now)
    state = status(planned, now)

    current = planned[index] if index is not None else None
    upcoming: Optional[PlannedStep] = None
    if state == "not_started" and planned:
        upcoming = planned[0]
    elif current is not None and index + 1 < len(planned):
        upcoming = planned[index + 1]

    day_of_step = None
    phase = None
    if current is not None:
        elapsed = now - current.start
        day_of_step = int(elapsed.total_seconds() // 86400) + 1
        phase = "ramp" if now < current.hold_start else "hold"

    def as_dict(step: PlannedStep) -> dict:
        return {
            "index": step.index,
            "step_order": step.step_order,
            "name": step.name,
            "step_type": step.step_type,
            "temperature_c": step.temperature_c,
            "pressure_psi": step.pressure_psi,
            "pressure_bar": step.pressure_bar,
            "ramp_days": step.ramp_days,
            "hold_days": step.hold_days,
            "total_days": step.total_days,
            "notes": step.notes,
            "start": step.start,
            "hold_start": step.hold_start,
            "end": step.end,
        }

    return {
        "profile": profile,
        "started_at": _aware(started_at),
        "now": now,
        "status": state,
        "ends_at": planned[-1].end if planned else None,
        "steps": [as_dict(s) for s in planned],
        "current_index": index,
        "current_phase": phase,
        "day_of_step": day_of_step,
        "next_index": upcoming.index if upcoming is not None else None,
        "next_starts_at": upcoming.start if upcoming is not None else None,
        "target": target_series(planned),
    }
