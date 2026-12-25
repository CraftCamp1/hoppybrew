"""The AI chat's tables (migrations ``0104_ai_chat`` and ``0107_ai_photo_consents``,
docs/ai-chat.md).

``ai_settings`` holds a secret: ``api_key`` is write-only and is in no response
schema (``modules/ai_chat/settings.py`` is the only code that reads it). The
rows of the other tables belong to one account and are only ever read
through a query on ``user_id``; ``user_id`` is NULL when the install runs with
sign-in switched off, as in ``notification_settings``.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base
from Database.timestamps import UTCDateTime


class AISettings(Base):
    """One row, id 1. No row means the feature was never set up."""

    __tablename__ = "ai_settings"

    id = Column(Integer, primary_key=True)
    # "mistral", "anthropic", "openai" or "compatible"; NULL until an admin chooses.
    provider = Column(String(20), nullable=True)
    # Only for "compatible": the others have a fixed address.
    base_url = Column(String(300), nullable=True)
    # Write-only. Cleared when the provider or the address changes.
    api_key = Column(Text, nullable=True)
    model = Column(String(200), nullable=True)
    enabled = Column(Boolean, nullable=False, default=False, server_default=false())
    # Questions one person may ask per day.
    daily_limit = Column(Integer, nullable=False, default=50, server_default="50")
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AIChat(Base):
    __tablename__ = "ai_chats"
    __table_args__ = (Index("ix_ai_chats_user_updated", "user_id", "updated_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=True)
    # The start of the first question.
    title = Column(String(120), nullable=False)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)

    messages = relationship(
        "AIMessage", back_populates="chat", order_by="AIMessage.id",
        cascade="all, delete-orphan", passive_deletes=True,
    )


class AIMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_ai_messages_role"),
        CheckConstraint(
            "status IN ('complete', 'stopped', 'error')", name="ck_ai_messages_status"
        ),
    )

    id = Column(Integer, primary_key=True)
    chat_id = Column(
        Integer, ForeignKey("ai_chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = Column(String(16), nullable=False)
    text = Column(Text, nullable=False)
    # The page a question was asked on: {"kind": "recipe", "id": 3, "name": ...}.
    context = Column(JSON(none_as_null=True), nullable=True)
    # An answer's: "stopped" by the user, or an "error" with its code.
    status = Column(String(16), nullable=False, default="complete", server_default="complete")
    error_code = Column(String(32), nullable=True)
    # The labels of what the answer looked up, in order.
    tools = Column(JSON(none_as_null=True), nullable=True)
    model = Column(String(200), nullable=True)
    # As the provider reported them, added up over the answer's requests.
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)

    chat = relationship("AIChat", back_populates="messages")


class AIProposal(Base):
    """A recipe, a change to one, or the profiles of a batch, that the AI suggested.

    ``body`` is the whole ``RecipeBase`` an Accept saves, with its figures, so
    what is saved is what was shown. Nothing here changes a recipe by itself:
    ``modules/ai_chat/proposals.accept`` does, for the person who clicked.
    For a batch ``body`` holds the ids it had and the ids it would get
    (``modules/ai_chat/batch_profiles.py``).
    """

    __tablename__ = "ai_proposals"
    __table_args__ = (
        CheckConstraint("kind IN ('new', 'change', 'batch')", name="ck_ai_proposals_kind"),
        CheckConstraint(
            "status IN ('open', 'accepted', 'dismissed', 'replaced')",
            name="ck_ai_proposals_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    chat_id = Column(
        Integer, ForeignKey("ai_chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The answer it belongs to. NULL while that answer is still being written.
    message_id = Column(
        Integer, ForeignKey("ai_messages.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kind = Column(String(16), nullable=False)
    # The recipe a change was made from, and what it looked like then.
    recipe_id = Column(
        Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recipe_fingerprint = Column(String(64), nullable=True)
    batch_id = Column(
        Integer, ForeignKey("batches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    body = Column(JSON, nullable=False)
    # What the card shows: name, reason, figures before and after, changes.
    summary = Column(JSON, nullable=False)
    status = Column(String(16), nullable=False, default="open", server_default="open")
    saved_recipe_id = Column(
        Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    decided_at = Column(UTCDateTime(), nullable=True)


class AIUsage(Base):
    """Questions asked per person and day (UTC), for the daily limit."""

    __tablename__ = "ai_usage"
    __table_args__ = (
        Index("uq_ai_usage_user_day", "user_id", "day", unique=True),
        # Two NULLs are not equal to a unique index: one row a day for an
        # install without sign-in needs its own.
        Index(
            "uq_ai_usage_nobody_day", "day", unique=True,
            postgresql_where=text("user_id IS NULL"),
            sqlite_where=text("user_id IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=True)
    day = Column(Date, nullable=False)
    messages = Column(Integer, nullable=False, default=0, server_default="0")


class AIPhotoConsent(Base):
    """Somebody agreed that their journal photos may go to this address.

    It counts only for the provider and address they were shown, so it stops
    counting by itself when the administrator changes either. Agreeing again
    takes the place of what was agreed before (``modules/ai_chat/photo_consent.py``).
    """

    __tablename__ = "ai_photo_consents"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=True, index=True
    )
    provider = Column(String(20), nullable=False)
    base_url = Column(String(300), nullable=False)
    agreed_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
