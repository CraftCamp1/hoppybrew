"""Request and response models for ``/batches/{id}/annotations`` (``0076``).

A note is either a moment (``ends_at`` null) or a window, and either about one
fermenter (``device_id``) or the whole batch (null). The response carries what
the fermentation chart needs to draw it without a second lookup: the times,
the fermenter id (its colour comes from the same device-id order the series
use), and the fermenter's name for the tooltip.
"""

from datetime import datetime
from typing import ClassVar, FrozenSet, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from Database.Schemas.strict_input import WriteModel

AnnotationKind = Literal["setup", "action", "observation", "problem", "auto"]
# What a brewer may choose. ``auto`` is HoppyBrew's own and is never typed in.
UserAnnotationKind = Literal["setup", "action", "observation", "problem"]

TITLE_MAX = 120

ANNOTATION_EXAMPLE = {
    "starts_at": "2026-12-07T19:45:00+01:00",
    "ends_at": None,
    "device_id": 1,
    "kind": "setup",
    "title": "Heat belt on",
    "body": "FermZilla A was at 17.4 C, set the controller to 19 C",
}


class BatchAnnotationCreate(WriteModel):
    starts_at: datetime = Field(..., description="When it happened, or the window start")
    ends_at: Optional[datetime] = Field(
        None, description="Window end; null for a single moment"
    )
    device_id: Optional[int] = Field(
        None,
        description=(
            "The fermenter the note is about, by the device in it; must be one "
            "this batch has used. Null for the whole batch"
        ),
    )
    kind: UserAnnotationKind = Field("observation", description="What sort of note")
    title: str = Field(..., min_length=1, max_length=TITLE_MAX)
    body: Optional[str] = Field(None, description="The longer story, if any")

    model_config = ConfigDict(json_schema_extra={"example": ANNOTATION_EXAMPLE})


class BatchAnnotationUpdate(WriteModel):
    """Partial update. ``ends_at``/``device_id``/``body`` may be sent as null to
    clear them; the rest map onto NOT NULL columns and refuse null."""

    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"starts_at", "kind", "title"})

    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    device_id: Optional[int] = None
    kind: Optional[UserAnnotationKind] = None
    title: Optional[str] = Field(None, min_length=1, max_length=TITLE_MAX)
    body: Optional[str] = None


class BatchAnnotation(BaseModel):
    id: int
    batch_id: int
    starts_at: datetime
    ends_at: Optional[datetime] = None
    device_id: Optional[int] = None
    device_name: Optional[str] = Field(
        None, description="The fermenter's device name, for a tooltip"
    )
    kind: AnnotationKind
    title: str
    body: Optional[str] = None
    source: Literal["user", "system"]
    system_key: Optional[str] = Field(
        None, description="Set on HoppyBrew's own notes: what wrote it"
    )
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
