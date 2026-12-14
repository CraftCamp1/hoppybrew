"""Link batches to mash and water profiles.

Revision ID: 0017_add_batch_profile_links
Revises: 0016_add_product_spec_fields
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0017_add_batch_profile_links"
down_revision = "0016_add_product_spec_fields"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("batches", sa.Column("mash_profile_id", sa.Integer(), nullable=True))
    op.add_column("batches", sa.Column("water_profile_id", sa.Integer(), nullable=True))

    op.create_index("ix_batches_mash_profile_id", "batches", ["mash_profile_id"])
    op.create_index("ix_batches_water_profile_id", "batches", ["water_profile_id"])

    op.create_foreign_key(
        "fk_batches_mash_profile_id",
        "batches",
        "mash",
        ["mash_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_batches_water_profile_id",
        "batches",
        "water",
        ["water_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_batches_water_profile_id", "batches", type_="foreignkey")
    op.drop_constraint("fk_batches_mash_profile_id", "batches", type_="foreignkey")
    op.drop_index("ix_batches_water_profile_id", table_name="batches")
    op.drop_index("ix_batches_mash_profile_id", table_name="batches")
    op.drop_column("batches", "water_profile_id")
    op.drop_column("batches", "mash_profile_id")

