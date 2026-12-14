# services/backend/Database/Models/batch_ingredients.py

from sqlalchemy import Column, Integer, String, Float, ForeignKey, Index
from sqlalchemy.orm import relationship
from database import Base
from Database.timestamps import UTCDateTime, utc_now


class BatchIngredient(Base):
    """
    Tracks ingredient consumption for each batch.
    Links batches to inventory items with quantity used.
    """

    __tablename__ = "batch_ingredients"
    __table_args__ = (
        Index("ix_batch_ingredients_batch_id", "batch_id"),
        Index("ix_batch_ingredients_inventory_item_id", "inventory_item_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(
        Integer, ForeignKey("batches.id", ondelete="CASCADE"), nullable=False
    )
    # Two writers, two meanings (#586). ``consume_ingredients`` writes the id
    # of the batch's ``Inventory*`` row it consumed. The Brewfather import
    # writes the id of the ``stock_items`` row Brewfather took the ingredient
    # from (0 when none). It is no foreign key: ``inventory_service``
    # (``_import_line_ids``) tells the two apart, and consumption and the
    # tracking view read each row by its own meaning (#598).
    inventory_item_id = Column(Integer, nullable=False)
    inventory_item_type = Column(
        String(50), nullable=False
    )  # 'hop', 'fermentable', 'yeast', 'misc'
    quantity_used = Column(Float, nullable=False)
    unit = Column(String(20), nullable=False)  # 'kg', 'g', 'L', 'ml', etc.
    created_at = Column(UTCDateTime(), default=utc_now, nullable=False)

    # Relationships
    batch = relationship("Batches", back_populates="batch_ingredients")


class InventoryTransaction(Base):
    """
    Audit trail for all inventory changes.
    Tracks stock additions, consumption, and adjustments.
    """

    __tablename__ = "inventory_transactions"
    __table_args__ = (
        Index("ix_inventory_transactions_item_id", "inventory_item_id"),
        Index("ix_inventory_transactions_created_at", "created_at"),
        Index("ix_inventory_transactions_transaction_type", "transaction_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    inventory_item_id = Column(Integer, nullable=False)
    inventory_item_type = Column(
        String(50), nullable=False
    )  # 'hop', 'fermentable', 'yeast', 'misc'
    transaction_type = Column(
        String(50), nullable=False
    )  # 'addition', 'consumption', 'adjustment'
    quantity_change = Column(
        Float, nullable=False
    )  # Positive for addition, negative for consumption
    quantity_before = Column(Float, nullable=False)
    quantity_after = Column(Float, nullable=False)
    unit = Column(String(20), nullable=False)
    reference_type = Column(String(50), nullable=True)  # 'batch', 'manual', etc.
    reference_id = Column(
        Integer, nullable=True
    )  # ID of related entity (e.g., batch_id)
    notes = Column(String, nullable=True)
    created_at = Column(UTCDateTime(), default=utc_now, nullable=False)
    # No "who recorded this" column. A free-text ``created_by`` sat here that
    # nothing ever wrote; ``0088_drop_inv_txn_created_by`` dropped it (#446).
