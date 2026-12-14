"""A shop whose sitemap lists its product pages, read one page at a time.

brewing.hu, MiniKeg and BAHNIK.cz (#690) all work this way: the sitemap (or
the child sitemaps of its index) names every product page, and each product
page describes itself in schema.org terms -- JSON-LD on brewing.hu,
microdata on the Shoptet and PrestaShop themes -- which
``parse_product_page`` reads. One request per product, at the shop's pace.
"""

from __future__ import annotations

from typing import Iterator, List, Optional

from Services.Scrapers.catalogue_base import (
    CatalogueItem,
    CatalogueScraper,
    fetch_sitemap,
    parse_product_page,
)
from Services.Scrapers.polite_fetcher import FetchError, TooManyErrors


class SitemapProductPagesScraper(CatalogueScraper):
    sitemap_path = "/sitemap.xml"
    currency = "EUR"
    # Used when the shop's category says nothing HoppyBrew recognises.
    default_category: Optional[str] = None

    def sitemap_url(self) -> str:
        return f"{self.base_url}{self.sitemap_path}"

    def wanted_sitemap(self, loc: str) -> bool:
        """Which child sitemaps of an index to read (all, by default)."""
        return True

    def is_product(self, entry: dict) -> bool:  # pragma: no cover
        raise NotImplementedError

    def tidy(self, item: CatalogueItem, entry_url: str) -> CatalogueItem:
        """A shop's own corrections to a parsed product."""
        if self.default_category and item.get("category") == "other":
            item["category"] = self.default_category
        return item

    def product_urls(self) -> List[str]:
        index = fetch_sitemap(self.fetcher, self.sitemap_url())
        entries = list(index["urls"])
        for child in index["sitemaps"]:
            if self.wanted_sitemap(child["loc"]):
                entries.extend(fetch_sitemap(self.fetcher, child["loc"])["urls"])
        urls: List[str] = []
        seen = set()
        for entry in entries:
            if self.is_product(entry) and entry["loc"] not in seen:
                seen.add(entry["loc"])
                urls.append(entry["loc"])
        return urls

    def iter_products(self) -> Iterator[CatalogueItem]:
        try:
            urls = self.product_urls()
        except (FetchError, ValueError) as exc:
            self.record_error(self.sitemap_url(), exc)
            return
        self.notes.append(f"{len(urls)} product pages in the sitemap")
        found = 0
        for url in urls:
            try:
                html = self.fetcher.get_text(url)
            except TooManyErrors:
                raise
            except FetchError as exc:
                self.record_error(url, exc)
                continue
            item = parse_product_page(html, url, currency=self.currency)
            if item:
                found += 1
                yield self.tidy(item, url)
        self.complete = found > 0 or not urls
