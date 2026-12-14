"""Bulk backfill of missing product images for the catalog list (#123 fix #2).

Since #706 the button fetches through the scrape's polite fetcher and stores
the picture; ``image_fetcher_factory`` is replaced by a fake shop here, so no
test reaches the network.
"""

import pytest

import api.endpoints.supplier_products as sp_module
from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from fixture_shop_transport import FixtureShop, jpeg_bytes

HTML_WITH_IMAGE = (
    '<html><head><meta property="og:image" '
    'content="https://img.example/img/p.jpg"></head><body></body></html>'
)


@pytest.fixture
def shop(tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    shop = FixtureShop()
    shop.add("https://img.example/img/p.jpg", jpeg_bytes(), content_type="image/jpeg")
    monkeypatch.setattr(sp_module, "image_fetcher_factory", lambda base, delay: shop.fetcher(base, delay))
    return shop


def _supplier(db_session):
    s = ScrapingSupplier(
        name="ImgCo", website_url="https://img.example", country_code="SK", currency="EUR"
    )
    db_session.add(s)
    db_session.commit()
    return s


def _product(db_session, supplier_id, name, image_url=None):
    p = SupplierProduct(
        supplier_id=supplier_id,
        product_url=f"https://img.example/{name}",
        name=name,
        category="equipment",
        image_url=image_url,
        product_data={},
    )
    db_session.add(p)
    db_session.commit()
    return p


def test_refresh_fills_missing_images_and_reports_remaining(client, db_session, shop):
    s = _supplier(db_session)
    _product(db_session, s.id, "no-image-1")
    _product(db_session, s.id, "no-image-2")
    shop.add("https://img.example/no-image-1", HTML_WITH_IMAGE)
    shop.add("https://img.example/no-image-2", HTML_WITH_IMAGE)

    resp = client.post(
        "/supplier-products/refresh-missing-images",
        params={"limit": 1, "supplier_id": s.id},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Two lacked an image; we processed 1 this call, so 1 remains.
    assert body["attempted"] == 1
    assert body["updated"] == 1
    assert body["stored"] == 1
    assert body["remaining"] == 1


def test_refresh_skips_products_that_have_images(client, db_session, shop, tmp_path):
    from modules.product_image_store import store_image_bytes

    s = _supplier(db_session)
    relative, _, _ = store_image_bytes(tmp_path, s.id, jpeg_bytes())
    p = _product(db_session, s.id, "has-image", image_url="https://img.example/existing.jpg")
    p.image_local_path = relative
    p.product_data = {"image_source_url": "https://img.example/existing.jpg"}
    db_session.commit()

    resp = client.post(
        "/supplier-products/refresh-missing-images", params={"supplier_id": s.id}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"updated": 0, "attempted": 0, "stored": 0, "remaining": 0}
    assert shop.requests == []


def test_refresh_limit_is_bounded(client):
    resp = client.post("/supplier-products/refresh-missing-images", params={"limit": 999})
    assert resp.status_code == 422  # limit capped at 25
