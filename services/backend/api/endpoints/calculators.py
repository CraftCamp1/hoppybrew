"""
API endpoints for brewing calculators.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal, Optional, List

from modules import calculator_service
from modules.calculator_service import CalculatorError
from Database.Schemas.strict_input import WriteModel

router = APIRouter()


# The calculations live in ``modules/calculator_service.py`` (#305). This
# router declares the request and response models -- their docstrings and
# field descriptions are the OpenAPI document -- calls the service and maps
# its refusal to the status below.
_HTTP_STATUS = {
    calculator_service.CalculatorInputRefused: 422,
}


def _http_error(exc: CalculatorError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# Request/Response Models


class ABVRequest(WriteModel):
    original_gravity: float = Field(
        ..., gt=0, description="Original gravity (e.g., 1.050)"
    )
    final_gravity: float = Field(..., gt=0, description="Final gravity (e.g., 1.010)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"original_gravity": 1.050, "final_gravity": 1.010}
        }
    )


class ABVResponse(BaseModel):
    abv: float = Field(..., description="Alcohol by volume percentage")

    model_config = ConfigDict(json_schema_extra={"example": {"abv": 5.25}})


class IBURequest(WriteModel):
    """
    Breaking change in T12 (#401): ``weight_oz`` -> ``weight_g`` and
    ``batch_size_gal`` -> ``batch_size_l``. Renamed rather than redefined, so a
    request in the old shape gets a 422 instead of reading 2 ounces as 2 grams.
    """

    alpha_acid: float = Field(
        ..., ge=0, description="Alpha acid percentage (e.g., 12.0)"
    )
    weight_g: float = Field(..., ge=0, description="Hop weight in grams")
    boil_time_min: float = Field(..., ge=0, description="Boil time in minutes")
    batch_size_l: float = Field(..., gt=0, description="Batch size in litres")
    gravity: float = Field(..., gt=0, description="Wort gravity during boil")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "alpha_acid": 12.0,
                "weight_g": 57.0,
                "boil_time_min": 60.0,
                "batch_size_l": 20.0,
                "gravity": 1.050,
            }
        }
    )


class IBUResponse(BaseModel):
    ibu: float = Field(..., description="International Bitterness Units")

    model_config = ConfigDict(json_schema_extra={"example": {"ibu": 35.2}})


class SRMRequest(WriteModel):
    """
    Breaking change in T12 (#401): ``grain_weight_lbs`` -> ``grain_weight_kg``
    and ``batch_size_gal`` -> ``batch_size_l``, renamed rather than redefined,
    so a request in the old shape gets a 422.

    ``grain_color`` is on the scale ``color_unit`` names (#427). The default
    is degrees Lovibond, Morey's own input and what this field always meant,
    so an existing caller gets the answer it got before. A European malt bag
    says EBC: send ``"color_unit": "ebc"`` and the conversion happens here, in
    ``modules.colour``, instead of in the caller's head.
    """

    grain_color: float = Field(
        ..., ge=0, description="Grain colour, on the scale color_unit names"
    )
    color_unit: Literal["ebc", "srm", "lovibond"] = Field(
        "lovibond", description="Scale of grain_color: ebc, srm or lovibond"
    )
    grain_weight_kg: float = Field(
        ..., ge=0, description="Grain weight in kilograms"
    )
    batch_size_l: float = Field(..., gt=0, description="Batch size in litres")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "grain_color": 6.0,
                "color_unit": "ebc",
                "grain_weight_kg": 4.5,
                "batch_size_l": 20.0,
            }
        }
    )


class SRMResponse(BaseModel):
    srm: float = Field(..., description="Standard Reference Method color")
    ebc: float = Field(
        ...,
        description=(
            "The same colour in EBC, converted by modules.colour. "
            "Added in T12."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"srm": 4.5, "ebc": 8.9}}
    )


class StrikeWaterRequest(WriteModel):
    """
    Breaking change in T12 (#401), and the one that fixed an answer rather than
    just its unit.

    ``grain_weight_lbs`` -> ``grain_weight_kg``, ``mash_temp_f`` -> ``mash_temp_c``
    and ``grain_temp_f`` -> ``grain_temp_c``, all renamed rather than redefined,
    so a request in the old shape gets a 422 instead of mashing at 67 F.

    ``water_to_grain_ratio`` keeps its name but is now **litres per kilogram**
    (default 3.0) where it was quarts per pound (default 1.25). It is the one
    redefinition here; it is safe because the three fields beside it all changed
    name, so an old-shape request can never reach the formula.

    The old imperial version applied the metric heat-ratio constant to a ratio
    in quarts per pound and so overshot the strike temperature by a factor of
    2.09 -- 178.9 F where Palmer's worked example answers 165 F.
    """

    grain_weight_kg: float = Field(
        ..., gt=0, description="Grain weight in kilograms"
    )
    mash_temp_c: float = Field(
        ...,
        ge=20,
        le=90,
        description="Target mash temperature in degrees Celsius",
    )
    grain_temp_c: float = Field(
        ...,
        ge=-10,
        le=45,
        description="Current grain temperature in degrees Celsius",
    )
    water_to_grain_ratio: float = Field(
        3.0, gt=0, description="Water to grain ratio in litres per kilogram"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "grain_weight_kg": 5.0,
                "mash_temp_c": 67.0,
                "grain_temp_c": 20.0,
                "water_to_grain_ratio": 3.0,
            }
        }
    )


class StrikeWaterResponse(BaseModel):
    volume_l: float = Field(..., description="Strike water volume in litres")
    temperature_c: float = Field(
        ..., description="Strike water temperature in degrees Celsius"
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"volume_l": 15.0, "temperature_c": 73.4}}
    )


class PrimingSugarRequest(WriteModel):
    """
    Breaking change in release 7 (#398): this request took gallons and had no
    temperature at all, so it could not subtract the CO2 already in the beer
    and over-reported sugar by 62 % for table sugar.

    ``volume_gal`` was renamed to ``volume_l`` rather than redefined, and
    ``temp_c`` is required, so a request in the old shape gets a 422 instead
    of a confidently wrong answer in the wrong unit.
    """

    volume_l: float = Field(..., gt=0, description="Beer volume in litres")
    carbonation_level: float = Field(
        ..., gt=0, description="Target CO2 volumes (typically 2.0-2.8)"
    )
    temp_c: float = Field(
        ...,
        ge=-10,
        le=50,
        description=(
            "Highest beer temperature in Celsius since fermentation finished "
            "(usually just the current beer temperature). Sets how much CO2 "
            "is already in solution."
        ),
    )
    # Literal rather than str: an unknown sugar used to reach the module's
    # ValueError and come back as a bare 500 "Internal Server Error", which
    # tells the brewer nothing. As a Literal it is a 422 naming the four
    # accepted values, and it puts them in the OpenAPI schema.
    sugar_type: Literal["table", "corn", "dme", "honey"] = Field(
        "table", description="Sugar type: table, corn, dme, or honey"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "volume_l": 19.0,
                "carbonation_level": 2.4,
                "temp_c": 20.0,
                "sugar_type": "table",
            }
        }
    )


class PrimingSugarResponse(BaseModel):
    grams: float = Field(..., description="Priming sugar needed in grams")
    oz: float = Field(..., description="Priming sugar needed in ounces")
    residual_co2_volumes: float = Field(
        ...,
        description=(
            "CO2 already dissolved in the beer at this temperature. When the "
            "target is below this, no sugar is needed and grams is 0; this "
            "field is what lets a caller explain why."
        ),
    )
    co2_volumes_to_add: float = Field(
        ...,
        description="Volumes of CO2 the sugar has to produce (never negative)",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "grams": 111.4,
                "oz": 3.93,
                "residual_co2_volumes": 0.861,
                "co2_volumes_to_add": 1.539,
            }
        }
    )


class YeastStarterRequest(WriteModel):
    """
    Breaking change in T12 (#401): ``volume_gal`` -> ``volume_l``, renamed
    rather than redefined, so a request in the old shape gets a 422 instead of
    pitching a 20 L batch as if it were 20 gallons.
    """

    og: float = Field(..., gt=0, description="Target original gravity")
    volume_l: float = Field(..., gt=0, description="Batch volume in litres")
    yeast_age_months: float = Field(
        ..., ge=0, description="Yeast age in months (0 = fresh)"
    )
    target_cell_count: Optional[float] = Field(
        None, description="Target cell count in billions (optional)"
    )
    # Added for #428 so the Tools tab's ale / lager / high-gravity choice is
    # this endpoint's arithmetic rather than a second copy in the browser.
    pitch_rate: float = Field(
        0.75,
        gt=0,
        le=5,
        description=(
            "Million cells per mL per degree Plato: 0.75 for ales, 1.5 for "
            "lagers and high-gravity worts. Ignored with target_cell_count."
        ),
    )
    # Added after #542 so the recipe page's pitch dialog can ask about a
    # 200 billion pack instead of working its own starter out in the browser.
    # The bounds run from a small dry sachet to the biggest pouch on sale, and
    # refuse a count typed in cells or millions instead of billions.
    cells_per_package_billions: float = Field(
        calculator_service.DEFAULT_CELLS_PER_PACKAGE,
        ge=10,
        le=500,
        description=(
            "Viable cells in one fresh package, in billions: 100 (the "
            "default) for a liquid vial or pouch, 200 for an XL pouch. "
            "yeast_age_months is taken off it. Sets packages and "
            "starter_size_ml."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "og": 1.060,
                "volume_l": 20.0,
                "yeast_age_months": 0.0,
                "pitch_rate": 0.75,
            }
        }
    )


class YeastStarterResponse(BaseModel):
    cells_needed_billions: float = Field(..., description="Cells needed in billions")
    packages: int = Field(
        ..., description="Yeast packages to pitch straight, with no starter"
    )
    starter_size_ml: int = Field(
        ...,
        description=(
            "Starter, in mL, that grows ONE package up to the cell count "
            "(1 L per 100 billion new cells, at least 1 L); 0 when one "
            "package is enough"
        ),
    )
    # Added for #428: the recipe page's pitch dialog shows the Plato beside
    # the cell count, and used to work it out with a different conversion from
    # the one the count is built on.
    gravity_plato: float = Field(
        ..., description="Degrees Plato the cell count was worked out from"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cells_needed_billions": 221.07,
                "packages": 3,
                "starter_size_ml": 1211,
                "gravity_plato": 14.74,
            }
        }
    )


class DilutionRequest(WriteModel):
    """
    Breaking change in T12 (#401): ``current_volume_gal`` -> ``current_volume_l``
    and the response's two fields with it, renamed rather than redefined, so a
    request in the old shape gets a 422.

    C1*V1 = C2*V2 is unit-agnostic, so the numbers are unchanged: litres in,
    litres out, where it was gallons in, gallons out.
    """

    # gt=1.0, not gt=0: water is 1.000, so a target at or below it has no
    # gravity points to dilute down to and the equation divides by zero.
    current_og: float = Field(..., gt=1.0, description="Current original gravity")
    current_volume_l: float = Field(
        ..., gt=0, description="Current volume in litres"
    )
    target_og: float = Field(..., gt=1.0, description="Target original gravity")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "current_og": 1.060,
                "current_volume_l": 20.0,
                "target_og": 1.050,
            }
        }
    )


class DilutionResponse(BaseModel):
    water_to_add_l: float = Field(..., description="Water to add in litres")
    final_volume_l: float = Field(..., description="Final volume in litres")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"water_to_add_l": 4.0, "final_volume_l": 24.0}
        }
    )


class CarbonationRequest(WriteModel):
    """
    Breaking change in release 7 (#397): ``temp_f`` was renamed to ``temp_c``
    rather than redefined, so a request in the old shape gets a 422 rather
    than reading 38 Fahrenheit as 38 Celsius.

    Note ``temp_c`` has no ``gt=0``: 0 C is an ordinary keg temperature, and
    the old field's ``ge=0`` was only sound because Fahrenheit rarely goes
    below zero in a cellar.
    """

    temp_c: float = Field(
        ..., ge=-10, le=50, description="Beer temperature in degrees Celsius"
    )
    co2_volumes: float = Field(..., gt=0, description="Desired CO2 volumes")

    model_config = ConfigDict(
        json_schema_extra={"example": {"temp_c": 4.0, "co2_volumes": 2.5}}
    )


class CarbonationResponse(BaseModel):
    psi: float = Field(
        ...,
        description=(
            "Gauge pressure in PSI. Negative means the beer already holds "
            "more than the target at this temperature and should be vented "
            "rather than pressurised."
        ),
    )
    bar: float = Field(..., description="The same pressure in bar")

    model_config = ConfigDict(
        json_schema_extra={"example": {"psi": 11.86, "bar": 0.82}}
    )


class CO2VolumesFromPrimingRequest(WriteModel):
    """Inputs to the priming inverse (for the T7b2 packaging sheet).

    Same field names, units and bounds as ``PrimingSugarRequest`` beside it --
    litres and Celsius -- so the forward and inverse calls are not two
    different dialects in the same form.
    """

    volume_l: float = Field(
        ..., gt=0, le=2000, description="Beer volume in litres at packaging"
    )
    sugar_g: float = Field(
        ..., ge=0, le=5000, description="Priming sugar added, in grams"
    )
    temp_c: float = Field(
        ...,
        ge=-10,
        le=50,
        description="Beer temperature in Celsius when it was primed",
    )
    sugar_type: Literal["table", "corn", "dme", "honey"] = Field(
        "table", description="Sugar type: table, corn, dme, or honey"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "volume_l": 19.0,
                "sugar_g": 111.0,
                "temp_c": 20.0,
                "sugar_type": "table",
            }
        }
    )


class CO2VolumesFromPressureRequest(WriteModel):
    """Inputs to the pressure inverse (for the T7b2 packaging sheet).

    ``psi`` is capped at the same 60 the packaging schema uses: above that the
    regression is outside the chart it was fitted to, and well above anything a
    keg is held at.
    """

    psi: float = Field(
        ..., ge=0, le=60, description="Gauge pressure on the keg, in psi"
    )
    temp_c: float = Field(
        ..., ge=-10, le=50, description="Beer temperature in degrees Celsius"
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"psi": 10.8, "temp_c": 4.0}}
    )


class CO2VolumesResponse(BaseModel):
    co2_volumes: float = Field(
        ..., description="Volumes of CO2 in the packaged beer"
    )

    model_config = ConfigDict(json_schema_extra={"example": {"co2_volumes": 2.4}})


class MashWaterIons(WriteModel):
    """The mash water, in ppm. Only the first three enter the pH estimate; the
    other three are accepted so a page can send the profile it has."""

    calcium: float = Field(..., ge=0, le=2000, description="Calcium, ppm")
    magnesium: float = Field(..., ge=0, le=2000, description="Magnesium, ppm")
    bicarbonate: float = Field(..., ge=0, le=5000, description="Bicarbonate, ppm")
    sodium: Optional[float] = Field(None, ge=0, description="Sodium, ppm")
    chloride: Optional[float] = Field(None, ge=0, description="Chloride, ppm")
    sulfate: Optional[float] = Field(None, ge=0, description="Sulfate, ppm")


class MashGristMalt(WriteModel):
    """One line of the grain bill."""

    name: Optional[str] = Field(
        None,
        max_length=200,
        description="Malt name. Used to tell crystal, roasted, wheat and "
        "acidulated malt apart when kind is not given.",
    )
    weight_kg: float = Field(..., ge=0, le=10000, description="Weight in kg")
    color: float = Field(
        0, ge=0, le=5000, description="Malt colour, on the scale color_unit names"
    )
    kind: Optional[
        Literal["base", "wheat", "crystal", "roast", "acidulated", "non_malt"]
    ] = Field(
        None,
        description="What the malt is, when the caller knows. Left out, it is "
        "worked out from the name and the colour.",
    )
    type: Optional[str] = Field(
        None,
        max_length=100,
        description="Ingredient type as stored (Grain, Sugar, Extract...). "
        "Sugars and extracts are left out of the mash.",
    )


class WaterChemistryRequest(WriteModel):
    """
    Breaking change for #429: ``grain_bill_kg`` -- one number that was
    validated and then ignored -- is replaced by ``grist``, the grain bill
    itself, because mash pH is mostly set by what is in it. A request in the
    old shape gets a 422 naming ``grain_bill_kg``.

    ``color_unit`` is required rather than defaulted: a crystal malt at 150 is
    a different malt in EBC and in Lovibond, and guessing is how #427 happened.
    """

    water_profile: MashWaterIons = Field(
        ..., description="Mash water ion concentrations in ppm"
    )
    grist: List[MashGristMalt] = Field(
        ..., min_length=1, max_length=50, description="The grain bill"
    )
    color_unit: Literal["ebc", "srm", "lovibond"] = Field(
        ..., description="Scale of every grist colour: ebc, srm or lovibond"
    )
    mash_water_l: Optional[float] = Field(
        None,
        gt=0,
        le=100000,
        description="Mash (strike) water in litres. Without it a mash "
        "thickness of 3 L/kg is assumed.",
    )
    target_ph: float = Field(5.4, ge=4, le=7, description="Target mash pH")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "water_profile": {
                    "calcium": 50,
                    "magnesium": 10,
                    "sodium": 15,
                    "chloride": 60,
                    "sulfate": 120,
                    "bicarbonate": 80,
                },
                "grist": [
                    {"name": "Pilsner", "weight_kg": 4.5, "color": 3.5},
                    {"name": "Caramel 150", "weight_kg": 0.5, "color": 150},
                ],
                "color_unit": "ebc",
                "mash_water_l": 15.0,
                "target_ph": 5.4,
            }
        }
    )


class MashMaltReading(BaseModel):
    name: Optional[str] = None
    weight_kg: float
    kind: str = Field(..., description="How the malt was classified")
    colour_lovibond: float
    distilled_water_ph: Optional[float] = Field(
        None,
        description="The class value used. Null for acidulated malt (applied "
        "as a shift) and for sugars and extracts (left out).",
    )


class WaterChemistryResponse(BaseModel):
    residual_alkalinity: float = Field(
        ..., description="Kolbach residual alkalinity, ppm as CaCO3"
    )
    residual_alkalinity_meq_l: float = Field(
        ..., description="The same residual alkalinity in mEq/L"
    )
    grist_ph: float = Field(
        ..., description="Mash pH of this grist in distilled water"
    )
    mash_thickness_l_per_kg: float = Field(
        ..., description="Mash thickness the estimate used, L/kg"
    )
    estimated_ph: float = Field(
        ..., description="Estimated mash pH, at room temperature"
    )
    ph_target: float = Field(..., description="Target pH")
    ph_difference: float = Field(..., description="Estimate minus target")
    uncertainty_ph: float = Field(
        ..., description="Typical error of the estimate, +/- pH"
    )
    malts: List[MashMaltReading] = Field(
        ..., description="How each line of the grain bill was treated"
    )
    notes: List[str] = Field(
        ..., description="Assumptions this estimate leaned on, in plain words"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "residual_alkalinity": 24.1,
                "residual_alkalinity_meq_l": 0.48,
                "grist_ph": 5.67,
                "mash_thickness_l_per_kg": 3.0,
                "estimated_ph": 5.69,
                "ph_target": 5.4,
                "ph_difference": 0.29,
                "uncertainty_ph": 0.15,
                "malts": [
                    {
                        "name": "Pilsner",
                        "weight_kg": 4.5,
                        "kind": "base",
                        "colour_lovibond": 1.87,
                        "distilled_water_ph": 5.75,
                    }
                ],
                "notes": [],
            }
        }
    )


class BackSweetenRequest(WriteModel):
    """A finished cider and what to bring it to: a gravity or an ABV, one of the two."""

    volume_l: float = Field(
        ..., gt=0, le=100000, description="The cider the juice goes into, in litres"
    )
    gravity: float = Field(
        ..., ge=0.98, le=1.2, description="The cider's gravity before sweetening"
    )
    juice_gravity: Optional[float] = Field(
        None, ge=1.0, le=1.2, description="The gravity of the juice (e.g., 1.048)"
    )
    original_gravity: Optional[float] = Field(
        None, ge=0.98, le=1.2, description="The batch's measured OG, for the ABVs"
    )
    target_gravity: Optional[float] = Field(
        None, ge=0.98, le=1.2, description="The gravity to sweeten up to"
    )
    target_abv: Optional[float] = Field(
        None, gt=0, le=25, description="The ABV to thin down to, in percent"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "volume_l": 19.0,
                "gravity": 1.000,
                "juice_gravity": 1.048,
                "original_gravity": 1.050,
                "target_gravity": 1.004,
            }
        }
    )


class BackSweetenResponse(BaseModel):
    juice_l: float = Field(..., description="Juice to add, in litres")
    gravity_after: Optional[float] = Field(
        None, description="The gravity with that juice in; null without a juice gravity"
    )
    abv_now: Optional[float] = Field(
        None, description="The ABV the fermentation made; null without an OG"
    )
    abv_after: Optional[float] = Field(
        None, description="The ABV with that juice in; null without an OG"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "juice_l": 1.73,
                "gravity_after": 1.004,
                "abv_now": 6.56,
                "abv_after": 6.01,
            }
        }
    )


# Endpoints


@router.post(
    "/calculators/abv",
    response_model=ABVResponse,
    summary="Calculate ABV",
    response_description="Alcohol by volume from gravity readings",
)
def calc_abv(request: ABVRequest) -> ABVResponse:
    """Calculate Alcohol by Volume (ABV) from original and final gravity readings."""
    try:
        abv = calculator_service.abv(
            request.original_gravity, request.final_gravity
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return ABVResponse(abv=abv)


@router.post(
    "/calculators/ibu",
    response_model=IBUResponse,
    summary="Calculate IBU",
    response_description="International Bitterness Units using Tinseth formula",
)
def calc_ibu(request: IBURequest) -> IBUResponse:
    """Calculate International Bitterness Units (IBU) using the Tinseth model."""
    try:
        ibu = calculator_service.ibu(
            request.alpha_acid,
            request.weight_g,
            request.boil_time_min,
            request.batch_size_l,
            request.gravity,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return IBUResponse(ibu=ibu)


@router.post(
    "/calculators/srm",
    response_model=SRMResponse,
    summary="Calculate SRM",
    response_description="Standard Reference Method color using Morey equation",
)
def calc_srm(request: SRMRequest) -> SRMResponse:
    """Calculate beer color using the Morey equation.

    Returns both scales: SRM because that is what Morey's equation produces and
    what the colour swatch palette is indexed by, and EBC because that is the
    scale European malt and the style pages are read in. Both come from
    ``modules.colour``, the one place the scales are converted (#427).
    """
    try:
        result = calculator_service.srm_and_ebc(
            request.grain_color,
            request.color_unit,
            request.grain_weight_kg,
            request.batch_size_l,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return SRMResponse(**result)


@router.post(
    "/calculators/strike-water",
    response_model=StrikeWaterResponse,
    summary="Calculate strike water",
    response_description="Strike water temperature and volume for mashing",
)
def calc_strike_water(request: StrikeWaterRequest) -> StrikeWaterResponse:
    """Calculate strike water temperature and volume for mashing."""
    try:
        result = calculator_service.strike_water(
            request.grain_weight_kg,
            request.mash_temp_c,
            request.grain_temp_c,
            request.water_to_grain_ratio,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return StrikeWaterResponse(**result)


@router.post(
    "/calculators/priming-sugar",
    response_model=PrimingSugarResponse,
    summary="Calculate priming sugar",
    response_description="Priming sugar needed for bottle carbonation",
)
def calc_priming_sugar(request: PrimingSugarRequest) -> PrimingSugarResponse:
    """Calculate priming sugar needed for bottle conditioning."""
    result = calculator_service.priming_sugar(
        request.volume_l,
        request.carbonation_level,
        request.temp_c,
        request.sugar_type,
    )
    return PrimingSugarResponse(**result)


@router.post(
    "/calculators/yeast-starter",
    response_model=YeastStarterResponse,
    summary="Calculate yeast starter",
    response_description="Yeast starter requirements",
)
def calc_yeast_starter(request: YeastStarterRequest) -> YeastStarterResponse:
    """Calculate yeast starter requirements."""
    try:
        result = calculator_service.yeast_starter(
            request.og,
            request.volume_l,
            request.yeast_age_months,
            request.target_cell_count,
            request.pitch_rate,
            request.cells_per_package_billions,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return YeastStarterResponse(**result)


@router.post(
    "/calculators/dilution",
    response_model=DilutionResponse,
    summary="Calculate dilution",
    response_description="Water needed to dilute wort to target gravity",
)
def calc_dilution(request: DilutionRequest) -> DilutionResponse:
    """Calculate water needed to dilute wort to target gravity."""
    try:
        result = calculator_service.dilution(
            request.current_og,
            request.current_volume_l,
            request.target_og,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return DilutionResponse(**result)


@router.post(
    "/calculators/carbonation",
    response_model=CarbonationResponse,
    summary="Calculate carbonation pressure",
    response_description="Carbonation pressure for given temperature and CO2 volumes",
)
def calc_carbonation(request: CarbonationRequest) -> CarbonationResponse:
    """Calculate carbonation pressure for a given temperature and CO2 volume."""
    result = calculator_service.carbonation(
        request.temp_c,
        request.co2_volumes,
    )
    return CarbonationResponse(**result)


@router.post(
    "/calculators/co2-volumes-from-priming",
    response_model=CO2VolumesResponse,
    summary="CO2 volumes reached by priming",
    response_description="Volumes of CO2 the primed beer ends up with",
)
def calc_co2_volumes_from_priming(
    request: CO2VolumesFromPrimingRequest,
) -> CO2VolumesResponse:
    """What the brewer got, rather than what he should use.

    The inverse of ``/calculators/priming-sugar``: given the sugar actually
    added, the volume it went into and the beer temperature at the time,
    return the carbonation the batch ends up with. This is the number the
    packaging sheet shows live under the priming branch.
    """
    return CO2VolumesResponse(
        co2_volumes=calculator_service.co2_from_priming(
            request.volume_l,
            request.sugar_g,
            request.temp_c,
            request.sugar_type,
        )
    )


@router.post(
    "/calculators/co2-volumes-from-pressure",
    response_model=CO2VolumesResponse,
    summary="CO2 volumes held at a pressure",
    response_description="Volumes of CO2 the keg holds at equilibrium",
)
def calc_co2_volumes_from_pressure(
    request: CO2VolumesFromPressureRequest,
) -> CO2VolumesResponse:
    """What the keg holds, rather than what pressure to set.

    The inverse of ``/calculators/carbonation``, and -- with the ``V^2`` term
    restored in release 7 -- a quadratic root rather than a division. This is
    the number the packaging sheet shows live under the forced branch, and it
    is the calculation that identified ``brewfather_data.carbonation.force`` as
    psi.
    """
    return CO2VolumesResponse(
        co2_volumes=calculator_service.co2_from_pressure(
            request.psi, request.temp_c
        )
    )


@router.post(
    "/calculators/water-chemistry",
    response_model=WaterChemistryResponse,
    summary="Estimate mash pH",
    response_description="Mash pH from the water and the grain bill",
)
def calc_water_chemistry(
    request: WaterChemistryRequest,
) -> WaterChemistryResponse:
    """Estimate mash pH from the mash water and the grain bill.

    Kai Troester's model (2009): the grist's distilled-water pH, shifted by
    Kolbach's residual alkalinity at the mash thickness. Good to about 0.15 pH
    for pale and amber grists; ``notes`` in the answer says which assumptions
    this estimate leaned on. The model and its limits are written up in
    ``modules/mash_ph.py``.
    """
    try:
        result = calculator_service.water_chemistry(
            request.water_profile.model_dump(),
            [malt.model_dump() for malt in request.grist],
            mash_water_l=request.mash_water_l,
            target_ph=request.target_ph,
            color_unit=request.color_unit,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return WaterChemistryResponse(**result)


# Hop Schedule Optimizer Models


class HopAddition(WriteModel):
    """
    Breaking change in T12 (#401): ``amount_oz`` -> ``amount_g``, renamed
    rather than redefined, so a schedule in the old shape gets a 422 instead
    of reading an ounce as a gram.
    """

    name: str = Field(..., description="Hop variety name")
    alpha_acid: float = Field(..., ge=0, description="Alpha acid percentage")
    amount_g: float = Field(..., ge=0, description="Hop amount in grams")
    time_min: float = Field(..., ge=0, description="Boil time in minutes")
    type: Optional[str] = Field(None, description="Hop type (Bittering, Aroma, etc.)")
    form: Optional[str] = Field(None, description="Hop form (Pellet, Whole, etc.)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Cascade",
                "alpha_acid": 5.5,
                "amount_g": 28.0,
                "time_min": 60.0,
                "type": "Aroma",
                "form": "Pellet",
            }
        }
    )


class HopScheduleRequest(WriteModel):
    """
    Breaking change in T12 (#401): ``batch_size_gal`` -> ``batch_size_l``, and
    each hop's ``amount_oz`` -> ``amount_g``.
    """

    hops: List[HopAddition] = Field(..., description="List of hop additions")
    batch_size_l: float = Field(..., gt=0, description="Batch size in litres")
    boil_gravity: float = Field(..., gt=0, description="Boil gravity (e.g., 1.050)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "hops": [
                    {
                        "name": "Magnum",
                        "alpha_acid": 12.0,
                        "amount_g": 28.0,
                        "time_min": 60.0,
                        "type": "Bittering",
                        "form": "Pellet",
                    },
                    {
                        "name": "Cascade",
                        "alpha_acid": 5.5,
                        "amount_g": 28.0,
                        "time_min": 15.0,
                        "type": "Aroma",
                        "form": "Pellet",
                    },
                ],
                "batch_size_l": 20.0,
                "boil_gravity": 1.050,
            }
        }
    )


class HopContribution(BaseModel):
    name: str = Field(..., description="Hop variety name")
    time_min: float = Field(..., description="Boil time in minutes")
    amount_g: float = Field(..., description="Amount in grams")
    ibu: float = Field(..., description="IBU contribution")
    utilization: float = Field(..., description="Hop utilization percentage")
    type: Optional[str] = Field(None, description="Hop type")
    form: Optional[str] = Field(None, description="Hop form")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Cascade",
                "time_min": 60.0,
                "amount_g": 28.0,
                "ibu": 27.5,
                "utilization": 28.5,
                "type": "Aroma",
                "form": "Pellet",
            }
        }
    )


class HopScheduleResponse(BaseModel):
    total_ibu: float = Field(..., description="Total IBU from all additions")
    hop_contributions: List[HopContribution] = Field(
        ..., description="Individual hop contributions"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_ibu": 45.3,
                "hop_contributions": [
                    {
                        "name": "Magnum",
                        "time_min": 60.0,
                        "amount_g": 28.0,
                        "ibu": 37.8,
                        "utilization": 30.1,
                        "type": "Bittering",
                        "form": "Pellet",
                    },
                    {
                        "name": "Cascade",
                        "time_min": 15.0,
                        "amount_g": 28.0,
                        "ibu": 7.5,
                        "utilization": 10.5,
                        "type": "Aroma",
                        "form": "Pellet",
                    },
                ],
            }
        }
    )


class HopSubstitution(BaseModel):
    name: str = Field(..., description="Substitute hop variety name")
    alpha_acid_range: str = Field(
        ..., description="Typical alpha acid range (e.g., '4-6%')"
    )
    similarity_score: float = Field(
        ..., ge=0, le=100, description="Similarity score (0-100)"
    )
    characteristics: str = Field(..., description="Flavor and aroma characteristics")
    origin: Optional[str] = Field(None, description="Primary origin")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Centennial",
                "alpha_acid_range": "9-12%",
                "similarity_score": 85.0,
                "characteristics": "Citrus, floral, pine notes",
                "origin": "USA",
            }
        }
    )


class HopSubstitutionRequest(WriteModel):
    hop_name: str = Field(..., description="Hop variety to find substitutes for")
    alpha_acid: Optional[float] = Field(
        None,
        ge=0,
        le=100,
        description=(
            "Alpha acid % of the hop being replaced (optional). When given, "
            "substitutes whose typical alpha range is closest to it come "
            "first; otherwise the most similar in character."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"hop_name": "Cascade", "alpha_acid": 5.5}}
    )


class HopSubstitutionResponse(BaseModel):
    original_hop: str = Field(..., description="Original hop variety")
    substitutes: List[HopSubstitution] = Field(
        ..., description="List of substitute hops"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "original_hop": "Cascade",
                "substitutes": [
                    {
                        "name": "Centennial",
                        "alpha_acid_range": "9-12%",
                        "similarity_score": 85.0,
                        "characteristics": "Citrus, floral, pine notes",
                        "origin": "USA",
                    },
                    {
                        "name": "Amarillo",
                        "alpha_acid_range": "8-11%",
                        "similarity_score": 78.0,
                        "characteristics": "Orange, grapefruit, floral",
                        "origin": "USA",
                    },
                ],
            }
        }
    )


# Hop Schedule Optimizer Endpoints


@router.post(
    "/calculators/hop-schedule",
    response_model=HopScheduleResponse,
    summary="Calculate hop schedule",
    response_description="IBU contributions and utilization for hop schedule",
)
def calculate_hop_schedule(request: HopScheduleRequest) -> HopScheduleResponse:
    """
    Calculate IBU contributions and utilization for each hop addition in a schedule.

    This endpoint provides detailed analysis of hop additions including:
    - Individual IBU contribution per hop
    - Hop utilization percentage
    - Total IBU for the recipe
    """
    result = calculator_service.hop_schedule(
        [hop.model_dump() for hop in request.hops],
        request.batch_size_l,
        request.boil_gravity,
    )
    return HopScheduleResponse(
        total_ibu=result["total_ibu"],
        hop_contributions=[
            HopContribution(**contribution)
            for contribution in result["hop_contributions"]
        ],
    )


@router.post(
    "/calculators/hop-substitutions",
    response_model=HopSubstitutionResponse,
    summary="Get hop substitutions",
    response_description="List of substitute hops with similarity scores",
)
def get_hop_substitutions(
    request: HopSubstitutionRequest,
) -> HopSubstitutionResponse:
    """
    Suggest hop substitutions based on hop characteristics.

    Returns a list of alternative hops that can substitute for the requested variety,
    with similarity scores and detailed characteristics.
    """
    result = calculator_service.hop_substitutions(
        request.hop_name, request.alpha_acid
    )
    return HopSubstitutionResponse(
        original_hop=result["original_hop"],
        substitutes=[
            HopSubstitution(**substitute) for substitute in result["substitutes"]
        ],
    )


class HopDecayRequest(WriteModel):
    """Estimate an aged hop lot's current alpha and a compensated dose (#42)."""

    original_alpha: float = Field(..., gt=0, description="Fresh alpha-acid %")
    hsi_pct: float = Field(
        30.0, ge=0, le=100, description="% alpha lost in 6 months at 20°C"
    )
    days_stored: float = Field(..., ge=0, description="Days since harvest/packaging")
    # Bounded since #542: far above any store, 2 ** ((T - 20) / 15) overflowed
    # into a 500. A freezer (-18 °C) to a hot loft is well inside.
    storage_temp_c: float = Field(
        20.0, ge=-30, le=60, description="Average storage temperature °C"
    )
    recipe_weight: Optional[float] = Field(
        None, ge=0, description="Recipe hop weight to compensate (optional)"
    )
    recipe_ref_alpha: Optional[float] = Field(
        None, gt=0, description="Recipe reference alpha % (optional)"
    )


class HopDecayResponse(BaseModel):
    current_alpha: float
    decay_factor: float  # current / original
    compensated_weight: Optional[float] = None
    compensation_factor: Optional[float] = None


@router.post(
    "/calculators/hop-decay",
    response_model=HopDecayResponse,
    summary="Hop alpha-acid decay + dose compensation",
    response_description="Current alpha after storage and optional compensated dose",
)
def calc_hop_decay(request: HopDecayRequest) -> HopDecayResponse:
    """Estimate a hop lot's current alpha and, if a recipe addition is given, the
    weight needed for the same bitterness from the aged lot (issue #42)."""
    result = calculator_service.hop_decay(
        request.original_alpha,
        request.hsi_pct,
        request.days_stored,
        request.storage_temp_c,
        request.recipe_weight,
        request.recipe_ref_alpha,
    )
    return HopDecayResponse(**result)


@router.post(
    "/calculators/back-sweeten",
    response_model=BackSweetenResponse,
    summary="Juice to back-sweeten a cider",
    response_description="Juice for a target gravity or ABV, and what it leaves",
)
def calc_back_sweeten(request: BackSweetenRequest) -> BackSweetenResponse:
    """How much juice brings a finished cider up to a gravity or down to an ABV.

    Send ``target_gravity`` (with ``juice_gravity``) or ``target_abv`` (with
    ``original_gravity``), one of the two. A target no amount of juice reaches
    is a 422 whose detail is the sentence for the brewer.
    """
    try:
        result = calculator_service.back_sweeten(
            request.volume_l,
            request.gravity,
            request.juice_gravity,
            request.original_gravity,
            request.target_gravity,
            request.target_abv,
        )
    except CalculatorError as exc:
        raise _http_error(exc) from exc
    return BackSweetenResponse(**result)
