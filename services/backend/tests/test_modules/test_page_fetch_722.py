"""A product page fetched on request goes through the polite fetcher (#722).

"Refresh details", "Add from URL" and "Refresh missing images" used to call
``safe_get`` with their own ``HoppyBrew/1.0`` User-Agent. They now use
``page_fetch.polite_page_get``: the shared User-Agent, the shop's robots.txt
and the shop's delay, kept across calls. Every response comes from
``FixtureShop``; no test makes a live request or waits. The shop's delay
comes from the scraper registered for its host: here a made-up plugin
scraper for slow.example with a 15 s delay.
"""

from decimal import Decimal

import pytest

import Database.Models.Suppliers as models
from fixture_shop_transport import FixtureShop
from modules import plugins
from Services.Scrapers.catalogue_base import CatalogueScraper
from Services.Scrapers import page_fetch
from Services.Scrapers.polite_fetcher import USER_AGENT, DisallowedByRobots
from utils.safe_fetch import BlockedURLError

PAGE = """<html><head>
<meta property="og:title" content="Chmeľ Saaz pelety 100 g">
<meta property="og:image" content="https://www.slow.example/files/produkty/saaz-800.jpg">
<meta name="description" content="Aromatický český chmeľ v peletách, balenie 100 g, na varenie piva doma.">
</head><body><h1>Chmeľ Saaz pelety 100 g</h1></body></html>"""

SLOW_ROBOTS = "User-agent: *\nCrawl-delay: 15\nDisallow: /admin/\nDisallow: /erp/\n"


class _SlowShop(CatalogueScraper):
    scraper_type = "slow_shop"
    display_name = "Slow Shop"
    default_base_url = "https://www.slow.example"
    default_delay_seconds = 15


@pytest.fixture(autouse=True)
def _slow_shop_registered(monkeypatch):
    registry = plugins.load_plugins(plugins_dir=None)
    staging = plugins.PluginRegistry(source="test")
    staging.add_scraper(_SlowShop, hosts=["slow.example"])
    registry._merge(staging)
    monkeypatch.setattr(plugins, "_REGISTRY", registry)


@pytest.fixture
def shops(monkeypatch):
    """Route every shop's fetcher to one ``FixtureShop`` per host."""
    by_origin = {}
    created = []

    def factory(origin, delay):
        shop = by_origin[origin]
        fetcher = shop.fetcher(origin, delay, backoff=(), max_consecutive_errors=10**9)
        created.append((origin, delay))
        return fetcher

    # The fixture hosts are not resolved: no DNS from the tests.
    monkeypatch.setattr(page_fetch, "_validate_url", lambda url: None)
    page_fetch.reset(factory=factory)
    yield by_origin, created
    page_fetch.reset()


def test_sends_the_shared_user_agent_not_the_callers(shops):
    by_origin, _ = shops
    shop = by_origin["https://www.slow.example"] = FixtureShop(robots=SLOW_ROBOTS)
    shop.add("https://www.slow.example/p/1001/chmel-saaz", PAGE)

    response = page_fetch.polite_page_get(
        "https://www.slow.example/p/1001/chmel-saaz", timeout=12,
        headers={"User-Agent": "HoppyBrew/1.0 (+https://github.com/hoppybrew/hoppybrew)", "Accept": "text/html"},
    )

    assert response.status_code == 200 and "Saaz" in response.text
    assert {r["headers"]["User-Agent"] for r in shop.requests} == {USER_AGENT}
    assert shop.requests[-1]["headers"]["Accept"] == "text/html"


def test_keeps_the_shops_delay_and_robots_across_calls(shops):
    by_origin, created = shops
    shop = by_origin["https://www.slow.example"] = FixtureShop(robots=SLOW_ROBOTS)
    shop.add("https://www.slow.example/p/1", PAGE)
    shop.add("https://www.slow.example/p/2", PAGE)

    page_fetch.polite_page_get("https://www.slow.example/p/1")
    page_fetch.polite_page_get("https://www.slow.example/p/2")

    # robots.txt read once; the shop's scraper delay and Crawl-delay are 15 s.
    assert shop.urls() == [
        "https://www.slow.example/robots.txt",
        "https://www.slow.example/p/1",
        "https://www.slow.example/p/2",
    ]
    assert created == [("https://www.slow.example", 15.0)]
    assert shop.sleeps and min(shop.sleeps) >= 15


def test_a_shop_without_a_scraper_gets_the_default_delay(shops):
    by_origin, created = shops
    shop = by_origin["https://shop.example"] = FixtureShop()
    shop.add("https://shop.example/hop-sock", PAGE)

    page_fetch.polite_page_get("https://shop.example/hop-sock")

    assert created == [("https://shop.example", page_fetch.DEFAULT_DELAY_SECONDS)]


def test_a_page_robots_txt_disallows_is_never_requested(shops):
    by_origin, _ = shops
    shop = by_origin["https://www.slow.example"] = FixtureShop(robots=SLOW_ROBOTS)

    with pytest.raises(DisallowedByRobots):
        page_fetch.polite_page_get("https://www.slow.example/admin/p/1")
    assert shop.urls() == ["https://www.slow.example/robots.txt"]


def test_an_http_error_comes_back_as_its_status_without_retries(shops):
    by_origin, _ = shops
    shop = by_origin["https://www.other.example"] = FixtureShop()
    shop.add("https://www.other.example/busy", "busy", status=503)

    assert page_fetch.polite_page_get("https://www.other.example/gone").status_code == 404
    assert page_fetch.polite_page_get("https://www.other.example/busy").status_code == 503
    assert shop.urls().count("https://www.other.example/busy") == 1


def test_a_private_address_is_still_refused_by_the_egress_guard():
    page_fetch.reset()
    with pytest.raises(BlockedURLError):
        page_fetch.polite_page_get("http://127.0.0.1/admin")


def _product(db, url, name="Chmeľ Saaz pelety 100 g"):
    supplier = models.ScrapingSupplier(
        name="Slow Shop", website_url="https://www.slow.example", country_code="SK", currency="EUR",
    )
    db.add(supplier)
    db.commit()
    product = models.SupplierProduct(
        supplier_id=supplier.id, product_url=url, name=name, price=Decimal("4.90"), product_data={},
    )
    db.add(product)
    db.commit()
    return product


def test_refresh_details_endpoint_fetches_politely(client, db_session, shops):
    by_origin, _ = shops
    shop = by_origin["https://www.slow.example"] = FixtureShop(robots=SLOW_ROBOTS)
    shop.add("https://www.slow.example/p/1001/chmel-saaz", PAGE)
    product = _product(db_session, "https://www.slow.example/p/1001/chmel-saaz")

    response = client.post(f"/supplier-products/{product.id}/refresh-details")

    assert response.status_code == 200, response.text
    assert response.json()["image_url"] == "https://www.slow.example/files/produkty/saaz-800.jpg"
    assert {r["headers"]["User-Agent"] for r in shop.requests} == {USER_AGENT}
    assert shop.urls()[0] == "https://www.slow.example/robots.txt"


def test_refresh_details_on_a_page_robots_txt_disallows_is_a_502(client, db_session, shops):
    by_origin, _ = shops
    shop = by_origin["https://www.slow.example"] = FixtureShop(robots="User-agent: *\nDisallow: /p/\n")
    product = _product(db_session, "https://www.slow.example/p/1001/chmel-saaz")

    response = client.post(f"/supplier-products/{product.id}/refresh-details")

    assert response.status_code == 502
    assert response.json()["detail"] == "The shop's robots.txt does not allow fetching this page"
    assert shop.urls() == ["https://www.slow.example/robots.txt"]
