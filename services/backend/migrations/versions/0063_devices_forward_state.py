"""devices: the observed state of the Brewfather forward.

``0062`` added the setting; this adds what is known about it afterwards. Three
nullable columns, one job:

- ``last_forwarded_at`` -- when a forward was last **attempted**. The 15-minute
  rate gate reads this, and it is stamped on the attempt rather than on success
  so that a Brewfather outage cannot turn every arriving reading into another
  call.
- ``last_forward_status`` -- ``sent``, ``skipped`` or ``failed``, for the most
  recent decision. 16 characters is four times the longest of those; a CHECK
  constraint is deliberately not added, because a new status would then need a
  migration to say a new word.
- ``last_forward_detail`` -- a short phrase for the device card: ``HTTP 200``,
  ``HTTP 503``, ``under 14 min since the last forward``. Never the URL, which
  is a credential, and never an exception message, which contains the URL.

All three are NULL for a device that has never forwarded, which the UI renders
as "not set up" or "never" -- not as a date and not as 0.

**On live this touches 0 rows**: ``devices`` is empty on the 2026-10-21 05:33
dump. Three ``ADD COLUMN ... NULL`` statements, metadata-only.

Guarded per column, so a partially applied or re-run migration is a no-op.

Revision ID: 0063_devices_forward_state
Revises: 0062_devices_brewfather_url
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0063_devices_forward_state"
down_revision = "0062_devices_brewfather_url"
branch_labels = None
depends_on = None

TABLE = "devices"
COLUMNS = (
    ("last_forwarded_at", sa.DateTime(timezone=True)),
    ("last_forward_status", sa.String(length=16)),
    ("last_forward_detail", sa.String(length=200)),
)


def _existing(bind) -> set:
    if not sa.inspect(bind).has_table(TABLE):
        return set()
    return {col["name"] for col in sa.inspect(bind).get_columns(TABLE)}


def upgrade() -> None:
    present = _existing(op.get_bind())
    for name, type_ in COLUMNS:
        if name in present:
            continue
        op.add_column(TABLE, sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    present = _existing(op.get_bind())
    for name, _type in reversed(COLUMNS):
        if name not in present:
            continue
        op.drop_column(TABLE, name)
