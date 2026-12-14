"""Tests for the one seed that stayed startup code (#219).

``ensure_default_source_water`` replaced a 40-line inline block in the lifespan
that seeded the RO profile *and* the catalog. The catalog moved to the
``0042_seed_catalog`` migration, so these tests also pin the narrowing: this
function must seed exactly one row and nothing else.
"""

import logging

import Database.Models as models
from modules.seed_catalog import (
    RO_PROFILE_NAME,
    ensure_default_source_water,
)


def _source_profiles(db):
    return (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.profile_type == "source")
        .all()
    )


def test_seeds_ro_profile_when_database_is_empty(db_session):
    assert ensure_default_source_water(db_session) is True

    profiles = _source_profiles(db_session)
    assert len(profiles) == 1
    seeded = profiles[0]
    assert seeded.name == RO_PROFILE_NAME
    assert seeded.is_default is True
    assert seeded.is_custom is False
    # Neutral water: every ion is genuinely zero here, which is the one place
    # a 0 is the real value rather than a missing one.
    assert [
        seeded.calcium,
        seeded.magnesium,
        seeded.sodium,
        seeded.chloride,
        seeded.sulfate,
        seeded.bicarbonate,
    ] == [0, 0, 0, 0, 0, 0]


def test_is_a_no_op_when_the_ro_profile_already_exists(db_session):
    assert ensure_default_source_water(db_session) is True
    seeded_id = _source_profiles(db_session)[0].id

    assert ensure_default_source_water(db_session) is False

    profiles = _source_profiles(db_session)
    assert len(profiles) == 1
    assert profiles[0].id == seeded_id


def test_is_a_no_op_when_another_source_profile_is_the_default(db_session):
    """The user's own default must not be shadowed by a second default.

    Someone who entered their tap water and flagged it default has a working
    water calculator; adding RO alongside it would give the table two defaults.
    """
    db_session.add(
        models.WaterProfiles(
            name="Bergen Tap",
            profile_type="source",
            calcium=15,
            magnesium=2,
            sodium=6,
            chloride=8,
            sulfate=4,
            bicarbonate=20,
            is_default=True,
        )
    )
    db_session.commit()

    assert ensure_default_source_water(db_session) is False

    profiles = _source_profiles(db_session)
    assert len(profiles) == 1
    assert profiles[0].name == "Bergen Tap"


def test_seeds_alongside_a_non_default_source_profile(db_session):
    """A source profile that is not the default does not satisfy the invariant.

    Nothing is marked default, so the water calculator has no starting point
    and the RO profile is still needed.
    """
    db_session.add(
        models.WaterProfiles(
            name="Well Water",
            profile_type="source",
            calcium=40,
            magnesium=8,
            sodium=10,
            chloride=12,
            sulfate=15,
            bicarbonate=90,
            is_default=False,
        )
    )
    db_session.commit()

    assert ensure_default_source_water(db_session) is True

    names = sorted(p.name for p in _source_profiles(db_session))
    assert names == ["Reverse Osmosis (RO)", "Well Water"]


def test_does_not_seed_target_profiles_or_templates(db_session):
    """The narrowing, pinned.

    The block this replaced used to seed the catalog too. If that ever creeps
    back in, every template the user deletes starts coming back on restart -
    which is the whole reason 0042_seed_catalog is a migration.
    """
    ensure_default_source_water(db_session)

    targets = (
        db_session.query(models.WaterProfiles)
        .filter(models.WaterProfiles.profile_type == "target")
        .count()
    )
    assert targets == 0
    assert db_session.query(models.FermentationProfiles).count() == 0
    assert db_session.query(models.FermentationSteps).count() == 0


def test_accepts_an_injected_logger(db_session, caplog):
    logger = logging.getLogger("hoppybrew.test.seed_catalog")
    with caplog.at_level(logging.INFO, logger=logger.name):
        ensure_default_source_water(db_session, logger=logger)

    assert "Default RO water profile seeded" in caplog.text
