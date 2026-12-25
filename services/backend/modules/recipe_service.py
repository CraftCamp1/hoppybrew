"""Recipe domain service layer (issue #4, #305).

The business logic behind ``api/endpoints/recipes.py``, kept out of the HTTP
router so it can be unit-tested directly and reused. The router parses the
request, calls in here, maps the errors below to HTTP and returns (the "thin
routers + service layer" pattern; see ``docs/architecture/service-layer.md``).

Two kinds of function live here:

* **Pure** -- metric calculation, value scaling and the scale preview maths.
  These operate on Pydantic schema objects and plain numbers; they take no
  ``Session`` and perform no I/O.
* **Stateful** -- recipe CRUD, the ingredient rows, stock links, clone,
  delete, scale-apply, versions and BeerXML import/export. These take an
  explicit ``Session`` and import nothing from FastAPI.

A refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with, and the router maps each class to
its status in one table. Every refusal is raised before anything is written.
A failing commit propagates unchanged, for the router to handle as before.
"""

from __future__ import annotations

from logger_config import get_logger
from typing import List, Optional

from sqlalchemy import func, inspect as sa_inspect, or_
from sqlalchemy.orm import Session, joinedload, selectinload

import Database.Models as models
import Database.Schemas as schemas
from Database.enums import DEFAULT_BEVERAGE_TYPE
from Database.Models.stock_ledger import StockItem
from modules.brewing_calculations import calculate_abv, recipe_ibu
from modules.colour import (
    COLOUR_SOURCE_BEERXML,
    COLOUR_SOURCE_COMPUTED,
    COLOUR_SOURCE_ENTERED,
    beerxml_fermentable_colour_unit,
    colour_source_after_edit,
    colour_source_for,
    grist_colour_srm,
    same_colour,
    srm_to_ebc,
    to_stored_malt_colour,
)
from modules.recipe_estimates import ESTIMATE_COLUMNS, estimate_recipe, ibu_gravity
from modules.recipe_ownership import detach_library_rows

logger = get_logger(__name__)

# The calculators in ``modules.brewing_calculations`` take grams, kilograms and
# litres since T12, which is also how recipes persist their amounts (the
# Brewfather convention), so nothing in this module converts units any more.
GRAMS_PER_KILOGRAM = 1000.0


# --------------------------------------------------------------------------
# Domain errors
# --------------------------------------------------------------------------


class RecipeError(Exception):
    """A request the recipe service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class RecipeNotFound(RecipeError):
    def __init__(self):
        super().__init__("Recipe not found")


class DuplicateRecipeName(RecipeError):
    def __init__(self):
        super().__init__("Recipe with this name already exists")


class InvalidIngredientType(RecipeError):
    def __init__(self):
        super().__init__("Invalid ingredient type")


class StockItemNotFound(RecipeError):
    def __init__(self):
        super().__init__("Inventory item not found")


class StockItemCategoryMismatch(RecipeError):
    def __init__(self):
        super().__init__("Inventory item category does not match ingredient type")


class IngredientNotFound(RecipeError):
    """``Ingredient not found`` (stock links) or ``<Label> ingredient not found``."""

    def __init__(self, detail: str = "Ingredient not found"):
        super().__init__(detail)


class RecipeHasBatches(RecipeError):
    """The #314 delete guard: batches still reference the recipe."""


class RecipeNotScalable(RecipeError):
    """The recipe has no usable ``batch_size`` to scale from."""


class BrewedRecipeReadOnly(RecipeError):
    """An ``is_batch`` snapshot's amounts are a record of a brew."""


class NotExportableAsBeerXML(RecipeError):
    """BeerXML describes beer: it has no juice, so only a beer is exported."""

    def __init__(self, beverage_type: str):
        super().__init__(
            f"BeerXML is a beer format, and this is a {beverage_type} recipe: "
            "it cannot be exported as BeerXML."
        )


class BeverageTypeFixed(RecipeError):
    """A recipe's beverage type cannot change once the recipe exists."""

    def __init__(self, current: str, requested: str):
        super().__init__(
            f"This recipe is a {current} recipe, and a recipe's beverage type "
            f"cannot be changed to {requested}. Create a new recipe instead."
        )


class InvalidBeerXML(RecipeError):
    """The uploaded file is not BeerXML, or does not parse."""


class NoRecipeIds(RecipeError):
    def __init__(self):
        super().__init__("No recipe IDs provided")


class NoRecipesFound(RecipeError):
    def __init__(self):
        super().__init__("No recipes found with the provided IDs")


# --------------------------------------------------------------------------
# Metrics and value scaling (pure)
# --------------------------------------------------------------------------


def scale_value(value: Optional[float], scale_factor: float) -> Optional[float]:
    """Scale a numeric value, tolerating ``None``/non-numeric input."""
    if value is None:
        return None
    try:
        return float(value) * scale_factor
    except (TypeError, ValueError):
        return None


def calculate_recipe_metrics(
    recipe: "schemas.Recipe",
    target_batch_size: float,
    boil_volume: Optional[float] = None,
) -> "schemas.RecipeMetrics":
    """Compute ABV, IBU (Tinseth) and colour (Morey, as SRM and EBC) for a recipe.

    Returns a :class:`schemas.RecipeMetrics`; individual metrics stay ``None``
    when the inputs needed to compute them are missing or invalid.

    The IBU is ``brewing_calculations.recipe_ibu``: every addition over the
    batch volume at the OG (the recipe's ``og``, else its ``est_og``:
    ``recipe_estimates.ibu_gravity``), per hop use, the way Brewfather
    computes it (#454).
    ``boil_volume`` no longer enters it -- dividing by the pre-boil volume put
    every boil-only recipe 20-44 % below Brewfather's figure -- and is kept so
    callers need not change.
    """
    metrics = schemas.RecipeMetrics()

    if recipe.og is not None and recipe.fg is not None:
        try:
            metrics.abv = calculate_abv(recipe.og, recipe.fg)
        except ValueError:
            pass

    gravity = ibu_gravity(recipe)
    if gravity is not None and target_batch_size:
        metrics.ibu = recipe_ibu(
            recipe.hops,
            gravity,
            target_batch_size,
            boil_time_min=getattr(recipe, "boil_time", None),
        )

    try:
        batch_volume_l = float(target_batch_size)
    except (TypeError, ValueError):
        batch_volume_l = None
    if batch_volume_l and batch_volume_l > 0:
        # Colour (GitHub #427). Morey takes degrees Lovibond; the stored malt
        # colour is not Lovibond and went in unconverted until now.
        # ``grist_colour_srm`` converts each malt from the unit it is stored
        # in (``colour.STORED_MALT_COLOUR_UNIT``), sums the malt colour units
        # and applies the fit once. Amounts are kilograms and the volume is
        # litres, which is what it takes.
        try:
            metrics.srm = grist_colour_srm(
                (
                    (getattr(fermentable, "amount", None),
                     getattr(fermentable, "color", None))
                    for fermentable in recipe.fermentables
                ),
                batch_volume_l,
            )
        except ValueError:
            pass
        if metrics.srm is not None:
            metrics.ebc = srm_to_ebc(metrics.srm)

    return metrics


def beerxml_hop_kg_to_grams(amount: Optional[float]) -> Optional[float]:
    """Normalize a BeerXML hop AMOUNT (kilograms) to the canonical grams (#113).

    Hops are stored canonically in grams (the Brewfather convention the planner
    and IBU calc use); BeerXML carries hop weight in kg, so convert on import.
    """
    if amount is None:
        return None
    try:
        return float(amount) * GRAMS_PER_KILOGRAM
    except (TypeError, ValueError):
        return amount


# --------------------------------------------------------------------------
# Loading recipes
# --------------------------------------------------------------------------


def with_relationships(query):
    """
    Apply the common joinedload options needed to return full recipe payloads.
    """
    # selectinload (not joinedload) for the 4 ingredient collections: joining
    # them together multiplies rows (hops x fermentables x yeasts x miscs) per
    # recipe — a cartesian explosion on the list endpoint, and it also fights
    # LIMIT/OFFSET pagination (the limit would apply to joined rows). selectinload
    # issues one follow-up query per collection instead — linear, pagination-safe.
    # style stays joinedload (scalar). Mirrors the batch-list fix (#22 / #308).
    return query.options(
        joinedload(models.Recipes.style),
        # Scalar, so joinedload like style: without it the recipe list is one
        # query plus one per distinct owner, and serialising ``owner`` would
        # lazy-load on a row already handed to pydantic (#444).
        joinedload(models.Recipes.owner),
        # "Made from": its name and id only, for the same reason.
        joinedload(models.Recipes.made_from).load_only(
            models.Recipes.id, models.Recipes.name
        ),
        selectinload(models.Recipes.hops),
        selectinload(models.Recipes.fermentables),
        selectinload(models.Recipes.yeasts),
        selectinload(models.Recipes.miscs),
    )


def fetch_recipe(db: Session, recipe_id: int):
    return (
        with_relationships(db.query(models.Recipes))
        .filter(models.Recipes.id == recipe_id)
        .first()
    )


def get_recipe(db: Session, recipe_id: int):
    """The recipe with its ingredients and style loaded, or ``RecipeNotFound``."""
    recipe = fetch_recipe(db, recipe_id)
    if not recipe:
        raise RecipeNotFound()
    return recipe


def get_recipe_row(db: Session, recipe_id: int) -> "models.Recipes":
    """The bare ``recipes`` row (no eager loads), or ``RecipeNotFound``."""
    recipe = db.query(models.Recipes).filter(
        models.Recipes.id == recipe_id).first()
    if not recipe:
        raise RecipeNotFound()
    return recipe


def _user_recipe_filter():
    return (models.Recipes.is_batch.is_(False)) | (
        models.Recipes.is_batch.is_(None)
    )


def _of_beverage_type(query, beverage_type: Optional[str]):
    """``query`` narrowed to one beverage type; unchanged for ``None``."""
    if beverage_type is None:
        return query
    return query.filter(models.Recipes.beverage_type == beverage_type)


def count_user_recipes(db: Session, beverage_type: Optional[str] = None) -> int:
    """How many recipes the list shows: batch working copies are left out."""
    # Count on a clean query (no eager-load joins, which would inflate count).
    return _of_beverage_type(
        db.query(models.Recipes).filter(_user_recipe_filter()), beverage_type
    ).count()


def user_recipe_query(db: Session, beverage_type: Optional[str] = None):
    """The recipe list query, eager-loaded, without batch working copies.

    ``beverage_type`` narrows it to one type (``?beverage_type=`` on the
    list); ``None`` is every recipe.
    """
    return with_relationships(
        _of_beverage_type(
            db.query(models.Recipes).filter(_user_recipe_filter()), beverage_type
        )
    )


# --------------------------------------------------------------------------
# Write guards
# --------------------------------------------------------------------------


def ensure_name_free(db: Session, name, *, renaming: Optional[int] = None) -> None:
    """Refuse ``name`` with ``DuplicateRecipeName`` if another recipe has it (#545).

    The rule ``POST /recipes`` has always applied, now shared by every path
    that writes a name: an exact, case-sensitive match against **every** row
    in ``recipes`` -- brewed snapshots included, whoever owns them. There is
    no database constraint behind it on purpose: a brewed snapshot carries its
    recipe's name by design, and live already holds a few ordinary recipes that
    share a name, so a unique index could not be created without rewriting
    history. Two creates racing each other can therefore both pass; that is
    accepted.

    ``renaming`` is the id of a recipe being renamed. It does not collide with
    itself, nor with its own brewed snapshots (``origin_recipe_id`` = it):
    those took its name when it was brewed, so renaming a recipe and then
    renaming it back must not be refused by its own history.
    """
    query = db.query(models.Recipes.id).filter(models.Recipes.name == name)
    if renaming is not None:
        query = query.filter(
            models.Recipes.id != renaming,
            or_(
                models.Recipes.origin_recipe_id.is_(None),
                models.Recipes.origin_recipe_id != renaming,
            ),
        )
    if query.first():
        raise DuplicateRecipeName()


def ensure_not_brewed(recipe: "models.Recipes") -> None:
    """Refuse to edit a brewed snapshot (``is_batch``) with ``BrewedRecipeReadOnly``.

    The rule scale/apply has applied since #452, extended to the other routes
    that rewrite a recipe -- PUT, PATCH, the ingredient routes and the stock
    links (#545). An ``is_batch`` row is the copy a batch was brewed from: the
    batch pages read it and never write it, so changing it would only change
    what the app says was brewed.
    """
    if recipe.is_batch:
        raise BrewedRecipeReadOnly(
            "This is the recipe a batch was brewed from, so it is a record "
            "of that brew and cannot be changed. Edit the recipe it came "
            "from instead."
        )


def ensure_beverage_type_kept(
    recipe: "models.Recipes", requested: Optional[str]
) -> None:
    """Refuse a request that would change the recipe's beverage type.

    The type is fixed when the recipe is created (docs/beverage-types.md):
    the ingredient rows, the estimates and the steps a batch shows only mean
    something for the drink they were entered for, and a batch's own type is
    a copy of its recipe's. One rule, whether or not the recipe has batches,
    so there is no state in which the answer changes.

    ``None`` (the key left out) and the value the recipe already has are both
    fine: a client that sends back the recipe it read is not asking for a
    change.
    """
    if requested is None or requested == recipe.beverage_type:
        return
    raise BeverageTypeFixed(recipe.beverage_type, requested)


def ensure_owner_settable(recipe: "models.Recipes") -> None:
    """Refuse ``PATCH /recipes/{id}/owner`` on a brewed snapshot (#552).

    A snapshot's owner is its batch's: ``PATCH /batches/{id}/owner`` moves the
    two together (``batch_service.set_owner``), and ``create_batch`` gives the
    copy the batch creator's id. Setting it here would split one brew across
    two owners, so the refusal says where the owner is changed instead.
    """
    if recipe.is_batch:
        raise BrewedRecipeReadOnly(
            "This is the recipe a batch was brewed from, and its owner is "
            "the batch's. Change the batch's owner instead; this copy moves "
            "with it."
        )


# --------------------------------------------------------------------------
# Recipe-ingredient rows
# --------------------------------------------------------------------------


# Recipe-ingredient child collections. Each entry maps the RecipeBase attribute
# (also the URL segment used by the per-ingredient CRUD routes) to its ORM model,
# the item schema used for individual add/update, and a human-readable label.
# Consolidating the four ingredient types here removes the 12 near-identical CRUD
# handlers and the duplicated 4-way add/replace blocks in create/update (#234).
RECIPE_INGREDIENTS = {
    "hops": (models.RecipeHop, schemas.RecipeHopBase, "Hop"),
    "fermentables": (
        models.RecipeFermentable,
        schemas.RecipeFermentableBase,
        "Fermentable",
    ),
    "miscs": (models.RecipeMisc, schemas.RecipeMiscBase, "Misc"),
    "yeasts": (models.RecipeYeast, schemas.RecipeYeastBase, "Yeast"),
}

# The singular ``ingredient_type`` the stock-link routes take, to its model.
# The link and unlink handlers each held a copy of this mapping.
LINKABLE_INGREDIENTS = {
    "fermentable": models.RecipeFermentable,
    "hop": models.RecipeHop,
    "yeast": models.RecipeYeast,
    "misc": models.RecipeMisc,
}


def _name_key(name) -> str:
    return (name or "").strip().lower()


def _kept_colour_source(existing, name, colour):
    """The marker a replaced fermentable keeps: its old row's, same name and colour.

    ``PUT /recipes/{id}`` deletes and re-creates every ingredient row, so this
    is how a colour the save did not change keeps saying where it came from
    (#558) -- a pre-#557 number stays unmarked rather than passing for one
    entered in SRM. A colour no old row of that name had was entered; old rows
    of that name and colour that disagree give none.
    """
    if colour is None:
        return None
    sources = {
        row.color_source
        for row in existing
        if _name_key(row.name) == _name_key(name) and same_colour(row.color, colour)
    }
    if not sources:
        return COLOUR_SOURCE_ENTERED
    return sources.pop() if len(sources) == 1 else None


def replace_recipe_ingredients(db, recipe_id, recipe, *, delete_existing):
    """(Re)create a recipe's child ingredient rows from the payload.

    Shared by ``create_recipe`` (``delete_existing=False``) and ``update_recipe``
    (``delete_existing=True``) so the add/replace logic lives in one place.
    A fermentable's ``color_source`` is the server's (#558): ``entered`` for a
    new colour, the old row's for one the save left as it was.
    """
    for attr, (model_cls, _schema, _label) in RECIPE_INGREDIENTS.items():
        existing = []
        if delete_existing:
            if attr == "fermentables":
                existing = (
                    db.query(model_cls).filter(model_cls.recipe_id == recipe_id).all()
                )
            db.query(model_cls).filter(model_cls.recipe_id == recipe_id).delete()
        for item in getattr(recipe, attr):
            values = item.model_dump()
            if attr == "fermentables":
                values["color_source"] = _kept_colour_source(
                    existing, values.get("name"), values.get("color")
                )
            db.add(model_cls(**values, recipe_id=recipe_id))


def touch_recipe(db: Session, recipe_id: int) -> None:
    """Stamp ``recipes.updated_at`` for an edit that did not change the recipe row.

    ``updated_at`` has ``onupdate=now()``, which fires when the ORM writes an
    UPDATE to ``recipes``. Adding a hop, changing a fermentable's amount or
    removing a yeast writes to the ingredient tables only, so without this a
    recipe whose whole grain bill was rewritten would still say it was last
    edited whenever its *name* last changed (#318).

    Does not commit: the caller's commit carries it, so the stamp and the
    change it describes cannot come apart.
    """
    db.query(models.Recipes).filter(models.Recipes.id == recipe_id).update(
        {models.Recipes.updated_at: func.now()}, synchronize_session=False
    )


# The columns of an ingredient row that the recipe's stored figures are
# computed from: a hop's for the IBU, a malt's for the colour and the
# estimated OG (``modules.recipe_estimates``), a yeast's for the estimated FG.
# The hop and colour sets are the ones ``batch_service`` reads when a brewed
# snapshot follows its batch (#604).
METRIC_INPUTS = {
    "hops": frozenset({"amount", "alpha", "use", "time", "form"}),
    "fermentables": frozenset(
        {"amount", "color", "potential", "yield_", "type", "add_after_boil"}
    ),
    "yeasts": frozenset({"attenuation"}),
}

# The recipe columns the estimates are worked out from: a change to any of them
# through ``PUT``/``PATCH /recipes/{id}`` recomputes them, as an ingredient
# change does. ``og`` and ``fg`` are inputs, never outputs: the estimated FG
# and ABV follow the OG and FG the recipe is shown with.
ESTIMATE_INPUT_COLUMNS = frozenset({"batch_size", "efficiency", "equipment_id", "og", "fg"})


def _batch_size(recipe) -> float:
    try:
        return float(recipe.batch_size or 0)
    except (TypeError, ValueError):
        return 0.0


def _has_beer_figures(recipe) -> bool:
    """Whether the recipe has an IBU and a colour to keep up to date.

    Both are beer figures, worked out from hops and malt. A cider has
    neither (docs/beverage-types.md): its OG, FG and ABV are estimated and
    nothing else.
    """
    return (
        getattr(recipe, "beverage_type", None) or DEFAULT_BEVERAGE_TYPE
    ) == DEFAULT_BEVERAGE_TYPE


def refresh_estimates(recipe: "models.Recipes") -> None:
    """Write the estimated OG, FG and ABV (``modules.recipe_estimates``).

    All three are replaced together; a figure that can no longer be worked out
    is cleared rather than kept, because it described inputs the recipe no
    longer has. No marker column says they were computed (that would take a
    migration): the ``est_*`` columns are the estimates. ``og``, ``fg`` and
    ``abv`` -- the brewer's own or the import's figures -- are never written
    here.
    """
    estimates = estimate_recipe(recipe)
    recipe.est_og = estimates.og
    recipe.est_fg = estimates.fg
    recipe.est_abv = estimates.abv


def _refresh_ibu(recipe: "models.Recipes", batch_size: float) -> None:
    """Recompute the stored IBU at the recipe's OG, else its estimated OG.

    With no gravity at all the IBU is cleared: a figure worked out at an
    estimate that is gone described a grain bill the recipe no longer has.
    """
    if ibu_gravity(recipe) is None:
        recipe.ibu = None
        return
    recipe.ibu = calculate_recipe_metrics(recipe, batch_size, recipe.boil_size).ibu


def compute_figures(db: Session, recipe: "models.Recipes") -> None:
    """Work out every figure of a recipe that has just been written.

    What the single-ingredient routes keep up to date one change at a time
    (:func:`refresh_ingredient_metrics`), done once over the whole recipe: the
    estimated OG, FG and ABV, and for a beer the IBU and the colour. Flushes;
    does not commit.
    """
    db.flush()
    db.expire(recipe, ["hops", "fermentables", "yeasts"])
    refresh_estimates(recipe)
    batch_size = _batch_size(recipe)
    if batch_size <= 0 or not _has_beer_figures(recipe):
        return
    _refresh_ibu(recipe, batch_size)
    recipe.est_color = calculate_recipe_metrics(recipe, batch_size, recipe.boil_size).srm
    recipe.est_color_source = (
        COLOUR_SOURCE_COMPUTED if recipe.est_color is not None else None
    )


def refresh_ingredient_metrics(
    db: Session, recipe: "models.Recipes", segment: str
) -> None:
    """Recompute the figures a hop, malt or yeast change has made stale.

    Called by the single-ingredient routes, which are how the recipe page adds,
    edits and removes ingredients. The figures come from
    :func:`calculate_recipe_metrics` (the code the scaling preview and the
    brewed snapshot use) and ``modules.recipe_estimates``, so there is one
    definition of each.

    - **Fermentables and yeasts** set ``est_og``, ``est_fg`` and ``est_abv``
      when the recipe has a batch size: :func:`refresh_estimates`.
    - **Fermentables** also set ``est_color`` (SRM, marked ``computed``).
    - **Hops** set ``ibu``, at the recipe's ``og`` or, without one, at the
      estimated OG -- so hops get an IBU as soon as there are malts. A malt or
      yeast change recomputes the IBU too when it moved the gravity the IBU is
      worked out at (a recipe without an ``og``).

    When the change leaves nothing to compute from -- the last bittering hop or
    the last malt removed -- the figure is cleared rather than kept: it
    described ingredients the recipe no longer has.

    Misc changes enter no figure. ``og``, ``fg`` and ``abv`` are the brewer's
    own figures and are never touched here.

    Flushes, so the change is in the collection it reads; does not commit.
    """
    if segment not in METRIC_INPUTS:
        return
    db.flush()
    db.expire(recipe, [segment])
    batch_size = _batch_size(recipe)
    if batch_size <= 0:
        return

    gravity_before = ibu_gravity(recipe)
    if segment in ("fermentables", "yeasts"):
        refresh_estimates(recipe)
    if not _has_beer_figures(recipe):
        return
    if segment == "hops":
        if ibu_gravity(recipe) is not None:
            _refresh_ibu(recipe, batch_size)
    elif ibu_gravity(recipe) != gravity_before and recipe.hops:
        _refresh_ibu(recipe, batch_size)

    if segment == "fermentables":
        metrics = calculate_recipe_metrics(recipe, batch_size, recipe.boil_size)
        recipe.est_color = metrics.srm
        recipe.est_color_source = (
            COLOUR_SOURCE_COMPUTED if metrics.srm is not None else None
        )


def refresh_after_column_change(
    db: Session, db_recipe: "models.Recipes", before: dict, changes: dict
) -> None:
    """Recompute what a ``PUT``/``PATCH`` of the recipe's own columns made stale.

    ``before`` holds :data:`ESTIMATE_INPUT_COLUMNS` as they were. A change to
    the batch size, efficiency or equipment re-estimates OG, FG and ABV; a new
    ``og`` or ``fg`` re-works the FG and ABV that follow them. The IBU follows
    when the volume or the gravity it is worked out at moved, and the colour
    when the volume did. A request that writes ``est_og``, ``est_fg`` or
    ``est_abv`` itself is taken at its word: nothing is re-estimated over it.
    Only real changes count, so a form that sends a value back unchanged
    leaves an imported recipe's figures alone.
    """
    changed = {
        column
        for column in ESTIMATE_INPUT_COLUMNS
        if column in changes and before.get(column) != getattr(db_recipe, column)
    }
    if not changed:
        return
    batch_size = _batch_size(db_recipe)
    if batch_size <= 0:
        return
    if "equipment_id" in changed:
        # The relationship still holds the old pot until it is re-read.
        db.flush()
        db.expire(db_recipe, ["equipment"])
    gravity_before = before.get("_ibu_gravity")
    if not any(column in changes for column in ESTIMATE_COLUMNS):
        refresh_estimates(db_recipe)
    if not _has_beer_figures(db_recipe):
        return
    if db_recipe.hops and (
        "batch_size" in changed or ibu_gravity(db_recipe) != gravity_before
    ):
        _refresh_ibu(db_recipe, batch_size)
    if "batch_size" in changed and db_recipe.fermentables:
        metrics = calculate_recipe_metrics(db_recipe, batch_size, db_recipe.boil_size)
        db_recipe.est_color = metrics.srm
        db_recipe.est_color_source = (
            COLOUR_SOURCE_COMPUTED if metrics.srm is not None else None
        )


def _estimate_inputs(db_recipe: "models.Recipes") -> dict:
    """The recipe's estimate inputs before a write, for :func:`refresh_after_column_change`."""
    values = {column: getattr(db_recipe, column) for column in ESTIMATE_INPUT_COLUMNS}
    values["_ibu_gravity"] = ibu_gravity(db_recipe)
    return values


def add_ingredient(db: Session, segment: str, recipe_id: int, ingredient):
    """Add one ingredient row of type ``segment`` (``hops``, ...); commit."""
    model_cls, _schema, _label = RECIPE_INGREDIENTS[segment]
    recipe = get_recipe_row(db, recipe_id)
    ensure_not_brewed(recipe)

    values = ingredient.model_dump()
    if segment == "fermentables":
        values["color_source"] = colour_source_for(
            values.get("color"), COLOUR_SOURCE_ENTERED
        )
    db_row = model_cls(**values, recipe_id=recipe_id)
    db.add(db_row)
    refresh_ingredient_metrics(db, recipe, segment)
    touch_recipe(db, recipe_id)
    db.commit()
    db.refresh(db_row)
    return db_row


def _get_ingredient_row(db: Session, segment: str, recipe_id: int, ingredient_id: int):
    model_cls, _schema, label = RECIPE_INGREDIENTS[segment]
    db_row = (
        db.query(model_cls)
        .filter(
            model_cls.id == ingredient_id,
            model_cls.recipe_id == recipe_id,
        )
        .first()
    )
    if not db_row:
        raise IngredientNotFound(f"{label} ingredient not found")
    return db_row


def update_ingredient(
    db: Session, segment: str, recipe_id: int, ingredient_id: int, ingredient
):
    """Overwrite one ingredient row with the payload; commit."""
    db_row = _get_ingredient_row(db, segment, recipe_id, ingredient_id)
    recipe = get_recipe_row(db, recipe_id)
    ensure_not_brewed(recipe)

    values = ingredient.model_dump()
    if segment == "fermentables" and "color" in values:
        values["color_source"] = colour_source_after_edit(
            db_row.color, db_row.color_source, values["color"]
        )
    inputs = METRIC_INPUTS.get(segment, frozenset())
    before = {column: getattr(db_row, column) for column in inputs}
    for key, value in values.items():
        setattr(db_row, key, value)

    # A renamed hop, or a note added to a malt, is no reason to replace the
    # stored IBU or colour -- an imported recipe would lose its figure.
    if any(before[column] != getattr(db_row, column) for column in inputs):
        refresh_ingredient_metrics(db, recipe, segment)
    touch_recipe(db, recipe_id)
    db.commit()
    db.refresh(db_row)
    return db_row


def delete_ingredient(
    db: Session, segment: str, recipe_id: int, ingredient_id: int
) -> None:
    """Delete one ingredient row; commit."""
    db_row = _get_ingredient_row(db, segment, recipe_id, ingredient_id)
    recipe = get_recipe_row(db, recipe_id)
    ensure_not_brewed(recipe)

    db.delete(db_row)
    refresh_ingredient_metrics(db, recipe, segment)
    touch_recipe(db, recipe_id)
    db.commit()


# Link recipe ingredients to ingredient-library entries (persisted)


def _linkable_row(db: Session, recipe_id: int, ingredient_type: str, ingredient_id: int):
    model_cls = LINKABLE_INGREDIENTS[ingredient_type]
    row = (
        db.query(model_cls)
        .filter(model_cls.id == ingredient_id, model_cls.recipe_id == recipe_id)
        .first()
    )
    if not row:
        raise IngredientNotFound()
    return row


def link_ingredient(
    db: Session,
    recipe_id: int,
    ingredient_type: str,
    ingredient_id: int,
    stock_item_id: int,
) -> None:
    """Point one recipe ingredient at a stock item of the same category; commit."""
    if ingredient_type not in LINKABLE_INGREDIENTS:
        raise InvalidIngredientType()

    stock_item = db.query(StockItem).filter(StockItem.id == stock_item_id).first()
    if not stock_item:
        raise StockItemNotFound()
    if (stock_item.category or "").lower().strip() != ingredient_type:
        raise StockItemCategoryMismatch()

    row = _linkable_row(db, recipe_id, ingredient_type, ingredient_id)
    ensure_not_brewed(get_recipe_row(db, recipe_id))

    row.stock_item_id = stock_item_id
    touch_recipe(db, recipe_id)
    db.commit()


def unlink_ingredient(
    db: Session, recipe_id: int, ingredient_type: str, ingredient_id: int
) -> None:
    """Clear one recipe ingredient's stock item link; commit."""
    if ingredient_type not in LINKABLE_INGREDIENTS:
        raise InvalidIngredientType()

    row = _linkable_row(db, recipe_id, ingredient_type, ingredient_id)
    ensure_not_brewed(get_recipe_row(db, recipe_id))

    row.stock_item_id = None
    touch_recipe(db, recipe_id)
    db.commit()


# --------------------------------------------------------------------------
# Create, update, patch, owner, delete
# --------------------------------------------------------------------------


def create_recipe(
    db: Session,
    recipe: "schemas.RecipeBase",
    owner_id: Optional[int],
    *,
    shared_source: Optional[dict] = None,
    computed: bool = False,
    made_from_id: Optional[int] = None,
):
    """Create a recipe and its ingredient rows, owned by ``owner_id``.

    ``shared_source`` is the credit of a copy from the Shared Recipes page and
    ``computed`` asks for every figure to be worked out from the ingredients
    (:func:`compute_figures`) in the same transaction; both are for
    ``modules/shared_recipes.py`` and neither can come from a request body.
    ``made_from_id`` is the recipe this one is a version of, for an AI's change
    that was saved as a new recipe.

    ``owner_id`` is taken from the token by the router and never from the body
    -- it is not on ``RecipeBase`` (#444). Returns the recipe, eager-loaded.

    One transaction (#545): the recipe row is flushed, not committed, so it
    has an id for its ingredient rows, and a single commit writes both. Until
    #545 the recipe was committed first, so an ingredient write that failed
    left a recipe with no ingredients behind -- and the retry was refused
    because that half-made recipe now held the name.
    """
    ensure_name_free(db, recipe.name)
    # Exclude the related fields when creating the Recipes instance
    db_recipe = models.Recipes(
        **recipe.model_dump(
            exclude={
                "hops", "fermentables", "yeasts", "miscs", "style", "beverage_type",
            }
        ),
        # A recipe posted without a type is a beer. Passed apart from the
        # dump: an explicit ``None`` would be written as NULL instead of
        # leaving the column to its default.
        beverage_type=recipe.beverage_type or DEFAULT_BEVERAGE_TYPE,
        owner_id=owner_id,
        est_color_source=colour_source_for(recipe.est_color, COLOUR_SOURCE_ENTERED),
        shared_source=shared_source,
        made_from_recipe_id=made_from_id,
    )
    try:
        db.add(db_recipe)
        db.flush()  # assigns db_recipe.id for the ingredient rows
        # Persist the child ingredient rows via the shared helper (#234).
        replace_recipe_ingredients(db, db_recipe.id, recipe, delete_existing=False)
        if computed:
            compute_figures(db, db_recipe)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return fetch_recipe(db, db_recipe.id)


def _mark_est_color(db_recipe: "models.Recipes", changes: dict) -> None:
    """Say who wrote ``est_color`` when ``changes`` writes it (#558).

    Before the changes are applied: an unchanged colour keeps its marker.
    """
    if "est_color" in changes:
        db_recipe.est_color_source = colour_source_after_edit(
            db_recipe.est_color, db_recipe.est_color_source, changes["est_color"]
        )


def update_recipe(db: Session, recipe_id: int, recipe: "schemas.RecipeBase"):
    """Replace a recipe's columns and its ingredient rows; commit.

    Refused for a brewed snapshot, and for a new name another recipe already
    has (#545). Keeping the current name is always allowed, so a recipe that
    already shares its name with another can still be edited.
    """
    db_recipe = get_recipe_row(db, recipe_id)
    ensure_not_brewed(db_recipe)
    ensure_beverage_type_kept(db_recipe, recipe.beverage_type)
    if recipe.name != db_recipe.name:
        ensure_name_free(db, recipe.name, renaming=recipe_id)
    # Update the recipe

    # ``beverage_type`` is never written here: it is the value the recipe
    # already has, or it was left out (see ``ensure_beverage_type_kept``).
    changes = recipe.model_dump(
        exclude={"hops", "fermentables", "yeasts", "miscs", "style", "beverage_type"}
    )
    _mark_est_color(db_recipe, changes)
    before = _estimate_inputs(db_recipe)
    for key, value in changes.items():
        setattr(db_recipe, key, value)
    # Replace the child ingredient rows via the shared helper (#234).
    replace_recipe_ingredients(db, recipe_id, recipe, delete_existing=True)
    db.flush()
    db.expire(db_recipe, ["hops", "fermentables", "yeasts"])
    refresh_after_column_change(db, db_recipe, before, changes)
    # A PUT replaces the ingredient rows even when no recipe column changed.
    touch_recipe(db, recipe_id)
    db.commit()
    return fetch_recipe(db, recipe_id)


def patch_recipe(db: Session, recipe_id: int, recipe_update: "schemas.RecipePatch"):
    """Write only the fields the caller sent; ingredients untouched; commit.

    Refused for a brewed snapshot, and for a rename onto a name another recipe
    already has (#545), by the same rule as ``update_recipe``.
    """
    db_recipe = get_recipe_row(db, recipe_id)
    ensure_not_brewed(db_recipe)
    changes = recipe_update.model_dump(exclude_unset=True)
    new_name = changes.get("name")
    if new_name is not None and new_name != db_recipe.name:
        ensure_name_free(db, new_name, renaming=recipe_id)

    # Update only the fields the caller actually sent.
    _mark_est_color(db_recipe, changes)
    before = _estimate_inputs(db_recipe)
    for key, value in changes.items():
        setattr(db_recipe, key, value)
    refresh_after_column_change(db, db_recipe, before, changes)

    db.commit()
    return fetch_recipe(db, recipe_id)


def set_owner(db: Session, recipe: "models.Recipes", owner_id: Optional[int]) -> None:
    """Give ``recipe`` to ``owner_id`` (already resolved by the caller); commit."""
    recipe.owner_id = owner_id
    db.commit()


def delete_recipe(db: Session, recipe_id: int) -> List[str]:
    """Delete a recipe and its ingredient rows, keeping its library rows; commit.

    Refused with ``RecipeHasBatches`` while any batch references the recipe or
    a brewed snapshot of it (#314). See the route's docstring for why the
    equipment, water, style and guideline rows are detached, not deleted.

    Returns the ``file_path`` of every attachment the delete took with it
    (#545). The attachment rows go with the recipe through their
    ``delete-orphan`` cascade, but their files are on disk, which this module
    does not touch: the caller removes them once this has committed.
    """
    db_recipe = get_recipe_row(db, recipe_id)

    # Guard against destroying brew history (#314). A recipe's batches live on
    # its brewed snapshots (is_batch=True, origin_recipe_id=this recipe), so a
    # naive delete cascades origin -> snapshots -> every batch, log and
    # fermentation reading. Block while any batch references this recipe or a
    # snapshot derived from it; the user must delete those batches first.
    snapshot_ids = [
        r.id for r in db.query(models.Recipes.id)
        .filter(models.Recipes.origin_recipe_id == recipe_id).all()
    ]
    batch_count = db.query(models.Batches).filter(
        models.Batches.recipe_id.in_([recipe_id] + snapshot_ids)
    ).count()
    if batch_count:
        raise RecipeHasBatches(
            f"Cannot delete this recipe: {batch_count} batch(es) reference "
            "it or its brewed snapshots. Deleting it would erase that brew "
            "history — delete those batches first if you really intend to."
        )

    # The one shared rule for "what a recipe really owns", so this path and
    # delete_batch's cannot drift apart.
    detach_library_rows(db, db_recipe)

    db.query(models.RecipeHop).filter(
        models.RecipeHop.recipe_id == recipe_id).delete()
    db.query(models.RecipeFermentable).filter(
        models.RecipeFermentable.recipe_id == recipe_id
    ).delete()
    db.query(models.RecipeMisc).filter(
        models.RecipeMisc.recipe_id == recipe_id
    ).delete()
    db.query(models.RecipeYeast).filter(
        models.RecipeYeast.recipe_id == recipe_id
    ).delete()
    attachment_paths = [
        path
        for (path,) in db.query(models.RecipeAttachment.file_path)
        .filter(models.RecipeAttachment.recipe_id == recipe_id)
        .all()
        if path
    ]
    db.delete(db_recipe)
    db.commit()
    return attachment_paths


# --------------------------------------------------------------------------
# Clone
# --------------------------------------------------------------------------


# Columns the clone does not take from the original. Everything else on
# ``recipes`` is copied by reading the mapper rather than by listing names, so
# a column added later is copied by default -- which is the right default for
# "make me a copy of this recipe", and avoids the quiet drift ``create_batch``'s
# 40-line hand-written copy already has (it silently drops ``style_id`` and
# ``image_url``).
CLONE_SKIPPED_RECIPE_COLUMNS = frozenset({
    "id",                # a new row
    "name",              # "<name> (copy)"
    "is_batch",          # a recipe, never a batch working copy
    "origin_recipe_id",  # see clone_recipe's docstring
    # A copy is not "my version of" anything until the brewer makes it one.
    "made_from_recipe_id",
    # The clone belongs to whoever cloned it, not to whoever owned the
    # original (#444). This has to be skipped explicitly: ``column_values``
    # copies every mapped column it is not told to leave out, so a new column
    # is inherited by default -- which would hand A's recipe to A even when B
    # pressed Clone, with nothing in the response to show it had happened.
    "owner_id",
    # A copy made today was made today (#318). Copied, these two would give
    # the clone the original's creation time and last-edit time; left out, the
    # database stamps both. Skipped for the same reason as ``owner_id`` --
    # ``column_values`` copies whatever it is not told to leave.
    "created_at",
    "updated_at",
})

# Same idea for the four ingredient tables: everything but the identity and the
# parent. ``stock_item_id`` is deliberately *not* skipped -- a link to a stock
# item is part of how the brewer set the recipe up, and the stock item is a
# shared library row that the copy only points at.
CLONE_SKIPPED_INGREDIENT_COLUMNS = frozenset({"id", "recipe_id"})


def column_values(row, skip: frozenset) -> dict:
    """Every mapped column of ``row`` except ``skip``, as a kwargs dict."""
    return {
        attr.key: getattr(row, attr.key)
        for attr in sa_inspect(type(row)).column_attrs
        if attr.key not in skip
    }


def free_clone_name(db: Session, base: str) -> str:
    """``"<base> (copy)"``, then ``(copy 2)``, ``(copy 3)``, ...

    ``create_recipe`` refuses a duplicate name with a 400, so handing every
    copy the same name would make "clone this again" fail with an error the
    brewer cannot do anything about. The suffix is bounded by the number of
    existing copies, so the loop terminates.
    """
    candidate = f"{base} (copy)"
    attempt = 1
    while (
        db.query(models.Recipes.id)
        .filter(models.Recipes.name == candidate)
        .first()
    ):
        attempt += 1
        candidate = f"{base} (copy {attempt})"
    return candidate


def clone_recipe(db: Session, recipe_id: int, owner_id: Optional[int]):
    """Stage a copy of a recipe and its ingredient rows. **Does not commit.**

    Returns ``(clone, copied)``: the flushed new row and how many ingredient
    rows were added to it. The caller commits, so the copy and its
    ingredients go in one transaction (#411) and a failing commit is handled
    where it always was. The route's docstring says what the copy takes and
    what it must not.
    """
    original = get_recipe(db, recipe_id)

    clone = models.Recipes(
        **column_values(original, CLONE_SKIPPED_RECIPE_COLUMNS),
        name=free_clone_name(db, original.name or "Recipe"),
        is_batch=False,
        origin_recipe_id=None,
        owner_id=owner_id,
    )
    db.add(clone)
    db.flush()

    copied = 0
    for attr, (model_cls, _schema, _label) in RECIPE_INGREDIENTS.items():
        for item in getattr(original, attr):
            db.add(
                model_cls(
                    **column_values(item, CLONE_SKIPPED_INGREDIENT_COLUMNS),
                    recipe_id=clone.id,
                )
            )
            copied += 1
    return clone, copied


# --------------------------------------------------------------------------
# Scaling
# --------------------------------------------------------------------------


def scaled_ingredients(recipe_model, scale_factor):
    """The four ingredient collections, scaled, as **copies of the models**.

    ``model_copy(update=...)`` rather than a dict round trip, and that is a
    correctness requirement rather than a tidy-up (#317, T9 review round 3).

    Both scale endpoints used to do ``recipe_model.model_dump()``, edit the
    dict, and rebuild with ``schemas.Recipe(**data)``. Rebuilding **from a
    mapping** is what ``WriteModel``'s validator treats as "a client sent
    this", so the #317 bounds were judged against values that were already
    stored -- and a recipe imported with ``og=1.3`` or a hop with
    ``alpha=140`` turned both endpoints into an unhandled 500. Reading a
    stored row must never fail on a rule about input; that is the whole of
    ``InputBound``'s docstring, and this was the one path that still broke it.

    ``model_copy`` does not validate, so a stored value passes through
    untouched and only the scaled numbers change.
    """
    scaled_miscs = []
    for misc in recipe_model.miscs:
        update = {"amount": scale_value(misc.amount, scale_factor)}
        if misc.batch_size is not None:
            # Not rounded (#622). It was while the field was an ``int``, which
            # ``model_copy`` does not coerce; it is a float since
            # 0089_column_types (#604), as the column is on both tables.
            update["batch_size"] = scale_value(misc.batch_size, scale_factor)
        scaled_miscs.append(misc.model_copy(update=update))

    return {
        "hops": [
            hop.model_copy(update={"amount": scale_value(hop.amount, scale_factor)})
            for hop in recipe_model.hops
        ],
        "fermentables": [
            fermentable.model_copy(
                update={"amount": scale_value(fermentable.amount, scale_factor)}
            )
            for fermentable in recipe_model.fermentables
        ],
        "yeasts": [
            yeast.model_copy(
                update={"amount": scale_value(yeast.amount, scale_factor)}
            )
            for yeast in recipe_model.yeasts
        ],
        "miscs": scaled_miscs,
    }


def original_batch_size(recipe_model) -> float:
    """The volume the recipe is written for, or a refusal saying it is missing.

    There is no scale factor without a starting volume, and 0 is not a
    substitute for one: it would make every factor infinite.
    """
    if recipe_model.batch_size is None:
        raise RecipeNotScalable(
            "Recipe is missing a batch_size value for scaling."
        )
    try:
        return float(recipe_model.batch_size)
    except (TypeError, ValueError):
        raise RecipeNotScalable(
            "Recipe batch_size must be a valid numeric value."
        )


def preview_scale(recipe_model, target_batch_size: float, target_boil_size=None):
    """Scale a read schema and recompute its metrics, touching no row.

    Shared by the preview endpoint and the apply endpoint, so the numbers a
    brewer confirms are computed by the same code that then writes them (#452). Returns
    ``(original_batch_size, scale_factor, scaled_recipe, metrics)``.
    """
    original_size = original_batch_size(recipe_model)
    scale_factor = target_batch_size / original_size

    scaled_recipe = recipe_model.model_copy(
        update={
            "batch_size": target_batch_size,
            "boil_size": (
                target_boil_size
                if target_boil_size is not None
                else scale_value(recipe_model.boil_size, scale_factor)
            ),
            **scaled_ingredients(recipe_model, scale_factor),
        }
    )
    metrics = calculate_recipe_metrics(
        scaled_recipe,
        target_batch_size=target_batch_size,
        boil_volume=scaled_recipe.boil_size,
    )
    if metrics.abv is not None:
        scaled_recipe.abv = metrics.abv
        scaled_recipe.est_abv = metrics.abv
    if metrics.ibu is not None:
        scaled_recipe.ibu = metrics.ibu
    if metrics.srm is not None:
        scaled_recipe.est_color = metrics.srm

    return original_size, scale_factor, scaled_recipe, metrics


def scale_preview(
    db: Session, recipe_id: int, payload: "schemas.RecipeScaleRequest"
) -> "schemas.RecipeScaleResponse":
    """What the recipe looks like at ``payload``'s batch size. Writes nothing."""
    recipe = get_recipe(db, recipe_id)

    original_size, scale_factor, scaled_recipe, metrics = preview_scale(
        schemas.Recipe.model_validate(recipe),
        payload.target_batch_size,
        payload.target_boil_size,
    )
    return schemas.RecipeScaleResponse(
        original_batch_size=original_size,
        target_batch_size=payload.target_batch_size,
        scale_factor=scale_factor,
        scaled_recipe=scaled_recipe,
        metrics=metrics,
    )


def apply_scale(
    db: Session, recipe_id: int, payload: "schemas.RecipeScaleRequest"
) -> None:
    """Rewrite the recipe at ``payload``'s batch size. **Does not commit.**

    Snapshots the pre-scale recipe into ``recipe_versions`` first, through
    ``recipe_scaling.apply_scale``. The caller commits, so the snapshot and
    every scaled amount go in together, and a failing commit is handled where
    it always was. Refused before anything is written for a brewed snapshot
    (``BrewedRecipeReadOnly``) and for a recipe with no batch size.
    """
    # Imported here: ``recipe_scaling`` imports ``scale_value`` from this module.
    from modules import recipe_scaling

    recipe = get_recipe(db, recipe_id)

    if recipe.is_batch:
        # An ``is_batch`` recipe is the frozen copy a batch was brewed from, so
        # rewriting it would change what the app says you brewed. The preview
        # stays open on these on purpose -- seeing what a brewed 15 L batch
        # would be at 50 L is how a brewer decides to scale the original.
        raise BrewedRecipeReadOnly(
            "This is the recipe a batch was brewed from, so its amounts "
            "are a record of that brew and cannot be changed. Scale the "
            "recipe it came from instead."
        )

    # Validated against the read schema before anything is written, so a recipe
    # with no batch size is refused without leaving a snapshot behind.
    original_batch_size(schemas.Recipe.model_validate(recipe))

    recipe_scaling.apply_scale(
        db,
        recipe,
        target_batch_size=payload.target_batch_size,
        target_boil_size=payload.target_boil_size,
    )

    # The stored estimates are left exactly as they are, and that is the whole
    # argument for uniform scaling rather than an oversight.
    #
    # OG, FG, ABV, IBU and colour are invariant under a factor applied to both
    # weights and volumes, so there is nothing to recompute. Writing the app's
    # own recomputation over them would smuggle an unrelated change in under
    # the heading of "scaling" -- measured on the preview against live recipe
    # 18, whose Brewfather-imported `ibu` of 89.2 became 96.9 the moment this
    # endpoint recomputed it. That was the app's Tinseth disagreeing with
    # Brewfather's (#454, since brought close to Brewfather's model), and a
    # recompute still replaces the figure the brewer imported -- not something
    # to have happen because they pressed Scale. From their seat the
    # bitterness of their recipe changed by 8 IBU because they asked for more.
    #
    # A boil size set by hand is no exception any more (#454). The IBU is
    # computed over the batch volume at the OG, as Brewfather computes it, so
    # the boil size does not enter it: recomputing here would only swap the
    # stored figure for the app's own one, which is the change this rule
    # exists to keep out of scaling.


# --------------------------------------------------------------------------
# Versions
# --------------------------------------------------------------------------


def create_version(
    db: Session, recipe_id: int, version_data: "schemas.RecipeVersionCreate"
):
    """Snapshot the recipe into ``recipe_versions``; commit; return the row."""
    # Imported here: ``recipe_scaling`` imports ``scale_value`` from this module.
    from modules import recipe_scaling

    recipe = get_recipe(db, recipe_id)

    # The same writer the scaler's automatic pre-scale snapshot uses (#452), so
    # a hand-made version and an automatic one cannot drift apart: an undo is
    # only an undo if it is written the way the history page reads it.
    db_version = recipe_scaling.snapshot_recipe(
        db,
        recipe,
        version_name=version_data.version_name,
        notes=version_data.notes,
    )
    db.commit()
    db.refresh(db_version)

    return db_version


def list_versions(db: Session, recipe_id: int):
    """The recipe's versions, newest first, or ``RecipeNotFound``."""
    get_recipe_row(db, recipe_id)

    versions = (
        db.query(models.RecipeVersion)
        .filter(models.RecipeVersion.recipe_id == recipe_id)
        .order_by(models.RecipeVersion.version_number.desc())
        .all()
    )

    return versions


# --------------------------------------------------------------------------
# BeerXML
# --------------------------------------------------------------------------


def import_beerxml(db: Session, content: bytes, owner_id: Optional[int]):
    """Import every recipe in a BeerXML document, each owned by ``owner_id``.

    Returns ``(imported_count, skipped_count, errors, recipe_ids)``. A file
    that is not valid BeerXML is refused with ``InvalidBeerXML`` before
    anything is written. Each recipe commits on its own; one that fails is
    rolled back, counted as skipped and reported in ``errors``.

    A recipe whose name is already taken is skipped with the same "already
    exists" message ``POST /recipes`` answers with, rather than renamed
    (#545): the import already reports failures per recipe, and the import
    page lists them. Any other failure is logged here with its exception and
    reported only as "could not be saved" -- the exception text can carry SQL
    and database internals, which do not belong in a response.
    """
    from modules.beerxml_parser import (
        parse_beerxml,
        BeerXMLParseError,
        validate_beerxml,
    )

    # Validate XML first
    validation = validate_beerxml(content)
    if not validation["valid"]:
        raise InvalidBeerXML(
            f"Invalid BeerXML: {', '.join(validation['errors'])}"
        )

    # Parse recipes
    try:
        beerxml_recipes = parse_beerxml(content)
    except BeerXMLParseError as e:
        raise InvalidBeerXML(f"Failed to parse BeerXML: {str(e)}")

    imported_count = 0
    skipped_count = 0
    errors: List[str] = []
    recipe_ids: List[int] = []

    for beerxml_recipe in beerxml_recipes:
        try:
            ensure_name_free(db, beerxml_recipe.name)
            # Create recipe record
            db_recipe = models.Recipes(
                name=beerxml_recipe.name,
                version=beerxml_recipe.version or 1,
                type=beerxml_recipe.type,
                brewer=beerxml_recipe.brewer,
                asst_brewer=beerxml_recipe.asst_brewer,
                batch_size=beerxml_recipe.batch_size,
                boil_size=beerxml_recipe.boil_size,
                boil_time=beerxml_recipe.boil_time,
                efficiency=beerxml_recipe.efficiency,
                notes=beerxml_recipe.notes,
                taste_notes=beerxml_recipe.taste_notes,
                taste_rating=beerxml_recipe.taste_rating,
                og=beerxml_recipe.og,
                fg=beerxml_recipe.fg,
                fermentation_stages=beerxml_recipe.fermentation_stages,
                primary_age=beerxml_recipe.primary_age,
                primary_temp=beerxml_recipe.primary_temp,
                secondary_age=beerxml_recipe.secondary_age,
                secondary_temp=beerxml_recipe.secondary_temp,
                tertiary_age=beerxml_recipe.tertiary_age,
                age=beerxml_recipe.age,
                age_temp=beerxml_recipe.age_temp,
                carbonation_used=beerxml_recipe.carbonation_used,
                est_og=beerxml_recipe.est_og,
                est_fg=beerxml_recipe.est_fg,
                est_color=beerxml_recipe.est_color,
                # BeerXML's EST_COLOR is SRM, stored as it comes.
                est_color_source=colour_source_for(
                    beerxml_recipe.est_color, COLOUR_SOURCE_BEERXML
                ),
                ibu=beerxml_recipe.ibu,
                ibu_method=beerxml_recipe.ibu_method,
                est_abv=beerxml_recipe.est_abv,
                abv=beerxml_recipe.abv,
                actual_efficiency=beerxml_recipe.actual_efficiency,
                calories=beerxml_recipe.calories,
                display_batch_size=beerxml_recipe.display_batch_size,
                display_boil_size=beerxml_recipe.display_boil_size,
                display_og=beerxml_recipe.display_og,
                display_fg=beerxml_recipe.display_fg,
                display_primary_temp=beerxml_recipe.display_primary_temp,
                display_secondary_temp=beerxml_recipe.display_secondary_temp,
                display_tertiary_temp=beerxml_recipe.display_tertiary_temp,
                display_age_temp=beerxml_recipe.display_age_temp,
                owner_id=owner_id,
            )

            db.add(db_recipe)
            db.flush()  # Get the recipe ID

            # Add hops
            for hop in beerxml_recipe.hops:
                db_hop = models.RecipeHop(
                    recipe_id=db_recipe.id,
                    name=hop.name,
                    version=hop.version,
                    alpha=hop.alpha,
                    # BeerXML stores hop weight in kg; normalize to canonical g.
                    amount=beerxml_hop_kg_to_grams(hop.amount),
                    use=hop.use,
                    time=hop.time,
                    notes=hop.notes,
                    type=hop.type,
                    form=hop.form,
                    beta=hop.beta,
                    hsi=hop.hsi,
                    origin=hop.origin,
                    substitutes=hop.substitutes,
                    humulene=hop.humulene,
                    caryophyllene=hop.caryophyllene,
                    cohumulone=hop.cohumulone,
                    myrcene=hop.myrcene,
                    display_amount=hop.display_amount,
                    inventory=hop.inventory,
                    display_time=hop.display_time,
                )
                db.add(db_hop)

            # Add fermentables
            for ferm in beerxml_recipe.fermentables:
                db_ferm = models.RecipeFermentable(
                    recipe_id=db_recipe.id,
                    name=ferm.name,
                    version=ferm.version,
                    type=ferm.type,
                    amount=ferm.amount,
                    yield_=ferm.yield_,
                    color=to_stored_malt_colour(ferm.color, beerxml_fermentable_colour_unit(ferm.type)),
                    color_source=colour_source_for(ferm.color, COLOUR_SOURCE_BEERXML),
                    add_after_boil=ferm.add_after_boil,
                    origin=ferm.origin,
                    supplier=ferm.supplier,
                    notes=ferm.notes,
                    coarse_fine_diff=ferm.coarse_fine_diff,
                    moisture=ferm.moisture,
                    diastatic_power=ferm.diastatic_power,
                    protein=ferm.protein,
                    max_in_batch=ferm.max_in_batch,
                    recommend_mash=ferm.recommend_mash,
                    ibu_gal_per_lb=ferm.ibu_gal_per_lb,
                    display_amount=ferm.display_amount,
                    potential=ferm.potential,
                    inventory=ferm.inventory,
                    display_color=ferm.display_color,
                )
                db.add(db_ferm)

            # Add yeasts
            for yeast in beerxml_recipe.yeasts:
                db_yeast = models.RecipeYeast(
                    recipe_id=db_recipe.id,
                    name=yeast.name,
                    version=yeast.version,
                    type=yeast.type,
                    form=yeast.form,
                    amount=yeast.amount,
                    amount_is_weight=yeast.amount_is_weight,
                    laboratory=yeast.laboratory,
                    product_id=yeast.product_id,
                    min_temperature=yeast.min_temperature,
                    max_temperature=yeast.max_temperature,
                    flocculation=yeast.flocculation,
                    attenuation=yeast.attenuation,
                    notes=yeast.notes,
                    best_for=yeast.best_for,
                    max_reuse=yeast.max_reuse,
                    times_cultured=yeast.times_cultured,
                    add_to_secondary=yeast.add_to_secondary,
                    display_amount=yeast.display_amount,
                    disp_min_temp=yeast.disp_min_temp,
                    disp_max_temp=yeast.disp_max_temp,
                    inventory=yeast.inventory,
                    culture_date=yeast.culture_date,
                )
                db.add(db_yeast)

            # Add miscs
            for misc in beerxml_recipe.miscs:
                db_misc = models.RecipeMisc(
                    recipe_id=db_recipe.id,
                    name=misc.name,
                    version=misc.version,
                    type=misc.type,
                    use=misc.use,
                    amount=misc.amount,
                    time=misc.time,
                    amount_is_weight=misc.amount_is_weight,
                    use_for=misc.use_for,
                    notes=misc.notes,
                    display_amount=misc.display_amount,
                    inventory=misc.inventory,
                    display_time=misc.display_time,
                    batch_size=misc.batch_size,
                )
                db.add(db_misc)

            db.commit()
            recipe_ids.append(db_recipe.id)
            imported_count += 1

        except RecipeError as e:
            db.rollback()
            skipped_count += 1
            errors.append(
                f"Failed to import recipe '{beerxml_recipe.name}': {e.detail}")
        except Exception:
            db.rollback()
            skipped_count += 1
            logger.exception(
                "BeerXML import: recipe %r could not be saved", beerxml_recipe.name
            )
            errors.append(
                f"Failed to import recipe '{beerxml_recipe.name}': "
                "it could not be saved."
            )

    return imported_count, skipped_count, errors, recipe_ids


def export_recipe(db: Session, recipe_id: int):
    """One recipe as BeerXML: ``(xml_content, filename)``.

    ``RecipeNotFound`` if there is no such recipe. A
    ``modules.beerxml_exporter.BeerXMLExportError`` propagates unchanged.
    """
    from modules.beerxml_exporter import export_recipe_to_beerxml

    # Fetch recipe with all relationships
    recipe = get_recipe(db, recipe_id)
    if not _has_beer_figures(recipe):
        raise NotExportableAsBeerXML(recipe.beverage_type)

    xml_content = export_recipe_to_beerxml(recipe, pretty_print=True)

    # Generate filename
    safe_name = "".join(
        c for c in recipe.name if c.isalnum() or c in (" ", "-", "_")
    ).strip()
    filename = f"{safe_name or 'recipe'}_{recipe_id}.xml"
    return xml_content, filename


def export_recipes(db: Session, recipe_ids: List[int]) -> str:
    """Several recipes as one BeerXML document; unknown ids are skipped.

    So is a recipe that is not a beer (:class:`NotExportableAsBeerXML` says
    why). ``NoRecipeIds`` for an empty list, ``NoRecipesFound`` when none of
    the ids is a beer recipe that exists. A ``modules.beerxml_exporter.BeerXMLExportError`` propagates
    unchanged.
    """
    from modules.beerxml_exporter import export_to_beerxml

    if not recipe_ids:
        raise NoRecipeIds()

    # Fetch all recipes
    recipes = []
    for recipe_id in recipe_ids:
        recipe = fetch_recipe(db, recipe_id)
        if recipe and _has_beer_figures(recipe):
            recipes.append(recipe)

    if not recipes:
        raise NoRecipesFound()

    return export_to_beerxml(recipes, pretty_print=True)
