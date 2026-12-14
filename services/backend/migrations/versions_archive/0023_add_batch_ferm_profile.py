"""Link batches to fermentation profiles.

Revision ID: 0023_batch_ferm_prof
Revises: 0022_clean_water_tgt
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0023_batch_ferm_prof"
down_revision = "0022b_fermentation_tables"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "batches", sa.Column("fermentation_profile_id", sa.Integer(), nullable=True)
    )
    op.create_index(
        "ix_batches_fermentation_profile_id",
        "batches",
        ["fermentation_profile_id"],
    )
    op.create_foreign_key(
        "fk_batches_fermentation_profile_id",
        "batches",
        "fermentation_profiles",
        ["fermentation_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "fk_batches_fermentation_profile_id", "batches", type_="foreignkey"
    )
    op.drop_index("ix_batches_fermentation_profile_id", table_name="batches")
    op.drop_column("batches", "fermentation_profile_id")

