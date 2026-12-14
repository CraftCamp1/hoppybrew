# Database/Schemas/ingredient_substitutes.py
"""
Pydantic schemas for ingredient substitution API
"""
from typing import ClassVar, FrozenSet, List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from enum import Enum
from Database.Schemas.strict_input import (
    NonNegative,
    WriteModel,
)


class IngredientTypeEnum(str, Enum):
    """Type of ingredient for substitution groups"""
    FERMENTABLE = "fermentable"
    HOP = "hop"
    YEAST = "yeast"
    MISC = "misc"


# =============================================================================
# Substitute Entry Schemas
# =============================================================================

class SubstituteEntryBase(WriteModel):
    """Base schema for substitute entries"""
    name: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_product_id: Optional[int] = None
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    library_misc_id: Optional[int] = None
    ebc_value: Optional[str] = None
    notes: Optional[str] = None
    is_verified: bool = False

    model_config = ConfigDict(from_attributes=True)


class SubstituteEntryCreate(SubstituteEntryBase):
    """Schema for creating a new substitute entry"""
    group_id: Optional[int] = None  # Can be set later when creating with group


class SubstituteEntryUpdate(WriteModel):
    """Schema for updating a substitute entry"""
    name: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_product_id: Optional[int] = None
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    library_misc_id: Optional[int] = None
    ebc_value: Optional[str] = None
    notes: Optional[str] = None
    is_verified: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class SubstituteEntry(SubstituteEntryBase):
    """Full substitute entry schema with ID"""
    id: int
    group_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


# =============================================================================
# Substitute Group Schemas
# =============================================================================

class SubstituteGroupBase(WriteModel):
    """Base schema for substitute groups"""
    name: str
    ingredient_type: IngredientTypeEnum = IngredientTypeEnum.FERMENTABLE
    ebc_min: NonNegative = None
    ebc_max: NonNegative = None
    description: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class SubstituteGroupCreate(SubstituteGroupBase):
    """Schema for creating a new substitute group with optional entries"""
    entries: Optional[List[SubstituteEntryCreate]] = None


class SubstituteGroupUpdate(WriteModel):
    """Schema for updating a substitute group"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name", "ingredient_type"})

    name: Optional[str] = None
    ingredient_type: Optional[IngredientTypeEnum] = None
    ebc_min: NonNegative = None
    ebc_max: NonNegative = None
    description: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class SubstituteGroup(SubstituteGroupBase):
    """Full substitute group schema with entries"""
    id: int
    entries: List[SubstituteEntry] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class SubstituteGroupSummary(BaseModel):
    """Summary schema for listing groups (without full entries)"""
    id: int
    name: str
    ingredient_type: IngredientTypeEnum
    ebc_min: NonNegative = None
    ebc_max: NonNegative = None
    description: Optional[str] = None
    entry_count: int = 0
    manufacturer_list: List[str] = []  # List of manufacturers in this group
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


# =============================================================================
# Bulk Import Schema
# =============================================================================

class BulkSubstituteImport(WriteModel):
    """Schema for bulk importing substitution data"""
    groups: List[SubstituteGroupCreate]
