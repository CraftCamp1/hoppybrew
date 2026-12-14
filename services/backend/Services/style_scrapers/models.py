"""One scraped beer style, in the shape every source produces."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .text import normalise

# "1.040-1.052", "3-9", "40+", "5-12(10-24 EBC)"
_RANGE = re.compile(r"(?P<low>\d+(?:\.\d+)?)\s*(?:[-\u2013\u2014]\s*(?P<high>\d+(?:\.\d+)?)|(?P<open>\+))")
# Alcohol is written in more shapes than the other statistics, because the
# World Beer Cup states open ends in words as well as with "+", and its 2027
# edition prints a "low-high" template whose empty half leaves a stray hyphen
# ("8% or higher-"). A figure may also start at the point (".5%").
_ABV_NUMBER = r"(\d+(?:\.\d+)?|\.\d+)"
# Hyphen, the Unicode hyphens and dashes (en and em dash among them), minus.
_ABV_DASH = r"[-\u2010-\u2015\u2212]"
# A comma between two digits is a decimal comma ("3,5%"); ABV never needs a
# thousands separator, so reading it as a point cannot misread a figure.
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")
# The by-volume half of "by weight (by volume)" is the bracketed one.
_PARENTHESISED = re.compile(r"\(([^)]*)\)")
# "4.00%-6.00%", "4.0 - 6.0", "3,0 % to 10,0 %".
_ABV_RANGE = re.compile(
    rf"{_ABV_NUMBER}\s*%?\s*(?:{_ABV_DASH}|\bto\b)\s*{_ABV_NUMBER}", re.IGNORECASE
)
# A floor with no ceiling: "8%+", "8% or higher", ">8.0%", "Greater than 7.1%".
_ABV_FLOOR = (
    re.compile(
        rf"{_ABV_NUMBER}\s*%?\s*(?:\+|or\s+(?:higher|more|greater|above))", re.IGNORECASE
    ),
    re.compile(
        rf"(?:>|\u2265|\b(?:greater\s+than|more\s+than|above|over|at\s+least))"
        rf"\s*=?\s*{_ABV_NUMBER}",
        re.IGNORECASE,
    ),
)
# A ceiling with no floor: "<0.5%", ".5% or lower", "less than 0.5%".
# The words in both lists start at a word boundary, so that the end of
# "moreover" or "thunder" in a sentence cannot be read as a sign.
_ABV_CEILING = (
    re.compile(rf"{_ABV_NUMBER}\s*%?\s*or\s+(?:lower|less|below)", re.IGNORECASE),
    re.compile(
        rf"(?:<|\u2264|\b(?:less\s+than|under|below|up\s+to))\s*=?\s*{_ABV_NUMBER}",
        re.IGNORECASE,
    ),
)
_EBC = re.compile(
    r"\(\s*(?P<low>\d+(?:\.\d+)?)\s*(?:[-\u2013\u2014]\s*(?P<high>\d+(?:\.\d+)?)|\+)"
)


@dataclass
class StyleRange:
    """A min/max pair where either end may be missing.

    A guideline that says "40+ SRM" has a minimum and no maximum, and a style
    with no colour figures at all has neither. Never substitute 0 for a
    missing end: the app must not show a missing value as 0.
    """

    min: Optional[float] = None
    max: Optional[float] = None

    def __bool__(self) -> bool:
        return self.min is not None or self.max is not None

    @classmethod
    def parse(cls, value: str | None) -> "StyleRange":
        text = normalise(value)
        if not text:
            return cls()
        match = _RANGE.search(text)
        if not match:
            return cls()
        low = float(match.group("low"))
        high = None if match.group("open") else match.group("high")
        return cls(min=low, max=float(high) if high is not None else None)

    @classmethod
    def parse_abv(cls, value: str | None) -> "StyleRange":
        """Alcohol comes as "by weight (by volume)"; we store volume.

        Shapes read, by volume::

            "3.20%-4.70% (4.00%-6.00%)"   -> 4.0 to 6.0
            "6.4%+ (8%+)", ">6.4% (>8.0%)" -> at least 8.0, no maximum
            "<0.4% abw (<0.5% abv)"       -> at most 0.5, no minimum
            "3.0%-10.0%", "3,0 % to 10,0 %" -> 3.0 to 10.0 (one figure only)

        An open end stays ``None``, never 0: "8%+" has no ceiling, and "<0.5%"
        states no floor (#443). A lone figure ("5%") or prose ("Varies with
        style") gives nothing, because neither says which end it is.
        """
        text = normalise(value)
        if not text:
            return cls()
        text = _DECIMAL_COMMA.sub(".", text)
        # When the page gives both figures, only the bracketed one is by
        # volume. If that one cannot be read, the other is by weight and would
        # be a wrong number in the column, so nothing is better than falling
        # back to it.
        volume = next(
            (part for part in _PARENTHESISED.findall(text) if re.search(r"\d", part)),
            None,
        )
        return cls._abv_figures(volume if volume is not None else text)

    @classmethod
    def _abv_figures(cls, text: str) -> "StyleRange":
        """Read one alcohol figure, closed range first, then an open end."""
        match = _ABV_RANGE.search(text)
        if match:
            return cls(min=float(match.group(1)), max=float(match.group(2)))
        for pattern in _ABV_FLOOR:
            match = pattern.search(text)
            if match:
                return cls(min=float(match.group(1)))
        for pattern in _ABV_CEILING:
            match = pattern.search(text)
            if match:
                return cls(max=float(match.group(1)))
        return cls()

    @classmethod
    def parse_ebc(cls, value: str | None) -> "StyleRange":
        """EBC sits in the parentheses of "5-12(10-24 EBC)"."""
        text = normalise(value)
        if not text:
            return cls()
        match = _EBC.search(text)
        if not match:
            return cls()
        high = match.group("high")
        return cls(min=float(match.group("low")), max=float(high) if high else None)


@dataclass
class ScrapedStyle:
    """A style as a guideline page describes it.

    The text fields keep the source's own vocabulary ("perceived malt aroma
    and flavor"); turning them into ``beer_styles`` columns is
    ``mapping.beer_style_fields``'s job and nobody else's.
    """

    name: str
    source_url: Optional[str] = None
    style_code: Optional[str] = None
    category: Optional[str] = None  # Ale | Lager | Hybrid/Mixed | Cider
    origin: Optional[str] = None  # "British Origin Ale Styles"

    color: Optional[str] = None
    clarity: Optional[str] = None
    malt_aroma_flavor: Optional[str] = None
    hop_aroma_flavor: Optional[str] = None
    apple_aroma_flavor: Optional[str] = None  # cider
    bitterness: Optional[str] = None
    tannin: Optional[str] = None  # cider
    fermentation_characteristics: Optional[str] = None
    body: Optional[str] = None
    additional_notes: Optional[str] = None
    overall_impression: Optional[str] = None

    og: StyleRange = field(default_factory=StyleRange)
    fg: StyleRange = field(default_factory=StyleRange)
    abv: StyleRange = field(default_factory=StyleRange)
    ibu: StyleRange = field(default_factory=StyleRange)
    srm: StyleRange = field(default_factory=StyleRange)
    ebc: StyleRange = field(default_factory=StyleRange)

    @property
    def has_text(self) -> bool:
        """True when the source gave this style any prose at all.

        A style block that parses to a name and nothing else means the page
        changed shape; the upsert guard counts these and refuses to write
        when there are too many.
        """
        return any(
            (
                self.color,
                self.clarity,
                self.malt_aroma_flavor,
                self.hop_aroma_flavor,
                self.apple_aroma_flavor,
                self.bitterness,
                self.tannin,
                self.fermentation_characteristics,
                self.body,
                self.additional_notes,
                self.overall_impression,
            )
        )
