"""The public catalogue framework (#690): the polite fetcher, the pure
helpers, schema.org product pages, and the one built-in scraper type,
``sitemap_shop`` (any shop with a sitemap and schema.org product pages).

Every response comes from ``FixtureShop``: no test makes a live request. The
shop pages are SYNTHETIC ("Example Homebrew Shop" in
``tests/fixtures/scrapers/example_shop``). A particular shop's scraper is a
plugin's (``examples/plugins/example_shop``; tests in
``test_example_shop_plugin.py``).
"""

from decimal import Decimal

import pytest

from fixture_shop_transport import FixtureShop, fixture_text
from Services.Scrapers.catalogue_base import (
    maintenance_notice,
    map_category,
    parse_package,
    parse_product_page,
    price_in_text,
    to_price,
)
from Services.Scrapers.generic_sitemap_scraper import GenericSitemapShopScraper
from Services.Scrapers.polite_fetcher import (
    USER_AGENT,
    DisallowedByRobots,
    FetchError,
    TooManyErrors,
)


# ----------------------------------------------------------------------
# The polite fetcher
# ----------------------------------------------------------------------


def test_fetcher_sends_the_generic_user_agent_and_waits_between_requests():
    shop = FixtureShop().add("https://shop.example/a", "a").add("https://shop.example/b", "b")
    fetcher = shop.fetcher("https://shop.example", delay_seconds=0)

    fetcher.get_text("https://shop.example/a")
    fetcher.get_text("https://shop.example/b")

    assert {r["headers"]["User-Agent"] for r in shop.requests} == {USER_AGENT}
    assert "@" not in USER_AGENT
    # robots.txt, a, b: each request after the first waits at least 1.5 s.
    assert shop.urls() == [
        "https://shop.example/robots.txt", "https://shop.example/a", "https://shop.example/b",
    ]
    assert shop.sleeps and all(s >= 1.5 for s in shop.sleeps)


def test_fetcher_obeys_robots_disallow_and_crawl_delay():
    shop = FixtureShop(robots="User-agent: *\nCrawl-delay: 15\nDisallow: /admin/\n")
    shop.add("https://shop.example/ok", "fine")
    fetcher = shop.fetcher("https://shop.example", delay_seconds=2)

    assert fetcher.delay_seconds == 15
    with pytest.raises(DisallowedByRobots):
        fetcher.get("https://shop.example/admin/secret")
    assert "https://shop.example/admin/secret" not in shop.urls()
    fetcher.get_text("https://shop.example/ok")
    assert shop.sleeps == [15]


def test_fetcher_backs_off_on_429_and_5xx_then_succeeds():
    shop = FixtureShop()
    shop.add("https://shop.example/p", "busy", status=429, headers={"Retry-After": "7"}, repeat=False)
    shop.add("https://shop.example/p", "down", status=503, repeat=False)
    shop.add("https://shop.example/p", "ok")
    fetcher = shop.fetcher("https://shop.example")

    assert fetcher.get_text("https://shop.example/p") == "ok"
    # The delay before the request, Retry-After 7 s, then the second
    # back-off step (15 s); a retry goes straight after its back-off.
    assert shop.sleeps == [2, 7, 15]
    assert fetcher.stats.retries == 2


def test_fetcher_gives_up_after_repeated_errors():
    shop = FixtureShop()
    fetcher = shop.fetcher("https://shop.example", max_consecutive_errors=3)

    with pytest.raises(FetchError):
        fetcher.get("https://shop.example/missing-1")
    with pytest.raises(FetchError):
        fetcher.get("https://shop.example/missing-2")
    with pytest.raises(TooManyErrors):
        fetcher.get("https://shop.example/missing-3")


def test_unreadable_robots_txt_allows_nothing():
    shop = FixtureShop()
    shop.add("https://shop.example/robots.txt", "oops", status=500)
    shop.add("https://shop.example/robots.txt", "oops", status=500)
    fetcher = shop.fetcher("https://shop.example", backoff=())
    with pytest.raises(DisallowedByRobots):
        fetcher.get("https://shop.example/anything")


# ----------------------------------------------------------------------
# Pure helpers
# ----------------------------------------------------------------------


@pytest.mark.parametrize("text,expected", [
    ("Lemondrop 2024 – 200G", ("200g", "g", Decimal("200.000"))),
    ("SLAD PLZENSKÝ 1kg", ("1kg", "kg", Decimal("1000.000"))),
    ("Kvasinky US-05 11,5 g", ("11.5g", "g", Decimal("11.500"))),
    ("Sanitizer 0,5 l", ("0.5l", "l", Decimal("500.000"))),
    ("Korunkové uzávery 100 ks", ("100pcs", "pcs", Decimal("100.000"))),
    ("Manometer 0-10 bar", (None, None, None)),
])
def test_parse_package(text, expected):
    assert parse_package(text) == expected


@pytest.mark.parametrize("value,expected", [
    ("1340", Decimal("1340.00")), ("12,50", Decimal("12.50")),
    ("1.234,50", Decimal("1234.50")), (8.5, Decimal("8.50")), ("", None),
])
def test_to_price(value, expected):
    assert to_price(value) == expected


def test_price_in_text_reads_thousands_and_comma_decimals():
    assert price_in_text("Cena: 1 234,50 €") == Decimal("1234.50")
    assert price_in_text("4,90 €") == Decimal("4.90")
    assert price_in_text("1 340 Ft") == Decimal("1340.00")
    assert price_in_text("no price") is None


@pytest.mark.parametrize("path,name,expected", [
    ("Alapanyagok > Komlók", "Fuggles komló pellet 100g", "hop"),
    ("Alapanyagok > Maláták és pelyhek", "Weyermann Carahell", "fermentable"),
    ("Varenie piva > Chmeľ", "Lemondrop", "hop"),
    ("Meranie", "Manometer 0-10 bar", "equipment"),
    ("Varenie piva > Kvasinky", "Safale US-05", "yeast"),
    ("Pivovarnícke doplnky > Minerálne soli", "Sádra", "misc"),
    ("Sörcsapolás és KEG technika", "Csap", "equipment"),
    ("", "Something odd", "other"),
    # The deepest section decides (trial runs): wort concentrates sit under
    # "Microbreweries and concentrates", hop spiders under "mashing and hop
    # boiling tools", malt mills under "malt crushers and mills".
    ("Varenie piva > Mikropivovary a koncentráty > Mladinové koncentráty",
     "Beerkit MUNTONS Premium Pils", "fermentable"),
    ("Varenie piva > Mikropivovary a koncentráty > Kvasné cukry a iné", "Dextróza 1,5KG", "fermentable"),
    ("Sörfőző gépek és eszközök > Cefrézés és komlóforralás eszközei", "Hop Spider", "equipment"),
    ("Sörfőző gépek és eszközök > Malátaroppantók és malmok", "Fa alaplap", "equipment"),
    ("Varenie piva > Scedzovanie", "Chmeľový filter", "equipment"),
])
def test_map_category(path, name, expected):
    assert map_category(path, name) == expected


# ----------------------------------------------------------------------
# schema.org product pages and the maintenance notice
# ----------------------------------------------------------------------


def test_a_json_ld_product_page_is_read():
    item = parse_product_page(
        fixture_text("example_shop", "product_pale_malt.html"),
        "https://shop.example/malt/example-pale-malt-5kg",
    )
    assert item["name"] == "Example Pale Malt 5 kg"
    assert item["price"] == Decimal("12.90") and item["currency"] == "EUR"
    assert item["in_stock"] is True
    assert item["sku"] == "EX-MALT-5"
    assert item["package_size"] == "5kg"
    assert item["category"] == "fermentable"
    assert item["category_path"] == "Ingredients > Malt"
    assert item["image_url"] == "https://shop.example/img/pale-malt.jpg"


def test_a_microdata_product_page_is_read():
    item = parse_product_page(
        fixture_text("example_shop", "product_citra.html"),
        "https://shop.example/hops/example-citra-pellets-100g",
    )
    assert item["name"] == "Example Citra pellets 100 g"
    assert item["price"] == Decimal("6.40")
    assert item["in_stock"] is False
    assert item["category"] == "hop"
    assert item["category_path"] == "Ingredients > Hops"


def test_a_page_without_product_data_is_not_a_product():
    assert parse_product_page(fixture_text("example_shop", "product_gift_card.html"), "https://shop.example/x") is None


def test_maintenance_notice_needs_a_short_page_that_says_so():
    assert maintenance_notice(fixture_text("example_shop", "maintenance.html")).startswith("We are closed")
    # A real shop page that happens to say "maintenance" is not a notice.
    long_page = "<html><body>" + "<p>Kegs, taps and line maintenance kits.</p>" * 100 + "</body></html>"
    assert maintenance_notice(long_page) is None
    assert maintenance_notice(fixture_text("example_shop", "product_pale_malt.html")) is None
    assert maintenance_notice("") is None


# ----------------------------------------------------------------------
# sitemap_shop: any shop with a sitemap and schema.org product pages
# ----------------------------------------------------------------------


def example_shop() -> FixtureShop:
    shop = FixtureShop()
    for name in ("sitemap.xml", "sitemap-products.xml", "sitemap-pages.xml"):
        shop.add(f"https://shop.example/{name}", fixture_text("example_shop", name), content_type="application/xml")
    shop.add("https://shop.example/malt/example-pale-malt-5kg", fixture_text("example_shop", "product_pale_malt.html"))
    shop.add("https://shop.example/hops/example-citra-pellets-100g", fixture_text("example_shop", "product_citra.html"))
    shop.add("https://shop.example/product/gift-card", fixture_text("example_shop", "product_gift_card.html"))
    return shop


def test_sitemap_shop_reads_the_product_pages_of_the_sitemap_index():
    shop = example_shop()
    scraper = GenericSitemapShopScraper(shop.fetcher("https://shop.example"), "https://shop.example")

    items = list(scraper.iter_products())

    assert [i["name"] for i in items] == ["Example Pale Malt 5 kg", "Example Citra pellets 100 g"]
    assert scraper.complete is True and scraper.errors == []
    # Entries with a picture or a /product/ address are read; the home page
    # and the about page are not requested at all.
    assert "https://shop.example/product/gift-card" in shop.urls()
    assert "https://shop.example/about" not in shop.urls()
    assert "https://shop.example/" not in shop.urls()
    assert scraper.notes == ["3 product pages in the sitemap"]


def test_sitemap_shop_reads_every_page_when_nothing_looks_like_a_product():
    shop = FixtureShop()
    shop.add("https://shop.example/sitemap.xml", (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://shop.example/pale-malt</loc></url>"
        "<url><loc>https://shop.example/about</loc></url></urlset>"
    ), content_type="application/xml")
    shop.add("https://shop.example/pale-malt", fixture_text("example_shop", "product_pale_malt.html"))
    shop.add("https://shop.example/about", fixture_text("example_shop", "product_gift_card.html"))
    scraper = GenericSitemapShopScraper(shop.fetcher("https://shop.example"), "https://shop.example")

    assert [i["name"] for i in scraper.iter_products()] == ["Example Pale Malt 5 kg"]
    assert scraper.complete is True


def test_sitemap_shop_closed_for_maintenance_is_unavailable_not_complete():
    shop = FixtureShop()
    shop.add("https://shop.example/sitemap.xml", "down", status=503)
    shop.add("https://shop.example/", fixture_text("example_shop", "maintenance.html"))
    scraper = GenericSitemapShopScraper(shop.fetcher("https://shop.example", backoff=()), "https://shop.example")

    assert list(scraper.iter_products()) == []
    assert scraper.complete is False
    assert scraper.unavailable.startswith('The shop shows a maintenance page: "We are closed')


def test_sitemap_shop_with_a_broken_sitemap_is_not_complete():
    shop = FixtureShop()
    shop.add("https://shop.example/sitemap.xml", "down", status=500)
    scraper = GenericSitemapShopScraper(shop.fetcher("https://shop.example", backoff=()), "https://shop.example")

    assert list(scraper.iter_products()) == []
    assert scraper.complete is False and scraper.unavailable is None
    assert scraper.errors and scraper.errors[0]["url"] == "https://shop.example/sitemap.xml"


def test_a_slash_in_the_product_name_does_not_split_the_category_path():
    """A trial run: "Manometr 50mm/0-300bar" became two crumbs."""
    name = "Manometr 50mm/0-300bar KL (1/4)"
    html = (
        '<html><body><div itemscope itemtype="https://schema.org/Product">'
        f'<h1 itemprop="name">{name}</h1>'
        f'<meta itemprop="category" content="Úvodní stránka &gt; Tlakování &gt; Manometry &gt; {name}" />'
        '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
        '<meta itemprop="price" content="165" /><meta itemprop="priceCurrency" content="CZK" /></div>'
        '</div></body></html>'
    )
    item = parse_product_page(html, "https://shop.example/manometr", currency="CZK")
    assert item["category_path"] == "Tlakování > Manometry"
    # A path written with slashes is still read.
    html_slashes = html.replace(f"Úvodní stránka &gt; Tlakování &gt; Manometry &gt; {name}", "Tlakování / Manometry")
    slashed = parse_product_page(html_slashes, "https://shop.example/m", currency="CZK")
    assert slashed["category_path"] == "Tlakování > Manometry"
