"""Which product was bought for which ingredient of a recipe.

A shop sells "Pale ale malt 1 kg" where the recipe says "Pale Malt", so the
stock of a delivery is not found by the ingredient's name. The shopping list
knows for which recipe a product was put on it, and the table of equivalents
which ingredient it is.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers import SupplierProduct
from modules.colour import stored_malt_colour_in
from modules.make_it_mine import equivalents
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST


def match_line(kind: str, row) -> Optional[equivalents.Match]:
    """The group of one ingredient of a recipe."""
    if kind == FERMENTABLE:
        return equivalents.classify(
            kind, row.name, maker=row.supplier, ebc=stored_malt_colour_in(row.color, "ebc")
        )
    if kind == YEAST:
        return equivalents.classify(kind, row.name, maker=row.laboratory, code=row.product_id)
    return equivalents.classify(kind, row.name)


def products_for(db: Session, recipe) -> Optional[Dict[str, Dict[str, int]]]:
    """The products on the shopping list for ``recipe``, by kind and ingredient.

    In the form of ``batches.ingredient_sourcing``, which is where a new batch
    keeps them; None when there are none. An ingredient bought in two pack
    sizes gets the one put on the list last, as only one fits there.
    """
    rows = (
        db.query(SupplierProduct.id, SupplierProduct.name, SupplierProduct.manufacturer, WantedItem.category)
        .join(WantedItem, WantedItem.product_id == SupplierProduct.id)
        .filter(WantedItem.recipe_id == recipe.id, WantedItem.status != "cancelled")
        .order_by(WantedItem.id)
        .all()
    )
    bought: Dict[Tuple[str, str], int] = {}
    for product_id, name, maker, kind in rows:
        for found in equivalents.classify_product(kind, name, maker=maker):
            bought[(kind, found.key)] = product_id
    sourcing: Dict[str, Dict[str, int]] = {}
    lines: List[Tuple[str, list]] = [
        (FERMENTABLE, recipe.fermentables), (HOP, recipe.hops), (YEAST, recipe.yeasts), (MISC, recipe.miscs),
    ]
    for kind, ingredients in lines:
        for row in ingredients:
            found = match_line(kind, row)
            product = bought.get((kind, found.key)) if found else None
            # What the brewer linked to the shelf stays linked to the shelf.
            if product and row.stock_item_id is None:
                sourcing.setdefault(kind, {})[row.name] = product
    return sourcing or None
