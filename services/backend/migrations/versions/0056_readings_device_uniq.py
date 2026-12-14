"""One reading per device per second: the idempotency guard.

A unique index on ``(device_id, timestamp)``, **partial: WHERE device_id IS NOT
NULL**.

Partial is the whole design. A full unique index would also constrain the
manual path, where every row has ``device_id`` NULL -- and on PostgreSQL NULLs
do not collide in a unique index, so it would appear to work and then forbid
nothing, while on any engine with NULL-collapsing semantics it would forbid two
hand-entered readings at the same instant. Scoping the index to device rows says
exactly what is meant and leaves the manual path provably untouched.

**Why a second, and why this is not the whole rule.** The stock iSpindel
firmware sends no timestamp, so the server stamps the reading -- which means a
genuinely duplicated post would get two different timestamps and this index
would be decorative. Two things make it real:

1. The server stamp is truncated to the second (``_utcnow`` in
   ``Database/Models/fermentation_readings.py``), so a retry inside the same
   second collides here.
2. The route also refuses a reading that arrives inside the device's
   ``min_interval_seconds`` window (default 30) -- the rule that catches a
   duplicate seconds apart.

This index is the layer that holds under concurrency, where (2) races: two posts
handled at once can both read "no recent reading" and both try to insert. One
then fails on this constraint and the route answers it as a duplicate rather
than storing it twice. That is the difference between "usually right" and
"right".

**On live this touches 0 rows** (``fermentation_readings`` is empty on the
2026-10-21 04:20 dump), so the index cannot fail on existing duplicates. On a
non-empty database it would, by design -- and that failure would be the correct
report of real duplicate device readings.

Revision ID: 0056_readings_device_uniq
Revises: 0055_readings_raw
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0056_readings_device_uniq"
down_revision = "0055_readings_raw"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
INDEX_NAME = "uq_fermentation_readings_device_timestamp"
WHERE = "device_id IS NOT NULL"


def _has_index(bind) -> bool:
    return INDEX_NAME in [i["name"] for i in sa.inspect(bind).get_indexes(TABLE)]


def upgrade() -> None:
    bind = op.get_bind()
    if _has_index(bind):
        return
    kwargs = {}
    if bind.dialect.name == "postgresql":
        kwargs["postgresql_where"] = sa.text(WHERE)
    elif bind.dialect.name == "sqlite":
        kwargs["sqlite_where"] = sa.text(WHERE)
    op.create_index(
        INDEX_NAME,
        TABLE,
        ["device_id", "timestamp"],
        unique=True,
        **kwargs,
    )


def downgrade() -> None:
    if not _has_index(op.get_bind()):
        return
    op.drop_index(INDEX_NAME, table_name=TABLE)
