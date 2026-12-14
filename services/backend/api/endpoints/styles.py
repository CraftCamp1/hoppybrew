from fastapi import APIRouter, Response
from typing import Annotated, List
from fastapi import Depends
from database import get_db
from sqlalchemy.orm import Session
import Database.Models as models
import Database.Schemas as schemas
from modules.pagination import PaginationParams, paginate

db_dependency = Annotated[Session, Depends(get_db)]
router = APIRouter()


@router.get(
    "/styles",
    response_model=List[schemas.Style],
    summary="List beer style definitions",
    response_description="A collection of BJCP style entries defined in the system.",
)
def get_all_styles(
    response: Response,
    db: db_dependency,
    pagination: PaginationParams = Depends(),
) -> List[schemas.Style]:
    """Return all BJCP style definitions available in the catalogue.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all styles (unchanged legacy behaviour).
    """
    return paginate(db.query(models.Styles), response, pagination)
