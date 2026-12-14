# api/endpoints/stock_ledger.py
"""
Inventory Ledger API Endpoints

Transaction-based inventory management with:
- Inventory items CRUD
- Inventory transactions (purchases, usage, adjustments)
- Shopping list (wanted items)
- Inventory summary & cost analysis

A thin router (#305): parse the request, call ``modules.stock_ledger_service``,
map its domain errors to the HTTP status and detail these routes have always
answered with, return.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date

from auth import require_admin_if_auth_enabled, require_writer_unless_read
from database import get_db
from modules.pagination import PaginationParams, paginate
from modules import spending_service, stock_ledger_service
from modules.stock_ledger_service import StockLedgerError
from Database.Schemas.stock_ledger import (
    Priority,
    StockItemCreate,
    StockItemUpdate,
    StockItemResponse,
    StockItemWithBalance,
    StockTransactionCreate,
    StockTransactionResponse,
    PurchaseTransaction,
    UsageTransaction,
    AdjustmentTransaction,
    WantedItemCreate,
    WantedItemUpdate,
    WantedItemResponse,
    MarkAsOrdered,
    MarkAsShipped,
    ReceiveOrder,
    StockCountRequest,
    StockCountResponse,
    OrderImport,
)
from utils.http_errors import raise_for_db_write

router = APIRouter(prefix="/inventory", tags=["Inventory"])


# The HTTP answer for each domain error the service raises. The detail is the
# error's own; these are the statuses the routes returned before #305.
_HTTP_STATUS = {
    stock_ledger_service.StockItemNotFound: 404,
    stock_ledger_service.ProductNotFound: 404,
    stock_ledger_service.StockItemExistsForProduct: 400,
    stock_ledger_service.BatchNotFound: 404,
    stock_ledger_service.WantedItemNotFound: 404,
    stock_ledger_service.CostTooLarge: 422,
    stock_ledger_service.NoAdjustmentNeeded: 400,
    stock_ledger_service.CountDateInFuture: 422,
    stock_ledger_service.CountedItemsNotFound: 404,
    stock_ledger_service.CountedItemsInactive: 422,
    stock_ledger_service.WantedItemNamesNothing: 422,
    stock_ledger_service.StockItemUndetermined: 400,
    stock_ledger_service.WantedItemStateConflict: 409,
    stock_ledger_service.WantedItemNotStorable: 422,
    stock_ledger_service.WantedItemNeedsStock: 422,
    spending_service.OrderImportError: 422,
    spending_service.OrderTotalMismatch: 422,
    spending_service.OrderSupplierNotFound: 404,
    spending_service.OrderReplaceRefused: 409,
}


def _http_error(exc: StockLedgerError) -> HTTPException:
    return HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


# =============================================================================
# Stock Items CRUD
# =============================================================================

@router.get("/items", response_model=List[StockItemWithBalance])
def list_stock_items(
    category: Optional[str] = None,
    product_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock_only: bool = False,
    active_only: bool = True,
    limit: int = Query(100, le=500),
    offset: int = 0,
    today: Optional[date] = Query(
        None,
        description="The brewer's local date (the browser sends it), for expiry; defaults to the server's date",
    ),
    db: Session = Depends(get_db),
):
    """List all stock items with current balances."""
    return stock_ledger_service.list_stock_items(
        db,
        category=category,
        product_id=product_id,
        search=search,
        low_stock_only=low_stock_only,
        active_only=active_only,
        limit=limit,
        offset=offset,
        today=today,
    )


@router.post("/items", response_model=StockItemResponse)
def create_stock_item(
    item: StockItemCreate,
    db: Session = Depends(get_db),
):
    """Create a new inventory item."""
    return stock_ledger_service.create_stock_item(db, item)


@router.get("/items/{item_id}", response_model=StockItemWithBalance)
def get_stock_item(
    item_id: int,
    include_transactions: bool = False,
    today: Optional[date] = Query(
        None,
        description="The brewer's local date (the browser sends it), for expiry; defaults to the server's date",
    ),
    db: Session = Depends(get_db),
):
    """Get a single inventory item with balance."""
    try:
        return stock_ledger_service.get_stock_item(
            db, item_id, include_transactions, today=today
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.put("/items/{item_id}", response_model=StockItemResponse)
def update_stock_item(
    item_id: int,
    item_update: StockItemUpdate,
    db: Session = Depends(get_db),
):
    """Update an inventory item."""
    try:
        return stock_ledger_service.update_stock_item(db, item_id, item_update)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.delete("/items/{item_id}")
def delete_stock_item(
    item_id: int,
    db: Session = Depends(get_db),
):
    """Delete an inventory item (and all its transactions)."""
    try:
        stock_ledger_service.delete_stock_item(db, item_id)
    except StockLedgerError as exc:
        raise _http_error(exc)
    return {"message": "Inventory item deleted"}


@router.post("/items/from-product/{product_id}", response_model=StockItemResponse)
def create_stock_item_from_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """Create an inventory item from a product catalog entry."""
    try:
        return stock_ledger_service.create_stock_item_from_product(db, product_id)
    except StockLedgerError as exc:
        raise _http_error(exc)


# =============================================================================
# Inventory Transactions
# =============================================================================

@router.get("/transactions", response_model=List[StockTransactionResponse])
def list_transactions(
    stock_item_id: Optional[int] = None,
    transaction_type: Optional[str] = None,
    batch_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List inventory transactions with filters."""
    return stock_ledger_service.list_transactions(
        db,
        stock_item_id=stock_item_id,
        transaction_type=transaction_type,
        batch_id=batch_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )


@router.post("/transactions", response_model=StockTransactionResponse)
def create_transaction(
    transaction: StockTransactionCreate,
    db: Session = Depends(get_db),
):
    """Create a generic inventory transaction."""
    try:
        return stock_ledger_service.create_transaction(db, transaction)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/transactions/purchase", response_model=StockTransactionResponse)
def record_purchase(
    purchase: PurchaseTransaction,
    db: Session = Depends(get_db),
):
    """Record a purchase (inventory in)."""
    try:
        return stock_ledger_service.record_purchase(db, purchase)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/transactions/use", response_model=StockTransactionResponse)
def record_usage(
    usage: UsageTransaction,
    db: Session = Depends(get_db),
):
    """Record usage, in a batch or not (inventory out)."""
    try:
        return stock_ledger_service.record_usage(db, usage)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/transactions/adjust", response_model=StockTransactionResponse)
def record_adjustment(
    adjustment: AdjustmentTransaction,
    db: Session = Depends(get_db),
):
    """Record an inventory adjustment (count correction)."""
    try:
        return stock_ledger_service.record_adjustment(db, adjustment)
    except StockLedgerError as exc:
        raise _http_error(exc)


# =============================================================================
# Stock count (stock-take)
# =============================================================================

@router.post("/stock-count", response_model=StockCountResponse)
def record_stock_count(
    count: StockCountRequest,
    db: Session = Depends(get_db),
    user=Depends(require_writer_unless_read),
):
    """Save a whole stock count (stock-take) at once.

    For every counted item the counted quantity is compared with what the
    ledger holds **now** -- not with a figure the client sends -- and one
    ``adjust_up`` or ``adjust_down`` transaction is written for the difference.
    An item whose count matches the ledger gets no transaction. Items that are
    not in the request are not touched.

    All or nothing: an unknown or inactive item, or any failure while writing,
    saves none of the count.

    ``count_date`` is the day the shelves were counted and dates the
    adjustments; the difference is always against the present balance, so a
    count dated in the past still leaves today's balance equal to the count.
    """
    try:
        count_date, counted_at = stock_ledger_service.stock_count_moment(
            count.count_date
        )
    except StockLedgerError as exc:
        raise _http_error(exc)

    try:
        results = stock_ledger_service.stage_stock_count(
            db, count, count_date, counted_at, user
        )
        db.commit()
    except StockLedgerError as exc:
        raise_for_db_write(_http_error(exc), db)
    except Exception as exc:
        raise_for_db_write(exc, db)

    return stock_ledger_service.stock_count_summary(count_date, results)


# =============================================================================
# Shopping List (Wanted Items)
# =============================================================================

@router.get("/wanted", response_model=List[WantedItemResponse])
def list_wanted_items(
    response: Response,
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
):
    """List shopping list items.

    Supports optional ``skip``/``limit`` pagination (issue #235); the total
    count is returned in the ``X-Total-Count`` header. Omitting ``limit``
    returns all items (unchanged legacy behaviour).
    """
    items = paginate(
        stock_ledger_service.wanted_items_query(
            db, status=status, category=category, priority=priority
        ),
        response,
        pagination,
    )
    return stock_ledger_service.enrich_wanted_items(items)


@router.post("/wanted", response_model=WantedItemResponse)
def add_to_shopping_list(
    item: WantedItemCreate,
    db: Session = Depends(get_db),
):
    """Add item to shopping list."""
    return stock_ledger_service.wanted_item_answer(
        stock_ledger_service.add_to_shopping_list(db, item)
    )


@router.post("/wanted/from-product/{product_id}", response_model=WantedItemResponse)
def add_product_to_shopping_list(
    product_id: int,
    # The same bounds as the body of ``POST /wanted``: a value the response
    # cannot carry is a 422 here rather than a stored row and a 500 (#591).
    quantity: float = Query(
        1, gt=0, allow_inf_nan=False, description="Number of packs"
    ),
    priority: Priority = "normal",
    reason: Optional[str] = Query(None, max_length=255),
    db: Session = Depends(get_db),
):
    """Add a product from catalog to shopping list, counted in packs."""
    try:
        return stock_ledger_service.wanted_item_answer(
            stock_ledger_service.add_product_to_shopping_list(
                db, product_id, quantity=quantity, priority=priority, reason=reason
            )
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.get("/wanted/{item_id}", response_model=WantedItemResponse)
def get_wanted_item(
    item_id: int,
    db: Session = Depends(get_db),
):
    """Get one shopping list item, whatever its status.

    ``GET /wanted`` lists only the active rows (wanted, ordered, shipped)
    unless a status is asked for, so a row that was just received is not on
    it. This answers for any row by id, with the same linked names and
    fallback estimate the list gives it (#607). 404 when there is no such row.
    """
    try:
        return stock_ledger_service.get_wanted_item(db, item_id)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.put("/wanted/{item_id}", response_model=WantedItemResponse)
def update_wanted_item(
    item_id: int,
    item_update: WantedItemUpdate,
    db: Session = Depends(get_db),
):
    """Update a shopping list item.

    Answers with the row as ``GET /wanted/{item_id}`` gives it (#613). A
    change of quantity, unit or product works the estimate out again from
    the product's price, unless the same request sets one.

    The status only goes back a step, to cancelled, or from cancelled to
    wanted (#624); forward is ``/order``, ``/ship`` and ``/receive``, and a
    received row keeps its status. Anything else is a 409 that changes
    nothing.
    """
    try:
        return stock_ledger_service.wanted_item_answer(
            stock_ledger_service.update_wanted_item(db, item_id, item_update)
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/wanted/{item_id}/order", response_model=WantedItemResponse)
def mark_as_ordered(
    item_id: int,
    order_info: MarkAsOrdered,
    db: Session = Depends(get_db),
):
    """Mark shopping list item as ordered."""
    try:
        return stock_ledger_service.wanted_item_answer(
            stock_ledger_service.mark_as_ordered(db, item_id, order_info)
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/wanted/{item_id}/ship", response_model=WantedItemResponse)
def mark_as_shipped(
    item_id: int,
    ship_info: MarkAsShipped,
    db: Session = Depends(get_db),
):
    """Mark shopping list item as shipped."""
    try:
        return stock_ledger_service.wanted_item_answer(
            stock_ledger_service.mark_as_shipped(db, item_id, ship_info)
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/wanted/{item_id}/receive", response_model=dict)
def receive_order(
    item_id: int,
    receive_info: ReceiveOrder,
    db: Session = Depends(get_db),
):
    """
    Receive a shopping list item.
    Creates a stock item (if needed) and records a purchase transaction.
    """
    try:
        return stock_ledger_service.receive_order(db, item_id, receive_info)
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.post("/wanted/{item_id}/receive-without-stock", response_model=WantedItemResponse)
def receive_without_stock(
    item_id: int,
    db: Session = Depends(get_db),
):
    """Mark a shipping, fee, discount or refund line received (#701.2).

    No stock item and no purchase on the stock ledger: such a line is not
    goods. 422 for any other row (goods are received with ``/receive``),
    409 for one already received or cancelled.
    """
    try:
        return stock_ledger_service.wanted_item_answer(
            stock_ledger_service.receive_without_stock(db, item_id)
        )
    except StockLedgerError as exc:
        raise _http_error(exc)


@router.delete("/wanted/{item_id}")
def delete_wanted_item(
    item_id: int,
    db: Session = Depends(get_db),
):
    """Delete a shopping list item.

    409 when a stock transaction references it (#613, #701.3): its purchase
    is on the stock ledger, and the row is that purchase's record in its
    order. An imported order's received rows have no transaction and can go.
    """
    try:
        stock_ledger_service.delete_wanted_item(db, item_id)
    except StockLedgerError as exc:
        raise _http_error(exc)
    return {"message": "Wanted item deleted"}


# =============================================================================
# Inventory Dashboard & Analytics
# =============================================================================

@router.get("/dashboard")
def get_inventory_dashboard(
    today: Optional[date] = Query(
        None,
        description="The brewer's local date (the browser sends it), for expiry; defaults to the server's date",
    ),
    db: Session = Depends(get_db),
):
    """Get inventory dashboard with summary stats."""
    return stock_ledger_service.inventory_dashboard(db, today=today)


@router.get("/analytics/costs")
def get_cost_analysis(
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    """Get cost analysis report.

    ``from_date`` and ``to_date`` are both whole days and both inclusive; the
    default period is the last 365 days up to and including today.

    The columns compared against them are timestamps, and a date compared
    with a timestamp is that day's midnight. ``<= to_date`` therefore stopped
    at 00:00 on the last day: a purchase recorded today was missing from the
    default report until tomorrow, and an explicit ``to_date`` lost its own
    day the same way. The upper bound is the last microsecond of ``to_date``,
    which is as fine as either column stores.
    """
    return stock_ledger_service.cost_analysis(db, from_date=from_date, to_date=to_date)


@router.get("/analytics/item/{item_id}/history")
def get_item_cost_history(
    item_id: int,
    db: Session = Depends(get_db),
):
    """Get cost history for a specific item."""
    try:
        return stock_ledger_service.item_cost_history(db, item_id)
    except StockLedgerError as exc:
        raise _http_error(exc)


# =============================================================================
# Past orders and spending (#688)
# =============================================================================

@router.post("/orders/import", status_code=201)
def import_past_order(
    order: OrderImport,
    response: Response,
    replace: bool = Query(
        False,
        description="Store the order again as sent when it is already recorded",
    ),
    db: Session = Depends(get_db),
    _admin=Depends(require_admin_if_auth_enabled),
):
    """Record one past order from its invoice as received rows. Admin only.

    No stock transaction is written: the order is a record of money spent.
    201 with the rows made; 200 with the rows already there when the same
    supplier + order reference was imported before (nothing changes unless
    ``replace=true``). 422 when the lines do not add up to the invoice total.
    Attach the invoice file with ``POST /inventory/orders/{ref}/attachments``.
    """
    try:
        result = spending_service.import_order(db, order, replace=replace)
    except StockLedgerError as exc:
        raise _http_error(exc)
    if not result["created"]:
        response.status_code = 200
    return result


@router.get("/spending")
def get_spending_summary(db: Session = Depends(get_db)):
    """What orders have cost, in EUR with and without VAT (#688).

    All time, per year, per supplier, per country and per group of line
    categories, over every ordered, shipped or received shopping-list row.
    """
    return spending_service.spending_summary(db)
