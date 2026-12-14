from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError
from typing import Any, Optional, List
from Database.Schemas.strict_input import (
    NonNegative,
    NonNegativeInt,
    Ph,
    TemperatureC,
    WriteModel,
)
from Database.Schemas.auth import OwnerRef

MASH_PROFILE_EXAMPLE = {
    "name": "Single Infusion, Medium Body",
    "version": 1,
    "grain_temp": 22,
    "tun_temp": 21,
    "sparge_temp": 76,
    "ph": 5,
    "tun_weight": 15,
    "tun_specific_heat": 3,
    "notes": "Standard single infusion mash aimed at medium body ales.",
    "display_grain_temp": "22 °C",
    "display_tun_temp": "21 °C",
    "display_sparge_temp": "76 °C",
    "display_tun_weight": "15 lb",
}

MASH_STEP_EXAMPLE = {
    "name": "Single Infusion",
    "type": "Infusion",
    "step_temp": 66,
    "step_time": 60,
    "ramp_time": 2,
    "description": "Main conversion step",
    "display_step_temp": "66 °C",
}


class MashStepBase(WriteModel):
    """
    Schema for mash step data.
    """

    name: Optional[str] = None
    version: Optional[int] = None
    type: Optional[str] = None
    # Volumes and temperatures are float, matching the widened columns (#220):
    # a 66.5 C step is the whole point. Times stay int minutes.
    infuse_amount: NonNegative = None
    step_time: NonNegativeInt = None
    step_temp: TemperatureC = None
    ramp_time: NonNegativeInt = None
    end_temp: TemperatureC = None
    description: Optional[str] = None
    water_grain_ratio: Optional[str] = None
    decoction_amt: Optional[str] = None
    infuse_temp: TemperatureC = None
    display_step_temp: Optional[str] = None
    display_infuse_amt: Optional[str] = None
    mash_id: Optional[int] = None

    model_config = ConfigDict(json_schema_extra={"example": MASH_STEP_EXAMPLE})


class MashProfileBase(WriteModel):
    """
    Description:

    This class represents the MashProfile table in the database.

    Use cases:

    - Validate the data of a new MashProfile object

    - Validate the data of a MashProfile object to be updated

    Notes:

    - The id field is not included in the base model because it is generated
    by the database

    """

    name: Optional[str] = None
    version: Optional[int] = None
    grain_temp: TemperatureC = None
    tun_temp: TemperatureC = None
    sparge_temp: TemperatureC = None
    # pH is a chemical measurement — real mash targets are 5.2–5.6.
    # Using int here previously caused 422 errors on decimal inputs (issue #44).
    ph: Ph = None
    tun_weight: NonNegative = None
    tun_specific_heat: NonNegative = None
    # equip_adjust: bool

    notes: Optional[str] = None
    display_grain_temp: Optional[str] = None
    display_tun_temp: Optional[str] = None
    display_sparge_temp: Optional[str] = None
    display_tun_weight: Optional[str] = None

    model_config = ConfigDict(json_schema_extra={"example": MASH_PROFILE_EXAMPLE})


#: What a mash profile write without a usable name is refused with (#611).
MASH_PROFILE_NAME_REQUIRED = "A mash profile needs a name."

#: ``mash.name`` is ``String(255)``.
MASH_PROFILE_NAME_MAX = 255


def _usable_mash_name(value: Optional[str]) -> str:
    """The name trimmed, or a ``name_required`` error if nothing is left."""
    name = value.strip() if isinstance(value, str) else ""
    if not name:
        raise PydanticCustomError("name_required", MASH_PROFILE_NAME_REQUIRED)
    return name


class MashProfileCreate(MashProfileBase):
    """``POST /mash``: as the base, but the name is required (#611).

    Leading and trailing spaces are trimmed; nothing left is a 422. Before
    #611 a profile could be created without a name, and a second one was then
    refused as "Mash profile with name 'None' already exists".
    """

    name: str = Field(max_length=MASH_PROFILE_NAME_MAX)

    @model_validator(mode="before")
    @classmethod
    def _missing_name_is_no_name(cls, data: Any) -> Any:
        # A body without the key gets the same sentence as an empty name, not
        # pydantic's bare "Field required".
        if isinstance(data, dict) and "name" not in data:
            return {**data, "name": None}
        return data

    @field_validator("name", mode="before")
    @classmethod
    def _name_is_required(cls, value: Any) -> Any:
        if value is None or isinstance(value, str):
            return _usable_mash_name(value)
        return value


class MashProfileUpdate(MashProfileBase):
    """``PUT /mash/{id}``: a partial update; the name may be left out (#611).

    Sent, it must be a usable name: ``null`` or blank is a 422 instead of
    blanking the stored one. A profile stored without a name before #611 can
    still be edited without sending one.
    """

    name: Optional[str] = Field(default=None, max_length=MASH_PROFILE_NAME_MAX)

    @field_validator("name", mode="before")
    @classmethod
    def _name_is_not_cleared(cls, value: Any) -> Any:
        if value is None or isinstance(value, str):
            return _usable_mash_name(value)
        return value


class MashStep(MashStepBase):
    """Response schema for a persisted mash step (adds the DB-generated id).

    Mirrors the water-profile pattern: the response model inherits every input
    field and adds ``id`` with ``from_attributes`` so endpoints can return the
    ORM object directly instead of hand-building a dict.
    """

    id: int

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class MashProfile(MashProfileBase):
    """Response schema for a persisted mash profile (adds the DB-generated id)."""

    id: int

    # Who set this profile up (#447). Response-only and server-set; see the
    # note on ``EquipmentProfile.owner``. Changed only through
    # ``PATCH /mash/{id}/owner``, admin only.
    owner_id: Optional[int] = None
    owner: Optional[OwnerRef] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class MashProfileMessage(BaseModel):
    """Acknowledgement returned by create-from-template and delete operations."""

    id: str
    name: Optional[str] = None
    message: str


class MashStepMessage(BaseModel):
    """Acknowledgement returned by mash-step delete operations."""

    id: int
    name: Optional[str] = None
    message: str


class MashTemplateStep(BaseModel):
    """A single step within a built-in (static) mash template."""

    name: Optional[str] = None
    type: Optional[str] = None
    step_temp: TemperatureC = None
    step_time: NonNegativeInt = None
    ramp_time: NonNegativeInt = None
    decoction_amt: Optional[str] = None
    description: Optional[str] = None


class MashTemplate(BaseModel):
    """A built-in mash profile template (static catalog, not persisted)."""

    id: str
    name: Optional[str] = None
    description: Optional[str] = None
    grain_temp: TemperatureC = None
    tun_temp: TemperatureC = None
    sparge_temp: TemperatureC = None
    ph: Ph = None
    notes: Optional[str] = None
    steps: List[MashTemplateStep] = Field(default_factory=list)
