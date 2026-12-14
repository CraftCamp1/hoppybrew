"""Seed pressurized fermentation profile templates.

Revision ID: 0025_seed_press_ferm
Revises: 0024_seed_ferm_prof
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa
from datetime import datetime


# revision identifiers, used by Alembic.
revision = "0025_seed_press_ferm"
down_revision = "0024_seed_ferm_prof"
branch_labels = None
depends_on = None


PRESSURE_TEMPLATES = [
    {
        "name": "Pressure Ale (10–12 psi, US-05)",
        "description": "Basic pressure-fermentation profile for clean ales (split into fermenters, spunding valve).",
        "is_pressurized": True,
        "is_template": True,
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
                "notes": "Maintain pressure to avoid oxygen ingress if possible.",
            },
        ],
    }
]


def upgrade():
    bind = op.get_bind()

    # Insert templates only if they don't already exist by name.
    now = datetime.utcnow()
    for profile in PRESSURE_TEMPLATES:
        exists = bind.execute(
            sa.text(
                "SELECT 1 FROM fermentation_profiles WHERE lower(name)=:name LIMIT 1"
            ),
            {"name": profile["name"].lower()},
        ).fetchone()
        if exists:
            continue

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
                "is_pressurized": profile.get("is_pressurized", True),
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
        {"names": [p["name"] for p in PRESSURE_TEMPLATES]},
    )
    bind.execute(
        sa.text("DELETE FROM fermentation_profiles WHERE name IN :names").bindparams(
            sa.bindparam("names", expanding=True)
        ),
        {"names": [p["name"] for p in PRESSURE_TEMPLATES]},
    )

