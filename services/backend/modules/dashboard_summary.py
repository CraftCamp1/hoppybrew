"""The control-room dashboard: what is happening, and what needs the brewer.

The old dashboard (``pages/dashboard.vue`` before 7 Dec 2026) counted recipes
and stock items and listed the latest batches, archived ones included. On the
evening a batch was pitched into two FermZillas it could not answer the
questions a brewer actually opens it for: *is the beer on plan,
is a sensor down, what is due, what is coming?* This module answers them from
plain data, so the rules are tested without a database:

**Ongoing only.** Lists and cards show batches whose status is one of
``ONGOING_STATUSES``. Complete and archived batches never get a card or a row
(the owner's rule, 7 Dec 2026: they stay on the Batches page). They still count
in the year-to-date figures and the planned-vs-actual averages, which are
aggregates, not rows.

**Attention items** are each one problem with one link to where it is fixed:

- *temperature off plan*: the latest reading of a vessel is more than
  ``TEMP_TOLERANCE_C`` away from the profile's target *at the time of that
  reading* (ramps included), while the plan is in progress;
- *device quiet*: the same rule the ntfy watcher uses (``modules/device_quiet``:
  three of its own reporting intervals, at least 10 minutes), so the page and
  the phone never disagree about whether a sensor is down;
- *low battery*: an iSpindel reporting under ``LOW_BATTERY_V`` volts;
- *suspicious reading*: two consecutive gravity readings of one vessel more
  than ``GRAVITY_JUMP`` apart -- fermentation does not move that fast, a moved
  or handled hydrometer does;
- *tasks* overdue or due today, for ongoing batches;
- *stale batches*: an ongoing batch long past where its phase should have
  ended (batch 4 had been "conditioning" since 2021) -- usually a batch nobody
  archived, which otherwise sits on the dashboard forever;
- *stock expiring* within 30 days.

**A missing value is not zero.** Every figure that needs data says how many
batches it rests on, and is ``None`` (shown as "no data yet") when there are
none -- batch 34 is the first batch with measured actuals, so "planned vs
actual" starts at a sample of one and says so.

Everything is UTC and timezone-aware; naive datetimes (SQLite in the tests)
are taken as UTC. ``today`` is the brewer's local date, sent by the browser,
because "due today" means the brewer's today.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence

from Database.enums import BEVERAGE_TYPES, DEFAULT_BEVERAGE_TYPE
from modules.brewing_calculations import calculate_abv, calculate_attenuation
from modules import beverage_types, device_quiet
from modules.brew_losses import RECENT_BREWS
from modules.must import BackSweetening

# ``packaging`` is a legacy status (2.3.0): ongoing, but it has no lane of its
# own -- a batch still in it is shown in the conditioning lane.
ONGOING_STATUSES = ("planning", "brewing", "fermenting", "conditioning", "packaging")
PIPELINE_LANES = ("planning", "brewing", "fermenting", "conditioning")
LEGACY_LANE = {"packaging": "conditioning"}
STATUS_LABELS = {
    "planning": "Planning",
    "brewing": "Brewing",
    "fermenting": "Fermenting",
    "conditioning": "Conditioning",
    "packaging": "Packaging",
}
# A batch "brewed" this year: anything that has left planning.
BREWED_STATUSES = ("brewing", "fermenting", "conditioning", "packaging", "complete", "archived")

TEMP_TOLERANCE_C = 1.0
TEMP_CRITICAL_C = 3.0
LOW_BATTERY_V = 3.6
GRAVITY_JUMP = 0.010
# How far a back-sweetening's recorded time may lie outside the two readings
# of a gravity jump and still explain it: the brewer writes it down after
# stirring the sweetener in, or rounds the time.
BACK_SWEETEN_SLACK = timedelta(hours=1)
FLAT_ANGLE_DEGREES = 80.0
SPARKLINE_HOURS = 48
UPCOMING_DAYS = 14

# How long a phase may reasonably last before the batch is probably forgotten,
# counted from the brew date (planning: from the planned brew date).
STALE_AFTER_DAYS = {
    "planning": 30,
    "brewing": 3,
    "fermenting": 60,
    "conditioning": 120,
    "packaging": 60,
}

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


# --- small helpers -----------------------------------------------------------


def aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is not a number here


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def is_flat(raw: Any) -> bool:
    """Lying flat (out of the liquid): the gravity of such a reading is noise."""
    if not isinstance(raw, dict):
        return False
    angle = _num(raw.get("angle"))
    return angle is not None and angle > FLAT_ANGLE_DEGREES


def _shared(calculation, og: Optional[float], gravity: Optional[float]) -> Optional[float]:
    """A ``brewing_calculations`` figure, or None where that module refuses one.

    The shared helpers refuse a gravity at or above the OG and an OG of 1.000
    or less; here that is "no figure" (shown as "no data yet"), never a
    negative attenuation or ABV (#542).
    """
    if og is None or gravity is None:
        return None
    try:
        return calculation(og, gravity)
    except ValueError:
        return None


def attenuation_pct(og: Optional[float], gravity: Optional[float]) -> Optional[float]:
    """Apparent attenuation, or None when it cannot mean anything."""
    value = _shared(calculate_attenuation, og, gravity)
    return None if value is None else round(value, 1)


def abv_pct(og: Optional[float], gravity: Optional[float]) -> Optional[float]:
    value = _shared(calculate_abv, og, gravity)
    return None if value is None else round(value, 2)


# --- inputs ------------------------------------------------------------------


@dataclass
class Reading:
    time: datetime
    gravity: Optional[float] = None
    temperature: Optional[float] = None
    pressure_bar: Optional[float] = None
    raw: Optional[dict] = None
    excluded: bool = False

    @property
    def usable_gravity(self) -> Optional[float]:
        """Gravity that may be called "latest": not flat, not excluded."""
        if self.excluded or is_flat(self.raw):
            return None
        return self.gravity


@dataclass
class Vessel:
    """A hydrometer assigned to an ongoing batch, with what it has sent."""

    device_id: int
    device_name: str
    device_type: str
    batch_id: int
    batch_name: str
    batch_status: str
    last_seen_at: Optional[datetime]
    readings: List[Reading] = field(default_factory=list)  # any order
    plan: Optional[dict] = None  # modules.fermentation_plan.build_plan(...)
    og: Optional[float] = None
    og_source: Optional[str] = None  # "measured" | "recipe"
    # The batch's recorded back-sweetening (a cider's), or None: the gravity
    # rise it made is no suspicious reading, and the ABV after it is not "OG
    # minus the latest gravity" (``modules/must.py``).
    back_sweetening: Optional[BackSweetening] = None


@dataclass
class Batch:
    id: int
    name: str
    status: str
    batch_size: Optional[float] = None
    brew_date: Optional[date] = None
    batch_number: Optional[int] = None
    measured_og: Optional[float] = None
    measured_fg: Optional[float] = None
    packaged_volume_l: Optional[float] = None
    recipe_og: Optional[float] = None
    recipe_fg: Optional[float] = None
    ready_to_drink_date: Optional[date] = None
    # The brewhouse efficiency this brew measured: ``brew_losses`` (#457),
    # derived on read from its OG, fermenter volume and grain bill. None
    # unless that figure is "recorded".
    brewhouse_efficiency_pct: Optional[float] = None
    # The gravity fermentation reached, where that is not ``measured_fg``: a
    # back-sweetened cider's gravity just before the sweetener went in. The
    # attenuation is counted to it; None means ``measured_fg`` is it.
    fermented_gravity: Optional[float] = None
    # What the batch makes (docs/beverage-types.md).
    beverage_type: str = DEFAULT_BEVERAGE_TYPE
    # The recipe's colour in SRM, for the glass on the board.
    est_color: Optional[float] = None


@dataclass
class Task:
    id: int
    batch_id: int
    title: str
    scheduled_date: Optional[date]
    completed: bool = False
    is_milestone: bool = False
    milestone_type: Optional[str] = None
    # How long it runs: the default schedule's Conditioning is 14 days.
    duration_days: Optional[float] = None


# --- vessels -----------------------------------------------------------------


def target_at(target: Sequence[dict], when: datetime) -> Optional[float]:
    """The plan's target temperature at ``when``, interpolating along ramps.

    ``target`` is ``fermentation_plan.target_series`` output: points in time
    order, where two points at the same instant are a vertical step. Outside
    the plan there is no target.
    """
    when = aware(when)
    points = [
        (aware(p["time"]), _num(p.get("temperature_c")))
        for p in target
        if p.get("time") is not None
    ]
    points = [(t, v) for t, v in points if v is not None]
    if not points or when < points[0][0] or when > points[-1][0]:
        return None
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t0 <= when <= t1:
            if t1 == t0:
                return v1
            share = (when - t0).total_seconds() / (t1 - t0).total_seconds()
            return round(v0 + (v1 - v0) * share, 2)
    return points[-1][1]


def _latest(readings: Iterable[Reading], attr: str) -> Optional[Reading]:
    best: Optional[Reading] = None
    for reading in readings:
        value = reading.usable_gravity if attr == "gravity" else getattr(reading, attr)
        if reading.excluded or value is None:
            continue
        if best is None or reading.time > best.time:
            best = reading
    return best


def _reported_interval(readings: Sequence[Reading]) -> Optional[int]:
    newest = max(readings, key=lambda r: r.time, default=None)
    raw = newest.raw if newest is not None else None
    if not isinstance(raw, dict):
        return None
    try:
        interval = int(raw.get("interval"))
    except (TypeError, ValueError):
        return None
    return interval if interval > 0 else None


def _battery(readings: Sequence[Reading]) -> Optional[float]:
    for reading in sorted(readings, key=lambda r: r.time, reverse=True):
        if isinstance(reading.raw, dict):
            volts = _num(reading.raw.get("battery"))
            if volts is not None:
                return round(volts, 2)
    return None


def _spans(before: Reading, after: Reading, event_at: Optional[datetime]) -> bool:
    """Whether ``event_at`` lies between the two readings, give or take the slack."""
    event_at = aware(event_at)
    if event_at is None:
        return False
    return (
        aware(before.time) - BACK_SWEETEN_SLACK
        <= event_at
        <= aware(after.time) + BACK_SWEETEN_SLACK
    )


def gravity_jumps(
    readings: Sequence[Reading], back_sweetened_at: Optional[datetime] = None
) -> List[tuple]:
    """Consecutive usable gravity readings further apart than GRAVITY_JUMP.

    Not a jump that spans a recorded back-sweetening: the sweetener is why the
    gravity moved. "Spans" is that ``back_sweetened_at`` lies between the two
    readings, or up to ``BACK_SWEETEN_SLACK`` (an hour) before the first or
    after the second -- the record's time is the brewer's, written down after
    the stirring. Up or down alike: a hydrometer in a cider that is being
    stirred reads anything.
    """
    usable = sorted(
        (r for r in readings if r.usable_gravity is not None),
        key=lambda r: aware(r.time),
    )
    jumps = []
    for before, after in zip(usable, usable[1:]):
        if abs(after.usable_gravity - before.usable_gravity) <= GRAVITY_JUMP:
            continue
        if _spans(before, after, back_sweetened_at):
            continue
        jumps.append((before, after))
    return jumps


def _after_sweetening(
    vessel: Vessel, readings: Sequence[Reading], latest: Optional[Reading]
) -> Optional[BackSweetening]:
    """The back-sweetening the latest gravity was read after, or None.

    With the last gravity read before it standing in for a record that does
    not say what the gravity was.
    """
    sweetening = vessel.back_sweetening
    if sweetening is None or latest is None or not sweetening.applies_to(latest.time):
        return None
    earlier = [
        r for r in readings
        if r.usable_gravity is not None and not sweetening.applies_to(r.time)
    ]
    last_before = max(earlier, key=lambda r: r.time, default=None)
    return sweetening.with_gravity_before(
        None if last_before is None else last_before.usable_gravity
    )


def vessel_view(vessel: Vessel, now: datetime) -> dict:
    """One tile: the beer, the plan step, latest vs target, 48 h series."""
    now = aware(now)
    readings = sorted(vessel.readings, key=lambda r: aware(r.time))
    for reading in readings:
        reading.time = aware(reading.time)

    latest_gravity = _latest(readings, "gravity")
    latest_temp = _latest(readings, "temperature")
    latest_pressure = _latest(readings, "pressure_bar")

    plan = vessel.plan or {}
    steps = plan.get("steps") or []
    current_index = plan.get("current_index")
    step = None
    if current_index is not None and 0 <= current_index < len(steps):
        current = steps[current_index]
        step = {
            "index": current_index,
            "count": len(steps),
            "name": current.get("name"),
            "phase": plan.get("current_phase"),
            "day": plan.get("day_of_step"),
            "days": _step_days(current),
            "target_temperature_c": _num(current.get("temperature_c")),
            "target_pressure_bar": _num(current.get("pressure_bar")),
            "ends_at": current.get("end"),
        }
    next_step = None
    next_index = plan.get("next_index")
    if next_index is not None and 0 <= next_index < len(steps):
        upcoming = steps[next_index]
        next_step = {
            "name": upcoming.get("name"),
            "starts_at": plan.get("next_starts_at"),
            "target_temperature_c": _num(upcoming.get("temperature_c")),
        }

    target_now = target_at(plan.get("target") or [], now)
    target_at_reading = (
        target_at(plan.get("target") or [], latest_temp.time) if latest_temp else None
    )
    delta = (
        round(latest_temp.temperature - target_at_reading, 2)
        if latest_temp is not None and target_at_reading is not None
        else None
    )

    interval = _reported_interval(readings)
    last_seen = aware(vessel.last_seen_at)
    quiet = (
        last_seen is not None
        and (now - last_seen) > device_quiet.quiet_after(interval)
    )

    since = now - timedelta(hours=SPARKLINE_HOURS)
    series = [
        {
            "time": r.time,
            "gravity": r.usable_gravity,
            "temperature": r.temperature,
            "target_temperature_c": target_at(plan.get("target") or [], r.time),
        }
        for r in readings
        if r.time >= since and not r.excluded
    ]

    gravity = latest_gravity.usable_gravity if latest_gravity else None
    attenuation = attenuation_pct(vessel.og, gravity)
    abv = abv_pct(vessel.og, gravity)
    # Read after a back-sweetening: the alcohol made before it, thinned by
    # what was added, plus what has fermented since -- not "OG minus this".
    sweetening = _after_sweetening(vessel, readings, latest_gravity)
    if sweetening is not None:
        sweetened_abv = sweetening.abv(vessel.og, gravity)
        sweetened_attenuation = sweetening.attenuation(vessel.og, gravity)
        if sweetened_abv is not None and sweetened_attenuation is not None:
            abv = round(sweetened_abv, 2)
            attenuation = round(sweetened_attenuation, 1)
    battery = _battery(readings)
    return {
        "device_id": vessel.device_id,
        "device_name": vessel.device_name,
        "device_type": vessel.device_type,
        "batch_id": vessel.batch_id,
        "batch_name": vessel.batch_name,
        "batch_status": vessel.batch_status,
        "plan_status": plan.get("status") or "no_profile",
        "step": step,
        "next_step": next_step,
        "gravity": gravity,
        "gravity_at": latest_gravity.time if latest_gravity else None,
        "temperature_c": latest_temp.temperature if latest_temp else None,
        "temperature_at": latest_temp.time if latest_temp else None,
        "pressure_bar": latest_pressure.pressure_bar if latest_pressure else None,
        "target_temperature_c": target_now,
        "temperature_delta_c": delta,
        "og": vessel.og,
        "og_source": vessel.og_source,
        "attenuation_pct": attenuation,
        "abv_pct": abv,
        "back_sweetened_at": (
            aware(vessel.back_sweetening.done_at)
            if vessel.back_sweetening is not None
            else None
        ),
        "battery_v": battery,
        "battery_low": battery is not None and battery < LOW_BATTERY_V,
        "last_seen_at": last_seen,
        "interval_s": interval,
        "quiet": bool(quiet),
        "series": series,
    }


def _step_days(step: dict) -> Optional[int]:
    total = _num(step.get("total_days"))
    if total is None:
        total = (_num(step.get("ramp_days")) or 0) + (_num(step.get("hold_days")) or 0)
    return int(round(total)) if total else None


# --- attention ---------------------------------------------------------------


def _item(kind, severity, title, detail, link, **extra) -> dict:
    return {
        "kind": kind,
        "severity": severity,
        "title": title,
        "detail": detail,
        "link": link,
        **extra,
    }


def vessel_attention(view: dict, readings: Sequence[Reading], now: datetime) -> List[dict]:
    items: List[dict] = []
    link = f"/batches/{view['batch_id']}"
    name = view["device_name"]
    if view["quiet"]:
        items.append(
            _item(
                "device_quiet",
                "warning",
                f"{name} has stopped reporting",
                f"Last reading {_ago(view['last_seen_at'], now)}. Check the battery and the Wi-Fi.",
                link,
                device_id=view["device_id"],
                batch_id=view["batch_id"],
                since=view["last_seen_at"],
            )
        )
    delta = view["temperature_delta_c"]
    if (
        delta is not None
        and view["plan_status"] == "in_progress"
        and not view["quiet"]
        and abs(delta) > TEMP_TOLERANCE_C
    ):
        direction = "above" if delta > 0 else "below"
        items.append(
            _item(
                "temperature_off_plan",
                "critical" if abs(delta) > TEMP_CRITICAL_C else "warning",
                f"{name}: {abs(delta):.1f} °C {direction} plan",
                f"{view['temperature_c']:.1f} °C measured, "
                f"target {view['temperature_c'] - delta:.1f} °C"
                + (f" ({view['step']['name']})" if view.get("step") else "")
                + ".",
                link,
                device_id=view["device_id"],
                batch_id=view["batch_id"],
            )
        )
    if view["battery_low"]:
        items.append(
            _item(
                "battery_low",
                "warning",
                f"{name}: battery low",
                f"{view['battery_v']:.2f} V (below {LOW_BATTERY_V:.1f} V). Charge it at the next chance.",
                link,
                device_id=view["device_id"],
                batch_id=view["batch_id"],
            )
        )
    jumps = gravity_jumps(readings, view.get("back_sweetened_at"))
    if jumps:
        before, after = jumps[-1]
        items.append(
            _item(
                "suspicious_reading",
                "info",
                f"{name}: a reading looks off",
                f"Gravity jumped from {before.usable_gravity:.3f} to "
                f"{after.usable_gravity:.3f} between two readings. Was the "
                "hydrometer moved? Exclude or delete the reading if so.",
                f"{link}?tab=fermentation",
                device_id=view["device_id"],
                batch_id=view["batch_id"],
                since=after.time,
            )
        )
    return items


# What a batch has behind it, by the milestones and the default schedule's plain
# tasks (``composables/batchSchedule.ts``) that belong to it. Nobody ticks these
# off as well as moving the batch on, and a beer in kegs cannot be cold crashed
# late. Any other task ("Cleanup Day", the brewer's own) is still work to do.
_BREWED = frozenset(
    {"brew_day", "preparation day", "sanitation & cleaning", "water collection", "brew day"}
)
_PACKAGED = _BREWED | {
    "dry_hop",
    "cold_crash",
    "keg_day",
    "dry hop",
    "cold crash",
    "kegging prep",
    "kegging day",
}
_BEHIND: Dict[str, frozenset] = {"fermenting": _BREWED, "conditioning": _PACKAGED}


def task_behind(task: Task, status: Optional[str]) -> bool:
    """Whether the batch's status says this task's part of the brew is over."""
    behind = _BEHIND.get((status or "").lower(), frozenset())
    return (task.milestone_type or task.title.strip().lower()) in behind


def last_day(task: Task) -> date:
    """The last day a task runs: 14 days from the 1st end on the 14th."""
    days = max(1, math.ceil(task.duration_days or 1))
    return task.scheduled_date + timedelta(days=days - 1)


def task_attention(
    tasks: Iterable[Task],
    batch_names: Dict[int, str],
    today: date,
    statuses: Optional[Dict[int, str]] = None,
) -> List[dict]:
    """Open tasks that start today or should have been finished before it.

    A task still running (``last_day``) is neither, and one its batch has moved
    past (``task_behind``, by ``statuses``) needs nobody.
    """
    items = []
    for task in tasks:
        if task.completed or task.scheduled_date is None or task.batch_id not in batch_names:
            continue
        if task_behind(task, (statuses or {}).get(task.batch_id)):
            continue
        overdue = last_day(task) < today
        if not overdue and task.scheduled_date != today:
            continue
        items.append(
            _item(
                "task_overdue" if overdue else "task_today",
                "warning" if overdue else "info",
                f"{task.title}" + (" is overdue" if overdue else " is due today"),
                f"{batch_names[task.batch_id]}"
                + (f" · planned {task.scheduled_date.isoformat()}" if overdue else ""),
                f"/batches/{task.batch_id}",
                batch_id=task.batch_id,
                task_id=task.id,
                date=task.scheduled_date,
            )
        )
    return items


def stale_attention(batches: Iterable[Batch], today: date) -> List[dict]:
    items = []
    for batch in batches:
        limit = STALE_AFTER_DAYS.get(batch.status)
        if limit is None or batch.brew_date is None:
            continue
        age = (today - batch.brew_date).days
        if age <= limit:
            continue
        label = STATUS_LABELS.get(batch.status, batch.status)
        what = "planned for" if batch.status == "planning" else "brewed"
        items.append(
            _item(
                "stale_batch",
                "info",
                f"{batch.name} #{batch.batch_number or batch.id} is still '{label}'",
                f"{what} {batch.brew_date.isoformat()}, {age} days ago. "
                "Move it on, or archive it if it is finished.",
                f"/batches/{batch.id}",
                batch_id=batch.id,
            )
        )
    return items


def stock_attention(expiring_count: int) -> List[dict]:
    if not expiring_count:
        return []
    return [
        _item(
            "stock_expiring",
            "info",
            f"{expiring_count} stock item{'s' if expiring_count != 1 else ''} expiring within 30 days",
            "Use them in the next brew or plan around them.",
            "/inventory/manage",
        )
    ]


def sort_attention(items: List[dict]) -> List[dict]:
    return sorted(items, key=lambda i: (SEVERITY_ORDER.get(i["severity"], 9), i["kind"]))


def _ago(when: Optional[datetime], now: datetime) -> str:
    if when is None:
        return "never"
    now = aware(now)
    minutes = int((now - aware(when)).total_seconds() // 60)
    if minutes < 120:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} h ago"
    return f"{hours // 24} days ago"


# --- next up, pipeline, figures ---------------------------------------------


def upcoming(
    tasks: Iterable[Task],
    batch_names: Dict[int, str],
    today: date,
    statuses: Optional[Dict[int, str]] = None,
) -> List[dict]:
    """Open tasks of ongoing batches due within UPCOMING_DAYS (today included).

    Not one the batch has moved past: kegged early, it has no cold crash ahead.
    """
    rows = []
    for task in tasks:
        if task.completed or task.scheduled_date is None or task.batch_id not in batch_names:
            continue
        if task_behind(task, (statuses or {}).get(task.batch_id)):
            continue
        days = (task.scheduled_date - today).days
        if 0 <= days <= UPCOMING_DAYS:
            rows.append(
                {
                    "task_id": task.id,
                    "batch_id": task.batch_id,
                    "batch_name": batch_names[task.batch_id],
                    "title": task.title,
                    "date": task.scheduled_date,
                    "days_until": days,
                    "is_milestone": task.is_milestone,
                    "milestone_type": task.milestone_type,
                }
            )
    return sorted(rows, key=lambda r: (r["date"], not r["is_milestone"], r["title"]))


def pipeline(batches: Iterable[Batch]) -> List[dict]:
    """Ongoing batches by phase, in phase order, with litres per phase."""
    lanes = {status: [] for status in PIPELINE_LANES}
    for batch in batches:
        lane = LEGACY_LANE.get(batch.status, batch.status)
        if lane in lanes:
            lanes[lane].append(batch)
    result = []
    for status in PIPELINE_LANES:
        members = sorted(lanes[status], key=lambda b: (b.brew_date or date.min), reverse=True)
        result.append(
            {
                "status": status,
                "label": STATUS_LABELS[status],
                "litres": round(sum(b.batch_size or 0 for b in members), 1),
                "batches": [
                    {
                        "id": b.id,
                        "name": b.name,
                        "batch_number": b.batch_number,
                        "litres": b.batch_size,
                        "brew_date": b.brew_date,
                        # What it makes: the board marks each batch once it
                        # holds more than one drink (docs/beverage-types.md).
                        "beverage_type": b.beverage_type,
                        "est_color": b.est_color,
                    }
                    for b in members
                ],
            }
        )
    return result


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _comparison(pairs: List[tuple], digits: int) -> dict:
    """``(planned, actual)`` pairs → mean actual−planned, sample size, last pair."""
    deltas = [actual - planned for planned, actual in pairs]
    mean = _mean(deltas)
    return {
        "sample_size": len(pairs),
        "mean_delta": round(mean, digits) if mean is not None else None,
        "last_planned": pairs[-1][0] if pairs else None,
        "last_actual": pairs[-1][1] if pairs else None,
    }


def _brewed_figures(ordered: Sequence[Batch], year: int) -> dict:
    """The year's litres and count, and planned vs actual, of brewed batches.

    ``ordered`` is brewed batches, oldest brew first: every one of them for
    the totals, one drink's for a row of ``by_type``.

    The attenuation and the FG of a back-sweetened cider are counted to the
    gravity before the sweetener went in (``Batch.fermented_gravity``): its
    measured FG is the sweetened one, and says nothing about how far it
    fermented.
    """
    this_year = [b for b in ordered if b.brew_date.year == year]
    og_pairs = [
        (b.recipe_og, b.measured_og) for b in ordered
        if b.recipe_og and b.measured_og
    ]
    fg_pairs = [
        (b.recipe_fg, b.fermented_gravity or b.measured_fg) for b in ordered
        if b.recipe_fg and b.measured_fg
    ]
    volume_pairs = [
        (b.batch_size, b.packaged_volume_l) for b in ordered
        if b.batch_size and b.packaged_volume_l
    ]
    attenuations = [
        attenuation_pct(b.measured_og, b.fermented_gravity or b.measured_fg)
        for b in ordered
        if b.measured_og and (b.fermented_gravity or b.measured_fg)
    ]
    attenuations = [a for a in attenuations if a is not None]
    return {
        "litres_ytd": round(sum(b.batch_size or 0 for b in this_year), 1),
        "batches_ytd": len(this_year),
        "og": _comparison(og_pairs, 3),
        "fg": _comparison(fg_pairs, 3),
        "volume": _comparison(volume_pairs, 1),
        "attenuation": (
            {"sample_size": len(attenuations), "mean_pct": round(_mean(attenuations), 1)}
            if attenuations
            else {"sample_size": 0, "mean_pct": None}
        ),
    }


def figures(
    batches: Sequence[Batch],
    ready_dates: Dict[int, date],
    today: date,
) -> dict:
    """Year-to-date, next ready, planned vs actual. Finished batches count here.

    ``by_type`` is the same figures per drink (``_brewed_figures``), in
    ``BEVERAGE_TYPES`` order, for the drinks that have a brewed batch -- and
    empty unless more than one has. The efficiency is not split: only a drink
    with a mash has one.
    """
    year = today.year
    brewed = [
        b for b in batches
        if b.status in BREWED_STATUSES and b.brew_date is not None
    ]
    this_year = [b for b in brewed if b.brew_date.year == year]
    by_month = [0.0] * 12
    for batch in this_year:
        by_month[batch.brew_date.month - 1] += batch.batch_size or 0
    by_month = [round(v, 1) for v in by_month[: today.month]]

    ongoing_ids = {b.id for b in batches if b.status in ONGOING_STATUSES}
    names = {b.id: b.name for b in batches}
    types = {b.id: b.beverage_type for b in batches}
    candidates = []
    for batch in batches:
        if batch.id not in ongoing_ids:
            continue
        when = batch.ready_to_drink_date or ready_dates.get(batch.id)
        if when is not None and when >= today:
            candidates.append((when, batch.id))
    next_ready = None
    if candidates:
        when, batch_id = min(candidates)
        next_ready = {
            "batch_id": batch_id,
            "batch_name": names[batch_id],
            "beverage_type": types[batch_id],
            "date": when,
            "days_until": (when - today).days,
        }

    ordered = sorted(brewed, key=lambda b: b.brew_date)
    # Newest first and at most RECENT_BREWS, the window the planner's
    # equipment card averages over, so both say "measured over N brews" of
    # the same kind of thing.
    efficiencies = [
        b.brewhouse_efficiency_pct for b in reversed(ordered)
        if b.brewhouse_efficiency_pct is not None
    ][:RECENT_BREWS]

    # Per drink, only where there is more than one: a brewery of beer alone
    # reads the totals, which are then the beer's.
    brewed_types = {b.beverage_type for b in ordered}
    by_type = []
    if len(brewed_types) > 1:
        known = [key for key in BEVERAGE_TYPES if key in brewed_types]
        for key in known + sorted(brewed_types - set(known)):
            definition = beverage_types.BEVERAGE_TYPE_DEFINITIONS.get(key)
            by_type.append(
                {
                    "beverage_type": key,
                    "label": definition.label if definition is not None else key,
                    **_brewed_figures(
                        [b for b in ordered if b.beverage_type == key], year
                    ),
                }
            )

    totals = _brewed_figures(ordered, year)
    return {
        "year": year,
        "litres_ytd": totals["litres_ytd"],
        "batches_ytd": totals["batches_ytd"],
        "litres_by_month": by_month,
        "next_ready": next_ready,
        "og": totals["og"],
        "fg": totals["fg"],
        "volume": totals["volume"],
        "attenuation": totals["attenuation"],
        "by_type": by_type,
        # The brewhouse efficiency the brews measured. With none measured
        # there is still no figure: say so rather than invent one from the
        # recipe's planned value.
        "efficiency": (
            {
                "sample_size": len(efficiencies),
                "mean_pct": round(_mean(efficiencies), 1),
                "source": "measured",
            }
            if efficiencies
            else {"sample_size": 0, "mean_pct": None, "source": "none"}
        ),
    }


def ready_dates_from_tasks(tasks: Iterable[Task]) -> Dict[int, date]:
    """Earliest open "ready" milestone per batch (the batch column is often empty)."""
    found: Dict[int, date] = {}
    for task in tasks:
        if task.completed or task.scheduled_date is None:
            continue
        is_ready = (task.milestone_type or "") == "ready" or task.title.strip().lower() == "ready to drink"
        if not is_ready:
            continue
        current = found.get(task.batch_id)
        if current is None or task.scheduled_date < current:
            found[task.batch_id] = task.scheduled_date
    return found
