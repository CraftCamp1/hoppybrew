"""The video library (#560): YouTube channels, playlists, videos and watch state.

Six new tables and nothing else changed:

- ``video_library_config`` -- one row: the YouTube Data API key (write-only,
  its own column, as ``notification_settings.access_token`` in 0073), the
  nightly switch, and the last sync's status, which is also the lease that
  keeps two syncs from running at once;
- ``video_channels`` -- the channels the library follows, by ``@handle``; the
  YouTube channel id is filled in by the first sync, never seeded here;
- ``video_playlists`` -- a channel's playlists (the sections), in its order;
- ``videos`` -- one row per YouTube video; never deleted by a sync, only
  marked unavailable, because the next table hangs off it;
- ``video_playlist_items`` -- playlist membership in playlist order;
- ``video_user_state`` -- per user and video: status, resume position,
  watched date, favourite, watch later, a 1-5 rating and private notes.
  ``user_id`` -> ``user.id`` ``ON DELETE CASCADE``; NULL on an install with
  auth off.

**Nothing is seeded.** The first sync adds the David Heath Homebrew channel
by handle when the library follows no channel at all, so the chain carries no
data that depends on a third party.

Safe to re-run: a table that is already there is not created again.

The downgrade drops all six. What a sync stored comes back with the next sync;
what users wrote (notes, ratings, progress) does not, so it logs how many
state rows it drops.

Revision ID: 0087_video_library
Revises: 0086_profile_owners
Create Date: 2026-12-11
"""

import logging

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "0087_video_library"
down_revision = "0086_profile_owners"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")

TABLES = (
    "video_library_config",
    "video_channels",
    "video_playlists",
    "videos",
    "video_playlist_items",
    "video_user_state",
)


def _timestamps():
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
    ]


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    if not insp.has_table("video_library_config"):
        op.create_table(
            "video_library_config",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("youtube_api_key", sa.Text(), nullable=True),
            sa.Column("nightly_sync", sa.Boolean(), nullable=False),
            sa.Column("last_sync_status", sa.String(length=16), nullable=True),
            sa.Column("last_sync_started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_sync_finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_sync_detail", sa.String(length=500), nullable=True),
            sa.Column("last_sync_summary", sa.JSON(), nullable=True),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.PrimaryKeyConstraint("id"),
        )

    if not insp.has_table("video_channels"):
        op.create_table(
            "video_channels",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("handle", sa.String(length=100), nullable=False),
            sa.Column("youtube_channel_id", sa.String(length=64), nullable=True),
            sa.Column("uploads_playlist_id", sa.String(length=64), nullable=True),
            sa.Column("title", sa.String(length=300), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("thumbnail_url", sa.Text(), nullable=True),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            *_timestamps(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("handle"),
            sa.UniqueConstraint("youtube_channel_id"),
        )

    if not insp.has_table("video_playlists"):
        op.create_table(
            "video_playlists",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("channel_id", sa.Integer(), nullable=False),
            sa.Column("youtube_playlist_id", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("thumbnail_url", sa.Text(), nullable=True),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("is_available", sa.Boolean(), nullable=False),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(
                ["channel_id"], ["video_channels.id"], ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("youtube_playlist_id"),
        )
        op.create_index(
            "ix_video_playlists_channel_id", "video_playlists", ["channel_id"], unique=False
        )

    if not insp.has_table("videos"):
        op.create_table(
            "videos",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("youtube_video_id", sa.String(length=32), nullable=False),
            sa.Column("channel_id", sa.Integer(), nullable=True),
            sa.Column("youtube_channel_id", sa.String(length=64), nullable=True),
            sa.Column("channel_title", sa.String(length=300), nullable=True),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("tags", sa.JSON(), nullable=True),
            sa.Column("tags_text", sa.Text(), nullable=True),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=True),
            sa.Column("view_count", sa.BigInteger(), nullable=True),
            sa.Column("like_count", sa.BigInteger(), nullable=True),
            sa.Column("thumbnail_url", sa.Text(), nullable=True),
            sa.Column("is_available", sa.Boolean(), nullable=False),
            sa.Column("unavailable_reason", sa.String(length=32), nullable=True),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
            *_timestamps(),
            sa.ForeignKeyConstraint(
                ["channel_id"], ["video_channels.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("youtube_video_id"),
        )
        op.create_index("ix_videos_channel_id", "videos", ["channel_id"], unique=False)
        op.create_index("ix_videos_published_at", "videos", ["published_at"], unique=False)

    if not insp.has_table("video_playlist_items"):
        op.create_table(
            "video_playlist_items",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("playlist_id", sa.Integer(), nullable=False),
            sa.Column("video_id", sa.Integer(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(
                ["playlist_id"], ["video_playlists.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "playlist_id", "video_id", name="uq_video_playlist_items_playlist_video"
            ),
        )
        op.create_index(
            "ix_video_playlist_items_video_id",
            "video_playlist_items",
            ["video_id"],
            unique=False,
        )

    if not insp.has_table("video_user_state"):
        op.create_table(
            "video_user_state",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("video_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("position_seconds", sa.Integer(), nullable=False),
            sa.Column("watched_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_watched_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("favourite", sa.Boolean(), nullable=False),
            sa.Column("watch_later", sa.Boolean(), nullable=False),
            sa.Column("watch_later_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rating", sa.SmallInteger(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            *_timestamps(),
            sa.CheckConstraint(
                "rating IS NULL OR (rating >= 1 AND rating <= 5)",
                name="ck_video_user_state_rating",
            ),
            sa.CheckConstraint(
                "status IN ('unwatched', 'in_progress', 'watched')",
                name="ck_video_user_state_status",
            ),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "video_id", "user_id", name="uq_video_user_state_video_user"
            ),
        )
        op.create_index(
            "ix_video_user_state_video_id", "video_user_state", ["video_id"], unique=False
        )
        op.create_index(
            "ix_video_user_state_user_last_watched",
            "video_user_state",
            ["user_id", "last_watched_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("video_user_state"):
        written = bind.execute(
            sa.text(
                "SELECT count(*) FROM video_user_state WHERE notes IS NOT NULL "
                "OR rating IS NOT NULL OR status <> 'unwatched' OR favourite OR watch_later"
            )
        ).scalar()
        if written:
            log.info(
                "0087 downgrade: dropping %d video watch-state row(s) (progress, "
                "ratings, notes); a later upgrade and sync bring the videos back "
                "but not these",
                written,
            )
    for table in reversed(TABLES):
        if insp.has_table(table):
            op.drop_table(table)
