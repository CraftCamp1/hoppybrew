from pydantic import ConfigDict
from typing import Optional

from Database.Schemas.numeric_fields import BlankableFloat
from Database.Schemas.strict_input import (
    NonNegative,
    NonNegativeInt,
    Percentage,
    WriteModel,
)

HOP_BASE_EXAMPLE = {
    "name": "Cascade",
    "origin": "USA",
    "alpha": 5.5,
    "type": "Aroma",
    "form": "Pellet",
    "beta": 6.0,
    "hsi": 15.0,
    "amount": 28.0,
    "use": "Boil",
    "time": 60,
    "notes": "Classic citrus and grapefruit aroma.",
    "display_amount": "28 g",
    "inventory": 4.5,
    "display_time": "60 min",
}


class HopBase(WriteModel):
    name: Optional[str] = None
    origin: Optional[str] = None
    alpha: Percentage = None
    type: Optional[str] = None
    form: Optional[str] = None
    beta: Percentage = None
    hsi: Percentage = None
    amount: NonNegative = None
    use: Optional[str] = None
    # Minutes, with decimals, as the columns are since 0090_rounding_leftovers
    # (#622). As ``int``, a 7.5 stored on SQLite could not be read back.
    time: NonNegative = None
    notes: Optional[str] = None
    display_amount: Optional[str] = None
    # Quantity on hand. A number since #221 widened the column; was Optional[str]
    # and would raise string_type on every stored value after the migration.
    inventory: BlankableFloat = None
    display_time: Optional[str] = None

    model_config = ConfigDict(
        from_attributes=True, json_schema_extra={"example": HOP_BASE_EXAMPLE}
    )


class RecipeHopBase(HopBase):
    """Schema for recipe hops with additional fields"""

    stock_item_id: Optional[int] = None
    stage: Optional[str] = None  # mash/boil/fermentation
    duration: NonNegativeInt = None  # duration in minutes


class RecipeHop(RecipeHopBase):
    id: int
    recipe_id: int

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**HOP_BASE_EXAMPLE, "id": 1, "recipe_id": 1}},
    )


class InventoryHopBase(HopBase):
    model_config = ConfigDict(json_schema_extra={"example": HOP_BASE_EXAMPLE})


class InventoryHopCreate(InventoryHopBase):
    pass


class InventoryHop(InventoryHopBase):
    id: int
    batch_id: Optional[int] = None  # Allow batch_id to be None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**HOP_BASE_EXAMPLE, "id": 7, "batch_id": 3}},
    )
