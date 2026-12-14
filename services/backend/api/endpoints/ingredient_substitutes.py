# api/endpoints/ingredient_substitutes.py
"""
Ingredient Substitution API Endpoints

Provides CRUD operations for managing ingredient substitution groups and entries.
This allows brewers to track equivalent ingredients across different manufacturers.

A thin router (#313): parse the request, call
``modules.ingredient_substitute_service``, map its domain errors to the HTTP
status and detail these routes have always answered with, return.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from database import get_db
from Database.Schemas.ingredient_substitutes import (
    SubstituteGroup,
    SubstituteGroupCreate,
    SubstituteGroupUpdate,
    SubstituteGroupSummary,
    SubstituteEntry,
    SubstituteEntryCreate,
    SubstituteEntryUpdate,
    IngredientTypeEnum,
    BulkSubstituteImport,
)
from modules import ingredient_substitute_service
from modules.ingredient_substitute_service import SubstituteError

router = APIRouter(prefix="/substitutes", tags=["Ingredient Substitutes"])


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #313, plus
# the twin group refused since #630.
_HTTP_STATUS = {
    ingredient_substitute_service.SubstituteGroupNotFound: 404,
    ingredient_substitute_service.SubstituteGroupExists: 409,
    ingredient_substitute_service.SubstituteEntryNotFound: 404,
}


def _http_error(exc: SubstituteError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# =============================================================================
# Substitute Groups
# =============================================================================

@router.get("/groups", response_model=List[SubstituteGroupSummary])
def list_substitute_groups(
    ingredient_type: Optional[IngredientTypeEnum] = None,
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """
    List all substitute groups with summary info.
    Optionally filter by ingredient type or search by name.
    """
    return ingredient_substitute_service.list_groups(
        db, ingredient_type, search, skip, limit
    )


@router.get("/groups/{group_id}", response_model=SubstituteGroup)
def get_substitute_group(group_id: int, db: Session = Depends(get_db)):
    """Get a substitute group with all its entries."""
    try:
        return ingredient_substitute_service.get_group(db, group_id)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.post("/groups", response_model=SubstituteGroup, status_code=201)
def create_substitute_group(
    group_data: SubstituteGroupCreate,
    db: Session = Depends(get_db),
):
    """
    Create a new substitute group, optionally with entries.
    """
    try:
        return ingredient_substitute_service.create_group(db, group_data)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.put("/groups/{group_id}", response_model=SubstituteGroup)
def update_substitute_group(
    group_id: int,
    group_data: SubstituteGroupUpdate,
    db: Session = Depends(get_db),
):
    """Update a substitute group."""
    try:
        return ingredient_substitute_service.update_group(db, group_id, group_data)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.delete("/groups/{group_id}", status_code=204)
def delete_substitute_group(group_id: int, db: Session = Depends(get_db)):
    """Delete a substitute group and all its entries: 204, no body (#233)."""
    try:
        ingredient_substitute_service.delete_group(db, group_id)
    except SubstituteError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Substitute Entries
# =============================================================================

@router.get("/groups/{group_id}/entries", response_model=List[SubstituteEntry])
def list_group_entries(group_id: int, db: Session = Depends(get_db)):
    """List all entries in a substitute group."""
    try:
        return ingredient_substitute_service.list_entries(db, group_id)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.post("/groups/{group_id}/entries", response_model=SubstituteEntry, status_code=201)
def add_entry_to_group(
    group_id: int,
    entry_data: SubstituteEntryCreate,
    db: Session = Depends(get_db),
):
    """Add a new entry to a substitute group."""
    try:
        return ingredient_substitute_service.add_entry(db, group_id, entry_data)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.put("/entries/{entry_id}", response_model=SubstituteEntry)
def update_entry(
    entry_id: int,
    entry_data: SubstituteEntryUpdate,
    db: Session = Depends(get_db),
):
    """Update a substitute entry."""
    try:
        return ingredient_substitute_service.update_entry(db, entry_id, entry_data)
    except SubstituteError as exc:
        raise _http_error(exc)


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, db: Session = Depends(get_db)):
    """Delete a substitute entry: 204, no body (#233)."""
    try:
        ingredient_substitute_service.delete_entry(db, entry_id)
    except SubstituteError as exc:
        raise _http_error(exc)
    return Response(status_code=204)


# =============================================================================
# Utility Endpoints
# =============================================================================

@router.get("/search", response_model=List[SubstituteGroupSummary])
def search_substitutes(
    query: str = Query(..., min_length=2),
    ingredient_type: Optional[IngredientTypeEnum] = None,
    db: Session = Depends(get_db),
):
    """
    Search for substitute groups by name or manufacturer.
    Returns groups that match the search query.
    """
    return ingredient_substitute_service.search_groups(db, query, ingredient_type)


@router.get("/manufacturers", response_model=List[str])
def list_manufacturers(
    ingredient_type: Optional[IngredientTypeEnum] = None,
    db: Session = Depends(get_db),
):
    """Get a list of all unique manufacturers in the active substitute groups."""
    return ingredient_substitute_service.list_manufacturers(db, ingredient_type)


@router.post("/bulk-import", response_model=dict)
def bulk_import_substitutes(
    data: BulkSubstituteImport,
    db: Session = Depends(get_db),
):
    """
    Bulk import substitution groups with entries.
    Useful for importing conversion tables like the Slovak malt substitution table.

    A bulk action: it answers 200 with the counts of what it created, not one
    created row, like ``DELETE /beer-styles/bulk-delete`` (#233).
    """
    created_groups, created_entries = ingredient_substitute_service.bulk_import(
        db, data
    )

    return {
        "message": "Bulk import completed",
        "groups_created": created_groups,
        "entries_created": created_entries,
    }
