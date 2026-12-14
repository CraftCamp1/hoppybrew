"""Group duplicate package-size products into one product with variants (#134).

The catalog stores each package size (500 g, 1 kg, 25 kg) as a separate
``SupplierProduct`` row. This module groups rows that are the same underlying
product — same supplier + category + base name (the name with the size token
stripped) — into one logical product carrying a list of size ``variants``.

Pure functions over plain objects/rows so they're unit-testable and don't
require a schema change or a data migration.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# Size tokens embedded in product names, e.g. "1 kg", "500g", "11 g", "5 l",
# "1ks". Stripped to derive the base product name.
_SIZE_TOKEN_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:kg|g|mg|l|ml|cl|ks|ct|pcs?|pieces?|szt|x)\b",
    re.IGNORECASE,
)
_MULTISPACE_RE = re.compile(r"\s+")


def normalize_base_name(name: Optional[str], package_size: Optional[str] = None) -> str:
    """Return a product's base name with size tokens removed, lowercased.

    Removes any inline size tokens, then the explicit ``package_size`` (if
    given) when it is still there as a whole word, plus leftover separators, so
    "Pilsner Malt 1 kg" and "Pilsner Malt 500 g" share the base "pilsner malt".

    The size tokens go first and ``package_size`` only as a whole word (#39).
    The scrapers store ``package_size`` as the bare number ("1" for "1KG",
    "500" for "500G"); replacing that text anywhere in the name took the digits
    out of "1KG" and left "KG" behind (and turned "2021" into "202"), so the
    1 kg and 500 g rows of one malt got different base names and never grouped.
    """
    base = (name or "").strip()
    base = _SIZE_TOKEN_RE.sub(" ", base)
    if package_size and str(package_size).strip():
        size = re.escape(str(package_size).strip())
        base = re.sub(rf"(?<!\w){size}(?!\w)", " ", base, flags=re.IGNORECASE)
    # Drop leftover separators left behind by a stripped size (e.g. trailing "-").
    base = re.sub(r"[\-–—,:]+", " ", base)
    base = _MULTISPACE_RE.sub(" ", base).strip(" -–—,:").lower()
    return base


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _variant(product: Any) -> Dict[str, Any]:
    return {
        "product_id": getattr(product, "id", None),
        "package_size": getattr(product, "package_size", None),
        "package_unit": getattr(product, "package_unit", None),
        "package_size_value": _num(getattr(product, "package_size_value", None)),
        "price": _num(getattr(product, "price", None)),
        # The page of groups no longer comes with every product to look the
        # currency up in (#705): each size says its own.
        "currency": getattr(product, "currency", None),
        "price_per_unit": _num(getattr(product, "price_per_unit", None)),
        "in_stock": bool(getattr(product, "in_stock", False)),
        "product_url": getattr(product, "product_url", None),
    }


def group_products_into_variants(products: List[Any]) -> List[Dict[str, Any]]:
    """Collapse same-base-name products into logical products with variants.

    Grouped by (supplier_id, category, base name). Variants are sorted by
    package size; the group keeps the shortest original name as its label and
    the first available image/manufacturer.
    """
    groups: Dict[tuple, Dict[str, Any]] = {}
    order: List[tuple] = []

    for product in products:
        base = normalize_base_name(
            getattr(product, "name", None), getattr(product, "package_size", None)
        )
        key = (getattr(product, "supplier_id", None), getattr(product, "category", None), base)
        group = groups.get(key)
        if group is None:
            group = {
                "base_name": base,
                "name": getattr(product, "name", "") or base,
                "supplier_id": getattr(product, "supplier_id", None),
                "category": getattr(product, "category", None),
                # Our own category tree (#711), for the grouped view's sections.
                "taxonomy_category": getattr(product, "taxonomy_category", None),
                "taxonomy_subcategory": getattr(product, "taxonomy_subcategory", None),
                "manufacturer": getattr(product, "manufacturer", None),
                "image_url": getattr(product, "image_url", None),
                # The product whose stored picture the group shows (#690).
                "image_product_id": None,
                "image_local_path": None,
                "variants": [],
            }
            groups[key] = group
            order.append(key)
        # Prefer the shortest original name as the display label (least clutter).
        name = getattr(product, "name", "") or ""
        if name and len(name) < len(group["name"]):
            group["name"] = name
        if not group.get("manufacturer"):
            group["manufacturer"] = getattr(product, "manufacturer", None)
        if not group.get("image_url"):
            group["image_url"] = getattr(product, "image_url", None)
        if not group.get("image_local_path") and getattr(product, "image_local_path", None):
            group["image_local_path"] = product.image_local_path
            group["image_product_id"] = getattr(product, "id", None)
        group["variants"].append(_variant(product))

    result = []
    for key in order:
        group = groups[key]
        variants = sorted(
            group["variants"],
            key=lambda v: (
                v["package_size_value"] is None,
                v["package_size_value"] or 0.0,
            ),
        )
        prices = [v["price"] for v in variants if v["price"] is not None]
        group["variants"] = variants
        group["variant_count"] = len(variants)
        group["price_min"] = min(prices) if prices else None
        group["price_max"] = max(prices) if prices else None
        result.append(group)
    return result
