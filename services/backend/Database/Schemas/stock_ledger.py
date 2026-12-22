# Database/Schemas/stock_ledger.py
"""
Pydantic schemas for Inventory Ledger models.
"""

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from pydantic_core import PydanticCustomError
import re
from typing import Annotated, ClassVar, FrozenSet, List, Literal, Optional, get_args
from datetime import datetime, date
from decimal import Decimal
from Database.Schemas.strict_input import (
    RequiredNonNegative,
    WriteModel,
    numeric_column_bound,
)


# =============================================================================
# Enums / Literals
# =============================================================================

TransactionType = Literal[
    "purchase", "use", "sample", "waste",
    "adjust_up", "adjust_down",
    "transfer_in", "transfer_out",
    "return", "gift_in", "gift_out"
]

# Which way each type moves stock. An item's balance is the plain SUM of its
# transaction quantities, so the sign IS the direction: a 'purchase' stored
# with a negative quantity quietly takes stock away (#319).
#
# 'return' is in neither set on purpose. The model's docstring counts it as
# stock coming in, its type comment says "Returned to supplier", which is stock
# going out, and the inventory page gives it neither a plus nor a minus. Until
# that is settled a return may carry either sign.
STOCK_IN_TYPES = frozenset({"purchase", "adjust_up", "transfer_in", "gift_in"})
STOCK_OUT_TYPES = frozenset(
    {"use", "sample", "waste", "adjust_down", "transfer_out", "gift_out"}
)

# Money, bounded by what its column can hold (#417). ``unit_cost`` is
# NUMERIC(14, 8) on stock_transactions since 0089_column_types (#607) -- eight
# decimals, the same six integer digits as before; every other cost here is
# NUMERIC(10, 2). ``test_numeric_column_bounds.py`` re-derives both from the
# models.
UnitCost = Annotated[Decimal, numeric_column_bound(14, 8)]
OptionalUnitCost = Annotated[Optional[Decimal], numeric_column_bound(14, 8)]
OptionalCost = Annotated[Optional[Decimal], numeric_column_bound(10, 2)]

ItemCategory = Literal[
    "fermentable", "hop", "yeast", "misc",
    "equipment", "consumable", "other"
]

# A shopping-list row is also a line of an order (#688): besides what goes
# into stock, an invoice has packaging, shipping, fees, discounts and refunds.
# Only a stock item is held to ``ItemCategory``.
OrderLineOnlyCategory = Literal["packaging", "shipping", "fee", "discount", "refund"]
WantedItemCategory = Literal[
    "fermentable", "hop", "yeast", "misc",
    "equipment", "consumable", "other",
    "packaging", "shipping", "fee", "discount", "refund",
]

WantedItemStatus = Literal[
    "wanted", "ordered", "shipped", "received", "cancelled"
]

Priority = Literal["low", "normal", "high", "urgent"]


# Characters an order reference cannot have (#699): its invoice files are at
# ``/inventory/orders/{ref}/attachments``, its page at ``/inventory/orders/{ref}``,
# and these do not survive a URL path. Each becomes '-', as the import does
# (``spending_service``): "2021/0042" is stored "2021-0042".
UNSAFE_ORDER_REFERENCE = re.compile(r"[/\\?#%]")


def safe_order_reference(reference: Optional[str]) -> Optional[str]:
    """``reference`` with each of ``/ \\ ? # %`` as '-'; ``None`` stays ``None``."""
    if reference is None:
        return None
    return UNSAFE_ORDER_REFERENCE.sub("-", reference)


# =============================================================================
# StockItem Schemas
# =============================================================================

class StockItemBase(WriteModel):
    name: str = Field(..., min_length=1, max_length=255)
    category: ItemCategory
    subcategory: Optional[str] = None
    default_unit: str = Field(default="g", max_length=20)

    # Links to catalog
    product_id: Optional[int] = None
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    library_misc_id: Optional[int] = None

    # Reorder settings
    reorder_point: Optional[float] = None
    reorder_quantity: Optional[float] = None
    preferred_supplier_id: Optional[int] = None

    # Storage
    storage_location: Optional[str] = None
    storage_notes: Optional[str] = None

    notes: Optional[str] = None
    is_active: bool = True


class StockItemCreate(StockItemBase):
    pass


class StockItemUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name", "category", "default_unit"})

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    category: Optional[ItemCategory] = None
    subcategory: Optional[str] = None
    default_unit: Optional[str] = Field(None, max_length=20)

    product_id: Optional[int] = None
    library_fermentable_id: Optional[int] = None
    library_hop_id: Optional[int] = None
    library_yeast_id: Optional[int] = None
    library_misc_id: Optional[int] = None

    reorder_point: Optional[float] = None
    reorder_quantity: Optional[float] = None
    preferred_supplier_id: Optional[int] = None

    storage_location: Optional[str] = None
    storage_notes: Optional[str] = None

    notes: Optional[str] = None
    is_active: Optional[bool] = None


class StockItemResponse(StockItemBase):
    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

    # Computed fields (populated by API)
    current_stock: Optional[float] = None
    current_stock_unit: Optional[str] = None
    total_value: Optional[Decimal] = None
    nearest_expiry: Optional[date] = None
    is_low_stock: Optional[bool] = None

    # Expanded relations (optional)
    product_name: Optional[str] = None
    supplier_name: Optional[str] = None


class StockItemWithBalance(StockItemResponse):
    """Inventory item with computed balance from transactions."""
    current_stock: float = 0
    average_cost: Optional[Decimal] = None
    last_purchase_date: Optional[datetime] = None
    last_usage_date: Optional[datetime] = None
    recent_transactions: Optional[List["StockTransactionResponse"]] = None


# =============================================================================
# StockTransaction Schemas
# =============================================================================

class StockTransactionBase(WriteModel):
    stock_item_id: int
    transaction_type: TransactionType
    quantity: float  # Positive = in, negative = out
    unit: str = Field(..., max_length=20)

    # Cost (mainly for purchases)
    unit_cost: OptionalUnitCost = None
    total_cost: OptionalCost = None
    currency: str = Field(default="EUR", max_length=3)

    # Context
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    batch_id: Optional[int] = None

    # Lot tracking
    lot_number: Optional[str] = None
    expiry_date: Optional[date] = None
    manufacture_date: Optional[date] = None

    # Order tracking
    order_id: Optional[int] = None
    order_reference: Optional[str] = None

    # Location
    location: Optional[str] = None

    # Metadata
    transaction_date: Optional[datetime] = None
    notes: Optional[str] = None


class StockTransactionCreate(StockTransactionBase):
    """Body of the generic ``POST /inventory/transactions``.

    The sign rule lives here and not on ``StockTransactionBase``, which the
    response schema also inherits: a row that is already stored has to stay
    readable whatever its sign.
    """

    @field_validator("quantity")
    @classmethod
    def _quantity_moves_stock_the_way_its_type_says(cls, value: float, info):
        if value == 0:
            raise PydanticCustomError(
                "quantity_zero",
                "Quantity cannot be 0: a transaction moves stock in or out.",
            )
        # Absent when transaction_type itself was refused; that error stands.
        kind = info.data.get("transaction_type")
        if kind in STOCK_IN_TYPES and value < 0:
            raise PydanticCustomError(
                "quantity_sign",
                "Quantity must be positive for a '{transaction_type}' "
                "transaction, which adds stock.",
                {"transaction_type": kind},
            )
        if kind in STOCK_OUT_TYPES and value > 0:
            raise PydanticCustomError(
                "quantity_sign",
                "Quantity must be negative for a '{transaction_type}' "
                "transaction, which removes stock.",
                {"transaction_type": kind},
            )
        return value


class PurchaseTransaction(WriteModel):
    """Simplified schema specifically for recording purchases.

    Every string is held to its ``stock_transactions`` column (#622): without
    a ``max_length`` a longer value passed validation and failed on
    PostgreSQL's INSERT as a 500. ``test_rounding_leftovers.py`` re-derives
    the limits from the model.
    """
    stock_item_id: int
    quantity: float
    unit: str = Field(..., max_length=20)
    unit_cost: UnitCost
    currency: str = Field(default="EUR", max_length=3)

    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = Field(None, max_length=255)

    lot_number: Optional[str] = Field(None, max_length=100)
    expiry_date: Optional[date] = None
    manufacture_date: Optional[date] = None

    order_id: Optional[int] = None
    order_reference: Optional[str] = Field(None, max_length=100)

    transaction_date: Optional[datetime] = None
    notes: Optional[str] = None


class UsageTransaction(WriteModel):
    """Simplified schema for recording usage in batches."""
    stock_item_id: int
    quantity: float  # Always positive, will be stored as negative
    unit: str = Field(..., max_length=20)
    # Optional, as the Record Usage dialog labels it (#538): a use that is not
    # for a batch (a sample, a starter) is stored without one.
    batch_id: Optional[int] = None

    lot_number: Optional[str] = Field(None, max_length=100)  # Which lot was used
    notes: Optional[str] = None


class AdjustmentTransaction(WriteModel):
    """Schema for inventory adjustments."""
    stock_item_id: int
    new_quantity: float  # The actual stock level (will calculate delta)
    unit: str = Field(..., max_length=20)
    reason: str

    location: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None


class StockTransactionResponse(StockTransactionBase):
    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: int
    created_at: datetime
    created_by: Optional[str] = None

    # Expanded relations
    stock_item_name: Optional[str] = None
    batch_name: Optional[str] = None


# =============================================================================
# Stock count (stock-take) Schemas
# =============================================================================

class StockCountLine(WriteModel):
    """One counted item: what is physically on the shelf, in the item's unit.

    Strict (#430): an undeclared key is a 422, not a silent drop. A client
    that sends ``previous_quantity`` or ``unit`` here believes the server will
    use it; it will not -- the ledger's own figure and the item's own unit are
    what the difference is taken against.
    """

    stock_item_id: int
    # Zero is a count ("none left"); below zero is not.
    counted_quantity: RequiredNonNegative


class StockCountRequest(WriteModel):
    """Body of ``POST /inventory/stock-count``: a whole count, saved at once."""

    items: List[StockCountLine] = Field(..., min_length=1, max_length=2000)
    # The day the shelves were counted. Left out, it is today.
    count_date: Optional[date] = None
    note: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def _each_item_once(self):
        seen = set()
        repeated = []
        for line in self.items:
            if line.stock_item_id in seen and line.stock_item_id not in repeated:
                repeated.append(line.stock_item_id)
            seen.add(line.stock_item_id)
        if repeated:
            raise PydanticCustomError(
                "stock_count_duplicate",
                "Each stock item can be counted only once per stock count. "
                "Listed more than once: stock item {ids}.",
                {"ids": ", ".join(str(i) for i in repeated)},
            )
        return self


class StockCountLineResult(BaseModel):
    """What the count did to one item."""

    stock_item_id: int
    name: str
    unit: str
    previous_quantity: float
    counted_quantity: float
    difference: float
    # Both ``None`` when the count matched the ledger: nothing was written.
    transaction_type: Optional[Literal["adjust_up", "adjust_down"]] = None
    transaction_id: Optional[int] = None


class StockCountResponse(BaseModel):
    count_date: date
    counted: int
    adjusted: int
    unchanged: int
    items: List[StockCountLineResult]


# =============================================================================
# WantedItem (Shopping List) Schemas
# =============================================================================

class WantedItemBase(WriteModel):
    # What to buy
    product_id: Optional[int] = None
    stock_item_id: Optional[int] = None
    custom_name: Optional[str] = Field(None, max_length=255)
    category: Optional[WantedItemCategory] = None

    # Quantity
    quantity: float = Field(default=1, gt=0)
    unit: Optional[str] = Field(None, max_length=20)

    # Priority & reason
    priority: Priority = "normal"
    reason: Optional[str] = Field(None, max_length=255)
    recipe_id: Optional[int] = None

    # Notes
    price_notes: Optional[str] = None
    estimated_cost: OptionalCost = None
    # Pre-selected supplier (can be set even while status is "wanted")
    ordered_from_supplier_id: Optional[int] = None
    notes: Optional[str] = None


# The three ways a shopping-list row says what to buy, and the sentence for a
# row that uses none of them. Shared by the create schema below and by
# ``PUT /inventory/wanted/{id}``, which has to apply the rule to the stored row
# as the update would leave it and so cannot do it in a schema.
WANTED_ITEM_NAMING_FIELDS = ("product_id", "stock_item_id", "custom_name")
WANTED_ITEM_EMPTY_MESSAGE = (
    "Say what to buy: give the item a name, or link it to a product or a "
    "stock item."
)


def wanted_item_names_something(
    product_id: Optional[int], stock_item_id: Optional[int], custom_name: Optional[str]
) -> bool:
    """Does a shopping-list row with these three values refer to anything?"""
    named = bool(custom_name and custom_name.strip())
    return product_id is not None or stock_item_id is not None or named


class WantedItemCreate(WantedItemBase):
    """Body of ``POST /inventory/wanted``.

    Each of the three ways of saying what to buy is optional on its own, so
    ``{}`` used to be stored as a shopping-list row that refers to nothing
    (#319). On the create schema only: the response inherits the same base.
    """

    @model_validator(mode="after")
    def _says_what_to_buy(self):
        if not wanted_item_names_something(
            self.product_id, self.stock_item_id, self.custom_name
        ):
            raise PydanticCustomError("wanted_item_empty", WANTED_ITEM_EMPTY_MESSAGE)
        return self


class WantedItemUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"quantity"})

    product_id: Optional[int] = None
    stock_item_id: Optional[int] = None
    custom_name: Optional[str] = Field(None, max_length=255)
    category: Optional[WantedItemCategory] = None

    quantity: Optional[float] = Field(None, gt=0)
    unit: Optional[str] = Field(None, max_length=20)

    priority: Optional[Priority] = None
    reason: Optional[str] = Field(None, max_length=255)
    recipe_id: Optional[int] = None

    price_notes: Optional[str] = None
    estimated_cost: OptionalCost = None
    notes: Optional[str] = None
    ordered_from_supplier_id: Optional[int] = None

    # Order-level fields (editable after ordering)
    order_reference: Optional[str] = Field(None, max_length=100)
    order_cost: OptionalCost = None
    tracking_number: Optional[str] = Field(None, max_length=255)
    expected_delivery: Optional[date] = None

    # Status updates
    status: Optional[WantedItemStatus] = None

    # Edit Order (#699): a '/' in the reference broke the order's attachments.
    @field_validator("order_reference")
    @classmethod
    def _safe_reference(cls, value: Optional[str]) -> Optional[str]:
        return safe_order_reference(value)


class MarkAsOrdered(WriteModel):
    """Schema for marking items as ordered."""
    supplier_id: int
    order_reference: Optional[str] = None
    order_cost: OptionalCost = None
    notes: Optional[str] = None

    @field_validator("order_reference")
    @classmethod
    def _safe_reference(cls, value: Optional[str]) -> Optional[str]:
        return safe_order_reference(value)


class OrderRename(WriteModel):
    """Body of ``POST /inventory/orders/rename`` (#715.2): the order is its
    reference and its supplier (#701); ``supplier_id`` must be given, null
    for the rows with no supplier."""

    reference: str = Field(..., min_length=1, max_length=100)
    supplier_id: Optional[int]
    new_reference: str = Field(..., min_length=1, max_length=100)

    @field_validator("new_reference")
    @classmethod
    def _safe_reference(cls, value: str) -> str:
        return safe_order_reference(value).strip()


class MarkAsShipped(WriteModel):
    """Schema for marking items as shipped."""
    tracking_number: Optional[str] = None
    expected_delivery: Optional[date] = None
    notes: Optional[str] = None


class ReceiveOrder(WriteModel):
    """Schema for receiving ordered items."""
    received_quantity: float
    # The purchase's unit, the stock item's ``default_unit`` when one is
    # made, and the row's ``received_unit``: VARCHAR(20) on all three.
    unit: str = Field(..., max_length=20)
    unit_cost: UnitCost

    lot_number: Optional[str] = Field(None, max_length=100)
    expiry_date: Optional[date] = None
    manufacture_date: Optional[date] = None

    storage_location: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None

    # If this is a new item (not already in stock_items)
    create_stock_item: bool = True
    stock_item_name: Optional[str] = Field(None, max_length=255)


class LinkedProduct(BaseModel):
    """The product a shopping-list row is linked to, as the row shows it
    (#722.1). Prices are numbers in the product's own ``currency``."""

    id: int
    name: Optional[str] = None
    category: Optional[str] = None
    supplier_id: Optional[int] = None
    price: Optional[float] = None
    currency: str = "EUR"
    package_size: Optional[str] = None
    package_unit: Optional[str] = None
    package_size_value: Optional[float] = None
    price_per_unit: Optional[float] = None
    image_url: Optional[str] = None
    image_local_path: Optional[str] = None


class WantedItemResponse(WantedItemBase):
    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: int
    status: WantedItemStatus

    # The three columns are plain VARCHARs, so a row written outside the API
    # (SQL, a restored backup, an older version) can hold a word that is not
    # in the list, or none. One such row used to make ``GET
    # /inventory/wanted`` a 500, and with it the whole shopping list and the
    # Orders page. It reads as the default here; the stored value is left as
    # it is, and the write schemas stay strict.
    @field_validator("priority", mode="before")
    @classmethod
    def _readable_priority(cls, value):
        return value if value in get_args(Priority) else "normal"

    @field_validator("category", mode="before")
    @classmethod
    def _readable_category(cls, value):
        return value if value is None or value in get_args(WantedItemCategory) else "other"

    @field_validator("status", mode="before")
    @classmethod
    def _readable_status(cls, value):
        return value if value in get_args(WantedItemStatus) else "wanted"

    # Order tracking
    ordered_at: Optional[datetime] = None
    order_reference: Optional[str] = None
    # EUR without VAT, as always; see the model for the other three (#688).
    order_cost: Optional[Decimal] = None
    # NULL is the old flat 20 %.
    vat_rate: Optional[Decimal] = None
    # EUR with VAT as invoiced; NULL is ``order_cost * (1 + vat_rate)``.
    order_cost_gross: Optional[Decimal] = None
    currency: str = "EUR"
    # With VAT, in ``currency``; NULL when that is EUR.
    original_cost_gross: Optional[Decimal] = None

    # Shipping
    shipped_at: Optional[datetime] = None
    tracking_number: Optional[str] = None
    expected_delivery: Optional[date] = None

    # Received
    received_at: Optional[datetime] = None
    received_quantity: Optional[float] = None
    # The unit ``received_quantity`` is in; ``unit`` is what was ordered (#607).
    received_unit: Optional[str] = None

    # Metadata
    created_at: datetime
    updated_at: datetime

    # Expanded relations
    product_name: Optional[str] = None
    stock_item_name: Optional[str] = None
    supplier_name: Optional[str] = None
    recipe_name: Optional[str] = None
    # Not ``product``: that is the relationship on the model (#722.1).
    linked_product: Optional[LinkedProduct] = None

    # Does a stock transaction reference this row (#701.3)? Receive writes a
    # purchase; an imported order and a line received without stock do not.
    # Only such a row is kept from deletion.
    on_stock_ledger: bool = False


# =============================================================================
# Past orders from invoices (#688)
# =============================================================================

OrderLineCategory = Literal[
    "fermentable", "hop", "yeast", "misc", "equipment", "packaging",
    "shipping", "fee", "discount", "refund",
]

# An amount on an invoice, in the invoice's currency: what
# ``original_cost_gross`` (NUMERIC(14, 2)) can hold.
InvoiceAmount = Annotated[Decimal, numeric_column_bound(14, 2)]
OptionalInvoiceAmount = Annotated[Optional[Decimal], numeric_column_bound(14, 2)]


def _vat_fraction(value):
    """A VAT rate as a fraction: 0.2 stays 0.2, 20 (a percentage) is 0.2."""
    if value is None:
        return None
    rate = Decimal(str(value))
    return rate / 100 if rate > 1 else rate


class OrderImportLine(WriteModel):
    """One line of an invoice, as the invoice has it."""

    name: str = Field(..., min_length=1, max_length=255)
    # The English gloss of a Slovak/Hungarian name; stored in the row's notes.
    name_en: Optional[str] = Field(None, max_length=255)
    quantity: float = Field(default=1, gt=0, le=1_000_000)
    unit: Optional[str] = Field(None, max_length=20)
    unit_price: OptionalInvoiceAmount = None
    # The line's amount in the order's currency, with VAT when the order's
    # ``prices_include_vat`` is true and without it otherwise. A discount or
    # refund counts against the order whichever sign it is given.
    line_total: InvoiceAmount
    # The line's own rate when it differs from the order's (fraction or %).
    vat_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    category: OrderLineCategory

    @field_validator("vat_rate")
    @classmethod
    def _rate(cls, value):
        return _vat_fraction(value)


class OrderImport(WriteModel):
    """Body of ``POST /inventory/orders/import``: one past order (#688).

    The supplier is ``supplier_id`` when given; otherwise the one whose
    website domain or name matches ``supplier`` / ``supplier_website`` (case,
    spaces and accents ignored); otherwise a new one is made from them and
    ``country``.
    """

    supplier_id: Optional[int] = None
    supplier: Optional[str] = Field(None, max_length=255)
    supplier_website: Optional[str] = Field(None, max_length=500)
    country: Optional[str] = Field(None, min_length=2, max_length=3)

    order_ref: Optional[str] = Field(None, max_length=100)
    invoice_refs: List[str] = Field(default_factory=list)
    ordered_at: datetime | date
    delivered_at: Optional[datetime | date] = None

    currency: str = Field("EUR", min_length=3, max_length=3)
    # The order's VAT rate, a fraction (0.2) or a percentage (20): what a line
    # without a ``vat_rate`` of its own is charged. Leave it out when every
    # line says its rate (one invoice may charge 10 % and 20 %).
    vat_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    prices_include_vat: bool = True
    # What the invoice totals, with VAT, in ``currency``.
    total_gross: InvoiceAmount
    # The same in EUR (what was paid). Required unless the currency is EUR.
    total_eur: Annotated[Optional[Decimal], numeric_column_bound(10, 2)] = None
    status: Literal["received", "cancelled", "refunded"] = "received"
    # For a refunded order: what came back, with VAT, in ``currency``.
    refund_amount: OptionalInvoiceAmount = None
    # The refund's VAT rate; by default the order's, else the lines' average.
    refund_vat_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    notes: Optional[str] = None
    # How far the lines may be from ``total_gross`` (in ``currency``); by
    # default a cent per line, at least two.
    total_tolerance: Optional[Decimal] = Field(None, ge=0, le=1000)

    lines: List[OrderImportLine] = Field(..., min_length=1, max_length=500)

    @field_validator("vat_rate", "refund_vat_rate")
    @classmethod
    def _rate(cls, value):
        return _vat_fraction(value)

    @field_validator("currency", "country")
    @classmethod
    def _upper(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _consistent(self):
        if self.supplier_id is None and not (self.supplier and self.supplier.strip()):
            raise PydanticCustomError(
                "order_import_supplier", "Give the supplier: supplier_id or its name."
            )
        if not (self.order_ref and self.order_ref.strip()) and not self.invoice_refs:
            raise PydanticCustomError(
                "order_import_reference",
                "Give the order a reference: order_ref or an invoice ref.",
            )
        if self.currency != "EUR" and self.total_eur is None:
            raise PydanticCustomError(
                "order_import_total_eur",
                "An order not in EUR needs total_eur, what it cost in EUR.",
            )
        if self.status == "refunded" and not self.refund_amount:
            raise PydanticCustomError(
                "order_import_refund",
                "A refunded order needs refund_amount, what came back.",
            )
        if self.vat_rate is None and any(line.vat_rate is None for line in self.lines):
            raise PydanticCustomError(
                "order_import_vat_rate",
                "Give every line its vat_rate, or the order a vat_rate for "
                "the lines that have none.",
            )
        if self.status != "refunded" and self.refund_amount:
            raise PydanticCustomError(
                "order_import_refund",
                "refund_amount is only for an order whose status is refunded.",
            )
        return self


# =============================================================================
# Inventory Summary Schemas
# =============================================================================

class InventorySummary(BaseModel):
    """Summary of current inventory levels."""
    category: str
    item_count: int
    total_value: Decimal
    low_stock_count: int
    expiring_soon_count: int


class CategoryBreakdown(BaseModel):
    """Breakdown by category."""
    fermentables: InventorySummary
    hops: InventorySummary
    yeasts: InventorySummary
    miscs: InventorySummary
    equipment: Optional[InventorySummary] = None
    consumables: Optional[InventorySummary] = None


class InventoryDashboard(BaseModel):
    """Full inventory dashboard data."""
    total_items: int
    total_value: Decimal
    low_stock_items: List[StockItemWithBalance]
    expiring_soon_items: List[StockItemWithBalance]
    recent_purchases: List[StockTransactionResponse]
    category_breakdown: CategoryBreakdown


# =============================================================================
# Cost Analysis Schemas
# =============================================================================

class CostByPeriod(BaseModel):
    """Cost breakdown for a time period."""
    period_start: date
    period_end: date
    total_cost: Decimal
    item_count: int
    transaction_count: int


class CostByCategory(BaseModel):
    """Cost breakdown by category."""
    category: str
    total_cost: Decimal
    percentage: float
    item_count: int


class CostBySupplier(BaseModel):
    """Cost breakdown by supplier."""
    supplier_id: Optional[int]
    supplier_name: str
    total_cost: Decimal
    percentage: float
    order_count: int


class CostTrend(BaseModel):
    """Cost trend data point."""
    period: str  # e.g., "2024-01", "2024-Q1"
    cost: Decimal
    batch_count: int
    cost_per_batch: Optional[Decimal] = None


class CostAnalysisReport(BaseModel):
    """Full cost analysis report."""
    period_start: date
    period_end: date

    # Totals
    total_purchases: Decimal
    total_batches: int
    average_cost_per_batch: Optional[Decimal] = None

    # Breakdowns
    by_category: List[CostByCategory]
    by_supplier: List[CostBySupplier]

    # Trends
    monthly_trend: List[CostTrend]

    # Top items
    top_items_by_cost: List[dict]
    top_items_by_quantity: List[dict]


# Forward references
StockItemWithBalance.model_rebuild()
