"""Run a source's scrape and write the result into ``beer_styles``.

Used by three callers: the Refresh button on the Beer Styles page
(``POST /refresh-beer-styles``), the ``tools.refresh_beer_styles`` command,
and the tests. All three go through the same parse, the same mapping and the
same upsert, so there is one definition of what a refresh does.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import requests
from logger_config import get_logger

import Database.Models as models

from . import ba, bjcp, legacy_rows, wbc
from .upsert import ParseTooThin, UpsertResult, check_parse, upsert_styles

logger = get_logger("style_scrapers")

REQUEST_TIMEOUT = 60
# Plain and honest: a desktop UA, because both sites serve the guideline pages
# to browsers and we are reading the same public page a brewer would.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# The BA row in the database was built from the 2025 PDF and still says so.
# Every number on it matches the 2026 page exactly (checked on all 142 rows),
# and after a refresh its text comes from that page, so the row is renamed in
# place - same id, so no recipe or bookmarked URL moves.
BA_SOURCE_ALIASES = ("Brewers Association 2025", "BA 2025", "BA 2026")


@dataclass
class RefreshReport:
    """The outcome of one refresh, per source."""

    results: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def inserted(self) -> int:
        return sum(r.inserted for r in self.results)

    @property
    def updated(self) -> int:
        return sum(r.updated for r in self.results)

    @property
    def unchanged(self) -> int:
        return sum(r.unchanged for r in self.results)

    @property
    def total(self) -> int:
        return sum(r.total for r in self.results)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        lines = [result.summary() for result in self.results]
        lines.extend(self.errors)
        return "; ".join(lines) if lines else "nothing to do"


def fetch_page(url: str) -> str:
    """Fetch a guideline page."""
    logger.info("fetching %s", url)
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    return response.text


def _find_source(db, name: str, aliases: tuple = ()) -> Optional[models.StyleGuidelineSource]:
    query = db.query(models.StyleGuidelineSource)
    source = query.filter(models.StyleGuidelineSource.name == name).first()
    if source is not None:
        return source
    for alias in aliases:
        source = query.filter(models.StyleGuidelineSource.name == alias).first()
        if source is not None:
            return source
    return None


def ensure_ba_source(db) -> models.StyleGuidelineSource:
    """The Brewers Association source row, renamed to the 2026 edition."""
    source = _find_source(db, ba.SOURCE_NAME, BA_SOURCE_ALIASES)
    if source is None:
        source = models.StyleGuidelineSource(
            name=ba.SOURCE_NAME,
            year=ba.SOURCE_YEAR,
            abbreviation=ba.SOURCE_ABBREVIATION,
            description=f"Beer style guidelines from {ba.SOURCE_NAME}",
            is_active=True,
        )
        db.add(source)
        db.flush()
        return source
    if source.name != ba.SOURCE_NAME:
        logger.info("renaming guideline source %r to %r", source.name, ba.SOURCE_NAME)
        source.name = ba.SOURCE_NAME
    source.year = ba.SOURCE_YEAR
    source.abbreviation = ba.SOURCE_ABBREVIATION
    return source


def _stored_count(db, source) -> int:
    return (
        db.query(models.BeerStyle)
        .filter(
            models.BeerStyle.guideline_source_id == source.id,
            models.BeerStyle.is_custom.is_(False),
        )
        .count()
    )


def refresh_ba(db, html: str, *, force: bool = False) -> UpsertResult:
    """Parse the BA page and upsert its styles."""
    parsed = ba.parse(html)
    if parsed.unknown_headings:
        logger.warning("BA page has headings we do not map: %s", sorted(parsed.unknown_headings))
    source = ensure_ba_source(db)
    check_parse(
        source=ba.SOURCE_NAME,
        parsed=len(parsed.styles),
        without_text=parsed.without_text,
        stored=_stored_count(db, source),
        force=force,
    )
    return upsert_styles(
        db,
        source=source,
        styles=parsed.styles,
        model=models.BeerStyle,
        allow_insert=True,
        with_subcategory=True,
        source_label=ba.SOURCE_NAME,
    )


def refresh_wbc(db, html: str, *, force: bool = False) -> Optional[UpsertResult]:
    """Refresh the World Beer Cup rows that already exist. Adds none.

    The page lists 193 individual styles where the database holds 122 rows,
    because the PDF these rows came from described some competition categories
    as a single style. Splitting them is a decision about what a brewer should
    see in the list, not a bug, so this fills in and links what is there and
    leaves the rest to its own issue.

    A row whose name is on the page gets that page text; a row named after a
    category the page has since split keeps its own text (relabelled and
    cleaned) and gets a link to the category heading.
    """
    page = wbc.parse(html)
    if page.unknown_headings:
        logger.warning("WBC page has headings we do not map: %s", sorted(page.unknown_headings))
    source = _find_source(db, wbc.SOURCE_NAME)
    if source is None:
        logger.info("no %r guideline source; nothing to refresh", wbc.SOURCE_NAME)
        return None

    rows = (
        db.query(models.BeerStyle)
        .filter(
            models.BeerStyle.guideline_source_id == source.id,
            models.BeerStyle.is_custom.is_(False),
        )
        .order_by(models.BeerStyle.id)
        .all()
    )
    check_parse(
        source=wbc.SOURCE_NAME,
        parsed=len(page.styles),
        without_text=page.without_text,
        stored=len(rows),
        force=force,
    )

    styles = []
    for row in rows:
        heading = page.heading_for(row.name)
        from_page = page.style_for(row.name) if heading and heading.has_text else None
        if from_page is not None:
            from_page.name = row.name
            styles.append(from_page)
            continue
        style = legacy_rows.from_stored_row(row)
        if heading is not None:
            style.source_url = heading.url
            style.style_code = heading.anchor or row.style_code
        else:
            # The page no longer has a heading for this name: link the page
            # itself rather than an anchor that goes nowhere.
            style.source_url = wbc.PAGE_URL
            style.style_code = row.style_code
        styles.append(style)

    return upsert_styles(
        db,
        source=source,
        styles=styles,
        model=models.BeerStyle,
        allow_insert=False,
        with_subcategory=False,
        source_label=wbc.SOURCE_NAME,
    )


def refresh_bjcp(db) -> Optional[UpsertResult]:
    """Set the BJCP rows' ``source_url`` from the committed list."""
    source = _find_source(db, bjcp.SOURCE_NAME)
    if source is None:
        logger.info("no %r guideline source; nothing to refresh", bjcp.SOURCE_NAME)
        return None
    return bjcp.backfill_source_urls(db, source=source, model=models.BeerStyle)


def refresh(
    db,
    *,
    sources: tuple = ("ba", "wbc", "bjcp"),
    force: bool = False,
    ba_html: Optional[str] = None,
    wbc_html: Optional[str] = None,
) -> RefreshReport:
    """Refresh the given sources. Pass HTML to skip fetching (tests, offline).

    Each source is independent: one failing page does not stop the others, and
    a refusal to write leaves that source exactly as it was.
    """
    report = RefreshReport()

    if "ba" in sources:
        try:
            html = ba_html if ba_html is not None else fetch_page(ba.PAGE_URL)
            report.results.append(refresh_ba(db, html, force=force))
        except (ParseTooThin, requests.RequestException) as exc:
            logger.warning("BA refresh failed: %s", exc)
            report.errors.append(f"{ba.SOURCE_NAME}: {exc}")

    if "wbc" in sources:
        try:
            html = wbc_html if wbc_html is not None else fetch_page(wbc.PAGE_URL)
            result = refresh_wbc(db, html, force=force)
            if result is not None:
                report.results.append(result)
        except (ParseTooThin, requests.RequestException) as exc:
            logger.warning("WBC refresh failed: %s", exc)
            report.errors.append(f"{wbc.SOURCE_NAME}: {exc}")

    if "bjcp" in sources:
        try:
            result = refresh_bjcp(db)
            if result is not None:
                report.results.append(result)
        except OSError as exc:  # the committed list is missing or unreadable
            logger.warning("BJCP backfill failed: %s", exc)
            report.errors.append(f"{bjcp.SOURCE_NAME}: {exc}")

    return report
