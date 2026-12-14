from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Any, ClassVar, Dict, FrozenSet, Optional
from datetime import datetime

from utils.brewfather import validate_brewfather_url
from Database.Schemas.strict_input import WriteModel

BREWFATHER_URL_DESCRIPTION = (
    "Brewfather logging URL to forward this device's readings to, or null for "
    "no forwarding (the default). Write-only: responses carry "
    "brewfather_url_masked instead. Send an empty string or null to clear it."
)


def _require_text(value: Optional[str], what: str) -> Optional[str]:
    """Reject a blank or whitespace-only value, and strip what is kept.

    A device's name is not decoration: it is the card title in the UI, the
    label on the batch's fermentation tab, and the only identifier in every
    ingest log line. ``name: str`` alone accepts ``""`` and ``"   "``, and a
    nameless device makes all three unreadable - which is exactly what happened
    the first time the Add Device dialog was driven end to end.
    """
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{what} cannot be blank")
    return cleaned


DEVICE_BASE_EXAMPLE = {
    "name": "Cellar iSpindel",
    "device_type": "ispindel",
    "description": "iSpindel for monitoring IPA fermentation",
    "batch_id": 34,
    "calibration_data": {
        "polynomial": [0.0, 0.0, 0.0, 1.0],  # Calibration polynomial coefficients
        "temp_correction": True,
    },
    "configuration": {
        "gravity_unit": "sg",  # "sg" or "plato" -- declared, never guessed
        "min_interval_seconds": 30,
        "battery_warning_threshold": 3.5,
    },
    "is_active": True,
}


class DeviceBase(WriteModel):
    """A device as the brewer configures it.

    No token field, in either direction. The server generates the token; it is
    returned exactly once, by ``POST /devices`` and ``POST /devices/{id}/token``
    (see ``DeviceWithToken``), and there is no endpoint that can read it back.
    Accepting a client-supplied token would mean accepting a weak one.
    """

    name: str
    device_type: str
    description: Optional[str] = None
    batch_id: Optional[int] = Field(
        None, description="Batch this device currently reports into, or null"
    )
    calibration_data: Optional[Dict[str, Any]] = None
    configuration: Optional[Dict[str, Any]] = None
    is_active: bool = True

    model_config = ConfigDict(json_schema_extra={"example": DEVICE_BASE_EXAMPLE})


class DeviceCreate(DeviceBase):
    """What ``POST /devices`` accepts.

    The non-blank rules live here and on ``DeviceUpdate``, **not** on
    ``DeviceBase``, because ``DeviceBase`` is also the base of the response
    schema. A response model that refuses a value already in the database turns
    a data problem into a 500 on read -- the mistake #219 T4 found twice, where
    ``HopBase.inventory`` stayed ``Optional[str]`` after the column became
    numeric. Validate what comes in; render what is there.
    """

    name: str = Field(..., min_length=1)
    device_type: str = Field(..., min_length=1)
    brewfather_url: Optional[str] = Field(
        None, description=BREWFATHER_URL_DESCRIPTION
    )

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value):
        return _require_text(value, "name")

    @field_validator("device_type")
    @classmethod
    def _type_not_blank(cls, value):
        return _require_text(value, "device_type")

    @field_validator("brewfather_url")
    @classmethod
    def _brewfather_url_allowed(cls, value):
        return validate_brewfather_url(value)

    model_config = ConfigDict(json_schema_extra={"example": DEVICE_BASE_EXAMPLE})


class DeviceUpdate(WriteModel):
    # Declared ``Optional`` so a partial update can leave them out, but each
    # maps onto a ``NOT NULL`` column: an explicit ``null`` is a 422 rather
    # than the 500 or the bare 409 it used to be (GitHub #412). The pairs are
    # re-derived from the model in ``test_write_schema_input.py``.
    NOT_NULLABLE: ClassVar[FrozenSet[str]] = frozenset({"name", "device_type"})

    name: Optional[str] = Field(None, min_length=1)
    device_type: Optional[str] = Field(None, min_length=1)
    description: Optional[str] = None
    batch_id: Optional[int] = None
    calibration_data: Optional[Dict[str, Any]] = None
    configuration: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    brewfather_url: Optional[str] = Field(
        None, description=BREWFATHER_URL_DESCRIPTION
    )

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value):
        return _require_text(value, "name")

    @field_validator("device_type")
    @classmethod
    def _type_not_blank(cls, value):
        return _require_text(value, "device_type")

    @field_validator("brewfather_url")
    @classmethod
    def _brewfather_url_allowed(cls, value):
        """The allowlist, at the one place a URL can enter the database.

        Deliberately not re-checked inside the forwarder: the restriction
        belongs to the API boundary, which keeps it unavoidable for a caller
        and keeps a local stub reachable in a test or on the preview without
        the app itself growing an exception.
        """
        return validate_brewfather_url(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"name": "Updated iSpindel Name", "batch_id": 35}
        }
    )


class DeviceInDBBase(DeviceBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = Field(
        None, description="Last contact from the device; null means never"
    )
    token_set_at: Optional[datetime] = Field(
        None, description="When the current token was issued; null means none"
    )
    has_token: bool = Field(
        False, description="Whether a token exists (the token itself is not readable)"
    )
    has_brewfather_url: bool = Field(
        False, description="Whether readings are forwarded to Brewfather"
    )
    brewfather_url_masked: Optional[str] = Field(
        None,
        description=(
            "The forwarding destination as far as it is ever shown: host, path "
            "and the last four characters of the logging id. Null when there is "
            "no forwarding. The full URL is never returned by any endpoint."
        ),
    )
    last_forwarded_at: Optional[datetime] = Field(
        None, description="Last forward attempt; null means never"
    )
    last_forward_status: Optional[str] = Field(
        None, description="sent, skipped or failed; null means never decided"
    )
    last_forward_detail: Optional[str] = Field(
        None, description="Short plain-English outcome, e.g. 'HTTP 200'"
    )
    reported_interval_seconds: Optional[int] = Field(
        None,
        description=(
            "The reporting interval the device sent with its latest reading "
            "(an iSpindel's own setting); null when it has not said"
        ),
    )
    quiet_after_seconds: int = Field(
        3600,
        description=(
            "Silence after which the device counts as late: three reported "
            "intervals, at least 10 minutes, an hour when the interval is "
            "unknown. The rule the dashboard and the ntfy alert use."
        ),
    )

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {
                **DEVICE_BASE_EXAMPLE,
                "id": 1,
                "created_at": "2026-10-21T10:00:00Z",
                "updated_at": "2026-10-21T09:30:00Z",
                "last_seen_at": "2026-10-21T09:45:00Z",
                "token_set_at": "2026-10-21T10:00:00Z",
                "has_token": True,
                "has_brewfather_url": True,
                "brewfather_url_masked": "log.brewfather.net/ispindel?id=...aBc3",
                "last_forwarded_at": "2026-10-21T09:45:00Z",
                "last_forward_status": "sent",
                "last_forward_detail": "HTTP 200",
                "reported_interval_seconds": 900,
                "quiet_after_seconds": 2700,
            }
        },
    )


class Device(DeviceInDBBase):
    pass


class DeviceWithToken(DeviceInDBBase):
    """A device plus its plaintext token -- returned once, never again.

    The only two responses that carry a token: ``POST /devices`` and
    ``POST /devices/{id}/token``. Nothing stores the plaintext, so if the brewer
    loses it the only recovery is to regenerate (which invalidates the old one).
    """

    token: str = Field(
        ...,
        description=(
            "The device's ingest token, shown this once. Enter it in the "
            "device's own configuration together with the ingest URL."
        ),
    )
    ingest_path: str = Field(
        ...,
        description=(
            "Path the device posts to. Prefix it with an address of the "
            "server the device can reach without signing in (its address on "
            "the local network, not a hostname behind a sign-in proxy)."
        ),
    )
    ingest_url: Optional[str] = Field(
        None,
        description=(
            "The full URL the device posts to, when the server is configured "
            "with DEVICE_INGEST_BASE_URL; otherwise null, and the client builds "
            "it from ingest_path."
        ),
    )

    model_config = ConfigDict(
        extra="ignore",
        from_attributes=True,
        json_schema_extra={
            "example": {
                **DEVICE_BASE_EXAMPLE,
                "id": 1,
                "created_at": "2026-10-21T10:00:00Z",
                "updated_at": None,
                "last_seen_at": None,
                "token_set_at": "2026-10-21T10:00:00Z",
                "has_token": True,
                "has_brewfather_url": False,
                "brewfather_url_masked": None,
                "last_forwarded_at": None,
                "last_forward_status": None,
                "last_forward_detail": None,
                "reported_interval_seconds": None,
                "quiet_after_seconds": 3600,
                "token": "REPLACE-WITH-YOUR-DEVICE-TOKEN",
                "ingest_path": "/api/ingest/ispindel",
            }
        },
    )


class DeviceAssignmentRead(BaseModel):
    """One row of a device's batch-assignment history."""

    id: int
    device_id: int
    batch_id: Optional[int] = None
    assigned_at: datetime
    unassigned_at: Optional[datetime] = None
    note: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
