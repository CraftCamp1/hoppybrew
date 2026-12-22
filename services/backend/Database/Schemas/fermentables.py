from pydantic import ConfigDict
from typing import Annotated, Optional
from datetime import date
from Database.Schemas.strict_input import (
    Gravity,
    NonNegative,
    NonNegativeInt,
    Percentage,
    TemperatureC,
    WriteModel,
    numeric_column_bound,
)

# ``cost_per_unit`` is NUMERIC(10, 4) on recipe_fermentables and
# inventory_fermentables since 0080_money_numeric (#316), so it is bounded by
# what that column holds (#417). It stays a ``float`` here on purpose: the read
# schemas inherit this field, and a ``Decimal`` would turn the JSON number the
# frontend reads into a string. The column, not this type, is what keeps the
# stored value exact.
CostPerUnit = Annotated[Optional[float], numeric_column_bound(10, 4)]

FERMENTABLE_BASE_EXAMPLE = {
    "name": "Pilsner Malt",
    "type": "Grain",
    "yield_": 80.0,
    "color": 2,
    "origin": "Germany",
    "supplier": "Weyermann",
    "notes": "Light-bodied base malt ideal for lagers.",
    "potential": 1.037,
    "amount": 4.5,
    "cost_per_unit": 1.25,
    "manufacturing_date": "2024-01-15",
    "expiry_date": "2025-01-15",
    "lot_number": "LOT-20240115",
    "exclude_from_total": False,
    "not_fermentable": False,
    "description": "Highly modified malt delivering a clean malt backbone.",
    "substitutes": "German Pils, Bohemian Pilsner",
    "used_in": "Hoppy Lager",
}

INVENTORY_FERMENTABLE_EXAMPLE = {
    **FERMENTABLE_BASE_EXAMPLE,
    "alpha": 0.0,
    "beta": 0.0,
    "form": "Grain",
    "use": "Mash",
    "amount_is_weight": True,
    "product_id": "MALT-PLS-001",
    "min_temperature": 10.0,
    "max_temperature": 25.0,
    "flocculation": None,
    "attenuation": None,
    "max_reuse": None,
    "inventory": 18.0,
    "display_amount": "4.5 kg",
    "display_time": "Mash",
    "batch_size": 20.0,
}


class FermentableBase(WriteModel):
    name: str
    type: Optional[str] = None
    yield_: Percentage = None
    color: NonNegative = None
    origin: Optional[str] = None
    supplier: Optional[str] = None
    notes: Optional[str] = None
    potential: Gravity = None  # Change to float
    amount: NonNegative = None
    cost_per_unit: CostPerUnit = None
    manufacturing_date: Optional[date] = None
    expiry_date: Optional[date] = None
    lot_number: Optional[str] = None
    exclude_from_total: Optional[bool] = None
    not_fermentable: Optional[bool] = None
    # Juice (docs/beverage-types.md): heat treated; lists a preservative.
    pasteurised: Optional[bool] = None
    has_preservatives: Optional[bool] = None
    description: Optional[str] = None
    substitutes: Optional[str] = None
    used_in: Optional[str] = None

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": FERMENTABLE_BASE_EXAMPLE},
    )


class RecipeFermentableBase(FermentableBase):
    """Schema for recipe fermentables with additional fields"""

    stock_item_id: Optional[int] = None
    stage: Optional[str] = None  # mash/boil/fermentation
    duration: NonNegativeInt = None  # duration in minutes
    # False: ``amount`` is litres and ``potential`` the liquid's own specific
    # gravity (juice). None or True: kilograms, as before.
    amount_is_weight: Optional[bool] = None


class RecipeFermentable(RecipeFermentableBase):
    id: int
    recipe_id: int

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {**FERMENTABLE_BASE_EXAMPLE, "id": 1, "recipe_id": 12}
        },
    )


class InventoryFermentableBase(FermentableBase):
    alpha: Percentage = None  # Specific to hops
    beta: Percentage = None  # Specific to hops
    form: Optional[str] = None  # Specific to hops
    use: Optional[str] = None  # Specific to hops and miscs
    amount_is_weight: Optional[bool] = None  # Specific to miscs and yeasts
    stage: Optional[str] = None  # mash/boil/fermentation, as on a recipe row
    product_id: Optional[str] = None  # Specific to yeasts
    min_temperature: TemperatureC = None  # Specific to yeasts
    max_temperature: TemperatureC = None  # Specific to yeasts
    flocculation: Optional[str] = None  # Specific to yeasts
    attenuation: Percentage = None  # Specific to yeasts
    max_reuse: NonNegativeInt = None  # Specific to yeasts
    inventory: Optional[float] = None  # Specific to all
    display_amount: Optional[str] = None  # Specific to all
    display_time: Optional[str] = None  # Specific to all
    batch_size: NonNegative = None  # Specific to miscs

    model_config = ConfigDict(
        json_schema_extra={"example": INVENTORY_FERMENTABLE_EXAMPLE}
    )


class InventoryFermentableCreate(InventoryFermentableBase):
    # The batch the row belongs to, as ``InventoryMiscCreate`` has it: what a
    # cider is back-sweetened with is a fermentable row of the batch, added
    # after fermentation with the stage "Back-sweeten" (``modules/must.py``).
    # Left out of a PUT, the row stays on the batch it is on.
    batch_id: Optional[int] = None


class InventoryFermentable(InventoryFermentableBase):
    id: int
    batch_id: Optional[int] = None  # Allow batch_id to be None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {**INVENTORY_FERMENTABLE_EXAMPLE, "id": 3, "batch_id": 7}
        },
    )
