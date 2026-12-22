"""How carbonated a kegged or bottled batch is by now, as an estimate.

``GET /batches/{batch_id}/conditioning/carbonation`` answers what the
conditioning page shows: the target, the CO2 the beer started with, where it
is now, where it is heading and when it is ready, with the curve to draw.
``modules/carbonation_estimate`` has the model and its constants.

Read-only and computed on every request: a reading added, a pressure
corrected or a new target shows on the next load with nothing to keep in
sync. The endpoint loads; the module computes.
"""

from datetime import datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

import Database.Models as models
from Database.Models.fermentation_readings import SOURCE_MANUAL, utcnow
from Database.Schemas.carbonation_estimate import CarbonationEstimate
from database import get_db
from modules import carbonation_estimate as model
from modules import fermentation_plan
from modules.brewing_calculations import PSI_TO_BAR

router = APIRouter()

# The statuses in which the beer is conditioning now (``packaging`` is the
# legacy one, read as conditioning).
_CONDITIONING = ("conditioning", "packaging")
_FINISHED = ("complete", "archived")
# Readings this long before packaging are enough for the warm end of
# fermentation and the cold crash before it.
_BEFORE_PACKAGING = timedelta(
    days=model.COLD_CRASH_LOOKBACK_DAYS + model.WARM_END_WINDOW_DAYS + 1
)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _bar(psi: Optional[float]) -> Optional[float]:
    return None if psi is None else round(psi * PSI_TO_BAR, 3)


def _method(batch) -> Optional[str]:
    """``keg``, ``bottles``, or None for a beer packaged still."""
    if batch.carbonation_method == "none":
        return None
    if batch.package_type == "bottles" or batch.carbonation_method == "priming":
        return "bottles"
    return "keg"


def _history_times(db: Session, batch_id: int, to_statuses) -> List[datetime]:
    rows = (
        db.query(models.BatchWorkflowHistory.changed_at)
        .filter(
            models.BatchWorkflowHistory.batch_id == batch_id,
            models.BatchWorkflowHistory.to_status.in_(to_statuses),
        )
        .order_by(models.BatchWorkflowHistory.changed_at.desc())
        .all()
    )
    return [_aware(changed_at) for (changed_at,) in rows if changed_at is not None]


def packaged_at(db: Session, batch) -> datetime:
    """The moment the beer went into the keg or the bottles.

    The packaging record holds a date. The batch's move into conditioning
    holds a time, and when it happened within a day of that date it is the
    packaging run itself (``record_packaging`` writes both together), so that
    time is used. Otherwise the start of the packaging date, UTC.
    """
    day = batch.packaging_date
    for moved in _history_times(db, batch.id, ("conditioning",)):
        if abs((moved.date() - day).days) <= 1:
            return moved
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _left_conditioning_at(db: Session, batch) -> Optional[datetime]:
    """When a finished batch left conditioning, if the history says."""
    for status in _FINISHED:
        times = _history_times(db, batch.id, (status,))
        if times:
            return times[0]
    return None


def _readings(db: Session, batch_id: int, *criteria) -> List[model.Reading]:
    rows = (
        db.query(
            models.FermentationReadings.timestamp,
            models.FermentationReadings.temperature,
            models.FermentationReadings.pressure_bar,
        )
        .filter(
            models.FermentationReadings.batch_id == batch_id,
            models.FermentationReadings.excluded.is_(False),
            *criteria,
        )
        .order_by(models.FermentationReadings.timestamp)
        .all()
    )
    return [model.reading_from_row(row) for row in rows]


def _target(batch, method: Optional[str], requested: Optional[float]) -> dict:
    if batch.target_co2_volumes is not None and batch.target_co2_volumes > 0:
        volumes, source = float(batch.target_co2_volumes), "batch"
    elif requested is not None:
        volumes, source = float(requested), "request"
    else:
        volumes, source = model.DEFAULT_TARGET_VOLUMES, "default"
    target = {"volumes": volumes, "source": source}
    if method == "bottles":
        target["temperature_range_c"] = list(model.BOTTLE_TARGET_TEMP_RANGE_C)
    else:
        temperature = _keg_temperature(batch)
        psi = model.pressure_for_volumes(temperature, volumes)
        target.update(
            temperature_c=temperature,
            pressure_psi=round(psi, 2),
            pressure_bar=_bar(psi),
        )
    return target


def _keg_temperature(batch) -> float:
    """The keg temperature: the conditioning one, the record's, or 3 C."""
    for value in (batch.conditioning_temp_c, batch.carb_temp_c):
        if value is not None:
            return float(value)
    return model.DEFAULT_KEG_TEMP_C


def _start(db: Session, batch, method: str, started_at: datetime) -> dict:
    """The CO2 in the beer at packaging: the estimate, and the override."""
    if method == "bottles" and batch.priming_temp_c is not None:
        estimate = model.bottling_co2(batch.priming_temp_c)
    else:
        before = _readings(
            db,
            batch.id,
            models.FermentationReadings.timestamp < started_at,
            models.FermentationReadings.timestamp >= started_at - _BEFORE_PACKAGING,
        )
        profile = batch.fermentation_profile
        steps = fermentation_plan.lay_out(
            list(profile.steps) if profile is not None else [],
            batch.fermentation_started_at,
        )
        estimate = model.starting_co2(before, started_at, steps)
    override = batch.packaged_co2_volumes
    return {
        "volumes": round(estimate.volumes if override is None else override, 3),
        "source": "estimate" if override is None else "override",
        "estimated_volumes": round(estimate.volumes, 3),
        "temperature_c": round(estimate.temperature_c, 2),
        "pressure_psi": round(estimate.pressure_psi, 2),
        "pressure_bar": _bar(estimate.pressure_psi),
        "temperature_source": estimate.temperature_source,
        "pressure_source": estimate.pressure_source,
    }


def _keg_time_constant(keg) -> float:
    return round(model.keg_time_constant(keg.volume_l, keg.size_l), 3)


def _points(summary: dict) -> List[dict]:
    return [
        {"time": point["time"], "volumes": round(point["volumes"], 3)}
        for point in summary["curve"]
    ]


def _per_keg(kegs, time_constants, slowest, keg_curve, target_volumes, as_of) -> dict:
    """``kegs`` and ``curves`` of the answer: one curve per fill level.

    ``slowest`` is the summary already made for ``time_constants[0]``. The
    other curves are drawn as far as that one, so the chart's lines end
    together.
    """
    if not kegs:
        return {"kegs": [], "curves": []}
    summaries = {time_constants[0]: slowest}
    end = slowest["curve"][-1]["time"]
    for tau_days in time_constants[1:]:
        summaries[tau_days] = model.summarise(
            "keg", keg_curve(tau_days), target_volumes, as_of, draw_until=end
        )
    curves = [
        {
            "time_constant_days": tau_days,
            "kegs": [k.position for k in kegs if _keg_time_constant(k) == tau_days],
            "points": _points(summaries[tau_days]),
        }
        for tau_days in time_constants
    ]
    answer = []
    for keg in kegs:
        tau_days = _keg_time_constant(keg)
        summary = summaries[tau_days]
        answer.append(
            {
                "position": keg.position,
                "label": keg.label,
                "size_l": keg.size_l,
                "volume_l": keg.volume_l,
                "time_constant_days": tau_days,
                "current_volumes": round(summary["current_volumes"], 3),
                "percent": round(summary["percent"], 1),
                "outcome": summary["outcome"],
                "ready_at": summary["ready_at"],
                "curve": time_constants.index(tau_days),
            }
        )
    return {"kegs": answer, "curves": curves}


def build_estimate(
    db: Session, batch, now: datetime, requested_target: Optional[float] = None
) -> dict:
    """The whole answer for a batch, as the response model takes it."""
    answer = {"batch_id": batch.id, "available": False}
    method = _method(batch)
    if method is None:
        return {**answer, "reason": "not_carbonated"}
    target = _target(batch, method, requested_target)
    answer.update(target=target)
    if batch.packaging_date is None:
        # Nothing says when, or into what: the target is all there is.
        return {**answer, "reason": "no_packaging_record"}

    started_at = packaged_at(db, batch)
    start = _start(db, batch, method, started_at)
    since = _readings(
        db,
        batch.id,
        models.FermentationReadings.source == SOURCE_MANUAL,
        models.FermentationReadings.timestamp >= started_at,
    )
    # One time constant per fill level, slowest first; a batch that does not
    # list its kegs has the full keg's.
    kegs = list(batch.kegs) if method == "keg" else []
    time_constants = sorted(
        {_keg_time_constant(keg) for keg in kegs}, reverse=True
    ) or [model.KEG_TIME_CONSTANT_DAYS]

    def keg_curve(tau_days: float):
        recorded = batch.carb_pressure_psi
        return model.keg_pieces(
            started_at,
            start["volumes"],
            since,
            temperature_c=target["temperature_c"],
            pressure_psi=(
                target["pressure_psi"] if recorded is None else float(recorded)
            ),
            first_source="target" if recorded is None else "record",
            tau_days=tau_days,
        )

    if method == "keg":
        pieces = keg_curve(time_constants[0])
    else:
        known = next(
            (
                float(v)
                for v in (batch.conditioning_temp_c, batch.priming_temp_c)
                if v is not None
            ),
            None,
        )
        pieces = model.bottle_pieces(
            started_at,
            start["volumes"],
            target["volumes"],
            since,
            temperature_c=model.DEFAULT_BOTTLE_TEMP_C if known is None else known,
            first_source="default" if known is None else "record",
        )

    # A finished batch's curve stops where it left conditioning.
    if batch.status in _CONDITIONING:
        as_of = now
    else:
        as_of = _left_conditioning_at(db, batch)
    summary = model.summarise(method, pieces, target["volumes"], as_of)
    per_keg = _per_keg(
        kegs, time_constants, summary, keg_curve, target["volumes"], as_of
    )
    conditions = summary.pop("conditions")
    return {
        **answer,
        **per_keg,
        "available": True,
        "method": method,
        "started_at": started_at,
        "start": start,
        **summary,
        "current_volumes": round(summary["current_volumes"], 3),
        "percent": round(summary["percent"], 1),
        "settles_at_volumes": round(summary["settles_at_volumes"], 3),
        "conditions": {
            "temperature_c": round(conditions["temperature_c"], 2),
            "pressure_psi": (
                None
                if conditions["pressure_psi"] is None
                else round(conditions["pressure_psi"], 2)
            ),
            "pressure_bar": _bar(conditions["pressure_psi"]),
            "source": conditions["source"],
        },
        "curve": _points(summary),
    }


@router.get(
    "/batches/{batch_id}/conditioning/carbonation",
    response_model=CarbonationEstimate,
    tags=["fermentation"],
    summary="An estimate of how carbonated the kegged or bottled beer is",
)
def get_carbonation_estimate(
    batch_id: int,
    target_co2_volumes: Optional[float] = Query(
        None,
        gt=0,
        le=6,
        description=(
            "The target to estimate towards when the batch has none saved "
            "(the page's suggestion for the beer's style)"
        ),
    ),
    db: Session = Depends(get_db),
):
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return CarbonationEstimate(
        **build_estimate(db, batch, utcnow(), target_co2_volumes)
    )
