"""The Brewfather logging URL: what we accept, and how we show it.

A device may carry one outbound destination, the URL Brewfather gives a user on
its own settings page for an iSpindel::

    http://log.brewfather.net/ispindel?id=<logging id>

Two separate jobs live here, and they are separate on purpose.

**Validation, at the API edge only.** The ``id`` in that URL is a write
credential for somebody's Brewfather account, and the thing being configured is
"a URL this server will POST to" -- which, unconstrained, is a request-forgery
primitive pointed at everything on the brewer's LAN. So the accepted set is as
small as the feature needs: scheme ``http`` or ``https``, host exactly
``log.brewfather.net``, path exactly ``/ispindel``, and a non-empty ``id``.

Only ``/ispindel`` is accepted, although Brewfather also has a Custom Stream at
``/stream?id=``. The two take **different bodies**: the custom stream calls
temperature ``temp``, and has no ``temp_units``, ``angle`` or ``RSSI``. Accepting
a ``/stream`` URL here while sending an iSpindel body would create a Brewfather
device that logs gravity and silently no temperature. Supporting it properly
means translating the body, which is a different change.

This module is imported by the request schemas, **not** by the forwarder. The
forwarder posts to whatever is in the column. That is deliberate: it keeps the
allowlist a property of the one place a value can enter the database, and it
lets the tests and the preview point a device row at a local stub without
opening a hole in the app.

**Masking, for every response.** The URL is write-only: it goes in through the
API and comes back only as a shape the brewer can recognise -- host, path and
the last four characters of the id -- so that a screenshot, a support paste or a
logged response body cannot hand over the credential.
"""

from __future__ import annotations

from typing import Optional
from urllib.parse import parse_qs, urlsplit

BREWFATHER_HOST = "log.brewfather.net"
BREWFATHER_ISPINDEL_PATH = "/ispindel"
_ALLOWED_SCHEMES = ("http", "https")

# How much of the logging id a masked URL reveals. Four characters is enough to
# tell two ids apart at a glance and far too few to use.
_VISIBLE_ID_CHARS = 4


def validate_brewfather_url(value: Optional[str]) -> Optional[str]:
    """Normalise an entered URL, or raise ``ValueError`` saying what is wrong.

    Blank is not an error: it is how the brewer turns the forward off, and it
    comes back as ``None`` so the column holds NULL rather than an empty string
    that reads as "configured".

    The messages name the mistake, because the realistic mistakes are pasting
    the Brewfather *dashboard* URL, pasting the Custom Stream URL, or pasting
    the host without the ``?id=`` part.
    """
    if value is None:
        return None
    url = value.strip()
    if not url:
        return None

    parts = urlsplit(url)
    if parts.scheme.lower() not in _ALLOWED_SCHEMES:
        raise ValueError(
            "The Brewfather URL has to start with http:// or https://"
        )
    if parts.hostname is None or parts.hostname.lower() != BREWFATHER_HOST:
        raise ValueError(
            f"Only {BREWFATHER_HOST} is accepted here. Copy the Server Address "
            "and Server URL from Brewfather's own settings page."
        )
    if parts.port is not None and parts.port not in (80, 443):
        raise ValueError("The Brewfather URL cannot name a port.")
    if parts.path.rstrip("/") != BREWFATHER_ISPINDEL_PATH:
        raise ValueError(
            "The path has to be /ispindel. Use the iSpindel URL from "
            "Brewfather's settings, not the Custom Stream URL: HoppyBrew "
            "forwards the iSpindel's own fields, which the custom stream "
            "names differently."
        )
    if not _logging_id(parts.query):
        raise ValueError(
            "The URL is missing its id. It should end with ?id= followed by "
            "the logging id from Brewfather's settings page."
        )

    # Rebuilt rather than returned as typed: a trailing slash or an upper-case
    # host would otherwise make two spellings of one destination.
    return (
        f"{parts.scheme.lower()}://{BREWFATHER_HOST}"
        f"{BREWFATHER_ISPINDEL_PATH}?{parts.query}"
    )


def mask_brewfather_url(value: Optional[str]) -> Optional[str]:
    """The only form of the URL that leaves the server.

    ``log.brewfather.net/ispindel?id=...aBc3``. No scheme, because it tells the
    brewer nothing, and no more of the id than it takes to recognise.
    """
    if not value:
        return None
    parts = urlsplit(value)
    host = parts.hostname or "?"
    path = parts.path or ""
    logging_id = _logging_id(parts.query)
    if not logging_id:
        return f"{host}{path}"
    tail = logging_id[-_VISIBLE_ID_CHARS:]
    return f"{host}{path}?id=...{tail}"


def _logging_id(query: str) -> str:
    """The ``id`` query parameter, or an empty string."""
    values = parse_qs(query).get("id", [])
    return values[0].strip() if values else ""
