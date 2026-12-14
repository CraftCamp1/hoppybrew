# api/endpoints/fermentation_profiles.py
#
# A thin router (#313): parse the request, call
# ``modules.fermentation_profile_service``, map its domain errors to the HTTP
# status and detail these routes have always answered with, return. The owner
# route already called ``modules.ownership`` and is unchanged.

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from typing import List, Annotated, Optional
from auth import owner_id_of, require_admin, require_writer
from database import get_db
import Database.Models as models
import Database.Schemas.fermentation_profiles as schemas
from Database.Schemas.auth import OwnerAssignment
from modules import fermentation_profile_service
from modules.fermentation_profile_service import FermentationProfileError
from modules.ownership import reassign
from modules.pagination import PaginationParams, paginate
from utils.http_errors import raise_for_db_write

db_dependency = Annotated[Session, Depends(get_db)]
router = APIRouter()


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #313. A
# taken name is 409 both from the pre-check and from the database's unique
# index behind it.
_HTTP_STATUS = {
    fermentation_profile_service.FermentationProfileNotFound: 404,
    fermentation_profile_service.FermentationStepNotFound: 404,
    fermentation_profile_service.FermentationProfileNameTaken: 409,
    fermentation_profile_service.FermentationProfileConflict: 409,
}


def _http_error(exc: FermentationProfileError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# The name pre-check. The create and update routes hand it to the service,
# looked up on this module at call time, so a test can switch it off here and
# reach the database's own net (tests/test_endpoints/test_fermentation_profiles.py).
_assert_name_available = fermentation_profile_service.assert_name_available


@router.get(
    "/fermentation-profiles",
    response_model=List[schemas.FermentationProfile],
    summary="List all fermentation profiles",
    response_description="A collection of fermentation profiles defined in the system.",
)
def get_all_fermentation_profiles(
    response: Response,
    db: db_dependency,
    pagination: PaginationParams = Depends(),
) -> List[schemas.FermentationProfile]:
    """Return all fermentation profiles with their steps.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all profiles (unchanged legacy behaviour).
    """
    # Count on a clean query (no eager-load joins, which would inflate count).
    total = fermentation_profile_service.profile_count(db)
    query = fermentation_profile_service.profile_list_query(db)
    return paginate(query, response, pagination, total=total)


@router.get(
    "/fermentation-profiles/{profile_id}",
    response_model=schemas.FermentationProfile,
    summary="Get a specific fermentation profile",
    response_description="The fermentation profile with all its steps.",
)
def get_fermentation_profile(
    profile_id: int, db: db_dependency
) -> schemas.FermentationProfile:
    """Return a specific fermentation profile by ID."""
    try:
        return fermentation_profile_service.get_profile(db, profile_id)
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.post(
    "/fermentation-profiles",
    response_model=schemas.FermentationProfile,
    status_code=201,
    summary="Create a new fermentation profile",
    response_description="The newly created fermentation profile with its steps.",
)
def create_fermentation_profile(
    profile: schemas.FermentationProfileCreate,
    db: db_dependency,
    current_user: Optional[models.Users] = Depends(require_writer),
) -> schemas.FermentationProfile:
    """Create a new fermentation profile with optional steps.

    The name is unique (``uq_fermentation_profiles_name``, #224), so a
    duplicate is a 409 naming the clash rather than a 500.

    It belongs to whoever is signed in (#447), taken from the token and never
    from the body; with auth off it is unowned.
    """
    try:
        return fermentation_profile_service.create_profile(
            db,
            profile,
            owner_id_of(current_user),
            name_check=_assert_name_available,
        )
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.put(
    "/fermentation-profiles/{profile_id}",
    response_model=schemas.FermentationProfile,
    summary="Update a fermentation profile",
    response_description="The updated fermentation profile.",
)
def update_fermentation_profile(
    profile_id: int, profile: schemas.FermentationProfileUpdate, db: db_dependency
) -> schemas.FermentationProfile:
    """Update an existing fermentation profile.

    Renaming onto a name another profile already holds is a 409, for the same
    reason as on create.
    """
    try:
        return fermentation_profile_service.update_profile(
            db, profile_id, profile, name_check=_assert_name_available
        )
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.patch(
    "/fermentation-profiles/{profile_id}/owner",
    response_model=schemas.FermentationProfile,
    summary="Reassign a fermentation profile's owner (admin)",
)
def set_fermentation_profile_owner(
    profile_id: int,
    assignment: OwnerAssignment,
    db: db_dependency,
    _admin: models.Users = Depends(require_admin),
) -> schemas.FermentationProfile:
    """Reassign a fermentation profile's owner. Admin only (#447).

    ``owner_id: null`` un-owns it. See ``PATCH /equipment/{id}/owner``.
    """
    reassign(
        db,
        models.FermentationProfiles,
        profile_id,
        assignment.owner_id,
        "Fermentation profile not found",
    )
    try:
        db.commit()
    except Exception as exc:  # pragma: no cover - surfaced as a 4xx by the helper
        raise_for_db_write(exc, db)
    return get_fermentation_profile(profile_id, db)


@router.delete(
    "/fermentation-profiles/{profile_id}",
    status_code=204,
    summary="Delete a fermentation profile",
    response_description="No content on successful deletion.",
)
def delete_fermentation_profile(profile_id: int, db: db_dependency):
    """Delete a fermentation profile and all its steps (cascade)."""
    try:
        fermentation_profile_service.delete_profile(db, profile_id)
    except FermentationProfileError as exc:
        raise _http_error(exc)
    return


@router.get(
    "/fermentation-profiles/{profile_id}/steps",
    response_model=List[schemas.FermentationStep],
    summary="Get steps for a fermentation profile",
    response_description="A list of fermentation steps for the profile.",
)
def get_fermentation_steps(
    profile_id: int, db: db_dependency
) -> List[schemas.FermentationStep]:
    """Return all steps for a specific fermentation profile."""
    try:
        return fermentation_profile_service.list_steps(db, profile_id)
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.post(
    "/fermentation-profiles/{profile_id}/steps",
    response_model=schemas.FermentationStep,
    status_code=201,
    summary="Add a step to a fermentation profile",
    response_description="The newly created fermentation step.",
)
def add_fermentation_step(
    profile_id: int, step: schemas.FermentationStepCreate, db: db_dependency
) -> schemas.FermentationStep:
    """Add a new step to an existing fermentation profile."""
    try:
        return fermentation_profile_service.add_step(db, profile_id, step)
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.put(
    "/fermentation-steps/{step_id}",
    response_model=schemas.FermentationStep,
    summary="Update a fermentation step",
    response_description="The updated fermentation step.",
)
def update_fermentation_step(
    step_id: int, step: schemas.FermentationStepUpdate, db: db_dependency
) -> schemas.FermentationStep:
    """Update an existing fermentation step."""
    try:
        return fermentation_profile_service.update_step(db, step_id, step)
    except FermentationProfileError as exc:
        raise _http_error(exc)


@router.delete(
    "/fermentation-steps/{step_id}",
    status_code=204,
    summary="Delete a fermentation step",
    response_description="No content on successful deletion.",
)
def delete_fermentation_step(step_id: int, db: db_dependency):
    """Delete a fermentation step."""
    try:
        fermentation_profile_service.delete_step(db, step_id)
    except FermentationProfileError as exc:
        raise _http_error(exc)
    return
