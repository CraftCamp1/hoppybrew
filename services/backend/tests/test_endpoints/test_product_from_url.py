"""URL-based single-product backfill endpoint (issue #48)."""

import api.endpoints.supplier_products as sp_module
from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct

SAMPLE_HTML = """
<html><head>
<meta property="og:title" content="Hop Sock 30x40cm">
<meta property="og:image" content="https://shop.example/img/hopsock.jpg">
<meta name="description" content="A fine mesh hop sock for dry hopping and boil additions in the kettle.">
</head><body><h1>Hop Sock</h1></body></html>
"""


class _FakeResponse:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code


def _make_supplier(db_session):
    supplier = ScrapingSupplier(
        name="Example Homebrew Shop", website_url="https://shop.example.com",
        country_code="SK", currency="EUR",
    )
    db_session.add(supplier)
    db_session.commit()
    return supplier


def test_create_from_url_scrapes_and_creates(client, db_session, monkeypatch):
    supplier = _make_supplier(db_session)
    monkeypatch.setattr(
        sp_module, "safe_get", lambda *a, **k: _FakeResponse(SAMPLE_HTML)
    )

    resp = client.post(
        "/supplier-products/from-url",
        json={
            "supplier_id": supplier.id,
            "product_url": "https://shop.example.com/hop-sock",
            "category": "equipment",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Hop Sock 30x40cm"  # from og:title
    assert body["image_url"] == "https://shop.example/img/hopsock.jpg"
    assert body["supplier_id"] == supplier.id
    assert body["category"] == "equipment"


def test_create_from_url_is_idempotent(client, db_session, monkeypatch):
    supplier = _make_supplier(db_session)
    db_session.add(
        SupplierProduct(
            supplier_id=supplier.id,
            product_url="https://shop.example.com/filter",
            name="Existing Filter",
            category="equipment",
            product_data={},
        )
    )
    db_session.commit()

    # Should return the existing row without fetching.
    def _boom(*a, **k):
        raise AssertionError("should not fetch when product already exists")

    monkeypatch.setattr(sp_module, "safe_get", _boom)
    resp = client.post(
        "/supplier-products/from-url",
        json={
            "supplier_id": supplier.id,
            "product_url": "https://shop.example.com/filter",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Existing Filter"


def test_create_from_url_unknown_supplier_404(client):
    resp = client.post(
        "/supplier-products/from-url",
        json={"supplier_id": 99999, "product_url": "https://x.example/p"},
    )
    assert resp.status_code == 404


def test_create_from_url_rejects_non_http(client, db_session):
    supplier = _make_supplier(db_session)
    resp = client.post(
        "/supplier-products/from-url",
        json={"supplier_id": supplier.id, "product_url": "ftp://x/p"},
    )
    assert resp.status_code == 422


def test_create_from_url_fetch_failure_502(client, db_session, monkeypatch):
    supplier = _make_supplier(db_session)
    monkeypatch.setattr(
        sp_module, "safe_get", lambda *a, **k: _FakeResponse("nope", 404)
    )
    resp = client.post(
        "/supplier-products/from-url",
        json={"supplier_id": supplier.id, "product_url": "https://x.example/missing"},
    )
    assert resp.status_code == 502
