"""Additive, backward-compatible pagination for list endpoints (issue #10).

Adds optional ``skip``/``limit`` query params. When ``limit`` is omitted the
endpoint returns the full list exactly as before, so existing frontend
consumers (which expect a bare array) keep working. The total record count is
always returned in the ``X-Total-Count`` response header rather than wrapping
the body in an envelope.
"""

from typing import Optional

from fastapi import Query, Response

DEFAULT_MAX_PAGE_SIZE = 100

TOTAL_COUNT_HEADER = "X-Total-Count"


class PaginationParams:
    """Reusable FastAPI dependency for ``skip``/``limit`` query params."""

    def __init__(
        self,
        skip: int = Query(0, ge=0, description="Records to skip (offset)."),
        limit: Optional[int] = Query(
            None,
            ge=1,
            le=DEFAULT_MAX_PAGE_SIZE,
            description=(
                "Max records to return (page size). Omit to return all records "
                "(unchanged legacy behaviour). Max "
                f"{DEFAULT_MAX_PAGE_SIZE}."
            ),
        ),
    ):
        self.skip = skip
        self.limit = limit


def paginate(
    query,
    response: Response,
    pagination: PaginationParams,
    *,
    total: Optional[int] = None,
):
    """Apply ``skip``/``limit`` to a SQLAlchemy query and set the total header.

    ``total`` may be passed explicitly for queries whose ``.count()`` would be
    inflated by collection ``joinedload`` joins; otherwise ``query.count()`` is
    used.

    Returns the resulting list of rows (sliced only when ``limit`` is given).
    """
    if total is None:
        total = query.count()
    response.headers[TOTAL_COUNT_HEADER] = str(total)
    # Let cross-origin browser clients read the header.
    response.headers["Access-Control-Expose-Headers"] = TOTAL_COUNT_HEADER

    if pagination.skip:
        query = query.offset(pagination.skip)
    if pagination.limit is not None:
        query = query.limit(pagination.limit)
    return query.all()
