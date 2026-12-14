"""An example HoppyBrew plugin: a scraper and a seed for a made-up shop.

"Example Homebrew Shop" (shop.example) publishes a sitemap and schema.org
product pages, so its scraper is the built-in generic one with the shop's
own address, pace and one correction: anything the shop files under
"Kits" is equipment.
"""

from Services.Scrapers.generic_sitemap_scraper import GenericSitemapShopScraper

SHOP_NAME = "Example Homebrew Shop"
SHOP_URL = "https://shop.example"


class ExampleShopScraper(GenericSitemapShopScraper):
    scraper_type = "example_shop"
    display_name = SHOP_NAME
    default_base_url = SHOP_URL
    default_delay_seconds = 5

    def tidy(self, item, entry_url):
        item = super().tidy(item, entry_url)
        if "kits" in (item.get("category_path") or "").lower():
            item["category"] = "equipment"
        return item


def seed_example_shop(session):
    """Add the shop as a supplier (once) with its scraper configuration."""
    import Database.Models.Suppliers as models
    from modules import supplier_service

    if not session.query(models.ScrapingSupplier).filter_by(website_url=SHOP_URL).first():
        session.add(models.ScrapingSupplier(
            name=SHOP_NAME, website_url=SHOP_URL, country_code="DE", currency="EUR", is_active=True,
        ))
        session.commit()
    return supplier_service.ensure_known_scraper_configs(session)


def register(registry):
    registry.add_scraper(ExampleShopScraper, hosts=["shop.example"])
    registry.add_seed("example_shop", seed_example_shop, description="Example Homebrew Shop as a supplier")
