# api/endpoints/batches.py
#
# A thin router (#305): parse the request, call ``modules.batch_service`` or
# ``modules.inventory_service``, map their domain errors to the HTTP status and
# detail these routes have always answered with, return.

from fastapi import APIRouter, HTTPException, Depends, Query, Response
from sqlalchemy.orm import Session
from database import get_db
from auth import owner_id_of, require_admin, require_writer
import Database.Models as models
import Database.Schemas as schemas
from modules.pagination import PaginationParams, paginate
from modules.ownership import resolve_owner
from utils.http_errors import raise_for_db_write
from modules import batch_service, inventory_service
from modules.batch_service import BatchError
from modules.inventory_service import InventoryError
from api.endpoints.recipe_attachments import remove_stored_file
# ``create_batch`` passes ``parse_numeric_value`` to the service from here, and
# the existing tests import (and monkeypatch) both names from this module.
from modules.inventory_service import (  # noqa: F401
    parse_numeric_value,
    total_on_hand as _get_total_inventory_for_item,
)
from Database.enums import READY_TO_DRINK_DAYS
from typing import List, Literal, Optional
from logger_config import get_logger
from Database.Schemas.strict_input import WriteModel

router = APIRouter()

logger = get_logger(__name__)


# The HTTP answer for each domain error the services raise. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    batch_service.BatchNotFound: 404,
    batch_service.BatchHasNoRecipe: 400,
    batch_service.InvalidBatchStatus: 400,
    batch_service.InvalidStatusTransition: 400,
    batch_service.PackagingNotAllowed: 400,
    batch_service.PackagingKegsRefused: 422,
    inventory_service.RecipeNotFound: 404,
    inventory_service.InventoryItemNotFound: 404,
    inventory_service.ChosenStockItemNotFound: 404,
    inventory_service.InventoryItemNotInBatch: 400,
    inventory_service.BatchIdMismatch: 422,
    batch_service.SupplierProductNotFound: 404,
    batch_service.RecipeNotFound: 404,
    batch_service.RecipeIsBrewedSnapshot: 409,
    batch_service.BatchIngredientNotFound: 404,
    batch_service.BatchHasNoSize: 400,
    batch_service.UnknownFlavour: 422,
}


def _http_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


def _get_batch_or_404(db: Session, batch_id: int) -> models.Batches:
    try:
        return batch_service.get_batch(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)


# Create a new batch


@router.post("/batches", response_model=schemas.Batch, status_code=201)
def create_batch(
    batch: schemas.BatchCreate,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """Create a batch from a recipe: one transaction, or nothing (#411).

    A batch is four things written together -- an ``is_batch`` copy of the
    recipe, the batch row pointing at it, a "Batch created" workflow-history
    row, and the four inventory tables of copied ingredients. This used to
    ``db.commit()`` after each of the first three, **before** the loop that
    copies the ingredients, so a failure in that loop hit an ``except`` whose
    ``db.rollback()`` could only undo the current transaction: the three
    already-committed rows were durable.

    That is not hypothetical. #409 was a ``TypeError`` in the ingredient loop,
    and it left exactly that behind -- a batch, a recipe copy and a history row
    with no ingredients, a 500 at the client, and a half-made batch in the
    list. #409 fixed the cause of that particular raise; this fixes the shape,
    so the next one leaves nothing.

    The three commits are now ``db.flush()``. Flush is what assigned the
    generated ids in the first place -- which is all the ``db.refresh()`` calls
    after them were for -- so ``batch_recipe.id`` and ``db_batch.id`` are still
    there for the rows that reference them, while the whole thing stays one
    transaction until the single ``db.commit()`` at the end.

    **Owner (#444): the signed-in user, on both rows.** This endpoint writes
    two of the things #444 gives an owner -- the batch, and the ``is_batch``
    copy of the recipe it brews from -- and the copy is why "70 recipes" on
    live is 36 recipes and 34 snapshots. The snapshot takes the *creator's*
    id rather than the source recipe's owner: brewing somebody else's recipe
    makes your batch, not theirs, and leaving the copy unowned would show an
    "Unassigned" recipe behind a batch that has an owner.
    """
    try:
        db_batch = batch_service.create_batch(
            db,
            batch,
            owner_id_of(current_user),
            # Looked up here at call time, so the tests that monkeypatch it on
            # this module still reach the ingredient loops.
            parse_numeric=parse_numeric_value,
        )
        # The one commit. Everything the service added is in this
        # transaction, so the ``except`` below really does leave nothing
        # behind (#411).
        db.commit()
        return db_batch
    except BatchError as exc:
        # Re-raise the refusals (like 404) without converting to 500
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error creating batch: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(status_code=500, detail="Internal Server Error")


# Get all batches


@router.get("/batches", response_model=List[schemas.Batch])
def get_all_batches(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
    beverage_type: Optional[schemas.BeverageTypeName] = Query(
        None,
        description="Only batches of this beverage type. Omit for every batch.",
    ),
):
    """Return batches. Supports optional ``skip``/``limit`` pagination; total
    count is in the ``X-Total-Count`` header. Omitting ``limit`` returns all.

    ``beverage_type`` narrows the list (and the total) to one type; a value
    that is not a beverage type is a 422."""
    try:
        total = batch_service.count_batches(db, beverage_type)
        query = batch_service.batch_list_query(db, beverage_type)
        return paginate(query, response, pagination, total=total)
    except Exception as e:
        logger.error(f"Error fetching batches: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Error fetching batches")


@router.get(
    "/batches/package-defaults",
    response_model=schemas.PackageDefaultsResponse,
    summary="Day offsets for suggesting a ready-to-drink date",
)
def get_package_defaults() -> schemas.PackageDefaultsResponse:
    """The offsets a client should use to pre-fill ``ready_to_drink_date``.

    A read rather than a server-side default, on purpose: the suggestion
    belongs in the form where the brewer can see it and change it. Exposed so
    the packaging sheet does not hardcode its own 7 and 14.

    **Declared above ``/batches/{batch_id}`` deliberately.** FastAPI matches
    routes in declaration order, so registered after it this literal path
    would be swallowed by the int path parameter and answer 422.
    """
    return schemas.PackageDefaultsResponse(
        ready_to_drink_days=dict(READY_TO_DRINK_DAYS)
    )


# Get a batch by ID


@router.get("/batches/{batch_id}", response_model=schemas.Batch)
def get_batch_by_id(batch_id: int, db: Session = Depends(get_db)):
    try:
        return batch_service.get_batch_detail(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)


@router.patch("/batches/{batch_id}/owner", response_model=schemas.Batch)
def set_batch_owner(
    batch_id: int,
    assignment: schemas.OwnerAssignment,
    db: Session = Depends(get_db),
    _admin: models.Users = Depends(require_admin),
):
    """Reassign a batch's owner, and its recipe snapshot with it. Admin only (#444).

    See ``batch_service.set_owner`` for why the snapshot follows the batch.
    """
    batch = _get_batch_or_404(db, batch_id)
    owner_id = resolve_owner(db, assignment.owner_id)

    try:
        batch_service.set_owner(db, batch, owner_id)
    except Exception as e:  # pragma: no cover - surfaced as a 4xx by the helper
        db.rollback()
        raise_for_db_write(e)
    return get_batch_by_id(batch_id, db)


# Update a batch by ID


@router.put("/batches/{batch_id}", response_model=schemas.Batch)
def update_batch(
    batch_id: int,
    batch: schemas.BatchUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    db_batch = _get_batch_or_404(db, batch_id)
    try:
        return batch_service.update_batch(
            db,
            db_batch,
            batch.model_dump(exclude_unset=True),
            user_id=owner_id_of(current_user),
        )
    except BatchError as exc:
        raise _http_error(exc)


# Delete a batch by ID


@router.delete("/batches/{batch_id}", status_code=204)
def delete_batch(batch_id: int, db: Session = Depends(get_db)):
    """Delete a batch, and the recipe copy that existed only for it (#411).

    Answers 204 with no body (#233).

    See ``batch_service.delete_batch``.
    """
    try:
        attachment_paths = batch_service.delete_batch(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)
    # The copy's attachment rows went with it; their files are removed only
    # now that the delete has committed (#552), as ``DELETE /recipes/{id}``
    # does since #545.
    for path in attachment_paths:
        remove_stored_file(path)


# Inventory Management Endpoints


@router.post("/batches/{batch_id}/consume-ingredients", response_model=dict)
def consume_ingredients(
    batch_id: int,
    request: schemas.ConsumeIngredientsRequest,
    db: Session = Depends(get_db),
):
    """
    Deduct ingredients from inventory for a batch.
    Creates batch_ingredients records and inventory_transactions.

    Each line must be one of this batch's own ingredient rows (400 otherwise,
    #577). Stock is taken off the stock ledger; a line the ledger has too
    little of is consumed and listed under ``ledger_warnings``. On a
    Brewfather-imported batch, a line the import already took off the stock
    ledger is skipped and listed under ``covered_by_import`` (#586).

    A line may name the ``stock_item_id`` to take from (404 when there is no
    such item). Left out, the batch's own links are followed before the name,
    as ``GET /batches/{id}/stock`` shows.
    """
    try:
        return inventory_service.consume_ingredients(db, batch_id, request)
    except (BatchError, InventoryError) as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error consuming ingredients: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/batches/{batch_id}/stock", response_model=List[schemas.BatchStockLine])
def get_batch_stock(batch_id: int, db: Session = Depends(get_db)):
    """Each of the batch's ingredients with what is in stock of it.

    Which stock item it would be taken from and why, how much is on hand, and
    whether it was taken for this batch already.
    """
    try:
        return inventory_service.batch_stock(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)


@router.post("/batches/{batch_id}/return-ingredients", response_model=dict)
def return_ingredients(
    batch_id: int,
    request: schemas.ReturnIngredientsRequest,
    db: Session = Depends(get_db),
):
    """Put ingredients this batch took back into stock.

    Undoes ``consume-ingredients`` for the lines named, and nothing else: a
    line that was not taken, or that a Brewfather import took, is listed under
    ``not_taken``.
    """
    try:
        return inventory_service.return_ingredients(db, batch_id, request)
    except BatchError as exc:
        raise _http_error(exc)


@router.get(
    "/batches/{batch_id}/ingredient-tracking",
    response_model=schemas.IngredientTrackingResponse,
)
def get_ingredient_tracking(batch_id: int, db: Session = Depends(get_db)):
    """
    Get ingredient consumption tracking for a batch.
    Returns consumed ingredients and related transactions.
    """
    try:
        return inventory_service.ingredient_tracking(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error getting ingredient tracking: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/batches/check-inventory-availability/{recipe_id}",
    response_model=List[schemas.InventoryAvailability],
)
def check_inventory_availability(recipe_id: int, db: Session = Depends(get_db)):
    """
    Check inventory availability for a recipe's ingredients.
    Returns availability status for each ingredient.
    """
    try:
        return inventory_service.recipe_availability(db, recipe_id)
    except InventoryError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error checking inventory availability: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


class IngredientSourcingUpdate(WriteModel):
    # The four buckets of ``batches.ingredient_sourcing``; anything else is a
    # 422 (#523) instead of a new, never-read bucket.
    ingredient_type: Literal["fermentable", "hop", "misc", "yeast"]
    ingredient_name: str
    supplier_product_id: Optional[int]  # None to clear the pairing


@router.patch("/batches/{batch_id}/ingredient-sourcing", response_model=schemas.Batch)
def update_ingredient_sourcing(
    batch_id: int,
    update: IngredientSourcingUpdate,
    db: Session = Depends(get_db),
):
    """Link (or unlink) a recipe ingredient to a specific supplier product for this batch.

    404 when the batch or the supplier product does not exist.
    """
    batch = _get_batch_or_404(db, batch_id)
    try:
        return batch_service.set_ingredient_sourcing(
            db,
            batch,
            update.ingredient_type,
            update.ingredient_name,
            update.supplier_product_id,
        )
    except BatchError as exc:
        raise _http_error(exc)


# The batch's own ingredient amounts (#604)


@router.patch(
    "/batches/{batch_id}/ingredients/{kind}/{ingredient_id}",
    response_model=schemas.Batch,
    summary="Save one amount on one of the batch's ingredient rows",
)
def set_batch_ingredient_amount(
    batch_id: int,
    kind: Literal["fermentables", "hops", "miscs", "yeasts"],
    ingredient_id: int,
    update: schemas.BatchIngredientAmountUpdate,
    db: Session = Depends(get_db),
):
    """What the planning card's amount boxes save.

    The amount only, in the row's own unit (kg for a malt, g for a hop). 404
    when the batch does not exist or the id is not one of its rows of that
    kind. Answers with the batch, as ``GET /batches/{id}`` does.
    """
    batch = _get_batch_or_404(db, batch_id)
    try:
        return batch_service.set_ingredient_amount(
            db, batch, kind, ingredient_id, update.amount
        )
    except BatchError as exc:
        raise _http_error(exc)


@router.post(
    "/batches/{batch_id}/scale",
    response_model=schemas.Batch,
    summary="Scale the batch: every ingredient amount and the size together",
)
def scale_batch(
    batch_id: int,
    request: schemas.BatchScaleRequest,
    db: Session = Depends(get_db),
):
    """Scale the batch's malts, hops and miscs to a new size, in one commit.

    See ``batch_service.scale_batch``. 400 for a batch with no size to scale
    from. ``PUT /batches/{id}`` with ``batch_size`` still sets the size alone.
    """
    batch = _get_batch_or_404(db, batch_id)
    try:
        return batch_service.scale_batch(db, batch, request.target_batch_size)
    except BatchError as exc:
        raise _http_error(exc)


# Update batch status with validation and logging


@router.put("/batches/{batch_id}/status", response_model=schemas.Batch)
def update_batch_status(
    batch_id: int,
    status_update: schemas.StatusUpdateRequest,
    db: Session = Depends(get_db),
):
    """
    Update batch status with state machine validation.

    Status changes are validated to ensure valid transitions and logged in workflow history.
    """
    db_batch = _get_batch_or_404(db, batch_id)
    try:
        return batch_service.change_status(
            db,
            db_batch,
            status_update.status,
            status_update.notes,
            today=status_update.today,
        )
    except BatchError as exc:
        raise _http_error(exc)


# Packaging: the one endpoint that writes a packaging record (#399)


@router.post(
    "/batches/{batch_id}/package",
    response_model=schemas.BatchPackageResponse,
    summary="Record how the batch was kegged or bottled, and move it to conditioning",
)
def package_batch(
    batch_id: int,
    request: schemas.BatchPackageRequest,
    db: Session = Depends(get_db),
):
    """Write the packaging record, in one transaction.

    See ``batch_service.record_packaging``. A ``fermenting`` batch is moved to
    ``conditioning`` by the same save; a ``conditioning`` batch has the record
    written and keeps its status. Any other status is a 400 that leaves no
    field changed and no history row behind.

    Devices still assigned to the batch are unassigned by the same save (the
    beer is out of the fermenter they measure); the answer names them in
    ``unassigned_devices``.
    """
    db_batch = _get_batch_or_404(db, batch_id)
    # Read before packaging, which takes them off the batch.
    devices_on_batch = batch_service.assigned_device_names(db, batch_id)
    try:
        db_batch, warnings = batch_service.record_packaging(db, db_batch, request)
    except BatchError as exc:
        raise _http_error(exc)

    return schemas.BatchPackageResponse(
        batch=db_batch,
        warnings=warnings,
        unassigned_devices=devices_on_batch,
        co2_volumes=db_batch.co2_volumes,
        suggested_ready_to_drink_date=batch_service.suggested_ready_to_drink_date(
            db_batch.packaging_date, db_batch.carbonation_method
        ),
    )


# Get workflow history for a batch


@router.get(
    "/batches/{batch_id}/workflow", response_model=List[schemas.BatchWorkflowHistory]
)
def get_batch_workflow(batch_id: int, db: Session = Depends(get_db)):
    """
    Get the complete workflow history for a batch.

    Returns all status changes in chronological order (most recent first).
    """
    try:
        return batch_service.workflow_history(db, batch_id)
    except BatchError as exc:
        raise _http_error(exc)


# Get valid transitions for a batch's current status


@router.get("/batches/{batch_id}/status/transitions")
def get_batch_status_transitions(batch_id: int, db: Session = Depends(get_db)):
    """
    Get the valid status transitions for a batch's current status.

    Returns a list of statuses that the batch can transition to.
    """
    try:
        current_status, valid_transitions = batch_service.status_transitions(
            db, batch_id
        )
    except BatchError as exc:
        raise _http_error(exc)

    return {
        "current_status": current_status.value,
        "valid_transitions": [s.value for s in valid_transitions],
    }
