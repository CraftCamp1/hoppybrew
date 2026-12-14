from fastapi import APIRouter, HTTPException, Depends, Response
from sqlalchemy.orm import Session
from database import get_db
from utils.http_errors import raise_for_db_write
import Database.Models.questions as question_models
import Database.Models.choices as choice_models
import Database.Schemas.questions as question_schemas
from typing import List
from modules.pagination import PaginationParams, paginate

router = APIRouter()


@router.post("/questions", response_model=question_schemas.QuestionWithID, status_code=201)
def create_questions(
    question: question_schemas.QuestionBase, db: Session = Depends(get_db)
):
    try:
        # Create the main question entry

        db_question = question_models.Questions(question_text=question.question_text)
        db.add(db_question)
        db.commit()
        db.refresh(db_question)
        # Create associated choices

        for choice in question.choices:
            db_choice = choice_models.Choices(
                choice_text=choice.choice_text,
                is_correct=choice.is_correct,
                question_id=db_question.id,
            )
            db.add(db_choice)
            db.commit()
            db.refresh(db_choice)
        db_question.choices = (
            db.query(choice_models.Choices)
            .filter(choice_models.Choices.question_id == db_question.id)
            .all()
        )
        return db_question
    except Exception as e:
        raise_for_db_write(e, db)


@router.get("/questions", response_model=List[question_schemas.QuestionWithID])
def get_all_questions(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """Return all questions with their choices.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all questions (unchanged legacy behaviour).
    """
    questions = paginate(
        db.query(question_models.Questions), response, pagination
    )
    for question in questions:
        question.choices = (
            db.query(choice_models.Choices)
            .filter(choice_models.Choices.question_id == question.id)
            .all()
        )
    return questions


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(question_id: int, db: Session = Depends(get_db)):
    """Delete a question. Answers 204 with no body (#233)."""
    question = (
        db.query(question_models.Questions)
        .filter(question_models.Questions.id == question_id)
        .first()
    )
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    db.delete(question)
    db.commit()
