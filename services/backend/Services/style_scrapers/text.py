"""Text cleaning shared by every style source.

The World Beer Cup text that is already in the database came out of a PDF and
carries typographic ligatures ("fl" as one glyph), so "flavor" reads as
"flavor" with a missing letter in anything that does not render the ligature.
The live pages carry them too. NFKC alone handles the ligatures, but being
explicit about them keeps the intent readable and survives a future change to
the normal form.
"""

from __future__ import annotations

import re
import unicodedata

# Latin ligatures that appear in guideline text lifted from PDFs.
# Written as escapes so this file stays ASCII; the comment says which is which.
LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",  # long s + t
    "\ufb06": "st",
}

_WHITESPACE = re.compile(r"\s+")


def normalise(value: str | None) -> str | None:
    """Return ``value`` with ligatures expanded and whitespace squeezed.

    Returns ``None`` for anything that is empty once cleaned, so a missing
    field stays missing instead of becoming an empty string (the detail page
    decides whether to show a section by truthiness).
    """
    if value is None:
        return None
    text = value
    for ligature, replacement in LIGATURES.items():
        text = text.replace(ligature, replacement)
    text = unicodedata.normalize("NFKC", text)
    # Non-breaking spaces survive NFKC as U+00A0 in some inputs.
    text = text.replace("\u00a0", " ")
    text = _WHITESPACE.sub(" ", text).strip()
    # The pages pad a few fields with a run of tabs and a stray colon.
    text = text.strip(" :")
    return text or None
