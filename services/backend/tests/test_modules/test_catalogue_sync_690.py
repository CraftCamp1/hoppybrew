"""A scraped catalogue written into supplier_products (#690).

Re-runs update rather than duplicate (by the shop's id, its SKU or the
product URL, which is how the 249 rows of the old catalogue import are
found), a changed price gets a price-history row, a product no longer
listed is marked gone (never deleted) after a complete run only, and the
pictures are stored locally. The orchestrator runs the built-in
``sitemap_shop`` scraper against ``FixtureShop`` (the made-up shop in
``tests/fixtures/scrapers/example_shop`` and generated pictures); nothing goes
to the network.
"""

from decimal import Decimal

import pytest

import Database.Models.Suppliers as models
from fixture_shop_transport import FixtureShop, fixture_text, jpeg_bytes, png_bytes
from modules import plugins
from modules.supplier_catalogue_service import CatalogueSync, normalize_url
from Services import scraper_orchestrator
from Services.Scrapers.generic_sitemap_scraper import GenericSitemapShopScraper
from Services.Scrapers.polite_fetcher import USER_AGENT
from Services.scraper_orchestrator import ScraperOrchestrator

SHOP = "https://shop.example"
MALT = f"{SHOP}/malt/example-pale-malt-5kg"
CITRA = f"{SHOP}/hops/example-citra-pellets-100g"


def _supplier(db, name="Example Homebrew Shop", url=SHOP, currency="EUR"):
    supplier = models.ScrapingSupplier(name=name, website_url=url, country_code="SK", currency=currency)
    db.add(supplier)
    db.commit()
    return supplier


def _config(db, supplier, scraper_type="sitemap_shop", base_url=SHOP, **kwargs):
    config = models.ScraperConfiguration(
        supplier_id=supplier.id, scraper_type=scraper_type, base_url=base_url,
        selectors={}, rate_limit_seconds=2, is_active=True, **kwargs,
    )
    db.add(config)
    db.commit()
    return config


def _item(**overrides):
    item = {
        "name": "Citra pelety 100g", "url": "https://shop.example/citra/", "external_id": "501",
        "sku": None, "category": "hop", "category_path": "Suroviny > Chmeľ",
        "price": Decimal("7.90"), "currency": "EUR", "package_size": "100g",
        "package_unit": "g", "package_size_value": Decimal("100"), "in_stock": True,
        "availability": "Skladom", "image_url": "https://shop.example/citra.jpg",
        "description": "Tropical", "manufacturer": None, "extra": {},
    }
    item.update(overrides)
    return item


def _history(db, product):
    return (
        db.query(models.ProductPriceHistory)
        .filter_by(product_id=product.id)
        .order_by(models.ProductPriceHistory.id)
        .all()
    )


def _gone_count(db):
    return db.query(models.SupplierProduct).filter(models.SupplierProduct.disappeared_at.isnot(None)).count()


# ----------------------------------------------------------------------
# CatalogueSync
# ----------------------------------------------------------------------


def test_normalize_url_ignores_scheme_www_query_and_trailing_slash():
    expected = normalize_url("http://shop.example/pale-malt")
    assert normalize_url("https://www.Shop.example/pale-malt/?utm=x") == expected


def test_first_run_creates_products_with_their_first_price(db_session):
    supplier = _supplier(db_session)
    sync = CatalogueSync(db_session, supplier.id)
    assert sync.upsert(_item()) == "created"
    sync.flush()

    product = db_session.query(models.SupplierProduct).one()
    assert product.external_product_id == "501"
    assert product.category == "hop"
    assert product.product_data["shop_category_path"] == "Suroviny > Chmeľ"
    assert product.product_data["availability_text"] == "Skladom"
    assert product.price_per_unit == Decimal("0.07900000")
    assert [h.price for h in _history(db_session, product)] == [Decimal("7.90")]
    assert _history(db_session, product)[0].source == "scraper"


def test_a_malts_colour_is_stored_and_kept_when_the_shop_stops_saying_it(db_session):
    supplier = _supplier(db_session)
    malt = dict(name="Pale malt", url="https://shop.example/pale", external_id="77", category="malt")
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item(**malt, ebc_color="5-7"))
    sync.flush()
    product = db_session.query(models.SupplierProduct).one()
    assert product.ebc_color == "5-7"

    assert CatalogueSync(db_session, supplier.id).upsert(_item(**malt)) == "unchanged"
    assert product.ebc_color == "5-7"
    assert CatalogueSync(db_session, supplier.id).upsert(_item(**malt, ebc_color="6-8")) == "updated"
    assert product.ebc_color == "6-8"


def test_rerun_updates_without_duplicates_and_records_only_price_changes(db_session):
    supplier = _supplier(db_session)
    first = CatalogueSync(db_session, supplier.id)
    first.upsert(_item())
    first.upsert(_item(name="Mosaic", url="https://shop.example/mosaic", external_id="502"))
    first.flush()

    second = CatalogueSync(db_session, supplier.id)
    assert second.upsert(_item(price=Decimal("8.40"), in_stock=False)) == "updated"
    assert second.upsert(_item(name="Mosaic", url="https://shop.example/mosaic", external_id="502")) == "unchanged"
    second.flush()

    assert db_session.query(models.SupplierProduct).count() == 2
    citra = db_session.query(models.SupplierProduct).filter_by(external_product_id="501").one()
    assert citra.price == Decimal("8.40") and citra.in_stock is False
    assert [h.price for h in _history(db_session, citra)] == [Decimal("7.90"), Decimal("8.40")]
    mosaic = db_session.query(models.SupplierProduct).filter_by(external_product_id="502").one()
    assert len(_history(db_session, mosaic)) == 1
    assert second.price_changes == 1


def test_rows_from_the_old_import_are_found_by_url_or_sku(db_session):
    """The 249 pending rows: no external id (found by URL) or the shop's SKU
    as external id (found by SKU). Both are updated in place and given the
    scraper's id; nothing is duplicated, the match status is kept."""
    supplier = _supplier(db_session)
    by_url = models.SupplierProduct(
        supplier_id=supplier.id, product_url="https://www.shop.example/citra",
        name="CITRA PELETY", price=Decimal("7.50"), product_data={}, match_status="pending",
    )
    by_sku = models.SupplierProduct(
        supplier_id=supplier.id, product_url="https://shop.example/old-mosaic-url",
        external_product_id="MOS-100", name="Mosaic", product_data=None, match_status="matched",
    )
    db_session.add_all([by_url, by_sku])
    db_session.commit()

    sync = CatalogueSync(db_session, supplier.id)
    assert sync.upsert(_item()) == "updated"
    mosaic = _item(name="Mosaic 100g", url="https://shop.example/mosaic", external_id="502", sku="MOS-100")
    assert sync.upsert(mosaic) == "updated"
    sync.flush()

    rows = db_session.query(models.SupplierProduct).order_by(models.SupplierProduct.id).all()
    assert [(r.id, r.external_product_id) for r in rows] == [(by_url.id, "501"), (by_sku.id, "502")]
    assert rows[0].name == "Citra pelety 100g" and rows[0].price == Decimal("7.90")
    assert rows[1].product_url == "https://shop.example/mosaic"
    assert rows[1].match_status == "matched"
    assert rows[1].product_data["sku"] == "MOS-100"


def test_a_reviewed_product_keeps_its_category(db_session):
    supplier = _supplier(db_session)
    db_session.add(models.SupplierProduct(
        supplier_id=supplier.id, product_url="https://shop.example/citra/", external_product_id="501",
        name="Citra", category="misc", manually_reviewed=True, product_data={},
    ))
    db_session.commit()
    sync = CatalogueSync(db_session, supplier.id)
    sync.upsert(_item())
    sync.flush()
    assert db_session.query(models.SupplierProduct).one().category == "misc"


def test_gone_products_are_marked_not_deleted_and_come_back(db_session):
    supplier = _supplier(db_session)
    first = CatalogueSync(db_session, supplier.id)
    for n in range(4):
        first.upsert(_item(name=f"P{n}", url=f"https://shop.example/p{n}", external_id=str(n)))
    first.flush()

    second = CatalogueSync(db_session, supplier.id)
    for n in range(3):
        second.upsert(_item(name=f"P{n}", url=f"https://shop.example/p{n}", external_id=str(n)))
    assert second.mark_disappeared() == 1

    gone = db_session.query(models.SupplierProduct).filter_by(external_product_id="3").one()
    assert gone.disappeared_at is not None and gone.in_stock is False
    assert db_session.query(models.SupplierProduct).count() == 4

    third = CatalogueSync(db_session, supplier.id)
    third.upsert(_item(name="P3", url="https://shop.example/p3", external_id="3", in_stock=None))
    third.flush()
    db_session.refresh(gone)
    assert gone.disappeared_at is None and gone.in_stock is True


def test_a_run_that_saw_too_little_marks_nothing_gone(db_session):
    supplier = _supplier(db_session)
    first = CatalogueSync(db_session, supplier.id)
    for n in range(10):
        first.upsert(_item(name=f"P{n}", url=f"https://shop.example/p{n}", external_id=str(n)))
    first.flush()

    second = CatalogueSync(db_session, supplier.id)
    second.upsert(_item(name="P0", url="https://shop.example/p0", external_id="0"))
    assert second.mark_disappeared() == 0
    assert _gone_count(db_session) == 0


def test_unsure_urls_are_not_marked_gone(db_session):
    supplier = _supplier(db_session)
    first = CatalogueSync(db_session, supplier.id)
    for n in range(3):
        first.upsert(_item(name=f"P{n}", url=f"https://shop.example/p{n}", external_id=str(n)))
    first.flush()
    second = CatalogueSync(db_session, supplier.id)
    for n in range(2):
        second.upsert(_item(name=f"P{n}", url=f"https://shop.example/p{n}", external_id=str(n)))
    assert second.mark_disappeared(unsure_urls=["https://shop.example/p2"]) == 0


# ----------------------------------------------------------------------
# The orchestrator, end to end on fixtures
# ----------------------------------------------------------------------


def _example_shop(*, citra=True, malt_price=None, images=True):
    """The made-up shop: a sitemap index, two product pages with pictures and
    a gift-card page without product data. ``citra=False`` drops the hop
    from the sitemap; ``malt_price`` changes the malt's price."""
    shop = FixtureShop()
    products = fixture_text("example_shop", "sitemap-products.xml")
    if not citra:
        start = products.index("  <url>\n    <loc>https://shop.example/hops/")
        products = products[:start] + products[products.index("</url>", start) + len("</url>\n"):]
    shop.add(f"{SHOP}/sitemap.xml", fixture_text("example_shop", "sitemap.xml"), content_type="application/xml")
    shop.add(f"{SHOP}/sitemap-products.xml", products, content_type="application/xml")
    pages = fixture_text("example_shop", "sitemap-pages.xml")
    shop.add(f"{SHOP}/sitemap-pages.xml", pages, content_type="application/xml")
    malt = fixture_text("example_shop", "product_pale_malt.html")
    if malt_price:
        malt = malt.replace('"price": "12.90"', f'"price": "{malt_price}"')
    shop.add(MALT, malt)
    shop.add(CITRA, fixture_text("example_shop", "product_citra.html"))
    shop.add(f"{SHOP}/product/gift-card", fixture_text("example_shop", "product_gift_card.html"))
    if images:
        shop.add(f"{SHOP}/img/pale-malt.jpg", jpeg_bytes(color=(40, 100, 100)), content_type="image/jpeg")
        shop.add(f"{SHOP}/img/citra.jpg", jpeg_bytes(color=(80, 100, 100)), content_type="image/jpeg")
    return shop


class _OnePerPage(GenericSitemapShopScraper):
    page_size = 1


@pytest.fixture
def one_per_page(monkeypatch):
    """``max_pages=1`` reads one product (``max_pages * page_size``)."""
    registry = plugins.load_plugins(plugins_dir=None)
    staging = plugins.PluginRegistry(source="test")
    staging.add_scraper(_OnePerPage, name="sitemap_shop")
    registry._merge(staging)
    monkeypatch.setattr(plugins, "_REGISTRY", registry)


def _orchestrator(db, shop, tmp_path):
    return ScraperOrchestrator(
        db,
        fetcher_factory=lambda base_url, delay: shop.fetcher(base_url, delay),
        upload_dir=tmp_path,
    )


def test_scrape_supplier_writes_products_log_and_pictures(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    shop = _example_shop()

    result = _orchestrator(db_session, shop, tmp_path).scrape_supplier(supplier.id)

    assert result["success"] and result["complete"], result
    assert result["products_found"] == 2 and result["products_created"] == 2
    assert result["images_stored"] == 2
    log = db_session.query(models.ScraperLog).one()
    assert log.status == "success" and log.products_created == 2
    assert "images: 2 stored" in log.log_message.lower()
    products = db_session.query(models.SupplierProduct).all()
    for product in products:
        assert product.image_local_path.startswith(f"products/{supplier.id}/")
        stored = tmp_path / product.image_local_path
        assert stored.read_bytes()[8:12] == b"WEBP"
        assert product.product_data["image_source_url"] == product.image_url
    # Every request carried the bot's own name and waited its turn.
    assert {r["headers"]["User-Agent"] for r in shop.requests} == {USER_AGENT}


def test_rerun_downloads_no_picture_again_and_marks_the_dropped_product(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    _orchestrator(db_session, _example_shop(), tmp_path).scrape_supplier(supplier.id)

    # The shop drops the hop and raises the malt's price.
    second_shop = _example_shop(citra=False, malt_price="13.50")
    result = _orchestrator(db_session, second_shop, tmp_path).scrape_supplier(supplier.id)

    assert result["products_updated"] == 1 and result["products_unchanged"] == 0
    assert result["products_disappeared"] == 1
    assert result["images_stored"] == 0
    assert not any("/img/" in u for u in second_shop.urls())
    gone = db_session.query(models.SupplierProduct).filter(models.SupplierProduct.disappeared_at.isnot(None)).one()
    assert gone.name == "Example Citra pellets 100 g" and gone.in_stock is False
    malt = db_session.query(models.SupplierProduct).filter_by(product_url=MALT).one()
    assert malt.price == Decimal("13.50")
    assert [h.price for h in _history(db_session, malt)] == [Decimal("12.90"), Decimal("13.50")]


def test_a_quick_scrape_marks_nothing_gone(db_session, tmp_path, one_per_page):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    _orchestrator(db_session, _example_shop(), tmp_path).scrape_supplier(supplier.id)

    result = _orchestrator(db_session, _example_shop(), tmp_path).scrape_supplier(supplier.id, max_pages=1)

    assert not result["complete"]
    assert result["products_found"] == 1
    assert result["products_disappeared"] == 0
    assert _gone_count(db_session) == 0


def test_a_broken_shop_fails_the_run_and_marks_nothing(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    db_session.add(models.SupplierProduct(
        supplier_id=supplier.id, product_url=MALT, name="Malt", product_data={},
    ))
    db_session.commit()
    shop = FixtureShop()
    shop.add(f"{SHOP}/sitemap.xml", "broken", status=500)

    result = ScraperOrchestrator(
        db_session,
        fetcher_factory=lambda base_url, delay: shop.fetcher(base_url, delay, backoff=()),
        upload_dir=tmp_path,
    ).scrape_supplier(supplier.id)

    assert result["status"] == "failed"
    log = db_session.query(models.ScraperLog).one()
    assert log.status == "failed" and log.errors
    product = db_session.query(models.SupplierProduct).one()
    assert product.disappeared_at is None


def test_a_shop_on_a_maintenance_page_is_unavailable_and_marks_nothing(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    db_session.add(models.SupplierProduct(
        supplier_id=supplier.id, product_url=MALT, name="Malt", product_data={},
    ))
    db_session.commit()
    shop = FixtureShop()
    shop.add(f"{SHOP}/sitemap.xml", "down", status=503)
    shop.add(f"{SHOP}/", fixture_text("example_shop", "maintenance.html"))

    result = ScraperOrchestrator(
        db_session,
        fetcher_factory=lambda base_url, delay: shop.fetcher(base_url, delay, backoff=()),
        upload_dir=tmp_path,
    ).scrape_supplier(supplier.id)

    assert result["status"] == "unavailable" and not result["success"]
    log = db_session.query(models.ScraperLog).one()
    assert log.status == "unavailable"
    assert log.log_message.startswith('Shop unavailable. The shop shows a maintenance page: "We are closed')
    assert "Nothing was changed" in log.log_message and "Images" not in log.log_message
    assert db_session.query(models.SupplierProduct).one().disappeared_at is None
    db_session.refresh(supplier)
    assert supplier.last_scraped_at is None


def test_a_second_scrape_of_the_same_supplier_is_refused_while_one_runs(db_session, tmp_path):
    supplier = _supplier(db_session)
    scraper_orchestrator._claim(supplier.id)
    try:
        result = ScraperOrchestrator(db_session, upload_dir=tmp_path).scrape_supplier(supplier.id)
    finally:
        scraper_orchestrator._release(supplier.id)
    assert result["success"] is False and "already running" in result["error"]
    assert db_session.query(models.ScraperLog).count() == 0


def test_a_running_log_left_by_a_stopped_app_is_marked_interrupted(db_session, tmp_path):
    from Database.timestamps import utc_now

    supplier = _supplier(db_session)
    _config(db_session, supplier)
    db_session.add(models.ScraperLog(supplier_id=supplier.id, started_at=utc_now(), status="running"))
    db_session.commit()

    _orchestrator(db_session, _example_shop(), tmp_path).scrape_supplier(supplier.id)

    statuses = sorted(log.status for log in db_session.query(models.ScraperLog).all())
    assert statuses == ["interrupted", "success"]


def test_scrape_all_skips_suppliers_without_a_configuration(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    _supplier(db_session, name="No config", url="https://nothing.example")

    results = _orchestrator(db_session, _example_shop(), tmp_path).scrape_all_active_suppliers()

    assert [r["supplier_name"] for r in results] == ["Example Homebrew Shop"]
    assert db_session.query(models.ScraperLog).count() == 1


def test_a_scraper_type_nobody_provides_fails_the_run_and_says_why(db_session, tmp_path):
    """A configuration whose type is not installed: the four older page
    scrapers were removed, and a plugin that is not
    mounted any more leaves its types behind in the database."""
    supplier = _supplier(db_session, name="Old shop", url="https://old.example")
    _config(db_session, supplier, scraper_type="retired_shop", base_url="https://old.example")
    db_session.add(models.SupplierProduct(
        supplier_id=supplier.id, product_url="https://old.example/other", name="Other", product_data={},
    ))
    db_session.commit()

    result = ScraperOrchestrator(db_session, upload_dir=tmp_path).scrape_supplier(supplier.id, max_pages=1)

    assert result["success"] is False
    assert "Unknown scraper type 'retired_shop'" in result["error"]
    assert "installed plugin" in result["error"]
    assert db_session.query(models.ScraperLog).one().status == "failed"
    other = db_session.query(models.SupplierProduct).filter_by(name="Other").one()
    assert other.disappeared_at is None


# ----------------------------------------------------------------------
# Pictures
# ----------------------------------------------------------------------


def test_pictures_are_checked_shrunk_and_stored_once(db_session, tmp_path):
    from modules.product_image_store import MAX_EDGE_PX, store_missing_images

    supplier = _supplier(db_session)
    big = png_bytes(size=(2400, 1200))
    rows = [
        models.SupplierProduct(supplier_id=supplier.id, product_url=f"https://shop.example/{n}", name=f"P{n}",
                               image_url=url, product_data={})
        for n, url in enumerate([
            "https://shop.example/big.png", "https://shop.example/same.png",
            "https://shop.example/page.html", "https://shop.example/fake.jpg",
            "https://shop.example/huge.jpg",
        ])
    ]
    db_session.add_all(rows)
    db_session.commit()
    shop = FixtureShop()
    shop.add("https://shop.example/big.png", big, content_type="image/png")
    shop.add("https://shop.example/same.png", big, content_type="image/png")
    shop.add("https://shop.example/page.html", "<html>not a picture</html>", content_type="text/html")
    shop.add("https://shop.example/fake.jpg", b"<?php echo 1; ?>" * 10, content_type="image/jpeg")
    shop.add("https://shop.example/huge.jpg", b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 1), content_type="image/jpeg")
    fetcher = shop.fetcher("https://shop.example", max_consecutive_errors=10)

    stats = store_missing_images(db_session, supplier.id, lambda u: fetcher.get(u, stream=True), tmp_path)

    assert (stats.stored, stats.reused, stats.failed) == (1, 1, 3)
    reasons = " ".join(e["error"] for e in stats.errors)
    assert "Content-Type text/html" in reasons
    assert "not a JPEG, PNG, GIF or WebP" in reasons
    assert "larger than" in reasons
    first, second = (db_session.get(models.SupplierProduct, r.id) for r in rows[:2])
    assert first.image_local_path == second.image_local_path
    from PIL import Image

    with Image.open(tmp_path / first.image_local_path) as stored:
        assert stored.format == "WEBP" and max(stored.size) == MAX_EDGE_PX

    # Again: nothing is downloaded for the two stored pictures.
    before = len(shop.requests)
    stats = store_missing_images(db_session, supplier.id, lambda u: fetcher.get(u, stream=True), tmp_path)
    asked_again = [r["url"] for r in shop.requests[before:]]
    assert "https://shop.example/big.png" not in asked_again
    assert stats.skipped == 2


def test_a_changed_picture_url_is_downloaded_again(db_session, tmp_path):
    from modules.product_image_store import store_missing_images

    supplier = _supplier(db_session)
    product = models.SupplierProduct(supplier_id=supplier.id, product_url="https://shop.example/1", name="P",
                                     image_url="https://shop.example/a.jpg", product_data={})
    db_session.add(product)
    db_session.commit()
    shop = FixtureShop()
    shop.add("https://shop.example/a.jpg", jpeg_bytes(color=(1, 2, 3)), content_type="image/jpeg")
    shop.add("https://shop.example/b.jpg", jpeg_bytes(color=(200, 2, 3)), content_type="image/jpeg")
    fetcher = shop.fetcher("https://shop.example")
    store_missing_images(db_session, supplier.id, lambda u: fetcher.get(u, stream=True), tmp_path)
    first_path = product.image_local_path

    product.image_url = "https://shop.example/b.jpg"
    db_session.commit()
    stats = store_missing_images(db_session, supplier.id, lambda u: fetcher.get(u, stream=True), tmp_path)

    assert stats.stored == 1
    assert product.image_local_path != first_path
    assert product.product_data["image_source_url"] == "https://shop.example/b.jpg"


def test_a_picture_shared_by_several_products_is_fetched_once(db_session, tmp_path):
    """A shop's placeholder picture was once fetched once per product."""
    from modules.product_image_store import store_missing_images

    supplier = _supplier(db_session)
    urls = ["https://shop.example/same.jpg"] * 3 + ["https://shop.example/img/p/default.jpg"] * 3
    rows = [
        models.SupplierProduct(supplier_id=supplier.id, product_url=f"https://shop.example/{n}", name=f"P{n}",
                               image_url=url, product_data={})
        for n, url in enumerate(urls)
    ]
    db_session.add_all(rows)
    db_session.commit()
    shop = FixtureShop()
    shop.add("https://shop.example/same.jpg", jpeg_bytes(color=(9, 9, 9)), content_type="image/jpeg")
    fetcher = shop.fetcher("https://shop.example")

    stats = store_missing_images(db_session, supplier.id, lambda u: fetcher.get(u, stream=True), tmp_path)

    asked = [r["url"] for r in shop.requests if not r["url"].endswith("robots.txt")]
    assert sorted(asked) == ["https://shop.example/img/p/default.jpg", "https://shop.example/same.jpg"]
    assert (stats.stored, stats.reused, stats.failed) == (1, 2, 3)
    assert len(stats.errors) == 1
    assert len({db_session.get(models.SupplierProduct, r.id).image_local_path for r in rows[:3]}) == 1


def test_a_missing_picture_does_not_make_the_run_partial(db_session, tmp_path):
    supplier = _supplier(db_session)
    _config(db_session, supplier)
    shop = _example_shop(images=False)

    result = _orchestrator(db_session, shop, tmp_path).scrape_supplier(supplier.id)

    assert result["status"] == "success" and result["images_failed"] == 2
    log = db_session.query(models.ScraperLog).one()
    assert log.status == "success"
    assert any("image" in e["error"] for e in log.errors)
