"""device_assignments: the history of which batch a device fed.

Every reading already carries both ``device_id`` and ``batch_id``, so a reading
is interpretable on its own. What the readings do not record is **when the
device moved**: take the one iSpindel out of batch 34, rinse it, drop it into
batch 35, and the only trace is a gap in one curve and a start in another.

This table records the move. ``assigned_at`` when a device is pointed at a
batch, ``unassigned_at`` when it is pointed somewhere else or at nothing, and a
free-text ``note``. It is what lets the fermentation tab say "this device fed
this batch from the 14th to the 28th", which is the question a brewer actually
asks later.

FK actions, each chosen rather than defaulted:
- ``device_id`` CASCADE: the assignment history of a deleted device is noise.
  Nothing else references these rows.
- ``batch_id`` SET NULL: deleting a batch must not erase that the device was in
  use during that period, only which batch it was in.

**On live this adds an empty table and touches 0 rows.** Nothing backfills it:
``devices`` is empty (0 rows on the 2026-10-21 04:20 dump), so there is no
existing assignment to invent a start date for. The first row is written by the
first assignment made through the UI.

Revision ID: 0059_device_assignments
Revises: 0058_devices_last_seen
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0059_device_assignments"
down_revision = "0058_devices_last_seen"
branch_labels = None
depends_on = None

TABLE = "device_assignments"
INDEX_NAME = "ix_device_assignments_device_assigned"
ID_INDEX_NAME = "ix_device_assignments_id"


def _has_table(bind) -> bool:
    return sa.inspect(bind).has_table(TABLE)


def upgrade() -> None:
    if _has_table(op.get_bind()):
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("unassigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["devices.id"],
            name="device_assignments_device_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["batches.id"],
            name="device_assignments_batch_id_fkey",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(ID_INDEX_NAME, TABLE, ["id"])
    op.create_index(INDEX_NAME, TABLE, ["device_id", "assigned_at"])


def downgrade() -> None:
    if not _has_table(op.get_bind()):
        return
    op.drop_index(INDEX_NAME, table_name=TABLE)
    op.drop_index(ID_INDEX_NAME, table_name=TABLE)
    op.drop_table(TABLE)
