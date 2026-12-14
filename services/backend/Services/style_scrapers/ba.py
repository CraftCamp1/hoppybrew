"""Brewers Association beer style guidelines.

Page shape (2026 edition, measured 2026-10-25)::

    <section id="beer-styles">
      <div class="beer-style-group">
        <h2 class="origin block-heading">British Origin Ale Styles</h2>
        <div class="beer-style">
          <ul class="list-with-heading" id="936">      <- anchor = deep link
            <li>New Zealand-Style India Pale Ale</li>  <- name
            <li><strong>Color:</strong> Straw to gold</li>
            ... Clarity, Perceived Malt/Hop Aroma & Flavor, Perceived
                Bitterness, Fermentation Characteristics, Body,
                Additional notes
          </ul>
          <ul class="horizontal wider">                <- vital statistics
            <li><strong>Original Gravity (deg Plato)</strong> 1.06-1.07 ...</li>
            ...
          </ul>
        </div>
        ... more origins and styles in the same group ...

The old ``scripts/scrape_ba_styles.py`` flattened all of that with
``get_text()`` and kept only the numbers, which is why every BA row in the
database has no prose. This reads the blocks instead, so a style that has
text but no numbers (Coffee Beer, Rye Beer, the other open categories) is
kept rather than dropped.
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from .blocks import ParseResult, category_from_origin, read_number_fields, read_text_fields
from .models import ScrapedStyle
from .text import normalise

PAGE_URL = (
    "https://www.brewersassociation.org/edu/"
    "brewers-association-beer-style-guidelines/"
)
SOURCE_NAME = "Brewers Association 2026"
SOURCE_YEAR = 2026
SOURCE_ABBREVIATION = "BA"
# Shown next to the style title on the detail page.
SOURCE_LABEL = "Brewers Association 2026 Beer Style Guidelines"


def parse(html: str) -> ParseResult:
    """Parse the guidelines page into styles."""
    soup = BeautifulSoup(html, "html.parser")
    result = ParseResult()
    seen_anchors: set[str] = set()
    origin = None

    for element in soup.find_all(["h2", "div"]):
        classes = element.get("class") or []
        if element.name == "h2" and "origin" in classes:
            origin = normalise(element.get_text())
            continue
        if element.name != "div" or "beer-style" not in classes:
            continue

        prose = element.find("ul", class_="list-with-heading")
        if prose is None:
            continue
        anchor = prose.get("id") or ""
        if not anchor.isdigit():
            # The table of contents reuses the class with a named id.
            continue
        if anchor in seen_anchors:
            result.duplicate_anchors += 1
            continue

        items = prose.find_all("li", recursive=False)
        name = None
        for item in items:
            if item.find("strong") is None:
                name = normalise(item.get_text())
                break
        if not name:
            result.unnamed_blocks += 1
            continue

        style = ScrapedStyle(
            name=name,
            source_url=f"{PAGE_URL}#{anchor}",
            # The anchor is the site's own post id, not a code a brewer would
            # recognise, so it stays out of style_code and only forms the link.
            style_code=None,
            origin=origin,
            category=category_from_origin(origin),
        )
        read_text_fields(items, style, result)

        numbers = element.find("ul", class_="horizontal")
        if numbers is not None:
            read_number_fields(numbers.find_all("li"), style, result)

        seen_anchors.add(anchor)
        result.styles.append(style)

    return result
