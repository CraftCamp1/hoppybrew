"""The profiles of a batch, as the AI may suggest them.

A batch in planning needs a mash profile, a target water and a fermentation
profile. The AI sees the profiles the planning page offers and names one of
each; the user sees a card with what is chosen now and what is suggested, and
only their click writes it, through the same ``batch_service.update_batch`` as
the page.

A suggestion holds ids and nothing else: a profile itself is never changed, as
other batches use it too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

import Database.Models as models
from Database.timestamps import utc_now
from modules import batch_service
from modules import shared_recipe_format as fmt

#: When each can still be chosen. Water and mash are over once it is brewed.
BEFORE_BREWED = ("planning", "brewing")
WHILE_FERMENTING = BEFORE_BREWED + ("fermenting",)


#: An empty profile; not offered.
NO_STEPS = "no steps"


class Refused(ValueError):
    """What the AI sent cannot be suggested. It is told why."""


def _number(value: Any) -> str:
    return f"{float(value or 0):g}"


def _days(count: int) -> str:
    return f"{count} day" if count == 1 else f"{count} days"


def _mash_text(row: Any) -> str:
    steps = sorted(row.steps, key=lambda s: s.id)
    return "; ".join(
        f"{s.name or 'Step'}: {_number(s.step_temp)} °C, {_number(s.step_time)} min" for s in steps
    ) or NO_STEPS


_IONS = (("Ca", "calcium"), ("Mg", "magnesium"), ("Na", "sodium"), ("Cl", "chloride"),
         ("SO4", "sulfate"), ("HCO3", "bicarbonate"))


def _water_text(row: Any) -> str:
    return ", ".join(f"{name} {_number(getattr(row, column))}" for name, column in _IONS) + " ppm"


def _fermentation_text(row: Any) -> str:
    texts = []
    for step in sorted(row.steps, key=lambda s: s.step_order):
        text = f"{step.name or 'Step'}: "
        text += f"{_number(step.temperature)} °C, " if step.temperature is not None else ""
        text += _days(step.duration_days or 0)
        if step.ramp_days:
            text += f" after {_days(step.ramp_days)} of change"
        if step.pressure_psi:
            text += f", {_number(step.pressure_psi)} psi"
        texts.append(text)
    return "; ".join(texts) or NO_STEPS


@dataclass(frozen=True)
class Kind:
    label: str
    column: str
    model: type
    text: Callable[[Any], str]
    until: Tuple[str, ...]
    beer_only: bool


KINDS: Dict[str, Kind] = {
    "mash": Kind("Mash", "mash_profile_id", models.MashProfiles, _mash_text, BEFORE_BREWED, True),
    "target_water": Kind("Target water", "target_water_profile_id", models.WaterProfiles, _water_text,
                         BEFORE_BREWED, True),
    "fermentation": Kind("Fermentation", "fermentation_profile_id", models.FermentationProfiles,
                         _fermentation_text, WHILE_FERMENTING, False),
}


def _is_copy(name: Optional[str]) -> bool:
    """An import numbers a profile it already had: "Balanced (2)"."""
    return (name or "").rstrip().endswith(")") and (name or "").rsplit("(", 1)[-1].rstrip(") ").isdigit()


def offered(db: Session, key: str, search: Optional[str] = None) -> List[Dict[str, Any]]:
    """The profiles of one kind, each content once, under its plainest name."""
    kind = KINDS[key]
    query = db.query(kind.model)
    if key == "target_water":
        query = query.filter(models.WaterProfiles.profile_type == "target")
    found: Dict[str, Any] = {}
    for row in query.order_by(kind.model.id):
        text = kind.text(row)
        if text == NO_STEPS:
            continue
        if text not in found or (_is_copy(found[text].name) and not _is_copy(row.name)):
            found[text] = row
    words = (search or "").lower().split()
    return [
        {"id": row.id, "name": row.name or "Unnamed", "what": text}
        for text, row in found.items()
        if all(word in f"{row.name} {text}".lower() for word in words)
    ]


def current(db: Session, batch: Any) -> Dict[str, Any]:
    """What is chosen for the batch now, for the model."""
    chosen = {}
    for key, kind in KINDS.items():
        row = db.get(kind.model, getattr(batch, kind.column) or 0)
        if row is not None:
            chosen[key] = {"id": row.id, "name": row.name, "what": kind.text(row)}
        elif batch.status in kind.until and not (kind.beer_only and batch.beverage_type != "beer"):
            chosen[key] = "not chosen yet"
    source = db.get(models.WaterProfiles, batch.source_water_profile_id or 0)
    if source is not None:
        chosen["source_water"] = {"name": source.name, "what": _water_text(source)}
    return chosen


class ProfilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: int
    reason: fmt._long_text(600) = Field(
        description="One to three sentences for the user: why these fit this batch."
    )
    mash: Optional[int] = Field(None, description="id from list_profiles, kind mash")
    target_water: Optional[int] = Field(None, description="id from list_profiles, kind target_water")
    fermentation: Optional[int] = Field(None, description="id from list_profiles, kind fermentation")

    @model_validator(mode="after")
    def _something(self):
        if not any(getattr(self, key) is not None for key in KINDS):
            raise ValueError("Give at least one of mash, target_water and fermentation.")
        return self


@dataclass
class Built:
    batch_id: int
    body: Dict[str, Any]
    summary: Dict[str, Any]


def _why_not(kind: Kind, batch: Any) -> Optional[str]:
    if kind.beer_only and batch.beverage_type != "beer":
        return f"A cider batch has no {kind.label.lower()}."
    if batch.status not in kind.until:
        return f"The batch is {batch.status}: it is too late to choose its {kind.label.lower()}."
    return None


def build(db: Session, data: ProfilesInput) -> Built:
    """A suggestion ready to be shown and stored. Writes nothing."""
    batch = db.get(models.Batches, data.batch_id)
    if batch is None:
        raise Refused("There is no batch with that id.")
    before, after, changes = {}, {}, []
    for key, kind in KINDS.items():
        wanted = getattr(data, key)
        if wanted is None:
            continue
        problem = _why_not(kind, batch)
        if problem:
            raise Refused(problem)
        row = db.get(kind.model, wanted)
        if row is None or (key == "target_water" and row.profile_type != "target"):
            raise Refused(f"There is no {kind.label.lower()} profile {wanted}. Take an id from list_profiles.")
        now = getattr(batch, kind.column)
        if now == row.id:
            continue
        old = db.get(kind.model, now) if now else None
        before[kind.column], after[kind.column] = now, row.id
        changes.append({
            "group": kind.label, "label": kind.label,
            "before": f"{old.name}\n{kind.text(old)}" if old is not None else None,
            "after": f"{row.name}\n{kind.text(row)}",
            "kind": "changed" if old is not None else "added",
        })
    if not changes:
        raise Refused("The batch has these profiles already. There is nothing to change.")
    return Built(batch.id, {"before": before, "after": after}, {
        "name": batch.batch_name, "beverage_type": batch.beverage_type, "reason": data.reason,
        "figures": {"before": None, "after": {}}, "changes": changes, "facts": [], "ingredients": [],
        "warnings": [],
    })


def is_stale(db: Session, proposal: "models.AIProposal") -> bool:
    """Somebody chose another profile since, a profile is gone, or it is too late."""
    batch = db.get(models.Batches, proposal.batch_id) if proposal.batch_id else None
    if batch is None:
        return True
    for kind in KINDS.values():
        if kind.column not in proposal.body["after"]:
            continue
        if (
            getattr(batch, kind.column) != proposal.body["before"][kind.column]
            or _why_not(kind, batch)
            or db.get(kind.model, proposal.body["after"][kind.column]) is None
        ):
            return True
    return False


def apply(db: Session, proposal: "models.AIProposal", user_id: Optional[int]) -> None:
    """Write the chosen profiles and mark the proposal, in one commit."""
    batch = db.get(models.Batches, proposal.batch_id)
    payload = dict(proposal.body["after"])
    if "target_water_profile_id" in payload:
        # The older column the planning page keeps the same.
        payload["water_profile_id"] = payload["target_water_profile_id"]
    proposal.status, proposal.decided_at = "accepted", utc_now()
    batch_service.update_batch(db, batch, payload, user_id=user_id)
