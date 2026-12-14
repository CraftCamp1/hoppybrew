from sqlalchemy import Column, Integer, JSON
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime


class AppSettings(Base):
    """Singleton row (id=1) holding global app/user preferences.

    These are app-wide settings (unit system, currency, gravity/temperature/
    volume/weight units) — not per-user data — so a single row is sufficient and
    keeps them consistent across browsers/devices instead of living only in each
    browser's localStorage.
    """

    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True)
    preferences = Column(JSON, nullable=False, default=dict)
    updated_at = Column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now()
    )
