"""Supplier product service layer (#305, second slice).

The supplier-product catalog: creating and upserting products, listing and
grouping them, ingesting one from its URL, backfilling images and details from
the product page (with the optional LibreTranslate client), cross-supplier
matching, library links, price history and aliases. Extracted from
``api/endpoints/supplier_products.py``, which now only parses requests, calls
in here and maps the errors below to HTTP (the "thin routers + service layer"
pattern; see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.

The three functions that fetch a product page take the fetcher as ``fetch``.
The router passes its own ``safe_get``, so the existing tests that replace
``api.endpoints.supplier_products.safe_get`` still reach the code they test.
"""

from __future__ import annotations

import re
import time
from decimal import Decimal
from pathlib import Path
from typing import Callable, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from sqlalchemy import String, and_, case, cast, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

import Database.Models.Suppliers as supplier_models
import Database.Schemas.supplier_schemas as schemas
from config import settings
from Database.timestamps import utc_now
from logger_config import get_logger
from modules.product_variants import group_products_into_variants
from modules import product_taxonomy
from modules.product_taxonomy_service import apply_taxonomy, category_tree
# HTML scraping/parsing logic lives in the service layer (issue #4); aliased to
# the historical private names used below.
from modules.product_scraping import (
    infer_package_from_text as _infer_package_from_text,
    extract_meta_content as _extract_meta_content,
    extract_description as _extract_description,
    is_bad_image_url as _is_bad_image_url,
    image_url_score as _image_url_score,
    extract_best_image as _extract_best_image,
)
from Services.Scrapers.polite_fetcher import DisallowedByRobots
from utils.safe_fetch import BlockedURLError, safe_get

logger = get_logger(__name__)

Fetch = Callable[..., requests.Response]


class SupplierProductError(Exception):
    """A request the supplier product service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class SupplierNotFound(SupplierProductError):
    """The ``supplier_id`` names no scraping supplier."""


class ProductNotFound(SupplierProductError):
    def __init__(self, product_id: Optional[int] = None):
        super().__init__(
            "Product not found" if product_id is None else f"Product {product_id} not found"
        )


class InvalidProductUrl(SupplierProductError):
    def __init__(self):
        super().__init__("product_url must be an absolute http(s) URL")


class ProductUrlNotAllowed(SupplierProductError):
    """The egress guard refused the URL (private address, odd scheme, ...)."""

    def __init__(self, reason: Exception):
        super().__init__(f"URL not allowed: {reason}")


class ProductPageFetchFailed(SupplierProductError):
    """The product page could not be fetched, or answered with an HTTP error."""


class ProductNameUnknown(SupplierProductError):
    def __init__(self):
        super().__init__("Could not determine product name; pass `name` explicitly")


class InvalidLibraryLink(SupplierProductError):
    """A link request names no library item, or more than one."""


class ImageNotStored(SupplierProductError):
    def __init__(self, product_id: int):
        super().__init__(f"Product {product_id} has no stored picture")


class ProductConflict(SupplierProductError):
    """An update would give two products of one supplier the same URL or id."""

    def __init__(self):
        super().__init__(
            "Another product from this supplier already uses that "
            "product URL or external product ID."
        )


class ProductHasPriceHistory(SupplierProductError):
    """A delete that would take price records nobody asked to lose (#681)."""

    def __init__(self, name: str, price_records: int):
        records = "1 price record" if price_records == 1 else f"{price_records} price records"
        super().__init__(
            f"{name} has {records}, which a delete would lose. Open the "
            "product to delete it together with its price history."
        )


# --------------------------------------------------------------------------
# LibreTranslate client (optional, self-hosted)
# --------------------------------------------------------------------------


def libretranslate_base_url() -> Optional[str]:
    url = settings.LIBRETRANSLATE_URL
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    return url[:-1] if url.endswith("/") else url


def libretranslate_detect(text: str, base_url: str) -> Optional[str]:
    sample = (text or "").strip()
    if not sample:
        return None
    sample = sample[:2000]
    try:
        resp = requests.post(
            f"{base_url}/detect",
            json={"q": sample},
            timeout=12,
            headers={"Accept": "application/json"},
        )
        if resp.status_code >= 400:
            return None
        data = resp.json()
        if isinstance(data, list) and data:
            lang = data[0].get("language")
            if isinstance(lang, str) and lang:
                return lang
        return None
    except Exception:
        return None


def libretranslate_translate(
    text: str,
    *,
    base_url: str,
    target_lang: str,
    source_lang: Optional[str] = None,
) -> Optional[str]:
    value = (text or "").strip()
    if not value:
        return None
    payload = {
        "q": value[:8000],
        "source": source_lang or "auto",
        "target": target_lang,
        "format": "text",
    }
    try:
        resp = requests.post(
            f"{base_url}/translate",
            json=payload,
            timeout=30,
            headers={"Accept": "application/json"},
        )
        if resp.status_code >= 400:
            return None
        data = resp.json()
        translated = data.get("translatedText")
        if isinstance(translated, str) and translated.strip():
            return translated.strip()
        return None
    except Exception:
        return None


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def get_product(db: Session, product_id: int) -> supplier_models.SupplierProduct:
    """The product row, or ``ProductNotFound`` ("Product <id> not found")."""
    product = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id == product_id
    ).first()

    if not product:
        raise ProductNotFound(product_id)

    return product


def local_image_file(db: Session, product_id: int, upload_dir) -> Path:
    """The stored picture of a product (#690), or ``ImageNotStored``.

    The stored path is resolved inside ``<upload_dir>/products`` only
    (``product_image_store.resolve_local_image``): a path that would leave
    it is treated as no picture at all.
    """
    from modules.product_image_store import resolve_local_image

    product = get_product(db, product_id)
    path = resolve_local_image(upload_dir, product.image_local_path)
    if path is None:
        raise ImageNotStored(product_id)
    return path


# --------------------------------------------------------------------------
# Listing: filters, sort and paging (#705)
# --------------------------------------------------------------------------
#
# After the whole-catalogue scrape (#690) the catalogue is ~8,000 products, so
# the products page pages, filters and sorts here rather than in the browser
# (it used to load 1,000 and filter those). The filters are shared by the
# plain list, the grouped view and the counts, so the three always agree.

# A category filter takes the whole family, as the products page's
# ``normalizeProductCategory`` reads it: the scrapers save "fermentable", the
# Add Product form saved "malt", and imports say "Malts" or "Hops" (#528).
CATEGORY_FAMILIES = {
    "fermentable": ("fermentable", "fermentables", "malt", "malts", "grain", "grains"),
    "hop": ("hop", "hops"),
    "yeast": ("yeast", "yeasts"),
    "misc": ("misc", "miscs"),
}
_FAMILY_OF = {
    variant: family for family, variants in CATEGORY_FAMILIES.items() for variant in variants
}

PRODUCT_SORT_FIELDS = ("name", "price", "supplier", "category", "created_at", "section")
AVAILABILITY_FILTERS = ("in_stock", "out_of_stock", "gone", "listed")


def category_family(category: Optional[str]) -> str:
    """The family a stored category belongs to ("Malts" -> "fermentable")."""
    value = (category or "").strip().lower()
    return _FAMILY_OF.get(value, value)


def _search_tokens(search: Optional[str]) -> List[str]:
    return [t for t in re.split(r"\s+", (search or "").strip().lower()) if len(t) >= 2]


def _filtered_products(
    db: Session,
    query=None,
    *,
    supplier_id: Optional[int] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    match_status: Optional[str] = None,
    in_stock: Optional[bool] = None,
    availability: Optional[str] = None,
    price_min: Optional[float] = None,
    price_max: Optional[float] = None,
    unmatched_only: bool = False,
    needs_review: bool = False,
    group: Optional[str] = None,
    subcategory: Optional[str] = None,
    tags: Optional[List[str]] = None,
):
    """The products query under the catalogue's filters. ``group`` and
    ``subcategory`` are our own category tree (#711), ``tags`` must all be on
    the product."""
    SP = supplier_models.SupplierProduct
    if query is None:
        query = db.query(SP)

    if group:
        query = query.filter(SP.taxonomy_category == group)
    if subcategory:
        query = query.filter(SP.taxonomy_subcategory == subcategory)
    for tag in tags or ():
        query = query.filter(SP.id.in_(
            db.query(supplier_models.SupplierProductTag.product_id)
            .filter(supplier_models.SupplierProductTag.tag == tag)
        ))

    if supplier_id:
        query = query.filter(SP.supplier_id == supplier_id)

    if category:
        family = category_family(category)
        variants = CATEGORY_FAMILIES.get(family, (family,))
        query = query.filter(func.lower(func.trim(SP.category)).in_(variants))

    # AND across tokens: a product matches every token in at least one field
    # (its aliases are in ``product_data``).
    for token in _search_tokens(search):
        like = f"%{token}%"
        query = query.filter(or_(
            SP.name.ilike(like),
            SP.manufacturer.ilike(like),
            SP.description.ilike(like),
            SP.external_product_id.ilike(like),
            cast(SP.product_data, String).ilike(like),
        ))

    if match_status:
        query = query.filter(SP.match_status == match_status)

    if in_stock is not None:
        query = query.filter(SP.in_stock == in_stock)

    # "gone" is a product the shop no longer lists (#690); the other three
    # are about the products it does.
    if availability == "in_stock":
        query = query.filter(SP.in_stock.is_(True), SP.disappeared_at.is_(None))
    elif availability == "out_of_stock":
        query = query.filter(SP.in_stock.is_(False), SP.disappeared_at.is_(None))
    elif availability == "gone":
        query = query.filter(SP.disappeared_at.isnot(None))
    elif availability == "listed":
        query = query.filter(SP.disappeared_at.is_(None))

    if price_min is not None:
        query = query.filter(SP.price >= price_min)
    if price_max is not None:
        query = query.filter(SP.price <= price_max)

    if unmatched_only:
        query = query.filter(_unmatched())

    if needs_review:
        query = query.filter(_needs_review())

    return query


def _unmatched():
    SP = supplier_models.SupplierProduct
    return and_(
        SP.library_fermentable_id.is_(None),
        SP.library_hop_id.is_(None),
        SP.library_yeast_id.is_(None),
    )


def _needs_review():
    SP = supplier_models.SupplierProduct
    return and_(
        SP.manually_reviewed.is_(False),
        or_(SP.match_status == 'pending', SP.match_status == 'low_confidence'),
    )


def _eur_rate(currency: Optional[str]) -> float:
    """Roughly how many EUR one unit is: enough to put prices in different
    currencies in order (the fixed rates; a sort makes no outside call)."""
    from Services.currency_service import DEFAULT_RATES

    return float(DEFAULT_RATES.get((currency or "EUR").upper(), 1))


def _price_in_eur():
    """SQL for the price in EUR, for the price sort."""
    from Services.currency_service import DEFAULT_RATES

    SP = supplier_models.SupplierProduct
    currency = func.upper(SP.currency)
    return case(
        *[(currency == code, SP.price * rate) for code, rate in DEFAULT_RATES.items() if code != "EUR"],
        else_=SP.price,
    )


def _section_position():
    """SQL for a product's place in our tree (#711): Ingredients > Malts
    first, Other last, then unclassified."""
    SP = supplier_models.SupplierProduct
    order = {key: i for i, key in enumerate(product_taxonomy.SUBCATEGORY_LABELS)}
    return case(
        *[(SP.taxonomy_subcategory == key, position) for key, position in order.items()],
        else_=None,
    )


def _sorted_products(query, sort_by: Optional[str], sort_order: Optional[str]):
    """``query`` in the asked order; an empty value is in the last place
    either way, and the id breaks ties so pages never overlap. No sort asked
    is the old order, newest first."""
    SP = supplier_models.SupplierProduct
    if not sort_by:
        return query.order_by(SP.created_at.desc(), SP.id.desc())
    descending = sort_order == "desc"
    if sort_by == "supplier":
        query = query.outerjoin(
            supplier_models.ScrapingSupplier,
            supplier_models.ScrapingSupplier.id == SP.supplier_id,
        )
        key = func.lower(supplier_models.ScrapingSupplier.name)
    elif sort_by == "price":
        key = _price_in_eur()
    elif sort_by == "category":
        key = func.lower(SP.category)
    elif sort_by == "section":
        key = _section_position()
    elif sort_by == "created_at":
        key = SP.created_at
    else:
        key = func.lower(SP.name)
    empty_last = case((key.is_(None), 1), else_=0)
    ordered = key.desc() if descending else key.asc()
    # Within one supplier or category the products are in name order.
    then = func.lower(SP.name) if sort_by in ("supplier", "category", "section") else None
    keys = [empty_last, ordered]
    if then is not None:
        keys.append(then)
    keys.append(SP.id.desc() if descending else SP.id.asc())
    return query.order_by(*keys)


def list_products(
    db: Session,
    *,
    supplier_id: Optional[int] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    match_status: Optional[str] = None,
    in_stock: Optional[bool] = None,
    availability: Optional[str] = None,
    price_min: Optional[float] = None,
    price_max: Optional[float] = None,
    unmatched_only: bool = False,
    needs_review: bool = False,
    group: Optional[str] = None,
    subcategory: Optional[str] = None,
    tags: Optional[List[str]] = None,
    sort_by: Optional[str] = None,
    sort_order: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> dict:
    """List supplier products with various filters, one page at a time.

    Returns the page with the filtered total and the catalog-wide unmatched
    and pending-review counts, as ``GET /supplier-products`` answers.
    """
    query = _filtered_products(
        db,
        supplier_id=supplier_id,
        category=category,
        search=search,
        match_status=match_status,
        in_stock=in_stock,
        availability=availability,
        price_min=price_min,
        price_max=price_max,
        unmatched_only=unmatched_only,
        needs_review=needs_review,
        group=group,
        subcategory=subcategory,
        tags=tags,
    )
    total = query.count()

    SP = supplier_models.SupplierProduct
    unmatched_count = db.query(SP).filter(_unmatched()).count()
    pending_review_count = db.query(SP).filter(_needs_review()).count()

    products = (
        _sorted_products(query, sort_by, sort_order)
        .options(selectinload(SP.tag_rows))
        .offset(skip).limit(limit).all()
    )

    return {
        "products": products,
        "total": total,
        "unmatched_count": unmatched_count,
        "pending_review_count": pending_review_count
    }


def product_stats(
    db: Session,
    *,
    supplier_id: Optional[int] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    match_status: Optional[str] = None,
    availability: Optional[str] = None,
    group: Optional[str] = None,
    subcategory: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> dict:
    """The catalogue's counts (#705), for the products page's cards and its
    category filter: how many products in all, per category family, matched,
    in stock, out of stock and gone. ``supplier_id`` narrows it to one shop.

    ``taxonomy`` (#711) is our category tree with product counts, for the
    shop-like filter: counted under the supplier, search, type (``category``),
    match status, availability and tags asked (not the category itself, so its siblings stay offered); its
    ``tags`` are counted under the category too, so the chips are the ones
    that narrow what is shown.
    """
    SP = supplier_models.SupplierProduct
    base = db.query(SP)
    if supplier_id:
        base = base.filter(SP.supplier_id == supplier_id)
    total = base.count()

    categories: dict = {}
    by_category = _filtered_products(
        db,
        db.query(func.lower(func.trim(SP.category)), func.count(SP.id)),
        supplier_id=supplier_id,
    ).filter(SP.category.isnot(None)).group_by(func.lower(func.trim(SP.category)))
    for raw, count in by_category:
        family = category_family(raw)
        if family:
            categories[family] = categories.get(family, 0) + count

    def count(**filters) -> int:
        return _filtered_products(db, supplier_id=supplier_id, **filters).count()

    narrowed = dict(
        supplier_id=supplier_id, search=search, category=category,
        match_status=match_status, availability=availability, tags=tags,
    )
    tree = category_tree(db, _filtered_products(db, **narrowed))
    tag_tree = category_tree(db, _filtered_products(db, **narrowed, group=group, subcategory=subcategory))
    tree["tags"] = tag_tree["tags"]

    return {
        "total": total,
        "categories": dict(sorted(categories.items())),
        "matched": count(match_status="matched"),
        "in_stock": count(availability="in_stock"),
        "out_of_stock": count(availability="out_of_stock"),
        "gone": count(availability="gone"),
        "taxonomy": tree,
    }


# What the grouped view reads of each product: not its description or
# product_data, so grouping the whole catalogue stays light.
_GROUPED_COLUMNS = (
    "id", "supplier_id", "category", "name", "manufacturer", "image_url",
    "image_local_path", "package_size", "package_unit", "package_size_value",
    "price", "price_per_unit", "currency", "in_stock", "product_url",
    "taxonomy_category", "taxonomy_subcategory",
)


_SECTION_ORDER = {key: i for i, key in enumerate(product_taxonomy.SUBCATEGORY_LABELS)}


def _group_sort_key(sort_by: Optional[str], supplier_names: dict):
    def price(group):
        rates = [
            v["price"] * _eur_rate(v.get("currency"))
            for v in group["variants"] if v["price"] is not None
        ]
        return min(rates) if rates else None

    def key(group):
        if sort_by == "price":
            value = price(group)
        elif sort_by == "supplier":
            value = (supplier_names.get(group["supplier_id"]) or "").lower() or None
        elif sort_by == "category":
            value = (group.get("category") or "").lower() or None
        elif sort_by == "section":
            value = _SECTION_ORDER.get(group.get("taxonomy_subcategory"))
        else:
            value = group["base_name"] or (group.get("name") or "").lower() or None
        return value

    return key


def list_grouped_products(
    db: Session,
    *,
    supplier_id: Optional[int] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    in_stock: Optional[bool] = None,
    availability: Optional[str] = None,
    match_status: Optional[str] = None,
    group: Optional[str] = None,
    subcategory: Optional[str] = None,
    tags: Optional[List[str]] = None,
    sort_by: Optional[str] = None,
    sort_order: Optional[str] = None,
    sections: bool = False,
    skip: int = 0,
    limit: Optional[int] = None,
) -> dict:
    """Catalog grouped so each product appears once with its size variants (#134).

    Same-base-name products (differing only by package size) are collapsed into
    one logical product carrying a ``variants`` list. This is a read-time view —
    the underlying per-size rows are unchanged.

    The whole filtered catalogue is grouped (no cap: it stopped at 5,000 rows,
    #705), so a product's sizes are never split across pages; then the groups
    are sorted and ``skip``/``limit`` take one page of groups. ``total`` is
    the number of groups.

    ``sections`` (#711) keeps the groups in the order of our category tree
    first (Ingredients > Malts ... Other), the asked sort within each
    subcategory, so the page reads as sections. Each group carries its
    ``taxonomy_category``, ``taxonomy_subcategory`` and ``tags``.
    """
    SP = supplier_models.SupplierProduct
    columns = [getattr(SP, name) for name in _GROUPED_COLUMNS]
    query = _filtered_products(
        db,
        db.query(*columns),
        supplier_id=supplier_id,
        category=category,
        search=search,
        in_stock=in_stock,
        availability=availability,
        match_status=match_status,
        group=group,
        subcategory=subcategory,
        tags=tags,
    )
    rows = query.order_by(func.lower(SP.name), SP.id).all()
    grouped = group_products_into_variants(rows)

    supplier_names = {}
    if sort_by == "supplier":
        supplier_names = dict(db.query(
            supplier_models.ScrapingSupplier.id, supplier_models.ScrapingSupplier.name
        ).all())
    key = _group_sort_key(sort_by, supplier_names)
    descending = sort_order == "desc"
    with_value = [g for g in grouped if key(g) is not None]
    without = [g for g in grouped if key(g) is None]
    # Stable sorts: the name order within equal keys, and empty values last.
    with_value.sort(key=lambda g: g["base_name"])
    with_value.sort(key=key, reverse=descending)
    ordered = with_value + without
    if sections:
        # Stable: the asked order within each section.
        ordered.sort(key=lambda g: _SECTION_ORDER.get(g.get("taxonomy_subcategory"), len(_SECTION_ORDER)))

    total = len(ordered)
    page = ordered[skip:] if limit is None else ordered[skip:skip + limit]
    _attach_tags(db, page)
    return {"products": page, "total": total, "skip": skip, "limit": limit}


def _attach_tags(db: Session, groups: List[dict]) -> None:
    """Each group's tags: those of any of its sizes, in one query per page."""
    ids = {v["product_id"] for g in groups for v in g["variants"] if v.get("product_id") is not None}
    by_product: dict = {}
    if ids:
        tag_model = supplier_models.SupplierProductTag
        for product_id, tag in db.query(tag_model.product_id, tag_model.tag).filter(
                tag_model.product_id.in_(ids)):
            by_product.setdefault(product_id, set()).add(tag)
    for g in groups:
        tags = set()
        for v in g["variants"]:
            tags |= by_product.get(v.get("product_id"), set())
        g["tags"] = sorted(tags)


def products_for_supplier(
    db: Session,
    supplier_id: int,
    *,
    category: Optional[str] = None,
    in_stock: Optional[bool] = None,
    limit: int = 100,
) -> List[supplier_models.SupplierProduct]:
    """Get products for a specific supplier"""
    query = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id
    )

    if category:
        query = query.filter(
            supplier_models.SupplierProduct.category == category)

    if in_stock is not None:
        query = query.filter(
            supplier_models.SupplierProduct.in_stock == in_stock)

    products = query.order_by(
        supplier_models.SupplierProduct.name
    ).limit(limit).all()

    return products


# --------------------------------------------------------------------------
# Creating
# --------------------------------------------------------------------------


def create_product(
    db: Session, product: schemas.SupplierProductCreate
) -> supplier_models.SupplierProduct:
    """Create a new supplier product, or update the one it already is.

    A product that already exists for the supplier (same external product id,
    else same URL) is updated in place with the non-null fields sent; a new
    product with a price gets its initial price-history row.
    """
    # Verify supplier exists
    supplier = db.query(supplier_models.ScrapingSupplier).filter(
        supplier_models.ScrapingSupplier.id == product.supplier_id
    ).first()

    if not supplier:
        raise SupplierNotFound(f"Supplier {product.supplier_id} not found")

    existing = None
    if product.external_product_id:
        existing = db.query(supplier_models.SupplierProduct).filter(
            supplier_models.SupplierProduct.supplier_id == product.supplier_id,
            supplier_models.SupplierProduct.external_product_id == product.external_product_id,
        ).first()

    if not existing:
        existing = db.query(supplier_models.SupplierProduct).filter(
            supplier_models.SupplierProduct.supplier_id == product.supplier_id,
            supplier_models.SupplierProduct.product_url == product.product_url,
        ).first()

    if existing:
        # Upsert semantics: update existing row rather than creating duplicates.
        update_fields = product.model_dump(exclude_unset=True)
        update_fields.pop("supplier_id", None)
        # The same history row PUT writes for a changed price (#536).
        _record_price_change(
            db,
            existing,
            update_fields.get("price"),
            currency=update_fields.get("currency"),
        )
        for key, value in update_fields.items():
            if value is not None:
                setattr(existing, key, value)
        existing.last_seen_at = utc_now()
        apply_taxonomy(existing)
        _commit_or_conflict(db, existing.id)
        db.refresh(existing)
        return existing

    # Create the product from every field the schema accepts. It used to
    # list them by hand and left out package_size_value, price_per_unit and
    # the hop/malt specifications, which were accepted and then dropped (#589).
    db_product = supplier_models.SupplierProduct(**product.model_dump())
    apply_taxonomy(db_product)

    db.add(db_product)
    # Another writer can insert the same listing between the lookup above and
    # this commit; that is the same conflict as on PUT, not a server error.
    _commit_or_conflict(db, None)
    db.refresh(db_product)

    # Record initial price in history if price is provided
    if product.price is not None:
        price_record = supplier_models.ProductPriceHistory(
            product_id=db_product.id,
            price=product.price,
            currency=product.currency or "EUR",
            source="manual",
            note="Initial price at product creation",
        )
        db.add(price_record)
        db.commit()

    logger.info(
        f"Created supplier product: {db_product.name} (ID: {db_product.id})")
    return db_product


def create_product_from_url(
    db: Session, payload, *, fetch: Fetch = safe_get
) -> supplier_models.SupplierProduct:
    """Ingest a single supplier product from its URL (issue #48).

    Unblocks adding equipment/accessory products the scraper missed: fetch the
    page, extract name/image/description/package, and create the SupplierProduct.
    Idempotent on (supplier_id, product_url) — re-posting returns the existing
    row instead of duplicating it.

    ``payload`` carries ``supplier_id``, ``product_url`` and the optional
    ``name``, ``category`` and ``price``.
    """
    supplier = db.query(supplier_models.ScrapingSupplier).filter(
        supplier_models.ScrapingSupplier.id == payload.supplier_id
    ).first()
    if not supplier:
        raise SupplierNotFound("Supplier not found")

    url = (payload.product_url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise InvalidProductUrl()

    existing = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == payload.supplier_id,
        supplier_models.SupplierProduct.product_url == url,
    ).first()
    if existing:
        return existing

    try:
        resp = fetch(url, timeout=12, headers={
            "User-Agent": "HoppyBrew/1.0 (+https://github.com/hoppybrew/hoppybrew)",
            "Accept": "text/html,application/xhtml+xml",
        })
    except BlockedURLError as e:
        raise ProductUrlNotAllowed(e)
    except Exception as e:
        raise ProductPageFetchFailed(f"Failed to fetch product page: {e}")
    if resp.status_code >= 400:
        raise ProductPageFetchFailed(
            f"Failed to fetch product page (HTTP {resp.status_code})"
        )

    soup = BeautifulSoup(resp.text, "html.parser")

    name = (payload.name or "").strip() or _extract_meta_content(soup, prop="og:title")
    if not name and soup.title and soup.title.string:
        name = soup.title.string.strip()
    if not name:
        h1 = soup.find("h1")
        name = h1.get_text(strip=True) if h1 else None
    if not name:
        raise ProductNameUnknown()

    image = _extract_best_image(soup, url)
    description = _extract_description(soup)
    size_raw, unit, value = _infer_package_from_text(name)

    product = supplier_models.SupplierProduct(
        supplier_id=payload.supplier_id,
        product_url=url,
        name=name,
        category=payload.category,
        price=Decimal(str(payload.price)) if payload.price is not None else None,
        currency=supplier.currency or "EUR",
        package_size=size_raw,
        package_unit=unit,
        package_size_value=value,
        image_url=None if _is_bad_image_url(image) else image,
        description=description,
        in_stock=True,
        product_data={"ingested_from_url": True},
    )
    apply_taxonomy(product)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


# --------------------------------------------------------------------------
# Refreshing from the product page
# --------------------------------------------------------------------------


# The Load Images button (#706) fetches like the scrape: the scrape's
# PoliteFetcher (its User-Agent, robots.txt, the shop's delay), with one
# retry instead of three so a click does not hang on a struggling shop, and
# it stops starting new products after this long.
LOAD_IMAGES_TIME_BUDGET_SECONDS = 25.0
IMAGE_ACCEPT = "image/avif,image/webp,image/*;q=0.8"


def polite_image_fetcher(base_url: str, delay_seconds: float):
    """The fetcher the Load Images button uses for one shop."""
    from Services.Scrapers.polite_fetcher import PoliteFetcher

    return PoliteFetcher(
        base_url, delay_seconds=delay_seconds, timeout=20.0,
        max_consecutive_errors=3, backoff=(5.0,),
    )


def _shop_delay(db: Session, supplier_id: int) -> float:
    """The delay the scrape keeps for this shop: its configuration's rate
    limit, never under its catalogue scraper's own default."""
    from Services.scraper_orchestrator import catalogue_scraper_class

    config = db.query(supplier_models.ScraperConfiguration).filter(
        supplier_models.ScraperConfiguration.supplier_id == supplier_id
    ).first()
    delay = float(config.rate_limit_seconds or 0) if config else 0.0
    scraper_class = catalogue_scraper_class(config.scraper_type) if config else None
    if scraper_class is not None:
        delay = max(delay, float(scraper_class.default_delay_seconds))
    return delay or 2.0


def _origin(url: Optional[str]) -> Optional[str]:
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def refresh_missing_images(
    db: Session,
    *,
    limit: int = 10,
    supplier_id: Optional[int] = None,
    upload_dir: Path,
    fetcher_factory: Callable[[str, float], object] = polite_image_fetcher,
    clock: Callable[[], float] = time.monotonic,
    time_budget_seconds: float = LOAD_IMAGES_TIME_BUDGET_SECONDS,
) -> dict:
    """The Load Images button: give up to ``limit`` products a stored picture.

    A product needs one when it has no usable ``image_url`` (missing, a
    placeholder) -- its page is read for the best picture -- or when it has
    one but no stored copy of it. Either way the picture is then stored
    through ``product_image_store`` (#706), as the scrape stores it, so it
    is served from HoppyBrew and outlives the shop's copy. Before #706 the
    button used its own User-Agent and kept only the shop's URL.

    Every request goes through the scrape's polite fetcher, one per shop:
    robots.txt, the shop's delay, the catalogue bot's User-Agent. A shop
    being scraped right now is left alone. Returns how many products were
    ``attempted``, how many got a picture (``updated``), how many pictures
    were ``stored``, and how many products still need one (``remaining``),
    so the page can say "click again".

    Every attempt is stamped in ``image_refresh_attempted_at``, and each call
    takes the products never tried first, then those tried longest ago (#536).
    Taking the first ``limit`` by id instead retried the same products forever
    once their pages had no usable image, and never reached the rest.
    """
    from modules.product_image_store import needs_image, store_product_image
    from Services.Scrapers.polite_fetcher import TooManyErrors
    from Services.scraper_orchestrator import is_running

    def needs_picture(product) -> bool:
        return _is_bad_image_url(product.image_url) or needs_image(product, upload_dir)

    SP = supplier_models.SupplierProduct
    base = db.query(SP)
    if supplier_id:
        base = base.filter(SP.supplier_id == supplier_id)

    # The placeholder heuristic and the stored file are checked in Python.
    candidates = [p for p in base.order_by(SP.id).all() if needs_picture(p)]
    remaining_before = len(candidates)
    idle = [p for p in candidates if not is_running(p.supplier_id)]
    # Never tried first (by id), then the longest ago.
    idle.sort(
        key=lambda p: (
            p.image_refresh_attempted_at is not None,
            p.image_refresh_attempted_at or 0,
            p.id,
        )
    )
    batch = idle[:limit]

    if batch:
        # A bulk UPDATE that names updated_at and last_seen_at keeps their
        # ``onupdate`` from firing: trying a page is not an edit of the
        # product, and last_seen_at means "last seen by the scraper".
        db.query(SP).filter(SP.id.in_([p.id for p in batch])).update(
            {
                SP.image_refresh_attempted_at: utc_now(),
                SP.updated_at: SP.updated_at,
                SP.last_seen_at: SP.last_seen_at,
            },
            synchronize_session=False,
        )
        db.commit()

    fetchers: dict = {}
    given_up: set = set()
    updated = attempted = stored = 0
    started = clock()
    try:
        for product in batch:
            if clock() - started > time_budget_seconds:
                break
            origin = _origin(product.product_url)
            attempted += 1
            if origin is None or origin in given_up:
                continue
            try:
                fetcher = fetchers.get(origin)
                if fetcher is None:
                    fetcher = fetchers[origin] = fetcher_factory(
                        origin, _shop_delay(db, product.supplier_id))
                found_url = False
                if _is_bad_image_url(product.image_url):
                    soup = BeautifulSoup(fetcher.get_text(product.product_url), "html.parser")
                    image = _extract_best_image(soup, product.product_url)
                    if not image or _is_bad_image_url(image):
                        continue
                    product.image_url = image
                    product.updated_at = utc_now()
                    db.commit()
                    found_url = True
                stored_now = False
                if needs_image(product, upload_dir):
                    try:
                        store_product_image(
                            db, product,
                            lambda url: fetcher.get(url, accept=IMAGE_ACCEPT, stream=True),
                            upload_dir,
                        )
                        stored_now = True
                        stored += 1
                    except TooManyErrors:
                        raise
                    except Exception as exc:  # ImageRejected, a FetchError
                        db.rollback()
                        logger.warning("Load Images: picture of %s not stored: %s", product.product_url, exc)
                if found_url or stored_now:
                    updated += 1
            except TooManyErrors as exc:
                db.rollback()
                given_up.add(origin)
                logger.warning("Load Images: stopped asking %s: %s", origin, exc)
            except Exception as exc:
                db.rollback()
                logger.warning("Load Images: %s failed: %s", product.product_url, exc)
    finally:
        for fetcher in fetchers.values():
            close = getattr(fetcher, "close", None)
            if callable(close):
                close()

    return {
        "updated": updated,
        "attempted": attempted,
        "stored": stored,
        "remaining": max(0, remaining_before - sum(1 for p in batch if not needs_picture(p))),
    }


def refresh_details(
    db: Session,
    product_id: int,
    *,
    force: bool = False,
    translate: bool = False,
    target_lang: str = "en",
    fetch: Fetch = safe_get,
) -> supplier_models.SupplierProduct:
    """
    Best-effort refresh of missing product fields (image/description/package size)
    by fetching the product URL server-side and extracting common metadata.

    A page that answers with an HTTP error is ``ProductPageFetchFailed``; a URL
    the egress guard refuses rolls back and is ``ProductUrlNotAllowed``. Any
    other failure propagates for the caller to roll back.
    """
    product = get_product(db, product_id)

    try:
        resp = fetch(product.product_url, timeout=12, headers={
            "User-Agent": "HoppyBrew/1.0 (+https://github.com/hoppybrew/hoppybrew)",
            "Accept": "text/html,application/xhtml+xml",
        })
        if resp.status_code >= 400:
            raise ProductPageFetchFailed(f"Failed to fetch product page (HTTP {resp.status_code})")

        soup = BeautifulSoup(resp.text, "html.parser")

        # Image
        best_image = _extract_best_image(soup, product.product_url)
        if best_image:
            current_score = _image_url_score(product.image_url)
            next_score = _image_url_score(best_image)
            if force or _is_bad_image_url(product.image_url) or next_score > current_score:
                product.image_url = best_image

        # Description
        desc = _extract_description(soup)
        if desc and (force or not product.description or len(str(product.description).strip()) < 20):
            product.description = desc

        # Package size/unit
        if not product.package_size or not product.package_unit:
            size_raw, unit, value = _infer_package_from_text(product.package_size or "")  # type: ignore[arg-type]
            if not unit or not value:
                size_raw, unit, value = _infer_package_from_text(product.name)

            if size_raw and unit:
                product.package_size = size_raw
                product.package_unit = unit

            # Normalized size value and price_per_unit
            if value and unit:
                base_value = value
                if unit == "kg":
                    base_value = value * Decimal("1000")
                elif unit == "l":
                    base_value = value * Decimal("1000")
                # g/ml/pcs/pkg stay as-is
                product.package_size_value = base_value
                if product.price is not None and base_value and base_value > 0:
                    try:
                        product.price_per_unit = Decimal(product.price) / base_value
                    except Exception:
                        pass

        # Optional translation (self-hosted LibreTranslate)
        translate_enabled = translate or settings.AUTO_TRANSLATE_DESCRIPTIONS
        lt_base = libretranslate_base_url() if translate_enabled else None
        if translate_enabled and lt_base and product.description:
            current_desc = str(product.description).strip()
            detected = libretranslate_detect(current_desc, lt_base)
            if not detected or detected.lower() != target_lang.lower():
                product_data = dict(product.product_data) if isinstance(product.product_data, dict) else {}
                changed_product_data = False

                if "description_original" not in product_data:
                    product_data["description_original"] = current_desc
                    product_data["description_original_lang"] = detected or "auto"
                    changed_product_data = True

                translated = libretranslate_translate(
                    current_desc,
                    base_url=lt_base,
                    target_lang=target_lang,
                    source_lang=detected,
                )
                if translated and len(translated) >= 10:
                    product.description = translated
                    product_data["description_translated_lang"] = target_lang
                    product_data["description_translated_at"] = utc_now().isoformat()
                    changed_product_data = True

                if changed_product_data:
                    product.product_data = product_data

        # Persist
        apply_taxonomy(product)
        product.updated_at = utc_now()
        db.commit()
        db.refresh(product)
        return product
    except SupplierProductError:
        raise
    except BlockedURLError as e:
        db.rollback()
        raise ProductUrlNotAllowed(e)
    except DisallowedByRobots:
        db.rollback()
        raise ProductPageFetchFailed("The shop's robots.txt does not allow fetching this page")


# --------------------------------------------------------------------------
# Cross-supplier product matching (issue #36)
# --------------------------------------------------------------------------


def normalize_text(value):
    return re.sub(r"\s+", " ", (value or "").lower().strip())


def singularize(token):
    """Crude plural strip so 'hops'/'hop' and 'malts'/'malt' match."""
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def name_tokens(value):
    # Accents stripped (#712): "plzeňský" is one word, not "plze" and "sk".
    return {
        singularize(t)
        for t in re.findall(r"[a-z0-9]+", product_taxonomy.strip_accents(normalize_text(value)))
    }


def name_similarity(a, b):
    """Token Jaccard similarity 0-1 (dependency-free; fuzzywuzzy is optional)."""
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def product_alias_set(product):
    data = product.product_data if isinstance(product.product_data, dict) else {}
    aliases = data.get("aliases") if isinstance(data, dict) else None
    names = {normalize_text(product.name)}
    for alias in (aliases or []):
        if alias:
            names.add(normalize_text(str(alias)))
    return names


def score_product_match(base, candidate):
    """Return (score 0-100, reasons[]) for how likely two listings are the same item."""
    score = 0.0
    reasons = []
    if (
        base.external_product_id and candidate.external_product_id
        and normalize_text(base.external_product_id)
        == normalize_text(candidate.external_product_id)
    ):
        score += 60
        reasons.append("Same product ID")
    sim = name_similarity(base.name, candidate.name)
    score += sim * 40
    if sim >= 0.8:
        reasons.append("Very similar name")
    elif sim >= 0.4:
        reasons.append("Similar name")
    if (
        base.manufacturer and candidate.manufacturer
        and normalize_text(base.manufacturer)
        == normalize_text(candidate.manufacturer)
    ):
        score += 15
        reasons.append("Same manufacturer")
    if product_alias_set(base) & product_alias_set(candidate):
        score += 20
        reasons.append("Matching alias")
    if (
        base.category and candidate.category
        and normalize_text(base.category) == normalize_text(candidate.category)
    ):
        score += 5
    # Our own category tree (#712): the same kind of thing ("Couplers").
    kind = getattr(base, "taxonomy_subcategory", None)
    if kind and kind != product_taxonomy.FALLBACK_SUBCATEGORY and kind == getattr(
        candidate, "taxonomy_subcategory", None
    ):
        score += 10
        reasons.append("Same kind")
    return min(round(score, 1), 100.0), reasons


def compare_product(
    db: Session, product_id: int, *, limit: int = 10, min_score: float = 25.0
) -> List[Tuple[float, List[str], supplier_models.SupplierProduct]]:
    """Server-side cross-supplier matching so the UI need not fetch whole catalogs.

    The best ``limit`` listings from *other* suppliers scoring at least
    ``min_score``, as ``(score, reasons, product)``, best first.
    """
    base = get_product(db, product_id)

    query = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id != product_id
    )
    if base.supplier_id is not None:
        query = query.filter(
            supplier_models.SupplierProduct.supplier_id != base.supplier_id
        )
    # A coupler is not the same product as a hop with a similar name (#712):
    # only the same top category of our tree, or one not classified yet.
    if base.taxonomy_category and base.taxonomy_category != "other":
        SP = supplier_models.SupplierProduct
        query = query.filter(or_(
            SP.taxonomy_category == base.taxonomy_category,
            SP.taxonomy_category.is_(None),
        ))
    candidates = query.all()

    scored = []
    for candidate in candidates:
        score, reasons = score_product_match(base, candidate)
        if score >= min_score:
            scored.append((score, reasons, candidate))
    scored.sort(key=lambda item: item[0], reverse=True)

    return scored[:limit]


# --------------------------------------------------------------------------
# Editing
# --------------------------------------------------------------------------


def update_product(
    db: Session, product_id: int, product_update: schemas.SupplierProductUpdate
) -> supplier_models.SupplierProduct:
    """Update a supplier product (e.g., link to library item, update stock)

    A changed price is recorded in the price history. An update that collides
    with another product's unique URL / external id rolls back and is
    ``ProductConflict``.
    """
    db_product = get_product(db, product_id)

    # Check if price is being updated - record in history
    update_data = product_update.model_dump(exclude_unset=True)
    _record_price_change(
        db, db_product, update_data.get('price'), currency=update_data.get('currency')
    )

    # Update only provided fields
    for field, value in update_data.items():
        setattr(db_product, field, value)
    apply_taxonomy(db_product)

    db_product.updated_at = utc_now()
    _commit_or_conflict(db, product_id)
    db.refresh(db_product)

    logger.info(f"Updated supplier product {product_id}")
    return db_product


def _record_price_change(
    db: Session,
    product: supplier_models.SupplierProduct,
    new_price: Optional[Decimal],
    *,
    currency: Optional[str] = None,
) -> None:
    """Add the price-history row for a price that is changing, if it is.

    Shared by ``PUT`` (``update_product``) and the ``POST`` upsert
    (``create_product`` on an existing row), so both write the same row
    (#536). Call it before the new price is set on ``product``. ``None``
    (no price sent) and an unchanged price record nothing.
    """
    if new_price is None:
        return
    old_price = product.price
    # Only record if price actually changed
    if old_price == new_price:
        return
    db.add(
        supplier_models.ProductPriceHistory(
            product_id=product.id,
            price=new_price,
            currency=currency or product.currency or 'EUR',
            source="manual",
            note=f"Price updated from {old_price} to {new_price}",
        )
    )


def _commit_or_conflict(db: Session, product_id: Optional[int]) -> None:
    """Commit a product write, or roll back and raise ``ProductConflict``.

    Product writes accept product_url and external_product_id, and since
    #384 those are unique per supplier (uq_sp_sid_url_noext /
    uq_sp_sid_extid). Moving a product onto another row's URL is the
    caller's mistake, so say so instead of answering 500. ``PUT`` and the
    ``POST`` create/upsert both end here (#536).
    """
    try:
        db.commit()
    except IntegrityError as e:
        logger.warning(
            f"Conflicting write for supplier product {product_id}: {str(e)}"
        )
        db.rollback()
        raise ProductConflict() from e


def link_to_library(
    db: Session, product_id: int, link_data: schemas.SupplierProductLink
) -> supplier_models.SupplierProduct:
    """Link a supplier product to a library item (fermentable, hop, or yeast)"""
    db_product = get_product(db, product_id)

    # Ensure only one library link is provided
    links = [
        link_data.library_fermentable_id,
        link_data.library_hop_id,
        link_data.library_yeast_id
    ]
    non_null_links = [link for link in links if link is not None]

    if len(non_null_links) == 0:
        raise InvalidLibraryLink("At least one library item ID must be provided")

    if len(non_null_links) > 1:
        raise InvalidLibraryLink("Cannot link to multiple library items simultaneously")

    # Update the product with library link
    db_product.library_fermentable_id = link_data.library_fermentable_id
    db_product.library_hop_id = link_data.library_hop_id
    db_product.library_yeast_id = link_data.library_yeast_id
    # A confidence of 0 is a value, not "not given" (#536).
    db_product.match_confidence = (
        100.0 if link_data.match_confidence is None else link_data.match_confidence
    )
    db_product.manually_reviewed = link_data.manually_reviewed
    db_product.match_status = "matched"
    db_product.updated_at = utc_now()

    db.commit()
    db.refresh(db_product)

    logger.info(f"Linked product {product_id} to library item")
    return db_product


def unlink_from_library(db: Session, product_id: int) -> supplier_models.SupplierProduct:
    """Unlink a supplier product from its library item"""
    db_product = get_product(db, product_id)

    # Clear all library links
    db_product.library_fermentable_id = None
    db_product.library_hop_id = None
    db_product.library_yeast_id = None
    db_product.match_confidence = None
    db_product.match_status = "pending"
    db_product.manually_reviewed = False
    db_product.updated_at = utc_now()

    db.commit()
    db.refresh(db_product)

    logger.info(f"Unlinked product {product_id} from library")
    return db_product


def delete_product(
    db: Session,
    product_id: int,
    *,
    delete_price_history: bool = False,
    upload_dir: Optional[Path] = None,
) -> None:
    """Delete a supplier product.

    Price history cannot be scraped again, so a product that has any is
    refused (``ProductHasPriceHistory``) unless ``delete_price_history`` says
    to take it too (#681).

    With ``upload_dir``, the product's stored picture is removed once the
    delete is committed, unless another product still shows it (#706); only
    a file inside ``<upload_dir>/products`` is ever removed.
    """
    db_product = get_product(db, product_id)
    price_records = db.query(supplier_models.ProductPriceHistory).filter(
        supplier_models.ProductPriceHistory.product_id == product_id).count()
    if price_records and not delete_price_history:
        raise ProductHasPriceHistory(db_product.name, price_records)

    product_name = db_product.name
    picture = db_product.image_local_path
    db.delete(db_product)
    db.commit()

    if upload_dir is not None and picture:
        from modules.product_image_store import remove_images_if_unused

        try:
            remove_images_if_unused(db, Path(upload_dir), [picture])
        except Exception as exc:  # the product is gone either way
            logger.warning("Could not remove the picture of product %s: %s", product_id, exc)

    logger.info(
        "Deleted supplier product %s (ID: %s) with %s price records",
        product_name, product_id, price_records)


# --------------------------------------------------------------------------
# Price history and aliases
# --------------------------------------------------------------------------


def price_history(db: Session, product_id: int, *, limit: int = 50) -> List[dict]:
    """Get price history for a supplier product, newest first."""
    # Verify product exists
    get_product(db, product_id)

    # Get price history sorted by recorded_at descending
    history = db.query(supplier_models.ProductPriceHistory).filter(
        supplier_models.ProductPriceHistory.product_id == product_id
    ).order_by(
        supplier_models.ProductPriceHistory.recorded_at.desc()
    ).limit(limit).all()

    return [
        {
            "price": float(h.price) if h.price is not None else None,
            "currency": h.currency,
            "recorded_at": h.recorded_at.isoformat() if h.recorded_at else None,
            "note": h.note,
            "source": h.source,
        }
        for h in history
    ]


def add_price_history(
    db: Session,
    product_id: int,
    *,
    price: Decimal,
    currency: str = "EUR",
    note: Optional[str] = None,
) -> dict:
    """Add a price history record for a supplier product.

    The product's current price and currency become the new ones too.
    """
    # Verify product exists
    db_product = get_product(db, product_id)

    # Create price history record
    price_record = supplier_models.ProductPriceHistory(
        product_id=product_id,
        price=price,
        currency=currency,
        source="manual",
        note=note,
    )
    db.add(price_record)

    # Optionally update the current product price
    db_product.price = price
    db_product.currency = currency
    db_product.updated_at = utc_now()

    db.commit()
    db.refresh(price_record)

    logger.info(
        f"Added price history for product {product_id}: {price} {currency}")
    return {
        "id": price_record.id,
        "price": float(price_record.price) if price_record.price is not None else None,
        "currency": price_record.currency,
        "recorded_at": price_record.recorded_at.isoformat() if price_record.recorded_at else None,
        "note": price_record.note,
        "source": price_record.source,
    }


def add_alias(
    db: Session, product_id: int, alias: str, *, set_as_preferred_label: bool = False
) -> dict:
    """Add an alias to a supplier product's product_data.aliases and optionally set preferred_label."""
    product = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id == product_id
    ).first()
    if not product:
        raise ProductNotFound()

    data = dict(product.product_data or {})
    aliases = list(data.get("aliases", []))
    alias = alias.strip()
    if alias and alias not in aliases:
        aliases.append(alias)
    data["aliases"] = aliases
    if set_as_preferred_label and alias:
        data["preferred_label"] = alias
    product.product_data = data
    product.updated_at = utc_now()
    db.commit()
    db.refresh(product)
    return {"id": product.id, "aliases": aliases, "preferred_label": data.get("preferred_label")}
