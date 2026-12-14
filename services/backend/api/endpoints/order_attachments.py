"""API endpoints for purchase order file attachments.

The reference is a ``path`` parameter (#699): the server decodes ``%2F``
before routing, so a reference with a '/' (stored before Edit Order and the
import turned it into '-') made ``/inventory/orders/{ref}/attachments`` a
404. Any stored reference is reachable, encoded or not, and the download
links the API hands out are encoded.
"""

import uuid
from urllib.parse import quote
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from logger_config import get_logger
import Database.Models as models
import Database.Schemas as schemas
from Database.Schemas.stock_ledger import OrderRename
from modules import order_rename_service
from modules.order_rename_service import attachment_folder
from modules.stock_ledger_service import StockLedgerError
from utils.upload_limits import attachment_limit, save_upload_capped
from api.endpoints.recipe_attachments import remove_stored_file

logger = get_logger(__name__)
router = APIRouter()

# The size cap is settings.MAX_UPLOAD_SIZE, read per upload.
UPLOAD_DIR = Path(settings.UPLOAD_DIR)

ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt", ".jpg", ".jpeg", ".png", ".gif", ".webp",
}

MIME_TYPE_MAP = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def _download_url(order_reference: str, attachment_id: int) -> str:
    return (
        f"/api/inventory/orders/{quote(order_reference, safe='')}"
        f"/attachments/{attachment_id}/download"
    )


# The answer to each refusal of Edit Order's rename (#715.2).
_HTTP_STATUS = {
    order_rename_service.OrderNotFound: 404,
    order_rename_service.OrderReferenceEmpty: 422,
    order_rename_service.AttachmentPathOutside: 500,
}


def get_upload_path(order_reference: str) -> Path:
    path = UPLOAD_DIR / "orders" / attachment_folder(order_reference)
    path.mkdir(parents=True, exist_ok=True)
    return path


@router.post(
    "/inventory/orders/rename",
    summary="Rename an order, with its attachments",
)
def rename_order(body: OrderRename, db: Session = Depends(get_db)):
    """Give one order -- one supplier's rows with that reference (#701) -- a
    new reference, and move its attachments, files and all, with it, in one
    transaction (#715.2). Edit Order calls this before it saves the other
    fields.

    404 when no row of that supplier has the reference; 422 for a blank new
    reference. ``attachments_kept`` is true when the files stayed because
    another supplier's order still has the old reference (attachments have
    no supplier yet, #715.1).
    """
    try:
        return order_rename_service.rename_order(
            db,
            reference=body.reference,
            supplier_id=body.supplier_id,
            new_reference=body.new_reference,
            upload_dir=UPLOAD_DIR,
        )
    except StockLedgerError as exc:
        raise HTTPException(status_code=_HTTP_STATUS[type(exc)], detail=exc.detail)


@router.post(
    "/inventory/orders/{order_reference:path}/attachments",
    response_model=schemas.OrderAttachment,
    status_code=201,
    summary="Upload a file attachment to an order",
)
def upload_order_attachment(
    order_reference: str,
    file: UploadFile = File(...),
    category: Optional[str] = Form("invoice"),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"File type '{ext}' not allowed")

    original_filename = file.filename
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    upload_path = get_upload_path(order_reference)
    file_path = upload_path / stored_filename
    relative_path = f"orders/{attachment_folder(order_reference)}/{stored_filename}"

    # In chunks: past MAX_UPLOAD_SIZE it is a 413 and the partial file is
    # removed (until #523 the whole file was written first).
    try:
        file_size = save_upload_capped(file.file, file_path, attachment_limit())
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to save order attachment: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save file")

    mime_type = MIME_TYPE_MAP.get(ext, "application/octet-stream")
    attachment = models.OrderAttachment(
        order_reference=order_reference,
        filename=original_filename,
        stored_filename=stored_filename,
        file_path=relative_path,
        mime_type=mime_type,
        file_size=file_size,
        category=category or "invoice",
        description=description,
    )
    # The file is on disk before the row exists (its size is only known once
    # it has been written). If the row does not commit, nothing will ever point
    # at the file, so it is removed rather than left behind as an orphan (#566),
    # as the recipe-attachment upload does.
    try:
        db.add(attachment)
        db.commit()
    except Exception:
        db.rollback()
        remove_stored_file(relative_path, upload_dir=UPLOAD_DIR)
        raise
    db.refresh(attachment)

    result = schemas.OrderAttachment.model_validate(attachment)
    result.download_url = _download_url(order_reference, attachment.id)
    return result


@router.get(
    "/inventory/orders/{order_reference:path}/attachments",
    response_model=List[schemas.OrderAttachmentList],
    summary="List all attachments for an order",
)
def list_order_attachments(
    order_reference: str,
    db: Session = Depends(get_db),
):
    attachments = (
        db.query(models.OrderAttachment)
        .filter(models.OrderAttachment.order_reference == order_reference)
        .order_by(models.OrderAttachment.created_at.desc())
        .all()
    )
    results = []
    for a in attachments:
        item = schemas.OrderAttachmentList.model_validate(a)
        item.download_url = _download_url(order_reference, a.id)
        results.append(item)
    return results


@router.get(
    "/inventory/orders/{order_reference:path}/attachments/{attachment_id}/download",
    summary="Download an order attachment",
)
def download_order_attachment(
    order_reference: str,
    attachment_id: int,
    db: Session = Depends(get_db),
):
    attachment = (
        db.query(models.OrderAttachment)
        .filter(
            models.OrderAttachment.id == attachment_id,
            models.OrderAttachment.order_reference == order_reference,
        )
        .first()
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    file_path = UPLOAD_DIR / attachment.file_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=str(file_path),
        filename=attachment.filename,
        media_type=attachment.mime_type or "application/octet-stream",
    )


@router.delete(
    "/inventory/orders/{order_reference:path}/attachments/{attachment_id}",
    status_code=204,
    summary="Delete an order attachment",
)
def delete_order_attachment(
    order_reference: str,
    attachment_id: int,
    db: Session = Depends(get_db),
):
    attachment = (
        db.query(models.OrderAttachment)
        .filter(
            models.OrderAttachment.id == attachment_id,
            models.OrderAttachment.order_reference == order_reference,
        )
        .first()
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    # Delete the row first, and the file only once that has committed (as the
    # recipe-attachment delete does): a failed commit then leaves both, rather
    # than a row whose file is gone (#568).
    stored_path = attachment.file_path
    db.delete(attachment)
    db.commit()
    remove_stored_file(stored_path, upload_dir=UPLOAD_DIR)
