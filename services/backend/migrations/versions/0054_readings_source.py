"""fermentation_readings.source: manual, device or import.

Three things write readings once device ingest exists, and a brewer looking at a
curve months later has a right to know which one drew each point: a value typed
by hand carries a human's judgement, a value from a floating sensor carries that
sensor's calibration, and a bulk import carries whatever the source system
believed. All three are charted identically; this column is the audit trail, and
it is also what lets a bad import be deleted again without touching hand-entered
readings.

NOT NULL with a server default of ``'manual'``: there is no such thing as a
reading nobody wrote, so NULL would only ever mean "we forgot to set it".

**On live this touches 0 rows** (``fermentation_readings`` is empty on the
2026-10-21 04:20 dump). On a non-empty database the server default backfills
every existing row to ``manual``, which is true by construction -- until this
release the manual endpoint was the only writer in the codebase.

The CHECK constraint is the same decision as ``0046``'s batch-status check:
three valid values belong in the database, not only in the Pydantic layer, so a
script or a psql session cannot introduce a fourth.

Revision ID: 0054_readings_source
Revises: 0053_readings_device_id
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0054_readings_source"
down_revision = "0053_readings_device_id"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
COLUMN = "source"
CHECK_NAME = "ck_fermentation_readings_source"
ALLOWED = ("manual", "device", "import")


def _has_column(bind) -> bool:
    return COLUMN in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind):
        return
    values = ", ".join(f"'{value}'" for value in ALLOWED)
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                COLUMN,
                sa.String(length=16),
                nullable=False,
                server_default="manual",
            )
        )
        batch_op.create_check_constraint(CHECK_NAME, f"{COLUMN} IN ({values})")


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_constraint(CHECK_NAME, type_="check")
        batch_op.drop_column(COLUMN)
