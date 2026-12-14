"""Pressure said in psi and bar, as the app says it everywhere.

Storage does not change: a fermentation profile step's target and a keg's
carbonation pressure are psi, a hand-read spunding gauge is bar. Text the
backend writes itself (the plan-step notes on a batch's timeline) carries
both, in the wording the frontend uses (``lib/pressure.ts``):
"10 psi (0.69 bar)" -- psi to at most 1 decimal, bar to 2 -- with the
install's preferred unit (``app_settings.preferences.pressureUnit``) first.
"""

from __future__ import annotations

import math
from typing import Any, Optional

from sqlalchemy.orm import Session

from Database.Models.app_settings import AppSettings
from modules.brewing_calculations import PSI_TO_BAR

UNITS = ("psi", "bar")
DEFAULT_FIRST = "psi"


def _number(value: Any) -> Optional[float]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _psi_text(psi: float) -> str:
    return ("%.1f" % psi).rstrip("0").rstrip(".") + " psi"


def _bar_text(bar: float) -> str:
    return "%.2f bar" % bar


def format_pressure(psi: Any, first: str = DEFAULT_FIRST) -> Optional[str]:
    """``"10 psi (0.69 bar)"``, or ``"0.69 bar (10 psi)"`` with ``first="bar"``.

    None when there is no pressure (a real 0 is a pressure: a valve wide open).
    """
    number = _number(psi)
    if number is None:
        return None
    psi_text = _psi_text(number)
    bar_text = _bar_text(number * PSI_TO_BAR)
    if first == "bar":
        return f"{bar_text} ({psi_text})"
    return f"{psi_text} ({bar_text})"


def pressure_unit_first(db: Session) -> str:
    """The unit the install shows first: ``"psi"`` unless it chose ``"bar"``."""
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    preferences = (row.preferences if row is not None else None) or {}
    unit = preferences.get("pressureUnit") if isinstance(preferences, dict) else None
    return unit if unit in UNITS else DEFAULT_FIRST
