"""Widen equipment and mash profile numerics from Integer to Float (#220).

Equipment- and mash-profile columns holding fractional physical quantities
(volumes, weights, specific heat, rates, temperatures) were declared INTEGER, so
decimals were silently truncated on insert: ``tun_specific_heat=0.12`` became 0,
``tun_weight=8.5`` became 8, ``step_temp=66.5`` became 66. The equivalent
Recipes columns have been Float all along. These become DOUBLE PRECISION so the
precision survives.

INTEGER -> DOUBLE PRECISION is a lossless widening on existing rows; no row
changes value. Values that were **already** truncated by the old INTEGER columns
cannot be recovered - this only stops future truncation.

The matching Pydantic fields move to ``Optional[float]`` in the same change.
Without that the column would be a float the API still refuses to put a
fraction into (Pydantic v2 raises ``int_from_float`` for 66.5 against
``Optional[int]``), so the widening on its own would not fix the bug.

Times (``boil_time``, ``step_time``, ``ramp_time``) and ``version`` stay Integer.

Revision ID: 0044_widen_profile_numerics
Revises: 0043_inventory_numeric
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0044_widen_profile_numerics"
down_revision = "0043_inventory_numeric"
branch_labels = None
depends_on = None


_INT_TO_FLOAT = [
    ("equipment", "boil_size"),
    ("equipment", "batch_size"),
    ("equipment", "tun_volume"),
    ("equipment", "tun_weight"),
    ("equipment", "tun_specific_heat"),
    ("equipment", "top_up_water"),
    ("equipment", "trub_chiller_loss"),
    ("equipment", "evap_rate"),
    ("equipment", "lauter_deadspace"),
    ("equipment", "top_up_kettle"),
    ("equipment", "hop_utilization"),
    ("mash", "grain_temp"),
    ("mash", "tun_temp"),
    ("mash", "sparge_temp"),
    ("mash", "tun_weight"),
    ("mash", "tun_specific_heat"),
    ("mash_step", "infuse_amount"),
    ("mash_step", "step_temp"),
    ("mash_step", "end_temp"),
    ("mash_step", "infuse_temp"),
]


def _has_column(bind, table: str, column: str) -> bool:
    insp = sa.inspect(bind)
    if not insp.has_table(table):
        return False
    return column in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    # SQLite has no ALTER COLUMN TYPE and uses dynamic typing anyway, so there
    # is nothing to widen there.
    if bind.dialect.name != "postgresql":
        return
    for table, column in _INT_TO_FLOAT:
        if _has_column(bind, table, column):
            op.alter_column(
                table,
                column,
                existing_type=sa.Integer(),
                type_=sa.Float(),
                existing_nullable=True,
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    # Narrowing back to Integer re-truncates any fractional value written while
    # the column was Float. Rounded rather than truncated, so 66.5 comes back
    # as 67 instead of 66.
    for table, column in _INT_TO_FLOAT:
        if _has_column(bind, table, column):
            op.alter_column(
                table,
                column,
                existing_type=sa.Float(),
                type_=sa.Integer(),
                existing_nullable=True,
                postgresql_using="round({c})::integer".format(c=column),
            )
