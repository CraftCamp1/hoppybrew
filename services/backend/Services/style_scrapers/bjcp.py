"""BJCP style links.

The BJCP rows in the database already have their full text - they were
imported from a scrape that kept it. The one thing missing is the link back
to the style's own page, which that scrape did record (``url``) and the
import then dropped.

There is no new scrape here. ``data/bjcp_source_urls.json`` is the name,
style code and URL of the 108 styles, lifted out of that earlier scrape's
output (names, codes and links only, no guideline text) so the backend image
carries it (the image only copies ``services/backend``).
Scraping the BJCP site is out of scope.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from logger_config import get_logger

from .upsert import UpsertResult, match_key

logger = get_logger("style_scrapers")

DATA_FILE = Path(__file__).parent / "data" / "bjcp_source_urls.json"
SOURCE_NAME = "BJCP 2021"
SOURCE_LABEL = "BJCP 2021 Style Guidelines"


@lru_cache(maxsize=1)
def source_urls() -> tuple:
    """The committed ``(name, style_code, url)`` triples."""
    entries = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return tuple(
        (entry["name"], entry.get("style_code"), entry["url"]) for entry in entries
    )


def backfill_source_urls(db, *, source, model) -> UpsertResult:
    """Set ``source_url`` on the BJCP rows. Nothing else on the row is touched.

    Matched on name first, then on style code, because the code ("18B") is the
    one thing both sides are certain to agree on if a name was ever edited.
    """
    result = UpsertResult(source=SOURCE_NAME)
    rows = db.query(model).filter(model.guideline_source_id == source.id).all()
    by_name = {}
    by_code = {}
    for row in rows:
        if row.is_custom:
            result.skipped_custom += 1
            continue
        by_name.setdefault(match_key(row.name), row)
        if row.style_code:
            by_code.setdefault(match_key(row.style_code), row)

    seen = set()
    for name, style_code, url in source_urls():
        row = by_name.get(match_key(name))
        if row is None and style_code:
            row = by_code.get(match_key(style_code))
        if row is None:
            result.unmatched += 1
            continue
        seen.add(id(row))
        if row.source_url == url:
            result.unchanged += 1
            continue
        row.source_url = url
        result.updated += 1
        result.changed_names.append(row.name)

    result.stale = sum(1 for row in by_name.values() if id(row) not in seen)
    return result
