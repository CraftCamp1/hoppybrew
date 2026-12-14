"""Security regression tests for recipe attachment routes (issue #218).

Covers:
- SVG (a scriptable format) can no longer be uploaded.
- Downloads are served as opaque binary (application/octet-stream) with
  X-Content-Type-Options: nosniff and Content-Disposition: attachment, so a
  scriptable file cannot execute in-origin even if it is already stored.
"""

import io

import pytest

import api.endpoints.recipe_attachments as attachments_module


BASE_RECIPE_PAYLOAD = {
    "name": "Attachment Security Recipe",
    "version": 1,
    "type": "Ale",
    "brewer": "Tester",
    "batch_size": 20.0,
    "boil_size": 25.0,
    "boil_time": 60,
}


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    """Redirect attachment storage to a temp dir for the duration of a test."""
    monkeypatch.setattr(attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _create_recipe(client):
    response = client.post("/recipes", json=BASE_RECIPE_PAYLOAD)
    assert response.status_code in (200, 201), response.text
    return response.json()["id"]


def test_svg_upload_is_rejected(client, upload_dir):
    recipe_id = _create_recipe(client)
    files = {"file": ("evil.svg", io.BytesIO(b"<svg onload=alert(1)></svg>"),
                      "image/svg+xml")}
    response = client.post(f"/recipes/{recipe_id}/attachments", files=files)
    assert response.status_code == 400
    assert ".svg" not in attachments_module.ALLOWED_EXTENSIONS


def test_download_is_forced_to_opaque_binary(client, upload_dir):
    recipe_id = _create_recipe(client)
    files = {"file": ("label.png", io.BytesIO(b"\x89PNG\r\n\x1a\nfake"),
                      "image/png")}
    upload = client.post(f"/recipes/{recipe_id}/attachments", files=files)
    assert upload.status_code == 201, upload.text
    attachment_id = upload.json()["id"]

    download = client.get(
        f"/recipes/{recipe_id}/attachments/{attachment_id}/download"
    )
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in download.headers["content-disposition"].lower()
