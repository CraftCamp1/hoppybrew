# services/backend/utils/upload_limits.py
"""Size caps for uploaded files (found in the security review, #524).

The BeerXML import, the references import and the two attachment uploads
used to read (``await file.read()``) or write (``shutil.copyfileobj``) the
whole file before looking at its size, so one large upload cost that much
memory or disk before it was refused. The limits live in ``config.Settings``:

* ``MAX_XML_UPLOAD_SIZE`` (default 10 MB) for the two XML imports. A BeerXML
  recipe is about 4-12 KB (``data/recipes.xml``: 3 full recipes, 13 KB), so
  10 MB is several hundred recipes.
* ``MAX_UPLOAD_SIZE`` (default 20 MB) for attachments: a phone photo or a
  scanned invoice, with room to spare.
* ``MAX_BREWFATHER_UPLOAD_SIZE`` (default 20 MB) for the Brewfather "Export
  all" JSON, where every batch carries a whole recipe snapshot.
* ``MAX_SUPPLIER_IMPORT_SIZE`` (default 5 MB) and ``MAX_SUPPLIER_IMPORT_ROWS``
  (default 10,000) for the supplier product CSV/JSON imports. A scraped
  catalogue is ~300 rows and ~90 KB; each row is an upsert with its own
  queries, so the row cap bounds the work as well as the memory.

Two layers, so no body is buffered without a bound:

1. ``read_upload_capped`` / ``save_upload_capped`` read the file in chunks
   and stop with 413 as soon as it passes its limit; the partial file on disk
   is removed.
2. ``UploadBodyLimitMiddleware`` bounds the whole multipart request before
   Starlette's parser spools it to a temporary file: a ``Content-Length``
   over the cap is refused before a byte of the body is read, and a body sent
   without one (chunked) is counted as it arrives and cut off at the cap.
   Its cap is the largest limit plus ``FORM_OVERHEAD`` for the boundaries and
   the other form fields; the exact per-endpoint limit is layer 1's job.

Every other request body -- JSON, the login form -- is bounded by the same
middleware (#554), the same two ways, at ``MAX_JSON_BODY_SIZE`` (default
1 MB): the largest JSON the app sends is a recipe PUT, about 100 KB even for
a recipe with over a hundred ingredients. Some routes take more
(``json_body_limit``):

* the beer-style and ingredient-substitute bulk imports,
  ``MAX_BULK_IMPORT_JSON_SIZE`` (default 10 MB; all of BJCP 2021 is 332 KB);
* a recipe PUT/PATCH, because the recipe page sends a photo as a ``data:``
  URL in ``image_url``: room for a base64 photo as large as an attachment,
  plus the JSON cap.

``GET /api/upload-limits`` (``limits_for_clients``) tells the frontend the
same numbers, so it can refuse an oversized file before sending it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, UploadFile

from config import settings

__all__ = [
    "CHUNK_SIZE",
    "FORM_OVERHEAD",
    "UploadBodyLimitMiddleware",
    "attachment_limit",
    "body_too_large",
    "brewfather_limit",
    "bulk_import_json_limit",
    "json_body_limit",
    "json_default_limit",
    "limits_for_clients",
    "recipe_write_json_limit",
    "read_upload_capped",
    "save_upload_capped",
    "supplier_import_limit",
    "supplier_import_row_limit",
    "too_large",
    "too_many_rows",
    "xml_limit",
]

#: Bytes read per step. Small enough that the overshoot past a limit is
#: negligible, large enough that a 10 MB file is 160 reads.
CHUNK_SIZE = 64 * 1024

#: Room in a multipart body for what is not the file: the boundaries, the part
#: headers and short form fields such as ``category`` and ``description``.
FORM_OVERHEAD = 1024 * 1024


def xml_limit() -> int:
    """The cap for a BeerXML or references import, in bytes."""
    return settings.MAX_XML_UPLOAD_SIZE


def attachment_limit() -> int:
    """The cap for a recipe or order attachment, in bytes."""
    return settings.MAX_UPLOAD_SIZE


def brewfather_limit() -> int:
    """The cap for a Brewfather export import, in bytes."""
    return settings.MAX_BREWFATHER_UPLOAD_SIZE


def supplier_import_limit() -> int:
    """The cap for a supplier product CSV or JSON import, in bytes."""
    return settings.MAX_SUPPLIER_IMPORT_SIZE


def supplier_import_row_limit() -> int:
    """The most products one supplier CSV or JSON import may carry."""
    return settings.MAX_SUPPLIER_IMPORT_ROWS


def json_default_limit() -> int:
    """The cap for a request body that is not a multipart upload, in bytes."""
    return settings.MAX_JSON_BODY_SIZE


def bulk_import_json_limit() -> int:
    """The cap for a JSON bulk import (beer styles, substitutes), in bytes."""
    return settings.MAX_BULK_IMPORT_JSON_SIZE


def recipe_write_json_limit() -> int:
    """The cap for a recipe PUT or PATCH, which may carry a photo.

    The recipe page reads the chosen photo as a ``data:`` URL and sends it in
    ``image_url``. Base64 is 4 bytes for every 3, and the rest of the recipe
    gets the ordinary JSON cap.
    """
    return -(-attachment_limit() // 3) * 4 + json_default_limit()


#: Non-multipart routes that take more than ``MAX_JSON_BODY_SIZE``:
#: (methods, path pattern, limit). The pattern must match the whole path.
_JSON_BODY_OVERRIDES = (
    (
        frozenset({"POST"}),
        re.compile(r"/api/beer-styles/bulk-import/?"),
        bulk_import_json_limit,
    ),
    (
        frozenset({"POST"}),
        re.compile(r"/api/substitutes/bulk-import/?"),
        bulk_import_json_limit,
    ),
    (
        frozenset({"PUT", "PATCH"}),
        re.compile(r"/api/recipes/\d+/?"),
        recipe_write_json_limit,
    ),
)


def json_body_limit(method: str, path: str) -> int:
    """The cap for a non-multipart body sent with ``method`` to ``path``."""
    for methods, pattern, limit in _JSON_BODY_OVERRIDES:
        if method in methods and pattern.fullmatch(path):
            return limit()
    return json_default_limit()


def limits_for_clients() -> dict:
    """Every size cap a client needs to check a file before sending it.

    Sizes in bytes. Nothing here is a secret: each number is already in the
    413 a request past it gets.
    """
    return {
        "attachment": attachment_limit(),
        "xml_import": xml_limit(),
        "brewfather_import": brewfather_limit(),
        "supplier_import": supplier_import_limit(),
        "supplier_import_rows": supplier_import_row_limit(),
        "json_body": json_default_limit(),
        "bulk_import_json": bulk_import_json_limit(),
    }


def _largest_file_limit() -> int:
    return max(
        xml_limit(), attachment_limit(), brewfather_limit(), supplier_import_limit()
    )


def _megabytes(limit: int) -> str:
    return f"{limit / (1024 * 1024):g} MB"


def too_large(limit: int) -> HTTPException:
    """The 413 every capped upload answers with."""
    return HTTPException(
        status_code=413,
        detail=f"File too large. The maximum size is {_megabytes(limit)}.",
    )


def body_too_large(limit: int) -> HTTPException:
    """The 413 for a non-multipart (JSON) request body past its cap."""
    return HTTPException(
        status_code=413,
        detail=f"Request too large. The maximum size is {_megabytes(limit)}.",
    )


def too_many_rows(limit: int) -> HTTPException:
    """The 413 for an import with more rows than it may carry."""
    return HTTPException(
        status_code=413,
        detail=(
            f"Too many rows. One import takes at most {limit:,} products; "
            "split the file and import the parts one at a time."
        ),
    )


async def read_upload_capped(file: UploadFile, limit: int) -> bytes:
    """The upload's bytes, read in chunks; 413 once it passes ``limit``.

    At most ``limit + CHUNK_SIZE`` bytes are ever held.
    """
    chunks = []
    total = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise too_large(limit)
        chunks.append(chunk)
    return b"".join(chunks)


def save_upload_capped(source: BinaryIO, destination: Path, limit: int) -> int:
    """Copy ``source`` to ``destination`` in chunks and return the size.

    Stops with 413 once the copy passes ``limit``. On any failure the
    partial file is removed, so a refused upload leaves nothing behind.
    """
    total = 0
    try:
        with open(destination, "wb") as out:
            while True:
                chunk = source.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise too_large(limit)
                out.write(chunk)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return total


class UploadBodyLimitMiddleware:
    """Refuse a request body larger than its cap, before anything reads it.

    Pure ASGI, so it sees the body before Starlette's multipart parser or
    FastAPI's JSON parsing does. A ``multipart/form-data`` body is capped at
    the biggest upload limit plus ``FORM_OVERHEAD``; any other body at
    ``json_body_limit`` for its route (#554). The body's messages are passed
    on as they arrive, never buffered here, so an upload still streams.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if _is_multipart(scope):
            file_limit = _largest_file_limit()
            limit = file_limit + FORM_OVERHEAD
            refusal = too_large(file_limit)
        else:
            limit = json_body_limit(scope.get("method", ""), scope.get("path", ""))
            refusal = body_too_large(limit)

        length = _content_length(scope)
        if length is not None and length > limit:
            await _send_413(send, refusal)
            return

        received = 0
        exceeded = False
        response_started = False

        async def capped_receive():
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # Tell the app the client went away: it stops reading
                    # and its own answer is dropped below in favour of 413.
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            nonlocal response_started
            if exceeded and not response_started:
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, capped_receive, guarded_send)
        except Exception:
            if not (exceeded and not response_started):
                raise
        if exceeded and not response_started:
            await _send_413(send, refusal)


def _is_multipart(scope) -> bool:
    for name, value in scope.get("headers", ()):
        if name == b"content-type":
            return value.lower().startswith(b"multipart/form-data")
    return False


def _content_length(scope):
    for name, value in scope.get("headers", ()):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _send_413(send, refusal: HTTPException) -> None:
    body = json.dumps({"detail": refusal.detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
