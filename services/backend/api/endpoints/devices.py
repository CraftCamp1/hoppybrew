# api/endpoints/devices.py

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from api.endpoints.device_ingest import ISPINDEL_INGEST_PATH
from config import settings
from database import get_db
from Database.Models.fermentation_readings import SOURCE_DEVICE, utcnow
from logger_config import get_logger
from modules import ispindel_calibration as calibration
from modules.pagination import PaginationParams, paginate
from modules.unit_conversions import sg_from
from utils.device_tokens import generate_token, hash_token

router = APIRouter()
logger = get_logger(__name__)


def _record_assignment(
    db: Session,
    device: models.Device,
    new_batch_id: Optional[int],
    note: Optional[str] = None,
) -> None:
    """Close the device's open assignment and, if it has a batch now, open one.

    Called on every change of ``batch_id``, so ``device_assignments`` answers
    "which batch did this device feed, and when" without anybody having to
    remember to log it. Writing history is not optional behaviour that a caller
    can skip; it happens wherever the column changes.
    """
    open_rows = (
        db.query(models.DeviceAssignment)
        .filter(
            models.DeviceAssignment.device_id == device.id,
            models.DeviceAssignment.unassigned_at.is_(None),
        )
        .all()
    )
    now = utcnow()
    for row in open_rows:
        if row.batch_id == new_batch_id:
            return  # unchanged; nothing to record
        row.unassigned_at = now
    if new_batch_id is not None:
        db.add(
            models.DeviceAssignment(
                device_id=device.id,
                batch_id=new_batch_id,
                assigned_at=now,
                note=note,
            )
        )


def _reset_forward_state(device: models.Device) -> None:
    """Forget what happened with the previous Brewfather destination.

    Called when the URL changes or is cleared. Keeping the old timestamp would
    also keep the rate gate closed against a destination that has never been
    posted to, which is the wrong answer for someone who has just fixed a typo.
    """
    device.last_forwarded_at = None
    device.last_forward_status = None
    device.last_forward_detail = None


def _require_batch(db: Session, batch_id: Optional[int]) -> None:
    """A device may only be pointed at a batch that exists.

    The FK would catch this on PostgreSQL with a 500; a 404 says what is wrong.
    """
    if batch_id is None:
        return
    exists = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Batch not found")


def _issue_token(device: models.Device) -> str:
    """Give the device a new token and return the plaintext for this response.

    The plaintext exists only in this return value and the response built from
    it. Nothing writes it to the database, a log line or a cache.
    """
    token = generate_token()
    device.token_hash = hash_token(token)
    device.token_set_at = utcnow()
    return token


def _with_token(device: models.Device, token: str) -> schemas.DeviceWithToken:
    payload = schemas.Device.model_validate(device).model_dump()
    payload["token"] = token
    payload["ingest_path"] = f"/api{ISPINDEL_INGEST_PATH}"
    base_url = settings.DEVICE_INGEST_BASE_URL
    payload["ingest_url"] = f"{base_url}{payload['ingest_path']}" if base_url else None
    return schemas.DeviceWithToken(**payload)


@router.get("/devices", response_model=List[schemas.Device])
def get_all_devices(
    response: Response,
    db: Session = Depends(get_db),
    pagination: PaginationParams = Depends(),
    batch_id: Optional[int] = None,
):
    """
    Get all configured devices.

    Returns a list of all external devices configured in the system,
    including iSpindel, Tilt, and other brewing monitoring devices.

    No response here contains a token: tokens are stored as digests and are
    shown once, when created or regenerated. ``has_token`` says whether one
    exists.

    Optional ``batch_id`` filters to the devices feeding one batch, which is
    what a batch's fermentation tab asks for. Also supports ``skip``/``limit``
    pagination (issue #235); the total count is in ``X-Total-Count``.
    """
    query = db.query(models.Device)
    if batch_id is not None:
        query = query.filter(models.Device.batch_id == batch_id)
    return paginate(query, response, pagination)


@router.get("/devices/{device_id}", response_model=schemas.Device)
def get_device(device_id: int, db: Session = Depends(get_db)):
    """
    Get a specific device by ID.

    Returns detailed information about a specific device including
    its configuration and calibration data. Never its token.
    """
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("/devices", response_model=schemas.DeviceWithToken, status_code=201)
def create_device(device: schemas.DeviceCreate, db: Session = Depends(get_db)):
    """
    Create a new device configuration, and issue its ingest token.

    **The response carries the token, in plaintext, for the only time.** It is
    stored as a SHA-256 digest, so no later request can read it back; if it is
    lost, regenerate it (``POST /devices/{id}/token``), which invalidates the
    old one. The response also carries ``ingest_path``: prefix it with the
    server's LAN address to get the URL the device posts to. ``ingest_url`` is
    that full URL when ``DEVICE_INGEST_BASE_URL`` is set, otherwise null.

    ``brewfather_url`` may be set here and is write-only in the same way: the
    response carries only ``brewfather_url_masked``.
    """
    _require_batch(db, device.batch_id)
    db_device = models.Device(**device.model_dump())
    token = _issue_token(db_device)
    db.add(db_device)
    db.commit()
    db.refresh(db_device)
    _record_assignment(db, db_device, db_device.batch_id, note="device created")
    db.commit()
    db.refresh(db_device)
    logger.info(
        "device created name=%r type=%r batch=%s brewfather=%s",
        db_device.name,
        db_device.device_type,
        db_device.batch_id,
        # Whether, never which: the URL's id is a write credential.
        "on" if db_device.brewfather_url else "off",
    )
    return _with_token(db_device, token)


@router.post("/devices/{device_id}/token", response_model=schemas.DeviceWithToken)
def regenerate_device_token(device_id: int, db: Session = Depends(get_db)):
    """
    Issue a new ingest token for a device, invalidating the old one.

    The new token is in the response, once. Anything still presenting the old
    token gets a 401 from that moment -- which is the point: this is what a
    brewer does when a token has been written down somewhere it should not be,
    or when the device has been reconfigured and the token lost.
    """
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    token = _issue_token(device)
    db.commit()
    db.refresh(device)
    logger.info("device token regenerated name=%r", device.name)
    return _with_token(device, token)


@router.put("/devices/{device_id}", response_model=schemas.Device)
def update_device(
    device_id: int,
    device: schemas.DeviceUpdate,
    db: Session = Depends(get_db),
):
    """
    Update an existing device configuration.

    Updates the configuration, calibration data, batch assignment or other
    settings. Only provided fields will be updated. Changing ``batch_id``
    records a row in the device's assignment history.

    A token cannot be set here. Use ``POST /devices/{id}/token``.

    ``brewfather_url`` is write-only, like the token: send it to set the
    forwarding destination, send ``""`` or ``null`` to turn forwarding off.
    Responses carry only its masked form. Changing or clearing it resets the
    recorded forward state, so the card cannot show "sent 12:15" next to a
    destination that is no longer the one it was sent to.
    """
    db_device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not db_device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Only update fields that were provided
    update_data = device.model_dump(exclude_unset=True)
    if "batch_id" in update_data:
        _require_batch(db, update_data["batch_id"])
        _record_assignment(db, db_device, update_data["batch_id"])
    url_changed = (
        "brewfather_url" in update_data
        and update_data["brewfather_url"] != db_device.brewfather_url
    )
    for key, value in update_data.items():
        setattr(db_device, key, value)
    if url_changed:
        _reset_forward_state(db_device)
        # The destination is a credential, so what is logged is whether there
        # is one, never which.
        logger.info(
            "device brewfather forwarding %s name=%r",
            "enabled" if db_device.brewfather_url else "disabled",
            db_device.name,
        )

    db.commit()
    db.refresh(db_device)
    return db_device


@router.get(
    "/devices/{device_id}/assignments",
    response_model=List[schemas.DeviceAssignmentRead],
)
def get_device_assignments(device_id: int, db: Session = Depends(get_db)):
    """
    Which batches this device has fed, and when, newest first.

    The readings themselves carry both ``device_id`` and ``batch_id``, so this
    is not needed to interpret a curve -- it answers the different question of
    when the device was moved between fermenters.
    """
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return (
        db.query(models.DeviceAssignment)
        .filter(models.DeviceAssignment.device_id == device_id)
        .order_by(models.DeviceAssignment.assigned_at.desc())
        .all()
    )


# --- calibration -------------------------------------------------------------
#
# HoppyBrew's own calibration of a floating hydrometer, from tilt (see
# ``modules/ispindel_calibration``). Batch 34 (7 Dec 2026) is why: two iSpindels
# floating in 1.060 wort read 1.078 and 1.080 on the firmware's default
# polynomial, and recalibrating on the device would have meant opening both
# fermenters mid-fermentation.

# A newest reading above this tilt was taken lying flat, not floating; the same
# threshold the chart uses (``fermentation_readings.FLAT_ANGLE_DEGREES``).
FLAT_TILT_DEGREES = 80.0


def _device_or_404(db: Session, device_id: int) -> models.Device:
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


def _declared_gravity_unit(device: models.Device) -> Optional[str]:
    config = device.configuration if isinstance(device.configuration, dict) else {}
    unit = config.get("gravity_unit")
    return unit if isinstance(unit, str) else None


def _calibration_out(device: models.Device) -> schemas.CalibrationOut:
    text, _, unit = calibration.base_polynomial(
        device.calibration_data, _declared_gravity_unit(device)
    )
    data = device.calibration_data if isinstance(device.calibration_data, dict) else {}
    fit = data.get("fit")
    fit_out = None
    if isinstance(fit, dict) and fit.get("coefficients"):
        fit_unit = fit.get("unit") or calibration.UNIT_SG
        fit_out = schemas.CalibrationFitOut(
            method=fit.get("method") or "",
            unit=fit_unit,
            coefficients=fit["coefficients"],
            formula=calibration.formula(fit["coefficients"], fit_unit),
            base_polynomial=fit.get("base_polynomial"),
            fitted_at=fit.get("fitted_at"),
            points=calibration.residuals(fit),
        )
    return schemas.CalibrationOut(
        device_id=device.id,
        device_polynomial=text,
        device_polynomial_unit=unit,
        fit=fit_out,
    )


def _latest_tilt(db: Session, device: models.Device):
    """The device's newest reading that carries a tilt, and that tilt."""
    readings = (
        db.query(models.FermentationReadings)
        .filter(
            models.FermentationReadings.device_id == device.id,
            models.FermentationReadings.source == SOURCE_DEVICE,
            # A reading the brewer hid (taken while handling the iSpindel, 0075)
            # is no calibration point.
            models.FermentationReadings.excluded.is_(False),
        )
        .order_by(models.FermentationReadings.timestamp.desc())
        .limit(20)
        .all()
    )
    for reading in readings:
        raw = reading.raw if isinstance(reading.raw, dict) else {}
        try:
            return reading, float(raw["angle"])
        except (KeyError, TypeError, ValueError):
            continue
    return None, None


@router.get("/devices/{device_id}/calibration", response_model=schemas.CalibrationOut)
def get_device_calibration(device_id: int, db: Session = Depends(get_db)):
    """
    The device's own polynomial and HoppyBrew's calibration of it, if any.

    Each calibration point comes back with what the fit predicts at its tilt
    and the residual, so a bad point (a misread hydrometer, a sensor that was
    not floating) stands out.
    """
    return _calibration_out(_device_or_404(db, device_id))


@router.put("/devices/{device_id}/calibration", response_model=schemas.CalibrationOut)
def put_device_calibration(
    device_id: int,
    body: schemas.CalibrationIn,
    db: Session = Depends(get_db),
):
    """
    Fit a calibration to these points and use it for every new reading.

    The points replace any saved before (send the old ones too, to add one).
    One point shifts the device's own polynomial so it passes through the
    point; two give a straight line; three or more a least-squares quadratic.

    A point with ``from_latest_reading: true`` takes its tilt from the device's
    newest reading: float the sensor in wort, read the wort with a hydrometer,
    send ``{"from_latest_reading": true, "gravity_sg": 1.060}``. A newest
    reading taken lying flat (tilt above 80) is refused: the sensor was not
    floating, so its tilt says nothing about the wort.

    Readings already stored are **not** changed by this; that is
    ``POST /devices/{id}/calibration/apply``.
    """
    device = _device_or_404(db, device_id)
    points = []
    for point in body.points:
        resolved = {
            "angle": point.angle,
            "gravity_sg": point.gravity_sg,
            "note": point.note,
            "taken_at": point.taken_at,
            "source": point.source or "manual",
            "reading_id": point.reading_id,
        }
        if point.from_latest_reading:
            reading, tilt = _latest_tilt(db, device)
            if reading is None:
                raise HTTPException(
                    status_code=422,
                    detail="This device has no reading with a tilt yet. Enter the tilt by hand.",
                )
            if tilt > FLAT_TILT_DEGREES:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"The newest reading has a tilt of {tilt:.1f} degrees: the device "
                        "was lying flat, not floating. Float it and wait for a new reading."
                    ),
                )
            resolved.update(
                angle=tilt,
                source="latest_reading",
                reading_id=reading.id,
                taken_at=point.taken_at or reading.timestamp,
            )
        points.append(resolved)
    try:
        fit = calibration.fit_points(
            points,
            calibration_data=device.calibration_data,
            gravity_unit=_declared_gravity_unit(device),
        )
    except calibration.CalibrationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    data = dict(device.calibration_data) if isinstance(device.calibration_data, dict) else {}
    data["fit"] = fit
    # A new dict, not an in-place change: a plain JSON column does not notice
    # mutations of the object it loaded.
    device.calibration_data = data
    db.commit()
    db.refresh(device)
    logger.info(
        "device calibrated name=%r method=%s points=%d",
        device.name,
        fit["method"],
        len(fit["points"]),
    )
    return _calibration_out(device)


@router.delete("/devices/{device_id}/calibration", status_code=204)
def delete_device_calibration(device_id: int, db: Session = Depends(get_db)):
    """
    Stop calibrating: new readings are stored as the device sends them again.

    Only HoppyBrew's fit is removed; the record of the device's own polynomial
    stays. Stored readings keep their calibrated gravity until
    ``POST /devices/{id}/calibration/apply`` is called, which then restores
    each one to what the device sent.

    Answers 204 with no body, like every delete (#233). ``GET
    /devices/{id}/calibration`` shows what is left.
    """
    device = _device_or_404(db, device_id)
    data = dict(device.calibration_data) if isinstance(device.calibration_data, dict) else {}
    if data.pop("fit", None) is not None:
        device.calibration_data = data or None
        db.commit()
        db.refresh(device)
        logger.info("device calibration cleared name=%r", device.name)


@router.post(
    "/devices/{device_id}/calibration/apply",
    response_model=schemas.CalibrationApplyOut,
)
def apply_device_calibration(
    device_id: int,
    body: Optional[schemas.CalibrationApplyIn] = None,
    db: Session = Depends(get_db),
):
    """
    Recompute the gravity of this device's stored readings from their tilt.

    With a calibration saved, every reading of this device that has a tilt
    (``raw.angle``) gets the calibrated gravity and ``raw.calibrated`` is set.
    With none, each reading goes back to what the device sent
    (``raw.gravity_received`` in ``raw.gravity_unit``). Either way the result
    depends only on the stored raw values and the current calibration, so a
    second call changes nothing. Temperature, pH and manual readings are never
    touched. ``batch_id`` limits it to one batch.
    """
    device = _device_or_404(db, device_id)
    batch_id = body.batch_id if body else None
    _require_batch(db, batch_id)
    data = device.calibration_data if isinstance(device.calibration_data, dict) else {}
    fit = data.get("fit") if isinstance(data.get("fit"), dict) else None

    query = db.query(models.FermentationReadings).filter(
        models.FermentationReadings.device_id == device.id,
        models.FermentationReadings.source == SOURCE_DEVICE,
    )
    if batch_id is not None:
        query = query.filter(models.FermentationReadings.batch_id == batch_id)

    updated = skipped = 0
    for reading in query.all():
        raw = dict(reading.raw) if isinstance(reading.raw, dict) else {}
        if fit is not None:
            gravity = calibration.fitted_sg(fit, raw.get("angle"))
        else:
            gravity = sg_from(raw.get("gravity_received"), raw.get("gravity_unit"))
        if gravity is None:
            skipped += 1
            continue
        if fit is not None:
            raw["calibrated"] = True
        else:
            raw.pop("calibrated", None)
        reading.gravity = gravity
        reading.raw = raw
        updated += 1
    db.commit()
    logger.info(
        "device calibration applied name=%r batch=%s calibrated=%s updated=%d skipped=%d",
        device.name,
        batch_id,
        fit is not None,
        updated,
        skipped,
    )
    return schemas.CalibrationApplyOut(
        updated=updated, skipped=skipped, calibrated=fit is not None
    )


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(device_id: int, db: Session = Depends(get_db)):
    """
    Delete a device configuration. Answers 204 with no body (#233).

    Removes a device configuration from the system. This cannot be undone.

    Readings the device already reported are **kept**: the FK is ON DELETE SET
    NULL, so they stay on their batch with ``device_id`` cleared. A measurement
    of the beer outlives the hardware that took it. The device's assignment
    history is removed with it.
    """
    device = db.query(models.Device).filter(models.Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    db.delete(device)
    db.commit()
