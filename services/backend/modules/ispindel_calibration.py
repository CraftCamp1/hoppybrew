"""Per-device iSpindel calibration, done by HoppyBrew rather than the device.

**Why this exists (batch 34, 7 Dec 2026).** Both iSpindels went into wort whose
gravity was known exactly -- OG 1.060 (14.7 degrees Plato) on a hydrometer --
and reported 19.3 and 18.9 degrees Plato. They were running the firmware's
default polynomial, which describes some other iSpindel, not these two. The
usual fix is to recalibrate on the device itself: take it out of the wort, put
it in config mode, paste a new polynomial. Mid-fermentation that means opening
the fermenter. And whatever the device computes, it also sends the one number
that does not depend on any polynomial: its tilt. HoppyBrew stores that tilt
with every reading (``raw.angle``), so it can do the calibration itself, from
the brewer's known gravities, and recompute readings it already has.

**What is stored.** ``devices.calibration_data`` already holds ``polynomial``:
the string the device itself evaluates (e.g. ``-0.00031*tilt^2+0.557*tilt-14.054``)
and ``output``, its unit. Those describe the device and are left alone. The fit
lives beside them under ``fit``::

    {
      "method": "offset" | "linear" | "quadratic",
      "unit": "plato" | "sg",           # what the coefficients produce
      "coefficients": [c0, c1, c2, c3],  # c0 + c1*tilt + c2*tilt^2 + c3*tilt^3
      "points": [{"angle", "gravity_sg", "source", "note", "taken_at", "reading_id"}],
      "base_polynomial": "...",          # only for "offset"
      "fitted_at": "2026-12-07T18:00:00+00:00"
    }

**How many points, which fit.** One known gravity is all a brewer usually has
(the OG, on brew day), and one point cannot say anything about slope. So with
one point the device's own polynomial is kept -- its *shape* is a reasonable
guess for any iSpindel -- and only its constant moves, so the curve passes
through the point. That is the "offset" fit, done in the polynomial's own unit.
Two points give a straight line through both; three or more a least-squares
quadratic. Those two are fitted directly in specific gravity.

**No eval.** The polynomial string comes from the database and was typed by a
person into a device's config page. It is parsed term by term into at most four
coefficients; anything that is not a sum of ``number * tilt^n`` terms is
refused, and the firmware default is used instead.

Pure functions only. The endpoints and the ingest path call these; nothing here
touches the database.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from modules.unit_conversions import is_plato_unit, plato_to_sg, sg_to_plato

# The iSpindel firmware's default polynomial, output in degrees Plato. Used
# when a device has no polynomial of its own on record, or one that does not
# parse.
FIRMWARE_DEFAULT_POLYNOMIAL = "-0.00031*tilt^2+0.557*tilt-14.054"
FIRMWARE_DEFAULT_UNIT = "plato"

ANGLE_MIN = 0.0
ANGLE_MAX = 90.0
SG_MIN = 0.990
SG_MAX = 1.200
MAX_POINTS = 20
MAX_DEGREE = 3

# Two angles closer than this are the same angle as far as a fit is concerned:
# the sensor's own repeatability is about a tenth of a degree.
MIN_ANGLE_SEPARATION = 0.05

METHOD_OFFSET = "offset"
METHOD_LINEAR = "linear"
METHOD_QUADRATIC = "quadratic"

UNIT_SG = "sg"
UNIT_PLATO = "plato"


class CalibrationError(ValueError):
    """A calibration that cannot be fitted, with a reason a brewer can read."""


# --- parsing the device's polynomial ----------------------------------------

_NUMBER = re.compile(r"^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_VARIABLES = {"tilt", "angle", "x"}


def parse_polynomial(text: str) -> List[float]:
    """``"-0.00031*tilt^2+0.557*tilt-14.054"`` -> ``[-14.054, 0.557, -0.00031, 0.0]``.

    Coefficients in ascending powers of tilt, always four of them. Accepts the
    spellings the iSpindel calculators produce: ``tilt^2``, ``tilt**2``,
    ``tilt*tilt``, implicit coefficient 1 (``-tilt``), scientific notation
    (``1.2e-05*tilt^3``), and spaces anywhere. Raises ``CalibrationError`` for
    anything else, including powers above 3.
    """
    if not isinstance(text, str) or not text.strip():
        raise CalibrationError("The polynomial is empty.")
    expression = re.sub(r"\s+", "", text).lower().replace("**", "^")
    # Split into signed terms. A sign right after an exponent marker belongs to
    # the number ("1.2e-05"), not to a new term.
    terms: List[str] = []
    current = ""
    for i, char in enumerate(expression):
        if char in "+-" and current and not (
            current[-1] == "e" and i >= 2 and expression[i - 2].isdigit()
        ):
            terms.append(current)
            current = char
        else:
            current += char
    if current:
        terms.append(current)

    coefficients = [0.0] * (MAX_DEGREE + 1)
    for term in terms:
        sign = 1.0
        body = term
        while body[:1] in ("+", "-"):
            if body[0] == "-":
                sign = -sign
            body = body[1:]
        if not body:
            raise CalibrationError(f"The polynomial has an empty term in {text!r}.")
        value = sign
        power = 0
        for factor in body.split("*"):
            if not factor:
                raise CalibrationError(f"Cannot read {term!r} in the polynomial.")
            if _NUMBER.match(factor):
                value *= float(factor)
                continue
            name, _, exponent = factor.partition("^")
            if name not in _VARIABLES:
                raise CalibrationError(f"Cannot read {factor!r} in the polynomial.")
            if exponent == "":
                power += 1
            elif exponent.isdigit():
                power += int(exponent)
            else:
                raise CalibrationError(f"Cannot read the power in {factor!r}.")
        if power > MAX_DEGREE:
            raise CalibrationError("Polynomials above tilt^3 are not supported.")
        coefficients[power] += value
    if not all(math.isfinite(c) for c in coefficients):
        raise CalibrationError("The polynomial has a coefficient that is not a number.")
    return coefficients


def base_polynomial(calibration_data: Any, gravity_unit: Optional[str]) -> Tuple[str, List[float], str]:
    """The device's own polynomial: ``(text, coefficients, unit)``.

    The unit is the polynomial's ``output`` if recorded, else the device's
    declared ``gravity_unit``. If nothing usable is on record the firmware
    default is returned with *its* unit (Plato), whatever the device sends --
    the default's coefficients only mean anything in Plato.
    """
    data = calibration_data if isinstance(calibration_data, dict) else {}
    text = data.get("polynomial")
    if isinstance(text, str) and text.strip():
        try:
            coefficients = parse_polynomial(text)
        except CalibrationError:
            pass
        else:
            output = data.get("output")
            unit_hint = output if isinstance(output, str) else gravity_unit
            return text, coefficients, UNIT_PLATO if is_plato_unit(unit_hint) else UNIT_SG
    return (
        FIRMWARE_DEFAULT_POLYNOMIAL,
        parse_polynomial(FIRMWARE_DEFAULT_POLYNOMIAL),
        FIRMWARE_DEFAULT_UNIT,
    )


# --- evaluating ---------------------------------------------------------------


def evaluate(coefficients: Sequence[float], tilt: float) -> float:
    """``c0 + c1*tilt + c2*tilt^2 + c3*tilt^3``."""
    return sum(c * tilt**power for power, c in enumerate(coefficients))


def to_sg(value: float, unit: str) -> float:
    return plato_to_sg(value) if unit == UNIT_PLATO else value


def fitted_sg(fit: Any, tilt: Optional[float]) -> Optional[float]:
    """Specific gravity for ``tilt`` under a stored fit, or ``None``.

    ``None`` when there is no usable fit or no tilt -- the caller then keeps
    whatever the device sent. Never raises: this runs on the ingest path.
    """
    if tilt is None or not isinstance(fit, dict):
        return None
    coefficients = fit.get("coefficients")
    if not isinstance(coefficients, list) or not coefficients:
        return None
    try:
        value = to_sg(evaluate([float(c) for c in coefficients], float(tilt)), fit.get("unit") or UNIT_SG)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def formula(coefficients: Sequence[float], unit: str) -> str:
    """The fit as a person reads it: ``SG = 1.0011e-05*tilt^2 + ... ``."""
    parts = []
    for power in range(len(coefficients) - 1, -1, -1):
        c = coefficients[power]
        if c == 0:
            continue
        term = f"{c:.6g}" + ("" if power == 0 else "*tilt" if power == 1 else f"*tilt^{power}")
        parts.append(term)
    body = " + ".join(parts).replace("+ -", "- ") if parts else "0"
    return f"{'Plato' if unit == UNIT_PLATO else 'SG'} = {body}"


# --- fitting -------------------------------------------------------------------


def validate_point(angle: Any, gravity_sg: Any) -> Tuple[float, float]:
    try:
        angle = float(angle)
        gravity_sg = float(gravity_sg)
    except (TypeError, ValueError):
        raise CalibrationError("Each point needs a tilt angle and a specific gravity.")
    if not (ANGLE_MIN <= angle <= ANGLE_MAX):
        raise CalibrationError(f"Tilt {angle:g} is outside 0-90 degrees.")
    if not (SG_MIN <= gravity_sg <= SG_MAX):
        raise CalibrationError(
            f"Gravity {gravity_sg:g} is outside {SG_MIN:.3f}-{SG_MAX:.3f}. "
            "Enter it as specific gravity (e.g. 1.060), not Plato."
        )
    return angle, gravity_sg


def _solve(matrix: List[List[float]], vector: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting, for the 2x2/3x3 here."""
    n = len(vector)
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise CalibrationError("These points cannot be fitted; spread the tilts further apart.")
        a[col], a[pivot] = a[pivot], a[col]
        for row in range(col + 1, n):
            factor = a[row][col] / a[col][col]
            for k in range(col, n + 1):
                a[row][k] -= factor * a[col][k]
    solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        solution[row] = (a[row][n] - sum(a[row][k] * solution[k] for k in range(row + 1, n))) / a[row][row]
    return solution


def _least_squares(points: Sequence[Tuple[float, float]], degree: int) -> List[float]:
    """Polynomial of ``degree`` through ``points`` in the least-squares sense.

    Centred on the mean tilt before solving: tilt^2 at 60 degrees is 3600, and
    centring keeps the normal equations well conditioned. The result is
    expanded back to plain powers of tilt.
    """
    mean = sum(angle for angle, _ in points) / len(points)
    size = degree + 1
    matrix = [[0.0] * size for _ in range(size)]
    vector = [0.0] * size
    for angle, sg in points:
        x = angle - mean
        powers = [x**k for k in range(2 * degree + 1)]
        for i in range(size):
            vector[i] += sg * powers[i]
            for j in range(size):
                matrix[i][j] += powers[i + j]
    centred = _solve(matrix, vector)
    # Expand sum b_k (t - m)^k into plain powers of t.
    plain = [0.0] * (MAX_DEGREE + 1)
    for k, b in enumerate(centred):
        for j in range(k + 1):
            plain[j] += b * math.comb(k, j) * (-mean) ** (k - j)
    return plain


def fit_points(
    points: Iterable[dict],
    *,
    calibration_data: Any = None,
    gravity_unit: Optional[str] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Fit ``points`` and return the ``fit`` dict to store (see module docstring).

    ``points`` are dicts with at least ``angle`` and ``gravity_sg``; any of
    ``source``, ``note``, ``taken_at``, ``reading_id`` are carried through.
    Raises ``CalibrationError`` for no points, too many, a value out of range,
    or two points at the same tilt.
    """
    cleaned = []
    for point in points:
        angle, gravity_sg = validate_point(point.get("angle"), point.get("gravity_sg"))
        stored = {"angle": angle, "gravity_sg": gravity_sg}
        for key in ("source", "note", "taken_at", "reading_id"):
            if point.get(key) is not None:
                value = point[key]
                stored[key] = value.isoformat() if isinstance(value, datetime) else value
        cleaned.append(stored)
    if not cleaned:
        raise CalibrationError("Add at least one point: a tilt and the gravity it should read.")
    if len(cleaned) > MAX_POINTS:
        raise CalibrationError(f"At most {MAX_POINTS} points.")
    angles = sorted(p["angle"] for p in cleaned)
    if any(b - a < MIN_ANGLE_SEPARATION for a, b in zip(angles, angles[1:])):
        raise CalibrationError(
            "Two points have the same tilt. Each point must be at a different "
            "gravity (e.g. plain water and the wort)."
        )

    fit: dict = {"points": cleaned}
    if len(cleaned) == 1:
        text, coefficients, unit = base_polynomial(calibration_data, gravity_unit)
        point = cleaned[0]
        target = sg_to_plato(point["gravity_sg"]) if unit == UNIT_PLATO else point["gravity_sg"]
        coefficients = list(coefficients)
        coefficients[0] += target - evaluate(coefficients, point["angle"])
        fit.update(
            method=METHOD_OFFSET,
            unit=unit,
            coefficients=coefficients,
            base_polynomial=text,
        )
    else:
        pairs = [(p["angle"], p["gravity_sg"]) for p in cleaned]
        degree = 1 if len(cleaned) == 2 else 2
        fit.update(
            method=METHOD_LINEAR if degree == 1 else METHOD_QUADRATIC,
            unit=UNIT_SG,
            coefficients=_least_squares(pairs, degree),
        )
    fit["fitted_at"] = (now or datetime.now(timezone.utc)).isoformat()
    return fit


def residuals(fit: dict) -> List[dict]:
    """Each point with what the fit predicts for it and the difference (SG)."""
    out = []
    for point in fit.get("points") or []:
        predicted = fitted_sg(fit, point.get("angle"))
        out.append(
            {
                **point,
                "predicted_sg": predicted,
                "residual_sg": None if predicted is None else predicted - point["gravity_sg"],
            }
        )
    return out


__all__ = [
    "CalibrationError",
    "FIRMWARE_DEFAULT_POLYNOMIAL",
    "base_polynomial",
    "evaluate",
    "fit_points",
    "fitted_sg",
    "formula",
    "parse_polynomial",
    "residuals",
    "sg_to_plato",
]
