# Database/Schemas/choices.py

from pydantic import ConfigDict
from Database.Schemas.strict_input import WriteModel

CHOICE_BASE_EXAMPLE = {
    "choice_text": "Dry hop for four days at 18°C",
    "is_correct": True,
}


class ChoiceBase(WriteModel):
    choice_text: str
    is_correct: bool

    model_config = ConfigDict(
        from_attributes=True, json_schema_extra={"example": CHOICE_BASE_EXAMPLE}
    )


class Choice(ChoiceBase):
    """A stored choice, as ``GET /questions`` returns it.

    ``ChoiceBase`` is a request body (one row of ``POST /questions``), so it
    refuses an undeclared key; the read side must not (#430).
    """

    model_config = ConfigDict(extra="ignore", from_attributes=True)
