# services/backend/Database/Models/batch_annotations.py

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import relationship

from database import Base
from Database.Models.fermentation_readings import utcnow
from Database.timestamps import UTCDateTime


# What a note on the fermentation timeline is about. ``auto`` is what HoppyBrew
# writes itself (pitch, a plan step starting, readings hidden, a status change);
# the other four are the brewer's.
KIND_SETUP = "setup"  # heat belt on, blow-off tube fitted, spunding valve set
KIND_ACTION = "action"  # dry hop added, iSpindel moved, fermenter shaken
KIND_OBSERVATION = "observation"  # krausen up, airlock quiet
KIND_PROBLEM = "problem"  # temperature jump, leak, stuck fermentation
KIND_AUTO = "auto"
ANNOTATION_KINDS = (KIND_SETUP, KIND_ACTION, KIND_OBSERVATION, KIND_PROBLEM, KIND_AUTO)

SOURCE_USER = "user"
SOURCE_SYSTEM = "system"
ANNOTATION_SOURCES = (SOURCE_USER, SOURCE_SYSTEM)


class BatchAnnotation(Base):
    """A note pinned to a moment, or a stretch, of a batch's fermentation.

    Batch 34 (7 Dec 2026) is why: pitched at 18:45, heat belt on FermZilla A at
    19:45, A's temperature jumped around 18:16 -- and the chart had nowhere to
    say so. A reading's own ``notes`` column belongs to one measurement; these
    belong to the timeline, may cover a window (``ends_at``), and may name a
    fermenter (``device_id``) or the whole batch (NULL).

    ``system_key`` makes HoppyBrew's own notes idempotent: one row per batch per
    key ("pitch", "plan-step:2", "status:117", ...), enforced by the unique
    constraint, so a page reloaded in two tabs cannot write the pitch note
    twice. User notes leave it NULL, and NULLs never collide.

    ``dismissed`` is the tombstone for a system note the brewer deleted: the row
    stays, hidden from every response, so the next change to the batch's plan
    does not write it back. A user note is deleted outright.
    """

    __tablename__ = "batch_annotations"
    __table_args__ = (
        Index("ix_batch_annotations_batch_starts", "batch_id", "starts_at"),
        Index("ix_batch_annotations_device_id", "device_id"),
        UniqueConstraint(
            "batch_id", "system_key", name="uq_batch_annotations_batch_system_key"
        ),
        CheckConstraint(
            "kind IN ('setup', 'action', 'observation', 'problem', 'auto')",
            name="ck_batch_annotations_kind",
        ),
        CheckConstraint(
            "source IN ('user', 'system')",
            name="ck_batch_annotations_source",
        ),
        CheckConstraint(
            "ends_at IS NULL OR ends_at >= starts_at",
            name="ck_batch_annotations_window",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    starts_at = Column(UTCDateTime(), nullable=False)
    # NULL for a moment; set for a window ("A was in my hand 10:05-10:40").
    ends_at = Column(UTCDateTime(), nullable=True)
    # The fermenter the note is about, or NULL for the whole batch. SET NULL
    # like a reading's: removing a device must not delete what was written
    # about the beer.
    device_id = Column(
        Integer,
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    kind = Column(String(16), nullable=False, default=KIND_OBSERVATION)
    title = Column(String(120), nullable=False)
    body = Column(Text, nullable=True)
    source = Column(String(16), nullable=False, default=SOURCE_USER)
    system_key = Column(String(120), nullable=True)
    dismissed = Column(Boolean, nullable=False, default=False, server_default=false())
    created_at = Column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at = Column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )

    batch = relationship("Batches", back_populates="annotations")
    device = relationship("Device")
