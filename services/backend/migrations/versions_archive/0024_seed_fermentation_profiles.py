"""Seed standard fermentation profiles (templates).

Revision ID: 0024_seed_ferm_prof
Revises: 0023_batch_ferm_prof
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa
from datetime import datetime


# revision identifiers, used by Alembic.
revision = "0024_seed_ferm_prof"
down_revision = "0023_batch_ferm_prof"
branch_labels = None
depends_on = None


TEMPLATES = [
    {
        "name": "Standard Ale (US-05 / Clean)",
        "description": "Clean ale profile with a gentle rise and optional cold crash (Inkbird-friendly).",
        "is_pressurized": False,
        "is_template": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 19.0,
                "duration_days": 5,
                "ramp_days": 0,
                "notes": "Hold 19°C during peak activity.",
            },
            {
                "step_order": 2,
                "name": "Finish / Cleanup",
                "step_type": "conditioning",
                "temperature": 21.0,
                "duration_days": 3,
                "ramp_days": 1,
                "notes": "Raise to 21°C to help cleanup.",
            },
            {
                "step_order": 3,
                "name": "Cold Crash",
                "step_type": "cold_crash",
                "temperature": 3.0,
                "duration_days": 2,
                "ramp_days": 2,
                "notes": "Cool slowly to reduce stress; skip if not needed.",
            },
        ],
    },
    {
        "name": "NEIPA (Warm Finish + Cold Crash)",
        "description": "NEIPA-friendly profile: warm finish for biotransformation, then cold crash.",
        "is_pressurized": False,
        "is_template": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 19.0,
                "duration_days": 4,
                "ramp_days": 0,
                "notes": "Start around 19°C.",
            },
            {
                "step_order": 2,
                "name": "Dry Hop / Warm Finish",
                "step_type": "conditioning",
                "temperature": 21.0,
                "duration_days": 3,
                "ramp_days": 0,
                "notes": "Hold 21°C; common dry hop window.",
            },
            {
                "step_order": 3,
                "name": "Cold Crash",
                "step_type": "cold_crash",
                "temperature": 3.0,
                "duration_days": 2,
                "ramp_days": 1,
                "notes": "Optional.",
            },
        ],
    },
    {
        "name": "Traditional Lager (Diacetyl Rest + Lagering)",
        "description": "Classic lager schedule with diacetyl rest and extended lagering.",
        "is_pressurized": False,
        "is_template": True,
        "steps": [
            {
                "step_order": 1,
                "name": "Primary",
                "step_type": "primary",
                "temperature": 10.0,
                "duration_days": 14,
                "ramp_days": 0,
                "notes": "Hold 9–11°C.",
            },
            {
                "step_order": 2,
                "name": "Diacetyl Rest",
                "step_type": "diacetyl_rest",
                "temperature": 18.0,
                "duration_days": 2,
                "ramp_days": 2,
                "notes": "Raise slowly; extend if needed.",
            },
            {
                "step_order": 3,
                "name": "Lagering",
                "step_type": "lagering",
                "temperature": 2.0,
                "duration_days": 28,
                "ramp_days": 3,
                "notes": "Hold near 0–2°C.",
            },
        ],
    },
]


def upgrade():
    bind = op.get_bind()

    existing = bind.execute(
        sa.text("SELECT 1 FROM fermentation_profiles LIMIT 1")
    ).fetchone()
    if existing:
        return

    now = datetime.utcnow()

    for profile in TEMPLATES:
        res = bind.execute(
            sa.text(
                """
                INSERT INTO fermentation_profiles (
                  name,
                  description,
                  is_pressurized,
                  is_template,
                  created_at,
                  updated_at
                ) VALUES (
                  :name,
                  :description,
                  :is_pressurized,
                  :is_template,
                  :created_at,
                  :updated_at
                )
                RETURNING id
                """
            ),
            {
                "name": profile["name"],
                "description": profile.get("description"),
                "is_pressurized": profile.get("is_pressurized", False),
                "is_template": profile.get("is_template", True),
                "created_at": now,
                "updated_at": now,
            },
        ).fetchone()

        profile_id = int(res[0])

        for step in profile.get("steps", []):
            bind.execute(
                sa.text(
                    """
                    INSERT INTO fermentation_steps (
                      fermentation_profile_id,
                      step_order,
                      name,
                      step_type,
                      temperature,
                      duration_days,
                      ramp_days,
                      pressure_psi,
                      notes,
                      created_at
                    ) VALUES (
                      :fermentation_profile_id,
                      :step_order,
                      :name,
                      :step_type,
                      :temperature,
                      :duration_days,
                      :ramp_days,
                      :pressure_psi,
                      :notes,
                      :created_at
                    )
                    """
                ),
                {
                    "fermentation_profile_id": profile_id,
                    "step_order": int(step["step_order"]),
                    "name": step.get("name"),
                    "step_type": step.get("step_type", "primary"),
                    "temperature": step.get("temperature"),
                    "duration_days": step.get("duration_days"),
                    "ramp_days": step.get("ramp_days", 0),
                    "pressure_psi": step.get("pressure_psi"),
                    "notes": step.get("notes"),
                    "created_at": now,
                },
            )


def downgrade():
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            DELETE FROM fermentation_steps
            WHERE fermentation_profile_id IN (
              SELECT id FROM fermentation_profiles WHERE name IN :names
            )
            """
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": [p["name"] for p in TEMPLATES]},
    )
    bind.execute(
        sa.text("DELETE FROM fermentation_profiles WHERE name IN :names").bindparams(
            sa.bindparam("names", expanding=True)
        ),
        {"names": [p["name"] for p in TEMPLATES]},
    )

