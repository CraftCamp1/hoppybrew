"""The process steps a batch records as done (``0100``, docs/beverage-types.md).

Which steps a drink has is data in ``modules/beverage_types.py``: a cider's
must is prepared, maybe treated with Campden, and pitched; a beer is mashed
and boiled. A row of ``batch_steps`` says one of them was done on this batch:
when, how long to wait before going on, and what was measured around it.

One record per step
-------------------
A step is recorded once per batch. Recording a step that has a record changes
that record (the latest, should there ever be more than one): the keys sent
replace what is stored and the keys left out keep it. The table itself allows
more than one row per step, for the release that lets a cider be
back-sweetened twice.

The wait
--------
``wait_hours`` is how long to wait after the step. Left out of a first
record, it is the step's own (``ProcessStep.wait_hours``: a day after treating
the must); 0 or null means no wait. A step with a wait has two things written
for it, both kept in line with the record by every write here:

- **a Brew Schedule task** (``batch_tasks``, a plain task, not a milestone) on
  the day the wait ends, titled by the step (``ProcessStep.wait_task_title``:
  "Campden wait over: pitch the yeast") and linked by ``batch_steps.task_id``.
  A changed record moves its date. A wait taken away, or the record deleted,
  deletes the task -- unless the brewer has ticked it off, and then it is
  theirs: left as it is, and only unlinked.

  The day is the server's (UTC) for ``done_at + wait_hours`` unless the
  browser sent the brewer's own (``wait_ends_on``) and it is within a day of
  that, the rule ``batch_service.brewer_day`` has for a phase's start.

- **the window of the step's timeline note**, below.

The timeline note
-----------------
Every recorded step but ``pitch`` has a note on the batch's fermentation
timeline, keyed ``step:<step_key>`` (``modules/batch_annotations``): at
``done_at``, to the end of the wait when there is one, titled with the step's
label, its text the record's notes. A changed record moves it; a deleted
record removes it. The pitch has its own note already, at the batch's pitch
time.

The brewer's hand is respected as everywhere on the timeline: a note they
deleted (``dismissed``) is not written again, and a text they edited is kept
-- the note's body follows the record's notes only while it still says what
the record said.

The pitch time
--------------
``pitch_time`` is when the batch's ``pitch`` step was done.
``batch_service.change_status`` uses it for ``fermentation_started_at`` on
entering fermenting, so a cider pitched in the morning and moved on in the
evening is anchored on the morning.

Nothing here commits, except the three functions the endpoints call
(``record_step``, ``delete_step``).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.batch_annotations import KIND_AUTO, SOURCE_SYSTEM
from Database.Models.fermentation_readings import utcnow
from modules import batch_annotations, beverage_types

#: ``system_key`` prefix of a step's timeline note: ``step:treat_must``.
STEP_NOTE_PREFIX = "step:"
#: The step whose time is the batch's pitch time, and which has no note of
#: its own (``batch_annotations.PITCH_KEY`` marks the pitch).
PITCH_STEP = "pitch"

#: The fields of a record a request may set, besides its key.
RECORD_FIELDS = (
    "done_at",
    "wait_hours",
    "volume_before_l",
    "gravity_before",
    "gravity_after",
    "notes",
)


class StepError(Exception):
    """A request this module refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class UnknownStep(StepError):
    """The key is not a step of the batch's beverage type."""

    def __init__(self, step_key: str, beverage_type: str, allowed: Tuple[str, ...]):
        super().__init__(
            "'%s' is not a step of a %s batch. Its steps are: %s."
            % (step_key, beverage_type, ", ".join(allowed))
        )


class StepNotFound(StepError):
    def __init__(self):
        super().__init__("Step record not found")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def wait_until(step: Any) -> Optional[datetime]:
    """When the step's wait is over: ``done_at + wait_hours``. None without one."""
    hours = getattr(step, "wait_hours", None)
    done_at = batch_annotations.aware(getattr(step, "done_at", None))
    if done_at is None or hours is None or hours <= 0:
        return None
    return done_at + timedelta(hours=hours)


def list_steps(db: Session, batch_id: int) -> List["models.BatchStep"]:
    """The batch's step records, oldest first."""
    return (
        db.query(models.BatchStep)
        .filter(models.BatchStep.batch_id == batch_id)
        .order_by(models.BatchStep.done_at, models.BatchStep.id)
        .all()
    )


def _latest(db: Session, batch_id: int, step_key: str) -> Optional["models.BatchStep"]:
    """The record of ``step_key`` on the batch: the latest, if there are several."""
    return (
        db.query(models.BatchStep)
        .filter(
            models.BatchStep.batch_id == batch_id,
            models.BatchStep.step_key == step_key,
        )
        .order_by(models.BatchStep.done_at.desc(), models.BatchStep.id.desc())
        .first()
    )


def pitch_time(db: Session, batch: Any, now: Optional[datetime] = None) -> Optional[datetime]:
    """When the batch's recorded ``pitch`` step was done, or None.

    None too for a time still to come: a pitch that has not happened is not
    when fermentation started.
    """
    step = _latest(db, batch.id, PITCH_STEP)
    if step is None:
        return None
    done_at = batch_annotations.aware(step.done_at)
    now = batch_annotations.aware(now) if now is not None else utcnow()
    return done_at if done_at <= now else None


# ---------------------------------------------------------------------------
# The task and the note that follow a record
# ---------------------------------------------------------------------------


def wait_day(ends_at: datetime, brewer_day: Optional[date]) -> date:
    """The calendar day a wait ending at ``ends_at`` ends on.

    The server's day (UTC), unless the browser sent the brewer's own and it is
    within a day of it -- no zone is further off than that, so anything else
    is a wrong clock (``batch_service.brewer_day``).
    """
    server_day = batch_annotations.aware(ends_at).astimezone(timezone.utc).date()
    if brewer_day is None or abs((brewer_day - server_day).days) > 1:
        return server_day
    return brewer_day


def _task_of(db: Session, step: "models.BatchStep") -> Optional["models.BatchTask"]:
    if step.task_id is None:
        return None
    return db.get(models.BatchTask, step.task_id)


def _drop_task(db: Session, step: "models.BatchStep") -> None:
    """Delete the step's wait task, or leave a ticked-off one and unlink it."""
    task = _task_of(db, step)
    step.task = None
    step.task_id = None
    if task is not None and task.completed_at is None:
        db.delete(task)


def _sync_task(
    db: Session,
    step: "models.BatchStep",
    definition: Optional[beverage_types.ProcessStep],
    brewer_day: Optional[date],
) -> None:
    ends_at = wait_until(step)
    if ends_at is None:
        _drop_task(db, step)
        return
    day = wait_day(ends_at, brewer_day)
    task = _task_of(db, step)
    if task is not None:
        task.scheduled_date = day
        return
    label = (definition.label if definition is not None else "") or step.step_key
    title = (
        definition.wait_task_title if definition is not None else None
    ) or "%s: wait over" % label
    step.task = models.BatchTask(
        batch_id=step.batch_id,
        title=title,
        is_milestone=False,
        milestone_type=None,
        scheduled_date=day,
    )


def note_key(step_key: str) -> str:
    return STEP_NOTE_PREFIX + step_key


def _sync_note(
    db: Session,
    step: "models.BatchStep",
    definition: Optional[beverage_types.ProcessStep],
    previous_notes: Optional[str],
) -> None:
    """Write or move the step's timeline note; see the module docstring."""
    if step.step_key == PITCH_STEP:
        return
    key = note_key(step.step_key)
    title = (definition.label if definition is not None else "") or step.step_key
    starts_at = batch_annotations.aware(step.done_at)
    ends_at = wait_until(step)
    body = step.notes or None
    row = batch_annotations._existing(db, step.batch_id, key=key).get(key)
    if row is None:
        db.add(
            models.BatchAnnotation(
                batch_id=step.batch_id,
                starts_at=starts_at,
                ends_at=ends_at,
                kind=KIND_AUTO,
                title=title,
                body=body,
                source=SOURCE_SYSTEM,
                system_key=key,
            )
        )
        return
    if row.dismissed:
        return
    row.starts_at = starts_at
    row.ends_at = ends_at
    row.title = title
    # The text follows the record only while it still says what the record
    # said: from the moment the brewer edits it on the timeline it is theirs.
    if row.body == (previous_notes or None):
        row.body = body


def _drop_note(db: Session, step: "models.BatchStep") -> None:
    if step.step_key == PITCH_STEP:
        return
    key = note_key(step.step_key)
    row = batch_annotations._existing(db, step.batch_id, key=key).get(key)
    if row is not None and not row.dismissed:
        db.delete(row)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def record_step(
    db: Session,
    batch: Any,
    step_key: str,
    values: Dict[str, Any],
    wait_ends_on: Optional[date] = None,
) -> Tuple["models.BatchStep", bool]:
    """Record ``step_key`` as done on ``batch``, or change its record. Commits.

    ``values`` holds the keys the request sent, of ``RECORD_FIELDS``. Returns
    the record and whether it is new.

    Raises ``UnknownStep`` for a key the batch's type does not have.
    """
    beverage_type = getattr(batch, "beverage_type", None)
    type_definition = beverage_types.definition(
        beverage_type if beverage_types.is_beverage_type(beverage_type) else None
    )
    definition = type_definition.step(step_key)
    if definition is None:
        raise UnknownStep(step_key, type_definition.key, type_definition.step_keys)

    values = {key: value for key, value in values.items() if key in RECORD_FIELDS}
    if "done_at" in values:
        values["done_at"] = batch_annotations.aware(values["done_at"]) or utcnow()

    step = _latest(db, batch.id, step_key)
    created = step is None
    previous_notes = None
    if created:
        values.setdefault("done_at", utcnow())
        # No word about the wait: the step's own. Said as null or 0: none.
        values.setdefault("wait_hours", definition.wait_hours)
        step = models.BatchStep(batch_id=batch.id, step_key=step_key, **values)
        db.add(step)
    else:
        previous_notes = step.notes
        for key, value in values.items():
            setattr(step, key, value)

    _sync_task(db, step, definition, wait_ends_on)
    _sync_note(db, step, definition, previous_notes)
    db.commit()
    db.refresh(step)
    return step, created


def get_step(db: Session, batch_id: int, step_id: int) -> "models.BatchStep":
    step = (
        db.query(models.BatchStep)
        .filter(models.BatchStep.id == step_id, models.BatchStep.batch_id == batch_id)
        .first()
    )
    if step is None:
        raise StepNotFound()
    return step


def delete_step(db: Session, batch_id: int, step_id: int) -> None:
    """Undo a record: it, its timeline note and its wait task go. Commits.

    A task the brewer ticked off and a note they deleted are theirs and stay
    as they are.
    """
    step = get_step(db, batch_id, step_id)
    _drop_task(db, step)
    _drop_note(db, step)
    db.delete(step)
    db.commit()


__all__ = [
    "PITCH_STEP",
    "RECORD_FIELDS",
    "STEP_NOTE_PREFIX",
    "StepError",
    "StepNotFound",
    "UnknownStep",
    "delete_step",
    "get_step",
    "list_steps",
    "note_key",
    "pitch_time",
    "record_step",
    "wait_day",
    "wait_until",
]
