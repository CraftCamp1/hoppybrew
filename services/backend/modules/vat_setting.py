"""The install's VAT rate: a preference, blank by default (2.1.1).

Until 2.1.1 the app had one VAT rate built in, a fixed 20 % default that
nobody could change: the shopping list's totals with VAT used it, and so did
every ordered row with no ``vat_rate`` of its own (``spending_service``,
migration 0091). Now the rate is ``vatRate`` in the install's preferences
(``app_settings`` row 1, ``GET``/``PUT /api/settings``): a percentage such as
``21``, or ``null`` for none.

**What happens to an install that relied on the 20 %.** Its numbers stay
exactly as they were:

* A row with no ``vat_rate`` keeps meaning 20 %, as 0091 defined it. Those
  rows are orders recorded before 2.1.1; nothing re-rates them, whatever the
  setting says later, so an old order's totals never change.
* Every row that leaves the shopping list from 2.1.1 on (ordered, shipped or
  received straight from "wanted") is stamped with the install's rate, or 0
  when it has none (``stamp_install_rate``). So a row with no rate is always
  an old one, and a new install never has one.
* An install that never chose a rate but has such old rows reads as 20 %
  (``install_vat_percent``): its shopping list, and its next orders, carry on
  at the rate it always used. ``GET /api/settings`` says so, the Settings page
  shows 20, and the next save of the preferences stores it. Clearing the box
  stores ``null``, and from then on new orders carry no VAT.
* A new install has no old rows, so its rate is blank until somebody sets it.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from Database.Models.app_settings import AppSettings
from Database.Models.stock_ledger import WantedItem

#: The preferences key, as the frontend's ``UserPreferences`` names it.
VAT_RATE_KEY = "vatRate"

#: The rate a row with no ``vat_rate`` has (0091), as a percentage.
LEGACY_VAT_PERCENT = Decimal("20")

#: The ``app_settings`` row holding the preferences.
PREFERENCES_ID = 1

#: The statuses of a row that has left the shopping list (money spent).
_SPENT = ("ordered", "shipped", "received")


class InvalidVatRate(ValueError):
    """``vatRate`` is neither null nor a percentage from 0 to 100."""


def parse_vat_percent(value: Any) -> Optional[Decimal]:
    """``vatRate`` as stored: ``None`` for none, else a percentage 0-100.

    ``null`` and ``""`` are none. A number, or a numeric string ("7.7"), is a
    percentage. Anything else -- a word, a boolean, a negative number, more
    than 100 -- raises ``InvalidVatRate``.
    """
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if isinstance(value, bool):
        raise InvalidVatRate("vatRate must be a percentage from 0 to 100, or null.")
    try:
        rate = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise InvalidVatRate("vatRate must be a percentage from 0 to 100, or null.")
    if not rate.is_finite() or rate < 0 or rate > 100:
        raise InvalidVatRate("vatRate must be a percentage from 0 to 100, or null.")
    return rate


def stored_preferences(db: Session) -> Dict[str, Any]:
    """The install's preferences as stored ({} until the first PUT)."""
    row = db.query(AppSettings).filter(AppSettings.id == PREFERENCES_ID).first()
    prefs = row.preferences if row is not None else None
    return dict(prefs) if isinstance(prefs, dict) else {}


def has_rows_at_the_old_rate(db: Session) -> bool:
    """Has this install costed orders recorded with the built-in 20 %?"""
    return (
        db.query(WantedItem.id)
        .filter(
            WantedItem.vat_rate.is_(None),
            WantedItem.status.in_(_SPENT),
            (WantedItem.order_cost.isnot(None)) | (WantedItem.order_cost_gross.isnot(None)),
        )
        .first()
        is not None
    )


def install_vat_percent(db: Session, prefs: Optional[Dict[str, Any]] = None) -> Optional[Decimal]:
    """The install's VAT rate as a percentage, or ``None`` for none.

    The stored ``vatRate`` when the install has chosen one (``null``
    included); otherwise 20 for an install with orders at the old built-in
    rate, and none for any other. An unreadable stored value counts as none.
    """
    prefs = stored_preferences(db) if prefs is None else prefs
    if VAT_RATE_KEY in prefs:
        try:
            return parse_vat_percent(prefs[VAT_RATE_KEY])
        except InvalidVatRate:
            return None
    return LEGACY_VAT_PERCENT if has_rows_at_the_old_rate(db) else None


def effective_preferences(db: Session) -> Dict[str, Any]:
    """What ``GET /api/settings`` answers: the stored preferences, plus
    ``vatRate`` 20 for an install that relied on the old rate and has not
    chosen one. Reads only."""
    prefs = stored_preferences(db)
    if VAT_RATE_KEY not in prefs:
        derived = install_vat_percent(db, prefs)
        if derived is not None:
            prefs[VAT_RATE_KEY] = int(derived) if derived == derived.to_integral() else float(derived)
    return prefs


def stamp_install_rate(db: Session, item: WantedItem, from_status: Optional[str]) -> None:
    """Give a row leaving the shopping list the install's rate (2.1.1).

    Only a row that was ``wanted`` and has no rate of its own: an order
    placed before 2.1.1 keeps its NULL (the old 20 %) when it is marked
    shipped or received later. No rate set stamps 0: the cost entered is what
    was paid, with no VAT on top.
    """
    if (from_status or "wanted") != "wanted" or item.vat_rate is not None:
        return
    percent = install_vat_percent(db)
    item.vat_rate = (percent / 100) if percent is not None else Decimal("0")
