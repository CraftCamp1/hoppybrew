"""World Beer Cup beer style guidelines.

Page shape (2026 edition, measured 2026-10-25)::

    <h2 id='group-1'>Ale Style</h2>              <- table of contents, where
    <div class='beer-style-toc-group'>              the category lives
      <a href='#65'>65. New Zealand-Style India Pale Ale</a>
      <a href='#112'>112. Classic India Pale Ale</a>
        <a href='#112a'>a. American-Style India Pale Ale</a>
    ...
    <div class="beer-descriptions">
      <h3 id='65' class='beer-style-heading'>65. New Zealand-Style India Pale Ale</h3>
      <div class='beer-style-descriptors'>
        <ul class='simple'>   ... Color, Clarity, Perceived ... , Body, notes
        <ul class='horizontal'> ... the vital statistics
      </div>
      <h3 id='112' class='beer-style-heading'>112. Classic India Pale Ale</h3>
      <h4 class='sub-style-heading' id='112a'>a. American-Style India Pale Ale</h4>
      <div class='beer-style-descriptors'> ... </div>

Two things to know about this page:

- A category that has lettered sub-styles carries no text of its own. The
  database holds 27 rows named after such a category (they came from the PDF,
  which described them as one style), so the parser also reports every
  heading, with or without text, for the refresh to link them to.
- The site emits ``id='70'`` three times, on three different headings, and
  repeats the whole 70a/70b/70c block three times. First occurrence wins here,
  so the duplicates cannot turn into duplicate styles.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from bs4 import BeautifulSoup

from .blocks import (
    ParseResult,
    category_from_origin,
    read_abv_from_prose,
    read_number_fields,
    read_text_fields,
)
from .models import ScrapedStyle
from .text import normalise

PAGE_URL = "https://www.worldbeercup.org/compete/beer-styles/"
SOURCE_NAME = "World Beer Cup 2026"
SOURCE_YEAR = 2026
SOURCE_ABBREVIATION = "WBC"
SOURCE_LABEL = "World Beer Cup 2026 Style Guidelines"

# "65. Name" for a category, "a. Name" for a sub-style.
_HEADING_PREFIX = re.compile(r"^(?:\d+|[a-z])\.\s*")


@dataclass
class Heading:
    """A heading on the page, whether or not it describes a style itself."""

    anchor: str
    name: str
    category: Optional[str] = None
    origin: Optional[str] = None
    has_text: bool = False

    @property
    def url(self) -> str:
        return f"{PAGE_URL}#{self.anchor}"


@dataclass
class WbcPage(ParseResult):
    """Styles with text, plus every heading on the page."""

    headings: list = field(default_factory=list)

    def heading_for(self, name: str) -> Optional[Heading]:
        """The heading a style name belongs to, preferring one with text.

        A handful of names appear twice - once as a category heading and once
        as its only sub-style - and the one carrying the prose is the one worth
        linking to.
        """
        wanted = _match_key(name)
        fallback = None
        for heading in self.headings:
            if _match_key(heading.name) != wanted:
                continue
            if heading.has_text:
                return heading
            if fallback is None:
                fallback = heading
        return fallback

    def style_for(self, name: str) -> Optional[ScrapedStyle]:
        wanted = _match_key(name)
        for style in self.styles:
            if _match_key(style.name) == wanted:
                return style
        return None


def _match_key(name: str | None) -> str:
    return " ".join((name or "").lower().split())


def heading_name(raw: str | None) -> Optional[str]:
    """Strip the "65. " / "a. " numbering a heading carries."""
    text = normalise(raw)
    if not text:
        return None
    return _HEADING_PREFIX.sub("", text).strip() or None


def _toc_index(soup: BeautifulSoup) -> dict:
    """Map every anchor in the table of contents to ``(category, origin)``.

    The group heading gives the category ("Ale Style"); the ``li.origin``
    above a run of entries gives the origin ("Belgian and French Origin
    Categories"). Neither appears next to the style's own text further down
    the page, so they have to be read here.
    """
    index: dict = {}
    group = None
    for element in soup.find_all(["h2", "div"]):
        if element.name == "h2" and (element.get("id") or "").startswith("group"):
            group = category_from_origin(normalise(element.get_text()))
            continue
        classes = element.get("class") or []
        if element.name != "div" or "beer-style-toc-group" not in classes:
            continue
        origin = None
        for node in element.find_all(["li", "a"]):
            node_classes = node.get("class") or []
            if node.name == "li" and "origin" in node_classes:
                origin = normalise(node.get_text())
                continue
            if node.name == "a" and node.get("href", "").startswith("#"):
                anchor = node["href"].lstrip("#")
                if anchor:
                    index.setdefault(anchor, (group, origin))
    return index


def parse(html: str) -> WbcPage:
    """Parse the style guidelines page."""
    soup = BeautifulSoup(html, "html.parser")
    page = WbcPage()
    toc = _toc_index(soup)
    seen_anchors: set[str] = set()

    nodes = soup.find_all(["h3", "h4", "div"])
    for index, element in enumerate(nodes):
        classes = element.get("class") or []
        is_heading = element.name in ("h3", "h4") and (
            "beer-style-heading" in classes or "sub-style-heading" in classes
        )
        if not is_heading:
            continue

        anchor = element.get("id") or ""
        name = heading_name(element.get_text())
        if not name:
            page.unnamed_blocks += 1
            continue
        if anchor in seen_anchors:
            page.duplicate_anchors += 1
            continue

        descriptors = None
        for following in nodes[index + 1:]:
            following_classes = following.get("class") or []
            if following.name in ("h3", "h4") and (
                "beer-style-heading" in following_classes
                or "sub-style-heading" in following_classes
            ):
                break
            if following.name == "div" and "beer-style-descriptors" in following_classes:
                descriptors = following
                break

        category, origin = toc.get(anchor, (None, None))
        heading = Heading(
            anchor=anchor,
            name=name,
            category=category,
            origin=origin,
            has_text=descriptors is not None,
        )
        page.headings.append(heading)
        if anchor:
            seen_anchors.add(anchor)
        if descriptors is None:
            continue

        style = ScrapedStyle(
            name=name,
            source_url=heading.url,
            # Unlike the BA anchor, this one is the competition's own category
            # number, which is what the database already stores.
            style_code=anchor or None,
            category=heading.category,
            origin=heading.origin,
        )
        prose = descriptors.find("ul", class_="simple")
        if prose is not None:
            read_text_fields(prose.find_all("li"), style, page)
        numbers = descriptors.find("ul", class_="horizontal")
        if numbers is not None:
            read_number_fields(numbers.find_all("li"), style, page)
        if prose is not None:
            # The ciders: an empty statistics block, the alcohol in the notes.
            read_abv_from_prose(prose.find_all("li"), style)
        page.styles.append(style)

    return page
