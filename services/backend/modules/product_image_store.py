"""Local copies of supplier product pictures (#690).

The owner wants every product's picture in HoppyBrew itself, so the app
still shows it when the shop changes or drops it. After a scrape's catalogue
pass, ``store_missing_images`` downloads the main picture of each of the
supplier's products that has none stored (or whose picture URL changed),
through the same polite fetcher as the scrape -- the same robots.txt, the
same delay, one request at a time.

A download is kept only if it is a picture: the ``Content-Type`` says
image/*, the first bytes are a JPEG, PNG, GIF or WebP signature, it is at
most ``MAX_IMAGE_BYTES``, and Pillow opens it (decompression bombs refused).
It is then shrunk to ``MAX_EDGE_PX`` on its long edge and stored as WebP
under ``<UPLOAD_DIR>/products/<supplier_id>/<sha256 of the original>.webp``:
identical pictures are stored once, and a re-run that finds the same URL and
the file in place downloads nothing.

The product keeps ``image_url`` (the shop's) and gains ``image_local_path``
(relative to UPLOAD_DIR); ``product_data.image_source_url`` and
``image_sha256`` say what the copy was made from. ``resolve_local_image``
is the only way back from a stored path to a file, and refuses anything that
would leave ``<UPLOAD_DIR>/products``.

Files go again (#706) when nothing points at them: ``remove_images_if_unused``
after a product is deleted, ``remove_unreferenced_images`` after its supplier
is deleted and at the end of each picture pass (a replaced picture). Both
remove only regular .webp/.tmp files straight inside a supplier's numbered
folder, never through a symlink.
"""

from __future__ import annotations

import hashlib
import io
import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from logger_config import get_logger

logger = get_logger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_EDGE_PX = 800
WEBP_QUALITY = 80
# Pillow's own bomb limit is ~89 Mpx; a product photo needs far less.
MAX_PIXELS = 40_000_000
PRODUCTS_DIR = "products"

_SIGNATURES = (
    (b"\xff\xd8\xff", "jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)


class ImageRejected(Exception):
    """The download is not a picture this store keeps."""


def sniff_image(data: bytes) -> Optional[str]:
    """The picture format the first bytes say, or None."""
    for signature, kind in _SIGNATURES:
        if data.startswith(signature):
            return kind
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def process_image(data: bytes) -> bytes:
    """Check ``data`` is a picture and return it as a WebP of at most 800 px."""
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageRejected(f"larger than {MAX_IMAGE_BYTES} bytes")
    if sniff_image(data) is None:
        raise ImageRejected("not a JPEG, PNG, GIF or WebP file")
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                probe.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.seek(0)
                image.load()
                has_alpha = image.mode in ("RGBA", "LA", "PA") or (
                    image.mode == "P" and "transparency" in image.info
                )
                image = image.convert("RGBA" if has_alpha else "RGB")
                image.thumbnail((MAX_EDGE_PX, MAX_EDGE_PX))
                out = io.BytesIO()
                image.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
                return out.getvalue()
    except ImageRejected:
        raise
    except Exception as exc:  # Pillow's errors, bombs included
        raise ImageRejected(f"not a readable picture ({type(exc).__name__})") from exc


def products_root(upload_dir: Path) -> Path:
    return (Path(upload_dir) / PRODUCTS_DIR).resolve()


def resolve_local_image(upload_dir: Path, relative_path: Optional[str]) -> Optional[Path]:
    """The stored file for ``relative_path``, or None.

    None for anything that does not resolve to a file inside
    ``<upload_dir>/products`` -- ``..``, an absolute path, a symlink out.
    """
    if not relative_path:
        return None
    root = products_root(upload_dir)
    candidate = (Path(upload_dir) / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


@dataclass
class ImageRunStats:
    stored: int = 0
    reused: int = 0
    skipped: int = 0
    failed: int = 0
    bytes_written: int = 0
    # Files no product shows any more (a replaced picture), removed at the
    # end of a run that went through (#706).
    removed: int = 0
    errors: List[dict] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"images: {self.stored} stored, {self.reused} already stored, "
            f"{self.failed} failed, {self.bytes_written} bytes written"
        )


def _read_capped(response) -> bytes:
    """The body, refusing it past MAX_IMAGE_BYTES without reading it all."""
    length = (getattr(response, "headers", None) or {}).get("Content-Length")
    try:
        if length is not None and int(length) > MAX_IMAGE_BYTES:
            raise ImageRejected(f"larger than {MAX_IMAGE_BYTES} bytes")
    except ValueError:
        pass
    iter_content = getattr(response, "iter_content", None)
    if not callable(iter_content):
        data = getattr(response, "content", b"") or b""
        if len(data) > MAX_IMAGE_BYTES:
            raise ImageRejected(f"larger than {MAX_IMAGE_BYTES} bytes")
        return data
    chunks = []
    total = 0
    for chunk in iter_content(chunk_size=64 * 1024):
        total += len(chunk)
        if total > MAX_IMAGE_BYTES:
            raise ImageRejected(f"larger than {MAX_IMAGE_BYTES} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


def needs_image(product, upload_dir: Path) -> bool:
    """True when ``product`` has a picture URL but no current local copy."""
    if not product.image_url:
        return False
    data = product.product_data if isinstance(product.product_data, dict) else {}
    if data.get("image_source_url") != product.image_url:
        return True
    return resolve_local_image(upload_dir, product.image_local_path) is None


def store_image_bytes(upload_dir: Path, supplier_id: int, original: bytes) -> tuple:
    """Process and store ``original``; returns ``(relative_path, sha256, written)``."""
    digest = hashlib.sha256(original).hexdigest()
    relative = f"{PRODUCTS_DIR}/{int(supplier_id)}/{digest[:32]}.webp"
    target = Path(upload_dir) / relative
    if target.is_file():
        return relative, digest, 0
    processed = process_image(original)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    with open(tmp, "wb") as handle:
        handle.write(processed)
    os.replace(tmp, target)
    return relative, digest, len(processed)


def download_image(fetch: Callable[[str], object], url: str, upload_dir: Path, supplier_id: int) -> tuple:
    """Fetch ``url`` and store it as a supplier's picture; returns
    ``(relative_path, sha256, written)``. Raises ``ImageRejected`` when the
    answer is not a picture this store keeps, and whatever ``fetch`` raises."""
    response = fetch(url)
    content_type = ((getattr(response, "headers", None) or {}).get("Content-Type") or "").lower()
    if not content_type.startswith("image/"):
        raise ImageRejected(f"Content-Type {content_type or 'missing'}")
    original = _read_capped(response)
    return store_image_bytes(upload_dir, supplier_id, original)


def store_product_image(db: Session, product, fetch: Callable[[str], object], upload_dir: Path) -> int:
    """Download and store one product's picture (its ``image_url``) and
    commit; returns the bytes written (0 when the file was already there).
    The Load Images button's way in (#706); raises like ``download_image``."""
    url = product.image_url
    relative, digest, written = download_image(fetch, url, upload_dir, product.supplier_id)
    _record_image(product, url, relative, digest)
    db.commit()
    return written


def _record_image(product, url: str, relative: str, digest: str) -> None:
    data = dict(product.product_data) if isinstance(product.product_data, dict) else {}
    data["image_source_url"] = url
    data["image_sha256"] = digest
    product.product_data = data
    product.image_local_path = relative


def store_missing_images(
    db: Session,
    supplier_id: int,
    fetch: Callable[[str], object],
    upload_dir: Path,
    *,
    product_ids: Optional[set] = None,
    limit: Optional[int] = None,
    should_stop: Callable[[], bool] = lambda: False,
) -> ImageRunStats:
    """Download and store the missing pictures of a supplier's products.

    ``fetch(url)`` returns a streamed response (the scrape's polite fetcher)
    and raises on failure. ``product_ids`` limits the run to those products
    (a quick scrape's); ``limit`` caps the downloads. Each stored picture is
    committed at once, so an interrupted run keeps what it got.
    """
    from Services.Scrapers.polite_fetcher import TooManyErrors

    stats = ImageRunStats()
    query = db.query(supplier_models.SupplierProduct).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id,
        supplier_models.SupplierProduct.image_url.isnot(None),
    ).order_by(supplier_models.SupplierProduct.id)
    downloads = 0
    # Several products often share one picture (a shop's placeholder, the
    # same photo for each size): it is fetched once per run.
    done: dict = {}
    failed: set = set()
    for product in query.all():
        if product_ids is not None and product.id not in product_ids:
            continue
        if not needs_image(product, upload_dir):
            stats.skipped += 1
            continue
        if limit is not None and downloads >= limit:
            break
        if should_stop():
            break
        url = product.image_url
        if url in failed:
            stats.failed += 1
            continue
        if url in done:
            relative, digest = done[url]
            _record_image(product, url, relative, digest)
            db.commit()
            stats.reused += 1
            continue
        downloads += 1
        try:
            relative, digest, written = download_image(fetch, url, upload_dir, supplier_id)
        except TooManyErrors:
            raise
        except Exception as exc:
            stats.failed += 1
            stats.errors.append({"url": url, "error": f"image: {exc}"})
            failed.add(url)
            continue
        done[url] = (relative, digest)
        _record_image(product, url, relative, digest)
        db.commit()
        if written:
            stats.stored += 1
            stats.bytes_written += written
        else:
            stats.reused += 1
    # Every product's picture is current now, so a file none of them points
    # at is a picture the shop replaced: it goes (#706).
    stats.removed = remove_unreferenced_images(db, upload_dir, supplier_id)
    return stats


def stored_bytes(upload_dir: Path, supplier_id: int) -> int:
    folder = Path(upload_dir) / PRODUCTS_DIR / str(int(supplier_id))
    if not folder.is_dir():
        return 0
    return sum(f.stat().st_size for f in folder.glob("*.webp") if f.is_file())


# ----------------------------------------------------------------------
# Removing stored pictures (#706)
# ----------------------------------------------------------------------
#
# Deleting a product or a supplier, or replacing a picture, used to leave the
# file in the uploads volume. Removal is deliberately narrow: only regular
# files (never a symlink, never a folder) ending in .webp or .tmp, directly
# inside ``<upload_dir>/products/<supplier id>/`` (a folder named by a number
# that is itself not a symlink), and only when no product still points at
# that file. Anything else is left where it is and logged.

_REMOVABLE_SUFFIXES = (".webp", ".tmp")


def _supplier_folder(upload_dir: Path, supplier_id: int) -> Optional[Path]:
    """``<upload_dir>/products/<supplier_id>``, or None when it is missing,
    a symlink, or would resolve anywhere but straight inside the products
    folder."""
    root = products_root(upload_dir)
    folder = Path(upload_dir) / PRODUCTS_DIR / str(int(supplier_id))
    if folder.is_symlink() or not folder.is_dir():
        return None
    if folder.resolve().parent != root:
        return None
    return folder


def _removable(path: Path, root: Path) -> bool:
    """A regular stored picture file straight inside a supplier's folder."""
    if path.is_symlink() or not path.is_file():
        return False
    if path.suffix not in _REMOVABLE_SUFFIXES:
        return False
    parent = path.parent
    if parent.is_symlink() or not parent.name.isdigit():
        return False
    return parent.resolve().parent == root


def _referenced_paths(db: Session, upload_dir: Path, supplier_id: Optional[int] = None) -> set:
    """The resolved files some product still points at."""
    query = db.query(supplier_models.SupplierProduct.image_local_path).filter(
        supplier_models.SupplierProduct.image_local_path.isnot(None)
    )
    if supplier_id is not None:
        # A product moved to another supplier keeps its old folder's file:
        # match the folder in the path, not only the product's supplier.
        prefix = f"{PRODUCTS_DIR}/{int(supplier_id)}/"
        query = query.filter(or_(
            supplier_models.SupplierProduct.supplier_id == supplier_id,
            supplier_models.SupplierProduct.image_local_path.like(f"%{prefix}%"),
        ))
    referenced = set()
    for (relative,) in query:
        path = resolve_local_image(upload_dir, relative)
        if path is not None:
            referenced.add(path)
    return referenced


def _unlink(path: Path) -> bool:
    try:
        path.unlink()
        return True
    except OSError as exc:
        logger.warning("Could not remove stored picture %s: %s", path, exc)
        return False


def remove_images_if_unused(db: Session, upload_dir: Path, relative_paths) -> int:
    """Remove the stored files of ``relative_paths`` (a deleted product's
    ``image_local_path``) that no product points at any more. Returns how
    many files went. A path outside the products folder removes nothing."""
    root = products_root(upload_dir)
    candidates = set()
    for relative in relative_paths:
        if not relative:
            continue
        candidate = Path(upload_dir) / relative
        # ``resolve_local_image`` refuses ``..``, absolute paths and links
        # out; the unresolved path must be the same file, so a symlink
        # inside the folder is not followed to its target either.
        resolved = resolve_local_image(upload_dir, relative)
        if resolved is None or candidate.is_symlink():
            continue
        if _removable(resolved, root):
            candidates.add(resolved)
    if not candidates:
        return 0
    still_used = _referenced_paths(db, upload_dir)
    return sum(1 for path in sorted(candidates - still_used) if _unlink(path))


def remove_unreferenced_images(db: Session, upload_dir: Path, supplier_id: int) -> int:
    """Remove the files in a supplier's picture folder that no product points
    at, and the folder itself once it is empty. Returns how many files went.

    After a supplier is deleted none of its products is left, so this empties
    its folder; after a scrape's picture pass it removes replaced pictures.
    """
    folder = _supplier_folder(upload_dir, supplier_id)
    if folder is None:
        return 0
    root = products_root(upload_dir)
    still_used = _referenced_paths(db, upload_dir, supplier_id)
    removed = 0
    for entry in sorted(folder.iterdir()):
        if not _removable(entry, root):
            continue
        if entry.resolve() in still_used:
            continue
        if _unlink(entry):
            removed += 1
    try:
        folder.rmdir()  # only when empty
    except OSError:
        pass
    return removed
