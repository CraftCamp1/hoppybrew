# api/endpoints/beer_styles.py
#
# A thin router (#305): parse the request, call ``modules.beer_style_service``,
# map its domain errors to the HTTP status and detail these routes have always
# answered with, return. A failing write still goes through
# ``raise_for_db_write`` exactly where it did before.

from fastapi import APIRouter, HTTPException, Depends, Query, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Schemas as schemas
from typing import List, Optional
from modules import beer_style_service
from modules.beer_style_service import BeerStyleError
from modules.pagination import PaginationParams, paginate
# ``test_style_match_confidence.py`` imports these two from this module; the
# scoring itself lives in ``modules.style_matching``.
from modules.style_matching import (  # noqa: F401
    param_specificity as _param_specificity,
    confidence_and_rating as _confidence_and_rating,
)

router = APIRouter()


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    beer_style_service.GuidelineSourceNotFound: 404,
    beer_style_service.StyleCategoryNotFound: 404,
    beer_style_service.BeerStyleNotFound: 404,
    beer_style_service.StandardStyleReadOnly: 403,
    beer_style_service.InvalidFactCheckStatus: 422,
    beer_style_service.CustomFlagReadOnly: 422,
}


def _http_error(exc: BeerStyleError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# ============================================================================
# Style Guideline Sources Endpoints
# ============================================================================


@router.get(
    "/style-guideline-sources",
    response_model=List[schemas.StyleGuidelineSource],
    summary="List all style guideline sources",
    response_description="A list of style guideline sources (BJCP, BA, etc.)",
)
def get_style_guideline_sources(
    response: Response,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Get all style guideline sources, optionally filtered by active status.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all sources (unchanged legacy behaviour).
    """
    query = beer_style_service.guideline_source_query(db, is_active)
    return paginate(query, response, pagination)


@router.get(
    "/style-guideline-sources/{source_id}",
    response_model=schemas.StyleGuidelineSource,
    summary="Get a specific style guideline source",
)
def get_style_guideline_source(source_id: int, db: Session = Depends(get_db)):
    """Get details of a specific style guideline source."""
    try:
        return beer_style_service.get_guideline_source(db, source_id)
    except BeerStyleError as exc:
        raise _http_error(exc)


@router.post(
    "/style-guideline-sources",
    response_model=schemas.StyleGuidelineSource,
    status_code=201,
    summary="Create a new style guideline source",
)
def create_style_guideline_source(
    source: schemas.StyleGuidelineSourceCreate, db: Session = Depends(get_db)
):
    """Create a new style guideline source."""
    try:
        return beer_style_service.create_guideline_source(db, source)
    except Exception as e:
        raise_for_db_write(e, db)


@router.put(
    "/style-guideline-sources/{source_id}",
    response_model=schemas.StyleGuidelineSource,
    summary="Update a style guideline source",
)
def update_style_guideline_source(
    source_id: int,
    source: schemas.StyleGuidelineSourceUpdate,
    db: Session = Depends(get_db),
):
    """Update an existing style guideline source."""
    try:
        return beer_style_service.update_guideline_source(db, source_id, source)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


@router.delete(
    "/style-guideline-sources/{source_id}",
    status_code=204,
    summary="Delete a style guideline source",
)
def delete_style_guideline_source(source_id: int, db: Session = Depends(get_db)):
    """Delete a style guideline source. Answers 204 with no body (#233)."""
    try:
        beer_style_service.delete_guideline_source(db, source_id)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


# ============================================================================
# Style Suggestions
# ============================================================================


@router.get(
    "/beer-styles/suggest",
    response_model=List[schemas.BeerStyleMatch],
    summary="Suggest closest matching styles for given vitals",
)
def suggest_styles(
    og: Optional[float] = Query(None, description="Original gravity"),
    fg: Optional[float] = Query(None, description="Final gravity"),
    abv: Optional[float] = Query(None, description="ABV % (e.g., 5.5)"),
    ibu: Optional[float] = Query(None, description="IBU"),
    srm: Optional[float] = Query(None, description="SRM color"),
    guideline_source_id: Optional[int] = None,
    beverage_type: Optional[schemas.BeverageTypeName] = Query(
        None, description="Only styles of this beverage type (beer, cider)"
    ),
    limit: int = 10,
    db: Session = Depends(get_db),
):
    """
    Return the closest beer styles based on provided vitals.
    Lower score = closer match. Any subset of vitals may be provided.
    """
    return beer_style_service.suggest_styles(
        db,
        og=og,
        fg=fg,
        abv=abv,
        ibu=ibu,
        srm=srm,
        guideline_source_id=guideline_source_id,
        beverage_type=beverage_type,
        limit=limit,
    )


@router.get(
    "/beer-styles/match-detailed",
    summary="Get detailed percentage-based style matches for recipe",
    description="Returns styles with detailed parameter-by-parameter match percentages"
)
def get_detailed_style_matches(
    og: Optional[float] = Query(
        None, description="Original gravity (e.g., 1.063)"),
    fg: Optional[float] = Query(
        None, description="Final gravity (e.g., 1.014)"),
    abv: Optional[float] = Query(None, description="ABV % (e.g., 6.4)"),
    ibu: Optional[float] = Query(None, description="IBU (e.g., 55)"),
    ebc: Optional[float] = Query(None, description="Color in EBC (e.g., 14)"),
    srm: Optional[float] = Query(
        None, description="Color in SRM (alternative to EBC)"),
    guideline_source_id: Optional[int] = None,
    style_id: Optional[int] = Query(
        None, description="Specific style ID to match against"),
    declared_style_id: Optional[int] = Query(
        None,
        description="The recipe's own declared style. Flagged 'is_declared' and "
        "always included in the response even if it ranks outside the top N, so "
        "the UI can always show how the recipe compares to its intended style.",
    ),
    character_signals: Optional[str] = Query(
        None,
        description="Comma-separated distinctive character traits detected in the "
        "recipe's ingredients (e.g. 'sour,roast,smoke'). Vitals can't capture "
        "these, so they cross-check the numeric match: a style that contradicts "
        "the recipe's character (a clean style for a sour beer) is demoted, and a "
        "matching one nudged up. Only affects scoring when provided.",
    ),
    beverage_type: Optional[schemas.BeverageTypeName] = Query(
        None,
        description="Match only against styles of this beverage type (beer, "
        "cider): a cider is not a close match for a beer style that happens "
        "to share its strength.",
    ),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """
    Calculate detailed match percentages for recipe parameters against beer styles.

    The scoring is ``beer_style_service.detailed_style_matches``.
    """
    return beer_style_service.detailed_style_matches(
        db,
        og=og,
        fg=fg,
        abv=abv,
        ibu=ibu,
        ebc=ebc,
        srm=srm,
        guideline_source_id=guideline_source_id,
        style_id=style_id,
        declared_style_id=declared_style_id,
        character_signals=character_signals,
        beverage_type=beverage_type,
        limit=limit,
    )


# ============================================================================
# Style Categories Endpoints
# ============================================================================


@router.get(
    "/style-categories",
    response_model=List[schemas.StyleCategory],
    summary="List all style categories",
)
def get_style_categories(
    response: Response,
    guideline_source_id: Optional[int] = None,
    parent_category_id: Optional[int] = None,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Get all style categories, optionally filtered by guideline source or parent category.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all categories (unchanged legacy behaviour).
    """
    query = beer_style_service.category_query(
        db, guideline_source_id, parent_category_id
    )
    return paginate(query, response, pagination)


@router.get(
    "/style-categories/{category_id}",
    response_model=schemas.StyleCategory,
    summary="Get a specific style category",
)
def get_style_category(category_id: int, db: Session = Depends(get_db)):
    """Get details of a specific style category."""
    try:
        return beer_style_service.get_category(db, category_id)
    except BeerStyleError as exc:
        raise _http_error(exc)


@router.post(
    "/style-categories",
    response_model=schemas.StyleCategory,
    status_code=201,
    summary="Create a new style category",
)
def create_style_category(
    category: schemas.StyleCategoryCreate, db: Session = Depends(get_db)
):
    """Create a new style category."""
    try:
        return beer_style_service.create_category(db, category)
    except Exception as e:
        raise_for_db_write(e, db)


@router.put(
    "/style-categories/{category_id}",
    response_model=schemas.StyleCategory,
    summary="Update a style category",
)
def update_style_category(
    category_id: int,
    category: schemas.StyleCategoryUpdate,
    db: Session = Depends(get_db),
):
    """Update an existing style category."""
    try:
        return beer_style_service.update_category(db, category_id, category)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


@router.delete(
    "/style-categories/{category_id}",
    status_code=204,
    summary="Delete a style category",
)
def delete_style_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a style category. Answers 204 with no body (#233)."""
    try:
        beer_style_service.delete_category(db, category_id)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


# ============================================================================
# Beer Styles Endpoints
# ============================================================================


@router.get(
    "/beer-styles",
    response_model=List[schemas.BeerStyle],
    summary="List all beer styles with filtering",
    response_description="A collection of beer styles with optional filters",
)
def get_beer_styles(
    guideline_source_id: Optional[int] = Query(
        None, description="Filter by guideline source"
    ),
    category_id: Optional[int] = Query(None, description="Filter by category"),
    is_custom: Optional[bool] = Query(
        None, description="Filter by custom/standard styles"
    ),
    beverage_type: Optional[schemas.BeverageTypeName] = Query(
        None, description="Only styles of this beverage type (beer, cider)"
    ),
    limit: int = Query(100, ge=1, le=1000,
                       description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    db: Session = Depends(get_db),
):
    """Get all beer styles with optional filtering."""
    return beer_style_service.list_beer_styles(
        db,
        guideline_source_id=guideline_source_id,
        category_id=category_id,
        is_custom=is_custom,
        beverage_type=beverage_type,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/beer-styles/search",
    response_model=List[schemas.BeerStyle],
    summary="Search beer styles",
    response_description="Beer styles matching search criteria",
)
def search_beer_styles(
    query: Optional[str] = Query(
        None, description="Search in name, description, or examples"
    ),
    guideline_source_id: Optional[int] = Query(
        None, description="Filter by guideline source"
    ),
    category_id: Optional[int] = Query(None, description="Filter by category"),
    abv_min: Optional[float] = Query(None, description="Minimum ABV"),
    abv_max: Optional[float] = Query(None, description="Maximum ABV"),
    ibu_min: Optional[int] = Query(None, description="Minimum IBU"),
    ibu_max: Optional[int] = Query(None, description="Maximum IBU"),
    color_min_srm: Optional[float] = Query(
        None, description="Minimum color (SRM)"),
    color_max_srm: Optional[float] = Query(
        None, description="Maximum color (SRM)"),
    is_custom: Optional[bool] = Query(
        None, description="Filter by custom/standard styles"
    ),
    limit: int = Query(100, ge=1, le=1000,
                       description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    db: Session = Depends(get_db),
):
    """Search beer styles by various criteria."""
    return beer_style_service.search_beer_styles(
        db,
        query=query,
        guideline_source_id=guideline_source_id,
        category_id=category_id,
        abv_min=abv_min,
        abv_max=abv_max,
        ibu_min=ibu_min,
        ibu_max=ibu_max,
        color_min_srm=color_min_srm,
        color_max_srm=color_max_srm,
        is_custom=is_custom,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/beer-styles/{style_id}",
    response_model=schemas.BeerStyle,
    summary="Get a specific beer style",
)
def get_beer_style(style_id: int, db: Session = Depends(get_db)):
    """Get details of a specific beer style."""
    try:
        return beer_style_service.get_beer_style(db, style_id)
    except BeerStyleError as exc:
        raise _http_error(exc)


@router.post(
    "/beer-styles",
    response_model=schemas.BeerStyle,
    status_code=201,
    summary="Create a new beer style (custom)",
)
def create_beer_style(
    style: schemas.BeerStyleCreate, db: Session = Depends(get_db)
):
    """Create a new custom beer style."""
    try:
        return beer_style_service.create_beer_style(db, style)
    except Exception as e:
        raise_for_db_write(e, db)


@router.put(
    "/beer-styles/{style_id}",
    response_model=schemas.BeerStyle,
    summary="Update a beer style",
)
def update_beer_style(
    style_id: int, style: schemas.BeerStyleUpdate, db: Session = Depends(get_db)
):
    """Update an existing beer style. Only custom styles can be updated."""
    try:
        return beer_style_service.update_beer_style(db, style_id, style)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


@router.patch(
    "/beer-styles/{style_id}/fact-check",
    response_model=schemas.BeerStyle,
    summary="Set a beer style's fact-check / verification status",
)
def set_fact_check_status(
    style_id: int,
    update: schemas.FactCheckUpdate,
    db: Session = Depends(get_db),
):
    """Mark a style draft/verified/disputed for provenance trust (issue #45)."""
    try:
        return beer_style_service.set_fact_check_status(db, style_id, update)
    except BeerStyleError as exc:
        raise _http_error(exc)


@router.delete(
    "/beer-styles/bulk-delete",
    summary="Delete a guideline source's unused standard beer styles",
)
def bulk_delete_beer_styles(
    guideline_source_id: int = Query(..., description="Guideline source ID"),
    db: Session = Depends(get_db),
):
    """Delete the standard beer styles of a guideline source.

    Custom styles, and styles a recipe uses, are kept and counted:
    ``skipped_custom`` and ``skipped_in_use``, with their sum in ``skipped``.
    Those counts are the answer, so this bulk action stays 200 with a body
    where a single delete answers 204 (#233).
    """
    try:
        return beer_style_service.bulk_delete_beer_styles(db, guideline_source_id)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


@router.delete(
    "/beer-styles/{style_id}", status_code=204, summary="Delete a beer style"
)
def delete_beer_style(style_id: int, db: Session = Depends(get_db)):
    """Delete a beer style. Only custom styles can be deleted.

    Answers 204 with no body (#233).
    """
    try:
        beer_style_service.delete_beer_style(db, style_id)
    except BeerStyleError as exc:
        raise _http_error(exc)
    except Exception as e:
        raise_for_db_write(e, db)


# ============================================================================
# Bulk Import Endpoints
# ============================================================================


@router.post(
    "/beer-styles/bulk-import",
    response_model=schemas.BeerStyleBulkImportResult,
    summary="Bulk import beer styles from scraped data",
)
def bulk_import_beer_styles(
    request: schemas.BeerStyleBulkImportRequest, db: Session = Depends(get_db)
):
    """
    Import beer styles in bulk from scraped data (JSON format).

    Supports data from:
    - BJCP (Beer Judge Certification Program)
    - Brewers Association
    - World Beer Cup

    The endpoint will:
    1. Create or find the guideline source
    2. Import all styles, updating existing ones by name if found

    Styles are matched on (source, name) and updated in place, so a style's
    id - which recipes point at and which is its URL - never moves. Only the
    fields an item actually carries are written, so importing a file of names
    and numbers cannot blank the text on a style that already has some.
    Custom styles are never overwritten by an import.
    """
    try:
        return beer_style_service.bulk_import_beer_styles(db, request)
    except Exception as e:
        raise_for_db_write(e, db)
