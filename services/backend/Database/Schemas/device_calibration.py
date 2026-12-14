"""Request and response shapes for per-device iSpindel calibration.

The fitting rules and the stored format are in ``modules/ispindel_calibration``;
this is only what crosses the API.
"""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from Database.Schemas.strict_input import WriteModel


class CalibrationPointIn(WriteModel):
    """One known gravity at one tilt.

    Either ``angle`` is given, or ``from_latest_reading`` is true and the angle
    is taken from the device's newest reading -- the brewer's usual case: the
    sensor is floating in wort whose gravity a hydrometer has just read
    (batch 34, 7 Dec 2026: "it reads 19.3 Plato, the wort is 1.060").
    """

    angle: Optional[float] = Field(None, ge=0, le=90, description="Tilt in degrees")
    gravity_sg: float = Field(
        ..., ge=0.990, le=1.200, description="The gravity at that tilt, as specific gravity"
    )
    from_latest_reading: bool = Field(
        False, description="Take the angle from the device's newest reading"
    )
    note: Optional[str] = Field(None, max_length=200)
    taken_at: Optional[datetime] = None
    # Carried through when a saved point is sent back with a new one, so adding
    # a second point does not forget that the first came from a reading.
    source: Optional[Literal["manual", "latest_reading"]] = None
    reading_id: Optional[int] = None

    @model_validator(mode="after")
    def _angle_or_latest(self):
        if self.angle is None and not self.from_latest_reading:
            raise ValueError("give a tilt angle, or set from_latest_reading")
        return self


class CalibrationIn(WriteModel):
    """The full set of points. Replaces whatever points were saved before."""

    points: List[CalibrationPointIn] = Field(..., min_length=1, max_length=20)


class CalibrationApplyIn(WriteModel):
    batch_id: Optional[int] = Field(
        None, description="Only this batch's readings; all of the device's if omitted"
    )


class CalibrationPointOut(BaseModel):
    angle: float
    gravity_sg: float
    source: Optional[str] = None
    note: Optional[str] = None
    taken_at: Optional[str] = None
    reading_id: Optional[int] = None
    predicted_sg: Optional[float] = Field(None, description="What the fit gives at this tilt")
    residual_sg: Optional[float] = Field(None, description="predicted_sg - gravity_sg")


class CalibrationFitOut(BaseModel):
    method: str = Field(..., description="offset (1 point), linear (2) or quadratic (3+)")
    unit: str = Field(..., description="What the coefficients produce: sg or plato")
    coefficients: List[float] = Field(
        ..., description="c0 + c1*tilt + c2*tilt^2 + c3*tilt^3"
    )
    formula: str
    base_polynomial: Optional[str] = Field(
        None, description="For an offset fit, the device polynomial it shifts"
    )
    fitted_at: Optional[str] = None
    points: List[CalibrationPointOut]


class CalibrationOut(BaseModel):
    device_id: int
    device_polynomial: str = Field(
        ..., description="What the device itself computes (or the firmware default)"
    )
    device_polynomial_unit: str
    fit: Optional[CalibrationFitOut] = Field(
        None, description="HoppyBrew's own calibration; null means readings are stored as sent"
    )


class CalibrationApplyOut(BaseModel):
    updated: int = Field(..., description="Readings whose gravity was recomputed")
    skipped: int = Field(..., description="Readings left alone (no tilt or nothing to go back to)")
    calibrated: bool = Field(..., description="Whether a fit was applied, or readings were restored as sent")
