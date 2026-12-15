"""Things the install remembers about itself: one ``app_settings`` row.

``app_settings`` row 1 holds the install's preferences, which the app reads and
replaces whole through ``GET``/``PUT /api/settings``. Row 2 (``INSTALL_STATE_ID``)
is the server's own: a small JSON object of markers such as "the demo data was
seeded on this database". No endpoint reads or writes it, so a ``PUT`` of the
preferences can never drop a marker, and the markers live in the database, so
they survive restarts, upgrades and image rebuilds.

A marker is a name and a value (an ISO timestamp by convention). Markers are
only ever added; removing demo data, for one, leaves its marker in place.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from Database.Models.app_settings import AppSettings

#: The ``app_settings`` row that holds the markers (row 1 is the preferences).
INSTALL_STATE_ID = 2

#: Set when the demo data is seeded (``seeds/demo.py``); kept after ``--remove``.
DEMO_SEEDED = "demo_seeded_at"


def get_marker(db: Session, name: str) -> Optional[str]:
    """The marker's value, or None when it was never set."""
    row = db.get(AppSettings, INSTALL_STATE_ID)
    state = (row.preferences if row is not None else None) or {}
    value = state.get(name) if isinstance(state, dict) else None
    return str(value) if value is not None else None


def set_marker(db: Session, name: str, value: Optional[str] = None) -> str:
    """Record the marker (default value: now, UTC). Flushes; the caller commits."""
    value = value or datetime.now(timezone.utc).isoformat(timespec="seconds")
    row = db.get(AppSettings, INSTALL_STATE_ID)
    if row is None:
        row = AppSettings(id=INSTALL_STATE_ID, preferences={})
        db.add(row)
    state = dict(row.preferences or {}) if isinstance(row.preferences, dict) else {}
    state[name] = value
    # A new dict, so SQLAlchemy sees the JSON column change.
    row.preferences = state
    db.flush()
    return value
