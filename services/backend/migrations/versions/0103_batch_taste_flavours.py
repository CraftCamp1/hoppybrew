"""The flavours of a batch's tasting.

``batches.taste_flavours`` is new: JSON, nullable, NULL for every batch until
somebody picks flavours in its tasting. It holds a list of keys of the flavour
wheel, in the order they were picked::

    ["soapy", "biscuit"]

One JSON column rather than a table: the list is short, always read as a whole
with the batch and never searched. No CHECK: which keys exist is in
``Database/flavours.py`` and grows with the app, and an older HoppyBrew has to
be able to read a batch that a newer one wrote.

Additive, with no backfill: the tasting notes written so far are free text,
and guessing flavours out of them would put words in the brewer's mouth.

Safe to re-run: a column that is there already is left alone. The downgrade
drops it, and logs first how many batches lose their flavours; the tasting
notes and the rating stay.

If another revision is merged on top of ``0102_recipe_shared_source`` before
this one, only ``down_revision`` below changes: point it at that revision. The
test for this revision reads its parent from here.

Revision ID: 0103_batch_taste_flavours
Revises: 0102_recipe_shared_source
Create Date: 2026-12-22
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0103_batch_taste_flavours"
down_revision = "0102_recipe_shared_source"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLE = "batches"
COLUMN = "taste_flavours"


def _has_column(insp) -> bool:
    return insp.has_table(TABLE) and COLUMN in {
        column["name"] for column in insp.get_columns(TABLE)
    }


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table(TABLE) and not _has_column(insp):
        op.add_column(TABLE, sa.Column(COLUMN, sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not _has_column(sa.inspect(bind)):
        return
    picked = bind.execute(
        sa.text(
            f'SELECT count(*) FROM "{TABLE}" WHERE {COLUMN} IS NOT NULL'  # nosec B608
        )
    ).scalar()
    if picked:
        log.warning(
            "0103 downgrade: %d batch(es) lose the flavours picked in their "
            "tasting; the tasting notes and the rating stay",
            picked,
        )
    op.drop_column(TABLE, COLUMN)
