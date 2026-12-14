from sqlalchemy import Column, Integer, String, Date, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship, backref
from database import Base
from Database.timestamps import UTCDateTime, utc_now


class BatchSchedule(Base):
    __tablename__ = "batch_schedule"
    __table_args__ = (
        UniqueConstraint("batch_id", "step", name="uq_batch_schedule_batch_step"),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    step = Column(String(50), nullable=False)
    scheduled_date = Column(Date, nullable=True)
    completed_date = Column(Date, nullable=True)
    notes = Column(String(500), nullable=True)
    created_at = Column(UTCDateTime(), default=utc_now)
    updated_at = Column(UTCDateTime(), default=utc_now, onupdate=utc_now)

    # delete-orphan so deleting a batch deletes its schedule rows instead of
    # trying to NULL the NOT NULL batch_id (which 500'd, #315).
    batch = relationship(
        "Batches",
        backref=backref("schedule_items", cascade="all, delete-orphan"),
    )
