"""What the AI chat may look up, and the two things it may suggest.

Beside the endpoints and not in ``modules/ai_chat``, because these are the same
reads the pages make: they call the endpoint handlers and the services with a
session, as the asking user, and turn the answer into a small JSON text.

What is never in a result: names of people (owner, brewer, assistant) and
e-mail addresses, prices, costs, suppliers and orders, devices and their
tokens, settings and keys. Every result is built key by key from the fields
named here, so a column added later is not sent by default.

A tool reads. The exceptions are ``propose_recipe`` and
``propose_batch_profiles``, which store a proposal for the user to accept or
dismiss and change no recipe or batch; no tool can accept one.
Results hold text that people wrote (notes, shared recipes, names). The model
is told to treat it as data; that it can do no harm if it does not is because
of what the tools cannot do, not because of the telling.
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

import Database.Models as models
from api.endpoints import calculators as calc
from api.endpoints import carbonation_estimate, fermentation_plan, fermentation_readings
from Database.flavours import STRENGTHS, readable_tasted_flavours
from Database.Models.fermentation_readings import utcnow
from modules import (
    batch_service,
    batch_steps,
    beer_style_service,
    ingredient_library_service as library,
    journal_service,
    recipe_service,
    shared_recipes,
    stock_ledger_service,
    tasting_service,
)
from modules import shared_recipe_format as fmt
from modules.make_it_mine import service as make_it_mine
from modules.ai_chat import batch_profiles, proposals
from modules.ai_chat.providers import ToolSpec

logger = logging.getLogger(__name__)

MAX_RESULT_CHARS = 12_000
MAX_NOTE_CHARS = 3_000


class ToolRefused(Exception):
    """The tool cannot do this; the text tells the model why."""


@dataclass
class Context:
    """Who is asking and in which chat. Set by the server, never by the model."""

    user_id: Optional[int]
    chat_id: int
    #: Ids of the proposals made in this answer, in order.
    proposals: List[int] = field(default_factory=list)


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat(timespec="minutes") if isinstance(value, datetime) else value.isoformat()
    return str(value)


def _some(values: Dict[str, Any]) -> Dict[str, Any]:
    """``values`` without the ones that say nothing."""
    return {k: v for k, v in values.items() if v is not None and v != "" and v != [] and v != {}}


def _cut(text: Optional[str], limit: int = MAX_NOTE_CHARS) -> Optional[str]:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " [cut]"


def _page(rows: List[Any], limit: int) -> Dict[str, Any]:
    more = len(rows) - limit
    return {"rows": rows[:limit], **({"not_shown": more} if more > 0 else {})}


def _round(value: Any, digits: int) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def as_text(result: Any) -> str:
    text = json.dumps(result, ensure_ascii=False, default=_plain, separators=(",", ":"))
    if len(text) <= MAX_RESULT_CHARS:
        return text
    return text[:MAX_RESULT_CHARS] + '" [cut: ask for less at a time]'


# --------------------------------------------------------------------------
# Recipes
# --------------------------------------------------------------------------


def recipe_brief(recipe: Any, user_id: Optional[int]) -> Dict[str, Any]:
    figures = proposals.figures(recipe)
    return _some({
        "recipe_id": recipe.id,
        "name": recipe.name,
        "beverage_type": recipe.beverage_type,
        "style": recipe.style.name if recipe.style else None,
        "batch_size_l": recipe.batch_size,
        **{k: _round(v, 3 if k in ("og", "fg") else 1) for k, v in figures.items()},
        # Several people may share an install; a recipe says only whether it
        # is the asking user's, never whose it is.
        "yours": user_id is None or recipe.owner_id == user_id,
    })


def recipe_detail(recipe: Any, user_id: Optional[int]) -> Dict[str, Any]:
    source = recipe.shared_source or {}
    equipment = recipe.equipment
    rows = {
        kind: [
            {k: (_cut(v, 300) if k == "notes" else v) for k, v in fmt.INGREDIENT_DOCS[kind](r, True).items()}
            for r in getattr(recipe, kind)
        ]
        for kind in proposals.KINDS
    }
    return _some({
        **recipe_brief(recipe, user_id),
        "og_fg_abv_typed_by_the_brewer": [k for k in ("og", "fg", "abv") if getattr(recipe, k)],
        "method": recipe.type if recipe.beverage_type == "beer" else None,
        "boil_size_l": recipe.boil_size,
        "boil_time_min": recipe.boil_time,
        "efficiency_percent": recipe.efficiency,
        "equipment_efficiency_percent": getattr(equipment, "brewhouse_efficiency", None),
        **rows,
        "fermentation": _some({
            "primary": proposals._stage_text(recipe.primary_age, recipe.primary_temp),
            "secondary": proposals._stage_text(recipe.secondary_age, recipe.secondary_temp),
            "conditioning": proposals._stage_text(recipe.age, recipe.age_temp),
        }),
        "carbonation": recipe.carbonation_used,
        "notes": _cut(recipe.notes),
        "taste_notes": _cut(recipe.taste_notes, 1000),
        "copied_from_shared_recipe": _some({
            "name": source.get("name"), "author": source.get("author"),
            "licence": source.get("licence"), "mash": source.get("mash"), "water": source.get("water"),
        }),
        "brewed_copy_of_recipe_id": recipe.origin_recipe_id if recipe.is_batch else None,
    })


class GetRecipe(_Input):
    recipe_id: int


def get_recipe(db: Session, context: Context, data: GetRecipe) -> Any:
    recipe = recipe_service.fetch_recipe(db, data.recipe_id)
    if recipe is None:
        raise ToolRefused("There is no recipe with that id.")
    return recipe_detail(recipe, context.user_id)


class ListRecipes(_Input):
    search: Optional[str] = Field(None, max_length=100, description="Part of the name")
    beverage_type: Optional[Literal["beer", "cider"]] = None


def list_recipes(db: Session, context: Context, data: ListRecipes) -> Any:
    query = recipe_service.user_recipe_query(db, data.beverage_type)
    if data.search:
        query = query.filter(models.Recipes.name.icontains(data.search.strip(), autoescape=True))
    rows = query.limit(200).all()
    return _page([recipe_brief(row, context.user_id) for row in rows], 40)


# --------------------------------------------------------------------------
# Batches
# --------------------------------------------------------------------------


def batch_brief(batch: Any, user_id: Optional[int]) -> Dict[str, Any]:
    return _some({
        "batch_id": batch.id,
        "name": batch.batch_name,
        "number": batch.batch_number,
        "beverage_type": batch.beverage_type,
        "status": batch.status,
        "brew_date": batch.brew_date.date() if batch.brew_date else None,
        "batch_size_l": batch.batch_size,
        "recipe": batch.recipe.name if batch.recipe else None,
        "yours": user_id is None or batch.owner_id == user_id,
    })


def readings_summary(db: Session, batch_id: int) -> Optional[Dict[str, Any]]:
    """The fermentation readings, one line a day: what the chart draws, small."""
    chart = fermentation_readings.get_fermentation_chart_data(batch_id, db)
    if not chart.timestamps:
        return None
    days: Dict[str, Dict[str, Any]] = {}
    for index, stamp in enumerate(chart.timestamps):
        day = days.setdefault(str(stamp)[:10], {"temperatures": []})
        for key, values in (
            ("sg", chart.gravity), ("ph", chart.ph), ("pressure_bar", chart.pressure_bar),
            ("abv", chart.abv), ("attenuation_percent", chart.attenuation),
        ):
            if values[index] is not None:
                day[key] = _round(values[index], 4 if key == "sg" else 2)
        if chart.temperature[index] is not None:
            day["temperatures"].append(chart.temperature[index])
    rows = []
    for day, values in sorted(days.items()):
        temperatures = values.pop("temperatures")
        low_high = (
            {"temperature_c": [_round(min(temperatures), 1), _round(max(temperatures), 1)]}
            if temperatures else {}
        )
        rows.append({"day": day, **values, **low_high})
    return _some({
        "readings": len(chart.timestamps),
        "last_reading_at": str(chart.timestamps[-1])[:16],
        "note": "Last value of each day; temperature_c is [lowest, highest].",
        "days": rows[-45:],
        "earlier_days_not_shown": max(0, len(rows) - 45) or None,
    })


def _notes_of(db: Session, batch_id: int) -> List[Dict[str, Any]]:
    from modules import batch_annotations

    rows = (
        db.query(models.BatchAnnotation)
        .filter(
            models.BatchAnnotation.batch_id == batch_id,
            models.BatchAnnotation.dismissed.is_(False),
            batch_annotations.visible(utcnow()),
        )
        .order_by(models.BatchAnnotation.starts_at.desc())
        .limit(20)
        .all()
    )
    return [
        _some({"at": row.starts_at, "title": row.title, "text": _cut(row.body, 400)})
        for row in reversed(rows)
    ]


#: Tastings of one batch that are sent, the latest ones.
_TASTINGS = 8


def _tasting(row: Any, note_limit: int) -> Dict[str, Any]:
    """What was tasted and when, of a batch or of a drink in the journal."""
    when = row.tasted_at
    # Midnight UTC is a day without a time (``Database/Models/tastings.py``).
    if when is not None and when.time() == time.min:
        when = when.date()
    return _some({
        "at": when or "date unknown",
        "rating_out_of_100": row.rating,
        "flavours": [
            f["key"] + (f" ({STRENGTHS[f['strength']]})" if f["strength"] else "")
            for f in readable_tasted_flavours(row.flavours)
        ],
        "notes": _cut(row.notes, note_limit),
    })


def _tastings_of(db: Session, batch_id: int) -> Dict[str, Any]:
    rows = tasting_service.list_for_batch(db, batch_id)
    return {
        "tastings_latest_first": [
            _tasting(row, 300 if index else 1000) for index, row in enumerate(rows[:_TASTINGS])
        ],
        "earlier_tastings_not_shown": max(0, len(rows) - _TASTINGS) or None,
    }


#: Columns of a batch that are sent as they are.
_BATCH_FIELDS = (
    "measured_og", "measured_fg", "measured_abv", "pre_boil_gravity", "water_in_volume_l",
    "pre_boil_volume_l", "post_boil_volume_l", "fermenter_volume_l", "fermentation_started_at",
    "conditioning_start_date", "conditioning_temp_c", "planned_packaging_date", "packaging_date",
    "package_type", "packaged_volume_l", "carbonation_method", "target_co2_volumes",
    "priming_sugar_type", "priming_sugar_g", "priming_temp_c", "carb_pressure_psi", "carb_temp_c",
    "ready_to_drink_date", "co2_volumes",
)


def batch_detail(db: Session, batch: Any, user_id: Optional[int]) -> Dict[str, Any]:
    plan = fermentation_plan.get_fermentation_plan(batch.id, db)
    estimate = carbonation_estimate.build_estimate(db, batch, utcnow())
    beer = batch.beverage_type == "beer"
    figures = proposals.figures(batch.recipe) if batch.recipe else {}
    return _some({
        **batch_brief(batch, user_id),
        "recipe_id_of_brewed_copy": batch.recipe_id,
        "recipe_id": batch.recipe.origin_recipe_id if batch.recipe else None,
        "planned_figures": _some({k: _round(v, 4) for k, v in figures.items()}),
        "profiles": batch_profiles.current(db, batch),
        **{key: getattr(batch, key) for key in _BATCH_FIELDS},
        "as_brewed": [
            _some({"what": f["label"], "value": f["value"], "planned": f["planned"], "unit": f["unit"]})
            for f in ((batch.as_brewed or {}).get("figures") or []) if f.get("value") is not None
        ] if beer else None,
        "after_fermentation": _some({
            k: v for k, v in (batch.finishing or {}).items() if k != "sweeteners"
        }) if not beer else None,
        "ingredients": {
            kind: [
                _some({"name": r.name, "amount": r.amount, "use": getattr(r, "use", None),
                       "time": getattr(r, "time", None)})
                for r in getattr(batch, f"inventory_{kind}")
            ]
            for kind in proposals.KINDS
        },
        "steps_done": [
            _some({"step": s.step_key, "at": s.done_at, "wait_until": batch_steps.wait_until(s),
                   "gravity_before": s.gravity_before, "gravity_after": s.gravity_after,
                   "notes": _cut(s.notes, 300)})
            for s in batch_steps.list_steps(db, batch.id)
        ],
        "fermentation_plan": _some({
            "status": plan.status,
            "steps": [
                _some({"name": s.name, "days": s.total_days, "temperature_c": s.temperature_c,
                       "pressure_bar": s.pressure_bar, "starts": s.start})
                for s in plan.steps
            ],
        }) if plan.steps else None,
        "carbonation_estimate": _some({
            key: estimate.get(key)
            for key in ("current_volumes", "ready_at", "settles_at_volumes", "outcome", "conditions")
        }) if estimate.get("available") else None,
        "kegs": [_some({"size_l": k.size_l, "volume_l": k.volume_l}) for k in batch.kegs],
        # Before the readings: a long result is cut at its end.
        **_tastings_of(db, batch.id),
        "fermentation_readings": readings_summary(db, batch.id),
        "timeline_notes": _notes_of(db, batch.id),
        "notes": _cut(batch.notes),
        "conditioning_notes": _cut(batch.conditioning_notes, 1000),
    })


class GetBatch(_Input):
    batch_id: int


def get_batch(db: Session, context: Context, data: GetBatch) -> Any:
    try:
        batch = batch_service.get_batch_detail(db, data.batch_id)
    except batch_service.BatchNotFound:
        raise ToolRefused("There is no batch with that id.") from None
    return batch_detail(db, batch, context.user_id)


class ListBatches(_Input):
    search: Optional[str] = Field(None, max_length=100, description="Part of the name")
    status: Optional[Literal[
        "planning", "brewing", "fermenting", "conditioning", "complete", "archived"
    ]] = None


def list_batches(db: Session, context: Context, data: ListBatches) -> Any:
    query = db.query(models.Batches)
    if data.search:
        query = query.filter(models.Batches.batch_name.icontains(data.search.strip(), autoescape=True))
    if data.status:
        query = query.filter(models.Batches.status == data.status)
    rows = query.order_by(models.Batches.brew_date.desc(), models.Batches.id.desc()).limit(200).all()
    return _page([batch_brief(row, context.user_id) for row in rows], 30)


# --------------------------------------------------------------------------
# The asking user's own Tasting Journal
# --------------------------------------------------------------------------

#: Drinks in one answer. The counts are of all that were found.
_DRINKS = 25


class LookInJournal(_Input):
    trip: Optional[str] = Field(None, max_length=120, description="The name of a trip")
    search: Optional[str] = Field(
        None, max_length=100, description="Words in the name, brewery, style, hops, flavours, place or notes"
    )
    opinion: Optional[Literal["liked", "not_liked"]] = None
    skip: int = Field(0, ge=0, le=journal_service.MAX_ENTRIES, description="Drinks already seen")


def _drink(row: Any) -> Dict[str, Any]:
    return _some({
        "name": row.drink_name, "brewery": row.brewery, "beverage_type": row.beverage_type,
        "style": row.style, "abv": row.abv, "ibu": row.ibu, "hops": row.hops,
        "place": row.place, "trip": row.trip, "drink_again": row.drink_again,
        **_tasting(row, 300),
    })


def look_in_journal(db: Session, context: Context, data: LookInJournal) -> Any:
    """Text only, and only through the journal's own query by user."""
    everything = journal_service.entries_query(db, context.user_id).all()
    trips = Counter(row.trip for row in everything if row.trip)
    rows = everything
    if data.trip:
        wanted = " ".join(data.trip.split()).casefold()
        rows = [row for row in rows if (row.trip or "").casefold() == wanted]
    if data.search:
        words = data.search.casefold().split()
        rows = [row for row in rows if all(word in journal_service.words_of(row) for word in words)]
    opinions = {row.id: journal_service.opinion(row) for row in rows}
    if data.opinion:
        rows = [row for row in rows if opinions[row.id] == data.opinion]

    def flavours(opinion: str) -> Dict[str, int]:
        return dict(Counter(
            flavour["key"] for row in rows if opinions[row.id] == opinion
            for flavour in readable_tasted_flavours(row.flavours)
        ).most_common(20))

    return _some({
        "drinks_found": len(rows),
        "liked": sum(opinions[row.id] == "liked" for row in rows),
        "not_liked": sum(opinions[row.id] == "not_liked" for row in rows),
        "flavours_in_liked": flavours("liked"),
        "flavours_in_not_liked": flavours("not_liked"),
        # So that a trip that was spelled differently can be found.
        "trips": None if data.trip and rows else dict(trips.most_common(30)),
        "drinks_latest_first": [_drink(row) for row in rows[data.skip:data.skip + _DRINKS]],
        "more_after_these": max(0, len(rows) - data.skip - _DRINKS) or None,
    })


# --------------------------------------------------------------------------
# Stock, ingredients, styles, shared recipes
# --------------------------------------------------------------------------


class ListStock(_Input):
    search: Optional[str] = Field(None, max_length=100, description="Part of the name")
    category: Optional[str] = Field(
        None, max_length=50, description="For example fermentable, hop, yeast, misc"
    )


def list_stock(db: Session, context: Context, data: ListStock) -> Any:
    items = stock_ledger_service.list_stock_items(db, search=data.search, limit=1000)
    wanted = (data.category or "").strip().casefold().rstrip("s")
    rows = [
        _some({
            "name": item["name"], "category": item["category"],
            "kind": item.get("subcategory"),
            "in_stock": _round(item["current_stock"], 3), "unit": item["current_stock_unit"],
            "best_before": item["nearest_expiry"],
        })
        for item in items
        if item["current_stock"] > 0
        and (not wanted or (item["category"] or "").casefold().startswith(wanted))
    ]
    return _page(rows, 120)


class SearchIngredients(_Input):
    query: str = Field(min_length=2, max_length=100)
    kind: Literal["fermentable", "hop", "yeast", "misc"]


def _between(low: Any, high: Any) -> Optional[float]:
    values = [float(v) for v in (low, high) if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def _library_row(kind: str, row: Any) -> Dict[str, Any]:
    if kind == "fermentable":
        return _some({
            "name": row.name, "maker": row.manufacturer, "type": row.type,
            "colour_ebc": _between(row.color_ebc_min, row.color_ebc_max),
            "yield_percent": row.yield_percent, "potential_sg": row.potential,
            "max_in_batch_percent": row.max_in_batch_percent, "text": _cut(row.description, 200),
        })
    if kind == "hop":
        return _some({
            "name": row.name, "type": row.type, "form": row.form, "origin": row.origin,
            "alpha_percent": row.alpha_acid_typical or _between(row.alpha_acid_min, row.alpha_acid_max),
            "beta_percent": _between(row.beta_acid_min, row.beta_acid_max),
            "flavours": row.flavor_profile, "text": _cut(row.description, 200),
        })
    if kind == "yeast":
        return _some({
            "name": row.name, "laboratory": row.laboratory, "product_id": row.product_id,
            "type": row.type, "form": row.form,
            "attenuation_percent": row.attenuation_typical
            or _between(row.attenuation_min, row.attenuation_max),
            "min_temperature_c": row.temp_min, "max_temperature_c": row.temp_max,
            "alcohol_tolerance_percent": row.alcohol_tolerance, "flocculation": row.flocculation,
            "text": _cut(row.description, 200),
        })
    return _some({
        "name": row.name, "type": row.type, "use": row.use, "use_for": _cut(row.use_for, 200),
        "typical_amount": row.amount_typical, "typical_amount_unit": row.amount_unit,
        "amount_per_litre": row.amount_per_liter, "text": _cut(row.description, 200),
    })


_LIBRARY: Dict[str, Callable] = {
    "fermentable": library.list_fermentables,
    "hop": library.list_hops,
    "yeast": library.list_yeasts,
    "misc": library.list_miscs,
}


def search_ingredients(db: Session, context: Context, data: SearchIngredients) -> Any:
    rows = _LIBRARY[data.kind](db, search=data.query.strip(), limit=13)
    return _page([_library_row(data.kind, row) for row in rows], 12)


class WhatCanBeBought(_Input):
    recipe_id: int


def what_can_be_bought(db: Session, context: Context, data: WhatCanBeBought) -> Any:
    """Which ingredients are for sale here, and what can stand in for the rest.

    Whether some shop has it, never which shop or at what price.
    """
    try:
        plan = make_it_mine.plan_for(db, data.recipe_id)
    except recipe_service.RecipeError as exc:
        raise ToolRefused(str(exc)) from None

    def entry(option: Any) -> Dict[str, Any]:
        groups = [plan.groups[part.group] for part in option.parts]
        return {
            "for_sale": all(
                group.grocery or any(offer.in_stock for offer in group.offers) for group in groups
            ),
            **_some({"in_stock": [
                _some({"name": item.name, "amount": _round(item.amount, 3), "unit": item.unit})
                for group in groups for item in group.stock
            ]}),
        }

    return {"ingredients": [
        _some({
            "name": need.name, "kind": need.kind,
            "known_to_the_app": plan.groups[need.options[0].parts[0].group].known,
            **entry(need.options[0]),
            "replacements": [
                _some({
                    "use": [
                        _some({"name": plan.groups[part.group].name,
                               "times_the_amount": part.factor if part.factor != 1 else None})
                        for part in option.parts
                    ],
                    "how_near": option.fit, "note": option.note, **entry(option),
                })
                for option in need.options[1:]
            ],
        })
        for need in plan.needs
    ]}


class SearchStyles(_Input):
    query: str = Field(min_length=2, max_length=100, description="Words of the name, or a code")
    beverage_type: Literal["beer", "cider"] = "beer"


def search_styles(db: Session, context: Context, data: SearchStyles) -> Any:
    words = data.query.casefold().split()
    rows = [
        row for row in beer_style_service.list_beer_styles(
            db, beverage_type=data.beverage_type, limit=2000
        )
        if all(word in f"{row.name} {row.style_code or ''}".casefold() for word in words)
    ]
    detailed = len(rows) <= 3

    def entry(row: Any) -> Dict[str, Any]:
        def span(low: Any, high: Any) -> Optional[List[Any]]:
            return None if low is None and high is None else [low, high]

        return _some({
            "name": row.name, "code": row.style_code,
            "guide": row.guideline_source.name if row.guideline_source else None,
            "og": span(row.og_min, row.og_max), "fg": span(row.fg_min, row.fg_max),
            "abv": span(row.abv_min, row.abv_max), "ibu": span(row.ibu_min, row.ibu_max),
            "colour_ebc": span(row.color_min_ebc, row.color_max_ebc),
            "impression": _cut(row.overall_impression or row.description, 600) if detailed else None,
            "ingredients": _cut(row.ingredients, 400) if detailed else None,
        })

    return _page([entry(row) for row in rows], 15)


class SearchSharedRecipes(_Input):
    query: Optional[str] = Field(None, max_length=100, description="Words of the name, style or ingredients")
    beverage_type: Optional[Literal["beer", "cider"]] = None


def search_shared_recipes(db: Session, context: Context, data: SearchSharedRecipes) -> Any:
    db.close()  # the collection may be fetched from the internet
    found = shared_recipes.list_recipes(search=data.query, beverage_type=data.beverage_type)
    if found["status"] in ("off", "unavailable"):
        raise ToolRefused(found["message"] or "The shared recipes cannot be read right now.")
    return _page([
        _some({
            "slug": e.slug, "name": e.name, "beverage_type": e.beverage_type,
            "style": e.style.name if e.style else None, "author": e.author,
            "summary": _cut(e.summary, 200), "og": e.og, "abv": e.abv_percent, "ibu": e.ibu,
            "rating_of_5": e.rating.average if e.rating else None,
            "rated_by": e.rating.count if e.rating else None,
        })
        for e in found["items"]
    ], 20)


class GetSharedRecipe(_Input):
    slug: str = Field(max_length=60)


def get_shared_recipe(db: Session, context: Context, data: GetSharedRecipe) -> Any:
    db.close()
    try:
        return fmt.as_document(shared_recipes.get_recipe(data.slug).recipe)
    except shared_recipes.SharedRecipesError as exc:
        raise ToolRefused(exc.detail) from None


# --------------------------------------------------------------------------
# The calculators
# --------------------------------------------------------------------------

#: Name -> (the endpoint's request model, the endpoint). The same formulas and
#: the same limits as the Tools page.
CALCULATORS: Dict[str, Tuple[type, Callable]] = {
    "abv": (calc.ABVRequest, calc.calc_abv),
    "ibu": (calc.HopScheduleRequest, calc.calculate_hop_schedule),
    "colour": (calc.SRMRequest, calc.calc_srm),
    "strike_water": (calc.StrikeWaterRequest, calc.calc_strike_water),
    "priming_sugar": (calc.PrimingSugarRequest, calc.calc_priming_sugar),
    "yeast_starter": (calc.YeastStarterRequest, calc.calc_yeast_starter),
    "dilution": (calc.DilutionRequest, calc.calc_dilution),
    "keg_pressure": (calc.CarbonationRequest, calc.calc_carbonation),
    "co2_from_priming": (calc.CO2VolumesFromPrimingRequest, calc.calc_co2_volumes_from_priming),
    "co2_from_pressure": (calc.CO2VolumesFromPressureRequest, calc.calc_co2_volumes_from_pressure),
    "back_sweeten": (calc.BackSweetenRequest, calc.calc_back_sweeten),
    "mash_ph": (calc.WaterChemistryRequest, calc.calc_water_chemistry),
    "hop_age": (calc.HopDecayRequest, calc.calc_hop_decay),
}


def _fields_of(model: type) -> str:
    """``temp_c, co2_volumes, sugar_type?``; ``?`` marks what may be left out."""
    words = []
    for name, info in model.model_fields.items():
        inner = next(
            (a for a in getattr(info.annotation, "__args__", ()) if isinstance(a, type) and issubclass(a, BaseModel)),
            None,
        ) or (info.annotation if isinstance(info.annotation, type) and issubclass(info.annotation, BaseModel) else None)
        text = f"{name}[{_fields_of(inner)}]" if inner else name
        words.append(text if info.is_required() else text + "?")
    return ", ".join(words)


class Calculate(_Input):
    calculator: Literal[tuple(CALCULATORS)]
    inputs: Dict[str, Any] = Field(description="The calculator's fields")


def calculate(db: Session, context: Context, data: Calculate) -> Any:
    model, run = CALCULATORS[data.calculator]
    try:
        return run(model(**data.inputs)).model_dump(exclude_none=True)
    except HTTPException as exc:
        raise ToolRefused(str(exc.detail)) from None


# --------------------------------------------------------------------------
# The proposal
# --------------------------------------------------------------------------


def _store(db: Session, context: Context, row: "models.AIProposal") -> "models.AIProposal":
    # Within one answer a new proposal for the same thing is a correction.
    for made_id in context.proposals:
        earlier = db.get(models.AIProposal, made_id)
        if earlier and earlier.status == "open" and (
            (earlier.recipe_id, earlier.batch_id) == (row.recipe_id, row.batch_id)
        ):
            earlier.status = "replaced"
    db.add(row)
    db.commit()
    context.proposals.append(row.id)
    return row


class ListProfiles(_Input):
    kind: Literal["mash", "target_water", "fermentation"]
    search: Optional[str] = Field(None, max_length=100, description="Words in the name or the content")


def list_profiles(db: Session, context: Context, data: ListProfiles) -> Any:
    rows = batch_profiles.offered(db, data.kind, data.search)
    if rows:
        return _page(rows, 60)
    if data.search:
        return {"rows": [], "note": "Nothing matches these words. Look without search."}
    return {"rows": [], "note": "There are none in the app yet. The user can make one under Profiles; "
                                "describe a suitable one in words."}


def propose_batch_profiles(
    db: Session, context: Context, data: batch_profiles.ProfilesInput
) -> Any:
    """Store checked profiles for the user to look at. Changes no batch."""
    try:
        built = batch_profiles.build(db, data)
    except batch_profiles.Refused as exc:
        raise ToolRefused(str(exc)) from None
    row = _store(db, context, models.AIProposal(
        chat_id=context.chat_id, kind="batch", batch_id=built.batch_id,
        body=built.body, summary=built.summary,
    ))
    return {
        "proposal_id": row.id,
        "status": "shown to the user, not applied",
        "changes": built.summary["changes"],
        "next": "The user sees a card with these profiles and decides there.",
    }


def propose_recipe(db: Session, context: Context, raw: Dict[str, Any]) -> Any:
    """Store a checked proposal for the user to look at. Saves no recipe."""
    try:
        built = proposals.build(db, proposals.parse_input(raw))
    except proposals.ProposalRefused as exc:
        raise ToolRefused(str(exc)) from None
    row = _store(db, context, models.AIProposal(
        chat_id=context.chat_id, kind=built.kind, recipe_id=built.recipe_id,
        recipe_fingerprint=built.fingerprint, body=built.body, summary=built.summary,
    ))
    summary = built.summary
    return {
        "proposal_id": row.id,
        "status": "shown to the user, not saved",
        "figures_worked_out_by_the_app": summary["figures"],
        **({"changes": summary["changes"]} if summary["changes"] else {}),
        **({"warnings": summary["warnings"]} if summary["warnings"] else {}),
        "next": "The user sees a card with these figures and the changes, and decides there. "
                "If the figures are not what was asked for, propose again: it replaces this one.",
    }


# --------------------------------------------------------------------------
# The list
# --------------------------------------------------------------------------


def compact_schema(model: type) -> Dict[str, Any]:
    """A JSON schema a small model can follow: no ``$ref``, titles or nulls."""
    full = model.model_json_schema()
    definitions = full.pop("$defs", {})

    def tidy(node: Any) -> Any:
        if isinstance(node, list):
            return [tidy(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = definitions[node["$ref"].rsplit("/", 1)[-1]]
            return tidy({**target, **{k: v for k, v in node.items() if k != "$ref"}})
        options = [o for o in node.get("anyOf", ()) if o != {"type": "null"}]
        if len(options) == 1:
            rest = {k: v for k, v in node.items() if k not in ("anyOf", "default")}
            return tidy({**options[0], **rest})
        result = {}
        for key, value in node.items():
            if key == "properties":
                result[key] = {name: tidy(child) for name, child in value.items()}
            elif key not in ("title", "additionalProperties", "minLength", "maxLength", "default"):
                result[key] = tidy(value)
        return result

    return tidy(full)


@dataclass(frozen=True)
class Tool:
    name: str
    label: str  # shown to the user while it runs
    description: str
    model: type
    run: Callable
    raw: bool = False


_TOOLS = (
    Tool("list_recipes", "Looking through the recipes",
         "The recipes in this app, with their figures.", ListRecipes, list_recipes),
    Tool("get_recipe", "Reading a recipe",
         "One recipe in full: ingredients, figures, notes.", GetRecipe, get_recipe),
    Tool("list_batches", "Looking through the batches",
         "The batches, newest first.", ListBatches, list_batches),
    Tool("get_batch", "Reading a batch",
         "One batch in full: measurements, fermentation readings per day, steps, plan, packaging, notes, "
         "and what the brewer tasted, by date.",
         GetBatch, get_batch),
    Tool("look_in_journal", "Looking in your Tasting Journal",
         "The user's own notes on beers and ciders they drank elsewhere, by trip or word, with ratings and "
         "flavours counted. Liked: would drink it again, or rated "
         f"{journal_service.LIKED_FROM} or more. Not liked: would not, or {journal_service.DISLIKED_TO} or less.",
         LookInJournal, look_in_journal),
    Tool("list_stock", "Checking the stock",
         "What is in stock now, with amounts. Use it for what can be brewed.", ListStock, list_stock),
    Tool("search_ingredients", "Searching the ingredient library",
         "Technical data of an ingredient: colour, yield, alpha acid, attenuation, temperatures.",
         SearchIngredients, search_ingredients),
    Tool("what_can_be_bought", "Comparing with what can be bought",
         "For each ingredient of a beer recipe: is it for sale in a shop the brewer uses, is it in stock, and "
         "what can replace it (close or makeshift). Use it to convert a recipe to what the brewer can get.",
         WhatCanBeBought, what_can_be_bought),
    Tool("search_styles", "Searching the styles",
         "Styles and their ranges [lowest, highest]. Three or fewer matches come with a description.",
         SearchStyles, search_styles),
    Tool("search_shared_recipes", "Searching the shared recipes",
         "Public recipes other brewers published. Credit the author in the notes when you build on one.",
         SearchSharedRecipes, search_shared_recipes),
    Tool("get_shared_recipe", "Reading a shared recipe",
         "One public recipe in full.", GetSharedRecipe, get_shared_recipe),
    Tool("calculate", "Calculating",
         "The app's brewing calculators. Units are in the field names; ? may be left out. "
         + "; ".join(f"{name}({_fields_of(model)})" for name, (model, _run) in CALCULATORS.items()),
         Calculate, calculate),
    Tool("propose_recipe", "Preparing a proposal",
         "Shows the user a new recipe, or a change to an existing one, to accept or dismiss. The app "
         "works out OG, FG, ABV, IBU and colour and returns them. To change a recipe give recipe_id and "
         "only what changes; a list of ingredients that is given replaces that whole list, one that is "
         "left out stays. Nothing is saved unless the user accepts it.",
         proposals.ProposalInput, propose_recipe, raw=True),
    Tool("list_profiles", "Looking through the profiles",
         "The mash, target water or fermentation profiles in this app, with what is in them. Water in ppm.",
         ListProfiles, list_profiles),
    Tool("propose_batch_profiles", "Preparing a proposal",
         "Shows the user which mash, target water and fermentation profile would suit a batch, to apply or "
         "dismiss. Takes ids from list_profiles. Leave out a profile that should stay as it is. Nothing is "
         "changed unless the user applies it.",
         batch_profiles.ProfilesInput, propose_batch_profiles),
)
TOOLS: Dict[str, Tool] = {tool.name: tool for tool in _TOOLS}
_SHARED = ("search_shared_recipes", "get_shared_recipe")


def specs() -> List[ToolSpec]:
    """The tools as the provider is told of them; the same every time."""
    return [
        ToolSpec(tool.name, tool.description, compact_schema(tool.model))
        for tool in _TOOLS
        if tool.name not in _SHARED or shared_recipes.is_enabled()
    ]


def label(name: str) -> str:
    return TOOLS[name].label if name in TOOLS else "Looking something up"


def run(db: Session, context: Context, name: str, arguments: Dict[str, Any]) -> Tuple[str, bool]:
    """Run one tool. ``(text for the model, was it an error)``; never raises."""
    tool = TOOLS.get(name)
    if tool is None:
        return f"There is no tool called {name[:60]!r}.", True
    try:
        data = arguments if tool.raw else tool.model.model_validate(arguments)
        return as_text(tool.run(db, context, data)), False
    except ToolRefused as exc:
        db.rollback()
        return str(exc)[:2000], True
    except ValidationError as exc:
        db.rollback()
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors()[:8]
        )
        return f"The input is not right. {problems}"[:2000], True
    except Exception:
        db.rollback()
        logger.exception("AI chat: the tool %s failed", tool.name)
        return "This could not be looked up because of an error in the app.", True


def page_summary(db: Session, context: Context, kind: str, item_id: int) -> Optional[Dict[str, Any]]:
    """What the user has open, for the question; None when it is gone."""
    if kind == "recipe":
        recipe = recipe_service.fetch_recipe(db, item_id)
        return recipe_detail(recipe, context.user_id) if recipe else None
    try:
        return batch_detail(db, batch_service.get_batch_detail(db, item_id), context.user_id)
    except batch_service.BatchNotFound:
        return None


def proposal(db: Session, proposal_id: int) -> Dict[str, Any]:
    """A proposal as its card shows it."""
    return proposals.view(db, db.get(models.AIProposal, proposal_id))
