"""Stock ledger service layer (#305).

The transaction-based inventory behind ``/inventory``: stock items, the
transactions that make up their balances (purchases, usage, adjustments, a
whole stock count), the shopping list and its order workflow, and the
dashboard and cost reports. Extracted from ``api/endpoints/stock_ledger.py``,
which now only parses requests, calls in here and maps the errors below to
HTTP (the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.

Every function commits its own write, as the endpoints did, except the stock
count: ``stage_stock_count`` adds and flushes, and the router commits inside the
same ``raise_for_db_write`` it always used, so the count stays all or nothing.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

import sqlalchemy as sa
from pydantic import ValidationError
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Query, Session, joinedload, object_session

from Database.Models.batches import Batches
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from Database.Schemas.stock_ledger import (
    WANTED_ITEM_EMPTY_MESSAGE,
    WANTED_ITEM_NAMING_FIELDS,
    WantedItemBase,
    WantedItemResponse,
    wanted_item_names_something,
)
from Database.Schemas.strict_input import numeric_column_bound
from Database.timestamps import utc_now
from modules.batch_service import brewer_day
from modules.vat_setting import stamp_install_rate
from modules.wanted_item_cost import estimate_wanted_cost


class StockLedgerError(Exception):
    """A request the stock ledger refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class StockItemNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Inventory item not found")


class ProductNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Product not found")


class StockItemExistsForProduct(StockLedgerError):
    def __init__(self):
        super().__init__("Inventory item already exists for this product")


class BatchNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Batch not found")


class WantedItemNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Wanted item not found")


class CostTooLarge(StockLedgerError):
    """Quantity times unit cost overflows its NUMERIC(10, 2) column (#417)."""

    def __init__(self):
        super().__init__(
            "Quantity times unit cost is too large to store. "
            "Check both numbers."
        )


class NoAdjustmentNeeded(StockLedgerError):
    def __init__(self):
        super().__init__("No adjustment needed - quantity matches")


class CountDateInFuture(StockLedgerError):
    def __init__(self):
        super().__init__("The count date cannot be in the future.")


class CountedItemsNotFound(StockLedgerError):
    """A stock count names stock items that do not exist."""


class CountedItemsInactive(StockLedgerError):
    """A stock count names stock items that are no longer active."""


class WantedItemNamesNothing(StockLedgerError):
    """An update would leave a wanted item with no name, product or stock item."""

    def __init__(self):
        super().__init__(WANTED_ITEM_EMPTY_MESSAGE)


class WantedItemStateConflict(StockLedgerError):
    """An order step that the shopping-list item's status does not allow (#561).

    A 409: the request is well formed, but the item has already moved past
    the step -- most often a second receive of an item that is received.
    """


class WantedItemNotStorable(StockLedgerError):
    """A shopping-list row its own response could not carry (#591).

    ``POST /wanted/from-product`` used to commit the row and only then fail
    to answer it, so the client saw a 500 and a retry added it twice. The row
    is now checked against the response first and not written if it fails.
    """

    def __init__(self, error: ValidationError):
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or 'item'}: {e['msg']}"
            for e in error.errors()
        )
        super().__init__(f"The shopping-list item cannot be stored: {problems}")


class WantedItemNeedsStock(StockLedgerError):
    """Receive without stock on a row of goods (#701.2): 422."""

    def __init__(self):
        super().__init__(
            "Only a shipping, fee, discount or refund line is received without "
            "stock. Goods are received with Receive, which records them on the "
            "stock ledger."
        )


class StockItemUndetermined(StockLedgerError):
    """Receiving an order found no stock item and was not allowed to make one."""

    def __init__(self):
        super().__init__(
            "Could not determine or create stock item. Provide stock_item_id or enable create_stock_item."
        )


# =============================================================================
# Helper Functions
# =============================================================================

# ``stock_transactions.total_cost`` and ``wanted_items.estimated_cost`` are both
# NUMERIC(10, 2).
_COST_LIMIT = numeric_column_bound(10, 2).le


# A supplier product's category is free text ("malt", "Hops", "adjunct", ...);
# a stock item's or a shopping-list row's is one of ``ItemCategory``. Anything
# not recognised is "other" rather than a value the response refuses (#591).
_PRODUCT_CATEGORY_TO_ITEM = {
    **dict.fromkeys(
        ("fermentable", "fermentables", "malt", "malts", "grain", "grains",
         "adjunct", "adjuncts", "sugar", "sugars", "extract", "extracts"),
        "fermentable",
    ),
    **dict.fromkeys(("hop", "hops"), "hop"),
    **dict.fromkeys(("yeast", "yeasts"), "yeast"),
    **dict.fromkeys(("misc", "miscs"), "misc"),
    "equipment": "equipment",
    **dict.fromkeys(("consumable", "consumables"), "consumable"),
}


def item_category_for_product(category: Optional[str]) -> str:
    """The ``ItemCategory`` for a supplier product's category text."""
    key = (category or "").strip().lower()
    return _PRODUCT_CATEGORY_TO_ITEM.get(key, "other")


# A stock item's categories: a shopping-list row may also be an order's
# shipping, fee, discount, refund or packaging line (#688), which a stock
# item made from it cannot be.
_STOCK_CATEGORIES = frozenset(
    {"fermentable", "hop", "yeast", "misc", "equipment", "consumable", "other"}
)


def _stock_category(category: Optional[str]) -> Optional[str]:
    """``category`` when a stock item can have it, "other" when it cannot."""
    if category is None:
        return None
    return category if category in _STOCK_CATEGORIES else "other"


def _storable_cost(cost: float) -> float:
    """``cost`` unchanged, or a 422 when its column cannot hold it (#417).

    The schemas bound every cost a client sends, but these two columns are also
    filled with a product (quantity x unit cost) that no schema ever sees:
    a quantity and a unit cost that each fit can still multiply into a number
    PostgreSQL refuses with ``numeric field overflow``, which was a 500.
    """
    if not abs(cost) <= _COST_LIMIT:  # written this way round so NaN fails too
        raise CostTooLarge()
    return cost


def _money(value) -> Decimal:
    """A stored cost as a ``Decimal``; NULL counts as nothing (#316).

    The cost columns are NUMERIC, so SQLAlchemy hands them back as ``Decimal``
    already. The rollups below used to convert each one to ``float`` before
    adding it up, which is where 0.1 + 0.2 became 0.30000000000000004 in a
    report. They add up the decimals now and turn only the finished total into
    a JSON number.
    """
    if value is None:
        return Decimal(0)
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _share(part: Decimal, whole: Decimal) -> float:
    """``part`` as a percentage of ``whole``; 0 when there is nothing to share."""
    return float(part / whole * 100) if whole > 0 else 0


# The purchases an average cost is taken over: the priced ones. A purchase
# with no unit cost says nothing about price; one at 0 (a gift, a free
# sample) does, and is counted (#561).
_PRICED_PURCHASE = sa.and_(
    StockTransaction.transaction_type == 'purchase',
    StockTransaction.unit_cost.isnot(None),
)

# ``stock_transactions.unit_cost`` is NUMERIC(14, 8) since 0089_column_types
# (#607). At the four places it had, a sack's cost per gram (38.90 over
# 25 000 g, 0.001556) averaged out at 0.0016 and the sack was valued at 40.00.
_UNIT_COST_PLACES = Decimal("0.00000001")


def _weighted_cost(cost_sum, quantity) -> Optional[Decimal]:
    """The quantity-weighted average unit cost, or ``None`` with nothing priced.

    ``sum(unit_cost x quantity) / sum(quantity)`` over the priced purchases.
    This was a plain ``AVG(unit_cost)``, so 25 kg at 1.00 and a 1 kg top-up
    at 5.00 averaged 3.00 and the dashboard valued the 26 kg at 78.00 instead
    of 30.00 (#561). The division is done here rather than in SQL so SQLite
    (the tests) and PostgreSQL give the same answer, and is rounded to the
    eight places the column stores.
    """
    if cost_sum is None or not quantity:
        return None
    average = _money(cost_sum) / _money(quantity)
    return average.quantize(_UNIT_COST_PLACES)


def get_stock_balance(
    db: Session, stock_item_id: int, today: Optional[date] = None
) -> dict:
    """Calculate current balance for an inventory item from transactions.

    ``nearest_expiry`` is the first expiry on or after the brewer's ``today``
    (``brewer_day``, #628): the server's day is UTC, which in the evening west
    of Greenwich is already tomorrow, so a lot that expires today was dropped
    as gone off -- and just after local midnight east of UTC a lot that expired
    yesterday was still the nearest.
    """
    result = db.query(
        func.sum(StockTransaction.quantity).label('total_quantity'),
        func.sum(StockTransaction.unit_cost * StockTransaction.quantity).filter(
            _PRICED_PURCHASE
        ).label('cost_sum'),
        func.sum(StockTransaction.quantity).filter(
            _PRICED_PURCHASE
        ).label('cost_quantity'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'purchase'
        ).label('last_purchase'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'use'
        ).label('last_usage'),
        func.min(StockTransaction.expiry_date).filter(
            StockTransaction.expiry_date >= brewer_day(today)
        ).label('nearest_expiry'),
    ).filter(
        StockTransaction.stock_item_id == stock_item_id
    ).first()

    return {
        'current_stock': float(result.total_quantity or 0),
        'average_cost': _weighted_cost(result.cost_sum, result.cost_quantity),
        'last_purchase_date': result.last_purchase,
        'last_usage_date': result.last_usage,
        'nearest_expiry': result.nearest_expiry,
    }


_EMPTY_BALANCE = {
    'current_stock': 0.0,
    'average_cost': None,
    'last_purchase_date': None,
    'last_usage_date': None,
    'nearest_expiry': None,
}


def get_stock_balances(db: Session, stock_item_ids, today: Optional[date] = None) -> dict:
    """Compute balances for many items in ONE grouped query.

    The per-item get_stock_balance() run in a loop was the N+1 behind the slow
    inventory list + dashboard. This returns {stock_item_id: balance_dict} for
    all requested ids in a single round-trip; items with no transactions are
    simply absent (callers fall back to _EMPTY_BALANCE). ``today`` as for
    ``get_stock_balance``.
    """
    ids = list(stock_item_ids)
    if not ids:
        return {}
    rows = db.query(
        StockTransaction.stock_item_id.label('sid'),
        func.sum(StockTransaction.quantity).label('total_quantity'),
        func.sum(StockTransaction.unit_cost * StockTransaction.quantity).filter(
            _PRICED_PURCHASE
        ).label('cost_sum'),
        func.sum(StockTransaction.quantity).filter(
            _PRICED_PURCHASE
        ).label('cost_quantity'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'purchase'
        ).label('last_purchase'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'use'
        ).label('last_usage'),
        func.min(StockTransaction.expiry_date).filter(
            StockTransaction.expiry_date >= brewer_day(today)
        ).label('nearest_expiry'),
    ).filter(
        StockTransaction.stock_item_id.in_(ids)
    ).group_by(StockTransaction.stock_item_id).all()

    return {
        r.sid: {
            'current_stock': float(r.total_quantity or 0),
            'average_cost': _weighted_cost(r.cost_sum, r.cost_quantity),
            'last_purchase_date': r.last_purchase,
            'last_usage_date': r.last_usage,
            'nearest_expiry': r.nearest_expiry,
        }
        for r in rows
    }


def enrich_stock_item(
    db: Session, item: StockItem, balance: dict = None, today: Optional[date] = None
) -> dict:
    """Add computed fields to stock item.

    Pass a pre-computed ``balance`` (from get_stock_balances) to avoid a
    per-item query; otherwise it falls back to a single-item lookup, with
    ``today`` as for ``get_stock_balance``.
    """
    if balance is None:
        balance = get_stock_balance(db, item.id, today)

    data = {
        **item.__dict__,
        'current_stock': balance['current_stock'],
        'current_stock_unit': item.default_unit,
        'average_cost': balance['average_cost'],
        'nearest_expiry': balance['nearest_expiry'],
        'last_purchase_date': balance['last_purchase_date'],
        'last_usage_date': balance['last_usage_date'],
        'is_low_stock': (
            item.reorder_point is not None and
            balance['current_stock'] <= item.reorder_point
        ),
    }

    # Add product name if linked
    if item.product_id and item.product:
        data['product_name'] = item.product.name

    # Add supplier name if linked
    if item.preferred_supplier_id and item.preferred_supplier:
        data['supplier_name'] = item.preferred_supplier.name

    return data


# =============================================================================
# Stock Items CRUD
# =============================================================================

def list_stock_items(
    db: Session,
    category: Optional[str] = None,
    product_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock_only: bool = False,
    active_only: bool = True,
    limit: int = 100,
    offset: int = 0,
    today: Optional[date] = None,
) -> List[dict]:
    """List all stock items with current balances.

    ``today`` is the brewer's day, for the nearest expiry (``get_stock_balance``).
    """
    query = db.query(StockItem)

    if active_only:
        query = query.filter(StockItem.is_active.is_(True))

    if category:
        query = query.filter(StockItem.category == category)

    if product_id is not None:
        query = query.filter(StockItem.product_id == product_id)

    if search:
        # ``autoescape``: a ``%`` or ``_`` the user typed is that character,
        # not a wildcard, so "100%" no longer matches every name that has
        # "100" in it and "_" no longer matches everything (#561).
        query = query.filter(
            or_(
                StockItem.name.icontains(search, autoescape=True),
                StockItem.subcategory.icontains(search, autoescape=True),
            )
        )

    if low_stock_only:
        # The same rule as ``is_low_stock`` in enrich_stock_item, but in the
        # query, so it is applied BEFORE offset/limit. Filtering the page after
        # the database had cut it returned short pages and could never reach a
        # low-stock item that sat beyond the first ``limit`` rows (#312).
        balance = (
            sa.select(func.coalesce(func.sum(StockTransaction.quantity), 0))
            .where(StockTransaction.stock_item_id == StockItem.id)
            .correlate(StockItem)
            .scalar_subquery()
        )
        query = query.filter(
            StockItem.reorder_point.isnot(None),
            balance <= StockItem.reorder_point,
        )

    # ``id`` breaks ties between items of the same category and name, so two
    # pages can never both hold, or both miss, the same row.
    items = query.options(
        joinedload(StockItem.product),
        joinedload(StockItem.preferred_supplier),
    ).order_by(StockItem.category, StockItem.name, StockItem.id).offset(
        offset).limit(limit).all()

    # One grouped query for all balances instead of one per item (N+1).
    balances = get_stock_balances(db, [item.id for item in items], today)

    return [
        enrich_stock_item(db, item, balance=balances.get(item.id, _EMPTY_BALANCE))
        for item in items
    ]


def create_stock_item(db: Session, item) -> StockItem:
    """Create a new inventory item; ``item`` is a ``StockItemCreate``."""
    db_item = StockItem(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def get_stock_item(
    db: Session,
    item_id: int,
    include_transactions: bool = False,
    today: Optional[date] = None,
) -> dict:
    """Get a single inventory item with balance (``today``: the brewer's day)."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    result = enrich_stock_item(db, item, today=today)

    if include_transactions:
        transactions = db.query(StockTransaction).filter(
            StockTransaction.stock_item_id == item_id
        ).order_by(desc(StockTransaction.transaction_date)).limit(20).all()
        result['recent_transactions'] = transactions

    return result


def update_stock_item(db: Session, item_id: int, item_update) -> StockItem:
    """Update an inventory item; ``item_update`` is a ``StockItemUpdate``."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    update_data = item_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(item, key, value)

    db.commit()
    db.refresh(item)
    return item


def delete_stock_item(db: Session, item_id: int) -> None:
    """Delete an inventory item (and all its transactions)."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    db.delete(item)
    db.commit()


def create_stock_item_from_product(db: Session, product_id: int) -> StockItem:
    """Create an inventory item from a product catalog entry."""
    product = db.query(SupplierProduct).filter(
        SupplierProduct.id == product_id).first()
    if not product:
        raise ProductNotFound()

    # Check if inventory item already exists for this product
    existing = db.query(StockItem).filter(
        StockItem.product_id == product_id).first()
    if existing:
        raise StockItemExistsForProduct()

    # Determine category from product
    category = item_category_for_product(product.category)

    # Determine default unit
    default_unit = "g"
    if category in ["fermentable"]:
        default_unit = "kg"
    elif category == "yeast":
        default_unit = "pkg"

    db_item = StockItem(
        product_id=product_id,
        library_fermentable_id=product.library_fermentable_id,
        library_hop_id=product.library_hop_id,
        library_yeast_id=product.library_yeast_id,
        name=product.name,
        category=category,
        default_unit=default_unit,
        preferred_supplier_id=product.supplier_id,
    )

    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


# =============================================================================
# Inventory Transactions
# =============================================================================

def list_transactions(
    db: Session,
    stock_item_id: Optional[int] = None,
    transaction_type: Optional[str] = None,
    batch_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[dict]:
    """List inventory transactions with filters."""
    query = db.query(StockTransaction)

    if stock_item_id:
        query = query.filter(StockTransaction.stock_item_id == stock_item_id)

    if transaction_type:
        query = query.filter(
            StockTransaction.transaction_type == transaction_type)

    if batch_id:
        query = query.filter(StockTransaction.batch_id == batch_id)

    if from_date:
        query = query.filter(StockTransaction.transaction_date >= from_date)

    if to_date:
        query = query.filter(StockTransaction.transaction_date <= to_date)

    transactions = query.order_by(
        desc(StockTransaction.transaction_date)).offset(offset).limit(limit).all()

    # Enrich with item names
    result = []
    for trans in transactions:
        data = trans.__dict__.copy()
        if trans.stock_item:
            data['stock_item_name'] = trans.stock_item.name
        if trans.batch:
            # Batches defines `batch_name`, not `name` — `trans.batch.name`
            # raised AttributeError and 500'd the whole list as soon as any
            # batch-linked ('use') transaction existed. See #320.
            data["batch_name"] = trans.batch.batch_name
        result.append(data)

    return result


def create_transaction(db: Session, transaction) -> StockTransaction:
    """Create a generic inventory transaction; ``transaction`` is a ``StockTransactionCreate``."""
    # Verify stock item exists
    item = db.query(StockItem).filter(
        StockItem.id == transaction.stock_item_id).first()
    if not item:
        raise StockItemNotFound()

    # Calculate total cost if unit cost provided. ``is None``, not falsiness:
    # an explicit total of 0 is a total, and a unit cost of 0 gives one (#561).
    data = transaction.model_dump()
    if data.get('unit_cost') is not None and data.get('total_cost') is None:
        data['total_cost'] = _storable_cost(
            abs(data['quantity']) * float(data['unit_cost'])
        )

    if not data.get('transaction_date'):
        data['transaction_date'] = utc_now()

    db_trans = StockTransaction(**data)
    db.add(db_trans)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_purchase(db: Session, purchase) -> StockTransaction:
    """Record a purchase (inventory in); ``purchase`` is a ``PurchaseTransaction``."""
    item = db.query(StockItem).filter(
        StockItem.id == purchase.stock_item_id).first()
    if not item:
        raise StockItemNotFound()

    # Get supplier name if ID provided
    supplier_name = purchase.supplier_name
    if purchase.supplier_id and not supplier_name:
        supplier = db.query(ScrapingSupplier).filter(
            ScrapingSupplier.id == purchase.supplier_id).first()
        if supplier:
            supplier_name = supplier.name

    total_cost = _storable_cost(abs(purchase.quantity) * float(purchase.unit_cost))

    db_trans = StockTransaction(
        stock_item_id=purchase.stock_item_id,
        transaction_type="purchase",
        quantity=abs(purchase.quantity),  # Always positive for purchases
        unit=purchase.unit,
        unit_cost=purchase.unit_cost,
        total_cost=total_cost,
        currency=purchase.currency,
        supplier_id=purchase.supplier_id,
        supplier_name=supplier_name,
        lot_number=purchase.lot_number,
        expiry_date=purchase.expiry_date,
        manufacture_date=purchase.manufacture_date,
        order_id=purchase.order_id,
        order_reference=purchase.order_reference,
        transaction_date=purchase.transaction_date or utc_now(),
        notes=purchase.notes,
    )

    db.add(db_trans)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_usage(db: Session, usage) -> StockTransaction:
    """Record usage, in a batch or not (inventory out); ``usage`` is a ``UsageTransaction``."""
    item = db.query(StockItem).filter(
        StockItem.id == usage.stock_item_id).first()
    if not item:
        raise StockItemNotFound()

    # Verify the batch exists, when the use names one (#538: it is optional).
    if usage.batch_id is not None:
        batch = db.query(Batches).filter(Batches.id == usage.batch_id).first()
        if not batch:
            raise BatchNotFound()

    db_trans = StockTransaction(
        stock_item_id=usage.stock_item_id,
        transaction_type="use",
        quantity=-abs(usage.quantity),  # Negative for usage
        unit=usage.unit,
        batch_id=usage.batch_id,
        lot_number=usage.lot_number,
        transaction_date=utc_now(),
        notes=usage.notes,
    )

    db.add(db_trans)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_adjustment(db: Session, adjustment) -> StockTransaction:
    """Record an inventory adjustment (count correction); ``adjustment`` is an ``AdjustmentTransaction``."""
    item = db.query(StockItem).filter(
        StockItem.id == adjustment.stock_item_id).first()
    if not item:
        raise StockItemNotFound()

    # Get current balance
    balance = get_stock_balance(db, adjustment.stock_item_id)
    current = balance['current_stock']

    # Calculate delta, rounded as the stock count rounds it: the balance is a
    # float sum, so "no change" can come out as 1e-16 and was written as a
    # transaction (#561).
    delta = round(adjustment.new_quantity - current, _COUNT_DECIMALS)

    if delta == 0:
        raise NoAdjustmentNeeded()

    transaction_type = "adjust_up" if delta > 0 else "adjust_down"

    db_trans = StockTransaction(
        stock_item_id=adjustment.stock_item_id,
        transaction_type=transaction_type,
        quantity=delta,
        unit=adjustment.unit,
        location=adjustment.location,
        transaction_date=utc_now(),
        notes=(
            f"Adjustment: {adjustment.reason}. Previous: {current}, "
            f"New: {adjustment.new_quantity}. {adjustment.notes or ''}"
        ),
    )

    db.add(db_trans)
    db.commit()
    db.refresh(db_trans)
    return db_trans


# =============================================================================
# Stock count (stock-take)
# =============================================================================

# Quantities are floats summed by the database, so "2.2 - 1.2" is not exactly 1.
# A difference is taken to this many decimals: far finer than anything weighed
# at a shelf (a milligram of a kilogram item), far coarser than float noise.
_COUNT_DECIMALS = 6


def _count_number(value: float) -> str:
    """A quantity as a person writes it: 12.0 -> "12", 1.2000000002 -> "1.2"."""
    text = f"{round(value, _COUNT_DECIMALS):.{_COUNT_DECIMALS}f}"
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def stock_count_moment(requested: Optional[date]) -> Tuple[date, datetime]:
    """The day a count is dated and the timestamp its adjustments get.

    ``count_date`` is the day the shelves were counted and dates the
    adjustments; the difference is always against the present balance, so a
    count dated in the past still leaves today's balance equal to the count.
    Raises ``CountDateInFuture`` before anything is read or written.
    """
    today = date.today()
    count_date = requested or today
    # One day of slack: a browser east of the server is already in tomorrow
    # for the first hours after its midnight.
    if count_date > today + timedelta(days=1):
        raise CountDateInFuture()
    now = utc_now()
    counted_at = (
        now if count_date >= today else datetime.combine(count_date, now.timetz())
    )
    return count_date, counted_at


def stage_stock_count(
    db: Session, count, count_date: date, counted_at: datetime, user
) -> List[dict]:
    """Add one adjustment per counted item that differs from the ledger; flush.

    For every counted item the counted quantity is compared with what the
    ledger holds **now** -- not with a figure the client sends -- and one
    ``adjust_up`` or ``adjust_down`` transaction is written for the difference.
    An item whose count matches the ledger gets no transaction. Items that are
    not in the request are not touched.

    ``count`` is a ``StockCountRequest``; ``count_date`` and ``counted_at``
    come from ``stock_count_moment``; ``user`` is the signed-in account (or
    ``None``) the transactions are credited to. Raises ``CountedItemsNotFound``
    or ``CountedItemsInactive`` before adding anything.

    No commit: the caller owns the transaction, and rolls the whole count back
    on any failure, so a count is saved all or nothing.
    """
    note = (count.note or "").strip()
    ids = [line.stock_item_id for line in count.items]

    # Locked in id order for the length of the transaction, so two saves of
    # the same count (a double tap, a retry) run one after the other and
    # the second finds nothing left to adjust.
    items = {
        item.id: item
        for item in db.query(StockItem)
        .filter(StockItem.id.in_(ids))
        .order_by(StockItem.id)
        .with_for_update()
        .all()
    }

    missing = [str(item_id) for item_id in ids if item_id not in items]
    if missing:
        raise CountedItemsNotFound(
            f"Stock item not found: id {', '.join(missing)}. "
            "Nothing was saved."
        )
    inactive = [
        items[item_id].name for item_id in ids if not items[item_id].is_active
    ]
    if inactive:
        raise CountedItemsInactive(
            "Inactive stock items cannot be counted: "
            f"{', '.join(inactive)}. Nothing was saved."
        )

    balances = get_stock_balances(db, ids)
    lines = []
    for line in count.items:
        item = items[line.stock_item_id]
        previous = balances.get(item.id, _EMPTY_BALANCE)['current_stock']
        difference = round(line.counted_quantity - previous, _COUNT_DECIMALS)
        transaction = None
        if difference != 0:
            unit = item.default_unit
            notes = (
                f"Stock count {count_date.isoformat()}: counted "
                f"{_count_number(line.counted_quantity)} {unit}, ledger said "
                f"{_count_number(previous)} {unit}"
            )
            transaction = StockTransaction(
                stock_item_id=item.id,
                transaction_type="adjust_up" if difference > 0 else "adjust_down",
                quantity=difference,
                unit=unit,
                transaction_date=counted_at,
                notes=f"{notes}. {note}" if note else notes,
                created_by=getattr(user, "username", None) or "stock_count",
            )
            db.add(transaction)
        lines.append(
            (item, previous, line.counted_quantity, difference, transaction)
        )

    db.flush()  # every transaction has its id before anything is committed
    return [
        {
            "stock_item_id": item.id,
            "name": item.name,
            "unit": item.default_unit,
            "previous_quantity": round(previous, _COUNT_DECIMALS),
            "counted_quantity": counted,
            "difference": difference + 0.0,  # -0.0 -> 0.0
            "transaction_type": (
                transaction.transaction_type if transaction else None
            ),
            "transaction_id": transaction.id if transaction else None,
        }
        for item, previous, counted, difference, transaction in lines
    ]


def stock_count_summary(count_date: date, results: List[dict]) -> dict:
    """The ``StockCountResponse`` body for a saved count."""
    adjusted = sum(1 for result in results if result["transaction_id"] is not None)
    return {
        "count_date": count_date,
        "counted": len(results),
        "adjusted": adjusted,
        "unchanged": len(results) - adjusted,
        "items": results,
    }


# =============================================================================
# Shopping List (Wanted Items)
# =============================================================================

def wanted_items_query(
    db: Session,
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
) -> Query:
    """The shopping list, filtered and in priority order, ready to paginate."""
    query = db.query(WantedItem)

    if status:
        query = query.filter(WantedItem.status == status)
    else:
        # Default: exclude received/cancelled
        query = query.filter(WantedItem.status.in_(
            ['wanted', 'ordered', 'shipped']))

    if category:
        query = query.filter(WantedItem.category == category)

    if priority:
        query = query.filter(WantedItem.priority == priority)

    return query.order_by(
        # Priority order: urgent, high, normal, low
        sa.case(
            (WantedItem.priority == 'urgent', 1),
            (WantedItem.priority == 'high', 2),
            (WantedItem.priority == 'normal', 3),
            (WantedItem.priority == 'low', 4),
            else_=5
        ),
        WantedItem.created_at
    )


def _rows_on_stock_ledger(items) -> set:
    """The ids of ``items`` that a stock transaction references (#701.3)."""
    ids = [item.id for item in items if item.id is not None]
    session = object_session(items[0]) if items else None
    if not ids or session is None:
        return set()
    return {
        order_id
        for (order_id,) in session.query(StockTransaction.order_id)
        .filter(StockTransaction.order_id.in_(ids))
        .distinct()
    }


def _as_float(value) -> Optional[float]:
    return float(value) if value is not None else None


def linked_product_summary(product: SupplierProduct) -> dict:
    """What a shopping-list row shows of its product (#722.1): its name and
    category, its price in its own currency and per pack, and its pictures."""
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "supplier_id": product.supplier_id,
        "price": _as_float(product.price),
        "currency": product.currency or "EUR",
        "package_size": product.package_size,
        "package_unit": product.package_unit,
        "package_size_value": _as_float(product.package_size_value),
        "price_per_unit": _as_float(product.price_per_unit),
        "image_url": product.image_url,
        "image_local_path": product.image_local_path,
    }


def enrich_wanted_items(items) -> List[dict]:
    """Each wanted item as a dict with the names of what it links to."""
    items = list(items)
    on_ledger = _rows_on_stock_ledger(items)
    # Enrich with names
    result = []
    for item in items:
        data = item.__dict__.copy()
        data['on_stock_ledger'] = item.id in on_ledger
        if item.product:
            data['product_name'] = item.product.name
            # What the shopping list, the orders and the item page show of
            # the product (#722.1): they used to look it up in the first
            # 1000 products of the catalogue, which misses most of a full
            # scrape.
            data['linked_product'] = linked_product_summary(item.product)
            # A row with no category of its own reads as its product's
            # (#719.10), not "Other". The stored value is left as it is.
            if not data.get('category'):
                data['category'] = item_category_for_product(item.product.category)
        if item.stock_item:
            data['stock_item_name'] = item.stock_item.name
        if item.ordered_from_supplier:
            data['supplier_name'] = item.ordered_from_supplier.name
        if item.recipe:
            data['recipe_name'] = item.recipe.name
        # Fall back to the linked product's current price when no estimate was
        # captured at creation (e.g. items imported/restored before pricing was
        # available), without mutating the stored value. The price is for one
        # pack, so the quantity is put in packs first (#581): 100 g of a 100 g
        # pack is one pack price, not a hundred of them. No estimate when the
        # units cannot be matched up.
        if data.get('estimated_cost') is None and item.product is not None:
            data['estimated_cost'] = estimate_wanted_cost(
                item.product, item.quantity, item.unit
            )
        result.append(data)

    return result


def get_wanted_item(db: Session, item_id: int) -> dict:
    """One shopping-list row by id, enriched as the list enriches it (#607).

    In any status: the list leaves received and cancelled rows out by
    default, and the item page behind a row has to show it after it was
    received.
    """
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()
    return enrich_wanted_items([item])[0]


def wanted_item_answer(item: WantedItem) -> dict:
    """A row just written, in the shape ``GET /wanted/{id}`` gives it (#613).

    The write routes answered with the bare row, so ``product_name``,
    ``supplier_name`` and the other linked names were null and the item page
    had to read the row again to show them.
    """
    return enrich_wanted_items([item])[0]


def add_to_shopping_list(db: Session, item) -> WantedItem:
    """Add item to shopping list; ``item`` is a ``WantedItemCreate``.

    A row linked to a product and given no category takes the product's
    (#719.10).
    """
    db_item = WantedItem(**item.model_dump())
    if not db_item.category and db_item.product_id is not None:
        product = db.query(SupplierProduct).filter(
            SupplierProduct.id == db_item.product_id).first()
        if product is not None:
            db_item.category = item_category_for_product(product.category)
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def add_product_to_shopping_list(
    db: Session,
    product_id: int,
    quantity: float = 1,
    priority: str = "normal",
    reason: Optional[str] = None,
) -> WantedItem:
    """Add a product from catalog to shopping list."""
    product = db.query(SupplierProduct).filter(
        SupplierProduct.id == product_id).first()
    if not product:
        raise ProductNotFound()

    db_item = WantedItem(
        product_id=product_id,
        category=item_category_for_product(product.category),
        # ``quantity`` is a number of packs (Add to List asks how many) and
        # the price is a pack's, so the unit says packs (#589). It used to be
        # the pack's own unit, so one 100 g pack read "1 g".
        # ``modules/wanted_item_cost`` and the shopping list's line cost both
        # read "pkg" as a count of packs.
        quantity=quantity,
        unit="pkg",
        priority=priority,
        reason=reason,
        # Preselect the supplier for this wanted item so the shopping list can show
        # where we intend to order it from (even before the item is marked "ordered").
        ordered_from_supplier_id=product.supplier_id,
        # ``is not None``: a product priced at 0 is estimated at 0 (#561).
        estimated_cost=_storable_cost(float(product.price) * quantity)
        if product.price is not None else None,
    )

    db.add(db_item)
    db.flush()
    db.refresh(db_item)
    # Check the row against the response before committing it (#591): a row
    # the response cannot carry used to be stored and still answered with a
    # 500, so the client's retry stored it a second time.
    # The response reads an unknown word as its default, so the words are held
    # to the write schema.
    try:
        WantedItemBase.model_validate(
            {field: getattr(db_item, field) for field in ("category", "priority")}
        )
        WantedItemResponse.model_validate(db_item)
    except ValidationError as exc:
        db.rollback()
        raise WantedItemNotStorable(exc) from exc
    db.commit()
    db.refresh(db_item)
    return db_item


# What a row's estimate is worked out from (#613.4).
_ESTIMATE_INPUTS = ("quantity", "unit", "product_id")


def _same_cost(a, b) -> bool:
    """Two costs that are the same to the cent; ``None`` only equals ``None``."""
    if a is None or b is None:
        return a is None and b is None
    cent = Decimal("0.01")
    return Decimal(str(a)).quantize(cent) == Decimal(str(b)).quantize(cent)


def _shown_estimate(item: WantedItem):
    """The estimate the list shows for ``item``: its own, or the fallback."""
    if item.estimated_cost is not None or item.product is None:
        return item.estimated_cost
    return estimate_wanted_cost(item.product, item.quantity, item.unit)


def _recomputed_estimate(db: Session, item: WantedItem, update_data: dict):
    """The estimate ``update_data`` leaves ``item`` with, if it changes it.

    ``modules.wanted_item_cost``'s rule, worked out again when the update
    changes the quantity, the unit or the product (#613.4). Editing the
    quantity on the item page used to leave the stored estimate as it was:
    three packs still estimated at one pack's price.

    Returns ``(True, estimate)`` to store ``estimate`` -- ``None`` when the
    amount cannot be put in terms of the product's packs, which is what the
    list shows then too -- or ``(False, None)`` to leave it as the update
    has it, which is when:

    - nothing the estimate is worked out from changes;
    - the row has no product after the update: its estimate was typed in, and
      there is no price to work one out from;
    - the same request sets an estimate of its own. The item page sends the
      whole form, the estimate too, so one equal to the estimate the row was
      showing counts as not set.
    """
    changed = any(
        field in update_data and update_data[field] != getattr(item, field)
        for field in _ESTIMATE_INPUTS
    )
    if not changed:
        return False, None
    if "estimated_cost" in update_data and not _same_cost(
        update_data["estimated_cost"], _shown_estimate(item)
    ):
        return False, None
    product_id = update_data.get("product_id", item.product_id)
    if product_id is None:
        return False, None
    product = db.query(SupplierProduct).filter(SupplierProduct.id == product_id).first()
    if product is None:
        return False, None
    estimate = estimate_wanted_cost(
        product,
        update_data.get("quantity", item.quantity),
        update_data.get("unit", item.unit),
    )
    return True, None if estimate is None else _storable_cost(estimate)


def update_wanted_item(db: Session, item_id: int, item_update) -> WantedItem:
    """Update a shopping list item; ``item_update`` is a ``WantedItemUpdate``."""
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()

    update_data = item_update.model_dump(exclude_unset=True)
    # An explicit null status or priority is no change, not a row without one.
    for field in ("status", "priority"):
        if update_data.get(field, "") is None:
            del update_data[field]

    # The status first (#624.1): a refused one leaves every field as it was.
    _ensure_status_correction(item, update_data.get("status"))
    undone = _steps_taken_back(item, update_data.get("status"))

    # The rule POST applies (#319), on the row as this update would leave it:
    # clearing the name, the product and the stock item together used to store
    # a row that refers to nothing. Checked only when the update touches one of
    # the three, so an older row that is already empty can still have its
    # quantity or status changed -- and can be repaired by naming it.
    if any(field in update_data for field in WANTED_ITEM_NAMING_FIELDS):
        after = {
            field: update_data.get(field, getattr(item, field))
            for field in WANTED_ITEM_NAMING_FIELDS
        }
        if not wanted_item_names_something(**after):
            raise WantedItemNamesNothing()

    recompute, estimate = _recomputed_estimate(db, item, update_data)
    if recompute:
        update_data["estimated_cost"] = estimate

    # A new cost without VAT makes the invoice's amounts with VAT stale
    # (#688): the row's total with VAT is worked out from the new one.
    if "order_cost" in update_data and not _same_cost(
        update_data["order_cost"], item.order_cost
    ):
        update_data["order_cost_gross"] = None
        update_data["original_cost_gross"] = None

    for key, value in update_data.items():
        setattr(item, key, value)
    for stamp in undone:
        setattr(item, stamp, None)

    db.commit()
    db.refresh(item)
    return item


# What ``PUT /wanted/{id}`` may do with the status (#624.1). It used to set
# any status, so a received row could be put back to shipped and received a
# second time (twice the stock), or deleted. Forward is the order steps'
# job: they stamp the step's date, and Receive writes the purchase. The PUT
# corrects: back a step among the active statuses (the order page's Revert),
# cancel a row that is not received, and put a cancelled row back on the list.
# Nothing leaves "received". Sending the status a row already has is no
# change, so a client that sends its whole form is not refused.
_ACTIVE_STEPS = ("wanted", "ordered", "shipped")

STATUS_CORRECTIONS = {
    "wanted": frozenset({"cancelled"}),
    "ordered": frozenset({"wanted", "cancelled"}),
    "shipped": frozenset({"wanted", "ordered", "cancelled"}),
    "cancelled": frozenset({"wanted"}),
    "received": frozenset(),
}

# The route that takes a row forward to each status.
_STEP_ROUTE = {
    "ordered": "Mark as Ordered (POST /inventory/wanted/{id}/order)",
    "shipped": "Mark as Shipped (POST /inventory/wanted/{id}/ship)",
    "received": "Receive (POST /inventory/wanted/{id}/receive)",
}

# The date each active step stamps, cleared when the step is taken back.
_STEP_STAMP = {"ordered": "ordered_at", "shipped": "shipped_at"}


def _ensure_status_correction(item: WantedItem, status: Optional[str]) -> None:
    """Raise ``WantedItemStateConflict`` unless the PUT may set ``status``."""
    current = item.status or "wanted"
    if status is None or status == current:
        return
    if status in STATUS_CORRECTIONS.get(current, frozenset()):
        return
    if current == "received":
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        raise WantedItemStateConflict(
            f"This item was received{when} and its purchase is on the stock "
            f"ledger, so its status cannot be changed to {status}."
        )
    if current == "cancelled":
        raise WantedItemStateConflict(
            f"This item is cancelled. Put it back to wanted first; it cannot "
            f"be set to {status} directly."
        )
    raise WantedItemStateConflict(
        f"An item moves from {current} to {status} through "
        f"{_STEP_ROUTE[status]}, which records the step; the status alone "
        f"cannot be set forward."
    )


def _steps_taken_back(item: WantedItem, status: Optional[str]) -> List[str]:
    """The step dates a move back to ``status`` clears (#624.2).

    Reverting shipped to ordered left ``shipped_at`` set, so the item's
    history still said it had shipped. A cancelled row keeps its dates: it
    shows what had happened before it was cancelled.
    """
    current = item.status or "wanted"
    if status not in _ACTIVE_STEPS or status == current:
        return []
    target = _ACTIVE_STEPS.index(status)
    return [
        stamp
        for step, stamp in _STEP_STAMP.items()
        if _ACTIVE_STEPS.index(step) > target
    ]


# The order workflow (#561): wanted -> ordered -> shipped -> received, with
# ``cancelled`` set aside. Each step may be taken from the statuses before it
# -- an order can be marked shipped without having been marked ordered, and
# received straight from the list -- and "ordered" and "shipped" may be
# repeated to correct their details. Nothing goes backwards, and nothing
# leaves "received" or "cancelled" through these steps: a received item's
# purchase is already on the ledger. (``PUT /wanted/{id}`` corrects a status
# backwards, see ``STATUS_CORRECTIONS``.)
ORDER_STEP_FROM = {
    "ordered": frozenset({"wanted", "ordered"}),
    "shipped": frozenset({"wanted", "ordered", "shipped"}),
    "received": frozenset({"wanted", "ordered", "shipped"}),
}

_STEP_VERB = {
    "ordered": "marked as ordered",
    "shipped": "marked as shipped",
    "received": "received",
}


def _ensure_order_step(item: WantedItem, step: str) -> None:
    """Raise ``WantedItemStateConflict`` unless ``item`` may move to ``step``."""
    status = item.status or "wanted"
    if status in ORDER_STEP_FROM[step]:
        return
    verb = _STEP_VERB[step]
    if status == "received":
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        reason = (
            f"This item was already received{when} and its purchase is on the "
            f"stock ledger, so it cannot be {verb} again."
        )
    elif status == "cancelled":
        reason = f"This item is cancelled, so it cannot be {verb}."
    else:
        reason = f"This item is already {status}, so it cannot be {verb} now."
    raise WantedItemStateConflict(reason)


def mark_as_ordered(db: Session, item_id: int, order_info) -> WantedItem:
    """Mark shopping list item as ordered; ``order_info`` is a ``MarkAsOrdered``."""
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()
    _ensure_order_step(item, "ordered")

    # The install's VAT rate goes with a row leaving the list (2.1.1).
    stamp_install_rate(db, item, item.status)
    item.status = "ordered"
    item.ordered_at = utc_now()
    item.ordered_from_supplier_id = order_info.supplier_id
    item.order_reference = order_info.order_reference
    item.order_cost = order_info.order_cost
    if order_info.notes:
        item.notes = f"{item.notes or ''}\n[Ordered] {order_info.notes}".strip(
        )

    db.commit()
    db.refresh(item)
    return item


def mark_as_shipped(db: Session, item_id: int, ship_info) -> WantedItem:
    """Mark shopping list item as shipped; ``ship_info`` is a ``MarkAsShipped``."""
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()
    _ensure_order_step(item, "shipped")

    stamp_install_rate(db, item, item.status)
    item.status = "shipped"
    item.shipped_at = utc_now()
    item.tracking_number = ship_info.tracking_number
    item.expected_delivery = ship_info.expected_delivery
    if ship_info.notes:
        item.notes = f"{item.notes or ''}\n[Shipped] {ship_info.notes}".strip()

    db.commit()
    db.refresh(item)
    return item


def receive_order(db: Session, item_id: int, receive_info) -> dict:
    """
    Receive a shopping list item.
    Creates a stock item (if needed) and records a purchase transaction.

    ``receive_info`` is a ``ReceiveOrder``.

    Receiving is once only (#561). A second receive of a received item -- a
    double tap, a retry after a lost response -- used to write a second
    purchase and double the stock; it is now ``WantedItemStateConflict`` (409)
    and writes nothing. A refusal rather than a quiet success because the
    second request may carry a different quantity or price, and answering
    "received" to it would claim that was recorded when it was not. The row
    is locked first, so two receives racing each other run one after the
    other and the second sees "received".
    """
    wanted = (
        db.query(WantedItem)
        .filter(WantedItem.id == item_id)
        .with_for_update()
        .first()
    )
    if not wanted:
        raise WantedItemNotFound()
    _ensure_order_step(wanted, "received")

    # Find or create stock item
    stock_item = None

    if wanted.stock_item_id:
        stock_item = db.query(StockItem).filter(
            StockItem.id == wanted.stock_item_id).first()
    elif wanted.product_id and receive_info.create_stock_item:
        # Check if stock item exists for this product
        stock_item = db.query(StockItem).filter(
            StockItem.product_id == wanted.product_id).first()

        if not stock_item:
            # Create new stock item from product
            product = db.query(SupplierProduct).filter(
                SupplierProduct.id == wanted.product_id).first()
            if product:
                stock_item = StockItem(
                    product_id=wanted.product_id,
                    library_fermentable_id=product.library_fermentable_id,
                    library_hop_id=product.library_hop_id,
                    library_yeast_id=product.library_yeast_id,
                    name=receive_info.stock_item_name or product.name,
                    category=_stock_category(wanted.category)
                    or item_category_for_product(product.category),
                    default_unit=receive_info.unit,
                    storage_location=receive_info.storage_location,
                    preferred_supplier_id=wanted.ordered_from_supplier_id,
                )
                db.add(stock_item)
                db.flush()  # Get the ID
    elif receive_info.create_stock_item and wanted.custom_name:
        # Create stock item from custom name
        stock_item = StockItem(
            name=receive_info.stock_item_name or wanted.custom_name,
            category=_stock_category(wanted.category) or "other",
            default_unit=receive_info.unit,
            storage_location=receive_info.storage_location,
        )
        db.add(stock_item)
        db.flush()

    if not stock_item:
        raise StockItemUndetermined()

    # Get supplier name
    supplier_name = None
    if wanted.ordered_from_supplier_id:
        supplier = db.query(ScrapingSupplier).filter(
            ScrapingSupplier.id == wanted.ordered_from_supplier_id
        ).first()
        if supplier:
            supplier_name = supplier.name

    # Create purchase transaction
    total_cost = _storable_cost(
        abs(receive_info.received_quantity) * float(receive_info.unit_cost)
    )

    transaction = StockTransaction(
        stock_item_id=stock_item.id,
        transaction_type="purchase",
        quantity=abs(receive_info.received_quantity),
        unit=receive_info.unit,
        unit_cost=receive_info.unit_cost,
        total_cost=total_cost,
        currency="EUR",
        supplier_id=wanted.ordered_from_supplier_id,
        supplier_name=supplier_name,
        lot_number=receive_info.lot_number,
        expiry_date=receive_info.expiry_date,
        manufacture_date=receive_info.manufacture_date,
        order_id=wanted.id,
        order_reference=wanted.order_reference,
        transaction_date=utc_now(),
        notes=receive_info.notes,
    )
    db.add(transaction)

    # Update wanted item
    stamp_install_rate(db, wanted, wanted.status)
    wanted.status = "received"
    wanted.received_at = utc_now()
    wanted.received_quantity = receive_info.received_quantity
    # The stock item the purchase went to (#613.2), so the received row can
    # link to it. A row that named one already keeps it; otherwise it is the
    # one found for the product or the one made here.
    wanted.stock_item_id = stock_item.id
    # The unit of that quantity, which need not be the row's own: two packs
    # are received as 200 g (#607). ``unit`` stays what was ordered.
    wanted.received_unit = receive_info.unit

    db.commit()
    db.refresh(wanted)

    return {
        "message": "Order received successfully",
        "stock_item_id": stock_item.id,
        "transaction_id": transaction.id,
        "wanted_item_id": wanted.id,
        # The row as received, as ``GET /wanted/{id}`` gives it (#613.1), so
        # the item page need not read it again.
        "item": WantedItemResponse.model_validate(
            wanted_item_answer(wanted)
        ).model_dump(mode="json"),
    }


# The order lines that are not goods (#701.2): nothing of them goes into
# stock, so they are received without a stock item. Packaging is left out:
# bottles and crates are stock.
NON_STOCK_CATEGORIES = frozenset({"shipping", "fee", "discount", "refund"})


def receive_without_stock(db: Session, item_id: int) -> WantedItem:
    """Mark a shipping, fee, discount or refund line received (#701.2).

    Receive (``receive_order``) records a purchase on the stock ledger and
    so needs a stock item; for these lines it made one, filed under "other".
    Here the row only becomes received, with its own quantity and unit, as
    an imported order's rows are. ``WantedItemNeedsStock`` (422) for goods,
    ``WantedItemStateConflict`` (409) for a row already received or
    cancelled.
    """
    item = (
        db.query(WantedItem)
        .filter(WantedItem.id == item_id)
        .with_for_update()
        .first()
    )
    if not item:
        raise WantedItemNotFound()
    _ensure_order_step(item, "received")
    if item.category not in NON_STOCK_CATEGORIES:
        raise WantedItemNeedsStock()

    stamp_install_rate(db, item, item.status)
    item.status = "received"
    item.received_at = utc_now()
    item.received_quantity = item.quantity
    item.received_unit = item.unit
    db.commit()
    db.refresh(item)
    return item


def delete_wanted_item(db: Session, item_id: int) -> None:
    """Delete a shopping list item.

    Not one a stock transaction references (#613.6, #701.3):
    ``WantedItemStateConflict`` (409). Such a row is the record of a purchase
    on the stock ledger. Deleting it took it out of its order on the Orders
    page and out of the order's total, and left the purchase with its order
    link cleared: the stock stayed, only the record of where it came from
    went. Any other row can go, a received one included: an imported order's
    rows and a line received without stock have nothing on the ledger
    (until #701 every received row was refused).
    """
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()
    referenced = (
        db.query(StockTransaction.id)
        .filter(StockTransaction.order_id == item.id)
        .first()
    )
    if referenced is not None:
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        raise WantedItemStateConflict(
            f"This item was received{when} and its purchase is on the stock "
            "ledger, so it is kept as the record of that order and cannot be "
            "deleted."
        )

    db.delete(item)
    db.commit()


# =============================================================================
# Inventory Dashboard & Analytics
# =============================================================================

def inventory_dashboard(db: Session, today: Optional[date] = None) -> dict:
    """Get inventory dashboard with summary stats.

    "Expiring soon" is within 30 days of the brewer's ``today``
    (``brewer_day``, #628), not of the server's UTC day.
    """
    today = brewer_day(today)
    # Total items and value
    items = db.query(StockItem).options(
        joinedload(StockItem.product),
        joinedload(StockItem.preferred_supplier),
    ).filter(StockItem.is_active.is_(True)).all()

    # All balances in one grouped query, reused by both the value loop and the
    # category breakdown below (previously ~2N per-item balance queries).
    balances = get_stock_balances(db, [item.id for item in items], today)

    total_items = len(items)
    total_value = Decimal(0)
    low_stock_items = []
    expiring_soon_items = []

    thirty_days = today + timedelta(days=30)

    for item in items:
        enriched = enrich_stock_item(
            db, item, balance=balances.get(item.id, _EMPTY_BALANCE)
        )
        if enriched.get('average_cost') is not None:
            total_value += Decimal(str(enriched.get('current_stock') or 0)) * Decimal(
                str(enriched.get('average_cost') or 0)
            )

        if enriched.get('is_low_stock'):
            low_stock_items.append(enriched)

        nearest_expiry = enriched.get('nearest_expiry')
        if nearest_expiry and nearest_expiry <= thirty_days:
            expiring_soon_items.append(enriched)

    # Recent purchases
    recent_purchases = db.query(StockTransaction).options(
        joinedload(StockTransaction.stock_item),
        joinedload(StockTransaction.supplier),
    ).filter(
        StockTransaction.transaction_type == "purchase"
    ).order_by(desc(StockTransaction.transaction_date)).limit(10).all()
    recent_purchases_enriched = []
    for tx in recent_purchases:
        data = tx.__dict__.copy()
        if tx.stock_item:
            data['stock_item_name'] = tx.stock_item.name
        if tx.supplier and not data.get('supplier_name'):
            data['supplier_name'] = tx.supplier.name
        recent_purchases_enriched.append(data)

    # Category breakdown
    category_stats = {}
    for item in items:
        cat = item.category
        if cat not in category_stats:
            category_stats[cat] = {'count': 0, 'value': Decimal(0)}
        category_stats[cat]['count'] += 1
        balance = balances.get(item.id, _EMPTY_BALANCE)
        if balance['average_cost']:
            category_stats[cat]['value'] += Decimal(
                str(balance['current_stock'])) * Decimal(str(balance['average_cost']))

    return {
        "total_items": total_items,
        "total_value": float(total_value),
        "low_stock_count": len(low_stock_items),
        "expiring_soon_count": len(expiring_soon_items),
        "low_stock_items": low_stock_items[:5],
        "expiring_soon_items": expiring_soon_items[:5],
        "recent_purchases": recent_purchases_enriched,
        "category_breakdown": category_stats,
    }


def cost_analysis(
    db: Session,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> dict:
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
    if not from_date:
        from_date = date.today() - timedelta(days=365)
    if not to_date:
        to_date = date.today()

    period_start = datetime.combine(from_date, datetime.min.time())
    period_end = datetime.combine(to_date, datetime.max.time())

    # Total purchases in period
    purchases = db.query(StockTransaction).filter(
        StockTransaction.transaction_type == "purchase",
        StockTransaction.transaction_date >= period_start,
        StockTransaction.transaction_date <= period_end,
    ).all()

    total_purchases = sum((_money(p.total_cost) for p in purchases), Decimal(0))

    # Count batches in period
    batch_count = db.query(Batches).filter(
        Batches.created_at >= period_start,
        Batches.created_at <= period_end,
    ).count()

    # Cost by category
    category_costs = {}
    for p in purchases:
        if p.stock_item:
            cat = p.stock_item.category
            if cat not in category_costs:
                category_costs[cat] = {'cost': Decimal(0), 'count': 0}
            category_costs[cat]['cost'] += _money(p.total_cost)
            category_costs[cat]['count'] += 1

    by_category = [
        {
            "category": cat,
            "total_cost": float(data['cost']),
            "percentage": _share(data['cost'], total_purchases),
            "item_count": data['count'],
        }
        for cat, data in category_costs.items()
    ]

    # Cost by supplier
    supplier_costs = {}
    for p in purchases:
        supplier = p.supplier_name or "Unknown"
        if supplier not in supplier_costs:
            supplier_costs[supplier] = {'cost': Decimal(0), 'count': 0}
        supplier_costs[supplier]['cost'] += _money(p.total_cost)
        supplier_costs[supplier]['count'] += 1

    by_supplier = [
        {
            "supplier_name": supplier,
            "total_cost": float(data['cost']),
            "percentage": _share(data['cost'], total_purchases),
            "order_count": data['count'],
        }
        for supplier, data in supplier_costs.items()
    ]

    # Monthly trend
    monthly_costs = {}
    for p in purchases:
        month = p.transaction_date.strftime("%Y-%m")
        if month not in monthly_costs:
            monthly_costs[month] = Decimal(0)
        monthly_costs[month] += _money(p.total_cost)

    monthly_trend = [
        {"period": month, "cost": float(cost)}
        for month, cost in sorted(monthly_costs.items())
    ]

    return {
        "period_start": from_date,
        "period_end": to_date,
        "total_purchases": float(total_purchases),
        "total_batches": batch_count,
        "average_cost_per_batch": (
            float(total_purchases / batch_count) if batch_count > 0 else None
        ),
        "by_category": sorted(by_category, key=lambda x: x['total_cost'], reverse=True),
        "by_supplier": sorted(by_supplier, key=lambda x: x['total_cost'], reverse=True),
        "monthly_trend": monthly_trend,
    }


def item_cost_history(db: Session, item_id: int) -> dict:
    """Get cost history for a specific item."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    purchases = db.query(StockTransaction).filter(
        StockTransaction.stock_item_id == item_id,
        StockTransaction.transaction_type == "purchase",
    ).order_by(StockTransaction.transaction_date).all()

    history = []
    for p in purchases:
        history.append({
            "date": p.transaction_date,
            "quantity": p.quantity,
            "unit": p.unit,
            "unit_cost": float(p.unit_cost) if p.unit_cost is not None else None,
            "total_cost": float(p.total_cost) if p.total_cost is not None else None,
            "supplier": p.supplier_name,
        })

    # Calculate statistics over the priced purchases. A purchase at 0 is
    # priced -- it was dropped here as if it had no price (#561) -- and the
    # average is weighted by quantity, as the stock balance's is.
    priced = [p for p in purchases if p.unit_cost is not None]
    if priced:
        costs = [_money(p.unit_cost) for p in priced]
        average = _weighted_cost(
            sum((_money(p.unit_cost) * _money(p.quantity) for p in priced), Decimal(0)),
            sum((_money(p.quantity) for p in priced), Decimal(0)),
        )
        avg_cost = float(average) if average is not None else None
        min_cost = float(min(costs))
        max_cost = float(max(costs))
    else:
        avg_cost = min_cost = max_cost = None

    return {
        "item_id": item_id,
        "item_name": item.name,
        "purchase_count": len(purchases),
        "average_cost": avg_cost,
        "min_cost": min_cost,
        "max_cost": max_cost,
        "history": history,
    }
