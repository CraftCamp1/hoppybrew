"""Mash profile service layer (#305).

Mash profiles and their steps: the built-in templates and creating a profile
from one, profile create / read / update / delete with the unique-name rule
(#224), and step create / read / update / delete. Extracted from
``api/endpoints/mash_profiles.py``, which now only parses requests, calls in
here and maps the errors below to HTTP (the "thin routers + service layer"
pattern; see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. A taken name is two classes
because it has always been two answers: ``MashProfileNameTaken`` is the
pre-check (400) and ``MashProfileNameConflict`` is the database's
``uq_mash_name`` closing behind it (409). Who owns a new profile is the
caller's to say (``owner_id``); the router reads it off the token.

A profile written here always has a name (#611): ``MashProfileNameRequired``
when a create has none or an update would clear it. Rows stored without one
before that rule still read and can still be edited.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session

import Database.Models as models
import Database.Schemas as schemas
from Database.Schemas.mash_profiles import MASH_PROFILE_NAME_REQUIRED


class MashProfileError(Exception):
    """A request the mash profile service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class MashTemplateNotFound(MashProfileError):
    def __init__(self, template_id: str):
        super().__init__(f"Template '{template_id}' not found")


class MashProfileNotFound(MashProfileError):
    def __init__(self):
        super().__init__("Mash profile not found")


class MashStepNotFound(MashProfileError):
    def __init__(self):
        super().__init__("Mash step not found")


class MashProfileNameTaken(MashProfileError):
    """Another profile already has this name (the pre-check)."""

    def __init__(self, name: Optional[str]):
        super().__init__(f"Mash profile with name '{name}' already exists")


class MashProfileNameConflict(MashProfileError):
    """``uq_mash_name`` refused the write (the race behind the pre-check)."""

    def __init__(self, name: Optional[str]):
        super().__init__(f"Mash profile with name '{name}' already exists")


class MashProfileInUse(MashProfileError):
    """The delete hit an integrity error; the detail names its class."""


class MashProfileNameRequired(MashProfileError):
    """A create without a name, or an update that would clear it (#611).

    The request schemas refuse these first (``MashProfileCreate`` /
    ``MashProfileUpdate``); this is the service's own guard for any other
    caller, raised before anything is written.
    """

    def __init__(self):
        super().__init__(MASH_PROFILE_NAME_REQUIRED)


def _usable_name(name: Optional[str]) -> str:
    """``name`` trimmed, or ``MashProfileNameRequired`` if nothing is left."""
    trimmed = name.strip() if isinstance(name, str) else ""
    if not trimmed:
        raise MashProfileNameRequired()
    return trimmed


def _name_taken(
    db: Session, name: str, exclude_id: Optional[int] = None
) -> bool:
    """Whether another profile already has ``name`` (the pre-check)."""
    query = db.query(models.MashProfiles).filter(models.MashProfiles.name == name)
    if exclude_id is not None:
        query = query.filter(models.MashProfiles.id != exclude_id)
    return query.first() is not None


# Mash profile templates with common brewing profiles
MASH_TEMPLATES = [
    {
        "id": "single_infusion",
        "name": "Single Infusion - Medium Body",
        "description": "Standard single infusion mash for most ales. Targets medium body with good fermentability.",
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "Most common mash profile for ales. Simple and effective.",
        "steps": [
            {
                "name": "Saccharification Rest",
                "type": "Infusion",
                "step_temp": 66,
                "step_time": 60,
                "ramp_time": 2,
                "description": "Main conversion step at 66°C for balanced body and fermentability",
            },
            {
                "name": "Mash Out",
                "type": "Temperature",
                "step_temp": 76,
                "step_time": 10,
                "ramp_time": 5,
                "description": "Raise to 76°C to stop enzymatic activity and improve lautering",
            },
        ],
    },
    {
        "id": "step_mash",
        "name": "Step Mash - Full Body",
        "description": "Multi-step mash for fuller body beers like stouts and porters.",
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "Protein rest and higher saccharification temperature for fuller body.",
        "steps": [
            {
                "name": "Protein Rest",
                "type": "Infusion",
                "step_temp": 55,
                "step_time": 15,
                "ramp_time": 2,
                "description": "Protein rest at 55°C to improve head retention",
            },
            {
                "name": "Saccharification Rest",
                "type": "Temperature",
                "step_temp": 68,
                "step_time": 60,
                "ramp_time": 10,
                "description": "Higher temperature rest at 68°C for fuller body",
            },
            {
                "name": "Mash Out",
                "type": "Temperature",
                "step_temp": 76,
                "step_time": 10,
                "ramp_time": 5,
                "description": "Mash out at 76°C",
            },
        ],
    },
    {
        "id": "hochkurz",
        "name": "Hochkurz - Dry/Crisp",
        "description": "German hochkurz (high-short) mash for highly fermentable, dry beers.",
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "High temperature short mash for German lagers and pilsners. Creates dry, crisp beer.",
        "steps": [
            {
                "name": "Beta Glucan Rest",
                "type": "Infusion",
                "step_temp": 45,
                "step_time": 20,
                "ramp_time": 2,
                "description": "Beta glucan rest at 45°C for better lautering",
            },
            {
                "name": "High Temperature Rest",
                "type": "Temperature",
                "step_temp": 72,
                "step_time": 30,
                "ramp_time": 15,
                "description": "Short high-temperature rest at 72°C for quick conversion",
            },
            {
                "name": "Mash Out",
                "type": "Temperature",
                "step_temp": 76,
                "step_time": 10,
                "ramp_time": 5,
                "description": "Mash out at 76°C",
            },
        ],
    },
    {
        "id": "decoction",
        "name": "Traditional Decoction",
        "description": "Traditional three-decoction mash for authentic German lagers.",
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "Traditional decoction mash. Labor intensive but creates unique malt character.",
        "steps": [
            {
                "name": "Acid Rest",
                "type": "Infusion",
                "step_temp": 40,
                "step_time": 20,
                "ramp_time": 2,
                "description": "Acid rest at 40°C",
            },
            {
                "name": "Protein Rest",
                "type": "Decoction",
                "step_temp": 55,
                "step_time": 30,
                "ramp_time": 15,
                "decoction_amt": "30%",
                "description": "First decoction - protein rest at 55°C",
            },
            {
                "name": "Saccharification Rest 1",
                "type": "Decoction",
                "step_temp": 63,
                "step_time": 30,
                "ramp_time": 10,
                "decoction_amt": "30%",
                "description": "Second decoction - beta amylase rest at 63°C",
            },
            {
                "name": "Saccharification Rest 2",
                "type": "Decoction",
                "step_temp": 72,
                "step_time": 20,
                "ramp_time": 10,
                "decoction_amt": "30%",
                "description": "Third decoction - alpha amylase rest at 72°C",
            },
            {
                "name": "Mash Out",
                "type": "Temperature",
                "step_temp": 76,
                "step_time": 10,
                "ramp_time": 5,
                "description": "Mash out at 76°C",
            },
        ],
    },
    {
        "id": "light_lager",
        "name": "Light Lager - Highly Attenuative",
        "description": "Optimized for light lagers with high attenuation and crisp finish.",
        "grain_temp": 20,
        "tun_temp": 20,
        "sparge_temp": 76,
        "ph": 5.4,
        "notes": "Designed for light, crisp lagers with high fermentability.",
        "steps": [
            {
                "name": "Beta Amylase Rest",
                "type": "Infusion",
                "step_temp": 63,
                "step_time": 45,
                "ramp_time": 2,
                "description": "Extended beta amylase rest at 63°C for high fermentability",
            },
            {
                "name": "Alpha Amylase Rest",
                "type": "Temperature",
                "step_temp": 70,
                "step_time": 30,
                "ramp_time": 5,
                "description": "Brief alpha amylase rest at 70°C",
            },
            {
                "name": "Mash Out",
                "type": "Temperature",
                "step_temp": 76,
                "step_time": 10,
                "ramp_time": 5,
                "description": "Mash out at 76°C",
            },
        ],
    },
]


# ============================================================================
# Templates
# ============================================================================


def get_template(template_id: str) -> dict:
    """The template with this id, or ``MashTemplateNotFound``."""
    # Find the template
    template = next((t for t in MASH_TEMPLATES if t["id"] == template_id), None)

    if not template:
        raise MashTemplateNotFound(template_id)

    return template


def create_from_template(
    db: Session,
    template_id: str,
    custom_name: Optional[str] = None,
    owner_id: Optional[int] = None,
) -> Tuple[models.MashProfiles, dict]:
    """
    Create a new mash profile from a template. Returns the profile and the
    template it was made from.

    Args:
        template_id: ID of the template to use
        custom_name: Optional custom name for the profile (defaults to template name)
        owner_id: who the new profile belongs to (#447)
    """
    template = get_template(template_id)

    # The custom name, trimmed; none (or only spaces) is the template's name.
    profile_name = (custom_name or "").strip() or template["name"]

    if _name_taken(db, profile_name):
        raise MashProfileNameTaken(profile_name)

    # Create the mash profile
    profile_data = {
        "name": profile_name,
        "version": 1,
        "grain_temp": template["grain_temp"],
        "tun_temp": template["tun_temp"],
        "sparge_temp": template["sparge_temp"],
        "ph": template.get("ph"),
        "notes": template.get("notes", "")
        + f" (Created from template: {template['name']})",
        "display_grain_temp": f"{template['grain_temp']} °C",
        "display_tun_temp": f"{template['tun_temp']} °C",
        "display_sparge_temp": f"{template['sparge_temp']} °C",
        "owner_id": owner_id,
    }

    db_profile = models.MashProfiles(**profile_data)
    db.add(db_profile)
    # One transaction for the profile and its steps (#611): the flush gives
    # the steps their mash_id, and nothing is committed until both are in.
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise MashProfileNameConflict(profile_name) from exc

    # Create mash steps from template
    for step_data in template.get("steps", []):
        step = models.MashStep(
            name=step_data["name"],
            type=step_data["type"],
            step_temp=step_data["step_temp"],
            step_time=step_data["step_time"],
            ramp_time=step_data.get("ramp_time", 0),
            description=step_data.get("description", ""),
            decoction_amt=step_data.get("decoction_amt"),
            display_step_temp=f"{step_data['step_temp']} °C",
            mash_id=db_profile.id,
        )
        db.add(step)

    try:
        db.commit()
    except IntegrityError as exc:
        # uq_mash_name closes behind the pre-check, as in create_profile.
        db.rollback()
        raise MashProfileNameConflict(profile_name) from exc
    db.refresh(db_profile)

    return db_profile, template


# ============================================================================
# Mash profiles
# ============================================================================


def profile_list_query(db: Session) -> Query:
    """Every mash profile, by name. The router paginates it."""
    return db.query(models.MashProfiles).order_by(models.MashProfiles.name)


def get_profile(db: Session, profile_id: int) -> models.MashProfiles:
    """
    Get a specific mash profile by ID.
    """
    profile = (
        db.query(models.MashProfiles)
        .filter(models.MashProfiles.id == profile_id)
        .first()
    )

    if not profile:
        raise MashProfileNotFound()

    return profile


def create_profile(
    db: Session,
    profile: schemas.MashProfileBase,
    owner_id: Optional[int] = None,
) -> models.MashProfiles:
    """
    Create a new mash profile. It belongs to ``owner_id`` (#447), which the
    router takes from the token and never from the body.

    The name is required and trimmed (#611); ``MashProfileNameRequired`` if
    there is none.
    """
    name = _usable_name(profile.name)

    # Check if profile with same name already exists
    if _name_taken(db, name):
        raise MashProfileNameTaken(name)

    db_profile = models.MashProfiles(
        **{**profile.model_dump(), "name": name}, owner_id=owner_id
    )
    db.add(db_profile)
    try:
        db.commit()
    except IntegrityError as exc:
        # uq_mash_name (#224, migration 0047) makes the name a database rule,
        # so the pre-check above is no longer the only guard. This closes the
        # race between the two and keeps the violation off the 500 path.
        db.rollback()
        raise MashProfileNameConflict(name) from exc
    db.refresh(db_profile)

    return db_profile


def update_profile(
    db: Session, profile_id: int, profile_update: schemas.MashProfileBase
) -> models.MashProfiles:
    """
    Update an existing mash profile.

    The name may be left out, but a name that is sent must be usable (#611):
    ``MashProfileNameRequired`` instead of blanking the stored one. A profile
    stored without a name keeps working: edits that leave the name out pass.
    """
    profile = get_profile(db, profile_id)

    # Update only provided fields
    update_data = profile_update.model_dump(exclude_unset=True)
    if "name" in update_data:
        update_data["name"] = _usable_name(update_data["name"])

    # Check for name conflicts if name is being updated
    new_name = update_data.get("name")
    if new_name is not None and new_name != profile.name:
        if _name_taken(db, new_name, exclude_id=profile_id):
            raise MashProfileNameTaken(new_name)

    for key, value in update_data.items():
        if hasattr(profile, key):
            setattr(profile, key, value)

    try:
        db.commit()
    except IntegrityError as exc:
        # See create_profile: uq_mash_name closes behind the pre-check.
        db.rollback()
        raise MashProfileNameConflict(
            update_data.get('name', profile.name)
        ) from exc
    db.refresh(profile)

    return profile


def delete_profile(db: Session, profile_id: int) -> Tuple[int, Optional[str]]:
    """
    Delete a mash profile. Returns the id and name it had.

    The FK from mash_step.mash_id is ON DELETE CASCADE (see migration 0018),
    so child steps go away automatically. Recipes / batches reference mash
    with ON DELETE SET NULL, so they survive with a NULL mash reference.

    Any unexpected IntegrityError is ``MashProfileInUse`` (a 409) instead of
    a 500 so the caller sees an actionable message. Issue #44.
    """
    profile = get_profile(db, profile_id)

    profile_id_snapshot = profile.id
    profile_name_snapshot = profile.name

    # Belt-and-braces: explicitly clear child steps in the same transaction.
    # The cascade in the FK definition takes care of this DB-side, but doing
    # it here means the behaviour also works on databases that don't (yet)
    # have migration 0018 applied — useful while the rolling deploy is mid-flight.
    db.query(models.MashStep).filter(
        models.MashStep.mash_id == profile_id_snapshot
    ).delete(synchronize_session=False)

    db.delete(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise MashProfileInUse(
            "Mash profile is still referenced by another record and could not be "
            f"deleted ({exc.orig.__class__.__name__})."
        ) from exc

    return profile_id_snapshot, profile_name_snapshot


# ============================================================================
# Mash steps
# ============================================================================


def list_steps(db: Session, profile_id: int) -> List[models.MashStep]:
    """
    Get all mash steps for a specific mash profile.
    """
    # First verify the profile exists
    get_profile(db, profile_id)

    return (
        db.query(models.MashStep)
        .filter(models.MashStep.mash_id == profile_id)
        .order_by(models.MashStep.id)
        .all()
    )


def create_step(
    db: Session, profile_id: int, step: schemas.MashStepBase
) -> models.MashStep:
    """
    Add a new step to a mash profile.
    """
    # First verify the profile exists
    get_profile(db, profile_id)

    # Set the mash_id for the step
    step_data = step.model_dump()
    step_data["mash_id"] = profile_id

    db_step = models.MashStep(**step_data)
    db.add(db_step)
    db.commit()
    db.refresh(db_step)

    return db_step


def get_step(db: Session, step_id: int) -> models.MashStep:
    """The mash step with this id, or ``MashStepNotFound``."""
    step = db.query(models.MashStep).filter(models.MashStep.id == step_id).first()

    if not step:
        raise MashStepNotFound()

    return step


def update_step(
    db: Session, step_id: int, step_update: schemas.MashStepBase
) -> models.MashStep:
    """
    Update an existing mash step.
    """
    step = get_step(db, step_id)

    # Update only provided fields
    update_data = step_update.model_dump(exclude_unset=True, exclude={"mash_id"})
    for key, value in update_data.items():
        if hasattr(step, key):
            setattr(step, key, value)

    db.commit()
    db.refresh(step)

    return step


def delete_step(db: Session, step_id: int) -> models.MashStep:
    """
    Delete a mash step. Returns the deleted row, for the caller to name.
    """
    step = get_step(db, step_id)

    db.delete(step)
    db.commit()

    return step
