"""Fermentation profile service layer (#313).

Fermentation profiles and their steps: profile create (with its steps) /
read / update / delete with the unique-name rule (#224), and step create /
read / update / delete. Extracted from
``api/endpoints/fermentation_profiles.py``, which now only parses requests,
calls in here and maps the errors below to HTTP (the "thin routers + service
layer" pattern; see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. A taken name is refused twice
over, both as a 409 with the same sentence: ``FermentationProfileNameTaken``
is the pre-check, and ``FermentationProfileConflict`` is the database's
``uq_fermentation_profiles_name`` closing behind it (or any other integrity
violation on the write, with a general sentence). Who owns a new profile is
the caller's to say (``owner_id``); the router reads it off the token.
"""

from __future__ import annotations

from typing import Callable, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session, joinedload

import Database.Models as models
import Database.Schemas.fermentation_profiles as schemas
from modules import batch_annotations


class FermentationProfileError(Exception):
    """A request the fermentation profile service refuses; ``detail`` is the
    message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class FermentationProfileNotFound(FermentationProfileError):
    def __init__(self):
        super().__init__("Fermentation profile not found")


class FermentationStepNotFound(FermentationProfileError):
    def __init__(self):
        super().__init__("Fermentation step not found")


class FermentationProfileNameTaken(FermentationProfileError):
    """Another profile already has this name (the pre-check)."""

    def __init__(self, name: Optional[str]):
        super().__init__(name_conflict_detail(name))


class FermentationProfileConflict(FermentationProfileError):
    """The write hit an integrity violation and was rolled back."""


# Markers for a uq_fermentation_profiles_name violation, in both engines'
# wording: PostgreSQL names the index, SQLite names table.column.
_NAME_CONFLICT_MARKERS = (
    "uq_fermentation_profiles_name",
    "fermentation_profiles.name",
)


def _with_steps(query):
    """Apply joinedload to include steps in the query."""
    return query.options(joinedload(models.FermentationProfiles.steps))


def name_conflict_detail(name: str | None) -> str:
    return f"Fermentation profile with name '{name}' already exists"


def assert_name_available(
    db: Session, name: str | None, *, exclude_id: int | None = None
) -> None:
    """``FermentationProfileNameTaken`` if another profile already holds
    ``name``.

    ``uq_fermentation_profiles_name`` (#224, migration 0047) makes this a
    database rule. Without the pre-check the violation only surfaces as an
    IntegrityError, which the global handler turns into a 500 - so the user
    gets "Internal Server Error" for something they can fix themselves.
    """
    if name is None:
        return

    query = db.query(models.FermentationProfiles).filter(
        models.FermentationProfiles.name == name
    )
    if exclude_id is not None:
        query = query.filter(models.FermentationProfiles.id != exclude_id)

    if query.first() is not None:
        raise FermentationProfileNameTaken(name)


NameCheck = Callable[..., None]


def _raise_write_conflict(exc: Exception, db: Session, name: str | None) -> None:
    """Roll back a failed write; an integrity violation becomes
    ``FermentationProfileConflict``, naming the conflict when it is the name.
    Anything else is re-raised as it is.

    The pre-check above handles the case the user actually hits; this closes
    the race between it and the commit, and keeps any other integrity
    violation off the 500 path.
    """
    db.rollback()

    if isinstance(exc, IntegrityError):
        text = str(getattr(exc, "orig", exc))
        if any(marker in text for marker in _NAME_CONFLICT_MARKERS):
            detail = name_conflict_detail(name)
        else:
            detail = "Fermentation profile conflicts with existing data"
        raise FermentationProfileConflict(detail) from exc

    raise exc


# ============================================================================
# Profiles
# ============================================================================


def profile_count(db: Session) -> int:
    """How many profiles there are, counted on a clean query (no eager-load
    joins, which would inflate the count)."""
    return db.query(models.FermentationProfiles).count()


def profile_list_query(db: Session) -> Query:
    """Every profile with its steps. The router paginates it."""
    return _with_steps(db.query(models.FermentationProfiles))


def get_profile(db: Session, profile_id: int) -> models.FermentationProfiles:
    """A specific fermentation profile by ID, with its steps loaded."""
    profile = (
        _with_steps(db.query(models.FermentationProfiles))
        .filter(models.FermentationProfiles.id == profile_id)
        .first()
    )
    if not profile:
        raise FermentationProfileNotFound()
    return profile


def _find_profile(db: Session, profile_id: int) -> models.FermentationProfiles:
    """The profile without eager-loading its steps."""
    profile = (
        db.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.id == profile_id)
        .first()
    )
    if not profile:
        raise FermentationProfileNotFound()
    return profile


def create_profile(
    db: Session,
    profile: schemas.FermentationProfileCreate,
    owner_id: Optional[int] = None,
    *,
    name_check: NameCheck = assert_name_available,
) -> models.FermentationProfiles:
    """Create a new fermentation profile with optional steps.

    The name is unique (``uq_fermentation_profiles_name``, #224), so a
    duplicate is refused naming the clash. ``name_check`` is the pre-check;
    the router hands in its own so a test can switch it off and reach the
    database's net.

    It belongs to ``owner_id`` (#447), which the router takes from the token
    and never from the body.
    """
    name_check(db, profile.name)

    # Create the profile
    db_profile = models.FermentationProfiles(
        name=profile.name,
        description=profile.description,
        is_pressurized=profile.is_pressurized,
        is_template=profile.is_template,
        owner_id=owner_id,
    )
    db.add(db_profile)
    try:
        db.flush()  # Get the profile ID before adding steps

        # Create the steps if provided
        if profile.steps:
            for step_data in profile.steps:
                db_step = models.FermentationSteps(
                    fermentation_profile_id=db_profile.id,
                    step_order=step_data.step_order,
                    name=step_data.name,
                    step_type=step_data.step_type,
                    temperature=step_data.temperature,
                    duration_days=step_data.duration_days,
                    ramp_days=step_data.ramp_days,
                    pressure_psi=step_data.pressure_psi,
                    notes=step_data.notes,
                )
                db.add(db_step)

        db.commit()
    except Exception as exc:
        _raise_write_conflict(exc, db, profile.name)

    db.refresh(db_profile)

    # Fetch with relationships loaded
    result = (
        _with_steps(db.query(models.FermentationProfiles))
        .filter(models.FermentationProfiles.id == db_profile.id)
        .first()
    )
    return result


def update_profile(
    db: Session,
    profile_id: int,
    profile: schemas.FermentationProfileUpdate,
    *,
    name_check: NameCheck = assert_name_available,
) -> models.FermentationProfiles:
    """Update an existing fermentation profile.

    Renaming onto a name another profile already holds is refused, for the
    same reason as on create.
    """
    db_profile = _find_profile(db, profile_id)

    # Update only provided fields
    update_data = profile.model_dump(exclude_unset=True)

    if "name" in update_data and update_data["name"] != db_profile.name:
        name_check(db, update_data["name"], exclude_id=profile_id)

    # Settle the name for the conflict message *now*, while the session is
    # still clean. Reading it off the ORM object inside the except block would
    # lazy-load against a session whose flush has already failed, and raise
    # PendingRollbackError before the handler could answer 409 - which is the
    # one case the net exists for.
    attempted_name = update_data.get("name", db_profile.name)

    for field, value in update_data.items():
        setattr(db_profile, field, value)

    try:
        db.commit()
    except Exception as exc:
        _raise_write_conflict(exc, db, attempted_name)

    db.refresh(db_profile)

    # Fetch with relationships loaded
    result = (
        _with_steps(db.query(models.FermentationProfiles))
        .filter(models.FermentationProfiles.id == profile_id)
        .first()
    )
    return result


def delete_profile(db: Session, profile_id: int) -> None:
    """Delete a fermentation profile and all its steps (cascade).

    A batch on it is left without a profile -- what the foreign key's
    ``ON DELETE SET NULL`` does too, done here so the batch's plan notes can
    follow in the same transaction (#672).
    """
    db_profile = _find_profile(db, profile_id)

    batches = (
        db.query(models.Batches)
        .filter(models.Batches.fermentation_profile_id == profile_id)
        .all()
    )
    for batch in batches:
        batch.fermentation_profile_id = None
    db.delete(db_profile)
    db.flush()
    for batch in batches:
        if batch.fermentation_started_at is not None:
            batch_annotations.sync_plan_notes(db, batch)
    db.commit()


# ============================================================================
# Steps
# ============================================================================


def list_steps(db: Session, profile_id: int) -> List[models.FermentationSteps]:
    """All steps of a profile, in ``step_order``."""
    # Verify profile exists
    _find_profile(db, profile_id)

    steps = (
        db.query(models.FermentationSteps)
        .filter(models.FermentationSteps.fermentation_profile_id == profile_id)
        .order_by(models.FermentationSteps.step_order)
        .all()
    )
    return steps


def add_step(
    db: Session, profile_id: int, step: schemas.FermentationStepCreate
) -> models.FermentationSteps:
    """Add a new step to an existing fermentation profile."""
    # Verify profile exists
    _find_profile(db, profile_id)

    db_step = models.FermentationSteps(
        fermentation_profile_id=profile_id,
        step_order=step.step_order,
        name=step.name,
        step_type=step.step_type,
        temperature=step.temperature,
        duration_days=step.duration_days,
        ramp_days=step.ramp_days,
        pressure_psi=step.pressure_psi,
        notes=step.notes,
    )
    db.add(db_step)
    # The plan notes of the batches on this profile follow (#672).
    batch_annotations.sync_profile_batches(db, profile_id)
    db.commit()
    db.refresh(db_step)
    return db_step


def get_step(db: Session, step_id: int) -> models.FermentationSteps:
    db_step = (
        db.query(models.FermentationSteps)
        .filter(models.FermentationSteps.id == step_id)
        .first()
    )

    if not db_step:
        raise FermentationStepNotFound()

    return db_step


def update_step(
    db: Session, step_id: int, step: schemas.FermentationStepUpdate
) -> models.FermentationSteps:
    """Update an existing fermentation step."""
    db_step = get_step(db, step_id)

    # Update only provided fields
    update_data = step.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_step, field, value)

    batch_annotations.sync_profile_batches(db, db_step.fermentation_profile_id)
    db.commit()
    db.refresh(db_step)
    return db_step


def delete_step(db: Session, step_id: int) -> None:
    """Delete a fermentation step."""
    db_step = get_step(db, step_id)
    profile_id = db_step.fermentation_profile_id

    db.delete(db_step)
    batch_annotations.sync_profile_batches(db, profile_id)
    db.commit()
