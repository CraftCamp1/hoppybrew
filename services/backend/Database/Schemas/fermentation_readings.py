# services/backend/Database/Schemas/fermentation_readings.py

from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Annotated, ClassVar, FrozenSet, Literal, Optional
from Database.Schemas.strict_input import (
    ABSOLUTE_ZERO_C,
    GRAVITY_MAX,
    GRAVITY_MIN,
    Gravity,
    InputBound,
    Ph,
    TemperatureC,
    WriteModel,
)


# Upper bound for a hand-typed fermenter pressure in bar. A FermZilla is rated
# to 2.4 bar and a stainless unitank to about 3, so anything past 6 is a psi
# value typed into the bar box, and a 422 says so rather than storing it.
PRESSURE_BAR_MAX = 6.0

FERMENTATION_READING_BASE_EXAMPLE = {
    "timestamp": "2024-03-21T14:30:00Z",
    "gravity": 1.048,
    "temperature": 18.5,
    "ph": 5.4,
    "notes": "Active fermentation observed, krausen forming nicely",
}

FERMENTATION_READING_FULL_EXAMPLE = {
    **FERMENTATION_READING_BASE_EXAMPLE,
    "id": 1,
    "batch_id": 11,
    "device_id": None,
    "source": "manual",
    "raw": None,
    "created_at": "2024-03-21T14:30:00Z",
}

CHART_DATA_EXAMPLE = {
    "timestamps": [
        "2024-03-21T14:30:00Z",
        "2024-03-22T14:30:00Z",
        "2024-03-23T14:30:00Z",
    ],
    "gravity": [1.048, 1.032, 1.020],
    "temperature": [18.5, 19.0, 18.8],
    "ph": [5.4, 5.2, 5.1],
    "abv": [0.0, 2.1, 3.7],
    "attenuation": [0.0, 33.3, 58.3],
    "device_id": [None, 1, 1],
    "reading_id": [11, 12, 13],
    "devices": {"1": "iSpindel 1"},
}


class FermentationReadingBase(WriteModel):
    timestamp: datetime = Field(..., description="Time when the reading was taken")
    gravity: Annotated[Optional[float], InputBound(ge=GRAVITY_MIN, le=GRAVITY_MAX)] = Field(
        None,
        description="Specific gravity reading (e.g., 1.048)",
    )
    temperature: Annotated[Optional[float], InputBound(ge=ABSOLUTE_ZERO_C)] = Field(
        None, description="Temperature in degrees Celsius"
    )
    ph: Annotated[Optional[float], InputBound(ge=0, le=14)] = Field(
        None, description="pH level of the fermenting beer"
    )
    # Read off a spunding valve's gauge (0074); no device reports it.
    pressure_bar: Annotated[
        Optional[float], InputBound(ge=0, le=PRESSURE_BAR_MAX)
    ] = Field(None, description="Fermenter pressure in bar (gauge), read by hand")
    notes: Optional[str] = Field(None, description="Additional notes about the reading")

    model_config = ConfigDict(
        json_schema_extra={"example": FERMENTATION_READING_BASE_EXAMPLE}
    )


class FermentationReadingCreate(FermentationReadingBase):
    # Which fermenter a hand-taken reading (pH, hydrometer) belongs to, when a
    # batch is split across vessels with one sensor each. Until there is a real
    # fermenter/vessel model, the sensor assigned to a vessel stands in for it:
    # the reading joins that sensor's series and is still ``source='manual'``.
    device_id: Optional[int] = Field(
        None,
        description=(
            "Fermenter this manual reading belongs to, identified by the device "
            "assigned to the batch in that vessel; null for a batch-wide reading"
        ),
    )


class FermentationReadingUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"timestamp", "excluded"})

    timestamp: Optional[datetime] = None
    gravity: Gravity = None
    temperature: TemperatureC = None
    ph: Ph = None
    pressure_bar: Annotated[
        Optional[float], InputBound(ge=0, le=PRESSURE_BAR_MAX)
    ] = None
    notes: Optional[str] = None
    # Hide from (or put back on) the chart without deleting (0075).
    excluded: Optional[bool] = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "gravity": 1.020,
                "temperature": 19.0,
                "notes": "Updated gravity reading after 3 days",
            }
        }
    )


class FermentationReading(FermentationReadingBase):
    id: int
    batch_id: int
    device_id: Optional[int] = Field(
        None, description="Device that reported this reading, or null if a person did"
    )
    source: str = Field(
        "manual", description="What wrote this reading: manual, device or import"
    )
    excluded: bool = Field(
        False,
        description=(
            "Hidden from the chart, stat cards and calibration but kept, e.g. a "
            "reading taken while the iSpindel was being handled"
        ),
    )
    raw: Optional[dict] = Field(
        None,
        description=(
            "Everything the device sent beyond the charted columns (angle, "
            "battery, RSSI, interval, and the values as received with their "
            "units). Never contains the device's token."
        ),
    )
    created_at: datetime

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": FERMENTATION_READING_FULL_EXAMPLE},
    )


class FermentationChartData(BaseModel):
    timestamps: list[str] = Field(
        ..., description="List of reading timestamps in ISO format"
    )
    gravity: list[Optional[float]] = Field(..., description="List of gravity readings")
    temperature: list[Optional[float]] = Field(
        ..., description="List of temperature readings"
    )
    ph: list[Optional[float]] = Field(..., description="List of pH readings")
    abv: list[Optional[float]] = Field(
        ..., description="Calculated ABV at each reading (null when gravity is)"
    )
    attenuation: list[Optional[float]] = Field(
        ..., description="Calculated attenuation percentage at each reading (null when gravity is)"
    )
    # Defaults keep the schema backward compatible for any caller that builds
    # this model without them.
    device_id: list[Optional[int]] = Field(
        default_factory=list,
        description="Device that reported each reading; null for a manual reading",
    )
    reading_id: list[int] = Field(
        default_factory=list,
        description="Id of the reading behind each point",
    )
    flat_reading_id: list[int] = Field(
        default_factory=list,
        description=(
            "Device readings sent lying flat (tilt above 80 degrees): charted "
            "with their temperature, gravity left out"
        ),
    )
    pressure_bar: list[Optional[float]] = Field(
        default_factory=list,
        description="Fermenter pressure in bar at each reading (typed in by hand; null when not read)",
    )
    devices: dict[str, str] = Field(
        default_factory=dict,
        description="Name of every device that appears in device_id, keyed by id",
    )
    excluded_reading_id: list[int] = Field(
        default_factory=list,
        description=(
            "Readings hidden by the brewer (fermentation_readings.excluded). They "
            "are not in the arrays above; listed so the page can say how many"
        ),
    )

    model_config = ConfigDict(json_schema_extra={"example": CHART_DATA_EXAMPLE})


class ReadingSelection(WriteModel):
    """Which readings of a batch a bulk action applies to.

    Either explicit ``reading_ids``, or a time window ``start``..``end``
    (inclusive), optionally narrowed to one fermenter by ``device_id`` -- "the
    iSpindel in FermZilla A was being handled between 10:05 and 10:40".
    ``manual_only`` with a window selects readings filed without a fermenter.
    """

    reading_ids: Optional[list[int]] = Field(
        None, description="Readings to act on; must belong to this batch"
    )
    start: Optional[datetime] = Field(None, description="Window start (inclusive)")
    end: Optional[datetime] = Field(None, description="Window end (inclusive)")
    device_id: Optional[int] = Field(
        None, description="Only readings of this fermenter's device (window only)"
    )
    manual_only: bool = Field(
        False, description="Only readings filed without a fermenter (window only)"
    )


class ReadingExcludeRequest(ReadingSelection):
    excluded: bool = Field(
        True, description="true hides the readings from the chart, false puts them back"
    )
    # "Hide these and add a note" in one request (0076). Without a title the
    # timeline still gets HoppyBrew's own "Readings hidden" window note.
    note_title: Optional[str] = Field(
        None, max_length=120, description="Title of the note to leave on the timeline"
    )
    note_body: Optional[str] = Field(None, description="The note's longer text")
    note_kind: Optional[Literal["setup", "action", "observation", "problem"]] = Field(
        None, description="The note's kind; 'action' when a title is given without one"
    )


class ReadingBulkResult(BaseModel):
    count: int = Field(..., description="How many readings were changed or deleted")
    reading_ids: list[int] = Field(
        default_factory=list, description="The readings affected"
    )
    annotation_ids: list[int] = Field(
        default_factory=list, description="Timeline notes written by this request"
    )
