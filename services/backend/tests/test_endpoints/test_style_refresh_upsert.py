"""The refresh writes styles in place and refuses a half-parsed page (#438).

A style's id is a foreign key from ``recipes`` and it is also its URL, so the
thing these tests exist to pin is that a refresh never moves one.
"""

from pathlib import Path

import pytest

import Database.Models as models
from Services.style_scrapers import ba, wbc
from Services.style_scrapers.refresh import refresh_ba, refresh_bjcp, refresh_wbc
from Services.style_scrapers.upsert import ParseTooThin

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def ba_html():
    return (FIXTURES / "ba_styles_2026.html").read_text(encoding="utf-8")


@pytest.fixture
def wbc_html():
    return (FIXTURES / "wbc_styles_2026.html").read_text(encoding="utf-8")


def _source(db, name, **kwargs):
    source = models.StyleGuidelineSource(name=name, is_active=True, **kwargs)
    db.add(source)
    db.flush()
    return source


def _style(db, source, name, **kwargs):
    style = models.BeerStyle(
        guideline_source_id=source.id, name=name, is_custom=False, **kwargs
    )
    db.add(style)
    db.flush()
    return style


# --------------------------------------------------------------------------
# Brewers Association
# --------------------------------------------------------------------------


def test_refresh_fills_in_a_style_that_had_no_text(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025", year=2025, abbreviation="BA")
    style = _style(
        db_session,
        source,
        "New Zealand-Style India Pale Ale",
        style_code="None",
        og_min=1.060,
        og_max=1.070,
    )
    style_id = style.id

    result = refresh_ba(db_session, ba_html)
    db_session.flush()

    assert style.id == style_id
    assert style.description and "Color: Straw to gold" in style.description
    assert style.appearance.startswith("Color: Straw to gold")
    assert style.aroma.startswith("Malt aroma and flavor:")
    assert style.flavor.startswith("Bitterness:")
    assert style.mouthfeel == "Medium-low to medium with a dry finish"
    assert style.comments.startswith("Diacetyl and DMS")
    assert style.source_url == f"{ba.PAGE_URL}#936"
    # The literal string "None" an older import left behind is cleared.
    assert style.style_code is None
    assert result.updated == 1
    assert result.inserted == 3


def test_refresh_renames_the_source_to_the_edition_it_just_read(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025", year=2025, abbreviation="BA")
    source_id = source.id

    refresh_ba(db_session, ba_html)
    db_session.flush()

    assert source.id == source_id
    assert source.name == "Brewers Association 2026"
    assert source.year == 2026


def test_refresh_leaves_the_other_brewers_association_source_alone(db_session, ba_html):
    """"Brewers Association 2021" holds 3 styles on live and is not this one."""
    old = _source(db_session, "Brewers Association 2021", year=2021, abbreviation="BA")
    _source(db_session, "Brewers Association 2025", year=2025, abbreviation="BA")

    refresh_ba(db_session, ba_html)
    db_session.flush()

    assert old.name == "Brewers Association 2021"
    assert old.year == 2021


def test_refresh_adds_the_styles_that_have_text_but_no_numbers(db_session, ba_html):
    """The old scraper dropped them for having no OG/ABV/IBU/SRM."""
    _source(db_session, "Brewers Association 2025")

    refresh_ba(db_session, ba_html)
    db_session.flush()

    coffee = (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.name == "Coffee Beer")
        .one()
    )
    assert coffee.description
    assert coffee.og_min is None
    assert coffee.ibu_max is None


def test_a_recipe_still_points_at_the_same_style_after_a_refresh(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025")
    style = _style(db_session, source, "New Zealand-Style India Pale Ale")
    recipe = models.Recipes(name="Hazy thing", style_id=style.id)
    db_session.add(recipe)
    db_session.flush()
    style_id, recipe_id = style.id, recipe.id

    refresh_ba(db_session, ba_html)
    db_session.flush()
    db_session.expire_all()

    recipe = db_session.get(models.Recipes, recipe_id)
    assert recipe.style_id == style_id
    assert db_session.get(models.BeerStyle, style_id).name == (
        "New Zealand-Style India Pale Ale"
    )


def test_a_second_refresh_changes_nothing(db_session, ba_html):
    _source(db_session, "Brewers Association 2025")

    first = refresh_ba(db_session, ba_html)
    db_session.flush()
    second = refresh_ba(db_session, ba_html)
    db_session.flush()

    assert first.inserted == 4
    assert second.inserted == 0
    assert second.updated == 0
    assert second.unchanged == 4


def test_a_custom_style_is_never_touched(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025")
    custom = models.BeerStyle(
        guideline_source_id=source.id,
        name="New Zealand-Style India Pale Ale",
        is_custom=True,
        description="My own notes, please leave them alone",
    )
    db_session.add(custom)
    db_session.flush()

    result = refresh_ba(db_session, ba_html)
    db_session.flush()

    assert custom.description == "My own notes, please leave them alone"
    assert custom.source_url is None
    assert result.skipped_custom == 1
    # The scraped style is added alongside it rather than overwriting it.
    assert result.inserted == 4


def test_the_fact_check_fields_survive_a_refresh(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025")
    style = _style(
        db_session,
        source,
        "German-Style Pilsener",
        fact_check_status="verified",
        fact_check_notes="checked against the printed guidelines",
        verified_by="alice",
    )

    refresh_ba(db_session, ba_html)
    db_session.flush()

    assert style.fact_check_status == "verified"
    assert style.fact_check_notes == "checked against the printed guidelines"
    assert style.verified_by == "alice"
    assert style.description  # ... and it did get its text


def test_a_short_parse_refuses_to_write_anything(db_session, ba_html):
    """A challenge page or changed markup must not blank every row."""
    source = _source(db_session, "Brewers Association 2025")
    for index in range(20):
        _style(db_session, source, f"Style {index}", description="text we must keep")
    db_session.flush()

    stripped = "<html><body><h1>Just a moment...</h1></body></html>"
    with pytest.raises(ParseTooThin) as excinfo:
        refresh_ba(db_session, stripped)

    assert "no styles at all" in str(excinfo.value)
    rows = (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.guideline_source_id == source.id)
        .all()
    )
    assert len(rows) == 20
    assert all(row.description == "text we must keep" for row in rows)


def test_a_page_missing_most_of_its_styles_refuses_to_write(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025")
    for index in range(20):
        _style(db_session, source, f"Style {index}", description="text we must keep")
    db_session.flush()

    with pytest.raises(ParseTooThin) as excinfo:
        refresh_ba(db_session, ba_html)  # 4 styles against 20 stored

    assert "refusing to write" in str(excinfo.value)


def test_force_writes_a_short_parse_anyway(db_session, ba_html):
    source = _source(db_session, "Brewers Association 2025")
    for index in range(20):
        _style(db_session, source, f"Style {index}", description="text")
    db_session.flush()

    result = refresh_ba(db_session, ba_html, force=True)
    db_session.flush()

    assert result.inserted == 4
    assert result.stale == 20


# --------------------------------------------------------------------------
# World Beer Cup
# --------------------------------------------------------------------------


def test_wbc_refresh_fills_a_style_the_page_still_lists(db_session, wbc_html):
    source = _source(db_session, "World Beer Cup 2026", year=2026, abbreviation="WBC")
    style = _style(
        db_session,
        source,
        "New Zealand-Style India Pale Ale",
        style_code="65",
        subcategory="Ale Styles",
        aroma="Malt: Low to medium intensity malt attributes are present in aroma "
        "and \ufb02avor",
        mouthfeel="Fruity esters are low to high, acceptable but not essential.",
        comments="Medium-high to very high",
        description="Color: Straw to gold",
    )
    style_id = style.id

    result = refresh_wbc(db_session, wbc_html)
    db_session.flush()

    assert style.id == style_id
    assert style.source_url == f"{wbc.PAGE_URL}#65"
    assert style.appearance.startswith("Color: Straw to gold")
    assert style.flavor.startswith("Bitterness: Medium-high to very high")
    assert style.mouthfeel == "Medium-low to medium with a dry finish"
    assert "\ufb02" not in style.aroma
    # The category wording the Beer Styles page filters on is left as it was.
    assert style.subcategory == "Ale Styles"
    assert result.updated == 1
    assert result.inserted == 0


def test_wbc_refresh_adds_nothing(db_session, wbc_html):
    """193 styles on the page, and it must not create a single row (option A)."""
    source = _source(db_session, "World Beer Cup 2026")
    _style(db_session, source, "New Zealand-Style India Pale Ale", style_code="65")
    db_session.flush()

    refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()

    rows = (
        db_session.query(models.BeerStyle)
        .filter(models.BeerStyle.guideline_source_id == source.id)
        .all()
    )
    assert len(rows) == 1


def test_wbc_relabels_a_category_row_and_links_it(db_session, wbc_html):
    """A row named after a category the page has split keeps its own text."""
    source = _source(db_session, "World Beer Cup 2026")
    style = _style(
        db_session,
        source,
        "Classic India Pale Ale",
        style_code="112",
        description=(
            "Body: Medium-low to medium\n\nNotes: Sugar adjuncts may be used."
        ),
        aroma="Malt: Medium-low to medium malt attributes in aroma and \ufb02avor",
        mouthfeel="Fruity esters are low to high.",
        comments="Medium-high to very high",
    )

    refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()

    assert style.source_url == f"{wbc.PAGE_URL}#112"
    assert style.style_code == "112"
    # Body and the notes were only in description, where the page never showed
    # them; now they are under their own headings.
    assert style.mouthfeel == "Medium-low to medium"
    assert style.comments == "Sugar adjuncts may be used."
    assert style.flavor.startswith("Bitterness: Medium-high to very high")
    assert "Fermentation character: Fruity esters are low to high." in style.flavor
    assert "\ufb02" not in style.aroma


def test_wbc_follows_a_renumbered_style_to_its_new_anchor(db_session, wbc_html):
    """Biere de Garde was 74; there is no 74 on the page any more."""
    source = _source(db_session, "World Beer Cup 2026")
    style = _style(
        db_session, source, "French-Style Biere de Garde", style_code="74"
    )

    refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()

    assert style.style_code == "77b"
    assert style.source_url == f"{wbc.PAGE_URL}#77b"


def test_wbc_links_the_page_itself_when_a_name_is_gone(db_session, wbc_html):
    """Better a working page link than a fragment that goes nowhere."""
    source = _source(db_session, "World Beer Cup 2026")
    style = _style(
        db_session,
        source,
        "A Style The Page No Longer Has",
        style_code="999",
        description="Body: Medium\n\nNotes: Keep me.",
    )

    refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()

    assert style.source_url == wbc.PAGE_URL
    assert style.style_code == "999"
    assert style.mouthfeel == "Medium"


def test_wbc_refresh_is_skipped_when_there_is_no_such_source(db_session, wbc_html):
    assert refresh_wbc(db_session, wbc_html) is None


def test_a_second_wbc_refresh_changes_nothing(db_session, wbc_html):
    source = _source(db_session, "World Beer Cup 2026")
    _style(
        db_session,
        source,
        "Classic India Pale Ale",
        style_code="112",
        description="Body: Medium-low to medium\n\nNotes: Sugar adjuncts may be used.",
        aroma="Malt: Medium-low malt attributes\nHop: High to very high",
        mouthfeel="Fruity esters are low to high.",
        comments="Medium-high to very high",
    )
    _style(db_session, source, "New Zealand-Style India Pale Ale", style_code="65")
    db_session.flush()

    first = refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()
    second = refresh_wbc(db_session, wbc_html, force=True)
    db_session.flush()

    assert first.updated == 2
    assert second.updated == 0
    assert second.unchanged == 2


# --------------------------------------------------------------------------
# BJCP
# --------------------------------------------------------------------------


def test_bjcp_backfill_sets_the_link_and_nothing_else(db_session):
    source = _source(db_session, "BJCP 2021", year=2021, abbreviation="BJCP")
    style = _style(
        db_session,
        source,
        "American Light Lager",
        style_code="1A",
        description="Highly carbonated, very light-bodied beer.",
        aroma="Little to no malt aroma",
        mouthfeel="Very light body",
    )

    result = refresh_bjcp(db_session)
    db_session.flush()

    assert style.source_url == (
        "https://www.bjcp.org/style/2021/1/1A/american-light-lager/"
    )
    assert style.description == "Highly carbonated, very light-bodied beer."
    assert style.aroma == "Little to no malt aroma"
    assert style.mouthfeel == "Very light body"
    assert result.updated == 1


def test_bjcp_backfill_matches_on_the_style_code_when_the_name_differs(db_session):
    source = _source(db_session, "BJCP 2021")
    style = _style(db_session, source, "American Light Lager (renamed)", style_code="1A")

    refresh_bjcp(db_session)
    db_session.flush()

    assert style.source_url.endswith("/1A/american-light-lager/")


def test_bjcp_backfill_is_skipped_when_there_is_no_such_source(db_session):
    assert refresh_bjcp(db_session) is None


def test_a_second_bjcp_backfill_changes_nothing(db_session):
    source = _source(db_session, "BJCP 2021")
    _style(db_session, source, "American Light Lager", style_code="1A")
    db_session.flush()

    first = refresh_bjcp(db_session)
    db_session.flush()
    second = refresh_bjcp(db_session)

    assert first.updated == 1
    assert second.updated == 0
    assert second.unchanged == 1
