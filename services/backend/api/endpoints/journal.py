"""The Tasting Journal (``0106``): ``/journal``.

A thin router over ``modules/journal_service.py``. Mounted with the ``_READ``
guard (any active user, every method), like the video library: everything here
is the caller's own, and nothing changes what anybody else sees. An entry or
photo of somebody else is a 404, like one that does not exist.

The ids in the paths are UUIDs the client makes, so it can save without a
connection and send later, and send again when it did not hear the answer.
"""

from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from api.endpoints.ai_chat import in_use
from auth import owner_id_of, require_active_user
from database import get_db, get_session_local
from Database.Schemas.journal import (
    JournalEntry,
    JournalEntryWrite,
    JournalPhotoUpdate,
    PhotoKind,
)
from Database.timestamps import utc_now
from modules import journal_photos, journal_service, tasting_service
from modules.ai_chat import chats, photo_consent, photo_reading, settings as ai_settings, turn
from modules.pagination import PaginationParams, paginate
from rate_limit import limiter
from utils.upload_limits import too_large

router = APIRouter()

_HTTP_STATUS = {
    journal_service.EntryNotFound: 404,
    journal_service.PhotoNotFound: 404,
    journal_service.EmptyEntry: 422,
    journal_service.IdTaken: 409,
    journal_service.JournalFull: 409,
    journal_photos.PhotoRefused: 422,
    tasting_service.TastedInTheFuture: 422,
    tasting_service.UnknownFlavour: 422,
}
_REFUSALS = tuple(_HTTP_STATUS)

# A list of a hundred entries asks for as many thumbnails, and scrolling asks
# for more. The app-wide limit (300 a minute for an address) is for the API.
PHOTO_RATE_LIMIT = "1500/minute"


def _http_error(exc) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


def _owner(
    user=Depends(require_active_user),
    for_user: Optional[int] = Query(
        None,
        description=(
            "Whose journal the client means. Another account being signed in "
            "is a 412, so entries that waited on a shared phone never end up in "
            "somebody else's journal"
        ),
    ),
) -> Optional[int]:
    """The caller's id; None with sign-in switched off."""
    owner = owner_id_of(user)
    if owner is not None and for_user is not None and for_user != owner:
        raise HTTPException(status_code=412, detail="You are signed in as somebody else.")
    return owner


@router.get("/journal/entries", response_model=List[JournalEntry], summary="My journal")
def list_entries(
    response: Response,
    trip: Optional[str] = Query(None, description="Only this trip"),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """The latest first; an entry without a date comes last."""
    return paginate(journal_service.entries_query(db, owner, trip), response, pagination)


@router.put(
    "/journal/entries/{entry_id}", response_model=JournalEntry, summary="Save an entry"
)
def save_entry(
    entry_id: UUID,
    payload: JournalEntryWrite,
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """Adds it, or changes the keys that are sent. Sending it twice is harmless.

    It needs a photo, a name or a comment; everything else is optional.
    """
    try:
        return journal_service.save(
            db, owner, str(entry_id), payload.model_dump(exclude_unset=True)
        )
    except _REFUSALS as exc:
        raise _http_error(exc) from None


@router.patch(
    "/journal/entries/{entry_id}", response_model=JournalEntry, summary="Change an entry"
)
def change_entry(
    entry_id: UUID,
    payload: JournalEntryWrite,
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """Like saving it, but a 404 when it is gone: deleted on another device."""
    try:
        return journal_service.save(
            db, owner, str(entry_id), payload.model_dump(exclude_unset=True), create=False
        )
    except _REFUSALS as exc:
        raise _http_error(exc) from None


@router.delete("/journal/entries/{entry_id}", status_code=204, summary="Delete an entry")
def delete_entry(
    entry_id: UUID,
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """With its photos. One that is not there is a 204 too."""
    journal_service.delete(db, owner, str(entry_id))


def _fields(entry: Optional[str]) -> Optional[dict]:
    if entry is None:
        return None
    try:
        return JournalEntryWrite.model_validate_json(entry).model_dump(exclude_unset=True)
    except ValidationError as exc:
        raise RequestValidationError(
            [{**error, "loc": ("body", "entry", *error["loc"])}
             for error in exc.errors(include_url=False, include_context=False)]
        ) from None


@router.put(
    "/journal/entries/{entry_id}/photos/{photo_id}",
    response_model=JournalEntry,
    summary="Add a photo to an entry",
)
def add_photo(
    entry_id: UUID,
    photo_id: UUID,
    file: UploadFile = File(description="JPEG, PNG or WebP, at most 15 MB"),
    kind: PhotoKind = Form("other"),
    entry: Optional[str] = Form(
        None,
        description=(
            "The entry's fields as JSON. With them, the entry is made in the "
            "same step when it is not there yet"
        ),
    ),
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """The photo is turned upright, shrunk and stored without its metadata.

    The answer is the whole entry. A photo that arrived before is not stored
    again.
    """
    fields = _fields(entry)
    data = file.file.read(journal_photos.MAX_PHOTO_BYTES + 1)
    if len(data) > journal_photos.MAX_PHOTO_BYTES:
        raise too_large(journal_photos.MAX_PHOTO_BYTES)
    try:
        return journal_service.add_photo(
            db, owner, str(entry_id), str(photo_id), kind, data, fields
        )
    except _REFUSALS as exc:
        raise _http_error(exc) from None


@router.patch(
    "/journal/photos/{photo_id}", response_model=JournalEntry, summary="Say what a photo shows"
)
def change_photo(
    photo_id: UUID,
    payload: JournalPhotoUpdate,
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    try:
        return journal_service.change_photo(db, owner, str(photo_id), payload.kind)
    except _REFUSALS as exc:
        raise _http_error(exc) from None


@router.delete("/journal/photos/{photo_id}", status_code=204, summary="Delete a photo")
def delete_photo(
    photo_id: UUID,
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """One that is not there is a 204 too. The only photo of an entry without a
    name or a comment is a 422: delete the entry."""
    try:
        journal_service.delete_photo(db, owner, str(photo_id))
    except _REFUSALS as exc:
        raise _http_error(exc) from None


@router.post(
    "/journal/photos/{photo_id}/read",
    response_class=Response,
    summary="Read a photo with the AI",
    responses={
        200: {"content": {"text/event-stream": {}}, "description": (
            "Server-sent events, one JSON object each, with a ``type``: ``start``, then ``done`` "
            "(reading: ``{drinks: [{fields, label_says}], more}``) or ``error`` (code, message)"
        )},
        404: {"description": "Not a photo of the caller, or the AI chat is off"},
        409: {"description": "Another answer is being written for this person"},
        428: {"description": "The caller has not agreed that photos go to this provider"},
        429: {"description": "The daily limit of the AI chat is reached"},
    },
)
def read_photo(
    photo_id: UUID,
    resolved: ai_settings.Resolved = Depends(in_use),
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """What is printed on it, as suggestions for the entry's fields.

    Nothing is saved. A smaller copy of the photo goes to the AI provider of the
    chat (docs/ai-chat.md), after the caller agreed to that with
    ``PUT /ai/photo-consent``, and counts as one question of the day.
    """
    try:
        photo = journal_service.get_photo(db, owner, str(photo_id))
        if not photo_consent.given(db, owner, resolved.connection):
            raise HTTPException(
                status_code=428,
                detail=(
                    "Say first that your photos may go to "
                    f"{ai_settings.recipient(resolved.connection)}."
                ),
            )
        jpeg = journal_photos.for_reading(photo.file)
        if jpeg is None:
            raise journal_service.PhotoNotFound()
    except _REFUSALS as exc:
        raise _http_error(exc) from None
    kind = photo.kind
    try:
        token = turn.running.claim(owner)
    except turn.Busy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    try:
        chats.count_one(db, owner, resolved.daily_limit)
        reading = photo_reading.PhotoReading(
            user_id=owner, token=token, connection=resolved.connection, jpeg=jpeg, kind=kind,
            session=get_session_local(),
        )
    except Exception as exc:
        turn.running.release(owner, token)
        db.rollback()
        if isinstance(exc, chats.DailyLimitReached):
            raise HTTPException(status_code=429, detail=str(exc)) from None
        raise
    # As in the chat: FastAPI would hold the session until the answer is there.
    db.close()
    return turn.AnswerResponse(reading)


@router.get(
    "/journal/photos/{photo_id}/{size}",
    response_class=FileResponse,
    summary="A photo of my journal",
)
@limiter.limit(PHOTO_RATE_LIMIT)
def get_photo(
    request: Request,
    photo_id: UUID,
    size: Literal["picture", "thumb"],
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """A JPEG. The browser may keep it but asks again before it shows it, so
    after signing out, or for somebody else on the same phone, it is gone."""
    try:
        photo = journal_service.get_photo(db, owner, str(photo_id))
    except _REFUSALS as exc:
        raise _http_error(exc) from None
    # The files of a photo never change, so its id says enough.
    headers = {
        "ETag": f'"{photo.client_id}-{size}"',
        "Cache-Control": "private, no-cache",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if headers["ETag"] in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    path = journal_photos.path_of(
        journal_photos.thumb_of(photo.file) if size == "thumb" else photo.file
    )
    if path is None:
        raise HTTPException(status_code=404, detail=journal_service.PhotoNotFound.detail)
    return FileResponse(path, media_type="image/jpeg", headers=headers)


@router.get(
    "/journal/export",
    response_class=StreamingResponse,
    summary="My journal as a zip",
)
def export(
    trip: Optional[str] = Query(None, description="Only this trip"),
    db: Session = Depends(get_db),
    owner: Optional[int] = Depends(_owner),
):
    """``journal.csv`` and ``journal.json`` with the entries, and the photos."""
    collected = journal_service.collect(db, owner, trip)
    name = f"tasting-journal-{utc_now().date().isoformat()}.zip"
    return StreamingResponse(
        journal_service.zip_stream(collected),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "private, no-store",
        },
    )
