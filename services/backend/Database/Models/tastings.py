# services/backend/Database/Models/tastings.py

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from database import Base
from Database.enums import (
    BEVERAGE_TYPE_LENGTH,
    BEVERAGE_TYPES,
    DRINK_AGAIN,
    DRINK_AGAIN_LENGTH,
    PHOTO_KIND_LENGTH,
    PHOTO_KINDS,
    TASTE_RATING_MAX,
    TASTE_RATING_MIN,
    nullable_between,
    nullable_in_list,
)
from Database.timestamps import UTCDateTime, utc_now


class Tasting(Base):
    """What somebody tasted in one glass, on one day (``0105``).

    A batch has any number of them, so a brewer can follow how a beer
    develops. The latest one is also in ``batches.taste_notes``,
    ``taste_rating`` and ``taste_flavours``, for everything that reads those;
    ``modules/tasting_service.py`` keeps them in step and is the only writer.

    A row without a ``batch_id`` is an entry of somebody's **Tasting Journal**
    (``0106``): a drink that is not a batch of this install. It is private to
    ``user_id``, where a batch's tastings are shared like the batch. So a query
    is always by ``batch_id`` (``tasting_service``) or by "no batch and this
    user" (``modules/journal_service.py``), and never "every tasting".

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
        CheckConstraint(
            nullable_in_list("beverage_type", BEVERAGE_TYPES),
            name="ck_tastings_beverage_type",
        ),
        CheckConstraint(
            nullable_in_list("drink_again", DRINK_AGAIN), name="ck_tastings_drink_again"
        ),
        CheckConstraint(nullable_between("abv", 0, 100), name="ck_tastings_abv"),
        CheckConstraint(nullable_between("ibu", 0, 1000), name="ck_tastings_ibu"),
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

    # What a drink that is not a batch needs (``0106``). NULL on a batch's
    # tasting, and NULL in the journal means "not said".
    #
    # ``client_id`` is a UUID the phone makes before there is a connection, so
    # an upload that arrives twice is still one entry.
    client_id = Column(String(36), nullable=True, unique=True)
    beverage_type = Column(String(BEVERAGE_TYPE_LENGTH), nullable=True)
    drink_name = Column(String(200), nullable=True)
    brewery = Column(String(200), nullable=True)
    style = Column(String(120), nullable=True)
    abv = Column(Float, nullable=True)
    ibu = Column(Float, nullable=True)
    hops = Column(String(500), nullable=True)
    place = Column(String(200), nullable=True)
    # A plain name; entries with the same one are the same trip.
    trip = Column(String(120), nullable=True)
    drink_again = Column(String(DRINK_AGAIN_LENGTH), nullable=True)

    batch = relationship("Batches", back_populates="tastings")
    photos = relationship(
        "TastingPhoto",
        back_populates="tasting",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TastingPhoto.id",
    )


class TastingPhoto(Base):
    """A photo of a journal entry: a bottle, a label, a tap list (``0106``).

    The pixels are two JPEG files under ``UPLOAD_DIR``, a picture and a
    thumbnail, that ``modules/journal_photos.py`` made: no byte of the upload
    itself is kept. They are only served through the API, to the entry's owner.
    """

    __tablename__ = "tasting_photos"
    __table_args__ = (
        CheckConstraint(
            nullable_in_list("kind", PHOTO_KINDS), name="ck_tasting_photos_kind"
        ),
    )

    id = Column(Integer, primary_key=True)
    tasting_id = Column(
        Integer, ForeignKey("tastings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id = Column(String(36), nullable=False, unique=True)
    kind = Column(String(PHOTO_KIND_LENGTH), nullable=False, default="other")
    # ``journal/<user id>/<random>.jpg``, relative to UPLOAD_DIR.
    file = Column(String(200), nullable=False, unique=True)
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    # The picture and the thumbnail together: what it counts for in the limit.
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(UTCDateTime(), default=utc_now, nullable=False)

    tasting = relationship("Tasting", back_populates="photos")
