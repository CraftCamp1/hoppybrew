"""The rules #219 T4 adds, asserted against the models and the API (SQLite).

Everything here runs on the ordinary SQLite test engine. The parts of T4 that
only exist on PostgreSQL - the ``ALTER COLUMN TYPE`` widenings, the FK
``ON DELETE`` rebuilds and the two partial unique indexes as the migration
creates them - are in ``test_t4_schema_postgres.py``.

Issues: #220, #221, #224, #227, #384, #385, #386.
"""

import pytest
from sqlalchemy import Float, Integer, String, inspect
from sqlalchemy.exc import IntegrityError

from Database.enums import BatchStatus
from Database.Models.batches import Batches
from Database.Models.Ingredients.fermentables import RecipeFermentable
from Database.Models.Ingredients.hops import InventoryHop, RecipeHop
from Database.Models.Ingredients.ingredient_substitutes import (
    IngredientSubstituteEntry,
)
from Database.Models.Ingredients.miscs import InventoryMisc, RecipeMisc
from Database.Models.Ingredients.yeasts import RecipeYeast
from Database.Models.Profiles.equipment_profiles import EquipmentProfiles
from Database.Models.Profiles.fermentation_profiles import FermentationProfiles
from Database.Models.Profiles.mash_profiles import MashProfiles, MashStep
from Database.Models.Profiles.water_profiles import WaterProfiles
from Database.Models.recipes import Recipes
from Database.Models.recipe_versions import RecipeVersion
from Database.Models.Suppliers.supplier import SupplierProduct
from Database.Models.users import Users


def _column_type(model, name):
    return type(model.__table__.columns[name].type)


# ---------------------------------------------------------------------------
# #221 - inventory is a number everywhere
# ---------------------------------------------------------------------------

INVENTORY_MODELS = [
    RecipeHop,
    InventoryHop,
    RecipeYeast,
    RecipeMisc,
    InventoryMisc,
    RecipeFermentable,
    WaterProfiles,
]


@pytest.mark.parametrize(
    "model", INVENTORY_MODELS, ids=[m.__tablename__ for m in INVENTORY_MODELS]
)
def test_every_inventory_column_is_float(model):
    """The column drifted across String, Integer and Float. Issue #221.

    Text quantities cannot be summed or compared ("9" > "10" is true as text),
    so every one of them is Float now.
    """
    assert _column_type(model, "inventory") is Float


def test_inventory_round_trips_as_a_number(client):
    """A POST with a numeric inventory comes back as a number, not text."""
    response = client.post(
        "/inventory/hops",
        json={"name": "Numeric Inventory Hop", "inventory": 18.09},
    )
    assert response.status_code == 201, response.text
    assert response.json()["inventory"] == pytest.approx(18.09)


def test_a_blank_inventory_string_is_read_as_no_value(client):
    """An empty string must not 422.

    ``components/BeerXML/ImportRecipeDialog.vue`` posted ``inventory: ''`` for
    any hop whose BeerXML had no INVENTORY element. That is fixed to send null,
    but a cached PWA client still runs the old code, and a plain
    ``Optional[float]`` rejects '' with ``float_parsing``. Issue #221.
    """
    response = client.post(
        "/inventory/hops",
        json={"name": "Blank Inventory Hop", "inventory": ""},
    )
    assert response.status_code == 201, response.text
    assert response.json()["inventory"] is None


def test_a_non_numeric_inventory_string_is_rejected(client):
    """'5 units' is no longer a quantity. Issue #221.

    Before #221 the column was text and silently stored the unit along with the
    number, which is what made the values unusable. A clear 422 beats storing
    something the stock logic cannot add up; the human-readable form belongs in
    ``display_amount``.
    """
    response = client.post(
        "/inventory/hops",
        json={"name": "Texty Hop", "inventory": "5 units"},
    )
    assert response.status_code == 422, response.text


# ---------------------------------------------------------------------------
# #220 - the profile numerics are wide enough for a fraction
# ---------------------------------------------------------------------------

# `equipment.boil_size` and `equipment.batch_size` were the first two entries
# here. #451 dropped both columns -- they were copies of the recipe's own
# numbers, and copying them is what made five pots look like forty profiles --
# so that fraction is now tested on `recipes` alone, where it always mattered
# more. `equipment.max_volume` takes their place in this list: a 32.5 L pot is
# a real pot, and it is the column that now has to survive a fraction.
WIDENED_COLUMNS = [
    (EquipmentProfiles, "max_volume"),
    (EquipmentProfiles, "tun_volume"),
    (EquipmentProfiles, "tun_weight"),
    (EquipmentProfiles, "tun_specific_heat"),
    (EquipmentProfiles, "top_up_water"),
    (EquipmentProfiles, "trub_chiller_loss"),
    (EquipmentProfiles, "evap_rate"),
    (EquipmentProfiles, "lauter_deadspace"),
    (EquipmentProfiles, "top_up_kettle"),
    (EquipmentProfiles, "hop_utilization"),
    (MashProfiles, "grain_temp"),
    (MashProfiles, "tun_temp"),
    (MashProfiles, "sparge_temp"),
    (MashProfiles, "tun_weight"),
    (MashProfiles, "tun_specific_heat"),
    (MashStep, "infuse_amount"),
    (MashStep, "step_temp"),
    (MashStep, "end_temp"),
    (MashStep, "infuse_temp"),
]


@pytest.mark.parametrize(
    "model,column",
    WIDENED_COLUMNS,
    ids=["%s.%s" % (m.__tablename__, c) for m, c in WIDENED_COLUMNS],
)
def test_fractional_profile_quantities_are_float(model, column):
    """These were Integer, so 8.5 L and 66.5 C were truncated. Issue #220."""
    assert _column_type(model, column) is Float


# `equipment.boil_time` was here until #451 dropped it: a boil time is a
# property of the recipe, which stores it, and it matched the owning recipe's
# in 40 of live's 40 rows. `recipes.boil_time` is still an Integer and is
# covered by the recipe contracts.
TIME_COLUMNS = [
    (MashStep, "step_time"),
    (MashStep, "ramp_time"),
]


@pytest.mark.parametrize(
    "model,column",
    TIME_COLUMNS,
    ids=["%s.%s" % (m.__tablename__, c) for m, c in TIME_COLUMNS],
)
def test_times_stay_integer(model, column):
    """#220 widens quantities, not durations. Minutes stay whole."""
    assert _column_type(model, column) is Integer


def test_a_mash_step_keeps_a_fractional_step_temp(client):
    """66.5 C is the whole point of #220.

    With the column widened but the Pydantic field left ``Optional[int]``, this
    is a 422 (``int_from_float``) rather than a stored 66.5 - so the schema and
    the column have to move together.
    """
    created = client.post(
        "/mash",
        json={"name": "Fractional Step Mash", "grain_temp": 20.5,
              "tun_specific_heat": 0.12},
    )
    assert created.status_code in (200, 201), created.text
    profile = created.json()
    assert profile["grain_temp"] == pytest.approx(20.5)
    # 0.12 is the value that used to land as 0, which quietly broke the mash
    # water temperature maths.
    assert profile["tun_specific_heat"] == pytest.approx(0.12)

    step = client.post(
        "/mash/%s/steps" % profile["id"],
        json={"name": "Sacch", "type": "Infusion", "step_temp": 66.5,
              "step_time": 60, "infuse_amount": 15.5},
    )
    assert step.status_code in (200, 201), step.text
    body = step.json()
    assert body["step_temp"] == pytest.approx(66.5)
    assert body["infuse_amount"] == pytest.approx(15.5)
    assert body["step_time"] == 60


# ---------------------------------------------------------------------------
# #224 - profile names are unique
# ---------------------------------------------------------------------------


def test_duplicate_mash_profile_names_are_rejected(db_session):
    """uq_mash_name. Issue #224."""
    db_session.add(MashProfiles(name="Single Infusion"))
    db_session.commit()
    db_session.add(MashProfiles(name="Single Infusion"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_duplicate_fermentation_profile_names_are_rejected(db_session):
    """uq_fermentation_profiles_name. Issue #224."""
    db_session.add(FermentationProfiles(name="Clean Ale"))
    db_session.commit()
    db_session.add(FermentationProfiles(name="Clean Ale"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# #227 - batches.status is constrained to the enum
# ---------------------------------------------------------------------------


def test_the_status_check_constraint_is_declared_from_the_enum():
    """The allowed set cannot drift from BatchStatus. Issue #227."""
    constraints = {
        c.name: c
        for c in Batches.__table__.constraints
        if c.name == "ck_batches_status"
    }
    assert "ck_batches_status" in constraints
    sqltext = str(constraints["ck_batches_status"].sqltext)
    for status in BatchStatus:
        assert "'%s'" % status.value in sqltext


def test_an_unknown_batch_status_is_rejected(client, db_session, sample_batch):
    """A status outside the workflow state machine cannot be stored."""
    batch = db_session.query(Batches).first()
    assert batch is not None
    batch.status = "definitely-not-a-status"
    db_session.add(batch)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# #223 / #385 - the ON DELETE actions are declared on the models
# ---------------------------------------------------------------------------

ONDELETE_EXPECTATIONS = [
    (Batches, "equipment_id", "SET NULL"),
    # #451: the recipe's own link to its brewhouse, matching the batch's.
    # Deleting a pot from the library must leave the recipe -- it is still a
    # recipe without one. CASCADE would delete recipes when a profile goes.
    (Recipes, "equipment_id", "SET NULL"),
    (IngredientSubstituteEntry, "supplier_product_id", "SET NULL"),
    (IngredientSubstituteEntry, "library_fermentable_id", "SET NULL"),
    (IngredientSubstituteEntry, "library_hop_id", "SET NULL"),
    (IngredientSubstituteEntry, "library_yeast_id", "SET NULL"),
    (IngredientSubstituteEntry, "library_misc_id", "SET NULL"),
    (IngredientSubstituteEntry, "group_id", "CASCADE"),
    (RecipeVersion, "recipe_id", "CASCADE"),
]


@pytest.mark.parametrize(
    "model,column,action",
    ONDELETE_EXPECTATIONS,
    ids=["%s.%s" % (m.__tablename__, c) for m, c, _ in ONDELETE_EXPECTATIONS],
)
def test_fk_delete_actions_are_declared(model, column, action):
    """Issues #223 and #385. Declared on the model, not only in a migration."""
    foreign_keys = list(model.__table__.columns[column].foreign_keys)
    assert len(foreign_keys) == 1
    assert foreign_keys[0].ondelete == action


# ---------------------------------------------------------------------------
# #384 - the supplier-product uniqueness rules
# ---------------------------------------------------------------------------


def test_the_partial_uniques_are_declared_with_their_predicates():
    """Both rules, each scoped by external_product_id. Issue #384."""
    indexes = {ix.name: ix for ix in SupplierProduct.__table__.indexes}

    extid = indexes["uq_sp_sid_extid"]
    assert extid.unique is True
    assert [c.name for c in extid.columns] == [
        "supplier_id",
        "external_product_id",
    ]
    assert str(
        extid.dialect_options["postgresql"]["where"]
    ) == "external_product_id IS NOT NULL"

    url = indexes["uq_sp_sid_url_noext"]
    assert url.unique is True
    assert [c.name for c in url.columns] == ["supplier_id", "product_url"]
    assert str(
        url.dialect_options["postgresql"]["where"]
    ) == "external_product_id IS NULL"


def test_two_listings_cannot_share_a_url_without_an_external_id(db_session):
    """uq_sp_sid_url_noext. Issue #384."""
    url = "http://example.com/pilsner-malt"
    db_session.add(
        SupplierProduct(
            name="Pilsner Malt", supplier_id=1, product_url=url, currency="NOK",
            in_stock=True,
        )
    )
    db_session.commit()
    db_session.add(
        SupplierProduct(
            name="Pilsner Malt again", supplier_id=1, product_url=url,
            currency="NOK", in_stock=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_variants_may_share_a_url_when_they_have_external_ids(db_session):
    """The reason the rule is partial: one page, several package sizes.

    Maroma lists 500 g and 1 kg of the same malt behind one URL. Issue #384.
    """
    url = "http://example.com/maroma/pale-malt"
    for external_id in ("SKU-500G", "SKU-1KG"):
        db_session.add(
            SupplierProduct(
                name="Pale Malt",
                supplier_id=2,
                product_url=url,
                external_product_id=external_id,
                currency="NOK",
                in_stock=True,
            )
        )
    db_session.commit()

    assert (
        db_session.query(SupplierProduct)
        .filter(SupplierProduct.product_url == url)
        .count()
        == 2
    )


def test_two_listings_cannot_share_an_external_id(db_session):
    """uq_sp_sid_extid. Issue #384."""
    for suffix in ("a", "b"):
        db_session.add(
            SupplierProduct(
                name="Cascade %s" % suffix,
                supplier_id=3,
                product_url="http://example.com/cascade-%s" % suffix,
                external_product_id="SKU-CASCADE",
                currency="NOK",
                in_stock=True,
            )
        )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# #386 - the plaintext password column is gone
# ---------------------------------------------------------------------------


def test_the_user_table_has_no_plaintext_password_column(db_session):
    """Issue #386. Only hashed_password survives.

    A published schema (#360) with a column named ``password`` next to
    ``hashed_password`` invites somebody to use it.
    """
    assert "password" not in Users.__table__.columns
    assert "hashed_password" in Users.__table__.columns
    assert not hasattr(Users, "password")

    columns = {
        c["name"] for c in inspect(db_session.get_bind()).get_columns("user")
    }
    assert "password" not in columns
    assert "hashed_password" in columns


def test_the_hashed_password_column_is_still_text():
    assert _column_type(Users, "hashed_password") is String


# ---------------------------------------------------------------------------
# #225 - the FK indexes are declared, not only migrated
# ---------------------------------------------------------------------------

DECLARED_INDEXES = [
    (RecipeHop, "ix_recipe_hops_recipe_id"),
    (RecipeFermentable, "ix_recipe_fermentables_recipe_id"),
    (RecipeYeast, "ix_recipe_yeasts_recipe_id"),
    (RecipeMisc, "ix_recipe_miscs_recipe_id"),
    (WaterProfiles, "ix_water_recipe_id"),
    (Recipes, "ix_recipes_equipment_id"),
    (Batches, "ix_batches_equipment_id"),
    (Batches, "ix_batches_source_water_profile_id"),
    (Batches, "ix_batches_target_water_profile_id"),
    (Batches, "ix_batches_fermentation_profile_id"),
]


@pytest.mark.parametrize(
    "model,index_name", DECLARED_INDEXES, ids=[n for _, n in DECLARED_INDEXES]
)
def test_the_fk_indexes_come_from_the_models(model, index_name):
    """Issue #225. An index only a migration knows about is invisible to
    ``alembic check`` and to the next developer reading the model."""
    assert index_name in {ix.name for ix in model.__table__.indexes}


# ---------------------------------------------------------------------------
# #385 - the recipe_versions CASCADE, as the API meets it
# ---------------------------------------------------------------------------


def test_deleting_a_recipe_still_takes_its_versions_with_it(client, db_session):
    """The ORM already cascaded; 0050 makes the database agree.

    ``Recipes.versions`` has carried ``cascade="all, delete-orphan"`` all
    along, so deleting a recipe through the API already removed its versions
    and the missing ON DELETE never showed. 0050 closes the same gap for a
    raw ``DELETE FROM recipes`` - which is why this is a no-change assertion
    rather than a new behaviour.
    """
    created = client.post(
        "/recipes",
        json={
            "name": "Versioned recipe",
            "version": 1,
            "type": "Ale",
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
        },
    )
    assert created.status_code == 201, created.text
    recipe = (
        db_session.query(Recipes)
        .filter(Recipes.name == "Versioned recipe")
        .one()
    )

    # Snapshot the id: the ORM instance is gone after the delete, and reading
    # an attribute off it would re-load the deleted row.
    recipe_id = recipe.id

    db_session.add(
        RecipeVersion(recipe_id=recipe_id, version_number=1, version_name="v1")
    )
    db_session.commit()
    assert db_session.query(RecipeVersion).filter_by(recipe_id=recipe_id).count() == 1

    assert client.delete(f"/recipes/{recipe_id}").status_code in (200, 204)

    db_session.expire_all()
    assert db_session.query(RecipeVersion).filter_by(recipe_id=recipe_id).count() == 0
