"""Tests for cross-supplier product matching (issue #36)."""

from itertools import count
from types import SimpleNamespace

from api.endpoints.supplier_products import (
    _name_similarity,
    _score_product_match,
)
from Database.Models.Suppliers.supplier import SupplierProduct


def _ns(name, ext=None, mfr=None, cat=None, data=None):
    return SimpleNamespace(
        name=name,
        external_product_id=ext,
        manufacturer=mfr,
        category=cat,
        product_data=data,
    )


# --- scoring (pure) ------------------------------------------------------
def test_identical_name_is_full_similarity():
    assert _name_similarity("Pilsner Malt", "pilsner  malt") == 1.0


def test_same_external_id_is_strong_match():
    score, reasons = _score_product_match(
        _ns("Pale Ale Malt", ext="ABC123"), _ns("Totally Different", ext="abc123")
    )
    assert score >= 60
    assert "Same product ID" in reasons


def test_similar_name_and_same_manufacturer():
    score, reasons = _score_product_match(
        _ns("Cascade Hops", mfr="Yakima Chief"),
        _ns("Cascade Hop Pellets", mfr="yakima chief"),
    )
    assert "Same manufacturer" in reasons
    assert "Similar name" in reasons or "Very similar name" in reasons
    assert score > 25


def test_alias_overlap_is_a_match_reason():
    _, reasons = _score_product_match(
        _ns("Pilsen", data={"aliases": ["Bohemian Pilsner"]}),
        _ns("Bohemian Pilsner"),
    )
    assert "Matching alias" in reasons


def test_unrelated_products_score_low():
    score, _ = _score_product_match(_ns("Cascade Hops"), _ns("Crystal 60 Malt"))
    assert score < 25


# --- endpoint ------------------------------------------------------------
_url_counter = count(1)


def _product(db, name, supplier_id, **kw):
    # A distinct product_url per row. uq_sp_sid_url_noext (#384) makes
    # (supplier_id, product_url) unique whenever external_product_id is NULL,
    # which is the scraper's dedupe rule, so two listings at one supplier
    # cannot share a URL without an external id to tell them apart.
    slug = name.replace(" ", "-")
    p = SupplierProduct(
        name=name,
        supplier_id=supplier_id,
        product_url=(
            f"http://example.com/{slug}-{supplier_id}-{next(_url_counter)}"
        ),
        manufacturer=kw.get("mfr"),
        category=kw.get("cat"),
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def test_comparison_endpoint_matches_across_suppliers(client, db_session):
    base = _product(db_session, "Pilsner Malt", 1, mfr="Weyermann", cat="fermentable")
    match = _product(db_session, "Pilsner Malt", 2, mfr="Weyermann", cat="fermentable")
    _product(db_session, "Cascade Hops", 2, cat="hop")  # unrelated
    _product(db_session, "Pilsner Malt", 1)  # same supplier -> excluded

    resp = client.get(f"/supplier-products/{base.id}/comparisons")
    assert resp.status_code == 200
    results = resp.json()

    # Same-supplier listing is excluded; the other-supplier match is found.
    assert all(r["supplier_id"] != base.supplier_id for r in results)
    assert any(r["id"] == match.id for r in results)

    top = next(r for r in results if r["id"] == match.id)
    assert top["match_score"] > 25
    assert len(top["match_reasons"]) > 0


def test_comparison_missing_product_is_404(client):
    assert client.get("/supplier-products/999999/comparisons").status_code == 404
