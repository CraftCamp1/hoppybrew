"""The request and response bodies of the device ingest endpoint."""

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field
from Database.Schemas.strict_input import (
    TemperatureC,
    WriteModel,
)

# Exactly what the stock iSpindel firmware posts in HTTP ("generic") mode.
ISPINDEL_EXAMPLE = {
    "name": "iSpindel000",
    "ID": 3735928559,
    "token": "REPLACE-WITH-YOUR-DEVICE-TOKEN",
    "angle": 55.14,
    "temperature": 21.1,
    "temp_units": "C",
    "battery": 4.05,
    "gravity": 1.0121,
    "interval": 900,
    "RSSI": -47,
}


class ISpindelReading(WriteModel):
    """One iSpindel report, named exactly as the firmware names its fields.

    The field names are the firmware's, capitals included (``ID``, ``RSSI``),
    because this schema's job is to accept what the device actually sends
    without asking anyone to reconfigure or reflash it. Everything is optional
    except nothing: even ``gravity`` may be absent, and an absent value is
    stored as absent, never as 0.

    There is **no timestamp field**: the firmware does not send one, so the
    server stamps the reading on arrival.
    """

    name: Optional[str] = Field(None, description="Device name, as set on the device")
    ID: Optional[int] = Field(None, description="Chip id reported by the device")
    token: Optional[str] = Field(
        None, description="The device's ingest token (may also be sent as Bearer)"
    )
    angle: Optional[float] = Field(None, description="Tilt angle in degrees")
    temperature: TemperatureC = None
    temp_units: Optional[str] = Field(None, description="C, F or K")
    battery: Optional[float] = Field(None, description="Battery voltage")
    gravity: Optional[float] = Field(
        None, description="Gravity in the unit configured for this device in HoppyBrew"
    )
    interval: Optional[int] = Field(None, description="Reporting interval in seconds")
    RSSI: Optional[int] = Field(None, description="WiFi signal strength")

    # Firmware builds and forks send extra keys; accept and store them rather
    # than rejecting a reading over a field we have not seen before.
    model_config = ConfigDict(
        extra="allow", json_schema_extra={"example": ISPINDEL_EXAMPLE}
    )


class IngestResult(BaseModel):
    """What the ingest endpoint answers.

    The device is fire-and-forget and ignores this, but a brewer with ``curl``
    and the preview is the one who sets the thing up, so it says what happened
    in plain English.
    """

    status: str = Field(..., description="stored or ignored")
    reason: Optional[str] = Field(
        None, description="Why it was ignored, when it was"
    )
    reading_id: Optional[int] = None
    batch_id: Optional[int] = None
    gravity: Optional[float] = Field(None, description="Stored specific gravity")
    temperature: Optional[float] = Field(None, description="Stored degrees Celsius")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "stored",
                "reason": None,
                "reading_id": 412,
                "batch_id": 34,
                "gravity": 1.0121,
                "temperature": 21.1,
            }
        }
    )


def extra_fields(reading: ISpindelReading) -> dict[str, Any]:
    """Unknown keys the firmware sent, for the stored ``raw`` blob."""
    return dict(reading.__pydantic_extra__ or {})
