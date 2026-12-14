from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import object_session, relationship
from sqlalchemy.sql import func

from database import Base
from utils.brewfather import mask_brewfather_url
from Database.timestamps import UTCDateTime

# The device types HoppyBrew can receive readings from. ``device_type`` is the
# adapter key: a device whose type is not in here can be configured (so a
# thermometer you only want listed is fine) but has no ingest route, and the
# ingest route refuses a device of the wrong type.
DEVICE_TYPE_ISPINDEL = "ispindel"
INGEST_DEVICE_TYPES = (DEVICE_TYPE_ISPINDEL,)


class Device(Base):
    """An external brewing device, and the credential it posts readings with.

    The one device this was built for is an iSpindel: a floating sensor that
    wakes every few minutes, posts one JSON body over the LAN and sleeps again.

    Relationships:

    - A device may be assigned to AT MOST ONE batch at a time (``batch_id``);
      ``device_assignments`` records the history of those assignments.
    - A device has ZERO or MANY ``fermentation_readings``.

    **Credentials.** ``token_hash`` is the SHA-256 hex digest of a random
    per-device token. The plaintext token is shown once, when it is created or
    regenerated, and is not recoverable afterwards -- there is no endpoint and
    no code path that can read it back, because verifying is the only thing the
    server ever needs to do with it. That is why this is a digest and not
    reversible encryption: encryption would need a key that the deployment
    cannot be given (an operator may not be able to add env vars on upgrade),
    to buy a capability nothing wants. See ``utils/device_tokens.py``.

    The digest is deterministic, and therefore indexed and unique, because the
    ingest request identifies the device *by its token*: the ``name`` and ``ID``
    an iSpindel sends are device-side configuration, not credentials, and must
    not become part of the auth path.
    """

    __tablename__ = "devices"
    __table_args__ = (Index("ix_devices_batch_id", "batch_id"),)

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    device_type = Column(String, nullable=False)  # ispindel, tilt, etc.
    description = Column(Text, nullable=True)
    # Legacy free-text field from when the endpoint was imagined as device-side
    # configuration. The ingest URL is HoppyBrew's own and is shown in the UI;
    # nothing reads this. Kept so no existing configuration is thrown away.
    api_endpoint = Column(String, nullable=True)
    # SHA-256 hex digest of the device's token (64 chars), or NULL for a device
    # that has none yet.
    token_hash = Column(String(64), nullable=True, unique=True)
    token_set_at = Column(UTCDateTime(), nullable=True)
    # The batch this device is currently reporting into. SET NULL on delete:
    # removing a batch unassigns the device, it does not remove the device.
    batch_id = Column(
        Integer,
        ForeignKey("batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    # When the device last made contact, successful or not. NULL means never
    # heard from, which the UI renders as "never" -- not as a date and not as 0.
    last_seen_at = Column(UTCDateTime(), nullable=True)
    # Where this device's readings are forwarded on to, or NULL for "nowhere",
    # which is the default and the only state live has ever been in. A full
    # Brewfather logging URL (``log.brewfather.net/ispindel?id=...``); the id in
    # it is a write credential for the brewer's Brewfather account, so this
    # column is write-only through the API and masked in every response. Its own
    # column rather than a key in ``configuration`` precisely because
    # ``configuration`` is returned whole and rendered in the UI.
    brewfather_url = Column(Text, nullable=True)
    # When we last *attempted* a forward -- not when one last succeeded. The
    # rate gate reads this, so stamping it on the attempt is what stops a
    # Brewfather outage from turning every arriving reading into another call.
    last_forwarded_at = Column(UTCDateTime(), nullable=True)
    # What happened to the most recent forward decision: sent, skipped or
    # failed (``modules/brewfather_forward.py``), with a short phrase written
    # for a person -- "HTTP 503", "under 14 min since the last forward". Never
    # the URL. NULL means no decision has been made yet.
    last_forward_status = Column(String(16), nullable=True)
    last_forward_detail = Column(String(200), nullable=True)
    # Device-specific calibration
    calibration_data = Column(JSON, nullable=True)
    # Additional device settings. Keys the ingest path reads:
    #   gravity_unit           "sg" (default) or "plato" -- declared, never
    #                          inferred from the magnitude (see
    #                          modules/unit_conversions.py)
    #   min_interval_seconds   dedupe window, default 30
    #   brewfather_min_interval_seconds
    #                          forward gate, default 840 (see
    #                          modules/brewfather_forward.py)
    configuration = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(UTCDateTime(), server_default=func.now())
    updated_at = Column(UTCDateTime(), onupdate=func.now())

    @property
    def has_token(self) -> bool:
        """Does this device have a token? (The token itself is not readable.)

        The response schema exposes this instead of any token field, so the UI
        can tell "set up" from "needs a token" without a credential ever
        leaving the database.
        """
        return bool(self.token_hash)

    @property
    def has_brewfather_url(self) -> bool:
        """Is this device forwarding to Brewfather? (The URL is not readable.)"""
        return bool(self.brewfather_url)

    @property
    def brewfather_url_masked(self) -> Optional[str]:
        """The URL as the API is allowed to show it: host, path, last 4 of id.

        The response schema exposes this and never ``brewfather_url``, the same
        arrangement as ``has_token`` and the device token. The brewer needs to
        recognise which destination is configured; nobody needs to read it back.
        """
        return mask_brewfather_url(self.brewfather_url)

    @property
    def reported_interval_seconds(self) -> Optional[int]:
        """How often the device says it reports, from its latest reading.

        An iSpindel sends its own ``interval`` (seconds) with every reading and
        it lands in ``fermentation_readings.raw``, so this is the setting on
        the device itself, kept current by the device -- nothing for the
        brewer to type in or keep in step. ``None`` for a device that has not
        said (no readings yet, or a type that does not send one).
        """
        session = object_session(self)
        if session is None or self.id is None:
            return None
        # Imported here: ``modules.device_quiet`` imports the models package.
        from modules.device_quiet import reported_interval

        return reported_interval(session, self.id)

    @property
    def quiet_after_seconds(self) -> int:
        """How long a silence is before the device counts as late (#563).

        The same rule the ntfy watcher and the dashboard use
        (``modules/device_quiet.quiet_after``): three reported intervals, at
        least 10 minutes, an hour for a device that has not said. Exposed so
        the fermentation tab says "longer ago than expected" exactly when the
        phone and the dashboard do, instead of a fixed 45 minutes.
        """
        from modules.device_quiet import quiet_after

        return int(quiet_after(self.reported_interval_seconds).total_seconds())

    batch = relationship("Batches", foreign_keys=[batch_id])
    readings = relationship("FermentationReadings", back_populates="device")
    assignments = relationship(
        "DeviceAssignment",
        back_populates="device",
        cascade="all, delete-orphan",
        order_by="DeviceAssignment.assigned_at",
    )
