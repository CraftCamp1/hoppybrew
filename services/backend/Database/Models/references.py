from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.sql import func
from database import Base
from Database.timestamps import UTCDateTime


class References(Base):
    __tablename__ = "references"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    url = Column(String, nullable=False, unique=True)
    description = Column(Text, nullable=True)
    category = Column(String, nullable=True)
    favicon_url = Column(String, nullable=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())
