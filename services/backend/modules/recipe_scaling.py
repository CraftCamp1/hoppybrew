"""Writing a scaled recipe back to the database (#452).

``POST /recipes/{id}/scale`` has computed a scaled recipe since long before
this module existed, and has never saved one. It returns the new numbers and
writes nothing, so there was no button anybody could wire to it: the preview
would show 50 L and the next page load would show 15 L again. This module is
the half that was missing.

Why it is a module rather than a block in the router: the rule "what does
scaling touch, and what must it leave alone" is a brewing rule, and the one
place it can be read in full. The list below *is* the rule.

    scales      ingredient amounts, batch_size, boil_size, the per-recipe
                water volume, and recipe_miscs.batch_size
    recomputed  ibu, est_color, abv, est_abv  (from the scaled recipe)
    carried     og, fg, efficiency, times, temperatures, percentages, hop
                alpha acids, style_id, water ion concentrations
    cleared     display_amount, display_batch_size, display_boil_size

Each line has a reason, and the two that are easy to get wrong:

**Water ion concentrations are carried, not scaled.** ``water`` stores ppm,
which is already per-litre. Doubling the water does not double the calcium
concentration -- it is the same water. Only ``water.amount``, a volume, scales.
Scaling the ions would be a chemistry error that no test of "the numbers got
bigger" would catch.

**OG and FG are carried, not recomputed, and that is the point of uniform
scaling.** Gravity points are ``(weight x yield x efficiency) / volume``
(Palmer, *How to Brew* 3rd ed. ch. 12), so a factor applied to both weight and
volume cancels. Same for Tinseth IBU (``utilisation x alpha mg/litre``) and
Morey colour (MCU = ``weight x colour / volume``). The beer does not change;
only the amount of it does. ``tests/test_endpoints/test_recipe_scaling.py``
asserts exactly that, which is a much stronger check than a table of expected
grams: it fails if any one amount is scaled by the wrong factor, missed, or
scaled twice.

**display_amount is cleared rather than recomputed.** The recipe page renders
``formatAmount(amount, display_amount)``, and its first line is ``if
(displayAmount) return displayAmount``. A stale string therefore does not look
untidy, it *wins over the scaled number* and shows the brewer the pre-scale
weight on the page they just scaled. Recomputing it would mean guessing which
unit the brewer meant; clearing it lets the numeric fallback tell the truth.
Live has these NULL on all 900 recipe-ingredient rows today, but the BeerXML
importer sets them, so this is a live hazard rather than a hypothetical one.
"""

from __future__ import annotations

import json
from typing import Optional

from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from logger_config import get_logger
from modules.recipe_service import scale_value

logger = get_logger(__name__)


# The four ingredient collections. Every one stores its quantity in ``amount``
# and its rendered string in ``display_amount``, so one loop covers all four.
_INGREDIENT_MODELS = (
    models.RecipeFermentable,
    models.RecipeHop,
    models.RecipeMisc,
    models.RecipeYeast,
)


def _scale_column(row, column: str, factor: float, *, as_int: bool = False) -> None:
    """Multiply one column in place, leaving ``None`` as ``None``.

    A missing amount stays missing. Writing 0 instead would be the "never show
    a missing value as 0" mistake in its most damaging form -- an ingredient
    the brewer has not weighed yet would become one the recipe says to leave
    out.
    """
    scaled = scale_value(getattr(row, column, None), factor)
    if scaled is None:
        return
    setattr(row, column, round(scaled) if as_int else scaled)


def snapshot_recipe(
    db: Session, recipe, *, version_name: str, notes: Optional[str] = None
):
    """Store the recipe as it is now in ``recipe_versions``, and return the row.

    Shared with ``POST /recipes/{id}/version`` so the two cannot drift: an undo
    is only an undo if it is written the same way the history page reads it.
    """
    highest = (
        db.query(models.RecipeVersion.version_number)
        .filter(models.RecipeVersion.recipe_id == recipe.id)
        .order_by(models.RecipeVersion.version_number.desc())
        .first()
    )
    version = models.RecipeVersion(
        recipe_id=recipe.id,
        version_number=(highest[0] + 1) if highest else 1,
        version_name=version_name,
        notes=notes,
        recipe_snapshot=json.dumps(
            schemas.Recipe.model_validate(recipe).model_dump(mode="json")
        ),
    )
    db.add(version)
    return version


def apply_scale(
    db: Session,
    recipe,
    *,
    target_batch_size: float,
    target_boil_size: Optional[float] = None,
) -> float:
    """Scale ``recipe`` in place to ``target_batch_size`` litres. Returns the factor.

    The caller has already validated the target and the recipe's own
    ``batch_size``; this does the writing. It does not commit -- the router
    owns the transaction, so a failure anywhere leaves the recipe exactly as it
    was rather than half-scaled (the shape #409 exposed).
    """
    original = float(recipe.batch_size)
    factor = target_batch_size / original

    snapshot_recipe(
        db,
        recipe,
        version_name=(
            f"Before scaling from {_litres(original)} to "
            f"{_litres(target_batch_size)} L"
        ),
        notes=(
            "Automatic snapshot taken before the recipe was scaled, so the "
            "original amounts can be read back."
        ),
    )

    for model_cls in _INGREDIENT_MODELS:
        for row in db.query(model_cls).filter(model_cls.recipe_id == recipe.id):
            _scale_column(row, "amount", factor)
            # recipe_miscs carries the batch size the amount was meant for.
            # Not rounded (#622): it was while the read schema declared it
            # ``int``, which it has not since 0089_column_types (#604).
            if isinstance(row, models.RecipeMisc):
                _scale_column(row, "batch_size", factor)
            row.display_amount = None

    for water in (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.recipe_id == recipe.id)
        .all()
    ):
        # ``amount`` is the only volume on this row; every other number is a
        # concentration. The column is Integer, hence the rounding.
        _scale_column(water, "amount", factor, as_int=True)
        water.display_amount = None

    recipe.batch_size = target_batch_size
    if target_boil_size is not None:
        recipe.boil_size = target_boil_size
    else:
        _scale_column(recipe, "boil_size", factor)
    recipe.display_batch_size = None
    recipe.display_boil_size = None

    logger.info(
        "Scaled recipe %s from %s L to %s L (factor %.4f)",
        recipe.id,
        original,
        target_batch_size,
        factor,
    )
    return factor


def _litres(value: float) -> str:
    """Render a volume without a trailing ``.0`` on whole litres."""
    return f"{value:g}"
