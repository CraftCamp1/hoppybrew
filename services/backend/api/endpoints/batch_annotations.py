"""Notes on a batch's fermentation timeline (``0076``).

``/batches/{batch_id}/annotations``: the brewer's notes ("heat belt on A",
"dry hop in", "A jumped here, iSpindel was lifted out") and the ones HoppyBrew
writes itself -- see ``modules/batch_annotations`` for which, and when. Batch
34 (7 Dec 2026) is why: the chart showed the curves and nothing that explained
them.

A note's fermenter is named by the device in it, as for a hand-typed reading;
it must be one this batch has used (assigned now or before, or has readings
here), so a note cannot be filed under another batch's sensor.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.batch_annotations import SOURCE_SYSTEM, SOURCE_USER
from Database.Models.fermentation_readings import utcnow
from database import get_db
from modules import batch_annotations as annotations

router = APIRouter()


def _batch(db: Session, batch_id: int):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


def _note(db: Session, batch_id: int, annotation_id: int):
    note = (
        db.query(models.BatchAnnotation)
        .filter(
            models.BatchAnnotation.id == annotation_id,
            models.BatchAnnotation.batch_id == batch_id,
            models.BatchAnnotation.dismissed.is_(False),
            annotations.visible(utcnow()),
        )
        .first()
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


def _check_device(db: Session, batch_id: int, device_id: Optional[int]) -> None:
    """422 unless ``device_id`` is a fermenter this batch has used."""
    if device_id is None:
        return
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if device is not None and device.batch_id == batch_id:
        return
    if device is not None:
        # Moved on to another batch since: still this batch's fermenter for
        # the time it was here.
        assigned = (
            db.query(models.DeviceAssignment.id)
            .filter(
                models.DeviceAssignment.device_id == device_id,
                models.DeviceAssignment.batch_id == batch_id,
            )
            .first()
        )
        reported = (
            db.query(models.FermentationReadings.id)
            .filter(
                models.FermentationReadings.device_id == device_id,
                models.FermentationReadings.batch_id == batch_id,
            )
            .first()
        )
        if assigned or reported:
            return
    raise HTTPException(
        status_code=422, detail="That fermenter's device is not one this batch has used"
    )


def _check_window(starts_at, ends_at) -> None:
    # Aware on both sides: SQLite (the tests) hands back naive datetimes, and a
    # client may send one of each.
    if ends_at is not None and annotations.aware(ends_at) < annotations.aware(starts_at):
        raise HTTPException(status_code=422, detail="The note ends before it starts")


def _out(note) -> schemas.BatchAnnotation:
    out = schemas.BatchAnnotation.model_validate(note)
    out.device_name = note.device.name if note.device is not None else None
    return out


@router.get(
    "/batches/{batch_id}/annotations",
    response_model=List[schemas.BatchAnnotation],
    tags=["fermentation"],
    summary="Notes on the batch's fermentation timeline",
)
def list_batch_annotations(batch_id: int, db: Session = Depends(get_db)):
    """Every note, oldest first, HoppyBrew's own included.

    Read-only, for everyone (#672). HoppyBrew's pitch and plan-step notes are
    written by the writes that change them (see ``modules/batch_annotations``);
    a plan step's note is stored before its step starts and listed from the
    moment it has.
    """
    _batch(db, batch_id)
    notes = (
        db.query(models.BatchAnnotation)
        .filter(
            models.BatchAnnotation.batch_id == batch_id,
            models.BatchAnnotation.dismissed.is_(False),
            annotations.visible(utcnow()),
        )
        .order_by(models.BatchAnnotation.starts_at, models.BatchAnnotation.id)
        .all()
    )
    return [_out(note) for note in notes]


@router.post(
    "/batches/{batch_id}/annotations",
    response_model=schemas.BatchAnnotation,
    status_code=201,
    tags=["fermentation"],
    summary="Add a note to the fermentation timeline",
)
def create_batch_annotation(
    batch_id: int,
    payload: schemas.BatchAnnotationCreate,
    db: Session = Depends(get_db),
):
    _batch(db, batch_id)
    _check_window(payload.starts_at, payload.ends_at)
    _check_device(db, batch_id, payload.device_id)
    note = models.BatchAnnotation(
        batch_id=batch_id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        device_id=payload.device_id,
        kind=payload.kind,
        title=payload.title.strip(),
        body=payload.body,
        source=SOURCE_USER,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _out(note)


@router.put(
    "/batches/{batch_id}/annotations/{annotation_id}",
    response_model=schemas.BatchAnnotation,
    tags=["fermentation"],
    summary="Change a note",
)
def update_batch_annotation(
    batch_id: int,
    annotation_id: int,
    payload: schemas.BatchAnnotationUpdate,
    db: Session = Depends(get_db),
):
    """Partial update. On one of HoppyBrew's own notes only ``body`` may change:
    its time and title belong to the fact it records (the pitch time, the plan)
    and would be put back by the next change to the plan anyway."""
    note = _note(db, batch_id, annotation_id)
    changes = payload.model_dump(exclude_unset=True)
    if note.source == SOURCE_SYSTEM and set(changes) - {"body"}:
        raise HTTPException(
            status_code=422,
            detail="HoppyBrew keeps this note's time, fermenter and title in step "
            "with the batch; only its text can be changed",
        )
    if "title" in changes:
        changes["title"] = changes["title"].strip()
    _check_window(changes.get("starts_at", note.starts_at), changes.get("ends_at", note.ends_at))
    if "device_id" in changes:
        _check_device(db, batch_id, changes["device_id"])
    for field, value in changes.items():
        setattr(note, field, value)
    db.commit()
    db.refresh(note)
    return _out(note)


@router.delete(
    "/batches/{batch_id}/annotations/{annotation_id}",
    status_code=204,
    tags=["fermentation"],
    summary="Delete a note",
)
def delete_batch_annotation(
    batch_id: int, annotation_id: int, db: Session = Depends(get_db)
):
    """A brewer's note is deleted. One of HoppyBrew's is dismissed instead --
    kept, hidden, so the next change to the plan does not write it back."""
    note = _note(db, batch_id, annotation_id)
    if note.source == SOURCE_SYSTEM:
        note.dismissed = True
    else:
        db.delete(note)
    db.commit()
    return Response(status_code=204)
