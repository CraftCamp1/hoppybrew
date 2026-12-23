# services/backend/Database/Models/tastings.py

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    SmallInteger,
    Text,
)
from sqlalchemy.orm import relationship

from database import Base
from Database.enums import TASTE_RATING_MAX, TASTE_RATING_MIN, nullable_between
from Database.timestamps import UTCDateTime, utc_now


class Tasting(Base):
    """What somebody tasted in one glass, on one day (``0105``).

    A batch has any number of them, so a brewer can follow how a beer
    develops. The latest one is also in ``batches.taste_notes``,
    ``taste_rating`` and ``taste_flavours``, for everything that reads those;
    ``modules/tasting_service.py`` keeps them in step and is the only writer.

    ``batch_id`` is nullable for a drink that is not a batch of this install.
    Nothing writes such a row yet. One is private to ``user_id``, where a
    batch's tastings are shared like the batch: a query for a batch's tastings
    is always by ``batch_id``, and never "every tasting".

    ``user_id`` is who tasted: NULL with sign-in switched off, for a tasting
    from before this table, and after that account is deleted. SET NULL and
    not CASCADE, because a batch keeps its record when a brewer leaves.
    """

    __tablename__ = "tastings"
    __table_args__ = (
        CheckConstraint(
            nullable_between("rating", TASTE_RATING_MIN, TASTE_RATING_MAX),
            name="ck_tastings_rating",
        ),
    )

    id = Column(Integer, primary_key=True)
    batch_id = Column(
        Integer, ForeignKey("batches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    user_id = Column(
        Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # NULL: nobody wrote down when. A day without a time is stored at midnight
    # UTC, as a day is everywhere in this schema.
    tasted_at = Column(UTCDateTime(), nullable=True)
    # Out of 100, never 0: see ``ck_batches_taste_rating``.
    rating = Column(SmallInteger, nullable=True)
    notes = Column(Text, nullable=True)
    # ``[{"key": "soapy", "strength": 2}]``, in the order they were picked;
    # strength 1 hint, 2 clear, 3 strong, or null. NULL when none were picked.
    # Read it through ``Database.flavours.readable_tasted_flavours``.
    flavours = Column(JSON(none_as_null=True), nullable=True)
    created_at = Column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at = Column(UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False)

    batch = relationship("Batches", back_populates="tastings")
