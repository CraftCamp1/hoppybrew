from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey,
    DECIMAL,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship
from database import Base
from Database.timestamps import UTCDateTime


class FermentationProfiles(Base):
    """
    Description:

    This class represents the FermentationProfile table in the database.

    The fermentation profile NAME needs to be unique.

    Relationships:

    - ONE fermentation_profile can have ZERO or MANY fermentation_steps
    - ONE fermentation_profile can have ZERO or MANY recipes
    - ONE fermentation_profile can have ZERO or MANY batches

    """

    __tablename__ = "fermentation_profiles"
    # The name is unique, as the docstring has always promised. See
    # uq_mash_name for the history. Issue #224.
    __table_args__ = (
        UniqueConstraint("name", name="uq_fermentation_profiles_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(String, nullable=True)
    is_pressurized = Column(Boolean, default=False)
    is_template = Column(Boolean, default=False)
    created_at = Column(
        UTCDateTime(), server_default=text("CURRENT_TIMESTAMP"), nullable=False
    )
    updated_at = Column(
        UTCDateTime(),
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )

    # Who set this profile up on this install (#447). See the note on
    # ``EquipmentProfiles.owner_id``: nullable, ``ON DELETE RESTRICT``,
    # recorded and not used to restrict, eagerly joined.
    owner_id = Column(
        Integer,
        ForeignKey("user.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    owner = relationship("Users", foreign_keys=[owner_id], lazy="joined")

    # Relationships
    steps = relationship(
        "FermentationSteps",
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="FermentationSteps.step_order",
    )


class FermentationSteps(Base):
    """
    Description:

    This class represents the FermentationStep table in the database.

    Relationships:

    - ONE fermentation_step belongs to ONE fermentation_profile

    """

    __tablename__ = "fermentation_steps"

    id = Column(Integer, primary_key=True, index=True)
    fermentation_profile_id = Column(
        Integer,
        ForeignKey("fermentation_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order = Column(Integer, nullable=False)
    name = Column(String(255), nullable=True)
    step_type = Column(String(50), default="primary")
    temperature = Column(DECIMAL(5, 2), nullable=True)
    duration_days = Column(Integer, nullable=True)
    ramp_days = Column(Integer, default=0)
    pressure_psi = Column(DECIMAL(5, 2), nullable=True)
    notes = Column(String, nullable=True)
    created_at = Column(
        UTCDateTime(), server_default=text("CURRENT_TIMESTAMP"), nullable=False
    )

    # Relationships
    profile = relationship("FermentationProfiles", back_populates="steps")
