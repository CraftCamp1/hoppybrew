"""Shapes of "Make it mine" (docs/make-it-mine.md): the plan and the save.

Money is in euros here, whatever the shop charges in.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from Database.Schemas.delivery import Delivery
from Database.Schemas.fermentables import RecipeFermentableBase
from Database.Schemas.hops import RecipeHopBase
from Database.Schemas.miscs import RecipeMiscBase
from Database.Schemas.recipes import Recipe
from Database.Schemas.strict_input import NonNegative, WriteModel
from Database.Schemas.yeasts import RecipeYeastBase

IngredientKind = Literal["fermentable", "hop", "yeast", "misc"]
Fit = Literal["same", "close", "makeshift"]


# --- The plan --------------------------------------------------------------------


class PlanOffer(BaseModel):
    product_id: int
    shop_id: int
    name: str
    url: str
    pack: Optional[float] = None
    price: Optional[float] = None
    weight_kg: float
    in_stock: bool
    close: bool
    loose: bool
    liquid: bool
    old: bool
    best_before: Optional[date] = None
    harvest_year: Optional[int] = None
    alpha: Optional[float] = None
    ebc: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class PlanStock(BaseModel):
    stock_item_id: int
    name: str
    amount: float
    unit: str
    best_before: Optional[date] = None


class PlanGroup(BaseModel):
    """One thing that can be bought: the same product from every maker."""

    kind: IngredientKind
    key: str
    #: False for an ingredient the table of equivalents does not have.
    known: bool
    name: str
    about: Optional[str] = None
    unit: str
    ebc: Optional[float] = None
    srm: Optional[float] = None
    extract: Optional[float] = None
    max_share: Optional[float] = None
    needs_enzymes: bool = False
    #: Any supermarket has it, so no shop here needs to.
    grocery: bool = False
    alpha: Optional[float] = None
    attenuation: Optional[float] = None
    temp_low: Optional[float] = None
    temp_high: Optional[float] = None
    offers: List[PlanOffer] = Field(default_factory=list)
    stock: List[PlanStock] = Field(default_factory=list)


class PlanPart(BaseModel):
    group: str
    #: How much of it replaces one part of the original.
    factor: float = 1.0


class PlanOption(BaseModel):
    id: str
    fit: Fit
    note: Optional[str] = None
    parts: List[PlanPart]


class PlanNeed(BaseModel):
    """Something the recipe asks for, with the ids of its rows."""

    id: str
    kind: IngredientKind
    name: str
    sure: bool
    lines: List[int] = Field(default_factory=list)
    options: List[PlanOption]


class PlanShop(BaseModel):
    id: int
    name: str
    country_code: str
    website_url: str
    currency: str
    prices_from: Optional[datetime] = None
    #: In euros. None: nobody has entered what this shop charges for a parcel.
    delivery: Optional[Delivery] = None
    #: Country codes. None: nobody has said.
    delivers_to: Optional[List[str]] = None


class MakeItMinePlan(BaseModel):
    recipe: Recipe
    needs: List[PlanNeed]
    groups: Dict[str, PlanGroup]
    shops: List[PlanShop]


# --- The figures ----------------------------------------------------------------


class Figures(BaseModel):
    """What a beer comes out at; None where the recipe does not say enough."""

    og: Optional[float] = None
    fg: Optional[float] = None
    abv: Optional[float] = None
    ibu: Optional[float] = None
    srm: Optional[float] = None


class MakeItMineFigures(BaseModel):
    """Both worked out the same way, from the ingredients alone."""

    original: Figures
    yours: Figures


# --- Saving ---------------------------------------------------------------------


class ShoppingRow(WriteModel):
    """One line of the shopping list, or one shop's delivery."""

    name: str = Field(..., min_length=1, max_length=255)
    category: Literal["fermentable", "hop", "yeast", "misc", "shipping"]
    quantity: float = Field(..., gt=0)
    unit: Optional[str] = Field(None, max_length=20)
    product_id: Optional[int] = None
    supplier_id: Optional[int] = None
    estimated_cost: Optional[float] = Field(None, ge=0, lt=100000000)
    notes: Optional[str] = Field(None, max_length=1000)


class MakeItMineDraft(WriteModel):
    """What goes in the kettle: enough to work out the figures of a version."""

    batch_size: float = Field(..., gt=0, le=10000)
    equipment_id: Optional[int] = None
    fermentables: List[RecipeFermentableBase] = Field(default_factory=list, max_length=100)
    hops: List[RecipeHopBase] = Field(default_factory=list, max_length=100)
    yeasts: List[RecipeYeastBase] = Field(default_factory=list, max_length=20)
    miscs: List[RecipeMiscBase] = Field(default_factory=list, max_length=100)


class MakeItMineSave(MakeItMineDraft):
    """The brewer's own version: its size, its ingredients and what to buy."""

    name: str = Field(..., min_length=1, max_length=200)
    boil_size: NonNegative = None
    shopping: List[ShoppingRow] = Field(default_factory=list, max_length=200)

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Give your version a name.")
        return value.strip()


class MakeItMineSaved(BaseModel):
    recipe: Recipe
    shopping_rows: int
