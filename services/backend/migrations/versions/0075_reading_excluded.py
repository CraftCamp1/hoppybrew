"""fermentation_readings.excluded: hide a bad reading without deleting it.

Batch 34 (7 Dec 2026). An iSpindel that is picked up, moved between
fermenters, cleaned or shaken reports what it sees -- a tilt, so a "gravity" --
and that reading lands on the chart as a spike. The brewer used to delete such
readings, which works but cannot be undone, and the raw tilt is exactly what a
later calibration (#470) recomputes from. ``excluded`` is the reversible
alternative: the row stays, with everything the device sent, but the chart, the
stat cards and the calibration's "latest reading" leave it out until it is
included again.

One column, ``NOT NULL DEFAULT false``: every existing reading stays charted,
exactly as before. PostgreSQL 11+ fills a constant default for existing rows
without rewriting the table, so this is quick on live's table.

Rollback: an older image does not know the column and charts every reading
again, excluded ones included; ``downgrade`` drops it, losing only which
readings were hidden.

Revision ID: 0075_reading_excluded
Revises: 0074_fermentation_plan
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0075_reading_excluded"
down_revision = "0074_fermentation_plan"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
COLUMN = "excluded"


def _columns(bind) -> set:
    inspector = sa.inspect(bind)
    if not inspector.has_table(TABLE):
        return set()
    return {col["name"] for col in inspector.get_columns(TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    if COLUMN in _columns(bind):
        return
    op.add_column(
        TABLE,
        sa.Column(COLUMN, sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if COLUMN in _columns(bind):
        op.drop_column(TABLE, COLUMN)
