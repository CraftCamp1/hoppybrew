"""API endpoints for supplier product management

A thin router (#305): parse the request, call
``modules.supplier_product_service``, map its domain errors to the HTTP status
and detail these routes have always answered with, return.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel as PydanticBaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
import Database.Schemas.supplier_schemas as schemas
from modules import product_goes_with_service, supplier_product_service
from modules.supplier_product_service import SupplierProductError
# The existing tests import these helpers from this module, and patch
# ``requests.post`` through it; the code lives in the service now.
from modules.supplier_product_service import (  # noqa: F401
    libretranslate_base_url as _libretranslate_base_url,
    libretranslate_detect as _libretranslate_detect,
    libretranslate_translate as _libretranslate_translate,
    name_similarity as _name_similarity,
    score_product_match as _score_product_match,
)
import requests  # noqa: F401
from typing import List, Optional
from decimal import Decimal
from logger_config import get_logger

# Looked up on every call and handed to the service as its fetcher, so the
# tests that replace ``safe_get`` on this module still stub the network.
# Product pages go through the polite fetcher (#722): the shop's robots.txt
# and delay, the shared User-Agent. The name stays for those tests.
from Services.Scrapers.page_fetch import polite_page_get as safe_get
from config import settings
from Database.Schemas.strict_input import WriteModel, numeric_column_bound

logger = get_logger(__name__)
router = APIRouter()

# ``product_price_history.price`` and ``supplier_products.price`` are both
# NUMERIC(10, 2). The price-history POST takes its price as a query parameter,
# which no write schema sees, so the column's range is applied there (#417).
_PRICE_LIMIT = Decimal(str(numeric_column_bound(10, 2).le))


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    supplier_product_service.SupplierNotFound: 404,
    supplier_product_service.ProductNotFound: 404,
    supplier_product_service.InvalidProductUrl: 422,
    supplier_product_service.ProductNameUnknown: 422,
    supplier_product_service.ProductUrlNotAllowed: 400,
    supplier_product_service.InvalidLibraryLink: 400,
    supplier_product_service.ProductConflict: 409,
    # A delete that would lose price history without being asked to (#681).
    supplier_product_service.ProductHasPriceHistory: 409,
    supplier_product_service.ImageNotStored: 404,
    supplier_product_service.ProductPageFetchFailed: 502,
}


def _http_error(exc: SupplierProductError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


@router.post("/supplier-products", response_model=schemas.SupplierProduct)
def create_supplier_product(
    product: schemas.SupplierProductCreate,
    db: Session = Depends(get_db)
):
    """Create a new supplier product"""
    try:
        return supplier_product_service.create_product(db, product)
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error creating product: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error creating product")


# The sort and availability values the catalogue takes (#705).
_SORT_PATTERN = "^(" + "|".join(supplier_product_service.PRODUCT_SORT_FIELDS) + ")$"
_AVAILABILITY_PATTERN = "^(" + "|".join(supplier_product_service.AVAILABILITY_FILTERS) + ")$"

# Our own category tree (#711): ``group`` is a top category ("kegging"),
# ``subcategory`` one of its subcategories ("couplers"), ``tag`` a tag
# ("tc-1.5"), repeatable (all must be on the product).
_GROUP_DESCRIPTION = "Our category (kegging, fittings ...): GET /supplier-products/stats lists them"
_SUBCATEGORY_DESCRIPTION = "Our subcategory (couplers, tri-clamp ...)"
_TAG_DESCRIPTION = "A tag (tc-1.5, ball-lock ...); repeat it for products with all of them"


@router.get("/supplier-products", response_model=schemas.SupplierProductListResponse)
def list_supplier_products(
    supplier_id: Optional[int] = Query(None, description="Filter by supplier"),
    category: Optional[str] = Query(
        None, description=(
            "Filter by category family: 'malt', 'Malts' and 'fermentable' are "
            "one (malt, hop, yeast, misc, or any other category as saved)")),
    search: Optional[str] = Query(
        None, description="Search by name/manufacturer/description/aliases"),
    match_status: Optional[str] = Query(
        None, description="Filter by match status (pending, matched, unmatched, manual)"),
    in_stock: Optional[bool] = Query(
        None, description="Filter by stock status"),
    availability: Optional[str] = Query(
        None, pattern=_AVAILABILITY_PATTERN,
        description=(
            "in_stock / out_of_stock (listed by the shop), gone (no longer "
            "listed), listed (in or out of stock)")),
    price_min: Optional[float] = Query(None, description="Lowest price, in the product's currency"),
    price_max: Optional[float] = Query(None, description="Highest price, in the product's currency"),
    unmatched_only: bool = Query(
        False, description="Show only unmatched products"),
    needs_review: bool = Query(
        False, description="Show only products needing manual review"),
    group: Optional[str] = Query(None, max_length=40, description=_GROUP_DESCRIPTION),
    subcategory: Optional[str] = Query(None, max_length=40, description=_SUBCATEGORY_DESCRIPTION),
    tag: Optional[List[str]] = Query(None, description=_TAG_DESCRIPTION),
    sort_by: Optional[str] = Query(
        None, pattern=_SORT_PATTERN,
        description=(
            "name, price (compared in EUR), supplier (its name), category, "
            "section (our category tree's order) or created_at. Empty values "
            "come last. Without it: newest first")),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """One page of supplier products under the filters, with the filtered
    ``total`` (#705: the products page pages through these)."""
    try:
        return supplier_product_service.list_products(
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
            tags=tag,
            sort_by=sort_by,
            sort_order=sort_order,
            skip=skip,
            limit=limit,
        )
    except Exception as e:
        logger.error(f"Error listing supplier products: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Error listing products")


@router.get("/supplier-products/stats")
def supplier_product_stats(
    supplier_id: Optional[int] = Query(None, description="Count one supplier's products only"),
    search: Optional[str] = Query(None, description="Count the tree under this search (#711)"),
    category: Optional[str] = Query(None, description="Count the tree under this category family"),
    match_status: Optional[str] = Query(None, description="Count the tree under this match status"),
    availability: Optional[str] = Query(None, pattern=_AVAILABILITY_PATTERN),
    group: Optional[str] = Query(None, max_length=40, description=_GROUP_DESCRIPTION),
    subcategory: Optional[str] = Query(None, max_length=40, description=_SUBCATEGORY_DESCRIPTION),
    tag: Optional[List[str]] = Query(None, description=_TAG_DESCRIPTION),
    db: Session = Depends(get_db),
):
    """The catalogue's counts (#705): total, per category family, matched,
    in stock, out of stock and gone -- the products page's cards and its
    category filter, without loading every product. ``taxonomy`` (#711) is
    our category tree with counts, and the tags with theirs, under the
    filters asked."""
    return supplier_product_service.product_stats(
        db, supplier_id=supplier_id, search=search, category=category,
        match_status=match_status, availability=availability, group=group, subcategory=subcategory, tags=tag,
    )


@router.get("/supplier-products/grouped")
def list_grouped_supplier_products(
    supplier_id: Optional[int] = Query(None, description="Filter by supplier"),
    category: Optional[str] = Query(None, description="Filter by category family"),
    search: Optional[str] = Query(None, description="Search by name/manufacturer/description/aliases"),
    in_stock: Optional[bool] = Query(None, description="Filter by stock status"),
    availability: Optional[str] = Query(None, pattern=_AVAILABILITY_PATTERN),
    match_status: Optional[str] = Query(None, description="Filter by match status"),
    group: Optional[str] = Query(None, max_length=40, description=_GROUP_DESCRIPTION),
    subcategory: Optional[str] = Query(None, max_length=40, description=_SUBCATEGORY_DESCRIPTION),
    tag: Optional[List[str]] = Query(None, description=_TAG_DESCRIPTION),
    sort_by: Optional[str] = Query(None, pattern=_SORT_PATTERN),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    sections: bool = Query(
        False, description="Keep the groups in our category tree's order first (#711)"),
    skip: int = Query(0, ge=0),
    limit: Optional[int] = Query(
        None, ge=1, le=1000, description="Groups per page; without it, every group"),
    db: Session = Depends(get_db),
):
    """Catalog grouped so each product appears once with its size variants (#134).

    Same-base-name products (differing only by package size) are collapsed into
    one logical product carrying a ``variants`` list. This is a read-time view —
    the underlying per-size rows are unchanged. ``skip``/``limit`` page the
    groups and ``total`` counts them (#705: it stopped at 5,000 rows).
    """
    try:
        return supplier_product_service.list_grouped_products(
            db,
            supplier_id=supplier_id,
            category=category,
            search=search,
            in_stock=in_stock,
            availability=availability,
            match_status=match_status,
            group=group,
            subcategory=subcategory,
            tags=tag,
            sort_by=sort_by,
            sort_order=sort_order,
            sections=sections,
            skip=skip,
            limit=limit,
        )
    except Exception as e:
        logger.error(f"Error grouping supplier products: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Error grouping products")


class ProductFromUrlRequest(WriteModel):
    # Held to their ``supplier_products`` columns, so an overlong value is a
    # 422 before the page is fetched rather than a 500 on PostgreSQL's INSERT
    # after it (#595).
    supplier_id: int
    product_url: str = Field(..., max_length=1000)
    name: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=100)
    price: Optional[float] = None


@router.post("/supplier-products/from-url", response_model=schemas.SupplierProduct)
def create_product_from_url(
    payload: ProductFromUrlRequest, db: Session = Depends(get_db)
):
    """Ingest a single supplier product from its URL (issue #48).

    Unblocks adding equipment/accessory products the scraper missed: fetch the
    page, extract name/image/description/package, and create the SupplierProduct.
    Idempotent on (supplier_id, product_url) — re-posting returns the existing
    row instead of duplicating it.
    """
    try:
        return supplier_product_service.create_product_from_url(
            db, payload, fetch=safe_get
        )
    except SupplierProductError as exc:
        raise _http_error(exc)


# The fetcher the Load Images button builds per shop (#706): the scrape's
# polite fetcher. Looked up on every call, so tests can hand in a fake shop.
image_fetcher_factory = supplier_product_service.polite_image_fetcher


@router.post("/supplier-products/refresh-missing-images")
def refresh_missing_product_images(
    limit: int = Query(10, ge=1, le=25, description="Max products to fetch this call"),
    supplier_id: Optional[int] = Query(None, description="Restrict to one supplier"),
    db: Session = Depends(get_db),
):
    """The Load Images button (#123 fix #2, #706).

    User-triggered and capped: gives up to ``limit`` products a stored
    picture -- reading the product page for one when the product has none --
    through the scrape's polite fetcher and picture store. Returns how many
    were updated and stored and how many still need one, so the UI can call
    again to continue.
    """
    return supplier_product_service.refresh_missing_images(
        db,
        limit=limit,
        supplier_id=supplier_id,
        upload_dir=Path(settings.UPLOAD_DIR),
        fetcher_factory=image_fetcher_factory,
    )


@router.get("/supplier-products/{product_id}/image")
def get_supplier_product_image(
    product_id: int,
    db: Session = Depends(get_db),
):
    """The product's stored picture (#690): a WebP of at most 800 px, kept
    in the uploads volume so it outlives the shop's copy. 404 when none is
    stored; the frontend then shows ``image_url``."""
    try:
        path = supplier_product_service.local_image_file(
            db, product_id, Path(settings.UPLOAD_DIR)
        )
    except SupplierProductError as exc:
        raise _http_error(exc)
    # The file name is the picture's hash, and the frontend asks for it with
    # that hash in the query: a new picture is a new URL.
    return FileResponse(
        path=str(path),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=604800"},
    )


@router.get("/supplier-products/{product_id}", response_model=schemas.SupplierProduct)
def get_supplier_product(
    product_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific supplier product by ID"""
    try:
        return supplier_product_service.get_product(db, product_id)
    except SupplierProductError as exc:
        raise _http_error(exc)


# ── Cross-supplier product matching (issue #36) ─────────────────────────────
# The scoring lives in ``modules.supplier_product_service``.


class ProductComparison(PydanticBaseModel):
    id: int
    name: str
    supplier_id: Optional[int] = None
    manufacturer: Optional[str] = None
    category: Optional[str] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    package_size: Optional[str] = None
    match_score: float
    match_reasons: List[str]


@router.get(
    "/supplier-products/{product_id}/comparisons",
    response_model=List[ProductComparison],
    summary="Find the same product across other suppliers (scored)",
)
def compare_supplier_product(
    product_id: int,
    limit: int = Query(10, ge=1, le=50),
    min_score: float = Query(25.0, ge=0, le=100),
    db: Session = Depends(get_db),
):
    """Server-side cross-supplier matching so the UI need not fetch whole catalogs."""
    try:
        scored = supplier_product_service.compare_product(
            db, product_id, limit=limit, min_score=min_score
        )
    except SupplierProductError as exc:
        raise _http_error(exc)

    return [
        ProductComparison(
            id=c.id,
            name=c.name,
            supplier_id=c.supplier_id,
            manufacturer=c.manufacturer,
            category=c.category,
            price=c.price,
            currency=c.currency,
            package_size=c.package_size,
            match_score=score,
            match_reasons=reasons,
        )
        for score, reasons, c in scored
    ]


# ── What goes with a product (issue #712) ──────────────────────────────────
# The map and the ranking live in ``modules.product_goes_with(_service)``.


class GoesWithProduct(PydanticBaseModel):
    id: int
    name: str
    supplier_id: Optional[int] = None
    manufacturer: Optional[str] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    package_size: Optional[str] = None
    package_unit: Optional[str] = None
    in_stock: Optional[bool] = None
    image_url: Optional[str] = None
    image_local_path: Optional[str] = None
    taxonomy_subcategory: Optional[str] = None
    # One line: why it goes with the product ("Taps the keg · fits Ball lock").
    reason: str
    # "map" (the curated list of what goes with what) or "order" (bought together before).
    source: str


@router.get(
    "/supplier-products/{product_id}/goes-with",
    response_model=List[GoesWithProduct],
    summary="Products that go with this one, each with a reason",
)
def supplier_product_goes_with(
    product_id: int,
    limit: int = Query(product_goes_with_service.DEFAULT_LIMIT, ge=1, le=20),
    db: Session = Depends(get_db),
):
    """About six to eight products a brewer buying this one usually needs
    with it: from a curated map between kinds of product (a keg: coupler, CO2
    regulator, gas and beer line, seals, sanitiser), of the same size or
    system, and from past orders. In stock, the same shop and cheaper first."""
    try:
        picks = product_goes_with_service.goes_with(db, product_id, limit=limit)
    except SupplierProductError as exc:
        raise _http_error(exc)
    return [
        GoesWithProduct(
            id=p.product.id,
            name=p.product.name,
            supplier_id=p.product.supplier_id,
            manufacturer=p.product.manufacturer,
            price=p.product.price,
            currency=p.product.currency,
            package_size=p.product.package_size,
            package_unit=p.product.package_unit,
            in_stock=p.product.in_stock,
            image_url=p.product.image_url,
            image_local_path=p.product.image_local_path,
            taxonomy_subcategory=p.product.taxonomy_subcategory,
            reason=p.reason,
            source=p.source,
        )
        for p in picks
    ]


@router.post("/supplier-products/{product_id}/refresh-details", response_model=schemas.SupplierProduct)
def refresh_supplier_product_details(
    product_id: int,
    force: bool = Query(False, description="Force overwrite extracted fields"),
    translate: bool = Query(False, description="Translate description to target_lang when possible"),
    target_lang: str = Query("en", min_length=2, max_length=8),
    db: Session = Depends(get_db)
):
    """
    Best-effort refresh of missing product fields (image/description/package size)
    by fetching the product URL server-side and extracting common metadata.
    """
    try:
        return supplier_product_service.refresh_details(
            db,
            product_id,
            force=force,
            translate=translate,
            target_lang=target_lang,
            fetch=safe_get,
        )
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error refreshing details for product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to refresh product details")


@router.get("/suppliers/{supplier_id}/products", response_model=List[schemas.SupplierProduct])
def get_supplier_products(
    supplier_id: int,
    category: Optional[str] = Query(None),
    in_stock: Optional[bool] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """Get products for a specific supplier"""
    return supplier_product_service.products_for_supplier(
        db, supplier_id, category=category, in_stock=in_stock, limit=limit
    )


@router.put("/supplier-products/{product_id}", response_model=schemas.SupplierProduct)
def update_supplier_product(
    product_id: int,
    product_update: schemas.SupplierProductUpdate,
    db: Session = Depends(get_db)
):
    """Update a supplier product (e.g., link to library item, update stock)"""
    try:
        return supplier_product_service.update_product(db, product_id, product_update)
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error updating product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error updating product")


@router.post("/supplier-products/{product_id}/link", response_model=schemas.SupplierProduct)
def link_product_to_library(
    product_id: int,
    link_data: schemas.SupplierProductLink,
    db: Session = Depends(get_db)
):
    """Link a supplier product to a library item (fermentable, hop, or yeast)"""
    try:
        return supplier_product_service.link_to_library(db, product_id, link_data)
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error linking product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error linking product")


@router.delete("/supplier-products/{product_id}/link", response_model=schemas.SupplierProduct)
def unlink_product_from_library(
    product_id: int,
    db: Session = Depends(get_db)
):
    """Unlink a supplier product from its library item"""
    try:
        return supplier_product_service.unlink_from_library(db, product_id)
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error unlinking product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error unlinking product")


@router.delete("/supplier-products/{product_id}", status_code=204)
def delete_supplier_product(
    product_id: int,
    delete_price_history: bool = Query(
        False,
        description=(
            "Also delete the product's price history. Without it a product "
            "with price records is a 409 (#681)."
        ),
    ),
    db: Session = Depends(get_db)
):
    """Delete a supplier product"""
    try:
        supplier_product_service.delete_product(
            db, product_id, delete_price_history=delete_price_history,
            upload_dir=Path(settings.UPLOAD_DIR))
        return None
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error deleting product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error deleting product")


@router.get("/supplier-products/{product_id}/price-history")
def get_product_price_history(
    product_id: int,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """Get price history for a supplier product"""
    try:
        return supplier_product_service.price_history(db, product_id, limit=limit)
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(
            f"Error fetching price history for product {product_id}: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Error fetching price history")


@router.post("/supplier-products/{product_id}/price-history")
def add_product_price_history(
    product_id: int,
    price: Decimal = Query(..., ge=-_PRICE_LIMIT, le=_PRICE_LIMIT),
    currency: str = Query("EUR", max_length=3),
    note: Optional[str] = Query(None, max_length=255),
    db: Session = Depends(get_db)
):
    """Add a price history record for a supplier product.

    The three query parameters are bounded by the columns they are stored in
    (NUMERIC(10, 2), VARCHAR(3), VARCHAR(255)). PostgreSQL refuses a value that
    does not fit rather than clipping it, and that used to surface as a 500.
    """
    try:
        return supplier_product_service.add_price_history(
            db, product_id, price=price, currency=currency, note=note
        )
    except SupplierProductError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(
            f"Error adding price history for product {product_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error adding price history")


class AddAliasRequest(WriteModel):
    alias: str
    set_as_preferred_label: bool = False


@router.post("/supplier-products/{product_id}/add-alias")
def add_alias(
    product_id: int,
    body: AddAliasRequest,
    db: Session = Depends(get_db),
):
    """Add an alias to a supplier product's product_data.aliases and optionally set preferred_label."""
    try:
        return supplier_product_service.add_alias(
            db,
            product_id,
            body.alias,
            set_as_preferred_label=body.set_as_preferred_label,
        )
    except SupplierProductError as exc:
        raise _http_error(exc)
