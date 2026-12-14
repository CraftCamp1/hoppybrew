"""Seed a small set of standard target water profiles.

Revision ID: 0021_seed_target_water
Revises: 0020_batch_water_prof
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa
from datetime import datetime


# revision identifiers, used by Alembic.
revision = "0021_seed_target_water"
down_revision = "0020_batch_water_prof"
branch_labels = None
depends_on = None


TARGET_PROFILES = [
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


def upgrade():
    bind = op.get_bind()

    has_targets = bind.execute(
        sa.text("SELECT 1 FROM water WHERE profile_type = 'target' LIMIT 1")
    ).fetchone()
    if has_targets:
        return

    now = datetime.utcnow()
    for profile in TARGET_PROFILES:
        bind.execute(
            sa.text(
                """
                INSERT INTO water (
                  name,
                  description,
                  profile_type,
                  style_category,
                  calcium,
                  magnesium,
                  sodium,
                  chloride,
                  sulfate,
                  bicarbonate,
                  ph,
                  total_alkalinity,
                  residual_alkalinity,
                  is_default,
                  is_custom,
                  created_at,
                  updated_at
                ) VALUES (
                  :name,
                  :description,
                  'target',
                  :style_category,
                  :calcium,
                  :magnesium,
                  :sodium,
                  :chloride,
                  :sulfate,
                  :bicarbonate,
                  NULL,
                  NULL,
                  NULL,
                  :is_default,
                  false,
                  :created_at,
                  :updated_at
                )
                """
            ),
            {
                "name": profile["name"],
                "description": profile["description"],
                "style_category": profile["style_category"],
                "calcium": profile["calcium"],
                "magnesium": profile["magnesium"],
                "sodium": profile["sodium"],
                "chloride": profile["chloride"],
                "sulfate": profile["sulfate"],
                "bicarbonate": profile["bicarbonate"],
                "is_default": profile["is_default"],
                "created_at": now,
                "updated_at": now,
            },
        )


def downgrade():
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            DELETE FROM water
            WHERE profile_type = 'target'
              AND name IN :names
            """
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": [p["name"] for p in TARGET_PROFILES]},
    )

