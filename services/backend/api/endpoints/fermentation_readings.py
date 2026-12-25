# api/endpoints/fermentation_readings.py

from datetime import datetime

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import get_db
import Database.Models as models
import Database.Schemas as schemas
from typing import List, Literal, Optional
from Database.Models.fermentation_readings import SOURCE_MANUAL
from Database.timestamps import as_utc
from modules import must
from modules.brewing_calculations import calculate_abv, calculate_attenuation
from modules import batch_annotations
from logger_config import get_logger

router = APIRouter()

logger = get_logger(__name__)


@router.post(
    "/batches/{batch_id}/fermentation/readings",
    response_model=schemas.FermentationReading,
    status_code=201,
    tags=["fermentation"],
    summary="Add fermentation reading",
    response_description="The created fermentation reading",
)
def create_fermentation_reading(
    batch_id: int,
    reading: schemas.FermentationReadingCreate,
    db: Session = Depends(get_db),
):
    """
    Add a new fermentation reading to a batch.

    Records gravity, temperature, pH, and other fermentation metrics
    to track the progress of fermentation over time.

    This is the path a person types a hydrometer reading into, so the stored
    row is marked ``source='manual'``. Readings a device reports arrive at
    ``POST /api/ingest/*`` instead and are marked ``source='device'``; both are
    charted identically.

    ``device_id`` is optional and names the fermenter, not the instrument: a
    batch split across vessels has one sensor per vessel, and a pH taken by
    hand from vessel B belongs on vessel B's series. It must be a device
    currently assigned to this batch, so a reading cannot be filed under some
    other batch's sensor.
    """
    # Verify batch exists
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    if reading.device_id is not None:
        device = (
            db.query(models.Device).filter(models.Device.id == reading.device_id).first()
        )
        if device is None or device.batch_id != batch_id:
            raise HTTPException(
                status_code=422,
                detail="That fermenter's device is not assigned to this batch",
            )

    # Create the reading
    db_reading = models.FermentationReadings(
        batch_id=batch_id,
        timestamp=reading.timestamp,
        gravity=reading.gravity,
        temperature=reading.temperature,
        ph=reading.ph,
        pressure_bar=reading.pressure_bar,
        notes=reading.notes,
        source=SOURCE_MANUAL,
        device_id=reading.device_id,
    )

    db.add(db_reading)
    try:
        db.commit()
    except IntegrityError:
        # One reading per device per second (the ingest idempotency index)
        # also covers a manual reading filed under that device's fermenter.
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That fermenter already has a reading at this exact time",
        )
    db.refresh(db_reading)

    return db_reading


@router.get(
    "/batches/{batch_id}/fermentation/readings",
    response_model=List[schemas.FermentationReading],
    tags=["fermentation"],
    summary="Get all fermentation readings for a batch",
    response_description="List of fermentation readings ordered by timestamp",
)
def get_fermentation_readings(
    batch_id: int,
    source: Optional[Literal["manual", "device", "import"]] = Query(
        None, description="Only readings written this way"
    ),
    since: Optional[datetime] = Query(
        None,
        description="Only readings taken at or after this time (taken as UTC without a zone)",
    ),
    db: Session = Depends(get_db),
):
    """
    Retrieve the fermentation readings of a batch.

    Returns readings in chronological order (oldest to newest). All of them
    by default; ``source`` and ``since`` narrow the list, which is how the
    conditioning page asks for the readings typed in since the beer was
    kegged or bottled without also loading every reading a hydrometer sent
    during fermentation.
    """
    # Verify batch exists
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    query = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.batch_id == batch_id
    )
    if source is not None:
        query = query.filter(models.FermentationReadings.source == source)
    if since is not None:
        query = query.filter(models.FermentationReadings.timestamp >= as_utc(since))

    # Readings ordered by timestamp
    return query.order_by(models.FermentationReadings.timestamp).all()


@router.put(
    "/fermentation/readings/{reading_id}",
    response_model=schemas.FermentationReading,
    tags=["fermentation"],
    summary="Update fermentation reading",
    response_description="The updated fermentation reading",
)
def update_fermentation_reading(
    reading_id: int,
    reading: schemas.FermentationReadingUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an existing fermentation reading.

    Allows modifying any field of a previously recorded reading.
    """
    db_reading = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.id == reading_id)
        .first()
    )

    if not db_reading:
        raise HTTPException(status_code=404, detail="Fermentation reading not found")

    # Update fields
    for key, value in reading.model_dump(exclude_unset=True).items():
        setattr(db_reading, key, value)

    db.commit()
    db.refresh(db_reading)

    return db_reading


@router.delete(
    "/fermentation/readings/{reading_id}",
    status_code=204,
    tags=["fermentation"],
    summary="Delete fermentation reading",
    response_description="No content on successful deletion.",
)
def delete_fermentation_reading(reading_id: int, db: Session = Depends(get_db)):
    """
    Delete a fermentation reading.

    Permanently removes the reading from the database. Answers 204 with no
    body (#233).
    """
    db_reading = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.id == reading_id)
        .first()
    )

    if not db_reading:
        raise HTTPException(status_code=404, detail="Fermentation reading not found")

    db.delete(db_reading)
    db.commit()


# An iSpindel floats tilted; lying flat (out of the liquid, on a bench, being
# charged) it reads close to 90 degrees and its polynomial turns that into a
# gravity no wort has (1.14+ for batch 34 on 2026-12-06). Those rows are kept --
# they are what the device really sent -- but a chart that plots that gravity
# shows a spike and, worse, makes it the "first" or "latest" gravity. The
# temperature in the same row is still a real measurement, so only the gravity
# (and what is derived from it) is blanked. Dropping the whole row left batch
# 34's chart empty: all 17 readings of its first evening were taken flat.
FLAT_ANGLE_DEGREES = 80.0


def _is_flat_device_reading(reading) -> bool:
    """True for a device reading whose reported tilt says it was not floating."""
    raw = reading.raw if isinstance(reading.raw, dict) else None
    if not raw:
        return False
    try:
        return float(raw.get("angle")) > FLAT_ANGLE_DEGREES
    except (TypeError, ValueError):
        return False


@router.get(
    "/batches/{batch_id}/fermentation/chart-data",
    response_model=schemas.FermentationChartData,
    tags=["fermentation"],
    summary="Get formatted chart data for fermentation readings",
    response_description="Formatted data ready for charting libraries",
)
def get_fermentation_chart_data(batch_id: int, db: Session = Depends(get_db)):
    """
    Get fermentation readings formatted for charting.

    Returns parallel arrays of timestamps, gravity, temperature, pH,
    and calculated metrics (ABV, attenuation) suitable for use with
    Chart.js, D3.js, or other visualization libraries.

    ``device_id`` runs parallel to the other arrays (``None`` for a reading a
    human entered) and ``devices`` names every device that appears, so a batch
    split across fermenters -- one sensor each -- can be drawn as one series
    per fermenter instead of a single line zigzagging between them. Device
    readings taken lying flat (``raw.angle`` above ``FLAT_ANGLE_DEGREES``) keep
    their temperature but have gravity, ABV and attenuation set to ``None``;
    their ids are listed in ``flat_reading_id`` so the page can say why.

    Readings the brewer excluded (``0075``, e.g. taken while the iSpindel was
    being handled) are left out of every array -- so out of the chart and the
    stat cards built from it -- and listed in ``excluded_reading_id`` instead.
    The readings list endpoint still returns them, flagged.

    A cider that was back-sweetened (a ``back_sweeten`` step record): the
    sweetener raised the gravity, so from the moment it went in a reading's
    ABV is the alcohol made before it, thinned by the litres added, plus
    whatever has fermented since, and its attenuation counts the same points
    (``modules/must.py::BackSweetening``). The gravity before is the record's,
    else the last reading before it. Readings before it are as they were.
    """
    # Verify batch exists and get original gravity
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()

    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    # The OG the ABV and attenuation run from: the one measured on brew day,
    # and the recipe's only when none was recorded. The recipe's alone put a
    # beer that came in 8 points high on the chart as weaker than it is.
    recipe = batch.recipe
    original_gravity = batch.measured_og or ((recipe.og or recipe.est_og) if recipe else None)

    # Get readings ordered by timestamp
    readings = (
        db.query(models.FermentationReadings)
        .filter(models.FermentationReadings.batch_id == batch_id)
        .order_by(models.FermentationReadings.timestamp)
        .all()
    )

    # A cider's recorded back-sweetening, and the last gravity read before it
    # for a record that does not say what the gravity was.
    sweetening = must.back_sweetening_for_batch(batch)
    gravity_before_sweetening = None

    # Build parallel arrays for charting
    timestamps = []
    gravity = []
    temperature = []
    ph = []
    pressure_bar = []
    abv = []
    attenuation = []
    device_ids = []
    reading_ids = []
    flat_reading_ids = []
    excluded_reading_ids = []
    devices: dict[str, str] = {}

    for reading in readings:
        if reading.excluded:
            excluded_reading_ids.append(reading.id)
            continue
        timestamps.append(reading.timestamp.isoformat())
        device_ids.append(reading.device_id)
        reading_ids.append(reading.id)
        if reading.device_id is not None and str(reading.device_id) not in devices:
            device = reading.device
            devices[str(reading.device_id)] = (
                device.name
                if device is not None and device.name
                else f"Device {reading.device_id}"
            )
        temperature.append(reading.temperature)
        ph.append(reading.ph)
        pressure_bar.append(reading.pressure_bar)

        if _is_flat_device_reading(reading):
            flat_reading_ids.append(reading.id)
            gravity.append(None)
            abv.append(None)
            attenuation.append(None)
            continue
        gravity.append(reading.gravity)

        if sweetening is not None and reading.gravity:
            if sweetening.applies_to(reading.timestamp):
                after = sweetening.with_gravity_before(gravity_before_sweetening)
                sweetened_abv = after.abv(original_gravity, reading.gravity)
                sweetened_attenuation = after.attenuation(
                    original_gravity, reading.gravity
                )
                if sweetened_abv is not None and sweetened_attenuation is not None:
                    abv.append(round(sweetened_abv, 2))
                    attenuation.append(round(sweetened_attenuation, 1))
                    continue
            else:
                gravity_before_sweetening = reading.gravity

        # Calculate ABV and attenuation if we have both OG and current gravity
        if original_gravity and reading.gravity:
            try:
                calculated_abv = calculate_abv(original_gravity, reading.gravity)
                calculated_attenuation = calculate_attenuation(
                    original_gravity, reading.gravity
                )
                abv.append(round(calculated_abv, 2))
                attenuation.append(round(calculated_attenuation, 1))
            except ValueError:
                # If gravity hasn't dropped yet or invalid values
                abv.append(0.0)
                attenuation.append(0.0)
        else:
            abv.append(0.0)
            attenuation.append(0.0)

    return schemas.FermentationChartData(
        timestamps=timestamps,
        gravity=gravity,
        temperature=temperature,
        ph=ph,
        abv=abv,
        attenuation=attenuation,
        device_id=device_ids,
        reading_id=reading_ids,
        flat_reading_id=flat_reading_ids,
        pressure_bar=pressure_bar,
        devices=devices,
        excluded_reading_id=excluded_reading_ids,
    )


# --- bulk actions on a batch's readings (0075) ------------------------------
#
# The iSpindel reports every 15 minutes whatever is happening to it: lifted out
# to check, moved between FermZillas, shaken while dry hopping. Fixing that one
# reading at a time is a chore the brewer used to do by deleting rows. These two
# routes act on many at once -- by id (rows ticked in the readings table) or by
# time window and fermenter ("A was in my hand from 10:05 to 10:40").


def _select_readings(db: Session, batch_id: int, selection: schemas.ReadingSelection):
    """The batch's readings a bulk request names. 404/422 on a bad request."""
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    query = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.batch_id == batch_id
    )
    if selection.reading_ids is not None:
        if not selection.reading_ids:
            raise HTTPException(status_code=422, detail="No readings selected")
        ids = set(selection.reading_ids)
        rows = query.filter(models.FermentationReadings.id.in_(ids)).all()
        # Every id must be this batch's: never act on part of a selection, and
        # never on another batch's reading.
        if len(rows) != len(ids):
            raise HTTPException(
                status_code=422,
                detail="Some of those readings do not belong to this batch",
            )
        return rows

    if selection.start is None or selection.end is None:
        raise HTTPException(
            status_code=422,
            detail="Select readings by id, or give both start and end of a time window",
        )
    if selection.end < selection.start:
        raise HTTPException(status_code=422, detail="The window ends before it starts")
    if selection.device_id is not None and selection.manual_only:
        raise HTTPException(
            status_code=422,
            detail="Choose a fermenter or readings without one, not both",
        )
    query = query.filter(
        models.FermentationReadings.timestamp >= selection.start,
        models.FermentationReadings.timestamp <= selection.end,
    )
    if selection.device_id is not None:
        query = query.filter(models.FermentationReadings.device_id == selection.device_id)
    elif selection.manual_only:
        query = query.filter(models.FermentationReadings.device_id.is_(None))
    return query.order_by(models.FermentationReadings.timestamp).all()


@router.post(
    "/batches/{batch_id}/fermentation/readings/exclude",
    response_model=schemas.ReadingBulkResult,
    tags=["fermentation"],
    summary="Hide readings from the chart, or put them back",
)
def exclude_fermentation_readings(
    batch_id: int,
    request: schemas.ReadingExcludeRequest,
    db: Session = Depends(get_db),
):
    """Set ``excluded`` on the selected readings. Reversible; nothing is deleted.

    Returns only the readings whose flag actually changed, so a repeat of the
    same request reports zero.
    """
    rows = _select_readings(db, batch_id, request)
    changed = [row for row in rows if bool(row.excluded) != request.excluded]
    for row in changed:
        row.excluded = request.excluded
    # Hiding a stretch leaves a window note per fermenter on the timeline
    # (0076), so the gap in the curve explains itself; with ``note_title`` the
    # note is the brewer's own. Putting readings back writes nothing, and nor
    # does the readings table's one-row eye button (one reading, no title): a
    # note per stray spike would bury the ones that matter.
    notes = []
    wants_note = (
        request.reading_ids is None or len(changed) > 1 or bool(request.note_title)
    )
    if request.excluded and changed and wants_note:
        window = (
            (request.start, request.end) if request.reading_ids is None else None
        )
        notes = batch_annotations.add_exclude_notes(
            db,
            batch_id,
            changed,
            window=window,
            title=request.note_title.strip() if request.note_title else None,
            body=request.note_body,
            kind=request.note_kind,
        )
    db.commit()
    return schemas.ReadingBulkResult(
        count=len(changed),
        reading_ids=[row.id for row in changed],
        annotation_ids=[note.id for note in notes],
    )


@router.post(
    "/batches/{batch_id}/fermentation/readings/delete",
    response_model=schemas.ReadingBulkResult,
    tags=["fermentation"],
    summary="Delete several readings at once",
)
def delete_fermentation_readings(
    batch_id: int,
    selection: schemas.ReadingSelection,
    db: Session = Depends(get_db),
):
    """Permanently delete the selected readings. The page asks before calling."""
    rows = _select_readings(db, batch_id, selection)
    ids = [row.id for row in rows]
    for row in rows:
        db.delete(row)
    db.commit()
    return schemas.ReadingBulkResult(count=len(ids), reading_ids=ids)
