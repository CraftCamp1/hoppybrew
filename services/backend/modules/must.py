"""The gravity of a must: what a cider recipe's OG, FG and ABV are worked out from.

A beer's OG comes from a grain bill and a brewhouse efficiency
(``modules.brew_losses``). A cider has neither: its must is juice, blended,
with sugar or honey stirred in, and its gravity is the blend's.

Rows
----
The rows are the recipe's fermentables (docs/beverage-types.md):

- **A liquid**, measured in litres (``amount_is_weight`` is False): juice. Its
  ``potential`` is its own specific gravity, 1.050 for a typical apple juice.
  Water for diluting is a liquid at 1.000.
- **Anything weighed**, in kilograms (``amount_is_weight`` None or True):
  sugar, honey, concentrate, a sweetener. Its strength is read the way a
  malt's is (``brew_losses.Fermentable.points_per_kg``): from ``potential``
  as the gravity of 1 lb in 1 US gallon, else from ``yield_`` as the share of
  it that is sugar -- which for a syrup is its Brix.
- ``not_fermentable`` marks what the yeast leaves alone (lactose,
  erythritol, xylitol, stevia).

The blend
---------
::

    SG = 1 + sum(V_i x (SG_i - 1)) / sum(V_i)

over the liquids. A weighed row adds its points to the numerator, and to the
volume what it takes up once dissolved: :data:`SUGAR_LITRES_PER_KG` (0.62 L)
for each kilogram of sugar in it and 1 L for each kilogram of water in it.
One kilogram of sugar in 20 L of juice at 1.050 gives 1.067, not the 1.069
that ignoring its volume would.

The three figures
-----------------
- **OG** is the blend of every row.
- **FG** assumes the fermentable rows ferment out completely. Juice, sugar
  and honey are simple sugars, which every wine, cider and ale yeast
  ferments; a yeast's attenuation figure describes wort, with its
  unfermentable dextrins, and is not used. What is left is what the
  non-fermentable rows put in::

      FG = 1 + (non-fermentable points) / (must volume)

  and never below :data:`DRY_FG` (1.000). A dry cider really ends between
  0.996 and 1.002, because alcohol is lighter than water; the floor keeps the
  ABV from being overstated by a figure the recipe cannot know.
- **ABV** from that OG and FG with ``brewing_calculations.calculate_abv``,
  the formula the beer estimate uses. The recipe's own ``og`` and ``fg``,
  when it has them, take precedence, as they do for beer.

After fermentation
------------------
A cider can be stabilised (sulphite and sorbate, so the yeast cannot start
again) and back-sweetened. What went in at back-sweetening is a fermentable
row of the batch with the stage :data:`BACK_SWEETEN_STAGE`: it is not part of
the starting must (:func:`starting_rows`), and it changes two things.

- **The ABV.** The alcohol was made before the sweetener went in, from the OG
  down to the gravity just before it (:func:`fermented_abv`). A sweetener
  measured in litres (juice) thins it: ``fermented x V / (V + V_added)``
  (:func:`final_abv`). A weighed sweetener's own volume is ignored: a few
  hundred grams of sugar in 20 L move the figure by less than its last digit.
- **What a reading means.** The sweetener raises the gravity, so "OG minus
  this reading" understates the alcohol from then on. A reading taken after
  a back-sweetening counts the alcohol there was, plus whatever the gravity
  has fallen since from the gravity just after it -- a fermentation that
  started again (:meth:`BackSweetening.abv`).

A fermentable sweetener can ferment again unless the cider was stabilised
before it went in, and stabilised with sorbate: sulphite (Campden) alone does
not stop the yeast, and sorbate does not stop a yeast that is already working
(:func:`refermentation_risk`, :func:`refermentation_warning`). The other way
round, a cider that was stabilised will not carbonate from priming sugar
(:func:`priming_warning`).

None, never a guess: with no liquid there is no must, and a fermentable row
whose amount or strength is unknown would understate the OG if it were left
out. A non-fermentable row of unknown strength is left out instead -- it is
in the OG and the FG alike, so the ABV does not depend on it.

Pure: no database access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from modules import beverage_types
from modules.brew_losses import PPG_TO_PKL, SUCROSE_PPG, Fermentable
from modules.brewing_calculations import ABV_FACTOR, calculate_abv

#: The fermentable ``type`` of a juice row, as the recipe editor writes it.
JUICE_TYPE = "Juice"
#: Litres one kilogram of dissolved sugar adds to a solution.
SUGAR_LITRES_PER_KG = 0.62
#: The lowest FG the estimate gives: a must that fermented out.
DRY_FG = 1.0
#: Points x litres one kilogram of pure sugar gives (sucrose, 46 ppg).
_SUCROSE_PKL = SUCROSE_PPG * PPG_TO_PKL

#: The ``stage`` of a batch fermentable row that went in at back-sweetening.
BACK_SWEETEN_STAGE = "Back-sweeten"
#: The process steps (``modules/beverage_types.py``) the figures here read.
STABILISE_STEP = "stabilise"
BACK_SWEETEN_STEP = "back_sweeten"
#: Said wherever a fermentable sweetener meets a cider that was not
#: stabilised: the batch's ``finishing``, the packaging warnings.
REFERMENTATION_WARNING = (
    "A fermentable sweetener went in without stabilising: the yeast can start "
    "again. A keg carbonates further and the cider dries out; bottles must "
    "stay cold, or they can burst."
)
#: The same, for a cider whose ``stabilise`` step is recorded but whose
#: stabilising additives hold no sorbate.
REFERMENTATION_WITHOUT_SORBATE_WARNING = (
    "A fermentable sweetener went in, and this cider was stabilised without "
    "sorbate: Campden alone does not stop the yeast, so it can start again. "
    "A keg carbonates further and the cider dries out; bottles must stay "
    "cold, or they can burst."
)
#: The same, for a cider that was stabilised, but sweetened first or before the
#: stabiliser's wait was over.
REFERMENTATION_SWEETENED_EARLY_WARNING = (
    "By the times recorded, a fermentable sweetener went in before the "
    "stabiliser had done its work: sorbate does not stop a yeast that is "
    "already working, so it can go on. "
    "Check that the gravity holds still before you bottle. A keg carbonates "
    "further and the cider dries out; bottles must stay cold, or they can burst."
)
#: Priming a cider that was stabilised: said in the packaging sheet and in the
#: packaging warnings when priming is the carbonation chosen.
PRIMING_STABILISED_WARNING = (
    "This cider was stabilised: with sorbate in it the yeast cannot multiply, "
    "so priming sugar will not carbonate it. Force-carbonate it in a keg, or "
    "leave it still."
)
#: Priming a cider that can ferment again (:func:`refermentation_risk`).
PRIMING_OVERCARBONATION_WARNING = (
    "Priming this cider over-carbonates it: the yeast ferments the sweetener "
    "along with the priming sugar, well past the target, and bottles can "
    "burst. Stabilise it with sorbate and force-carbonate it in a keg, or "
    "sweeten with something the yeast leaves alone."
)

#: The ``use`` of an additive that goes in at stabilising, as the cider recipe
#: editor and the Stabilise step write it.
STABILISE_USE = "Stabilise"
#: How a sorbate is recognised by the name of an additive row: "Potassium
#: sorbate (E202)", "Kaliumsorbat", "sorban", "E 202"; not "Polysorbate".
#: The one rule: ``lib/finishing.ts`` holds the same pattern, and
#: ``tests/fixtures/sorbate_contract.json`` is what both are tested against.
SORBATE_PATTERN = r"\b(?:kalium)?sorbat|\bsorban|\be[\s-]?202\b"
_SORBATE = re.compile(SORBATE_PATTERN, re.IGNORECASE)


@dataclass(frozen=True)
class MustRow:
    """One fermentable row of a cider recipe, as much of it as the blend needs."""

    amount: Optional[float]
    is_volume: bool = False
    potential: Optional[float] = None
    yield_pct: Optional[float] = None
    fermentable: bool = True

    def points(self) -> Optional[float]:
        """Gravity points x litres the row brings, or None if unknown."""
        if self.amount is None or self.amount < 0:
            return None
        if self.is_volume:
            if self.potential is None or self.potential < 0.9:
                return None
            return self.amount * (self.potential - 1.0) * 1000.0
        per_kg = self._points_per_kg()
        return None if per_kg is None else self.amount * per_kg

    def litres(self) -> Optional[float]:
        """What the row adds to the must's volume, or None if unknown."""
        if self.amount is None or self.amount < 0:
            return None
        if self.is_volume:
            return self.amount
        per_kg = self._points_per_kg()
        if per_kg is None:
            return None
        sugar_share = min(per_kg / _SUCROSE_PKL, 1.0)
        return self.amount * (sugar_share * SUGAR_LITRES_PER_KG + (1.0 - sugar_share))

    def _points_per_kg(self) -> Optional[float]:
        return Fermentable(
            amount_kg=self.amount, potential=self.potential, yield_pct=self.yield_pct
        ).points_per_kg()


def must_rows(rows: Optional[Iterable[Any]]) -> List[MustRow]:
    """``RecipeFermentable``-shaped objects -> :class:`MustRow`."""
    return [
        MustRow(
            amount=getattr(row, "amount", None),
            is_volume=getattr(row, "amount_is_weight", None) is False,
            potential=getattr(row, "potential", None),
            yield_pct=getattr(row, "yield_", None),
            fermentable=not getattr(row, "not_fermentable", False),
        )
        for row in rows or ()
    ]


def blend_gravity(liquids: Iterable[tuple]) -> Optional[float]:
    """``1 + sum(V x (SG - 1)) / sum(V)`` of ``(litres, SG)`` pairs.

    None when there is nothing to blend. 15 L at 1.050 and 5 L at 1.060 is
    1.0525.
    """
    volume = 0.0
    points = 0.0
    for litres, gravity in liquids:
        volume += litres
        points += litres * (gravity - 1.0)
    if volume <= 0:
        return None
    return 1.0 + points / volume


@dataclass(frozen=True)
class MustEstimate:
    """What :func:`estimate_must` worked out; any figure may be None."""

    og: Optional[float] = None
    fg: Optional[float] = None
    volume_l: Optional[float] = None


def estimate_must(rows: Iterable[MustRow]) -> MustEstimate:
    """The OG, the FG and the volume of the must ``rows`` make.

    See the module docstring for the assumptions. All None when there is no
    liquid, or when a fermentable row's amount or strength is unknown.
    """
    volume = 0.0
    points = 0.0
    kept_points = 0.0  # what the yeast leaves: the non-fermentable rows
    has_liquid = False
    for row in rows:
        row_points = row.points()
        row_litres = row.litres()
        if row_points is None or row_litres is None:
            if row.fermentable:
                return MustEstimate()
            continue
        volume += row_litres
        points += row_points
        if not row.fermentable:
            kept_points += row_points
        if row.is_volume and row.amount:
            has_liquid = True
    if not has_liquid or volume <= 0:
        return MustEstimate()
    og = 1.0 + points / volume / 1000.0
    fg = max(DRY_FG, 1.0 + kept_points / volume / 1000.0)
    return MustEstimate(og=og, fg=fg, volume_l=volume)


def must_abv(og: Optional[float], fg: Optional[float]) -> Optional[float]:
    """``calculate_abv`` of the two, or None when it cannot be worked out."""
    if og is None or fg is None or og < fg:
        return None
    try:
        return calculate_abv(og, fg)
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# After fermentation: stabilising and back-sweetening
# --------------------------------------------------------------------------- #


def is_back_sweetener(row: Any) -> bool:
    """Whether a batch fermentable row went in at back-sweetening."""
    stage = getattr(row, "stage", None)
    return (
        isinstance(stage, str)
        and stage.strip().casefold() == BACK_SWEETEN_STAGE.casefold()
    )


def starting_rows(rows: Optional[Iterable[Any]]) -> List[Any]:
    """``rows`` without what went in at back-sweetening: the starting must."""
    return [row for row in rows or () if not is_back_sweetener(row)]


def back_sweeteners(rows: Optional[Iterable[Any]]) -> List[Any]:
    """The rows of ``rows`` that went in at back-sweetening."""
    return [row for row in rows or () if is_back_sweetener(row)]


def is_fermentable_sweetener(row: Any) -> bool:
    """A back-sweetening row the yeast can eat: not marked ``not_fermentable``."""
    return is_back_sweetener(row) and getattr(row, "not_fermentable", None) is not True


def litres_added(rows: Optional[Iterable[Any]]) -> float:
    """The litres the back-sweetening rows of ``rows`` added.

    The rows measured in litres (``amount_is_weight`` is False). A weighed
    sweetener's own volume is ignored.
    """
    total = 0.0
    for row in back_sweeteners(rows):
        amount = getattr(row, "amount", None)
        if getattr(row, "amount_is_weight", None) is False and amount and amount > 0:
            total += float(amount)
    return total


def _number(value: Any) -> Optional[float]:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def fermented_abv(og: Any, gravity_before: Any) -> Optional[float]:
    """The ABV fermentation made: from ``og`` down to ``gravity_before``.

    ``gravity_before`` is the gravity just before the sweetener went in (or
    the FG of a cider that was not sweetened). None when either is missing or
    the gravity is not below the OG.
    """
    og = _number(og)
    gravity_before = _number(gravity_before)
    if og is None or gravity_before is None or og <= 0 or gravity_before <= 0:
        return None
    if og <= gravity_before:
        return None
    return (og - gravity_before) * ABV_FACTOR


def dilution(volume_before_l: Any, volume_added_l: Any) -> float:
    """``V / (V + V_added)``; 1 when nothing was added or ``V`` is unknown."""
    before = _number(volume_before_l)
    added = _number(volume_added_l)
    if before is None or before <= 0 or added is None or added <= 0:
        return 1.0
    return before / (before + added)


def final_abv(
    fermented: Optional[float], volume_before_l: Any = None, volume_added_l: Any = None
) -> Optional[float]:
    """``fermented x V / (V + V_added)``: the ABV in the glass.

    ``fermented`` itself when nothing was added in litres or the volume
    before is unknown. 6.56 % in 19 L topped up with 1 L of juice is 6.23 %.
    """
    if fermented is None:
        return None
    return fermented * dilution(volume_before_l, volume_added_l)


def back_sweeten_plan(
    volume_l: float,
    gravity: float,
    juice_gravity: Optional[float] = None,
    original_gravity: Optional[float] = None,
    target_gravity: Optional[float] = None,
    target_abv: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    """How much juice brings a finished cider to a gravity or to an ABV.

    The Back-sweeten card's helper (``POST /calculators/back-sweeten``), asked
    before anything is recorded. ``volume_l`` of cider at ``gravity`` gets
    juice of ``juice_gravity``:

    - to ``target_gravity``: a blend by volume, ``V x (Gt - G) / (Gj - Gt)``.
      19 L at 1.000 to 1.004 with a 1.048 juice: 1.73 L.
    - to ``target_abv``: the dilution above turned around,
      ``V x (A / At - 1)``, where ``A`` is the fermented ABV from
      ``original_gravity`` down to ``gravity``. 19 L from 1.050 at 1.000
      (6.56 %) to 6 %: 1.78 L.

    Answers ``juice_l`` (two decimals), and for that amount ``gravity_after``
    (four decimals; None without a juice gravity) and ``abv_after`` (two
    decimals; None without an OG above the gravity), with ``abv_now``, the
    fermented ABV the cider has before anything goes in.

    ``ValueError`` with the sentence for the brewer when no amount gets
    there: a target gravity not above the gravity now, a juice not sweeter
    than the target, a target ABV not below the ABV now, or no OG to count an
    ABV from.
    """
    if (target_gravity is None) == (target_abv is None):
        raise ValueError("Give a target gravity or a target ABV, one of the two.")
    now = fermented_abv(original_gravity, gravity)
    if target_gravity is not None:
        if juice_gravity is None:
            raise ValueError("A target gravity needs the gravity of the juice.")
        if target_gravity <= gravity:
            raise ValueError("The target is not above the gravity the cider has now.")
        if juice_gravity <= target_gravity:
            raise ValueError(
                "The juice is not sweeter than the target: no amount of it gets there."
            )
        juice = volume_l * (target_gravity - gravity) / (juice_gravity - target_gravity)
    else:
        if now is None:
            raise ValueError(
                "This needs the measured OG of the batch, above the gravity before."
            )
        if target_abv >= now:
            raise ValueError(
                "The target is not below the ABV the cider has now: juice can only thin it."
            )
        juice = volume_l * (now / target_abv - 1)
    juice = round(juice, 2)
    after = None
    if juice_gravity is not None:
        after = round(
            (volume_l * gravity + juice * juice_gravity) / (volume_l + juice), 4
        )
    return {
        "juice_l": juice,
        "gravity_after": after,
        "abv_now": None if now is None else round(now, 2),
        "abv_after": None if now is None else round(final_abv(now, volume_l, juice), 2),
    }


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    """Naive times are UTC, as everywhere the database hands one back."""
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class BackSweetening:
    """A recorded back-sweetening, as much of it as a later reading needs.

    ``gravity_before`` and ``gravity_after`` are the gravities just before and
    just after the sweetener went in; ``volume_before_l`` the cider it went
    into and ``volume_added_l`` the litres it added.
    """

    done_at: Optional[datetime] = None
    gravity_before: Optional[float] = None
    gravity_after: Optional[float] = None
    volume_before_l: Optional[float] = None
    volume_added_l: float = 0.0

    def applies_to(self, when: Optional[datetime]) -> bool:
        """Whether a reading taken at ``when`` was taken at or after it."""
        done_at = _utc(self.done_at)
        when = _utc(when)
        return done_at is not None and when is not None and when >= done_at

    def with_gravity_before(self, gravity: Optional[float]) -> "BackSweetening":
        """This, with ``gravity`` where the record has no gravity before."""
        if self.gravity_before is not None or gravity is None:
            return self
        return replace(self, gravity_before=gravity)

    def refermented_points(self, gravity: Any) -> float:
        """How far ``gravity`` has fallen below the gravity just after; never < 0.

        0 when the record has no gravity after: the figures are then held
        where the back-sweetening left them.
        """
        gravity = _number(gravity)
        if self.gravity_after is None or gravity is None:
            return 0.0
        return max(0.0, self.gravity_after - gravity)

    def abv(self, og: Any, gravity: Any) -> Optional[float]:
        """The ABV at a reading of ``gravity`` taken after the back-sweetening.

        ``(og - gravity_before) x 131.25 x dilution``, plus
        ``max(0, gravity_after - gravity) x 131.25`` for a fermentation that
        started again. None when the fermented ABV cannot be worked out.
        """
        fermented = fermented_abv(og, self.gravity_before)
        if fermented is None:
            return None
        return (
            final_abv(fermented, self.volume_before_l, self.volume_added_l)
            + self.refermented_points(gravity) * ABV_FACTOR
        )

    def attenuation(self, og: Any, gravity: Any) -> Optional[float]:
        """The apparent attenuation, in percent, at a reading taken after it.

        The same fermented points -- ``og - gravity_before`` and whatever has
        fermented since -- over ``og - 1``. Above 100 once a fermentation that
        started again has eaten into the sweetener: that sugar was not in the
        OG. None when it cannot be worked out.
        """
        og = _number(og)
        if og is None or og <= 1.0 or fermented_abv(og, self.gravity_before) is None:
            return None
        points = (og - self.gravity_before) + self.refermented_points(gravity)
        return points / (og - 1.0) * 100.0


def _latest_step(steps: Optional[Iterable[Any]], step_key: str) -> Optional[Any]:
    """The record of ``step_key`` among ``steps``: the latest, if several."""
    found = [step for step in steps or () if getattr(step, "step_key", None) == step_key]
    if not found:
        return None
    far_past = datetime.min.replace(tzinfo=timezone.utc)
    return max(
        found,
        key=lambda step: (
            _utc(getattr(step, "done_at", None)) or far_past,
            getattr(step, "id", None) or 0,
        ),
    )


def _volume_before(batch: Any, step: Any) -> Optional[float]:
    """The cider the sweetener went into: the record's, else the batch's.

    Without a volume on the record it is the packaged volume (what is in the
    keg the sweetener went into; the one total, never the keg rows), then the
    volume into the fermenter, then the batch size.
    """
    for value in (
        getattr(step, "volume_before_l", None),
        getattr(batch, "packaged_volume_l", None),
        getattr(batch, "fermenter_volume_l", None),
        getattr(batch, "batch_size", None),
    ):
        number = _number(value)
        if number is not None and number > 0:
            return number
    return None


def back_sweetening_for_batch(batch: Any) -> Optional[BackSweetening]:
    """The batch's back-sweetening, or None: none recorded, or a drink of wort.

    From the latest ``back_sweeten`` step record and the batch's
    back-sweetening rows.
    """
    if beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return None
    step = _latest_step(getattr(batch, "steps", None), BACK_SWEETEN_STEP)
    if step is None:
        return None
    return BackSweetening(
        done_at=_utc(getattr(step, "done_at", None)),
        gravity_before=_number(getattr(step, "gravity_before", None)),
        gravity_after=_number(getattr(step, "gravity_after", None)),
        volume_before_l=_volume_before(batch, step),
        volume_added_l=litres_added(getattr(batch, "inventory_fermentables", None)),
    )


def is_sorbate(name: Any) -> bool:
    """Whether an additive of this name is a sorbate (:data:`SORBATE_PATTERN`)."""
    return bool(_SORBATE.search(str(name or "")))


def is_stabilise_use(use: Any) -> bool:
    """Whether an additive's ``use`` says it goes in at stabilising."""
    return str(use or "").strip().lower() == STABILISE_USE.lower()


def sorbate_listed(batch: Any) -> Optional[bool]:
    """What the batch's stabilising additives say about sorbate.

    The additives are the batch's ``inventory_miscs`` rows with the use
    :data:`STABILISE_USE`. True: one of them is a sorbate. False: there are
    some and none is -- the batch shows that sorbate was left out. None: none
    are listed, so the batch says nothing either way.
    """
    rows = [
        row
        for row in getattr(batch, "inventory_miscs", None) or ()
        if is_stabilise_use(getattr(row, "use", None))
    ]
    if not rows:
        return None
    return any(is_sorbate(getattr(row, "name", None)) for row in rows)


def _has_fermentable_sweetener(batch: Any) -> bool:
    rows = getattr(batch, "inventory_fermentables", None) or ()
    return any(is_fermentable_sweetener(row) for row in rows)


def _stabilised(batch: Any) -> bool:
    """A ``stabilise`` step is recorded."""
    return _latest_step(getattr(batch, "steps", None), STABILISE_STEP) is not None


def _wait_until(stabilise: Any) -> Optional[datetime]:
    """When the wait of a ``stabilise`` record is over; None without a wait."""
    done_at = _utc(getattr(stabilise, "done_at", None))
    hours = _number(getattr(stabilise, "wait_hours", None))
    if done_at is None or hours is None or hours <= 0:
        return None
    return done_at + timedelta(hours=hours)


def sweetened_early(batch: Any) -> bool:
    """Whether the sweetener went in before the stabiliser had worked.

    By the times of the records: the back-sweetening is earlier than every
    ``stabilise`` record's time plus its wait. One that was over in time is
    enough, so stabilising a second time later changes nothing. False while
    either record, or a time, is missing.
    """
    steps = list(getattr(batch, "steps", None) or ())
    sweetened_at = _utc(getattr(_latest_step(steps, BACK_SWEETEN_STEP), "done_at", None))
    ready = [
        _wait_until(step) or _utc(getattr(step, "done_at", None))
        for step in steps
        if getattr(step, "step_key", None) == STABILISE_STEP
    ]
    if sweetened_at is None or not ready or None in ready:
        return False
    return sweetened_at < min(ready)


def refermentation_risk(batch: Any) -> bool:
    """Whether a fermentable sweetener in this cider can ferment again.

    With a fermentable sweetener in, the risk stays unless a ``stabilise``
    step is recorded, the batch does not show that sorbate was left out
    (:func:`sorbate_listed` is not False) *and* the sweetener did not go in
    too early (:func:`sweetened_early`). Sulphite alone stuns the yeast; it
    is the sorbate that keeps it from multiplying, and only one that is not
    working yet. With no stabilising additives listed at all the record is
    trusted.
    """
    if beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return False
    if not _has_fermentable_sweetener(batch):
        return False
    return (
        not _stabilised(batch)
        or sorbate_listed(batch) is False
        or sweetened_early(batch)
    )


def refermentation_warning(batch: Any) -> Optional[str]:
    """The sentence for :func:`refermentation_risk`, or None without the risk.

    The one place it is chosen: the batch's ``finishing.warning`` (the
    Back-sweeten card, the packaging sheet, the Conditioning page) and the
    packaging save's warnings all read it from here.
    """
    if not refermentation_risk(batch):
        return None
    if not _stabilised(batch):
        return REFERMENTATION_WARNING
    if sorbate_listed(batch) is False:
        return REFERMENTATION_WITHOUT_SORBATE_WARNING
    return REFERMENTATION_SWEETENED_EARLY_WARNING


def priming_warning(batch: Any) -> Optional[str]:
    """What priming this cider with sugar would do, or None: nothing to say.

    - It can ferment again (:func:`refermentation_risk`): the yeast takes the
      sweetener along with the priming sugar, and it over-carbonates.
    - It was stabilised, and the batch does not show that sorbate was left
      out: the yeast cannot multiply, so the priming sugar stays sugar.

    A cider stabilised with sulphite alone and nothing fermentable added gets
    neither: its yeast recovers, and priming works, if slowly.
    """
    if beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return None
    if refermentation_risk(batch):
        return PRIMING_OVERCARBONATION_WARNING
    if _stabilised(batch) and sorbate_listed(batch) is not False:
        return PRIMING_STABILISED_WARNING
    return None


def _rounded(value: Optional[float], places: int = 2) -> Optional[float]:
    return None if value is None else round(value, places)


def finishing_for_batch(batch: Any) -> Optional[Dict[str, Any]]:
    """What was done to a cider after fermentation, and the ABV it leaves.

    None for a drink made from wort. Derived on every read (the batch
    response's ``finishing``) from the batch's ``stabilise`` and
    ``back_sweeten`` step records, its back-sweetening rows and its measured
    gravities; nothing here is stored.

    Not back-sweetened: the fermented ABV is from the measured OG and FG, and
    the final ABV is the same figure. Back-sweetened: the fermented ABV is
    from the measured OG and the record's gravity before, and the final ABV
    is that, thinned by the litres added.
    """
    if beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return None
    steps = list(getattr(batch, "steps", None) or ())
    rows = back_sweeteners(getattr(batch, "inventory_fermentables", None))
    stabilise = _latest_step(steps, STABILISE_STEP)
    sweetening = back_sweetening_for_batch(batch)
    og = getattr(batch, "measured_og", None)

    stabilised_at = _utc(getattr(stabilise, "done_at", None))
    wait_until = _wait_until(stabilise)

    if sweetening is not None:
        fermented = fermented_abv(og, sweetening.gravity_before)
        final = final_abv(
            fermented, sweetening.volume_before_l, sweetening.volume_added_l
        )
        volume_before = sweetening.volume_before_l
    else:
        fermented = fermented_abv(og, getattr(batch, "measured_fg", None))
        final = fermented
        volume_before = _volume_before(batch, None)

    warning = refermentation_warning(batch)
    return {
        "stabilised": stabilise is not None,
        "sorbate": sorbate_listed(batch),
        "stabilised_at": stabilised_at,
        "stabilise_wait_until": wait_until,
        "back_sweetened": sweetening is not None,
        "back_sweetened_at": None if sweetening is None else sweetening.done_at,
        "gravity_before": None if sweetening is None else sweetening.gravity_before,
        "gravity_after": None if sweetening is None else sweetening.gravity_after,
        "volume_before_l": volume_before,
        "volume_added_l": round(
            litres_added(getattr(batch, "inventory_fermentables", None)), 3
        ),
        "sweeteners": [
            {
                "id": getattr(row, "id", None),
                "name": getattr(row, "name", None) or "",
                "amount": _number(getattr(row, "amount", None)),
                "unit": "L" if getattr(row, "amount_is_weight", None) is False else "kg",
                "fermentable": getattr(row, "not_fermentable", None) is not True,
            }
            for row in rows
        ],
        "fermented_abv": _rounded(fermented),
        "final_abv": _rounded(final),
        "refermentation_risk": warning is not None,
        "warning": warning,
        "priming_warning": priming_warning(batch),
    }
