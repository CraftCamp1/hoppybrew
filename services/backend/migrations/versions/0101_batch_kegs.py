"""The kegs a batch was packaged into, each with its size and its fill.

``batch_kegs`` is new: one row for each keg of a packaging record::

    id          INTEGER      primary key
    batch_id    INTEGER      NOT NULL -> batches.id, ON DELETE CASCADE
    position    INTEGER      NOT NULL -- the order they were listed in: 1, 2, 3
    label       VARCHAR(64)  -- what the brewer calls the keg, if anything
    size_l      FLOAT        NOT NULL -- what the keg holds
    volume_l    FLOAT        NOT NULL -- what went into it
    created_at  TIMESTAMPTZ  NOT NULL

A table rather than a JSON column: the rows are few and small, but they are
read one by one (the carbonation estimate follows each keg at its own rate)
and deleting the batch has to take them with it.

Additive, with no backfill: no batch has ever said how its kegs were filled,
and a row invented for one would read as something the brewer recorded. A
batch with no rows behaves exactly as before; ``batches.packaged_volume_l``
stays the total, and is the sum of the rows when there are any (the API keeps
it so).

No CHECK constraint: the bounds (a volume above 0 and not above the size) are
the write schema's, like every other packaging figure.

Safe to re-run: a table or index that is there already is left alone. The
downgrade drops the table and logs first how many keg rows that loses; the
batches keep their total.

If another revision is merged on top of ``0100_cider_batches`` before this
one, only ``down_revision`` below changes: point it at that revision. The
test for this revision reads its parent from here.

Revision ID: 0101_batch_kegs
Revises: 0100_cider_batches
Create Date: 2026-12-22
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0101_batch_kegs"
down_revision = "0100_cider_batches"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

KEGS = "batch_kegs"
KEG_INDEXES = (
    ("ix_batch_kegs_id", ["id"]),
    ("ix_batch_kegs_batch_id", ["batch_id"]),
)


def _indexes(insp, table: str) -> set:
    if not insp.has_table(table):
        return set()
    return {index["name"] for index in insp.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table(KEGS):
        op.create_table(
            KEGS,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("batch_id", sa.Integer(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("label", sa.String(length=64), nullable=True),
            sa.Column("size_l", sa.Float(), nullable=False),
            sa.Column("volume_l", sa.Float(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    # A fresh inspector, so it sees the table just made.
    have = _indexes(sa.inspect(bind), KEGS)
    for name, columns in KEG_INDEXES:
        if name not in have:
            op.create_index(name, KEGS, columns, unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(KEGS):
        return
    listed = bind.execute(
        sa.text(f'SELECT count(*) FROM "{KEGS}"')  # nosec B608
    ).scalar()
    if listed:
        log.warning(
            "0101 downgrade: %d keg row(s) are deleted with their table; the "
            "batches keep their packaged volume",
            listed,
        )
    have = _indexes(insp, KEGS)
    for name, _ in reversed(KEG_INDEXES):
        if name in have:
            op.drop_index(name, table_name=KEGS)
    op.drop_table(KEGS)
