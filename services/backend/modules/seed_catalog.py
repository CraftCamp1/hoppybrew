"""Startup seeding for the one water profile the app cannot work without.

Everything else that used to be seeded at boot - the 4 target water profiles and
the 4 fermentation profile templates - moved to the ``0042_seed_catalog``
migration in #219, so that a template the user deletes stays deleted. A
boot-time "ensure exists" seeder would put it back on the next restart.

The RO source profile is different in kind, and that is why it stays here. It is
an invariant rather than a catalog entry: the water calculator cannot produce a
number without *a* source profile to start from, so re-creating it when it is
missing is the correct behaviour rather than a surprise. It is also what a user
who has deleted every source profile actually needs.
"""

from __future__ import annotations

import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

import Database.Models as models

RO_PROFILE_NAME = "Reverse Osmosis (RO)"
RO_PROFILE_DESCRIPTION = "Neutral/RO source water (0 ppm ions)."


def ensure_default_source_water(
    db: Session, logger: logging.Logger | None = None
) -> bool:
    """Make sure a default source water profile exists.

    No-op when the database already has a usable source profile: either one
    flagged ``is_default``, or one named "Reverse Osmosis (RO)". Otherwise
    inserts the neutral RO profile and makes it the default.

    Returns True if a profile was inserted, False if nothing was needed, so
    callers and tests can tell the two apart without re-querying.
    """
    log = logger or logging.getLogger(__name__)

    existing = (
        db.query(models.WaterProfiles)
        .filter(
            models.WaterProfiles.profile_type == "source",
            (
                models.WaterProfiles.is_default.is_(True)
                | (
                    func.lower(models.WaterProfiles.name)
                    == RO_PROFILE_NAME.lower()
                )
            ),
        )
        .first()
    )
    if existing is not None:
        return False

    log.info("Seeding default RO water profile")
    db.add(
        models.WaterProfiles(
            name=RO_PROFILE_NAME,
            description=RO_PROFILE_DESCRIPTION,
            profile_type="source",
            calcium=0,
            magnesium=0,
            sodium=0,
            chloride=0,
            sulfate=0,
            bicarbonate=0,
            ph=7.0,
            is_default=True,
            is_custom=False,
        )
    )
    db.commit()
    log.info("Default RO water profile seeded")
    return True
