"""Brewed recipe snapshots: the follow-ups to #545 (#552).

1. deleting a batch removes its snapshot's attachment files;
2. a snapshot's attachments cannot be uploaded or edited, and its owner is
   changed through its batch, not ``PATCH /recipes/{id}/owner``;
3. the Brewfather import follows the recipe name rule;
4. ``GET /recipes/{id}`` names the batch a snapshot belongs to, for the
   read-only recipe page.
"""

import io
import json
import uuid

import pytest

import config
import Database.Models as models
import api.endpoints.recipe_attachments as recipe_attachments_module
from auth import get_password_hash
from Database.Models.users import Users, UserRole
from Database.timestamps import utc_now
from tests.test_endpoints.test_brewfather_import import _sample_export

READ_ONLY = "This is the recipe a batch was brewed from"


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(recipe_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _create_recipe(client, name):
    response = client.post(
        "/recipes",
        json={"name": name, "type": "All Grain", "batch_size": 20.0},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_batch(client, recipe_id, name="Snapshot Batch", number=7):
    response = client.post(
        "/batches",
        json={
            "recipe_id": recipe_id,
            "batch_name": name,
            "batch_number": number,
            "batch_size": 20.0,
            "brewer": "Tester",
            "brew_date": "2026-12-01",
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


@pytest.fixture()
def brewed(client):
    """An ordinary recipe, a batch of it, and the batch's ``is_batch`` copy."""
    origin = _create_recipe(client, "Snapshot Ale")
    batch = _create_batch(client, origin["id"])
    assert batch["recipe_id"] != origin["id"]
    return {"origin_id": origin["id"], "batch": batch, "id": batch["recipe_id"]}


def _attach_directly(db_session, upload_dir, recipe_id, name="photo.jpg"):
    """Put a file on a recipe the way an upload does, without the route.

    The upload route refuses a snapshot now, but attachments put on one before
    #552 exist, and those are the files a batch delete has to clean up.
    """
    stored = f"{uuid.uuid4().hex}.jpg"
    relative = f"recipes/{recipe_id}/{stored}"
    path = upload_dir / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"brew day")
    row = models.RecipeAttachment(
        recipe_id=recipe_id,
        filename=name,
        stored_filename=stored,
        file_path=relative,
        mime_type="image/jpeg",
        file_size=8,
        category="photo",
    )
    db_session.add(row)
    db_session.commit()
    return {"id": row.id, "path": relative}


# --------------------------------------------------------------------------
# 1. Deleting a batch removes its snapshot's attachment files
# --------------------------------------------------------------------------


def test_deleting_a_batch_removes_its_snapshot_s_attachment_files(
    client, db_session, upload_dir, brewed
):
    files = [_attach_directly(db_session, upload_dir, brewed["id"], f"{i}.jpg")
             for i in range(2)]
    kept = _attach_directly(db_session, upload_dir, brewed["origin_id"], "keep.jpg")

    response = client.delete(f"/batches/{brewed['batch']['id']}")

    assert response.status_code == 204, response.text
    assert not any((upload_dir / f["path"]).exists() for f in files)
    db_session.expire_all()
    assert db_session.get(models.Recipes, brewed["id"]) is None
    assert db_session.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.recipe_id == brewed["id"]
    ).count() == 0
    # The recipe the batch was brewed from keeps its files.
    assert (upload_dir / kept["path"]).exists()


def test_a_snapshot_file_already_gone_is_not_an_error(
    client, db_session, upload_dir, brewed
):
    gone = _attach_directly(db_session, upload_dir, brewed["id"])
    (upload_dir / gone["path"]).unlink()

    assert client.delete(f"/batches/{brewed['batch']['id']}").status_code == 204


def test_a_batch_on_an_ordinary_recipe_leaves_that_recipe_s_files(
    client, db_session, upload_dir
):
    """Only an ``is_batch`` copy goes with its batch, and only its files go."""
    recipe = _create_recipe(client, "Not A Snapshot")
    batch = models.Batches(
        recipe_id=recipe["id"], batch_name="Direct", batch_number=1,
        batch_size=20.0, brewer="Tester", brew_date=utc_now(),
    )
    db_session.add(batch)
    db_session.commit()
    kept = _attach_directly(db_session, upload_dir, recipe["id"])

    assert client.delete(f"/batches/{batch.id}").status_code == 204

    assert (upload_dir / kept["path"]).exists()
    db_session.expire_all()
    assert db_session.get(models.Recipes, recipe["id"]) is not None


# --------------------------------------------------------------------------
# 2. The remaining write paths refuse a snapshot
# --------------------------------------------------------------------------


def test_uploading_to_a_snapshot_is_refused_and_writes_no_file(
    client, db_session, upload_dir, brewed
):
    response = client.post(
        f"/recipes/{brewed['id']}/attachments",
        files={"file": ("photo.jpg", io.BytesIO(b"brew day"), "image/jpeg")},
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"].startswith(READ_ONLY)
    assert db_session.query(models.RecipeAttachment).count() == 0
    assert not any(p.is_file() for p in upload_dir.rglob("*"))


def test_editing_a_snapshot_s_attachment_is_refused(
    client, db_session, upload_dir, brewed
):
    attachment = _attach_directly(db_session, upload_dir, brewed["id"])

    response = client.patch(
        f"/recipes/{brewed['id']}/attachments/{attachment['id']}",
        json={"description": "changed"},
    )

    assert response.status_code == 409, response.text
    db_session.expire_all()
    assert db_session.get(models.RecipeAttachment, attachment["id"]).description is None


def test_a_snapshot_s_attachments_can_still_be_read_and_removed(
    client, db_session, upload_dir, brewed
):
    """Only writes are refused: a file put there before #552 is not stuck."""
    attachment = _attach_directly(db_session, upload_dir, brewed["id"])
    base = f"/recipes/{brewed['id']}/attachments"

    assert client.get(base).status_code == 200
    assert client.get(f"{base}/{attachment['id']}/download").status_code == 200
    assert client.delete(f"{base}/{attachment['id']}").status_code == 204
    assert not (upload_dir / attachment["path"]).exists()


def test_the_original_recipe_still_takes_attachments(client, upload_dir, brewed):
    response = client.post(
        f"/recipes/{brewed['origin_id']}/attachments",
        files={"file": ("notes.txt", io.BytesIO(b"notes"), "text/plain")},
    )
    assert response.status_code == 201, response.text


def test_missing_rows_still_answer_404(client, brewed):
    response = client.post(
        "/recipes/999999/attachments",
        files={"file": ("notes.txt", io.BytesIO(b"notes"), "text/plain")},
    )
    assert response.status_code == 404
    response = client.patch(
        f"/recipes/{brewed['id']}/attachments/999999", json={"description": "x"}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Attachment not found"


@pytest.fixture()
def admin_headers(client, db_session, monkeypatch):
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)
    admin = Users(
        username="snapshot-admin",
        email="snapshot-admin@example.com",
        hashed_password=get_password_hash("pw-123456789"),
        role=UserRole.admin,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    response = client.post(
        "/auth/token",
        data={"username": "snapshot-admin", "password": "pw-123456789"},  # gitleaks:allow
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}, admin.id


def test_a_snapshot_s_owner_is_changed_through_its_batch(
    client, db_session, admin_headers
):
    headers, admin_id = admin_headers
    origin = client.post(
        "/recipes", json={"name": "Owned Snapshot Ale", "type": "All Grain"},
        headers=headers,
    ).json()
    batch = client.post(
        "/batches",
        json={
            "recipe_id": origin["id"], "batch_name": "B", "batch_number": 1,
            "batch_size": 20.0, "brewer": "Tester", "brew_date": "2026-12-01",
        },
        headers=headers,
    ).json()
    snapshot_id = batch["recipe_id"]

    response = client.patch(
        f"/recipes/{snapshot_id}/owner", json={"owner_id": None}, headers=headers
    )

    assert response.status_code == 409, response.text
    assert "Change the batch's owner instead" in response.json()["detail"]
    db_session.expire_all()
    assert db_session.get(models.Recipes, snapshot_id).owner_id == admin_id

    # The batch route is the one that moves it, and it still does.
    moved = client.patch(
        f"/batches/{batch['id']}/owner", json={"owner_id": None}, headers=headers
    )
    assert moved.status_code == 200, moved.text
    db_session.expire_all()
    assert db_session.get(models.Recipes, snapshot_id).owner_id is None

    # An ordinary recipe's owner is still set on the recipe.
    ordinary = client.patch(
        f"/recipes/{origin['id']}/owner", json={"owner_id": None}, headers=headers
    )
    assert ordinary.status_code == 200, ordinary.text


# --------------------------------------------------------------------------
# 3. The Brewfather import follows the name rule
# --------------------------------------------------------------------------


def _import_brewfather(client, export):
    payload = json.dumps(export).encode("utf-8")
    response = client.post(
        "/imports/brewfather",
        files={"file": ("brewfather.json", io.BytesIO(payload), "application/json")},
    )
    assert response.status_code == 200, response.text
    return response.json()["stats"]


def _count(db_session, name, is_batch=False):
    db_session.expire_all()
    return db_session.query(models.Recipes).filter(
        models.Recipes.name == name, models.Recipes.is_batch.is_(is_batch)
    ).count()


def test_a_brewfather_recipe_whose_name_is_taken_is_skipped(client, db_session):
    _create_recipe(client, "Test IPA")

    stats = _import_brewfather(client, _sample_export())

    assert stats["recipes"] == 1
    assert stats["skipped"] == [
        "Failed to import recipe 'Test IPA': Recipe with this name already exists"
    ]
    assert _count(db_session, "Test IPA") == 1
    assert _count(db_session, "Test Pale Ale") == 1
    # The batch still imports. Its recipe was not imported, so its snapshot
    # has no origin -- as for a batch whose recipe is not in the export.
    assert stats["batches"] == 1
    snapshot = db_session.query(models.Recipes).filter(
        models.Recipes.is_batch.is_(True)
    ).one()
    assert snapshot.name == "Test IPA"
    assert snapshot.origin_recipe_id is None


def test_importing_the_same_brewfather_export_twice_adds_no_recipe(
    client, db_session
):
    first = _import_brewfather(client, _sample_export())
    assert first["recipes"] == 2 and first["skipped"] == []

    second = _import_brewfather(client, _sample_export())

    assert second["recipes"] == 0
    # The inventory and the batch are reported too since #566; this test is
    # about the two recipes.
    assert len([s for s in second["skipped"] if "import recipe" in s]) == 2
    assert _count(db_session, "Test IPA") == 1
    assert _count(db_session, "Test Pale Ale") == 1


def test_two_brewfather_recipes_with_one_name_import_the_first(client, db_session):
    export = _sample_export()
    export["data"]["recipes"][1]["name"] = "Test IPA"
    export["data"]["batches"] = []

    stats = _import_brewfather(client, export)

    assert stats["recipes"] == 1
    assert stats["skipped"] == [
        "Failed to import recipe 'Test IPA': Recipe with this name already exists"
    ]
    assert _count(db_session, "Test IPA") == 1


def test_a_brewfather_snapshot_does_not_hit_the_name_rule(client, db_session):
    """A batch's snapshot carries its recipe's name by design."""
    stats = _import_brewfather(client, _sample_export())

    assert stats["snapshot_recipes"] == 1
    assert _count(db_session, "Test IPA") == 1
    assert _count(db_session, "Test IPA", is_batch=True) == 1
    db_session.expire_all()
    origin = db_session.query(models.Recipes).filter(
        models.Recipes.name == "Test IPA", models.Recipes.is_batch.is_(False)
    ).one()
    snapshot = db_session.query(models.Recipes).filter(
        models.Recipes.is_batch.is_(True)
    ).one()
    assert snapshot.origin_recipe_id == origin.id


# --------------------------------------------------------------------------
# 4. The recipe API names a snapshot's batch
# --------------------------------------------------------------------------


def test_a_snapshot_names_its_batch_and_its_origin(client, brewed):
    body = client.get(f"/recipes/{brewed['id']}").json()

    assert body["is_batch"] is True
    assert body["origin_recipe_id"] == brewed["origin_id"]
    assert body["brewed_batch"] == {
        "id": brewed["batch"]["id"],
        "batch_name": "Snapshot Batch",
        "batch_number": 7,
        # Before brew day the page says "as planned" (#586).
        "status": "planning",
    }


def test_an_ordinary_recipe_has_no_brewed_batch(client, brewed):
    body = client.get(f"/recipes/{brewed['origin_id']}").json()

    assert body["is_batch"] is False
    assert body["brewed_batch"] is None
    listed = client.get("/recipes").json()
    assert all(r["brewed_batch"] is None for r in listed)
