# services/backend/Database/Schemas/batch_ingredients.py

from pydantic import BaseModel, ConfigDict
from typing import Literal, Optional
from datetime import datetime
from Database.Schemas.strict_input import (
    RequiredNonNegative,
    WriteModel,
)


class BatchIngredientBase(WriteModel):
    """Base schema for batch ingredient"""

    batch_id: int
    inventory_item_id: int
    inventory_item_type: str  # 'hop', 'fermentable', 'yeast', 'misc'
    quantity_used: RequiredNonNegative
    unit: str


class BatchIngredientCreate(BatchIngredientBase):
    """Schema for creating a batch ingredient"""


class BatchIngredient(BatchIngredientBase):
    """Schema for batch ingredient with ID"""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class InventoryTransactionBase(BaseModel):
    """Base schema for inventory transaction"""

    inventory_item_id: int
    inventory_item_type: str  # 'hop', 'fermentable', 'yeast', 'misc'
    transaction_type: str  # 'addition', 'consumption', 'adjustment'
    quantity_change: float
    quantity_before: float
    quantity_after: float
    unit: str
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    notes: Optional[str] = None


class InventoryTransactionCreate(InventoryTransactionBase):
    """Schema for creating an inventory transaction"""


class InventoryTransaction(InventoryTransactionBase):
    """Schema for inventory transaction with ID"""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConsumeIngredientLine(BatchIngredientBase):
    """One line of ``POST /batches/{batch_id}/consume-ingredients``.

    The batch is the one in the path. ``batch_id`` is optional here and kept
    only so existing clients that send it still validate; a value that differs
    from the path id is refused with 422 (#523) instead of being ignored.
    """

    batch_id: Optional[int] = None


class ConsumeIngredientsRequest(WriteModel):
    """Request schema for consuming ingredients for a batch"""

    ingredients: list[ConsumeIngredientLine]


class BatchLedgerUse(BaseModel):
    """A stock-ledger ``use`` row with the batch on it (#577)."""

    id: int
    stock_item_id: int
    stock_item_name: Optional[str] = None
    quantity: float  # negative: what left the stock item, in ``unit``
    unit: Optional[str] = None
    transaction_date: Optional[datetime] = None
    notes: Optional[str] = None
    created_by: Optional[str] = None


class ConsumptionEntry(BaseModel):
    """One use of an ingredient by a batch, however many records it has (#577).

    ``source`` says where it is recorded: ``"both"`` -- a ``batch_ingredients``
    line and its stock-ledger ``use``; ``"legacy"`` -- a line with no ledger
    row (consumed before #222, or skipped: no stock item, a unit it cannot be
    counted in); ``"ledger"`` -- a ``use`` with the batch on it that is no
    line's. ``quantity_used``/``unit`` are as the line said (for a
    ledger-only entry, the use's own); ``stock_quantity``/``stock_unit`` are
    the ledger row's, in the stock item's unit, negative.
    """

    source: Literal["both", "legacy", "ledger"]
    inventory_item_type: Optional[str] = None
    inventory_item_id: Optional[int] = None
    name: Optional[str] = None
    quantity_used: float
    unit: Optional[str] = None
    consumed_at: Optional[datetime] = None
    batch_ingredient_id: Optional[int] = None
    inventory_transaction_id: Optional[int] = None
    stock_transaction_id: Optional[int] = None
    stock_item_id: Optional[int] = None
    stock_quantity: Optional[float] = None
    stock_unit: Optional[str] = None


class IngredientTrackingResponse(BaseModel):
    """Response schema for ingredient tracking"""

    batch_id: int
    batch_name: str
    consumed_ingredients: list[BatchIngredient]
    transactions: list[InventoryTransaction]
    # #577: the stock ledger's ``use`` rows for the batch, and the merged
    # list -- one entry per use; see ``inventory_service.ingredient_tracking``.
    ledger_transactions: list[BatchLedgerUse] = []
    consumption: list[ConsumptionEntry] = []

    model_config = ConfigDict(from_attributes=True)


class InventoryAvailability(BaseModel):
    """Schema for checking inventory availability"""

    inventory_item_id: int
    inventory_item_type: str
    name: str
    available_quantity: float
    required_quantity: float
    unit: str
    is_available: bool
    warning_level: Optional[str] = None  # 'low_stock', 'out_of_stock', None
