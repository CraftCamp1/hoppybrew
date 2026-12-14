SYNTHETIC. A made-up shop ("Example Homebrew Shop", shop.example) for the
tests of the public catalogue framework and the generic `sitemap_shop`
scraper (`tests/test_modules/test_catalogue_framework.py`) and of the example
plugin in `examples/plugins/example_shop`. No real shop's pages are here.

- `sitemap.xml`: a sitemap index naming a product sitemap and a page sitemap.
- `sitemap-products.xml`: two product pages with pictures, one gift-card page
  under /product/ without a picture, and the shop's home page.
- `sitemap-pages.xml`: an "about" page.
- `product_pale_malt.html`: schema.org JSON-LD (Product + BreadcrumbList).
- `product_citra.html`: schema.org microdata, out of stock.
- `product_gift_card.html`: no product data at all (not a product to us).
- `maintenance.html`: the short "closed for maintenance" page.
