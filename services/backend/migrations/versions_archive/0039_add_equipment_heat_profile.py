"""add equipment.heat_profile JSON column (learned brew-gear heat behaviour)

Adds a nullable JSON column to accumulate the real ramp behaviour of a piece
of brew gear from brew-day actuals (issue #66). Each brew day records how long
the gear actually took to climb to each mash step temperature; the running
average pre-fills future batches' planned ramps.

Revision ID: 0039_add_equipment_heat_profile
Revises: 0038_add_batch_brew_day_state
"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0039_add_equipment_heat_profile"
down_revision = "0038_add_batch_brew_day_state"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in [c["name"] for c in sa.inspect(bind).get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "equipment", "heat_profile"):
        op.add_column(
            "equipment", sa.Column("heat_profile", sa.JSON(), nullable=True)
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, "equipment", "heat_profile"):
        op.drop_column("equipment", "heat_profile")
