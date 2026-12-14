"""A fake YouTube Data API v3 for the video library tests (#560).

Answers the four list calls the sync makes -- ``channels``, ``playlists``,
``playlistItems`` and ``videos`` -- with bodies shaped like the API reference's
examples (``kind``, ``etag``, ``pageInfo``, ``nextPageToken``, ``items`` with
``snippet`` / ``contentDetails`` / ``statistics``; counts as strings, durations
as ISO 8601, thumbnails keyed by size). It honours ``maxResults`` and
``pageToken``, so paging is exercised, and records every call so a test can
count quota units and check where the key travelled.

Nothing here touches the network: it is passed to the sync as ``fetch``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urlparse

CHANNEL_ID = "UCfakeDavidHeath0000000a"
UPLOADS_ID = "UUfakeDavidHeath0000000a"
HANDLE = "@DavidHeathHomebrew"


def _thumbs(key: str) -> dict:
    base = f"https://i.ytimg.com/vi/{key}"
    return {
        "default": {"url": f"{base}/default.jpg", "width": 120, "height": 90},
        "medium": {"url": f"{base}/mqdefault.jpg", "width": 320, "height": 180},
        "high": {"url": f"{base}/hqdefault.jpg", "width": 480, "height": 360},
    }


def video_resource(
    video_id: str,
    title: str,
    *,
    duration: str = "PT12M30S",
    published: str = "2023-01-15T17:00:06Z",
    views: int = 1000,
    tags: Optional[List[str]] = None,
    description: str = "",
    channel_id: str = CHANNEL_ID,
) -> dict:
    snippet = {
        "publishedAt": published,
        "channelId": channel_id,
        "title": title,
        "description": description,
        "thumbnails": _thumbs(video_id),
        "channelTitle": "David Heath Homebrew",
        "categoryId": "26",
        "liveBroadcastContent": "none",
        "localized": {"title": title, "description": description},
    }
    if tags is not None:
        snippet["tags"] = tags
    return {
        "kind": "youtube#video",
        "etag": f"etag-{video_id}",
        "id": video_id,
        "snippet": snippet,
        "contentDetails": {
            "duration": duration,
            "dimension": "2d",
            "definition": "hd",
            "caption": "false",
            "licensedContent": True,
            "contentRating": {},
            "projection": "rectangular",
        },
        "statistics": {
            "viewCount": str(views),
            "likeCount": str(views // 20),
            "favoriteCount": "0",
            "commentCount": str(views // 100),
        },
    }


class FakeResponse:
    def __init__(self, status_code: int, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("no JSON")
        return self._body


@dataclass
class FakeYouTube:
    """The channel's state on YouTube. Tests mutate it between syncs."""

    playlists: List[dict] = field(default_factory=list)  # [{id, title}]
    playlist_items: Dict[str, List[str]] = field(default_factory=dict)
    uploads: List[str] = field(default_factory=list)
    videos: Dict[str, dict] = field(default_factory=dict)  # id -> video resource
    calls: List[dict] = field(default_factory=list)
    error: Optional[tuple] = None  # (status, body) answered to every call
    errors_for: Dict[str, tuple] = field(default_factory=dict)  # playlistId -> (status, body)

    # -- the fetch the sync calls -------------------------------------------

    def __call__(self, url, *, params=None, headers=None, timeout=None, max_redirects=None):
        params = dict(params or {})
        resource = urlparse(url).path.rsplit("/", 1)[-1]
        self.calls.append(
            {
                "url": url,
                "resource": resource,
                "params": params,
                "headers": dict(headers or {}),
                "timeout": timeout,
                "max_redirects": max_redirects,
            }
        )
        if self.error:
            return FakeResponse(*self.error)
        handler = getattr(self, f"_{resource}")
        return handler(params)

    # -- the four resources -------------------------------------------------

    @staticmethod
    def _page(items: List[dict], params: dict, kind: str) -> FakeResponse:
        size = int(params.get("maxResults", 5))
        start = int(params.get("pageToken") or 0)
        page = items[start:start + size]
        body = {
            "kind": kind,
            "etag": "etag-page",
            "pageInfo": {"totalResults": len(items), "resultsPerPage": size},
            "items": page,
        }
        if start + size < len(items):
            body["nextPageToken"] = str(start + size)
        return FakeResponse(200, body)

    def _channels(self, params: dict) -> FakeResponse:
        wanted = params.get("forHandle") or params.get("id")
        if wanted not in (HANDLE, CHANNEL_ID) and str(wanted).lower() != HANDLE.lower():
            return FakeResponse(
                200,
                {
                    "kind": "youtube#channelListResponse",
                    "etag": "etag-none",
                    "pageInfo": {"totalResults": 0, "resultsPerPage": 5},
                },
            )
        return FakeResponse(
            200,
            {
                "kind": "youtube#channelListResponse",
                "etag": "etag-channel",
                "pageInfo": {"totalResults": 1, "resultsPerPage": 5},
                "items": [
                    {
                        "kind": "youtube#channel",
                        "etag": "etag-c",
                        "id": CHANNEL_ID,
                        "snippet": {
                            "title": "David Heath Homebrew",
                            "description": "Homebrewing made simple.",
                            "customUrl": "@davidheathhomebrew",
                            "publishedAt": "2015-06-02T10:00:00Z",
                            "thumbnails": _thumbs("channel"),
                            "localized": {"title": "David Heath Homebrew"},
                            "country": "GB",
                        },
                        "contentDetails": {
                            "relatedPlaylists": {"likes": "", "uploads": UPLOADS_ID}
                        },
                    }
                ],
            },
        )

    def _playlists(self, params: dict) -> FakeResponse:
        items = [
            {
                "kind": "youtube#playlist",
                "etag": f"etag-{p['id']}",
                "id": p["id"],
                "snippet": {
                    "publishedAt": "2020-01-01T00:00:00Z",
                    "channelId": CHANNEL_ID,
                    "title": p["title"],
                    "description": p.get("description", ""),
                    "thumbnails": _thumbs(p["id"]),
                    "channelTitle": "David Heath Homebrew",
                    "localized": {"title": p["title"], "description": ""},
                },
                "contentDetails": {"itemCount": len(self.playlist_items.get(p["id"], []))},
            }
            for p in self.playlists
        ]
        return self._page(items, params, "youtube#playlistListResponse")

    def _playlistItems(self, params: dict) -> FakeResponse:
        playlist_id = params["playlistId"]
        if playlist_id in self.errors_for:
            return FakeResponse(*self.errors_for[playlist_id])
        ids = self.uploads if playlist_id == UPLOADS_ID else self.playlist_items.get(playlist_id)
        if ids is None:
            return FakeResponse(404, not_found_body("playlistNotFound"))
        items = []
        for video_id in ids:
            details = {"videoId": video_id}
            if video_id in self.videos:
                details["videoPublishedAt"] = self.videos[video_id]["snippet"]["publishedAt"]
            items.append(
                {
                    "kind": "youtube#playlistItem",
                    "etag": f"etag-{playlist_id}-{video_id}",
                    "id": f"{playlist_id}.{video_id}",
                    "contentDetails": details,
                }
            )
        return self._page(items, params, "youtube#playlistItemListResponse")

    def _videos(self, params: dict) -> FakeResponse:
        ids = [i for i in params["id"].split(",") if i]
        assert len(ids) <= 50, "videos.list takes at most 50 ids"
        items = [self.videos[i] for i in ids if i in self.videos]
        return FakeResponse(
            200,
            {
                "kind": "youtube#videoListResponse",
                "etag": "etag-videos",
                "items": items,
                "pageInfo": {"totalResults": len(items), "resultsPerPage": len(items)},
            },
        )

    # -- what the tests read back ----------------------------------------------

    @property
    def units(self) -> int:
        return len(self.calls)

    def count(self, resource: str) -> int:
        return sum(1 for call in self.calls if call["resource"] == resource)


def quota_exceeded_body() -> dict:
    return {
        "error": {
            "code": 403,
            "message": (
                "The request cannot be completed because you have exceeded your "
                "<a href=\"/youtube/v3/getting-started#quota\">quota</a>."
            ),
            "errors": [
                {
                    "message": "The request cannot be completed because you have exceeded your quota.",
                    "domain": "youtube.quota",
                    "reason": "quotaExceeded",
                }
            ],
        }
    }


def bad_key_body() -> dict:
    return {
        "error": {
            "code": 400,
            "message": "API key not valid. Please pass a valid API key.",
            "errors": [
                {
                    "message": "API key not valid. Please pass a valid API key.",
                    "domain": "global",
                    "reason": "badRequest",
                }
            ],
            "status": "INVALID_ARGUMENT",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                    "reason": "API_KEY_INVALID",
                    "domain": "googleapis.com",
                    "metadata": {"service": "youtube.googleapis.com"},
                }
            ],
        }
    }


def not_found_body(reason: str) -> dict:
    return {
        "error": {
            "code": 404,
            "message": "The playlist identified with the request's <code>playlistId</code> parameter cannot be found.",
            "errors": [
                {
                    "message": "The playlist identified with the request's playlistId parameter cannot be found.",
                    "domain": "youtube.playlistItem",
                    "reason": reason,
                    "location": "playlistId",
                    "locationType": "parameter",
                }
            ],
        }
    }


def david_heath() -> FakeYouTube:
    """Two playlists, an upload in neither, one private entry, one cross-listed video."""
    videos = {
        "vidMash0001": video_resource(
            "vidMash0001",
            "Mash pH explained",
            duration="PT14M5S",
            published="2022-03-01T17:00:00Z",
            views=52000,
            tags=["mash", "water chemistry"],
            description=(
                "How mash pH works.\n\n0:00 Intro\n1:30 Why pH matters\n"
                "10:02 Adjusting\n\nKit: https://example.com/kit"
            ),
        ),
        "vidMash0002": video_resource(
            "vidMash0002",
            "Step mashing 100% Pilsner",
            duration="PT22M",
            published="2022-05-01T17:00:00Z",
            views=12000,
            tags=["mash"],
        ),
        "vidFerm0001": video_resource(
            "vidFerm0001",
            "Fermentation temperature control",
            duration="PT8M45S",
            published="2023-02-01T17:00:00Z",
            views=88000,
            tags=["fermentation"],
            description="Keep it cool_ish at 50% of the time",
        ),
        "vidFerm0002": video_resource(
            "vidFerm0002",
            "Pressure fermenting lager",
            duration="PT1H2M3S",
            published="2024-07-01T17:00:00Z",
            views=3000,
            tags=["fermentation", "lager"],
        ),
        "vidOther001": video_resource(
            "vidOther001",
            "Channel update and Q&A",
            duration="PT41M",
            published="2025-01-01T17:00:00Z",
            views=500,
        ),
    }
    return FakeYouTube(
        playlists=[
            {"id": "PLmash", "title": "Mashing"},
            {"id": "PLferm", "title": "Fermentation"},
        ],
        playlist_items={
            # vidPrivate1 is listed but videos.list never returns it.
            "PLmash": ["vidMash0001", "vidPrivate1", "vidMash0002"],
            "PLferm": ["vidFerm0001", "vidFerm0002", "vidMash0001"],
        },
        uploads=["vidOther001", "vidFerm0002", "vidFerm0001", "vidMash0002", "vidMash0001"],
        videos=videos,
    )
