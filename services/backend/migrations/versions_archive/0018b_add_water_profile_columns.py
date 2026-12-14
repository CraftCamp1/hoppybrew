"""Add the water-profile columns the model/seeds need (issue #115).

The initial migration created ``water`` with only the legacy columns; the
richer columns (profile_type, is_default, timestamps, alkalinity, ...) were
added to the model and materialised by ``create_all`` but never by a migration,
so ``alembic upgrade head`` failed at 0019 (which seeds using them). This adds
them so the chain applies cleanly from scratch.
"""

from alembic import op
import sqlalchemy as sa


revision = "0018b_water_columns"
down_revision = "0018_batch_yeast_calc"
branch_labels = None
depends_on = None


_COLUMNS = [
    ("description", sa.Text(), {"nullable": True}),
    (
        "profile_type",
        sa.String(length=50),
        {"nullable": False, "server_default": "source"},
    ),
    ("style_category", sa.String(length=100), {"nullable": True}),
    ("total_alkalinity", sa.Numeric(8, 2), {"nullable": True}),
    ("residual_alkalinity", sa.Numeric(8, 2), {"nullable": True}),
    (
        "is_default",
        sa.Boolean(),
        {"nullable": False, "server_default": sa.false()},
    ),
    (
        "is_custom",
        sa.Boolean(),
        {"nullable": False, "server_default": sa.true()},
    ),
    (
        "created_at",
        sa.DateTime(),
        {"nullable": False, "server_default": sa.func.now()},
    ),
    (
        "updated_at",
        sa.DateTime(),
        {"nullable": False, "server_default": sa.func.now()},
    ),
]


def _existing_columns() -> set:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return {c["name"] for c in insp.get_columns("water")}


def upgrade():
    existing = _existing_columns()
    for name, type_, kwargs in _COLUMNS:
        if name not in existing:
            op.add_column("water", sa.Column(name, type_, **kwargs))


def downgrade():
    existing = _existing_columns()
    for name, _type, _kwargs in reversed(_COLUMNS):
        if name in existing:
            op.drop_column("water", name)
