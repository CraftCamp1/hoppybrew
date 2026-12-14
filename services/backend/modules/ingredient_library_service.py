"""Ingredient library service layer (#305).

The master catalog behind ``/library``: the library fermentables, hops, yeasts
and miscs (filtered lists, read, create, update, soft or hard delete), the
price history with its write-through to the ingredient's current price, and
the search across all four types. Extracted from
``api/endpoints/ingredient_library.py``, which now only parses requests, calls
in here and maps the errors below to HTTP (the "thin routers + service layer"
pattern; see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. Every refusal is raised before
anything is written. A failing commit propagates unchanged, as it did when
this code sat in the route handlers.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session

from Database.Models.Ingredients.ingredient_library import (
    LibraryFermentable as LibraryFermentableModel,
    LibraryHop as LibraryHopModel,
    LibraryMisc as LibraryMiscModel,
    LibraryYeast as LibraryYeastModel,
    PriceHistory as PriceHistoryModel,
)
from Database.Schemas.ingredient_library import (
    LibraryFermentableCreate,
    LibraryFermentableUpdate,
    LibraryHopCreate,
    LibraryHopUpdate,
    LibraryMiscCreate,
    LibraryMiscUpdate,
    LibraryYeastCreate,
    LibraryYeastUpdate,
    PriceHistoryCreate,
)
from modules.colour import ebc_to_srm


class IngredientLibraryError(Exception):
    """A request the ingredient library refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class FermentableNotFound(IngredientLibraryError):
    def __init__(self):
        super().__init__("Fermentable not found")


class HopNotFound(IngredientLibraryError):
    def __init__(self):
        super().__init__("Hop not found")


class YeastNotFound(IngredientLibraryError):
    def __init__(self):
        super().__init__("Yeast not found")


class MiscNotFound(IngredientLibraryError):
    def __init__(self):
        super().__init__("Misc ingredient not found")


class UnknownIngredientType(IngredientLibraryError):
    """A price for a type that is not one of the four library tables (#611)."""

    def __init__(self, ingredient_type: Optional[str]):
        super().__init__(
            f"Unknown ingredient type '{ingredient_type}': use fermentable, "
            "hop, yeast or misc"
        )


# The table a price of each ingredient type is written through to.
_PRICED_MODELS = {
    "fermentable": LibraryFermentableModel,
    "hop": LibraryHopModel,
    "yeast": LibraryYeastModel,
    "misc": LibraryMiscModel,
}


# =============================================================================
# Price history
# =============================================================================

def list_price_history(
    db: Session,
    *,
    ingredient_type: Optional[str] = None,
    ingredient_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    limit: int = 100,
) -> List[PriceHistoryModel]:
    """Price history records, newest first."""
    query = db.query(PriceHistoryModel)

    if ingredient_type:
        query = query.filter(
            PriceHistoryModel.ingredient_type == ingredient_type)
    if ingredient_id:
        query = query.filter(PriceHistoryModel.ingredient_id == ingredient_id)
    if supplier_id:
        query = query.filter(PriceHistoryModel.supplier_id == supplier_id)

    return query.order_by(PriceHistoryModel.recorded_at.desc()).limit(limit).all()


def record_price(db: Session, price: PriceHistoryCreate) -> PriceHistoryModel:
    """Record a new price for an ingredient

    The price row and the ingredient's current price are one commit (#611).
    A type other than the four is ``UnknownIngredientType`` before anything is
    written; ``PriceHistoryCreate`` refuses it first, this guards any other
    caller. A price for an ingredient id that does not exist is still kept.
    """
    model = _PRICED_MODELS.get(price.ingredient_type)
    if model is None:
        raise UnknownIngredientType(price.ingredient_type)

    db_price = PriceHistoryModel(**price.model_dump())
    db.add(db_price)

    # Update current_price on the ingredient
    ingredient = db.query(model).filter(model.id == price.ingredient_id).first()
    if ingredient:
        ingredient.current_price = price.price
        ingredient.price_currency = price.currency
        if price.unit:
            ingredient.price_per_unit = price.unit

    db.commit()
    db.refresh(db_price)
    return db_price


# =============================================================================
# Library fermentables
# =============================================================================

def list_fermentables(
    db: Session,
    *,
    active_only: bool = True,
    search: Optional[str] = None,
    type: Optional[str] = None,
    category: Optional[str] = None,
    origin: Optional[str] = None,
    manufacturer: Optional[str] = None,
    supplier_id: Optional[int] = None,
    min_color_ebc: Optional[float] = None,
    max_color_ebc: Optional[float] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[LibraryFermentableModel]:
    """Get all library fermentables with filtering"""
    query = db.query(LibraryFermentableModel)

    if active_only:
        query = query.filter(LibraryFermentableModel.is_active.is_(True))
    if search:
        # Search in name, name_local, manufacturer, and aliases
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                LibraryFermentableModel.name.ilike(search_term),
                LibraryFermentableModel.name_local.ilike(search_term),
                LibraryFermentableModel.manufacturer.ilike(search_term),
                # Search in aliases JSON array (cast to string for LIKE search)
                cast(LibraryFermentableModel.aliases,
                     String).ilike(search_term),
            )
        )
    if type:
        query = query.filter(LibraryFermentableModel.type == type)
    if category:
        query = query.filter(LibraryFermentableModel.category == category)
    if origin:
        query = query.filter(
            LibraryFermentableModel.origin.ilike(f"%{origin}%"))
    if manufacturer:
        query = query.filter(
            LibraryFermentableModel.manufacturer.ilike(f"%{manufacturer}%"))
    if supplier_id:
        query = query.filter(
            LibraryFermentableModel.supplier_id == supplier_id)
    if min_color_ebc is not None:
        query = query.filter(
            LibraryFermentableModel.color_ebc_min >= min_color_ebc)
    if max_color_ebc is not None:
        query = query.filter(
            LibraryFermentableModel.color_ebc_max <= max_color_ebc)

    return query.order_by(LibraryFermentableModel.name).offset(
        offset).limit(limit).all()


def get_fermentable(db: Session, fermentable_id: int) -> LibraryFermentableModel:
    """Get a specific library fermentable by ID"""
    item = db.query(LibraryFermentableModel).filter(
        LibraryFermentableModel.id == fermentable_id
    ).first()
    if not item:
        raise FermentableNotFound()
    return item


def create_fermentable(
    db: Session, fermentable: LibraryFermentableCreate
) -> LibraryFermentableModel:
    """Create a new library fermentable"""
    # Auto-calculate SRM from EBC if not provided. ``is None``, not truth: an
    # EBC of 0 is a colour (SRM 0), and an SRM of 0 sent with it is kept as
    # sent -- the rule ``update_fermentable`` follows (#618).
    data = fermentable.model_dump()
    for bound in ("min", "max"):
        ebc_key, srm_key = f"color_ebc_{bound}", f"color_srm_{bound}"
        if data.get(ebc_key) is not None and data.get(srm_key) is None:
            data[srm_key] = ebc_to_srm(data[ebc_key])

    db_item = LibraryFermentableModel(**data)
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def update_fermentable(
    db: Session, fermentable_id: int, fermentable: LibraryFermentableUpdate
) -> LibraryFermentableModel:
    """Update a library fermentable"""
    db_item = get_fermentable(db, fermentable_id)

    update_data = fermentable.model_dump(exclude_unset=True)

    # Auto-calculate SRM from EBC if EBC is updated. An EBC sent as null
    # clears that bound, so its SRM is cleared with it (#611).
    for bound in ("min", "max"):
        ebc_key, srm_key = f"color_ebc_{bound}", f"color_srm_{bound}"
        if ebc_key in update_data and srm_key not in update_data:
            ebc = update_data[ebc_key]
            update_data[srm_key] = None if ebc is None else ebc_to_srm(ebc)

    for key, value in update_data.items():
        setattr(db_item, key, value)

    db.commit()
    db.refresh(db_item)
    return db_item


def delete_fermentable(
    db: Session, fermentable_id: int, hard_delete: bool = False
) -> None:
    """Delete a library fermentable"""
    db_item = get_fermentable(db, fermentable_id)

    if hard_delete:
        db.delete(db_item)
    else:
        db_item.is_active = False

    db.commit()


# =============================================================================
# Library hops
# =============================================================================

def list_hops(
    db: Session,
    *,
    active_only: bool = True,
    search: Optional[str] = None,
    type: Optional[str] = None,
    form: Optional[str] = None,
    origin: Optional[str] = None,
    min_alpha: Optional[float] = None,
    max_alpha: Optional[float] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[LibraryHopModel]:
    """Get all library hops with filtering"""
    query = db.query(LibraryHopModel)

    if active_only:
        query = query.filter(LibraryHopModel.is_active.is_(True))
    if search:
        # Search in name, name_local, and aliases
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                LibraryHopModel.name.ilike(search_term),
                LibraryHopModel.name_local.ilike(search_term),
                cast(LibraryHopModel.aliases, String).ilike(search_term),
            )
        )
    if type:
        query = query.filter(LibraryHopModel.type == type)
    if form:
        query = query.filter(LibraryHopModel.form == form)
    if origin:
        query = query.filter(LibraryHopModel.origin.ilike(f"%{origin}%"))
    if min_alpha is not None:
        query = query.filter(LibraryHopModel.alpha_acid_min >= min_alpha)
    if max_alpha is not None:
        query = query.filter(LibraryHopModel.alpha_acid_max <= max_alpha)

    return query.order_by(LibraryHopModel.name).offset(offset).limit(limit).all()


def get_hop(db: Session, hop_id: int) -> LibraryHopModel:
    """Get a specific library hop by ID"""
    item = db.query(LibraryHopModel).filter(
        LibraryHopModel.id == hop_id).first()
    if not item:
        raise HopNotFound()
    return item


def create_hop(db: Session, hop: LibraryHopCreate) -> LibraryHopModel:
    """Create a new library hop"""
    db_item = LibraryHopModel(**hop.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def update_hop(db: Session, hop_id: int, hop: LibraryHopUpdate) -> LibraryHopModel:
    """Update a library hop"""
    db_item = get_hop(db, hop_id)

    update_data = hop.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_item, key, value)

    db.commit()
    db.refresh(db_item)
    return db_item


def delete_hop(db: Session, hop_id: int, hard_delete: bool = False) -> None:
    """Delete a library hop"""
    db_item = get_hop(db, hop_id)

    if hard_delete:
        db.delete(db_item)
    else:
        db_item.is_active = False

    db.commit()


# =============================================================================
# Library yeasts
# =============================================================================

def list_yeasts(
    db: Session,
    *,
    active_only: bool = True,
    search: Optional[str] = None,
    type: Optional[str] = None,
    form: Optional[str] = None,
    laboratory: Optional[str] = None,
    flocculation: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[LibraryYeastModel]:
    """Get all library yeasts with filtering"""
    query = db.query(LibraryYeastModel)

    if active_only:
        query = query.filter(LibraryYeastModel.is_active.is_(True))
    if search:
        # Search in name, name_local, product_id, laboratory, and aliases
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                LibraryYeastModel.name.ilike(search_term),
                LibraryYeastModel.name_local.ilike(search_term),
                LibraryYeastModel.product_id.ilike(search_term),
                LibraryYeastModel.laboratory.ilike(search_term),
                cast(LibraryYeastModel.aliases, String).ilike(search_term),
            )
        )
    if type:
        query = query.filter(LibraryYeastModel.type == type)
    if form:
        query = query.filter(LibraryYeastModel.form == form)
    if laboratory:
        query = query.filter(
            LibraryYeastModel.laboratory.ilike(f"%{laboratory}%"))
    if flocculation:
        query = query.filter(LibraryYeastModel.flocculation == flocculation)

    return query.order_by(LibraryYeastModel.name).offset(offset).limit(limit).all()


def get_yeast(db: Session, yeast_id: int) -> LibraryYeastModel:
    """Get a specific library yeast by ID"""
    item = db.query(LibraryYeastModel).filter(
        LibraryYeastModel.id == yeast_id).first()
    if not item:
        raise YeastNotFound()
    return item


def create_yeast(db: Session, yeast: LibraryYeastCreate) -> LibraryYeastModel:
    """Create a new library yeast"""
    db_item = LibraryYeastModel(**yeast.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def update_yeast(
    db: Session, yeast_id: int, yeast: LibraryYeastUpdate
) -> LibraryYeastModel:
    """Update a library yeast"""
    db_item = get_yeast(db, yeast_id)

    update_data = yeast.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_item, key, value)

    db.commit()
    db.refresh(db_item)
    return db_item


def delete_yeast(db: Session, yeast_id: int, hard_delete: bool = False) -> None:
    """Delete a library yeast"""
    db_item = get_yeast(db, yeast_id)

    if hard_delete:
        db.delete(db_item)
    else:
        db_item.is_active = False

    db.commit()


# =============================================================================
# Library miscs
# =============================================================================

def list_miscs(
    db: Session,
    *,
    active_only: bool = True,
    search: Optional[str] = None,
    type: Optional[str] = None,
    use: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[LibraryMiscModel]:
    """Get all library miscs with filtering"""
    query = db.query(LibraryMiscModel)

    if active_only:
        query = query.filter(LibraryMiscModel.is_active.is_(True))
    if search:
        # Search in name, name_local, and aliases
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                LibraryMiscModel.name.ilike(search_term),
                LibraryMiscModel.name_local.ilike(search_term),
                cast(LibraryMiscModel.aliases, String).ilike(search_term),
            )
        )
    if type:
        query = query.filter(LibraryMiscModel.type == type)
    if use:
        query = query.filter(LibraryMiscModel.use == use)

    return query.order_by(LibraryMiscModel.name).offset(offset).limit(limit).all()


def get_misc(db: Session, misc_id: int) -> LibraryMiscModel:
    """Get a specific library misc by ID"""
    item = db.query(LibraryMiscModel).filter(
        LibraryMiscModel.id == misc_id).first()
    if not item:
        raise MiscNotFound()
    return item


def create_misc(db: Session, misc: LibraryMiscCreate) -> LibraryMiscModel:
    """Create a new library misc"""
    db_item = LibraryMiscModel(**misc.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def update_misc(
    db: Session, misc_id: int, misc: LibraryMiscUpdate
) -> LibraryMiscModel:
    """Update a library misc"""
    db_item = get_misc(db, misc_id)

    update_data = misc.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_item, key, value)

    db.commit()
    db.refresh(db_item)
    return db_item


def delete_misc(db: Session, misc_id: int, hard_delete: bool = False) -> None:
    """Delete a library misc"""
    db_item = get_misc(db, misc_id)

    if hard_delete:
        db.delete(db_item)
    else:
        db_item.is_active = False

    db.commit()


# =============================================================================
# Search across all four types
# =============================================================================

def search_all(
    db: Session, q: str, types: Optional[str] = None, limit: int = 20
) -> Dict[str, List[dict]]:
    """
    Search across all ingredient types.
    Returns results grouped by type.
    """
    results = {
        "fermentables": [],
        "hops": [],
        "yeasts": [],
        "miscs": [],
    }

    # "hop, fermentable" is two types: spaces around the commas are not part
    # of a type name (#611).
    search_types = (
        [t.strip() for t in types.split(",")]
        if types
        else ["fermentable", "hop", "yeast", "misc"]
    )

    if "fermentable" in search_types:
        fermentables = db.query(LibraryFermentableModel).filter(
            LibraryFermentableModel.is_active.is_(True),
            or_(
                LibraryFermentableModel.name.ilike(f"%{q}%"),
                LibraryFermentableModel.name_local.ilike(f"%{q}%"),
                LibraryFermentableModel.manufacturer.ilike(f"%{q}%"),
            )
        ).limit(limit).all()
        results["fermentables"] = [
            {"id": f.id, "name": f.name, "type": f.type,
                "manufacturer": f.manufacturer}
            for f in fermentables
        ]

    if "hop" in search_types:
        hops = db.query(LibraryHopModel).filter(
            LibraryHopModel.is_active.is_(True),
            or_(
                LibraryHopModel.name.ilike(f"%{q}%"),
                LibraryHopModel.name_local.ilike(f"%{q}%"),
            )
        ).limit(limit).all()
        results["hops"] = [
            {"id": h.id, "name": h.name, "type": h.type, "origin": h.origin}
            for h in hops
        ]

    if "yeast" in search_types:
        yeasts = db.query(LibraryYeastModel).filter(
            LibraryYeastModel.is_active.is_(True),
            or_(
                LibraryYeastModel.name.ilike(f"%{q}%"),
                LibraryYeastModel.product_id.ilike(f"%{q}%"),
                LibraryYeastModel.laboratory.ilike(f"%{q}%"),
            )
        ).limit(limit).all()
        results["yeasts"] = [
            {"id": y.id, "name": y.name, "product_id": y.product_id,
                "laboratory": y.laboratory}
            for y in yeasts
        ]

    if "misc" in search_types:
        miscs = db.query(LibraryMiscModel).filter(
            LibraryMiscModel.is_active.is_(True),
            or_(
                LibraryMiscModel.name.ilike(f"%{q}%"),
                LibraryMiscModel.name_local.ilike(f"%{q}%"),
            )
        ).limit(limit).all()
        results["miscs"] = [
            {"id": m.id, "name": m.name, "type": m.type}
            for m in miscs
        ]

    return results
