"""A recipe's estimated OG, FG and ABV, worked out from its ingredients.

Until this a recipe built in the app had no OG unless the brewer typed one when
creating it, and with no OG it had no IBU and no ABV either: nothing turned a
grain bill into a gravity. This module does, and ``recipe_service`` stores the
result in ``recipes.est_og``, ``est_fg`` and ``est_abv`` -- the columns the
importers already fill with the exporting program's estimates. No marker
column says which wrote them (that would need a migration): the ``est_``
prefix is the mark that they are estimates, kept apart from the brewer's own
``og``, ``fg`` and ``abv``.

The three figures
-----------------
- **OG** is ``brew_losses.estimated_og``: the brewhouse efficiency the batch
  page measures (#457, #543), solved for the OG, with the same extract maths::

      OG points = (grain points x efficiency + kettle points) / batch size L

  Mashed grain counts at the efficiency, sugar and extract at 100 %. One
  formula, so the OG the recipe page estimates and the OG the batch planner
  re-works at a measured efficiency cannot drift apart.
- **FG** from the OG the recipe is shown with -- its own ``og`` when it has
  one, the estimate otherwise -- and the yeast's apparent attenuation::

      FG = 1 + (OG - 1) x (1 - attenuation / 100)

  With more than one yeast the attenuation is the **average** of those that
  state one: a recipe that lists two strains is most often a co-pitch or a
  blend, and the average is the middle of what the two would do alone. A
  yeast without an attenuation is left out of the average. With none at all,
  :data:`TYPICAL_ATTENUATION_PCT` (75 %, a typical ale yeast) is used.
- **ABV** from that OG and the FG the recipe is shown with (its ``fg``, else
  the estimate), with ``brewing_calculations.calculate_abv``.

The efficiency is the recipe's own, else the brewhouse efficiency of its
equipment profile, else :data:`TYPICAL_EFFICIENCY_PCT` (75 %), so a recipe
built from scratch gets a figure; the page says which applies.

Cider
-----
A cider recipe (``beverage_type``) has no grain bill and no efficiency: its
three figures are the must's (``modules.must``), with the same rule about the
recipe's own ``og`` and ``fg``. Beer is everything above, unchanged.

What is never touched
---------------------
``og``, ``fg`` and ``abv`` are the brewer's own figures, typed or imported; this
module only reads them. An imported recipe's figures display as before.

Pure: no database access; the functions take ORM rows or schema objects and
read attributes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

from modules.brew_losses import estimated_og, fermentables_from_rows
from modules.brewing_calculations import calculate_abv
from modules.must import estimate_must, must_abv, must_rows

#: The estimate columns: a request that writes one itself is not re-estimated over.
ESTIMATE_COLUMNS = ("est_og", "est_fg", "est_abv")

#: Apparent attenuation used when no yeast states one: a typical ale yeast.
TYPICAL_ATTENUATION_PCT = 75.0
#: Brewhouse efficiency used when neither the recipe nor its equipment has one.
TYPICAL_EFFICIENCY_PCT = 75.0


@dataclass(frozen=True)
class RecipeEstimates:
    """What :func:`estimate_recipe` worked out; any figure may be None."""

    og: Optional[float] = None
    fg: Optional[float] = None
    abv: Optional[float] = None
    efficiency_pct: Optional[float] = None
    attenuation_pct: Optional[float] = None

    @property
    def any(self) -> bool:
        return any(value is not None for value in (self.og, self.fg, self.abv))


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is not a number here


def _gravity(value: Any) -> Optional[float]:
    """A plausible specific gravity, or None. ``Gravity`` refuses below 0.9."""
    number = _number(value)
    return number if number is not None and 0.9 <= number < 1.2 else None


def recipe_efficiency(recipe: Any) -> Optional[float]:
    """The brewhouse efficiency an estimate uses: the recipe's, else its equipment's.

    None when neither has a usable one (above 0, at most 100); the caller
    then falls back to :data:`TYPICAL_EFFICIENCY_PCT`.
    """
    for value in (
        getattr(recipe, "efficiency", None),
        getattr(getattr(recipe, "equipment", None), "brewhouse_efficiency", None),
    ):
        number = _number(value)
        if number is not None and 0 < number <= 100:
            return number
    return None


def yeast_attenuation(yeasts: Optional[Iterable[Any]]) -> Optional[float]:
    """Average apparent attenuation of the yeasts that state one, in percent.

    A value at or below 1 is read as a fraction (0.78 is 78 %), which some
    exports write; anything outside (0, 100] after that is ignored.
    """
    values = []
    for yeast in yeasts or ():
        number = _number(getattr(yeast, "attenuation", None))
        if number is None:
            continue
        if 0 < number <= 1:
            number *= 100.0
        if 0 < number <= 100:
            values.append(number)
    if not values:
        return None
    return sum(values) / len(values)


def estimated_fg(og: Optional[float], attenuation_pct: Optional[float]) -> Optional[float]:
    """``1 + (OG - 1) x (1 - attenuation)``; None without an OG above 1."""
    if og is None or og <= 1:
        return None
    if attenuation_pct is None or not 0 < attenuation_pct <= 100:
        attenuation_pct = TYPICAL_ATTENUATION_PCT
    return 1.0 + (og - 1.0) * (1.0 - attenuation_pct / 100.0)


def estimated_abv(og: Optional[float], fg: Optional[float]) -> Optional[float]:
    """``calculate_abv`` of the two, or None when it cannot be worked out."""
    if og is None or fg is None:
        return None
    try:
        return calculate_abv(og, fg)
    except ValueError:
        return None


def estimate_recipe(recipe: Any) -> RecipeEstimates:
    """The recipe's estimated OG, FG and ABV; see the module docstring.

    ``recipe`` is an ORM ``Recipes`` row or a ``schemas.Recipe``: it needs
    ``fermentables``, ``yeasts``, ``batch_size``, ``efficiency``, ``og``,
    ``fg`` and optionally ``equipment``.
    """
    if getattr(recipe, "beverage_type", None) == "cider":
        return _estimate_cider(recipe)
    efficiency = recipe_efficiency(recipe)
    if efficiency is None:
        efficiency = TYPICAL_EFFICIENCY_PCT
    og = estimated_og(
        fermentables_from_rows(getattr(recipe, "fermentables", None)),
        _number(getattr(recipe, "batch_size", None)),
        efficiency,
    )
    og = round(og, 4) if og is not None else None

    attenuation = yeast_attenuation(getattr(recipe, "yeasts", None))
    shown_og = _gravity(getattr(recipe, "og", None)) or og
    fg = estimated_fg(shown_og, attenuation)
    fg = round(fg, 4) if fg is not None else None
    shown_fg = _gravity(getattr(recipe, "fg", None)) or fg
    abv = estimated_abv(shown_og, shown_fg)
    abv = round(abv, 2) if abv is not None else None
    return RecipeEstimates(
        og=og,
        fg=fg,
        abv=abv,
        efficiency_pct=efficiency,
        attenuation_pct=attenuation if attenuation is not None else TYPICAL_ATTENUATION_PCT,
    )


def _estimate_cider(recipe: Any) -> RecipeEstimates:
    """A cider's figures: the must's gravity, fermented out (``modules.must``).

    No efficiency and no attenuation: neither enters it.
    """
    must = estimate_must(must_rows(getattr(recipe, "fermentables", None)))
    og = round(must.og, 4) if must.og is not None else None
    fg = round(must.fg, 4) if must.fg is not None else None
    shown_og = _gravity(getattr(recipe, "og", None)) or og
    shown_fg = _gravity(getattr(recipe, "fg", None)) or fg
    abv = must_abv(shown_og, shown_fg)
    return RecipeEstimates(og=og, fg=fg, abv=round(abv, 2) if abv is not None else None)


def ibu_gravity(recipe: Any) -> Optional[float]:
    """The gravity the IBU is worked out at: the recipe's ``og``, else ``est_og``."""
    return _gravity(getattr(recipe, "og", None)) or _gravity(getattr(recipe, "est_og", None))
