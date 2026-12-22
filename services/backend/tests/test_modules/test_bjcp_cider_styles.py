"""The BJCP 2025 cider and perry styles: numbers and links, loaded by a refresh.

The 16 styles come from a committed file, not from a page, so loading them
needs no network. The file holds facts only (code, name, category, three
ranges, a link): the guideline's descriptions are the BJCP's and must not be
in the repository.
"""

import json
import re

import pytest

import Database.Models as models
from Services.style_scrapers import bjcp, bjcp_cider
from Services.style_scrapers.refresh import ALL_SOURCES, refresh

CIDER = ("bjcp_cider",)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nothing in these tests may reach out to a guideline site."""

    def boom(url):
        raise AssertionError(f"the refresh tried to fetch {url}")

    monkeypatch.setattr("Services.style_scrapers.refresh.fetch_page", boom)


def _cider_rows(db):
    source = (
        db.query(models.StyleGuidelineSource)
        .filter(models.StyleGuidelineSource.name == bjcp_cider.SOURCE_NAME)
        .one()
    )
    rows = (
        db.query(models.BeerStyle)
        .filter(models.BeerStyle.guideline_source_id == source.id)
        .order_by(models.BeerStyle.style_code, models.BeerStyle.id)
        .all()
    )
    return source, rows


# --------------------------------------------------------------------------
# The committed file
# --------------------------------------------------------------------------


def test_the_file_is_the_sixteen_styles_in_four_categories():
    entries = bjcp_cider.entries()
    assert [entry["style_code"] for entry in entries] == [
        "C1A", "C1B", "C1C", "C1D", "C1E",
        "C2A", "C2B", "C2C", "C2D",
        "C3A", "C3B", "C3C",
        "C4A", "C4B", "C4C", "C4D",
    ]
    assert len({entry["name"] for entry in entries}) == 16
    by_category = {}
    for entry in entries:
        by_category.setdefault(entry["category"], []).append(entry["style_code"][:2])
    assert {name: set(codes) for name, codes in by_category.items()} == {
        "Traditional Cider": {"C1"},
        "Strong Cider": {"C2"},
        "Specialty Cider": {"C3"},
        "Perry": {"C4"},
    }


def test_the_file_holds_facts_only():
    """Codes, names, numbers and links. No field that could carry the text."""
    raw = json.loads(bjcp_cider.DATA_FILE.read_text(encoding="utf-8"))
    for entry in raw:
        assert set(entry) == bjcp_cider.ENTRY_KEYS, entry["name"]
        for key in ("og_min", "og_max", "fg_min", "fg_max", "abv_min", "abv_max"):
            assert isinstance(entry[key], (int, float)), (entry["name"], key)
        for key in ("style_code", "name", "category"):
            # A name, not a sentence.
            assert len(entry[key]) <= 30 and "." not in entry[key], (entry["name"], key)
        code = entry["style_code"]
        assert re.fullmatch(
            rf"https://www\.bjcp\.org/style/2025/{code[:2]}/{code}/[a-z-]+/", entry["url"]
        ), entry["url"]


def test_an_entry_with_any_other_field_is_refused(monkeypatch, tmp_path):
    held = tmp_path / "cider.json"
    held.write_text(
        json.dumps([{**bjcp_cider.entries()[0], "overall_impression": "Text."}]),
        encoding="utf-8",
    )
    monkeypatch.setattr(bjcp_cider, "DATA_FILE", held)
    bjcp_cider.entries.cache_clear()
    try:
        with pytest.raises(ValueError, match="overall_impression"):
            bjcp_cider.entries()
    finally:
        monkeypatch.undo()
        bjcp_cider.entries.cache_clear()


def test_every_range_runs_from_low_to_high():
    for entry in bjcp_cider.entries():
        for figure in ("og", "fg", "abv"):
            assert entry[f"{figure}_min"] < entry[f"{figure}_max"], (entry["name"], figure)


def test_ice_perry_is_stored_as_published():
    """Its OG starts at 1.030, below its own FG range: that is what is printed."""
    ice_perry = next(e for e in bjcp_cider.entries() if e["style_code"] == "C4C")
    assert (ice_perry["og_min"], ice_perry["og_max"]) == (1.030, 1.170)
    assert (ice_perry["fg_min"], ice_perry["fg_max"]) == (1.050, 1.085)
    assert (ice_perry["abv_min"], ice_perry["abv_max"]) == (9, 12)


def test_every_category_heading_makes_a_cider_style():
    from modules.beverage_types import style_beverage_type

    assert {style_beverage_type(e["category"]) for e in bjcp_cider.entries()} == {"cider"}


# --------------------------------------------------------------------------
# Loading them
# --------------------------------------------------------------------------


def test_a_refresh_loads_them_as_cider_styles_of_their_own_source(db_session):
    report = refresh(db_session, sources=CIDER)
    db_session.commit()

    assert report.ok
    assert (report.inserted, report.updated, report.unchanged) == (16, 0, 0)

    source, rows = _cider_rows(db_session)
    assert (source.year, source.abbreviation, source.is_active) == (2025, "BJCP Cider", True)
    assert len(rows) == 16
    assert {row.beverage_type for row in rows} == {"cider"}
    assert {row.is_custom for row in rows} == {False}

    common = rows[0]
    assert (common.style_code, common.name, common.subcategory) == (
        "C1A", "Common Cider", "Traditional Cider",
    )
    assert (float(common.og_min), float(common.og_max)) == (1.045, 1.065)
    assert (float(common.fg_min), float(common.fg_max)) == (0.995, 1.020)
    assert (float(common.abv_min), float(common.abv_max)) == (4.5, 8.0)
    assert common.source_url == "https://www.bjcp.org/style/2025/C1/C1A/common-cider/"


def test_no_style_gets_text_ibu_or_colour(db_session):
    refresh(db_session, sources=CIDER)
    db_session.commit()

    _, rows = _cider_rows(db_session)
    for row in rows:
        for column in (
            "description", "aroma", "appearance", "flavor", "mouthfeel",
            "overall_impression", "comments", "history", "ingredients",
            "comparison", "examples",
            "ibu_min", "ibu_max", "color_min_srm", "color_max_srm",
            "color_min_ebc", "color_max_ebc",
        ):
            assert getattr(row, column) is None, (row.name, column)
        assert row.source_url.startswith("https://www.bjcp.org/style/2025/C")


def test_a_second_refresh_changes_nothing(db_session):
    refresh(db_session, sources=CIDER)
    db_session.commit()
    _, before = _cider_rows(db_session)
    ids = [row.id for row in before]

    report = refresh(db_session, sources=CIDER)
    db_session.commit()

    assert (report.inserted, report.updated, report.unchanged) == (0, 0, 16)
    _, after = _cider_rows(db_session)
    assert [row.id for row in after] == ids
    assert db_session.query(models.StyleGuidelineSource).count() == 1


def test_a_changed_number_is_put_back(db_session):
    refresh(db_session, sources=CIDER)
    db_session.commit()
    _, rows = _cider_rows(db_session)
    rows[0].abv_max = 12
    db_session.commit()

    report = refresh(db_session, sources=CIDER)
    db_session.commit()

    assert (report.inserted, report.updated, report.unchanged) == (0, 1, 15)
    assert float(_cider_rows(db_session)[1][0].abv_max) == 8.0


def test_a_custom_style_under_the_source_is_left_alone(db_session):
    refresh(db_session, sources=CIDER)
    db_session.commit()
    source, _ = _cider_rows(db_session)
    mine = models.BeerStyle(
        guideline_source_id=source.id,
        name="Common Cider",
        is_custom=True,
        beverage_type="cider",
        abv_min=1,
        abv_max=2,
        description="My own notes.",
    )
    db_session.add(mine)
    db_session.commit()
    mine_id = mine.id

    report = refresh(db_session, sources=CIDER)
    db_session.commit()

    assert report.results[0].skipped_custom == 1
    assert (report.inserted, report.updated, report.unchanged) == (0, 0, 16)
    db_session.expire_all()
    kept = db_session.get(models.BeerStyle, mine_id)
    assert (float(kept.abv_min), float(kept.abv_max), kept.description) == (
        1.0, 2.0, "My own notes.",
    )


def test_a_source_row_made_by_a_csv_import_is_completed_and_reused(db_session):
    """Another install's export imported here: the same source, name only."""
    imported = models.StyleGuidelineSource(
        name=bjcp_cider.SOURCE_NAME,
        description=f"Beer style guidelines from {bjcp_cider.SOURCE_NAME}",
        is_active=True,
    )
    db_session.add(imported)
    db_session.flush()
    db_session.add(
        models.BeerStyle(
            guideline_source_id=imported.id, name="Common Cider", style_code="C1A",
            beverage_type="cider", abv_min=4.5, abv_max=8,
        )
    )
    db_session.commit()

    report = refresh(db_session, sources=CIDER)
    db_session.commit()

    source, rows = _cider_rows(db_session)
    assert source.id == imported.id
    assert (source.year, source.abbreviation) == (2025, bjcp_cider.SOURCE_ABBREVIATION)
    assert source.description == bjcp_cider.SOURCE_DESCRIPTION
    assert len(rows) == 16
    assert report.inserted == 15


def test_it_is_part_of_every_refresh():
    assert "bjcp_cider" in ALL_SOURCES


def test_the_bjcp_2021_link_backfill_does_not_count_them(db_session):
    """Two sources: the beer guideline's backfill sees its own rows only."""
    beer_source = models.StyleGuidelineSource(
        name=bjcp.SOURCE_NAME, year=2021, abbreviation="BJCP", is_active=True
    )
    db_session.add(beer_source)
    db_session.flush()
    db_session.add(
        models.BeerStyle(
            guideline_source_id=beer_source.id, name="American Light Lager", is_custom=False
        )
    )
    db_session.commit()

    refresh(db_session, sources=CIDER)
    db_session.commit()
    report = refresh(db_session, sources=("bjcp", "bjcp_cider"))
    db_session.commit()

    by_source = {result.source: result for result in report.results}
    backfill = by_source[bjcp.SOURCE_NAME]
    assert backfill.stale == 0
    assert backfill.total == 1
    assert by_source[bjcp_cider.SOURCE_NAME].unchanged == 16

    cider_source, rows = _cider_rows(db_session)
    assert cider_source.id != beer_source.id
    assert len(rows) == 16
    assert (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.guideline_source_id == beer_source.id)
        .count()
        == 1
    )


def test_a_file_that_cannot_be_read_is_reported_and_stops_nothing_else(
    db_session, monkeypatch
):
    def unreadable():
        raise OSError("bjcp_cider_2025.json is missing")

    monkeypatch.setattr(bjcp_cider, "entries", unreadable)
    beer_source = models.StyleGuidelineSource(name=bjcp.SOURCE_NAME, is_active=True)
    db_session.add(beer_source)
    db_session.commit()

    report = refresh(db_session, sources=("bjcp", "bjcp_cider"))

    assert not report.ok
    assert report.errors == ["BJCP Cider 2025: bjcp_cider_2025.json is missing"]
    assert [result.source for result in report.results] == [bjcp.SOURCE_NAME]
