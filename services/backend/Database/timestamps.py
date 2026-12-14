"""One timestamp strategy: timezone-aware UTC, in the schema and in the code (#318).

Every timestamp column in the models is a :class:`UTCDateTime`, which is
``DateTime(timezone=True)`` -- ``timestamptz`` on PostgreSQL -- with two
guarantees added on the Python side, on every backend:

- **what goes in is an instant.** An aware value is converted to UTC. A naive
  value is read as UTC, which is what every naive value in this code base has
  always meant (see ``0083_timestamps_utc``). A plain ``date`` -- a filter
  such as ``transaction_date <= to_date`` -- becomes midnight UTC that day,
  which is what PostgreSQL did with it when the column was naive and the
  server ran in UTC.
- **what comes out is aware UTC.** PostgreSQL returns ``timestamptz`` in the
  session's zone; SQLite has no zone at all and returns a naive value. Both are
  normalised to ``tzinfo=UTC``, so a value read from the database can always be
  compared with :func:`utc_now` and always serialises with an offset
  (``...Z`` from Pydantic, ``...+00:00`` from ``isoformat()``).

:func:`utc_now` is the one "now" for anything written to the database or
compared with a value read from it. ``datetime.now()`` (the container's local
wall clock) and ``datetime.utcnow()`` (naive, deprecated) are not.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy.types import DateTime, TypeDecorator

UTC = timezone.utc


def utc_now() -> datetime:
    """The current instant, timezone-aware, in UTC."""
    return datetime.now(UTC)


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """An aware UTC ``datetime``; a naive one is read as UTC. ``None`` stays."""
    if value is None:
        return None
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class UTCDateTime(TypeDecorator):
    """``DateTime(timezone=True)`` that always binds and returns aware UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if isinstance(value, datetime):
            return as_utc(value)
        if isinstance(value, date):
            return datetime.combine(value, time.min, tzinfo=UTC)
        # None, or a SQL expression / string the driver will handle.
        return value

    def process_result_value(self, value, dialect):
        if isinstance(value, datetime):
            return as_utc(value)
        return value
