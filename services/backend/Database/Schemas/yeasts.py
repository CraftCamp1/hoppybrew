from pydantic import ConfigDict
from typing import Optional
from datetime import datetime
from Database.Schemas.strict_input import (
    NonNegative,
    NonNegativeInt,
    Percentage,
    TemperatureC,
    WriteModel,
)

YEAST_BASE_EXAMPLE = {
    "name": "SafAle US-05",
    "type": "Ale",
    "form": "Dry",
    "amount": 11.5,
    "amount_is_weight": True,
    "laboratory": "Fermentis",
    "product_id": "US-05",
    "min_temperature": 18.0,
    "max_temperature": 28.0,
    "flocculation": "Medium",
    "attenuation": 78.0,
    "notes": "Clean fermenting American ale yeast with neutral profile.",
    "best_for": "American pale ales and IPAs",
    "times_cultured": 3,
    "max_reuse": 5,
    "add_to_secondary": False,
}


class YeastBase(WriteModel):
    name: str
    type: Optional[str] = None
    form: Optional[str] = None
    amount: NonNegative = None
    amount_is_weight: Optional[bool] = None
    laboratory: Optional[str] = None
    product_id: Optional[str] = None
    min_temperature: TemperatureC = None
    max_temperature: TemperatureC = None
    flocculation: Optional[str] = None
    attenuation: Percentage = None
    notes: Optional[str] = None
    best_for: Optional[str] = None
    times_cultured: NonNegativeInt = None
    max_reuse: NonNegativeInt = None
    add_to_secondary: Optional[bool] = None

    model_config = ConfigDict(
        from_attributes=True, json_schema_extra={"example": YEAST_BASE_EXAMPLE}
    )


class RecipeYeastBase(YeastBase):
    """Schema for recipe yeasts with additional fields"""

    stock_item_id: Optional[int] = None
    stage: Optional[str] = None  # mash/boil/fermentation
    duration: NonNegativeInt = None  # duration in minutes


class RecipeYeast(RecipeYeastBase):
    id: int
    recipe_id: int

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**YEAST_BASE_EXAMPLE, "id": 1, "recipe_id": 12}},
    )


class InventoryYeastBase(YeastBase):
    # Yeast management fields (inventory-specific)
    yeast_strain_id: Optional[int] = None
    manufacture_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    generation: NonNegativeInt = None  # 0 for commercial, >0 for harvested
    harvest_id: Optional[int] = None
    current_viability: Percentage = None  # Percentage 0-100
    last_viability_check: Optional[datetime] = None

    model_config = ConfigDict(json_schema_extra={"example": YEAST_BASE_EXAMPLE})


class InventoryYeastCreate(InventoryYeastBase):
    pass


class InventoryYeast(InventoryYeastBase):
    id: int
    batch_id: Optional[int] = None  # Allow batch_id to be None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={"example": {**YEAST_BASE_EXAMPLE, "id": 22, "batch_id": 5}},
    )
