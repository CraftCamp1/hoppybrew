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

Not here yet: back-sweetening after fermentation, and the ABV after it.

None, never a guess: with no liquid there is no must, and a fermentable row
whose amount or strength is unknown would understate the OG if it were left
out. A non-fermentable row of unknown strength is left out instead -- it is
in the OG and the FG alike, so the ABV does not depend on it.

Pure: no database access.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, List, Optional

from modules.brew_losses import PPG_TO_PKL, SUCROSE_PPG, Fermentable
from modules.brewing_calculations import calculate_abv

#: The fermentable ``type`` of a juice row, as the recipe editor writes it.
JUICE_TYPE = "Juice"
#: Litres one kilogram of dissolved sugar adds to a solution.
SUGAR_LITRES_PER_KG = 0.62
#: The lowest FG the estimate gives: a must that fermented out.
DRY_FG = 1.0
#: Points x litres one kilogram of pure sugar gives (sucrose, 46 ppg).
_SUCROSE_PKL = SUCROSE_PPG * PPG_TO_PKL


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
