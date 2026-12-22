# Database/Models/Ingredients/fermentables.py

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Date,
    ForeignKey,
    Boolean,
    Numeric,
)
from sqlalchemy.orm import relationship
from database import Base


class RecipeFermentable(Base):
    __tablename__ = "recipe_fermentables"
    id = Column(Integer, primary_key=True, index=True)
    stock_item_id = Column(
        Integer,
        ForeignKey("stock_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    name = Column(String, nullable=True)
    version = Column(Integer, nullable=True)
    type = Column(String, nullable=True)
    yield_ = Column(Float, nullable=True)
    # The malt's colour in SRM (``modules.colour.STORED_MALT_COLOUR_UNIT``).
    # INTEGER until 0089_column_types (#558), which made a 1.6 SRM pale malt
    # 2 on PostgreSQL -- and 1 from Brewfather, whose importer cut it first.
    color = Column(Float, nullable=True)
    # Who wrote ``color`` (``modules.colour.COLOUR_SOURCES``); NULL for a row
    # from before 0092_colour_source (#558), which may predate #557's scale fix.
    color_source = Column(String(20), nullable=True)
    origin = Column(String, nullable=True)
    supplier = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    potential = Column(Float, nullable=True)
    amount = Column(Float, nullable=True)
    # Money per unit (a kilogram, for a malt): NUMERIC(10, 4), as the ledger's
    # unit cost was until 0089_column_types gave that eight decimals (#607).
    # Was double precision until 0080_money_numeric (#316).
    cost_per_unit = Column(Numeric(10, 4), nullable=True)
    manufacturing_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=True)
    lot_number = Column(String, nullable=True)
    exclude_from_total = Column(Boolean, nullable=True)
    # Yeast does not ferment it (lactose, erythritol, ...): it sweetens and
    # stays. Read by the cider estimate (``modules.must``).
    not_fermentable = Column(Boolean, nullable=True)
    # What ``amount`` counts. NULL or True is kilograms, as every row was
    # before 0099_cider_recipes; False is litres, which is how juice is
    # measured, and ``potential`` is then the juice's own specific gravity
    # (docs/beverage-types.md).
    amount_is_weight = Column(Boolean, nullable=True)
    # Juice: heat treated, and whether the label lists a preservative
    # (sorbate, benzoate), which can keep a fermentation from starting. NULL
    # is "not said".
    pasteurised = Column(Boolean, nullable=True)
    has_preservatives = Column(Boolean, nullable=True)
    description = Column(String, nullable=True)
    substitutes = Column(String, nullable=True)
    used_in = Column(String, nullable=True)
    stage = Column(String, nullable=True)  # mash/boil/fermentation
    duration = Column(Integer, nullable=True)  # duration in minutes
    add_after_boil = Column(Boolean, nullable=True)
    coarse_fine_diff = Column(Float, nullable=True)
    moisture = Column(Float, nullable=True)
    diastatic_power = Column(Float, nullable=True)
    protein = Column(Float, nullable=True)
    max_in_batch = Column(Float, nullable=True)
    recommend_mash = Column(Boolean, nullable=True)
    ibu_gal_per_lb = Column(Float, nullable=True)
    display_amount = Column(String, nullable=True)
    # Quantity on hand. Float, not text, for the same reason as RecipeHop.
    # Issue #221.
    inventory = Column(Float, nullable=True)
    display_color = Column(String, nullable=True)
    # Indexed: loading a recipe's fermentables filters on recipe_id. Issue #225.
    recipe_id = Column(Integer, ForeignKey("recipes.id"), index=True)
    recipe = relationship("Recipes", back_populates="fermentables")


class InventoryFermentable(Base):
    __tablename__ = "inventory_fermentables"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True)
    type = Column(String, nullable=True)
    yield_ = Column(Float, nullable=True)
    # See RecipeFermentable.color: Float since 0089_column_types (#558).
    color = Column(Float, nullable=True)
    # Copied from the recipe row with ``color`` (see RecipeFermentable).
    color_source = Column(String(20), nullable=True)
    origin = Column(String, nullable=True)
    supplier = Column(String, nullable=True)
    notes = Column(String, nullable=True)
    potential = Column(Float, nullable=True)  # Corrected to Float
    amount = Column(Float, nullable=True)
    # Money per unit (a kilogram, for a malt): NUMERIC(10, 4), as the ledger's
    # unit cost was until 0089_column_types gave that eight decimals (#607).
    # Was double precision until 0080_money_numeric (#316).
    cost_per_unit = Column(Numeric(10, 4), nullable=True)
    manufacturing_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=True)
    lot_number = Column(String, nullable=True)
    exclude_from_total = Column(Boolean, nullable=True)
    not_fermentable = Column(Boolean, nullable=True)
    # The recipe row's juice flags, copied with the row (see RecipeFermentable).
    pasteurised = Column(Boolean, nullable=True)
    has_preservatives = Column(Boolean, nullable=True)
    description = Column(String, nullable=True)
    substitutes = Column(String, nullable=True)
    used_in = Column(String, nullable=True)
    # The recipe row's flag, copied with the row (#602): fruit in the
    # fermenter gives no extract to the mash. NULL is "not known" -- a row
    # from before 0089_column_types that its backfill could not decide, or
    # one added on the planning card -- and ``brew_losses.batch_grain_bill``
    # then asks the batch's snapshot by name.
    add_after_boil = Column(Boolean, nullable=True)
    # When the row goes in (mash/boil/fermentation), as on RecipeFermentable.
    # The batch's own (``0100``): nothing copies the recipe row's into it, so
    # it is NULL until somebody says.
    stage = Column(String, nullable=True)
    alpha = Column(Float, nullable=True)
    beta = Column(Float, nullable=True)
    form = Column(String, nullable=True)
    use = Column(String, nullable=True)
    amount_is_weight = Column(Boolean, nullable=True)
    product_id = Column(String, nullable=True)
    min_temperature = Column(Float, nullable=True)
    max_temperature = Column(Float, nullable=True)
    flocculation = Column(String, nullable=True)
    attenuation = Column(Float, nullable=True)
    max_reuse = Column(Integer, nullable=True)
    inventory = Column(Float, nullable=True)
    display_amount = Column(String, nullable=True)
    display_time = Column(String, nullable=True)
    batch_size = Column(Float, nullable=True)
    batch_id = Column(Integer, ForeignKey("batches.id"), nullable=True)
    batch = relationship("Batches", back_populates="inventory_fermentables")
