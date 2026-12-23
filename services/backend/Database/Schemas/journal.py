"""Request and response models for ``/journal`` (``0106``)."""

from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from Database.flavours import readable_tasted_flavours
from Database.Schemas.strict_input import InputBound, Percentage, WriteModel
from Database.Schemas.tastings import TASTING_EXAMPLE, TastedFlavour, TastingWrite

BeverageType = Literal["beer", "cider"]
DrinkAgain = Literal["yes", "maybe", "no"]
PhotoKind = Literal["bottle", "label", "tap_list", "other"]

#: A long note is a page. The bound keeps one entry from filling the database.
NOTES_MAX = 10_000

DRINK_EXAMPLE = {
    **TASTING_EXAMPLE,
    "beverage_type": "beer",
    "drink_name": "Harbour Pils",
    "brewery": "Example Brewing",
    "style": "German Pils",
    "abv": 4.9,
    "ibu": 34,
    "hops": "Tettnanger",
    "place": "Example Brewing taproom",
    "trip": "Autumn trip",
    "drink_again": "yes",
}


def _tidy(value: Optional[str]) -> Optional[str]:
    """One line without the spaces around it; an empty one is "not said".

    PostgreSQL refuses a NUL in text with a 500, and pasted text may hold one.
    """
    return " ".join((value or "").replace("\x00", "").split()) or None


def _line(length: int):
    return Annotated[Optional[str], Field(max_length=length), AfterValidator(_tidy)]


class JournalEntryWrite(TastingWrite):
    """The fields of an entry. Only the keys that are sent change."""

    notes: Optional[str] = Field(None, max_length=NOTES_MAX)
    beverage_type: Optional[BeverageType] = None
    drink_name: _line(200) = None
    brewery: _line(200) = None
    style: _line(120) = Field(None, description="Free text")
    abv: Percentage = None
    ibu: Annotated[Optional[float], InputBound(ge=0, le=1000)] = None
    hops: _line(500) = None
    place: _line(200) = None
    trip: _line(120) = Field(None, description="Entries with the same name are one trip")
    drink_again: Optional[DrinkAgain] = Field(None, description="Would I drink it again")

    @field_validator("notes")
    @classmethod
    def _no_nul(cls, value: Optional[str]) -> Optional[str]:
        return value.replace("\x00", "") if value else value

    model_config = ConfigDict(json_schema_extra={"example": DRINK_EXAMPLE})


class JournalPhotoUpdate(WriteModel):
    kind: PhotoKind


class JournalPhoto(BaseModel):
    client_id: str
    kind: str
    width: int
    height: int
    size_bytes: int = Field(description="The picture and its thumbnail together")

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class JournalEntry(BaseModel):
    client_id: str = Field(description="The UUID the client gave it")
    tasted_at: Optional[datetime] = None
    rating: Optional[int] = None
    notes: Optional[str] = None
    flavours: List[TastedFlavour] = Field(default_factory=list)
    beverage_type: Optional[str] = None
    drink_name: Optional[str] = None
    brewery: Optional[str] = None
    style: Optional[str] = None
    abv: Optional[float] = None
    ibu: Optional[float] = None
    hops: Optional[str] = None
    place: Optional[str] = None
    trip: Optional[str] = None
    drink_again: Optional[str] = None
    photos: List[JournalPhoto] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    # Tolerant on purpose: whatever the column holds, the list is readable.
    @field_validator("flavours", mode="before")
    @classmethod
    def _flavours_are_readable(cls, value):
        return readable_tasted_flavours(value)

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {
                "client_id": "6f1f5f0e-6b0e-4c7e-9d55-0d1c8a1f2b3c",
                **DRINK_EXAMPLE,
                "photos": [
                    {
                        "client_id": "0b2f7a52-3a53-4f0b-8f5a-5b0f6f0f9a11",
                        "kind": "label",
                        "width": 1500,
                        "height": 2000,
                        "size_bytes": 612345,
                    }
                ],
                "created_at": "2026-12-12T18:31:00Z",
                "updated_at": "2026-12-12T18:31:00Z",
            }
        },
    )
