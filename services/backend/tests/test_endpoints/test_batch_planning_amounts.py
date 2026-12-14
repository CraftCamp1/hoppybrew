"""The planning card saves what it shows (#604, items 1, 2 and 4).

1. **An amount typed on the malt or hop card is saved.** The card's inputs
   changed the page only, so the edit was gone on reload and never reached
   the batch's rows -- or the brew-day snapshot, which is taken from them.
   ``PATCH /batches/{id}/ingredients/{kind}/{ingredient_id}`` writes one
   amount on one of the batch's own rows.

2. **Scaling saves the amounts with the size.** The card saved ``batch_size``
   and nothing else, so after a reload the unscaled amounts stood beside the
   new size. ``POST /batches/{id}/scale`` writes every amount and the size in
   one commit, so a batch cannot be left half scaled.

4. ``PUT /batches/{id}`` does not take a ``status`` (refused since #399; the
   pins here are for the brew-day hooks that came later).
"""

import pytest

import config
import Database.Models as models
from auth import get_password_hash
from Database.Models.users import Users, UserRole
from modules import batch_service
from modules.recipe_service import calculate_recipe_metrics


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------


def _recipe(db):
    recipe = models.Recipes(
        name="Planning Pale",
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
        og=1.050,
        fg=1.010,
        # Figures the app's own recomputation would not give.
        ibu=33.3,
        est_color=7.7,
        abv=5.1,
    )
    recipe.hops = [
        models.RecipeHop(
            name="Magnum", alpha=12.0, amount=20.0, use="Boil", time=60,
            form="Pellet", display_amount="20 g",
        ),
        models.RecipeHop(
            name="Citra", alpha=13.0, amount=45.0, use="Dry Hop", time=0,
            form="Pellet",
        ),
    ]
    recipe.fermentables = [
        models.RecipeFermentable(
            name="Pale Ale Malt", type="Grain", color=3.0, amount=4.5
        ),
        models.RecipeFermentable(
            name="Crystal 60", type="Grain", color=60.0, amount=0.33
        ),
    ]
    recipe.yeasts = [
        models.RecipeYeast(
            name="US-05", type="Ale", form="Dry", amount=11.5,
            amount_is_weight=True,
        )
    ]
    recipe.miscs = [
        models.RecipeMisc(
            name="Irish Moss", type="Fining", use="Boil", amount=4.0, time=15,
            display_amount="4 g", batch_size=20.0,
        )
    ]
    db.add(recipe)
    db.commit()
    return recipe


def _create_batch(client, recipe_id, **fields):
    body = {
        "recipe_id": recipe_id,
        "batch_name": "Planning Batch",
        "batch_number": 1,
        "batch_size": 20.0,
        "brewer": "Tester",
        "brew_date": "2026-12-01",
    }
    body.update(fields)
    response = client.post("/batches", json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


@pytest.fixture()
def planned(client, db_session):
    recipe = _recipe(db_session)
    batch = _create_batch(client, recipe.id)
    return {"batch_id": batch["id"], "snapshot_id": batch["recipe_id"]}


def _batch(client, batch_id):
    response = client.get(f"/batches/{batch_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _row(batch, collection, name):
    return next(row for row in batch[collection] if row["name"] == name)


def _amounts(batch):
    return {
        collection: {row["name"]: row["amount"] for row in batch[collection]}
        for collection in (
            "inventory_fermentables",
            "inventory_hops",
            "inventory_miscs",
            "inventory_yeasts",
        )
    }


def _status(client, batch_id, status):
    response = client.put(f"/batches/{batch_id}/status", json={"status": status})
    assert response.status_code == 200, response.text
    return response.json()


def _snapshot(client, snapshot_id):
    response = client.get(f"/recipes/{snapshot_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _set_amount(client, batch_id, kind, ingredient_id, amount):
    return client.patch(
        f"/batches/{batch_id}/ingredients/{kind}/{ingredient_id}",
        json={"amount": amount},
    )


def _scale(client, batch_id, size):
    return client.post(
        f"/batches/{batch_id}/scale", json={"target_batch_size": size}
    )


# --------------------------------------------------------------------------
# 1. One amount on one of the batch's rows
# --------------------------------------------------------------------------


def test_a_malt_amount_is_saved_on_the_batch_s_row(client, planned):
    batch = _batch(client, planned["batch_id"])
    malt = _row(batch, "inventory_fermentables", "Pale Ale Malt")

    response = _set_amount(client, batch["id"], "fermentables", malt["id"], 5.2)

    assert response.status_code == 200, response.text
    # The answer is the batch, as ``GET /batches/{id}`` gives it.
    assert _row(response.json(), "inventory_fermentables", "Pale Ale Malt")[
        "amount"
    ] == 5.2
    # ... and a fresh read (a reload) has it too.
    reloaded = _batch(client, batch["id"])
    assert _row(reloaded, "inventory_fermentables", "Pale Ale Malt")["amount"] == 5.2
    # Nothing else moved.
    assert _row(reloaded, "inventory_fermentables", "Crystal 60")["amount"] == 0.33
    assert reloaded["batch_size"] == 20.0


def test_a_hop_amount_is_saved_and_its_old_display_text_is_dropped(
    client, planned
):
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert hop["display_amount"] == "20 g"

    response = _set_amount(client, batch["id"], "hops", hop["id"], 30)

    assert response.status_code == 200, response.text
    saved = _row(_batch(client, batch["id"]), "inventory_hops", "Magnum")
    assert saved["amount"] == 30
    # "20 g" beside an amount of 30 would be read before the number.
    assert not saved["display_amount"]
    # The rest of the row is what it was.
    for column in ("alpha", "use", "time", "form"):
        assert saved[column] == hop[column]


@pytest.mark.parametrize(
    "kind,collection,name,amount",
    [
        ("miscs", "inventory_miscs", "Irish Moss", 6),
        # A misc amount is a float since ``0089_column_types``: half a gram
        # is saved as half a gram, not rounded to a whole one.
        ("miscs", "inventory_miscs", "Irish Moss", 2.5),
        ("yeasts", "inventory_yeasts", "US-05", 23.0),
    ],
)
def test_misc_and_yeast_amounts_are_saved_the_same_way(
    client, planned, kind, collection, name, amount
):
    batch = _batch(client, planned["batch_id"])
    row = _row(batch, collection, name)

    response = _set_amount(client, batch["id"], kind, row["id"], amount)

    assert response.status_code == 200, response.text
    assert _row(_batch(client, batch["id"]), collection, name)["amount"] == amount


def test_a_saved_amount_reaches_the_snapshot_on_brew_day(client, planned):
    """The point of saving it: brew day takes the snapshot from these rows."""
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200

    _status(client, batch["id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    magnum = next(h for h in snapshot["hops"] if h["name"] == "Magnum")
    assert magnum["amount"] == 30
    assert snapshot["ibu"] != 33.3  # a changed hop recomputes the IBU (#586)


def test_an_ingredient_of_another_batch_is_not_found(client, db_session, planned):
    other = _create_batch(
        client, _recipe(db_session).id, batch_name="Other", batch_number=2
    )
    theirs = _row(_batch(client, other["id"]), "inventory_hops", "Magnum")

    response = _set_amount(client, planned["batch_id"], "hops", theirs["id"], 99)

    assert response.status_code == 404, response.text
    assert _row(_batch(client, other["id"]), "inventory_hops", "Magnum")[
        "amount"
    ] == 20


def test_an_id_of_another_kind_is_not_found(client, planned):
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Citra")
    malt_ids = {row["id"] for row in batch["inventory_fermentables"]}
    # A hop id that is no malt's id on this batch.
    wrong = max(malt_ids | {hop["id"]}) + 1000

    assert (
        _set_amount(client, batch["id"], "fermentables", wrong, 1).status_code == 404
    )


def test_an_unknown_batch_is_not_found(client):
    assert _set_amount(client, 999999, "hops", 1, 1).status_code == 404


def test_an_unknown_kind_is_refused(client, planned):
    response = _set_amount(client, planned["batch_id"], "waters", 1, 1)
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("amount", [-1, "nan", "inf", None, True, "a lot"])
def test_an_amount_that_is_not_an_amount_is_refused(client, planned, amount):
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    response = _set_amount(client, batch["id"], "hops", hop["id"], amount)

    assert response.status_code == 422, response.text
    assert _row(_batch(client, batch["id"]), "inventory_hops", "Magnum")[
        "amount"
    ] == 20


def test_the_amount_body_takes_no_other_key(client, planned):
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")

    response = client.patch(
        f"/batches/{batch['id']}/ingredients/hops/{hop['id']}",
        json={"amount": 30, "batch_id": 1},
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "collection", sorted(batch_service.BATCH_INGREDIENT_ROWS.values())
)
def test_the_batch_s_rows_are_read_in_the_order_they_were_written(collection):
    """A saved amount must not move its row down the planning card.

    Found in the browser, on Postgres. The four collections had no
    ``order_by``, so the rows came back in heap order -- and an UPDATE moves
    the rewritten row to the end of the heap. Until now nothing updated these
    rows, so nobody saw it; with amounts saved, the hop a brewer had just
    changed traded places with the one below it on the next load. SQLite
    hands rows back in id order whatever is declared, so the declaration is
    what is pinned (``Recipes`` got the same fix, for the same reason).
    """
    from sqlalchemy.orm import configure_mappers

    configure_mappers()
    relationship = getattr(models.Batches, collection).property

    assert relationship.order_by, f"{collection} is read in no particular order"
    assert [column.name for column in relationship.order_by] == ["id"]
    assert relationship.order_by[0].table is relationship.mapper.local_table


# --------------------------------------------------------------------------
# 2. Scaling: every amount and the size, together
# --------------------------------------------------------------------------


def test_scaling_saves_the_amounts_with_the_size(client, planned):
    response = _scale(client, planned["batch_id"], 25)

    assert response.status_code == 200, response.text
    reloaded = _batch(client, planned["batch_id"])
    assert reloaded["batch_size"] == 25
    assert _amounts(reloaded) == _amounts(response.json())
    amounts = _amounts(reloaded)
    # x 1.25, to what the card shows and a brewer can weigh: 10 g of malt,
    # a whole gram of hops.
    assert amounts["inventory_fermentables"] == {
        "Pale Ale Malt": 5.63,  # 5.625
        "Crystal 60": 0.41,  # 0.4125
    }
    assert amounts["inventory_hops"] == {"Magnum": 25, "Citra": 56}  # 56.25
    assert amounts["inventory_miscs"] == {"Irish Moss": 5}
    # The yeast is not scaled: the yeast card works the pitch out from the
    # batch size, and reads this amount as the size of one pack.
    assert amounts["inventory_yeasts"] == {"US-05": 11.5}


def test_scaling_drops_the_display_text_that_named_the_old_amounts(
    client, planned
):
    assert _scale(client, planned["batch_id"], 25).status_code == 200

    batch = _batch(client, planned["batch_id"])
    assert not _row(batch, "inventory_hops", "Magnum")["display_amount"]
    assert not _row(batch, "inventory_miscs", "Irish Moss")["display_amount"]


def test_scaling_starts_from_the_amounts_as_they_are(client, planned):
    """An amount typed on the card first is scaled like the rest."""
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200

    assert _scale(client, batch["id"], 40).status_code == 200

    assert _row(_batch(client, batch["id"]), "inventory_hops", "Magnum")[
        "amount"
    ] == 60


def test_scaling_to_the_size_it_has_changes_nothing(client, planned):
    before = _batch(client, planned["batch_id"])

    assert _scale(client, planned["batch_id"], 20).status_code == 200

    after = _batch(client, planned["batch_id"])
    assert _amounts(after) == _amounts(before)
    # Not even the display text: nothing was rescaled.
    assert _row(after, "inventory_hops", "Magnum")["display_amount"] == "20 g"


def test_a_small_amount_is_not_scaled_down_to_nothing(client, planned):
    """0.33 kg of crystal at a twentieth is 16.5 g: 0.02 kg, never 0."""
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert _set_amount(client, batch["id"], "hops", hop["id"], 4).status_code == 200

    assert _scale(client, batch["id"], 1).status_code == 200

    amounts = _amounts(_batch(client, batch["id"]))
    assert amounts["inventory_fermentables"]["Crystal 60"] == 0.02
    # 4 g x 0.05 = 0.2 g: kept as 0.2, because rounding it to a whole gram
    # would turn a hop addition into "leave it out".
    assert amounts["inventory_hops"]["Magnum"] == pytest.approx(0.2)


def test_a_missing_amount_stays_missing(client, db_session, planned):
    row = (
        db_session.query(models.InventoryHop)
        .filter(models.InventoryHop.batch_id == planned["batch_id"])
        .filter(models.InventoryHop.name == "Citra")
        .one()
    )
    row.amount = None
    db_session.commit()

    assert _scale(client, planned["batch_id"], 25).status_code == 200

    assert (
        _row(_batch(client, planned["batch_id"]), "inventory_hops", "Citra")["amount"]
        is None
    )


def test_a_misc_is_scaled_to_a_fraction_of_a_gram(client, planned):
    """4 g of finings in 23 L instead of 20 is 4.6 g, and is saved as 4.6.

    ``inventory_miscs.amount`` and ``.batch_size`` were integers until
    ``0089_column_types``, and a scaled misc was rounded to a whole unit:
    5 g here, which is 9% over. The misc's own ``batch_size`` follows the
    batch, without the float's tail (23 L back to 19 is 19, not
    19.000000000000004).
    """
    assert _scale(client, planned["batch_id"], 23).status_code == 200

    moss = _row(_batch(client, planned["batch_id"]), "inventory_miscs", "Irish Moss")
    assert moss["amount"] == 4.6
    assert moss["batch_size"] == 23

    assert _scale(client, planned["batch_id"], 19).status_code == 200

    moss = _row(_batch(client, planned["batch_id"]), "inventory_miscs", "Irish Moss")
    assert moss["amount"] == 3.8
    assert moss["batch_size"] == 19


@pytest.mark.parametrize("size", [0, -5, "nan", "inf", None, True])
def test_a_size_that_is_not_a_size_is_refused(client, planned, size):
    before = _batch(client, planned["batch_id"])

    response = _scale(client, planned["batch_id"], size)

    assert response.status_code == 422, response.text
    after = _batch(client, planned["batch_id"])
    assert after["batch_size"] == 20
    assert _amounts(after) == _amounts(before)


def test_a_batch_with_no_size_cannot_be_scaled(client, db_session, planned):
    """There is no factor from 0 L; the amounts are left exactly as they were."""
    response = client.put(f"/batches/{planned['batch_id']}", json={"batch_size": 0})
    assert response.status_code == 200, response.text
    before = _batch(client, planned["batch_id"])

    response = _scale(client, planned["batch_id"], 25)

    assert response.status_code == 400, response.text
    assert "size" in response.json()["detail"]
    after = _batch(client, planned["batch_id"])
    assert after["batch_size"] == 0
    assert _amounts(after) == _amounts(before)


def test_scaling_an_unknown_batch_is_not_found(client):
    assert _scale(client, 999999, 25).status_code == 404


def test_a_failed_scale_leaves_nothing_half_scaled(
    client, db_session, planned, monkeypatch
):
    """One commit: if anything fails, neither the size nor an amount is saved."""
    before = _batch(client, planned["batch_id"])
    real = batch_service._scaled_amount
    calls = []

    def fails_on_the_third(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("the third row could not be scaled")
        return real(*args, **kwargs)

    monkeypatch.setattr(batch_service, "_scaled_amount", fails_on_the_third)
    batch = batch_service.get_batch(db_session, planned["batch_id"])
    with pytest.raises(RuntimeError):
        batch_service.scale_batch(db_session, batch, 25.0)
    db_session.rollback()
    monkeypatch.undo()

    after = _batch(client, planned["batch_id"])
    assert len(calls) == 3
    assert after["batch_size"] == 20
    assert _amounts(after) == _amounts(before)


def test_the_plain_size_field_still_saves_a_size_and_no_amount(client, planned):
    """``PUT /batches/{id}`` with ``batch_size`` is the edit dialog's size
    field: it corrects the size and leaves the amounts alone."""
    before = _batch(client, planned["batch_id"])

    response = client.put(f"/batches/{planned['batch_id']}", json={"batch_size": 30})

    assert response.status_code == 200, response.text
    after = _batch(client, planned["batch_id"])
    assert after["batch_size"] == 30
    assert _amounts(after) == _amounts(before)


# --------------------------------------------------------------------------
# 2b. A scaled batch on brew day
# --------------------------------------------------------------------------


def test_brew_day_takes_the_scaled_amounts_and_the_size(client, planned):
    assert _scale(client, planned["batch_id"], 25).status_code == 200

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["batch_size"] == 25
    # The boil follows the batch, as it does when a recipe is scaled.
    assert snapshot["boil_size"] == pytest.approx(31.25)
    assert {h["name"]: h["amount"] for h in snapshot["hops"]} == {
        "Magnum": 25, "Citra": 56,
    }
    assert {f["name"]: f["amount"] for f in snapshot["fermentables"]} == {
        "Pale Ale Malt": 5.63, "Crystal 60": 0.41,
    }


def test_scaling_alone_keeps_the_stored_ibu_and_colour(client, planned):
    """The same beer, more of it: nothing to recompute (as for a scaled
    recipe), so an imported figure is not swapped for the app's own."""
    assert _scale(client, planned["batch_id"], 25).status_code == 200

    _status(client, planned["batch_id"], "brewing")

    snapshot = _snapshot(client, planned["snapshot_id"])
    assert (snapshot["ibu"], snapshot["est_color"], snapshot["abv"]) == (
        33.3, 7.7, 5.1,
    )


def test_a_hop_changed_after_scaling_recomputes_the_ibu_at_the_new_size(
    client, db_session, planned
):
    assert _scale(client, planned["batch_id"], 25).status_code == 200
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert _set_amount(client, batch["id"], "hops", hop["id"], 40).status_code == 200

    _status(client, batch["id"], "brewing")

    db_session.expire_all()
    snapshot_row = db_session.get(models.Recipes, planned["snapshot_id"])
    assert snapshot_row.batch_size == 25
    expected = calculate_recipe_metrics(snapshot_row, 25.0, snapshot_row.boil_size)
    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["ibu"] == pytest.approx(expected.ibu)
    assert snapshot["ibu"] != 33.3
    # The malts were only scaled.
    assert snapshot["est_color"] == 7.7


def test_a_size_changed_without_its_amounts_recomputes_at_that_size(
    client, db_session, planned
):
    """The edit dialog's size field, or a batch scaled before #604: the same
    hops and malt in more wort is a thinner beer, and the snapshot says so."""
    response = client.put(f"/batches/{planned['batch_id']}", json={"batch_size": 30})
    assert response.status_code == 200, response.text

    _status(client, planned["batch_id"], "brewing")

    db_session.expire_all()
    snapshot_row = db_session.get(models.Recipes, planned["snapshot_id"])
    expected = calculate_recipe_metrics(snapshot_row, 30.0, snapshot_row.boil_size)
    snapshot = _snapshot(client, planned["snapshot_id"])
    assert snapshot["batch_size"] == 30
    assert {h["name"]: h["amount"] for h in snapshot["hops"]} == {
        "Magnum": 20, "Citra": 45,
    }
    assert snapshot["ibu"] == pytest.approx(expected.ibu)
    assert snapshot["est_color"] == pytest.approx(expected.srm)
    assert snapshot["ibu"] != 33.3


# --------------------------------------------------------------------------
# A viewer reads; only a writer changes (#217, #309)
# --------------------------------------------------------------------------


def _token_for(client, db, username, role):
    db.add(
        Users(
            username=username,
            email=f"{username}@example.com",
            hashed_password=get_password_hash("pw12345678"),
            role=role,
            is_active=True,
        )
    )
    db.commit()
    response = client.post(
        "/auth/token", data={"username": username, "password": "pw12345678"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_a_viewer_can_neither_save_an_amount_nor_scale(
    client, db_session, planned, monkeypatch
):
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    viewer = _token_for(client, db_session, "planning_viewer", UserRole.viewer)
    brewer = _token_for(client, db_session, "planning_brewer", UserRole.brewer)
    amount_url = f"/batches/{batch['id']}/ingredients/hops/{hop['id']}"
    scale_url = f"/batches/{batch['id']}/scale"

    assert client.patch(amount_url, json={"amount": 30}).status_code == 401
    assert (
        client.patch(amount_url, json={"amount": 30}, headers=viewer).status_code
        == 403
    )
    assert (
        client.post(
            scale_url, json={"target_batch_size": 25}, headers=viewer
        ).status_code
        == 403
    )
    unchanged = client.get(f"/batches/{batch['id']}", headers=viewer).json()
    assert unchanged["batch_size"] == 20
    assert _row(unchanged, "inventory_hops", "Magnum")["amount"] == 20

    assert (
        client.patch(amount_url, json={"amount": 30}, headers=brewer).status_code
        == 200
    )
    assert (
        client.post(
            scale_url, json={"target_batch_size": 25}, headers=brewer
        ).status_code
        == 200
    )


# --------------------------------------------------------------------------
# 4. The status has one door
# --------------------------------------------------------------------------


def test_put_cannot_start_brew_day_behind_the_state_machine(client, planned):
    """``PUT /batches/{id}`` with a ``status`` is a 422 (#399), so the brew-day
    hooks cannot be skipped: no status change, no history row, and the
    snapshot is not taken."""
    batch = _batch(client, planned["batch_id"])
    hop = _row(batch, "inventory_hops", "Magnum")
    assert _set_amount(client, batch["id"], "hops", hop["id"], 30).status_code == 200

    response = client.put(f"/batches/{batch['id']}", json={"status": "brewing"})

    assert response.status_code == 422, response.text
    assert "/batches/{id}/status" in response.text
    assert _batch(client, batch["id"])["status"] == "planning"
    history = client.get(f"/batches/{batch['id']}/workflow").json()
    assert [row["to_status"] for row in history] == ["planning"]
    magnum = next(
        h for h in _snapshot(client, planned["snapshot_id"])["hops"]
        if h["name"] == "Magnum"
    )
    assert magnum["amount"] == 20  # still the recipe as planned


@pytest.mark.parametrize("status", ["fermenting", "archived", None, "nonsense"])
def test_put_refuses_every_status_value(client, planned, status):
    response = client.put(
        f"/batches/{planned['batch_id']}",
        json={"status": status, "batch_name": "Renamed"},
    )

    assert response.status_code == 422, response.text
    batch = _batch(client, planned["batch_id"])
    assert (batch["status"], batch["batch_name"]) == ("planning", "Planning Batch")


def test_no_other_batch_write_schema_takes_a_status():
    """Only ``PUT /batches/{id}/status`` and ``POST /batches`` (a new batch's
    first status) declare one; ``BatchUpdate`` declares it to refuse it."""
    import Database.Schemas as schemas

    assert "status" not in schemas.BatchIngredientAmountUpdate.model_fields
    assert "status" not in schemas.BatchScaleRequest.model_fields
    with pytest.raises(ValueError, match="status cannot be set"):
        schemas.BatchUpdate(status="brewing")
