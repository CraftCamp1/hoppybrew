"""Yeast management service layer (#313).

Yeast strains, yeast harvests (the generation that follows its parent, the
genealogy up and down the harvest tree) and the current viability of an
inventory yeast. Extracted from ``api/endpoints/yeast_management.py``, which
now only parses requests, calls in here and maps the errors below to HTTP
(the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``). The viability arithmetic itself is
``utils.yeast_viability``.

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. The writes commit here; a failed
commit propagates, and the router turns it into the answer it always gave
(``utils.http_errors.raise_for_db_write``, which rolls back).
"""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from Database.timestamps import utc_now
from utils.yeast_viability import YeastViabilityCalculator


class YeastManagementError(Exception):
    """A request the yeast service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class YeastStrainNotFound(YeastManagementError):
    def __init__(self):
        super().__init__("Yeast strain not found")


class YeastHarvestNotFound(YeastManagementError):
    def __init__(self):
        super().__init__("Yeast harvest not found")


class ParentHarvestNotFound(YeastManagementError):
    def __init__(self):
        super().__init__("Parent harvest not found")


class ParentHarvestOtherStrain(YeastManagementError):
    """The parent harvest is of another strain: a harvest's generation
    follows its own strain's line (#630)."""

    def __init__(self):
        super().__init__("The parent harvest is of another yeast strain")


class InventoryYeastNotFound(YeastManagementError):
    def __init__(self):
        super().__init__("Inventory yeast not found")


# ========== Yeast strains ==========


def list_strains(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    laboratory: Optional[str] = None,
    yeast_type: Optional[str] = None,
) -> List[models.YeastStrain]:
    """Get all yeast strains with optional filtering"""
    query = db.query(models.YeastStrain)

    if laboratory:
        query = query.filter(models.YeastStrain.laboratory.ilike(f"%{laboratory}%"))

    if yeast_type:
        query = query.filter(models.YeastStrain.type.ilike(f"%{yeast_type}%"))

    strains = query.offset(skip).limit(limit).all()
    return strains


def get_strain(db: Session, strain_id: int) -> models.YeastStrain:
    """Get a specific yeast strain by ID"""
    strain = (
        db.query(models.YeastStrain).filter(models.YeastStrain.id == strain_id).first()
    )
    if not strain:
        raise YeastStrainNotFound()
    return strain


def create_strain(
    db: Session, strain: schemas.YeastStrainCreate
) -> models.YeastStrain:
    """Create a new yeast strain"""
    db_strain = models.YeastStrain(**strain.model_dump())
    db.add(db_strain)
    db.commit()
    db.refresh(db_strain)
    return db_strain


def update_strain(
    db: Session, strain_id: int, strain: schemas.YeastStrainUpdate
) -> models.YeastStrain:
    """Update a yeast strain"""
    db_strain = get_strain(db, strain_id)

    update_data = strain.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_strain, key, value)

    db.commit()
    db.refresh(db_strain)
    return db_strain


def delete_strain(db: Session, strain_id: int) -> None:
    """Delete a yeast strain"""
    db_strain = get_strain(db, strain_id)

    db.delete(db_strain)
    db.commit()


# ========== Yeast harvests ==========


def list_harvests(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    yeast_strain_id: Optional[int] = None,
    status: Optional[str] = None,
) -> List[models.YeastHarvest]:
    """Get all yeast harvests with optional filtering, newest first"""
    query = db.query(models.YeastHarvest)

    if yeast_strain_id:
        query = query.filter(models.YeastHarvest.yeast_strain_id == yeast_strain_id)

    if status:
        query = query.filter(models.YeastHarvest.status == status)

    harvests = (
        query.order_by(models.YeastHarvest.harvest_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return harvests


def get_harvest(db: Session, harvest_id: int) -> models.YeastHarvest:
    """Get a specific yeast harvest by ID"""
    harvest = (
        db.query(models.YeastHarvest)
        .filter(models.YeastHarvest.id == harvest_id)
        .first()
    )
    if not harvest:
        raise YeastHarvestNotFound()
    return harvest


def check_new_harvest(db: Session, harvest: schemas.YeastHarvestCreate) -> None:
    """Refuse a harvest whose strain or parent does not exist, or whose
    parent is of another strain.

    With a parent, a ``generation`` at or below the parent's is raised to one
    above it, on ``harvest`` itself.
    """
    # Verify yeast strain exists
    strain = (
        db.query(models.YeastStrain)
        .filter(models.YeastStrain.id == harvest.yeast_strain_id)
        .first()
    )
    if not strain:
        raise YeastStrainNotFound()

    # If parent harvest specified, verify it exists and increment generation
    if harvest.parent_harvest_id:
        parent = (
            db.query(models.YeastHarvest)
            .filter(models.YeastHarvest.id == harvest.parent_harvest_id)
            .first()
        )
        if not parent:
            raise ParentHarvestNotFound()
        if parent.yeast_strain_id != harvest.yeast_strain_id:
            raise ParentHarvestOtherStrain()
        # Auto-increment generation from parent
        if harvest.generation <= parent.generation:
            harvest.generation = parent.generation + 1


def create_harvest(
    db: Session, harvest: schemas.YeastHarvestCreate
) -> models.YeastHarvest:
    """Write a harvest that ``check_new_harvest`` let through. No harvest
    date is today."""
    harvest_data = harvest.model_dump()
    if harvest_data.get("harvest_date") is None:
        harvest_data["harvest_date"] = utc_now()

    db_harvest = models.YeastHarvest(**harvest_data)
    db.add(db_harvest)
    db.commit()
    db.refresh(db_harvest)
    return db_harvest


def update_harvest(
    db: Session, harvest_id: int, harvest: schemas.YeastHarvestUpdate
) -> models.YeastHarvest:
    """Update a yeast harvest"""
    db_harvest = get_harvest(db, harvest_id)

    update_data = harvest.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_harvest, key, value)

    db.commit()
    db.refresh(db_harvest)
    return db_harvest


def delete_harvest(db: Session, harvest_id: int) -> None:
    """Delete a yeast harvest"""
    db_harvest = get_harvest(db, harvest_id)

    db.delete(db_harvest)
    db.commit()


def harvest_genealogy(db: Session, harvest_id: int) -> dict:
    """The genealogy tree for a yeast harvest: the harvest, its ancestors
    from parent upwards, and its descendants as nested ``{"harvest",
    "children"}`` nodes."""
    harvest = get_harvest(db, harvest_id)

    # Build genealogy tree
    genealogy = {"current": harvest, "ancestors": [], "descendants": []}

    # Get ancestors
    current = harvest
    while current.parent_harvest_id:
        parent = (
            db.query(models.YeastHarvest)
            .filter(models.YeastHarvest.id == current.parent_harvest_id)
            .first()
        )
        if parent:
            genealogy["ancestors"].append(parent)
            current = parent
        else:
            break

    # Get descendants (recursive function would be better for deep trees)
    def get_children(parent_id):
        return (
            db.query(models.YeastHarvest)
            .filter(models.YeastHarvest.parent_harvest_id == parent_id)
            .all()
        )

    def build_descendants(parent_id):
        children = get_children(parent_id)
        result = []
        for child in children:
            result.append({"harvest": child, "children": build_descendants(child.id)})
        return result

    genealogy["descendants"] = build_descendants(harvest_id)

    return genealogy


# ========== Inventory yeast viability ==========


def inventory_yeast_viability(db: Session, inventory_id: int) -> dict:
    """
    Calculate current viability for an inventory yeast item.

    Uses stored information about the yeast to calculate current viability.
    Writes nothing (#672). It used to store the answer on the yeast
    (``current_viability``, ``last_viability_check``) on every
    ``GET /yeasts/inventory/{id}/viability`` (now
    ``/inventory/yeasts/{id}/viability``, #233). Besides being a write on a GET,
    that fed the decayed figure back in as the next read's
    ``initial_viability``, so each read took the age loss again.
    """
    yeast = (
        db.query(models.InventoryYeast)
        .filter(models.InventoryYeast.id == inventory_id)
        .first()
    )
    if not yeast:
        raise InventoryYeastNotFound()

    # Determine form from yeast data
    yeast_form = yeast.form or "Liquid"

    # Use stored viability or default to 100
    initial_viability = yeast.current_viability or 100.0

    # Calculate viability
    result = YeastViabilityCalculator.calculate_viability(
        yeast_form=yeast_form,
        manufacture_date=yeast.manufacture_date,
        expiry_date=yeast.expiry_date,
        initial_viability=initial_viability,
        generation=yeast.generation or 0,
    )

    return result
