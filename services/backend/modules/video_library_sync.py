"""Copy the followed YouTube channels into the video library (#560).

**What one sync does, per channel** (quota units in brackets; every call is a
list call costing 1 unit per page of 50):

1. the channel, by ``@handle`` the first time and by id after that [1];
2. its playlists, in the channel's order [1 per 50 playlists];
3. every playlist's items, in playlist order [1 per 50 items];
4. the uploads playlist, so videos in no playlist are there too ("Other
   uploads") [1 per 50 uploads];
5. the details of every video seen in 3 and 4 -- duration, statistics, tags,
   publish date, description, thumbnail -- 50 ids per ``videos`` call
   [1 per 50 videos].

For a channel of about 800 videos in 40 playlists holding 1 500 entries that
is roughly 1 + 1 + 40..70 + 16 + 16 ~= 75-105 units, about 1 % of the default
10 000-unit daily quota. So every sync is a full, idempotent refresh rather
than a delta: nothing to get wrong, and view counts stay current.

**Idempotent.** Videos and playlists are upserted by their YouTube id.
Playlist membership is rebuilt from what YouTube says. A video YouTube no
longer serves (deleted or private) is marked ``unavailable``; one that left the
channel's uploads and playlists is marked ``removed``. Neither is deleted, and
``video_user_state`` -- notes, progress, ratings -- is never touched.

**One at a time.** ``claim_sync`` takes a lease on the config row with a
conditional UPDATE, so a nightly pass and a "Sync now" (or two browser tabs)
cannot run together. A lease older than ``LEASE`` is taken over: a sync that
died with the process does not block the library forever.

**What runs it nightly?** The same thing that runs the device-quiet check
(``modules/device_quiet``): HoppyBrew has no scheduler, so the API process runs
:func:`watch_forever` as an asyncio task from the lifespan, every
``CHECK_EVERY_SECONDS``, and a pass syncs when :func:`sync_due` says so. Not
started under ``TESTING=1``; tests call :func:`perform_sync` with a fake fetch.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional, Set

from sqlalchemy import or_
from sqlalchemy.orm import Session

from Database.Models.video_library import (
    Video,
    VideoChannel,
    VideoLibraryConfig,
    VideoPlaylist,
    VideoPlaylistItem,
)
from Database.timestamps import as_utc, utc_now
from database import get_session_local
from logger_config import get_logger
from modules import youtube_client
from modules.youtube_client import (
    ChannelInfo,
    VideoInfo,
    YouTubeClient,
    YouTubeError,
    YouTubePlaylistUnavailable,
)

logger = get_logger(__name__)

CONFIG_ID = 1
DEFAULT_CHANNEL_HANDLE = "@DavidHeathHomebrew"
LEASE = timedelta(minutes=30)
CHECK_EVERY_SECONDS = 900
# 02:00 UTC is 03:00 in Central Europe in winter and 04:00 in summer.
NIGHTLY_HOUR_UTC = 2
_IN_CHUNK = 500

# The fetch every sync uses. A module attribute so a test can swap it for a
# fake; production never changes it.
http_get = youtube_client.safe_get


class NoApiKey(Exception):
    """No YouTube Data API key is stored."""

    def __str__(self) -> str:  # pragma: no cover - trivial
        return (
            "No YouTube Data API key is set. An admin adds one under "
            "Library > Videos > Library settings."
        )


def get_config(db: Session) -> VideoLibraryConfig:
    """The singleton config row, created (and flushed) on first use."""
    row = db.get(VideoLibraryConfig, CONFIG_ID)
    if row is None:
        row = VideoLibraryConfig(id=CONFIG_ID, nightly_sync=True)
        db.add(row)
        db.flush()
    return row


def ensure_default_channel(db: Session) -> None:
    """A library with no channel at all follows David Heath Homebrew."""
    if db.query(VideoChannel.id).first() is None:
        db.add(VideoChannel(handle=DEFAULT_CHANNEL_HANDLE, position=0, enabled=True))
        db.flush()


# ---------------------------------------------------------------------------
# the lease
# ---------------------------------------------------------------------------


def claim_sync(db: Session, now: Optional[datetime] = None) -> bool:
    """Mark a sync as running unless one is already. Commits. True if claimed."""
    now = now or utc_now()
    get_config(db)
    db.commit()
    claimed = (
        db.query(VideoLibraryConfig)
        .filter(
            VideoLibraryConfig.id == CONFIG_ID,
            or_(
                VideoLibraryConfig.last_sync_status.is_(None),
                VideoLibraryConfig.last_sync_status != "running",
                VideoLibraryConfig.last_sync_started_at.is_(None),
                VideoLibraryConfig.last_sync_started_at < now - LEASE,
            ),
        )
        .update(
            {
                VideoLibraryConfig.last_sync_status: "running",
                VideoLibraryConfig.last_sync_started_at: now,
                VideoLibraryConfig.last_sync_detail: None,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    db.expire_all()
    return claimed == 1


def sync_due(now: datetime, config: Optional[VideoLibraryConfig]) -> bool:
    """Should the nightly pass sync now?

    Once a day, from ``NIGHTLY_HOUR_UTC`` on: a server that was down at 02:00
    catches up at its first pass after that instead of skipping a day. Never
    without a key or with the nightly sync switched off.
    """
    if config is None or not config.youtube_api_key or not config.nightly_sync:
        return False
    now = as_utc(now)
    if now.hour < NIGHTLY_HOUR_UTC:
        return False
    window = now.replace(hour=NIGHTLY_HOUR_UTC, minute=0, second=0, microsecond=0)
    started = as_utc(config.last_sync_started_at)
    return started is None or started < window


# ---------------------------------------------------------------------------
# one channel
# ---------------------------------------------------------------------------


def _chunks(values: List[str], size: int = _IN_CHUNK) -> Iterable[List[str]]:
    for start in range(0, len(values), size):
        yield values[start:start + size]


def _videos_by_youtube_id(db: Session, ids: Iterable[str]) -> Dict[str, Video]:
    found: Dict[str, Video] = {}
    for chunk in _chunks(list(ids)):
        for video in db.query(Video).filter(Video.youtube_video_id.in_(chunk)):
            found[video.youtube_video_id] = video
    return found


def _apply_channel(channel: VideoChannel, info: ChannelInfo) -> None:
    channel.youtube_channel_id = info.youtube_channel_id
    channel.uploads_playlist_id = info.uploads_playlist_id
    channel.title = info.title[:300]
    channel.description = info.description
    channel.thumbnail_url = info.thumbnail_url


def _apply_video(video: Video, info: VideoInfo, now: datetime) -> None:
    video.title = info.title
    video.description = info.description
    video.tags = info.tags
    video.tags_text = "\n".join(info.tags) if info.tags else None
    video.published_at = info.published_at
    video.duration_seconds = info.duration_seconds
    video.view_count = info.view_count
    video.like_count = info.like_count
    video.thumbnail_url = info.thumbnail_url
    video.youtube_channel_id = info.youtube_channel_id
    video.channel_title = (info.channel_title or "")[:300] or None
    video.is_available = True
    video.unavailable_reason = None
    video.synced_at = now


def sync_channel(
    db: Session, client: YouTubeClient, channel: VideoChannel, now: datetime
) -> Dict[str, int]:
    """Bring one channel up to date. Flushes; the caller commits."""
    if channel.youtube_channel_id:
        info = client.channel(channel_id=channel.youtube_channel_id)
    else:
        info = client.channel(handle=channel.handle)
    _apply_channel(channel, info)

    # Playlists and their items, in order.
    playlist_infos = client.playlists(info.youtube_channel_id)
    items_by_playlist: Dict[str, List[str]] = {}
    for playlist in playlist_infos:
        try:
            items_by_playlist[playlist.youtube_playlist_id] = client.playlist_video_ids(
                playlist.youtube_playlist_id
            )
        except YouTubePlaylistUnavailable:
            logger.info("video sync: playlist %s is not readable, skipped", playlist.youtube_playlist_id)

    uploads: List[str] = []
    if info.uploads_playlist_id:
        try:
            uploads = client.playlist_video_ids(info.uploads_playlist_id)
        except YouTubePlaylistUnavailable:
            uploads = []
    upload_set: Set[str] = set(uploads)

    seen: List[str] = list(uploads)
    for ids in items_by_playlist.values():
        seen.extend(ids)
    seen = list(dict.fromkeys(seen))
    details = client.videos(seen)

    # Videos: upsert what YouTube serves; mark what it does not.
    existing = _videos_by_youtube_id(db, seen)
    created = 0
    unavailable = 0
    for youtube_id in seen:
        detail = details.get(youtube_id)
        video = existing.get(youtube_id)
        if detail is None:
            if video is not None and video.is_available:
                video.is_available = False
                video.unavailable_reason = "unavailable"
                unavailable += 1
            continue
        if video is None:
            video = Video(youtube_video_id=youtube_id, title=detail.title)
            db.add(video)
            existing[youtube_id] = video
            created += 1
        _apply_video(video, detail, now)
        if youtube_id in upload_set or detail.youtube_channel_id == info.youtube_channel_id:
            video.channel_id = channel.id
    db.flush()

    removed = 0
    seen_set = set(seen)
    for video in db.query(Video).filter(
        Video.channel_id == channel.id, Video.is_available.is_(True)
    ):
        if video.youtube_video_id not in seen_set:
            video.is_available = False
            video.unavailable_reason = "removed"
            removed += 1

    # Playlists: upsert in the channel's order, retire the rest.
    current = {
        p.youtube_playlist_id: p
        for p in db.query(VideoPlaylist).filter(VideoPlaylist.channel_id == channel.id)
    }
    kept: Set[int] = set()
    position = 0
    for playlist_info in playlist_infos:
        if playlist_info.youtube_playlist_id not in items_by_playlist:
            continue
        row = current.get(playlist_info.youtube_playlist_id)
        if row is None:
            row = VideoPlaylist(
                channel_id=channel.id,
                youtube_playlist_id=playlist_info.youtube_playlist_id,
                title=playlist_info.title,
            )
            db.add(row)
        row.title = playlist_info.title
        row.description = playlist_info.description
        row.thumbnail_url = playlist_info.thumbnail_url
        row.position = position
        row.is_available = True
        row.synced_at = now
        position += 1
        db.flush()
        kept.add(row.id)

        db.query(VideoPlaylistItem).filter(VideoPlaylistItem.playlist_id == row.id).delete(
            synchronize_session=False
        )
        item_position = 0
        for youtube_id in items_by_playlist[playlist_info.youtube_playlist_id]:
            video = existing.get(youtube_id)
            if video is None:
                continue  # private or deleted and never seen: nothing to show
            db.add(
                VideoPlaylistItem(
                    playlist_id=row.id, video_id=video.id, position=item_position
                )
            )
            item_position += 1

    for row in current.values():
        if row.id not in kept and row.is_available:
            row.is_available = False
            db.query(VideoPlaylistItem).filter(
                VideoPlaylistItem.playlist_id == row.id
            ).delete(synchronize_session=False)

    channel.last_synced_at = now
    db.flush()
    return {
        "playlists": len(kept),
        "videos": sum(1 for v in existing.values() if v.is_available),
        "new_videos": created,
        "unavailable": unavailable,
        "removed": removed,
    }


# ---------------------------------------------------------------------------
# a whole sync
# ---------------------------------------------------------------------------


def perform_sync(
    db: Session, *, fetch=None, now: Optional[datetime] = None
) -> VideoLibraryConfig:
    """Sync every enabled channel; record the outcome on the config row.

    The caller has claimed the lease (``claim_sync``). Never raises for a
    YouTube problem: it is recorded as ``failed`` with a sentence for the
    admin. Commits.
    """
    now = now or utc_now()
    config = get_config(db)
    key = config.youtube_api_key
    if not key:
        config.last_sync_status = "failed"
        config.last_sync_detail = str(NoApiKey())
        config.last_sync_finished_at = utc_now()
        db.commit()
        return config

    ensure_default_channel(db)
    db.commit()
    client = YouTubeClient(api_key=key, fetch=fetch or http_get)
    totals = {"channels": 0, "playlists": 0, "videos": 0, "new_videos": 0, "unavailable": 0, "removed": 0}
    status, detail = "ok", None
    channels = (
        db.query(VideoChannel)
        .filter(VideoChannel.enabled.is_(True))
        .order_by(VideoChannel.position, VideoChannel.id)
        .all()
    )
    for channel in channels:
        label = channel.title or channel.handle
        try:
            counts = sync_channel(db, client, channel, now)
            db.commit()
        except YouTubeError as exc:
            db.rollback()
            status, detail = "failed", f"{label}: {exc}"[:500]
            break
        totals["channels"] += 1
        for key_name, value in counts.items():
            totals[key_name] += value

    config = get_config(db)
    totals["units"] = client.units
    config.last_sync_status = status
    config.last_sync_finished_at = utc_now()
    config.last_sync_summary = totals
    if detail is None:
        detail = (
            f"{totals['videos']} videos in {totals['playlists']} playlists; "
            f"{totals['new_videos']} new. {client.units} quota units."
        )
    config.last_sync_detail = detail[:500]
    db.commit()
    logger.info(
        "video sync %s: %s channel(s), %s videos, %s new, %s quota units",
        status,
        totals["channels"],
        totals["videos"],
        totals["new_videos"],
        client.units,
    )
    return config


def run_claimed_sync() -> None:
    """``perform_sync`` with its own session (a background task after the claim)."""
    session_local = get_session_local()
    with session_local() as db:
        try:
            perform_sync(db)
        except Exception as exc:  # noqa: BLE001 - never leave the lease "running"
            db.rollback()
            config = get_config(db)
            config.last_sync_status = "failed"
            config.last_sync_detail = f"The sync stopped unexpectedly ({type(exc).__name__})."
            config.last_sync_finished_at = utc_now()
            db.commit()
            logger.warning("video sync crashed (%s)", type(exc).__name__)


def run_nightly_once(now: Optional[datetime] = None) -> bool:
    """One nightly pass: sync if due and not already running. True if it synced."""
    now = now or utc_now()
    session_local = get_session_local()
    with session_local() as db:
        config = db.get(VideoLibraryConfig, CONFIG_ID)
        if not sync_due(now, config):
            return False
        if not claim_sync(db, now):
            return False
    run_claimed_sync()
    return True


async def watch_forever(every_seconds: int = CHECK_EVERY_SECONDS) -> None:
    """Check every ``every_seconds`` until cancelled; a failed pass is logged."""
    while True:
        await asyncio.sleep(every_seconds)
        try:
            await asyncio.to_thread(run_nightly_once)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("video nightly sync check failed (%s)", type(exc).__name__)


def start_watch() -> Optional["asyncio.Task[None]"]:
    """Start the nightly loop, except under ``TESTING=1``."""
    if os.getenv("TESTING") == "1":
        return None
    return asyncio.create_task(watch_forever(), name="video-library-nightly-sync")


async def stop_watch(task: Optional["asyncio.Task[None]"]) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
