# api/endpoints/yeasts.py

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.pagination import PaginationParams, paginate

router = APIRouter()

# Recipe Yeasts Endpoints


@router.get("/recipes/yeasts", response_model=List[schemas.RecipeYeast])
def get_all_recipe_yeasts(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.RecipeYeast), response, pagination)


# Inventory Yeasts Endpoints


@router.get("/inventory/yeasts", response_model=List[schemas.InventoryYeast])
def get_all_inventory_yeasts(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.InventoryYeast), response, pagination)


@router.get("/inventory/yeasts/{yeast_id}", response_model=schemas.InventoryYeast)
def get_inventory_yeast(yeast_id: int, db: Session = Depends(get_db)):
    yeast = (
        db.query(models.InventoryYeast)
        .filter(models.InventoryYeast.id == yeast_id)
        .first()
    )
    if not yeast:
        raise HTTPException(status_code=404, detail="Yeast not found")
    return yeast


@router.delete("/inventory/yeasts/{yeast_id}", status_code=204)
def delete_inventory_yeast(yeast_id: int, db: Session = Depends(get_db)):
    """Delete a yeast from the inventory: 204, no body (#233)."""
    yeast = (
        db.query(models.InventoryYeast).filter(models.InventoryYeast.id == yeast_id).first()
    )
    if not yeast:
        raise HTTPException(status_code=404, detail="Yeast not found")
    db.delete(yeast)
    db.commit()
    return Response(status_code=204)


# create/update previously lived in inventory_yeasts.py; merged here so this
# module owns its full router and is registered explicitly in api/router.py (#234).


@router.post("/inventory/yeasts", response_model=schemas.InventoryYeast, status_code=201)
def create_inventory_yeast(
    yeast: schemas.InventoryYeastCreate, db: Session = Depends(get_db)
):
    try:
        db_yeast = models.InventoryYeast(**yeast.model_dump())
        db.add(db_yeast)
        db.commit()
        db.refresh(db_yeast)
        return db_yeast
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/inventory/yeasts/{yeast_id}", response_model=schemas.InventoryYeast)
def update_inventory_yeast(
    yeast_id: int, yeast: schemas.InventoryYeastCreate, db: Session = Depends(get_db)
):
    db_yeast = (
        db.query(models.InventoryYeast).filter(models.InventoryYeast.id == yeast_id).first()
    )
    if not db_yeast:
        raise HTTPException(status_code=404, detail="Yeast not found")
    for key, value in yeast.model_dump().items():
        setattr(db_yeast, key, value)
    try:
        db.commit()
        db.refresh(db_yeast)
        return db_yeast
    except Exception as exc:
        raise_for_db_write(exc, db)
