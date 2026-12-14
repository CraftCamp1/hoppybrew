"""Read a style back out of the columns an older import left it in.

Twenty-seven World Beer Cup rows are named after a competition category that
the 2026 page has since split into lettered sub-styles, so the page has no
prose for them. Their text came from the PDF and is the only copy there is,
but it sits under the wrong headings: the body and the notes are buried in
``description`` (which the detail page shows only when every other section is
empty), the fermentation characteristics are under "Mouthfeel" and the
bitterness under "Comments".

This turns such a row back into a :class:`ScrapedStyle` so it can go through
the same mapping - and the same ligature cleaning - as freshly scraped text.
It also recognises rows that have already been through the new mapping, so
running the refresh twice is a no-op rather than a slow mangling.
"""

from __future__ import annotations

import re
from typing import Optional

from .mapping import (
    LABEL_APPLE,
    LABEL_BITTERNESS,
    LABEL_BODY,
    LABEL_CLARITY,
    LABEL_COLOR,
    LABEL_FERMENTATION,
    LABEL_HOP,
    LABEL_MALT,
    LABEL_NOTES,
    LABEL_ORIGIN,
    LABEL_OVERALL,
    LABEL_TANNIN,
)
from .models import ScrapedStyle, StyleRange
from .text import normalise

# Labels the old import wrote, alongside the ones the new mapping writes.
_LEGACY_ALIASES = {
    "notes": LABEL_NOTES.lower(),
    "malt": LABEL_MALT.lower(),
    "hop": LABEL_HOP.lower(),
    "hops": LABEL_HOP.lower(),
    "apple": LABEL_APPLE.lower(),
    "overall impression": LABEL_OVERALL.lower(),
}

# A label is a line (or paragraph) that starts "Something: ".
_LABELLED = re.compile(r"^\s*([A-Za-z][A-Za-z /&'-]{2,40}?):\s*(.+)$", re.S)

# Labels only the new mapping writes into `description`. The old import wrote
# "Overall Impression", "Color", "Clarity", "Body" and "Notes" and nothing
# else, so finding one of these as a label means this row has already been
# refreshed. Matched against labels, never against the text of a value: one
# live row has the words "Additional notes:" buried mid-paragraph inside its
# own notes (see _CONTAMINATION), and reading that as "already refreshed"
# loses the row's bitterness and fermentation text.
_NEW_FORMAT_LABELS = {
    LABEL_NOTES.lower(),
    LABEL_FERMENTATION.lower(),
    LABEL_MALT.lower(),
    LABEL_HOP.lower(),
    LABEL_ORIGIN.lower(),
}

# The PDF import that produced these rows sometimes ran two entries together:
# "English Mild or Bitter" has the whole vital-statistics table and the next
# sub-style's description inside its Notes. A value is cut at the first of
# these, which is where that happened.
#
# Deliberately case-sensitive and heading-shaped. Several styles write
# "regardless of original gravity" or "perceived bitterness" in an ordinary
# sentence, and cutting a style's own prose at its own words would be a worse
# fault than the one this is for.
_CONTAMINATION = re.compile(
    r"(Original Gravity\s*\("
    r"|Apparent Extract"
    r"|Alcohol by Weight\s*\("
    r"|Bitterness\s*\(IBU\)"
    r"|Color SRM\s*\("
    r"|Perceived Malt Aroma"
    r"|Perceived Hop Aroma"
    r"|Perceived Sweetness\s*:"
    r"|Perceived Bitterness\s*:"
    r"|Fermentation Characteristics\s*:)"
)


def _uncontaminated(value: Optional[str]) -> Optional[str]:
    """Cut a value where a run-together entry starts."""
    if not value:
        return value
    match = _CONTAMINATION.search(value)
    if match is None:
        return value
    return normalise(value[: match.start()])


def _labelled_parts(text: str | None, *, aliases: bool = True) -> dict:
    """Split labelled prose into ``{lowercased label: value}``.

    With ``aliases`` off the labels are left exactly as they were written,
    which is what tells an old row ("Notes") from a refreshed one
    ("Additional notes").
    """
    parts: dict = {}
    if not text:
        return parts
    chunks = [chunk for chunk in re.split(r"\n{2,}|\n", text) if chunk.strip()]
    current = None
    for chunk in chunks:
        match = _LABELLED.match(chunk)
        if match:
            label = " ".join(match.group(1).lower().split())
            if aliases:
                label = _LEGACY_ALIASES.get(label, label)
            current = label
            parts[label] = normalise(match.group(2))
        elif current:
            # A continuation line of the part we are in.
            extra = normalise(chunk)
            if extra:
                parts[current] = f"{parts[current]} {extra}" if parts[current] else extra
    return parts


def from_stored_row(row, *, name: Optional[str] = None) -> ScrapedStyle:
    """Rebuild a :class:`ScrapedStyle` from a ``BeerStyle`` row."""
    description = _labelled_parts(row.description)
    aroma = _labelled_parts(row.aroma)
    appearance = _labelled_parts(row.appearance)

    def part(label: str) -> Optional[str]:
        key = label.lower()
        value = description.get(key) or aroma.get(key) or appearance.get(key)
        return _uncontaminated(value)

    written_labels = set(_labelled_parts(row.description, aliases=False))
    already_mapped = bool(_NEW_FORMAT_LABELS & written_labels)

    style = ScrapedStyle(
        name=name or row.name,
        origin=part(LABEL_ORIGIN),
        color=part(LABEL_COLOR),
        clarity=part(LABEL_CLARITY),
        malt_aroma_flavor=part(LABEL_MALT),
        hop_aroma_flavor=part(LABEL_HOP),
        apple_aroma_flavor=part(LABEL_APPLE),
        tannin=part(LABEL_TANNIN),
        body=part(LABEL_BODY),
        additional_notes=part(LABEL_NOTES),
        overall_impression=_uncontaminated(normalise(row.overall_impression))
        or part(LABEL_OVERALL),
    )

    if already_mapped:
        style.bitterness = part(LABEL_BITTERNESS)
        style.fermentation_characteristics = part(LABEL_FERMENTATION)
        style.body = style.body or _uncontaminated(normalise(row.mouthfeel))
        style.additional_notes = style.additional_notes or _uncontaminated(
            normalise(row.comments)
        )
    else:
        # The old import put these two in the wrong columns outright.
        style.bitterness = part(LABEL_BITTERNESS) or _uncontaminated(
            normalise(row.comments)
        )
        style.fermentation_characteristics = part(
            LABEL_FERMENTATION
        ) or _uncontaminated(normalise(row.mouthfeel))

    style.og = _range(row.og_min, row.og_max)
    style.fg = _range(row.fg_min, row.fg_max)
    style.abv = _range(row.abv_min, row.abv_max)
    style.ibu = _range(row.ibu_min, row.ibu_max)
    style.srm = _range(row.color_min_srm, row.color_max_srm)
    style.ebc = _range(row.color_min_ebc, row.color_max_ebc)
    return style


def _range(low, high) -> StyleRange:
    return StyleRange(
        min=float(low) if low is not None else None,
        max=float(high) if high is not None else None,
    )
