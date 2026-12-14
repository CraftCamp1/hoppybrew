# services/backend/Database/Models/recipe_attachments.py

from sqlalchemy import Column, Integer, String, ForeignKey, BigInteger
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime


class RecipeAttachment(Base):
    """
    File attachments for recipes.

    Supports storing original recipe PDFs, brew day photos, labels,
    notes, and any other files related to a recipe.
    """
    __tablename__ = "recipe_attachments"

    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey(
        "recipes.id", ondelete="CASCADE"), nullable=False, index=True)

    # File metadata
    filename = Column(String(255), nullable=False)  # Original filename
    # UUID-based stored name
    stored_filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)  # Relative path in storage
    mime_type = Column(String(100), nullable=True)
    file_size = Column(BigInteger, nullable=True)  # Size in bytes

    # Categorization
    # 'source', 'photo', 'label', 'notes', 'other'
    category = Column(String(50), nullable=True)
    description = Column(String(500), nullable=True)

    # Timestamps
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    # Relationships
    recipe = relationship("Recipes", back_populates="attachments")
