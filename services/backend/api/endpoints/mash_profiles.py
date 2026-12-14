# api/endpoints/mash_profiles.py
#
# A thin router (#305): parse the request, call ``modules.mash_profile_service``,
# map its domain errors to the HTTP status and detail these routes have always
# answered with, return. The owner route already called ``modules.ownership``
# and is unchanged.

from fastapi import APIRouter, HTTPException, Depends, Query, Response
from sqlalchemy.orm import Session
from auth import owner_id_of, require_admin, require_writer
from database import get_db
import Database.Models as models
import Database.Schemas as schemas
from Database.Schemas.mash_profiles import MASH_PROFILE_NAME_MAX
from typing import List, Optional
from modules import mash_profile_service
from modules.mash_profile_service import MashProfileError
from modules.ownership import reassign
from modules.pagination import PaginationParams, paginate
from utils.http_errors import raise_for_db_write

router = APIRouter()


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305. A taken
# name is 400 from the pre-check and 409 from the database's unique constraint.
_HTTP_STATUS = {
    mash_profile_service.MashTemplateNotFound: 404,
    mash_profile_service.MashProfileNotFound: 404,
    mash_profile_service.MashStepNotFound: 404,
    mash_profile_service.MashProfileNameTaken: 400,
    mash_profile_service.MashProfileNameConflict: 409,
    mash_profile_service.MashProfileInUse: 409,
    # The request schemas refuse a missing or blank name first (#611); this is
    # the service's own guard answering the same status.
    mash_profile_service.MashProfileNameRequired: 422,
}


def _http_error(exc: MashProfileError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# ============================================================================
# TEMPLATE ROUTES - Must come BEFORE parameterized routes like /mash/{profile_id}
# ============================================================================


@router.get("/mash/templates", response_model=List[schemas.MashTemplate])
def get_mash_templates():
    """
    Get all available mash profile templates.
    Returns pre-configured mash profiles with common brewing schedules.
    """
    return mash_profile_service.MASH_TEMPLATES


@router.post(
    "/mash/from-template/{template_id}",
    response_model=schemas.MashProfileMessage,
    status_code=201,
)
def create_mash_from_template(
    template_id: str,
    custom_name: Optional[str] = Query(
        None, max_length=MASH_PROFILE_NAME_MAX
    ),
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Create a new mash profile from a template. It belongs to whoever is
    signed in (#447).

    Args:
        template_id: ID of the template to use
        custom_name: Optional custom name for the profile (defaults to template name;
            trimmed, and blank means the template name too)

    The profile and its steps are one transaction, and a name taken between
    the pre-check and the insert is a 409 as on ``POST /mash`` (#611).
    """
    try:
        db_profile, template = mash_profile_service.create_from_template(
            db, template_id, custom_name, owner_id_of(current_user)
        )
    except MashProfileError as exc:
        raise _http_error(exc)

    return {
        "id": str(db_profile.id),
        "name": db_profile.name,
        "message": f"Mash profile created from template: {template['name']}",
    }


# ============================================================================
# MASH PROFILE CRUD ROUTES
# ============================================================================


@router.get("/mash", response_model=List[schemas.MashProfile])
def get_mash_profiles(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """
    List all mash profiles.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all profiles (unchanged legacy behaviour).
    """
    return paginate(
        mash_profile_service.profile_list_query(db),
        response,
        pagination,
    )


@router.post("/mash", response_model=schemas.MashProfile, status_code=201)
def create_mash_profile(
    profile: schemas.MashProfileCreate,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Create a new mash profile. It belongs to whoever is signed in (#447),
    taken from the token and never from the body. The name is required and
    trimmed; none, or only spaces, is a 422 (#611).
    """
    try:
        return mash_profile_service.create_profile(
            db, profile, owner_id_of(current_user)
        )
    except MashProfileError as exc:
        raise _http_error(exc)


@router.get("/mash/{profile_id}", response_model=schemas.MashProfile)
def get_mash_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Get a specific mash profile by ID.
    """
    try:
        return mash_profile_service.get_profile(db, profile_id)
    except MashProfileError as exc:
        raise _http_error(exc)


@router.put("/mash/{profile_id}", response_model=schemas.MashProfile)
def update_mash_profile(
    profile_id: int,
    profile_update: schemas.MashProfileUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an existing mash profile. Fields left out are kept. The name may be
    left out, but ``null`` or a blank name is a 422 (#611).
    """
    try:
        return mash_profile_service.update_profile(db, profile_id, profile_update)
    except MashProfileError as exc:
        raise _http_error(exc)


@router.patch("/mash/{profile_id}/owner", response_model=schemas.MashProfile)
def set_mash_profile_owner(
    profile_id: int,
    assignment: schemas.OwnerAssignment,
    db: Session = Depends(get_db),
    _admin: models.Users = Depends(require_admin),
):
    """Reassign a mash profile's owner. Admin only (#447).

    ``owner_id: null`` un-owns it. See ``PATCH /equipment/{id}/owner``.
    """
    profile = reassign(
        db,
        models.MashProfiles,
        profile_id,
        assignment.owner_id,
        "Mash profile not found",
    )
    try:
        db.commit()
    except Exception as e:  # pragma: no cover - surfaced as a 4xx by the helper
        raise_for_db_write(e, db)
    db.refresh(profile)
    return profile


@router.delete("/mash/{profile_id}", response_model=schemas.MashProfileMessage)
def delete_mash_profile(profile_id: int, db: Session = Depends(get_db)):
    """
    Delete a mash profile.

    The FK from mash_step.mash_id is ON DELETE CASCADE (see migration 0018),
    so child steps go away automatically. Recipes / batches reference mash
    with ON DELETE SET NULL, so they survive with a NULL mash reference.

    Any unexpected IntegrityError is surfaced as 409 instead of 500 so the
    caller sees an actionable message. Issue #44.
    """
    try:
        deleted_id, deleted_name = mash_profile_service.delete_profile(
            db, profile_id
        )
    except MashProfileError as exc:
        raise _http_error(exc)

    return {
        "id": str(deleted_id),
        "name": deleted_name,
        "message": "Mash profile deleted successfully",
    }


# Mash Steps endpoints


@router.get("/mash/{profile_id}/steps", response_model=List[schemas.MashStep])
def get_mash_steps(profile_id: int, db: Session = Depends(get_db)):
    """
    Get all mash steps for a specific mash profile.
    """
    try:
        return mash_profile_service.list_steps(db, profile_id)
    except MashProfileError as exc:
        raise _http_error(exc)


@router.post(
    "/mash/{profile_id}/steps", response_model=schemas.MashStep, status_code=201
)
def create_mash_step(
    profile_id: int, step: schemas.MashStepBase, db: Session = Depends(get_db)
):
    """
    Add a new step to a mash profile.
    """
    try:
        return mash_profile_service.create_step(db, profile_id, step)
    except MashProfileError as exc:
        raise _http_error(exc)


@router.put("/mash/steps/{step_id}", response_model=schemas.MashStep)
def update_mash_step(
    step_id: int, step_update: schemas.MashStepBase, db: Session = Depends(get_db)
):
    """
    Update an existing mash step.
    """
    try:
        return mash_profile_service.update_step(db, step_id, step_update)
    except MashProfileError as exc:
        raise _http_error(exc)


@router.delete("/mash/steps/{step_id}", response_model=schemas.MashStepMessage)
def delete_mash_step(step_id: int, db: Session = Depends(get_db)):
    """
    Delete a mash step.
    """
    try:
        step = mash_profile_service.delete_step(db, step_id)
    except MashProfileError as exc:
        raise _http_error(exc)

    return {
        "id": step.id,
        "name": step.name,
        "message": "Mash step deleted successfully",
    }
