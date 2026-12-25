"""The plan for one recipe, and saving the brewer's own version of it.

``plan_for`` gathers everything the page needs in one answer: what the recipe
asks for, what can stand in for it, who sells it, what is on the shelf and
what a parcel costs. It writes nothing. The browser scales, picks shops and
recalculates (``lib/makeItMine/``) and sends the result to ``save_version``,
which stores the recipe and its shopping list in one transaction.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem, WantedItem
from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from Database.Schemas import make_it_mine as shapes
from Database.Schemas.delivery import Delivery, DeliveryPrice
from modules import recipe_service
from modules.colour import ebc_to_srm, stored_malt_colour_in
from modules.make_it_mine import equivalents
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST
from modules.make_it_mine.offers import UNIT_OF_KIND, find_offers
from modules.recipe_estimates import estimate_recipe
from modules.stock_ledger_service import get_stock_balances
from modules.wanted_item_cost import convert_units
from Services.currency_service import get_currency_service

_KIND_OF_LIST = {"fermentables": FERMENTABLE, "hops": HOP, "yeasts": YEAST, "miscs": MISC}

# What a copy scaled to another size does not take from the original: figures
# measured or worked out for the other amounts, and the original's tasting.
_LEFT_BEHIND = frozenset({
    "og", "fg", "abv", "est_og", "est_fg", "est_abv", "est_color", "est_color_source", "ibu",
    "calories", "actual_efficiency", "taste_notes", "taste_rating",
    "display_batch_size", "display_boil_size", "display_og", "display_fg",
    "batch_size", "boil_size", "equipment_id", "made_from_recipe_id",
})


# What any supermarket sells: never "missing", and not worth a parcel.
_GROCERIES = frozenset({
    (FERMENTABLE, key) for key in ("sugar-white", "cane-raw", "honey", "flaked-oats")
} | {
    (MISC, key)
    for key in (
        "salt", "baking-soda", "coriander", "cinnamon", "cardamom", "star-anise", "cloves",
        "vanilla", "coffee", "cocoa",
    )
})


class NotForThisRecipe(recipe_service.RecipeError):
    """Only an ordinary beer recipe can be made into the brewer's own."""


class UnknownShop(recipe_service.RecipeError):
    def __init__(self) -> None:
        super().__init__("One of the shops or products is no longer in the catalogue. Open the page again.")


def group_id(kind: str, key: str) -> str:
    return f"{kind}:{key}"


def _ensure_convertible(recipe) -> None:
    if recipe.is_batch:
        raise NotForThisRecipe(
            "This is the copy a batch was brewed from. Open the recipe it came from instead."
        )
    if recipe.beverage_type != "beer":
        raise NotForThisRecipe("Make it mine works for beer recipes only, for now.")
    recipe_service.original_batch_size(recipe)


def _match_line(kind: str, row) -> Optional[equivalents.Match]:
    if kind == FERMENTABLE:
        return equivalents.classify(
            kind, row.name, maker=row.supplier, ebc=stored_malt_colour_in(row.color, "ebc")
        )
    if kind == YEAST:
        return equivalents.classify(kind, row.name, maker=row.laboratory, code=row.product_id)
    return equivalents.classify(kind, row.name)


def _middle(pair) -> Optional[float]:
    """The middle of a range; None when the maker does not state one."""
    known = [value for value in pair or () if value is not None]
    return round(sum(known) / len(known), 3) if known else None


def _describe(kind: str, key: str, name: str) -> shapes.PlanGroup:
    entry = equivalents.group(kind, key) or {}
    ebc = _middle(entry.get("ebc"))
    temp = entry.get("temp") or (None, None)
    return shapes.PlanGroup(
        kind=kind,
        key=key,
        known=bool(entry),
        name=entry.get("name") or name,
        about=entry.get("role") if kind == FERMENTABLE else entry.get("note") or entry.get("family"),
        unit=UNIT_OF_KIND[kind],
        ebc=ebc,
        srm=round(ebc_to_srm(ebc), 2) if ebc is not None else None,
        extract=entry.get("extract"),
        max_share=entry.get("max_share"),
        needs_enzymes=bool(entry.get("needs_enzymes")),
        grocery=(kind, key) in _GROCERIES,
        alpha=_middle(entry.get("alpha")),
        attenuation=_middle(entry.get("attenuation")),
        temp_low=temp[0],
        temp_high=temp[1],
    )


def _options(kind: str, key: str) -> List[shapes.PlanOption]:
    """The ingredient itself, then what can stand in for it."""
    options = [shapes.PlanOption(id=key, fit="same", parts=[shapes.PlanPart(group=group_id(kind, key))])]
    for swap in equivalents.swaps(kind, key):
        second = swap.get("with")
        parts = [shapes.PlanPart(group=group_id(kind, swap["key"]), factor=swap["factor"])]
        if second:
            parts.append(shapes.PlanPart(group=group_id(kind, second["key"]), factor=second["factor"]))
        options.append(
            shapes.PlanOption(
                id="+".join(part.group.split(":", 1)[1] for part in parts),
                fit=swap["fit"],
                note=swap.get("note"),
                parts=parts,
            )
        )
    return options


def _needs(recipe) -> List[shapes.PlanNeed]:
    """The recipe's lines, one need for each thing to buy.

    Six additions of one hop are one need: they come out of one bag.
    """
    needs: "OrderedDict[str, shapes.PlanNeed]" = OrderedDict()
    for attr, kind in _KIND_OF_LIST.items():
        for row in getattr(recipe, attr):
            match = _match_line(kind, row)
            key = match.key if match else f"~{equivalents.norm(row.name) or row.id}"
            one = group_id(kind, key)
            if one not in needs:
                needs[one] = shapes.PlanNeed(
                    id=one,
                    kind=kind,
                    name=(row.name or "").strip() or "Unnamed",
                    sure=bool(match and match.sure),
                    options=_options(kind, key),
                )
            needs[one].lines.append(row.id)
    return list(needs.values())


def _add_stock(db: Session, groups: Dict[str, shapes.PlanGroup]) -> None:
    kinds = {group.kind for group in groups.values()}
    items = (
        db.query(StockItem)
        .filter(StockItem.is_active.is_(True), StockItem.category.in_(sorted(kinds)))
        .order_by(StockItem.name, StockItem.id)
        .all()
    )
    balances = get_stock_balances(db, [item.id for item in items])
    for item in items:
        balance = balances.get(item.id)
        if not balance or balance["current_stock"] <= 0:
            continue
        kind = item.category
        match = equivalents.classify(kind, item.name)
        group = groups.get(group_id(kind, match.key if match else f"~{equivalents.norm(item.name)}"))
        if group is None:
            continue
        unit = "pkg" if kind == YEAST else group.unit
        amount = convert_units(balance["current_stock"], item.default_unit, unit)
        if amount is None:
            amount, unit = balance["current_stock"], item.default_unit
        group.stock.append(
            shapes.PlanStock(
                stock_item_id=item.id, name=item.name, amount=round(amount, 4), unit=unit,
                best_before=balance["nearest_expiry"],
            )
        )


def _euros(amount: Optional[float], currency: str) -> Optional[float]:
    if amount is None:
        return None
    return float(get_currency_service().convert(amount, currency or "EUR"))


def _shop(shop: ScrapingSupplier, prices_from: Optional[datetime]) -> shapes.PlanShop:
    terms = Delivery.of(shop.delivery)
    delivery = None
    if terms:
        delivery = Delivery(
            tiers=[
                DeliveryPrice(up_to_kg=tier.up_to_kg, price=_euros(tier.price, shop.currency))
                for tier in terms.tiers
            ],
            free_from=_euros(terms.free_from, shop.currency),
            malt_max_kg=terms.malt_max_kg,
        )
    return shapes.PlanShop(
        id=shop.id, name=shop.name, country_code=shop.country_code, website_url=shop.website_url,
        currency=shop.currency, prices_from=prices_from, delivery=delivery,
    )


def plan_for(db: Session, recipe_id: int, today: Optional[date] = None) -> shapes.MakeItMinePlan:
    """Everything the page needs to turn a recipe into the brewer's own."""
    recipe = recipe_service.get_recipe(db, recipe_id)
    _ensure_convertible(recipe)
    needs = _needs(recipe)

    groups: Dict[str, shapes.PlanGroup] = {}
    asked: List[Tuple[str, str]] = []
    for need in needs:
        for option in need.options:
            for part in option.parts:
                if part.group in groups:
                    continue
                kind, key = part.group.split(":", 1)
                groups[part.group] = _describe(kind, key, need.name)
                if not key.startswith("~"):
                    asked.append((kind, key))
    found = find_offers(db, asked, today or date.today())
    for (kind, key), offers in found.items():
        groups[group_id(kind, key)].offers = [shapes.PlanOffer.model_validate(offer) for offer in offers]
    _add_stock(db, groups)

    seen = {offer.shop_id for offers in found.values() for offer in offers}
    shops = (
        db.query(ScrapingSupplier)
        .filter(ScrapingSupplier.id.in_(sorted(seen)))
        .order_by(ScrapingSupplier.name)
        .all()
        if seen
        else []
    )
    # When the catalogue last saw each shop's products, whoever put them there.
    read = dict(
        db.query(SupplierProduct.supplier_id, func.max(SupplierProduct.last_seen_at))
        .filter(SupplierProduct.supplier_id.in_(sorted(seen)))
        .group_by(SupplierProduct.supplier_id)
    )
    return shapes.MakeItMinePlan(
        recipe=schemas.Recipe.model_validate(recipe),
        needs=needs,
        groups=groups,
        shops=[_shop(shop, read.get(shop.id)) for shop in shops],
    )


# --------------------------------------------------------------------------
# The figures
# --------------------------------------------------------------------------


def _with_yield(row):
    """A malt or sugar without a yield counts for nothing; the table knows most."""
    if row.yield_ or row.potential:
        return row
    match = _match_line(FERMENTABLE, row)
    extract = (equivalents.group(FERMENTABLE, match.key) or {}).get("extract") if match else None
    if not extract:
        return row
    return SimpleNamespace(type=row.type, amount=row.amount, color=row.color, yield_=extract, potential=None)


def _figures(original, rows, batch_size: float, equipment) -> shapes.Figures:
    """A version's figures from its ingredients, as ``compute_figures`` stores them."""
    draft = SimpleNamespace(
        beverage_type=original.beverage_type, batch_size=batch_size, efficiency=original.efficiency,
        equipment=equipment, og=None, fg=None, boil_time=original.boil_time,
        fermentables=[_with_yield(row) for row in rows.fermentables], hops=rows.hops, yeasts=rows.yeasts,
    )
    estimates = estimate_recipe(draft)
    draft.est_og = estimates.og
    metrics = recipe_service.calculate_recipe_metrics(draft, batch_size)
    return shapes.Figures(
        og=estimates.og, fg=estimates.fg, abv=estimates.abv, ibu=metrics.ibu, srm=metrics.srm
    )


def figures_for(db: Session, recipe_id: int, body: shapes.MakeItMineDraft) -> shapes.MakeItMineFigures:
    """The original's figures next to the version's; writes nothing.

    The original is worked out again too, not read: a figure imported with it
    comes from another program, and the difference would look like a swap's.
    """
    original = recipe_service.get_recipe(db, recipe_id)
    _ensure_convertible(original)
    equipment = db.get(models.EquipmentProfiles, body.equipment_id) if body.equipment_id else None
    return shapes.MakeItMineFigures(
        original=_figures(original, original, original.batch_size, original.equipment),
        yours=_figures(original, body, body.batch_size, equipment),
    )


# --------------------------------------------------------------------------
# Saving
# --------------------------------------------------------------------------


def _check_links(db: Session, body: shapes.MakeItMineSave) -> None:
    """Every shop, product and stock item the body names must still be there."""
    named = {
        ScrapingSupplier: {row.supplier_id for row in body.shopping if row.supplier_id is not None},
        SupplierProduct: {row.product_id for row in body.shopping if row.product_id is not None},
        StockItem: {
            row.stock_item_id
            for rows in (body.fermentables, body.hops, body.yeasts, body.miscs)
            for row in rows
            if row.stock_item_id is not None
        },
    }
    for model, ids in named.items():
        if ids and db.query(model.id).filter(model.id.in_(ids)).count() != len(ids):
            raise UnknownShop()


def save_version(db: Session, recipe_id: int, body: shapes.MakeItMineSave, owner_id: Optional[int]):
    """Store the brewer's own version and its shopping list; commit once.

    The recipe's own columns come from the original (style, times, notes, the
    credit of a shared recipe); the size, the equipment and the ingredients are
    the ones sent. Its figures are worked out from those ingredients. Returns
    the new recipe and the number of rows put on the shopping list.
    """
    original = recipe_service.get_recipe(db, recipe_id)
    _ensure_convertible(original)
    recipe_service.ensure_name_free(db, body.name)
    _check_links(db, body)

    mine = models.Recipes(
        **recipe_service.column_values(
            original, recipe_service.CLONE_SKIPPED_RECIPE_COLUMNS | _LEFT_BEHIND
        ),
        name=body.name,
        is_batch=False,
        owner_id=owner_id,
        batch_size=body.batch_size,
        boil_size=body.boil_size,
        equipment_id=body.equipment_id,
        made_from_recipe_id=original.id,
    )
    try:
        db.add(mine)
        db.flush()
        recipe_service.replace_recipe_ingredients(db, mine.id, body, delete_existing=False)
        recipe_service.compute_figures(db, mine)
        for row in body.shopping:
            db.add(
                WantedItem(
                    recipe_id=mine.id,
                    product_id=row.product_id,
                    custom_name=row.name,
                    category=row.category,
                    quantity=row.quantity,
                    unit=row.unit,
                    estimated_cost=row.estimated_cost,
                    ordered_from_supplier_id=row.supplier_id,
                    reason=f"For {body.name}"[:255],
                    notes=row.notes,
                    priority="normal",
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return recipe_service.fetch_recipe(db, mine.id), len(body.shopping)
