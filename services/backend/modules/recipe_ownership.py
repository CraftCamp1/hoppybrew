"""What a recipe actually owns, and what it merely came with (#411, T8).

"Owns" here is about *rows*, not people: which library rows go with a recipe
when it is deleted. Which *account* a recipe belongs to is ``owner_id`` and
``modules/ownership.py`` (#444, #446).

A recipe has ten ``cascade="all, delete-orphan"`` relationships. Six of them
are not ingredients, and until this module existed ``db.delete(recipe)`` took
all six -- which quietly emptied the brewer's equipment, water and style
libraries, and blanked the profiles other batches had picked.

The dividing line is not a judgement call. It is one question:

    **does a GET endpoint list this row outside its recipe?**

``GET /equipment``, ``GET /water-profiles``, ``GET /styles`` and
``GET /style_guidelines`` are unfiltered selects over the whole table, and the
batch planning card's equipment and water pickers read the first two. So those
rows are in a library the brewer can see; their ``recipe_id`` is **import
provenance, not ownership** -- the BeerXML/Brewfather importer attached
whatever profile it found in the file to the recipe it was importing.

``recipe_versions`` and ``recipe_attachments`` fail that test and are also
``NOT NULL`` on ``recipe_id``, so they cannot be detached even in principle. A
version history and an uploaded file have no meaning without their recipe, and
``delete_recipe`` has always taken them.

Why this is a module and not a function in one of the two routers: both
``DELETE /batches/{id}`` (through the ``is_batch`` copy) and
``DELETE /recipes/{id}`` delete a recipe, and the two had already drifted once.
One rule, imported twice, cannot drift again.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

import Database.Models as models
from logger_config import get_logger

logger = get_logger(__name__)


# The library tables, in the order they are detached. Each one is listed in
# full by its own endpoint; see the module docstring for the test that settles
# membership, and keep the two in step if a table is added.
#
# ``EquipmentProfiles`` was the first entry here and is no longer in it (#451).
# Not because the rule changed its mind about equipment -- it is a library row,
# exactly as this module always said -- but because the schema now agrees:
# ``equipment.recipe_id`` is gone and the link runs the right way round as
# ``recipes.equipment_id``, ``ON DELETE SET NULL``. There is nothing left to
# detach, and the database enforces what this function used to have to
# remember. The remaining three still carry ``recipe_id`` and still need it.
DETACHED_FROM_A_DELETED_RECIPE = (
    models.WaterProfiles,
    models.Styles,
    models.StyleGuidelines,
)


def detach_library_rows(db: Session, recipe) -> dict:
    """Keep the library when a recipe goes. Returns ``{table: rows}``.

    Measured on a restore of live before this existed: deleting archived batch
    31 deleted ``equipment`` id 2, a 70 L pot -- **21 of the 40
    library equipment profiles are owned by ``is_batch`` copies** -- and
    blanked ``equipment_id`` on **13 batches**, including batch 34, which is
    brewing. Nothing warned, because ``batches.equipment_id`` and the three
    water columns are all ``ON DELETE SET NULL``: the other batches' fields
    just went empty. The response was ``200 Batch deleted successfully``.
    ``styles`` is in it too -- 33 of its 61 rows are copy-owned.

    **Every such row is detached, not only the ones somebody is using.** A rule
    that spared a profile only while it happened to be picked would make
    deleting the same batch safe on Monday and destructive on Tuesday -- the
    same invisible coupling that caused this.

    It cannot accumulate anything, which is the part worth checking before
    claiming it. ``create_batch`` copies the scalar recipe fields and the four
    ingredient lists and **nothing else**, so a copy it made owns zero rows
    here; all 116 copy-owned library rows on live came from the 2026-04-21
    import. That is also why the create/delete round trip never caught this --
    a freshly created batch's copy has nothing to destroy.

    The ``expire`` is load-bearing. ``delete-orphan`` loads the collection
    during flush in order to cascade into it, and a bulk ``UPDATE`` with
    ``synchronize_session=False`` leaves the session's copy of the recipe
    stale -- so without it the ORM re-deletes the rows just detached.

    No commit: the caller owns the transaction, so the detach and the delete
    cannot half-apply.
    """
    detached = {}
    for model_cls in DETACHED_FROM_A_DELETED_RECIPE:
        count = (
            db.query(model_cls)
            .filter(model_cls.recipe_id == recipe.id)
            .update({model_cls.recipe_id: None}, synchronize_session=False)
        )
        if count:
            detached[model_cls.__tablename__] = count

    if detached:
        db.expire(recipe)
        logger.info(
            "Recipe %s deleted; kept %s row(s) in the library (%s)",
            recipe.id,
            sum(detached.values()),
            ", ".join("%s=%s" % item for item in sorted(detached.items())),
        )
    return detached
