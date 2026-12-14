"""Global app settings (singleton) — user preferences persisted server-side.

The preferences are install-wide, not per user. Any active user may read them
(a viewer's unit choices start from the install's); only a writer may change
them (router guard ``_READ_WRITE`` in ``api/router.py``, #568). Reading never
writes: the singleton row is created by the first PUT, not by a GET.
"""

from typing import Any, Dict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from Database.Models.app_settings import AppSettings

router = APIRouter()

SINGLETON_ID = 1


def _get_or_create(db: Session) -> AppSettings:
    row = db.query(AppSettings).filter(AppSettings.id == SINGLETON_ID).first()
    if row is None:
        row = AppSettings(id=SINGLETON_ID, preferences={})
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("/settings", response_model=Dict[str, Any])
def get_settings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return the stored global preferences ({} until the first PUT).

    Read-only on purpose: a viewer may call this, and a viewer's GET must not
    write a row (tests/test_authz_viewer_reads.py watches the ORM for that).
    """
    row = db.query(AppSettings).filter(AppSettings.id == SINGLETON_ID).first()
    return (row.preferences if row else None) or {}


@router.put("/settings", response_model=Dict[str, Any])
def update_settings(
    preferences: Dict[str, Any], db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Replace the stored global preferences."""
    row = _get_or_create(db)
    row.preferences = preferences or {}
    db.commit()
    db.refresh(row)
    return row.preferences or {}
