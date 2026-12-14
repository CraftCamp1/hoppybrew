"""The video library for every signed-in user (#560).

Mounted with the ``_READ`` guard (any active user, every method): browsing is
for everybody, and the only writes here are the caller's *own* watch state --
progress, favourite, watch later, rating, notes -- which a viewer may keep as
much as a brewer. Nothing here changes what anybody else sees.

The admin half (the API key, "Sync now", channels) is
``api/endpoints/video_library_admin.py``, behind the admin guard.
"""

from datetime import date
from typing import Callable, List, Optional, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import owner_id_of, require_active_user
from database import get_db
from Database.Schemas.video_library import (
    OverviewOut,
    VideoCardOut,
    VideoDetailOut,
    VideoProgressIn,
    VideoStateOut,
    VideoStateUpdate,
)
from modules import video_library_service as service
from modules.pagination import TOTAL_COUNT_HEADER

router = APIRouter()

T = TypeVar("T")

_HTTP_STATUS = {
    service.VideoNotFound: 404,
    service.InvalidFilter: 422,
}

MAX_PAGE_SIZE = 100


def _http_error(exc: service.VideoLibraryError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=str(exc))


def _write(db: Session, change: Callable[[], T]) -> T:
    """Run ``change`` and commit; once more if a parallel request created the row.

    Two progress saves from two tabs can both find no state row and both insert
    one; the unique (video, user) constraint refuses the second, which then
    simply runs again against the row the first created.
    """
    for attempt in (1, 2):
        try:
            result = change()
            db.commit()
            return result
        except service.VideoLibraryError as exc:
            db.rollback()
            raise _http_error(exc)
        except IntegrityError:
            db.rollback()
            if attempt == 2:
                raise HTTPException(status_code=409, detail="Please try again.")
    raise AssertionError("unreachable")  # pragma: no cover


@router.get("/video-library", response_model=OverviewOut)
def get_overview(
    db: Session = Depends(get_db), user=Depends(require_active_user)
):
    """Sections (playlists in the channel's order) with the caller's progress,
    their "Continue watching" row, counts, and the last sync."""
    return service.overview(db, owner_id_of(user))


@router.get("/video-library/videos", response_model=List[VideoCardOut])
def list_videos(
    response: Response,
    q: Optional[str] = Query(None, max_length=200, description="Words matched in title, description and tags."),
    section: Optional[str] = Query(None, max_length=40, description="A playlist id, or 'other-<channel id>'."),
    channel_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None, description="unwatched, in_progress or watched."),
    favourite: bool = False,
    watch_later: bool = False,
    duration: Optional[str] = Query(None, description="short, medium, long or extra_long."),
    published_from: Optional[date] = None,
    published_to: Optional[date] = None,
    sort: str = Query("playlist"),
    skip: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """One page of videos. The total is in the ``X-Total-Count`` header."""
    params = service.VideoQuery(
        q=q,
        section=section,
        channel_id=channel_id,
        status=status,
        favourite=favourite,
        watch_later=watch_later,
        duration=duration,
        published_from=published_from,
        published_to=published_to,
        sort=sort,
        skip=skip,
        limit=limit,
    )
    try:
        rows, total = service.list_videos(db, owner_id_of(user), params)
    except service.VideoLibraryError as exc:
        raise _http_error(exc)
    response.headers[TOTAL_COUNT_HEADER] = str(total)
    response.headers["Access-Control-Expose-Headers"] = TOTAL_COUNT_HEADER
    return rows


@router.get("/video-library/videos/{video_id}", response_model=VideoDetailOut)
def get_video(
    video_id: int,
    section: Optional[str] = Query(None, max_length=40),
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """One video with the caller's state and its playlist's previous and next."""
    try:
        return service.video_detail(db, owner_id_of(user), video_id, section)
    except service.VideoLibraryError as exc:
        raise _http_error(exc)


@router.patch("/video-library/videos/{video_id}/state", response_model=VideoStateOut)
def update_video_state(
    video_id: int,
    payload: VideoStateUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """Favourite, watch later, rating, notes, or mark (un)watched by hand."""
    changes = payload.model_dump(exclude_unset=True)
    return _write(db, lambda: service.update_state(db, video_id, owner_id_of(user), changes))


@router.post("/video-library/videos/{video_id}/progress", response_model=VideoStateOut)
def save_progress(
    video_id: int,
    payload: VideoProgressIn,
    db: Session = Depends(get_db),
    user=Depends(require_active_user),
):
    """Where playback is. At 90 % of the video (or its end) it counts as watched."""
    return _write(
        db,
        lambda: service.record_progress(
            db,
            video_id,
            owner_id_of(user),
            payload.position_seconds,
            payload.duration_seconds,
            payload.ended,
        ),
    )
