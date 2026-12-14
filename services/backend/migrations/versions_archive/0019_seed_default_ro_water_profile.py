"""Seed default RO (neutral) water profile.

Revision ID: 0019_seed_ro_water
Revises: 0018_batch_yeast_calc
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa
from datetime import datetime


# revision identifiers, used by Alembic.
revision = "0019_seed_ro_water"
down_revision = "0018b_water_columns"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()

    existing = bind.execute(
        sa.text(
            "SELECT id, is_default FROM water WHERE lower(name) = :name AND profile_type = 'source' LIMIT 1"
        ),
        {"name": "reverse osmosis (ro)"},
    ).fetchone()

    if existing:
        return

    has_source_default = bind.execute(
        sa.text(
            "SELECT 1 FROM water WHERE profile_type = 'source' AND is_default = true LIMIT 1"
        )
    ).fetchone()

    now = datetime.utcnow()

    bind.execute(
        sa.text(
            """
            INSERT INTO water (
              name,
              description,
              profile_type,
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
              'source',
              0, 0, 0, 0, 0, 0,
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
            "name": "Reverse Osmosis (RO)",
            "description": "Neutral/RO source water (0 ppm ions).",
            "is_default": False if has_source_default else True,
            "created_at": now,
            "updated_at": now,
        },
    )


def downgrade():
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "DELETE FROM water WHERE lower(name) = :name AND profile_type = 'source'"
        ),
        {"name": "reverse osmosis (ro)"},
    )
