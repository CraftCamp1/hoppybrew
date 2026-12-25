from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from datetime import date, datetime, timezone
from typing import Annotated, Any, ClassVar, Dict, FrozenSet, List, Literal, Optional
from .batch_logs import BatchLog
from .hops import InventoryHop
from .fermentables import InventoryFermentable
from .miscs import InventoryMisc
from .yeasts import InventoryYeast
from .auth import OwnerRef
from Database.enums import (
    BatchStatus,
    DEFAULT_BEVERAGE_TYPE,
    MAX_TEMP_C,
    MIN_TEMP_C,
    TASTE_RATING_MAX,
    TASTE_RATING_MIN,
)
from Database.flavours import TASTE_FLAVOURS_MAX, readable_flavours
from Database.Schemas.strict_input import (
    NonNegative,
    RequiredNonNegative,
    WriteModel,
)


# Why every write schema below inherits ``WriteModel``
# ----------------------------------------------------
# Pydantic reads the JSON strings ``"nan"``, ``"inf"`` and ``"1e999"`` as
# floats, and PostgreSQL's ``double precision`` stores NaN and Infinity without
# complaint -- but Starlette's ``JSONResponse`` refuses them on the way out.
# One such value in one column therefore takes down every endpoint that
# serialises that row, and ``GET /batches`` is ``List[Batch]``, so it takes
# down the batch list and the calendar with it. The card that could correct the
# value never loads; the only way back is SQL.
#
# Measured on the preview image (FastAPI 0.124.0, pydantic 2.12.5) before the
# fix: ``{"conditioning_temp_c": "inf"}`` **committed the row and then raised**
# while serialising the response, so the write that broke the app also looked
# like a server error, and every later read of that row raised too.
#
# It is set on the model rather than per field deliberately. The hole is not
# this column, it is "a bare ``float`` on a batch write schema", and a field
# added here next year should be finite by default rather than relying on
# whoever adds it to remember. ``batch_size`` had the same hole since the
# schema was written.
#
# Release 10 did that with a local ``_FINITE_FLOATS = ConfigDict(...)`` spread
# across this file's three write schemas. T9 found the same hole on 373 more
# fields in 26 other modules, so the config -- plus the two rules a config
# cannot express, "a number is not a flag" and "null is not an update" -- moved
# into ``Database.Schemas.strict_input.WriteModel``, and this file reads it
# from there rather than keeping a second copy.


# A flavour's key as a client may send it: a short slug, nothing else.
FlavourKey = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=48)
]


# Lightweight recipe reference for batch (avoid circular imports)
class BatchRecipeRef(BaseModel):
    """Minimal recipe info for batch display - avoids loading full ingredient lists"""
    id: int
    name: Optional[str] = None
    is_batch: Optional[bool] = False
    origin_recipe_id: Optional[int] = None
    og: Optional[float] = None
    fg: Optional[float] = None
    abv: Optional[float] = None
    # A recipe written in the app has these instead: ``og``, ``fg`` and ``abv``
    # are only what somebody typed over them.
    est_og: Optional[float] = None
    est_fg: Optional[float] = None
    est_abv: Optional[float] = None
    ibu: Optional[float] = None
    est_color: Optional[float] = None
    style_id: Optional[int] = None
    style_name: Optional[str] = None
    # What the recipe makes; the batch's own ``beverage_type`` is the same
    # value (docs/beverage-types.md).
    beverage_type: str = DEFAULT_BEVERAGE_TYPE
    # How long the batch boils, from its own frozen recipe copy (#425, #451). The
    # planning card and the brew-day boil timer read ``batch.recipe.boil_time``;
    # until #451 they got it from ``equipment.boil_time``, a per-recipe copy
    # that no longer exists. Without this field both fall back to 60 min for
    # every batch, whatever the recipe says.
    boil_time: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


LossStatus = Literal["recorded", "not_recorded", "inconsistent"]


class BrewLossStep(BaseModel):
    """One loss between two brew-day volumes (#457). See ``modules/brew_losses``.

    ``status`` decides which other fields mean anything:

    - ``recorded``: ``loss_l`` (0 or more) and ``loss_pct`` of the first volume;
    - ``not_recorded``: ``missing`` names the volume column(s) not entered;
    - ``inconsistent``: more came out than went in -- ``gain_l`` is how much,
      as a positive number. ``loss_l`` is null: a negative loss is a wrong
      measurement or an unrecorded top-up, never a figure to show.
    """

    key: Literal["mash", "boil", "kettle", "ferment"]
    label: str
    from_volume: str
    to_volume: str
    status: LossStatus
    loss_l: Optional[float] = None
    loss_pct: Optional[float] = None
    gain_l: Optional[float] = None
    missing: List[str] = []
    # The boil step only, and only when its loss is recorded and the recipe
    # has a boil length: evaporation per hour, in litres and as a percentage
    # of the pre-boil volume (the unit ``equipment.evap_rate`` is in).
    rate_l_per_h: Optional[float] = None
    rate_pct_per_h: Optional[float] = None
    # The mash step only, when its loss is recorded and the batch's mashed
    # grain weight is known: litres lost per kg of grain (absorption, mash tun
    # deadspace and spills together), the unit the batch planner uses.
    rate_l_per_kg: Optional[float] = None
    # 0094. The spill recorded at this step and, on the kettle and ferment
    # steps, what stayed behind in the vessel -- each its own measurement,
    # kept even when the step's two volumes are not both recorded.
    spilled_l: Optional[float] = None
    left_l: Optional[float] = None
    # The loss without the spill: what the gear and the process lost, which
    # the rates above and the equipment averages are made from.
    gear_loss_l: Optional[float] = None
    # The loss split into what was measured inside it and the rest, in order.
    # Empty unless the step is recorded; one "rest" part when nothing inside
    # it was measured.
    parts: List["BrewLossPart"] = []


class BrewLossPart(BaseModel):
    """One part of a step's loss (#457, 0094): a leftover, a spill, or the rest.

    ``loss_pct`` is of the step's first volume. A rest the measured parts add
    up to more than is ``inconsistent``, with ``excess_l`` -- never negative.
    """

    key: Literal["kettle_left", "fermenter_left", "spilled", "rest"]
    label: str
    status: LossStatus
    loss_l: Optional[float] = None
    loss_pct: Optional[float] = None
    excess_l: Optional[float] = None


BrewLossStep.model_rebuild()


class WhereItWentPoint(BaseModel):
    volume: Literal["water_in", "pre_boil", "post_boil", "fermenter", "packaged"]
    litres: float
    # The end only: its share of the start.
    pct: Optional[float] = None


class WhereItWentRow(BaseModel):
    """One loss from the first recorded volume to the last. See ``brew_losses.where_it_went``.

    ``key`` is ``<step>.<part>`` for something measured inside a step and
    ``<steps joined by +>.rest`` for the rest of a span. ``merged_over`` names
    the volume columns that were not recorded inside the span, which is why
    its rest covers more than one step.
    """

    key: str
    label: str
    steps: List[str]
    status: LossStatus
    litres: Optional[float] = None
    pct: Optional[float] = None
    gain_l: Optional[float] = None
    excess_l: Optional[float] = None
    merged_over: List[str] = []


class WhereItWent(BaseModel):
    """Every litre between the first recorded volume and the last (#457)."""

    status: LossStatus
    start: Optional[WhereItWentPoint] = None
    end: Optional[WhereItWentPoint] = None
    rows: List[WhereItWentRow] = []


class EfficiencyFigure(BaseModel):
    """A measured efficiency, or why there is none (#457).

    ``implausible_pct`` carries the computed value when it is 0 or less or over
    100 %, which no mash can do -- a wrong OG or volume, shown as such rather
    than as an efficiency.
    """

    status: LossStatus
    pct: Optional[float] = None
    implausible_pct: Optional[float] = None
    missing: List[str] = []
    # Which measurements it came from: ``pre_boil_gravity`` (the mash figure
    # measured in the kettle before the boil, 0094), ``og_post_boil`` or
    # ``og_fermenter``. Null when not recorded.
    basis: Optional[Literal["pre_boil_gravity", "og_post_boil", "og_fermenter"]] = None


class BrewLosses(BaseModel):
    """Where the wort went: derived from the volumes on every read, never stored."""

    steps: List[BrewLossStep]
    boil_minutes: Optional[float] = None
    # Null for a batch of a drink with no mash (a cider), which has neither.
    mash_efficiency: Optional[EfficiencyFigure] = None
    brewhouse_efficiency: Optional[EfficiencyFigure] = None
    # The recipe's own (planned) efficiency, to set the measured one against.
    planned_efficiency_pct: Optional[float] = None
    where_it_went: Optional[WhereItWent] = None


class PlannedOgBasis(BaseModel):
    """What the recipe copy's OG was planned at (#457). See ``modules/brew_losses``.

    ``og`` and ``efficiency_pct`` are the recipe copy's own, unchanged.
    ``kettle_sugar_share`` is the share of the OG's gravity points that kettle
    sugar and extract give (0 for an all-grain bill), which an efficiency does
    not move. The batch planner uses the three to show the OG at the pot's
    measured brewhouse efficiency. Any of them is null when not known.
    """

    og: Optional[float] = None
    efficiency_pct: Optional[float] = None
    kettle_sugar_share: Optional[float] = None


AsBrewedStatus = Literal["measured", "expected", "not_recorded"]


class AsBrewedFigure(BaseModel):
    """One recipe figure, re-worked from what was measured. See ``modules/as_brewed``."""

    key: str
    label: str
    unit: str
    value: Optional[float] = None
    planned: Optional[float] = None
    status: AsBrewedStatus
    note: Optional[str] = None


class AsBrewed(BaseModel):
    """The beer as brewed: derived on every read, never stored."""

    # Which volume the bitterness and colour were scaled by: "post_boil",
    # "fermenter", or null when no volume could be compared.
    basis: Optional[Literal["post_boil", "fermenter"]] = None
    figures: List[AsBrewedFigure]


class FinishingSweetener(BaseModel):
    """One thing that went in at back-sweetening: a batch fermentable row."""

    id: Optional[int] = None
    name: str
    amount: Optional[float] = None
    # Litres for a liquid (juice), kilograms for anything weighed.
    unit: Literal["L", "kg"]
    # False for what the yeast leaves alone (``not_fermentable``).
    fermentable: bool


class Finishing(BaseModel):
    """What was done to a cider after fermentation; derived on every read.

    See ``modules/must.py::finishing_for_batch``. Null for a drink made from
    wort.
    """

    stabilised: bool
    # What the batch's additives with the use "Stabilise" say about sorbate:
    # true, one of them is a sorbate; false, some are listed and none is;
    # null, none are listed (``modules/must.py::sorbate_listed``).
    sorbate: Optional[bool] = None
    stabilised_at: Optional[datetime] = None
    stabilise_wait_until: Optional[datetime] = None
    back_sweetened: bool
    back_sweetened_at: Optional[datetime] = None
    # The gravity just before and just after the sweetener went in, from the
    # batch's latest ``back_sweeten`` step record.
    gravity_before: Optional[float] = None
    gravity_after: Optional[float] = None
    # The record's, else the volume into the fermenter, else the batch size.
    volume_before_l: Optional[float] = None
    # The litres the back-sweetening rows added (a weighed row adds none).
    volume_added_l: float = 0.0
    sweeteners: List[FinishingSweetener] = Field(default_factory=list)
    # What fermentation made, and that thinned by the litres added.
    fermented_abv: Optional[float] = None
    final_abv: Optional[float] = None
    # A fermentable sweetener went in, and the cider was not stabilised or
    # was stabilised without sorbate (``sorbate`` false); the sentence for it.
    refermentation_risk: bool = False
    warning: Optional[str] = None
    # What priming this cider with sugar would do, or null: a stabilised
    # cider does not carbonate, one that can ferment again over-carbonates.
    # The packaging sheet shows it while priming is the carbonation chosen.
    priming_warning: Optional[str] = None


BATCH_BASE_EXAMPLE = {
    "batch_name": "Citrus IPA - March Run",
    "batch_number": 1,
    "batch_size": 20.0,
    "brewer": "Alex Brewer",
    "brew_date": "2024-03-21T08:00:00Z",
    "status": "planning",
}

BATCH_FULL_EXAMPLE = {
    **BATCH_BASE_EXAMPLE,
    "id": 11,
    "recipe_id": 42,
    "created_at": "2024-03-21T08:00:00Z",
    "updated_at": "2024-03-22T10:30:00Z",
    "status": "primary_fermentation",
    "batch_log": {
        "id": 5,
        "log_entry": "Transferred to secondary fermenter.",
        "created_at": "2024-03-22T09:00:00Z",
    },
    "inventory_hops": [
        {
            "id": 7,
            "name": "Cascade",
            "origin": "USA",
            "alpha": 5.5,
            "type": "Aroma",
            "form": "Pellet",
            "beta": 6.0,
            "hsi": 15.0,
            "amount": 28.0,
            "use": "Dry Hop",
            "time": 3,
            "notes": "Added for burst of citrus aroma.",
            "display_amount": "28 g",
            "inventory": "4.5 kg",
            "display_time": "3 days",
            "batch_id": 11,
        }
    ],
    "inventory_fermentables": [
        {
            "id": 34,
            "name": "Pilsner Malt",
            "type": "Grain",
            "amount": 4.5,
            "yield_": 80.0,
            "color": 2,
            "origin": "Germany",
            "supplier": "Weyermann",
            "notes": "Provides crisp malt backbone.",
            "potential": 1.037,
            "inventory": 18.0,
            "display_amount": "4.5 kg",
            "batch_id": 11,
        }
    ],
    "inventory_miscs": [
        {
            "id": 15,
            "name": "Irish Moss",
            "type": "Fining",
            "use": "Boil",
            "amount": 14,
            "time": 10,
            "display_amount": "14 g",
            "display_time": "10 min",
            "batch_id": 11,
        }
    ],
    "inventory_yeasts": [
        {
            "id": 22,
            "name": "SafAle US-05",
            "type": "Ale",
            "form": "Dry",
            "attenuation": 78.0,
            "notes": "Clean American ale yeast.",
            "batch_id": 11,
        }
    ],
}


class BatchBase(WriteModel):
    batch_name: str
    batch_number: int
    batch_size: RequiredNonNegative
    brewer: str
    brew_date: datetime
    status: BatchStatus = BatchStatus.PLANNING
    equipment_id: Optional[int] = None
    mash_profile_id: Optional[int] = None
    water_profile_id: Optional[int] = None
    source_water_profile_id: Optional[int] = None
    target_water_profile_id: Optional[int] = None
    fermentation_profile_id: Optional[int] = None
    yeast_calc_settings: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(
        json_schema_extra={"example": BATCH_BASE_EXAMPLE}
    )


class BatchCreate(BatchBase):
    recipe_id: int

    model_config = ConfigDict(
        json_schema_extra={"example": {**BATCH_BASE_EXAMPLE, "recipe_id": 42}},
    )


class BatchUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset(
        {
            "batch_name", "batch_number", "batch_size", "brewer", "brew_date",
        }
    )

    batch_name: Optional[str] = None
    batch_number: Optional[int] = None
    batch_size: NonNegative = None
    brewer: Optional[str] = None
    brew_date: Optional[datetime] = None
    status: Optional[BatchStatus] = None
    equipment_id: Optional[int] = None
    mash_profile_id: Optional[int] = None
    water_profile_id: Optional[int] = None
    source_water_profile_id: Optional[int] = None
    target_water_profile_id: Optional[int] = None
    fermentation_profile_id: Optional[int] = None
    yeast_calc_settings: Optional[Dict[str, Any]] = None
    brew_day_state: Optional[Dict[str, Any]] = None
    # The batch's general notes (#403, T8). The planning card has had a box for
    # these since it was written and it saved into nothing: this schema had no
    # ``notes`` field, so pydantic dropped the key, the ``setattr`` loop never
    # saw it, the request returned 200 and the box was empty again on the next
    # load. ``0069`` adds the column and ``0070`` fills it from Brewfather.
    #
    # Free text with no length bound, like ``conditioning_notes``: the column
    # is TEXT, and a brewer mid-brew-day should not lose a long note to a limit
    # nobody picked for a reason.
    #
    # Explicit ``null`` is accepted and clears the note, because emptying the
    # box is something a brewer can mean. The box sends null rather than ``""``
    # for exactly that, so NULL stays the one representation of "no note" --
    # the same rule ``0070._as_notes`` applies to the Brewfather import, where
    # one live row's empty string is left NULL rather than stored.
    notes: Optional[str] = None
    # Conditioning (#368 T7c). The four fields the conditioning card
    # edits. This is a plain field PUT rather than a named endpoint like
    # packaging's, because nothing here is coupled to the status: a
    # conditioning record with a gap is just a gap, where a packaging status
    # with no packaging date is a record that cannot be read back (design note
    # 4.3). ``conditioning_start_date`` is still *defaulted* by the status
    # transition, not by this path -- this is only how it is edited afterwards.
    conditioning_start_date: Optional[date] = None
    # Bounded like every other Celsius field in this release's sibling schema
    # (``priming_temp_c``, ``carb_temp_c``). It is the one new float a client
    # can put an arbitrary value in: the conditioning sheet sends a box that
    # holds something non-numeric **as typed** rather than converting it, which
    # is deliberate -- so whatever this schema accepts is all the validation
    # there is. ``allow_inf_nan`` is already off for the whole model; the
    # bounds are what also refuse a finite but impossible -500, and what make a
    # Fahrenheit value typed in by mistake a 422 rather than a stored fact.
    conditioning_temp_c: Optional[float] = Field(
        None,
        ge=MIN_TEMP_C,
        le=MAX_TEMP_C,
        description="Conditioning temperature in degrees Celsius",
    )
    planned_packaging_date: Optional[date] = None
    conditioning_notes: Optional[str] = None
    # The carbonation guide on the conditioning page saves what the brewer is
    # aiming for before the packaging run is recorded: the target and the
    # temperature the kegs are held at. Same columns, bounds and meaning as in
    # ``BatchPackageRequest``, which pre-fills from them and later writes all
    # of its fields together. An explicit null clears the value.
    target_co2_volumes: Optional[float] = Field(
        None,
        gt=0,
        le=6,
        description="Volumes of CO2 aimed for (typically 2.0-2.8)",
    )
    carb_temp_c: Optional[float] = Field(
        None,
        ge=MIN_TEMP_C,
        le=MAX_TEMP_C,
        description="Keg temperature in Celsius while it carbonates",
    )
    # The CO2 already in the beer at packaging (``0098``): the brewer's own
    # figure for where the conditioning page's carbonation estimate starts.
    # An explicit null clears it, and the estimate is used again.
    packaged_co2_volumes: Optional[float] = Field(
        None,
        ge=0,
        le=6,
        description="Volumes of CO2 in the beer when it was kegged or bottled",
    )
    # When the yeast was pitched (``0074``). Defaulted by the status transition
    # into fermenting; this is how the brewer corrects it to the real pitch
    # time (batch 34, 7 Dec 2026: the button at 09:38 UTC, the yeast at about
    # 17:45 UTC). An explicit null clears it, which the plan reads as "not
    # started". A value without a zone is taken as UTC.
    fermentation_started_at: Optional[datetime] = None
    # Complete (#368 T7d). The tasting record the complete card edits.
    # A plain field PUT like conditioning's, for the same reason: nothing here
    # is coupled to the status, so a tasting note with no rating is just a note
    # (design note 4.3). Archiving is the status endpoint's job, not this one's.
    taste_notes: Optional[str] = None
    # Bounded 1..100 rather than 0..100, and that **is** the validation -- the
    # taste sheet sends whatever is in the box rather than clamping it, so this
    # bound is the only thing between a typo and the database. A 0 is a 422:
    # "unrated" has exactly one representation and it is NULL, so accepting 0
    # would create a second one that the card would then have to render as
    # something other than a rating. 101 is a 422 for the obvious reason, and
    # "nan" is refused by ``allow_inf_nan=False`` on the model before the
    # bounds are even consulted.
    #
    # ``int`` rather than ``float``: pydantic refuses 4.5 for an ``int`` field
    # in strict-enough terms that the sheet gets a sentence about it, where a
    # float would have silently rounded a judgement.
    #
    # See ``_taste_rating_is_not_a_flag`` below for the one shape the bounds
    # cannot catch on their own.
    taste_rating: Optional[int] = Field(
        None,
        ge=TASTE_RATING_MIN,
        le=TASTE_RATING_MAX,
        description=(
            "Tasting rating out of 100, as a number. Null means unrated; 0 is "
            "refused, because unrated has exactly one representation; true "
            "and false are refused, because a rating is not a flag."
        ),
    )

    @field_validator("taste_rating", mode="before")
    @classmethod
    def _taste_rating_is_not_a_flag(cls, value):
        """Refuse ``true``/``false`` for the rating with a 422 (found in review).

        ``True`` is an ``int`` in Python, and pydantic's lax mode coerces it,
        so ``{"taste_rating": true}`` was accepted and **stored as a rating of
        1 out of 100** -- inside ``ck_batches_taste_rating``, inside the
        schema's bounds, and indistinguishable on the card from a judgement
        somebody actually made. The bounds cannot catch it: 1 is a legal
        rating.

        This is the same trap ``0068._as_rating`` and ``parse_numeric_value``
        both already guard against, and their docstrings name it -- but the
        write path a client actually reaches did not, which is the one that
        matters. Found in review, measured on the preview: ``true`` returned
        200 and the batch came back rating 1.

        ``mode="before"`` because by the time the ``int`` validator has run,
        ``True`` is already ``1`` and the information needed to refuse it is
        gone.

        **What is deliberately still accepted**, because each is unambiguously
        a number rather than a type confusion, and because the sibling fields
        on this model (``conditioning_temp_c``, ``batch_size``) accept the same
        shapes -- a rule that holds for one field and not its neighbours is how
        two validations drift apart:

        - ``"50"`` -- a numeric string, 50;
        - ``50.0`` -- an integral float, 50. ``4.5`` is still a 422, because
          it has a fractional part and rounding it would invent a judgement.

        Both are pinned in ``test_batch_taste.py`` so that changing either is a
        deliberate act with a failing test in front of it.
        """
        if isinstance(value, bool):
            raise ValueError(
                "taste_rating must be a number out of 100, not true or false. "
                "Leave it out or send null for an unrated batch."
            )
        return value

    # The flavours picked for the tasting: keys of ``Database.flavours``. The
    # shape is checked here; whether a key exists is checked in
    # ``batch_service.update_batch``, which can see what the batch already has.
    # Null or an empty list clears them.
    taste_flavours: Optional[List[FlavourKey]] = Field(
        None,
        max_length=TASTE_FLAVOURS_MAX,
        description=(
            "Keys of the flavours tasted, in the order they were picked. "
            "Null or an empty list clears them."
        ),
    )

    # Brew-day volumes (#457), in litres, edited from the batch page's "Where
    # the wort went" card. A plain field PUT like conditioning's: nothing here
    # is coupled to the status, and a brewer who skips one still gets every
    # loss that does not depend on it.
    #
    # ``gt=0``: no step of a brew day has 0 L in it, and a stored 0 would read
    # as a measurement (the 0 L evaporation the Brewfather import produced).
    # Clearing a box sends null, which is how "not recorded" is stored. The
    # ceiling is the packaged volume's sanity bound on a homebrew vessel.
    # ``packaged_volume_l`` is deliberately not here: it is recorded with the
    # packaging run (``POST /batches/{id}/package``).
    water_in_volume_l: Optional[float] = Field(
        None, gt=0, le=2000,
        description="Strike plus sparge water that went into the mash, in litres",
    )
    pre_boil_volume_l: Optional[float] = Field(
        None, gt=0, le=2000, description="Volume in the kettle before the boil, in litres"
    )
    post_boil_volume_l: Optional[float] = Field(
        None, gt=0, le=2000, description="Volume in the kettle after the boil, in litres"
    )
    fermenter_volume_l: Optional[float] = Field(
        None, gt=0, le=2000, description="Volume that went into the fermenter, in litres"
    )
    # The parts inside the steps (0094), the same bounds. What stayed behind
    # in the kettle after the transfer and in the fermenter after packaging,
    # and a spill with the step it happened at (the mash when not said: the
    # owner's "spills, when taking out the mash basket").
    kettle_left_volume_l: Optional[float] = Field(
        None, gt=0, le=2000,
        description="Left in the kettle after the transfer (trub, hops), in litres",
    )
    fermenter_left_volume_l: Optional[float] = Field(
        None, gt=0, le=2000,
        description="Left in the fermenter after packaging (yeast, sludge), in litres",
    )
    spilled_volume_l: Optional[float] = Field(
        None, gt=0, le=2000, description="Spilled on the day, in litres"
    )
    spilled_step: Optional[Literal["mash", "boil", "kettle", "ferment"]] = None
    # Gravities measured on the day: before the boil (0094), and the OG into
    # the fermenter, which the packaging run also writes -- asked for on the
    # brew day too, because that is when the hydrometer is in the wort.
    # The packaging run's bounds.
    pre_boil_gravity: Optional[float] = Field(
        None, ge=0.98, le=1.25, description="Gravity in the kettle before the boil, e.g. 1.046"
    )
    measured_og: Optional[float] = Field(
        None, ge=0.98, le=1.25, description="Measured original gravity, e.g. 1.054"
    )
    # Convenience: allow updating the associated recipe's style_id from the batch view.
    style_id: Optional[int] = None

    @field_validator("fermentation_started_at")
    @classmethod
    def _pitch_time_is_utc(cls, value):
        """A pitch time without a zone is UTC, never the server's local time.

        The column is ``timestamptz``. A naive value would be read in whatever
        zone the database session happens to use, which is the kind of thing
        that silently moves a cold crash by an hour. The UI always sends an
        ISO string with an offset; this is for every other caller.
        """
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator("status")
    @classmethod
    def _status_is_not_writable_here(cls, value):
        """Refuse ``status`` on ``PUT /batches/{id}`` with a 422 (#399).

        ``update_batch`` applies the payload with a bare ``setattr`` loop, so
        while this field was accepted **any caller could set any status with no
        state-machine check and no history row**. The CHECK constraint still
        blocked garbage strings, but nothing blocked an illegal transition --
        and something used it: the "Package Beer" button made a
        ``fermenting -> packaging`` jump that ``BATCH_STATUS_TRANSITIONS`` does
        not allow, skipping conditioning and leaving no audit row. That is very
        likely why ``batch_workflow_history`` has no ``packaging -> complete``
        row on live.

        The field is kept and rejected rather than deleted so that an old
        cached frontend gets a 422 naming the endpoint it should use, instead
        of a silently ignored key that looks like it worked.

        ``extra="forbid"`` is the broader fix and this model now carries it --
        see the ``model_config`` below. It was deliberately left out of #399
        because the planning page posted two keys this schema did not declare;
        T8 fixed both, so the door could finally be shut.

        ``status: null`` is refused too, not waved through as "no change". It
        is still an attempt to write the field through the wrong door, and it
        used to be worse than ignored: ``exclude_unset`` keeps an explicit null
        in the payload, so the ``setattr`` loop wrote NULL into a
        ``nullable=False`` column and the request came back as an unhandled
        500 from the integrity error.
        """
        raise ValueError(
            "status cannot be set through PUT /batches/{id}. Use "
            "PUT /batches/{id}/status, which validates the transition and "
            "records it in the workflow history."
        )

    # ``extra="forbid"``: an undeclared key is a 422, not a silent drop (#403,
    # T8).
    #
    # Pydantic's default is to ignore what it does not declare, and
    # ``update_batch`` applies the payload with ``model_dump(exclude_unset=True)``
    # -- so a key this model has never heard of is removed before the
    # ``setattr`` loop can see it, and the request answers **200**. Someone
    # types a note, presses save, gets no error, and the next page load shows
    # an empty box. That is the whole of #403, and `notes` was not the only one:
    # the planning page's Batch Information form also sent ``recipe_id``, which
    # went the same way.
    #
    # #399 wanted this and could not have it, because turning those two silent
    # no-ops into 422s would have broken the planning page. T8 fixed both ends
    # -- ``notes`` got a column and a field above, ``recipe_id`` stopped being
    # sent (a batch must not be re-pointed at another recipe; that is how an
    # ``is_batch`` copy is orphaned, which is the other half of this release) --
    # so the door shuts here.
    #
    # The cost is that an old cached frontend sending a key this model drops
    # now gets a refusal instead of a quiet success. That is the trade on
    # purpose: a 422 names the key in its body, so the next field that goes
    # missing is a bug report rather than a mystery. Every current caller is
    # inventoried and pinned in
    # ``tests/test_endpoints/test_batch_notes.py::FRONTEND_KEYS`` -- including
    # the one that does not go through ``useBatches.ts``,
    # ``BrewDayWorkflow.vue``'s debounced ``brew_day_state`` write.
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "batch_name": "Citrus IPA - March Run",
                "batch_number": 2,
                "batch_size": 21.0,
                "brewer": "Alex Brewer",
                "brew_date": "2024-03-28T08:00:00Z",
                "style_id": 123,
            }
        }
    )


class BatchIngredientAmountUpdate(WriteModel):
    """One amount on one of the batch's own ingredient rows (#604).

    ``PATCH /batches/{id}/ingredients/{kind}/{ingredient_id}``: what the
    planning card's malt and hop amount boxes save. The amount and nothing
    else, so a save from the card cannot blank another column or move the row
    to another batch (``PUT /inventory/hops/{id}`` replaces the whole row).
    In the row's own unit: kg for a malt, g for a hop.
    """

    amount: RequiredNonNegative


class BatchScaleRequest(WriteModel):
    """The size to scale a batch to, in litres (#604).

    ``POST /batches/{id}/scale``; see ``batch_service.scale_batch``. Above 0:
    there is no factor to or from an empty batch.
    """

    target_batch_size: float = Field(..., gt=0)


class BatchKeg(BaseModel):
    """A keg of the packaging record, as the batch gives it back."""

    id: int
    position: int
    label: Optional[str] = None
    size_l: float
    volume_l: float

    model_config = ConfigDict(from_attributes=True)


class Batch(BatchBase):
    id: int
    recipe_id: int
    # What the batch makes (docs/beverage-types.md). Response-only: it is
    # taken from the recipe when the batch is created and never changes, so
    # neither ``BatchCreate`` nor ``BatchUpdate`` has a key for it and a
    # request that sends one is a 422 naming it.
    beverage_type: str = DEFAULT_BEVERAGE_TYPE
    created_at: datetime
    updated_at: datetime
    status: BatchStatus
    equipment_id: Optional[int] = None

    # Who brewed this batch (#444). Response-only and server-set; see the note
    # on ``Recipe.owner``. A batch and its ``is_batch`` recipe snapshot always
    # share an owner, including when an admin reassigns one.
    owner_id: Optional[int] = None
    owner: Optional[OwnerRef] = None

    batch_log: Optional[BatchLog] = None
    recipe: Optional[BatchRecipeRef] = None  # Lightweight recipe reference
    inventory_hops: List[InventoryHop]
    inventory_fermentables: List[InventoryFermentable]
    inventory_miscs: List[InventoryMisc]
    inventory_yeasts: List[InventoryYeast]
    ingredient_sourcing: Optional[Dict[str, Any]] = None
    brewfather_data: Optional[Dict[str, Any]] = None
    brew_day_state: Optional[Dict[str, Any]] = None

    # The batch's general notes (#403, T8). Null on 28 of live's 34 batches
    # when ``0070`` ships; the planning box renders that as no notes, never as
    # an empty note. The 6 that are filled come from ``batchNotes``.
    notes: Optional[str] = None

    # Conditioning (#368 T7c). Empty on every live batch when 0066
    # ships -- it adds the columns and backfills nothing -- so all four render
    # as "not recorded", never as 0 or as today's date.
    conditioning_start_date: Optional[date] = None
    conditioning_temp_c: Optional[float] = None
    planned_packaging_date: Optional[date] = None
    conditioning_notes: Optional[str] = None

    # When the yeast was pitched: the anchor of the fermentation plan (0074).
    fermentation_started_at: Optional[datetime] = None

    # Packaging (#399). All nullable: most are empty on the 33
    # imported batches, and every one of them renders as "not recorded" rather
    # than as 0. Written by POST /batches/{id}/package, backfilled from
    # brewfather_data by 0065.
    packaging_date: Optional[date] = None
    package_type: Optional[Literal["keg", "bottles", "both"]] = None
    packaged_volume_l: Optional[float] = None
    measured_og: Optional[float] = None
    measured_fg: Optional[float] = None
    measured_abv: Optional[float] = None
    carbonation_method: Optional[Literal["priming", "forced", "none"]] = None
    target_co2_volumes: Optional[float] = None
    priming_sugar_type: Optional[Literal["table", "corn", "dme", "honey"]] = None
    priming_sugar_g: Optional[float] = None
    priming_temp_c: Optional[float] = None
    carb_pressure_psi: Optional[float] = None
    carb_temp_c: Optional[float] = None
    ready_to_drink_date: Optional[date] = None
    # The kegs it went into, when the record lists them (``0101``); empty for
    # a record that is one total. ``packaged_volume_l`` is their sum for a
    # kegged batch.
    kegs: List[BatchKeg] = Field(default_factory=list)
    # The brewer's own figure for the CO2 in the beer at packaging (``0098``);
    # null means the carbonation estimate works it out.
    packaged_co2_volumes: Optional[float] = None
    # Derived from the inputs above by ``Batches.co2_volumes`` and never
    # stored, so it cannot drift away from what justifies it. Null, not 0,
    # when the record cannot support an answer.
    co2_volumes: Optional[float] = None

    # Brew-day volumes (#457). Null on every batch when ``0082`` ships: it
    # adds the columns and backfills nothing.
    water_in_volume_l: Optional[float] = None
    pre_boil_volume_l: Optional[float] = None
    post_boil_volume_l: Optional[float] = None
    fermenter_volume_l: Optional[float] = None
    # The parts inside the steps and the pre-boil gravity (#457). Null on
    # every batch when ``0094`` ships.
    kettle_left_volume_l: Optional[float] = None
    fermenter_left_volume_l: Optional[float] = None
    spilled_volume_l: Optional[float] = None
    spilled_step: Optional[Literal["mash", "boil", "kettle", "ferment"]] = None
    pre_boil_gravity: Optional[float] = None
    # Derived from the five volumes, the measured OG and the grain bill by
    # ``Batches.brew_losses``; never stored.
    brew_losses: Optional[BrewLosses] = None
    # The recipe's OG, FG, ABV, IBU and colour re-worked from the measured OG
    # and volumes, by ``Batches.as_brewed``; never stored.
    as_brewed: Optional[AsBrewed] = None
    # The recipe copy's OG and efficiency and the kettle sugar's share of the
    # OG, by ``Batches.planned_og_basis``; never stored.
    planned_og_basis: Optional[PlannedOgBasis] = None
    # A cider's after-fermentation steps -- stabilised, back-sweetened, the
    # ABV that leaves -- by ``Batches.finishing``; never stored. Null for a
    # drink made from wort.
    finishing: Optional[Finishing] = None

    # Complete (#368 T7d). Backfilled from ``brewfather_data.notes``
    # by ``0068`` onto 10 batches (notes) and 8 (rating); null on the rest,
    # where the card reads "not recorded". The rating is out of 100 and is
    # never 0 -- see ``ck_batches_taste_rating``.
    taste_notes: Optional[str] = None
    taste_rating: Optional[int] = None
    # Always a list; empty when none were picked. Tolerant on purpose, see
    # ``readable_flavours``: whatever the column holds, the batch is readable.
    taste_flavours: List[str] = Field(default_factory=list)

    @field_validator("taste_flavours", mode="before")
    @classmethod
    def _taste_flavours_are_readable(cls, value):
        return readable_flavours(value)

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True, json_schema_extra={"example": BATCH_FULL_EXAMPLE}
    )
