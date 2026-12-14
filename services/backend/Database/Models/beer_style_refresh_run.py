from sqlalchemy import Column, Integer, String, Text
from database import Base
from Database.timestamps import UTCDateTime, utc_now


class BeerStyleRefreshRun(Base):
    """A single beer-style scraper/refresh run, for in-app status visibility (#46)."""

    __tablename__ = "beer_style_refresh_runs"

    id = Column(Integer, primary_key=True, index=True)
    # queued | running | success | failed
    status = Column(String(20), nullable=False, default="queued", index=True)
    started_at = Column(UTCDateTime(), nullable=True)
    finished_at = Column(UTCDateTime(), nullable=True)
    imported_count = Column(Integer, nullable=True)  # styles added this run
    # What the run did to the styles it already had (#438). Before these
    # existed a refresh that rewrote every style's text still reported
    # "0 imported", which is why the button looked like it did nothing.
    updated_count = Column(Integer, nullable=True)
    unchanged_count = Column(Integer, nullable=True)
    total_count = Column(Integer, nullable=True)  # total styles after the run
    error_message = Column(Text, nullable=True)
    created_at = Column(UTCDateTime(), default=utc_now, nullable=False)
