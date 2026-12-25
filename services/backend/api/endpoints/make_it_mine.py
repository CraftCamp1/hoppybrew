"""Make it mine: a recipe turned into one that can be bought and brewed here.

A thin router over ``modules.make_it_mine.service`` (docs/make-it-mine.md).
The plan is a GET, so a viewer can look at it; only a writer saves.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import Database.Models as models
from auth import owner_id_of, require_writer
from database import get_db
from Database.Schemas.make_it_mine import (
    MakeItMineDraft,
    MakeItMineFigures,
    MakeItMinePlan,
    MakeItMineSave,
    MakeItMineSaved,
)
from modules import recipe_service
from modules.make_it_mine import service
from utils.http_errors import raise_for_db_write

router = APIRouter()

_HTTP_STATUS = {
    recipe_service.RecipeNotFound: 404,
    recipe_service.DuplicateRecipeName: 400,
    recipe_service.RecipeNotScalable: 400,
    service.NotForThisRecipe: 409,
    service.UnknownShop: 409,
}


def _http_error(exc: recipe_service.RecipeError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS.get(type(exc), 400), detail=exc.detail)


@router.get("/recipes/{recipe_id}/make-it-mine", response_model=MakeItMinePlan)
def get_make_it_mine_plan(recipe_id: int, db: Session = Depends(get_db)):
    """What the recipe needs, what can replace it, who sells it and what is in stock.

    Prices are what the shops had when they were last read, in euros. Writes
    nothing.
    """
    try:
        return service.plan_for(db, recipe_id)
    except recipe_service.RecipeError as exc:
        raise _http_error(exc)


@router.post("/recipes/{recipe_id}/make-it-mine/figures", response_model=MakeItMineFigures)
def make_it_mine_figures(recipe_id: int, body: MakeItMineDraft, db: Session = Depends(get_db)):
    """The gravity, strength, bitterness and colour of a version, next to the original's.

    What saving it would store, worked out by the same code. Writes nothing.
    """
    try:
        return service.figures_for(db, recipe_id, body)
    except recipe_service.RecipeError as exc:
        raise _http_error(exc)


@router.post("/recipes/{recipe_id}/make-it-mine", response_model=MakeItMineSaved, status_code=201)
def save_make_it_mine(
    recipe_id: int,
    body: MakeItMineSave,
    db: Session = Depends(get_db),
    current_user: Optional[models.Users] = Depends(require_writer),
):
    """Save the brewer's own version and put what it needs on the shopping list.

    Both or neither. The new recipe belongs to whoever is signed in and links
    to the one it was made from.
    """
    try:
        recipe, rows = service.save_version(db, recipe_id, body, owner_id_of(current_user))
    except recipe_service.RecipeError as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db, conflict_detail="Could not save this recipe")
    return MakeItMineSaved(recipe=recipe, shopping_rows=rows)
