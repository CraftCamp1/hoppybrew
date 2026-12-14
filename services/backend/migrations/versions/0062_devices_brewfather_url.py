"""devices.brewfather_url: where a device's readings are forwarded.

One nullable column. NULL -- the state live is in and the state every existing
device starts in -- means no forward happens for that device and no outbound
call is made at all. The feature is off until a URL is typed into the UI.

Why a column and not a key in the existing ``configuration`` JSON: the ``id``
inside a Brewfather logging URL is a write credential for the brewer's
Brewfather account, and ``configuration`` is returned whole by ``GET /devices``
and rendered on the device card. A dedicated column can be left out of the
response schema by construction; a key in a blob that is already serialised can
only be left out by remembering to strip it, every time, forever.

``Text`` rather than a bounded ``String``: the length of a third party's URL is
not ours to cap, and there is no index on it.

**On live this touches 0 rows.** ``devices`` is empty (measured on the
2026-10-21 05:33 dump: 0 devices, 0 fermentation readings, 0 device
assignments), so this is an ``ADD COLUMN ... NULL`` against an empty table: no
rewrite, no backfill, no default to compute. It would be metadata-only even on a
full table, since PostgreSQL 11 adds a nullable column without touching rows.

Guarded both ways on whether the column is already there, so a re-run is a
no-op rather than a ``DuplicateColumn``.

Revision ID: 0062_devices_brewfather_url
Revises: 0061_drop_device_tokens
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0062_devices_brewfather_url"
down_revision = "0061_drop_device_tokens"
branch_labels = None
depends_on = None

TABLE = "devices"
COLUMN = "brewfather_url"


def _has_column(bind) -> bool:
    if not sa.inspect(bind).has_table(TABLE):
        return False
    names = {col["name"] for col in sa.inspect(bind).get_columns(TABLE)}
    return COLUMN in names


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind):
        return
    op.add_column(TABLE, sa.Column(COLUMN, sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind):
        return
    op.drop_column(TABLE, COLUMN)
