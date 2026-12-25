"""``GET /dashboard/summary``: the control room in one request.

The dashboard used to fire five requests (recipes, batches, inventory, the
shopping list, purchases) and then work out "active batches" in the browser,
archived ones included in its lists. It now asks once: this endpoint loads what
the rules need and ``modules/dashboard_summary`` decides what it means, so the
rules are tested without a database (batch 34, 7 Dec 2026, is the reason the
page exists in this form).

Load is small on purpose: only ongoing batches get tasks, devices and readings
loaded, readings only for the last 48 hours plus a short tail for "latest",
and every list is bounded by the handful of batches a home brewery runs at
once.
"""

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload, selectinload

import Database.Models as models
from Database.Models.fermentation_readings import utcnow
from Database.Models.stock_ledger import WantedItem
from Database.Schemas.dashboard import DashboardSummary
from app_version import get_version
from auth import owner_id_of, require_active_user
from database import get_db
from logger_config import get_logger
from modules import dashboard_summary as ds
from modules import fermentation_plan, must, ntfy_notify

logger = get_logger(__name__)

router = APIRouter()

# Readings kept beyond the 48 h window, newest first, so a vessel that went
# quiet two days ago still shows its last value instead of nothing.
LATEST_TAIL = 20


def _brewhouse_efficiency(b) -> Optional[float]:
    """The batch's measured brewhouse efficiency, or None (#457).

    ``brew_losses`` is derived on read and only reads the grain bill when the
    OG and a volume are there; skip it entirely for a batch that cannot have
    the figure. ``pct`` is only set when the figure is "recorded".
    """
    if b.measured_og is None or b.fermenter_volume_l is None:
        return None
    # None altogether for a batch with no mash (a cider).
    figure = b.brew_losses["brewhouse_efficiency"]
    return figure["pct"] if figure is not None else None


def _batch(b) -> ds.Batch:
    recipe = b.recipe
    # A back-sweetened cider fermented to the gravity before the sweetener.
    sweetening = must.back_sweetening_for_batch(b)
    return ds.Batch(
        id=b.id,
        name=b.batch_name,
        status=(b.status or "").lower(),
        beverage_type=b.beverage_type or ds.DEFAULT_BEVERAGE_TYPE,
        est_color=recipe.est_color if recipe is not None else None,
        fermented_gravity=sweetening.gravity_before if sweetening is not None else None,
        batch_size=b.batch_size,
        brew_date=ds._as_date(b.brew_date),
        batch_number=b.batch_number,
        measured_og=b.measured_og,
        measured_fg=b.measured_fg,
        packaged_volume_l=b.packaged_volume_l,
        recipe_og=(recipe.og or recipe.est_og) if recipe is not None else None,
        recipe_fg=(recipe.fg or recipe.est_fg) if recipe is not None else None,
        ready_to_drink_date=b.ready_to_drink_date,
        brewhouse_efficiency_pct=_brewhouse_efficiency(b),
    )


def _task(t) -> ds.Task:
    return ds.Task(
        id=t.id,
        batch_id=t.batch_id,
        title=t.title or "",
        scheduled_date=t.scheduled_date,
        completed=t.completed_at is not None,
        is_milestone=bool(t.is_milestone),
        milestone_type=t.milestone_type,
        duration_days=t.duration_days,
    )


def _reading(r) -> ds.Reading:
    return ds.Reading(
        time=r.timestamp,
        gravity=r.gravity,
        temperature=r.temperature,
        pressure_bar=getattr(r, "pressure_bar", None),
        raw=r.raw if isinstance(r.raw, dict) else None,
        # Readings gain an "excluded" flag in a parallel change; until then
        # every reading counts.
        excluded=bool(getattr(r, "excluded", False)),
    )


def _readings_for(db: Session, device_id: int, batch_id: int, since: datetime) -> List[ds.Reading]:
    base = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.device_id == device_id,
        models.FermentationReadings.batch_id == batch_id,
    )
    recent = base.filter(models.FermentationReadings.timestamp >= since).all()
    tail = (
        base.order_by(models.FermentationReadings.timestamp.desc())
        .limit(LATEST_TAIL)
        .all()
    )
    seen = {}
    for row in [*recent, *tail]:
        seen[row.id] = row
    return [_reading(r) for r in seen.values()]


def _plan_for(batch, now: datetime) -> Optional[dict]:
    profile = batch.fermentation_profile
    if profile is None:
        return None
    return fermentation_plan.build_plan(
        list(profile.steps), batch.fermentation_started_at, now
    )


def _stock(db: Session, today: date) -> tuple:
    """Inventory figures, or empty ones if the ledger cannot be read.

    The stock ledger is its own feature with its own tables; a fault there must
    not take the brewing half of the dashboard down with it.
    """
    from api.endpoints.stock_ledger import get_inventory_dashboard

    try:
        inventory = get_inventory_dashboard(today=today, db=db)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("dashboard: inventory figures unavailable (%s)", type(exc).__name__)
        db.rollback()
        return {}, 0
    try:
        wanted = (
            db.query(WantedItem)
            .filter(WantedItem.status.in_(["wanted", "ordered", "shipped"]))
            .all()
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("dashboard: shopping list unavailable (%s)", type(exc).__name__)
        db.rollback()
        wanted = []
    costs = [float(w.estimated_cost) for w in wanted if w.estimated_cost is not None]
    stock = {
        "total_items": inventory.get("total_items"),
        "total_value": round(inventory.get("total_value") or 0.0, 2),
        "low_stock_count": inventory.get("low_stock_count"),
        "expiring_soon_count": inventory.get("expiring_soon_count"),
        "shopping_count": len(wanted),
        "shopping_estimated_cost": round(sum(costs), 2) if costs else None,
    }
    return stock, inventory.get("expiring_soon_count") or 0


@router.get(
    "/dashboard/summary",
    response_model=DashboardSummary,
    tags=["dashboard"],
    summary="Control-room summary: attention, live vessels, next up, pipeline, figures",
)
def get_dashboard_summary(
    today: Optional[date] = Query(
        None,
        description="The brewer's local date (the browser sends it); defaults to the UTC date",
    ),
    db: Session = Depends(get_db),
    current_user=Depends(require_active_user),
):
    now = utcnow()
    today = today or now.date()

    rows = (
        db.query(models.Batches)
        .options(
            # The grain bill is what a measured efficiency is worked out
            # from: loaded in two queries, not one per measured batch.
            joinedload(models.Batches.recipe).selectinload(models.Recipes.fermentables),
            selectinload(models.Batches.inventory_fermentables),
            # A cider's back-sweetening, for its attenuation and its vessel.
            selectinload(models.Batches.steps),
        )
        .all()
    )
    batches = [_batch(b) for b in rows]
    ongoing_rows = [b for b in rows if (b.status or "").lower() in ds.ONGOING_STATUSES]
    ongoing_ids = {b.id for b in ongoing_rows}
    names = {b.id: b.batch_name for b in ongoing_rows}
    statuses = {b.id: b.status for b in ongoing_rows}

    tasks = (
        [
            _task(t)
            for t in db.query(models.BatchTask)
            .filter(models.BatchTask.batch_id.in_(ongoing_ids))
            .all()
        ]
        if ongoing_ids
        else []
    )

    # Live vessels: hydrometers assigned to an ongoing batch.
    devices = (
        db.query(models.Device)
        .filter(models.Device.batch_id.in_(ongoing_ids))
        .filter(models.Device.is_active.isnot(False))
        .order_by(models.Device.name)
        .all()
        if ongoing_ids
        else []
    )
    by_id = {b.id: b for b in ongoing_rows}
    plans = {}
    since = now - timedelta(hours=ds.SPARKLINE_HOURS)
    vessels, attention = [], []
    for device in devices:
        batch = by_id[device.batch_id]
        if batch.id not in plans:
            plans[batch.id] = _plan_for(batch, now)
        og = batch.measured_og or (
            (batch.recipe.og or batch.recipe.est_og) if batch.recipe is not None else None
        )
        readings = _readings_for(db, device.id, batch.id, since)
        vessel = ds.Vessel(
            device_id=device.id,
            device_name=device.name,
            device_type=device.device_type,
            batch_id=batch.id,
            batch_name=batch.batch_name,
            batch_status=(batch.status or "").lower(),
            last_seen_at=device.last_seen_at,
            readings=readings,
            plan=plans[batch.id],
            og=og,
            og_source=("measured" if batch.measured_og else "recipe") if og else None,
            back_sweetening=must.back_sweetening_for_batch(batch),
        )
        view = ds.vessel_view(vessel, now)
        vessels.append(view)
        attention.extend(ds.vessel_attention(view, readings, now))

    stock, expiring = _stock(db, today)
    attention.extend(ds.task_attention(tasks, names, today, statuses))
    attention.extend(ds.stale_attention([b for b in batches if b.id in ongoing_ids], today))
    attention.extend(ds.stock_attention(expiring))

    figures = ds.figures(batches, ds.ready_dates_from_tasks(tasks), today)
    figures["stock"] = stock

    settings = ntfy_notify.settings_for(db, owner_id_of(current_user))
    reporting = sum(1 for v in vessels if not v["quiet"] and v["last_seen_at"] is not None)

    return DashboardSummary(
        generated_at=now,
        today=today,
        attention=ds.sort_attention(attention),
        vessels=vessels,
        upcoming=ds.upcoming(tasks, names, today, statuses),
        pipeline=ds.pipeline(batches),
        figures=figures,
        system={
            "devices_assigned": len(devices),
            "devices_reporting": reporting,
            "ntfy": {
                "configured": ntfy_notify.is_configured(settings),
                "enabled": bool(settings and settings.enabled),
                "last_status": settings.last_status if settings else None,
                "last_sent_at": settings.last_sent_at if settings else None,
            },
            "app_version": get_version(),
        },
        counts={
            "recipes": db.query(models.Recipes).count(),
            "batches": len(rows),
        },
    )
