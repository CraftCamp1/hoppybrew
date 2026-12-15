"""Global app settings (singleton) — user preferences persisted server-side.

The preferences are install-wide, not per user. Any active user may read them
(a viewer's unit choices start from the install's); only a writer may change
them (router guard ``_READ_WRITE`` in ``api/router.py``, #568). Reading never
writes: the singleton row is created by the first PUT, not by a GET.

``vatRate`` (2.1.1) is the install's VAT rate, a percentage or ``null``; see
``modules/vat_setting.py`` for what an install that never chose one reads.
"""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from Database.Models.app_settings import AppSettings
from modules.vat_setting import (
    VAT_RATE_KEY,
    InvalidVatRate,
    effective_preferences,
    parse_vat_percent,
)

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
    An install that relied on the old built-in 20 % VAT and has not chosen a
    rate reads ``vatRate`` 20 (``modules/vat_setting.py``).
    """
    return effective_preferences(db)


@router.put("/settings", response_model=Dict[str, Any])
def update_settings(
    preferences: Dict[str, Any], db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Replace the stored global preferences.

    ``vatRate`` must be ``null`` or a percentage from 0 to 100 (422 else).
    """
    if preferences and VAT_RATE_KEY in preferences:
        try:
            parse_vat_percent(preferences[VAT_RATE_KEY])
        except InvalidVatRate as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    row = _get_or_create(db)
    row.preferences = preferences or {}
    db.commit()
    db.refresh(row)
    return row.preferences or {}
