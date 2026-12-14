"""The supplier product service, called directly: no ``TestClient`` (#305).

The endpoint tests (``test_product_from_url.py``, ``test_refresh_missing_images.py``,
``test_product_comparison.py``, ``test_supplier_product_uniques.py``, ...) prove
the routes still answer the same; these pin the service functions themselves.
Every page fetch goes through a fake ``fetch``, so nothing reaches the network.
"""

from decimal import Decimal
from types import SimpleNamespace

import pytest

import Database.Models.Suppliers as supplier_models
import Database.Schemas.supplier_schemas as schemas
from config import settings
from modules import supplier_product_service as svc
from modules.supplier_product_service import (
    InvalidLibraryLink,
    InvalidProductUrl,
    ProductConflict,
    ProductNameUnknown,
    ProductNotFound,
    ProductPageFetchFailed,
    ProductUrlNotAllowed,
    SupplierNotFound,
)
from utils.safe_fetch import BlockedURLError

PAGE = """
<html><head>
<title>Fallback Title</title>
<meta property="og:title" content="Hop Sock 1 kg">
<meta property="og:image" content="https://shop.example/img/hopsock.jpg">
<meta name="description" content="A fine mesh hop sock for dry hopping and boil additions in the kettle.">
</head><body><h1>Hop Sock</h1></body></html>
"""


class _Resp:
    def __init__(self, text="", status_code=200):
        self.text = text
        self.status_code = status_code


def _fetch_returning(text="", status_code=200, calls=None):
    def fetch(url, **kwargs):
        if calls is not None:
            calls.append(url)
        return _Resp(text, status_code)
    return fetch


def _no_fetch(url, **kwargs):
    raise AssertionError(f"fetched {url} but should not have")


def _supplier(db, name="Svc Supplier", currency="EUR"):
    supplier = supplier_models.ScrapingSupplier(
        name=name,
        website_url=f"https://{name.lower().replace(' ', '-')}.example",
        country_code="SK",
        currency=currency,
    )
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier, name="Pale Malt", url=None, **fields):
    fields.setdefault("product_data", {})
    product = supplier_models.SupplierProduct(
        supplier_id=supplier.id,
        product_url=url or f"https://shop.example/{name.lower().replace(' ', '-')}",
        name=name,
        **fields,
    )
    db.add(product)
    db.commit()
    return product


def _history(db, product_id):
    return (
        db.query(supplier_models.ProductPriceHistory)
        .filter(supplier_models.ProductPriceHistory.product_id == product_id)
        .all()
    )


# --------------------------------------------------------------------------
# Not found
# --------------------------------------------------------------------------


def test_get_product_not_found_carries_the_id(db_session):
    with pytest.raises(ProductNotFound) as exc:
        svc.get_product(db_session, 999999)
    assert exc.value.detail == "Product 999999 not found"


def test_add_alias_not_found_has_no_id(db_session):
    with pytest.raises(ProductNotFound) as exc:
        svc.add_alias(db_session, 999999, "x")
    assert exc.value.detail == "Product not found"


# --------------------------------------------------------------------------
# create_product
# --------------------------------------------------------------------------


def test_create_product_refuses_an_unknown_supplier(db_session):
    payload = schemas.SupplierProductCreate(
        supplier_id=999999, product_url="https://x.example/p", name="P"
    )
    with pytest.raises(SupplierNotFound) as exc:
        svc.create_product(db_session, payload)
    assert exc.value.detail == "Supplier 999999 not found"
    assert db_session.query(supplier_models.SupplierProduct).count() == 0


def test_create_product_records_the_initial_price(db_session):
    supplier = _supplier(db_session)
    payload = schemas.SupplierProductCreate(
        supplier_id=supplier.id,
        product_url="https://shop.example/pils",
        name="Pilsner Malt",
        price=Decimal("2.50"),
    )
    product = svc.create_product(db_session, payload)
    history = _history(db_session, product.id)
    assert len(history) == 1
    assert history[0].note == "Initial price at product creation"
    assert history[0].currency == "EUR"


def test_create_product_upserts_on_the_external_id(db_session):
    supplier = _supplier(db_session)
    first = _product(
        db_session, supplier, "Old Name", url="https://shop.example/a", external_product_id="X1"
    )
    payload = schemas.SupplierProductCreate(
        supplier_id=supplier.id,
        external_product_id="X1",
        product_url="https://shop.example/a",
        name="New Name",
    )
    again = svc.create_product(db_session, payload)
    assert again.id == first.id
    assert again.name == "New Name"
    assert again.last_seen_at is not None
    assert db_session.query(supplier_models.SupplierProduct).count() == 1
    # An upsert writes no price history.
    assert _history(db_session, first.id) == []


# --------------------------------------------------------------------------
# create_product_from_url
# --------------------------------------------------------------------------


def _from_url(supplier_id, url, **extra):
    return SimpleNamespace(
        supplier_id=supplier_id,
        product_url=url,
        name=extra.get("name"),
        category=extra.get("category"),
        price=extra.get("price"),
    )


def test_from_url_refuses_unknown_supplier_and_bad_url_before_fetching(db_session):
    with pytest.raises(SupplierNotFound) as exc:
        svc.create_product_from_url(
            db_session, _from_url(999999, "https://x.example/p"), fetch=_no_fetch
        )
    assert exc.value.detail == "Supplier not found"

    supplier = _supplier(db_session)
    with pytest.raises(InvalidProductUrl):
        svc.create_product_from_url(
            db_session, _from_url(supplier.id, "ftp://x.example/p"), fetch=_no_fetch
        )


def test_from_url_returns_the_existing_row_without_fetching(db_session):
    supplier = _supplier(db_session)
    existing = _product(db_session, supplier, "Filter", url="https://shop.example/filter")
    got = svc.create_product_from_url(
        db_session,
        _from_url(supplier.id, "  https://shop.example/filter  "),
        fetch=_no_fetch,
    )
    assert got.id == existing.id


def test_from_url_scrapes_the_page(db_session):
    supplier = _supplier(db_session, currency="CZK")
    product = svc.create_product_from_url(
        db_session,
        _from_url(supplier.id, "https://shop.example/hop-sock", price=3.5),
        fetch=_fetch_returning(PAGE),
    )
    assert product.name == "Hop Sock 1 kg"
    assert product.image_url == "https://shop.example/img/hopsock.jpg"
    assert product.currency == "CZK"
    assert product.price == Decimal("3.5")
    assert product.package_unit == "kg"
    assert product.product_data == {"ingested_from_url": True}


def test_from_url_maps_fetch_failures(db_session):
    supplier = _supplier(db_session)
    url = "https://shop.example/p"

    def blocked(url, **kwargs):
        raise BlockedURLError("private address")

    def broken(url, **kwargs):
        raise ConnectionError("down")

    with pytest.raises(ProductUrlNotAllowed) as exc:
        svc.create_product_from_url(db_session, _from_url(supplier.id, url), fetch=blocked)
    assert exc.value.detail == "URL not allowed: private address"

    with pytest.raises(ProductPageFetchFailed) as exc:
        svc.create_product_from_url(db_session, _from_url(supplier.id, url), fetch=broken)
    assert exc.value.detail == "Failed to fetch product page: down"

    with pytest.raises(ProductPageFetchFailed) as exc:
        svc.create_product_from_url(
            db_session, _from_url(supplier.id, url), fetch=_fetch_returning("", 404)
        )
    assert exc.value.detail == "Failed to fetch product page (HTTP 404)"
    assert db_session.query(supplier_models.SupplierProduct).count() == 0


def test_from_url_falls_back_to_title_then_refuses_without_a_name(db_session):
    supplier = _supplier(db_session)
    product = svc.create_product_from_url(
        db_session,
        _from_url(supplier.id, "https://shop.example/t"),
        fetch=_fetch_returning("<html><head><title> Titled </title></head></html>"),
    )
    assert product.name == "Titled"

    with pytest.raises(ProductNameUnknown):
        svc.create_product_from_url(
            db_session,
            _from_url(supplier.id, "https://shop.example/none"),
            fetch=_fetch_returning("<html><body><p>nothing</p></body></html>"),
        )


# --------------------------------------------------------------------------
# refresh_missing_images / refresh_details
# --------------------------------------------------------------------------


def test_refresh_missing_images_counts_failures(db_session, tmp_path):
    from fixture_shop_transport import FixtureShop, jpeg_bytes
    from modules.product_image_store import store_image_bytes

    supplier = _supplier(db_session)
    _product(db_session, supplier, "no-image-ok")
    _product(db_session, supplier, "no-image-broken")
    stored, _, _ = store_image_bytes(tmp_path, supplier.id, jpeg_bytes())
    _product(db_session, supplier, "has-image", image_url="https://img.example/x.jpg",
             image_local_path=stored, product_data={"image_source_url": "https://img.example/x.jpg"})

    shop = FixtureShop()
    shop.add("https://shop.example/no-image-ok", PAGE)
    shop.add("https://shop.example/img/hopsock.jpg", jpeg_bytes(), content_type="image/jpeg")
    shop.add("https://shop.example/no-image-broken", "down", status=500)

    result = svc.refresh_missing_images(
        db_session, limit=10, supplier_id=supplier.id, upload_dir=tmp_path,
        fetcher_factory=lambda base, delay: shop.fetcher(base, delay, backoff=()),
    )
    assert result == {"updated": 1, "attempted": 2, "stored": 1, "remaining": 1}


def test_refresh_details_maps_an_http_error(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Gone")
    with pytest.raises(ProductPageFetchFailed) as exc:
        svc.refresh_details(db_session, product.id, fetch=_fetch_returning("", 503))
    assert exc.value.detail == "Failed to fetch product page (HTTP 503)"


def test_refresh_details_maps_a_blocked_url(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Local")

    def blocked(url, **kwargs):
        raise BlockedURLError("loopback")

    with pytest.raises(ProductUrlNotAllowed) as exc:
        svc.refresh_details(db_session, product.id, fetch=blocked)
    assert exc.value.detail == "URL not allowed: loopback"


def test_refresh_details_fills_package_and_price_per_unit(db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTO_TRANSLATE_DESCRIPTIONS", False)
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Pale Malt 1 kg", price=Decimal("4.00"))
    refreshed = svc.refresh_details(db_session, product.id, fetch=_fetch_returning(PAGE))
    assert refreshed.package_unit == "kg"
    assert refreshed.package_size_value == Decimal("1000")
    assert refreshed.price_per_unit == Decimal("0.004")
    assert refreshed.image_url == "https://shop.example/img/hopsock.jpg"
    assert refreshed.description.startswith("A fine mesh hop sock")


def test_refresh_details_translates_and_keeps_the_original(db_session, monkeypatch):
    monkeypatch.setattr(settings, "LIBRETRANSLATE_URL", "http://lt.example/")
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Sock")
    posts = []

    class _LT:
        def __init__(self, data):
            self.status_code = 200
            self._data = data

        def json(self):
            return self._data

    def fake_post(url, **kwargs):
        posts.append(url)
        if url.endswith("/detect"):
            return _LT([{"language": "sk"}])
        return _LT({"translatedText": "A translated description of the sock."})

    monkeypatch.setattr(svc.requests, "post", fake_post)
    refreshed = svc.refresh_details(
        db_session, product.id, translate=True, target_lang="en", fetch=_fetch_returning(PAGE)
    )
    assert posts == ["http://lt.example/detect", "http://lt.example/translate"]
    assert refreshed.description == "A translated description of the sock."
    assert refreshed.product_data["description_original_lang"] == "sk"
    assert refreshed.product_data["description_original"].startswith("A fine mesh")
    assert refreshed.product_data["description_translated_lang"] == "en"


def test_libretranslate_base_url_strips_the_trailing_slash(monkeypatch):
    monkeypatch.setattr(settings, "LIBRETRANSLATE_URL", " http://lt:5000/ ")
    assert svc.libretranslate_base_url() == "http://lt:5000"
    assert svc.libretranslate_detect("   ", "http://lt:5000") is None
    assert svc.libretranslate_translate("", base_url="http://lt:5000", target_lang="en") is None


# --------------------------------------------------------------------------
# Listing and matching
# --------------------------------------------------------------------------


def test_list_products_filters_and_counts(db_session):
    supplier = _supplier(db_session)
    _product(db_session, supplier, "Cascade Hops", manufacturer="Yakima")
    _product(db_session, supplier, "Pilsner Malt", library_fermentable_id=None, match_status="matched")
    result = svc.list_products(db_session, search="cascade yak")
    assert [p.name for p in result["products"]] == ["Cascade Hops"]
    assert result["total"] == 1
    assert result["unmatched_count"] == 2
    assert result["pending_review_count"] == 1


def test_list_grouped_products_collapses_size_variants(db_session):
    supplier = _supplier(db_session)
    _product(db_session, supplier, "Pale Malt 1 kg", url="https://shop.example/pm1")
    _product(db_session, supplier, "Pale Malt 5 kg", url="https://shop.example/pm5")
    result = svc.list_grouped_products(db_session, supplier_id=supplier.id)
    assert result["total"] == 1


def test_compare_product_skips_its_own_supplier_and_sorts(db_session):
    a = _supplier(db_session, "A Shop")
    b = _supplier(db_session, "B Shop")
    base = _product(db_session, a, "Cascade Hops", url="https://a.example/c")
    _product(db_session, a, "Cascade Hop", url="https://a.example/c2")
    exact = _product(db_session, b, "Cascade Hops", url="https://b.example/c")
    _product(db_session, b, "Cascade Hop Pellets", url="https://b.example/c2")
    _product(db_session, b, "Wheat Malt", url="https://b.example/w")

    scored = svc.compare_product(db_session, base.id, limit=1, min_score=25)
    assert len(scored) == 1
    score, reasons, product = scored[0]
    assert product.id == exact.id
    assert "Very similar name" in reasons

    with pytest.raises(ProductNotFound):
        svc.compare_product(db_session, 999999)


def test_score_product_match_caps_at_100():
    item = SimpleNamespace(
        external_product_id="X", name="Cascade", manufacturer="Y",
        category="hop", product_data={"aliases": ["C"]},
    )
    score, reasons = svc.score_product_match(item, item)
    assert score == 100.0
    assert reasons == ["Same product ID", "Very similar name", "Same manufacturer", "Matching alias"]


def test_products_for_supplier_orders_by_name(db_session):
    supplier = _supplier(db_session)
    _product(db_session, supplier, "Zest")
    _product(db_session, supplier, "Amber")
    names = [p.name for p in svc.products_for_supplier(db_session, supplier.id)]
    assert names == ["Amber", "Zest"]


# --------------------------------------------------------------------------
# Editing
# --------------------------------------------------------------------------


def test_update_product_records_a_changed_price_only(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Malt", price=Decimal("2.00"), currency="EUR")
    svc.update_product(db_session, product.id, schemas.SupplierProductUpdate(price=Decimal("2.00")))
    assert _history(db_session, product.id) == []
    svc.update_product(db_session, product.id, schemas.SupplierProductUpdate(price=Decimal("3.00")))
    history = _history(db_session, product.id)
    assert [h.note for h in history] == ["Price updated from 2.00 to 3.00"]


def test_update_product_conflict_rolls_back(db_session):
    supplier = _supplier(db_session)
    _product(db_session, supplier, "One", url="https://shop.example/one")
    two = _product(db_session, supplier, "Two", url="https://shop.example/two")
    with pytest.raises(ProductConflict) as exc:
        svc.update_product(
            db_session, two.id, schemas.SupplierProductUpdate(product_url="https://shop.example/one")
        )
    assert "already uses that product URL" in exc.value.detail
    db_session.expire_all()
    assert svc.get_product(db_session, two.id).product_url == "https://shop.example/two"


def test_link_refuses_none_or_several_before_writing(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Link Me")
    with pytest.raises(InvalidLibraryLink) as exc:
        svc.link_to_library(db_session, product.id, schemas.SupplierProductLink())
    assert exc.value.detail == "At least one library item ID must be provided"
    with pytest.raises(InvalidLibraryLink) as exc:
        svc.link_to_library(
            db_session, product.id, schemas.SupplierProductLink(library_hop_id=1, library_yeast_id=2)
        )
    assert exc.value.detail == "Cannot link to multiple library items simultaneously"
    db_session.expire_all()
    assert svc.get_product(db_session, product.id).match_status == "pending"


def test_link_then_unlink(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Link Me")
    linked = svc.link_to_library(db_session, product.id, schemas.SupplierProductLink(library_hop_id=7))
    assert (linked.library_hop_id, linked.match_status, float(linked.match_confidence)) == (7, "matched", 100.0)
    unlinked = svc.unlink_from_library(db_session, product.id)
    assert unlinked.library_hop_id is None
    assert unlinked.match_status == "pending"
    assert unlinked.manually_reviewed is False


def test_delete_product(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Bye")
    svc.delete_product(db_session, product.id)
    with pytest.raises(ProductNotFound):
        svc.get_product(db_session, product.id)


# --------------------------------------------------------------------------
# Price history and aliases
# --------------------------------------------------------------------------


def test_add_price_history_updates_the_product_and_reads_back(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Priced")
    row = svc.add_price_history(db_session, product.id, price=Decimal("5.25"), currency="CZK", note="sale")
    assert (row["price"], row["currency"], row["note"], row["source"]) == (5.25, "CZK", "sale", "manual")
    db_session.expire_all()
    assert svc.get_product(db_session, product.id).price == Decimal("5.25")
    history = svc.price_history(db_session, product.id)
    assert [h["price"] for h in history] == [5.25]
    with pytest.raises(ProductNotFound):
        svc.price_history(db_session, 999999)


def test_add_alias_dedupes_and_sets_the_preferred_label(db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "Aliased")
    svc.add_alias(db_session, product.id, " Pils ")
    result = svc.add_alias(db_session, product.id, "Pils", set_as_preferred_label=True)
    assert result == {"id": product.id, "aliases": ["Pils"], "preferred_label": "Pils"}
