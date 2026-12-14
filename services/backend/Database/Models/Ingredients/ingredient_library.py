# Database/Models/Ingredients/ingredient_library.py
"""
Ingredient Library Models

This module contains the "master catalog" models for brewing ingredients.
These store detailed specifications for each ingredient type that can be:
- Referenced when creating recipes
- Linked to inventory items
- Used for price history tracking
- Stored with supplier information and technical parameters

The hierarchy is:
1. LibraryXXX - Master catalog with full specifications (this file)
2. InventoryXXX - What you have in stock (links to Library)
3. RecipeXXX - What a recipe needs (links to Library)
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    Boolean,
    Text,
    JSON,
    Numeric,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime

# A price *per unit* in this catalogue: per kg for malt, but per gram for hops
# and for most miscs, so two decimals is not enough -- live holds a misc priced
# to six decimals a gram. NUMERIC(12, 6) keeps six and the same six integer
# digits as stock_transactions.unit_cost (NUMERIC(14, 8) since 0089). These five
# columns were double precision until 0080_money_numeric (#316).
UNIT_PRICE_PRECISION = 12
UNIT_PRICE_SCALE = 6


class Supplier(Base):
    """Supplier/Vendor information"""
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    website = Column(String(500), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    country = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    fermentables = relationship(
        "LibraryFermentable", back_populates="supplier_ref")
    hops = relationship("LibraryHop", back_populates="supplier_ref")
    yeasts = relationship("LibraryYeast", back_populates="supplier_ref")
    miscs = relationship("LibraryMisc", back_populates="supplier_ref")
    price_history = relationship("PriceHistory", back_populates="supplier")


class PriceHistory(Base):
    """Track price changes over time for any ingredient"""
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    # fermentable, hop, yeast, misc
    ingredient_type = Column(String(50), nullable=False)
    ingredient_id = Column(Integer, nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    price = Column(Numeric(UNIT_PRICE_PRECISION, UNIT_PRICE_SCALE), nullable=False)
    currency = Column(String(10), default="EUR")
    unit = Column(String(50), nullable=True)  # per kg, per 100g, per pack
    package_size = Column(Float, nullable=True)  # e.g., 1kg, 25kg
    package_unit = Column(String(20), nullable=True)  # kg, g, pack
    recorded_at = Column(UTCDateTime(), server_default=func.now())
    notes = Column(Text, nullable=True)

    # Relationships
    supplier = relationship("Supplier", back_populates="price_history")


class LibraryFermentable(Base):
    """
    Master catalog for fermentable ingredients (malts, grains, sugars, extracts)
    Stores detailed specifications from suppliers like Viking Malt
    """
    __tablename__ = "library_fermentables"

    id = Column(Integer, primary_key=True, index=True)

    # Basic identification
    name = Column(String(255), nullable=False, index=True)
    # Name in original language
    name_local = Column(String(255), nullable=True)
    # Alternative names/aliases for this ingredient (translations, abbreviations, distributor names)
    # e.g., ["Slot Karamel 150", "Cara 150", "Crystal 150", "Caramel Malt 150 EBC"]
    aliases = Column(JSON, nullable=True, default=list)
    type = Column(String(50), nullable=True)  # grain, sugar, extract, adjunct
    # base malt, specialty, roasted
    category = Column(String(100), nullable=True)

    # Origin & Supplier
    origin = Column(String(100), nullable=True)  # Country of origin
    # e.g., Viking Malt, Weyermann
    manufacturer = Column(String(255), nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    # Supplier's product code
    product_code = Column(String(100), nullable=True)

    # Color (multiple units for convenience)
    color_ebc_min = Column(Float, nullable=True)
    color_ebc_max = Column(Float, nullable=True)
    color_srm_min = Column(Float, nullable=True)  # Auto-calculated from EBC
    color_srm_max = Column(Float, nullable=True)
    color_lovibond = Column(Float, nullable=True)

    # Yield & Extract
    yield_percent = Column(Float, nullable=True)  # Extract yield %
    yield_fine_coarse_diff = Column(
        Float, nullable=True)  # Fine-coarse difference
    potential = Column(Float, nullable=True)  # Potential gravity points

    # Technical Parameters (from product sheet)
    moisture_max = Column(Float, nullable=True)  # Moisture % max
    protein_max = Column(Float, nullable=True)  # Protein % max
    soluble_nitrogen_min = Column(Float, nullable=True)  # mg/100g min
    soluble_nitrogen_max = Column(Float, nullable=True)  # mg/100g max
    free_amino_nitrogen_min = Column(Float, nullable=True)  # FAN mg/l min
    friability_min = Column(Float, nullable=True)  # Friability % min
    # WK min (Windisch-Kolbach)
    diastatic_power_min = Column(Float, nullable=True)
    diastatic_power_lintner = Column(Float, nullable=True)  # Lintner units
    beta_glucan_max = Column(Float, nullable=True)  # mg/l max
    viscosity_max = Column(Float, nullable=True)  # mPa·s max

    # Usage
    # Max recommended % in grist
    max_in_batch_percent = Column(Float, nullable=True)
    recommend_mash = Column(Boolean, default=True)  # Needs mashing?
    add_after_boil = Column(Boolean, default=False)

    # Flavor Profile (for radar chart - scale 0-10)
    flavor_cereal = Column(Float, nullable=True)
    flavor_cookie = Column(Float, nullable=True)
    flavor_malty = Column(Float, nullable=True)
    flavor_sweet = Column(Float, nullable=True)
    flavor_green = Column(Float, nullable=True)
    flavor_nutty = Column(Float, nullable=True)
    flavor_fruity = Column(Float, nullable=True)
    flavor_caramel = Column(Float, nullable=True)
    flavor_toffee = Column(Float, nullable=True)
    flavor_coffee = Column(Float, nullable=True)
    flavor_chocolate = Column(Float, nullable=True)
    flavor_treacle = Column(Float, nullable=True)
    flavor_burnt = Column(Float, nullable=True)
    flavor_roasted = Column(Float, nullable=True)
    flavor_smoky = Column(Float, nullable=True)
    flavor_harsh_bitter = Column(Float, nullable=True)
    flavor_sulphury = Column(Float, nullable=True)
    flavor_solvent = Column(Float, nullable=True)
    flavor_astringent = Column(Float, nullable=True)
    flavor_linger = Column(Float, nullable=True)

    # Aroma Profile (separate from taste)
    aroma_cereal = Column(Float, nullable=True)
    aroma_malty = Column(Float, nullable=True)
    aroma_sweet = Column(Float, nullable=True)
    aroma_nutty = Column(Float, nullable=True)
    aroma_caramel = Column(Float, nullable=True)
    aroma_coffee = Column(Float, nullable=True)
    aroma_chocolate = Column(Float, nullable=True)
    aroma_roasted = Column(Float, nullable=True)

    # Descriptions
    description = Column(Text, nullable=True)  # Full description
    characteristics = Column(Text, nullable=True)  # Characteristics in English
    characteristics_local = Column(Text, nullable=True)  # Original language
    usage_notes = Column(Text, nullable=True)  # Usage recommendations
    # Flavor/aroma text description
    flavor_description = Column(Text, nullable=True)
    storage_notes = Column(Text, nullable=True)  # Storage recommendations

    # Substitutes
    # Comma-separated list of substitutes
    substitutes = Column(Text, nullable=True)

    # Availability
    # e.g., [{"size": 1, "unit": "kg"}, {"size": 25, "unit": "kg"}]
    available_sizes = Column(JSON, nullable=True)

    # Current price (latest from price_history)
    current_price = Column(Numeric(UNIT_PRICE_PRECISION, UNIT_PRICE_SCALE), nullable=True)
    price_currency = Column(String(10), default="EUR")
    price_per_unit = Column(String(20), nullable=True)  # "per kg"

    # Documents & Media
    product_sheet_url = Column(String(500), nullable=True)  # PDF datasheet URL
    # Manufacturer product page URL
    manufacturer_url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)

    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    supplier_ref = relationship("Supplier", back_populates="fermentables")


class LibraryHop(Base):
    """
    Master catalog for hop varieties
    Stores detailed specifications including oil profiles and flavor characteristics
    """
    __tablename__ = "library_hops"

    id = Column(Integer, primary_key=True, index=True)

    # Basic identification
    name = Column(String(255), nullable=False, index=True)
    name_local = Column(String(255), nullable=True)
    # Alternative names/aliases for this hop variety
    aliases = Column(JSON, nullable=True, default=list)
    type = Column(String(50), nullable=True)  # bittering, aroma, dual-purpose
    form = Column(String(50), nullable=True)  # pellet, leaf, plug, extract

    # Origin & Supplier
    origin = Column(String(100), nullable=True)
    manufacturer = Column(String(255), nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    product_code = Column(String(100), nullable=True)

    # Alpha/Beta Acids
    alpha_acid_min = Column(Float, nullable=True)
    alpha_acid_max = Column(Float, nullable=True)
    alpha_acid_typical = Column(Float, nullable=True)
    beta_acid_min = Column(Float, nullable=True)
    beta_acid_max = Column(Float, nullable=True)

    # Oil Content & Profile (% of total oils)
    total_oil_min = Column(Float, nullable=True)  # ml/100g
    total_oil_max = Column(Float, nullable=True)
    myrcene_min = Column(Float, nullable=True)  # % - herbal, resinous
    myrcene_max = Column(Float, nullable=True)
    humulene_min = Column(Float, nullable=True)  # % - woody, spicy
    humulene_max = Column(Float, nullable=True)
    caryophyllene_min = Column(Float, nullable=True)  # % - woody, spicy
    caryophyllene_max = Column(Float, nullable=True)
    farnesene_min = Column(Float, nullable=True)  # % - floral, green apple
    farnesene_max = Column(Float, nullable=True)
    geraniol = Column(Float, nullable=True)  # ppm - floral, rose
    linalool = Column(Float, nullable=True)  # ppm - floral, lavender

    # Co-humulone (affects bitterness quality)
    cohumulone_min = Column(Float, nullable=True)
    cohumulone_max = Column(Float, nullable=True)

    # Storage (HSI = Hop Storage Index)
    hsi = Column(Float, nullable=True)  # % alpha loss after 6 months at 20°C

    # Flavor/Aroma Descriptors
    # e.g., ["citrus", "pine", "floral"]
    flavor_profile = Column(JSON, nullable=True)
    aroma_intensity = Column(Float, nullable=True)  # 1-10 scale

    # Detailed flavor scores (0-10)
    flavor_citrus = Column(Float, nullable=True)
    flavor_tropical = Column(Float, nullable=True)
    flavor_stone_fruit = Column(Float, nullable=True)
    flavor_berry = Column(Float, nullable=True)
    flavor_floral = Column(Float, nullable=True)
    flavor_herbal = Column(Float, nullable=True)
    flavor_spicy = Column(Float, nullable=True)
    flavor_woody = Column(Float, nullable=True)
    flavor_earthy = Column(Float, nullable=True)
    flavor_pine = Column(Float, nullable=True)
    flavor_resinous = Column(Float, nullable=True)
    flavor_grassy = Column(Float, nullable=True)
    flavor_onion_garlic = Column(Float, nullable=True)

    # Usage
    # bittering, late, dry hop
    typical_use = Column(String(100), nullable=True)
    beer_styles = Column(Text, nullable=True)  # Recommended beer styles

    # Descriptions
    description = Column(Text, nullable=True)
    characteristics = Column(Text, nullable=True)
    usage_notes = Column(Text, nullable=True)

    # Substitutes
    substitutes = Column(Text, nullable=True)

    # Pricing
    current_price = Column(Numeric(UNIT_PRICE_PRECISION, UNIT_PRICE_SCALE), nullable=True)
    price_currency = Column(String(10), default="EUR")
    price_per_unit = Column(String(20), nullable=True)
    available_sizes = Column(JSON, nullable=True)

    # Documents
    product_sheet_url = Column(String(500), nullable=True)  # PDF datasheet URL
    # Manufacturer product page URL
    manufacturer_url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)

    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    supplier_ref = relationship("Supplier", back_populates="hops")


class LibraryYeast(Base):
    """
    Master catalog for yeast strains
    """
    __tablename__ = "library_yeasts"

    id = Column(Integer, primary_key=True, index=True)

    # Basic identification
    name = Column(String(255), nullable=False, index=True)
    name_local = Column(String(255), nullable=True)
    # Alternative names/aliases for this yeast strain
    aliases = Column(JSON, nullable=True, default=list)
    product_id = Column(String(100), nullable=True)  # e.g., "W-34/70", "US-05"
    type = Column(String(50), nullable=True)  # ale, lager, wild, hybrid
    form = Column(String(50), nullable=True)  # dry, liquid

    # Lab & Supplier
    # e.g., Fermentis, Lallemand, Wyeast
    laboratory = Column(String(255), nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)

    # Fermentation characteristics
    attenuation_min = Column(Float, nullable=True)
    attenuation_max = Column(Float, nullable=True)
    attenuation_typical = Column(Float, nullable=True)

    temp_min = Column(Float, nullable=True)  # °C
    temp_max = Column(Float, nullable=True)
    temp_optimal_min = Column(Float, nullable=True)
    temp_optimal_max = Column(Float, nullable=True)

    alcohol_tolerance = Column(Float, nullable=True)  # % ABV

    # low, medium, high, very high
    flocculation = Column(String(50), nullable=True)

    # Cell counts
    cells_per_pack = Column(Float, nullable=True)  # billions (for liquid)
    cells_per_gram = Column(Float, nullable=True)  # billions (for dry)

    # Flavor profile
    flavor_profile = Column(JSON, nullable=True)
    produces_phenols = Column(Boolean, default=False)
    produces_esters = Column(Boolean, default=False)

    # Detailed flavor scores (0-10)
    flavor_fruity = Column(Float, nullable=True)
    flavor_estery = Column(Float, nullable=True)
    flavor_spicy = Column(Float, nullable=True)
    flavor_phenolic = Column(Float, nullable=True)
    flavor_clean = Column(Float, nullable=True)
    flavor_malty = Column(Float, nullable=True)
    flavor_neutral = Column(Float, nullable=True)

    # Usage
    beer_styles = Column(Text, nullable=True)
    max_reuse = Column(Integer, nullable=True)  # Max generations

    # Descriptions
    description = Column(Text, nullable=True)
    characteristics = Column(Text, nullable=True)
    usage_notes = Column(Text, nullable=True)

    # Substitutes
    substitutes = Column(Text, nullable=True)

    # Pricing
    current_price = Column(Numeric(UNIT_PRICE_PRECISION, UNIT_PRICE_SCALE), nullable=True)
    price_currency = Column(String(10), default="EUR")
    price_per_unit = Column(String(20), nullable=True)
    available_sizes = Column(JSON, nullable=True)

    # Documents
    product_sheet_url = Column(String(500), nullable=True)  # PDF datasheet URL
    # Manufacturer product page URL
    manufacturer_url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)

    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    supplier_ref = relationship("Supplier", back_populates="yeasts")


class LibraryMisc(Base):
    """
    Master catalog for miscellaneous ingredients
    (water agents, finings, spices, herbs, etc.)
    """
    __tablename__ = "library_miscs"

    id = Column(Integer, primary_key=True, index=True)

    # Basic identification
    name = Column(String(255), nullable=False, index=True)
    name_local = Column(String(255), nullable=True)
    # Alternative names/aliases
    aliases = Column(JSON, nullable=True, default=list)
    # spice, fining, water agent, herb, flavor, other
    type = Column(String(50), nullable=True)
    category = Column(String(100), nullable=True)

    # Supplier
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    product_code = Column(String(100), nullable=True)

    # Usage
    # boil, mash, primary, secondary, bottling
    use = Column(String(50), nullable=True)
    use_for = Column(Text, nullable=True)  # What it's used for
    amount_typical = Column(Float, nullable=True)
    amount_unit = Column(String(20), nullable=True)
    amount_per_liter = Column(Float, nullable=True)  # Typical amount per liter

    # Technical info (for water chemistry additions)
    calcium_ppm_per_gram = Column(Float, nullable=True)
    magnesium_ppm_per_gram = Column(Float, nullable=True)
    sodium_ppm_per_gram = Column(Float, nullable=True)
    chloride_ppm_per_gram = Column(Float, nullable=True)
    sulfate_ppm_per_gram = Column(Float, nullable=True)
    bicarbonate_ppm_per_gram = Column(Float, nullable=True)

    # Descriptions
    description = Column(Text, nullable=True)
    usage_notes = Column(Text, nullable=True)

    # Pricing
    current_price = Column(Numeric(UNIT_PRICE_PRECISION, UNIT_PRICE_SCALE), nullable=True)
    price_currency = Column(String(10), default="EUR")
    price_per_unit = Column(String(20), nullable=True)
    available_sizes = Column(JSON, nullable=True)

    # Documents
    product_sheet_url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)

    # Metadata
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    supplier_ref = relationship("Supplier", back_populates="miscs")
