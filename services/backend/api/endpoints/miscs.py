# api/endpoints/miscs.py

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.pagination import PaginationParams, paginate

router = APIRouter()

# Recipe Miscs Endpoints


@router.get("/recipes/miscs", response_model=List[schemas.RecipeMisc])
def get_all_recipe_miscs(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.RecipeMisc), response, pagination)


# Inventory Miscs Endpoints


@router.get("/inventory/miscs", response_model=List[schemas.InventoryMisc])
def get_all_inventory_miscs(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.InventoryMisc), response, pagination)


@router.get("/inventory/miscs/{misc_id}", response_model=schemas.InventoryMisc)
def get_inventory_misc(misc_id: int, db: Session = Depends(get_db)):
    misc = (
        db.query(models.InventoryMisc)
        .filter(models.InventoryMisc.id == misc_id)
        .first()
    )
    if not misc:
        raise HTTPException(status_code=404, detail="Misc not found")
    return misc


@router.delete("/inventory/miscs/{misc_id}", status_code=204)
def delete_inventory_misc(misc_id: int, db: Session = Depends(get_db)):
    """Delete a misc from the inventory. Answers 204 with no body (#233)."""
    misc = db.query(models.InventoryMisc).filter(models.InventoryMisc.id == misc_id).first()
    if not misc:
        raise HTTPException(status_code=404, detail="Misc not found")
    db.delete(misc)
    db.commit()


# create/update previously lived in inventory_miscs.py; merged here so this
# module owns its full router and is registered explicitly in api/router.py (#234).


@router.post("/inventory/miscs", response_model=schemas.InventoryMisc, status_code=201)
def create_inventory_misc(
    misc: schemas.InventoryMiscCreate, db: Session = Depends(get_db)
):
    try:
        db_misc = models.InventoryMisc(**misc.model_dump())
        db.add(db_misc)
        db.commit()
        db.refresh(db_misc)
        return db_misc
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/inventory/miscs/{misc_id}", response_model=schemas.InventoryMisc)
def update_inventory_misc(
    misc_id: int, misc: schemas.InventoryMiscCreate, db: Session = Depends(get_db)
):
    db_misc = (
        db.query(models.InventoryMisc).filter(models.InventoryMisc.id == misc_id).first()
    )
    if not db_misc:
        raise HTTPException(status_code=404, detail="Misc not found")
    for key, value in misc.model_dump().items():
        setattr(db_misc, key, value)
    try:
        db.commit()
        db.refresh(db_misc)
        return db_misc
    except Exception as exc:
        raise_for_db_write(exc, db)
