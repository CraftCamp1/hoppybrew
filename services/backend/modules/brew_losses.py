"""Where the wort went: losses and efficiency from the volumes measured on the day (#457).

The app used to run this backwards. A (since deleted) calculator *assumed*
an evaporation rate and a trub loss to *predict* a pre-boil volume, so a
figure nobody had measured drove the water plan. The brewer's answer when asked
what evaporation rate to type into a profile was that nobody knows until it
has been brewed -- so this module goes the other way: the brewer records the
volume at each step of the brew day, and every loss is the difference between
two of them.

The chain, all five optional::

    water in (strike + sparge)   batches.water_in_volume_l
      -> pre-boil, in the kettle  batches.pre_boil_volume_l
      -> post-boil                batches.post_boil_volume_l
      -> into the fermenter       batches.fermenter_volume_l
      -> packaged                 batches.packaged_volume_l   (since #399)

and the four losses between them:

==========  =========================  ==============================================
``mash``    water in -> pre-boil       grain absorption, mash tun deadspace, spills,
                                       and from it litres per kg of mashed grain
``boil``    pre-boil -> post-boil      evaporation, and from it a rate per hour
``kettle``  post-boil -> fermenter     trub, chiller and hoses
``ferment`` fermenter -> packaged      fermenter sludge (yeast cake) and transfer
==========  =========================  ==============================================

Three rules, each one a way this kind of number has gone wrong before:

1. **A missing input is "not recorded", never 0.** The Brewfather import left
   ``equipment.evap_rate`` at 0 on every profile and nobody noticed for
   months, because 0 looks like a measurement. A loss whose two volumes are
   not both recorded has ``status="not_recorded"``, ``loss_l=None`` and the
   names of the missing volumes. A brewer who skips one step still gets every
   loss that does not depend on it.
2. **A negative loss is not a number to show.** More wort after a step than
   before it means a measurement is wrong, or water was added (a top-up) and
   not recorded. Such a pair has ``status="inconsistent"``, ``loss_l=None``,
   and ``gain_l`` -- how much more came out than went in, as a positive
   number -- so the page can say what is odd without printing "-2 L".
3. **Derived, never stored.** Storing a difference invites it to drift from
   the two numbers it came from (``co2_volumes`` is the same rule, #397/#398).
   This is computed on every read.

Efficiency
----------

With the measured OG and the batch's own grain bill (its frozen recipe copy):

- **Potential** of each fermentable, in gravity points x litres per kg::

      (potential - 1) x 1000 x 8.3454

  ``potential`` is the BeerXML/Brewfather specific gravity of 1 lb in 1 US
  gallon (1.0368 for an 80 %-yield malt); 8.3454 converts lb/gal to kg/L, so
  sucrose (1.046) gives the textbook 384 points x L per kg. A row with no
  ``potential`` falls back to ``yield_`` x 46 ppg.
- Fermentables are split into **mashed** (grains, adjuncts) and **kettle**
  (sugar, extract): a kettle sugar dissolves completely, so it is counted at
  100 % and not credited to the mash. Fermentables added after the boil are
  left out entirely -- the OG was measured before them.
- **Mash efficiency** (the kettle's share of the grain's potential)::

      (OG points x post-boil L  -  kettle-sugar points) / grain points

  Gravity points x volume is conserved through the boil (evaporation only
  concentrates them), so the post-boil volume and the OG together give the
  extract that reached the kettle -- no pre-boil gravity needed.
- **Brewhouse efficiency** (the fermenter's share)::

      (OG points x fermenter L  -  kettle-sugar points x fermenter L / post-boil L)
          / grain points

  The sugar term scales with the share of the kettle that reached the
  fermenter. With no post-boil volume recorded, the sugar is subtracted in
  full, which understates the figure by the sugar lost to trub (a fraction of
  a percent on a typical recipe). With no kettle sugar, it is the textbook
  ``OG points x fermenter L / grain points``.

An efficiency at or below 0 % or above 100 % is impossible and means an input
is wrong; it is returned as ``status="inconsistent"`` with the computed value
in ``implausible_pct`` rather than as a measurement.

The same extract maths (:func:`extract_points`) also splits a recipe's
planned OG into the part that moves with the efficiency and the part kettle
sugar gives (:func:`planned_og_basis`), so the batch planner can show the OG
at the efficiency the pot measured beside the recipe's own -- and, run the
other way, estimates a recipe's OG from its grain bill (:func:`estimated_og`,
which ``modules.recipe_estimates`` uses for the recipe's ``est_og``).

Pure: nothing here touches the database. ``derive_for_batch`` reads an ORM
batch; everything else takes plain values.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from modules import beverage_types

# lb/US gal -> kg/L. One "point per pound per gallon" is this many points per
# kilogram per litre.
PPG_TO_PKL = 8.3454
# Sucrose's potential in points per pound per gallon: what a 100 % yield is.
SUCROSE_PPG = 46.0

# Fermentable ``type`` values (Brewfather / BeerXML) that dissolve rather than
# being mashed. Compared lower-cased. Anything else -- Grain, Adjunct, an
# unknown type -- is treated as mashed, which is the conservative choice: it
# puts the row in the denominator of the mash figure, never in the "free" pile.
KETTLE_TYPES = frozenset({"sugar", "extract", "dry extract", "liquid extract"})

RECORDED = "recorded"
NOT_RECORDED = "not_recorded"
INCONSISTENT = "inconsistent"

# The five volumes, in brew-day order: (key, batch column).
VOLUMES: Sequence[tuple] = (
    ("water_in", "water_in_volume_l"),
    ("pre_boil", "pre_boil_volume_l"),
    ("post_boil", "post_boil_volume_l"),
    ("fermenter", "fermenter_volume_l"),
    ("packaged", "packaged_volume_l"),
)
VOLUME_COLUMNS = {key: column for key, column in VOLUMES}

# The four losses: (key, from volume, to volume, what it is made of).
STEPS: Sequence[tuple] = (
    ("mash", "water_in", "pre_boil", "Grain absorption and mash tun deadspace"),
    ("boil", "pre_boil", "post_boil", "Evaporation"),
    ("kettle", "post_boil", "fermenter", "Trub, chiller and hoses"),
    ("ferment", "fermenter", "packaged", "Fermenter sludge and transfer"),
)
STEP_KEYS = tuple(key for key, _, _, _ in STEPS)

# What can be measured *inside* a step (0094), to split it into the parts the
# brewer named (#457: "hoses, the bottom sludge of the fermenter, evaporation,
# chiller and occasional spills, when taking out the mash basket"):
# (step, part key, what it is called).
LEFTOVERS: Sequence[tuple] = (
    ("kettle", "kettle_left", "Left in the kettle (trub and hops)"),
    ("ferment", "fermenter_left", "Left in the fermenter (yeast and sludge)"),
)
LEFTOVER_BY_STEP = {step: (key, label) for step, key, label in LEFTOVERS}
STEP_LABELS = {key: label for key, _, _, label in STEPS}
# What the rest of a step is, once its leftover is measured and taken out.
REST_WITH_LEFTOVER = {
    "kettle": "Chiller, hoses and transfer",
    "ferment": "Hoses and transfer to packaging",
}
# A spill, named by the step it happened at.
SPILL_LABELS = {
    "mash": "Spilled (lifting the mash basket)",
    "boil": "Boil-over",
    "kettle": "Spilled on the transfer",
    "ferment": "Spilled while packaging",
}
#: The step a spill is taken to be at when the brewer did not say: the
#: owner's "occasional spills, when taking out the mash basket".
DEFAULT_SPILL_STEP = "mash"


@dataclass(frozen=True)
class Fermentable:
    """One grain-bill row, as much of it as efficiency needs."""

    amount_kg: Optional[float]
    potential: Optional[float] = None
    yield_pct: Optional[float] = None
    kind: Optional[str] = None
    after_boil: bool = False

    @property
    def in_kettle(self) -> bool:
        return (self.kind or "").strip().lower() in KETTLE_TYPES

    def points_per_kg(self) -> Optional[float]:
        """Gravity points x litres one kilogram can give, or None if unknown."""
        if self.potential is not None and self.potential > 1:
            return (self.potential - 1.0) * 1000.0 * PPG_TO_PKL
        if self.yield_pct is not None and self.yield_pct > 0:
            return SUCROSE_PPG * self.yield_pct / 100.0 * PPG_TO_PKL
        return None


def fermentables_from_rows(rows: Iterable[Any]) -> List[Fermentable]:
    """``RecipeFermentable``-shaped objects -> :class:`Fermentable`."""
    return [
        Fermentable(
            amount_kg=getattr(row, "amount", None),
            potential=getattr(row, "potential", None),
            yield_pct=getattr(row, "yield_", None),
            kind=getattr(row, "type", None),
            after_boil=bool(getattr(row, "add_after_boil", False)),
        )
        for row in rows or ()
    ]


def _round(value: Optional[float], places: int) -> Optional[float]:
    return None if value is None else round(value, places)


def _volume(value: Any) -> Optional[float]:
    """A stored volume, or None for anything that is not a positive number."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    # 0 L into the kettle is not a measurement; neither is a negative one (the
    # write schema refuses both, this covers rows written some other way).
    return number if number > 0 else None


def loss_step(
    key: str,
    label: str,
    from_key: str,
    to_key: str,
    volumes: Dict[str, Optional[float]],
) -> Dict[str, Any]:
    """One loss between two volumes: recorded, not recorded, or inconsistent."""
    before = volumes.get(from_key)
    after = volumes.get(to_key)
    step: Dict[str, Any] = {
        "key": key,
        "label": label,
        "from_volume": from_key,
        "to_volume": to_key,
        "status": NOT_RECORDED,
        "loss_l": None,
        "loss_pct": None,
        "gain_l": None,
        "missing": [
            VOLUME_COLUMNS[name]
            for name, value in ((from_key, before), (to_key, after))
            if value is None
        ],
        "rate_l_per_h": None,
        "rate_pct_per_h": None,
        "rate_l_per_kg": None,
        # Filled by ``_split_step`` (0094): the spill recorded at this step,
        # the loss without it, and the parts the loss is made of.
        "spilled_l": None,
        "left_l": None,
        "gear_loss_l": None,
        "parts": [],
    }
    if before is None or after is None:
        return step
    # Rounded before the sign test, so 20.1 - 20.1 in floating point is 0 and
    # not a 3.5e-15 "gain".
    difference = round(before - after, 2)
    if difference < 0:
        step["status"] = INCONSISTENT
        step["gain_l"] = -difference
        return step
    step["status"] = RECORDED
    step["loss_l"] = difference
    step["loss_pct"] = round(difference / before * 100.0, 1)
    return step


def _part(key: str, label: str, litres: float, before: float) -> Dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "status": RECORDED,
        "loss_l": litres,
        "loss_pct": round(litres / before * 100.0, 1),
        "excess_l": None,
    }


def _split_step(
    step: Dict[str, Any],
    before: Optional[float],
    leftover_l: Optional[float],
    spilled_l: Optional[float],
) -> None:
    """Split a step's loss into the parts that were measured, and the rest.

    ``leftover_l`` is what stayed behind in the vessel (the kettle after the
    transfer, the fermenter after packaging), ``spilled_l`` a spill recorded
    at this step. Each is its own measurement, so both are kept on the step
    (``left_l``, ``spilled_l``) even when its two volumes are not both
    recorded. The rest is
    the loss minus both; a rest below zero means the parts add up to more
    than was lost, which is a wrong number somewhere -- ``status`` is then
    ``inconsistent`` and ``excess_l`` says by how much, never a negative
    litre count (rule 2).

    ``gear_loss_l`` is the loss without the spill: what the gear and the
    process lost, which is what the per-hour, per-kg and equipment figures
    are made from. A boil-over is not evaporation, and a mash basket dropped
    once is not what the next brew should plan for.
    """
    key = step["key"]
    step["spilled_l"] = spilled_l
    if key in LEFTOVER_BY_STEP:
        step["left_l"] = leftover_l
    if step["status"] != RECORDED:
        return
    loss = step["loss_l"]
    gear = round(loss - (spilled_l or 0.0), 2)
    step["gear_loss_l"] = gear if gear >= 0 else None

    known = []
    leftover = LEFTOVER_BY_STEP.get(key)
    if leftover is not None and leftover_l is not None:
        known.append((leftover[0], leftover[1], leftover_l))
    if spilled_l is not None:
        known.append(("spilled", SPILL_LABELS[key], spilled_l))
    parts = [_part(name, label, litres, before) for name, label, litres in known]

    rest_label = _rest_label(key, leftover_l is not None)
    rest = round(loss - sum(litres for _, _, litres in known), 2)
    if rest < 0:
        parts.append({
            "key": "rest", "label": rest_label, "status": INCONSISTENT,
            "loss_l": None, "loss_pct": None, "excess_l": -rest,
        })
    else:
        parts.append(_part("rest", rest_label, rest, before))
    step["parts"] = parts


def _rest_label(key: str, leftover_measured: bool) -> str:
    if leftover_measured and key in REST_WITH_LEFTOVER:
        return REST_WITH_LEFTOVER[key]
    return STEP_LABELS[key]


def _evaporation_rates(step: Dict[str, Any], before: Optional[float], boil_minutes) -> None:
    """Fill the per-hour rates on the boil step, when the boil length is known.

    From ``gear_loss_l``: a recorded boil-over is taken out first.
    """
    if step["status"] != RECORDED or not boil_minutes or boil_minutes <= 0:
        return
    if step["gear_loss_l"] is None:
        return
    hours = boil_minutes / 60.0
    step["rate_l_per_h"] = round(step["gear_loss_l"] / hours, 2)
    step["rate_pct_per_h"] = round(step["gear_loss_l"] / before * 100.0 / hours, 1)


def mashed_grain_kg(grain_bill: Optional[Sequence[Fermentable]]) -> Optional[float]:
    """Kilograms of fermentables that went through the mash, or None if unknown.

    Kettle sugars and extract dissolve in the boil and fermentables added
    after it never see the mash, so neither absorbs mash water. A mashed row
    whose amount is unknown makes the total unknown: leaving it out would
    inflate the litres-per-kg figure.
    """
    total = 0.0
    for row in grain_bill or ():
        if row.after_boil or row.in_kettle:
            continue
        if row.amount_kg is None:
            return None
        total += row.amount_kg
    return total if total > 0 else None


def _mash_rate(step: Dict[str, Any], grain_kg: Optional[float]) -> None:
    """Fill litres lost per kg of mashed grain on the mash step.

    The batch planner works out its water from a per-kg grain absorption
    (#457), so this is the measured counterpart of that figure. It is the
    whole mash loss -- absorption and mash tun deadspace -- divided by the
    grain, because that is what the brewer can measure. A spill recorded at
    the mash (0094) is taken out first (``gear_loss_l``).
    """
    if step["status"] != RECORDED or not grain_kg or grain_kg <= 0:
        return
    if step["gear_loss_l"] is None:
        return
    step["rate_l_per_kg"] = round(step["gear_loss_l"] / grain_kg, 3)


def _figure(
    missing: List[str], value: Optional[float], basis: Optional[str] = None
) -> Dict[str, Any]:
    """An efficiency figure. ``basis`` says which measurements it came from:
    ``pre_boil_gravity`` (gravity x volume in the kettle before the boil),
    ``og_post_boil`` or ``og_fermenter``. None when it is not recorded."""
    if missing:
        return {"status": NOT_RECORDED, "pct": None, "implausible_pct": None,
                "missing": missing, "basis": None}
    if value is None or value <= 0 or value > 100:
        return {"status": INCONSISTENT, "pct": None,
                "implausible_pct": _round(value, 1), "missing": [], "basis": basis}
    return {"status": RECORDED, "pct": round(value, 1), "implausible_pct": None,
            "missing": [], "basis": basis}


def bill_points(
    grain_bill: Optional[Sequence[Fermentable]],
) -> Tuple[float, float, bool]:
    """``(grain points, kettle points, every row known)`` of a grain bill, in points x L.

    What the bill can give at 100 %: the mashed rows (grains, adjuncts) and the
    kettle rows (sugar, extract) kept apart, because only the mashed rows
    depend on how well the mash did. Fermentables added after the boil are
    left out. The flag is False when a row's amount or strength is unknown.

    Shared by :func:`extract_points` (measured efficiency, which also needs
    something mashed) and :func:`estimated_og` (an all-extract bill has an OG
    too), so both read a malt's strength the same way.
    """
    grain_points = 0.0
    kettle_points = 0.0
    known = True
    for row in grain_bill or ():
        if row.after_boil:
            continue
        per_kg = row.points_per_kg()
        if row.amount_kg is None or per_kg is None:
            known = False
            continue
        if row.in_kettle:
            kettle_points += row.amount_kg * per_kg
        else:
            grain_points += row.amount_kg * per_kg
    return grain_points, kettle_points, known


def extract_points(
    grain_bill: Optional[Sequence[Fermentable]],
) -> Tuple[float, float, bool]:
    """``(grain points, kettle points, known)`` of a grain bill, in points x L.

    :func:`bill_points`, with ``known`` also False when nothing is mashed: an
    efficiency is a share of the grain's points, so a bill without grain has
    none -- leaving an unknown row out would inflate any figure divided by the
    total.
    """
    grain_points, kettle_points, known = bill_points(grain_bill)
    if grain_points <= 0:
        known = False
    return grain_points, kettle_points, known


def efficiencies(
    measured_og: Optional[float],
    post_boil_l: Optional[float],
    fermenter_l: Optional[float],
    grain_bill: Optional[Sequence[Fermentable]],
    pre_boil_gravity: Optional[float] = None,
    pre_boil_l: Optional[float] = None,
) -> Dict[str, Dict[str, Any]]:
    """Measured mash and brewhouse efficiency; see the module docstring.

    The mash efficiency is measured in the kettle when the pre-boil gravity
    and volume were both recorded (0094)::

        pre-boil points x pre-boil L / grain points

    -- kettle sugar goes in during the boil, after that sample, so nothing
    is taken off. Otherwise it is worked back from the OG and the post-boil
    volume, as before.

    ``grain_bill=None`` means "not looked at" (nothing else needed for an
    efficiency was recorded, so it was not worth a query): it is then not
    named as missing, because nobody knows that it is.
    """
    og_points = None
    if measured_og is not None and measured_og > 1:
        og_points = (measured_og - 1.0) * 1000.0

    grain_points, kettle_points, bill_known = extract_points(grain_bill)

    def missing(*volumes: tuple) -> List[str]:
        names = []
        if og_points is None:
            names.append("measured_og")
        names.extend(column for column, value in volumes if value is None)
        # An unread bill is only named when it is the one thing missing.
        if not bill_known and (grain_bill is not None or not names):
            names.append("grain_bill")
        return names

    pre_points = None
    if pre_boil_gravity is not None and pre_boil_gravity > 1:
        pre_points = (pre_boil_gravity - 1.0) * 1000.0

    mash_missing = missing(("post_boil_volume_l", post_boil_l))
    mash = None
    mash_basis = "og_post_boil"
    if pre_points is not None and pre_boil_l is not None and bill_known:
        mash_missing = []
        mash = pre_points * pre_boil_l / grain_points * 100.0
        mash_basis = "pre_boil_gravity"
    elif not mash_missing:
        mash = (og_points * post_boil_l - kettle_points) / grain_points * 100.0

    brewhouse_missing = missing(("fermenter_volume_l", fermenter_l))
    brewhouse = None
    if not brewhouse_missing:
        carried = fermenter_l / post_boil_l if post_boil_l else 1.0
        brewhouse = (
            (og_points * fermenter_l - kettle_points * carried) / grain_points * 100.0
        )

    return {
        "mash_efficiency": _figure(mash_missing, mash, mash_basis),
        "brewhouse_efficiency": _figure(brewhouse_missing, brewhouse, "og_fermenter"),
    }


def derive_brew_losses(
    *,
    water_in_l: Any = None,
    pre_boil_l: Any = None,
    post_boil_l: Any = None,
    fermenter_l: Any = None,
    packaged_l: Any = None,
    boil_minutes: Optional[float] = None,
    measured_og: Optional[float] = None,
    grain_bill: Optional[Sequence[Fermentable]] = None,
    planned_efficiency_pct: Optional[float] = None,
    mashed_kg: Optional[float] = None,
    kettle_left_l: Any = None,
    fermenter_left_l: Any = None,
    spilled_l: Any = None,
    spilled_step: Optional[str] = None,
    pre_boil_gravity: Optional[float] = None,
) -> Dict[str, Any]:
    """Every loss and both efficiencies, from whatever was recorded.

    ``mashed_kg`` (see :func:`mashed_grain_kg`) gives the mash step its loss
    per kg of grain. It is separate from ``grain_bill`` because the bill also
    decides which efficiency inputs are named as missing.

    ``kettle_left_l``, ``fermenter_left_l`` and a spill (``spilled_l`` at
    ``spilled_step``, the mash when not said) split the steps into parts;
    see :func:`_split_step` and :func:`where_it_went`.
    """
    volumes = {
        "water_in": _volume(water_in_l),
        "pre_boil": _volume(pre_boil_l),
        "post_boil": _volume(post_boil_l),
        "fermenter": _volume(fermenter_l),
        "packaged": _volume(packaged_l),
    }
    leftovers = {"kettle": _volume(kettle_left_l), "ferment": _volume(fermenter_left_l)}
    spills = _spills(spilled_l, spilled_step)
    steps = []
    for key, from_key, to_key, label in STEPS:
        step = loss_step(key, label, from_key, to_key, volumes)
        _split_step(step, volumes[from_key], leftovers.get(key), spills.get(key))
        if key == "boil":
            _evaporation_rates(step, volumes["pre_boil"], boil_minutes)
        elif key == "mash":
            _mash_rate(step, mashed_kg)
        steps.append(step)

    result: Dict[str, Any] = {
        "steps": steps,
        "boil_minutes": boil_minutes if boil_minutes and boil_minutes > 0 else None,
        "planned_efficiency_pct": _round(planned_efficiency_pct, 1),
        "where_it_went": where_it_went(volumes, leftovers, spills),
    }
    result.update(
        efficiencies(
            measured_og, volumes["post_boil"], volumes["fermenter"], grain_bill,
            pre_boil_gravity=pre_boil_gravity, pre_boil_l=volumes["pre_boil"],
        )
    )
    return result


def _spills(spilled_l: Any, spilled_step: Optional[str]) -> Dict[str, float]:
    """``{step: litres}`` for the recorded spill, or empty."""
    litres = _volume(spilled_l)
    if litres is None:
        return {}
    step = spilled_step if spilled_step in STEP_KEYS else DEFAULT_SPILL_STEP
    return {step: litres}


# Short names of the five points, for a merged row's ``merged_over``.
_POINT_INDEX = {name: i for i, (name, _) in enumerate(VOLUMES)}


def where_it_went(
    volumes: Dict[str, Optional[float]],
    leftovers: Dict[str, Optional[float]],
    spills: Dict[str, float],
) -> Dict[str, Any]:
    """Every litre from the first recorded volume to the last, part by part.

    The brewer's own question (#457): "register things as we brew, and then
    we can see where everything went". The answer is a list of rows, each a
    loss in litres and as a share of the first recorded volume (the water in,
    on a full day), ending with what is left at the last recorded volume (the
    keg, on a full day). On a consistent record the rows and the end add up
    to the start exactly, because each "rest" is worked out by difference.

    Between two recorded volumes that are neighbours, the rows are that
    step's parts (see :func:`_split_step`). A volume that was not recorded
    does not throw its neighbours away: the two losses either side of it are
    one row, labelled with both (``"Evaporation + chiller, hoses and
    transfer"``) and naming the volume that would have split them in
    ``merged_over``. A leftover or a spill inside such a span is still its
    own row, because it was measured.

    A span that gained volume is one ``inconsistent`` row with ``gain_l``; a
    span whose measured parts add up to more than it lost has an
    ``inconsistent`` rest with ``excess_l``. Either makes the whole
    ``status`` ``inconsistent``: the rows then do not add up, and the page
    says why.
    """
    recorded = [(name, volumes[name]) for name, _ in VOLUMES if volumes.get(name) is not None]
    if len(recorded) < 2:
        start = recorded[0] if recorded else None
        return {
            "status": NOT_RECORDED,
            "start": {"volume": start[0], "litres": start[1]} if start else None,
            "end": None,
            "rows": [],
        }

    base = recorded[0][1]

    def pct(litres: float) -> float:
        return round(litres / base * 100.0, 1)

    status = RECORDED
    rows: List[Dict[str, Any]] = []
    for (a_name, a_litres), (b_name, b_litres) in zip(recorded, recorded[1:]):
        a, b = _POINT_INDEX[a_name], _POINT_INDEX[b_name]
        span = list(STEP_KEYS[a:b])
        merged_over = [column for _, column in VOLUMES[a + 1:b]]
        span_key = "+".join(span)
        rest_label = " + ".join(
            _lower_first(_rest_label(step, leftovers.get(step) is not None)) if i else
            _rest_label(step, leftovers.get(step) is not None)
            for i, step in enumerate(span)
        )

        def row(key: str, label: str, litres: Optional[float], **extra: Any) -> Dict[str, Any]:
            entry = {
                "key": key,
                "label": label,
                "steps": span,
                "status": RECORDED,
                "litres": litres,
                "pct": pct(litres) if litres is not None else None,
                "gain_l": None,
                "excess_l": None,
                "merged_over": merged_over,
            }
            entry.update(extra)
            return entry

        total = round(a_litres - b_litres, 2)
        if total < 0:
            status = INCONSISTENT
            rows.append(row(f"{span_key}.rest", rest_label, None,
                            status=INCONSISTENT, gain_l=-total))
            continue

        known = []
        for step in span:
            leftover = LEFTOVER_BY_STEP.get(step)
            if leftover is not None and leftovers.get(step) is not None:
                known.append((f"{step}.{leftover[0]}", leftover[1], leftovers[step]))
            if step in spills:
                known.append((f"{step}.spilled", SPILL_LABELS[step], spills[step]))
        rows.extend(row(key, label, litres) for key, label, litres in known)
        rest = round(total - sum(litres for _, _, litres in known), 2)
        if rest < 0:
            status = INCONSISTENT
            rows.append(row(f"{span_key}.rest", rest_label, None,
                            status=INCONSISTENT, excess_l=-rest))
        else:
            rows.append(row(f"{span_key}.rest", rest_label, rest))

    end_name, end_litres = recorded[-1]
    return {
        "status": status,
        "start": {"volume": recorded[0][0], "litres": base},
        "end": {"volume": end_name, "litres": end_litres, "pct": pct(end_litres)},
        "rows": rows,
    }


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def batch_grain_bill(batch: Any) -> List[Fermentable]:
    """A batch's own grain bill: its inventory rows, else its recipe copy's.

    ``inventory_fermentables`` -- what ``create_batch`` and, since #598, the
    Brewfather import copy the recipe's fermentables into, and what the
    planning card shows and edits -- else the recipe copy's ``fermentables``
    (Brewfather batches imported before #598 have no inventory rows).

    Whether a row was added after the boil -- fruit in the fermenter, say,
    which gives the mash no extract -- is the row's own ``add_after_boil``
    (#602; ``copy_ingredients_to_batch`` copies it from the recipe row). A
    row that does not say (NULL: one from before the column that
    ``0089_column_types`` could not decide, or one added on the planning
    card) is taken as added after the boil when the recipe copy has a
    fermentable of that name that is -- the rule for every row until the
    column existed (#601).
    """
    rows = list(getattr(batch, "inventory_fermentables", None) or ())
    recipe = getattr(batch, "recipe", None)
    recipe_rows = list(getattr(recipe, "fermentables", None) or ())
    if not rows:
        return fermentables_from_rows(recipe_rows)
    after_boil_names = {
        (getattr(row, "name", None) or "").strip().lower()
        for row in recipe_rows
        if getattr(row, "add_after_boil", False)
    }

    def after_boil(row: Any) -> bool:
        flag = getattr(row, "add_after_boil", None)
        if flag is not None:
            return bool(flag)
        return (getattr(row, "name", None) or "").strip().lower() in after_boil_names

    return [
        dataclasses.replace(fermentable, after_boil=after_boil(row))
        for fermentable, row in zip(fermentables_from_rows(rows), rows)
    ]


def derive_for_batch(batch: Any) -> Dict[str, Any]:
    """:func:`derive_brew_losses` for an ORM ``Batches`` row.

    The boil length and planned efficiency come from the batch's own recipe
    copy (``is_batch``). The grain bill is the batch's own too, from whichever
    place it lives (``batch_grain_bill``): ``inventory_fermentables``, which
    the planning card shows and edits, else the recipe copy's
    ``fermentables``.

    The grain bill is only read when an efficiency or the mash loss per kg
    could be worked out, so a batch with neither costs no extra query.

    A batch of a drink not made from wort (a cider:
    ``beverage_types.is_wort_based``) has no mash and so no efficiency: its
    ``mash_efficiency``, ``brewhouse_efficiency`` and
    ``planned_efficiency_pct`` are None, and its bill is not read -- juice
    counted as mashed grain would make up an efficiency. Its volumes, steps
    and ``where_it_went`` are worked out as for any batch.
    """
    if not beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return _derive_without_a_mash(batch)
    recipe = getattr(batch, "recipe", None)
    boil_minutes = getattr(recipe, "boil_time", None) if recipe is not None else None
    planned = getattr(recipe, "efficiency", None) if recipe is not None else None
    pre_boil_gravity = getattr(batch, "pre_boil_gravity", None)
    needs_bill = (batch.measured_og is not None and (
        batch.post_boil_volume_l is not None or batch.fermenter_volume_l is not None
    )) or (pre_boil_gravity is not None and batch.pre_boil_volume_l is not None)
    needs_kg = batch.water_in_volume_l is not None and batch.pre_boil_volume_l is not None
    bill: Optional[Sequence[Fermentable]] = None
    if needs_bill or needs_kg:
        bill = batch_grain_bill(batch)
    return derive_brew_losses(
        water_in_l=batch.water_in_volume_l,
        pre_boil_l=batch.pre_boil_volume_l,
        post_boil_l=batch.post_boil_volume_l,
        fermenter_l=batch.fermenter_volume_l,
        packaged_l=batch.packaged_volume_l,
        boil_minutes=boil_minutes,
        measured_og=batch.measured_og,
        grain_bill=bill if needs_bill else None,
        planned_efficiency_pct=planned,
        mashed_kg=mashed_grain_kg(bill) if needs_kg else None,
        kettle_left_l=getattr(batch, "kettle_left_volume_l", None),
        fermenter_left_l=getattr(batch, "fermenter_left_volume_l", None),
        spilled_l=getattr(batch, "spilled_volume_l", None),
        spilled_step=getattr(batch, "spilled_step", None),
        pre_boil_gravity=pre_boil_gravity,
    )


def _derive_without_a_mash(batch: Any) -> Dict[str, Any]:
    """:func:`derive_for_batch` for a drink with no mash; see there."""
    recipe = getattr(batch, "recipe", None)
    result = derive_brew_losses(
        water_in_l=batch.water_in_volume_l,
        pre_boil_l=batch.pre_boil_volume_l,
        post_boil_l=batch.post_boil_volume_l,
        fermenter_l=batch.fermenter_volume_l,
        packaged_l=batch.packaged_volume_l,
        boil_minutes=getattr(recipe, "boil_time", None) if recipe is not None else None,
        kettle_left_l=getattr(batch, "kettle_left_volume_l", None),
        fermenter_left_l=getattr(batch, "fermenter_left_volume_l", None),
        spilled_l=getattr(batch, "spilled_volume_l", None),
        spilled_step=getattr(batch, "spilled_step", None),
    )
    result["mash_efficiency"] = None
    result["brewhouse_efficiency"] = None
    result["planned_efficiency_pct"] = None
    return result


# ---------------------------------------------------------------------------
# The recipe's OG at another efficiency (#457)
# ---------------------------------------------------------------------------


def kettle_sugar_share(
    grain_bill: Optional[Sequence[Fermentable]],
    planned_efficiency_pct: Optional[float],
) -> Optional[float]:
    """Share of a planned OG's gravity points that kettle sugar gives.

    The batch planner shows what the recipe's OG would be at the brewhouse
    efficiency its pot measured. Only the mashed part of the OG moves with
    the efficiency: kettle sugar and extract dissolve completely whatever the
    mash did. So the planner needs to know how the recipe's OG splits, and the
    split is this module's extract maths at the recipe's own efficiency::

        kettle points / (grain points x planned efficiency + kettle points)

    An all-grain bill is 0 without reading a single potential: every point
    then moves with the efficiency, whatever each malt's strength. A bill with
    kettle sugar needs every row's amount and strength and the planned
    efficiency, or the share is unknown (None) -- a guess would move the OG
    by the wrong amount. Fermentables added after the boil are left out, as
    in :func:`efficiencies`.
    """
    rows = [row for row in grain_bill or () if not row.after_boil]
    if not rows:
        return None
    if not any(row.in_kettle for row in rows):
        return 0.0
    grain_points, kettle_points, known = extract_points(rows)
    if not known or planned_efficiency_pct is None or planned_efficiency_pct <= 0:
        return None
    planned_points = grain_points * planned_efficiency_pct / 100.0 + kettle_points
    return round(kettle_points / planned_points, 4)


def estimated_og(
    grain_bill: Optional[Sequence[Fermentable]],
    batch_size_l: Optional[float],
    efficiency_pct: Optional[float],
) -> Optional[float]:
    """The OG a grain bill should give in ``batch_size_l`` at a brewhouse efficiency.

    The brewhouse efficiency formula of :func:`efficiencies` solved for the
    OG, with the same extract maths (:func:`bill_points`)::

        OG points = (grain points x efficiency + kettle points) / batch L

    Mashed rows count at the efficiency; kettle sugar and extract dissolve
    completely and count at 100 %. Fermentables added after the boil are left
    out, as everywhere in this module. ``batch_size_l`` is the volume into the
    fermenter -- BeerXML's ``BATCH_SIZE`` and Brewfather's ``batchSize`` --
    which is the volume a brewhouse efficiency is measured at.

    Worked through: 5 kg of pale malt at 1.037 (37 ppg) in 20 L at 75 % is
    5 x 37 x 8.3454 x 0.75 / 20 = 57.9 points, an OG of 1.058.

    None, never a guess, when a row's amount or strength is unknown (leaving it
    out would understate the OG), when the bill gives nothing, or when the
    volume or the efficiency is missing or impossible.
    """
    if batch_size_l is None or batch_size_l <= 0:
        return None
    if efficiency_pct is None or not 0 < efficiency_pct <= 100:
        return None
    grain_points, kettle_points, known = bill_points(grain_bill)
    if not known:
        return None
    points = grain_points * efficiency_pct / 100.0 + kettle_points
    if points <= 0:
        return None
    return 1.0 + points / batch_size_l / 1000.0


def planned_og_basis(
    planned_og: Optional[float],
    planned_efficiency_pct: Optional[float],
    grain_bill: Optional[Sequence[Fermentable]],
) -> Dict[str, Optional[float]]:
    """What the recipe's OG was planned at, to re-work it at another efficiency.

    ``og`` and ``efficiency_pct`` are the recipe copy's own, passed through
    unchanged (the planner keeps showing them as they are);
    ``kettle_sugar_share`` is :func:`kettle_sugar_share`. Each is None when it
    is not known, and the planner then shows no re-worked OG.

    The planner does the last step itself, because the efficiency it uses is
    the pot's (``measured_from_brews``), which a batch does not carry::

        OG points at E = OG points x ((1 - share) x E / planned + share)

    Anchoring on the recipe's own OG keeps whatever volume and losses the
    recipe was designed with; only the efficiency changes.
    """
    og = planned_og if planned_og is not None and 1.0 < planned_og < 1.2 else None
    efficiency = (
        planned_efficiency_pct
        if planned_efficiency_pct is not None and 0 < planned_efficiency_pct <= 100
        else None
    )
    return {
        "og": og,
        "efficiency_pct": _round(efficiency, 1),
        "kettle_sugar_share": kettle_sugar_share(grain_bill, efficiency),
    }


def planned_og_basis_for_batch(batch: Any) -> Dict[str, Optional[float]]:
    """:func:`planned_og_basis` for an ORM ``Batches`` row: its recipe copy and bill.

    A batch of a drink not made from wort (a cider) has no efficiency to
    re-work an OG at: ``efficiency_pct`` and ``kettle_sugar_share`` are None
    and ``og`` is the recipe copy's ``og``, else its ``est_og`` (the must
    estimate). Its bill is not read.
    """
    recipe = getattr(batch, "recipe", None)
    if not beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        og = None
        for column in ("og", "est_og"):
            value = getattr(recipe, column, None)
            if value is not None and 1.0 < value < 1.2:
                og = value
                break
        return {
            "og": og,
            "efficiency_pct": None,
            "kettle_sugar_share": None,
        }
    return planned_og_basis(
        getattr(recipe, "og", None),
        getattr(recipe, "efficiency", None),
        batch_grain_bill(batch),
    )


# ---------------------------------------------------------------------------
# Equipment: "measured over N brews"
# ---------------------------------------------------------------------------

#: How many of the most recent qualifying brews an average covers. Recent,
#: because gear and habits change; a new chiller should not take two years of
#: brews to show up.
RECENT_BREWS = 10

_EQUIPMENT_FIGURES = (
    # (name, where in a batch's derived losses, how many decimals)
    ("evaporation_l_per_h", ("step", "boil", "rate_l_per_h"), 2),
    ("evaporation_pct_per_h", ("step", "boil", "rate_pct_per_h"), 1),
    # The mash loss per kg of grain, not in litres: grain absorption scales
    # with the grain bill, so an average in litres would describe the
    # recipes, not the gear. Per kg is the unit the batch planner uses.
    ("grain_absorption_l_per_kg", ("step", "mash", "rate_l_per_kg"), 3),
    # Without a recorded spill (``gear_loss_l``): an accident is not the gear.
    ("trub_chiller_loss_l", ("step", "kettle", "gear_loss_l"), 2),
    ("fermenter_loss_l", ("step", "ferment", "gear_loss_l"), 2),
    # What stayed behind in each vessel, when it was measured (0094).
    ("kettle_left_l", ("step", "kettle", "left_l"), 2),
    ("fermenter_left_l", ("step", "ferment", "left_l"), 2),
    ("mash_efficiency_pct", ("efficiency", "mash_efficiency", "pct"), 1),
    ("brewhouse_efficiency_pct", ("efficiency", "brewhouse_efficiency", "pct"), 1),
)


def _pick(losses: Dict[str, Any], path: tuple) -> Optional[float]:
    kind, name, field = path
    if kind == "step":
        for step in losses["steps"]:
            if step["key"] == name:
                return step[field]
        return None
    # None for a batch with no mash (a cider): it has no efficiency to count.
    figure = losses[name]
    return figure[field] if figure is not None else None


def equipment_averages(
    brews: Iterable[Dict[str, Any]], recent: int = RECENT_BREWS
) -> Dict[str, Dict[str, Any]]:
    """Mean of each figure over the most recent brews that recorded it.

    ``brews`` is the derived losses of each batch brewed on the profile,
    **newest first**. Each figure counts only the brews where it is recorded
    and consistent -- an inconsistent pair is a wrong measurement, not a data
    point -- and takes at most ``recent`` of them, so every figure says over
    how many brews it was measured. ``mean`` is None, never 0, with 0 brews.
    """
    brews = list(brews)
    figures: Dict[str, Dict[str, Any]] = {}
    for name, path, places in _EQUIPMENT_FIGURES:
        values = [v for v in (_pick(b, path) for b in brews) if v is not None][:recent]
        figures[name] = {
            "mean": round(sum(values) / len(values), places) if values else None,
            "brews": len(values),
        }
    return figures
