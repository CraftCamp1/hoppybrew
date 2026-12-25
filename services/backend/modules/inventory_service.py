"""Inventory domain service layer (#305, first slice).

Ingredient stock as a batch sees it: reading a stock level whatever shape it
was stored in, consuming ingredients into a batch, reading back what a batch
consumed, and checking a recipe's ingredients against the stock ledger.
Extracted from ``api/endpoints/batches.py``, which now only parses requests,
calls in here and maps the errors below to HTTP (the "thin routers + service
layer" pattern; see ``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.

The stock ledger's own balances and transactions (``/inventory``) are in
``modules/stock_ledger_service.py``.
"""

from __future__ import annotations

import re
from decimal import Decimal
from types import SimpleNamespace
from typing import List, NamedTuple, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

import Database.Models as models
import Database.Schemas as schemas
from Database.timestamps import utc_now
from modules.batch_service import get_batch


class InventoryError(Exception):
    """A request the inventory service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class RecipeNotFound(InventoryError):
    def __init__(self):
        super().__init__("Recipe not found")


class InventoryItemNotFound(InventoryError):
    """A consumption line names an inventory row that does not exist."""


class ChosenStockItemNotFound(InventoryError):
    """A line names the stock item to take from, and it does not exist."""


class InventoryItemNotInBatch(InventoryError):
    """A consumption line names another batch's ``Inventory*`` row (#577)."""


class BatchIdMismatch(InventoryError):
    """A consumption line names a different batch than the path (#523)."""


def parse_numeric_value(value) -> float:
    """An ingredient stock level as a float, whatever shape it arrives in.

    This used to be ``re.match(r"(\\d+(\\.\\d+)?)", value)`` and nothing else,
    which raises ``TypeError`` on anything that is not a string or bytes --
    **including a number.** ``recipe_hops.inventory``, ``recipe_miscs.inventory``
    and ``recipe_fermentables.inventory`` are all ``Float`` columns, so a number
    is not an edge case here, it is the normal case. ``create_batch`` calls this
    on two of them inside a blanket ``except Exception`` that turns the
    ``TypeError`` into a 500, so **"New Batch" failed for every recipe with a
    stock level recorded against a hop or a misc**: 20 of the 36 recipes on
    live's dropdown. GitHub #409.

    The order of the branches is the order of likelihood, and each one is there
    for a reason:

    - a real number comes back unchanged (as a float), which is the case that
      was broken;
    - ``bool`` is excluded before it, because ``True`` is an ``int`` in Python
      and a stock level is not a flag;
    - a string keeps the original leading-number parse, so ``"4.5 kg"`` is
      still 4.5. That shape is still reachable: ``get_inventory_stock``
      branches on ``isinstance(value, str)`` before calling this, and rows
      written before these columns were typed may still hold text;
    - anything else -- ``None``, a list, a dict -- is ``0.0``, which is what
      this function has always returned for input it could not read. Returning
      ``None`` instead would be more honest about "unknown", but it would also
      change what ``create_batch`` writes into ``inventory`` for every
      ingredient with no stock level, and that is a separate decision from
      fixing the crash.
    """
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float, Decimal)):
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return 0.0
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8", "ignore")
        except (UnicodeDecodeError, AttributeError):
            return 0.0
    if isinstance(value, str):
        match = re.match(r"(\d+(\.\d+)?)", value)
        if match:
            return float(match.group(1))
    return 0.0


def get_inventory_model(item_type: str):
    """Get the SQLAlchemy model for an inventory item type"""
    type_map = {
        "hop": models.InventoryHop,
        "fermentable": models.InventoryFermentable,
        "yeast": models.InventoryYeast,
        "misc": models.InventoryMisc,
    }
    if item_type not in type_map:
        raise ValueError(f"Invalid inventory item type: {item_type}")
    return type_map[item_type]


def get_inventory_stock(inventory_item) -> Optional[float]:
    """Get current stock level from inventory item"""
    # Try to get numeric inventory value
    if hasattr(inventory_item, "inventory"):
        inventory_val = inventory_item.inventory
        if isinstance(inventory_val, (int, float)):
            return float(inventory_val)
        elif isinstance(inventory_val, str):
            try:
                return float(parse_numeric_value(inventory_val))
            except (ValueError, TypeError):
                pass
    # Fallback to amount field
    if hasattr(inventory_item, "amount") and inventory_item.amount is not None:
        return float(inventory_item.amount)
    return None


# ``stock_transactions.created_by`` on the ledger rows a consumption writes:
# the process that wrote them, as that column records (#222).
CONSUMPTION_CREATED_BY = "consume_ingredients"

# ... and on the ``use`` rows the Brewfather import writes for a batch (#586).
IMPORT_CREATED_BY = "brewfather_importer"

# Quantities are floats summed by the database; "is there enough" is decided
# to this many decimals, as the stock count rounds its differences.
_STOCK_DECIMALS = 6


def line_tag(item_type: str, item_id: int) -> str:
    """The end of a consumption ledger row's notes: the line it was for.

    ``stock_transactions`` has no column naming the batch's ``Inventory*``
    row a use was written for, and #577 adds no migration, so the line is
    named at the end of the notes, ``(hop 12)``, and ``ingredient_tracking``
    reads it back with ``_LINE_TAG`` to pair the ledger row with its line.
    Only rows with ``created_by == CONSUMPTION_CREATED_BY`` are read this way.
    """
    return f"({item_type} {item_id})"


_LINE_TAG = re.compile(r"\((hop|fermentable|yeast|misc) (\d+)\)\s*$")


def _line_ref(ingredient, name: Optional[str]) -> dict:
    """A consumption line as the response names it."""
    return {
        "inventory_item_id": ingredient.inventory_item_id,
        "inventory_item_type": ingredient.inventory_item_type,
        "name": name,
    }


def _number(value: float) -> str:
    """A quantity for a message: 12.0 -> "12", 0.30000000004 -> "0.3"."""
    text = f"{round(value, _STOCK_DECIMALS):.{_STOCK_DECIMALS}f}"
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def ledger_quantity(
    quantity: float, unit: Optional[str], stock_unit: Optional[str]
) -> Optional[float]:
    """``quantity`` in ``unit`` as the stock item counts it, or ``None``.

    A stock item's balance is the plain sum of its transactions, so a use has
    to be written in the item's own ``default_unit``: 50 g out of an item
    counted in kg is -0.05. The same unit (any case) is taken as written; two
    mass units or two volumes are converted; anything else (pkg against g, ml
    against g) cannot be, and is ``None``.
    """
    if (unit or "").strip().lower() == (stock_unit or "").strip().lower():
        return quantity
    millilitres = _MILLILITRES_PER_UNIT.get((unit or "").strip().lower())
    per_unit = _MILLILITRES_PER_UNIT.get((stock_unit or "").strip().lower())
    if millilitres is not None and per_unit is not None:
        return quantity * millilitres / per_unit
    return convert_mass(quantity, unit, stock_unit)


def _ledger_target(ingredient, name: Optional[str], match):
    """``(quantity, None)`` for one line, or ``(None, reason)``.

    ``match`` is the line's stock (``StockBook.find``) and ``quantity`` is
    the line's use in the unit of ``match.item``. Nothing is invented: a line
    with no matching stock item, or a unit the item cannot be counted in, is
    left off the ledger and the reason is reported.
    """
    item_type = ingredient.inventory_item_type
    if not ingredient.quantity_used:
        return None, "Nothing was used."
    if match is None:
        return None, (
            f"No {item_type} stock item is named {name!r}, so the stock "
            "ledger was not changed for it."
        )
    stock_item = match.item
    quantity = ledger_quantity(
        ingredient.quantity_used, ingredient.unit, stock_item.default_unit
    )
    if quantity is None:
        return None, (
            f"Used in {ingredient.unit!r}, but the stock item "
            f"{stock_item.name!r} is counted in {stock_item.default_unit!r}, "
            "so the stock ledger was not changed for it."
        )
    return quantity, None


def _ledger_use(batch, ingredient, stock_item, quantity: float):
    """The ledger ``use`` row for one consumed line."""
    item_type = ingredient.inventory_item_type
    return models.StockTransaction(
        stock_item_id=stock_item.id,
        transaction_type="use",
        quantity=-quantity,
        unit=stock_item.default_unit,
        batch_id=batch.id,
        transaction_date=utc_now(),
        notes=(
            f"Consumed for batch {batch.batch_name} "
            f"{line_tag(item_type, ingredient.inventory_item_id)}"
        ),
        created_by=CONSUMPTION_CREATED_BY,
    )


def _short_warning(ingredient, name, stock_item, on_hand, quantity) -> dict:
    """A line the stock ledger had too little of: consumed, and said so."""
    unit = stock_item.default_unit
    after = on_hand - quantity
    return {
        **_line_ref(ingredient, name),
        "stock_item_id": stock_item.id,
        "on_hand": round(on_hand, _STOCK_DECIMALS),
        "used": round(quantity, _STOCK_DECIMALS),
        "on_hand_after": round(after, _STOCK_DECIMALS),
        "unit": unit,
        "message": (
            f"The stock ledger had {_number(on_hand)} {unit} of {name} and "
            f"{_number(quantity)} {unit} was used, so it now shows "
            f"{_number(after)} {unit}. Consumed anyway: the brew used it. "
            "If the ledger was wrong, correct it with a stock count."
        ),
    }


def _belongs_to_batch(inventory_item, ingredient, name, batch_id: int) -> None:
    """Refuse a line whose ``Inventory*`` row is another batch's (#577).

    A batch's ingredient copies are its own ``Inventory*`` rows. Until #577 a
    line could name any batch's row (or a row of no batch) and it was
    consumed under this one: deducted from the other batch's copy, and
    recorded as this batch's use on the stock ledger.
    """
    owner = getattr(inventory_item, "batch_id", None)
    if owner == batch_id:
        return
    whose = f"batch {owner}" if owner is not None else "no batch"
    raise InventoryItemNotInBatch(
        f"{ingredient.inventory_item_type} {ingredient.inventory_item_id} "
        f"({name!r}) is not an ingredient of batch {batch_id}: it belongs to "
        f"{whose}. Nothing was consumed. Consume each ingredient from its own "
        "batch."
    )


def _consumption_records(db: Session, batch_id: int) -> dict:
    """``{(type, id): n}``: how many consumptions of a line its records show.

    ``consume_ingredients`` writes, in the commit that writes a line's
    ``batch_ingredients`` row, its legacy ``InventoryTransaction`` (when the
    copy has a stock level or amount) and its ledger ``use`` tagged
    ``line_tag`` (when a stock item matches). The import writes neither. A
    line consumed more than once (before #575 that was possible) has a record
    of each kind per consumption, so the larger of the two counts is how many
    of the batch's rows with that ``(type, id)`` are consumption's.
    """
    legacy = {}
    for key in db.query(
        models.InventoryTransaction.inventory_item_type,
        models.InventoryTransaction.inventory_item_id,
    ).filter(
        models.InventoryTransaction.reference_type == "batch",
        models.InventoryTransaction.reference_id == batch_id,
        models.InventoryTransaction.transaction_type == "consumption",
    ):
        key = tuple(key)
        legacy[key] = legacy.get(key, 0) + 1
    tagged = {}
    for (notes,) in db.query(models.StockTransaction.notes).filter(
        models.StockTransaction.batch_id == batch_id,
        models.StockTransaction.transaction_type == "use",
        models.StockTransaction.created_by == CONSUMPTION_CREATED_BY,
    ):
        match = _LINE_TAG.search(notes or "")
        if match:
            key = (match.group(1), int(match.group(2)))
            tagged[key] = tagged.get(key, 0) + 1
    return {
        key: max(legacy.get(key, 0), tagged.get(key, 0))
        for key in set(legacy) | set(tagged)
    }


def _import_line_ids(db: Session, batch_id: int, lines) -> set:
    """The ids of the batch's ``batch_ingredients`` rows the import wrote.

    A ``batch_ingredients`` row has two writers that fill
    ``inventory_item_id`` differently (#586):

    - ``consume_ingredients`` writes the id of the batch's ``Inventory*`` row
      it consumed, and its records beside it (``_consumption_records``).
    - The Brewfather import writes the id of the **stock item** Brewfather
      took the ingredient from (0 when it has none), with the ingredient's
      category as the type, and no such record.

    The two id sequences are unrelated, so an import row and a consumed line
    can read the same ``(type, id)``. The rows are told apart without
    rewriting them (#598):

    - A row whose ``(type, id)`` names no stock item of that category (and is
      not 0) cannot be the import's.
    - Of the rows that could be, sharing one ``(type, id)``, the last ``n``
      by id are consumption's, where ``n`` is how many consumptions the
      records show for it, and the rest are the import's. The import writes
      its rows with the batch, so they come before any consumption of it.

    A consumed line with no record at all (no stock level and no amount on
    the copy, and no stock item) whose id names a stock item of its category
    is taken for an import row. It has nothing to pair with either way, so
    only its name in ``ingredient_tracking`` can differ (the stock item's).
    """
    groups = {}
    for line in sorted(lines, key=lambda line: line.id):
        groups.setdefault(
            (line.inventory_item_type, line.inventory_item_id), []
        ).append(line)
    if not groups:
        return set()

    could_be_import = {
        (category, item_id)
        for item_id, category in db.query(
            models.StockItem.id, models.StockItem.category
        ).filter(models.StockItem.id.in_({item_id for _, item_id in groups}))
    }
    could_be_import.update((item_type, 0) for item_type, _ in groups)
    unclear = set(groups) & could_be_import
    if not unclear:
        return set()

    records = _consumption_records(db, batch_id)
    import_ids = set()
    for key in unclear:
        group = groups[key]
        consumed = min(records.get(key, 0), len(group))
        import_ids.update(line.id for line in group[: len(group) - consumed])
    return import_ids


def _consumed_lines(db: Session, batch_id: int) -> set:
    """``{(type, id)}`` of this batch's ``Inventory*`` rows already consumed.

    The batch's ``batch_ingredients`` rows, less the ones the Brewfather
    import wrote (``_import_line_ids``): those hold a stock item's id, and
    read as "this ``Inventory*`` row was consumed" they are wrong whenever
    the stock item's id is also one of the batch's ``Inventory*`` ids of
    that type (#586). The rows themselves are read as they are: nothing is
    rewritten.
    """
    lines = (
        db.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .all()
    )
    import_ids = _import_line_ids(db, batch_id, lines)
    return {
        (line.inventory_item_type, line.inventory_item_id)
        for line in lines
        if line.id not in import_ids
    }


_RECIPE_INGREDIENT_MODELS = {
    "hop": models.RecipeHop,
    "fermentable": models.RecipeFermentable,
    "yeast": models.RecipeYeast,
    "misc": models.RecipeMisc,
}


def _import_uses(db: Session, batch) -> tuple:
    """The Brewfather import's ledger ``use`` rows for the batch, and links.

    Returns ``(uses, links)``: ``uses`` is ``[(StockTransaction, StockItem)]``
    written by the import with this batch on them; ``links`` is
    ``{(type, name lowercased): {stock item id}}`` from the batch's snapshot
    recipe rows, which the importer links to the same stock item as the
    batch's usage line (both come from the ingredient's Brewfather
    ``_parent``). Both are empty for a batch the import did not write.
    """
    uses = (
        db.query(models.StockTransaction, models.StockItem)
        .join(
            models.StockItem,
            models.StockTransaction.stock_item_id == models.StockItem.id,
        )
        .filter(
            models.StockTransaction.batch_id == batch.id,
            models.StockTransaction.transaction_type == "use",
            models.StockTransaction.created_by == IMPORT_CREATED_BY,
        )
        .order_by(models.StockTransaction.id)
        .all()
    )
    links = {}
    if uses and batch.recipe_id is not None:
        for item_type, model in _RECIPE_INGREDIENT_MODELS.items():
            for name, stock_item_id in db.query(
                model.name, model.stock_item_id
            ).filter(
                model.recipe_id == batch.recipe_id,
                model.stock_item_id.isnot(None),
            ):
                links.setdefault(
                    (item_type, (name or "").strip().lower()), set()
                ).add(stock_item_id)
    return uses, links


def _import_rows(item_type: str, name, import_uses, links) -> list:
    """The import's ``use`` rows that are this ingredient of the batch.

    A ``use`` against a stock item of the same category that has the
    ingredient's name (any case), or that the batch's snapshot recipe links
    the ingredient to.
    """
    key = (name or "").strip().lower()
    linked = links.get((item_type, key), set())
    return [
        (row, item)
        for row, item in import_uses
        if item.category == item_type
        and ((item.name or "").lower() == key or item.id in linked)
    ]


def _covered_by_import(ingredient, name, import_uses, links) -> Optional[dict]:
    """The response entry for a line the import already used, or ``None``."""
    rows = _import_rows(ingredient.inventory_item_type, name, import_uses, links)
    if not rows:
        return None
    took = " and ".join(
        f"{_number(-(row.quantity or 0.0))} {row.unit} of {item.name}"
        for row, item in rows
    )
    return {
        **_line_ref(ingredient, name),
        "stock_transaction_ids": [row.id for row, _ in rows],
        "reason": (
            f"The Brewfather import already took {took} off the stock ledger "
            "for this batch, so this line was not consumed again and nothing "
            "was written for it. If the brew used more, record the "
            "difference as a stock use."
        ),
    }


def consume_ingredients(
    db: Session, batch_id: int, request: "schemas.ConsumeIngredientsRequest"
) -> dict:
    """
    Deduct ingredients from inventory for a batch.
    Creates batch_ingredients records and inventory_transactions.

    Raises ``BatchIdMismatch``, ``BatchNotFound``, ``InventoryItemNotFound``
    or ``InventoryItemNotInBatch`` before anything is written, so a refused
    request writes nothing; an unknown ``inventory_item_type`` is a
    ``ValueError``.

    The batch is always ``batch_id`` (the path). A line may leave its own
    ``batch_id`` out; if it sends one, it must be the same batch. Until #523
    a different id was accepted and silently ignored. The line's
    ``Inventory*`` row must be one of this batch's own (#577).

    **The stock ledger too (#222, first step).** Each consumed line also
    writes one ``use`` transaction against its stock item, with the batch on
    it, so the ledger's on-hand and the availability check (which reads the
    ledger) go down when a batch is brewed. Until now only the batch's own
    ``Inventory*`` copy went down, and the two never met. The
    ``InventoryTransaction`` stays as it was. A line whose
    ingredient has no matching stock item is consumed as before but left off
    the ledger, and listed under ``ledger_skipped`` with the reason.

    **Which stock item.** The one the line names (``stock_item_id``: the
    person's own choice in the list), else the one ``StockBook.find`` finds:
    the batch's links before the name. ``ChosenStockItemNotFound`` when the
    named one does not exist.

    **Enough stock is the ledger's question, and it is a warning (#577).**
    The old check read the batch's ``Inventory*`` copy of the recipe's stock
    level, which ``create_batch`` writes as 0.0 for a hop or misc with none
    recorded, so most hops and miscs were refused ("Available: 0.0") however
    much the ledger held. The check is gone. Whether there is enough is now
    read from the ledger, summed as the availability check sums it, less what
    earlier lines of the same request take. A line that takes the ledger
    below zero is still consumed and listed under ``ledger_warnings``: the
    brew already used the ingredient, the ledger accepts negative on-hand
    from every other use (``record_usage``, the Brewfather import), and a
    stock count is how a wrong figure is put right.

    **The batch's own row is not changed (#602).** The batch's
    ``Inventory*`` row also carries a "stock level", which is not one: it is
    whatever the recipe's ``inventory`` said, 0.0 for most hops and miscs,
    NULL for most fermentables, and a yeast row has no such column, so the
    old deduction wrote the yeast's planned ``amount``. Deducting from it
    took a hop or misc row to -50 for a 50 g addition (later floored at
    zero) and set a batch's yeast pitch to 0 once its packet was consumed.
    The stock is the ledger's, and the use is on it; nothing reads the copy.
    So the deduction is gone and the row keeps what ``create_batch`` copied.
    The ``InventoryTransaction`` is still written, with the quantity the
    line used as ``quantity_change``: it is one of the two records that say
    a line was consumed (``_consumption_records``) and what
    ``ingredient_tracking`` pairs with the line. Its ``quantity_before`` and
    ``quantity_after`` are the row's level, the same number, since the row
    did not move.

    **Once per ingredient line.** A ``batch_ingredients`` row is the record
    that a line (one ``Inventory*`` row of this batch) was consumed. A line
    that already has one -- a double tap, a retry, or the same line twice in
    one request -- is listed under ``already_consumed`` and writes nothing a
    second time: no ledger use and no legacy record. The batch row is locked first, so two consumes
    of the same batch run one after the other and the second sees the first.
    The Brewfather import's own ``batch_ingredients`` rows hold stock item
    ids, not ``Inventory*`` ids, and are not read as consumed lines
    (``_consumed_lines``, #586).

    **Not twice on a Brewfather-imported batch (#586).** The import wrote
    the batch's ``use`` rows itself for every ingredient Brewfather took off
    its inventory. A line the import already covered (``_covered_by_import``)
    is **skipped, not refused**: nothing is written for it -- no ledger use,
    no legacy record, no ``batch_ingredients`` row (the import's row
    already records the use, and a second would show twice in
    ``ingredient_tracking``) -- and it is listed under ``covered_by_import``
    with the import's ledger row ids and the reason. The other lines of the
    request are consumed as usual.
    """
    for index, ingredient in enumerate(request.ingredients):
        if ingredient.batch_id is not None and ingredient.batch_id != batch_id:
            raise BatchIdMismatch(
                f"ingredients[{index}].batch_id is {ingredient.batch_id}, but "
                f"the request is for batch {batch_id}. Leave batch_id out of "
                f"the line or send the batch id from the path."
            )

    batch = get_batch(db, batch_id)
    db.query(models.Batches.id).filter(
        models.Batches.id == batch_id
    ).with_for_update().first()

    # Every line is checked before anything is written.
    lines = []
    for ingredient in request.ingredients:
        inventory_model = get_inventory_model(ingredient.inventory_item_type)
        inventory_item = (
            db.query(inventory_model)
            .filter(inventory_model.id == ingredient.inventory_item_id)
            .first()
        )
        if not inventory_item:
            raise InventoryItemNotFound(
                f"Inventory item {ingredient.inventory_item_id} "
                f"of type {ingredient.inventory_item_type} not found"
            )
        name = getattr(inventory_item, "name", None)
        _belongs_to_batch(inventory_item, ingredient, name, batch_id)
        lines.append((ingredient, inventory_item, name))
    book = StockBook(db)
    for ingredient, _, name in lines:
        if ingredient.stock_item_id is not None and not book.has(
            ingredient.stock_item_id
        ):
            raise ChosenStockItemNotFound(
                f"Stock item {ingredient.stock_item_id}, chosen for {name!r}, "
                "was not found. Nothing was taken from stock."
            )

    consumed_before = _consumed_lines(db, batch_id)
    import_uses, import_links = _import_uses(db, batch)

    consumed_items = []
    transactions = []
    ledger_rows = []
    already_consumed = []
    ledger_skipped = []
    ledger_warnings = []
    covered_by_import = []
    links = BatchLinks(batch)

    for ingredient, inventory_item, name in lines:
        line_key = (ingredient.inventory_item_type, ingredient.inventory_item_id)
        if line_key in consumed_before:
            already_consumed.append(_line_ref(ingredient, name))
            continue
        covered = _covered_by_import(ingredient, name, import_uses, import_links)
        if covered is not None:
            covered_by_import.append(covered)
            continue
        consumed_before.add(line_key)

        # The stock ledger: the use, and whether it had enough (#577). The
        # book is lowered by each line that takes from it, so two lines of
        # one hop are checked against what the first left.
        if ingredient.stock_item_id is not None:
            match = book.chosen(ingredient.stock_item_id)
        else:
            match = links.find(book, ingredient.inventory_item_type, name)
        quantity, reason = _ledger_target(ingredient, name, match)
        if quantity is None:
            ledger_skipped.append({**_line_ref(ingredient, name), "reason": reason})
        else:
            stock_item = match.item
            available = book.on_hand(match.items, stock_item.default_unit)
            if round(available - quantity, _STOCK_DECIMALS) < 0:
                ledger_warnings.append(
                    _short_warning(ingredient, name, stock_item, available, quantity)
                )
            book.take(stock_item, quantity)
            ledger_row = _ledger_use(batch, ingredient, stock_item, quantity)
            db.add(ledger_row)
            ledger_rows.append(ledger_row)

        # Create batch_ingredient record
        batch_ingredient = models.BatchIngredient(
            batch_id=batch_id,
            inventory_item_id=ingredient.inventory_item_id,
            inventory_item_type=ingredient.inventory_item_type,
            quantity_used=ingredient.quantity_used,
            unit=ingredient.unit,
            created_at=utc_now(),
        )
        db.add(batch_ingredient)
        consumed_items.append(batch_ingredient)

        # The legacy record (#222 keeps it for now). The batch's row is not
        # deducted from (#602): its "stock level" is a copy of the recipe's,
        # 0.0 for most hops and miscs, and on a yeast row the deduction
        # wrote ``amount``, the batch's planned pitch. The record still says
        # what the line used; before and after are the row's level.
        current_stock = get_inventory_stock(inventory_item)
        if current_stock is not None:
            # Create transaction record
            transaction = models.InventoryTransaction(
                inventory_item_id=ingredient.inventory_item_id,
                inventory_item_type=ingredient.inventory_item_type,
                transaction_type="consumption",
                quantity_change=-ingredient.quantity_used,
                quantity_before=current_stock,
                quantity_after=current_stock,
                unit=ingredient.unit,
                reference_type="batch",
                reference_id=batch_id,
                notes=f"Consumed for batch {batch.batch_name}",
                created_at=utc_now(),
            )
            db.add(transaction)
            transactions.append(transaction)

    db.commit()

    if consumed_items or not (already_consumed or covered_by_import):
        message = "Ingredients consumed successfully"
    elif covered_by_import:
        message = (
            "Nothing consumed: every ingredient was already consumed for this "
            "batch or taken off the stock ledger by its Brewfather import"
        )
    else:
        message = (
            "Nothing consumed: every ingredient was already consumed for this batch"
        )
    return {
        "message": message,
        "batch_id": batch_id,
        "consumed_count": len(consumed_items),
        "transactions_created": len(transactions),
        "ledger_transactions_created": len(ledger_rows),
        "ledger_skipped": ledger_skipped,
        "ledger_warnings": ledger_warnings,
        "already_consumed": already_consumed,
        "covered_by_import": covered_by_import,
    }


def _pair_ledger_rows(lines, ledger_rows, import_line_ids) -> dict:
    """``{ledger row id: batch_ingredients row}`` for the rows that are a line's.

    Two writers put a batch's ``use`` on the ledger and a ``batch_ingredients``
    row beside it, so the same use is recorded twice and must be shown once:

    - ``consume_ingredients`` names the line at the end of the notes
      (``line_tag``); the line is the consumed one with that type and id.
    - The Brewfather import writes its ``batch_ingredients`` row with the
      *stock item's* id as ``inventory_item_id`` and the same quantity and
      unit as the ``use``; the line is the first unpaired import row that
      agrees on all four.

    ``import_line_ids`` (``_import_line_ids``) says which rows are the
    import's. Each kind of ``use`` is paired only with its own kind of row
    (#598): the two id sequences are unrelated, so an import row and a
    consumed line can share a ``(type, id)``, and the first of them in id
    order used to take whichever ``use`` came along.

    Any other ``use`` with the batch on it (``POST /inventory/usage``) has no
    line and is left out of the result.
    """
    by_key = {}
    for line in lines:
        kind = "import" if line.id in import_line_ids else "consumption"
        by_key.setdefault(
            (kind, line.inventory_item_type, line.inventory_item_id), []
        ).append(line)
    taken = set()
    paired = {}

    def take(candidates):
        for line in candidates:
            if line.id not in taken:
                taken.add(line.id)
                return line
        return None

    for row, stock_item in ledger_rows:
        line = None
        if row.created_by == CONSUMPTION_CREATED_BY:
            match = _LINE_TAG.search(row.notes or "")
            if match:
                line = take(
                    by_key.get(
                        ("consumption", match.group(1), int(match.group(2))), ()
                    )
                )
        elif row.created_by == IMPORT_CREATED_BY:
            line = take(
                candidate
                for candidate in by_key.get(
                    ("import", stock_item.category, row.stock_item_id), ()
                )
                if abs(candidate.quantity_used - abs(row.quantity or 0.0)) < 1e-9
                and (candidate.unit or "") == (row.unit or "")
            )
        if line is not None:
            paired[row.id] = line
    return paired


def ingredient_tracking(
    db: Session, batch_id: int
) -> "schemas.IngredientTrackingResponse":
    """
    Get ingredient consumption tracking for a batch.
    Returns consumed ingredients and related transactions.

    ``consumed_ingredients`` and ``transactions`` are the legacy records, as
    before. Since #577 the stock ledger's ``use`` rows for the batch are here
    too (``ledger_transactions``), and ``consumption`` is the one list to read:
    **one entry per use**, never two for the same one.

    A line consumed through ``consume_ingredients`` since #222 is in three
    places -- its ``batch_ingredients`` row, its ``InventoryTransaction`` and
    its ledger ``use`` -- and is one entry, carrying the ids of the other two.
    The ledger row is paired with its line by ``_pair_ledger_rows``; the
    legacy transaction by type and id, in order, among consumed lines only.
    An imported batch's rows are the import's or consumption's
    (``_import_line_ids``), and each kind of record is paired only with its
    own kind of row (#598), so an import row whose stock item id equals a
    consumed line's ``Inventory*`` id no longer takes that line's records.
    An import row is named by its stock item. A ledger ``use`` that is no
    line's (one recorded with the batch on ``POST /inventory/usage``) is an
    entry of its own, ``source="ledger"``. Quantities are not summed across
    the two records, so nothing is counted twice.
    """
    batch = get_batch(db, batch_id)

    # Get batch ingredients
    batch_ingredients = (
        db.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .order_by(models.BatchIngredient.id)
        .all()
    )

    # Get related transactions
    transactions = (
        db.query(models.InventoryTransaction)
        .filter(
            models.InventoryTransaction.reference_type == "batch",
            models.InventoryTransaction.reference_id == batch_id,
        )
        .order_by(models.InventoryTransaction.id)
        .all()
    )

    ledger_rows = (
        db.query(models.StockTransaction, models.StockItem)
        .join(
            models.StockItem,
            models.StockTransaction.stock_item_id == models.StockItem.id,
        )
        .filter(
            models.StockTransaction.batch_id == batch_id,
            models.StockTransaction.transaction_type == "use",
        )
        .order_by(models.StockTransaction.id)
        .all()
    )

    import_ids = _import_line_ids(db, batch_id, batch_ingredients)
    paired = _pair_ledger_rows(batch_ingredients, ledger_rows, import_ids)
    ledger_of_line = {line.id: row_id for row_id, line in paired.items()}
    ledger_by_id = {row.id: (row, item) for row, item in ledger_rows}

    # Only consumption writes an ``InventoryTransaction``, so only its lines
    # are paired with one (#598): an import row on the same ``(type, id)``
    # comes first in id order and used to take it.
    legacy_by_key = {}
    for txn in transactions:
        legacy_by_key.setdefault(
            (txn.inventory_item_type, txn.inventory_item_id), []
        ).append(txn)

    consumed_lines = [line for line in batch_ingredients if line.id not in import_ids]
    names = _inventory_names(db, batch_id, consumed_lines)
    stock_names = _stock_names(
        db, [line for line in batch_ingredients if line.id in import_ids]
    )

    consumption = []
    for line in batch_ingredients:
        key = (line.inventory_item_type, line.inventory_item_id)
        legacy_txn = None
        if line.id in import_ids:
            names_of_kind = stock_names
        else:
            names_of_kind = names
            legacy = legacy_by_key.get(key)
            legacy_txn = legacy.pop(0) if legacy else None
        ledger = ledger_by_id.get(ledger_of_line.get(line.id))
        row, item = ledger if ledger else (None, None)
        consumption.append(
            schemas.ConsumptionEntry(
                source="both" if row is not None else "legacy",
                inventory_item_type=line.inventory_item_type,
                inventory_item_id=line.inventory_item_id,
                name=(
                    item.name
                    if item is not None and row.created_by != CONSUMPTION_CREATED_BY
                    else names_of_kind.get(key) or (item.name if item else None)
                ),
                quantity_used=line.quantity_used,
                unit=line.unit,
                consumed_at=line.created_at,
                batch_ingredient_id=line.id,
                inventory_transaction_id=legacy_txn.id if legacy_txn else None,
                stock_transaction_id=row.id if row else None,
                stock_item_id=item.id if item else None,
                stock_quantity=row.quantity if row else None,
                stock_unit=row.unit if row else None,
            )
        )
    for row, item in ledger_rows:
        if row.id in paired:
            continue
        consumption.append(
            schemas.ConsumptionEntry(
                source="ledger",
                inventory_item_type=item.category,
                inventory_item_id=None,
                name=item.name,
                quantity_used=-(row.quantity or 0.0),
                unit=row.unit,
                consumed_at=row.transaction_date,
                stock_transaction_id=row.id,
                stock_item_id=item.id,
                stock_quantity=row.quantity,
                stock_unit=row.unit,
            )
        )

    return schemas.IngredientTrackingResponse(
        batch_id=batch_id,
        batch_name=batch.batch_name,
        consumed_ingredients=batch_ingredients,
        transactions=transactions,
        ledger_transactions=[
            schemas.BatchLedgerUse(
                id=row.id,
                stock_item_id=item.id,
                stock_item_name=item.name,
                quantity=row.quantity,
                unit=row.unit,
                transaction_date=row.transaction_date,
                notes=row.notes,
                created_by=row.created_by,
            )
            for row, item in ledger_rows
        ],
        consumption=consumption,
    )


def _inventory_names(db: Session, batch_id: int, lines) -> dict:
    """``{(type, id): name}`` of this batch's ``Inventory*`` rows the lines name.

    Only this batch's rows: the Brewfather import's lines hold a stock item's
    id in ``inventory_item_id``, which may also be some ``Inventory*`` row's.
    """
    ids_by_type = {}
    for line in lines:
        ids_by_type.setdefault(line.inventory_item_type, set()).add(
            line.inventory_item_id
        )
    names = {}
    for item_type, ids in ids_by_type.items():
        try:
            model = get_inventory_model(item_type)
        except ValueError:
            continue
        for item_id, name in db.query(model.id, model.name).filter(
            model.id.in_(ids), model.batch_id == batch_id
        ):
            names[(item_type, item_id)] = name
    return names


def _stock_names(db: Session, import_lines) -> dict:
    """``{(category, id): name}`` of the stock items the import's lines name.

    An import row's ``inventory_item_id`` is a stock item's id (#586), so
    its name is the stock item's, never the batch's ``Inventory*`` row that
    happens to have the same id (#598).
    """
    ids = {line.inventory_item_id for line in import_lines}
    if not ids:
        return {}
    return {
        (category, item_id): name
        for item_id, category, name in db.query(
            models.StockItem.id, models.StockItem.category, models.StockItem.name
        ).filter(models.StockItem.id.in_(ids))
    }


# Grams per unit, for the mass units a stock transaction can be written in.
_GRAMS_PER_UNIT = {
    "mg": 0.001,
    "g": 1.0,
    "kg": 1000.0,
    "oz": 28.349523125,
    "lb": 453.59237,
}

# The unit a recipe ``amount`` is stored in, per ingredient type: what
# ``recipe_availability`` compares in and labels its answer with. Hops are
# grams since #113 (the BeerXML import converts kg to g, and live's ledger
# writes hops in g); fermentables are kilograms. Yeasts and miscs have no
# single unit (packages, grams, ml) and keep the "g" label they always had: a
# misc's weights are converted into it, what is not a weight is counted as
# written, and yeasts are not converted at all.
RECIPE_AMOUNT_UNIT = {"hop": "g", "fermentable": "kg", "yeast": "g", "misc": "g"}

# Millilitres per unit, for the volumes a stock item can be counted in.
_MILLILITRES_PER_UNIT = {"ml": 1.0, "l": 1000.0}


def convert_mass(
    quantity: float, from_unit: Optional[str], to_unit: str
) -> Optional[float]:
    """``quantity`` in ``from_unit`` expressed in ``to_unit``, or ``None``.

    ``None`` when either unit is not a mass unit this knows (ml, pkg, no unit
    at all), so the caller decides what an unconvertible quantity means.
    """
    src = _GRAMS_PER_UNIT.get((from_unit or "").strip().lower())
    dst = _GRAMS_PER_UNIT.get((to_unit or "").strip().lower())
    if src is None or dst is None:
        return None
    return quantity * src / dst


# --------------------------------------------------------------------------
# Which stock item is this ingredient
# --------------------------------------------------------------------------
#
# One rule, for the availability check of a recipe, the planning cards and the
# list on brew day (``batch_stock``), and what a brew takes
# (``consume_ingredients``). Until this the name was the only match, so malt
# bought as a shop's product, and named after it, was "missing" for the
# ingredient it was bought for.


def name_key(name: Optional[str]) -> str:
    """A name as it is compared: any case, any spacing."""
    return " ".join((name or "").split()).casefold()


class StockMatch(NamedTuple):
    """The stock an ingredient is."""

    #: What a use is taken from.
    item: "models.StockItem"
    #: Everything that counts as on hand: more than one when two items have
    #: the name, or are of the product.
    items: list
    #: Why: "chosen", "product" (the batch's link to a shop's product),
    #: "recipe" (the recipe's link to a stock item) or "name".
    matched_by: str


class StockBook:
    """The stock items and what the ledger holds of each, read once.

    Read on first use, for one request: the callers ask about every
    ingredient of a batch or recipe.
    """

    def __init__(self, db: Session):
        self._db = db
        self._items = None
        self._held = {}

    def _load(self) -> dict:
        if self._items is None:
            self._items = {
                item.id: item
                for item in self._db.query(models.StockItem).order_by(
                    models.StockItem.id
                )
            }
            for item_id, unit, quantity in self._db.query(
                models.StockTransaction.stock_item_id,
                models.StockTransaction.unit,
                func.coalesce(func.sum(models.StockTransaction.quantity), 0.0),
            ).group_by(
                models.StockTransaction.stock_item_id, models.StockTransaction.unit
            ):
                self._held.setdefault(item_id, []).append((unit, float(quantity)))
        return self._items

    def has(self, item_id: int) -> bool:
        return item_id in self._load()

    def on_hand(self, items, unit: Optional[str] = None) -> float:
        """What the ledger holds of ``items`` together, in ``unit``.

        A quantity that cannot be turned into ``unit`` is counted as written,
        and without ``unit`` nothing is converted.
        """
        self._load()
        total = 0.0
        for item in items:
            for row_unit, quantity in self._held.get(item.id, ()):
                converted = None
                if unit is not None:
                    converted = ledger_quantity(quantity, row_unit, unit)
                total += quantity if converted is None else converted
        return total

    def take(self, item, quantity: float) -> None:
        """Lower what ``on_hand`` answers for ``item`` by a use of it."""
        self._load()
        self._held.setdefault(item.id, []).append((item.default_unit, -quantity))

    def _match(self, items, matched_by: str) -> Optional[StockMatch]:
        """``items`` as a match, the fullest first: an emptied "Citra" from an
        old order must not be what the next brew takes from while a new one is
        full. The oldest when they hold the same."""
        if not items:
            return None
        ordered = sorted(items, key=lambda i: (-self.on_hand([i], "g"), i.id))
        return StockMatch(ordered[0], ordered, matched_by)

    def chosen(self, item_id: int) -> Optional[StockMatch]:
        """The stock item the person picked for the line, whatever it is."""
        item = self._load().get(item_id)
        return self._match([item] if item is not None else [], "chosen")

    def find(
        self,
        item_type: str,
        name: Optional[str],
        *,
        product_id: Optional[int] = None,
        recipe_item_id: Optional[int] = None,
    ) -> Optional[StockMatch]:
        """The stock an ingredient is, or ``None``: the link before the name.

        1. the stock item of the shop's product linked to it for this batch;
        2. the stock item the recipe links it to;
        3. a stock item of its category with exactly its name.

        A link counts while its stock item is in use: one the brewer retired
        (``is_active`` false) is passed over, and found by its name only when
        nothing else has it.
        """
        in_use = [i for i in self._load().values() if i.is_active is not False]
        if product_id is not None:
            match = self._match(
                [i for i in in_use if i.product_id == product_id], "product"
            )
            if match:
                return match
        if recipe_item_id is not None:
            match = self._match([i for i in in_use if i.id == recipe_item_id], "recipe")
            if match:
                return match
        key = name_key(name)
        if not key:
            return None
        named = [
            i
            for i in self._load().values()
            if i.category == item_type and name_key(i.name) == key
        ]
        return self._match(
            [i for i in named if i.is_active is not False] or named, "name"
        )

    def balance(self, item_type: str, match: Optional[StockMatch]) -> float:
        """What is on hand of ``match``, as a recipe counts ``item_type``."""
        if match is None:
            return 0.0
        unit = None if item_type == "yeast" else RECIPE_AMOUNT_UNIT[item_type]
        return self.on_hand(match.items, unit)


class BatchLinks:
    """What a batch links its ingredients to, by kind and name.

    ``batches.ingredient_sourcing`` has the shop's product (saved by the
    planning card's link and when an ingredient is put on the shopping list
    from it), and the batch's copy of the recipe keeps the recipe's own links
    to stock items. The batch's come first in ``StockBook.find``: they were
    made for this brew.
    """

    def __init__(self, batch):
        self._products = {
            (item_type, name_key(name)): product_id
            for item_type, bucket in (batch.ingredient_sourcing or {}).items()
            for name, product_id in (bucket or {}).items()
        }
        self._recipe = {}
        recipe = batch.recipe
        for item_type, rows in (
            (
                ("hop", recipe.hops),
                ("fermentable", recipe.fermentables),
                ("yeast", recipe.yeasts),
                ("misc", recipe.miscs),
            )
            if recipe is not None
            else ()
        ):
            for row in rows:
                if row.stock_item_id is not None:
                    self._recipe.setdefault(
                        (item_type, name_key(row.name)), row.stock_item_id
                    )

    def find(self, book: StockBook, item_type: str, name) -> Optional[StockMatch]:
        key = (item_type, name_key(name))
        return book.find(
            item_type,
            name,
            product_id=self._products.get(key),
            recipe_item_id=self._recipe.get(key),
        )


def matching_stock_item(
    db: Session, item_type: str, item_name: Optional[str]
) -> Optional["models.StockItem"]:
    """The stock item with this name and category, or ``None``."""
    match = StockBook(db).find(item_type, item_name)
    return match.item if match else None


def total_on_hand(
    db: Session, item_type: str, item_name: str, unit: Optional[str] = None
) -> float:
    """What the ledger holds under a name, over every stock item that has it.

    With ``unit``, each transaction's quantity is converted into that unit
    first, so a 0.1 kg purchase and a 50 g purchase of one hop are 150 g, not
    50.1 (#523). A quantity that cannot be is counted as written, as is every
    quantity without ``unit``.
    """
    book = StockBook(db)
    match = book.find(item_type, item_name)
    return book.on_hand(match.items, unit) if match else 0.0


# --------------------------------------------------------------------------
# The batch's ingredients and their stock: planning, brew day, and undo
# --------------------------------------------------------------------------

_DISPLAY_UNIT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]+)\s*$")


def _line_unit(item_type: str, row) -> Optional[str]:
    """The unit a batch row's ``amount`` is in, or ``None`` when nothing says.

    Hops are grams and fermentables kilograms. A yeast is grams or packs by
    ``amount_is_weight``, as the recipe editor writes it; less than one of
    either is a BeerXML amount in kilograms or litres, which is neither. A
    misc's unit is only in its display text ("14 g").
    """
    if item_type in ("hop", "fermentable"):
        return RECIPE_AMOUNT_UNIT[item_type]
    if item_type == "yeast":
        if row.amount is not None and row.amount < 1:
            return None
        return "g" if row.amount_is_weight else "pkg"
    shown = _DISPLAY_UNIT.match(row.display_amount or "")
    if shown and row.amount is not None:
        if abs(float(shown.group(1).replace(",", ".")) - row.amount) < 0.01:
            return shown.group(2)
    return "g" if row.amount_is_weight else None


def _consumption_of(db: Session, batch_id: int) -> dict:
    """``{(type, id): rows}`` of what ``consume_ingredients`` wrote, per line.

    ``rows`` has ``lines`` (``batch_ingredients``), ``uses`` (the ledger's
    ``use`` rows by their line tag, with the stock item) and ``legacy``
    (``InventoryTransaction``). The Brewfather import's rows are not here.
    """
    lines = (
        db.query(models.BatchIngredient)
        .filter(models.BatchIngredient.batch_id == batch_id)
        .order_by(models.BatchIngredient.id)
        .all()
    )
    import_ids = _import_line_ids(db, batch_id, lines)
    found = {}
    for line in lines:
        if line.id not in import_ids:
            found.setdefault(
                (line.inventory_item_type, line.inventory_item_id),
                SimpleNamespace(lines=[], uses=[], legacy=[]),
            ).lines.append(line)
    for use, item in (
        db.query(models.StockTransaction, models.StockItem)
        .join(
            models.StockItem,
            models.StockTransaction.stock_item_id == models.StockItem.id,
        )
        .filter(
            models.StockTransaction.batch_id == batch_id,
            models.StockTransaction.transaction_type == "use",
            models.StockTransaction.created_by == CONSUMPTION_CREATED_BY,
        )
        .order_by(models.StockTransaction.id)
    ):
        tag = _LINE_TAG.search(use.notes or "")
        rows = found.get((tag.group(1), int(tag.group(2)))) if tag else None
        if rows is not None:
            rows.uses.append((use, item))
    for record in db.query(models.InventoryTransaction).filter(
        models.InventoryTransaction.reference_type == "batch",
        models.InventoryTransaction.reference_id == batch_id,
        models.InventoryTransaction.transaction_type == "consumption",
    ):
        rows = found.get((record.inventory_item_type, record.inventory_item_id))
        if rows is not None:
            rows.legacy.append(record)
    return found


def _stock_item_of(book: StockBook, match) -> Optional["schemas.BatchStockItem"]:
    """``match``'s stock item as ``batch_stock`` names it."""
    if match is None:
        return None
    item = match.item
    return schemas.BatchStockItem(
        id=item.id,
        name=item.name,
        unit=item.default_unit,
        on_hand=round(book.on_hand([item], item.default_unit), _STOCK_DECIMALS),
    )


def batch_stock(db: Session, batch_id: int) -> List["schemas.BatchStockLine"]:
    """Each of the batch's ingredients with its stock, and whether it was taken.

    What the planning cards show as on hand and what the list on brew day
    offers to take. A juice, measured in litres, is not kept in stock and is
    left out, as is an ingredient whose amount was set to nothing.
    """
    batch = get_batch(db, batch_id)
    book = StockBook(db)
    links = BatchLinks(batch)
    consumed = _consumption_of(db, batch_id)
    import_uses, import_links = _import_uses(db, batch)

    answer = []
    for item_type, rows in (
        ("fermentable", batch.inventory_fermentables),
        ("hop", batch.inventory_hops),
        ("misc", batch.inventory_miscs),
        ("yeast", batch.inventory_yeasts),
    ):
        for row in sorted(rows, key=lambda r: r.id):
            if item_type == "fermentable" and row.amount_is_weight is False:
                continue
            taken = consumed.get((item_type, row.id))
            if row.amount == 0 and taken is None:
                continue
            match = links.find(book, item_type, row.name)
            status, taken_info = "open", None
            if taken is not None:
                status = "taken"
                taken_info = schemas.BatchStockTaken(
                    quantity=sum(line.quantity_used for line in taken.lines),
                    unit=taken.lines[-1].unit,
                    stock_item_name=taken.uses[-1][1].name if taken.uses else None,
                )
            else:
                imported = _import_rows(item_type, row.name, import_uses, import_links)
                if imported:
                    use, item = imported[0]
                    status = "imported"
                    taken_info = schemas.BatchStockTaken(
                        quantity=-sum(u.quantity or 0.0 for u, _ in imported),
                        unit=use.unit,
                        stock_item_name=item.name,
                    )
            answer.append(
                schemas.BatchStockLine(
                    inventory_item_type=item_type,
                    inventory_item_id=row.id,
                    name=row.name,
                    amount=row.amount,
                    unit=_line_unit(item_type, row),
                    on_hand=round(book.balance(item_type, match), _STOCK_DECIMALS),
                    stock_item=_stock_item_of(book, match),
                    matched_by=match.matched_by if match else None,
                    status=status,
                    taken=taken_info,
                )
            )
    return answer


def return_ingredients(
    db: Session, batch_id: int, request: "schemas.ReturnIngredientsRequest"
) -> dict:
    """Undo ``consume_ingredients`` for the lines named; commit.

    The records the consumption wrote are removed, all three kinds together
    (``batch_ingredients``, the legacy transaction, the ledger ``use``), so
    the stock is as it was and the line can be taken again. Removed and not
    written against: the use did not happen, and an opposite row would count
    it in the cost report and as a use of the batch.

    Only what this batch's consumption wrote. A line that was not taken, or
    that the Brewfather import took, is listed under ``not_taken``.
    """
    batch = get_batch(db, batch_id)
    db.query(models.Batches.id).filter(
        models.Batches.id == batch.id
    ).with_for_update().first()
    consumed = _consumption_of(db, batch_id)
    returned, not_taken = [], []
    for line in request.ingredients:
        key = (line.inventory_item_type, line.inventory_item_id)
        rows = consumed.pop(key, None)
        entry = {"inventory_item_type": key[0], "inventory_item_id": key[1]}
        if rows is None:
            not_taken.append(entry)
            continue
        for record in (*rows.lines, *(use for use, _ in rows.uses), *rows.legacy):
            db.delete(record)
        returned.append(entry)
    db.commit()
    return {
        "batch_id": batch_id,
        "returned_count": len(returned),
        "returned": returned,
        "not_taken": not_taken,
    }


def availability_entry(
    item_id: int,
    item_type: str,
    name: str,
    available_qty: float,
    required_qty: float,
    unit: str,
) -> "schemas.InventoryAvailability":
    """Create an inventory availability response"""
    is_available = available_qty >= required_qty
    warning_level = None

    if not is_available:
        warning_level = "out_of_stock"
    elif available_qty < required_qty * 1.5:  # Less than 1.5x required
        warning_level = "low_stock"

    return schemas.InventoryAvailability(
        inventory_item_id=item_id,
        inventory_item_type=item_type,
        name=name,
        available_quantity=available_qty,
        required_quantity=required_qty,
        unit=unit,
        is_available=is_available,
        warning_level=warning_level,
    )


def recipe_availability(
    db: Session, recipe_id: int
) -> List["schemas.InventoryAvailability"]:
    """
    Check inventory availability for a recipe's ingredients.
    Returns availability status for each ingredient.

    An ingredient's stock is found as for a batch (``StockBook.find``): the
    stock item the recipe links it to, then its name.
    """
    # Get recipe with ingredients
    recipe = (
        db.query(models.Recipes)
        .options(
            joinedload(models.Recipes.hops),
            joinedload(models.Recipes.fermentables),
            joinedload(models.Recipes.yeasts),
            joinedload(models.Recipes.miscs),
        )
        .filter(models.Recipes.id == recipe_id)
        .first()
    )

    if not recipe:
        raise RecipeNotFound()

    availability = []
    book = StockBook(db)

    # Hops first, then fermentables, yeasts, miscs: the order this has always
    # answered in. Hop amounts are grams (#113); this labelled them "kg" until
    # #523, and now also converts the ledger into the recipe unit.
    for item_type, rows in (
        ("hop", recipe.hops),
        ("fermentable", recipe.fermentables),
        ("yeast", recipe.yeasts),
        ("misc", recipe.miscs),
    ):
        for row in rows:
            # A cider's juice is measured in litres and is not kept in stock
            # (docs/beverage-types.md): it has no stock to be short of, and
            # its litres are not the kilograms this answers in.
            if item_type == "fermentable" and row.amount_is_weight is False:
                continue
            availability.append(
                availability_entry(
                    row.id,
                    item_type,
                    row.name,
                    book.balance(
                        item_type,
                        book.find(
                            item_type, row.name, recipe_item_id=row.stock_item_id
                        ),
                    ),
                    row.amount or 0,
                    RECIPE_AMOUNT_UNIT[item_type],
                )
            )

    return availability
