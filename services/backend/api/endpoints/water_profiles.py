# api/endpoints/water_profiles.py

from fastapi import APIRouter, HTTPException, Depends, Query, Response
from sqlalchemy.orm import Session
from auth import owner_id_of, require_admin, require_writer
from database import get_db
import Database.Models as models
import Database.Schemas as schemas
from typing import List, Optional
from modules.water_style_targets import WATER_STYLE_TARGETS, get_style_target
from modules.ownership import reassign
from modules.pagination import PaginationParams, paginate
from Database.timestamps import utc_now
from utils.http_errors import raise_for_db_write

router = APIRouter()


@router.get("/water-profiles/style-targets")
def get_water_style_targets(style: Optional[str] = None):
    """Recommended water ion ranges (ppm) + SO4:Cl balance per beer-style family (#135).

    - Without **style**: returns the full catalog of style families and their ranges.
    - With **style** (free-text name or category): resolves the matching family
      and returns its recommended target, or 404 if no family matches.
    """
    if style:
        target = get_style_target(style)
        if target is None:
            raise HTTPException(
                status_code=404,
                detail=f"No recommended water target for style '{style}'",
            )
        return target
    return {"families": WATER_STYLE_TARGETS}


@router.get("/water-profiles", response_model=List[schemas.WaterProfile])
def get_water_profiles(
    response: Response,
    profile_type: Optional[str] = Query(None, pattern="^(source|target)$"),
    style_category: Optional[str] = None,
    is_default: Optional[bool] = None,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """
    List all water profiles with optional filtering.

    - **profile_type**: Filter by 'source' or 'target' profile type
    - **style_category**: Filter by beer style category
    - **is_default**: Filter by default profiles (True) or custom profiles (False)

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all profiles (unchanged legacy behaviour).
    """
    query = db.query(models.WaterProfiles)

    if profile_type:
        query = query.filter(models.WaterProfiles.profile_type == profile_type)

    if style_category:
        query = query.filter(models.WaterProfiles.style_category == style_category)

    if is_default is not None:
        query = query.filter(models.WaterProfiles.is_default == is_default)

    return paginate(
        query.order_by(models.WaterProfiles.name), response, pagination
    )


@router.post("/water-profiles", response_model=schemas.WaterProfile, status_code=201)
def create_water_profile(
    profile: schemas.WaterProfileCreate,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Create a new water profile. It belongs to whoever is signed in (#447).

    - **name**: Unique name for the water profile
    - **profile_type**: Either 'source' (starting water) or 'target' (desired brewing water)
    - **calcium**, **magnesium**, **sodium**, **chloride**, **sulfate**, **bicarbonate**: Ion concentrations in ppm
    """
    # Check if profile with same name and type already exists
    existing = (
        db.query(models.WaterProfiles)
        .filter(
            models.WaterProfiles.name == profile.name,
            models.WaterProfiles.profile_type == profile.profile_type,
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Water profile with name '{profile.name}' and type '{profile.profile_type}' already exists",
        )

    db_profile = models.WaterProfiles(
        **profile.model_dump(), owner_id=owner_id_of(current_user)
    )
    db.add(db_profile)
    db.commit()
    db.refresh(db_profile)
    return db_profile


@router.get("/water-profiles/{profile_id}", response_model=schemas.WaterProfile)
def get_water_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Get a specific water profile by ID.
    """
    profile = (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Water profile not found")

    return profile


@router.put("/water-profiles/{profile_id}", response_model=schemas.WaterProfile)
def update_water_profile(
    profile_id: int,
    profile_update: schemas.WaterProfileUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an existing water profile.

    Only custom profiles can be updated. Default profiles are read-only.
    """
    profile = (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Water profile not found")

    if profile.is_default:
        raise HTTPException(
            status_code=403,
            detail="Cannot update default profiles. Duplicate the profile to make changes.",
        )

    # Update only provided fields
    update_data = profile_update.model_dump(exclude_unset=True)

    # Check for name conflicts if name is being updated
    if "name" in update_data and update_data["name"] != profile.name:
        existing = (
            db.query(models.WaterProfiles)
            .filter(
                models.WaterProfiles.name == update_data["name"],
                models.WaterProfiles.profile_type == profile.profile_type,
                models.WaterProfiles.id != profile_id,
            )
            .first()
        )

        if existing:
            raise HTTPException(
                status_code=400,
                detail=f"Water profile with name '{update_data['name']}' already exists",
            )

    for key, value in update_data.items():
        setattr(profile, key, value)

    profile.updated_at = utc_now()

    db.commit()
    db.refresh(profile)
    return profile


@router.patch(
    "/water-profiles/{profile_id}/owner", response_model=schemas.WaterProfile
)
def set_water_profile_owner(
    profile_id: int,
    assignment: schemas.OwnerAssignment,
    db: Session = Depends(get_db),
    _admin: models.Users = Depends(require_admin),
):
    """Reassign a water profile's owner. Admin only (#447).

    Allowed on a default profile too: who a row is recorded against is
    bookkeeping, not an edit to the profile, which stays read-only.
    ``owner_id: null`` un-owns it.
    """
    profile = reassign(
        db,
        models.WaterProfiles,
        profile_id,
        assignment.owner_id,
        "Water profile not found",
    )
    try:
        db.commit()
    except Exception as e:  # pragma: no cover - surfaced as a 4xx by the helper
        raise_for_db_write(e, db)
    db.refresh(profile)
    return profile


@router.delete("/water-profiles/{profile_id}", status_code=204)
def delete_water_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Delete a water profile. Answers 204 with no body (#233).

    Only custom profiles can be deleted. Default profiles are protected.
    """
    profile = (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Water profile not found")

    if profile.is_default:
        raise HTTPException(status_code=403, detail="Cannot delete default profiles")

    db.delete(profile)
    db.commit()


@router.post(
    "/water-profiles/{profile_id}/duplicate",
    response_model=schemas.WaterProfile,
    status_code=201,
)
def duplicate_water_profile(
    profile_id: int,
    new_name: Optional[str] = Query(
        None, description="Name for the duplicated profile"
    ),
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Duplicate an existing water profile.

    This is useful for creating custom variants of default profiles.

    **The copy belongs to whoever duplicated it** (#447), not to the
    original's owner -- the same rule as cloning a recipe (#444). The field
    list below is explicit, so the original's ``owner_id`` is not carried.
    """
    original = (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.id == profile_id)
        .first()
    )

    if not original:
        raise HTTPException(status_code=404, detail="Water profile not found")

    # Generate a name for the duplicate
    duplicate_name = new_name or f"{original.name} (Copy)"

    # Check if name already exists
    counter = 1
    final_name = duplicate_name
    while (
        db.query(models.WaterProfiles)
        .filter(
            models.WaterProfiles.name == final_name,
            models.WaterProfiles.profile_type == original.profile_type,
        )
        .first()
    ):
        final_name = f"{duplicate_name} {counter}"
        counter += 1

    # Create duplicate with all properties except id, timestamps, and metadata
    duplicate_data = {
        "name": final_name,
        "description": original.description,
        "profile_type": original.profile_type,
        "style_category": original.style_category,
        "calcium": original.calcium,
        "magnesium": original.magnesium,
        "sodium": original.sodium,
        "chloride": original.chloride,
        "sulfate": original.sulfate,
        "bicarbonate": original.bicarbonate,
        "ph": original.ph,
        "total_alkalinity": original.total_alkalinity,
        "residual_alkalinity": original.residual_alkalinity,
        "version": original.version,
        "amount": original.amount,
        "notes": original.notes,
        "display_amount": original.display_amount,
        "inventory": original.inventory,
        "is_default": False,
        "is_custom": True,
        "owner_id": owner_id_of(current_user),
    }

    duplicate = models.WaterProfiles(**duplicate_data)
    db.add(duplicate)
    db.commit()
    db.refresh(duplicate)
    return duplicate
