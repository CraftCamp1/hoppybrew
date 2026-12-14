# api/endpoints/style_guidelines.py

from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from api.deprecated_paths import add_deprecated_aliases
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models as models
import Database.Schemas as schemas
from typing import List
from modules.pagination import PaginationParams, paginate

router = APIRouter()

# Style Guidelines Endpoints


@router.get("/style-guidelines", response_model=List[schemas.StyleGuideline])
def get_all_style_guidelines(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Return all style guidelines.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all guidelines (unchanged legacy behaviour).
    """
    return paginate(db.query(models.StyleGuidelines), response, pagination)


@router.get(
    "/style-guidelines/{guideline_id}",
    response_model=schemas.StyleGuideline,
)
def get_style_guideline(guideline_id: int, db: Session = Depends(get_db)):
    guideline = (
        db.query(models.StyleGuidelines)
        .filter(models.StyleGuidelines.id == guideline_id)
        .first()
    )
    if not guideline:
        raise HTTPException(status_code=404, detail="Style Guideline not found")
    return guideline


@router.post("/style-guidelines", response_model=schemas.StyleGuideline, status_code=201)
def create_style_guideline(
    guideline: schemas.StyleGuidelineBaseCreate, db: Session = Depends(get_db)
):
    try:
        db_guideline = models.StyleGuidelines(**guideline.model_dump())
        db.add(db_guideline)
        db.commit()
        db.refresh(db_guideline)
        return db_guideline
    except Exception as e:
        raise_for_db_write(e, db)


@router.delete("/style-guidelines/{guideline_id}", status_code=204)
def delete_style_guideline(guideline_id: int, db: Session = Depends(get_db)):
    """Delete a style guideline. Answers 204 with no body (#233)."""
    guideline = (
        db.query(models.StyleGuidelines).filter(models.StyleGuidelines.id == guideline_id).first()
    )
    if not guideline:
        raise HTTPException(status_code=404, detail="Style Guideline not found")
    db.delete(guideline)
    db.commit()


@router.put("/style-guidelines/{guideline_id}", response_model=schemas.StyleGuideline)
def update_style_guideline(
    guideline_id: int,
    guideline: schemas.StyleGuidelineBaseCreate,
    db: Session = Depends(get_db),
):
    db_guideline = (
        db.query(models.StyleGuidelines).filter(models.StyleGuidelines.id == guideline_id).first()
    )
    if not db_guideline:
        raise HTTPException(status_code=404, detail="Style Guideline not found")
    for key, value in guideline.model_dump().items():
        setattr(db_guideline, key, value)
    db.commit()
    db.refresh(db_guideline)
    return db_guideline


# ``/style_guidelines`` was the old name, the one snake_case resource (#233).
# It answers for one release; see api/deprecated_paths.py.
add_deprecated_aliases(router, old="/style_guidelines", new="/style-guidelines")
