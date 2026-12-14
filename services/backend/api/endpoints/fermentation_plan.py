"""The batch's fermentation profile laid out from its pitch time.

``GET /batches/{batch_id}/fermentation/plan`` answers "what should the beer be
doing now, and next": the profile's steps with dates, the current step, and a
target temperature/pressure series for the fermentation chart to draw behind
the readings. Batch 34 (7 Dec 2026) is why it exists -- see
``modules/fermentation_plan`` for the rules (ramp then hold, stepped pressure).

Read-only and computed on every request: a profile edited, or a pitch time
corrected, shows on the next load with nothing to keep in sync.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import utcnow
from Database.Schemas.fermentation_plan import FermentationPlan
from database import get_db
from modules import fermentation_plan

router = APIRouter()


@router.get(
    "/batches/{batch_id}/fermentation/plan",
    response_model=FermentationPlan,
    tags=["fermentation"],
    summary="The batch's fermentation profile laid out in time",
)
def get_fermentation_plan(batch_id: int, db: Session = Depends(get_db)):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    profile = batch.fermentation_profile
    steps = list(profile.steps) if profile is not None else []
    plan = fermentation_plan.build_plan(
        steps,
        batch.fermentation_started_at,
        utcnow(),
        profile=(
            {
                "id": profile.id,
                "name": profile.name,
                "is_pressurized": profile.is_pressurized,
            }
            if profile is not None
            else None
        ),
    )
    return FermentationPlan(batch_id=batch.id, **plan)
