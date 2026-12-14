"""fermentation_readings.device_id: which device reported a reading.

Nullable, because NULL is the honest value for every reading that exists today
and for every reading a brewer types by hand: no device reported it.

``ON DELETE SET NULL``, deliberately not CASCADE. A device is a piece of
hardware that gets reset, renamed, replaced or thrown away; the gravity curve it
measured is a measurement of the beer and must outlive it. CASCADE here would
mean "delete the iSpindel, lose the fermentation history of every batch it ever
watched", which is the single worst thing this schema could be made to do.

**On live this touches 0 rows**: ``fermentation_readings`` is empty (0 rows on
the 2026-10-21 04:20 dump). On a non-empty database every existing row gets
NULL, which is correct by construction -- the manual endpoint is the only writer
that has ever existed.

Revision ID: 0053_readings_device_id
Revises: 0052_readings_timestamptz
Create Date: 2026-10-21
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0053_readings_device_id"
down_revision = "0052_readings_timestamptz"
branch_labels = None
depends_on = None

TABLE = "fermentation_readings"
COLUMN = "device_id"
FK_NAME = "fermentation_readings_device_id_fkey"
INDEX_NAME = "ix_fermentation_readings_device_id"


def _has_column(bind) -> bool:
    return COLUMN in [c["name"] for c in sa.inspect(bind).get_columns(TABLE)]


def upgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.add_column(sa.Column(COLUMN, sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            FK_NAME,
            "devices",
            [COLUMN],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(INDEX_NAME, [COLUMN])


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind):
        return
    with op.batch_alter_table(TABLE, schema=None) as batch_op:
        batch_op.drop_index(INDEX_NAME)
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_column(COLUMN)
