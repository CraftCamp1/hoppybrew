from sqlalchemy import Column, Integer, String, BigInteger
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime


class OrderAttachment(Base):
    """File attachments for purchase orders (grouped by order_reference)."""
    __tablename__ = "order_attachments"

    id = Column(Integer, primary_key=True, index=True)
    order_reference = Column(String(100), nullable=False, index=True)

    filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    mime_type = Column(String(100), nullable=True)
    file_size = Column(BigInteger, nullable=True)

    # 'invoice', 'photo', 'other'
    category = Column(String(50), nullable=True, default="invoice")
    description = Column(String(500), nullable=True)

    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())
