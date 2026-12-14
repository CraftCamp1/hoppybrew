"""Endpoint tests for the recipe_attachments router.

Exercises file I/O against a temporary upload dir: upload -> list -> download
-> update -> delete round-trip, a rejected-extension case, and 404s for
missing recipes/attachments.
"""

import io

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

import Database.Models as models
import api.endpoints.recipe_attachments as recipe_attachments_module


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    """Point the router's UPLOAD_DIR at an isolated tmp dir for each test."""
    monkeypatch.setattr(recipe_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def recipe_id(client, db_session):
    recipe = models.Recipes(
        name="Attachment Recipe",
        version=1,
        type="All Grain",
        brewer="Tester",
        batch_size=20.0,
        boil_size=25.0,
        boil_time=60,
        efficiency=75.0,
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)
    return recipe.id


def _upload(client, recipe_id, filename="notes.txt", content=b"brew notes"):
    files = {"file": (filename, io.BytesIO(content), "text/plain")}
    return client.post(
        f"/recipes/{recipe_id}/attachments",
        files=files,
        data={"category": "notes", "description": "hand notes"},
    )


def test_upload_download_delete_roundtrip(client, upload_dir, recipe_id):
    content = b"my brew day notes"

    upload = _upload(client, recipe_id, content=content)
    assert upload.status_code == 201, upload.text
    attachment = upload.json()
    attachment_id = attachment["id"]
    assert attachment["filename"] == "notes.txt"
    assert attachment["recipe_id"] == recipe_id
    assert (upload_dir / attachment["file_path"]).exists()

    # Metadata endpoint.
    meta = client.get(f"/recipes/{recipe_id}/attachments/{attachment_id}")
    assert meta.status_code == 200
    assert meta.json()["id"] == attachment_id

    # List.
    listing = client.get(f"/recipes/{recipe_id}/attachments")
    assert listing.status_code == 200
    assert [a["id"] for a in listing.json()] == [attachment_id]

    # Download returns original bytes.
    download = client.get(
        f"/recipes/{recipe_id}/attachments/{attachment_id}/download"
    )
    assert download.status_code == 200
    assert download.content == content

    # Update metadata.
    updated = client.patch(
        f"/recipes/{recipe_id}/attachments/{attachment_id}",
        json={"category": "label", "description": "front label"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["category"] == "label"
    assert updated.json()["description"] == "front label"

    # Delete removes DB row + file.
    delete = client.delete(f"/recipes/{recipe_id}/attachments/{attachment_id}")
    assert delete.status_code == 204
    assert not (upload_dir / attachment["file_path"]).exists()
    assert client.get(f"/recipes/{recipe_id}/attachments").json() == []


def test_upload_rejected_extension(client, upload_dir, recipe_id):
    files = {"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")}
    resp = client.post(f"/recipes/{recipe_id}/attachments", files=files)
    assert resp.status_code == 400
    assert "not allowed" in resp.json()["detail"]


def test_upload_unknown_recipe_returns_404(client, upload_dir):
    files = {"file": ("notes.txt", io.BytesIO(b"x"), "text/plain")}
    resp = client.post("/recipes/999/attachments", files=files)
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Recipe not found"


def test_list_unknown_recipe_returns_404(client, upload_dir):
    resp = client.get("/recipes/999/attachments")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Recipe not found"


def test_download_missing_attachment_returns_404(client, upload_dir, recipe_id):
    resp = client.get(f"/recipes/{recipe_id}/attachments/999/download")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Attachment not found"


def test_delete_missing_attachment_returns_404(client, upload_dir, recipe_id):
    resp = client.delete(f"/recipes/{recipe_id}/attachments/999")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Attachment not found"


# --------------------------------------------------------------------------
# #566: a description can be cleared; a failed upload leaves no file
# --------------------------------------------------------------------------


def _patch(client, recipe_id, attachment_id, body):
    resp = client.patch(f"/recipes/{recipe_id}/attachments/{attachment_id}", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_an_explicit_null_clears_the_description(client, upload_dir, recipe_id):
    attachment = _upload(client, recipe_id).json()
    assert attachment["description"] == "hand notes"

    cleared = _patch(client, recipe_id, attachment["id"], {"description": None})

    assert cleared["description"] is None
    assert cleared["category"] == "notes"  # not sent, so not touched


def test_leaving_the_description_out_keeps_it(client, upload_dir, recipe_id):
    attachment = _upload(client, recipe_id).json()

    updated = _patch(client, recipe_id, attachment["id"], {"category": "label"})

    assert updated["category"] == "label"
    assert updated["description"] == "hand notes"


def test_a_null_category_goes_back_to_other(client, upload_dir, recipe_id):
    attachment = _upload(client, recipe_id).json()

    updated = _patch(client, recipe_id, attachment["id"], {"category": None})

    assert updated["category"] == "other"
    assert updated["description"] == "hand notes"


class _CommitRefused(Exception):
    pass


def test_a_failed_commit_leaves_no_file_behind(client, upload_dir, recipe_id):
    def refuse(session, flush_context, instances):
        if any(isinstance(obj, models.RecipeAttachment) for obj in session.new):
            raise _CommitRefused("database refused the row")

    event.listen(Session, "before_flush", refuse)
    try:
        with pytest.raises(_CommitRefused):
            _upload(client, recipe_id)
    finally:
        event.remove(Session, "before_flush", refuse)

    assert [p for p in upload_dir.rglob("*") if p.is_file()] == []
    assert client.get(f"/recipes/{recipe_id}/attachments").json() == []
