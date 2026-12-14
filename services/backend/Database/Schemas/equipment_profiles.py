from pydantic import BaseModel, ConfigDict
from typing import Optional, Dict, Any
from Database.Schemas.strict_input import (
    NonNegative,
    Percentage,
    WriteModel,
)
from Database.Schemas.auth import OwnerRef

EQUIPMENT_PROFILE_EXAMPLE = {
    "name": "Kettle 70 L",
    "version": 1,
    "max_volume": 70,
    "tun_volume": 45,
    "tun_weight": 15,
    "tun_specific_heat": 3,
    "top_up_water": 0,
    "trub_chiller_loss": 2,
    "evap_rate": 10,
    "calc_boil_volume": True,
    "lauter_deadspace": 1,
    "top_up_kettle": 0,
    "hop_utilization": 100,
    "brewhouse_efficiency": 75.0,
    "mash_efficiency": 85.0,
    "notes": "Single-vessel electric brewhouse.",
    "display_tun_volume": "45 L",
    "display_tun_weight": "15 kg",
    "display_top_up_water": "0 L",
    "display_trub_chiller_loss": "2 L",
    "display_lauter_deadspace": "1 L",
    "display_top_up_kettle": "0 L",
    "image_url": "https://example.com/brewery-photo.jpg",
}


class EquipmentProfileBase(WriteModel):
    """
    Description:

    This class represents the EquipmentProfile table in the database.

    Use cases:

    - Validate the data of a new EquipmentProfile object

    - Validate the data of a EquipmentProfile object to be updated

    Notes:

    - The id field is not included in the base model because it is generated
    by the database

    """

    name: Optional[str] = None
    version: Optional[int] = None
    # How much the vessel holds, in litres (#451). The one number that defines
    # a pot, and the one this table did not have.
    max_volume: NonNegative = None
    # The physical quantities below are float, matching the widened columns
    # (#220). As Optional[int] they rejected every fraction with int_from_float,
    # which is the truncation bug the widening was meant to end. Times and the
    # version stay int.
    tun_volume: NonNegative = None
    tun_weight: NonNegative = None
    tun_specific_heat: NonNegative = None
    top_up_water: NonNegative = None
    trub_chiller_loss: NonNegative = None
    evap_rate: NonNegative = None
    # Optional, over a nullable column. It was `bool = False`, which made a
    # stored NULL a **response** validation error -- the exact shape
    # `test_stored_values_stay_readable.py` exists to prevent, since FastAPI
    # validates the response against this same class. Latent on `GET
    # /equipment` only because every one of live's 40 rows happens to be
    # `true`; #451 nests the profile inside the recipe response, where one
    # NULL would have taken the recipe page down with it.
    #
    # `None` is also the honest value: "nobody has said" is not "no".
    calc_boil_volume: Optional[bool] = None
    lauter_deadspace: NonNegative = None
    top_up_kettle: NonNegative = None
    hop_utilization: Percentage = None
    brewhouse_efficiency: Percentage = None
    mash_efficiency: Percentage = None
    notes: Optional[str] = None
    display_tun_volume: Optional[str] = None
    display_tun_weight: Optional[str] = None
    display_top_up_water: Optional[str] = None
    display_trub_chiller_loss: Optional[str] = None
    display_lauter_deadspace: Optional[str] = None
    display_top_up_kettle: Optional[str] = None
    # Optional thumbnail/photo URL displayed alongside the equipment in lists
    # and selectors so users with multiple brewhouses can identify them visually.
    # Issue #43.
    image_url: Optional[str] = None
    # Learned heat behaviour accumulated from brew-day actuals (issue #66).
    heat_profile: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(json_schema_extra={"example": EQUIPMENT_PROFILE_EXAMPLE})


class EquipmentProfile(EquipmentProfileBase):
    """Response schema for a persisted equipment profile (adds the DB id).

    Mirrors the water-profile pattern so endpoints return the ORM object
    directly instead of hand-building a dict.
    """

    id: int

    # Who set this profile up (#447). Response-only and server-set, exactly as
    # on ``Recipe`` (#444): not on ``EquipmentProfileBase``, so a client
    # cannot post one; changed only through ``PATCH /equipment/{id}/owner``,
    # admin only. Null reads "Unassigned".
    owner_id: Optional[int] = None
    owner: Optional[OwnerRef] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class MeasuredFigure(BaseModel):
    """One figure averaged over the brews that recorded it (#457).

    ``mean`` is null, never 0, when ``brews`` is 0.
    """

    mean: Optional[float] = None
    brews: int = 0


class EquipmentMeasured(BaseModel):
    """What brews on this gear actually measured (#457), read-only.

    The figures ``evap_rate``, ``trub_chiller_loss`` and the two efficiencies
    above are typed in; these are worked out from the brew-day volumes of the
    most recent brews (``modules.brew_losses.RECENT_BREWS``) on this profile
    that recorded them -- the same "learn from brew days" shape as
    ``heat_profile`` (#66). Each figure says over how many brews it was
    measured, because it can differ: one brew may record the boil and not the
    fermenter.
    """

    evaporation_l_per_h: MeasuredFigure = MeasuredFigure()
    evaporation_pct_per_h: MeasuredFigure = MeasuredFigure()
    grain_absorption_l_per_kg: MeasuredFigure = MeasuredFigure()
    trub_chiller_loss_l: MeasuredFigure = MeasuredFigure()
    fermenter_loss_l: MeasuredFigure = MeasuredFigure()
    # What stayed behind in the kettle after the transfer, and in the
    # fermenter after packaging, on the brews that measured it (0094).
    kettle_left_l: MeasuredFigure = MeasuredFigure()
    fermenter_left_l: MeasuredFigure = MeasuredFigure()
    mash_efficiency_pct: MeasuredFigure = MeasuredFigure()
    brewhouse_efficiency_pct: MeasuredFigure = MeasuredFigure()


class EquipmentProfileWithMeasured(EquipmentProfile):
    """The equipment endpoints' response: the profile plus what was measured.

    A separate class rather than a field on :class:`EquipmentProfile`, which
    is also nested in every recipe response (#451) -- computing brew averages
    there would read every batch on the pot for each recipe in the list.
    """

    measured_from_brews: EquipmentMeasured = EquipmentMeasured()
