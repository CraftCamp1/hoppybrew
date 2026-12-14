# services/backend/Database/Models/Ingredients/hops.py

from sqlalchemy import Column, Integer, String, Float, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


class RecipeHop(Base):
    __tablename__ = "recipe_hops"
    id = Column(Integer, primary_key=True, index=True)
    stock_item_id = Column(
        Integer,
        ForeignKey("stock_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    name = Column(String, nullable=True)
    version = Column(Integer, nullable=True)
    origin = Column(String, nullable=True)
    alpha = Column(Float, nullable=True)
    type = Column(String, nullable=True)
    form = Column(String, nullable=True)
    beta = Column(Float, nullable=True)
    hsi = Column(Float, nullable=True)
    amount = Column(Float, nullable=True)
    use = Column(String, nullable=True)
    # Minutes, with decimals: BeerXML's hop TIME is a float. INTEGER until
    # 0090_rounding_leftovers (#622), so PostgreSQL rounded 7.5 to 8 and the
    # Brewfather import cut it to 7 before the column could.
    time = Column(Float, nullable=True)
    notes = Column(String, nullable=True)
    stage = Column(String, nullable=True)  # mash/boil/fermentation
    duration = Column(Integer, nullable=True)  # duration in minutes
    display_amount = Column(String, nullable=True)
    # Quantity on hand. Float, not text: text quantities cannot be summed or
    # compared ("9" > "10" is true as text). Issue #221.
    inventory = Column(Float, nullable=True)
    display_time = Column(String, nullable=True)
    substitutes = Column(String, nullable=True)
    humulene = Column(Float, nullable=True)
    caryophyllene = Column(Float, nullable=True)
    cohumulone = Column(Float, nullable=True)
    myrcene = Column(Float, nullable=True)
    # Indexed: loading a recipe's hops filters on recipe_id. Issue #225.
    recipe_id = Column(Integer, ForeignKey("recipes.id"), index=True)
    recipe = relationship("Recipes", back_populates="hops")


class InventoryHop(Base):
    __tablename__ = "inventory_hops"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True)
    origin = Column(String, nullable=True)
    alpha = Column(Float, nullable=True)
    type = Column(String, nullable=True)
    form = Column(String, nullable=True)
    beta = Column(Float, nullable=True)
    hsi = Column(Float, nullable=True)
    amount = Column(Float, nullable=True)
    use = Column(String, nullable=True)
    # See RecipeHop.time: the batch's copy, the same type (#622).
    time = Column(Float, nullable=True)
    notes = Column(String, nullable=True)
    display_amount = Column(String, nullable=True)
    # See RecipeHop.inventory. Issue #221.
    inventory = Column(Float, nullable=True)
    display_time = Column(String, nullable=True)
    batch_id = Column(Integer, ForeignKey("batches.id"))
    batch = relationship("Batches", back_populates="inventory_hops")
