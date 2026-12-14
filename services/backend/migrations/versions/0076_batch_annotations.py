"""batch_annotations: notes on a batch's fermentation timeline.

One new table, nothing else touched. Batch 34 (7 Dec 2026) is why: pitched at
18:45, the heat belt on FermZilla A only (B unheated), A's gravity reading
jumping 1.060 -> 1.065 around 19:16 (local time) -- facts the brewer had in their head and the chart had no place for. A
note covers a moment (``starts_at``) or a window (``ends_at``), and names one
fermenter (``device_id``) or the whole batch (NULL).

``system_key`` is unique per batch so the notes HoppyBrew writes itself (pitch,
a plan step starting, readings hidden, a status change) are written once however
often a page loads. ``dismissed`` keeps a system note the brewer deleted as a
tombstone, so it is not written back on the next load.

**On live this adds rows only when the fermentation page is opened** (the pitch
and plan-step notes are written lazily on read) or when a status changes or
readings are hidden. No existing row changes; the downgrade drops the table and
loses the notes.

Guarded on the table already existing, so a re-run is a no-op.

Revision ID: 0076_batch_annotations
Revises: 0075_reading_excluded
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0076_batch_annotations"
down_revision = "0075_reading_excluded"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if insp.has_table("batch_annotations"):
        return

    op.create_table(
        "batch_annotations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("system_key", sa.String(length=120), nullable=True),
        sa.Column(
            "dismissed", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "batch_id", "system_key", name="uq_batch_annotations_batch_system_key"
        ),
        sa.CheckConstraint(
            "kind IN ('setup', 'action', 'observation', 'problem', 'auto')",
            name="ck_batch_annotations_kind",
        ),
        sa.CheckConstraint(
            "source IN ('user', 'system')", name="ck_batch_annotations_source"
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at",
            name="ck_batch_annotations_window",
        ),
    )
    op.create_index("ix_batch_annotations_id", "batch_annotations", ["id"], unique=False)
    op.create_index(
        "ix_batch_annotations_batch_starts",
        "batch_annotations",
        ["batch_id", "starts_at"],
        unique=False,
    )
    op.create_index(
        "ix_batch_annotations_device_id", "batch_annotations", ["device_id"], unique=False
    )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if not insp.has_table("batch_annotations"):
        return
    op.drop_index("ix_batch_annotations_device_id", table_name="batch_annotations")
    op.drop_index("ix_batch_annotations_batch_starts", table_name="batch_annotations")
    op.drop_index("ix_batch_annotations_id", table_name="batch_annotations")
    op.drop_table("batch_annotations")
