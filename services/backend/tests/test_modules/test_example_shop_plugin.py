"""The example plugin in ``examples/plugins/example_shop``, loaded the way an
install loads one (``HOPPYBREW_PLUGINS_DIR``): its scraper appears with its
host, its seed creates the supplier with that scraper's configuration, and a
scrape of the made-up shop's fixture pages writes its products.

And the contract that keeps the public app generic: with no plugin, the one
scraper type is ``sitemap_shop``, for no shop in particular.
"""

import sys
from pathlib import Path

import pytest

import Database.Models.Suppliers as models
from fixture_shop_transport import FixtureShop, fixture_text
from modules import plugins
from Services.scraper_orchestrator import ScraperOrchestrator

EXAMPLES = Path(__file__).resolve().parents[4] / "examples" / "plugins"


@pytest.fixture
def registry(monkeypatch):
    path_before = list(sys.path)
    modules_before = set(sys.modules)
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    registry = plugins.load_plugins(plugins_dir=EXAMPLES)
    monkeypatch.setattr(plugins, "_REGISTRY", registry)
    yield registry
    sys.path[:] = path_before
    for name in set(sys.modules) - modules_before:
        if name.startswith("example_shop"):
            del sys.modules[name]


def test_the_public_app_registers_no_shop_hosts(monkeypatch):
    monkeypatch.setattr(plugins, "_entry_points", lambda: [])
    registry = plugins.load_plugins(plugins_dir=None)
    assert [(t.name, t.hosts) for t in registry.scraper_types()] == [("sitemap_shop", ())]


def test_the_example_plugin_loads_with_its_scraper_and_seed(registry):
    assert [p.name for p in registry.loaded] == ["example_shop"] and registry.failed == []
    shop = registry.scraper_type("example_shop")
    assert (shop.label, shop.hosts, shop.source) == ("Example Homebrew Shop", ("shop.example",), "example_shop")
    assert shop.default_config == {"base_url": "https://shop.example", "rate_limit_seconds": 5}
    assert registry.scraper_for_url("https://www.shop.example/anything").name == "example_shop"
    assert registry.seed("example_shop").source == "example_shop"


def test_its_seed_adds_the_supplier_with_its_scraper_configuration(registry, db_session):
    result = registry.seed("example_shop").fn(db_session)
    again = registry.seed("example_shop").fn(db_session)

    assert result["created"] == ["Example Homebrew Shop"] and again["created"] == []
    config = db_session.query(models.ScraperConfiguration).one()
    assert config.scraper_type == "example_shop"
    assert (config.base_url, config.rate_limit_seconds) == ("https://shop.example", 5)


def test_a_scrape_of_the_example_shop_writes_its_products(registry, db_session, tmp_path):
    registry.seed("example_shop").fn(db_session)
    supplier = db_session.query(models.ScrapingSupplier).one()
    shop = FixtureShop()
    for name in ("sitemap.xml", "sitemap-products.xml", "sitemap-pages.xml"):
        shop.add(f"https://shop.example/{name}", fixture_text("example_shop", name), content_type="application/xml")
    shop.add("https://shop.example/malt/example-pale-malt-5kg", fixture_text("example_shop", "product_pale_malt.html"))
    shop.add("https://shop.example/hops/example-citra-pellets-100g", fixture_text("example_shop", "product_citra.html"))
    shop.add("https://shop.example/product/gift-card", fixture_text("example_shop", "product_gift_card.html"))

    result = ScraperOrchestrator(
        db_session,
        fetcher_factory=lambda base_url, delay: shop.fetcher(base_url, delay),
        upload_dir=tmp_path,
    ).scrape_supplier(supplier.id, download_images=False)

    assert result["success"] and result["products_created"] == 2, result
    names = sorted(p.name for p in db_session.query(models.SupplierProduct).all())
    assert names == ["Example Citra pellets 100 g", "Example Pale Malt 5 kg"]
    # The shop's pace is the floor: 5 s between requests.
    assert shop.sleeps and min(shop.sleeps) >= 5
