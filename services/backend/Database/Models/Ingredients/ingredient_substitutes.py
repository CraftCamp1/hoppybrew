# Database/Models/Ingredients/ingredient_substitutes.py
"""
Ingredient Substitution/Equivalence Models

This module contains models for tracking equivalent ingredients across different
manufacturers and suppliers. Similar to the "SUBSTITUČNÁ TABUĽKA SLADOV" concept,
this allows brewers to find equivalent malts (or other ingredients) from different
manufacturers when a specific product is unavailable.

The main tables:
1. IngredientSubstituteGroup - A named group of equivalent ingredients (e.g., "Pilsner Malt")
2. IngredientSubstituteEntry - Individual products that belong to a group
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    Boolean,
    Text,
    Index,
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum
from Database.timestamps import UTCDateTime


class IngredientType(str, enum.Enum):
    """Type of ingredient for substitution groups"""
    FERMENTABLE = "fermentable"
    HOP = "hop"
    YEAST = "yeast"
    MISC = "misc"


class IngredientSubstituteGroup(Base):
    """
    A group of equivalent/substitutable ingredients.

    For example, "Pilsner Malt" might have equivalent products from:
    - Viking Malt: Viking Pilsner Malt
    - Weyermann: Pilsner Malt
    - Simpsons: Finest Lager
    - Dingemans: Pilsen
    - BestMalz: Pilsen

    Each group represents a "canonical" ingredient type that can have
    multiple manufacturer-specific variants.
    """
    __tablename__ = "ingredient_substitute_groups"

    __table_args__ = (
        Index('ix_sub_groups_type_name', 'ingredient_type', 'name'),
    )

    id = Column(Integer, primary_key=True, index=True)

    # Basic identification
    name = Column(String(255), nullable=False,
                  index=True)  # e.g., "Pilsner Malt"
    ingredient_type = Column(
        SQLEnum(IngredientType),
        nullable=False,
        default=IngredientType.FERMENTABLE
    )

    # Technical specifications that define the group (ranges)
    # For malts:
    ebc_min = Column(Float, nullable=True)  # Color range
    ebc_max = Column(Float, nullable=True)

    # Description
    description = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)

    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    entries = relationship(
        "IngredientSubstituteEntry",
        back_populates="group",
        cascade="all, delete-orphan"
    )


class IngredientSubstituteEntry(Base):
    """
    An individual product entry within a substitution group.

    Links to either:
    - A supplier product (from supplier_products table)
    - A library ingredient (from library_fermentables, etc.)
    - Or just stores the name/manufacturer if not in our database
    """
    __tablename__ = "ingredient_substitute_entries"

    __table_args__ = (
        Index('ix_sub_entries_group_manufacturer', 'group_id', 'manufacturer'),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(
        Integer,
        ForeignKey("ingredient_substitute_groups.id", ondelete="CASCADE"),
        nullable=False
    )

    # Product identification
    # Product name (e.g., "Viking Pilsner Malt")
    name = Column(String(255), nullable=True)
    manufacturer = Column(String(255), nullable=True)  # e.g., "Viking Malt"

    # Link to existing database records (optional). All five are SET NULL:
    # these are nullable convenience links, so deleting the product or library
    # item should clear the link and leave the substitute entry intact, not
    # block the delete with an FK error. Issue #385.
    supplier_product_id = Column(Integer, ForeignKey(
        "supplier_products.id", ondelete="SET NULL"), nullable=True)
    library_fermentable_id = Column(Integer, ForeignKey(
        "library_fermentables.id", ondelete="SET NULL"), nullable=True)
    library_hop_id = Column(Integer, ForeignKey(
        "library_hops.id", ondelete="SET NULL"), nullable=True)
    library_yeast_id = Column(Integer, ForeignKey(
        "library_yeasts.id", ondelete="SET NULL"), nullable=True)
    library_misc_id = Column(Integer, ForeignKey(
        "library_miscs.id", ondelete="SET NULL"), nullable=True)

    # Technical specifications (for this specific entry)
    ebc_value = Column(String(50), nullable=True)  # e.g., "3-4.5" or "60-80"

    # Additional info
    notes = Column(Text, nullable=True)
    # Has this mapping been verified?
    is_verified = Column(Boolean, default=False)

    # Metadata
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    group = relationship("IngredientSubstituteGroup", back_populates="entries")
