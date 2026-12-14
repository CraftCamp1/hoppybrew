from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from datetime import datetime


class OrderAttachmentBase(BaseModel):
    category: Optional[str] = "invoice"
    description: Optional[str] = Field(None, max_length=500)


class OrderAttachment(OrderAttachmentBase):
    id: int
    order_reference: str
    filename: str
    stored_filename: str
    file_path: str
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    download_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OrderAttachmentList(BaseModel):
    id: int
    order_reference: str
    filename: str
    category: Optional[str] = None
    description: Optional[str] = None
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    created_at: Optional[datetime] = None
    download_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
