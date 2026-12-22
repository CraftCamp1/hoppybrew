"""Request and response models for ``/batches/{id}/steps`` (``0100``).

A step record says a process step of the batch was done: which one
(``step_key``, one of the batch's type's -- ``modules/beverage_types.py``),
when, how long to wait before going on, and what was measured around it.
"""

from datetime import date, datetime
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field

from Database.Schemas.strict_input import Gravity, InputBound, NonNegative, WriteModel

STEP_KEY_MAX = 32
NOTES_MAX = 2000
#: Thirty days. A wait is the day after Campden or a stabiliser, not a schedule.
WAIT_HOURS_MAX = 720

WaitHours = Annotated[Optional[float], InputBound(ge=0, le=WAIT_HOURS_MAX)]

BATCH_STEP_EXAMPLE = {
    "step_key": "treat_must",
    "done_at": "2026-12-21T18:30:00+01:00",
    "wait_hours": 24,
    "volume_before_l": 20.0,
    "gravity_before": 1.05,
    "gravity_after": None,
    "notes": "1 Campden tablet per 4.5 L",
    "wait_ends_on": "2026-12-22",
}


class BatchStepRecord(WriteModel):
    """Record a step as done, or change the record it already has.

    A key left out is not the same as one sent as null: on a step recorded
    before, a key left out keeps what is stored. ``wait_hours`` left out of a
    first record means the step's own wait (24 h after treating the must); 0
    or null means no wait.
    """

    step_key: str = Field(
        ...,
        min_length=1,
        max_length=STEP_KEY_MAX,
        description="One of the batch's type's process steps",
    )
    done_at: Optional[datetime] = Field(
        None, description="When the step was done; now when left out"
    )
    wait_hours: WaitHours = Field(
        None,
        description=(
            "How long to wait before going on. Left out: the step's own wait. "
            "0 or null: none"
        ),
    )
    volume_before_l: NonNegative = Field(
        None, description="The volume the step started from, in litres"
    )
    gravity_before: Gravity = None
    gravity_after: Gravity = None
    notes: Optional[str] = Field(None, max_length=NOTES_MAX)
    wait_ends_on: Optional[date] = Field(
        None,
        description=(
            "The brewer's own calendar day the wait ends on, for the task's "
            "date. Used when it is within a day of the server's; not stored"
        ),
    )

    model_config = ConfigDict(json_schema_extra={"example": BATCH_STEP_EXAMPLE})


class BatchStep(BaseModel):
    id: int
    batch_id: int
    step_key: str
    done_at: datetime
    wait_hours: Optional[float] = None
    wait_until: Optional[datetime] = Field(
        None, description="done_at + wait_hours; null without a wait"
    )
    volume_before_l: Optional[float] = None
    gravity_before: Optional[float] = None
    gravity_after: Optional[float] = None
    notes: Optional[str] = None
    task_id: Optional[int] = Field(
        None, description="The Brew Schedule task that says the wait is over"
    )
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
