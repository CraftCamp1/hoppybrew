# api/endpoints/ingredient_library.py
"""
API endpoints for Ingredient Library (Master Catalog)
Manages suppliers, fermentables, hops, yeasts, miscs, and price history

A thin router (#305) for everything but the suppliers: parse the request, call
``modules.ingredient_library_service``, map its domain errors to the HTTP
status and detail these routes have always answered with, return. The five
``/library/suppliers`` routes are plain CRUD and still hold their own queries.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from modules import ingredient_library_service
from modules.ingredient_library_service import IngredientLibraryError
from modules.pagination import PaginationParams, paginate
from Database.Models.Ingredients.ingredient_library import (
    Supplier as SupplierModel,
)
from Database.Schemas.ingredient_library import (
    # Supplier schemas
    Supplier, SupplierCreate, SupplierUpdate,
    # Price history schemas
    PriceHistory, PriceHistoryCreate,
    # Fermentable schemas
    LibraryFermentable, LibraryFermentableCreate, LibraryFermentableUpdate,
    # Hop schemas
    LibraryHop, LibraryHopCreate, LibraryHopUpdate,
    # Yeast schemas
    LibraryYeast, LibraryYeastCreate, LibraryYeastUpdate,
    # Misc schemas
    LibraryMisc, LibraryMiscCreate, LibraryMiscUpdate,
)

# The prefix is "/library" and main.py adds "/api", so the URL is still
# /api/library/... -- the one the app has always called (#378). It used to be
# spelled "/api/library" here, which only resolved to that URL through the
# root mount of the API router; under the /api mount it was /api/api/library.
# Dropping the root mount without this change would have taken the ingredient
# library pages down.
router = APIRouter(
    prefix="/library",
    tags=["Ingredient Library"],
)


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    ingredient_library_service.FermentableNotFound: 404,
    ingredient_library_service.HopNotFound: 404,
    ingredient_library_service.YeastNotFound: 404,
    ingredient_library_service.MiscNotFound: 404,
    # PriceHistoryCreate refuses an unknown type first (#611); this is the
    # service's own guard answering the same status.
    ingredient_library_service.UnknownIngredientType: 422,
}


def _http_error(exc: IngredientLibraryError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# =============================================================================
# Supplier Endpoints
# =============================================================================

@router.get("/suppliers", response_model=List[Supplier])
def get_suppliers(
    response: Response,
    active_only: bool = Query(
        True, description="Only return active suppliers"),
    search: Optional[str] = Query(None, description="Search by name"),
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Get all suppliers

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all suppliers (unchanged legacy behaviour).
    """
    query = db.query(SupplierModel)

    if active_only:
        query = query.filter(SupplierModel.is_active.is_(True))

    if search:
        query = query.filter(SupplierModel.name.ilike(f"%{search}%"))

    return paginate(query.order_by(SupplierModel.name), response, pagination)


@router.get("/suppliers/{supplier_id}", response_model=Supplier)
def get_supplier(supplier_id: int, db: Session = Depends(get_db)):
    """Get a specific supplier by ID"""
    supplier = db.query(SupplierModel).filter(
        SupplierModel.id == supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return supplier


@router.post("/suppliers", response_model=Supplier, status_code=201)
def create_supplier(supplier: SupplierCreate, db: Session = Depends(get_db)):
    """Create a new supplier"""
    db_supplier = SupplierModel(**supplier.model_dump())
    db.add(db_supplier)
    db.commit()
    db.refresh(db_supplier)
    return db_supplier


@router.put("/suppliers/{supplier_id}", response_model=Supplier)
def update_supplier(
    supplier_id: int,
    supplier: SupplierUpdate,
    db: Session = Depends(get_db),
):
    """Update a supplier"""
    db_supplier = db.query(SupplierModel).filter(
        SupplierModel.id == supplier_id).first()
    if not db_supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    update_data = supplier.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_supplier, key, value)

    db.commit()
    db.refresh(db_supplier)
    return db_supplier


@router.delete("/suppliers/{supplier_id}", status_code=204)
def delete_supplier(supplier_id: int, db: Session = Depends(get_db)):
    """Delete a supplier (soft delete - sets is_active to False).

    204, no body (#233)."""
    db_supplier = db.query(SupplierModel).filter(
        SupplierModel.id == supplier_id).first()
    if not db_supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    db_supplier.is_active = False
    db.commit()
    return Response(status_code=204)


# =============================================================================
# Price History Endpoints
# =============================================================================

@router.get("/price-history", response_model=List[PriceHistory])
def get_price_history(
    ingredient_type: Optional[str] = Query(
        None, description="Filter by type: fermentable, hop, yeast, misc"),
    ingredient_id: Optional[int] = Query(
        None, description="Filter by ingredient ID"),
    supplier_id: Optional[int] = Query(
        None, description="Filter by supplier ID"),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """Get price history records"""
    return ingredient_library_service.list_price_history(
        db,
        ingredient_type=ingredient_type,
        ingredient_id=ingredient_id,
        supplier_id=supplier_id,
        limit=limit,
    )


@router.post("/price-history", response_model=PriceHistory, status_code=201)
def record_price(price: PriceHistoryCreate, db: Session = Depends(get_db)):
    """Record a new price for an ingredient

    ``ingredient_type`` is fermentable, hop, yeast or misc; anything else is a
    422 and nothing is written (#611).
    """
    try:
        return ingredient_library_service.record_price(db, price)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


# =============================================================================
# Library Fermentable Endpoints
# =============================================================================

@router.get("/fermentables", response_model=List[LibraryFermentable])
def get_library_fermentables(
    active_only: bool = Query(True),
    search: Optional[str] = Query(None, description="Search by name"),
    type: Optional[str] = Query(
        None, description="Filter by type: grain, sugar, extract, adjunct"),
    category: Optional[str] = Query(
        None, description="Filter by category: base malt, specialty, roasted"),
    origin: Optional[str] = Query(
        None, description="Filter by origin/country"),
    manufacturer: Optional[str] = Query(
        None, description="Filter by manufacturer"),
    supplier_id: Optional[int] = Query(
        None, description="Filter by supplier ID"),
    min_color_ebc: Optional[float] = Query(
        None, description="Minimum color EBC"),
    max_color_ebc: Optional[float] = Query(
        None, description="Maximum color EBC"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get all library fermentables with filtering"""
    return ingredient_library_service.list_fermentables(
        db,
        active_only=active_only,
        search=search,
        type=type,
        category=category,
        origin=origin,
        manufacturer=manufacturer,
        supplier_id=supplier_id,
        min_color_ebc=min_color_ebc,
        max_color_ebc=max_color_ebc,
        limit=limit,
        offset=offset,
    )


@router.get("/fermentables/{fermentable_id}", response_model=LibraryFermentable)
def get_library_fermentable(fermentable_id: int, db: Session = Depends(get_db)):
    """Get a specific library fermentable by ID"""
    try:
        return ingredient_library_service.get_fermentable(db, fermentable_id)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.post("/fermentables", response_model=LibraryFermentable, status_code=201)
def create_library_fermentable(
    fermentable: LibraryFermentableCreate,
    db: Session = Depends(get_db),
):
    """Create a new library fermentable"""
    return ingredient_library_service.create_fermentable(db, fermentable)


@router.put("/fermentables/{fermentable_id}", response_model=LibraryFermentable)
def update_library_fermentable(
    fermentable_id: int,
    fermentable: LibraryFermentableUpdate,
    db: Session = Depends(get_db),
):
    """Update a library fermentable"""
    try:
        return ingredient_library_service.update_fermentable(
            db, fermentable_id, fermentable)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.delete("/fermentables/{fermentable_id}", status_code=204)
def delete_library_fermentable(
    fermentable_id: int,
    hard_delete: bool = Query(
        False, description="Permanently delete instead of soft delete"),
    db: Session = Depends(get_db),
):
    """Delete a library fermentable: retired (``is_active`` false) unless
    ``hard_delete``. 204, no body (#233)."""
    try:
        ingredient_library_service.delete_fermentable(
            db, fermentable_id, hard_delete)
    except IngredientLibraryError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Library Hop Endpoints
# =============================================================================

@router.get("/hops", response_model=List[LibraryHop])
def get_library_hops(
    active_only: bool = Query(True),
    search: Optional[str] = Query(None),
    type: Optional[str] = Query(
        None, description="bittering, aroma, dual-purpose"),
    form: Optional[str] = Query(
        None, description="pellet, leaf, plug, extract"),
    origin: Optional[str] = Query(None),
    min_alpha: Optional[float] = Query(None),
    max_alpha: Optional[float] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get all library hops with filtering"""
    return ingredient_library_service.list_hops(
        db,
        active_only=active_only,
        search=search,
        type=type,
        form=form,
        origin=origin,
        min_alpha=min_alpha,
        max_alpha=max_alpha,
        limit=limit,
        offset=offset,
    )


@router.get("/hops/{hop_id}", response_model=LibraryHop)
def get_library_hop(hop_id: int, db: Session = Depends(get_db)):
    """Get a specific library hop by ID"""
    try:
        return ingredient_library_service.get_hop(db, hop_id)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.post("/hops", response_model=LibraryHop, status_code=201)
def create_library_hop(hop: LibraryHopCreate, db: Session = Depends(get_db)):
    """Create a new library hop"""
    return ingredient_library_service.create_hop(db, hop)


@router.put("/hops/{hop_id}", response_model=LibraryHop)
def update_library_hop(
    hop_id: int,
    hop: LibraryHopUpdate,
    db: Session = Depends(get_db),
):
    """Update a library hop"""
    try:
        return ingredient_library_service.update_hop(db, hop_id, hop)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.delete("/hops/{hop_id}", status_code=204)
def delete_library_hop(
    hop_id: int,
    hard_delete: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Delete a library hop: retired (``is_active`` false) unless
    ``hard_delete``. 204, no body (#233)."""
    try:
        ingredient_library_service.delete_hop(db, hop_id, hard_delete)
    except IngredientLibraryError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Library Yeast Endpoints
# =============================================================================

@router.get("/yeasts", response_model=List[LibraryYeast])
def get_library_yeasts(
    active_only: bool = Query(True),
    search: Optional[str] = Query(None),
    type: Optional[str] = Query(None, description="ale, lager, wild, hybrid"),
    form: Optional[str] = Query(None, description="dry, liquid"),
    laboratory: Optional[str] = Query(None),
    flocculation: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get all library yeasts with filtering"""
    return ingredient_library_service.list_yeasts(
        db,
        active_only=active_only,
        search=search,
        type=type,
        form=form,
        laboratory=laboratory,
        flocculation=flocculation,
        limit=limit,
        offset=offset,
    )


@router.get("/yeasts/{yeast_id}", response_model=LibraryYeast)
def get_library_yeast(yeast_id: int, db: Session = Depends(get_db)):
    """Get a specific library yeast by ID"""
    try:
        return ingredient_library_service.get_yeast(db, yeast_id)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.post("/yeasts", response_model=LibraryYeast, status_code=201)
def create_library_yeast(yeast: LibraryYeastCreate, db: Session = Depends(get_db)):
    """Create a new library yeast"""
    return ingredient_library_service.create_yeast(db, yeast)


@router.put("/yeasts/{yeast_id}", response_model=LibraryYeast)
def update_library_yeast(
    yeast_id: int,
    yeast: LibraryYeastUpdate,
    db: Session = Depends(get_db),
):
    """Update a library yeast"""
    try:
        return ingredient_library_service.update_yeast(db, yeast_id, yeast)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.delete("/yeasts/{yeast_id}", status_code=204)
def delete_library_yeast(
    yeast_id: int,
    hard_delete: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Delete a library yeast: retired (``is_active`` false) unless
    ``hard_delete``. 204, no body (#233)."""
    try:
        ingredient_library_service.delete_yeast(db, yeast_id, hard_delete)
    except IngredientLibraryError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Library Misc Endpoints
# =============================================================================

@router.get("/miscs", response_model=List[LibraryMisc])
def get_library_miscs(
    active_only: bool = Query(True),
    search: Optional[str] = Query(None),
    type: Optional[str] = Query(
        None, description="spice, fining, water agent, herb, flavor, other"),
    use: Optional[str] = Query(
        None, description="boil, mash, primary, secondary, bottling"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get all library miscs with filtering"""
    return ingredient_library_service.list_miscs(
        db,
        active_only=active_only,
        search=search,
        type=type,
        use=use,
        limit=limit,
        offset=offset,
    )


@router.get("/miscs/{misc_id}", response_model=LibraryMisc)
def get_library_misc(misc_id: int, db: Session = Depends(get_db)):
    """Get a specific library misc by ID"""
    try:
        return ingredient_library_service.get_misc(db, misc_id)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.post("/miscs", response_model=LibraryMisc, status_code=201)
def create_library_misc(misc: LibraryMiscCreate, db: Session = Depends(get_db)):
    """Create a new library misc"""
    return ingredient_library_service.create_misc(db, misc)


@router.put("/miscs/{misc_id}", response_model=LibraryMisc)
def update_library_misc(
    misc_id: int,
    misc: LibraryMiscUpdate,
    db: Session = Depends(get_db),
):
    """Update a library misc"""
    try:
        return ingredient_library_service.update_misc(db, misc_id, misc)
    except IngredientLibraryError as exc:
        raise _http_error(exc)


@router.delete("/miscs/{misc_id}", status_code=204)
def delete_library_misc(
    misc_id: int,
    hard_delete: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Delete a library misc: retired (``is_active`` false) unless
    ``hard_delete``. 204, no body (#233)."""
    try:
        ingredient_library_service.delete_misc(db, misc_id, hard_delete)
    except IngredientLibraryError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Aggregate Search Endpoint
# =============================================================================

@router.get("/search")
def search_all_ingredients(
    q: str = Query(..., min_length=2, description="Search query"),
    types: Optional[str] = Query(
        None,
        description=(
            "Comma-separated types: fermentable,hop,yeast,misc "
            "(spaces around the commas are ignored)"
        ),
    ),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Search across all ingredient types.
    Returns results grouped by type.
    """
    return ingredient_library_service.search_all(db, q, types, limit)
