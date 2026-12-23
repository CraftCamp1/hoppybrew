"""Who agreed that the AI provider may be sent their journal photos.

One new table, ``ai_photo_consents``, empty after the upgrade: nobody has
agreed to anything, so no photo leaves the server until its owner says so. A row
says which provider and address the person was shown; for another one they are
asked again. ``user_id`` is NULL for an install that runs with sign-in switched
off, as in the other tables of the AI chat. Deleting an account deletes its row.

Safe to re-run: a table that is there already is left alone. The downgrade
drops it, and the next upgrade asks everybody again.

If another revision is merged on top of ``0106_tasting_journal`` before this
one, only ``down_revision`` below changes: point it at that revision. The test
for this revision reads its parent from here.

Revision ID: 0107_ai_photo_consents
Revises: 0106_tasting_journal
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0107_ai_photo_consents"
down_revision = "0106_tasting_journal"
branch_labels = None
depends_on = None

TABLE = "ai_photo_consents"


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table(TABLE):
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("base_url", sa.String(300), nullable=False),
        sa.Column(
            "agreed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_ai_photo_consents_user_id", TABLE, ["user_id"])


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table(TABLE):
        op.drop_table(TABLE)
