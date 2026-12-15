# Database/Models/stock_ledger.py
"""
Inventory Ledger Models - Transaction-based inventory management

This module implements a ledger/transaction-based approach to inventory tracking.
Instead of storing a single "quantity on hand", we record every movement:
- Purchases (stock in)
- Usage in batches (stock out)
- Adjustments (corrections, waste, samples)
- Transfers (between locations)

Current stock = SUM of all transactions for that item

Benefits:
- Full audit trail
- Cost tracking over time (FIFO, average cost)
- Traceability (which batch used which lot)
- Accurate cost analysis
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Date,
    ForeignKey,
    Boolean,
    Text,
    Numeric,
    Index,
    CheckConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime


class StockItem(Base):
    """
    Master record for trackable items.
    Can be linked to a SupplierProduct or be a custom/generic item.

    This is the "thing" we're tracking stock for.
    """
    __tablename__ = "stock_items"

    id = Column(Integer, primary_key=True, index=True)

    # Link to product catalog (optional - for items from suppliers)
    product_id = Column(Integer, ForeignKey(
        "supplier_products.id", ondelete="SET NULL"), nullable=True, index=True)

    # Link to library specs (optional - for brewing calculations)
    library_fermentable_id = Column(Integer, ForeignKey(
        "library_fermentables.id", ondelete="SET NULL"), nullable=True)
    library_hop_id = Column(Integer, ForeignKey(
        "library_hops.id", ondelete="SET NULL"), nullable=True)
    library_yeast_id = Column(Integer, ForeignKey(
        "library_yeasts.id", ondelete="SET NULL"), nullable=True)
    library_misc_id = Column(Integer, ForeignKey(
        "library_miscs.id", ondelete="SET NULL"), nullable=True)

    # Item identification (for items not in catalog, or override name)
    name = Column(String(255), nullable=False, index=True)
    # fermentable, hop, yeast, misc, equipment, consumable
    category = Column(String(50), nullable=False, index=True)
    # grain, extract, pellet, leaf, sanitizer, etc.
    subcategory = Column(String(100), nullable=True)

    # Default unit for this item
    default_unit = Column(String(20), nullable=False,
                          default="g")  # g, kg, ml, L, piece

    # Reorder settings
    # Alert when stock falls below this
    reorder_point = Column(Float, nullable=True)
    # Suggested quantity to order
    reorder_quantity = Column(Float, nullable=True)
    preferred_supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="SET NULL"), nullable=True)

    # Storage
    # Freezer, Pantry, etc.
    storage_location = Column(String(100), nullable=True)
    storage_notes = Column(Text, nullable=True)

    # Status
    is_active = Column(Boolean, default=True)

    # Metadata
    notes = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    product = relationship("SupplierProduct", foreign_keys=[product_id])
    library_fermentable = relationship(
        "LibraryFermentable", foreign_keys=[library_fermentable_id])
    library_hop = relationship("LibraryHop", foreign_keys=[library_hop_id])
    library_yeast = relationship(
        "LibraryYeast", foreign_keys=[library_yeast_id])
    library_misc = relationship("LibraryMisc", foreign_keys=[library_misc_id])
    preferred_supplier = relationship(
        "ScrapingSupplier", foreign_keys=[preferred_supplier_id])
    transactions = relationship(
        "StockTransaction", back_populates="stock_item", cascade="all, delete-orphan")

    __table_args__ = (
        Index('ix_stock_items_category_name', 'category', 'name'),
    )


class StockTransaction(Base):
    """
    Individual stock movements - the ledger entries.

    Every change to stock is recorded as a transaction:
    - Positive quantity = stock in (purchase, return, adjustment up)
    - Negative quantity = stock out (use, waste, adjustment down, transfer out)

    Current stock = SUM(quantity) for each stock_item_id
    """
    __tablename__ = "stock_transactions"

    id = Column(Integer, primary_key=True, index=True)

    # What item
    stock_item_id = Column(Integer, ForeignKey(
        "stock_items.id", ondelete="CASCADE"), nullable=False, index=True)

    # Transaction type
    transaction_type = Column(String(30), nullable=False, index=True)
    # Types:
    # - purchase: Bought from supplier
    # - use: Used in batch
    # - sample: Taken as sample/test
    # - waste: Spoiled, expired, damaged
    # - adjust_up: Inventory correction (found more)
    # - adjust_down: Inventory correction (found less)
    # - transfer_in: Received from another location
    # - transfer_out: Sent to another location
    # - return: Returned to supplier
    # - gift_in: Received as gift
    # - gift_out: Given away

    # Quantity (positive = in, negative = out)
    quantity = Column(Float, nullable=False)
    unit = Column(String(20), nullable=False)

    # Cost tracking (for purchases)
    # Cost per unit, and the unit is a gram for hops and for a sack of malt
    # bought by weight: 38.90 over 25 000 g is 0.001556. NUMERIC(10, 4) until
    # 0089_column_types (#607) stored that as 0.0016 -- 40.00 the sack. Eight
    # decimals, and the six integer digits it has always had.
    unit_cost = Column(Numeric(14, 8), nullable=True)
    # Total cost of this transaction
    total_cost = Column(Numeric(10, 2), nullable=True)
    currency = Column(String(3), default="EUR")

    # Source/destination context
    supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="SET NULL"), nullable=True)
    # Denormalized for history
    supplier_name = Column(String(255), nullable=True)
    batch_id = Column(Integer, ForeignKey(
        "batches.id", ondelete="SET NULL"), nullable=True, index=True)

    # Lot tracking (for traceability)
    lot_number = Column(String(100), nullable=True, index=True)
    expiry_date = Column(Date, nullable=True)
    manufacture_date = Column(Date, nullable=True)

    # Order tracking (link to wanted_items when receiving orders)
    order_id = Column(Integer, ForeignKey(
        "wanted_items.id", ondelete="SET NULL"), nullable=True)
    # External order number
    order_reference = Column(String(100), nullable=True)

    # Location (for multi-location tracking)
    location = Column(String(100), nullable=True)

    # Metadata
    transaction_date = Column(UTCDateTime(), nullable=False,
                              server_default=func.now())
    notes = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    # Who or what wrote this ledger row, as free text (#446, #577). The writers:
    #   ``"brewfather_importer"``  the Brewfather import (opening stock, and
    #                              the uses of an imported batch);
    #   ``"consume_ingredients"``  ``POST /batches/{id}/consume-ingredients``
    #                              (``inventory_service.CONSUMPTION_CREATED_BY``);
    #   a username, or ``"stock_count"`` with nobody signed in -- a stock
    #                              count's adjustments;
    #   NULL                       every other row entered through the API
    #                              (purchase, use, adjustment, order receive).
    # A username here is a label, NOT an account: no FK, never joined to
    # ``user.id``; a renamed or deleted account leaves it as it was, which is
    # what a ledger wants. Stock has no owner by decision (#447). The account
    # a recipe, batch or profile belongs to is ``owner_id`` on those tables.
    created_by = Column(String(100), nullable=True)

    # Relationships
    stock_item = relationship("StockItem", back_populates="transactions")
    supplier = relationship("ScrapingSupplier", foreign_keys=[supplier_id])
    batch = relationship("Batches", foreign_keys=[batch_id])
    order = relationship("WantedItem", foreign_keys=[
                         order_id], back_populates="received_transactions")

    __table_args__ = (
        Index('ix_stock_transactions_item_date',
              'stock_item_id', 'transaction_date'),
        Index('ix_stock_transactions_type_date',
              'transaction_type', 'transaction_date'),
        Index('ix_stock_transactions_lot', 'stock_item_id', 'lot_number'),
        CheckConstraint(
            "transaction_type IN ('purchase', 'use', 'sample', 'waste', "
            "'adjust_up', 'adjust_down', 'transfer_in', 'transfer_out', "
            "'return', 'gift_in', 'gift_out')",
            name='ck_transaction_type'
        ),
    )


class WantedItem(Base):
    """
    Shopping list / wishlist items.

    Items the user wants to purchase. Can be:
    - A specific product from the catalog
    - A generic item (e.g., "need more Cascade hops")
    - A custom item not in catalog

    Workflow:
    1. Add to list (status: wanted)
    2. Mark as ordered (status: ordered, store order details)
    3. Mark as shipped (status: shipped)
    4. Receive order → Creates StockTransaction(type='purchase') → status: received
    """
    __tablename__ = "wanted_items"

    id = Column(Integer, primary_key=True, index=True)

    # What to buy - specific product
    product_id = Column(Integer, ForeignKey(
        "supplier_products.id", ondelete="SET NULL"), nullable=True, index=True)

    # OR link to existing stock item (to reorder)
    stock_item_id = Column(Integer, ForeignKey(
        "stock_items.id", ondelete="SET NULL"), nullable=True)

    # OR generic item description
    custom_name = Column(String(255), nullable=True)
    # fermentable, hop, yeast, misc, equipment, consumable, other; and for a
    # line of an order (#688) packaging, shipping, fee, discount or refund.
    category = Column(String(50), nullable=True)

    # Quantity
    quantity = Column(Float, nullable=False, default=1)
    unit = Column(String(20), nullable=True)

    # Priority
    # low, normal, high, urgent
    priority = Column(String(20), default="normal")

    # Why we want it (optional)
    # "For IPA recipe", "Running low", etc.
    reason = Column(String(255), nullable=True)
    recipe_id = Column(Integer, ForeignKey(
        "recipes.id", ondelete="SET NULL"), nullable=True)

    # Price comparison notes
    # "Cheapest at Example Homebrew Shop", comparison notes
    price_notes = Column(Text, nullable=True)
    estimated_cost = Column(Numeric(10, 2), nullable=True)

    # Status tracking
    # Index defined in __table_args__
    status = Column(String(20), default="wanted")
    # Status values:
    # - wanted: On the wishlist
    # - ordered: Order placed
    # - shipped: In transit
    # - received: Delivered and added to inventory
    # - cancelled: No longer needed

    # Order tracking (when ordered)
    ordered_at = Column(UTCDateTime(), nullable=True)
    ordered_from_supplier_id = Column(Integer, ForeignKey(
        "scraping_suppliers.id", ondelete="SET NULL"), nullable=True)
    # External order number
    order_reference = Column(String(100), nullable=True)
    order_cost = Column(Numeric(10, 2), nullable=True)  # What we actually paid

    # What the money in ``order_cost`` means (#688). ``order_cost`` is, as it
    # always was, the row's cost in EUR **without** VAT; the totals add it up.
    # - ``vat_rate``: the row's VAT rate as a fraction (0.2000 for 20 %).
    #   NULL is the 20 % every row had before 0091_order_vat_currency, so an
    #   old row's totals are what they were.
    # - ``order_cost_gross``: the row's cost in EUR **with** VAT as the invoice
    #   charged it. NULL means ``order_cost * (1 + vat_rate)``; it is stored
    #   when the invoice says so, so a total is the invoice's to the cent.
    # - ``currency``: the currency the shop charged in. EUR for every old row.
    # - ``original_cost_gross``: with VAT, in ``currency``, as the invoice
    #   charged it; NULL when the currency is EUR (``order_cost_gross`` is it).
    vat_rate = Column(Numeric(5, 4), nullable=True)
    order_cost_gross = Column(Numeric(10, 2), nullable=True)
    currency = Column(String(3), nullable=False, default="EUR",
                      server_default="EUR")
    original_cost_gross = Column(Numeric(14, 2), nullable=True)

    # Shipping tracking
    shipped_at = Column(UTCDateTime(), nullable=True)
    tracking_number = Column(String(100), nullable=True)
    expected_delivery = Column(Date, nullable=True)

    # Received tracking
    received_at = Column(UTCDateTime(), nullable=True)
    received_quantity = Column(Float, nullable=True)  # May differ from ordered
    # The unit ``received_quantity`` is in (#607): two packs received as
    # 200 g are 200 "g", not 200 of the row's own ``unit``. NULL on a row
    # that is not received, and on one received before 0089_column_types
    # whose purchase is no longer on the ledger.
    received_unit = Column(String(20), nullable=True)

    # Metadata
    notes = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), server_default=func.now(),
                        onupdate=func.now())

    # Relationships
    product = relationship("SupplierProduct", foreign_keys=[product_id])
    stock_item = relationship("StockItem", foreign_keys=[stock_item_id])
    ordered_from_supplier = relationship(
        "ScrapingSupplier", foreign_keys=[ordered_from_supplier_id])
    recipe = relationship("Recipes", foreign_keys=[recipe_id])
    received_transactions = relationship(
        "StockTransaction", back_populates="order")

    __table_args__ = (
        Index('ix_wanted_items_status', 'status'),
        Index('ix_wanted_items_priority_status', 'priority', 'status'),
    )


class CostAnalysisSummary(Base):
    """
    Pre-computed cost analysis data (optional, for performance).
    Can be recalculated from transactions.

    Stores monthly/yearly rollups for quick dashboard queries.
    """
    __tablename__ = "cost_analysis_summary"

    id = Column(Integer, primary_key=True, index=True)

    # Time period
    period_type = Column(String(20), nullable=False)  # month, quarter, year
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)

    # Category breakdown
    # NULL for total, or specific category
    category = Column(String(50), nullable=True)

    # Metrics
    total_purchases = Column(Numeric(12, 2), default=0)
    total_items_purchased = Column(Integer, default=0)
    total_batches = Column(Integer, default=0)
    cost_per_batch_avg = Column(Numeric(10, 2), nullable=True)

    # Top items
    top_items_by_cost = Column(Text, nullable=True)  # JSON array
    top_items_by_quantity = Column(Text, nullable=True)  # JSON array

    # Computed at
    computed_at = Column(UTCDateTime(), server_default=func.now())

    __table_args__ = (
        Index('ix_cost_analysis_period', 'period_type', 'period_start'),
        Index('ix_cost_analysis_category', 'category', 'period_start'),
    )
