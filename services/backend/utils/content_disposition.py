"""``Content-Disposition: attachment`` with a filename every client reads (#545).

An unquoted ``filename=My IPA_5.xml`` is cut at the space by some clients,
and a name with a character outside Latin-1 cannot go in a header at all:
Starlette encodes header values as Latin-1, so a recipe called "Světlé" made
the export answer 500.

RFC 6266 answers both. ``filename="..."`` is a quoted string, with ``\\`` and
``"`` escaped, and carries an ASCII stand-in for clients that read nothing
else; ``filename*=UTF-8''...`` (RFC 5987) carries the real name,
percent-encoded, and takes precedence wherever it is understood.
"""

import unicodedata
from urllib.parse import quote


def _ascii_fallback(filename: str) -> str:
    # Letters keep their base letter ("é" -> "e"); anything with no ASCII form
    # becomes "_", and so do control characters, which have no business in a
    # header.
    decomposed = unicodedata.normalize("NFKD", filename)
    out = []
    for ch in decomposed:
        if unicodedata.combining(ch):
            continue
        if " " <= ch <= "~":
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)


def attachment_disposition(filename: str) -> str:
    """The ``Content-Disposition`` value for downloading ``filename``."""
    fallback = _ascii_fallback(filename)
    escaped = fallback.replace("\\", "\\\\").replace('"', '\\"')
    value = f'attachment; filename="{escaped}"'
    if fallback != filename:
        value += f"; filename*=UTF-8''{quote(filename, safe='')}"
    return value
