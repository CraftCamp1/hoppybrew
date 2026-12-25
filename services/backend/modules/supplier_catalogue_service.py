"""Writing a scraped catalogue into ``supplier_products`` (#690).

``CatalogueSync`` takes the products one catalogue scraper yields for one
supplier and keeps the table in step with the shop:

* **No duplicates.** A product is found again by the shop's id for it
  (``external_product_id``), else by its shop SKU (the old catalogue import
  stored SKUs there), else by its product URL -- compared without scheme,
  ``www.``, query or trailing slash, so the 249 rows from the one-off import
  are updated rather than doubled. A row found by URL or SKU is given the
  scraper's id, so the next run finds it directly.
* **Price history.** A new product with a price gets its first
  ``product_price_history`` row; a changed price gets another
  (``source="scraper"``). An unchanged price writes nothing.
* **Availability** follows the shop. A shop that does not say leaves it
  as it was.
* **Gone, not deleted.** After a complete run, the supplier's products the
  run did not see get ``disappeared_at`` and ``in_stock = False``; a product
  that comes back is listed again (``disappeared_at`` cleared). An incomplete
  run (a quick scrape, a failed listing page) marks nothing, and nor does a
  run that saw fewer than half the products listed before -- that is a
  broken shop or scraper, not a closing-down sale.
* Hand-made decisions stay: a product the brewer reviewed keeps the category
  he gave it.
* **Our categories and tags** (#711) are worked out again for every product
  written, from its name, shop category path and coarse category.

No FastAPI here; the session is passed in and committed in batches.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set
from urllib.parse import unquote, urlparse

from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from Database.timestamps import utc_now
from logger_config import get_logger
from modules.product_taxonomy_service import apply_taxonomy

logger = get_logger(__name__)

COMMIT_EVERY = 100
# A complete run that sees less than this share of the products listed
# before does not mark the rest gone.
MIN_SEEN_SHARE_TO_MARK_GONE = 0.5

# Column widths (supplier_products).
_WIDTH = {
    "name": 500,
    "manufacturer": 255,
    "category": 100,
    "package_size": 50,
    "package_unit": 20,
    "image_url": 1000,
    "product_url": 1000,
    "external_product_id": 255,
    "ebc_color": 20,
}


def normalize_url(url: Optional[str]) -> str:
    """``shop.example.com/pale-malt`` for ``https://www.shop.example.com/pale-malt/?x=1``."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = unquote(parsed.path or "").rstrip("/").lower()
    return f"{host}{path}"


def _cut(value: Optional[str], field: str) -> Optional[str]:
    if value is None:
        return None
    text = str(value)
    return text[: _WIDTH[field]] if len(text) > _WIDTH[field] else text


def _price(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


class CatalogueSync:
    """Upsert one supplier's scraped products; then mark the missing ones."""

    def __init__(self, db: Session, supplier_id: int, *, now=None):
        self.db = db
        self.supplier_id = supplier_id
        self.now = now or utc_now()
        self.seen_ids: Set[int] = set()
        # The external ids of the rows this run has already written.
        self._claimed: Set[str] = set()
        self.created = 0
        self.updated = 0
        self.unchanged = 0
        self.price_changes = 0
        self._pending = 0
        rows = (
            db.query(supplier_models.SupplierProduct)
            .filter(supplier_models.SupplierProduct.supplier_id == supplier_id)
            .all()
        )
        self._by_ext: Dict[str, supplier_models.SupplierProduct] = {}
        self._by_url: Dict[str, List[supplier_models.SupplierProduct]] = {}
        for row in rows:
            self._index(row)
        self.listed_before = sum(1 for r in rows if r.disappeared_at is None)

    # ------------------------------------------------------------------

    def _index(self, row) -> None:
        if row.external_product_id:
            self._by_ext[row.external_product_id] = row
        key = normalize_url(row.product_url)
        if key:
            bucket = self._by_url.setdefault(key, [])
            if row not in bucket:
                bucket.append(row)

    def _seen(self, row) -> None:
        self.seen_ids.add(row.id)
        if row.external_product_id:
            self._claimed.add(row.external_product_id)
        self._index(row)

    def find(self, item: Dict[str, Any]):
        ext = item.get("external_id")
        if ext and str(ext) in self._by_ext:
            return self._by_ext[str(ext)]
        sku = item.get("sku")
        if sku and str(sku) in self._by_ext:
            row = self._by_ext[str(sku)]
            if row.id not in self.seen_ids:
                return row
        candidates = [
            r for r in self._by_url.get(normalize_url(item.get("url")), [])
            if r.id not in self.seen_ids
        ]
        if not candidates:
            return None
        if len(candidates) == 1:
            row = candidates[0]
            # A row that already belongs to another product of this run's
            # id scheme (one URL, several variants) is not this one.
            if row.external_product_id and ext and row.external_product_id in self._claimed:
                return None
            return row
        name = (item.get("name") or "").casefold()
        for row in candidates:
            if (row.name or "").casefold() == name:
                return row
        without_id = [r for r in candidates if not r.external_product_id]
        return without_id[0] if len(without_id) == 1 else None

    # ------------------------------------------------------------------

    def upsert(self, item: Dict[str, Any]) -> str:
        """Create or update one product. Returns created/updated/unchanged."""
        name = _cut((item.get("name") or "").strip(), "name")
        url = _cut((item.get("url") or "").strip(), "product_url")
        if not name or not url:
            raise ValueError("A scraped product needs a name and a URL")

        item = _tidy_package(item)
        row = self.find(item)
        if row is None:
            result = self._create(item, name, url)
        else:
            result = self._update(row, item, name, url)
        self._pending += 1
        if self._pending >= COMMIT_EVERY:
            self.flush()
        return result

    def flush(self) -> None:
        self.db.commit()
        self._pending = 0

    def _product_data(self, item: Dict[str, Any], current: Optional[dict]) -> dict:
        data = dict(current) if isinstance(current, dict) else {}
        if item.get("category_path"):
            data["shop_category_path"] = item["category_path"]
        if item.get("sku"):
            data["sku"] = item["sku"]
        if item.get("availability"):
            data["availability_text"] = item["availability"]
        for key, value in (item.get("extra") or {}).items():
            if value is not None:
                data[key] = value
        return data

    def _create(self, item, name, url) -> str:
        price = _price(item.get("price"))
        in_stock = item.get("in_stock")
        row = supplier_models.SupplierProduct(
            supplier_id=self.supplier_id,
            external_product_id=(
                _cut(str(item["external_id"]), "external_product_id") if item.get("external_id") else None
            ),
            product_url=url,
            name=name,
            manufacturer=_cut(item.get("manufacturer"), "manufacturer"),
            category=_cut(item.get("category"), "category"),
            price=price,
            currency=(item.get("currency") or "EUR")[:3],
            package_size=_cut(item.get("package_size"), "package_size"),
            package_unit=_cut(item.get("package_unit"), "package_unit"),
            package_size_value=item.get("package_size_value"),
            price_per_unit=_per_unit(price, item.get("package_size_value")),
            in_stock=True if in_stock is None else bool(in_stock),
            description=item.get("description"),
            image_url=_cut(item.get("image_url"), "image_url"),
            ebc_color=_cut(item.get("ebc_color"), "ebc_color"),
            product_data=self._product_data(item, None),
            match_status="pending",
            first_seen_at=self.now,
            last_seen_at=self.now,
        )
        apply_taxonomy(row)
        self.db.add(row)
        self.db.flush()
        if price is not None:
            self.db.add(supplier_models.ProductPriceHistory(
                product_id=row.id,
                price=price,
                currency=row.currency,
                recorded_at=self.now,
                source="scraper",
                note="First seen by the scraper",
            ))
        self._seen(row)
        self.created += 1
        return "created"

    def _update(self, row, item, name, url) -> str:
        changed = False

        def set_if(attr: str, value, *, when=True) -> None:
            nonlocal changed
            if when and value is not None and getattr(row, attr) != value:
                setattr(row, attr, value)
                changed = True

        ext = item.get("external_id")
        if ext and row.external_product_id != str(ext):
            other = self._by_ext.get(str(ext))
            if other is None or other is row:
                if row.external_product_id and self._by_ext.get(row.external_product_id) is row:
                    del self._by_ext[row.external_product_id]
                row.external_product_id = _cut(str(ext), "external_product_id")
                self._by_ext[row.external_product_id] = row
                changed = True

        set_if("name", name)
        if row.product_url != url:
            # Only when no other row of this supplier already has the URL
            # without an external id (uq_sp_sid_url_noext).
            set_if("product_url", url)
        set_if("manufacturer", _cut(item.get("manufacturer"), "manufacturer"))
        set_if("category", _cut(item.get("category"), "category"), when=not row.manually_reviewed)

        price = _price(item.get("price"))
        if price is not None and (row.price is None or Decimal(str(row.price)) != price):
            old = row.price
            self.db.add(supplier_models.ProductPriceHistory(
                product_id=row.id,
                price=price,
                currency=(item.get("currency") or row.currency or "EUR")[:3],
                recorded_at=self.now,
                source="scraper",
                note=(f"Price changed from {old} to {price}" if old is not None else "First price seen by the scraper"),
            ))
            row.price = price
            self.price_changes += 1
            changed = True
        set_if("currency", (item.get("currency") or "")[:3] or None)

        set_if("package_size", _cut(item.get("package_size"), "package_size"))
        set_if("package_unit", _cut(item.get("package_unit"), "package_unit"))
        size_value = item.get("package_size_value")
        if size_value is not None and (
            row.package_size_value is None
            or Decimal(str(row.package_size_value)) != Decimal(str(size_value))
        ):
            row.package_size_value = size_value
            changed = True
        per_unit = _per_unit(_price(row.price), row.package_size_value)
        if per_unit is not None and (row.price_per_unit is None or Decimal(str(row.price_per_unit)) != per_unit):
            row.price_per_unit = per_unit
            changed = True

        in_stock = item.get("in_stock")
        if in_stock is not None:
            set_if("in_stock", bool(in_stock))
        elif row.disappeared_at is not None:
            # Listed again by a shop that does not say whether it has stock.
            set_if("in_stock", True)
        set_if("image_url", _cut(item.get("image_url"), "image_url"))
        set_if("description", item.get("description"))
        set_if("ebc_color", _cut(item.get("ebc_color"), "ebc_color"))

        data = self._product_data(item, row.product_data)
        if data != (row.product_data or {}):
            row.product_data = data
            changed = True

        if row.disappeared_at is not None:
            row.disappeared_at = None
            changed = True
        if apply_taxonomy(row):
            changed = True
        row.last_seen_at = self.now
        if changed:
            row.updated_at = self.now
        self._seen(row)
        if changed:
            self.updated += 1
            return "updated"
        self.unchanged += 1
        return "unchanged"

    # ------------------------------------------------------------------

    def mark_disappeared(self, *, unsure_urls: Iterable[str] = ()) -> int:
        """Mark the products this run did not see as gone. Returns how many.

        Call only after a complete run. ``unsure_urls`` are product pages
        that failed for a reason other than "not found": those are left be.
        """
        self.flush()
        seen = len(self.seen_ids)
        if self.listed_before and seen < self.listed_before * MIN_SEEN_SHARE_TO_MARK_GONE:
            logger.warning(
                "Supplier %s: saw %s of %s listed products; not marking any gone",
                self.supplier_id, seen, self.listed_before,
            )
            return 0
        unsure = {normalize_url(u) for u in unsure_urls}
        rows = (
            self.db.query(supplier_models.SupplierProduct)
            .filter(
                supplier_models.SupplierProduct.supplier_id == self.supplier_id,
                supplier_models.SupplierProduct.disappeared_at.is_(None),
            )
            .all()
        )
        count = 0
        for row in rows:
            if row.id in self.seen_ids or normalize_url(row.product_url) in unsure:
                continue
            row.disappeared_at = self.now
            row.in_stock = False
            count += 1
        self.db.commit()
        return count


_VOLUME_UNITS = {"l", "ml", "cl", "dl"}


def _tidy_package(item: Dict[str, Any]) -> Dict[str, Any]:
    """A volume in the name of a keg, jug or fermenter is its size, not a
    pack of something: equipment keeps no package volume (no "per ml"
    price for a 5 l mini keg)."""
    if item.get("category") in ("equipment", "other") and item.get("package_unit") in _VOLUME_UNITS:
        item = {**item, "package_size": None, "package_unit": None, "package_size_value": None}
    return item


def _per_unit(price: Optional[Decimal], size_value) -> Optional[Decimal]:
    if price is None or not size_value:
        return None
    try:
        value = (price / Decimal(str(size_value))).quantize(Decimal("0.00000001"))
    except Exception:
        return None
    # NUMERIC(14, 8): six integer digits.
    return value if value < Decimal("1000000") else None
