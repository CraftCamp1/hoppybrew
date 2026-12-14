"""Forward an iSpindel reading on to Brewfather.

A brewer's iSpindel may post to Brewfather today, with Brewfather as their
long-term record. Pointing the device at HoppyBrew instead must not cost them
that, so HoppyBrew relays what it receives: the firmware's own JSON body, to
the ``/ispindel?id=`` URL they already have, unchanged apart from our token being
removed.

Four rules shape everything below.

**1. The forward can never hurt the ingest.** The reading is stored and the
device has its answer before any of this runs: the delivery is a background task
on the response, and the only work done inside the request is one gate check and
one small UPDATE, wrapped so that even an unexpected exception degrades to a
logged warning instead of a failed ingest. A device that cannot reach Brewfather
must still be able to log to HoppyBrew; that is half the point of HoppyBrew.

**2. The body is rebuilt, not relayed.** The raw request carries our device
token. Nothing here ever touches the raw bytes: the body is dumped from the
parsed model and ``token`` is removed, which is the same guarantee that keeps
the token out of ``fermentation_readings.raw``. Everything else -- including
``name``, which is how Brewfather identifies the device, and ``gravity`` and
``temperature`` in the device's own units -- goes through untouched, so what
Brewfather receives is what it received before HoppyBrew was in the path.

**3. The URL is a credential.** The ``id`` is a write password for somebody's
Brewfather account. It is never logged, not even in an exception message --
which is why failures are reported by exception *class*, never ``str(exc)``:
``requests`` puts the full URL in its messages. Redirects are not followed, so
a redirect cannot move the destination somewhere else after the fact.

**4. No retry.** The next reading is a quarter of an hour away and Brewfather's
own resolution is a quarter of an hour, so a retry can only buy a duplicate.
A failure is recorded on the device and shown in the UI; that is the response to
it.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import requests
from starlette.background import BackgroundTasks

from database import get_session_local
from Database.Models.fermentation_readings import utcnow
from logger_config import get_logger

logger = get_logger(__name__)

# ``urllib3`` logs every request line it sends, query string included, at DEBUG
# -- and this query string is a write credential for somebody's Brewfather
# account. So that one library logger is pinned at INFO here: running the app
# with ``LOG_LEVEL=DEBUG`` to chase an unrelated problem must not turn the log
# file into a place credentials are kept. The cost is that urllib3's own debug
# lines are unavailable for HoppyBrew's other outbound calls (the supplier
# scrapers), which have never needed them.
logging.getLogger("urllib3.connectionpool").setLevel(logging.INFO)

# Brewfather ignores anything logged less than 15 minutes after the reading it
# last accepted for a device name.
#
# Our gate is deliberately **under** that, and is not trying to reproduce it.
# An ESP8266's deep-sleep clock is not accurate, so a device configured to 900 s
# posts at roughly 890-930 s. A gate of exactly 900 s would drop every post that
# landed a few seconds early, and the following one would then arrive ~1790 s
# after the last forward -- so Brewfather would receive every *second* reading.
# At 840 s our gate only stops a device that is genuinely over-frequent, and
# Brewfather's own rule stays the single authority on what it accepts. A post it
# ignores costs nothing.
DEFAULT_MIN_INTERVAL_SECONDS = 840

# A device-side override lives in ``devices.configuration``. Clamped, because a
# 0 would turn the gate off and let a misconfigured device hammer a third party
# from our address.
MIN_INTERVAL_FLOOR_SECONDS = 60
MIN_INTERVAL_CEILING_SECONDS = 3600

# Short, because this runs behind a response that has already been sent and a
# hung socket would hold a threadpool worker.
CONNECT_TIMEOUT_SECONDS = 3.0
READ_TIMEOUT_SECONDS = 5.0

# ``devices.last_forward_status``.
STATUS_SENT = "sent"
STATUS_SKIPPED = "skipped"
STATUS_FAILED = "failed"

CONFIG_KEY_MIN_INTERVAL = "brewfather_min_interval_seconds"


def min_interval_seconds(device) -> int:
    """The forward gate for this device, in seconds."""
    config = device.configuration if isinstance(device.configuration, dict) else {}
    try:
        value = int(config.get(CONFIG_KEY_MIN_INTERVAL, DEFAULT_MIN_INTERVAL_SECONDS))
    except (TypeError, ValueError):
        return DEFAULT_MIN_INTERVAL_SECONDS
    return max(MIN_INTERVAL_FLOOR_SECONDS, min(value, MIN_INTERVAL_CEILING_SECONDS))


def forward_body(reading) -> dict:
    """What gets POSTed to Brewfather: the firmware's body, minus our token.

    Built from the parsed model, never from the raw request, so the token cannot
    travel even by accident. Fields the firmware did not send are left out
    rather than sent as null -- Brewfather treats the two the same, and an
    absent reading is absent, never 0.
    """
    body = reading.model_dump(exclude_none=True)
    body.pop("token", None)
    return body


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Read a stored timestamp as UTC when the driver returned it naive.

    The column is ``timestamptz``; SQLite hands back naive values for it, and
    comparing naive to aware raises. A value in this column was written as UTC.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _gate(device, now: datetime) -> Tuple[bool, str]:
    """May we forward this reading? With the reason, when we may not."""
    window = min_interval_seconds(device)
    last = _as_utc(device.last_forwarded_at)
    if last is None:
        return True, ""
    if now - last >= timedelta(seconds=window):
        return True, ""
    return False, f"under {window // 60} min since the last forward"


def schedule_forward(db, tasks: BackgroundTasks, device, reading) -> None:
    """Decide, record the decision, and queue the delivery.

    Called from the ingest route on every path that got as far as a real device
    -- including the 409 for a device that is not assigned to a batch. That case
    matters more than it looks: once the iSpindel points at HoppyBrew, a gap on
    *our* side (a finished batch deleted, the next one not assigned yet) would
    otherwise silently stop their Brewfather history too. HoppyBrew must not
    cost them data that posting directly would have delivered.

    Nothing here is allowed to break the ingest, so the whole body is guarded.
    A forward that cannot even be scheduled is a warning and nothing more.
    """
    try:
        url = device.brewfather_url
        if not url:
            return  # off for this device: no state, no call, nothing to say
        if not device.is_active:
            return  # switched off deliberately

        now = utcnow()
        allowed, reason = _gate(device, now)
        if not allowed:
            # Normal, and the common case if the device reports faster than it
            # should. DEBUG, because a warning here would cry wolf.
            logger.debug(
                "brewfather forward device=%r result=skipped reason=%s",
                device.name,
                reason,
            )
            device.last_forward_status = STATUS_SKIPPED
            device.last_forward_detail = reason
            db.commit()
            return

        # Stamped now, on the *attempt*, not on success. A Brewfather outage
        # therefore cannot turn every arriving reading into another call.
        device.last_forwarded_at = now
        device.last_forward_status = None
        device.last_forward_detail = None
        db.commit()

        tasks.add_task(deliver, device.id, device.name, url, forward_body(reading))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(
            "brewfather forward device=%r result=failed reason=%s "
            "(could not schedule; the reading is unaffected)",
            getattr(device, "name", None),
            type(exc).__name__,
        )


def deliver(device_id: int, device_name: str, url: str, body: dict) -> None:
    """POST the body to Brewfather and record what happened. Never raises.

    Runs after the response has been sent, in the threadpool, with its own
    database session -- the request's session is closed by then.
    """
    status, detail, failed = _post(device_name, url, body)
    _record(device_id, status, detail)
    if failed:
        logger.warning(
            "brewfather forward device=%r result=failed detail=%s", device_name, detail
        )
    else:
        logger.info(
            "brewfather forward device=%r result=sent detail=%s", device_name, detail
        )


def _post(device_name: str, url: str, body: dict) -> Tuple[str, str, bool]:
    """The outbound call. Returns ``(status, detail, failed)``.

    ``detail`` is a fixed phrase or an HTTP status, chosen rather than taken
    from the exception: ``requests`` puts the request URL in its messages, and
    that URL is a credential. It is also shown in the UI, so it is written for
    a person.
    """
    try:
        response = requests.post(
            url,
            json=body,
            timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
            # Not followed: a redirect would let the destination be moved
            # somewhere this server was never configured to post to.
            allow_redirects=False,
        )
    except requests.Timeout:
        return STATUS_FAILED, f"no answer within {READ_TIMEOUT_SECONDS:.0f}s", True
    except requests.ConnectionError:
        return STATUS_FAILED, "could not connect to Brewfather", True
    except requests.RequestException as exc:
        return STATUS_FAILED, f"request failed ({type(exc).__name__})", True

    code = response.status_code
    if 200 <= code < 300:
        return STATUS_SENT, f"HTTP {code}", False
    return STATUS_FAILED, f"HTTP {code}", True


def _record(device_id: int, status: str, detail: str) -> None:
    """Write the outcome on to the device row, in a session of our own."""
    session = get_session_local()()
    try:
        # Imported here: this module is imported by the ingest route, and the
        # models import the route's siblings.
        import Database.Models as models

        device = (
            session.query(models.Device)
            .filter(models.Device.id == device_id)
            .first()
        )
        if device is None:
            return  # deleted while the call was in flight
        device.last_forward_status = status
        device.last_forward_detail = detail
        session.commit()
    except Exception as exc:  # pragma: no cover - defensive
        session.rollback()
        logger.warning(
            "brewfather forward device_id=%s could not record outcome (%s)",
            device_id,
            type(exc).__name__,
        )
    finally:
        session.close()
