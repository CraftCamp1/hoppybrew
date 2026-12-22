"""The AI chat's settings, conversations, proposals and daily counts.

Five new tables, all empty after the upgrade, so the feature is off:

- ``ai_settings``: one row (id 1) with the provider, its address, the key, the
  model, the on/off switch and the daily limit. A table of its own and not
  ``app_settings``: that row is served to every signed-in user, and this one
  holds a secret.
- ``ai_chats`` and ``ai_messages``: a person's conversations. ``user_id`` is
  NULL for an install that runs with sign-in switched off.
- ``ai_proposals``: a recipe or a change to one that the AI suggested, with the
  exact body an Accept will save.
- ``ai_usage``: how many questions a person asked on a day. Apart from the
  messages, so that deleting a chat does not give the questions back.

Deleting an account deletes its chats. Deleting a recipe leaves the proposals
about it, without their link.

Safe to re-run: a table that is there already is left alone. The downgrade
drops all five, and logs first how many conversations go with them.

If another revision is merged on top of ``0103_batch_taste_flavours`` before
this one, only ``down_revision`` below changes: point it at that revision. The
test for this revision reads its parent from here.

Revision ID: 0104_ai_chat
Revises: 0103_batch_taste_flavours
Create Date: 2026-12-22
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0104_ai_chat"
down_revision = "0103_batch_taste_flavours"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

# In the order they are created; dropped in reverse.
TABLES = ("ai_settings", "ai_chats", "ai_messages", "ai_proposals", "ai_usage")


def _when(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def _user() -> sa.Column:
    return sa.Column(
        "user_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=True
    )


def _create_settings() -> None:
    op.create_table(
        "ai_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(20), nullable=True),
        sa.Column("base_url", sa.String(300), nullable=True),
        sa.Column("api_key", sa.Text(), nullable=True),
        sa.Column("model", sa.String(200), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="50"),
        _when("updated_at"),
    )


def _create_chats() -> None:
    op.create_table(
        "ai_chats",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(),
        sa.Column("title", sa.String(120), nullable=False),
        _when("created_at"),
        _when("updated_at"),
    )
    op.create_index("ix_ai_chats_user_updated", "ai_chats", ["user_id", "updated_at"])


def _create_messages() -> None:
    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "chat_id", sa.Integer(), sa.ForeignKey("ai_chats.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="complete"),
        sa.Column("error_code", sa.String(32), nullable=True),
        sa.Column("tools", sa.JSON(), nullable=True),
        sa.Column("model", sa.String(200), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        _when("created_at"),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role"),
        sa.CheckConstraint(
            "status IN ('complete', 'stopped', 'error')", name="ck_ai_messages_status"
        ),
    )
    op.create_index("ix_ai_messages_chat_id", "ai_messages", ["chat_id"])


def _create_proposals() -> None:
    op.create_table(
        "ai_proposals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "chat_id", sa.Integer(), sa.ForeignKey("ai_chats.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_id", sa.Integer(), sa.ForeignKey("ai_messages.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column(
            "recipe_id", sa.Integer(), sa.ForeignKey("recipes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recipe_fingerprint", sa.String(64), nullable=True),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "saved_recipe_id", sa.Integer(),
            sa.ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True,
        ),
        _when("created_at"),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('new', 'change')", name="ck_ai_proposals_kind"),
        sa.CheckConstraint(
            "status IN ('open', 'accepted', 'dismissed', 'replaced')",
            name="ck_ai_proposals_status",
        ),
    )
    op.create_index("ix_ai_proposals_chat_id", "ai_proposals", ["chat_id"])
    op.create_index("ix_ai_proposals_message_id", "ai_proposals", ["message_id"])
    op.create_index("ix_ai_proposals_recipe_id", "ai_proposals", ["recipe_id"])
    op.create_index("ix_ai_proposals_saved_recipe_id", "ai_proposals", ["saved_recipe_id"])


def _create_usage() -> None:
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user(),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("messages", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("uq_ai_usage_user_day", "ai_usage", ["user_id", "day"], unique=True)
    # Two NULLs are not equal to a unique index, so the install without
    # sign-in needs its own to keep one row a day.
    op.create_index(
        "uq_ai_usage_nobody_day", "ai_usage", ["day"], unique=True,
        postgresql_where=sa.text("user_id IS NULL"),
        sqlite_where=sa.text("user_id IS NULL"),
    )


CREATE = {
    "ai_settings": _create_settings,
    "ai_chats": _create_chats,
    "ai_messages": _create_messages,
    "ai_proposals": _create_proposals,
    "ai_usage": _create_usage,
}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table in TABLES:
        if not insp.has_table(table):
            CREATE[table]()


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("ai_chats"):
        chats = bind.execute(sa.text("SELECT count(*) FROM ai_chats")).scalar()
        if chats:
            log.warning("0104 downgrade: %d AI conversation(s) are deleted", chats)
    for table in reversed(TABLES):
        if insp.has_table(table):
            op.drop_table(table)
