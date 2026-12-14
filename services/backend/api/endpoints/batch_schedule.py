"""API endpoints for per-batch step scheduling."""

from typing import List, Optional
from datetime import date
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from database import get_db
from Database.Models.batch_schedule import BatchSchedule
from Database.Models.batches import Batches
from Database.Schemas.strict_input import WriteModel

router = APIRouter()


# ── Pydantic schemas (kept local — simple enough) ─────────────────────────────

class ScheduleItemIn(WriteModel):
    step: str
    scheduled_date: Optional[date] = None
    completed_date: Optional[date] = None
    notes: Optional[str] = None


class ScheduleItemOut(BaseModel):
    id: int
    step: str
    scheduled_date: Optional[date]
    completed_date: Optional[date]
    notes: Optional[str]

    model_config = ConfigDict(from_attributes=True)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/batches/{batch_id}/schedule", response_model=List[ScheduleItemOut])
def get_schedule(batch_id: int, db: Session = Depends(get_db)):
    batch = db.query(Batches).filter(Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return db.query(BatchSchedule).filter(BatchSchedule.batch_id == batch_id).all()


@router.put("/batches/{batch_id}/schedule", response_model=List[ScheduleItemOut])
def save_schedule(batch_id: int, items: List[ScheduleItemIn], db: Session = Depends(get_db)):
    batch = db.query(Batches).filter(Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    # Upsert each item by (batch_id, step)
    for item in items:
        existing = (
            db.query(BatchSchedule)
            .filter(BatchSchedule.batch_id == batch_id, BatchSchedule.step == item.step)
            .first()
        )
        if existing:
            existing.scheduled_date = item.scheduled_date
            existing.completed_date = item.completed_date
            existing.notes = item.notes
        else:
            db.add(BatchSchedule(
                batch_id=batch_id,
                step=item.step,
                scheduled_date=item.scheduled_date,
                completed_date=item.completed_date,
                notes=item.notes,
            ))

    # Remove steps that are no longer in the payload
    incoming_steps = {i.step for i in items}
    db.query(BatchSchedule).filter(
        BatchSchedule.batch_id == batch_id,
        BatchSchedule.step.notin_(incoming_steps),
    ).delete(synchronize_session=False)

    db.commit()
    return db.query(BatchSchedule).filter(BatchSchedule.batch_id == batch_id).all()
