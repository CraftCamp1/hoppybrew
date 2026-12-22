"""Request and response schemas for ``POST /batches/{id}/package`` (#399).

Design note section 4.3. One endpoint rather than a form save plus a separate
status call, because a half-applied packaging -- a date with no status, or a
status with no date -- is the failure that has to be impossible. The schema's
job is the other half of that: every unit is bounded here, so the carbonation
functions downstream never see a value they would have to refuse.

Validation is deliberately **soft except for the two hard fields**. The brewer
is standing next to a fermenter with wet hands; a blocked
transition because a number is missing is worse than a record with a gap. The
two hard requirements exist because a packaging status with no packaging date
is a record that cannot be read back.
"""

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from Database.enums import MAX_TEMP_C, MIN_TEMP_C

from .batches import Batch
from Database.Schemas.strict_input import WriteModel

# The window ``modules.brewing_calculations._coerce_temperature_c`` enforces,
# so the refusal is a 422 naming the field rather than a ValueError from inside
# a calculator. It was a local copy here until the conditioning phase needed
# the same bounds on ``BatchUpdate.conditioning_temp_c``; two copies of a bound
# that is meant to be the same is how they drift, so it moved to
# ``Database.enums``.
_MIN_TEMP_C = MIN_TEMP_C
_MAX_TEMP_C = MAX_TEMP_C

PACKAGE_REQUEST_EXAMPLE = {
    "packaging_date": "2026-10-21",
    "package_type": "keg",
    "packaged_volume_l": 19.0,
    "measured_og": 1.054,
    "measured_fg": 1.012,
    "carbonation_method": "forced",
    "target_co2_volumes": 2.4,
    "carb_pressure_psi": 10.8,
    "carb_temp_c": 4.0,
    "ready_to_drink_date": "2026-10-28",
    "notes": "Kegged and set to 10.8 psi at cellar temperature.",
}


# More kegs than any homebrew batch fills; a bound so a list cannot be endless.
MAX_KEGS = 24


class BatchKegInput(WriteModel):
    """One keg of the packaging record: what it holds and what went in."""

    label: Optional[str] = Field(
        None, max_length=64, description="What the brewer calls the keg, if anything"
    )
    size_l: float = Field(
        ..., gt=0, le=2000, description="What the keg holds, in litres"
    )
    volume_l: float = Field(
        ..., gt=0, le=2000, description="What went into it, in litres"
    )

    @model_validator(mode="after")
    def _fits(self):
        if self.volume_l > self.size_l + 1e-9:
            raise ValueError(
                "volume_l ({volume:g} L) is more than the keg holds "
                "(size_l, {size:g} L)".format(volume=self.volume_l, size=self.size_l)
            )
        return self


class BatchPackageRequest(WriteModel):
    """What the brewer did, at packaging.

    ``packaging_date`` and ``package_type`` are required; everything else is
    optional, because most of it is genuinely unknown on most batches (live has
    FG on 4 of 33 packaged rows and a packaged volume on 5).
    """

    packaging_date: date = Field(
        ..., description="The day the beer was packaged"
    )
    package_type: Literal["keg", "bottles", "both"] = Field(
        ...,
        description=(
            "Keg, bottles, or both. 'both' is one packaging event split across "
            "the two, with one carbonation setting."
        ),
    )

    # Volume: the priming calculation needs the volume that was *packaged*, not
    # the volume that went into the fermenter. The upper bound is a sanity
    # ceiling on a homebrew vessel, not a product limit.
    packaged_volume_l: Optional[float] = Field(
        None, gt=0, le=2000, description="Volume actually packaged, in litres"
    )

    # The kegs, one by one (``0101``). Left out, the rows the batch has are
    # left alone; an empty list removes them. How the list and the total
    # above must agree is ``batch_service.resolve_kegs``'s to say, because it
    # depends on the rows the batch already has.
    kegs: Optional[List[BatchKegInput]] = Field(
        None,
        max_length=MAX_KEGS,
        description=(
            "The kegs filled, each with its size and what went in. Omit to "
            "leave the batch's kegs as they are; send [] to remove them. For "
            "package_type 'keg' the packaged volume is their sum."
        ),
    )

    # Gravities. The bounds cover everything from a session beer's FG to an
    # imperial stout's OG; a Plato value (a bare 12.5) or a points value (54)
    # lands outside and is refused rather than stored as a gravity.
    measured_og: Optional[float] = Field(
        None, ge=0.98, le=1.25, description="Measured original gravity, e.g. 1.054"
    )
    measured_fg: Optional[float] = Field(
        None, ge=0.98, le=1.25, description="Measured final gravity, e.g. 1.012"
    )
    measured_abv: Optional[float] = Field(
        None,
        ge=0,
        le=30,
        description=(
            "Final ABV percentage. Computed from OG and FG when both are given "
            "and this is omitted; send it to override (a refractometer or lab "
            "figure legitimately differs)."
        ),
    )

    carbonation_method: Optional[Literal["priming", "forced", "none"]] = Field(
        None,
        description=(
            "How it was carbonated. 'none' is a real answer: a still beer, or "
            "one packaged flat to carbonate later."
        ),
    )
    target_co2_volumes: Optional[float] = Field(
        None,
        gt=0,
        le=6,
        description="Volumes of CO2 aimed for (typically 2.0-2.8)",
    )

    # Priming branch.
    priming_sugar_type: Optional[Literal["table", "corn", "dme", "honey"]] = Field(
        None, description="Priming sugar used: table, corn, dme or honey"
    )
    priming_sugar_g: Optional[float] = Field(
        None, ge=0, le=5000, description="Priming sugar added, in grams"
    )
    priming_temp_c: Optional[float] = Field(
        None,
        ge=_MIN_TEMP_C,
        le=_MAX_TEMP_C,
        description=(
            "Beer temperature in Celsius when it was primed. Without it the "
            "residual-CO2 term is lost and the achieved carbonation can never "
            "be recomputed from this record."
        ),
    )

    # Forced branch. 60 psi is well above any serving or force-carbonation
    # pressure and below where the pressure fit stops having a real root, so a
    # bar value typed into a psi field (0.8) stays valid while a nonsense one
    # does not.
    carb_pressure_psi: Optional[float] = Field(
        None, ge=0, le=60, description="Gauge pressure held on the keg, in psi"
    )
    carb_temp_c: Optional[float] = Field(
        None,
        ge=_MIN_TEMP_C,
        le=_MAX_TEMP_C,
        description="Keg temperature in Celsius the pressure was held at",
    )

    ready_to_drink_date: Optional[date] = Field(
        None,
        description=(
            "When it will be ready. The server never fills this in on its own; "
            "GET /batches/package-defaults gives the day offsets a client "
            "should suggest, and the response echoes the one implied by what "
            "was saved."
        ),
    )

    notes: Optional[str] = Field(
        None, description="Note recorded against the status change"
    )

    model_config = ConfigDict(
        json_schema_extra={"example": PACKAGE_REQUEST_EXAMPLE}
    )


class BatchPackageResponse(BaseModel):
    """The saved batch, plus what the server noticed while saving it."""

    batch: Batch
    warnings: List[str] = Field(
        default_factory=list,
        description=(
            "Things worth telling the brewer that are not reasons to refuse "
            "the save: a missing FG, a packaging date before the brew date, a "
            "priming record with no sugar amount."
        ),
    )
    unassigned_devices: List[str] = Field(
        default_factory=list,
        description=(
            "Names of the devices (hydrometers such as an iSpindel) that were "
            "still assigned to the batch and that packaging unassigned, so "
            "they stop adding readings to it."
        ),
    )
    co2_volumes: Optional[float] = Field(
        None,
        description=(
            "Volumes of CO2 the record implies, derived from the stored inputs "
            "and never stored itself. Null -- never 0 -- when the inputs cannot "
            "support an answer."
        ),
    )
    suggested_ready_to_drink_date: Optional[date] = Field(
        None,
        description=(
            "What the day offsets imply for the saved packaging date and "
            "method. A confirmation, not the source: the stored value is "
            "whatever the client sent, or null."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "batch": {"id": 11, "status": "conditioning"},
                "warnings": ["No measured FG, so the final ABV cannot be computed."],
                "co2_volumes": 2.4,
                "suggested_ready_to_drink_date": "2026-10-28",
            }
        }
    )


class PackageDefaultsResponse(BaseModel):
    """The day offsets a client should use to pre-fill ``ready_to_drink_date``.

    Exposed as a read rather than applied as a default, per design note 4.2:
    the suggestion belongs in the form where the brewer can see and change it,
    and a date written behind his back is the bug the calendar has today. The
    numbers live in the backend so the sheet does not hardcode its own.
    """

    ready_to_drink_days: dict = Field(
        ...,
        description=(
            "Days from packaging to ready, per carbonation method. Null for a "
            "method with no sensible suggestion."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "ready_to_drink_days": {"forced": 7, "priming": 14, "none": None}
            }
        }
    )
