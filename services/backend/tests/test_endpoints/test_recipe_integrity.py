"""Recipe write integrity (#545).

Six bugs found while moving the recipes router into ``modules/recipe_service``
(#544), one section each:

1. ``POST /recipes`` committed the recipe before its ingredients;
2. the unique-name rule ran on ``POST /recipes`` only;
3. a brewed snapshot (``is_batch``) could be rewritten by PUT, PATCH, the
   ingredient routes and the stock links;
4. the BeerXML import put raw exception text in its ``errors``;
5. deleting a recipe left its attachment files on disk;
6. the export's ``Content-Disposition`` filename was not quoted.
"""

import io
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

import Database.Models as models
import api.endpoints.recipe_attachments as recipe_attachments_module
from Database.Models.stock_ledger import StockItem
from Database.timestamps import utc_now
from main import app


def _client_seeing_500s():
    """A client that answers a server error with its 500 instead of raising."""
    return TestClient(
        app, base_url="http://testserver/api", raise_server_exceptions=False
    )


def _body(name, **fields):
    return {
        "name": name,
        "version": 1,
        "type": "All Grain",
        "batch_size": 20.0,
        "hops": [],
        "fermentables": [],
        "yeasts": [],
        "miscs": [],
        **fields,
    }


HOP = {"name": "Magnum", "amount": 12.0, "alpha": 12.0, "use": "Boil", "time": 60}


def _create(client, name, **fields):
    response = client.post("/recipes", json=_body(name, **fields))
    assert response.status_code == 201, response.text
    return response.json()


def _snapshot(db_session, origin_id, name):
    """A brewed snapshot as ``create_batch`` writes one, with one hop."""
    snapshot = models.Recipes(
        name=name, is_batch=True, origin_recipe_id=origin_id, batch_size=20.0
    )
    db_session.add(snapshot)
    db_session.flush()
    db_session.add(models.RecipeHop(recipe_id=snapshot.id, **HOP))
    db_session.commit()
    return snapshot.id


def _names(db_session, name):
    db_session.expire_all()
    return db_session.query(models.Recipes).filter(models.Recipes.name == name).count()


# --------------------------------------------------------------------------
# 1. Create is one transaction
# --------------------------------------------------------------------------


def test_a_failed_ingredient_write_leaves_no_recipe_behind(client, db_session):
    """The recipe and its ingredients commit together or not at all.

    The hop insert is made to fail. Before #545 the recipe row was already
    committed by then, so it stayed with no ingredients, and the retry was
    refused because the half-made recipe held the name.
    """
    def refuse(*_args):
        raise RuntimeError("simulated ingredient write failure")

    event.listen(models.RecipeHop, "before_insert", refuse)
    try:
        with _client_seeing_500s() as client:
            response = client.post("/recipes", json=_body("Half Made", hops=[HOP]))
    finally:
        event.remove(models.RecipeHop, "before_insert", refuse)

    assert response.status_code == 500
    assert _names(db_session, "Half Made") == 0
    assert db_session.query(models.RecipeHop).count() == 0


def test_the_retry_after_a_failed_create_succeeds(client, db_session):
    def refuse(*_args):
        raise RuntimeError("simulated ingredient write failure")

    event.listen(models.RecipeHop, "before_insert", refuse)
    try:
        with _client_seeing_500s() as failing:
            failing.post("/recipes", json=_body("Retry Ale", hops=[HOP]))
    finally:
        event.remove(models.RecipeHop, "before_insert", refuse)

    retry = client.post("/recipes", json=_body("Retry Ale", hops=[HOP]))
    assert retry.status_code == 201, retry.text
    assert len(retry.json()["hops"]) == 1


# --------------------------------------------------------------------------
# 2. One name rule for every path that writes a name
# --------------------------------------------------------------------------


def test_post_still_refuses_a_taken_name(client):
    _create(client, "Pale")
    response = client.post("/recipes", json=_body("Pale"))
    assert response.status_code == 400
    assert response.json()["detail"] == "Recipe with this name already exists"


def test_the_rule_is_case_sensitive_as_post_has_always_been(client):
    _create(client, "Pale")
    assert client.post("/recipes", json=_body("pale")).status_code == 201


@pytest.mark.parametrize("method", ["put", "patch"])
def test_a_rename_onto_a_taken_name_is_refused(client, db_session, method):
    _create(client, "Taken")
    mine = _create(client, "Mine")

    body = _body("Taken") if method == "put" else {"name": "Taken"}
    response = getattr(client, method)(f"/recipes/{mine['id']}", json=body)

    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Recipe with this name already exists"
    assert _names(db_session, "Taken") == 1
    assert _names(db_session, "Mine") == 1


@pytest.mark.parametrize("method", ["put", "patch"])
def test_a_recipe_already_sharing_its_name_can_still_be_edited(
    client, db_session, method
):
    """Live has ordinary recipes that share a name (ids 8/9, 1/4, 21/23).

    The rule only runs when the name changes, so those stay editable without
    being renamed first.
    """
    first = _create(client, "Twin")
    twin = models.Recipes(name="Twin", is_batch=False, batch_size=20.0)
    db_session.add(twin)
    db_session.commit()

    body = (
        _body("Twin", notes="edited")
        if method == "put"
        else {"name": "Twin", "notes": "edited"}
    )
    response = getattr(client, method)(f"/recipes/{first['id']}", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["notes"] == "edited"


def test_a_rename_to_another_recipe_s_snapshot_name_is_refused(client, db_session):
    """Snapshots count, as they always have on POST."""
    other = _create(client, "Other")
    _snapshot(db_session, other["id"], "Brewed Name")
    mine = _create(client, "Mine")

    response = client.patch(f"/recipes/{mine['id']}", json={"name": "Brewed Name"})
    assert response.status_code == 400


def test_a_recipe_can_take_its_own_name_back_from_its_snapshot(client, db_session):
    """Its own brewed snapshot carries its old name; that is not a collision."""
    recipe = _create(client, "IPA")
    _snapshot(db_session, recipe["id"], "IPA")

    away = client.patch(f"/recipes/{recipe['id']}", json={"name": "IPA v2"})
    assert away.status_code == 200, away.text
    back = client.patch(f"/recipes/{recipe['id']}", json={"name": "IPA"})
    assert back.status_code == 200, back.text


def test_clone_names_are_never_refused(client):
    original = _create(client, "Clone Me")
    first = client.post(f"/recipes/{original['id']}/clone")
    second = client.post(f"/recipes/{original['id']}/clone")
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["name"] == "Clone Me (copy)"
    assert second.json()["name"] == "Clone Me (copy 2)"


def test_a_version_snapshot_does_not_hit_the_name_rule(client):
    recipe = _create(client, "Versioned")
    response = client.post(
        f"/recipes/{recipe['id']}/version", json={"version_name": "v1"}
    )
    assert response.status_code == 201, response.text


BEERXML = b"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES>
<RECIPE>
 <NAME>Imported Twice</NAME>
 <VERSION>1</VERSION>
 <TYPE>All Grain</TYPE>
 <BATCH_SIZE>20.0</BATCH_SIZE>
</RECIPE>
<RECIPE>
 <NAME>Fresh Import</NAME>
 <VERSION>1</VERSION>
 <TYPE>All Grain</TYPE>
 <BATCH_SIZE>20.0</BATCH_SIZE>
</RECIPE>
</RECIPES>
"""


def _import(client, content=BEERXML):
    files = {"file": ("r.xml", io.BytesIO(content), "application/xml")}
    response = client.post("/recipes/import/beerxml", files=files)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_import_skips_a_taken_name_with_a_per_recipe_error(client, db_session):
    _create(client, "Imported Twice")

    data = _import(client)

    assert data["imported_count"] == 1
    assert data["skipped_count"] == 1
    assert data["errors"] == [
        "Failed to import recipe 'Imported Twice': "
        "Recipe with this name already exists"
    ]
    assert _names(db_session, "Imported Twice") == 1
    assert _names(db_session, "Fresh Import") == 1


def test_importing_the_same_file_twice_imports_nothing_the_second_time(client):
    assert _import(client)["imported_count"] == 2
    again = _import(client)
    assert again["imported_count"] == 0
    assert again["skipped_count"] == 2


# --------------------------------------------------------------------------
# 3. A brewed snapshot is read-only
# --------------------------------------------------------------------------


@pytest.fixture()
def brewed(client, db_session):
    """An ordinary recipe and its brewed snapshot, plus a hop stock item."""
    origin = _create(client, "Brewed Ale")
    snapshot_id = _snapshot(db_session, origin["id"], "Brewed Ale")
    hop_id = (
        db_session.query(models.RecipeHop.id)
        .filter(models.RecipeHop.recipe_id == snapshot_id)
        .scalar()
    )
    item = StockItem(name="Magnum pellets", category="hop", default_unit="g", is_active=True)
    db_session.add(item)
    db_session.commit()
    return {"id": snapshot_id, "hop_id": hop_id, "stock_item_id": item.id}


def _snapshot_state(db_session, snapshot_id):
    db_session.expire_all()
    recipe = db_session.get(models.Recipes, snapshot_id)
    hops = (
        db_session.query(models.RecipeHop)
        .filter(models.RecipeHop.recipe_id == snapshot_id)
        .all()
    )
    return (
        recipe.name,
        recipe.notes,
        recipe.batch_size,
        [(h.name, h.amount, h.stock_item_id) for h in hops],
    )


WRITES = {
    "put": lambda c, b: c.put(f"/recipes/{b['id']}", json=_body("Changed", notes="x")),
    "patch": lambda c, b: c.patch(f"/recipes/{b['id']}", json={"notes": "x"}),
    "add ingredient": lambda c, b: c.post(
        f"/recipes/{b['id']}/ingredients/hops", json=HOP
    ),
    "update ingredient": lambda c, b: c.put(
        f"/recipes/{b['id']}/ingredients/hops/{b['hop_id']}",
        json={**HOP, "amount": 99.0},
    ),
    "delete ingredient": lambda c, b: c.delete(
        f"/recipes/{b['id']}/ingredients/hops/{b['hop_id']}"
    ),
    "link stock": lambda c, b: c.put(
        f"/recipes/{b['id']}/ingredients/hop/{b['hop_id']}/link",
        json={"stock_item_id": b["stock_item_id"]},
    ),
}


@pytest.mark.parametrize("write", list(WRITES))
def test_a_brewed_snapshot_cannot_be_rewritten(client, db_session, brewed, write):
    before = _snapshot_state(db_session, brewed["id"])

    response = WRITES[write](client, brewed)

    assert response.status_code == 409, response.text
    assert response.json()["detail"].startswith(
        "This is the recipe a batch was brewed from"
    )
    assert _snapshot_state(db_session, brewed["id"]) == before


def test_a_brewed_snapshot_s_stock_link_cannot_be_removed(client, db_session, brewed):
    hop = db_session.get(models.RecipeHop, brewed["hop_id"])
    hop.stock_item_id = brewed["stock_item_id"]
    db_session.commit()

    response = client.delete(
        f"/recipes/{brewed['id']}/ingredients/hop/{brewed['hop_id']}/link"
    )

    assert response.status_code == 409, response.text
    db_session.expire_all()
    assert db_session.get(models.RecipeHop, brewed["hop_id"]).stock_item_id == (
        brewed["stock_item_id"]
    )


def test_the_recipe_a_snapshot_came_from_stays_editable(client, db_session, brewed):
    origin_id = db_session.get(models.Recipes, brewed["id"]).origin_recipe_id
    response = client.patch(f"/recipes/{origin_id}", json={"notes": "next time"})
    assert response.status_code == 200, response.text


def test_missing_rows_still_answer_404_not_409(client, brewed):
    """The guard runs after the lookups, so their answers are unchanged."""
    assert client.patch("/recipes/99999", json={"notes": "x"}).status_code == 404
    response = client.delete(f"/recipes/{brewed['id']}/ingredients/hops/99999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Hop ingredient not found"


# --------------------------------------------------------------------------
# 4. Import errors do not leak exception text
# --------------------------------------------------------------------------


def test_an_import_failure_reports_a_safe_message(client, db_session, caplog):
    secret = 'relation "recipe_hops" violates constraint secret_internal_name'

    def refuse(*_args):
        raise RuntimeError(secret)

    event.listen(models.RecipeHop, "before_insert", refuse)
    try:
        data = _import(
            client,
            b"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES><RECIPE>
 <NAME>Leaky</NAME><VERSION>1</VERSION><BATCH_SIZE>20.0</BATCH_SIZE>
 <HOPS><HOP><NAME>Cascade</NAME><VERSION>1</VERSION><ALPHA>5.5</ALPHA>
 <AMOUNT>0.02</AMOUNT><USE>Boil</USE><TIME>60</TIME></HOP></HOPS>
</RECIPE></RECIPES>
""",
        )
    finally:
        event.remove(models.RecipeHop, "before_insert", refuse)

    assert data["imported_count"] == 0
    assert data["errors"] == ["Failed to import recipe 'Leaky': it could not be saved."]
    assert secret not in str(data)
    # Logged server-side instead, with the exception.
    assert any(
        r.exc_info and secret in str(r.exc_info[1]) for r in caplog.records
    )
    assert _names(db_session, "Leaky") == 0


# --------------------------------------------------------------------------
# 5. Deleting a recipe removes its attachment files
# --------------------------------------------------------------------------


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(recipe_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _attach(client, recipe_id, name):
    response = client.post(
        f"/recipes/{recipe_id}/attachments",
        files={"file": (name, io.BytesIO(b"notes"), "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()["file_path"]


def test_deleting_a_recipe_removes_its_attachment_files(client, upload_dir):
    recipe = _create(client, "With Files")
    keep = _create(client, "Keeps Its Files")
    paths = [_attach(client, recipe["id"], f"n{i}.txt") for i in range(2)]
    kept = _attach(client, keep["id"], "keep.txt")
    assert all((upload_dir / p).exists() for p in paths)

    response = client.delete(f"/recipes/{recipe['id']}")

    assert response.status_code == 204, response.text
    assert not any((upload_dir / p).exists() for p in paths)
    assert (upload_dir / kept).exists()


def test_an_attachment_file_already_gone_is_not_an_error(client, upload_dir):
    recipe = _create(client, "Missing File")
    path = _attach(client, recipe["id"], "gone.txt")
    (upload_dir / path).unlink()

    assert client.delete(f"/recipes/{recipe['id']}").status_code == 204


def test_a_refused_delete_keeps_the_files(client, db_session, upload_dir):
    recipe = _create(client, "Has A Batch")
    path = _attach(client, recipe["id"], "keep.txt")
    db_session.add(models.Batches(
        recipe_id=recipe["id"], batch_name="B", batch_number=1, batch_size=20.0,
        brewer="Tester", brew_date=utc_now(),
    ))
    db_session.commit()

    assert client.delete(f"/recipes/{recipe['id']}").status_code == 409
    assert (upload_dir / path).exists()


# --------------------------------------------------------------------------
# 6. The export filename is quoted
# --------------------------------------------------------------------------


def test_the_export_filename_is_quoted_with_a_utf8_form(client):
    recipe = _create(client, "Světlé IPA")

    response = client.get(f"/recipes/{recipe['id']}/export/beerxml")

    assert response.status_code == 200, response.text
    real = f"Světlé IPA_{recipe['id']}.xml"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="Svetle IPA_{recipe["id"]}.xml"; '
        f"filename*=UTF-8''{quote(real, safe='')}"
    )


def test_an_ascii_name_with_a_space_is_one_quoted_filename(client):
    recipe = _create(client, "My IPA")
    response = client.get(f"/recipes/{recipe['id']}/export/beerxml")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="My IPA_{recipe["id"]}.xml"'
    )


def test_quotes_and_backslashes_are_escaped():
    from utils.content_disposition import attachment_disposition

    assert attachment_disposition('a"b\\c.xml') == 'attachment; filename="a\\"b\\\\c.xml"'
