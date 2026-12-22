# services/backend/Database/Models/batch_steps.py

from sqlalchemy import Column, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import backref, relationship

from database import Base
from Database.Models.fermentation_readings import utcnow
from Database.timestamps import UTCDateTime


class BatchStep(Base):
    """A process step a batch has recorded as done (``0100``).

    Which steps a drink has is data (``modules/beverage_types.py``): a cider's
    must is prepared, maybe treated with Campden, and pitched; a beer is
    mashed and boiled. A row here says one of them was done, when, and what
    was measured around it. ``step_key`` is held to the batch's type by the
    API, not by a constraint, so a step added to a type needs no migration.

    ``wait_hours`` is how long to wait before going on (a day after Campden);
    ``task_id`` is the Brew Schedule task that says when that wait is over.
    SET NULL: deleting the task must not delete the record of the step.

    The API keeps one row per batch per step today. The pair is indexed and
    deliberately not unique: back-sweetening can happen more than once.
    """

    __tablename__ = "batch_steps"
    __table_args__ = (
        Index("ix_batch_steps_batch_step", "batch_id", "step_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_key = Column(String(32), nullable=False)
    done_at = Column(UTCDateTime(), nullable=False)
    wait_hours = Column(Float, nullable=True)
    volume_before_l = Column(Float, nullable=True)
    gravity_before = Column(Float, nullable=True)
    gravity_after = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    task_id = Column(
        Integer,
        ForeignKey("batch_tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at = Column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )

    batch = relationship("Batches", back_populates="steps")
    # The backref is what makes deleting the task through the ORM clear
    # ``task_id`` here, on a database whose foreign key does not (SQLite, or
    # an install whose tables ``create_all`` made).
    task = relationship("BatchTask", backref=backref("recorded_steps"))
