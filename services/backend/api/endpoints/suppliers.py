"""API endpoints for supplier management

A thin router (#313): parse the request, call ``modules.supplier_service``,
map its domain errors to the HTTP status and detail these routes have always
answered with, return. Reading an upload stays here, because the upload is
HTTP; the service gets its bytes.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks, UploadFile, File
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from pathlib import Path
from config import settings
from database import get_db
from utils.http_errors import raise_for_db_write
from utils.upload_limits import (
    read_upload_capped,
    supplier_import_limit,
    supplier_import_row_limit,
    too_many_rows,
)
from modules import supplier_service
from modules.supplier_service import SupplierError
import Database.Schemas.supplier_schemas as schemas
from typing import List, Optional
from logger_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #313, except
# a taken name, a 409 since #630 (a rename onto one used to be a 500).
# ``TooManyImportRows`` is the one exception: it answers with the shared 413
# of ``utils.upload_limits.too_many_rows`` (see ``_http_error``).
_HTTP_STATUS = {
    supplier_service.SupplierNotFound: 404,
    supplier_service.SupplierNameTaken: 409,
    # A delete that would lose price history without being asked to (#681).
    supplier_service.SupplierHasPriceHistory: 409,
    supplier_service.ScraperConfigNotFound: 404,
    supplier_service.ScraperConfigExists: 400,
    supplier_service.SupplierInactive: 400,
    supplier_service.NoActiveScraperConfig: 400,
    supplier_service.ScrapeRunning: 409,
    supplier_service.InvalidImportFile: 400,
}


def _http_error(exc: SupplierError) -> HTTPException:
    if isinstance(exc, supplier_service.TooManyImportRows):
        return too_many_rows(exc.limit)
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# Supplier CRUD Endpoints

@router.post("/suppliers", response_model=schemas.ScrapingSupplier, status_code=201)
def create_supplier(
    supplier: schemas.ScrapingSupplierCreate,
    db: Session = Depends(get_db)
):
    """Create a new supplier"""
    try:
        return supplier_service.create_supplier(db, supplier)

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error creating supplier: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error creating supplier")


@router.get("/suppliers", response_model=schemas.ScrapingSupplierListResponse)
def list_suppliers(
    is_active: Optional[bool] = Query(
        None, description="Filter by active status"),
    country_code: Optional[str] = Query(
        None, description="Filter by country code"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """List all suppliers with optional filters"""
    try:
        suppliers, total = supplier_service.list_suppliers(
            db, is_active, country_code, skip, limit
        )

        return {
            "suppliers": suppliers,
            "total": total
        }

    except Exception as e:
        logger.error(f"Error listing suppliers: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Error listing suppliers")


@router.get("/suppliers/{supplier_id}", response_model=schemas.ScrapingSupplier)
def get_supplier(
    supplier_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific supplier by ID"""
    try:
        return supplier_service.get_supplier(db, supplier_id)
    except SupplierError as exc:
        raise _http_error(exc)


@router.put("/suppliers/{supplier_id}", response_model=schemas.ScrapingSupplier)
def update_supplier(
    supplier_id: int,
    supplier_update: schemas.ScrapingSupplierUpdate,
    db: Session = Depends(get_db)
):
    """Update a supplier"""
    try:
        return supplier_service.update_supplier(db, supplier_id, supplier_update)

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error updating supplier {supplier_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error updating supplier")


@router.get(
    "/suppliers/{supplier_id}/delete-impact",
    response_model=schemas.SupplierDeleteImpact,
)
def supplier_delete_impact(
    supplier_id: int,
    db: Session = Depends(get_db)
):
    """What deleting the supplier would take with it (#681)"""
    try:
        return supplier_service.supplier_delete_impact(db, supplier_id)
    except SupplierError as exc:
        raise _http_error(exc)


@router.delete("/suppliers/{supplier_id}", status_code=204)
def delete_supplier(
    supplier_id: int,
    delete_price_history: bool = Query(
        False,
        description=(
            "Also delete the products' price history. Without it a supplier "
            "whose products have price records is a 409 (#681)."
        ),
    ),
    db: Session = Depends(get_db)
):
    """Delete a supplier (cascade deletes products, logs, and config)"""
    try:
        supplier_service.delete_supplier(
            db, supplier_id, delete_price_history=delete_price_history,
            upload_dir=Path(settings.UPLOAD_DIR))
        return None

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error deleting supplier {supplier_id}: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error deleting supplier")


# A supplier's scraper configuration (POST/GET/PUT
# /suppliers/{supplier_id}/scraper-config) lives in
# ``api/endpoints/supplier_scraper_config.py``: unlike the rest of this router
# it stays writer-only for reads too (#767), as its request headers may carry
# a shop login.


# Scraping Operations

@router.post("/suppliers/{supplier_id}/scrape", response_model=schemas.ScrapeResponse)
def trigger_scrape(
    supplier_id: int,
    scrape_request: schemas.ScrapeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Trigger a manual scrape for a supplier (runs in background)"""
    try:
        supplier = supplier_service.get_scrape_target(db, supplier_id)

        # Add background task. It opens a session of its own: this
        # request's is closed by the time the task runs.
        background_tasks.add_task(
            supplier_service.run_scrape,
            supplier_id,
            scrape_request.max_pages,
            scrape_request.categories,
            scrape_request.fetch_details,
        )

        logger.info(f"Triggered scrape for supplier {supplier_id}")

        return {
            "message": f"Scraping started for {supplier.name}",
            "log_id": None,  # Will be created by orchestrator
            "supplier_id": supplier_id,
            "status": "started"
        }

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error triggering scrape: {str(e)}")
        raise HTTPException(
            status_code=500, detail="Error triggering scrape")


@router.post("/suppliers/scraper-configs/ensure")
def ensure_scraper_configs(db: Session = Depends(get_db)):
    """Create the catalogue scraper configuration of every supplier whose
    website is one of the known shops (#690). Idempotent: existing
    configurations are left as they are."""
    return supplier_service.ensure_known_scraper_configs(db)


@router.post("/suppliers/scrape-all", status_code=202)
def trigger_scrape_all(background_tasks: BackgroundTasks):
    """Scrape every active supplier with an active configuration, one after
    the other, in the background (the known shops' configurations are
    created first). Each supplier's progress is in its logs."""
    background_tasks.add_task(supplier_service.run_scrape_all)
    return {"message": "Scraping started for every active supplier", "status": "started"}


@router.get("/suppliers/{supplier_id}/logs", response_model=List[schemas.ScraperLog])
def get_scraper_logs(
    supplier_id: int,
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """Get recent scraper logs for a supplier"""
    return supplier_service.list_scraper_logs(db, supplier_id, limit)


# =============================================================================
# CSV Import Endpoint
# =============================================================================


@router.post("/suppliers/{supplier_id}/import-csv")
async def import_products_from_csv(
    supplier_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Import products from a CSV export.

    Columns: name (required), category, price, currency, url (required),
    image_url, manufacturer, description, sku. Upserts on SKU > URL > name and
    reconciles VAT price pairs (shared modules.supplier_import).
    """
    # Only reading the upload is async. The supplier lookup, parsing and the
    # upserts are blocking work on a sync Session: off the event loop, so
    # other requests don't wait for the import (#230, #615). The supplier is
    # still looked up first: an unknown one is a 404 whatever the file.
    supplier = await run_in_threadpool(_import_supplier, db, supplier_id)

    # In chunks: past MAX_SUPPLIER_IMPORT_SIZE it is a 413 before the rest
    # is read, and past MAX_SUPPLIER_IMPORT_ROWS rows it is a 413 before
    # any row is written (utils/upload_limits.py).
    content = await read_upload_capped(file, supplier_import_limit())
    return await run_in_threadpool(_import_csv, db, supplier, content)


@router.post("/suppliers/{supplier_id}/import-json")
async def import_products_from_json(
    supplier_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Import products from JSON (an array, or {"products": [...]}).

    Uses the same upsert + VAT reconciliation as import-csv.
    """
    # Off the event loop as in import-csv (#615).
    supplier = await run_in_threadpool(_import_supplier, db, supplier_id)

    # Same caps as import-csv: bytes while reading, products before writing.
    content = await read_upload_capped(file, supplier_import_limit())
    return await run_in_threadpool(_import_json, db, supplier, content)


# The blocking parts of the two imports, run in a thread-pool worker.


def _import_supplier(db: Session, supplier_id: int):
    try:
        return supplier_service.get_import_supplier(db, supplier_id)
    except SupplierError as exc:
        raise _http_error(exc)


def _import_csv(db: Session, supplier, content: bytes) -> dict:
    try:
        rows = supplier_service.parse_csv_rows(
            content, supplier_import_row_limit()
        )
    except SupplierError as exc:
        raise _http_error(exc)

    try:
        # Start at row 2: row 1 is the CSV header (Excel-friendly numbering).
        return _import_rows(db, supplier, rows, start=2, kind="CSV")
    except Exception as e:
        logger.error(f"CSV import error: {str(e)}")
        raise_for_db_write(e, db)


def _import_json(db: Session, supplier, content: bytes) -> dict:
    try:
        raw_rows = supplier_service.parse_json_products(
            content, supplier_import_row_limit()
        )
    except SupplierError as exc:
        raise _http_error(exc)

    try:
        rows = [
            supplier_service.normalize_json_row(row, supplier) for row in raw_rows
        ]
        return _import_rows(db, supplier, rows, start=1, kind="JSON")
    except Exception as e:
        logger.error(f"JSON import error: {str(e)}")
        raise_for_db_write(e, db)


def _import_rows(db: Session, supplier, rows, start: int, kind: str) -> dict:
    imported, updated, errors = supplier_service.import_rows(
        db, supplier, rows, start=start
    )

    logger.info(
        f"{kind} import for supplier {supplier.id}: {imported} new, "
        f"{updated} updated, {len(errors)} errors"
    )
    return {
        "message": f"Import completed for {supplier.name}",
        "imported": imported,
        "updated": updated,
        "errors": errors[:10],
        "total_errors": len(errors),
    }
