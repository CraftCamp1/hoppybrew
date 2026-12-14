"""Creating and deleting a batch leaves nothing behind (#411, T8).

``create_batch`` writes a batch as five things at once: an ``is_batch`` copy of
the chosen recipe, the batch row pointing at the copy, a "Batch created"
workflow-history row, and the four inventory tables of copied ingredients. Two
bugs came out of that, and they are opposite ends of the same carelessness.

**1. Delete never removed the copy.** ``delete_batch`` cleared the inventory
rows, closed device assignments, NULLed ``yeast_harvests.source_batch_id`` and
deleted the batch -- and left the copy, referenced by nothing, forever.
Measured on the preview: 36 create/delete round trips took ``batches`` back to
34 and left ``recipes`` 36 rows heavier. ``GET /recipes`` filters on
``is_batch``, so nothing in the UI shows them while each carries a full set of
copied ingredient rows.

**2. A failed create left a whole batch.** The first three of those writes were
``db.commit()``, before the ingredient loop -- so a raise in the loop reached an
``except`` whose ``db.rollback()`` could only undo the current transaction. #409
was exactly that: a ``TypeError`` in the loop, a 500 at the client, and a
batch, a copy and a history row left behind with no ingredients.

Live has never had an orphan -- 34 batches, 34 copies, 0 orphans on the
2026-10-21 dump -- because no batch has ever been deleted there. There is
nothing to clean up, only something to stop, so this release ships no cleanup
migration.
"""

from datetime import datetime

import pytest
from sqlalchemy import func

import Database.Models as models


def make_recipe(client, db_session, name="Orphan Recipe"):
    """An ordinary recipe with one of each ingredient, through the API."""
    response = client.post(
        "/recipes",
        json={
            "name": name,
            "version": 1,
            "type": "Ale",
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
            "hops": [{"name": "Cascade"}],
            "fermentables": [{"name": "Pale Malt"}],
            "yeasts": [{"name": "Ale Yeast"}],
            "miscs": [{"name": "Irish Moss"}],
        },
    )
    assert response.status_code == 201, response.text
    return db_session.query(models.Recipes).filter(models.Recipes.name == name).one()


def make_batch(client, recipe_id, name="Orphan Batch", number=1):
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe_id,
            "batch_name": name,
            "batch_number": number,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def counts(db_session):
    """The four numbers every test below compares before and after."""
    db_session.expire_all()
    return {
        "batches": db_session.query(func.count(models.Batches.id)).scalar(),
        "recipes": db_session.query(func.count(models.Recipes.id)).scalar(),
        "copies": db_session.query(func.count(models.Recipes.id))
        .filter(models.Recipes.is_batch.is_(True))
        .scalar(),
        "history": db_session.query(
            func.count(models.BatchWorkflowHistory.id)
        ).scalar(),
    }


def orphan_copies(db_session):
    """``is_batch`` recipes no batch points at -- the #411 query, in ORM form."""
    db_session.expire_all()
    referenced = db_session.query(models.Batches.recipe_id).subquery()
    return (
        db_session.query(func.count(models.Recipes.id))
        .filter(models.Recipes.is_batch.is_(True))
        .filter(~models.Recipes.id.in_(referenced.select()))
        .scalar()
    )


# --------------------------------------------------------------------------
# 1. delete
# --------------------------------------------------------------------------


def test_the_create_delete_round_trip_leaves_no_orphan(client, db_session):
    """The headline of #411: every count back where it started.

    Before the fix, ``copies`` and ``recipes`` each came back one higher than
    they went in, every single time.
    """
    recipe = make_recipe(client, db_session)
    before = counts(db_session)

    batch = make_batch(client, recipe.id)
    assert counts(db_session)["copies"] == before["copies"] + 1

    response = client.delete(f"/batches/{batch['id']}")
    assert response.status_code == 204, response.text

    after = counts(db_session)
    assert after["batches"] == before["batches"]
    assert after["copies"] == before["copies"]
    assert after["recipes"] == before["recipes"]
    assert orphan_copies(db_session) == 0


def test_the_original_recipe_survives_the_delete(client, db_session):
    """The copy goes; the recipe the brewer wrote stays.

    This is the whole reason the delete is conditional on ``is_batch`` rather
    than just following ``recipe_id``.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    client.delete(f"/batches/{batch['id']}")

    db_session.expire_all()
    survivor = (
        db_session.query(models.Recipes).filter(models.Recipes.id == recipe.id).first()
    )
    assert survivor is not None
    assert survivor.is_batch in (False, None)
    assert client.get(f"/recipes/{recipe.id}").status_code == 200


def test_the_copys_ingredient_rows_go_with_it(client, db_session):
    """A copy carries a full set of recipe-ingredient rows.

    Leaving those behind would replace one kind of orphan with four, so the
    delete runs the same four deletes ``delete_recipe`` does.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    assert copy_id != recipe.id

    client.delete(f"/batches/{batch['id']}")

    db_session.expire_all()
    for model_cls in (
        models.RecipeHop,
        models.RecipeFermentable,
        models.RecipeMisc,
        models.RecipeYeast,
    ):
        remaining = (
            db_session.query(func.count(model_cls.id))
            .filter(model_cls.recipe_id == copy_id)
            .scalar()
        )
        assert remaining == 0, "%s rows left on the deleted copy" % model_cls.__name__


def test_a_recipe_that_is_not_a_copy_is_never_deleted(client, db_session):
    """A batch pointing straight at an ordinary recipe.

    Nothing creates one today -- ``create_batch`` always makes a copy -- but a
    restored dump or an import could, and deleting the batch must not take a
    real recipe with it. The ``is_batch`` guard is what makes that true, and
    this is the test that would catch its removal.
    """
    recipe = make_recipe(client, db_session)
    batch = models.Batches(
        recipe_id=recipe.id,
        batch_name="Direct Batch",
        batch_number=9,
        batch_size=20.0,
        brewer="Test Brewer",
        brew_date=datetime(2026, 9, 1, 12, 0, 0),
    )
    db_session.add(batch)
    db_session.commit()
    batch_id = batch.id

    response = client.delete(f"/batches/{batch_id}")
    assert response.status_code == 204, response.text

    db_session.expire_all()
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == recipe.id).first()
        is not None
    )


def test_a_copy_two_batches_share_is_kept(client, db_session):
    """Only delete what nothing else needs.

    Again not reachable through the API today, and again a count is cheaper
    than the assumption -- a shared copy deleted out from under a second batch
    would be data loss, where a kept copy is one stale row.
    """
    recipe = make_recipe(client, db_session)
    first = make_batch(client, recipe.id, name="Shared A", number=1)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == first["id"])
        .scalar()
    )
    second = models.Batches(
        recipe_id=copy_id,
        batch_name="Shared B",
        batch_number=2,
        batch_size=20.0,
        brewer="Test Brewer",
        brew_date=datetime(2026, 9, 1, 12, 0, 0),
    )
    db_session.add(second)
    db_session.commit()

    client.delete(f"/batches/{first['id']}")

    db_session.expire_all()
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == copy_id).first()
        is not None
    )


def test_a_copy_something_was_derived_from_is_kept(client, db_session):
    """A copy is a leaf by construction; if it is not, it is somebody's parent.

    ``origin_recipe_id`` is a self-referential FK with no ON DELETE rule, and
    the ``derived_recipes`` relationship would cascade -- so deleting an
    ancestor out from under a derived recipe is how you lose a recipe someone
    kept.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    derived = models.Recipes(name="Derived From A Copy", origin_recipe_id=copy_id)
    db_session.add(derived)
    db_session.commit()
    derived_id = derived.id

    client.delete(f"/batches/{batch['id']}")

    db_session.expire_all()
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == copy_id).first()
        is not None
    )
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == derived_id).first()
        is not None
    )


def test_deleting_a_batch_still_removes_its_inventory(client, db_session):
    """The pre-existing behaviour, unchanged by the copy delete.

    Worth pinning here because the copy delete runs after the batch delete and
    now shares its transaction: if the new flush ordering were wrong, this is
    what would break.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)
    batch_id = batch["id"]

    db_session.expire_all()
    assert (
        db_session.query(func.count(models.InventoryHop.id))
        .filter(models.InventoryHop.batch_id == batch_id)
        .scalar()
        == 1
    )

    client.delete(f"/batches/{batch_id}")

    db_session.expire_all()
    for model_cls in (
        models.InventoryHop,
        models.InventoryFermentable,
        models.InventoryMisc,
        models.InventoryYeast,
    ):
        assert (
            db_session.query(func.count(model_cls.id))
            .filter(model_cls.batch_id == batch_id)
            .scalar()
            == 0
        )


# --------------------------------------------------------------------------
# 2. a failed create
# --------------------------------------------------------------------------


def test_a_failure_in_the_ingredient_loop_leaves_nothing(
    client, db_session, monkeypatch
):
    """#411 part 2, and a regression test for the shape of #409.

    ``parse_numeric_value`` is called from inside the hop loop -- the first of
    the four -- so raising there lands in the same place #409's ``TypeError``
    did: after the recipe copy, the batch and the history row were written, and
    before the commit.

    The assertion is the four counts, not the status code: a 500 is the honest
    answer to a bug, and what made #409 bad was the half-made batch it left in
    the list afterwards.
    """
    recipe = make_recipe(client, db_session)
    before = counts(db_session)

    def explode(_value):
        raise TypeError("forced failure inside the ingredient loop")

    monkeypatch.setattr("api.endpoints.batches.parse_numeric_value", explode)

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Doomed Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
        },
    )
    assert response.status_code == 500, response.text

    after = counts(db_session)
    assert after["batches"] == before["batches"], "a batch row survived the failure"
    assert after["copies"] == before["copies"], "a recipe copy survived the failure"
    assert after["recipes"] == before["recipes"]
    assert after["history"] == before["history"], "a history row survived the failure"
    assert orphan_copies(db_session) == 0


def test_a_failure_leaves_no_ingredient_rows_either(client, db_session, monkeypatch):
    """The partial write the old code could produce.

    The hop loop adds before the misc loop raises, so with per-step commits
    there was a window where some inventory rows were durable and others were
    never written. One transaction closes it.
    """
    recipe = make_recipe(client, db_session)

    calls = {"n": 0}
    real = None

    import api.endpoints.batches as batches_module

    real = batches_module.parse_numeric_value

    def explode_on_the_second_call(value):
        calls["n"] += 1
        if calls["n"] > 1:
            raise TypeError("forced failure part-way through the loops")
        return real(value)

    monkeypatch.setattr(
        "api.endpoints.batches.parse_numeric_value", explode_on_the_second_call
    )

    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id,
            "batch_name": "Half Batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
        },
    )
    assert response.status_code == 500, response.text
    assert calls["n"] > 1, "the forced failure never fired"

    db_session.expire_all()
    for model_cls in (
        models.InventoryHop,
        models.InventoryFermentable,
        models.InventoryMisc,
        models.InventoryYeast,
    ):
        assert db_session.query(func.count(model_cls.id)).scalar() == 0, (
            "%s rows survived a failed create" % model_cls.__name__
        )


def test_a_missing_recipe_is_still_a_404_and_writes_nothing(client, db_session):
    """The one early exit, which must not be turned into a 500 by the rollback."""
    before = counts(db_session)

    response = client.post(
        "/batches",
        json={
            "recipe_id": 999999,
            "batch_name": "No Such Recipe",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": datetime(2026, 9, 1, 12, 0, 0).isoformat(),
        },
    )
    assert response.status_code == 404, response.text
    assert counts(db_session) == before


# --------------------------------------------------------------------------
# 3. the successful create is unchanged
# --------------------------------------------------------------------------


def test_a_successful_create_still_writes_all_five_things(client, db_session):
    """Flush instead of commit must not change what ends up stored.

    The ids the old ``db.refresh()`` calls were fetching are the thing most
    likely to break: the history row and all four ingredient tables reference
    ``db_batch.id``, and the batch references ``batch_recipe.id``.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)
    batch_id = batch["id"]

    db_session.expire_all()
    stored = (
        db_session.query(models.Batches).filter(models.Batches.id == batch_id).one()
    )
    copy = (
        db_session.query(models.Recipes)
        .filter(models.Recipes.id == stored.recipe_id)
        .one()
    )

    assert copy.is_batch is True
    assert copy.origin_recipe_id == recipe.id
    assert copy.name == recipe.name

    history = (
        db_session.query(models.BatchWorkflowHistory)
        .filter(models.BatchWorkflowHistory.batch_id == batch_id)
        .all()
    )
    assert len(history) == 1
    assert history[0].from_status is None
    assert history[0].notes == "Batch created"

    for model_cls in (
        models.InventoryHop,
        models.InventoryFermentable,
        models.InventoryMisc,
        models.InventoryYeast,
    ):
        assert (
            db_session.query(func.count(model_cls.id))
            .filter(model_cls.batch_id == batch_id)
            .scalar()
            == 1
        ), "%s was not copied" % model_cls.__name__


@pytest.mark.parametrize("rounds", [3])
def test_repeated_round_trips_do_not_accumulate(client, db_session, rounds):
    """The preview measurement, in miniature.

    36 round trips there left 36 orphans. Three here is enough to show the
    accumulation is gone, and the loop is what catches a fix that only works
    the first time.
    """
    recipe = make_recipe(client, db_session)
    before = counts(db_session)

    for n in range(rounds):
        batch = make_batch(client, recipe.id, name="Round %s" % n, number=n + 1)
        response = client.delete(f"/batches/{batch['id']}")
        assert response.status_code == 204, response.text

    assert counts(db_session) == before
    assert orphan_copies(db_session) == 0


# --------------------------------------------------------------------------
# 4. the library survives the delete (review finding on #411)
# --------------------------------------------------------------------------
#
# A recipe has six `cascade="all, delete-orphan"` relationships that are not
# ingredients, and `db.delete(recipe)` took all six. Four of them are library
# tables -- `GET /equipment`, `GET /water-profiles`, `GET /styles` and
# `GET /style-guidelines` each list every row, whatever `recipe_id` says -- so
# deleting one archived batch emptied part of the brewer's library and, because
# `batches.equipment_id` and the three water columns are `ON DELETE SET NULL`,
# silently blanked the profile on every other batch that had picked it.
#
# Measured on a restore of live before the fix: deleting batch 31 deleted
# `equipment` id 2, a 70 L pot (21 of 40 equipment rows are owned by
# `is_batch` copies) and blanked `equipment_id` on 13 batches, one of them
# brewing. The response was 200.
#
# These tests reproduce that shape on two batches, which is what the
# create/delete round trip could never do: `create_batch` copies the scalar
# fields and the four ingredient lists and nothing else, so a freshly created
# copy owns no library rows at all.


def owned_profiles(db_session, recipe_id):
    """Everything the detach rule covers, for one recipe."""
    from modules.recipe_ownership import DETACHED_FROM_A_DELETED_RECIPE

    return {
        model_cls.__tablename__: db_session.query(func.count(model_cls.id))
        .filter(model_cls.recipe_id == recipe_id)
        .scalar()
        for model_cls in DETACHED_FROM_A_DELETED_RECIPE
    }


def give_copy_a_library(db_session, copy_id):
    """Attach one of each library row to a batch's recipe copy.

    This is the shape the 2026-04-21 Brewfather import left on live: the
    importer attached the profiles it found in the file to the recipe it was
    importing, and for 34 of those recipes that recipe is a batch copy.

    **Equipment is attached the other way round since #451.** The table has no
    ``recipe_id`` any more; the copy *points at* a shared profile through
    ``recipes.equipment_id``, ``ON DELETE SET NULL``. Every assertion below is
    unchanged, and for equipment they now test the database's own constraint
    instead of a list this codebase has to remember to keep in step -- which is
    a stronger guarantee than the one that was being made when the bug in the
    comment above was measured.
    """
    equipment = models.EquipmentProfiles(name="Shared Kettle 70L")
    db_session.add(equipment)
    db_session.flush()
    db_session.query(models.Recipes).filter(
        models.Recipes.id == copy_id
    ).one().equipment_id = equipment.id
    water = models.WaterProfiles(
        name="Shared Source Water", profile_type="source", recipe_id=copy_id
    )
    style = models.Styles(name="Shared Target Style", recipe_id=copy_id)
    guideline = models.StyleGuidelines(
        block_heading="Shared Guideline", recipe_id=copy_id
    )
    db_session.add_all([water, style, guideline])
    db_session.commit()
    for row in (equipment, water, style, guideline):
        db_session.refresh(row)
    return {
        "equipment": equipment.id,
        "water": water.id,
        "style": style.id,
        "guideline": guideline.id,
    }


def test_deleting_a_batch_keeps_profiles_another_batch_is_using(client, db_session):
    """The blocker, in the shape it has on live.

    Batch A's copy owns an equipment profile and a water profile; batch B has
    picked both. Deleting A must leave B's ids alone and both rows in the
    library -- it used to delete the rows and silently null B's columns, with a
    200 and no warning.
    """
    recipe = make_recipe(client, db_session)
    batch_a = make_batch(client, recipe.id, name="Owner A", number=1)
    batch_b = make_batch(client, recipe.id, name="User B", number=2)

    db_session.expire_all()
    copy_a = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch_a["id"])
        .scalar()
    )
    ids = give_copy_a_library(db_session, copy_a)

    # B picks A's profiles, exactly as the planning card lets it.
    stored_b = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch_b["id"])
        .one()
    )
    stored_b.equipment_id = ids["equipment"]
    stored_b.water_profile_id = ids["water"]
    stored_b.source_water_profile_id = ids["water"]
    stored_b.target_water_profile_id = ids["water"]
    db_session.commit()

    response = client.delete(f"/batches/{batch_a['id']}")
    assert response.status_code == 204, response.text

    db_session.expire_all()
    # The rows are still in the library.
    assert (
        db_session.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == ids["equipment"])
        .first()
        is not None
    ), "the equipment profile was deleted with the batch's recipe copy"
    assert (
        db_session.query(models.WaterProfiles)
        .filter(models.WaterProfiles.id == ids["water"])
        .first()
        is not None
    ), "the water profile was deleted with the batch's recipe copy"

    # And B still points at them.
    refreshed_b = (
        db_session.query(models.Batches)
        .filter(models.Batches.id == batch_b["id"])
        .one()
    )
    assert refreshed_b.equipment_id == ids["equipment"]
    assert refreshed_b.water_profile_id == ids["water"]
    assert refreshed_b.source_water_profile_id == ids["water"]
    assert refreshed_b.target_water_profile_id == ids["water"]


def test_the_profiles_are_detached_not_left_pointing_at_a_dead_recipe(
    client, db_session
):
    """Kept means ``recipe_id = NULL``, not a dangling foreign key.

    The copy is gone, so a surviving row that still named it would be a broken
    reference -- and on PostgreSQL the delete would fail outright.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    ids = give_copy_a_library(db_session, copy_id)
    assert owned_profiles(db_session, copy_id) == {
        "water": 1,
        "styles": 1,
        "style_guidelines": 1,
    }

    assert client.delete(f"/batches/{batch['id']}").status_code == 204

    db_session.expire_all()
    assert owned_profiles(db_session, copy_id) == {
        "water": 0,
        "styles": 0,
        "style_guidelines": 0,
    }
    for model_cls, row_id in (
        (models.WaterProfiles, ids["water"]),
        (models.Styles, ids["style"]),
        (models.StyleGuidelines, ids["guideline"]),
    ):
        row = db_session.query(model_cls).filter(model_cls.id == row_id).first()
        assert row is not None, "%s was deleted" % model_cls.__tablename__
        assert row.recipe_id is None, (
            "%s still points at the deleted copy" % model_cls.__tablename__
        )


def test_a_copy_owned_profile_nobody_uses_is_kept_too(client, db_session):
    """Not only the ones somebody picked.

    A rule that spared a profile only while it happened to be in use would make
    deleting the same batch safe one day and destructive the next -- the same
    invisible coupling that caused this. And it cannot accumulate anything:
    ``create_batch`` copies no library rows, so the only rows ever detached are
    the ones an import already put in the library.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    ids = give_copy_a_library(db_session, copy_id)
    # Nothing references any of them.
    assert (
        db_session.query(func.count(models.Batches.id))
        .filter(models.Batches.equipment_id == ids["equipment"])
        .scalar()
        == 0
    )

    assert client.delete(f"/batches/{batch['id']}").status_code == 204

    db_session.expire_all()
    assert (
        db_session.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == ids["equipment"])
        .first()
        is not None
    )
    assert (
        db_session.query(func.count(models.Styles.id))
        .filter(models.Styles.id == ids["style"])
        .scalar()
        == 1
    )


def test_a_freshly_created_copy_owns_no_library_rows(client, db_session):
    """Why the round trip never caught this, asserted rather than assumed.

    ``create_batch`` copies the scalar recipe fields and the four ingredient
    lists and nothing else. If that ever changes, the detach stops being free
    and this is the test that says so.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    assert owned_profiles(db_session, copy_id) == {
        "water": 0,
        "styles": 0,
        "style_guidelines": 0,
    }


def test_the_copys_versions_and_attachments_still_go_with_it(client, db_session):
    """The other half of the rule: what is private still goes.

    ``recipe_versions`` and ``recipe_attachments`` have ``recipe_id NOT NULL``
    and nothing lists them outside their own recipe, so detaching them is
    neither possible nor meaningful.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    db_session.add(
        models.RecipeVersion(
            recipe_id=copy_id, version_number=1, version_name="snapshot"
        )
    )
    db_session.add(
        models.RecipeAttachment(
            recipe_id=copy_id,
            filename="label.png",
            stored_filename="stored-label.png",
            file_path="recipes/stored-label.png",
        )
    )
    db_session.commit()

    assert client.delete(f"/batches/{batch['id']}").status_code == 204

    db_session.expire_all()
    for model_cls in (models.RecipeVersion, models.RecipeAttachment):
        assert (
            db_session.query(func.count(model_cls.id))
            .filter(model_cls.recipe_id == copy_id)
            .scalar()
            == 0
        ), "%s outlived its recipe" % model_cls.__tablename__


def test_the_round_trip_leaves_the_library_alone(client, db_session):
    """``equipment``, ``water`` and ``styles`` added to the round-trip counts.

    Their absence is the hole this bug went through: the original round trip
    compared batches, recipes, copies and history, and every one of those was
    correct while the library was being emptied underneath.
    """
    recipe = make_recipe(client, db_session)
    batch = make_batch(client, recipe.id)

    db_session.expire_all()
    copy_id = (
        db_session.query(models.Batches.recipe_id)
        .filter(models.Batches.id == batch["id"])
        .scalar()
    )
    give_copy_a_library(db_session, copy_id)

    db_session.expire_all()
    before = {
        "equipment": db_session.query(func.count(models.EquipmentProfiles.id)).scalar(),
        "water": db_session.query(func.count(models.WaterProfiles.id)).scalar(),
        "styles": db_session.query(func.count(models.Styles.id)).scalar(),
        "style_guidelines": db_session.query(
            func.count(models.StyleGuidelines.id)
        ).scalar(),
    }

    assert client.delete(f"/batches/{batch['id']}").status_code == 204

    db_session.expire_all()
    after = {
        "equipment": db_session.query(func.count(models.EquipmentProfiles.id)).scalar(),
        "water": db_session.query(func.count(models.WaterProfiles.id)).scalar(),
        "styles": db_session.query(func.count(models.Styles.id)).scalar(),
        "style_guidelines": db_session.query(
            func.count(models.StyleGuidelines.id)
        ).scalar(),
    }
    assert after == before


def test_deleting_a_recipe_keeps_the_library_too(client, db_session):
    """``DELETE /recipes/{id}`` has the identical cascade.

    Latent rather than live -- on the 2026-10-21 dump, 19 equipment, 56 water
    and 28 style rows are owned by ordinary recipes and no batch references any
    of them -- but it is the same mechanism, so both delete paths go through
    the one rule.
    """
    recipe = make_recipe(client, db_session, name="Recipe With A Library")
    # The id as a plain int: after the delete, reading it off the ORM object
    # raises ObjectDeletedError rather than telling us anything useful.
    recipe_id = recipe.id
    ids = give_copy_a_library(db_session, recipe_id)

    response = client.delete(f"/recipes/{recipe_id}")
    assert response.status_code == 204, response.text

    db_session.expire_all()
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == recipe_id).first()
        is None
    )
    for model_cls, row_id in (
        (models.WaterProfiles, ids["water"]),
        (models.Styles, ids["style"]),
        (models.StyleGuidelines, ids["guideline"]),
    ):
        row = db_session.query(model_cls).filter(model_cls.id == row_id).first()
        assert row is not None, "%s went with the recipe" % model_cls.__tablename__
        assert row.recipe_id is None
