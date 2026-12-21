"""Write scraped styles into ``beer_styles`` without ever moving an id.

``recipes.style_id`` is a foreign key into this table and a style's id is also
its URL (``/beer-styles/330``), so a refresh updates rows in place: no
delete-and-reinsert, no ``replace_existing``, no renumbering. Matching is on
(guideline source, name).

The refresh writes every column it owns, including setting one to NULL when
the source no longer has that field - that is what clears the values an older
import put under the wrong heading. Which makes a half-parsed page dangerous,
so :func:`check_parse` refuses the whole write when a source comes back with
far fewer styles than the database already holds, or when most of what it did
return has no prose.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Iterable, Optional

from logger_config import get_logger
from modules.beverage_types import style_beverage_type

from .mapping import SCRAPED_COLUMNS, beer_style_fields
from .models import ScrapedStyle

logger = get_logger("style_scrapers")

# A parse that returns less than this share of what we already store is
# treated as a broken page rather than an edition that dropped styles.
MIN_COVERAGE = 0.9
# ... and so is one where this share of the styles came back with no prose.
MAX_WITHOUT_TEXT = 0.05


class ParseTooThin(RuntimeError):
    """The page did not parse well enough to be allowed to write."""


@dataclass
class UpsertResult:
    """What one source's refresh did."""

    source: str
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped_custom: int = 0
    unmatched: int = 0
    stale: int = 0
    changed_names: list = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.inserted + self.updated + self.unchanged

    def summary(self) -> str:
        return (
            f"{self.source}: {self.inserted} inserted, {self.updated} updated, "
            f"{self.unchanged} unchanged, {self.skipped_custom} custom rows left "
            f"alone, {self.stale} stored rows the source no longer lists, "
            f"{self.unmatched} source styles with no row"
        )


def check_parse(
    *,
    source: str,
    parsed: int,
    without_text: int,
    stored: int,
    force: bool = False,
) -> None:
    """Raise :class:`ParseTooThin` unless the parse looks trustworthy."""
    if force:
        logger.warning("%s: parse checks skipped (--force)", source)
        return
    if parsed == 0:
        raise ParseTooThin(f"{source}: the page parsed to no styles at all")
    if stored and parsed < stored * MIN_COVERAGE:
        raise ParseTooThin(
            f"{source}: the page parsed to {parsed} styles but the database holds "
            f"{stored}; refusing to write (needs at least "
            f"{int(stored * MIN_COVERAGE)})"
        )
    if without_text > parsed * MAX_WITHOUT_TEXT:
        raise ParseTooThin(
            f"{source}: {without_text} of {parsed} parsed styles have no text at "
            f"all; refusing to write"
        )


def match_key(name: str | None) -> str:
    return " ".join((name or "").lower().split())


def _same(current, new) -> bool:
    """Compare a column's stored value with what we are about to write."""
    if current is None or new is None:
        return current is None and new is None
    if isinstance(current, Decimal) or isinstance(new, Decimal):
        return Decimal(str(current)) == Decimal(str(new))
    return current == new


def apply_fields(row, fields: dict, *, replace: bool) -> list:
    """Set ``fields`` on ``row``; return the names of the columns that changed.

    With ``replace`` the row ends up saying exactly what the source says,
    NULLs included. Without it (a user's CSV import) only the values the
    caller actually supplied are written, so importing a file of names and
    numbers cannot blank a style's text.
    """
    changed = []
    for column, value in fields.items():
        if column not in SCRAPED_COLUMNS:
            raise ValueError(f"{column} is not a column the scraper owns")
        if value is None and not replace:
            continue
        if _same(getattr(row, column), value):
            continue
        setattr(row, column, value)
        changed.append(column)
    return changed


def upsert_styles(
    db,
    *,
    source,
    styles: Iterable[ScrapedStyle],
    model,
    allow_insert: bool = True,
    with_subcategory: bool = True,
    source_label: Optional[str] = None,
) -> UpsertResult:
    """Upsert ``styles`` into ``beer_styles`` for one guideline source."""
    result = UpsertResult(source=source_label or source.name)
    existing = (
        db.query(model)
        .filter(model.guideline_source_id == source.id)
        .order_by(model.id)
        .all()
    )
    by_name: dict = {}
    for row in existing:
        if row.is_custom:
            result.skipped_custom += 1
            continue
        by_name.setdefault(match_key(row.name), row)

    seen: set = set()
    for style in styles:
        key = match_key(style.name)
        row = by_name.get(key)
        fields = beer_style_fields(style, with_subcategory=with_subcategory)
        if row is None:
            if not allow_insert:
                result.unmatched += 1
                continue
            row = model(
                guideline_source_id=source.id,
                name=style.name,
                is_custom=False,
                # From the heading the page lists it under ("Cider Styles").
                beverage_type=style_beverage_type(style.category),
            )
            apply_fields(row, fields, replace=True)
            db.add(row)
            by_name[key] = row
            seen.add(key)
            result.inserted += 1
            result.changed_names.append(style.name)
            continue
        seen.add(key)
        changed = apply_fields(row, fields, replace=True)
        if changed:
            result.updated += 1
            result.changed_names.append(style.name)
        else:
            result.unchanged += 1

    result.stale = sum(1 for key in by_name if key not in seen)
    return result
