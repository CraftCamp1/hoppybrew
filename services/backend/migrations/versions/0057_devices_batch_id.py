"""devices.batch_id: the batch a device currently reports into.

The ``Device`` docstring has claimed a device-to-batch relationship since the
table was created; the schema never had one. This adds it, which is what turns
an incoming reading into a reading *of something*: the ingest route reads the
device's ``batch_id`` and writes it onto the reading.

Nullable, because a device genuinely has no batch between brews -- and that
state is visible rather than silent: a reading from an unassigned device is
refused with 409 (and the device's ``last_seen_at`` still advances, so the UI
can say "reporting, but not assigned").

``ON DELETE SET NULL``: deleting a batch unassigns the device. CASCADE would
delete the hardware's configuration -- and its token, which would mean
reconfiguring the physical iSpindel -- because a batch was archived.

One batch per device, not a join table: an iSpindel floats in exactly one
fermenter. The history of which batch it was in lives in ``device_assignments``
(0059), so one-at-a-time costs nothing.

**On live this touches 0 rows**: ``devices`` is empty (0 rows on the 2026-10-21
04:20 dump). On a non-empty database every device gets NULL = unassigned, which
is the only value that could be correct, since the link did not exist before.

Revision ID: 0057_devices_batch_id
Revises: 0056_readings_device_uniq
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0057_devices_batch_id"
down_revision = "0056_readings_device_uniq"
branch_labels = None
depends_on = None

TABLE = "devices"
COLUMN = "batch_id"
FK_NAME = "devices_batch_id_fkey"
INDEX_NAME = "ix_devices_batch_id"


def _has_column(bind) -> bool:
    return COLUMN in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    if _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(sa.Column(COLUMN, sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            FK_NAME,
            "batches",
            [COLUMN],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(INDEX_NAME, [COLUMN])


def downgrade() -> None:
    if not _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_index(INDEX_NAME)
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_column(COLUMN)
