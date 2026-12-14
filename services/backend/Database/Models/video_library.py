"""The video library (#560): YouTube channels, their playlists and videos, and
what each user has watched.

Six tables. Five hold a copy of what the YouTube Data API says, and a sync may
overwrite any of it; one (``video_user_state``) holds what a *user* wrote, and
no sync ever deletes or rewrites it.

``video_library_config`` -- a single row (``id = 1``): the YouTube Data API key
and the state of the last sync. The key has a column of its own and is left out
of every response schema by construction -- the same reasoning as
``notification_settings.access_token`` (0073). It is not in
``app_settings.preferences``, because that JSON is returned whole by
``GET /settings``.

``video_channels`` -- one row per channel the library follows. Only David
Heath Homebrew is synced today, but nothing assumes one channel. A channel is
added by its ``@handle``; ``youtube_channel_id`` is filled in by the first sync
(``channels?forHandle=``), never hard-coded.

``video_playlists`` -- a channel's playlists, which are the library's sections,
in the channel's order (``position``). A playlist that disappears from the
channel is kept with ``is_available = false`` and loses its memberships.

``videos`` -- one row per YouTube video, whatever playlist it came through.
``channel_id`` is set when the video belongs to a channel the library follows,
which is how "Other uploads" (videos of the channel in none of its playlists)
is found. A video that YouTube stops returning (deleted, made private, taken
out of the channel) is marked ``is_available = false``, never deleted: a user's
notes and progress hang off it.

``video_playlist_items`` -- which videos are in which playlist, in playlist
order. Rebuilt from YouTube on every sync; holds nothing of the user's.

``video_user_state`` -- per user and video: watch status, resume position,
when it was watched, favourite, watch later, a 1-5 rating and private notes.
``user_id`` -> ``user.id`` like ``recipes.owner_id`` (#444), but ``CASCADE``:
this is the user's own bookkeeping, and an account that is deleted takes it
along. ``user_id`` is NULL on an install with ``AUTH_ENABLED`` off, where
every request is anonymous (as ``notification_settings`` does); the API looks
the NULL row up before it creates one.
"""

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base
from Database.timestamps import UTCDateTime


class VideoLibraryConfig(Base):
    __tablename__ = "video_library_config"

    id = Column(Integer, primary_key=True)
    # Write-only. Never in a response schema; shown masked (last 4 characters).
    youtube_api_key = Column(Text, nullable=True)
    nightly_sync = Column(Boolean, nullable=False, default=True)
    # The last sync: "running", "ok" or "failed", with a sentence for the admin.
    # ``last_sync_started_at`` doubles as the lease that keeps two syncs from
    # running at once (see modules/video_library_sync.claim_sync).
    last_sync_status = Column(String(16), nullable=True)
    last_sync_started_at = Column(UTCDateTime(), nullable=True)
    last_sync_finished_at = Column(UTCDateTime(), nullable=True)
    last_sync_detail = Column(String(500), nullable=True)
    # Counts and the quota units the last sync used, for the admin panel.
    last_sync_summary = Column(JSON, nullable=True)
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )


class VideoChannel(Base):
    __tablename__ = "video_channels"

    id = Column(Integer, primary_key=True)
    # "@DavidHeathHomebrew". What the admin typed; resolved at sync time.
    handle = Column(String(100), nullable=False, unique=True)
    youtube_channel_id = Column(String(64), nullable=True, unique=True)
    uploads_playlist_id = Column(String(64), nullable=True)
    title = Column(String(300), nullable=True)
    description = Column(Text, nullable=True)
    thumbnail_url = Column(Text, nullable=True)
    # Order of channels on the page.
    position = Column(Integer, nullable=False, default=0)
    enabled = Column(Boolean, nullable=False, default=True)
    last_synced_at = Column(UTCDateTime(), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )

    playlists = relationship(
        "VideoPlaylist", back_populates="channel", passive_deletes=True
    )


class VideoPlaylist(Base):
    __tablename__ = "video_playlists"

    id = Column(Integer, primary_key=True)
    channel_id = Column(
        Integer,
        ForeignKey("video_channels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    youtube_playlist_id = Column(String(64), nullable=False, unique=True)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    thumbnail_url = Column(Text, nullable=True)
    # The channel's order: 0 is the first playlist YouTube lists.
    position = Column(Integer, nullable=False, default=0)
    is_available = Column(Boolean, nullable=False, default=True)
    synced_at = Column(UTCDateTime(), nullable=True)

    channel = relationship("VideoChannel", back_populates="playlists")


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True)
    youtube_video_id = Column(String(32), nullable=False, unique=True)
    channel_id = Column(
        Integer,
        ForeignKey("video_channels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # The uploader as YouTube names it (a playlist may hold another channel's video).
    youtube_channel_id = Column(String(64), nullable=True)
    channel_title = Column(String(300), nullable=True)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    tags = Column(JSON, nullable=True)
    # The tags joined by newlines: what search matches, on SQLite and PostgreSQL alike.
    tags_text = Column(Text, nullable=True)
    published_at = Column(UTCDateTime(), nullable=True, index=True)
    duration_seconds = Column(Integer, nullable=True)
    view_count = Column(BigInteger, nullable=True)
    like_count = Column(BigInteger, nullable=True)
    thumbnail_url = Column(Text, nullable=True)
    is_available = Column(Boolean, nullable=False, default=True)
    # Why not: "unavailable" (private or deleted on YouTube) or "removed"
    # (no longer in the channel's uploads or playlists).
    unavailable_reason = Column(String(32), nullable=True)
    synced_at = Column(UTCDateTime(), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )


class VideoPlaylistItem(Base):
    __tablename__ = "video_playlist_items"
    __table_args__ = (
        UniqueConstraint(
            "playlist_id", "video_id", name="uq_video_playlist_items_playlist_video"
        ),
    )

    id = Column(Integer, primary_key=True)
    playlist_id = Column(
        Integer,
        ForeignKey("video_playlists.id", ondelete="CASCADE"),
        nullable=False,
    )
    video_id = Column(
        Integer,
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position = Column(Integer, nullable=False, default=0)


class VideoUserState(Base):
    __tablename__ = "video_user_state"
    __table_args__ = (
        UniqueConstraint("video_id", "user_id", name="uq_video_user_state_video_user"),
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="ck_video_user_state_rating",
        ),
        CheckConstraint(
            "status IN ('unwatched', 'in_progress', 'watched')",
            name="ck_video_user_state_status",
        ),
        Index("ix_video_user_state_user_last_watched", "user_id", "last_watched_at"),
    )

    id = Column(Integer, primary_key=True)
    video_id = Column(
        Integer,
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=True,
    )
    status = Column(String(16), nullable=False, default="unwatched")
    position_seconds = Column(Integer, nullable=False, default=0)
    watched_at = Column(UTCDateTime(), nullable=True)
    last_watched_at = Column(UTCDateTime(), nullable=True)
    favourite = Column(Boolean, nullable=False, default=False)
    watch_later = Column(Boolean, nullable=False, default=False)
    watch_later_at = Column(UTCDateTime(), nullable=True)
    rating = Column(SmallInteger, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )
