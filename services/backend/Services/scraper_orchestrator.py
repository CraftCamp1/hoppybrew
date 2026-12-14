"""
Scraper Orchestration Service

Coordinates web scraping operations:
1. Loads supplier and configuration from database
2. Instantiates appropriate scraper
3. Runs scraping operation
4. Saves products to database
5. Updates scraper logs
6. Handles errors and retries
"""

import threading
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any

from sqlalchemy.orm import Session

from config import settings
from logger_config import get_logger

from Database.Models.Suppliers import (
    Supplier,
    ScraperConfiguration,
    ScraperLog
)
from Services.Scrapers.catalogue_base import CatalogueScraper
from Services.Scrapers.polite_fetcher import PoliteFetcher, TooManyErrors
from Database.timestamps import utc_now
from modules.product_image_store import store_missing_images, stored_bytes
from modules.supplier_catalogue_service import CatalogueSync


def catalogue_scraper_class(scraper_type: Optional[str]) -> Optional[type]:
    """The catalogue scraper registered for ``scraper_configurations.scraper_type``:
    the public app's own (``sitemap_shop``) or a plugin's (modules/plugins.py).
    None when no built-in or installed plugin provides that type."""
    from modules.plugins import get_registry

    return get_registry().scraper_class(scraper_type)


# At most this many errors are kept in a scraper log; the rest are counted.
MAX_LOGGED_ERRORS = 50
# How often a running catalogue scrape writes its progress to its log.
PROGRESS_EVERY = 200

# The suppliers being scraped by this process. One uvicorn process serves
# the app, so this is the whole truth: a "running" log for a supplier not in
# here was left by a process that stopped (a deploy, a restart).
_RUNNING: set = set()
_RUNNING_LOCK = threading.Lock()


class ScrapeAlreadyRunning(Exception):
    """A scrape of this supplier is already running in this process."""


def is_running(supplier_id: int) -> bool:
    with _RUNNING_LOCK:
        return supplier_id in _RUNNING


def _claim(supplier_id: int) -> None:
    with _RUNNING_LOCK:
        if supplier_id in _RUNNING:
            raise ScrapeAlreadyRunning(supplier_id)
        _RUNNING.add(supplier_id)


def _release(supplier_id: int) -> None:
    with _RUNNING_LOCK:
        _RUNNING.discard(supplier_id)


def default_fetcher_factory(base_url: str, delay_seconds: float) -> PoliteFetcher:
    return PoliteFetcher(base_url, delay_seconds=delay_seconds)


logger = get_logger(__name__)


class ScraperOrchestrator:
    """
    Orchestrates web scraping operations for suppliers.
    Manages the complete lifecycle of a scraping session.
    """

    def __init__(
        self,
        db: Session,
        *,
        fetcher_factory: Callable[[str, float], PoliteFetcher] = default_fetcher_factory,
        upload_dir: Optional[Path] = None,
    ):
        """
        Initialize orchestrator with database session.

        Args:
            db: SQLAlchemy database session
            fetcher_factory: builds the polite fetcher of a catalogue scrape
                (tests hand in one that reads fixtures)
            upload_dir: where product pictures are stored (UPLOAD_DIR)
        """
        self.db = db
        self.fetcher_factory = fetcher_factory
        self.upload_dir = Path(upload_dir if upload_dir is not None else settings.UPLOAD_DIR)

    def scrape_supplier(
        self,
        supplier_id: int,
        max_pages: Optional[int] = None,
        categories: Optional[List[str]] = None,
        fetch_details: bool = True,
        triggered_by: str = "manual",
        download_images: bool = True,
    ) -> Dict[str, Any]:
        """
        Execute scraping operation for a supplier.

        Args:
            supplier_id: ID of supplier to scrape
            max_pages: Maximum pages to scrape per category (a catalogue
                scraper reads it as ``max_pages * page_size`` products;
                None = the whole catalogue)
            categories: Specific categories to scrape (None = all)
            fetch_details: Whether to fetch detailed product pages
            triggered_by: Who/what triggered the scrape (manual, scheduled, api)
            download_images: store local copies of the product pictures
                after the catalogue pass (catalogue scrapers)

        Returns:
            Dictionary with scraping results and statistics
        """
        try:
            _claim(supplier_id)
        except ScrapeAlreadyRunning:
            return {
                "success": False,
                "log_id": None,
                "supplier_id": supplier_id,
                "error": "A scrape of this supplier is already running",
                "errors": [],
            }
        try:
            self._close_stale_logs(supplier_id)
            return self._scrape_supplier(
                supplier_id, max_pages, categories, fetch_details,
                triggered_by, download_images,
            )
        finally:
            _release(supplier_id)

    def _close_stale_logs(self, supplier_id: int) -> None:
        """A "running" log no process is running is marked interrupted."""
        stale = self.db.query(ScraperLog).filter(
            ScraperLog.supplier_id == supplier_id,
            ScraperLog.status == "running",
        ).all()
        for log in stale:
            log.status = "interrupted"
            log.completed_at = log.completed_at or utc_now()
            log.log_message = (log.log_message or "") + " Interrupted (the app stopped during the scrape)."
        if stale:
            self.db.commit()

    def _scrape_supplier(
        self,
        supplier_id: int,
        max_pages: Optional[int],
        categories: Optional[List[str]],
        fetch_details: bool,
        triggered_by: str,
        download_images: bool,
    ) -> Dict[str, Any]:
        # Create log entry
        log = ScraperLog(
            supplier_id=supplier_id,
            started_at=utc_now(),
            status="running",
            triggered_by=triggered_by
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)

        logger.info(
            f"Starting scrape for supplier {supplier_id}, log ID: {log.id}")

        errors = []

        try:
            # Load supplier and config
            supplier = self.db.query(Supplier).filter(
                Supplier.id == supplier_id
            ).first()

            if not supplier:
                raise ValueError(f"Supplier {supplier_id} not found")

            if not supplier.is_active:
                raise ValueError(f"Supplier {supplier.name} is not active")

            config = self.db.query(ScraperConfiguration).filter(
                ScraperConfiguration.supplier_id == supplier_id
            ).first()

            if not config:
                raise ValueError(
                    f"No scraper configuration found for supplier {supplier_id}")

            if not config.is_active:
                raise ValueError(
                    f"Scraper configuration for {supplier.name} is not active")

            catalogue_class = catalogue_scraper_class(config.scraper_type)
            if catalogue_class is None:
                raise ValueError(
                    f"Unknown scraper type {config.scraper_type!r}: neither the app nor an "
                    "installed plugin provides it"
                )
            return self._scrape_catalogue(
                log, supplier, config, catalogue_class,
                max_pages=max_pages,
                categories=categories,
                download_images=download_images,
            )

        except Exception as e:
            # Update log with failure
            logger.error(f"Scraping failed: {str(e)}", exc_info=True)

            log.completed_at = utc_now()
            log.duration_seconds = int(
                (log.completed_at - log.started_at).total_seconds()
            )
            log.status = "failed"
            log.errors = errors + [{"error": str(e)}]
            log.log_message = f"Scraping failed: {str(e)}"

            self.db.commit()

            return {
                "success": False,
                "log_id": log.id,
                "supplier_id": supplier_id,
                "error": str(e),
                "errors": errors
            }

    def _scrape_catalogue(
        self,
        log: ScraperLog,
        supplier: Supplier,
        config: ScraperConfiguration,
        scraper_class: type,
        *,
        max_pages: Optional[int],
        categories: Optional[List[str]],
        download_images: bool,
    ) -> Dict[str, Any]:
        """Run a whole-catalogue scraper (#690) and write what it finds.

        The catalogue pass upserts every product (``CatalogueSync``); a
        complete pass then marks the products it did not see as gone; then
        the product pictures are downloaded (``product_image_store``). The
        log is updated as it goes, so the Suppliers page can show progress.
        """
        base_url = (config.base_url or scraper_class.default_base_url).rstrip("/")
        delay = max(float(config.rate_limit_seconds or 0), float(scraper_class.default_delay_seconds))
        errors: List[Dict[str, Any]] = []
        notes: List[str] = []
        fetcher = None
        found = 0
        capped = False
        gave_up = False
        complete = False
        unavailable = None
        disappeared = 0
        image_stats = None
        catalogue_errors = 0
        sync = CatalogueSync(self.db, supplier.id)
        wanted = {c.lower() for c in (categories or config.include_categories or []) if c}
        excluded = {c.lower() for c in (config.exclude_categories or []) if c}
        item_cap = max_pages * scraper_class.page_size if max_pages else None

        try:
            fetcher = self.fetcher_factory(base_url, delay)
            scraper: CatalogueScraper = scraper_class(fetcher, base_url)
            try:
                for item in scraper.iter_products():
                    found += 1
                    if not _wanted(item, wanted, excluded):
                        continue
                    try:
                        sync.upsert(item)
                    except Exception as exc:  # one bad row, not the run
                        self.db.rollback()
                        errors.append({"url": item.get("url"), "error": f"save: {exc}"})
                    if found % PROGRESS_EVERY == 0:
                        self._progress(log, found, sync)
                    if item_cap is not None and found >= item_cap:
                        capped = True
                        break
            except TooManyErrors as exc:
                gave_up = True
                errors.append({"error": f"Stopped: {exc}"})
            sync.flush()
            errors.extend(scraper.errors)
            notes.extend(scraper.notes)
            unavailable = scraper.unavailable
            complete = scraper.complete and not capped and not gave_up and not wanted and not excluded
            if complete:
                disappeared = sync.mark_disappeared(unsure_urls=scraper.unsure_urls)
            elif unavailable:
                notes.append("Nothing was changed; try again once the shop is back.")
            elif not gave_up:
                notes.append("Partial run: products not seen were left as they were.")

            # A picture that cannot be had does not make the catalogue run
            # partial; the failures are still in the log.
            catalogue_errors = len(errors)
            if download_images and not gave_up and not unavailable:
                self._progress(log, found, sync, message="Downloading product pictures")
                try:
                    image_stats = store_missing_images(
                        self.db,
                        supplier.id,
                        lambda url: fetcher.get(url, accept="image/avif,image/webp,image/*;q=0.8", stream=True),
                        self.upload_dir,
                        product_ids=set(sync.seen_ids),
                    )
                except TooManyErrors as exc:
                    errors.append({"error": f"Pictures stopped: {exc}"})
                    catalogue_errors += 1
                if image_stats is not None:
                    errors.extend(image_stats.errors)
        except Exception as exc:
            logger.error("Catalogue scrape of %s failed: %s", supplier.name, exc, exc_info=True)
            self.db.rollback()
            errors.append({"error": str(exc)})
            catalogue_errors = len(errors)
            gave_up = True
        finally:
            if fetcher is not None:
                fetcher.close()

        saved = sync.created + sync.updated + sync.unchanged
        if saved == 0 and unavailable:
            # The shop is down or lists nothing (#690): not a scraper fault.
            status = "unavailable"
        elif saved == 0 and (gave_up or not complete):
            status = "failed"
        elif complete and not catalogue_errors:
            status = "success"
        else:
            status = "partial"

        log.completed_at = utc_now()
        log.duration_seconds = int((log.completed_at - log.started_at).total_seconds())
        log.status = status
        log.products_found = found
        log.products_created = sync.created
        log.products_updated = sync.updated
        log.products_unchanged = sync.unchanged
        log.products_disappeared = disappeared
        log.errors = _capped_errors(errors)
        parts = [f"Shop unavailable. {unavailable}"] if status == "unavailable" else []
        parts += [
            f"{found} products listed, {sync.created} new, {sync.updated} updated, "
            f"{sync.unchanged} unchanged, {disappeared} marked gone, "
            f"{sync.price_changes} price changes."
        ]
        if image_stats is not None:
            parts.append(
                image_stats.summary().capitalize()
                + f"; {stored_bytes(self.upload_dir, supplier.id)} bytes stored for this shop."
            )
        if fetcher is not None:
            parts.append(f"{fetcher.stats.requests} requests, {fetcher.delay_seconds:g} s apart.")
        parts.extend(notes)
        log.log_message = " ".join(parts)
        if status not in ("failed", "unavailable"):
            supplier.last_scraped_at = utc_now()
        self.db.commit()

        return {
            "success": status not in ("failed", "unavailable"),
            "log_id": log.id,
            "supplier_id": supplier.id,
            "supplier_name": supplier.name,
            "status": status,
            "complete": complete,
            "products_found": found,
            "products_created": sync.created,
            "products_updated": sync.updated,
            "products_unchanged": sync.unchanged,
            "products_disappeared": disappeared,
            "price_changes": sync.price_changes,
            "images_stored": image_stats.stored if image_stats else 0,
            "images_reused": image_stats.reused if image_stats else 0,
            "images_failed": image_stats.failed if image_stats else 0,
            "duration_seconds": log.duration_seconds,
            "errors": errors,
            "log_message": log.log_message,
        }

    def _progress(self, log: ScraperLog, found: int, sync: CatalogueSync, message: str = "") -> None:
        sync.flush()
        log.products_found = found
        log.products_created = sync.created
        log.products_updated = sync.updated
        log.products_unchanged = sync.unchanged
        log.log_message = message or f"Running: {found} products listed so far"
        self.db.commit()

    def scrape_all_active_suppliers(
        self,
        triggered_by: str = "scheduled"
    ) -> List[Dict[str, Any]]:
        """
        Scrape all active suppliers.

        Args:
            triggered_by: Who/what triggered the scrape

        Returns:
            List of results for each supplier
        """
        # Only the suppliers that can be scraped: active, with an active
        # configuration. The others used to get a "failed" log each run.
        suppliers = (
            self.db.query(Supplier)
            .join(ScraperConfiguration, ScraperConfiguration.supplier_id == Supplier.id)
            .filter(
                Supplier.is_active.is_(True),
                ScraperConfiguration.is_active.is_(True),
            )
            .order_by(Supplier.id)
            .all()
        )

        logger.info(f"Starting scrape for {len(suppliers)} active suppliers")

        results = []
        for supplier in suppliers:
            try:
                result = self.scrape_supplier(
                    supplier_id=supplier.id,
                    triggered_by=triggered_by
                )
                results.append(result)
            except Exception as e:
                logger.error(
                    f"Error scraping supplier {supplier.id}: {str(e)}")
                results.append({
                    "success": False,
                    "supplier_id": supplier.id,
                    "supplier_name": supplier.name,
                    "error": str(e)
                })

        return results


def _wanted(item: Dict[str, Any], wanted: set, excluded: set) -> bool:
    """Whether a scraped product passes the include / exclude categories.

    A category matches the HoppyBrew category ("hop") or any part of the
    shop's category path ("Komlók").
    """
    names = {str(item.get("category") or "").lower()}
    path = str(item.get("category_path") or "")
    names.update(p.strip().lower() for p in path.split(">") if p.strip())
    if excluded and names & excluded:
        return False
    if wanted and not (names & wanted):
        return False
    return True


def _capped_errors(errors: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if len(errors) <= MAX_LOGGED_ERRORS:
        return errors
    return errors[:MAX_LOGGED_ERRORS] + [
        {"error": f"... and {len(errors) - MAX_LOGGED_ERRORS} more errors"}
    ]
