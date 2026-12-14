"""The beer style service, called directly: no ``TestClient`` (#305).

The endpoint tests (``test_beer_styles*.py``, ``test_beer_style_fact_check.py``,
``test_style_match_confidence.py``, ...) prove the routes still answer the
same; these pin the service functions themselves, including that every
refusal is raised before anything is written.
"""

from decimal import Decimal

import pytest

import Database.Models as models
import Database.Schemas as schemas
from modules import beer_style_service as svc
from modules.beer_style_service import (
    BeerStyleNotFound,
    GuidelineSourceNotFound,
    InvalidFactCheckStatus,
    StandardStyleReadOnly,
    StyleCategoryNotFound,
)


def _source(db, name="Svc Guidelines", is_active=True):
    source = models.StyleGuidelineSource(name=name, is_active=is_active)
    db.add(source)
    db.commit()
    return source


def _style(db, source, name, is_custom=False, **fields):
    style = models.BeerStyle(
        guideline_source_id=source.id if source else None,
        name=name,
        is_custom=is_custom,
        **fields,
    )
    db.add(style)
    db.commit()
    return style


def _pale_ale(db, source, name="American Pale Ale", **extra):
    ranges = dict(
        og_min=Decimal("1.045"), og_max=Decimal("1.060"),
        fg_min=Decimal("1.010"), fg_max=Decimal("1.015"),
        abv_min=Decimal("4.5"), abv_max=Decimal("6.2"),
        ibu_min=30, ibu_max=50,
        color_min_srm=Decimal("5"), color_max_srm=Decimal("10"),
    )
    ranges.update(extra)
    return _style(db, source, name, **ranges)


# --------------------------------------------------------------------------
# Not found
# --------------------------------------------------------------------------


def test_not_found_errors_carry_the_old_detail(db_session):
    with pytest.raises(GuidelineSourceNotFound) as exc:
        svc.get_guideline_source(db_session, 999999)
    assert exc.value.detail == "Style guideline source not found"

    with pytest.raises(GuidelineSourceNotFound) as exc:
        svc.bulk_delete_beer_styles(db_session, 999999)
    assert exc.value.detail == "Guideline source not found"

    with pytest.raises(StyleCategoryNotFound) as exc:
        svc.get_category(db_session, 999999)
    assert exc.value.detail == "Style category not found"

    for call in (svc.get_beer_style, svc.delete_beer_style):
        with pytest.raises(BeerStyleNotFound) as exc:
            call(db_session, 999999)
        assert exc.value.detail == "Beer style not found"


# --------------------------------------------------------------------------
# Sources and categories
# --------------------------------------------------------------------------


def test_source_crud_and_active_filter(db_session):
    created = svc.create_guideline_source(
        db_session, schemas.StyleGuidelineSourceCreate(name="Svc A", is_active=False)
    )
    _source(db_session, "Svc B")
    inactive = svc.guideline_source_query(db_session, is_active=False).all()
    assert [s.name for s in inactive] == ["Svc A"]

    updated = svc.update_guideline_source(
        db_session, created.id, schemas.StyleGuidelineSourceUpdate(year=2021)
    )
    assert (updated.name, updated.year) == ("Svc A", 2021)

    svc.delete_guideline_source(db_session, created.id)
    with pytest.raises(GuidelineSourceNotFound):
        svc.get_guideline_source(db_session, created.id)


def test_category_crud_and_filters(db_session):
    source = _source(db_session)
    parent = svc.create_category(
        db_session, schemas.StyleCategoryCreate(guideline_source_id=source.id, name="Parent")
    )
    child = svc.create_category(
        db_session,
        schemas.StyleCategoryCreate(
            guideline_source_id=source.id, name="Child", parent_category_id=parent.id
        ),
    )
    children = svc.category_query(db_session, source.id, parent.id).all()
    assert [c.id for c in children] == [child.id]

    renamed = svc.update_category(db_session, child.id, schemas.StyleCategoryUpdate(code="1A"))
    assert renamed.code == "1A"

    svc.delete_category(db_session, child.id)
    with pytest.raises(StyleCategoryNotFound):
        svc.update_category(db_session, child.id, schemas.StyleCategoryUpdate(code="x"))


# --------------------------------------------------------------------------
# Custom vs standard styles
# --------------------------------------------------------------------------


def test_create_beer_style_is_always_custom(db_session):
    style = svc.create_beer_style(
        db_session, schemas.BeerStyleCreate(name="My Style", is_custom=False)
    )
    assert style.is_custom is True


def test_standard_styles_refuse_edit_and_delete_without_writing(db_session):
    source = _source(db_session)
    standard = _style(db_session, source, "Standard Lager")

    with pytest.raises(StandardStyleReadOnly) as exc:
        svc.update_beer_style(db_session, standard.id, schemas.BeerStyleUpdate(name="Renamed"))
    assert exc.value.detail == (
        "Cannot modify standard beer styles. Create a custom style instead."
    )
    with pytest.raises(StandardStyleReadOnly) as exc:
        svc.delete_beer_style(db_session, standard.id)
    assert exc.value.detail == "Cannot delete standard beer styles"

    db_session.expire_all()
    assert svc.get_beer_style(db_session, standard.id).name == "Standard Lager"


def test_custom_styles_update_and_delete(db_session):
    custom = _style(db_session, None, "Mine", is_custom=True)
    updated = svc.update_beer_style(db_session, custom.id, schemas.BeerStyleUpdate(ibu_min=20))
    assert updated.ibu_min == 20
    svc.delete_beer_style(db_session, custom.id)
    with pytest.raises(BeerStyleNotFound):
        svc.get_beer_style(db_session, custom.id)


# --------------------------------------------------------------------------
# Fact check
# --------------------------------------------------------------------------


def test_fact_check_status_is_validated_before_the_lookup(db_session):
    with pytest.raises(InvalidFactCheckStatus) as exc:
        svc.set_fact_check_status(db_session, 999999, schemas.FactCheckUpdate(status="nope"))
    assert exc.value.detail == "status must be one of ['disputed', 'draft', 'verified']"


def test_fact_check_verify_then_dispute_clears_verification(db_session):
    style = _style(db_session, _source(db_session), "Checked")
    verified = svc.set_fact_check_status(
        db_session, style.id,
        schemas.FactCheckUpdate(status="verified", verified_by="judge", notes="ok"),
    )
    assert verified.verified_by == "judge"
    assert verified.verified_at is not None
    assert verified.fact_check_notes == "ok"

    disputed = svc.set_fact_check_status(
        db_session, style.id, schemas.FactCheckUpdate(status="disputed")
    )
    assert disputed.verified_by is None
    assert disputed.verified_at is None
    assert disputed.fact_check_notes == "ok"


# --------------------------------------------------------------------------
# Listing, searching, bulk delete
# --------------------------------------------------------------------------


def test_list_and_search_filters(db_session):
    source = _source(db_session)
    _pale_ale(db_session, source)
    _style(db_session, source, "Imperial Stout", abv_min=Decimal("8"), abv_max=Decimal("12"))
    _style(db_session, None, "Custom Stout", is_custom=True)

    standard = svc.list_beer_styles(db_session, guideline_source_id=source.id, is_custom=False)
    assert sorted(s.name for s in standard) == ["American Pale Ale", "Imperial Stout"]

    strong = svc.search_beer_styles(db_session, abv_min=7.0)
    assert [s.name for s in strong] == ["Imperial Stout"]
    both_ends = svc.search_beer_styles(db_session, query="stout", abv_min=5.0, abv_max=9.0)
    assert [s.name for s in both_ends] == ["Imperial Stout"]
    by_ibu = svc.search_beer_styles(db_session, ibu_max=35)
    assert [s.name for s in by_ibu] == ["American Pale Ale"]
    by_colour = svc.search_beer_styles(db_session, color_min_srm=9.0, color_max_srm=20.0)
    assert [s.name for s in by_colour] == ["American Pale Ale"]


def test_bulk_delete_counts_only_that_source(db_session):
    a = _source(db_session, "Svc A")
    b = _source(db_session, "Svc B")
    _style(db_session, a, "One")
    _style(db_session, a, "Two")
    kept = _style(db_session, b, "Three")
    result = svc.bulk_delete_beer_styles(db_session, a.id)
    assert result == {
        "message": "Successfully deleted 2 styles from Svc A",
        "deleted_count": 2,
        "skipped": 0,
        "skipped_custom": 0,
        "skipped_in_use": 0,
    }
    assert svc.get_beer_style(db_session, kept.id).name == "Three"


# --------------------------------------------------------------------------
# Suggesting and matching
# --------------------------------------------------------------------------


def test_suggest_styles_ranks_the_closest_first(db_session):
    source = _source(db_session)
    _pale_ale(db_session, source)
    _style(
        db_session, source, "Imperial Stout",
        og_min=Decimal("1.075"), og_max=Decimal("1.115"),
        abv_min=Decimal("8"), abv_max=Decimal("12"),
    )
    matches = svc.suggest_styles(db_session, og=1.052, abv=5.5, limit=5)
    assert matches[0].style.name == "American Pale Ale"
    assert matches[0].score <= matches[-1].score
    # A limit below one still returns the best match.
    assert len(svc.suggest_styles(db_session, og=1.052, limit=0)) == 1


def test_detailed_matches_convert_ebc_and_keep_the_declared_style(db_session):
    source = _source(db_session)
    pale = _pale_ale(db_session, source)
    declared = _style(
        db_session, source, "Baltic Porter",
        og_min=Decimal("1.060"), og_max=Decimal("1.090"),
        abv_min=Decimal("6.5"), abv_max=Decimal("9.5"),
    )

    results = svc.detailed_style_matches(
        db_session, og=1.052, abv=5.5, ebc=14.0,
        declared_style_id=declared.id, character_signals="sour, junk", limit=1,
    )
    assert [r["style"]["id"] for r in results] == [pale.id, declared.id]
    assert results[0]["is_declared"] is False
    assert results[1]["is_declared"] is True
    # EBC 14 is about SRM 7.1, inside the pale ale's 5-10.
    assert results[0]["parameters"]["color"]["in_range"] is True
    # Unknown signals are dropped; known ones are reported.
    assert results[0]["character"]["recipe"] == ["sour"]


def test_detailed_matches_without_signals_make_no_character_judgement(db_session):
    source = _source(db_session)
    _pale_ale(db_session, source)
    [result] = svc.detailed_style_matches(db_session, og=1.050)
    assert result["character"]["delta"] == 0.0
    assert result["character"]["reasons"] == []
    assert result["coverage_score"] == 100.0


# --------------------------------------------------------------------------
# Bulk import
# --------------------------------------------------------------------------


def test_map_import_item_prefers_stated_sections():
    item = schemas.BeerStyleBulkImportItem(
        name="Kolsch",
        bjcp_id="5B",
        aroma="Stated aroma",
        style_comparison="Like a Helles",
        commercial_examples="Fruh",
        og_min=Decimal("1.044"),
    )
    data = svc.map_import_item_to_beer_style(item, source_id=7)
    assert data["guideline_source_id"] == 7
    assert data["name"] == "Kolsch"
    assert data["is_custom"] is False
    assert data["style_code"] == "5B"
    assert data["aroma"] == "Stated aroma"
    assert data["comparison"] == "Like a Helles"
    assert data["examples"] == "Fruh"


def test_bulk_import_creates_the_source_then_updates_in_place(db_session):
    first = svc.bulk_import_beer_styles(
        db_session,
        schemas.BeerStyleBulkImportRequest(
            source_name="Svc Import",
            source_year=2021,
            source_abbreviation="SI",
            styles=[
                schemas.BeerStyleBulkImportItem(name="Kolsch", aroma="Delicate"),
                schemas.BeerStyleBulkImportItem(name="Helles"),
            ],
        ),
    )
    assert (first.imported_count, first.updated_count, first.skipped_count) == (2, 0, 0)
    source = svc.get_guideline_source(db_session, first.source_id)
    assert (source.year, source.abbreviation) == (2021, "SI")
    kolsch_id = (
        db_session.query(models.BeerStyle).filter(models.BeerStyle.name == "Kolsch").one().id
    )

    # A custom style with an imported name is never the one updated.
    _style(db_session, source, "Helles", is_custom=True, description="mine")

    second = svc.bulk_import_beer_styles(
        db_session,
        schemas.BeerStyleBulkImportRequest(
            source_name="Svc Import",
            styles=[
                schemas.BeerStyleBulkImportItem(name="kolsch", ibu_min=18),
                schemas.BeerStyleBulkImportItem(name="Helles", ibu_min=16),
            ],
        ),
    )
    assert second.source_id == first.source_id
    assert (second.imported_count, second.updated_count) == (0, 2)
    assert second.message == "Successfully processed 2 styles"

    db_session.expire_all()
    kolsch = svc.get_beer_style(db_session, kolsch_id)
    assert kolsch.ibu_min == 18
    # The second file carried no aroma, so the first one's text stays.
    assert kolsch.aroma == "Delicate"
    custom = (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.name == "Helles", models.BeerStyle.is_custom.is_(True))
        .one()
    )
    assert custom.ibu_min is None
    assert custom.description == "mine"


def test_bulk_import_skips_a_row_that_fails_to_map(db_session, monkeypatch):
    real = svc.map_import_item_to_beer_style

    def flaky(item, source_id):
        if item.name == "Broken":
            raise ValueError("bad row")
        return real(item, source_id)

    monkeypatch.setattr(svc, "map_import_item_to_beer_style", flaky)
    result = svc.bulk_import_beer_styles(
        db_session,
        schemas.BeerStyleBulkImportRequest(
            source_name="Svc Flaky",
            styles=[
                schemas.BeerStyleBulkImportItem(name="Fine"),
                schemas.BeerStyleBulkImportItem(name="Broken"),
            ],
        ),
    )
    assert (result.imported_count, result.skipped_count) == (1, 1)
    assert result.errors == ["Row 2 (Broken): bad row"]
