"""The dated tastings of a batch, and the batch's own copy of the latest.

``batches.taste_notes``, ``taste_rating`` and ``taste_flavours`` held the one
tasting a batch could have before ``0105``. Older clients, the exports and the
batch list still read them, so they stay and always say what the **latest**
tasting says. Every write goes through here, and every write ends in
:func:`_copy_latest`; nothing else sets those three columns.

Latest is by ``tasted_at``, a tasting without a date being the oldest, and
then by the order they were added.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from Database.flavours import (
    readable_flavours,
    readable_tasted_flavours,
    unknown_flavours,
)
from Database.timestamps import as_utc, utc_now

#: The batch's columns that hold its latest tasting, and the tasting's own name.
BATCH_COLUMNS = {
    "taste_notes": "notes",
    "taste_rating": "rating",
    "taste_flavours": "flavours",
}

# A phone's clock may be a little ahead; a tasting next week is a typing error
# that would stay "the latest" until then.
_CLOCK_SLACK = timedelta(days=1)


class TastingError(Exception):
    """A refusal, with the sentence for the user in ``detail``."""

    detail = ""

    def __init__(self, detail: Optional[str] = None):
        self.detail = detail or self.detail
        super().__init__(self.detail)


class TastingNotFound(TastingError):
    detail = "Tasting not found"


class EmptyTasting(TastingError):
    detail = "Pick a flavour, write a note or give a rating first."


class TastedInTheFuture(TastingError):
    detail = "The date of the tasting is in the future."


class UnknownFlavour(TastingError):
    def __init__(self, keys: List[str]):
        super().__init__("Unknown flavour: " + ", ".join(keys))


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def _of_batch(db: Session, batch_id: int):
    return (
        db.query(models.Tasting)
        .filter(models.Tasting.batch_id == batch_id)
        .order_by(models.Tasting.tasted_at.desc().nulls_last(), models.Tasting.id.desc())
    )


def list_for_batch(
    db: Session, batch_id: int, limit: Optional[int] = None
) -> List["models.Tasting"]:
    """The batch's tastings, the latest first."""
    return _of_batch(db, batch_id).limit(limit).all()


def _get(db: Session, batch_id: int, tasting_id: int) -> "models.Tasting":
    # By both ids: a tasting of another batch, or of no batch, is not found.
    row = _of_batch(db, batch_id).filter(models.Tasting.id == tasting_id).first()
    if row is None:
        raise TastingNotFound()
    return row


# --------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------


def _says_nothing(row: "models.Tasting") -> bool:
    return (
        row.rating is None
        and not (row.notes or "").strip()
        and not readable_tasted_flavours(row.flavours)
    )


def _set_flavours(row: "models.Tasting", sent: Optional[List[Dict[str, Any]]]) -> None:
    wanted = readable_tasted_flavours(sent)
    stored = [flavour["key"] for flavour in readable_tasted_flavours(row.flavours)]
    unknown = unknown_flavours([flavour["key"] for flavour in wanted], stored)
    if unknown:
        raise UnknownFlavour(unknown)
    row.flavours = wanted or None


def apply_fields(row: "models.Tasting", sent: Dict[str, Any]) -> None:
    """Put the sent fields that every tasting has on ``row``, or refuse them.

    Also for a journal entry (``modules/journal_service.py``), which has its
    own rule for what an empty one is.
    """
    if "tasted_at" in sent:
        when = as_utc(sent["tasted_at"])
        if when is not None and when > utc_now() + _CLOCK_SLACK:
            raise TastedInTheFuture()
        row.tasted_at = when
    if "rating" in sent:
        row.rating = sent["rating"]
    if "notes" in sent:
        row.notes = (sent["notes"] or "").strip() or None
    if "flavours" in sent:
        _set_flavours(row, sent["flavours"])


def _apply(row: "models.Tasting", sent: Dict[str, Any]) -> None:
    apply_fields(row, sent)
    if _says_nothing(row):
        raise EmptyTasting()


def _lock(db: Session, batch: "models.Batches") -> None:
    """One writer at a time, so the copy cannot be of an older latest."""
    db.query(models.Batches.id).filter(
        models.Batches.id == batch.id
    ).with_for_update().one()


def _copy_latest(db: Session, batch: "models.Batches") -> None:
    db.flush()
    latest = _of_batch(db, batch.id).first()
    batch.taste_notes = latest.notes if latest else None
    batch.taste_rating = latest.rating if latest else None
    batch.taste_flavours = (
        [flavour["key"] for flavour in readable_tasted_flavours(latest.flavours)]
        if latest else None
    ) or None


def adopt_columns(db: Session, batch: "models.Batches") -> None:
    """Make a tasting of what only the batch's own columns say. No commit.

    For an import, whose file has a tasting without a date, and for a row that
    was written in SQL. Nothing happens to a batch that has a tasting.
    """
    if _of_batch(db, batch.id).first() is not None:
        return
    row = models.Tasting(
        batch_id=batch.id,
        tasted_at=None,
        rating=batch.taste_rating,
        notes=batch.taste_notes,
        flavours=readable_tasted_flavours(batch.taste_flavours) or None,
    )
    if not _says_nothing(row):
        db.add(row)
        db.flush()


def add(
    db: Session, batch: "models.Batches", sent: Dict[str, Any], user_id: Optional[int]
) -> "models.Tasting":
    """Add a tasting by ``user_id``; commit."""
    row = models.Tasting(batch_id=batch.id, user_id=user_id)
    _apply(row, {"tasted_at": utc_now(), **sent})
    _lock(db, batch)
    adopt_columns(db, batch)
    db.add(row)
    _copy_latest(db, batch)
    db.commit()
    db.refresh(row)
    return row


def change(
    db: Session, batch: "models.Batches", tasting_id: int, sent: Dict[str, Any]
) -> "models.Tasting":
    """Change the fields that were sent; commit."""
    _lock(db, batch)
    row = _get(db, batch.id, tasting_id)
    _apply(row, sent)
    _copy_latest(db, batch)
    db.commit()
    db.refresh(row)
    return row


def delete(db: Session, batch: "models.Batches", tasting_id: int) -> None:
    """Delete it; the one before it becomes the latest. Commits."""
    _lock(db, batch)
    db.delete(_get(db, batch.id, tasting_id))
    _copy_latest(db, batch)
    db.commit()


def save_latest(
    db: Session, batch: "models.Batches", sent: Dict[str, Any], user_id: Optional[int]
) -> None:
    """What a ``PUT /batches/{id}`` with ``taste_*`` means. No commit.

    That request comes from a client that knows one tasting, the latest: it
    changes that one, or adds the first, dated now. The answer must be what
    was sent, so clearing everything removes the tasting only when it is the
    batch's only one; otherwise it stays, with its date and nothing in it.

    ``sent`` has names from :data:`BATCH_COLUMNS`, with ``taste_flavours``
    checked already. Its flavours have no strength: one that was in the
    tasting keeps the strength it had.
    """
    _lock(db, batch)
    adopt_columns(db, batch)
    rows = list_for_batch(db, batch.id, limit=2)
    row = rows[0] if rows else models.Tasting(
        batch_id=batch.id, user_id=user_id, tasted_at=utc_now()
    )
    for column, value in sent.items():
        if column == "taste_flavours":
            strengths = {
                flavour["key"]: flavour["strength"]
                for flavour in readable_tasted_flavours(row.flavours)
            }
            value = [
                {"key": key, "strength": strengths.get(key)}
                for key in readable_flavours(value)
            ] or None
        setattr(row, BATCH_COLUMNS[column], value)
    if not _says_nothing(row):
        db.add(row)
    elif len(rows) == 1:
        db.delete(row)
    _copy_latest(db, batch)
