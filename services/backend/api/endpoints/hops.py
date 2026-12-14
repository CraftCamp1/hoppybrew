# api/endpoints/hops.py

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.pagination import PaginationParams, paginate

router = APIRouter()

# Recipe Hops Endpoints


@router.get("/recipes/hops", response_model=List[schemas.RecipeHop])
def get_all_recipe_hops(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.RecipeHop), response, pagination)


# Inventory Hops Endpoints


@router.get("/inventory/hops", response_model=List[schemas.InventoryHop])
def get_all_inventory_hops(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    return paginate(db.query(models.InventoryHop), response, pagination)


@router.get("/inventory/hops/{hop_id}", response_model=schemas.InventoryHop)
def get_inventory_hop(hop_id: int, db: Session = Depends(get_db)):
    hop = db.query(models.InventoryHop).filter(models.InventoryHop.id == hop_id).first()
    if not hop:
        raise HTTPException(status_code=404, detail="Hop not found")
    return hop


@router.delete("/inventory/hops/{hop_id}", status_code=204)
def delete_inventory_hop(hop_id: int, db: Session = Depends(get_db)):
    """Delete a hop from the inventory. Answers 204 with no body (#233)."""
    hop = db.query(models.InventoryHop).filter(models.InventoryHop.id == hop_id).first()
    if not hop:
        raise HTTPException(status_code=404, detail="Hop not found")
    db.delete(hop)
    db.commit()


# create/update previously lived in inventory_hops.py; merged here so this
# module owns its full router and is registered explicitly in api/router.py (#234).


@router.post("/inventory/hops", response_model=schemas.InventoryHop, status_code=201)
def create_inventory_hop(
    hop: schemas.InventoryHopCreate, db: Session = Depends(get_db)
):
    try:
        db_hop = models.InventoryHop(**hop.model_dump())
        db.add(db_hop)
        db.commit()
        db.refresh(db_hop)
        return db_hop
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.put("/inventory/hops/{hop_id}", response_model=schemas.InventoryHop)
def update_inventory_hop(
    hop_id: int, hop: schemas.InventoryHopCreate, db: Session = Depends(get_db)
):
    db_hop = db.query(models.InventoryHop).filter(models.InventoryHop.id == hop_id).first()
    if not db_hop:
        raise HTTPException(status_code=404, detail="Hop not found")
    for key, value in hop.model_dump().items():
        setattr(db_hop, key, value)
    try:
        db.commit()
        db.refresh(db_hop)
        return db_hop
    except Exception as exc:
        raise_for_db_write(exc, db)
