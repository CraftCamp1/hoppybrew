"""Align water ion column types with the model (issue #115 drift).

The initial migration created the ``water`` ion columns as INTEGER (nullable),
but the model defines them as ``Numeric(8, 2)`` NOT NULL — so ppm values with a
decimal part were truncated in a migration-built database. Widen them to match.
INTEGER -> NUMERIC is a safe widening cast; the NOT NULL set is safe because a
from-scratch build has no rows (and this never runs on prod, which already has
the Numeric columns from create_all).
"""

from alembic import op
import sqlalchemy as sa


revision = "0036_align_water_ion_types"
down_revision = "0035_reconcile_create_all_gap"
branch_labels = None
depends_on = None

_IONS = ["calcium", "magnesium", "sodium", "chloride", "sulfate", "bicarbonate"]


def upgrade():
    for col in _IONS:
        op.alter_column(
            "water", col,
            existing_type=sa.Integer(),
            type_=sa.Numeric(8, 2),
            existing_nullable=True,
            nullable=False,
            server_default="0",
        )
        # Match the model, which has no server-side default (Python-side only).
        op.alter_column("water", col, server_default=None)


def downgrade():
    for col in _IONS:
        op.alter_column(
            "water", col,
            existing_type=sa.Numeric(8, 2),
            type_=sa.Integer(),
            existing_nullable=False,
            nullable=True,
        )
