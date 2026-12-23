"""The Tasting Journal (``0106``): what somebody tasted elsewhere, and photos.

An entry is a ``tastings`` row without a batch. **It is private.** Every query
here starts from :func:`_own`, which is by user; an admin is in it like
everybody else, with an own journal and no view of another's. With sign-in
switched off there is no user, and the rows without one are the journal; those
are not shown once sign-in is on, because nobody can say whose they are.

The phone writes entries and photos while it has no connection and sends them
later, perhaps twice, perhaps half. So:

* the client makes the ids, and saving the same thing again changes nothing;
* a photo can carry the fields of its entry, and the two are stored together or
  not at all;
* a photo's files are written before its row and deleted after it. What a
  crash leaves is a file nobody points at (``journal_photos.remove_leftovers``),
  never a photo without a file.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

import Database.Models as models
from config import settings
from Database.flavours import STRENGTHS, readable_tasted_flavours
from Database.timestamps import utc_now
from modules import journal_photos, tasting_service

MAX_PHOTOS_PER_ENTRY = 10
MAX_ENTRIES = 10_000

#: What an entry has and a batch's tasting has not.
DRINK_FIELDS = (
    "beverage_type",
    "drink_name",
    "brewery",
    "style",
    "abv",
    "ibu",
    "hops",
    "place",
    "trip",
    "drink_again",
)


class JournalError(Exception):
    """A refusal, with the sentence for the user in ``detail``."""

    detail = ""

    def __init__(self, detail: Optional[str] = None):
        self.detail = detail or self.detail
        super().__init__(self.detail)


class EntryNotFound(JournalError):
    detail = "This entry is not in your journal"


class PhotoNotFound(JournalError):
    detail = "Photo not found"


class EmptyEntry(JournalError):
    detail = "An entry needs a photo, a name or a comment."


class IdTaken(JournalError):
    """Not from an app that makes random ids. It says nothing about whose."""

    detail = "This id is already used. Save it as a new entry."


class JournalFull(JournalError):
    pass


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def _own(db: Session, user_id: Optional[int]):
    """This person's entries, and the only way to any entry."""
    return db.query(models.Tasting).filter(
        models.Tasting.batch_id.is_(None),
        # ``== None`` is IS NULL: the journal of an install without sign-in.
        models.Tasting.user_id == user_id,
        models.Tasting.client_id.isnot(None),
    )


def entries_query(db: Session, user_id: Optional[int], trip: Optional[str] = None):
    """The latest first; one without a date is the oldest."""
    query = _own(db, user_id)
    if trip is not None:
        query = query.filter(models.Tasting.trip == trip)
    return query.options(selectinload(models.Tasting.photos)).order_by(
        models.Tasting.tasted_at.desc().nulls_last(), models.Tasting.id.desc()
    )


#: As the app counts a trip (``lib/journal/entries.ts``): from here a rated
#: drink is liked, and up to here not. What they said about drinking it again
#: goes before the rating.
LIKED_FROM = 70
DISLIKED_TO = 40


def opinion(entry: "models.Tasting") -> Optional[str]:
    """``liked``, ``not_liked`` or None."""
    if entry.drink_again:
        return {"yes": "liked", "no": "not_liked"}.get(entry.drink_again)
    if entry.rating is None:
        return None
    if entry.rating >= LIKED_FROM:
        return "liked"
    return "not_liked" if entry.rating <= DISLIKED_TO else None


def words_of(entry: "models.Tasting") -> str:
    """Everything a search looks in, in lower case."""
    return " ".join(
        str(part)
        for part in (
            entry.drink_name, entry.brewery, entry.style, entry.hops, entry.place, entry.trip,
            entry.beverage_type, entry.notes,
            *(flavour["key"].replace("-", " ") for flavour in readable_tasted_flavours(entry.flavours)),
        )
        if part
    ).casefold()


def _find(db: Session, user_id: Optional[int], entry_id: str, *, lock: bool = False):
    query = _own(db, user_id).filter(models.Tasting.client_id == entry_id)
    if lock:
        query = query.with_for_update()
    return query.first()


def _find_photo(db: Session, user_id: Optional[int], photo_id: str):
    return (
        db.query(models.TastingPhoto)
        .filter(
            models.TastingPhoto.client_id == photo_id,
            models.TastingPhoto.tasting_id.in_(
                _own(db, user_id).with_entities(models.Tasting.id)
            ),
        )
        .first()
    )


def get_photo(db: Session, user_id: Optional[int], photo_id: str) -> "models.TastingPhoto":
    photo = _find_photo(db, user_id, photo_id)
    if photo is None:
        raise PhotoNotFound()
    return photo


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


def _apply(entry: "models.Tasting", sent: Dict[str, Any]) -> None:
    tasting_service.apply_fields(entry, sent)
    for name in DRINK_FIELDS:
        if name in sent:
            setattr(entry, name, sent[name])


def _refuse_empty(entry: "models.Tasting", photos: int) -> None:
    if not photos and not entry.drink_name and not entry.notes:
        raise EmptyEntry()


def _new(db: Session, user_id: Optional[int], entry_id: str) -> "models.Tasting":
    if _own(db, user_id).count() >= MAX_ENTRIES:
        raise JournalFull(f"A journal holds at most {MAX_ENTRIES:,} entries.")
    return models.Tasting(client_id=entry_id, user_id=user_id, tasted_at=utc_now())


def _commit(db: Session, row):
    """Commit; the row as stored. An id that somebody has is :class:`IdTaken`."""
    try:
        db.add(row)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise IdTaken() from exc
    db.refresh(row)
    return row


def save(
    db: Session, user_id: Optional[int], entry_id: str, sent: Dict[str, Any],
    *, create: bool = True,
) -> "models.Tasting":
    """Add the entry, or change the fields that were sent; commit.

    Dated now when a new one comes without a date. Without ``create``, an entry
    that is gone stays gone: it may have been deleted on another device.
    """
    for last in (False, True):
        entry = _find(db, user_id, entry_id, lock=True)
        if entry is None:
            if not create:
                raise EntryNotFound()
            entry = _new(db, user_id, entry_id)
        _apply(entry, sent)
        _refuse_empty(entry, len(entry.photos))
        try:
            return _commit(db, entry)
        except IdTaken:
            # The same upload twice at the same moment: this one came second
            # and now finds the entry. Otherwise the id is somebody else's.
            if last:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def delete(db: Session, user_id: Optional[int], entry_id: str) -> None:
    """Delete it and its photos; nothing happens when it is gone already."""
    entry = _find(db, user_id, entry_id, lock=True)
    if entry is None:
        return
    files = [photo.file for photo in entry.photos]
    db.delete(entry)
    db.commit()
    journal_photos.remove(files)


def used_bytes(db: Session, user_id: Optional[int]) -> int:
    return int(
        db.query(func.coalesce(func.sum(models.TastingPhoto.size_bytes), 0))
        .filter(
            models.TastingPhoto.tasting_id.in_(
                _own(db, user_id).with_entities(models.Tasting.id)
            )
        )
        .scalar()
    )


def _refuse_full(db: Session, user_id: Optional[int]) -> None:
    limit = settings.MAX_JOURNAL_STORAGE_PER_USER
    if used_bytes(db, user_id) >= limit:
        raise JournalFull(
            f"Your journal's photos take up all of the {limit / 1024 ** 3:.3g} GB "
            "they may. Delete some, or ask whoever runs this HoppyBrew for more."
        )


def add_photo(
    db: Session,
    user_id: Optional[int],
    entry_id: str,
    photo_id: str,
    kind: str,
    data: bytes,
    fields: Optional[Dict[str, Any]] = None,
) -> "models.Tasting":
    """Store a photo with its entry; commit.

    ``fields`` are the entry's: with them the entry is made if it is not there.
    A photo that is there already is not stored again.
    """
    if _find_photo(db, user_id, photo_id) is not None:
        return save(db, user_id, entry_id, fields or {}, create=False)
    if fields is None and _find(db, user_id, entry_id) is None:
        raise EntryNotFound()
    _refuse_full(db, user_id)
    # Before the lock below: decoding a photo can take a second.
    stored = journal_photos.store(data, user_id)
    try:
        entry = _find(db, user_id, entry_id, lock=True)
        if entry is None:
            if fields is None:
                raise EntryNotFound()
            entry = _new(db, user_id, entry_id)
        if len(entry.photos) >= MAX_PHOTOS_PER_ENTRY:
            raise JournalFull(f"An entry holds at most {MAX_PHOTOS_PER_ENTRY} photos.")
        _apply(entry, fields or {})
        entry.photos.append(
            models.TastingPhoto(
                client_id=photo_id,
                kind=kind,
                file=stored.file,
                width=stored.width,
                height=stored.height,
                size_bytes=stored.size_bytes,
            )
        )
        entry = _commit(db, entry)
    except IdTaken:
        journal_photos.remove([stored.file])
        # The same photo twice at the same moment, as in ``save``.
        if _find_photo(db, user_id, photo_id) is None:
            raise
        return save(db, user_id, entry_id, fields or {}, create=False)
    except BaseException:
        db.rollback()
        journal_photos.remove([stored.file])
        raise
    journal_photos.sweep_now_and_then(db)
    return entry


def change_photo(
    db: Session, user_id: Optional[int], photo_id: str, kind: str
) -> "models.Tasting":
    photo = get_photo(db, user_id, photo_id)
    photo.kind = kind
    db.commit()
    return photo.tasting


def delete_photo(db: Session, user_id: Optional[int], photo_id: str) -> None:
    """Nothing happens when it is gone already."""
    photo = _find_photo(db, user_id, photo_id)
    if photo is None:
        return
    entry, file = photo.tasting, photo.file
    _refuse_empty(entry, len(entry.photos) - 1)
    entry.photos.remove(photo)
    db.commit()
    journal_photos.remove([file])


def forget_user(db: Session, user_id: int) -> List[str]:
    """Delete everything in an account's journal, for deleting the account.

    No commit. Give what it returns to ``journal_photos.remove`` afterwards.
    Without this the entries would stay with nobody to see or delete them.
    """
    entries = _own(db, user_id).options(selectinload(models.Tasting.photos)).all()
    files = [photo.file for entry in entries for photo in entry.photos]
    for entry in entries:
        db.delete(entry)
    db.flush()
    return files


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

_CSV_COLUMNS = (
    "tasted_at",
    *DRINK_FIELDS,
    "rating",
    "notes",
    "flavours",
    "photos",
)


@dataclass(frozen=True)
class Export:
    #: As in ``journal.json``; ``photos`` has the names inside the zip.
    entries: List[Dict[str, Any]]
    #: (name inside the zip, stored file)
    photos: List[Tuple[str, str]]


def _slug(text: Optional[str]) -> str:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60].strip("-") or "drink"


def collect(db: Session, user_id: Optional[int], trip: Optional[str] = None) -> Export:
    """In the order it was drunk, as somebody would read a diary."""
    entries, photos = [], []
    for number, row in enumerate(reversed(entries_query(db, user_id, trip).all()), 1):
        day = row.tasted_at.date().isoformat() if row.tasted_at else "no-date"
        names = []
        for nth, photo in enumerate(row.photos, 1):
            name = f"photos/{day}-{number:04d}-{_slug(row.drink_name)}-{nth}-{photo.kind}.jpg"
            names.append(name)
            photos.append((name, photo.file))
        entries.append(
            {
                "tasted_at": row.tasted_at.isoformat() if row.tasted_at else None,
                **{field: getattr(row, field) for field in DRINK_FIELDS},
                "rating": row.rating,
                "notes": row.notes,
                "flavours": [
                    {**flavour, "strength": STRENGTHS.get(flavour["strength"])}
                    for flavour in readable_tasted_flavours(row.flavours)
                ],
                "photos": names,
            }
        )
    return Export(entries, photos)


def _cell(value: Any) -> Any:
    """A spreadsheet runs a cell that starts with ``=`` or its like as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def as_csv(entries: List[Dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(_CSV_COLUMNS)
    for entry in entries:
        entry = {
            **entry,
            "flavours": "; ".join(
                f"{flavour['key']} ({flavour['strength']})" if flavour["strength"] else flavour["key"]
                for flavour in entry["flavours"]
            ),
            "photos": "; ".join(entry["photos"]),
        }
        writer.writerow([_cell(entry[column]) for column in _CSV_COLUMNS])
    # With a byte order mark, or Excel reads "Köln" as "KÃ¶ln".
    return "\ufeff" + out.getvalue()


class _Pipe(io.RawIOBase):
    """Where the zip is written to, emptied after every file."""

    def __init__(self):
        self._chunks: List[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:
        self._chunks.append(bytes(data))
        return len(data)

    def take(self) -> bytes:
        taken = b"".join(self._chunks)
        self._chunks.clear()
        return taken


def zip_stream(export: Export) -> Iterator[bytes]:
    """The zip, a file at a time: a journal's photos can be a gigabyte."""
    pipe = _Pipe()
    with zipfile.ZipFile(pipe, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("journal.csv", as_csv(export.entries), zipfile.ZIP_DEFLATED)
        archive.writestr(
            "journal.json",
            json.dumps(export.entries, ensure_ascii=False, indent=2),
            zipfile.ZIP_DEFLATED,
        )
        for name, file in export.photos:
            path = journal_photos.path_of(file)
            # Deleted since the list was made, or lost from the volume.
            if path is not None:
                archive.write(path, name)
            yield pipe.take()
    yield pipe.take()
