# api/endpoints/equipment_profiles.py

from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload
from auth import owner_id_of, require_admin, require_writer
from api.deprecated_paths import add_deprecated_aliases
from database import get_db
import Database.Models as models
import Database.Schemas as schemas
from modules.brew_losses import VOLUME_COLUMNS, equipment_averages
from modules.ownership import reassign
from modules.pagination import PaginationParams, paginate
from utils.http_errors import raise_for_db_write

router = APIRouter()


def _measured_by_profile(db: Session, profile_ids: Iterable[int]) -> Dict[int, dict]:
    """``{profile id: averages}`` from the brews on each profile (#457).

    One query for all the profiles asked about: the batches on them that
    recorded at least one brew-day volume, newest brew first, with each
    batch's recipe copy and both places its grain bill can live loaded up
    front (the measured efficiency reads them). A profile with no such batch gets every figure
    over 0 brews, which the page shows as "not measured yet".
    """
    ids = [i for i in profile_ids if i is not None]
    if not ids:
        return {}
    batches = (
        db.query(models.Batches)
        .filter(models.Batches.equipment_id.in_(ids))
        .filter(
            or_(*(getattr(models.Batches, c).isnot(None) for c in VOLUME_COLUMNS.values()))
        )
        .options(
            joinedload(models.Batches.recipe).selectinload(models.Recipes.fermentables),
            selectinload(models.Batches.inventory_fermentables),
        )
        .order_by(models.Batches.brew_date.desc(), models.Batches.id.desc())
        .all()
    )
    losses = defaultdict(list)
    for batch in batches:
        losses[batch.equipment_id].append(batch.brew_losses)
    return {profile_id: equipment_averages(losses[profile_id]) for profile_id in ids}


def _with_measured(db: Session, profiles: List) -> List[schemas.EquipmentProfileWithMeasured]:
    measured = _measured_by_profile(db, (p.id for p in profiles))
    return [
        schemas.EquipmentProfileWithMeasured.model_validate(p).model_copy(
            update={
                "measured_from_brews": schemas.EquipmentMeasured(
                    **measured.get(p.id, {})
                )
            }
        )
        for p in profiles
    ]


@router.get("/equipment-profiles", response_model=List[schemas.EquipmentProfileWithMeasured])
def get_equipment_profiles(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """
    List all equipment profiles.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all profiles (unchanged legacy behaviour).
    """
    profiles = paginate(
        db.query(models.EquipmentProfiles).order_by(models.EquipmentProfiles.name),
        response,
        pagination,
    )
    return _with_measured(db, profiles)


@router.post("/equipment-profiles", response_model=schemas.EquipmentProfileWithMeasured, status_code=201)
def create_equipment_profile(
    profile: schemas.EquipmentProfileBase,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Create a new equipment profile.

    It belongs to whoever is signed in (#447), taken from the token and never
    from the body; with auth off it is unowned.
    """
    # Check if profile with same name already exists
    existing = (
        db.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.name == profile.name)
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Equipment profile with name '{profile.name}' already exists",
        )

    db_profile = models.EquipmentProfiles(
        **profile.model_dump(), owner_id=owner_id_of(current_user)
    )
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)

    return _with_measured(db, [db_profile])[0]


@router.get("/equipment-profiles/{profile_id}", response_model=schemas.EquipmentProfileWithMeasured)
def get_equipment_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Get a specific equipment profile by ID.
    """
    profile = (
        db.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Equipment profile not found")

    return _with_measured(db, [profile])[0]


@router.put("/equipment-profiles/{profile_id}", response_model=schemas.EquipmentProfileWithMeasured)
def update_equipment_profile(
    profile_id: int,
    profile_update: schemas.EquipmentProfileBase,
    db: Session = Depends(get_db),
):
    """
    Update an existing equipment profile.
    """
    profile = (
        db.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Equipment profile not found")

    # Check for name conflicts if name is being updated
    if profile_update.name and profile_update.name != profile.name:
        existing = (
            db.query(models.EquipmentProfiles)
            .filter(
                models.EquipmentProfiles.name == profile_update.name,
                models.EquipmentProfiles.id != profile_id,
            )
            .first()
        )

        if existing:
            raise HTTPException(
                status_code=400,
                detail=f"Equipment profile with name '{profile_update.name}' already exists",
            )

    # Update only provided fields
    update_data = profile_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if hasattr(profile, key):
            setattr(profile, key, value)

    db.commit()
    db.refresh(profile)

    return _with_measured(db, [profile])[0]


@router.patch(
    "/equipment-profiles/{profile_id}/owner",
    response_model=schemas.EquipmentProfileWithMeasured,
)
def set_equipment_profile_owner(
    profile_id: int,
    assignment: schemas.OwnerAssignment,
    db: Session = Depends(get_db),
    _admin: models.Users = Depends(require_admin),
):
    """Reassign an equipment profile's owner. Admin only (#447).

    Its own endpoint rather than a field on ``PUT /equipment-profiles/{id}``, for the
    reason #444 gave for recipes: the owner is the one property a brewer may
    read and not write. ``owner_id: null`` un-owns the profile.
    """
    profile = reassign(
        db,
        models.EquipmentProfiles,
        profile_id,
        assignment.owner_id,
        "Equipment profile not found",
    )
    try:
        db.commit()
    except Exception as e:  # pragma: no cover - surfaced as a 4xx by the helper
        raise_for_db_write(e, db)
    db.refresh(profile)
    return _with_measured(db, [profile])[0]


@router.delete("/equipment-profiles/{profile_id}", status_code=204)
def delete_equipment_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Delete an equipment profile. Answers 204 with no body (#233).
    """
    profile = (
        db.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Equipment profile not found")

    db.delete(profile)
    db.commit()


# ``/equipment`` was the old name (#233). It answers for one release, for a
# browser still on the previous bundle; see api/deprecated_paths.py.
add_deprecated_aliases(router, old="/equipment", new="/equipment-profiles")
