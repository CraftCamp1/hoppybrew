"""Create fermentation_profiles + fermentation_steps tables (issue #115).

These were only ever materialised by ``create_all``; no migration created them,
so 0023 (which links batches to fermentation_profiles) failed on a clean apply.
"""

from alembic import op
import sqlalchemy as sa


revision = "0022b_fermentation_tables"
down_revision = "0022_clean_water_tgt"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade():
    if not _has_table("fermentation_profiles"):
        op.create_table(
            "fermentation_profiles",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("description", sa.String(), nullable=True),
            sa.Column("is_pressurized", sa.Boolean(), nullable=True),
            sa.Column("is_template", sa.Boolean(), nullable=True),
            sa.Column(
                "created_at", sa.TIMESTAMP(),
                server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False,
            ),
            sa.Column(
                "updated_at", sa.TIMESTAMP(),
                server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False,
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_fermentation_profiles_id"), "fermentation_profiles",
            ["id"], unique=False,
        )

    if not _has_table("fermentation_steps"):
        op.create_table(
            "fermentation_steps",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("fermentation_profile_id", sa.Integer(), nullable=False),
            sa.Column("step_order", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=True),
            sa.Column("step_type", sa.String(length=50), nullable=True),
            sa.Column("temperature", sa.DECIMAL(5, 2), nullable=True),
            sa.Column("duration_days", sa.Integer(), nullable=True),
            sa.Column("ramp_days", sa.Integer(), nullable=True),
            sa.Column("pressure_psi", sa.DECIMAL(5, 2), nullable=True),
            sa.Column("notes", sa.String(), nullable=True),
            sa.Column(
                "created_at", sa.TIMESTAMP(),
                server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["fermentation_profile_id"], ["fermentation_profiles.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_fermentation_steps_id"), "fermentation_steps",
            ["id"], unique=False,
        )


def downgrade():
    if _has_table("fermentation_steps"):
        op.drop_table("fermentation_steps")
    if _has_table("fermentation_profiles"):
        op.drop_table("fermentation_profiles")
