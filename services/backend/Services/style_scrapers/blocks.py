"""The markup both guideline pages share.

The Brewers Association and World Beer Cup pages are built by the same hand:
a style is a list of ``<li><strong>Heading:</strong> value</li>`` items for the
prose, followed by a second list with the vital statistics under the same kind
of heading. Only the wrappers differ, so the per-field reading lives here and
``ba`` / ``wbc`` only have to find the blocks and work out the headings and
anchors around them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

from .models import ScrapedStyle, StyleRange
from .text import normalise

# Prose headings -> ScrapedStyle attribute.
TEXT_FIELDS = {
    "color": "color",
    "colour": "color",
    "clarity": "clarity",
    "perceived malt aroma and flavor": "malt_aroma_flavor",
    "perceived hop aroma and flavor": "hop_aroma_flavor",
    "perceived apple aroma and flavor": "apple_aroma_flavor",
    "perceived bitterness": "bitterness",
    "perceived tannin": "tannin",
    "fermentation characteristics": "fermentation_characteristics",
    "body": "body",
    "additional notes": "additional_notes",
    "overall impression": "overall_impression",
}

# Vital-statistic headings -> the ScrapedStyle range they fill. Keyed on the
# heading with its unit parenthetical removed, because the pages write
# "Original Gravity (deg Plato)", "Bitterness (IBU)", "Color SRM (EBC)" and
# the unit is not what tells them apart.
NUMBER_FIELDS = {
    "original gravity": "og",
    "apparent extract/final gravity": "fg",
    "final gravity": "fg",
    "apparent extract": "fg",
    "alcohol by weight": "abv",
    "alcohol by volume": "abv",
    "alcohol": "abv",
    "bitterness": "ibu",
    "color srm": "srm_ebc",
    "colour srm": "srm_ebc",
    "color": "srm_ebc",
}


@dataclass
class ParseResult:
    """What one page gave us, plus what it did not fit."""

    styles: list = field(default_factory=list)
    unknown_headings: set = field(default_factory=set)
    unnamed_blocks: int = 0
    duplicate_anchors: int = 0

    @property
    def without_text(self) -> int:
        return sum(1 for style in self.styles if not style.has_text)


_PARENTHETICAL = re.compile(r"\s*\([^)]*\)")


def heading_key(raw: str | None, *, drop_units: bool = False) -> str:
    """Normalise a heading so small editorial changes do not break the map.

    With ``drop_units`` the unit in brackets goes too, so "Original Gravity
    (deg Plato)" and "Original Gravity (Plato)" are the same heading.
    """
    text = normalise(raw) or ""
    # The pages write "&" (as "&#038;"); our keys spell it out.
    text = text.replace("&", " and ")
    if drop_units:
        text = _PARENTHETICAL.sub("", text)
    text = " ".join(text.lower().split())
    return text.rstrip(":").strip()


def _item_value(item) -> Optional[str]:
    """The text of an ``<li>`` with its ``<strong>`` heading removed."""
    strong = item.find("strong")
    if strong is None:
        return normalise(item.get_text())
    # Copy, drop the heading, read the rest: safer than string surgery when
    # the value itself contains markup.
    rest = []
    for node in list(item.children):
        if node is strong:
            continue
        rest.append(node.get_text() if hasattr(node, "get_text") else str(node))
    return normalise("".join(rest))


def read_text_fields(items: Iterable, style: ScrapedStyle, result: ParseResult) -> None:
    """Fill ``style``'s prose fields from ``<li>`` items."""
    for item in items:
        strong = item.find("strong")
        if strong is None:
            continue
        key = heading_key(strong.get_text())
        attribute = TEXT_FIELDS.get(key)
        if attribute is None:
            result.unknown_headings.add(key)
            continue
        setattr(style, attribute, _item_value(item))


def read_number_fields(items: Iterable, style: ScrapedStyle, result: ParseResult) -> None:
    """Fill ``style``'s vital statistics from ``<li>`` items."""
    for item in items:
        strong = item.find("strong")
        if strong is None:
            continue
        key = heading_key(strong.get_text(), drop_units=True)
        target = NUMBER_FIELDS.get(key)
        value = _item_value(item)
        if target is None:
            result.unknown_headings.add(key)
            continue
        if target == "srm_ebc":
            style.srm = StyleRange.parse(value)
            style.ebc = StyleRange.parse_ebc(value)
        elif target == "abv":
            style.abv = StyleRange.parse_abv(value)
        else:
            setattr(style, target, StyleRange.parse(value))


def _text_after(strong) -> Optional[str]:
    """What follows a ``<strong>`` heading, up to the next one beside it."""
    rest = []
    for node in strong.next_siblings:
        if getattr(node, "name", None) == "strong":
            break
        rest.append(node.get_text() if hasattr(node, "get_text") else str(node))
    return normalise("".join(rest))


def read_abv_from_prose(items: Iterable, style: ScrapedStyle) -> None:
    """Fill ``style.abv`` from the prose list when the statistics gave none.

    The World Beer Cup ciders leave every line of their statistics block
    empty and state the alcohol range inside "Additional notes" instead::

        <p><strong>Alcohol by Weight (Volume):</strong> 2.30-7.89% (3.00%-10.00%)</p>

    So the numbers came out NULL although the page has them (#443). The
    sentence itself stays where it is, in the notes; this only reads the
    figures as well. Call it after :func:`read_number_fields`: a statistics
    block that does carry the alcohol wins.
    """
    if style.abv:
        return
    for item in items:
        for strong in item.find_all("strong"):
            key = heading_key(strong.get_text(), drop_units=True)
            if NUMBER_FIELDS.get(key) != "abv":
                continue
            parsed = StyleRange.parse_abv(_text_after(strong))
            if parsed:
                style.abv = parsed
                return


def category_from_origin(origin: str | None) -> Optional[str]:
    """Derive Ale / Lager / Hybrid/Mixed / Cider from a heading.

    The BA groups its styles under headings like "British Origin Ale Styles"
    and "All Origin Hybrid/Mixed Lagers or Ale"; the World Beer Cup uses
    "Ale Style", "Lager Style", "Cider Style" and the same Hybrid wording.
    Both end up in the vocabulary the BA rows already use in the database, so
    the Beer Styles page's category filter keeps the values it has today.
    """
    text = (origin or "").lower()
    if not text:
        return None
    if "hybrid" in text or "mixed" in text:
        return "Hybrid/Mixed"
    if "cider" in text:
        return "Cider"
    if "lager" in text:
        return "Lager"
    if "ale" in text:
        return "Ale"
    return None
