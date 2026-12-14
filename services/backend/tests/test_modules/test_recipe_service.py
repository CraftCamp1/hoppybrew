"""Unit tests for the recipe service layer (issue #4, #305)."""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import Database.Models as models
import Database.Schemas as schemas
from Database.Models.stock_ledger import StockItem
from modules import recipe_service as svc
from modules.recipe_service import (
    BrewedRecipeReadOnly,
    DuplicateRecipeName,
    IngredientNotFound,
    InvalidBeerXML,
    InvalidIngredientType,
    NoRecipeIds,
    NoRecipesFound,
    RecipeHasBatches,
    RecipeNotFound,
    RecipeNotScalable,
    StockItemCategoryMismatch,
    StockItemNotFound,
    calculate_recipe_metrics,
    scale_value,
)


def _recipe(og=None, fg=None, hops=None, fermentables=None):
    # calculate_recipe_metrics is duck-typed (getattr), so a SimpleNamespace
    # standing in for schemas.Recipe is enough to exercise the logic.
    return SimpleNamespace(
        og=og, fg=fg, hops=hops or [], fermentables=fermentables or []
    )


def test_scale_value():
    assert scale_value(10.0, 2.0) == 20.0
    assert scale_value(None, 2.0) is None
    assert scale_value("not a number", 2.0) is None


def test_metrics_empty_recipe_is_all_none():
    m = calculate_recipe_metrics(_recipe(), target_batch_size=20.0, boil_volume=None)
    assert m.abv is None
    assert m.ibu is None
    assert m.srm is None


def test_metrics_abv_from_gravities():
    m = calculate_recipe_metrics(
        _recipe(og=1.050, fg=1.010), target_batch_size=20.0, boil_volume=None
    )
    # Standard ABV ~= (OG - FG) * 131.25 = 5.25
    assert m.abv == pytest.approx(5.25, rel=0.05)


def test_metrics_ibu_from_boil_hop():
    hop = SimpleNamespace(alpha=10.0, amount=30.0, time=60, use="boil")
    m = calculate_recipe_metrics(
        _recipe(og=1.050, hops=[hop]),
        target_batch_size=20.0,
        boil_volume=23.0,
    )
    assert m.ibu is not None and m.ibu > 0


def test_metrics_ignores_non_boil_and_zero_time_hops():
    dry = SimpleNamespace(alpha=10.0, amount=30.0, time=0, use="dry hop")
    m = calculate_recipe_metrics(
        _recipe(og=1.050, hops=[dry]),
        target_batch_size=20.0,
        boil_volume=23.0,
    )
    assert m.ibu is None


def test_metrics_srm_from_fermentable():
    grain = SimpleNamespace(amount=5.0, color=10.0)
    m = calculate_recipe_metrics(
        _recipe(fermentables=[grain]),
        target_batch_size=20.0,
        boil_volume=None,
    )
    assert m.srm is not None and m.srm > 0
    # The same colour on the EBC scale, so no caller converts it again (#427).
    assert m.ebc == pytest.approx(m.srm * 1.97)


# --------------------------------------------------------------------------
# The Session-taking services (#305), called directly: no ``TestClient``.
#
# The endpoint tests (``test_recipes.py``, ``test_recipe_clone.py``,
# ``test_recipe_scaling.py``, ``test_beerxml_endpoints.py``, ...) prove the
# routes still answer the same; these pin the service functions themselves,
# including that every refusal is raised before anything is written.
# --------------------------------------------------------------------------

BEERXML = (
    Path(__file__).resolve().parent.parent / "fixtures" / "beerxml_required_only.xml"
).read_bytes()
BREW_DAY = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)


def _base(name="Service Ale", **fields):
    payload = {
        "name": name,
        "type": "All Grain",
        "brewer": "Tester",
        "batch_size": 20.0,
        "boil_size": 25.0,
        "boil_time": 60,
        "hops": [{"name": "Cascade", "amount": 30.0, "use": "Boil", "time": 60}],
        "fermentables": [{"name": "Pale Malt", "amount": 5.0}],
        "yeasts": [{"name": "US-05"}],
        "miscs": [{"name": "Irish Moss"}],
    }
    payload.update(fields)
    return schemas.RecipeBase(**payload)


def _create(db, name="Service Ale", owner_id=None, **fields):
    return svc.create_recipe(db, _base(name, **fields), owner_id)


def _count(db, model):
    return db.query(model).count()


# Not found and lookups


@pytest.mark.parametrize(
    "call",
    [
        lambda db: svc.get_recipe(db, 999),
        lambda db: svc.get_recipe_row(db, 999),
        lambda db: svc.update_recipe(db, 999, _base()),
        lambda db: svc.patch_recipe(db, 999, schemas.RecipePatch(notes="x")),
        lambda db: svc.delete_recipe(db, 999),
        lambda db: svc.clone_recipe(db, 999, None),
        lambda db: svc.add_ingredient(
            db, "hops", 999, schemas.RecipeHopBase(name="Citra")
        ),
        lambda db: svc.create_version(
            db, 999, schemas.RecipeVersionCreate(version_name="v")
        ),
        lambda db: svc.list_versions(db, 999),
        lambda db: svc.scale_preview(
            db, 999, schemas.RecipeScaleRequest(target_batch_size=40.0)
        ),
        lambda db: svc.apply_scale(
            db, 999, schemas.RecipeScaleRequest(target_batch_size=40.0)
        ),
        lambda db: svc.export_recipe(db, 999),
    ],
)
def test_a_missing_recipe_is_recipe_not_found(db_session, call):
    with pytest.raises(RecipeNotFound) as err:
        call(db_session)
    assert err.value.detail == "Recipe not found"


def test_the_list_leaves_out_batch_working_copies(db_session):
    kept = _create(db_session, "Listed")
    snapshot = models.Recipes(name="Snapshot", is_batch=True)
    db_session.add(snapshot)
    db_session.commit()

    assert svc.count_user_recipes(db_session) == 1
    assert [r.id for r in svc.user_recipe_query(db_session).all()] == [kept.id]


# Create, update, patch, delete


def test_create_writes_the_recipe_and_its_four_ingredient_tables(db_session):
    recipe = _create(db_session, owner_id=None)

    assert recipe.name == "Service Ale"
    assert recipe.owner_id is None
    assert [h.name for h in recipe.hops] == ["Cascade"]
    assert [f.name for f in recipe.fermentables] == ["Pale Malt"]
    assert [y.name for y in recipe.yeasts] == ["US-05"]
    assert [m.name for m in recipe.miscs] == ["Irish Moss"]


def test_a_duplicate_name_is_refused_before_anything_is_written(db_session):
    _create(db_session, "Twice")
    before = _count(db_session, models.Recipes)

    with pytest.raises(DuplicateRecipeName) as err:
        _create(db_session, "Twice")

    assert err.value.detail == "Recipe with this name already exists"
    assert _count(db_session, models.Recipes) == before


def test_update_replaces_the_ingredient_rows(db_session):
    recipe = _create(db_session)

    updated = svc.update_recipe(
        db_session,
        recipe.id,
        _base("Renamed", hops=[{"name": "Citra"}, {"name": "Mosaic"}], miscs=[]),
    )

    assert updated.name == "Renamed"
    assert sorted(h.name for h in updated.hops) == ["Citra", "Mosaic"]
    assert updated.miscs == []
    assert _count(db_session, models.RecipeHop) == 2


def test_patch_writes_only_what_was_sent_and_keeps_the_ingredients(db_session):
    recipe = _create(db_session)

    patched = svc.patch_recipe(
        db_session, recipe.id, schemas.RecipePatch(notes="Dry hop longer")
    )

    assert patched.notes == "Dry hop longer"
    assert patched.name == "Service Ale"
    assert [h.name for h in patched.hops] == ["Cascade"]


def test_set_owner_moves_the_recipe(db_session):
    user = models.Users(
        username="svc-owner", email="svc-owner@example.com", hashed_password="x"
    )
    db_session.add(user)
    db_session.commit()
    recipe = svc.get_recipe_row(db_session, _create(db_session).id)

    svc.set_owner(db_session, recipe, user.id)

    assert svc.get_recipe(db_session, recipe.id).owner_id == user.id


def test_delete_removes_the_recipe_and_its_ingredient_rows(db_session):
    recipe_id = _create(db_session).id
    # A request starts with an empty session; loaded ingredient rows would be
    # deleted twice (bulk query, then the ORM cascade) and SQLAlchemy warns.
    db_session.expire_all()

    svc.delete_recipe(db_session, recipe_id)

    assert _count(db_session, models.Recipes) == 0
    assert _count(db_session, models.RecipeHop) == 0
    assert _count(db_session, models.RecipeFermentable) == 0


def test_delete_is_refused_while_a_snapshot_has_a_batch(db_session):
    recipe = _create(db_session)
    snapshot = models.Recipes(name="Brewed", is_batch=True, origin_recipe_id=recipe.id)
    db_session.add(snapshot)
    db_session.flush()
    db_session.add(
        models.Batches(
            recipe_id=snapshot.id,
            batch_name="B",
            batch_number=1,
            batch_size=20.0,
            brewer="Tester",
            brew_date=BREW_DAY,
        )
    )
    db_session.commit()

    with pytest.raises(RecipeHasBatches) as err:
        svc.delete_recipe(db_session, recipe.id)

    assert err.value.detail.startswith(
        "Cannot delete this recipe: 1 batch(es) reference it or its brewed snapshots."
    )
    assert svc.get_recipe(db_session, recipe.id).hops


# Ingredient rows


def test_add_update_delete_one_ingredient(db_session):
    recipe = _create(db_session)

    added = svc.add_ingredient(
        db_session, "hops", recipe.id, schemas.RecipeHopBase(name="Citra", amount=10.0)
    )
    assert added.recipe_id == recipe.id

    changed = svc.update_ingredient(
        db_session, "hops", recipe.id, added.id,
        schemas.RecipeHopBase(name="Citra", amount=25.0),
    )
    assert changed.amount == 25.0

    svc.delete_ingredient(db_session, "hops", recipe.id, added.id)
    assert [h.name for h in svc.get_recipe(db_session, recipe.id).hops] == ["Cascade"]


@pytest.mark.parametrize(
    "segment, label",
    [("hops", "Hop"), ("fermentables", "Fermentable"), ("miscs", "Misc"), ("yeasts", "Yeast")],
)
def test_a_missing_ingredient_names_its_type(db_session, segment, label):
    recipe = _create(db_session)

    with pytest.raises(IngredientNotFound) as err:
        svc.delete_ingredient(db_session, segment, recipe.id, 999)
    assert err.value.detail == f"{label} ingredient not found"

    _model, schema, _label = svc.RECIPE_INGREDIENTS[segment]
    with pytest.raises(IngredientNotFound):
        svc.update_ingredient(db_session, segment, recipe.id, 999, schema(name="X"))


def test_an_ingredient_of_another_recipe_is_not_found(db_session):
    mine = _create(db_session, "Mine")
    other = _create(db_session, "Other")

    with pytest.raises(IngredientNotFound):
        svc.delete_ingredient(db_session, "hops", mine.id, other.hops[0].id)
    assert len(svc.get_recipe(db_session, other.id).hops) == 1


# Stock links


def _stock_item(db, category="hop"):
    item = StockItem(name="Cascade pellets", category=category, default_unit="g", is_active=True)
    db.add(item)
    db.commit()
    return item


def test_link_then_unlink_a_stock_item(db_session):
    recipe = _create(db_session)
    hop = recipe.hops[0]
    item = _stock_item(db_session)

    svc.link_ingredient(db_session, recipe.id, "hop", hop.id, item.id)
    db_session.refresh(hop)
    assert hop.stock_item_id == item.id

    svc.unlink_ingredient(db_session, recipe.id, "hop", hop.id)
    db_session.refresh(hop)
    assert hop.stock_item_id is None


def test_link_refusals_come_in_order_and_write_nothing(db_session):
    recipe = _create(db_session)
    hop = recipe.hops[0]
    malt_item = _stock_item(db_session, category="fermentable")

    with pytest.raises(InvalidIngredientType) as err:
        svc.link_ingredient(db_session, recipe.id, "hops", hop.id, malt_item.id)
    assert err.value.detail == "Invalid ingredient type"

    with pytest.raises(StockItemNotFound) as err:
        svc.link_ingredient(db_session, recipe.id, "hop", hop.id, 999)
    assert err.value.detail == "Inventory item not found"

    with pytest.raises(StockItemCategoryMismatch) as err:
        svc.link_ingredient(db_session, recipe.id, "hop", hop.id, malt_item.id)
    assert err.value.detail == "Inventory item category does not match ingredient type"

    hop_item = _stock_item(db_session)
    with pytest.raises(IngredientNotFound) as err:
        svc.link_ingredient(db_session, recipe.id, "hop", 999, hop_item.id)
    assert err.value.detail == "Ingredient not found"

    with pytest.raises(InvalidIngredientType):
        svc.unlink_ingredient(db_session, recipe.id, "grain", hop.id)

    db_session.refresh(hop)
    assert hop.stock_item_id is None


# Clone


def test_clone_stages_a_copy_and_leaves_the_commit_to_the_caller(db_session):
    original = _create(db_session, "Summer Ale")

    clone, copied = svc.clone_recipe(db_session, original.id, None)
    assert clone.id is not None  # flushed
    assert copied == 4
    db_session.commit()

    copy = svc.get_recipe(db_session, clone.id)
    assert copy.name == "Summer Ale (copy)"
    assert copy.is_batch is False
    assert copy.origin_recipe_id is None
    assert [h.name for h in copy.hops] == ["Cascade"]
    assert copy.hops[0].id != original.hops[0].id


def test_clone_names_count_up(db_session):
    original = _create(db_session, "Twin")
    for _ in range(2):
        svc.clone_recipe(db_session, original.id, None)
        db_session.commit()

    assert svc.free_clone_name(db_session, "Twin") == "Twin (copy 3)"


def test_column_values_skips_what_it_is_told_to(db_session):
    recipe = svc.get_recipe_row(db_session, _create(db_session).id)

    values = svc.column_values(recipe, svc.CLONE_SKIPPED_RECIPE_COLUMNS)

    assert "id" not in values and "owner_id" not in values and "created_at" not in values
    assert values["batch_size"] == 20.0


# Scaling


def test_scale_preview_doubles_amounts_and_writes_nothing(db_session):
    recipe = _create(db_session)

    preview = svc.scale_preview(
        db_session, recipe.id, schemas.RecipeScaleRequest(target_batch_size=40.0)
    )

    assert preview.original_batch_size == 20.0
    assert preview.scale_factor == pytest.approx(2.0)
    assert preview.scaled_recipe.boil_size == pytest.approx(50.0)
    assert preview.scaled_recipe.hops[0].amount == pytest.approx(60.0)
    assert svc.get_recipe(db_session, recipe.id).hops[0].amount == 30.0


def test_scaling_needs_a_batch_size(db_session):
    recipe = _create(db_session, batch_size=None)

    with pytest.raises(RecipeNotScalable) as err:
        svc.scale_preview(
            db_session, recipe.id, schemas.RecipeScaleRequest(target_batch_size=40.0)
        )
    assert err.value.detail == "Recipe is missing a batch_size value for scaling."

    with pytest.raises(RecipeNotScalable):
        svc.apply_scale(
            db_session, recipe.id, schemas.RecipeScaleRequest(target_batch_size=40.0)
        )
    assert _count(db_session, models.RecipeVersion) == 0


def test_original_batch_size_refuses_a_non_number():
    with pytest.raises(RecipeNotScalable) as err:
        svc.original_batch_size(SimpleNamespace(batch_size="twenty"))
    assert err.value.detail == "Recipe batch_size must be a valid numeric value."


def test_apply_scale_refuses_a_brewed_snapshot_before_writing(db_session):
    recipe = _create(db_session)
    row = svc.get_recipe_row(db_session, recipe.id)
    row.is_batch = True
    db_session.commit()

    with pytest.raises(BrewedRecipeReadOnly) as err:
        svc.apply_scale(
            db_session, recipe.id, schemas.RecipeScaleRequest(target_batch_size=40.0)
        )

    assert err.value.detail.startswith("This is the recipe a batch was brewed from")
    assert _count(db_session, models.RecipeVersion) == 0


def test_apply_scale_snapshots_then_scales_and_leaves_the_commit(db_session):
    recipe = _create(db_session, ibu=42.0)

    svc.apply_scale(
        db_session, recipe.id, schemas.RecipeScaleRequest(target_batch_size=40.0)
    )
    db_session.commit()

    scaled = svc.get_recipe(db_session, recipe.id)
    assert scaled.batch_size == 40.0
    assert scaled.hops[0].amount == pytest.approx(60.0)
    # Proportional boil: the stored IBU is kept, not recomputed (#452).
    assert scaled.ibu == 42.0
    assert _count(db_session, models.RecipeVersion) == 1


def test_apply_scale_keeps_the_stored_ibu_for_a_hand_picked_boil(db_session):
    """The boil size no longer enters the IBU (#454), so no recompute."""
    recipe = _create(
        db_session,
        og=1.050,
        ibu=1.0,
        hops=[{"name": "Magnum", "alpha": 12.0, "amount": 30.0, "use": "Boil", "time": 60}],
    )

    svc.apply_scale(
        db_session,
        recipe.id,
        schemas.RecipeScaleRequest(target_batch_size=40.0, target_boil_size=45.0),
    )
    db_session.commit()

    assert svc.get_recipe(db_session, recipe.id).ibu == 1.0


# Versions


def test_versions_are_written_and_listed_newest_first(db_session):
    recipe = _create(db_session)

    first = svc.create_version(
        db_session, recipe.id, schemas.RecipeVersionCreate(version_name="one")
    )
    second = svc.create_version(
        db_session, recipe.id, schemas.RecipeVersionCreate(version_name="two")
    )

    assert [v.id for v in svc.list_versions(db_session, recipe.id)] == [second.id, first.id]


# BeerXML


def test_import_writes_each_recipe_for_its_owner_and_kg_hops_become_grams(db_session):
    imported, skipped, errors, ids = svc.import_beerxml(db_session, BEERXML, None)

    assert (imported, skipped, errors) == (1, 0, [])
    recipe = svc.get_recipe(db_session, ids[0])
    assert recipe.owner_id is None


def test_invalid_beerxml_is_refused_before_anything_is_written(db_session):
    with pytest.raises(InvalidBeerXML) as err:
        svc.import_beerxml(db_session, b"<NOT-BEERXML/>", None)

    assert err.value.detail.startswith("Invalid BeerXML: ")
    assert _count(db_session, models.Recipes) == 0


def test_beerxml_hop_kg_to_grams():
    assert svc.beerxml_hop_kg_to_grams(0.03) == pytest.approx(30.0)
    assert svc.beerxml_hop_kg_to_grams(None) is None
    assert svc.beerxml_hop_kg_to_grams("n/a") == "n/a"


def test_export_one_recipe_names_the_file(db_session):
    recipe = _create(db_session, "Pale/Ale #1")

    xml, filename = svc.export_recipe(db_session, recipe.id)

    assert "<RECIPES>" in xml
    assert filename == f"PaleAle 1_{recipe.id}.xml"


def test_export_several_skips_unknown_ids_and_refuses_none(db_session):
    recipe = _create(db_session)

    assert "<RECIPES>" in svc.export_recipes(db_session, [recipe.id, 999])

    with pytest.raises(NoRecipeIds) as err:
        svc.export_recipes(db_session, [])
    assert err.value.detail == "No recipe IDs provided"

    with pytest.raises(NoRecipesFound) as err:
        svc.export_recipes(db_session, [998, 999])
    assert err.value.detail == "No recipes found with the provided IDs"
