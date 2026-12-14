"""Stored product pictures and the Load Images button (#706).

* Deleting a product or a supplier removes its stored picture files under
  ``<UPLOAD_DIR>/products/<supplier_id>/``. Only there: a stored path that
  points elsewhere (``..``, an absolute path, a symlink out) removes nothing,
  and a file another product still shows is kept.
* The Load Images button (``POST /supplier-products/refresh-missing-images``)
  goes through the scrape's polite fetcher -- its User-Agent, robots.txt and
  delay -- and stores the picture through ``product_image_store``, like the
  scrape does. It used its own User-Agent and kept only the shop's URL.
"""

from pathlib import Path

import pytest

import api.endpoints.supplier_products as sp_module
import Database.Models.Suppliers as models
from fixture_shop_transport import FixtureShop, jpeg_bytes, png_bytes
from modules.product_image_store import store_image_bytes
from Services import scraper_orchestrator
from Services.Scrapers.polite_fetcher import USER_AGENT


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    from config import settings

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(uploads))
    return uploads


def _supplier(db, name="Shop", url="https://shop.example"):
    supplier = models.ScrapingSupplier(name=name, website_url=url, country_code="SK", currency="EUR")
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier, name, image_local_path=None, image_url="https://shop.example/p.jpg"):
    product = models.SupplierProduct(
        supplier_id=supplier.id, product_url=f"https://shop.example/{name}", name=name,
        image_url=image_url, image_local_path=image_local_path, product_data={},
    )
    db.add(product)
    db.commit()
    return product


def _stored(upload_dir, supplier, color):
    relative, _, _ = store_image_bytes(Path(upload_dir), supplier.id, jpeg_bytes(color=color))
    return relative


def _outside_files(upload_dir):
    """Files a careless delete could reach: next to uploads, and in another
    uploads folder."""
    secret = upload_dir.parent / "secret.webp"
    secret.write_text("not for you")
    attachment = upload_dir / "orders" / "1" / "invoice.webp"
    attachment.parent.mkdir(parents=True)
    attachment.write_text("an order attachment")
    return [secret, attachment]


# ----------------------------------------------------------------------
# Deleting a product
# ----------------------------------------------------------------------


def test_deleting_a_product_removes_its_picture(client, db_session, upload_dir):
    shop = _supplier(db_session)
    relative = _stored(upload_dir, shop, (1, 2, 3))
    product = _product(db_session, shop, "p", relative)

    assert client.delete(f"/supplier-products/{product.id}").status_code == 204

    assert not (upload_dir / relative).exists()


def test_a_picture_another_product_shows_is_kept_until_the_last_goes(client, db_session, upload_dir):
    shop = _supplier(db_session)
    relative = _stored(upload_dir, shop, (1, 2, 3))
    first = _product(db_session, shop, "1kg", relative)
    second = _product(db_session, shop, "5kg", relative)

    client.delete(f"/supplier-products/{first.id}")
    assert (upload_dir / relative).is_file()

    client.delete(f"/supplier-products/{second.id}")
    assert not (upload_dir / relative).exists()


def test_a_refused_delete_keeps_the_picture(client, db_session, upload_dir):
    shop = _supplier(db_session)
    relative = _stored(upload_dir, shop, (1, 2, 3))
    product = _product(db_session, shop, "p", relative)
    db_session.add(models.ProductPriceHistory(product_id=product.id, price=5, currency="EUR"))
    db_session.commit()

    assert client.delete(f"/supplier-products/{product.id}").status_code == 409

    assert (upload_dir / relative).is_file()


@pytest.mark.parametrize("stored_path", [
    "../secret.webp",
    "products/../../secret.webp",
    "products/1/../../../secret.webp",
    "orders/1/invoice.webp",
    "products/../orders/1/invoice.webp",
    "PLACEHOLDER_ABSOLUTE",
])
def test_a_stored_path_outside_the_products_folder_removes_nothing(
    client, db_session, upload_dir, stored_path
):
    outside = _outside_files(upload_dir)
    if stored_path == "PLACEHOLDER_ABSOLUTE":
        stored_path = str(outside[0])
    shop = _supplier(db_session)
    product = _product(db_session, shop, "p", stored_path)

    assert client.delete(f"/supplier-products/{product.id}").status_code == 204

    assert all(f.is_file() for f in outside)


def test_a_symlink_in_the_products_folder_is_not_followed(client, db_session, upload_dir):
    secret, _ = _outside_files(upload_dir)
    shop = _supplier(db_session)
    folder = upload_dir / "products" / str(shop.id)
    folder.mkdir(parents=True)
    (folder / "link.webp").symlink_to(secret)
    product = _product(db_session, shop, "p", f"products/{shop.id}/link.webp")

    assert client.delete(f"/supplier-products/{product.id}").status_code == 204

    assert secret.read_text() == "not for you"


# ----------------------------------------------------------------------
# Deleting a supplier
# ----------------------------------------------------------------------


def test_deleting_a_supplier_removes_its_picture_folder_only(client, db_session, upload_dir):
    outside = _outside_files(upload_dir)
    shop = _supplier(db_session, "Gone shop")
    other = _supplier(db_session, "Other shop", "https://other.example")
    mine = [_stored(upload_dir, shop, (i, 0, 0)) for i in range(3)]
    for n, relative in enumerate(mine):
        _product(db_session, shop, f"p{n}", relative)
    # A file left by an interrupted download, and one no product points at.
    folder = upload_dir / "products" / str(shop.id)
    (folder / "half.tmp").write_bytes(b"partial")
    (folder / "orphan.webp").write_bytes(b"RIFF....WEBP")
    theirs = _stored(upload_dir, other, (9, 9, 9))
    _product(db_session, other, "theirs", theirs)

    assert client.delete(f"/suppliers/{shop.id}").status_code == 204

    assert not folder.exists()
    assert (upload_dir / theirs).is_file()
    assert all(f.is_file() for f in outside)


def test_deleting_a_supplier_keeps_a_picture_a_moved_product_still_shows(client, db_session, upload_dir):
    shop = _supplier(db_session, "Old shop")
    other = _supplier(db_session, "New shop", "https://other.example")
    relative = _stored(upload_dir, shop, (5, 5, 5))
    _product(db_session, other, "moved", relative)  # moved here, picture still in the old folder

    assert client.delete(f"/suppliers/{shop.id}").status_code == 204

    assert (upload_dir / relative).is_file()


def test_deleting_a_supplier_does_not_follow_a_symlinked_folder(client, db_session, upload_dir):
    elsewhere = upload_dir.parent / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.webp").write_text("keep")
    shop = _supplier(db_session)
    (upload_dir / "products").mkdir()
    (upload_dir / "products" / str(shop.id)).symlink_to(elsewhere, target_is_directory=True)

    assert client.delete(f"/suppliers/{shop.id}").status_code == 204

    assert (elsewhere / "keep.webp").read_text() == "keep"


def test_a_refused_supplier_delete_keeps_the_pictures(client, db_session, upload_dir):
    shop = _supplier(db_session)
    relative = _stored(upload_dir, shop, (1, 1, 1))
    product = _product(db_session, shop, "p", relative)
    db_session.add(models.ProductPriceHistory(product_id=product.id, price=5, currency="EUR"))
    db_session.commit()

    assert client.delete(f"/suppliers/{shop.id}").status_code == 409

    assert (upload_dir / relative).is_file()


def test_a_supplier_being_scraped_cannot_be_deleted(client, db_session, upload_dir):
    shop = _supplier(db_session)
    scraper_orchestrator._claim(shop.id)
    try:
        response = client.delete(f"/suppliers/{shop.id}")
    finally:
        scraper_orchestrator._release(shop.id)

    assert response.status_code == 409
    assert "running" in response.json()["detail"]


# ----------------------------------------------------------------------
# A scrape's picture pass tidies the folder
# ----------------------------------------------------------------------


def test_a_replaced_picture_is_removed_after_the_picture_pass(db_session, upload_dir):
    from modules.product_image_store import store_missing_images

    shop_row = _supplier(db_session)
    product = _product(db_session, shop_row, "p", image_url="https://shop.example/a.jpg")
    shop = FixtureShop()
    shop.add("https://shop.example/a.jpg", jpeg_bytes(color=(1, 2, 3)), content_type="image/jpeg")
    shop.add("https://shop.example/b.jpg", jpeg_bytes(color=(200, 2, 3)), content_type="image/jpeg")
    fetcher = shop.fetcher("https://shop.example")
    store_missing_images(db_session, shop_row.id, lambda u: fetcher.get(u, stream=True), upload_dir)
    old = product.image_local_path

    product.image_url = "https://shop.example/b.jpg"
    db_session.commit()
    stats = store_missing_images(db_session, shop_row.id, lambda u: fetcher.get(u, stream=True), upload_dir)

    assert stats.removed == 1
    assert not (upload_dir / old).exists()
    assert (upload_dir / product.image_local_path).is_file()


# ----------------------------------------------------------------------
# Load Images
# ----------------------------------------------------------------------


PAGE_WITH_IMAGE = (
    '<html><head><meta property="og:image" content="https://shop.example/img/p.jpg">'
    "</head><body></body></html>"
)


@pytest.fixture
def shop(monkeypatch):
    shop = FixtureShop()
    built = []

    def factory(base_url, delay_seconds):
        built.append((base_url, delay_seconds))
        return shop.fetcher(base_url, delay_seconds)

    monkeypatch.setattr(sp_module, "image_fetcher_factory", factory)
    shop.built = built
    return shop


def _load_images(client, **params):
    response = client.post("/supplier-products/refresh-missing-images", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_load_images_finds_and_stores_the_picture_politely(client, db_session, upload_dir, shop):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "no-image", image_url=None)
    shop.add("https://shop.example/no-image", PAGE_WITH_IMAGE)
    shop.add("https://shop.example/img/p.jpg", png_bytes(size=(1600, 900)), content_type="image/png")

    body = _load_images(client, supplier_id=supplier.id)

    assert body == {"updated": 1, "attempted": 1, "stored": 1, "remaining": 0}
    db_session.expire_all()
    product = db_session.get(models.SupplierProduct, product.id)
    assert product.image_url == "https://shop.example/img/p.jpg"
    assert (upload_dir / product.image_local_path).is_file()
    assert product.image_local_path.startswith(f"products/{supplier.id}/")
    # The scrape's fetcher: robots.txt first, its User-Agent on every request,
    # one request at a time with the delay between them.
    assert shop.urls() == [
        "https://shop.example/robots.txt",
        "https://shop.example/no-image",
        "https://shop.example/img/p.jpg",
    ]
    assert {r["headers"]["User-Agent"] for r in shop.requests} == {USER_AGENT}
    assert shop.sleeps and min(shop.sleeps) >= 1.5


def test_load_images_stores_a_shop_picture_without_reading_the_page(client, db_session, upload_dir, shop):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "has-url", image_url="https://shop.example/img/q.jpg")
    shop.add("https://shop.example/img/q.jpg", jpeg_bytes(), content_type="image/jpeg")

    body = _load_images(client, supplier_id=supplier.id)

    assert body == {"updated": 1, "attempted": 1, "stored": 1, "remaining": 0}
    assert "https://shop.example/has-url" not in shop.urls()
    db_session.expire_all()
    assert db_session.get(models.SupplierProduct, product.id).image_local_path


def test_load_images_skips_products_with_a_stored_picture(client, db_session, upload_dir, shop):
    supplier = _supplier(db_session)
    relative = _stored(upload_dir, supplier, (3, 3, 3))
    product = _product(db_session, supplier, "done", relative, image_url="https://shop.example/img/d.jpg")
    product.product_data = {"image_source_url": "https://shop.example/img/d.jpg"}
    db_session.commit()

    body = _load_images(client, supplier_id=supplier.id)

    assert body == {"updated": 0, "attempted": 0, "stored": 0, "remaining": 0}
    assert shop.requests == []


def test_load_images_obeys_robots_txt(client, db_session, upload_dir, monkeypatch):
    shop = FixtureShop(robots="User-agent: *\nDisallow: /\n")
    monkeypatch.setattr(sp_module, "image_fetcher_factory", lambda base, delay: shop.fetcher(base, delay))
    supplier = _supplier(db_session)
    _product(db_session, supplier, "private", image_url=None)

    body = _load_images(client, supplier_id=supplier.id)

    assert body["attempted"] == 1 and body["updated"] == 0
    assert shop.urls() == ["https://shop.example/robots.txt"]


def test_load_images_leaves_a_shop_being_scraped_alone(client, db_session, upload_dir, shop):
    supplier = _supplier(db_session)
    _product(db_session, supplier, "no-image", image_url=None)
    scraper_orchestrator._claim(supplier.id)
    try:
        body = _load_images(client, supplier_id=supplier.id)
    finally:
        scraper_orchestrator._release(supplier.id)

    assert body["attempted"] == 0 and body["remaining"] == 1
    assert shop.requests == []


def test_load_images_uses_the_shops_configured_delay(client, db_session, upload_dir, shop):
    supplier = _supplier(db_session)
    db_session.add(models.ScraperConfiguration(
        supplier_id=supplier.id, scraper_type="sitemap_shop", base_url="https://shop.example",
        selectors={}, rate_limit_seconds=15, is_active=True,
    ))
    db_session.commit()
    _product(db_session, supplier, "no-image", image_url=None)
    shop.add("https://shop.example/no-image", PAGE_WITH_IMAGE)
    shop.add("https://shop.example/img/p.jpg", jpeg_bytes(), content_type="image/jpeg")

    _load_images(client, supplier_id=supplier.id)

    assert shop.built == [("https://shop.example", 15.0)]
    assert shop.sleeps == [15.0, 15.0]


def test_load_images_limit_is_bounded(client):
    assert client.post("/supplier-products/refresh-missing-images", params={"limit": 999}).status_code == 422
