# api/../utils/http_errors.py
"""Shared helpers for translating low-level errors into HTTP responses.

These keep endpoint error handling uniform. Genuine, client-attributable
failures (for example a unique or foreign-key violation) are mapped to a
specific 4xx with a curated message, while unexpected/server faults are
re-raised so the global exception handler in ``main.py`` can return a
sanitized 500 and log the details server-side -- instead of echoing raw
internal exception strings back to the caller as a misleading ``400``.
"""

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

__all__ = ["raise_for_db_write"]


def raise_for_db_write(
    exc: Exception,
    db: Session | None = None,
    *,
    conflict_detail: str = "Request conflicts with existing data",
) -> None:
    """Re-raise ``exc`` as the appropriate HTTP error from a DB write path.

    Intended to be called from an ``except Exception`` block that wraps a
    database write. It:

    - rolls back ``db`` (when provided) so the session is left usable,
    - re-raises an existing :class:`HTTPException` unchanged (so a nested
      404/403/422 is not masked as a 400),
    - maps :class:`sqlalchemy.exc.IntegrityError` to ``409 Conflict`` with a
      curated, non-leaking message,
    - re-raises anything else unchanged so the global exception handler turns
      it into a sanitized ``500`` (and logs the internals server-side).

    This function never returns; it always raises.
    """
    if db is not None:
        db.rollback()

    if isinstance(exc, HTTPException):
        raise exc

    if isinstance(exc, IntegrityError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=conflict_detail
        ) from exc

    raise exc
