"""How carbonated the beer is by now: the estimate on the conditioning page.

Nothing measures the CO2 in a keg or a bottle, so the page shows an estimate:
where the beer started, where the conditions it is kept at take it, and how
fast it gets there. Everything here is a model, and everything the page prints
from it is marked as an estimate.

**Equilibrium.** What a beer holds once it has settled at a temperature and a
gauge pressure is ``co2_volumes_from_pressure`` (the ASBC regression in
``modules/brewing_calculations``). There is no second formula here.

**Kegs (forced carbonation).** The beer approaches that equilibrium along a
first-order curve::

    V(t + dt) = Veq + (V(t) - Veq) * exp(-dt / tau)

integrated piecewise: each reading typed in on the conditioning page starts a
new piece with that reading's temperature and pressure (a value a reading
leaves out is carried over from the piece before). Before the first reading
the keg is taken to be at the conditions the batch records. After the last
one the conditions are held, which is the projection.

``tau`` is ``KEG_TIME_CONSTANT_DAYS``: a full 19 L keg left on gas at serving
pressure, not shaken. Three days closes about 90 % of the gap in a week and
96 % in ten days, which is the "7 to 10 days" every set-and-forget guide
gives. A shaken keg, a carbonation stone or a burst of high pressure is
faster; a brewer who does that reads the gauge and overrides nothing here --
the estimate is simply pessimistic for them.

**A keg that is not full.** CO2 goes into the beer through its surface, and
has the depth of the beer to work through, so a keg with less in it gets
there sooner: ``tau`` scales with the depth (``keg_time_constant``). A corny
keg has the same diameter at every size up to 19 L, so for those the depth is
the volume and ``tau`` = 3 days x volume / 19; a larger keg is another shape,
and its fill fraction stands in for the depth. This is a simplification --
the headspace, the dip tube and how the keg stands are all left out -- and
it has a floor (``KEG_MIN_TIME_CONSTANT_DAYS``): a few litres in the bottom
of a keg do not carbonate in hours. Kegs of one batch share everything else:
the same start, the same equilibrium, the same readings (one regulator, one
fridge). A batch that does not list its kegs keeps the full keg's 3 days.

**Bottles (priming).** The same curve, from the CO2 already in the beer up to
the record's target, with ``tau`` = ``BOTTLE_TIME_CONSTANT_DAYS`` at 20 C.
Yeast works slower in the cold: ``tau`` doubles for every
``BOTTLE_SLOWDOWN_STEP_C`` below 20 C, and below ``BOTTLE_MIN_TEMP_C`` the
bottles are taken not to carbonate at all. Warmer than 20 C is not credited
as faster.

**Where it starts.** The CO2 already in the beer at packaging is what
fermentation left in it: the equilibrium at the warm end of fermentation and
the fermenter's pressure then (``starting_co2``). Beer chilled afterwards
could hold more, but only takes it up if CO2 is supplied, so the cold crash is
left out. The brewer can replace the figure with their own.

**Ready** is the first moment the curve is within ``READY_WITHIN_VOLUMES`` of
the target. When the conditions settle short of that, there is no date and the
answer says where they settle instead; when they settle more than
``OVER_CARBONATION_VOLUMES`` above the target, it says so too.

Pure functions, no database: the endpoint loads, this computes. Times are
timezone-aware UTC; a naive datetime (SQLite in the tests) is taken as UTC.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, List, Optional, Sequence

from modules.brewing_calculations import (
    PSI_TO_BAR,
    calculate_carbonation,
    co2_volumes_from_pressure,
)

# -- the model's constants ---------------------------------------------------

# Time constant of a full 19 L keg on gas at serving pressure, not shaken.
# exp(-7/3) = 0.097 and exp(-10/3) = 0.036: about 90 % of the way after a
# week and 96 % after ten days.
KEG_TIME_CONSTANT_DAYS = 3.0
# The keg that time constant is for, and the largest with a corny's diameter.
KEG_REFERENCE_VOLUME_L = 19.0
# No keg is taken to be faster than this, however little is in it.
KEG_MIN_TIME_CONSTANT_DAYS = 0.5

# Time constant of bottle conditioning at ``BOTTLE_REFERENCE_TEMP_C``:
# exp(-14/5) = 0.06, so two weeks warm closes 94 % of the gap.
BOTTLE_TIME_CONSTANT_DAYS = 5.0
BOTTLE_REFERENCE_TEMP_C = 20.0
# The time constant doubles for every this many degrees below the reference.
BOTTLE_SLOWDOWN_STEP_C = 8.0
# Below this the yeast is taken to be too cold to carbonate the bottles.
BOTTLE_MIN_TEMP_C = 12.0
# What bottles are kept at while they carbonate.
BOTTLE_TARGET_TEMP_RANGE_C = (18.0, 22.0)

# "Ready": within this many volumes of the target.
READY_WITHIN_VOLUMES = 0.1
# Settling more than this above the target is over-carbonation.
OVER_CARBONATION_VOLUMES = 0.3

# The warm end of fermentation: the last days before the cold crash (or before
# packaging, when the beer was not chilled first).
WARM_END_WINDOW_DAYS = 3.0
# A cold crash is looked for in this many days before packaging ...
COLD_CRASH_LOOKBACK_DAYS = 10.0
# ... and is a drop of at least this much from the warmest reading in them.
COLD_CRASH_DROP_C = 5.0

# With no reading and no plan to go by.
DEFAULT_FERMENTATION_TEMP_C = 20.0
DEFAULT_KEG_TEMP_C = 3.0
DEFAULT_BOTTLE_TEMP_C = 20.0
# The middle-of-the-road target the carbonation guide also falls back to.
DEFAULT_TARGET_VOLUMES = 2.4

# The equilibrium regression's own temperature range.
_MIN_TEMP_C = -10.0
_MAX_TEMP_C = 50.0

# The curve is sampled at most this often, and in at most this many points.
_MIN_SAMPLE_STEP = timedelta(hours=1)
_MAX_SAMPLES = 240
# A curve that never becomes ready is drawn until it has all but settled.
_SETTLED_AFTER_TIME_CONSTANTS = 5.0


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def equilibrium_volumes(temp_c: float, pressure_psi: float) -> float:
    """CO2 a beer holds once settled at a temperature and a gauge pressure.

    ``co2_volumes_from_pressure`` with the inputs kept inside what it can
    answer: the temperature within the regression's range, the pressure at or
    above zero (a gauge cannot read less), and never a negative volume.
    """
    temperature = min(max(float(temp_c), _MIN_TEMP_C), _MAX_TEMP_C)
    pressure = max(float(pressure_psi), 0.0)
    return max(co2_volumes_from_pressure(pressure, temperature), 0.0)


def pressure_for_volumes(temp_c: float, volumes: float) -> float:
    """The regulator pressure (psi) that holds ``volumes`` at ``temp_c``.

    ``calculate_carbonation``, never below zero: when the beer already holds
    the target without pressure, no pressure is what to set.
    """
    temperature = min(max(float(temp_c), _MIN_TEMP_C), _MAX_TEMP_C)
    return max(calculate_carbonation(temperature, volumes)["psi"], 0.0)


# -- readings ----------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """A reading as the estimate uses it: when, and what was read."""

    time: datetime
    temperature_c: Optional[float] = None
    pressure_psi: Optional[float] = None


def reading_from_row(row: Any) -> Reading:
    """A ``fermentation_readings`` row (bar) as a ``Reading`` (psi)."""
    bar = _num(getattr(row, "pressure_bar", None))
    return Reading(
        time=_aware(row.timestamp),
        temperature_c=_num(getattr(row, "temperature", None)),
        pressure_psi=None if bar is None else bar / PSI_TO_BAR,
    )


# -- where it starts ---------------------------------------------------------


@dataclass(frozen=True)
class StartingCo2:
    """The CO2 in the beer at packaging, and what the figure rests on."""

    volumes: float
    temperature_c: float
    pressure_psi: float
    # "readings": the warmest reading of the warm end of fermentation;
    # "plan": the fermentation profile's warmest step; "bottling": the beer
    # temperature on the priming record; "default": 20 C.
    temperature_source: str
    # "reading": a gauge reading; "plan": the profile step's target; "none".
    pressure_source: str


def _cold_crash_start(
    readings: Sequence[Reading], packaged_at: datetime
) -> datetime:
    """When the beer was last warm before packaging.

    Within ``COLD_CRASH_LOOKBACK_DAYS`` of packaging: when the last reading is
    at least ``COLD_CRASH_DROP_C`` below the warmest one, the beer was chilled
    before packaging, and the crash starts at the last reading still above
    the midpoint between the two. Otherwise there was no crash, and the warm
    end runs up to packaging.
    """
    since = packaged_at - timedelta(days=COLD_CRASH_LOOKBACK_DAYS)
    recent = [r for r in readings if r.time >= since and r.temperature_c is not None]
    if not recent:
        return packaged_at
    last = recent[-1].temperature_c
    warmest = max(r.temperature_c for r in recent)
    if warmest - last < COLD_CRASH_DROP_C:
        return packaged_at
    midpoint = (warmest + last) / 2.0
    return max(r.time for r in recent if r.temperature_c >= midpoint)


def _step_at(plan_steps: Sequence[Any], moment: datetime) -> Optional[Any]:
    """The laid-out plan step (``fermentation_plan.PlannedStep``) at a time."""
    for step in plan_steps:
        if step.start is None or step.end is None:
            continue
        if _aware(step.start) <= moment < _aware(step.end):
            return step
    return None


def _warmest_step(plan_steps: Sequence[Any]) -> Optional[Any]:
    """The profile's warmest step; the later one when two are as warm."""
    warmest = None
    for step in plan_steps:
        if step.temperature_c is None:
            continue
        if warmest is None or step.temperature_c >= warmest.temperature_c:
            warmest = step
    return warmest


def starting_co2(
    readings_before: Iterable[Reading],
    packaged_at: datetime,
    plan_steps: Sequence[Any] = (),
) -> StartingCo2:
    """The CO2 fermentation left in the beer: the default starting point.

    The equilibrium at the warm end of fermentation.

    - **Temperature**: the highest reading in the ``WARM_END_WINDOW_DAYS``
      before the cold crash (``_cold_crash_start``), or before packaging when
      the beer was not chilled. Warm beer holds less, and what came out of
      solution does not go back in by itself. With no readings: the
      fermentation profile's warmest step, else ``DEFAULT_FERMENTATION_TEMP_C``.
    - **Pressure**: the fermenter's gauge pressure then -- the latest pressure
      reading up to the end of that warm window, else the target of the plan
      step in force when the beer was warmest, else none (an airlock).

    ``readings_before`` are the batch's readings before packaging, from any
    source, hidden ones left out. ``plan_steps`` is the laid-out fermentation
    plan (``fermentation_plan.lay_out``), empty for a batch without a profile.
    """
    packaged_at = _aware(packaged_at)
    readings = sorted(
        (r for r in readings_before if _aware(r.time) < packaged_at),
        key=lambda r: r.time,
    )
    warm_until = _cold_crash_start(readings, packaged_at)
    warm_from = warm_until - timedelta(days=WARM_END_WINDOW_DAYS)
    window = [
        r
        for r in readings
        if warm_from <= r.time <= warm_until and r.temperature_c is not None
    ]

    warmest_step = _warmest_step(plan_steps)
    if window:
        warmest = max(window, key=lambda r: (r.temperature_c, r.time))
        temperature = warmest.temperature_c
        temperature_source = "readings"
        plan_step = _step_at(plan_steps, warmest.time)
    elif warmest_step is not None:
        temperature = warmest_step.temperature_c
        temperature_source = "plan"
        plan_step = warmest_step
    else:
        temperature = DEFAULT_FERMENTATION_TEMP_C
        temperature_source = "default"
        plan_step = None

    gauge = [
        r for r in readings if r.time <= warm_until and r.pressure_psi is not None
    ]
    if gauge:
        pressure = gauge[-1].pressure_psi
        pressure_source = "reading"
    elif plan_step is not None and plan_step.pressure_psi is not None:
        pressure = plan_step.pressure_psi
        pressure_source = "plan"
    else:
        pressure = 0.0
        pressure_source = "none"

    return StartingCo2(
        volumes=equilibrium_volumes(temperature, pressure),
        temperature_c=temperature,
        pressure_psi=max(pressure, 0.0),
        temperature_source=temperature_source,
        pressure_source=pressure_source,
    )


def bottling_co2(priming_temp_c: float) -> StartingCo2:
    """The CO2 in a beer at bottling: the equilibrium at its temperature, open."""
    return StartingCo2(
        volumes=equilibrium_volumes(priming_temp_c, 0.0),
        temperature_c=float(priming_temp_c),
        pressure_psi=0.0,
        temperature_source="bottling",
        pressure_source="none",
    )


# -- the curve ---------------------------------------------------------------


@dataclass(frozen=True)
class Piece:
    """One stretch of the curve under constant conditions.

    From ``start`` the beer moves from ``start_volumes`` towards
    ``equilibrium`` with time constant ``tau_days``; ``None`` means it does
    not move at all (bottles too cold to carbonate). A piece ends where the
    next one starts; the last one runs on.
    """

    start: datetime
    start_volumes: float
    equilibrium: float
    tau_days: Optional[float]
    temperature_c: float
    pressure_psi: Optional[float]
    # "record" (the batch's own figures), "target" or "reading".
    source: str

    def volumes_after(self, days: float) -> float:
        if self.tau_days is None or days <= 0:
            return self.start_volumes
        gap = self.start_volumes - self.equilibrium
        return self.equilibrium + gap * math.exp(-days / self.tau_days)

    def days_until(self, level: float) -> Optional[float]:
        """Days from ``start`` until the curve reaches ``level``, if it does."""
        if self.tau_days is None:
            return None
        gap = self.start_volumes - self.equilibrium
        remaining = level - self.equilibrium
        if gap == 0 or remaining == 0:
            return None
        ratio = remaining / gap
        # Between the start and the equilibrium, and not at either end.
        if ratio <= 0 or ratio >= 1:
            return None
        return -self.tau_days * math.log(ratio)


def _days(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 86400.0


def _chain(start_volumes: float, conditions: Sequence[tuple]) -> List[Piece]:
    """Pieces from ``(time, equilibrium, tau, temperature, pressure, source)``.

    Each piece starts at the volumes the one before it had reached.
    """
    pieces: List[Piece] = []
    volumes = start_volumes
    for start, equilibrium, tau, temperature, pressure, source in conditions:
        if pieces:
            volumes = pieces[-1].volumes_after(_days(start, pieces[-1].start))
        pieces.append(
            Piece(
                start=start,
                start_volumes=volumes,
                equilibrium=equilibrium,
                tau_days=tau,
                temperature_c=temperature,
                pressure_psi=pressure,
                source=source,
            )
        )
    return pieces


def _steps(
    started_at: datetime,
    readings: Iterable[Reading],
    temperature_c: float,
    pressure_psi: Optional[float],
    first_source: str,
) -> List[tuple]:
    """``(time, temperature, pressure, source)`` at the start and each reading.

    A reading that leaves a value out keeps the one in force before it.
    Readings before ``started_at`` are not the keg's or the bottles'. With no
    pressure to begin with (bottles), pressure is not followed at all.
    """
    follows_pressure = pressure_psi is not None
    steps = [(started_at, temperature_c, pressure_psi, first_source)]
    for reading in sorted(readings, key=lambda r: r.time):
        when = _aware(reading.time)
        if when < started_at:
            continue
        read_pressure = reading.pressure_psi if follows_pressure else None
        if reading.temperature_c is None and read_pressure is None:
            continue
        if reading.temperature_c is not None:
            temperature_c = reading.temperature_c
        if read_pressure is not None:
            pressure_psi = read_pressure
        steps.append((when, temperature_c, pressure_psi, "reading"))
    return steps


def keg_time_constant(
    volume_l: Optional[float], size_l: Optional[float]
) -> float:
    """Days: 3 for a full 19 L keg, less in proportion for a shallower beer.

    Up to 19 L a keg is taken to be a corny, whose diameter does not change
    with its size: the depth of the beer is its volume, whatever the keg
    holds (9.5 L is as deep in a 9.5 L keg as in a 19 L one). A larger keg is
    wider or taller in ways this does not know, so its fill fraction stands
    in. Never under ``KEG_MIN_TIME_CONSTANT_DAYS``; the full keg's figure
    when the volume or the size is not known.
    """
    if not volume_l or not size_l or volume_l <= 0 or size_l <= 0:
        return KEG_TIME_CONSTANT_DAYS
    depth = volume_l / (
        KEG_REFERENCE_VOLUME_L if size_l <= KEG_REFERENCE_VOLUME_L else size_l
    )
    return max(
        KEG_MIN_TIME_CONSTANT_DAYS, KEG_TIME_CONSTANT_DAYS * min(depth, 1.0)
    )


def keg_pieces(
    started_at: datetime,
    start_volumes: float,
    readings: Iterable[Reading],
    temperature_c: float,
    pressure_psi: float,
    first_source: str = "record",
    tau_days: float = KEG_TIME_CONSTANT_DAYS,
) -> List[Piece]:
    """The keg's curve: towards each stretch's equilibrium.

    ``tau_days`` is 3 for a full keg; ``keg_time_constant`` for one that is
    not.
    """
    started_at = _aware(started_at)
    return _chain(
        start_volumes,
        [
            (
                when,
                equilibrium_volumes(temperature, pressure),
                tau_days,
                temperature,
                pressure,
                source,
            )
            for when, temperature, pressure, source in _steps(
                started_at, readings, temperature_c, pressure_psi, first_source
            )
        ],
    )


def bottle_time_constant(temperature_c: float) -> Optional[float]:
    """Days: 5 at 20 C and warmer, doubling per 8 C colder; none below 12 C."""
    if temperature_c < BOTTLE_MIN_TEMP_C:
        return None
    colder_by = max(BOTTLE_REFERENCE_TEMP_C - temperature_c, 0.0)
    return BOTTLE_TIME_CONSTANT_DAYS * 2.0 ** (colder_by / BOTTLE_SLOWDOWN_STEP_C)


def bottle_pieces(
    started_at: datetime,
    start_volumes: float,
    target_volumes: float,
    readings: Iterable[Reading],
    temperature_c: float,
    first_source: str = "record",
) -> List[Piece]:
    """The bottles' curve: towards the priming target, slower when colder."""
    started_at = _aware(started_at)
    # Priming only adds CO2: a beer that already holds the target stays there.
    goal = max(target_volumes, start_volumes)
    return _chain(
        start_volumes,
        [
            (when, goal, bottle_time_constant(temperature), temperature, None, source)
            for when, temperature, _, source in _steps(
                started_at, readings, temperature_c, None, first_source
            )
        ],
    )


def volumes_at(pieces: Sequence[Piece], moment: datetime) -> float:
    """The curve's value at a time (the starting volumes before it starts)."""
    moment = _aware(moment)
    current = pieces[0]
    for piece in pieces:
        if piece.start <= moment:
            current = piece
    return current.volumes_after(_days(moment, current.start))


def ready_time(pieces: Sequence[Piece], target_volumes: float) -> Optional[datetime]:
    """The first moment the curve is within 0.1 volumes of the target."""
    low = target_volumes - READY_WITHIN_VOLUMES
    high = target_volumes + READY_WITHIN_VOLUMES
    for index, piece in enumerate(pieces):
        if low <= piece.start_volumes <= high:
            return piece.start
        # Coming up from below it meets the lower edge; from above, the upper.
        edge = low if piece.start_volumes < low else high
        days = piece.days_until(edge)
        if days is None:
            continue
        when = piece.start + timedelta(days=days)
        following = pieces[index + 1].start if index + 1 < len(pieces) else None
        if following is None or when <= following:
            return when
    return None


def sample(pieces: Sequence[Piece], until: datetime) -> List[tuple]:
    """``(time, volumes)`` along the curve from its start to ``until``.

    Evenly spaced, with a point where each piece starts, so a change of
    pressure shows as the bend it is.
    """
    start = pieces[0].start
    until = max(_aware(until), start)
    step = max((until - start) / _MAX_SAMPLES, _MIN_SAMPLE_STEP)
    times = {start, until}
    moment = start + step
    while moment < until:
        times.add(moment)
        moment += step
    times.update(p.start for p in pieces if start <= p.start <= until)
    return [(t, volumes_at(pieces, t)) for t in sorted(times)]


# -- the answer --------------------------------------------------------------


def _outcome(
    method: str,
    pieces: Sequence[Piece],
    target_volumes: float,
    ready_at: Optional[datetime],
    as_of: datetime,
) -> str:
    last = pieces[-1]
    if method == "bottles":
        if ready_at is not None and ready_at <= as_of:
            return "ready"
        if last.tau_days is None:
            return "too_cold"
        return "carbonating"
    if last.equilibrium > target_volumes + OVER_CARBONATION_VOLUMES:
        return "over"
    if last.equilibrium < target_volumes - READY_WITHIN_VOLUMES:
        return "short"
    if ready_at is not None and ready_at <= as_of:
        return "ready"
    return "carbonating"


def summarise(
    method: str,
    pieces: Sequence[Piece],
    target_volumes: float,
    as_of: Optional[datetime],
    draw_until: Optional[datetime] = None,
) -> dict:
    """What the page shows of a curve: now, where it is heading, when ready.

    ``as_of`` is now, or when the batch left conditioning: the curve of a
    finished batch stops there. ``None`` when that moment is not known; the
    answer is then for the end of the curve.

    ``outcome`` is one of ``carbonating``, ``ready``, ``short`` (the keg
    settles below the target, so there is no ready date), ``over`` (it
    settles more than 0.3 volumes above it) and ``too_cold`` (the bottles are
    below 12 C and are not carbonating).

    ``draw_until`` extends the sampled curve to at least that moment.
    """
    last = pieces[-1]
    ready_at = ready_time(pieces, target_volumes)

    # Drawn to the ready date; a curve with none, until it has all but settled.
    until = pieces[0].start
    if ready_at is not None:
        until = max(until, ready_at)
    if last.tau_days is not None:
        short = last.equilibrium < target_volumes - READY_WITHIN_VOLUMES
        if ready_at is None or (method == "keg" and short):
            settled = last.start + timedelta(
                days=_SETTLED_AFTER_TIME_CONSTANTS * last.tau_days
            )
            until = max(until, settled)
    as_of = until if as_of is None else max(_aware(as_of), pieces[0].start)
    until = max(until, as_of)
    # Kegs of one batch are drawn on one chart: the quicker one's curve runs
    # on to where the slowest one's ends.
    if draw_until is not None:
        until = max(until, _aware(draw_until))

    outcome = _outcome(method, pieces, target_volumes, ready_at, as_of)
    if outcome in ("short", "too_cold"):
        ready_at = None

    current = volumes_at(pieces, as_of)
    return {
        "as_of": as_of,
        "current_volumes": current,
        "percent": (current / target_volumes * 100.0) if target_volumes > 0 else None,
        "settles_at_volumes": last.equilibrium,
        "outcome": outcome,
        "ready_at": ready_at,
        "time_constant_days": last.tau_days,
        "conditions": {
            "temperature_c": last.temperature_c,
            "pressure_psi": last.pressure_psi,
            "source": last.source,
        },
        "curve": [{"time": t, "volumes": v} for t, v in sample(pieces, until)],
    }
