"""Supplier service layer (#313).

The scraping suppliers behind ``/suppliers``: supplier create / list / read /
update / delete with the unique-name pre-check, the one scraper configuration
each supplier may have, the checks before a manual scrape and the scrape
itself (run later, on its own session), the scraper log, and the CSV / JSON
product imports (file decoding, the row cap, the per-format row parsing; the
upsert is ``modules.supplier_import``). Extracted from
``api/endpoints/suppliers.py``, which now only parses requests, calls in here
and maps the errors below to HTTP (the "thin routers + service layer" pattern;
see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
import Database.Schemas.supplier_schemas as schemas
from Database.Models.stock_ledger import StockItem
from Database.timestamps import utc_now
from database import get_session_local
from logger_config import get_logger
from modules import supplier_import
from modules.plugins import get_registry
from Services.scraper_orchestrator import (
    ScraperOrchestrator,
    is_running,
)

logger = get_logger(__name__)

# Alias for the ScrapingSupplier model to avoid confusion
ScrapingSupplier = supplier_models.ScrapingSupplier


class SupplierError(Exception):
    """A request the supplier service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class SupplierNotFound(SupplierError):
    """No supplier with this id.

    The two import routes have always answered without the id, so
    ``supplier_id=None`` gives their shorter sentence.
    """

    def __init__(self, supplier_id: Optional[int] = None):
        if supplier_id is None:
            super().__init__("Supplier not found")
        else:
            super().__init__(f"Supplier {supplier_id} not found")


class SupplierNameTaken(SupplierError):
    def __init__(self, name: str):
        super().__init__(f"Supplier with name '{name}' already exists")


class ScraperConfigNotFound(SupplierError):
    def __init__(self, supplier_id: int):
        super().__init__(
            f"Scraper configuration not found for supplier {supplier_id}"
        )


class ScraperConfigExists(SupplierError):
    def __init__(self, supplier_id: int):
        super().__init__(
            f"Scraper configuration already exists for supplier {supplier_id}"
        )


class SupplierHasPriceHistory(SupplierError):
    """A delete that would take price records nobody asked to lose (#681).

    Price history cannot be scraped again, so the delete needs
    ``delete_price_history``; deactivating keeps it.
    """

    def __init__(self, name: str, products: int, price_records: int):
        owned = "1 product" if products == 1 else f"{products} products"
        records = "1 price record" if price_records == 1 else f"{price_records} price records"
        super().__init__(
            f"{name} has {owned} with {records}, which a delete would lose. "
            "Deactivate the supplier to keep them, or delete it together with "
            "its price history."
        )


class SupplierInactive(SupplierError):
    def __init__(self, name: str):
        super().__init__(f"Supplier {name} is not active")


class NoActiveScraperConfig(SupplierError):
    def __init__(self, supplier_id: int):
        super().__init__(
            f"No active scraper configuration found for supplier {supplier_id}"
        )


class ScrapeRunning(SupplierError):
    def __init__(self, name: str):
        super().__init__(f"A scrape of {name} is already running")


class InvalidImportFile(SupplierError):
    """The import file cannot be read: not UTF-8, not CSV, not JSON, or a
    JSON document of the wrong shape."""


class TooManyImportRows(SupplierError):
    """The import carries more products than one import may.

    ``limit`` is the cap; the router answers with the shared
    ``utils.upload_limits.too_many_rows`` sentence.
    """

    def __init__(self, limit: int):
        super().__init__(f"Too many rows (limit {limit})")
        self.limit = limit


# =============================================================================
# Supplier CRUD
# =============================================================================


def _normalize_country_code(code: str) -> str:
    """A country code as it is stored: trimmed and upper-case ("dk" is
    "DK"), so the list filter finds it (#630)."""
    return code.strip().upper()


def _check_name_free(
    db: Session, name: str, supplier_id: Optional[int] = None
) -> None:
    """Refuse ``name`` when another supplier has it. ``supplier_id`` is the
    supplier being renamed, which may keep its own name.

    The column is unique, so without this a rename onto a taken name was the
    database's IntegrityError: a 500 (#630).
    """
    query = db.query(ScrapingSupplier).filter(ScrapingSupplier.name == name)
    if supplier_id is not None:
        query = query.filter(ScrapingSupplier.id != supplier_id)
    if query.first():
        raise SupplierNameTaken(name)


def create_supplier(
    db: Session, supplier: schemas.ScrapingSupplierCreate
) -> supplier_models.ScrapingSupplier:
    """Create a new supplier"""
    _check_name_free(db, supplier.name)

    data = supplier.model_dump()
    data["country_code"] = _normalize_country_code(data["country_code"])
    db_supplier = ScrapingSupplier(**data)
    db.add(db_supplier)
    db.commit()
    db.refresh(db_supplier)

    logger.info(
        f"Created supplier: {db_supplier.name} (ID: {db_supplier.id})")
    return db_supplier


def list_suppliers(
    db: Session,
    is_active: Optional[bool] = None,
    country_code: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[supplier_models.ScrapingSupplier], int]:
    """List all suppliers with optional filters. Returns the page and the
    total before ``skip`` / ``limit``."""
    query = db.query(ScrapingSupplier)

    if is_active is not None:
        query = query.filter(
            ScrapingSupplier.is_active == is_active)

    if country_code:
        # Upper-cased on both sides: a row written before codes were
        # normalised on write (#630) may still hold "dk".
        query = query.filter(
            func.upper(ScrapingSupplier.country_code)
            == _normalize_country_code(country_code))

    total = query.count()
    suppliers = query.offset(skip).limit(limit).all()

    return suppliers, total


def get_supplier(
    db: Session, supplier_id: int
) -> supplier_models.ScrapingSupplier:
    """Get a specific supplier by ID"""
    supplier = db.query(ScrapingSupplier).filter(
        ScrapingSupplier.id == supplier_id
    ).first()

    if not supplier:
        raise SupplierNotFound(supplier_id)

    return supplier


def update_supplier(
    db: Session,
    supplier_id: int,
    supplier_update: schemas.ScrapingSupplierUpdate,
) -> supplier_models.ScrapingSupplier:
    """Update a supplier"""
    db_supplier = get_supplier(db, supplier_id)

    # Update only provided fields
    update_data = supplier_update.model_dump(exclude_unset=True)
    if "name" in update_data:
        _check_name_free(db, update_data["name"], supplier_id)
    if "country_code" in update_data:
        update_data["country_code"] = _normalize_country_code(
            update_data["country_code"])
    for field, value in update_data.items():
        setattr(db_supplier, field, value)

    db_supplier.updated_at = utc_now()
    db.commit()
    db.refresh(db_supplier)

    logger.info(
        f"Updated supplier: {db_supplier.name} (ID: {supplier_id})")
    return db_supplier


def supplier_delete_impact(db: Session, supplier_id: int) -> dict:
    """What deleting the supplier would take with it, for the confirmation
    to name (#681): its products, their price records, its scraper logs, and
    the inventory items that would lose their link to one of the products
    (they keep their stock). Reads only."""
    db_supplier = get_supplier(db, supplier_id)
    product_ids = db.query(supplier_models.SupplierProduct.id).filter(
        supplier_models.SupplierProduct.supplier_id == supplier_id)
    return {
        "supplier_id": db_supplier.id,
        "name": db_supplier.name,
        "is_active": bool(db_supplier.is_active),
        "products": product_ids.count(),
        "price_records": db.query(supplier_models.ProductPriceHistory).filter(
            supplier_models.ProductPriceHistory.product_id.in_(product_ids)
        ).count(),
        "scraper_logs": db.query(supplier_models.ScraperLog).filter(
            supplier_models.ScraperLog.supplier_id == supplier_id).count(),
        "stock_items": db.query(StockItem).filter(
            StockItem.product_id.in_(product_ids)).count(),
    }


def delete_supplier(
    db: Session,
    supplier_id: int,
    *,
    delete_price_history: bool = False,
    upload_dir: Optional[Path] = None,
) -> None:
    """Delete a supplier with its products, scraper logs and configuration.

    Price history cannot be scraped again, so a supplier whose products have
    any is refused (``SupplierHasPriceHistory``) unless
    ``delete_price_history`` says to take it too (#681). Deactivating the
    supplier (``is_active``) keeps it. A supplier being scraped is refused
    (``ScrapeRunning``): the scrape would go on writing its pictures.

    With ``upload_dir``, the products' stored pictures are removed once the
    delete is committed (#706): the supplier's folder under
    ``<upload_dir>/products``, and any file of theirs elsewhere in it that no
    remaining product shows. Nothing outside that folder is touched.
    """
    impact = supplier_delete_impact(db, supplier_id)
    if impact["price_records"] and not delete_price_history:
        raise SupplierHasPriceHistory(
            impact["name"], impact["products"], impact["price_records"])
    if is_running(supplier_id):
        raise ScrapeRunning(impact["name"])

    pictures = [
        path for (path,) in db.query(supplier_models.SupplierProduct.image_local_path).filter(
            supplier_models.SupplierProduct.supplier_id == supplier_id,
            supplier_models.SupplierProduct.image_local_path.isnot(None),
        )
    ]
    db.delete(get_supplier(db, supplier_id))
    db.commit()

    if upload_dir is not None:
        from modules.product_image_store import (
            remove_images_if_unused,
            remove_unreferenced_images,
        )

        try:
            remove_images_if_unused(db, Path(upload_dir), pictures)
            remove_unreferenced_images(db, Path(upload_dir), supplier_id)
        except Exception as exc:  # the supplier is gone either way
            logger.warning("Could not remove the pictures of supplier %s: %s", supplier_id, exc)

    logger.info(
        "Deleted supplier %s (ID: %s): %s products, %s price records, "
        "%s scraper logs",
        impact["name"], supplier_id, impact["products"],
        impact["price_records"], impact["scraper_logs"])


# =============================================================================
# Scraper configuration
# =============================================================================


def _find_scraper_config(
    db: Session, supplier_id: int
) -> Optional[supplier_models.ScraperConfiguration]:
    return db.query(supplier_models.ScraperConfiguration).filter(
        supplier_models.ScraperConfiguration.supplier_id == supplier_id
    ).first()


def known_scraper_type(website_url: Optional[str]) -> Optional[str]:
    """The scraper type registered for a shop's website (a plugin names the
    hosts its scrapers are for; modules/plugins.py), or None."""
    found = get_registry().scraper_for_url(website_url)
    return found.name if found else None


def _default_config(supplier) -> Optional[supplier_models.ScraperConfiguration]:
    found = get_registry().scraper_for_url(supplier.website_url)
    if found is None:
        return None
    defaults = found.default_config
    return supplier_models.ScraperConfiguration(
        supplier_id=supplier.id,
        scraper_type=found.name,
        base_url=defaults.get("base_url") or supplier.website_url,
        selectors={},
        pagination_config={},
        request_headers={},
        include_categories=[],
        exclude_categories=[],
        rate_limit_seconds=int(defaults.get("rate_limit_seconds") or 2),
        is_active=True,
        notes=(
            f"Whole-catalogue scraper ({found.label}), created for this shop. "
            "Rate limit is the floor; robots.txt Crawl-delay wins when longer."
        ),
    )


def ensure_known_scraper_configs(db: Session) -> dict:
    """Give each supplier whose website is a shop some registered scraper
    names in its hosts (a plugin's) that scraper's configuration. Idempotent: a supplier that already
    has a configuration keeps it untouched (the brewer may have edited it).

    Returns the supplier names ``created``, ``existing`` and ``unknown``
    (no scraper for that website).
    """
    result = {"created": [], "existing": [], "unknown": []}
    suppliers = db.query(ScrapingSupplier).order_by(ScrapingSupplier.id).all()
    for supplier in suppliers:
        if _find_scraper_config(db, supplier.id):
            result["existing"].append(supplier.name)
            continue
        config = _default_config(supplier)
        if config is None:
            result["unknown"].append(supplier.name)
            continue
        db.add(config)
        result["created"].append(supplier.name)
    db.commit()
    if result["created"]:
        logger.info("Created scraper configs for %s", ", ".join(result["created"]))
    return result


def create_scraper_config(
    db: Session, supplier_id: int, config: schemas.ScraperConfigCreate
) -> supplier_models.ScraperConfiguration:
    """Create scraper configuration for a supplier. The supplier is the one
    in the path; a ``supplier_id`` in the body is overruled."""
    # Verify supplier exists
    get_supplier(db, supplier_id)

    # Check if config already exists
    if _find_scraper_config(db, supplier_id):
        raise ScraperConfigExists(supplier_id)

    config_data = config.model_dump()
    config_data['supplier_id'] = supplier_id
    db_config = supplier_models.ScraperConfiguration(**config_data)
    db.add(db_config)
    db.commit()
    db.refresh(db_config)

    logger.info(f"Created scraper config for supplier {supplier_id}")
    return db_config


def get_scraper_config(
    db: Session, supplier_id: int
) -> supplier_models.ScraperConfiguration:
    """Get scraper configuration for a supplier"""
    config = _find_scraper_config(db, supplier_id)

    if not config:
        raise ScraperConfigNotFound(supplier_id)

    return config


def update_scraper_config(
    db: Session, supplier_id: int, config_update: schemas.ScraperConfigUpdate
) -> supplier_models.ScraperConfiguration:
    """Update scraper configuration for a supplier"""
    db_config = get_scraper_config(db, supplier_id)

    # Update only provided fields
    update_data = config_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_config, field, value)

    db_config.updated_at = utc_now()
    db.commit()
    db.refresh(db_config)

    logger.info(f"Updated scraper config for supplier {supplier_id}")
    return db_config


# =============================================================================
# Scraping
# =============================================================================


def get_scrape_target(
    db: Session, supplier_id: int
) -> supplier_models.ScrapingSupplier:
    """The supplier a manual scrape may start for: it exists, is active and
    has an active scraper configuration."""
    # Verify supplier exists and is active
    supplier = get_supplier(db, supplier_id)

    if not supplier.is_active:
        raise SupplierInactive(supplier.name)

    # Check if scraper config exists. One of the known shops without one
    # gets its default here, so Scrape works on the first press (#690).
    config = _find_scraper_config(db, supplier_id)
    if config is None:
        config = _default_config(supplier)
        if config is not None:
            db.add(config)
            db.commit()

    if not config or not config.is_active:
        raise NoActiveScraperConfig(supplier_id)

    if is_running(supplier_id):
        raise ScrapeRunning(supplier.name)

    return supplier


def run_scrape(
    supplier_id: int,
    max_pages: Optional[int],
    categories: Optional[List[str]],
    fetch_details: bool,
) -> None:
    """Run the scraper for a supplier on a session of its own.

    The router hands this to a background task, after the request's session
    is gone. A failure is logged, never raised.
    """
    session_factory = get_session_local()
    db_session = session_factory()
    try:
        orchestrator = ScraperOrchestrator(db_session)
        result = orchestrator.scrape_supplier(
            supplier_id=supplier_id,
            max_pages=max_pages,
            categories=categories,
            fetch_details=fetch_details,
            triggered_by="manual_api"
        )
        logger.info(
            f"Scraping completed for supplier {supplier_id}: {result}")
    except Exception as e:
        logger.error(
            f"Background scraper failed: {str(e)}", exc_info=True)
    finally:
        db_session.close()


def run_scrape_all(triggered_by: str = "manual_api") -> None:
    """Scrape every active supplier with an active configuration, one after
    the other, on a session of its own (a background task). The known
    shops' configurations are created first."""
    session_factory = get_session_local()
    db_session = session_factory()
    try:
        ensure_known_scraper_configs(db_session)
        results = ScraperOrchestrator(db_session).scrape_all_active_suppliers(
            triggered_by=triggered_by
        )
        logger.info("Scrape-all finished: %s", [
            (r.get("supplier_name") or r.get("supplier_id"), r.get("status") or r.get("success"))
            for r in results
        ])
    except Exception as e:
        logger.error(f"Background scrape-all failed: {str(e)}", exc_info=True)
    finally:
        db_session.close()


def list_scraper_logs(
    db: Session, supplier_id: int, limit: int = 10
) -> List[schemas.ScraperLog]:
    """Get recent scraper logs for a supplier, newest first"""
    logs = (
        db.query(supplier_models.ScraperLog)
        .filter(supplier_models.ScraperLog.supplier_id == supplier_id)
        .order_by(supplier_models.ScraperLog.started_at.desc())
        .limit(limit)
        .all()
    )

    # Ensure nullable JSON fields satisfy response schema expectations.
    # Older rows may have errors=NULL which would fail response validation.
    return [
        schemas.ScraperLog(
            id=log.id,
            supplier_id=log.supplier_id,
            started_at=log.started_at,
            completed_at=log.completed_at,
            duration_seconds=log.duration_seconds,
            status=log.status,
            products_found=log.products_found,
            products_created=log.products_created,
            products_updated=log.products_updated,
            products_unchanged=log.products_unchanged,
            products_disappeared=log.products_disappeared,
            errors=log.errors or [],
            log_message=log.log_message,
            triggered_by=log.triggered_by or "manual",
            created_at=log.created_at,
        )
        for log in logs
    ]


# =============================================================================
# CSV / JSON import
# =============================================================================


def get_import_supplier(
    db: Session, supplier_id: int
) -> supplier_models.ScrapingSupplier:
    """The supplier an import writes to. Its refusal names no id, as the
    import routes always answered."""
    supplier = db.query(ScrapingSupplier).filter(
        ScrapingSupplier.id == supplier_id
    ).first()
    if not supplier:
        raise SupplierNotFound()
    return supplier


def normalize_csv_row(row):
    """Parse one CSV DictReader row into a normalized product dict."""
    def s(key):
        return (row.get(key) or "").strip()

    price = None
    price_str = s("price")
    if price_str:
        try:
            price = float(price_str.replace(",", "."))
        except ValueError:
            price = None

    extra_data = {}
    if s("description"):
        extra_data["specs"] = s("description")
    if s("supplier"):
        extra_data["source_supplier"] = s("supplier")
    if s("country"):
        extra_data["source_country"] = s("country")

    return {
        "name": s("name"),
        "url": (row.get("url") or row.get("product_url") or "").strip(),
        "sku": (row.get("sku") or row.get("external_product_id") or "").strip(),
        "price": price,
        "currency": s("currency"),
        "category": s("category"),
        "image_url": s("image_url"),
        "manufacturer": s("manufacturer"),
        "extra_data": extra_data or None,
        "in_stock": True,
    }


def normalize_json_row(row, supplier):
    """Parse one JSON product object into a normalized product dict.

    Returns None for a non-object row (reported as an error downstream).
    """
    if not isinstance(row, dict):
        return None

    def s(key):
        val = row.get(key)
        return str(val).strip() if val is not None else ""

    price = row.get("price")
    if isinstance(price, str):
        try:
            price = float(price.replace(",", "."))
        except ValueError:
            price = None
    elif isinstance(price, (int, float)):
        price = float(price)
    else:
        price = None

    currency = str(
        row.get("currency") or supplier.currency or "EUR"
    ).strip()[:3].upper()

    extra_data = {}
    if s("description"):
        extra_data["specs"] = s("description")
    if s("supplier"):
        extra_data["source_supplier"] = s("supplier")
    if s("country"):
        extra_data["source_country"] = s("country")

    return {
        "name": s("name"),
        "url": str(row.get("url") or row.get("product_url") or "").strip(),
        "sku": str(row.get("sku") or row.get("external_product_id") or "").strip(),
        "price": price,
        "currency": currency,
        "category": s("category"),
        "image_url": s("image_url"),
        "manufacturer": s("manufacturer"),
        "extra_data": extra_data or None,
        "in_stock": bool(row.get("in_stock", True)),
        "stock_quantity": row.get("stock_quantity"),
    }


def decode_upload(content: bytes) -> str:
    """An import file's text: UTF-8, with or without a byte-order mark.

    Anything else is ``InvalidImportFile`` (a 400) rather than the 500 a
    ``UnicodeDecodeError`` would otherwise become.
    """
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidImportFile("The file is not UTF-8 text") from exc


def parse_csv_rows(content: bytes, max_rows: int) -> List[dict]:
    """The normalized rows of a CSV import.

    Past ``max_rows`` rows it is ``TooManyImportRows`` before any further row
    is read, so nothing is written.
    """
    try:
        reader = csv.DictReader(io.StringIO(decode_upload(content)))
        rows = []
        for row in reader:
            if len(rows) >= max_rows:
                raise TooManyImportRows(max_rows)
            rows.append(normalize_csv_row(row))
    except csv.Error as exc:
        raise InvalidImportFile(f"The file is not a valid CSV: {exc}") from exc
    return rows


def parse_json_products(content: bytes, max_rows: int) -> List[Any]:
    """The raw product objects of a JSON import: an array, or
    ``{"products": [...]}``. Not normalized yet (see
    ``normalize_json_row``)."""
    try:
        payload = json.loads(decode_upload(content))
    except json.JSONDecodeError as exc:
        raise InvalidImportFile("The file is not valid JSON") from exc

    if isinstance(payload, dict) and isinstance(payload.get("products"), list):
        raw_rows = payload["products"]
    elif isinstance(payload, list):
        raw_rows = payload
    else:
        raise InvalidImportFile("Unsupported JSON structure")
    if len(raw_rows) > max_rows:
        raise TooManyImportRows(max_rows)
    return raw_rows


def import_rows(
    db: Session,
    supplier: supplier_models.ScrapingSupplier,
    rows: List[Optional[dict]],
    start: int,
) -> Tuple[int, int, List[str]]:
    """Upsert normalized rows for ``supplier`` and stamp its
    ``last_scraped_at``, in one commit: the products are saved with the stamp
    or not at all. (Two commits used to save the products and then answer an
    error when the stamp's commit failed, #630.)

    ``start`` is the number the first row has in error messages. Returns
    ``(imported, updated, errors)``.
    """
    imported, updated, errors = supplier_import.import_products(
        db, supplier.id, rows, start=start
    )

    supplier.last_scraped_at = utc_now()
    db.commit()

    return imported, updated, errors
