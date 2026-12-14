"""Any shop whose sitemap lists its product pages, read one page at a time.

The one scraper type the public app ships. Many shop platforms (WooCommerce,
Shoptet, PrestaShop, Shopify and others) publish a sitemap and describe each
product page in schema.org terms -- JSON-LD or microdata -- which
``catalogue_base.parse_product_page`` reads: name, price and currency,
availability, SKU, brand, picture, category path. Point a supplier's
configuration at the shop's address and this scraper walks the sitemap (and
the child sitemaps of an index) at the shop's pace, honouring robots.txt.

Which sitemap entries are product pages: those that carry a picture
(``<image:image>``) or whose address looks like a product (``/product``,
``/produkt``, ``/p/``). When no entry looks like one, every entry is read
and the pages that turn out not to be products are passed by -- slower, but
it still finds them. When the sitemap cannot be read and the home page is a
short "closed for maintenance" notice, the run ends as unavailable, not
failed, and marks nothing gone.

A shop that needs more than this (an API, a listing endpoint, its own
category names) gets a scraper of its own, added by a plugin:
see ``examples/plugins/example_shop`` in the repository.
"""

from __future__ import annotations

from typing import List
from urllib.parse import urlparse

from Services.Scrapers.catalogue_base import fetch_sitemap, maintenance_notice
from Services.Scrapers.polite_fetcher import FetchError, TooManyErrors
from Services.Scrapers.sitemap_pages_scraper import SitemapProductPagesScraper

PRODUCT_PATH_MARKERS = ("/product", "/produkt", "/p/")


class GenericSitemapShopScraper(SitemapProductPagesScraper):
    scraper_type = "sitemap_shop"
    display_name = "Generic shop (sitemap)"
    default_base_url = ""
    default_delay_seconds = 3

    def is_product(self, entry: dict) -> bool:
        if entry.get("images"):
            return True
        path = urlparse(entry.get("loc") or "").path.lower()
        return any(marker in path for marker in PRODUCT_PATH_MARKERS)

    def product_urls(self) -> List[str]:
        try:
            index = fetch_sitemap(self.fetcher, self.sitemap_url())
        except (FetchError, ValueError):
            self._check_home_page()
            raise
        entries = list(index["urls"])
        for child in index["sitemaps"]:
            if self.wanted_sitemap(child["loc"]):
                entries.extend(fetch_sitemap(self.fetcher, child["loc"])["urls"])
        chosen = [e for e in entries if self.is_product(e)] or entries
        return list(dict.fromkeys(entry["loc"] for entry in chosen))

    def _check_home_page(self) -> None:
        """The sitemap failed: a short "closed for maintenance" home page
        makes the run ``unavailable`` rather than failed."""
        try:
            html = self.fetcher.get_text(f"{self.base_url}/")
        except TooManyErrors:
            raise
        except FetchError:
            return
        notice = maintenance_notice(html)
        if notice:
            self.unavailable = f'The shop shows a maintenance page: "{notice}"'
