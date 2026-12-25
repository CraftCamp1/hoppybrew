"""What the shops in the catalogue sell of each group, in packs and euros.

Read from ``supplier_products`` as the scrapers left it; nothing is fetched
here. A product becomes an offer when the table of equivalents knows it and its
pack size can be told. Prices are converted to euros once, so that a shop in
forints can be compared with one next door.
"""

from __future__ import annotations

import html
import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from modules.make_it_mine import equivalents
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST
from modules.wanted_item_cost import pack_size_in
from Services.currency_service import get_currency_service

#: Which part of the catalogue can hold which kind of ingredient.
KIND_OF_SUBCATEGORY = {
    "malts": FERMENTABLE,
    "sugars-extracts": FERMENTABLE,
    "hops": HOP,
    "yeast": YEAST,
    "additives": MISC,
    "water-treatment": MISC,
}

#: What an amount of each kind is counted in. A liquid yeast counts packs.
UNIT_OF_KIND = {FERMENTABLE: "kg", HOP: "g", YEAST: "g", MISC: "g"}

#: Hops lose aroma and bitterness on the shelf: this many harvests is old.
OLD_HARVEST_YEARS = 3

# A syrup is sold by the litre and weighed into the recipe.
_KG_PER_LITRE_OF_SYRUP = 1.35
_LIQUID_YEAST = re.compile(
    r"wyeast|white labs|wlp ?\d|omega|\boyl|imperial yeast|liquid|tekut|folyekony|flussig|vloeib"
)
_SACHET_G = 11.0
_YEAR_IN_NAME = re.compile(r"(?<!\d)20[12]\d(?!\d)")
_LIQUID_YEAST_KG, _DRY_YEAST_KG = 0.2, 0.02
_BEST_BEFORE = re.compile(r"BBE\s*[:.]?\s*(\d{2})\s*[./-]?\s*(20\d{2}|\d{2})(?!\d)", re.I)
_MONTH_YEAR = re.compile(r"(?<!\d)(0[1-9]|1[0-2])[./](20\d{2})(?!\d)")
_SIZE_IN_NAME = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|g|ml|l)\b", re.I)
_TO_BASE = {"kg": ("kg", 1.0), "g": ("kg", 0.001), "gr": ("kg", 0.001), "l": ("l", 1.0), "ml": ("l", 0.001)}


@dataclass(frozen=True)
class Offer:
    """One product a shop sells for one group."""

    product_id: int
    shop_id: int
    group: str
    name: str
    url: str
    #: One pack, in the unit of its kind; 1 for a pack of liquid yeast.
    pack: Optional[float]
    #: One pack in euros, or None for a shop that hides its prices.
    price: Optional[float]
    #: What one pack adds to a parcel.
    weight_kg: float
    in_stock: bool = True
    #: Not quite the rest of its group, or only recognised in part.
    close: bool = False
    #: Sold loose: the price is for a kilogram and any amount can be ordered.
    loose: bool = False
    liquid: bool = False
    old: bool = False
    best_before: Optional[date] = None
    harvest_year: Optional[int] = None
    alpha: Optional[float] = None
    ebc: Optional[float] = None


def best_before_in(name: str) -> Optional[date]:
    """The best-before month in a product's name, as its last day."""
    found = _BEST_BEFORE.search(name or "") or _MONTH_YEAR.search(name or "")
    if not found:
        return None
    month, year = int(found.group(1)), int(found.group(2))
    year += 2000 if year < 100 else 0
    if not 1 <= month <= 12:
        return None
    return date(year, month, monthrange(year, month)[1])


def _size_in_name(name: str, unit: str) -> Optional[float]:
    """The last size written in a name, in kg or g, a syrup's litres weighed."""
    sizes = _SIZE_IN_NAME.findall(html.unescape(name or ""))
    if not sizes:
        return None
    number, written = sizes[-1]
    family, factor = _TO_BASE[written.lower()]
    kilos = float(number.replace(",", ".")) * factor
    if family == "l":
        kilos *= _KG_PER_LITRE_OF_SYRUP if unit == "kg" else 1.0
    size = kilos if unit == "kg" else kilos * 1000
    return size or None


def _pack_of(product, kind: str) -> Tuple[Optional[float], bool]:
    """One pack in the unit of its kind, and whether it is sold loose."""
    unit = UNIT_OF_KIND[kind]
    size = pack_size_in(product, unit)
    if size is None:
        volume = pack_size_in(product, "l")
        if volume is not None:
            size = volume * (_KG_PER_LITRE_OF_SYRUP if unit == "kg" else 1000.0)
    if size is None:
        size = _size_in_name(product.name, unit)
    if size is None and kind == FERMENTABLE and product.taxonomy_subcategory == "malts":
        # A malt with no size anywhere is priced by the kilogram.
        return 1.0, True
    if size is None and kind == YEAST:
        size = _SACHET_G
    return (round(size, 4), False) if size else (None, False)


def _harvest_year(product) -> Optional[int]:
    if product.harvest_year:
        return product.harvest_year
    in_name = _YEAR_IN_NAME.search(product.name or "")
    return int(in_name.group()) if in_name else None


def is_liquid_yeast(*texts: Optional[str]) -> bool:
    return bool(_LIQUID_YEAST.search(equivalents.norm(" ".join(t for t in texts if t))))


def _offer(product, kind: str, match: equivalents.Match, today: date) -> Offer:
    pack, loose = _pack_of(product, kind)
    liquid = kind == YEAST and is_liquid_yeast(product.name, product.manufacturer)
    if liquid:
        pack, weight = 1.0, _LIQUID_YEAST_KG
    elif kind == YEAST:
        weight = _DRY_YEAST_KG if not pack or pack < 100 else pack / 1000
    else:
        weight = (pack or 0) if kind == FERMENTABLE else (pack or 0) / 1000
    price = None
    if product.price is not None and float(product.price) > 0:
        price = float(get_currency_service().convert(product.price, product.currency or "EUR"))
    best_before = best_before_in(product.name)
    harvest = _harvest_year(product) if kind == HOP else None
    old = bool(best_before and best_before < today) or bool(harvest and today.year - harvest >= OLD_HARVEST_YEARS)
    return Offer(
        product_id=product.id,
        shop_id=product.supplier_id,
        group=match.key,
        name=html.unescape(product.name).strip(),
        url=product.product_url,
        pack=pack,
        price=price,
        weight_kg=round(weight, 3),
        in_stock=bool(product.in_stock),
        close=match.fit != "same" or not match.sure,
        loose=loose,
        liquid=liquid,
        old=old,
        best_before=best_before,
        harvest_year=harvest,
        alpha=float(product.alpha_acid) if kind == HOP and product.alpha_acid is not None else None,
        ebc=equivalents.ebc_in(f"{product.ebc_color} EBC" if product.ebc_color else product.name)
        if kind == FERMENTABLE
        else None,
    )


def find_offers(db: Session, wanted: Iterable[Tuple[str, str]], today: date) -> Dict[Tuple[str, str], List[Offer]]:
    """The offers for each ``(kind, group key)`` in ``wanted``.

    From active shops only, and only products still in the shop. A product
    that is sold out stays, marked, so the page can say so.
    """
    groups = set(wanted)
    kinds = {kind for kind, _ in groups}
    found: Dict[Tuple[str, str], List[Offer]] = {one: [] for one in groups}
    if not groups:
        return found
    products = (
        db.query(SupplierProduct)
        .join(ScrapingSupplier, ScrapingSupplier.id == SupplierProduct.supplier_id)
        .filter(
            ScrapingSupplier.is_active.is_(True),
            SupplierProduct.disappeared_at.is_(None),
            SupplierProduct.taxonomy_category == "ingredients",
            SupplierProduct.taxonomy_subcategory.in_(
                [sub for sub, kind in KIND_OF_SUBCATEGORY.items() if kind in kinds]
            ),
        )
        .order_by(SupplierProduct.id)
    )
    for product in products:
        if equivalents.is_kit(product.name):
            continue
        kind = KIND_OF_SUBCATEGORY[product.taxonomy_subcategory]
        for match in equivalents.classify_product(kind, product.name, maker=product.manufacturer):
            if (kind, match.key) in groups:
                found[(kind, match.key)].append(_offer(product, kind, match, today))
    for offers in found.values():
        offers.sort(key=lambda o: (o.price is None, o.price or 0, o.product_id))
    return found
