"""fermentation_readings.raw: what the device said, beyond the columns.

An iSpindel sends more than gravity and temperature: the tilt ``angle`` the
gravity was derived from, the ``battery`` voltage, the WiFi ``RSSI`` and its
reporting ``interval``. None of those earn a column -- nothing charts them and
every other device type sends a different set -- but all of them are the
difference between "the curve went flat" and "the battery died on the 14th".

It also stores the gravity and temperature **as received, with their units**. A
device configured for Plato that HoppyBrew was told reports SG writes a wrong
``gravity``; with the raw body kept, that is a recoverable mistake rather than a
corrupted history.

What it never contains: the device's token. The ingest route strips it before
storing, so a database dump is not a credential leak.

``JSON`` rather than ``JSONB``, matching ``devices.calibration_data`` and
``devices.configuration``, which are already ``json``. Nothing queries inside
this column -- it is read whole, by a human, for one reading at a time -- so
JSONB's indexable operators would buy nothing and split the codebase's JSON
story in two.

**On live this touches 0 rows** (``fermentation_readings`` is empty on the
2026-10-21 04:20 dump); existing rows would get NULL, which is correct for a
reading no device sent.

Revision ID: 0055_readings_raw
Revises: 0054_readings_source
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0055_readings_raw"
down_revision = "0054_readings_source"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
COLUMN = "raw"


def _has_column(bind) -> bool:
    return COLUMN in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    if _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(sa.Column(COLUMN, sa.JSON(), nullable=True))


def downgrade() -> None:
    if not _has_column(op.get_bind()):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_column(COLUMN)
