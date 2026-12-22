"""Response models for ``GET /batches/{id}/conditioning/carbonation`` (see
``modules/carbonation_estimate``). Read-only: the estimate is computed on
every request, never stored. Every volume in it is an estimate."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class CarbonationTarget(BaseModel):
    volumes: float = Field(..., description="Volumes of CO2 aimed for")
    source: Literal["batch", "request", "default"] = Field(
        ...,
        description=(
            "batch: the batch's target_co2_volumes; request: the "
            "target_co2_volumes query parameter; default: 2.4"
        ),
    )
    temperature_c: Optional[float] = Field(
        None, description="Kegs: the temperature the kegs are held at"
    )
    temperature_range_c: Optional[List[float]] = Field(
        None, description="Bottles: the range to keep them in, lowest and highest"
    )
    pressure_psi: Optional[float] = Field(
        None,
        description="Kegs: the regulator pressure that holds the target, psi gauge",
    )
    pressure_bar: Optional[float] = None


class CarbonationStart(BaseModel):
    volumes: float = Field(..., description="CO2 in the beer at packaging, as used")
    source: Literal["override", "estimate"] = Field(
        ..., description="override: the batch's packaged_co2_volumes"
    )
    estimated_volumes: float = Field(
        ..., description="What the estimate is, whether or not it is overridden"
    )
    temperature_c: float = Field(
        ..., description="The beer temperature the estimate rests on"
    )
    pressure_psi: float = Field(
        ..., description="The fermenter pressure the estimate rests on, psi gauge"
    )
    pressure_bar: float
    temperature_source: Literal["readings", "plan", "bottling", "default"]
    pressure_source: Literal["reading", "plan", "none"]


class CarbonationConditions(BaseModel):
    temperature_c: float
    pressure_psi: Optional[float] = Field(None, description="Null for bottles")
    pressure_bar: Optional[float] = None
    source: Literal["reading", "record", "target", "default"] = Field(
        ...,
        description=(
            "Where the conditions in force come from: the latest reading, the "
            "batch's record, the target pressure, or the defaults"
        ),
    )


class CarbonationPoint(BaseModel):
    time: datetime
    volumes: float


_OUTCOME = Literal["carbonating", "ready", "short", "over", "too_cold"]


class CarbonationCurve(BaseModel):
    """One estimated curve: kegs equally full share it."""

    time_constant_days: float
    kegs: List[int] = Field(
        default_factory=list, description="The positions of the kegs on this curve"
    )
    points: List[CarbonationPoint] = Field(default_factory=list)


class CarbonationKeg(BaseModel):
    """One keg of the packaging record, and where its beer is by now."""

    position: int
    label: Optional[str] = None
    size_l: float
    volume_l: float
    time_constant_days: float = Field(
        ..., description="Shorter for a keg with less in it"
    )
    current_volumes: float
    percent: Optional[float] = None
    outcome: _OUTCOME
    ready_at: Optional[datetime] = None
    curve: int = Field(..., description="Index into curves")


class CarbonationEstimate(BaseModel):
    batch_id: int
    available: bool = Field(
        ..., description="False when there is nothing to estimate from; see reason"
    )
    reason: Optional[Literal["no_packaging_record", "not_carbonated"]] = None
    method: Optional[Literal["keg", "bottles"]] = None
    target: Optional[CarbonationTarget] = None
    started_at: Optional[datetime] = Field(
        None, description="When the beer was kegged or bottled"
    )
    as_of: Optional[datetime] = Field(
        None,
        description="Now, or when the batch left conditioning; current_volumes is for this moment",
    )
    start: Optional[CarbonationStart] = None
    current_volumes: Optional[float] = None
    percent: Optional[float] = Field(
        None, description="current_volumes as a percentage of the target"
    )
    settles_at_volumes: Optional[float] = Field(
        None, description="Where the conditions in force take the beer"
    )
    conditions: Optional[CarbonationConditions] = None
    outcome: Optional[_OUTCOME] = None
    ready_at: Optional[datetime] = Field(
        None, description="When it comes within 0.1 volumes of the target"
    )
    time_constant_days: Optional[float] = None
    curve: List[CarbonationPoint] = Field(default_factory=list)
    # When the packaging record lists its kegs (``0101``). The fields above
    # are then the slowest keg's, so "ready" means every keg is; each keg has
    # its own figures here and points at its curve. Both empty otherwise.
    kegs: List[CarbonationKeg] = Field(default_factory=list)
    curves: List[CarbonationCurve] = Field(default_factory=list)
