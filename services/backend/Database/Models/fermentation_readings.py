# services/backend/Database/Models/fermentation_readings.py

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    JSON,
    Integer,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.orm import relationship

from database import Base
from Database.timestamps import UTCDateTime, utc_now


def utcnow() -> datetime:
    """Timezone-aware 'now', to the second.

    Aware because the columns are ``timestamptz`` since 0052 -- a naive
    default would be stored as if it were UTC on one database and as local time
    on another. To the second because the per-device idempotency guard is a
    unique index on ``(device_id, timestamp)``: sub-second precision would make
    every duplicate post unique and the index decorative. The second-truncated
    form of ``Database.timestamps.utc_now`` (#318).
    """
    return utc_now().replace(microsecond=0)


# What wrote a reading. Readings from the three sources are read identically by
# every chart; the column exists so a curve can be explained ("the device
# reported this, I did not type it") and so a bulk import can be undone.
SOURCE_MANUAL = "manual"
SOURCE_DEVICE = "device"
SOURCE_IMPORT = "import"
READING_SOURCES = (SOURCE_MANUAL, SOURCE_DEVICE, SOURCE_IMPORT)


class FermentationReadings(Base):
    __tablename__ = "fermentation_readings"
    __table_args__ = (
        Index("ix_fermentation_readings_batch_id", "batch_id"),
        Index("ix_fermentation_readings_timestamp", "timestamp"),
        Index("ix_fermentation_readings_batch_timestamp", "batch_id", "timestamp"),
        Index("ix_fermentation_readings_device_id", "device_id"),
        # Idempotent device ingest: one reading per device per second. Partial,
        # so the manual path (device_id NULL) is untouched -- a full unique
        # index would forbid two hand-entered readings at the same instant.
        Index(
            "uq_fermentation_readings_device_timestamp",
            "device_id",
            "timestamp",
            unique=True,
            postgresql_where=text("device_id IS NOT NULL"),
            sqlite_where=text("device_id IS NOT NULL"),
        ),
        CheckConstraint(
            "source IN ('manual', 'device', 'import')",
            name="ck_fermentation_readings_source",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The device that reported this, or NULL for a reading a human entered.
    # SET NULL rather than CASCADE: removing a device must never delete
    # fermentation history that has already been measured.
    device_id = Column(
        Integer,
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    timestamp = Column(UTCDateTime(), default=utcnow, nullable=False)
    gravity = Column(Float, nullable=True)  # Specific gravity reading
    temperature = Column(Float, nullable=True)  # Temperature in Celsius
    ph = Column(Float, nullable=True)  # pH reading
    # Pressure read off a spunding valve's gauge, in bar (``0074``). Typed in
    # by hand: no supported device reports it. Bar because the FermZilla
    # gauges read bar; the fermentation profile's targets are psi, and the
    # plan endpoint converts.
    pressure_bar = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)  # User notes
    # Hidden from the chart, the stat cards and calibration, but kept (``0075``):
    # the reversible way to drop a reading taken while the iSpindel was being
    # handled. Delete is still there for readings that should not exist at all.
    excluded = Column(Boolean, nullable=False, default=False, server_default=false())
    source = Column(
        String(16),
        nullable=False,
        server_default=SOURCE_MANUAL,
        default=SOURCE_MANUAL,
    )
    # Everything the device sent that has no column of its own: angle, battery,
    # RSSI, reporting interval, and the gravity/temperature as received with
    # their units, so a mis-configured unit is recoverable from the row rather
    # than lost. Never the device's token.
    raw = Column(JSON, nullable=True)
    created_at = Column(UTCDateTime(), default=utcnow, nullable=False)

    # Relationship to Batches
    batch = relationship("Batches", back_populates="fermentation_readings")
    device = relationship("Device", back_populates="readings")
