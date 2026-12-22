# services/backend/Database/Models/batch_kegs.py

from sqlalchemy import Column, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from database import Base
from Database.Models.fermentation_readings import utcnow
from Database.timestamps import UTCDateTime


class BatchKeg(Base):
    """One keg a batch was packaged into (``0101``).

    A batch seldom fills its kegs evenly: two full and a third half full is
    the ordinary case. The packaging record lists them, each with its size
    and how much went in, and ``batches.packaged_volume_l`` is their sum, so
    everything that reads the one total keeps working.

    ``position`` is the order the brewer listed them in (1, 2, 3); ``label``
    is whatever he calls the keg, if anything. A keg's fill matters to the
    carbonation estimate: a keg with less in it carbonates sooner
    (``modules/carbonation_estimate.keg_time_constant``).

    A batch with no rows here is a batch packaged the way every batch was
    before this table: one total, and nothing known about the kegs.

    The bounds (a volume above 0 and not above the size) are the write
    schema's, like every other packaging figure.
    """

    __tablename__ = "batch_kegs"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position = Column(Integer, nullable=False)
    label = Column(String(64), nullable=True)
    size_l = Column(Float, nullable=False)
    volume_l = Column(Float, nullable=False)
    created_at = Column(UTCDateTime(), default=utcnow, nullable=False)

    batch = relationship("Batches", back_populates="kegs")
