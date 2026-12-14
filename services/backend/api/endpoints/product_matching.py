"""API endpoints for product matching"""

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
import Database.Models.Suppliers as supplier_models
from Database.Models.Ingredients.ingredient_library import (
    LibraryFermentable,
    LibraryHop,
    LibraryYeast,
    LibraryMisc
)
from typing import Optional, Tuple
from logger_config import get_logger

from modules.product_matching import best_match as _best_match
from Database.timestamps import utc_now

logger = get_logger(__name__)
router = APIRouter()

# category keyword -> (library model, match_type). The keywords cover both
# English and the Czech/Slovak catalog terms seen in supplier feeds.
_CATEGORY_MODELS = [
    (("malt", "slad"), LibraryFermentable, "fermentable"),
    (("hop", "chmel"), LibraryHop, "hop"),
    (("yeast", "kvasnic"), LibraryYeast, "yeast"),
    (("misc", "spice"), LibraryMisc, "misc"),
]


def _find_best_match(product, db) -> Tuple[Optional[object], float, Optional[str]]:
    """Find the best library match for a supplier product across the relevant
    categories, using alias- and manufacturer-aware scoring."""
    category = (product.category or "").lower()
    overall_match = None
    overall_score = 0.0
    overall_type = None
    for keywords, model, match_type in _CATEGORY_MODELS:
        if category and not any(k in category for k in keywords):
            continue
        candidates = db.query(model).all()
        match, score = _best_match(
            product.name, candidates, getattr(product, "manufacturer", None)
        )
        if match is not None and score > overall_score:
            overall_match, overall_score, overall_type = match, score, match_type
    return overall_match, overall_score, overall_type


@router.post("/suppliers/{supplier_id}/products/{product_id}/match")
def match_product(
    supplier_id: int,
    product_id: int,
    auto_link: bool = Query(
        True, description="Automatically link if confidence > 90%"),
    db: Session = Depends(get_db)
):
    """
    Find matching library items for a supplier product.

    Uses fuzzy string matching to find the best match from the ingredient library.
    """
    # Get product
    product = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id == product_id,
        supplier_models.SupplierProduct.supplier_id == supplier_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Find the best match (alias- and manufacturer-aware; see modules.product_matching)
    best_match, best_score, match_type = _find_best_match(product, db)

    if not best_match or best_score < 60.0:
        return {
            "product_id": product.id,
            "product_name": product.name,
            "matched": False,
            "confidence": best_score,
            "message": "No suitable match found (minimum confidence: 60%)"
        }

    # Auto-link if confidence is high
    if auto_link and best_score >= 90.0:
        # "matched", as a manual link says (#607): the dialog, the catalog's
        # Matched tile and Pending Review all read the status, not the link.
        product.match_status = "matched"
        product.matched_item_type = match_type
        product.matched_item_id = best_match.id
        product.match_confidence = best_score
        product.matched_at = utc_now()
        db.commit()
        db.refresh(product)

        return {
            "product_id": product.id,
            "product_name": product.name,
            "matched": True,
            "auto_linked": True,
            "match_type": match_type,
            "match_id": best_match.id,
            "match_name": best_match.name,
            "confidence": best_score
        }

    # Return match suggestion
    return {
        "product_id": product.id,
        "product_name": product.name,
        "matched": True,
        "auto_linked": False,
        "match_type": match_type,
        "match_id": best_match.id,
        "match_name": best_match.name,
        "confidence": best_score,
        "message": f"Match found but requires manual approval (confidence: {best_score:.1f}%)"
    }


@router.post("/suppliers/{supplier_id}/products/{product_id}/link")
def link_product(
    supplier_id: int,
    product_id: int,
    match_type: str,
    match_id: int,
    confidence: Optional[float] = 100.0,
    db: Session = Depends(get_db)
):
    """
    Manually link a supplier product to a library item.
    """
    # Get product
    product = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id == product_id,
        supplier_models.SupplierProduct.supplier_id == supplier_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Verify the library item exists
    if match_type == 'fermentable':
        item = db.query(LibraryFermentable).filter(
            LibraryFermentable.id == match_id).first()
    elif match_type == 'hop':
        item = db.query(LibraryHop).filter(LibraryHop.id == match_id).first()
    elif match_type == 'yeast':
        item = db.query(LibraryYeast).filter(
            LibraryYeast.id == match_id).first()
    elif match_type == 'misc':
        item = db.query(LibraryMisc).filter(
            LibraryMisc.id == match_id).first()
    else:
        raise HTTPException(
            status_code=400, detail=f"Invalid match type: {match_type}")

    if not item:
        raise HTTPException(
            status_code=404, detail=f"{match_type} with ID {match_id} not found")

    # Link the product
    product.matched_item_type = match_type
    product.matched_item_id = match_id
    product.match_confidence = confidence
    product.matched_at = utc_now()
    product.manually_reviewed = True
    db.commit()
    db.refresh(product)

    return {
        "message": "Product linked successfully",
        "product_id": product.id,
        "product_name": product.name,
        "match_type": match_type,
        "match_id": match_id,
        "match_name": item.name,
        "confidence": confidence
    }


@router.delete("/suppliers/{supplier_id}/products/{product_id}/link")
def unlink_product(
    supplier_id: int,
    product_id: int,
    db: Session = Depends(get_db)
):
    """
    Remove the link between a supplier product and library item.
    """
    product = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.id == product_id,
        supplier_models.SupplierProduct.supplier_id == supplier_id
    ).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.matched_item_type = None
    product.matched_item_id = None
    product.match_confidence = None
    product.matched_at = None
    product.manually_reviewed = False
    db.commit()

    return {"message": "Product unlinked successfully"}


@router.get("/suppliers/{supplier_id}/products/unmatched")
def get_unmatched_products(
    supplier_id: int,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """
    Get unmatched products for a supplier.
    """
    products = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id,
        supplier_models.SupplierProduct.matched_item_id.is_(None)
    ).offset(offset).limit(limit).all()

    return [{
        "id": p.id,
        "name": p.name,
        "category": p.category,
        "manufacturer": p.manufacturer,
        "price": float(p.price) if p.price else None,
        "in_stock": p.in_stock
    } for p in products]


@router.post("/suppliers/{supplier_id}/match-all")
def match_all_products(
    supplier_id: int,
    auto_link_threshold: float = Query(
        90.0,
        ge=0.0,
        le=100.0,
        description=(
            "Confidence, from 0 to 100, at or above which a match is linked "
            "without review. Default 90. Matches from 60 up to this are "
            "counted under needs_review and left unlinked."
        ),
    ),
    db: Session = Depends(get_db)
):
    """
    Attempt to match all unmatched products from a supplier.

    Every product of the supplier with no linked library item is compared
    with the ingredient library. A best match scoring under 60 is no match;
    one scoring at least ``auto_link_threshold`` is linked; anything between
    is counted under ``needs_review`` and left for a person to link.

    **The threshold is a query parameter**, not a body field (#607):
    ``POST /suppliers/3/match-all?auto_link_threshold=85``. The route reads
    no request body, so a threshold sent in one (the frontend used to send
    ``min_confidence``) is ignored and the default of 90 applies. A value
    outside 0-100 is a 422. Below 60 it has no further effect, since a
    match under 60 is never linked. The app's Match All dialog asks for it
    (60-100, default 90) and sends it.

    A linked product's ``match_status`` becomes ``matched``; the others keep
    theirs.

    Returns the counts: ``total``, ``matched`` (``auto_linked`` +
    ``needs_review``), ``auto_linked``, ``needs_review`` and ``no_match``.
    """
    # Get all unmatched products
    products = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id,
        supplier_models.SupplierProduct.matched_item_id.is_(None)
    ).all()

    results = {
        "total": len(products),
        "matched": 0,
        "auto_linked": 0,
        "needs_review": 0,
        "no_match": 0
    }

    for product in products:
        best, score, match_type = _find_best_match(product, db)
        if not best or score < 60.0:
            results["no_match"] += 1
            continue

        results["matched"] += 1
        if score >= auto_link_threshold:
            # "matched", as a manual link says (#607): it stayed "pending".
            product.match_status = "matched"
            product.matched_item_type = match_type
            product.matched_item_id = best.id
            product.match_confidence = score
            product.matched_at = utc_now()
            results["auto_linked"] += 1
        else:
            results["needs_review"] += 1

    db.commit()
    return results
