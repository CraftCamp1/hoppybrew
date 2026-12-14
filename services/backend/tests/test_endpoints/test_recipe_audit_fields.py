"""``recipes.created_at`` / ``updated_at`` as the API shows and maintains them (#318).

The migration side -- what existing rows get, on a real PostgreSQL -- is in
``tests/test_migrations/test_recipe_audit_cols_postgres.py``. This is the
application side:

- a new recipe comes back with both, and a client cannot choose either;
- a recipe from before the columns existed reads as ``null``, not as a date;
- ``updated_at`` moves when the recipe is edited -- including an edit that
  only touches its ingredient rows, which the ORM's ``onupdate`` alone would
  miss -- and ``created_at`` never moves;
- a clone and a batch's ``is_batch`` copy are stamped as themselves, not with
  the original's dates;
- a version snapshot still serialises.

SQLite keeps no zone and ``CURRENT_TIMESTAMP`` there has whole seconds, so
"moved" is shown by first setting both stamps to a date long past and then
checking they are no longer that -- never by sleeping.
"""

import json
from datetime import datetime, timezone

import pytest
from sqlalchemy import DateTime

import Database.Models as models
import Database.Schemas as schemas
from Database.timestamps import UTCDateTime

RECIPE = {
    "name": "Audited IPA",
    "version": 1,
    "type": "All Grain",
    "brewer": "Tester",
    "batch_size": 20.0,
    "boil_size": 25.0,
    "boil_time": 60,
    "hops": [{"name": "Cascade", "alpha": 5.5, "amount": 30.0, "use": "Boil", "time": 60}],
    "fermentables": [{"name": "Pale Malt", "amount": 5.0}],
}

# Aware UTC, and serialised with its offset (#318): before every timestamp was
# a ``UTCDateTime`` this came back from SQLite naive and went out with no zone.
LONG_AGO = datetime(2020, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
LONG_AGO_JSON = "2020-01-02T03:04:05Z"


def _create(client, name="Audited IPA"):
    response = client.post("/recipes", json={**RECIPE, "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _get(client, recipe_id):
    response = client.get("/recipes/%d" % recipe_id)
    assert response.status_code == 200, response.text
    return response.json()


def _age(db_session, recipe_id, created_at=LONG_AGO, updated_at=LONG_AGO):
    """Give a recipe stamps from long ago, the way an old row would have them."""
    db_session.query(models.Recipes).filter(models.Recipes.id == recipe_id).update(
        {models.Recipes.created_at: created_at, models.Recipes.updated_at: updated_at},
        synchronize_session=False,
    )
    db_session.commit()


def _aged(client, db_session, name="Audited IPA"):
    recipe = _create(client, name)
    _age(db_session, recipe["id"])
    aged = _get(client, recipe["id"])
    assert aged["created_at"] == LONG_AGO_JSON
    assert aged["updated_at"] == LONG_AGO_JSON
    return aged


def _assert_edited(client, recipe_id):
    after = _get(client, recipe_id)
    assert after["created_at"] == LONG_AGO_JSON, "created_at must never move"
    assert after["updated_at"] is not None
    assert after["updated_at"] != LONG_AGO_JSON, "updated_at did not move"
    assert after["updated_at"] > LONG_AGO_JSON
    return after


# ---------------------------------------------------------------------------
# the columns
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("column", ["created_at", "updated_at"])
def test_both_columns_are_aware_and_nullable(column):
    """``timestamptz``, and NULL allowed: an old row has no recorded date."""
    col = models.Recipes.__table__.columns[column]
    assert isinstance(col.type, UTCDateTime)
    assert isinstance(col.type.impl, DateTime)
    assert col.type.timezone is True
    assert col.nullable is True
    assert col.server_default is not None


def test_only_updated_at_is_restamped_on_update():
    columns = models.Recipes.__table__.columns
    assert columns["updated_at"].onupdate is not None
    assert columns["created_at"].onupdate is None


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------


def test_a_new_recipe_comes_back_with_both(client):
    recipe = _create(client)

    assert recipe["created_at"] is not None
    assert recipe["updated_at"] is not None
    # A timestamp, not a date and not a number.
    assert datetime.fromisoformat(recipe["created_at"].replace("Z", "+00:00"))
    assert recipe["created_at"] == recipe["updated_at"]

    listed = client.get("/recipes").json()
    assert [r["created_at"] for r in listed] == [recipe["created_at"]]


def test_a_recipe_from_before_the_columns_reads_as_null(client, db_session):
    """Not the epoch, not today: ``null`` means it was not recorded."""
    recipe = _create(client)
    _age(db_session, recipe["id"], created_at=None, updated_at=None)

    assert _get(client, recipe["id"])["created_at"] is None
    assert _get(client, recipe["id"])["updated_at"] is None
    listed = client.get("/recipes").json()
    assert listed[0]["created_at"] is None and listed[0]["updated_at"] is None


def test_the_fields_are_optional_in_the_response_schema():
    fields = schemas.Recipe.model_fields
    assert not fields["created_at"].is_required()
    assert not fields["updated_at"].is_required()
    # ...and are not something a client writes.
    assert "created_at" not in schemas.RecipeBase.model_fields
    assert "updated_at" not in schemas.RecipeBase.model_fields
    assert "created_at" not in schemas.RecipePatch.model_fields
    assert "updated_at" not in schemas.RecipePatch.model_fields


# ---------------------------------------------------------------------------
# a client cannot choose them
# ---------------------------------------------------------------------------


def test_a_create_that_sends_dates_is_not_obeyed(client):
    """Since #430 the dates are refused by name rather than dropped."""
    response = client.post(
        "/recipes",
        json={
            **RECIPE,
            "created_at": "1999-12-31T23:59:59Z",
            "updated_at": "1999-12-31T23:59:59Z",
        },
    )

    assert response.status_code == 422, response.text
    assert sorted(e["loc"][-1] for e in response.json()["detail"]) == [
        "created_at", "updated_at"
    ]
    assert client.get("/recipes").json() == []


def test_a_put_that_sends_back_what_it_read_does_not_move_created_at(
    client, db_session
):
    """Sending back the object it fetched, dates and all, is refused (#430).

    It used to be a 200 that dropped the dates; now it is a 422 that names
    them, and nothing moves. A save of the declared fields still moves
    ``updated_at`` and never ``created_at``.
    """
    aged = _aged(client, db_session)

    echoed = client.put(
        "/recipes/%d" % aged["id"],
        json={**aged, "created_at": "1999-12-31T23:59:59Z", "notes": "edited"},
    )
    assert echoed.status_code == 422
    refused = {e["loc"][1] for e in echoed.json()["detail"]}
    assert {"id", "created_at", "updated_at"} <= refused
    assert _get(client, aged["id"])["updated_at"] == LONG_AGO_JSON

    response = client.put(
        "/recipes/%d" % aged["id"],
        json={**{key: aged[key] for key in RECIPE if key not in ("hops", "fermentables")},
              "notes": "edited"},
    )

    assert response.status_code == 200, response.text
    after = _assert_edited(client, aged["id"])
    assert after["notes"] == "edited"


def test_a_patch_cannot_carry_them(client, db_session):
    """``RecipePatch`` is strict: an undeclared key is a 422, not a silent drop."""
    aged = _aged(client, db_session)

    for key in ("created_at", "updated_at"):
        response = client.patch(
            "/recipes/%d" % aged["id"], json={key: "1999-12-31T23:59:59Z"}
        )
        assert response.status_code == 422, response.text

    after = _get(client, aged["id"])
    assert after["created_at"] == LONG_AGO_JSON
    assert after["updated_at"] == LONG_AGO_JSON


# ---------------------------------------------------------------------------
# updated_at moves with an edit
# ---------------------------------------------------------------------------


def test_a_patch_moves_updated_at(client, db_session):
    aged = _aged(client, db_session)

    response = client.patch("/recipes/%d" % aged["id"], json={"notes": "dry hop more"})

    assert response.status_code == 200, response.text
    assert response.json()["updated_at"] != LONG_AGO_JSON
    _assert_edited(client, aged["id"])


def test_a_put_that_only_changes_the_ingredients_moves_updated_at(client, db_session):
    """No recipe column differs, so the ORM alone would not write the row."""
    aged = _aged(client, db_session)
    body = {key: aged[key] for key in RECIPE}
    body["hops"] = [{"name": "Citra", "alpha": 12.0, "amount": 50.0, "use": "Boil", "time": 10}]
    # The fermentable rows as read, less what a row in a request does not
    # declare (its id, recipe_id, ...): those are a 422 since #430.
    declared = schemas.RecipeFermentableBase.model_fields
    body["fermentables"] = [
        {k: v for k, v in row.items() if k in declared} for row in aged["fermentables"]
    ]

    response = client.put("/recipes/%d" % aged["id"], json=body)

    assert response.status_code == 200, response.text
    after = _assert_edited(client, aged["id"])
    assert [hop["name"] for hop in after["hops"]] == ["Citra"]


def test_adding_an_ingredient_moves_updated_at(client, db_session):
    aged = _aged(client, db_session)

    response = client.post(
        "/recipes/%d/ingredients/hops" % aged["id"],
        json={"name": "Centennial", "alpha": 9.5, "amount": 20.0, "use": "Boil", "time": 30},
    )

    assert response.status_code == 201, response.text
    _assert_edited(client, aged["id"])


def test_changing_an_ingredient_moves_updated_at(client, db_session):
    aged = _aged(client, db_session)
    hop = aged["hops"][0]

    response = client.put(
        "/recipes/%d/ingredients/hops/%d" % (aged["id"], hop["id"]),
        json={"name": "Cascade", "alpha": 5.5, "amount": 45.0, "use": "Boil", "time": 60},
    )

    assert response.status_code == 200, response.text
    _assert_edited(client, aged["id"])


def test_removing_an_ingredient_moves_updated_at(client, db_session):
    aged = _aged(client, db_session)
    fermentable = aged["fermentables"][0]

    response = client.delete(
        "/recipes/%d/ingredients/fermentables/%d" % (aged["id"], fermentable["id"])
    )

    assert response.status_code == 204, response.text
    _assert_edited(client, aged["id"])


def test_linking_and_unlinking_a_stock_item_moves_updated_at(client, db_session):
    aged = _aged(client, db_session)
    hop = aged["hops"][0]
    item = client.post(
        "/inventory/items",
        json={"name": "Cascade", "category": "hop", "default_unit": "g"},
    ).json()
    link = "/recipes/%d/ingredients/hop/%d/link" % (aged["id"], hop["id"])

    response = client.put(link, json={"stock_item_id": item["id"]})
    assert response.status_code == 200, response.text
    _assert_edited(client, aged["id"])

    _age(db_session, aged["id"])
    response = client.delete(link)
    assert response.status_code == 204, response.text
    _assert_edited(client, aged["id"])


def test_an_edit_that_is_refused_moves_nothing(client, db_session):
    aged = _aged(client, db_session)

    missing = client.put(
        "/recipes/%d/ingredients/hops/999999" % aged["id"],
        json={"name": "Nope", "amount": 1.0},
    )
    assert missing.status_code == 404
    gone = client.delete("/recipes/%d/ingredients/hops/999999" % aged["id"])
    assert gone.status_code == 404

    after = _get(client, aged["id"])
    assert after["updated_at"] == LONG_AGO_JSON


def test_reading_a_recipe_moves_nothing(client, db_session):
    aged = _aged(client, db_session)

    client.get("/recipes")
    client.get("/recipes/%d" % aged["id"])
    client.get("/recipes/%d/versions" % aged["id"])

    after = _get(client, aged["id"])
    assert after["created_at"] == LONG_AGO_JSON
    assert after["updated_at"] == LONG_AGO_JSON


def test_editing_one_recipe_does_not_stamp_another(client, db_session):
    edited = _aged(client, db_session, "Edited")
    bystander = _aged(client, db_session, "Bystander")

    response = client.post(
        "/recipes/%d/ingredients/hops" % edited["id"],
        json={"name": "Centennial", "amount": 20.0},
    )
    assert response.status_code == 201, response.text

    _assert_edited(client, edited["id"])
    assert _get(client, bystander["id"])["updated_at"] == LONG_AGO_JSON


# ---------------------------------------------------------------------------
# copies are stamped as themselves
# ---------------------------------------------------------------------------


def test_a_clone_does_not_inherit_the_originals_dates(client, db_session):
    """``clone_recipe`` copies every column it is not told to skip."""
    aged = _aged(client, db_session)

    response = client.post("/recipes/%d/clone" % aged["id"])

    assert response.status_code == 201, response.text
    clone = response.json()
    assert clone["created_at"] is not None
    assert clone["created_at"] != LONG_AGO_JSON
    assert clone["updated_at"] != LONG_AGO_JSON
    # ...and making a copy is not an edit of the original.
    original = _get(client, aged["id"])
    assert original["created_at"] == LONG_AGO_JSON
    assert original["updated_at"] == LONG_AGO_JSON


def test_a_batch_copy_is_stamped_when_the_batch_is_made(client, db_session):
    aged = _aged(client, db_session)

    response = client.post(
        "/batches",
        json={
            "recipe_id": aged["id"],
            "batch_name": "Batch 1",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": "2026-10-25",
        },
    )

    assert response.status_code == 201, response.text
    db_session.expire_all()
    copy = (
        db_session.query(models.Recipes)
        .filter(models.Recipes.id == response.json()["recipe_id"])
        .one()
    )
    assert copy.is_batch is True
    assert copy.created_at is not None
    assert copy.created_at != LONG_AGO
    # Brewing a recipe does not edit it.
    assert _get(client, aged["id"])["updated_at"] == LONG_AGO_JSON


# ---------------------------------------------------------------------------
# the snapshot
# ---------------------------------------------------------------------------


def test_a_version_snapshot_still_serialises_and_carries_the_dates(client, db_session):
    """The snapshot is ``json.dumps`` of the recipe; a datetime must not break it."""
    aged = _aged(client, db_session)

    response = client.post(
        "/recipes/%d/version" % aged["id"], json={"version_name": "before"}
    )

    assert response.status_code == 201, response.text
    snapshot = json.loads(response.json()["recipe_snapshot"])
    assert snapshot["created_at"] == LONG_AGO_JSON
    assert snapshot["updated_at"] == LONG_AGO_JSON
    # Taking a snapshot is not an edit.
    assert _get(client, aged["id"])["updated_at"] == LONG_AGO_JSON
