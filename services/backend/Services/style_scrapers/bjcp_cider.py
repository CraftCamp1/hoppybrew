"""BJCP 2025 cider and perry styles: the numbers, and a link to each style.

``data/bjcp_cider_2025.json`` is the 16 styles of the BJCP 2025 Cider Style
Guidelines as facts only: code, name, category, the OG, FG and ABV ranges and
the address of the style's own page on bjcp.org. The guideline's descriptions
are the BJCP's and are not in this repository, in whole or reworded; nothing
here fetches them either. A brewer who wants to read a style follows the link.

There is no scrape: the list is read from the committed file, so this source
needs no network and loads on a server that has none.

The numbers are stored as published. Ice Perry (C4C) is listed with an OG that
starts at 1.030, below its own FG range; that is what the guideline prints.

These are their own guideline source, "BJCP Cider 2025", not rows of
"BJCP 2021" (the beer guideline, whose link backfill in ``bjcp.py`` counts the
rows of its own source only).
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .models import ScrapedStyle, StyleRange

DATA_FILE = Path(__file__).parent / "data" / "bjcp_cider_2025.json"
SOURCE_NAME = "BJCP Cider 2025"
SOURCE_YEAR = 2025
# Not "BJCP": that is the beer guideline's, and the source filter and the
# badges show the abbreviation.
SOURCE_ABBREVIATION = "BJCP Cider"
SOURCE_DESCRIPTION = (
    "Cider and perry styles of the BJCP 2025 Cider Style Guidelines: "
    "the numbers and a link to each style on bjcp.org"
)
LISTING_URL = "https://www.bjcp.org/style/2025/cider/"

# What an entry of the data file may hold. Anything else is refused, so prose
# cannot ride in with a later edit of the file.
ENTRY_KEYS = frozenset(
    {
        "style_code",
        "name",
        "category",
        "og_min",
        "og_max",
        "fg_min",
        "fg_max",
        "abv_min",
        "abv_max",
        "url",
    }
)


@lru_cache(maxsize=1)
def entries() -> tuple:
    """The committed entries, as the file holds them."""
    loaded = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    for entry in loaded:
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            raise ValueError(
                f"{DATA_FILE.name}: {entry.get('name')!r} has fields this source "
                f"does not hold: {sorted(unknown)}"
            )
    return tuple(loaded)


def styles() -> list:
    """The styles in the shape every source produces. No text fields are set."""
    return [
        ScrapedStyle(
            name=entry["name"],
            source_url=entry["url"],
            style_code=entry["style_code"],
            # "Traditional Cider", "Perry": the heading that makes it a cider
            # style (``modules.beverage_types.style_beverage_type``).
            category=entry["category"],
            og=StyleRange(entry["og_min"], entry["og_max"]),
            fg=StyleRange(entry["fg_min"], entry["fg_max"]),
            abv=StyleRange(entry["abv_min"], entry["abv_max"]),
        )
        for entry in entries()
    ]
