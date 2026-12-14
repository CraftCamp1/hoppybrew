# services/backend/api/endpoints/recipe_attachments.py
"""
API endpoints for recipe file attachments.

Supports uploading, downloading, and managing file attachments
for recipes (PDFs, photos, labels, notes, etc.)
"""

import uuid
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from logger_config import get_logger
import Database.Models as models
import Database.Schemas as schemas
from utils.upload_limits import attachment_limit, save_upload_capped
from modules.recipe_service import BrewedRecipeReadOnly, ensure_not_brewed

logger = get_logger(__name__)
router = APIRouter()

# Configuration (centralized in config.Settings; the size cap is
# settings.MAX_UPLOAD_SIZE, read per upload by utils.upload_limits)
UPLOAD_DIR = Path(settings.UPLOAD_DIR)

# Allowed file types
ALLOWED_EXTENSIONS = {
    # Documents
    ".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt",
    # Images (SVG intentionally excluded: it can carry inline scripts)
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp",
    # Archives
    ".zip", ".7z",
    # Brewing specific
    ".beerxml", ".xml", ".json",
}

MIME_TYPE_MAP = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".rtf": "application/rtf",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".zip": "application/zip",
    ".7z": "application/x-7z-compressed",
    ".beerxml": "application/xml",
    ".xml": "application/xml",
    ".json": "application/json",
}


def get_upload_path(recipe_id: int) -> Path:
    """Get the upload directory for a recipe."""
    path = UPLOAD_DIR / "recipes" / str(recipe_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _refuse_brewed(recipe: models.Recipes) -> None:
    """Answer 409 for a brewed snapshot (``is_batch``), as the recipe routes do.

    #545 made the snapshot read-only for PUT/PATCH, the ingredient routes and
    the stock links; uploading to it and editing its attachments are the same
    kind of write (#552). Nothing in the app does either: the frontend has no
    caller of these routes at all. Listing, downloading and deleting stay open,
    so a file attached to a snapshot before this can still be fetched or
    removed.
    """
    try:
        ensure_not_brewed(recipe)
    except BrewedRecipeReadOnly as exc:
        raise HTTPException(status_code=409, detail=exc.detail)


def validate_file(file: UploadFile) -> None:
    """Validate uploaded file."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{ext}' not allowed. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )


@router.post(
    "/recipes/{recipe_id}/attachments",
    response_model=schemas.RecipeAttachment,
    status_code=201,
    summary="Upload a file attachment to a recipe",
    description="Upload a file (PDF, image, etc.) and attach it to a recipe.",
)
def upload_attachment(
    recipe_id: int,
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Upload a file attachment to a recipe."""
    # Verify recipe exists
    recipe = db.query(models.Recipes).filter(
        models.Recipes.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    _refuse_brewed(recipe)

    # Validate file
    validate_file(file)

    # Generate unique filename
    original_filename = file.filename
    ext = Path(original_filename).suffix.lower()
    stored_filename = f"{uuid.uuid4().hex}{ext}"

    # Get upload path
    upload_path = get_upload_path(recipe_id)
    file_path = upload_path / stored_filename
    relative_path = f"recipes/{recipe_id}/{stored_filename}"

    # Save file in chunks: past MAX_UPLOAD_SIZE it is a 413 and the partial
    # file is removed (until #523 the whole file was written first).
    try:
        file_size = save_upload_capped(file.file, file_path, attachment_limit())
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to save recipe attachment: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500, detail="Failed to save file")

    # Create database record
    mime_type = MIME_TYPE_MAP.get(ext, "application/octet-stream")

    attachment = models.RecipeAttachment(
        recipe_id=recipe_id,
        filename=original_filename,
        stored_filename=stored_filename,
        file_path=relative_path,
        mime_type=mime_type,
        file_size=file_size,
        category=category or "other",
        description=description,
    )

    # The file is on disk before the row exists (its size is only known once
    # it has been written). If the row does not commit, nothing will ever point
    # at the file, so it is removed rather than left behind as an orphan (#566).
    try:
        db.add(attachment)
        db.commit()
    except Exception:
        db.rollback()
        remove_stored_file(relative_path)
        raise
    db.refresh(attachment)

    # Add download URL
    result = schemas.RecipeAttachment.model_validate(attachment)
    result.download_url = f"/api/recipes/{recipe_id}/attachments/{attachment.id}/download"

    return result


@router.get(
    "/recipes/{recipe_id}/attachments",
    response_model=List[schemas.RecipeAttachmentList],
    summary="List all attachments for a recipe",
)
def list_attachments(
    recipe_id: int,
    category: Optional[str] = Query(None, description="Filter by category"),
    db: Session = Depends(get_db),
):
    """Get all file attachments for a recipe."""
    # Verify recipe exists
    recipe = db.query(models.Recipes).filter(
        models.Recipes.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")

    query = db.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.recipe_id == recipe_id
    )

    if category:
        query = query.filter(models.RecipeAttachment.category == category)

    attachments = query.order_by(
        models.RecipeAttachment.created_at.desc()).all()

    # Add download URLs
    result = []
    for att in attachments:
        item = schemas.RecipeAttachmentList.model_validate(att)
        item.download_url = f"/api/recipes/{recipe_id}/attachments/{att.id}/download"
        result.append(item)

    return result


@router.get(
    "/recipes/{recipe_id}/attachments/{attachment_id}",
    response_model=schemas.RecipeAttachment,
    summary="Get attachment metadata",
)
def get_attachment(
    recipe_id: int,
    attachment_id: int,
    db: Session = Depends(get_db),
):
    """Get metadata for a specific attachment."""
    attachment = db.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.id == attachment_id,
        models.RecipeAttachment.recipe_id == recipe_id,
    ).first()

    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    result = schemas.RecipeAttachment.model_validate(attachment)
    result.download_url = f"/api/recipes/{recipe_id}/attachments/{attachment_id}/download"

    return result


@router.get(
    "/recipes/{recipe_id}/attachments/{attachment_id}/download",
    summary="Download an attachment file",
    response_class=FileResponse,
)
def download_attachment(
    recipe_id: int,
    attachment_id: int,
    db: Session = Depends(get_db),
):
    """Download an attachment file."""
    attachment = db.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.id == attachment_id,
        models.RecipeAttachment.recipe_id == recipe_id,
    ).first()

    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    file_path = UPLOAD_DIR / attachment.file_path

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    # Serve every attachment as an opaque binary download. Forcing
    # application/octet-stream plus X-Content-Type-Options: nosniff prevents the
    # browser from rendering/executing scriptable formats (SVG, XML, HTML) inline
    # in the app origin, even for files uploaded before .svg was disallowed.
    return FileResponse(
        path=str(file_path),
        filename=attachment.filename,
        media_type="application/octet-stream",
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.patch(
    "/recipes/{recipe_id}/attachments/{attachment_id}",
    response_model=schemas.RecipeAttachment,
    summary="Update attachment metadata",
)
def update_attachment(
    recipe_id: int,
    attachment_id: int,
    update_data: schemas.RecipeAttachmentUpdate,
    db: Session = Depends(get_db),
):
    """Update attachment metadata (category, description)."""
    attachment = db.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.id == attachment_id,
        models.RecipeAttachment.recipe_id == recipe_id,
    ).first()

    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    _refuse_brewed(attachment.recipe)

    # A field is applied when it was sent, not when it is non-null: an explicit
    # ``"description": null`` clears the description, and leaving the key out
    # keeps it (#566). Before this, null and "not sent" were the same thing,
    # so a description could never be removed. A null category goes back to
    # "other", the category an upload without one gets.
    sent = update_data.model_fields_set
    if "category" in sent:
        attachment.category = (
            update_data.category.value if update_data.category else "other"
        )
    if "description" in sent:
        attachment.description = update_data.description

    db.commit()
    db.refresh(attachment)

    result = schemas.RecipeAttachment.model_validate(attachment)
    result.download_url = f"/api/recipes/{recipe_id}/attachments/{attachment_id}/download"

    return result


@router.delete(
    "/recipes/{recipe_id}/attachments/{attachment_id}",
    summary="Delete an attachment",
    status_code=204,
)
def delete_attachment(
    recipe_id: int,
    attachment_id: int,
    db: Session = Depends(get_db),
):
    """Delete an attachment and its file. Answers 204 with no body (#233)."""
    attachment = db.query(models.RecipeAttachment).filter(
        models.RecipeAttachment.id == attachment_id,
        models.RecipeAttachment.recipe_id == recipe_id,
    ).first()

    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    # Delete the database record first, and the file only once that has
    # committed: a failed commit then leaves both, rather than a row whose
    # file is gone.
    stored_path = attachment.file_path
    db.delete(attachment)
    db.commit()
    remove_stored_file(stored_path)


def remove_stored_file(
    relative_path: Optional[str], upload_dir: Optional[Path] = None
) -> None:
    """Remove one attachment's file from disk, best-effort.

    Shared by the single-attachment delete above and by ``DELETE
    /recipes/{id}``, which takes every attachment row with the recipe (#545).
    Call it after the delete has committed. A file that is already gone is not
    an error, and one that cannot be removed is logged rather than raised: the
    rows are gone by then, so failing the request would only report a delete
    that did happen as one that did not.

    ``upload_dir`` is the root ``relative_path`` is under; it defaults to this
    module's. The order-attachment upload passes its own (#566), so a test
    that points one router at a temporary directory removes the file there.
    """
    if not relative_path:
        return
    file_path = (upload_dir if upload_dir is not None else UPLOAD_DIR) / relative_path
    try:
        file_path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not remove attachment file %s", file_path, exc_info=True)
