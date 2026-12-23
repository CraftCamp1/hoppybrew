"""The photos of the Tasting Journal, as files (``0106``).

A photo is somebody's own picture from their own phone, so two things matter
more than for a shop's product picture (``modules/product_image_store.py``):

* **Nothing of the upload is kept but its pixels.** A phone writes the place
  (GPS), the time and the phone's model into a photo. The app removes that
  before it sends one, and this does it again for whatever else sends one: the
  picture is decoded, turned the right way up, and its pixels are copied into a
  new image that never had metadata.
* **Only its owner sees it.** The name on disk is random, the folder is not
  served, and ``api/endpoints/journal.py`` checks whose it is.

Stored as JPEG, the picture at most :data:`EDGE_PX` on its long side (enough to
read the small print of a label) and a thumbnail for the list, under
``<UPLOAD_DIR>/journal/<user id>/``; ``journal/none/`` with sign-in switched off.
"""

from __future__ import annotations

import io
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from sqlalchemy.orm import Session

import Database.Models as models
from config import settings
from logger_config import get_logger
from modules.product_image_store import sniff_image

logger = get_logger(__name__)

JOURNAL_DIR = "journal"
EDGE_PX = 2000
THUMB_PX = 400
QUALITY = 88
THUMB_QUALITY = 78
#: What an AI provider is sent: small print is readable, and it is about the
#: size the providers make of a larger one before they look at it.
READING_PX = 1568
READING_QUALITY = 85

#: One upload. The app sends about 1 MB; this is room for a photo straight
#: from a phone's camera, sent by something else.
MAX_PHOTO_BYTES = 15 * 1024 * 1024
#: More than the 50 megapixels of today's phones; a "bomb" is far more.
MAX_PIXELS = 64_000_000

# Decoding a large photo takes some 200 MB for a moment. Two at a time, however
# many arrive: a phone sends one after the other anyway.
_decoding = threading.BoundedSemaphore(2)

# What an iPhone calls HEIC, and its relatives: ``....ftypheic``.
_HEIF_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1", b"avif"}

_FILE_NAME = re.compile(r"[0-9a-f]{32}(-thumb)?\.jpg(\.tmp)?")


class PhotoRefused(Exception):
    """Not a photo this keeps, with the sentence for the user."""

    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class StoredPhoto:
    #: Relative to UPLOAD_DIR.
    file: str
    width: int
    height: int
    size_bytes: int


def _check(data: bytes) -> None:
    if data[4:8] == b"ftyp" and data[8:12] in _HEIF_BRANDS:
        raise PhotoRefused(
            "This photo is in the HEIC format, which HoppyBrew cannot read. Save "
            "it as JPEG and add it again. On an iPhone: Settings, Camera, "
            "Formats, Most Compatible."
        )
    if sniff_image(data) not in ("jpeg", "png", "webp"):
        raise PhotoRefused("This file is not a photo. Choose a JPEG, PNG or WebP picture.")


def _clean(data: bytes):
    """The picture upright, at most ``EDGE_PX``, with nothing but its pixels."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > MAX_PIXELS:
            raise PhotoRefused(
                f"This photo is too large. The limit is {MAX_PIXELS // 1_000_000} megapixels."
            )
        # A JPEG can be decoded at a half or a quarter: less memory and time.
        image.draft("RGB", (EDGE_PX, EDGE_PX))
        image.load()
        upright = ImageOps.exif_transpose(image)
        upright = upright.convert("RGBA" if upright.has_transparency_data else "RGB")
        upright.thumbnail((EDGE_PX, EDGE_PX), Image.Resampling.LANCZOS)
        # A new image and not ``upright`` itself: Pillow carries a file's
        # comment and more over to what it saves.
        clean = Image.new("RGB", upright.size, "white")
        clean.paste(upright, mask=upright if upright.mode == "RGBA" else None)
        return clean


def _jpeg(image, quality: int) -> bytes:
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=quality, optimize=True)
    return out.getvalue()


def journal_root() -> Path:
    return (Path(settings.UPLOAD_DIR) / JOURNAL_DIR).resolve()


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def thumb_of(file: str) -> str:
    return file.removesuffix(".jpg") + "-thumb.jpg"


def store(data: bytes, user_id: Optional[int]) -> StoredPhoto:
    """Check ``data``, make the two files and return the picture's."""
    _check(data)
    with _decoding:
        try:
            image = _clean(data)
        except PhotoRefused:
            raise
        except Exception as exc:  # Pillow's own errors: cut off, broken, a bomb
            logger.info("journal: a photo could not be read (%s)", type(exc).__name__)
            raise PhotoRefused(
                "This photo is damaged or incomplete and could not be read."
            ) from exc
        picture = _jpeg(image, QUALITY)
        width, height = image.size
        image.thumbnail((THUMB_PX, THUMB_PX))
        thumb = _jpeg(image, THUMB_QUALITY)

    folder = "none" if user_id is None else str(int(user_id))
    file = f"{JOURNAL_DIR}/{folder}/{secrets.token_hex(16)}.jpg"
    path = Path(settings.UPLOAD_DIR) / file
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write(path, picture)
        _write(Path(settings.UPLOAD_DIR) / thumb_of(file), thumb)
    except OSError:
        remove([file])
        raise
    return StoredPhoto(file, width, height, len(picture) + len(thumb))


def path_of(file: str) -> Optional[Path]:
    """The stored file, or None; never one outside ``<UPLOAD_DIR>/journal``."""
    path = (Path(settings.UPLOAD_DIR) / file).resolve()
    if not path.is_relative_to(journal_root()) or not path.is_file():
        return None
    return path


def for_reading(file: str) -> Optional[bytes]:
    """The stored picture, smaller, for the AI provider; None when it is gone.

    Made from the pixels again, like the stored one, so it has no metadata.
    """
    from PIL import Image

    path = path_of(file)
    if path is None:
        return None
    with _decoding, Image.open(path) as image:
        image.draft("RGB", (READING_PX, READING_PX))
        picture = image.convert("RGB")
        picture.thumbnail((READING_PX, READING_PX), Image.Resampling.LANCZOS)
        clean = Image.new("RGB", picture.size)
        clean.paste(picture)
        return _jpeg(clean, READING_QUALITY)


def remove(files: Iterable[str]) -> None:
    """Delete these photos' files. Call it after the commit that forgets them:
    a file too many is cleaned up later, a file too few is a lost photo."""
    for file in files:
        for name in (file, thumb_of(file)):
            path = path_of(name)
            try:
                if path is not None:
                    path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("journal: a deleted photo's file stays: %s", exc)


# --------------------------------------------------------------------------
# Leftovers
# --------------------------------------------------------------------------

_SWEEP_EVERY = 24 * 3600
_LEFTOVER_AGE = 24 * 3600
_swept_at: Optional[float] = None


def remove_leftovers(db: Session, *, older_than: float = _LEFTOVER_AGE) -> int:
    """Delete the files no photo points at: the app stopped between writing a
    file and saving its row, or an account was deleted in SQL.

    Only files with a name that :func:`store` gives, straight in a user's
    folder, not a link, and a day old: an upload may be busy this moment.
    """
    known = set()
    for (file,) in db.query(models.TastingPhoto.file):
        known.update((file, thumb_of(file)))
    before, removed = time.time() - older_than, 0
    root = journal_root()
    for path in root.glob("*/*") if root.is_dir() else ():
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            continue
        if not _FILE_NAME.fullmatch(path.name):
            continue
        if f"{JOURNAL_DIR}/{path.parent.name}/{path.name}" in known:
            continue
        if path.stat().st_mtime < before:
            path.unlink(missing_ok=True)
            removed += 1
    if removed:
        logger.info("journal: removed %d leftover file(s)", removed)
    return removed


def sweep_now_and_then(db: Session) -> None:
    """:func:`remove_leftovers`, at most once a day; an error is only logged."""
    global _swept_at
    now = time.monotonic()
    if _swept_at is not None and now - _swept_at < _SWEEP_EVERY:
        return
    _swept_at = now
    try:
        remove_leftovers(db)
    except Exception:
        logger.exception("journal: cleaning up leftover files failed")
