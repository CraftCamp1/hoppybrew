# api/endpoints/fermentables.py

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.colour import (
    COLOUR_SOURCE_ENTERED,
    colour_source_after_edit,
    colour_source_for,
)
from modules.pagination import PaginationParams, paginate

router = APIRouter()

# Recipe Fermentables Endpoints


@router.get("/recipes/fermentables", response_model=List[schemas.RecipeFermentable])
def get_all_recipe_fermentables(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.RecipeFermentable), response, pagination)


# Inventory Fermentables Endpoints


@router.get(
    "/inventory/fermentables",
    response_model=List[schemas.InventoryFermentable],
)
def get_all_inventory_fermentables(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.InventoryFermentable), response, pagination)


@router.get(
    "/inventory/fermentables/{fermentable_id}",
    response_model=schemas.InventoryFermentable,
)
def get_inventory_fermentable(fermentable_id: int, db: Session = Depends(get_db)):
    fermentable = (
        db.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.id == fermentable_id)
        .first()
    )
    if not fermentable:
        raise HTTPException(status_code=404, detail="Fermentable not found")
    return fermentable


@router.delete("/inventory/fermentables/{fermentable_id}", status_code=204)
def delete_inventory_fermentable(fermentable_id: int, db: Session = Depends(get_db)):
    """Delete a fermentable from the inventory. Answers 204 with no body (#233)."""
    fermentable = (
        db.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.id == fermentable_id)
        .first()
    )
    if not fermentable:
        raise HTTPException(status_code=404, detail="Fermentable not found")
    db.delete(fermentable)
    db.commit()


def _require_batch(db: Session, batch_id) -> None:
    """404 when ``batch_id`` names no batch; None (no batch) is fine."""
    if batch_id is None:
        return
    if db.get(models.Batches, batch_id) is None:
        raise HTTPException(status_code=404, detail="Batch not found")


# create/update previously lived in inventory_fermentables.py; merged here so
# this module owns its full router and is registered explicitly in
# api/router.py (#234).


@router.post("/inventory/fermentables", response_model=schemas.InventoryFermentable, status_code=201)
def create_inventory_fermentable(
    fermentable: schemas.InventoryFermentableCreate,
    db: Session = Depends(get_db),
):
    _require_batch(db, fermentable.batch_id)
    try:
        values = fermentable.model_dump()
        values["color_source"] = colour_source_for(
            values.get("color"), COLOUR_SOURCE_ENTERED
        )
        db_fermentable = models.InventoryFermentable(**values)
        db.add(db_fermentable)
        db.commit()
        db.refresh(db_fermentable)
        return db_fermentable
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/inventory/fermentables/{fermentable_id}", response_model=schemas.InventoryFermentable)
def update_inventory_fermentable(
    fermentable_id: int,
    fermentable: schemas.InventoryFermentableCreate,
    db: Session = Depends(get_db),
):
    db_fermentable = (
        db.query(models.InventoryFermentable)
        .filter(models.InventoryFermentable.id == fermentable_id)
        .first()
    )
    if not db_fermentable:
        raise HTTPException(status_code=404, detail="Fermentable not found")
    values = fermentable.model_dump()
    # The batch is only changed by a request that names one: the other keys
    # are all written, but a body without ``batch_id`` (every one before the
    # key existed) must not take a batch's row off its batch.
    if "batch_id" not in fermentable.model_fields_set:
        del values["batch_id"]
    else:
        _require_batch(db, fermentable.batch_id)
    if "color" in values:
        # An unchanged colour keeps saying who wrote it (#558).
        values["color_source"] = colour_source_after_edit(
            db_fermentable.color, db_fermentable.color_source, values["color"]
        )
    for key, value in values.items():
        setattr(db_fermentable, key, value)
    try:
        db.commit()
        db.refresh(db_fermentable)
        return db_fermentable
    except Exception as exc:
        raise_for_db_write(exc, db)
