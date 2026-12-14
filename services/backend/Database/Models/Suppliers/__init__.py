"""
Supplier management models.

This package contains models for:
- Supplier information (ScrapingSupplier - for web scraping)
- Scraper configuration
- Scraped products
- Scraping logs
- Price history tracking
"""

from .supplier import (
    ScrapingSupplier,
    ScraperConfiguration,
    SupplierProduct,
    SupplierProductTag,
    ScraperLog,
    ProductPriceHistory,
)

# Alias for backward compatibility
Supplier = ScrapingSupplier

__all__ = [
    "ScrapingSupplier",
    "Supplier",  # Alias for backward compatibility
    "ScraperConfiguration",
    "SupplierProduct",
    "SupplierProductTag",
    "ScraperLog",
    "ProductPriceHistory",
]
