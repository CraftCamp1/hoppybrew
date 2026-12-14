"""A small client for the parts of the YouTube Data API v3 the video library reads (#560).

Four list calls and nothing else, each **1 quota unit** per page whatever
``part`` asks for: ``channels``, ``playlists``, ``playlistItems`` and
``videos``. ``search.list`` (100 units) is never used: a channel's uploads are
a playlist (``contentDetails.relatedPlaylists.uploads``), which lists every
video for 1 unit per 50.

**The key.** It travels in the ``X-Goog-Api-Key`` header, which Google's APIs
accept in place of the ``key=`` query parameter. Kept out of the URL, it cannot
end up in an access log, a ``requests`` exception message or a traceback,
which all print URLs. Nothing here logs it or puts it in an error.

**The network.** Every call goes through ``utils.safe_fetch.safe_get`` (the
egress guard) with a timeout and ``max_redirects=0``: the API never redirects,
and a redirect followed with the key header attached would hand the key to
whoever answered. ``fetch`` is a parameter so tests pass a fake and nothing in
the suite touches the network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, Iterable, Iterator, List, Optional

import requests

from Database.timestamps import as_utc
from utils.safe_fetch import BlockedURLError, safe_get

API_BASE = "https://www.googleapis.com/youtube/v3"
PAGE_SIZE = 50  # the API's maximum for every list call used here
TIMEOUT = (5, 20)  # (connect, read) seconds
# A runaway guard, not a limit anyone should meet: 200 pages is 10 000 items.
MAX_PAGES = 200

Fetch = Callable[..., requests.Response]


class YouTubeError(Exception):
    """A sync could not talk to YouTube. ``str()`` is a sentence for the admin."""


class YouTubeKeyRejected(YouTubeError):
    """The key is wrong, restricted to another API, or the API is not enabled."""


class YouTubeQuotaExceeded(YouTubeError):
    """The project's daily quota is used up (it resets at midnight Pacific time)."""


class YouTubeChannelNotFound(YouTubeError):
    """No channel has that handle or id."""


class YouTubePlaylistUnavailable(YouTubeError):
    """A playlist the channel lists cannot be read (deleted or private since)."""


_KEY_REASONS = {
    "keyInvalid",
    "API_KEY_INVALID",
    "API_KEY_SERVICE_BLOCKED",
    "API_KEY_HTTP_REFERRER_BLOCKED",
    "API_KEY_IP_ADDRESS_BLOCKED",
    "accessNotConfigured",
    "SERVICE_DISABLED",
    "ipRefererBlocked",
}
_QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "RATE_LIMIT_EXCEEDED"}


def _error_reasons(body: object) -> List[str]:
    """Every ``reason`` the API's error body names (both of its error formats)."""
    if not isinstance(body, dict):
        return []
    error = body.get("error")
    if not isinstance(error, dict):
        return []
    reasons: List[str] = []
    for entry in error.get("errors") or []:
        if isinstance(entry, dict) and isinstance(entry.get("reason"), str):
            reasons.append(entry["reason"])
    for entry in error.get("details") or []:
        if isinstance(entry, dict) and isinstance(entry.get("reason"), str):
            reasons.append(entry["reason"])
    if isinstance(error.get("status"), str):
        reasons.append(error["status"])
    return reasons


_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$"
)


def parse_duration(value: Optional[str]) -> Optional[int]:
    """``"PT1H2M3S"`` -> ``3723``. ``None`` for anything that is not a duration.

    ``"P0D"`` (a live stream or a premiere that has not happened) is ``0``.
    """
    if not value or not isinstance(value, str):
        return None
    match = _DURATION_RE.match(value.strip())
    if not match:
        return None
    parts = match.groupdict()
    total = (
        int(parts["days"] or 0) * 86400
        + int(parts["hours"] or 0) * 3600
        + int(parts["minutes"] or 0) * 60
        + float(parts["seconds"] or 0)
    )
    return int(round(total))


def parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    """An RFC 3339 timestamp (``2021-03-04T17:00:11Z``) as aware UTC, else ``None``."""
    if not value or not isinstance(value, str):
        return None
    try:
        return as_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def pick_thumbnail(thumbnails: object) -> Optional[str]:
    """The 16:9 ``medium`` thumbnail (320x180) if there is one, else the best other."""
    if not isinstance(thumbnails, dict):
        return None
    for size in ("medium", "high", "standard", "maxres", "default"):
        entry = thumbnails.get(size)
        if isinstance(entry, dict) and isinstance(entry.get("url"), str):
            return entry["url"]
    return None


def _int_or_none(value: object) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


@dataclass
class ChannelInfo:
    youtube_channel_id: str
    title: str
    description: Optional[str]
    thumbnail_url: Optional[str]
    uploads_playlist_id: Optional[str]


@dataclass
class PlaylistInfo:
    youtube_playlist_id: str
    title: str
    description: Optional[str]
    thumbnail_url: Optional[str]
    item_count: Optional[int]


@dataclass
class VideoInfo:
    youtube_video_id: str
    title: str
    description: Optional[str]
    tags: List[str]
    published_at: Optional[datetime]
    duration_seconds: Optional[int]
    view_count: Optional[int]
    like_count: Optional[int]
    thumbnail_url: Optional[str]
    youtube_channel_id: Optional[str]
    channel_title: Optional[str]


@dataclass
class YouTubeClient:
    """One sync's worth of calls. ``units`` counts the quota they cost."""

    api_key: str
    fetch: Fetch = safe_get
    units: int = 0
    calls: List[str] = field(default_factory=list)

    # -- transport ---------------------------------------------------------

    def _get(self, resource: str, params: Dict[str, object]) -> dict:
        url = f"{API_BASE}/{resource}"
        self.units += 1
        self.calls.append(resource)
        try:
            response = self.fetch(
                url,
                params=params,
                headers={"X-Goog-Api-Key": self.api_key, "Accept": "application/json"},
                timeout=TIMEOUT,
                max_redirects=0,
            )
        except BlockedURLError as exc:
            raise YouTubeError(f"The YouTube API could not be reached ({exc}).") from None
        except requests.RequestException as exc:
            # The exception text holds the URL (never the key, which is in a
            # header), but the type is all the admin needs.
            raise YouTubeError(
                f"The YouTube API could not be reached ({type(exc).__name__})."
            ) from None

        try:
            body = response.json()
        except ValueError:
            body = None

        if response.status_code == 200 and isinstance(body, dict):
            return body

        reasons = set(_error_reasons(body))
        if reasons & _QUOTA_REASONS:
            raise YouTubeQuotaExceeded(
                "The YouTube API quota for today is used up. It resets at "
                "midnight Pacific time; the next sync will pick up from there."
            )
        # The channel is always the first call of a sync, so a 400/403 there with
        # no reason we know is the key as well.
        first_call_refused = resource == "channels" and response.status_code in (400, 401, 403)
        if reasons & _KEY_REASONS or first_call_refused:
            raise YouTubeKeyRejected(
                "YouTube refused the API key. Check that it is copied whole, that "
                "the YouTube Data API v3 is enabled for its Google Cloud project, "
                "and that its API restriction allows the YouTube Data API v3."
            )
        if resource == "playlistItems" and response.status_code in (403, 404):
            raise YouTubePlaylistUnavailable("YouTube no longer serves that playlist.")
        raise YouTubeError(
            f"The YouTube API answered {response.status_code} to a {resource} request."
        )

    def _pages(self, resource: str, params: Dict[str, object]) -> Iterator[dict]:
        token: Optional[str] = None
        for _ in range(MAX_PAGES):
            page_params = dict(params, maxResults=PAGE_SIZE)
            if token:
                page_params["pageToken"] = token
            body = self._get(resource, page_params)
            yield body
            token = body.get("nextPageToken")
            if not token:
                return

    # -- the four calls ----------------------------------------------------

    def channel(self, *, handle: Optional[str] = None, channel_id: Optional[str] = None) -> ChannelInfo:
        params: Dict[str, object] = {"part": "snippet,contentDetails"}
        if channel_id:
            params["id"] = channel_id
        elif handle:
            params["forHandle"] = handle if handle.startswith("@") else f"@{handle}"
        else:  # pragma: no cover - the callers always pass one
            raise ValueError("handle or channel_id is required")
        body = self._get("channels", params)
        items = body.get("items") or []
        if not items:
            raise YouTubeChannelNotFound(
                f"YouTube has no channel {channel_id or params.get('forHandle')}."
            )
        item = items[0]
        snippet = item.get("snippet") or {}
        related = (item.get("contentDetails") or {}).get("relatedPlaylists") or {}
        return ChannelInfo(
            youtube_channel_id=item["id"],
            title=snippet.get("title") or str(params.get("forHandle") or item["id"]),
            description=snippet.get("description"),
            thumbnail_url=pick_thumbnail(snippet.get("thumbnails")),
            uploads_playlist_id=related.get("uploads") or None,
        )

    def playlists(self, channel_id: str) -> List[PlaylistInfo]:
        """The channel's playlists in the order the API lists them."""
        found: List[PlaylistInfo] = []
        for body in self._pages(
            "playlists", {"part": "snippet,contentDetails", "channelId": channel_id}
        ):
            for item in body.get("items") or []:
                snippet = item.get("snippet") or {}
                if not item.get("id"):
                    continue
                found.append(
                    PlaylistInfo(
                        youtube_playlist_id=item["id"],
                        title=(snippet.get("title") or item["id"])[:300],
                        description=snippet.get("description"),
                        thumbnail_url=pick_thumbnail(snippet.get("thumbnails")),
                        item_count=_int_or_none(
                            (item.get("contentDetails") or {}).get("itemCount")
                        ),
                    )
                )
        return found

    def playlist_video_ids(self, playlist_id: str) -> List[str]:
        """Video ids in playlist order. A video listed twice is kept once, first place."""
        ids: List[str] = []
        seen = set()
        for body in self._pages(
            "playlistItems", {"part": "contentDetails", "playlistId": playlist_id}
        ):
            for item in body.get("items") or []:
                video_id = (item.get("contentDetails") or {}).get("videoId")
                if video_id and video_id not in seen:
                    seen.add(video_id)
                    ids.append(video_id)
        return ids

    def videos(self, video_ids: Iterable[str]) -> Dict[str, VideoInfo]:
        """Details for every id YouTube still serves, 50 per call.

        An id that is missing from the answer is private or deleted.
        """
        ids = list(dict.fromkeys(video_ids))
        found: Dict[str, VideoInfo] = {}
        for start in range(0, len(ids), PAGE_SIZE):
            batch = ids[start:start + PAGE_SIZE]
            body = self._get(
                "videos",
                {"part": "snippet,contentDetails,statistics", "id": ",".join(batch)},
            )
            for item in body.get("items") or []:
                if not item.get("id"):
                    continue
                snippet = item.get("snippet") or {}
                stats = item.get("statistics") or {}
                tags = [t for t in snippet.get("tags") or [] if isinstance(t, str)]
                found[item["id"]] = VideoInfo(
                    youtube_video_id=item["id"],
                    title=(snippet.get("title") or item["id"])[:300],
                    description=snippet.get("description"),
                    tags=tags,
                    published_at=parse_timestamp(snippet.get("publishedAt")),
                    duration_seconds=parse_duration(
                        (item.get("contentDetails") or {}).get("duration")
                    ),
                    view_count=_int_or_none(stats.get("viewCount")),
                    like_count=_int_or_none(stats.get("likeCount")),
                    thumbnail_url=pick_thumbnail(snippet.get("thumbnails")),
                    youtube_channel_id=snippet.get("channelId"),
                    channel_title=(snippet.get("channelTitle") or None),
                )
        return found
