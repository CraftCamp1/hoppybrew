"""Per-user ntfy settings, a test button, and the brew-day alarm relay.

All optional: a brewer who never saves these settings has no row, every GET
answers with the defaults (off), and the alarm relay answers ``sent: false``
without a network call.

The access token is **write-only**. ``PUT`` takes it; no response ever carries
it, only ``has_token``. Leave the field out (or ``null``) to keep the stored
token, send ``""`` to clear it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import Database.Models as models
from auth import owner_id_of, require_writer
from database import get_db
from Database.Models.notifications import NotificationSettings
from Database.Schemas.strict_input import WriteModel
from modules import ntfy_notify

router = APIRouter()


class NotificationEvent(BaseModel):
    key: str
    label: str


class NotificationSettingsOut(BaseModel):
    """What the Settings card sees. Deliberately has no token field."""

    enabled: bool = False
    server_url: Optional[str] = None
    topic: Optional[str] = None
    has_token: bool = False
    app_url: Optional[str] = None
    events: Dict[str, bool]
    available_events: List[NotificationEvent]
    last_sent_at: Optional[datetime] = None
    last_status: Optional[str] = None
    last_detail: Optional[str] = None


class NotificationSettingsIn(WriteModel):
    enabled: Optional[bool] = None
    server_url: Optional[str] = Field(None, max_length=500)
    topic: Optional[str] = Field(None, max_length=200)
    # None = keep the stored token, "" = clear it.
    access_token: Optional[str] = Field(None, max_length=500)
    app_url: Optional[str] = Field(None, max_length=500)
    events: Optional[Dict[str, bool]] = None


class AlarmRelayIn(WriteModel):
    key: str = Field(..., min_length=1, max_length=120)
    title: str = Field(..., min_length=1, max_length=200)
    body: Optional[str] = Field(None, max_length=1000)
    # The timer run the alarm belongs to (the browser sends the timer's start
    # time). Resetting a timer re-arms its alarms in the browser; a new run is
    # a new dedupe key, so the phone is told again too.
    run: Optional[str] = Field(None, max_length=64)


class SendResult(BaseModel):
    sent: bool
    detail: str


def _out(row: Optional[NotificationSettings]) -> NotificationSettingsOut:
    return NotificationSettingsOut(
        enabled=bool(row and row.enabled),
        server_url=row.server_url if row else None,
        topic=row.topic if row else None,
        has_token=bool(row and row.access_token),
        app_url=row.app_url if row else None,
        events=ntfy_notify.resolved_events(row),
        available_events=[
            NotificationEvent(key=key, label=label) for key, label in ntfy_notify.EVENTS
        ],
        last_sent_at=row.last_sent_at if row else None,
        last_status=row.last_status if row else None,
        last_detail=row.last_detail if row else None,
    )


def _optional(value: Optional[str], validate) -> Optional[str]:
    """Blank clears the field; anything else must validate (422 otherwise)."""
    if value is None or not value.strip():
        return None
    try:
        return validate(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/notifications/settings", response_model=NotificationSettingsOut)
def get_notification_settings(
    db: Session = Depends(get_db), current_user=Depends(require_writer)
):
    return _out(ntfy_notify.settings_for(db, owner_id_of(current_user)))


@router.put("/notifications/settings", response_model=NotificationSettingsOut)
def update_notification_settings(
    payload: NotificationSettingsIn,
    db: Session = Depends(get_db),
    current_user=Depends(require_writer),
):
    user_id = owner_id_of(current_user)
    row = ntfy_notify.settings_for(db, user_id)
    if row is None:
        row = NotificationSettings(user_id=user_id, enabled=False)
        db.add(row)

    fields = payload.model_fields_set
    if "server_url" in fields:
        row.server_url = _optional(payload.server_url, ntfy_notify.validate_server_url)
    if "topic" in fields:
        row.topic = _optional(payload.topic, ntfy_notify.validate_topic)
    if "app_url" in fields:
        row.app_url = _optional(payload.app_url, ntfy_notify.validate_app_url)
    if payload.access_token is not None:
        row.access_token = payload.access_token.strip() or None
    if payload.events is not None:
        unknown = set(payload.events) - ntfy_notify.EVENT_KEYS
        if unknown:
            raise HTTPException(
                status_code=422, detail=f"Unknown events: {', '.join(sorted(unknown))}"
            )
        row.events = {**(row.events or {}), **payload.events}
    if payload.enabled is not None:
        row.enabled = payload.enabled

    if row.enabled and not ntfy_notify.is_configured(row):
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Set a server and a topic before switching notifications on.",
        )

    db.commit()
    db.refresh(row)
    return _out(row)


@router.post("/notifications/test", response_model=SendResult)
def send_test_notification(
    db: Session = Depends(get_db), current_user=Depends(require_writer)
):
    """Send one message now. Works before ``enabled`` is switched on."""
    row = ntfy_notify.settings_for(db, owner_id_of(current_user))
    if not ntfy_notify.is_configured(row):
        raise HTTPException(status_code=400, detail="Save a server and a topic first.")
    ok, detail = ntfy_notify.publish(
        row,
        title="HoppyBrew test",
        message="Notifications from HoppyBrew reach this device.",
        priority=3,
        tags=("beer",),
        click=ntfy_notify.click_url(row, "/settings"),
    )
    ntfy_notify.record_result(db, row, ok, detail)
    return SendResult(sent=ok, detail=detail)


@router.post("/batches/{batch_id}/notifications/alarm", response_model=SendResult)
def relay_brew_day_alarm(
    batch_id: int,
    payload: AlarmRelayIn,
    db: Session = Depends(get_db),
    current_user=Depends(require_writer),
):
    """Relay a brew-day alarm to the caller's ntfy, once per (batch, key, run).

    The browser rings the alarm itself either way; this only adds the phone.
    A second tab or a reload sends the same key, and the unique dedupe key in
    ``notification_log`` turns that into ``sent: false, detail: duplicate``.
    """
    batch = db.get(models.Batches, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")

    event = ntfy_notify.event_for_alarm(payload.key)
    if event is None:
        return SendResult(sent=False, detail="unknown alarm")

    user_id = owner_id_of(current_user)
    row = ntfy_notify.settings_for(db, user_id)
    if not ntfy_notify.event_enabled(row, event):
        return SendResult(sent=False, detail="disabled")

    user_part = f"u{user_id}" if user_id is not None else "u-"
    entry = ntfy_notify.claim_once(
        db,
        f"alarm:{user_part}:b{batch_id}:{payload.key}:{payload.run or '-'}",
        event=event,
        user_id=user_id,
        batch_id=batch_id,
    )
    if entry is None:
        return SendResult(sent=False, detail="duplicate")

    ok, detail = ntfy_notify.send_event(
        db,
        row,
        event,
        title=payload.title,
        message=f"{payload.body or payload.title}\n{batch.batch_name}",
        click=ntfy_notify.click_url(row, f"/batches/{batch_id}"),
        log_entry=entry,
    )
    return SendResult(sent=ok, detail=detail)
