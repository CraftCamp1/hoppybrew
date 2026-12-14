from sqlalchemy import Column, Integer, String, Date, Float, Boolean, ForeignKey
from sqlalchemy.orm import relationship, backref
from database import Base
from Database.timestamps import UTCDateTime, utc_now


class BatchTask(Base):
    __tablename__ = "batch_tasks"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id = Column(Integer, ForeignKey("batch_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    is_milestone = Column(Boolean, default=False, nullable=False)
    # One of: brew_day, dry_hop, cold_crash, keg_day, ready — or NULL for plain tasks
    milestone_type = Column(String(50), nullable=True)
    scheduled_date = Column(Date, nullable=True)
    duration_days = Column(Float, nullable=True)
    completed_at = Column(UTCDateTime(), nullable=True)
    notes = Column(String(500), nullable=True)
    sort_order = Column(Integer, default=0, nullable=False)
    created_at = Column(UTCDateTime(), default=utc_now)
    updated_at = Column(UTCDateTime(), default=utc_now, onupdate=utc_now)

    # delete-orphan so deleting a batch deletes its tasks. Without it,
    # SQLAlchemy tried to NULL the NOT NULL batch_id on delete -> 500 (#315).
    # No passive_deletes: SQLAlchemy deletes the rows explicitly rather than
    # relying on a DB-level ON DELETE CASCADE that create_all-managed prod may
    # not actually have.
    batch = relationship(
        "Batches",
        backref=backref("tasks", cascade="all, delete-orphan"),
    )
    subtasks = relationship(
        "BatchTask",
        backref=backref("parent", remote_side="BatchTask.id"),
        cascade="all, delete-orphan",
        order_by="BatchTask.sort_order, BatchTask.id",
    )
