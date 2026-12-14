"""Request and response bodies for the video library (#560).

No response model has a field for the YouTube API key. The admin settings
carry ``has_api_key`` and ``api_key_hint`` (the last four characters) instead,
the same shape as ``notification_settings``' ``has_token``.

``AdminSettingsUpdate.api_key`` is a plain ``Optional[str]`` with no length or
pattern constraint on purpose: a Pydantic refusal (422) echoes the value it
refused under ``input``, which would put the key in a response body. The
service checks the format and words its refusal without the value.
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from Database.Schemas.strict_input import WriteModel


class VideoStateOut(BaseModel):
    status: Literal["unwatched", "in_progress", "watched"]
    position_seconds: int
    watched_at: Optional[datetime] = None
    last_watched_at: Optional[datetime] = None
    favourite: bool
    watch_later: bool
    rating: Optional[int] = None
    notes: Optional[str] = None


class VideoCardOut(BaseModel):
    id: int
    youtube_video_id: str
    title: str
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    published_at: Optional[datetime] = None
    view_count: Optional[int] = None
    channel_title: Optional[str] = None
    is_available: bool
    unavailable_reason: Optional[str] = None
    state: VideoStateOut


class PlaylistContextOut(BaseModel):
    playlist_id: int
    title: str
    index: int
    size: int
    previous: Optional[VideoCardOut] = None
    next: Optional[VideoCardOut] = None


class PlaylistRefOut(BaseModel):
    playlist_id: int
    title: str


class VideoDetailOut(VideoCardOut):
    description: Optional[str] = None
    tags: List[str] = []
    like_count: Optional[int] = None
    playlists: List[PlaylistRefOut] = []
    playlist: Optional[PlaylistContextOut] = None


class SyncStatusOut(BaseModel):
    status: Optional[Literal["running", "ok", "failed"]] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    detail: Optional[str] = None


class ChannelOut(BaseModel):
    id: int
    handle: str
    title: Optional[str] = None
    thumbnail_url: Optional[str] = None
    last_synced_at: Optional[datetime] = None


class SectionOut(BaseModel):
    key: str
    playlist_id: Optional[int] = None
    channel_id: int
    title: str
    thumbnail_url: Optional[str] = None
    video_count: int
    total_seconds: int
    watched_count: int
    in_progress_count: int


class OverviewOut(BaseModel):
    configured: bool
    sync: SyncStatusOut
    channels: List[ChannelOut]
    sections: List[SectionOut]
    continue_watching: List[VideoCardOut]
    total_videos: int
    watched_count: int
    watch_later_count: int
    favourite_count: int


class VideoStateUpdate(WriteModel):
    """A partial update of the signed-in user's state for one video."""

    favourite: Optional[bool] = None
    watch_later: Optional[bool] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    notes: Optional[str] = Field(None, max_length=20000)
    # Only the two a person sets by hand; "in_progress" comes from playback.
    status: Optional[Literal["watched", "unwatched"]] = None


class VideoProgressIn(WriteModel):
    position_seconds: float = Field(..., ge=0, le=86400)
    duration_seconds: Optional[float] = Field(None, ge=0, le=86400)
    ended: bool = False


class AdminChannelOut(BaseModel):
    id: int
    handle: str
    title: Optional[str] = None
    youtube_channel_id: Optional[str] = None
    enabled: bool
    last_synced_at: Optional[datetime] = None


class AdminSettingsOut(BaseModel):
    has_api_key: bool
    api_key_hint: Optional[str] = None
    nightly_sync: bool
    sync: SyncStatusOut
    last_sync_summary: Optional[Dict[str, Any]] = None
    channels: List[AdminChannelOut]
    default_channel_handle: str


class AdminSettingsUpdate(WriteModel):
    # None = keep the stored key, "" = clear it. Unconstrained on purpose
    # (see the module docstring).
    api_key: Optional[str] = None
    nightly_sync: Optional[bool] = None


class ChannelCreate(WriteModel):
    handle: str = Field(..., min_length=1, max_length=200)
