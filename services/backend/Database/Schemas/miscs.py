from pydantic import ConfigDict
from typing import Optional

from Database.Schemas.numeric_fields import BlankableFloat
from Database.Schemas.strict_input import (
    NonNegative,
    NonNegativeInt,
    WriteModel,
)

MISC_BASE_EXAMPLE = {
    "name": "Irish Moss",
    "type": "Fining",
    "use": "Boil",
    "amount_is_weight": True,
    "use_for": "Wort clarification",
    "notes": "Add during the last 10 minutes of the boil.",
    "amount": 14,
    "time": 10,
    "display_amount": "14 g",
    "inventory": 240,
    "display_time": "10 min",
    "batch_size": 20,
}


class MiscBase(WriteModel):
    name: str
    type: Optional[str] = None
    use: Optional[str] = None
    amount_is_weight: Optional[bool] = None
    use_for: Optional[str] = None
    notes: Optional[str] = None
    amount: NonNegative = None
    # A float, as both columns are: ``recipe_miscs.time`` always was, and
    # ``inventory_miscs.time`` is since 0089_column_types (#604). As an
    # ``int`` here, a stored 7.5 could be neither written nor read back.
    time: NonNegative = None
    display_amount: Optional[str] = None
    # Float since #221 widened the column. Still tolerates the string
    # form older clients send.
    inventory: BlankableFloat = None
    display_time: Optional[str] = None
    batch_size: NonNegative = None

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": MISC_BASE_EXAMPLE},
    )


class RecipeMiscBase(MiscBase):
    """Schema for recipe miscs with additional fields"""

    stock_item_id: Optional[int] = None
    stage: Optional[str] = None  # mash/boil/fermentation
    duration: NonNegativeInt = None  # duration in minutes


class RecipeMisc(RecipeMiscBase):
    id: int
    recipe_id: int

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**MISC_BASE_EXAMPLE, "id": 1, "recipe_id": 12}},
    )


class InventoryMiscBase(MiscBase):
    model_config = ConfigDict(json_schema_extra={"example": MISC_BASE_EXAMPLE})


class InventoryMiscCreate(InventoryMiscBase):
    # Allow linking the new misc to a batch so additions made while correcting a
    # plan (e.g. forgotten Campden / yeast nutrient) attach to that batch. #66
    batch_id: Optional[int] = None


class InventoryMisc(InventoryMiscBase):
    id: int
    batch_id: Optional[int] = None  # Allow batch_id to be None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**MISC_BASE_EXAMPLE, "id": 15, "batch_id": 5}},
    )
