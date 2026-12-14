"""Supplier products and beer styles: the five bugs of #536.

1. ``refresh-missing-images`` retried the same first ``limit`` products on
   every call, so once those were stuck it never reached the rest.
2. A 0 came back as ``null`` (truthiness instead of ``is not None``) in
   ``match-detailed`` and ``suggest``, in the price history and in a library
   link's confidence.
3. The ``POST /supplier-products`` upsert wrote no price history for a changed
   price, and a unique-key collision answered 500 where ``PUT`` answers 409.
4. ``PUT /beer-styles/{id}`` let ``is_custom`` flip a custom style to standard,
   after which it could no longer be edited or deleted.
5. ``DELETE /beer-styles/bulk-delete`` deleted custom styles and styles that
   recipes point at.
"""

from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import event
from sqlalchemy.orm import Session

import api.endpoints.supplier_products as sp_module
import Database.Models as models
from Database.Models.Suppliers import (
    ProductPriceHistory,
    ScrapingSupplier,
    SupplierProduct,
)
from modules.style_matching import score_style


def _supplier(db, name="Bug536 Supplier"):
    supplier = ScrapingSupplier(
        name=name, website_url="https://bug536.example", country_code="SK", currency="EUR"
    )
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier, name, **fields):
    fields.setdefault("product_data", {})
    product = SupplierProduct(
        supplier_id=supplier.id,
        product_url=fields.pop("product_url", f"https://bug536.example/{name}"),
        name=name,
        **fields,
    )
    db.add(product)
    db.commit()
    return product


def _history(db, product_id):
    db.expire_all()
    return (
        db.query(ProductPriceHistory)
        .filter(ProductPriceHistory.product_id == product_id)
        .order_by(ProductPriceHistory.id)
        .all()
    )


def _source(db, name="Bug536 Guidelines"):
    source = models.StyleGuidelineSource(name=name, is_active=True)
    db.add(source)
    db.commit()
    return source


def _style(db, source, name, is_custom=False, **fields):
    style = models.BeerStyle(
        guideline_source_id=source.id, name=name, is_custom=is_custom, **fields
    )
    db.add(style)
    db.commit()
    return style


# --------------------------------------------------------------------------
# 1. refresh-missing-images makes progress
# --------------------------------------------------------------------------


def test_repeated_image_refreshes_move_past_products_that_keep_failing(
    client, db_session, monkeypatch, tmp_path
):
    from config import settings
    from fixture_shop_transport import FixtureShop

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    supplier = _supplier(db_session)
    for name in ("stuck-a", "stuck-b", "stuck-c"):
        _product(db_session, supplier, name)

    # Every page is a 404 (the fake shop's answer to a URL it does not know).
    shop = FixtureShop()
    monkeypatch.setattr(sp_module, "image_fetcher_factory", lambda base, delay: shop.fetcher(base, delay))

    for _ in range(4):
        resp = client.post(
            "/supplier-products/refresh-missing-images",
            params={"limit": 1, "supplier_id": supplier.id},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"updated": 0, "attempted": 1, "stored": 0, "remaining": 3}

    # Each call takes the product tried least recently: all three once, then
    # the first again -- not "stuck-a" four times.
    fetched = [url for url in shop.urls() if not url.endswith("/robots.txt")]
    assert [url.rsplit("/", 1)[1] for url in fetched] == [
        "stuck-a", "stuck-b", "stuck-c", "stuck-a",
    ]
    db_session.expire_all()
    stamps = [
        p.image_refresh_attempted_at
        for p in db_session.query(SupplierProduct).order_by(SupplierProduct.id)
    ]
    assert all(stamp is not None for stamp in stamps)


# --------------------------------------------------------------------------
# 2. 0 is not null
# --------------------------------------------------------------------------


def test_match_detailed_reports_zero_bounds_as_zero(client, db_session):
    source = _source(db_session)
    style = _style(
        db_session,
        source,
        "Low-Alcohol Pale",
        og_min=Decimal("1.010"), og_max=Decimal("1.030"),
        fg_min=Decimal("1.005"), fg_max=Decimal("1.012"),
        abv_min=Decimal("0"), abv_max=Decimal("0.5"),
        color_min_ebc=Decimal("0"), color_max_ebc=Decimal("10"),
    )

    resp = client.get(
        "/beer-styles/match-detailed", params={"style_id": style.id, "abv": 0.3}
    )
    assert resp.status_code == 200, resp.text
    reported = resp.json()[0]["style"]
    assert reported["abv_min"] == 0.0
    assert reported["color_min_ebc"] == 0.0
    assert reported["abv_max"] == 0.5


def test_match_detailed_keeps_an_srm_bound_of_zero(client, db_session):
    """An SRM minimum of 0 is the range; the EBC column is not consulted."""
    source = _source(db_session)
    style = _style(
        db_session,
        source,
        "Clear Seltzer-ish",
        color_min_srm=Decimal("0"), color_max_srm=Decimal("2"),
        # Disagrees on purpose, so a fallback to EBC would be visible.
        color_min_ebc=Decimal("10"), color_max_ebc=Decimal("20"),
    )

    resp = client.get(
        "/beer-styles/match-detailed", params={"style_id": style.id, "srm": 0}
    )
    assert resp.status_code == 200, resp.text
    color = resp.json()[0]["parameters"]["color"]
    assert color["in_range"] is True


def test_suggest_compares_colour_against_an_srm_bound_of_zero():
    """``suggest`` scores with ``score_style``, which had the same ``or``."""
    style = SimpleNamespace(
        abv_min=None, abv_max=None, ibu_min=None, ibu_max=None,
        og_min=None, og_max=None, fg_min=None, fg_max=None,
        color_min_srm=Decimal("0"), color_max_srm=Decimal("2"),
        color_min_ebc=None, color_max_ebc=None,
    )
    score, matched = score_style(style, srm=1)
    assert (score, matched) == (0.0, ["color"])


def test_suggest_converts_an_ebc_only_bound_to_srm():
    """The fallback used the EBC number as if it were SRM."""
    style = SimpleNamespace(
        abv_min=None, abv_max=None, ibu_min=None, ibu_max=None,
        og_min=None, og_max=None, fg_min=None, fg_max=None,
        color_min_srm=None, color_max_srm=None,
        color_min_ebc=Decimal("10"), color_max_ebc=Decimal("20"),  # ~5.1-10.2 SRM
    )
    score, matched = score_style(style, srm=7)
    assert (score, matched) == (0.0, ["color"])


def test_a_zero_price_is_kept_in_the_price_history(client, db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "free-sample", price=Decimal("1.00"))

    added = client.post(
        f"/supplier-products/{product.id}/price-history", params={"price": "0"}
    )
    assert added.status_code == 200, added.text
    assert added.json()["price"] == 0.0

    listed = client.get(f"/supplier-products/{product.id}/price-history")
    assert listed.status_code == 200, listed.text
    assert [row["price"] for row in listed.json()] == [0.0]


def test_a_link_confidence_of_zero_stays_zero(client, db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "unsure-match")
    hop = models.LibraryHop(name="Bug536 Hop")
    db_session.add(hop)
    db_session.commit()

    resp = client.post(
        f"/supplier-products/{product.id}/link",
        json={"library_hop_id": hop.id, "match_confidence": 0},
    )
    assert resp.status_code == 200, resp.text
    assert float(resp.json()["match_confidence"]) == 0.0


# --------------------------------------------------------------------------
# 3. the POST upsert behaves like PUT
# --------------------------------------------------------------------------


def test_post_upsert_records_a_changed_price_like_put(client, db_session):
    supplier = _supplier(db_session)
    product = _product(
        db_session, supplier, "pils", external_product_id="P-1",
        price=Decimal("2.00"), currency="EUR",
    )
    body = {
        "supplier_id": supplier.id,
        "external_product_id": "P-1",
        "product_url": product.product_url,
        "name": "Pilsner Malt",
    }

    same = client.post("/supplier-products", json={**body, "price": "2.00"})
    assert same.status_code == 200, same.text
    assert _history(db_session, product.id) == []

    changed = client.post("/supplier-products", json={**body, "price": "2.40"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["id"] == product.id
    history = _history(db_session, product.id)
    assert [(h.price, h.currency, h.source, h.note) for h in history] == [
        (Decimal("2.40"), "EUR", "manual", "Price updated from 2.00 to 2.40"),
    ]

    # The same row the PUT path writes for the same change.
    put = client.put(f"/supplier-products/{product.id}", json={"price": "2.10"})
    assert put.status_code == 200, put.text
    assert _history(db_session, product.id)[-1].note == "Price updated from 2.40 to 2.10"


def _duplicate_on_next_flush(supplier_id, external_product_id):
    """Simulate a concurrent writer: the next flush also inserts a twin row."""
    fired = []

    def before_flush(session, flush_context, instances):
        if fired:
            return
        fired.append(True)
        session.add(
            SupplierProduct(
                supplier_id=supplier_id,
                external_product_id=external_product_id,
                product_url="https://bug536.example/racing-twin",
                name="Racing twin",
            )
        )

    return before_flush


def test_post_upsert_collision_is_409_like_put(client, db_session):
    supplier = _supplier(db_session)
    product = _product(db_session, supplier, "racy", external_product_id="R-1")

    hook = _duplicate_on_next_flush(supplier.id, "R-1")
    event.listen(Session, "before_flush", hook)
    try:
        resp = client.post(
            "/supplier-products",
            json={
                "supplier_id": supplier.id,
                "external_product_id": "R-1",
                "product_url": product.product_url,
                "name": "Renamed",
            },
        )
    finally:
        event.remove(Session, "before_flush", hook)

    assert resp.status_code == 409, resp.text
    assert "already uses that product URL" in resp.json()["detail"]
    db_session.expire_all()
    assert db_session.query(SupplierProduct).count() == 1
    assert db_session.get(SupplierProduct, product.id).name == "racy"


# --------------------------------------------------------------------------
# 4. is_custom is read-only on update
# --------------------------------------------------------------------------


def test_put_refuses_to_change_is_custom_but_accepts_the_current_value(
    client, db_session
):
    source = _source(db_session)
    style = _style(db_session, source, "House Saison", is_custom=True)

    flipped = client.put(f"/beer-styles/{style.id}", json={"is_custom": False})
    assert flipped.status_code == 422, flipped.text
    assert "is_custom" in flipped.json()["detail"]

    nulled = client.put(f"/beer-styles/{style.id}", json={"is_custom": None})
    assert nulled.status_code == 422, nulled.text

    db_session.expire_all()
    assert db_session.get(models.BeerStyle, style.id).is_custom is True

    # What the style editor sends: the style as read, is_custom unchanged.
    same = client.put(
        f"/beer-styles/{style.id}", json={"is_custom": True, "name": "House Saison II"}
    )
    assert same.status_code == 200, same.text
    assert same.json()["name"] == "House Saison II"
    assert same.json()["is_custom"] is True

    # Still editable and deletable afterwards.
    assert client.delete(f"/beer-styles/{style.id}").status_code == 204


# --------------------------------------------------------------------------
# 5. bulk delete spares custom styles and styles in use
# --------------------------------------------------------------------------


def test_bulk_delete_skips_custom_styles_and_styles_recipes_use(client, db_session):
    source = _source(db_session)
    other = _source(db_session, "Bug536 Other")
    unused_id = _style(db_session, source, "Unused Standard").id
    custom = _style(db_session, source, "My Custom", is_custom=True)
    used = _style(db_session, source, "Used Standard")
    elsewhere = _style(db_session, other, "Other Source")
    recipe = models.Recipes(name="Uses a style", style_id=used.id)
    db_session.add(recipe)
    db_session.commit()

    resp = client.delete(
        "/beer-styles/bulk-delete", params={"guideline_source_id": source.id}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["deleted_count"] == 1
    assert body["skipped_custom"] == 1
    assert body["skipped_in_use"] == 1
    assert body["skipped"] == 2
    assert body["message"].startswith("Successfully deleted 1 styles from Bug536 Guidelines")

    db_session.expire_all()
    remaining = {s.id for s in db_session.query(models.BeerStyle)}
    assert remaining == {custom.id, used.id, elsewhere.id}
    assert unused_id not in remaining
    assert db_session.get(models.Recipes, recipe.id).style_id == used.id
