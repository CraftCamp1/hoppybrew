from pydantic import Field, ConfigDict
from typing import Annotated, ClassVar, FrozenSet, Optional
from datetime import datetime
from decimal import Decimal

from Database.Schemas.numeric_fields import BlankableFloat
from Database.Schemas.strict_input import (
    NonNegativeInt,
    WriteModel,
    numeric_column_bound,
)
from Database.Schemas.auth import OwnerRef

# Both alkalinity columns of ``water`` are NUMERIC(8, 2); a number that does
# not fit used to reach PostgreSQL and come back as a 500 (#417). The six ion
# fields below are already bounded 0..10000, which is inside the column.
# Residual alkalinity is legitimately negative, so only its size is bounded.
TotalAlkalinity = Annotated[Optional[Decimal], numeric_column_bound(8, 2, ge=0)]
ResidualAlkalinity = Annotated[Optional[Decimal], numeric_column_bound(8, 2)]

WATER_PROFILE_EXAMPLE = {
    "name": "Burton-on-Trent IPA",
    "description": "Classic British brewing water profile ideal for hoppy, bitter beers",
    "profile_type": "target",
    "style_category": "IPA",
    "calcium": 275,
    "magnesium": 45,
    "sodium": 25,
    "chloride": 35,
    "sulfate": 650,
    "bicarbonate": 260,
    "ph": 8.0,
    "notes": "Idealized profile for hoppy ales with high sulfate to chloride ratio.",
}

SOURCE_PROFILE_EXAMPLE = {
    "name": "Reverse Osmosis Water",
    "description": "Starting water with minimal mineral content",
    "profile_type": "source",
    "calcium": 1,
    "magnesium": 0,
    "sodium": 8,
    "chloride": 4,
    "sulfate": 1,
    "bicarbonate": 16,
}


class WaterProfileBase(WriteModel):
    """
    Base schema for water profiles.

    Supports two types of profiles:
    - source: Starting water (e.g., RO water, tap water, distilled water)
    - target: Desired brewing water profile for specific beer styles
    """

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    profile_type: str = Field(default="source", pattern="^(source|target)$")
    style_category: Optional[str] = Field(None, max_length=100)

    # Ion concentrations (ppm)
    calcium: Decimal = Field(default=0, ge=0, le=10000)
    magnesium: Decimal = Field(default=0, ge=0, le=10000)
    sodium: Decimal = Field(default=0, ge=0, le=10000)
    chloride: Decimal = Field(default=0, ge=0, le=10000)
    sulfate: Decimal = Field(default=0, ge=0, le=10000)
    bicarbonate: Decimal = Field(default=0, ge=0, le=10000)

    # Additional properties
    ph: Optional[Decimal] = Field(None, ge=0, le=14)
    total_alkalinity: TotalAlkalinity = Field(None, ge=0)
    residual_alkalinity: ResidualAlkalinity = None

    # Legacy fields (for backward compatibility)
    version: Optional[int] = None
    amount: NonNegativeInt = None
    notes: Optional[str] = None
    display_amount: Optional[str] = None
    # Float since #221 widened the column; an int field would raise
    # int_from_float on any fractional quantity.
    inventory: BlankableFloat = None

    model_config = ConfigDict(json_schema_extra={"example": WATER_PROFILE_EXAMPLE})


class WaterProfileCreate(WaterProfileBase):
    """Schema for creating a new water profile."""

    is_custom: bool = Field(default=True)

    model_config = ConfigDict(json_schema_extra={"example": WATER_PROFILE_EXAMPLE})


class WaterProfileUpdate(WriteModel):
    """Schema for updating an existing water profile."""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset(
        {
            "name", "profile_type", "calcium", "magnesium", "sodium", "chloride", "sulfate",
            "bicarbonate",
        }
    )

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    profile_type: Optional[str] = Field(None, pattern="^(source|target)$")
    style_category: Optional[str] = Field(None, max_length=100)

    # Ion concentrations (ppm)
    calcium: Optional[Decimal] = Field(None, ge=0, le=10000)
    magnesium: Optional[Decimal] = Field(None, ge=0, le=10000)
    sodium: Optional[Decimal] = Field(None, ge=0, le=10000)
    chloride: Optional[Decimal] = Field(None, ge=0, le=10000)
    sulfate: Optional[Decimal] = Field(None, ge=0, le=10000)
    bicarbonate: Optional[Decimal] = Field(None, ge=0, le=10000)

    # Additional properties
    ph: Optional[Decimal] = Field(None, ge=0, le=14)
    total_alkalinity: TotalAlkalinity = Field(None, ge=0)
    residual_alkalinity: ResidualAlkalinity = None

    # Legacy fields
    version: Optional[int] = None
    amount: NonNegativeInt = None
    notes: Optional[str] = None
    display_amount: Optional[str] = None
    # Float since #221 widened the column; an int field would raise
    # int_from_float on any fractional quantity.
    inventory: BlankableFloat = None


class WaterProfile(WaterProfileBase):
    """Schema for water profile with database fields."""

    id: int
    is_default: bool
    is_custom: bool
    created_at: datetime
    updated_at: datetime

    # Who set this profile up (#447). Response-only and server-set; see the
    # note on ``EquipmentProfile.owner``. Changed only through
    # ``PATCH /water-profiles/{id}/owner``, admin only. The seeded defaults
    # are unowned until adopted.
    owner_id: Optional[int] = None
    owner: Optional[OwnerRef] = None

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "name": "Amber Balanced",
                "description": "Balanced water profile for amber ales",
                "profile_type": "target",
                "style_category": "Amber Ales",
                "calcium": 50,
                "magnesium": 10,
                "sodium": 15,
                "chloride": 63,
                "sulfate": 75,
                "bicarbonate": 40,
                "ph": 7.0,
                "is_default": True,
                "is_custom": False,
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00",
            }
        },
    )
