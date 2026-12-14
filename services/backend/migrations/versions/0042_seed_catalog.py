"""Seed the starter catalog: target water profiles and fermentation templates (#219).

Carries the data that the archived seed revisions used to supply:

* ``0021_seed_target_water`` - 4 target water profiles
  (Balanced, Pilsen, Burton, Dublin).
* ``0024_seed_ferm_prof`` + ``0025_seed_press_ferm`` - 4 fermentation profile
  templates (Standard Ale, NEIPA, Traditional Lager, Pressure Ale) with their
  12 steps.

``0040_baseline`` is generated from ``Base.metadata`` and is therefore schema
only, so without this revision a from-scratch install would come up with an
empty catalog. That matters most for #360, where every install is a
from-scratch install.

Two deliberate design points (design note sections 1.5.1 and 1.7):

**It is a migration, not a boot-time seeder.** An "ensure exists" seeder called
on every start would restore every template the user deletes, forever. As a
revision it runs exactly once and a template the user later deletes stays
deleted.

**It always seeds when it runs, and it does not look at which database it is
pointed at.** The archived revisions guarded themselves ("skip if any
fermentation profile exists"), which is why live - with 27 profiles of its own
and 0 templates - would have been skipped by them. Whether live runs this
revision or is stamped past it is an operator decision, taken once, in the
adoption step that T2 adds; it is not a conditional hidden in here. A migration
that behaves differently depending on its target is unauditable, and that is the
bug class #219 exists to remove.

Revision ID: 0042_seed_catalog
Revises: 0041_schema_bookkeeping
Create Date: 2026-10-20
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0042_seed_catalog"
down_revision = "0041_schema_bookkeeping"
branch_labels = None
depends_on = None


# Ion figures in ppm, carried verbatim from 0021_seed_target_water.
TARGET_WATER_PROFILES = [
    {
        "name": "Balanced (Generic)",
        "description": "Balanced target profile suitable for many ales.",
        "style_category": "Balanced",
        "calcium": 50,
        "magnesium": 10,
        "sodium": 15,
        "chloride": 50,
        "sulfate": 50,
        "bicarbonate": 50,
        "is_default": True,
    },
    {
        "name": "Pilsen (Soft)",
        "description": "Soft target profile for pale lagers and delicate beers.",
        "style_category": "Soft",
        "calcium": 7,
        "magnesium": 2,
        "sodium": 2,
        "chloride": 5,
        "sulfate": 5,
        "bicarbonate": 15,
        "is_default": False,
    },
    {
        "name": "Burton (Hoppy)",
        "description": "High sulfate target profile for hop-forward IPAs.",
        "style_category": "Hoppy",
        "calcium": 150,
        "magnesium": 25,
        "sodium": 25,
        "chloride": 50,
        "sulfate": 300,
        "bicarbonate": 0,
        "is_default": False,
    },
    {
        "name": "Dublin (Stout)",
        "description": "Higher alkalinity target profile for dark beers.",
        "style_category": "Dark",
        "calcium": 120,
        "magnesium": 4,
        "sodium": 12,
        "chloride": 19,
        "sulfate": 53,
        "bicarbonate": 319,
        "is_default": False,
    },
]


# Carried verbatim from 0024_seed_ferm_prof (the first three) and
# 0025_seed_press_ferm (the last one).
FERMENTATION_TEMPLATES = [
    {
        "name": "Standard Ale (US-05 / Clean)",
        "description": (
            "Clean ale profile with a gentle rise and optional cold crash "
            "(Inkbird-friendly)."
        ),
        "is_pressurized": False,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 19.0,
                "duration_days": 5,
                "ramp_days": 0,
                "pressure_psi": None,
                "notes": "Hold 19°C during peak activity.",
            },
            {
                "step_order": 2,
                "name": "Finish / Cleanup",
                "step_type": "conditioning",
                "temperature": 21.0,
                "duration_days": 3,
                "ramp_days": 1,
                "pressure_psi": None,
                "notes": "Raise to 21°C to help cleanup.",
            },
            {
                "step_order": 3,
                "name": "Cold Crash",
                "step_type": "cold_crash",
                "temperature": 3.0,
                "duration_days": 2,
                "ramp_days": 2,
                "pressure_psi": None,
                "notes": "Cool slowly to reduce stress; skip if not needed.",
            },
        ],
    },
    {
        "name": "NEIPA (Warm Finish + Cold Crash)",
        "description": (
            "NEIPA-friendly profile: warm finish for biotransformation, then "
            "cold crash."
        ),
        "is_pressurized": False,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 19.0,
                "duration_days": 4,
                "ramp_days": 0,
                "pressure_psi": None,
                "notes": "Start around 19°C.",
            },
            {
                "step_order": 2,
                "name": "Dry Hop / Warm Finish",
                "step_type": "conditioning",
                "temperature": 21.0,
                "duration_days": 3,
                "ramp_days": 0,
                "pressure_psi": None,
                "notes": "Hold 21°C; common dry hop window.",
            },
            {
                "step_order": 3,
                "name": "Cold Crash",
                "step_type": "cold_crash",
                "temperature": 3.0,
                "duration_days": 2,
                "ramp_days": 1,
                "pressure_psi": None,
                "notes": "Optional.",
            },
        ],
    },
    {
        "name": "Traditional Lager (Diacetyl Rest + Lagering)",
        "description": (
            "Classic lager schedule with diacetyl rest and extended lagering."
        ),
        "is_pressurized": False,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 10.0,
                "duration_days": 14,
                "ramp_days": 0,
                "pressure_psi": None,
                "notes": "Hold 9–11°C.",
            },
            {
                "step_order": 2,
                "name": "Diacetyl Rest",
                "step_type": "diacetyl_rest",
                "temperature": 18.0,
                "duration_days": 2,
                "ramp_days": 2,
                "pressure_psi": None,
                "notes": "Raise slowly; extend if needed.",
            },
            {
                "step_order": 3,
                "name": "Lagering",
                "step_type": "lagering",
                "temperature": 2.0,
                "duration_days": 28,
                "ramp_days": 3,
                "pressure_psi": None,
                "notes": "Hold near 0–2°C.",
            },
        ],
    },
    {
        "name": "Pressure Ale (10–12 psi, US-05)",
        "description": (
            "Basic pressure-fermentation profile for clean ales (split into "
            "fermenters, spunding valve)."
        ),
        "is_pressurized": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary (Pressure)",
                "step_type": "primary",
                "temperature": 19.0,
                "duration_days": 5,
                "ramp_days": 0,
                "pressure_psi": 12.0,
                "notes": "Hold ~19°C at ~12 psi during peak fermentation.",
            },
            {
                "step_order": 2,
                "name": "Finish / Cleanup",
                "step_type": "conditioning",
                "temperature": 21.0,
                "duration_days": 2,
                "ramp_days": 1,
                "pressure_psi": 10.0,
                "notes": "Optional slight pressure reduction; warm finish.",
            },
            {
                "step_order": 3,
                "name": "Cold Crash (Keep Pressure)",
                "step_type": "cold_crash",
                "temperature": 3.0,
                "duration_days": 2,
                "ramp_days": 2,
                "pressure_psi": 10.0,
                "notes": (
                    "Maintain pressure to avoid oxygen ingress if possible."
                ),
            },
        ],
    },
]


_INSERT_WATER = sa.text(
    """
    INSERT INTO water (
      name, description, profile_type, style_category,
      calcium, magnesium, sodium, chloride, sulfate, bicarbonate,
      ph, total_alkalinity, residual_alkalinity,
      is_default, is_custom
    ) VALUES (
      :name, :description, 'target', :style_category,
      :calcium, :magnesium, :sodium, :chloride, :sulfate, :bicarbonate,
      NULL, NULL, NULL,
      :is_default, false
    )
    """
)

_INSERT_PROFILE = sa.text(
    """
    INSERT INTO fermentation_profiles (
      name, description, is_pressurized, is_template
    ) VALUES (
      :name, :description, :is_pressurized, true
    )
    RETURNING id
    """
)

_INSERT_STEP = sa.text(
    """
    INSERT INTO fermentation_steps (
      fermentation_profile_id, step_order, name, step_type,
      temperature, duration_days, ramp_days, pressure_psi, notes
    ) VALUES (
      :fermentation_profile_id, :step_order, :name, :step_type,
      :temperature, :duration_days, :ramp_days, :pressure_psi, :notes
    )
    """
)


def upgrade() -> None:
    bind = op.get_bind()

    # created_at / updated_at are NOT NULL with a server default on both
    # tables, so they are left to the database rather than stamped here.
    for profile in TARGET_WATER_PROFILES:
        bind.execute(_INSERT_WATER, profile)

    for template in FERMENTATION_TEMPLATES:
        profile_id = bind.execute(
            _INSERT_PROFILE,
            {
                "name": template["name"],
                "description": template["description"],
                "is_pressurized": template["is_pressurized"],
            },
        ).scalar_one()

        for step in template["steps"]:
            bind.execute(
                _INSERT_STEP,
                dict(step, fermentation_profile_id=profile_id),
            )


def downgrade() -> None:
    bind = op.get_bind()

    template_names = [t["name"] for t in FERMENTATION_TEMPLATES]
    water_names = [p["name"] for p in TARGET_WATER_PROFILES]

    # Steps first: the FK is ON DELETE CASCADE, but being explicit keeps the
    # downgrade readable and works the same if that ever changes.
    bind.execute(
        sa.text(
            """
            DELETE FROM fermentation_steps
            WHERE fermentation_profile_id IN (
              SELECT id FROM fermentation_profiles
              WHERE is_template = true AND name IN :names
            )
            """
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": template_names},
    )
    bind.execute(
        sa.text(
            "DELETE FROM fermentation_profiles "
            "WHERE is_template = true AND name IN :names"
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": template_names},
    )
    # Narrowed the same way the fermentation deletes are narrowed by
    # is_template: a target profile attached to a recipe, or one the user
    # created, is not something this migration inserted, even if it happens to
    # carry a catalog name. Live has 49 target rows, every one of them
    # recipe-attached, so without recipe_id IS NULL a downgrade could delete a
    # recipe's own water target. These three predicates are exactly the values
    # the upgrade above writes.
    bind.execute(
        sa.text(
            "DELETE FROM water WHERE profile_type = 'target' "
            "AND recipe_id IS NULL AND is_custom = false AND name IN :names"
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": water_names},
    )
