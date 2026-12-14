"""A made-up plugin that fails half-way through registering."""

from Services.Scrapers.catalogue_base import CatalogueScraper


class HalfScraper(CatalogueScraper):
    scraper_type = "half_shop"
    display_name = "Half Shop"
    default_base_url = "https://half.example.com"


def register(registry):
    registry.add_scraper(HalfScraper, hosts=["half.example.com"])
    raise RuntimeError("the plugin broke while registering")
