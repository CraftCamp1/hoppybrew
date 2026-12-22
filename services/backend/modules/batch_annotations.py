"""The notes HoppyBrew writes on a batch's fermentation timeline by itself.

A brewer's notes (heat belt on, dry hop in, "A jumped here") are typed in. A
few facts the app already knows are worth seeing on the same timeline, and are
written here, each once, keyed by ``system_key`` (unique per batch):

``pitch``
    At ``batches.fermentation_started_at``. Follows that column: a corrected
    pitch time moves the note, a cleared one removes it.

``plan-step:<index>``
    The start of each fermentation-profile step after the first (the first
    starts at pitch and would sit on top of the pitch note). Times follow the
    plan, so a corrected pitch time or an edited profile moves them. Every
    step's note is stored, but one is *shown* only once its step has started
    (``visible``) -- the plan's target line already shows the future.

    These two are written by **the writes that change the plan**
    (``sync_plan_notes``): the pitch time set or corrected (entering
    fermenting, ``PUT /batches/{id}``), the batch's fermentation profile
    assigned, changed or cleared, and a step of that profile added, changed or
    removed, or the profile deleted (``sync_profile_batches``). Until #672
    they were written lazily by ``GET /batches/{id}/annotations``; a GET now
    writes nothing, so a link another site navigates to cannot make the app
    write. Time passing is the one input that is not a write, and is why a
    future step's note is stored but hidden rather than written when it starts.
    A one-off repair (#672) wrote them once for batches pitched before that;
    a fresh install has none.

``status:<workflow history id>``
    One per status change, written by ``PUT /batches/{id}/status`` -- except
    the change into fermenting, which the pitch note already marks.

``exclude:<fermenter>:<start>:<end>``
    One per fermenter per stretch of readings hidden by the bulk "hide from
    chart" action, as a window. Hiding the same stretch again writes nothing.
    Putting readings back leaves the note: it records that they were hidden.

``step:<step key>``
    One per process step the batch has recorded as done (``0100``: a cider's
    must prepared, treated, stabilised), at the time it was done and, when the
    step has a wait, as a window to the end of it. Titled with the step's
    label; its text is the record's notes. Written, moved and removed by
    ``modules/batch_steps`` with the record itself. The ``pitch`` step has
    none: the ``pitch`` note above marks it.

What is deliberately *not* written: a single reading hidden by itself (the
readings table's eye button), device assignments, and future plan steps.

The brewer may delete any of these (a system note is then kept as a
``dismissed`` tombstone so the sync does not bring it back) and may add
text to its body. Its time and title belong to the fact it records.

**A note's body is written once.** A plan-step note's body ("Target 20 °C,
12 psi (0.83 bar)") follows its step only while the note is hidden -- its
step has not started, so nobody has seen or edited it. From the moment its
step has started the body is the brewer's and is never rewritten.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, List, Optional, Tuple

from sqlalchemy import and_, not_
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.batch_annotations import KIND_AUTO, SOURCE_SYSTEM
from modules import fermentation_plan
from modules.pressure_format import format_pressure, pressure_unit_first

PITCH_KEY = "pitch"
PLAN_STEP_PREFIX = "plan-step:"
STATUS_PREFIX = "status:"
EXCLUDE_PREFIX = "exclude:"


def aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _key_time(value: datetime) -> str:
    return aware(value).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _format_temperature(value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    return ("%.1f" % value).rstrip("0").rstrip(".") + " °C"


def _existing(db: Session, batch_id: int, prefix: Optional[str] = None, key: Optional[str] = None):
    query = db.query(models.BatchAnnotation).filter(
        models.BatchAnnotation.batch_id == batch_id,
        models.BatchAnnotation.system_key.isnot(None),
    )
    if key is not None:
        query = query.filter(models.BatchAnnotation.system_key == key)
    elif prefix is not None:
        query = query.filter(models.BatchAnnotation.system_key.like(prefix + "%"))
    return {row.system_key: row for row in query.all()}


def visible(now: datetime):
    """SQL filter: the notes a list or an edit may see at ``now``.

    Every note but a plan step that has not started yet, which is stored so it
    is there the moment the step starts (no write marks that moment).
    """
    return not_(
        and_(
            models.BatchAnnotation.system_key.like(PLAN_STEP_PREFIX + "%"),
            models.BatchAnnotation.starts_at > aware(now),
        )
    )


def _profile_steps(db: Session, profile_id: Optional[int]) -> list:
    """The profile's steps as they stand in the session, not a loaded
    relationship that a step added or removed by id would leave stale."""
    if profile_id is None:
        return []
    return (
        db.query(models.FermentationSteps)
        .filter(models.FermentationSteps.fermentation_profile_id == profile_id)
        .order_by(models.FermentationSteps.step_order, models.FermentationSteps.id)
        .all()
    )


def _desired_plan_notes(db: Session, batch, pressure_first: str = "psi") -> dict:
    """``{system_key: {starts_at, title, body}}`` the batch should have stored.

    A step's target pressure is said in psi and bar, ``pressure_first`` first
    ("Target 20 °C, 12 psi (0.83 bar)").
    """
    desired = {}
    pitched = aware(batch.fermentation_started_at)
    if pitched is None:
        return desired
    desired[PITCH_KEY] = {"starts_at": pitched, "title": "Pitched", "body": None}

    steps = _profile_steps(db, batch.fermentation_profile_id)
    for step in fermentation_plan.lay_out(steps, pitched)[1:]:
        if step.start is None:
            continue
        target = ", ".join(
            part
            for part in (
                _format_temperature(step.temperature_c),
                format_pressure(step.pressure_psi, pressure_first) if step.pressure_psi else None,
            )
            if part
        )
        desired[f"{PLAN_STEP_PREFIX}{step.index}"] = {
            "starts_at": step.start,
            "title": f"Plan: {step.name}",
            "body": f"Target {target}" if target else None,
        }
    return desired


def sync_plan_notes(db: Session, batch, now: Optional[datetime] = None) -> List[Tuple[str, str]]:
    """Bring the batch's pitch and plan-step notes in line with it. No commit.

    Call it from a write that changed the pitch time, the batch's profile or
    one of its steps, after the change is on ``batch`` / in the session.
    Returns what changed, as ``(action, system_key)`` pairs (``added``,
    ``moved``, ``reworded``, ``removed``); empty when nothing did.

    A dismissed note is left alone in every respect: it is the brewer's "I
    don't want this one". A body is rewritten only while its note is hidden
    (see the module docstring).
    """
    now = aware(now) if now is not None else datetime.now(timezone.utc)
    desired = _desired_plan_notes(db, batch, pressure_unit_first(db))
    existing = {
        key: row
        for key, row in _existing(db, batch.id).items()
        if key == PITCH_KEY or key.startswith(PLAN_STEP_PREFIX)
    }
    changes: List[Tuple[str, str]] = []
    for key, want in desired.items():
        row = existing.get(key)
        if row is None:
            db.add(
                models.BatchAnnotation(
                    batch_id=batch.id,
                    starts_at=want["starts_at"],
                    kind=KIND_AUTO,
                    title=want["title"],
                    body=want["body"],
                    source=SOURCE_SYSTEM,
                    system_key=key,
                )
            )
            changes.append(("added", key))
            continue
        if row.dismissed:
            continue
        # Judged on where the note was: if it was shown, it may have been read
        # or edited, and its text is the brewer's from then on.
        unseen = key.startswith(PLAN_STEP_PREFIX) and aware(row.starts_at) > now
        if aware(row.starts_at) != want["starts_at"] or row.title != want["title"]:
            row.starts_at = want["starts_at"]
            row.title = want["title"]
            changes.append(("moved", key))
        if unseen and row.body != want["body"]:
            row.body = want["body"]
            changes.append(("reworded", key))
    # A note for a fact that no longer holds (pitch time cleared, a step
    # removed from the profile, the profile cleared) goes.
    for key, row in existing.items():
        if key not in desired and not row.dismissed:
            db.delete(row)
            changes.append(("removed", key))
    return changes


def sync_profile_batches(db: Session, profile_id: int, now: Optional[datetime] = None) -> int:
    """``sync_plan_notes`` for every pitched batch on ``profile_id``. No commit.

    For a step of the profile added, changed or removed. Returns how many
    batches changed. Flushes first, so the steps are read as just written.
    """
    db.flush()
    batches = (
        db.query(models.Batches)
        .filter(
            models.Batches.fermentation_profile_id == profile_id,
            models.Batches.fermentation_started_at.isnot(None),
        )
        .order_by(models.Batches.id)
        .all()
    )
    return sum(1 for batch in batches if sync_plan_notes(db, batch, now))


def add_status_note(db: Session, batch_id: int, entry, when: datetime) -> None:
    """The note for one status change (a ``BatchWorkflowHistory`` row, flushed)."""
    if entry.to_status == "fermenting":
        return
    to_status = entry.to_status.replace("_", " ")
    from_status = (entry.from_status or "").replace("_", " ")
    body_parts = [f"From {from_status}." if from_status else None, entry.notes or None]
    db.add(
        models.BatchAnnotation(
            batch_id=batch_id,
            starts_at=when,
            kind=KIND_AUTO,
            title=f"Status: {to_status}",
            body=" ".join(part for part in body_parts if part) or None,
            source=SOURCE_SYSTEM,
            system_key=f"{STATUS_PREFIX}{entry.id}",
        )
    )


def add_exclude_notes(
    db: Session,
    batch_id: int,
    rows: Iterable,
    window: Optional[tuple] = None,
    title: Optional[str] = None,
    body: Optional[str] = None,
    kind: Optional[str] = None,
) -> List:
    """One window note per fermenter for readings just hidden. No commit.

    ``window`` is the request's own ``(start, end)`` when the brewer chose a
    time window; otherwise each fermenter's window is its first to last hidden
    reading. ``title``/``body``/``kind`` are the brewer's when they asked to
    hide and add a note in one go; the note is then theirs (``source='user'``)
    but still keyed, so a retried request does not write it twice.
    """
    groups: dict = {}
    for row in rows:
        groups.setdefault(row.device_id, []).append(row)
    if not groups:
        return []

    existing = _existing(db, batch_id, prefix=EXCLUDE_PREFIX)
    written = []
    for device_id, group in sorted(groups.items(), key=lambda item: (item[0] is None, item[0] or 0)):
        if window is not None:
            start, end = window
        else:
            times = [aware(row.timestamp) for row in group]
            start, end = min(times), max(times)
        key = "%s%s:%s:%s" % (
            EXCLUDE_PREFIX,
            device_id if device_id is not None else "none",
            _key_time(start),
            _key_time(end),
        )
        if key in existing:
            continue
        count = len(group)
        default_body = "%d reading%s hidden from the chart." % (count, "" if count == 1 else "s")
        note = models.BatchAnnotation(
            batch_id=batch_id,
            starts_at=start,
            ends_at=end if end != start else None,
            device_id=device_id,
            kind=kind or ("action" if title else KIND_AUTO),
            title=title or "Readings hidden",
            body="\n\n".join(part for part in (body, default_body) if part),
            source="user" if title else SOURCE_SYSTEM,
            system_key=key,
        )
        db.add(note)
        existing[key] = note
        written.append(note)
    return written
