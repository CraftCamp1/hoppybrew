from pydantic import BaseModel, ConfigDict, field_validator
from typing import Annotated, ClassVar, FrozenSet, List, Optional
from datetime import datetime
from Database.enums import BEVERAGE_TYPES
from Database.Schemas.strict_input import WriteModel, numeric_column_bound

# ``beer_styles`` keeps its vital statistics in NUMERIC columns: ABV in
# NUMERIC(4, 2), the gravities in NUMERIC(5, 3), both colour scales in
# NUMERIC(6, 2). A number that does not fit used to reach PostgreSQL and come
# back as a 500 (#417) -- for a whole bulk import, if one item carried it.
# Only the size is bounded here, not what a plausible ABV is.
StyleAbv = Annotated[Optional[float], numeric_column_bound(4, 2)]
StyleGravity = Annotated[Optional[float], numeric_column_bound(5, 3)]
StyleColour = Annotated[Optional[float], numeric_column_bound(6, 2)]
# IBU too, since 0085_style_ibu_numeric (#550): it was an INTEGER column and
# an int field, so a CSV's 7.5 arrived as 7.
StyleIbu = Annotated[Optional[float], numeric_column_bound(6, 2)]


class StyleGuidelineSourceBase(WriteModel):
    """Base schema for style guideline sources"""

    name: str
    year: Optional[int] = None
    abbreviation: Optional[str] = None
    description: Optional[str] = None
    is_active: bool = True


class StyleGuidelineSourceCreate(StyleGuidelineSourceBase):
    """Schema for creating a new style guideline source"""


class StyleGuidelineSourceUpdate(WriteModel):
    """Schema for updating a style guideline source"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    year: Optional[int] = None
    abbreviation: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


class StyleGuidelineSource(StyleGuidelineSourceBase):
    """Schema for style guideline source responses"""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class StyleCategoryBase(WriteModel):
    """Base schema for style categories"""

    guideline_source_id: int
    name: str
    code: Optional[str] = None
    description: Optional[str] = None
    parent_category_id: Optional[int] = None


class StyleCategoryCreate(StyleCategoryBase):
    """Schema for creating a new style category"""


class StyleCategoryUpdate(WriteModel):
    """Schema for updating a style category"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    parent_category_id: Optional[int] = None


class StyleCategory(StyleCategoryBase):
    """Schema for style category responses"""

    id: int

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class BeerStyleBase(WriteModel):
    """Base schema for beer styles"""

    guideline_source_id: Optional[int] = None
    category_id: Optional[int] = None
    name: str
    # Which drink the style describes; left out, a new style is a beer style.
    # Set when the style is created: the update schema does not declare it.
    beverage_type: Optional[str] = None
    style_code: Optional[str] = None
    subcategory: Optional[str] = None

    @field_validator("beverage_type")
    @classmethod
    def _known_beverage_type(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in BEVERAGE_TYPES:
            raise ValueError("must be one of: " + ", ".join(BEVERAGE_TYPES))
        return value

    # Basic Parameters
    abv_min: StyleAbv = None
    abv_max: StyleAbv = None
    og_min: StyleGravity = None
    og_max: StyleGravity = None
    fg_min: StyleGravity = None
    fg_max: StyleGravity = None
    ibu_min: StyleIbu = None
    ibu_max: StyleIbu = None
    color_min_ebc: StyleColour = None
    color_max_ebc: StyleColour = None
    color_min_srm: StyleColour = None
    color_max_srm: StyleColour = None

    # Descriptions
    description: Optional[str] = None
    aroma: Optional[str] = None
    appearance: Optional[str] = None
    flavor: Optional[str] = None
    mouthfeel: Optional[str] = None
    overall_impression: Optional[str] = None
    comments: Optional[str] = None
    history: Optional[str] = None
    ingredients: Optional[str] = None
    comparison: Optional[str] = None
    examples: Optional[str] = None

    is_custom: bool = False


class BeerStyleCreate(BeerStyleBase):
    """Schema for creating a new beer style"""


class BeerStyleUpdate(WriteModel):
    """Schema for updating a beer style"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name"})

    guideline_source_id: Optional[int] = None
    category_id: Optional[int] = None
    name: Optional[str] = None
    style_code: Optional[str] = None
    subcategory: Optional[str] = None

    # Basic Parameters
    abv_min: StyleAbv = None
    abv_max: StyleAbv = None
    og_min: StyleGravity = None
    og_max: StyleGravity = None
    fg_min: StyleGravity = None
    fg_max: StyleGravity = None
    ibu_min: StyleIbu = None
    ibu_max: StyleIbu = None
    color_min_ebc: StyleColour = None
    color_max_ebc: StyleColour = None
    color_min_srm: StyleColour = None
    color_max_srm: StyleColour = None

    # Descriptions
    description: Optional[str] = None
    aroma: Optional[str] = None
    appearance: Optional[str] = None
    flavor: Optional[str] = None
    mouthfeel: Optional[str] = None
    overall_impression: Optional[str] = None
    comments: Optional[str] = None
    history: Optional[str] = None
    ingredients: Optional[str] = None
    comparison: Optional[str] = None
    examples: Optional[str] = None

    is_custom: Optional[bool] = None


class BeerStyle(BeerStyleBase):
    """Schema for beer style responses"""

    id: int
    created_at: datetime
    updated_at: datetime
    # Provenance + fact-check metadata (issue #45)
    source_url: Optional[str] = None
    fact_check_status: Optional[str] = "draft"
    fact_check_notes: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None

    model_config = ConfigDict(extra="ignore", from_attributes=True)


class FactCheckUpdate(WriteModel):
    """Set a beer style's fact-check status (issue #45)."""

    status: str  # draft | verified | disputed
    verified_by: Optional[str] = None
    notes: Optional[str] = None


class BeerStyleMatch(BaseModel):
    """Suggestion result with a simple distance score (lower is better)."""

    style: BeerStyle
    score: float
    matched_fields: List[str] = []


class BeerStyleSearch(BaseModel):
    """Schema for beer style search parameters"""

    query: Optional[str] = None
    guideline_source_id: Optional[int] = None
    category_id: Optional[int] = None
    abv_min: Optional[float] = None
    abv_max: Optional[float] = None
    ibu_min: Optional[int] = None
    ibu_max: Optional[int] = None
    color_min_srm: Optional[float] = None
    color_max_srm: Optional[float] = None
    is_custom: Optional[bool] = None
    limit: int = 100
    offset: int = 0


class BeerStyleBulkImportItem(WriteModel):
    """Schema for a single beer style item in bulk import.

    Supports multiple source formats (BJCP, BA, WBC) with automatic field mapping.
    """
    # Common required field
    name: str

    # Source identification
    # "BJCP", "Brewers Association", "World Beer Cup"
    source: Optional[str] = None
    source_year: Optional[str] = None  # "2021", "2026"

    # Style identifiers (different per source)
    bjcp_id: Optional[str] = None  # BJCP style ID like "18B"
    wbc_id: Optional[str] = None  # World Beer Cup ID like "63"
    style_code: Optional[str] = None  # Generic style code

    # Category info
    category: Optional[str] = None
    category_num: Optional[int] = None
    subcategory: Optional[str] = None
    # Which drink the style describes. Left out, a new style takes it from
    # the category heading ("Cider Styles", "Perry") and an existing one keeps
    # what it has. The Styles page's CSV export writes it, so a file exported
    # from one install says the same in another.
    beverage_type: Optional[str] = None

    @field_validator("beverage_type")
    @classmethod
    def _known_beverage_type(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in BEVERAGE_TYPES:
            raise ValueError("must be one of: " + ", ".join(BEVERAGE_TYPES))
        return value

    # URL for reference
    url: Optional[str] = None

    # Vital statistics (common across all sources)
    og_min: StyleGravity = None
    og_max: StyleGravity = None
    fg_min: StyleGravity = None
    fg_max: StyleGravity = None
    abv_min: StyleAbv = None
    abv_max: StyleAbv = None
    ibu_min: StyleIbu = None
    ibu_max: StyleIbu = None
    srm_min: StyleColour = None  # Maps to color_min_srm
    srm_max: StyleColour = None  # Maps to color_max_srm
    ebc_min: StyleColour = None  # Maps to color_min_ebc
    ebc_max: StyleColour = None  # Maps to color_max_ebc

    # BJCP-specific descriptive fields
    overall_impression: Optional[str] = None
    appearance: Optional[str] = None
    aroma: Optional[str] = None
    flavor: Optional[str] = None
    mouthfeel: Optional[str] = None
    comments: Optional[str] = None
    history: Optional[str] = None
    ingredients: Optional[str] = None
    style_comparison: Optional[str] = None
    commercial_examples: Optional[str] = None

    # BA/WBC-specific descriptive fields
    color_description: Optional[str] = None
    clarity: Optional[str] = None
    malt_aroma_flavor: Optional[str] = None
    hop_aroma_flavor: Optional[str] = None
    apple_aroma_flavor: Optional[str] = None
    bitterness_description: Optional[str] = None
    tannin: Optional[str] = None
    fermentation_characteristics: Optional[str] = None
    body: Optional[str] = None
    additional_notes: Optional[str] = None

    # The CSV import on the Styles page sends a description column; this
    # schema had no field for it, so it was silently dropped (#438).
    description: Optional[str] = None
    origin: Optional[str] = None


class BeerStyleBulkImportRequest(WriteModel):
    """Request schema for bulk importing beer styles"""

    styles: List[BeerStyleBulkImportItem]
    source_name: str  # The guideline source name to use/create
    source_year: Optional[int] = None
    source_abbreviation: Optional[str] = None  # "BJCP", "BA", "WBC"
    # There is deliberately no "replace_existing" here any more: deleting a
    # source's styles and re-inserting them renumbers every id, and both
    # recipes.style_id and the /beer-styles/<id> URLs depend on those ids
    # staying put. An import updates in place (#438).


class BeerStyleBulkImportResult(BaseModel):
    """Result schema for bulk import operation"""

    success: bool
    message: str
    source_id: int
    total_submitted: int
    imported_count: int
    updated_count: int
    skipped_count: int
    errors: List[str] = []
