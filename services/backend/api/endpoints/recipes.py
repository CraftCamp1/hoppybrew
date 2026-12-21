# api/endpoints/recipes.py
#
# A thin router (#305): parse the request, call ``modules.recipe_service``,
# map its domain errors to the HTTP status and detail these routes have always
# answered with, return. Where a route wrapped its commit in
# ``raise_for_db_write``, that commit is still made here, around exactly what
# it covered before.

from logger_config import get_logger
from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from database import get_db
from auth import owner_id_of, require_admin, require_writer
from modules.ownership import resolve_owner
from utils.http_errors import raise_for_db_write
from utils.upload_limits import read_upload_capped, xml_limit
from utils.content_disposition import attachment_disposition
from api.endpoints.recipe_attachments import remove_stored_file
import Database.Models as models
import Database.Schemas as schemas
from modules.pagination import PaginationParams, paginate
from modules import recipe_service
from modules.recipe_service import RecipeError
# Recipe business logic lives in the service layer (issue #4, #305). These two
# keep their historical private names here because ``test_recipe_metrics.py``
# and ``test_hop_unit_normalization.py`` import them from this module.
from modules.recipe_service import (  # noqa: F401
    beerxml_hop_kg_to_grams as _beerxml_hop_kg_to_grams,
    calculate_recipe_metrics as _calculate_recipe_metrics,
)
from Database.Schemas.strict_input import WriteModel

router = APIRouter()

logger = get_logger(__name__)


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    recipe_service.RecipeNotFound: 404,
    recipe_service.DuplicateRecipeName: 400,
    recipe_service.InvalidIngredientType: 400,
    recipe_service.StockItemNotFound: 404,
    recipe_service.StockItemCategoryMismatch: 400,
    recipe_service.IngredientNotFound: 404,
    recipe_service.RecipeHasBatches: 409,
    recipe_service.RecipeNotScalable: 400,
    recipe_service.BrewedRecipeReadOnly: 409,
    recipe_service.BeverageTypeFixed: 409,
    recipe_service.NotExportableAsBeerXML: 409,
    recipe_service.InvalidBeerXML: 400,
    recipe_service.NoRecipeIds: 400,
    recipe_service.NoRecipesFound: 404,
}


def _http_error(exc: RecipeError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


class RecipeIngredientLinkUpdate(WriteModel):
    stock_item_id: int


class RecipeIngredientLinkResponse(BaseModel):
    recipe_id: int
    ingredient_type: str
    ingredient_id: int
    stock_item_id: Optional[int] = None


# Link recipe ingredients to ingredient-library entries (persisted)


@router.put(
    "/recipes/{recipe_id}/ingredients/{ingredient_type}/{ingredient_id}/link",
    response_model=RecipeIngredientLinkResponse,
)
def link_recipe_ingredient(
    recipe_id: int,
    ingredient_type: str,
    ingredient_id: int,
    link: RecipeIngredientLinkUpdate,
    db: Session = Depends(get_db),
):
    try:
        recipe_service.link_ingredient(
            db, recipe_id, ingredient_type, ingredient_id, link.stock_item_id
        )
    except RecipeError as exc:
        raise _http_error(exc)
    return RecipeIngredientLinkResponse(
        recipe_id=recipe_id,
        ingredient_type=ingredient_type,
        ingredient_id=ingredient_id,
        stock_item_id=link.stock_item_id,
    )


@router.delete(
    "/recipes/{recipe_id}/ingredients/{ingredient_type}/{ingredient_id}/link",
    status_code=204,
)
def unlink_recipe_ingredient(
    recipe_id: int,
    ingredient_type: str,
    ingredient_id: int,
    db: Session = Depends(get_db),
):
    """Remove an ingredient's stock item link. Answers 204 with no body (#233)."""
    try:
        recipe_service.unlink_ingredient(db, recipe_id, ingredient_type, ingredient_id)
    except RecipeError as exc:
        raise _http_error(exc)


# Get all recipes


@router.get("/recipes", response_model=List[schemas.Recipe])
def get_all_recipes(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
    beverage_type: Optional[schemas.BeverageTypeName] = Query(
        None,
        description=(
            "Only recipes of this beverage type. Omit for every recipe."
        ),
    ),
):
    """
    This endpoint returns the recipes stored in the database.
    Excludes batch working copies (is_batch=True) - those are internal copies
    created when starting a batch, not user-created recipes.

    Supports optional ``skip``/``limit`` pagination; total count is returned in
    the ``X-Total-Count`` header. Omitting ``limit`` returns all recipes.

    ``beverage_type`` narrows the list (and the total) to one type; a value
    that is not a beverage type is a 422.
    """
    total = recipe_service.count_user_recipes(db, beverage_type)
    query = recipe_service.user_recipe_query(db, beverage_type)
    return paginate(query, response, pagination, total=total)


# Get a recipe by ID


@router.get("/recipes/{recipe_id}", response_model=schemas.Recipe)
def get_recipe_by_id(recipe_id: int, db: Session = Depends(get_db)):
    """
    This endpoint returns a recipe by its ID.

    """
    try:
        return recipe_service.get_recipe(db, recipe_id)
    except RecipeError as exc:
        raise _http_error(exc)


# Create a new recipe


@router.post("/recipes", response_model=schemas.Recipe, status_code=201)
def create_recipe(
    recipe: schemas.RecipeBase,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    This endpoint creates a new recipe in the database.

    The recipe belongs to whoever is signed in (#444). ``owner_id`` is taken
    from the token and never from the body -- it is not on ``RecipeBase``, so
    a client that posts one is ignored rather than obeyed.
    """
    try:
        return recipe_service.create_recipe(db, recipe, owner_id_of(current_user))
    except RecipeError as exc:
        raise _http_error(exc)


# Update a recipe by ID


@router.put("/recipes/{recipe_id}", response_model=schemas.Recipe)
def update_recipe(
    recipe_id: int, recipe: schemas.RecipeBase, db: Session = Depends(get_db)
):
    """
    This endpoint updates a recipe by its ID.

    """
    try:
        return recipe_service.update_recipe(db, recipe_id, recipe)
    except RecipeError as exc:
        raise _http_error(exc)


# Partial update a recipe (does NOT replace ingredients unless explicitly provided)


@router.patch("/recipes/{recipe_id}", response_model=schemas.Recipe)
def patch_recipe(
    recipe_id: int,
    recipe_update: schemas.RecipePatch,
    db: Session = Depends(get_db),
):
    """
    Partially update a recipe by its ID.
    Only updates fields that are provided in the request body.
    Does NOT delete ingredients unless explicitly provided.

    The body is validated against ``RecipePatch`` (all-optional scalar recipe
    fields). Ingredient collections and immutable fields (id/is_batch/
    origin_recipe_id) are not part of the schema, so they can never be mutated
    here — replacing the previous raw-``dict`` + ``excluded_fields`` hack that
    ``setattr``'d arbitrary keys.
    """
    try:
        return recipe_service.patch_recipe(db, recipe_id, recipe_update)
    except RecipeError as exc:
        raise _http_error(exc)


# Clone a recipe


@router.post(
    "/recipes/{recipe_id}/clone", response_model=schemas.Recipe, status_code=201
)
def clone_recipe(
    recipe_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """Copy a recipe: its own rows duplicated, the library shared (#375, T11).

    The "Clone" item in the recipe actions menu has pointed at this URL since
    it was written, and until now nothing served it -- the request went to the
    SPA (``asgi.py`` routes everything outside ``/api/**`` to the app shell),
    the page read an ``id`` off an HTML string and navigated to
    ``/recipes/undefined``.

    **What the copy gets, and what it must not take.** A recipe has ten
    ``delete-orphan`` relationships and only four of them -- the ingredient
    tables -- are rows it owns. ``equipment_profiles``, ``water_profiles``,
    ``styles`` and ``style_guidelines`` are the brewer's library: each is
    listed in full by its own ``GET`` endpoint and picked from the batch
    planning cards, so ``recipe_id`` there is import provenance left by the
    2026-04-21 BeerXML import, not ownership (``modules/recipe_ownership.py``,
    #411/T8). This endpoint therefore does not touch them at all:

    * **copying** them would add an equipment profile, a water profile, a style
      and a guideline to the brewer's library on *every clone*;
    * **moving** them -- re-pointing ``recipe_id`` at the copy -- would strip
      the original of the gear it was imported with. That is exactly the T8
      failure with the sign flipped, and it would leave every row count
      unchanged while doing it, which is why the tests snapshot ``recipe_id``
      and not just a count.

    ``recipe_versions`` and ``recipe_attachments`` are left out rather than
    shared: both are ``NOT NULL`` on ``recipe_id`` so they cannot be shared
    even in principle, a history of edits made to the original says nothing
    about the copy, and duplicating an attachment row would point two recipes
    at one file on disk, so deleting either would break the other.

    **The copy belongs to the cloner** (#444), which is why ``owner_id`` is in
    the skip set above rather than copied with the rest of the columns.

    ``origin_recipe_id`` stays NULL. It means "brewed snapshot of": the delete
    guard (#314) counts batches on a recipe *and on every row derived from it*,
    so a clone that carried it would start blocking deletion of the original
    for no reason, and ``GET /recipes`` treats derived rows as internal copies.

    One transaction, one ``commit`` at the end, for the reason #411 wrote down:
    the copy and its ingredients must not be able to half-apply. The ``flush``
    is what assigns ``clone.id`` to hang the ingredient rows off.
    """
    try:
        clone, copied = recipe_service.clone_recipe(
            db, recipe_id, owner_id_of(current_user)
        )
    except RecipeError as exc:
        raise _http_error(exc)

    try:
        db.commit()
    except Exception as e:  # pragma: no cover - surfaced as a 4xx/5xx by the helper
        db.rollback()
        raise_for_db_write(e)

    logger.info(
        "Recipe %s cloned to %s (%r), %s ingredient row(s); library untouched",
        recipe_id,
        clone.id,
        clone.name,
        copied,
    )
    return recipe_service.fetch_recipe(db, clone.id)


@router.patch("/recipes/{recipe_id}/owner", response_model=schemas.Recipe)
def set_recipe_owner(
    recipe_id: int,
    assignment: schemas.OwnerAssignment,
    db: Session = Depends(get_db),
    _admin: models.Users = Depends(require_admin),
):
    """Reassign a recipe's owner. Admin only (#444).

    Its own endpoint rather than a field on ``PATCH /recipes/{id}``, because
    ownership is the one property of a recipe that a brewer may read and not
    write: putting it on the general update body would mean the general update
    body needed a per-field permission check, which is the shape #436 had just
    finished taking *out* of ``PUT /users/{id}``.

    ``owner_id: null`` un-owns the recipe, which is the way back from a
    mistaken assignment.

    A brewed snapshot (``is_batch``) is refused with 409 (#552): its owner
    follows its batch's, through ``PATCH /batches/{id}/owner``.
    """
    try:
        recipe = recipe_service.get_recipe_row(db, recipe_id)
        recipe_service.ensure_owner_settable(recipe)
    except RecipeError as exc:
        raise _http_error(exc)

    owner_id = resolve_owner(db, assignment.owner_id)
    try:
        recipe_service.set_owner(db, recipe, owner_id)
    except Exception as e:  # pragma: no cover - surfaced as a 4xx by the helper
        db.rollback()
        raise_for_db_write(e)
    return recipe_service.fetch_recipe(db, recipe_id)


# Delete a recipe by ID


@router.delete("/recipes/{recipe_id}", status_code=204)
def delete_recipe(recipe_id: int, db: Session = Depends(get_db)):
    """
    This endpoint deletes a recipe by its ID. Answers 204 with no body (#233).

    The equipment, water, style and guideline rows the recipe nominally owns
    are **kept** (review finding on #411). They are ``delete-orphan`` cascades
    on the relationship, so this used to take them with the recipe -- but each
    one is listed in full by its own ``GET`` endpoint, which makes them library
    entries the brewer can see and pick rather than private children. On live,
    **19 equipment, 56 water and 28 style rows** are owned by ordinary recipes
    this way; deleting one recipe quietly removed them from the library.

    Latent rather than live here -- no batch currently references any of them,
    and the #314 guard above blocks the delete while one does -- but it is the
    same mechanism ``delete_batch`` hit for real, so both paths now go through
    ``modules.recipe_ownership.detach_library_rows``.
    """
    try:
        attachment_paths = recipe_service.delete_recipe(db, recipe_id)
    except RecipeError as exc:
        raise _http_error(exc)
    # The attachment rows went with the recipe; their files are removed only
    # now that the delete has committed (#545). Until then they stayed on disk,
    # referenced by nothing.
    for path in attachment_paths:
        remove_stored_file(path)


@router.post("/recipes/{recipe_id}/scale", response_model=schemas.RecipeScaleResponse)
def scale_recipe(
    recipe_id: int,
    payload: schemas.RecipeScaleRequest,
    db: Session = Depends(get_db),
):
    """Show what this recipe looks like at another batch size. Writes nothing.

    This is the preview behind the scaling sheet's before/after table.
    ``POST /recipes/{id}/scale/apply`` is what saves it.
    """
    try:
        return recipe_service.scale_preview(db, recipe_id, payload)
    except RecipeError as exc:
        raise _http_error(exc)


@router.post("/recipes/{recipe_id}/scale/apply", response_model=schemas.Recipe)
def apply_recipe_scale(
    recipe_id: int,
    payload: schemas.RecipeScaleRequest,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """Scale the recipe for real: the auto-scaling button (#452).

    The recipe is rewritten in place rather than copied, because "I have a
    recipe scaled to 15 litres and I would like to scale it up to 50" is about
    the recipe the brewer is going to brew, not about acquiring a second one. The
    pre-scale version is snapshotted into ``recipe_versions`` first, so there
    is something to read the original amounts back from.

    One transaction: the snapshot and every scaled amount commit together, so a
    failure leaves the recipe exactly as it was instead of half-scaled.
    """
    try:
        recipe_service.apply_scale(db, recipe_id, payload)
    except RecipeError as exc:
        raise _http_error(exc)

    try:
        db.commit()
    except Exception as exc:  # pragma: no cover - defensive, see helper
        raise_for_db_write(exc, db, conflict_detail="Could not scale this recipe")
    return recipe_service.fetch_recipe(db, recipe_id)


# ``POST /recipes/{id}/scale-to-equipment/{eid}`` was removed here (#451).
#
# It scaled a recipe to the *equipment's* ``batch_size`` and ``boil_size``,
# which is the exact premise the owner rejected: "the batch size has nothing to
# do with the hardware [...] i could just as well brew 5 liters or 33 liter
# batches, this is completely independant from the hardware." The two columns
# it read are gone, so it could not have survived in any case.
#
# Nothing called it. No frontend code referenced either scale endpoint before
# #452, and the sheet that exists now asks the brewer for the volume -- which
# is the question this endpoint was answering on their behalf, wrongly.


# Individual ingredient CRUD endpoints
#
# One parametrized implementation per operation replaces the four hand-written
# copies of add/update/delete (#234). The ingredient URL segments
# (hops/fermentables/yeasts/miscs) stay as literal path components so the route
# table is unchanged; each type is registered from the RECIPE_INGREDIENTS table
# in ``modules.recipe_service``.


def _register_recipe_ingredient_crud(segment, item_schema, label):
    """Register add/update/delete routes for one recipe-ingredient type."""
    noun = label.lower()
    base = f"/recipes/{{recipe_id}}/ingredients/{segment}"

    @router.post(
        base,
        name=f"add_{noun}_to_recipe",
        description=f"Add a {noun} ingredient to a recipe",
        status_code=201,
    )
    def add_recipe_ingredient(
        recipe_id: int,
        ingredient: item_schema,
        db: Session = Depends(get_db),
    ):
        try:
            return recipe_service.add_ingredient(db, segment, recipe_id, ingredient)
        except RecipeError as exc:
            raise _http_error(exc)

    @router.put(
        f"{base}/{{ingredient_id}}",
        name=f"update_{noun}_in_recipe",
        description=f"Update a {noun} ingredient in a recipe",
    )
    def update_recipe_ingredient(
        recipe_id: int,
        ingredient_id: int,
        ingredient: item_schema,
        db: Session = Depends(get_db),
    ):
        try:
            return recipe_service.update_ingredient(
                db, segment, recipe_id, ingredient_id, ingredient
            )
        except RecipeError as exc:
            raise _http_error(exc)

    @router.delete(
        f"{base}/{{ingredient_id}}",
        name=f"delete_{noun}_from_recipe",
        description=f"Delete a {noun} ingredient from a recipe. Answers 204 with no body.",
        status_code=204,
    )
    def delete_recipe_ingredient(
        recipe_id: int,
        ingredient_id: int,
        db: Session = Depends(get_db),
    ):
        try:
            recipe_service.delete_ingredient(db, segment, recipe_id, ingredient_id)
        except RecipeError as exc:
            raise _http_error(exc)


for _segment, (_model_cls, _item_schema, _label) in recipe_service.RECIPE_INGREDIENTS.items():
    _register_recipe_ingredient_crud(_segment, _item_schema, _label)


# Recipe versioning endpoints


@router.post(
    "/recipes/{recipe_id}/version",
    response_model=schemas.RecipeVersion,
    status_code=201,
)
def create_recipe_version(
    recipe_id: int,
    version_data: schemas.RecipeVersionCreate,
    db: Session = Depends(get_db),
):
    """Create a new version snapshot of a recipe"""
    try:
        return recipe_service.create_version(db, recipe_id, version_data)
    except RecipeError as exc:
        raise _http_error(exc)


@router.get("/recipes/{recipe_id}/versions", response_model=List[schemas.RecipeVersion])
def get_recipe_versions(
    recipe_id: int,
    db: Session = Depends(get_db),
):
    """Get all version history for a recipe"""
    try:
        return recipe_service.list_versions(db, recipe_id)
    except RecipeError as exc:
        raise _http_error(exc)


# BeerXML Import/Export Endpoints


@router.post("/recipes/import/beerxml")
async def import_beerxml_recipes(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """
    Import recipes from BeerXML format.

    This endpoint accepts a BeerXML file and imports all recipes found within it.
    The import process validates the XML structure and creates new recipe records
    with all associated ingredients.

    Every imported recipe belongs to whoever uploaded the file (#444). Note
    that this is not the same as the recipe's ``brewer``, which BeerXML
    carries and which keeps crediting whoever wrote it.

    Returns a summary of the import operation including success count and any errors.
    """
    class BeerXMLImportResponse(BaseModel):
        message: str
        imported_count: int
        skipped_count: int
        errors: List[str]
        recipe_ids: List[int]

    # Read file content in chunks: past MAX_XML_UPLOAD_SIZE it is a 413
    # before the rest is read (utils/upload_limits.py).
    try:
        content = await read_upload_capped(file, xml_limit())
    except HTTPException:
        raise
    except Exception as e:
        raise_for_db_write(e)

    # Parsing and saving is blocking work on a sync Session: off the event
    # loop, so other requests don't wait for the import (#230, #615).
    try:
        imported_count, skipped_count, errors, recipe_ids = (
            await run_in_threadpool(
                recipe_service.import_beerxml,
                db,
                content,
                owner_id_of(current_user),
            )
        )
    except RecipeError as exc:
        raise _http_error(exc)

    return BeerXMLImportResponse(
        message=f"Import completed: {imported_count} recipes imported, {skipped_count} skipped",
        imported_count=imported_count,
        skipped_count=skipped_count,
        errors=errors,
        recipe_ids=recipe_ids,
    )


@router.get("/recipes/{recipe_id}/export/beerxml")
def export_recipe_beerxml(
    recipe_id: int,
    db: Session = Depends(get_db),
):
    """
    Export a single recipe to BeerXML format.

    Returns the recipe in BeerXML format as a downloadable file.
    """
    from modules.beerxml_exporter import BeerXMLExportError
    from fastapi.responses import Response

    try:
        xml_content, filename = recipe_service.export_recipe(db, recipe_id)
    except RecipeError as exc:
        raise _http_error(exc)
    except BeerXMLExportError as e:
        logger.error("Failed to export recipe %s: %s", recipe_id, e, exc_info=True)
        raise HTTPException(
            status_code=500, detail="Failed to export recipe"
        )

    return Response(
        content=xml_content.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": attachment_disposition(filename)},
    )


@router.post("/recipes/export/beerxml")
def export_multiple_recipes_beerxml(
    recipe_ids: List[int],
    db: Session = Depends(get_db),
):
    """
    Export multiple recipes to a single BeerXML file.

    Accepts a list of recipe IDs and returns them in a single BeerXML file.
    """
    from modules.beerxml_exporter import BeerXMLExportError
    from fastapi.responses import Response

    try:
        xml_content = recipe_service.export_recipes(db, recipe_ids)
    except RecipeError as exc:
        raise _http_error(exc)
    except BeerXMLExportError as e:
        logger.error("Failed to export recipes: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500, detail="Failed to export recipes"
        )

    return Response(
        content=xml_content.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers={
            "Content-Disposition": attachment_disposition("recipes_export.xml")
        },
    )
