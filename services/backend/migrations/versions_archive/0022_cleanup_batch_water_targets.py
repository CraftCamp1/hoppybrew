"""Clean up batches where target water points to a source profile.

Revision ID: 0022_clean_water_tgt
Revises: 0021_seed_target_water
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0022_clean_water_tgt"
down_revision = "0021_seed_target_water"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()

    # If legacy water_profile_id points to a source profile, treat it as a source selection (if unset)
    # and clear the legacy field so it doesn't look like a target selection.
    bind.execute(
        sa.text(
            """
            UPDATE batches b
            SET source_water_profile_id = COALESCE(b.source_water_profile_id, b.water_profile_id)
            FROM water w
            WHERE b.water_profile_id = w.id
              AND w.profile_type = 'source'
            """
        )
    )

    bind.execute(
        sa.text(
            """
            UPDATE batches b
            SET water_profile_id = NULL
            FROM water w
            WHERE b.water_profile_id = w.id
              AND w.profile_type = 'source'
            """
        )
    )

    bind.execute(
        sa.text(
            """
            UPDATE batches b
            SET target_water_profile_id = NULL
            FROM water w
            WHERE b.target_water_profile_id = w.id
              AND w.profile_type = 'source'
            """
        )
    )


def downgrade():
    # No safe downgrade: we intentionally clear invalid target selections.
    pass

