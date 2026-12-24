# api/endpoints/shared_recipes.py
#
# A thin router over ``modules/shared_recipes.py``: the public recipe
# collection, a copy of one of its recipes, and what sharing one's own recipe
# would publish. Reads are for every signed-in user, the two POSTs for a
# writer (``_READ_WRITE`` in ``api/router.py``).

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import Database.Schemas as schemas
from Database.Schemas.strict_input import WriteModel
from auth import owner_id_of, require_writer
from database import get_db
from modules import recipe_service, shared_recipes
from modules.recipe_service import RecipeError
from modules.shared_recipe_format import as_document, recipe_preview
from modules.shared_recipes import SharedRecipesError
from utils.http_errors import raise_for_db_write

router = APIRouter()

_HTTP_STATUS = {
    shared_recipes.SharedRecipesOff: 409,
    shared_recipes.SharedRecipesUnavailable: 503,
    shared_recipes.SharedRecipeNotFound: 404,
    shared_recipes.SharedRecipeUnreadable: 502,
    shared_recipes.SharingRefused: 409,
    recipe_service.RecipeNotFound: 404,
    recipe_service.DuplicateRecipeName: 409,
}


def _http_error(exc) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


class SharedStyleRef(BaseModel):
    name: str
    code: Optional[str] = None
    guide: Optional[str] = None


class SharedRating(BaseModel):
    # 1 to 5, over everybody who rated it.
    average: float
    count: int


class SharedRatingNote(BaseModel):
    by: str
    score: int
    date: str
    note: str


class SharedRatingDetail(SharedRating):
    # How many gave 1, 2, 3, 4 and 5; null when only the average is known.
    scores: Optional[List[int]] = None
    notes: List[SharedRatingNote] = Field(default_factory=list)


class SharedRecipeSummary(BaseModel):
    slug: str
    name: str
    beverage_type: str
    style: Optional[SharedStyleRef] = None
    author: str
    licence: str
    summary: str
    brewed: str
    date_added: str
    tags: List[str] = Field(default_factory=list)
    batch_size_l: float
    og: float
    fg: float
    abv_percent: float
    ibu: Optional[float] = None
    colour_ebc: Optional[float] = None
    # Null until somebody has rated it.
    rating: Optional[SharedRating] = None


class SharedRecipeList(BaseModel):
    # ``off`` and ``unavailable`` are states the page shows, not errors: this
    # route answers 200 in all four.
    status: Literal["fresh", "cached", "unavailable", "off"]
    message: Optional[str] = None
    # When the copy the list is made from was last confirmed.
    fetched_at: Optional[datetime] = None
    # The whole collection, whatever the filters leave of it.
    total: int
    beverage_types: List[str]
    styles: List[str]
    # Enough recipes were rated lately for the sort "trending"; without it that
    # sort answers with the newest.
    trending: bool = False
    items: List[SharedRecipeSummary]


class SharedRecipeDetail(BaseModel):
    status: Literal["fresh", "cached"]
    fetched_at: datetime
    # The recipe on the collection's own public page.
    url: str
    # The OG and FG to show: the author's target, else the estimate.
    og: float
    fg: float
    # The file, in the shared format (``modules/shared_recipe_format.py``),
    # with ``calculated`` worked out by this install.
    recipe: Dict[str, Any]
    # The same recipe in this app's own fields, as a copy of it will be.
    preview: Dict[str, Any]
    rating: Optional[SharedRatingDetail] = None


class ShareRequest(WriteModel):
    """The dialog's choices. A key left out gets its starting value."""

    author: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    include_notes: bool = False
    brewed: Optional[bool] = None
    # "I wrote this recipe": asked when it carries somebody else's name.
    confirmed: bool = False


class SharePreview(BaseModel):
    author: str
    description: str
    brewed: bool
    include_notes: bool
    has_notes: bool
    written_by: Optional[str] = None
    based_on: Optional[Dict[str, Any]] = None
    problems: List[str]
    ready: bool
    document: Optional[Dict[str, Any]] = None
    # The file word for word: what will be public, and nothing else is.
    text: Optional[str] = None
    file_name: Optional[str] = None
    # The empty form, and the form with the recipe filled in. The second is
    # null when the recipe does not fit in an address (``too_long``).
    form_url: Optional[str] = None
    submit_url: Optional[str] = None
    too_long: bool = False


@router.get("/shared-recipes", response_model=SharedRecipeList)
def list_shared_recipes(
    search: Optional[str] = Query(None, max_length=100),
    beverage_type: Optional[schemas.BeverageTypeName] = Query(None),
    style: Optional[str] = Query(None, max_length=100),
    sort: shared_recipes.SortName = Query("newest"),
):
    """The public recipe collection. Asks its server at most once an hour."""
    result = shared_recipes.list_recipes(
        search=search, beverage_type=beverage_type, style=style, sort=sort
    )
    return {**result, "items": [entry.model_dump() for entry in result["items"]]}


@router.get("/shared-recipes/{slug}", response_model=SharedRecipeDetail)
def get_shared_recipe(slug: str):
    try:
        shared = shared_recipes.get_recipe(slug)
    except SharedRecipesError as exc:
        raise _http_error(exc)
    ratings = shared_recipes.get_ratings(shared)
    return SharedRecipeDetail(
        status=shared.status,
        fetched_at=shared.fetched_at,
        url=shared.url,
        **shared_recipes.shown_gravities(shared.recipe),
        recipe=as_document(shared.recipe),
        preview=recipe_preview(shared.recipe),
        rating=shared.rating and {
            **shared.rating.model_dump(),
            **(ratings.model_dump(include={"scores", "notes"}) if ratings else {}),
        },
    )


@router.post("/shared-recipes/{slug}/copy", response_model=schemas.Recipe, status_code=201)
def copy_shared_recipe(
    slug: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_writer),
):
    """Copy a shared recipe to the signed-in user's own recipes."""
    try:
        return shared_recipes.copy_recipe(db, slug, owner_id_of(current_user))
    except (SharedRecipesError, RecipeError) as exc:
        raise _http_error(exc)
    except Exception as exc:
        raise_for_db_write(exc, db)


@router.post("/recipes/{recipe_id}/share", response_model=SharePreview)
def preview_share(
    recipe_id: int,
    choices: ShareRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_writer),
):
    """What sharing this recipe would make public. Sends and stores nothing."""
    try:
        return shared_recipes.share_recipe(
            db, recipe_id, current_user, **choices.model_dump()
        )
    except (SharedRecipesError, RecipeError) as exc:
        raise _http_error(exc)
