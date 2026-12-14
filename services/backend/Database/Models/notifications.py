"""Optional push notifications through a brewer's own ntfy server.

Two tables:

``notification_settings`` -- at most one row per user: where to publish (server
URL + topic), the access token, which events to send, and an on/off switch. A
brewer without ntfy has no row and nothing in HoppyBrew behaves differently.

The access token is a **write credential** for somebody's ntfy topic, so it has
its own column and is left out of every response schema by construction -- the
same reasoning as ``devices.brewfather_url`` (0062): a key inside a JSON blob
that is already serialised can only be kept out by remembering to strip it.

``user_id`` is nullable: with ``AUTH_ENABLED`` off every request is anonymous
(``require_writer`` returns ``None``), and a single-user install still deserves
notifications. That install's settings live in the one row whose ``user_id`` is
NULL. The unique index covers the authenticated case; the NULL row is kept
single by the API, which always looks it up before creating it.

``notification_log`` -- one row per notification that must only ever be sent
once: a brew-day alarm per (user, batch, alarm key), or "this device went
quiet" per (device, last-seen time). The unique constraint is what makes a
second browser tab, a reload, or a second scheduler pass a no-op: the INSERT
that claims the event fails and nothing is sent.
"""
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from database import Base
from Database.timestamps import UTCDateTime


class NotificationSettings(Base):
    __tablename__ = "notification_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
        index=True,
    )
    enabled = Column(Boolean, nullable=False, default=False)
    server_url = Column(Text, nullable=True)
    topic = Column(String(200), nullable=True)
    # Write-only. Never in a response schema.
    access_token = Column(Text, nullable=True)
    # The address the brewer opens HoppyBrew at, recorded from the browser when
    # the settings are saved, so a notification can link to the batch page even
    # when it is sent with no request in hand (the device-quiet check).
    app_url = Column(Text, nullable=True)
    # {event_key: bool}. A key that is absent means "on" (see modules/ntfy_notify).
    events = Column(JSON, nullable=True)
    last_sent_at = Column(UTCDateTime(), nullable=True)
    last_status = Column(String(16), nullable=True)
    last_detail = Column(String(200), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )


class NotificationLog(Base):
    __tablename__ = "notification_log"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notification_log_dedupe_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    # e.g. "alarm:u1:b34:boil:hop-3:<timer start>" or
    # "device-quiet:d2:2026-12-06T18:01:12+00:00".
    dedupe_key = Column(String(255), nullable=False)
    user_id = Column(Integer, nullable=True)
    batch_id = Column(Integer, nullable=True)
    event = Column(String(40), nullable=False)
    status = Column(String(16), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
