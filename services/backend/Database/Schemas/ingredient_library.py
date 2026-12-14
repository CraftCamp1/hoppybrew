# Database/Schemas/ingredient_library.py
"""
Pydantic schemas for Ingredient Library (Master Catalog)
"""

import json

from pydantic import BaseModel, ConfigDict, field_validator
from typing import Annotated, Any, ClassVar, FrozenSet, List, Literal, Optional
from datetime import datetime
from Database.Schemas.strict_input import (
    Gravity,
    NonNegative,
    NonNegativeInt,
    Percentage,
    TemperatureC,
    WriteModel,
    numeric_column_bound,
)

# A catalogue price per unit, and its history: NUMERIC(12, 6) since
# 0080_money_numeric (#316) -- six decimals because the unit is a gram for hops
# and most miscs. Bounded by what that column holds (#417), and nothing
# narrower: whether a negative price makes sense is not decided here.
#
# Still ``float``, not ``Decimal``: these fields are inherited by the read
# schemas, pydantic writes a ``Decimal`` to JSON as a string, and the library
# cards call ``current_price.toFixed(2)`` on what they receive. The column is
# what keeps the stored value exact; the float is only how it travels.
UnitPrice = Annotated[float, numeric_column_bound(12, 6)]
OptionalUnitPrice = Annotated[Optional[float], numeric_column_bound(12, 6)]


class JsonListTolerantMixin(BaseModel):
    """Coerce the JSON "list" columns (aliases, flavor_profile, available_sizes)
    back into a list.

    Library rows imported from external sources sometimes stored these as a bare
    string or dict instead of a JSON array. With strict ``List[...]`` typing that
    made the response model raise ``ResponseValidationError`` — and because the
    library list endpoints serialise every row, a single legacy row 500'd the
    whole catalog (miscs/fermentables inaccessible on prod). This normalises the
    value so the endpoint stays up regardless of legacy data. Issue #66.
    """

    @field_validator(
        "aliases", "flavor_profile", "available_sizes",
        mode="before", check_fields=False,
    )
    @classmethod
    def _coerce_json_list(cls, v: Any) -> Any:
        if v is None or isinstance(v, list):
            return v
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
            except Exception:
                return [v]
            return parsed if isinstance(parsed, list) else [parsed]
        return [v]


# =============================================================================
# Supplier Schemas
# =============================================================================

class SupplierBase(WriteModel):
    """Base schema for suppliers"""
    name: str
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    country: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class SupplierCreate(SupplierBase):
    """Schema for creating a new supplier"""


class SupplierUpdate(WriteModel):
    """Schema for updating a supplier"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    country: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class Supplier(SupplierBase):
    """Full supplier schema with ID and timestamps"""
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


# =============================================================================
# Price History Schemas
# =============================================================================

class PriceHistoryBase(WriteModel):
    """Base schema for price history entries"""
    ingredient_type: str  # fermentable, hop, yeast, misc
    ingredient_id: int
    supplier_id: Optional[int] = None
    price: UnitPrice
    currency: str = "EUR"
    unit: Optional[str] = None  # per kg, per 100g, per pack
    package_size: Optional[float] = None
    package_unit: Optional[str] = None
    notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PriceHistoryCreate(PriceHistoryBase):
    """Schema for recording a new price

    The type is one of the four ingredient tables the price is written through
    to; anything else is a 422 before a row is written (#611). Only the
    request narrows it: the read schema keeps ``str``, because before #611 a
    row of another type could be committed (the request then answered 500).
    """
    ingredient_type: Literal["fermentable", "hop", "yeast", "misc"]


class PriceHistory(PriceHistoryBase):
    """Full price history schema"""
    id: int
    recorded_at: Optional[datetime] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


# =============================================================================
# Library Fermentable Schemas
# =============================================================================

LIBRARY_FERMENTABLE_EXAMPLE = {
    "name": "Pilsner Malt",
    "name_local": "Plzenský slad",
    "type": "grain",
    "category": "base malt",
    "origin": "Czech Republic",
    "manufacturer": "Viking Malt",
    "color_ebc_min": 3.0,
    "color_ebc_max": 4.2,
    "yield_percent": 80.0,
    "moisture_max": 5.0,
    "protein_max": 12.0,
    "diastatic_power_min": 250,
    "characteristics": (
        "Light, well-modified base malt with clean, slightly sweet flavor. "
        "Perfect for Pilsner-style beers."
    ),
    "usage_notes": "Use as 100% of grist for authentic Bohemian Pilsner. Can be combined with specialty malts.",
    "storage_notes": "Store in a cool, dry place. Best used within 12 months of production.",
    "current_price": 1.25,
    "price_currency": "EUR",
    "price_per_unit": "per kg",
}


class LibraryFermentableBase(JsonListTolerantMixin):
    """Base schema for library fermentables"""
    # Basic identification
    name: str
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None  # Alternative names/aliases
    type: Optional[str] = None  # grain, sugar, extract, adjunct
    category: Optional[str] = None  # base malt, specialty, roasted

    # Origin & Supplier
    origin: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None

    # Color
    color_ebc_min: NonNegative = None
    color_ebc_max: NonNegative = None
    color_srm_min: NonNegative = None
    color_srm_max: NonNegative = None
    color_lovibond: NonNegative = None

    # Yield & Extract
    yield_percent: Percentage = None
    yield_fine_coarse_diff: Optional[float] = None
    potential: Gravity = None

    # Technical Parameters
    moisture_max: Percentage = None
    protein_max: Percentage = None
    soluble_nitrogen_min: Optional[float] = None
    soluble_nitrogen_max: Optional[float] = None
    free_amino_nitrogen_min: Optional[float] = None
    friability_min: Optional[float] = None
    diastatic_power_min: NonNegative = None
    diastatic_power_lintner: Optional[float] = None
    beta_glucan_max: Optional[float] = None
    viscosity_max: Optional[float] = None

    # Usage
    max_in_batch_percent: Optional[float] = None
    recommend_mash: bool = True
    add_after_boil: bool = False

    # Flavor Profile (0-10 scale)
    flavor_cereal: Optional[float] = None
    flavor_cookie: Optional[float] = None
    flavor_malty: Optional[float] = None
    flavor_sweet: Optional[float] = None
    flavor_green: Optional[float] = None
    flavor_nutty: Optional[float] = None
    flavor_fruity: Optional[float] = None
    flavor_caramel: Optional[float] = None
    flavor_toffee: Optional[float] = None
    flavor_coffee: Optional[float] = None
    flavor_chocolate: Optional[float] = None
    flavor_treacle: Optional[float] = None
    flavor_burnt: Optional[float] = None
    flavor_roasted: Optional[float] = None
    flavor_smoky: Optional[float] = None
    flavor_harsh_bitter: Optional[float] = None
    flavor_sulphury: Optional[float] = None
    flavor_solvent: Optional[float] = None
    flavor_astringent: Optional[float] = None
    flavor_linger: Optional[float] = None

    # Aroma Profile
    aroma_cereal: Optional[float] = None
    aroma_malty: Optional[float] = None
    aroma_sweet: Optional[float] = None
    aroma_nutty: Optional[float] = None
    aroma_caramel: Optional[float] = None
    aroma_coffee: Optional[float] = None
    aroma_chocolate: Optional[float] = None
    aroma_roasted: Optional[float] = None

    # Descriptions
    description: Optional[str] = None
    characteristics: Optional[str] = None
    characteristics_local: Optional[str] = None
    usage_notes: Optional[str] = None
    flavor_description: Optional[str] = None
    storage_notes: Optional[str] = None

    # Substitutes
    substitutes: Optional[str] = None

    # Availability
    available_sizes: Optional[List[Any]] = None

    # Current price
    current_price: OptionalUnitPrice = None
    price_currency: str = "EUR"
    price_per_unit: Optional[str] = None

    # Documents & Media
    product_sheet_url: Optional[str] = None  # PDF datasheet URL
    manufacturer_url: Optional[str] = None  # Manufacturer product page URL
    image_url: Optional[str] = None

    is_active: bool = True

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": LIBRARY_FERMENTABLE_EXAMPLE},
    )


class LibraryFermentableCreate(LibraryFermentableBase, WriteModel):
    """Schema for creating a new library fermentable"""


class LibraryFermentableUpdate(WriteModel):
    """Schema for updating a library fermentable (all fields optional)"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None
    type: Optional[str] = None
    category: Optional[str] = None
    origin: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None
    color_ebc_min: NonNegative = None
    color_ebc_max: NonNegative = None
    color_srm_min: NonNegative = None
    color_srm_max: NonNegative = None
    color_lovibond: NonNegative = None
    yield_percent: Percentage = None
    yield_fine_coarse_diff: Optional[float] = None
    potential: Gravity = None
    moisture_max: Percentage = None
    protein_max: Percentage = None
    soluble_nitrogen_min: Optional[float] = None
    soluble_nitrogen_max: Optional[float] = None
    free_amino_nitrogen_min: Optional[float] = None
    friability_min: Optional[float] = None
    diastatic_power_min: NonNegative = None
    diastatic_power_lintner: Optional[float] = None
    beta_glucan_max: Optional[float] = None
    viscosity_max: Optional[float] = None
    max_in_batch_percent: Optional[float] = None
    recommend_mash: Optional[bool] = None
    add_after_boil: Optional[bool] = None
    # ... flavor and aroma fields
    description: Optional[str] = None
    characteristics: Optional[str] = None
    characteristics_local: Optional[str] = None
    usage_notes: Optional[str] = None
    flavor_description: Optional[str] = None
    storage_notes: Optional[str] = None
    substitutes: Optional[str] = None
    available_sizes: Optional[List[Any]] = None
    current_price: OptionalUnitPrice = None
    price_currency: Optional[str] = None
    price_per_unit: Optional[str] = None
    product_sheet_url: Optional[str] = None
    manufacturer_url: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class LibraryFermentable(LibraryFermentableBase):
    """Full library fermentable schema with ID"""
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# =============================================================================
# Library Hop Schemas
# =============================================================================

LIBRARY_HOP_EXAMPLE = {
    "name": "Saaz",
    "name_local": "Žatecký poloraný červeňák",
    "type": "aroma",
    "form": "pellet",
    "origin": "Czech Republic",
    "alpha_acid_min": 2.5,
    "alpha_acid_max": 4.5,
    "alpha_acid_typical": 3.5,
    "beta_acid_min": 3.0,
    "beta_acid_max": 5.0,
    "myrcene_min": 25.0,
    "myrcene_max": 40.0,
    "humulene_min": 15.0,
    "humulene_max": 25.0,
    "cohumulone_min": 23.0,
    "cohumulone_max": 26.0,
    "flavor_profile": ["spicy", "herbal", "floral", "earthy"],
    "beer_styles": "Bohemian Pilsner, Czech Lager, Belgian Ale",
    "characteristics": "Classic noble hop with mild, pleasant aroma. Earthy, herbal, and slightly spicy.",
}


class LibraryHopBase(JsonListTolerantMixin):
    """Base schema for library hops"""
    # Basic identification
    name: str
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None  # Alternative names/aliases
    type: Optional[str] = None  # bittering, aroma, dual-purpose
    form: Optional[str] = None  # pellet, leaf, plug, extract

    # Origin & Supplier
    origin: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None

    # Alpha/Beta Acids
    alpha_acid_min: Percentage = None
    alpha_acid_max: Percentage = None
    alpha_acid_typical: Percentage = None
    beta_acid_min: Percentage = None
    beta_acid_max: Percentage = None

    # Oil Content & Profile
    total_oil_min: NonNegative = None
    total_oil_max: NonNegative = None
    myrcene_min: Percentage = None
    myrcene_max: Percentage = None
    humulene_min: Percentage = None
    humulene_max: Percentage = None
    caryophyllene_min: Percentage = None
    caryophyllene_max: Percentage = None
    farnesene_min: Optional[float] = None
    farnesene_max: Optional[float] = None
    geraniol: Optional[float] = None
    linalool: Optional[float] = None

    # Co-humulone
    cohumulone_min: Percentage = None
    cohumulone_max: Percentage = None

    # Storage
    hsi: Percentage = None

    # Flavor descriptors
    flavor_profile: Optional[List[Any]] = None
    aroma_intensity: Optional[float] = None

    # Detailed flavor scores
    flavor_citrus: Optional[float] = None
    flavor_tropical: Optional[float] = None
    flavor_stone_fruit: Optional[float] = None
    flavor_berry: Optional[float] = None
    flavor_floral: Optional[float] = None
    flavor_herbal: Optional[float] = None
    flavor_spicy: Optional[float] = None
    flavor_woody: Optional[float] = None
    flavor_earthy: Optional[float] = None
    flavor_pine: Optional[float] = None
    flavor_resinous: Optional[float] = None
    flavor_grassy: Optional[float] = None
    flavor_onion_garlic: Optional[float] = None

    # Usage
    typical_use: Optional[str] = None
    beer_styles: Optional[str] = None

    # Descriptions
    description: Optional[str] = None
    characteristics: Optional[str] = None
    usage_notes: Optional[str] = None

    # Substitutes
    substitutes: Optional[str] = None

    # Pricing
    current_price: OptionalUnitPrice = None
    price_currency: str = "EUR"
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None

    # Documents
    product_sheet_url: Optional[str] = None  # PDF datasheet URL
    manufacturer_url: Optional[str] = None  # Manufacturer product page URL
    image_url: Optional[str] = None

    is_active: bool = True

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": LIBRARY_HOP_EXAMPLE},
    )


class LibraryHopCreate(LibraryHopBase, WriteModel):
    """Schema for creating a new library hop"""


class LibraryHopUpdate(WriteModel):
    """Schema for updating a library hop"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None
    type: Optional[str] = None
    form: Optional[str] = None
    origin: Optional[str] = None
    manufacturer: Optional[str] = None
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None
    alpha_acid_min: Percentage = None
    alpha_acid_max: Percentage = None
    alpha_acid_typical: Percentage = None
    beta_acid_min: Percentage = None
    beta_acid_max: Percentage = None
    # ... more fields
    description: Optional[str] = None
    characteristics: Optional[str] = None
    usage_notes: Optional[str] = None
    substitutes: Optional[str] = None
    current_price: OptionalUnitPrice = None
    price_currency: Optional[str] = None
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None
    product_sheet_url: Optional[str] = None
    manufacturer_url: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class LibraryHop(LibraryHopBase):
    """Full library hop schema with ID"""
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# =============================================================================
# Library Yeast Schemas
# =============================================================================

LIBRARY_YEAST_EXAMPLE = {
    "name": "SafLager W-34/70",
    "product_id": "W-34/70",
    "type": "lager",
    "form": "dry",
    "laboratory": "Fermentis",
    "attenuation_min": 80.0,
    "attenuation_max": 84.0,
    "temp_min": 9.0,
    "temp_max": 22.0,
    "temp_optimal_min": 12.0,
    "temp_optimal_max": 15.0,
    "flocculation": "high",
    "alcohol_tolerance": 11.0,
    "cells_per_gram": 6.0,
    "characteristics": "The most popular lager yeast in the world. Clean, crisp fermentation profile.",
    "beer_styles": "Pilsner, Helles, Märzen, Bock, Dunkel",
}


class LibraryYeastBase(JsonListTolerantMixin):
    """Base schema for library yeasts"""
    # Basic identification
    name: str
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None  # Alternative names/aliases
    product_id: Optional[str] = None
    type: Optional[str] = None  # ale, lager, wild, hybrid
    form: Optional[str] = None  # dry, liquid

    # Lab & Supplier
    laboratory: Optional[str] = None
    supplier_id: Optional[int] = None

    # Fermentation characteristics
    attenuation_min: Percentage = None
    attenuation_max: Percentage = None
    attenuation_typical: Percentage = None

    temp_min: TemperatureC = None
    temp_max: TemperatureC = None
    temp_optimal_min: TemperatureC = None
    temp_optimal_max: TemperatureC = None

    alcohol_tolerance: Percentage = None
    flocculation: Optional[str] = None

    # Cell counts
    cells_per_pack: Optional[float] = None
    cells_per_gram: Optional[float] = None

    # Flavor profile
    flavor_profile: Optional[List[Any]] = None
    produces_phenols: bool = False
    produces_esters: bool = False

    # Detailed flavor scores
    flavor_fruity: Optional[float] = None
    flavor_estery: Optional[float] = None
    flavor_spicy: Optional[float] = None
    flavor_phenolic: Optional[float] = None
    flavor_clean: Optional[float] = None
    flavor_malty: Optional[float] = None
    flavor_neutral: Optional[float] = None

    # Usage
    beer_styles: Optional[str] = None
    max_reuse: NonNegativeInt = None

    # Descriptions
    description: Optional[str] = None
    characteristics: Optional[str] = None
    usage_notes: Optional[str] = None

    # Substitutes
    substitutes: Optional[str] = None

    # Pricing
    current_price: OptionalUnitPrice = None
    price_currency: str = "EUR"
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None

    # Documents
    product_sheet_url: Optional[str] = None  # PDF datasheet URL
    manufacturer_url: Optional[str] = None  # Manufacturer product page URL
    image_url: Optional[str] = None

    is_active: bool = True

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": LIBRARY_YEAST_EXAMPLE},
    )


class LibraryYeastCreate(LibraryYeastBase, WriteModel):
    """Schema for creating a new library yeast"""


class LibraryYeastUpdate(WriteModel):
    """Schema for updating a library yeast"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None
    product_id: Optional[str] = None
    type: Optional[str] = None
    form: Optional[str] = None
    laboratory: Optional[str] = None
    supplier_id: Optional[int] = None
    attenuation_min: Percentage = None
    attenuation_max: Percentage = None
    attenuation_typical: Percentage = None
    temp_min: TemperatureC = None
    temp_max: TemperatureC = None
    temp_optimal_min: TemperatureC = None
    temp_optimal_max: TemperatureC = None
    alcohol_tolerance: Percentage = None
    flocculation: Optional[str] = None
    cells_per_pack: Optional[float] = None
    cells_per_gram: Optional[float] = None
    flavor_profile: Optional[List[Any]] = None
    produces_phenols: Optional[bool] = None
    produces_esters: Optional[bool] = None
    beer_styles: Optional[str] = None
    max_reuse: NonNegativeInt = None
    description: Optional[str] = None
    characteristics: Optional[str] = None
    usage_notes: Optional[str] = None
    substitutes: Optional[str] = None
    current_price: OptionalUnitPrice = None
    price_currency: Optional[str] = None
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None
    product_sheet_url: Optional[str] = None
    manufacturer_url: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class LibraryYeast(LibraryYeastBase):
    """Full library yeast schema with ID"""
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# =============================================================================
# Library Misc Schemas
# =============================================================================

LIBRARY_MISC_EXAMPLE = {
    "name": "Gypsum (Calcium Sulfate)",
    "type": "water agent",
    "use": "mash",
    "use_for": "Increases sulfate content for hoppy beers, enhances hop bitterness perception",
    "calcium_ppm_per_gram": 232.0,
    "sulfate_ppm_per_gram": 558.0,
    "description": "CaSO4·2H2O - Adds calcium and sulfate to brewing water",
}


class LibraryMiscBase(JsonListTolerantMixin):
    """Base schema for library misc ingredients"""
    # Basic identification
    name: str
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None  # Alternative names/aliases
    # spice, fining, water agent, herb, flavor, other
    type: Optional[str] = None
    category: Optional[str] = None

    # Supplier
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None

    # Usage
    use: Optional[str] = None  # boil, mash, primary, secondary, bottling
    use_for: Optional[str] = None
    amount_typical: NonNegative = None
    amount_unit: Optional[str] = None
    amount_per_liter: NonNegative = None

    # Water chemistry (for water agents)
    calcium_ppm_per_gram: Optional[float] = None
    magnesium_ppm_per_gram: Optional[float] = None
    sodium_ppm_per_gram: Optional[float] = None
    chloride_ppm_per_gram: Optional[float] = None
    sulfate_ppm_per_gram: Optional[float] = None
    bicarbonate_ppm_per_gram: Optional[float] = None

    # Descriptions
    description: Optional[str] = None
    usage_notes: Optional[str] = None

    # Pricing
    current_price: OptionalUnitPrice = None
    price_currency: str = "EUR"
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None

    # Documents
    product_sheet_url: Optional[str] = None
    image_url: Optional[str] = None

    is_active: bool = True

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": LIBRARY_MISC_EXAMPLE},
    )


class LibraryMiscCreate(LibraryMiscBase, WriteModel):
    """Schema for creating a new library misc"""


class LibraryMiscUpdate(WriteModel):
    """Schema for updating a library misc"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    name_local: Optional[str] = None
    aliases: Optional[List[Any]] = None
    type: Optional[str] = None
    category: Optional[str] = None
    supplier_id: Optional[int] = None
    product_code: Optional[str] = None
    use: Optional[str] = None
    use_for: Optional[str] = None
    amount_typical: NonNegative = None
    amount_unit: Optional[str] = None
    amount_per_liter: NonNegative = None
    calcium_ppm_per_gram: Optional[float] = None
    magnesium_ppm_per_gram: Optional[float] = None
    sodium_ppm_per_gram: Optional[float] = None
    chloride_ppm_per_gram: Optional[float] = None
    sulfate_ppm_per_gram: Optional[float] = None
    bicarbonate_ppm_per_gram: Optional[float] = None
    description: Optional[str] = None
    usage_notes: Optional[str] = None
    current_price: OptionalUnitPrice = None
    price_currency: Optional[str] = None
    price_per_unit: Optional[str] = None
    available_sizes: Optional[List[Any]] = None
    product_sheet_url: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(from_attributes=True)


class LibraryMisc(LibraryMiscBase):
    """Full library misc schema with ID"""
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
