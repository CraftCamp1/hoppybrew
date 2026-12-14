"""
API endpoints for yeast management features:
- Yeast strain database
- Viability calculator
- Harvesting logs
- Generation tracking

A thin router (#313): parse the request, call
``modules.yeast_management_service``, map its domain errors to the HTTP
status and detail these routes have always answered with, return. A failed
write still goes through ``raise_for_db_write`` here, which rolls back.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, Response
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
import Database.Schemas as schemas
from modules import yeast_management_service
from modules.yeast_management_service import YeastManagementError
from utils.yeast_viability import YeastViabilityCalculator
from utils.http_errors import raise_for_db_write
from api.deprecated_paths import add_deprecated_aliases

router = APIRouter()


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #313, plus
# the parent of another strain refused since #630.
_HTTP_STATUS = {
    yeast_management_service.YeastStrainNotFound: 404,
    yeast_management_service.YeastHarvestNotFound: 404,
    yeast_management_service.ParentHarvestNotFound: 404,
    yeast_management_service.ParentHarvestOtherStrain: 422,
    yeast_management_service.InventoryYeastNotFound: 404,
}


def _http_error(exc: YeastManagementError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# ========== Yeast Strain Endpoints ==========


@router.get("/yeast-strains", response_model=List[schemas.YeastStrain])
def get_yeast_strains(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    laboratory: Optional[str] = None,
    yeast_type: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Get all yeast strains with optional filtering"""
    return yeast_management_service.list_strains(
        db, skip, limit, laboratory, yeast_type
    )


@router.get("/yeast-strains/{strain_id}", response_model=schemas.YeastStrain)
def get_yeast_strain(strain_id: int, db: Session = Depends(get_db)):
    """Get a specific yeast strain by ID"""
    try:
        return yeast_management_service.get_strain(db, strain_id)
    except YeastManagementError as exc:
        raise _http_error(exc)


@router.post("/yeast-strains", response_model=schemas.YeastStrain, status_code=201)
def create_yeast_strain(
    strain: schemas.YeastStrainCreate, db: Session = Depends(get_db)
):
    """Create a new yeast strain"""
    try:
        return yeast_management_service.create_strain(db, strain)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/yeast-strains/{strain_id}", response_model=schemas.YeastStrain)
def update_yeast_strain(
    strain_id: int, strain: schemas.YeastStrainUpdate, db: Session = Depends(get_db)
):
    """Update a yeast strain"""
    try:
        return yeast_management_service.update_strain(db, strain_id, strain)
    except YeastManagementError as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.delete("/yeast-strains/{strain_id}", status_code=204)
def delete_yeast_strain(strain_id: int, db: Session = Depends(get_db)):
    """Delete a yeast strain: 204, no body (#233)."""
    try:
        yeast_management_service.delete_strain(db, strain_id)
        return Response(status_code=204)
    except YeastManagementError as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db)


# ========== Yeast Harvest Endpoints ==========


@router.get("/yeast-harvests", response_model=List[schemas.YeastHarvest])
def get_yeast_harvests(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    yeast_strain_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Get all yeast harvests with optional filtering"""
    return yeast_management_service.list_harvests(
        db, skip, limit, yeast_strain_id, status
    )


@router.get("/yeast-harvests/{harvest_id}", response_model=schemas.YeastHarvest)
def get_yeast_harvest(harvest_id: int, db: Session = Depends(get_db)):
    """Get a specific yeast harvest by ID"""
    try:
        return yeast_management_service.get_harvest(db, harvest_id)
    except YeastManagementError as exc:
        raise _http_error(exc)


@router.post("/yeast-harvests", response_model=schemas.YeastHarvest, status_code=201)
def create_yeast_harvest(
    harvest: schemas.YeastHarvestCreate, db: Session = Depends(get_db)
):
    """Create a new yeast harvest record"""
    try:
        yeast_management_service.check_new_harvest(db, harvest)
    except YeastManagementError as exc:
        raise _http_error(exc)

    try:
        return yeast_management_service.create_harvest(db, harvest)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/yeast-harvests/{harvest_id}", response_model=schemas.YeastHarvest)
def update_yeast_harvest(
    harvest_id: int, harvest: schemas.YeastHarvestUpdate, db: Session = Depends(get_db)
):
    """Update a yeast harvest"""
    try:
        return yeast_management_service.update_harvest(db, harvest_id, harvest)
    except YeastManagementError as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.delete("/yeast-harvests/{harvest_id}", status_code=204)
def delete_yeast_harvest(harvest_id: int, db: Session = Depends(get_db)):
    """Delete a yeast harvest: 204, no body (#233)."""
    try:
        yeast_management_service.delete_harvest(db, harvest_id)
        return Response(status_code=204)
    except YeastManagementError as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.get("/yeast-harvests/{harvest_id}/genealogy")
def get_harvest_genealogy(harvest_id: int, db: Session = Depends(get_db)):
    """Get the genealogy tree for a yeast harvest"""
    try:
        return yeast_management_service.harvest_genealogy(db, harvest_id)
    except YeastManagementError as exc:
        raise _http_error(exc)


# ========== Viability Calculator Endpoint ==========


@router.post(
    "/yeasts/calculate-viability", response_model=schemas.ViabilityCalculationResponse
)
def calculate_yeast_viability(request: schemas.ViabilityCalculationRequest):
    """
    Calculate yeast viability based on age, storage conditions, and generation.

    This endpoint helps brewers determine if their yeast is still viable
    and whether a starter is needed.

    A pure calculation: nothing is written, so a failure is not a database
    write's error (#630) and goes to the global handler's sanitized 500.
    """
    return YeastViabilityCalculator.calculate_viability(
        yeast_form=request.yeast_form,
        manufacture_date=request.manufacture_date,
        expiry_date=request.expiry_date,
        current_date=request.current_date,
        initial_viability=request.initial_viability,
        storage_temperature=request.storage_temperature,
        generation=request.generation,
    )


@router.get("/inventory/yeasts/{yeast_id}/viability")
def get_inventory_yeast_viability(yeast_id: int, db: Session = Depends(get_db)):
    """
    Calculate current viability for an inventory yeast item.

    Uses stored information about the yeast to calculate current viability.
    Read-only, for everyone (#672): the result is answered, not stored.

    Under the inventory yeast it belongs to (``/inventory/yeasts/{yeast_id}``)
    since #233; it was ``/yeasts/inventory/{inventory_id}/viability``.
    """
    try:
        return yeast_management_service.inventory_yeast_viability(db, yeast_id)
    except YeastManagementError as exc:
        raise _http_error(exc)


# The old URL answers for one release (#233); remove it in the next one.
add_deprecated_aliases(router, old="/yeasts/inventory", new="/inventory/yeasts")
