"""Optional push notifications through a brewer's own ntfy server.

A brewer who has never opened the Notifications card has no settings row, and
every function here then answers "not configured" without touching the network.
That is the whole compatibility story: nothing changes for anybody without ntfy.

Four rules, the same ones that shape ``modules/brewfather_forward``:

**1. A notification can never hurt the caller.** :func:`publish` never raises.
A brew-day alarm that cannot reach the phone still rings in the browser, and the
device-quiet check moves on to the next device. Failures come back as
``(False, detail)`` and are recorded on the settings row for the UI to show.

**2. The access token is a credential.** It is sent as ``Authorization: Bearer``
and nowhere else: never logged, never in a response schema, never in an
exception message -- failures are reported by exception *class*, because
``requests`` puts request details in its messages. The topic is not logged
either: on ntfy.sh the topic name *is* the secret.

**3. Short timeouts, no redirects, no retry.** 3 s to connect, 5 s to read. A
redirect is not followed, so it cannot move a request (with its token) to an
address nobody typed in. An alarm that is late is worse than one that is lost.

**4. Send once.** Anything that must not repeat (an alarm, a device going quiet)
is claimed first with :func:`claim_once`, an INSERT into ``notification_log``
on a unique key. Only the request whose INSERT succeeds publishes.

The server URL is the brewer's own and may well be a LAN address (a self-hosted
ntfy next to HoppyBrew). That is the feature, so there is no host allowlist:
any writer can make HoppyBrew POST a short text to an http(s) URL they choose.
What they get back is a status class ("sent", "HTTP 403", "ConnectTimeout"),
never the response body.
"""

from __future__ import annotations

import base64
import re
from typing import Iterable, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

import requests
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Imported for its side effect too: pins urllib3's request-line logger at INFO.
import modules.brewfather_forward  # noqa: F401
from Database.Models.notifications import NotificationLog, NotificationSettings
from logger_config import get_logger
from Database.timestamps import utc_now

logger = get_logger(__name__)

CONNECT_TIMEOUT_SECONDS = 3
READ_TIMEOUT_SECONDS = 5

# --- events -----------------------------------------------------------------

MASH_COMPLETE = "mash_complete"
SPARGE_HEAT = "sparge_heat"
BOIL_ADDITION = "boil_addition"
BOIL_COMPLETE = "boil_complete"
DEVICE_QUIET = "device_quiet"

# Order is the order the Settings card lists them in.
EVENTS: Tuple[Tuple[str, str], ...] = (
    (MASH_COMPLETE, "Mash complete"),
    (SPARGE_HEAT, "Start heating sparge water"),
    (BOIL_ADDITION, "Boil additions (hops, finings, ...)"),
    (BOIL_COMPLETE, "Boil complete"),
    (DEVICE_QUIET, "A hydrometer stopped reporting"),
)
EVENT_KEYS = frozenset(key for key, _ in EVENTS)

# ntfy priorities: 1 min, 2 low, 3 default, 4 high, 5 max.
PRIORITY = {
    MASH_COMPLETE: 4,
    SPARGE_HEAT: 4,
    BOIL_ADDITION: 4,
    BOIL_COMPLETE: 4,
    DEVICE_QUIET: 3,
}
TAGS = {
    MASH_COMPLETE: ("alarm_clock",),
    SPARGE_HEAT: ("fire",),
    BOIL_ADDITION: ("herb",),
    BOIL_COMPLETE: ("alarm_clock",),
    DEVICE_QUIET: ("warning",),
}


def event_for_alarm(alarm_key: str) -> Optional[str]:
    """Map a brew-day alarm key (``BrewDayWorkflow.vue``) to an event.

    ``mash:complete`` and ``mash:sparge-heat`` and ``boil:complete`` are fixed
    keys; every other ``boil:*`` key is one boil addition. Anything else is not
    an alarm this module knows, and is not relayed.
    """
    if alarm_key == "mash:complete":
        return MASH_COMPLETE
    if alarm_key == "mash:sparge-heat":
        return SPARGE_HEAT
    if alarm_key == "boil:complete":
        return BOIL_COMPLETE
    if alarm_key.startswith("boil:") and len(alarm_key) > len("boil:"):
        return BOIL_ADDITION
    return None


# --- validation ---------------------------------------------------------------

# ntfy's own topic rule (server/server.go: topicRegex).
_TOPIC_RE = re.compile(r"^[-_A-Za-z0-9]{1,64}$")


def validate_server_url(value: str) -> str:
    """An http(s) base URL with no credentials, query or fragment.

    Returned normalised (no trailing slash, lower-case scheme and host) so the
    topic can be appended with one ``/``. Raises ``ValueError``.
    """
    value = (value or "").strip()
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("The ntfy server must be an http:// or https:// address.")
    if not parts.hostname:
        raise ValueError("The ntfy server address has no host.")
    if parts.username or parts.password:
        raise ValueError(
            "Put the access token in the token field, not in the server address."
        )
    if parts.query or parts.fragment:
        raise ValueError("The ntfy server address cannot have a ? or # part.")
    netloc = parts.hostname.lower()
    if ":" in netloc:  # IPv6 literal
        netloc = f"[{netloc}]"
    if parts.port:
        netloc = f"{netloc}:{parts.port}"
    return urlunsplit((scheme, netloc, parts.path.rstrip("/"), "", ""))


def validate_topic(value: str) -> str:
    value = (value or "").strip()
    if not _TOPIC_RE.match(value):
        raise ValueError(
            "A topic is 1-64 letters, digits, '-' or '_' (ntfy's own rule)."
        )
    return value


def validate_app_url(value: str) -> str:
    """The address HoppyBrew is opened at; same shape rules as the server."""
    return validate_server_url(value)


# --- settings ---------------------------------------------------------------


def settings_for(db: Session, user_id: Optional[int]) -> Optional[NotificationSettings]:
    """The settings row for a user, or the single NULL-user row (auth off)."""
    query = db.query(NotificationSettings)
    if user_id is None:
        query = query.filter(NotificationSettings.user_id.is_(None))
    else:
        query = query.filter(NotificationSettings.user_id == user_id)
    return query.order_by(NotificationSettings.id).first()


def is_configured(settings: Optional[NotificationSettings]) -> bool:
    """A server and a topic are set. Says nothing about ``enabled``."""
    return bool(settings and settings.server_url and settings.topic)


def event_enabled(settings: Optional[NotificationSettings], event: str) -> bool:
    """Should ``event`` be sent? Off unless switched on and configured.

    A key missing from ``events`` means *on*: a brewer who enabled ntfy before
    an event existed gets the new event without revisiting the card.
    """
    if not (settings and settings.enabled and is_configured(settings)):
        return False
    return (settings.events or {}).get(event, True) is not False


def resolved_events(settings: Optional[NotificationSettings]) -> dict:
    stored = (settings.events if settings else None) or {}
    return {key: stored.get(key, True) is not False for key in EVENT_KEYS}


def click_url(settings: Optional[NotificationSettings], path: str) -> Optional[str]:
    """``app_url`` + ``path``, or ``None`` when no app address was recorded."""
    if not settings or not settings.app_url:
        return None
    return settings.app_url.rstrip("/") + path


# --- sending ------------------------------------------------------------------


def _header_value(value: str) -> str:
    """HTTP headers are Latin-1; titles are not ("Boil -- add Magnum 13.1 %").

    ntfy decodes RFC 2047 encoded-words in its headers, so anything outside
    printable ASCII is sent as ``=?UTF-8?B?...?=``.
    """
    value = " ".join(str(value).split())
    if all(32 <= ord(ch) < 127 for ch in value):
        return value
    encoded = base64.b64encode(value.encode("utf-8")).decode("ascii")
    return f"=?UTF-8?B?{encoded}?="


def publish(
    settings: NotificationSettings,
    *,
    title: str,
    message: str,
    priority: int = 3,
    tags: Iterable[str] = (),
    click: Optional[str] = None,
) -> Tuple[bool, str]:
    """POST one message to ``{server_url}/{topic}``. Never raises.

    Returns ``(ok, detail)``; ``detail`` is safe to log and to show.
    """
    try:
        if not is_configured(settings):
            return False, "not configured"
        url = f"{settings.server_url.rstrip('/')}/{settings.topic}"
        headers = {
            "Title": _header_value(title)[:250],
            "Priority": str(min(5, max(1, int(priority)))),
        }
        tag_list = [t for t in tags if t]
        if tag_list:
            headers["Tags"] = ",".join(tag_list)
        if click:
            headers["Click"] = click
        if settings.access_token:
            headers["Authorization"] = f"Bearer {settings.access_token}"

        response = requests.post(
            url,
            data=(message or title).encode("utf-8"),
            headers=headers,
            timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
            allow_redirects=False,
        )
        status = response.status_code
        if 200 <= status < 300:
            ok, detail = True, "sent"
        elif status in (401, 403):
            ok, detail = False, f"HTTP {status}: check the access token and topic access"
        else:
            ok, detail = False, f"HTTP {status}"
    except Exception as exc:  # noqa: BLE001 - rule 1: never raise into the caller
        ok, detail = False, type(exc).__name__

    host = urlsplit(getattr(settings, "server_url", "") or "").hostname or "?"
    if ok:
        logger.info("ntfy: published to %s", host)
    else:
        logger.warning("ntfy: publish to %s failed (%s)", host, detail)
    return ok, detail


def record_result(
    db: Session, settings: NotificationSettings, ok: bool, detail: str
) -> None:
    """Remember the last outcome on the row, for the Settings card. Never raises."""
    try:
        settings.last_sent_at = utc_now()
        settings.last_status = "ok" if ok else "error"
        settings.last_detail = detail[:200]
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("ntfy: could not record the result (%s)", type(exc).__name__)


def claim_once(
    db: Session,
    dedupe_key: str,
    *,
    event: str,
    user_id: Optional[int] = None,
    batch_id: Optional[int] = None,
) -> Optional[NotificationLog]:
    """Claim the right to send ``dedupe_key``. ``None`` means somebody already did.

    The unique constraint on ``notification_log.dedupe_key`` decides; this is
    safe across tabs, reloads, workers and scheduler passes.
    """
    entry = NotificationLog(
        dedupe_key=dedupe_key[:255],
        event=event,
        user_id=user_id,
        batch_id=batch_id,
        status="claimed",
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return entry


def send_event(
    db: Session,
    settings: NotificationSettings,
    event: str,
    *,
    title: str,
    message: str,
    click: Optional[str] = None,
    log_entry: Optional[NotificationLog] = None,
) -> Tuple[bool, str]:
    """Publish an event with its priority and tags, and record the outcome."""
    ok, detail = publish(
        settings,
        title=title,
        message=message,
        priority=PRIORITY.get(event, 3),
        tags=TAGS.get(event, ()),
        click=click,
    )
    if log_entry is not None:
        try:
            log_entry.status = "sent" if ok else "error"
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
    record_result(db, settings, ok, detail)
    return ok, detail
