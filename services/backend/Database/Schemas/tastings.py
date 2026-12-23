"""Request and response models for ``/batches/{id}/tastings`` (``0105``)."""

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from Database.enums import TASTE_RATING_MAX, TASTE_RATING_MIN
from Database.flavours import TASTE_FLAVOURS_MAX, readable_tasted_flavours
from Database.Schemas.batches import FlavourKey
from Database.Schemas.strict_input import WriteModel

TASTING_EXAMPLE = {
    "tasted_at": "2026-12-12T18:30:00Z",
    "rating": 72,
    "notes": "Still a bit yeasty. The hops come through.",
    "flavours": [{"key": "orange", "strength": 2}, {"key": "yeasty", "strength": None}],
}


class TastedFlavourWrite(WriteModel):
    key: FlavourKey
    # Strict: ``true`` is not a hint.
    strength: Optional[StrictInt] = Field(
        None, ge=1, le=3, description="1 a hint, 2 clear, 3 strong; null when not said"
    )


class TastingWrite(WriteModel):
    """A tasting to add, or the fields of one to change.

    Changing one, a key that is left out keeps what is stored. Whether a
    flavour exists, whether the date can be right and whether anything is
    recorded at all is checked in ``modules/tasting_service.py``.
    """

    tasted_at: Optional[datetime] = Field(
        None,
        description=(
            "When it was tasted. A day alone is fine. Null: not known. Left "
            "out of a new tasting: now"
        ),
    )
    rating: Optional[int] = Field(
        None,
        ge=TASTE_RATING_MIN,
        le=TASTE_RATING_MAX,
        description="Out of 100. Null means unrated, and 0 is refused",
    )
    notes: Optional[str] = None
    flavours: Optional[List[TastedFlavourWrite]] = Field(
        None,
        max_length=TASTE_FLAVOURS_MAX,
        description="In the order they were picked. Null or an empty list: none",
    )

    model_config = ConfigDict(json_schema_extra={"example": TASTING_EXAMPLE})


class TastedFlavour(BaseModel):
    key: str
    strength: Optional[int] = Field(
        None, description="1 a hint, 2 clear, 3 strong; null when not said"
    )


class Tasting(BaseModel):
    id: int
    batch_id: Optional[int] = None
    tasted_at: Optional[datetime] = Field(None, description="Null when not known")
    rating: Optional[int] = None
    notes: Optional[str] = None
    flavours: List[TastedFlavour] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    # Tolerant on purpose: whatever the column holds, the list is readable.
    @field_validator("flavours", mode="before")
    @classmethod
    def _flavours_are_readable(cls, value: Any):
        return readable_tasted_flavours(value)

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 3,
                "batch_id": 11,
                **TASTING_EXAMPLE,
                "created_at": "2026-12-12T18:31:00Z",
                "updated_at": "2026-12-12T18:31:00Z",
            }
        },
    )
