"""Tests for the 0042_seed_catalog data migration (#219).

Run against the SQLite test engine by binding Alembic's operations proxy to the
session's connection, so the migration body under test is the shipped one
rather than a copy. The PostgreSQL proof - a fresh database through
``alembic upgrade head``, and a restored copy of live through the adoption
sequence - is on the task report; this is the fast regression net.
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations

import Database.Models as models

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "0042_seed_catalog.py"
)

EXPECTED_WATER_PROFILES = [
    "Balanced (Generic)",
    "Burton (Hoppy)",
    "Dublin (Stout)",
    "Pilsen (Soft)",
]

EXPECTED_TEMPLATES = [
    "NEIPA (Warm Finish + Cold Crash)",
    "Pressure Ale (10–12 psi, US-05)",
    "Standard Ale (US-05 / Clean)",
    "Traditional Lager (Diacetyl Rest + Lagering)",
]


@pytest.fixture(scope="module")
def migration():
    spec = importlib.util.spec_from_file_location(
        "hoppybrew_migration_0042_seed_catalog", MIGRATION_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(migration, db_session, direction="upgrade"):
    context = MigrationContext.configure(db_session.connection())
    with Operations.context(context):
        getattr(migration, direction)()
    db_session.commit()


def _targets(db_session):
    return (
        db_session.query(models.WaterProfiles)
        .filter(models.WaterProfiles.profile_type == "target")
        .all()
    )


def test_seeds_four_target_water_profiles(migration, db_session):
    _run(migration, db_session)

    targets = _targets(db_session)
    assert sorted(p.name for p in targets) == EXPECTED_WATER_PROFILES
    # Standalone catalog entries: not attached to a recipe, so they show up in
    # the water profile picker rather than inside one recipe.
    assert all(p.recipe_id is None for p in targets)
    assert all(p.is_custom is False for p in targets)
    # Exactly one default, so the picker has an unambiguous starting point.
    assert [p.name for p in targets if p.is_default] == ["Balanced (Generic)"]


def test_target_water_ion_values_match_the_archived_seed(migration, db_session):
    """Burton is the one with teeth: 300 ppm sulfate is what makes it Burton.

    Values carried from the archived 0021_seed_target_water. Getting an ion
    wrong here would silently skew every salt addition the water calculator
    suggests for that profile.
    """
    _run(migration, db_session)

    burton = next(p for p in _targets(db_session) if p.name == "Burton (Hoppy)")
    assert (
        int(burton.calcium),
        int(burton.magnesium),
        int(burton.sodium),
        int(burton.chloride),
        int(burton.sulfate),
        int(burton.bicarbonate),
    ) == (150, 25, 25, 50, 300, 0)

    dublin = next(p for p in _targets(db_session) if p.name == "Dublin (Stout)")
    assert int(dublin.bicarbonate) == 319


def test_seeds_four_fermentation_templates_with_their_steps(migration, db_session):
    _run(migration, db_session)

    profiles = db_session.query(models.FermentationProfiles).all()
    assert sorted(p.name for p in profiles) == EXPECTED_TEMPLATES
    assert all(p.is_template is True for p in profiles)
    assert [p.name for p in profiles if p.is_pressurized] == [
        "Pressure Ale (10–12 psi, US-05)"
    ]

    assert db_session.query(models.FermentationSteps).count() == 12
    for profile in profiles:
        steps = sorted(profile.steps, key=lambda s: s.step_order)
        assert [s.step_order for s in steps] == [1, 2, 3]
        assert all(s.fermentation_profile_id == profile.id for s in steps)


def test_lager_template_keeps_its_diacetyl_rest_and_lagering_steps(
    migration, db_session
):
    """The schedule is the point of the template, so pin one end to end."""
    _run(migration, db_session)

    lager = next(
        p
        for p in db_session.query(models.FermentationProfiles).all()
        if p.name.startswith("Traditional Lager")
    )
    steps = sorted(lager.steps, key=lambda s: s.step_order)
    assert [s.step_type for s in steps] == [
        "primary",
        "diacetyl_rest",
        "lagering",
    ]
    assert [float(s.temperature) for s in steps] == [10.0, 18.0, 2.0]
    assert [s.duration_days for s in steps] == [14, 2, 28]


def test_pressure_template_carries_its_psi_values(migration, db_session):
    _run(migration, db_session)

    pressure = next(
        p
        for p in db_session.query(models.FermentationProfiles).all()
        if p.is_pressurized
    )
    steps = sorted(pressure.steps, key=lambda s: s.step_order)
    assert [float(s.pressure_psi) for s in steps] == [12.0, 10.0, 10.0]


def test_seeds_even_when_the_database_already_has_profiles(migration, db_session):
    """The archived seeds guarded themselves; this one must not.

    ``0024_seed_ferm_prof`` returned early if *any* fermentation profile
    existed, which is why live - 27 profiles of its own, 0 templates - would
    have been skipped by it. The decision about whether live gets these rows
    belongs to the adoption step (T2), taken once, not to a conditional inside
    the migration. So seeding must be unconditional: 8 catalog rows in, every
    time it runs (design note section 1.5.1).
    """
    db_session.add(
        models.FermentationProfiles(
            name="Alice's house ale schedule",
            is_template=False,
        )
    )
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
        )
    )
    db_session.commit()

    _run(migration, db_session)

    assert len(_targets(db_session)) == 4
    assert db_session.query(models.FermentationProfiles).count() == 5
    templates = (
        db_session.query(models.FermentationProfiles)
        .filter(models.FermentationProfiles.is_template.is_(True))
        .count()
    )
    assert templates == 4

    # The user's own rows are untouched: additive only.
    house = (
        db_session.query(models.FermentationProfiles)
        .filter(
            models.FermentationProfiles.name == "Alice's house ale schedule"
        )
        .one()
    )
    assert house.is_template is False


def test_downgrade_removes_exactly_what_upgrade_added(migration, db_session):
    """Only the 8 catalog rows go, and only because this migration added them.

    The name-collision case has teeth: a recipe's own target water profile may
    legitimately be called "Burton (Hoppy)", and deleting it would take a
    recipe's water chemistry with it. So the delete is narrowed to exactly the
    values the upgrade writes - standalone (``recipe_id IS NULL``) and
    non-custom - in the same way the fermentation deletes are narrowed by
    ``is_template``. Live has 49 target profiles and every one of them is
    attached to a recipe.
    """
    db_session.add(
        models.FermentationProfiles(
            name="Alice's house ale schedule",
            is_template=False,
        )
    )
    recipe = models.Recipes(name="Alice's Burton IPA")
    db_session.add(recipe)
    db_session.flush()
    db_session.add(
        models.WaterProfiles(
            name="Burton (Hoppy)",
            profile_type="target",
            recipe_id=recipe.id,
            is_custom=True,
            calcium=140,
            magnesium=20,
            sodium=20,
            chloride=45,
            sulfate=280,
            bicarbonate=0,
        )
    )
    db_session.commit()

    _run(migration, db_session)
    # Two "Burton (Hoppy)" target rows now: the recipe's own and the catalog's.
    assert len(_targets(db_session)) == 5

    _run(migration, db_session, direction="downgrade")

    surviving = _targets(db_session)
    assert [p.name for p in surviving] == ["Burton (Hoppy)"]
    assert surviving[0].recipe_id == recipe.id
    assert surviving[0].is_custom is True

    assert db_session.query(models.FermentationSteps).count() == 0
    remaining = db_session.query(models.FermentationProfiles).all()
    assert [p.name for p in remaining] == ["Alice's house ale schedule"]
