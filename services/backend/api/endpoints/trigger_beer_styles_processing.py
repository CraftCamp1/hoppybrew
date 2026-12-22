# api/endpoints/trigger_beer_styles_processing.py

from datetime import datetime
from typing import List, Optional

import requests
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict

from database import get_db, get_session_local
import Database.Models as models
from api.scripts.beer_styles_processing import scrape_and_process_beer_styles
from Services.style_scrapers import ba, wbc
from Services.style_scrapers.refresh import (
    ALL_SOURCES,
    FETCHED_SOURCES,
    fetch_page,
    refresh,
)
from logger_config import get_logger
from Database.timestamps import utc_now

router = APIRouter()
logger = get_logger("beer_style_refresh")


class BeerStyleRefreshResponse(BaseModel):
    message: str
    task_id: str

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message": "Beer style refresh queued for processing.",
                "task_id": "42",
            }
        }
    )


class BeerStyleRefreshRunOut(BaseModel):
    """Status of a beer-style refresh run (#46)."""

    id: int
    status: str  # queued | running | success | failed
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    imported_count: Optional[int] = None
    updated_count: Optional[int] = None
    unchanged_count: Optional[int] = None
    total_count: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


def _execute_refresh(run_id: int) -> None:
    """Run the scrape in the background, recording status + counts on the run row.

    Uses its own session (background tasks run after the request session
    closes).

    The counts are now about ``beer_styles``, the table the Styles page
    actually reads. Until #438 this ran only the legacy scrape, which writes
    ``style_guidelines`` - a table nothing in the app reads - so pressing
    Refresh changed nothing a brewer could see.

    The legacy write still happens, from the same fetched page rather than a
    second request, so the table keeps being maintained until someone decides
    to retire it. A failure there is recorded but does not fail the run: the
    styles are what the button is for.
    """
    session_local = get_session_local()
    db = session_local()
    try:
        run = db.get(models.BeerStyleRefreshRun, run_id)
        if run is None:
            return
        run.status = "running"
        run.started_at = utc_now()
        db.commit()

        try:
            pages, fetch_errors = _fetch_pages()
            # A page that could not be fetched leaves its own source out; the
            # others, and the sources that need no page, still run.
            report = refresh(
                db,
                sources=tuple(
                    key
                    for key in ALL_SOURCES
                    if key in pages or key not in FETCHED_SOURCES
                ),
                ba_html=pages.get("ba"),
                wbc_html=pages.get("wbc"),
            )
            report.errors[:0] = fetch_errors
            db.commit()

            run.imported_count = report.inserted
            run.updated_count = report.updated
            run.unchanged_count = report.unchanged
            run.total_count = db.query(models.BeerStyle).count()
            if report.ok:
                run.status = "success"
            else:
                run.status = "failed"
                run.error_message = report.summary()[:2000]

            if "ba" in pages:
                _refresh_legacy_guidelines(db, pages["ba"], run)
        except Exception as exc:  # noqa: BLE001 - record any scrape failure
            db.rollback()
            run = db.get(models.BeerStyleRefreshRun, run_id)
            if run is not None:
                run.status = "failed"
                run.error_message = str(exc)[:2000]
        if run is not None:
            run.finished_at = utc_now()
        db.commit()
    finally:
        db.close()


def _fetch_pages() -> tuple:
    """The guideline pages by source key, and an error line for each that failed.

    One at a time and each in its own ``try``: a server that cannot reach one
    site (or any site) still gets the sources that came through, and the ones
    that are read from committed files (the cider styles, the BJCP links).
    """
    pages: dict = {}
    errors: list = []
    for key, module in (("ba", ba), ("wbc", wbc)):
        try:
            pages[key] = fetch_page(module.PAGE_URL)
        except requests.RequestException as exc:
            logger.warning("%s: could not fetch %s: %s", module.SOURCE_NAME, module.PAGE_URL, exc)
            errors.append(f"{module.SOURCE_NAME}: {exc}")
    return pages, errors


def _refresh_legacy_guidelines(db, ba_html: str, run) -> None:
    """Keep the legacy ``style_guidelines`` table up to date too.

    Nothing in the app reads it, but it holds 168 rows and deleting data is
    not this change's job. Reuses the page we already fetched.
    """
    try:
        scrape_and_process_beer_styles(html=ba_html)
    except Exception as exc:  # noqa: BLE001 - never fail the run for this
        logger.warning("legacy style_guidelines refresh failed: %s", exc)
        note = f"style_guidelines not updated: {exc}"
        run.error_message = (
            f"{run.error_message}; {note}" if run.error_message else note
        )[:2000]


@router.post(
    "/refresh-beer-styles",
    response_model=BeerStyleRefreshResponse,
    summary="Refresh cached beer style data",
    response_description="Acknowledgement that the refresh has been queued.",
)
def trigger_script(
    background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    """Queue the style refresh: the guideline pages, then the committed lists."""
    run = models.BeerStyleRefreshRun(status="queued", created_at=utc_now())
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(_execute_refresh, run.id)
    return BeerStyleRefreshResponse(
        message="Beer style refresh queued for processing.", task_id=str(run.id)
    )


@router.get(
    "/refresh-beer-styles/status",
    response_model=Optional[BeerStyleRefreshRunOut],
    summary="Latest beer-style refresh run status",
)
def refresh_status(db: Session = Depends(get_db)):
    """Return the most recent refresh run (or null if none have been triggered)."""
    return (
        db.query(models.BeerStyleRefreshRun)
        .order_by(models.BeerStyleRefreshRun.id.desc())
        .first()
    )


@router.get(
    "/refresh-beer-styles/runs",
    response_model=List[BeerStyleRefreshRunOut],
    summary="Recent beer-style refresh runs",
)
def refresh_runs(limit: int = 10, db: Session = Depends(get_db)):
    """Return recent refresh runs, newest first."""
    return (
        db.query(models.BeerStyleRefreshRun)
        .order_by(models.BeerStyleRefreshRun.id.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
