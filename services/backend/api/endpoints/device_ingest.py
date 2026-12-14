"""Inbound device readings from the LAN.

**This is the one route in HoppyBrew that a request without a JWT can reach.**
Everything about it is shaped by that.

Why it has to exist at all: an iSpindel is a battery-powered sensor running
stock firmware that wakes every few minutes, posts one JSON body and sleeps. It
cannot log in, it cannot pass Cloudflare Access, and it cannot be reflashed to
learn how. So it gets its own credential -- a random per-device token -- and one
path that accepts it.

How the loosening is kept small:

- ``main._PUBLIC_AUTH_PATHS`` gains exactly this one path, under ``/api`` (the
  only place the router is mounted since #378). Membership is tested by
  equality, not prefix, so no sibling path comes along for the ride.
- This router is registered with **no** router-level dependency, like
  ``health``. That is a second, independent decision from the middleware
  allowlist: both would have to be wrong for anything else to open up.
- The route authenticates before it touches the database for anything else, and
  answers an identical 401 for a missing, malformed, unknown and wrong token. A
  caller cannot use the response to learn whether a device exists.
- It is rate limited, and the per-device minimum interval caps a device that is
  misconfigured to post every second.

What it refuses, and why that is the safe direction: a reading from a device
that is not assigned to a batch gets a 409. ``fermentation_readings.batch_id`` is
NOT NULL and load-bearing -- every reading list, every chart and the ABV
derivation query by it -- so storing unlinked readings would mean weakening that
invariant for the whole table to serve a transient setup state, and the stored
rows would be invisible in the UI and effectively unrecoverable. The device's
``last_seen_at`` still advances, so the UI can say "reporting, but not assigned
to a batch" instead of losing the signal along with the reading.

**The outbound half.** If the device has a Brewfather URL, the reading
is forwarded there as well, as a background task on the response. Nothing about
that can change what the device is told, how fast it is answered, or whether the
reading is stored; see ``modules/brewfather_forward``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models as models
from config import settings
from database import get_db
from Database.Models.devices import DEVICE_TYPE_ISPINDEL
from Database.Models.fermentation_readings import utcnow
from Database.Schemas.device_ingest import (
    ISPINDEL_EXAMPLE,
    IngestResult,
    ISpindelReading,
)
from logger_config import get_logger
from modules.brewfather_forward import schedule_forward
from modules.device_ingest_service import build_reading
from rate_limit import limiter
from utils.device_tokens import hash_token, tokens_match

router = APIRouter()
logger = get_logger(__name__)

# The path, named once. main.py imports this to build the auth allowlist from
# the same string the route is registered with, so the two cannot drift apart.
ISPINDEL_INGEST_PATH = "/ingest/ispindel"

# Default dedupe window when a device does not set ``min_interval_seconds``.
# 30 s is well under any sane reporting interval (the iSpindel's own default is
# 900 s) and well over the time a duplicate post takes to arrive.
DEFAULT_MIN_INTERVAL_SECONDS = 30

# A device that reports more often than this is misconfigured, not malicious;
# clamp rather than trust, so a bad value cannot disable the dedupe guard.
MAX_MIN_INTERVAL_SECONDS = 3600


def _unauthenticated() -> HTTPException:
    """One 401 for every authentication failure.

    Missing token, malformed header, unknown token and wrong token all answer
    exactly this. Distinguishing them would let an unauthenticated caller
    enumerate which tokens exist.
    """
    return HTTPException(status_code=401, detail="Invalid device token")


def _presented_token(request: Request, body_token: Optional[str]) -> str:
    """The token from the body, or from ``Authorization: Bearer``.

    The firmware puts it in the body, which is why that is checked first. The
    Bearer form costs three lines and makes the endpoint usable from any
    ordinary HTTP client, including the ``curl`` a brewer sets it up with.
    """
    if body_token:
        return body_token.strip()
    header = request.headers.get("Authorization", "")
    if header[:7].lower() == "bearer ":
        return header[7:].strip()
    return ""


def _client_ip(request: Request) -> str:
    """Where the request came from, for the refusal log line.

    ``request.client.host`` and nothing else: ``X-Forwarded-For`` is a header
    any caller can write, and this endpoint's whole reason for existing is that
    devices reach it directly on the LAN. Behind the reverse proxy this will say
    the proxy's address, which is itself the useful fact -- a refused token
    arriving through the public hostname is a different event from one arriving
    from a fermenting cupboard.
    """
    return request.client.host if request.client else "unknown"


def _device_for_token(db: Session, request: Request, token: str) -> models.Device:
    """The device this token belongs to, or a 401.

    A single indexed lookup by digest. The device's own ``name``/``ID`` fields
    are deliberately not consulted: they are device-side configuration that
    whoever holds the hardware can change, so they are not evidence of
    anything.

    A refusal is logged at WARNING with the source address. **The token is not
    in that line, and neither is its digest or any prefix of either** -- a log
    file is read by more eyes than a database, and a digest is enough to
    recognise a reused token. The line says the same thing for every refusal
    reason, matching the single 401 the caller gets.
    """
    if not token:
        logger.warning(
            "ingest ispindel result=refused reason=no_token source=%s",
            _client_ip(request),
        )
        raise _unauthenticated()
    digest = hash_token(token)
    device = (
        db.query(models.Device).filter(models.Device.token_hash == digest).first()
    )
    if device is None or not tokens_match(token, device.token_hash or ""):
        logger.warning(
            "ingest ispindel result=refused reason=unknown_token source=%s",
            _client_ip(request),
        )
        raise _unauthenticated()
    return device


def _min_interval(device: models.Device) -> int:
    config = device.configuration if isinstance(device.configuration, dict) else {}
    try:
        value = int(config.get("min_interval_seconds", DEFAULT_MIN_INTERVAL_SECONDS))
    except (TypeError, ValueError):
        return DEFAULT_MIN_INTERVAL_SECONDS
    return max(0, min(value, MAX_MIN_INTERVAL_SECONDS))


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Compare timestamps safely regardless of how the driver returned them.

    The columns are ``timestamptz``, but SQLite (the test suite) hands back
    naive datetimes for the same column, and comparing naive to aware raises.
    A value read from this column was written as UTC, so that is how a naive
    one is read.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _recent_reading(
    db: Session, device: models.Device, now: datetime, window: int
) -> Optional[models.FermentationReadings]:
    """This device's newest reading, if it is inside the dedupe window."""
    if window <= 0:
        return None
    latest = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.device_id == device.id)
        .order_by(models.FermentationReadings.timestamp.desc())
        .first()
    )
    if latest is None:
        return None
    stamped = _as_utc(latest.timestamp)
    if stamped is None or now - stamped >= timedelta(seconds=window):
        return None
    return latest


@router.post(
    ISPINDEL_INGEST_PATH,
    response_model=IngestResult,
    tags=["ingest"],
    summary="Receive a reading from an iSpindel",
    response_description="Whether the reading was stored",
    responses={
        401: {"description": "Missing, unknown or wrong device token"},
        409: {"description": "The device is not assigned to a batch"},
        429: {"description": "Too many requests from this source"},
    },
    openapi_extra={"requestBody": {"content": {"application/json": {
        "example": ISPINDEL_EXAMPLE
    }}}},
)
@limiter.limit(settings.RATE_LIMIT_DEVICE_INGEST)
def ingest_ispindel_reading(
    request: Request,
    reading: ISpindelReading,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Store one iSpindel report against the batch its device is assigned to.

    Authenticated by the device's own token, which the firmware sends in the
    body (``Authorization: Bearer`` also works). No JWT: this is the one path
    exempt from ``enforce_authentication``, and it does its own check here.

    The reading is stamped with server time, because the firmware sends no
    timestamp. Gravity is converted to specific gravity using the unit declared
    for this device in HoppyBrew -- never inferred from the magnitude -- and
    temperature to Celsius using the ``temp_units`` the firmware itself sends.

    If the device has a Brewfather URL configured, the reading is also
    forwarded there -- after the response, never before, and never in a way
    that can change what the device is told (``modules/brewfather_forward``).

    ``request`` is in the signature for slowapi (it needs it to find the
    limiter) as well as for the Bearer fallback.
    """
    device = _device_for_token(db, request, _presented_token(request, reading.token))

    now = utcnow()
    # Contact happened. Record it before any refusal, so "the hardware is
    # alive" and "the reading was usable" stay separate facts.
    device.last_seen_at = now
    db.commit()

    if not device.is_active:
        logger.info(
            "ingest ispindel device=%r result=ignored reason=inactive", device.name
        )
        return IngestResult(status="ignored", reason="device is not active")

    if device.device_type != DEVICE_TYPE_ISPINDEL:
        logger.warning(
            "ingest ispindel device=%r result=rejected reason=wrong_type type=%r",
            device.name,
            device.device_type,
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "This device is not configured as an iSpindel. Change its type "
                "in Settings -> External Devices, or use the right endpoint."
            ),
        )

    if device.batch_id is None:
        logger.info(
            "ingest ispindel device=%r result=rejected reason=no_batch", device.name
        )
        # Forwarded anyway, and this is the one path where that is a decision
        # rather than a detail. Once the iSpindel points at HoppyBrew, a gap on
        # *our* side -- a finished batch deleted, the next one not assigned yet
        # -- would otherwise silently stop the brewer's Brewfather history as
        # well. HoppyBrew must not cost him data that posting directly would
        # have delivered.
        #
        # Returned rather than raised because a raised HTTPException is turned
        # into a fresh response by the exception handler, which discards the
        # background tasks. The body is byte-identical to the raised form.
        schedule_forward(db, tasks, device, reading)
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "This device is not assigned to a batch, so there is "
                    "nowhere to store the reading. Assign it in Settings -> "
                    "External Devices. The device is reporting fine."
                )
            },
            background=tasks,
        )

    window = _min_interval(device)
    duplicate = _recent_reading(db, device, now, window)
    if duplicate is not None:
        logger.info(
            "ingest ispindel device=%r batch=%s result=ignored reason=duplicate",
            device.name,
            device.batch_id,
        )
        # Still offered to Brewfather: its own gate is coarser than ours, so
        # the duplicate is normally what it has been waiting 15 minutes for.
        schedule_forward(db, tasks, device, reading)
        return IngestResult(
            status="ignored",
            reason=f"a reading from this device arrived less than {window}s ago",
            reading_id=duplicate.id,
            batch_id=duplicate.batch_id,
            gravity=duplicate.gravity,
            temperature=duplicate.temperature,
        )

    # Conversion, calibration and the stored raw blob: one function, shared
    # with the demo seeder's synthetic iSpindel (modules/device_ingest_service).
    stored = build_reading(device, reading, now)
    gravity, temperature = stored.gravity, stored.temperature
    db.add(stored)
    try:
        db.commit()
    except IntegrityError:
        # The partial unique index on (device_id, timestamp) fired: another
        # request for this device landed in the same second. This is the race
        # the dedupe window above cannot close on its own.
        db.rollback()
        # No forward from this path: the request that won the race is the one
        # that stored the reading, and it forwards. Offering the loser as well
        # would only ever be skipped by the gate.
        logger.info(
            "ingest ispindel device=%r batch=%s result=ignored reason=duplicate_race",
            device.name,
            device.batch_id,
        )
        return IngestResult(
            status="ignored",
            reason="a reading from this device already exists for this second",
            batch_id=device.batch_id,
        )
    db.refresh(stored)

    logger.info(
        "ingest ispindel device=%r batch=%s gravity=%s temp=%s result=stored",
        device.name,
        device.batch_id,
        gravity,
        temperature,
    )
    # Last, and only after the reading is safely committed: the store is the
    # thing that must not be at risk.
    schedule_forward(db, tasks, device, reading)
    return IngestResult(
        status="stored",
        reading_id=stored.id,
        batch_id=stored.batch_id,
        gravity=stored.gravity,
        temperature=stored.temperature,
    )
