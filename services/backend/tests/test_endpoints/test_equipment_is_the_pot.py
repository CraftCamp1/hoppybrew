"""An equipment profile describes a pot, not a batch (#451).

The owner's report is the specification, and it is worth quoting in full because
every assertion below is one sentence of it:

    *"for the Equipment Profiles, i see we have several identical profiles,
    like `Kettle 70L` this should only be 1 type since this is mearly
    a single pot. same for Kettle 40L... the batch size has nothing to
    do with the hardware. a 70 liter pot can take up to 70 liters. and a 40
    liter can take up to 40 liters. because that is the size of the pots. i
    usually brew 50 liter batches [...] but i could just as well brew 5 liters
    or 33 liter batches, this is completely independant from the hardware."*

What the data said, measured on a read-only dump of the original install
taken 2026-10-25:
``equipment`` held **40 rows and not one shared profile** -- every row had a
``recipe_id``, so all 40 were per-recipe snapshots the Brewfather import made,
and the library the Equipment Profiles page lists was empty. Behind them were
**five pots**.

Three things had to change together, and this file covers the first two:

1. **The columns.** ``batch_size`` equalled the owning recipe's in 40/40 rows
   and ``boil_time`` in 40/40, while ``boil_size`` was the recipe's value
   truncated to a whole number. They carried nothing the recipe did not, and
   they were the only thing making two copies of one pot look different. Gone,
   replaced by ``max_volume`` -- the number that defines a pot and that this
   table never had.
2. **The importer.** ``_get_or_create_equipment_profile`` matched on the name
   *and all twelve values*, including the three above and both efficiencies.
   Those differ per recipe, so the match never succeeded and it wrote
   ``Kettle 70L (7)``. Every time.
3. The merge of the 40 live rows into 5, which is
   ``tests/test_migrations/test_equipment_merge.py``.
"""

import pytest

import Database.Models as models
from modules.brewfather_importer import (
    capacity_from_name,
    _base_equipment_name,
    _equipment_hardware_fields,
    _get_or_create_equipment_profile,
    _hop_utilization_percent,
)


def _bf_equipment(name="Kettle 70L", **overrides):
    """A Brewfather equipment block, in the shape the 2026-04-21 import saw."""
    block = {
        "name": name,
        "batchSize": 50,
        "boilSize": 57.04,
        "boilTime": 60,
        "mashTunDeadSpace": 10,
        "trubChillerLoss": 1,
        "evaporationRate": 0,
        "calcBoilVolume": True,
        "postBoilKettleVol": 50,
        "hopUtilization": 1,
        "brewhouseEfficiency": 77.7,
        "mashEfficiency": 77.0,
    }
    block.update(overrides)
    return block


# --------------------------------------------------------------------------
# The importer stops cloning the pot
# --------------------------------------------------------------------------


def test_the_same_pot_on_two_recipes_is_one_profile(db_session):
    """The bug, in the shape that produced live's 40 rows.

    Two recipes off the same brewhouse, differing only in the numbers that
    belong to the recipe. The old matcher compared those too, so this created
    "Kettle 70L" and "Kettle 70L (2)".
    """
    first = _get_or_create_equipment_profile(db_session, _bf_equipment())
    db_session.flush()
    second = _get_or_create_equipment_profile(
        db_session,
        _bf_equipment(batchSize=25, boilSize=32.8, boilTime=90),
    )
    assert first.id == second.id, "the same pot was stored twice"
    assert db_session.query(models.EquipmentProfiles).count() == 1


def test_a_suffixed_name_matches_the_pot_it_was_suffixed_from(db_session):
    """``Kettle 70L (7)`` is the same pot as ``Kettle 70L``.

    The suffix is this importer's own, appended when its match failed, so a
    re-import of an export that already carries one must not deepen the pile.
    """
    first = _get_or_create_equipment_profile(db_session, _bf_equipment())
    db_session.flush()
    second = _get_or_create_equipment_profile(
        db_session, _bf_equipment(name="Kettle 70L (7)")
    )
    assert first.id == second.id


def test_the_name_matches_regardless_of_capitalisation(db_session):
    """Live has both "Kettle 70L" and "kettle 40"."""
    first = _get_or_create_equipment_profile(
        db_session, _bf_equipment(name="kettle 40")
    )
    db_session.flush()
    second = _get_or_create_equipment_profile(
        db_session, _bf_equipment(name="Kettle 40")
    )
    assert first.id == second.id


def test_a_different_efficiency_is_not_a_different_pot(db_session):
    """Efficiency is a brew-day measurement, not a property of the steel.

    It varied inside every one of live's five duplicate groups -- 73.2 to 77.7
    on one 70 L kettle alone -- so treating it as identity is what made 13 rows
    out of one kettle.
    """
    first = _get_or_create_equipment_profile(db_session, _bf_equipment())
    db_session.flush()
    second = _get_or_create_equipment_profile(
        db_session,
        _bf_equipment(brewhouseEfficiency=73.2, mashEfficiency=78.9),
    )
    assert first.id == second.id


def test_genuinely_different_hardware_is_a_new_profile(db_session):
    """The counter-case, so the matcher is not merely permissive."""
    first = _get_or_create_equipment_profile(db_session, _bf_equipment())
    db_session.flush()
    bigger_tun = _get_or_create_equipment_profile(
        db_session, _bf_equipment(mashTunDeadSpace=25)
    )
    assert first.id != bigger_tun.id

    other_pot = _get_or_create_equipment_profile(
        db_session, _bf_equipment(name="All-in-one G40")
    )
    assert other_pot.id not in (first.id, bigger_tun.id)


def test_a_field_the_export_omits_does_not_fork_the_profile(db_session):
    """An export missing ``mashTunVolume`` must match, not clone with a blank.

    Live's own export omits it on every recipe, which is why ``tun_volume``
    was NULL on all 23 rows of one pot.
    """
    first = _get_or_create_equipment_profile(
        db_session, _bf_equipment(mashTunVolume=45)
    )
    db_session.flush()
    block = _bf_equipment()
    block.pop("mashTunVolume", None)
    assert _get_or_create_equipment_profile(db_session, block).id == first.id


def test_the_recipe_points_at_the_profile_rather_than_owning_it(db_session):
    """``recipes.equipment_id``, not ``equipment.recipe_id``.

    The inverted link is what forced a copy per recipe, and what put a library
    table into ``recipe_ownership``'s detach list so that deleting a recipe
    would not empty the brewer's equipment (#411 note 7). Both end here.
    """
    assert not hasattr(models.EquipmentProfiles, "recipe_id")
    profile = _get_or_create_equipment_profile(db_session, _bf_equipment())
    db_session.flush()
    recipe = models.Recipes(name="Points at a pot", equipment_id=profile.id)
    db_session.add(recipe)
    db_session.commit()

    db_session.refresh(profile)
    assert [r.id for r in profile.recipes] == [recipe.id]


# --------------------------------------------------------------------------
# The four wrong field mappings (#453)
# --------------------------------------------------------------------------


def test_the_dead_space_lands_in_the_dead_space_column(db_session):
    """``mashTunDeadSpace`` was being stored as ``tun_volume``.

    Those are different quantities, and ``lauter_deadspace`` was never written
    at all -- so "Kettle 70L, tun volume 10 L" on live is a dead space
    wearing the wrong label.
    """
    fields = _equipment_hardware_fields(
        _bf_equipment(mashTunDeadSpace=10, mashTunVolume=45)
    )
    assert fields["lauter_deadspace"] == 10
    assert fields["tun_volume"] == 45


@pytest.mark.parametrize(
    "sent,expected",
    [
        (1, 100.0),  # Brewfather's "no adjustment", and all 40 live rows
        (1.0, 100.0),
        (0.9, 90.0),
        (100, 100.0),  # already a percentage: left alone
        (75, 75.0),
        (None, None),
    ],
)
def test_the_utilisation_factor_becomes_a_percentage(sent, expected):
    """The column is a ``Percentage``; Brewfather sends a factor.

    All 40 live rows claim 1 % utilisation. A profile saying that would make
    any IBU calculation reading it absurd.
    """
    assert _hop_utilization_percent(sent) == expected


def test_the_post_boil_kettle_volume_is_not_a_top_up(db_session):
    """``postBoilKettleVol`` was stored as ``top_up_kettle``.

    It is the volume *in* the kettle after the boil, not water added to it,
    which is why it equals the batch size on 23 of live's 40 rows.
    """
    fields = _equipment_hardware_fields(_bf_equipment(postBoilKettleVol=50))
    assert "top_up_kettle" not in fields

    profile = _get_or_create_equipment_profile(db_session, _bf_equipment())
    assert profile.top_up_kettle is None


def test_fractions_survive_the_import(db_session):
    """``_as_int`` was still truncating after #220 widened these to Float.

    ``boil_size`` on live is the proof: 57.04 -> 57, 28.25 -> 28, 32.8 -> 32.
    """
    profile = _get_or_create_equipment_profile(
        db_session,
        _bf_equipment(mashTunDeadSpace=2.5, trubChillerLoss=1.75),
    )
    assert profile.lauter_deadspace == pytest.approx(2.5)
    assert profile.trub_chiller_loss == pytest.approx(1.75)


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Kettle 70L", 70.0),
        ("kettle 40", 40.0),
        ("Stockpot 30 l", 30.0),
        ("Kettle 32.5L", 32.5),
        ("Brew pot", None),
        ("", None),
    ],
)
def test_the_capacity_is_read_from_the_name(name, expected):
    """And **not** from ``boilSize``, which is where the first draft took it.

    That rebuilt the bug in one line: the same kettle boiling 57.04 L for one
    recipe and 32.8 L for the next would be two pots again, because the
    capacity would differ. Brewfather exports no vessel-capacity field at all;
    the name is the only stable statement of one. A name that states none
    leaves the column NULL -- "not set", never 0.
    """
    assert capacity_from_name(name) == expected


def test_two_recipes_at_different_boil_volumes_are_still_one_pot(db_session):
    """The regression guard for the paragraph above."""
    first = _get_or_create_equipment_profile(
        db_session, _bf_equipment(boilSize=57.04)
    )
    db_session.flush()
    second = _get_or_create_equipment_profile(
        db_session, _bf_equipment(boilSize=32.8)
    )
    assert first.id == second.id
    assert first.max_volume == 70.0, "read from the name, not from the boil"


def test_the_recipes_numbers_are_not_copied_onto_the_pot(db_session):
    """The heart of the report: the batch size is not a property of the kettle."""
    fields = _equipment_hardware_fields(_bf_equipment())
    for column in ("batch_size", "boil_size", "boil_time"):
        assert column not in fields
        assert not hasattr(models.EquipmentProfiles, column), (
            "equipment.%s is back; it belongs to the recipe" % column
        )


# --------------------------------------------------------------------------
# The library survives, now because the schema says so
# --------------------------------------------------------------------------


def test_deleting_a_recipe_leaves_its_brewhouse_in_the_library(client, db_session):
    """Structural, not remembered.

    Before #451 this was true only because ``detach_library_rows`` had
    ``EquipmentProfiles`` in a hand-maintained tuple -- and it was added there
    *after* a measured incident in which deleting one archived batch removed
    "Kettle 70L" and blanked ``equipment_id`` on 13 other batches, one
    of them brewing, with a 200 response. There is now no ``recipe_id`` to
    cascade along.
    """
    profile = models.EquipmentProfiles(name="Shared kettle", max_volume=70)
    db_session.add(profile)
    db_session.flush()
    profile_id = profile.id

    recipe = models.Recipes(name="Doomed", equipment_id=profile_id)
    other = models.Recipes(name="Survivor", equipment_id=profile_id)
    db_session.add_all([recipe, other])
    db_session.commit()
    recipe_id, other_id = recipe.id, other.id

    assert client.delete(f"/recipes/{recipe_id}").status_code == 204

    db_session.expire_all()
    assert (
        db_session.query(models.EquipmentProfiles)
        .filter(models.EquipmentProfiles.id == profile_id)
        .first()
        is not None
    ), "the brewhouse was deleted with a recipe that merely used it"
    survivor = (
        db_session.query(models.Recipes).filter(models.Recipes.id == other_id).one()
    )
    assert survivor.equipment_id == profile_id


def test_deleting_a_profile_leaves_the_recipe(client, db_session):
    """``ON DELETE SET NULL``: a recipe without a pot is still a recipe.

    The alternatives are both wrong. ``CASCADE`` would delete recipes when a
    profile is removed from the library; ``RESTRICT`` would make a profile
    undeletable because something once pointed at it.
    """
    profile = models.EquipmentProfiles(name="Retired kettle", max_volume=40)
    db_session.add(profile)
    db_session.flush()
    recipe = models.Recipes(name="Outlives its kettle", equipment_id=profile.id)
    db_session.add(recipe)
    db_session.commit()
    recipe_id = recipe.id

    assert client.delete(f"/equipment-profiles/{profile.id}").status_code == 204

    db_session.expire_all()
    survivor = (
        db_session.query(models.Recipes).filter(models.Recipes.id == recipe_id).first()
    )
    assert survivor is not None, "the recipe went with the pot"
    assert survivor.equipment_id is None


# --------------------------------------------------------------------------
# The API
# --------------------------------------------------------------------------


def test_a_recipe_names_its_brewhouse(client, db_session):
    """``GET /recipes/{id}`` resolves the profile, so the page need not refetch."""
    profile = models.EquipmentProfiles(name="Kettle 70 L", max_volume=70)
    db_session.add(profile)
    db_session.flush()
    recipe = models.Recipes(name="With a pot", equipment_id=profile.id)
    db_session.add(recipe)
    db_session.commit()

    body = client.get(f"/recipes/{recipe.id}").json()
    assert body["equipment_id"] == profile.id
    assert body["equipment"]["name"] == "Kettle 70 L"
    assert body["equipment"]["max_volume"] == 70


def test_a_recipe_without_a_brewhouse_says_nothing_rather_than_guessing(
    client, db_session
):
    """Null, not a default pot and not 0."""
    recipe = models.Recipes(name="No pot yet")
    db_session.add(recipe)
    db_session.commit()

    body = client.get(f"/recipes/{recipe.id}").json()
    assert body["equipment_id"] is None
    assert body["equipment"] is None


def test_the_brewhouse_can_be_changed_through_patch(client, db_session):
    """``equipment_id`` is declared on ``RecipePatch``.

    ``extra="forbid"`` means an undeclared key is a 422 rather than a silent
    drop -- but a key that is silently dropped and answers 200 is the #403
    failure this is here to prevent, so the declaration is what is tested.
    """
    profile = models.EquipmentProfiles(name="Picked later", max_volume=40)
    db_session.add(profile)
    db_session.flush()
    recipe = models.Recipes(name="Gets a pot")
    db_session.add(recipe)
    db_session.commit()

    response = client.patch(
        f"/recipes/{recipe.id}", json={"equipment_id": profile.id}
    )
    assert response.status_code == 200, response.text
    assert response.json()["equipment_id"] == profile.id

    db_session.expire_all()
    assert (
        db_session.query(models.Recipes).filter(models.Recipes.id == recipe.id).one()
    ).equipment_id == profile.id


def test_a_batch_serves_its_recipes_boil_time(client, db_session):
    """The boil time has to arrive from somewhere once the pot stops carrying it.

    The planning card and the brew-day timer read ``batch.recipe.boil_time``.
    Before #451 they read ``equipment.boil_time``, which was the recipe's value
    copied onto a per-recipe equipment row; with that column dropped, a batch
    response whose nested recipe has no ``boil_time`` makes both fall back to
    60 min -- silently wrong for a 90 minute boil. Found on a restored copy of
    live on 2026-12-07, where ``GET /batches/34`` served no boil time at all.
    """
    recipe = client.post(
        "/recipes",
        json={
            "name": "Long boil",
            "batch_size": 25.0,
            "boil_size": 31.0,
            "boil_time": 90,
        },
    )
    assert recipe.status_code == 201, recipe.text

    created = client.post(
        "/batches",
        json={
            "recipe_id": recipe.json()["id"],
            "batch_name": "Ninety minutes",
            "batch_number": 1,
            "batch_size": 25.0,
            "brewer": "Tester",
            "brew_date": "2026-12-07T12:00:00",
        },
    )
    assert created.status_code == 201, created.text

    body = client.get(f"/batches/{created.json()['id']}").json()
    assert body["recipe"]["boil_time"] == 90


def test_a_profile_with_no_calc_boil_volume_is_still_readable(client, db_session):
    """A stored NULL must not take the response down.

    ``calc_boil_volume`` was declared ``bool = False`` over a nullable column,
    and FastAPI validates responses against the same class -- so one NULL row
    was a 500 on ``GET /equipment``. Latent only because all 40 live rows are
    ``true``; #451 nests the profile inside the recipe response, where it would
    have taken the recipe page with it. Same rule as
    ``test_stored_values_stay_readable.py``: a read path must not fail on a row
    that predates a declaration.
    """
    profile = models.EquipmentProfiles(name="Imported blank", calc_boil_volume=None)
    db_session.add(profile)
    db_session.flush()
    recipe = models.Recipes(name="Uses it", equipment_id=profile.id)
    db_session.add(recipe)
    db_session.commit()

    assert client.get("/equipment-profiles").status_code == 200
    assert client.get(f"/equipment-profiles/{profile.id}").json()["calc_boil_volume"] is None
    body = client.get(f"/recipes/{recipe.id}").json()
    assert body["equipment"]["calc_boil_volume"] is None


def test_base_name_strips_what_the_importer_added():
    assert _base_equipment_name("Kettle 70L (7)") == "kettle 70l"
    assert _base_equipment_name("Kettle 40") == "kettle 40"
    assert _base_equipment_name("  All-in-one G40  ") == "all-in-one g40"
    # Not a suffix this importer wrote: a model number in brackets stays put
    # only if it is not purely digits, which "(2)" is.
    assert _base_equipment_name("Brew pot (S)") == "brew pot (s)"
