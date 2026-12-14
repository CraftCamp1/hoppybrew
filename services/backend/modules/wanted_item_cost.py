"""What a shopping-list line is estimated to cost from its product (#581).

The shopping list falls back to the linked product's price when a wanted item
has no estimate of its own. That fallback was ``price * quantity`` whatever
the units, so 100 g of a hop sold in 100 g packs at 9.90 came out at 990.00:
the price is for one *pack*, and the quantity was in grams.

Here the quantity is converted into the product's pack size first, as the
frontend's ``composables/supplierCost.ts`` does for the batch-planning
estimates, so the two agree:

- an amount by weight or volume of a product whose pack size is known costs
  its share of the pack price (100 g of a 100 g pack is one pack price, 250 g
  of a 1 kg sack a quarter of it);
- an amount counted in packs or pieces -- or with no unit at all -- is that
  many packs, which is what ``POST /wanted/from-product`` stores;
- anything else (grams of a product sold by the litre, grams of a product with
  no pack size) has no estimate: ``None`` rather than a wrong number.

How a product stores its size: ``package_size`` is the human text ("25kg"),
``package_unit`` the unit it was written in, and ``package_size_value`` the
size normalised to grams or millilitres by the scrapers -- except for a
product added by URL, which stores it as written (1 kg -> 1). The two are told
apart the way the frontend does: when the stored value equals the number in
``package_size`` it is in ``package_unit``, otherwise in the base unit.
"""

from __future__ import annotations

import math
import re
from typing import Optional

# Canonical unit -> (family, size in the family's base unit).
_UNITS = {
    "mg": ("mass", 0.001),
    "g": ("mass", 1.0),
    "kg": ("mass", 1000.0),
    "oz": ("mass", 28.349523125),
    "lb": ("mass", 453.59237),
    "ml": ("volume", 1.0),
    "l": ("volume", 1000.0),
}
_BASE_UNIT = {"mass": "g", "volume": "ml"}

_ALIASES = {
    "gram": "g", "grams": "g", "gr": "g",
    "kilogram": "kg", "kilograms": "kg", "kgs": "kg",
    "ounce": "oz", "ounces": "oz",
    "lbs": "lb", "pound": "lb", "pounds": "lb",
    "milliliter": "ml", "milliliters": "ml", "millilitre": "ml", "millilitres": "ml",
    "liter": "l", "liters": "l", "litre": "l", "litres": "l",
    "pc": "pcs", "piece": "pcs", "pieces": "pcs", "each": "pcs", "item": "pcs",
    "items": "pcs",
    "pack": "pkg", "packs": "pkg", "package": "pkg", "packages": "pkg",
    "packet": "pkg", "packets": "pkg", "pkgs": "pkg",
}

# Units that count packs rather than measure an amount.
_COUNTS = {"", "pkg", "pcs"}


def normalize_unit(unit: Optional[str]) -> str:
    """ "Kg", " g ", "Pieces" -> "kg", "g", "pcs"; unknown units as typed."""
    typed = str(unit or "").strip().lower().rstrip(".")
    return _ALIASES.get(typed, typed)


def convert_units(quantity: float, from_unit: Optional[str], to_unit: Optional[str]) -> Optional[float]:
    """``quantity`` of ``from_unit`` in ``to_unit``; ``None`` across families."""
    src, dst = normalize_unit(from_unit), normalize_unit(to_unit)
    if src == dst:
        return quantity
    a, b = _UNITS.get(src), _UNITS.get(dst)
    if a is None or b is None or a[0] != b[0]:
        return None
    return quantity * a[1] / b[1]


def _leading_number(text: Optional[str]) -> Optional[float]:
    match = re.match(r"\s*(\d+(?:[.,]\d+)?)", str(text or ""))
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _to_float(value) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def pack_size_in(product, unit: Optional[str]) -> Optional[float]:
    """One pack of ``product`` expressed in ``unit``, or ``None``."""
    pack_unit = normalize_unit(getattr(product, "package_unit", None))
    known = _UNITS.get(pack_unit)
    if known is None:
        return None
    written = _leading_number(getattr(product, "package_size", None))
    stored = _to_float(getattr(product, "package_size_value", None))
    if stored is None or stored <= 0:
        # No normalised size: the size as written ("1kg" with unit "kg").
        if not written:
            return None
        return convert_units(written, pack_unit, unit)
    stored_unit = pack_unit
    if known[1] != 1.0:
        if not (written and abs(stored - written) <= written * 0.01):
            stored_unit = _BASE_UNIT[known[0]]
    return convert_units(stored, stored_unit, unit)


def estimate_wanted_cost(product, quantity, unit: Optional[str]) -> Optional[float]:
    """The cost of ``quantity`` ``unit`` of ``product``, rounded to cents.

    ``None`` when the product has no price or the amount cannot be put in
    terms of its packs.
    """
    price = _to_float(getattr(product, "price", None))
    qty = _to_float(quantity)
    if price is None or qty is None:
        return None

    wanted_unit = normalize_unit(unit)
    if wanted_unit not in _COUNTS:
        size = pack_size_in(product, wanted_unit)
        if size is None or size <= 0:
            return None
        return round(price * qty / size, 2)
    # Counted in packs (or pieces, or not at all): that many packs.
    return round(price * qty, 2)
