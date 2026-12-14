"""A supplier's scraper configuration: writer-only, reads included (#767).

Split out of ``api/endpoints/suppliers.py`` when a viewer was let read the
suppliers themselves (name, country, currency, website, contact, scrape
logs). The configuration is not for a viewer: its ``request_headers`` may
carry a shop's cookie or API key, and its selectors and URLs are how this
install scrapes. So it sits on its own router, which ``api/router.py`` gives
the writer-only guard for every method.

The routes, their paths, bodies and answers are unchanged.
"""

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from database import get_db
from modules import supplier_service
from modules.supplier_service import SupplierError
from api.endpoints.suppliers import _http_error
import Database.Schemas.supplier_schemas as schemas
from logger_config import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/suppliers/{supplier_id}/scraper-config", response_model=schemas.ScraperConfig, status_code=201)
def create_scraper_config(
    supplier_id: int,
    config: schemas.ScraperConfigCreate,
    db: Session = Depends(get_db)
):
    """Create scraper configuration for a supplier"""
    try:
        return supplier_service.create_scraper_config(db, supplier_id, config)

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error creating scraper config: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error creating scraper config")


@router.get("/suppliers/{supplier_id}/scraper-config", response_model=schemas.ScraperConfig)
def get_scraper_config(
    supplier_id: int,
    db: Session = Depends(get_db)
):
    """Get scraper configuration for a supplier"""
    try:
        return supplier_service.get_scraper_config(db, supplier_id)
    except SupplierError as exc:
        raise _http_error(exc)


@router.put("/suppliers/{supplier_id}/scraper-config", response_model=schemas.ScraperConfig)
def update_scraper_config(
    supplier_id: int,
    config_update: schemas.ScraperConfigUpdate,
    db: Session = Depends(get_db)
):
    """Update scraper configuration for a supplier"""
    try:
        return supplier_service.update_scraper_config(
            db, supplier_id, config_update
        )

    except SupplierError as exc:
        raise _http_error(exc)
    except Exception as e:
        logger.error(f"Error updating scraper config: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=500, detail="Error updating scraper config")
