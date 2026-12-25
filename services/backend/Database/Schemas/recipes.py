# Database/Schemas/recipes_hops.py

from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict
from typing import Any, Dict, List, Literal, Optional
from .hops import RecipeHopBase, RecipeHop
from .fermentables import RecipeFermentableBase, RecipeFermentable
from .miscs import RecipeMiscBase, RecipeMisc
from .yeasts import RecipeYeastBase, RecipeYeast
from .beer_styles import BeerStyle
from .equipment_profiles import EquipmentProfile
from .auth import OwnerRef
from Database.enums import DEFAULT_BEVERAGE_TYPE
from Database.Schemas.strict_input import (
    Gravity,
    NonNegative,
    NonNegativeInt,
    Percentage,
    TemperatureC,
    WriteModel,
)


RECIPE_SAMPLE_HOP = {
    "name": "Cascade",
    "origin": "USA",
    "alpha": 5.5,
    "form": "Pellet",
    "use": "Boil",
    "time": 60,
}

RECIPE_SAMPLE_FERMENTABLE = {
    "name": "Pilsner Malt",
    "type": "Grain",
    "amount": 4.5,
    "yield_": 80.0,
    "color": 2,
}

RECIPE_SAMPLE_MISC = {
    "name": "Irish Moss",
    "type": "Fining",
    "use": "Boil",
    "amount": 14,
    "time": 10,
}

RECIPE_SAMPLE_YEAST = {
    "name": "SafAle US-05",
    "type": "Ale",
    "form": "Dry",
    "attenuation": 78.0,
}

RECIPE_BASE_EXAMPLE = {
    "name": "Citrus IPA",
    "version": 1,
    "type": "All Grain",
    "brewer": "Alex Brewer",
    "batch_size": 20.0,
    "boil_size": 25.0,
    "boil_time": 60,
    "ibu_method": "Tinseth",
    "ibu": 65.0,
    "est_abv": 6.4,
    "notes": "Target a juicy hop profile with balanced bitterness.",
    "display_batch_size": "20 L",
    "display_boil_size": "25 L",
    "hops": [RECIPE_SAMPLE_HOP],
    "fermentables": [RECIPE_SAMPLE_FERMENTABLE],
    "miscs": [RECIPE_SAMPLE_MISC],
    "yeasts": [RECIPE_SAMPLE_YEAST],
}

RECIPE_SCALE_REQUEST_EXAMPLE = {
    "target_batch_size": 40.0,
    "target_boil_size": 50.0,
}

RECIPE_SCALE_RESPONSE_EXAMPLE = {
    "original_batch_size": 20.0,
    "target_batch_size": 40.0,
    "scale_factor": 2.0,
    "scaled_recipe": {
        **RECIPE_BASE_EXAMPLE,
        "id": 42,
        "batch_size": 40.0,
        "boil_size": 50.0,
    },
    "metrics": {"abv": 6.4, "ibu": 65.0, "srm": 8.0, "ebc": 15.8},
}


# What a recipe or a batch makes (docs/beverage-types.md). Spelled out, as the
# packaging request spells out its sets, so the OpenAPI schema lists the
# values; ``tests/test_beverage_types_contract.py`` holds it to
# ``Database.enums.BEVERAGE_TYPES``.
BeverageTypeName = Literal["beer", "cider"]


class RecipeBase(WriteModel):
    name: str
    # What the recipe makes. Left out, a new recipe is a beer. Fixed once the
    # recipe exists: ``PUT /recipes/{id}`` accepts the value the recipe
    # already has (so a client may send back what it read) and answers 409 to
    # any other; ``PATCH`` has no key for it at all. See
    # ``recipe_service.ensure_beverage_type_kept``.
    beverage_type: Optional[BeverageTypeName] = None
    version: Optional[int] = None
    type: Optional[str] = None
    brewer: Optional[str] = None
    asst_brewer: Optional[str] = None
    batch_size: NonNegative = None
    boil_size: NonNegative = None
    boil_time: NonNegativeInt = None
    efficiency: Percentage = None
    notes: Optional[str] = None
    taste_notes: Optional[str] = None
    taste_rating: Optional[int] = None
    og: Gravity = None
    fg: Gravity = None
    fermentation_stages: Optional[int] = None
    primary_age: NonNegativeInt = None
    primary_temp: TemperatureC = None
    secondary_age: NonNegativeInt = None
    secondary_temp: TemperatureC = None
    tertiary_age: NonNegativeInt = None
    age: NonNegativeInt = None
    age_temp: TemperatureC = None
    carbonation_used: Optional[str] = None
    image_url: Optional[str] = None
    est_og: Gravity = None
    est_fg: Gravity = None
    est_color: NonNegative = None
    ibu: Optional[float] = None
    ibu_method: Optional[str] = None
    est_abv: Percentage = None
    abv: Percentage = None
    actual_efficiency: Percentage = None
    calories: NonNegative = None
    style_id: Optional[int] = None
    # Which brewhouse this recipe is written for (#451). Writable, like
    # ``style_id``: it is a choice the brewer makes, not something the server
    # derives. Null means no gear has been picked, which reads as "not set"
    # and never as some default pot.
    equipment_id: Optional[int] = None
    display_batch_size: Optional[str] = None
    display_boil_size: Optional[str] = None
    display_og: Optional[str] = None
    display_fg: Optional[str] = None
    display_primary_temp: Optional[str] = None
    display_secondary_temp: Optional[str] = None
    display_tertiary_temp: Optional[str] = None
    display_age_temp: Optional[str] = None
    # List of objects for each ingredient type
    hops: List[RecipeHopBase] = Field(default_factory=list)
    fermentables: List[RecipeFermentableBase] = Field(default_factory=list)
    miscs: List[RecipeMiscBase] = Field(default_factory=list)
    yeasts: List[RecipeYeastBase] = Field(default_factory=list)

    model_config = ConfigDict(json_schema_extra={"example": RECIPE_BASE_EXAMPLE})


class BrewedBatchRef(BaseModel):
    """The batch a brewed snapshot belongs to: enough to name it and link to it."""

    id: int
    batch_name: Optional[str] = None
    batch_number: Optional[int] = None
    # The batch's status, so the page can say "as planned" before brew day:
    # the snapshot is taken again from the batch's ingredients when the batch
    # moves from planning to brewing, and is frozen from then on (#586).
    status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class MadeFromRef(BaseModel):
    """The recipe a version was made from: enough to name it and link to it."""

    id: int
    name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SharedSource(BaseModel):
    """The published recipe a copy was made from: its credit, and the parts of
    it ``recipes`` has no columns for. Read-only, and tolerant of what an older
    or a newer version stored: a read must never fail on it."""

    slug: Optional[str] = None
    name: Optional[str] = None
    author: Optional[str] = None
    licence: Optional[str] = None
    url: Optional[str] = None
    copied_on: Optional[str] = None
    description: Optional[str] = None
    brewed: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    # The style as published, for when it is not among the installed styles.
    style: Optional[Dict[str, Any]] = None
    based_on: Optional[Dict[str, Any]] = None
    mash: Optional[Dict[str, Any]] = None
    water: Optional[Dict[str, Any]] = None


class Recipe(RecipeBase):
    id: int
    # Always set on a stored recipe (the column is NOT NULL). A plain string
    # here, not the request's ``Literal``: a read must never fail on a value.
    beverage_type: str = DEFAULT_BEVERAGE_TYPE
    is_batch: Optional[bool] = False
    origin_recipe_id: Optional[int] = None
    # For a brewed snapshot (``is_batch``), the batch it was copied for, so the
    # recipe page can say "as brewed in batch X" and link back to it (#552).
    # Response-only. Null for an ordinary recipe, and for a snapshot no batch
    # points at any more.
    brewed_batch: Optional[BrewedBatchRef] = None

    # For a recipe made with "Make it mine", the recipe it was made from.
    # Response-only.
    made_from: Optional[MadeFromRef] = None

    # Who this recipe belongs to (#444). Response-only, and deliberately not
    # on ``RecipeBase``: the owner is set by the server from the signed-in
    # user, so a client that posts ``owner_id`` is ignored rather than obeyed.
    # Changing it goes through ``PATCH /recipes/{id}/owner``, which is
    # admin-only, and nowhere else.
    #
    # Null is normal, not an error: rows written before #444 and anything
    # created with ``AUTH_ENABLED`` off have no owner. The UI reads that as
    # "Unassigned".
    owner_id: Optional[int] = None
    owner: Optional[OwnerRef] = None
    # When the recipe was added to this install and when it was last edited
    # (#318). Response-only: the database stamps both, and neither is on
    # ``RecipeBase`` or ``RecipePatch``, so a client cannot set them. Null is
    # normal -- a recipe from before these columns existed has no recorded
    # creation time unless the migration could date it, and no ``updated_at``
    # until it is next edited. A page must read null as "not recorded", never
    # as the epoch or as today.
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # Set on a recipe copied from the Shared Recipes page: who wrote it, under
    # which licence, and where it is published. Response-only: the credit is
    # not a client's to write or to clear.
    shared_source: Optional[SharedSource] = None
    # Override with full schemas that include IDs
    hops: List[RecipeHop] = Field(default_factory=list)
    fermentables: List[RecipeFermentable] = Field(default_factory=list)
    miscs: List[RecipeMisc] = Field(default_factory=list)
    yeasts: List[RecipeYeast] = Field(default_factory=list)
    style: Optional[BeerStyle] = None
    # The brewhouse itself, resolved, so the recipe page can name it without a
    # second request (#451). Response-only; ``equipment_id`` on ``RecipeBase``
    # is what a client writes. Null when no gear is picked -- the page reads
    # that as "not set", never as a pot nobody chose.
    equipment: Optional[EquipmentProfile] = None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,  # Pydantic v2: renamed from orm_mode
        json_schema_extra={
            "example": {
                **RECIPE_BASE_EXAMPLE,
                "id": 42,
                "is_batch": False,
                "origin_recipe_id": None,
            }
        },
    )


class RecipePatch(WriteModel):
    """Partial-update body for ``PATCH /recipes/{id}``.

    Every field is optional so callers send only the keys they want to change,
    applied with ``model_dump(exclude_unset=True)``. This intentionally omits
    the ingredient collections (hops/fermentables/yeasts/miscs) and the ``style``
    relationship — PATCH only touches scalar recipe metadata and never rewrites
    ingredients — and omits immutable fields (``id``, ``is_batch``,
    ``origin_recipe_id``) so they cannot be altered. Because the body is now a
    typed schema, arbitrary attribute injection (the old raw-``dict`` +
    ``excluded_fields`` hack) is no longer possible.

    ``beverage_type`` is one of those immutable fields: a recipe's type is
    fixed when it is created (docs/beverage-types.md), so a PATCH that names
    it is refused with a 422 like any other key this model does not declare.

    ``extra="forbid"``: an undeclared key is a 422, not a silent drop (#413,
    T9), the same door release 12 shut on ``BatchUpdate`` for #403. Pydantic's
    default is to ignore what it does not declare, and ``patch_recipe`` applies
    the body with ``model_dump(exclude_unset=True)`` -- so a key this model has
    never heard of was removed before the ``setattr`` loop could see it, and the
    request answered **200**. The recipe detail page's edit card sent exactly
    that: a free-text ``style``, dropped on every save, with the box back to the
    old style on the next load.

    Every current caller is inventoried and pinned in
    ``tests/test_endpoints/test_recipe_patch.py::FRONTEND_KEYS``:

    - ``pages/recipes/[id].vue`` ``saveImageUrl`` -> ``image_url``;
    - ``pages/recipes/[id].vue`` ``saveRecipeChanges`` -> ``name``, ``type``,
      ``style_id``, ``batch_size``, ``boil_time``, ``efficiency``, ``notes``;
    - ``pages/recipes/[id]/edit.vue`` ``saveRecipe`` -> ``name``, ``type``,
      ``brewer``, ``batch_size``, ``notes``. It used to send the whole object
      from ``GET /recipes/{id}`` -- ids, ingredient collections, the resolved
      ``style``, timestamps -- all of which pydantic dropped in silence and
      this would now refuse. It sends the **five** boxes it has.

      Five, not four: the first pass at this counted them with a grep for
      ``v-model="recipe.``, which does not match ``v-model.number=``, so Batch
      Size was dropped from the body and silently stopped saving -- this bug,
      reintroduced by its own fix. Caught in review.
      ``recipeEditKeys.spec.ts`` now reads the box list out of the rendered
      page rather than out of a comment.

    ``PUT /recipes/{id}`` (``RecipeBase``) is deliberately left permissive:
    T9 scopes ``extra="forbid"`` to this body.
    """

    name: Optional[str] = None
    version: Optional[int] = None
    type: Optional[str] = None
    brewer: Optional[str] = None
    asst_brewer: Optional[str] = None
    batch_size: NonNegative = None
    boil_size: NonNegative = None
    boil_time: NonNegativeInt = None
    efficiency: Percentage = None
    notes: Optional[str] = None
    taste_notes: Optional[str] = None
    taste_rating: Optional[int] = None
    og: Gravity = None
    fg: Gravity = None
    fermentation_stages: Optional[int] = None
    primary_age: NonNegativeInt = None
    primary_temp: TemperatureC = None
    secondary_age: NonNegativeInt = None
    secondary_temp: TemperatureC = None
    tertiary_age: NonNegativeInt = None
    age: NonNegativeInt = None
    age_temp: TemperatureC = None
    carbonation_used: Optional[str] = None
    image_url: Optional[str] = None
    est_og: Gravity = None
    est_fg: Gravity = None
    est_color: NonNegative = None
    ibu: Optional[float] = None
    ibu_method: Optional[str] = None
    est_abv: Percentage = None
    abv: Percentage = None
    actual_efficiency: Percentage = None
    calories: NonNegative = None
    style_id: Optional[int] = None
    # Declared, because the recipe page offers a brewhouse picker (#451) and
    # `extra="forbid"` means an undeclared key is a 422 rather than a silent
    # drop. That is the whole lesson of #403 note 2: a key nobody declared is
    # gone before the setattr loop runs, and the request still answers 200.
    equipment_id: Optional[int] = None
    display_batch_size: Optional[str] = None
    display_boil_size: Optional[str] = None
    display_og: Optional[str] = None
    display_fg: Optional[str] = None
    display_primary_temp: Optional[str] = None
    display_secondary_temp: Optional[str] = None
    display_tertiary_temp: Optional[str] = None
    display_age_temp: Optional[str] = None

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"notes": "Updated tasting notes", "taste_rating": 4}
        },
    )


class RecipeMetrics(BaseModel):
    abv: Percentage = None
    ibu: Optional[float] = None
    #: Morey colour of the grain bill. ``ebc`` is the same colour on the EBC
    #: scale (``srm * 1.97``, from ``modules.colour``), so no caller has to
    #: convert it again (#427).
    srm: Optional[float] = None
    ebc: Optional[float] = None


class RecipeScaleRequest(WriteModel):
    target_batch_size: float = Field(..., gt=0)
    target_boil_size: Optional[float] = Field(None, gt=0)

    model_config = ConfigDict(
        json_schema_extra={"example": RECIPE_SCALE_REQUEST_EXAMPLE}
    )


class RecipeScaleResponse(BaseModel):
    original_batch_size: float
    target_batch_size: float
    scale_factor: float
    scaled_recipe: Recipe
    metrics: RecipeMetrics

    model_config = ConfigDict(
        json_schema_extra={"example": RECIPE_SCALE_RESPONSE_EXAMPLE}
    )
