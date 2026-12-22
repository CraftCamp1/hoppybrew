"""The process steps a batch records as done (``0100``).

``/batches/{batch_id}/steps``: a cider's must prepared, treated with Campden
and pitched; a beer's mash and boil. Which steps a batch has comes from its
beverage type (``modules/beverage_types.py``), and what recording one writes
besides the record -- the task for its wait, the note on the timeline -- is
in ``modules/batch_steps``.
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from database import get_db
from modules import batch_steps

router = APIRouter()

_HTTP_STATUS = {
    batch_steps.UnknownStep: 422,
    batch_steps.StepNotFound: 404,
}


def _http_error(exc: batch_steps.StepError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


def _batch(db: Session, batch_id: int):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


def _out(step) -> schemas.BatchStep:
    out = schemas.BatchStep.model_validate(step)
    out.wait_until = batch_steps.wait_until(step)
    return out


@router.get(
    "/batches/{batch_id}/steps",
    response_model=List[schemas.BatchStep],
    summary="The process steps the batch has recorded as done",
)
def list_batch_steps(batch_id: int, db: Session = Depends(get_db)):
    """Every step record of the batch, oldest first. Read-only."""
    _batch(db, batch_id)
    return [_out(step) for step in batch_steps.list_steps(db, batch_id)]


@router.post(
    "/batches/{batch_id}/steps",
    response_model=schemas.BatchStep,
    status_code=201,
    responses={200: {"model": schemas.BatchStep, "description": "The step's record was changed"}},
    summary="Record a process step as done",
)
def record_batch_step(
    batch_id: int,
    payload: schemas.BatchStepRecord,
    response: Response,
    db: Session = Depends(get_db),
):
    """Record a step, or change the record it has.

    ``step_key`` must be one of the batch's type's steps (422 names them). A
    step is recorded once per batch: the first request answers 201, and a
    later one for the same step changes that record and answers 200 -- the
    keys it sends replace what is stored, the keys it leaves out keep it.

    A step with a wait gets a Brew Schedule task on the day the wait ends and
    a window on its timeline note; see ``modules/batch_steps``.
    """
    batch = _batch(db, batch_id)
    sent = payload.model_dump(exclude_unset=True)
    try:
        step, created = batch_steps.record_step(
            db,
            batch,
            payload.step_key,
            sent,
            wait_ends_on=payload.wait_ends_on,
        )
    except batch_steps.StepError as exc:
        raise _http_error(exc)
    if not created:
        response.status_code = 200
    return _out(step)


@router.delete(
    "/batches/{batch_id}/steps/{step_id}",
    status_code=204,
    summary="Undo a recorded step",
)
def delete_batch_step(batch_id: int, step_id: int, db: Session = Depends(get_db)):
    """The record goes, with its timeline note and the task for its wait. A
    task already ticked off, and a note the brewer deleted, stay as they are."""
    _batch(db, batch_id)
    try:
        batch_steps.delete_step(db, batch_id, step_id)
    except batch_steps.StepError as exc:
        raise _http_error(exc)
    return Response(status_code=204)
