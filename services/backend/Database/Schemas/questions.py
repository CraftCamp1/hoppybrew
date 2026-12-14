from pydantic import ConfigDict
from typing import List
from .choices import Choice, ChoiceBase
from Database.Schemas.strict_input import WriteModel

QUESTION_BASE_EXAMPLE = {
    "question_text": "How long should the dry hop rest for a hazy IPA?",
    "choices": [
        {"choice_text": "24 hours at 10°C", "is_correct": False},
        {"choice_text": "4 days at 18°C", "is_correct": True},
        {"choice_text": "10 days at 5°C", "is_correct": False},
    ],
}


class QuestionBase(WriteModel):
    question_text: str
    choices: List[ChoiceBase]

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": QUESTION_BASE_EXAMPLE},
    )


class QuestionWithID(QuestionBase):
    id: int
    choices: List[Choice]

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**QUESTION_BASE_EXAMPLE, "id": 42}},
    )
