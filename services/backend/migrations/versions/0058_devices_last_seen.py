"""devices.last_seen_at: when the device last made contact.

The stock iSpindel firmware is fire-and-forget. It wakes, posts once, sleeps --
no queue, no retry. So while HoppyBrew is down, readings are simply lost, and
the only way a brewer finds out is by noticing a flat line days later.

This column is the cheap half of the mitigation the device-ingest review
proposed: record every contact, successful or not, and let the UI say when the
last one was. The fermentation tab can then warn after a few missed intervals
instead of drawing a confident gap.

It advances on **every** contact a valid token makes, including the ones that
end in a 409 (device not assigned to a batch) or a duplicate -- because the
question it answers is "is the hardware alive and talking", which is true in all
three cases. An unauthenticated or unknown-token request does not advance
anything, since there is no device row to advance.

NULL means never heard from. The UI renders that as "never": a missing value is
never shown as 0 and never as a fabricated date.

**On live this touches 0 rows** (``devices`` is empty on the 2026-10-21 04:20
dump); existing devices would get NULL, which is accurate -- nothing could have
reported before this release, because no ingest endpoint existed.

Revision ID: 0058_devices_last_seen
Revises: 0057_devices_batch_id
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0058_devices_last_seen"
down_revision = "0057_devices_batch_id"
branch_labels = None
depends_on = None

TABLE = "devices"
COLUMN = "last_seen_at"


def _has_column(bind) -> bool:
    return COLUMN in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    if _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(COLUMN, sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    if not _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_column(COLUMN)
