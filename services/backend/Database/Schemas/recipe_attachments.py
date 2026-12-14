# services/backend/Database/Schemas/recipe_attachments.py

from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import datetime
from enum import Enum
from Database.Schemas.strict_input import WriteModel


class AttachmentCategory(str, Enum):
    """Categories for recipe attachments."""
    SOURCE = "source"      # Original recipe source (PDF, URL screenshot, etc.)
    PHOTO = "photo"        # Brew day photos, finished beer photos
    LABEL = "label"        # Beer labels
    NOTES = "notes"        # Handwritten notes, scanned documents
    OTHER = "other"        # Miscellaneous attachments


class RecipeAttachmentBase(BaseModel):
    """Base schema for recipe attachments."""
    category: Optional[AttachmentCategory] = AttachmentCategory.OTHER
    description: Optional[str] = Field(None, max_length=500)


class RecipeAttachmentCreate(RecipeAttachmentBase):
    """Schema for creating a recipe attachment (metadata only, file uploaded separately)."""


class RecipeAttachmentUpdate(WriteModel):
    """Schema for updating attachment metadata."""
    category: Optional[AttachmentCategory] = None
    description: Optional[str] = Field(None, max_length=500)


class RecipeAttachment(RecipeAttachmentBase):
    """Full recipe attachment schema with all fields."""
    id: int
    recipe_id: int
    filename: str
    stored_filename: str
    file_path: str
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    # Computed field for download URL
    download_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class RecipeAttachmentList(BaseModel):
    """Schema for listing attachments."""
    id: int
    filename: str
    category: Optional[AttachmentCategory] = None
    description: Optional[str] = None
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[datetime] = None
    download_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
