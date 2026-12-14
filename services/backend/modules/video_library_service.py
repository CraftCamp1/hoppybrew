"""The video library's reads and the user's own state (#560).

No FastAPI here: the functions take a ``Session`` and refuse with the
``VideoLibraryError`` subclasses below, which ``api/endpoints/video_library*.py``
map to HTTP statuses in one ``_HTTP_STATUS`` table each.

``user_id`` is the signed-in user's id (``auth.owner_id_of``), or ``None`` on an
install with auth off -- every per-user query matches ``user_id IS NULL`` then,
the same convention as ``notification_settings``.

Fetching from YouTube is in ``modules/video_library_sync``; this module only
reads what a sync stored, plus the admin settings around it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, case, exists, func, or_
from sqlalchemy.orm import Session

from Database.Models.video_library import (
    Video,
    VideoChannel,
    VideoLibraryConfig,
    VideoPlaylist,
    VideoPlaylistItem,
    VideoUserState,
)
from Database.timestamps import UTC, utc_now
from modules import video_library_sync as sync

WATCHED_FRACTION = 0.9
CONTINUE_WATCHING_LIMIT = 12
STATUSES = ("unwatched", "in_progress", "watched")
# Upper bounds are exclusive; seconds.
DURATION_BANDS: Dict[str, Tuple[int, Optional[int]]] = {
    "short": (0, 10 * 60),
    "medium": (10 * 60, 20 * 60),
    "long": (20 * 60, 40 * 60),
    "extra_long": (40 * 60, None),
}
SORTS = (
    "playlist",
    "newest",
    "oldest",
    "most_viewed",
    "longest",
    "shortest",
    "recently_watched",
)
OTHER_PREFIX = "other-"
MAX_SEARCH_WORDS = 8

_API_KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{20,100}$")
_HANDLE_RE = re.compile(r"^@?([A-Za-z0-9._\-]{3,30})$")
_HANDLE_URL_RE = re.compile(r"^(?:https?://)?(?:www\.|m\.)?youtube\.com/@([A-Za-z0-9._\-]{3,30})/?.*$")


# ---------------------------------------------------------------------------
# errors
# ---------------------------------------------------------------------------


class VideoLibraryError(Exception):
    """Base for a refused request. ``str()`` is the detail the API returns."""


class VideoNotFound(VideoLibraryError):
    pass


class InvalidFilter(VideoLibraryError):
    pass


class InvalidApiKey(VideoLibraryError):
    pass


class InvalidHandle(VideoLibraryError):
    pass


class DuplicateChannel(VideoLibraryError):
    pass


class NoApiKey(VideoLibraryError):
    pass


class SyncAlreadyRunning(VideoLibraryError):
    pass


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _user_matches(user_id: Optional[int]):
    if user_id is None:
        return VideoUserState.user_id.is_(None)
    return VideoUserState.user_id == user_id


def _state_join(user_id: Optional[int]):
    return and_(VideoUserState.video_id == Video.id, _user_matches(user_id))


def escape_like(value: str) -> str:
    """``value`` with LIKE's wildcards made literal (escape character ``\\``)."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def mask_key(key: Optional[str]) -> Optional[str]:
    """``"••••x1Yz"``: the last four characters only, and only of a long key."""
    if not key:
        return None
    return "•" * 8 + (key[-4:] if len(key) >= 16 else "")


def state_dict(state: Optional[VideoUserState]) -> Dict[str, Any]:
    if state is None:
        return {
            "status": "unwatched",
            "position_seconds": 0,
            "watched_at": None,
            "last_watched_at": None,
            "favourite": False,
            "watch_later": False,
            "rating": None,
            "notes": None,
        }
    return {
        "status": state.status,
        "position_seconds": state.position_seconds or 0,
        "watched_at": state.watched_at,
        "last_watched_at": state.last_watched_at,
        "favourite": bool(state.favourite),
        "watch_later": bool(state.watch_later),
        "rating": state.rating,
        "notes": state.notes,
    }


def card_dict(video: Video, state: Optional[VideoUserState]) -> Dict[str, Any]:
    return {
        "id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "title": video.title,
        "thumbnail_url": video.thumbnail_url,
        "duration_seconds": video.duration_seconds,
        "published_at": video.published_at,
        "view_count": video.view_count,
        "channel_title": video.channel_title,
        "is_available": bool(video.is_available),
        "unavailable_reason": video.unavailable_reason,
        "state": state_dict(state),
    }


def _sync_dict(config: Optional[VideoLibraryConfig]) -> Dict[str, Any]:
    return {
        "status": config.last_sync_status if config else None,
        "started_at": config.last_sync_started_at if config else None,
        "finished_at": config.last_sync_finished_at if config else None,
        "detail": config.last_sync_detail if config else None,
    }


# ---------------------------------------------------------------------------
# overview: sections, continue watching, counts
# ---------------------------------------------------------------------------


def overview(db: Session, user_id: Optional[int]) -> Dict[str, Any]:
    config = db.get(VideoLibraryConfig, sync.CONFIG_ID)
    channels = db.query(VideoChannel).order_by(VideoChannel.position, VideoChannel.id).all()

    watched = func.sum(case((VideoUserState.status == "watched", 1), else_=0))
    in_progress = func.sum(case((VideoUserState.status == "in_progress", 1), else_=0))
    playlist_rows = (
        db.query(
            VideoPlaylist,
            func.count(Video.id),
            func.coalesce(func.sum(Video.duration_seconds), 0),
            func.coalesce(watched, 0),
            func.coalesce(in_progress, 0),
        )
        .join(VideoChannel, VideoChannel.id == VideoPlaylist.channel_id)
        .join(VideoPlaylistItem, VideoPlaylistItem.playlist_id == VideoPlaylist.id)
        .join(Video, and_(Video.id == VideoPlaylistItem.video_id, Video.is_available.is_(True)))
        .outerjoin(VideoUserState, _state_join(user_id))
        .filter(VideoPlaylist.is_available.is_(True))
        .group_by(VideoPlaylist.id, VideoChannel.position)
        .order_by(VideoChannel.position, VideoPlaylist.channel_id, VideoPlaylist.position)
        .all()
    )
    sections: List[Dict[str, Any]] = []
    by_channel: Dict[int, List[Dict[str, Any]]] = {}
    for playlist, count, seconds, done, started in playlist_rows:
        by_channel.setdefault(playlist.channel_id, []).append(
            {
                "key": str(playlist.id),
                "playlist_id": playlist.id,
                "channel_id": playlist.channel_id,
                "title": playlist.title,
                "thumbnail_url": playlist.thumbnail_url,
                "video_count": int(count or 0),
                "total_seconds": int(seconds or 0),
                "watched_count": int(done or 0),
                "in_progress_count": int(started or 0),
            }
        )

    in_no_playlist = ~exists().where(VideoPlaylistItem.video_id == Video.id)
    other_rows = (
        db.query(
            Video.channel_id,
            func.count(Video.id),
            func.coalesce(func.sum(Video.duration_seconds), 0),
            func.coalesce(watched, 0),
            func.coalesce(in_progress, 0),
        )
        .outerjoin(VideoUserState, _state_join(user_id))
        .filter(Video.channel_id.isnot(None), Video.is_available.is_(True), in_no_playlist)
        .group_by(Video.channel_id)
        .all()
    )
    other = {row[0]: row for row in other_rows}

    for channel in channels:
        sections.extend(by_channel.get(channel.id, []))
        row = other.get(channel.id)
        if row and row[1]:
            sections.append(
                {
                    "key": f"{OTHER_PREFIX}{channel.id}",
                    "playlist_id": None,
                    "channel_id": channel.id,
                    "title": "Other uploads",
                    "thumbnail_url": None,
                    "video_count": int(row[1]),
                    "total_seconds": int(row[2] or 0),
                    "watched_count": int(row[3] or 0),
                    "in_progress_count": int(row[4] or 0),
                }
            )

    continue_rows = (
        db.query(Video, VideoUserState)
        .join(VideoUserState, _state_join(user_id))
        .filter(VideoUserState.status == "in_progress", Video.is_available.is_(True))
        .order_by(VideoUserState.last_watched_at.desc().nulls_last(), Video.id)
        .limit(CONTINUE_WATCHING_LIMIT)
        .all()
    )

    def _count_state(*conditions) -> int:
        return (
            db.query(func.count(VideoUserState.id))
            .join(Video, Video.id == VideoUserState.video_id)
            .filter(_user_matches(user_id), *conditions)
            .scalar()
            or 0
        )

    total_videos = (
        db.query(func.count(Video.id)).filter(Video.is_available.is_(True)).scalar() or 0
    )
    return {
        "configured": bool(config and config.youtube_api_key),
        "sync": _sync_dict(config),
        "channels": [
            {
                "id": c.id,
                "handle": c.handle,
                "title": c.title,
                "thumbnail_url": c.thumbnail_url,
                "last_synced_at": c.last_synced_at,
            }
            for c in channels
        ],
        "sections": sections,
        "continue_watching": [card_dict(v, s) for v, s in continue_rows],
        "total_videos": int(total_videos),
        "watched_count": _count_state(
            VideoUserState.status == "watched", Video.is_available.is_(True)
        ),
        "watch_later_count": _count_state(VideoUserState.watch_later.is_(True)),
        "favourite_count": _count_state(VideoUserState.favourite.is_(True)),
    }


# ---------------------------------------------------------------------------
# the list: search, filters, sort, pages
# ---------------------------------------------------------------------------


@dataclass
class VideoQuery:
    q: Optional[str] = None
    section: Optional[str] = None
    channel_id: Optional[int] = None
    status: Optional[str] = None
    favourite: bool = False
    watch_later: bool = False
    duration: Optional[str] = None
    published_from: Optional[date] = None
    published_to: Optional[date] = None
    sort: str = "playlist"
    skip: int = 0
    limit: int = 24


def _parse_section(section: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    """``"12"`` -> playlist 12; ``"other-3"`` -> channel 3's other uploads."""
    if not section:
        return None, None
    if section.isdigit():
        return int(section), None
    if section.startswith(OTHER_PREFIX) and section[len(OTHER_PREFIX):].isdigit():
        return None, int(section[len(OTHER_PREFIX):])
    raise InvalidFilter(f"Unknown section {section!r}.")


def list_videos(
    db: Session, user_id: Optional[int], params: VideoQuery
) -> Tuple[List[Dict[str, Any]], int]:
    if params.status is not None and params.status not in STATUSES:
        raise InvalidFilter(f"Status must be one of {', '.join(STATUSES)}.")
    if params.duration is not None and params.duration not in DURATION_BANDS:
        raise InvalidFilter(f"Duration must be one of {', '.join(DURATION_BANDS)}.")
    if params.sort not in SORTS:
        raise InvalidFilter(f"Sort must be one of {', '.join(SORTS)}.")
    playlist_id, other_channel = _parse_section(params.section)

    query = db.query(Video, VideoUserState).outerjoin(
        VideoUserState, _state_join(user_id)
    )

    # A video that left YouTube still shows where the user put it themselves.
    user_list = params.favourite or params.watch_later or params.status in ("watched", "in_progress")
    if not user_list:
        query = query.filter(Video.is_available.is_(True))

    if playlist_id is not None:
        query = query.join(
            VideoPlaylistItem,
            and_(
                VideoPlaylistItem.video_id == Video.id,
                VideoPlaylistItem.playlist_id == playlist_id,
            ),
        )
    if other_channel is not None:
        query = query.filter(
            Video.channel_id == other_channel,
            ~exists().where(VideoPlaylistItem.video_id == Video.id),
        )
    if params.channel_id is not None:
        query = query.filter(Video.channel_id == params.channel_id)

    if params.q:
        for word in params.q.split()[:MAX_SEARCH_WORDS]:
            pattern = f"%{escape_like(word)}%"
            query = query.filter(
                or_(
                    Video.title.ilike(pattern, escape="\\"),
                    Video.description.ilike(pattern, escape="\\"),
                    Video.tags_text.ilike(pattern, escape="\\"),
                )
            )

    if params.status == "unwatched":
        query = query.filter(
            or_(VideoUserState.id.is_(None), VideoUserState.status == "unwatched")
        )
    elif params.status:
        query = query.filter(VideoUserState.status == params.status)
    if params.favourite:
        query = query.filter(VideoUserState.favourite.is_(True))
    if params.watch_later:
        query = query.filter(VideoUserState.watch_later.is_(True))

    if params.duration:
        low, high = DURATION_BANDS[params.duration]
        query = query.filter(Video.duration_seconds >= low)
        if high is not None:
            query = query.filter(Video.duration_seconds < high)
    if params.published_from:
        query = query.filter(
            Video.published_at >= datetime.combine(params.published_from, datetime.min.time(), tzinfo=UTC)
        )
    if params.published_to:
        until = datetime.combine(params.published_to + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
        query = query.filter(Video.published_at < until)

    total = query.count()

    if params.sort == "playlist":
        if playlist_id is not None:
            order = [VideoPlaylistItem.position.asc()]
        else:
            # The page's own order: by section (channel, then playlist), then by
            # place in it; videos in no playlist after, newest first.
            first_place = (
                db.query(
                    func.min(
                        # A playlist holds at most 5 000 videos on YouTube.
                        VideoChannel.position * 10_000_000
                        + VideoPlaylist.position * 10_000
                        + VideoPlaylistItem.position
                    )
                )
                .select_from(VideoPlaylistItem)
                .join(VideoPlaylist, VideoPlaylist.id == VideoPlaylistItem.playlist_id)
                .join(VideoChannel, VideoChannel.id == VideoPlaylist.channel_id)
                .filter(VideoPlaylistItem.video_id == Video.id)
                .correlate(Video)
                .scalar_subquery()
            )
            order = [first_place.asc().nulls_last(), Video.published_at.desc().nulls_last()]
    elif params.sort == "newest":
        order = [Video.published_at.desc().nulls_last()]
    elif params.sort == "oldest":
        order = [Video.published_at.asc().nulls_last()]
    elif params.sort == "most_viewed":
        order = [Video.view_count.desc().nulls_last()]
    elif params.sort == "longest":
        order = [Video.duration_seconds.desc().nulls_last()]
    elif params.sort == "shortest":
        order = [Video.duration_seconds.asc().nulls_last()]
    else:  # recently_watched
        order = [VideoUserState.last_watched_at.desc().nulls_last()]

    rows = (
        query.order_by(*order, Video.id.asc())
        .offset(max(0, params.skip))
        .limit(max(1, params.limit))
        .all()
    )
    return [card_dict(video, state) for video, state in rows], total


# ---------------------------------------------------------------------------
# one video
# ---------------------------------------------------------------------------


def _get_video(db: Session, video_id: int) -> Video:
    video = db.get(Video, video_id)
    if video is None:
        raise VideoNotFound(f"No video with id {video_id}.")
    return video


def _get_state(db: Session, video_id: int, user_id: Optional[int]) -> Optional[VideoUserState]:
    return (
        db.query(VideoUserState)
        .filter(VideoUserState.video_id == video_id, _user_matches(user_id))
        .first()
    )


def _neighbour(db: Session, user_id: Optional[int], playlist_id: int, position: int, before: bool):
    query = (
        db.query(Video, VideoUserState)
        .join(VideoPlaylistItem, VideoPlaylistItem.video_id == Video.id)
        .outerjoin(VideoUserState, _state_join(user_id))
        .filter(VideoPlaylistItem.playlist_id == playlist_id, Video.is_available.is_(True))
    )
    if before:
        query = query.filter(VideoPlaylistItem.position < position).order_by(
            VideoPlaylistItem.position.desc()
        )
    else:
        query = query.filter(VideoPlaylistItem.position > position).order_by(
            VideoPlaylistItem.position.asc()
        )
    row = query.first()
    return card_dict(*row) if row else None


def video_detail(
    db: Session, user_id: Optional[int], video_id: int, section: Optional[str] = None
) -> Dict[str, Any]:
    video = _get_video(db, video_id)
    state = _get_state(db, video_id, user_id)

    memberships = (
        db.query(VideoPlaylistItem, VideoPlaylist)
        .join(VideoPlaylist, VideoPlaylist.id == VideoPlaylistItem.playlist_id)
        .join(VideoChannel, VideoChannel.id == VideoPlaylist.channel_id)
        .filter(VideoPlaylistItem.video_id == video_id, VideoPlaylist.is_available.is_(True))
        .order_by(VideoChannel.position, VideoPlaylist.position)
        .all()
    )
    wanted: Optional[int] = None
    try:
        wanted, _ = _parse_section(section)
    except InvalidFilter:
        wanted = None
    current = next((m for m in memberships if m[1].id == wanted), None) or (
        memberships[0] if memberships else None
    )

    playlist_context = None
    if current is not None:
        item, playlist = current
        size = (
            db.query(func.count(VideoPlaylistItem.id))
            .join(Video, Video.id == VideoPlaylistItem.video_id)
            .filter(VideoPlaylistItem.playlist_id == playlist.id, Video.is_available.is_(True))
            .scalar()
            or 0
        )
        index = (
            db.query(func.count(VideoPlaylistItem.id))
            .join(Video, Video.id == VideoPlaylistItem.video_id)
            .filter(
                VideoPlaylistItem.playlist_id == playlist.id,
                Video.is_available.is_(True),
                VideoPlaylistItem.position < item.position,
            )
            .scalar()
            or 0
        )
        playlist_context = {
            "playlist_id": playlist.id,
            "title": playlist.title,
            "index": int(index),
            "size": int(size),
            "previous": _neighbour(db, user_id, playlist.id, item.position, before=True),
            "next": _neighbour(db, user_id, playlist.id, item.position, before=False),
        }

    detail = card_dict(video, state)
    detail.update(
        {
            "description": video.description,
            "tags": list(video.tags or []),
            "like_count": video.like_count,
            "playlists": [{"playlist_id": p.id, "title": p.title} for _, p in memberships],
            "playlist": playlist_context,
        }
    )
    return detail


# ---------------------------------------------------------------------------
# the user's own state
# ---------------------------------------------------------------------------


def _state_for_update(db: Session, video_id: int, user_id: Optional[int]) -> VideoUserState:
    _get_video(db, video_id)
    state = _get_state(db, video_id, user_id)
    if state is None:
        state = VideoUserState(
            video_id=video_id,
            user_id=user_id,
            status="unwatched",
            position_seconds=0,
            favourite=False,
            watch_later=False,
        )
        db.add(state)
    return state


def _mark_watched(state: VideoUserState, now: datetime) -> None:
    if state.status != "watched":
        state.status = "watched"
        state.watched_at = now
        # Watched is done: it leaves Watch later, as on YouTube.
        state.watch_later = False
        state.watch_later_at = None


def update_state(
    db: Session,
    video_id: int,
    user_id: Optional[int],
    changes: Dict[str, Any],
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Apply a partial update (only the keys present). Flushes; the caller commits."""
    now = now or utc_now()
    state = _state_for_update(db, video_id, user_id)
    if "favourite" in changes and changes["favourite"] is not None:
        state.favourite = bool(changes["favourite"])
    if "watch_later" in changes and changes["watch_later"] is not None:
        state.watch_later = bool(changes["watch_later"])
        state.watch_later_at = now if state.watch_later else None
    if "rating" in changes:
        state.rating = changes["rating"]
    if "notes" in changes:
        notes = (changes["notes"] or "").strip()
        state.notes = notes or None
    status = changes.get("status")
    if status == "watched":
        _mark_watched(state, now)
    elif status == "unwatched":
        state.status = "unwatched"
        state.watched_at = None
        state.position_seconds = 0
    db.flush()
    return state_dict(state)


def record_progress(
    db: Session,
    video_id: int,
    user_id: Optional[int],
    position_seconds: float,
    duration_seconds: Optional[float] = None,
    ended: bool = False,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Store where playback is. At 90 % (or the end) the video counts as watched.

    The duration YouTube reported at sync time wins over the player's, which a
    client could get wrong; the player's is only used when there is none.
    Flushes; the caller commits.
    """
    now = now or utc_now()
    state = _state_for_update(db, video_id, user_id)
    video = db.get(Video, video_id)
    duration = video.duration_seconds or (int(duration_seconds) if duration_seconds else None)
    position = max(0, int(position_seconds))
    if duration:
        position = min(position, duration)
    state.position_seconds = position
    state.last_watched_at = now
    if ended or (duration and position >= WATCHED_FRACTION * duration):
        _mark_watched(state, now)
    elif state.status != "watched" and position > 0:
        state.status = "in_progress"
    db.flush()
    return state_dict(state)


# ---------------------------------------------------------------------------
# admin: the key, the nightly switch, channels, "Sync now"
# ---------------------------------------------------------------------------


def admin_settings(db: Session) -> Dict[str, Any]:
    config = sync.get_config(db)
    channels = db.query(VideoChannel).order_by(VideoChannel.position, VideoChannel.id).all()
    return {
        "has_api_key": bool(config.youtube_api_key),
        "api_key_hint": mask_key(config.youtube_api_key),
        "nightly_sync": bool(config.nightly_sync),
        "sync": _sync_dict(config),
        "last_sync_summary": config.last_sync_summary,
        "channels": [
            {
                "id": c.id,
                "handle": c.handle,
                "title": c.title,
                "youtube_channel_id": c.youtube_channel_id,
                "enabled": bool(c.enabled),
                "last_synced_at": c.last_synced_at,
            }
            for c in channels
        ],
        "default_channel_handle": sync.DEFAULT_CHANNEL_HANDLE,
    }


def update_admin_settings(
    db: Session, *, api_key: Optional[str] = None, nightly_sync: Optional[bool] = None
) -> Dict[str, Any]:
    """``api_key``: ``None`` keeps the stored key, ``""`` clears it.

    The refusal never repeats the value: it is a secret even when it is wrong.
    Flushes; the caller commits.
    """
    config = sync.get_config(db)
    if api_key is not None:
        key = api_key.strip()
        if key and not _API_KEY_RE.match(key):
            raise InvalidApiKey(
                "That does not look like a Google API key: it should be one "
                "word of letters, digits, '-' and '_' (usually 39 characters, "
                "starting with 'AIza')."
            )
        config.youtube_api_key = key or None
    if nightly_sync is not None:
        config.nightly_sync = bool(nightly_sync)
    db.flush()
    return admin_settings(db)


def normalise_handle(value: str) -> str:
    """``"@Name"``, ``"Name"`` or ``"https://www.youtube.com/@Name"`` -> ``"@Name"``."""
    text = (value or "").strip()
    match = _HANDLE_URL_RE.match(text) or _HANDLE_RE.match(text)
    if not match:
        raise InvalidHandle(
            "Give the channel's handle, such as @DavidHeathHomebrew, or its "
            "youtube.com/@... address."
        )
    return f"@{match.group(1)}"


def add_channel(db: Session, handle: str) -> Dict[str, Any]:
    """Follow another channel; the next sync resolves and fills it. Flushes."""
    normalised = normalise_handle(handle)
    # The first channel is the default one, so adding another never replaces it.
    sync.ensure_default_channel(db)
    clash = (
        db.query(VideoChannel.id)
        .filter(func.lower(VideoChannel.handle) == normalised.lower())
        .first()
    )
    if clash:
        raise DuplicateChannel(f"The library already follows {normalised}.")
    last = db.query(func.max(VideoChannel.position)).scalar()
    channel = VideoChannel(handle=normalised, position=(last or 0) + 1, enabled=True)
    db.add(channel)
    db.flush()
    return {
        "id": channel.id,
        "handle": channel.handle,
        "title": channel.title,
        "youtube_channel_id": channel.youtube_channel_id,
        "enabled": True,
        "last_synced_at": None,
    }


def start_sync(db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Claim the sync lease for a "Sync now". The caller runs the sync after."""
    config = sync.get_config(db)
    if not config.youtube_api_key:
        db.commit()
        raise NoApiKey(str(sync.NoApiKey()))
    if not sync.claim_sync(db, now):
        raise SyncAlreadyRunning("A sync is already running. It usually takes under a minute.")
    return _sync_dict(sync.get_config(db))
