"""Endpoint tests for the order_attachments router.

Exercises file I/O against a temporary upload dir: upload -> list -> download
-> delete round-trip, a rejected-extension case, and 404s for missing records.
"""

import io

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

import api.endpoints.order_attachments as order_attachments_module
import Database.Models as models


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    """Point the router's UPLOAD_DIR at an isolated tmp dir for each test."""
    monkeypatch.setattr(order_attachments_module, "UPLOAD_DIR", tmp_path)
    return tmp_path


def _upload(client, order_ref="PO-1", filename="invoice.pdf", content=b"%PDF-1.4 test"):
    files = {"file": (filename, io.BytesIO(content), "application/pdf")}
    return client.post(
        f"/inventory/orders/{order_ref}/attachments",
        files=files,
        data={"category": "invoice", "description": "test upload"},
    )


def test_upload_download_delete_roundtrip(client, upload_dir):
    order_ref = "PO-1"
    content = b"%PDF-1.4 hello world"

    upload = _upload(client, order_ref=order_ref, content=content)
    assert upload.status_code == 201, upload.text
    attachment = upload.json()
    attachment_id = attachment["id"]
    assert attachment["filename"] == "invoice.pdf"
    assert attachment["order_reference"] == order_ref
    assert attachment["download_url"].endswith(f"/{attachment_id}/download")

    # The file physically landed under the tmp upload dir.
    assert (upload_dir / attachment["file_path"]).exists()

    # List shows the attachment.
    listing = client.get(f"/inventory/orders/{order_ref}/attachments")
    assert listing.status_code == 200
    assert [a["id"] for a in listing.json()] == [attachment_id]

    # Download returns the original bytes.
    download = client.get(
        f"/inventory/orders/{order_ref}/attachments/{attachment_id}/download"
    )
    assert download.status_code == 200
    assert download.content == content

    # Delete removes both the DB row and the file.
    delete = client.delete(
        f"/inventory/orders/{order_ref}/attachments/{attachment_id}"
    )
    assert delete.status_code == 204
    assert not (upload_dir / attachment["file_path"]).exists()
    assert client.get(f"/inventory/orders/{order_ref}/attachments").json() == []


def test_upload_rejected_extension(client, upload_dir):
    files = {"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")}
    resp = client.post("/inventory/orders/PO-2/attachments", files=files)
    assert resp.status_code == 400
    assert "not allowed" in resp.json()["detail"]


def test_download_missing_attachment_returns_404(client, upload_dir):
    resp = client.get("/inventory/orders/PO-3/attachments/999/download")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Attachment not found"


def test_delete_missing_attachment_returns_404(client, upload_dir):
    resp = client.delete("/inventory/orders/PO-3/attachments/999")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Attachment not found"


class _CommitRefused(Exception):
    pass


def test_a_failed_commit_leaves_no_file_behind(client, upload_dir):
    """#566: the file is written first; a refused row must not orphan it."""
    def refuse(session, flush_context, instances):
        if any(isinstance(obj, models.OrderAttachment) for obj in session.new):
            raise _CommitRefused("database refused the row")

    event.listen(Session, "before_flush", refuse)
    try:
        with pytest.raises(_CommitRefused):
            _upload(client, order_ref="PO-ORPHAN")
    finally:
        event.remove(Session, "before_flush", refuse)

    assert [p for p in upload_dir.rglob("*") if p.is_file()] == []
    assert client.get("/inventory/orders/PO-ORPHAN/attachments").json() == []
    # And the next upload still works: the session was rolled back.
    assert _upload(client, order_ref="PO-ORPHAN").status_code == 201


def test_a_failed_delete_commit_keeps_the_file(client, upload_dir):
    """#568: the row goes first and the file only after the commit, so a
    refused delete leaves the attachment whole (it used to unlink the file
    first, leaving a row whose download 404s)."""
    attachment = _upload(client, order_ref="PO-KEEP").json()
    stored = upload_dir / attachment["file_path"]
    assert stored.exists()

    def refuse(session, flush_context, instances):
        if any(isinstance(obj, models.OrderAttachment) for obj in session.deleted):
            raise _CommitRefused("database refused the delete")

    event.listen(Session, "before_flush", refuse)
    try:
        with pytest.raises(_CommitRefused):
            client.delete(f"/inventory/orders/PO-KEEP/attachments/{attachment['id']}")
    finally:
        event.remove(Session, "before_flush", refuse)

    assert stored.exists()
    listing = client.get("/inventory/orders/PO-KEEP/attachments").json()
    assert [a["id"] for a in listing] == [attachment["id"]]
    download = client.get(
        f"/inventory/orders/PO-KEEP/attachments/{attachment['id']}/download"
    )
    assert download.status_code == 200

    # Once the commit goes through, the file goes with the row.
    delete = client.delete(f"/inventory/orders/PO-KEEP/attachments/{attachment['id']}")
    assert delete.status_code == 204
    assert not stored.exists()


def test_a_file_already_gone_does_not_fail_the_delete(client, upload_dir):
    attachment = _upload(client, order_ref="PO-GONE").json()
    (upload_dir / attachment["file_path"]).unlink()

    delete = client.delete(f"/inventory/orders/PO-GONE/attachments/{attachment['id']}")
    assert delete.status_code == 204
    assert client.get("/inventory/orders/PO-GONE/attachments").json() == []
