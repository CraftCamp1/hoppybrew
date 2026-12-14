from sqlalchemy import Column, Integer, String, Boolean, Float, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


class RecipeMisc(Base):
    __tablename__ = "recipe_miscs"
    id = Column(Integer, primary_key=True, index=True)
    stock_item_id = Column(
        Integer,
        ForeignKey("stock_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    name = Column(String, nullable=True)
    version = Column(Integer, nullable=True)
    type = Column(String, nullable=True)
    use = Column(String, nullable=True)
    amount_is_weight = Column(Boolean, nullable=True)
    use_for = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    amount = Column(Float, nullable=True)
    time = Column(Float, nullable=True)
    display_amount = Column(String, nullable=True)
    # Quantity on hand. Float, not text, for the same reason as RecipeHop.
    # Issue #221.
    inventory = Column(Float, nullable=True)
    display_time = Column(String, nullable=True)
    batch_size = Column(Float, nullable=True)
    stage = Column(String, nullable=True)  # mash/boil/fermentation
    duration = Column(Integer, nullable=True)  # duration in minutes
    # Indexed: loading a recipe's miscs filters on recipe_id. Issue #225.
    recipe_id = Column(Integer, ForeignKey("recipes.id"), index=True)
    recipe = relationship("Recipes", back_populates="miscs")


class InventoryMisc(Base):
    __tablename__ = "inventory_miscs"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True)
    type = Column(String, nullable=True)
    use = Column(String, nullable=True)
    amount_is_weight = Column(Boolean, nullable=True)
    use_for = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    # Float, as on RecipeMisc: this row is the batch's copy of the recipe's.
    # INTEGER until 0089_column_types (#604), so on PostgreSQL the copy of a
    # 2.5 g misc held 2.
    amount = Column(Float, nullable=True)
    time = Column(Float, nullable=True)
    display_amount = Column(String, nullable=True)
    # See RecipeMisc.inventory. Issue #221.
    inventory = Column(Float, nullable=True)
    display_time = Column(String, nullable=True)
    batch_size = Column(Float, nullable=True)
    batch_id = Column(Integer, ForeignKey("batches.id"))
    batch = relationship("Batches", back_populates="inventory_miscs")
