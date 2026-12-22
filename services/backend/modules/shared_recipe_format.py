"""The shared recipe format: one recipe as a file anybody can publish.

The files live in the public repository behind the Shared Recipes page
(``modules/shared_recipes.py`` fetches them). This module is the format alone:
what a file may hold, a file -> the recipe this app creates from it, and one of
this app's recipes -> a file. It does no I/O and takes no session.

The format's own definition is the repository's ``schema/recipe.schema.json``;
a copy is in ``tests/fixtures/shared_recipes/`` and
``tests/test_shared_recipe_contract.py`` holds the two sides together.

Reading is more forgiving than writing. A key this version does not know is
ignored, so a later addition to the format does not break an older install; a
``format_version`` this app does not know is refused. The repository's own
validator refuses unknown keys, because there a stray key is a mistake.

**The figures.** ``calculated`` is always the app's own estimate code run over
the document itself (:func:`calculated_figures`): the document is turned into
the recipe a copy would create, and that is estimated. So the figures in a
file, the figures on the library page and the figures of a copy cannot differ.

**What a file never holds**: the owner, prices, suppliers, stock, private notes
(``taste_notes``), the equipment, batches. :func:`document_from_recipe` builds
the file key by key from the columns named here, so a column added to
``recipes`` later is not published by default.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from types import SimpleNamespace
from typing import Annotated, Any, Dict, List, Literal, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

import Database.Schemas as schemas
from modules.colour import ebc_to_srm, srm_to_ebc
from modules.recipe_estimates import estimate_recipe, recipe_efficiency

FORMAT_VERSION = 1
LICENCE = "CC-BY-4.0"
#: A recipe file is a few kilobytes; nothing near this is a recipe.
MAX_RECIPE_BYTES = 64 * 1024

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SLUG_MIN, SLUG_MAX = 3, 60

# Angle brackets, control characters, and the invisible characters that turn
# text around or hide in it. The same set as the schema's patterns.
_INVISIBLE = "\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff"
_NOT_PLAIN = re.compile("[<>\x00-\x1f\x7f-\x9f" + _INVISIBLE + "]")
_NOT_PROSE = re.compile("[<>\x00-\x09\x0b-\x1f\x7f-\x9f" + _INVISIBLE + "]")


class InvalidSharedRecipe(ValueError):
    """The document is not a shared recipe; ``problems`` says why, in words."""

    def __init__(self, problems: List[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _plain(value: str) -> str:
    if _NOT_PLAIN.search(value):
        raise ValueError("must be plain text, without < or >")
    return value


def _prose(value: str) -> str:
    if _NOT_PROSE.search(value):
        raise ValueError("must be plain text, without < or >")
    return value


def _text(maximum: int):
    return Annotated[
        str, StringConstraints(min_length=1, max_length=maximum), AfterValidator(_plain)
    ]


def _long_text(maximum: int):
    return Annotated[
        str, StringConstraints(min_length=1, max_length=maximum), AfterValidator(_prose)
    ]


def _number(low: float, high: float):
    return Annotated[float, Field(ge=low, le=high, allow_inf_nan=False)]


Text40, Text60, Text80 = _text(40), _text(60), _text(80)
Text120, Text200 = _text(120), _text(200)
Note = _long_text(500)
Slug = Annotated[
    str,
    StringConstraints(min_length=SLUG_MIN, max_length=SLUG_MAX, pattern=SLUG_PATTERN),
    AfterValidator(_plain),
]
Tag = Annotated[
    str,
    StringConstraints(
        min_length=2, max_length=24, pattern=r"^[a-z0-9]+(?:[ -][a-z0-9]+)*$"
    ),
    AfterValidator(_plain),
]
HttpsUrl = Annotated[
    str,
    StringConstraints(max_length=200, pattern=r'^https://[^<>"\s\\]+$'),
    AfterValidator(_plain),
]
PublishedDate = Annotated[
    str, StringConstraints(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")
]
Temperature = _number(-5, 45)

FERMENTABLE_TYPES = ("Grain", "Extract", "Dry Extract", "Sugar", "Adjunct", "Juice")
HOP_FORMS = ("Pellet", "Leaf", "Plug", "Cryo", "Extract")
HOP_USES = ("Mash", "First Wort", "Boil", "Whirlpool", "Dry Hop")
MISC_TYPES = (
    "Fining", "Water Agent", "Spice", "Herb", "Flavor", "Nutrient", "Enzyme",
    "Stabiliser", "Acid", "Tannin", "Other",
)
MISC_USES = (
    "Mash", "Boil", "Whirlpool", "Must", "Primary", "Secondary", "Stabilise",
    "Bottling",
)
YEAST_TYPES = ("Ale", "Lager", "Wheat", "Wine", "Champagne", "Other")
YEAST_FORMS = ("Dry", "Liquid", "Slant", "Culture")
METHODS = ("All Grain", "Partial Mash", "Extract")


class _Part(BaseModel):
    """A piece of the document. Strict types (``true`` and ``"5"`` are not 5)."""

    model_config = ConfigDict(extra="ignore", strict=True)


def _exactly_one(part: BaseModel, *names: str) -> None:
    if sum(getattr(part, name) is not None for name in names) != 1:
        raise ValueError("needs exactly one of " + ", ".join(names))


class SharedFermentable(_Part):
    name: Text120
    type: Literal[FERMENTABLE_TYPES]
    amount_kg: Optional[_number(0, 1000)] = None
    amount_l: Optional[_number(0, 10000)] = None
    colour_ebc: Optional[_number(0, 2500)] = None
    yield_percent: Optional[_number(0, 100)] = None
    potential_sg: Optional[_number(0.9, 1.2)] = None
    origin: Optional[Text60] = None
    pasteurised: Optional[bool] = None
    contains_preservatives: Optional[bool] = None
    not_fermentable: Optional[bool] = None
    notes: Optional[Note] = None

    @model_validator(mode="after")
    def _one_amount(self):
        _exactly_one(self, "amount_kg", "amount_l")
        return self


class SharedHop(_Part):
    name: Text120
    amount_g: _number(0, 10000)
    alpha_percent: Optional[_number(0, 30)] = None
    beta_percent: Optional[_number(0, 30)] = None
    form: Optional[Literal[HOP_FORMS]] = None
    origin: Optional[Text60] = None
    use: Literal[HOP_USES]
    time_min: Optional[_number(0, 1440)] = None
    days: Optional[_number(0, 365)] = None
    notes: Optional[Note] = None


class SharedMisc(_Part):
    name: Text120
    type: Literal[MISC_TYPES]
    use: Optional[Literal[MISC_USES]] = None
    amount_g: Optional[_number(0, 100000)] = None
    amount_ml: Optional[_number(0, 100000)] = None
    amount_items: Optional[_number(0, 10000)] = None
    time_min: Optional[_number(0, 100000)] = None
    purpose: Optional[Text200] = None
    notes: Optional[Note] = None

    @model_validator(mode="after")
    def _one_amount(self):
        _exactly_one(self, "amount_g", "amount_ml", "amount_items")
        return self


class SharedYeast(_Part):
    name: Text120
    laboratory: Optional[Text80] = None
    product_id: Optional[Text40] = None
    type: Optional[Literal[YEAST_TYPES]] = None
    form: Optional[Literal[YEAST_FORMS]] = None
    amount_g: Optional[_number(0, 10000)] = None
    amount_packages: Optional[_number(0, 1000)] = None
    attenuation_percent: Optional[_number(0, 100)] = None
    min_temperature_c: Optional[Temperature] = None
    max_temperature_c: Optional[Temperature] = None
    flocculation: Optional[Text40] = None
    add_to_secondary: Optional[bool] = None
    notes: Optional[Note] = None

    @model_validator(mode="after")
    def _at_most_one_amount(self):
        if self.amount_g is not None and self.amount_packages is not None:
            raise ValueError("needs grams or packages, not both")
        return self


class SharedMashStep(_Part):
    name: Text60
    type: Optional[Literal["Infusion", "Temperature", "Decoction"]] = None
    temperature_c: _number(20, 100)
    time_min: Annotated[int, Field(ge=0, le=1440)]


class SharedMash(_Part):
    name: Optional[Text80] = None
    steps: Annotated[List[SharedMashStep], Field(min_length=1, max_length=12)]


class SharedWater(_Part):
    calcium_ppm: Optional[_number(0, 1000)] = None
    magnesium_ppm: Optional[_number(0, 1000)] = None
    sodium_ppm: Optional[_number(0, 1000)] = None
    chloride_ppm: Optional[_number(0, 1000)] = None
    sulfate_ppm: Optional[_number(0, 2000)] = None
    bicarbonate_ppm: Optional[_number(0, 1000)] = None


class SharedStage(_Part):
    days: Annotated[int, Field(ge=0, le=3650)]
    temperature_c: Optional[Temperature] = None


class SharedFermentation(_Part):
    primary: Optional[SharedStage] = None
    secondary: Optional[SharedStage] = None
    conditioning: Optional[SharedStage] = None


class SharedCarbonation(_Part):
    co2_volumes: _number(0, 6)


class SharedTargets(_Part):
    og: Optional[_number(1.0, 1.2)] = None
    fg: Optional[_number(0.98, 1.2)] = None


class SharedFigures(_Part):
    og: _number(1.0, 1.2)
    fg: _number(0.98, 1.2)
    abv_percent: _number(0, 25)
    ibu: Optional[_number(0, 250)] = None
    colour_ebc: Optional[_number(0, 300)] = None


class SharedStyle(_Part):
    name: Text80
    code: Optional[_text(12)] = None
    guide: Optional[Text60] = None


class SharedOrigin(_Part):
    """The recipe another one was adapted from."""

    name: Text80
    author: Text60
    licence: Literal[LICENCE]
    url: Optional[HttpsUrl] = None


class SharedRecipe(_Part):
    """One recipe file, format version 1."""

    format_version: Literal[FORMAT_VERSION]
    slug: Slug
    name: Text80
    beverage_type: Literal["beer", "cider"]
    method: Optional[Literal[METHODS]] = None
    style: Optional[SharedStyle] = None
    author: Text60
    licence: Literal[LICENCE]
    based_on: Optional[SharedOrigin] = None
    description: _long_text(1000)
    notes: Optional[_long_text(4000)] = None
    brewed: Literal["yes", "not yet"]
    date_added: PublishedDate
    tags: Annotated[List[Tag], Field(max_length=10)] = Field(default_factory=list)
    batch_size_l: _number(0.5, 5000)
    boil_size_l: Optional[_number(0.5, 10000)] = None
    boil_time_min: Optional[Annotated[int, Field(ge=0, le=600)]] = None
    efficiency_percent: Optional[_number(1, 100)] = None
    targets: Optional[SharedTargets] = None
    fermentables: Annotated[List[SharedFermentable], Field(min_length=1, max_length=40)]
    hops: Annotated[List[SharedHop], Field(max_length=60)] = Field(default_factory=list)
    miscs: Annotated[List[SharedMisc], Field(max_length=40)] = Field(default_factory=list)
    yeasts: Annotated[List[SharedYeast], Field(min_length=1, max_length=10)]
    mash: Optional[SharedMash] = None
    water: Optional[SharedWater] = None
    fermentation: Optional[SharedFermentation] = None
    carbonation: Optional[SharedCarbonation] = None
    calculated: SharedFigures


# --------------------------------------------------------------------------
# Reading a document
# --------------------------------------------------------------------------

_KIND_LABELS = {
    "fermentables": "Fermentable", "hops": "Hop", "miscs": "Addition",
    "yeasts": "Yeast", "steps": "Mash step", "tags": "Tag",
}
_FIELD_LABELS = {
    "name": "the name", "author": "the name to credit", "description": "the description",
    "notes": "the notes", "licence": "the licence", "slug": "the slug",
    "fermentables": "the fermentables", "yeasts": "the yeast", "hops": "the hops",
    "batch_size_l": "the batch size", "calculated": "the figures", "style": "the style",
    "amount_g": "the amount", "alpha_percent": "the alpha acid", "type": "the type",
}


def _problem(error: Dict[str, Any]) -> str:
    """One pydantic error as a short sentence that says where it is."""
    where: List[str] = []
    location = list(error.get("loc") or ())
    index = 0
    while index < len(location):
        key = location[index]
        following = location[index + 1] if index + 1 < len(location) else None
        if key in _KIND_LABELS and isinstance(following, int):
            where.append(f"{_KIND_LABELS[key]} {following + 1}")
            index += 2
            continue
        where.append(_FIELD_LABELS.get(key, str(key).replace("_", " ")))
        index += 1
    context = error.get("ctx") or {}
    message = {
        "missing": "is missing",
        "too_short": "is missing",
        "string_too_short": "is empty",
        "too_long": f"has more than {context.get('max_length')}",
        "string_too_long": f"is longer than {context.get('max_length')} characters",
        "greater_than_equal": f"is below {context.get('ge')}",
        "less_than_equal": f"is above {context.get('le')}",
        "value_error": str(context.get("error", "is not valid")),
    }.get(error.get("type", ""), "is not something the shared format can hold")
    place = ", ".join(where) or "The recipe"
    return f"{place[:1].upper()}{place[1:]} {message}."


def problems_of(exc: ValidationError) -> List[str]:
    return [_problem(error) for error in exc.errors()][:20]


def parse_document(data: Any) -> SharedRecipe:
    """``data`` (parsed JSON) as a :class:`SharedRecipe`, or ``InvalidSharedRecipe``."""
    if not isinstance(data, dict):
        raise InvalidSharedRecipe(["The file is not a recipe."])
    version = data.get("format_version")
    if type(version) is int and version > FORMAT_VERSION:
        raise InvalidSharedRecipe(
            ["This recipe is in a newer format than this version of HoppyBrew reads."]
        )
    try:
        return SharedRecipe.model_validate(data)
    except ValidationError as exc:
        raise InvalidSharedRecipe(problems_of(exc)) from exc


def as_document(recipe: SharedRecipe) -> Dict[str, Any]:
    """The document as plain JSON values, without the keys nobody filled in."""
    return recipe.model_dump(mode="json", exclude_none=True)


# --------------------------------------------------------------------------
# Document -> the recipe a copy creates
# --------------------------------------------------------------------------


def _days_text(days: float) -> str:
    return f"{days:g} day" if days == 1 else f"{days:g} days"


def carbonation_text(volumes: float) -> str:
    """How ``recipes.carbonation_used`` (free text) says a carbonation level."""
    return f"{volumes:g} volumes CO2"


def _fermentable_row(row: SharedFermentable) -> Dict[str, Any]:
    liquid = row.amount_l is not None
    return {
        "name": row.name,
        "type": row.type,
        "amount": row.amount_l if liquid else row.amount_kg,
        "amount_is_weight": False if liquid else None,
        "color": None if row.colour_ebc is None else ebc_to_srm(row.colour_ebc),
        "yield_": row.yield_percent,
        "potential": row.potential_sg,
        "origin": row.origin,
        "pasteurised": row.pasteurised,
        "has_preservatives": row.contains_preservatives,
        "not_fermentable": row.not_fermentable,
        "notes": row.notes,
    }


def _hop_row(row: SharedHop) -> Dict[str, Any]:
    return {
        "name": row.name,
        "amount": row.amount_g,
        "alpha": row.alpha_percent,
        "beta": row.beta_percent,
        "form": row.form,
        "origin": row.origin,
        "use": row.use,
        # A dry hop's ``time`` holds days here, as the recipe editor's box
        # says ("Time (days)"), and the text beside it says so.
        "time": row.days if row.days is not None else row.time_min,
        "display_time": _days_text(row.days) if row.days is not None else None,
        "notes": row.notes,
    }


def _misc_row(row: SharedMisc) -> Dict[str, Any]:
    if row.amount_g is not None:
        amount, by_weight, unit = row.amount_g, True, "g"
    elif row.amount_ml is not None:
        amount, by_weight, unit = row.amount_ml, False, "ml"
    else:
        amount, by_weight = row.amount_items, None
        unit = "item" if amount == 1 else "items"
    return {
        "name": row.name,
        "type": row.type,
        "use": row.use,
        "amount": amount,
        "amount_is_weight": by_weight,
        # Grams, millilitres or pieces: the page prints this text, as the
        # recipe editor writes it.
        "display_amount": f"{amount:g} {unit}",
        "time": row.time_min,
        "use_for": row.purpose,
        "notes": row.notes,
    }


def _yeast_row(row: SharedYeast) -> Dict[str, Any]:
    grams = row.amount_g is not None
    amount = row.amount_g if grams else row.amount_packages
    return {
        "name": row.name,
        "laboratory": row.laboratory,
        "product_id": row.product_id,
        "type": row.type,
        "form": row.form,
        "amount": amount,
        "amount_is_weight": None if amount is None else grams,
        "attenuation": row.attenuation_percent,
        "min_temperature": row.min_temperature_c,
        "max_temperature": row.max_temperature_c,
        "flocculation": row.flocculation,
        "add_to_secondary": row.add_to_secondary,
        "notes": row.notes,
    }


def recipe_from_document(
    document: SharedRecipe, *, name: Optional[str] = None, style_id: Optional[int] = None
) -> "schemas.RecipeBase":
    """The body ``recipe_service.create_recipe`` takes for a copy of ``document``.

    The mash, the water, the tags and the credit are not in it: ``recipes`` has
    no columns for them, and they travel in ``recipes.shared_source``.
    """
    stages = document.fermentation or SharedFermentation()
    primary, secondary, conditioning = stages.primary, stages.secondary, stages.conditioning
    targets = document.targets or SharedTargets()
    return schemas.RecipeBase(
        name=name or document.name,
        beverage_type=document.beverage_type,
        type=document.method,
        brewer=document.author,
        batch_size=document.batch_size_l,
        boil_size=document.boil_size_l,
        boil_time=document.boil_time_min,
        efficiency=document.efficiency_percent,
        notes=document.notes,
        og=targets.og,
        fg=targets.fg,
        primary_age=primary.days if primary else None,
        primary_temp=primary.temperature_c if primary else None,
        secondary_age=secondary.days if secondary else None,
        secondary_temp=secondary.temperature_c if secondary else None,
        age=conditioning.days if conditioning else None,
        age_temp=conditioning.temperature_c if conditioning else None,
        carbonation_used=(
            carbonation_text(document.carbonation.co2_volumes)
            if document.carbonation else None
        ),
        style_id=style_id,
        fermentables=[_fermentable_row(row) for row in document.fermentables],
        hops=[_hop_row(row) for row in document.hops],
        miscs=[_misc_row(row) for row in document.miscs],
        yeasts=[_yeast_row(row) for row in document.yeasts],
    )


#: One ingredient of the document -> the values of its recipe row, per kind.
#: For code that turns single rows around (``modules/ai_chat/proposals.py``).
INGREDIENT_ROWS = {
    "fermentables": (SharedFermentable, _fermentable_row),
    "hops": (SharedHop, _hop_row),
    "miscs": (SharedMisc, _misc_row),
    "yeasts": (SharedYeast, _yeast_row),
}


# --------------------------------------------------------------------------
# The figures
# --------------------------------------------------------------------------


def calculated_figures(document: SharedRecipe) -> Dict[str, Optional[float]]:
    """``calculated`` for ``document``: the app's estimates of a copy of it.

    Raises :class:`InvalidSharedRecipe` when the ingredients do not say enough
    for an OG and an FG.
    """
    # Imported here: recipe_service is the stateful side, and importing it at
    # the top would make this module a caller of the whole recipe service.
    from modules.recipe_service import calculate_recipe_metrics

    body = recipe_from_document(document)
    recipe = SimpleNamespace(
        **{field: getattr(body, field) for field in type(body).model_fields},
        equipment=None,
    )
    estimates = estimate_recipe(recipe)
    if estimates.og is None or estimates.fg is None or estimates.abv is None:
        raise InvalidSharedRecipe(
            ["The OG, FG and ABV cannot be worked out: check the amounts and the "
             "yield or the gravity of each fermentable."]
        )
    figures: Dict[str, Optional[float]] = {
        "og": round(estimates.og, 4),
        "fg": round(estimates.fg, 4),
        "abv_percent": round(estimates.abv, 2),
    }
    if document.beverage_type == "beer":
        recipe.est_og = estimates.og
        metrics = calculate_recipe_metrics(recipe, document.batch_size_l)
        if metrics.ibu is not None:
            figures["ibu"] = round(metrics.ibu, 1)
        if metrics.ebc is not None:
            figures["colour_ebc"] = round(metrics.ebc, 1)
    return figures


def recipe_preview(document: SharedRecipe) -> Dict[str, Any]:
    """``document`` as one of this app's recipes, not saved: what a copy will
    hold, with ``calculated`` as its estimates (the colour in SRM, as stored).

    The page of a shared recipe draws this with the recipe page's own cards,
    so there is one translation of the format and it is the copy's.
    """
    figures = document.calculated
    colour = figures.colour_ebc
    return {
        **recipe_from_document(document).model_dump(exclude_none=True),
        "est_og": figures.og,
        "est_fg": figures.fg,
        "est_abv": figures.abv_percent,
        "ibu": figures.ibu,
        "est_color": None if colour is None else ebc_to_srm(colour),
    }


def shown_gravities(document: SharedRecipe) -> Dict[str, float]:
    """The OG and FG a page shows: the author's target, else the estimate."""
    targets = document.targets or SharedTargets()
    return {
        "og": targets.og if targets.og is not None else document.calculated.og,
        "fg": targets.fg if targets.fg is not None else document.calculated.fg,
    }


# --------------------------------------------------------------------------
# One of this app's recipes -> a document
# --------------------------------------------------------------------------


def slugify(name: str) -> str:
    """``"Häxan's Pale Ale!"`` -> ``"haxan-s-pale-ale"``; ``"recipe"`` when empty."""
    import unicodedata

    text = re.sub("['\u2019]", "", name or "").replace("ß", "ss").replace("ø", "o").replace("Ø", "o")
    text = text.replace("æ", "ae").replace("Æ", "ae").replace("đ", "d").replace("ł", "l")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:SLUG_MAX].strip("-")
    if not slug:
        return "recipe"
    return slug if len(slug) >= SLUG_MIN else f"{slug}-recipe"


def _clean(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else ""
    return text or None


def _word(value: Any, allowed: tuple, aliases: Optional[dict] = None) -> Optional[str]:
    """``value`` as one of ``allowed``, whatever its case; an alias; or None."""
    text = (_clean(value) or "").casefold()
    for option in allowed:
        if option.casefold() == text:
            return option
    for start, option in (aliases or {}).items():
        if text.startswith(start):
            return option
    return None


def _amount(value: Any, digits: int = 3) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def _drop_empty(row: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in row.items() if value is not None}


def _fermentable_doc(row: Any, with_notes: bool) -> Dict[str, Any]:
    liquid = row.amount_is_weight is False
    return _drop_empty({
        "name": _clean(row.name),
        "type": _word(row.type, FERMENTABLE_TYPES) or ("Juice" if liquid else "Grain"),
        "amount_l" if liquid else "amount_kg": _amount(row.amount or 0, 4),
        "colour_ebc": None if row.color is None else _amount(srm_to_ebc(row.color), 1),
        "yield_percent": _amount(row.yield_, 2),
        "potential_sg": _amount(row.potential, 5),
        "origin": _clean(row.origin),
        "pasteurised": row.pasteurised,
        "contains_preservatives": row.has_preservatives,
        "not_fermentable": row.not_fermentable or None,
        "notes": _clean(row.notes) if with_notes else None,
    })


def _dry_hop_days(row: Any) -> Optional[float]:
    """A dry hop's contact time in days, from a column that means either unit.

    ``recipe_hops.time`` holds days for a dry hop entered here or imported
    from Brewfather, and minutes in BeerXML written by a program that follows
    the standard (3 days = 4320). A day or more in minutes is no plausible
    number of days for a dry hop, so 1440 and above is read as minutes.
    """
    if row.time is None:
        return None
    time = float(row.time)
    return round(time / 1440.0, 2) if time >= 1440 else time


def _hop_doc(row: Any, with_notes: bool) -> Dict[str, Any]:
    use = _word(row.use, HOP_USES, {
        "dry": "Dry Hop", "first": "First Wort", "fwh": "First Wort", "mash": "Mash",
        "aroma": "Whirlpool", "whirlpool": "Whirlpool", "hopstand": "Whirlpool",
        "hop stand": "Whirlpool", "flame": "Whirlpool", "boil": "Boil",
    }) or "Boil"
    dry = use == "Dry Hop"
    return _drop_empty({
        "name": _clean(row.name) or "Hop",
        "amount_g": _amount(row.amount or 0),
        "alpha_percent": _amount(row.alpha, 2),
        "beta_percent": _amount(row.beta, 2),
        "form": _word(row.form, HOP_FORMS, {"pellet": "Pellet", "cryo": "Cryo", "whole": "Leaf"}),
        "origin": _clean(row.origin),
        "use": use,
        "time_min": None if dry else _amount(row.time, 2),
        "days": _dry_hop_days(row) if dry else None,
        "notes": _clean(row.notes) if with_notes else None,
    })


def _misc_doc(row: Any, with_notes: bool) -> Dict[str, Any]:
    # The printed amount says the unit when the flag does not: an imported
    # row can hold 5 beside "5 g" with the flag never set.
    printed = str(row.display_amount or "").strip().lower()
    if row.amount_is_weight is True or re.fullmatch(r"[\d.,]+ ?g", printed):
        unit = "amount_g"
    elif row.amount_is_weight is False or re.fullmatch(r"[\d.,]+ ?ml", printed):
        unit = "amount_ml"
    else:
        unit = "amount_items"
    return _drop_empty({
        "name": _clean(row.name),
        "type": _word(row.type, MISC_TYPES, {
            "water": "Water Agent", "flavo": "Flavor", "stabili": "Stabiliser",
        }) or "Other",
        "use": _word(row.use, MISC_USES, {
            "sparge": "Mash", "flame": "Whirlpool", "ferment": "Primary",
            "condition": "Secondary", "kegging": "Bottling", "packag": "Bottling",
        }),
        unit: _amount(row.amount or 0),
        "time_min": _amount(row.time, 2),
        "purpose": _clean(row.use_for),
        "notes": _clean(row.notes) if with_notes else None,
    })


def _yeast_doc(row: Any, with_notes: bool) -> Dict[str, Any]:
    attenuation = row.attenuation
    if attenuation is not None and 0 < attenuation <= 1:
        attenuation *= 100  # a fraction, as ``recipe_estimates`` reads it
    return _drop_empty({
        "name": _clean(row.name),
        "laboratory": _clean(row.laboratory),
        "product_id": _clean(row.product_id),
        "type": _word(row.type, YEAST_TYPES) or ("Other" if _clean(row.type) else None),
        "form": _word(row.form, YEAST_FORMS),
        "amount_g" if row.amount_is_weight else "amount_packages": _amount(row.amount),
        "attenuation_percent": _amount(attenuation, 2),
        "min_temperature_c": _amount(row.min_temperature, 1),
        "max_temperature_c": _amount(row.max_temperature, 1),
        "flocculation": _clean(row.flocculation),
        "add_to_secondary": row.add_to_secondary or None,
        "notes": _clean(row.notes) if with_notes else None,
    })


#: A recipe row -> the document's keys for it, per kind.
INGREDIENT_DOCS = {
    "fermentables": _fermentable_doc,
    "hops": _hop_doc,
    "miscs": _misc_doc,
    "yeasts": _yeast_doc,
}


def _stage_doc(days: Any, temperature: Any) -> Optional[Dict[str, Any]]:
    if days is None:
        return None
    return _drop_empty({"days": int(days), "temperature_c": _amount(temperature, 1)})


_VOLUMES = re.compile(r"(\d+(?:[.,]\d+)?)\s*vol", re.IGNORECASE)


def _carbonation_doc(text: Any) -> Optional[Dict[str, Any]]:
    """``{"co2_volumes": 2.4}`` when the free text says volumes, else None."""
    match = _VOLUMES.search(str(text or ""))
    if not match:
        return None
    volumes = float(match.group(1).replace(",", "."))
    return {"co2_volumes": volumes} if 0 <= volumes <= 6 else None


def _style_doc(recipe: Any, source: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    style = getattr(recipe, "style", None)
    if style is None or not _clean(style.name):
        # The style the recipe was published with, when it is not installed.
        return source.get("style")
    guide = getattr(style, "guideline_source", None)
    return _drop_empty({
        "name": _clean(style.name),
        "code": _clean(getattr(style, "style_code", None)),
        "guide": _clean(getattr(guide, "name", None)),
    })


def document_from_recipe(
    recipe: Any,
    *,
    author: str,
    description: str,
    brewed: bool,
    today: date,
    include_notes: bool = False,
    based_on: Optional[Dict[str, Any]] = None,
) -> SharedRecipe:
    """One of this app's recipes as a document, or :class:`InvalidSharedRecipe`.

    ``recipe`` is a ``Recipes`` row. Only the columns read here can be
    published. ``include_notes`` covers the recipe's notes and those of its
    ingredients; ``taste_notes`` are never included. A column that says
    something the format has no word for (an unknown misc type) becomes the
    nearest one it has.
    """
    source = recipe.shared_source or {}
    beer = (recipe.beverage_type or "beer") == "beer"
    document: Dict[str, Any] = _drop_empty({
        "format_version": FORMAT_VERSION,
        "slug": slugify(recipe.name),
        "name": _clean(recipe.name),
        "beverage_type": recipe.beverage_type or "beer",
        "method": _word(recipe.type, METHODS, {"brew in": "All Grain", "biab": "All Grain"})
        if beer else None,
        "style": _style_doc(recipe, source),
        "author": _clean(author),
        "licence": LICENCE,
        "based_on": based_on,
        "description": _clean(description),
        "notes": _clean((recipe.notes or "").replace("\r\n", "\n")) if include_notes else None,
        "brewed": "yes" if brewed else "not yet",
        "date_added": today.isoformat(),
        "batch_size_l": _amount(recipe.batch_size, 2),
        "boil_size_l": _amount(recipe.boil_size, 2) if beer and recipe.boil_size else None,
        "boil_time_min": recipe.boil_time if beer else None,
        # With the gear's efficiency when the recipe has none of its own: the
        # gear itself is not published, and the OG depends on it.
        "efficiency_percent": _amount(recipe_efficiency(recipe), 1) if beer else None,
        "targets": _drop_empty({
            "og": _amount(recipe.og, 4), "fg": _amount(recipe.fg, 4),
        }) or None,
        "mash": source.get("mash") if beer else None,
        "water": source.get("water") if beer else None,
        "fermentation": _drop_empty({
            "primary": _stage_doc(recipe.primary_age, recipe.primary_temp),
            "secondary": _stage_doc(recipe.secondary_age, recipe.secondary_temp),
            "conditioning": _stage_doc(recipe.age, recipe.age_temp),
        }) or None,
        "carbonation": _carbonation_doc(recipe.carbonation_used),
        # Filled in below, once the rest of the document is known to be sound.
        "calculated": {"og": 1.0, "fg": 1.0, "abv_percent": 0.0},
    })
    document["tags"] = list(source.get("tags") or [])
    document["fermentables"] = [_fermentable_doc(r, include_notes) for r in recipe.fermentables]
    document["hops"] = [_hop_doc(r, include_notes) for r in recipe.hops] if beer else []
    document["miscs"] = [_misc_doc(r, include_notes) for r in recipe.miscs]
    document["yeasts"] = [_yeast_doc(r, include_notes) for r in recipe.yeasts]
    parsed = parse_document(document)
    parsed.calculated = SharedFigures(**calculated_figures(parsed))
    return parsed


#: An address in a text. The collection takes plain text without links.
_LINK = re.compile(
    r"://|\bwww\.|\b(?:javascript|vbscript)\s*:|\bdata\s*:\s*[a-z]+/", re.IGNORECASE
)


def has_link(document: SharedRecipe) -> bool:
    """Whether any text of ``document`` holds a link, which its checks refuse."""

    def texts(value: Any):
        if isinstance(value, dict):
            for key, item in value.items():
                if key != "based_on":
                    yield from texts(item)
        elif isinstance(value, list):
            for item in value:
                yield from texts(item)
        elif isinstance(value, str):
            yield value

    return any(_LINK.search(text) for text in texts(as_document(document)))


# --------------------------------------------------------------------------
# Has a copy been changed?
# --------------------------------------------------------------------------

#: What makes a recipe the recipe it is. Its name, its texts, its tags and its
#: credit are not in here: renaming a copy does not make it another recipe.
_BREWING_KEYS = (
    "beverage_type", "batch_size_l", "boil_time_min", "efficiency_percent", "targets",
    "fermentables", "hops", "miscs", "yeasts", "mash", "water", "fermentation",
)


def fingerprint(document: SharedRecipe) -> str:
    """A short hash of what is brewed, for "is this copy still the original?"."""
    data = as_document(document)
    brewing = {key: data.get(key) for key in _BREWING_KEYS}
    for kind in ("fermentables", "hops", "miscs", "yeasts"):
        brewing[kind] = [
            {key: value for key, value in row.items() if key != "notes"}
            for row in brewing[kind] or []
        ]
    text = json.dumps(brewing, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()[:32]
