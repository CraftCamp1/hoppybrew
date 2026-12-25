"""What the AI may suggest: a recipe, a change to one, or a batch's profiles.

A proposal is checked and worked out here before anybody sees it, and changes
nothing. What the AI sends is a recipe in the words of the shared recipe format
(``modules/shared_recipe_format.py``: the same parts, limits and units); this
module turns it into the ``RecipeBase`` body the recipe endpoints take, runs the
app's own estimates on it and stores the finished body. **What is accepted is
that stored body**, so the figures on the card are the figures that are saved.

For a change the AI names only what changes. Everything else, down to the stock
links, the equipment, the picture and the taste notes, is taken from the recipe
as it is, and an unchanged number keeps the exact value it had.

:func:`accept` is called by the endpoint a person clicks and by nothing else.
There is no tool for it. It writes through ``recipe_service``, the same code as
``POST`` and ``PUT /recipes``, and refuses when the recipe is no longer the one
the change was made from.

The profiles of a batch are in ``batch_profiles.py``; reading, accepting and
dismissing are the same here for both.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from Database.timestamps import utc_now
from modules import recipe_scaling, recipe_service
from modules import shared_recipe_format as fmt
from modules.colour import srm_to_ebc
from modules.recipe_estimates import estimate_recipe, ibu_gravity
from modules.shared_recipes import match_style

from . import batch_profiles

KINDS = ("fermentables", "hops", "miscs", "yeasts")
TITLES = {
    "fermentables": "Fermentable", "hops": "Hop", "miscs": "Addition", "yeasts": "Yeast",
}

PRESERVATIVE_WARNING = (
    "{name} contains a preservative: sorbate or benzoate holds the yeast back, "
    "so fermentation may not start."
)


class ProposalRefused(ValueError):
    """What the AI sent is not a recipe the app can take. It is told why."""


class ProposalError(Exception):
    """An accept or dismiss that cannot be done; ``str()`` says why."""


class ProposalNotFound(ProposalError):
    def __init__(self):
        super().__init__("Proposal not found")


class ProposalClosed(ProposalError):
    pass


class ProposalStale(ProposalError):
    def __init__(self):
        super().__init__(
            "The recipe has changed since this proposal was made, so it was not "
            "updated. Save the proposal as a new recipe, or ask again."
        )


class BatchChanged(ProposalError):
    def __init__(self):
        super().__init__(
            "The batch or a profile has changed since this was suggested, so "
            "nothing was applied. Ask again."
        )


class RecipeGone(ProposalError):
    def __init__(self):
        super().__init__(
            "The recipe this change was for no longer exists. You can save the "
            "proposal as a new recipe."
        )


# --------------------------------------------------------------------------
# What the AI sends
# --------------------------------------------------------------------------


class _Fermentation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary: Optional[fmt.SharedStage] = None
    secondary: Optional[fmt.SharedStage] = None
    conditioning: Optional[fmt.SharedStage] = None


class ProposedRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[fmt.Text80] = None
    beverage_type: Optional[Literal["beer", "cider"]] = None
    method: Optional[Literal[fmt.METHODS]] = Field(None, description="Beer only")
    style: Optional[fmt.Text80] = Field(
        None, description="Name of an installed style, from search_styles"
    )
    batch_size_l: Optional[fmt._number(0.5, 5000)] = None
    boil_size_l: Optional[fmt._number(0.5, 10000)] = None
    boil_time_min: Optional[int] = Field(None, ge=0, le=600)
    efficiency_percent: Optional[fmt._number(1, 100)] = Field(
        None, description="Brewhouse efficiency; beer only"
    )
    planned_fg: Optional[fmt._number(0.98, 1.2)] = Field(
        None, description="Only to plan a drink that stops sweet. Else leave out."
    )
    fermentables: Optional[List[fmt.SharedFermentable]] = Field(None, min_length=1, max_length=40)
    hops: Optional[List[fmt.SharedHop]] = Field(None, max_length=60)
    miscs: Optional[List[fmt.SharedMisc]] = Field(None, max_length=40)
    yeasts: Optional[List[fmt.SharedYeast]] = Field(None, min_length=1, max_length=10)
    fermentation: Optional[_Fermentation] = None
    co2_volumes: Optional[fmt._number(0, 6)] = Field(None, description="Carbonation level")
    notes: Optional[fmt._long_text(4000)] = Field(
        None, description="The process, with mash steps and water. Replaces the notes."
    )


class ProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipe_id: Optional[int] = Field(
        None, description="The recipe to change. Leave out for a new recipe."
    )
    reason: fmt._long_text(600) = Field(
        description="One or two sentences for the user: what this is and why."
    )
    scale_to_batch_size_l: Optional[fmt._number(0.5, 5000)] = Field(
        None, description="Scales every amount of the recipe to this batch size first."
    )
    recipe: ProposedRecipe


def _unknown_keys(data: Dict[str, Any]) -> List[str]:
    """Keys of ingredient rows that mean nothing here.

    The shared format ignores a key it does not know. From an AI such a key is
    a misunderstanding ("weight": 5) that it can put right when it hears of it.
    """
    problems = []
    recipe = data.get("recipe")
    for kind in KINDS:
        rows = recipe.get(kind) if isinstance(recipe, dict) else None
        known = set(fmt.INGREDIENT_ROWS[kind][0].model_fields)
        for number, row in enumerate(rows if isinstance(rows, list) else [], start=1):
            for key in sorted(set(row) - known if isinstance(row, dict) else ()):
                problems.append(f"{TITLES[kind]} {number} has an unknown field {str(key)[:40]!r}.")
    return problems[:10]


def parse_input(data: Dict[str, Any]) -> ProposalInput:
    problems = _unknown_keys(data)
    try:
        # Lax: "5" from a model is 5. The limits are the same.
        parsed = ProposalInput.model_validate(data, strict=False)
    except ValidationError as exc:
        details = []
        for error in exc.errors()[:10]:
            where = ".".join(str(part) for part in error["loc"])
            details.append(f"{where}: {error['msg']}")
        raise ProposalRefused(" ".join(problems + details)) from exc
    if problems:
        raise ProposalRefused(" ".join(problems))
    return parsed


# --------------------------------------------------------------------------
# A recipe in the words of the format, for the comparison and the AI
# --------------------------------------------------------------------------


def _number(value: Optional[float], digits: int = 2) -> Optional[str]:
    return None if value is None else f"{round(float(value), digits):g}"


def ingredient_text(kind: str, doc: Dict[str, Any]) -> str:
    """``4.5 kg, 3.5 EBC, 80% yield``; ``25 g, Boil 60 min, 12% alpha``."""
    parts: List[Optional[str]] = []

    def add(key: str, form: str, digits: int = 2) -> None:
        if doc.get(key) is not None:
            parts.append(form.format(_number(doc[key], digits)))

    add("amount_kg", "{} kg", 3)
    add("amount_l", "{} L", 3)
    add("amount_g", "{} g")
    add("amount_ml", "{} ml")
    add("amount_items", "{} pcs")
    add("amount_packages", "{} pkg")
    if kind == "fermentables":
        add("colour_ebc", "{} EBC", 1)
        add("yield_percent", "{}% yield", 1)
        add("potential_sg", "SG {}", 4)
        if doc.get("contains_preservatives"):
            parts.append("contains preservatives")
        if doc.get("not_fermentable"):
            parts.append("not fermentable")
    elif kind in ("hops", "miscs"):
        use = [doc.get("use")]
        if doc.get("time_min") is not None:
            use.append(f"{_number(doc['time_min'])} min")
        if doc.get("days") is not None:
            use.append(f"{_number(doc['days'])} days")
        parts.append(" ".join(word for word in use if word) or None)
        add("alpha_percent", "{}% alpha")
        parts.append(doc.get("purpose"))
    else:
        add("attenuation_percent", "{}% attenuation")
        low, high = doc.get("min_temperature_c"), doc.get("max_temperature_c")
        if low is not None and high is not None:
            parts.append(f"{_number(low)}-{_number(high)} °C")
    return ", ".join(part for part in parts if part)


def _stage_text(days: Any, temperature: Any) -> Optional[str]:
    if days is None:
        return None
    text = f"{days} day" if days == 1 else f"{days} days"
    return text if temperature is None else f"{text} at {_number(temperature, 1)} °C"


def _facts(body: Any, style: Optional[str]) -> Dict[str, Optional[str]]:
    """The recipe's own values as label -> text, in the order they are shown."""

    def unit(value: Any, name: str) -> Optional[str]:
        return None if value is None else f"{_number(value)} {name}"

    beer = (body.beverage_type or "beer") == "beer"
    return {
        "Name": body.name,
        "Method": body.type if beer else None,
        "Style": style,
        "Batch size": unit(body.batch_size, "L"),
        "Boil size": unit(body.boil_size, "L") if beer else None,
        "Boil time": unit(body.boil_time, "min") if beer else None,
        "Efficiency": unit(body.efficiency, "%") if beer else None,
        "Primary": _stage_text(body.primary_age, body.primary_temp),
        "Secondary": _stage_text(body.secondary_age, body.secondary_temp),
        "Conditioning": _stage_text(body.age, body.age_temp),
        "Carbonation": body.carbonation_used,
        "Notes": body.notes or None,
    }


def figures(body: Any) -> Dict[str, Optional[float]]:
    """The five figures as the recipe page shows them."""
    beer = (body.beverage_type or "beer") == "beer"
    colour = getattr(body, "est_color", None)
    return {
        "og": body.og or body.est_og,
        "fg": body.fg or body.est_fg,
        "abv": body.abv or body.est_abv,
        "ibu": body.ibu if beer else None,
        "colour_ebc": round(srm_to_ebc(colour), 1) if beer and colour is not None else None,
    }


# --------------------------------------------------------------------------
# Building the body
# --------------------------------------------------------------------------

_AMOUNT = ("amount", "amount_is_weight", "display_amount")
_TIME = ("time", "display_time")
#: Format key -> the columns it decides, where the names differ.
_COLUMNS = {
    "amount_kg": _AMOUNT, "amount_l": _AMOUNT, "amount_g": _AMOUNT, "amount_ml": _AMOUNT,
    "amount_items": _AMOUNT, "amount_packages": _AMOUNT,
    "time_min": _TIME, "days": _TIME,
    "colour_ebc": ("color",), "yield_percent": ("yield_",), "potential_sg": ("potential",),
    "contains_preservatives": ("has_preservatives",),
    "alpha_percent": ("alpha",), "beta_percent": ("beta",),
    "purpose": ("use_for",), "attenuation_percent": ("attenuation",),
    "min_temperature_c": ("min_temperature",), "max_temperature_c": ("max_temperature",),
}
_ROW_SCHEMAS = {kind: spec[1] for kind, spec in recipe_service.RECIPE_INGREDIENTS.items()}


def _doc(kind: str, row: Any) -> Dict[str, Any]:
    return fmt.INGREDIENT_DOCS[kind](row, True)


def _key(text: Any) -> str:
    return str(text or "").strip().casefold()


def _match(kind: str, doc: Dict[str, Any], rows: List[Tuple[int, Any, dict]]) -> Optional[int]:
    """Which of the recipe's rows ``doc`` is, by name and, for a hop, its use."""
    named = [entry for entry in rows if _key(entry[2].get("name")) == _key(doc.get("name"))]
    if kind in ("hops", "miscs"):
        for same in (("use", "time_min", "days"), ("use",)):
            for index, _row, old in named:
                if all(old.get(key) == doc.get(key) for key in same):
                    return index
    return named[0][0] if named else None


def _overlay(kind: str, old: Any, old_doc: Dict[str, Any], part: BaseModel) -> Any:
    """``old`` with what ``part`` says differently. A key left out stays."""
    _part_type, to_row = fmt.INGREDIENT_ROWS[kind]
    new_row = to_row(part)
    update: Dict[str, Any] = {}
    for key, value in part.model_dump(exclude_none=True).items():
        if old_doc.get(key) == value:
            continue
        for column in _COLUMNS.get(key, (key,)):
            if column in type(old).model_fields:
                update[column] = new_row.get(column)
    return old.model_copy(update=update)


def _replace_rows(kind: str, old_rows: List[Any], parts: List[BaseModel]) -> List[Any]:
    """The rows ``parts`` asks for, each on top of the old row it is, if any."""
    left = [(index, row, _doc(kind, row)) for index, row in enumerate(old_rows)]
    rows = []
    for part in parts:
        index = _match(kind, part.model_dump(exclude_none=True), left)
        if index is None:
            rows.append(_ROW_SCHEMAS[kind](**fmt.INGREDIENT_ROWS[kind][1](part)))
            continue
        entry = next(item for item in left if item[0] == index)
        left.remove(entry)
        rows.append(_overlay(kind, entry[1], entry[2], part))
    return rows


def _row_changes(kind: str, pairs: List[Tuple[Optional[Any], Optional[Any]]]) -> List[Dict[str, Any]]:
    changes = []
    for old, new in pairs:
        before = _doc(kind, old) if old is not None else {}
        after = _doc(kind, new) if new is not None else {}
        if before == after:
            continue
        texts = [ingredient_text(kind, doc) if doc else None for doc in (before, after)]
        if before and after and texts[0] == texts[1]:
            # The difference is in something the line does not show.
            differing = [key for key in {**before, **after} if before.get(key) != after.get(key)]
            texts = [
                "; ".join(f"{key.replace('_', ' ')}: {doc.get(key, 'none')}" for key in differing)[:300]
                for doc in (before, after)
            ]
        changes.append({
            "group": TITLES[kind],
            "label": (after or before).get("name") or TITLES[kind],
            "before": texts[0],
            "after": texts[1],
            "kind": "added" if old is None else "removed" if new is None else "changed",
        })
    return changes


def _set_facts(body: Any, given: ProposedRecipe, style: Optional[Any]) -> None:
    """Write what ``given`` says over ``body``'s own columns, where it differs."""
    beer = body.beverage_type == "beer"
    simple = {
        "name": ("name", None), "batch_size_l": ("batch_size", "display_batch_size"),
        "notes": ("notes", None),
    }
    if beer:
        simple.update({
            "method": ("type", None), "boil_size_l": ("boil_size", "display_boil_size"),
            "boil_time_min": ("boil_time", None), "efficiency_percent": ("efficiency", None),
        })
    for key, (column, printed) in simple.items():
        value = getattr(given, key)
        old = getattr(body, column)
        if value is None or value == old:
            continue
        if isinstance(old, float) and round(old, 2) == value:
            continue  # the AI was shown the rounded number
        setattr(body, column, value)
        if printed:
            setattr(body, printed, None)
    if style is not None:
        body.style_id = style.id
    if given.co2_volumes is not None:
        text = fmt.carbonation_text(given.co2_volumes)
        if (fmt._carbonation_doc(body.carbonation_used) or {}).get("co2_volumes") != given.co2_volumes:
            body.carbonation_used = text
    stages = given.fermentation or _Fermentation()
    for stage, days, temperature, printed in (
        (stages.primary, "primary_age", "primary_temp", "display_primary_temp"),
        (stages.secondary, "secondary_age", "secondary_temp", "display_secondary_temp"),
        (stages.conditioning, "age", "age_temp", "display_age_temp"),
    ):
        if stage is None:
            continue
        setattr(body, days, stage.days)
        if stage.temperature_c is not None and stage.temperature_c != getattr(body, temperature):
            setattr(body, temperature, stage.temperature_c)
            setattr(body, printed, None)


def _as_recipe(body: Any, equipment: Any, **changes: Any) -> SimpleNamespace:
    """``body`` as the estimate code reads a recipe."""
    values = {name: getattr(body, name) for name in schemas.RecipeBase.model_fields}
    return SimpleNamespace(**{**values, "equipment": equipment, **changes})


def _work_out(body: Any, before: Optional[Any], equipment: Any, planned_fg: Optional[float]) -> None:
    """Every figure whose inputs changed, by the app's own estimate code.

    A figure whose inputs did not change stays as it is, an imported one
    included: the same rule as editing a recipe by hand. The brewer's own OG,
    FG and ABV describe the recipe as it was, so they give way to the estimate
    when what they depend on changes.
    """
    after = estimate_recipe(_as_recipe(body, equipment, og=None, fg=None))
    was = estimate_recipe(_as_recipe(before, equipment, og=None, fg=None)) if before else None
    new = before is None
    og_moved = new or after.og != was.og
    fg_moved = og_moved or after.fg != was.fg
    cider = body.beverage_type == "cider"

    if og_moved:
        body.og = body.display_og = None
        if not cider or (body.fg is not None and after.og is not None and body.fg >= after.og):
            body.fg = body.display_fg = None
    if fg_moved:
        body.abv = None
        if not cider:
            body.fg = body.display_fg = None
    if planned_fg is not None and planned_fg != body.fg:
        body.fg, body.abv, body.display_fg, fg_moved = planned_fg, None, None, True
    if og_moved or fg_moved:
        estimates = estimate_recipe(_as_recipe(body, equipment))
        if estimates.og is None or estimates.fg is None or estimates.abv is None:
            raise ProposalRefused(
                "The app cannot work out the OG, FG and ABV. Every malt, extract and "
                "sugar needs an amount and a yield_percent (search_ingredients has "
                "them); a juice needs amount_l and potential_sg; the planned FG must "
                "be below the OG."
            )
        body.est_og, body.est_fg, body.est_abv = estimates.og, estimates.fg, estimates.abv
    if cider:
        body.ibu = body.est_color = None
        return

    metrics = recipe_service.calculate_recipe_metrics(_as_recipe(body, equipment), body.batch_size)
    if new:
        body.ibu, body.est_color = metrics.ibu, metrics.srm
        return
    old = _as_recipe(before, equipment)
    old_metrics = recipe_service.calculate_recipe_metrics(old, before.batch_size or 0)
    resized = body.batch_size != before.batch_size
    if resized or metrics.ibu != old_metrics.ibu or ibu_gravity(body) != ibu_gravity(old):
        body.ibu = metrics.ibu
    if resized or metrics.srm != old_metrics.srm:
        body.est_color = metrics.srm


def _warnings(body: Any) -> List[str]:
    warnings = []
    for row in body.fermentables:
        if row.has_preservatives:
            warnings.append(PRESERVATIVE_WARNING.format(name=row.name))
    for row in body.hops:
        if row.alpha is None and (row.use or "") != "Dry Hop":
            warnings.append(f"{row.name} has no alpha acid, so it is not in the IBU.")
    if all(row.attenuation is None for row in body.yeasts) and body.beverage_type == "beer":
        warnings.append("No yeast has an attenuation, so the FG assumes 75%.")
    return warnings


@dataclass
class Built:
    kind: str
    recipe_id: Optional[int]
    fingerprint: Optional[str]
    body: Dict[str, Any]
    summary: Dict[str, Any]


def _checked(body: Any) -> "schemas.RecipeBase":
    """``body`` through the recipe endpoints' own validation."""
    try:
        return schemas.RecipeBase.model_validate(body.model_dump())
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise ProposalRefused(f"The recipe cannot be saved like this. {details}") from exc


def _style(db: Session, name: Optional[str], beverage_type: str) -> Optional[Any]:
    if name is None:
        return None
    style = match_style(db, fmt.SharedStyle(name=name), beverage_type)
    if style is None:
        raise ProposalRefused(
            f"The style {name!r} is not installed for {beverage_type}. Take a name from "
            "search_styles, or leave the style out."
        )
    return style


def _style_name(db: Session, style_id: Optional[int]) -> Optional[str]:
    style = db.get(models.BeerStyle, style_id) if style_id else None
    return style.name if style else None


def _refuse_hops_in_cider(given: ProposedRecipe, beverage_type: str) -> None:
    if beverage_type == "cider" and given.hops:
        raise ProposalRefused("A cider recipe has no hops in this app. Add them as a misc.")
    if beverage_type == "beer" and any(
        row.amount_l is not None for row in given.fermentables or ()
    ):
        raise ProposalRefused("In a beer recipe a fermentable is weighed: use amount_kg.")


def _build_new(db: Session, data: ProposalInput) -> Built:
    given = data.recipe
    if data.scale_to_batch_size_l is not None:
        raise ProposalRefused("scale_to_batch_size_l needs a recipe_id.")
    missing = [
        key for key in ("name", "beverage_type", "batch_size_l", "fermentables", "yeasts")
        if getattr(given, key) is None
    ]
    if missing:
        raise ProposalRefused("A new recipe also needs " + ", ".join(missing) + ".")
    _refuse_hops_in_cider(given, given.beverage_type)
    style = _style(db, given.style, given.beverage_type)
    body = schemas.RecipeBase(name=given.name, beverage_type=given.beverage_type)
    _set_facts(body, given, style)
    for kind in KINDS:
        to_row = fmt.INGREDIENT_ROWS[kind][1]
        rows = [_ROW_SCHEMAS[kind](**to_row(part)) for part in getattr(given, kind) or []]
        setattr(body, kind, rows)
    _work_out(body, None, None, given.planned_fg)
    body = _checked(body)
    facts = _facts(body, style.name if style else None)
    summary = {
        "name": body.name,
        "beverage_type": body.beverage_type,
        "reason": data.reason,
        "figures": {"before": None, "after": figures(body)},
        "changes": [],
        "facts": [
            {"label": label, "text": text}
            for label, text in facts.items() if text and label != "Name"
        ],
        "ingredients": [
            {"group": TITLES[kind], "label": row.name or TITLES[kind],
             "text": ingredient_text(kind, _doc(kind, row))}
            for kind in KINDS for row in getattr(body, kind)
        ],
        "warnings": _warnings(body),
    }
    return Built("new", None, None, body.model_dump(mode="json"), summary)


def _build_change(db: Session, data: ProposalInput) -> Built:
    given = data.recipe
    recipe = recipe_service.fetch_recipe(db, data.recipe_id)
    if recipe is None:
        raise ProposalRefused("There is no recipe with that recipe_id.")
    if recipe.is_batch:
        hint = f" Its recipe is {recipe.origin_recipe_id}." if recipe.origin_recipe_id else ""
        raise ProposalRefused(
            "That is the copy a batch was brewed from, which is never changed." + hint
        )
    before = schemas.RecipeBase.model_validate(recipe, from_attributes=True)
    before.beverage_type = before.beverage_type or "beer"
    if given.beverage_type not in (None, before.beverage_type):
        raise ProposalRefused("The beverage type of a recipe cannot be changed. Propose a new recipe.")
    _refuse_hops_in_cider(given, before.beverage_type)
    style = _style(db, given.style, before.beverage_type)

    body = before.model_copy(deep=True)
    if data.scale_to_batch_size_l is not None:
        _scale(body, data.scale_to_batch_size_l)
    _set_facts(body, given, style)
    changes: List[Dict[str, Any]] = []
    for kind in KINDS:
        old_rows, parts = getattr(body, kind), getattr(given, kind)
        if parts is not None:
            setattr(body, kind, _replace_rows(kind, old_rows, parts))
        changes += _kind_changes(kind, getattr(before, kind), getattr(body, kind), parts)
    if not body.batch_size or body.batch_size <= 0:
        raise ProposalRefused("The recipe has no batch size. Give batch_size_l.")
    _work_out(body, before, recipe.equipment, given.planned_fg)
    body = _checked(body)

    old_facts = _facts(before, recipe.style.name if recipe.style else None)
    new_facts = _facts(body, _style_name(db, body.style_id))
    changes = [
        {"group": "Recipe", "label": label, "before": old_facts[label], "after": new_facts[label],
         "kind": "changed"}
        for label in new_facts if old_facts[label] != new_facts[label]
    ] + changes
    if not changes and figures(before) == figures(body):
        raise ProposalRefused("Nothing in this proposal differs from the recipe as it is.")
    summary = {
        "name": body.name,
        "beverage_type": body.beverage_type,
        "reason": data.reason,
        "figures": {"before": figures(before), "after": figures(body)},
        "changes": changes,
        "facts": [],
        "ingredients": [],
        "warnings": _warnings(body),
    }
    return Built("change", recipe.id, fingerprint(recipe), body.model_dump(mode="json"), summary)


def _kind_changes(
    kind: str, before: List[Any], after: List[Any], parts: Optional[List[Any]]
) -> List[Dict[str, Any]]:
    """What a kind's rows came to, against the recipe as it is stored."""
    if parts is None:
        return _row_changes(kind, list(zip(before, after)))  # untouched, or scaled in place
    left = [(index, row, _doc(kind, row)) for index, row in enumerate(before)]
    pairs: List[Tuple[Optional[Any], Optional[Any]]] = []
    for row in after:
        index = _match(kind, _doc(kind, row), left)
        entry = next((item for item in left if item[0] == index), None)
        if entry is not None:
            left.remove(entry)
        pairs.append((entry[1] if entry else None, row))
    return _row_changes(kind, pairs + [(row, None) for _index, row, _doc_ in left])


def _scale(body: Any, target: float) -> None:
    if not body.batch_size or body.batch_size <= 0:
        raise ProposalRefused("The recipe has no batch size, so it cannot be scaled.")
    factor = target / body.batch_size
    for kind, rows in recipe_service.scaled_ingredients(body, factor).items():
        for row in rows:
            if getattr(row, "display_amount", None):
                row.display_amount = None if kind != "miscs" else _misc_amount(row)
        setattr(body, kind, rows)
    body.batch_size, body.display_batch_size = target, None
    body.boil_size, body.display_boil_size = recipe_service.scale_value(body.boil_size, factor), None


def _misc_amount(row: Any) -> Optional[str]:
    """A scaled misc's printed amount: the number is new, its unit is not."""
    unit = "".join(c for c in str(row.display_amount) if c.isalpha() or c.isspace()).strip()
    return f"{_number(row.amount)} {unit}".strip()


def build(db: Session, data: ProposalInput) -> Built:
    """A proposal ready to be shown and stored. Writes nothing."""
    return _build_new(db, data) if data.recipe_id is None else _build_change(db, data)


# --------------------------------------------------------------------------
# Is it still the same recipe?
# --------------------------------------------------------------------------


def fingerprint(recipe: "models.Recipes") -> str:
    """A hash over everything ``PUT /recipes/{id}`` replaces."""
    data = schemas.RecipeBase.model_validate(recipe, from_attributes=True).model_dump(mode="json")
    for kind in KINDS:
        data[kind] = sorted(json.dumps(row, sort_keys=True) for row in data[kind])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def is_stale(db: Session, proposal: "models.AIProposal") -> bool:
    if proposal.status != "open" or proposal.kind == "new":
        return False
    if proposal.kind == "batch":
        return batch_profiles.is_stale(db, proposal)
    recipe = recipe_service.fetch_recipe(db, proposal.recipe_id) if proposal.recipe_id else None
    return recipe is None or fingerprint(recipe) != proposal.recipe_fingerprint


def view(db: Session, proposal: "models.AIProposal") -> Dict[str, Any]:
    """What the card shows. ``stale`` is worked out each time it is asked."""
    return {
        "id": proposal.id,
        "kind": proposal.kind,
        "status": proposal.status,
        "recipe_id": proposal.recipe_id,
        "saved_recipe_id": proposal.saved_recipe_id,
        "batch_id": proposal.batch_id,
        "stale": is_stale(db, proposal),
        **proposal.summary,
    }


# --------------------------------------------------------------------------
# A person decides
# --------------------------------------------------------------------------


def _own(db: Session, proposal_id: int, user_id: Optional[int]) -> "models.AIProposal":
    """The user's own proposal, locked so a second click waits for the first."""
    proposal = (
        db.query(models.AIProposal)
        .join(models.AIChat, models.AIChat.id == models.AIProposal.chat_id)
        .filter(models.AIProposal.id == proposal_id, models.AIChat.user_id == user_id)
        .with_for_update(of=models.AIProposal)
        .populate_existing()
        .first()
    )
    if proposal is None:
        raise ProposalNotFound()
    if proposal.status != "open":
        raise ProposalClosed({
            "accepted": "This proposal was already saved.",
            "dismissed": "This proposal was dismissed.",
        }.get(proposal.status, "A later proposal replaced this one."))
    return proposal


def dismiss(db: Session, proposal_id: int, user_id: Optional[int]) -> "models.AIProposal":
    proposal = _own(db, proposal_id, user_id)
    proposal.status, proposal.decided_at = "dismissed", utc_now()
    db.commit()
    return proposal


def _free_name(db: Session, name: str) -> str:
    taken = db.query(models.Recipes.id).filter(models.Recipes.name == name).first()
    return recipe_service.free_clone_name(db, name) if taken else name


def accept(
    db: Session, proposal_id: int, user_id: Optional[int], mode: str
) -> "models.AIProposal":
    """Save the proposal: ``mode`` "update" (a change or a batch) or "new".

    One transaction with the recipe's own write (``recipe_service`` commits):
    either the recipe is saved and the proposal is marked, or neither. Before
    an update the recipe as it was goes into ``recipe_versions``.
    """
    try:
        proposal = _own(db, proposal_id, user_id)
        if proposal.kind == "batch":
            return _apply_to_batch(db, proposal, user_id, mode)
        body = schemas.RecipeBase.model_validate(proposal.body)
        proposal.status, proposal.decided_at = "accepted", utc_now()
        if mode == "update":
            saved = _update(db, proposal, body)
        else:
            source = db.get(models.Recipes, proposal.recipe_id) if proposal.recipe_id else None
            body.name = _free_name(db, body.name)
            saved = recipe_service.create_recipe(
                db, body, user_id,
                # A changed copy of a shared recipe is still an adaptation of it.
                shared_source=source.shared_source if source else None,
                computed=proposal.kind == "new",
                made_from_id=source.id if source else None,
            )
    except Exception:
        db.rollback()
        raise
    proposal.saved_recipe_id = saved.id
    db.commit()
    return proposal


def _apply_to_batch(
    db: Session, proposal: "models.AIProposal", user_id: Optional[int], mode: str
) -> "models.AIProposal":
    if mode != "update":
        raise ProposalClosed("This proposal is for a batch. There is no recipe to save.")
    # Locked and read again, so a choice made on the page lands before the comparison.
    db.query(models.Batches).filter(
        models.Batches.id == proposal.batch_id
    ).with_for_update(of=models.Batches).populate_existing().first()
    if batch_profiles.is_stale(db, proposal):
        raise BatchChanged()
    batch_profiles.apply(db, proposal, user_id)
    return proposal


def _update(db: Session, proposal: "models.AIProposal", body: "schemas.RecipeBase"):
    if proposal.kind != "change":
        raise ProposalClosed("This proposal is a new recipe. There is nothing to update.")
    if proposal.recipe_id is None:
        raise RecipeGone()
    # Locked, so a save by somebody else lands before the comparison or after
    # this update, never between them.
    db.flush()
    db.query(models.Recipes.id).filter(
        models.Recipes.id == proposal.recipe_id
    ).with_for_update().first()
    db.expire_all()
    recipe = recipe_service.fetch_recipe(db, proposal.recipe_id)
    if recipe is None:
        raise RecipeGone()
    if fingerprint(recipe) != proposal.recipe_fingerprint:
        raise ProposalStale()
    recipe_scaling.snapshot_recipe(
        db, recipe, version_name="Before an AI proposal",
        notes=f"Saved before accepting: {proposal.summary.get('reason', '')}"[:500],
    )
    return recipe_service.update_recipe(db, recipe.id, body)
