"""Turn one iSpindel report into a ``fermentation_readings`` row.

The part of ``POST /api/ingest/ispindel`` that does not depend on HTTP: gravity
converted to SG with the unit the device is declared with in HoppyBrew,
temperature to Celsius with the ``temp_units`` the firmware sends, HoppyBrew's
own calibration applied to the tilt, and the ``raw`` blob kept so a calibration
can be changed later and every reading recomputed.

Moved out of the endpoint unchanged so the demo seeder (``seeds/demo.py``)
writes its synthetic fermentation curve through the same code a real device
goes through: authentication, the dedupe window and the Brewfather forward stay
in the endpoint, because they are about the request.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import Database.Models as models
from Database.Models.fermentation_readings import SOURCE_DEVICE
from Database.Schemas.device_ingest import ISpindelReading, extra_fields
from modules.ispindel_calibration import fitted_sg
from modules.unit_conversions import celsius_from, sg_from


def _gravity_unit(device: models.Device) -> Optional[str]:
    config = device.configuration if isinstance(device.configuration, dict) else {}
    unit = config.get("gravity_unit")
    return unit if isinstance(unit, str) else None


def _calibration_fit(device: models.Device) -> Optional[dict]:
    """HoppyBrew's own calibration of this device, or None.

    See ``modules/ispindel_calibration``: set through
    ``PUT /devices/{id}/calibration`` after batch 34 (7 Dec 2026) floated two
    iSpindels in 1.060 wort and read 1.078 and 1.080.
    """
    data = device.calibration_data if isinstance(device.calibration_data, dict) else {}
    fit = data.get("fit")
    return fit if isinstance(fit, dict) else None


def _raw_blob(reading: ISpindelReading, unit: Optional[str]) -> dict:
    """What gets stored in ``fermentation_readings.raw``.

    The token is not in here. It is never copied out of the request: this is
    built field by field from the parsed model, so a dump of this table cannot
    leak a credential even by accident.
    """
    blob = {
        "device_name": reading.name,
        "device_id_reported": reading.ID,
        "angle": reading.angle,
        "battery": reading.battery,
        "rssi": reading.RSSI,
        "interval": reading.interval,
        "gravity_received": reading.gravity,
        "gravity_unit": unit or "sg",
        "temperature_received": reading.temperature,
        "temp_units": reading.temp_units or "C",
    }
    extra = extra_fields(reading)
    extra.pop("token", None)
    if extra:
        blob["extra"] = extra
    return {key: value for key, value in blob.items() if value is not None}


def build_reading(
    device: models.Device, reading: ISpindelReading, now: datetime
) -> models.FermentationReadings:
    """The row to store for ``reading`` from ``device``, stamped ``now``.

    Not added to a session: the caller decides (the endpoint commits it after
    its own checks; the demo seeder adds a whole curve).
    """
    unit = _gravity_unit(device)
    gravity = sg_from(reading.gravity, unit)
    temperature = celsius_from(reading.temperature, reading.temp_units)
    raw = _raw_blob(reading, unit)

    # A calibration saved in HoppyBrew replaces the device's own gravity with
    # one computed from the tilt it sent. What the device sent stays in
    # ``raw.gravity_received``, so the calibration can be changed or removed and
    # every stored reading recomputed. No calibration, or no tilt in the body:
    # the device's value, exactly as before.
    calibrated = fitted_sg(_calibration_fit(device), reading.angle)
    if calibrated is not None:
        gravity = calibrated
        raw["calibrated"] = True

    return models.FermentationReadings(
        batch_id=device.batch_id,
        device_id=device.id,
        timestamp=now,
        gravity=gravity,
        temperature=temperature,
        ph=None,
        notes=None,
        source=SOURCE_DEVICE,
        raw=raw,
    )
