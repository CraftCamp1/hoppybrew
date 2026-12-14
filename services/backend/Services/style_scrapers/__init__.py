"""Structural parsers for the beer-style guideline pages (#438).

One module per source, one shared mapping onto ``beer_styles`` columns, and one
upsert that never moves a style id:

- ``ba`` / ``wbc``: BeautifulSoup over the page's style blocks. They read the
  markup, not flattened text lines, so a style's prose survives the scrape.
- ``mapping``: the single place that decides which column a scraped field
  lands in. Used by the refresh, the CLI and ``/beer-styles/bulk-import``.
- ``upsert``: match on (source, name), write every mapped field, refuse to
  write at all when a page comes back short.
- ``bjcp``: no scrape; just the committed per-style URLs.
"""

from .models import ScrapedStyle, StyleRange
from .text import normalise

__all__ = ["ScrapedStyle", "StyleRange", "normalise"]
