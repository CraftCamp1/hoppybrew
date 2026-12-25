"""
Supplier models for managing ingredient suppliers and web scraping.

This module handles:
- Supplier company information
- Scraper configuration for each supplier
- Scraped product data from suppliers
- Scraping operation logs
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    Index,
    Numeric,
    Text,
    ForeignKey,
    JSON,
    text as sa_text,
)
from sqlalchemy.orm import backref, relationship
from sqlalchemy.sql import func
from typing import Optional, Dict, Any

from database import Base
from Database.timestamps import UTCDateTime


class ScrapingSupplier(Base):
    """
    Represents a supplier of brewing ingredients for web scraping.

    Examples: "Example Homebrew Shop" (SK), "Other Example Shop" (CZ)

    Note: Named ScrapingSupplier to avoid conflict with the existing Supplier
    model in ingredient_library.py. The table is named 'scraping_suppliers'.
    """
    __tablename__ = "scraping_suppliers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False,
                  unique=True)  # "Example Homebrew Shop"
    website_url = Column(String(500), nullable=False)  # Base website URL
    country_code = Column(String(3), nullable=False)  # "SK", "CZ", "BE"
    currency = Column(String(3), nullable=False, default="EUR")  # "EUR", "CZK"

    # Contact information
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(50), nullable=True)

    # Status tracking
    is_active = Column(Boolean, default=True, nullable=False)
    last_scraped_at = Column(UTCDateTime(), nullable=True)

    # Metadata
    notes = Column(Text, nullable=True)  # Admin notes about the supplier
    # What a parcel costs from this shop (``0108``), as a person read it on the
    # shop's own page: ``Database.Schemas.make_it_mine.DeliveryTerms``, in the
    # shop's currency. NULL: nobody has entered it.
    delivery = Column(JSON(none_as_null=True), nullable=True)
    # The countries it delivers to, as codes (``0110``). NULL: nobody has said.
    delivers_to = Column(JSON(none_as_null=True), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now(), nullable=False)

    # Relationships
    scraper_config = relationship(
        "ScraperConfiguration", back_populates="supplier", uselist=False, cascade="all, delete-orphan")
    products = relationship(
        "SupplierProduct", back_populates="supplier", cascade="all, delete-orphan")
    scraper_logs = relationship(
        "ScraperLog", back_populates="supplier", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Supplier(id={self.id}, name='{self.name}', country='{self.country_code}', active={self.is_active})>"

    def to_dict(self) -> Dict[str, Any]:
        """Convert supplier to dictionary for API responses."""
        return {
            "id": self.id,
            "name": self.name,
            "website_url": self.website_url,
            "country_code": self.country_code,
            "currency": self.currency,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "is_active": self.is_active,
            "last_scraped_at": self.last_scraped_at.isoformat() if self.last_scraped_at else None,
            "notes": self.notes,
            "delivery": self.delivery,
            "delivers_to": self.delivers_to,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "product_count": len(self.products) if self.products else 0,
        }


class ScraperConfiguration(Base):
    """
    Configuration for scraping a specific supplier's website.

    Stores CSS/XPath selectors, pagination rules, rate limits, etc.
    """
    __tablename__ = "scraper_configurations"

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="CASCADE"), nullable=False, unique=True)

    # Scraper identification
    # A registered scraper's type, e.g. "sitemap_shop"
    scraper_type = Column(String(100), nullable=False)
    base_url = Column(String(500), nullable=False)  # Starting URL for scraping

    # Configuration stored as JSON
    # CSS/XPath selectors for product data
    selectors = Column(JSON, nullable=False)
    """
    Example selectors structure:
    {
        "product_card": ".product-item",
        "product_name": "h2.product-name",
        "price": ".price",
        "product_url": "a.product-link",
        "image": "img.product-image",
        "specs": {
            "ebc": ".ebc-value",
            "alpha_acid": ".alpha-value",
            "manufacturer": ".manufacturer"
        }
    }
    """

    pagination_config = Column(JSON, nullable=True)  # How to handle pagination
    """
    Example pagination:
    {
        "type": "infinite_scroll",  # or "numbered_pages", "load_more_button"
        "next_page_selector": ".pagination .next",
        "max_pages": 50
    }
    """

    # Rate limiting and headers
    rate_limit_seconds = Column(
        Integer, default=3, nullable=False)  # Delay between requests
    request_headers = Column(JSON, nullable=True)  # Custom HTTP headers
    """
    Example headers:
    {
        "User-Agent": "Mozilla/5.0...",
        "Accept-Language": "en-US,en;q=0.9"
    }
    """

    # Category filtering
    # Categories to scrape (null = all)
    include_categories = Column(JSON, nullable=True)
    exclude_categories = Column(JSON, nullable=True)  # Categories to skip
    """
    Example:
    include_categories: ["malts", "hops", "yeasts"]
    exclude_categories: ["equipment", "accessories", "apparel"]
    """

    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    # Last time config was validated
    last_validated_at = Column(UTCDateTime(), nullable=True)

    # Metadata
    notes = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now(), nullable=False)

    # Relationships
    supplier = relationship(
        "ScrapingSupplier", back_populates="scraper_config")

    def __repr__(self):
        return (
            f"<ScraperConfiguration(id={self.id}, type='{self.scraper_type}', "
            f"supplier_id={self.supplier_id}, active={self.is_active})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            "id": self.id,
            "supplier_id": self.supplier_id,
            "scraper_type": self.scraper_type,
            "base_url": self.base_url,
            "selectors": self.selectors,
            "pagination_config": self.pagination_config,
            "rate_limit_seconds": self.rate_limit_seconds,
            "request_headers": self.request_headers,
            "include_categories": self.include_categories,
            "exclude_categories": self.exclude_categories,
            "is_active": self.is_active,
            "last_validated_at": self.last_validated_at.isoformat() if self.last_validated_at else None,
            "notes": self.notes,
        }


class SupplierProduct(Base):
    """
    Products scraped from supplier websites.

    These can be linked to LibraryFermentable, LibraryHop, or LibraryYeast items
    for price comparison and availability tracking.
    """
    __tablename__ = "supplier_products"

    # The scraper's dedupe guarantee. A supplier may put several
    # package-size variants behind one product URL, so uniqueness cannot be
    # (supplier_id, product_url) for every row. Instead:
    #   - external_product_id present -> unique (supplier_id, external_product_id)
    #   - external_product_id NULL    -> unique (supplier_id, product_url)
    # Two partial unique indexes, so the two rules never overlap. The predicate
    # is given for SQLite as well as PostgreSQL, so the test suite enforces the
    # same rule the production database does rather than a stricter full-table
    # unique index. Issue #384.
    __table_args__ = (
        Index(
            "uq_sp_sid_extid",
            "supplier_id",
            "external_product_id",
            unique=True,
            postgresql_where=sa_text("external_product_id IS NOT NULL"),
            sqlite_where=sa_text("external_product_id IS NOT NULL"),
        ),
        Index(
            "uq_sp_sid_url_noext",
            "supplier_id",
            "product_url",
            unique=True,
            postgresql_where=sa_text("external_product_id IS NULL"),
            sqlite_where=sa_text("external_product_id IS NULL"),
        ),
        # The products page filters by our category and subcategory (#711).
        Index("ix_sp_taxonomy", "taxonomy_category", "taxonomy_subcategory"),
    )

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="CASCADE"), nullable=False, index=True)

    # External reference
    # Supplier's product ID/SKU
    external_product_id = Column(String(255), nullable=True)
    # Direct link to product page
    product_url = Column(String(1000), nullable=False)

    # Links to Library items (only one should be set)
    library_fermentable_id = Column(Integer, ForeignKey(
        "library_fermentables.id", ondelete="SET NULL"), nullable=True, index=True)
    library_hop_id = Column(Integer, ForeignKey(
        "library_hops.id", ondelete="SET NULL"), nullable=True, index=True)
    library_yeast_id = Column(Integer, ForeignKey(
        "library_yeasts.id", ondelete="SET NULL"), nullable=True, index=True)

    # Product information
    # Renamed from product_name for consistency
    name = Column(String(500), nullable=False)
    manufacturer = Column(String(255), nullable=True)
    # "malt", "hop", "yeast", "adjunct"
    category = Column(String(100), nullable=True)

    # Pricing
    price = Column(Numeric(10, 2), nullable=True)
    currency = Column(String(3), nullable=False, default="EUR")
    package_size = Column(String(50), nullable=True)  # "25kg", "100g", "11g"
    package_unit = Column(String(20), nullable=True)  # "kg", "g", "piece"

    # Availability
    in_stock = Column(Boolean, default=True, nullable=False)
    stock_quantity = Column(Integer, nullable=True)  # If available

    # Extracted specifications (for quick filtering/comparison)
    alpha_acid = Column(Numeric(5, 2), nullable=True)  # For hops: 12.5 = 12.5%
    harvest_year = Column(Integer, nullable=True)  # For hops: 2024
    ebc_color = Column(String(20), nullable=True)  # For malts: "3-4.2"
    description = Column(Text, nullable=True)  # Full product description

    # Normalized package info for comparison
    package_size_value = Column(
        Numeric(10, 3), nullable=True)  # 100 for "100g"
    # The price of a gram (or ml): ``price / package_size_value``. 38.90 for a
    # 25 kg sack is 0.001556, which NUMERIC(10, 4) until
    # 0090_rounding_leftovers (#622) stored as 0.0016 -- 40.00 the sack, as
    # #607 found for the ledger's unit cost. Eight decimals, the same six
    # integer digits.
    price_per_unit = Column(Numeric(14, 8), nullable=True)

    # Additional data stored as JSON
    product_data = Column(JSON, nullable=True)
    """
    Example product_data:
    {
        "ebc": "3-4.2",
        "alpha_acid": "12.8%",
        "harvest_year": "2024",
        "attenuation": "75-79%",
        "variants": [
            {"size": "1kg", "price": 1.54},
            {"size": "25kg", "price": 38.50}
        ]
    }
    """

    # Our own shop-like category tree, from the shop's category path and the
    # name (modules/product_taxonomy.py, #711). ``category`` above keeps its
    # coarse meaning. ``taxonomy_source`` says what decided ("path", "name",
    # "coarse", "none"); ``taxonomy_version`` the rules' version, so rows
    # classified by older rules can be found and classified again.
    taxonomy_category = Column(String(40), nullable=True)
    taxonomy_subcategory = Column(String(40), nullable=True)
    taxonomy_source = Column(String(10), nullable=True)
    taxonomy_version = Column(Integer, nullable=True)

    # Media
    image_url = Column(String(1000), nullable=True)
    # If we download images
    image_local_path = Column(String(500), nullable=True)
    # When "Load Images" last tried this product's page, whatever came of it.
    # The refresh takes the products tried least recently first, so one that
    # never yields an image cannot hold up the rest (#536).
    image_refresh_attempted_at = Column(UTCDateTime(), nullable=True)

    # Matching information
    # 'fermentable', 'hop', 'yeast', 'adjunct'
    matched_item_type = Column(String(50), nullable=True, index=True)
    # ID of the matched library item
    matched_item_id = Column(Integer, nullable=True)
    # 0-100, confidence score
    match_confidence = Column(Numeric(5, 2), nullable=True, index=True)
    matched_at = Column(UTCDateTime(), nullable=True)  # When the match was made
    # "pending", "matched", "manual", "rejected"
    match_status = Column(String(50), default="pending", nullable=False)
    manually_reviewed = Column(Boolean, default=False, nullable=False)

    # Tracking
    first_seen_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    last_seen_at = Column(UTCDateTime(), server_default=func.now(),
                          onupdate=func.now(), nullable=False)
    # When product stopped appearing in scrapes
    disappeared_at = Column(UTCDateTime(), nullable=True)

    # Metadata
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now(), nullable=False)

    # Relationships
    supplier = relationship("ScrapingSupplier", back_populates="products")
    library_fermentable = relationship(
        "LibraryFermentable", foreign_keys=[library_fermentable_id])
    library_hop = relationship("LibraryHop", foreign_keys=[library_hop_id])
    library_yeast = relationship(
        "LibraryYeast", foreign_keys=[library_yeast_id])
    tag_rows = relationship(
        "SupplierProductTag",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="SupplierProductTag.tag",
    )

    @property
    def tags(self) -> list:
        """The product's tags (1.5" tri-clamp, ball lock...), sorted."""
        return [row.tag for row in self.tag_rows]

    def __repr__(self):
        return (
            f"<SupplierProduct(id={self.id}, name='{self.name}', "
            f"supplier_id={self.supplier_id}, match_status='{self.match_status}')>"
        )

    @property
    def linked_library_item_type(self) -> Optional[str]:
        """Return the type of linked library item."""
        if self.library_fermentable_id:
            return "fermentable"
        elif self.library_hop_id:
            return "hop"
        elif self.library_yeast_id:
            return "yeast"
        return None

    @property
    def linked_library_item_id(self) -> Optional[int]:
        """Return the ID of the linked library item."""
        if self.library_fermentable_id:
            return self.library_fermentable_id
        elif self.library_hop_id:
            return self.library_hop_id
        elif self.library_yeast_id:
            return self.library_yeast_id
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert product to dictionary."""
        return {
            "id": self.id,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier.name if self.supplier else None,
            "external_product_id": self.external_product_id,
            "product_url": self.product_url,
            "name": self.name,
            "manufacturer": self.manufacturer,
            "category": self.category,
            "price": float(self.price) if self.price else None,
            "currency": self.currency,
            "package_size": self.package_size,
            "package_unit": self.package_unit,
            "package_size_value": float(self.package_size_value) if self.package_size_value else None,
            "price_per_unit": float(self.price_per_unit) if self.price_per_unit else None,
            "in_stock": self.in_stock,
            "stock_quantity": self.stock_quantity,
            # Extracted specifications
            "alpha_acid": float(self.alpha_acid) if self.alpha_acid else None,
            "harvest_year": self.harvest_year,
            "ebc_color": self.ebc_color,
            "description": self.description,
            "product_data": self.product_data,
            "image_url": self.image_url,
            "linked_to": {
                "type": self.linked_library_item_type,
                "id": self.linked_library_item_id,
            } if self.linked_library_item_type else None,
            "match_confidence": float(self.match_confidence) if self.match_confidence else None,
            "match_status": self.match_status,
            "manually_reviewed": self.manually_reviewed,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
        }


class ScraperLog(Base):
    """
    Logs of scraping operations for monitoring and debugging.
    """
    __tablename__ = "scraper_logs"

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="CASCADE"), nullable=False, index=True)

    # Timing
    started_at = Column(UTCDateTime(), nullable=False, index=True)
    completed_at = Column(UTCDateTime(), nullable=True)
    duration_seconds = Column(Integer, nullable=True)

    # Status and results
    # "running", "success", "partial", "failed"
    status = Column(String(50), nullable=False)
    products_found = Column(Integer, default=0, nullable=False)
    products_created = Column(Integer, default=0, nullable=False)
    products_updated = Column(Integer, default=0, nullable=False)
    products_unchanged = Column(Integer, default=0, nullable=False)
    products_disappeared = Column(Integer, default=0, nullable=False)

    # Error tracking
    errors = Column(JSON, nullable=True)  # List of errors encountered
    """
    Example errors:
    [
        {
            "url": "https://...",
            "error": "ConnectionTimeout",
            "message": "Request timeout after 30 seconds"
        }
    ]
    """

    # Summary
    log_message = Column(Text, nullable=True)

    # Metadata
    # "scheduled", "manual", "api"
    triggered_by = Column(String(100), nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)

    # Relationships
    supplier = relationship("ScrapingSupplier", back_populates="scraper_logs")

    def __repr__(self):
        return (
            f"<ScraperLog(id={self.id}, supplier_id={self.supplier_id}, "
            f"status='{self.status}', products_found={self.products_found})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert log to dictionary."""
        return {
            "id": self.id,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier.name if self.supplier else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "status": self.status,
            "products_found": self.products_found,
            "products_created": self.products_created,
            "products_updated": self.products_updated,
            "products_unchanged": self.products_unchanged,
            "products_disappeared": self.products_disappeared,
            "errors": self.errors,
            "log_message": self.log_message,
            "triggered_by": self.triggered_by,
        }


class ProductPriceHistory(Base):
    """
    Track price changes for supplier products over time.

    This enables historical price analysis and trend tracking.
    """
    __tablename__ = "product_price_history"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey(
        "supplier_products.id", ondelete="CASCADE"), nullable=False, index=True)

    # Price at this point in time
    price = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="EUR")

    # When this price was recorded
    recorded_at = Column(UTCDateTime(), server_default=func.now(),
                         nullable=False, index=True)

    # Optional notes (e.g., "Sale price", "Regular price update")
    note = Column(String(255), nullable=True)

    # Source of the price change
    source = Column(String(50), nullable=True)  # "scraper", "manual", "import"

    # Relationships. A product's price records go with it: the column is NOT
    # NULL with ON DELETE CASCADE, and the plain backref had the ORM set it to
    # NULL instead, so deleting a product (or its supplier) with any price
    # history was an IntegrityError, a 500 (#681). Whether a delete may take
    # price history at all is the services' check, not this cascade's.
    product = relationship(
        "SupplierProduct",
        backref=backref("price_history", cascade="all, delete-orphan"),
    )

    def __repr__(self):
        return (
            f"<ProductPriceHistory(id={self.id}, product_id={self.product_id}, "
            f"price={self.price}, recorded_at={self.recorded_at})>"
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "product_id": self.product_id,
            "price": float(self.price) if self.price else None,
            "currency": self.currency,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
            "note": self.note,
            "source": self.source,
        }


class SupplierProductTag(Base):
    """One tag of a supplier product: a connector system or size, the gas, the
    material, the product family it fits (#711). One row per tag, so the
    products page can filter and count by tag on an index."""
    __tablename__ = "supplier_product_tags"

    product_id = Column(Integer, ForeignKey(
        "supplier_products.id", ondelete="CASCADE"), primary_key=True)
    tag = Column(String(40), primary_key=True, index=True)

    product = relationship("SupplierProduct", back_populates="tag_rows")

    def __repr__(self):
        return f"<SupplierProductTag(product_id={self.product_id}, tag='{self.tag}')>"
