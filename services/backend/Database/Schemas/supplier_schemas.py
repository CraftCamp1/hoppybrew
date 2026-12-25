"""Pydantic schemas for supplier management API"""

from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Any, ClassVar, Dict, FrozenSet, List, Optional
from datetime import datetime
from decimal import Decimal
from Database.Schemas.delivery import Countries, Delivery, DeliveryTerms, readable_countries
from Database.Schemas.strict_input import WriteModel


# Scraping Supplier Schemas
class ScrapingSupplierBase(WriteModel):
    """Base scraping-supplier schema with common fields"""
    name: str = Field(..., max_length=255)
    website_url: str = Field(..., max_length=500)
    country_code: str = Field(..., max_length=3)
    currency: str = Field(default="EUR", max_length=3)
    contact_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=50)
    is_active: bool = True
    notes: Optional[str] = None
    # What a parcel from this shop costs, for "Make it mine".
    delivery: Optional[DeliveryTerms] = None
    # The countries it delivers to; None when nobody has said.
    delivers_to: Optional[Countries] = None


class ScrapingSupplierCreate(ScrapingSupplierBase):
    """Schema for creating a new scraping supplier"""


class ScrapingSupplierUpdate(WriteModel):
    """Schema for updating a scraping supplier (all fields optional)"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name", "website_url", "country_code", "currency", "is_active"})

    name: Optional[str] = Field(None, max_length=255)
    website_url: Optional[str] = Field(None, max_length=500)
    country_code: Optional[str] = Field(None, max_length=3)
    currency: Optional[str] = Field(None, max_length=3)
    contact_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None
    notes: Optional[str] = None
    delivery: Optional[DeliveryTerms] = None
    # The countries it delivers to; None when nobody has said.
    delivers_to: Optional[Countries] = None


class ScrapingSupplier(ScrapingSupplierBase):
    """Complete scraping-supplier schema with ID and timestamps"""
    id: int
    last_scraped_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    delivery: Optional[Delivery] = None

    # A read never fails on what is stored.
    @field_validator("delivery", mode="before")
    @classmethod
    def _readable_delivery(cls, value: Any) -> Any:
        return Delivery.of(value) if isinstance(value, dict) else value

    @field_validator("delivers_to", mode="before")
    @classmethod
    def _readable_countries(cls, value: Any) -> Any:
        return readable_countries(value)


# Scraper Configuration Schemas
class ScraperConfigBase(WriteModel):
    """Base scraper configuration schema"""
    scraper_type: str = Field(..., max_length=100)
    base_url: str = Field(..., max_length=500)
    selectors: Dict[str, Any] = Field(default_factory=dict)
    pagination_config: Dict[str, Any] = Field(default_factory=dict)
    rate_limit_seconds: int = Field(default=3, ge=1, le=60)
    request_headers: Dict[str, str] = Field(default_factory=dict)
    include_categories: List[str] = Field(default_factory=list)
    exclude_categories: List[str] = Field(default_factory=list)
    is_active: bool = True
    notes: Optional[str] = None


class ScraperConfigCreate(ScraperConfigBase):
    """Schema for creating scraper configuration"""
    supplier_id: int


class ScraperConfigUpdate(WriteModel):
    """Schema for updating scraper configuration (all fields optional)"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset(
        {
            "scraper_type", "base_url", "selectors", "rate_limit_seconds", "is_active",
        }
    )

    scraper_type: Optional[str] = Field(None, max_length=100)
    base_url: Optional[str] = Field(None, max_length=500)
    selectors: Optional[Dict[str, Any]] = None
    pagination_config: Optional[Dict[str, Any]] = None
    rate_limit_seconds: Optional[int] = Field(None, ge=1, le=60)
    request_headers: Optional[Dict[str, str]] = None
    include_categories: Optional[List[str]] = None
    exclude_categories: Optional[List[str]] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None

    # These four are nullable columns, so an explicit ``null`` used to be
    # stored as one; every reader then had to tolerate it (#591). Store the
    # empty value instead (#595). A key that is left out is still left alone:
    # validators do not run on a default.
    @field_validator("pagination_config", "request_headers", mode="before")
    @classmethod
    def _null_mapping_is_empty(cls, value: Any) -> Any:
        return {} if value is None else value

    @field_validator("include_categories", "exclude_categories", mode="before")
    @classmethod
    def _null_list_is_empty(cls, value: Any) -> Any:
        return [] if value is None else value


class ScraperConfig(ScraperConfigBase):
    """Complete scraper configuration schema"""
    id: int
    supplier_id: int
    last_validated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    # These columns are nullable JSON, and a configuration created outside
    # this API (or before these fields existed) has NULL in them: read as
    # empty rather than answer 500 (#591).
    @field_validator("pagination_config", "request_headers", mode="before")
    @classmethod
    def _null_mapping_is_empty(cls, value: Any) -> Any:
        return {} if value is None else value

    @field_validator("include_categories", "exclude_categories", mode="before")
    @classmethod
    def _null_list_is_empty(cls, value: Any) -> Any:
        return [] if value is None else value


# Supplier Product Schemas
class SupplierProductBase(WriteModel):
    """Base supplier product schema"""
    external_product_id: Optional[str] = Field(None, max_length=255)
    product_url: str = Field(..., max_length=1000)
    name: str = Field(..., max_length=500)
    manufacturer: Optional[str] = Field(None, max_length=255)
    category: Optional[str] = Field(None, max_length=100)
    price: Optional[Decimal] = Field(None, max_digits=10, decimal_places=2)
    currency: str = Field(default="EUR", max_length=3)
    # The column is ``String(50)``: 100 let a 51-100 character value past
    # validation and fail on PostgreSQL's INSERT as a 500 (#595).
    package_size: Optional[str] = Field(None, max_length=50)
    package_unit: Optional[str] = Field(None, max_length=20)
    package_size_value: Optional[Decimal] = Field(
        None, max_digits=10, decimal_places=3, description="Normalized package size in base unit (grams/ml)")
    # NUMERIC(14, 8) since 0090_rounding_leftovers (#622).
    price_per_unit: Optional[Decimal] = Field(
        None, max_digits=14, decimal_places=8, description="Price per gram/ml for comparison")
    in_stock: bool = True
    stock_quantity: Optional[int] = None
    # Extracted specifications for filtering
    alpha_acid: Optional[Decimal] = Field(
        None, max_digits=5, decimal_places=2, description="Alpha acid percentage for hops")
    harvest_year: Optional[int] = Field(
        None, description="Harvest year for hops")
    ebc_color: Optional[str] = Field(
        None, max_length=20, description="EBC color for malts")
    description: Optional[str] = Field(
        None, description="Full product description")
    product_data: Dict[str, Any] = Field(default_factory=dict)
    image_url: Optional[str] = Field(None, max_length=1000)
    match_status: str = Field(default="pending", max_length=50)


class SupplierProductCreate(SupplierProductBase):
    """Schema for creating a supplier product"""
    supplier_id: int


class SupplierProductUpdate(WriteModel):
    """Schema for updating a supplier product"""

    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset(
        {
            "product_url", "name", "currency", "in_stock", "match_status", "manually_reviewed",
        }
    )

    external_product_id: Optional[str] = Field(None, max_length=255)
    product_url: Optional[str] = Field(None, max_length=1000)
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=500)
    manufacturer: Optional[str] = Field(None, max_length=255)
    category: Optional[str] = Field(None, max_length=100)
    price: Optional[Decimal] = Field(None, max_digits=10, decimal_places=2)
    currency: Optional[str] = Field(None, max_length=3)
    package_size: Optional[str] = Field(None, max_length=50)
    package_unit: Optional[str] = Field(None, max_length=20)
    package_size_value: Optional[Decimal] = Field(
        None, max_digits=10, decimal_places=3)
    price_per_unit: Optional[Decimal] = Field(
        None, max_digits=14, decimal_places=8)
    in_stock: Optional[bool] = None
    stock_quantity: Optional[int] = None
    # Extracted specifications
    alpha_acid: Optional[Decimal] = Field(None, max_digits=5, decimal_places=2)
    harvest_year: Optional[int] = None
    ebc_color: Optional[str] = Field(None, max_length=20)
    description: Optional[str] = None
    product_data: Optional[Dict[str, Any]] = None
    image_url: Optional[str] = Field(None, max_length=1000)
    match_confidence: Optional[Decimal] = Field(
        None, max_digits=5, decimal_places=2)
    match_status: Optional[str] = Field(None, max_length=50)
    manually_reviewed: Optional[bool] = None


class SupplierProductLink(WriteModel):
    """Schema for linking a supplier product to a library item"""
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    match_confidence: Optional[Decimal] = Field(None, ge=0, le=100)
    manually_reviewed: bool = True


class SupplierProduct(SupplierProductBase):
    """Complete supplier product schema"""
    id: int
    supplier_id: int
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    match_confidence: Optional[Decimal] = None
    manually_reviewed: bool = False
    first_seen_at: datetime
    last_seen_at: datetime
    disappeared_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    # The stored copy of the picture (#690), relative to the uploads
    # folder; served by GET /supplier-products/{id}/image. None until the
    # scraper has stored one.
    image_local_path: Optional[str] = None

    # Computed/derived fields for API response
    supplier_name: Optional[str] = Field(
        None, description="Name of the supplier")

    # Our own category tree and tags (#711): read-only, worked out from the
    # shop's category path and the name whenever the product is written.
    taxonomy_category: Optional[str] = None
    taxonomy_subcategory: Optional[str] = None
    tags: List[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    # ``import-csv`` stored ``product_data`` as JSON null until #591, and the
    # live catalogue still has such rows: read them as empty rather than
    # answer the whole list with a 500 (#589).
    @field_validator("product_data", mode="before")
    @classmethod
    def _null_product_data_is_empty(cls, value: Any) -> Any:
        return {} if value is None else value


# Scraper Log Schemas
class ScraperLogBase(BaseModel):
    """Base scraper log schema"""
    status: str = Field(..., max_length=50)
    products_found: int = 0
    products_created: int = 0
    products_updated: int = 0
    products_unchanged: int = 0
    products_disappeared: int = 0
    errors: List[Dict[str, Any]] = Field(default_factory=list)
    log_message: Optional[str] = None
    triggered_by: str = Field(default="manual", max_length=50)


class ScraperLogCreate(ScraperLogBase):
    """Schema for creating a scraper log"""
    supplier_id: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None


class ScraperLog(ScraperLogBase):
    """Complete scraper log schema"""
    id: int
    supplier_id: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# Request/Response Schemas
class ScrapeRequest(WriteModel):
    """Request schema for triggering a scrape"""
    max_pages: Optional[int] = Field(default=None, ge=1, le=100)
    categories: Optional[List[str]] = None
    fetch_details: bool = True


class ScrapeResponse(BaseModel):
    """Response schema for scrape operation"""
    message: str
    log_id: Optional[int] = None
    supplier_id: int
    status: str


class SupplierDeleteImpact(BaseModel):
    """What deleting a supplier would take with it (#681)."""
    supplier_id: int
    name: str
    is_active: bool
    products: int
    price_records: int
    scraper_logs: int
    # Inventory items linked to one of the products: they keep their stock
    # and lose the link.
    stock_items: int


class ScrapingSupplierListResponse(BaseModel):
    """Response schema for listing scraping suppliers with stats"""
    suppliers: List[ScrapingSupplier]
    total: int


class SupplierProductListResponse(BaseModel):
    """Response schema for listing supplier products with filters"""
    products: List[SupplierProduct]
    total: int
    unmatched_count: int
    pending_review_count: int
