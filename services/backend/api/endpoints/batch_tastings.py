"""The dated tastings of a batch (``0105``): ``/batches/{batch_id}/tastings``.

A thin router over ``modules/tasting_service.py``. They are shared like the
batch itself: whoever may read the batch reads them, a writer changes them.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from auth import owner_id_of, require_writer
from database import get_db
from modules import batch_service, tasting_service

router = APIRouter()

_HTTP_STATUS = {
    tasting_service.TastingNotFound: 404,
    tasting_service.EmptyTasting: 422,
    tasting_service.TastedInTheFuture: 422,
    tasting_service.UnknownFlavour: 422,
}


def _http_error(exc: tasting_service.TastingError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


def _batch(batch_id: int, db: Session = Depends(get_db)) -> models.Batches:
    try:
        return batch_service.get_batch(db, batch_id)
    except batch_service.BatchNotFound as exc:
        raise HTTPException(status_code=404, detail=exc.detail) from None


@router.get(
    "/batches/{batch_id}/tastings",
    response_model=List[schemas.Tasting],
    summary="The batch's tastings, the latest first",
)
def list_tastings(batch: models.Batches = Depends(_batch), db: Session = Depends(get_db)):
    """A tasting without a date comes last."""
    return tasting_service.list_for_batch(db, batch.id)


@router.post(
    "/batches/{batch_id}/tastings",
    response_model=schemas.Tasting,
    status_code=201,
    summary="Add a tasting",
)
def add_tasting(
    payload: schemas.TastingWrite,
    batch: models.Batches = Depends(_batch),
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """Dated now when ``tasted_at`` is left out. One that says nothing is a 422."""
    try:
        return tasting_service.add(
            db, batch, payload.model_dump(exclude_unset=True), owner_id_of(current_user)
        )
    except tasting_service.TastingError as exc:
        raise _http_error(exc) from None


@router.put(
    "/batches/{batch_id}/tastings/{tasting_id}",
    response_model=schemas.Tasting,
    summary="Change a tasting",
)
def change_tasting(
    tasting_id: int,
    payload: schemas.TastingWrite,
    batch: models.Batches = Depends(_batch),
    db: Session = Depends(get_db),
):
    """The keys that are sent replace what is stored; the others keep it."""
    try:
        return tasting_service.change(
            db, batch, tasting_id, payload.model_dump(exclude_unset=True)
        )
    except tasting_service.TastingError as exc:
        raise _http_error(exc) from None


@router.delete(
    "/batches/{batch_id}/tastings/{tasting_id}",
    status_code=204,
    summary="Delete a tasting",
)
def delete_tasting(
    tasting_id: int, batch: models.Batches = Depends(_batch), db: Session = Depends(get_db)
):
    try:
        tasting_service.delete(db, batch, tasting_id)
    except tasting_service.TastingError as exc:
        raise _http_error(exc) from None
