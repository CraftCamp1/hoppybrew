"""Add source/target water profile links to batches.

Revision ID: 0020_batch_water_prof
Revises: 0019_seed_ro_water
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0020_batch_water_prof"
down_revision = "0019_seed_ro_water"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "batches", sa.Column("source_water_profile_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "batches", sa.Column("target_water_profile_id", sa.Integer(), nullable=True)
    )

    op.create_index(
        "ix_batches_source_water_profile_id", "batches", ["source_water_profile_id"]
    )
    op.create_index(
        "ix_batches_target_water_profile_id", "batches", ["target_water_profile_id"]
    )

    op.create_foreign_key(
        "fk_batches_source_water_profile_id",
        "batches",
        "water",
        ["source_water_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_batches_target_water_profile_id",
        "batches",
        "water",
        ["target_water_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Backfill:
    # - If a batch previously used batches.water_profile_id, treat it as the target profile.
    # - If no source is set, assign the default source profile when available (RO is seeded in 0019).
    bind = op.get_bind()

    bind.execute(
        sa.text(
            """
            UPDATE batches
            SET target_water_profile_id = water_profile_id
            WHERE target_water_profile_id IS NULL
              AND water_profile_id IS NOT NULL
            """
        )
    )

    default_source = bind.execute(
        sa.text(
            """
            SELECT id
            FROM water
            WHERE profile_type = 'source'
              AND is_default = true
            ORDER BY id ASC
            LIMIT 1
            """
        )
    ).fetchone()

    if default_source and default_source[0] is not None:
        bind.execute(
            sa.text(
                """
                UPDATE batches
                SET source_water_profile_id = :source_id
                WHERE source_water_profile_id IS NULL
                """
            ),
            {"source_id": int(default_source[0])},
        )


def downgrade():
    op.drop_constraint("fk_batches_target_water_profile_id", "batches", type_="foreignkey")
    op.drop_constraint("fk_batches_source_water_profile_id", "batches", type_="foreignkey")
    op.drop_index("ix_batches_target_water_profile_id", table_name="batches")
    op.drop_index("ix_batches_source_water_profile_id", table_name="batches")
    op.drop_column("batches", "target_water_profile_id")
    op.drop_column("batches", "source_water_profile_id")

