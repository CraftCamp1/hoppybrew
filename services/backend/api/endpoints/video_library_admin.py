"""The video library's admin side (#560): the YouTube API key, the nightly
switch, followed channels and "Sync now".

Mounted with the ``_ADMIN`` guard. The key is write-only: ``PUT`` takes it,
and no response carries it -- only ``has_api_key`` and a hint of its last four
characters. ``null`` (or leaving the field out) keeps the stored key, ``""``
clears it.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from Database.Schemas.video_library import (
    AdminChannelOut,
    AdminSettingsOut,
    AdminSettingsUpdate,
    ChannelCreate,
    SyncStatusOut,
)
from modules import video_library_service as service
from modules import video_library_sync

router = APIRouter()

_HTTP_STATUS = {
    service.InvalidApiKey: 422,
    service.InvalidHandle: 422,
    service.DuplicateChannel: 409,
    service.NoApiKey: 409,
    service.SyncAlreadyRunning: 409,
}


def _http_error(exc: service.VideoLibraryError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=str(exc))


@router.get("/video-library/admin/settings", response_model=AdminSettingsOut)
def get_admin_settings(db: Session = Depends(get_db)):
    """Whether a key is set (never the key), the nightly switch, the last sync, channels."""
    result = service.admin_settings(db)
    db.commit()  # the config row is created on first read
    return result


@router.put("/video-library/admin/settings", response_model=AdminSettingsOut)
def update_admin_settings(payload: AdminSettingsUpdate, db: Session = Depends(get_db)):
    """Store or clear the API key, switch the nightly sync on or off."""
    try:
        result = service.update_admin_settings(
            db, api_key=payload.api_key, nightly_sync=payload.nightly_sync
        )
    except service.VideoLibraryError as exc:
        db.rollback()
        raise _http_error(exc)
    db.commit()
    return result


@router.post(
    "/video-library/admin/channels",
    response_model=AdminChannelOut,
    status_code=status.HTTP_201_CREATED,
)
def add_channel(payload: ChannelCreate, db: Session = Depends(get_db)):
    """Follow another channel by its @handle. The next sync fills it in."""
    try:
        result = service.add_channel(db, payload.handle)
    except service.VideoLibraryError as exc:
        db.rollback()
        raise _http_error(exc)
    db.commit()
    return result


@router.post(
    "/video-library/admin/sync",
    response_model=SyncStatusOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def sync_now(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Start a sync now. Answers at once; poll the settings for the outcome."""
    try:
        result = service.start_sync(db)
    except service.VideoLibraryError as exc:
        raise _http_error(exc)
    background_tasks.add_task(video_library_sync.run_claimed_sync)
    return result
