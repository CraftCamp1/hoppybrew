"""Response model for ``GET /dashboard/summary`` (see ``modules/dashboard_summary``).

Read-only and computed per request. The model lists every field on purpose: a
later public "Brewery" page will reuse parts of this shape, and an explicit
model is what keeps a private field from leaking into it by accident.
"""

from datetime import date as Date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class AttentionItem(BaseModel):
    kind: Literal[
        "temperature_off_plan",
        "device_quiet",
        "battery_low",
        "suspicious_reading",
        "task_overdue",
        "task_today",
        "stale_batch",
        "stock_expiring",
    ]
    severity: Literal["critical", "warning", "info"]
    title: str
    detail: str
    link: str = Field(..., description="Where the brewer fixes it")
    batch_id: Optional[int] = None
    device_id: Optional[int] = None
    task_id: Optional[int] = None
    date: Optional[Date] = None
    since: Optional[datetime] = None


class VesselStep(BaseModel):
    index: int
    count: int
    name: Optional[str] = None
    phase: Optional[str] = Field(None, description="ramp | hold")
    day: Optional[int] = None
    days: Optional[int] = None
    target_temperature_c: Optional[float] = None
    target_pressure_bar: Optional[float] = None
    ends_at: Optional[datetime] = None


class VesselNextStep(BaseModel):
    name: Optional[str] = None
    starts_at: Optional[datetime] = None
    target_temperature_c: Optional[float] = None


class VesselPoint(BaseModel):
    time: datetime
    gravity: Optional[float] = Field(None, description="Null for a flat (lying) reading")
    temperature: Optional[float] = None
    target_temperature_c: Optional[float] = None


class Vessel(BaseModel):
    device_id: int
    device_name: str
    device_type: str
    batch_id: int
    batch_name: str
    batch_status: str
    plan_status: str = Field(..., description="no_profile | not_started | in_progress | complete")
    step: Optional[VesselStep] = None
    next_step: Optional[VesselNextStep] = None
    gravity: Optional[float] = None
    gravity_at: Optional[datetime] = None
    temperature_c: Optional[float] = None
    temperature_at: Optional[datetime] = None
    pressure_bar: Optional[float] = None
    target_temperature_c: Optional[float] = Field(None, description="Plan target now")
    temperature_delta_c: Optional[float] = Field(
        None, description="Latest temperature minus the target at that reading's time"
    )
    og: Optional[float] = None
    og_source: Optional[Literal["measured", "recipe"]] = None
    attenuation_pct: Optional[float] = None
    abv_pct: Optional[float] = None
    back_sweetened_at: Optional[datetime] = Field(
        None,
        description=(
            "When the batch's back-sweetening was recorded (a cider). A reading "
            "taken after it counts the alcohol made before it, not OG minus the "
            "reading, and the gravity rise it made is no suspicious reading"
        ),
    )
    battery_v: Optional[float] = None
    battery_low: bool = False
    last_seen_at: Optional[datetime] = None
    interval_s: Optional[int] = None
    quiet: bool = False
    series: List[VesselPoint] = Field(default_factory=list, description="Last 48 h")


class UpcomingItem(BaseModel):
    task_id: int
    batch_id: int
    batch_name: str
    title: str
    date: Date
    days_until: int
    is_milestone: bool = False
    milestone_type: Optional[str] = None


class PipelineBatch(BaseModel):
    id: int
    name: str
    batch_number: Optional[int] = None
    litres: Optional[float] = None
    brew_date: Optional[Date] = None
    beverage_type: str = "beer"
    est_color: Optional[float] = Field(None, description="The recipe's colour in SRM")


class PipelineLane(BaseModel):
    status: str
    label: str
    litres: float
    batches: List[PipelineBatch]


class NextReady(BaseModel):
    batch_id: int
    batch_name: str
    beverage_type: str = "beer"
    date: Date
    days_until: int


class Comparison(BaseModel):
    sample_size: int
    mean_delta: Optional[float] = Field(None, description="Mean of actual minus planned")
    last_planned: Optional[float] = None
    last_actual: Optional[float] = None


class Average(BaseModel):
    sample_size: int
    mean_pct: Optional[float] = None


class MeasuredEfficiency(Average):
    """Brewhouse efficiency as the brews measured it (``brew_losses``, #457)."""

    source: Literal["measured", "none"] = Field(
        "none",
        description=(
            "measured: mean_pct is the mean over the newest sample_size brews that "
            "measured it; none: no brew has, and there is no figure"
        ),
    )


class StockFigures(BaseModel):
    total_items: Optional[int] = None
    total_value: Optional[float] = None
    low_stock_count: Optional[int] = None
    expiring_soon_count: Optional[int] = None
    shopping_count: Optional[int] = None
    shopping_estimated_cost: Optional[float] = None


class TypeFigures(BaseModel):
    """The figures of one drink: the totals' shapes, over its batches alone."""

    beverage_type: str
    label: str
    litres_ytd: float
    batches_ytd: int
    og: Comparison
    fg: Comparison
    volume: Comparison
    attenuation: Average


class Figures(BaseModel):
    year: int
    litres_ytd: float
    batches_ytd: int
    litres_by_month: List[float] = Field(..., description="January to the current month")
    next_ready: Optional[NextReady] = None
    og: Comparison
    fg: Comparison
    volume: Comparison
    attenuation: Average
    efficiency: MeasuredEfficiency
    by_type: List[TypeFigures] = Field(
        default_factory=list,
        description=(
            "Per drink, in the order of the types; empty unless batches of more "
            "than one drink have been brewed"
        ),
    )
    stock: StockFigures


class NtfyStatus(BaseModel):
    configured: bool
    enabled: bool
    last_status: Optional[str] = None
    last_sent_at: Optional[datetime] = None


class SystemHealth(BaseModel):
    devices_assigned: int
    devices_reporting: int
    ntfy: NtfyStatus
    app_version: str


class Counts(BaseModel):
    recipes: int
    batches: int


class DashboardSummary(BaseModel):
    generated_at: datetime
    today: Date
    attention: List[AttentionItem]
    vessels: List[Vessel]
    upcoming: List[UpcomingItem]
    pipeline: List[PipelineLane]
    figures: Figures
    system: SystemHealth
    counts: Counts
