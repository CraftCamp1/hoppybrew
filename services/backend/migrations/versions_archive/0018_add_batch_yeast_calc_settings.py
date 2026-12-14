"""Add yeast calc settings to batches.

Revision ID: 0018_batch_yeast_calc
Revises: 0017_add_batch_profile_links
Create Date: 2025-12-19
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0018_batch_yeast_calc"
down_revision = "0017_add_batch_profile_links"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("batches", sa.Column("yeast_calc_settings", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("batches", "yeast_calc_settings")
