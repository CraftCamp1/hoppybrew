from sqlalchemy import Column, Integer, Float, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base


class MashProfiles(Base):
    """
    Description:

    This class represents the MashProfile table in the database.

    The mash profile NAME needs to be unique.

    Relationships:

    - ONE mash_profile can have ZERO or MANY recipes

    - ONE mash_profile can have ZERO or MANY batches

    """

    __tablename__ = "mash"
    # The name is unique, as the docstring has always promised. Before #224 the
    # DB did not enforce it and a boot-time pass consolidated duplicates
    # instead.
    __table_args__ = (UniqueConstraint("name", name="uq_mash_name"),)
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    version = Column(Integer, nullable=True)
    # Temperatures and tun physics are fractional: 66.5 C mattered and was
    # silently truncated to 66 by the old Integer columns. Issue #220.
    grain_temp = Column(Float, nullable=True)
    tun_temp = Column(Float, nullable=True)
    sparge_temp = Column(Float, nullable=True)
    # Float so target mash pH can be stored at real precision (5.2, 5.4, ...).
    # See migration 0018_fix_mash_ph_decimal_and_delete_cascade. Issue #44.
    ph = Column(Float, nullable=True)
    tun_weight = Column(Float, nullable=True)
    tun_specific_heat = Column(Float, nullable=True)
    # equip_adjust = Column(Boolean, nullable=True)

    notes = Column(String(255), nullable=True)
    display_grain_temp = Column(String(255), nullable=True)
    display_tun_temp = Column(String(255), nullable=True)
    display_sparge_temp = Column(String(255), nullable=True)
    display_tun_weight = Column(String(255), nullable=True)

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
        "MashStep",
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="MashStep.id",
    )


class MashStep(Base):
    """
    Description:

    This class represents the MashStep table in the database.

    Relationships:

    - ONE mash_step can have ONE mash_profile

    """

    __tablename__ = "mash_step"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    version = Column(Integer, nullable=True)
    type = Column(String(255), nullable=True)
    # Volumes and temperatures are fractional. Times (step_time, ramp_time)
    # stay Integer minutes. Issue #220.
    infuse_amount = Column(Float, nullable=True)
    step_time = Column(Integer, nullable=True)
    step_temp = Column(Float, nullable=True)
    ramp_time = Column(Integer, nullable=True)
    end_temp = Column(Float, nullable=True)
    description = Column(String(255), nullable=True)
    water_grain_ratio = Column(String(255), nullable=True)
    decoction_amt = Column(String(255), nullable=True)
    infuse_temp = Column(Float, nullable=True)
    display_step_temp = Column(String(255), nullable=True)
    display_infuse_amt = Column(String(255), nullable=True)
    # Relationships

    # ON DELETE CASCADE so removing a mash profile also removes its steps.
    # Previously the missing cascade caused DELETE /mash/{id} to fail with
    # HTTP 500 (IntegrityError) whenever a profile had any associated step.
    # See migration 0018. Issue #44.
    mash_id = Column(Integer, ForeignKey("mash.id", ondelete="CASCADE"))

    # Relationships
    profile = relationship("MashProfiles", back_populates="steps")
