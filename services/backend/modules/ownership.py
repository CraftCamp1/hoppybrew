"""Who a recipe, a batch or a profile belongs to (#444, #447).

#444 gave ``recipes`` and ``batches`` an ``owner_id``; #447 gave the same
column to the four profile tables -- equipment, mash, water, fermentation.
:data:`OWNED_TABLES` is the one list of the six, and every operation here
reads it, because a rule copied into several endpoints is a rule that drifts:

* resolving a target user id to a real account (reassignment, adoption);
* reassigning one row (``PATCH /<thing>/{id}/owner``, admin only);
* counting what an account owns, which is what ``DELETE /users/{id}`` refuses
  on and what adoption reports;
* adopting the rows that predate the column.

Keeping a batch and its ``is_batch`` recipe snapshot on the same owner is the
batch router's job (``set_batch_owner``), because only it knows the pair.

**Inventory and the stock ledgers are deliberately not in the list** (#447): a
hop in a jar belongs to the install, not to a person, and per-owner stock would
make the shopping list wrong.

Not to be confused with ``modules/recipe_ownership.py``, which is about which
*library rows* (water, styles) a recipe owns -- a different sense of the word
that predates this one.

Nor with ``stock_transactions.created_by`` (#446), which is free text and not
an account: it names who or what wrote a ledger row -- a process, or the
username of whoever saved a stock count -- and is described where it is
defined. Two more ``created_by`` columns that nothing wrote are gone:
``beer_styles.created_by`` (an integer that only looked like a user reference,
``0081``) and ``inventory_transactions.created_by`` (``0088``).
"""

from typing import Dict, Iterable, Mapping, NamedTuple, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import Database.Models as models


class OwnedTable(NamedTuple):
    """One table that carries ``owner_id``, and how a refusal names its rows."""

    key: str
    model: type
    singular: str
    plural: str


# The order is the order a refusal names them in: the brewer's records first.
OWNED_TABLES: Tuple[OwnedTable, ...] = (
    OwnedTable("recipes", models.Recipes, "recipe", "recipes"),
    OwnedTable("batches", models.Batches, "batch", "batches"),
    OwnedTable(
        "equipment_profiles",
        models.EquipmentProfiles,
        "equipment profile",
        "equipment profiles",
    ),
    OwnedTable("mash_profiles", models.MashProfiles, "mash profile", "mash profiles"),
    OwnedTable(
        "water_profiles", models.WaterProfiles, "water profile", "water profiles"
    ),
    OwnedTable(
        "fermentation_profiles",
        models.FermentationProfiles,
        "fermentation profile",
        "fermentation profiles",
    ),
)

# What #444 shipped, and what ``POST /users/{id}/adopt-unowned`` still adopts.
RECORD_TABLES = OWNED_TABLES[:2]
# What #447 added, adopted by ``POST /users/{id}/adopt-unowned-profiles``.
PROFILE_TABLES = OWNED_TABLES[2:]


def resolve_owner(db: Session, owner_id: Optional[int]) -> Optional[int]:
    """Validate an owner id a caller supplied, or raise 404.

    ``None`` is a legitimate value and passes straight through: it un-owns the
    row, which is the only way back to "Unassigned".

    Checked rather than trusted because the column is only ``RESTRICT`` on
    delete -- an id that never existed would otherwise reach the database as
    an integrity error and surface as a 409 about "existing data", which is
    both wrong and unhelpful when what happened is that there is no such user.
    """
    if owner_id is None:
        return None
    exists = db.query(models.Users.id).filter(models.Users.id == owner_id).first()
    if not exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No user with id {owner_id}",
        )
    return owner_id


def reassign(
    db: Session, model, row_id: int, owner_id: Optional[int], not_found: str
):
    """Set one row's owner, or raise 404. Returns the row. Caller commits.

    The body of every ``PATCH /<profile>/{id}/owner`` (#447). A row that does
    not exist is a 404 with the router's own wording; an owner that does not
    exist is :func:`resolve_owner`'s 404; ``None`` un-owns.
    """
    row = db.query(model).filter(model.id == row_id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found)
    row.owner_id = resolve_owner(db, owner_id)
    return row


def owned_counts(db: Session, user_id: int) -> Dict[str, int]:
    """``{table key: rows}`` owned by ``user_id``, for every owned table.

    Counts **every** recipe row, batch snapshots included. They are what the
    account owns, and a delete that stranded 34 snapshots while reporting 36
    recipes would be refusing on a number the brewer cannot reconcile with
    anything on screen.
    """
    return {
        table.key: db.query(table.model.id)
        .filter(table.model.owner_id == user_id)
        .count()
        for table in OWNED_TABLES
    }


def describe_owned(counts: Mapping[str, int]) -> str:
    """"36 recipes, 34 batches and 2 water profiles", for a refusal the brewer reads.

    Tables with nothing in them are left out, so the common case still reads
    "36 recipes and 34 batches".
    """
    parts = [
        f"{counts[table.key]} {table.singular if counts[table.key] == 1 else table.plural}"
        for table in OWNED_TABLES
        if counts.get(table.key)
    ]
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _adopt(db: Session, user_id: int, tables: Iterable[OwnedTable]) -> Dict[str, int]:
    """Give every unowned row of ``tables`` to ``user_id``. Caller commits.

    Idempotent by construction -- it only ever matches ``owner_id IS NULL``,
    so a second run assigns nothing. It does not touch a row that already has
    an owner, so it can never quietly move somebody else's recipe or kettle.

    **``updated_at`` is held still on purpose**, on every table that has one
    (batches, recipes since ``0081``, water and fermentation profiles). Each
    is declared with an ``onupdate``, and SQLAlchemy fires a column's
    ``onupdate`` on a bulk ``Query.update()`` as readily as on a single row --
    so the first version of this stamped all 34 of live's batches as modified
    today while claiming to change one column. Recording who a row has
    belonged to all along is bookkeeping, not an edit somebody made, and a
    "last updated" that says today about a beer brewed in 2021 is simply
    false. Assigning the column its own value overrides the default and
    leaves it alone. (Caught by ``tools/db_snapshot.sh``, not by a test --
    the migration proof is the thing that sees a column nobody was looking
    at.)
    """
    adopted = {}
    for table in tables:
        values = {table.model.owner_id: user_id}
        updated_at = getattr(table.model, "updated_at", None)
        if updated_at is not None:
            values[updated_at] = updated_at
        adopted[table.key] = (
            db.query(table.model)
            .filter(table.model.owner_id.is_(None))
            .update(values, synchronize_session=False)
        )
    return adopted


def adopt_unowned(db: Session, user_id: int) -> Tuple[int, int]:
    """Give every unowned recipe and batch to ``user_id``. Returns the counts.

    This is how an install that predates #444 says who its existing data
    belongs to, and it is deliberately **not** in the migration: the app is
    being prepared for open source (#360), so a username cannot be baked into
    the chain, and a data step that can be re-run after the fact is safer than
    one welded to a schema change that cannot. A second run answers ``(0, 0)``.

    Recipes and batches only, as it always was: the users page that calls it
    says so in its confirmation. Profiles have their own step,
    :func:`adopt_unowned_profiles`.

    Caller commits.
    """
    adopted = _adopt(db, user_id, RECORD_TABLES)
    return adopted["recipes"], adopted["batches"]


def adopt_unowned_profiles(db: Session, user_id: int) -> Dict[str, int]:
    """Give every unowned equipment, mash, water and fermentation profile to
    ``user_id`` (#447). Returns ``{table key: rows}``. Caller commits.

    The same step as :func:`adopt_unowned`, for the same reasons, over the
    four tables ``0086_profile_owners`` gave an owner. It adopts *every*
    unowned profile, the seeded default water profiles included: the rule is
    "``owner_id IS NULL``", the same as for recipes, and a narrower one would
    be a second rule to remember. Run it again with another user and it
    assigns nothing; reassign one row with ``PATCH /<profile>/{id}/owner``.
    """
    return _adopt(db, user_id, PROFILE_TABLES)
