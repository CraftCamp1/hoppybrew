"""add batches.brew_day_state JSON column (guided brew-day workflow)

Adds a nullable JSON column to persist the guided brew-day workflow state
(current stage, prep checklist, timer timestamps, pH readings, …) so a
multi-hour brew survives page reloads and works across devices.

Revision ID: 0038_add_batch_brew_day_state
Revises: 0037_add_missing_model_indexes
"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0038_add_batch_brew_day_state"
down_revision = "0037_add_missing_model_indexes"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in [c["name"] for c in sa.inspect(bind).get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "batches", "brew_day_state"):
        op.add_column(
            "batches", sa.Column("brew_day_state", sa.JSON(), nullable=True)
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, "batches", "brew_day_state"):
        op.drop_column("batches", "brew_day_state")
