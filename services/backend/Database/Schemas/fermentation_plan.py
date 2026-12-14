"""Response models for ``GET /batches/{id}/fermentation/plan`` (see
``modules/fermentation_plan``). Read-only: the plan is computed, never stored."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class PlanProfile(BaseModel):
    id: int
    name: str
    is_pressurized: Optional[bool] = None


class PlanStep(BaseModel):
    index: int = Field(..., description="Position in the plan, from 0")
    step_order: int
    name: str
    step_type: Optional[str] = None
    temperature_c: Optional[float] = None
    pressure_psi: Optional[float] = None
    pressure_bar: Optional[float] = None
    ramp_days: float = Field(..., description="Ramp from the previous step's temperature; 0 for the first step")
    hold_days: float
    total_days: float = Field(..., description="ramp_days + hold_days")
    notes: Optional[str] = Field(None, description="What this step does, in the brewer's words")
    start: Optional[datetime] = Field(None, description="Ramp start; null until the batch has a pitch time")
    hold_start: Optional[datetime] = None
    end: Optional[datetime] = None


class PlanTargetPoint(BaseModel):
    time: datetime
    temperature_c: Optional[float] = None
    pressure_psi: Optional[float] = None
    pressure_bar: Optional[float] = None
    step_index: int


class FermentationPlan(BaseModel):
    batch_id: int
    profile: Optional[PlanProfile] = None
    started_at: Optional[datetime] = Field(
        None, description="When the yeast was pitched (batches.fermentation_started_at)"
    )
    now: datetime
    status: Literal["no_profile", "not_started", "in_progress", "complete"]
    ends_at: Optional[datetime] = None
    steps: List[PlanStep] = Field(default_factory=list)
    current_index: Optional[int] = None
    current_phase: Optional[Literal["ramp", "hold"]] = None
    day_of_step: Optional[int] = Field(None, description="1 on the step's first day")
    next_index: Optional[int] = None
    next_starts_at: Optional[datetime] = None
    target: List[PlanTargetPoint] = Field(default_factory=list)
