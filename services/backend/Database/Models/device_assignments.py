# services/backend/Database/Models/device_assignments.py

from sqlalchemy import Column, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import relationship

from database import Base

from .fermentation_readings import utcnow
from Database.timestamps import UTCDateTime


class DeviceAssignment(Base):
    """When a device started and stopped reporting into a batch.

    Why this exists at all, given that every reading already carries both
    ``device_id`` and ``batch_id`` and is therefore interpretable on its own:
    the readings record *what* was measured, not *when the device moved*. Move
    the one iSpindel from batch 34 to batch 35 and, without this table, the only
    trace is a gap in one batch's curve and a start in another's. With it, the
    batch's fermentation tab can say "this device fed this batch from the 14th
    to the 28th", which is what a brewer actually asks months later.

    ``device_id`` CASCADEs: the assignment history of a deleted device is noise.
    ``batch_id`` SET NULLs: deleting a batch must not erase the fact that the
    device was once in use, only which batch it was in.
    """

    __tablename__ = "device_assignments"
    __table_args__ = (
        Index("ix_device_assignments_device_assigned", "device_id", "assigned_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(
        Integer,
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at = Column(UTCDateTime(), default=utcnow, nullable=False)
    # NULL while the assignment is current.
    unassigned_at = Column(UTCDateTime(), nullable=True)
    note = Column(Text, nullable=True)

    device = relationship("Device", back_populates="assignments")
    batch = relationship("Batches", foreign_keys=[batch_id])
