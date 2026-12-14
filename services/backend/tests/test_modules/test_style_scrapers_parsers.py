"""The BA and WBC guideline parsers, against saved pages (#438).

The fixtures are trimmed excerpts of the real pages (see
``tests/fixtures/rebuild_style_fixtures.py``). The expected values below were
read off the pages on 2026-10-25 and cross-checked against the figures already
in the database for the same styles, which match exactly.
"""

from pathlib import Path

import pytest

from Services.style_scrapers import ba, wbc
from Services.style_scrapers.text import normalise

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(scope="module")
def ba_page():
    return ba.parse((FIXTURES / "ba_styles_2026.html").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def wbc_page():
    return wbc.parse((FIXTURES / "wbc_styles_2026.html").read_text(encoding="utf-8"))


def _by_name(result, name):
    for style in result.styles:
        if style.name == name:
            return style
    raise AssertionError(f"{name!r} not parsed; got {[s.name for s in result.styles]}")


# --------------------------------------------------------------------------
# Brewers Association
# --------------------------------------------------------------------------


def test_ba_reads_every_field_of_a_style(ba_page):
    style = _by_name(ba_page, "New Zealand-Style India Pale Ale")

    assert style.color == "Straw to gold"
    assert style.clarity == (
        "Chill haze is acceptable at low temperatures. Hop haze is allowable "
        "at any temperature."
    )
    assert style.malt_aroma_flavor == (
        "Low to medium intensity malt attributes are present in aroma and flavor"
    )
    assert style.hop_aroma_flavor.startswith("High to intense, exhibiting attributes")
    assert style.bitterness == "Medium-high to very high"
    assert style.fermentation_characteristics == (
        "Fruity esters are low to high, acceptable but not essential."
    )
    assert style.body == "Medium-low to medium with a dry finish"
    assert style.additional_notes.startswith("Diacetyl and DMS should not be present.")
    assert style.has_text


def test_ba_reads_every_number_of_a_style(ba_page):
    style = _by_name(ba_page, "New Zealand-Style India Pale Ale")

    assert (style.og.min, style.og.max) == (1.060, 1.070)
    assert (style.fg.min, style.fg.max) == (1.010, 1.016)
    # The page gives alcohol by weight first, by volume in brackets; we store
    # volume, which is what the database holds for this style.
    assert (style.abv.min, style.abv.max) == (6.30, 7.50)
    assert (style.ibu.min, style.ibu.max) == (50, 70)
    assert (style.srm.min, style.srm.max) == (3, 8)
    assert (style.ebc.min, style.ebc.max) == (6, 16)


def test_ba_deep_links_to_the_style_on_the_page(ba_page):
    style = _by_name(ba_page, "New Zealand-Style India Pale Ale")
    assert style.source_url == f"{ba.PAGE_URL}#936"
    # The anchor is the site's post id, not a code a brewer would recognise.
    assert style.style_code is None


def test_ba_reads_the_origin_heading_and_derives_the_category(ba_page):
    nz = _by_name(ba_page, "New Zealand-Style India Pale Ale")
    assert nz.origin == "Other Origin Ale Styles"
    assert nz.category == "Ale"

    pilsener = _by_name(ba_page, "German-Style Pilsener")
    assert pilsener.origin == "German Origin Lager Styles"
    assert pilsener.category == "Lager"

    coffee = _by_name(ba_page, "Coffee Beer")
    assert coffee.origin == "All Origin Hybrid/Mixed Lagers or Ale"
    assert coffee.category == "Hybrid/Mixed"


def test_ba_open_ended_colour_has_a_minimum_and_no_maximum(ba_page):
    """"40+(80+ EBC)" is a floor, not a range, and not a missing value."""
    stout = _by_name(ba_page, "Classic Irish-Style Dry Stout")
    assert stout.color == "Black"
    assert (stout.srm.min, stout.srm.max) == (40, None)
    assert (stout.ebc.min, stout.ebc.max) == (80, None)
    # The rest of its numbers are ordinary ranges.
    assert (stout.ibu.min, stout.ibu.max) == (30, 40)


def test_ba_keeps_a_style_that_has_text_but_no_numbers(ba_page):
    """The old scraper required one of OG/ABV/IBU/SRM and dropped 26 styles."""
    coffee = _by_name(ba_page, "Coffee Beer")
    assert coffee.has_text
    assert coffee.additional_notes
    for empty in (coffee.og, coffee.fg, coffee.abv, coffee.ibu, coffee.srm, coffee.ebc):
        assert empty.min is None and empty.max is None
        assert not empty


def test_ba_page_has_no_headings_we_fail_to_map(ba_page):
    assert ba_page.unknown_headings == set()
    assert ba_page.unnamed_blocks == 0
    assert ba_page.without_text == 0
    assert len(ba_page.styles) == 4


# --------------------------------------------------------------------------
# World Beer Cup
# --------------------------------------------------------------------------


def test_wbc_reads_a_style_that_stands_alone(wbc_page):
    style = _by_name(wbc_page, "New Zealand-Style India Pale Ale")
    assert style.style_code == "65"
    assert style.source_url == f"{wbc.PAGE_URL}#65"
    assert style.category == "Ale"
    assert style.origin == "Hybrid or Other Origin Categories"
    assert style.color == "Straw to gold"
    assert (style.ibu.min, style.ibu.max) == (50, 70)


def test_wbc_reads_a_sub_style_under_a_category(wbc_page):
    style = _by_name(wbc_page, "American-Style India Pale Ale")
    assert style.style_code == "112a"
    assert style.source_url.endswith("#112a")
    assert style.body


def test_wbc_expands_the_ligatures_the_page_carries(wbc_page):
    """The page writes "flavor" with an fl ligature; the database must not."""
    style = _by_name(wbc_page, "New Zealand-Style India Pale Ale")
    assert "flavor" in style.malt_aroma_flavor
    assert "floral" in style.hop_aroma_flavor
    for ligature in ("\ufb01", "\ufb02", "\ufb00"):
        assert ligature not in (style.malt_aroma_flavor + style.hop_aroma_flavor)


def test_wbc_reports_category_headings_that_have_no_text_of_their_own(wbc_page):
    """A category with sub-styles describes none itself, but can be linked to."""
    heading = wbc_page.heading_for("Classic India Pale Ale")
    assert heading is not None
    assert heading.anchor == "112"
    assert heading.has_text is False
    assert heading.url == f"{wbc.PAGE_URL}#112"
    # ... and it is not offered as a style, because it has nothing to say.
    assert wbc_page.style_for("Classic India Pale Ale") is None


def test_wbc_prefers_the_heading_that_carries_the_text(wbc_page):
    """"Specialty Saison" is both category 77 and sub-style 77a."""
    heading = wbc_page.heading_for("Specialty Saison")
    assert heading.anchor == "77a"
    assert heading.has_text is True


def test_wbc_follows_a_renumbered_style_by_name(wbc_page):
    """Biere de Garde was category 74; the 2026 page has no 74 at all."""
    assert not any(heading.anchor == "74" for heading in wbc_page.headings)
    heading = wbc_page.heading_for("French-Style Biere de Garde")
    assert heading.anchor == "77b"


def test_wbc_duplicate_anchors_do_not_become_duplicate_styles(wbc_page):
    """The site emits id='70' three times and repeats 70a/70b/70c with it."""
    assert wbc_page.duplicate_anchors == 8
    names = [style.name for style in wbc_page.styles]
    assert len(names) == len(set(names))
    anchors = [heading.anchor for heading in wbc_page.headings]
    assert len(anchors) == len(set(anchors))
    hefeweizen = [n for n in names if n == "South German-Style Hefeweizen"]
    assert len(hefeweizen) == 1


def test_wbc_reads_the_cider_only_headings(wbc_page):
    cider = _by_name(wbc_page, "Tannic Cider")
    assert cider.category == "Cider"
    assert cider.apple_aroma_flavor
    assert cider.tannin


def test_wbc_reads_a_cider_abv_from_the_notes_when_the_stats_are_empty(wbc_page):
    """#443: the ciders give no statistics; the alcohol is a line in the notes.

    "Alcohol by Weight (Volume): 2.30-7.89% (3.00%-10.00%)" -- by volume is the
    figure in brackets, the same as everywhere else on the page.
    """
    cider = _by_name(wbc_page, "Tannic Cider")

    assert (cider.abv.min, cider.abv.max) == (3.0, 10.0)
    # The sentence is still in the notes; reading the numbers took nothing away.
    assert "Alcohol by Weight (Volume)" in cider.additional_notes
    # And the block really was empty: nothing else was invented for it.
    for empty in (cider.og, cider.fg, cider.ibu, cider.srm, cider.ebc):
        assert not empty


def test_wbc_open_ended_abv_has_a_minimum_and_no_maximum(wbc_page):
    """#443: "6.4%+ (8%+)" is a floor of 8% by volume, not a missing value."""
    strong = _by_name(wbc_page, "Other Strong Beer")

    assert strong.style_code == "21a"
    assert (strong.abv.min, strong.abv.max) == (8.0, None)
    # "Varies with style" for the rest is still nothing, not a number.
    for empty in (strong.og, strong.fg, strong.ibu, strong.srm, strong.ebc):
        assert not empty


def test_wbc_statistics_block_wins_over_a_figure_in_the_prose(wbc_page):
    """The notes are only read when the block gave no alcohol at all."""
    wheat_wine = _by_name(wbc_page, "American-Style Wheat Wine Ale")
    assert (wheat_wine.abv.min, wheat_wine.abv.max) == (8.50, 12.20)
    # ... and its open-ended colour, "5+(10+ EBC)", is unchanged by #443.
    assert (wheat_wine.srm.min, wheat_wine.srm.max) == (5, None)


def test_wbc_open_ended_abv_written_with_a_sign(wbc_page):
    """#443: ">6.4% (>8.0%)" is a floor and "<0.5% abv" a ceiling, as "8%+" is.

    These two shapes sit on the same 2026 page as "6.4%+ (8%+)" and also came
    out NULL. The open end stays NULL; it is not filled with 0.
    """
    barrel = _by_name(wbc_page, "Wood- and Barrel-Aged Strong Beer")
    assert (barrel.abv.min, barrel.abv.max) == (8.0, None)

    non_alcohol = _by_name(wbc_page, "Classic Non-Alcohol Ale or Lager")
    assert (non_alcohol.abv.min, non_alcohol.abv.max) == (None, 0.5)
    for empty in (non_alcohol.og, non_alcohol.fg, non_alcohol.ibu, non_alcohol.srm):
        assert not empty


@pytest.mark.parametrize(
    "text,expected",
    [
        # The strings quoted in #443, 2026 edition.
        ("6.4%+ (8%+)", (8.0, None)),
        ("2.30-7.89% (3.00%-10.00%)", (3.0, 10.0)),
        ("6.4%+ (8.5%+) ", (8.5, None)),
        ("3.20%-4.70% (4.00%-6.00%)", (4.0, 6.0)),
        # A ceiling that is itself open-ended keeps the range it states.
        ("5.50%-10.25%+ (7%-13%+)", (7.0, 13.0)),
        # The other open ends on the 2026 page, written with a sign.
        (">6.4% (>8.0%)", (8.0, None)),
        (">5.6% (>7.1%)", (7.1, None)),
        ("<0.4% abw (<0.5% abv)", (None, 0.5)),
        # The 2027 edition, which the World Beer Cup URL serves now: one
        # figure for the ciders, open ends in words, and the stray hyphens of
        # a half-filled "low-high" template.
        ("3.0%-10.0%", (3.0, 10.0)),
        ("6.4% or higher- (8% or higher-)", (8.0, None)),
        ("Greater than 5.6%- (-Greater than 7.1%)", (7.1, None)),
        ("Greater than 6.4%- (Greater than 8.0%-)", (8.0, None)),
        (".4% or Lower- (.5% or Lower-)", (None, 0.5)),
        ("Varies with style- (-)", (None, None)),
        # En and em dashes, and spaces around them.
        ("3.20%–4.70% (4.00%–6.00%)", (4.0, 6.0)),
        ("3.20 % — 4.70 % (4.00 % — 6.00 %)", (4.0, 6.0)),
        # "to" instead of a dash.
        ("3.20% to 4.70% (4.00% to 6.00%)", (4.0, 6.0)),
        ("3% to 10%", (3.0, 10.0)),
        ("up to 0.5%", (None, 0.5)),
        # A word that only ends in "over" is not a sign.
        ("Moreover 8%", (None, None)),
        # Decimal commas.
        ("3,20%-4,70% (4,00%-6,00%)", (4.0, 6.0)),
        ("3,0 % to 10,0 %", (3.0, 10.0)),
        ("6,4%+ (8,5%+)", (8.5, None)),
        # A lone figure does not say which end it is.
        ("5%", (None, None)),
        # An unreadable volume figure must not fall back to the weight one.
        ("2.30-7.89% (3%)", (None, None)),
        ("Varies with style", (None, None)),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_abv_shapes(text, expected):
    from Services.style_scrapers.models import StyleRange

    parsed = StyleRange.parse_abv(text)
    assert (parsed.min, parsed.max) == expected


def test_prose_abv_does_not_replace_one_the_statistics_gave():
    """Unit-level, for the order of precedence the WBC parser relies on."""
    from bs4 import BeautifulSoup

    from Services.style_scrapers.blocks import read_abv_from_prose
    from Services.style_scrapers.models import ScrapedStyle, StyleRange

    prose = BeautifulSoup(
        "<ul><li><strong>Additional notes:</strong> Dry."
        "<p><strong>Alcohol by Weight (Volume):</strong> 2.30-7.89% (3.00%-10.00%)</p>"
        "</li></ul>",
        "html.parser",
    ).find_all("li")

    already = ScrapedStyle(name="Has statistics", abv=StyleRange(4.0, 6.0))
    read_abv_from_prose(prose, already)
    assert (already.abv.min, already.abv.max) == (4.0, 6.0)

    empty = ScrapedStyle(name="Has none")
    read_abv_from_prose(prose, empty)
    assert (empty.abv.min, empty.abv.max) == (3.0, 10.0)


def test_prose_abv_in_the_2027_cider_markup():
    """The 2027 ciders say "Alcohol by Volume (ABV)" inside ``<em>`` tags."""
    from bs4 import BeautifulSoup

    from Services.style_scrapers.blocks import read_abv_from_prose
    from Services.style_scrapers.models import ScrapedStyle

    prose = BeautifulSoup(
        "<ul><li><strong>Additional notes:</strong> Dry."
        "<p><strong><em>Final Gravity:</em></strong><em> &lt; 1.007 (&lt;1.8% RS)</em></p>"
        "<p><strong><em>Alcohol by Volume (ABV):</em></strong><em> 3.0%-10.0%</em></p>"
        "</li></ul>",
        "html.parser",
    ).find_all("li")

    cider = ScrapedStyle(name="Tannic Cider (Dry)")
    read_abv_from_prose(prose, cider)
    assert (cider.abv.min, cider.abv.max) == (3.0, 10.0)


def test_wbc_page_has_no_headings_we_fail_to_map(wbc_page):
    assert wbc_page.unknown_headings == set()
    assert wbc_page.unnamed_blocks == 0
    assert wbc_page.without_text == 0


# --------------------------------------------------------------------------
# A page that comes back wrong
# --------------------------------------------------------------------------


def test_a_page_without_style_blocks_parses_to_nothing(ba_page):
    """Not an exception: the guard in upsert.check_parse is what refuses."""
    result = ba.parse("<html><body><h1>Access denied</h1></body></html>")
    assert result.styles == []


def test_normalise_drops_padding_and_keeps_missing_fields_missing():
    assert normalise("  Straw to   gold\t\t ") == "Straw to gold"
    # A non-breaking space is still nothing worth storing.
    assert normalise("\u00a0") is None
    assert normalise("") is None
    assert normalise(None) is None
    assert normalise("Low to medium intensity malt attributes") == (
        "Low to medium intensity malt attributes"
    )
